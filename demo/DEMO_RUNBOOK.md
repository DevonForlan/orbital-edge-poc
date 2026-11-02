# Demo runbook — Orbital Edge PoC

> **Status:** final (Issue #6). Every command exists on the release-candidate stack (main incl. #52 + PR #53). Rehearsal record: §7. AI-assisted; requires human review. **Owner review before any external use.**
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
| Bridge (simulated downlink → delivery service) | `cli e2e-replay` | yes |
| Delivery → Retry → Workflow → Ack | `cli delivery-demo` (FIRMS rows → local mock receiver) | yes |
| Breaker | `cli e2e-replay … --breaker`, `test_breaker_dispatch.py`, `cli delivery-endpoints` | yes |
| Redrive | `cli e2e-replay … --recover`, `cli delivery-redrive` | yes |
| Dashboard Mission Replay / Baseline Comparison | `python -m orbital_edge.dashboard` | yes |
| Dashboard Event Queue / Event Detail (timeline) | `python -m orbital_edge.dashboard --timeline …` | yes |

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
| A2 | Show the comparison including the adverse level-2 row | open `$env:TEMP\oe-demo\runs\S02_congestion\<run_id>\comparison.md` | table identical to the committed S02 run (`..\reports\runs\S02_congestion\`), checked in the rehearsal |
| A3 | Show one Event Object (priority ≠ confidence; timestamps with basis) | open `event_objects_sample.json` | `derived.priority`, `derived.sla`, `timestamps.*.basis` |
| A4 | Bridge the simulated downlink into the delivery service and acknowledge | `.\.venv\Scripts\python -m orbital_edge.cli e2e-replay S01 --out $env:TEMP\oe-demo\e2e --store $env:TEMP\oe-demo\e2e.sqlite` | JSON summary: 150 records, all `acknowledged`, `audit_valid: true`; `$env:TEMP\oe-demo\e2e\S01\` holds `timeline.json`, `timeline.csv`, `manifest.json`, `summary.md`; `space_section_sha256` equals `..\reports\e2e\S01\manifest.json` |
| A5 | Signed webhook delivery → workflow → ack over loopback | `.\.venv\Scripts\python -m orbital_edge.cli delivery-demo --out $env:TEMP\oe-demo\delivery_demo.json` | all deliveries `delivered`, all events `acknowledged`, `audit_chain.valid = true`; scripted 503s retried |
| A6 | Delivery metrics per priority level (local loopback) | `.\.venv\Scripts\python -m orbital_edge.cli delivery-metrics --store $env:TEMP\oe-demo\e2e.sqlite` | `delivery-metrics/1.0` JSON; wall-clock values of this machine only |
| A7 | Dashboard | `.\.venv\Scripts\python -m orbital_edge.dashboard --out $env:TEMP\oe-demo\dashboard.html`, then open the file in a browser | the story-first page: Executive Overview with the evidence scope, End-to-End Flow, Scenario Results (S01-S10 cards), Policy Comparison charts, Trade-offs and Limitations (adverse results kept), Technical Evidence; opens at the top of the page and is read in that order |
| A8 | Timeline views (Executive Overview headline numbers, Event Queue, Event Detail / Lifecycle with separate simulated and wall-clock lanes) | `.\.venv\Scripts\python -m orbital_edge.dashboard --timeline $env:TEMP\oe-demo\e2e\S01\timeline.json --out $env:TEMP\oe-demo\dashboard.html` | headline numbers 150 / 150 acknowledged and audit chain valid; 150 events in the queue; select an event id to open its lifecycle; no cross-basis duration anywhere |

## 4. Mode B — Failure / Recovery

All cases run real HTTP against the local mock receiver on 127.0.0.1 (LOCAL_MEASUREMENT). Behaviour and test mapping: [`../validation/FAILURE_RECOVERY_MATRIX.md`](../validation/FAILURE_RECOVERY_MATRIX.md).

| # | Case | Command | Expected |
|---|---|---|---|
| B1 | 503 retry, 429 Retry-After, 410 dead letter, 400 permanent, timeout, connection refused | `.\.venv\Scripts\python -m pytest -v tests\test_delivery.py -k "retry or 410 or non_retryable or timeout or connection_error"` | all selected tests pass |
| B2 | Lost response → receiver de-duplicates; duplicate enqueue / ingest | `.\.venv\Scripts\python -m pytest -v tests\test_delivery.py -k "lost_response or idempotent"` | pass |
| B3 | Persistent outage → breaker opens, defers without attempts, one probe, closes; no head-of-line blocking; survives restart | `.\.venv\Scripts\python -m pytest -v tests\test_breaker_dispatch.py` | pass |
| B4 | Restart: nothing lost, nothing duplicated; `in_flight` recovered | `.\.venv\Scripts\python -m pytest -v tests\test_dispatcher.py -k "restart or in_flight"` | pass |
| B5 | Audit tamper detection | `.\.venv\Scripts\python -m pytest -v tests\test_delivery.py -k audit_chain` | pass |
| B6 | Live scripted receiver (optional) | terminal 1: `.\.venv\Scripts\python -m orbital_edge.cli new-webhook-secret` three times, set `$env:OE_WHSEC_DUTY_OFFICER`, `$env:OE_WHSEC_DASHBOARD`, `$env:OE_WHSEC_ARCHIVE` (session only, never commit); `.\.venv\Scripts\python -m orbital_edge.cli mock-receiver --config delivery\endpoints.example.json --behavior dashboard=fail:2:503`; terminal 2: `.\.venv\Scripts\python -m orbital_edge.cli e2e-replay S01 --config delivery\endpoints.example.json --out $env:TEMP\oe-demo\e2e-live` | receiver listening on 127.0.0.1:8100 logs the scripted 503s; the replay ends with every delivery `delivered` |
| B7 | Breaker state of a store | `.\.venv\Scripts\python -m orbital_edge.cli delivery-endpoints --config delivery\endpoints.example.json --store $env:TEMP\oe-demo\oe.sqlite` | JSON per endpoint; no secrets |
| B8 | Persistent outage + breaker + operator recovery (redrive) | `.\.venv\Scripts\python -m orbital_edge.cli e2e-replay S02 --out $env:TEMP\oe-demo\e2e-fr --behavior workflow:duty-officer-alerts=always:503 --behavior workflow:batch-archive=gone --breaker --recover` | summary: breaker deferrals > 0, redrives > 0, every ground delivery `delivered`; events that had failed stay `failed` (never reopened); audit valid. CLI form on a store: `.\.venv\Scripts\python -m orbital_edge.cli delivery-redrive --config delivery\endpoints.example.json --store <store> --delivery-id <id> --reason "<text>"` |
| B9 | Re-run the bridge on the same store: no duplicate deliveries | repeat A4 with the same `--store` | `manifest.json` of the second run: same ground counts, `receiver.requests = 0`, `acknowledgments = 0` |

## 5. Mode C — Public FIRMS Replay

NASA FIRMS records are public-data replay input (PUBLIC_DATA_REPLAY), not spacecraft output. The snapshot is hash-verified against its provenance sidecar before use.

| # | Step | Command | Expected |
|---|---|---|---|
| C1 | Show provenance | open `datasets\public\firms_noaa20_viirs_nrt_global_24h\subset_australia_20261014.csv.provenance.json` | source, licence note, sha256 |
| C2 | Verify the snapshot hashes | `.\.venv\Scripts\python -m pytest -v tests\test_public_data.py` | pass |
| C3 | Replay the Australia subset through all policies (S10, ≈75 s) | `.\.venv\Scripts\python -m orbital_edge.cli run S10_public_dataset_replay --out $env:TEMP\oe-demo\runs` | 0 adapter errors; provenance completeness 1.0; no level-1 events (illustrative watch zones are in Italy, L-21) |
| C4 | Deliver the Italy subset over loopback webhooks | `.\.venv\Scripts\python -m orbital_edge.cli delivery-demo --out $env:TEMP\oe-demo\delivery_demo.json` | as A5 |
| C5 | Bridge all S10 downlinked events into the delivery service (≈2 min) | `.\.venv\Scripts\python -m orbital_edge.cli e2e-replay S10 --out $env:TEMP\oe-demo\e2e` | 7,585 records; 6,846 downlinked and delivered; 739 not downlinked; audit valid; `space_section_sha256` equals `..\reports\e2e\S10\manifest.json` |

## 6. Clean-up
```powershell
Remove-Item -Recurse -Force $env:TEMP\oe-demo
Remove-Item Env:OE_WHSEC_DUTY_OFFICER, Env:OE_WHSEC_DASHBOARD, Env:OE_WHSEC_ARCHIVE -ErrorAction SilentlyContinue
cd ..; git status --short     # expected: no changes
```

> **Dashboard redesign (Issue #51, 2026-11-02):** steps A7 and A8 now show the story-first dashboard described in `design/13_DASHBOARD.md`. The rehearsal record below was made with the earlier dashboard; the launcher (`start-demo.ps1`) re-verifies the new page on every run (Event Queue lists every event).

## 7. Final rehearsal record
| Item | Value |
|---|---|
| Commit | pre-merge: `30872f7` (closeout HEAD; code identical to PR #53 head `7d1389e`), also from a fresh GitHub clone of `30872f7`. **Merged commit `bbd4c67`: fresh GitHub clone, 2026-10-30** (install from the lock file, pytest 348 passed, S01 150 / 150 acknowledged, S10 6,846 delivered / 739 not downlinked, S02 failure / recovery 982 / 982 delivered after recovery with 209 redrives, dashboard 150 events, CLI and API smoke, audit valid, tree clean afterwards) |
| Date / machine class (no host or user name) | 2026-10-28 and 2026-10-30; Windows 11 Pro workstation, Python 3.13.16, Git Bash equivalents of the PowerShell commands |
| Mode A result | A1–A8 PASS. A2: comparison table identical to the committed S02 run. A4: 150 / 150 acknowledged, audit valid, space-section hash equals `reports/e2e/S01`. A8: 150 events in the queue |
| Mode B result | B1–B9 PASS (B1 6 tests, B2 2, B3 8, B4 3, B5 1). B6 live receiver: 20 / 20 delivered, 2 scripted 503 retried, audit valid. B7: no secret in the output. B8: 982 / 982 delivered after recovery, 209 redrives, audit valid; CLI redrive returns `pending`. B9: re-run on the same store sends 0 requests, 0 new acks, identical ground counts |
| Mode C result | C1–C5 PASS. C5: 6,846 downlinked and delivered, 739 not downlinked, audit valid, space-section hash equals `reports/e2e/S10` |
| Deviations from this runbook | none in behaviour; commands were run from Git Bash with output to a temporary directory; B6 used `--max-events 20` to keep the live run short |
