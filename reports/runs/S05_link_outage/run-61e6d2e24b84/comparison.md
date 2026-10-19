# S05_link_outage - Link outage and transmission failures

> Simulated, controlled-parameter results. Not a measurement of any real mission, not TAS-validated, not evidence of flight performance.

- run_id: `run-61e6d2e24b84`  |  baseline level: `L1_controlled_simulation`  |  parameter origin: `controlled_assumption`
- input fingerprint (identical for all policies): `a15b28815d8dcb25...`
- events accepted / rejected: 400 / 0  |  data origins: {'synthetic': 400}
- SLA feasibility by contact plan (idle-link lower bound): {'feasible_by_contact_plan': 338, 'infeasible_capacity_before_deadline': 2, 'infeasible_no_contact_before_deadline': 60}

| Metric | fifo | priority_only | orbital_edge |
|---|---|---|---|
| Delivered events | 400 | 400 | 400 |
| Overall p50 delivery latency (s) | 17,818 | 11,982 | 5,889 |
| Overall p95 delivery latency (s) | 21,619 | 61,021 | 78,100 |
| Overall SLA met rate | 0.302 | 0.432 | 0.807 |
| Critical events (n) | 28 | 28 | 28 |
| Critical p50 queue wait (s) | 16,462 | 3,341 | 3,341 |
| Critical p95 queue wait (s) | 20,191 | 14,702 | 14,702 |
| Critical p95 contention wait (s) | 17,476 | 142.256 | 142.256 |
| Critical p95 delivery latency (s) | 20,573 | 14,722 | 14,722 |
| Critical SLA met rate | 0.036 | 0.107 | 0.107 |
| Lowest level delivered | 94 | 94 | 94 |
| Lowest level never transmitted | 0 | 0 | 0 |
| Lowest level max queue wait (s) | 22,600 | 66,197 | 37,948 |
| Max backlog (events) | 115 | 116 | 120 |
| Transmitted bytes | 10183877 | 10183877 | 10183877 |
| Link utilization | 0.517 | 0.517 | 0.517 |
| Workflow entry p95 latency (s) | 21,621 | 61,023 | 78,102 |
| Webhook success rate | 1.000 | 1.000 | 1.000 |
| Lifecycle completeness | 1.000 | 1.000 | 1.000 |
| Provenance completeness | 1.000 | 1.000 | 1.000 |
| Repeat runs identical | yes | yes | yes |
| All invariants passed | yes | yes | yes |

Metric definitions: spec/05_METRICS_DEFINITION.md. Values are computed by the runner; none are entered by hand.
