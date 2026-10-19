# Contributing to orbital-edge-poc

This is a private pre-validation repository. Roles and the end-to-end flow are described in `docs/COLLABORATION_WORKFLOW.md`; security rules in `docs/GITHUB_SECURITY_REVIEW.md`.

## Ground rules

* **No direct changes to `main`.** Every change goes through an Issue → feature branch → Pull Request → CI → review → merge by the project owner.
* Every branch and PR references an approved GitHub Issue (`Closes #<n>` / `Refs #<n>`).
* Never commit secrets, `.env` files, databases, Claude Code logs or business documents that are not cleared (see the security review).
* Simulation results are **controlled-simulation measurements**. Never present them as TAS-validated or as real satellite performance; never invent mission parameters.
* No force push. No history rewriting of `main`.

## Branch naming

`<type>/<issue-number>-<short-kebab-description>`

| Type | Use for |
|---|---|
| `feat/` | New capability (e.g. `feat/12-background-dispatcher`) |
| `fix/` | Bug fix |
| `exp/` | Experiment / validation work (sweeps, new scenarios) |
| `docs/` | Documentation only |
| `test/` | Tests only |
| `chore/` | Tooling, CI, repository maintenance |

## Commit messages

[Conventional Commits](https://www.conventionalcommits.org/) style, imperative mood, ≤72-character subject:

```
<type>(<scope>): <subject>

<body: what and why, not how>

Refs #<issue>
```

Types: `feat`, `fix`, `exp`, `docs`, `test`, `refactor`, `chore`, `ci`. Scopes: `events`, `policies`, `simulator`, `experiments`, `delivery`, `api`, `ingest`, `docs`, `ci`. AI co-authored commits keep the `Co-Authored-By:` trailer.

## Pull requests

1. Open the PR from the feature branch to `main` using the template; link the Issue.
2. Fill in: summary, scope, how it was tested (commands + results), acceptance criteria checklist, documentation updated, risks, evidence labels for any result.
3. CI (`.github/workflows/ci.yml`) must be green. Do not claim tests passed that were not run.
4. Review: ChatGPT technical review + project owner approval for significant changes. Address review comments with new commits (no force push).
5. **Only the project owner merges.** Prefer *Squash and merge* with a Conventional Commit title.

## Testing requirements

```bash
cd poc
python -m pip install -e ".[dev]"
pytest -q                       # full suite (~5 min on a laptop)
```

* New behaviour needs tests; bug fixes need a regression test.
* Simulator / policy changes must keep the invariants green and must not change `tests/golden/` unless the change is intentional — then regenerate with `python tools/update_golden.py` and explain why in the PR and `DEVELOPMENT_STATUS.md`.
* Experiment changes: regenerate outputs with the CLI (`run-all`, `sweep`, `tools/*.py`); never edit result files by hand.
* Delivery tests must use the local mock receiver on 127.0.0.1 only.

## Documentation updates

Update in the same PR when relevant: `DEVELOPMENT_STATUS.md` (status, tests, limitations), the affected `spec/` or `design/` document, `poc/README.md` (commands), and exported JSON Schemas (`python -m orbital_edge.cli export-schemas`). Label every reported number with its evidence class (VERIFIED_PUBLIC_FACT, CONTROLLED_ASSUMPTION, MEASURED_SIMULATION_RESULT, ENGINEERING_INFERENCE, TAS_INPUT_REQUIRED).
