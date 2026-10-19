# S06_low_priority_starvation - Low-priority starvation under sustained high-priority load

> Simulated, controlled-parameter results. Not a measurement of any real mission, not TAS-validated, not evidence of flight performance.

- run_id: `run-8956294f879c`  |  baseline level: `L1_controlled_simulation`  |  parameter origin: `controlled_assumption`
- input fingerprint (identical for all policies): `8b01939d6693843e...`
- events accepted / rejected: 1200 / 0  |  data origins: {'synthetic': 1200}
- SLA feasibility by contact plan (idle-link lower bound): {'feasible_by_contact_plan': 883, 'infeasible_capacity_before_deadline': 7, 'infeasible_no_contact_before_deadline': 310}

| Metric | fifo | priority_only | orbital_edge | edf |
|---|---|---|---|---|
| Delivered events | 884 | 884 | 881 | 884 |
| Overall p50 delivery latency (s) | 54,264 | 41,512 | 10,240 | 47,447 |
| Overall p95 delivery latency (s) | 99,502 | 125,051 | 117,234 | 104,316 |
| Overall SLA met rate | 0.076 | 0.080 | 0.259 | 0.028 |
| Critical events (n) | 321 | 321 | 321 | 321 |
| Critical p50 queue wait (s) | 54,446 | 2,266 | 2,355 | 38,304 |
| Critical p95 queue wait (s) | 99,936 | 4,869 | 4,957 | 87,409 |
| Critical p95 contention wait (s) | 97,311 | 395.150 | 448.246 | 85,905 |
| Critical p95 delivery latency (s) | 99,956 | 4,908 | 4,981 | 87,429 |
| Critical SLA met rate | 0.009 | 0.224 | 0.283 | 0.028 |
| Lowest level delivered | 113 | 5 | 89 | 60 |
| Lowest level never transmitted | 37 | 145 | 59 | 90 |
| Lowest level max queue wait (s) | 104,041 | 1,865 | 155,490 | 136,409 |
| Max backlog (events) | 759 | 759 | 765 | 759 |
| Transmitted bytes | 21576896 | 21576869 | 21576890 | 21576886 |
| Link utilization | 0.999 | 0.999 | 0.999 | 0.999 |
| Workflow entry p95 latency (s) | 99,504 | 125,053 | 117,236 | 104,318 |
| Webhook success rate | 1.000 | 1.000 | 1.000 | 1.000 |
| Lifecycle completeness | 1.000 | 1.000 | 1.000 | 1.000 |
| Provenance completeness | 1.000 | 1.000 | 1.000 | 1.000 |
| Repeat runs identical | yes | yes | yes | yes |
| All invariants passed | yes | yes | yes | yes |

Metric definitions: spec/05_METRICS_DEFINITION.md. Values are computed by the runner; none are entered by hand.
