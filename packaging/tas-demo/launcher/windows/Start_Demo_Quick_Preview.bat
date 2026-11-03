@echo off
setlocal
set "OE_STRICT_RUNTIME=1"
title Orbital Edge PoC Demo - quick preview
set "ROOT=%~dp0"
if not exist "%ROOT%runtime\python.exe" goto :incomplete
if not exist "%ROOT%app\launcher\run_demo.py" goto :incomplete
if exist "%ROOT%runtime\vcruntime140.dll" goto :vc_ok
if not exist "%SystemRoot%\System32\vcruntime140.dll" goto :needvc
if not exist "%SystemRoot%\System32\vcruntime140_1.dll" goto :needvc
:vc_ok
echo Orbital Edge PoC demo - QUICK PREVIEW from the committed S01 timeline (no replay is run). Please wait...
echo.
"%ROOT%runtime\python.exe" -I -X utf8 "%ROOT%app\launcher\run_demo.py" --quick %*
set "RC=%ERRORLEVEL%"
echo.
if not defined OE_NO_PAUSE pause
exit /b %RC%

:needvc
echo The Microsoft Visual C++ 2015-2022 Redistributable (x64) was not found on this computer.
echo It is a standard Windows component that most PCs already have; this copy of the package was built without it.
echo Please install it from Microsoft: https://aka.ms/vs/17/release/vc_redist.x64.exe
echo (ask your IT department if you cannot install software), then double-click this file again.
echo.
if not defined OE_NO_PAUSE pause
exit /b 1

:incomplete
echo This folder is incomplete. Please extract the WHOLE zip file first
echo (right-click the zip, "Extract All..."), then double-click Start_Demo_Quick_Preview.bat again.
echo Do not run it from inside the zip viewer.
echo.
if not defined OE_NO_PAUSE pause
exit /b 1
