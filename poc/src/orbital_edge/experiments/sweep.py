"""Phase 5 parameter-sensitivity sweep (reports/PHASE5_*.md).

Design (spec/02 §Phase 5): a center point, one-factor-at-a-time (OFAT) variations of
five factors, and a small set of representative interaction cells. Every cell is run
with the same list of workload seeds; inside one (cell, seed) the workload, contact
plan, payload sizes, failures and seed are shared by every policy (paired comparison).

All factor values are CONTROLLED_ASSUMPTIONs. Nothing here describes a real mission.
Outputs are machine-readable (CSV + JSON) for later dashboards and are regenerated
deterministically: same config + same code -> byte-identical files.
"""

from __future__ import annotations

import copy
import csv
import io
import json
import os
from concurrent.futures import ProcessPoolExecutor
from dataclasses import asdict
from pathlib import Path
from typing import Any

from orbital_edge.events.canonical import canonical_json, sha256_hex
from orbital_edge.experiments import runner
from orbital_edge.experiments.scenario import Scenario, load_scenario
from orbital_edge.policies.scheduling import ABLATIONS, V02_VARIANTS, make_policy
from orbital_edge.simulator import engine

SCHEMA_VERSION = "phase5-results/1.0"

# Unit conventions of every exported column (checked by unit_checks()).
UNITS = {
    "time": "seconds (float) unless the column name ends in _ms",
    "rate": "fraction in [0,1]",
    "size": "bytes",
    "link_rate": "bits per second",
    "offered_load": "dimensionless: sum(size+overhead) of events arriving in the arrival window / "
                    "link capacity offered in the same window",
}


# --------------------------------------------------------------------- config


def _set_path(d: dict, dotted: str, value: Any) -> None:
    keys = dotted.split(".")
    for k in keys[:-1]:
        d = d[k]
    d[keys[-1]] = value


def window_capacity_bytes(windows, t0_ms: int, t1_ms: int) -> int:
    total = 0
    for w in windows:
        a, b = max(w.start_ms, t0_ms), min(w.end_ms, t1_ms)
        if b > a:
            total += (b - a) * w.rate_bps // 8000
    return total


def build_cell_scenario(cfg: dict, base: dict, cell: dict, seed: int, ref_capacity_bytes: int) -> Scenario:
    """Materialize one (cell, seed) as a complete, validated Scenario."""
    data = copy.deepcopy(base)
    levels = cfg["levels"]
    for factor, level in sorted(cell["factors"].items()):
        spec = levels[factor][level]
        for path, value in sorted(spec.get("patch", {}).items()):
            _set_path(data, path, copy.deepcopy(value))
        if factor == "load":
            data["workload"]["count"] = max(1, round(spec["target_load"] * ref_capacity_bytes
                                                     / cfg["nominal_event_bytes"]))
    data["scenario_id"] = cfg["scenario_id"]
    data["title"] = f"{cfg['sweep_id']} {cell['cell_id']}"
    data["seed"] = seed
    data["policies"] = cfg["policies"]
    data["repeat_runs"] = 1
    return Scenario.model_validate(data)


def reference_capacity(cfg: dict, base: dict) -> int:
    s = Scenario.model_validate({**base, "policies": cfg["policies"]})
    t0, t1 = cfg["arrival_window_s"]
    eff = engine.effective_windows(runner._windows(s), [], s.horizon_s * 1000)
    return window_capacity_bytes(eff, t0 * 1000, t1 * 1000)


# ---------------------------------------------------------------- unit checks


def unit_checks(prepared: runner.PreparedInputs, s: Scenario) -> dict[str, bool]:
    """Cross-check unit conversions two independent ways (seconds/ms, bits/bytes)."""
    eff = engine.effective_windows(prepared.windows, prepared.outages, s.horizon_s * 1000)
    cap_bytes = sum((w.end_ms - w.start_ms) * w.rate_bps // 8000 for w in eff)
    cap_bits_from_seconds = sum(((w.end_ms - w.start_ms) / 1000.0) * w.rate_bps for w in eff)
    checks = {
        "capacity_bytes_vs_bits": abs(cap_bytes * 8 - cap_bits_from_seconds) <= 8 * len(eff),
        "deadline_equals_availability_plus_target": True,
        "sizes_positive": all(e.size_bytes > 0 for e in prepared.sim_events),
    }
    targets = {lv.level: lv.sla_target_s * 1000 for lv in prepared.policy.levels}
    for e in prepared.sim_events:
        if e.deadline_ms - e.available_at_ms != targets[e.priority_level]:
            checks["deadline_equals_availability_plus_target"] = False
            break
    return checks


# ------------------------------------------------------------------ one task


def _flatten(cell: dict, seed: int | None, s: Scenario, prepared, name: str, result, m: dict,
             offered_load: float, replay_ok: bool | None, units_ok: bool) -> dict:
    by = m["by_level"]
    crit = m["critical"]
    lowest = str(m["starvation"]["lowest_level"]) if m["starvation"]["lowest_level"] is not None else None
    row = {
        "cell_id": cell["cell_id"],
        "cell_kind": cell.get("kind", "sweep"),
        **{f"factor_{k}": v for k, v in sorted(cell.get("factors", {}).items())},
        "seed": seed,
        "policy": name,
        "policy_version": result.policy.get("version"),
        "policy_params": json.dumps(result.policy.get("params", {}), sort_keys=True),
        "priority_policy": prepared.policy.ref,
        "events": m["events_total"],
        "offered_load": round(offered_load, 4),
        "offered_capacity_bytes": m["offered_capacity_bytes"],
        "delivered": m["delivered_events"],
        "undelivered_at_horizon": m["undelivered_at_horizon"],
        "sla_overall": m["overall"]["sla"]["rate"],
        "sla_macro_by_level": m["sla_macro_avg_by_level"],
        "sla_feasible_only": m["overall"]["sla_feasible_only"]["rate"],
        "sla_feasible_population": m["overall"]["sla_feasible_only"]["n"],
        "misses_late_delivered": m["overall"]["deadline_misses"]["late_delivered"],
        "misses_undelivered": m["overall"]["deadline_misses"]["undelivered"],
        "crit_n": crit["events"],
        "crit_wait_p50_s": crit["queue_wait_s"]["p50"],
        "crit_wait_p95_s": crit["queue_wait_s"]["p95"],
        "crit_wait_p95_censored_lb_s": crit["queue_wait_censored_lb_s"]["p95"],
        "crit_never_transmitted": crit["never_transmitted"],
        "crit_workflow_p95_s": crit["workflow_entry_latency_s"]["p95"],
        "max_backlog_events": m["max_backlog_events"],
        "lowest_level": lowest,
        "lowest_delivered": by[lowest]["delivered"] if lowest else None,
        "lowest_never_transmitted": by[lowest]["never_transmitted"] if lowest else None,
        "lowest_wait_max_censored_lb_s": by[lowest]["queue_wait_censored_lb_s"]["max"] if lowest else None,
        "wasted_bytes": m["wasted_bytes"],
        "link_utilization": m["link_utilization"],
        "workflow_p95_s": m["workflow_entry_latency_s"]["p95"],
        "invariants_ok": m["invariants"]["all_passed"],
        "units_ok": units_ok,
        "replay_ok": replay_ok,
        "records_sha256": sha256_hex(canonical_json([r.to_dict() for r in result.records])),
        "input_fingerprint": prepared.fingerprint,
        "scenario_sha256": sha256_hex(canonical_json(s.model_dump(mode="json"))),
    }
    for lv in ("1", "2", "3", "4"):
        b = by.get(lv)
        row[f"n_L{lv}"] = b["events"] if b else 0
        row[f"sla_L{lv}"] = b["sla"]["rate"] if b else None
        row[f"met_L{lv}"] = b["sla"]["met"] if b else 0
        row[f"never_tx_L{lv}"] = b["never_transmitted"] if b else 0
        row[f"feasible_n_L{lv}"] = b["sla_feasible_only"]["n"] if b else 0
        row[f"sla_feasible_only_L{lv}"] = b["sla_feasible_only"]["rate"] if b else None
    return row


def run_task(args: tuple) -> list[dict]:
    """Run all policies for one (cell, seed). Top-level so it can run in a worker process."""
    cell, seed, scenario_json, poc_root, replay_check = args
    s = Scenario.model_validate(scenario_json)
    prepared = runner.prepare(s, Path(poc_root))
    units = unit_checks(prepared, s)
    eff = engine.effective_windows(prepared.windows, prepared.outages, s.horizon_s * 1000)
    t0, t1 = cell.get("arrival_window_s", [0, s.horizon_s])
    cap = window_capacity_bytes(eff, t0 * 1000, t1 * 1000)
    offered = sum(e.size_bytes + prepared.link.per_message_overhead_bytes
                  for e in prepared.sim_events if t0 * 1000 <= e.available_at_ms <= t1 * 1000)
    rows = []
    for name in s.policies:
        result, m = runner.simulate(prepared, s, name)
        replay_ok = None
        if replay_check:
            again, _ = runner.simulate(prepared, s, name)
            replay_ok = [r.to_dict() for r in again.records] == [r.to_dict() for r in result.records]
        rows.append(_flatten(cell, seed, s, prepared, name, result, m, offered / cap if cap else float("inf"),
                             replay_ok, all(units.values())))
    return rows


# ------------------------------------------------------------------ the sweep


def expand_cells(cfg: dict) -> list[dict]:
    center = cfg["center"]
    cells = [{"cell_id": "C00_center", "kind": "center", "factors": dict(center)}]
    for factor in sorted(cfg["levels"]):
        for level in cfg["levels"][factor]:
            if level == center[factor]:
                continue
            cells.append({"cell_id": f"O_{factor}_{level}", "kind": "ofat", "varied": [factor],
                          "factors": {**center, factor: level}})
    for inter in cfg.get("interactions", []):
        f = {**center, **inter["factors"]}
        cells.append({"cell_id": inter["cell_id"], "kind": "interaction", "varied": sorted(inter["factors"]),
                      "factors": f})
    excluded = set(cfg.get("exclude_cells", []))
    cells = [c for c in cells if c["cell_id"] not in excluded]
    for c in cells:
        c["arrival_window_s"] = cfg["arrival_window_s"]
    return cells


def run_sweep(config_path: Path, out_dir: Path, *, poc_root: Path = runner.POC_ROOT, workers: int | None = None,
              seeds_override: list[int] | None = None, cells_filter: list[str] | None = None) -> dict:
    cfg = json.loads(config_path.read_text(encoding="utf-8"))
    if seeds_override is not None:
        cfg["seeds"] = seeds_override
    base = json.loads((poc_root / cfg["base_scenario"]).read_text(encoding="utf-8"))
    ref_cap = reference_capacity(cfg, base)
    cells = expand_cells(cfg)
    if cells_filter is not None:
        cells = [c for c in cells if c["cell_id"] in cells_filter]

    tasks, cell_meta = [], []
    for cell in cells:
        for i, seed in enumerate(cfg["seeds"]):
            s = build_cell_scenario(cfg, base, cell, seed, ref_cap)
            tasks.append((cell, seed, s.model_dump(mode="json"), str(poc_root), i == 0))
        cell_meta.append({**cell, "scenario_sha256_seed0": sha256_hex(canonical_json(tasks[-len(cfg["seeds"])][2]))})
    for anchor in cfg.get("anchors", []):
        if cells_filter is not None and anchor["cell_id"] not in cells_filter:
            continue
        if anchor["cell_id"] in set(cfg.get("exclude_cells", [])):
            continue
        s = load_scenario(poc_root / anchor["scenario"])
        s = s.model_validate({**s.model_dump(mode="json"), "policies": cfg["policies"], "repeat_runs": 1})
        cell = {"cell_id": anchor["cell_id"], "kind": "anchor", "factors": {}, "scenario": anchor["scenario"],
                "arrival_window_s": anchor.get("arrival_window_s", [0, s.horizon_s])}
        tasks.append((cell, None, s.model_dump(mode="json"), str(poc_root), True))
        cell_meta.append({**cell, "scenario_sha256_seed0": sha256_hex(canonical_json(s.model_dump(mode="json")))})

    workers = workers or max(1, (os.cpu_count() or 2) - 1)
    if workers == 1:
        results = [run_task(t) for t in tasks]
    else:
        with ProcessPoolExecutor(max_workers=workers) as ex:
            results = list(ex.map(run_task, tasks, chunksize=1))
    rows = [r for rs in results for r in rs]
    rows.sort(key=lambda r: (r["cell_id"], -1 if r["seed"] is None else r["seed"], cfg["policies"].index(r["policy"])))

    policy_versions = {}
    for name in cfg["policies"]:
        pol = make_policy(name, oe_params=runner.OrbitalEdgeParams(1800, 2, 2))
        policy_versions[name] = {"version": pol.version,
                                 "mechanisms": ABLATIONS[name] if name in ABLATIONS else
                                 {"v0.2_candidate": V02_VARIANTS[name]} if name in V02_VARIANTS else
                                 "baseline (not an Orbital Edge variant)"}
    manifest = {
        "schema_version": SCHEMA_VERSION,
        "sweep_id": cfg["sweep_id"],
        "measurement": "MEASURED_SIMULATION_RESULT (controlled simulation; not mission data)",
        "parameter_origin": "CONTROLLED_ASSUMPTION",
        "config_sha256": sha256_hex(canonical_json(cfg)),
        "code_sha256": runner.code_fingerprint(),
        "reference_capacity_bytes_in_arrival_window": ref_cap,
        "nominal_event_bytes": cfg["nominal_event_bytes"],
        "seeds": cfg["seeds"],
        "policies": policy_versions,
        "cells": cell_meta,
        "counts": {"cells": len(cell_meta), "workloads": len(tasks), "policy_runs": len(rows)},
        "credibility": {
            "invariants_all_ok": all(r["invariants_ok"] for r in rows),
            "units_all_ok": all(r["units_ok"] for r in rows),
            "replay_checks": sum(1 for r in rows if r["replay_ok"] is not None),
            "replay_all_ok": all(r["replay_ok"] for r in rows if r["replay_ok"] is not None),
        },
        "units": UNITS,
        "disclaimer": "Simulated, controlled-parameter results. Not a measurement of any real mission, "
                      "not TAS-validated, not evidence of flight performance.",
    }
    out_dir.mkdir(parents=True, exist_ok=True)
    write_outputs(out_dir, manifest, rows, cfg)
    return {"manifest": manifest, "rows": rows}


# --------------------------------------------------------------- aggregation

HIGHER_IS_BETTER = {
    "sla_overall": True, "sla_macro_by_level": True, "sla_feasible_only": True,
    "sla_L1": True, "sla_L2": True, "sla_L3": True, "sla_L4": True, "delivered": True,
    "crit_wait_p95_censored_lb_s": False, "lowest_never_transmitted": False, "max_backlog_events": False,
    "misses_undelivered": False, "wasted_bytes": False,
}


# Extra metrics a sweep config may request in "comparison_metrics" (Phase 7). Phase 5
# configs do not request them, so Phase 5 outputs are unchanged.
EXTRA_DIRECTIONS = {
    "sla_feasible_only_L1": True, "sla_feasible_only_L2": True, "sla_feasible_only_L3": True,
    "sla_feasible_only_L4": True, "lowest_wait_max_censored_lb_s": False, "undelivered_at_horizon": False,
}


def direction(metric: str) -> bool:
    return HIGHER_IS_BETTER[metric] if metric in HIGHER_IS_BETTER else EXTRA_DIRECTIONS[metric]


def tolerance(metric: str, ref: float) -> float:
    """Analysis tolerance (CONTROLLED_ASSUMPTION): differences inside it count as a tie."""
    if metric.startswith("sla_"):
        return 0.02
    if metric.endswith("_s"):
        return max(60.0, 0.05 * abs(ref))
    if metric == "wasted_bytes":
        return max(1000.0, 0.05 * abs(ref))
    return max(1.0, 0.02 * abs(ref))


def classify(deltas: list[tuple[float, float]], metric: str) -> dict:
    """deltas: (subject, comparator) pairs per seed. Returns counts and a class label."""
    better = worse = tie = 0
    diffs = []
    for subj, comp in deltas:
        d = subj - comp
        diffs.append(d)
        if abs(d) <= tolerance(metric, comp):
            tie += 1
        elif (d > 0) == direction(metric):
            better += 1
        else:
            worse += 1
    n = len(deltas)
    if n == 0:
        label = "n/a"
    elif better >= 0.8 * n:
        label = "better"
    elif worse >= 0.8 * n:
        label = "worse"
    elif tie >= 0.8 * n:
        label = "tie"
    else:
        label = "mixed"
    s = sorted(diffs)
    return {"n": n, "better": better, "worse": worse, "tie": tie, "label": label,
            "median_delta": s[len(s) // 2] if s else None, "min_delta": s[0] if s else None,
            "max_delta": s[-1] if s else None}


def _quantile(vals: list[float], q: float) -> float | None:
    if not vals:
        return None
    s = sorted(vals)
    import math
    return s[max(1, math.ceil(q * len(s))) - 1]


def aggregate(rows: list[dict], cfg: dict) -> tuple[list[dict], list[dict]]:
    by_cell_policy: dict[tuple, list[dict]] = {}
    for r in rows:
        by_cell_policy.setdefault((r["cell_id"], r["policy"]), []).append(r)
    summary = []
    for (cell, pol), rs in sorted(by_cell_policy.items()):
        out = {"cell_id": cell, "policy": pol, "n_seeds": len(rs)}
        for k in ("offered_load", *HIGHER_IS_BETTER, "crit_wait_p95_s", "workflow_p95_s"):
            vals = [r[k] for r in rs if r[k] is not None]
            out[f"{k}_median"] = _quantile(vals, 0.5)
            out[f"{k}_min"] = min(vals) if vals else None
            out[f"{k}_max"] = max(vals) if vals else None
        summary.append(out)

    comps = []
    groups = cfg["comparisons"] if "comparisons" in cfg else [cfg["comparison"]]
    metrics = cfg.get("comparison_metrics", list(HIGHER_IS_BETTER))
    by_cell: dict[str, list[dict]] = {}
    for r in rows:
        by_cell.setdefault(r["cell_id"], []).append(r)
    for g in groups:
        subject = g["subject"]
        for cell in sorted(by_cell):
            for comp in g["comparators"]:
                pairs = {}
                for r in by_cell[cell]:
                    if r["policy"] in (subject, comp):
                        pairs.setdefault(r["seed"], {})[r["policy"]] = r
                for metric in metrics:
                    d = [(p[subject][metric], p[comp][metric]) for p in pairs.values()
                         if subject in p and comp in p and p[subject][metric] is not None
                         and p[comp][metric] is not None]
                    c = classify(d, metric)
                    comps.append({"cell_id": cell, "subject": subject, "comparator": comp, "metric": metric,
                                  "higher_is_better": direction(metric), **c})
    return summary, comps


def _csv(rows: list[dict]) -> str:
    if not rows:
        return ""
    cols = list(rows[0].keys())
    for r in rows[1:]:
        for k in r:
            if k not in cols:
                cols.append(k)
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=cols, lineterminator="\n")
    w.writeheader()
    for r in rows:
        w.writerow({k: ("" if r.get(k) is None else r.get(k)) for k in cols})
    return buf.getvalue()


def write_outputs(out: Path, manifest: dict, rows: list[dict], cfg: dict) -> None:
    summary, comps = aggregate(rows, cfg)
    dump = lambda name, obj: (out / name).write_text(  # noqa: E731
        json.dumps(obj, indent=1, sort_keys=True, ensure_ascii=False) + "\n", encoding="utf-8")
    dump("sweep_manifest.json", manifest)
    dump("results_long.json", {"schema_version": SCHEMA_VERSION, "rows": rows})
    (out / "results_long.csv").write_text(_csv(rows), encoding="utf-8")
    (out / "cell_policy_summary.csv").write_text(_csv(summary), encoding="utf-8")
    (out / "paired_comparisons.csv").write_text(_csv(comps), encoding="utf-8")
    dump("paired_comparisons.json", {"schema_version": SCHEMA_VERSION, "rows": comps})
