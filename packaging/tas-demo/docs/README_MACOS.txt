ORBITAL EDGE PROOF-OF-CONCEPT DEMO - macOS
==========================================

How to run
----------
1. Double-click the zip in Finder to extract it (or any other tool that keeps file permissions).
2. Open the "macOS" folder and double-click  Start_Demo.command
3. Terminal opens, the scenario runs for real (about 10-60 seconds), and your default web browser opens the
   dashboard. Keep the Terminal window open until it says "DEMO OK", then press any key to close it.

Start_Demo_Quick_Preview.command opens a dashboard built from a pre-generated S01 timeline and does NOT execute a
replay (it says so on screen, in the log and in the file name).

Apple Silicon (M1 and later) and Intel Macs are both supported. The launcher looks at your hardware and uses
runtime-arm64 or runtime-x86_64 automatically. The Python runtime and every library are inside this folder.

Requirements: macOS 11 or later (Apple Silicon) or macOS 10.15 or later (Intel), a default browser, a folder you can
write to (about 150 MB free). No Python, pip, Homebrew, Xcode or developer tools, no internet, no administrator / root.

Where the results are
---------------------
  output/run-<date>-<time>/Orbital_Edge_Dashboard.html     the dashboard (quick preview: ..._QUICK_PREVIEW.html)
  output/run-<date>-<time>/e2e/S01/                        the timeline, manifest and summary of the replay
  output/logs/demo-<date>-<time>.log                       the log of that run
Nothing is written to app/ or the runtime folders. If this folder is not writable, results go to
~/Library/Application Support/Orbital_Edge_PoC_Demo/output and the window prints the exact path. Delete "output"
whenever you like.

macOS security prompts (please read)
------------------------------------
The files in this package are NOT signed with an Apple Developer ID and NOT notarized. Nothing here claims
otherwise. The bundled Python for Apple Silicon carries only the compiler's ad-hoc signature (macOS requires one on
every Apple Silicon program); Intel binaries are unsigned. Because of that, macOS Gatekeeper treats a ZIP that was
downloaded from the internet or received by e-mail as unverified software and asks you once.

The least-risk standard way to open it (do not disable Gatekeeper):
  macOS 14 and earlier:  Control-click (or right-click) Start_Demo.command -> Open -> Open.
  macOS 15 and later:    Double-click it; when macOS says it cannot be opened, open System Settings -> Privacy &
                         Security, scroll down to the message about "Start_Demo.command", click "Open Anyway", confirm
                         with your password or Touch ID, then double-click it again.
If macOS then blocks the bundled Python the same way, the window says so; repeat the same "Open Anyway" approval for
the item it names, or, as an alternative that only touches this folder, run this once in Terminal (adjust the path):
    xattr -dr com.apple.quarantine "/path/to/Orbital_Edge_PoC_Demo/macOS"
(This removes the "downloaded from the internet" mark from this one folder only. It does not change any macOS
security setting.) A ZIP copied by USB stick, AirDrop or a network share normally carries no mark and needs no prompt.
Managed Macs may forbid all of this by policy; then the demo cannot be started from this package.

If something goes wrong
-----------------------
The window prints "DEMO FAILED", the stage and a LOG= path; every run writes a log to output/logs/. Common cases:
  - "This folder is incomplete": extract the WHOLE zip again with Finder (some zip tools drop file permissions).
  - macOS did not let the bundled Python start: see "macOS security prompts" above.
  - The browser did not open: the window prints the path of the dashboard .html file; double-click it.

Contents of this folder
-----------------------
  Start_Demo.command, Start_Demo_Quick_Preview.command   the launchers
  runtime-arm64/, runtime-x86_64/                         bundled Python for Apple Silicon / Intel (do not edit)
  app/                                                    the Orbital Edge program and committed data
  THIRD_PARTY_NOTICES.txt, licenses/                      licences of the bundled components
  output/                                                 created on first run
