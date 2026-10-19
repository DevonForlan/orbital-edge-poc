# Phase 5 Data Dictionary (generated)

Schema `phase5-results/1.0`. Files in `reports/phase5/`: `sweep_manifest.json` (config/code hashes, cells, policy versions, credibility, units), `results_long.csv|json` (one row per cell × seed × policy), `cell_policy_summary.csv` (median/min/max across seeds), `paired_comparisons.csv|json` (Orbital Edge vs each comparator per cell and metric). All values are MEASURED_SIMULATION_RESULTs under CONTROLLED_ASSUMPTIONs.

## results_long columns

| Column | Meaning |
|---|---|
| cell_id | Sweep cell (C00 center, O_* one-factor variation, I* interaction, A* anchor) |
| cell_kind | center | ofat | interaction | anchor |
| crit_n | Level-1 events |
| crit_never_transmitted | Level-1 events never transmitted |
| crit_wait_p50_s | Level-1 queue wait p50 over events that started transmission (s) |
| crit_wait_p95_censored_lb_s | Level-1 queue wait p95 incl. never-transmitted events at horizon − entry (lower bound, s) |
| crit_wait_p95_s | Level-1 queue wait p95 over events that started transmission (s) |
| crit_workflow_p95_s | Level-1 workflow-entry latency p95 (s) |
| delivered | Events delivered |
| events | Accepted events in the workload |
| feasible_n_L1 | Per-level value for level 1 |
| feasible_n_L2 | Per-level value for level 2 |
| feasible_n_L3 | Per-level value for level 3 |
| feasible_n_L4 | Per-level value for level 4 |
| input_fingerprint | Digest of the shared inputs (identical for all policies of a cell+seed) |
| invariants_ok | All simulation invariants passed |
| link_utilization | Transmitted bytes / offered capacity |
| lowest_delivered | Lowest-level events delivered |
| lowest_level | Lowest priority level present |
| lowest_never_transmitted | Lowest-level events never transmitted (starvation) |
| lowest_wait_max_censored_lb_s | Lowest-level max wait incl. censored (s) |
| max_backlog_events | Maximum queued events |
| met_L1 | Per-level value for level 1 |
| met_L2 | Per-level value for level 2 |
| met_L3 | Per-level value for level 3 |
| met_L4 | Per-level value for level 4 |
| misses_late_delivered | Missed deadlines, delivered late |
| misses_undelivered | Missed deadlines, never delivered |
| n_L1 | Per-level value for level 1 |
| n_L2 | Per-level value for level 2 |
| n_L3 | Per-level value for level 3 |
| n_L4 | Per-level value for level 4 |
| never_tx_L1 | Per-level value for level 1 |
| never_tx_L2 | Per-level value for level 2 |
| never_tx_L3 | Per-level value for level 3 |
| never_tx_L4 | Per-level value for level 4 |
| offered_capacity_bytes | Link capacity over the horizon after outages (bytes) |
| offered_load | Measured offered load (see manifest.units) |
| policy | Scheduling policy name |
| policy_params | Orbital Edge mechanism parameters (JSON) |
| policy_version | Policy code version |
| priority_policy | Priority/SLA rule set id@version (derived id when SLA scaled) |
| records_sha256 | Digest of delivery records |
| replay_ok | Deterministic replay matched (null if not re-run) |
| scenario_sha256 | Digest of the materialized scenario |
| seed | Workload seed (null for anchors) |
| sla_L1 | Per-level value for level 1 |
| sla_L2 | Per-level value for level 2 |
| sla_L3 | Per-level value for level 3 |
| sla_L4 | Per-level value for level 4 |
| sla_feasible_only | SLA met rate over events feasible on an idle link |
| sla_feasible_only_L1 | Per-level value for level 1 |
| sla_feasible_only_L2 | Per-level value for level 2 |
| sla_feasible_only_L3 | Per-level value for level 3 |
| sla_feasible_only_L4 | Per-level value for level 4 |
| sla_feasible_population | Number of feasible events |
| sla_macro_by_level | Unweighted mean of per-level SLA rates |
| sla_overall | Count-weighted SLA met rate over all events (undelivered = missed) |
| undelivered_at_horizon | Events still queued or not arrived at horizon |
| units_ok | Unit consistency checks passed |
| wasted_bytes | Bytes sent that did not belong to a delivered event's successful attempt |
| workflow_p95_s | Workflow-entry latency p95, all delivered events (s) |

## paired_comparisons columns

`cell_id, subject, comparator, metric, higher_is_better, n, better, worse, tie, label, median_delta, min_delta, max_delta` — delta = subject − comparator per seed; label rule in `PHASE5_SCHEDULER_COMPARISON.md` §1.
