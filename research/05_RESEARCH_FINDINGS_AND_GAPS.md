# 05 — Research Findings and Gaps

> Internal pre-validation research (2026-10-14), AI-assisted; requires human review. Source IDs → `04_SOURCE_REGISTER.md`.

## 1. Key findings (what changes because of the research)

| # | Finding | Tag | Consequence for the spec (see `spec/01` §2) |
|---|---|---|---|
| F1 | The full chain "onboard detection → high-priority downlink → event notification → API" already exists for wildfire in a closed, single-provider form (OroraTech). | SOURCE_DOCUMENT_CLAIM (A-20) | Do not claim novelty of prioritized event delivery. Position Orbital Edge as a **provider-neutral post-detection orchestration layer** whose value must be shown by measurement. Core positioning unchanged. |
| F2 | The dominant delivery latency is waiting for the next contact, not processing. | SOURCE_DOCUMENT_CLAIM (A-20, A-42); consistent with B-23 | Scheduling can only redistribute waiting *within* available capacity. The PoC must separate **contact wait** (unavoidable) from **contention wait** (policy-dependent) and report SLA **feasibility** per event. Added metrics. |
| F3 | BPv7 has no priority field; TM/AOS leave multiplexing to the mission. | VERIFIED_PUBLIC_FACT (B-02, B-11, B-12) | Priority/SLA is an orchestration-layer attribute. The PoC must not claim protocol support. |
| F4 | Non-preemptive EDF is not generally optimal; EDF collapses under overload (domino effect). | VERIFIED_PUBLIC_FACT (B-29, B-30) | The Orbital Edge v0.1 policy demotes deadline-unmeetable entries within a level instead of serving them first; EDF is kept only as an ablation reference. |
| F5 | VIIRS confidence is categorical and not a probability; MODIS is 0–100 on its own scale. | VERIFIED_PUBLIC_FACT (C-02, C-06) | Confidence is a discriminated union per scheme with `is_probability`; adapters reject unknown codes. The Supporting Document's illustrative `confidence: 0.87` (P-01 App. A) is **superseded**. |
| F6 | FIRMS gives overpass time only; no availability, downlink or publish time. | VERIFIED_PUBLIC_FACT (C-02) | Eight distinct timestamps with an explicit `basis` (`source`/`wall_clock`/`simulated`); availability = observation + CONTROLLED_ASSUMPTION offset. |
| F7 | Φsat-2 moved from AI-results-only to full L1 release. | VERIFIED_PUBLIC_FACT (A-07) | Event Objects must carry evidence references; raw data path stays. |
| F8 | A v0.1 Event Object is ≈4.1–4.7 KB in canonical JSON. | ENGINEERING_INFERENCE (own measurement) | No bandwidth-reduction claim; compact encoding is future work and needs its own validation. |
| F9 | No public mission publishes the parameters needed for a mission-representative event-delivery simulation (contact plan + event channel rate + availability latency). | VERIFIED_PUBLIC_FACT (absence on official pages: C-23..C-25, A-03..A-13) | Level 2 profiles can document context but are **not runnable**; mission-level conclusions require Level 3 TAS input. |
| F10 | Wildfire remains a suitable first use case: open, keyless, well-documented detections exist (FIRMS), and TAS developed PhiFireAI. | VERIFIED_PUBLIC_FACT (C-02, C-09, A-06) / ENGINEERING_INFERENCE | **Keep wildfire** as v0.1 use case. No alternative proposed. |

## 2. Is Orbital Edge "just integration"?

Yes, every building block exists (A-xx). Integration value is therefore the only possible innovation, and it is **testable** in these specific forms (ENGINEERING_INFERENCE):

1. **Contract value:** one Event Object that preserves source semantics (confidence scheme, verbatim attributes) with complete provenance, timestamps with basis, and integrity hash — measurable as provenance/lifecycle completeness and schema validity on real FIRMS data (S08, S10).
2. **Policy value:** under identical constraints, a priority + deadline + aging policy changes the distribution of who waits, by how much, and who misses — measurable against FIFO and strict priority (S01–S06), including its costs.
3. **Honesty value:** feasibility reporting prevents SLA claims that physics forbids — measurable as the count of events flagged infeasible vs. missed.
4. **Workflow value:** lifecycle and acknowledgment make delivery auditable — measurable in S07.

Value that **cannot** be shown in v0.1: real latency improvement for any mission, bandwidth savings, customer willingness to pay, multi-source fusion benefit.

## 3. Gaps

### 3.1 Missing project inputs

| Gap | Impact | Action |
|---|---|---|
| `orbital_edge_poc_context.md` not found | No context file to reconcile | Recorded; P-01/P-02 used as baseline |
| PoC Specification v0.1 not found | v0.2 had to be reconstructed from P-01/P-02 | `spec/01` lists every v0.1 element it derives from |

### 3.2 Evidence gaps (UNVERIFIED items that matter)

| Item | Why it matters | Next step |
|---|---|---|
| FIRMS API / archive confidence encoding (`l/n/h`?) and presence of `instrument`/`type` columns | Adapter robustness | Obtain a MAP_KEY and verify; adapter already accepts both spellings |
| Sentinel-2 NRT timeliness figure and X-band rate in a primary source | Level 2 profile | Locate ESA mission requirements document |
| Φsat-2 processor board, PhiFireAI in-orbit performance, AI-result availability on Insula | Level 2 profile; TAS relevance | Ask TAS (PhiFireAI is a TAS application) |
| Current CCSDS BPv7 Blue Book status | Wording of protocol statements | Re-check ccsds.org index |
| Textbook references for aging/starvation | Citation quality only | Optional |
| Licences of uvicorn, jsonschema, geojson-pydantic | Dependency hygiene | Check before any distribution |
| Contract-level SLAs of GSaaS providers | Market context | Not public; interviews |

### 3.3 Parameters only TAS can provide (TAS_INPUT_REQUIRED)

Representative contact plan (≥48 h), usable downlink rate per window, capacity share available to an event channel, detection-output format and confidence semantics of a representative onboard application (e.g. PhiFireAI), event size budget, acquisition-to-availability latency, the **current delivery policy** (the true operational baseline), link loss/retransmission behaviour, operational latency requirements per event class, ground handoff path. Template: `poc/scenarios/mission_profiles/L3_tas_template.json`; list with rationale: `spec/04_BASELINE_DEFINITION.md` §6.

## 4. Risks surfaced by research

| Risk | Likelihood | Mitigation |
|---|---|---|
| Reviewer reads simulated results as mission performance | Medium | Every run output carries a disclaimer, `measurement: simulated`, `parameter_origin`; the comparison table repeats it |
| Policy tuned to look good on our own scenarios | Medium | Fairness tests (identical fingerprint), invariants, ablation (EDF), results reported including where Orbital Edge is worse; policy parameters fixed in a versioned file before runs |
| Licence contamination | Low | Avoid list (n8n, Convoy, Hook0, GPL sims); no copied code |
| Data drift (FIRMS NRT replaced by SP) | High over months | Pinned snapshot with hash; runner refuses modified files |
