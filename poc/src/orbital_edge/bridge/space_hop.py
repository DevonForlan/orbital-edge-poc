"""Space-hop-only projection of a simulator delivery record (slice 4.1 of Issue #4).

``experiments.runner.apply_record`` projects the whole simulated chain, including a
*simulated* webhook hop. The bridge needs only the space hop: the ground hop is
carried out for real by the delivery service on the wall clock. This module is a
new, additive projection; ``apply_record``, the simulator and the golden outputs
are unchanged.
"""

from __future__ import annotations

from datetime import datetime, timedelta

from orbital_edge.events.model import (
    EventObject,
    EventTimestamps,
    Lifecycle,
    LifecycleState,
    LifecycleTransition,
    TimeBasis,
    Timestamp,
)
from orbital_edge.simulator.types import DeliveryRecord

S = LifecycleState


class BridgeOrderingError(ValueError):
    """The simulated space hop does not end before the wall-clock ground hop starts."""


def project_space_hop(ev: EventObject, r: DeliveryRecord, epoch: datetime) -> EventObject | None:
    """Append the simulated space hop ``queued -> transmitting -> delivered`` to ``ev``.

    Pure: ``ev`` is not modified and the result depends only on the arguments. Returns
    ``None`` for a record whose space hop does not end ``delivered`` (``failed``,
    ``expired_dropped``, ``undelivered_at_horizon``): such an event is "not downlinked"
    and never reaches the ground. The simulated webhook fields of the record
    (``workflow_entry_ms``, ``ack_ms``, ``webhook_*``) are ignored on purpose.
    """
    if r.event_id != ev.event_id:
        raise ValueError(f"record {r.event_id} does not belong to event {ev.event_id}")
    if r.status != "delivered":
        return None
    if ev.lifecycle.state is not S.PRIORITIZED:
        raise ValueError(f"space hop starts from 'prioritized', event is '{ev.lifecycle.state.value}'")
    if r.queue_entry_ms is None or r.first_tx_start_ms is None or r.completed_ms is None:
        raise ValueError(f"delivered record {r.event_id} lacks queue, transmission or completion time")

    def ts(ms: int) -> Timestamp:
        return Timestamp(at=epoch + timedelta(milliseconds=ms), basis=TimeBasis.SIMULATED)

    note = f"attempts={r.attempts}, partial_interruptions={r.partial_interruptions}"
    hist = [*ev.lifecycle.history,
            LifecycleTransition(state=S.QUEUED, at=ts(r.queue_entry_ms)),
            LifecycleTransition(state=S.TRANSMITTING, at=ts(r.first_tx_start_ms), note=note),
            LifecycleTransition(state=S.DELIVERED, at=ts(r.completed_ms))]
    times = ev.timestamps.model_copy(update={
        "queue_entry_time": ts(r.queue_entry_ms),
        "scheduled_time": ts(r.first_tx_start_ms),
        "delivery_completion_time": ts(r.completed_ms),
    })
    delivery = ev.delivery.model_copy(update={"attempts": r.attempts,
                                              "partial_interruptions": r.partial_interruptions})
    # Validate the changed sub-models with the unchanged v0.1.0 validators.
    times = EventTimestamps.model_validate(times.model_dump())
    lifecycle = Lifecycle(state=S.DELIVERED, history=hist)
    return ev.model_copy(update={"timestamps": times, "delivery": delivery, "lifecycle": lifecycle})


def check_ground_start_order(ev: EventObject, ground_start: Timestamp) -> None:
    """Refuse a bridged event whose simulated downlink ends after the ground hop starts.

    Ordering validation only (owner decision D5 = A): no duration across the
    ``simulated`` and ``wall_clock`` bases is computed or returned.
    """
    if ground_start.basis is not TimeBasis.WALL_CLOCK:
        raise BridgeOrderingError(f"ground start must have basis 'wall_clock', got '{ground_start.basis.value}'")
    done = ev.timestamps.delivery_completion_time
    if ev.lifecycle.state is not S.DELIVERED or done is None or done.basis is not TimeBasis.SIMULATED:
        raise BridgeOrderingError(f"event {ev.event_id} has no simulated space-hop completion")
    if done.at > ground_start.at:
        raise BridgeOrderingError(f"event {ev.event_id}: simulated space-hop completion {done.at.isoformat()} "
                                  f"is after the ground start {ground_start.at.isoformat()}")
