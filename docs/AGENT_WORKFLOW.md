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
  │                 ├─ runs Claude Code CLI headless ──► local branch + commits,
  │                 │      (cannot push / publish)          tests, PR text files
  │                 ├─ verifies; push guard pushes the branch; opens PR ──┘
  │                 └─ sets labels, comments, logs (.agent/)
  │                            │
  │      ChatGPT (independent reviewer) posts review on the PR ──► agent:changes-requested
  │                                                              or agent:merge-ready
  └──────────────── Owner decides / merges ◄── owner:decision
```

Components:
- `tools/agent_worker.ps1`: the worker, one cycle per start.
- `tools/agent_push_guard.ps1`: the fail-closed push guard (§5a).
- `tools/agent_worker_config.json`: the tracked, reviewed configuration. It always has `dry_run: true` and contains no credentials.
- `tools/agent_worker_config.local.json`: the **git-ignored** machine-specific override. Its template is
  `tools/agent_worker_config.local.example.json` (§10).
- `tools/prompts/agent_task.md`: the Claude prompt template.
- `tools/install_agent_task.ps1`: the scheduled task installer (`conhost.exe --headless`, §10a). It only previews unless run with `-Register`.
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

Label hygiene (Issue #29): when a fix run claims a PR it removes `agent:changes-requested` **and** any stale
`agent:review` from the previous round in the same idempotent label edit, so a PR in `agent:working` never also shows
`agent:review`. Every label transition - claim, final `agent:review` / `agent:blocked`, housekeeping and the
pending-finalisation replay - goes through one helper that uses the bounded transient retry (section 7a).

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

1. Loads the tracked config, then the local override, and validates both. Rejected:
   - credential-like keys or values;
   - `bypassPermissions` / `--dangerously-skip-permissions`;
   - any `permission_mode` other than `dontAsk`;
   - any `allowed_tools` entry that grants push, PR/issue publishing, `gh api` or PowerShell;
   - `max_concurrent_tasks ≠ 1`;
   - a lock timeout shorter than the Claude timeout;
   - `dry_run: false` in the tracked config;
   - a local override of any key outside its allow-list.

   **Real (non-dry) runs fail closed** unless the local override sets `dry_run: false`, `dedicated_checkout: true`
   and an absolute `project_root`, and that checkout is the top level of a git work tree **separate from the checkout
   that runs the worker** (§10).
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

    Claude **commits locally only**. It writes `pr_title.txt` / `pr_body.md` (implement), `reply.md` (fix) and
    `comment.md` (owner decision or blocked) to the run's output directory. It cannot push, open PRs or post comments.
11. Layer 2 (before anything is pushed): the origin default branch is unchanged, and the tree is clean.
12. Publish (only for status `review`):
    - a passing test report is required;
    - implement: the PR title and body exist, and the body references the Issue and contains `## Next-step Proposal`;
    - fix: `reply.md` exists;
    - **push guard** (§5a);
    - the worker opens the PR (implement) or posts `reply.md` (fix);
    - the PR is re-checked: OPEN, **not merged**, head = branch, base = default branch;
    - the default branch is re-checked.
13. Labels and comment:
    - if everything passes: `agent:review`;
    - `owner_decision`: `agent:blocked` + `owner:decision`, nothing pushed;
    - anything else: `agent:blocked`, nothing pushed if the failure happened before the push.
14. Writes the log.

### 5a. Push protection (fail-closed)

Layer 1 is that **Claude cannot push at all.**
- The run settings always deny `git push*`, `git -c*`, `git config*`, `git remote*`, `git send-pack*` and `git update-ref*`.
- They also deny `gh pr create/edit/comment/merge/close`, `gh issue comment/edit/close`, `gh api*`, `gh repo*` and `gh workflow*`, and editing `.git/**`.
- These are built into the worker as mandatory deny rules, so they apply whatever the config says.
- The config is rejected if `allowed_tools` grants any of them.
- Claude Code's prefix rules do not extend to `cmd && other-cmd`, so an allowed prefix such as `git commit` cannot chain a push.

Layer 2 is that **only the worker pushes, through `Invoke-AgentGuardedPush` (`tools/agent_push_guard.ps1`).**
1. It accepts only a **plain branch name**. It rejects:
   - refspecs and force markers: `:` and a leading `+`;
   - option-like names: a leading `-`;
   - `refs/` and `HEAD`;
   - the sequences `..`, `~`, `^`, `?`, `*`, `[`, `\`, `@{` and whitespace;
   - a trailing `/`, `.` or `.lock`;
   - the default branch, in any letter case.
2. The name must be `<type>/<issue>-<slug>` with type `feat|fix|docs|chore|refactor|test|perf`, the **task's** issue number, and a
   lowercase slug. For a fix task the name must be **exactly** the PR head branch.
3. The local branch must exist and pass `git check-ref-format`, and it must be a **fast-forward** of the remote branch. There is never a force push.
4. The worker builds the refspec itself, `refs/heads/<b>:refs/heads/<b>`, so `HEAD:main`, `HEAD:refs/heads/main`,
   `<feature>:main` and `+<feature>` cannot reach git.
5. It pushes with `--no-verify` and an empty `core.hooksPath`, so no repository hook runs.
6. It confirms the remote branch now points at the pushed commit.

Layer 3 is a SHA check: the remote default branch must be unchanged before and after publishing. If it moved, the item is blocked.

Fix tasks therefore only work on PRs whose head branch follows `<type>/<issue>-<slug>`.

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

### 7a. Transient GitHub failures (Issue #17)

* **Bounded retry**, configured in the tracked `gh_retry` setting: 4 attempts with 5 / 15 / 45 s backoff.
  - It applies only to `gh` reads and **idempotent** mutations: label add/remove and PR body edit.
  - It applies only on transient errors: connection or DNS failures, timeouts, HTTP 5xx and 429, rate limits.
  - Other errors (for example HTTP 422) fail immediately.
* **Per-call timeout (Issue #31)**, configured in the tracked `gh_timeout_seconds` setting (default 120, allowed 1..3600):
  - Every `gh` call runs as a child process with this limit. A call that does not finish (for example a stalled TLS handshake)
    has only *its own* process tree terminated (`taskkill /T` on that PID; never by name, never another worker).
  - The call then fails as a transient error (`gh call timed out after N s`), so the bounded retry above applies and the cycle
    ends cleanly (fail closed) instead of hanging until the task time limit. Each timeout is logged as `gh_timeout`.
  - The PowerShell-script test doubles (`tools/tests/fake_gh.ps1`) run in-process without this limit; the synthetic suite uses
    `fake_gh_hang.cmd` (waits on loopback only) and `fake_gh_min.cmd` to exercise the timed path.
  - No security setting, credential, schedule or frequency changes.
* **Comments** carry a hidden marker `<!-- agent-worker:<run>:<n> -->`. Before any retry the worker checks whether the
  marker is already present, because the request may have succeeded server-side. No duplicate comments.
* **PR creation:** before every attempt the worker looks for an open PR on the head branch and adopts it. No duplicate PRs.
* **Push is never retried.** After a failed push the worker reads the remote SHA once. If it already equals the local commit,
  the push counts as done; otherwise the item is blocked.
* **Pending finalisation**, which prevents a permanent orphan `agent:working`:
  - The final GitHub state of a run (labels and comment) is written to `.agent/pending-finalize.json` *before* it is applied,
    and removed only when every action succeeded.
  - If the run itself fails after `agent:working` was set:
    - when Claude had not started yet, the item goes back to its previous label;
    - otherwise it is blocked with an explanation.
  - Every later cycle replays the pending record first (idempotently), and **starts no new work while it is pending**.
* Merging remains impossible: nothing in the retry path can merge, close or push to `main`.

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

It writes only the local log (and applies the local log retention, §9) and holds the lock for the duration of the cycle.

## 9. Logging

* Each execution writes `.agent/logs/worker-<UTC timestamp>-<pid>.log` as JSON lines.
* **Retention:** after taking the lock, each cycle deletes `worker-*.log` files directly in `log_directory` whose last
  write is older than `log_retention_days` (tracked config, default 14, integer 1..3650; a missing key means 14, an
  invalid value fails closed with exit 2). It never recurses, never deletes the current run's log and never touches
  other files or `.agent/runs/`. Deletion errors are logged as `WARN log_retention_failed` and do not stop the cycle;
  a `log_retention` event with the count is written only when something was deleted. This also runs in dry-run:
  it is local housekeeping, not a GitHub, git or Claude action. The key is not locally overridable.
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

Dedicated checkout and local config (required for real runs):

The worker runs **from one checkout**: the tracked `tools/` of the owner's checkout of `main`, or a separate install
copy. Claude works in **another**, dedicated checkout. Claude switches branches there; if both were the same,
Claude could change `tools/agent_worker.ps1`, and the next scheduled cycle would run the changed worker.

1. Create the dedicated checkout with a short ASCII path, for example:
   ```powershell
   git clone https://github.com/DevonForlan/orbital-edge-poc.git C:\oe-agent\orbital-edge-poc
   cd C:\oe-agent\orbital-edge-poc\poc; python -m venv .venv; .venv\Scripts\python -m pip install -e ".[dev]" -c requirements-lock.txt
   ```
2. Copy `tools\agent_worker_config.local.example.json` to `tools\agent_worker_config.local.json`, next to the tracked
   config **in the worker's checkout**; this file is git-ignored.
3. Set the following:
   - `project_root` to the absolute path of the dedicated checkout;
   - keep `dedicated_checkout: true`;
   - keep `dry_run: true` until the pilot (§11).
   - Optional: `claude.timeout_minutes`, `claude.model`, `claude.max_budget_usd`, `lock_stale_minutes`,
     `gh_command`, `git_command`, `claude.command`.

   **No other key can be overridden**, so security settings stay in the reviewed tracked config.
   The override must not contain tokens, passwords or API keys; it is rejected if it does.
4. Check: `tools\agent_worker.ps1 -DryRun`, and then with `dry_run: false` one manual cycle (§11).

Fail-closed rules:
- Without a valid local override, the worker only dry-runs.
- `install_agent_task.ps1 -Register` refuses to create the scheduled task unless the local override names a
  separate, existing git checkout with `dedicated_checkout: true`.
- The worker refuses a dirty tree.
- `poc/.venv` must exist in the dedicated checkout for the tests.

Installation:
```powershell
tools\install_agent_task.ps1              # preview only (default); shows local config + project_root
tools\install_agent_task.ps1 -Register    # create/update the task (owner decision; needs the local override)
tools\install_agent_task.ps1 -Status
tools\install_agent_task.ps1 -Unregister
```

### 10a. No-console scheduled task: `conhost.exe --headless` (Issue #20, owner decision B on PR #22)

**Problem.** Before Issue #20 the task action was `powershell.exe … -WindowStyle Hidden -File agent_worker.ps1`. `powershell.exe` is a console program, so Windows created a visible console *before* PowerShell read `-WindowStyle Hidden`. The result was a short window flash every minute.

**Action registered by the installer:**
```text
%SystemRoot%\System32\conhost.exe --headless "%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe"
    -NoProfile -NonInteractive -ExecutionPolicy Bypass -WindowStyle Hidden
    -File "<tools>\agent_worker.ps1" -ConfigPath "<config>" -LocalConfigPath "<local config>"
```
* `conhost.exe --headless` hosts the console session without creating a window. The PowerShell command line is the one the worker always used.
* Unchanged:
  - the trigger: every minute;
  - the principal: current user, LogonType Interactive, Limited;
  - the working directory (`tools`);
  - the time limit (Claude timeout + 30 min);
  - `MultipleInstances=IgnoreNew`;
  - the worker's arguments and behaviour.
* `-ShowAction` prints this definition as JSON, read-only. `-Status` shows the registered action, whether it **matches the repository** (`MatchesRepository`), and the latest worker `cycle_summary`.
* `-Register` refuses when:
  - `conhost.exe` or Windows PowerShell is missing;
  - the Windows build is older than 17763 (assumption, see below);
  - and, as before, when there is no valid local override.

**Why not the wscript launcher (rejected Option A).**
- An earlier revision of PR #22 used `wscript.exe → hidden cmd.exe → powershell.exe`. It worked on the GitHub runner and, from normal paths, on the owner's machine.
- But the owner's machine is company-managed: CrowdStrike Falcon, and Defender in `EDR Block Mode`.
- The same chain started from `%TEMP%` was **terminated** (`0xE0000027`), including the launcher's own tests.
- A script host launching a hidden PowerShell every minute is a pattern endpoint protection reacts to. Owner decision on PR #22: **B**; A and C (another host) are rejected for the current deployment.

**MEASURED_LOCAL_RESULT** (owner's machine: Windows 11 Pro, build **26300.9457**, `conhost.exe` FileVersion **10.0.26100.1**, CrowdStrike Falcon + Defender EDR Block Mode; 2026-10-23/24):

| Check | Result |
|---|---|
| Visible windows | 0 console / PowerShell windows over scheduled triggers (EnumWindows detector about every 18 ms, validated by a positive control) |
| Process tree | `svchost.exe (Task Scheduler) → conhost.exe --headless → powershell.exe → agent_worker.ps1` |
| User environment | `USERPROFILE` correct; `claude`, `gh`, `git` resolve; `gh` authenticated |
| Task stop / time limit | `Stop-ScheduledTask` terminated **both** `conhost.exe` and `powershell.exe` within 3 s (`LastTaskResult 267014`) |
| **Exit code** | **Not propagated:** a worker exiting 4 still gave `LastTaskResult = 0`. `LastTaskResult` only shows that the launch succeeded. The worker's result is its own `cycle_summary.exit_code` in `.agent/logs`, which `-Status` shows as `LastWorkerCycle` |
| stdout / stderr | Not captured. Diagnostics come from the worker's JSON-lines log (`.agent/logs`); config errors raised before that log exists go to `%TEMP%\orbital-edge-agent-logs` (unchanged worker behaviour) |
| Started directly, not via Task Scheduler | `conhost.exe --headless …` from a non-console process returned `0x80070005` and did not run the child. Only the Task Scheduler start is supported and validated |
| EDR | no block observed for this chain during the validation (see PR #22 for the exact observation window) |

**Compatibility assumptions and limitations (not guarantees):**
* `--headless` is not documented by Microsoft as a stable public interface. It belongs to the ConPTY-era console host (Windows 10 1809 / build 17763 and later; assumption). It is validated **only** on the build above, and may change with Windows updates. After a feature update, re-check `-Status` (`LastRun` advancing, `LastWorkerCycle` updating).
* Endpoint-protection policy can change. If the EDR starts blocking this chain, follow the rollback below. Never create exclusions or weaken the EDR from this project.
* Startup failures before the worker writes its log are visible only as a missing `LastWorkerCycle` update, not as `LastTaskResult`. Examples: PowerShell cannot load the script, or a missing file. Reproduce by running the `Arguments` from `-Status` with `powershell.exe` in a console.

**Applying / reinstalling:** run `tools\install_agent_task.ps1 -Register` from the control checkout. It replaces the task (`-Force`). Then check `-Status`:
- `Program …\conhost.exe`;
- `MatchesRepository True`;
- `LastRun` advancing, and `NextRun` set;
- `LastWorkerCycle` updating every minute.

**Rollback:**
1. Export the current task first: `Export-ScheduledTask OrbitalEdgeAgentWorker > before.xml`.
2. To restore that export: `Register-ScheduledTask -TaskName OrbitalEdgeAgentWorker -Xml (Get-Content before.xml -Raw) -Force`.
3. Alternatively, check out the previous installer (`git checkout <commit> -- tools/install_agent_task.ps1`), run `-Register`, then restore the file.
4. `-Unregister` stops the task entirely.

## 11. Pilot procedure (recommended before the first real Issue)

1. The owner approves this workflow (PR review) and merges it.
2. Create the dedicated checkout and the local override as in §10. Check that `gh auth status` and `claude --version` work.
3. **Keep `dry_run: true`** in the local override for now.
4. Run `tools\agent_worker.ps1 -DryRun` manually with no labels set. Expected result: `no_task`.
5. Create a **synthetic, docs-only pilot Issue** (for example, a typo fix in a document). Label it `status:approved` and `agent:ready`.
   Run the dry-run again and check the task, the plan and the prompt.
6. Set `dry_run: false` **in the local override** and run **one cycle manually**, not from the scheduler. Watch `.agent/logs` in the
   dedicated checkout, the PR, the labels and the comments.
7. Review the PR yourself, or with ChatGPT. Set `agent:changes-requested` once, to exercise the fix loop; run one more manual cycle.
8. Only then: `install_agent_task.ps1 -Register`. Watch the scheduler for a day with the pilot Issue only.
9. Only after this succeeds: label a real Issue such as #3. The owner's Sprint 2 decision (Issue #12) must come first.
   Consider setting `claude.max_budget_usd` for the first runs.

### 11.1 Pilot checklist

| Step | What to check | Evidence | Done |
|---|---|---|---|
| 1 | The workflow PR is reviewed and merged into `main` by the owner. | The merged PR and the `main` commit history | [ ] |
| 2 | The dedicated checkout and local override exist, and `gh auth status` and `claude --version` succeed. | `tools/agent_worker_config.local.json`, command output | [ ] |
| 3 | The local override still has `dry_run: true`. | `tools/agent_worker_config.local.json` | [ ] |
| 4 | A manual dry-run with no labels set ends with `no_task`. | `cycle_summary` record in `.agent/logs` | [ ] |
| 5 | The dry-run selects the synthetic pilot Issue and shows a sensible plan and prompt preview. | The pilot Issue labels, the dry-run output and `.agent/logs` | [ ] |
| 6 | One manual real cycle opens a PR and sets `agent:review` without touching `main`. | `.agent/logs`, the PR, the labels and the comments | [ ] |
| 7 | After `agent:changes-requested`, one manual cycle pushes a fix to the same branch and replies to each item. | The PR commits, the reply comment, the labels and `.agent/logs` | [ ] |
| 8 | The scheduled task runs for a day without starting any real product Issue; only the pilot workflow is processed. | `install_agent_task.ps1 -Status`, `.agent/logs`, the labels | [ ] |
| 9 | A real Issue is labelled only after the pilot succeeded and the Sprint 2 decision (Issue #12) is made. | Issue #12, the real Issue's labels | [ ] |

## 12. Known limitations (v1)

* Windows-only scheduling, and only one worker per repository; there is no distributed lock across machines. A lock from another host is
  only considered stale after `lock_stale_minutes`.
* The CI status is recorded when the run finishes, and pending checks are not awaited. The reviewer sees CI on the PR.
* Claude's own test report is trusted for pass/fail counts. The worker does not re-run the suite; CI is the independent check.
* The allow/deny tool patterns depend on Claude Code's matching rules. The worker's post-run verification is the backstop
  for default-branch changes and merges, but not for every possible side effect, for example an unwanted comment.
* Trusted-actor filtering assumes that only the owner's account applies labels and posts reviews. ChatGPT reviews pasted by the
  owner count as trusted.
* The console flash is removed by starting the worker through `conhost.exe --headless` (§10a). This is a measured result on the
  owner's Windows build, not a documented Microsoft guarantee. `LastTaskResult` does not carry the worker's exit code (use
  `-Status` → `LastWorkerCycle`), and worker stdout/stderr are not captured.
* Diff and context are truncated at `max_context_chars`; Claude can fetch more with `gh pr diff`.
* Claude usage cost is not tracked by the worker; use `claude.max_budget_usd` if required.
* Claude cannot see CI results for its own changes within the run, because the worker pushes after Claude exits. CI failures come
  back through the review loop.
* Fix tasks only handle PRs whose head branch follows `<type>/<issue>-<slug>`. Other PRs are blocked by the push guard.
* Claude Code's permission matcher is not under the worker's control. Layers 2 and 3 do not depend on it.
