"""Public-data fixture tests (NASA FIRMS NOAA-20 VIIRS NRT, downloaded 2026-10-14). No network access."""

from __future__ import annotations

import csv
import hashlib
import json
from datetime import datetime, timezone

import pytest

from orbital_edge.events.model import CategoricalConfidence, PercentConfidence
from orbital_edge.ingest.firms import FirmsFileProvenance, FirmsRowError, read_firms_csv, row_to_detection

from conftest import POC_ROOT

pytestmark = pytest.mark.public_data
D = POC_ROOT / "datasets" / "public" / "firms_noaa20_viirs_nrt_global_24h"
RAW = D / "J1_VIIRS_C2_Global_24h_20261014.csv"
ITALY = D / "subset_italy_20261014.csv"
HEADER = "latitude,longitude,bright_ti4,scan,track,acq_date,acq_time,satellite,confidence,version,bright_ti5,frp,daynight"


def sidecar(p):
    return json.loads(p.with_name(p.name + ".provenance.json").read_text(encoding="utf-8"))


def prov(p) -> FirmsFileProvenance:
    m = sidecar(p)
    return FirmsFileProvenance(m["dataset"], m["instrument"], m["retrieval_uri"],
                               datetime.fromisoformat(m["retrieved_at"]), m["license_note"], m["sha256"])


@pytest.mark.parametrize("path", [RAW, ITALY, D / "subset_australia_20261014.csv"])
def test_files_match_recorded_hashes(path):
    assert hashlib.sha256(path.read_bytes()).hexdigest() == sidecar(path)["sha256"]


def test_subset_derivation_records_parent_hash():
    assert sidecar(ITALY)["derived_from"]["sha256"] == sidecar(RAW)["sha256"]


def test_header_matches_verified_header():
    assert RAW.read_text(encoding="utf-8").splitlines()[0] == HEADER


def test_italy_subset_ingests_with_categorical_confidence():
    items = list(read_firms_csv(ITALY, prov(ITALY)))
    assert len(items) == 59 and not [i for i in items if isinstance(i, Exception)]
    for d in items:
        assert isinstance(d.confidence, CategoricalConfidence)
        assert d.confidence.source_value in ("low", "nominal", "high")
        assert d.observation_time.tzinfo == timezone.utc
        assert d.source.product_version == "2.0NRT" and d.source.data_origin.value == "public_dataset"
        assert d.attributes.brightness_field == "bright_ti4"


def test_source_native_row_is_verbatim():
    row = next(csv.DictReader(ITALY.open(encoding="utf-8")))
    d = row_to_detection(row, prov(ITALY))
    assert d.source_native.attributes == {k: (v or None) for k, v in row.items()}


def test_acq_time_is_parsed_as_utc_hhmm():
    row = {"latitude": "1", "longitude": "2", "acq_date": "2026-10-12", "acq_time": "54", "confidence": "high",
           "version": "2.0NRT", "frp": "1.0", "daynight": "N", "satellite": "N20", "bright_ti4": "300"}
    d = row_to_detection(row, prov(ITALY))
    assert d.observation_time == datetime(2026, 10, 12, 0, 54, tzinfo=timezone.utc)


def test_unknown_confidence_code_is_an_error_not_a_guess():
    row = {"latitude": "1", "longitude": "2", "acq_date": "2026-10-12", "acq_time": "0054", "confidence": "0.7"}
    with pytest.raises(FirmsRowError):
        row_to_detection(row, prov(ITALY))


def test_modis_percent_confidence_kept_on_source_scale():
    # Synthetic MODIS-shaped test row (not public data): checks scheme handling only.
    p = prov(ITALY)
    p = FirmsFileProvenance(p.dataset, "MODIS", p.retrieval_uri, p.retrieved_at, p.license_note, p.sha256)
    row = {"latitude": "1", "longitude": "2", "acq_date": "2026-10-12", "acq_time": "0054", "confidence": "73",
           "brightness": "320.1", "version": "6.1NRT"}
    d = row_to_detection(row, p)
    assert isinstance(d.confidence, PercentConfidence) and d.confidence.value == 73
    assert d.confidence.is_probability is False
