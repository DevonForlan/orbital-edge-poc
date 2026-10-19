# 08 — Implementation Roadmap

> Draft for internal review (2026-10-14), AI-assisted; requires human review. No dates, budgets or team sizes are implied. Independent personal project: no organisational resources and no TAS involvement are assumed.

## Done in this round (PoC Foundation v0.1)
Event Object contract + JSON Schemas; versioned priority/SLA rules; four scheduling policies; deterministic replay engine; experiment runner with fairness fingerprint, invariants, completeness metrics, reproducible outputs; FIRMS adapter + pinned public snapshot; scenarios S01–S10; L2/L3 profile format; FastAPI skeleton; CLI; test suite.

## Done in Phase 5 (2026-10-14)
Sensitivity sweep runner (`experiments/sweep.py`, `cli sweep`), ablation policies, irregular contact plans, SLA scaling, censored / feasible-only / macro / waste metrics, golden regression tests, machine-readable results (`reports/phase5/`), generated Phase 5 reports. Item 1 of the list below is done; item 2 is partly done (S03 per-injection table exists).

## Done in Phase 6 (2026-10-16) — Event Delivery Service

Real webhook delivery to loopback endpoints with signing, retry/backoff, idempotency, lifecycle, hash-chained audit trail, workflow acknowledgment, mock receiver, CLI (`delivery-demo`, `mock-receiver`, `dispatch`, `new-webhook-secret`), API endpoints. See `09_DELIVERY_SERVICE.md`. Not done in Phase 6: the Orbital Edge v0.2 policy work listed below (Phase 5 follow-ups).

## Phase 7 — recommended order

| # | Work item | Why |
|---|---|---|
| 1 | Orbital Edge v0.2 policy candidates (resume preference, SLA-relative aging, L2 protection) evaluated with the Phase 5 sweep against v0.1 | Open Phase 5 findings (P5-06, tight-SLA cell, L2 cost) |
| 2 | Delivery service hardening: background dispatcher with graceful shutdown, dead-letter redrive, per-endpoint circuit breaker, delivery metrics (attempts, latency percentiles per level) exported like `reports/phase5` | Needed before any longer-running demo |
| 3 | Link simulator and delivery service: replay a scenario's delivered events into the delivery service (simulated link → real ground webhook), one timeline per event | Connects the two halves of the PoC |
| 4 | Minimal dashboard on `reports/phase5` data + delivery/audit endpoints (read-only) | Review aid; data contracts exist |
| 5 | Interop check of webhook signatures against an independent Standard Webhooks implementation (test-only dependency) | Before claiming compatibility |

## Phase 6 — recommended order (written after Phase 5; item 1 carried to Phase 7)

| # | Work item | Why (Phase 5 evidence) |
|---|---|---|
| 1 | **Orbital Edge v0.2 policy candidate:** prefer continuing a partially sent message (resume preference) and protect a minimum L2 share when aging promotes lower levels; evaluate as new policy versions against v0.1 with the same sweep | P5-06 wasted capacity; L2 is the class that pays under overload (6 cells worse vs Priority-only) |
| 2 | **SLA-relative aging** (aging step as a fraction of the level's SLA target instead of a fixed 1,800 s) | O_sla_tight is the only cell classified *worse* overall; the ablation shows aging is the cause (without aging Orbital Edge equals Priority-only there) |
| 3 | Sweep aging strength (step, max promotion, floor) and drop-on-expiry mode | Both fixed in Phase 5 and both drive the L2/L4 trade-off |
| 4 | Per-event (non-constant) deadlines in synthetic workloads | With level-constant targets EDF inside a level equals FIFO; real per-event deadlines could change rankings |
| 5 | More seeds / bootstrap intervals for borderline (*mixed*) cells | Statistical robustness |
| 6 | Real webhook sender, minimal dashboard on `reports/phase5` data (only after 1–3) | — |

## Next round (v0.2) — original list (2026-10-14, before Phase 5)

| # | Work item | Why | Depends on |
|---|---|---|---|
| 1 | **Load sweep / sensitivity runner** (offered load 0.5→2.0 × capacity; SLA targets; aging parameters; window duty cycle) | Turn single-point results into curves; show where policy effects appear/disappear (B-30) | — |
| 2 | Per-injection report for S03 and per-level time series export (backlog, queue snapshots) | Supports Screens 1–2 and S03 hypothesis | — |
| 3 | **Fit-check** partial-transmission mode; optional SABR overhead rule max(3%,100 B) | Recommended by B-research; overhead sensitivity | — |
| 4 | Real outbound webhook sender (CloudEvents structured mode + Standard Webhooks HMAC, idempotency key = event_id) + local mock receiver | Moves O4 from simulated to real HTTP | — |
| 5 | Minimal dashboard (Screens 1, 4 first) | Review aid for TAS discussions | 1, 2 |
| 6 | SQLite persistence behind the store interface | Survive restarts | — |
| 7 | Second public source (FIRMS NOAA-21 or MODIS snapshot) + duplicate/supersede logic | Multi-source normalization evidence | — |
| 8 | Compact encoding experiment (e.g., CBOR) with explicit size/fidelity trade-off | Only if TAS indicates an event-size budget | Q-05 |

## Gated on TAS input (Level 3)
* Load a TAS representative contact plan and link share into a profile → mapping from complete profiles to runnable scenarios (currently `ScenarioNotRunnable` by design).
* Model **TAS's current delivery policy** as an additional baseline policy.
* Replace controlled SLA targets with operational latency requirements; replace the availability offset with a measured distribution.
* PhiFireAI-style output adapter (detection format + confidence semantics).

## Explicitly not planned
Onboard software, flight qualification, CCSDS/BP implementation, Kafka/Kubernetes, production deployment, detection-model development.
