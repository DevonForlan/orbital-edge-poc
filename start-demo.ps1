<#
.SYNOPSIS
    One-click local demo of the Orbital Edge PoC (Windows PowerShell 5.1 or later).

.DESCRIPTION
    Runs a fast happy-path demo and opens the dashboard:
      1. checks Python (3.11 or later);
      2. uses poc\.venv (creates it and installs poc\requirements-lock.txt only when needed);
      3. replays scenario S01 end to end (simulated space hop -> loopback webhooks -> acknowledgments)
         into a temporary workspace outside the repository;
      4. builds the offline dashboard from that fresh timeline and opens it in the default browser.

    Local, controlled proof of concept: the space hop is a simulation, delivery runs over loopback only,
    no external service, endpoint, Docker, cloud access or webhook secret is needed (the replay generates
    its own throw-away secrets in memory). Committed evidence under reports\ is never modified.

.PARAMETER NoOpen
    Generate the dashboard but do not open the browser.

.PARAMETER SkipReplay
    Skip the replay and use the committed S01 timeline (reports\e2e\S01) for a near-instant dashboard.

.PARAMETER Reset
    Delete only the temporary demo workspace (%TEMP%\oe-demo) before running.

.EXAMPLE
    ./start-demo.ps1
    ./start-demo.ps1 -SkipReplay -NoOpen
#>
[CmdletBinding()]
param(
    [switch]$NoOpen,
    [switch]$SkipReplay,
    [switch]$Reset
)

$ErrorActionPreference = 'Stop'
$script:Stage = 'startup'
$script:Log = $null
$Root = $PSScriptRoot
$Poc = Join-Path $Root 'poc'
$VenvPy = Join-Path $Root 'poc\.venv\Scripts\python.exe'
$TempBase = $env:TEMP
if ([string]::IsNullOrEmpty($TempBase)) { $TempBase = [IO.Path]::GetTempPath() }
$Demo = Join-Path $TempBase 'oe-demo'

function Write-Log([string]$Text) {
    if ($script:Log) {
        Add-Content -LiteralPath $script:Log -Value ("[{0}] {1}" -f (Get-Date -Format 'HH:mm:ss'), $Text) -Encoding UTF8
    }
}

function Say([string]$Text) {
    Write-Host $Text
    Write-Log $Text
}

function Start-Stage([string]$Name) {
    $script:Stage = $Name
    Say ("==> {0}" -f $Name)
}

function Quote-Arg([string]$Arg) {
    if ($Arg -eq '') { return '""' }
    if ($Arg -notmatch '[\s"]') { return $Arg }
    $s = $Arg -replace '(\\*)"', '$1$1\"'
    $s = $s -replace '(\\+)$', '$1$1'
    return '"' + $s + '"'
}

function Invoke-Native {
    # Runs one program, captures stdout / stderr into the log, throws on a non-zero exit code
    # unless -AllowFail is given. Redirection is done with .NET so that Windows PowerShell 5.1 does not
    # turn native stderr output into errors.
    param([string]$Exe, [string[]]$ArgList, [string]$WorkDir, [switch]$AllowFail)
    $psi = New-Object System.Diagnostics.ProcessStartInfo
    $psi.FileName = $Exe
    $psi.Arguments = (($ArgList | ForEach-Object { Quote-Arg $_ }) -join ' ')
    $psi.WorkingDirectory = $WorkDir
    $psi.UseShellExecute = $false
    $psi.RedirectStandardOutput = $true
    $psi.RedirectStandardError = $true
    $psi.CreateNoWindow = $true
    $psi.StandardOutputEncoding = [Text.Encoding]::UTF8
    $psi.StandardErrorEncoding = [Text.Encoding]::UTF8
    $psi.EnvironmentVariables['PYTHONIOENCODING'] = 'utf-8'
    $psi.EnvironmentVariables['PYTHONUTF8'] = '1'
    $psi.EnvironmentVariables['PIP_DISABLE_PIP_VERSION_CHECK'] = '1'
    $p = New-Object System.Diagnostics.Process
    $p.StartInfo = $psi
    [void]$p.Start()
    $outTask = $p.StandardOutput.ReadToEndAsync()
    $errTask = $p.StandardError.ReadToEndAsync()
    $p.WaitForExit()
    $res = [pscustomobject]@{ Code = $p.ExitCode; Out = $outTask.Result; Err = $errTask.Result }
    Write-Log ('$ {0} {1}  (cwd {2})' -f $Exe, $psi.Arguments, $WorkDir)
    Write-Log ('exit code {0}' -f $res.Code)
    if ($res.Out) { Write-Log ("--- stdout ---`n" + $res.Out.TrimEnd()) }
    if ($res.Err) { Write-Log ("--- stderr ---`n" + $res.Err.TrimEnd()) }
    if ($res.Code -ne 0 -and -not $AllowFail) {
        $tail = (($res.Err + "`n" + $res.Out).Trim() -split "`r?`n" | Select-Object -Last 4) -join ' | '
        throw ("command failed (exit {0}): {1}" -f $res.Code, $tail)
    }
    return $res
}

function Find-Python {
    $candidates = @(@('py', '-3'), @('python'), @('python3'))
    foreach ($c in $candidates) {
        $cmd = Get-Command $c[0] -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
        if (-not $cmd) { continue }
        $pre = @()
        if ($c.Count -gt 1) { $pre = @($c[1..($c.Count - 1)]) }
        $r = Invoke-Native $cmd.Source ($pre + @('-c', 'import sys; print(sys.version_info[0] * 100 + sys.version_info[1])')) $Root -AllowFail
        $v = 0
        if ($r.Code -eq 0 -and [int]::TryParse($r.Out.Trim(), [ref]$v) -and $v -ge 311) {
            return [pscustomobject]@{ Exe = $cmd.Source; Pre = $pre; Version = ('{0}.{1}' -f [math]::Floor($v / 100), ($v % 100)) }
        }
    }
    return $null
}

function Test-Venv {
    if (-not (Test-Path -LiteralPath $VenvPy)) { return $false }
    $r = Invoke-Native $VenvPy @('-c', 'import orbital_edge, fastapi, uvicorn, httpx, jsonschema, pydantic') $Poc -AllowFail
    return ($r.Code -eq 0)
}

try {
    Set-Location -LiteralPath $Root

    # ---- workspace and log (outside the repository)
    if ($Reset -and (Test-Path -LiteralPath $Demo)) {
        if ($Demo -notlike '*oe-demo') { throw "refusing to reset an unexpected path: $Demo" }
        Remove-Item -LiteralPath $Demo -Recurse -Force
    }
    $LogDir = Join-Path $Demo 'logs'
    New-Item -ItemType Directory -Force -Path $LogDir | Out-Null
    $script:Log = Join-Path $LogDir ('start-demo-{0}.log' -f (Get-Date -Format 'yyyyMMdd-HHmmss'))
    Say 'Orbital Edge PoC - one-click demo (local controlled proof of concept)'
    Say ("repository root : {0}" -f $Root)
    Say ("demo workspace  : {0}" -f $Demo)
    Say ("LOG={0}" -f $script:Log)

    # ---- 1. Python
    Start-Stage 'check Python (3.11 or later)'
    $py = Find-Python
    if (-not $py) {
        throw 'Python 3.11 or later was not found. Install it from https://www.python.org/downloads/ (tick "Add python.exe to PATH"), then run this launcher again.'
    }
    Say ("Python {0}: {1}" -f $py.Version, $py.Exe)

    # ---- 2. virtual environment (poc\.venv)
    Start-Stage 'prepare poc\.venv'
    if (-not (Test-Path -LiteralPath $VenvPy)) {
        Say 'virtual environment not found: creating it (first run)'
        [void](Invoke-Native $py.Exe ($py.Pre + @('-m', 'venv', (Join-Path $Poc '.venv'))) $Poc)
    }
    if (Test-Venv) {
        Say 'virtual environment is ready (dependencies reused)'
    } else {
        Say 'installing poc\requirements-lock.txt and the package (needs PyPI access; a few minutes on the first run)'
        [void](Invoke-Native $VenvPy @('-m', 'pip', 'install', '-e', '.[dev]', '-c', 'requirements-lock.txt') $Poc)
        if (-not (Test-Venv)) { throw 'the virtual environment still fails to import the package after installation' }
        Say 'dependencies installed'
    }

    # ---- 3. replay S01 (or reuse the committed timeline)
    if ($SkipReplay) {
        Start-Stage 'use the committed S01 timeline (-SkipReplay)'
        $Timeline = Join-Path $Root 'reports\e2e\S01\timeline.json'
        $ReplayOut = Join-Path $Root 'reports\e2e\S01'
        if (-not (Test-Path -LiteralPath $Timeline)) { throw "committed timeline not found: $Timeline" }
    } else {
        Start-Stage 'replay S01 end to end (simulated space hop -> loopback webhooks -> acknowledgments)'
        $ReplayOut = Join-Path $Demo 'e2e'
        $r = Invoke-Native $VenvPy @('-m', 'orbital_edge.cli', 'e2e-replay', 'S01', '--out', $ReplayOut) $Poc
        $Timeline = Join-Path $ReplayOut 'S01\timeline.json'
        if (-not (Test-Path -LiteralPath $Timeline)) { throw "the replay did not produce a timeline: $Timeline" }
        try {
            $summary = $r.Out | ConvertFrom-Json
            $outcomes = ($summary.counts.events_by_outcome.PSObject.Properties | ForEach-Object { '{0} {1}' -f $_.Value, $_.Name }) -join ', '
            Say ("S01: {0} records -> {1}; audit chain valid: {2}" -f $summary.counts.records, $outcomes, $summary.audit_valid)
            if (-not $summary.audit_valid) { throw 'the replay reports an invalid audit chain' }
        } catch {
            if ($_.Exception.Message -like '*audit chain*') { throw }
            Write-Log ('could not parse the replay summary: ' + $_.Exception.Message)
        }
    }

    # ---- 4. dashboard from that timeline
    Start-Stage 'build the dashboard from the timeline'
    $Html = Join-Path $Demo 'dashboard.html'
    [void](Invoke-Native $VenvPy @('-m', 'orbital_edge.dashboard', '--timeline', $Timeline, '--out', $Html) $Poc)
    if (-not (Test-Path -LiteralPath $Html)) { throw "the dashboard was not written: $Html" }

    # ---- 5. check that the page carries the timeline data
    Start-Stage 'verify Event Queue / Event Detail data in the dashboard'
    $page = [IO.File]::ReadAllText($Html, [Text.Encoding]::UTF8)
    $tl = [IO.File]::ReadAllText($Timeline, [Text.Encoding]::UTF8) | ConvertFrom-Json
    $n = @($tl.events).Count
    $rows = [regex]::Matches($page, 'data-src="queue:[^"]*:event_id"').Count
    if ($n -lt 1) { throw 'the timeline contains no events' }
    foreach ($needle in @('Event Queue', 'Event Detail', $tl.events[0].event_id, $tl.events[$n - 1].event_id)) {
        if ($page.IndexOf($needle, [StringComparison]::Ordinal) -lt 0) { throw "the dashboard does not contain: $needle" }
    }
    if ($rows -ne $n) { throw "Event Queue rows ($rows) differ from timeline events ($n)" }
    Say ("dashboard OK: Event Queue lists {0} events, Event Detail sections present" -f $n)

    # ---- 6. open
    if ($NoOpen) {
        Say 'browser not opened (-NoOpen)'
    } else {
        Start-Stage 'open the dashboard in the default browser'
        Start-Process -FilePath $Html
    }

    Say ''
    Say 'DEMO OK'
    Say ("  replay output : {0}" -f $ReplayOut)
    Say ("  timeline      : {0}" -f $Timeline)
    Say ("  dashboard     : {0}" -f $Html)
    Say '  scope         : controlled local PoC - simulated space hop, loopback ground hop; not a flight, mission or TAS result'
    Say ("LOG={0}" -f $script:Log)
    exit 0
} catch {
    $msg = $_.Exception.Message
    Write-Log ("FAILED at stage '{0}': {1}" -f $script:Stage, $msg)
    Write-Host ''
    Write-Host 'DEMO FAILED' -ForegroundColor Red
    Write-Host ("  stage : {0}" -f $script:Stage)
    Write-Host ("  error : {0}" -f $msg)
    if ($script:Log) { Write-Host ("LOG={0}" -f $script:Log) } else { Write-Host '  (no log: the failure happened before the log was created)' }
    exit 1
}
