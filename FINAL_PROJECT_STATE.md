# Final project state — Orbital Edge PoC

**Status: LOCAL POC COMPLETE** (recorded 2026-10-30; [`validation/RC_CHECKLIST.md`](validation/RC_CHECKLIST.md) 23 / 23 on the merged commit). This is a statement about a **local proof of concept under controlled assumptions** (simulated space hop, loopback ground hop, public-data replay input). It is not a flight, mission, partner (TAS) or operational statement, and not production readiness.

> Filled at closeout (Issue #6, 2026-10-28) from generated evidence only. Status hub: [`DEVELOPMENT_STATUS.md`](DEVELOPMENT_STATUS.md). Independent personal project; concept / pre-validation stage. AI-assisted; requires human review. **Owner review before any external use.**

| Item | Value |
|---|---|
| Commit | `bbd4c67` (`main`; code identical to PR #53 head `7d1389e`; #52 `a7caac2`, #53 `4abee9e`, #54 `bbd4c67` merged) |
| Suggested tag | `v0.1.0-rc1` (not created) |
| Date | 2026-10-30 |

## COMPLETED
Merged on `main` (see [`CHANGELOG.md`](CHANGELOG.md)):
- Phases 1–6: research, specification, design, foundation, Phase 5 sweep, Event Delivery Service.
- Phase 7: #1 scheduler v0.2 evaluation (no candidate adopted), #2 background dispatcher, #3 slices 3.1–3.2 (circuit breaker), #37 store locking, #4 slices 4.1 and 4.4a (space-hop projection, timeline contract), #5 dashboard Screens 1 and 4, #6 registers.
- Merged in the closeout round: #48 (#4 slice 4.2 `enqueue_event`), #49 (#5 Event Queue / Event Detail), #50 (#6 validation / demo / RC package), #47 (#31 gh timeout), #32 (#30 test budgets).
- Merged after the closeout round started: #52 (#3 slice 3.3 redrive + 3.4 docs, `a7caac2`) and #53 (#4 slices 4.3 / 4.4b `e2e-replay`, timeline export, run manifest, 4.5 docs, `4abee9e`).
- #54 (closeout docs, `bbd4c67`) and the evidence-only PR that records the merged-commit evidence.
- No product implementation backlog remains.

## TESTED
| Area | Evidence | Result |
|---|---|---|
| Full suite | `pytest` on the fresh clone of `bbd4c67` | 348 passed, 0 failed, 0 skipped, 1 warning |
| CI | smoke 3.11, full 3.13, PowerShell tooling | CI on merged `main` at `bbd4c67` (push run 40997698010): smoke 3.11 success, full 3.13 success; Windows PowerShell 5.1 workflow dispatched on `main` (run 40997932516) success |
| Per-requirement mapping | [`validation/VALIDATION_MATRIX.md`](validation/VALIDATION_MATRIX.md) | every row met |
| Failure injection | [`validation/TECHNICAL_VALIDATION_REPORT.md`](validation/TECHNICAL_VALIDATION_REPORT.md) §6 | F-01 … F-12 pass |
| Fresh clone, MVP + failure / recovery | RC_CHECKLIST post-merge steps 2–4 on `bbd4c67` | fresh GitHub clone of `bbd4c67`: install from `requirements-lock.txt` OK, pytest 348 passed, schema drift 0, S01 150 / 150 acknowledged, S10 6,846 delivered / 739 not downlinked, S02 failure / recovery 982 / 982 delivered after recovery with 209 redrives, audit valid in all three, space hashes equal the committed manifests, dashboard 150 events, CLI and API smoke pass, tree clean afterwards |

## MEASURED
LOCAL_MEASUREMENTs on one machine over loopback (not network or mission latency):
- delivery-service behaviour and timings: S01 replay enqueue → workflow entry p50 0.439 s / p95 0.706 s, workflow entry → scripted ack p50 0.380 s / p95 0.733 s (n = 150, `reports/e2e/S01/timeline.json`); failure / recovery replay S02: 982 deliveries delivered after recovery, 209 redrives (`reports/e2e/failure_recovery/S02/`);
- Phase 6 delivery demo: `reports/phase6/delivery_demo.json`.

## SIMULATED
MEASURED_SIMULATION_RESULTs under CONTROLLED_ASSUMPTIONs (not mission performance):
- Level 1 scenarios S01–S10 (`reports/RESULTS_SUMMARY.md`, `reports/runs/`);
- Phase 5 sweep, 1,696 policy runs (`reports/PHASE5_*.md`, `reports/phase5/`);
- Phase 7 scheduler v0.2 evaluation, 7,599 policy runs (`reports/PHASE7_SCHEDULER_V02.md`);
- space section of the end-to-end replays S01 (150 downlinked), S10 (6,846 downlinked, 739 not) and S02 (881 downlinked, 619 not): reproducible `space_section_sha256` (`reports/e2e/*/manifest.json`); Phase 5 sweep re-run on the RC code byte-identical to `reports/phase5/`.
Public NASA FIRMS records are replayed as input (PUBLIC_DATA_REPLAY), not as spacecraft output.

## NOT TESTED
- Anything on flight hardware or in orbit; any onboard runtime.
- Any real link, protocol (CCSDS, DTN) or ground-station network.
- Any non-loopback endpoint, real workflow system or emergency-response system.
- Multi-process or multi-instance operation; API authentication, TLS, secret rotation.
- Interoperability of the webhook signature with third-party libraries.
- Cross-platform byte identity of regenerated reports (L-41).
- Python 3.11 on the local machine (covered by CI only).
- Operator-driven acknowledgment timing (replay acks are scripted).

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
- an Event Object status view that surfaces the redrive outcome next to the terminal `failed` state (today: delivery report / timeline, L-37);
- retry and breaker parameters chosen with partner input (T-04).
