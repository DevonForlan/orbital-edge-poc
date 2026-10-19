# S09_reproducibility - Reproducibility of a congested run

> Simulated, controlled-parameter results. Not a measurement of any real mission, not TAS-validated, not evidence of flight performance.

- run_id: `run-a7bd3effbd3d`  |  baseline level: `L1_controlled_simulation`  |  parameter origin: `controlled_assumption`
- input fingerprint (identical for all policies): `ac29f2b93c1a2dc4...`
- events accepted / rejected: 1500 / 0  |  data origins: {'synthetic': 1500}
- SLA feasibility by contact plan (idle-link lower bound): {'feasible_by_contact_plan': 1391, 'infeasible_capacity_before_deadline': 2, 'infeasible_no_contact_before_deadline': 107}

| Metric | fifo | priority_only | orbital_edge |
|---|---|---|---|
| Delivered events | 888 | 887 | 881 |
| Overall p50 delivery latency (s) | 55,110 | 56,236 | 36,578 |
| Overall p95 delivery latency (s) | 110,005 | 99,784 | 128,642 |
| Overall SLA met rate | 0.090 | 0.133 | 0.393 |
| Critical events (n) | 84 | 84 | 84 |
| Critical p50 queue wait (s) | 43,557 | 2,398 | 2,439 |
| Critical p95 queue wait (s) | 101,105 | 4,827 | 4,831 |
| Critical p95 contention wait (s) | 97,434 | 142.384 | 142.378 |
| Critical p95 delivery latency (s) | 101,126 | 4,847 | 4,851 |
| Critical SLA met rate | 0.024 | 0.250 | 0.250 |
| Lowest level delivered | 230 | 2 | 228 |
| Lowest level never transmitted | 169 | 397 | 167 |
| Lowest level max queue wait (s) | 114,482 | 2,168 | 165,913 |
| Max backlog (events) | 1056 | 1057 | 1063 |
| Transmitted bytes | 21599595 | 21599584 | 21599607 |
| Link utilization | 1.000 | 1.000 | 1.000 |
| Workflow entry p95 latency (s) | 110,007 | 99,786 | 128,644 |
| Webhook success rate | 1.000 | 1.000 | 1.000 |
| Lifecycle completeness | 1.000 | 1.000 | 1.000 |
| Provenance completeness | 1.000 | 1.000 | 1.000 |
| Repeat runs identical | yes | yes | yes |
| All invariants passed | yes | yes | yes |

Metric definitions: spec/05_METRICS_DEFINITION.md. Values are computed by the runner; none are entered by hand.
