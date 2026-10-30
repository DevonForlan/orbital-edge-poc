# Orbital Edge PoC — reproduction guide (v0.1)

Ground-based, pre-validation software for the post-detection layer of *Orbital Edge as a Service*:
`Detection Result → Event Object → Priority / SLA → Delivery Orchestration → API / Dashboard → Operational Action`.

> **Status:** concept / pre-validation. Space hop simulated; ground hop over loopback only. Not flight software, not a CCSDS/DTN implementation, not validated or tested by TAS, no customer validation, no organisational involvement (independent personal project). All simulation parameters are CONTROLLED_ASSUMPTIONs unless sourced. AI-assisted; review before use.

Every command below is copy-paste ready in **Windows PowerShell** and runs from the `poc` directory of a clean clone. Git Bash users: replace `.\.venv\Scripts\python` with `.venv/Scripts/python.exe` and `$env:TEMP` with `"$TEMP"`. Commands that write into `..\reports\` regenerate committed evidence; use `--out $env:TEMP\...` when you only want to look.

## 1. Setup

Requirements: Python ≥ 3.11 (CI: 3.11 smoke, 3.13 full suite). No database server, Docker or cloud service.

```powershell
cd poc
python -m venv .venv
.\.venv\Scripts\python -m pip install --upgrade pip
.\.venv\Scripts\python -m pip install -e ".[dev]" -c requirements-lock.txt
.\.venv\Scripts\python -m orbital_edge.cli --help
```

## 2. Tests

```powershell
.\.venv\Scripts\python -m pytest -q                                     # full suite, offline, several minutes
.\.venv\Scripts\python -m pytest -q tests\test_e2e_replay.py tests\test_redrive.py tests\test_dashboard_timeline.py   # bridge, redrive, timeline views
```

Real HTTP tests bind to 127.0.0.1 only.

## 3. Scenario runs (simulator, all policies on identical inputs)

```powershell
.\.venv\Scripts\python -m orbital_edge.cli list-scenarios
.\.venv\Scripts\python -m orbital_edge.cli run S02_congestion                       # -> ..\reports\runs\S02_congestion\<run_id>\
.\.venv\Scripts\python -m orbital_edge.cli run S02_congestion --policies fifo,priority_only,orbital_edge,edf
.\.venv\Scripts\python -m orbital_edge.cli run-all                                   # S01–S10 -> ..\reports\runs (S10 ≈ 75 s)
.\.venv\Scripts\python -m orbital_edge.cli run-all --out $env:TEMP\oe-runs           # same, outside the repository
.\.venv\Scripts\python tools\summarize_runs.py                                       # -> ..\reports\RESULTS_SUMMARY.md
```

Each run directory contains `manifest.json` (fingerprints, code hash, disclaimer), `metrics.json`, `records_<policy>.json`, `rejections.json`, `event_objects_sample.json` and `comparison.md`. Re-running the same scenario with the same code gives byte-identical files and the same `run_id` (the `run_id` includes the code hash, so a newer commit gets a new directory even when every metric is unchanged).

Policies: `fifo`, `priority_only`, `edf`, `priority_edf`, `orbital_edge`, and ablations `oe_no_aging`, `oe_no_sla_order`, `oe_no_feasibility`.

## 4. Phase 5 sensitivity sweep

```powershell
.\.venv\Scripts\python -m orbital_edge.cli sweep                                     # 21 cells x 10 seeds x 8 policies + 2 anchors -> ..\reports\phase5\ (~10 min)
.\.venv\Scripts\python -m orbital_edge.cli sweep --seeds 1001,1002 --cells C00_center --out $env:TEMP\p5   # quick subset
.\.venv\Scripts\python tools\phase5_reports.py                                       # -> ..\reports\PHASE5_*.md
.\.venv\Scripts\python tools\update_golden.py                                        # only after an intentional, documented behaviour change
```

## 5. Delivery demo (signed webhooks, loopback only)

```powershell
.\.venv\Scripts\python -m orbital_edge.cli delivery-demo                             # -> ..\reports\phase6\delivery_demo.json
.\.venv\Scripts\python -m orbital_edge.cli delivery-demo --out $env:TEMP\delivery_demo.json
```

Ingests the 59 NASA FIRMS rows of the hash-verified Italy subset (`datasets\public\firms_noaa20_viirs_nrt_global_24h\subset_italy_20261014.csv`; PUBLIC_DATA_REPLAY input), delivers them by signed webhooks to an in-process mock receiver on 127.0.0.1 (the dashboard endpoint answers 503 to its first three requests, which are retried), acknowledges the delivered events and verifies the audit chain. Timings are LOCAL_MEASUREMENTs.

## 6. End-to-end replay (`e2e-replay`)

Scenario → unchanged simulator → simulated space hop → `enqueue_event` → signed webhooks over loopback to a per-run mock receiver → workflow → ack → `timeline.json` / `timeline.csv` (`e2e-timeline/1.0`), `manifest.json` (`e2e-run-manifest/1.0`) and `summary.md`.

Exact commands used for the committed evidence in `..\reports\e2e\`:

```powershell
# happy path S01 and public FIRMS replay S10 -> ..\reports\e2e\S01, ..\reports\e2e\S10
.\.venv\Scripts\python -m orbital_edge.cli e2e-replay S01 S10

# failure / recovery S02 -> ..\reports\e2e\failure_recovery\S02
.\.venv\Scripts\python -m orbital_edge.cli e2e-replay S02 --out ..\reports\e2e\failure_recovery --behavior workflow:duty-officer-alerts=always:503 --behavior workflow:batch-archive=gone --breaker --recover
```

To look without touching the committed evidence, add `--out $env:TEMP\oe-e2e` (or a different folder per run). Other options: `--seed N`, `--policy P`, `--max-events N`, `--ack all|none`, `--outage-seconds S`, `--store FILE`, `--config FILE` (loopback endpoints), and `--behavior recipient=behaviour` with `fail:N:STATUS`, `always:STATUS`, `gone`, `slow:S`, `retry_after:N:S`.

What to compare after a re-run:
- `space_section_sha256` in `manifest.json` must equal the committed value (the simulated part is deterministic).
- Ground values (attempts, breaker deferrals in the failure / recovery run, timings) are fresh LOCAL_MEASUREMENTs of each run and may differ; the delivery, redrive and ack counts are stable (`..\design\12_E2E_TIMELINE_CONTRACT.md` §11).
- `run_id` and `generated_at` change on every run.

The large S10 and S02 timelines stay local (git-ignored); their sha256 is in the committed manifests. The space hop is a MEASURED_SIMULATION_RESULT (basis `simulated`); the ground hop is a LOCAL_MEASUREMENT (basis `wall_clock`); no duration across the two is computed.

## 7. Dashboard (offline, read-only)

```powershell
.\.venv\Scripts\python -m orbital_edge.dashboard                                     # -> frontend\dist\dashboard.html (git-ignored)
.\.venv\Scripts\python -m orbital_edge.dashboard --timeline ..\reports\e2e\S01\timeline.json   # adds Event Queue and Event Detail
.\.venv\Scripts\python -m orbital_edge.dashboard --scenario S02_congestion --out $env:TEMP\s02.html
```

One self-contained HTML file: no script, no external URL, no server. Open it from disk. Design: `..\design\13_DASHBOARD.md`.

## 8. Persistent store: secrets, receiver, dispatch, breaker state, redrive

Endpoint configuration `delivery\endpoints.example.json` holds loopback URLs and the *names* of environment variables with the `whsec_` secrets (`OE_WHSEC_DUTY_OFFICER`, `OE_WHSEC_DASHBOARD`, `OE_WHSEC_ARCHIVE`). Any non-loopback URL is rejected. Set secrets for the session only; never commit them.

```powershell
$env:OE_WHSEC_DUTY_OFFICER = (.\.venv\Scripts\python -m orbital_edge.cli new-webhook-secret)
$env:OE_WHSEC_DASHBOARD    = (.\.venv\Scripts\python -m orbital_edge.cli new-webhook-secret)
$env:OE_WHSEC_ARCHIVE      = (.\.venv\Scripts\python -m orbital_edge.cli new-webhook-secret)

# terminal 1 (same secrets): local mock receiver on 127.0.0.1:8100, dashboard endpoint fails twice with 503
.\.venv\Scripts\python -m orbital_edge.cli mock-receiver --config delivery\endpoints.example.json --behavior dashboard=fail:2:503

# terminal 2: dispatch due deliveries of a store, background dispatcher, metrics, breaker state
.\.venv\Scripts\python -m orbital_edge.cli dispatch --config delivery\endpoints.example.json --store $env:TEMP\oe.sqlite
.\.venv\Scripts\python -m orbital_edge.cli dispatcher --config delivery\endpoints.example.json --store $env:TEMP\oe.sqlite --seconds 30
.\.venv\Scripts\python -m orbital_edge.cli delivery-metrics --store $env:TEMP\oe.sqlite
.\.venv\Scripts\python -m orbital_edge.cli delivery-endpoints --config delivery\endpoints.example.json --store $env:TEMP\oe.sqlite

# operator redrive of a failed delivery (same delivery_id and payload; add --force-gone for a 410 dead letter)
.\.venv\Scripts\python -m orbital_edge.cli delivery-redrive --config delivery\endpoints.example.json --store $env:TEMP\oe.sqlite --delivery-id <id> --reason "endpoint fixed"
```

`delivery-redrive` exits 2 with a JSON error for a delivery that is not redrivable. Design: `..\design\09_DELIVERY_SERVICE.md` (§9 dispatcher, §11 redrive).

## 9. API (local, no authentication)

```powershell
$env:OE_DELIVERY_CONFIG = "delivery\endpoints.example.json"   # optional: enables delivery (loopback endpoints only)
$env:OE_STORE_PATH = "$env:TEMP\oe.sqlite"                     # optional: persist events across restarts
.\.venv\Scripts\python -m uvicorn orbital_edge.api.app:app --port 8000   # docs at http://127.0.0.1:8000/docs
```

Without `OE_DELIVERY_CONFIG` the API behaves as in v0.1 (in-memory, no delivery). Endpoints include `/health`, event ingest / query / ack, `GET /v0/events/{id}/audit`, `GET /v0/audit/verify`, `GET /v0/delivery/metrics`, `GET /v0/delivery/endpoints` and `POST /v0/deliveries/{delivery_id}/redrive`. Contract: `..\design\04_API_CONTRACT.md`, `..\design\09_DELIVERY_SERVICE.md`.

## 10. Schemas and policies

```powershell
.\.venv\Scripts\python -m orbital_edge.cli export-schemas                            # regenerate schemas\ after model changes; must be a no-op otherwise
.\.venv\Scripts\python -m orbital_edge.cli validate-policy policies\wildfire_priority_v0.1.0.json
```

## Layout

```text
poc/
├── pyproject.toml, requirements-lock.txt
├── src/orbital_edge/
│   ├── events/        Event Object contract, lifecycle, canonical JSON/IDs, factory, CloudEvents mapping
│   ├── policies/      priority/SLA rules (priority_rules.py), scheduling policies (scheduling.py)
│   ├── simulator/     deterministic mission replay engine
│   ├── experiments/   scenarios, runner, metrics, invariants, report, sweep, mission profiles (L2/L3)
│   ├── ingest/        FIRMS CSV adapter, seeded synthetic generator
│   ├── delivery/      Event Delivery Service: store, signing, retry, dispatcher, breaker, redrive, mock receiver, demo
│   ├── bridge/        space-hop projection, e2e-timeline/1.0, e2e-replay
│   ├── dashboard/     offline read-only HTML dashboard
│   ├── api/           FastAPI app
│   └── cli.py
├── delivery/          endpoints.example.json (loopback URLs, secret env-var names only)
├── policies/          versioned priority policy files (CONTROLLED_ASSUMPTION)
├── scenarios/         S01–S10 + mission_profiles/ (L2 public, L3 TAS template)
├── sweeps/            Phase 5 and Phase 7 sweep configurations
├── schemas/           JSON Schema 2020-12 exported from the models (drift-tested)
├── datasets/public/   pinned FIRMS snapshot + subsets with .provenance.json (raw files are immutable)
├── datasets/synthetic/ (synthetic data is generated at run time from seeds; nothing stored)
├── tools/             summarize_runs.py, phase5_reports.py, phase7_*.py, update_golden.py, derive_firms_subset.py
├── frontend/          dashboard output folder (dist/ is git-ignored)
└── tests/
```

## Data rules
* Public data: only from a hash-verified snapshot with a provenance sidecar; the runner refuses modified files. Licence: NASA data CC0 unless marked; please acknowledge NASA LANCE FIRMS (see sidecar). FIRMS records are public-data replay input, not spacecraft output.
* Synthetic data: always `data_origin: synthetic`, provider `orbital_edge.synthetic`; never presented as public data.
* VIIRS confidence stays categorical; MODIS stays 0–100; neither is a probability. Priority is computed separately.

## Documentation
Research `../research/`, specification `../spec/`, design `../design/`, validation `../validation/`, demo `../demo/`, status `../DEVELOPMENT_STATUS.md`.
