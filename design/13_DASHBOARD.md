# 13 — Dashboard: a story-first, evidence-backed TAS demo (Issues #5 and #51)

> **Status (2026-11-02):** the dashboard was redesigned (Issue #51) from an engineering-validation report into a presentation that tells the Orbital Edge story first and keeps every piece of evidence one click lower. **Presentation only:** no metric, scenario value, policy result, schema, claim or product behaviour changed. The earlier screens (Mission Replay #46, Event Queue and Event Detail #49) are folded into the new structure; every `data-src` traceability hook and every value-equality test was kept. AI-assisted; requires human review.

## 1. What a reader gets

A first-time reviewer should understand within about 30 seconds what Orbital Edge is, where it sits after detection, why scheduling policy matters, what this PoC demonstrates, and that the results are simulation and local evidence, not TAS mission results. A technical reviewer can still reach exact values, source files, hashes, lifecycles, evidence classes and adverse findings.

## 2. Information architecture (reading order)

| # | Section (`id`) | Answers | Source of its values |
|---|---|---|---|
| 1 | **Executive Overview** (`overview`) | What problem Orbital Edge solves; headline numbers of the active replay; the Evidence Scope block | active `e2e-timeline/1.0` (`counts`) and the `e2e-run-manifest/1.0` that records that timeline's sha256 (downlinked, ground deliveries, audit chain) |
| 2 | **End-to-End Flow** (`flow`) | The path Detection → Event Object → Priority / SLA → Scheduling / Downlink → Ground Delivery → Workflow → Acknowledgment → Audit, in a simulated lane and a wall-clock lane | static explanation of the implemented pipeline |
| 3 | **Scenario Results** (`scenarios`) | S01–S10 as cards in four groups (Basic flow; Scheduling under stress S02–S06; Ground handoff and governance S07–S08; Trust and evidence S09–S10) with title, "what we test" and key results; all metrics and the hypothesis expandable | `reports/runs/<scenario>/<run>/{manifest,metrics}.json`; hypothesis from `poc/scenarios/<id>.json` |
| 4 | **Policy Comparison** (`policies`) | FIFO vs Priority-only vs Orbital Edge (EDF where run) as bars, organised by question: Timeliness, Throughput, Fairness, Resource pressure; featured scenario S02, the same questions for every scenario expandable | run metrics, as formatted in `comparison.md` |
| 5 | **Trade-offs and Limitations** (`tradeoffs`) | Per scenario where Orbital Edge is better, worse, mixed or equal; the Phase 5 sweep tally and the full adverse-findings table (`adverse`); the limitations that bound every reading | run metrics; `paired_comparisons.json`; `validation/LIMITATIONS_REGISTER.md` ids |
| 6 | **Event Queue** (`queue`) | One row per event: Event ID, Priority, Space outcome, Ground delivery, Workflow, Ack (read-only) | `e2e-timeline/1.0` |
| 7 | **Event Detail / Lifecycle** (`detail`) | Detection → Prioritised → Queued → Downlinked → Ground Delivery → Workflow → Acknowledged for one event, space lane `simulated` and ground lane `wall_clock`, ordering check, evidence classification; technical block collapsed | `e2e-timeline/1.0` |
| 8 | **Technical Evidence** (`evidence`) | Evidence classes; active replay (run fingerprint, seed, schemas, source files with sha256, run manifest details); every scenario run (run id, seed, fingerprint, sources); Phase 5 sweep matrix | all artefacts, shown as generated |

Without `--timeline` the page still contains sections 1–5 and 8, and section 6–7 is replaced by a note (`id="pending"`); without a matching run manifest the overview shows the events and acknowledged counts of the timeline and states why the rest is not shown.

## 3. Evidence and claim boundaries (unchanged)

| Rule | How it is met |
|---|---|
| Read-only, shows existing evidence only | `dashboard/adapter.py` only loads generated artefacts; no write path |
| No metric recomputation | Run rows reuse `experiments.report.ROWS` and `_fmt` (the definitions that generated `comparison.md`). Sweep labels and deltas are shown as generated. Charts and markers are drawn *from the displayed values* (see §4) |
| Every number traceable | Value elements carry `data-src` (`run:`, `card:`, `chart:`, `phase5:`, `adverse:`, `kpi:`, `tl:`, `queue:`, `lc:`, `timeline:`); Technical Evidence lists source files with their sha256 |
| One scope block, compact labels elsewhere | The Evidence Scope block states: space side = controlled simulation; ground side = local loopback measurement; public data = NASA FIRMS replay input (S10); TAS / mission validation = not performed. Sections carry short evidence-class chips |
| Adverse results shown | Trade-offs section per scenario, plus the full adverse-findings table |
| Time bases never combined | Space lifecycle `simulated`, ground lifecycle `wall_clock`, separate lanes and panels; only the contract's ordering check crosses them; no cross-basis duration, no "end-to-end latency" |
| Offline, self-contained, static | One HTML file, inline CSS, system fonts, no script, no external URL, no image or `url(...)`; opens from disk |

## 4. Design decisions (autonomous, within the owner's authorisation in #51)

- **Visual direction.** Dark navy always (the owner's direction), near-white text, one cyan accent, restrained green / amber / red, about 80 % neutral. A light token set is used only for printing, so dark backgrounds do not waste ink. Tokens live in `dashboard/style.py`. Type scale: 15 px base, `clamp()` display heading, 4 px spacing scale, 12 px card radius.
- **Colour never carries meaning alone.** Every status is a symbol plus a word (✓ ✗ ○ !). Policies are distinguished by label and position as well as colour; EDF uses a dashed outline. A "▲ best" marker is a symbol and a word.
- **Contrast.** All text colour pairs reach WCAG 2.1 AA (4.5:1) in both token sets, and bar fills reach 3:1 against their track (WCAG 1.4.11); both are asserted in `test_dashboard_story.py`. No external research was needed: only the WCAG 2.1 AA thresholds were applied. No design or product fact was taken from outside the repository.
- **Charts.** HTML/CSS bar lists with a visible value on every bar and a stated, zero-based scale: rates 0–1; delivered events against the accepted events of the run; counts against the largest value shown. No JavaScript, no truncated axis. Charts are used only for the four questions that benefit (timeliness, throughput, fairness, resource pressure).
- **Better / worse markers.** A marker compares two displayed single-run values with an explicit direction rule: higher is better for SLA rates, delivered events, webhook success, completeness; lower is better for never-transmitted events, backlog and critical p95 queue wait. It flags any difference, however small; it is a reading aid, not a new metric, and it is **not** the paired multi-seed label of the sweep (which applies pre-declared tolerances and is shown separately).
- **Scenario text.** "What we test" is a neutral question derived from the scenario's committed hypothesis; it describes the test condition and never a result. The hypothesis itself is shown as written, with the scenario file path. The run manifest's `scenario_sha256` is not the hash of that file, so no hash claim is made for it.
- **Queue and lifecycle words.** Derived by documented rules from named timeline fields (`timeline_view.py`): simulator status `delivered` is shown as "downlinked"; ground delivery from `ground.deliveries[].status` (with "(redriven)" when redrives exist); "entered" from `ground.workflow_entry_time`; "acknowledged" from `ground.acknowledgment_time`; unreached steps say "not reached".
- **Master / detail without script.** All event lifecycles are in the page; CSS `:target` shows the selected one, and the first is shown by default (`:has(:target)`). Technical fields (provenance, priority rules, timestamps, attempts, breaker, redrive, audit sequence numbers) sit in a collapsed block per event, so the page keeps its full traceability.
- **Responsive and accessible.** Fluid grid from desktop to about 500 px (checked in headless Edge at 1440 and 520 px); landmarks (`header`, `nav`, `main`, `section[aria-labelledby]`), one `h1` and no skipped heading levels, skip link, table headers and captions, focus-visible outlines, `prefers-reduced-motion`.

## 5. Data sources

```text
reports/runs/<scenario>/<run_id>/{manifest,metrics}.json ──► load_run ──► RunView ──────────┐
poc/scenarios/<scenario>.json (hypothesis only)          ──► load_run ──► RunView.hypothesis ┤
reports/phase5/{sweep_manifest,paired_comparisons}.json  ──► load_sweep ─► SweepView ────────┼─► render() ─► dashboard.html
e2e-timeline/1.0 JSON (--timeline)                       ──► load_timeline ─► TimelineView ──┤
manifest.json next to it, only if it records that file's sha256 ─► TimelineView.run_manifest ┘
```
- `latest_runs` selects one committed run per scenario (most policies, then last run id). It selects; it does not change data.
- A missing artefact, a wrong schema or an invalid timeline raises `EvidenceError`. A run manifest that is absent, malformed, of another schema or that does not name this timeline file is ignored, and the reason is displayed.
- Modules: `adapter.py` (read), `style.py` (tokens, CSS), `components.py` (chips, status markers, bars), `story.py` (overview, scope, flow), `scenarios.py` (cards, charts, trade-offs), `scenario_info.py` (reader-facing text), `timeline_view.py` (queue, lifecycle), `evidence.py` (technical evidence), `render.py` (composition).

## 6. Build

```bash
cd poc
python -m orbital_edge.dashboard                      # -> poc/frontend/dist/dashboard.html (git-ignored); sections 1-5 and 8
python -m orbital_edge.dashboard --timeline ../reports/e2e/S01/timeline.json     # adds Event Queue and Event Detail
python -m orbital_edge.dashboard --scenario S02_congestion --out /tmp/s02.html
```
The one-click launcher (`start-demo.ps1`) builds the page from a fresh S01 replay and verifies that the Event Queue lists every event.

## 7. Tests

- `test_dashboard.py`: the S02 run table equals the committed `comparison.md` cell by cell; sweep cells and adverse findings equal `paired_comparisons.json`; evidence labels in every section; offline and static; no recomputation (an edited value in a copied artefact is shown exactly); missing or wrong artefacts fail clearly; the CLI builds the page for all ten committed runs.
- `test_dashboard_timeline.py` (fixture `tests/fixtures/e2e_timeline_sample.json`, 7 events incl. failure, dead letter, redrive, retry, breaker): every event once in the queue in the documented order; six queue columns and their states derived independently of the implementation; every technical value equals the source field; separate simulated and wall-clock panels; no cross-basis duration; offline; invalid timelines raise.
- `test_dashboard_story.py` (the redesign): reading order and Title Case section names; overview numbers equal the timeline and run manifest and contain no invented percentage; the run manifest is used only when it names the timeline's sha256; every scenario has a card (title, "what we test", key values equal the source, hypothesis from the scenario file, one group each); chart values equal the source and bar widths are zero-based and proportional; direction rules (better, worse, mixed, equal, not comparable); adverse results kept (S02 delivered events and backlog, critical p95 wait mixed; adverse table equals the sweep); evidence scope, traceability and forbidden-claim scan; no cross-basis duration on the real timeline; offline, self-contained, read-only (no script, link, image, form, button); semantic structure and aria references; status markers carry symbol and word; WCAG contrast of the token pairs; lifecycle rules for failure states; master / detail CSS and one technical block per event; no duplicate `data-src`.
- `test_e2e_replay.py::test_dashboard_renders_the_committed_s01_replay_consistently` renders the committed S01 export value for value.

## 8. Limitations

- Screens show one timeline file (S01 by default). The page grows by about 11 KB of HTML per event (measured: 0.27 MB without a timeline, 1.99 MB with the 150-event S01 timeline), because every event's lifecycle and technical block stay in the file. A 7,585-event S10 timeline would therefore give a page of roughly 85 MB; use S01 (or `--max-events` replays) for the dashboard.
- The queue is a static per-event table, not a queue snapshot at a chosen simulated time and not the live API view; there are no filters and no actions (the dashboard is read-only).
- Contract gaps remain marked "not in timeline": detection payload, priority reasons and effective level, breaker state, audit entry contents and chain hashes. Adding them needs a contract change under an approved issue.
- Better / worse markers use single-run values; confidence intervals and multi-seed labels exist only in the Phase 5 sweep.
- Visual checks were made with headless Edge screenshots on Windows; the page has not been reviewed on other browsers, with a screen reader or on a physical phone.
