# Technical validation report — Orbital Edge PoC

> **Status:** final (2026-10-30, Issue #6). Filled at closeout from the release-candidate regression and confirmed on the merged commit `bbd4c67` (`main`; code identical to PR #53 head `7d1389e`): CI on `main`, a fresh GitHub clone, the manifest, the MVP happy path and the failure / recovery path. Numbers already committed in `reports/` are cited with their file; no number was entered from memory. AI-assisted; requires human review. **Owner review is required before any external use.**
>
> **Evidence statement.** Simulation parameters are CONTROLLED_ASSUMPTIONs. Simulator outputs are MEASURED_SIMULATION_RESULTs of a controlled simulation. Delivery timings are LOCAL_MEASUREMENTs over loopback HTTP on one machine. NASA FIRMS records are PUBLIC_DATA_REPLAY input. Nothing in this report is a mission, flight, onboard or TAS measurement, and no mission performance is stated.

## 1. Scope

| Item | Value |
|---|---|
| Purpose | Let a third-party technical team check the architecture, correctness, reproducibility and integration of the PoC under stated controlled assumptions |
| Non-purpose | Showing flight, onboard, mission or partner readiness of any kind (see §10) |
| Product position | Post-detection orchestration layer: Detection Result → Event Object → Priority / SLA → Delivery Orchestration → API / Dashboard → Operational Action. Detection AI, onboard software, ground stations and protocols are out of scope |
| Repository state under test | commit `bbd4c67` on `main` (#52 `a7caac2`, #53 `4abee9e`, #54 `bbd4c67` merged; suggested tag `v0.1.0-rc1`, see `RELEASE_NOTES_RC.md`; not created) |
| Reproducibility manifest | merged commit `bbd4c67`: sha256 `cbde1e0846da85febfc412122df25c279fae4abe80d8cd77de99d4d88ae76e9f` (published on Issue #6; not committed, per `REPRODUCIBILITY_MANIFEST.md`) |
| Date of the final run | 2026-10-30 (pre-merge runs 2026-10-28) |
| Related registers | [`CLAIMS_REGISTER.md`](CLAIMS_REGISTER.md), [`LIMITATIONS_REGISTER.md`](LIMITATIONS_REGISTER.md), [`TAS_INPUT_REQUIREMENTS.md`](TAS_INPUT_REQUIREMENTS.md), [`FAILURE_RECOVERY_MATRIX.md`](FAILURE_RECOVERY_MATRIX.md), [`VALIDATION_MATRIX.md`](VALIDATION_MATRIX.md), [`RC_CHECKLIST.md`](RC_CHECKLIST.md) |

## 2. System under test

Architecture and data flow: [`design/14_ARCHITECTURE_AND_DATA_FLOW.md`](../design/14_ARCHITECTURE_AND_DATA_FLOW.md).

| Component | Code | Design | Plane / time basis |
|---|---|---|---|
| Event Object contract v0.1.0, lifecycle, canonical JSON | `poc/src/orbital_edge/events/` | `spec/03_EVENT_OBJECT_CONTRACT.md` | shared contract |
| Ingest (FIRMS CSV adapter, seeded synthetic generator) | `poc/src/orbital_edge/ingest/` | `design/02` | `source` timestamps |
| Priority / SLA rules, scheduling policies (v0.1 + baselines + ablations) | `poc/src/orbital_edge/policies/` | `spec/04`, `design/10` | simulated |
| Deterministic mission-replay simulator, runner, invariants, metrics | `poc/src/orbital_edge/simulator/`, `experiments/` | `design/05`, `spec/05` | simulated |
| Bridge: space-hop projection, ground-start ordering check, `e2e-timeline/1.0` | `poc/src/orbital_edge/bridge/` | `design/11` §2, `design/12` | simulated → ordering only → wall clock |
| Event Delivery Service (outbox, signed webhooks, retry, idempotency, audit, ack) | `poc/src/orbital_edge/delivery/` | `design/09` | wall clock (loopback) |
| Background dispatcher, delivery metrics | `delivery/dispatcher.py`, `delivery/metrics.py` | `design/09` §9 | wall clock |
| Per-endpoint circuit breaker (opt-in) | `delivery/breaker.py`, `delivery/service.py` | `design/11` §3.2 | wall clock |
| Operator redrive | `delivery/service.py` (`redrive`), `delivery/store.py` (`delivery_redrives`), API / CLI | `design/09` §11 | wall clock |
| API (FastAPI) | `poc/src/orbital_edge/api/app.py` | `design/04` | — |
| Read-only offline dashboard | `poc/src/orbital_edge/dashboard/` | `design/13` | reads artefacts only |

Environment of the final run: Windows 11 Pro (local workstation), Python 3.13.16, venv from `poc/requirements-lock.txt`, dependency versions from `poc/requirements-lock.txt` (recorded in the manifest). CI: Python 3.11 smoke and Python 3.13 full suite on `ubuntu-24.04` (`.github/workflows/ci.yml`); Windows PowerShell 5.1 tooling tests (`.github/workflows/agent-workflow.yml`).

## 3. Evidence classes

Definitions are in [`CLAIMS_REGISTER.md`](CLAIMS_REGISTER.md#evidence-classes). Summary:

| Class | Used for in this report |
|---|---|
| CONTROLLED_ASSUMPTION | Contact plans, link capacities, loads, SLA targets, retry and breaker parameters, tolerances |
| MEASURED_SIMULATION_RESULT | Every simulator metric (S01–S10, Phase 5 sweep, Phase 7 scheduler evaluation), the space section of `e2e-timeline/1.0` |
| LOCAL_MEASUREMENT | Delivery-service behaviour and timings over loopback HTTP against the local mock receiver; the ground section of `e2e-timeline/1.0`; test results |
| PUBLIC_DATA_REPLAY | NASA FIRMS NOAA-20 VIIRS NRT snapshot (S10, delivery demo), replayed as input |
| TAS_INPUT_REQUIRED | Every mission parameter; see [`TAS_INPUT_REQUIREMENTS.md`](TAS_INPUT_REQUIREMENTS.md). None obtained |

Rule: every number in §5–§7 carries one of these labels. A number without a label must not be reused.

## 4. Method

| Aspect | Method | Reference |
|---|---|---|
| Fair comparison | Every policy in a (scenario, seed) gets an identical workload, contact plan, payload sizes, failure fate and seed; the input fingerprint is recorded and re-checked before each policy run | `spec/04_BASELINE_DEFINITION.md`, `spec/06` AC-F1–F4 |
| Invariants | I1–I6 (conservation, capacity, causality, delivered bytes, attempt bound, no early start), I7 FIFO order where applicable | `experiments/invariants.py`, `spec/06` AC-I1 |
| Determinism | Integer-ms simulated clock, no wall clock and no global RNG in the simulator; repeat runs and byte-identical outputs; golden snapshots S01 / S02 | `spec/06` AC-R1, AC-R2; `poc/tests/golden/` |
| Metrics | Formulas, populations, censoring and the "empty population → null" rule | `spec/05_METRICS_DEFINITION.md` |
| Generated reports only | Reports are written by `poc/tools/summarize_runs.py`, `poc/tools/phase5_reports.py`, `poc/tools/phase7_reports.py`; no hand-entered results | `CLAUDE.md` constraint 3 |
| Delivery behaviour | Real HTTP over loopback to the uvicorn mock receiver with scripted behaviours (`ok`, `fail:<n>:<status>`, `always:<status>`, `slow:<s>`, `gone`, `retry_after:<n>:<s>`); `ManualClock` where timing matters | `design/09` §2 |
| Time bases | Space hop `simulated`, ground hop `wall_clock`; durations only inside one basis; the only cross-basis rule is ordering | `design/12` §2 |
| Contract stability | Committed JSON Schemas equal the code-generated schemas (drift test); Event Object stays v0.1.0 | `test_schemas_and_api.py::test_committed_schema_matches_code` |
| Adverse results | Reported, not filtered; acceptance judges evidence validity, not whether Orbital Edge "wins" | `spec/06` preamble, `design/13` adverse-findings view |

Regeneration commands: [`demo/DEMO_RUNBOOK.md`](../demo/DEMO_RUNBOOK.md) §2 and `CLAUDE.md` "Running".

## 5. Results per capability

### 5.1 Scheduler and simulator (Level 1 scenarios S01–S10)

| Result | Value | Class | Source |
|---|---|---|---|
| S02 overall SLA-met rate: Orbital Edge v0.1 / Priority-only / FIFO | 0.386 / 0.135 / 0.078 | MEASURED_SIMULATION_RESULT | `reports/RESULTS_SUMMARY.md` §S02; `reports/PHASE5_VALIDATION_REPORT.md` §1 |
| S02 level-2 deadlines met: Orbital Edge v0.1 / Priority-only (adverse) | 64/190 / 138/190 | MEASURED_SIMULATION_RESULT | `reports/PHASE5_VALIDATION_REPORT.md` §3 |
| S02 critical p95 queue wait: Orbital Edge / Priority-only / FIFO | 4,939 s / 4,918 s / 106,065 s | MEASURED_SIMULATION_RESULT | `reports/PHASE5_VALIDATION_REPORT.md` §1 |
| S02 wasted bytes: Orbital Edge / Priority-only (adverse) | 189,335 / 14,148 | MEASURED_SIMULATION_RESULT | `reports/PHASE5_VALIDATION_REPORT.md` §2 |
| S02 offered load vs offered link capacity | 3.37 × (severe overload) | CONTROLLED_ASSUMPTION | `reports/PHASE5_VALIDATION_REPORT.md` §2 |
| Invariants hold for every scenario and policy | pass (1 test, RC run) | LOCAL_MEASUREMENT (test) | `test_experiments.py::test_all_invariants_pass_for_every_scenario_and_policy` |
| Golden snapshots S01 / S02 unchanged | pass (2 tests, RC run) | LOCAL_MEASUREMENT (test) | `test_phase5.py::test_golden_key_metrics` |
| S09 repeat runs identical; written outputs byte-identical | pass (2 tests, RC run) | LOCAL_MEASUREMENT (test) | `test_experiments.py::test_s09_repeat_runs_identical`, `::test_written_outputs_are_byte_identical` |
| S10: FIRMS rows ingested into valid Event Objects, adapter errors | 7,585 rows, 0 adapter errors (committed); RC run: `run S10_public_dataset_replay` exit 0 (rehearsal C3), provenance and snapshot-hash tests pass | PUBLIC_DATA_REPLAY | `spec/06` AC-D1; `reports/runs/S10_public_dataset_replay/` |
| Scheduler v0.2 evaluation | 7,599 policy runs; no candidate passed all pre-declared guardrails; v0.1 remains the reference | MEASURED_SIMULATION_RESULT | `reports/PHASE7_SCHEDULER_V02.md`; owner decision #24 |

### 5.2 Phase 5 sensitivity sweep

| Result | Value | Class | Source |
|---|---|---|---|
| Design | 21 cells × 10 paired seeds + 2 anchors = 212 workloads × 8 policies = 1,696 policy runs | CONTROLLED_ASSUMPTION (design) | `reports/PHASE5_VALIDATION_REPORT.md`; `DEVELOPMENT_STATUS.md` Phase 5 summary |
| Credibility checks | invariants 1,696 / 1,696; 184 / 184 deterministic replays identical | MEASURED_SIMULATION_RESULT | `DEVELOPMENT_STATUS.md` Phase 5 summary; `reports/phase5/sweep_manifest.json` |
| Better than Priority-only | 5 cells (incl. `A02_S10_public_replay`) | MEASURED_SIMULATION_RESULT | `reports/PHASE5_SCHEDULER_COMPARISON.md` §5 |
| Equal | 8 cells | MEASURED_SIMULATION_RESULT | same |
| Trade-off, level 2 worse (adverse) | 7 cells | MEASURED_SIMULATION_RESULT | same |
| Trade-off, level 3 worse (adverse) | 1 cell | MEASURED_SIMULATION_RESULT | same |
| Worse overall (adverse) | `O_sla_tight` | MEASURED_SIMULATION_RESULT | same |
| Mixed / inconclusive | 1 cell | MEASURED_SIMULATION_RESULT | same |
| Sweep re-run on the RC commit reproduces `results_long.csv` / `paired_comparisons.csv` byte-identically | identical (`results_long.csv`, `paired_comparisons.csv` byte-identical to `reports/phase5/`) | LOCAL_MEASUREMENT | `cli sweep --out <tmp>` on `7d1389e`, `cmp` against `reports/phase5/`; `test_phase5.py::test_mini_sweep_is_reproducible_and_credible` pass |

### 5.3 Event Delivery Service (ground hop, loopback)

| Result | Value | Class | Source |
|---|---|---|---|
| Signed CloudEvents to loopback endpoints; non-loopback URLs refused | pass (5 tests, RC run) | LOCAL_MEASUREMENT (test) | `test_delivery.py::test_happy_path_real_http_cloudevent`, `::test_non_loopback_endpoints_are_refused` |
| Phase 6 delivery demo (59 FIRMS rows of the Italy subset, 3 scripted 503) | committed: 59 delivered, 59 acknowledged, 62 attempts, audit chain valid; RC run: `delivery-demo` exit 0 (rehearsal A5, C4) | LOCAL_MEASUREMENT on PUBLIC_DATA_REPLAY input | `reports/phase6/delivery_demo.json` |
| Background dispatcher: no loss, no duplicate across stop / restart | pass (1 test, RC run) | LOCAL_MEASUREMENT (test) | `test_dispatcher.py::test_stop_and_restart_loses_nothing_and_duplicates_nothing` |
| Store concurrency (API reads during dispatch) | pass (3 tests, RC run) | LOCAL_MEASUREMENT (test) | `test_store_concurrency.py` |
| Audit chain verification (tamper and deletion detected) | pass (1 test, RC run) | LOCAL_MEASUREMENT (test) | `test_delivery.py::test_audit_chain_detects_tampering_and_deletion` |
| Local loopback timings, S01 replay (n = 150; same-basis wall-clock differences only) | enqueue → workflow entry p50 0.439 s, p95 0.706 s, max 0.743 s; workflow entry → ack p50 0.380 s, p95 0.733 s, max 0.797 s (the ack is issued by the replay script right after workflow entry, not by an operator) | LOCAL_MEASUREMENT (one machine, loopback; not network or mission latency) | `reports/e2e/S01/timeline.json` (`ground.enqueue_to_workflow_s`, `ground.workflow_to_ack_s`) |

### 5.4 Circuit breaker (opt-in)

| Result | Value | Class | Source |
|---|---|---|---|
| Opens at threshold; due rows deferred without attempts | pass (1 test, RC run) | LOCAL_MEASUREMENT (test) | `test_breaker_dispatch.py::test_threshold_opens_and_due_rows_are_deferred_without_attempts` |
| Deferral keeps the retry budget; probe success closes | pass (1 test, RC run) | LOCAL_MEASUREMENT (test) | `::test_deferral_keeps_the_retry_budget_and_probe_success_closes` |
| Exactly one half-open probe; failed probe reopens with capped backoff | pass (1 test, RC run) | LOCAL_MEASUREMENT (test) | `::test_half_open_allows_exactly_one_probe_and_a_failed_probe_reopens_with_capped_backoff` |
| No head-of-line blocking across endpoints | pass (1 test, RC run) | LOCAL_MEASUREMENT (test) | `::test_open_endpoint_does_not_block_another_endpoint` |
| Open state survives restart | pass (1 test, RC run) | LOCAL_MEASUREMENT (test) | `::test_open_state_survives_restart` |
| Disabled breaker keeps Phase 6 behaviour | pass (1 test, RC run) | LOCAL_MEASUREMENT (test) | `::test_disabled_breaker_keeps_phase6_behaviour` |
| State machine unit tests | pass (20 tests, RC run) | LOCAL_MEASUREMENT (test) | `test_breaker.py` |

### 5.5 Redrive (operator recovery)

| Result | Value | Class | Source |
|---|---|---|---|
| Redrive of a `failed` / `dead_letter` delivery keeps `delivery_id` and frozen payload; Event Object never reopened | pass (3 tests, RC run) | LOCAL_MEASUREMENT (test) | `test_redrive.py::test_failed_delivery_redrives_to_delivered_and_event_stays_failed`, `::test_status_rules`, `::test_each_redrive_grants_max_attempts_more` |
| Exactly one workflow item at the receiver after a lost-response redrive | pass (1 test, RC run) | LOCAL_MEASUREMENT (test) | `test_redrive.py::test_lost_response_is_applied_once_by_the_receiver` |
| Duplicate redrive request is idempotent; audited once; survives restart | pass (4 tests, RC run) | LOCAL_MEASUREMENT (test) | `test_redrive.py::test_same_redrive_id_is_idempotent`, `::test_derived_redrive_id_deduplicates_a_double_submit`, `::test_restart_after_redrive_request`, `::test_api_and_cli` |

### 5.6 Bridge and end-to-end replay

| Result | Value | Class | Source |
|---|---|---|---|
| Space-hop projection: delivered records → legal `queued → transmitting → delivered` (basis `simulated`); not-downlinked → none | pass (10 tests, RC run) | MEASURED_SIMULATION_RESULT (test) | `test_bridge_space_hop.py` |
| S10: projected events = simulator `delivered` records | pass (1 test, RC run) | MEASURED_SIMULATION_RESULT on PUBLIC_DATA_REPLAY input | `test_bridge_space_hop.py::test_s10_firms_replay_projects_one_event_per_delivered_record` |
| Ground-start ordering refused without a cross-basis metric | pass (1 test, RC run) | LOCAL_MEASUREMENT (test) | `test_bridge_space_hop.py::test_ground_start_ordering_is_validated_without_a_cross_basis_metric` |
| `enqueue_event`: every simulated-delivered event appears exactly once in the delivery service | pass (14 tests, RC run) | LOCAL_MEASUREMENT | `test_bridge_enqueue.py` (14 tests) |
| `e2e-replay` CLI re-run does not duplicate deliveries | pass (2 tests, RC run) | LOCAL_MEASUREMENT | `test_e2e_replay.py::test_rerun_on_the_same_store_does_not_duplicate_deliveries`, `test_bridge_enqueue.py::test_re_enqueue_is_idempotent_and_never_rolls_back` |
| Final e2e replays (seed 20261014, policy `orbital_edge`) | S01: 150 records → 150 acknowledged. S10: 7,585 records → 6,846 downlinked, delivered and acknowledged; 739 not downlinked. S02 failure / recovery (duty-officer always 503, archive 410, breaker, recover): 1,500 records → 881 downlinked, 982 deliveries all delivered after recovery, 209 redrives, 672 acknowledged, 209 events `failed` (never reopened), 619 not downlinked. Audit chain valid in all three; S01 and S10 space-section hashes reproduced in the rehearsal (A4, C5) | MEASURED_SIMULATION_RESULT (space) + LOCAL_MEASUREMENT (ground) + PUBLIC_DATA_REPLAY (S10 input) | `reports/e2e/*/manifest.json`, `summary.md` |

### 5.7 Timeline export (`e2e-timeline/1.0`)

| Result | Value | Class | Source |
|---|---|---|---|
| Contract, builder, validator, CSV and committed JSON Schema | pass (13 tests, RC run) | LOCAL_MEASUREMENT (test) | `test_e2e_timeline.py`; `poc/schemas/e2e_timeline.v1.0.schema.json`; `design/12` |
| Space section byte-identical across runs | pass (1 test, RC run) | MEASURED_SIMULATION_RESULT (test) | `test_e2e_timeline.py::test_build_is_deterministic_for_the_space_section` |
| No cross-basis duration field; validator rejects one | pass (5 tests, RC run) | LOCAL_MEASUREMENT (test) | `test_e2e_timeline.py::test_validation_rejects_contract_violations` |
| Final timeline export JSON / CSV: file, sha256, event count | `reports/e2e/S01/timeline.json` sha256 `b29d2876a8672df3d7d63728790806869c2fa3bb08cad90165efaed95ae632bf`, `timeline.csv` sha256 `aac0f287008109405ab8f8b1d74e3514659b90d4c2523e11f3dc18a97d939c8b`, 150 events; both equal `outputs` in the manifest (tested) | MEASURED_SIMULATION_RESULT + LOCAL_MEASUREMENT | `reports/e2e/S01/manifest.json` (`outputs`) |

### 5.8 Dashboard (read-only, offline)

| Result | Value | Class | Source |
|---|---|---|---|
| S02 run table equals the committed `comparison.md`, cell by cell | pass (1 test, RC run) | LOCAL_MEASUREMENT (test) | `test_dashboard.py::test_run_table_equals_the_generated_comparison_report` |
| Sweep cells and adverse findings equal `paired_comparisons.json` | pass (1 test, RC run) | LOCAL_MEASUREMENT (test) | `test_dashboard.py::test_sweep_cells_and_adverse_findings_equal_paired_comparisons` |
| Disclaimer and evidence labels on every view; page offline and static | pass (2 tests, RC run) | LOCAL_MEASUREMENT (test) | `test_dashboard.py::test_disclaimer_and_evidence_labels_on_every_view`, `::test_page_is_offline_and_static` |
| Event Queue / Event Detail views from the timeline (`--timeline`) | pass (18 tests, RC run) | LOCAL_MEASUREMENT (test) | `test_dashboard_timeline.py`; `test_e2e_replay.py::test_dashboard_renders_the_committed_s01_replay_consistently` |

## 6. Failure-injection results (ground hop, loopback)

Behaviour design and test mapping: [`FAILURE_RECOVERY_MATRIX.md`](FAILURE_RECOVERY_MATRIX.md). This table records the **final-run results** only. All rows are LOCAL_MEASUREMENT against the local mock receiver.

| # | Case | Injection | Expected behaviour | Test / command | Result | Audit valid |
|---|---|---|---|---|---|---|
| F-01 | HTTP 503 | `fail:<n>:503` | retry with backoff, identical payload, then delivered | `test_delivery.py::test_retry_with_backoff_then_success_and_identical_payload` | pass (1 test, RC run) | not asserted by this test |
| F-02 | HTTP 429 + Retry-After | `retry_after:<n>:<s>` | next attempt not before Retry-After (capped) | `test_delivery.py::test_retry_after_is_honoured` | pass (1 test, RC run) | not asserted by this test |
| F-03 | HTTP 410 Gone | `gone` | dead letter, no further attempts | `test_delivery.py::test_410_gone_dead_letters` | pass (1 test, RC run) | not asserted by this test |
| F-04 | HTTP 400 | `always:400` | permanent failure, no retry | `test_delivery.py::test_non_retryable_4xx_fails_immediately` | pass (1 test, RC run) | not asserted by this test |
| F-05 | Timeout | `slow:<s>` beyond the endpoint timeout | retryable `timeout` | `test_delivery.py::test_timeout_is_retryable` | pass (1 test, RC run) | not asserted by this test |
| F-06 | Connection refused | no listener on the port | retryable `connection_error` | `test_delivery.py::test_connection_error_is_retryable` | pass (1 test, RC run) | not asserted by this test |
| F-07 | Lost response | receiver accepted, sender saw an error | resend with same `webhook-id`; receiver `duplicate: true`; one workflow item | `test_delivery.py::test_receiver_deduplicates_redelivery_after_lost_response` | pass (1 test, RC run) | not asserted by this test |
| F-08 | Persistent outage | `always:503`, breaker enabled | breaker opens; deferrals without attempts | `test_breaker_dispatch.py::test_threshold_opens_and_due_rows_are_deferred_without_attempts` | pass (1 test, RC run) | valid (asserted in test) |
| F-09 | Breaker recovery | endpoint returns 2xx after cool-down | one half-open probe, closes, deferred rows in priority order | `test_breaker_dispatch.py::test_deferral_keeps_the_retry_budget_and_probe_success_closes` | pass (1 test, RC run) | valid (asserted in test) |
| F-10 | Redrive | operator redrive of `failed` / `dead_letter` | same `delivery_id`, frozen payload, new budget, event not reopened | `test_redrive.py::test_failed_delivery_redrives_to_delivered_and_event_stays_failed`, `::test_status_rules`, `::test_each_redrive_grants_max_attempts_more`; `e2e-replay S02 --recover` (`reports/e2e/failure_recovery/S02`) | pass (3 tests, RC run) | valid (asserted in test) |
| F-11 | Duplicate replay | re-run the bridge / re-enqueue / repeat ack / repeat redrive | no duplicate delivery rows; idempotent ack and redrive | `test_delivery.py::test_enqueue_idempotent_and_duplicate_ingest_rejected`, `::test_ack_rules_and_idempotency`; `test_bridge_enqueue.py::test_re_enqueue_is_idempotent_and_never_rolls_back`; `test_redrive.py::test_same_redrive_id_is_idempotent`; `test_e2e_replay.py::test_rerun_on_the_same_store_does_not_duplicate_deliveries` | pass (5 tests, RC run) | valid (asserted in test) |
| F-12 | Restart | stop / restart the dispatcher; `in_flight` rows at start; breaker open at restart | nothing lost, nothing duplicated; breaker still open | `test_dispatcher.py::test_stop_and_restart_loses_nothing_and_duplicates_nothing`, `::test_in_flight_rows_are_recovered_on_start`, `test_breaker_dispatch.py::test_open_state_survives_restart` | pass (3 tests, RC run) | valid (asserted in test) |

## 7. Test and CI summary

| Run | Command | Result |
|---|---|---|
| Full suite, local | `cd poc && python -m pytest -q` | 348 passed, 0 failed, 0 skipped, 1 warning (Starlette TestClient deprecation, Q-10); Windows 11 Pro (local workstation), Python 3.13.16, venv from `poc/requirements-lock.txt`; `7d1389e` |
| CI smoke, Python 3.11 | `.github/workflows/ci.yml` job `smoke` | success on `30872f7` (run 40647958088), on PR #53 and on every merged PR; merged-commit confirmation: `RC_CHECKLIST.md` post-merge step 1 |
| CI full, Python 3.13 | `.github/workflows/ci.yml` job `full` | success on `30872f7` (run 40647958088), on PR #53 and on every merged PR; merged-commit confirmation: post-merge step 1 |
| PowerShell tooling tests | `.github/workflows/agent-workflow.yml`; local `tools/tests/Test-AgentWorker.ps1` | local on `30872f7`: 61 passed, 0 failed; CI Windows job success on `30872f7` (run 40647963840) |
| Schema drift | `test_schemas_and_api.py::test_committed_schema_matches_code`, `test_e2e_timeline.py::test_committed_json_schema_matches_code` | pass (6 tests, RC run) |
| Reproducibility manifest | `python tools/build_repro_manifest.py --out <file>`; `poc/tests/test_repro_manifest.py` | generator tests pass; record for `7d1389e` valid against the schema, `dirty: false`, sha256 `f3b7f81ad1c99298ba310faf2d0eecd4a065a905ab2708a2c63482da88003ce3` |
| Fresh clone | `RC_CHECKLIST.md` post-merge steps 2–4 run against `30872f7` | fresh clone from GitHub at `30872f7`: install from `requirements-lock.txt` OK, pytest 348 passed, schema drift 0, S01 150 / 150 acknowledged, S10 6,846 delivered / 739 not downlinked, S02 982 / 982 delivered after recovery with 209 redrives, audit valid, all three space hashes equal the committed manifests, dashboard 150 events, tree clean afterwards |

## 8. Adverse findings

Reported as found, not filtered (MEASURED_SIMULATION_RESULT, controlled conditions only):
- Orbital Edge v0.1 lowers level-2 SLA-met under overload (S02: 64/190 vs 138/190 for Priority-only), and in 7 sweep cells.
- Level 3 is worse in 1 sweep cell; `O_sla_tight` is worse overall.
- Orbital Edge abandons partially sent messages that become unmeetable: S02 wasted bytes 189,335 vs 14,148 (Priority-only).
- No scheduler v0.2 candidate passed all pre-declared guardrails; v0.1 itself fails the level-2-vs-Priority-only guardrail.
- Final run (LOCAL_MEASUREMENT / MEASURED_SIMULATION_RESULT): no new adverse finding. Two behaviours to read correctly: in the S02 failure / recovery replay 209 events stay `failed` at Event Object level although their deliveries were redriven and delivered (by design, D3 = A, L-37); and attempt and breaker-deferral counts of failure runs depend on wall-clock timing and differ between runs (observed 97–300 deferrals across runs with identical inputs), while space-section hashes, delivery, redrive and ack counts are stable.

Sources: `reports/PHASE5_VALIDATION_REPORT.md`, `reports/PHASE5_SCHEDULER_COMPARISON.md` §5, `reports/PHASE7_SCHEDULER_V02.md`. The dashboard shows the same rows in its "Adverse findings" view (`design/13`).

## 9. Limitations

All limitations are kept in one place: [`LIMITATIONS_REGISTER.md`](LIMITATIONS_REGISTER.md) (L-01 … L-51). The ones that most constrain the reading of this report:
- L-01 / L-11: every mission parameter is a CONTROLLED_ASSUMPTION; no partner mission data exists.
- L-20 / L-21: one public dataset; S10 has no level-1 events.
- L-30: delivery timings are local loopback measurements.
- L-40: the simulated space hop and the wall-clock ground hop are separate clocks; there is no end-to-end latency.
- Inputs still needed for representative validation: [`TAS_INPUT_REQUIREMENTS.md`](TAS_INPUT_REQUIREMENTS.md) (T-01 … T-12, none obtained).

## 10. What is not claimed

This report does **not** claim, and no number in it may be read as:
- any flight, onboard or mission validation; nothing has run on flight hardware or in orbit;
- any validation or testing by Thales Alenia Space or another mission partner; no partner data was used;
- satellite or mission latency, or any mission SLA;
- operational or production readiness of the software;
- detection-to-workflow or other end-to-end latency (no cross-basis metric exists by design);
- exactly-once transport (delivery is at-least-once with receiver de-duplication);
- novelty of prioritised event delivery (it exists elsewhere, for example OroraTech for wildfire).

NASA FIRMS data is public-data replay input, not spacecraft output. Delivery is loopback-only. Safe and forbidden wording per claim: [`CLAIMS_REGISTER.md`](CLAIMS_REGISTER.md).

## 11. Conclusion

Under the stated controlled assumptions, on the merged commit `bbd4c67` (and on the pre-merge stack with identical code), every test-backed requirement in [`VALIDATION_MATRIX.md`](VALIDATION_MATRIX.md) passed (348 / 348 tests), the twelve failure-injection cases of §6 behaved as designed, the end-to-end replays S01, S10 and S02 failure / recovery completed with valid audit chains and reproducible simulated sections, and the demo modes A, B and C were rehearsed without deviation. CI on the merged commit, a fresh GitHub clone (348 passed; S01, S10 and S02 failure / recovery reproduced with valid audit chains), the manifest `cbde1e0846da85febfc412122df25c279fae4abe80d8cd77de99d4d88ae76e9f` and the owner review are recorded; [`RC_CHECKLIST.md`](RC_CHECKLIST.md) is 23 / 23. This supports **LOCAL POC COMPLETE** as defined there (a local proof of concept under controlled assumptions). It shows nothing about mission performance, flight, partner systems or real networks (§10).

## 12. Review record

| Review | By | Date | Result |
|---|---|---|---|
| Technical self-review | Claude Code (AI-assisted, not independent) | 2026-10-28 / 2026-10-30 | completed; root causes fixed during closeout: CRLF output vs manifest hashes, a persistent outage behind an open breaker cannot drain (`--recover` outage window), stale docs; merged-commit confirmation 2026-10-30 |
| Owner review (required before any external use) | project owner (conditional approval in Issue #51) | 2026-10-30 | RC-23 recorded on Issue #6 under that approval, after RC-01 … RC-22 were satisfied on the merged commit. External sharing of the materials still needs the owner's review |
