"""Command line entry point.

    python -m orbital_edge.cli list-scenarios
    python -m orbital_edge.cli run S02_congestion [--policies fifo,priority_only,orbital_edge,edf]
    python -m orbital_edge.cli run-all
    python -m orbital_edge.cli export-schemas
    python -m orbital_edge.cli validate-policy policies/wildfire_priority_v0.1.0.json
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from orbital_edge.experiments.runner import POC_ROOT, ScenarioNotRunnable, run_scenario
from orbital_edge.experiments.scenario import load_scenario

REPORTS = POC_ROOT.parent / "reports" / "runs"


def report_schemas() -> dict[str, dict]:
    """Schemas of generated reports (Issue #4); written as plain pydantic JSON Schema."""
    from orbital_edge.bridge.replay import manifest_json_schema
    from orbital_edge.bridge.timeline import json_schema

    return {"e2e_timeline.v1.0": json_schema(), "e2e_run_manifest.v1.0": manifest_json_schema()}


def schemas() -> dict[str, dict]:
    from orbital_edge.events.model import DetectionInput, EventObject
    from orbital_edge.experiments.mission_profile import MissionProfile
    from orbital_edge.experiments.scenario import Scenario
    from orbital_edge.policies.priority_rules import PriorityPolicy

    out = {}
    for name, model in (("event_object.v0.1.0", EventObject), ("detection_input.v0.1.0", DetectionInput),
                        ("priority_policy.v0.1.0", PriorityPolicy), ("scenario.v0.1.0", Scenario),
                        ("mission_profile.v0.1.0", MissionProfile)):
        sch = model.model_json_schema(mode="validation")
        out[name] = {"$schema": "https://json-schema.org/draft/2020-12/schema",
                     "$id": f"urn:orbital-edge:schema:{name}", **sch}
    return out


def _scenario_path(sid: str) -> Path:
    p = POC_ROOT / "scenarios" / f"{sid}.json"
    if not p.exists():
        raise SystemExit(f"unknown scenario {sid}")
    return p


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="orbital-edge")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("list-scenarios")
    r = sub.add_parser("run")
    r.add_argument("scenario_id")
    r.add_argument("--policies", help="comma separated; default from scenario")
    r.add_argument("--out", default=str(REPORTS))
    ra = sub.add_parser("run-all")
    ra.add_argument("--out", default=str(REPORTS))
    sub.add_parser("export-schemas")
    vp = sub.add_parser("validate-policy")
    vp.add_argument("path")
    sw = sub.add_parser("sweep")
    sw.add_argument("config", nargs="?", default=str(POC_ROOT / "sweeps" / "phase5_sensitivity.json"))
    sw.add_argument("--out", default=str(POC_ROOT.parent / "reports" / "phase5"))
    sw.add_argument("--workers", type=int, default=None)
    sw.add_argument("--seeds", help="comma separated override, e.g. 1001,1002")
    sw.add_argument("--cells", help="comma separated cell ids (default: all)")
    dd = sub.add_parser("delivery-demo", help="local end-to-end webhook delivery demo (loopback only)")
    dd.add_argument("--out", default=str(POC_ROOT.parent / "reports" / "phase6" / "delivery_demo.json"))
    mr = sub.add_parser("mock-receiver", help="serve the local mock webhook receiver")
    mr.add_argument("--config", default=str(POC_ROOT / "delivery" / "endpoints.example.json"))
    mr.add_argument("--port", type=int, default=8100)
    mr.add_argument("--behavior", action="append", default=[], help="name=behavior, e.g. duty-officer=fail:2:503")
    dp = sub.add_parser("dispatch", help="dispatch due deliveries of a persistent store until idle")
    dp.add_argument("--config", required=True)
    dp.add_argument("--store", required=True, help="SQLite file used by the API (OE_STORE_PATH)")
    dp.add_argument("--max-wait", type=float, default=60.0)
    sub.add_parser("new-webhook-secret", help="print a random whsec_ secret for local testing")
    bd = sub.add_parser("dispatcher", help="run the background dispatcher on a persistent store for N seconds")
    bd.add_argument("--config", required=True)
    bd.add_argument("--store", required=True)
    bd.add_argument("--seconds", type=float, default=60.0)
    de = sub.add_parser("delivery-endpoints", help="circuit-breaker state per configured endpoint (JSON)")
    de.add_argument("--config", required=True)
    de.add_argument("--store", required=True)
    rd = sub.add_parser("delivery-redrive", help="re-send a failed delivery (same delivery_id and payload)")
    rd.add_argument("--config", required=True)
    rd.add_argument("--store", required=True)
    rd.add_argument("--delivery-id", required=True)
    rd.add_argument("--reason", required=True)
    rd.add_argument("--redrive-id", default=None)
    rd.add_argument("--actor", default="operator")
    rd.add_argument("--force-gone", action="store_true", help="also redrive a dead-lettered (410) delivery")
    er = sub.add_parser("e2e-replay", help="simulator -> space hop -> loopback webhook -> e2e-timeline/1.0")
    er.add_argument("scenarios", nargs="+", help="scenario ids or prefixes, e.g. S01 S02 S10")
    er.add_argument("--policy", default="orbital_edge")
    er.add_argument("--seed", type=int, default=None, help="override the scenario seed")
    er.add_argument("--out", default=str(POC_ROOT.parent / "reports" / "e2e"),
                    help="output root; one sub-directory per scenario")
    er.add_argument("--behavior", action="append", default=[],
                    help="failure injection, recipient=behavior, e.g. workflow:duty-officer-alerts=fail:2:503")
    er.add_argument("--breaker", action="store_true",
                    help="enable the circuit breaker (replay setting: threshold 3, open 1 s, max 5 s)")
    er.add_argument("--recover", action="store_true",
                    help="after the first pass, restore every endpoint and redrive failed deliveries")
    er.add_argument("--outage-seconds", type=float, default=5.0,
                    help="with --recover: how long the injected failures last before the endpoints are restored")
    er.add_argument("--ack", choices=("all", "none"), default="all")
    er.add_argument("--max-events", type=int, default=None)
    er.add_argument("--store", default=":memory:", help="SQLite file for the run (default in memory)")
    er.add_argument("--config", default=None,
                    help="delivery config with loopback endpoints (default: built-in mock receiver)")
    dm = sub.add_parser("delivery-metrics", help="per-priority-level delivery metrics of a store (JSON)")
    dm.add_argument("--store", required=True)
    dm.add_argument("--out", default=None)
    a = ap.parse_args(argv)

    if a.cmd == "list-scenarios":
        for p in sorted((POC_ROOT / "scenarios").glob("S*.json")):
            s = load_scenario(p)
            print(f"{s.scenario_id:40s} {s.baseline_level:28s} {s.title}")
        return 0
    if a.cmd in ("run", "run-all"):
        ids = [a.scenario_id] if a.cmd == "run" else [p.stem for p in sorted((POC_ROOT / "scenarios").glob("S*.json"))]
        rc = 0
        for sid in ids:
            s = load_scenario(_scenario_path(sid))
            if a.cmd == "run" and a.policies:
                s = s.model_validate({**s.model_dump(mode="json"), "policies": a.policies.split(",")})
            try:
                out = run_scenario(s, out_dir=Path(a.out))
            except ScenarioNotRunnable as exc:
                print(f"{sid}: NOT RUNNABLE - {exc}")
                rc = rc or 2
                continue
            m = out["manifest"]
            bad = [p for p, v in out["results"].items() if not v["metrics"]["invariants"]["all_passed"]]
            print(f"{sid}: {m['run_id']} accepted={m['events_accepted']} rejected={m['events_rejected']} "
                  f"invariants={'FAILED ' + str(bad) if bad else 'ok'} -> {Path(a.out) / sid / m['run_id']}")
            rc = rc or (1 if bad else 0)
        return rc
    if a.cmd == "export-schemas":
        d = POC_ROOT / "schemas"
        d.mkdir(exist_ok=True)
        for name, sch in {**schemas(), **report_schemas()}.items():
            (d / f"{name}.schema.json").write_text(json.dumps(sch, indent=2, sort_keys=True) + "\n", encoding="utf-8",
                                                   newline="\n")  # LF on every OS: no drift on Windows
            print(f"wrote schemas/{name}.schema.json")
        return 0
    if a.cmd == "e2e-replay":
        from orbital_edge.bridge.replay import run_e2e_replay
        from orbital_edge.delivery.config import BreakerConfig, load_delivery_config

        behaviors = dict(b.split("=", 1) for b in a.behavior)
        breaker = BreakerConfig(enabled=True, failure_threshold=3, open_seconds=1.0, max_open_seconds=5.0) \
            if a.breaker else None
        config = load_delivery_config(a.config) if a.config else None
        for sid in a.scenarios:
            res = run_e2e_replay(sid, Path(a.out) / sid, policy=a.policy, seed=a.seed, behaviors=behaviors,
                                 breaker=breaker, recover=a.recover, outage_s=a.outage_seconds, ack=a.ack, max_events=a.max_events,
                                 store_path=a.store, config=config)
            m = res.manifest
            print(json.dumps({"scenario_id": m.scenario_id, "run_id": m.run_id, "counts": m.counts,
                              "audit_valid": m.audit.get("valid"), "space_section_sha256": m.space_section_sha256,
                              "out": f"{Path(a.out).name}/{sid}"}, indent=1))
        return 0
    if a.cmd == "sweep":
        from orbital_edge.experiments.sweep import run_sweep

        out = run_sweep(Path(a.config), Path(a.out), workers=a.workers,
                        seeds_override=[int(x) for x in a.seeds.split(",")] if a.seeds else None,
                        cells_filter=a.cells.split(",") if a.cells else None)
        m = out["manifest"]
        print(f"{m['sweep_id']}: {m['counts']} credibility={m['credibility']} -> {a.out}")
        return 0 if all(v for k, v in m["credibility"].items() if k != "replay_checks") else 1
    if a.cmd == "delivery-demo":
        from orbital_edge.delivery.demo import run_demo

        rep = run_demo(Path(a.out))
        print(json.dumps({k: rep[k] for k in ("events_ingested", "deliveries", "delivery_status", "attempts_total",
                                              "event_states_after_ack", "audit_chain", "wall_clock_s")}, indent=1))
        print(f"-> {a.out}")
        return 0 if rep["audit_chain"]["valid"] else 1
    if a.cmd == "new-webhook-secret":
        from orbital_edge.delivery.signing import new_secret

        print(new_secret())
        return 0
    if a.cmd == "mock-receiver":
        import os
        from urllib.parse import urlsplit

        import uvicorn

        from orbital_edge.delivery.config import load_delivery_config
        from orbital_edge.delivery.mock_receiver import MockReceiver

        cfg = load_delivery_config(a.config)
        secrets = {urlsplit(e.url).path.rsplit("/", 1)[-1]: os.environ[e.secret_env] for e in cfg.endpoints
                   if e.secret_env and os.environ.get(e.secret_env)}
        if not secrets:
            raise SystemExit("no secrets found in the environment for the configured endpoints")
        behaviors = dict(b.split("=", 1) for b in a.behavior)
        uvicorn.run(MockReceiver(secrets, behaviors).app(), host="127.0.0.1", port=a.port, log_level="info")
        return 0
    if a.cmd == "dispatch":
        from orbital_edge.delivery.config import load_delivery_config
        from orbital_edge.delivery.service import DeliveryService
        from orbital_edge.delivery.store import DeliveryStore
        from orbital_edge.policies.priority_rules import load_priority_policy

        svc = DeliveryService(DeliveryStore(a.store), load_delivery_config(a.config),
                              load_priority_policy(POC_ROOT / "policies" / "wildfire_priority_v0.1.0.json"))
        rounds = svc.run_until_idle(max_wait_s=a.max_wait)
        print(json.dumps({"rounds": len(rounds), "last": rounds[-1], "audit": svc.store.verify_audit()}, indent=1))
        return 0
    if a.cmd == "dispatcher":
        from orbital_edge.delivery.config import load_delivery_config
        from orbital_edge.delivery.dispatcher import run_for
        from orbital_edge.delivery.service import DeliveryService
        from orbital_edge.delivery.store import DeliveryStore
        from orbital_edge.policies.priority_rules import load_priority_policy

        cfg = load_delivery_config(a.config)
        svc = DeliveryService(DeliveryStore(a.store), cfg,
                              load_priority_policy(POC_ROOT / "policies" / "wildfire_priority_v0.1.0.json"))
        print(json.dumps(run_for(svc, a.seconds, cfg.dispatcher), indent=1))
        return 0
    if a.cmd == "delivery-endpoints":
        from orbital_edge.delivery.config import load_delivery_config
        from orbital_edge.delivery.service import DeliveryService
        from orbital_edge.delivery.store import DeliveryStore
        from orbital_edge.policies.priority_rules import load_priority_policy

        cfg = load_delivery_config(a.config)
        svc = DeliveryService(DeliveryStore(a.store), cfg,
                              load_priority_policy(POC_ROOT / "policies" / "wildfire_priority_v0.1.0.json"))
        print(json.dumps({"breaker_enabled": cfg.breaker.enabled, "items": svc.endpoint_states()}, indent=1))
        return 0
    if a.cmd == "delivery-redrive":
        from orbital_edge.delivery.config import load_delivery_config
        from orbital_edge.delivery.service import DeliveryError, DeliveryService
        from orbital_edge.delivery.store import DeliveryStore
        from orbital_edge.policies.priority_rules import load_priority_policy

        svc = DeliveryService(DeliveryStore(a.store), load_delivery_config(a.config),
                              load_priority_policy(POC_ROOT / "policies" / "wildfire_priority_v0.1.0.json"))
        try:
            view, duplicate = svc.redrive(a.delivery_id, reason=a.reason, redrive_id=a.redrive_id, actor=a.actor,
                                          force_gone=a.force_gone)
        except DeliveryError as exc:
            print(json.dumps({"error": exc.reason, "status": exc.status, **exc.detail}, indent=1))
            return 2
        print(json.dumps({**view, "duplicate": duplicate}, indent=1))
        return 0
    if a.cmd == "delivery-metrics":
        from orbital_edge.delivery.metrics import delivery_metrics
        from orbital_edge.delivery.store import DeliveryStore

        text = json.dumps(delivery_metrics(DeliveryStore(a.store)), indent=1, sort_keys=True)
        if a.out:
            Path(a.out).write_text(text + "\n", encoding="utf-8")
        print(text)
        return 0
    if a.cmd == "validate-policy":
        from orbital_edge.policies.priority_rules import load_priority_policy

        pol = load_priority_policy(a.path)
        print(f"OK {pol.ref}: {len(pol.levels)} levels, {len(pol.rules)} rules, {len(pol.watch_zones)} watch zones")
        return 0
    return 1


if __name__ == "__main__":
    sys.exit(main())
