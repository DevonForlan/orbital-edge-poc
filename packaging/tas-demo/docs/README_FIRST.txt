ORBITAL EDGE - PROOF-OF-CONCEPT DEMO  (Windows + macOS, nothing to install)
===========================================================================

Orbital Edge is a post-detection orchestration proof of concept (concept / pre-validation stage). This package
replays a controlled simulation on your own computer and opens a dashboard in your web browser.

START HERE
----------
1. Extract the WHOLE zip file to a normal folder you can write to.
     Windows: right-click the zip -> "Extract All..."      macOS: double-click the zip in Finder
2. Open the folder for your computer and double-click the launcher:

     WINDOWS  ->  Windows\Start_Demo.bat
     macOS    ->  macOS/Start_Demo.command      (Apple Silicon and Intel are both supported; the right one is chosen
                                                 automatically)

3. Your default web browser opens the Orbital Edge dashboard. Keep the black / Terminal window open until it says
   "DEMO OK".

Want an instant page without running the scenario? Use  Start_Demo_Quick_Preview  (.bat or .command). It is
clearly labelled QUICK PREVIEW: it shows a pre-generated result and does not execute a replay.

What you need
-------------
  - Windows 10 or 11 (64-bit), or macOS 11 or later on Apple Silicon / macOS 10.15 or later on Intel
  - a folder you can write to (about 250 MB free for the folder of your platform)
  - a default web browser
Nothing needs to be installed: no Python, no pip, no Homebrew, no Docker, no developer tools, no internet
connection and no administrator / root rights. The demo never contacts a server: delivery stays on your computer
(loopback only).

You may see a security prompt the first time (expected: these files are not signed or notarized)
-------------------------------------------------------------------------------------------------
  - Windows: "Windows protected your PC" / "publisher could not be verified" may appear for Start_Demo.bat.
    Avoid it by right-clicking the ZIP -> Properties -> tick "Unblock" -> OK, BEFORE extracting.
  - macOS: "Start_Demo.command cannot be opened because Apple cannot check it for malicious software" may appear.
    Do NOT turn Gatekeeper off. Use the standard one-time approval described in macOS\README.txt (right-click ->
    Open, or System Settings -> Privacy & Security -> Open Anyway).
Your IT policy may block downloaded scripts; then the demo cannot be started from this package.

What is in this package
-----------------------
  README_FIRST.txt        this file
  Windows\                the Windows package (README.txt inside)
  macOS/                  the macOS package (README.txt inside)
  docs/                   RUNBOOK.txt (how to read the dashboard), EVIDENCE_SCOPE_AND_LIMITATIONS.txt
  NOTICE.txt              terms for the Orbital Edge material itself
  BUILD_INFO.json, SHA256SUMS.txt     what this package was built from, and checksums of every file
  (third-party licences: inside each platform folder, THIRD_PARTY_NOTICES.txt and licenses/)

Evidence boundary (please read docs/EVIDENCE_SCOPE_AND_LIMITATIONS.txt)
------------------------------------------------------------------------
  - Space side = controlled simulation. Ground side = local loopback measurement on your computer.
  - S10 = a replay of public NASA FIRMS data used as an input, not a measurement of any satellite.
  - No TAS mission data was used. No flight validation, no mission validation, no production-readiness claim.
  - No real end-to-end mission latency: simulated time and wall-clock time are never combined.
