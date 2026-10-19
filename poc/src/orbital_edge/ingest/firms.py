"""NASA FIRMS active-fire CSV adapters (research/02_PUBLIC_DATASET_CATALOG.md).

Only mapping, never reinterpretation:
* VIIRS ``confidence`` is categorical. The keyless NRT CSV uses the words
  low / nominal / high; other FIRMS outputs are reported to use l / n / h or
  L / N / H. Both map to CategoricalConfidence, the verbatim value is kept.
* MODIS ``confidence`` is 0-100 -> PercentConfidence (NOT a probability).
* ``acq_date`` + ``acq_time`` (HHMM, UTC) -> observation_time. This is the
  satellite overpass time, not the time the detection became available.
"""

from __future__ import annotations

import csv
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from orbital_edge.events.model import (
    CategoricalConfidence,
    DataOrigin,
    DetectionAttributes,
    DetectionInput,
    EvidenceRef,
    PercentConfidence,
    SourceNative,
    SourceReference,
)

VIIRS_CONFIDENCE = {"l": "low", "n": "nominal", "h": "high", "low": "low", "nominal": "nominal", "high": "high"}
DAYNIGHT = {"D": "day", "N": "night"}


@dataclass(frozen=True)
class FirmsFileProvenance:
    """Sidecar metadata of a downloaded FIRMS file (see datasets/public/*/*.provenance.json)."""

    dataset: str
    instrument: str  # "VIIRS" or "MODIS"; the NRT CSV has no instrument column
    retrieval_uri: str
    retrieved_at: datetime
    license_note: str
    sha256: str


class FirmsRowError(ValueError):
    pass


def _f(row: dict, key: str) -> float | None:
    v = (row.get(key) or "").strip()
    return float(v) if v else None


def observation_time(row: dict) -> datetime:
    d = row["acq_date"].strip()
    hhmm = row["acq_time"].strip().zfill(4)
    return datetime.strptime(f"{d} {hhmm}", "%Y-%m-%d %H%M").replace(tzinfo=timezone.utc)


def _record_key(row: dict, occurrence: int) -> str:
    base = "|".join(row.get(k, "").strip() for k in ("acq_date", "acq_time", "satellite", "latitude", "longitude"))
    return base if occurrence == 0 else f"{base}#{occurrence}"


def row_to_detection(row: dict, prov: FirmsFileProvenance, occurrence: int = 0) -> DetectionInput:
    instrument = ((row.get("instrument") or "").strip() or prov.instrument).upper()
    raw_conf = (row.get("confidence") or "").strip()
    try:
        lat, lon = float(row["latitude"]), float(row["longitude"])
    except (KeyError, ValueError) as exc:
        raise FirmsRowError(f"bad coordinates: {exc}") from exc

    if instrument == "VIIRS":
        if raw_conf.lower() not in VIIRS_CONFIDENCE:
            raise FirmsRowError(f"unknown VIIRS confidence code {raw_conf!r}")
        confidence = CategoricalConfidence(value=VIIRS_CONFIDENCE[raw_conf.lower()], source_value=raw_conf)  # type: ignore[arg-type]
        brightness_field = "bright_ti4"
    elif instrument == "MODIS":
        if not raw_conf.isdigit():
            raise FirmsRowError(f"MODIS confidence must be an integer 0-100, got {raw_conf!r}")
        confidence = PercentConfidence(value=int(raw_conf), source_value=raw_conf)
        brightness_field = "brightness"
    else:
        raise FirmsRowError(f"unsupported instrument {instrument!r}")

    key = _record_key(row, occurrence)
    return DetectionInput(
        source=SourceReference(
            provider="NASA FIRMS",
            dataset=prov.dataset,
            product_version=(row.get("version") or "").strip() or None,
            record_key=key,
            retrieval_uri=prov.retrieval_uri,
            retrieved_at=prov.retrieved_at,
            license_note=prov.license_note,
            data_origin=DataOrigin.PUBLIC_DATASET,
        ),
        source_native=SourceNative(
            record_format=f"firms_{instrument.lower()}_csv",
            attributes={k: (v if v != "" else None) for k, v in row.items() if k is not None},
        ),
        observation_time=observation_time(row),
        longitude=lon,
        latitude=lat,
        confidence=confidence,
        attributes=DetectionAttributes(
            frp_mw=_f(row, "frp"),
            brightness_k=_f(row, brightness_field),
            brightness_field=brightness_field,
            day_night=DAYNIGHT.get((row.get("daynight") or "").strip().upper()),  # type: ignore[arg-type]
            platform=(row.get("satellite") or "").strip() or None,
            instrument=instrument,
        ),
        evidence=[
            EvidenceRef(
                kind="source_record",
                uri=f"{prov.retrieval_uri}#record={key}",
                media_type="text/csv",
                description=f"Row of FIRMS file sha256={prov.sha256[:16]}...",
                retrievable=False,  # NRT files rotate; the archived copy is the fixture, not the URL
            )
        ],
        detection_method_note="FIRMS active fire / thermal anomaly product; detection performed by NASA processing, "
        "not by Orbital Edge.",
    )


def read_firms_csv(path: str | Path, prov: FirmsFileProvenance, max_records: int | None = None) -> Iterator[DetectionInput | FirmsRowError]:
    """Yield detections in file order. Bad rows are yielded as errors, not dropped silently."""
    seen: dict[str, int] = {}
    with open(path, newline="", encoding="utf-8") as fh:
        for i, row in enumerate(csv.DictReader(fh)):
            if max_records is not None and i >= max_records:
                return
            base = _record_key(row, 0)
            occ = seen.get(base, 0)
            seen[base] = occ + 1
            try:
                yield row_to_detection(row, prov, occ)
            except (FirmsRowError, ValueError) as exc:
                yield FirmsRowError(f"row {i + 2}: {exc}")
