@echo off
rem One-click demo launcher: a thin wrapper around start-demo.ps1 (see that file for details and flags).
rem Usage: double-click, or "start-demo.bat [-NoOpen] [-SkipReplay] [-Reset]".
setlocal
cd /d "%~dp0"
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0start-demo.ps1" %*
set "RC=%ERRORLEVEL%"
if not "%RC%"=="0" (
  echo.
  echo The demo failed with exit code %RC%. Read the stage, error and LOG path printed above.
  pause
  exit /b %RC%
)
echo %cmdcmdline% | find /i "/c" >nul && pause
exit /b 0
