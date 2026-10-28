@echo off
rem Minimal test double for tools/tests/Test-AgentWorker.ps1 (#31): exercises the real-executable
rem gh path (stdout and stderr capture). Never contacts GitHub.
if "%1"=="auth" exit /b 0
if "%1"=="repo" (
  type "%~dp0fake_gh_repo.json"
  exit /b 0
)
echo fake-gh-min: unsupported call %1 %2 1>&2
exit /b 1
