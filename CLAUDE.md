# CLAUDE.md — Orbital Edge PoC

Guidance for Claude Code working in this repository. Read `DEVELOPMENT_STATUS.md` first; it is the status hub.

## Product position

Orbital Edge as a Service is a **post-detection service / orchestration layer**:
`Detection Result → Event Object → Priority / SLA → Delivery Orchestration → API / Dashboard → Operational Action`.
It does **not** build detection AI, onboard software, ground stations or protocols. Stage: concept / pre-validation. It is an independent personal project of the project owner (no employer or other organisation involved). There is no TAS collaboration, no organisational resource commitment, no customer validation, no TAS mission data, no flight readiness. Prioritized event delivery already exists elsewhere (e.g. OroraTech for wildfire) — never claim novelty for it.

## Status (Phases 1–6)

| Phase | Content | Where |
|---|---|---|
| 1 Research | Domain research, datasets, sources (A–E, P ids) | `research/` |
| 2 Specification | PoC spec v0.2, experiment matrix, Event Object contract v0.1, baselines, metrics, acceptance | `spec/` |
| 3 Design | Architecture, components, data model, API, simulator, UI wireframes, tests, roadmap, delivery service | `design/01–09` |
| 4 Foundation | Python package, deterministic simulator, scenarios S01–S10, FIRMS snapshot | `poc/` |
| 5 Validation | Sensitivity sweep (21 cells × 10 seeds × 8 policies), ablations | `reports/PHASE5_*.md`, `reports/phase5/` |
| 6 Delivery | Event Delivery Service: signed webhooks to loopback endpoints, retry, idempotency, audit chain, ack | `poc/src/orbital_edge/delivery/`, `design/09_DELIVERY_SERVICE.md` |

Phase 7 Sprint 1 (2026-10-21): Issue #1 Scheduler v0.2 evaluation (no candidate adopted; v0.1 stays default) and Issue #2 background dispatcher are merged — see `DEVELOPMENT_STATUS.md`.

Next work: only after an owner decision under the sprint-planning flow in `docs/COLLABORATION_WORKFLOW.md` §2a (proposal → review → owner decision → implementation).

## Key specifications

* Event Object contract: `spec/03_EVENT_OBJECT_CONTRACT.md`; code `poc/src/orbital_edge/events/model.py`; schema `poc/schemas/event_object.v0.1.0.schema.json`
* Metrics (formulas, populations, censoring): `spec/05_METRICS_DEFINITION.md`
* Baselines and fairness rules: `spec/04_BASELINE_DEFINITION.md`
* Decisions / defects log: `spec/07_OPEN_QUESTIONS_AND_DECISIONS.md`
* Delivery semantics: `design/09_DELIVERY_SERVICE.md`

## Running

```bash
cd poc
python -m venv .venv && .venv/Scripts/python -m pip install -e ".[dev]" -c requirements-lock.txt   # Windows
python -m pytest -q                         # full suite, offline, ~5 min
python -m orbital_edge.cli run-all          # Level 1 scenarios -> ../reports/runs
python -m orbital_edge.cli sweep            # Phase 5 sweep -> ../reports/phase5 (~10 min)
python -m orbital_edge.cli delivery-demo    # local webhook demo
python -m orbital_edge.cli export-schemas   # after any model change
```

## Non-negotiable constraints

1. **Never fabricate TAS or mission performance.** Simulation parameters are CONTROLLED_ASSUMPTIONs; results are MEASURED_SIMULATION_RESULTs of a controlled simulation — never present them as real satellite measurements or TAS-validated results. Unknown mission parameters stay `null` / TAS_INPUT_REQUIRED.
2. **Fair comparisons:** every policy in a (scenario, seed) shares the identical workload, contact plan, payload sizes, failures and seed (fingerprint enforced). Do not give Orbital Edge smaller payloads, extra capacity or different inputs.
3. **No hard-coded results.** Reports are generated from runs (`tools/summarize_runs.py`, `tools/phase5_reports.py`); never edit result files by hand.
4. **Event Object schema v0.1.0 stays compatible** unless an approved issue says otherwise; re-export schemas when models change.
5. **Confidence stays in the source's scheme** (VIIRS categorical, MODIS 0–100); priority ≠ confidence.
6. **Timestamps carry a basis** (`source` / `wall_clock` / `simulated`); never treat observation time as availability time.
7. **Simulator determinism:** integer-ms clock, no wall clock, no global RNG; invariants and golden snapshots must stay green. Changing `tests/golden/` requires an intentional, documented reason (`tools/update_golden.py`).
8. **Delivery is loopback-only.** Never configure or call real external / emergency-response endpoints; never commit secrets (use `OE_WHSEC_*` env vars).
9. Public data only from hash-verified snapshots with provenance sidecars; never modify raw files.

## Workflow rules

* Work only on **approved GitHub Issues** (`status:approved`). One issue → one feature branch `<type>/<issue>-<slug>` → one PR to `main` with `Closes #<n>`.
* **Never push to `main`, never force push, never rewrite history, never change repository visibility.** Merging is the owner's decision; merge only when the owner explicitly authorises a specific PR (squash merges only in this repository).
* Do not start a new sprint or large feature without a recorded owner decision (`docs/COLLABORATION_WORKFLOW.md` §2a).
* Run `pytest` before pushing; report exactly what ran and its result. Do not claim tests passed that were not run.
* Update `DEVELOPMENT_STATUS.md` and the affected spec/design docs in the same PR.
* Documents are written in English; replies to the project owner may be in Traditional Chinese.
* Do not add business documents (`*.pptx`, `*.docx`, `*.pdf`) or `.claude/` content to Git (see `docs/GITHUB_SECURITY_REVIEW.md`).
* When started by the agent worker (`tools/agent_worker.ps1`, see `docs/AGENT_WORKFLOW.md`): follow `tools/prompts/agent_task.md`, never change labels, never merge, and finish with the `agent-result` block.
* **GitHub is the shared state** (`docs/COLLABORATION_WORKFLOW.md` §6). Write every result, review handoff, blocker and local-only evidence (redacted) to the relevant Issue or PR. Post owner decisions in the fixed "Owner Decision Required" format and add the `owner:decision` label. Do not continue dependent work until GitHub records the "Owner Decision" result. Never leave project state only in the session, memory or local logs.
* **Session handoff** (`docs/COLLABORATION_WORKFLOW.md` §6 rule 7): end every interactive session round by posting the final response to Issue #39 with `python tools/post_session_handoff.py --file <handoff.md>` (it refuses secrets, credentials and local user paths), then give the same text in the terminal.
