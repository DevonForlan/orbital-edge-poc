# Release notes — suggested `v0.1.0-rc1` (draft)

> **The tag `v0.1.0-rc1` is suggested, not created.** Creating a tag or a GitHub release is the owner's decision. Completed at closeout (2026-10-28) from the release-candidate regression. AI-assisted; requires human review. **Owner review before any external use.**

| Item | Value |
|---|---|
| Suggested tag | `v0.1.0-rc1` (not created) |
| Commit | release-candidate stack code `7d1389e`; the tag (not created; owner authorisation required) goes on the merged commit after the closeout PR |
| Date | 2026-10-28 |
| Release-candidate criteria | [`validation/RC_CHECKLIST.md`](validation/RC_CHECKLIST.md) — 18 / 23 met; RC-02, RC-03, RC-19, RC-20 after the merges; RC-23 owner review |
| Reproducibility manifest sha256 | pre-merge record `f3b7f81ad1c99298ba310faf2d0eecd4a065a905ab2708a2c63482da88003ce3`; RC-commit manifest after the merges |
| Full change list | [`CHANGELOG.md`](CHANGELOG.md) |

## What this is
A local, ground-based proof of concept of a post-detection orchestration layer: Detection Result → Event Object → Priority / SLA → Delivery Orchestration → API / Dashboard → Operational Action. Concept / pre-validation stage; independent personal project. Simulation results are MEASURED_SIMULATION_RESULTs under CONTROLLED_ASSUMPTIONs; delivery runs over loopback only (LOCAL_MEASUREMENT); NASA FIRMS is public-data replay input.

## Contents (on `main` at the time of writing)
- Event Object contract v0.1.0 with JSON Schemas (drift-tested).
- Deterministic mission-replay simulator, scenarios S01–S10, baselines and ablations; Phase 5 sensitivity sweep; Phase 7 scheduler v0.2 evaluation (no candidate adopted; v0.1 remains the reference).
- Event Delivery Service: signed webhooks to loopback endpoints, retry, idempotency, hash-chained audit, acknowledgment; opt-in background dispatcher and delivery metrics.
- Opt-in per-endpoint circuit breaker with persisted state (#3 slices 3.1, 3.2); store read locking (#37).
- Bridge: space-hop projection and ground-start ordering check (#4 slice 4.1); `e2e-timeline/1.0` contract, builder, validator and CSV (#4 slice 4.4a).
- Read-only offline dashboard: Mission Replay and Baseline Comparison with adverse findings (#5).
- Validation package: claims, limitations, partner-input and failure / recovery registers; technical validation report, validation matrix, reproducibility manifest, demo runbook (#6).

## Completed for the RC
- Merged: #4 slice 4.2 `enqueue_event` (#48); #5 Event Queue / Event Detail (#49); #6 validation / demo / RC package (#50); #31 gh timeout (#47); #30 test budgets (#32).
- Merged: #3 slice 3.3 operator redrive (`delivery-redrive`, `POST /v0/deliveries/{id}/redrive`) and 3.4 docs (#52, `a7caac2`).
- Merged: #4 slices 4.3 / 4.4b `e2e-replay`, timeline JSON / CSV export, `e2e-run-manifest/1.0`, 4.5 docs (PR #53, `4abee9e`).
- This closeout PR: validation package, demo, README / status documents.

## Verification
| Check | Result |
|---|---|
| Full `pytest` (local) | 348 passed, 0 failed, 0 skipped, 1 warning on `7d1389e` |
| CI smoke (Python 3.11) / full (Python 3.13) | green on every merged PR incl. #52, on PR #53 and on the closeout HEAD `30872f7` (smoke 3.11, full 3.13, Windows PowerShell); on the merged RC commit after the merges |
| PowerShell tooling tests | local 61 passed, 0 failed; CI 3/3 on #47 |
| Golden S01 / S02, schema drift | unchanged; drift tests pass; Phase 5 sweep re-run byte-identical |
| Demo modes A / B / C | all steps PASS (rehearsal 2026-10-28, `demo/DEMO_RUNBOOK.md` §7) |

## Compatibility
- Event Object schema v0.1.0 unchanged (RC-05 met).
- New SQLite tables are additive (`CREATE TABLE IF NOT EXISTS`); existing stores open unchanged.
- Breaker and background dispatcher are off by default.

## Known limitations
See [`validation/LIMITATIONS_REGISTER.md`](validation/LIMITATIONS_REGISTER.md). Most important: every mission parameter is a controlled assumption (no partner data); one public dataset; loopback-only delivery; separate simulated and wall-clock time bases with no end-to-end latency; single process, no API authentication or TLS.

## Not claimed
No flight, onboard, mission or partner validation; no satellite or mission latency; no mission SLA; no operational or production readiness; no exactly-once transport. See [`validation/TECHNICAL_VALIDATION_REPORT.md`](validation/TECHNICAL_VALIDATION_REPORT.md) §10 and [`validation/CLAIMS_REGISTER.md`](validation/CLAIMS_REGISTER.md).
