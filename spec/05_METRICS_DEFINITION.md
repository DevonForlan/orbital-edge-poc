# 05 — Metrics Definition

> Draft for internal review (2026-10-14), AI-assisted; requires human review. **Normative implementation:** `poc/src/orbital_edge/experiments/metrics.py` and `runner.py`. All time metrics in Level 1 runs are **simulated measurements** on the scenario clock (integer ms, reported in seconds). Wildfire detection precision/recall is **not** an Orbital Edge KPI (detection is external).

## Conventions

* **Percentiles:** nearest-rank: `P_p = sorted(x)[⌈p/100·n⌉ − 1]`; `n = 0 → null`.
* **Empty population → `null`, never 0.**
* **Undelivered events** are excluded from latency distributions (they have no end point) but **counted as SLA misses**; their number is always reported (`never_transmitted`, `status_counts`), so exclusion is visible (right-censoring).
* **Critical** = priority level 1 under `wildfire-priority@0.1.0`.
* Times from the `DeliveryRecord`: `A` = simulated availability, `Q` = queue entry (= A in v0.1), `S` = first transmission start, `C` = delivery completion, `W` = workflow entry, `K` = acknowledgment, `D` = SLA deadline.

## KPI table

| Metric | Formula | Start → end | Unit | Population | Missing values | Includes undelivered? | Simulated? |
|---|---|---|---|---|---|---|---|
| Queue wait | `S − Q` | queue entry → first tx start | s | events that started transmission | excluded; count in `never_transmitted` | No (censored, counted) | Yes |
| Contact wait (diagnostic) | `max(0, next_window_start(Q) − Q)` using post-outage windows | queue entry → link next up | s | events with a following window | null if no window follows | — | Yes |
| Contention wait (diagnostic) | `max(0, queue_wait − contact_wait)` | — | s | as queue wait | as queue wait | No | Yes |
| Critical-event queue wait | queue wait restricted to level 1 | as above | s | level-1 events that started tx | as above | No (counted) | Yes |
| Delivery latency p50 / p95 | percentiles of `C − A` | availability → completion | s | delivered events | excluded | No (counted in status) | Yes |
| SLA success / miss | met ⇔ `status = delivered ∧ C ≤ D` | availability → deadline | count, rate | events with a deadline | — | **Yes — undelivered = miss** | Yes |
| SLA feasibility | idle-link earliest completion vs `D` (spec/01 §6.4) | — | count by class | all accepted events | — | Yes | Yes |
| Maximum backlog | `max` over decision-point samples of queued count and queued remaining bytes | — | events, bytes | all samples | 0 if no samples | Yes | Yes |
| Delivered events | count `status = delivered` | — | count | all events | — | — | Yes |
| Transmitted bytes | Σ bytes sent incl. overhead, partial and retransmitted bytes | — | bytes | all events | — | Yes | Yes |
| Delivered payload bytes | Σ `size_bytes` of delivered events | — | bytes | delivered | — | No | Yes |
| Link utilization | transmitted bytes / offered capacity (post-outage) | — | ratio | — | null if capacity 0 | Yes | Yes |
| Workflow entry latency | percentiles of `W − A` | availability → workflow entry | s | events with workflow entry | excluded (webhook failed or undelivered) | No | Yes |
| Webhook delivery success | acknowledged / delivered | — | ratio | delivered events | null if none delivered | No | Yes |
| Lifecycle completeness | share of events whose final lifecycle is valid, ends in a complete end state, and (if acknowledged) has all of `Q,S,C,W,K` | — | ratio | all events of the run | — | Yes | Yes (replay) |
| Provenance completeness | share of events with required provenance for their origin, all six processing steps, and a source-record hash that matches `source_native` | — | ratio | accepted events | — | Yes | No (structural check) |
| Repeatability | identical sha256 of delivery records across `repeat_runs`; byte-identical output files across separate runs (test) | — | boolean | per policy | — | — | — |
| Starvation (diagnostic) | lowest level: delivered count, never transmitted, max queue wait | — | count, s | lowest level events | max = null if none started | partly | Yes |

## Metrics added in Phase 5 (2026-10-14)

Added after an audit of populations (`reports/PHASE5_VALIDATION_REPORT.md` §2). Existing metrics are unchanged.

| Metric | Formula | Population | Why |
|---|---|---|---|
| Censored queue wait (lower bound) `queue_wait_censored_lb_s` | `S − Q` if transmission started, else `horizon − Q` | all events that entered the queue | Plain queue wait excludes never-transmitted events (right-censoring) and understates waits of starving policies; the censored value is a **lower bound** |
| SLA, feasible-only `sla_feasible_only` (overall and per level) | met / n over events whose deadline is feasible on an idle link | events with `sla_feasible = true` | Separates scheduler effects from contact-gap physics |
| Deadline-miss breakdown `deadline_misses` | `late_delivered` = delivered after D; `undelivered` = not delivered | events with a deadline | Distinguishes late from lost |
| Level-macro SLA `sla_macro_avg_by_level` | unweighted mean of per-level SLA rates | levels with ≥1 event | Overall SLA is count-weighted and dominated by the largest class |
| Undelivered at horizon | count of `undelivered_at_horizon` | all events | End-of-simulation queue made explicit |
| Wasted bytes | transmitted bytes − Σ(size + overhead) of delivered events | all transmissions | Capacity spent on partial sends that never completed and on failed attempts |
| Per-class workflow-entry latency | percentiles of `W − A` inside each level block | events with workflow entry | Comparable per level |

Sweep-level analysis (`experiments/sweep.py`): paired Δ = subject − comparator per seed; tie tolerance 0.02 for rates, max(60 s, 5%) for waits, max(1, 2%) for counts, max(1,000 B, 5%) for wasted bytes; a cell is better / worse / tie when ≥80% of seeds agree, otherwise mixed (CONTROLLED_ASSUMPTION).

## Per-level breakdown

Every latency and SLA metric is also reported per priority level (`by_level`), so a gain at one level and a cost at another are both visible.

## What these metrics do not measure

Real latency of any mission; detection quality; operator triage time; customer value; bandwidth savings; network/protocol behaviour below the message level.
