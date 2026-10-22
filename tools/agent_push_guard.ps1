<#
.SYNOPSIS
  Fail-closed push guard for the agent worker (dot-sourced by tools/agent_worker.ps1 and the tests).

.DESCRIPTION
  In unattended mode Claude Code cannot push at all (every `git push` is denied). After Claude has
  finished, the worker pushes the feature branch through Invoke-AgentGuardedPush, which:
    1. accepts only a plain branch name (never a refspec): rejects ':', '+', leading '-', 'refs/', 'HEAD',
       '..', '~', '^', '?', '*', '[', '\', '@{', whitespace, trailing '/' or '.lock';
    2. requires <type>/<issue>-<slug> with type in feat|fix|docs|chore|refactor|test|perf, the issue number
       of the current task, and for fix tasks exactly the PR head branch; never the default branch;
    3. requires the local branch to exist and to be a fast-forward of the remote branch (no force);
    4. builds the refspec itself: refs/heads/<branch>:refs/heads/<branch>;
    5. pushes with --no-verify and an empty core.hooksPath (no repository hooks run), no --force;
    6. confirms the remote branch now points at the local commit.
  The worker additionally verifies after every run that the remote default branch did not move.
#>

$script:AgentBranchTypes = @('feat', 'fix', 'docs', 'chore', 'refactor', 'test', 'perf')

function Invoke-GuardGit([string]$GitExe, [string]$RepoRoot, [string[]]$Arguments) {
    $prev = $ErrorActionPreference
    $ErrorActionPreference = 'Continue'
    $errFile = [IO.Path]::GetTempFileName()
    try {
        $global:LASTEXITCODE = 0
        $out = & $GitExe -C $RepoRoot @Arguments 2> $errFile
        $code = $LASTEXITCODE
    } finally { $ErrorActionPreference = $prev }
    $err = [IO.File]::ReadAllText($errFile); Remove-Item -LiteralPath $errFile -Force
    return [pscustomobject]@{ Code = $code; Out = ((@($out) | ForEach-Object { "$_" }) -join "`n").Trim(); Err = $err.Trim() }
}

function Test-AgentBranchName {
    param([string]$Requested, [int]$Issue = 0, [string]$ExactBranch = '', [string]$DefaultBranch = 'main')
    $fail = { param($why) return [pscustomobject]@{ Ok = $false; Reason = $why; Branch = $null } }
    if ([string]::IsNullOrWhiteSpace($Requested)) { return & $fail 'empty branch' }
    $b = $Requested
    if ($b -match '\s') { return & $fail 'whitespace in branch' }
    if ($b.StartsWith('-')) { return & $fail 'option-like branch (leading -)' }
    if ($b.StartsWith('+')) { return & $fail 'force refspec (+) is not allowed' }
    if ($b.Contains(':')) { return & $fail 'refspec (:) is not allowed; only a plain branch name' }
    if ($b -match '^(refs/|HEAD$|HEAD[/@~^])' -or $b -eq 'HEAD') { return & $fail 'refs/ or HEAD is not allowed' }
    foreach ($bad in @('..', '~', '^', '?', '*', '[', '\', '@{', '//')) { if ($b.Contains($bad)) { return & $fail "forbidden sequence '$bad'" } }
    if ($b.EndsWith('/') -or $b.EndsWith('.lock') -or $b.EndsWith('.')) { return & $fail 'invalid branch ending' }
    if ($b -ieq $DefaultBranch -or $b -ieq "refs/heads/$DefaultBranch") { return & $fail "the default branch '$DefaultBranch' is never pushed" }
    $types = ($script:AgentBranchTypes -join '|')
    $issuePart = $(if ($Issue -gt 0) { "$Issue" } else { '[0-9]+' })
    if ($b -cnotmatch "^($types)/$issuePart-[a-z0-9][a-z0-9._-]*$") {
        return & $fail "branch must match <type>/$issuePart-<slug> (type: $($script:AgentBranchTypes -join ', '); lowercase slug)"
    }
    if ($ExactBranch -and $b -cne $ExactBranch) { return & $fail "fix tasks may only push the PR head branch '$ExactBranch'" }
    return [pscustomobject]@{ Ok = $true; Reason = 'ok'; Branch = $b }
}

function Invoke-AgentGuardedPush {
    param(
        [Parameter(Mandatory)][string]$GitExe,
        [Parameter(Mandatory)][string]$RepoRoot,
        [Parameter(Mandatory)][AllowEmptyString()][string]$Requested,
        [int]$Issue = 0,
        [string]$ExactBranch = '',
        [string]$DefaultBranch = 'main',
        [string]$Remote = 'origin',
        [Parameter(Mandatory)][string]$EmptyHooksDir
    )
    $res = [ordered]@{ ok = $false; reason = ''; branch = $null; local_sha = $null; remote_before = $null; remote_after = $null }
    $name = Test-AgentBranchName -Requested $Requested -Issue $Issue -ExactBranch $ExactBranch -DefaultBranch $DefaultBranch
    if (-not $name.Ok) { $res.reason = "rejected: $($name.Reason)"; return [pscustomobject]$res }
    $b = $name.Branch; $res.branch = $b

    $fmt = Invoke-GuardGit $GitExe $RepoRoot @('check-ref-format', '--branch', $b)
    if ($fmt.Code -ne 0) { $res.reason = 'rejected: git check-ref-format failed'; return [pscustomobject]$res }
    $local = Invoke-GuardGit $GitExe $RepoRoot @('rev-parse', '--verify', '--quiet', "refs/heads/$b")
    if ($local.Code -ne 0 -or -not $local.Out) { $res.reason = "rejected: local branch '$b' does not exist"; return [pscustomobject]$res }
    $res.local_sha = $local.Out

    $ls = Invoke-GuardGit $GitExe $RepoRoot @('ls-remote', '--heads', $Remote, "refs/heads/$b")
    if ($ls.Code -ne 0) { $res.reason = "rejected: cannot read remote ($($ls.Err))"; return [pscustomobject]$res }
    if ($ls.Out) {
        $res.remote_before = ($ls.Out -split '\s+')[0]
        $f = Invoke-GuardGit $GitExe $RepoRoot @('fetch', '--no-tags', '--quiet', $Remote, "refs/heads/$b")
        if ($f.Code -ne 0) { $res.reason = 'rejected: cannot fetch the remote branch for the fast-forward check'; return [pscustomobject]$res }
        $anc = Invoke-GuardGit $GitExe $RepoRoot @('merge-base', '--is-ancestor', $res.remote_before, $res.local_sha)
        if ($anc.Code -ne 0) { $res.reason = 'rejected: not a fast-forward of the remote branch (force push is never used)'; return [pscustomobject]$res }
        if ($res.remote_before -eq $res.local_sha) { $res.ok = $true; $res.reason = 'up to date (nothing to push)'; $res.remote_after = $res.remote_before; return [pscustomobject]$res }
    }

    if (-not (Test-Path -LiteralPath $EmptyHooksDir)) { New-Item -ItemType Directory -Path $EmptyHooksDir -Force | Out-Null }
    $refspec = "refs/heads/${b}:refs/heads/${b}"   # built here, never taken from the caller
    $push = Invoke-GuardGit $GitExe $RepoRoot @('-c', "core.hooksPath=$EmptyHooksDir", 'push', '--no-verify', '--porcelain', $Remote, $refspec)
    if ($push.Code -ne 0) { $res.reason = "push failed: $($push.Err)"; return [pscustomobject]$res }
    $after = Invoke-GuardGit $GitExe $RepoRoot @('ls-remote', '--heads', $Remote, "refs/heads/$b")
    $res.remote_after = ($after.Out -split '\s+')[0]
    if ($res.remote_after -ne $res.local_sha) { $res.reason = 'remote branch does not point at the pushed commit'; return [pscustomobject]$res }
    $res.ok = $true; $res.reason = 'pushed'
    return [pscustomobject]$res
}
