"""Build the portable TAS demo package (Windows x64, zero install).

    poc/.venv/Scripts/python packaging/tas-demo/build_tas_package.py   # (project dev environment) -> dist/tas-demo/ and dist/Orbital_Edge_PoC_Demo_Windows.zip
    poc/.venv/Scripts/python packaging/tas-demo/build_tas_package.py --no-runtime # staging only (no download); used by the offline tests

Standard library only. The runtime is the python.org "embeddable package" (CPython 3.13, PSF licence) plus the
pinned wheels of ``runtime-requirements.txt``, installed into the package with ``pip --target`` for the
win_amd64 / cp313 platform. Nothing is frozen into an unsigned executable. Build time needs internet access to
python.org and PyPI; the resulting package needs neither.

The ZIP is reproducible for a given commit and runtime: entries are sorted, timestamps fixed, and the wheel and
interpreter hashes are recorded in ``app/BUILD_INFO.json``.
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
import urllib.request
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent
POC = REPO / "poc"
DIST = REPO / "dist"
PKG_NAME = "Orbital_Edge_PoC_Demo"
STAGE_ROOT = DIST / "tas-demo"
ZIP_PATH = DIST / "Orbital_Edge_PoC_Demo_Windows.zip"
CACHE = DIST / ".cache"

PY_VERSION = "3.13.16"
EMBED_URL = f"https://www.python.org/ftp/python/{PY_VERSION}/python-{PY_VERSION}-embed-amd64.zip"
EMBED_SHA256 = "97dae5274cc54867065e8d5a3226e48c35017ed332a0fdb0e27d5b5821961297"   # sha256 of the file fetched from python.org
ZIP_TIME = (2026, 11, 3, 0, 0, 0)

# SPDX-style names accepted for redistribution in this package; anything else stops the build for human review.
ACCEPTED_LICENSES = ("MIT", "BSD-3-Clause", "BSD-2-Clause", "Apache-2.0", "PSF-2.0", "MPL-2.0", "ISC")

# --- the prohibited-content scan (also used by the tests) --------------------------------------------------------
FORBIDDEN_NAMES = {".git", ".github", ".gitattributes", ".gitignore", ".claude", ".venv", "venv", "__pycache__",
                   ".pytest_cache", ".mypy_cache", ".ruff_cache", "CLAUDE.md", "agent_sessions", "local_reference",
                   "local_review", "node_modules", ".env"}
FORBIDDEN_SUFFIXES = (".pptx", ".docx", ".pdf", ".pem", ".key", ".p12", ".pfx", ".pyc", ".egg-info", ".log")
def _personal_tokens() -> tuple[str, ...]:
    """Identity strings of the machine doing the build (user name parts, home folder, host name) plus any extra tokens
    in ``OE_SCAN_TOKENS`` (comma separated, e.g. an employer name). Derived at run time so that no personal or company
    name is committed to the repository."""
    import getpass
    import os
    import platform
    stop = {"runner", "admin", "administrator", "user", "users", "root", "ubuntu", "work", "home", "build", "test", "tester"}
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
# Known benign hits in redistributed third-party files, reviewed by hand (path -> what the scanner flags and why it is fine).
SCAN_ALLOW = {
    "runtime/Lib/site-packages/certifi/cacert.pem": "file-type",                     # public CA root certificates only (no private keys)
    "runtime/Lib/site-packages/click/utils.py": "pattern",                           # docstring placeholder C:\Users\<user>\AppData
    "runtime/Lib/site-packages/fastapi-0.143.0.dist-info/METADATA": "pattern",       # example log line in the FastAPI docs
}


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def scan_tree(root: Path) -> list[str]:
    """Return human-readable problems: prohibited files / folders, personal paths, secrets. Empty = clean."""
    problems: list[str] = []
    for p in sorted(root.rglob("*")):
        rel = p.relative_to(root).as_posix()
        parts = set(p.relative_to(root).parts)
        bad = [n for n in parts if n in FORBIDDEN_NAMES]
        if bad:
            problems.append(f"{rel}: prohibited name {bad[0]}")
            continue
        if p.is_dir():
            continue
        if p.suffix.lower() in FORBIDDEN_SUFFIXES or p.name.lower().endswith(".egg-info"):
            if SCAN_ALLOW.get(rel) != "file-type":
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
                if m and SCAN_ALLOW.get(rel) != "pattern":
                    problems.append(f"{rel}: matches secret / path pattern {pat.pattern[:40]!r}")
    return problems


# --- staging -----------------------------------------------------------------------------------------------------
def _ignore(_dir, names):
    return [n for n in names if n in ("__pycache__", ".pytest_cache") or n.endswith((".pyc", ".egg-info"))]


def stage_app(pkg: Path) -> dict:
    """Copy only the program and data the demo needs into ``<pkg>/app`` (same layout as the repository)."""
    sys.path.insert(0, str(POC / "src"))
    from orbital_edge.dashboard.adapter import latest_runs          # selection rule of the dashboard itself

    app = pkg / "app"
    shutil.copytree(POC / "src", app / "poc" / "src", ignore=_ignore)
    for d in ("scenarios", "policies", "schemas"):
        shutil.copytree(POC / d, app / "poc" / d, ignore=_ignore)
    runs = latest_runs(REPO / "reports" / "runs")
    for d in runs:
        dst = app / "reports" / "runs" / d.parent.name / d.name
        dst.mkdir(parents=True)
        for f in ("manifest.json", "metrics.json", "comparison.md"):
            if (d / f).is_file():
                shutil.copy2(d / f, dst / f)
    (app / "reports" / "phase5").mkdir(parents=True)
    for f in ("sweep_manifest.json", "paired_comparisons.json"):
        shutil.copy2(REPO / "reports" / "phase5" / f, app / "reports" / "phase5" / f)
    (app / "reports" / "e2e" / "S01").mkdir(parents=True)
    for f in ("manifest.json", "timeline.json", "summary.md"):
        shutil.copy2(REPO / "reports" / "e2e" / "S01" / f, app / "reports" / "e2e" / "S01" / f)
    (app / "launcher").mkdir()
    shutil.copy2(HERE / "launcher" / "run_demo.py", app / "launcher" / "run_demo.py")
    for b in ("Start_Demo.bat", "Start_Demo_Quick_Preview.bat"):
        shutil.copy2(HERE / "launcher" / b, pkg / b)
    return {"scenario_runs": [d.parent.name + "/" + d.name for d in runs]}


def stage_docs(pkg: Path) -> None:
    for f in ("README.txt", "NOTICE.txt"):
        shutil.copy2(HERE / "docs" / f, pkg / f)
    (pkg / "docs").mkdir()
    for f in ("RUNBOOK.txt", "EVIDENCE_SCOPE_AND_LIMITATIONS.txt"):
        shutil.copy2(HERE / "docs" / f, pkg / "docs" / f)


def fetch_embeddable() -> Path:
    CACHE.mkdir(parents=True, exist_ok=True)
    z = CACHE / f"python-{PY_VERSION}-embed-amd64.zip"
    if not z.exists():
        print(f"downloading {EMBED_URL}")
        with urllib.request.urlopen(EMBED_URL, timeout=120) as r, open(z, "wb") as f:
            shutil.copyfileobj(r, f)
    got = sha256_file(z)
    if got != EMBED_SHA256:
        z.unlink()
        raise SystemExit(f"embeddable Python sha256 mismatch: {got} (expected {EMBED_SHA256}); refusing to bundle it")
    return z


VC_DLLS = ("vcruntime140.dll", "vcruntime140_1.dll")


def stage_runtime(pkg: Path, bundle_vcruntime: bool) -> dict:
    rt = pkg / "runtime"
    emb = fetch_embeddable()
    with zipfile.ZipFile(emb) as zf:
        zf.extractall(rt)
    if not bundle_vcruntime:
        # Microsoft limits redistribution of the Visual C++ runtime binaries to licensed Visual Studio users
        # (learn.microsoft.com/cpp/windows/redistributing-visual-cpp-files), so they are NOT shipped by default.
        # Start_Demo.bat checks for the system copy and explains what to do when it is missing.
        for name in VC_DLLS:
            (rt / name).unlink()
    sp = rt / "Lib" / "site-packages"
    sp.mkdir(parents=True)
    # the interpreter loads only these paths (isolated; PYTHONPATH, user site and the registry are ignored)
    (rt / "python313._pth").write_text("python313.zip\n.\n../app/poc/src\nLib/site-packages\n", encoding="ascii")
    wheels = CACHE / "wheels"
    shutil.rmtree(wheels, ignore_errors=True)
    wheels.mkdir(parents=True)
    common = ["--only-binary=:all:", "--platform", "win_amd64", "--python-version", "3.13", "--implementation", "cp",
              "--no-deps", "-r", str(HERE / "runtime-requirements.txt")]
    subprocess.run([sys.executable, "-m", "pip", "download", "--disable-pip-version-check", "-q", "-d", str(wheels), *common],
                   check=True)
    hashes = {w.name: sha256_file(w) for w in sorted(wheels.glob("*.whl"))}
    subprocess.run([sys.executable, "-m", "pip", "install", "--disable-pip-version-check", "-q", "--no-index",
                    "--find-links", str(wheels), "--target", str(sp), "--no-compile", "--no-deps",
                    "--platform", "win_amd64", "--python-version", "3.13", "--implementation", "cp",
                    "--only-binary=:all:", "-r", str(HERE / "runtime-requirements.txt")], check=True)
    # no console-script launchers (unsigned exe wrappers), no caches, no third-party test suites
    shutil.rmtree(sp / "bin", ignore_errors=True)
    for d in list(sp.rglob("__pycache__")):
        shutil.rmtree(d, ignore_errors=True)
    for rec in sp.glob("*.dist-info/RECORD"):          # drop entries of the removed console-script .exe files (their hashes
        lines = [ln for ln in rec.read_text(encoding="utf-8").splitlines()    # vary per build) and sort for a reproducible ZIP
                 if not ln.startswith("../../bin/")]
        rec.write_text("\n".join(sorted(lines)) + "\n", encoding="utf-8", newline="\n")
    for d in list(sp.rglob("tests")):
        if d.is_dir():
            shutil.rmtree(d, ignore_errors=True)
    return {"embeddable_python": {"version": PY_VERSION, "url": EMBED_URL, "sha256": EMBED_SHA256}, "wheels": hashes,
            "vcruntime_bundled": bundle_vcruntime}


def collect_licences(pkg: Path, bundle_vcruntime: bool) -> list[dict]:
    """Copy every redistributed component's own licence files and write THIRD_PARTY_NOTICES.txt."""
    sp = pkg / "runtime" / "Lib" / "site-packages"
    lic_dir = pkg / "licenses"
    lic_dir.mkdir()
    rows = []
    for di in sorted(sp.glob("*.dist-info")):
        meta = email.parser.Parser().parsestr((di / "METADATA").read_text(encoding="utf-8", errors="replace"))
        name, ver = meta["Name"], meta["Version"]
        expr = meta.get("License-Expression") or ""
        if not expr:
            classifiers = [c.split("::")[-1].strip() for c in meta.get_all("Classifier") or [] if c.startswith("License ::")]
            expr = classifiers[-1] if classifiers else (meta.get("License") or "").strip().splitlines()[0:1] and (meta.get("License") or "").strip().splitlines()[0]
        files = [p for p in di.rglob("*") if p.is_file() and re.match(r"(?i)(licen[sc]e|copying|notice|authors)", p.name)]
        if not files:
            raise SystemExit(f"{name} {ver}: no licence file found in its dist-info; refusing to redistribute it")
        norm = _normalise(expr)
        if norm not in ACCEPTED_LICENSES:
            raise SystemExit(f"{name} {ver}: licence '{expr}' is not in the accepted list {ACCEPTED_LICENSES}; human review needed")
        dst = lic_dir / f"{name}-{ver}"
        dst.mkdir()
        for f in files:
            shutil.copy2(f, dst / f.name)
        rows.append({"name": name, "version": ver, "license": norm, "declared": expr, "home": meta.get("Home-page") or "",
                     "files": sorted(f.name for f in files)})
    py_lic = pkg / "runtime" / "LICENSE.txt"
    (lic_dir / "CPython-embeddable").mkdir()
    shutil.copy2(py_lic, lic_dir / "CPython-embeddable" / "LICENSE.txt")
    rows.insert(0, {"name": "CPython (python.org embeddable package, includes its bundled components)", "version": PY_VERSION,
                    "license": "PSF-2.0 (see its LICENSE.txt for bundled third-party components)", "declared": "PSF-2.0",
                    "home": "https://www.python.org/", "files": ["LICENSE.txt"]})
    lines = ["THIRD-PARTY SOFTWARE REDISTRIBUTED IN THIS PACKAGE", "=" * 52, "",
             "Each component below is redistributed unmodified, under its own licence. The licence texts shipped with",
             "each component are in the 'licenses' folder, one sub-folder per component.", ""]
    for r in rows:
        lines.append(f"* {r['name']} {r['version']} - {r['license']}" + (f" - {r['home']}" if r["home"] else ""))
    if bundle_vcruntime:
        lines += ["", "The Microsoft Visual C++ runtime DLLs (vcruntime140.dll, vcruntime140_1.dll) in the 'runtime' folder are",
                  "distributed unmodified from python.org's embeddable package, under Microsoft's redistribution terms.", ""]
    else:
        lines += ["", "The Microsoft Visual C++ runtime (vcruntime140.dll, vcruntime140_1.dll) is NOT included in this package. It is",
                  "the Microsoft Visual C++ 2015-2022 Redistributable (x64) that most Windows 10/11 PCs already have;",
                  "Start_Demo.bat checks for it and tells you where to get it from Microsoft if it is missing.", ""]
    (pkg / "THIRD_PARTY_NOTICES.txt").write_text("\r\n".join(lines) + "\r\n", encoding="utf-8")
    return rows


def _normalise(expr: str) -> str:
    e = expr.strip()
    table = {"MIT License": "MIT", "BSD License": "BSD-3-Clause", "BSD-3-Clause": "BSD-3-Clause", "BSD 3-Clause License": "BSD-3-Clause",
             "Apache Software License": "Apache-2.0", "Apache-2.0": "Apache-2.0", "Apache 2.0": "Apache-2.0",
             "Mozilla Public License 2.0 (MPL 2.0)": "MPL-2.0", "MPL-2.0": "MPL-2.0", "MIT": "MIT",
             "Python Software Foundation License": "PSF-2.0", "PSF-2.0": "PSF-2.0", "ISC": "ISC"}
    return table.get(e, e)


def git_state() -> dict:
    def g(*a):
        return subprocess.run(["git", *a], cwd=REPO, capture_output=True, text=True).stdout.strip()
    return {"commit": g("rev-parse", "HEAD"), "dirty": bool(g("status", "--porcelain", "--untracked-files=no"))}


def write_zip(pkg: Path, out: Path) -> None:
    out.parent.mkdir(parents=True, exist_ok=True)
    if out.exists():
        out.unlink()
    files = sorted(p for p in pkg.rglob("*") if p.is_file())
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as zf:
        for p in files:
            zi = zipfile.ZipInfo(f"{PKG_NAME}/{p.relative_to(pkg).as_posix()}", ZIP_TIME)
            zi.compress_type = zipfile.ZIP_DEFLATED
            zi.external_attr = 0o644 << 16
            zf.writestr(zi, p.read_bytes(), compresslevel=9)
    (out.parent / (out.name + ".sha256")).write_text(f"{sha256_file(out)}  {out.name}\n", encoding="ascii")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--no-runtime", action="store_true", help="stage the program, data and documents only (no download)")
    ap.add_argument("--out", type=Path, default=STAGE_ROOT, help="staging folder (default dist/tas-demo)")
    ap.add_argument("--zip", type=Path, default=ZIP_PATH, help="ZIP to write (default dist/Orbital_Edge_PoC_Demo_Windows.zip)")
    ap.add_argument("--no-zip", action="store_true")
    ap.add_argument("--bundle-vcruntime", action="store_true",
                    help="also ship Microsoft's vcruntime140*.dll from the embeddable package (only after confirming that "
                         "your Visual Studio licence permits redistribution); default: not shipped")
    a = ap.parse_args(argv)

    shutil.rmtree(a.out, ignore_errors=True)
    pkg = a.out / PKG_NAME
    pkg.mkdir(parents=True)
    info: dict = {"package": PKG_NAME, "source": git_state(), "platform": "Windows 10/11 x64"}
    info.update(stage_app(pkg))
    stage_docs(pkg)
    licences = []
    if not a.no_runtime:
        info.update(stage_runtime(pkg, a.bundle_vcruntime))
        licences = collect_licences(pkg, a.bundle_vcruntime)
    info["components"] = [f"{r['name']} {r['version']} ({r['license']})" for r in licences]
    (pkg / "app" / "BUILD_INFO.json").write_text(json.dumps(info, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    problems = scan_tree(pkg)
    if problems:
        print("PROHIBITED CONTENT FOUND:\n  " + "\n  ".join(problems), file=sys.stderr)
        return 2
    if a.no_zip:
        print(f"staged {pkg}")
        return 0
    write_zip(pkg, a.zip)
    size = a.zip.stat().st_size
    print(f"wrote {a.zip} ({size / 1e6:.1f} MB), sha256 {sha256_file(a.zip)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
