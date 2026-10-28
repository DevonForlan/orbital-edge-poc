# Orbital Edge PoC Foundation (v0.1)

Ground-based, pre-validation software for the post-detection layer of *Orbital Edge as a Service*:
`Detection Result → Event Object → Priority / SLA → Delivery Orchestration → API / Dashboard → Operational Action`.

> **Status:** concept / pre-validation. Simulated delivery only. Not flight software, not a CCSDS/DTN implementation, not validated by TAS, no customer validation, no organisational involvement (independent personal project). All simulation parameters are CONTROLLED_ASSUMPTIONs unless sourced. AI-assisted; review before use.

## Windows setup (PowerShell)

Requirements: Python ≥ 3.11 (tested with 3.13 on Windows 11). No database, Docker or cloud service.

```powershell
cd <path-to-your-clone>\poc
python -m venv .venv
.\.venv\Scripts\python -m pip install --upgrade pip
.\.venv\Scripts\python -m pip install -e ".[dev]"
.\.venv\Scripts\python -m pytest -q            # full suite, offline, ~2 min
```

If the path with non-ASCII characters causes trouble in a tool, the commands above still work from PowerShell; Git Bash users can use `.venv/Scripts/python.exe`.

## Common commands

```powershell
.\.venv\Scripts\python -m orbital_edge.cli list-scenarios
.\.venv\Scripts\python -m orbital_edge.cli run S02_congestion                       # → ..\reports\runs\S02_congestion\<run_id>\
.\.venv\Scripts\python -m orbital_edge.cli run S02_congestion --policies fifo,priority_only,orbital_edge,edf
.\.venv\Scripts\python -m orbital_edge.cli run-all                                   # S01–S10 (S10 ≈ 75 s)
.\.venv\Scripts\python tools\summarize_runs.py                                       # → ..\reports\RESULTS_SUMMARY.md
.\.venv\Scripts\python -m orbital_edge.cli export-schemas                            # regenerate schemas/ after model changes
.\.venv\Scripts\python -m orbital_edge.cli validate-policy policies\wildfire_priority_v0.1.0.json
.\.venv\Scripts\python -m uvicorn orbital_edge.api.app:app --port 8000               # API, docs at http://127.0.0.1:8000/docs

# Phase 5 sensitivity sweep (21 cells x 10 seeds x 8 policies + 2 anchors, ~10 min on 15 workers)
.\.venv\Scripts\python -m orbital_edge.cli sweep                                     # -> ..\reports\phase5\ (CSV/JSON)
.\.venv\Scripts\python -m orbital_edge.cli sweep --seeds 1001,1002 --cells C00_center --out $env:TEMP\p5   # quick subset
.\.venv\Scripts\python tools\phase5_reports.py                                       # -> ..\reports\PHASE5_*.md
.\.venv\Scripts\python tools\update_golden.py                                        # only after an intentional behaviour change
```

### Phase 6 — Event Delivery Service (real webhooks, loopback only)

```powershell
.\.venv\Scripts\python -m orbital_edge.cli delivery-demo        # 59 real FIRMS rows -> local mock receiver -> ..\reports\phase6\delivery_demo.json
.\.venv\Scripts\python -m orbital_edge.cli new-webhook-secret   # local test secret (never commit secrets)
.\.venv\Scripts\python -m orbital_edge.cli mock-receiver --config delivery\endpoints.example.json --behavior dashboard=fail:2:503
.\.venv\Scripts\python -m orbital_edge.cli dispatch --config delivery\endpoints.example.json --store $env:TEMP\oe.sqlite
```

### Phase 7 — breaker, redrive, simulator bridge (Issues #3, #4)

```powershell
.\.venv\Scripts\python -m orbital_edge.cli e2e-replay S01                  # simulator -> space hop -> loopback webhook -> ack -> ..\reports\e2e\S01
.\.venv\Scripts\python -m orbital_edge.cli e2e-replay S10 --out $env:TEMP\oe-e2e   # public FIRMS replay (7,585 records, ~2 min)
.\.venv\Scripts\python -m orbital_edge.cli e2e-replay S02 --out $env:TEMP\oe-e2e --behavior workflow:duty-officer-alerts=always:503 --breaker --recover
.\.venv\Scripts\python -m orbital_edge.cli delivery-endpoints --config delivery\endpoints.example.json --store $env:TEMP\oe.sqlite
.\.venv\Scripts\python -m orbital_edge.cli delivery-redrive --config delivery\endpoints.example.json --store $env:TEMP\oe.sqlite --delivery-id <id> --reason "endpoint fixed"
.\.venv\Scripts\python -m orbital_edge.dashboard --timeline ..\reports\e2e\S01\timeline.json
```

`e2e-replay` writes `timeline.json` / `timeline.csv` (`e2e-timeline/1.0`), `manifest.json` (`e2e-run-manifest/1.0`) and `summary.md`. The space hop is a controlled simulation result (basis `simulated`); the ground hop is a local loopback measurement (basis `wall_clock`); no duration across the two is computed. Design: `..\design\12_E2E_TIMELINE_CONTRACT.md` §11, `..\design\09_DELIVERY_SERVICE.md` §10–11.

`delivery/endpoints.example.json` holds endpoint URLs and the *names* of environment variables with the `whsec_` secrets (`OE_WHSEC_DUTY_OFFICER`, `OE_WHSEC_DASHBOARD`, `OE_WHSEC_ARCHIVE`). Any non-loopback URL is rejected. The API enables delivery when `OE_DELIVERY_CONFIG` points to such a file and persists events when `OE_STORE_PATH` is set. Design: `..\design\09_DELIVERY_SERVICE.md`.

Policies available: `fifo`, `priority_only`, `edf`, `priority_edf`, `orbital_edge`, and ablations `oe_no_aging`, `oe_no_sla_order`, `oe_no_feasibility`.

Each run directory contains `manifest.json` (fingerprints, code hash, disclaimer), `metrics.json`, `records_<policy>.json`, `rejections.json`, `event_objects_sample.json` and `comparison.md`. Re-running the same scenario with the same code gives byte-identical files and the same `run_id`.

## Layout

```text
poc/
├── pyproject.toml
├── src/orbital_edge/
│   ├── events/        Event Object contract, lifecycle, canonical JSON/IDs, factory, CloudEvents mapping
│   ├── policies/      priority/SLA rules (priority_rules.py), scheduling policies (scheduling.py)
│   ├── simulator/     deterministic mission replay engine
│   ├── experiments/   scenarios, runner, metrics, invariants, report, mission profiles (L2/L3)
│   ├── ingest/        FIRMS CSV adapter, seeded synthetic generator
│   ├── api/           FastAPI skeleton ("backend")
│   └── cli.py
├── policies/          versioned priority policy files (CONTROLLED_ASSUMPTION)
├── scenarios/         S01–S10 + mission_profiles/ (L2 public, L3 TAS template)
├── schemas/           JSON Schema 2020-12 exported from the models (drift-tested)
├── datasets/public/   pinned FIRMS snapshot + subsets with .provenance.json (raw files are immutable)
├── datasets/synthetic/ (synthetic data is generated at run time from seeds; nothing stored)
├── tools/             derive_firms_subset.py, summarize_runs.py
├── frontend/          placeholder — wireframes in ../design/06_UI_WIREFRAMES.md
└── tests/
```

## Data rules
* Public data: only from a hash-verified snapshot with a provenance sidecar; the runner refuses modified files. Licence: NASA data CC0 unless marked; please acknowledge NASA LANCE FIRMS (see sidecar).
* Synthetic data: always `data_origin: synthetic`, provider `orbital_edge.synthetic`; never presented as public data.
* VIIRS confidence stays categorical; MODIS stays 0–100; neither is a probability. Priority is computed separately.

## Documentation
Research `../research/`, specification `../spec/`, design `../design/`, status `../DEVELOPMENT_STATUS.md`.
