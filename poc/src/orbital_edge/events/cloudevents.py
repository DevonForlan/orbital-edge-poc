"""Map an Event Object onto a CloudEvents v1.0.2 structured-mode JSON envelope.

Only the core context attributes are used. SLA, priority and provenance stay
inside ``data`` because CloudEvents extension names are limited to [a-z0-9]
(see research/01_DOMAIN_RESEARCH.md section D). This module produces an
envelope intended to satisfy the CloudEvents required attributes; it is not a
certified CloudEvents implementation.
"""

from __future__ import annotations

import re

from orbital_edge.events.model import EventObject

CE_TYPE = "org.orbitaledge.wildfire.potential_fire.v0"
CE_MEDIA_TYPE = "application/cloudevents+json"
_EXT_NAME = re.compile(r"^[a-z0-9]{1,20}$")


def to_cloudevent(ev: EventObject) -> dict:
    src = ev.provenance.source
    envelope = {
        "specversion": "1.0",
        "id": ev.event_id,
        "source": f"urn:orbital-edge:{src.provider.replace(' ', '-').lower()}:{src.dataset}",
        "type": CE_TYPE,
        "time": ev.timestamps.ingestion_time.at.isoformat(),
        "subject": ev.event_id,
        "datacontenttype": "application/json",
        "dataschema": "urn:orbital-edge:schema:event_object.v0.1.0",
        "data": ev.model_dump(mode="json"),
    }
    return envelope


def extension_name_valid(name: str) -> bool:
    return bool(_EXT_NAME.match(name))
