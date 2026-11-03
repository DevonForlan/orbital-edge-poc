# Portable TAS demo package (Windows, zero install) — packaging notes

> Issue #51, owner decision "Solution B" (2026-11-03). Packaging / distribution only: no product behaviour, metric, schema, evidence, claim or security-boundary change. AI-assisted; requires human review (in particular §4, licensing).

## 1. What it is

One ZIP, `Orbital_Edge_PoC_Demo_Windows.zip`, that a recipient extracts and starts with a double-click on `Start_Demo.bat`. No Python, pip, PyPI, Git, Docker, PATH change, web server, token or administrator right is needed. The package replays scenario S01 with the real code, builds the story-first dashboard from that fresh run, verifies it, and opens it in the default browser. `Start_Demo_Quick_Preview.bat` opens a dashboard built from the committed S01 timeline instead (labelled QUICK PREVIEW on screen, in the log and in the file name; no replay is executed).

```text
Orbital_Edge_PoC_Demo/
  Start_Demo.bat  Start_Demo_Quick_Preview.bat  README.txt  NOTICE.txt  THIRD_PARTY_NOTICES.txt
  docs/      RUNBOOK.txt  EVIDENCE_SCOPE_AND_LIMITATIONS.txt
  licenses/  one folder per redistributed component (its own licence files)
  runtime/   python.org embeddable CPython 3.13 + Lib/site-packages (pinned wheels)
  app/       launcher/run_demo.py · poc/{src,scenarios,policies,schemas} · reports/{runs,phase5,e2e/S01} · BUILD_INFO.json
  output/    created on first run: run-<stamp>/ (dashboard, e2e/) and logs/   (outside the immutable program files)
```

## 2. Choice of method

| Criterion | Embeddable CPython + pinned wheels (chosen) | PyInstaller-style frozen `.exe` |
|---|---|---|
| Reliability | the same interpreter and the same code paths as the tested source; plain files | extra freezing layer; hidden-import and data-file surprises, harder to debug |
| Offline | yes | yes |
| SmartScreen / antivirus | `python.exe` and `python313.dll` are the unmodified binaries from python.org with a valid Authenticode signature of the Python Software Foundation (checked with `Get-AuthenticodeSignature`); the entry point is a `.bat`; no new executable is produced | a new unsigned executable per build; one-file bootloaders are a frequent antivirus false-positive source |
| Size | about 15 MB ZIP, about 35 MB extracted | similar or larger |
| Reproducibility | wheels pinned and hashed, interpreter hash pinned, ZIP sorted with fixed timestamps | depends on the freezer and hooks |
| Maintainability | a requirements file and a 300-line stdlib build script | spec file and hooks to maintain |
| Licensing | same component set; each component and its licence is a visible file | same component set, licences buried in the bundle |

Chosen: **embeddable CPython + pinned wheels**. The Python documentation describes the embeddable package as "intended for acting as part of another application" and tells embedders to install third-party packages alongside it and to edit the `._pth` file ([Using Python on Windows, §4.2](https://docs.python.org/3/using/windows.html)). `runtime/python313._pth` lists only `python313.zip`, `.`, `../app/poc/src` and `Lib/site-packages`, so the interpreter ignores `PYTHONPATH`, the registry and the user site, and the package cannot pick up code from anywhere else (the launcher also verifies that the loaded `orbital_edge` is the packaged one).

## 3. Behaviour

- `Start_Demo.bat` → `runtime\python.exe -I -X utf8 app\launcher\run_demo.py` (isolated mode, UTF-8 console text). No PowerShell, no execution-policy change.
- Stages: check the package → replay S01 (`orbital_edge.cli e2e-replay`) → build the dashboard (`orbital_edge.dashboard --timeline`) → verify (eight section headings, one queue row per event, first and last event ids, audit chain valid) → open the page (`os.startfile`). Numbers are read from the run, never typed in.
- Output location: `output\` next to the launcher; if that folder is not writable, `%LOCALAPPDATA%\Orbital_Edge_PoC_Demo\output`. Each run has its own folder; nothing under `app\` or `runtime\` is ever written (`PYTHONDONTWRITEBYTECODE`, no `__pycache__`).
- Failure: `DEMO FAILED`, the stage, the error and `LOG=<path>`; exit code 1. A lone `.bat` or a missing file says to extract the whole ZIP; a missing Visual C++ runtime prints Microsoft's download link.
- No network: no code path in the launcher opens a socket (a test forbids it); the replay uses loopback only; the clean-room check audits every socket event of the replay.

## 4. Licensing and redistribution review

Inventory (generated at build time from each wheel's own metadata; the build stops if a component has no licence file or a licence outside the accepted list): see `THIRD_PARTY_NOTICES.txt` in the package and `licenses/<component>/`.

| Component | Licence | Note |
|---|---|---|
| CPython 3.13.16 embeddable (python.org) | PSF-2.0; its `LICENSE.txt` also carries the notices of bundled libraries (OpenSSL, libffi, SQLite, expat, …) | shipped unmodified, SHA-256 pinned in the build script |
| pydantic, pydantic-core, annotated-types, annotated-doc, typing-inspection, fastapi, anyio, h11 | MIT | |
| starlette, uvicorn, click, colorama, idna, httpx, httpcore | BSD-3-Clause | |
| typing_extensions | PSF-2.0 | |
| opentelemetry-api | Apache-2.0 | no NOTICE file is shipped in the wheel |
| certifi | MPL-2.0 | file-level copyleft; `cacert.pem` is shipped unmodified together with the licence text and the project's source location |

Findings, stated as facts, not as legal conclusions:

1. **Microsoft Visual C++ runtime (`vcruntime140.dll`, `vcruntime140_1.dll`).** Microsoft's page "Redistribute Visual C++ Files" says redistribution of individual runtime binaries "is limited to licensed Visual Studio users and is subject to Microsoft Software License Terms"; the `LICENSE.txt` inside python.org's embeddable package says that anyone who further distributes programs including the Microsoft Distributable Code must pass on Microsoft's distribution requirements. The project owner's entitlement is unknown, so under the owner's rule "do not redistribute anything whose terms are unclear" **the two DLLs are removed from the package by default**. `Start_Demo.bat` checks for the system copy (the Visual C++ 2015–2022 Redistributable x64, present on almost every current Windows 10/11 PC) and prints Microsoft's official download link if it is missing. Consequence: on a PC without that redistributable, the demo needs one Microsoft installer (which may need administrator rights) before it can start; this is the only residual prerequisite and is documented in the TAS README. If the owner confirms the right to redistribute, `build_tas_package.py --bundle-vcruntime` ships the two files (and the notices text changes accordingly); the clean-room script then also covers that variant.
2. **pydantic-core** is a compiled Rust extension; the upstream wheel ships one `LICENSE` (MIT) and is redistributed unmodified. It does not carry separate notices for the Rust crates linked statically into the binary; that is how upstream publishes it.
3. **certifi / MPL-2.0**: redistributed unmodified with the licence text; no changes to covered files.
4. **The Orbital Edge material** (code, scenarios, documents, committed results) is the owner's proprietary pre-validation work ("Proprietary — internal pre-validation study" in `pyproject.toml`). `NOTICE.txt` says: provided for evaluation only, no other licence granted; the owner should confirm that wording before external sending.
5. FIRMS data is **not** shipped in the package (only the committed S10 result row and replay-input statement appear in the dashboard).

References: [Using Python on Windows](https://docs.python.org/3/using/windows.html) (embeddable package); [Redistribute Visual C++ Files](https://learn.microsoft.com/en-us/cpp/windows/redistributing-visual-cpp-files) (Microsoft); [Python licence](https://docs.python.org/3/license.html); each component's own `licenses/` folder.

## 5. Security and privacy

- `build_tas_package.scan_tree` fails the build on: prohibited folders/files (`.git`, `.github`, `.claude`, `CLAUDE.md`, `agent_sessions`, `.venv`, caches, `.env`, keys, business documents), personal or internal tokens (derived at build time from the building user's name, home folder and host name, plus any extra tokens in `OE_SCAN_TOKENS`, e.g. an employer name, so that no name is committed to the repository; the release build was also scanned with the employer and project-folder names), personal absolute paths, and secret patterns (private keys, GitHub / AWS / Slack / API-key shapes). Three reviewed third-party hits are allow-listed explicitly with a reason in the script (the public CA bundle `cacert.pem`; a docstring placeholder in `click`; a docs example in the FastAPI wheel metadata).
- No console-script `.exe` wrappers are shipped (pip's `bin\` is deleted); the only executables are the unmodified python.org binaries.
- No telemetry; no network call; delivery stays loopback-only (the product's own rule is unchanged).
- Replay secrets are generated in memory per run (`OE_WHSEC_*` is never needed).

## 6. Build and reproduce

```bash
# needs the project dev environment (poc/.venv), internet access to python.org and PyPI (build time only)
poc/.venv/Scripts/python packaging/tas-demo/build_tas_package.py        # dist/tas-demo/ and dist/Orbital_Edge_PoC_Demo_Windows.zip (+ .sha256)
poc/.venv/Scripts/python packaging/tas-demo/build_tas_package.py --no-runtime --no-zip --out <dir>   # program part only (tests)
```

`dist/` is git-ignored: the ZIP is a build artefact, not committed. The ZIP is byte-reproducible for a given commit (two consecutive builds gave the same SHA-256): entries are sorted with fixed timestamps, text files are normalised to CRLF, `RECORD` files are made order-stable, and `app/BUILD_INFO.json` records the commit, the interpreter hash, every wheel's SHA-256 and the component list. A different commit gives a different `BUILD_INFO.json` and therefore a different ZIP hash.

## 7. Verification

- `poc/tests/test_tas_package.py` (offline, in the normal suite): layout; no prohibited or personal content; only the dashboard's own run selection shipped; the real launcher run from the staged package (fresh replay and quick preview, numbers equal to the run manifest, labelled correctly, second run in its own folder, program files unchanged, no caches, incomplete-package failure); batch files and launcher contract; pinned versions equal `poc/requirements-lock.txt`; documents state the evidence boundary and contain no positive forbidden claim.
- `cleanroom/cleanroom_verify.ps1 -Zip <zip>` (Windows, by hand, results recorded in the PR and on Issue #39): the ZIP alone is copied to a fresh folder outside the repository (name with a space and non-ASCII characters), extracted, and run with a sanitised environment (no Python/py/Git/pip on PATH, no `PYTHON*`/`PIP_*` variables, proxy variables pointing at a dead port). Checks: fresh replay, rerun, quick preview, eight dashboard sections, S01 result (150 records / 150 downlinked (simulated) / 150 acknowledged / audit chain valid) and reproduction of the committed S01 run fingerprint and space-section hash, no personal strings in outputs, `app\` and `runtime\` byte-identical after the runs (nothing installed), no `__pycache__`, an existing `%TEMP%\oe-demo` untouched, every socket event of an audited replay is loopback (`cleanroom/net_audit.py`), the incomplete-folder message, the missing-Visual-C++ message, and the per-user fallback when the package folder is not writable.
- Not isolated by the clean-room script: it runs on the same machine and user account as development (no Windows Sandbox or VM is available here), with Windows' own components, the default browser and the Visual C++ runtime present; the "no network" evidence is the socket audit plus the absence of any network code, not a disabled network adapter (changing the firewall needs administrator rights).

## 8. Known limitations

- Windows 10/11 x64 only; checked on one Windows 11 machine. No other Windows build, 32-bit, ARM or non-Windows system was tested.
- Unsigned: the `.bat` files and the two packaging folders carry no Authenticode signature (`python.exe` is the signed PSF binary). A ZIP received from the internet may trigger Windows' "from the internet" prompt or SmartScreen; the README explains "Unblock" before extracting. A managed PC may block `.bat` files by policy.
- Needs the Visual C++ 2015–2022 Redistributable (x64) unless built with `--bundle-vcruntime` (§4, item 1).
- The dashboard page is about 1.9 MB for the 150-event S01 timeline and grows roughly 11 KB per event (`design/13_DASHBOARD.md`).
- No release tag is created; the ZIP is a local build artefact.
