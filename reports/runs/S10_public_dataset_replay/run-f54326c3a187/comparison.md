# S10_public_dataset_replay - Public dataset replay: NASA FIRMS NOAA-20 VIIRS NRT, Australia subset (2026-10-12/13)

> Simulated, controlled-parameter results. Not a measurement of any real mission, not TAS-validated, not evidence of flight performance.

- run_id: `run-f54326c3a187`  |  baseline level: `L1_controlled_simulation`  |  parameter origin: `controlled_assumption`
- input fingerprint (identical for all policies): `c2cefac60b313121...`
- events accepted / rejected: 7585 / 0  |  data origins: {'public_dataset': 7585}
- SLA feasibility by contact plan (idle-link lower bound): {'feasible_by_contact_plan': 7583, 'infeasible_no_contact_before_deadline': 2}

| Metric | fifo | priority_only | orbital_edge |
|---|---|---|---|
| Delivered events | 6846 | 6842 | 6846 |
| Overall p50 delivery latency (s) | 73,945 | 68,098 | 80,033 |
| Overall p95 delivery latency (s) | 125,734 | 113,705 | 137,327 |
| Overall SLA met rate | 0.055 | 0.042 | 0.279 |
| Critical events (n) | 0 | 0 | 0 |
| Critical p50 queue wait (s) | n/a | n/a | n/a |
| Critical p95 queue wait (s) | n/a | n/a | n/a |
| Critical p95 contention wait (s) | n/a | n/a | n/a |
| Critical p95 delivery latency (s) | n/a | n/a | n/a |
| Critical SLA met rate | n/a | n/a | n/a |
| Lowest level delivered | 640 | 0 | 640 |
| Lowest level never transmitted | 0 | 640 | 0 |
| Lowest level max queue wait (s) | 137,076 | n/a | 22,921 |
| Max backlog (events) | 3782 | 3784 | 3781 |
| Transmitted bytes | 32396498 | 32396464 | 32396496 |
| Link utilization | 1.000 | 1.000 | 1.000 |
| Workflow entry p95 latency (s) | 125,736 | 113,707 | 137,329 |
| Webhook success rate | 1.000 | 1.000 | 1.000 |
| Lifecycle completeness | 1.000 | 1.000 | 1.000 |
| Provenance completeness | 1.000 | 1.000 | 1.000 |
| Repeat runs identical | yes | yes | yes |
| All invariants passed | yes | yes | yes |

Metric definitions: spec/05_METRICS_DEFINITION.md. Values are computed by the runner; none are entered by hand.
