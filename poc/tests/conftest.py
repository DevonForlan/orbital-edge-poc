from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

import pytest

from orbital_edge.events.factory import build_event
from orbital_edge.events.model import (
    CategoricalConfidence,
    DataOrigin,
    DetectionAttributes,
    DetectionInput,
    SimulationContext,
    SourceNative,
    SourceReference,
    TimeBasis,
    Timestamp,
)
from orbital_edge.policies.priority_rules import load_priority_policy

POC_ROOT = Path(__file__).resolve().parents[1]
T0 = datetime(2026, 1, 1, tzinfo=timezone.utc)


@pytest.fixture(scope="session")
def poc_root() -> Path:
    return POC_ROOT


@pytest.fixture(scope="session")
def policy():
    return load_priority_policy(POC_ROOT / "policies" / "wildfire_priority_v0.1.0.json")


def make_detection(*, key="t-1", conf="nominal", frp=10.0, lon=14.0, lat=44.0, origin=DataOrigin.SYNTHETIC,
                   **source_overrides) -> DetectionInput:
    """Synthetic test detection. Never presented as public data."""
    src = dict(provider="orbital_edge.synthetic", dataset="synthetic:test", record_key=key, data_origin=origin)
    src.update(source_overrides)
    return DetectionInput(
        source=SourceReference(**src),
        source_native=SourceNative(record_format="synthetic_detection",
                                   attributes={"id": key, "confidence": conf[0], "frp": frp}),
        observation_time=T0,
        longitude=lon,
        latitude=lat,
        confidence=CategoricalConfidence(value=conf, source_value=conf[0]),
        attributes=DetectionAttributes(frp_mw=frp, day_night="day"),
    )


@pytest.fixture
def detection_factory():
    return make_detection


@pytest.fixture
def sim_event(policy):
    def _make(**kw):
        d = make_detection(**kw)
        res = build_event(d, policy, ingestion_time=Timestamp(at=T0, basis=TimeBasis.SIMULATED),
                          simulation=SimulationContext(scenario_id="S00_test", availability_offset_s=0))
        assert res.event is not None, res.rejection
        return res.event
    return _make
