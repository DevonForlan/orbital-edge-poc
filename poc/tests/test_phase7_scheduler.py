"""Phase 7 / Issue #1: Scheduler v0.2 candidate mechanisms (design/10)."""

from __future__ import annotations

import random

import pytest

from orbital_edge.events.canonical import canonical_json, sha256_hex
from orbital_edge.experiments import runner
from orbital_edge.experiments.scenario import load_scenario
from orbital_edge.policies.scheduling import V02_VARIANTS, OrbitalEdgeParams, OrbitalEdgePolicy, make_policy
from orbital_edge.simulator.engine import run
from orbital_edge.simulator.types import ContactWindow, HandoffModel, LinkModel, LinkView, QueueEntry, SimEvent

from conftest import POC_ROOT

BASE = OrbitalEdgeParams(aging_step_s=100, max_promotion_levels=2, floor_level=2)
LINK = LinkView(rate_bps=8000, window_end_ms=10**12)  # 1 byte per ms
R = 8000


def q(eid, avail, level, target_ms=None, size=100, remaining=None, full=None) -> QueueEntry:
    dl = None if target_ms is None else avail + target_ms
    full = size if full is None else full
    return QueueEntry(SimEvent(eid, avail, size, level, dl), remaining_bytes=size if remaining is None else remaining,
                      queue_entry_ms=avail, full_bytes=full)


def digest(res) -> str:
    return sha256_hex(canonical_json([r.to_dict() for r in res.records]))


# ---------------------------------------------------------------- registry / compatibility


def test_registry_has_all_27_combinations_and_v01_equivalent():
    assert len(V02_VARIANTS) == 27 and V02_VARIANTS["oe_v02_a0_b0_c0"] == {}


def test_a0_b0_c0_reproduces_v01_records_exactly():
    s = load_scenario(POC_ROOT / "scenarios" / "S02_congestion.json")
    p = runner.prepare(s)
    a, _ = runner.simulate(p, s, "orbital_edge")
    b, _ = runner.simulate(p, s, "oe_v02_a0_b0_c0")
    assert digest(a) == digest(b)


def test_describe_keeps_v01_output_and_lists_v02_fields():
    v01 = make_policy("orbital_edge", oe_params=BASE).describe()
    assert v01["version"] == "0.1.0" and "aging_mode" not in v01["params"] and "resume_mode" not in v01["params"]
    b50 = make_policy("oe_v02_a0_b50_c0", oe_params=BASE).describe()
    assert b50["version"] == "0.2.0-candidate"
    assert b50["params"]["aging_mode"] == "sla_relative" and b50["params"]["aging_sla_fraction"] == 0.5


def test_invalid_parameters_rejected():
    from dataclasses import replace
    for bad in ({"aging_mode": "x"}, {"resume_mode": "x"}, {"aging_sla_fraction": 0}):
        with pytest.raises(ValueError):
            OrbitalEdgePolicy(replace(BASE, **bad))


@pytest.mark.parametrize("name", sorted(V02_VARIANTS))
def test_inlined_select_equals_sort_key(name):
    pol = make_policy(name, oe_params=BASE)
    rnd = random.Random(name)
    for _ in range(120):
        queue = []
        for i in range(rnd.randint(1, 25)):
            size = rnd.randint(10, 3000)
            remaining = rnd.choice([size, rnd.randint(1, size)])  # some entries in progress
            queue.append(q(f"e{i}", rnd.randrange(0, 200_000), rnd.randint(1, 4),
                           rnd.choice([None, rnd.randrange(1, 400_000)]), size=size, remaining=remaining))
        queue = tuple(queue)
        now = rnd.randrange(0, 600_000)
        link = LinkView(rate_bps=rnd.choice([800, 8000]), window_end_ms=now + 1000)
        assert pol.select(queue, now, link) is min(queue, key=lambda e: pol.sort_key(e, now, link))


def test_resume_variants_are_not_heap_eligible():
    assert make_policy("oe_v02_a1_b0_c0", oe_params=BASE).time_invariant_key is False
    assert make_policy("oe_v02_a2_b50_c1", oe_params=BASE).time_invariant_key is False


# ---------------------------------------------------------------- B: SLA-relative aging


def test_sla_relative_promotion_arithmetic():
    pol = make_policy("oe_v02_a0_b50_c0", oe_params=BASE)          # step = 0.5 x own target
    e = q("x", 0, 4, target_ms=100_000)
    assert pol.effective_level(e, 49_999) == 4
    assert pol.effective_level(e, 50_000) == 3
    assert pol.effective_level(e, 100_000) == 2
    assert pol.effective_level(e, 10**9) == 2                       # capped and floored
    assert pol.effective_level(q("c", 0, 1, target_ms=100), 10**9) == 1   # never demotes


def test_sla_relative_step_scales_with_target():
    pol = make_policy("oe_v02_a0_b25_c0", oe_params=BASE)
    tight, relaxed = q("t", 0, 4, target_ms=40_000), q("r", 0, 4, target_ms=400_000)
    assert pol.effective_level(tight, 10_000) == 3 and pol.effective_level(relaxed, 10_000) == 4


def test_fixed_aging_unchanged_and_no_deadline_falls_back_to_fixed_step():
    v01 = make_policy("orbital_edge", oe_params=BASE)
    b = make_policy("oe_v02_a0_b50_c0", oe_params=BASE)
    no_dl = q("n", 0, 4, target_ms=None)
    assert b.effective_level(no_dl, 100_000) == v01.effective_level(no_dl, 100_000) == 3


# ---------------------------------------------------------------- C: L2 protection


def test_c1_promoted_entries_rank_after_natives_but_before_lower_levels():
    pol = make_policy("oe_v02_a0_b0_c1", oe_params=BASE)
    now = 1_000_000
    promoted_l4 = q("p4", 0, 4, target_ms=10**9)                     # aged to effective level 2
    native_l2_unmeetable = q("n2", now - 10, 2, target_ms=20)       # already late
    native_l3 = q("n3", now - 10, 3, target_ms=10**9)
    assert pol.select((promoted_l4, native_l2_unmeetable), now, LINK).event.event_id == "n2"
    assert pol.select((promoted_l4, native_l3), now, LINK).event.event_id == "p4"
    v01 = make_policy("orbital_edge", oe_params=BASE)                 # v0.1 serves the promoted entry first
    assert v01.select((promoted_l4, native_l2_unmeetable), now, LINK).event.event_id == "p4"


def test_c2_floor_three():
    pol = make_policy("oe_v02_a0_b0_c2", oe_params=BASE)
    assert pol.effective_level(q("x", 0, 4, target_ms=10**9), 10**9) == 3
    assert pol.effective_level(q("y", 0, 2, target_ms=10**9), 10**9) == 2


# ---------------------------------------------------------------- A: resume preference


def test_a1_in_progress_entry_is_not_demoted():
    a1 = make_policy("oe_v02_a1_b0_c0", oe_params=BASE)
    v01 = make_policy("orbital_edge", oe_params=BASE)
    now = 10_000
    partial_late = q("p", 0, 2, target_ms=5_000, size=1_000, remaining=400)  # deadline passed, 60 % sent
    fresh = q("f", 9_000, 2, target_ms=100_000, size=1_000)
    assert v01.select((partial_late, fresh), now, LINK).event.event_id == "f"
    assert a1.select((partial_late, fresh), now, LINK).event.event_id == "p"


def test_a2_in_progress_first_within_level_but_not_across_levels():
    a2 = make_policy("oe_v02_a2_b0_c0", oe_params=BASE)
    now = 1_000
    partial = q("p", 500, 3, target_ms=10**6, size=1_000, remaining=500)
    earlier_deadline = q("e", 0, 3, target_ms=2_000, size=10)
    higher_level = q("h", 900, 2, target_ms=10**6, size=10)
    assert a2.select((partial, earlier_deadline), now, LINK).event.event_id == "p"
    assert a2.select((partial, higher_level), now, LINK).event.event_id == "h"


def test_engine_sets_full_bytes_and_resume_changes_choice_after_interruption():
    # W1 interrupts message "a" (level 2, tight deadline); in W2 v0.1 demotes the now-late "a"
    # in favour of "b", while A1 resumes "a".
    events = [SimEvent("a", 0, 100, 2, 120), SimEvent("b", 0, 100, 2, 10_000)]
    windows = [ContactWindow("W1", 0, 60, R), ContactWindow("W2", 1_000, 2_000, R)]
    v01 = run(events, windows, [], LinkModel(), HandoffModel(), make_policy("orbital_edge", oe_params=BASE), seed=1,
              horizon_ms=5_000)
    a1 = run(events, windows, [], LinkModel(), HandoffModel(), make_policy("oe_v02_a1_b0_c0", oe_params=BASE),
             seed=1, horizon_ms=5_000)
    order = lambda res: [eid for _, eid in res.decisions]  # noqa: E731
    assert order(v01) == ["a", "b", "a"] and order(a1) == ["a", "a", "b"]


# ---------------------------------------------------------------- sweep support (Phase 7 configs)


def test_sweep_exclude_cells_and_extra_metric_directions():
    import json

    from orbital_edge.experiments import sweep
    cfg = json.loads((POC_ROOT / "sweeps" / "phase7_scheduler_v02_stage1.json").read_text(encoding="utf-8"))
    ids = [c["cell_id"] for c in sweep.expand_cells(cfg)]
    assert not set(cfg["exclude_cells"]) & set(ids) and "I13_overload_x_restart" in ids
    assert sweep.direction("sla_feasible_only_L2") is True and sweep.direction("lowest_wait_max_censored_lb_s") is False


def test_sweep_aggregate_supports_multiple_comparison_groups():
    from orbital_edge.experiments import sweep
    rows = [{"cell_id": "c", "policy": pol, "seed": s, "sla_L2": v, "offered_load": 1.0,
             **{k: 0 for k in sweep.HIGHER_IS_BETTER if k != "sla_L2"}, "crit_wait_p95_s": 0, "workflow_p95_s": 0}
            for s in (1, 2) for pol, v in (("a", 0.9), ("b", 0.5), ("ref", 0.5))]
    cfg = {"comparisons": [{"subject": "a", "comparators": ["ref"]}, {"subject": "b", "comparators": ["ref"]}],
           "comparison_metrics": ["sla_L2"]}
    _, comps = sweep.aggregate(rows, cfg)
    assert [(c["subject"], c["label"]) for c in comps] == [("a", "better"), ("b", "tie")]


# ---------------------------------------------------------------- Phase 5 regression checker (tools/phase7_select.py)


def _regression_check():
    import sys
    sys.path.insert(0, str(POC_ROOT / "tools"))
    from phase7_select import regression_check
    return regression_check


def test_regression_check_requires_every_expected_row():
    check = _regression_check()
    ref = [{"cell_id": c, "policy": p, "seed": s, "records_sha256": f"{c}{p}{s}"}
           for c in ("c1", "c2") for p in ("fifo", "orbital_edge", "oe_no_aging") for s in (1, 2)]
    manifest = {"cells": [{"cell_id": "c1"}, {"cell_id": "c2"}], "policies": ["fifo", "orbital_edge", "oe_v02_x"],
                "seeds": [1, 2]}
    new = [r for r in ref if r["policy"] != "oe_no_aging"]       # stage does not run oe_no_aging: not expected
    ok = check(ref, new, manifest)
    assert ok["ok"] and ok["expected"] == 8 and ok["compared"] == 8
    missing = check(ref, new[1:], manifest)                      # one expected row removed
    assert not missing["ok"] and missing["missing"] == [("c1", "fifo", 1)]
    changed = check(ref, [dict(new[0], records_sha256="x")] + new[1:], manifest)
    assert not changed["ok"] and changed["mismatched"] == [("c1", "fifo", 1)]
    assert not check(ref, new, {**manifest, "seeds": [99]})["ok"]  # nothing expected -> not a pass


def test_committed_phase7_stage2_reproduces_all_phase5_rows_and_fails_if_one_is_dropped():
    import json
    check = _regression_check()
    from phase7_select import REPORTS, load_rows
    d = REPORTS / "phase7" / "stage2"
    manifest = json.loads((d / "sweep_manifest.json").read_text(encoding="utf-8"))
    ref, new = load_rows(REPORTS / "phase5"), load_rows(d)
    r = check(ref, new, manifest)
    assert r["ok"] and r["expected"] == r["compared"] == 1060
    drop = next(x for x in new if (x["cell_id"], x["policy"]) == ("C00_center", "orbital_edge"))
    r2 = check(ref, [x for x in new if x is not drop], manifest)
    assert not r2["ok"] and len(r2["missing"]) == 1
