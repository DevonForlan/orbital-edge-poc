# Final project state — Orbital Edge PoC

**Status: in progress — LOCAL POC COMPLETE only when all RC criteria in RC_CHECKLIST are met** ([`validation/RC_CHECKLIST.md`](validation/RC_CHECKLIST.md)).

> Skeleton (Issue #6). Filled at closeout from generated evidence only; values that depend on the final run are `TBD_FROM_FINAL_RUN`. Status hub: [`DEVELOPMENT_STATUS.md`](DEVELOPMENT_STATUS.md). Independent personal project; concept / pre-validation stage. AI-assisted; requires human review. **Owner review before any external use.**

| Item | Value |
|---|---|
| Commit | `TBD_FROM_FINAL_RUN` |
| Suggested tag | `v0.1.0-rc1` (not created) |
| Date | `TBD_FROM_FINAL_RUN` |

## COMPLETED
Merged on `main` (see [`CHANGELOG.md`](CHANGELOG.md)):
- Phases 1–6: research, specification, design, foundation, Phase 5 sweep, Event Delivery Service.
- Phase 7: #1 scheduler v0.2 evaluation (no candidate adopted), #2 background dispatcher, #3 slices 3.1–3.2 (circuit breaker), #37 store locking, #4 slices 4.1 and 4.4a (space-hop projection, timeline contract), #5 dashboard Screens 1 and 4, #6 registers.
- Merged at closeout: `TBD_FROM_FINAL_RUN` (expected: #3 slices 3.3–3.4, #4 slices 4.2, 4.3, 4.5, dashboard timeline views, #6 package).

## TESTED
| Area | Evidence | Result |
|---|---|---|
| Full suite | `pytest` on the RC commit | `TBD_FROM_FINAL_RUN` |
| CI | smoke 3.11, full 3.13, PowerShell tooling | `TBD_FROM_FINAL_RUN` |
| Per-requirement mapping | [`validation/VALIDATION_MATRIX.md`](validation/VALIDATION_MATRIX.md) | `TBD_FROM_FINAL_RUN` |
| Failure injection | [`validation/TECHNICAL_VALIDATION_REPORT.md`](validation/TECHNICAL_VALIDATION_REPORT.md) §6 | `TBD_FROM_FINAL_RUN` |

## MEASURED
LOCAL_MEASUREMENTs on one machine over loopback (not network or mission latency):
- delivery-service behaviour and timings (`delivery-metrics/1.0`, ground section of `e2e-timeline/1.0`): `TBD_FROM_FINAL_RUN`;
- Phase 6 delivery demo: `reports/phase6/delivery_demo.json`.

## SIMULATED
MEASURED_SIMULATION_RESULTs under CONTROLLED_ASSUMPTIONs (not mission performance):
- Level 1 scenarios S01–S10 (`reports/RESULTS_SUMMARY.md`, `reports/runs/`);
- Phase 5 sweep, 1,696 policy runs (`reports/PHASE5_*.md`, `reports/phase5/`);
- Phase 7 scheduler v0.2 evaluation, 7,599 policy runs (`reports/PHASE7_SCHEDULER_V02.md`);
- space section of the end-to-end replay: `TBD_FROM_FINAL_RUN`.
Public NASA FIRMS records are replayed as input (PUBLIC_DATA_REPLAY), not as spacecraft output.

## NOT TESTED
- Anything on flight hardware or in orbit; any onboard runtime.
- Any real link, protocol (CCSDS, DTN) or ground-station network.
- Any non-loopback endpoint, real workflow system or emergency-response system.
- Multi-process or multi-instance operation; API authentication, TLS, secret rotation.
- Interoperability of the webhook signature with third-party libraries.
- Cross-platform byte identity of regenerated reports (L-41).
- Further items: `TBD_FROM_FINAL_RUN`.

## EXTERNAL VALIDATION REQUIRED
Every item in [`validation/TAS_INPUT_REQUIREMENTS.md`](validation/TAS_INPUT_REQUIREMENTS.md) (T-01 … T-12): representative contact plan, event-channel capacity, message-size budget, current delivery policy, operational latency / SLA expectations, detection output contract, availability distribution, onboard constraints, protocol expectations, ground workflow semantics, a Level-3 mission profile and an independent technical review. **None has been obtained.**

## KNOWN LIMITATIONS
[`validation/LIMITATIONS_REGISTER.md`](validation/LIMITATIONS_REGISTER.md) (L-01 … L-51). Adverse findings: [`validation/TECHNICAL_VALIDATION_REPORT.md`](validation/TECHNICAL_VALIDATION_REPORT.md) §8.

## FUTURE OPTIONAL WORK
Not approved; each item needs an owner decision under `docs/COLLABORATION_WORKFLOW.md` §2a:
- representative-mission scenario once partner inputs exist (T-11);
- compact Event Object encoding (Q-05, T-03);
- drop-on-expiry and confidence intervals in the sweep (L-06, L-09);
- external anchor for the audit head hash (L-33);
- further items: `TBD_FROM_FINAL_RUN`.
