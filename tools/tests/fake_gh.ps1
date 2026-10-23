# Test double for the GitHub CLI used by tools/tests/Test-AgentWorker.ps1.
# State: JSON file in $env:AGENT_TEST_STATE. Every call is appended to $env:AGENT_TEST_CALLS.
# Never contacts GitHub.
$ErrorActionPreference = 'Stop'
$argv = @($args | ForEach-Object { "$_" })
for ($try = 0; $try -lt 20; $try++) {
    try { [IO.File]::AppendAllText($env:AGENT_TEST_CALLS, ($argv -join ' ') + "`n", (New-Object System.Text.UTF8Encoding($false))); break }
    catch { Start-Sleep -Milliseconds 50 }
}

$utf8 = New-Object System.Text.UTF8Encoding($false)
$state = [IO.File]::ReadAllText($env:AGENT_TEST_STATE, $utf8) | ConvertFrom-Json

function Write-GhErr([string]$m) {
    # error stream (captured by the worker's 2> redirection when this script runs in-process, like gh.exe stderr)
    $prev = $ErrorActionPreference; $ErrorActionPreference = 'Continue'; Write-Error $m; $ErrorActionPreference = $prev
}
function Save-State { [IO.File]::WriteAllText($env:AGENT_TEST_STATE, ($state | ConvertTo-Json -Depth 20), $utf8) }

# Failure injection ($env:AGENT_TEST_GH_FAIL = JSON list of {match, times, apply, msg}):
#   apply=false -> fail without changing state; apply=true -> change state, then report an error
#   (the server accepted the request but the client saw a failure).
$script:FailAfter = $null
if ($env:AGENT_TEST_GH_FAIL) {
    $line = $argv -join ' '
    if (-not $state.PSObject.Properties['fail_counts']) { $state | Add-Member -NotePropertyName fail_counts -NotePropertyValue ([pscustomobject]@{}) }
    foreach ($rule in @($env:AGENT_TEST_GH_FAIL | ConvertFrom-Json)) {
        if ($line -notmatch $rule.match) { continue }
        $used = 0; if ($state.fail_counts.PSObject.Properties[$rule.match]) { $used = [int]$state.fail_counts.($rule.match) }
        if ($used -ge [int]$rule.times) { continue }
        if ($state.fail_counts.PSObject.Properties[$rule.match]) { $state.fail_counts.($rule.match) = $used + 1 }
        else { $state.fail_counts | Add-Member -NotePropertyName $rule.match -NotePropertyValue 1 }
        Save-State
        if ($rule.apply) { $script:FailAfter = [string]$rule.msg } else { Write-GhErr ([string]$rule.msg); exit 1 }
        break
    }
}
function Done { if ($script:FailAfter) { Write-GhErr ($script:FailAfter); exit 1 }; exit 0 }
function Opt([string]$name) { $i = [Array]::IndexOf($argv, $name); if ($i -ge 0 -and $i + 1 -lt $argv.Count) { return $argv[$i + 1] } return $null }
function Opts([string]$name) { $r = @(); for ($i = 0; $i -lt $argv.Count - 1; $i++) { if ($argv[$i] -eq $name) { $r += $argv[$i + 1] } } return $r }
function Emit($obj) { Write-Output (ConvertTo-Json -InputObject $obj -Depth 20 -Compress) }
function HasLabel($item, [string]$l) { return [bool](@($item.labels) | Where-Object { $_.name -eq $l }) }
function Find([string]$kind, [int]$n) { return @($state.$kind) | Where-Object { $_.number -eq $n } | Select-Object -First 1 }

$cmd = "$($argv[0]) $($argv[1])"
switch -Regex ($cmd) {
    '^auth status' { if ($state.auth_ok) { exit 0 } Write-GhErr ('not logged in'); exit 1 }
    '^repo view' { Emit $state.repo; exit 0 }
    '^(issue|pr) list' {
        $kind = $(if ($argv[0] -eq 'issue') { 'issues' } else { 'prs' })
        $label = Opt '--label'; $st = (Opt '--state'); $head = Opt '--head'
        $want = $(if ($st -eq 'merged') { 'MERGED' } else { 'OPEN' })
        $r = @(@($state.$kind) | Where-Object { $_.state -eq $want -and (-not $label -or (HasLabel $_ $label)) -and (-not $head -or $_.headRefName -eq $head) })
        Emit $r; exit 0
    }
    '^(issue|pr) view' {
        $kind = $(if ($argv[0] -eq 'issue') { 'issues' } else { 'prs' })
        $it = Find $kind ([int]$argv[2]); if (-not $it) { Write-GhErr ('not found'); exit 1 }
        Emit $it; exit 0
    }
    '^pr diff' { Write-Output "diff --git a/README.md b/README.md`n+synthetic change"; exit 0 }
    '^pr checks' { Write-Output "ci`tpass"; exit 0 }
    '^api ' {
        $path = $argv[1]
        if ($path -match 'issues/(\d+)/events') { $e = $state.events.PSObject.Properties[$Matches[1]]; if ($e) { Emit @($e.Value) } else { Emit @() }; exit 0 }
        if ($path -match 'pulls/(\d+)/comments') { $e = $state.inline.PSObject.Properties[$Matches[1]]; if ($e) { Emit @($e.Value) } else { Emit @() }; exit 0 }
        Emit @(); exit 0
    }
    '^pr create' {
        $n = 900; foreach ($x in @($state.prs)) { if ($x -and $x.number -ge $n) { $n = $x.number + 1 } }
        $head = Opt '--head'; $base = Opt '--base'
        $body = [IO.File]::ReadAllText((Opt '--body-file'), $utf8)
        $state.prs = @($state.prs) + @([pscustomobject]@{ number = $n; title = (Opt '--title'); body = $body; state = 'OPEN'
            headRefName = $head; baseRefName = $base; headRefOid = 'new'; mergedAt = $null; url = "https://example.invalid/pull/$n"
            labels = @(); comments = @(); reviews = @(); statusCheckRollup = @(); closingIssuesReferences = @() })
        Save-State; Write-Output "https://example.invalid/pull/$n"; Done
    }
    '^(issue|pr) edit' {
        $kind = $(if ($argv[0] -eq 'issue') { 'issues' } else { 'prs' })
        $it = Find $kind ([int]$argv[2]); if (-not $it) { exit 1 }
        $bf = Opt '--body-file'; if ($bf) { $it.body = [IO.File]::ReadAllText($bf, $utf8) }
        $names = New-Object System.Collections.ArrayList
        foreach ($l in @($it.labels)) { [void]$names.Add($l.name) }
        foreach ($l in (Opts '--remove-label')) { $names.Remove($l) }
        foreach ($l in (Opts '--add-label')) { if (-not $names.Contains($l)) { [void]$names.Add($l) } }
        $it.labels = @($names | ForEach-Object { [pscustomobject]@{ name = $_ } })
        Save-State; Done
    }
    '^(issue|pr) comment' {
        $kind = $(if ($argv[0] -eq 'issue') { 'issues' } else { 'prs' })
        $it = Find $kind ([int]$argv[2]); if (-not $it) { exit 1 }
        $body = [IO.File]::ReadAllText((Opt '--body-file'), $utf8)
        $it.comments = @($it.comments) + @([pscustomobject]@{ author = [pscustomobject]@{ login = 'agent-worker' }; body = $body; createdAt = (Get-Date).ToString('o') })
        Save-State; Done
    }
    default { Write-GhErr ("fake gh: unsupported command '$cmd'"); exit 2 }
}
