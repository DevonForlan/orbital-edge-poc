"""Event lifecycle state machine (spec/03_EVENT_OBJECT_CONTRACT.md section 9)."""

from __future__ import annotations

from collections.abc import Sequence

from orbital_edge.events.model import LifecycleState as S

ALLOWED: dict[S, frozenset[S]] = {
    S.CREATED: frozenset({S.VALIDATED, S.REJECTED}),
    S.VALIDATED: frozenset({S.PRIORITIZED, S.REJECTED}),
    S.PRIORITIZED: frozenset({S.QUEUED}),
    S.QUEUED: frozenset({S.TRANSMITTING, S.EXPIRED, S.UNDELIVERED_AT_HORIZON}),
    # TRANSMITTING -> QUEUED covers partial transmission and retry after a failed attempt.
    S.TRANSMITTING: frozenset({S.DELIVERED, S.QUEUED, S.FAILED, S.UNDELIVERED_AT_HORIZON}),
    S.DELIVERED: frozenset({S.WORKFLOW_ENTERED, S.FAILED}),
    S.WORKFLOW_ENTERED: frozenset({S.ACKNOWLEDGED}),
    S.ACKNOWLEDGED: frozenset(),
    S.REJECTED: frozenset(),
    S.FAILED: frozenset(),
    S.EXPIRED: frozenset(),
    S.UNDELIVERED_AT_HORIZON: frozenset(),
}

TERMINAL = frozenset(s for s, nxt in ALLOWED.items() if not nxt)

# A lifecycle is "complete" for metric purposes when it reaches one of these.
COMPLETE_END_STATES = frozenset({S.ACKNOWLEDGED, S.REJECTED, S.FAILED, S.EXPIRED, S.UNDELIVERED_AT_HORIZON})


class LifecycleError(ValueError):
    pass


def validate_history(states: Sequence[S]) -> None:
    if not states:
        raise LifecycleError("empty lifecycle history")
    if states[0] is not S.CREATED:
        raise LifecycleError("lifecycle must start at 'created'")
    for a, b in zip(states, states[1:]):
        if b not in ALLOWED[a]:
            raise LifecycleError(f"illegal transition {a.value} -> {b.value}")


def can_transition(current: S, nxt: S) -> bool:
    return nxt in ALLOWED[current]
