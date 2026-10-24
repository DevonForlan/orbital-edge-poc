<#
.SYNOPSIS
  Install / inspect / remove the Windows Scheduled Task that runs tools/agent_worker.ps1 every minute.

.DESCRIPTION
  Default (no switch): PREVIEW ONLY. Prints the task definition and validates paths; changes nothing.
  -Register    creates or updates the task for the current user (requires the owner's decision).
  -Unregister  removes the task.
  -Status      shows the task state, last result and the result of the latest worker cycle.
  -ShowAction  prints the task definition as JSON (read-only; used by the tests).

  The task (Issue #20, owner decision B on PR #22):
    * runs %SystemRoot%\System32\conhost.exe --headless "<powershell.exe>" -NoProfile -NonInteractive
      -ExecutionPolicy Bypass -WindowStyle Hidden -File agent_worker.ps1 -ConfigPath ... -LocalConfigPath ...
      conhost.exe --headless creates the console session without a window, so the per-minute start shows no flash.
      MEASURED_LOCAL_RESULT on the owner's machine (Windows 11 build 26300); not a documented, guaranteed
      Microsoft interface - see docs/AGENT_WORKFLOW.md section 10a for the compatibility notes and rollback.
    * every 1 minute, indefinitely, as the current user with LogonType Interactive
      (runs while the user is logged on, including when the screen is locked; no password stored)
    * MultipleInstances = IgnoreNew (second guard in addition to the worker's own lock)
    * ExecutionTimeLimit = Claude timeout + 30 min
  LastTaskResult reflects the conhost launch, not the worker's exit code (measured); -Status therefore also
  reads the worker's own cycle_summary from .agent/logs. It does NOT change power, sleep, hibernate or lid settings.
#>
[CmdletBinding(DefaultParameterSetName = 'Preview')]
param(
    [string]$TaskName = 'OrbitalEdgeAgentWorker',
    [string]$ConfigPath = '',
    [string]$LocalConfigPath = '',
    [Parameter(ParameterSetName = 'Register')][switch]$Register,
    [Parameter(ParameterSetName = 'Unregister')][switch]$Unregister,
    [Parameter(ParameterSetName = 'Status')][switch]$Status,
    [Parameter(ParameterSetName = 'ShowAction')][switch]$ShowAction
)
$ErrorActionPreference = 'Stop'
$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path   # $PSScriptRoot is empty in param defaults on 5.1
if (-not $ConfigPath) { $ConfigPath = Join-Path $ScriptDir 'agent_worker_config.json' }
$worker = Join-Path $ScriptDir 'agent_worker.ps1'
if (-not (Test-Path -LiteralPath $worker)) { throw "worker not found: $worker" }
if (-not (Test-Path -LiteralPath $ConfigPath)) { throw "config not found: $ConfigPath" }
$ConfigPath = (Resolve-Path -LiteralPath $ConfigPath).Path
$utf8 = New-Object System.Text.UTF8Encoding($false)
$cfg = [IO.File]::ReadAllText($ConfigPath, $utf8) | ConvertFrom-Json
if (-not $LocalConfigPath) { $LocalConfigPath = Join-Path (Split-Path -Parent $ConfigPath) 'agent_worker_config.local.json' }
$local = $null
if (Test-Path -LiteralPath $LocalConfigPath) {
    $LocalConfigPath = (Resolve-Path -LiteralPath $LocalConfigPath).Path
    $local = [IO.File]::ReadAllText($LocalConfigPath, $utf8) | ConvertFrom-Json
}
$timeout = [int]$cfg.claude.timeout_minutes
if ($local -and $local.PSObject.Properties['claude'] -and $local.claude.PSObject.Properties['timeout_minutes']) { $timeout = [int]$local.claude.timeout_minutes }
$timeoutMin = $timeout + 30
$effectiveDry = $true
if ($local -and $local.PSObject.Properties['dry_run']) { $effectiveDry = [bool]$local.dry_run }
$user = "$env:USERDOMAIN\$env:USERNAME"

# Task action (single definition, used by -ShowAction, the preview and -Register).
# conhost.exe --headless instead of a script host or a bare powershell.exe: a console program started by Task
# Scheduler gets a visible console before -WindowStyle Hidden takes effect; a headless conhost never shows one.
# The PowerShell command line is the one the worker always used.
$hostExe = Join-Path $env:SystemRoot 'System32\conhost.exe'
$psExe = Join-Path $env:SystemRoot 'System32\WindowsPowerShell\v1.0\powershell.exe'
$arg = "--headless `"$psExe`" -NoProfile -NonInteractive -ExecutionPolicy Bypass -WindowStyle Hidden -File `"$worker`" -ConfigPath `"$ConfigPath`" -LocalConfigPath `"$LocalConfigPath`""
$definition = [ordered]@{
    task_name = $TaskName; program = $hostExe; arguments = $arg; working_directory = $ScriptDir
    user = $user; logon_type = 'Interactive'; run_level = 'Limited'; interval_minutes = 1
    multiple_instances = 'IgnoreNew'; execution_time_limit_minutes = $timeoutMin; hidden = $true
}
# Compatibility guard (assumption, see docs/AGENT_WORKFLOW.md 10a): conhost --headless belongs to the ConPTY-era console
# host (Windows 10 1809, build 17763, and later). Validated only on the owner's machine (Windows 11 build 26300).
$build = [int](Get-ItemProperty 'HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion' -ErrorAction SilentlyContinue).CurrentBuild
$MinBuild = 17763

if ($ShowAction) { $definition | ConvertTo-Json; exit 0 }

function Get-LastWorkerCycle {
    # The worker's own JSON-lines log is the authoritative result of a cycle (LastTaskResult only covers the launch).
    if (-not ($local -and $local.PSObject.Properties['project_root'])) { return $null }
    $logDir = Join-Path ([string]$local.project_root) '.agent\logs'
    if (-not (Test-Path -LiteralPath $logDir)) { return $null }
    $f = Get-ChildItem -LiteralPath $logDir -Filter 'worker-*.log' | Sort-Object LastWriteTime | Select-Object -Last 1
    if (-not $f) { return $null }
    $last = $null
    try {
        $fs = [IO.File]::Open($f.FullName, 'Open', 'Read', 'ReadWrite')
        try { $text = (New-Object IO.StreamReader($fs, $utf8)).ReadToEnd() } finally { $fs.Close() }
        foreach ($line in ($text -split "`n")) { if ($line -match '"event":"cycle_summary"') { $last = $line } }
    } catch { return $null }
    if (-not $last) { return [pscustomobject]@{ log = $f.Name; result = '(cycle still running or incomplete)' } }
    $d = ($last | ConvertFrom-Json).data
    return [pscustomobject]@{ log = $f.Name; result = $d.result; exit_code = $d.exit_code; finished_utc = $d.finished_utc }
}

if ($Status) {
    $t = Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue
    if (-not $t) { Write-Host "Task '$TaskName' is not installed."; exit 0 }
    $i = Get-ScheduledTaskInfo -TaskName $TaskName
    $w = Get-LastWorkerCycle
    [pscustomobject]@{ Task = $TaskName; State = $t.State; LastRun = $i.LastRunTime; LastResult = $i.LastTaskResult; NextRun = $i.NextRunTime
                       Program = $t.Actions[0].Execute; Arguments = $t.Actions[0].Arguments
                       MatchesRepository = (($t.Actions[0].Execute -eq $hostExe) -and ($t.Actions[0].Arguments -eq $arg))
                       LastWorkerCycle = $(if ($w) { "$($w.result) (exit $($w.exit_code)) $($w.finished_utc) [$($w.log)]" } else { '(no worker log found)' })
                       Note = 'LastResult = launch result of conhost --headless; the worker result is LastWorkerCycle' } | Format-List
    exit 0
}
if ($Unregister) {
    if (Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue) {
        Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false
        Write-Host "Removed scheduled task '$TaskName'."
    } else { Write-Host "Task '$TaskName' is not installed." }
    exit 0
}

Write-Host "Task name      : $TaskName"
Write-Host "Runs as        : $user (LogonType Interactive: only while logged on; works when locked; no stored password)"
Write-Host "Program        : $hostExe  (--headless: no console window)"
Write-Host "Arguments      : $arg"
Write-Host "Schedule       : every 1 minute, indefinitely (MultipleInstances=IgnoreNew)"
Write-Host "Time limit     : $timeoutMin min per run"
Write-Host "Windows build  : $build (conhost --headless validated on 26300; minimum assumed $MinBuild)"
Write-Host "Local config   : $(if ($local) { $LocalConfigPath } else { "MISSING ($LocalConfigPath)" })"
Write-Host "project_root   : $(if ($local -and $local.PSObject.Properties['project_root']) { $local.project_root } else { '(not set - dry-run only)' })"
Write-Host "Effective dry_run : $effectiveDry  (false only via the local override, after the manual pilot)"
Write-Host "Power settings : unchanged (see docs/AGENT_WORKFLOW.md section 'Windows requirements')"

if (-not $Register) {
    Write-Host ''
    Write-Host 'PREVIEW ONLY - nothing was installed. Re-run with -Register to create the task.'
    exit 0
}

# Fail closed: an unattended task needs an explicit dedicated checkout in the local override.
$problems = @()
if (-not $local) { $problems += "local config missing: copy agent_worker_config.local.example.json to $LocalConfigPath" }
else {
    if ($local.dedicated_checkout -ne $true) { $problems += 'local config must set "dedicated_checkout": true' }
    $pr = [string]$local.project_root
    if (-not $pr -or -not [IO.Path]::IsPathRooted($pr)) { $problems += 'local config must set an absolute "project_root"' }
    elseif (-not (Test-Path -LiteralPath (Join-Path $pr '.git'))) { $problems += "project_root is not a git checkout: $pr" }
    else {
        $bs = [string][char]92
        $home_ = [IO.Path]::GetFullPath((Split-Path -Parent $ScriptDir)).TrimEnd($bs)
        $prFull = [IO.Path]::GetFullPath($pr).TrimEnd($bs)
        if ($prFull -ieq $home_ -or $prFull.StartsWith($home_ + $bs, [StringComparison]::OrdinalIgnoreCase) -or
            $home_.StartsWith($prFull + $bs, [StringComparison]::OrdinalIgnoreCase)) {
            $problems += "project_root must be separate from the checkout that runs the worker ($home_)"
        }
    }
}
if (-not (Test-Path -LiteralPath $hostExe)) { $problems += "console host not found: $hostExe" }
if (-not (Test-Path -LiteralPath $psExe)) { $problems += "Windows PowerShell not found: $psExe" }
if ($build -and $build -lt $MinBuild) { $problems += "Windows build $build is older than $MinBuild; conhost --headless is not expected to work (see docs/AGENT_WORKFLOW.md 10a)" }
if ($problems.Count) {
    Write-Host ''; Write-Host 'NOT REGISTERED:'; $problems | ForEach-Object { Write-Host "  - $_" }
    exit 2
}

$action = New-ScheduledTaskAction -Execute $definition.program -Argument $definition.arguments -WorkingDirectory $definition.working_directory
$trigger = New-ScheduledTaskTrigger -Once -At ((Get-Date).AddMinutes(1)) -RepetitionInterval (New-TimeSpan -Minutes $definition.interval_minutes)
$principal = New-ScheduledTaskPrincipal -UserId $user -LogonType Interactive -RunLevel Limited
$settings = New-ScheduledTaskSettingsSet -MultipleInstances IgnoreNew -StartWhenAvailable `
    -ExecutionTimeLimit (New-TimeSpan -Minutes $timeoutMin) -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -Hidden
Register-ScheduledTask -TaskName $TaskName -Action $action -Trigger $trigger -Principal $principal -Settings $settings `
    -Description 'Orbital Edge agent worker (one cycle per run; see docs/AGENT_WORKFLOW.md). Never merges.' -Force | Out-Null
Write-Host "Registered scheduled task '$TaskName'. Check with: tools\install_agent_task.ps1 -Status"
