"""Issue #4 slice 4.4 (contract part): ``e2e-timeline/1.0`` build, validation, CSV, JSON Schema.

Space sections come from the unchanged deterministic simulator (MEASURED_SIMULATION_RESULT).
The ground section is exercised with a delivery store filled the way the bridged ground hop
fills it (event row, delivery rows, attempts, audit, ack) at wall-clock times.
"""

from __future__ import annotations

import copy
import csv
import io
import json
from datetime import datetime, timedelta, timezone

import pytest

from orbital_edge.bridge.space_hop import project_space_hop
from orbital_edge.bridge.timeline import (
    CSV_COLUMNS,
    SCHEMA_VERSION,
    TimelineError,
    build_timeline,
    json_schema,
    to_csv,
    validate_timeline,
)
from orbital_edge.delivery.clock import iso
from orbital_edge.delivery.store import DeliveryStore
from orbital_edge.events.model import LifecycleState as S
from orbital_edge.events.model import LifecycleTransition, TimeBasis, Timestamp
from orbital_edge.experiments import runner
from orbital_edge.experiments.scenario import load_scenario

from conftest import POC_ROOT

SCHEMA_FILE = POC_ROOT / "schemas" / "e2e_timeline.v1.0.schema.json"


def run(name: str, policy: str = "orbital_edge"):
    s = load_scenario(POC_ROOT / "scenarios" / name)
    p = runner.prepare(s)
    result, _ = runner.simulate(p, s, policy)
    return s, p, result.records


@pytest.fixture(scope="module")
def s02():
    return run("S02_congestion.json")


def timeline(sc, p, records, policy="orbital_edge", store=None):
    return build_timeline(scenario_id=sc.scenario_id, seed=sc.seed, policy=policy, run_fingerprint=p.fingerprint,
                          epoch=p.epoch, records=records, events=p.events, store=store)


def test_space_only_timeline_keeps_every_event_and_validates(s02):
    sc, p, records = s02
    t = timeline(sc, p, records)
    doc = json.loads(t.model_dump_json())
    validate_timeline(doc)
    assert doc["schema_version"] == SCHEMA_VERSION and len(doc["events"]) == len(records)
    delivered = sum(r.status == "delivered" for r in records)
    assert doc["counts"].get("downlinked", 0) == delivered
    assert doc["counts"].get("not_downlinked", 0) == len(records) - delivered
    for e, r in zip(doc["events"], records):
        assert e["event_id"] == r.event_id and e["ground"] is None
        assert e["space"]["basis"] == "simulated" and e["space"]["simulator_status"] == r.status
    assert doc["evidence_labels"]["space"] == "MEASURED_SIMULATION_RESULT"
    assert "not a mission" in doc["disclaimer"].lower() or "Not a mission" in doc["disclaimer"]


def test_not_downlinked_events_are_retained_with_status(s02):
    sc, p, records = s02
    lost = [r for r in records if r.status != "delivered"]
    if not lost:
        pytest.skip("S02 orbital_edge downlinks every event in this build")
    t = timeline(sc, p, records)
    by = {e.event_id: e for e in t.events}
    for r in lost:
        e = by[r.event_id]
        assert e.outcome == "not_downlinked" and e.ground is None and e.space.delivery_completion_time is None


def test_space_durations_use_simulated_times_only(s02):
    sc, p, records = s02
    t = timeline(sc, p, records)
    for e in t.events:
        sp = e.space
        if sp.delivery_completion_time:
            a = datetime.fromisoformat(sp.availability_time.replace("Z", "+00:00"))
            b = datetime.fromisoformat(sp.delivery_completion_time.replace("Z", "+00:00"))
            assert sp.availability_to_delivery_s == pytest.approx((b - a).total_seconds())
            assert sp.within_sla == (b <= datetime.fromisoformat(sp.sla_deadline.replace("Z", "+00:00")))


def _ground_store(p, records):
    """Fill a store as the bridged ground hop does: one acknowledged event, one failed, one dead-lettered."""
    store = DeliveryStore()
    wall = datetime.now(timezone.utc).replace(microsecond=0)
    picked = [r for r in records if r.status == "delivered"][:3]
    for i, (r, end) in enumerate(zip(picked, ("acknowledged", "failed", "dead_letter"))):
        ev = project_space_hop(p.events[r.event_id], r, p.epoch)
        t0 = wall + timedelta(seconds=10 * i)
        store.insert_event(ev)
        did = f"d-{i}"
        status = {"acknowledged": "delivered", "failed": "failed", "dead_letter": "dead_letter"}[end]
        store.insert_delivery(delivery_id=did, event_id=ev.event_id, recipient="workflow:test",
                              url="http://127.0.0.1:9/h", priority_level=ev.derived.priority.level,
                              deadline=ev.derived.sla.deadline.at.isoformat(), status=status, attempts=2,
                              created_at=iso(t0), delivered_at=iso(t0 + timedelta(seconds=2)) if end == "acknowledged"
                              else None)
        for n in (1, 2):
            store.insert_attempt(delivery_id=did, attempt_no=n, started_at=iso(t0 + timedelta(seconds=n - 1)),
                                 finished_at=iso(t0 + timedelta(seconds=n - 0.5)),
                                 http_status=503 if n == 1 else (200 if end == "acknowledged" else 410),
                                 outcome="retryable_http" if n == 1 else ("success" if end == "acknowledged" else "gone"),
                                 error=None, duration_ms=500)
        store.audit(iso(t0), "test", "breaker_deferred", event_id=ev.event_id, delivery_id=did, detail={})
        hist = list(ev.lifecycle.history)
        times = ev.timestamps.model_dump()
        if end == "acknowledged":
            wf = Timestamp(at=t0 + timedelta(seconds=2), basis=TimeBasis.WALL_CLOCK)
            ak = Timestamp(at=t0 + timedelta(seconds=5), basis=TimeBasis.WALL_CLOCK)
            hist += [LifecycleTransition(state=S.WORKFLOW_ENTERED, at=wf), LifecycleTransition(state=S.ACKNOWLEDGED, at=ak)]
            times.update(workflow_entry_time=wf.model_dump(), acknowledgment_time=ak.model_dump())
            store.insert_ack(f"ack-{i}", ev.event_id, "workflow:test", iso(ak.at), None)
        else:
            hist += [LifecycleTransition(state=S.FAILED, at=Timestamp(at=t0 + timedelta(seconds=2),
                                                                       basis=TimeBasis.WALL_CLOCK))]
        new = ev.model_validate({**ev.model_dump(mode="python"), "timestamps": times,
                                 "lifecycle": {"state": hist[-1].state, "history": [h.model_dump() for h in hist]}})
        store.update_event(new)
    return store, picked


def test_ground_sections_join_delivery_rows_attempts_audit_and_ack(s02):
    sc, p, records = s02
    store, picked = _ground_store(p, records)
    t = timeline(sc, p, records, store=store)
    doc = json.loads(t.model_dump_json())
    validate_timeline(doc)
    by = {e["event_id"]: e for e in doc["events"]}
    outcomes = [by[r.event_id]["outcome"] for r in picked]
    assert outcomes == ["acknowledged", "failed", "dead_letter"]
    g = by[picked[0].event_id]["ground"]
    assert g["basis"] == "wall_clock" and g["acknowledgments"] == 1
    assert [a["attempt_no"] for a in g["deliveries"][0]["attempts"]] == [1, 2]
    assert g["deliveries"][0]["breaker_deferrals"] == 1
    assert g["enqueue_to_workflow_s"] == 2.0 and g["workflow_to_ack_s"] == 3.0
    assert g["audit_seqs"] and doc["run"]["ground_run"] is True
    # Every other downlinked event has no ground section yet.
    assert all(e["ground"] is None for eid, e in by.items() if eid not in {r.event_id for r in picked})


def test_csv_has_one_row_per_event_and_basis_prefixed_columns(s02):
    sc, p, records = s02
    store, _ = _ground_store(p, records)
    text = to_csv(timeline(sc, p, records, store=store))
    rows = list(csv.DictReader(io.StringIO(text)))
    assert len(rows) == len(records) and list(rows[0]) == CSV_COLUMNS
    timed = [c for c in CSV_COLUMNS if c.endswith(("_time", "_at", "_s", "_deadline"))]
    assert all(c.startswith(("space_", "ground_", "sla_")) for c in timed)
    assert {r["space_basis"] for r in rows} == {"simulated"}
    assert {r["ground_basis"] for r in rows} <= {"wall_clock", ""}


def test_build_is_deterministic_for_the_space_section(s02):
    sc, p, records = s02
    assert timeline(sc, p, records).model_dump_json() == timeline(sc, p, records).model_dump_json()


@pytest.mark.parametrize("mutate, message", [
    (lambda d: d["events"][0].__setitem__("space_to_ground_latency_s", 1.0), "cross-basis"),
    (lambda d: d["events"][0]["space"].__setitem__("end_to_end_s", 1.0), "cross-basis"),
    (lambda d: d["events"].append(copy.deepcopy(d["events"][0])), "duplicate event"),
    (lambda d: d["counts"].__setitem__("events", 1), "counts.events"),
    (lambda d: d["events"][0]["space"].__setitem__("queue_entry_time", "1999-01-01T00:00:00.000000Z"), "not in order"),
])
def test_validation_rejects_contract_violations(s02, mutate, message):
    sc, p, records = s02
    doc = json.loads(timeline(sc, p, records).model_dump_json())
    doc["events"].sort(key=lambda e: e["outcome"] != "downlinked")   # first event has a downlink
    mutate(doc)
    with pytest.raises(TimelineError, match=message):
        validate_timeline(doc)


def test_validation_rejects_ground_inconsistencies(s02):
    sc, p, records = s02
    store, picked = _ground_store(p, records)
    base = json.loads(timeline(sc, p, records, store=store).model_dump_json())
    idx = next(i for i, e in enumerate(base["events"]) if e["event_id"] == picked[0].event_id)

    def bad(fn, message):
        doc = copy.deepcopy(base)
        fn(doc["events"][idx])
        with pytest.raises(TimelineError, match=message):
            validate_timeline(doc)

    bad(lambda e: e["ground"].__setitem__("workflow_entry_time", None), "acknowledgment without workflow")
    bad(lambda e: e["ground"]["deliveries"][0]["attempts"].pop(0), "not consecutive")
    bad(lambda e: e["ground"].__setitem__("acknowledgment_time", "2000-01-01T00:00:00.000000Z"), "not in order")
    bad(lambda e: e.__setitem__("outcome", "not_downlinked"), "not_downlinked")
    bad(lambda e: e["ground"].__setitem__("enqueued_at", "2000-01-01T00:00:00.000000Z"), "ordering")
    other = next(i for i, e in enumerate(base["events"]) if e["event_id"] == picked[1].event_id)
    doc = copy.deepcopy(base)
    doc["events"][other]["ground"]["deliveries"][0]["delivery_id"] = "d-0"
    with pytest.raises(TimelineError, match="duplicate delivery"):
        validate_timeline(doc)


def test_committed_json_schema_matches_code():
    assert json.loads(SCHEMA_FILE.read_text(encoding="utf-8")) == json_schema(), \
        "regenerate poc/schemas/e2e_timeline.v1.0.schema.json from bridge.timeline.json_schema()"
