"""Deterministic engine tests on small hand-checkable cases (design/05)."""

from __future__ import annotations

import pytest

from orbital_edge.experiments.invariants import check_invariants
from orbital_edge.experiments.metrics import compute_metrics, nearest_rank
from orbital_edge.policies.scheduling import FifoPolicy, OrbitalEdgeParams, OrbitalEdgePolicy, PriorityOnlyPolicy
from orbital_edge.simulator.engine import effective_windows, run
from orbital_edge.simulator.types import ContactWindow, HandoffModel, LinkModel, Outage, SimEvent

R = 8000  # bits/s -> 1 byte per ms, so sizes in bytes equal durations in ms


def ev(eid, avail, size=100, level=3, deadline=None):
    return SimEvent(eid, avail, size, level, deadline)


def go(events, windows, link=LinkModel(), handoff=HandoffModel(), policy=None, outages=(), horizon=100_000, seed=1):
    return run(events, windows, outages, link, handoff, policy or FifoPolicy(), seed=seed, horizon_ms=horizon)


def rec(result, eid):
    return next(r for r in result.records if r.event_id == eid)


def test_single_event_exact_timing():
    r = go([ev("a", 0, 100)], [ContactWindow("W", 1000, 2000, R)])
    a = rec(r, "a")
    assert (a.first_tx_start_ms, a.completed_ms, a.status) == (1000, 1100, "delivered")
    assert a.bytes_transmitted == 100 and r.capacity_bytes == 1000


def test_no_transmission_outside_windows_and_backlog_waits():
    r = go([ev("a", 0, 100), ev("b", 0, 100)], [ContactWindow("W1", 0, 150, R), ContactWindow("W2", 500, 700, R)])
    # a completes at 100; b starts at 100, interrupted at 150 with 50 sent, resumes at 500
    b = rec(r, "b")
    assert (b.first_tx_start_ms, b.partial_interruptions, b.completed_ms, b.bytes_transmitted) == (100, 1, 550, 100)


def test_partial_restart_wastes_bytes():
    r = go([ev("a", 0, 100), ev("b", 0, 100)], [ContactWindow("W1", 0, 150, R), ContactWindow("W2", 500, 700, R)],
           link=LinkModel(partial_transmission="restart"))
    b = rec(r, "b")
    assert (b.completed_ms, b.bytes_transmitted) == (600, 150)


def test_message_larger_than_any_window_with_restart_never_completes():
    r = go([ev("a", 0, 300)], [ContactWindow(f"W{i}", i * 1000, i * 1000 + 200, R) for i in range(3)],
           link=LinkModel(partial_transmission="restart"), horizon=5000)
    assert rec(r, "a").status == "undelivered_at_horizon"


def test_outage_splits_window():
    eff = effective_windows([ContactWindow("W", 0, 1000, R)], [Outage(300, 400)], 10_000)
    assert [(w.window_id, w.start_ms, w.end_ms) for w in eff] == [("W.0", 0, 300), ("W.1", 400, 1000)]
    r = go([ev("a", 250, 100)], [ContactWindow("W", 0, 1000, R)], outages=[Outage(300, 400)])
    assert rec(r, "a").completed_ms == 450  # 50 before outage, 50 after


def test_overlapping_windows_rejected():
    with pytest.raises(ValueError, match="overlapping"):
        effective_windows([ContactWindow("A", 0, 100, R), ContactWindow("B", 50, 150, R)], [], 1000)


def test_overhead_counted():
    r = go([ev("a", 0, 100)], [ContactWindow("W", 0, 1000, R)], link=LinkModel(per_message_overhead_bytes=20))
    assert rec(r, "a").completed_ms == 120


def test_failures_use_common_random_numbers_across_policies():
    events = [ev(f"e{i}", 0, 10, level=1 + i % 4, deadline=10**6) for i in range(200)]
    w = [ContactWindow("W", 0, 100_000, R)]
    link = LinkModel(failure_probability=0.3, max_attempts=3)
    attempts = {}
    for pol in (FifoPolicy(), PriorityOnlyPolicy(), OrbitalEdgePolicy(OrbitalEdgeParams(60, 2, 2))):
        r = go(events, w, link=link, policy=pol)
        attempts[pol.name] = {x.event_id: (x.attempts, x.status) for x in r.records}
    assert attempts["fifo"] == attempts["priority_only"] == attempts["orbital_edge"]
    statuses = {s for _, s in attempts["fifo"].values()}
    assert statuses == {"delivered", "failed"}


def test_expired_drop_mode():
    r = go([ev("a", 0, 100), ev("b", 0, 100, deadline=50)], [ContactWindow("W", 0, 1000, R)],
           link=LinkModel(expired_handling="drop"))
    assert rec(r, "b").status == "expired_dropped"
    r2 = go([ev("a", 0, 100), ev("b", 0, 100, deadline=50)], [ContactWindow("W", 0, 1000, R)])
    assert rec(r2, "b").status == "delivered"  # deliver_late is the default


def test_horizon_and_late_arrivals_are_undelivered_not_lost():
    r = go([ev("a", 0, 100), ev("late", 9_000, 10)], [ContactWindow("W", 5_000, 5_050, R)], horizon=8_000)
    assert rec(r, "a").status == "undelivered_at_horizon" and rec(r, "a").partial_interruptions == 1
    assert rec(r, "late").status == "undelivered_at_horizon" and rec(r, "late").queue_entry_ms is None
    assert check_invariants(r, [ev("a", 0, 100), ev("late", 9_000, 10)], LinkModel(), "fifo")["all_passed"]


def test_webhook_handoff_retries_and_ack():
    h = HandoffModel(ground_processing_ms=10, webhook_failure_probability=0.5, webhook_max_attempts=3,
                     webhook_retry_backoff_ms=100, ack_delay_ms=5)
    r = go([ev(f"e{i}", 0, 1) for i in range(100)], [ContactWindow("W", 0, 10_000, R)], handoff=h)
    for x in r.records:
        assert 1 <= x.webhook_attempts <= 3
        if x.webhook_status == "acknowledged":
            assert x.workflow_entry_ms == x.completed_ms + 10 + (x.webhook_attempts - 1) * 100
            assert x.ack_ms == x.workflow_entry_ms + 5
        else:
            assert x.webhook_attempts == 3 and x.workflow_entry_ms is None
    assert {x.webhook_status for x in r.records} == {"acknowledged", "webhook_failed"}


def test_duplicate_event_ids_rejected():
    with pytest.raises(ValueError, match="duplicate"):
        go([ev("a", 0), ev("a", 1)], [ContactWindow("W", 0, 1000, R)])


def test_engine_is_deterministic():
    events = [ev(f"e{i:03d}", i * 7, 50 + i % 13, 1 + i % 4, i * 7 + 2000) for i in range(300)]
    w = [ContactWindow(f"W{i}", i * 3000, i * 3000 + 1000, R) for i in range(20)]
    pol = lambda: OrbitalEdgePolicy(OrbitalEdgeParams(1, 2, 2))  # noqa: E731
    a = go(events, w, policy=pol(), link=LinkModel(failure_probability=0.1), horizon=60_000)
    b = go(events, w, policy=pol(), link=LinkModel(failure_probability=0.1), horizon=60_000)
    assert [x.to_dict() for x in a.records] == [x.to_dict() for x in b.records]
    assert a.decisions == b.decisions


def test_nearest_rank_percentile():
    assert nearest_rank([], 50) is None
    assert nearest_rank([5], 95) == 5
    assert nearest_rank(list(range(1, 101)), 95) == 95
    assert nearest_rank([3, 1, 2, 4], 50) == 2


def test_metrics_count_undelivered_as_sla_miss_and_report_censoring():
    r = go([ev("a", 0, 100, deadline=10_000), ev("b", 0, 100, deadline=10_000)], [ContactWindow("W", 0, 150, R)],
           horizon=1000)
    m = compute_metrics(r)
    assert m["overall"]["sla"] == {"n": 2, "met": 1, "missed": 1, "rate": 0.5}
    assert m["overall"]["never_transmitted"] == 0  # b started, then interrupted
    assert m["status_counts"] == {"delivered": 1, "undelivered_at_horizon": 1}
    assert m["measurement"] == "simulated"


def test_heap_fast_path_equals_linear_scan():
    """Static-key policies use a heap in the engine; results must equal a full queue scan."""
    from orbital_edge.policies.scheduling import EdfPolicy

    class Scan:
        def __init__(self, inner):
            self.inner, self.name, self.version = inner, inner.name, inner.version
            self.time_invariant_key = False

        def select(self, queue, now, link):
            return self.inner.select(queue, now, link)

    events = [ev(f"e{i:03d}", (i * 37) % 5000, 40 + i % 17, 1 + i % 4, (i * 37) % 5000 + 3000) for i in range(400)]
    w = [ContactWindow(f"W{i}", i * 2500, i * 2500 + 700, R) for i in range(30)]
    link = LinkModel(failure_probability=0.1, expired_handling="drop")
    for pol in (FifoPolicy(), PriorityOnlyPolicy(), EdfPolicy()):
        a = go(events, w, link=link, policy=pol, horizon=80_000)
        b = go(events, w, link=link, policy=Scan(pol), horizon=80_000)
        assert a.decisions == b.decisions and [x.to_dict() for x in a.records] == [x.to_dict() for x in b.records]
        assert [(s.queued_events, s.queued_bytes) for s in a.backlog] == [(s.queued_events, s.queued_bytes)
                                                                         for s in b.backlog]
