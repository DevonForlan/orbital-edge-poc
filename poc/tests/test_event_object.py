"""Event Object contract tests (spec/03_EVENT_OBJECT_CONTRACT.md)."""

from __future__ import annotations

from datetime import timedelta

import pytest
from pydantic import ValidationError

from orbital_edge.events.canonical import canonical_bytes
from orbital_edge.events.cloudevents import to_cloudevent
from orbital_edge.events.factory import build_event, serialized_size, verify_integrity
from orbital_edge.events.model import (
    CategoricalConfidence,
    DataOrigin,
    EventObject,
    EventTimestamps,
    PercentConfidence,
    PointGeometry,
    ProbabilityConfidence,
    TimeBasis,
    Timestamp,
)

from conftest import T0, make_detection


def test_build_valid_event_has_all_contract_sections(sim_event):
    ev = sim_event()
    data = ev.model_dump(mode="json")
    for key in ("schema_version", "event_id", "trace_id", "timestamps", "source_native", "normalized", "derived",
                "evidence", "provenance", "delivery", "lifecycle", "simulation", "integrity"):
        assert key in data
    assert data["schema_version"] == "0.1.0"
    assert ev.derived.sla.nature == "controlled_simulation_target"
    assert ev.lifecycle.state.value == "prioritized"
    assert [h.state.value for h in ev.lifecycle.history] == ["created", "validated", "prioritized"]


def test_event_id_is_deterministic_and_trace_id_derived(sim_event):
    a, b = sim_event(key="same"), sim_event(key="same")
    assert a.event_id == b.event_id and a.trace_id == b.trace_id
    assert sim_event(key="other").event_id != a.event_id


def test_categorical_confidence_is_never_a_probability(sim_event):
    ev = sim_event(conf="high")
    c = ev.normalized.confidence
    assert isinstance(c, CategoricalConfidence)
    assert c.value == "high" and c.source_value == "h" and c.is_probability is False
    with pytest.raises(ValidationError):
        CategoricalConfidence(value="high", source_value="h", is_probability=True)


def test_percent_confidence_is_not_a_probability():
    c = PercentConfidence(value=85, source_value="85")
    assert c.is_probability is False
    with pytest.raises(ValidationError):
        PercentConfidence(value=101, source_value="101")


def test_probability_requires_calibration_reference():
    with pytest.raises(ValidationError):
        ProbabilityConfidence(value=0.8, source_value="0.8", calibration_reference="")


def test_geojson_order_lon_lat_and_ranges():
    PointGeometry(coordinates=[179.9, -89.9])
    with pytest.raises(ValidationError):
        PointGeometry(coordinates=[45.0, 120.0])  # lat out of range
    with pytest.raises(ValidationError):
        PointGeometry(coordinates=[200.0, 10.0])


def test_observation_time_must_be_source_basis():
    with pytest.raises(ValidationError):
        EventTimestamps(observation_time=Timestamp(at=T0, basis=TimeBasis.SIMULATED),
                        ingestion_time=Timestamp(at=T0, basis=TimeBasis.WALL_CLOCK))


def test_simulated_availability_cannot_precede_observation():
    with pytest.raises(ValidationError):
        EventTimestamps(observation_time=Timestamp(at=T0, basis=TimeBasis.SOURCE),
                        ingestion_time=Timestamp(at=T0, basis=TimeBasis.SIMULATED),
                        simulated_availability_time=Timestamp(at=T0 - timedelta(seconds=1),
                                                              basis=TimeBasis.SIMULATED))


def test_delivery_timestamp_chain_must_be_ordered():
    obs = Timestamp(at=T0, basis=TimeBasis.SOURCE)
    s = lambda sec: Timestamp(at=T0 + timedelta(seconds=sec), basis=TimeBasis.SIMULATED)  # noqa: E731
    with pytest.raises(ValidationError):
        EventTimestamps(observation_time=obs, ingestion_time=s(0), queue_entry_time=s(10), scheduled_time=s(5))


def test_simulation_block_and_availability_time_go_together(sim_event):
    data = sim_event().model_dump(mode="json")
    data["simulation"] = None
    with pytest.raises(ValidationError):
        EventObject.model_validate(data)


def test_extra_fields_rejected(sim_event):
    data = sim_event().model_dump(mode="json")
    data["unexpected"] = 1
    with pytest.raises(ValidationError):
        EventObject.model_validate(data)


def test_integrity_hash_detects_tampering(sim_event):
    ev = sim_event()
    assert verify_integrity(ev)
    data = ev.model_dump(mode="json")
    data["normalized"]["attributes"]["frp_mw"] = 999.0
    assert not verify_integrity(EventObject.model_validate(data))


def test_serialized_size_is_self_consistent(sim_event):
    ev = sim_event()
    assert ev.delivery.serialized_size_bytes == serialized_size(ev)
    assert ev.delivery.serialized_size_bytes == len(canonical_bytes(ev.model_dump(mode="json", exclude={"simulation"})))


def test_source_native_kept_verbatim(sim_event):
    ev = sim_event(conf="low", frp=3.5)
    assert ev.source_native.attributes == {"id": "t-1", "confidence": "l", "frp": 3.5}


def test_public_origin_without_provenance_is_rejected(policy):
    d = make_detection(origin=DataOrigin.PUBLIC_DATASET)  # lacks version/uri/retrieved_at/license
    res = build_event(d, policy, ingestion_time=Timestamp(at=T0, basis=TimeBasis.WALL_CLOCK))
    assert res.event is None
    assert set(res.rejection.reason_codes) == {
        "V01_MISSING_PROVENANCE:product_version", "V01_MISSING_PROVENANCE:retrieval_uri",
        "V01_MISSING_PROVENANCE:retrieved_at", "V01_MISSING_PROVENANCE:license_note"}


def test_non_utc_observation_rejected(policy):
    from datetime import timezone
    d = make_detection().model_copy(update={"observation_time": T0.astimezone(timezone(timedelta(hours=8)))})
    res = build_event(d, policy, ingestion_time=Timestamp(at=T0, basis=TimeBasis.WALL_CLOCK))
    assert res.rejection and "V04_OBSERVATION_TIME_NOT_UTC" in res.rejection.reason_codes


def test_cloudevents_envelope_has_required_attributes(sim_event):
    ce = to_cloudevent(sim_event())
    for attr in ("id", "source", "specversion", "type"):
        assert ce[attr]
    assert ce["specversion"] == "1.0"
    # attribute names must be [a-z0-9]
    assert all(k.isalnum() and k.islower() for k in ce)
