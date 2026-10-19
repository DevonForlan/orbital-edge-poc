"""Event Object v0.1 contract (see spec/03_EVENT_OBJECT_CONTRACT.md).

Attribute classes are kept physically separate:

* ``source_native``  - verbatim values from the detection source, never rewritten
* ``normalized``     - source values mapped into a common shape *without* changing
                       their meaning (e.g. VIIRS 'n' -> "nominal", never -> 0.5)
* ``derived``        - values computed by Orbital Edge (priority, SLA, routing)
* ``simulation``     - values that only exist inside a mission replay run

Every timestamp carries a ``basis`` so a historical observation time can never be
confused with a simulated availability or delivery time.
"""

from __future__ import annotations

from enum import Enum
from typing import Annotated, Any, Literal, Union

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, model_validator

from orbital_edge import EVENT_SCHEMA_VERSION


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


# --------------------------------------------------------------------------- time


class TimeBasis(str, Enum):
    SOURCE = "source"  # stated by the data provider
    WALL_CLOCK = "wall_clock"  # measured by this system in real time
    SIMULATED = "simulated"  # produced by the mission replay simulator


class Timestamp(_Strict):
    at: AwareDatetime
    basis: TimeBasis


class EventTimestamps(_Strict):
    """All time points of the event. See spec/05_METRICS_DEFINITION.md for which
    metric uses which pair."""

    observation_time: Timestamp = Field(description="Sensor acquisition time as stated by the source.")
    source_publication_time: Timestamp | None = Field(
        default=None, description="When the provider published the record. Usually unknown for FIRMS rows."
    )
    ingestion_time: Timestamp = Field(description="When Orbital Edge created the Event Object.")
    simulated_availability_time: Timestamp | None = Field(
        default=None,
        description="Simulation only: when the detection is assumed to become available to Orbital Edge. "
        "A CONTROLLED_ASSUMPTION, never an observed onboard availability time.",
    )
    queue_entry_time: Timestamp | None = None
    scheduled_time: Timestamp | None = Field(default=None, description="Start of the first transmission attempt.")
    delivery_completion_time: Timestamp | None = None
    workflow_entry_time: Timestamp | None = None
    acknowledgment_time: Timestamp | None = None

    @model_validator(mode="after")
    def _check(self) -> "EventTimestamps":
        if self.observation_time.basis is not TimeBasis.SOURCE:
            raise ValueError("observation_time must have basis 'source'")
        if self.source_publication_time and self.source_publication_time.basis is not TimeBasis.SOURCE:
            raise ValueError("source_publication_time must have basis 'source'")
        sat = self.simulated_availability_time
        if sat is not None:
            if sat.basis is not TimeBasis.SIMULATED:
                raise ValueError("simulated_availability_time must have basis 'simulated'")
            if sat.at < self.observation_time.at:
                raise ValueError("simulated_availability_time cannot precede observation_time")
        chain = [
            ("simulated_availability_time", sat),
            ("queue_entry_time", self.queue_entry_time),
            ("scheduled_time", self.scheduled_time),
            ("delivery_completion_time", self.delivery_completion_time),
            ("workflow_entry_time", self.workflow_entry_time),
            ("acknowledgment_time", self.acknowledgment_time),
        ]
        present = [(n, t) for n, t in chain if t is not None]
        for (n1, t1), (n2, t2) in zip(present, present[1:]):
            if t2.at < t1.at:
                raise ValueError(f"{n2} precedes {n1}")
        return self


# --------------------------------------------------------------------- geometry


class PointGeometry(_Strict):
    """GeoJSON (RFC 7946) Point: coordinates are [longitude, latitude], WGS 84."""

    type: Literal["Point"] = "Point"
    coordinates: Annotated[list[float], Field(min_length=2, max_length=2)]

    @model_validator(mode="after")
    def _ranges(self) -> "PointGeometry":
        lon, lat = self.coordinates
        if not -180.0 <= lon <= 180.0:
            raise ValueError("longitude out of range [-180, 180]")
        if not -90.0 <= lat <= 90.0:
            raise ValueError("latitude out of range [-90, 90]")
        return self


# ------------------------------------------------------------------- confidence
# Confidence is represented in the source's own scheme. There is deliberately no
# conversion between schemes and no implied probability.


class CategoricalConfidence(_Strict):
    scheme: Literal["categorical_low_nominal_high"] = "categorical_low_nominal_high"
    value: Literal["low", "nominal", "high"]
    source_value: str = Field(description="Verbatim code from the source, e.g. 'n'.")
    source_field: str = "confidence"
    is_probability: Literal[False] = False


class PercentConfidence(_Strict):
    scheme: Literal["percent_0_100"] = "percent_0_100"
    value: Annotated[int, Field(ge=0, le=100)]
    source_value: str
    source_field: str = "confidence"
    is_probability: Literal[False] = False


class ProbabilityConfidence(_Strict):
    """Only for sources that document a calibrated probability."""

    scheme: Literal["calibrated_probability"] = "calibrated_probability"
    value: Annotated[float, Field(ge=0.0, le=1.0)]
    source_value: str
    source_field: str = "confidence"
    calibration_reference: str = Field(min_length=1)
    is_probability: Literal[True] = True


class NoConfidence(_Strict):
    scheme: Literal["not_provided"] = "not_provided"


Confidence = Annotated[
    Union[CategoricalConfidence, PercentConfidence, ProbabilityConfidence, NoConfidence],
    Field(discriminator="scheme"),
]


# ------------------------------------------------------------ provenance/evidence


class DataOrigin(str, Enum):
    PUBLIC_DATASET = "public_dataset"
    SYNTHETIC = "synthetic"
    PARTNER_PROVIDED = "partner_provided"


class SourceReference(_Strict):
    provider: str = Field(min_length=1, description="e.g. 'NASA FIRMS' or 'orbital_edge.synthetic'")
    dataset: str = Field(min_length=1, description="e.g. 'VIIRS_NOAA20_NRT'")
    product_version: str | None = Field(default=None, description="Verbatim version string from the source.")
    record_key: str = Field(min_length=1, description="Deterministic key of the source record.")
    retrieval_uri: str | None = None
    retrieved_at: AwareDatetime | None = None
    license_note: str | None = None
    data_origin: DataOrigin


class ProcessingStep(_Strict):
    step: Literal["ingest", "normalize", "validate", "prioritize", "route", "serialize"]
    agent: str
    agent_version: str
    at: Timestamp
    parameters_ref: str | None = Field(default=None, description="e.g. 'wildfire-priority@0.1.0'")


class Provenance(_Strict):
    source: SourceReference
    source_record_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    detection_method_note: str | None = Field(
        default=None, description="What the source says produced the detection; not asserted by Orbital Edge."
    )
    processing: list[ProcessingStep] = Field(min_length=1)


class EvidenceRef(_Strict):
    kind: Literal["source_record", "image_chip", "product_granule", "documentation", "other"]
    uri: str = Field(min_length=1)
    media_type: str | None = None
    description: str | None = None
    retrievable: bool = Field(description="False if the reference is descriptive only (e.g. not downloaded).")


# ---------------------------------------------------------------- source/normal


class SourceNative(_Strict):
    record_format: str = Field(description="e.g. 'firms_viirs_csv' or 'synthetic_detection'")
    attributes: dict[str, str | int | float | bool | None]


class DetectionAttributes(_Strict):
    frp_mw: float | None = Field(default=None, description="Fire radiative power, MW, as stated by source.")
    brightness_k: float | None = Field(default=None, description="Primary brightness temperature, K.")
    brightness_field: str | None = Field(default=None, description="Source field used for brightness_k.")
    day_night: Literal["day", "night"] | None = None
    platform: str | None = None
    instrument: str | None = None


class Normalized(_Strict):
    detection_type: Literal["thermal_anomaly_hotspot"]
    geometry: PointGeometry
    confidence: Confidence
    attributes: DetectionAttributes


# ----------------------------------------------------------------------- derived


class Priority(_Strict):
    level: Annotated[int, Field(ge=1, le=9)] = Field(description="1 is most urgent.")
    label: str
    policy_id: str
    policy_version: str
    reason_codes: list[str] = Field(min_length=1)


class SlaFeasibility(str, Enum):
    UNCHECKED = "unchecked"
    FEASIBLE_BY_CONTACT_PLAN = "feasible_by_contact_plan"
    INFEASIBLE_NO_CONTACT = "infeasible_no_contact_before_deadline"
    INFEASIBLE_CAPACITY = "infeasible_capacity_before_deadline"


class Sla(_Strict):
    sla_class: str
    target_latency_s: Annotated[int, Field(gt=0)]
    reference_time: Literal["simulated_availability_time", "ingestion_time"]
    deadline: Timestamp
    nature: Literal["controlled_simulation_target"] = Field(
        default="controlled_simulation_target",
        description="SLA values are simulation targets, not customer contract terms.",
    )
    feasibility: SlaFeasibility = SlaFeasibility.UNCHECKED


class Routing(_Strict):
    recipients: list[str] = Field(min_length=1)
    rule_codes: list[str] = Field(min_length=1)


class Derived(_Strict):
    event_type: Literal["wildfire.potential_fire"]
    priority: Priority
    sla: Sla
    routing: Routing


# -------------------------------------------------------- delivery / lifecycle


class LifecycleState(str, Enum):
    CREATED = "created"
    VALIDATED = "validated"
    PRIORITIZED = "prioritized"
    QUEUED = "queued"
    TRANSMITTING = "transmitting"
    DELIVERED = "delivered"
    WORKFLOW_ENTERED = "workflow_entered"
    ACKNOWLEDGED = "acknowledged"
    REJECTED = "rejected"
    FAILED = "failed"
    EXPIRED = "expired"
    UNDELIVERED_AT_HORIZON = "undelivered_at_horizon"


class LifecycleTransition(_Strict):
    state: LifecycleState
    at: Timestamp
    note: str | None = None


class Lifecycle(_Strict):
    state: LifecycleState
    history: list[LifecycleTransition] = Field(min_length=1)

    @model_validator(mode="after")
    def _consistent(self) -> "Lifecycle":
        from orbital_edge.events.lifecycle import validate_history

        validate_history([h.state for h in self.history])
        if self.history[-1].state is not self.state:
            raise ValueError("lifecycle.state must equal the last history state")
        return self


class DeliveryMetadata(_Strict):
    serialized_size_bytes: Annotated[int, Field(ge=0)]
    size_basis: Literal["canonical_json_utf8"] = "canonical_json_utf8"
    channel: Literal["simulated_link", "api_pull", "webhook"] = "simulated_link"
    attempts: Annotated[int, Field(ge=0)] = 0
    partial_interruptions: Annotated[int, Field(ge=0)] = 0
    webhook_attempts: Annotated[int, Field(ge=0)] = 0


class Integrity(_Strict):
    canonicalization: Literal["oe-c14n-v1"] = Field(
        default="oe-c14n-v1",
        description="JSON with sorted keys, compact separators, UTF-8, no NaN. Not RFC 8785 certified.",
    )
    covered_sections: list[str]
    core_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")


class SimulationContext(_Strict):
    simulation_only: Literal[True] = True
    scenario_id: str
    run_id: str | None = None
    availability_offset_s: Annotated[int, Field(ge=0)] = Field(
        description="CONTROLLED_ASSUMPTION: availability = observation + offset."
    )
    inline_evidence_bytes: Annotated[int, Field(ge=0)] = 0


# --------------------------------------------------------------- Event Object


class EventObject(_Strict):
    schema_version: Literal["0.1.0"] = EVENT_SCHEMA_VERSION
    event_id: str = Field(pattern=r"^[0-9a-f]{8}-[0-9a-f]{4}-5[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$")
    trace_id: str = Field(pattern=r"^[0-9a-f]{32}$", description="W3C trace-context compatible length.")
    timestamps: EventTimestamps
    source_native: SourceNative
    normalized: Normalized
    derived: Derived
    evidence: list[EvidenceRef] = Field(min_length=1)
    provenance: Provenance
    delivery: DeliveryMetadata
    lifecycle: Lifecycle
    simulation: SimulationContext | None = None
    integrity: Integrity

    @model_validator(mode="after")
    def _simulation_consistency(self) -> "EventObject":
        has_sim_time = self.timestamps.simulated_availability_time is not None
        if has_sim_time != (self.simulation is not None):
            raise ValueError("simulated_availability_time and simulation block must be present together")
        if self.derived.sla.reference_time == "simulated_availability_time" and not has_sim_time:
            raise ValueError("SLA references simulated_availability_time but it is absent")
        return self


class DetectionInput(_Strict):
    """What an external detection source hands to Orbital Edge (via an adapter)."""

    source: SourceReference
    source_native: SourceNative
    observation_time: AwareDatetime
    longitude: float
    latitude: float
    confidence: Confidence
    attributes: DetectionAttributes = DetectionAttributes()
    evidence: list[EvidenceRef] = Field(default_factory=list)
    detection_method_note: str | None = None


JsonDict = dict[str, Any]
