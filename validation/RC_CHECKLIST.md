# Release-candidate checklist — LOCAL POC COMPLETE

> **Status:** complete (Issue #6, 2026-10-30): all 23 criteria are checked on the merged commit. `FINAL_PROJECT_STATE.md` may say **LOCAL POC COMPLETE** only when every criterion below is checked with a recorded result from the release-candidate commit. "Local PoC complete" means the local proof of concept is complete under controlled assumptions; it is not a flight, mission, partner or operational statement. AI-assisted; requires human review.

Release-candidate commit: **`bbd4c67`** (`main` after PR #54; code identical to PR #53 head `7d1389e`), checked 2026-10-30. **Result: 23 / 23 met. LOCAL POC COMPLETE is recorded in `FINAL_PROJECT_STATE.md`.** Suggested tag `v0.1.0-rc1` (not created; see `RELEASE_NOTES_RC.md`).

| # | Criterion | How verified | Result | Evidence |
|---|---|---|---|---|
| [x] RC-01 | Full `pytest` green (local) | `cd poc && python -m pytest -q` | 348 passed, 0 failed, 0 skipped, 1 warning: on pre-merge `7d1389e` / `30872f7` and on the **fresh clone of the merged `bbd4c67`** (Windows 11, Python 3.13.16) | local logs; session handoff on #39 |
| [x] RC-02 | Python 3.11 smoke green | CI job `smoke` | success on merged `main` `bbd4c67` (push run 40997698010), on PR #54 and on every merged PR of the stack | run 40997698010 |
| [x] RC-03 | Python 3.13 full suite green | CI job `full` | success on merged `main` `bbd4c67` (run 40997698010); local 348 passed on the fresh clone | run 40997698010 |
| [x] RC-04 | No schema drift | drift tests; `cli export-schemas` leaves `poc/schemas/` unchanged | pass (tests pass; `git status poc/schemas` empty after export) | RC regression log |
| [x] RC-05 | Event Object stays v0.1.0 | `poc/schemas/event_object.v0.1.0.schema.json` and `events/model.py` unchanged | no diff since #48 (`d716105`); drift test pass | `git diff` in the RC regression |
| [x] RC-06 | Golden S01 / S02 unchanged and green | `test_phase5.py::test_golden_key_metrics`; `poc/tests/golden/` | pass; no diff in `poc/tests/golden/` | test result, `git diff` |
| [x] RC-07 | S10 public FIRMS replay: hash-verified, 0 adapter errors, complete provenance | `test_public_data.py`, `test_experiments.py::test_s10_uses_only_public_data_with_complete_provenance`; `e2e-replay S10` | pass; e2e S10: 7,585 records, 6,846 delivered, 739 not downlinked, audit valid | `reports/e2e/S10/manifest.json` |
| [x] RC-08 | Audit chain valid; tampering detected | `test_delivery.py::test_audit_chain_detects_tampering_and_deletion`; `verify_audit()` in breaker / bridge / redrive / replay tests | pass | test result |
| [x] RC-09 | Store concurrency safe | `test_store_concurrency.py` | pass | test result |
| [x] RC-10 | Circuit breaker behaviour | `test_breaker.py`, `test_breaker_dispatch.py`; rehearsal B3, B8 | pass | test result |
| [x] RC-11 | Redrive (exactly one workflow item after a lost-response redrive) | `test_redrive.py` (11) | pass | test result; rehearsal B8 |
| [x] RC-12 | Bridge: every simulated-delivered event enqueued exactly once; idempotent | `test_bridge_space_hop.py`, `test_bridge_enqueue.py` | pass | test result |
| [x] RC-13 | End-to-end replay CLI over loopback; re-run does not duplicate | `test_e2e_replay.py`; rehearsal A4, B9, C5 | pass; re-run on the same store: 0 requests, identical ground counts | `reports/e2e/` |
| [x] RC-14 | Timeline JSON and CSV valid; no cross-basis field | `test_e2e_timeline.py`, `test_e2e_replay.py` (schema validation of the export) | pass | S01 export sha256 `b29d2876…` (JSON), `aac0f287…` (CSV) |
| [x] RC-15 | Dashboard builds from committed artefacts; values equal reports; labels on every view | `test_dashboard.py`, `test_dashboard_timeline.py`, `test_e2e_replay.py::test_dashboard_renders_the_committed_s01_replay_consistently`; rehearsal A7, A8 | pass | test result |
| [x] RC-16 | CLI smoke | `list-scenarios`, `validate-policy`, `run S01 --out <tmp>`, `delivery-demo --out <tmp>`, `e2e-replay`, `delivery-metrics`, `delivery-endpoints`, `delivery-redrive`, dashboard | all exit 0 (RC regression R05, rehearsal) | RC regression log |
| [x] RC-17 | API smoke | uvicorn on 127.0.0.1: `/health`, `/v0/scenarios`, `/v0/events`, `/v0/audit/verify` 200; `POST /v0/deliveries/{id}/redrive` unknown id 404; API tests pass | pass | RC regression log |
| [x] RC-18 | PowerShell maintenance tests green | `tools/tests/Test-AgentWorker.ps1` (Windows PowerShell 5.1) | local 61 passed, 0 failed (pre-merge); CI Windows PowerShell 5.1 workflow dispatched on merged `main` `bbd4c67`: success (run 40997932516) | runs 40997932516, 40995252733 |
| [x] RC-19 | Reproducibility manifest generated and valid | `tools/build_repro_manifest.py`; `test_repro_manifest.py` | manifest of the merged commit `bbd4c67` generated from the fresh clone: valid against the schema, `dirty: false`, no local paths, sha256 `cbde1e0846da85febfc412122df25c279fae4abe80d8cd77de99d4d88ae76e9f` | published on Issue #6: https://github.com/DevonForlan/orbital-edge-poc/issues/6#issuecomment-6514508239 |
| [x] RC-20 | Demo modes A / B / C rehearsed on a clean checkout | `demo/DEMO_CHECKLIST.md`; post-merge steps 2–3 | rehearsal 23 / 23 PASS on the pre-merge tree; fresh GitHub clone of `bbd4c67`: install from `requirements-lock.txt` OK, pytest 348 passed, schema drift 0, S01 150 / 150 acknowledged, S10 6,846 delivered / 739 not downlinked, S02 failure / recovery 982 / 982 delivered after recovery with 209 redrives, audit valid in all three, space hashes equal the committed manifests, dashboard 150 events, CLI and API smoke pass, tree clean afterwards | `demo/DEMO_RUNBOOK.md` §7 |
| [x] RC-21 | Validation documents filled: no `TBD_FROM_FINAL_RUN` left except where explicitly deferred | `grep -rn TBD_FROM_FINAL_RUN validation demo design RELEASE_NOTES_RC.md FINAL_PROJECT_STATE.md` | none left; deferred items are named in RC-02, RC-03, RC-19, RC-20, RC-23 | grep |
| [x] RC-22 | Claims review: no forbidden wording; every number labelled | `demo/DEMO_CHECKLIST.md` §3; forbidden-wording, secret, private-path and endpoint scans | pass (forbidden terms appear only as negations; scan hits are test fixtures and redaction patterns) | RC regression log |
| [x] RC-23 | Owner review recorded on Issue #6 | Issue #6 comment | recorded 2026-10-30 under the explicit conditional owner approval in Issue #51 (comment of 2026-10-30T03:00:06Z): RC-01 … RC-22 satisfied on the merged commit `bbd4c67`, CI green, fresh clone, manifest, MVP happy path and failure / recovery path succeed, no blocking finding, claims limited to a controlled local PoC / public-data replay | Issue #6 owner-review comment |

## Post-merge procedure (the only steps that need the merged commit)

Executed on 2026-10-30 against the merged commit `bbd4c67` (results in the rows above). Run after PR #53 (merged, `4abee9e`) and the closeout PR #54 (merged, `bbd4c67`) are merged. Every command is copy-paste (Windows PowerShell, repository-relative, output outside the repository). Nothing here changes product code.

**1. Merged commit and CI (RC-02, RC-03, RC-18).**
```powershell
$SHA = gh api repos/DevonForlan/orbital-edge-poc/commits/main --jq .sha
gh run list --commit $SHA --json name,conclusion,workflowName      # CI push run on main: smoke 3.11 + full 3.13
gh workflow run agent-workflow.yml --ref main                      # PowerShell 5.1 suite on Windows (manual trigger)
```

**2. Fresh clone, install, tests, no local-only dependency (RC-01 on the merged commit, RC-20).**
```powershell
$W = "$env:TEMP\oe-rc"; Remove-Item -Recurse -Force $W -ErrorAction SilentlyContinue
git clone https://github.com/DevonForlan/orbital-edge-poc.git $W; cd $W; git checkout $SHA
cd poc; python -m venv .venv; .\.venv\Scripts\python -m pip install -e ".[dev]" -c requirements-lock.txt
.\.venv\Scripts\python -m pytest -q
.\.venv\Scripts\python -m orbital_edge.cli export-schemas; git status --short   # expected: empty (no drift)
```

**3. Demo from the fresh clone (RC-20).** Mode A (happy path) and mode B (failure / recovery), then the dashboard:
```powershell
.\.venv\Scripts\python -m orbital_edge.cli e2e-replay S01 --out $env:TEMP\oe-rc-out\e2e
.\.venv\Scripts\python -m orbital_edge.cli e2e-replay S02 --out $env:TEMP\oe-rc-out\fr --behavior workflow:duty-officer-alerts=always:503 --behavior workflow:batch-archive=gone --breaker --recover
.\.venv\Scripts\python -m orbital_edge.dashboard --timeline $env:TEMP\oe-rc-out\e2e\S01\timeline.json --out $env:TEMP\oe-rc-out\dashboard.html
cd ..; git status --short    # expected: empty
```
Expected: S01 150 / 150 acknowledged and `space_section_sha256` equal to `reports/e2e/S01/manifest.json`; S02 982 / 982 delivered after recovery, 209 redrives; audit valid in both.

**4. Reproducibility manifest of the merged commit (RC-19).**
```powershell
.\poc\.venv\Scripts\python tools\build_repro_manifest.py --out $env:TEMP\oe-rc-out\reproducibility_manifest.json --artifact reports/e2e/S01/manifest.json --artifact reports/e2e/S10/manifest.json --artifact reports/e2e/failure_recovery/S02/manifest.json --artifact reports/e2e/S01/timeline.json
Get-FileHash $env:TEMP\oe-rc-out\reproducibility_manifest.json -Algorithm SHA256
```
Publish the file and its hash on Issue #6 (the manifest is not committed: it records the commit it was built from).

**5. Record.** One evidence-only PR (no product code) updates this checklist (RC-02, RC-03, RC-19, RC-20 with the merged-commit evidence), `FINAL_PROJECT_STATE.md` and `DEVELOPMENT_STATUS.md`; the final closeout is posted on #39 and closure comments on #3, #4, #5, #6. RC-23 (owner review on #6) is the owner's. **LOCAL POC COMPLETE** is written only when RC-01 … RC-23 are all checked.
