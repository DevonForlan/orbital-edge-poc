"""Deterministic, versioned priority / SLA rules (spec/01 section 6).

Rules use a fixed predicate vocabulary (no expression evaluation). Every
predicate in a rule must hold for the rule to match. The event's priority level
is the most urgent level among matched rules; reason codes list every matched
rule. If nothing matches, the default rule applies.

All thresholds in shipped policy files are CONTROLLED_ASSUMPTIONs for
simulation. They are not fire-science thresholds and not customer SLAs.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from orbital_edge.events.model import CategoricalConfidence, DetectionInput, PercentConfidence


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class LevelSpec(_Strict):
    level: Annotated[int, Field(ge=1, le=9)]
    label: str
    sla_class: str
    sla_target_s: Annotated[int, Field(gt=0)]


class WatchZone(_Strict):
    zone_id: str
    bbox: Annotated[list[float], Field(min_length=4, max_length=4)] = Field(
        description="[min_lon, min_lat, max_lon, max_lat], WGS 84"
    )
    origin: Literal["controlled_assumption", "public_dataset", "tas_input"]
    note: str | None = None

    @model_validator(mode="after")
    def _bbox(self) -> "WatchZone":
        x0, y0, x1, y1 = self.bbox
        if not (-180 <= x0 < x1 <= 180 and -90 <= y0 < y1 <= 90):
            raise ValueError(f"invalid bbox for zone {self.zone_id}")
        return self

    def contains(self, lon: float, lat: float) -> bool:
        x0, y0, x1, y1 = self.bbox
        return x0 <= lon <= x1 and y0 <= lat <= y1


class Conditions(_Strict):
    confidence_category_in: list[Literal["low", "nominal", "high"]] | None = None
    confidence_percent_gte: Annotated[int, Field(ge=0, le=100)] | None = None
    frp_mw_gte: Annotated[float, Field(ge=0)] | None = None
    in_watch_zone: bool | None = None
    day_night_in: list[Literal["day", "night"]] | None = None

    @model_validator(mode="after")
    def _non_empty(self) -> "Conditions":
        if all(v is None for v in self.model_dump().values()):
            raise ValueError("a rule needs at least one condition")
        return self


class Rule(_Strict):
    code: str = Field(pattern=r"^R[0-9]{2}_[A-Z0-9_]+$")
    level: Annotated[int, Field(ge=1, le=9)]
    when: Conditions
    description: str


class AgingSpec(_Strict):
    """Starvation prevention used by the Orbital Edge scheduling policy."""

    step_s: Annotated[int, Field(gt=0)]
    max_promotion_levels: Annotated[int, Field(ge=0)]
    floor_level: Annotated[int, Field(ge=1)] = 1


class PriorityPolicy(_Strict):
    policy_id: str
    policy_version: str = Field(pattern=r"^\d+\.\d+\.\d+$")
    nature: Literal["controlled_assumption"]
    description: str
    levels: list[LevelSpec] = Field(min_length=1)
    rules: list[Rule]
    default_rule_code: str = Field(pattern=r"^R[0-9]{2}_[A-Z0-9_]+$")
    default_level: int
    watch_zones: list[WatchZone] = Field(default_factory=list)
    recipients_by_level: dict[str, list[str]]
    aging: AgingSpec

    @model_validator(mode="after")
    def _validate(self) -> "PriorityPolicy":
        levels = [lv.level for lv in self.levels]
        if levels != list(range(1, len(levels) + 1)):
            raise ValueError("levels must be contiguous and ordered starting at 1")
        targets = [lv.sla_target_s for lv in self.levels]
        if targets != sorted(targets):
            raise ValueError("sla_target_s must be non-decreasing as urgency decreases")
        codes = [r.code for r in self.rules] + [self.default_rule_code]
        if len(set(codes)) != len(codes):
            raise ValueError("rule codes must be unique (including default)")
        valid = set(levels)
        for r in self.rules:
            if r.level not in valid:
                raise ValueError(f"rule {r.code} references unknown level {r.level}")
        if self.default_level not in valid:
            raise ValueError("default_level is not a defined level")
        if set(self.recipients_by_level) != {str(lv) for lv in levels}:
            raise ValueError("recipients_by_level must define every level")
        if any(not v for v in self.recipients_by_level.values()):
            raise ValueError("every level needs at least one recipient")
        if self.aging.floor_level not in valid:
            raise ValueError("aging.floor_level is not a defined level")
        zone_ids = [z.zone_id for z in self.watch_zones]
        if len(set(zone_ids)) != len(zone_ids):
            raise ValueError("watch zone ids must be unique")
        return self

    @property
    def ref(self) -> str:
        return f"{self.policy_id}@{self.policy_version}"

    def level_spec(self, level: int) -> LevelSpec:
        return self.levels[level - 1]

    # ------------------------------------------------------------------ eval

    def _holds(self, c: Conditions, d: DetectionInput) -> bool:
        conf = d.confidence
        if c.confidence_category_in is not None:
            if not isinstance(conf, CategoricalConfidence) or conf.value not in c.confidence_category_in:
                return False
        if c.confidence_percent_gte is not None:
            if not isinstance(conf, PercentConfidence) or conf.value < c.confidence_percent_gte:
                return False
        if c.frp_mw_gte is not None:
            if d.attributes.frp_mw is None or d.attributes.frp_mw < c.frp_mw_gte:
                return False
        if c.in_watch_zone is not None:
            inside = any(z.contains(d.longitude, d.latitude) for z in self.watch_zones)
            if inside != c.in_watch_zone:
                return False
        if c.day_night_in is not None:
            if d.attributes.day_night not in c.day_night_in:
                return False
        return True

    def evaluate(self, d: DetectionInput) -> tuple[int, list[str]]:
        """Return (level, reason_codes). Deterministic and order-independent."""
        matched = [r for r in self.rules if self._holds(r.when, d)]
        if not matched:
            return self.default_level, [self.default_rule_code]
        level = min(r.level for r in matched)
        reasons = [r.code for r in sorted(matched, key=lambda r: (r.level, r.code))]
        return level, reasons


def load_priority_policy(path: str | Path) -> PriorityPolicy:
    return PriorityPolicy.model_validate(json.loads(Path(path).read_text(encoding="utf-8")))
