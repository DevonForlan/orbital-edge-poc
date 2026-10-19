# S02_congestion - Congestion (offered load exceeds link capacity)

> Simulated, controlled-parameter results. Not a measurement of any real mission, not TAS-validated, not evidence of flight performance.

- run_id: `run-16c70a5f25de`  |  baseline level: `L1_controlled_simulation`  |  parameter origin: `controlled_assumption`
- input fingerprint (identical for all policies): `6332407b4cfdb3f0...`
- events accepted / rejected: 1500 / 0  |  data origins: {'synthetic': 1500}
- SLA feasibility by contact plan (idle-link lower bound): {'feasible_by_contact_plan': 1384, 'infeasible_capacity_before_deadline': 6, 'infeasible_no_contact_before_deadline': 110}

| Metric | fifo | priority_only | orbital_edge | edf |
|---|---|---|---|---|
| Delivered events | 888 | 888 | 881 | 888 |
| Overall p50 delivery latency (s) | 56,499 | 59,980 | 10,770 | 50,042 |
| Overall p95 delivery latency (s) | 109,517 | 101,878 | 131,784 | 117,099 |
| Overall SLA met rate | 0.078 | 0.135 | 0.386 | 0.044 |
| Critical events (n) | 101 | 101 | 101 | 101 |
| Critical p50 queue wait (s) | 55,968 | 2,268 | 2,268 | 29,233 |
| Critical p95 queue wait (s) | 106,065 | 4,918 | 4,939 | 90,724 |
| Critical p95 contention wait (s) | 103,167 | 121.925 | 121.922 | 90,724 |
| Critical p95 delivery latency (s) | 106,086 | 4,939 | 4,959 | 90,665 |
| Critical SLA met rate | 0.010 | 0.307 | 0.307 | 0.079 |
| Lowest level delivered | 202 | 0 | 209 | 105 |
| Lowest level never transmitted | 167 | 370 | 158 | 265 |
| Lowest level max queue wait (s) | 113,906 | n/a | 166,722 | 141,581 |
| Max backlog (events) | 1056 | 1056 | 1064 | 1056 |
| Transmitted bytes | 21599470 | 21599475 | 21599479 | 21599467 |
| Link utilization | 1.000 | 1.000 | 1.000 | 1.000 |
| Workflow entry p95 latency (s) | 109,519 | 101,880 | 131,786 | 117,101 |
| Webhook success rate | 1.000 | 1.000 | 1.000 | 1.000 |
| Lifecycle completeness | 1.000 | 1.000 | 1.000 | 1.000 |
| Provenance completeness | 1.000 | 1.000 | 1.000 | 1.000 |
| Repeat runs identical | yes | yes | yes | yes |
| All invariants passed | yes | yes | yes | yes |

Metric definitions: spec/05_METRICS_DEFINITION.md. Values are computed by the runner; none are entered by hand.
