# Validation matrix — Orbital Edge PoC

> **Status:** skeleton (Issue #6). One row per requirement or acceptance criterion, from Issues #3, #4, #5, #6 and `spec/06_ACCEPTANCE_CRITERIA.md`. Test names and PRs that exist on `main` are filled in. CI and status cells that depend on the final release-candidate run are `TBD_FROM_FINAL_RUN`. Work that has not been merged is marked `PENDING (slice …)`. AI-assisted; requires human review.
>
> Evidence classes: see [`CLAIMS_REGISTER.md`](CLAIMS_REGISTER.md#evidence-classes). Results: [`TECHNICAL_VALIDATION_REPORT.md`](TECHNICAL_VALIDATION_REPORT.md). Limits: [`LIMITATIONS_REGISTER.md`](LIMITATIONS_REGISTER.md).
>
> Column **CI** = result of the CI run on the release-candidate commit. Column **Status** = `met` / `not met` / `pending`, recorded only from the final run.

Test paths are relative to `poc/tests/`.

## A. `spec/06` §1 — evidence validity (per scenario run)

| ID | Requirement | Test(s) | PR | CI | Evidence class | Evidence file | Status |
|---|---|---|---|---|---|---|---|
| AC-F1 | Identical workload for all policies | `test_experiments.py::test_inputs_identical_across_policies` | initial import (`6ce79ff`) | `TBD_FROM_FINAL_RUN` | MEASURED_SIMULATION_RESULT | `reports/runs/*/*/manifest.json` (fingerprints) | `TBD_FROM_FINAL_RUN` |
| AC-F2 | Identical contact plan, outages and offered capacity | `test_experiments.py::test_fifo_and_others_use_same_capacity` | initial import | `TBD_FROM_FINAL_RUN` | MEASURED_SIMULATION_RESULT | `reports/runs/*/*/metrics.json` | `TBD_FROM_FINAL_RUN` |
| AC-F3 | Identical payload sizes | `test_experiments.py::test_payload_size_does_not_depend_on_policy` | initial import | `TBD_FROM_FINAL_RUN` | MEASURED_SIMULATION_RESULT | `reports/runs/*/*/metrics.json` | `TBD_FROM_FINAL_RUN` |
| AC-F4 | Identical failure fate per (event, attempt) | `test_experiments.py::test_inputs_identical_across_policies` (common random numbers) | initial import | `TBD_FROM_FINAL_RUN` | MEASURED_SIMULATION_RESULT | `reports/runs/*/*/manifest.json` | `TBD_FROM_FINAL_RUN` |
| AC-I1 | Invariants I1–I6 (I7 where applicable) for every policy | `test_experiments.py::test_all_invariants_pass_for_every_scenario_and_policy` | initial import | `TBD_FROM_FINAL_RUN` | MEASURED_SIMULATION_RESULT | `reports/runs/*/*/metrics.json` | `TBD_FROM_FINAL_RUN` |
| AC-R1 | Same scenario + seed → identical records | `test_experiments.py::test_s09_repeat_runs_identical` | initial import | `TBD_FROM_FINAL_RUN` | MEASURED_SIMULATION_RESULT | `reports/runs/S09_reproducibility/` | `TBD_FROM_FINAL_RUN` |
| AC-R2 | Independent runs write byte-identical files | `test_experiments.py::test_written_outputs_are_byte_identical` | initial import | `TBD_FROM_FINAL_RUN` | MEASURED_SIMULATION_RESULT | — (test) | `TBD_FROM_FINAL_RUN` |
| AC-M1 | Every metric reported for every policy, incl. adverse | `test_experiments.py::test_every_scenario_compares_all_required_baselines`; `test_dashboard.py::test_sweep_cells_and_adverse_findings_equal_paired_comparisons` | initial import; #46 | `TBD_FROM_FINAL_RUN` | MEASURED_SIMULATION_RESULT | `reports/runs/*/*/comparison.md`, `reports/phase5/paired_comparisons.json` | `TBD_FROM_FINAL_RUN` |
| AC-S1 | SLA-infeasible events identified, never reported as met | `test_experiments.py::test_sla_infeasibility_is_reported`; `test_phase5.py::test_feasible_only_population_and_miss_breakdown` | initial import | `TBD_FROM_FINAL_RUN` | MEASURED_SIMULATION_RESULT | `reports/runs/*/*/manifest.json` | `TBD_FROM_FINAL_RUN` |
| AC-W1 | Every delivered event ends acknowledged or failed | `test_experiments.py::test_s07_webhook_failures_reported_not_hidden` | initial import | `TBD_FROM_FINAL_RUN` | MEASURED_SIMULATION_RESULT | `reports/runs/S07_workflow_handoff/` | `TBD_FROM_FINAL_RUN` |
| AC-L1 | Valid lifecycle transitions; completeness 1.0 in replay | `test_event_object.py`; `test_bridge_space_hop.py::test_s01_delivered_records_project_to_legal_simulated_space_hop` | initial import; #36 | `TBD_FROM_FINAL_RUN` | MEASURED_SIMULATION_RESULT | `reports/runs/*/*/metrics.json` | `TBD_FROM_FINAL_RUN` |
| AC-V1 | Invalid records rejected with exact reason codes | `test_experiments.py::test_s08_rejects_missing_provenance`; `test_schemas_and_api.py::test_ingest_rejects_missing_provenance` | initial import | `TBD_FROM_FINAL_RUN` | MEASURED_SIMULATION_RESULT | `reports/runs/S08_invalid_event_missing_provenance/` | `TBD_FROM_FINAL_RUN` |
| AC-P1 | Provenance completeness 1.0 for accepted events | `test_experiments.py::test_s10_uses_only_public_data_with_complete_provenance` | initial import | `TBD_FROM_FINAL_RUN` | PUBLIC_DATA_REPLAY | `reports/runs/S10_public_dataset_replay/` | `TBD_FROM_FINAL_RUN` |
| AC-D1 | Public data only from hash-verified snapshots | `test_public_data.py::test_files_match_recorded_hashes`, `::test_subset_derivation_records_parent_hash` | initial import | `TBD_FROM_FINAL_RUN` | PUBLIC_DATA_REPLAY | `poc/datasets/public/*/*.provenance.json` | `TBD_FROM_FINAL_RUN` |
| AC-T1 | Every run output carries `measurement: simulated`, `parameter_origin`, disclaimer | `test_experiments.py::test_level1_scenarios_are_labelled_controlled`, `::test_no_wall_clock_in_outputs` | initial import | `TBD_FROM_FINAL_RUN` | MEASURED_SIMULATION_RESULT | `reports/runs/*/*/manifest.json` | `TBD_FROM_FINAL_RUN` |

## B. `spec/06` §2 — PoC foundation

| ID | Requirement | Test(s) | PR | CI | Evidence class | Evidence file | Status |
|---|---|---|---|---|---|---|---|
| AC-PF1 | Installs and runs on Windows with a local venv, no cloud | manual install per `poc/README.md` | initial import | n/a | LOCAL_MEASUREMENT | `TBD_FROM_FINAL_RUN` (install log, redacted) | `TBD_FROM_FINAL_RUN` |
| AC-PF2 | Automated test suite passes | full `pytest` | — | `TBD_FROM_FINAL_RUN` | LOCAL_MEASUREMENT | CI JUnit artefacts `TBD_FROM_FINAL_RUN` | `TBD_FROM_FINAL_RUN` |
| AC-PF3 | Committed JSON Schemas equal code-generated schemas | `test_schemas_and_api.py::test_committed_schema_matches_code`; `test_e2e_timeline.py::test_committed_json_schema_matches_code` | initial import; #44 | `TBD_FROM_FINAL_RUN` | LOCAL_MEASUREMENT | `poc/schemas/*.json` | `TBD_FROM_FINAL_RUN` |
| AC-PF4 | API covers health, ingest, query, ack, scenarios, replay, results | `test_schemas_and_api.py::test_health`, `::test_ingest_query_workflow_ack_roundtrip`, `::test_scenarios_and_replay` | initial import | `TBD_FROM_FINAL_RUN` | LOCAL_MEASUREMENT | — (test) | `TBD_FROM_FINAL_RUN` |
| AC-PF5 | No hard-coded results; reports generated from runs | `test_dashboard.py::test_values_come_from_the_artefact_not_from_recomputation`; by construction | initial import; #46 | `TBD_FROM_FINAL_RUN` | MEASURED_SIMULATION_RESULT | `reports/` | `TBD_FROM_FINAL_RUN` |
| AC-PF6 | Level 2/3 runs refuse incomplete parameters | `test_experiments.py::test_mission_profiles_are_incomplete_and_not_runnable`, `::test_tas_template_has_no_values` | initial import | `TBD_FROM_FINAL_RUN` | TAS_INPUT_REQUIRED | `poc/scenarios/mission_profiles/L3_tas_template.json` | `TBD_FROM_FINAL_RUN` |

## C. Issue #3 — retry recovery and circuit breaker

| ID | Requirement | Test(s) | PR | CI | Evidence class | Evidence file | Status |
|---|---|---|---|---|---|---|---|
| R3-1 | Redrive delivers exactly once at the receiver even after a lost response | PENDING (slice 3.3); related: `test_delivery.py::test_receiver_deduplicates_redelivery_after_lost_response` | PENDING (slice 3.3) | `TBD_FROM_FINAL_RUN` | LOCAL_MEASUREMENT | `TBD_FROM_FINAL_RUN` | pending |
| R3-2 | Breaker opens after N consecutive failures, half-opens after cool-down, closes on success | `test_breaker.py`; `test_breaker_dispatch.py::test_threshold_opens_and_due_rows_are_deferred_without_attempts`, `::test_half_open_allows_exactly_one_probe_and_a_failed_probe_reopens_with_capped_backoff`, `::test_deferral_keeps_the_retry_budget_and_probe_success_closes` | #35, #43 | `TBD_FROM_FINAL_RUN` | LOCAL_MEASUREMENT | — (test) | `TBD_FROM_FINAL_RUN` |
| R3-3 | All transitions audited; `verify_audit()` valid | `test_breaker_dispatch.py::test_threshold_opens_and_due_rows_are_deferred_without_attempts`, `::test_deferral_keeps_the_retry_budget_and_probe_success_closes`, `::test_open_state_survives_restart` (each asserts `verify_audit()` valid); redrive audit PENDING (slice 3.3) | #43; PENDING (slice 3.3) | `TBD_FROM_FINAL_RUN` | LOCAL_MEASUREMENT | — (test) | `TBD_FROM_FINAL_RUN` |
| R3-4 | Semantics and limits documented in `design/09` | doc review | PENDING (slice 3.4) | n/a | — | `design/09_DELIVERY_SERVICE.md` | pending |
| R3-5 | Breaker unit tests; loopback integration tests; regression of existing delivery behaviour | `test_breaker.py`; `test_breaker_dispatch.py::test_disabled_breaker_keeps_phase6_behaviour`; `test_delivery.py`; `test_dispatcher.py` | #35, #43 | `TBD_FROM_FINAL_RUN` | LOCAL_MEASUREMENT | — (test) | `TBD_FROM_FINAL_RUN` |
| R3-6 | No head-of-line blocking; state survives restart | `test_breaker_dispatch.py::test_open_endpoint_does_not_block_another_endpoint`, `::test_open_state_survives_restart` | #43 | `TBD_FROM_FINAL_RUN` | LOCAL_MEASUREMENT | — (test) | `TBD_FROM_FINAL_RUN` |
| R3-7 | Store reads safe under concurrent dispatch (#37) | `test_store_concurrency.py` | #42 | `TBD_FROM_FINAL_RUN` | LOCAL_MEASUREMENT | — (test) | `TBD_FROM_FINAL_RUN` |

## D. Issue #4 — simulator-to-webhook end-to-end

| ID | Requirement | Test(s) | PR | CI | Evidence class | Evidence file | Status |
|---|---|---|---|---|---|---|---|
| R4-1 | Every simulated-delivered event appears exactly once in the delivery service with valid lifecycle and audit chain | `test_bridge_space_hop.py` (projection, #36); enqueue and loopback E2E PENDING (slice 4.2) | #36; PENDING (slice 4.2) | `TBD_FROM_FINAL_RUN` | MEASURED_SIMULATION_RESULT + LOCAL_MEASUREMENT | `TBD_FROM_FINAL_RUN` (e2e replay output) | pending |
| R4-2 | Time bases never mixed in a metric | `test_bridge_space_hop.py::test_ground_start_ordering_is_validated_without_a_cross_basis_metric`; `test_e2e_timeline.py::test_space_durations_use_simulated_times_only`, `::test_validation_rejects_contract_violations` | #36, #44 | `TBD_FROM_FINAL_RUN` | LOCAL_MEASUREMENT | — (test) | `TBD_FROM_FINAL_RUN` |
| R4-3 | Combined timeline export documented with a data dictionary | `test_e2e_timeline.py::test_csv_has_one_row_per_event_and_basis_prefixed_columns` | #44 | `TBD_FROM_FINAL_RUN` | — | `design/12_E2E_TIMELINE_CONTRACT.md`, `poc/schemas/e2e_timeline.v1.0.schema.json` | `TBD_FROM_FINAL_RUN` |
| R4-4 | Integration test on a small scenario over loopback | PENDING (slice 4.2) | PENDING (slice 4.2) | `TBD_FROM_FINAL_RUN` | LOCAL_MEASUREMENT | `TBD_FROM_FINAL_RUN` | pending |
| R4-5 | Re-running the bridge does not duplicate deliveries | PENDING (slice 4.3, `e2e-replay`) | PENDING (slice 4.3) | `TBD_FROM_FINAL_RUN` | LOCAL_MEASUREMENT | `TBD_FROM_FINAL_RUN` | pending |
| R4-6 | Simulator outputs, golden snapshots and Event Object v0.1.0 unchanged | `test_phase5.py::test_golden_key_metrics`; `test_schemas_and_api.py::test_committed_schema_matches_code`; `test_bridge_space_hop.py::test_equivalent_to_apply_record_truncated_at_delivered` | #36, #44 | `TBD_FROM_FINAL_RUN` | MEASURED_SIMULATION_RESULT | `poc/tests/golden/S01_normal_workload.json`, `S02_congestion.json` | `TBD_FROM_FINAL_RUN` |

## E. Issue #5 — mission replay dashboard

| ID | Requirement | Test(s) | PR | CI | Evidence class | Evidence file | Status |
|---|---|---|---|---|---|---|---|
| R5-1 | Screens 1 and 4 render from committed data for S02 and the Phase 5 sweep | `test_dashboard.py::test_cli_builds_the_page_for_all_committed_runs`, `::test_latest_runs_picks_one_committed_run_per_scenario` | #46 | `TBD_FROM_FINAL_RUN` | MEASURED_SIMULATION_RESULT | `reports/runs/S02_congestion/`, `reports/phase5/` | `TBD_FROM_FINAL_RUN` |
| R5-2 | Displayed numbers equal the generated reports | `test_dashboard.py::test_run_table_equals_the_generated_comparison_report`, `::test_sweep_cells_and_adverse_findings_equal_paired_comparisons` | #46 | `TBD_FROM_FINAL_RUN` | MEASURED_SIMULATION_RESULT | `reports/runs/S02_congestion/*/comparison.md`, `reports/phase5/paired_comparisons.json` | `TBD_FROM_FINAL_RUN` |
| R5-3 | Disclaimer and evidence labels on every view | `test_dashboard.py::test_disclaimer_and_evidence_labels_on_every_view` | #46 | `TBD_FROM_FINAL_RUN` | — | — (test) | `TBD_FROM_FINAL_RUN` |
| R5-4 | Offline, no external network calls, no secrets | `test_dashboard.py::test_page_is_offline_and_static` | #46 | `TBD_FROM_FINAL_RUN` | — | — (test) | `TBD_FROM_FINAL_RUN` |
| R5-5 | Data-loading tests; missing / wrong artefacts fail clearly | `test_dashboard.py::test_missing_or_wrong_artefacts_fail_clearly` | #46 | `TBD_FROM_FINAL_RUN` | — | — (test) | `TBD_FROM_FINAL_RUN` |
| R5-6 | Screens 2–3 from `e2e-timeline/1.0` (`--timeline`) | PENDING (dashboard `--timeline`) | PENDING | `TBD_FROM_FINAL_RUN` | MEASURED_SIMULATION_RESULT + LOCAL_MEASUREMENT | `TBD_FROM_FINAL_RUN` | pending |

## F. Issue #6 — technical validation and demo preparation

| ID | Requirement | Test(s) / check | PR | CI | Evidence class | Evidence file | Status |
|---|---|---|---|---|---|---|---|
| R6-1 | Validation package regenerates from the repository (commands documented) | `demo/DEMO_RUNBOOK.md` §2; `tools/build_repro_manifest.py`; `test_repro_manifest.py` | #45; this PR | `TBD_FROM_FINAL_RUN` | — | `validation/REPRODUCIBILITY_MANIFEST.md` | `TBD_FROM_FINAL_RUN` |
| R6-2 | Every number carries an evidence label; limitations complete | review per `demo/DEMO_CHECKLIST.md` §3 | #45; this PR | n/a | — | `validation/TECHNICAL_VALIDATION_REPORT.md`, `validation/LIMITATIONS_REGISTER.md` | `TBD_FROM_FINAL_RUN` |
| R6-3 | Demo runs locally end-to-end following the script | `demo/DEMO_CHECKLIST.md` | this PR (skeleton) | n/a | LOCAL_MEASUREMENT | `TBD_FROM_FINAL_RUN` (demo log, redacted) | pending |
| R6-4 | Owner review recorded before any external use | review record in `TECHNICAL_VALIDATION_REPORT.md` §12 | — | n/a | — | Issue #6 comment `TBD_FROM_FINAL_RUN` | pending |
| R6-5 | Full `pytest` green; demo commands verified on a clean checkout | full `pytest`; `demo/DEMO_CHECKLIST.md` §1 | — | `TBD_FROM_FINAL_RUN` | LOCAL_MEASUREMENT | `TBD_FROM_FINAL_RUN` | `TBD_FROM_FINAL_RUN` |
| R6-6 | TAS input list updated | doc review | #45 | n/a | TAS_INPUT_REQUIRED | `validation/TAS_INPUT_REQUIREMENTS.md` | `TBD_FROM_FINAL_RUN` |
| R6-7 | Review checklist: no partner-validated claims, no mission performance claims, third-party material excluded | `demo/DEMO_CHECKLIST.md` §3; `validation/CLAIMS_REGISTER.md` | #45; this PR | n/a | — | `validation/CLAIMS_REGISTER.md` | `TBD_FROM_FINAL_RUN` |
