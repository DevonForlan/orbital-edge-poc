"""Detection Input -> validated Event Object (or an explicit rejection)."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta

from orbital_edge import __version__
from orbital_edge.events.canonical import (
    INTEGRITY_SECTIONS,
    canonical_bytes,
    core_hash,
    event_id_for,
    sha256_hex,
    trace_id_for,
)
from orbital_edge.events.model import (
    DataOrigin,
    DeliveryMetadata,
    Derived,
    DetectionInput,
    EventObject,
    EventTimestamps,
    EvidenceRef,
    Integrity,
    Lifecycle,
    LifecycleState,
    LifecycleTransition,
    Normalized,
    PointGeometry,
    Priority,
    ProcessingStep,
    Provenance,
    Routing,
    SimulationContext,
    Sla,
    TimeBasis,
    Timestamp,
)
from orbital_edge.policies.priority_rules import PriorityPolicy

AGENT = "orbital_edge.events.factory"

# Provenance fields that must be present, by data origin (spec/03 section 7).
REQUIRED_PROVENANCE: dict[DataOrigin, tuple[str, ...]] = {
    DataOrigin.PUBLIC_DATASET: ("product_version", "retrieval_uri", "retrieved_at", "license_note"),
    DataOrigin.SYNTHETIC: (),
    DataOrigin.PARTNER_PROVIDED: ("product_version", "retrieved_at", "license_note"),
}


@dataclass(frozen=True)
class Rejection:
    record_key: str
    reason_codes: list[str]


@dataclass
class IngestResult:
    event: EventObject | None = None
    rejection: Rejection | None = None
    warnings: list[str] = field(default_factory=list)

    @property
    def accepted(self) -> bool:
        return self.event is not None


def check_detection(d: DetectionInput) -> list[str]:
    """Contract-level checks beyond the Pydantic schema. Returns reason codes."""
    reasons: list[str] = []
    for name in REQUIRED_PROVENANCE[d.source.data_origin]:
        if getattr(d.source, name) in (None, ""):
            reasons.append(f"V01_MISSING_PROVENANCE:{name}")
    if not d.source_native.attributes:
        reasons.append("V02_EMPTY_SOURCE_NATIVE")
    if not (-180.0 <= d.longitude <= 180.0 and -90.0 <= d.latitude <= 90.0):
        reasons.append("V03_COORDINATES_OUT_OF_RANGE")
    if d.observation_time.utcoffset() != timedelta(0):
        reasons.append("V04_OBSERVATION_TIME_NOT_UTC")
    return reasons


def build_event(
    d: DetectionInput,
    policy: PriorityPolicy,
    *,
    ingestion_time: Timestamp,
    simulation: SimulationContext | None = None,
) -> IngestResult:
    reasons = check_detection(d)
    if reasons:
        return IngestResult(rejection=Rejection(d.source.record_key, reasons))

    t_ing = ingestion_time
    sim_avail: Timestamp | None = None
    if simulation is not None:
        sim_avail = Timestamp(
            at=d.observation_time + timedelta(seconds=simulation.availability_offset_s), basis=TimeBasis.SIMULATED
        )

    event_id = event_id_for(d.source.provider, d.source.dataset, d.source.record_key)
    level, reason_codes = policy.evaluate(d)
    spec = policy.level_spec(level)
    ref_time = sim_avail if sim_avail is not None else t_ing
    deadline = Timestamp(at=ref_time.at + timedelta(seconds=spec.sla_target_s), basis=ref_time.basis)

    evidence = list(d.evidence) or [
        EvidenceRef(
            kind="source_record",
            uri=f"urn:orbital-edge:source-record:{d.source.provider}:{d.source.dataset}:{d.source.record_key}",
            description="The source record itself (verbatim in source_native).",
            retrievable=False,
        )
    ]
    steps = [
        ProcessingStep(step=s, agent=AGENT, agent_version=__version__, at=t_ing, parameters_ref=p)
        for s, p in (
            ("ingest", None),
            ("normalize", None),
            ("validate", None),
            ("prioritize", policy.ref),
            ("route", policy.ref),
            ("serialize", "oe-c14n-v1"),
        )
    ]
    history = [LifecycleTransition(state=s, at=t_ing) for s in (
        LifecycleState.CREATED, LifecycleState.VALIDATED, LifecycleState.PRIORITIZED)]

    draft = EventObject(
        event_id=event_id,
        trace_id=trace_id_for(event_id),
        timestamps=EventTimestamps(
            observation_time=Timestamp(at=d.observation_time, basis=TimeBasis.SOURCE),
            ingestion_time=t_ing,
            simulated_availability_time=sim_avail,
        ),
        source_native=d.source_native,
        normalized=Normalized(
            detection_type="thermal_anomaly_hotspot",
            geometry=PointGeometry(coordinates=[d.longitude, d.latitude]),
            confidence=d.confidence,
            attributes=d.attributes,
        ),
        derived=Derived(
            event_type="wildfire.potential_fire",
            priority=Priority(
                level=level,
                label=spec.label,
                policy_id=policy.policy_id,
                policy_version=policy.policy_version,
                reason_codes=reason_codes,
            ),
            sla=Sla(
                sla_class=spec.sla_class,
                target_latency_s=spec.sla_target_s,
                reference_time="simulated_availability_time" if sim_avail else "ingestion_time",
                deadline=deadline,
            ),
            routing=Routing(recipients=policy.recipients_by_level[str(level)], rule_codes=[f"ROUTE_LEVEL_{level}"]),
        ),
        evidence=evidence,
        provenance=Provenance(
            source=d.source,
            source_record_sha256=sha256_hex(canonical_bytes(d.source_native.attributes)),
            detection_method_note=d.detection_method_note,
            processing=steps,
        ),
        delivery=DeliveryMetadata(serialized_size_bytes=0),
        lifecycle=Lifecycle(state=LifecycleState.PRIORITIZED, history=history),
        simulation=simulation,
        integrity=Integrity(covered_sections=list(INTEGRITY_SECTIONS), core_sha256="0" * 64),
    )
    return IngestResult(event=finalize_event(draft))


def serialized_size(event: EventObject) -> int:
    """Size of the transmissible object: canonical JSON without the simulation block."""
    data = event.model_dump(mode="json", exclude={"simulation"})
    return len(canonical_bytes(data))


def finalize_event(event: EventObject) -> EventObject:
    """Set the integrity hash and a self-consistent serialized size, then re-validate."""
    data = event.model_dump(mode="json")
    data["integrity"] = Integrity(covered_sections=list(INTEGRITY_SECTIONS), core_sha256=core_hash(data)).model_dump(
        mode="json")
    # The size field is part of the serialized object. Serialize once with size 0, then
    # solve size = base + len(str(size)) - 1 (the "0" placeholder is one digit).
    data["delivery"]["serialized_size_bytes"] = 0
    base = len(canonical_bytes({k: v for k, v in data.items() if k != "simulation"}))
    size = base
    for _ in range(8):
        nxt = base + len(str(size)) - 1
        if nxt == size:
            break
        size = nxt
    data["delivery"]["serialized_size_bytes"] = size
    return EventObject.model_validate(data)


def verify_integrity(event: EventObject) -> bool:
    return core_hash(event.model_dump(mode="json")) == event.integrity.core_sha256


def utc_ts(at: datetime, basis: TimeBasis) -> Timestamp:
    return Timestamp(at=at, basis=basis)
