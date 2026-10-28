"""Event Delivery Service: outbox, webhook dispatch, retry, idempotency, lifecycle, audit, ack.

Delivery semantics (design/09_DELIVERY_SERVICE.md):
* One delivery per (event, routed recipient). ``delivery_id`` = uuid5(event_id|recipient),
  so enqueueing twice is a no-op, and the id is sent as ``webhook-id`` on every attempt
  (the receiver's idempotency key). The JSON payload is frozen at enqueue time, so every
  retry carries identical bytes.
* Dispatch order of due deliveries: priority level, SLA deadline, creation time, id.
* Outcomes: 2xx success; 410 -> dead letter (endpoint gone); 408/425/429/5xx, timeouts and
  connection errors -> retry with exponential backoff and deterministic jitter (Retry-After
  honoured, capped); other 4xx -> permanent failure. Attempts are capped.
* Event lifecycle (existing v0.1 state machine): prioritized -> queued (enqueued) ->
  transmitting (first attempt) -> delivered + workflow_entered (every routed recipient
  accepted) -> acknowledged (first acknowledgment from a routed recipient). If any routed
  recipient ends failed / dead-lettered / unconfigured once nothing is pending, the event
  ends ``failed``. Per-attempt detail lives in deliveries, attempts and the audit log.
* Circuit breaker (Issue #3, opt-in via ``DeliveryConfig.breaker``; off by default, and then
  this code path is skipped entirely): per endpoint URL, state persisted in ``endpoint_health``.
  A due delivery to an open endpoint is *deferred* - ``next_attempt_at`` moves to the next
  probe time - with no attempt row, no attempt count and no Event Object change; half-open
  allows exactly one probe. Other endpoints are dispatched normally (no head-of-line block).
* Simulator bridge (Issue #4, slice 4.2; design/11 section 2): ``enqueue_event`` accepts an
  Event Object whose simulated space hop ``queued -> transmitting -> delivered`` (basis
  ``simulated``) was projected by ``bridge.project_space_hop``. The ground hop runs here on
  the wall clock: ``delivered -> workflow_entered`` (or ``-> failed``) once the routed
  recipients settle; ``delivery.channel`` stays ``simulated_link`` and only
  ``webhook_attempts`` changes. The two bases are only checked for ordering
  (``check_ground_start_order``); no duration across them is computed (owner decision D5 = A).
* Redrive (Issue #3 slice 3.3, owner decision D3 = A): an operator re-sends a ``failed`` (or,
  with ``force_gone``, ``dead_letter``) delivery. Delivery-level only: the same ``delivery_id``
  (= ``webhook-id``) and the same frozen payload bytes are sent again, so the receiver
  de-duplicates an earlier accepted copy (receiver-side exactly-once application, not
  exactly-once transport). ``redrive_id`` is the idempotency key. Each redrive grants
  ``retry.max_attempts`` further attempts. A ``failed`` Event Object is never reopened (no
  ``failed -> queued``); the delivery report shows the effective delivery status.
"""

from __future__ import annotations

import json
import threading
import time
import uuid
from datetime import timedelta

import httpx

from orbital_edge import __version__
from orbital_edge.bridge.space_hop import BridgeOrderingError, check_ground_start_order
from orbital_edge.delivery import breaker as brk
from orbital_edge.delivery import signing
from orbital_edge.delivery.clock import Clock, SystemClock, iso, parse_iso
from orbital_edge.delivery.config import DeliveryConfig
from orbital_edge.delivery.store import DeliveryStore, DuplicateEvent
from orbital_edge.events.canonical import canonical_bytes, sha256_hex, unit_interval
from orbital_edge.events.cloudevents import to_cloudevent
from orbital_edge.events.factory import IngestResult, build_event, finalize_event, verify_integrity
from orbital_edge.events.lifecycle import can_transition
from orbital_edge.events.model import (
    DetectionInput,
    EventObject,
    LifecycleState as S,
    LifecycleTransition,
    TimeBasis,
    Timestamp,
)
from orbital_edge.policies.priority_rules import PriorityPolicy

ACTOR = f"orbital_edge.delivery@{__version__}"
DELIVERY_NS = uuid.UUID("0c3f1d6e-5b8a-4b9e-9d7c-6f72626974ed")
RETRYABLE_STATUS = frozenset({408, 425, 429}) | frozenset(range(500, 600))
SPACE_HOP = (S.QUEUED, S.TRANSMITTING, S.DELIVERED)


class DeliveryError(Exception):
    def __init__(self, status: int, reason: str, **detail) -> None:
        super().__init__(reason)
        self.status, self.reason, self.detail = status, reason, detail


def delivery_id_for(event_id: str, recipient: str) -> str:
    return str(uuid.uuid5(DELIVERY_NS, f"{event_id}|{recipient}"))


class DeliveryService:
    def __init__(self, store: DeliveryStore, config: DeliveryConfig, policy: PriorityPolicy, *,
                 clock: Clock | None = None, transport: httpx.BaseTransport | None = None) -> None:
        self.store, self.config, self.policy = store, config, policy
        self.clock = clock or SystemClock()
        self.dispatch_lock = threading.Lock()
        self._enqueue_listeners: list = []  # called after new deliveries are enqueued (dispatcher wake-up)
        self.listener_errors = 0             # observer failures never fail an enqueue (counted, last kept)
        self.last_listener_error: str | None = None
        # trust_env=False: never route through a proxy from the environment; loopback only.
        self.http = httpx.Client(transport=transport, trust_env=False, follow_redirects=False)

    def close(self) -> None:
        self.http.close()

    # ------------------------------------------------------------ helpers

    def _ts(self) -> Timestamp:
        return Timestamp(at=self.clock.now(), basis=TimeBasis.WALL_CLOCK)

    def _audit(self, action: str, **kw) -> None:
        self.store.audit(iso(self.clock.now()), ACTOR, action, **kw)

    def _transition(self, ev: EventObject, states: list[S], note: str | None = None, **times) -> EventObject:
        at = self._ts()
        hist = list(ev.lifecycle.history)
        for st in states:
            if not can_transition(hist[-1].state, st):
                raise DeliveryError(409, "illegal_transition", state=hist[-1].state.value, to=st.value)
            hist.append(LifecycleTransition(state=st, at=at, note=note))
        ts = ev.timestamps.model_dump()
        for name, value in times.items():
            ts[name] = (value or at).model_dump()
        data = {**ev.model_dump(mode="python"), "timestamps": ts,
                "lifecycle": {"state": hist[-1].state, "history": [h.model_dump() for h in hist]}}
        new = finalize_event(EventObject.model_validate(data))
        self.store.update_event(new)
        self._audit("lifecycle", event_id=ev.event_id, detail={"to": [s.value for s in states], "note": note})
        return new

    # ------------------------------------------------------------- ingest

    def ingest(self, d: DetectionInput) -> IngestResult:
        res = build_event(d, self.policy, ingestion_time=self._ts())
        if res.rejection is not None:
            self._audit("event_rejected", detail={"record_key": res.rejection.record_key,
                                                  "reason_codes": res.rejection.reason_codes})
            return res
        ev = res.event
        assert ev is not None
        try:
            self.store.insert_event(ev)
        except DuplicateEvent as exc:
            raise DeliveryError(409, "duplicate", event_id=ev.event_id) from exc
        self._audit("event_ingested", event_id=ev.event_id,
                    detail={"priority": ev.derived.priority.level, "recipients": ev.derived.routing.recipients,
                            "core_sha256": ev.integrity.core_sha256})
        if self.config.enabled:
            ev = self.enqueue(ev)
        res.event = ev
        return res

    def enqueue(self, ev: EventObject) -> EventObject:
        """Create one delivery per routed recipient (idempotent) and move the event to queued."""
        now = iso(self.clock.now())
        body = canonical_bytes(to_cloudevent(ev))
        created = False
        for recipient in ev.derived.routing.recipients:
            did = delivery_id_for(ev.event_id, recipient)
            ep = self.config.endpoint_for(recipient)
            row = dict(delivery_id=did, event_id=ev.event_id, recipient=recipient, url=ep.url if ep else None,
                       priority_level=ev.derived.priority.level, deadline=ev.derived.sla.deadline.at.isoformat(),
                       created_at=now)
            if ep is None:
                row.update(status="failed", last_error="no_endpoint_configured")
            else:
                row.update(status="pending", next_attempt_at=now, payload=body.decode("utf-8"),
                           payload_sha256=sha256_hex(body))
            if self.store.insert_delivery(**row):
                self._audit("delivery_enqueued" if ep else "delivery_unroutable", event_id=ev.event_id,
                            delivery_id=did, detail={"recipient": recipient, "url": row["url"]})
                created = True
        if ev.lifecycle.state is S.PRIORITIZED:
            ev = self._transition(ev, [S.QUEUED], "delivery enqueued", queue_entry_time=None)
        ev = self._settle(ev)
        if created:
            for listener in list(self._enqueue_listeners):
                try:
                    listener()
                except Exception as exc:  # an observer must not turn a committed enqueue into an API error
                    self.listener_errors += 1
                    self.last_listener_error = f"{type(exc).__name__}: {exc}"

        return ev

    # ------------------------------------------------------------- bridge

    def enqueue_event(self, ev: EventObject, *, origin: dict | None = None) -> tuple[EventObject, bool]:
        """Hand a simulated-downlinked Event Object to the ground hop. Returns (event, duplicate).

        Accepted only with the simulated space hop of ``project_space_hop``. Enqueueing the
        same event again (same ``integrity.core_sha256``) is an idempotent no-op that returns the
        stored event; a different core under the same id is a ``bridge_conflict``.
        """
        reason = self._bridge_shape_error(ev)
        if reason is not None:
            self._audit("bridge_refused", event_id=ev.event_id, detail={"reason": reason})
            raise DeliveryError(422, "bridge_invalid", event_id=ev.event_id, error=reason)
        stored = self.store.get_event(ev.event_id)
        if stored is not None:
            if stored.integrity.core_sha256 != ev.integrity.core_sha256:
                self._audit("bridge_conflict", event_id=ev.event_id,
                            detail={"stored_core_sha256": stored.integrity.core_sha256,
                                    "offered_core_sha256": ev.integrity.core_sha256})
                raise DeliveryError(409, "bridge_conflict", event_id=ev.event_id)
            self._audit("bridge_duplicate", event_id=ev.event_id, detail={"state": stored.lifecycle.state.value})
            return stored, True
        try:
            check_ground_start_order(ev, self._ts())
        except BridgeOrderingError as exc:
            self._audit("bridge_refused", event_id=ev.event_id, detail={"reason": "ordering", "error": str(exc)})
            raise DeliveryError(409, "bridge_ordering", event_id=ev.event_id, error=str(exc)) from exc
        try:
            self.store.insert_event(ev)
        except DuplicateEvent:  # raced with another enqueue of the same event
            return self.enqueue_event(ev, origin=origin)
        t = ev.timestamps
        self._audit("event_bridged", event_id=ev.event_id,
                    detail={"origin": origin or {}, "priority": ev.derived.priority.level,
                            "recipients": ev.derived.routing.recipients, "core_sha256": ev.integrity.core_sha256,
                            "space_hop": {name: {"at": getattr(t, name).at.isoformat(), "basis": "simulated"}
                                          for name in ("queue_entry_time", "scheduled_time",
                                                       "delivery_completion_time")},
                            "space_attempts": ev.delivery.attempts})
        return self.enqueue(ev), False

    @staticmethod
    def _bridge_shape_error(ev: EventObject) -> str | None:
        if not verify_integrity(ev):
            return "integrity_mismatch"
        if ev.lifecycle.state is not S.DELIVERED:
            return f"state_not_delivered:{ev.lifecycle.state.value}"
        tail = ev.lifecycle.history[-3:]
        if tuple(h.state for h in tail) != SPACE_HOP or any(h.at.basis is not TimeBasis.SIMULATED for h in tail):
            return "no_simulated_space_hop"
        done = ev.timestamps.delivery_completion_time
        if done is None or done.basis is not TimeBasis.SIMULATED:
            return "delivery_completion_not_simulated"
        if ev.delivery.channel != "simulated_link":
            return "channel_not_simulated_link"
        if not ev.derived.routing.recipients:
            return "no_routed_recipient"
        return None

    def add_enqueue_listener(self, fn) -> None:
        self._enqueue_listeners.append(fn)

    def remove_enqueue_listener(self, fn) -> None:
        if fn in self._enqueue_listeners:
            self._enqueue_listeners.remove(fn)

    def recover(self) -> list[str]:
        """Startup recovery: in-flight deliveries (interrupted process) become due again."""
        ids = self.store.recover_in_flight(iso(self.clock.now()))
        for did in ids:
            d = self.store.get_delivery(did)
            self._audit("recovered_in_flight", event_id=d["event_id"], delivery_id=did,
                        detail={"attempts_recorded": d["attempts"]})
        return ids

    # ----------------------------------------------------------- dispatch

    def backoff_s(self, delivery_id: str, attempt_no: int, retry_after: float | None = None) -> float:
        r = self.config.retry
        base = min(r.max_backoff_s, r.base_backoff_s * r.factor ** (attempt_no - 1))
        jitter = 1 + r.jitter_ratio * (2 * unit_interval("backoff", delivery_id, attempt_no) - 1)
        delay = base * jitter
        if retry_after is not None:
            delay = max(delay, min(retry_after, r.max_backoff_s))
        return round(delay, 3)

    def dispatch_due(self, limit: int = 100, should_stop=None) -> dict:
        """Attempt every due delivery once (priority order). Safe to call repeatedly.
        ``should_stop`` is checked between deliveries (never during an attempt)."""
        summary = {"attempted": 0, "delivered": 0, "retry_scheduled": 0, "failed": 0, "dead_letter": 0}
        breaker_on = self.config.breaker.enabled
        if breaker_on:
            summary["breaker_deferred"] = 0
        with self.dispatch_lock:
            for d in self.store.due_deliveries(iso(self.clock.now()), limit):
                if should_stop is not None and should_stop():
                    break
                if breaker_on and not self._breaker_admit(d):
                    summary["breaker_deferred"] += 1
                    continue
                outcome = self._attempt(d)
                summary["attempted"] += 1
                summary[outcome] += 1
        summary["next_due_at"] = self.store.next_due_at()
        return summary

    def _attempt(self, d: dict) -> str:
        ep = self.config.endpoint_for(d["recipient"])
        ev = self.store.get_event(d["event_id"])
        assert ev is not None
        if ev.lifecycle.state is S.QUEUED:
            ev = self._transition(ev, [S.TRANSMITTING], "first delivery attempt", scheduled_time=None)
        attempt_no = d["attempts"] + 1
        self.store.update_delivery(d["delivery_id"], status="in_flight", attempts=attempt_no)
        started = self.clock.now()
        body = d["payload"].encode("utf-8")
        status_code, error, retry_after, receipt = None, None, None, None
        t0 = time.perf_counter()
        try:
            if ep is None:
                raise httpx.ConnectError("endpoint removed from configuration")
            hdrs = signing.headers(ep.resolve_secret(), d["delivery_id"], int(started.timestamp()), body)
            hdrs.update({"content-type": "application/cloudevents+json; charset=utf-8",
                         "user-agent": f"orbital-edge-poc/{__version__}"})
            resp = self.http.post(d["url"], content=body, headers=hdrs, timeout=ep.timeout_s)
            status_code = resp.status_code
            if 200 <= status_code < 300:
                outcome = "success"
                try:
                    receipt = (resp.json() or {}).get("receipt_id")
                except ValueError:
                    receipt = None
            elif status_code == 410:
                outcome, error = "gone", "endpoint returned 410 Gone"
            elif status_code in RETRYABLE_STATUS:
                outcome, error = "retryable_http", f"HTTP {status_code}"
                ra = resp.headers.get("retry-after")
                retry_after = float(ra) if ra and ra.replace(".", "", 1).isdigit() else None
            else:
                outcome, error = "permanent_http", f"HTTP {status_code}"
        except httpx.TimeoutException as exc:
            outcome, error = "timeout", type(exc).__name__
        except httpx.TransportError as exc:
            outcome, error = "connection_error", f"{type(exc).__name__}: {exc}"
        duration_ms = int((time.perf_counter() - t0) * 1000)
        finished = self.clock.now()
        self.store.insert_attempt(delivery_id=d["delivery_id"], attempt_no=attempt_no, started_at=iso(started),
                                  finished_at=iso(finished), http_status=status_code, outcome=outcome, error=error,
                                  duration_ms=duration_ms)
        self._audit("attempt", event_id=d["event_id"], delivery_id=d["delivery_id"],
                    detail={"attempt": attempt_no, "outcome": outcome, "http_status": status_code, "error": error})
        if self.config.breaker.enabled:
            self._breaker_record(d, outcome, error)

        if outcome == "success":
            self.store.update_delivery(d["delivery_id"], status="delivered", delivered_at=iso(finished),
                                       receipt_id=receipt, last_error=None, next_attempt_at=None)
            self._audit("delivered", event_id=d["event_id"], delivery_id=d["delivery_id"],
                        detail={"receipt_id": receipt, "attempts": attempt_no})
            result = "delivered"
        elif outcome == "gone":
            self.store.update_delivery(d["delivery_id"], status="dead_letter", last_error=error, next_attempt_at=None)
            self._audit("dead_lettered", event_id=d["event_id"], delivery_id=d["delivery_id"], detail={"error": error})
            result = "dead_letter"
        elif outcome == "permanent_http" or attempt_no >= self._attempt_budget(d["delivery_id"]):
            self.store.update_delivery(d["delivery_id"], status="failed", last_error=error, next_attempt_at=None)
            self._audit("delivery_failed", event_id=d["event_id"], delivery_id=d["delivery_id"],
                        detail={"error": error, "attempts": attempt_no,
                                "reason": "non_retryable" if outcome == "permanent_http" else "attempts_exhausted"})
            result = "failed"
        else:
            delay = self.backoff_s(d["delivery_id"], attempt_no, retry_after)
            nxt = iso(finished + timedelta(seconds=delay))
            self.store.update_delivery(d["delivery_id"], status="pending", last_error=error, next_attempt_at=nxt)
            self._audit("retry_scheduled", event_id=d["event_id"], delivery_id=d["delivery_id"],
                        detail={"attempt": attempt_no, "delay_s": delay, "next_attempt_at": nxt})
            result = "retry_scheduled"
        if result != "retry_scheduled":
            self._close_redrive(d, result)
        self._settle(self.store.get_event(d["event_id"]))
        return result

    # ------------------------------------------------------------- redrive

    def _attempt_budget(self, delivery_id: str) -> int:
        """Attempt cap: ``max_attempts``, or ``max_attempts`` more than at the last redrive."""
        rs = self.store.redrives_for(delivery_id)
        return (rs[-1]["prior_attempts"] if rs else 0) + self.config.retry.max_attempts

    def redrive(self, delivery_id: str, *, reason: str, redrive_id: str | None = None, actor: str = "operator",
                force_gone: bool = False) -> tuple[dict, bool]:
        """Re-send a failed delivery with the same id and payload. Returns (view, duplicate)."""
        if not reason or not reason.strip():
            raise DeliveryError(422, "reason_required")
        with self.store.lock:
            d = self.store.get_delivery(delivery_id)
            if d is None:
                raise DeliveryError(404, "not_found", delivery_id=delivery_id)
            rid = redrive_id or str(uuid.uuid5(DELIVERY_NS, f"redrive|{delivery_id}|{d['attempts']}"))
            prior = self.store.get_redrive(rid)
            if prior is not None:
                if prior["delivery_id"] != delivery_id:
                    raise DeliveryError(409, "redrive_id_conflict", redrive_id=rid,
                                        delivery_id=prior["delivery_id"])
                self._audit("delivery_redrive_duplicate", event_id=d["event_id"], delivery_id=delivery_id,
                            detail={"redrive_id": rid, "actor": actor})
                return self._redrive_view(delivery_id, rid), True
            if d["status"] == "dead_letter" and not force_gone:
                raise DeliveryError(409, "gone_requires_force", delivery_id=delivery_id,
                                    hint="the endpoint answered 410 Gone; pass force_gone after fixing it")
            if d["status"] not in ("failed", "dead_letter"):
                raise DeliveryError(409, "not_redrivable", delivery_id=delivery_id, delivery_status=d["status"])
            if d["payload"] is None or d["url"] is None:
                raise DeliveryError(409, "not_redrivable", delivery_id=delivery_id, delivery_status=d["status"],
                                    error="unroutable: no endpoint was configured at enqueue")
            if sha256_hex(d["payload"].encode("utf-8")) != d["payload_sha256"]:
                raise DeliveryError(409, "payload_integrity", delivery_id=delivery_id)
            now = iso(self.clock.now())
            self.store.insert_redrive(redrive_id=rid, delivery_id=delivery_id, requested_at=now, actor=actor,
                                      reason=reason, prior_status=d["status"], prior_attempts=d["attempts"])
            self._audit("delivery_redrive_requested", event_id=d["event_id"], delivery_id=delivery_id,
                        detail={"redrive_id": rid, "actor": actor, "reason": reason, "prior_status": d["status"],
                                "prior_attempts": d["attempts"], "force_gone": force_gone})
            self.store.update_delivery(delivery_id, status="pending", next_attempt_at=now)
            ev = self.store.get_event(d["event_id"])
            self._audit("delivery_redrive_enqueued", event_id=d["event_id"], delivery_id=delivery_id,
                        detail={"redrive_id": rid, "payload_sha256": d["payload_sha256"],
                                "attempt_budget": d["attempts"] + self.config.retry.max_attempts,
                                "event_state": ev.lifecycle.state.value})
        for listener in list(self._enqueue_listeners):
            try:
                listener()
            except Exception as exc:  # same isolation as enqueue
                self.listener_errors += 1
                self.last_listener_error = f"{type(exc).__name__}: {exc}"
        return self._redrive_view(delivery_id, rid), False

    def _redrive_view(self, delivery_id: str, redrive_id: str) -> dict:
        d = {k: v for k, v in self.store.get_delivery(delivery_id).items() if k != "payload"}
        return {"delivery": d, "redrive": self.store.get_redrive(redrive_id)}

    def _close_redrive(self, d: dict, result: str) -> None:
        rs = self.store.redrives_for(d["delivery_id"])
        if not rs or rs[-1]["result"] is not None:
            return
        r = rs[-1]
        self.store.update_redrive(r["redrive_id"], result=result, completed_at=iso(self.clock.now()))
        ev = self.store.get_event(d["event_id"])
        self._audit("delivery_redrive_completed", event_id=d["event_id"], delivery_id=d["delivery_id"],
                    detail={"redrive_id": r["redrive_id"], "result": result,
                            "event_state": ev.lifecycle.state.value})

    # ------------------------------------------------------ circuit breaker

    def endpoint_health(self, url: str) -> brk.EndpointHealth:
        row = self.store.get_endpoint_health(url)
        return brk.EndpointHealth.from_row(row) if row else brk.EndpointHealth(url)

    def endpoint_states(self) -> list[dict]:
        """Breaker view of every configured endpoint (no secrets; closed when never failed)."""
        out = []
        for ep in self.config.endpoints:
            h = self.endpoint_health(ep.url)
            out.append({"recipient": ep.recipient, "url": ep.url, "enabled": ep.enabled, "state": h.state,
                        "consecutive_failures": h.consecutive_failures,
                        "opened_at": iso(h.opened_at) if h.opened_at else None,
                        "next_probe_at": iso(h.next_probe_at) if h.next_probe_at else None,
                        "open_seconds": h.open_seconds, "last_error": h.last_error})
        return out

    def _breaker_admit(self, d: dict) -> bool:
        """Ask the breaker before an attempt. A refusal defers the row without an attempt."""
        h = self.endpoint_health(d["url"])
        dec = brk.allow(h, self.config.breaker, self.clock.now())
        if dec.allowed:
            if dec.probe:
                self.store.put_endpoint_health(**dec.health.to_row(self.clock.now()))
                self._audit("breaker_half_open", event_id=d["event_id"], delivery_id=d["delivery_id"],
                            detail={"endpoint": d["url"], "probe_lease_until": iso(dec.health.next_probe_at)})
            return True
        nxt = iso(dec.defer_until)
        self.store.update_delivery(d["delivery_id"], next_attempt_at=nxt)
        self._audit("breaker_deferred", event_id=d["event_id"], delivery_id=d["delivery_id"],
                    detail={"endpoint": d["url"], "state": h.state, "defer_until": nxt})
        return False

    def _breaker_record(self, d: dict, outcome: str, error: str | None) -> None:
        h = self.endpoint_health(d["url"])
        new = brk.record(h, self.config.breaker, outcome, self.clock.now(), error)
        if new == h:
            return
        self.store.put_endpoint_health(**new.to_row(self.clock.now()))
        if new.state != h.state and new.state in (brk.OPEN, brk.CLOSED):
            action = "breaker_opened" if new.state == brk.OPEN else "breaker_closed"
            self._audit(action, event_id=d["event_id"], delivery_id=d["delivery_id"],
                        detail={"endpoint": d["url"], "from": h.state, "outcome": outcome,
                                "consecutive_failures": new.consecutive_failures,
                                "next_probe_at": iso(new.next_probe_at) if new.next_probe_at else None})

    def _settle(self, ev: EventObject) -> EventObject:
        """Advance the event lifecycle from the state of its deliveries."""
        ds = self.store.deliveries_for(ev.event_id)
        if ds and ev.lifecycle.state is S.DELIVERED and ev.delivery.channel == "simulated_link":
            return self._settle_bridged(ev, ds)
        if not ds or ev.lifecycle.state not in (S.QUEUED, S.TRANSMITTING):
            return ev
        statuses = {d["status"] for d in ds}
        attempts = sum(d["attempts"] for d in ds)
        if statuses & {"pending", "in_flight"}:
            return self._with_attempts(ev, attempts)
        if statuses == {"delivered"}:
            last = max(parse_iso(d["delivered_at"]) for d in ds)
            at = Timestamp(at=last, basis=TimeBasis.WALL_CLOCK)
            if ev.lifecycle.state is S.QUEUED:  # cannot happen for delivered rows, kept for safety
                ev = self._transition(ev, [S.TRANSMITTING], scheduled_time=at)
            ev = self._transition(self._with_attempts(ev, attempts), [S.DELIVERED, S.WORKFLOW_ENTERED],
                                  "all routed recipients accepted", delivery_completion_time=at,
                                  workflow_entry_time=at)
            return ev
        bad = sorted(f"{d['recipient']}:{d['status']}" for d in ds if d["status"] != "delivered")
        if ev.lifecycle.state is S.QUEUED:
            ev = self._transition(ev, [S.TRANSMITTING], "no deliverable endpoint", scheduled_time=None)
        return self._transition(self._with_attempts(ev, attempts), [S.FAILED], "undeliverable: " + ", ".join(bad))

    def _settle_bridged(self, ev: EventObject, ds: list[dict]) -> EventObject:
        """Ground hop of a bridged event (wall clock): delivered -> workflow_entered | failed.
        The simulated space-hop times and ``delivery.attempts`` are never touched."""
        statuses = {d["status"] for d in ds}
        ev = self._with_webhook_attempts(ev, sum(d["attempts"] for d in ds))
        if statuses & {"pending", "in_flight"}:
            return ev
        if statuses == {"delivered"}:
            at = Timestamp(at=max(parse_iso(d["delivered_at"]) for d in ds), basis=TimeBasis.WALL_CLOCK)
            return self._transition(ev, [S.WORKFLOW_ENTERED], "all routed recipients accepted (ground hop)",
                                    workflow_entry_time=at)
        bad = sorted(f"{d['recipient']}:{d['status']}" for d in ds if d["status"] != "delivered")
        return self._transition(ev, [S.FAILED], "ground hop undeliverable: " + ", ".join(bad))

    def _with_webhook_attempts(self, ev: EventObject, attempts: int) -> EventObject:
        if ev.delivery.webhook_attempts == attempts:
            return ev
        dm = ev.delivery.model_copy(update={"webhook_attempts": attempts})
        new = finalize_event(EventObject.model_validate({**ev.model_dump(mode="python"), "delivery": dm.model_dump()}))
        self.store.update_event(new)
        return new

    def _with_attempts(self, ev: EventObject, attempts: int) -> EventObject:
        if ev.delivery.channel == "webhook" and ev.delivery.webhook_attempts == attempts:
            return ev
        dm = ev.delivery.model_copy(update={"channel": "webhook", "attempts": attempts, "webhook_attempts": attempts})
        new = finalize_event(EventObject.model_validate({**ev.model_dump(mode="python"), "delivery": dm.model_dump()}))
        self.store.update_event(new)
        return new

    # ------------------------------------------------------------ manual handoff / ack

    def manual_handoff(self, event_id: str) -> EventObject:
        """v0.1 stand-in kept for compatibility when no endpoints are configured."""
        ev = self._require(event_id)
        if self.config.enabled:
            raise DeliveryError(409, "delivery_service_enabled",
                                hint="events are handed off by webhook delivery; use /v0/delivery/dispatch")
        if ev.lifecycle.state is not S.PRIORITIZED:
            raise DeliveryError(409, "illegal_transition", state=ev.lifecycle.state.value)
        at = self._ts()
        return self._transition(ev, [S.QUEUED, S.TRANSMITTING, S.DELIVERED, S.WORKFLOW_ENTERED], "api_direct_handoff",
                                queue_entry_time=at, scheduled_time=at, delivery_completion_time=at,
                                workflow_entry_time=at)

    def acknowledge(self, event_id: str, recipient: str, *, ack_id: str | None = None, at=None,
                    note: str | None = None) -> tuple[EventObject, bool]:
        """Idempotent workflow acknowledgment. Returns (event, duplicate)."""
        ev = self._require(event_id)
        if recipient not in ev.derived.routing.recipients:
            raise DeliveryError(403, "recipient_not_routed", recipients=ev.derived.routing.recipients)
        ack_id = ack_id or str(uuid.uuid5(DELIVERY_NS, f"ack|{event_id}|{recipient}"))
        existing = [a for a in self.store.acks_for(event_id) if a["ack_id"] == ack_id]
        if existing:
            self._audit("ack_duplicate", event_id=event_id, detail={"ack_id": ack_id, "recipient": recipient})
            return ev, True
        if ev.lifecycle.state is S.ACKNOWLEDGED:
            when = at or self.clock.now()
            self.store.insert_ack(ack_id, event_id, recipient, iso(when), note)
            self._audit("ack_additional", event_id=event_id, detail={"ack_id": ack_id, "recipient": recipient})
            return ev, False
        if not can_transition(ev.lifecycle.state, S.ACKNOWLEDGED):
            raise DeliveryError(409, "illegal_transition", state=ev.lifecycle.state.value)
        when = Timestamp(at=at or self.clock.now(), basis=TimeBasis.WALL_CLOCK)
        try:
            new = self._transition(ev, [S.ACKNOWLEDGED], f"by {recipient}", acknowledgment_time=when)
        except ValueError as exc:  # pydantic: e.g. acknowledgment earlier than workflow entry
            raise DeliveryError(422, "invalid_acknowledgment", error=str(exc).splitlines()[0]) from exc
        self.store.insert_ack(ack_id, event_id, recipient, iso(when.at), note)
        self._audit("acknowledged", event_id=event_id, detail={"ack_id": ack_id, "recipient": recipient})
        return new, False

    def _require(self, event_id: str) -> EventObject:
        ev = self.store.get_event(event_id)
        if ev is None:
            raise DeliveryError(404, "not_found", event_id=event_id)
        return ev

    # ------------------------------------------------------------- views

    def delivery_report(self, event_id: str) -> dict:
        ev = self._require(event_id)
        out = []
        for d in self.store.deliveries_for(event_id):
            d = {k: v for k, v in d.items() if k != "payload"}
            d["attempt_log"] = self.store.attempts_for(d["delivery_id"])
            d["redrives"] = self.store.redrives_for(d["delivery_id"])
            out.append(d)
        statuses = {d["status"] for d in out}
        effective = (None if not out else "delivered" if statuses == {"delivered"}
                     else "pending" if statuses & {"pending", "in_flight"} else "failed")
        # Derived, delivery/report layer only: a redriven delivery can succeed while the
        # Event Object stays in its terminal ``failed`` state (it is never reopened).
        return {"event_id": event_id, "event_state": ev.lifecycle.state.value,
                "effective_delivery_status": effective, "deliveries": out,
                "acknowledgments": self.store.acks_for(event_id)}

    def run_until_idle(self, *, max_wait_s: float = 30.0, sleep=time.sleep) -> list[dict]:
        """Real-time helper for demos: dispatch, sleep until next due time, repeat."""
        rounds = []
        deadline = time.monotonic() + max_wait_s
        while True:
            rounds.append(self.dispatch_due())
            nxt = self.store.next_due_at()
            if nxt is None or time.monotonic() > deadline:
                return rounds
            wait = (parse_iso(nxt) - self.clock.now()).total_seconds()
            if wait > 0:
                sleep(min(wait, max(0.0, deadline - time.monotonic())))


def payload_event(payload: str) -> dict:
    """Decode a stored CloudEvent payload (helper for tests / receivers)."""
    return json.loads(payload)
