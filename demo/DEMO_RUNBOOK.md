# Demo runbook — Orbital Edge PoC

> **Status:** skeleton (Issue #6). Commands marked `PENDING (…)` do not exist on `main` yet and must not be run until the named slice is merged. Every other command exists on `main` today. Results of the final rehearsal: `TBD_FROM_FINAL_RUN`. AI-assisted; requires human review. **Owner review before any external use.**
>
> **Evidence statement (say it at the start of every demo).** This is a local proof of concept. Simulation parameters are CONTROLLED_ASSUMPTIONs and simulator outputs are MEASURED_SIMULATION_RESULTs of a controlled simulation. Webhook delivery runs over loopback on this machine only (LOCAL_MEASUREMENT). NASA FIRMS records are public-data replay input. Nothing shown is a satellite, mission, onboard or partner measurement.

Script with talking points: [`DEMO_SCRIPT.md`](DEMO_SCRIPT.md). Pre-flight and review checklist: [`DEMO_CHECKLIST.md`](DEMO_CHECKLIST.md). Architecture: [`../design/14_ARCHITECTURE_AND_DATA_FLOW.md`](../design/14_ARCHITECTURE_AND_DATA_FLOW.md).

## 0. Demo path

```text
Detection → Event Object → Priority → Scheduler → Mission Replay → Simulated Downlink   (simulated plane, basis "simulated")
        → Bridge  (ordering check only, no cross-basis latency)
        → Delivery → Breaker / Retry → Workflow → Ack                                    (loopback ground plane, basis "wall_clock")
        → Dashboard                                                                     (reads generated artefacts only)
```

| Step | Shown by | Available |
|---|---|---|
| Detection → Event Object → Priority | `cli run` (scenario ingest), Event Object samples in the run directory | yes |
| Scheduler → Mission Replay → Simulated Downlink | `cli run` (all policies on identical inputs), `comparison.md` | yes |
| Bridge (simulated downlink → delivery service) | `cli e2e-replay` | PENDING (slice 4.2 / 4.3) |
| Delivery → Retry → Workflow → Ack | `cli delivery-demo` (FIRMS rows → local mock receiver) | yes |
| Breaker | `test_breaker_dispatch.py` (real loopback HTTP), `cli delivery-endpoints` | yes (tests); live bridged run PENDING (slice 4.3) |
| Redrive | `cli delivery-redrive` | PENDING (slice 3.3) |
| Dashboard Mission Replay / Baseline Comparison | `python -m orbital_edge.dashboard` | yes |
| Dashboard Event Queue / Event Detail (timeline) | `python -m orbital_edge.dashboard --timeline …` | PENDING (dashboard `--timeline`, after slice 4.3) |

## 1. Setup (Windows PowerShell, once)

All commands run from the `poc` directory of a clean clone. Output goes to `$env:TEMP\oe-demo`, outside the repository, so the working tree stays clean.

```powershell
cd poc
python -m venv .venv
.\.venv\Scripts\python -m pip install -e ".[dev]" -c requirements-lock.txt
New-Item -ItemType Directory -Force $env:TEMP\oe-demo | Out-Null
.\.venv\Scripts\python -m orbital_edge.cli --help
```

Git Bash users: replace `.\.venv\Scripts\python` with `.venv/Scripts/python.exe` and `$env:TEMP\oe-demo` with `"$TEMP/oe-demo"`.

## 2. Regenerate the evidence (before a demo or a review)

```powershell
.\.venv\Scripts\python -m pytest -q                                   # full suite, offline
.\.venv\Scripts\python -m orbital_edge.cli run-all --out $env:TEMP\oe-demo\runs   # S01–S10, written outside the repository
.\.venv\Scripts\python -m orbital_edge.cli export-schemas             # must leave poc\schemas unchanged (drift check)
cd ..; .\poc\.venv\Scripts\python tools\build_repro_manifest.py --out $env:TEMP\oe-demo\reproducibility_manifest.json; cd poc
git status --short                                                    # expected: no changes
```

The `run_id` includes the code hash, so a run on a newer commit gets a new run directory even when every metric is unchanged. Compare `metrics.json` / `comparison.md` content with the committed run, not directory names. Regenerating the committed `..\reports\runs` and `..\reports\RESULTS_SUMMARY.md` (`cli run-all` without `--out`, then `tools\summarize_runs.py`) is a release step done in a PR, not part of a demo.

Optional, long (≈10 min): `.\.venv\Scripts\python -m orbital_edge.cli sweep --out $env:TEMP\oe-demo\phase5` and compare `results_long.csv` / `paired_comparisons.csv` with `..\reports\phase5\`.

## 3. Mode A — Happy Path

| # | Step | Command | Expected (check, do not quote numbers that are not generated) |
|---|---|---|---|
| A1 | Scenario replay: detections → Event Objects → priority → all policies on identical inputs | `.\.venv\Scripts\python -m orbital_edge.cli run S02_congestion --out $env:TEMP\oe-demo\runs` | a run directory with `manifest.json`, `metrics.json`, `comparison.md`, `event_objects_sample.json` |
| A2 | Show the comparison including the adverse level-2 row | open `$env:TEMP\oe-demo\runs\S02_congestion\<run_id>\comparison.md` | values compared with the committed S02 results (`..\reports\RESULTS_SUMMARY.md` §S02); match on the RC commit: `TBD_FROM_FINAL_RUN` |
| A3 | Show one Event Object (priority ≠ confidence; timestamps with basis) | open `event_objects_sample.json` | `derived.priority`, `derived.sla`, `timestamps.*.basis` |
| A4 | Bridge the simulated downlink into the delivery service | `.\.venv\Scripts\python -m orbital_edge.cli e2e-replay --scenario S01_normal_workload --seed <seed> --out $env:TEMP\oe-demo\e2e` | PENDING (slice 4.3) |
| A5 | Signed webhook delivery → workflow → ack over loopback | `.\.venv\Scripts\python -m orbital_edge.cli delivery-demo --out $env:TEMP\oe-demo\delivery_demo.json` | all deliveries `delivered`, all events `acknowledged`, `audit_chain.valid = true`; scripted 503s retried |
| A6 | Delivery metrics per priority level | PENDING (needs the persistent store of A4; `cli delivery-metrics --store <file>` exists) | — |
| A7 | Dashboard | `.\.venv\Scripts\python -m orbital_edge.dashboard --out $env:TEMP\oe-demo\dashboard.html`, then open the file in a browser | banner and evidence labels on every view; Mission Replay; Baseline Comparison; Adverse findings |
| A8 | Timeline views | `.\.venv\Scripts\python -m orbital_edge.dashboard --timeline <timeline.json> --out $env:TEMP\oe-demo\dashboard.html` | PENDING (dashboard `--timeline`) |

## 4. Mode B — Failure / Recovery

All cases run real HTTP against the local mock receiver on 127.0.0.1 (LOCAL_MEASUREMENT). Behaviour and test mapping: [`../validation/FAILURE_RECOVERY_MATRIX.md`](../validation/FAILURE_RECOVERY_MATRIX.md).

| # | Case | Command | Expected |
|---|---|---|---|
| B1 | 503 retry, 429 Retry-After, 410 dead letter, 400 permanent, timeout, connection refused | `.\.venv\Scripts\python -m pytest -v tests\test_delivery.py -k "retry or 410 or non_retryable or timeout or connection_error"` | all selected tests pass |
| B2 | Lost response → receiver de-duplicates; duplicate enqueue / ingest | `.\.venv\Scripts\python -m pytest -v tests\test_delivery.py -k "lost_response or idempotent"` | pass |
| B3 | Persistent outage → breaker opens, defers without attempts, one probe, closes; no head-of-line blocking; survives restart | `.\.venv\Scripts\python -m pytest -v tests\test_breaker_dispatch.py` | pass |
| B4 | Restart: nothing lost, nothing duplicated; `in_flight` recovered | `.\.venv\Scripts\python -m pytest -v tests\test_dispatcher.py -k "restart or in_flight"` | pass |
| B5 | Audit tamper detection | `.\.venv\Scripts\python -m pytest -v tests\test_delivery.py -k audit_chain` | pass |
| B6 | Live scripted receiver (optional) | terminal 1: `.\.venv\Scripts\python -m orbital_edge.cli new-webhook-secret` three times, set `$env:OE_WHSEC_DUTY_OFFICER`, `$env:OE_WHSEC_DASHBOARD`, `$env:OE_WHSEC_ARCHIVE` (session only, never commit); `.\.venv\Scripts\python -m orbital_edge.cli mock-receiver --config delivery\endpoints.example.json --behavior dashboard=fail:2:503` | receiver listening on 127.0.0.1:8100; requests arrive once a store has due deliveries (A4, PENDING) |
| B7 | Breaker state of a store | `.\.venv\Scripts\python -m orbital_edge.cli delivery-endpoints --config delivery\endpoints.example.json --store $env:TEMP\oe-demo\oe.sqlite` | JSON per endpoint; no secrets |
| B8 | Operator redrive of a `failed` / `dead_letter` delivery | `.\.venv\Scripts\python -m orbital_edge.cli delivery-redrive --store $env:TEMP\oe-demo\oe.sqlite --delivery-id <id> --reason "<text>"` | PENDING (slice 3.3) |
| B9 | Re-run the bridge: no duplicate deliveries | repeat A4 | PENDING (slice 4.3) |

## 5. Mode C — Public FIRMS Replay

NASA FIRMS records are public-data replay input (PUBLIC_DATA_REPLAY), not spacecraft output. The snapshot is hash-verified against its provenance sidecar before use.

| # | Step | Command | Expected |
|---|---|---|---|
| C1 | Show provenance | open `datasets\public\firms_noaa20_viirs_nrt_global_24h\subset_australia_20261014.csv.provenance.json` | source, licence note, sha256 |
| C2 | Verify the snapshot hashes | `.\.venv\Scripts\python -m pytest -v tests\test_public_data.py` | pass |
| C3 | Replay the Australia subset through all policies (S10, ≈75 s) | `.\.venv\Scripts\python -m orbital_edge.cli run S10_public_dataset_replay --out $env:TEMP\oe-demo\runs` | 0 adapter errors; provenance completeness 1.0; no level-1 events (illustrative watch zones are in Italy, L-21) |
| C4 | Deliver the Italy subset over loopback webhooks | `.\.venv\Scripts\python -m orbital_edge.cli delivery-demo --out $env:TEMP\oe-demo\delivery_demo.json` | as A5 |
| C5 | Bridge S10 downlinked events into the delivery service | `.\.venv\Scripts\python -m orbital_edge.cli e2e-replay --scenario S10_public_dataset_replay --seed <seed> --out $env:TEMP\oe-demo\e2e` | PENDING (slice 4.3) |

## 6. Clean-up
```powershell
Remove-Item -Recurse -Force $env:TEMP\oe-demo
Remove-Item Env:OE_WHSEC_DUTY_OFFICER, Env:OE_WHSEC_DASHBOARD, Env:OE_WHSEC_ARCHIVE -ErrorAction SilentlyContinue
cd ..; git status --short     # expected: no changes
```

## 7. Final rehearsal record
| Item | Value |
|---|---|
| Commit | `TBD_FROM_FINAL_RUN` |
| Date / machine class (no host or user name) | `TBD_FROM_FINAL_RUN` |
| Mode A result | `TBD_FROM_FINAL_RUN` |
| Mode B result | `TBD_FROM_FINAL_RUN` |
| Mode C result | `TBD_FROM_FINAL_RUN` |
| Deviations from this runbook | `TBD_FROM_FINAL_RUN` |
