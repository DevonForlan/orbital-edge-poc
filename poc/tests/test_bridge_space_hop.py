"""Slice 4.1 of Issue #4: space-hop-only projection (design/11 section 2.2).

Runs the unchanged deterministic simulator. Every value is a controlled simulation
result (MEASURED_SIMULATION_RESULT under CONTROLLED_ASSUMPTIONs), not a mission
measurement.
"""

from __future__ import annotations

import dataclasses
import json
from datetime import datetime, timedelta, timezone

import jsonschema
import pytest

from orbital_edge.bridge import BridgeOrderingError, check_ground_start_order, project_space_hop
from orbital_edge.events.lifecycle import validate_history
from orbital_edge.events.model import LifecycleState as S
from orbital_edge.events.model import TimeBasis, Timestamp
from orbital_edge.experiments import runner
from orbital_edge.experiments.scenario import load_scenario

from conftest import POC_ROOT

SPACE_HOP = [S.QUEUED, S.TRANSMITTING, S.DELIVERED]
NOT_DOWNLINKED = ("failed", "expired_dropped", "undelivered_at_horizon")


def run(name: str, policy: str = "orbital_edge"):
    s = load_scenario(POC_ROOT / "scenarios" / name)
    p = runner.prepare(s)
    result, _ = runner.simulate(p, s, policy)
    return p, result.records


@pytest.fixture(scope="module")
def s01():
    return run("S01_normal_workload.json")


@pytest.fixture(scope="module")
def event_schema():
    return json.loads((POC_ROOT / "schemas" / "event_object.v0.1.0.schema.json").read_text(encoding="utf-8"))


def test_s01_delivered_records_project_to_legal_simulated_space_hop(s01, event_schema):
    p, records = s01
    delivered = [r for r in records if r.status == "delivered"]
    assert delivered
    for r in delivered:
        ev = p.events[r.event_id]
        out = project_space_hop(ev, r, p.epoch)
        assert out is not None and out.lifecycle.state is S.DELIVERED
        validate_history([h.state for h in out.lifecycle.history])
        n = len(ev.lifecycle.history)
        assert out.lifecycle.history[:n] == ev.lifecycle.history
        appended = out.lifecycle.history[n:]
        assert [h.state for h in appended] == SPACE_HOP
        assert all(h.at.basis is TimeBasis.SIMULATED for h in appended)
        t = out.timestamps
        for name in ("queue_entry_time", "scheduled_time", "delivery_completion_time"):
            assert getattr(t, name).basis is TimeBasis.SIMULATED
        # The ground hop is not projected: no workflow entry or acknowledgment yet.
        assert t.workflow_entry_time is None and t.acknowledgment_time is None
        assert out.delivery.attempts == r.attempts and out.delivery.partial_interruptions == r.partial_interruptions
        jsonschema.validate(out.model_dump(mode="json"), event_schema, cls=jsonschema.Draft202012Validator)


def test_equivalent_to_apply_record_truncated_at_delivered(s01):
    p, records = s01
    for r in (r for r in records if r.status == "delivered"):
        ev = p.events[r.event_id]
        out = project_space_hop(ev, r, p.epoch)
        full = runner.apply_record(ev, r, p.epoch)
        states = [h.state for h in full.lifecycle.history]
        assert out.lifecycle.history == full.lifecycle.history[:states.index(S.DELIVERED) + 1]
        for name in ("queue_entry_time", "scheduled_time", "delivery_completion_time"):
            assert getattr(out.timestamps, name) == getattr(full.timestamps, name)
        assert out.delivery.webhook_attempts == ev.delivery.webhook_attempts  # simulated webhook ignored


def test_projection_is_pure(s01):
    p, records = s01
    r = next(r for r in records if r.status == "delivered")
    ev = p.events[r.event_id]
    before = ev.model_dump(mode="json")
    a, b = project_space_hop(ev, r, p.epoch), project_space_hop(ev, r, p.epoch)
    assert ev.model_dump(mode="json") == before
    assert a.model_dump(mode="json") == b.model_dump(mode="json")


@pytest.mark.parametrize("status", NOT_DOWNLINKED)
def test_not_downlinked_records_return_none(s01, status):
    p, records = s01
    r = next(r for r in records if r.status == "delivered")
    assert project_space_hop(p.events[r.event_id], dataclasses.replace(r, status=status), p.epoch) is None


def test_congested_run_bridges_exactly_the_downlinked_events():
    p, records = run("S02_congestion.json")
    out = [project_space_hop(p.events[r.event_id], r, p.epoch) for r in records]
    assert sum(o is not None for o in out) == sum(r.status == "delivered" for r in records)
    assert all(o is None for o, r in zip(out, records) if r.status in NOT_DOWNLINKED)


def test_s10_firms_replay_projects_one_event_per_delivered_record(event_schema):
    p, records = run("S10_public_dataset_replay.json")
    assert records and len({r.event_id for r in records}) == len(records)
    out = [o for o in (project_space_hop(p.events[r.event_id], r, p.epoch) for r in records) if o is not None]
    assert len(out) == sum(r.status == "delivered" for r in records)
    assert all(o.lifecycle.state is S.DELIVERED for o in out)
    for o in out[:50]:  # contract check on a sample; the projection code path is identical for all
        jsonschema.validate(o.model_dump(mode="json"), event_schema, cls=jsonschema.Draft202012Validator)


def test_rejects_mismatched_record_or_wrong_start_state(s01):
    p, records = s01
    r1, r2 = [r for r in records if r.status == "delivered"][:2]
    with pytest.raises(ValueError, match="does not belong"):
        project_space_hop(p.events[r1.event_id], r2, p.epoch)
    once = project_space_hop(p.events[r1.event_id], r1, p.epoch)
    with pytest.raises(ValueError, match="starts from 'prioritized'"):
        project_space_hop(once, r1, p.epoch)


def test_ground_start_ordering_is_validated_without_a_cross_basis_metric(s01):
    p, records = s01
    r = next(r for r in records if r.status == "delivered")
    ev = project_space_hop(p.events[r.event_id], r, p.epoch)
    done = ev.timestamps.delivery_completion_time.at
    assert check_ground_start_order(ev, Timestamp(at=done, basis=TimeBasis.WALL_CLOCK)) is None
    assert check_ground_start_order(ev, Timestamp(at=datetime.now(timezone.utc), basis=TimeBasis.WALL_CLOCK)) is None
    with pytest.raises(BridgeOrderingError, match="after the ground start"):
        check_ground_start_order(ev, Timestamp(at=done - timedelta(milliseconds=1), basis=TimeBasis.WALL_CLOCK))
    with pytest.raises(BridgeOrderingError, match="basis 'wall_clock'"):
        check_ground_start_order(ev, Timestamp(at=done, basis=TimeBasis.SIMULATED))
    with pytest.raises(BridgeOrderingError, match="no simulated space-hop completion"):
        check_ground_start_order(p.events[r.event_id], Timestamp(at=done, basis=TimeBasis.WALL_CLOCK))
