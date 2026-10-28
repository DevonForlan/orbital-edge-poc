# Claims register — Orbital Edge PoC

> **Purpose:** every claim that may appear in a deck, demo, e-mail or report, with its evidence class, safe wording and forbidden wording. **Owner review is required before any external use.** AI-assisted; requires human review.
> **Status:** 2026-10-28, final for the release candidate (Issue #6). C-15 and C-16 become usable on `main` when PR #53 is merged.

## Evidence classes
| Class | Meaning |
|---|---|
| CONTROLLED_ASSUMPTION | A parameter we chose (loads, capacities, windows, SLA targets, tolerances). Not a real satellite value |
| MEASURED_SIMULATION_RESULT | A number produced by the deterministic simulator under controlled assumptions. Not mission performance |
| LOCAL_MEASUREMENT | Measured on one local machine over loopback HTTP (delivery service, tests). Not network or mission latency |
| PUBLIC_DATA_REPLAY | Real public records (NASA FIRMS) replayed as input. Ground/public source data, not spacecraft output |
| TAS_INPUT_REQUIRED | Cannot be settled without input from Thales Alenia Space or another mission partner |

## Claims
| # | Claim | Evidence | Class | Safe external wording | Forbidden wording |
|---|---|---|---|---|---|
| C-01 | Orbital Edge is a post-detection orchestration layer: Event Object → priority / SLA → delivery orchestration → workflow | `CLAUDE.md`, `design/01–09` | positioning | "a proof-of-concept orchestration layer that takes detection results and prioritises and delivers them" | "detection AI", "onboard software", "flight system", "novel prioritised delivery" (it exists elsewhere, e.g. OroraTech) |
| C-02 | Under congestion (S02), Orbital Edge v0.1 raised the overall SLA-met rate (0.386 vs 0.135 strict priority, 0.078 FIFO) **and** lowered level-2 SLA-met (0.34 vs 0.73 strict priority) | `reports/RESULTS_SUMMARY.md` §S02, committed run `run-16c70a5f25de` (`reports/runs/S02_congestion/run-16c70a5f25de/comparison.md`); `DEVELOPMENT_STATUS` cites the earlier run id `run-688e80870708` with the same values | MEASURED_SIMULATION_RESULT | "in a controlled simulation with assumed link parameters, …, at the cost of level-2 events" (always both halves) | "improves SLA by 3×", "meets mission SLAs", any statement without the L2 trade-off |
| C-03 | Critical-event p95 queue wait in S02 stays at the strict-priority level (4,939 s vs 4,918 s; FIFO 106,065 s) | same | MEASURED_SIMULATION_RESULT | "keeps critical events at strict-priority level in the controlled congestion scenario" | "real satellite latency", "minutes to the ground" |
| C-04 | Phase 5 sweep (21 cells × 10 seeds × 8 policies): trade-off with L2 worse in 7 cells, L3 worse in 1 cell, worse overall in `O_sla_tight` | `reports/PHASE5_SCHEDULER_COMPARISON.md` §5 | MEASURED_SIMULATION_RESULT | "results depend on load and SLA assumptions; adverse cells are reported" | "consistently better", "robust across conditions" |
| C-05 | Scheduler v0.2 evaluation: 7,599 policy runs; no candidate passed all pre-declared guardrails; v0.1 remains the reference (owner decision #24: A / A / A) | `reports/PHASE7_SCHEDULER_V02.md`, #24 | MEASURED_SIMULATION_RESULT | "a pre-declared evaluation found no improvement that passed all guardrails" | "optimised scheduler", "v0.2 improves …" |
| C-06 | Late critical events (S03) wait 0–720 s under Orbital Edge vs 102–822 s strict priority vs 80,248–115,263 s FIFO | `reports/RESULTS_SUMMARY.md` S03 | MEASURED_SIMULATION_RESULT | "in the controlled scenario" | "real-time", "near-real-time delivery" |
| C-07 | 7,585 NASA FIRMS NOAA-20 VIIRS NRT records (Australia subset, 2026-10-12/13, sha256 `158b23b2…`) were ingested into valid Event Objects with complete provenance and 0 adapter errors | S10, dataset provenance sidecar | PUBLIC_DATA_REPLAY | "replayed public NASA FIRMS detections as input" | "tested on satellite data from orbit", "validated with real spacecraft output" |
| C-08 | Event Delivery Service sends signed (Standard Webhooks) CloudEvents to loopback endpoints with retry, idempotency (`webhook-id`), hash-chained audit and acknowledgment | `design/09`, `test_delivery.py` | LOCAL_MEASUREMENT (behaviour tested) | "a local reference implementation of reliable webhook delivery" | "production-ready", "secure delivery to emergency services", "tamper-proof audit" |
| C-09 | Opt-in per-endpoint circuit breaker defers deliveries to an unhealthy endpoint without consuming attempts, probes once, and survives restart | PR #35, PR #43 (merged); `test_breaker_dispatch.py` | LOCAL_MEASUREMENT | "local tests show …" | "guarantees availability" |
| C-10 | Local loopback webhook timings (enqueue → delivered, workflow → ack) | `delivery-metrics/1.0`, `e2e-timeline/1.0` ground section | LOCAL_MEASUREMENT | "on a local machine over loopback" | "end-to-end latency", "detection-to-workflow latency", any sum with simulated times |
| C-11 | Simulated space hop and wall-clock ground hop are reported separately; no cross-basis latency is computed | `design/12`, `validate_timeline` | design property (tested) | "two separate clocks, never combined" | "total latency from detection to action" |
| C-12 | A v0.1 Event Object is ≈4.1–4.7 KB in canonical JSON | Phase 4 records | MEASURED_SIMULATION_RESULT (sizes of generated objects) | "verbose v0.1 encoding, not optimised" | "fits the downlink budget" (budget unknown: TAS_INPUT_REQUIRED) |
| C-13 | Fair comparison: every policy gets identical workload, contact plan, sizes, failures and seed (fingerprint enforced) | `spec/04`, `runner.fingerprint` | design property (tested) | "same inputs for every policy" | — |
| C-15 | Operator redrive re-sends a failed or dead-lettered delivery with the same `delivery_id` and payload; the receiver applies it once even after a lost response; the Event Object is never reopened | PR #52 (merged); `test_redrive.py`; `reports/e2e/failure_recovery/S02` | LOCAL_MEASUREMENT | "receiver-side de-duplication gives one workflow item per delivery in local tests" | "exactly-once delivery", "guaranteed delivery" |
| C-16 | `e2e-replay` joins the simulated space hop and the loopback ground hop into `e2e-timeline/1.0` with a reproducible simulated section: S01 150 → 150 acknowledged; S10 7,585 records → 6,846 delivered, 739 not downlinked; S02 failure / recovery 982 / 982 delivered after recovery | PR #53; `reports/e2e/*/manifest.json` | MEASURED_SIMULATION_RESULT (space) + LOCAL_MEASUREMENT (ground) + PUBLIC_DATA_REPLAY (S10 input) | "a local end-to-end replay of simulated downlink and loopback delivery" | "end-to-end latency", "satellite-to-operator delivery time", "mission demonstration" |
| C-14 | Value for TAS / any mission | none | TAS_INPUT_REQUIRED | "would need representative mission inputs to assess" | "TAS validated", "TAS tested", "flight proven", "operational readiness", "mission SLA met" |

## Global forbidden wording
Never use any of the following for this project:
- flight validated, flight proven, onboard proven;
- TAS validated, TAS tested;
- real satellite latency, real mission SLA, operational readiness;
- production ready (for a satellite mission or otherwise);
- real-time guarantee;
- tamper-proof.

NASA FIRMS data is **public-data replay input**, not spacecraft validation.
