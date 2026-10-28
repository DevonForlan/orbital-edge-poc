# Changelog

All notable changes to the Orbital Edge PoC are recorded here. Format based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/). Entries are built from the squash-merge history of `main` (`git log --oneline`); the short SHA and PR number are given for each. The project has no published release yet; `v0.1.0-rc1` is a suggested tag only (see `RELEASE_NOTES_RC.md`).

## [Unreleased]

### Added — Phase 7 Sprint 2 / validation (Issues #3, #4, #5, #6)
- Technical validation report, validation matrix, reproducibility manifest (schema and stdlib generator `tools/build_repro_manifest.py`), release-candidate checklist, demo runbook / script / checklist, architecture and data-flow view `design/14`, release-notes draft, this changelog and the final-state skeleton (#6; this PR).
- Read-only offline dashboard: Mission Replay and Baseline Comparison views with adverse findings (#5) — `b927bdf` (PR #46).
- `e2e-timeline/1.0` contract, builder, validator and CSV (#4 slice 4.4a) — `c7ef33f` (PR #44).
- Validation registers: claims, limitations, partner inputs, failure / recovery matrix (#6) — `f2fe6aa` (PR #45).
- Circuit breaker dispatch integration, `GET /v0/delivery/endpoints`, `cli delivery-endpoints` (#3 slice 3.2) — `734efe5` (PR #43).
- Pure space-hop projection and ground-start ordering check (#4 slice 4.1) — `30f6cdd` (PR #36).
- Circuit breaker state machine and `endpoint_health` store (#3 slice 3.1) — `934bfc5` (PR #35).

### Fixed
- All `DeliveryStore` reads hold the existing lock (#37) — `d30824d` (PR #42).

### Changed — process and tooling
- Agent worker fix-run claim drops a stale `agent:review`; label retries covered (#29) — `8d95938` (PR #34).
- Worker log retention (#28) — `2fdb0c2` (PR #33).
- Durable session handoff to GitHub with secret / local-path scan (#40) — `c57f0c2` (PR #41).
- Owner decision on scheduler follow-ups recorded in `design/10` (#24: A / A / A) — `c1532af` (PR #38).
- `DEVELOPMENT_STATUS` synced after fast-track merges — `265ab5c` (PR #27).
- Sprint 2 readiness design (`design/11`) and engineering baseline — `12fa838` (PR #19).

## Phase 7 Sprint 1 and collaboration setup (2026-10-19 … 2026-10-24)

### Added
- Scheduler v0.2 candidate mechanisms and evaluation; no candidate adopted, v0.1 remains the reference (#1) — `0e3485b` (PR #11).
- Opt-in background delivery dispatcher and per-level delivery metrics (#2) — `d0dfc76` (PR #10).
- Autonomous development workflow v1 (agent worker) — `ebe4e4d` (PR #14).

### Changed
- GitHub as shared state for results, blockers and owner decisions — `1d6bb5f` (PR #25).
- CI pinned to `ubuntu-24.04` — `b8411a0` (PR #26).
- Pilot checklist in `docs/AGENT_WORKFLOW.md` §11 — `88a17ae` (PR #16).
- Phase 7 Sprint 1 closeout and proposal → decision flow — `1e72641` (PR #13).
- GitHub collaboration setup results recorded — `426d1c6` (PR #8).

### Fixed
- Scheduled task registered with `conhost.exe --headless` (#20) — `0d54ae3` (PR #22).
- Bounded retry for transient `gh` failures; no orphan `agent:working` (#17) — `7088176` (PR #21).

## Phases 1–6 (initial import, 2026-10-19)

### Added
- Initial import of the PoC — `6ce79ff`:
  - Phase 1 research (`research/`), Phase 2 specification v0.2 (`spec/`), Phase 3 design (`design/01–08`);
  - Phase 4 foundation: Python package, Event Object v0.1.0 and JSON Schemas, deterministic simulator, scenarios S01–S10, pinned NASA FIRMS snapshot (public-data replay input), CLI and API skeleton;
  - Phase 5 sensitivity sweep and ablations (`reports/PHASE5_*.md`, `reports/phase5/`);
  - Phase 6 Event Delivery Service: signed loopback webhooks, retry, idempotency, hash-chained audit, acknowledgment, mock receiver (`design/09`).
