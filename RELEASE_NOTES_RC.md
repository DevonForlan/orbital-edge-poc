# Release notes — suggested `v0.1.0-rc1` (draft)

> **The tag `v0.1.0-rc1` is suggested, not created.** Creating a tag or a GitHub release is the owner's decision. This draft is completed at closeout; values that depend on the final run are `TBD_FROM_FINAL_RUN`. AI-assisted; requires human review. **Owner review before any external use.**

| Item | Value |
|---|---|
| Suggested tag | `v0.1.0-rc1` (not created) |
| Commit | `TBD_FROM_FINAL_RUN` |
| Date | `TBD_FROM_FINAL_RUN` |
| Release-candidate criteria | [`validation/RC_CHECKLIST.md`](validation/RC_CHECKLIST.md) — status `TBD_FROM_FINAL_RUN` |
| Reproducibility manifest sha256 | `TBD_FROM_FINAL_RUN` |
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

## Expected before the RC (not merged at the time of writing)
- #3 slice 3.3 operator redrive (`delivery-redrive`) and slice 3.4 docs.
- #4 slices 4.2 (`enqueue_event`), 4.3 (`e2e-replay` CLI), 4.5 docs.
- #5 timeline views (`--timeline`).
Final list: `TBD_FROM_FINAL_RUN`.

## Verification
| Check | Result |
|---|---|
| Full `pytest` (local) | `TBD_FROM_FINAL_RUN` |
| CI smoke (Python 3.11) / full (Python 3.13) | `TBD_FROM_FINAL_RUN` |
| PowerShell tooling tests | `TBD_FROM_FINAL_RUN` |
| Golden S01 / S02, schema drift | `TBD_FROM_FINAL_RUN` |
| Demo modes A / B / C | `TBD_FROM_FINAL_RUN` |

## Compatibility
- Event Object schema v0.1.0 unchanged: `TBD_FROM_FINAL_RUN` (to be confirmed by RC-05).
- New SQLite tables are additive (`CREATE TABLE IF NOT EXISTS`); existing stores open unchanged.
- Breaker and background dispatcher are off by default.

## Known limitations
See [`validation/LIMITATIONS_REGISTER.md`](validation/LIMITATIONS_REGISTER.md). Most important: every mission parameter is a controlled assumption (no partner data); one public dataset; loopback-only delivery; separate simulated and wall-clock time bases with no end-to-end latency; single process, no API authentication or TLS.

## Not claimed
No flight, onboard, mission or partner validation; no satellite or mission latency; no mission SLA; no operational or production readiness; no exactly-once transport. See [`validation/TECHNICAL_VALIDATION_REPORT.md`](validation/TECHNICAL_VALIDATION_REPORT.md) §10 and [`validation/CLAIMS_REGISTER.md`](validation/CLAIMS_REGISTER.md).
