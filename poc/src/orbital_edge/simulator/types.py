"""Simulator data types. Time is integer milliseconds from the scenario epoch."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Literal


@dataclass(frozen=True)
class SimEvent:
    event_id: str
    available_at_ms: int  # simulated availability (CONTROLLED_ASSUMPTION)
    size_bytes: int  # serialized Event Object + inline evidence; identical for every policy
    priority_level: int
    deadline_ms: int | None
    sla_feasible: bool | None = None  # idle-link feasibility vs contact plan (diagnostic only)


@dataclass(frozen=True)
class ContactWindow:
    window_id: str
    start_ms: int
    end_ms: int
    rate_bps: int

    def __post_init__(self) -> None:
        if self.end_ms <= self.start_ms:
            raise ValueError(f"window {self.window_id}: end must be after start")
        if self.rate_bps <= 0:
            raise ValueError(f"window {self.window_id}: rate_bps must be positive")


@dataclass(frozen=True)
class Outage:
    start_ms: int
    end_ms: int
    reason: str = "link_outage"


@dataclass(frozen=True)
class LinkModel:
    per_message_overhead_bytes: int = 0
    partial_transmission: Literal["resume", "restart"] = "resume"
    failure_probability: float = 0.0  # per completed attempt; decided by common random numbers
    max_attempts: int = 3
    expired_handling: Literal["deliver_late", "drop"] = "deliver_late"

    def __post_init__(self) -> None:
        if not 0.0 <= self.failure_probability < 1.0:
            raise ValueError("failure_probability must be in [0, 1)")
        if self.max_attempts < 1:
            raise ValueError("max_attempts must be >= 1")


@dataclass(frozen=True)
class HandoffModel:
    """Ground-side handoff after downlink completion: processing, webhook, ack."""

    ground_processing_ms: int = 0
    webhook_failure_probability: float = 0.0
    webhook_max_attempts: int = 3
    webhook_retry_backoff_ms: int = 1000
    ack_delay_ms: int = 0


@dataclass(frozen=True)
class LinkView:
    """What a policy may know about the link at a decision point."""

    rate_bps: int
    window_end_ms: int


@dataclass
class QueueEntry:
    event: SimEvent
    remaining_bytes: int
    queue_entry_ms: int
    attempts: int = 0
    partial_interruptions: int = 0
    bytes_transmitted: int = 0
    first_tx_start_ms: int | None = None
    # Additive (Phase 7, D7): size of a full attempt (event size + overhead). Lets a policy
    # see that an attempt is in progress (remaining < full). Not used by v0.1 policies.
    full_bytes: int | None = None


DeliveryStatus = Literal["delivered", "failed", "expired_dropped", "undelivered_at_horizon"]
WebhookStatus = Literal["acknowledged", "webhook_failed", "not_applicable"]


@dataclass
class DeliveryRecord:
    event_id: str
    priority_level: int
    size_bytes: int
    available_at_ms: int
    deadline_ms: int | None
    queue_entry_ms: int | None
    first_tx_start_ms: int | None
    completed_ms: int | None
    status: DeliveryStatus
    attempts: int
    partial_interruptions: int
    bytes_transmitted: int
    workflow_entry_ms: int | None = None
    ack_ms: int | None = None
    webhook_attempts: int = 0
    webhook_status: WebhookStatus = "not_applicable"
    sla_feasible: bool | None = None

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass(frozen=True)
class BacklogSample:
    t_ms: int
    queued_events: int
    queued_bytes: int


@dataclass
class SimResult:
    policy: dict
    records: list[DeliveryRecord]
    backlog: list[BacklogSample]
    decisions: list[tuple[int, str]] = field(default_factory=list)  # (t_ms, event_id) transmission starts
    horizon_ms: int = 0
    capacity_bytes: int = 0  # total link capacity offered (after outages)
