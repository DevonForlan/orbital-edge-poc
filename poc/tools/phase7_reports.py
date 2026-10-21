"""Phase 7 / Issue #1 report generator: reports/PHASE7_SCHEDULER_V02.md + CSV/JSON.

Reads reports/phase7/stage1_selection.json, reports/phase7/stage2/ and (if present)
reports/phase7/stage3/. Applies the decision rule of design/10 §7.1 (via phase7_select.guardrails)
and writes every number from the sweep outputs — nothing is typed in by hand.
"""

from __future__ import annotations

import csv
import io
import json
import math
import statistics
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from phase7_select import (HOLDOUT, LEVELS, PRIO, REPORTS, V01, Paired, guardrails, load_rows,  # noqa: E402
                            regression_check)

P7 = REPORTS / "phase7"
BASE = ["fifo", "priority_only", "edf", "priority_edf"]
METRICS = ["sla_overall", "sla_macro_by_level", "sla_L1", "sla_L2", "sla_L3", "sla_L4",
           "crit_wait_p95_censored_lb_s", "lowest_never_transmitted", "lowest_wait_max_censored_lb_s",
           "wasted_bytes", "misses_undelivered"]
DISCLAIMER = ("All results are **MEASURED_SIMULATION_RESULT under CONTROLLED_ASSUMPTION** — synthetic workloads, "
              "they do not describe any real mission, are not TAS-validated and must not be compared with real "
              "satellite system performance. AI-assisted; requires human review.")


def med(vals):
    vals = sorted(v for v in vals if v is not None)
    return vals[max(1, math.ceil(0.5 * len(vals))) - 1] if vals else None


def f(v, nd=3):
    if v is None:
        return "n/a"
    if isinstance(v, int):
        return f"{v:,}"
    return f"{v:,.0f}" if abs(v) >= 1000 else f"{v:.{nd}f}"


def jain(xs):
    xs = [x for x in xs if x is not None]
    if not xs or sum(x * x for x in xs) == 0:
        return None
    return sum(xs) ** 2 / (len(xs) * sum(x * x for x in xs))


def outcome(g: dict, hold: dict) -> str:
    rules = {v["rule"] for v in g["violations"]} | {v["rule"] for v in hold["violations"]}
    if rules - {"R3_level_vs_v01"}:
        return "not eligible"
    if rules:
        return "eligible only with documented trade-offs (owner decision)"
    guard_mixed = g["mixed"] + hold["mixed"]
    return "inconclusive (mixed guardrail labels)" if guard_mixed else "eligible"


def table(header, rows):
    out = ["| " + " | ".join(header) + " |", "|" + "---|" * len(header)]
    out += ["| " + " | ".join(str(c) for c in r) + " |" for r in rows]
    return out


def to_csv(rows):
    if not rows:
        return ""
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=list(rows[0]), lineterminator="\n")
    w.writeheader()
    w.writerows(rows)
    return buf.getvalue()


def main() -> None:
    s2 = P7 / "stage2"
    rows = load_rows(s2)
    man = json.loads((s2 / "sweep_manifest.json").read_text(encoding="utf-8"))
    cfg_sel = json.loads((P7 / "stage1_selection.json").read_text(encoding="utf-8"))
    man1 = json.loads((P7 / "stage1" / "sweep_manifest.json").read_text(encoding="utf-8"))
    p = Paired(rows)
    pols = list(man["policies"])
    cands = [x for x in pols if x.startswith("oe_v02_")]
    sel = json.loads((Path(__file__).resolve().parents[1] / "sweeps" / "phase7_scheduler_v02_stage2.json")
                     .read_text(encoding="utf-8"))["stage2_selection"]
    main_cells = [c for c in p.cells if c not in HOLDOUT]
    hold_cells = [c for c in p.cells if c in HOLDOUT]

    # ---------------------------------------------------------- guardrails
    guard, guard_rows = {}, []
    for pol in [V01, PRIO] + cands:
        g, h = guardrails(p, pol, main_cells), guardrails(p, pol, hold_cells)
        guard[pol] = {"main": g, "holdout": h, "outcome": outcome(g, h) if pol != PRIO else "reference"}
        for scope, e in (("main", g), ("holdout", h)):
            for v in e["violations"]:
                guard_rows.append({"policy": pol, "scope": scope, "kind": "violation", **v})
            for v in e["mixed"]:
                guard_rows.append({"policy": pol, "scope": scope, "kind": "mixed", **v})

    # ---------------------------------------------------------- label counts vs comparators
    counts = []
    for subj in cands + [V01]:
        for comp in [V01] + BASE:
            if comp == subj:
                continue
            for m in METRICS:
                labs = [p.label(c, subj, comp, m) for c in main_cells]
                counts.append({"subject": subj, "comparator": comp, "metric": m,
                               **{k: labs.count(k) for k in ("better", "worse", "tie", "mixed")}})

    # ---------------------------------------------------------- fairness (Jain over per-level SLA)
    fair = []
    for c in p.cells:
        for pol in pols:
            js = [jain([p.idx[(c, pol, s)][lv] for lv in LEVELS]) for s in sorted(p.seeds[c]) if (c, pol, s) in p.idx]
            fair.append({"cell_id": c, "policy": pol, "jain_sla_levels_median": med(js)})

    # ---------------------------------------------------------- stage 3 (seed extension), optional
    s3 = None
    if (P7 / "stage3" / "sweep_manifest.json").exists():
        p3 = Paired(load_rows(P7 / "stage3"))
        sub = sel["combined"]
        s3 = {"cells": p3.cells, "seeds": sorted({s for c in p3.cells for s in p3.seeds[c]}), "labels": []}
        for c in p3.cells:
            for comp in (V01, PRIO):
                for m in ("sla_L1", "sla_L2", "sla_L3", "sla_L4", "crit_wait_p95_censored_lb_s",
                          "lowest_never_transmitted", "sla_overall"):
                    r = p3.cmp(c, sub, comp, m)
                    s3["labels"].append({"cell_id": c, "subject": sub, "comparator": comp, "metric": m,
                                         "label": r["label"], "better": r["better"], "worse": r["worse"],
                                         "tie": r["tie"], "median_delta": r["median_delta"]})

    out = {"schema_version": "phase7-scheduler-v02/1.0", "stage2_manifest": {k: man[k] for k in
           ("sweep_id", "config_sha256", "code_sha256", "counts", "credibility", "seeds")},
           "selection": cfg_sel["choice"], "stage2_selection": sel, "guardrails": guard, "stage3": s3}
    (P7 / "phase7_guardrails.json").write_text(json.dumps(out, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    (P7 / "phase7_guardrails.csv").write_text(to_csv(guard_rows), encoding="utf-8")
    (P7 / "phase7_label_counts.csv").write_text(to_csv(counts), encoding="utf-8")
    (P7 / "phase7_fairness.csv").write_text(to_csv(fair), encoding="utf-8")

    # ---------------------------------------------------------- markdown
    L = ["# Phase 7 — Scheduler v0.2 Evaluation (Issue #1)", "",
         f"> Generated by `poc/tools/phase7_reports.py` from `reports/phase7/` (stage-2 config "
         f"`{man['config_sha256'][:12]}`, code `{man['code_sha256'][:12]}`). {DISCLAIMER}", "",
         "Design and decision rule: `design/10_SCHEDULER_V0.2_PROPOSAL.md` (§6 experiment matrix, §7.1 guardrails, "
         "pre-declared). Labels: *better / worse / tie / mixed* = paired per-seed classification with the "
         "Phase 5 tolerances (0.02 for SLA rates, max(60 s, 5 %) for waits) and the 80 %-of-seeds rule. "
         "Only *worse* counts as a guardrail violation; *mixed* is reported as inconclusive.", ""]

    L += ["## 1. Setup and credibility", ""]
    L += table(["Stage", "Cells", "Policies", "Policy runs", "Invariants", "Units", "Replay checks"], [
        ["1 (single mechanisms, hold-outs excluded)", man1["counts"]["cells"], len(man1["policies"]),
         f(man1["counts"]["policy_runs"]), man1["credibility"]["invariants_all_ok"],
         man1["credibility"]["units_all_ok"], f"{man1['credibility']['replay_checks']} ok="
                                              f"{man1['credibility']['replay_all_ok']}"],
        ["2 (selected + singles + exploratory, all cells)", man["counts"]["cells"], len(pols),
         f(man["counts"]["policy_runs"]), man["credibility"]["invariants_all_ok"],
         man["credibility"]["units_all_ok"], f"{man['credibility']['replay_checks']} ok="
                                             f"{man['credibility']['replay_all_ok']}"]])
    L += ["", f"Seeds: {man['seeds'][0]}–{man['seeds'][-1]} ({len(man['seeds'])}). Workloads are identical across "
              "policies for each (cell, seed) (same `scenario_id` and seeds as Phase 5). "
              "Regression check (`tools/phase7_select.py regression`): baseline and v0.1 rows of every Phase 5 cell "
              "must reproduce the committed `reports/phase5` `records_sha256` — see §8.", ""]

    L += ["## 2. Stage 1 — selection per mechanism family", "",
          "Rule: per family pick the option with the lowest (number of guardrail violations, number of cells with a "
          "level *worse* than v0.1, −median macro-SLA delta vs v0.1); ties resolve to the v0.1 option "
          "(`a0`/`b0`/`c0`, i.e. no new mechanism).", "",
          "Provenance of the stage-1 selection: the guardrails R1–R6, hold-out cells and seed-extension rule are pre-declared in design/10 §6–§7 (reviewed in PR #9); the primary ranking (fewest guardrail violations, then fewest cells with a level worse than v0.1, then median macro-SLA delta) was fixed in `tools/phase7_select.py` before any stage-1 result was inspected and follows §7.1 / D2, but its exact formula is not written in the proposal; the tie-break (v0.1 option on a tie) is a **post-proposal conservative rule** added in the implementation — it decided family A, where A1/A2 tie with v0.1 on every ranking criterion.", ""]
    rows_sel = []
    for fam, ch in cfg_sel["choice"].items():
        for opt, sc in ch["ranking"]:
            rows_sel.append([fam, opt, sc[0], sc[1], f(-sc[2], 4), "**selected**" if opt == ch["selected"] else ""])
    L += table(["Family", "Option", "Violations", "Cells with a level worse than v0.1", "Median macro Δ vs v0.1",
                ""], rows_sel)
    L += ["", f"Selected combination: **`{sel['combined']}`**. Exploratory combinations measured in stage 2 but "
              f"**not selected by the rule**: {', '.join(f'`{x}`' for x in sel['exploratory_not_selected'])}.", ""]

    L += ["## 3. Stage 2 — decision rule (design/10 §7.1)", "",
          f"Non-hold-out cells: {len(main_cells)}; hold-out cells: {', '.join(hold_cells)}.", ""]
    rr = []
    for pol, gd in guard.items():
        g, h = gd["main"], gd["holdout"]
        by = {}
        for v in g["violations"]:
            by[v["rule"]] = by.get(v["rule"], 0) + 1
        rr.append([f"`{pol}`", by.get("R1_L1", 0), by.get("R2_L2_vs_priority_only", 0),
                   len(g["level_worse_vs_v01_cells"]), len(g["starvation_worse_cells"]),
                   by.get("R5_tight_sla", 0), len(h["violations"]), len(g["mixed"]) + len(h["mixed"]), gd["outcome"]])
    L += table(["Policy", "R1 L1 (worse items)", "R2 L2 vs Priority-only (cells)", "R3 cells with a level worse "
                "than v0.1", "R4 starvation-worse cells", "R5 tight-SLA items", "R6 hold-out violations",
                "Mixed guardrail items", "Outcome"], rr)
    L += ["", "R4 counts as a violation only when more than 2 cells are worse. v0.1 and Priority-only are evaluated "
              "with the same rules for reference (v0.1 cannot be worse than itself; Priority-only is not a candidate).",
          ""]

    L += ["## 4. Effects vs v0.1 and baselines (non-hold-out cells, number of cells per label)", ""]
    for subj in [sel["combined"]] + [x for x in cands if x != sel["combined"]]:
        L += [f"### `{subj}`", ""]
        rws = []
        for m in METRICS:
            cells_ = []
            for comp in [V01] + BASE:
                r = next(x for x in counts if x["subject"] == subj and x["comparator"] == comp and x["metric"] == m)
                cells_.append(f"{r['better']}/{r['worse']}/{r['tie']}/{r['mixed']}")
            rws.append([m] + cells_)
        L += table(["Metric (better/worse/tie/mixed)", "vs v0.1", "vs FIFO", "vs Priority-only", "vs EDF",
                    "vs Priority+EDF"], rws) + [""]
    L += ["### `orbital_edge` (v0.1) for reference", ""]
    rws = []
    for m in METRICS:
        rws.append([m] + [next(f"{x['better']}/{x['worse']}/{x['tie']}/{x['mixed']}" for x in counts
                               if x["subject"] == V01 and x["comparator"] == comp and x["metric"] == m)
                          for comp in BASE])
    L += table(["Metric", "vs FIFO", "vs Priority-only", "vs EDF", "vs Priority+EDF"], rws) + [""]

    L += ["## 5. Per-cell detail: selected candidate vs v0.1 vs Priority-only (median over seeds)", ""]
    sub = sel["combined"]

    def mval(c, pol, m):
        return med([p.idx[(c, pol, s)][m] for s in sorted(p.seeds[c]) if (c, pol, s) in p.idx])
    rws = []
    for c in p.cells:
        row = [c + (" (hold-out)" if c in HOLDOUT else "")]
        for m in ("sla_L1", "sla_L2", "sla_L3", "sla_L4"):
            row.append(" / ".join(f(mval(c, pol, m)) for pol in (sub, V01, PRIO)))
        row.append(" / ".join(f(mval(c, pol, "lowest_wait_max_censored_lb_s"), 0) for pol in (sub, V01, PRIO)))
        rws.append(row)
    L += table(["Cell", "L1 SLA", "L2 SLA", "L3 SLA", "L4 SLA", "Lowest-level max wait (s, censored LB)"], rws)
    L += ["", f"Each entry: `{sub}` / v0.1 / Priority-only.", ""]

    L += ["## 6. Priority-level fairness (Jain index over the four per-level SLA rates)", "",
          "J = (Σx)² / (n·Σx²), x = SLA rate of L1..L4; 1 = equal across levels. Equal SLA across levels is **not** "
          "the design goal of a priority scheduler — the index is reported only to show how unevenly each policy "
          "distributes misses. Median over seeds, then median / min over cells.", ""]
    rws = []
    for pol in pols:
        vals = [x["jain_sla_levels_median"] for x in fair if x["policy"] == pol and x["cell_id"] in main_cells]
        vals = [v for v in vals if v is not None]
        rws.append([f"`{pol}`", f(med(vals)), f(min(vals)) if vals else "n/a"])
    L += table(["Policy", "Median J", "Min J"], rws) + [""]

    if s3:
        L += ["## 7. Stage 3 — seed extension for mixed cells", "",
              f"Cells re-run with seeds {s3['seeds'][0]}–{s3['seeds'][-1]} (pre-declared rule, design/10 §6.2): "
              f"{', '.join(s3['cells'])}. Labels for `{sel['combined']}` with 20 seeds:", ""]
        L += table(["Cell", "vs", "Metric", "Label", "better/worse/tie", "Median Δ"],
                   [[x["cell_id"], x["comparator"], x["metric"], x["label"], f"{x['better']}/{x['worse']}/{x['tie']}",
                     f(x["median_delta"], 4)] for x in s3["labels"] if x["label"] != "tie"])
        L += ["", "Rows labelled *tie* omitted.", ""]

    ref_rows = load_rows(REPORTS / "phase5")
    reg = []
    for st in ("stage1", "stage2"):
        mf = json.loads((P7 / st / "sweep_manifest.json").read_text(encoding="utf-8"))
        r = regression_check(ref_rows, load_rows(P7 / st), mf)
        reg.append(f"{st}: {r['expected']:,} expected reference rows, {r['compared']:,} present and compared, "
                   f"{len(r['missing'])} missing, {len(r['mismatched'])} mismatches")
    L += ["## 8. Regression and reproducibility", "",
          "* Baseline and v0.1 rows of every Phase 5 cell vs `reports/phase5/results_long.json` (`records_sha256`, "
          "`tools/phase7_select.py regression`): " + "; ".join(reg) + ".",
          "* `oe_v02_a0_b0_c0` (all mechanisms off) reproduces v0.1 records exactly (unit test).",
          "* Golden snapshots and all Phase 5 tests unchanged.", ""]
    (REPORTS / "PHASE7_SCHEDULER_V02.md").write_text("\n".join(L) + "\n", encoding="utf-8")
    print("wrote reports/PHASE7_SCHEDULER_V02.md; outcomes:", {k: v["outcome"] for k, v in guard.items()})


if __name__ == "__main__":
    main()
