"""Policy-independent invariants checked on every simulation run (design/07 section 3)."""

from __future__ import annotations

from collections.abc import Sequence

from orbital_edge.simulator.types import LinkModel, SimEvent, SimResult


def check_invariants(result: SimResult, events: Sequence[SimEvent], link: LinkModel, policy_name: str) -> dict:
    v: dict[str, bool] = {}
    recs = {r.event_id: r for r in result.records}

    # I1 conservation: every input event has exactly one final record.
    v["I1_conservation"] = len(recs) == len(result.records) == len(events) and set(recs) == {e.event_id for e in events}
    # I2 capacity: never transmit more than the link offered.
    v["I2_capacity"] = sum(r.bytes_transmitted for r in result.records) <= result.capacity_bytes
    # I3 causality: queue entry >= availability, first tx >= queue entry, completion > first tx.
    ok = True
    for r in result.records:
        if r.queue_entry_ms is not None and r.queue_entry_ms < r.available_at_ms:
            ok = False
        if r.first_tx_start_ms is not None and (r.queue_entry_ms is None or r.first_tx_start_ms < r.queue_entry_ms):
            ok = False
        if r.completed_ms is not None and (r.first_tx_start_ms is None or r.completed_ms <= r.first_tx_start_ms):
            ok = False
    v["I3_causality"] = ok
    # I4 delivered payload accounting: delivered events transmitted at least their full size.
    v["I4_delivered_bytes"] = all(
        r.bytes_transmitted >= r.size_bytes + link.per_message_overhead_bytes
        for r in result.records if r.status == "delivered"
    )
    # I5 attempts bound.
    v["I5_attempt_bound"] = all(r.attempts <= link.max_attempts for r in result.records)
    # I6 no transmission start at a time when nothing was available.
    starts = {eid: t for t, eid in reversed(result.decisions)}
    v["I6_no_early_start"] = all(t >= recs[eid].available_at_ms for eid, t in starts.items())
    if policy_name == "fifo" and link.failure_probability == 0 and link.partial_transmission == "resume":
        # I7 FIFO order: without failures, delivery completion follows availability order.
        done = sorted((r for r in result.records if r.status == "delivered"), key=lambda r: r.completed_ms)
        keys = [(r.available_at_ms, r.event_id) for r in done]
        v["I7_fifo_order"] = keys == sorted(keys)
    return {"all_passed": all(v.values()), "checks": v}
