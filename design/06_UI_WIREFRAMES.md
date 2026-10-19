# 06 — UI Wireframes and Data Contracts

> Draft for internal review (2026-10-14), AI-assisted; requires human review. **No UI code exists in v0.1** (decision D-15). Every screen must show the evidence labels (`simulated`, `controlled_assumption`, disclaimer) wherever simulated numbers appear. All data comes from existing API endpoints or run output files; no screen computes metrics itself.

## Screen 1 — Mission Replay

```text
┌ Mission Replay ─────────────────────────────────────────────── [SIMULATED · CONTROLLED ASSUMPTIONS] ┐
│ Scenario [S02_congestion ▾]  Policies [☑ fifo ☑ priority_only ☑ orbital_edge ☐ edf]  [Run replay] │
│ run-387e…  input fingerprint 3f1a… (identical for all policies)  code 7cee…                         │
│ ── timeline (scenario clock) ───────────────────────────────────────────────────────────────────── │
│ windows   ▮▮    ▮▮    ▮▮    ▮▮    ▮▮      (outages hatched)                                         │
│ arrivals  ·  ·· · ···  ·  ·· ·   colored by priority level                                         │
│ backlog   ▁▂▃▅▆▇▇▆▅▃  (one line per policy)                                                          │
│ SLA feasibility: feasible 1,384 · infeasible(no contact) 110 · infeasible(capacity) 6               │
└──────────────────────────────────────────────────────────────────────────────────────────────────────┘
```
Data: `GET /v0/scenarios`; `POST /v0/replays`; `GET /v0/experiments/{run_id}` → `manifest`, `results[p].metrics`. Backlog series requires exposing `SimResult.backlog` (v0.2 addition).

## Screen 2 — Event Queue

```text
┌ Event Queue (t = 41,700 s, policy: orbital_edge) ─────────────────────────────────────────────────┐
│ lvl │ eff.lvl │ event_id │ type                 │ available │ deadline │ remaining B │ reasons      │
│  1  │   1     │ 6bc8…    │ wildfire.potential…  │ 40,912 s  │ 41,812 s │ 24,317      │ R01,R03,R05  │
│  4  │   2 ↑   │ a7b5…    │ …                    │ 33,010 s  │ 76,210 s │ 24,330      │ R07 (aged)   │
│ filter: level ▾ state ▾ unmeetable ☐                                                               │
└────────────────────────────────────────────────────────────────────────────────────────────────────┘
```
Data: live API mode → `GET /v0/events?priority_level=&state=`; replay mode → queue snapshots (v0.2: engine to emit snapshots at chosen times). Effective level and "unmeetable" flags come from the policy, not recomputed in the UI.

## Screen 3 — Event Detail / Workflow

```text
┌ Event 6bc8… ─────────────────────────────────────────────────────────── state: ACKNOWLEDGED ┐
│ Source (verbatim)          │ Normalized                  │ Derived                          │
│ acq_time "0324"            │ Point [lon, lat]            │ priority 1 critical               │
│ confidence "nominal"       │ confidence categorical      │ reasons R02_WATCH_ZONE_FRP, …     │
│ version "2.0NRT"           │   nominal (not probability) │ SLA SIM-P1 900 s → deadline …     │
│                            │ FRP 25.0 MW                 │ feasibility: infeasible_no_contact│
│ Timeline: observed(source) → available(sim) → queued → tx start → delivered → workflow → ack │
│ Provenance: NASA FIRMS · VIIRS_NOAA20_NRT · 2.0NRT · retrieved 2026-10-14 · sha256 2c40…     │
│ Evidence: source-record URN (not retrievable) · Integrity core_sha256 ✓                       │
│ [Mark workflow entry] [Acknowledge as workflow:duty-officer-alerts]                           │
└──────────────────────────────────────────────────────────────────────────────────────────────┘
```
Data: `GET /v0/events/{id}`, `POST …/workflow-entry`, `POST …/ack`. Timestamps rendered with their `basis` badge (source / simulated / wall clock).

## Screen 4 — Baseline Comparison

```text
┌ Baseline Comparison — S02_congestion (run-387e…) ──────────── [SIMULATED · NOT A MISSION RESULT] ┐
│ metric                          │ fifo     │ priority_only │ orbital_edge │ edf (ablation)        │
│ critical p95 queue wait (s)     │ …        │ …             │ …            │ …                      │
│ SLA met rate by level 1/2/3/4   │ …        │ …             │ …            │ …                      │
│ lowest level never transmitted  │ …        │ …             │ …            │ …                      │
│ invariants / repeatability      │ ✓ / ✓    │ ✓ / ✓         │ ✓ / ✓        │ ✓ / ✓                  │
│ Adverse results are shown, not hidden.  Metric definitions ↗ spec/05                              │
└──────────────────────────────────────────────────────────────────────────────────────────────────┘
```
Data: identical to `comparison.md` (`experiments/report.py` row definitions) — the UI should reuse the same row list so the table cannot diverge from the report.

## Suggested implementation (when needed)
Lightweight static page (or React + Vite) served separately, reading the API; charts per the dataviz guidance; dark/light themes; no client-side metric computation.
