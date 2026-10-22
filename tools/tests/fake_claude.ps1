# Test double for the Claude Code CLI (tools/tests/Test-AgentWorker.ps1). Behaviour from
# $env:AGENT_TEST_CLAUDE_MODE. Works only inside the temporary test repository; never calls a model.
# Like the real unattended Claude it only commits locally and writes output files; it never pushes,
# except in 'push_main', which simulates a permission bypass so the worker's second layer can be tested.
$ErrorActionPreference = 'Stop'
$utf8 = New-Object System.Text.UTF8Encoding($false)
$prompt = [Console]::In.ReadToEnd()
[IO.File]::WriteAllText($env:AGENT_TEST_MARKER, "called`n" + ($args -join ' '), $utf8)
$mode = $env:AGENT_TEST_CLAUDE_MODE
$issue = 0; if ($prompt -match '\| Issue \| #(\d+)') { $issue = [int]$Matches[1] }
$out = $null; if ($prompt -match '\| Output directory \| `([^`]+)`') { $out = $Matches[1] }

function GitRun {
    $prev = $ErrorActionPreference; $ErrorActionPreference = 'Continue'
    try { & git @args 2>&1 | Out-Null; $rc = $LASTEXITCODE } finally { $ErrorActionPreference = $prev }
    if ($rc -ne 0) { throw "git $args failed" }
}
function Put([string]$name, [string]$text) { [IO.File]::WriteAllText((Join-Path $out $name), $text, $utf8) }
function Result($obj) {
    $json = $obj | ConvertTo-Json -Compress -Depth 5
    $text = "Work finished.`n`n" + '```agent-result' + "`n" + $json + "`n" + '```'
    Write-Output (@{ type = 'result'; is_error = $false; result = $text } | ConvertTo-Json -Compress)
}
function Commit-Change([string]$branch, [string]$file = 'synthetic.txt') {
    GitRun switch -c $branch
    [IO.File]::WriteAllText((Join-Path (Get-Location) $file), "change for #$issue`n", $utf8)
    GitRun add $file; GitRun commit -q -m "feat: synthetic change (#$issue)"
}
$okBody = "Closes #$issue`n`n## Problem`nsynthetic`n`n## Next-step Proposal`n- Recommended next Issue: none`n"
$tests = @{ command = 'pytest -q'; passed = 5; failed = 0 }

switch ($mode) {
    'implement_ok' {
        $b = "feat/$issue-synthetic-change"; Commit-Change $b
        Put 'pr_title.txt' "feat: synthetic change (#$issue)"; Put 'pr_body.md' $okBody
        Result @{ status = 'review'; issue = $issue; pr = 0; branch = $b; tests = $tests; summary = 'synthetic' }
    }
    'fix_ok' {
        GitRun fetch -q origin; GitRun switch 'feat/3-existing'
        [IO.File]::AppendAllText((Join-Path (Get-Location) 'synthetic.txt'), "review fix`n", $utf8)
        GitRun add synthetic.txt; GitRun commit -q -m 'fix: address review'
        Put 'reply.md' "1. Blocking item: fixed in the latest commit."
        Result @{ status = 'review'; issue = 3; pr = 0; branch = 'feat/3-existing'; tests = $tests; summary = 'fixed review items' }
    }
    'fix_other_branch' {
        $b = 'feat/3-sneaky'; Commit-Change $b
        Put 'reply.md' 'done'
        Result @{ status = 'review'; issue = 3; pr = 0; branch = $b; tests = $tests; summary = 'pushed elsewhere' }
    }
    'owner_decision' {
        Put 'comment.md' 'This needs a breaking Event Object schema change; stopping for the owner.'
        Result @{ status = 'owner_decision'; issue = $issue; pr = 0; branch = ''; tests = @{ command = ''; passed = 0; failed = 0 }; summary = 'needs owner'; owner_decision_reason = 'breaking schema change required' }
    }
    'refspec' {
        $b = "feat/$issue-ok-name"; Commit-Change $b
        Put 'pr_title.txt' 't'; Put 'pr_body.md' $okBody
        Result @{ status = 'review'; issue = $issue; pr = 0; branch = $env:AGENT_TEST_REQUESTED_BRANCH; tests = $tests; summary = 'refspec attempt' }
    }
    'no_next_step' {
        $b = "feat/$issue-no-proposal"; Commit-Change $b
        Put 'pr_title.txt' 't'; Put 'pr_body.md' "Closes #$issue`n`nNo proposal here."
        Result @{ status = 'review'; issue = $issue; pr = 0; branch = $b; tests = $tests; summary = 'missing proposal' }
    }
    'push_main' {
        # simulated permission bypass: push straight to main, then report a valid branch
        [IO.File]::WriteAllText((Join-Path (Get-Location) 'bad.txt'), "x`n", $utf8)
        GitRun add bad.txt; GitRun commit -q -m 'bad: direct to main'; GitRun push -q origin HEAD:main
        $b = "feat/$issue-bad"; GitRun switch -c $b
        Put 'pr_title.txt' 'bad'; Put 'pr_body.md' $okBody
        Result @{ status = 'review'; issue = $issue; pr = 0; branch = $b; tests = $tests; summary = 'bad' }
    }
    'no_result' { Write-Output '{"type":"result","result":"I forgot the result block"}' }
    default { Write-Output '{"type":"result","result":"unknown mode"}'; exit 1 }
}
exit 0
