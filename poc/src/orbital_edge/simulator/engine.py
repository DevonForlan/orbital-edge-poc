"""Deterministic mission replay engine (design/05_SIMULATOR_DESIGN.md).

Model (v0.1):
* One logical downlink. Capacity exists only inside contact windows, at the
  window's constant rate; outages remove capacity.
* Non-preemptive inside a window: a started message runs until it completes or
  the window closes. At a window close the message is interrupted (partial
  transmission) and keeps its remaining bytes ("resume") or loses them
  ("restart"); it re-enters the policy's choice at the next decision point.
* A completed attempt fails with a fixed probability. The draw is a function of
  (seed, event_id, attempt) - common random numbers - so every policy faces the
  same failure fate for the same event attempt.
* No wall clock, no threads, no global RNG: the same inputs give byte-identical
  outputs.
"""

from __future__ import annotations

import heapq
from collections.abc import Sequence

from orbital_edge.events.canonical import unit_interval
from orbital_edge.simulator.types import (
    BacklogSample,
    ContactWindow,
    DeliveryRecord,
    HandoffModel,
    LinkModel,
    LinkView,
    Outage,
    QueueEntry,
    SimEvent,
    SimResult,
)


def effective_windows(windows: Sequence[ContactWindow], outages: Sequence[Outage], horizon_ms: int) -> list[ContactWindow]:
    """Clip windows to [0, horizon) and subtract outage intervals."""
    out: list[ContactWindow] = []
    cuts = sorted((o.start_ms, o.end_ms) for o in outages)
    for w in sorted(windows, key=lambda w: (w.start_ms, w.window_id)):
        segs = [(max(0, w.start_ms), min(horizon_ms, w.end_ms))]
        for c0, c1 in cuts:
            nxt = []
            for s0, s1 in segs:
                if c1 <= s0 or c0 >= s1:
                    nxt.append((s0, s1))
                    continue
                if s0 < c0:
                    nxt.append((s0, c0))
                if c1 < s1:
                    nxt.append((c1, s1))
            segs = nxt
        for i, (s0, s1) in enumerate(segs):
            if s1 > s0:
                wid = w.window_id if len(segs) == 1 else f"{w.window_id}.{i}"
                out.append(ContactWindow(wid, s0, s1, w.rate_bps))
    out.sort(key=lambda w: (w.start_ms, w.window_id))
    for a, b in zip(out, out[1:]):
        if b.start_ms < a.end_ms:
            raise ValueError(f"overlapping contact windows {a.window_id} and {b.window_id} (single-link model)")
    return out


def _tx_ms(n_bytes: int, rate_bps: int) -> int:
    return (n_bytes * 8000 + rate_bps - 1) // rate_bps


def run(
    events: Sequence[SimEvent],
    windows: Sequence[ContactWindow],
    outages: Sequence[Outage],
    link: LinkModel,
    handoff: HandoffModel,
    policy,
    *,
    seed: int,
    horizon_ms: int,
) -> SimResult:
    ids = [e.event_id for e in events]
    if len(set(ids)) != len(ids):
        raise ValueError("duplicate event_id in workload")

    pending = sorted(events, key=lambda e: (e.available_at_ms, e.event_id))
    ptr = 0
    queue: dict[str, QueueEntry] = {}  # insertion-ordered; selection never depends on this order
    queued_bytes = 0
    use_heap = bool(getattr(policy, "time_invariant_key", False))
    heap: list[tuple] = []  # (key, event_id) - lazy deletion via membership in `queue`
    records: dict[str, DeliveryRecord] = {}
    backlog: list[BacklogSample] = []
    decisions: list[tuple[int, str]] = []
    eff = effective_windows(windows, outages, horizon_ms)

    def full_size(e: SimEvent) -> int:
        return e.size_bytes + link.per_message_overhead_bytes

    def finalize(q: QueueEntry, status: str, t: int | None) -> None:
        nonlocal queued_bytes
        del queue[q.event.event_id]
        queued_bytes -= q.remaining_bytes
        records[q.event.event_id] = DeliveryRecord(
            event_id=q.event.event_id,
            priority_level=q.event.priority_level,
            size_bytes=q.event.size_bytes,
            available_at_ms=q.event.available_at_ms,
            deadline_ms=q.event.deadline_ms,
            queue_entry_ms=q.queue_entry_ms,
            first_tx_start_ms=q.first_tx_start_ms,
            completed_ms=t if status == "delivered" else None,
            status=status,  # type: ignore[arg-type]
            attempts=q.attempts,
            partial_interruptions=q.partial_interruptions,
            bytes_transmitted=q.bytes_transmitted,
            sla_feasible=q.event.sla_feasible,
        )

    def admit(t: int) -> None:
        nonlocal ptr, queued_bytes
        while ptr < len(pending) and pending[ptr].available_at_ms <= t:
            e = pending[ptr]
            # v0.1: zero ingest latency, queue entry == simulated availability.
            q = QueueEntry(event=e, remaining_bytes=full_size(e), queue_entry_ms=e.available_at_ms,
                           full_bytes=full_size(e))
            queue[e.event_id] = q
            queued_bytes += q.remaining_bytes
            if use_heap:
                heapq.heappush(heap, (policy.sort_key(q, 0, None), e.event_id))
            ptr += 1

    def drop_expired(t: int) -> None:
        if link.expired_handling != "drop":
            return
        for q in [q for q in queue.values() if q.event.deadline_ms is not None and q.event.deadline_ms < t]:
            finalize(q, "expired_dropped", None)

    def sample(t: int) -> None:
        backlog.append(BacklogSample(t, len(queue), queued_bytes))

    def select(t: int, view: LinkView) -> QueueEntry:
        if use_heap:
            while heap[0][1] not in queue:
                heapq.heappop(heap)
            return queue[heap[0][1]]
        return policy.select(tuple(queue.values()), t, view)

    def set_remaining(q: QueueEntry, n: int) -> None:
        nonlocal queued_bytes
        queued_bytes += n - q.remaining_bytes
        q.remaining_bytes = n

    t = 0
    for w in eff:
        t = max(t, w.start_ms)
        while t < w.end_ms:
            admit(t)
            drop_expired(t)
            sample(t)
            if not queue:
                if ptr < len(pending) and pending[ptr].available_at_ms < w.end_ms:
                    t = max(t, pending[ptr].available_at_ms)
                    continue
                break
            q = select(t, LinkView(w.rate_bps, w.end_ms))
            decisions.append((t, q.event.event_id))
            if q.first_tx_start_ms is None:
                q.first_tx_start_ms = t
            dur = _tx_ms(q.remaining_bytes, w.rate_bps)
            if t + dur <= w.end_ms:
                t += dur
                q.bytes_transmitted += q.remaining_bytes
                q.attempts += 1
                if unit_interval(seed, "link", q.event.event_id, q.attempts) < link.failure_probability:
                    if q.attempts >= link.max_attempts:
                        set_remaining(q, 0)
                        finalize(q, "failed", t)
                    else:
                        set_remaining(q, full_size(q.event))
                else:
                    set_remaining(q, 0)
                    finalize(q, "delivered", t)
            else:
                sent = (w.end_ms - t) * w.rate_bps // 8000
                q.bytes_transmitted += sent
                q.partial_interruptions += 1
                set_remaining(q, q.remaining_bytes - sent if link.partial_transmission == "resume"
                              else full_size(q.event))
                t = w.end_ms
        sample(t)

    admit(horizon_ms)
    for q in list(queue.values()):
        expired = q.event.deadline_ms is not None and q.event.deadline_ms < horizon_ms
        finalize(q, "expired_dropped" if (expired and link.expired_handling == "drop") else "undelivered_at_horizon", None)
    for e in pending[ptr:]:  # arrivals after the horizon
        records[e.event_id] = DeliveryRecord(
            e.event_id, e.priority_level, e.size_bytes, e.available_at_ms, e.deadline_ms,
            None, None, None, "undelivered_at_horizon", 0, 0, 0, sla_feasible=e.sla_feasible,
        )

    _apply_handoff(records.values(), handoff, seed)
    ordered = [records[e.event_id] for e in sorted(events, key=lambda e: e.event_id)]
    capacity = sum((w.end_ms - w.start_ms) * w.rate_bps // 8000 for w in eff)
    describe = getattr(policy, "describe", lambda: {"name": policy.name, "version": policy.version})
    return SimResult(describe(), ordered, backlog, decisions, horizon_ms, capacity)


def _apply_handoff(records, handoff: HandoffModel, seed: int) -> None:
    """Ground workflow handoff: processing delay, webhook with retries, acknowledgment."""
    for r in records:
        if r.status != "delivered" or r.completed_ms is None:
            continue
        ready = r.completed_ms + handoff.ground_processing_ms
        r.webhook_status = "webhook_failed"
        for k in range(1, handoff.webhook_max_attempts + 1):
            r.webhook_attempts = k
            t_k = ready + (k - 1) * handoff.webhook_retry_backoff_ms
            if unit_interval(seed, "webhook", r.event_id, k) >= handoff.webhook_failure_probability:
                r.workflow_entry_ms = t_k
                r.ack_ms = t_k + handoff.ack_delay_ms
                r.webhook_status = "acknowledged"
                break
