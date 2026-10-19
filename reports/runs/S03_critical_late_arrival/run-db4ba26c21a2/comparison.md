# S03_critical_late_arrival - Critical event arrives late into a full queue

> Simulated, controlled-parameter results. Not a measurement of any real mission, not TAS-validated, not evidence of flight performance.

- run_id: `run-db4ba26c21a2`  |  baseline level: `L1_controlled_simulation`  |  parameter origin: `controlled_assumption`
- input fingerprint (identical for all policies): `e915d9efef45a0b6...`
- events accepted / rejected: 903 / 0  |  data origins: {'synthetic': 903}
- SLA feasibility by contact plan (idle-link lower bound): {'feasible_by_contact_plan': 831, 'infeasible_capacity_before_deadline': 2, 'infeasible_no_contact_before_deadline': 70}

| Metric | fifo | priority_only | orbital_edge |
|---|---|---|---|
| Delivered events | 886 | 886 | 885 |
| Overall p50 delivery latency (s) | 60,147 | 57,935 | 75,199 |
| Overall p95 delivery latency (s) | 120,218 | 128,385 | 146,626 |
| Overall SLA met rate | 0.158 | 0.137 | 0.440 |
| Critical events (n) | 62 | 62 | 62 |
| Critical p50 queue wait (s) | 59,739 | 1,581 | 1,639 |
| Critical p95 queue wait (s) | 120,197 | 4,946 | 4,929 |
| Critical p95 contention wait (s) | 119,826 | 142.563 | 142.563 |
| Critical p95 delivery latency (s) | 120,367 | 4,966 | 4,966 |
| Critical SLA met rate | 0.000 | 0.323 | 0.339 |
| Lowest level delivered | 243 | 230 | 229 |
| Lowest level never transmitted | 4 | 16 | 15 |
| Lowest level max queue wait (s) | 124,722 | 131,433 | 156,184 |
| Max backlog (events) | 667 | 668 | 669 |
| Transmitted bytes | 21599598 | 21599599 | 21599599 |
| Link utilization | 1.000 | 1.000 | 1.000 |
| Workflow entry p95 latency (s) | 120,220 | 128,387 | 146,628 |
| Webhook success rate | 1.000 | 1.000 | 1.000 |
| Lifecycle completeness | 1.000 | 1.000 | 1.000 |
| Provenance completeness | 1.000 | 1.000 | 1.000 |
| Repeat runs identical | yes | yes | yes |
| All invariants passed | yes | yes | yes |

Metric definitions: spec/05_METRICS_DEFINITION.md. Values are computed by the runner; none are entered by hand.
