"""Per-priority-level delivery metrics from the delivery store (Phase 7, Issue #2).

All times are wall-clock measurements of the local PoC (basis ``wall_clock``) — e.g.
loopback demo runs. They are not performance claims about any real system.
Percentiles use the nearest-rank method; empty populations are reported as null.
"""

from __future__ import annotations

import math

from orbital_edge.delivery.clock import parse_iso
from orbital_edge.delivery.store import DeliveryStore

SCHEMA_VERSION = "delivery-metrics/1.0"
STATUSES = ("pending", "in_flight", "delivered", "failed", "dead_letter")


def _pct(values: list[float], p: float) -> float | None:
    if not values:
        return None
    s = sorted(values)
    return s[max(1, math.ceil(p / 100 * len(s))) - 1]


def delivery_metrics(store: DeliveryStore) -> dict:
    rows = store.list_deliveries()
    # Circuit-breaker deferrals (Issue #3) are not attempts; counted from the audit log.
    deferred: dict[str, int] = {}
    for e in store.audit_entries():
        if e["action"] == "breaker_deferred":
            deferred[e["delivery_id"]] = deferred.get(e["delivery_id"], 0) + 1
    redrives = store.redrive_counts()  # Issue #3 slice 3.3
    levels: dict[int, list[dict]] = {}
    for r in rows:
        levels.setdefault(r["priority_level"], []).append(r)

    def block(rs: list[dict]) -> dict:
        delivered = [r for r in rs if r["status"] == "delivered"]
        lat = [(parse_iso(r["delivered_at"]) - parse_iso(r["created_at"])).total_seconds() for r in delivered]
        attempts = sum(r["attempts"] for r in rs)
        attempted = [r for r in rs if r["attempts"] > 0]
        first_ok = sum(1 for r in delivered if r["attempts"] == 1)
        return {
            "deliveries": len(rs),
            "status": {s: sum(1 for r in rs if r["status"] == s) for s in STATUSES},
            "attempts": attempts,
            "retries": sum(max(0, r["attempts"] - 1) for r in rs),
            "breaker_deferrals": sum(deferred.get(r["delivery_id"], 0) for r in rs),
            "redrives": sum(redrives.get(r["delivery_id"], 0) for r in rs),
            "success_rate": (len(delivered) / len(attempted)) if attempted else None,
            "first_attempt_success_rate": (first_ok / len(attempted)) if attempted else None,
            "enqueue_to_delivered_s": {"n": len(lat), "p50": _pct(lat, 50), "p95": _pct(lat, 95),
                                       "max": max(lat) if lat else None},
        }

    return {
        "schema_version": SCHEMA_VERSION,
        "measurement": "wall_clock (local PoC; not a real-system performance claim)",
        "overall": block(rows),
        "by_level": {str(k): block(v) for k, v in sorted(levels.items())},
    }
