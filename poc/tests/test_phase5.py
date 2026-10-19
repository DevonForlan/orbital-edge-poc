"""Phase 5 tests: ablations, new metrics, sensitivity-sweep machinery, golden regressions."""

from __future__ import annotations

import filecmp
import json
import random

import pytest

from orbital_edge.events.canonical import canonical_json, sha256_hex
from orbital_edge.experiments import runner, sweep
from orbital_edge.experiments.metrics import compute_metrics
from orbital_edge.experiments.scenario import load_scenario
from orbital_edge.policies.scheduling import ABLATIONS, OrbitalEdgeParams, OrbitalEdgePolicy, make_policy
from orbital_edge.simulator.engine import run
from orbital_edge.simulator.types import ContactWindow, HandoffModel, LinkModel, LinkView, QueueEntry, SimEvent

from conftest import POC_ROOT

R = 8000
BASE = OrbitalEdgeParams(aging_step_s=100, max_promotion_levels=2, floor_level=2)
GOLDEN = POC_ROOT / "tests" / "golden"


def digest(result) -> str:
    return sha256_hex(canonical_json([r.to_dict() for r in result.records]))


# ------------------------------------------------------------------ ablations


def test_ablation_registry_switches_exactly_named_mechanisms():
    assert ABLATIONS["orbital_edge"] == {}
    assert ABLATIONS["oe_no_aging"] == {"aging_enabled": False}
    assert ABLATIONS["oe_no_sla_order"] == {"deadline_order": False}
    assert ABLATIONS["oe_no_feasibility"] == {"demote_unmeetable": False}
    pol = make_policy("oe_no_aging", oe_params=BASE)
    assert pol.name == "oe_no_aging" and pol.params.demote_unmeetable and pol.params.deadline_order


@pytest.mark.parametrize("name", sorted(ABLATIONS))
def test_inlined_select_equals_sort_key_for_every_variant(name):
    pol = make_policy(name, oe_params=BASE)
    rnd = random.Random(name)
    for _ in range(150):
        queue = tuple(QueueEntry(SimEvent(f"e{i}", rnd.randrange(0, 100_000), 50, rnd.randint(1, 4),
                                          rnd.choice([None, rnd.randrange(0, 300_000)])),
                                 remaining_bytes=rnd.randint(1, 5000), queue_entry_ms=0)
                      for i in range(rnd.randint(1, 25)))
        now = rnd.randrange(0, 400_000)
        link = LinkView(rate_bps=rnd.choice([800, 8000]), window_end_ms=now + 1000)
        assert pol.select(queue, now, link) is min(queue, key=lambda e: pol.sort_key(e, now, link))


def test_priority_edf_equals_priority_only_when_targets_are_constant_per_level():
    """Deadline = availability + per-level constant, so EDF inside a level is FIFO."""
    s = load_scenario(POC_ROOT / "scenarios" / "S02_congestion.json")
    p = runner.prepare(s)
    a, _ = runner.simulate(p, s, "priority_only")
    b, _ = runner.simulate(p, s, "priority_edf")
    assert digest(a) == digest(b)


def test_no_aging_keeps_base_level():
    pol = make_policy("oe_no_aging", oe_params=BASE)
    e = QueueEntry(SimEvent("x", 0, 10, 4, 10**9), remaining_bytes=10, queue_entry_ms=0)
    assert pol.effective_level(e, 10**9) == 4


def test_heap_used_only_for_time_invariant_variants():
    assert make_policy("priority_edf", oe_params=BASE).time_invariant_key is True
    for n in ("orbital_edge", "oe_no_aging", "oe_no_sla_order", "oe_no_feasibility"):
        assert make_policy(n, oe_params=BASE).time_invariant_key is False


# -------------------------------------------------------------------- metrics


def _two_event_overload():
    events = [SimEvent("a", 0, 100, 1, 10_000, True), SimEvent("b", 0, 100, 2, 10_000, False)]
    res = run(events, [ContactWindow("W", 0, 150, R)], [], LinkModel(), HandoffModel(), make_policy("fifo"),
              seed=1, horizon_ms=1000)
    return res


def test_censored_wait_is_lower_bound_and_counts_never_transmitted():
    events = [SimEvent("a", 0, 100, 1, 10_000), SimEvent("b", 0, 100, 1, 10_000), SimEvent("c", 0, 100, 1, 10_000)]
    res = run(events, [ContactWindow("W", 0, 150, R)], [], LinkModel(), HandoffModel(), make_policy("fifo"),
              seed=1, horizon_ms=1000)
    m = compute_metrics(res)
    # a: wait 0; b: started at 100 (wait 0.1 s); c: never transmitted -> horizon - 0 = 1.0 s (lower bound)
    assert m["overall"]["queue_wait_s"]["n"] == 2
    assert m["overall"]["queue_wait_censored_lb_s"]["n"] == 3
    assert m["overall"]["queue_wait_censored_lb_s"]["max"] == 1.0
    assert m["overall"]["never_transmitted"] == 1


def test_feasible_only_population_and_miss_breakdown():
    m = compute_metrics(_two_event_overload())
    assert m["overall"]["sla_feasible_only"] == {"n": 1, "met": 1, "missed": 0, "rate": 1.0}
    dm = m["overall"]["deadline_misses"]
    assert dm["late_delivered"] + dm["undelivered"] == m["overall"]["sla"]["missed"]


def test_macro_average_is_unweighted_mean_of_levels():
    m = compute_metrics(_two_event_overload())
    rates = [b["sla"]["rate"] for b in m["by_level"].values()]
    assert m["sla_macro_avg_by_level"] == sum(rates) / len(rates)


def test_wasted_bytes_counts_partial_and_failed_bytes():
    events = [SimEvent("a", 0, 100, 1, None), SimEvent("b", 0, 100, 1, None)]
    res = run(events, [ContactWindow("W1", 0, 150, R), ContactWindow("W2", 500, 700, R)], [],
              LinkModel(partial_transmission="restart"), HandoffModel(), make_policy("fifo"), seed=1, horizon_ms=1000)
    m = compute_metrics(res)
    assert m["wasted_bytes"] == 50  # b's first 50 bytes were lost at the window end (restart mode)


# --------------------------------------------------------- scenario features


def test_irregular_contact_plan_deterministic_non_overlapping_and_seed_independent():
    s = load_scenario(POC_ROOT / "scenarios" / "S01_normal_workload.json")
    plan = {"kind": "irregular", "first_start_s": 1800, "count": 30, "duration_s_range": [240, 960],
            "gap_s_range": [1500, 8700], "rate_bps": 9600, "plan_seed": 5}
    a = s.model_validate({**s.model_dump(mode="json"), "contact_plan": plan})
    b = s.model_validate({**s.model_dump(mode="json"), "contact_plan": plan, "seed": 99})
    wa, wb = runner._windows(a), runner._windows(b)
    assert wa == wb  # same plan for any workload seed
    assert all(x.end_ms <= y.start_ms for x, y in zip(wa, wa[1:]))
    assert all(240_000 <= w.end_ms - w.start_ms <= 960_000 for w in wa)


def test_sla_scale_derives_traceable_policy_and_consistent_deadlines():
    s = load_scenario(POC_ROOT / "scenarios" / "S01_normal_workload.json")
    tight = s.model_validate({**s.model_dump(mode="json"), "sla_scale": 0.5})
    p = runner.prepare(tight)
    assert p.policy.policy_id == "wildfire-priority-sla-x0.5"
    assert [lv.sla_target_s for lv in p.policy.levels] == [450, 1800, 5400, 21600]
    assert all(sweep.unit_checks(p, tight).values())


# ----------------------------------------------------------------- sweep core


def test_classify_rules():
    assert sweep.classify([(0.5, 0.4)] * 10, "sla_overall")["label"] == "better"
    assert sweep.classify([(0.4, 0.5)] * 10, "sla_overall")["label"] == "worse"
    assert sweep.classify([(0.41, 0.40)] * 10, "sla_overall")["label"] == "tie"
    assert sweep.classify([(0.5, 0.4)] * 5 + [(0.4, 0.5)] * 5, "sla_overall")["label"] == "mixed"
    # lower is better for waits
    assert sweep.classify([(100.0, 5000.0)] * 10, "crit_wait_p95_censored_lb_s")["label"] == "better"


def test_load_levels_hit_target_offered_load(tmp_path):
    out = sweep.run_sweep(POC_ROOT / "sweeps" / "phase5_sensitivity.json", tmp_path, workers=1,
                          seeds_override=[1001], cells_filter=["O_load_low", "C00_center", "O_load_overload"])
    loads = {r["cell_id"]: r["offered_load"] for r in out["rows"] if r["policy"] == "fifo"}
    assert loads["O_load_low"] == pytest.approx(0.3, rel=0.05)
    assert loads["C00_center"] == pytest.approx(1.0, rel=0.05)
    assert loads["O_load_overload"] == pytest.approx(1.5, rel=0.05)


def test_mini_sweep_is_reproducible_and_credible(tmp_path):
    cfg = POC_ROOT / "sweeps" / "phase5_sensitivity.json"
    kw = dict(workers=1, seeds_override=[1001, 1002], cells_filter=["C00_center", "O_comms_interrupted"])
    a = sweep.run_sweep(cfg, tmp_path / "a", **kw)
    sweep.run_sweep(cfg, tmp_path / "b", **kw)
    cred = a["manifest"]["credibility"]
    assert cred["invariants_all_ok"] and cred["units_all_ok"] and cred["replay_all_ok"]
    assert cred["replay_checks"] == 2 * 8  # first seed of each cell, every policy
    names = sorted(p.name for p in (tmp_path / "a").iterdir())
    match, mismatch, errors = filecmp.cmpfiles(tmp_path / "a", tmp_path / "b", names, shallow=False)
    assert not mismatch and not errors
    # paired: inside one (cell, seed) every policy shares the input fingerprint
    groups = {}
    for r in a["rows"]:
        groups.setdefault((r["cell_id"], r["seed"]), set()).add(r["input_fingerprint"])
    assert all(len(v) == 1 for v in groups.values())


# ---------------------------------------------------------- golden regression


@pytest.mark.parametrize("sid", ["S01_normal_workload", "S02_congestion"])
def test_golden_key_metrics(sid):
    """Pins key Level 1 metrics. If a change is intentional, regenerate with
    `python tools/update_golden.py` and record the reason in DEVELOPMENT_STATUS.md."""
    golden = json.loads((GOLDEN / f"{sid}.json").read_text(encoding="utf-8"))
    s = load_scenario(POC_ROOT / "scenarios" / f"{sid}.json")
    p = runner.prepare(s)
    assert p.fingerprint == golden["input_fingerprint"]
    for name, exp in golden["policies"].items():
        res, m = runner.simulate(p, s, name)
        assert digest(res) == exp["records_sha256"], name
        assert m["overall"]["sla"]["met"] == exp["sla_met"], name
        assert m["critical"]["queue_wait_s"]["p95"] == exp["critical_p95_wait_s"], name
