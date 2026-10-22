# Agent Workflow v1: Owner → GitHub → Claude Code Worker → PR → ChatGPT Review → Fix Loop → Owner

> Developer tooling for this repository, not a product feature. Added 2026-10-22, AI-assisted; requires human
> review. It complements `docs/COLLABORATION_WORKFLOW.md` (§2a, the proposal → decision flow) and `CLAUDE.md`.
> **The worker never merges.** Merging stays the owner's decision.

## 1. Architecture

```text
 Owner ──labels Issue──► GitHub ◄──────────────────────────────┐
  ▲  (status:approved +        │  (labels, Issues, PRs,           │
  │   agent:ready)             │   comments, CI)                  │
  │                            ▼                                  │
  │        Windows Task Scheduler (every 1 min)                    │
  │                            │                                  │
  │                tools/agent_worker.ps1  (ONE cycle, lock)       │
  │                 ├─ checks: config, lock, gh auth, repo identity │
  │                 ├─ picks ONE task (changes-requested > ready)   │
  │                 ├─ collects Issue/PR/diff/CI/trusted comments   │
  │                 ├─ renders tools/prompts/agent_task.md          │
  │                 ├─ runs Claude Code CLI headless ──► branch, commits,
  │                 │                                    tests, PR ──┘
  │                 └─ verifies, sets labels, comments, logs (.agent/)
  │                            │
  │      ChatGPT (independent reviewer) posts review on the PR ──► agent:changes-requested
  │                                                              or agent:merge-ready
  └──────────────── Owner decides / merges ◄── owner:decision
```

Components:
- `tools/agent_worker.ps1`: the worker, one cycle per start.
- `tools/agent_worker_config.json`: the configuration. It contains no credentials.
- `tools/prompts/agent_task.md`: the Claude prompt template.
- `tools/install_agent_task.ps1`: the scheduled task installer. It only previews unless run with `-Register`.
- `tools/tests/`: synthetic tests, plus test doubles for `gh` and `claude`.

## 2. State machine (GitHub labels)

| Label | Meaning | Set by |
|---|---|---|
| `agent:ready` | Approved for the worker (Issue; also needs `status:approved`) | **Owner** |
| `agent:working` | Worker run in progress | Worker |
| `agent:review` | PR ready for independent review | Worker |
| `agent:changes-requested` | Review found blocking issues (set on the **PR**) | Reviewer / owner |
| `agent:blocked` | Worker stopped; human attention needed | Worker (or owner) |
| `agent:merge-ready` | Review passed; waiting for the owner | Reviewer / owner |
| `agent:done` | Merged; work complete | Worker housekeeping after the owner merges |
| `owner:decision` | Product or architecture decision needed | Worker (with `agent:blocked`) or reviewer |

```text
Issue:  agent:ready ──► agent:working ──► agent:review            (worker opened the PR; PR gets agent:review)
PR:     agent:review ──► agent:changes-requested ──► agent:working ──► agent:review     (fix loop, repeatable)
PR:     agent:review ──► agent:merge-ready ──► owner:decision ──► (owner merges) ──► agent:done (PR + linked Issue)
Any:    agent:working ──► agent:blocked [+ owner:decision]        (stop condition, failed verification, crash)
```

Rules:
* Only **one** item may be `agent:working` at a time. If an `agent:working` label exists without an active
  worker run, the worker starts nothing and asks the owner to inspect. It never "takes over".
* Only labels applied by `task_policy.trusted_actors` (default: the owner's account) are acted on. The worker
  checks the Issue/PR event history. `agent:ready` additionally requires `status:approved`.
* Only comments from trusted actors are given to Claude. ChatGPT reviews are pasted by the owner, so they come from
  the owner's account. Other comments are dropped and counted, which is a prompt-injection guard.
* After `agent:blocked`, the owner decides and then relabels (`agent:ready` / `agent:changes-requested`).

## 3. Owner decision boundary

Claude must stop, comment, and finish with status `owner_decision`; the worker then sets `agent:blocked` and
`owner:decision`. This applies when the work would require any of these:

product positioning change · breaking API · breaking schema · core architecture replacement · deleting a validated
capability · scheduler default change · new paid SaaS · external production system · non-public data · security
model change · conflicting requirements · major scope expansion.

Independently, the worker itself blocks a run when its verification fails (see §5).

## 4. Review loop

1. The worker sets `agent:review` on the PR.
2. ChatGPT reviews independently. The owner posts the review as a PR comment, headed "ChatGPT review".
3. The next label depends on the review:
   - blocking items: the owner or reviewer sets **`agent:changes-requested`** on the PR;
   - pass: `agent:merge-ready`, and the owner decides (`owner:decision` if needed).
4. On `agent:changes-requested`, the worker re-reads the **latest** PR diff, PR comments, reviews, inline review comments
   and CI status. Claude changes **only** what the review asks for, pushes to the same branch, and replies to each item.
5. The worker verifies the result and sets `agent:review` again.

## 5. What one worker cycle does

1. Loads and validates the config. Rejected: credential-like keys or values, `bypassPermissions`,
   `--dangerously-skip-permissions`, `max_concurrent_tasks ≠ 1`, and a lock timeout shorter than the Claude timeout.
2. Takes the lock (§7).
3. Checks the prerequisites:
   - `gh` exists and `gh auth status` passes;
   - `git` exists;
   - the Claude CLI resolves (a real run stops if it is missing; dry-run only warns).
4. Checks repository identity:
   - name;
   - **visibility must be PRIVATE**;
   - default branch;
   - `project_root` is a git work tree;
   - `origin` matches `expected_remote_pattern`.
5. Crash recovery: if a stale lock recorded a task, that item is set to `agent:blocked` with an explanation.
6. Housekeeping: merged PRs with `agent:merge-ready` get `agent:done`, and so do their linked Issues.
7. Concurrency guard: if anything is `agent:working`, the cycle stops.
8. Picks **one** task: the lowest-numbered `agent:changes-requested` PR, else the lowest-numbered `agent:ready` Issue.
   If there is none, the cycle exits 0.
9. Collects the context and renders the prompt. In dry-run, it prints the plan and the prompt preview and stops here.
10. Real run:
    - checks for a clean tree, then fetches and fast-forwards the default branch;
    - records the origin default-branch SHA;
    - labels the item `agent:working` and comments;
    - runs `claude -p --output-format json --permission-mode dontAsk --settings <run settings>` with the prompt on stdin
      and a timeout. On timeout, only the process tree that **this run started** is terminated.
11. Verification:
    - the origin default branch is unchanged;
    - the tree is clean;
    - the branch follows `branch_pattern` (implement) or is the PR head (fix);
    - the branch was pushed;
    - the PR is OPEN, **not merged**, has base = default branch, references the Issue, and contains a
      `## Next-step Proposal` (implement);
    - a passing test run was reported.
12. Labels and comment:
    - if every check passes: `agent:review`;
    - if Claude reports `owner_decision`: `agent:blocked` + `owner:decision`;
    - for anything else: `agent:blocked`.
13. Writes the log.

Claude's permissions are enforced per run:
- `--permission-mode dontAsk` plus allow and deny lists from the config. Merging, closing, label changes, `gh api`, force-push,
  pushing to `main`, `git reset --hard`, rebase and web access are denied.
- The allow and deny patterns are a guard rail, not the only control: the worker's **post-run verification** detects a
  changed default branch or a merged PR and blocks the item.

## 6. Next-step Proposal

Every major PR, meaning every implementation PR the worker creates, must contain a `## Next-step Proposal` section with these fields:
- Recommended next Issue
- Why now
- Dependencies
- Risks
- Estimated scope
- Tests
- Can run in parallel
- Do not do yet

The worker refuses `agent:review` without this section. It is input for ChatGPT's counter-analysis. **Claude never
starts the recommended Issue.** Starting it requires the owner's label, as in `docs/COLLABORATION_WORKFLOW.md` §2a.

## 7. Lock and crash recovery

* Lock file: `.agent/worker.lock`. It is created atomically (`FileMode.CreateNew`) and holds the pid, host, process start
  time, run id and current task.
* Treatment of an existing lock:
  - **held** if its process is alive and has the same start time;
  - **stale** if that process is gone, or its PID was reused by another process;
  - a lock from another host, or an unreadable lock, is treated as stale only after `lock_stale_minutes`.
* A live but very old lock is **not** taken over. The worker logs a warning, and the owner inspects.
  **No process is ever killed** to break a lock.
* After a stale lock is recovered, the item that the dead run was working on gets `agent:blocked` and a comment. It is not retried automatically.
* The worker releases the lock in `finally`, and only if the lock still carries its own run id.
* The Task Scheduler setting `MultipleInstances=IgnoreNew` is a second guard.

## 8. Dry-run

`-DryRun`, or `"dry_run": true` in the config (**the committed default**), runs the checks and task selection, then prints:
- the selected task;
- the planned actions;
- the Claude prompt preview.

It does **not**:
- call Claude;
- change labels;
- post comments;
- touch git (no fetch, switch, commit or push).

It writes only the local log and holds the lock for the duration of the cycle.

## 9. Logging

* Each execution writes `.agent/logs/worker-<UTC timestamp>-<pid>.log` as JSON lines.
* The final `cycle_summary` record contains:
  - issue, action, branch, PR;
  - Claude return code;
  - git status;
  - result;
  - exit code.
* Each run stores its context, prompt, settings, and Claude stdout/stderr in `.agent/runs/<run id>/`.
* All log lines and stored outputs are passed through redaction (GitHub tokens, Anthropic keys, `whsec_` secrets,
  `token=` / `password=` patterns). The config cannot hold credentials: `gh` and Claude use their own login stores.
* `.agent/` is in `.gitignore`. The worker also adds its directories to the local `.git/info/exclude`.
* If the config cannot be read, the log goes to `%TEMP%\orbital-edge-agent-logs\`.

Exit codes:
- `0`: ok, no task, lock held, or dry-run
- `2`: config error
- `3`: prerequisite missing (gh, auth, Claude, repository identity, dirty tree)
- `4`: task ended blocked
- `5`: unexpected error

## 10. Windows requirements

The local worker requires:

* **Windows awake: no Sleep, no Hibernate.**
* Network available.
* Claude Code authentication valid (`claude` logged in for this user).
* GitHub authentication valid (`gh auth status`).

Allowed states:
- The screen may be off.
- Windows may be locked. The task uses LogonType *Interactive*, so it runs while the user is logged on.
- The laptop lid may be closed **only if** Windows is configured not to sleep when the lid closes.

The worker and the installer **do not change** power, sleep, hibernate or lid settings. If the owner wants to change them, that is
done manually: Settings → System → Power & battery, or Control Panel → Power Options → "Choose what closing
the lid does". Note that a battery-powered laptop with the lid closed and "do nothing" may overheat in a bag.

Other requirements:
* A **dedicated clean checkout** (worktree or clone) for `project_root` is strongly recommended. Use a short ASCII path
  such as `C:\oe-agent\orbital-edge-poc` (MAX_PATH; the owner's own working copy must not be used). The worker refuses
  to run on a dirty tree.
* `poc/.venv` must exist in that checkout for the tests.

Installation:
```powershell
tools\install_agent_task.ps1              # preview only (default)
tools\install_agent_task.ps1 -Register    # create/update the task (owner decision)
tools\install_agent_task.ps1 -Status
tools\install_agent_task.ps1 -Unregister
```

## 11. Pilot procedure (recommended before the first real Issue)

1. The owner approves this workflow (PR review) and merges it.
2. Create a dedicated checkout and set up `poc/.venv`. Check that `gh auth status` and `claude --version` work there.
3. Edit the local config: set `project_root` to the dedicated checkout. **Keep `dry_run: true`.**
4. Run `tools\agent_worker.ps1 -DryRun` manually with no labels set. Expected result: `no_task`.
5. Create a **synthetic, docs-only pilot Issue** (for example, a typo fix in a document). Label it `status:approved` and `agent:ready`.
   Run the dry-run again and check the task, the plan and the prompt.
6. Set `dry_run: false` and run **one cycle manually**, not from the scheduler. Watch `.agent/logs`, the PR, the labels and the comments.
7. Review the PR yourself, or with ChatGPT. Set `agent:changes-requested` once, to exercise the fix loop; run one more manual cycle.
8. Only then: `install_agent_task.ps1 -Register`. Watch the scheduler for a day with the pilot Issue only.
9. Only after this succeeds: label a real Issue such as #3. The owner's Sprint 2 decision (Issue #12) must come first.
   Consider setting `claude.max_budget_usd` for the first runs.

## 12. Known limitations (v1)

* Windows-only scheduling, and only one worker per repository; there is no distributed lock across machines. A lock from another host is
  only considered stale after `lock_stale_minutes`.
* The CI status is recorded when the run finishes, and pending checks are not awaited. The reviewer sees CI on the PR.
* Claude's own test report is trusted for pass/fail counts. The worker does not re-run the suite; CI is the independent check.
* The allow/deny tool patterns depend on Claude Code's matching rules. The worker's post-run verification is the backstop
  for default-branch changes and merges, but not for every possible side effect, for example an unwanted comment.
* Trusted-actor filtering assumes that only the owner's account applies labels and posts reviews. ChatGPT reviews pasted by the
  owner count as trusted.
* `powershell.exe -WindowStyle Hidden` can flash a console window briefly at each start.
* Diff and context are truncated at `max_context_chars`; Claude can fetch more with `gh pr diff`.
* Claude usage cost is not tracked by the worker; use `claude.max_budget_usd` if required.
