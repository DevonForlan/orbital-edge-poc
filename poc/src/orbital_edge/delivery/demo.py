"""End-to-end local delivery demo (CLI: ``orbital-edge delivery-demo``).

Starts the mock receiver on 127.0.0.1 in this process, generates throw-away secrets,
ingests the 59 real NASA FIRMS detections of the Italy subset (hash-verified), delivers
them by signed webhooks (the dashboard endpoint is scripted to answer 503 to its first three requests), acknowledges
delivered events, and writes ``reports/phase6/delivery_demo.json``. Timings are wall-clock
measurements on the local machine only; they say nothing about any real system.
"""

from __future__ import annotations

import json
import time
from datetime import datetime
from pathlib import Path

from orbital_edge.delivery import signing
from orbital_edge.delivery.config import DeliveryConfig, Endpoint, RetryPolicy
from orbital_edge.delivery.local_server import LocalServer
from orbital_edge.delivery.mock_receiver import MockReceiver
from orbital_edge.delivery.service import DeliveryService
from orbital_edge.delivery.store import DeliveryStore
from orbital_edge.events.canonical import sha256_hex
from orbital_edge.experiments.runner import POC_ROOT
from orbital_edge.ingest.firms import FirmsFileProvenance, read_firms_csv
from orbital_edge.policies.priority_rules import load_priority_policy

DATASET = POC_ROOT / "datasets" / "public" / "firms_noaa20_viirs_nrt_global_24h" / "subset_italy_20261014.csv"
ROUTES = {"workflow:duty-officer-alerts": ("duty-officer", "ok"),
          "workflow:operations-dashboard": ("dashboard", "fail:3:503"),
          "workflow:batch-archive": ("archive", "ok")}


def run_demo(out_path: Path, store_path: str = ":memory:") -> dict:
    meta = json.loads(DATASET.with_name(DATASET.name + ".provenance.json").read_text(encoding="utf-8"))
    if sha256_hex(DATASET.read_bytes()) != meta["sha256"]:
        raise RuntimeError("dataset hash mismatch; raw data must not be modified")
    prov = FirmsFileProvenance(meta["dataset"], meta["instrument"], meta["retrieval_uri"],
                               datetime.fromisoformat(meta["retrieved_at"]), meta["license_note"], meta["sha256"])
    secrets = {name: signing.new_secret() for name, _ in ROUTES.values()}
    rx = MockReceiver(secrets, {name: b for name, b in ROUTES.values()})
    policy = load_priority_policy(POC_ROOT / "policies" / "wildfire_priority_v0.1.0.json")
    t0 = time.perf_counter()
    with LocalServer(rx.app()) as srv:
        cfg = DeliveryConfig(endpoints=[Endpoint(recipient=r, url=srv.url(f"/hooks/{n}"), secret=secrets[n])
                                        for r, (n, _) in ROUTES.items()],
                             retry=RetryPolicy(max_attempts=5, base_backoff_s=0.5, max_backoff_s=5))
        svc = DeliveryService(DeliveryStore(store_path), cfg, policy)
        ingested, rejected = [], 0
        for d in read_firms_csv(DATASET, prov):
            if isinstance(d, Exception):
                rejected += 1
                continue
            res = svc.ingest(d)
            if res.event is None:
                rejected += 1
            else:
                ingested.append(res.event.event_id)
        rounds = svc.run_until_idle(max_wait_s=60)
        acked = 0
        for eid in ingested:
            ev = svc.store.get_event(eid)
            if ev.lifecycle.state.value == "workflow_entered":
                svc.acknowledge(eid, ev.derived.routing.recipients[0], note="demo acknowledgment")
                acked += 1
        states: dict[str, int] = {}
        for eid in ingested:
            st = svc.store.get_event(eid).lifecycle.state.value
            states[st] = states.get(st, 0) + 1
        deliveries = svc.store.list_deliveries()
        attempts = sum(d["attempts"] for d in deliveries)
        report = {
            "kind": "phase6_delivery_demo",
            "measurement": "local wall-clock demo on loopback; not a performance claim about any real system",
            "dataset": {"file": DATASET.name, "sha256": meta["sha256"], "provider": meta["provider"],
                        "data_origin": "public_dataset"},
            "events_ingested": len(ingested), "events_rejected": rejected,
            "deliveries": len(deliveries),
            "delivery_status": {s: sum(1 for d in deliveries if d["status"] == s)
                                for s in sorted({d["status"] for d in deliveries})},
            "attempts_total": attempts, "dispatch_rounds": len(rounds),
            "event_states_after_ack": dict(sorted(states.items())), "acknowledged": acked,
            "receiver_stats": rx.stats,
            "audit_chain": svc.store.verify_audit(),
            "wall_clock_s": round(time.perf_counter() - t0, 2),
        }
        svc.close()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return report
