ORBITAL EDGE - PROOF-OF-CONCEPT DEMO  (macOS, nothing to install)
=================================================================

Orbital Edge is a post-detection orchestration proof of concept (concept / pre-validation stage). This package
replays a controlled simulation on your own Mac and opens a dashboard in your web browser.

START HERE
----------
1. Double-click the zip in Finder to extract the WHOLE package to a normal folder you can write to.
2. Open the "macOS" folder and double-click  Start_Demo.command
   (Apple Silicon and Intel Macs are both supported; the right runtime is chosen automatically.)
3. Terminal opens and your default web browser opens the Orbital Edge dashboard. Keep the Terminal window open until
   it says "DEMO OK".

Want an instant page without running the scenario? Double-click Start_Demo_Quick_Preview.command. It is clearly
labelled QUICK PREVIEW: it shows a pre-generated result and does not execute a replay.

What you need
-------------
  - a Mac with Apple Silicon (macOS 11 or later) or an Intel processor (macOS 10.15 or later)
  - a folder you can write to (about 150 MB free)
  - a default web browser
Nothing needs to be installed: no Python, no pip, no Homebrew, no Xcode or developer tools, no internet connection
and no administrator / root rights. The demo never contacts a server: delivery stays on your Mac (loopback only).

You will see a security prompt the first time (expected: these files are not signed or notarized)
------------------------------------------------------------------------------------------------
macOS Gatekeeper asks you once to approve a downloaded script it cannot verify. Do NOT turn Gatekeeper off. Use the
standard one-time approval described in macOS/README.txt (Control-click -> Open on macOS 14 and earlier; System
Settings -> Privacy & Security -> Open Anyway on macOS 15 and later). Your IT policy may forbid this; then the demo
cannot be started from this package.

What is in this package
-----------------------
  README_FIRST.txt        this file
  macOS/                  the macOS package (README.txt inside)
  docs/                   RUNBOOK.txt (how to read the dashboard), EVIDENCE_SCOPE_AND_LIMITATIONS.txt
  NOTICE.txt              terms for the Orbital Edge material itself
  BUILD_INFO.json, SHA256SUMS.txt     what this package was built from, and checksums of every file
  (third-party licences: macOS/THIRD_PARTY_NOTICES.txt and macOS/licenses/)

Evidence boundary (please read docs/EVIDENCE_SCOPE_AND_LIMITATIONS.txt)
------------------------------------------------------------------------
  - Space side = controlled simulation. Ground side = local loopback measurement on your computer.
  - S10 = a replay of public NASA FIRMS data used as an input, not a measurement of any satellite.
  - No TAS mission data was used. No flight validation, no mission validation, no production-readiness claim.
  - No real end-to-end mission latency: simulated time and wall-clock time are never combined.
