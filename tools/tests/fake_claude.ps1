# Test double for the Claude Code CLI (tools/tests/Test-AgentWorker.ps1). Behaviour from
# $env:AGENT_TEST_CLAUDE_MODE. Works only inside the temporary test repository; never calls a model.
$ErrorActionPreference = 'Stop'
$utf8 = New-Object System.Text.UTF8Encoding($false)
$prompt = [Console]::In.ReadToEnd()
[IO.File]::WriteAllText($env:AGENT_TEST_MARKER, "called`n" + ($args -join ' '), $utf8)
$mode = $env:AGENT_TEST_CLAUDE_MODE
$issue = 0; if ($prompt -match '\| Issue \| #(\d+)') { $issue = [int]$Matches[1] }

function GitRun {
    $prev = $ErrorActionPreference; $ErrorActionPreference = 'Continue'
    try { & git @args 2>&1 | Out-Null; $rc = $LASTEXITCODE } finally { $ErrorActionPreference = $prev }
    if ($rc -ne 0) { throw "git $args failed" }
}
function State { return [IO.File]::ReadAllText($env:AGENT_TEST_STATE, $utf8) | ConvertFrom-Json }
function Save($s) { [IO.File]::WriteAllText($env:AGENT_TEST_STATE, ($s | ConvertTo-Json -Depth 20), $utf8) }
function Result($obj) {
    $json = $obj | ConvertTo-Json -Compress -Depth 5
    $text = "Work finished.`n`n" + '```agent-result' + "`n" + $json + "`n" + '```'
    Write-Output (@{ type = 'result'; is_error = $false; result = $text } | ConvertTo-Json -Compress)
}

switch ($mode) {
    'implement_ok' {
        $branch = "feat/$issue-synthetic-change"
        GitRun switch -c $branch
        [IO.File]::WriteAllText((Join-Path (Get-Location) 'synthetic.txt'), "change for #$issue`n", $utf8)
        GitRun add synthetic.txt; GitRun commit -q -m "feat: synthetic change (#$issue)"; GitRun push -q -u origin $branch
        $s = State
        $s.prs = @($s.prs) + @([pscustomobject]@{ number = 900; title = 'synthetic'; state = 'OPEN'; headRefName = $branch; baseRefName = 'main'
            headRefOid = 'x'; mergedAt = $null; url = 'https://example.invalid/pr/900'; labels = @(); comments = @(); reviews = @()
            statusCheckRollup = @(); closingIssuesReferences = @([pscustomobject]@{ number = $issue })
            body = "Closes #$issue`n`n## Next-step Proposal`n- Recommended next Issue: none" })
        Save $s
        Result @{ status = 'review'; issue = $issue; pr = 900; branch = $branch; tests = @{ command = 'pytest -q'; passed = 5; failed = 0 }; summary = 'synthetic' }
    }
    'fix_ok' {
        $s = State; $pr = @($s.prs) | Where-Object { $_.number -eq 14 }
        GitRun fetch -q origin; GitRun switch $pr.headRefName
        [IO.File]::AppendAllText((Join-Path (Get-Location) 'synthetic.txt'), "review fix`n", $utf8)
        GitRun add synthetic.txt; GitRun commit -q -m 'fix: address review'; GitRun push -q origin $pr.headRefName
        Result @{ status = 'review'; issue = 3; pr = 14; branch = $pr.headRefName; tests = @{ command = 'pytest -q'; passed = 5; failed = 0 }; summary = 'fixed review items' }
    }
    'owner_decision' {
        Result @{ status = 'owner_decision'; issue = $issue; pr = 0; branch = ''; tests = @{ command = ''; passed = 0; failed = 0 }; summary = 'needs owner'; owner_decision_reason = 'breaking schema change required' }
    }
    'push_main' {
        $branch = "feat/$issue-bad"
        [IO.File]::WriteAllText((Join-Path (Get-Location) 'bad.txt'), "x`n", $utf8)
        GitRun add bad.txt; GitRun commit -q -m 'bad: direct to main'; GitRun push -q origin HEAD:main
        GitRun switch -c $branch; GitRun push -q -u origin $branch
        $s = State
        $s.prs = @($s.prs) + @([pscustomobject]@{ number = 901; title = 'bad'; state = 'OPEN'; headRefName = $branch; baseRefName = 'main'
            headRefOid = 'y'; mergedAt = $null; url = 'x'; labels = @(); comments = @(); reviews = @(); statusCheckRollup = @()
            closingIssuesReferences = @(); body = "Closes #$issue`n## Next-step Proposal`n-" })
        Save $s
        Result @{ status = 'review'; issue = $issue; pr = 901; branch = $branch; tests = @{ command = 'pytest'; passed = 1; failed = 0 }; summary = 'bad' }
    }
    'no_result' { Write-Output '{"type":"result","result":"I forgot the result block"}' }
    default { Write-Output '{"type":"result","result":"unknown mode"}'; exit 1 }
}
exit 0
