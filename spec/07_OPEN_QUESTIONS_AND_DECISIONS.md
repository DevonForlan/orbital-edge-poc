# 07 — Open Questions and Decisions

> Draft for internal review (2026-10-14), AI-assisted; requires human review. Decisions are technical working decisions for the PoC, not organizational commitments.

## 1. Decision log

| ID | Decision | Alternatives considered | Rationale / evidence | Reversible? |
|---|---|---|---|---|
| D-01 | Keep wildfire / potential fire as first use case | Maritime, flood, earthquake (USGS feed) | Open keyless detections (C-09), TAS PhiFireAI relevance (A-06); research gave no reason to change | Yes |
| D-02 | Keep post-detection orchestration positioning; no novelty claim for prioritized event delivery | Reposition as fusion product | OroraTech chain exists (A-20); fusion not in v0.1 scope | Yes |
| D-03 | Confidence kept in source scheme (discriminated union); no probability conversion | Normalize to [0,1] (as in P-01 App. A) | C-02, C-06 | Contract change |
| D-04 | Eight timestamps, each with `basis` | Single `observed_at` | C-02 (no availability time in data) | Contract change |
| D-05 | Deterministic UUIDv5 event IDs from source identity | Random UUIDv4 | Reproducibility; duplicate detection | Contract change |
| D-06 | Canonical JSON (`oe-c14n-v1`) for size and integrity; not claimed RFC 8785 | JCS library; CBOR | No extra dependency; honest naming | Yes |
| D-07 | Own deterministic engine (integer ms, no generators) instead of SimPy | SimPy (MIT, E-01), Ciw | Small single-link model; easier to prove determinism and invariants; heap fast path for static-key policies; SimPy remains an option for multi-resource models | Yes |
| D-08 | Common random numbers for failures `(seed, event, attempt)` | Global RNG stream | Fair comparison (identical fate per attempt across policies) | Yes |
| D-09 | Orbital Edge v0.1 policy = aging (floor 2) + demote-unmeetable + EDF within level | Pure EDF; drop infeasible | EDF domino effect (B-30); "never drop by policy" keeps comparisons fair | Yes (versioned) |
| D-10 | EDF included only as ablation, not as a required baseline | Fourth baseline | Brief requires 3 baselines; EDF helps attribute effects | Yes |
| D-11 | `deliver_late` default; `drop` supported | Drop on expiry (BPv7 lifetime analogue) | Late delivery still has operational value; both modes testable | Yes |
| D-12 | `resume` default for partial transmission; `restart` supported; `fit-check` future | — | CFDP freeze/thaw analogue (B-09); B-recommended modes | Yes |
| D-13 | No database in v0.1 (in-memory API store; JSON run outputs) | MongoDB, SQLite | Reproducibility, zero infrastructure on Windows; repository interface allows SQLite later | Yes |
| D-14 | JSON (not YAML) for policy/scenario configs | YAML | No extra dependency; JSON Schema validation | Yes |
| D-15 | No frontend code in v0.1; wireframes + data contracts only | React app | Brief: "UI wireframe and data contract only" | — |
| D-16 | Pin FIRMS NOAA-20 snapshot (not S-NPP), derive subsets by script | Live API polling | S-NPP ends 2026-11-02 (C-03); reproducibility | Yes |
| D-17 | Aging parameters: step 1,800 s, max +2 levels, floor level 2 | floor 1 | Floor 1 would let aged low-priority events compete with true critical events | Yes (policy version) |
| D-18 | Run ID = hash of manifest incl. input fingerprint and **code sha256** | Timestamp-based IDs | Same inputs + code → same ID; any code change → new ID (found necessary after the aging-bug fix) | — |
| D-19 | Documents in English | Chinese | Audience includes TAS reviewers; existing proposal documents are English | Yes |

### Phase 5 decisions (2026-10-14)

| ID | Decision | Rationale |
|---|---|---|
| D-20 | Coverage = center + OFAT + 8 interactions (21 cells), not full factorial (405 cells) | Representative coverage at tractable cost; interactions chosen where effects could change sign |
| D-21 | 10 paired workload seeds per cell; report median, min, max and win/tie/loss counts, never a single best seed | Paired comparison removes workload noise between policies |
| D-22 | Classification tolerances (0.02 SLA; max(60 s, 5%) waits) and 80%-of-seeds rule | CONTROLLED_ASSUMPTION of the analysis; stated in every report |
| D-23 | Do not change the Orbital Edge v0.1 policy during Phase 5 even though P5-06 was found | Keep the policy under test fixed; propose v0.2 as a separate version |
| D-24 | Golden key-metric snapshots for S01/S02 as regression tests | Detect unintended behaviour changes; regenerate only with a recorded reason |
| D-25 | Load expressed as target offered load and converted to event count with a nominal event size; achieved load measured per run | Comparable across capacity levels; honest reporting of the real ratio |

### Phase 7 decisions — Scheduler v0.2 evaluation (2026-10-21, Issue #1; proposed in PR, owner approval pending)

| ID | Decision | Rationale |
|---|---|---|
| D-27 | v0.2 mechanisms implemented as named candidates `oe_v02_{a,b,c}` (version `0.2.0-candidate`); `orbital_edge` v0.1 unchanged | Policy under test stays fixed; v0.1 outputs byte-identical |
| D-28 | Additive `QueueEntry.full_bytes` (design/10 D7) | Exact in-progress detection without changing semantics |
| D-29 | Two-stage evaluation: single mechanisms on non-hold-out cells → selection (guardrails pre-declared in design/10 §7.1; ranking fixed in the tool before stage-1 results were inspected; v0.1-on-tie tie-break = post-proposal conservative rule) → combination on all cells incl. hold-outs; seed extension (1011–1030) for mixed guardrail cells | Limits tuning to the evaluation set (design/10 §6) |
| D-30 | Hold-out cells read from the stage-1 config by the tools (single source of truth) | Found a hard-coded id mismatch during report generation (fixed before reporting) |
| D-31 | Scenario JSON schema: the `policies` enum gains the v0.2 candidate names (additive; existing scenario files stay valid) | Scenario model uses the policy registry |

## 2. Defects found and fixed during this round

| ID | Defect | How found | Fix |
|---|---|---|---|
| BUG-01 | Aging formula `max(floor, level − promo)` **demoted** level-1 events to the floor (2), so critical events lost precedence under the Orbital Edge policy (S02 critical p95 wait ≈ 123,700 s vs ≈ 4,900 s for strict priority) | Result inspection + targeted debug of who was transmitted while a critical event waited | `min(level, max(floor, level − promo))`; regression tests `test_aging_promotes_but_never_demotes`, `test_aged_event_never_overtakes_critical` |
| BUG-02 | FIRMS adapter assumed `l/n/h` codes and an `instrument` column; the keyless CSV uses `low/nominal/high` and has no `instrument` | Research (C-09) before first real ingest | Accept both spellings; instrument from provenance sidecar |
| BUG-03 | S08 relabelled synthetic records lacked *all* provenance fields, so the test could not show field-specific rejection | Test failure | Start from complete (marked synthetic-test) provenance, remove only named fields |
| BUG-04 | API 422 error detail echoed a datetime input → JSON serialization error (HTTP 500) | API test | `include_input=False` |
| BUG-05 | Run ID did not change when code changed | Observed identical S01 run ID before/after BUG-01 fix | Code sha256 in manifest (D-18) |

## 3. Open questions

| ID | Question | Owner | Blocking? |
|---|---|---|---|
| Q-01 | Does a v0.1 PoC Specification or `orbital_edge_poc_context.md` exist elsewhere? If so, reconcile with v0.2. | Devon | No |
| Q-02 | Which TAS team/mission could provide Level 3 parameters (spec/04 §6)? | TAS (TAS_INPUT_REQUIRED) | Blocks L3 |
| Q-03 | What is TAS's **current delivery policy** for detection outputs (the real baseline)? | TAS | Blocks L3 |
| Q-04 | What does a PhiFireAI output look like (fields, confidence semantics, size)? | TAS | Blocks realistic adapter |
| Q-05 | What event-size budget is realistic; is a compact encoding needed? | TAS + engineering | No (v0.2+) |
| Q-06 | Which recipients/workflows matter for a representative operational use case? | TAS / users | No |
| Q-07 | Should SLA be framed as monitoring/escalation (recommended by research) rather than a target to "meet"? | Product | No |
| Q-08 | Is multi-source fusion (FIRMS + geostationary + commercial) the main value to test next? | Product + TAS | No |
| Q-09 | Confidence encoding of FIRMS API / archive outputs (UNVERIFIED) | Engineering (needs MAP_KEY) | No |
| Q-10 | Starlette deprecation warning for `httpx` in TestClient — upgrade path (`httpx2`) | Engineering | No |
| Q-11 | Cross-platform reproducibility (Linux vs Windows) of outputs | Engineering | No |
