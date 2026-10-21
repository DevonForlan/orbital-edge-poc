"""Phase 7 / Issue #1: guardrail evaluation and stage-1 selection (design/10 §6–§7).

Usage:
  python tools/phase7_select.py stage1            # evaluate stage 1, write selection + stage-2 config
  python tools/phase7_select.py stage3            # seed-extension config for mixed guardrail cells
  python tools/phase7_select.py regression DIR    # compare baseline / v0.1 rows of DIR with reports/phase5

The decision rule is the one fixed in design/10 §7.1 before the runs; this tool only applies
it. Paired classification reuses the sweep's tolerances and 80 %-of-seeds rule.
"""

from __future__ import annotations

import json
import statistics
import sys
from pathlib import Path

POC = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(POC / "src"))

from orbital_edge.experiments.sweep import classify  # noqa: E402

REPORTS = POC.parent / "reports"
LEVELS = ("sla_L1", "sla_L2", "sla_L3", "sla_L4")
V01, PRIO = "orbital_edge", "priority_only"
HOLDOUT = tuple(json.loads((POC / "sweeps" / "phase7_scheduler_v02_stage1.json").read_text(encoding="utf-8"))
                ["holdout_cells"])  # single source of truth: the stage-1 config (decision D6)
FAMILIES = {  # option -> policy name in stage 1 (option "0" = v0.1 behaviour)
    "A": {"a0": V01, "a1": "oe_v02_a1_b0_c0", "a2": "oe_v02_a2_b0_c0"},
    "B": {"b0": V01, "b25": "oe_v02_a0_b25_c0", "b50": "oe_v02_a0_b50_c0"},
    "C": {"c0": V01, "c1": "oe_v02_a0_b0_c1", "c2": "oe_v02_a0_b0_c2"},
}


_STR_COLS = {"cell_id", "cell_kind", "policy", "policy_version", "policy_params", "priority_policy", "records_sha256",
             "input_fingerprint", "scenario_sha256", "lowest_level"}


def _cell(k: str, v: str):
    if k in _STR_COLS or k.startswith("factor_"):
        return v
    if v == "":
        return None
    if v in ("True", "False"):
        return v == "True"
    try:
        return int(v)
    except ValueError:
        try:
            return float(v)
        except ValueError:
            return v


def load_rows(d: Path) -> list[dict]:
    """results_long.json if present, else results_long.csv (Phase 7 commits only the CSV form)."""
    if (d / "results_long.json").exists():
        return json.loads((d / "results_long.json").read_text(encoding="utf-8"))["rows"]
    import csv
    with (d / "results_long.csv").open(encoding="utf-8", newline="") as fh:
        return [{k: _cell(k, v) for k, v in r.items()} for r in csv.DictReader(fh)]


class Paired:
    def __init__(self, rows: list[dict]) -> None:
        self.idx: dict[tuple, dict] = {(r["cell_id"], r["policy"], r["seed"]): r for r in rows}
        self.cells = sorted({r["cell_id"] for r in rows})
        self.seeds: dict[str, list] = {}
        for r in rows:
            self.seeds.setdefault(r["cell_id"], set()).add(r["seed"])

    def cmp(self, cell: str, subj: str, comp: str, metric: str) -> dict:
        d = []
        for s in sorted(self.seeds[cell]):
            a, b = self.idx.get((cell, subj, s)), self.idx.get((cell, comp, s))
            if a and b and a[metric] is not None and b[metric] is not None:
                d.append((a[metric], b[metric]))
        return classify(d, metric)

    def label(self, cell, subj, comp, metric) -> str:
        return self.cmp(cell, subj, comp, metric)["label"]


def guardrails(p: Paired, subj: str, cells: list[str]) -> dict:
    """design/10 §7.1 rules 1–5 on `cells`. Returns violations, inconclusive (mixed) items and counts."""
    viol, mixed = [], []

    def check(rule, cell, comp, metric):
        if subj == comp:
            return
        lab = p.label(cell, subj, comp, metric)
        if lab == "worse":
            viol.append({"rule": rule, "cell": cell, "vs": comp, "metric": metric})
        elif lab == "mixed":
            mixed.append({"rule": rule, "cell": cell, "vs": comp, "metric": metric})

    starv = []
    for c in cells:
        for comp in (V01, PRIO):
            for m in ("sla_L1", "crit_wait_p95_censored_lb_s"):
                check("R1_L1", c, comp, m)
        check("R2_L2_vs_priority_only", c, PRIO, "sla_L2")
        for m in LEVELS:
            check("R3_level_vs_v01", c, V01, m)
        if subj != V01 and p.label(c, subj, V01, "lowest_never_transmitted") == "worse":
            starv.append(c)
        if c == "O_sla_tight":
            for m in ("sla_overall", "sla_L3"):
                check("R5_tight_sla", c, PRIO, m)
    if len(starv) > 2:
        viol.append({"rule": "R4_starvation", "cell": ",".join(starv), "vs": V01,
                     "metric": "lowest_never_transmitted"})
    level_worse_cells = sorted({v["cell"] for v in viol if v["rule"] == "R3_level_vs_v01"})
    macro = [p.cmp(c, subj, V01, "sla_macro_by_level")["median_delta"] for c in cells] if subj != V01 else [0.0]
    macro = [x for x in macro if x is not None]
    return {"policy": subj, "violations": viol, "n_violations": len(viol), "mixed": mixed,
            "starvation_worse_cells": starv, "level_worse_vs_v01_cells": level_worse_cells,
            "median_macro_delta_vs_v01": statistics.median(macro) if macro else 0.0}


def stage1() -> None:
    d = REPORTS / "phase7" / "stage1"
    p = Paired(load_rows(d))
    cells = [c for c in p.cells if c not in HOLDOUT]
    evals = {pol: guardrails(p, pol, cells) for fam in FAMILIES.values() for pol in set(fam.values())}
    evals[PRIO] = guardrails(p, PRIO, cells)
    choice = {}
    for fam, opts in FAMILIES.items():
        def score(opt):
            e = evals[opts[opt]]
            return (e["n_violations"], len(e["level_worse_vs_v01_cells"]), -e["median_macro_delta_vs_v01"], opt)
        ranked = sorted(opts, key=score)
        choice[fam] = {"selected": ranked[0], "ranking": [[o, list(score(o)[:3])] for o in ranked]}
    sel = {"rule": "per family: min (guardrail violations, #cells with a level worse than v0.1, "
                   "-median macro-SLA delta vs v0.1); ties -> option name (v0.1 option first)",
           "cells": cells, "holdout": list(HOLDOUT), "choice": choice, "evaluations": evals}
    out = REPORTS / "phase7" / "stage1_selection.json"
    out.write_text(json.dumps(sel, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    combined = "oe_v02_{}_{}_{}".format(*(choice[f]["selected"] for f in "ABC"))
    write_stage2(combined, choice)
    for pol, e in sorted(evals.items()):
        print(f"{pol:22s} viol={e['n_violations']:3d} level_worse_cells={len(e['level_worse_vs_v01_cells']):2d} "
              f"mixed={len(e['mixed']):3d} macro_med={e['median_macro_delta_vs_v01']:+.4f} "
              f"starv={len(e['starvation_worse_cells'])}")
    print("selection:", {f: c["selected"] for f, c in choice.items()}, "->", combined)


def write_stage2(combined: str, choice: dict) -> None:
    cfg = json.loads((POC / "sweeps" / "phase7_scheduler_v02_stage1.json").read_text(encoding="utf-8"))
    a, b, c = (choice[f]["selected"] for f in "ABC")
    ablations = [f"oe_v02_a0_{b}_{c}", f"oe_v02_{a}_b0_{c}", f"oe_v02_{a}_{b}_c0"]
    singles = [p for p in cfg["policies"] if p.startswith("oe_v02_")]
    base = ["fifo", "priority_only", "edf", "priority_edf", "orbital_edge"]
    cands = [combined] + [x for x in ablations if x != combined and x != "oe_v02_a0_b0_c0"]
    # Exploratory combinations (NOT selected by the rule; reported separately so that a
    # rule-tied mechanism such as A1 and the full A+B+C combination are still measured).
    exploratory = [x for x in ("oe_v02_a1_b25_c0", "oe_v02_a0_b25_c1", "oe_v02_a1_b25_c1") if x not in cands]
    pols = base + list(dict.fromkeys(cands + singles + exploratory))
    cfg["sweep_id"] = "phase7_scheduler_v02_stage2"
    cfg["description"] = (f"Phase 7 / Issue #1 stage 2: combined candidate {combined} (selected by tools/phase7_select.py "
                          "from stage 1 with the pre-declared rule), its ablations, the single-mechanism candidates "
                          "and baselines on ALL cells including the hold-out cells. ALL values are CONTROLLED_ASSUMPTIONs.")
    cfg["policies"] = pols
    cfg.pop("exclude_cells", None)
    cfg["holdout_cells"] = list(HOLDOUT)
    cfg["comparisons"] = [{"subject": s, "comparators": ["orbital_edge", "priority_only", "fifo", "edf", "priority_edf"]}
                          for s in pols if s.startswith("oe_v02_")] + \
                         [{"subject": "orbital_edge", "comparators": ["priority_only", "fifo", "edf", "priority_edf"]}]
    cfg["stage2_selection"] = {"combined": combined, "ablations": [x for x in cands if x != combined],
                               "families": {f: choice[f]["selected"] for f in "ABC"},
                               "exploratory_not_selected": exploratory}
    (POC / "sweeps" / "phase7_scheduler_v02_stage2.json").write_text(json.dumps(cfg, indent=2) + "\n",
                                                                      encoding="utf-8")


def stage3() -> None:
    """design/10 §6.2: cells whose guardrail label is *mixed* for the selected candidate are re-run
    with seeds 1011–1030 (selected candidate, v0.1 and Priority-only only)."""
    g = json.loads((REPORTS / "phase7" / "phase7_guardrails.json").read_text(encoding="utf-8"))
    sub = g["stage2_selection"]["combined"]
    e = g["guardrails"][sub]
    mixed = sorted({m["cell"] for m in e["main"]["mixed"] + e["holdout"]["mixed"]})
    cfg = json.loads((POC / "sweeps" / "phase7_scheduler_v02_stage2.json").read_text(encoding="utf-8"))
    from orbital_edge.experiments.sweep import expand_cells
    all_cells = [c["cell_id"] for c in expand_cells({**cfg, "exclude_cells": []})]
    anchors = [a["cell_id"] for a in cfg.get("anchors", [])]
    cfg["sweep_id"] = "phase7_scheduler_v02_stage3"
    cfg["description"] = (f"Phase 7 / Issue #1 stage 3 (pre-declared seed extension, design/10 §6.2): cells with a mixed "
                          f"guardrail label for {sub} re-run with seeds 1011-1030. ALL values are CONTROLLED_ASSUMPTIONs.")
    cfg["seeds"] = list(range(1011, 1031))
    cfg["policies"] = ["priority_only", "orbital_edge", sub]
    cfg["exclude_cells"] = [c for c in all_cells + anchors if c not in mixed]
    cfg["comparisons"] = [{"subject": sub, "comparators": ["orbital_edge", "priority_only"]}]
    cfg.pop("stage2_selection", None)
    cfg["stage3_cells"] = mixed
    (POC / "sweeps" / "phase7_scheduler_v02_stage3.json").write_text(json.dumps(cfg, indent=2) + "\n", encoding="utf-8")
    print("stage3 cells:", mixed)


def regression_check(ref_rows: list[dict], new_rows: list[dict], manifest: dict) -> dict:
    """Every Phase 5 reference row that the stage is expected to reproduce must be present and identical.

    Expected keys = Phase 5 rows whose cell, policy and seed are all part of the stage (from its manifest;
    anchor rows without a seed included). Missing expected rows, mismatching records_sha256 and an empty
    expected set are all failures — comparing only the intersection would let a missing row pass."""
    cells = {c["cell_id"] for c in manifest["cells"]}
    policies, seeds = set(manifest["policies"]), set(manifest["seeds"])
    ref = {(r["cell_id"], r["policy"], r["seed"]): r["records_sha256"] for r in ref_rows}
    new = {(r["cell_id"], r["policy"], r["seed"]): r["records_sha256"] for r in new_rows}
    expected = sorted((k for k in ref if k[0] in cells and k[1] in policies and (k[2] in seeds or k[2] is None)),
                      key=str)
    missing = [k for k in expected if k not in new]
    mismatched = [k for k in expected if k in new and new[k] != ref[k]]
    return {"expected": len(expected), "compared": len(expected) - len(missing), "missing": missing,
            "mismatched": mismatched, "ok": bool(expected) and not missing and not mismatched}


def regression(d: Path) -> int:
    """Baseline and v0.1 rows of Phase 5 cells must reproduce reports/phase5 records_sha256 — all of them."""
    manifest = json.loads((d / "sweep_manifest.json").read_text(encoding="utf-8"))
    r = regression_check(load_rows(REPORTS / "phase5"), load_rows(d), manifest)
    print(f"phase5 reference rows expected: {r['expected']}; present and compared: {r['compared']}; "
          f"missing: {len(r['missing'])}; mismatches: {len(r['mismatched'])}; ok: {r['ok']}")
    for k in r["missing"][:20]:
        print("  MISSING", k)
    for k in r["mismatched"][:20]:
        print("  MISMATCH", k)
    return 0 if r["ok"] else 1

if __name__ == "__main__":
    if sys.argv[1] == "stage1":
        stage1()
    elif sys.argv[1] == "stage3":
        stage3()
    elif sys.argv[1] == "regression":
        sys.exit(regression(Path(sys.argv[2])))
