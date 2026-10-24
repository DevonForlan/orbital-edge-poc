# Engineering Baseline and Next Execution Queue — 2026-10-23

> Snapshot of the verifiable state of `main` @ `ebe4e4d` (PR #14 merged), plus the open work around it. AI-assisted; requires
> human review. It reinterprets **no** experiment result: all scheduler and simulation numbers below are quoted from the
> committed reports and are MEASURED_SIMULATION_RESULT under CONTROLLED_ASSUMPTION.

## 1. Regression baseline (`main` @ `ebe4e4d`)

| Check | Result | Evidence |
|---|---|---|
| Product test suite (`cd poc && python -m pytest -q`) | **211 passed, 0 failed** | local (Windows, Python 3.13): run on the merged code 2026-10-21 and on the pilot PR #16 branch 2026-10-23 (identical product code) |
| GitHub CI on `main` | **success**: "CI" (smoke 3.11 + full 3.13 + schema drift) and "Agent workflow tooling" | run on `ebe4e4d`, 2026-10-22 |
| Agent workflow synthetic tests | **39 passed, 0 failed** on `main` (Windows PowerShell 5.1, local and CI) | `tools/tests/Test-AgentWorker.ps1` |
| Schema drift | none (exported schemas == models) | CI step |
| Phase 5 reproducibility | baseline / v0.1 rows reproduce `reports/phase5` exactly (1,005 + 1,060 rows, 0 missing, 0 mismatches) | `reports/PHASE7_SCHEDULER_V02.md` §8 |

## 2. Component versions

| Component | Version / state |
|---|---|
| Package `orbital_edge` | `0.1.0` |
| Event Object contract | **v0.1.0** (`schemas/event_object.v0.1.0.schema.json`); lifecycle `spec/03` (terminal: acknowledged, rejected, failed, expired, undelivered_at_horizon) |
| Other schemas | detection_input, mission_profile, priority_policy, scenario: all v0.1.0 (scenario `policies` enum extended additively in #11) |
| Scheduler default / reference | **`orbital_edge` v0.1.0** (unchanged) |
| Scheduler v0.2 | 27 candidates `oe_v02_*` (`0.2.0-candidate`), evaluation only. **7,599 policy runs; no candidate passed all guardrails; v0.1 remains default/reference** (`reports/PHASE7_SCHEDULER_V02.md`, `design/10` §11) |
| Delivery service | Phase 6: signed CloudEvents webhooks (loopback only), retry with backoff, idempotent `delivery_id` = `webhook-id`, hash-chained audit, ack API. #2: **opt-in background dispatcher**, `in_flight` recovery, bounded shutdown, per-level metrics `delivery-metrics/1.0` |
| Agent workflow | v1 (#14): one-cycle worker, `agent:*` labels, Claude headless `dontAsk` with mandatory deny rules, fail-closed push guard, dedicated checkout, tracked config locked `dry_run: true`, local override |

## 3. Operations (local)

| Item | State |
|---|---|
| Scheduled Task `OrbitalEdgeAgentWorker` | Registered 2026-10-23.<br>• Trigger: every 1 min, indefinitely, from 18:17:45 +08:00.<br>• Account: current user, InteractiveToken (runs while logged on, including when locked; no stored password).<br>• Working directory: control checkout `tools/`.<br>• `IgnoreNew`, time limit 90 min, `StartWhenAvailable`.<br>• Power and lid settings unchanged. |
| Reboot behaviour | The time trigger persists. After a reboot the task resumes once the user logs on (InteractiveToken). It does not run before log-on, and not while Windows sleeps or hibernates. |
| Checkouts | **Control checkout** (runs the worker; stays on `main`, never used for development).<br>**Dedicated checkout** `C:\oe-agent\orbital-edge-poc` (Claude works here).<br>Development happens in separate worktrees (`C:\oe-dev\…`), so the scheduler never executes unreviewed worker code. |
| Local override | `tools/agent_worker_config.local.json`: git-ignored, `dedicated_checkout: true`, absolute `project_root`, `dry_run: false`, budget $5 / run, timeout 60 min; no credentials |
| Run statistics (2026-10-22 → 23, 75 logged runs) | **69 `no_task`, all with 0 GitHub mutations.** The other 6 runs:<br>• 2 `review`: the pilot implement and fix runs;<br>• 1 `unexpected_error`: DNS outage in pilot run 1, nothing pushed;<br>• 1 `exit:3`: transient `gh auth status` failure, fail-closed, no side effects;<br>• 1 `dry_run`;<br>• 1 dry-run cut short by the operator, whose lock was later recovered as stale. |
| Pilot evidence | #15 / #16:<br>• implement run → PR #16 (`agent:review`);<br>• **scheduled** fix run `agent:changes-requested → agent:working → agent:review`, commit `c0b518f`, guarded fast-forward push, 211 tests, CI green;<br>• negative test #18: `agent:ready` without `status:approved` was ignored by the scheduler (`not_approved` → `no_task`, no side effects). |
| Claude cost (pilot) | about $0.40 per run (3 real runs) |

## 4. Open gaps

### Product
| Gap | Tracked | Blocked by |
|---|---|---|
| Dead-letter / failed redrive; endpoint circuit breaker | #3 | owner decision on #12 (D-R1..R3 in `design/11`) |
| Simulator → webhook end-to-end timeline | #4 | owner decision on #12 (D-E1 in `design/11`) |
| Mission Replay Dashboard | #5 | #4 export contract |
| Technical validation / TAS demo package | #6 | #3, #4, #5; owner review before any external use |
| Scheduler v0.2 follow-ups (R2 guardrail, B25 exception, A1 efficiency) | #1 (closed) / `design/10` §11 | owner decisions |
| Multi-process delivery leasing | design/09 §9.5 limitation | no requirement yet |
| Level 3 (mission) parameters | spec/04 | TAS_INPUT_REQUIRED |

### Workflow
| Gap | Tracked | State |
|---|---|---|
| Transient `gh` failures leave orphan `agent:working`; transient `gh auth status` stops a cycle | #17 | PR in review (bounded retry, comment/PR de-duplication, pending finalisation) |
| Fix run keeps a stale `agent:review` next to `agent:working` while running (cosmetic) | — | candidate for a small follow-up |
| `cd … &&` Bash commands denied to Claude (costs turns, harmless) | — | candidate: allow-list `Bash(cd *)` (needs a security review, because chained commands are evaluated per sub-command) |
| Claude cannot see CI for its own push within a run | AGENT_WORKFLOW §12 | by design (the worker pushes after Claude) |
| Worker host is a company-domain laptop; sleep stops the scheduler | — | owner decision (host) |

## 5. Unresolved owner decisions
1. **#12 Sprint 2 scope** (Option C recommended), with `design/11`:
   - D-R1: Event Object state after a redrive; A recommended = no contract change.
   - D-R2: breaker default; A = opt-in.
   - D-R3: breaker persistence; A = SQLite.
   - D-E1: cross-basis timestamp ordering for bridged events; A = constrain the bridge.
2. **Scheduler v0.2 follow-ups** (design/10 §11): R2 guardrail, B25 trade-off exception, A1 efficiency-only adoption.
3. **Merges:** PR #16 (pilot), #13 (Sprint 1 closeout + addendum), #8 (GitHub setup status), #17's PR (worker reliability), this baseline / design PR.
4. **Worker host:** the scheduler currently runs on a company-domain laptop (`WEBCOMM\…`). Decide whether that is acceptable or whether to move it.
5. **Merge method:** squash only (stacked PRs become "superseded"), or allow merge commits.
6. **CI runner pinning:** `ubuntu-latest` moved to Ubuntu 26 from 2026-10-19; the agent workflow job is pinned to `windows-2025`.

## 6. Next execution queue

### 6.1 Can execute autonomously (engineering, tests, docs, non-breaking reliability)
| # | Issue / work | Objective | Dependency | Risk | Scope | Tests | Parallel? | Order |
|---|---|---|---|---|---|---|---|---|
| A1 | Fix-run label hygiene | On fix start also remove a stale `agent:review` | #17 PR merged (same file) | low | XS (worker + 1 test) | synthetic | after #17 | 1 |
| A2 | Worker log retention | Rotate / prune `.agent/logs` and `.agent/runs` older than N days (about 1,440 logs per day today) | #17 merged | low | S | synthetic | after A1 (same file) | 2 |
| A3 | Pilot close-out doc | After the owner merges #16: tick the §11.1 checklist with evidence links | #16 merged | low | XS docs | — | yes | 3 |
| A4 | CI hardening | Pin `ubuntu-latest` → `ubuntu-24.04` in `ci.yml` (owner decision 6) | decision 6 | low | XS | CI | yes | 4 |
| A5 | #4 slice 4.1 | `project_space_hop` (pure function, no service change) | **#12 decision** | low | S | unit + golden unchanged | yes | 5 |
| A6 | #3 slices 3.1–3.2 | Breaker state machine + dispatch deferral (opt-in) | **#12 decision**, D-R2, D-R3 | medium | M | unit + loopback | with A5, not with 4.2 | 6 |

### 6.2 Requires ChatGPT review
| Item | Why | Order |
|---|---|---|
| `design/11` (#3/#4 readiness) | architecture and contract boundaries, failure semantics | 1 |
| #17 PR (worker reliability) | security-relevant workflow code (retry/dedup must not weaken fail-closed) | 2 |
| Allow-list `Bash(cd *)` for Claude | permission-surface change | 3 (only if wanted) |
| #4 slices 4.2–4.4 and #3 slice 3.3 PRs | service changes, lifecycle mapping | after implementation |

### 6.3 Requires owner decision
| Item | Options | Recommended |
|---|---|---|
| #12 Sprint 2 scope | A / B / C | C |
| D-R1 redrive vs Event Object | A delivery-level / B reopen `failed` | A |
| D-R2 breaker default | A off / B on | A |
| D-R3 breaker persistence | A SQLite / B memory | A |
| D-E1 cross-basis ordering | A constrain bridge / B validator change / C ground times off the Event Object | A |
| Scheduler v0.2 follow-ups | per design/10 §11 | keep v0.1 default |
| Merges | #16, #13, #8, #17-PR, this PR | — |
| Worker host | keep / move | owner |

**Recommended next autonomous batch**, once the owner has merged #17's PR:
1. A1 (label hygiene).
2. A2 (log retention).
3. After the #12 decision, in parallel: A5 (#4 slice 4.1) and A6 (#3 slices 3.1–3.2), serialised before any `delivery/service.py` change.
