<#
.SYNOPSIS
  Orbital Edge agent worker: runs exactly ONE cycle and exits (docs/AGENT_WORKFLOW.md).

.DESCRIPTION
  Owner -> GitHub labels -> this worker -> Claude Code CLI -> PR -> ChatGPT review -> fix loop -> owner.
  Windows Task Scheduler starts it every minute; a lock file guarantees that at most one
  cycle (and therefore at most one Claude Code run) is active.

  One cycle:
    1. load + validate config          5. housekeeping (merged + agent:merge-ready -> agent:done)
    2. take the lock (stale recovery)  6. pick ONE task: agent:changes-requested PR, else agent:ready Issue
    3. gh available + authenticated    7. collect Issue / PR / diff / CI / trusted comments, render prompt
    4. repository identity checks      8. run Claude Code (headless), verify, update labels, comment, log
  The worker never merges, never closes, never pushes to the default branch.

.PARAMETER ConfigPath
  Path to agent_worker_config.json (default: next to this script).

.PARAMETER DryRun
  Report what would happen; no Claude call, no label/comment changes, no git changes.
  Dry-run is also forced while the config says "dry_run": true.

.NOTES
  Exit codes: 0 ok (incl. no task / lock held / dry-run), 2 config error, 3 prerequisite missing,
  4 task ended blocked/failed, 5 unexpected error.
  Compatible with Windows PowerShell 5.1 and PowerShell 7.
#>
[CmdletBinding()]
param(
    [string]$ConfigPath = '',
    [switch]$DryRun
)

$ErrorActionPreference = 'Stop'
$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path   # $PSScriptRoot is empty in param defaults on 5.1
if (-not $ConfigPath) { $ConfigPath = Join-Path $ScriptDir 'agent_worker_config.json' }
try { [Console]::OutputEncoding = New-Object System.Text.UTF8Encoding($false) } catch { }
$OutputEncoding = New-Object System.Text.UTF8Encoding($false)
$Utf8 = New-Object System.Text.UTF8Encoding($false)

$EXIT_OK = 0; $EXIT_CONFIG = 2; $EXIT_PREREQ = 3; $EXIT_TASK = 4; $EXIT_UNEXPECTED = 5
$RunId = (Get-Date).ToUniversalTime().ToString('yyyyMMdd-HHmmss-fff') + '-' + $PID
$Run = [ordered]@{
    run_id = $RunId; started_utc = (Get-Date).ToUniversalTime().ToString('o'); dry_run = $true
    issue = $null; pr = $null; action = 'none'; branch = $null; claude_rc = $null
    git_status = $null; result = 'started'; exit_code = $null
}
$script:LogFile = $null
$script:LogBuffer = New-Object System.Collections.ArrayList
$script:LockPath = $null
$script:LockOwned = $false


# ------------------------------------------------------------------ logging / redaction

function ConvertTo-Redacted([string]$Text) {
    if ($null -eq $Text) { return $null }
    $t = $Text
    $t = [regex]::Replace($t, '(gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,})', '[REDACTED-GITHUB-TOKEN]')
    $t = [regex]::Replace($t, 'sk-ant-[A-Za-z0-9_\-]{10,}', '[REDACTED-ANTHROPIC-KEY]')
    $t = [regex]::Replace($t, 'whsec_[A-Za-z0-9+/=]{10,}', '[REDACTED-WEBHOOK-SECRET]')
    $t = [regex]::Replace($t, '(?i)(authorization:\s*(bearer|token)\s+)[^\s]+', '$1[REDACTED]')
    $t = [regex]::Replace($t, '(?i)((?:token|password|secret|api[_-]?key)\s*[=:]\s*)[^\s,;"]+', '$1[REDACTED]')
    return $t
}

function Write-Log([string]$Level, [string]$EventName, $Data = $null) {
    $rec = [ordered]@{ ts = (Get-Date).ToUniversalTime().ToString('o'); run_id = $RunId; level = $Level; event = $EventName }
    if ($null -ne $Data) { $rec.data = $Data }
    $line = ConvertTo-Redacted ($rec | ConvertTo-Json -Compress -Depth 8)
    if ($script:LogFile) { [IO.File]::AppendAllText($script:LogFile, $line + "`n", $Utf8) }
    else { [void]$script:LogBuffer.Add($line) }
    $msg = "[$Level] $EventName"
    if ($null -ne $Data -and ($Data -is [string])) { $msg += ": " + (ConvertTo-Redacted $Data) }
    Write-Host $msg
}

function Open-Log([string]$Dir) {
    if (-not (Test-Path -LiteralPath $Dir)) { New-Item -ItemType Directory -Path $Dir -Force | Out-Null }
    $script:LogFile = Join-Path $Dir ("worker-$RunId.log")
    foreach ($l in $script:LogBuffer) { [IO.File]::AppendAllText($script:LogFile, $l + "`n", $Utf8) }
    $script:LogBuffer.Clear()
}

function Stop-Worker([int]$Code, [string]$Message) {
    $e = New-Object System.Exception $Message
    $e.Data['WorkerExitCode'] = $Code
    throw $e
}

# ------------------------------------------------------------------ config

function Get-Prop($Obj, [string]$Name) {
    if ($null -eq $Obj) { return $null }
    $p = $Obj.PSObject.Properties[$Name]
    if ($null -eq $p) { return $null }
    return $p.Value
}

function Test-NoSecrets($Node, [string]$Path) {
    $bad = '(?i)(token|password|passwd|secret|api[_-]?key|credential|private[_-]?key)'
    if ($null -eq $Node) { return }
    if ($Node -is [System.Management.Automation.PSCustomObject]) {
        foreach ($p in $Node.PSObject.Properties) {
            if ($p.Name -match $bad) { Stop-Worker $EXIT_CONFIG "config must not contain credential fields ($Path.$($p.Name))" }
            Test-NoSecrets $p.Value "$Path.$($p.Name)"
        }
    } elseif (($Node -is [System.Collections.IEnumerable]) -and -not ($Node -is [string])) {
        foreach ($i in $Node) { Test-NoSecrets $i $Path }
    } elseif ($Node -is [string]) {
        if ($Node -match '(gh[pousr]_[A-Za-z0-9]{20,}|github_pat_|sk-ant-|whsec_)') {
            Stop-Worker $EXIT_CONFIG "config value at $Path looks like a credential"
        }
        if ($Node -match '(?i)dangerously-skip-permissions|bypassPermissions') {
            Stop-Worker $EXIT_CONFIG "config value at $Path disables permission checks (not allowed)"
        }
    }
}

function Read-WorkerConfig([string]$Path) {
    if (-not (Test-Path -LiteralPath $Path)) { Stop-Worker $EXIT_CONFIG "config not found: $Path" }
    try { $cfg = [IO.File]::ReadAllText((Resolve-Path -LiteralPath $Path).Path, $Utf8) | ConvertFrom-Json }
    catch { Stop-Worker $EXIT_CONFIG "config is not valid JSON: $($_.Exception.Message)" }
    if ($null -eq $cfg) { Stop-Worker $EXIT_CONFIG 'config is empty' }
    Test-NoSecrets $cfg 'config'

    $req = @('schema_version', 'repository', 'default_branch', 'project_root', 'dry_run', 'max_concurrent_tasks',
             'task_policy', 'labels', 'allowed_labels', 'branch_pattern', 'log_directory', 'run_directory',
             'lock_file', 'lock_stale_minutes', 'gh_command', 'git_command', 'claude')
    foreach ($k in $req) { if ($null -eq (Get-Prop $cfg $k)) { Stop-Worker $EXIT_CONFIG "config missing '$k'" } }
    if ($cfg.schema_version -ne 'agent-worker-config/1') { Stop-Worker $EXIT_CONFIG "unsupported schema_version '$($cfg.schema_version)'" }
    if ($cfg.repository -notmatch '^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$') { Stop-Worker $EXIT_CONFIG 'repository must be owner/name' }
    if (-not ($cfg.dry_run -is [bool])) { Stop-Worker $EXIT_CONFIG 'dry_run must be true/false' }
    if ([int]$cfg.max_concurrent_tasks -ne 1) { Stop-Worker $EXIT_CONFIG 'max_concurrent_tasks must be 1 in v1' }
    if ($cfg.branch_pattern -notmatch '\{issue\}') { Stop-Worker $EXIT_CONFIG 'branch_pattern must contain {issue}' }

    $labelKeys = @('ready', 'working', 'review', 'changes_requested', 'blocked', 'merge_ready', 'done', 'owner_decision')
    foreach ($k in $labelKeys) {
        $v = Get-Prop $cfg.labels $k
        if ([string]::IsNullOrWhiteSpace($v)) { Stop-Worker $EXIT_CONFIG "labels.$k missing" }
        if (@($cfg.allowed_labels) -notcontains $v) { Stop-Worker $EXIT_CONFIG "labels.$k ('$v') is not in allowed_labels" }
    }
    $tp = $cfg.task_policy
    if (@(Get-Prop $tp 'trusted_actors').Count -lt 1) { Stop-Worker $EXIT_CONFIG 'task_policy.trusted_actors must list at least one login' }

    $c = $cfg.claude
    foreach ($k in @('command', 'timeout_minutes', 'permission_mode', 'prompt_template', 'allowed_tools', 'disallowed_tools')) {
        if ($null -eq (Get-Prop $c $k)) { Stop-Worker $EXIT_CONFIG "claude.$k missing" }
    }
    $to = [int]$c.timeout_minutes
    if ($to -lt 1 -or $to -gt 600) { Stop-Worker $EXIT_CONFIG 'claude.timeout_minutes must be 1..600' }
    if (@('dontAsk', 'acceptEdits', 'plan') -notcontains $c.permission_mode) {
        Stop-Worker $EXIT_CONFIG "claude.permission_mode '$($c.permission_mode)' not allowed (dontAsk|acceptEdits|plan)"
    }
    if ([int]$cfg.lock_stale_minutes -le $to) { Stop-Worker $EXIT_CONFIG 'lock_stale_minutes must be greater than claude.timeout_minutes' }
    return $cfg
}

function Resolve-From([string]$Base, [string]$P) {
    if ([IO.Path]::IsPathRooted($P)) { return [IO.Path]::GetFullPath($P) }
    return [IO.Path]::GetFullPath((Join-Path $Base $P))
}

# ------------------------------------------------------------------ external tools

function Invoke-Tool([string]$Exe, [string[]]$Arguments) {
    $errFile = [IO.Path]::GetTempFileName()
    $prev = $ErrorActionPreference
    $ErrorActionPreference = 'Continue'
    $global:LASTEXITCODE = 0
    try {
        $out = & $Exe @Arguments 2> $errFile
        $code = $LASTEXITCODE
    } finally { $ErrorActionPreference = $prev }
    $err = ''
    if (Test-Path -LiteralPath $errFile) { $err = [IO.File]::ReadAllText($errFile); Remove-Item -LiteralPath $errFile -Force }
    $text = (@($out) | ForEach-Object { "$_" }) -join "`n"
    return [pscustomobject]@{ Code = $code; Out = $text; Err = $err }
}

function Test-Command([string]$Name) {
    return [bool](Get-Command $Name -ErrorAction SilentlyContinue)
}

function Invoke-Gh([string[]]$Arguments) {
    $r = Invoke-Tool $script:Gh $Arguments
    if ($r.Code -ne 0) { throw "gh $($Arguments[0..([Math]::Min(2, $Arguments.Count - 1))] -join ' ') failed ($($r.Code)): $(ConvertTo-Redacted $r.Err)" }
    return $r.Out
}

function Invoke-GhJson([string[]]$Arguments) {
    $out = Invoke-Gh $Arguments
    if ([string]::IsNullOrWhiteSpace($out)) { return @() }
    $obj = $out | ConvertFrom-Json
    return $obj
}

function Invoke-Git([string[]]$Arguments, [switch]$AllowFail) {
    $r = Invoke-Tool $script:Git (@('-C', $script:Root) + $Arguments)
    if ($r.Code -ne 0 -and -not $AllowFail) { throw "git $($Arguments -join ' ') failed ($($r.Code)): $($r.Err)" }
    return $r
}

function Set-Labels([string]$Kind, [int]$Number, [string[]]$Add, [string[]]$Remove) {
    # Kind: 'issue' or 'pr'. Only labels from allowed_labels may be changed.
    $Add = @($Add | Where-Object { $_ }); $Remove = @($Remove | Where-Object { $_ })
    foreach ($l in ($Add + $Remove)) {
        if (@($script:Cfg.allowed_labels) -notcontains $l) { throw "label '$l' is not in allowed_labels" }
    }
    if ($script:IsDry) { Write-Log 'INFO' 'dry_run_skip_labels' ([ordered]@{ kind = $Kind; number = $Number; add = $Add; remove = $Remove }); return }
    $a = @($Kind, 'edit', "$Number", '--repo', $script:Cfg.repository)
    foreach ($l in $Add) { $a += @('--add-label', $l) }
    foreach ($l in $Remove) { $a += @('--remove-label', $l) }
    [void](Invoke-Gh $a)
    Write-Log 'INFO' 'labels_updated' ([ordered]@{ kind = $Kind; number = $Number; add = $Add; remove = $Remove })
}

function Add-Comment([string]$Kind, [int]$Number, [string]$Body) {
    if ($script:IsDry) { Write-Log 'INFO' 'dry_run_skip_comment' ([ordered]@{ kind = $Kind; number = $Number }); return }
    if (-not (Test-Path -LiteralPath $script:RunDir)) { New-Item -ItemType Directory -Path $script:RunDir -Force | Out-Null }
    $f = Join-Path $script:RunDir ("comment-$Kind-$Number-" + [guid]::NewGuid().ToString('N').Substring(0, 8) + '.md')
    [IO.File]::WriteAllText($f, (ConvertTo-Redacted $Body), $Utf8)
    [void](Invoke-Gh @($Kind, 'comment', "$Number", '--repo', $script:Cfg.repository, '--body-file', $f))
    Write-Log 'INFO' 'comment_posted' ([ordered]@{ kind = $Kind; number = $Number })
}

# ------------------------------------------------------------------ lock

function Get-ProcessStartUtc([int]$ProcessId) {
    try {
        $p = Get-Process -Id $ProcessId -ErrorAction Stop
        try { return $p.StartTime.ToUniversalTime().ToString('o') } catch { return 'unknown' }
    } catch { return $null }  # not running
}

function Test-LockStale($Info, [datetime]$FileTimeUtc, [int]$StaleMinutes) {
    # Returns @(stale, reason). Never kills anything.
    $ageMin = ((Get-Date).ToUniversalTime() - $FileTimeUtc).TotalMinutes
    if ($null -eq $Info) {
        if ($ageMin -gt $StaleMinutes) { return @($true, "unreadable lock older than $StaleMinutes min") }
        return @($false, 'unreadable lock (recent) - treated as held')
    }
    if ($Info.host -ne [Environment]::MachineName) {
        if ($ageMin -gt $StaleMinutes) { return @($true, "lock from host '$($Info.host)' older than $StaleMinutes min") }
        return @($false, "lock held by host '$($Info.host)'")
    }
    $start = Get-ProcessStartUtc ([int]$Info.pid)
    if ($null -eq $start) { return @($true, "owner process $($Info.pid) is not running") }
    if ($start -ne 'unknown' -and $Info.process_start_utc -and $start -ne $Info.process_start_utc) {
        return @($true, "pid $($Info.pid) was reused by another process")
    }
    if ($ageMin -gt $StaleMinutes) {
        Write-Log 'WARN' 'lock_old_but_owner_alive' "pid $($Info.pid) still alive after $([int]$ageMin) min; not taking over (investigate manually)"
    }
    return @($false, "held by live worker pid $($Info.pid)")
}

function Write-LockFile([System.IO.FileStream]$Stream, $Info) {
    $bytes = $Utf8.GetBytes(($Info | ConvertTo-Json -Compress -Depth 5))
    $Stream.SetLength(0); $Stream.Write($bytes, 0, $bytes.Length); $Stream.Flush()
}

function Enter-Lock([string]$Path, [int]$StaleMinutes) {
    # Returns @{ acquired; recovered_task } . Atomic create (FileMode.CreateNew).
    $dir = Split-Path -Parent $Path
    if (-not (Test-Path -LiteralPath $dir)) { New-Item -ItemType Directory -Path $dir -Force | Out-Null }
    $me = [ordered]@{ pid = $PID; host = [Environment]::MachineName; process_start_utc = (Get-ProcessStartUtc $PID)
                      created_utc = (Get-Date).ToUniversalTime().ToString('o'); run_id = $RunId; task = $null }
    $recovered = $null
    for ($attempt = 0; $attempt -lt 2; $attempt++) {
        try {
            $fs = [IO.File]::Open($Path, [IO.FileMode]::CreateNew, [IO.FileAccess]::Write, [IO.FileShare]::Read)
            try { Write-LockFile $fs $me } finally { $fs.Close() }
            $script:LockPath = $Path; $script:LockOwned = $true
            return @{ acquired = $true; recovered_task = $recovered }
        } catch [System.IO.IOException] {
            if (-not (Test-Path -LiteralPath $Path)) { continue }
            $info = $null
            try { $info = [IO.File]::ReadAllText($Path, $Utf8) | ConvertFrom-Json } catch { $info = $null }
            $ft = (Get-Item -LiteralPath $Path).LastWriteTimeUtc
            $st = Test-LockStale $info $ft $StaleMinutes
            if (-not $st[0]) { Write-Log 'INFO' 'lock_held' $st[1]; return @{ acquired = $false; recovered_task = $null } }
            Write-Log 'WARN' 'stale_lock_recovered' ([ordered]@{ reason = $st[1]; previous = $info })
            if ($info) { $recovered = Get-Prop $info 'task' }
            Remove-Item -LiteralPath $Path -Force
        }
    }
    Write-Log 'WARN' 'lock_race_lost' 'another worker created the lock concurrently'
    return @{ acquired = $false; recovered_task = $null }
}

function Update-LockTask($Task) {
    if (-not $script:LockOwned) { return }
    $info = [IO.File]::ReadAllText($script:LockPath, $Utf8) | ConvertFrom-Json
    if ($info.run_id -ne $RunId) { throw 'lock ownership lost' }
    $info.task = [ordered]@{ kind = $Task.kind; number = $Task.number; issue = $Task.issue }
    [IO.File]::WriteAllText($script:LockPath, ($info | ConvertTo-Json -Compress -Depth 5), $Utf8)
}

function Exit-Lock {
    if (-not $script:LockOwned) { return }
    try {
        $info = [IO.File]::ReadAllText($script:LockPath, $Utf8) | ConvertFrom-Json
        if ($info.run_id -eq $RunId) { Remove-Item -LiteralPath $script:LockPath -Force }
    } catch { Write-Log 'WARN' 'lock_release_failed' $_.Exception.Message }
    $script:LockOwned = $false
}

# ------------------------------------------------------------------ GitHub queries

function Get-LabelNames($Item) { return @(@($Item.labels) | ForEach-Object { $_.name }) }

function Test-LabelActor([int]$Number, [string]$Label) {
    if (-not $script:Cfg.task_policy.verify_label_actor) { return $true }
    $events = Invoke-GhJson @('api', "repos/$($script:Cfg.repository)/issues/$Number/events?per_page=100")
    $last = $null
    foreach ($e in @($events)) {
        if ($e.event -eq 'labeled' -and $e.label -and $e.label.name -eq $Label) { $last = $e }
    }
    if ($null -eq $last) { return $false }
    return (@($script:Cfg.task_policy.trusted_actors) -contains $last.actor.login)
}

function Get-OpenItems([string]$Label) {
    $fields = 'number,title,labels,url'
    $issues = @(Invoke-GhJson @('issue', 'list', '--repo', $script:Cfg.repository, '--label', $Label, '--state', 'open', '--json', $fields, '--limit', '50'))
    $prs = @(Invoke-GhJson @('pr', 'list', '--repo', $script:Cfg.repository, '--label', $Label, '--state', 'open', '--json', "$fields,headRefName", '--limit', '50'))
    return @{ issues = @($issues | Where-Object { $_ }); prs = @($prs | Where-Object { $_ }) }
}

function Invoke-Housekeeping {
    if (-not $script:Cfg.task_policy.mark_done_after_merge) { return }
    $L = $script:Cfg.labels
    $merged = @(Invoke-GhJson @('pr', 'list', '--repo', $script:Cfg.repository, '--label', $L.merge_ready, '--state', 'merged',
                               '--json', 'number,labels,closingIssuesReferences', '--limit', '20'))
    foreach ($p in @($merged | Where-Object { $_ })) {
        Write-Log 'INFO' 'housekeeping_merged_pr' ([ordered]@{ pr = $p.number })
        Set-Labels 'pr' $p.number @($L.done) @($L.merge_ready, $L.review, $L.owner_decision)
        foreach ($i in @($p.closingIssuesReferences | Where-Object { $_ })) {
            Set-Labels 'issue' $i.number @($L.done) @($L.working, $L.review, $L.ready)
        }
    }
}

function Select-Task {
    $L = $script:Cfg.labels; $tp = $script:Cfg.task_policy
    $skip = @($tp.skip_labels)
    $candidates = New-Object System.Collections.ArrayList
    foreach ($kind in @($tp.order)) {
        if ($kind -eq 'changes_requested') {
            $items = Get-OpenItems $L.changes_requested
            foreach ($p in ($items.prs | Sort-Object number)) {
                $names = Get-LabelNames $p
                if (@($names | Where-Object { $skip -contains $_ }).Count) { Write-Log 'INFO' 'skip_item' "PR #$($p.number) has a skip label"; continue }
                if (-not (Test-LabelActor $p.number $L.changes_requested)) { Write-Log 'WARN' 'untrusted_label' "PR #$($p.number): '$($L.changes_requested)' not applied by a trusted actor"; continue }
                [void]$candidates.Add([ordered]@{ kind = 'fix'; number = [int]$p.number; issue = $null; pr = [int]$p.number; branch = $p.headRefName; title = $p.title; url = $p.url })
            }
            foreach ($i in $items.issues) { Write-Log 'WARN' 'label_on_issue_ignored' "Issue #$($i.number) has '$($L.changes_requested)' - expected on the PR" }
        } elseif ($kind -eq 'ready') {
            $items = Get-OpenItems $L.ready
            foreach ($i in ($items.issues | Sort-Object number)) {
                $names = Get-LabelNames $i
                if (@($names | Where-Object { $skip -contains $_ }).Count) { Write-Log 'INFO' 'skip_item' "Issue #$($i.number) has a skip label"; continue }
                if ($tp.require_issue_label -and ($names -notcontains $tp.require_issue_label)) {
                    Write-Log 'WARN' 'not_approved' "Issue #$($i.number) lacks '$($tp.require_issue_label)'"; continue
                }
                if (-not (Test-LabelActor $i.number $L.ready)) { Write-Log 'WARN' 'untrusted_label' "Issue #$($i.number): '$($L.ready)' not applied by a trusted actor"; continue }
                [void]$candidates.Add([ordered]@{ kind = 'implement'; number = [int]$i.number; issue = [int]$i.number; pr = $null; branch = $null; title = $i.title; url = $i.url })
            }
            foreach ($p in $items.prs) { Write-Log 'WARN' 'label_on_pr_ignored' "PR #$($p.number) has '$($L.ready)' - expected on the Issue" }
        }
        if ($candidates.Count -gt 0) { break }   # highest-priority kind with work wins; one task per cycle
    }
    if ($candidates.Count -eq 0) { return $null }
    return $candidates[0]
}

# ------------------------------------------------------------------ context + prompt

function Format-Comments($Comments, [string]$Heading) {
    $trusted = @($script:Cfg.task_policy.trusted_actors)
    $sb = New-Object System.Text.StringBuilder
    $skipped = 0
    [void]$sb.AppendLine("### $Heading")
    foreach ($c in @($Comments | Where-Object { $_ })) {
        $login = $null
        if ($c.author) { $login = $c.author.login } elseif ($c.user) { $login = $c.user.login }
        if ($trusted -notcontains $login) { $skipped++; continue }
        $when = Get-Prop $c 'createdAt'; if (-not $when) { $when = Get-Prop $c 'created_at' }; if (-not $when) { $when = Get-Prop $c 'submittedAt' }
        $where = ''
        if (Get-Prop $c 'path') { $where = " on ``$($c.path):$($c.line)``" }
        $state = Get-Prop $c 'state'; if ($state) { $where += " [$state]" }
        [void]$sb.AppendLine("#### $login - $when$where")
        [void]$sb.AppendLine([string]$c.body)
        [void]$sb.AppendLine('')
    }
    if ($skipped) { [void]$sb.AppendLine("_($skipped comment(s) from non-trusted authors omitted)_") }
    return $sb.ToString()
}

function Get-TaskContext($Task) {
    $R = $script:Cfg.repository
    $sb = New-Object System.Text.StringBuilder
    [void]$sb.AppendLine("# Worker context - run $RunId")
    [void]$sb.AppendLine("Collected $((Get-Date).ToUniversalTime().ToString('o')). Trusted actors: $(@($script:Cfg.task_policy.trusted_actors) -join ', ').")
    [void]$sb.AppendLine('')
    if ($Task.kind -eq 'fix') {
        $pr = Invoke-GhJson @('pr', 'view', "$($Task.pr)", '--repo', $R, '--json',
            'number,title,body,url,state,headRefName,baseRefName,headRefOid,labels,closingIssuesReferences,comments,reviews,statusCheckRollup')
        $Task.head_oid = $pr.headRefOid
        $linked = @($pr.closingIssuesReferences | Where-Object { $_ } | ForEach-Object { $_.number })
        if ($linked.Count -gt 0) { $Task.issue = [int]$linked[0] }
        elseif ($pr.body -match '(?i)(closes|fixes|resolves|refs)\s+#(\d+)') { $Task.issue = [int]$Matches[2] }
        [void]$sb.AppendLine("## Pull request #$($pr.number): $($pr.title)")
        [void]$sb.AppendLine("$($pr.url) - state $($pr.state) - head ``$($pr.headRefName)`` @ $($pr.headRefOid) - base ``$($pr.baseRefName)``")
        [void]$sb.AppendLine(''); [void]$sb.AppendLine('### PR body'); [void]$sb.AppendLine([string]$pr.body)
        [void]$sb.AppendLine(''); [void]$sb.AppendLine('### CI status')
        foreach ($c in @($pr.statusCheckRollup | Where-Object { $_ })) {
            [void]$sb.AppendLine("- $(Get-Prop $c 'name'): $(Get-Prop $c 'status') / $(Get-Prop $c 'conclusion')")
        }
        [void]$sb.AppendLine(''); [void]$sb.AppendLine((Format-Comments $pr.comments 'PR conversation comments (oldest first)'))
        [void]$sb.AppendLine((Format-Comments $pr.reviews 'PR reviews'))
        $inline = Invoke-GhJson @('api', "repos/$R/pulls/$($Task.pr)/comments?per_page=100")
        [void]$sb.AppendLine((Format-Comments $inline 'Inline review comments'))
        $diff = Invoke-Gh @('pr', 'diff', "$($Task.pr)", '--repo', $R)
        $max = [int]$script:Cfg.task_policy.max_context_chars
        if ($diff.Length -gt $max) { $diff = $diff.Substring(0, $max) + "`n... [diff truncated at $max chars; use gh pr diff]" }
        [void]$sb.AppendLine('### PR diff'); [void]$sb.AppendLine('```diff'); [void]$sb.AppendLine($diff); [void]$sb.AppendLine('```')
    }
    $is = $null
    if ($Task.issue) {
        try { $is = Invoke-GhJson @('issue', 'view', "$($Task.issue)", '--repo', $R, '--json', 'number,title,body,url,state,labels,comments') }
        catch {
            if ($Task.kind -ne 'fix') { throw }
            Write-Log 'WARN' 'linked_issue_unreadable' "Issue #$($Task.issue) could not be read; continuing with the PR context only"
            [void]$sb.AppendLine("## Linked Issue #$($Task.issue): could not be read by the worker")
        }
    }
    if ($is) {
        [void]$sb.AppendLine("## Issue #$($is.number): $($is.title)")
        [void]$sb.AppendLine("$($is.url) - state $($is.state) - labels: $((Get-LabelNames $is) -join ', ')")
        [void]$sb.AppendLine(''); [void]$sb.AppendLine('### Issue body'); [void]$sb.AppendLine([string]$is.body)
        [void]$sb.AppendLine(''); [void]$sb.AppendLine((Format-Comments $is.comments 'Issue comments (oldest first)'))
    }
    $text = $sb.ToString()
    $max2 = 2 * [int]$script:Cfg.task_policy.max_context_chars
    if ($text.Length -gt $max2) { $text = $text.Substring(0, $max2) + "`n... [context truncated]" }
    return $text
}

function New-Prompt($Task, [string]$ContextPath) {
    $tplPath = Resolve-From $script:ToolsDir $script:Cfg.claude.prompt_template
    if (-not (Test-Path -LiteralPath $tplPath)) { Stop-Worker $EXIT_CONFIG "prompt template not found: $tplPath" }
    $tpl = [IO.File]::ReadAllText($tplPath, $Utf8)
    $issueText = '(none)'; if ($Task.issue) { $issueText = "$($Task.issue)" }
    if ($Task.kind -eq 'fix') {
        $prRef = "#$($Task.pr) (branch ``$($Task.branch)``)"
        $rule = "Work on the existing PR branch ``$($Task.branch)`` only; push new commits to it."
        $instr = @"
**Fix loop for PR #$($Task.pr).** The PR has the label ``agent:changes-requested``.
1. Check out ``$($Task.branch)`` and pull it with ``--ff-only``. Re-read the latest PR diff, PR comments, review comments and CI status in the context file. Use ``gh pr view`` / ``gh pr checks`` if you need fresher data.
2. Make **only** the changes the review requests: the blocking items first, then the non-blocking items the review asks for. Nothing else.
3. Test, fix, retest. Commit, then push to the same branch. Do not open a new PR.
4. Reply on the PR to every review item: what you changed, or why no change was needed.
5. Keep the PR body accurate (``gh pr edit --body-file``) if the change affects it.
"@
    } else {
        $prRef = '(none yet: create one)'
        $pat = $script:Cfg.branch_pattern.Replace('{issue}', "$($Task.issue)")
        $rule = "Create a branch from ``$($script:Cfg.default_branch)`` whose name matches ``$pat`` (e.g. ``feat/$($Task.issue)-short-slug``)."
        $instr = @"
**Implement Issue #$($Task.issue).** The Issue has the labels ``agent:ready`` and the owner's approval label.
1. Read the Issue's scope, acceptance criteria, dependencies and constraints. If a dependency is not merged, or the Issue would need an owner decision (Section 4), stop.
2. Before adding much code, check whether the Issue asks for a design-only step first. If it does, deliver that and stop at review.
3. Implement inside the scope, with tests. Update the docs.
4. Open a PR to ``$($script:Cfg.default_branch)`` with ``Closes #$($Task.issue)`` (or ``Refs #$($Task.issue)`` if the owner decides completion), including the PR sections and the **Next-step Proposal**.
"@
    }
    $map = @{
        '{{RUN_ID}}' = $RunId; '{{REPOSITORY}}' = $script:Cfg.repository; '{{TASK_KIND}}' = $Task.kind
        '{{ISSUE_NUMBER}}' = $issueText; '{{PR_REF}}' = $prRef; '{{DEFAULT_BRANCH}}' = $script:Cfg.default_branch
        '{{BRANCH_RULE}}' = $rule; '{{CONTEXT_PATH}}' = $ContextPath; '{{TASK_INSTRUCTIONS}}' = $instr
    }
    foreach ($k in $map.Keys) { $tpl = $tpl.Replace($k, [string]$map[$k]) }
    if ($tpl -match '\{\{[A-Z_]+\}\}') { Stop-Worker $EXIT_CONFIG "prompt template has unknown placeholder $($Matches[0])" }
    return $tpl
}

# ------------------------------------------------------------------ Claude

function Resolve-Claude {
    $cmd = [string]$script:Cfg.claude.command
    $app = Get-Command $cmd -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($app) { return @{ file = $app.Source; prefix = @() } }
    $scr = Get-Command $cmd -CommandType ExternalScript -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($scr) {
        $host_ = (Get-Process -Id $PID).Path
        return @{ file = $host_; prefix = @('-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', $scr.Source) }
    }
    return $null
}

function Quote-Arg([string]$a) { if ($a -match '[\s"]') { return '"' + ($a -replace '"', '\"') + '"' } return $a }

function Invoke-Claude([string]$PromptPath) {
    $c = $script:Cfg.claude
    $settings = [ordered]@{ permissions = [ordered]@{ defaultMode = $c.permission_mode; allow = @($c.allowed_tools); deny = @($c.disallowed_tools) } }
    $settingsPath = Join-Path $script:RunDir 'claude-settings.json'
    [IO.File]::WriteAllText($settingsPath, ($settings | ConvertTo-Json -Depth 5), $Utf8)
    $args_ = @('-p', '--output-format', 'json', '--permission-mode', $c.permission_mode, '--settings', $settingsPath, '--no-session-persistence')
    if ($c.model) { $args_ += @('--model', [string]$c.model) }
    if ($c.max_budget_usd) { $args_ += @('--max-budget-usd', [string]$c.max_budget_usd) }
    $exe = Resolve-Claude
    $all = @($exe.prefix) + $args_
    $stdout = Join-Path $script:RunDir 'claude-stdout.txt'; $stderr = Join-Path $script:RunDir 'claude-stderr.txt'
    Write-Log 'INFO' 'claude_start' ([ordered]@{ file = $exe.file; timeout_minutes = [int]$c.timeout_minutes })
    $p = Start-Process -FilePath $exe.file -ArgumentList (($all | ForEach-Object { Quote-Arg $_ }) -join ' ') `
        -WorkingDirectory $script:Root -RedirectStandardInput $PromptPath -RedirectStandardOutput $stdout `
        -RedirectStandardError $stderr -NoNewWindow -PassThru
    $null = $p.Handle   # cache the handle now; otherwise Windows PowerShell 5.1 reports an empty ExitCode
    $ms = [int]$c.timeout_minutes * 60 * 1000
    $timedOut = $false
    if (-not $p.WaitForExit($ms)) {
        $timedOut = $true
        Write-Log 'ERROR' 'claude_timeout' "terminating the Claude process tree started by this run (pid $($p.Id))"
        # Only the child started by this run is terminated (never by name, never other workers).
        if ($env:OS -eq 'Windows_NT') { [void](Invoke-Tool 'taskkill.exe' @('/PID', "$($p.Id)", '/T', '/F')) } else { try { $p.Kill() } catch { } }
        [void]$p.WaitForExit(30000)
    } else { $p.WaitForExit() }
    $rc = $null; try { $rc = $p.ExitCode } catch { }
    $out = ''; if (Test-Path -LiteralPath $stdout) { $out = [IO.File]::ReadAllText($stdout, $Utf8) }
    foreach ($f in @($stdout, $stderr)) {
        if (Test-Path -LiteralPath $f) { [IO.File]::WriteAllText($f, (ConvertTo-Redacted ([IO.File]::ReadAllText($f, $Utf8))), $Utf8) }
    }
    return @{ rc = $rc; timed_out = $timedOut; stdout = $out }
}

function Get-AgentResult([string]$Stdout) {
    $text = $Stdout
    try { $j = $Stdout | ConvertFrom-Json; if ($j -and (Get-Prop $j 'result')) { $text = [string]$j.result } } catch { }
    $ms = [regex]::Matches($text, '(?s)```agent-result\s*(\{.*?\})\s*```')
    if ($ms.Count -eq 0) { return $null }
    try { return ($ms[$ms.Count - 1].Groups[1].Value | ConvertFrom-Json) } catch { return $null }
}

function Add-LocalExclude {
    # The worker's own state (logs, runs, lock) lives inside project_root. Keep it out of `git status`
    # via the repository-local .git/info/exclude (never committed), independent of .gitignore.
    $gitDir = (Invoke-Git @('rev-parse', '--git-common-dir')).Out.Trim()
    if (-not [IO.Path]::IsPathRooted($gitDir)) { $gitDir = Join-Path $script:Root $gitDir }
    $excl = Join-Path $gitDir 'info\exclude'
    if (-not (Test-Path -LiteralPath (Split-Path -Parent $excl))) { New-Item -ItemType Directory -Path (Split-Path -Parent $excl) -Force | Out-Null }
    $have = @(); if (Test-Path -LiteralPath $excl) { $have = @([IO.File]::ReadAllLines($excl)) }
    $bs = [string][char]92   # backslash
    $rootFull = [IO.Path]::GetFullPath($script:Root).TrimEnd($bs, '/')
    foreach ($p in @($script:Cfg.log_directory, $script:Cfg.run_directory, $script:Cfg.lock_file)) {
        $full = Resolve-From $script:Root $p
        if (-not $full.StartsWith($rootFull, [StringComparison]::OrdinalIgnoreCase)) { continue }
        $rel = '/' + $full.Substring($rootFull.Length).TrimStart($bs, '/').Replace($bs, '/')
        if ($have -notcontains $rel) { [IO.File]::AppendAllText($excl, "$rel`n", $Utf8); $have += $rel }
    }
}

# ------------------------------------------------------------------ verification

function Get-RemoteSha([string]$Ref) {
    $r = Invoke-Git @('ls-remote', 'origin', $Ref) -AllowFail
    if ($r.Code -ne 0 -or [string]::IsNullOrWhiteSpace($r.Out)) { return $null }
    return ($r.Out -split '\s+')[0]
}

function Test-TaskOutcome($Task, $Result, [string]$MainBefore) {
    $fail = New-Object System.Collections.ArrayList
    $L = $script:Cfg.labels
    $mainAfter = Get-RemoteSha "refs/heads/$($script:Cfg.default_branch)"
    if ($mainAfter -ne $MainBefore) { [void]$fail.Add("default branch '$($script:Cfg.default_branch)' changed on origin during the run ($MainBefore -> $mainAfter)") }
    $st = Invoke-Git @('status', '--porcelain')
    $script:Run.git_status = $(if ([string]::IsNullOrWhiteSpace($st.Out)) { 'clean' } else { 'dirty' })
    if ($script:Run.git_status -ne 'clean') { [void]$fail.Add('working tree is not clean after the run (uncommitted changes)') }
    if ($null -eq $Result) { [void]$fail.Add('no agent-result block in the Claude output'); return ,$fail }
    if (@('review') -notcontains $Result.status) { return ,$fail }   # blocked/owner_decision handled by caller

    $branch = [string]$Result.branch
    $script:Run.branch = $branch
    if ($Task.kind -eq 'fix') {
        if ($branch -ne $Task.branch) { [void]$fail.Add("reported branch '$branch' differs from PR head '$($Task.branch)'") }
    } else {
        $pat = $script:Cfg.branch_pattern.Replace('{issue}', "$($Task.issue)")
        if ($branch -notmatch $pat) { [void]$fail.Add("branch '$branch' does not match $pat") }
    }
    if ($branch -eq $script:Cfg.default_branch) { [void]$fail.Add('work was reported on the default branch') }
    if (-not (Get-RemoteSha "refs/heads/$branch")) { [void]$fail.Add("branch '$branch' not found on origin (not pushed)") }

    $prNum = [int](Get-Prop $Result 'pr')
    if ($Task.kind -eq 'fix') { $prNum = [int]$Task.pr }
    if ($prNum -le 0) { [void]$fail.Add('no PR number reported') }
    else {
        $script:Run.pr = $prNum
        $pr = Invoke-GhJson @('pr', 'view', "$prNum", '--repo', $script:Cfg.repository, '--json', 'number,state,headRefName,baseRefName,body,mergedAt,headRefOid')
        if ($pr.state -ne 'OPEN') { [void]$fail.Add("PR #$prNum is $($pr.state), expected OPEN") }
        if ($pr.mergedAt) { [void]$fail.Add("PR #$prNum was merged - the worker never merges") }
        if ($pr.headRefName -ne $branch) { [void]$fail.Add("PR #$prNum head '$($pr.headRefName)' differs from '$branch'") }
        if ($pr.baseRefName -ne $script:Cfg.default_branch) { [void]$fail.Add("PR #$prNum base is '$($pr.baseRefName)'") }
        if ($Task.kind -eq 'implement') {
            if ($pr.body -notmatch "#$($Task.issue)\b") { [void]$fail.Add("PR body does not reference #$($Task.issue)") }
            if ($script:Cfg.task_policy.require_next_step_proposal -and ($pr.body -notmatch '(?m)^##\s+Next-step Proposal')) {
                [void]$fail.Add('PR body lacks the "## Next-step Proposal" section')
            }
        } elseif ($Task.head_oid -and $pr.headRefOid -eq $Task.head_oid) {
            Write-Log 'WARN' 'fix_without_new_commit' "PR #$prNum head unchanged; Claude reported no code change needed"
        }
    }
    $tests = Get-Prop $Result 'tests'
    if ($null -eq $tests -or [int](Get-Prop $tests 'passed') -le 0) { [void]$fail.Add('no passing test run reported') }
    elseif ([int](Get-Prop $tests 'failed') -gt 0) { [void]$fail.Add("tests reported failing: $($tests.failed)") }
    return ,$fail
}

# ------------------------------------------------------------------ main cycle

function Invoke-Cycle {
    $script:Cfg = Read-WorkerConfig $ConfigPath
    $script:ToolsDir = Split-Path -Parent ((Resolve-Path -LiteralPath $ConfigPath).Path)
    $script:Root = Resolve-From $script:ToolsDir $script:Cfg.project_root
    $script:IsDry = [bool]($DryRun -or $script:Cfg.dry_run)
    $Run.dry_run = $script:IsDry
    Open-Log (Resolve-From $script:Root $script:Cfg.log_directory)
    $script:RunDir = Resolve-From $script:Root (Join-Path $script:Cfg.run_directory $RunId)
    Write-Log 'INFO' 'cycle_start' ([ordered]@{ dry_run = $script:IsDry; root = $script:Root; repository = $script:Cfg.repository })

    $lock = Enter-Lock (Resolve-From $script:Root $script:Cfg.lock_file) ([int]$script:Cfg.lock_stale_minutes)
    if (-not $lock.acquired) { $Run.result = 'lock_held'; return $EXIT_OK }

    # prerequisites
    $script:Gh = [string]$script:Cfg.gh_command; $script:Git = [string]$script:Cfg.git_command
    if (-not (Test-Command $script:Gh)) { Stop-Worker $EXIT_PREREQ "GitHub CLI not found ('$($script:Gh)')" }
    if (-not (Test-Command $script:Git)) { Stop-Worker $EXIT_PREREQ "git not found ('$($script:Git)')" }
    $auth = Invoke-Tool $script:Gh @('auth', 'status')
    if ($auth.Code -ne 0) { Stop-Worker $EXIT_PREREQ 'gh is not authenticated (run: gh auth login)' }
    $claudeOk = [bool](Resolve-Claude)
    if (-not $claudeOk) {
        if ($script:IsDry) { Write-Log 'WARN' 'claude_unavailable' "Claude Code CLI '$($script:Cfg.claude.command)' not found (dry-run continues)" }
        else { Stop-Worker $EXIT_PREREQ "Claude Code CLI '$($script:Cfg.claude.command)' not found" }
    }

    # repository identity
    $repo = Invoke-GhJson @('repo', 'view', $script:Cfg.repository, '--json', 'nameWithOwner,visibility,defaultBranchRef')
    if ($repo.nameWithOwner -ne $script:Cfg.repository) { Stop-Worker $EXIT_PREREQ "repository mismatch: $($repo.nameWithOwner)" }
    if ($script:Cfg.require_private_repository -and $repo.visibility -ne 'PRIVATE') { Stop-Worker $EXIT_PREREQ "repository is $($repo.visibility); worker requires PRIVATE" }
    if ($repo.defaultBranchRef.name -ne $script:Cfg.default_branch) { Stop-Worker $EXIT_PREREQ "default branch is '$($repo.defaultBranchRef.name)', config says '$($script:Cfg.default_branch)'" }
    if (-not (Test-Path -LiteralPath $script:Root)) { Stop-Worker $EXIT_PREREQ "project_root not found: $($script:Root)" }
    $inside = Invoke-Git @('rev-parse', '--is-inside-work-tree') -AllowFail
    if ($inside.Code -ne 0) { Stop-Worker $EXIT_PREREQ "project_root is not a git work tree: $($script:Root)" }
    $origin = (Invoke-Git @('remote', 'get-url', 'origin') -AllowFail).Out.Trim()
    $pattern = Get-Prop $script:Cfg 'expected_remote_pattern'
    if ($pattern -and ($origin -notmatch $pattern)) { Stop-Worker $EXIT_PREREQ "origin remote '$origin' does not match expected_remote_pattern" }

    $L = $script:Cfg.labels
    # crash recovery: a stale lock that recorded a task means that run died mid-task
    if ($lock.recovered_task) {
        $t = $lock.recovered_task
        Write-Log 'WARN' 'previous_run_crashed' ([ordered]@{ task = $t })
        $kind = $(if ($t.kind -eq 'fix') { 'pr' } else { 'issue' })
        Set-Labels $kind ([int]$t.number) @($L.blocked) @($L.working)
        Add-Comment $kind ([int]$t.number) "**Agent worker:** a previous worker run ended without completing this task (stale lock recovered by run ``$RunId``). Marked ``$($L.blocked)``. Please inspect the branch / PR state before re-labelling."
    }

    Invoke-Housekeeping

    # concurrency guard: never start while anything is still marked working
    $busy = Get-OpenItems $L.working
    $busyList = @($busy.issues) + @($busy.prs)
    if ($busyList.Count -gt 0) {
        $nums = ($busyList | ForEach-Object { "#$($_.number)" }) -join ', '
        if ($script:IsDry -and $lock.recovered_task) { Write-Log 'INFO' 'dry_run_busy_after_recovery' $nums }
        Write-Log 'WARN' 'working_label_present' "$nums carries '$($L.working)' without an active worker run; not starting new work (owner: inspect, then relabel)"
        $Run.result = 'busy_orphan'; return $EXIT_OK
    }

    $task = Select-Task
    if ($null -eq $task) { Write-Log 'INFO' 'no_task' 'nothing labelled for the worker'; $Run.result = 'no_task'; return $EXIT_OK }
    $Run.action = $task.kind; $Run.issue = $task.issue; $Run.pr = $task.pr; $Run.branch = $task.branch
    Write-Log 'INFO' 'task_selected' $task

    $context = Get-TaskContext $task
    $Run.issue = $task.issue
    $ctxPath = Join-Path $script:RunDir 'context.md'
    $prompt = New-Prompt $task $ctxPath

    if ($script:IsDry) {
        $kindLabel = $(if ($task.kind -eq 'fix') { "PR #$($task.pr)" } else { "Issue #$($task.issue)" })
        $plan = @(
            "1. label $kindLabel : -$($(if ($task.kind -eq 'fix') { $L.changes_requested } else { $L.ready })) +$($L.working)",
            "2. write context ($($context.Length) chars) + prompt ($($prompt.Length) chars) to $($script:RunDir)",
            "3. run Claude Code headless (timeout $($script:Cfg.claude.timeout_minutes) min, permission mode $($script:Cfg.claude.permission_mode))",
            "4. verify: default branch unchanged on origin, clean tree, branch rule, PR open+unmerged, tests passed$(if ($task.kind -eq 'implement') { ', Next-step Proposal' })",
            "5. label -> $($L.review) (or $($L.blocked) [+ $($L.owner_decision)]), comment summary, log"
        )
        Write-Host ''; Write-Host '=== DRY RUN: planned actions ==='; $plan | ForEach-Object { Write-Host $_ }
        $preview = $prompt; if ($preview.Length -gt 4000) { $preview = $preview.Substring(0, 4000) + "`n... [prompt preview truncated]" }
        Write-Host ''; Write-Host '=== DRY RUN: Claude prompt preview ==='; Write-Host $preview
        Write-Log 'INFO' 'dry_run_plan' ([ordered]@{ task = $task; plan = $plan; prompt_chars = $prompt.Length; context_chars = $context.Length })
        $Run.result = 'dry_run'
        return $EXIT_OK
    }

    # ---- real run
    Add-LocalExclude
    $st = Invoke-Git @('status', '--porcelain')
    if (-not [string]::IsNullOrWhiteSpace($st.Out)) { Stop-Worker $EXIT_PREREQ 'project_root has uncommitted changes; the worker needs a clean dedicated checkout' }
    [void](Invoke-Git @('fetch', 'origin', '--prune'))
    [void](Invoke-Git @('switch', $script:Cfg.default_branch))
    [void](Invoke-Git @('merge', '--ff-only', "origin/$($script:Cfg.default_branch)"))
    $mainBefore = Get-RemoteSha "refs/heads/$($script:Cfg.default_branch)"

    New-Item -ItemType Directory -Path $script:RunDir -Force | Out-Null
    [IO.File]::WriteAllText($ctxPath, $context, $Utf8)
    $promptPath = Join-Path $script:RunDir 'prompt.md'
    [IO.File]::WriteAllText($promptPath, $prompt, $Utf8)

    $itemKind = $(if ($task.kind -eq 'fix') { 'pr' } else { 'issue' })
    $fromLabel = $(if ($task.kind -eq 'fix') { $L.changes_requested } else { $L.ready })
    Update-LockTask $task
    Set-Labels $itemKind $task.number @($L.working) @($fromLabel)
    Add-Comment $itemKind $task.number "**Agent worker:** started run ``$RunId`` ($($task.kind)). Labels are managed by the worker until it finishes."

    $cl = Invoke-Claude $promptPath
    $Run.claude_rc = $cl.rc
    $result = Get-AgentResult $cl.stdout
    Write-Log 'INFO' 'claude_finished' ([ordered]@{ rc = $cl.rc; timed_out = $cl.timed_out; result = $result })
    $failures = Test-TaskOutcome $task $result $mainBefore
    if ($cl.timed_out) { [void]$failures.Insert(0, "Claude run timed out after $($script:Cfg.claude.timeout_minutes) min") }
    elseif ($cl.rc -ne 0) { [void]$failures.Insert(0, "Claude exited with code $($cl.rc)") }

    $status = $(if ($result) { [string]$result.status } else { 'failed' })
    $prNum = $(if ($Run.pr) { [int]$Run.pr } else { 0 })
    $summary = ''; if ($result) { $summary = [string](Get-Prop $result 'summary') }
    $body = "**Agent worker run ``$RunId``** - task: $($task.kind)`n`n- Claude status: ``$status`` (exit code $($cl.rc))`n- Branch: ``$($Run.branch)```n- PR: $(if ($prNum) { "#$prNum" } else { 'none' })`n- Git status after run: $($Run.git_status)`n"
    if ($result -and (Get-Prop $result 'tests')) { $body += "- Tests: ``$($result.tests.command)`` - passed $($result.tests.passed), failed $($result.tests.failed)`n" }
    if ($summary) { $body += "`n> $summary`n" }

    if ($status -eq 'owner_decision') {
        $reason = [string](Get-Prop $result 'owner_decision_reason')
        Set-Labels $itemKind $task.number @($L.blocked, $L.owner_decision) @($L.working)
        if ($prNum -and $itemKind -eq 'issue') { Set-Labels 'pr' $prNum @($L.blocked, $L.owner_decision) @() }
        Add-Comment $itemKind $task.number ($body + "`n**Owner decision required:** $reason`n`nThe worker stopped. After deciding, the owner relabels (``$($L.ready)`` / ``$($L.changes_requested)``).")
        $Run.result = 'owner_decision'; return $EXIT_TASK
    }
    if ($status -ne 'review' -or $failures.Count -gt 0) {
        Set-Labels $itemKind $task.number @($L.blocked) @($L.working)
        $list = ($failures | ForEach-Object { "- $_" }) -join "`n"
        Add-Comment $itemKind $task.number ($body + "`n**Blocked** - the worker's verification did not pass:`n$list`n`nNo merge happened. Please inspect, then relabel.")
        $Run.result = "blocked:$status"; return $EXIT_TASK
    }
    if ($itemKind -eq 'issue') {
        Set-Labels 'issue' $task.number @($L.review) @($L.working)
        Set-Labels 'pr' $prNum @($L.review) @()
    } else {
        Set-Labels 'pr' $task.number @($L.review) @($L.working)
    }
    Add-Comment 'pr' $prNum ($body + "`nVerified by the worker: default branch unchanged, tree clean, branch rule, PR open and unmerged, tests reported green. Ready for independent review (``$($L.review)``). **Not merged** - owner decision.")
    $Run.result = 'review'
    return $EXIT_OK
}

$code = $EXIT_UNEXPECTED
try {
    $cycleOut = @(Invoke-Cycle)
    $code = [int]$cycleOut[-1]     # last value is the exit code; anything else is stray pipeline output
} catch {
    if ($_.Exception.Data.Contains('WorkerExitCode')) {
        $code = [int]$_.Exception.Data['WorkerExitCode']
        $Run.result = "exit:$code"
        Write-Log 'ERROR' 'worker_exit' $_.Exception.Message
    } else {
        $code = $EXIT_UNEXPECTED
        $Run.result = 'unexpected_error'
        Write-Log 'ERROR' 'unexpected_error' ("$($_.Exception.Message) @ line $($_.InvocationInfo.ScriptLineNumber)")
    }
} finally {
    Exit-Lock
    $Run.exit_code = $code
    $Run.finished_utc = (Get-Date).ToUniversalTime().ToString('o')
    Write-Log 'INFO' 'cycle_summary' $Run
    if (-not $script:LogFile) {
        # config failed before the log directory was known: fall back to a user-local directory
        try { Open-Log (Join-Path ([IO.Path]::GetTempPath()) 'orbital-edge-agent-logs') } catch { }
    }
}
exit $code
