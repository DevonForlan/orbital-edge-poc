"""Slice 4.2 of Issue #4: simulator -> space hop -> DeliveryService.enqueue_event -> loopback webhook.

The space hop is a controlled simulation result (basis ``simulated``); the ground hop is a
LOCAL_MEASUREMENT over real loopback HTTP to the local mock receiver (basis ``wall_clock``).
The two bases are only checked for ordering: no duration across them exists anywhere.
"""

from __future__ import annotations

import itertools
import json
import time
from datetime import datetime, timezone

import jsonschema
import pytest

from orbital_edge.bridge import project_space_hop
from orbital_edge.delivery import signing
from orbital_edge.delivery.clock import ManualClock, SystemClock, parse_iso
from orbital_edge.delivery.config import DeliveryConfig, Endpoint, RetryPolicy
from orbital_edge.delivery.dispatcher import BackgroundDispatcher
from orbital_edge.delivery.local_server import LocalServer
from orbital_edge.delivery.mock_receiver import MockReceiver
from orbital_edge.delivery.service import DeliveryError, DeliveryService, delivery_id_for
from orbital_edge.delivery.store import DeliveryStore
from orbital_edge.events.factory import finalize_event
from orbital_edge.events.lifecycle import validate_history
from orbital_edge.events.model import EventObject, TimeBasis
from orbital_edge.events.model import LifecycleState as S
from orbital_edge.experiments import runner
from orbital_edge.experiments.scenario import load_scenario
from orbital_edge.policies.priority_rules import load_priority_policy

from conftest import POC_ROOT

POLICY = load_priority_policy(POC_ROOT / "policies" / "wildfire_priority_v0.1.0.json")
RECIPIENTS = ("workflow:duty-officer-alerts", "workflow:operations-dashboard", "workflow:batch-archive")
SPACE_TIMES = ("queue_entry_time", "scheduled_time", "delivery_completion_time")
_names = itertools.count()


@pytest.fixture(scope="module")
def s01():
    s = load_scenario(POC_ROOT / "scenarios" / "S01_normal_workload.json")
    p = runner.prepare(s)
    result, _ = runner.simulate(p, s, "orbital_edge")
    projected = [project_space_hop(p.events[r.event_id], r, p.epoch) for r in result.records]
    origin = {"scenario_id": s.scenario_id, "seed": s.seed, "policy": "orbital_edge", "fingerprint": p.fingerprint}
    return [e for e in projected if e is not None], origin


@pytest.fixture(scope="module")
def event_schema():
    return json.loads((POC_ROOT / "schemas" / "event_object.v0.1.0.schema.json").read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def receiver():
    rx = MockReceiver({}, {})
    with LocalServer(rx.app()) as srv:
        yield rx, srv


@pytest.fixture
def clock():
    return ManualClock(datetime.now(timezone.utc).replace(microsecond=0))


@pytest.fixture
def make_service(receiver, clock):
    rx, srv = receiver
    rx.now_fn = lambda: clock.now().timestamp()

    def _make(behaviors: dict[str, str] | None = None, *, retry: RetryPolicy | None = None,
              store: DeliveryStore | None = None, svc_clock=None, recipients=RECIPIENTS):
        eps, names = [], {}
        for recipient in recipients:
            name = f"br{next(_names)}"
            rx.secrets[name] = signing.new_secret()
            rx.behaviors[name] = (behaviors or {}).get(recipient, "ok")
            names[recipient] = name
            eps.append(Endpoint(recipient=recipient, url=srv.url(f"/hooks/{name}"), secret=rx.secrets[name]))
        cfg = DeliveryConfig(endpoints=eps, retry=retry or RetryPolicy())
        return DeliveryService(store or DeliveryStore(), cfg, POLICY, clock=svc_clock or clock), names
    return _make


def drive(svc: DeliveryService, clock: ManualClock, rounds: int = 20) -> None:
    for _ in range(rounds):
        svc.dispatch_due(limit=1000)
        nxt = svc.store.next_due_at()
        if nxt is None:
            return
        clock.advance(max(0.0, (parse_iso(nxt) - clock.now()).total_seconds()) + 0.001)


def space_part(ev: EventObject) -> tuple:
    return (tuple(getattr(ev.timestamps, n) for n in SPACE_TIMES), ev.delivery.attempts,
            ev.delivery.partial_interruptions, ev.integrity.core_sha256)


def actions(svc: DeliveryService, event_id: str | None = None) -> list[str]:
    return [e["action"] for e in svc.store.audit_entries(event_id)]


# ------------------------------------------------------------------ real loopback E2E


def test_s01_end_to_end_over_loopback(s01, make_service, clock, receiver, event_schema):
    events, origin = s01
    assert len(events) == 150
    svc, names = make_service()
    for ev in events:
        out, dup = svc.enqueue_event(ev, origin=origin)
        assert not dup and out.lifecycle.state is S.DELIVERED
    drive(svc, clock)
    rx, _ = receiver
    expected_posts = sum(len(ev.derived.routing.recipients) for ev in events)
    assert sum(len(rx.inbox.get(n, [])) for n in names.values()) == expected_posts

    for ev in events:
        got = svc.store.get_event(ev.event_id)
        assert got.lifecycle.state is S.WORKFLOW_ENTERED
        validate_history([h.state for h in got.lifecycle.history])
        n = len(ev.lifecycle.history)
        assert got.lifecycle.history[:n] == ev.lifecycle.history       # space hop kept verbatim
        assert [h.state for h in got.lifecycle.history[n:]] == [S.WORKFLOW_ENTERED]
        assert got.lifecycle.history[-1].at.basis is TimeBasis.WALL_CLOCK
        assert space_part(got) == space_part(ev)                       # simulated times untouched
        assert got.delivery.channel == "simulated_link"
        assert got.delivery.webhook_attempts == len(ev.derived.routing.recipients)
        assert got.timestamps.workflow_entry_time.basis is TimeBasis.WALL_CLOCK
        jsonschema.validate(got.model_dump(mode="json"), event_schema, cls=jsonschema.Draft202012Validator)
        report = svc.delivery_report(ev.event_id)
        assert {d["status"] for d in report["deliveries"]} == {"delivered"}

    # Acknowledge through the existing path.
    first = events[0]
    acked, dup = svc.acknowledge(first.event_id, first.derived.routing.recipients[0])
    assert not dup and acked.lifecycle.state is S.ACKNOWLEDGED
    assert acked.timestamps.acknowledgment_time.basis is TimeBasis.WALL_CLOCK

    assert svc.store.verify_audit()["valid"]
    acts = actions(svc)
    assert acts.count("event_bridged") == len(events)
    bridged = next(e for e in svc.store.audit_entries(first.event_id) if e["action"] == "event_bridged")
    assert bridged["detail"]["origin"] == origin
    assert {v["basis"] for v in bridged["detail"]["space_hop"].values()} == {"simulated"}


def test_no_cross_basis_duration_is_recorded(s01, make_service, clock):
    events, origin = s01
    svc, _ = make_service()
    for ev in events[:5]:
        svc.enqueue_event(ev, origin=origin)
    drive(svc, clock)
    banned = ("latency", "duration", "elapsed", "space_to_ground", "end_to_end", "cross_basis")
    for e in svc.store.audit_entries():
        if e["action"] in ("event_bridged", "lifecycle", "bridge_duplicate"):
            flat = json.dumps(e["detail"])
            assert not any(b in flat for b in banned), e


def test_background_dispatcher_with_system_clock(s01, make_service, receiver):
    events, origin = s01
    rx, _ = receiver
    rx.now_fn = time.time
    svc, _ = make_service(svc_clock=SystemClock())
    d = BackgroundDispatcher(svc)
    d.start()
    try:
        for ev in events[:6]:
            svc.enqueue_event(ev, origin=origin)
        deadline = time.monotonic() + 20
        while time.monotonic() < deadline:
            if all(svc.store.get_event(ev.event_id).lifecycle.state is S.WORKFLOW_ENTERED for ev in events[:6]):
                break
            time.sleep(0.05)
    finally:
        assert d.stop(10)
    states = {svc.store.get_event(ev.event_id).lifecycle.state for ev in events[:6]}
    assert states == {S.WORKFLOW_ENTERED}, states


# ------------------------------------------------------------------ idempotency / conflict


def test_re_enqueue_is_idempotent_and_never_rolls_back(s01, make_service, clock, receiver):
    events, origin = s01
    ev = next(e for e in events if len(e.derived.routing.recipients) == 2)
    svc, names = make_service()
    svc.enqueue_event(ev, origin=origin)
    again, dup = svc.enqueue_event(ev, origin=origin)
    assert dup and again.lifecycle.state is S.DELIVERED
    assert len(svc.store.deliveries_for(ev.event_id)) == 2
    drive(svc, clock)
    rx, _ = receiver
    assert sum(len(rx.inbox.get(names[r], [])) for r in ev.derived.routing.recipients) == 2
    later, dup = svc.enqueue_event(ev, origin=origin)
    assert dup and later.lifecycle.state is S.WORKFLOW_ENTERED      # ground state is never rolled back
    assert svc.store.due_deliveries("9999-12-31T00:00:00+00:00", 10) == []
    assert actions(svc, ev.event_id).count("bridge_duplicate") == 2
    assert actions(svc, ev.event_id).count("event_bridged") == 1
    assert svc.store.verify_audit()["valid"]


def test_same_id_with_different_core_is_a_conflict(s01, make_service):
    events, origin = s01
    ev = next(e for e in events if e.derived.routing.recipients == ["workflow:operations-dashboard"])
    svc, _ = make_service()
    svc.enqueue_event(ev, origin=origin)
    routing = ev.derived.routing.model_copy(update={"recipients": ["workflow:batch-archive"]})
    other = finalize_event(ev.model_copy(update={"derived": ev.derived.model_copy(update={"routing": routing})}))
    assert other.event_id == ev.event_id and other.integrity.core_sha256 != ev.integrity.core_sha256
    with pytest.raises(DeliveryError) as exc:
        svc.enqueue_event(other, origin=origin)
    assert (exc.value.status, exc.value.reason) == (409, "bridge_conflict")
    assert svc.store.get_event(ev.event_id).integrity.core_sha256 == ev.integrity.core_sha256
    assert "bridge_conflict" in actions(svc, ev.event_id)


def test_tampered_core_is_refused(s01, make_service):
    events, origin = s01
    ev = events[0]
    routing = ev.derived.routing.model_copy(update={"recipients": ["workflow:batch-archive"]})
    tampered = ev.model_copy(update={"derived": ev.derived.model_copy(update={"routing": routing})})  # hash not updated
    svc, _ = make_service()
    with pytest.raises(DeliveryError) as exc:
        svc.enqueue_event(tampered, origin=origin)
    assert (exc.value.status, exc.value.reason, exc.value.detail["error"]) == (422, "bridge_invalid",
                                                                                "integrity_mismatch")
    assert svc.store.get_event(ev.event_id) is None


# ------------------------------------------------------------------ refusals


def test_refuses_events_without_a_simulated_space_hop(s01, make_service):
    events, origin = s01
    s = load_scenario(POC_ROOT / "scenarios" / "S01_normal_workload.json")
    prioritized = runner.prepare(s).events[events[0].event_id]
    svc, _ = make_service()
    with pytest.raises(DeliveryError) as exc:
        svc.enqueue_event(prioritized, origin=origin)
    assert exc.value.detail["error"] == "state_not_delivered:prioritized"

    webhook = finalize_event(events[1].model_copy(update={
        "delivery": events[1].delivery.model_copy(update={"channel": "webhook"})}))
    with pytest.raises(DeliveryError) as exc:
        svc.enqueue_event(webhook, origin=origin)
    assert exc.value.detail["error"] == "channel_not_simulated_link"
    assert svc.store.list_deliveries() == []
    refused = [e for e in svc.store.audit_entries() if e["action"] == "bridge_refused"]
    assert [e["detail"]["reason"] for e in refused] == ["state_not_delivered:prioritized",
                                                        "channel_not_simulated_link"]


def test_ordering_refusal_when_space_hop_ends_after_ground_start(s01, make_service):
    events, origin = s01
    ev = events[-1]
    done = ev.timestamps.delivery_completion_time.at
    early = ManualClock(done.replace(microsecond=0).astimezone(timezone.utc))
    early.advance(-1.0)                                    # ground start 1 s before the simulated completion
    svc, _ = make_service(svc_clock=early)
    with pytest.raises(DeliveryError) as exc:
        svc.enqueue_event(ev, origin=origin)
    assert (exc.value.status, exc.value.reason) == (409, "bridge_ordering")
    assert svc.store.get_event(ev.event_id) is None and svc.store.list_deliveries() == []
    assert actions(svc, ev.event_id) == ["bridge_refused"]
    assert "duration" not in json.dumps(svc.store.audit_entries(ev.event_id)[0]["detail"])


# ------------------------------------------------------------------ ground failures


@pytest.mark.parametrize("behavior,status", [("always:503", "failed"), ("gone", "dead_letter"),
                                             ("always:400", "failed")])
def test_failure_endpoint_fails_the_ground_hop_only(s01, make_service, clock, behavior, status):
    events, origin = s01
    ev = next(e for e in events if e.derived.routing.recipients == ["workflow:operations-dashboard"])
    svc, _ = make_service({"workflow:operations-dashboard": behavior},
                          retry=RetryPolicy(max_attempts=3, base_backoff_s=0.01, max_backoff_s=0.05))
    svc.enqueue_event(ev, origin=origin)
    drive(svc, clock)
    got = svc.store.get_event(ev.event_id)
    assert got.lifecycle.state is S.FAILED
    assert [h.state for h in got.lifecycle.history[-2:]] == [S.DELIVERED, S.FAILED]
    assert got.lifecycle.history[-2].at.basis is TimeBasis.SIMULATED
    assert got.lifecycle.history[-1].at.basis is TimeBasis.WALL_CLOCK
    assert space_part(got) == space_part(ev)
    (row,) = svc.store.deliveries_for(ev.event_id)
    assert row["status"] == status
    assert got.delivery.webhook_attempts == row["attempts"] and got.delivery.channel == "simulated_link"
    assert svc.store.verify_audit()["valid"]


def test_retry_then_success(s01, make_service, clock):
    events, origin = s01
    ev = next(e for e in events if e.derived.routing.recipients == ["workflow:operations-dashboard"])
    svc, _ = make_service({"workflow:operations-dashboard": "fail:2:503"},
                          retry=RetryPolicy(max_attempts=5, base_backoff_s=0.01, max_backoff_s=0.05))
    svc.enqueue_event(ev, origin=origin)
    drive(svc, clock)
    got = svc.store.get_event(ev.event_id)
    assert got.lifecycle.state is S.WORKFLOW_ENTERED and got.delivery.webhook_attempts == 3


def test_unconfigured_recipient_fails_immediately(s01, make_service):
    events, origin = s01
    ev = next(e for e in events if e.derived.routing.recipients == ["workflow:batch-archive"])
    svc, _ = make_service(recipients=("workflow:operations-dashboard",))
    out, _ = svc.enqueue_event(ev, origin=origin)
    assert out.lifecycle.state is S.FAILED
    assert svc.store.get_delivery(delivery_id_for(ev.event_id, "workflow:batch-archive"))["status"] == "failed"


# ------------------------------------------------------------------ restart


def test_restart_keeps_bridged_state(s01, make_service, clock, receiver, tmp_path):
    events, origin = s01
    ev = next(e for e in events if len(e.derived.routing.recipients) == 2)
    path = str(tmp_path / "bridge.sqlite")
    svc, names = make_service(store=DeliveryStore(path))
    svc.enqueue_event(ev, origin=origin)
    svc.close()
    svc.store.conn.close()

    svc2 = DeliveryService(DeliveryStore(path), svc.config, POLICY, clock=clock)
    _, dup = svc2.enqueue_event(ev, origin=origin)
    assert dup
    drive(svc2, clock)
    assert svc2.store.get_event(ev.event_id).lifecycle.state is S.WORKFLOW_ENTERED
    rx, _ = receiver
    assert sum(len(rx.inbox.get(names[r], [])) for r in ev.derived.routing.recipients) == 2
    assert svc2.store.verify_audit()["valid"]
