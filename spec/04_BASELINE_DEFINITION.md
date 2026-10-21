# 04 — Baseline Definition

> Draft for internal review (2026-10-14), AI-assisted; requires human review. Source IDs → `research/04_SOURCE_REGISTER.md`.

## 1. Three levels

| Level | Purpose | Parameter origin | Status |
|---|---|---|---|
| **L1 Controlled Simulation** | Compare scheduling policies under identical, fully specified conditions | CONTROLLED_ASSUMPTION | Implemented (S01–S10) |
| **L2 Public Representative Mission** | Bound conclusions with publicly documented parameters of *one* mission at a time | Public sources only, per parameter | Profiles recorded; not runnable (missing parameters) |
| **L3 TAS Representative Operational** | Compare against the operational reality TAS sees, including its current delivery policy | TAS input | Template only; no values |

## 2. Level 1 — policies

| Policy | Definition (`poc/src/orbital_edge/policies/scheduling.py`) | Uses priority | Uses deadline | Aging |
|---|---|---|---|---|
| `fifo` | Order by `(available_at, event_id)` | ✘ | ✘ | ✘ |
| `priority_only` | Order by `(level, available_at, event_id)` (strict priority) | ✔ | ✘ | ✘ |
| `orbital_edge` v0.1 | Order by `(effective_level, unmeetable, deadline, available_at, event_id)`; see spec/01 §6.5 | ✔ | ✔ | ✔ |
| `edf` (ablation only) | Order by `(deadline, available_at, event_id)` | ✘ | ✔ | ✘ |
| `oe_v02_*` (Phase 7 candidates, not baselines) | v0.1 key extended with optional SLA-relative aging, native-first ordering for promoted entries and in-progress (resume) handling; see design/05 §2b, design/10 | ✔ | ✔ | ✔ |

All policies are non-preemptive within a window and re-chosen at every decision point (after completion, at window start, after an interruption).

## 3. Level 1 — fairness rules (enforced, tested)

| Rule | Mechanism | Test |
|---|---|---|
| Same detection inputs | Workload built once per scenario in `runner.prepare()` | `test_inputs_identical_across_policies` |
| Same arrival timestamps | Part of `SimEvent`; fingerprinted | fingerprint check before each policy run |
| Same payload characteristics | `size_bytes` = Event Object canonical size + identical inline evidence bytes; policy cannot change it | `test_payload_size_does_not_depend_on_policy` |
| Same communication windows / capacity | One contact plan + outages per scenario; offered capacity reported per policy | `test_fifo_and_others_use_same_capacity` |
| Same duration | One `horizon_s` per scenario | fingerprint |
| Same workload | One workload per scenario | fingerprint |
| Same failure conditions | Common random numbers: fate of (seed, event, attempt) identical across policies | `test_failures_use_common_random_numbers_across_policies` |
| Same random seeds | One seed per scenario | `test_seed_changes_workload` (sensitivity) |
| Same service capability | All policies get the same Event Object, same workflow handoff model, same API | Design: functional value assessed separately (spec/02) |
| Only the policy varies | `fingerprint()` recomputed and compared before each policy | `AssertionError("fairness violation…")` in runner |

**Avoided unfair comparisons:** Orbital Edge does not get a smaller payload, extra capacity, a different input set, or exclusive workflow features. Functional value of the Event Object (provenance, lifecycle, workflow entry) is evaluated in S07/S08/S10 and API tests, not credited to scheduler performance.

## 4. Level 1 — what Level 1 can and cannot show

* **Can:** relative behaviour of policies under controlled conditions; correctness and reproducibility of the PoC; trade-offs (who gains, who pays); whether SLA targets are even feasible under a given contact plan.
* **Cannot:** any statement about a real mission's latency, bandwidth or operations; that the controlled parameters are realistic.

## 5. Level 2 — public mission profiles

Format: `poc/scenarios/mission_profiles/*.json` (schema `mission_profile.v0.1.0`). One file = one mission. Each parameter: `value`, `unit`, `definition`, `status ∈ {verified_public_fact, source_document_claim, to_be_obtained, tas_input_required}`, `source_ids`, `applicability`, `required_for_simulation`. A sourced status requires a value and ≥1 source ID; an unobtained status forbids a value (validated).

| Profile | Recorded public parameters (sources) | Missing required (待取得 / to be obtained) |
|---|---|---|
| `L2_sentinel2` | Altitude 786 km (A-10); swath 290 km (A-10); revisit 5 d (A-09); real-time stream 490 Mbit/s (A-09); EDRS 1.8 Gbit/s (A-11); up to 90 min delay without relay (A-13); one L2A product 130,222,032 B (C-17, single sample) | `contact_windows`, `link_share_for_events`, `onboard_event_availability_latency` |
| `L2_phisat2` | Launch 2024-08-16 (A-03); 510 km SSO (A-04); GSD 4.8 m (A-04; 4.75 m per C-24 — discrepancy noted); ~12 acquisitions/day (A-04); up to 45 min processing (A-04); S/X-band (A-04); PhiFireAI returns nothing when no fire (A-06) | `downlink_rate_bps`, `contact_windows`, `event_output_size_bytes`, `onboard_event_availability_latency` |

Rules: parameters of different missions are never mixed (e.g., Sentinel-2 EDRS rate with Φsat-2 orbit); the 520 Mbit/s Sentinel-2 figure is excluded (UNVERIFIED); FIRMS detections are never combined with a NOAA-20 downlink model (FIRMS products are ground-processed from full downlinks).

## 6. Level 3 — TAS Representative Operational Baseline (parameters required)

Template: `poc/scenarios/mission_profiles/L3_tas_template.json` (all values `null`, status `tas_input_required`).

| # | Parameter | Unit / format | Why it is needed | Required to run |
|---|---|---|---|---|
| 1 | Representative mission / mission class | text | Scope of conclusions | |
| 2 | Orbit class | text | Contact geometry context | |
| 3 | Representative contact plan (≥48 h) | windows: start, end, rate | Core of the delivery simulation | ✔ |
| 4 | Usable downlink rate per window | bit/s | Capacity | ✔ |
| 5 | Capacity share available to an event channel | fraction | Events share the link with payload data | ✔ |
| 6 | Typical full data-product size | bytes | Raw-data path context | |
| 7 | Detection output format and confidence semantics (e.g. PhiFireAI output) | schema | Adapter + confidence scheme | ✔ |
| 8 | Event size budget | bytes | Serialization constraint | ✔ |
| 9 | Acquisition-to-availability latency of detections | s (distribution) | Replaces the CONTROLLED_ASSUMPTION offset | ✔ |
| 10 | **Current delivery policy** | description / algorithm | The true operational baseline to compare against | ✔ |
| 11 | Link loss and retransmission behaviour | model | Failure model | |
| 12 | Operational latency requirement per event class | s | Replaces controlled SLA targets | ✔ |
| 13 | Ground-segment handoff path | description | Workflow model | |
| 14 | Operational use case and recipients | text | Routing and priority rules | |

No value is filled in without a TAS source reference. Until then, any mission-level statement remains out of scope.
