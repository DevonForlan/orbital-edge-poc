# 13 — Mission Replay Dashboard (Issue #5)

> **Status (2026-10-28):**
> - Screens 1 (Mission Replay) and 4 (Baseline Comparison, including adverse findings) are implemented from committed evidence. Issue #5 allows Screen 4 to start after #1; Screen 1 uses the committed run outputs.
> - Screens 2 (Event Queue) and 3 (Event Detail / Workflow) read `e2e-timeline/1.0` (`design/12`). They are added after the #4 slices are merged.
>
> AI-assisted; requires human review.

## 1. Principles
| Rule | How it is met |
|---|---|
| Read-only, shows existing evidence only | Adapters (`dashboard/adapter.py`) only load generated artefacts; there is no write path |
| No metric recomputation | Run rows reuse `experiments.report.ROWS` and `_fmt`, the same definitions that generated `comparison.md`. Sweep labels and deltas are shown as generated in `paired_comparisons.json` |
| Every number traceable | Each value cell has `data-src` naming the artefact field; each view lists its source files with sha256 |
| Evidence labels everywhere | Fixed banner (controlled simulation, public-data replay, not mission / flight / TAS) plus per-view badges |
| Adverse results shown | Dedicated "Adverse findings" table: every `worse` label of Orbital Edge v0.1 vs Priority-only and FIFO |
| Offline, local | One self-contained HTML file. Inline CSS, no script, no external URL, no server. Opens from disk |
| No security claim | No authentication. No deployment. Nothing listens on a port |

## 2. Data sources (UI architecture)
```text
reports/runs/<scenario>/<run_id>/{manifest,metrics}.json ──► load_run ──► RunView ──┐
reports/phase5/{sweep_manifest,paired_comparisons}.json  ──► load_sweep ─► SweepView ─┼─► render() ─► dashboard.html
e2e-timeline/1.0 export (after #4)                       ──► (Screens 2–3)            ──┘
```
- `latest_runs` selects one committed run per scenario: the run listing the most policies, ties broken by the last run id. It selects; it does not change data.
- `phase5-results/1.0` is checked. A missing artefact or a wrong schema raises `EvidenceError` with a clear message.

## 3. Views
| View | Content |
|---|---|
| Mission Replay | per scenario: run id, seed, simulated epoch, baseline level, parameter origin, input fingerprint, events accepted / rejected, data origins, SLA feasibility by contact plan, policies; outcome rows (delivered, backlog, utilisation, starvation, invariants, repeatability) |
| Baseline Comparison | per scenario: the full `comparison.md` row set; Phase 5 sweep: cell × metric label (better / tie / mixed / worse) with median paired delta, vs Priority-only and vs FIFO |
| Adverse findings | every `worse` row (cell, metric, comparator, median delta, seeds worse / n) |
| Event Queue, Event Detail / Workflow | after #4: from `e2e-timeline/1.0`, with the simulated space hop and the wall-clock ground hop in separate panels, never on one duration axis |

## 4. Build
```bash
cd poc
python -m orbital_edge.dashboard                      # -> poc/frontend/dist/dashboard.html (git-ignored)
python -m orbital_edge.dashboard --scenario S02_congestion --out /tmp/s02.html
```

## 5. Tests (`poc/tests/test_dashboard.py`)
- The S02 run table equals the committed `comparison.md`, cell by cell.
- Sweep cells and adverse findings equal `paired_comparisons.json`. The known L2 trade-off under overload is visible.
- Disclaimer and evidence labels on every view.
- Offline and static: no `http(s)://`, no `<script>`, no `src=`, no `url(`.
- No recomputation: editing a value in a copied artefact shows exactly the edited value.
- Missing or wrong artefacts → `EvidenceError`.
- One committed run per scenario is selected; the module CLI builds the page for all committed runs.
