"""Per-endpoint circuit breaker state machine (Issue #3 slice 3.1, design/11 section 3.2).

Pure: no I/O and no clock reads; ``now`` is passed in and every call returns a new
``EndpointHealth``. Persistence is the ``endpoint_health`` table in ``store.py``
(owner decision D4 = A: opt-in, SQLite persisted). Not wired into dispatch yet
(slice 3.2), so delivery behaviour is unchanged.

    closed --(consecutive transient failures >= threshold)--> open
    open --(now >= next_probe_at)--> half_open      (exactly one probe delivery allowed)
    half_open --(probe 2xx)--> closed                (counters and cool-down reset)
    half_open --(probe transient failure)--> open    (cool-down x factor, capped)

A refused ``allow()`` is a deferral, never an attempt: it returns ``defer_until`` and
consumes nothing from the retry budget. While half-open, ``next_probe_at`` is the
lease of the outstanding probe; if no result arrives before it (for example after a
restart), one new probe is allowed.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import datetime, timedelta

from orbital_edge.delivery.clock import iso, parse_iso
from orbital_edge.delivery.config import BreakerConfig

CLOSED, OPEN, HALF_OPEN = "closed", "open", "half_open"
STATES = frozenset({CLOSED, OPEN, HALF_OPEN})
# Attempt outcomes from DeliveryService._attempt that count against an endpoint.
# permanent_http (4xx) and gone (410) are per-delivery outcomes and are not counted.
TRANSIENT = frozenset({"timeout", "connection_error", "retryable_http"})
OUTCOMES = TRANSIENT | {"success", "permanent_http", "gone"}


@dataclass(frozen=True)
class EndpointHealth:
    endpoint_key: str
    state: str = CLOSED
    consecutive_failures: int = 0
    opened_at: datetime | None = None
    next_probe_at: datetime | None = None
    open_seconds: float | None = None
    last_error: str | None = None

    def to_row(self, updated_at: datetime) -> dict:
        t = lambda v: None if v is None else iso(v)  # noqa: E731
        return {"endpoint_key": self.endpoint_key, "state": self.state,
                "consecutive_failures": self.consecutive_failures, "opened_at": t(self.opened_at),
                "next_probe_at": t(self.next_probe_at), "open_seconds": self.open_seconds,
                "last_error": self.last_error, "updated_at": iso(updated_at)}

    @classmethod
    def from_row(cls, row: dict) -> "EndpointHealth":
        t = lambda v: None if v is None else parse_iso(v)  # noqa: E731
        return cls(endpoint_key=row["endpoint_key"], state=row["state"],
                   consecutive_failures=row["consecutive_failures"], opened_at=t(row["opened_at"]),
                   next_probe_at=t(row["next_probe_at"]), open_seconds=row["open_seconds"],
                   last_error=row["last_error"])


@dataclass(frozen=True)
class Decision:
    allowed: bool
    health: EndpointHealth
    defer_until: datetime | None = None  # set when not allowed: move next_attempt_at, no attempt
    probe: bool = False  # the allowed delivery is the half-open probe


def allow(h: EndpointHealth, cfg: BreakerConfig, now: datetime) -> Decision:
    """May a delivery to this endpoint be attempted now?"""
    if not cfg.enabled or h.state == CLOSED:
        return Decision(True, h)
    assert h.next_probe_at is not None and h.open_seconds is not None
    if now < h.next_probe_at:
        return Decision(False, h, defer_until=h.next_probe_at)
    # Open with the cool-down over, or half-open with an expired probe lease: grant one probe.
    probe = replace(h, state=HALF_OPEN, next_probe_at=now + timedelta(seconds=h.open_seconds))
    return Decision(True, probe, probe=True)


def record(h: EndpointHealth, cfg: BreakerConfig, outcome: str, now: datetime,
           error: str | None = None) -> EndpointHealth:
    """Apply the outcome of one attempt to the endpoint state."""
    if outcome not in OUTCOMES:
        raise ValueError(f"unknown attempt outcome {outcome!r}")
    if not cfg.enabled:
        return h
    if outcome == "success":
        return EndpointHealth(h.endpoint_key)
    if outcome not in TRANSIENT:
        # The endpoint answered; the outcome concerns one delivery only. Counters and an open
        # breaker are unchanged; a half-open probe slot is released for the next delivery.
        return replace(h, next_probe_at=now) if h.state == HALF_OPEN else h
    failed = replace(h, consecutive_failures=h.consecutive_failures + 1, last_error=error or outcome)
    if h.state == HALF_OPEN:
        cooldown = min((h.open_seconds or cfg.open_seconds) * cfg.factor, cfg.max_open_seconds)
        return _open(failed, now, cooldown)
    if h.state == CLOSED and failed.consecutive_failures >= cfg.failure_threshold:
        return _open(failed, now, cfg.open_seconds)
    return failed  # below the threshold, or a late result while already open


def _open(h: EndpointHealth, now: datetime, cooldown: float) -> EndpointHealth:
    return replace(h, state=OPEN, opened_at=now, open_seconds=cooldown,
                   next_probe_at=now + timedelta(seconds=cooldown))
