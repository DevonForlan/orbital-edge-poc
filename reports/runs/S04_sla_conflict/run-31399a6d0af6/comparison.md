# S04_sla_conflict - SLA conflict: more urgent events than capacity before their deadlines

> Simulated, controlled-parameter results. Not a measurement of any real mission, not TAS-validated, not evidence of flight performance.

- run_id: `run-31399a6d0af6`  |  baseline level: `L1_controlled_simulation`  |  parameter origin: `controlled_assumption`
- input fingerprint (identical for all policies): `413d27700795ad9a...`
- events accepted / rejected: 600 / 0  |  data origins: {'synthetic': 600}
- SLA feasibility by contact plan (idle-link lower bound): {'feasible_by_contact_plan': 355, 'infeasible_capacity_before_deadline': 5, 'infeasible_no_contact_before_deadline': 240}

| Metric | fifo | priority_only | orbital_edge |
|---|---|---|---|
| Delivered events | 600 | 600 | 600 |
| Overall p50 delivery latency (s) | 47,162 | 52,596 | 53,492 |
| Overall p95 delivery latency (s) | 89,188 | 88,909 | 89,071 |
| Overall SLA met rate | 0.048 | 0.005 | 0.147 |
| Critical events (n) | 281 | 281 | 281 |
| Critical p50 queue wait (s) | 43,029 | 15,666 | 20,051 |
| Critical p95 queue wait (s) | 89,072 | 31,690 | 31,690 |
| Critical p95 contention wait (s) | 85,545 | 28,619 | 28,660 |
| Critical p95 delivery latency (s) | 89,092 | 31,722 | 31,722 |
| Critical SLA met rate | 0.000 | 0.011 | 0.285 |
| Lowest level delivered | 18 | 18 | 18 |
| Lowest level never transmitted | 0 | 0 | 0 |
| Lowest level max queue wait (s) | 84,510 | 109,287 | 113,788 |
| Max backlog (events) | 482 | 482 | 482 |
| Transmitted bytes | 14608172 | 14608172 | 14608172 |
| Link utilization | 0.676 | 0.676 | 0.676 |
| Workflow entry p95 latency (s) | 89,190 | 88,911 | 89,073 |
| Webhook success rate | 1.000 | 1.000 | 1.000 |
| Lifecycle completeness | 1.000 | 1.000 | 1.000 |
| Provenance completeness | 1.000 | 1.000 | 1.000 |
| Repeat runs identical | yes | yes | yes |
| All invariants passed | yes | yes | yes |

Metric definitions: spec/05_METRICS_DEFINITION.md. Values are computed by the runner; none are entered by hand.
