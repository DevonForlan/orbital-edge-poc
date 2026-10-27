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
* **Verified 2026-10-19:** on the current plan (GitHub Free, private repository) branch protection and rulesets are **not available** (API: HTTP 403 "Upgrade to GitHub Pro or make this repository public"). The repository stays private; protection of `main` is procedural. Repository settings that *are* applied: squash merge only, delete branch on merge.
* No force push, no history rewrite, no change of repository visibility.
* CI must not call external services with secrets and must not send webhooks outside the runner.

## 6. GitHub is the shared state (handoff rules, added 2026-10-23)

ChatGPT and the owner read project state **from GitHub only**: Issues, PRs, comments, labels, CI and commits. Claude Code session output, Claude memory, local notes and logs are aids, never the only source.

Source priority:
1. GitHub Issue / PR
2. GitHub comment
3. GitHub labels / CI / commits
4. Repository docs
5. Local logs / Claude session

Rules for Claude Code (and the agent worker):

1. **Every result is written back.** After work on an Issue or PR, post a comment on it. The comment states the result, changed files, commits, tests, CI, known limitations, blockers, the next step, and whether an owner decision is needed.
2. **Review handoff.** When work waits for ChatGPT review, the full evidence goes into a PR comment and the PR carries `agent:review`.
3. **Blocker handoff.** Blockers go into a GitHub comment, not only into a local log or the conversation. Blockers include security policy, EDR, credentials, architecture decisions, breaking API or schema changes, merge order, conflicting requirements, and external dependencies.
4. **Local-only evidence** is summarised in a GitHub comment. Examples: Task Scheduler state, PowerShell output, process trees, Windows Event Log, local tests, EDR behaviour, CLI environment. Passwords, tokens, API keys, private keys, credentials and sensitive internal data are never posted; redact them.
5. **Owner decisions are formal.** Post the comment below on the most relevant Issue or PR and add the label `owner:decision`. Stop any work that depends on the decision; asking only in the session is not enough. A decision that spans several items gets its own `[Decision] …` Issue.

   ```markdown
   ### Owner Decision Required
   **Context** — what is happening.
   **Why a decision is required** — why engineering judgement cannot settle it.
   **Option A** — do / pros / cons / risk.
   **Option B** — do / pros / cons / risk.
   **Option C** — only if there is a third reasonable option.
   **Recommendation** — technical advice; not adopted.
   **Impact if deferred** — what waits.
   **Owner action** — exactly what to answer, e.g. `Choose A / B / C`.
   ```
6. **Decision results are recorded before continuing.** Work that depends on a decision starts only when GitHub shows:

   ```markdown
   ### Owner Decision
   - Chosen option:
   - Date:
   - Consequence:
   - Approved scope:
   ```
   After that, `owner:decision` is removed from the item.
7. **Session handoff (added 2026-10-27, #40).** Every interactive Claude Code session round ends by posting its final response to the session-handoff log Issue #39. The response covers results, tests, CI, known limitations, blockers and next steps, and links the Issues and PRs.
   - Post it with `python tools/post_session_handoff.py --file <handoff.md>`. The tool refuses text that looks like a secret, a credential or a local user path, and reports only line numbers.
   - The same text is then given in the terminal, so nothing exists only in the terminal.
   - The handoff summarises; the authoritative state stays on the individual Issues and PRs (rules 1–6).

The following questions should be answerable from GitHub alone:
- *"What is the current state?"* Read open Issues and PRs with their latest comments, labels and CI.
- *"What do I need to decide?"* Read the open items labelled `owner:decision`.
