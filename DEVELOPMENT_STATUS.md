# Development Status — Orbital Edge PoC

> Current state: section "Current state (2026-10-28, release-candidate closeout)" directly below. GitHub collaboration setup section last updated 2026-10-19; later Phase 7 status is recorded in the dated Phase 7 sections below. Prepared with AI assistance; **requires human review before use or external sharing** (applicable AI usage policy). Status: concept / pre-validation; independent personal project of the project owner — no TAS collaboration, no organisational involvement or commitment, no customer validation, onboard implementation, TAS mission data or flight readiness is implied.

## Current state (2026-10-28, release-candidate closeout)

**RC status: release-candidate checklist 23 / 23 on the merged commit `bbd4c67` — LOCAL POC COMPLETE (2026-10-30).** This is a statement about a local proof of concept under controlled assumptions (simulated space hop, loopback ground hop, public-data replay input), not a flight, mission, partner (TAS) or operational statement; see [`validation/RC_CHECKLIST.md`](validation/RC_CHECKLIST.md) and [`FINAL_PROJECT_STATE.md`](FINAL_PROJECT_STATE.md). `main` is at `bbd4c67` (#52, #53, #54 merged). The tag `v0.1.0-rc1` is suggested only and has not been created.

**TAS Review Pack (2026-11-04, Issue #63, documentation only):** `docs/tas-review-pack/` builds the external-facing `Orbital_Edge_TAS_Review_Pack.pdf` (11 pages: concise proposal + technical validation brief) into git-ignored `dist/tas-review-pack/`. Numbers are read from committed run files and re-checked by `verify_review_pack.py`; evidence classes and limitations follow `validation/CLAIMS_REGISTER.md` and `validation/LIMITATIONS_REGISTER.md`. Owner review is required before external use.

### Capabilities

| Capability | Where | Status | Evidence |
|---|---|---|---|
| Deterministic simulator, scheduling policies and ablations, scenarios S01–S10, Event Object v0.1.0 | `poc/src/orbital_edge/{simulator,policies,experiments,events}/`, `spec/03`, `poc/schemas/` | merged (initial import `6ce79ff`) | `reports/runs/`, `reports/RESULTS_SUMMARY.md`; `test_simulator_engine.py`, `test_experiments.py`, `test_event_object.py`, golden S01 / S02 |
| Phase 5 sensitivity sweep and ablations | `experiments/sweep.py`, `cli sweep` | merged (`6ce79ff`) | `reports/PHASE5_*.md`, `reports/phase5/`; `test_phase5.py` |
| Scheduler v0.2 evaluation (no candidate adopted; v0.1 stays the reference) | `design/10` | merged — PR #11 (`0e3485b`); owner decision #24 recorded in PR #38 (`c1532af`) | `reports/PHASE7_SCHEDULER_V02.md`; `test_phase7_scheduler.py` |
| Event Delivery Service: signed loopback webhooks, retry, idempotency, hash-chained audit, ack, mock receiver | `poc/src/orbital_edge/delivery/`, `design/09` | merged (`6ce79ff`) | `reports/phase6/delivery_demo.json`; `test_delivery.py` |
| Background dispatcher, per-level delivery metrics | `delivery/dispatcher.py`, `design/09` §9 | merged — PR #10 (`d0dfc76`); wait-budget test robustness PR #32 (`f3d755e`) | `test_dispatcher.py` |
| Store reads under the shared lock | `delivery/store.py` | merged — PR #42 (`d30824d`) | `test_store_concurrency.py` |
| Cross-platform portable zero-install TAS demo package (Windows x64 + macOS arm64/x86_64; unzip, double-click, dashboard); supersedes the Windows-only package (PR #58 `46bdd4c`) | `packaging/tas-demo/` (`build_tas_package.py`, `verify_package.py`, `macho.py`, `launcher/`, `docs/`, `cleanroom/`, `third-party/`, `PACKAGING.md`), `.github/workflows/tas-package.yml` | in PR (Issue #51); ZIP is a local build artefact in `dist/` | `poc/tests/test_tas_package.py`; static `verify_package.py`; Windows and macOS clean-room runs (results on the PR and Issue #39); licensing review in `PACKAGING.md` §4; macOS is not signed or notarized (§6) |
| Circuit breaker: state machine and `endpoint_health` store; dispatch integration, `GET /v0/delivery/endpoints`, `cli delivery-endpoints` | `delivery/breaker.py`, `delivery/service.py` | merged — PR #35 (`934bfc5`), PR #43 (`734efe5`) | `test_breaker.py`, `test_breaker_dispatch.py` |
| Redrive (delivery-level, idempotent `redrive_id`, Event Object never reopened) | `design/09` §11, `cli delivery-redrive`, `POST /v0/deliveries/{delivery_id}/redrive` | merged — PR #52 (`a7caac2`, slice 3.3) | `test_redrive.py`; failure / recovery e2e run below |
| Space-hop projection and ground-start ordering check | `bridge/space_hop.py` | merged — PR #36 (`30f6cdd`) | `test_bridge_space_hop.py` |
| `e2e-timeline/1.0` contract, builder, validator, CSV | `bridge/timeline.py`, `design/12` | merged — PR #44 (`c7ef33f`) | `test_e2e_timeline.py`, `poc/schemas/` |
| Bridge enqueue (`enqueue_event`): simulated space hop → loopback ground hop | `delivery/service.py`, `design/09` §10 | merged — PR #48 (`d716105`) | `test_bridge_enqueue.py` |
| `e2e-replay` CLI, run manifest and timeline export | `bridge/replay.py`, `design/12` §11 | merged — PR #53 (`4abee9e`, slices 4.3 / 4.4b) | `reports/e2e/S01`, `reports/e2e/S10`, `reports/e2e/failure_recovery/S02` (manifest + summary); `test_e2e_replay.py` |
| Dashboard: Mission Replay, Baseline Comparison, adverse findings | `poc/src/orbital_edge/dashboard/`, `design/13` | merged — PR #46 (`b927bdf`) | `test_dashboard.py` |
| Dashboard redesign: story-first, TAS-facing (Executive Overview, End-to-End Flow, Scenario Results, Policy Comparison, Trade-offs and Limitations, Event Queue, Event Detail / Lifecycle, Technical Evidence); presentation only | `poc/src/orbital_edge/dashboard/`, `design/13` | Issue #51, PR in review (branch `feat/51-dashboard-redesign`) | `test_dashboard_story.py`, `test_dashboard.py`, `test_dashboard_timeline.py` |
| Dashboard: Event Queue and Event Detail from `e2e-timeline/1.0` (`--timeline`) | `design/13` §3.1 | merged — PR #49 (`49feefb`) | `test_dashboard_timeline.py`; renders `reports/e2e/S01/timeline.json` (test on `feat/4-e2e-replay`) |
| Validation registers (claims, limitations, partner inputs, failure / recovery matrix) | `validation/` | merged — PR #45 (`f2fe6aa`) | documents |
| Validation report, matrix, reproducibility manifest, demo package, RC checklist | `validation/`, `demo/`, `design/14`, `tools/build_repro_manifest.py` | skeletons merged — PR #50 (`d9a178d`); filled from the RC regression in the closeout PR | `test_repro_manifest.py` |
| Agent worker tooling (bounded `gh` per-call timeout) | `tools/agent_worker.ps1` | merged — PR #47 (`30c120c`) | `tools/tests/Test-AgentWorker.ps1` |

### Committed end-to-end evidence (`reports/e2e/`, from the manifests)

Space hop: MEASURED_SIMULATION_RESULT (basis `simulated`, CONTROLLED_ASSUMPTION parameters). Ground hop: LOCAL_MEASUREMENT (basis `wall_clock`, loopback mock receiver). S10 input: PUBLIC_DATA_REPLAY. No cross-basis duration.

| Run | Scenario (seed 20261014, policy `orbital_edge`) | Records | Downlinked / not (simulated) | Ground deliveries | Attempts | Breaker deferrals | Redrives | Acks | Audit valid | Space sha256 |
|---|---|---|---|---|---|---|---|---|---|---|
| Happy path | `S01_normal_workload` | 150 | 150 / 0 | 157 delivered | 157 | 0 | 0 | 150 | True | `ca1f1de27b38` |
| Public FIRMS replay | `S10_public_dataset_replay` | 7585 | 6846 / 739 | 6846 delivered | 6846 | 0 | 0 | 6846 | True | `0ef35daec6fe` |
| Failure / recovery (duty officer always 503, archive 410, breaker, recover) | `S02_congestion` | 1500 | 881 / 619 | 982 delivered | 1195 | 199 | 209 | 672 | True | `086b39f73380` |

Reproduction commands: `poc/README.md` §6.

### Open pull requests and branches

| Item | Branch | State |
|---|---|---|
| Issue #3 slice 3.3 redrive | `feat/3-redrive` | merged (PR #52, `a7caac2`) |
| Issue #4 slices 4.3 / 4.4b `e2e-replay` | `feat/4-e2e-replay` | merged (PR #53, `4abee9e`) |
| Issue #6 release-candidate closeout docs | `docs/6-rc-closeout` | merged (PR #54, `bbd4c67`); merged-commit evidence recorded in the evidence-only PR |

### What remains

1. **Merges:** all done. The evidence-only PR records the merged-commit results.
2. **Merged-commit evidence (2026-10-30, `bbd4c67`):** CI on merged `main` at `bbd4c67` (push run 40997698010): smoke 3.11 success, full 3.13 success; Windows PowerShell 5.1 workflow dispatched on `main` (run 40997932516) success; fresh GitHub clone of `bbd4c67`: install from `requirements-lock.txt` OK, pytest 348 passed, schema drift 0, S01 150 / 150 acknowledged, S10 6,846 delivered / 739 not downlinked, S02 failure / recovery 982 / 982 delivered after recovery with 209 redrives, audit valid in all three, space hashes equal the committed manifests, dashboard 150 events, CLI and API smoke pass, tree clean afterwards; manifest `cbde1e0846da85febfc412122df25c279fae4abe80d8cd77de99d4d88ae76e9f` (Issue #6). RC checklist 23 / 23.
3. **External inputs T-01 … T-12** (`validation/TAS_INPUT_REQUIREMENTS.md`): contact plan, event-channel capacity, message size, current delivery policy, operational SLA expectations, detection output contract, availability distribution, onboard constraints, protocol expectations, ground workflow endpoints, a Level-3 mission profile and a partner technical review. None has been obtained; all stay TAS_INPUT_REQUIRED. Without them no representative (mission-level) validation is possible.

## 1. Completed phases

| Phase | Status | Output |
|---|---|---|
| 0 Inventory | ✔ | Existing proposal, decks and logs read. `orbital_edge_poc_context.md` and "PoC Specification v0.1" **not found** → v0.1 reconstructed from Supporting Document / Reader Deck (spec/01 §1) |
| 1 Domain research | ✔ | `research/01`–`05`; 174 registered sources (A/B/C/D/E/P) |
| 2 Specification & validation design | ✔ | `spec/01`–`07` (v0.2) |
| 3 Technical architecture | ✔ | `design/01`–`08` |
| 4 PoC Foundation | ✔ (foundation scope) | `poc/` package, configs, schemas, public-data snapshot, CLI, API skeleton, 108 tests, generated reports |
| 5 Scheduling validation & sensitivity | ✔ (2026-10-14; re-verified 2026-10-16) | Sweep runner, ablation policies, new metrics, 1,696 policy runs, `reports/PHASE5_*.md`, `reports/phase5/` CSV/JSON, 128 tests |
| 6 Event Delivery Service | ✔ core scope (2026-10-16) | `poc/src/orbital_edge/delivery/`, API delivery endpoints, mock receiver, CLI, `design/09_DELIVERY_SERVICE.md`, 154 tests |
| GitHub collaboration setup | ✔ private repository live, CI green, Phase 7 issues created (2026-10-19) | See "GitHub Collaboration Setup" below |

## GitHub Collaboration Setup (status 2026-10-19)

**State: private repository created and populated; collaboration workflow in use.** Ownership (owner statement, 2026-10-17): independent personal project; no employer involvement, resources, code or internal data. Recorded as the owner's confirmation only — not a completed legal or third-party data-rights review.

| Item | Result |
|---|---|
| Repository | https://github.com/DevonForlan/orbital-edge-poc |
| Owner | `DevonForlan` (personal account) |
| Visibility | **PRIVATE** (verified via `gh repo view`: `visibility = PRIVATE`, `isPrivate = true`) |
| Initial commit on `main` | `6ce79ff1dea66bb427591c6aa905c34a4f5e6cf4` — 194 files (owner-approved list), author `DevonForlan <172567406+DevonForlan@users.noreply.github.com>` |
| Push | Normal push (`git push -u origin main`), **no force push**; local `main` == `origin/main` |
| Remote | `origin` → `https://github.com/DevonForlan/orbital-edge-poc.git` (HTTPS, credentials from the GitHub CLI keyring) |
| Excluded (not in Git history) | `.claude/`, proposal and meeting decks, third-party programme material (`補充資料/`), `local_reference/`, `local_review/`, runtime databases, secrets, `.venv`/caches, large regenerable `reports/runs/**/records_*.json` (see `docs/GITHUB_SECURITY_REVIEW.md`) |
| GitHub Actions CI on `main` (run 39210651537) | ✔ **success** — Smoke (Python 3.11): **74 passed**, 0 failed; Full suite (Python 3.13): **154 passed**, 0 failed, 0 skipped (JUnit artifacts downloaded and checked); schema-drift check passed |
| Branch protection / rulesets | ✘ **Not available**: the API answers HTTP 403 "Upgrade to GitHub Pro or make this repository public to enable this feature" for both classic branch protection and rulesets (account on GitHub Free; private repository). The repository was **not** made public. Protection of `main` is therefore **procedural** (CONTRIBUTING.md, CLAUDE.md, `docs/COLLABORATION_WORKFLOW.md`): no direct pushes, no force pushes, PR + CI + owner merge |
| Repository settings applied | Squash merge only (merge commits and rebase merges disabled), delete branch on merge, issues enabled, wiki/projects disabled |
| Labels | `status:proposed`, `status:approved`, `status:in-progress`, `status:in-review`, `blocked`, `phase-7`, `scheduler`, `delivery`, `simulation`, `dashboard`, `validation`, `ci`, `process-test` (+ GitHub defaults) |
| Milestone | `Phase 7` |
| Phase 7 issues (all `status:proposed`, not started) | #1 Scheduler v0.2 Candidate Validation · #2 Background Delivery Dispatcher · #3 Retry Recovery & Endpoint Circuit Breaker (depends on #2) · #4 Simulator-to-Webhook End-to-End Integration (depends on #2; after #3; uses #1 if available) · #5 Mission Replay Dashboard (depends on #1, #4) · #6 Technical Validation & TAS Demo Preparation (depends on #1–#5) |
| Collaboration test | Issue #7 (documentation-only) → branch `docs/7-github-collaboration-status` → pull request with this status update; CI on the PR; **left open for ChatGPT review, not merged** |

**Recommended order of Phase 7 work:** #1 and #2 in parallel → #3 → #4 → #5 → #6. Each issue needs the owner's `status:approved` label before implementation.

**Open items:**
- Owner/ChatGPT review and merge decision for the test pull request.
- Branch protection would require GitHub Pro (or moving the repository to an organisation on Team/Enterprise); until then the rule is procedural.
- Legal / IP review of the ownership statement and human review of AI-generated documents remain the owner's responsibility (not assumed complete).
- GitHub Actions minutes on a private Free repository are limited (2,000 min/month per GitHub docs); one CI run took a few minutes.

## Phase 7 — Sprint 1 closeout (2026-10-21)

| Item | State |
|---|---|
| Issue #1 Scheduler v0.2 | ✔ closed (completed) — PR #11 squash-merged as `0e3485b`; no candidate adopted, `orbital_edge` v0.1 remains default/reference |
| Issue #2 Background dispatcher | ✔ closed (completed) — PR #10 squash-merged as `d0dfc76` |
| PR #9 (v0.2 proposal) | closed as superseded by #11 (its file is on `main` unchanged except the reviewed status line) |
| `main` CI after both merges | ✔ success (smoke 3.11 + full 3.13) on `0e3485b` |
| Local full suite on the combined code | 211 passed (154 Phase 1–6 + 13 dispatcher + 44 scheduler) |
| Merge method | Repository allows **squash merges only**; stacked PRs are therefore superseded, not merged |
| Still open | None. PR #8 / Issue #7 (GitHub setup status) squash-merged 2026-10-24 as `426d1c6` |
| Next sprint | Not started. Sprint 2 proposal submitted for review under the decision flow in `docs/COLLABORATION_WORKFLOW.md` §2a; no large work before the owner decides |

### Addendum (updated 2026-10-24) — agent workflow, pilot and infrastructure

| Item | State |
|---|---|
| Agent workflow v1 (PR #14) | ✔ merged (`ebe4e4d`). Local Claude Code worker, `agent:*` labels, fail-closed push guard, dedicated checkout (`docs/AGENT_WORKFLOW.md`) |
| GitHub as shared state (PR #25) | ✔ merged (`1d6bb5f`). Results, blockers and owner decisions live on GitHub (`docs/COLLABORATION_WORKFLOW.md` §6) |
| Worker reliability (Issue #17, PR #21) | ✔ merged (`7088176`). Bounded `gh` retry, comment / PR de-duplication, pending finalisation (no permanent orphan `agent:working`). The control checkout runs this worker |
| Pilot Issue #15 / PR #16 (docs-only) | ✔ merged (`88a17ae`). Implement run and review fix-loop both completed by the worker |
| Scheduled Task launch (Issue #20, PR #22) | ✔ merged (`0d54ae3`). Owner decision **B**: `conhost.exe --headless → powershell.exe`, measured on the owner's machine. The earlier wscript launcher was dropped because the company endpoint protection terminated it. Re-registered from the control checkout: `-Status` reports `MatchesRepository True` |
| CI runner pin (PR #26) | ✔ merged (`b8411a0`). `ubuntu-24.04` (owner decision #23) |
| Worker log retention (Issue #28) | ✔ merged 2026-10-28 (PR #33, `2fdb0c2`). Each cycle deletes `worker-*.log` older than `log_retention_days` (tracked config, default 14), also in dry-run; tooling only (`docs/AGENT_WORKFLOW.md` §9) |
| Sprint 1 closeout docs (PR #13) | ✔ merged (`1e72641`) |
| Sprint 2 design (PR #19) | ✔ merged (`12fa838`) as a design document: `design/11_SPRINT2_READINESS.md`, `reports/ENGINEERING_BASELINE_2026-10-23.md`. This does **not** approve implementation |
| Product work | Not started. Sprint 2 (#3 / #4) waits for the owner's decision on #12 |

## Phase 7 — Sprint 2 Wave 1: Issue #4 slice 4.1 space-hop projection (2026-10-27, PR #36, merged)

Owner decision on #12 (2026-10-27): D1 = C, D2 = A, D3 = A, D4 = A, D5 = A; Sprint 2 Wave 1 approved. New package `bridge/`: pure `project_space_hop(ev, record, epoch)` appends only the simulated space hop `queued → transmitting → delivered` (basis `simulated`) and returns `None` for records that were not downlinked; the simulated webhook hop of `apply_record` is not projected. `check_ground_start_order` refuses a bridged event whose simulated downlink ends after the wall-clock ground start (ordering only, no cross-basis metric, D5 = A). Additive: simulator, `apply_record`, golden outputs, Event Object v0.1.0 and `delivery/` unchanged. Next: slice 4.2 (`enqueue_event`, touches `delivery/service.py`) after 3.2, per the serialisation plan on #23. Values are controlled simulation results, not mission measurements.

## Phase 7 — Issue #1 Scheduler v0.2 evaluation (2026-10-21, PR #11, merged)

27 named v0.2 candidates (`oe_v02_*`, resume preference A, SLA-relative aging B, L2 protection C) implemented with v0.1-identical defaults; two-stage evaluation plus seed extension (7,599 policy runs) per design/10 §6–§7. **Result: no candidate passes the decision rule (guardrails pre-declared in design/10 §7.1; stage-1 tie-break is a documented post-proposal conservative rule); v0.1 remains the default/reference** (v0.1 itself fails the L2-vs-Priority-only guardrail). B25 removes the tight-SLA regression but not the L2 one; C1/C2 remove the L2 regression at an L3/L4 cost; A1/A2 reduce wasted bytes without SLA effect. Phase 5 rows reproduce exactly. Details: `reports/PHASE7_SCHEDULER_V02.md`, `design/10` §11.

## Phase 7 — Issue #2 Background Delivery Dispatcher (2026-10-21, PR #10, merged)

Opt-in background dispatcher (`delivery/dispatcher.py`, disabled by default), startup recovery of `in_flight` deliveries, enqueue wake-up, bounded graceful shutdown, per-priority-level delivery metrics (`delivery-metrics/1.0`, `GET /v0/delivery/metrics`, `cli delivery-metrics`), `cli dispatcher`, dispatcher state in `/health`. Additive only: Phase 6 behaviour unchanged when disabled. 13 new tests (real loopback HTTP, incl. 2 review follow-ups: single backoff after a failed round, isolated enqueue-listener exceptions); full suite 167 passed on the PR branch. Details and limitations: `design/09_DELIVERY_SERVICE.md` §9. Simulator and Phase 5 outputs untouched.

## Phase 7 — Sprint 2: Issue #4 slices 4.3 / 4.4b `e2e-replay` and timeline export (2026-10-28, PR #53, merged `4abee9e`)

`cli e2e-replay` (`bridge/replay.py`): scenario → unchanged simulator → `project_space_hop` → `enqueue_event` → signed webhooks over loopback to a per-run mock receiver → `workflow_entered` → ack → `e2e-timeline/1.0` JSON + CSV (validated before writing) + `e2e-run-manifest/1.0` (repo-relative input hashes, configuration, counts, audit check, output hashes, reproducible `space_section_sha256`) + `summary.md`. Failure injection per recipient, opt-in breaker, `--recover` (outage window, endpoint restore, redrive). `export-schemas` writes both report schemas (and now LF on Windows). Committed evidence in `reports/e2e/`:

| Run | Scenario | Records | Downlinked / not (simulated) | Ground deliveries | Attempts | Breaker deferrals | Redrives | Acks | Audit valid | Space sha256 |
|---|---|---|---|---|---|---|---|---|---|---|
| Happy path | `S01_normal_workload` seed 20261014 | 150 | 150 / 0 | 157 {'delivered': 157} | 157 | 0 | 0 | 150 | True | `ca1f1de27b38` |
| Public FIRMS replay | `S10_public_dataset_replay` seed 20261014 | 7585 | 6846 / 739 | 6846 {'delivered': 6846} | 6846 | 0 | 0 | 6846 | True | `0ef35daec6fe` |
| Failure / recovery (duty 503 always, archive 410, breaker, recover) | `S02_congestion` seed 20261014 | 1500 | 881 / 619 | 982 {'delivered': 982} | 1195 | 199 | 209 | 672 | True | `086b39f73380` |

9 new tests (schema-valid JSON / CSV / manifest, no machine paths or secrets, reproducible space hash, failure injection + breaker + recover, persistent outage without recover, S10 subset, CLI, manifest schema drift). Space values: MEASURED_SIMULATION_RESULT; ground values: LOCAL_MEASUREMENT (loopback); S10 input: PUBLIC_DATA_REPLAY. No cross-basis duration.

## Phase 7 — Sprint 2: Issue #3 slice 3.3 delivery redrive (2026-10-28, PR #52, merged)

Owner decision D3 = A: delivery-level redrive with the same `delivery_id` and frozen payload, idempotent `redrive_id`, and a failed Event Object that is never reopened (no `failed → queued`). `DeliveryService.redrive()`, additive table `delivery_redrives` (persists across restart), `POST /v0/deliveries/{delivery_id}/redrive`, `cli delivery-redrive`, audit `delivery_redrive_requested` / `_enqueued` / `_completed` / `_duplicate`, derived `effective_delivery_status` in the delivery report, metrics `redrives`. Each redrive grants `max_attempts` further attempts; `dead_letter` needs `force_gone`; the breaker still defers a redriven row to an open endpoint. 11 new tests incl. a lost-response case: the receiver had applied the original, the redrive is de-duplicated by `webhook-id` and one workflow item results (receiver-side exactly-once application; not exactly-once transport). Details: `design/09_DELIVERY_SERVICE.md` §11. Local loopback measurements only.

## Phase 7 — Sprint 2: Issue #4 slice 4.2 bridge enqueue (2026-10-28, PR #48, merged)

Additive `DeliveryService.enqueue_event(ev, *, origin)` hands an Event Object whose simulated space hop was projected by `project_space_hop` (#36) to the real loopback ground hop. Accepted only when the core hash verifies, the state is `delivered`, the last three history entries are `queued → transmitting → delivered` with basis `simulated`, `delivery_completion_time` is `simulated`, the channel is `simulated_link` and routing is present; otherwise 422 `bridge_invalid` (audited `bridge_refused`). `check_ground_start_order` refuses a simulated completion after the wall-clock ground start (409 `bridge_ordering`, audited). Re-enqueueing the same core is an idempotent no-op that returns the stored event and never rolls back its ground state (`bridge_duplicate`); a different core under the same id is 409 `bridge_conflict`. Success is audited `event_bridged` (origin, simulated space-hop times with basis, no duration). A bridged `_settle` branch moves `delivered → workflow_entered | failed` on the wall clock, updates only `webhook_attempts` and keeps `channel = simulated_link`; the ingest branch is untouched. 14 new tests incl. a real loopback S01 run (150 events) to `workflow_entered` and ack, background dispatcher with the system clock, 503 / 410 / 400 failure endpoints, retry then success, restart, conflict, tamper and ordering refusals; Event Object v0.1.0 schema-valid and `verify_audit()` valid. No schema, store, API or CLI change; the CLI arrives in 4.3 (`e2e-replay`). Space-hop values are controlled simulation results; ground values are local loopback measurements.

## Phase 7 — Sprint 2: Issue #3 slice 3.2 breaker dispatch integration (2026-10-28, PR #43, merged)

`dispatch_due` asks the breaker before each attempt when `breaker.enabled` is true (off by default; then the path is skipped). Open endpoint → the due row is deferred to `next_probe_at`: no attempt row, no attempt count, no retry budget, no Event Object change; half-open allows exactly one probe; other endpoints continue in priority order. Audit actions `breaker_opened` / `breaker_half_open` / `breaker_closed` / `breaker_deferred`; `delivery-metrics/1.0` gains the additive `breaker_deferrals` count; `GET /v0/delivery/endpoints`, `/health.breaker` and `cli delivery-endpoints` expose the state (no secrets). Local loopback measurements only.

## Phase 7 — Sprint 2 Wave 1: Issue #3 slice 3.1 circuit breaker state (2026-10-27, PR #35, merged)

Owner decision on #12 (2026-10-27): D4 = A, opt-in and SQLite persisted. New `delivery/breaker.py`: pure per-endpoint state machine (closed → open at `failure_threshold` consecutive transient failures; open → half-open after the cool-down with exactly one probe; probe 2xx → closed; probe failure → open with cool-down × factor, capped). `permanent_http` and `gone` are not counted. A refused `allow()` is a deferral, never an attempt. Additive `BreakerConfig` (`DeliveryConfig.breaker`, `enabled = false` by default) and additive SQLite table `endpoint_health` (`CREATE TABLE IF NOT EXISTS`, survives restart). Not wired into dispatch yet: `delivery/service.py` is unchanged, so Phase 6 / #2 behaviour is identical. Next: slice 3.2 (dispatch integration, `/health`, `GET /v0/delivery/endpoints`). No redrive code in this slice.

## Agent tooling — Issue #20 Scheduled-task console flash (2026-10-24, PR #22, merged)

Developer tooling only, not a product change. Owner decision **B** on PR #22: the installer registers `conhost.exe --headless powershell.exe … agent_worker.ps1`, the configuration already measured on the owner's machine (0 visible windows; Windows 11 build 26300).

The earlier wscript launcher revision was dropped: it was terminated by the company endpoint protection (CrowdStrike, Defender EDR Block Mode) when started from `%TEMP%`.

Trigger, principal, time limit and instance policy are unchanged. `LastTaskResult` reflects only the launch; the worker's result is shown by `install_agent_task.ps1 -Status` (`LastWorkerCycle`).

Details, compatibility limits and rollback: `docs/AGENT_WORKFLOW.md` §10a. No product files changed.

## Phase 6 summary (2026-10-16)

**Phase 5 verification before starting:** code hash unchanged since the Phase 5 sweep (`c1089071…`); all Phase 5 reports and machine-readable outputs present; full suite 128/128 passed. No blocking issue found.

**Implemented (all local, loopback-only — no external or real emergency system is contacted):**

| Capability | Where | Status |
|---|---|---|
| Event Delivery Service (outbox per routed recipient, priority-ordered dispatch) | `delivery/service.py`, `delivery/store.py` (SQLite, `:memory:` or file) | ✔ |
| Real webhook sending (CloudEvents structured JSON; Standard-Webhooks-style HMAC signature) | `delivery/service.py`, `delivery/signing.py` | ✔ (interop with other libraries not tested) |
| Retry (exponential backoff, deterministic jitter, Retry-After, attempt cap; 410 → dead letter; 4xx → permanent) | `delivery/service.py` | ✔ |
| Idempotency (deterministic `delivery_id` = `webhook-id`, frozen payload, idempotent enqueue, receiver de-dup, idempotent ack via `ack_id` / `Idempotency-Key`) | service, mock receiver, API | ✔ |
| Event lifecycle driven by delivery outcomes (queued → transmitting → delivered → workflow_entered → acknowledged / failed) | existing v0.1 state machine; schema unchanged | ✔ |
| Delivery audit trail (per-attempt records + hash-chained audit log with verification) | `delivery/store.py`, `GET /v0/events/{id}/audit`, `GET /v0/audit/verify` | ✔ |
| Workflow acknowledgment (routed recipients only, after workflow entry, idempotent) | `POST /v0/events/{id}/ack` | ✔ |
| Local mock receiver (signature check, de-dup, scripted 5xx/429/410/400/slow) | `delivery/mock_receiver.py`, `cli mock-receiver` | ✔ |
| Loopback-only safety guard on endpoint URLs; secrets only from env / runtime, never serialized | `delivery/config.py` | ✔ |
| Demo on real public data (59 NASA FIRMS rows → local receiver, 3 scripted 503 retried, all acknowledged, audit chain valid) | `cli delivery-demo` → `reports/phase6/delivery_demo.json` | ✔ |

**Phase 5 reproduction with Phase 6 code:** the full Phase 5 sweep was re-run with the Phase 6 code (package hash `5d564060…`, which differs only because new non-simulator modules were added): `results_long.csv` and `paired_comparisons.csv` are **byte-identical** to the Phase 5 outputs; all 1,696 invariant checks, unit checks and 184 replay checks passed. The official `reports/phase5/` files (hash `c1089071…`) were left unchanged.

**Compatibility:** Event Object schema `0.1.0` unchanged (schema drift test passes; delivered/acknowledged objects validate against the committed JSON Schema). Simulator and experiment modules unchanged; golden regression tests for S01/S02 (all 8 policies) pass. With no endpoints configured the API behaves as in v0.1 (all pre-existing API tests pass unchanged).

**Tests:** 154 passed, 0 failed (128 pre-existing + 26 new in `tests/test_delivery.py`), 1 Starlette deprecation warning. New tests run real HTTP against a uvicorn mock receiver on 127.0.0.1 and cover signing, loopback guard, happy path, retry/backoff, identical payload across retries, attempt exhaustion, permanent 4xx, 410 dead letter, timeout, connection error, Retry-After, priority-ordered dispatch, idempotent enqueue/duplicate ingest, receiver de-dup after a lost response, multi-recipient lifecycle + schema validation, unroutable recipient, ack rules/idempotency, audit tamper/deletion detection, file persistence, API end-to-end, example config, demo. (The last full run took 25 min because an unrelated CPU-heavy job from another project was running concurrently; without it the suite takes ≈4–5 min.)

**Known Phase 6 limitations:** no background dispatcher (dispatch is triggered via API/CLI); single process; no API auth/TLS; no dead-letter redrive or circuit breaker yet; audit tail truncation needs an external head-hash anchor; delivery timings are local wall-clock demo values, not performance evidence.

**Not done in Phase 6 (carried to Phase 7):** Orbital Edge v0.2 policy candidates from the Phase 5 findings.

## Phase 5 summary (2026-10-14)

All results below are MEASURED_SIMULATION_RESULTs under CONTROLLED_ASSUMPTIONs — not mission performance, not TAS-validated, and not a comparison with any TAS system. Details: `reports/PHASE5_VALIDATION_REPORT.md`, `PHASE5_SENSITIVITY_ANALYSIS.md`, `PHASE5_SCHEDULER_COMPARISON.md`, `PHASE5_LIMITATIONS.md`.

**Experiments:** 21 sweep cells (center + 12 one-factor variations + 8 interactions) × 10 paired seeds = 210 workloads, plus 2 anchors (S02 original, S10 public FIRMS replay) = 212 workloads × 8 policies = **1,696 policy runs**; plus the 12 regenerated Level 1 scenario runs (S01–S10 + 2 EDF ablations). Credibility: invariants 1,696/1,696, unit checks all passed, 184/184 deterministic replays identical, byte-identical repeated sweeps (test), config hash `0102d9c0…`, code hash `c1089071…`.

**Tests:** 128 passed, 0 failed (108 pre-existing — no regression — + 20 new in `tests/test_phase5.py`), 1 Starlette deprecation warning.

**Reproduction:** S02 Phase 4 values reproduced exactly (critical p95 wait FIFO 106,065 s / Priority-only 4,918 s / Orbital Edge 4,939 s; overall SLA 13.5% → 38.6%).

**Core results:**

| Question | Answer (evidence in the validation report) |
|---|---|
| Why is Orbital Edge's overall SLA higher? | Under overload (offered load > 1.2, 11 cells) mainly **feasibility-aware selection** (median +40.8 pp overall SLA vs the variant without it), then aging (+9.0 pp) and deadline order (+8.4 pp). It redistributes fixed capacity: it stops spending capacity on deadlines already lost. Below saturation all policies tie. |
| Who pays? | **L2** (worse than Priority-only in 6 of 21 cells: low capacity, overload, severe overload, overload × critical-heavy / irregular / interrupted). In S02, L2 met deadlines fall from 138 to 64 while L3 (+253) and L4 (+198) gain. |
| Are critical events sacrificed? | No cell is classified worse for critical p95 wait or L1 SLA vs Priority-only; 5 cells show small median increases in critical p95 wait (largest +97 s), inside the tie tolerance. |
| Priority-only + EDF? | Identical to Priority-only in 212/212 workloads (deadlines are level-constant offsets, so EDF inside a level = FIFO). It does not reproduce Orbital Edge. |
| Stable across load? | Ties at offered load 0.3–1.0; better overall/macro SLA at 1.5 and 3.0 but with worse L2 at both. |
| Where is Orbital Edge worse? | **Tight SLA (×0.5):** overall SLA −5.2 pp and L3 −13.5 pp vs Priority-only — caused by aging (without aging it equals Priority-only), because the aging step is not scaled with SLA targets. **Overload × low-priority-heavy:** L3 worse. **Severe overload:** much higher wasted bytes (partial messages abandoned). |
| Critical SLA in general | Bounded by contact gaps, not by schedulers: at the center point only 5 of 24 critical events have a feasible deadline, and all policies meet 100% of those. |

**Hypotheses not supported:** "Orbital Edge improves every class" (L2 pays under overload); "Orbital Edge is never worse than strict priority" (tight-SLA cell); "Priority-only + EDF approximates Orbital Edge" (it is identical to Priority-only); "the overall SLA gain reflects the deadline-ordering mechanism" (feasibility demotion dominates under overload); "Orbital Edge delivers at least as many events" (it delivers slightly fewer in severe overload because of abandoned partial transmissions).

**Fixed / added this round:** P5-01 censored queue-wait lower bound; P5-02 level-macro SLA; P5-03 feasible-only SLA (`SimEvent.sla_feasible`); P5-04 late vs undelivered misses; P5-05 wasted bytes; P5-07 irregular contact plans + SLA scaling; ablation switches; golden regression tests (`tests/golden`, `tools/update_golden.py`); sweep runner (`experiments/sweep.py`, `cli sweep`); report generator (`tools/phase5_reports.py`); data dictionary (`reports/phase5/DATA_DICTIONARY.md`). Phase 4 run reports regenerated with the new code hash (results unchanged).

**Open (Phase 5):** P5-06 Orbital Edge abandons partially sent messages (policy weakness, not changed); aging not scaled with SLA targets; aging strength and drop mode not swept; level-constant deadlines make deadline ordering inside a level degenerate; 10 seeds without confidence intervals; no TAS parameters (TAS_INPUT_REQUIRED).

**Phase 6 recommendation:** see `design/08_IMPLEMENTATION_ROADMAP.md` (Phase 6 table): Orbital Edge v0.2 candidates (resume preference, SLA-relative aging, L2 protection) evaluated with the same sweep against v0.1; aging/drop-mode sweeps; per-event deadlines; more seeds; dashboard only afterwards, reading `reports/phase5/` (schema `phase5-results/1.0`).

## 2. Files created in Phase 1–4

* **Research:** `research/01_DOMAIN_RESEARCH.md`, `02_PUBLIC_DATASET_CATALOG.md`, `03_EXISTING_SOLUTIONS_COMPARISON.md`, `04_SOURCE_REGISTER.md`, `05_RESEARCH_FINDINGS_AND_GAPS.md`
* **Spec:** `spec/01_POC_SPECIFICATION_V0.2.md`, `02_EXPERIMENT_VALIDATION_MATRIX.md`, `03_EVENT_OBJECT_CONTRACT.md`, `04_BASELINE_DEFINITION.md`, `05_METRICS_DEFINITION.md`, `06_ACCEPTANCE_CRITERIA.md`, `07_OPEN_QUESTIONS_AND_DECISIONS.md`
* **Design:** `design/01_TECHNICAL_ARCHITECTURE.md` … `08_IMPLEMENTATION_ROADMAP.md`
* **Code:** `poc/src/orbital_edge/` (events, policies, simulator, experiments, ingest, api, cli — 26 Python files incl. package `__init__`s), `poc/tools/` (2 scripts), `poc/tests/` (8 files)
* **Config/data:** `poc/policies/wildfire_priority_v0.1.0.json`; `poc/scenarios/S01…S10.json`; `poc/scenarios/mission_profiles/L2_sentinel2.json, L2_phisat2.json, L3_tas_template.json`; `poc/schemas/*.v0.1.0.schema.json` (5); `poc/datasets/public/firms_noaa20_viirs_nrt_global_24h/` (raw snapshot + 2 subsets + 3 provenance sidecars)
* **Reports (generated):** `reports/runs/<scenario>/<run_id>/` (12 runs), `reports/RESULTS_SUMMARY.md`
* **Docs:** `README.md`, `poc/README.md`, `poc/frontend/README.md`, `poc/datasets/synthetic/README.md`, this file
* **Unchanged:** all pre-existing `.pptx`, `.docx`, `.jpg`, renders and `補充資料/` (modification times verified)

## 3. Tests

Latest full run (2026-10-14, Windows 11, Python 3.13.16, venv): **108 passed, 0 failed, 1 warning** in 128.7 s.
Warning: Starlette `StarletteDeprecationWarning` (TestClient with `httpx`; suggests `httpx2`) — no functional impact (Q-10).

| Area | File | Tests |
|---|---|---|
| Event Object contract | `test_event_object.py` | 17 |
| Priority / SLA rules | `test_priority_policy.py` | 19 (parametrized) |
| Scheduling policies + lifecycle | `test_scheduling_policies.py` | 12 |
| Simulator engine | `test_simulator_engine.py` | 16 |
| Experiments: fairness, invariants, reproducibility, profiles | `test_experiments.py` | 20 (parametrized) |
| Public data (FIRMS snapshot) | `test_public_data.py` | 10 (parametrized) |
| JSON Schema drift + API contract | `test_schemas_and_api.py` | 14 (parametrized) |

All 10 scenarios + 2 EDF ablation runs: every invariant passed for every policy; repeat runs identical; lifecycle and provenance completeness 1.0. S08 rejected exactly the 3 degraded records with the expected reason codes; S10 ingested 7,585 real FIRMS rows with 0 adapter errors.

## 4. Key simulated results (Level 1, controlled parameters — not mission evidence)

Generated values from `reports/RESULTS_SUMMARY.md`; run IDs given for traceability.

| Observation | Evidence |
|---|---|
| Under congestion, Orbital Edge v0.1 keeps critical-event p95 queue wait at the strict-priority level (4,939 s vs 4,918 s; FIFO 106,065 s) | S02 `run-688e80870708` |
| Under congestion, Orbital Edge raises the overall SLA-met rate (0.386 vs 0.135 strict priority, 0.078 FIFO) and avoids complete starvation of the lowest level (209 delivered vs 0) — **but** lowers level-2 SLA-met (0.34 vs 0.73 strict priority) | S02 |
| In S04 (SLA conflict) Orbital Edge meets more level-1 deadlines (0.285 vs 0.011) while levels 2–3 meet **none** (FIFO meets a few) | S04 `run-5890b0bb17fa` |
| In S06 Orbital Edge reduces never-transmitted lowest-level events vs strict priority (59 vs 145) but **not** to FIFO's level (37) | S06 `run-356dfb6bafc8` |
| Late critical events (S03) wait 0–720 s under Orbital Edge, 102–822 s under strict priority, 80,248–115,263 s under FIFO | S03 `run-bf2563266721` |
| Orbital Edge delivered slightly fewer events in overload (881 vs 888) at equal link utilization. Likely cause (ENGINEERING_INFERENCE, not yet verified): more bytes left in partially sent messages at the horizon | S02, S06, S09 |
| Critical SLA (900 s) is infeasible for many events under every policy because of contact gaps (S02: 110 events infeasible by contact plan alone) | manifests |
| EDF alone performs poorly under overload (S02 critical p95 wait 90,724 s), consistent with the overload "domino effect" (B-30) | S02 ablation `run-ee35b6dfd26d` |
| A v0.1 Event Object is ≈4.1–4.7 KB in canonical JSON | records |

Interpretation limits: the gains depend on controlled SLA targets, `deliver_late` mode and a synthetic arrival mix; no sensitivity analysis yet; a single contact plan shape; nothing here describes a real mission.

## 5. Confirmed technical decisions
See `spec/07_OPEN_QUESTIONS_AND_DECISIONS.md` (D-01…D-19). Highlights: wildfire use case kept; post-detection positioning kept without novelty claims; confidence kept in source scheme; eight timestamps with basis; uuid5 IDs; own deterministic engine (no SimPy); common random numbers; Orbital Edge v0.1 = aging (floor 2) + unmeetable demotion + EDF within level; EDF ablation only; no database; JSON configs; no frontend code; pinned NOAA-20 FIRMS snapshot; run ID includes code hash.

Defects found and fixed this round: BUG-01 (aging demoted critical events), BUG-02 (FIRMS confidence words / missing instrument column), BUG-03 (S08 test design), BUG-04 (API 500 on invalid ack), BUG-05 (run ID ignored code changes).

## 6. Unresolved issues

| ID | Issue |
|---|---|
| Q-01 | Original v0.1 spec / context file not located |
| Q-02…Q-04 | No Level 3 parameters; TAS current delivery policy unknown; PhiFireAI output format unknown |
| Q-05 | No event-size budget; v0.1 objects are verbose |
| Q-09 | FIRMS API/archive confidence encoding not verified (needs MAP_KEY) |
| Q-10 | Starlette TestClient deprecation warning |
| Q-11 | Cross-platform byte-identity not tested |
| — | Several research items UNVERIFIED (see `research/05` §3.2) |
| — | Level 2 profiles cannot be run (required parameters not public) |

## 7. Next phase (Phase 4 recommendation, see `design/08`; status 2026-10-28)
1. Load-sweep / sensitivity runner (offered load, SLA targets, aging parameters, window duty cycle). — **done** (Phase 5).
2. Per-level time series + queue snapshots; S03 per-injection report already generated. — open.
3. Fit-check partial mode; SABR overhead rule as an option. — open.
4. Real webhook sender (CloudEvents structured + Standard Webhooks signatures) with a local receiver. — **done** (Phase 6, loopback only).
5. Minimal dashboard (Mission Replay, Baseline Comparison). — **done** (PR #46; Event Queue / Event Detail PR #49).
6. Second public source and duplicate/supersede logic. — open.
7. With TAS input: Level 3 profile → runnable scenario; TAS current delivery policy as a baseline. — open; needs external inputs T-01 … T-12 (`validation/TAS_INPUT_REQUIREMENTS.md`).

Current next steps: "What remains" in the "Current state" section at the top. New work only after an owner decision (`docs/COLLABORATION_WORKFLOW.md` §2a).

## 8. Known limitations
Phase 4 list, kept for history; the UI, persistence and API items below were later addressed in part (dashboard, SQLite delivery store). Current full list: `validation/LIMITATIONS_REGISTER.md`.

* All timing is simulated; availability = observation + a controlled constant (0 s in S10), not onboard availability.
* Single link, constant-rate non-overlapping windows; no link physics; no protocol model.
* Controlled SLA targets and priority thresholds; illustrative watch zones (Italy) — S10 (Australia) therefore has no level-1 events.
* Queue entry = availability (no ingest latency); replay lifecycle records first transmission and counters only.
* Orbital Edge "unmeetable" check uses the current window rate (heuristic with heterogeneous rates).
* API: in-memory, single process, no authentication — localhost only.
* No UI; no persistence; no multi-source fusion; no compact encoding.
* Research is AI-assisted with some UNVERIFIED items; all content requires human review.

## 9. How to reproduce
```powershell
cd poc
.\.venv\Scripts\python -m pytest -q
.\.venv\Scripts\python -m orbital_edge.cli run-all
.\.venv\Scripts\python -m orbital_edge.cli run S02_congestion --policies fifo,priority_only,orbital_edge,edf
.\.venv\Scripts\python -m orbital_edge.cli run S06_low_priority_starvation --policies fifo,priority_only,orbital_edge,edf
.\.venv\Scripts\python tools\summarize_runs.py
.\.venv\Scripts\python -m orbital_edge.cli delivery-demo --out $env:TEMP\delivery_demo.json
.\.venv\Scripts\python -m orbital_edge.cli e2e-replay S01 S10
.\.venv\Scripts\python -m orbital_edge.cli e2e-replay S02 --out ..\reports\e2e\failure_recovery --behavior workflow:duty-officer-alerts=always:503 --behavior workflow:batch-archive=gone --breaker --recover
.\.venv\Scripts\python -m orbital_edge.dashboard --timeline ..\reports\e2e\S01\timeline.json
```
Same code + same scenario → same `run_id` and byte-identical outputs. For `e2e-replay`, only the simulated part is byte-reproducible (`space_section_sha256`); ground values are fresh local loopback measurements. Full guide: `poc/README.md`.
