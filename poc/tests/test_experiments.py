"""Experiment fairness, reproducibility and scenario-matrix tests (spec/02, spec/04, design/07)."""

from __future__ import annotations

import filecmp
import json

import pytest

from orbital_edge.experiments import runner
from orbital_edge.experiments.mission_profile import MissionProfile, load_mission_profile
from orbital_edge.experiments.scenario import Scenario, load_scenario
from orbital_edge.policies.scheduling import REQUIRED_BASELINES

from conftest import POC_ROOT

SCEN = POC_ROOT / "scenarios"
REQUIRED = ["S01", "S02", "S03", "S04", "S05", "S06", "S07", "S08", "S09", "S10"]


def scen(prefix: str) -> Scenario:
    (path,) = list(SCEN.glob(f"{prefix}_*.json"))
    return load_scenario(path)


@pytest.fixture(scope="module")
def results() -> dict[str, dict]:
    """Run every scenario once (S09 runs its own repeats)."""
    return {p: runner.run_scenario(scen(p)) for p in REQUIRED}


def test_matrix_complete_and_ids_match_files():
    for p in REQUIRED:
        s = scen(p)
        assert s.scenario_id.startswith(p)
        assert (SCEN / f"{s.scenario_id}.json").exists()


def test_every_scenario_compares_all_required_baselines():
    for p in REQUIRED:
        assert tuple(scen(p).policies[:3]) == REQUIRED_BASELINES


def test_level1_scenarios_are_labelled_controlled():
    for p in REQUIRED:
        s = scen(p)
        assert s.baseline_level == "L1_controlled_simulation" and s.parameter_origin == "controlled_assumption"


def test_all_invariants_pass_for_every_scenario_and_policy(results):
    for p, out in results.items():
        for name, r in out["results"].items():
            inv = r["metrics"]["invariants"]
            assert inv["all_passed"], (p, name, inv)


def test_inputs_identical_across_policies():
    s = scen("S02")
    a, b = runner.prepare(s), runner.prepare(s)
    assert a.fingerprint == b.fingerprint
    assert [e.size_bytes for e in a.sim_events] == [e.size_bytes for e in b.sim_events]


def test_payload_size_does_not_depend_on_policy(results):
    # same delivered payload per event under every policy where delivered
    out = results["S01"]
    assert len({r["metrics"]["delivered_payload_bytes"] for r in out["results"].values()}) == 1


def test_fifo_and_others_use_same_capacity(results):
    for out in results.values():
        caps = {r["metrics"]["offered_capacity_bytes"] for r in out["results"].values()}
        assert len(caps) == 1


def test_s08_rejects_missing_provenance(results):
    out = results["S08"]
    assert out["manifest"]["events_rejected"] == 3
    codes = sorted(c for r in out["rejections"] for c in r["reason_codes"])
    assert codes == ["V01_MISSING_PROVENANCE:license_note", "V01_MISSING_PROVENANCE:product_version",
                     "V01_MISSING_PROVENANCE:retrieval_uri", "V01_MISSING_PROVENANCE:retrieved_at"]
    for r in out["results"].values():
        assert r["metrics"]["provenance_completeness"] == 1.0


def test_s07_webhook_failures_reported_not_hidden(results):
    for r in results["S07"]["results"].values():
        m = r["metrics"]
        w = m["webhook"]
        failed = w["attempted_events"] - w["acknowledged"]
        assert w["total_attempts"] > w["attempted_events"]          # retries happened
        assert failed > 0 and w["success_rate"] == w["acknowledged"] / w["attempted_events"]
        assert m["workflow_entry_latency_s"]["n"] == w["acknowledged"]  # failed events have no workflow entry
        assert m["lifecycle_completeness"] == 1.0


def test_s09_repeat_runs_identical(results):
    for r in results["S09"]["results"].values():
        assert r["metrics"]["repeatability"] == {**r["metrics"]["repeatability"], "runs": 5, "identical": True}


def test_s10_uses_only_public_data_with_complete_provenance(results):
    out = results["S10"]
    assert out["manifest"]["data_origins"] == {"public_dataset": 7585}
    assert out["manifest"]["adapter_errors"] == 0
    for r in out["results"].values():
        assert r["metrics"]["provenance_completeness"] == 1.0


def test_sla_infeasibility_is_reported(results):
    # contact gaps make some critical targets physically unmeetable; this must be visible
    feas = results["S02"]["manifest"]["sla_feasibility_by_contact_plan"]
    assert feas.get("infeasible_no_contact_before_deadline", 0) > 0


def test_written_outputs_are_byte_identical(tmp_path):
    s = scen("S01")
    a, b = tmp_path / "a", tmp_path / "b"
    o1 = runner.run_scenario(s, out_dir=a)
    o2 = runner.run_scenario(s, out_dir=b)
    rid = o1["manifest"]["run_id"]
    assert rid == o2["manifest"]["run_id"]
    d1, d2 = a / s.scenario_id / rid, b / s.scenario_id / rid
    names = sorted(p.name for p in d1.iterdir())
    assert "comparison.md" in names and "manifest.json" in names
    match, mismatch, errors = filecmp.cmpfiles(d1, d2, names, shallow=False)
    assert not mismatch and not errors


def test_no_wall_clock_in_outputs(results):
    text = json.dumps(results["S01"])
    assert "wall_clock" not in text


def test_seed_changes_workload():
    s = scen("S01")
    other = s.model_copy(update={"seed": s.seed + 1})
    assert runner.prepare(s).fingerprint != runner.prepare(other).fingerprint


@pytest.mark.parametrize("name", ["L2_sentinel2", "L2_phisat2", "L3_tas_template"])
def test_mission_profiles_are_incomplete_and_not_runnable(name):
    prof = load_mission_profile(SCEN / "mission_profiles" / f"{name}.json")
    assert prof.missing_required()
    s = scen("S01").model_copy(update={"baseline_level": prof.baseline_level,
                                       "mission_profile": f"scenarios/mission_profiles/{name}.json"})
    with pytest.raises(runner.ScenarioNotRunnable, match="incomplete"):
        runner.prepare(s)


def test_tas_template_has_no_values():
    prof = load_mission_profile(SCEN / "mission_profiles" / "L3_tas_template.json")
    assert all(p.value is None and p.status == "tas_input_required" for p in prof.parameters.values())


def test_profile_rejects_unsourced_value():
    with pytest.raises(ValueError):
        MissionProfile.model_validate({
            "profile_id": "x", "baseline_level": "L2_public_mission_profile", "mission": "m", "description": "d",
            "parameters": {"rate": {"value": 1, "unit": "bit/s", "definition": "d", "status": "verified_public_fact"}}})
