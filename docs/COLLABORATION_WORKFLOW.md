# Collaboration Workflow — ChatGPT ↔ GitHub ↔ Claude Code

> Applies to the private repository `orbital-edge-poc`. Branch, commit and PR conventions: `CONTRIBUTING.md`.

## 1. Roles

| Role | Responsibilities | Must not |
|---|---|---|
| **Project owner** (Devon Tseng) | Approves requirements and technical direction; reviews important changes; **decides and performs merges**; decides which documents may be shared; manages GitHub access and permissions | — |
| **ChatGPT** (planning & review) | Analyses architecture and requirements; drafts or refines GitHub Issues; reviews Pull Requests; checks experiment design and fairness; evaluates acceptance criteria; proposes technical corrections | Merge PRs; push to `main`; approve its own suggestions as requirements |
| **Claude Code** (implementation) | Reads **approved** Issues; creates a feature branch; implements; runs `pytest`; updates required documents; opens the PR; addresses review comments | Push to `main`; merge into `main` unless the owner explicitly authorises that specific PR; start a new sprint without a recorded owner decision (§2a); start work without an approved Issue; fabricate mission data or present simulations as real measurements |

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

## 2a. Sprint planning: technical proposals → owner decision (added 2026-10-21)

Before any new sprint or large piece of work, the order is fixed:

```text
Claude Code proposal ──► ChatGPT review / counter-proposal ──► Owner final decision ──► Claude Code implementation
```

* **Claude Code proposal** — based on the actual repository state (not on plans alone). It must cover: recommended Issue / track and why now; dependencies on completed capabilities; impact of not doing it now; technical risks; estimated change scope; test strategy; whether it can run in parallel; whether a design-only PR comes first; API / schema / existing-behaviour impact; new data or external systems; proposed sprint scope; what is explicitly *not* recommended now. At least two options with trade-offs, dependency and risk analysis, plus one recommendation.
* **ChatGPT review** — agrees, amends or counter-proposes; points out missing risks.
* **Owner decision** — recorded on the proposal Issue (comment + label `status:approved` on the chosen Issue(s)). Without a recorded decision, Claude Code does not start a new sprint or large feature; small fixes requested in reviews remain allowed.
* **Implementation** — follows §2 (one Issue → one branch → one PR).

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
* No force push, no history rewrite, no change of repository visibility.
* CI must not call external services with secrets and must not send webhooks outside the runner.
