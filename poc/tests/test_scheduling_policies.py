"""Scheduler policy invariants on hand-built queues (design/07 section 3)."""

from __future__ import annotations

import pytest

from orbital_edge.events.lifecycle import LifecycleError, validate_history
from orbital_edge.events.model import LifecycleState as S
from orbital_edge.policies.scheduling import (
    EdfPolicy,
    FifoPolicy,
    OrbitalEdgeParams,
    OrbitalEdgePolicy,
    PriorityOnlyPolicy,
)
from orbital_edge.simulator.types import LinkView, QueueEntry, SimEvent

LINK = LinkView(rate_bps=8000, window_end_ms=10**9)  # 1 byte/ms
OE = OrbitalEdgeParams(aging_step_s=100, max_promotion_levels=2, floor_level=2, demote_unmeetable=True)


def q(eid, avail, level, deadline=None, size=100) -> QueueEntry:
    return QueueEntry(SimEvent(eid, avail, size, level, deadline), remaining_bytes=size, queue_entry_ms=avail)


def test_fifo_picks_earliest_available_ignoring_priority():
    queue = (q("b", 5, 1), q("a", 1, 4))
    assert FifoPolicy().select(queue, 10, LINK).event.event_id == "a"


def test_strict_priority_then_fifo_within_level():
    queue = (q("x", 1, 3), q("y", 9, 1), q("z", 2, 1))
    assert PriorityOnlyPolicy().select(queue, 10, LINK).event.event_id == "z"


def test_tie_break_is_event_id_and_total():
    queue = (q("b", 1, 2), q("a", 1, 2))
    for pol in (FifoPolicy(), PriorityOnlyPolicy(), OrbitalEdgePolicy(OE), EdfPolicy()):
        assert pol.select(queue, 1, LINK).event.event_id == "a"
        assert pol.select(tuple(reversed(queue)), 1, LINK).event.event_id == "a"


def test_aging_promotes_but_never_demotes():
    """Regression: aging once raised level 1 to floor_level 2 (found in S02 debugging)."""
    pol = OrbitalEdgePolicy(OE)
    crit = q("c", 0, 1)
    for now in (0, 50_000, 10**9):
        assert pol.effective_level(crit, now) == 1
    low = q("l", 0, 4)
    assert pol.effective_level(low, 0) == 4
    assert pol.effective_level(low, 100_000) == 3      # one aging step
    assert pol.effective_level(low, 10**9) == 2        # capped by max_promotion and floor


def test_aged_event_never_overtakes_critical():
    pol = OrbitalEdgePolicy(OE)
    queue = (q("old_low", 0, 4, deadline=10**9), q("new_crit", 999_000, 1, deadline=10**9))
    assert pol.select(queue, 1_000_000, LINK).event.event_id == "new_crit"


def test_aging_prevents_starvation_vs_strict_priority():
    queue = (q("old_low", 0, 4, deadline=10**9), q("fresh_l3", 999_000, 3, deadline=10**9))
    assert PriorityOnlyPolicy().select(queue, 1_000_000, LINK).event.event_id == "fresh_l3"
    assert OrbitalEdgePolicy(OE).select(queue, 1_000_000, LINK).event.event_id == "old_low"


def test_edf_within_level_and_unmeetable_demoted():
    pol = OrbitalEdgePolicy(OE)
    # both level 1; "late" deadline already passed -> unmeetable -> served after meetable "ok"
    queue = (q("late", 0, 1, deadline=50), q("ok", 0, 1, deadline=5_000))
    assert pol.select(queue, 100, LINK).event.event_id == "ok"
    no_demote = OrbitalEdgePolicy(OrbitalEdgeParams(100, 2, 2, demote_unmeetable=False))
    assert no_demote.select(queue, 100, LINK).event.event_id == "late"


def test_unmeetable_uses_transmission_time():
    pol = OrbitalEdgePolicy(OE)
    tight = q("tight", 0, 1, deadline=150, size=100)  # finishes at now+100
    assert not pol._unmeetable(tight, 50, LINK)
    assert pol._unmeetable(tight, 51, LINK)


def test_policies_do_not_mutate_queue():
    queue = (q("a", 1, 2, 100), q("b", 2, 1, 50))
    before = [(e.remaining_bytes, e.attempts, e.first_tx_start_ms) for e in queue]
    for pol in (FifoPolicy(), PriorityOnlyPolicy(), OrbitalEdgePolicy(OE), EdfPolicy()):
        pol.select(queue, 10, LINK)
    assert before == [(e.remaining_bytes, e.attempts, e.first_tx_start_ms) for e in queue]


def test_empty_queue_raises():
    with pytest.raises(ValueError):
        FifoPolicy().select((), 0, LINK)


def test_lifecycle_transitions():
    validate_history([S.CREATED, S.VALIDATED, S.PRIORITIZED, S.QUEUED, S.TRANSMITTING, S.QUEUED, S.TRANSMITTING,
                      S.DELIVERED, S.WORKFLOW_ENTERED, S.ACKNOWLEDGED])
    validate_history([S.CREATED, S.REJECTED])
    for bad in ([S.VALIDATED], [S.CREATED, S.QUEUED], [S.CREATED, S.VALIDATED, S.PRIORITIZED, S.QUEUED,
                                                      S.ACKNOWLEDGED]):
        with pytest.raises(LifecycleError):
            validate_history(bad)


def test_inlined_orbital_edge_select_equals_sort_key_min():
    import random

    rnd = random.Random(7)
    for params in (OE, OrbitalEdgeParams(30, 3, 1, False), OrbitalEdgeParams(1, 1, 3, True)):
        pol = OrbitalEdgePolicy(params)
        for trial in range(200):
            queue = tuple(
                QueueEntry(SimEvent(f"e{i}", rnd.randrange(0, 100_000), 50, rnd.randint(1, 4),
                                    rnd.choice([None, rnd.randrange(0, 300_000)])),
                           remaining_bytes=rnd.randint(1, 5000), queue_entry_ms=0)
                for i in range(rnd.randint(1, 30)))
            now = rnd.randrange(0, 400_000)
            link = LinkView(rate_bps=rnd.choice([800, 8000, 64000]), window_end_ms=now + 1000)
            expected = min(queue, key=lambda e: pol.sort_key(e, now, link))
            assert pol.select(queue, now, link) is expected
