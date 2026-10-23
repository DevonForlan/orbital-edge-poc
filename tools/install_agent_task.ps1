<#
.SYNOPSIS
  Install / inspect / remove the Windows Scheduled Task that runs tools/agent_worker.ps1 every minute.

.DESCRIPTION
  Default (no switch): PREVIEW ONLY. Prints the task definition and validates paths; changes nothing.
  -Register    creates or updates the task for the current user (requires the owner's decision).
  -Unregister  removes the task.
  -Status      shows the task state and last result.

  The task:
    * runs wscript.exe //B //NoLogo agent_worker_launcher.vbs (GUI subsystem, no console), which starts
      powershell.exe -NoProfile -NonInteractive -ExecutionPolicy Bypass -WindowStyle Hidden -File agent_worker.ps1
      with a hidden window, waits for it and exits with the worker's exit code (Issue #20: no console flash).
      Worker stdout/stderr go to <repo>\.agent\launcher-logs\launcher-<yyyymmdd>.log.
    * every 1 minute, indefinitely, as the current user with LogonType Interactive
      (runs while the user is logged on, including when the screen is locked; no password stored)
    * MultipleInstances = IgnoreNew (second guard in addition to the worker's own lock)
    * ExecutionTimeLimit = Claude timeout + 30 min
  It does NOT change power, sleep, hibernate or lid settings (see docs/AGENT_WORKFLOW.md).
#>
[CmdletBinding(DefaultParameterSetName = 'Preview')]
param(
    [string]$TaskName = 'OrbitalEdgeAgentWorker',
    [string]$ConfigPath = '',
    [string]$LocalConfigPath = '',
    [Parameter(ParameterSetName = 'Register')][switch]$Register,
    [Parameter(ParameterSetName = 'Unregister')][switch]$Unregister,
    [Parameter(ParameterSetName = 'Status')][switch]$Status
)
$ErrorActionPreference = 'Stop'
$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path   # $PSScriptRoot is empty in param defaults on 5.1
if (-not $ConfigPath) { $ConfigPath = Join-Path $ScriptDir 'agent_worker_config.json' }
$worker = Join-Path $ScriptDir 'agent_worker.ps1'
if (-not (Test-Path -LiteralPath $worker)) { throw "worker not found: $worker" }
$launcher = Join-Path $ScriptDir 'agent_worker_launcher.vbs'
if (-not (Test-Path -LiteralPath $launcher)) { throw "launcher not found: $launcher" }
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
# wscript.exe (GUI subsystem) instead of powershell.exe: a console program started by Task Scheduler gets a visible
# console before -WindowStyle Hidden takes effect. The launcher runs the same powershell.exe command hidden.
$hostExe = Join-Path $env:SystemRoot 'System32\wscript.exe'
$launcherLogDir = Join-Path (Split-Path -Parent $ScriptDir) '.agent\launcher-logs'
$arg = "//B //NoLogo `"$launcher`" /worker:`"$worker`" /config:`"$ConfigPath`" /local:`"$LocalConfigPath`" /logdir:`"$launcherLogDir`""

if ($Status) {
    $t = Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue
    if (-not $t) { Write-Host "Task '$TaskName' is not installed."; exit 0 }
    $i = Get-ScheduledTaskInfo -TaskName $TaskName
    [pscustomobject]@{ Task = $TaskName; State = $t.State; LastRun = $i.LastRunTime; LastResult = $i.LastTaskResult; NextRun = $i.NextRunTime
                       Program = $t.Actions[0].Execute; Arguments = $t.Actions[0].Arguments; LauncherLogs = $launcherLogDir } | Format-List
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
Write-Host "Program        : $hostExe  (no console; launcher runs powershell.exe hidden)"
Write-Host "Arguments      : $arg"
Write-Host "Launcher logs  : $launcherLogDir  (worker stdout/stderr; worker JSON logs stay in .agent\logs)"
Write-Host "Schedule       : every 1 minute, indefinitely (MultipleInstances=IgnoreNew)"
Write-Host "Time limit     : $timeoutMin min per run"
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
if (-not (Test-Path -LiteralPath $hostExe)) { $problems += "Windows Script Host not found: $hostExe" }
foreach ($hive in 'HKLM', 'HKCU') {
    $wsh = Get-ItemProperty -Path "${hive}:\Software\Microsoft\Windows Script Host\Settings" -Name Enabled -ErrorAction SilentlyContinue
    if ($wsh -and "$($wsh.Enabled)" -eq '0') { $problems += "Windows Script Host is disabled ($hive ...\Windows Script Host\Settings Enabled=0); the launcher needs it" }
}
if ($problems.Count) {
    Write-Host ''; Write-Host 'NOT REGISTERED:'; $problems | ForEach-Object { Write-Host "  - $_" }
    exit 2
}

$action = New-ScheduledTaskAction -Execute $hostExe -Argument $arg -WorkingDirectory $ScriptDir
$trigger = New-ScheduledTaskTrigger -Once -At ((Get-Date).AddMinutes(1)) -RepetitionInterval (New-TimeSpan -Minutes 1)
$principal = New-ScheduledTaskPrincipal -UserId $user -LogonType Interactive -RunLevel Limited
$settings = New-ScheduledTaskSettingsSet -MultipleInstances IgnoreNew -StartWhenAvailable `
    -ExecutionTimeLimit (New-TimeSpan -Minutes $timeoutMin) -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -Hidden
Register-ScheduledTask -TaskName $TaskName -Action $action -Trigger $trigger -Principal $principal -Settings $settings `
    -Description 'Orbital Edge agent worker (one cycle per run; see docs/AGENT_WORKFLOW.md). Never merges.' -Force | Out-Null
Write-Host "Registered scheduled task '$TaskName'. Check with: tools\install_agent_task.ps1 -Status"
