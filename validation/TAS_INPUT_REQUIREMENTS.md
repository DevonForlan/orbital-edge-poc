# External inputs required for representative validation

> Every item below is **TAS_INPUT_REQUIRED** (or input from another mission partner). **None of these inputs has been obtained.** No value is filled in, and none may be invented. AI-assisted; requires human review. Status 2026-10-28 (Issue #6).

| # | Input | Why it is needed | Where it would plug in | Status |
|---|---|---|---|---|
| T-01 | Representative contact plan: pass times, durations and ground stations for the target constellation | Replaces the controlled window patterns (L-01, L-02) | `mission_profile` / scenario contact plan | TAS_INPUT_REQUIRED |
| T-02 | Event-channel capacity: share of the downlink available to event messages, and the data rate per pass | Replaces controlled capacities | scenario `link` | TAS_INPUT_REQUIRED |
| T-03 | Payload / event size constraints: maximum message size and encoding expectations | Event Object v0.1 is ≈4.1–4.7 KB, not optimised (Q-05) | Event Object encoding, `size_bytes` | TAS_INPUT_REQUIRED |
| T-04 | Current delivery policy used by the mission | Needed as an additional, real baseline (not among today's baselines) | `policies/scheduling` baseline | TAS_INPUT_REQUIRED |
| T-05 | Latency / SLA expectations per event class (operational, not simulated targets) | SLA targets are controlled simulation targets today | priority policy SLA table | TAS_INPUT_REQUIRED |
| T-06 | Detection output contract (for example PhiFireAI): fields, confidence scheme, cadence, availability delay | Today's input contract is FIRMS-like (`DetectionInput`) | ingest adapter | TAS_INPUT_REQUIRED |
| T-07 | Detection availability distribution onboard / at the ground | Availability = observation + constant today (L-05) | `SimulationContext.availability_offset_s` | TAS_INPUT_REQUIRED |
| T-08 | Onboard compute and memory constraints, if any orchestration runs onboard | No onboard runtime exists (L-04) | architecture decision | TAS_INPUT_REQUIRED |
| T-09 | Message protocol expectations (CCSDS / DTN / ground-segment interfaces) | Not modelled (L-03) | delivery / link model | TAS_INPUT_REQUIRED |
| T-10 | Ground workflow endpoints and their acceptance semantics (who acknowledges, when) | Today: local mock receiver only | Event Delivery Service endpoints (still loopback in this PoC) | TAS_INPUT_REQUIRED |
| T-11 | A representative Level-3 mission profile (all of T-01 … T-07 together) | Enables a runnable representative scenario | `scenarios/`, `mission_profiles/` | TAS_INPUT_REQUIRED |
| T-12 | Technical review by the partner's engineers of the validation package | Independent check of assumptions and results | `validation/` | TAS_INPUT_REQUIRED |

**Not required from the partner:** public data (NASA FIRMS is already replayed), and software components already implemented locally.
