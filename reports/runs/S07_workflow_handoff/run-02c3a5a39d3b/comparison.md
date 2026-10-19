# S07_workflow_handoff - Workflow handoff with webhook failures and retries

> Simulated, controlled-parameter results. Not a measurement of any real mission, not TAS-validated, not evidence of flight performance.

- run_id: `run-02c3a5a39d3b`  |  baseline level: `L1_controlled_simulation`  |  parameter origin: `controlled_assumption`
- input fingerprint (identical for all policies): `89bb3d20185360bc...`
- events accepted / rejected: 150 / 0  |  data origins: {'synthetic': 150}
- SLA feasibility by contact plan (idle-link lower bound): {'feasible_by_contact_plan': 140, 'infeasible_no_contact_before_deadline': 10}

| Metric | fifo | priority_only | orbital_edge |
|---|---|---|---|
| Delivered events | 150 | 150 | 150 |
| Overall p50 delivery latency (s) | 2,181 | 2,185 | 2,185 |
| Overall p95 delivery latency (s) | 4,923 | 4,943 | 4,943 |
| Overall SLA met rate | 0.933 | 0.933 | 0.933 |
| Critical events (n) | 10 | 10 | 10 |
| Critical p50 queue wait (s) | 1,151 | 907.935 | 907.935 |
| Critical p95 queue wait (s) | 5,027 | 5,027 | 5,048 |
| Critical p95 contention wait (s) | 243.231 | 20.361 | 20.332 |
| Critical p95 delivery latency (s) | 5,048 | 5,048 | 5,068 |
| Critical SLA met rate | 0.400 | 0.400 | 0.400 |
| Lowest level delivered | 49 | 49 | 49 |
| Lowest level never transmitted | 0 | 0 | 0 |
| Lowest level max queue wait (s) | 4,974 | 5,095 | 5,014 |
| Max backlog (events) | 17 | 17 | 17 |
| Transmitted bytes | 3649063 | 3649063 | 3649063 |
| Link utilization | 0.169 | 0.169 | 0.169 |
| Workflow entry p95 latency (s) | 4,996 | 5,050 | 5,036 |
| Webhook success rate | 0.907 | 0.907 | 0.907 |
| Lifecycle completeness | 1.000 | 1.000 | 1.000 |
| Provenance completeness | 1.000 | 1.000 | 1.000 |
| Repeat runs identical | yes | yes | yes |
| All invariants passed | yes | yes | yes |

Metric definitions: spec/05_METRICS_DEFINITION.md. Values are computed by the runner; none are entered by hand.
