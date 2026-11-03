# Orbital Edge as a Service — PoC

A local proof of concept for the **post-detection layer** of satellite Earth-observation services: what happens to a detection result after it exists.

```text
Detection Result → Event Object → Priority / SLA → Delivery Orchestration → API / Dashboard → Operational Action
```

Orbital Edge does **not** build detection AI, onboard software, ground stations or protocols. It takes detection results (here: wildfire hotspots), turns them into a versioned **Event Object**, assigns a priority and an SLA, schedules them over a constrained (simulated) downlink, delivers them to workflow endpoints by signed webhooks, and tracks them until a workflow acknowledges them.

Independent personal project of the project owner (no employer or other organisation involved). Stage: concept / pre-validation. AI-assisted; **requires human review before use or external sharing.**

## The problem

A detection is only useful once it reaches someone who acts on it. Between detection and action sit limited contact windows and downlink capacity, competing events of different urgency, unreliable receiving endpoints, and the need to show afterwards what was sent, when, and whether anyone acted. This PoC checks, under controlled assumptions, whether an explicit orchestration layer (prioritisation, SLA-aware scheduling, reliable delivery, audit and acknowledgment) can be specified, built and verified end to end. Prioritised event delivery already exists elsewhere (for example OroraTech for wildfire); no novelty is claimed for it.

## What is implemented

| Capability | Where |
|---|---|
| Deterministic mission-replay simulator (integer-ms clock, seeded) with scheduling policies `fifo`, `priority_only`, `edf`, `priority_edf`, `orbital_edge` and ablations; fair comparison on identical inputs (fingerprint enforced) | `poc/src/orbital_edge/simulator/`, `policies/`, `experiments/` |
| Event Object contract v0.1.0 (JSON Schema, lifecycle, timestamps with basis, provenance, integrity hash) | `spec/03_EVENT_OBJECT_CONTRACT.md`, `poc/schemas/` |
| Scenarios S01–S10, Phase 5 sensitivity sweep and ablations, scheduler v0.2 evaluation (no candidate adopted; v0.1 stays the reference) | `poc/scenarios/`, `reports/` |
| Event Delivery Service: signed (Standard-Webhooks-style) CloudEvents to **loopback** endpoints, retry with backoff, idempotency (`webhook-id`), hash-chained audit, workflow acknowledgment, opt-in background dispatcher | `poc/src/orbital_edge/delivery/`, `design/09_DELIVERY_SERVICE.md` |
| Per-endpoint circuit breaker (opt-in, persisted in SQLite) | `delivery/breaker.py`, `design/09` |
| Operator redrive of failed deliveries (same `delivery_id`, idempotent `redrive_id`; the Event Object is never reopened) | `design/09` §11 (#52) |
| Simulator → ground bridge (`enqueue_event`) and the `e2e-timeline/1.0` contract: simulated space hop and wall-clock ground hop on separate clocks, no cross-basis duration | `poc/src/orbital_edge/bridge/`, `design/12_E2E_TIMELINE_CONTRACT.md` |
| `e2e-replay`: scenario → simulator → space hop → loopback webhooks → workflow → ack → timeline, manifest and summary; failure injection, breaker and recovery | `design/12` §11, `reports/e2e/` — slices 4.3 / 4.4b, PR #53 (`4abee9e`) |
| Offline, read-only, story-first dashboard for a first-time reviewer: overview, end-to-end flow, scenario cards S01-S10, policy comparison charts, trade-offs and limitations (adverse findings kept), event queue, event lifecycle, technical evidence | `poc/src/orbital_edge/dashboard/`, `design/13_DASHBOARD.md` |
| Validation package: claims, limitations, partner-input requirements, failure / recovery matrix, technical validation report, reproducibility manifest, RC checklist, demo runbook | `validation/`, `demo/` |

Status per capability and PR: [`DEVELOPMENT_STATUS.md`](DEVELOPMENT_STATUS.md) (top section). Architecture and data flow: [`design/14_ARCHITECTURE_AND_DATA_FLOW.md`](design/14_ARCHITECTURE_AND_DATA_FLOW.md).

## Portable demo for TAS (Windows + macOS, no install)

One ZIP (about 60 MB) with a Windows package (python.org embeddable Python, pinned wheels) and a macOS package (python-build-standalone Python for Apple Silicon and Intel, pinned wheels) lets a recipient **extract, open the Windows or macOS folder, double-click `Start_Demo.bat` / `Start_Demo.command` and see the dashboard** without Python, pip, Homebrew, developer tools, internet or administrator rights. The macOS files are not signed or notarized (documented first-run approval in `macOS/README.txt`). Build, licensing review, security scan and verification: `packaging/tas-demo/PACKAGING.md`. The ZIP is a local build artefact (`dist/`, git-ignored): `poc/.venv/Scripts/python packaging/tas-demo/build_tas_package.py`.

## Run the demo (Windows)

**One click.** From the repository root:

```powershell
./start-demo.ps1
```

Windows users can also **double-click `start-demo.bat`** (a thin wrapper around the PowerShell script; the window stays open if something fails).

The launcher needs Python 3.11 or later. It uses `poc\.venv` (on the first run it creates it and installs `poc\requirements-lock.txt`, which needs PyPI access), replays scenario S01 end to end over loopback, builds the dashboard from that fresh timeline, checks that it carries the Event Queue / Event Detail data, and opens it in your default browser. It needs no Docker, cloud access, external endpoint or webhook secret. Everything it writes goes to `%TEMP%\oe-demo` (outputs and a full log; the last line printed is `LOG=<path>`), never into the repository, and committed evidence under `reports\` is not touched. On failure it prints the failed stage, the error and the log path, and exits non-zero.

Optional flags: `-NoOpen` (do not open the browser), `-SkipReplay` (reuse the committed S01 timeline for a near-instant dashboard), `-Reset` (empty the temporary demo workspace first). This is a controlled local proof of concept: simulated space hop, loopback ground hop; not a flight, mission or TAS result.

### Advanced / reproduction path (manual commands)

From the repository root of a clean clone. Outputs go to `$env:TEMP\oe-demo`, outside the repository, so the working tree stays clean.

```powershell
cd poc
python -m venv .venv
.\.venv\Scripts\python -m pip install -e ".[dev]" -c requirements-lock.txt
New-Item -ItemType Directory -Force $env:TEMP\oe-demo | Out-Null

# tests (offline)
.\.venv\Scripts\python -m pytest -q

# scenario replay: all policies on identical inputs
.\.venv\Scripts\python -m orbital_edge.cli run S02_congestion --out $env:TEMP\oe-demo\runs

# public FIRMS rows -> signed loopback webhooks -> workflow -> ack
.\.venv\Scripts\python -m orbital_edge.cli delivery-demo --out $env:TEMP\oe-demo\delivery_demo.json

# simulator -> simulated space hop -> loopback webhooks -> workflow -> ack -> e2e-timeline/1.0
.\.venv\Scripts\python -m orbital_edge.cli e2e-replay S01 --out $env:TEMP\oe-demo\e2e

# failure / recovery: duty officer always 503, archive 410, breaker on, then recover + redrive
.\.venv\Scripts\python -m orbital_edge.cli e2e-replay S02 --out $env:TEMP\oe-demo\e2e-fr --behavior workflow:duty-officer-alerts=always:503 --behavior workflow:batch-archive=gone --breaker --recover

# offline dashboard including Event Queue / Event Detail from the committed S01 timeline
.\.venv\Scripts\python -m orbital_edge.dashboard --timeline ..\reports\e2e\S01\timeline.json --out $env:TEMP\oe-demo\dashboard.html
```

Open `dashboard.html` in `$env:TEMP\oe-demo` with a browser (offline file, no server). Full reproduction guide, including the exact commands that produced `reports/e2e/`: [`poc/README.md`](poc/README.md). Guided demo: [`demo/DEMO_RUNBOOK.md`](demo/DEMO_RUNBOOK.md).

## Evidence classes

Every number in this repository carries one of these labels (definitions: [`validation/CLAIMS_REGISTER.md`](validation/CLAIMS_REGISTER.md)):

| Class | Meaning |
|---|---|
| CONTROLLED_ASSUMPTION | A parameter chosen for the PoC (loads, capacities, contact windows, SLA targets). Not a real satellite value |
| MEASURED_SIMULATION_RESULT | Produced by the deterministic simulator under controlled assumptions. Not mission performance |
| LOCAL_MEASUREMENT | Measured on one local machine over loopback HTTP. Not network or mission latency |
| PUBLIC_DATA_REPLAY | Public NASA FIRMS records replayed as input. Not spacecraft output |
| TAS_INPUT_REQUIRED | Cannot be settled without mission-partner input (none obtained; see [`validation/TAS_INPUT_REQUIREMENTS.md`](validation/TAS_INPUT_REQUIREMENTS.md)) |

## What is NOT claimed

- Not flight validated or flight tested; no onboard implementation and no onboard proof.
- Not mission validated; not TAS validated or TAS tested. There is no TAS collaboration, no organisational involvement or commitment, and no customer validation.
- No real satellite latency: space-hop times are simulated, ground-hop times are loopback measurements on one machine, and the two are never combined into an end-to-end latency.
- No real mission SLA: SLA targets are controlled simulation targets.
- Not production ready; no operational readiness (single process, local SQLite, no API authentication or TLS).
- No CCSDS, DTN / Bundle Protocol or ground-station model.
- No real external endpoints: delivery is loopback-only and non-loopback URLs are rejected.
- No TAS or mission data. NASA FIRMS records are public-data replay input, not spacecraft validation.
- No novelty claim for prioritised event delivery, which exists elsewhere (for example OroraTech for wildfire).

Full lists: [`validation/LIMITATIONS_REGISTER.md`](validation/LIMITATIONS_REGISTER.md), [`validation/CLAIMS_REGISTER.md`](validation/CLAIMS_REGISTER.md).

---

## Background

Workspace for the **Orbital Edge as a Service** concept and its technical pre-validation for discussion in the Thales Alenia Space / Space Business Catalyst context. No employer or other organisation is involved in or has provided resources, code or internal data to this project.

> **Status:** Concept / pre-validation. No formal TAS collaboration, no organisational involvement or resource commitment (independent personal project), no customer validation, no onboard implementation, no TAS mission data, no flight readiness, no demonstrated real-satellite performance advantage. All research, specification and code in this folder were prepared with AI assistance and **must be reviewed by a person before use or external sharing** (applicable AI usage policy).

## Contents

| Folder / file | What it is |
|---|---|
| Proposal documents, meeting decks and third-party programme material | Kept locally by the project owner; **not included in this repository** (see `docs/GITHUB_SECURITY_REVIEW.md`) |
| `research/` | Phase 1 — domain research, public dataset catalog, existing-solutions comparison, source register, findings & gaps |
| `spec/` | Phase 2 — PoC Specification v0.2, experiment matrix, Event Object contract, baselines, metrics, acceptance criteria, decisions |
| `design/` | Phase 3 onward — architecture, components, data model, API, simulator, UI wireframes, test strategy, roadmap (`01–08`); delivery service (`09`), scheduler v0.2 (`10`), Sprint 2 readiness (`11`), e2e timeline (`12`), dashboard (`13`), architecture and data flow (`14`) |
| `poc/` | PoC code: Python package, configs, schemas, public-data snapshot, tests. Start with `poc/README.md` |
| `reports/` | Generated outputs: scenario runs (`runs/`), `RESULTS_SUMMARY.md`, Phase 5 sweep (`phase5/`, `PHASE5_*.md`), delivery demo (`phase6/`), e2e replays (`e2e/`) |
| `validation/`, `demo/` | Validation package and demo runbook / script / checklist (Issue #6) |
| `docs/`, `CONTRIBUTING.md`, `CLAUDE.md`, `.github/` | Collaboration workflow, security review, contribution rules, CI and templates |
| `DEVELOPMENT_STATUS.md`, `CHANGELOG.md` | Current state and phase history; change log |

## Reading order for reviewers
1. `research/05_RESEARCH_FINDINGS_AND_GAPS.md` — what the evidence says (including what already exists elsewhere)
2. `spec/01_POC_SPECIFICATION_V0.2.md` — what the PoC tests and what it must not claim
3. `spec/02_EXPERIMENT_VALIDATION_MATRIX.md` and `reports/RESULTS_SUMMARY.md`
4. `validation/README.md` — claims, limitations and the validation package
5. `spec/04_BASELINE_DEFINITION.md` §6 and `validation/TAS_INPUT_REQUIREMENTS.md` — parameters only a mission partner could provide
