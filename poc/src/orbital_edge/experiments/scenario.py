"""Scenario configuration (design/03_DATA_MODEL.md, spec/02_EXPERIMENT_VALIDATION_MATRIX.md).

A scenario fixes every controlled parameter. Only the scheduling policy varies
between the runs of one experiment.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Annotated, Literal, Union

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, model_validator


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Arrival(_Strict):
    process: Literal["uniform", "poisson"]
    start_s: Annotated[int, Field(ge=0)]
    end_s: int

    @model_validator(mode="after")
    def _order(self) -> "Arrival":
        if self.end_s <= self.start_s:
            raise ValueError("arrival.end_s must be after start_s")
        return self


class Injection(_Strict):
    """An explicit synthetic detection at a fixed time (e.g. S03 late critical event)."""

    at_s: Annotated[int, Field(ge=0)]
    lon: float
    lat: float
    confidence: Literal["low", "nominal", "high"]
    frp_mw: float
    day: bool = True
    drop_provenance_fields: list[Literal["product_version", "retrieval_uri", "retrieved_at", "license_note"]] = []
    note: str | None = None


class SyntheticWorkload(_Strict):
    kind: Literal["synthetic"]
    count: Annotated[int, Field(ge=0)]
    arrival: Arrival
    region_bbox: Annotated[list[float], Field(min_length=4, max_length=4)]
    confidence_weights: dict[Literal["low", "nominal", "high"], float]
    frp_mw_choices: list[float] = Field(min_length=1)
    watch_zone_fraction: Annotated[float, Field(ge=0, le=1)]
    day_fraction: Annotated[float, Field(ge=0, le=1)] = 0.5
    injections: list[Injection] = []


class PublicReplayWorkload(_Strict):
    kind: Literal["public_replay"]
    adapter: Literal["firms_csv"]
    dataset_path: str = Field(description="Relative to poc/. Must have a .provenance.json sidecar.")
    max_records: Annotated[int, Field(gt=0)] | None = None


Workload = Annotated[Union[SyntheticWorkload, PublicReplayWorkload], Field(discriminator="kind")]


class WindowSpec(_Strict):
    window_id: str
    start_s: Annotated[int, Field(ge=0)]
    end_s: int
    rate_bps: Annotated[int, Field(gt=0)]


class PeriodicContactPlan(_Strict):
    kind: Literal["periodic"]
    first_start_s: Annotated[int, Field(ge=0)]
    period_s: Annotated[int, Field(gt=0)]
    duration_s: Annotated[int, Field(gt=0)]
    count: Annotated[int, Field(gt=0)]
    rate_bps: Annotated[int, Field(gt=0)]

    @model_validator(mode="after")
    def _fits(self) -> "PeriodicContactPlan":
        if self.duration_s > self.period_s:
            raise ValueError("duration_s must not exceed period_s (single-link model)")
        return self


class IrregularContactPlan(_Strict):
    """Deterministic irregular windows (CONTROLLED_ASSUMPTION): durations and gaps are drawn
    uniformly from the ranges with a plan-specific seed."""

    kind: Literal["irregular"]
    first_start_s: Annotated[int, Field(ge=0)]
    count: Annotated[int, Field(gt=0)]
    duration_s_range: Annotated[list[int], Field(min_length=2, max_length=2)]
    gap_s_range: Annotated[list[int], Field(min_length=2, max_length=2)]
    rate_bps: Annotated[int, Field(gt=0)]
    plan_seed: int

    @model_validator(mode="after")
    def _ranges(self) -> "IrregularContactPlan":
        for name in ("duration_s_range", "gap_s_range"):
            lo, hi = getattr(self, name)
            if not 0 < lo <= hi:
                raise ValueError(f"{name} must satisfy 0 < min <= max")
        return self


class ExplicitContactPlan(_Strict):
    kind: Literal["explicit"]
    windows: list[WindowSpec] = Field(min_length=1)


ContactPlan = Annotated[Union[PeriodicContactPlan, IrregularContactPlan, ExplicitContactPlan],
                       Field(discriminator="kind")]


class OutageSpec(_Strict):
    start_s: Annotated[int, Field(ge=0)]
    end_s: int
    reason: str = "link_outage"


class LinkSpec(_Strict):
    per_message_overhead_bytes: Annotated[int, Field(ge=0)] = 0
    partial_transmission: Literal["resume", "restart"] = "resume"
    failure_probability: Annotated[float, Field(ge=0, lt=1)] = 0.0
    max_attempts: Annotated[int, Field(ge=1)] = 3
    expired_handling: Literal["deliver_late", "drop"] = "deliver_late"


class HandoffSpec(_Strict):
    ground_processing_ms: Annotated[int, Field(ge=0)] = 0
    webhook_failure_probability: Annotated[float, Field(ge=0, lt=1)] = 0.0
    webhook_max_attempts: Annotated[int, Field(ge=1)] = 3
    webhook_retry_backoff_ms: Annotated[int, Field(ge=0)] = 1000
    ack_delay_ms: Annotated[int, Field(ge=0)] = 0


class Scenario(_Strict):
    scenario_id: str = Field(pattern=r"^S\d{2}_[a-z0-9_]+$")
    title: str
    baseline_level: Literal["L1_controlled_simulation", "L2_public_mission_profile", "L3_tas_operational"]
    parameter_origin: Literal["controlled_assumption", "public_mission_profile", "tas_input"]
    hypothesis: str
    epoch: AwareDatetime | Literal["first_observation_hour"]
    horizon_s: Annotated[int, Field(gt=0)]
    seed: int
    availability_offset_s: Annotated[int, Field(ge=0)] = Field(
        description="CONTROLLED_ASSUMPTION: simulated availability = observation + offset."
    )
    inline_evidence_bytes: Annotated[int, Field(ge=0)] = Field(
        0, description="Identical extra payload bytes per event for every policy (e.g. image chip)."
    )
    workload: Workload
    contact_plan: ContactPlan
    outages: list[OutageSpec] = []
    link: LinkSpec = LinkSpec()
    handoff: HandoffSpec = HandoffSpec()
    priority_policy: str = Field(description="Path relative to poc/.")
    mission_profile: str | None = Field(default=None, description="Required for L2/L3; path relative to poc/.")
    policies: list[Literal["fifo", "priority_only", "orbital_edge", "edf", "priority_edf", "oe_no_aging",
                           "oe_no_sla_order", "oe_no_feasibility"]] = ["fifo", "priority_only", "orbital_edge"]
    demote_unmeetable: bool = True
    sla_scale: Annotated[float, Field(gt=0, le=100)] = Field(
        1.0, description="CONTROLLED_ASSUMPTION: multiplies every SLA target of the priority policy.")
    critical_level: int = 1
    repeat_runs: Annotated[int, Field(ge=1, le=20)] = 1
    notes: list[str] = []

    @model_validator(mode="after")
    def _policies_unique(self) -> "Scenario":
        if len(set(self.policies)) != len(self.policies):
            raise ValueError("policies must be unique")
        return self


def load_scenario(path: str | Path) -> Scenario:
    return Scenario.model_validate(json.loads(Path(path).read_text(encoding="utf-8")))
