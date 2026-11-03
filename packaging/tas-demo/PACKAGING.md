# Cross-platform portable TAS demo package (Windows + macOS, zero install) — packaging notes

> Issue #51: Windows-only package (PR #58) superseded by one ZIP for Windows and macOS (2026-11-03). Packaging / distribution only: no product behaviour, metric, schema, evidence, claim or security-boundary change. AI-assisted; requires human review (in particular §4 licensing and §6 macOS security).

## 1. What it is

One ZIP, `Orbital_Edge_PoC_Demo_CrossPlatform.zip` (about 60 MB), with a Windows package and a macOS package inside. The recipient extracts it, opens the folder for their computer, double-clicks one launcher, and the TAS-facing dashboard opens. No Python, pip, PyPI, Git, Docker, Homebrew, Xcode, developer tools, web server or Internet access is needed, and no administrator / root rights (Windows: no Visual C++ Redistributable either, see §4). The demo replays scenario S01 with the real code, builds and verifies the dashboard, opens it in the default browser, and stays on loopback. A clearly labelled Quick Preview launcher opens a dashboard built from the committed S01 timeline instead (no replay executed).

```text
Orbital_Edge_PoC_Demo/
  README_FIRST.txt  NOTICE.txt  BUILD_INFO.json  SHA256SUMS.txt
  docs/      RUNBOOK.txt  EVIDENCE_SCOPE_AND_LIMITATIONS.txt
  Windows/   Start_Demo.bat  Start_Demo_Quick_Preview.bat  README.txt  THIRD_PARTY_NOTICES.txt  MICROSOFT_DISTRIBUTABLE_CODE.txt
             runtime/ (python.org embeddable CPython + pinned wheels + Microsoft vcruntime140*.dll)  licenses/  app/  [output/ after the first run]
  macOS/     Start_Demo.command  Start_Demo_Quick_Preview.command  README.txt  THIRD_PARTY_NOTICES.txt
             runtime-arm64/  runtime-x86_64/ (python-build-standalone CPython + pinned wheels)  licenses/  app/  [output/ after the first run]
```

`app/` is identical in both platform folders (`app/launcher/run_demo.py`, `app/poc/{src,scenarios,policies,schemas}`, `app/reports/{runs,phase5,e2e/S01}`), so each platform folder is self-contained.

## 2. Methods chosen

| | Windows | macOS |
|---|---|---|
| Runtime | python.org **embeddable CPython 3.13.16**, SHA-256 pinned | **python-build-standalone** CPython 3.13.18 (release 20261026), `install_only_stripped`, SHA-256 pinned per architecture |
| Libraries | the repository's locked wheels for `win_amd64` / cp313 | the same pinned versions for `macosx_11_0_arm64` and `macosx_10_12_x86_64` (only `pydantic_core` is native) |
| Entry point | `Start_Demo.bat` → `runtime\python.exe -I -X utf8 app\launcher\run_demo.py` | `Start_Demo.command` (bash) → picks `runtime-arm64` or `runtime-x86_64` by hardware → `python3.13 -I -B -X utf8 app/launcher/run_demo.py` |
| Isolation | `python313._pth` lists only the runtime, the app source and `Lib/site-packages` (PYTHONPATH, registry, user site ignored) | `-I`, a sanitised PATH (`/usr/bin:/bin:/usr/sbin:/sbin`), `PYTHONNOUSERSITE=1`; the launcher verifies that both `orbital_edge` and `pydantic` load from the package (`OE_STRICT_RUNTIME=1`) |
| Not frozen | no new unsigned `.exe`; `python.exe` / `python313.dll` keep the Python Software Foundation Authenticode signature | no `.app`; a `.command` script, so there is no App Translocation or bundle-signing problem |
| Architectures | x64 only | arm64 (macOS 11+) and x86_64 (macOS 10.15+) in separate runtime folders, chosen automatically |

**Why not a universal2 runtime.** python-build-standalone publishes no universal2 CPython, and `pydantic_core` ships separate arm64 and x86_64 wheels; merging them with `lipo` would need macOS tools and would invalidate the existing signatures. Two runtime folders chosen by one launcher give the same "double-click and it works" result without that risk (cost: the macOS folder carries two interpreters, about 20 MB compressed each). Windows ARM64 is not supported (the x64 build runs under Windows' own emulation, but this was not tested).

**Why not PyInstaller-style freezing.** A frozen executable would be a new unsigned binary per build (more antivirus / SmartScreen / Gatekeeper friction) with hidden-import and data-file surprises; the chosen layout runs the same code as the tested source and keeps every licence a visible file.

The build keeps ZIP paths short (a check fails at 150 characters) so that Windows can also extract the macOS folders, and ships no symlinks (the three `bin/python*` links of python-build-standalone are replaced by calling `python3.13` directly).

## 3. Behaviour (identical on both platforms)

- Stages: check the package → replay S01 (`orbital_edge.cli e2e-replay`) → build the dashboard (`orbital_edge.dashboard --timeline`) → verify (eight section headings, one queue row per event, first and last event ids, audit chain valid) → open the page (`os.startfile` on Windows, `/usr/bin/open` on macOS). Numbers are read from the run, never typed in.
- Output location: `output/` inside the platform folder; if that is not writable, `%LOCALAPPDATA%\Orbital_Edge_PoC_Demo\output` (Windows) or `~/Library/Application Support/Orbital_Edge_PoC_Demo/output` (macOS). Each run has its own folder and log; nothing under `app/` or the runtime folders is written. Python bytecode is cached in `output/_pycache` (`PYTHONPYCACHEPREFIX`), never in the program files.
- Failure: `DEMO FAILED`, the stage, the error and `LOG=<path>`; exit code 1. An incomplete folder says to extract the whole ZIP.
- No network: the launcher opens no socket (a test forbids it) and the replay uses loopback only; the clean-room checks audit every socket event of the replay.

## 4. Licensing and redistribution review (per platform; no conclusion from one platform is applied to the other)

Inventory is generated at build time from each wheel's own metadata (the build stops on a missing licence file or a licence outside the accepted list) and shipped as `THIRD_PARTY_NOTICES.txt` plus `licenses/<component>/` in each platform folder.

| Component | Where | Licence | Basis |
|---|---|---|---|
| CPython 3.13.16 embeddable (python.org) | Windows | PSF-2.0; its `LICENSE.txt` also carries the notices of the bundled libraries | shipped unmodified, SHA-256 pinned; Python documents the embeddable package as "intended for acting as part of another application" |
| CPython 3.13.18 (python-build-standalone 20261026), arm64 + x86_64 | macOS | PSF-2.0 / CNRI-Python (`PYTHON.json` of the full archive); bundled libraries: bzip2, expat, libedit, libffi, liblzma, libuuid, mpdecimal, ncurses, OpenSSL 3, SQLite, zlib, zlib-ng, zstd, Berkeley DB | unmodified apart from removing unused parts (pip, headers, man pages, tests, IDLE, turtledemo, Tcl/Tk and tkinter with their libraries and licences); the reviewed licence texts of the upstream `-full` archives are committed in `packaging/tas-demo/third-party/cpython-macos/` (identical for both architectures, source hashes in `SOURCE.json`) and the build fails if a required text is missing |
| pydantic, pydantic-core, annotated-types, annotated-doc, typing-inspection, fastapi, anyio, h11 | both | MIT | wheel licence files |
| starlette, uvicorn, click, colorama, idna, httpx, httpcore | both | BSD-3-Clause | wheel licence files |
| typing_extensions | both | PSF-2.0 | wheel licence file |
| opentelemetry-api | both | Apache-2.0 | wheel licence file (the wheel ships no NOTICE file) |
| certifi | both | MPL-2.0 | file-level copyleft; `cacert.pem` is shipped unmodified with the licence text |
| Microsoft `vcruntime140.dll`, `vcruntime140_1.dll` | Windows only | Microsoft Distributable Code | see below |

**Windows without an external Visual C++ prerequisite.** `python.exe`, `python313.dll` and `pydantic_core` all need `vcruntime140.dll`, so a "no Redistributable" package must carry the two Microsoft files; no other Python packaging route avoids them (a frozen executable would carry the same files). Microsoft's page "Redistribute Visual C++ Files" limits redistribution of the individual binaries to licensed Visual Studio users, which the owner's entitlement does not establish; Python's own licence text for the Windows binary build, however, states that "redistribution of the Windows binary build of the Python interpreter complies with this agreement, provided that you do not" (1) alter Microsoft's notices, (2) use Microsoft's trademarks in your programs' names, (3) distribute the code to run on a platform other than Microsoft operating systems, or (4) include it in malicious, deceptive or unlawful programs, and that distributors must "require distributors and external end users to agree to terms that protect the Microsoft Distributable Code at least as much as Microsoft's own requirements". The package therefore ships the two files **unmodified, exactly as python.org's embeddable zip contains them, only in the Windows folder** (never in the macOS folder), with the quoted text and the four conditions as user terms in `Windows/MICROSOFT_DISTRIBUTABLE_CODE.txt`, plus a way out for anyone who declines (delete the two files; the launcher then needs the system Redistributable and says so). This relies on the Python Software Foundation's statement; it is not an independent legal opinion. **Owner action: confirm the wording before external sending**; `--no-bundle-vcruntime` rebuilds the previous behaviour (system Redistributable required).

**macOS.** No Microsoft code. The licences above come from python-build-standalone's published `-full` archives (the `install_only` archives carry only Python's own `LICENSE.txt`); the file lists of both architectures were compared and are identical. Apple's system libraries are not redistributed (the binaries link against macOS itself). Code signing and notarization: see §6.

The Orbital Edge material (code, scenarios, documents, committed results) is the owner's proprietary pre-validation work (`pyproject.toml`: "Proprietary — internal pre-validation study"); `NOTICE.txt` says "provided for evaluation only, no other licence granted" (owner to confirm). FIRMS data is **not** shipped (only the committed S10 result and the replay-input statement appear in the dashboard).

References: [Using Python on Windows, embeddable package](https://docs.python.org/3/using/windows.html); [Redistribute Visual C++ Files](https://learn.microsoft.com/en-us/cpp/windows/redistributing-visual-cpp-files); [python-build-standalone](https://github.com/astral-sh/python-build-standalone) (release 20261026); [Python licence](https://docs.python.org/3/license.html); each component's own `licenses/` folder.

## 5. Security and privacy

- `build_tas_package.scan_tree` fails the build on prohibited folders/files (`.git`, `.github`, `.claude`, `CLAUDE.md`, `agent_sessions`, `.venv`, `pyvenv.cfg`, caches, `.env`, keys, business documents, `.DS_Store`), personal or internal tokens (derived at build time from the building user's name, home folder and host name plus `OE_SCAN_TOKENS`, so no name is committed), personal absolute paths, secret patterns and over-long paths. Reviewed third-party hits are allow-listed with a reason (public CA bundle, three documentation placeholders, upstream's SBOM that records a GitHub-hosted runner path).
- Every Windows native file must be in a reviewed list; every macOS Mach-O file must have the architecture of its runtime folder, and every arm64 file a code-signature load command (otherwise Apple Silicon would refuse to run it): both are enforced by the build and by `verify_package.py` (`macho.py` parses the binaries without a Mac).
- No console-script wrappers, no telemetry, no network code in the launcher; delivery stays loopback-only (the product's own rule is unchanged).

## 6. macOS Gatekeeper, signing, notarization

- **Status (stated in the package, never hidden):** nothing is signed with an Apple Developer ID and nothing is notarized — no Apple Developer identity or certificate is available to this project. The python-build-standalone arm64 binaries carry the linker's **ad-hoc** signature (verified by parsing `LC_CODE_SIGNATURE`; `codesign` output is recorded by the macOS clean-room run); the x86_64 binaries are unsigned (Intel needs no signature).
- **Expected first-run experience.** A ZIP downloaded with a browser or received by e-mail gets the `com.apple.quarantine` attribute, which Archive Utility copies to the extracted files; Gatekeeper then blocks the first launch of an unsigned, un-notarized script ("cannot be opened because Apple cannot check it for malicious software"). Least-risk standard approval, documented in `macOS/README.txt` and `README_FIRST.txt`: macOS 14 and earlier — Control-click → Open → Open; macOS 15 and later — System Settings → Privacy & Security → Open Anyway (right-click Open no longer overrides). The launcher then checks that the bundled Python can start; if macOS still blocks it, the window explains the same approval and, as an alternative that touches only this folder, `xattr -dr com.apple.quarantine <folder>` (printed as advice, never run by the launcher). Gatekeeper is never switched off, and the launcher never removes quarantine attributes or changes any security setting by itself. A ZIP copied by USB stick, AirDrop or a share carries no quarantine and needs no prompt.
- **Observed on GitHub-hosted runners (headless, no Gatekeeper dialog), recorded by `cleanroom_verify_macos.sh`:** `codesign -dv` of the arm64 interpreter reports `flags=0x20002(adhoc,linker-signed)` and `codesign --verify` succeeds; the x86_64 interpreter is "not signed at all"; `spctl --assess --type execute` rejects both (no Developer ID, not notarized); an interpreter carrying a `com.apple.quarantine` attribute still starts when launched from a script in a non-GUI session (exit 0). This is a record of facts, not a claim about what a Finder double-click shows.
- **What could not be observed here.** Gatekeeper's dialog needs a GUI session; the GitHub-hosted macOS runners are headless, so the clean-room run only records `codesign`/`spctl` verdicts and what happens when a quarantined interpreter is started from a script. The exact dialog wording on each macOS version is therefore taken from Apple's published behaviour, not from a screenshot.
- To remove the prompt entirely the owner would need an Apple Developer ID certificate (code signing with the hardened runtime, notarization with `notarytool`, stapling); that is out of scope until such an identity exists.

## 7. Build, reproduce, verify

```bash
# project dev environment (poc/.venv); internet access to python.org, GitHub releases and PyPI at build time only
poc/.venv/Scripts/python packaging/tas-demo/build_tas_package.py          # dist/tas-demo/ and dist/Orbital_Edge_PoC_Demo_CrossPlatform.zip (+ .sha256)
poc/.venv/Scripts/python packaging/tas-demo/verify_package.py dist/Orbital_Edge_PoC_Demo_CrossPlatform.zip
```

`dist/` is git-ignored: the ZIP is a build artefact, not committed. The ZIP is byte-reproducible for one commit (sorted entries, fixed timestamps and modes, normalised line endings, order-stable `RECORD` files, pinned interpreter and wheel hashes); `BUILD_INFO.json` records the commit, the runtime versions and hashes, the wheel hashes, the component list and a tree digest per platform folder, and `SHA256SUMS.txt` lists every file. A different commit gives a different `BUILD_INFO.json`, so a different ZIP hash. CI (`.github/workflows/tas-package.yml`) builds the ZIP, runs the static verification, builds it a second time and compares the hashes, then runs the clean-room scripts on clean GitHub-hosted machines.

Verification layers:
1. `poc/tests/test_tas_package.py` (normal suite, offline): layout, identical `app/`, no prohibited or personal content, checksums, ZIP modes and line endings, reproducibility of a staged tree, the real launcher run from both platform folders with the interpreter of the test (fresh replay, quick preview, numbers equal to the run manifest, program files unchanged, no caches, incomplete-package failure), batch/command launcher contracts (no `sudo`, `brew`, `pip`, network, `spctl`, no quarantine removal by the script), Mach-O inspector on synthetic binaries, verifier negative tests, pinned versions, licence texts, documents (evidence boundary, no positive forbidden claim, no developer tool listed as a requirement).
2. `verify_package.py` (static, on the real ZIP, any OS).
3. `cleanroom/cleanroom_verify.ps1` (Windows) and `cleanroom/cleanroom_verify_macos.sh` (macOS): the ZIP alone is copied to a fresh folder outside the repository (name with a space and non-ASCII characters), extracted (Windows: `Expand-Archive`; macOS: `ditto -x -k`, plus `unzip`), run with a sanitised environment (no Python / Git / pip / Homebrew on PATH, no `PYTHON*` variables, proxy variables to a dead port, a private HOME on macOS). Checked: fresh replay (150 records / 150 downlinked (simulated) / 150 acknowledged / audit chain valid), the dashboard's eight sections and 150 queue rows, reproduction of the committed S01 run fingerprint, rerun, quick preview, no personal strings, `app/` and runtime folders byte-identical after the runs, no `__pycache__`, every socket event of an audited replay is loopback, the incomplete-folder message, the read-only fallback; Windows additionally proves that `vcruntime140.dll` is loaded from the package; macOS additionally checks the execute bits after extraction, the runtime's architecture and records `codesign`/`spctl`/quarantine facts.

## 8. Known limitations

- Executed (clean-room scripts): a Windows 11 development PC, a GitHub-hosted Windows runner (windows-2025), a GitHub-hosted macOS 14 Apple Silicon runner (arm64 runtime) and a GitHub-hosted macOS 15 Intel runner (x86_64 runtime). The arm64 runtime was not executed on Intel hardware nor the x86_64 runtime on Apple Silicon (including under Rosetta), and the other runtime of each Mac was only inspected structurally (architecture, signatures, execute bits). Anything else (other Windows or macOS versions, real Finder / Gatekeeper dialogs, physical Macs, Windows ARM64) is untested.
- Unsigned on both platforms (Windows: the `.bat` files carry no Authenticode signature; macOS: §6). A managed PC or Mac may block downloaded scripts.
- The two Microsoft runtime files are redistributed on the strength of Python's licence text (§4); owner confirmation recommended.
- The dashboard page is about 1.9 MB for the 150-event S01 timeline and grows about 11 KB per event (`design/13_DASHBOARD.md`).
- The ZIP is a local build artefact; no release tag is created.
