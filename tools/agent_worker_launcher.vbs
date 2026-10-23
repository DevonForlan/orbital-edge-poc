' Orbital Edge agent worker launcher for the Windows Scheduled Task (see docs/AGENT_WORKFLOW.md section 10).
'
' Started by Task Scheduler (tools/install_agent_task.ps1) as:
'   wscript.exe //B //NoLogo agent_worker_launcher.vbs /worker:<agent_worker.ps1> /config:<json> /local:<json> /logdir:<dir>
'
' Why no console flashes: wscript.exe is a GUI-subsystem program, so the task's own process never gets a console.
' The worker is started through cmd.exe (only for stdout/stderr redirection) with window style 0 (SW_HIDE); the
' console that cmd.exe and powershell.exe share is therefore created hidden from the start, instead of being
' created visible and hidden later by powershell.exe -WindowStyle Hidden.
'
' The launcher waits for the worker and exits with the worker's exit code (Task Scheduler: LastTaskResult).
' Worker stdout/stderr are appended to <logdir>\launcher-<yyyymmdd>.log (files older than 14 days are pruned);
' the worker's own JSON-lines logs (.agent/logs) are unchanged. Launcher failures exit 6 and are logged there, or
' in %TEMP%\orbital-edge-agent-logs\launcher-fallback.log if <logdir> is unusable; the worker is then NOT started.
Option Explicit

Const LAUNCHER_FAILED = 6
Const KEEP_DAYS = 14
Const FOR_APPENDING = 8

Dim shell, fso, named, worker, configPath, localPath, logDir, logFile, candidate, sysRoot, psExe, cmdExe, q, inner, rc, runError
Set shell = CreateObject("WScript.Shell")
Set fso = CreateObject("Scripting.FileSystemObject")
Set named = WScript.Arguments.Named
logFile = ""

Function Stamp()
    Dim t
    t = Now
    Stamp = Year(t) & "-" & Right("0" & Month(t), 2) & "-" & Right("0" & Day(t), 2) & " " & _
            Right("0" & Hour(t), 2) & ":" & Right("0" & Minute(t), 2) & ":" & Right("0" & Second(t), 2)
End Function

' Appends one line (local time); returns False if the file cannot be written.
Function AppendLine(path, text)
    Dim f
    On Error Resume Next
    Set f = fso.OpenTextFile(path, FOR_APPENDING, True)
    If Err.Number = 0 Then
        f.WriteLine Stamp() & " [launcher] " & text
        f.Close
    End If
    AppendLine = (Err.Number = 0)
    On Error GoTo 0
End Function

Function EnsureFolder(path)
    Dim parent
    On Error Resume Next
    If Not fso.FolderExists(path) Then
        parent = fso.GetParentFolderName(path)
        If parent <> "" And parent <> path Then EnsureFolder parent
        fso.CreateFolder path
    End If
    EnsureFolder = fso.FolderExists(path)
    On Error GoTo 0
End Function

' Logs the reason (launcher log, else the %TEMP% fallback) and exits 6 without starting the worker.
Sub Fail(message)
    Dim fallbackDir, ok
    ok = False
    If logFile <> "" Then ok = AppendLine(logFile, "ERROR " & message)
    If Not ok Then
        fallbackDir = shell.ExpandEnvironmentStrings("%TEMP%") & "\orbital-edge-agent-logs"
        If EnsureFolder(fallbackDir) Then AppendLine fallbackDir & "\launcher-fallback.log", "ERROR " & message
    End If
    WScript.Quit LAUNCHER_FAILED
End Sub

Sub PruneOldLogs(dir)
    Dim f
    On Error Resume Next
    For Each f In fso.GetFolder(dir).Files
        If LCase(Left(f.Name, 9)) = "launcher-" And DateDiff("d", f.DateLastModified, Now) > KEEP_DAYS Then f.Delete True
    Next
    On Error GoTo 0
End Sub

If Not (named.Exists("worker") And named.Exists("config") And named.Exists("local") And named.Exists("logdir")) Then
    Fail "usage: wscript.exe //B //NoLogo agent_worker_launcher.vbs /worker:<ps1> /config:<json> /local:<json> /logdir:<dir>"
End If
worker = named.Item("worker")
configPath = named.Item("config")
localPath = named.Item("local")
logDir = named.Item("logdir")

If Not EnsureFolder(logDir) Then Fail "log directory cannot be created: " & logDir
candidate = logDir & "\launcher-" & Year(Now) & Right("0" & Month(Now), 2) & Right("0" & Day(Now), 2) & ".log"
If Not AppendLine(candidate, "start") Then Fail "log file cannot be written: " & candidate
logFile = candidate
If Not fso.FileExists(worker) Then Fail "worker not found: " & worker
PruneOldLogs logDir

sysRoot = shell.ExpandEnvironmentStrings("%SystemRoot%")
psExe = sysRoot & "\System32\WindowsPowerShell\v1.0\powershell.exe"
cmdExe = sysRoot & "\System32\cmd.exe"
q = Chr(34)
' Same PowerShell command line as before this launcher existed; only stdout/stderr are redirected to the log.
inner = q & psExe & q & " -NoProfile -NonInteractive -ExecutionPolicy Bypass -WindowStyle Hidden -File " & q & worker & q & _
        " -ConfigPath " & q & configPath & q & " -LocalConfigPath " & q & localPath & q & _
        " >> " & q & logFile & q & " 2>&1"
AppendLine logFile, "run: " & inner

On Error Resume Next
rc = shell.Run(q & cmdExe & q & " /d /s /c " & q & inner & q, 0, True)
runError = ""
If Err.Number <> 0 Then runError = "cannot start the worker: " & Err.Description & " (0x" & Hex(Err.Number) & ")"
On Error GoTo 0
If runError <> "" Then Fail runError

AppendLine logFile, "exit " & rc
WScript.Quit rc
