# Validation package — Orbital Edge PoC (Issue #6)

> **Status (2026-10-28):** validation package filled at closeout from the release-candidate regression on the stack code commit `121f2ba` = main `f3d755e` + PR #52 (slice 3.3) + branch `feat/4-e2e-replay` (slices 4.3 / 4.4b; PR opens after #52). It describes features that become `main` with #52 and the slice 4.3 / 4.4b PR; items that need the merged commit (CI, RC-commit manifest) and the owner review are marked deferred / pending in `RC_CHECKLIST.md`. AI-assisted; requires human review. **Owner review before any external sharing.**

**Goal:** show that, under stated controlled assumptions, the architecture, correctness, reproducibility and integration of this PoC can be checked by a third-party technical team.

**Non-goal:** showing that anything is flight-ready, mission-validated or TAS-validated.

| Document | Content | Status |
|---|---|---|
| [`CLAIMS_REGISTER.md`](CLAIMS_REGISTER.md) | every external claim: evidence, class, safe and forbidden wording | ready for review |
| [`LIMITATIONS_REGISTER.md`](LIMITATIONS_REGISTER.md) | all limitations in one place | ready for review |
| [`TAS_INPUT_REQUIREMENTS.md`](TAS_INPUT_REQUIREMENTS.md) | inputs only an external mission partner can provide (none obtained) | ready for review |
| [`FAILURE_RECOVERY_MATRIX.md`](FAILURE_RECOVERY_MATRIX.md) | ground-hop failures → detection, response, state, audit, test | ready for review; *pending* rows follow #42 / #43 / 3.3 |
| [`TECHNICAL_VALIDATION_REPORT.md`](TECHNICAL_VALIDATION_REPORT.md) | scope, system under test, method, results per capability, failure-injection results, adverse findings, limits, what is not claimed | filled (RC run 2026-10-28) |
| [`VALIDATION_MATRIX.md`](VALIDATION_MATRIX.md) | requirement → test → PR → CI → evidence class → evidence file → status | filled (RC run 2026-10-28) |
| [`REPRODUCIBILITY_MANIFEST.md`](REPRODUCIBILITY_MANIFEST.md), [`reproducibility_manifest.schema.json`](reproducibility_manifest.schema.json) | manifest format: repository SHA, Python and dependency versions, scenario / policy / schema / dataset / artefact sha256 (repo-relative paths, no user names); generator `tools/build_repro_manifest.py` | format and generator ready; RC manifest at closeout |
| [`RC_CHECKLIST.md`](RC_CHECKLIST.md) | criteria for LOCAL POC COMPLETE | open |
| [`../demo/`](../demo/) ([runbook](../demo/DEMO_RUNBOOK.md), [script](../demo/DEMO_SCRIPT.md), [checklist](../demo/DEMO_CHECKLIST.md)) | Happy Path, Failure / Recovery, Public FIRMS Replay | final; rehearsed 2026-10-28 (runbook §7) |
| [`../design/14_ARCHITECTURE_AND_DATA_FLOW.md`](../design/14_ARCHITECTURE_AND_DATA_FLOW.md) | architecture diagram; simulated plane vs loopback ground plane; ordering-only rule | ready for review |
| Repository root: `RELEASE_NOTES_RC.md`, `CHANGELOG.md`, `FINAL_PROJECT_STATE.md` | suggested `v0.1.0-rc1` notes (tag not created), change history, final-state filled at closeout (2026-10-28) | drafts |

## Evidence classes
`CONTROLLED_ASSUMPTION` · `MEASURED_SIMULATION_RESULT` · `LOCAL_MEASUREMENT` · `PUBLIC_DATA_REPLAY` · `TAS_INPUT_REQUIRED`. Definitions are in the claims register.
