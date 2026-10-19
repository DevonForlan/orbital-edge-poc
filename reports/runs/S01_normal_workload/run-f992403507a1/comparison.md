# S01_normal_workload - Normal workload (offered load well below link capacity)

> Simulated, controlled-parameter results. Not a measurement of any real mission, not TAS-validated, not evidence of flight performance.

- run_id: `run-f992403507a1`  |  baseline level: `L1_controlled_simulation`  |  parameter origin: `controlled_assumption`
- input fingerprint (identical for all policies): `29afda35caad0aa6...`
- events accepted / rejected: 150 / 0  |  data origins: {'synthetic': 150}
- SLA feasibility by contact plan (idle-link lower bound): {'feasible_by_contact_plan': 140, 'infeasible_capacity_before_deadline': 1, 'infeasible_no_contact_before_deadline': 9}

| Metric | fifo | priority_only | orbital_edge |
|---|---|---|---|
| Delivered events | 150 | 150 | 150 |
| Overall p50 delivery latency (s) | 1,853 | 1,833 | 1,833 |
| Overall p95 delivery latency (s) | 4,597 | 4,638 | 4,638 |
| Overall SLA met rate | 0.927 | 0.933 | 0.933 |
| Critical events (n) | 7 | 7 | 7 |
| Critical p50 queue wait (s) | 1,139 | 1,018 | 1,018 |
| Critical p95 queue wait (s) | 4,422 | 4,382 | 4,382 |
| Critical p95 contention wait (s) | 141.914 | 20.342 | 20.342 |
| Critical p95 delivery latency (s) | 4,443 | 4,402 | 4,402 |
| Critical SLA met rate | 0.286 | 0.286 | 0.286 |
| Lowest level delivered | 39 | 39 | 39 |
| Lowest level never transmitted | 0 | 0 | 0 |
| Lowest level max queue wait (s) | 5,036 | 5,178 | 5,137 |
| Max backlog (events) | 14 | 14 | 14 |
| Transmitted bytes | 3648218 | 3648218 | 3648218 |
| Link utilization | 0.169 | 0.169 | 0.169 |
| Workflow entry p95 latency (s) | 4,599 | 4,640 | 4,640 |
| Webhook success rate | 1.000 | 1.000 | 1.000 |
| Lifecycle completeness | 1.000 | 1.000 | 1.000 |
| Provenance completeness | 1.000 | 1.000 | 1.000 |
| Repeat runs identical | yes | yes | yes |
| All invariants passed | yes | yes | yes |

Metric definitions: spec/05_METRICS_DEFINITION.md. Values are computed by the runner; none are entered by hand.
