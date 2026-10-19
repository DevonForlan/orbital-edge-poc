# 07 — Test Strategy

> Draft for internal review (2026-10-14), AI-assisted; requires human review. Run: `cd poc; .venv\Scripts\python -m pytest -q` (≈2 min on a laptop; all offline).

## 1. Test layers

| Layer | File | What it proves |
|---|---|---|
| Unit — contract | `tests/test_event_object.py` | Required sections; deterministic IDs; categorical/percent confidence not probability; calibrated probability needs reference; GeoJSON ranges; timestamp basis and ordering; simulation-block consistency; unknown fields rejected; integrity tamper detection; size self-consistency; verbatim source-native; provenance rejections (V01, V04); CloudEvents required attributes |
| Unit — rules | `tests/test_priority_policy.py` | Rule evaluation + reason codes (parametrized); priority ≠ confidence; default rule; order independence; 8 invalid-policy cases; deadline derivation and routing |
| Unit — schedulers | `tests/test_scheduling_policies.py` | FIFO / strict priority / tie-breaking total order; aging promotes, never demotes (BUG-01 regression); aged events never overtake critical; starvation prevention vs strict priority; EDF-within-level + unmeetable demotion; policies do not mutate; inlined Orbital Edge `select` = `min(sort_key)` on 600 random queues; lifecycle transitions |
| Engine | `tests/test_simulator_engine.py` | Exact timing on hand-checkable cases; partial resume/restart; outage splitting; overlap rejection; overhead; common random numbers across policies; drop vs deliver-late; horizon handling; webhook retries/ack arithmetic; duplicate IDs; determinism; nearest-rank percentile; SLA-miss counting of undelivered; heap fast path = linear scan |
| Schema / API contract | `tests/test_schemas_and_api.py` | Committed JSON Schemas = code (drift); events validate against committed schema (Draft 2020-12 validator); shipped policy/scenarios validate against schemas; health; ingest → query → workflow-entry → ack round trip incl. 403/409/422 paths; rejection listing; scenarios + replay + results |
| Experiments — fairness, invariants, reproducibility | `tests/test_experiments.py` | Matrix completeness; three baselines in every scenario; L1 labelling; invariants for every scenario/policy; identical inputs and capacity across policies; S08 exact reason codes; S07 accounting; S09 repeat identity; S10 public-only data with complete provenance; infeasibility visible; byte-identical output files; no wall clock in outputs; seed sensitivity; L2/L3 profiles refuse to run; TAS template empty; unsourced values rejected |
| Public data | `tests/test_public_data.py` (marker `public_data`) | Hashes of raw + subsets match sidecars; subset records parent hash; header equals verified header; real rows ingest with categorical confidence and UTC times; verbatim source row; HHMM parsing; unknown confidence is an error; MODIS percent scheme |

## 2. Scheduler invariants (checked on every run, `experiments/invariants.py`)

| ID | Invariant |
|---|---|
| I1 | Conservation: every input event has exactly one final record |
| I2 | Capacity: Σ transmitted bytes ≤ offered capacity after outages |
| I3 | Causality: queue entry ≥ availability; first tx ≥ queue entry; completion > first tx |
| I4 | Delivered events transmitted at least size + overhead |
| I5 | Attempts ≤ max_attempts |
| I6 | No transmission starts before availability |
| I7 | FIFO: without failures and with resume, completion order = availability order |

## 3. Experiment fairness tests
See `spec/04_BASELINE_DEFINITION.md` §3 for the rule → test mapping.

## 4. What is not yet tested
Load sweeps / sensitivity; cross-platform byte identity (Linux); property-based tests (e.g., Hypothesis) for the engine; API concurrency; performance regression thresholds; a real HTTP webhook sender.
