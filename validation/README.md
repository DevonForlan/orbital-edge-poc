# Validation package — Orbital Edge PoC (Issue #6)

> **Status (2026-10-28):** registers ready for review. The formal `TECHNICAL_VALIDATION_REPORT.md`, the validation matrix, the reproducibility manifest and the demo package are produced after the #3 / #4 / #5 product slices are merged, because the package must use merged features only. AI-assisted; requires human review. **Owner review before any external sharing.**

**Goal:** show that, under stated controlled assumptions, the architecture, correctness, reproducibility and integration of this PoC can be checked by a third-party technical team.

**Non-goal:** showing that anything is flight-ready, mission-validated or TAS-validated.

| Document | Content | Status |
|---|---|---|
| [`CLAIMS_REGISTER.md`](CLAIMS_REGISTER.md) | every external claim: evidence, class, safe and forbidden wording | ready for review |
| [`LIMITATIONS_REGISTER.md`](LIMITATIONS_REGISTER.md) | all limitations in one place | ready for review |
| [`TAS_INPUT_REQUIREMENTS.md`](TAS_INPUT_REQUIREMENTS.md) | inputs only an external mission partner can provide (none obtained) | ready for review |
| [`FAILURE_RECOVERY_MATRIX.md`](FAILURE_RECOVERY_MATRIX.md) | ground-hop failures → detection, response, state, audit, test | ready for review; *pending* rows follow #42 / #43 / 3.3 |
| `TECHNICAL_VALIDATION_REPORT.md` | system under test, method, results, adverse findings, limits, conclusion | after #3 / #4 / #5 |
| `VALIDATION_MATRIX.md` | requirement → test → result → evidence class → limit | after #3 / #4 / #5 |
| `reproducibility_manifest.json` | repository SHA, Python and dependency versions, scenario / policy / schema / dataset / artefact hashes (no paths, no user names) | after #3 / #4 / #5 |
| `demo/` (runbook, script, checklist) | happy path, failure / recovery, public FIRMS replay | after #4 (`e2e-replay`) and #5 |

## Evidence classes
`CONTROLLED_ASSUMPTION` · `MEASURED_SIMULATION_RESULT` · `LOCAL_MEASUREMENT` · `PUBLIC_DATA_REPLAY` · `TAS_INPUT_REQUIRED`. Definitions are in the claims register.
