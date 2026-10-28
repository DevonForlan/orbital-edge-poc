# 10 — Scheduler v0.2 Proposal (Issue #1)

> **Status (2026-10-21): implemented and evaluated — no candidate adopted as default; `orbital_edge` v0.1 remains the default/reference policy.** Implementation and evaluation: PR #11 (outcome in §11, report `reports/PHASE7_SCHEDULER_V02.md`). History: proposal prepared 2026-10-19 (PR #9) with AI assistance (Claude Code) and written before implementation; §1–§10 are kept as proposed (with one implementation note in §10). Requires human review. The open decisions in §9 and the adoption decision (D9) remain with the owner. All numbers are **MEASURED_SIMULATION_RESULT** under **CONTROLLED_ASSUMPTION**s from the committed Phase 5 sweep (`reports/phase5/`, config `0102d9c0…`, code `c1089071…`); none describes a real mission or TAS system. This proposal does **not** assume that v0.2 will be better than v0.1.

## 1. Problems and evidence

Medians across 10 paired seeds unless stated; PO = Priority-only, OE = Orbital Edge v0.1. Source: `reports/phase5/results_long.json`, `paired_comparisons.json`, `reports/PHASE5_*.md`.

### 1.1 L2 regression is caused by aging

In every cell where OE's L2 SLA is classified *worse* than PO, the variant **without aging** restores L2 to PO's level; removing the other two mechanisms makes L2 collapse instead.

| Cell | L2 SLA PO | OE v0.1 | OE − aging | OE − deadline order | OE − feasibility |
|---|---|---|---|---|---|
| A01 S02 original (single seed) | 0.726 | **0.337** | 0.726 | 0.026 | 0.100 |
| O_load_severe_overload | 0.701 | **0.408** | 0.712 | 0.017 | 0.101 |
| O_capacity_low | 0.707 | **0.500** | 0.707 | 0.021 | 0.185 |
| I01 overload × critical-heavy | 0.632 | **0.534** | 0.652 | 0.051 | 0.105 |
| I05 overload × irregular | 0.637 | **0.582** | 0.637 | 0.081 | 0.313 |
| I06 overload × interrupted | 0.530 | **0.449** | 0.542 | 0.068 | 0.121 |
| O_load_overload | 0.722 | **0.681** | 0.725 | 0.072 | 0.365 |

Mechanism (ENGINEERING_INFERENCE, consistent with the table): aging lifts L3/L4 entries to effective level 2 (floor 2). Inside level 2, entries whose deadline can no longer be met are demoted (feasibility rule). Native L2 events have a 3,600 s target, shorter than the ≈5,100 s contact gap, so many are "unmeetable" at decision time and fall behind promoted, still-meetable L3/L4 entries.

### 1.2 Tight-SLA regression is caused by aging

| Cell | Policy | Overall | L2 | L3 | L4 | Macro |
|---|---|---|---|---|---|---|
| O_sla_tight (SLA ×0.5, load 1.0) | PO | 0.858 | 0.471 | 0.976 | 0.991 | 0.643 |
| | OE v0.1 | **0.782** | 0.472 | **0.833** | 1.000 | 0.614 |
| | OE − aging | 0.858 | 0.472 | 0.979 | 0.991 | 0.651 |
| I03 overload × tight | PO | 0.209 | 0.407 | 0.228 | 0.023 | 0.222 |
| | OE v0.1 | 0.668 | 0.418 | 0.696 | 0.839 | 0.532 |
| | OE − aging | 0.554 | 0.418 | 0.812 | 0.110 | 0.399 |

The aging step is a fixed 1,800 s for every level and SLA scale. With halved targets, an L4 event (target 21,600 s) is promoted two levels after 3,600 s — while it still has ≈18,000 s of slack — and displaces L3 events whose 5,400 s targets are now tight. The overload × tight cell shows the other side: aging is what gives L4 its SLA (0.839 vs 0.110).

### 1.3 Aging is the only starvation guard

| Cell | Lowest level never transmitted: PO | OE v0.1 | OE − aging | FIFO |
|---|---|---|---|---|
| O_load_severe_overload | 345 | 125 | 345 | 122 |
| A01 S02 original | 370 | 158 | 370 | 167 |

Removing aging is therefore not an option; it has to be re-shaped.

### 1.4 Abandoned partial transmissions (P5-06)

| Cell | Wasted bytes PO | OE v0.1 | OE − feasibility | Delivered PO / OE |
|---|---|---|---|---|
| A01 S02 original | 14,148 | **189,335** | 16,224 | 888 / 881 |
| O_load_severe_overload | 30,288 | **133,300** | 9,627 | 887 / 883 |
| I08 severe × critical-heavy | 3,841 | **64,894** | 4,648 | 886 / 884 |

The feasibility rule demotes a message that was interrupted at a window end once it becomes unmeetable; it is then starved and its sent bytes are wasted. (The ≈0.5–0.8 MB waste in the *interrupted* cells is identical for all policies — link failures — and is not a scheduler effect.)

### 1.5 Small critical-wait increases

OE's critical p95 wait (censored lower bound) is higher than PO's by +20 to +97 s in 6 cells, all classified *tie* (tolerance max(60 s, 5%)). Cause (ENGINEERING_INFERENCE): within L1, feasibility demotion moves unmeetable critical events behind meetable ones. v0.2 must not increase this.

## 2. Design goals and non-goals

**Goals:** remove or reduce the L2 and tight-SLA regressions and the partial-transmission waste **without** giving up starvation protection, without worsening L1 / critical waits, and without trading one level's regression for an overall-SLA gain.

**Non-goals:** changing v0.1, the simulator semantics, the metric definitions, the Event Object, the priority policy file, or the baselines; claiming any real-mission benefit.

## 3. Candidate mechanisms

All candidates keep v0.1's structure — lexicographic key over (effective level, feasibility, deadline, availability, id) — and change one element each. Each is a switch on `OrbitalEdgeParams` whose default reproduces v0.1 exactly.

### A — Resume preference (targets §1.4)

An entry is *in progress* if part of its current attempt has already been sent (remaining bytes < full message size).
* **A1 (exempt):** in-progress entries are never demoted by the feasibility rule.
* **A2 (exempt + first):** additionally, within the same effective level an in-progress entry is selected before entries that have not started.
Expected trade-off: less waste and more completed deliveries vs capacity spent finishing a message that will be late anyway. Evaluated, not assumed.

### B — SLA-relative aging (targets §1.2, §1.3)

Replace the fixed step by a step proportional to the entry's own SLA target: `promotion = ⌊wait / (β · target_level)⌋`, capped by `max_promotion_levels`, never below the floor, never a demotion. The target is derived as `deadline − availability` (available from existing fields). β ∈ {0.25, 0.5} (decision D1). Optional cap of one level (B′).
Expected trade-off: promotion happens only when an entry has consumed part of its own SLA, which removes premature promotion under tight targets; under moderate/relaxed targets aging becomes weaker, so starvation protection may decrease. Evaluated, not assumed.

### C — L2 protection: promoted entries never displace natives (targets §1.1)

* **C1 (native-first):** add a key element after the effective level: `0` for native entries of that level, `1` for promoted entries. A promoted L4 at effective level 2 then ranks after every native L2 entry but before all native L3 entries. Aging still overtakes lower levels (starvation guard), but no longer competes with the level it is promoted into.
* **C2 (floor 3):** aging floor raised from 2 to 3, so no entry can be promoted into L2. Simpler; weaker for L4 under overload.
* **C3 (minimum share per level, e.g. reserved fraction of each window):** considered and **deferred** — larger change, new parameters per level, harder to compare fairly.

### D — Combined candidate

`orbital_edge_v02` = A (variant chosen in D2) + B (β chosen in D1) + C (variant chosen in D3), plus ablations D − A, D − B, D − C to attribute effects (same method as Phase 5).

### Fairness between priority levels

No new metric module is needed. Fairness is judged per level with existing metrics: per-level SLA (overall and feasible-only), critical p95 wait (censored lower bound), lowest-level never transmitted, per-level maximum censored wait. Optional report-only summary (decision D5): Jain's index over per-level feasible-only SLA rates, computed in the report tool from existing columns.

## 4. Design trade-offs

| Topic | Option | Benefit | Cost / risk |
|---|---|---|---|
| Waste vs lateness | A1 / A2 | fewer wasted bytes, more deliveries | may finish late messages instead of starting on-time ones |
| Starvation vs class protection | B (β) | no premature promotion | weaker starvation guard at moderate SLA |
| L2 protection | C1 | aging keeps working for L3/L4 | one more key element (complexity) |
| | C2 | simplest | L4 rescue only up to level 3; may starve L4 more under overload |
| Overall vs per-level | — | the acceptance rule (§7) forbids accepting overall gains with per-level regressions | may reject candidates with large overall gains |
| Parameter count | B (β), A (variant), C (variant) | small, explicit | risk of tuning to synthetic cells → hold-out cells (§6.3) |

## 5. Planned module changes (for the implementation PR, not this one)

| Module | Change | v0.1 impact |
|---|---|---|
| `poc/src/orbital_edge/policies/scheduling.py` | New fields on `OrbitalEdgeParams` (`aging_mode`, `aging_sla_fraction`, `promoted_after_native`, `resume_mode`), all defaulting to v0.1 behaviour; new named variants (`orbital_edge_v02a…`, `orbital_edge_v02`, ablations) next to `ABLATIONS`; `sort_key` and inlined `select` extended | none (defaults = v0.1; golden tests) |
| `poc/src/orbital_edge/simulator/types.py` | **Only if D7 is approved:** additive `QueueEntry.full_bytes` to detect in-progress entries exactly (alternative without simulator change: `remaining_bytes < event.size_bytes`) | none (additive field) |
| `poc/src/orbital_edge/experiments/scenario.py` | Accept the new policy names | none |
| `poc/sweeps/phase7_scheduler_v02.json` | New sweep config (§6) | — |
| `poc/tools/phase7_reports.py` | Report generator (reuses Phase 5 report functions; adds candidate-vs-v0.1 tables and guardrail evaluation) | — |
| `poc/tests/test_phase7_scheduler.py` | Unit, equality, regression tests (§7.2) | — |
| Docs | `design/05` (§2a), `spec/04` (policies table), `spec/07` (decisions), `DEVELOPMENT_STATUS.md`, `reports/PHASE7_SCHEDULER_V02.md` (generated) | — |
| **Not changed** | `simulator/engine.py`, `experiments/metrics.py`, priority policy JSON + schema, Event Object + schema, scenarios S01–S10, Phase 5 config and outputs | — |

## 6. Experiment matrix

### 6.1 Policies (identical inputs per (cell, seed), fingerprint-checked)

| Group | Policies |
|---|---|
| Baselines | `fifo`, `priority_only`, `edf`, `priority_edf` |
| Reference | `orbital_edge` (v0.1, unchanged) |
| Single-mechanism candidates | `v02a1`, `v02a2`, `v02b25`, `v02b50`, `v02c1`, `v02c2` |
| Combined + ablations | `v02` (A+B+C per D1–D3), `v02_no_a`, `v02_no_b`, `v02_no_c` |

### 6.2 Cells

* **All 21 Phase 5 cells + 2 anchors** with the **same seeds** (1001–1010). The baseline and v0.1 rows must reproduce the committed Phase 5 rows byte-for-byte (regression check).
* **New stress cells** (CONTROLLED_ASSUMPTION): severe overload × tight SLA; severe overload × relaxed SLA; critical-heavy × tight SLA; overload with `expired_handling = drop`; overload with `partial_transmission = restart`.
* **Seed extension rule (pre-declared):** a cell whose primary label (§7.1) is *mixed* for a candidate is re-run with seeds 1011–1030; both results are reported.

### 6.3 Hold-out cells

To limit tuning to the evaluation set, three cells are evaluated only once after D1–D3 are fixed: `I05_overload_x_irregular`, `A02_S10_public_replay`, and the new drop-mode cell (decision D6).

### 6.4 Size and credibility

≈28 cells × 10 seeds × 15 policies ≈ 4,200 policy runs (≈20–30 min on 15 workers). Same credibility checks as Phase 5: invariants on every run, unit checks, deterministic replay of the first seed per cell, config and code hashes, policy versions, paired-seed classification with the Phase 5 tolerances.

## 7. Acceptance criteria

### 7.1 Decision rule (fixed before running; owner decides)

A candidate is **eligible to replace v0.1** only if, across all non-hold-out cells, using the paired classification (≥80 % of seeds, Phase 5 tolerances):

1. **L1 guardrail:** L1 SLA and critical p95 wait (censored lower bound) are never *worse* than v0.1 and never *worse* than Priority-only.
2. **L2 guardrail:** L2 SLA is never *worse* than Priority-only (removes the Phase 5 regression).
3. **No hidden regression:** no level's SLA is *worse* than v0.1 in any cell, unless the owner explicitly accepts a documented trade-off.
4. **Starvation:** lowest-level never-transmitted is not *worse* than v0.1 in more than 2 cells (decision D4 may tighten this).
5. **Tight SLA:** in `O_sla_tight`, overall and L3 SLA are not *worse* than Priority-only.
6. **Hold-out:** the hold-out cells do not contradict 1–5.

Overall or macro SLA improvements alone never make a candidate eligible. Outcomes are reported as *eligible / eligible with documented trade-offs / not eligible / inconclusive*, with adverse results listed. It is a valid outcome that **no candidate** is eligible and v0.1 (or Priority-only) remains the recommendation.

### 7.2 Engineering acceptance

* Golden snapshots for v0.1 and baselines unchanged; full `pytest` green locally and in CI.
* Phase 5 results reproduce byte-identically for the original policies.
* Unit tests per mechanism on hand-built queues: SLA-relative promotion arithmetic (incl. no demotion, cap, floor); native-first ordering; in-progress exemption and priority; tie-break totality.
* Inlined `select` equals `min(sort_key)` on randomized queues for every new variant.
* Invariants I1–I7 hold on every run; determinism and replay tests pass.
* Report and CSV/JSON generated by tools only; every number labelled.

## 8. Risks

| Risk | Mitigation |
|---|---|
| Tuning to synthetic cells (over-fitting) | pre-declared decision rule, hold-out cells, reporting all variants |
| Multiple comparisons (many candidates × cells × metrics) | label rule unchanged from Phase 5; seed extension rule; no single-cell claims |
| Resume preference finishes late messages at the expense of on-time ones | measured per level; guardrail 3 |
| Weaker aging increases starvation | guardrail 4; β variants |
| Feasibility check is a heuristic with heterogeneous window rates | irregular-rate stress cell considered for a later round (D8) |
| Results read as mission performance | labels and disclaimers in every report; Level 3 parameters still TAS_INPUT_REQUIRED |
| Breaking v0.1 or Phase 5 reproducibility | defaults = v0.1, golden tests, byte-identical Phase 5 re-run |

## 9. Open decisions for the owner

| ID | Decision | Proposed default |
|---|---|---|
| D1 | SLA-relative aging fraction β; one-level cap (B′) | test β ∈ {0.25, 0.5}; no cap in `v02`, cap as a variant |
| D2 | Resume preference variant | test A1 and A2; choose for `v02` from single-mechanism results before hold-out |
| D3 | L2 protection variant | test C1 and C2; C1 preferred for `v02` |
| D4 | Exact guardrail thresholds (§7.1, items 3–4) | as written |
| D5 | Report-only Jain fairness index over per-level SLA | yes (report tool only) |
| D6 | Hold-out cells | `I05`, `A02`, new drop-mode cell |
| D7 | Additive `QueueEntry.full_bytes` in the simulator types for exact in-progress detection | approve (additive, no semantic change); otherwise use `remaining_bytes < event.size_bytes` |
| D8 | Keep feasibility demotion inside L1 (source of the small critical-wait increases)? | keep in v0.2 candidates; evaluate an "L1-exempt" variant only if guardrail 1 fails |
| D9 | If a candidate is eligible, does it replace `orbital_edge` as the default policy? | no automatic replacement — both stay available; owner decides after the report |

## 10. Compatibility with v0.1

* `orbital_edge` keeps name, version `0.1.0` and behaviour; new policies get new names and versions.
* All new parameters default to v0.1 behaviour; golden tests for S01/S02 (all existing policies) must stay unchanged.
* Event Object v0.1.0, priority policy file and its schema, scenarios S01–S10, metrics definitions and the Phase 5 outputs are unchanged.
* Implementation note (2026-10-21): the scenario JSON schema's `policies` enum gains the candidate names (additive; existing scenario files remain valid, D-31).
* The only optional simulator-type change (D7) is additive.
* The implementation lands through a separate feature branch and pull request (`feat/1-scheduler-v02`), never directly on `main`.

## 11. Outcome of the evaluation (2026-10-21, implementation PR for Issue #1)

> Generated numbers: `reports/PHASE7_SCHEDULER_V02.md` and `reports/phase7/` (tools `poc/tools/phase7_select.py`, `poc/tools/phase7_reports.py`). All results are MEASURED_SIMULATION_RESULT under CONTROLLED_ASSUMPTION. AI-assisted; requires human review. The owner decides (D9).

**Runs:** stage 1 = 2,871 policy runs (27 cells, 11 policies), stage 2 = 3,948 (30 cells incl. 3 hold-outs, 14 policies), stage 3 = 780 (13 mixed cells, seeds 1011–1030). Invariants, unit checks and all replay checks passed; baseline and v0.1 rows of all Phase 5 cells reproduce the committed Phase 5 records (0 mismatches).

**Provenance of the selection procedure.** Provenance of the stage-1 selection: the guardrails R1–R6, hold-out cells and seed-extension rule are pre-declared in design/10 §6–§7 (reviewed in PR #9); the primary ranking (fewest guardrail violations, then fewest cells with a level worse than v0.1, then median macro-SLA delta) was fixed in `tools/phase7_select.py` before any stage-1 result was inspected and follows §7.1 / D2, but its exact formula is not written in the proposal; the tie-break (v0.1 option on a tie) is a **post-proposal conservative rule** added in the implementation — it decided family A, where A1/A2 tie with v0.1 on every ranking criterion.

**Decision rule result: no candidate is eligible.** Every candidate fails §7.1 — and v0.1 itself would fail the same rule (L2 worse than Priority-only in 9 cells; tight-SLA overall and L3 worse than Priority-only). Recommendation: keep `orbital_edge` v0.1 as the reference policy; do not introduce a v0.2 default. This is the outcome §7.1 explicitly allowed.

| Mechanism | What it fixed | What it cost / did not fix |
|---|---|---|
| B25 — SLA-relative aging, β = 0.25 (selected in stage 1) | Removes the tight-SLA regression: in `O_sla_tight` and `I11` overall and L3 SLA better than v0.1 (stage 3, 20 seeds) and no longer *worse* than Priority-only (stage 3: `O_sla_tight` L3 vs Priority-only still *mixed*, 9 of 20 seeds worse); no L1 or critical-wait regression | L2 still worse than Priority-only in 9 cells (as v0.1); with 20 seeds, 6 further cells that were *mixed* resolve to *worse*; L4 worse than v0.1 in `I03` (20/20 seeds); lowest-level maximum wait longer than v0.1 in 8 cells (never-transmitted unchanged) |
| B50 — β = 0.5 | L3 better than v0.1 in 10 cells | Too weak aging: L4 worse than v0.1 in 15 cells, starvation worse in 5 |
| C1 / C2 — L2 protection | Removes the L2 regression (0 cells worse than Priority-only; L2 better than v0.1 in 10 cells) | L3/L4 worse than v0.1 in 12–13 cells, starvation worse in 4 cells: L2 protection is paid by the lower levels |
| A1 / A2 — resume preference | Wasted bytes lower than v0.1 in 5 cells (P5-06) | No SLA effect at the tolerance (all SLA labels *tie* vs v0.1); A1 and A2 indistinguishable here; tie → not selected by the rule |
| Combinations (`a1_b25_c0`, `a0_b25_c1`, `a1_b25_c1`, exploratory) | Behave like their dominant component (C dominates when present) | No synergy observed |

**Consistency with Phase 5:** the results confirm, not contradict, the Phase 5 findings — aging trades L2 against L3/L4 (removing the trade-off for L2 costs the lower levels), aging granularity drives the tight-SLA regression, and resume preference addresses wasted bytes. No mechanism tested achieves L2 protection without an L3/L4 cost under these synthetic workloads.

**Open for the owner:** (1) whether the L2-vs-Priority-only guardrail (R2) is the right requirement, given that v0.1 fails it by design of aging; (2) whether B25's trade-off (tight-SLA gain vs one L4 cell and longer lowest-level maximum wait) is acceptable as an "eligible with documented trade-offs" exception — the rule as written does not allow it because R2 also fails; (3) whether A1 should be adopted as a pure efficiency change outside the SLA rule.

**Owner decision (2026-10-27, Issue #24): (1) A, (2) A, (3) A.** R2 stays as written; B25 is not adopted; A1 is not adopted. `orbital_edge` v0.1 remains the default and reference policy; the v0.2 candidates stay available only as named, non-default evaluation policies. No scheduler v0.3 work is planned. Evidence basis unchanged (7,599 policy runs; no candidate passed all pre-declared guardrails; MEASURED_SIMULATION_RESULT under CONTROLLED_ASSUMPTION).
