# Limitations register — Orbital Edge PoC

> One place for every known limitation. Other documents link here instead of repeating the list. AI-assisted; requires human review. Status 2026-10-28 (Issue #6).

## A. Mission and model (simulation)
| ID | Limitation | Effect | Source |
|---|---|---|---|
| L-01 | Contact plans, capacities, loads, SLA targets and tolerances are CONTROLLED_ASSUMPTIONs | No result describes a real mission | `spec/02`, `reports/PHASE5_LIMITATIONS.md` |
| L-02 | Single link, constant rate per window, non-overlapping windows; no link physics | Real capacity varies within and across passes | `reports/PHASE5_LIMITATIONS.md` §2 |
| L-03 | No protocol model (no CCSDS, no DTN / Bundle Protocol, no ground-station network) | Protocol overheads and behaviours are not represented beyond a per-message overhead constant | `design/05` |
| L-04 | No onboard runtime: nothing runs on flight hardware; no onboard compute or memory constraint | Onboard feasibility unknown (TAS_INPUT_REQUIRED) | `CLAUDE.md` |
| L-05 | Availability = observation + a constant offset (0 s in S10); queue entry = availability | Real onboard/ground availability distributions unknown | `DEVELOPMENT_STATUS` §8 |
| L-06 | Deadlines = availability + per-level constant; `deliver_late` mode only | EDF inside a level equals FIFO; drop-on-expiry not swept | Phase 5 limitations |
| L-07 | Synthetic arrivals (Poisson) except S10 | Real burst structure only represented by S10 | Phase 5 limitations |
| L-08 | Aging parameters fixed (step 1,800 s, +2 levels, floor 2); L2 cost depends on them | Adverse L2 cells in overload | Phase 5 / Phase 7 #1 |
| L-09 | 10 seeds per cell, medians and ranges, no confidence intervals; one-factor-at-a-time plus 8 interactions | Borderline cells may move class | Phase 5 limitations §3 |
| L-10 | The "unmeetable" check uses the current window rate (heuristic) | Can misjudge with heterogeneous rates | `DEVELOPMENT_STATUS` §8 |
| L-11 | No TAS mission parameters; no flight data; Level-2 / Level-3 profiles cannot run | Representative validation impossible today | `TAS_INPUT_REQUIREMENTS.md` |

## B. Data
| ID | Limitation | Effect |
|---|---|---|
| L-20 | One public dataset: NASA FIRMS NOAA-20 VIIRS NRT snapshot (2026-10-12/13), Australia subset of 7,585 rows | FIRMS is a ground-processed public product, not spacecraft output |
| L-21 | Watch zones are illustrative (Italy), so S10 (Australia) has no level-1 events | S10 does not exercise the critical path |
| L-22 | NRT records are later replaced by standard-quality data; point-in-time snapshot | Snapshot is fixed by sha256 |
| L-23 | FIRMS API/archive confidence encoding not verified (needs a MAP_KEY) (Q-09) | Only the keyless CSV format is supported |

## C. Delivery service (ground, local)
| ID | Limitation | Effect |
|---|---|---|
| L-30 | Loopback endpoints only (enforced); local webhook timings are LOCAL_MEASUREMENTs | Not network, internet or mission latency |
| L-31 | Single process, local SQLite, one shared connection serialised by a lock (#37) | No horizontal scaling; no multi-process dispatcher on one database |
| L-32 | No production authentication or TLS for the API; webhook signing secrets come from env vars or runtime only | Not deployable as a service |
| L-33 | The audit log is hash-chained, but tail truncation needs an external anchor (head hash kept elsewhere) | Not tamper-proof on its own |
| L-34 | Delivery is at-least-once; the receiver de-duplicates on `webhook-id` | No exactly-once transport claim |
| L-35 | Circuit breaker keyed by the configured URL string; opt-in; state per database | No cross-instance coordination |
| L-36 | Starlette TestClient deprecation warning in tests (Q-10) | No functional effect |
| L-37 | Redrive is operator-initiated and delivery-level; a redriven delivery can succeed while its Event Object stays `failed` (never reopened, D3 = A) | Consumers must read `effective_delivery_status` / the timeline deliveries, not only the Event Object state |
| L-38 | `e2e-replay` uses replay-only retry and breaker settings (short backoff and cool-down) and an in-process mock receiver | Ground timings show the mechanism, not a production schedule |

## D. Time bases
| ID | Limitation | Effect |
|---|---|---|
| L-40 | The simulated space hop and the wall-clock ground hop are separate clocks; no end-to-end latency exists (owner decision D5 = A) | The system cannot state detection-to-workflow latency |
| L-41 | Cross-platform byte-identity of generated reports not tested (Q-11) | Determinism verified on Windows / Linux CI only for the tested artefacts |

## E. Process
| ID | Limitation |
|---|---|
| L-50 | Research and code are AI-assisted; some research items are UNVERIFIED (`research/05` §3.2); everything requires human review |
| L-51 | No customer validation, no TAS collaboration, no organisational commitment (independent personal project) |
