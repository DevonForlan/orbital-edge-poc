"""Deterministic serialization, hashing and identifiers.

``oe-c14n-v1``: JSON, keys sorted, separators (",", ":"), UTF-8, NaN/Infinity
rejected. It is close in spirit to RFC 8785 (JCS) but is NOT claimed to be
JCS-conformant (number formatting is Python's, not ECMAScript's).
"""

from __future__ import annotations

import hashlib
import json
import uuid
from typing import Any

# Fixed namespace so the same source record always yields the same event_id.
EVENT_ID_NAMESPACE = uuid.UUID("5d0c7a52-3b51-4f43-9b0e-6f72626974ed")

INTEGRITY_SECTIONS = ("schema_version", "event_id", "source_native", "normalized", "derived", "evidence", "provenance")


def canonical_json(obj: Any) -> str:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)


def canonical_bytes(obj: Any) -> bytes:
    return canonical_json(obj).encode("utf-8")


def sha256_hex(data: bytes | str) -> str:
    if isinstance(data, str):
        data = data.encode("utf-8")
    return hashlib.sha256(data).hexdigest()


def event_id_for(provider: str, dataset: str, record_key: str) -> str:
    return str(uuid.uuid5(EVENT_ID_NAMESPACE, f"{provider}|{dataset}|{record_key}"))


def trace_id_for(event_id: str) -> str:
    return sha256_hex(f"trace|{event_id}")[:32]


def core_hash(event_json: dict[str, Any]) -> str:
    """Hash over the sections that must not change after creation."""
    core = {k: event_json[k] for k in INTEGRITY_SECTIONS if k in event_json}
    return sha256_hex(canonical_bytes(core))


def unit_interval(*parts: object) -> float:
    """Deterministic pseudo-random number in [0, 1) from the given parts.

    Used for common-random-number failure draws: the same (seed, event, attempt)
    gets the same draw under every scheduling policy.
    """
    h = sha256_hex("|".join(str(p) for p in parts))
    return int(h[:13], 16) / float(16**13)
