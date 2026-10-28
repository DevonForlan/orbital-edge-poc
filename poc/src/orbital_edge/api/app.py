"""FastAPI surface (design/04_API_CONTRACT.md, design/09_DELIVERY_SERVICE.md).

Events are stored by the Event Delivery Service (SQLite; ":memory:" by default).
With no webhook endpoints configured the API behaves as in v0.1 (manual
``workflow-entry`` hand-off). With endpoints configured (loopback only) ingested
events are enqueued for real webhook delivery, dispatched via ``/v0/delivery/dispatch``
or the CLI, and tracked with attempts, audit trail and acknowledgments.
Replay endpoints run the deterministic simulator and never touch the event store.
"""

from __future__ import annotations

import os
import threading
from contextlib import asynccontextmanager
from pathlib import Path

import httpx
from fastapi import FastAPI, Header, HTTPException, Query
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field

from orbital_edge import EVENT_SCHEMA_VERSION, __version__
from orbital_edge.delivery.clock import Clock
from orbital_edge.delivery.config import DeliveryConfig, load_delivery_config
from orbital_edge.delivery.dispatcher import BackgroundDispatcher
from orbital_edge.delivery.metrics import delivery_metrics
from orbital_edge.delivery.service import DeliveryError, DeliveryService
from orbital_edge.delivery.store import DeliveryStore
from orbital_edge.events.model import DetectionInput, LifecycleState
from orbital_edge.experiments.runner import POC_ROOT, ScenarioNotRunnable, run_scenario
from orbital_edge.experiments.scenario import load_scenario
from orbital_edge.policies.priority_rules import PriorityPolicy, load_priority_policy

DEFAULT_POLICY = "policies/wildfire_priority_v0.1.0.json"


class AckRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    recipient: str
    acknowledged_at: AwareDatetime | None = None
    note: str | None = None
    ack_id: str | None = None


class RedriveRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    reason: str = Field(min_length=1, max_length=500)
    redrive_id: str | None = Field(default=None, min_length=1, max_length=128)
    actor: str = Field(default="operator", min_length=1, max_length=128)
    force_gone: bool = False


class ReplayRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    scenario_id: str
    policies: list[str] | None = None


def _raise(exc: DeliveryError):
    raise HTTPException(exc.status, detail={"reason": exc.reason, **exc.detail}) from exc


def create_app(poc_root: Path = POC_ROOT, policy_path: str = DEFAULT_POLICY, *,
               delivery_config: DeliveryConfig | None = None, store_path: str = ":memory:",
               clock: Clock | None = None, transport: httpx.BaseTransport | None = None) -> FastAPI:
    policy: PriorityPolicy = load_priority_policy(poc_root / policy_path)
    service = DeliveryService(DeliveryStore(store_path), delivery_config or DeliveryConfig(), policy,
                              clock=clock, transport=transport)
    dispatcher = BackgroundDispatcher(service) if (service.config.enabled and service.config.dispatcher.enabled) \
        else None

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        # Background dispatcher runs only while the application is up, and only if enabled.
        if dispatcher is not None:
            dispatcher.start()
        try:
            yield
        finally:
            if dispatcher is not None:
                dispatcher.stop()

    app = FastAPI(title="Orbital Edge PoC API", version=__version__, lifespan=lifespan,
                  description="Pre-validation PoC. Webhook delivery to local (loopback) endpoints only; "
                              "not an operational service.")
    app.state.delivery = service
    app.state.dispatcher = dispatcher
    rejections: list[dict] = []
    runs: dict[str, dict] = {}
    lock = threading.Lock()
    scen_dir = poc_root / "scenarios"

    def scenarios() -> dict[str, Path]:
        return {p.stem: p for p in sorted(scen_dir.glob("S*.json"))}

    @app.get("/health")
    def health() -> dict:
        return {"status": "ok", "version": __version__, "event_schema_version": EVENT_SCHEMA_VERSION,
                "priority_policy": policy.ref, "storage": "in_memory" if store_path == ":memory:" else "sqlite",
                "delivery": {"enabled": service.config.enabled, "endpoints": len(service.config.endpoints),
                             "loopback_only": True},
                "dispatcher": dispatcher.snapshot() if dispatcher is not None else {"enabled": False,
                                                                                    "running": False},
                "breaker": breaker_summary()}

    def breaker_summary() -> dict:
        states = [e["state"] for e in service.endpoint_states()] if service.config.breaker.enabled else []
        return {"enabled": service.config.breaker.enabled, "endpoints": len(service.config.endpoints),
                "open": states.count("open"), "half_open": states.count("half_open")}

    @app.get("/v0/delivery/endpoints")
    def delivery_endpoints() -> dict:
        """Configured endpoints with their circuit-breaker state (Issue #3). Never returns secrets."""
        items = service.endpoint_states()
        return {"breaker_enabled": service.config.breaker.enabled, "count": len(items), "items": items}

    @app.post("/v0/events", status_code=201)
    def ingest(d: DetectionInput) -> dict:
        try:
            res = service.ingest(d)
        except DeliveryError as exc:
            _raise(exc)
        if res.rejection is not None:
            rec = {"record_key": res.rejection.record_key, "reason_codes": res.rejection.reason_codes}
            with lock:
                rejections.append(rec)
            raise HTTPException(status_code=422, detail={"rejected": True, **rec})
        return res.event.model_dump(mode="json")

    @app.get("/v0/events")
    def list_events(priority_level: int | None = None, state: LifecycleState | None = None,
                    limit: int = Query(100, ge=1, le=1000)) -> dict:
        n, evs = service.store.list_events(priority_level, state.value if state else None, limit)
        return {"count": n, "items": [e.model_dump(mode="json") for e in evs]}

    @app.get("/v0/events/{event_id}")
    def get_event(event_id: str) -> dict:
        ev = service.store.get_event(event_id)
        if ev is None:
            raise HTTPException(404, detail={"event_id": event_id, "reason": "not_found"})
        return ev.model_dump(mode="json")

    @app.post("/v0/events/{event_id}/ack")
    def acknowledge(event_id: str, req: AckRequest, idempotency_key: str | None = Header(default=None)) -> dict:
        """Workflow acknowledgment. Idempotent per ack_id (body) or Idempotency-Key header;
        default key = (event, recipient). Only allowed after workflow entry."""
        try:
            ev, duplicate = service.acknowledge(event_id, req.recipient, ack_id=req.ack_id or idempotency_key,
                                                at=req.acknowledged_at, note=req.note)
        except DeliveryError as exc:
            _raise(exc)
        body = ev.model_dump(mode="json")
        return {**body, "ack_duplicate": True} if duplicate else body

    @app.post("/v0/events/{event_id}/workflow-entry")
    def workflow_entry(event_id: str) -> dict:
        """Manual hand-off (v0.1 stand-in), only when no webhook endpoints are configured."""
        try:
            return service.manual_handoff(event_id).model_dump(mode="json")
        except DeliveryError as exc:
            _raise(exc)

    @app.get("/v0/events/{event_id}/deliveries")
    def event_deliveries(event_id: str) -> dict:
        try:
            return service.delivery_report(event_id)
        except DeliveryError as exc:
            _raise(exc)

    @app.get("/v0/events/{event_id}/audit")
    def event_audit(event_id: str) -> dict:
        if service.store.get_event(event_id) is None:
            raise HTTPException(404, detail={"event_id": event_id, "reason": "not_found"})
        entries = service.store.audit_entries(event_id)
        return {"event_id": event_id, "count": len(entries), "items": entries, "chain": service.store.verify_audit()}

    @app.get("/v0/audit/verify")
    def audit_verify() -> dict:
        return service.store.verify_audit()

    @app.get("/v0/deliveries")
    def deliveries(status: str | None = Query(None, pattern="^(pending|in_flight|delivered|failed|dead_letter)$")) -> dict:
        items = [{k: v for k, v in d.items() if k != "payload"} for d in service.store.list_deliveries(status)]
        return {"count": len(items), "items": items}

    @app.post("/v0/deliveries/{delivery_id}/redrive")
    def redrive(delivery_id: str, req: RedriveRequest, idempotency_key: str | None = Header(default=None)) -> dict:
        """Re-send a failed (or, with force_gone, dead-lettered) delivery: same delivery_id and
        payload. Idempotent per redrive_id (body) or Idempotency-Key header. The Event Object
        is never reopened."""
        try:
            view, duplicate = service.redrive(delivery_id, reason=req.reason,
                                              redrive_id=req.redrive_id or idempotency_key, actor=req.actor,
                                              force_gone=req.force_gone)
        except DeliveryError as exc:
            _raise(exc)
        return {**view, "duplicate": duplicate}

    @app.get("/v0/delivery/metrics")
    def metrics() -> dict:
        """Per-priority-level delivery metrics (wall-clock, local PoC)."""
        return delivery_metrics(service.store)

    @app.post("/v0/delivery/dispatch")
    def dispatch(limit: int = Query(100, ge=1, le=10000)) -> dict:
        """Attempt every due delivery once, in priority order."""
        return service.dispatch_due(limit)

    @app.get("/v0/rejections")
    def list_rejections() -> dict:
        with lock:
            return {"count": len(rejections), "items": list(rejections)}

    @app.get("/v0/scenarios")
    def list_scenarios() -> dict:
        items = []
        for sid, path in scenarios().items():
            s = load_scenario(path)
            items.append({"scenario_id": s.scenario_id, "title": s.title, "baseline_level": s.baseline_level,
                          "parameter_origin": s.parameter_origin, "policies": s.policies})
        return {"count": len(items), "items": items}

    @app.post("/v0/replays", status_code=201)
    def replay(req: ReplayRequest) -> dict:
        path = scenarios().get(req.scenario_id)
        if path is None:
            raise HTTPException(404, detail={"scenario_id": req.scenario_id, "reason": "not_found"})
        s = load_scenario(path)
        if req.policies is not None:
            try:
                s = s.model_validate({**s.model_dump(mode="json"), "policies": req.policies})
            except ValueError as exc:
                raise HTTPException(422, detail={"reason": "invalid_policies", "error": str(exc)}) from exc
        try:
            out = run_scenario(s, poc_root=poc_root)
        except ScenarioNotRunnable as exc:
            raise HTTPException(409, detail={"reason": "scenario_not_runnable", "error": str(exc)}) from exc
        with lock:
            runs[out["manifest"]["run_id"]] = out
        return {"run_id": out["manifest"]["run_id"], "manifest": out["manifest"]}

    @app.get("/v0/experiments/{run_id}")
    def experiment(run_id: str) -> dict:
        out = runs.get(run_id)
        if out is None:
            raise HTTPException(404, detail={"run_id": run_id, "reason": "not_found"})
        return out

    return app


def _default_app() -> FastAPI:
    """Module-level app for `uvicorn orbital_edge.api.app:app`. Webhook delivery is enabled
    only if OE_DELIVERY_CONFIG points to a delivery config (loopback endpoints only); events
    persist across restarts only if OE_STORE_PATH is set."""
    cfg_path = os.environ.get("OE_DELIVERY_CONFIG")
    return create_app(delivery_config=load_delivery_config(cfg_path) if cfg_path else None,
                      store_path=os.environ.get("OE_STORE_PATH", ":memory:"))


app = _default_app()
