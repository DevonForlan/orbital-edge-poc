"""Build the cross-platform (Windows + macOS) portable TAS demo package.

    poc/.venv/Scripts/python packaging/tas-demo/build_tas_package.py          # -> dist/Orbital_Edge_PoC_Demo_{Windows,macOS,CrossPlatform}.zip
    poc/.venv/Scripts/python packaging/tas-demo/build_tas_package.py --no-runtime --no-zip --out <dir>   # program part only (tests)

Standard library only (run it with the project dev environment, because the dashboard's own run-selection rule is
imported). Windows runtime: the python.org embeddable CPython. macOS runtimes: python-build-standalone CPython for
arm64 and x86_64 (one runtime folder per architecture; the launcher picks the right one). Both get the same pinned
wheels (``runtime-requirements.txt``) installed with ``pip --target`` for their platform. Nothing is frozen into an
unsigned executable. Build time needs internet access (python.org, GitHub releases, PyPI); the package needs none.

Reproducible for one commit: sorted entries, fixed timestamps, normalised line endings, fixed file modes, pinned
interpreter and wheel hashes recorded in ``BUILD_INFO.json``.
"""

from __future__ import annotations

import argparse
import email.parser
import hashlib
import json
import re
import shutil
import subprocess
import sys
import tarfile
import urllib.parse
import urllib.request
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import macho  # noqa: E402  (sibling module)

REPO = HERE.parent.parent
POC = REPO / "poc"
DIST = REPO / "dist"
PKG_NAME = "Orbital_Edge_PoC_Demo"
STAGE_ROOT = DIST / "tas-demo"
# the three delivered ZIPs: variant name -> platform folders it contains
VARIANTS = {"Windows": ("Windows",), "macOS": ("macOS",), "CrossPlatform": ("Windows", "macOS")}
CACHE = DIST / ".cache"
ZIP_TIME = (2026, 11, 3, 0, 0, 0)

# --- Windows runtime: python.org embeddable package ---------------------------------------------------------------
WIN_PY_VERSION = "3.13.16"
WIN_EMBED_URL = f"https://www.python.org/ftp/python/{WIN_PY_VERSION}/python-{WIN_PY_VERSION}-embed-amd64.zip"
WIN_EMBED_SHA256 = "97dae5274cc54867065e8d5a3226e48c35017ed332a0fdb0e27d5b5821961297"
VC_DLLS = ("vcruntime140.dll", "vcruntime140_1.dll")
# every native file the embeddable package may contain (reviewed; anything else stops the build)
WIN_REVIEWED_NATIVE = {
    "python.exe", "pythonw.exe", "python3.dll", "python313.dll", "libcrypto-3.dll", "libssl-3.dll", "libffi-8.dll",
    "sqlite3.dll", "vcruntime140.dll", "vcruntime140_1.dll", "_asyncio.pyd", "_bz2.pyd", "_ctypes.pyd", "_decimal.pyd",
    "_elementtree.pyd", "_hashlib.pyd", "_lzma.pyd", "_multiprocessing.pyd", "_overlapped.pyd", "_queue.pyd",
    "_socket.pyd", "_sqlite3.pyd", "_ssl.pyd", "_uuid.pyd", "_wmi.pyd", "_zoneinfo.pyd", "pyexpat.pyd", "select.pyd",
    "unicodedata.pyd", "winsound.pyd"}

# --- macOS runtimes: python-build-standalone ----------------------------------------------------------------------
PBS_RELEASE = "20261026"
MAC_PY_VERSION = "3.13.18"
MAC_RUNTIMES = {
    "arm64": {"triple": "aarch64-apple-darwin", "min_macos": "11.0",
              "sha256": "8392b6ea51d94391befb2c31ebe75463f045d0b69dfcf5e1bb3234e1f5fa3405",
              "platforms": ["macosx_11_0_arm64", "macosx_12_0_arm64", "macosx_13_0_arm64", "macosx_14_0_arm64"]},
    "x86_64": {"triple": "x86_64-apple-darwin", "min_macos": "10.15",
               "sha256": "7412c19d896c99431b74a18a5643e110449a7f9590fbab179c3e5ab27b9aa9e3",
               "platforms": ["macosx_10_9_x86_64", "macosx_10_12_x86_64", "macosx_10_15_x86_64", "macosx_11_0_x86_64"]},
}
MAC_TRIM_PREFIXES = ("include/", "share/", "lib/pkgconfig/", "lib/python3.13/test/", "lib/python3.13/idlelib/",
                     "lib/python3.13/turtledemo/", "lib/python3.13/ensurepip/", "lib/python3.13/config-3.13-darwin/",
                     "lib/python3.13/site-packages/pip",
                     # Tcl/Tk and tkinter are not used by the demo: dropping them also drops their libraries and licences
                     "lib/tcl9", "lib/tk9", "lib/itcl", "lib/thread3", "lib/libtcl", "lib/python3.13/tkinter/",
                     "lib/python3.13/lib-dynload/_tkinter")
MAC_TRIM_BIN = re.compile(r"^bin/(pip|idle|pydoc|python3?(\.13)?-config)")
MAC_LICENCE_DIR = HERE / "third-party" / "cpython-macos"
# licence texts that must exist for the bundled native libraries of the macOS CPython (reviewed, committed)
MAC_REQUIRED_LICENCES = {f"LICENSE.{n}.txt" for n in (
    "bdb", "bzip2", "cpython", "expat", "libedit", "libffi", "liblzma", "libuuid", "mpdecimal", "ncurses", "openssl-3",
    "sqlite", "zlib-ng", "zlib", "zstd")}

# SPDX-style names accepted for redistribution of the pinned wheels; anything else stops the build for human review.
ACCEPTED_LICENSES = ("MIT", "BSD-3-Clause", "BSD-2-Clause", "Apache-2.0", "PSF-2.0", "MPL-2.0", "ISC")
MAX_REL_PATH = 150                       # keep paths short so Windows can extract the macOS folders too (MAX_PATH 260)

# --- the prohibited-content scan (also used by the tests) --------------------------------------------------------
FORBIDDEN_NAMES = {".git", ".github", ".gitattributes", ".gitignore", ".claude", ".venv", "pyvenv.cfg", "__pycache__",
                   ".pytest_cache", ".mypy_cache", ".ruff_cache", "CLAUDE.md", "agent_sessions", "local_reference",
                   "local_review", "node_modules", ".env", ".DS_Store", "__MACOSX"}
FORBIDDEN_SUFFIXES = (".pptx", ".docx", ".pdf", ".pem", ".key", ".p12", ".pfx", ".pyc", ".egg-info", ".log")


def _personal_tokens() -> tuple[str, ...]:
    """Identity strings of the machine doing the build (user name parts, home folder, host name) plus any extra tokens
    in ``OE_SCAN_TOKENS`` (comma separated, e.g. an employer name). Derived at run time so that no personal or company
    name is committed to the repository."""
    import getpass
    import os
    import platform
    stop = {"runner", "admin", "administrator", "user", "users", "root", "ubuntu", "work", "home", "build", "test", "tester",
            "macos", "macbook", "mac", "github", "actions", "buildkitsandbox"}
    found: set[str] = set()
    for raw in (getpass.getuser(), Path.home().name, platform.node(), *os.environ.get("OE_SCAN_TOKENS", "").split(",")):
        for part in re.split(r"[.\s_-]+", raw.lower()):
            if len(part) >= 4 and part not in stop:
                found.add(part)
    return tuple(sorted(found))


PERSONAL_TOKENS = _personal_tokens()
SECRET_PATTERNS = [re.compile(p) for p in (
    r"-----BEGIN (?:RSA |EC |DSA |OPENSSH |ENCRYPTED )?PRIVATE KEY-----", r"ghp_[A-Za-z0-9]{30,}",
    r"github_pat_[A-Za-z0-9_]{30,}", r"AKIA[0-9A-Z]{16}", r"xox[baprs]-[A-Za-z0-9-]{10,}", r"sk-[A-Za-z0-9]{32,}",
    r"(?i)(?:api[_-]?key|secret|token|passwd|password)\s*[:=]\s*['\"][A-Za-z0-9/+_\-]{20,}['\"]",
    r"(?i)[A-Za-z]:\\Users\\[^\\\s\"']+", r"/Users/[A-Za-z0-9._-]+/", r"/home/[A-Za-z0-9._-]+/")]
# Known benign hits in redistributed third-party files, reviewed by hand (path suffix -> what the scanner flags and why it is fine).
SCAN_ALLOW = {
    "site-packages/certifi/cacert.pem": "file-type",                     # public CA root certificates only (no private keys)
    "site-packages/click/utils.py": "pattern",                           # docstring placeholder C:\Users\<user>\AppData
    "site-packages/fastapi-0.143.0.dist-info/METADATA": "pattern",       # example log line in the FastAPI docs
    "venv/scripts/common/Activate.ps1": "pattern",                       # CPython stdlib venv template: example path in a comment
    "dist-info/sboms/pydantic-core.cyclonedx.json": "pattern",           # upstream's build provenance: GitHub-hosted runner path /Users/runner/
}


def _allow(rel: str) -> str | None:
    for suffix, kind in SCAN_ALLOW.items():
        if rel.endswith(suffix):
            return kind
    return None


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def scan_tree(root: Path) -> list[str]:
    """Return human-readable problems: prohibited files / folders, personal paths, secrets, over-long paths."""
    problems: list[str] = []
    for p in sorted(root.rglob("*")):
        rel = p.relative_to(root).as_posix()
        parts = set(p.relative_to(root).parts)
        bad = [n for n in parts if n in FORBIDDEN_NAMES]
        if bad:
            problems.append(f"{rel}: prohibited name {bad[0]}")
            continue
        if len(rel) > MAX_REL_PATH:
            problems.append(f"{rel}: path longer than {MAX_REL_PATH} characters (Windows extraction risk)")
        if p.is_dir():
            continue
        if p.suffix.lower() in FORBIDDEN_SUFFIXES or p.name.lower().endswith(".egg-info"):
            if _allow(rel) != "file-type":
                problems.append(f"{rel}: prohibited file type")
            continue
        data = p.read_bytes()
        low = data.lower()
        for tok in PERSONAL_TOKENS:
            if tok.encode() in low:
                problems.append(f"{rel}: contains personal / internal token '{tok}'")
        if b"\0" not in data[:4096]:                      # text file
            text = data.decode("utf-8", "ignore")
            for pat in SECRET_PATTERNS:
                m = pat.search(text)
                if m and _allow(rel) != "pattern":
                    problems.append(f"{rel}: matches secret / path pattern {pat.pattern[:40]!r}")
    return problems


# --- staging: program, data, documents ---------------------------------------------------------------------------
def _ignore(_dir, names):
    return [n for n in names if n in ("__pycache__", ".pytest_cache") or n.endswith((".pyc", ".egg-info"))]


TEXT_SUFFIXES = (".py", ".json", ".md", ".txt", ".toml", ".cfg", ".csv")


def copy_normalised(src, dst) -> str:
    """Copy for the program and data: text files are shipped with LF, exactly the bytes git commits (``* text=auto
    eol=lf``), whatever line endings the building machine's working tree has (tools on Windows may have written CRLF).
    Otherwise the package would differ per build machine, and the sha256 values the dashboard shows for the shipped
    evidence files would not match the committed ones."""
    src, dst = Path(src), Path(dst)
    data = src.read_bytes()
    if src.suffix.lower() in TEXT_SUFFIXES:
        data = data.replace(b"\r\n", b"\n")
    dst.write_bytes(data)
    return str(dst)


def _copy_text(src: Path, dst: Path, eol: str) -> None:
    """Text files ship with one fixed line ending, whatever the checkout's: CRLF for Windows files, LF for macOS ones."""
    text = src.read_bytes().decode("utf-8").replace("\r\n", "\n")
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_bytes((text.replace("\n", "\r\n") if eol == "crlf" else text).encode("utf-8"))


def stage_app(plat: Path) -> dict:
    """Copy only the program and data the demo needs into ``<plat>/app`` (same layout as the repository)."""
    sys.path.insert(0, str(POC / "src"))
    from orbital_edge.dashboard.adapter import latest_runs          # selection rule of the dashboard itself

    app = plat / "app"
    shutil.copytree(POC / "src", app / "poc" / "src", ignore=_ignore, copy_function=copy_normalised)
    for d in ("scenarios", "policies", "schemas"):
        shutil.copytree(POC / d, app / "poc" / d, ignore=_ignore, copy_function=copy_normalised)
    runs = latest_runs(REPO / "reports" / "runs")
    for d in runs:
        dst = app / "reports" / "runs" / d.parent.name / d.name
        dst.mkdir(parents=True)
        for f in ("manifest.json", "metrics.json", "comparison.md"):
            if (d / f).is_file():
                copy_normalised(d / f, dst / f)
    (app / "reports" / "phase5").mkdir(parents=True)
    for f in ("sweep_manifest.json", "paired_comparisons.json"):
        copy_normalised(REPO / "reports" / "phase5" / f, app / "reports" / "phase5" / f)
    (app / "reports" / "e2e" / "S01").mkdir(parents=True)
    for f in ("manifest.json", "timeline.json", "summary.md"):
        copy_normalised(REPO / "reports" / "e2e" / "S01" / f, app / "reports" / "e2e" / "S01" / f)
    (app / "launcher").mkdir()
    copy_normalised(HERE / "launcher" / "run_demo.py", app / "launcher" / "run_demo.py")
    return {"scenario_runs": [d.parent.name + "/" + d.name for d in runs]}


def _crlf(path: Path) -> bytes:
    return path.read_bytes().decode("utf-8").replace("\r\n", "\n").replace("\n", "\r\n").encode("utf-8")


def notice_bytes(platforms: tuple[str, ...]) -> bytes:
    text = (HERE / "docs" / "NOTICE.txt").read_bytes().decode("utf-8").replace("\r\n", "\n")
    for plat in platforms:
        text += (HERE / "docs" / f"NOTICE_{plat.upper()}.txt").read_bytes().decode("utf-8").replace("\r\n", "\n")
    return text.replace("\n", "\r\n").encode("utf-8")


def readme_first_path(platforms: tuple[str, ...]) -> Path:
    return HERE / "docs" / ("README_FIRST.txt" if len(platforms) > 1 else f"README_FIRST_{platforms[0].upper()}.txt")


def stage_top_docs(root: Path) -> None:
    """The combined (cross-platform) top level; the single-platform ZIPs derive their own versions of these files."""
    (root / "README_FIRST.txt").write_bytes(_crlf(readme_first_path(VARIANTS["CrossPlatform"])))
    (root / "NOTICE.txt").write_bytes(notice_bytes(VARIANTS["CrossPlatform"]))
    for f in ("RUNBOOK.txt", "EVIDENCE_SCOPE_AND_LIMITATIONS.txt"):
        _copy_text(HERE / "docs" / f, root / "docs" / f, "crlf")


# --- wheels and licences ------------------------------------------------------------------------------------------
def install_wheels(site_packages: Path, platforms: list[str], tag: str) -> dict:
    wheels = CACHE / f"wheels-{tag}"
    shutil.rmtree(wheels, ignore_errors=True)
    wheels.mkdir(parents=True)
    plat_args: list[str] = []
    for p in platforms:
        plat_args += ["--platform", p]
    common = ["--only-binary=:all:", *plat_args, "--python-version", "3.13", "--implementation", "cp", "--no-deps",
              "-r", str(HERE / "runtime-requirements.txt")]
    subprocess.run([sys.executable, "-m", "pip", "download", "--disable-pip-version-check", "-q", "-d", str(wheels), *common],
                   check=True)
    hashes = {w.name: sha256_file(w) for w in sorted(wheels.glob("*.whl"))}
    site_packages.mkdir(parents=True, exist_ok=True)
    subprocess.run([sys.executable, "-m", "pip", "install", "--disable-pip-version-check", "-q", "--no-index",
                    "--find-links", str(wheels), "--target", str(site_packages), "--no-compile", "--no-deps",
                    *plat_args, "--python-version", "3.13", "--implementation", "cp", "--only-binary=:all:",
                    "-r", str(HERE / "runtime-requirements.txt")], check=True)
    # no console-script .exe wrappers, no caches, no third-party test suites
    shutil.rmtree(site_packages / "bin", ignore_errors=True)
    for d in list(site_packages.rglob("__pycache__")):
        shutil.rmtree(d, ignore_errors=True)
    for rec in site_packages.glob("*.dist-info/RECORD"):   # drop entries of the removed console-script files (their hashes
        lines = [ln for ln in rec.read_text(encoding="utf-8").splitlines()    # vary per build) and sort for a reproducible ZIP
                 if "/bin/" not in ln.split(",")[0]]
        rec.write_text("\n".join(sorted(lines)) + "\n", encoding="utf-8", newline="\n")
    for d in list(site_packages.rglob("tests")):
        if d.is_dir():
            shutil.rmtree(d, ignore_errors=True)
    return hashes


def _normalise(expr: str) -> str:
    e = expr.strip()
    table = {"MIT License": "MIT", "BSD License": "BSD-3-Clause", "BSD-3-Clause": "BSD-3-Clause", "BSD 3-Clause License": "BSD-3-Clause",
             "Apache Software License": "Apache-2.0", "Apache-2.0": "Apache-2.0", "Apache 2.0": "Apache-2.0",
             "Mozilla Public License 2.0 (MPL 2.0)": "MPL-2.0", "MPL-2.0": "MPL-2.0", "MIT": "MIT",
             "Python Software Foundation License": "PSF-2.0", "PSF-2.0": "PSF-2.0", "ISC": "ISC"}
    return table.get(e, e)


def wheel_licences(site_packages: Path, lic_dir: Path) -> list[dict]:
    """Copy every wheel's own licence files; stop the build on a missing licence file or an unaccepted licence."""
    rows = []
    for di in sorted(site_packages.glob("*.dist-info")):
        meta = email.parser.Parser().parsestr((di / "METADATA").read_text(encoding="utf-8", errors="replace"))
        name, ver = meta["Name"], meta["Version"]
        expr = meta.get("License-Expression") or ""
        if not expr:
            classifiers = [c.split("::")[-1].strip() for c in meta.get_all("Classifier") or [] if c.startswith("License ::")]
            first = (meta.get("License") or "").strip().splitlines()[:1]
            expr = classifiers[-1] if classifiers else (first[0] if first else "")
        files = [p for p in di.rglob("*") if p.is_file() and re.match(r"(?i)(licen[sc]e|copying|notice|authors)", p.name)]
        if not files:
            raise SystemExit(f"{name} {ver}: no licence file found in its dist-info; refusing to redistribute it")
        norm = _normalise(expr)
        if norm not in ACCEPTED_LICENSES:
            raise SystemExit(f"{name} {ver}: licence '{expr}' is not in the accepted list {ACCEPTED_LICENSES}; human review needed")
        dst = lic_dir / f"{name}-{ver}"
        dst.mkdir(parents=True)
        for f in files:
            shutil.copy2(f, dst / f.name)
        rows.append({"name": name, "version": ver, "license": norm, "home": meta.get("Home-page") or "",
                     "files": sorted(f.name for f in files)})
    return rows


def write_notices(plat: Path, rows: list[dict], cpython_line: str, extra: list[str]) -> None:
    lines = ["THIRD-PARTY SOFTWARE REDISTRIBUTED IN THIS FOLDER", "=" * 52, "",
             "Each component below is redistributed unmodified, under its own licence. The licence texts shipped with",
             "each component are in the 'licenses' folder, one sub-folder per component.", "", f"* {cpython_line}"]
    for r in rows:
        lines.append(f"* {r['name']} {r['version']} - {r['license']}" + (f" - {r['home']}" if r["home"] else ""))
    lines += ["", *extra, ""]
    text = "\n".join(lines) + "\n"
    (plat / "THIRD_PARTY_NOTICES.txt").write_bytes((text.replace("\n", "\r\n") if plat.name == "Windows" else text).encode("utf-8"))


# --- Windows ------------------------------------------------------------------------------------------------------
def fetch(url: str, dest: Path, sha256: str) -> Path:
    CACHE.mkdir(parents=True, exist_ok=True)
    if not dest.exists():
        print(f"downloading {url}")
        with urllib.request.urlopen(url, timeout=300) as r, open(dest, "wb") as f:
            shutil.copyfileobj(r, f)
    got = sha256_file(dest)
    if got != sha256:
        dest.unlink()
        raise SystemExit(f"{dest.name}: sha256 mismatch ({got}, expected {sha256}); refusing to bundle it")
    return dest


def stage_windows(root: Path, bundle_vcruntime: bool, with_runtime: bool) -> dict:
    win = root / "Windows"
    info = stage_app(win)
    for b in ("Start_Demo.bat", "Start_Demo_Quick_Preview.bat"):
        _copy_text(HERE / "launcher" / "windows" / b, win / b, "crlf")
    _copy_text(HERE / "docs" / "README_WINDOWS.txt", win / "README.txt", "crlf")
    if not with_runtime:
        return info
    emb = fetch(WIN_EMBED_URL, CACHE / f"python-{WIN_PY_VERSION}-embed-amd64.zip", WIN_EMBED_SHA256)
    rt = win / "runtime"
    with zipfile.ZipFile(emb) as zf:
        zf.extractall(rt)
    if not bundle_vcruntime:
        for name in VC_DLLS:
            (rt / name).unlink()
    # every native file must be one reviewed in WIN_REVIEWED_NATIVE (the embeddable package's own contents)
    unknown = sorted(p.name for p in rt.iterdir() if p.suffix.lower() in (".dll", ".pyd", ".exe") and p.name not in WIN_REVIEWED_NATIVE)
    if unknown:
        raise SystemExit(f"unreviewed native files in the Windows runtime: {unknown}")
    # the interpreter loads only these paths (isolated; PYTHONPATH, user site and the registry are ignored)
    (rt / "python313._pth").write_bytes(b"python313.zip\n.\n../app/poc/src\nLib/site-packages\n")   # bytes: LF on every builder
    hashes = install_wheels(rt / "Lib" / "site-packages", ["win_amd64"], "win")
    rows = wheel_licences(rt / "Lib" / "site-packages", win / "licenses")
    (win / "licenses" / "CPython-embeddable").mkdir()
    shutil.copy2(rt / "LICENSE.txt", win / "licenses" / "CPython-embeddable" / "LICENSE.txt")
    extra: list[str] = []
    if bundle_vcruntime:
        extra += ["MICROSOFT VISUAL C++ RUNTIME (vcruntime140.dll, vcruntime140_1.dll)",
                  "These two files are the unmodified copies from python.org's embeddable package. Python's own licence text",
                  "(licenses\\CPython-embeddable\\LICENSE.txt, 'Additional Conditions for this Windows binary build') says",
                  "that redistribution of the Windows binary build complies with Microsoft's terms provided the conditions",
                  "in MICROSOFT_DISTRIBUTABLE_CODE.txt are met. Read that file: it also contains the terms that apply to",
                  "you as a user of this package."]
        _copy_text(HERE / "docs" / "MICROSOFT_DISTRIBUTABLE_CODE.txt", win / "MICROSOFT_DISTRIBUTABLE_CODE.txt", "crlf")
    else:
        extra += ["The Microsoft Visual C++ runtime is NOT included; the Visual C++ 2015-2022 Redistributable (x64) must be",
                  "installed on the PC (Start_Demo.bat checks and explains)."]
    write_notices(win, rows, f"CPython {WIN_PY_VERSION} (python.org embeddable package, includes its bundled components) - PSF-2.0 "
                  "(see its LICENSE.txt for the bundled third-party components)", extra)
    info.update({"windows": {"embeddable_python": {"version": WIN_PY_VERSION, "url": WIN_EMBED_URL, "sha256": WIN_EMBED_SHA256},
                             "wheels": hashes, "vcruntime_bundled": bundle_vcruntime,
                             "components": [f"{r['name']} {r['version']} ({r['license']})" for r in rows]}})
    return info


# --- macOS --------------------------------------------------------------------------------------------------------
def extract_pbs(tar_path: Path, dest: Path) -> None:
    """Unpack the python-build-standalone ``install_only`` tree into ``dest`` without symlinks, trimming unused parts."""
    t = tarfile.open(tar_path)
    links: dict[str, str] = {}
    for m in t:
        rel = m.name.split("/", 1)[1] if "/" in m.name else m.name
        if not rel or rel.startswith(MAC_TRIM_PREFIXES) or MAC_TRIM_BIN.match(rel) or "__pycache__" in rel or rel.endswith(".pyc"):
            continue
        if m.isdir():
            continue
        if m.issym():
            links[rel] = m.linkname
            continue
        if not m.isfile():
            continue
        out = dest / rel
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_bytes(t.extractfile(m).read())
    # symlinks (bin/python, bin/python3 -> python3.13, ...) are not shipped: the launcher calls bin/python3.13 directly,
    # which keeps the ZIP free of symlinks (robust in every unzip tool) and avoids three copies of a 17 MB binary
    del links


def stage_macos(root: Path, with_runtime: bool) -> dict:
    mac = root / "macOS"
    info = stage_app(mac)
    for c in ("Start_Demo.command", "Start_Demo_Quick_Preview.command"):
        _copy_text(HERE / "launcher" / "macos" / c, mac / c, "lf")
    _copy_text(HERE / "docs" / "README_MACOS.txt", mac / "README.txt", "lf")
    if not with_runtime:
        return info
    present = {p.name for p in MAC_LICENCE_DIR.glob("LICENSE.*.txt")}
    if not MAC_REQUIRED_LICENCES <= present:
        raise SystemExit(f"macOS CPython licence texts missing from the reviewed set: {sorted(MAC_REQUIRED_LICENCES - present)}")
    runtimes: dict = {}
    rows: list[dict] = []
    for arch, cfg in MAC_RUNTIMES.items():
        name = f"cpython-{MAC_PY_VERSION}+{PBS_RELEASE}-{cfg['triple']}-install_only_stripped.tar.gz"
        url = f"https://github.com/astral-sh/python-build-standalone/releases/download/{PBS_RELEASE}/{urllib.parse.quote(name)}"
        tar_path = fetch(url, CACHE / name, cfg["sha256"])
        rt = mac / f"runtime-{arch}"
        extract_pbs(tar_path, rt)
        sp = rt / "lib" / "python3.13" / "site-packages"
        hashes = install_wheels(sp, cfg["platforms"], f"mac-{arch}")
        this = wheel_licences(sp, mac / "licenses" / f"_{arch}")
        survey = macho.survey(rt)
        wrong = sorted(k for k, v in survey["files"].items() if any(s["arch"] != arch for s in v))
        if wrong:
            raise SystemExit(f"{arch} runtime contains Mach-O files of another architecture: {wrong[:5]}")
        if survey["unsigned_arm64"]:
            raise SystemExit(f"arm64 runtime contains Mach-O files without a code signature (they would not run): "
                             f"{survey['unsigned_arm64'][:5]}")
        if not (rt / "bin" / "python3.13").is_file():
            raise SystemExit(f"{arch} runtime has no bin/python3.13")
        runtimes[arch] = {"python_build_standalone": {"release": PBS_RELEASE, "python": MAC_PY_VERSION, "archive": name,
                                                       "url": url, "sha256": cfg["sha256"]},
                          "declared_min_macos": cfg["min_macos"], "macho_min_macos": survey["minos"],
                          "macho_files": len(survey["files"]), "wheels": hashes}
        if not rows:
            rows = this
        elif [(r["name"], r["version"]) for r in this] != [(r["name"], r["version"]) for r in rows]:
            raise SystemExit("the two macOS runtimes were installed with different component sets")
    lic = mac / "licenses"
    for r in rows:                                          # one licence folder per component (identical for both architectures)
        shutil.move(str(lic / "_arm64" / f"{r['name']}-{r['version']}"), str(lic / f"{r['name']}-{r['version']}"))
    shutil.rmtree(lic / "_arm64")
    shutil.rmtree(lic / "_x86_64")
    cp = lic / "CPython-python-build-standalone"
    cp.mkdir()
    for f in sorted(MAC_LICENCE_DIR.iterdir()):
        if f.name in MAC_REQUIRED_LICENCES:
            shutil.copy2(f, cp / f.name)
    extra = ["The macOS CPython is python-build-standalone (PSF-2.0 / CNRI-Python) with statically or dynamically linked",
             "libraries whose licence texts are in licenses/CPython-python-build-standalone/: bzip2, expat, libedit, libffi,",
             "liblzma, libuuid, mpdecimal, ncurses, OpenSSL 3, SQLite, zlib, zlib-ng, zstd, Berkeley DB (bdb) and the CPython",
             "licence itself. (Tcl/Tk and tkinter are not included.)", "",
             "Code signing: the python-build-standalone arm64 binaries carry the linker's ad-hoc signature; nothing in this",
             "folder is signed with an Apple Developer ID or notarized (see README.txt)."]
    write_notices(mac, rows, f"CPython {MAC_PY_VERSION} (python-build-standalone {PBS_RELEASE}, arm64 and x86_64) - PSF-2.0 / "
                  "CNRI-Python (see licenses/CPython-python-build-standalone/)", extra)
    info.update({"macos": {"runtimes": runtimes, "components": [f"{r['name']} {r['version']} ({r['license']})" for r in rows]}})
    return info


# --- checksums, build info, ZIP -----------------------------------------------------------------------------------
def tree_digest(folder: Path) -> str:
    h = hashlib.sha256()
    for p in sorted((x for x in folder.rglob("*") if x.is_file()), key=lambda x: x.relative_to(folder).as_posix()):   # not Path order: it is case-insensitive on Windows
        h.update(p.relative_to(folder).as_posix().encode() + b"\0" + sha256_file(p).encode() + b"\n")
    return h.hexdigest()


def git_state() -> dict:
    def g(*a):
        return subprocess.run(["git", *a], cwd=REPO, capture_output=True, text=True).stdout.strip()
    return {"commit": g("rev-parse", "HEAD"), "dirty": bool(g("status", "--porcelain", "--untracked-files=no"))}


def file_mode(rel: str) -> int:
    if rel.endswith(".command") or re.match(r"^macOS/runtime-[a-z0-9_]+/bin/[^/]+$", rel):
        return 0o755
    return 0o644


def variant_entries(root: Path, variant: str) -> dict[str, bytes]:
    """Files (relative path -> bytes) of one delivered ZIP, derived from the staged cross-platform tree."""
    platforms = VARIANTS[variant]
    entries: dict[str, bytes] = {}
    for p in sorted(root.rglob("*")):
        rel = p.relative_to(root).as_posix()
        if p.is_file() and not (rel.split("/")[0] in ("Windows", "macOS") and rel.split("/")[0] not in platforms):
            entries[rel] = p.read_bytes()
    entries["README_FIRST.txt"] = _crlf(readme_first_path(platforms))
    entries["NOTICE.txt"] = notice_bytes(platforms)
    info = json.loads(entries["BUILD_INFO.json"].decode("utf-8"))
    info["artifact"] = f"{PKG_NAME}_{variant}.zip"
    info["contains"] = list(platforms)
    for plat, key in (("Windows", "windows"), ("macOS", "macos")):
        if plat not in platforms:
            info.pop(key, None)
            info["platforms"].pop(plat, None)
    entries["BUILD_INFO.json"] = (json.dumps(info, indent=2, sort_keys=True) + "\n").encode("utf-8")
    entries.pop("SHA256SUMS.txt", None)
    entries["SHA256SUMS.txt"] = ("\n".join(f"{hashlib.sha256(b).hexdigest()}  {r}" for r, b in sorted(entries.items())) + "\n").encode()
    return entries


def write_zip(root: Path, out: Path, variant: str = "CrossPlatform") -> None:
    out.parent.mkdir(parents=True, exist_ok=True)
    if out.exists():
        out.unlink()
    entries = variant_entries(root, variant)
    names = sorted(entries, key=lambda r: (r != "README_FIRST.txt", r))
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as zf:
        for rel in names:
            zi = zipfile.ZipInfo(f"{PKG_NAME}/{rel}", ZIP_TIME)
            zi.create_system = 3                                   # Unix: macOS honours the mode bits (executables)
            zi.external_attr = (0o100000 | file_mode(rel)) << 16
            zi.compress_type = zipfile.ZIP_DEFLATED
            zf.writestr(zi, entries[rel], compresslevel=9)
    (out.parent / (out.name + ".sha256")).write_text(f"{sha256_file(out)}  {out.name}\n", encoding="ascii")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--no-runtime", action="store_true", help="stage the program, data and documents only (no download)")
    ap.add_argument("--out", type=Path, default=STAGE_ROOT, help="staging folder (default dist/tas-demo)")
    ap.add_argument("--zip-dir", type=Path, default=DIST, help="folder for the three ZIPs (default dist/)")
    ap.add_argument("--no-zip", action="store_true")
    ap.add_argument("--no-bundle-vcruntime", action="store_true",
                    help="do not ship Microsoft's vcruntime140*.dll (the Windows launcher then needs the system Visual C++ "
                         "Redistributable); default: ship them as python.org's embeddable package does, under the conditions in "
                         "MICROSOFT_DISTRIBUTABLE_CODE.txt")
    ap.add_argument("--platform", choices=("all", "windows", "macos"), default="all")
    a = ap.parse_args(argv)

    shutil.rmtree(a.out, ignore_errors=True)
    root = a.out / PKG_NAME
    root.mkdir(parents=True)
    info: dict = {"package": PKG_NAME, "source": git_state(), "platforms": {}}
    if a.platform in ("all", "windows"):
        info.update(stage_windows(root, not a.no_bundle_vcruntime, not a.no_runtime))
    if a.platform in ("all", "macos"):
        mac = stage_macos(root, not a.no_runtime)
        scen = info.get("scenario_runs", mac["scenario_runs"])
        info.update(mac)
        info["scenario_runs"] = scen
    stage_top_docs(root)
    problems = scan_tree(root)
    if problems:
        print("PROHIBITED CONTENT FOUND:\n  " + "\n  ".join(problems), file=sys.stderr)
        return 2
    for plat in ("Windows", "macOS"):
        if (root / plat).is_dir():
            files = [x for x in (root / plat).rglob("*") if x.is_file()]
            info["platforms"][plat] = {"tree_sha256": tree_digest(root / plat), "files": len(files),
                                       "bytes": sum(x.stat().st_size for x in files)}
    (root / "BUILD_INFO.json").write_text(json.dumps(info, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n")
    sums = [f"{sha256_file(p)}  {p.relative_to(root).as_posix()}" for p in sorted(root.rglob("*")) if p.is_file()]
    (root / "SHA256SUMS.txt").write_text("\n".join(sums) + "\n", encoding="utf-8", newline="\n")
    if a.no_zip:
        print(f"staged {root}")
        return 0
    for variant, plats in VARIANTS.items():
        if all((root / p).is_dir() for p in plats):
            out = a.zip_dir / f"{PKG_NAME}_{variant}.zip"
            write_zip(root, out, variant)
            print(f"wrote {out} ({out.stat().st_size / 1e6:.1f} MB), sha256 {sha256_file(out)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
