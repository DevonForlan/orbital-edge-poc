# E2E replay S02_congestion (seed 20261014, policy orbital_edge)

Space hop: MEASURED_SIMULATION_RESULT (simulated basis, CONTROLLED_ASSUMPTION parameters). Ground hop: LOCAL_MEASUREMENT (wall clock, loopback mock receiver). Not a mission, flight or TAS measurement; no cross-basis latency.

* Run `e2e-086b39f73380-20261028T023133Z`; fingerprint `6332407b4cfdb3f070c853d51837b8056ecba79f4c7cc68bd665a730cc462e8b`; space section sha256 `086b39f73380cd4fb7d04f8953468a741308b1e0abea7381764ce8a4c1887296`
* Records: 1500; downlinked (simulated): 881; not downlinked: 619
* Ground deliveries: 982 {'delivered': 982}; attempts 1195; breaker deferrals 199; redrives 209
* Acknowledgments: 672
* Outcomes: {'acknowledged': 672, 'failed': 209, 'not_downlinked': 619}
* Failure injection: {'workflow:duty-officer-alerts': 'always:503', 'workflow:batch-archive': 'gone'}; recover: True (outage window 5.0 s)
* Audit chain valid: True (7309 entries)
