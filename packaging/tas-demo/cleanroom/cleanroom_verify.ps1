<#
.SYNOPSIS
    Clean-room check of the portable Orbital Edge demo ZIP, the way an external recipient would use it.

.DESCRIPTION
    Copies ONLY the ZIP into a fresh folder outside the repository (the folder name contains a space and
    non-ASCII characters on purpose), extracts it there and runs the package with a sanitised environment:
    no Python, py launcher, Git or project paths on PATH, no PYTHON* variables, an unusable HTTP proxy, and
    OE_NO_PAUSE so the batch file does not wait for a key. It then checks the fresh replay, the rerun, the quick
    preview, the dashboard sections and numbers, that nothing under app\ or runtime\ changed, that no cache files
    were created, that every socket endpoint of an audited replay is loopback, the failure message of an
    incomplete folder, and the fallback when the package folder is not writable.

    This is a clean-room approximation on the current Windows machine (no Windows Sandbox / VM is available
    here); the report says what is and is not isolated.

.PARAMETER Zip         The ZIP to test.
.PARAMETER Work        Work folder (default: a new folder under %TEMP%).
.PARAMETER OpenBrowser Let the first fresh run call the default browser (otherwise --no-open is passed).
#>
[CmdletBinding()]
param([Parameter(Mandatory)][string]$Zip, [string]$Work, [switch]$OpenBrowser)

$ErrorActionPreference = 'Stop'
$failures = New-Object System.Collections.ArrayList
$report = [ordered]@{}
function Check([bool]$ok, [string]$what) {
    if ($ok) { Write-Host ("  PASS  {0}" -f $what) } else { Write-Host ("  FAIL  {0}" -f $what) -ForegroundColor Red; [void]$failures.Add($what) }
}

$here = Split-Path -Parent $MyInvocation.MyCommand.Path
if (-not $Work) { $Work = Join-Path $env:TEMP ('oe-cleanroom-{0}' -f ([guid]::NewGuid().ToString('N').Substring(0, 8))) }
$tail = [string]([char]0x6E2C) + [string]([char]0x8A66)
$Box = Join-Path $Work ('TAS ' + $tail + ' folder')
New-Item -ItemType Directory -Force -Path $Box | Out-Null
Copy-Item -LiteralPath $Zip -Destination (Join-Path $Box 'package.zip')
$sw = [Diagnostics.Stopwatch]::StartNew()
Expand-Archive -LiteralPath (Join-Path $Box 'package.zip') -DestinationPath (Join-Path $Box 'extracted') -Force
$report.extract_seconds = [math]::Round($sw.Elapsed.TotalSeconds, 1)
$Root = Join-Path $Box 'extracted\Orbital_Edge_PoC_Demo'
$Pkg = Join-Path $Root 'Windows'
Write-Host ("clean-room folder : {0}" -f $Box)
$report.zip_bytes = (Get-Item -LiteralPath $Zip).Length
$report.extracted_bytes = (Get-ChildItem -LiteralPath $Pkg -Recurse -File | Measure-Object Length -Sum).Sum
$report.extracted_files = (Get-ChildItem -LiteralPath $Pkg -Recurse -File | Measure-Object).Count

# ---- sanitised environment ------------------------------------------------------------------------------------
$sys32 = Join-Path $env:SystemRoot 'System32'
$cleanPath = "$sys32;$env:SystemRoot"
function New-CleanEnv([hashtable]$extra) {
    $d = @{}
    foreach ($k in [Environment]::GetEnvironmentVariables().Keys) {
        if ($k -match '^(PYTHON|VIRTUAL_ENV|CONDA|PIP_|GIT_|PIPENV|POETRY|UV_)') { continue }
        $d[$k] = [Environment]::GetEnvironmentVariable($k)
    }
    $d['PATH'] = $cleanPath
    foreach ($p in 'HTTP_PROXY', 'HTTPS_PROXY', 'ALL_PROXY', 'http_proxy', 'https_proxy', 'all_proxy') { $d[$p] = 'http://127.0.0.1:9' }
    $d['NO_PROXY'] = '127.0.0.1,localhost'
    $d['OE_NO_PAUSE'] = '1'
    if ($extra) { foreach ($k in $extra.Keys) { $d[$k] = $extra[$k] } }
    return $d
}
function Invoke-Clean([string]$Exe, [string[]]$ArgList, [string]$WorkDir, [hashtable]$Extra) {
    $psi = New-Object Diagnostics.ProcessStartInfo
    $psi.FileName = $Exe
    $psi.Arguments = ($ArgList -join ' ')
    $psi.WorkingDirectory = $WorkDir
    $psi.UseShellExecute = $false
    $psi.RedirectStandardOutput = $true
    $psi.RedirectStandardError = $true
    $psi.CreateNoWindow = $true
    $psi.StandardOutputEncoding = [Text.Encoding]::UTF8
    $psi.StandardErrorEncoding = [Text.Encoding]::UTF8
    $psi.EnvironmentVariables.Clear()
    $env2 = New-CleanEnv $Extra
    foreach ($k in $env2.Keys) { $psi.EnvironmentVariables[$k] = [string]$env2[$k] }
    $t = [Diagnostics.Stopwatch]::StartNew()
    $p = New-Object Diagnostics.Process
    $p.StartInfo = $psi
    [void]$p.Start()
    $o = $p.StandardOutput.ReadToEndAsync(); $e = $p.StandardError.ReadToEndAsync()
    $p.WaitForExit()
    [pscustomobject]@{ Code = $p.ExitCode; Out = $o.Result; Err = $e.Result; Seconds = [math]::Round($t.Elapsed.TotalSeconds, 1) }
}
function Tree-Hash([string]$Dir) {
    $lines = Get-ChildItem -LiteralPath $Dir -Recurse -File | Sort-Object FullName | ForEach-Object {
        '{0}|{1}' -f $_.FullName.Substring($Dir.Length), (Get-FileHash -LiteralPath $_.FullName -Algorithm SHA256).Hash }
    $bytes = [Text.Encoding]::UTF8.GetBytes(($lines -join "`n"))
    [BitConverter]::ToString([Security.Cryptography.SHA256]::Create().ComputeHash($bytes)).Replace('-', '').ToLower()
}
$cmd = $env:ComSpec

Write-Host '== isolation of the test environment'
$r = Invoke-Clean $cmd @('/c', 'where python 2>nul & where git 2>nul & where pip 2>nul') $Box $null
if (-not [string]::IsNullOrWhiteSpace($r.Out)) { Write-Host ('    found on the test PATH: ' + $r.Out.Trim()) }
Check ([string]::IsNullOrWhiteSpace($r.Out)) 'python, git and pip cannot be found on the test PATH (the py.exe launcher in the Windows folder, if present, is never used)'
$report.isolation = 'sanitised PATH (system folders only), no PYTHON*/VIRTUAL_ENV/PIP_* variables, HTTP(S)/ALL_PROXY -> 127.0.0.1:9, run from a copy outside the repository; same user account, same machine (no VM / Windows Sandbox available)'
$preOe = Join-Path $env:TEMP 'oe-demo\dashboard.html'
$preStamp = if (Test-Path -LiteralPath $preOe) { (Get-Item -LiteralPath $preOe).LastWriteTimeUtc.Ticks } else { 0 }

Write-Host '== package contents'
foreach ($n in 'Start_Demo.bat', 'Start_Demo_Quick_Preview.bat', 'README.txt', 'THIRD_PARTY_NOTICES.txt', 'MICROSOFT_DISTRIBUTABLE_CODE.txt', 'runtime\python.exe') {
    Check (Test-Path -LiteralPath (Join-Path $Pkg $n)) ("present: Windows\$n")
}
foreach ($n in 'README_FIRST.txt', 'NOTICE.txt', 'BUILD_INFO.json', 'SHA256SUMS.txt', 'docs\RUNBOOK.txt', 'docs\EVIDENCE_SCOPE_AND_LIMITATIONS.txt') {
    Check (Test-Path -LiteralPath (Join-Path $Root $n)) ("present: $n")
}
if (Test-Path -LiteralPath (Join-Path $Root 'macOS')) { Check (Test-Path -LiteralPath (Join-Path $Root 'macOS\Start_Demo.command')) 'present: macOS\Start_Demo.command (the combined ZIP)' }
$before = [ordered]@{ app = Tree-Hash (Join-Path $Pkg 'app'); runtime = Tree-Hash (Join-Path $Pkg 'runtime') }

Write-Host '== fresh replay (Start_Demo.bat)'
$bat = Join-Path $Pkg 'Start_Demo.bat'
$extraArgs = @(); if (-not $OpenBrowser) { $extraArgs = @('--no-open') }
$run1 = Invoke-Clean $cmd (@('/c', ('"' + $bat + '"')) + $extraArgs) $Pkg $null
$run1.Out.TrimEnd() -split "`r?`n" | ForEach-Object { Write-Host ("    | " + $_) }
Check ($run1.Code -eq 0) ("exit code 0 (got {0})" -f $run1.Code)
Check ($run1.Out -match 'DEMO OK \(FRESH REPLAY\)') 'prints DEMO OK (FRESH REPLAY)'
Check ($run1.Out -match 'S01: 150 records -> 150 acknowledged; space downlinked \(simulated\): 150; audit chain valid: True') 'S01 result: 150 records, 150 acknowledged, 150 downlinked, audit valid'
Check ($run1.Out -match 'dashboard OK: all 8 sections present; Event Queue lists 150 events') 'dashboard verified: 8 sections, 150 queue rows'
if ($OpenBrowser) { Check ($run1.Out -match 'browser\s+: default browser open call succeeded') 'default browser open call succeeded' }
Check (-not ($run1.Err -match '\S')) 'nothing on stderr'
$report.fresh_seconds = $run1.Seconds
$dash = [regex]::Match($run1.Out, '(?m)^\s+dashboard : (.+)$').Groups[1].Value.Trim()
$logp = [regex]::Match($run1.Out, '(?m)^LOG=(.+)$').Groups[1].Value.Trim()
Check ($dash.Contains('\extracted\Orbital_Edge_PoC_Demo\Windows\output\run-') -and (Test-Path -LiteralPath $dash)) 'dashboard written under <package>\output (recipient-writable)'
Check ($logp.Contains('\extracted\Orbital_Edge_PoC_Demo\Windows\output\logs\') -and (Test-Path -LiteralPath $logp)) 'log written under <package>\output\logs\'
$report.dashboard_bytes = (Get-Item -LiteralPath $dash).Length
$page = [IO.File]::ReadAllText($dash, [Text.Encoding]::UTF8)
foreach ($s in 'Executive Overview', 'End-to-End Flow', 'Scenario Results', 'Policy Comparison', 'Trade-offs and Limitations', 'Event Queue', 'Event Detail / Lifecycle', 'Technical Evidence') {
    Check ($page -match ('<h2[^>]*>' + [regex]::Escape($s) + '</h2>')) ("dashboard section: $s")
}
Check (($page -notmatch '<script') -and ($page -notmatch 'https?://')) 'dashboard has no script and no external URL'
$idTokens = @(($env:USERNAME + '.' + $env:COMPUTERNAME) -split '[.\s_-]+' | Where-Object { $_.Length -ge 4 -and $_ -notin 'runner', 'admin', 'administrator', 'user', 'users' })
foreach ($tok in (@('Users\') + $idTokens)) { Check ($page.IndexOf($tok, [StringComparison]::OrdinalIgnoreCase) -lt 0) ("dashboard contains no '$tok'") }
$runDir = Split-Path -Parent $dash
$man = Get-Content -LiteralPath (Join-Path $runDir 'e2e\S01\manifest.json') -Raw -Encoding UTF8 | ConvertFrom-Json
$report.fresh_counts = $man.counts
Check ($man.counts.records -eq 150 -and $man.counts.acknowledgments -eq 150 -and $man.counts.space.downlinked -eq 150 -and $man.audit.valid) 'manifest from the fresh run: 150 / 150 / 150, audit valid'
$committed = Get-Content -LiteralPath (Join-Path $Pkg 'app\reports\e2e\S01\manifest.json') -Raw -Encoding UTF8 | ConvertFrom-Json
Check ($man.run_fingerprint -eq $committed.run_fingerprint -and $man.space_section_sha256 -eq $committed.space_section_sha256) 'fresh run reproduces the committed S01 run fingerprint and space-section hash (deterministic simulator)'
$mtxt = Get-Content -LiteralPath (Join-Path $runDir 'e2e\S01\manifest.json') -Raw -Encoding UTF8
Check (($mtxt -notmatch 'Users\\') -and -not ($idTokens | Where-Object { $mtxt.IndexOf($_, [StringComparison]::OrdinalIgnoreCase) -ge 0 })) 'fresh manifest contains no personal path or identity token'
$logText = Get-Content -LiteralPath $logp -Raw -Encoding UTF8
Check ($logText -match 'DEMO OK') 'log records DEMO OK'

Write-Host '== rerun'
$run2 = Invoke-Clean $cmd (@('/c', ('"' + $bat + '"'), '--no-open')) $Pkg $null
Check ($run2.Code -eq 0 -and $run2.Out -match 'DEMO OK \(FRESH REPLAY\)') ("rerun exits 0 with DEMO OK (took {0} s)" -f $run2.Seconds)
$dash2 = [regex]::Match($run2.Out, '(?m)^\s+dashboard : (.+)$').Groups[1].Value.Trim()
Check ($dash2 -and $dash2 -ne $dash -and (Test-Path -LiteralPath $dash) -and (Test-Path -LiteralPath $dash2)) 'rerun creates a new run folder; the first run is kept'
$report.rerun_seconds = $run2.Seconds

Write-Host '== quick preview (Start_Demo_Quick_Preview.bat)'
$qbat = Join-Path $Pkg 'Start_Demo_Quick_Preview.bat'
$run3 = Invoke-Clean $cmd @('/c', ('"' + $qbat + '"'), '--no-open') $Pkg $null
Check ($run3.Code -eq 0 -and $run3.Out -match 'DEMO OK \(QUICK PREVIEW\)' -and $run3.Out -match 'No replay was executed') ("quick preview is clearly labelled and exits 0 (took {0} s)" -f $run3.Seconds)
Check ($run3.Out -match 'QUICK_PREVIEW\.html') 'quick preview file name carries QUICK_PREVIEW'
$report.quick_seconds = $run3.Seconds

Write-Host '== nothing in app\ or runtime\ changed; no caches'
$after = [ordered]@{ app = Tree-Hash (Join-Path $Pkg 'app'); runtime = Tree-Hash (Join-Path $Pkg 'runtime') }
Check ($after.app -eq $before.app) 'app\ is byte-identical after three runs'
Check ($after.runtime -eq $before.runtime) 'runtime\ is byte-identical after three runs (nothing was installed)'
Check (-not (Get-ChildItem -LiteralPath $Pkg -Recurse -Directory -Filter '__pycache__')) 'no __pycache__ folder was created'
$postStamp = if (Test-Path -LiteralPath $preOe) { (Get-Item -LiteralPath $preOe).LastWriteTimeUtc.Ticks } else { 0 }
Check ($postStamp -eq $preStamp) 'an existing %TEMP%\oe-demo from the developer launcher was not used or touched'

Write-Host '== network audit of the replay (every socket endpoint must be loopback)'
$py = Join-Path $Pkg 'runtime\python.exe'
$aw = Join-Path $Box 'audit'
New-Item -ItemType Directory -Force -Path $aw | Out-Null
Copy-Item -LiteralPath (Join-Path $here 'net_audit.py') -Destination $aw
$auditJson = Join-Path $aw 'events.json'
$ex = $null
$ra = Invoke-Clean $py @('-I', '-B', '-X', 'utf8', ('"' + (Join-Path $aw 'net_audit.py') + '"'), ('"' + $auditJson + '"'), '-m', 'orbital_edge.cli', 'e2e-replay', 'S01', '--out', ('"' + (Join-Path $aw 'out') + '"')) (Join-Path $Pkg 'app\poc') $ex
Check ($ra.Code -eq 0 -and (Test-Path -LiteralPath $auditJson)) 'audited replay completed'
$ev = @(Get-Content -LiteralPath $auditJson -Raw -Encoding UTF8 | ConvertFrom-Json | ForEach-Object { $_ })
$bad = @($ev | Where-Object { $_.address -notmatch "^\('?(127\.0\.0\.1|::1|localhost)'?," -and $_.address -notmatch "^\('(127\.0\.0\.1|::1|localhost)'" })
Write-Host ("    socket events recorded: {0}; non-loopback: {1}" -f $ev.Count, $bad.Count)
$bad | Select-Object -First 5 | ForEach-Object { Write-Host ("    ! " + $_.event + " " + $_.address) -ForegroundColor Red }
Check ($ev.Count -gt 0 -and $bad.Count -eq 0) 'all recorded socket endpoints are loopback (and some were recorded, so the audit hook worked)'
$report.socket_events = $ev.Count
$report.non_loopback_socket_events = $bad.Count
Check (-not (Get-ChildItem -LiteralPath $Pkg -Recurse -Directory -Filter '__pycache__')) 'still no __pycache__ after the audited run'

Write-Host '== failure message of an incomplete folder (the .bat alone)'
$lone = Join-Path $Box 'lone'
New-Item -ItemType Directory -Force -Path $lone | Out-Null
Copy-Item -LiteralPath $bat -Destination $lone
$rl = Invoke-Clean $cmd @('/c', ('"' + (Join-Path $lone 'Start_Demo.bat') + '"')) $lone $null
Check ($rl.Code -eq 1 -and $rl.Out -match 'incomplete' -and $rl.Out -match 'Extract All') 'a lone Start_Demo.bat says to extract the whole ZIP and exits 1'

Write-Host '== the bundled Visual C++ runtime is the one that is loaded (no system prerequisite)'
Check ((Test-Path -LiteralPath (Join-Path $Pkg 'runtime\vcruntime140.dll')) -and (Test-Path -LiteralPath (Join-Path $Pkg 'runtime\vcruntime140_1.dll'))) 'vcruntime140.dll and vcruntime140_1.dll are in the package'
$probeFile = Join-Path $Box 'probe_vcruntime.py'
Set-Content -LiteralPath $probeFile -Encoding ASCII -Value @(
    'import ctypes, ctypes.wintypes as w',
    'k = ctypes.WinDLL("kernel32", use_last_error=True)',
    'k.GetModuleHandleW.restype = w.HMODULE',
    'k.GetModuleHandleW.argtypes = [w.LPCWSTR]',
    'k.GetModuleFileNameW.argtypes = [w.HMODULE, w.LPWSTR, w.DWORD]',
    'h = k.GetModuleHandleW("vcruntime140.dll")',
    'b = ctypes.create_unicode_buffer(1040)',
    'k.GetModuleFileNameW(h, b, 1040)',
    'print(b.value)')
$rp = Invoke-Clean $py @('-I', '-B', '-X', 'utf8', ('"' + $probeFile + '"')) $Pkg $null
$loaded = $rp.Out.Trim()
Write-Host ("    vcruntime140.dll loaded from: " + $loaded + ' | stderr: ' + $rp.Err.Trim() + ' | exit ' + $rp.Code)
Check ($loaded.EndsWith('Windows\runtime\vcruntime140.dll', [StringComparison]::OrdinalIgnoreCase) -or $loaded.Contains('extracted\Orbital_Edge_PoC_Demo\Windows\runtime')) 'the process loads vcruntime140.dll from the package, not from the system'
$report.vcruntime_loaded_from_package = $true

Write-Host '== a copy without the Microsoft runtime files and without a system copy gives a clear message'
$novc = Join-Path $Box 'novc'
New-Item -ItemType Directory -Force -Path $novc | Out-Null
foreach ($n in 'Start_Demo.bat') { Copy-Item -LiteralPath (Join-Path $Pkg $n) -Destination $novc }
New-Item -ItemType Directory -Force -Path (Join-Path $novc 'runtime') | Out-Null
New-Item -ItemType Directory -Force -Path (Join-Path $novc 'app\launcher') | Out-Null
Set-Content -LiteralPath (Join-Path $novc 'runtime\python.exe') -Value 'x'
Set-Content -LiteralPath (Join-Path $novc 'app\launcher\run_demo.py') -Value 'x'
$fakeRoot = Join-Path $Box 'fake-systemroot'
New-Item -ItemType Directory -Force -Path (Join-Path $fakeRoot 'System32') | Out-Null
$rv = Invoke-Clean $cmd @('/c', ('"' + (Join-Path $novc 'Start_Demo.bat') + '"')) $novc @{ SystemRoot = $fakeRoot }
Check ($rv.Code -eq 1 -and $rv.Out -match 'Visual C\+\+ 2015-2022 Redistributable' -and $rv.Out -match 'aka\.ms') 'without any VC++ runtime the .bat explains what to install and exits 1'

Write-Host '== package folder not writable -> per-user fallback'
$ro = Join-Path $Box 'ro'
New-Item -ItemType Directory -Force -Path $ro | Out-Null
Expand-Archive -LiteralPath (Join-Path $Box 'package.zip') -DestinationPath $ro -Force
$roPkg = Join-Path $ro 'Orbital_Edge_PoC_Demo\Windows'
$me = [Security.Principal.WindowsIdentity]::GetCurrent().Name
$fallback = Join-Path $env:LOCALAPPDATA 'Orbital_Edge_PoC_Demo\output'
$hadFallback = Test-Path -LiteralPath $fallback
try {
    & icacls $roPkg /deny ("{0}:(WD,AD)" -f $me) | Out-Null
    $rr = Invoke-Clean $cmd @('/c', ('"' + (Join-Path $roPkg 'Start_Demo_Quick_Preview.bat') + '"'), '--no-open') $roPkg $null
    $fb = [regex]::Match($rr.Out, '(?m)^output folder\s+: (.+)$').Groups[1].Value.Trim()
    Check ($rr.Code -eq 0 -and $rr.Out -match 'DEMO OK' -and $fb -like '*Orbital_Edge_PoC_Demo\output') ("read-only package folder falls back to a per-user folder ({0})" -f $fb)
} finally {
    & icacls $roPkg /remove:d $me | Out-Null
}
if (-not $hadFallback -and (Test-Path -LiteralPath $fallback)) { Remove-Item -LiteralPath (Split-Path -Parent $fallback) -Recurse -Force }

$report.failures = @($failures)
$report.passed = ($failures.Count -eq 0)
$report.work = $Box
$report | ConvertTo-Json -Depth 6 | Set-Content -LiteralPath (Join-Path $Work 'cleanroom_report.json') -Encoding UTF8
Write-Host ''
Write-Host ("zip {0:N1} MB, extracted {1:N1} MB ({2} files), extract {3} s, fresh {4} s, rerun {5} s, quick {6} s, dashboard {7:N2} MB" -f ($report.zip_bytes / 1MB), ($report.extracted_bytes / 1MB), $report.extracted_files, $report.extract_seconds, $report.fresh_seconds, $report.rerun_seconds, $report.quick_seconds, ($report.dashboard_bytes / 1MB))
if ($failures.Count -eq 0) { Write-Host 'CLEANROOM PASS' -ForegroundColor Green; exit 0 } else { Write-Host ('CLEANROOM FAIL ({0})' -f $failures.Count) -ForegroundColor Red; exit 1 }
