# 13 — Mission Replay Dashboard (Issue #5)

> **Status (2026-10-28):**
> - Screens 1 (Mission Replay) and 4 (Baseline Comparison, including adverse findings) are implemented from committed evidence. Issue #5 allows Screen 4 to start after #1; Screen 1 uses the committed run outputs.
> - Screens 2 (Event Queue) and 3 (Event Detail / Workflow) are implemented from one validated `e2e-timeline/1.0` file (`design/12`), added with `--timeline`. The tests use a committed, contract-valid fixture (§6); the real `e2e-replay` export (#4, slices 4.3/4.4b, `reports/e2e/S01/timeline.json`) is rendered by `--timeline ../reports/e2e/S01/timeline.json` and checked value for value in `test_e2e_replay.py`. Without `--timeline` the page is byte-identical to the Screens 1 and 4 page.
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
e2e-timeline/1.0 JSON (--timeline)                       ──► load_timeline ─► TimelineView ┘ (Screens 2–3)
```
- `latest_runs` selects one committed run per scenario: the run listing the most policies, ties broken by the last run id. It selects; it does not change data.
- `phase5-results/1.0` is checked. A missing artefact or a wrong schema raises `EvidenceError` with a clear message.
- `load_timeline(path, root)` reads one `e2e-timeline/1.0` file and checks it with `bridge.timeline.validate_timeline`. A missing file, malformed JSON or any contract violation raises `EvidenceError`. The source is listed by its repository-relative path and sha256; a file outside the repository is listed by its file name only, so no local absolute path appears on the page.

## 3. Views
| View | Content |
|---|---|
| Mission Replay | per scenario: run id, seed, simulated epoch, baseline level, parameter origin, input fingerprint, events accepted / rejected, data origins, SLA feasibility by contact plan, policies; outcome rows (delivered, backlog, utilisation, starvation, invariants, repeatability) |
| Baseline Comparison | per scenario: the full `comparison.md` row set; Phase 5 sweep: cell × metric label (better / tie / mixed / worse) with median paired delta, vs Priority-only and vs FIFO |
| Adverse findings | every `worse` row (cell, metric, comparator, median delta, seeds worse / n) |
| Event Queue (Screen 2) | from `e2e-timeline/1.0`: run header (scenario, seed, policy, run fingerprint, simulated epoch, ground run joined, counts as given) and one row per event: event id (in-page link to its detail), priority, space outcome (simulator status), joined outcome, ground attempts, acknowledgments, evidence label |
| Event Detail / Workflow (Screen 3) | per event: Detection (provenance), Priority, **Space lifecycle panel** (basis `simulated`), **Ground hop panel** (basis `wall_clock`: deliveries, attempts, Breaker, Redrive, Workflow, Ack, Audit), cross-basis ordering check result, Evidence classification |

### 3.1 Screens 2–3 (Event Queue, Event Detail / Workflow)
- **Order.** The queue is sorted by priority level (1 first), then the simulated SLA deadline as given, then event id. This is ordering only; no value is derived.
- **Values as given.** Every value element carries `data-src="tl:<event_id>:<path>"` (for example `tl:<id>:ground.deliveries[0].attempts[1].http_status`) or `queue:<event_id>:<column>`. Tests resolve each path in the source document and compare the displayed text. `null` is shown as `—` (not applicable). The only aggregate is the queue's "ground attempts" count: the number of attempt rows over the event's deliveries, the same count as the CSV column `ground_attempts`.
- **Time bases (owner decision D5 = A).** The space lifecycle is in a panel with `data-basis="simulated"` and the label "basis: simulated"; the ground hop is in a separate panel with `data-basis="wall_clock"` and the label "basis: wall_clock". Each panel shows only its own section's timestamps and the single-basis durations the timeline carries (`space.availability_to_delivery_s`; `ground.enqueue_to_workflow_s`, `ground.workflow_to_ack_s`). The page never subtracts a simulated time from a wall-clock time. The one cross-basis item is the ordering check result ("holds (enforced by validate_timeline)", or "not applicable" without a ground section), never a duration.
- **Not in timeline.** Items the contract does not carry are marked "not in timeline": detection payload (event type, observation time, location, source confidence), priority reasons and effective (aged) level, breaker state and endpoint key, audit entry contents and chain hashes. Events without a ground section say why (not downlinked, or ground hop not run).
- **Evidence.** Space values are MEASURED_SIMULATION_RESULT under CONTROLLED_ASSUMPTION parameters; ground values are LOCAL_MEASUREMENT of a loopback run. Neither is a mission, flight or TAS measurement.

## 4. Build
```bash
cd poc
python -m orbital_edge.dashboard                      # -> poc/frontend/dist/dashboard.html (git-ignored)
python -m orbital_edge.dashboard --scenario S02_congestion --out /tmp/s02.html
python -m orbital_edge.dashboard --timeline tests/fixtures/e2e_timeline_sample.json   # adds Screens 2–3
```

## 5. Tests (`poc/tests/test_dashboard.py`)
- The S02 run table equals the committed `comparison.md`, cell by cell.
- Sweep cells and adverse findings equal `paired_comparisons.json`. The known L2 trade-off under overload is visible.
- Disclaimer and evidence labels on every view.
- Offline and static: no `http(s)://`, no `<script>`, no `src=`, no `url(`.
- No recomputation: editing a value in a copied artefact shows exactly the edited value.
- Missing or wrong artefacts → `EvidenceError`.
- One committed run per scenario is selected; the module CLI builds the page for all committed runs.

## 6. Screens 2–3 tests and fixture (`poc/tests/test_dashboard_timeline.py`)
- Fixture `poc/tests/fixtures/e2e_timeline_sample.json` (7 events), regenerated by `poc/tests/fixtures/make_e2e_timeline_sample.py`:
  - space sections: the unchanged deterministic simulator (S02, `orbital_edge`), a subset of its records;
  - ground sections: a delivery store filled the way the bridged ground hop fills it, at **fixed** wall-clock times. These ground values are illustrative test data, not a measurement;
  - outcomes covered: `not_downlinked` (2), `downlinked`, `delivered_to_workflow` (after a dead letter and a redrive), `acknowledged` (with a retry, a breaker deferral and a half-open probe), `failed`, `dead_letter`.
- The fixture validates and equals its generator's output.
- Every event appears once in the queue, in the documented order, with an in-page link to an existing detail anchor.
- Queue and detail values equal the fixture values (more than 150 detail values resolved by path).
- Basis panels: one simulated and one wall-clock panel per event; every `space.*` value is inside the simulated panel and every `ground.*` value inside the wall-clock panel.
- No cross-basis duration: no field name containing `space_to_ground`, `end_to_end`, `detection_to_workflow` or `cross_basis`; the only displayed durations are the timeline's own single-basis fields.
- No recomputation: an edited duration in a copied (still valid) timeline is shown exactly as edited.
- Offline: no `http(s)://`, no `<script>`, no `src=`, only in-page links.
- Invalid timelines (cross-basis field, wrong schema version, wrong counts, duplicate event), a missing file and malformed JSON raise `EvidenceError`.
- The CLI output without `--timeline` keeps the pending note and has no basis panels; with `--timeline` it adds Screens 2–3.

## 7. Limitations
- Screens 2–3 show one timeline file. Real data comes from the `e2e-replay` export (#4, slices 4.3/4.4b): `reports/e2e/S01/timeline.json` is rendered value for value in `test_e2e_replay.py::test_dashboard_renders_the_committed_s01_replay_consistently`; the contract-valid fixture remains the unit-test input.
- The queue is a static per-event table, not a queue snapshot at a chosen simulated time (wireframe Screen 2, replay mode) and not the live API view. Filters, effective level and "unmeetable" flags are not shown because the timeline does not carry them.
- The wireframe actions (mark workflow entry, acknowledge) are not provided: the dashboard is read-only.
- Contract gaps (items marked "not in timeline"): detection payload, priority reasons and effective level, breaker state, audit entry contents and chain hashes. Adding them would need a contract change (a new timeline version) under an approved issue.
