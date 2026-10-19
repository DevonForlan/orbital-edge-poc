"""Priority / SLA rule tests (spec/01 section 6)."""

from __future__ import annotations

import copy
import json

import pytest
from pydantic import ValidationError

from orbital_edge.policies.priority_rules import PriorityPolicy

from conftest import POC_ROOT, make_detection

RAW = json.loads((POC_ROOT / "policies" / "wildfire_priority_v0.1.0.json").read_text(encoding="utf-8"))


def _variant(**changes) -> dict:
    d = copy.deepcopy(RAW)
    d.update(changes)
    return d


def test_shipped_policy_is_valid_and_versioned(policy):
    assert policy.ref == "wildfire-priority@0.1.0"
    assert policy.nature == "controlled_assumption"


@pytest.mark.parametrize("kw,expected_level,expected_codes", [
    (dict(conf="high", lon=12.5, lat=41.5), 1, ["R01_WATCH_ZONE_HIGH_CONF", "R03_WATCH_ZONE_ANY", "R05_HIGH_CONF"]),
    (dict(conf="nominal", frp=25.0, lon=12.5, lat=41.5), 1, ["R02_WATCH_ZONE_FRP", "R03_WATCH_ZONE_ANY",
                                                            "R06_NOMINAL_CONF"]),
    (dict(conf="low", lon=12.5, lat=41.5), 2, ["R03_WATCH_ZONE_ANY", "R07_LOW_CONF"]),
    (dict(conf="high", frp=60.0), 2, ["R04_HIGH_CONF_FRP", "R05_HIGH_CONF"]),
    (dict(conf="high", frp=5.0), 3, ["R05_HIGH_CONF"]),
    (dict(conf="low"), 4, ["R07_LOW_CONF"]),
])
def test_rule_evaluation_and_reason_codes(policy, kw, expected_level, expected_codes):
    level, codes = policy.evaluate(make_detection(**kw))
    assert level == expected_level
    assert codes == expected_codes


def test_priority_is_not_confidence(policy):
    # a low-confidence detection in a watch zone outranks a high-confidence one outside
    low_in_zone, _ = policy.evaluate(make_detection(conf="low", lon=12.5, lat=41.5))
    high_outside, _ = policy.evaluate(make_detection(conf="high", frp=5.0))
    assert low_in_zone < high_outside


def test_default_rule_when_nothing_matches(policy):
    from orbital_edge.events.model import NoConfidence
    d = make_detection().model_copy(update={"confidence": NoConfidence()})
    assert policy.evaluate(d) == (4, ["R99_DEFAULT"])


def test_evaluation_independent_of_rule_order(policy):
    rev = PriorityPolicy.model_validate(_variant(rules=list(reversed(RAW["rules"]))))
    for kw in (dict(conf="high", lon=12.5, lat=41.5), dict(conf="nominal", frp=60.0), dict(conf="low")):
        assert rev.evaluate(make_detection(**kw)) == policy.evaluate(make_detection(**kw))


@pytest.mark.parametrize("mutate,msg", [
    (lambda d: d["levels"].pop(1), "contiguous"),
    (lambda d: d["levels"][0].update(sla_target_s=99999), "non-decreasing"),
    (lambda d: d["rules"].append(dict(d["rules"][0])), "unique"),
    (lambda d: d["rules"][0].update(level=7), "unknown level"),
    (lambda d: d["recipients_by_level"].pop("4"), "recipients_by_level"),
    (lambda d: d["watch_zones"][0].update(bbox=[13, 41, 12, 42]), "bbox"),
    (lambda d: d["rules"][0].update(when={}), "at least one condition"),
    (lambda d: d.update(policy_version="v1"), "pattern"),
])
def test_invalid_policies_rejected(mutate, msg):
    d = copy.deepcopy(RAW)
    mutate(d)
    with pytest.raises(ValidationError, match=msg):
        PriorityPolicy.model_validate(d)


def test_sla_deadline_derived_from_reference_time(sim_event):
    ev = sim_event(conf="low")
    delta = ev.derived.sla.deadline.at - ev.timestamps.simulated_availability_time.at
    assert delta.total_seconds() == ev.derived.sla.target_latency_s == 43200
    assert ev.derived.routing.recipients == ["workflow:batch-archive"]
