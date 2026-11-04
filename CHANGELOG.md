# Changelog

All notable changes to the Orbital Edge PoC are recorded here. Format based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/). Entries are built from the squash-merge history of `main` (`git log --oneline`); the short SHA and PR number are given for each. The project has no published release yet; `v0.1.0-rc1` is a suggested tag only (see `RELEASE_NOTES_RC.md`).

## [Unreleased]

### Changed
- Dashboard redesigned into a story-first, TAS-facing demo (Issue #51): Executive Overview with headline numbers and one Evidence Scope block, End-to-End Flow (simulated and wall-clock lanes), Scenario Results as cards in four groups, Policy Comparison charts by question (timeliness, throughput, fairness, resource pressure), Trade-offs and Limitations with adverse results kept, a simplified six-column Event Queue, an Event Detail lifecycle view with technical metadata collapsed, and a Technical Evidence section. Presentation only: no metric, schema, claim or product behaviour changed; offline and self-contained; WCAG AA contrast checked; new `test_dashboard_story.py` — `design/13`.

### Added
- TAS Review Pack (Issue #63): `docs/tas-review-pack/` builds `Orbital_Edge_TAS_Review_Pack.pdf` (11 pages, A4 landscape: a short proposal, a technical validation brief, evidence boundaries, key results S01/S02/S06/S10 with their trade-offs, limitations, the next validation step with TAS and demo access). Every number is read from committed run files at build time; `verify_review_pack.py` checks 36 quoted numbers against `reports/RESULTS_SUMMARY.md`, forbidden claim wording, layout, hygiene and spelling. Output goes to git-ignored `dist/tas-review-pack/`. Documentation only: no product, metric, schema, evidence or claim change.
- Cross-platform portable, zero-install demo package for TAS (Issue #51; supersedes the Windows-only package of PR #58): `packaging/tas-demo/` builds `dist/Orbital_Edge_PoC_Demo_CrossPlatform.zip` with a `Windows/` package (python.org embeddable CPython 3.13, pinned wheels, no external Visual C++ prerequisite: python.org's unmodified `vcruntime140*.dll` are included under the conditions in `MICROSOFT_DISTRIBUTABLE_CODE.txt`) and a `macOS/` package (python-build-standalone CPython 3.13 for arm64 and x86_64, pinned wheels, `.command` launchers, hardware-based runtime choice). Both replay S01 from the packaged program, build and verify the dashboard and open it; Quick Preview launchers are labelled and run no replay. Static ZIP verification (Mach-O architectures and signatures, modes, checksums, licences), Windows and macOS clean-room scripts, a `TAS package` workflow that runs them on GitHub-hosted Windows, macOS Apple Silicon and macOS Intel machines, and `poc/tests/test_tas_package.py`. Bytecode is cached outside the program files. Not signed or notarized on macOS (documented). No product, metric, schema, evidence or claim change.
- One-click Windows demo launcher `start-demo.ps1` (and the thin wrapper `start-demo.bat`): checks Python 3.11+, uses or prepares `poc\.venv`, replays S01 end to end into a temporary workspace outside the repository, builds and verifies the dashboard from the fresh timeline, opens it, prints `LOG=<path>`; flags `-NoOpen`, `-SkipReplay`, `-Reset`. Usability only; no product behaviour, schema, claim or evidence changed — branch `chore/51-demo-launcher` (instruction on Issue #51).

## Merged on 2026-10-28 … 2026-10-30 (kept from the closeout)

### Added
- Delivery-level redrive: same `delivery_id` and frozen payload, idempotent `redrive_id`, additive table `delivery_redrives`, `POST /v0/deliveries/{delivery_id}/redrive`, `cli delivery-redrive`, redrive audit actions, derived `effective_delivery_status`, metrics `redrives`; a failed Event Object is never reopened (#3 slice 3.3, owner decision D3 = A) — PR #52, merged as `a7caac2` (branch `feat/3-redrive`).
- `cli e2e-replay`: scenario → simulator → space hop → `enqueue_event` → signed loopback webhooks → workflow → ack, with `e2e-timeline/1.0` JSON + CSV, `e2e-run-manifest/1.0` and `summary.md`; failure injection, opt-in breaker and `--recover`; `export-schemas` also writes both report schemas; committed evidence in `reports/e2e/` (S01, S10, failure / recovery S02) (#4 slices 4.3 / 4.4b) — PR #53 merged as `4abee9e`.

### Changed
- Release-candidate closeout documentation: `README.md` first screen, `poc/README.md` reproduction guide, current-state section in `DEVELOPMENT_STATUS.md`, this changelog (#6) — branch `docs/6-rc-closeout`.

## Phase 7 Sprint 2 and validation — merged to `main` (2026-10-27 … 2026-10-28)

### Added — Issues #3, #4, #5, #6
- Dashboard Event Queue and Event Detail views from one validated `e2e-timeline/1.0` file (`--timeline`), separate simulated / wall-clock panels, no cross-basis duration (#5) — `49feefb` (PR #49).
- `DeliveryService.enqueue_event` bridges the simulated space hop to the loopback ground hop: integrity and lifecycle checks, idempotent re-enqueue, conflict and ordering refusals, audited (#4 slice 4.2) — `d716105` (PR #48).
- Technical validation report, validation matrix, reproducibility manifest (schema and stdlib generator `tools/build_repro_manifest.py`), release-candidate checklist, demo runbook / script / checklist, architecture and data-flow view `design/14`, release-notes draft, this changelog and the final-state skeleton, as skeletons with final values pending (#6) — `d9a178d` (PR #50).
- Read-only offline dashboard: Mission Replay and Baseline Comparison views with adverse findings (#5) — `b927bdf` (PR #46).
- `e2e-timeline/1.0` contract, builder, validator and CSV (#4 slice 4.4a) — `c7ef33f` (PR #44).
- Validation registers: claims, limitations, partner inputs, failure / recovery matrix (#6) — `f2fe6aa` (PR #45).
- Circuit breaker dispatch integration, `GET /v0/delivery/endpoints`, `cli delivery-endpoints` (#3 slice 3.2) — `734efe5` (PR #43).
- Pure space-hop projection and ground-start ordering check (#4 slice 4.1) — `30f6cdd` (PR #36).
- Circuit breaker state machine and `endpoint_health` store (#3 slice 3.1) — `934bfc5` (PR #35).

### Fixed
- All `DeliveryStore` reads hold the existing lock (#37) — `d30824d` (PR #42).
- Background-delivery tests use robust wait budgets instead of tight fixed waits (#30) — `f3d755e` (PR #32).

### Changed — process and tooling
- Agent worker: bounded per-call timeout for `gh` (#31) — `30c120c` (PR #47).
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
