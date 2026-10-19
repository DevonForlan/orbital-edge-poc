# Orbital Edge as a Service — PoC Workspace

Workspace for the **Orbital Edge as a Service** concept — an independent personal project of Devon Tseng (Devonian Signal) — and its technical pre-validation for discussion in the Thales Alenia Space / Space Business Catalyst context. No employer or other organisation is involved in or has provided resources, code or internal data to this project.

> **Status:** Concept / pre-validation. No formal TAS collaboration, no organisational involvement or resource commitment (independent personal project), no customer validation, no onboard implementation, no TAS mission data, no flight readiness, no demonstrated real-satellite performance advantage. All research, specification and code in this folder were prepared with AI assistance and **must be reviewed by a person before use or external sharing** (applicable AI usage policy).

## Contents

| Folder / file | What it is |
|---|---|
| Proposal documents, meeting decks and third-party programme material | Kept locally by the project owner; **not included in this repository** (see `docs/GITHUB_SECURITY_REVIEW.md`) |
| `research/` | Phase 1 — domain research, public dataset catalog, existing-solutions comparison, source register, findings & gaps |
| `spec/` | Phase 2 — PoC Specification v0.2, experiment matrix, Event Object contract, baselines, metrics, acceptance criteria, decisions |
| `design/` | Phase 3 — architecture, components, data model, API, simulator, UI wireframes, test strategy, roadmap |
| `poc/` | Phase 4 — PoC Foundation (Python package, configs, schemas, public-data snapshot, tests). Start with `poc/README.md` |
| `reports/` | Generated run outputs (`runs/`) and `RESULTS_SUMMARY.md` (simulated, controlled-parameter results) |
| `docs/`, `CONTRIBUTING.md`, `CLAUDE.md`, `.github/` | Collaboration workflow, security review, contribution rules, CI and templates |
| `DEVELOPMENT_STATUS.md` | Phase status, files, tests, decisions, open issues, next steps, limitations |

## Quick start (Windows)

```powershell
cd poc
python -m venv .venv
.\.venv\Scripts\python -m pip install -e ".[dev]"
.\.venv\Scripts\python -m pytest -q
.\.venv\Scripts\python -m orbital_edge.cli run-all
```

## Reading order for reviewers
1. `research/05_RESEARCH_FINDINGS_AND_GAPS.md` — what the evidence says (including what already exists elsewhere)
2. `spec/01_POC_SPECIFICATION_V0.2.md` — what the PoC tests and what it must not claim
3. `spec/02_EXPERIMENT_VALIDATION_MATRIX.md` and `reports/RESULTS_SUMMARY.md`
4. `spec/04_BASELINE_DEFINITION.md` §6 — parameters only TAS could provide
