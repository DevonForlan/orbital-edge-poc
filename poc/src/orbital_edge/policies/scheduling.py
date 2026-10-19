"""Scheduling policies under test (spec/04_BASELINE_DEFINITION.md).

A policy only chooses *which queued entry is transmitted next*. It sees the same
queue, the same sizes, the same priority levels and the same deadlines under
every policy; it cannot change payloads, capacity or the workload. Ties are
always broken by (available_at_ms, event_id) so every policy is a total order
and results are deterministic.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, replace
from typing import Protocol

from orbital_edge.simulator.types import LinkView, QueueEntry


class SchedulingPolicy(Protocol):
    name: str
    version: str

    def sort_key(self, entry: QueueEntry, now_ms: int, link: LinkView) -> tuple: ...

    def select(self, queue: Sequence[QueueEntry], now_ms: int, link: LinkView) -> QueueEntry: ...


class _Base:
    name = "base"
    version = "0.0.0"
    # True if sort_key ignores now_ms and link: the engine may then keep a heap
    # instead of scanning the queue. Selection result is identical either way.
    time_invariant_key = False

    def sort_key(self, entry: QueueEntry, now_ms: int, link: LinkView) -> tuple:  # pragma: no cover - abstract
        raise NotImplementedError

    def select(self, queue: Sequence[QueueEntry], now_ms: int, link: LinkView) -> QueueEntry:
        if not queue:
            raise ValueError("select() called on an empty queue")
        return min(queue, key=lambda e: self.sort_key(e, now_ms, link))

    def describe(self) -> dict:
        return {"name": self.name, "version": self.version}


class FifoPolicy(_Base):
    """Baseline: first available, first served. Ignores priority and deadline."""

    name = "fifo"
    version = "0.1.0"
    time_invariant_key = True

    def sort_key(self, e: QueueEntry, now_ms: int, link: LinkView) -> tuple:
        return (e.event.available_at_ms, e.event.event_id)


class PriorityOnlyPolicy(_Base):
    """Baseline: strict priority by level, FIFO within a level. No aging, no deadlines."""

    name = "priority_only"
    version = "0.1.0"
    time_invariant_key = True

    def sort_key(self, e: QueueEntry, now_ms: int, link: LinkView) -> tuple:
        return (e.event.priority_level, e.event.available_at_ms, e.event.event_id)


class EdfPolicy(_Base):
    """Ablation reference (not a required baseline): earliest deadline first, ignoring
    priority level. Non-preemptive EDF is not optimal in general (Jeffay et al. 1991)
    and degrades under overload (Buttazzo et al. 1995); it is included only to
    attribute effects inside the Orbital Edge policy."""

    name = "edf"
    version = "0.1.0"
    time_invariant_key = True

    def sort_key(self, e: QueueEntry, now_ms: int, link: LinkView) -> tuple:
        deadline = e.event.deadline_ms if e.event.deadline_ms is not None else 2**62
        return (deadline, e.event.available_at_ms, e.event.event_id)


@dataclass(frozen=True)
class OrbitalEdgeParams:
    aging_step_s: int
    max_promotion_levels: int
    floor_level: int = 1
    demote_unmeetable: bool = True  # "feasibility-aware selection"
    aging_enabled: bool = True  # starvation prevention
    deadline_order: bool = True  # "SLA-aware selection": EDF within an effective level


# Mechanism ablations of the Orbital Edge policy (Phase 5). Each variant switches off
# exactly the named mechanism(s); everything else is identical code.
ABLATIONS: dict[str, dict] = {
    "orbital_edge": {},
    "oe_no_aging": {"aging_enabled": False},
    "oe_no_sla_order": {"deadline_order": False},
    "oe_no_feasibility": {"demote_unmeetable": False},
    # Priority level, then EDF inside the level; no aging, no feasibility demotion.
    "priority_edf": {"aging_enabled": False, "demote_unmeetable": False},
}


class OrbitalEdgePolicy(_Base):
    """Policy under test (v0.1): priority with aging, then earliest deadline.

    1. effective_level = min(level, max(floor, level - min(max_promotion, wait // aging_step)))
       (aging = starvation prevention)
    2. entries whose deadline can no longer be met even if sent now are ranked
       after meetable entries of the same effective level (avoids the EDF
       "domino effect" under overload). They are still delivered, never dropped
       by the policy.
    3. earliest deadline first, then (available_at_ms, event_id).
    """

    name = "orbital_edge"
    version = "0.1.0"

    def __init__(self, params: OrbitalEdgeParams, name: str = "orbital_edge") -> None:
        self.params = params
        self.name = name
        # Without aging and feasibility demotion the key no longer depends on time.
        self.time_invariant_key = not params.aging_enabled and not params.demote_unmeetable

    def effective_level(self, e: QueueEntry, now_ms: int) -> int:
        if not self.params.aging_enabled:
            return e.event.priority_level
        wait_s = max(0, now_ms - e.event.available_at_ms) // 1000
        promo = min(self.params.max_promotion_levels, wait_s // self.params.aging_step_s)
        # Aging only promotes: never below the base level, never above floor_level.
        base = e.event.priority_level
        return min(base, max(self.params.floor_level, base - promo))

    def _unmeetable(self, e: QueueEntry, now_ms: int, link: LinkView) -> bool:
        """True if the entry cannot finish by its deadline even if started now at the
        current rate. If every window has the same rate this is exact (gaps only
        delay completion); with heterogeneous window rates it is a heuristic."""
        if not self.params.demote_unmeetable or e.event.deadline_ms is None:
            return False
        finish_ms = now_ms + (e.remaining_bytes * 8000 + link.rate_bps - 1) // link.rate_bps
        return finish_ms > e.event.deadline_ms

    def sort_key(self, e: QueueEntry, now_ms: int, link: LinkView) -> tuple:
        deadline = e.event.deadline_ms if e.event.deadline_ms is not None else 2**62
        return (
            self.effective_level(e, now_ms),
            1 if self._unmeetable(e, now_ms, link) else 0,
            deadline if self.params.deadline_order else 0,
            e.event.available_at_ms,
            e.event.event_id,
        )

    def select(self, queue: Sequence[QueueEntry], now_ms: int, link: LinkView) -> QueueEntry:
        """Same result as min(queue, key=sort_key); inlined because it runs per decision
        over the whole backlog (tests assert equality with the sort_key form)."""
        if not queue:
            raise ValueError("select() called on an empty queue")
        p = self.params
        step_ms = p.aging_step_s * 1000
        rate = link.rate_bps
        aging, by_deadline = p.aging_enabled, p.deadline_order
        best = None
        best_key = None
        for e in queue:
            ev = e.event
            base = ev.priority_level
            promo = (now_ms - ev.available_at_ms) // step_ms if (aging and now_ms > ev.available_at_ms) else 0
            if promo > p.max_promotion_levels:
                promo = p.max_promotion_levels
            lvl = base - promo
            if lvl < p.floor_level:
                lvl = p.floor_level
            if lvl > base:
                lvl = base
            dl = ev.deadline_ms
            if dl is None:
                late, dl = 0, 2**62
            elif p.demote_unmeetable:
                late = 1 if now_ms + (e.remaining_bytes * 8000 + rate - 1) // rate > dl else 0
            else:
                late = 0
            key = (lvl, late, dl if by_deadline else 0, ev.available_at_ms, ev.event_id)
            if best_key is None or key < best_key:
                best, best_key = e, key
        return best

    def describe(self) -> dict:
        return {"name": self.name, "version": self.version, "params": self.params.__dict__}


def make_policy(name: str, *, oe_params: OrbitalEdgeParams | None = None):
    if name == "fifo":
        return FifoPolicy()
    if name == "priority_only":
        return PriorityOnlyPolicy()
    if name == "edf":
        return EdfPolicy()
    if name in ABLATIONS:
        if oe_params is None:
            raise ValueError(f"{name} policy requires OrbitalEdgeParams")
        return OrbitalEdgePolicy(replace(oe_params, **ABLATIONS[name]), name=name)
    raise ValueError(f"unknown policy {name!r}")


POLICY_NAMES = ("fifo", "priority_only", "orbital_edge", "edf", "priority_edf", "oe_no_aging", "oe_no_sla_order",
                "oe_no_feasibility")
REQUIRED_BASELINES = ("fifo", "priority_only", "orbital_edge")
