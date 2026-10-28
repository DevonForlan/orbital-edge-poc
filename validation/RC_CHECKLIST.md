# Release-candidate checklist — LOCAL POC COMPLETE

> **Status:** open (Issue #6). `FINAL_PROJECT_STATE.md` may say **LOCAL POC COMPLETE** only when every criterion below is checked with a recorded result from the release-candidate commit. "Local PoC complete" means the local proof of concept is complete under controlled assumptions; it is not a flight, mission, partner or operational statement. AI-assisted; requires human review.

Release-candidate commit: `TBD_FROM_FINAL_RUN` · suggested tag `v0.1.0-rc1` (not created; see `RELEASE_NOTES_RC.md`).

| # | Criterion | How verified | Result | Evidence |
|---|---|---|---|---|
| [ ] RC-01 | Full `pytest` green (local) | `cd poc && python -m pytest -q` | `TBD_FROM_FINAL_RUN` | passed / failed / skipped counts |
| [ ] RC-02 | Python 3.11 smoke green | CI job `smoke` (`.github/workflows/ci.yml`) | `TBD_FROM_FINAL_RUN` | CI run id |
| [ ] RC-03 | Python 3.13 full suite green | CI job `full` | `TBD_FROM_FINAL_RUN` | CI run id, JUnit counts |
| [ ] RC-04 | No schema drift | `test_schemas_and_api.py::test_committed_schema_matches_code`, `test_e2e_timeline.py::test_committed_json_schema_matches_code`; `cli export-schemas` leaves `poc/schemas/` unchanged | `TBD_FROM_FINAL_RUN` | `git status` after export |
| [ ] RC-05 | Event Object stays v0.1.0 | `poc/schemas/event_object.v0.1.0.schema.json` unchanged since the initial import or an approved contract change | `TBD_FROM_FINAL_RUN` | `git log` of the file |
| [ ] RC-06 | Golden S01 / S02 unchanged and green | `test_phase5.py::test_golden_key_metrics`; `poc/tests/golden/` unchanged | `TBD_FROM_FINAL_RUN` | test result |
| [ ] RC-07 | S10 public FIRMS replay: hash-verified, 0 adapter errors, complete provenance | `test_public_data.py`, `test_experiments.py::test_s10_uses_only_public_data_with_complete_provenance` | `TBD_FROM_FINAL_RUN` | test result |
| [ ] RC-08 | Audit chain valid; tampering detected | `test_delivery.py::test_audit_chain_detects_tampering_and_deletion`; `verify_audit()` in breaker / bridge tests | `TBD_FROM_FINAL_RUN` | test result |
| [ ] RC-09 | Store concurrency safe | `test_store_concurrency.py` | `TBD_FROM_FINAL_RUN` | test result |
| [ ] RC-10 | Circuit breaker behaviour | `test_breaker.py`, `test_breaker_dispatch.py` | `TBD_FROM_FINAL_RUN` | test result |
| [ ] RC-11 | Redrive (exactly one workflow item after a lost-response redrive) | PENDING (slice 3.3) | `TBD_FROM_FINAL_RUN` | test result |
| [ ] RC-12 | Bridge: every simulated-delivered event enqueued exactly once; idempotent | `test_bridge_space_hop.py`; enqueue tests PENDING (slice 4.2) | `TBD_FROM_FINAL_RUN` | test result |
| [ ] RC-13 | End-to-end replay CLI over loopback; re-run does not duplicate | `cli e2e-replay` PENDING (slice 4.3) | `TBD_FROM_FINAL_RUN` | command output (redacted) |
| [ ] RC-14 | Timeline JSON and CSV valid; no cross-basis field | `test_e2e_timeline.py`; validation of the final export against `poc/schemas/e2e_timeline.v1.0.schema.json` | `TBD_FROM_FINAL_RUN` | export sha256 |
| [ ] RC-15 | Dashboard builds from committed artefacts; values equal reports; labels on every view | `test_dashboard.py`; `python -m orbital_edge.dashboard`; timeline views PENDING (dashboard `--timeline`) | `TBD_FROM_FINAL_RUN` | test result |
| [ ] RC-16 | CLI smoke: every subcommand's `--help` exits 0; `run S01_normal_workload --out <tmp>` and `delivery-demo --out <tmp>` succeed | `demo/DEMO_RUNBOOK.md` §1, A1, A5 | `TBD_FROM_FINAL_RUN` | command log (redacted) |
| [ ] RC-17 | API smoke: `/health`, ingest → query → workflow → ack round trip, `/v0/audit/verify`, `/v0/delivery/endpoints` | `test_schemas_and_api.py`, `test_delivery.py::test_api_end_to_end_with_delivery`, `test_breaker_dispatch.py::test_endpoints_api_and_health_show_breaker_state_without_secrets` | `TBD_FROM_FINAL_RUN` | test result |
| [ ] RC-18 | PowerShell maintenance tests green | `.github/workflows/agent-workflow.yml` (`tools/tests/Test-AgentWorker.ps1`, Windows PowerShell 5.1) | `TBD_FROM_FINAL_RUN` | CI run id |
| [ ] RC-19 | Reproducibility manifest generated and valid | `tools/build_repro_manifest.py`; `poc/tests/test_repro_manifest.py` | `TBD_FROM_FINAL_RUN` | manifest sha256 |
| [ ] RC-20 | Demo modes A / B / C rehearsed on a clean checkout | `demo/DEMO_CHECKLIST.md` | `TBD_FROM_FINAL_RUN` | rehearsal record |
| [ ] RC-21 | Validation documents filled: no `TBD_FROM_FINAL_RUN` left except where explicitly deferred | `grep -rn TBD_FROM_FINAL_RUN validation demo design RELEASE_NOTES_RC.md FINAL_PROJECT_STATE.md` | `TBD_FROM_FINAL_RUN` | grep output |
| [ ] RC-22 | Claims review: no forbidden wording; every number labelled | `demo/DEMO_CHECKLIST.md` §3 | `TBD_FROM_FINAL_RUN` | review note |
| [ ] RC-23 | Owner review recorded on Issue #6 | Issue #6 comment | `TBD_FROM_FINAL_RUN` | comment link |
