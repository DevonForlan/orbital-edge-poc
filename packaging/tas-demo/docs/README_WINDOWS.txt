ORBITAL EDGE PROOF-OF-CONCEPT DEMO - Windows
============================================

What this demo is
-----------------
Orbital Edge is a post-detection orchestration proof of concept (concept / pre-validation stage). It starts
AFTER a detection exists. It takes a detection result, turns it into a standard Event Object, assigns a
priority and an SLA, decides how events are scheduled over a constrained downlink, delivers them to a ground
workflow, records the acknowledgment and keeps an audit trail. It does not build detection AI, on-board
software, ground stations or protocols.

How to run (three steps)
------------------------
1. Extract the whole ZIP to any normal folder you can write to (right-click the ZIP -> "Extract All...").
2. Open the "Windows" folder and double-click  Start_Demo.bat
3. The Orbital Edge dashboard opens in your default web browser.

The first run takes up to about a minute (it executes the scenario for real); keep the black window open until
it says "DEMO OK". Run it again at any time: every run creates a new folder under "output\".

Want an instant page? Double-click  Start_Demo_Quick_Preview.bat . It opens a dashboard built from a
pre-generated, committed S01 timeline and does NOT execute a replay. It is labelled QUICK PREVIEW on screen, in
the log and in the file name. Use Start_Demo.bat for a fresh replay.

What the demo shows
-------------------
Start_Demo.bat replays scenario S01 (150 events) end to end and builds the dashboard from that fresh run:
  - Event Object (a standard record per detection, with provenance)
  - Priority / SLA assignment
  - controlled, simulated scheduling and downlink (a simulation, not a satellite)
  - local ground delivery (signed webhooks to a local loopback receiver on this computer)
  - workflow entry and acknowledgment
  - an audit chain that can be checked
The dashboard also shows the committed results of scenarios S01-S10 and the policy comparison (FIFO,
priority-only, Orbital Edge), including the cases where Orbital Edge is NOT better.

Evidence boundary (please read)
-------------------------------
  - Space side = controlled simulation. Its parameters are assumptions, not mission data.
  - Ground side = local loopback measurement on this computer.
  - S10 = a replay of public NASA FIRMS data used as an input; it is not a measurement of any satellite.
  - No TAS mission data was used.
  - No flight validation, no mission validation, no TAS validation.
  - No production-readiness claim.
  - No real end-to-end mission latency: simulated time and wall-clock time are never combined.
Details: ..\docs\EVIDENCE_SCOPE_AND_LIMITATIONS.txt

System requirements
-------------------
  - Windows 10 or Windows 11, 64-bit (x64)
  - an ordinary writable folder, about 200 MB free
  - a default web browser
Nothing needs to be installed: no Python, no pip, no Visual C++ Redistributable (the two Microsoft runtime files
the program needs are included; see MICROSOFT_DISTRIBUTABLE_CODE.txt for the conditions of use). No internet
connection is used and no administrator rights are needed. The demo never contacts a server: delivery stays on this
computer (loopback only).

If Windows shows a warning
--------------------------
This package is not code-signed by the Orbital Edge project. Files from a ZIP that was downloaded or received by
e-mail can be marked by Windows as "from the internet", so Windows SmartScreen or a "publisher could not be
verified" prompt may appear when you start the .bat file. This is expected for unsigned local files. To avoid it,
right-click the ZIP -> Properties -> tick "Unblock" -> OK, BEFORE extracting. Your IT policy may also block .bat
files; in that case the demo cannot be started from this package.
The bundled python.exe is the unmodified program from python.org.

If something goes wrong
-----------------------
The window prints "DEMO FAILED", the stage that failed and a LOG= path. Every run writes a log to
output\logs\ . Common cases:
  - "This folder is incomplete": extract the WHOLE ZIP first (do not run it from inside the ZIP viewer).
  - "Visual C++ 2015-2022 Redistributable ... was not found": only if the two Microsoft runtime files were removed; install
    the redistributable from the Microsoft link in the window, or restore runtimecruntime140*.dll from the ZIP.
  - The browser did not open: the window prints the path of the dashboard .html file; open it by double-click.

Contents of this folder
-----------------------
  Start_Demo.bat                   fresh S01 replay + dashboard (recommended)
  Start_Demo_Quick_Preview.bat     instant preview from a pre-generated timeline (no replay)
  THIRD_PARTY_NOTICES.txt, licenses\   licences of the bundled components
  MICROSOFT_DISTRIBUTABLE_CODE.txt    conditions for the two Microsoft runtime files
  (the guide docs\RUNBOOK.txt and docs\EVIDENCE_SCOPE_AND_LIMITATIONS.txt and NOTICE.txt are in the folder above)
  runtime\, app\                   the bundled program (do not edit)
  output\                          created on first run: dashboards and logs
