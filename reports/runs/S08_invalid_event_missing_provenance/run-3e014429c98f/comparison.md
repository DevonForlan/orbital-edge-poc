# S08_invalid_event_missing_provenance - Invalid events / missing provenance are rejected

> Simulated, controlled-parameter results. Not a measurement of any real mission, not TAS-validated, not evidence of flight performance.

- run_id: `run-3e014429c98f`  |  baseline level: `L1_controlled_simulation`  |  parameter origin: `controlled_assumption`
- input fingerprint (identical for all policies): `bb46daede51eb112...`
- events accepted / rejected: 51 / 3  |  data origins: {'synthetic': 51}
- SLA feasibility by contact plan (idle-link lower bound): {'feasible_by_contact_plan': 48, 'infeasible_no_contact_before_deadline': 3}

| Metric | fifo | priority_only | orbital_edge |
|---|---|---|---|
| Delivered events | 51 | 51 | 51 |
| Overall p50 delivery latency (s) | 2,256 | 2,256 | 2,256 |
| Overall p95 delivery latency (s) | 5,080 | 5,080 | 5,080 |
| Overall SLA met rate | 0.941 | 0.941 | 0.941 |
| Critical events (n) | 4 | 4 | 4 |
| Critical p50 queue wait (s) | 0.000 | 0.000 | 0.000 |
| Critical p95 queue wait (s) | 2,408 | 2,408 | 2,408 |
| Critical p95 contention wait (s) | 20.341 | 0.000 | 0.000 |
| Critical p95 delivery latency (s) | 2,429 | 2,429 | 2,429 |
| Critical SLA met rate | 0.500 | 0.500 | 0.500 |
| Lowest level delivered | 11 | 11 | 11 |
| Lowest level never transmitted | 0 | 0 | 0 |
| Lowest level max queue wait (s) | 4,366 | 4,407 | 4,407 |
| Max backlog (events) | 10 | 10 | 10 |
| Transmitted bytes | 1244068 | 1244068 | 1244068 |
| Link utilization | 0.058 | 0.058 | 0.058 |
| Workflow entry p95 latency (s) | 5,082 | 5,082 | 5,082 |
| Webhook success rate | 1.000 | 1.000 | 1.000 |
| Lifecycle completeness | 1.000 | 1.000 | 1.000 |
| Provenance completeness | 1.000 | 1.000 | 1.000 |
| Repeat runs identical | yes | yes | yes |
| All invariants passed | yes | yes | yes |

Metric definitions: spec/05_METRICS_DEFINITION.md. Values are computed by the runner; none are entered by hand.
