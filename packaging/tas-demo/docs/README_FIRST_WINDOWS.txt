ORBITAL EDGE - PROOF-OF-CONCEPT DEMO  (Windows, nothing to install)
===================================================================

Orbital Edge is a post-detection orchestration proof of concept (concept / pre-validation stage). This package
replays a controlled simulation on your own computer and opens a dashboard in your web browser.

START HERE
----------
1. Extract the WHOLE zip file to a normal folder you can write to (right-click the zip -> "Extract All...").
2. Open the "Windows" folder and double-click  Start_Demo.bat
3. Your default web browser opens the Orbital Edge dashboard. Keep the black window open until it says "DEMO OK".

Want an instant page without running the scenario? Double-click Start_Demo_Quick_Preview.bat. It is clearly labelled
QUICK PREVIEW: it shows a pre-generated result and does not execute a replay.

What you need
-------------
  - Windows 10 or 11 (64-bit, x64)
  - a folder you can write to (about 100 MB free)
  - a default web browser
Nothing needs to be installed: no Python, no pip, no Visual C++ Redistributable, no Docker, no developer tools, no
internet connection and no administrator rights. The demo never contacts a server: delivery stays on your computer
(loopback only).

You may see a security prompt the first time (expected: these files are not signed)
-----------------------------------------------------------------------------------
"Windows protected your PC" / "publisher could not be verified" may appear for Start_Demo.bat. Avoid it by
right-clicking the ZIP -> Properties -> tick "Unblock" -> OK, BEFORE extracting. Your IT policy may block downloaded
scripts; then the demo cannot be started from this package.

What is in this package
-----------------------
  README_FIRST.txt        this file
  Windows\                the Windows package (README.txt inside)
  docs\                   RUNBOOK.txt (how to read the dashboard), EVIDENCE_SCOPE_AND_LIMITATIONS.txt
  NOTICE.txt              terms for the Orbital Edge material itself
  BUILD_INFO.json, SHA256SUMS.txt     what this package was built from, and checksums of every file
  (third-party licences: Windows\THIRD_PARTY_NOTICES.txt and Windows\licenses\)

Evidence boundary (please read docs/EVIDENCE_SCOPE_AND_LIMITATIONS.txt)
------------------------------------------------------------------------
  - Space side = controlled simulation. Ground side = local loopback measurement on your computer.
  - S10 = a replay of public NASA FIRMS data used as an input, not a measurement of any satellite.
  - No TAS mission data was used. No flight validation, no mission validation, no production-readiness claim.
  - No real end-to-end mission latency: simulated time and wall-clock time are never combined.
