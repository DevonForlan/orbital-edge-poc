"""Metric computation (spec/05_METRICS_DEFINITION.md is the normative definition).

All latency metrics here are SIMULATED measurements in seconds on the
scenario clock. Percentiles use the nearest-rank method. A metric whose sample
population is empty is reported as ``None`` (never 0).
"""

from __future__ import annotations

import math
from collections.abc import Iterable, Sequence

from orbital_edge.simulator.types import ContactWindow, DeliveryRecord, SimResult


def nearest_rank(values: Sequence[float], p: float) -> float | None:
    if not values:
        return None
    s = sorted(values)
    k = max(1, math.ceil(p / 100.0 * len(s)))
    return s[k - 1]


def _summary(values: list[float]) -> dict:
    return {
        "n": len(values),
        "p50": nearest_rank(values, 50),
        "p95": nearest_rank(values, 95),
        "max": max(values) if values else None,
        "mean": (sum(values) / len(values)) if values else None,
    }


def _s(ms: int) -> float:
    return ms / 1000.0


def queue_wait_s(r: DeliveryRecord) -> float | None:
    """first transmission start - queue entry (only events that started transmission)."""
    if r.first_tx_start_ms is None or r.queue_entry_ms is None:
        return None
    return _s(r.first_tx_start_ms - r.queue_entry_ms)


def contact_wait_s(r: DeliveryRecord, windows: Sequence[ContactWindow]) -> float | None:
    """Unavoidable part of queue wait: time from queue entry until the link is next up.
    Uses the effective (post-outage) windows; None if no window follows."""
    if r.queue_entry_ms is None:
        return None
    for w in windows:
        if w.end_ms > r.queue_entry_ms:
            return _s(max(0, w.start_ms - r.queue_entry_ms))
    return None


def delivery_latency_s(r: DeliveryRecord) -> float | None:
    """delivery completion - simulated availability (delivered events only)."""
    if r.status != "delivered" or r.completed_ms is None:
        return None
    return _s(r.completed_ms - r.available_at_ms)


def sla_met(r: DeliveryRecord) -> bool | None:
    """True/False for events with a deadline; undelivered events count as missed."""
    if r.deadline_ms is None:
        return None
    return r.status == "delivered" and r.completed_ms is not None and r.completed_ms <= r.deadline_ms


def _rate(flags: Iterable[bool | None]) -> dict:
    f = [x for x in flags if x is not None]
    met = sum(1 for x in f if x)
    return {"n": len(f), "met": met, "missed": len(f) - met, "rate": (met / len(f)) if f else None}


def censored_wait_lb_s(r: DeliveryRecord, horizon_ms: int) -> float | None:
    """Queue wait with right-censoring made explicit: events that never started
    transmission contribute (horizon - queue entry), a LOWER BOUND of their wait.
    Events that never arrived before the horizon are excluded (no queue entry)."""
    q = queue_wait_s(r)
    if q is not None:
        return q
    if r.queue_entry_ms is None:
        return None
    return _s(max(0, horizon_ms - r.queue_entry_ms))


def compute_metrics(result: SimResult, critical_level: int = 1,
                    windows: Sequence[ContactWindow] = (), overhead_bytes: int = 0) -> dict:
    recs = result.records
    by_level: dict[int, list[DeliveryRecord]] = {}
    for r in recs:
        by_level.setdefault(r.priority_level, []).append(r)

    def contention(r: DeliveryRecord) -> float | None:
        q, c = queue_wait_s(r), contact_wait_s(r, windows)
        return None if q is None or c is None else max(0.0, q - c)

    def latency_block(rs: list[DeliveryRecord]) -> dict:
        return {
            "queue_wait_s": _summary([v for r in rs if (v := queue_wait_s(r)) is not None]),
            "contention_wait_s": _summary([v for r in rs if (v := contention(r)) is not None]) if windows else None,
            "delivery_latency_s": _summary([v for r in rs if (v := delivery_latency_s(r)) is not None]),
            "sla": _rate(sla_met(r) for r in rs),
            # Same population restricted to events whose SLA was feasible on an idle link
            # (feasibility computed by the runner from the contact plan; None if unknown).
            "sla_feasible_only": _rate(sla_met(r) for r in rs if r.sla_feasible is True),
            "deadline_misses": {
                "late_delivered": sum(1 for r in rs if r.deadline_ms is not None and r.status == "delivered"
                                      and r.completed_ms is not None and r.completed_ms > r.deadline_ms),
                "undelivered": sum(1 for r in rs if r.deadline_ms is not None and r.status != "delivered"),
            },
            "queue_wait_censored_lb_s": _summary(
                [v for r in rs if (v := censored_wait_lb_s(r, result.horizon_ms)) is not None]),
            "workflow_entry_latency_s": _summary(
                [_s(r.workflow_entry_ms - r.available_at_ms) for r in rs if r.workflow_entry_ms is not None]),
            "events": len(rs),
            "delivered": sum(1 for r in rs if r.status == "delivered"),
            # right-censored: never started transmission, so excluded from queue_wait_s
            "never_transmitted": sum(1 for r in rs if r.first_tx_start_ms is None),
        }

    delivered = [r for r in recs if r.status == "delivered"]
    wf = [r for r in delivered if r.workflow_entry_ms is not None]
    status_counts: dict[str, int] = {}
    for r in recs:
        status_counts[r.status] = status_counts.get(r.status, 0) + 1

    tx_bytes = sum(r.bytes_transmitted for r in recs)
    goodput = sum(r.size_bytes for r in delivered)
    level_blocks = {str(k): latency_block(v) for k, v in sorted(by_level.items())}
    level_rates = [b["sla"]["rate"] for b in level_blocks.values() if b["sla"]["rate"] is not None]
    return {
        "measurement": "simulated",
        "events_total": len(recs),
        "status_counts": dict(sorted(status_counts.items())),
        "delivered_events": len(delivered),
        "overall": latency_block(recs),
        "critical": {"level": critical_level, **latency_block(by_level.get(critical_level, []))},
        "by_level": level_blocks,
        # Unweighted mean of per-level SLA rates: insensitive to the class mix, unlike overall.sla.
        "sla_macro_avg_by_level": (sum(level_rates) / len(level_rates)) if level_rates else None,
        "undelivered_at_horizon": status_counts.get("undelivered_at_horizon", 0),
        "max_backlog_events": max((b.queued_events for b in result.backlog), default=0),
        "max_backlog_bytes": max((b.queued_bytes for b in result.backlog), default=0),
        "transmitted_bytes": tx_bytes,
        "delivered_payload_bytes": goodput,
        # Bytes that did not contribute to a delivered event: partial sends of undelivered
        # events plus failed attempts.
        "wasted_bytes": tx_bytes - sum(r.size_bytes + overhead_bytes for r in delivered),
        "offered_capacity_bytes": result.capacity_bytes,
        "link_utilization": (tx_bytes / result.capacity_bytes) if result.capacity_bytes else None,
        "workflow_entry_latency_s": _summary([_s(r.workflow_entry_ms - r.available_at_ms) for r in wf]),
        "webhook": {
            "attempted_events": sum(1 for r in delivered),
            "acknowledged": len(wf),
            "success_rate": (len(wf) / len(delivered)) if delivered else None,
            "total_attempts": sum(r.webhook_attempts for r in delivered),
        },
        "starvation": {
            "lowest_level": max(by_level) if by_level else None,
            "lowest_level_delivered": sum(1 for r in by_level.get(max(by_level), []) if r.status == "delivered")
            if by_level else 0,
            "lowest_level_max_queue_wait_s": _summary(
                [v for r in by_level.get(max(by_level), []) if (v := queue_wait_s(r)) is not None]
            )["max"] if by_level else None,
        },
    }
