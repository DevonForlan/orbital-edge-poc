"""Regenerate ``e2e_timeline_sample.json``: a small, contract-valid ``e2e-timeline/1.0`` fixture (Issue #5).

Space sections come from the unchanged deterministic simulator (scenario S02, policy orbital_edge),
a subset of its records. Ground sections come from a delivery store filled the way the bridged
ground hop fills it, at FIXED wall-clock times so the fixture is reproducible. It is a test
fixture for the dashboard, not a measurement: the ground values are illustrative.

    cd poc && python tests/fixtures/make_e2e_timeline_sample.py
"""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

from orbital_edge.bridge.space_hop import project_space_hop
from orbital_edge.bridge.timeline import build_timeline, validate_timeline
from orbital_edge.delivery.clock import iso
from orbital_edge.delivery.store import DeliveryStore
from orbital_edge.events.model import LifecycleState as S
from orbital_edge.events.model import LifecycleTransition, TimeBasis, Timestamp
from orbital_edge.experiments import runner
from orbital_edge.experiments.scenario import load_scenario

HERE = Path(__file__).resolve().parent
POC = HERE.parents[1]
OUT = HERE / "e2e_timeline_sample.json"
WALL0 = datetime(2026, 10, 28, 2, 0, 0, tzinfo=timezone.utc)   # fixed, after every simulated time of S02
RECIPIENT = "workflow:fixture"
# Ground endings for the downlinked events picked, in record order. "downlinked" = not bridged.
ENDINGS = ("acknowledged", "redriven_to_workflow", "failed", "dead_letter", "downlinked")


def _attempt(store, did, n, t, status, outcome):
    store.insert_attempt(delivery_id=did, attempt_no=n, started_at=iso(t), finished_at=iso(t + timedelta(seconds=0.5)),
                         http_status=status, outcome=outcome, error=None, duration_ms=500)


def _finish(hist, times, state, at):
    ts = Timestamp(at=at, basis=TimeBasis.WALL_CLOCK)
    hist.append(LifecycleTransition(state=state, at=ts))
    if state is S.WORKFLOW_ENTERED:
        times["workflow_entry_time"] = ts.model_dump()
    if state is S.ACKNOWLEDGED:
        times["acknowledgment_time"] = ts.model_dump()


def _ground(store, p, picked):
    for i, (r, end) in enumerate(zip(picked, ENDINGS)):
        if end == "downlinked":
            continue
        ev = project_space_hop(p.events[r.event_id], r, p.epoch)
        t0 = WALL0 + timedelta(minutes=i)
        did = f"dlv-fixture-{i + 1}"
        status = {"acknowledged": "delivered", "redriven_to_workflow": "delivered", "failed": "failed",
                  "dead_letter": "dead_letter"}[end]
        delivered_at = {"acknowledged": t0 + timedelta(seconds=2.5), "redriven_to_workflow": t0 + timedelta(seconds=30.5)}
        store.insert_event(ev)
        store.insert_delivery(delivery_id=did, event_id=ev.event_id, recipient=RECIPIENT, url="http://127.0.0.1:9/h",
                              priority_level=ev.derived.priority.level, deadline=ev.derived.sla.deadline.at.isoformat(),
                              status=status, attempts=0, created_at=iso(t0),
                              delivered_at=iso(delivered_at[end]) if end in delivered_at else None)
        hist, times = list(ev.lifecycle.history), ev.timestamps.model_dump()
        if end == "acknowledged":
            # attempt 1 retryable 503 -> breaker deferral -> half-open probe -> attempt 2 success
            _attempt(store, did, 1, t0, 503, "retryable_http")
            store.audit(iso(t0 + timedelta(seconds=1)), "fixture", "breaker_deferred", event_id=ev.event_id,
                        delivery_id=did, detail={})
            store.audit(iso(t0 + timedelta(seconds=2)), "fixture", "breaker_half_open", event_id=ev.event_id,
                        delivery_id=did, detail={})
            _attempt(store, did, 2, t0 + timedelta(seconds=2), 200, "success")
            _finish(hist, times, S.WORKFLOW_ENTERED, t0 + timedelta(seconds=2.5))
            _finish(hist, times, S.ACKNOWLEDGED, t0 + timedelta(seconds=10))
            store.insert_ack("ack-fixture-1", ev.event_id, RECIPIENT, iso(t0 + timedelta(seconds=10)), None)
        elif end == "redriven_to_workflow":
            # attempt 1 gone (410) -> dead letter -> operator redrive -> attempt 2 success
            _attempt(store, did, 1, t0, 410, "gone")
            store.audit(iso(t0 + timedelta(seconds=20)), "fixture", "delivery_redrive_requested", event_id=ev.event_id,
                        delivery_id=did, detail={"redrive_id": "rdr-fixture-1", "previous_status": "dead_letter"})
            _attempt(store, did, 2, t0 + timedelta(seconds=30), 200, "success")
            _finish(hist, times, S.WORKFLOW_ENTERED, t0 + timedelta(seconds=30.5))
        else:
            _attempt(store, did, 1, t0, 503, "retryable_http")
            _attempt(store, did, 2, t0 + timedelta(seconds=4), 410 if end == "dead_letter" else 503,
                     "gone" if end == "dead_letter" else "retryable_http")
            _finish(hist, times, S.FAILED, t0 + timedelta(seconds=5))
        new = ev.model_validate({**ev.model_dump(mode="python"), "timestamps": times,
                                 "lifecycle": {"state": hist[-1].state, "history": [h.model_dump() for h in hist]}})
        store.update_event(new)


def build() -> dict:
    sc = load_scenario(POC / "scenarios" / "S02_congestion.json")
    p = runner.prepare(sc)
    result, _ = runner.simulate(p, sc, "orbital_edge")
    recs = result.records
    lost = [r for r in recs if r.status != "delivered"][:2]
    picked, levels = [], set()
    for r in recs:   # one delivered record per priority level first, then fill up
        lvl = p.events[r.event_id].derived.priority.level
        if r.status == "delivered" and lvl not in levels and len(picked) < len(ENDINGS):
            picked.append(r)
            levels.add(lvl)
    picked += [r for r in recs if r.status == "delivered" and r not in picked][:len(ENDINGS) - len(picked)]
    keep = {r.event_id for r in lost + picked}
    store = DeliveryStore()
    _ground(store, p, picked)
    t = build_timeline(scenario_id=sc.scenario_id, seed=sc.seed, policy="orbital_edge", run_fingerprint=p.fingerprint,
                       epoch=p.epoch, records=[r for r in recs if r.event_id in keep], events=p.events, store=store)
    doc = json.loads(t.model_dump_json())
    validate_timeline(doc)
    return doc


if __name__ == "__main__":
    OUT.write_text(json.dumps(build(), indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n")
    print(f"wrote {OUT.name}")
