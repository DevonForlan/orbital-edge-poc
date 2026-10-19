# 01 — Orbital Edge PoC Specification v0.2

> Status: **draft for internal review** (2026-10-14). AI-assisted; requires human review before use. Independent personal project; not a commitment by TAS or any other organisation. Source IDs → `research/04_SOURCE_REGISTER.md`; decisions → `07_OPEN_QUESTIONS_AND_DECISIONS.md`.

## 1. Baseline and change control

**v0.1 baseline.** No file named "Orbital Edge PoC Specification v0.1" exists in the project. v0.2 is derived from the de-facto v0.1 content in the Supporting Document (P-01) and Reader Deck (P-02) plus the task brief:

| v0.1 element (source) | Kept / changed in v0.2 | Reason / evidence |
|---|---|---|
| Positioning: service layer between detection and enterprise workflow (P-01 §5) | **Kept** — post-detection orchestration layer; no detection AI | Research supports it as the only plausible differentiation (F1, `research/05`) |
| H1 Data-to-Event conversion (P-01 §7) | **Kept, narrowed**: contract implementability and source-faithfulness; *compression* not tested | F8: v0.1 objects ≈4.1–4.7 KB; no reduction claim |
| H2 Edge / in-orbit processing | **Out of scope** for v0.2 | No onboard work; needs TAS input (F9) |
| H3 Window-aware scheduling | **Kept** as controlled simulation with fairness rules | B-08, B-25, B-30 |
| H4 Traceability and trust | **Kept**: provenance, lifecycle, integrity hash | C-02, D-19 |
| Stage 1 ground simulation; Stage 2 integration mock (P-01 §8) | **Kept**: this PoC = Stage 1 + skeleton of Stage 2 | — |
| Stage 1 "measure data reduction, latency assumptions" | **Changed**: measure simulated delivery timing, SLA feasibility and fairness; *no data-reduction metric* | F8 |
| Indicative schema with `confidence: 0.87` (P-01 App. A) | **Changed**: confidence kept in source scheme; no probability unless calibrated | F5, C-02 |
| `observed_at` single timestamp | **Changed**: eight timestamps, each with `basis` | F6, C-02 |
| `sla_target: Next available window` | **Changed**: numeric controlled SLA target + deadline + feasibility flag | F2 |
| Candidate use cases (maritime, disaster, infrastructure, EO analytics) | **Wildfire / potential fire kept** as first use case | F10 |

## 2. Scope

### 2.1 Product position
Orbital Edge is a **post-detection service / orchestration layer**:
`Detection Result → Event Object → Priority / SLA → Delivery Orchestration → API / Dashboard → Operational Action`.
It consumes detections produced by others (here: NASA FIRMS, synthetic test detections). It does not build detection AI, onboard software, ground stations or communication protocols.

### 2.2 Objectives of this PoC (from the brief)

| ID | Objective | Primary evidence (scenario / test) |
|---|---|---|
| O1 | Event Object is implementable | Contract v0.1 + JSON Schema + validators; S08, S10; `test_event_object.py` |
| O2 | Priority-aware delivery works | Versioned rules + scheduler; S02–S06 |
| O3 | Policies compared under identical controlled constraints | Fairness fingerprint + invariants; S01–S06, S09 |
| O4 | Event Object can enter an operational workflow | Lifecycle + webhook/ack model + API; S07 |
| O5 | Evidence for TAS on whether representative mission validation is worthwhile | Results + Level 2/3 baseline definitions + TAS parameter list |

### 2.3 Not in scope (explicit)
Onboard implementation; flight readiness; real satellite communication; CCSDS/BP/LTP/CFDP support; TAS mission data; customer validation; production deployment; dashboard UI implementation; multi-source fusion; compact encodings; bandwidth-saving claims.

### 2.4 What must never be claimed from this PoC
TAS collaboration or validation; involvement or resource commitment of any organisation (employer or otherwise); customer validation; real-mission latency or bandwidth improvement; flight readiness; protocol compliance; that Orbital Edge is the first to deliver prioritized events.

## 3. Use case — Wildfire / potential fire event delivery

* **Input:** externally produced thermal-anomaly detections. Event type `wildfire.potential_fire` — "potential" because FIRMS hotspots include non-fire thermal sources (C-02, C-04).
* **Orbital Edge responsibility:** validate, normalize without distortion, prioritize, set SLA target, check SLA feasibility, schedule delivery over constrained windows, hand off to workflow, track lifecycle and provenance.
* **Recipients (illustrative):** `workflow:duty-officer-alerts`, `workflow:operations-dashboard`, `workflow:batch-archive`.
* Research found no reason to change the use case (F10); no alternative is proposed.

## 4. Baselines (summary — normative text in `04_BASELINE_DEFINITION.md`)

| Level | Name | v0.2 status |
|---|---|---|
| L1 | Controlled Simulation Baseline: FIFO vs Priority-only vs Orbital Edge under identical inputs | **Implemented and runnable** (S01–S10) |
| L2 | Public Representative Mission Baseline: one profile per public mission, sourced parameters | Profiles for Sentinel-2 and Φsat-2 recorded; **not runnable** — required parameters not public |
| L3 | TAS Representative Operational Baseline | Parameter list and config template only; **no values** |

## 5. Event Object (summary — normative text in `03_EVENT_OBJECT_CONTRACT.md`)

Schema version `0.1.0` (contract), implemented as Pydantic models and exported to JSON Schema 2020-12 (`poc/schemas/event_object.v0.1.0.schema.json`). Sections physically separate **source-native**, **normalized**, **derived** and **simulation-only** attributes; every timestamp carries a `basis`.

## 6. Priority and SLA

### 6.1 Rules (deterministic, versioned)
* Policy file: `poc/policies/wildfire_priority_v0.1.0.json` (`wildfire-priority@0.1.0`), `nature: controlled_assumption`.
* Fixed predicate vocabulary (no expression evaluation): `confidence_category_in`, `confidence_percent_gte`, `frp_mw_gte`, `in_watch_zone`, `day_night_in`. All predicates of a rule must hold.
* **Level** = most urgent level among matched rules; **reason codes** = every matched rule, sorted by (level, code); default rule `R99_DEFAULT` if none match. Result is independent of rule order (tested).
* Priority is **not** confidence: a low-confidence detection in a watch zone (level 2) outranks a high-confidence one elsewhere (level 3) (tested).

| Level | Label | SLA class | SLA target (controlled) |
|---|---|---|---|
| 1 | critical | SIM-P1 | 900 s |
| 2 | high | SIM-P2 | 3,600 s |
| 3 | standard | SIM-P3 | 10,800 s |
| 4 | low | SIM-P4 | 43,200 s |

### 6.2 Policy validation (load-time)
Levels contiguous from 1; SLA targets non-decreasing with level; rule codes unique (incl. default); rules reference existing levels; every level has recipients; watch-zone bboxes valid and IDs unique; at least one condition per rule; semantic version string. Invalid policies are rejected with a message (tested).

### 6.3 Deadline calculation
`deadline = reference_time + sla_target_s`, where `reference_time` = `simulated_availability_time` in simulation, `ingestion_time` (wall clock) in the API. SLA `nature` is always `controlled_simulation_target`.

### 6.4 Feasibility (no pretending)
At preparation time the runner computes, for each event, the earliest completion on an otherwise idle link given the contact plan (after outages). It marks `feasible_by_contact_plan`, `infeasible_no_contact_before_deadline` or `infeasible_capacity_before_deadline`. Counts are reported in every run manifest. An infeasible event is still delivered (late) and counted as an SLA miss; nothing is hidden.

### 6.5 Starvation prevention and tie-breaking (Orbital Edge policy v0.1)
`effective_level = min(level, max(floor_level, level − min(max_promotion, ⌊wait / aging_step⌋)))` with `aging_step = 1800 s`, `max_promotion = 2`, `floor_level = 2`: aged events can rise to level 2 but **never overtake level 1**, and aging never demotes. Within an effective level: deadline-meetable entries first (an entry is "unmeetable" if `now + remaining_bytes·8/rate > deadline`), then earliest deadline, then `available_at`, then `event_id`. Every policy breaks ties by `(available_at, event_id)`, making each a total order.

## 7. Mission Replay Simulator (summary — normative text in `design/05_SIMULATOR_DESIGN.md`)

| Condition | v0.1 | Notes |
|---|---|---|
| Event arrivals | ✔ | Simulated availability = observation + `availability_offset_s` (CONTROLLED_ASSUMPTION) |
| Contact windows | ✔ | Non-overlapping `[start, end)` with constant rate (SABR-style abstraction, no claim of compatibility) |
| Transmission capacity | ✔ | `duration = ⌈bytes·8000/rate⌉ ms` |
| Payload serialization size | ✔ | Canonical JSON of the Event Object + identical inline evidence bytes + per-message overhead |
| Queue congestion | ✔ | Backlog sampled at every decision |
| Partial transmissions | ✔ | `resume` (default) or `restart` at window end |
| Link interruptions | ✔ | Scripted outages split windows |
| Retries | ✔ | Per-attempt failure probability, common random numbers, bounded attempts |
| Deadline misses | ✔ | `deliver_late` (default) or `drop` |
| Failed delivery | ✔ | Attempts exhausted → `failed` |
| Workflow acknowledgment | ✔ | Ground processing delay, webhook attempts with backoff, ack delay |
| Elevation-dependent rate, multiple stations, probabilistic contacts, fit-check mode, ack-latency reliability classes, multi-source fusion | ✘ | Future enhancements (`design/08`) |

Determinism: integer-millisecond clock; no wall clock; hash-based (seed, event, attempt) draws; seeded workload generator; identical inputs → byte-identical outputs (tested).

## 8. Experiments, metrics and acceptance

* Experiment matrix S01–S10: `02_EXPERIMENT_VALIDATION_MATRIX.md`.
* Metrics with formulas: `05_METRICS_DEFINITION.md`. Wildfire precision/recall is **not** a KPI.
* Acceptance criteria: `06_ACCEPTANCE_CRITERIA.md`. Acceptance is about *validity of the evidence* (fairness, invariants, reproducibility, completeness), never "Orbital Edge must win".

## 9. Results of this round (v0.1 code, controlled parameters)

Results are generated by `python -m orbital_edge.cli run-all` into `reports/runs/<scenario>/<run_id>/comparison.md`; `reports/RESULTS_SUMMARY.md` summarizes them. They are simulated, controlled-parameter results and say nothing about any real mission.
