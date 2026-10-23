# Collaboration Workflow — ChatGPT ↔ GitHub ↔ Claude Code

> Applies to the private repository `orbital-edge-poc`. Branch, commit and PR conventions: `CONTRIBUTING.md`.

## 1. Roles

| Role | Responsibilities | Must not |
|---|---|---|
| **Project owner** (Devon Tseng) | Approves requirements and technical direction; reviews important changes; **decides and performs merges**; decides which documents may be shared; manages GitHub access and permissions | — |
| **ChatGPT** (planning & review) | Analyses architecture and requirements; drafts or refines GitHub Issues; reviews Pull Requests; checks experiment design and fairness; evaluates acceptance criteria; proposes technical corrections | Merge PRs; push to `main`; approve its own suggestions as requirements |
| **Claude Code** (implementation) | Reads **approved** Issues; creates a feature branch; implements; runs `pytest`; updates required documents; opens the PR; addresses review comments | Push to or merge into `main`; start work without an approved Issue; fabricate mission data or present simulations as real measurements |

## 2. Flow

```text
Owner/ChatGPT: Issue drafted ──► Owner: label `status:approved`
        │
Claude Code: branch <type>/<n>-<slug> from main ──► implement + tests + docs ──► push branch
        │
Claude Code: open PR (template, "Closes #n") ──► GitHub Actions CI (smoke + full pytest)
        │
ChatGPT: review (correctness, fairness, evidence labels, acceptance criteria)
        │
Claude Code: address comments (new commits, no force push) ──► CI green
        │
Owner: final review ──► merge (squash) ──► branch deleted
```

## 2b. Autonomous worker (optional)

Approved Issues can be handed to the local Claude Code worker with the `agent:*` labels. State machine, safety rules, Windows requirements and the pilot procedure: `docs/AGENT_WORKFLOW.md`. The worker never merges; the owner decides.

## 3. Issue lifecycle (labels)

| Label | Meaning |
|---|---|
| `status:proposed` | Drafted, not yet approved — Claude Code must not start |
| `status:approved` | Approved by the owner — may be implemented |
| `status:in-progress` | A branch exists |
| `status:in-review` | PR open |
| `blocked` | Waiting on a dependency or external input (e.g. TAS) |
| `phase-7`, `scheduler`, `delivery`, `simulation`, `dashboard`, `validation`, `docs`, `ci` | Area labels |

Dependencies are written in each Issue ("Depends on #n"); work starts only when dependencies are merged or explicitly waived by the owner.

## 4. Review checklist (ChatGPT)

* Change matches the approved Issue scope; no unrelated core changes.
* Tests added/updated; CI green; no test claimed that was not run.
* Simulator/policy changes: invariants, fairness (identical inputs per policy), golden snapshots unchanged or justified.
* Results carry evidence labels; no TAS-validated or real-mission claims; controlled assumptions stated.
* Delivery work: loopback-only endpoints, no secrets in code, idempotency preserved.
* Documentation (`DEVELOPMENT_STATUS.md`, spec/design) updated.

## 5. Safety rules

* `main` is protected as far as the GitHub plan allows (see `DEVELOPMENT_STATUS.md` → GitHub Collaboration Setup). Where protection cannot be enforced technically, the rule "no direct push to main" is procedural and binding.
* **Verified 2026-10-19:** on the current plan (GitHub Free, private repository) branch protection and rulesets are **not available** (API: HTTP 403 "Upgrade to GitHub Pro or make this repository public"). The repository stays private; protection of `main` is procedural. Repository settings that *are* applied: squash merge only, delete branch on merge.
* No force push, no history rewrite, no change of repository visibility.
* CI must not call external services with secrets and must not send webhooks outside the runner.
