# 01 — Technical Architecture

> Draft for internal review (2026-10-14), AI-assisted; requires human review. Describes the implemented PoC Foundation (`poc/`). Nothing here is flight software, a CCSDS implementation, or a production design.

## 1. Principles (priority order from the brief)

1. Reproducible — integer-ms simulated clock, deterministic IDs, seeded/hashed randomness, no wall clock in experiment outputs.
2. Measurable — every run emits metrics, invariants, fingerprints.
3. Testable — pure functions for policies and rules; engine with no I/O.
4. Windows-local — Python venv only; no Docker, broker, database or cloud.
5. Modular — contract, rules, scheduling, simulation, experiments, API in separate packages.
6. Replaceable — policies behind one interface; storage behind one class; adapters per source.
7. No unnecessary infrastructure — Kafka/Kubernetes/MongoDB deliberately absent.

## 2. Technology decisions

| Candidate (brief) | Decision | Necessity vs complexity |
|---|---|---|
| Python | **Used** (≥3.11; tested on 3.13 / Windows 11) | Core |
| Pydantic / JSON Schema | **Used** — Pydantic v2 models are the contract; JSON Schema 2020-12 exported and drift-tested | Core |
| FastAPI | **Used** — thin API skeleton | Needed for O4 (workflow integration shape) |
| MongoDB | **Not used** — in-memory store (API) + JSON files (runs) | A DB adds setup on Windows and nothing to reproducibility; revisit when persistence across restarts is needed (SQLite first) |
| Python deterministic simulator | **Used** — own engine (decision D-07) | Core |
| React / light web UI | **Deferred** — wireframes + data contracts (`06_UI_WIREFRAMES.md`) | Not needed to produce evidence |
| pytest | **Used** — test count and latest result in `DEVELOPMENT_STATUS.md` | Core |
| Kafka / Kubernetes | **Excluded** | Not justified at this stage |

## 3. Logical architecture

```text
                ┌────────────────────────── poc/src/orbital_edge ──────────────────────────┐
 Public data ──►│ ingest/        firms.py (FIRMS CSV adapter)   synthetic.py (seeded)       │
 (hashed        │      │ DetectionInput (contract)                                        │
  snapshot)     │      ▼                                                                   │
                │ events/        factory.py ─► model.py (Event Object v0.1) ◄─ lifecycle.py│
                │      │          canonical.py (c14n, ids, hashes)   cloudevents.py        │
                │      │ uses                                                             │
                │ policies/      priority_rules.py (versioned rules, SLA)                  │
                │      │         scheduling.py (FIFO / Priority-only / Orbital Edge / EDF) │
                │      ▼                                                                   │
                │ simulator/     engine.py (deterministic replay)  types.py                │
                │      ▼                                                                   │
                │ experiments/   scenario.py  runner.py  metrics.py  invariants.py         │
                │                report.py   mission_profile.py (L2/L3)                    │
                │      ▼                                                                   │
                │ api/app.py (FastAPI)            cli.py (run, run-all, export-schemas)    │
                └──────────────────────────────────────────────────────────────────────────┘
 Config:  poc/policies/*.json   poc/scenarios/*.json   poc/scenarios/mission_profiles/*.json
 Output:  poc/schemas/*.schema.json   reports/runs/<scenario>/<run_id>/*
```

## 4. Data flow

**Replay (experiments):**
`Scenario JSON → load priority policy → detections (synthetic generator | FIRMS adapter on hash-verified file) → build_event() per detection (validate → normalize → prioritize → SLA → route → serialize → integrity) → SLA feasibility vs contact plan → SimEvent workload (shared) → for each policy: engine.run() → DeliveryRecords → metrics + invariants + lifecycle projection → manifest + comparison.md`

**Ingest (API, production-facing shape):**
`POST /v0/events (DetectionInput) → build_event() with wall-clock ingestion time → store → GET / workflow-entry / ack`

## 5. Boundary: simulator vs production-facing services

| Concern | Simulation side | Production-facing side |
|---|---|---|
| Clock | Integer ms from scenario epoch; `basis: simulated` | Wall clock; `basis: wall_clock` |
| Event creation | Same `build_event()` | Same `build_event()` |
| Delivery | `simulator/engine.py` over contact windows | Not implemented (v0.1 has a `workflow-entry` stand-in endpoint) |
| Storage | In-process; outputs to `reports/runs` | In-memory `Store` |
| Randomness | Hash-based draws | None |

Rule: simulated timestamps never enter the API store, and API wall-clock timestamps never enter experiment outputs (`test_no_wall_clock_in_outputs`). The shared core (contract, factory, rules) is identical on both sides, so what is validated in simulation is the same code that the API uses.

## 6. Quality attributes and how they are achieved

| Attribute | Mechanism |
|---|---|
| Determinism | Integer ms; uuid5 IDs; `unit_interval(seed, …)` hashing; sorted iteration; no `datetime.now()` in runner outputs |
| Fairness | Shared workload + fingerprint check per policy (spec/04 §3) |
| Correctness | Pydantic validators (timestamps, lifecycle, geometry); invariants I1–I7 on every run |
| Traceability | Provenance block, source-record hash, run manifest with input + code sha256 |
| Performance | Heap fast path for static-key policies; inlined Orbital Edge selection (equality-tested); S10 (7,585 events × 3 policies) ≈ 75 s on a laptop |
| Security hygiene | No credentials anywhere; public data keyless; no network calls at runtime or in tests |
