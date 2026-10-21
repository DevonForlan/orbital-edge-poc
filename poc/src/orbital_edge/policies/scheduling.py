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
    # --- v0.2 candidate mechanisms (design/10). Defaults reproduce v0.1 exactly. ---
    aging_mode: str = "fixed"  # "fixed" (v0.1) | "sla_relative": step = aging_sla_fraction x own SLA target
    aging_sla_fraction: float = 0.5
    promoted_after_native: bool = False  # C1: promoted entries rank after natives of their effective level
    resume_mode: str = "none"  # "none" | "exempt" (A1) | "exempt_first" (A2) for in-progress entries


V01_DEFAULTS = {"aging_mode": "fixed", "aging_sla_fraction": 0.5, "promoted_after_native": False,
                "resume_mode": "none"}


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

    def __init__(self, params: OrbitalEdgeParams, name: str = "orbital_edge", version: str = "0.1.0") -> None:
        if params.aging_mode not in ("fixed", "sla_relative"):
            raise ValueError(f"unknown aging_mode {params.aging_mode!r}")
        if params.resume_mode not in ("none", "exempt", "exempt_first"):
            raise ValueError(f"unknown resume_mode {params.resume_mode!r}")
        if not 0 < params.aging_sla_fraction <= 10:
            raise ValueError("aging_sla_fraction must be in (0, 10]")
        self.params = params
        self.name = name
        self.version = version
        # Without aging and feasibility demotion the key no longer depends on time.
        self.time_invariant_key = (not params.aging_enabled and not params.demote_unmeetable
                                   and params.resume_mode == "none")

    def _step_ms(self, e: QueueEntry) -> int:
        """Aging step: fixed (v0.1) or a fraction of the entry's own SLA target
        (target = deadline - availability; falls back to the fixed step without a deadline)."""
        p = self.params
        if p.aging_mode == "sla_relative" and e.event.deadline_ms is not None:
            return max(1, int(p.aging_sla_fraction * (e.event.deadline_ms - e.event.available_at_ms)))
        return p.aging_step_s * 1000

    def effective_level(self, e: QueueEntry, now_ms: int) -> int:
        if not self.params.aging_enabled:
            return e.event.priority_level
        p = self.params
        if p.aging_mode == "fixed":
            wait_s = max(0, now_ms - e.event.available_at_ms) // 1000
            promo = min(p.max_promotion_levels, wait_s // p.aging_step_s)
        else:
            promo = min(p.max_promotion_levels, max(0, now_ms - e.event.available_at_ms) // self._step_ms(e))
        # Aging only promotes: never below the base level, never above floor_level.
        base = e.event.priority_level
        return min(base, max(p.floor_level, base - promo))

    @staticmethod
    def in_progress(e: QueueEntry) -> bool:
        """Part of the current attempt has already been sent (interrupted at a window end)."""
        return e.full_bytes is not None and e.remaining_bytes < e.full_bytes

    def _unmeetable(self, e: QueueEntry, now_ms: int, link: LinkView) -> bool:
        """True if the entry cannot finish by its deadline even if started now at the
        current rate. If every window has the same rate this is exact (gaps only
        delay completion); with heterogeneous window rates it is a heuristic."""
        if not self.params.demote_unmeetable or e.event.deadline_ms is None:
            return False
        finish_ms = now_ms + (e.remaining_bytes * 8000 + link.rate_bps - 1) // link.rate_bps
        return finish_ms > e.event.deadline_ms

    def sort_key(self, e: QueueEntry, now_ms: int, link: LinkView) -> tuple:
        """(effective level, promoted, unmeetable, not-in-progress, deadline, availability, id).
        With v0.1 defaults the 'promoted' and 'not-in-progress' elements are constant 0,
        so the order is exactly the v0.1 order."""
        p = self.params
        deadline = e.event.deadline_ms if e.event.deadline_ms is not None else 2**62
        lvl = self.effective_level(e, now_ms)
        prog = p.resume_mode != "none" and self.in_progress(e)
        late = self._unmeetable(e, now_ms, link) and not prog
        return (
            lvl,
            1 if (p.promoted_after_native and lvl < e.event.priority_level) else 0,
            1 if late else 0,
            1 if (p.resume_mode == "exempt_first" and not prog) else 0,
            deadline if p.deadline_order else 0,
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
        sla_rel, frac = p.aging_mode == "sla_relative", p.aging_sla_fraction
        pan, resume, first = p.promoted_after_native, p.resume_mode != "none", p.resume_mode == "exempt_first"
        best = None
        best_key = None
        for e in queue:
            ev = e.event
            base = ev.priority_level
            dl = ev.deadline_ms
            if aging and now_ms > ev.available_at_ms:
                step = max(1, int(frac * (dl - ev.available_at_ms))) if (sla_rel and dl is not None) else step_ms
                promo = (now_ms - ev.available_at_ms) // step
            else:
                promo = 0
            if promo > p.max_promotion_levels:
                promo = p.max_promotion_levels
            lvl = base - promo
            if lvl < p.floor_level:
                lvl = p.floor_level
            if lvl > base:
                lvl = base
            prog = resume and e.full_bytes is not None and e.remaining_bytes < e.full_bytes
            if dl is None:
                late, dl = 0, 2**62
            elif p.demote_unmeetable and not prog:
                late = 1 if now_ms + (e.remaining_bytes * 8000 + rate - 1) // rate > dl else 0
            else:
                late = 0
            key = (lvl, 1 if (pan and lvl < base) else 0, late, 1 if (first and not prog) else 0,
                   dl if by_deadline else 0, ev.available_at_ms, ev.event_id)
            if best_key is None or key < best_key:
                best, best_key = e, key
        return best

    def describe(self) -> dict:
        # v0.2 fields are listed only when they differ from v0.1, so v0.1 outputs stay byte-identical.
        params = {k: v for k, v in self.params.__dict__.items() if not (k in V01_DEFAULTS and v == V01_DEFAULTS[k])}
        if self.params.aging_mode != "fixed":
            params["aging_sla_fraction"] = self.params.aging_sla_fraction
        return {"name": self.name, "version": self.version, "params": params}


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
    if name in V02_VARIANTS:
        if oe_params is None:
            raise ValueError(f"{name} policy requires OrbitalEdgeParams")
        return OrbitalEdgePolicy(replace(oe_params, **V02_VARIANTS[name]), name=name, version=V02_VERSION)
    raise ValueError(f"unknown policy {name!r}")


# --- Scheduler v0.2 candidates (Issue #1, design/10). Names: oe_v02_<A>_<B>_<C>, where
# A = resume (a0 off, a1 exempt, a2 exempt+first), B = aging (b0 fixed as v0.1,
# b25 / b50 SLA-relative with fraction 0.25 / 0.50), C = L2 protection (c0 off,
# c1 promoted-after-native, c2 aging floor 3). a0_b0_c0 is behaviourally v0.1.
V02_A = {"a0": {}, "a1": {"resume_mode": "exempt"}, "a2": {"resume_mode": "exempt_first"}}
V02_B = {"b0": {}, "b25": {"aging_mode": "sla_relative", "aging_sla_fraction": 0.25},
         "b50": {"aging_mode": "sla_relative", "aging_sla_fraction": 0.5}}
V02_C = {"c0": {}, "c1": {"promoted_after_native": True}, "c2": {"floor_level": 3}}
V02_VARIANTS: dict[str, dict] = {
    f"oe_v02_{a}_{b}_{c}": {**V02_A[a], **V02_B[b], **V02_C[c]}
    for a in V02_A for b in V02_B for c in V02_C
}
V02_VERSION = "0.2.0-candidate"

POLICY_NAMES = ("fifo", "priority_only", "orbital_edge", "edf", "priority_edf", "oe_no_aging", "oe_no_sla_order",
                "oe_no_feasibility", *V02_VARIANTS)
REQUIRED_BASELINES = ("fifo", "priority_only", "orbital_edge")
