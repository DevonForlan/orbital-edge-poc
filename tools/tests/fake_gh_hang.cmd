@echo off
rem Test double for tools/tests/Test-AgentWorker.ps1 (#31): a gh call that never answers,
rem like a stalled TLS handshake. Only waits on loopback; never contacts GitHub.
ping -n 120 127.0.0.1 >nul
exit /b 0
