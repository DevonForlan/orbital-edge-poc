"""Level 2 / Level 3 mission profiles (spec/04_BASELINE_DEFINITION.md sections 5-6).

A profile describes ONE mission. Each parameter records value, unit, definition,
source and applicability. Unknown values stay null with status
"to_be_obtained" or "tas_input_required"; nothing is filled in by code.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, model_validator


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


ParamStatus = Literal["verified_public_fact", "source_document_claim", "to_be_obtained", "tas_input_required"]


class ParameterRecord(_Strict):
    value: float | int | str | None
    unit: str | None
    definition: str
    status: ParamStatus
    source_ids: list[str] = []
    applicability: str | None = None
    required_for_simulation: bool = False

    @model_validator(mode="after")
    def _status_matches_value(self) -> "ParameterRecord":
        if self.status in ("to_be_obtained", "tas_input_required") and self.value is not None:
            raise ValueError("a parameter that is still to be obtained must not carry a value")
        if self.status in ("verified_public_fact", "source_document_claim"):
            if self.value is None or not self.source_ids:
                raise ValueError("a sourced parameter needs a value and at least one source id")
        return self


class MissionProfile(_Strict):
    profile_id: str
    baseline_level: Literal["L2_public_mission_profile", "L3_tas_operational"]
    mission: str
    description: str
    parameters: dict[str, ParameterRecord]
    notes: list[str] = []

    def missing_required(self) -> list[str]:
        return sorted(k for k, p in self.parameters.items() if p.required_for_simulation and p.value is None)


def load_mission_profile(path: str | Path) -> MissionProfile:
    return MissionProfile.model_validate(json.loads(Path(path).read_text(encoding="utf-8")))
