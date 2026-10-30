# Demo script — Orbital Edge PoC

> **Status:** final (Issue #6). Talking points for a short technical demo; commands are in [`DEMO_RUNBOOK.md`](DEMO_RUNBOOK.md) (step ids A1…, B1…, C1… refer to it). Every step was rehearsed on 2026-10-28 (runbook §7); per-step timings were not recorded except where noted. AI-assisted; requires human review. **Owner review before any external use.**
>
> Rule for the presenter: every number spoken aloud carries its evidence label, and the level-2 trade-off is always said together with the overall SLA result ([`../validation/CLAIMS_REGISTER.md`](../validation/CLAIMS_REGISTER.md) C-02). Use only the "safe external wording" column of the claims register.

## 0. Opening (1 min)
- "Orbital Edge is a proof-of-concept **post-detection orchestration layer**: it takes detection results, turns them into Event Objects, prioritises them against SLA targets and orchestrates their delivery to a workflow. It does not detect anything, does not run onboard and does not implement link protocols."
- "Prioritised event delivery exists elsewhere, for example OroraTech for wildfire. This PoC is about checking the orchestration layer and its evidence, not about novelty."
- Evidence statement from the runbook header, verbatim.
- Two clocks: "the space part is a deterministic simulation with simulated time; the ground part is real HTTP over loopback with wall-clock time. We never add the two together."

## 1. Mode A — Happy Path (not timed; A4 ≈ 10 s)
| Step | Runbook | Say | Show |
|---|---|---|---|
| Detection → Event Object | A1, A3 | "Each detection becomes a v0.1.0 Event Object with provenance; confidence stays in the source's own scheme; priority is computed separately." | `event_objects_sample.json`: `source`, `derived.priority`, timestamps with `basis` |
| Priority → Scheduler → Mission Replay → Simulated Downlink | A1, A2 | "Every policy gets the identical workload, contact plan, sizes and failures; a fingerprint enforces it." | `manifest.json` fingerprint; `comparison.md` |
| Result with its cost | A2 | "In the controlled congestion scenario, the overall SLA-met rate is higher than strict priority, **and** level-2 events are worse off. Both halves, always." (MEASURED_SIMULATION_RESULT) | the S02 rows incl. the level-2 row |
| Bridge | A4 | "The bridge hands every simulated-downlinked event to the delivery service; it only checks that the simulated downlink ends before the wall-clock ground start — the two clocks are never subtracted." | JSON summary of `e2e-replay S01`: 150 / 150 acknowledged, audit valid |
| Delivery → Retry → Workflow → Ack | A5 | "Signed CloudEvents to a local mock receiver; scripted 503s are retried with the same payload and `webhook-id`; every event ends acknowledged; the audit chain verifies." (LOCAL_MEASUREMENT) | `delivery_demo.json`: statuses, `receiver_stats`, `audit_chain.valid` |
| Dashboard | A7 | "The dashboard is offline and read-only. It shows generated artefacts; it computes nothing. Adverse findings have their own view." | banner, Mission Replay, Baseline Comparison, Adverse findings |
| Timeline views | A8 | "Event Queue and Event Detail read the exported timeline; the simulated and wall-clock panels are separate." | dashboard with `--timeline` |

## 2. Mode B — Failure / Recovery (not timed; B8 ≈ 20 s)
| Step | Runbook | Say |
|---|---|---|
| Transient and permanent failures | B1 | "503 and timeouts retry with backoff; 429 honours Retry-After; 410 is a dead letter; other 4xx fail at once." |
| Lost response | B2 | "If the receiver accepted but we did not see the answer, we resend with the same `webhook-id`; the receiver de-duplicates. At-least-once delivery with receiver de-duplication — no exactly-once claim." |
| Persistent outage and recovery | B3, B7 | "With the opt-in breaker, a failing endpoint stops receiving attempts; deliveries wait without spending their retry budget; one probe after the cool-down; other endpoints are not blocked; the state survives a restart." |
| Restart | B4 | "Stop and restart: nothing lost, nothing duplicated." |
| Audit | B5 | "Edits or deletions inside the hash chain are detected. Tail truncation needs an external anchor (limitation L-33)." |
| Redrive | B8 | "An operator redrive re-sends the same delivery with the same payload; the receiver de-duplicates; the failed Event Object is not reopened, the delivery report shows the effective status." |

## 3. Mode C — Public FIRMS Replay (not timed; C5 ≈ 2 min)
| Step | Runbook | Say |
|---|---|---|
| Provenance | C1, C2 | "Public NASA FIRMS records, pinned by sha256 with a provenance sidecar. This is public-data replay input — ground-processed public data, not spacecraft output." |
| Replay | C3 | "The Australia subset replays through every policy with zero adapter errors. It has no level-1 events, because the illustrative watch zones are in Italy." (PUBLIC_DATA_REPLAY input, MEASURED_SIMULATION_RESULT output) |
| Delivery | C4 | as A5 |
| Bridge | C5 | "All 6,846 downlinked FIRMS events go through the real loopback ground hop; 739 were not downlinked in the simulation and stay in the timeline." (MEASURED_SIMULATION_RESULT + LOCAL_MEASUREMENT on PUBLIC_DATA_REPLAY input) |

## 4. Close (1 min)
- "What this does **not** show": read [`../validation/TECHNICAL_VALIDATION_REPORT.md`](../validation/TECHNICAL_VALIDATION_REPORT.md) §10.
- "What would be needed from a mission partner for a representative check": [`../validation/TAS_INPUT_REQUIREMENTS.md`](../validation/TAS_INPUT_REQUIREMENTS.md) (none obtained).
- Questions about numbers are answered from the generated files only.

## 5. Questions to expect (answers from evidence only)
| Question | Answer source |
|---|---|
| "What is the end-to-end latency?" | There is none by design: the space hop is simulated, the ground hop is a local wall-clock measurement (L-40, `design/12` §2) |
| "Would this meet our SLA?" | Unknown; SLA targets are controlled simulation targets (T-05) |
| "Does it fit the downlink?" | Unknown; Event Object v0.1 is ≈4.1–4.7 KB and the budget is TAS_INPUT_REQUIRED (C-12, T-03) |
| "Where is it worse?" | §8 of the validation report and the dashboard's Adverse findings view |
