"""Static verification of the cross-platform TAS ZIP (no execution; runs on any OS with only the standard library).

    python packaging/tas-demo/verify_package.py dist/Orbital_Edge_PoC_Demo_CrossPlatform.zip [--json report.json]

Checks the ZIP the way a recipient's unzip tool will see it: layout, unix file modes (the .command launchers and the
bundled macOS interpreters must be executable), no symlinks, no unsafe paths, SHA256SUMS.txt matches every file,
BUILD_INFO.json is complete, third-party licence files exist for every bundled component, Mach-O architectures
(arm64 runtime = arm64 only and every arm64 binary signed; x86_64 runtime = x86_64 only), the minimum macOS version,
and the prohibited-content / personal-data scan. Exit code 1 when anything is wrong.
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import re
import stat
import sys
import tempfile
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import macho  # noqa: E402

_spec = importlib.util.spec_from_file_location("build_tas_package", HERE / "build_tas_package.py")
build = importlib.util.module_from_spec(_spec)
sys.modules["build_tas_package"] = build
_spec.loader.exec_module(build)

TOP_FILES = ["README_FIRST.txt", "NOTICE.txt", "BUILD_INFO.json", "SHA256SUMS.txt", "docs/RUNBOOK.txt",
             "docs/EVIDENCE_SCOPE_AND_LIMITATIONS.txt"]
WIN_FILES = ["Start_Demo.bat", "Start_Demo_Quick_Preview.bat", "README.txt", "THIRD_PARTY_NOTICES.txt",
             "app/launcher/run_demo.py", "runtime/python.exe", "runtime/python313.dll", "runtime/python313._pth"]
MAC_FILES = ["Start_Demo.command", "Start_Demo_Quick_Preview.command", "README.txt", "THIRD_PARTY_NOTICES.txt",
             "app/launcher/run_demo.py", "runtime-arm64/bin/python3.13", "runtime-x86_64/bin/python3.13"]


def verify_zip(zip_path: Path, *, runtime: bool = True) -> tuple[list[str], dict]:
    problems: list[str] = []
    report: dict = {"zip": zip_path.name, "bytes": zip_path.stat().st_size, "sha256": build.sha256_file(zip_path)}
    prefix = build.PKG_NAME + "/"
    with zipfile.ZipFile(zip_path) as zf:
        infos = zf.infolist()
        names = [i.filename for i in infos]
        if zf.testzip() is not None:
            problems.append("ZIP integrity check failed")
        for i in infos:
            n = i.filename
            if not n.startswith(prefix) or ".." in n.split("/") or n.startswith("/") or "\\" in n:
                problems.append(f"{n}: unsafe or unexpected path")
            if i.create_system != 3:
                problems.append(f"{n}: no unix attributes (create_system {i.create_system}); the .command files would lose their execute bit")
                continue
            mode = i.external_attr >> 16
            if stat.S_ISLNK(mode):
                problems.append(f"{n}: symlink entry")
            rel = n[len(prefix):]
            want = build.file_mode(rel)
            if stat.S_IMODE(mode) != want:
                problems.append(f"{n}: mode {oct(stat.S_IMODE(mode))}, expected {oct(want)}")
        rels = {n[len(prefix):] for n in names}
        report["entries"] = len(names)
        report["max_path_length"] = max((len(r) for r in rels), default=0)
        # layout
        for f in TOP_FILES:
            if f not in rels:
                problems.append(f"missing {f}")
        plats = [p for p in ("Windows", "macOS") if any(r.startswith(p + "/") for r in rels)]
        report["platforms"] = plats
        if not plats:
            problems.append("the ZIP contains neither a Windows nor a macOS folder")
        for plat, files in (("Windows", WIN_FILES), ("macOS", MAC_FILES)):
            if plat not in plats:
                continue
            for f in files:
                if not runtime and f.startswith(("runtime", "THIRD_PARTY")):
                    continue
                if f"{plat}/{f}" not in rels:
                    problems.append(f"missing {plat}/{f}")
        # checksums and build info
        sums = {}
        for line in zf.read(prefix + "SHA256SUMS.txt").decode("utf-8").splitlines():
            h, _, p = line.partition("  ")
            sums[p] = h
        for rel in sorted(rels - {"SHA256SUMS.txt"}):
            if sums.get(rel) != hashlib.sha256(zf.read(prefix + rel)).hexdigest():
                problems.append(f"SHA256SUMS.txt does not match {rel}")
        for rel in sums.keys() - rels:
            problems.append(f"SHA256SUMS.txt lists a file that is not in the ZIP: {rel}")
        info = json.loads(zf.read(prefix + "BUILD_INFO.json"))
        report["build_info"] = {k: info.get(k) for k in ("source", "platforms", "scenario_runs")}
        commit = (info.get("source") or {}).get("commit", "")
        if len(commit) != 40:
            problems.append("BUILD_INFO.json has no 40-character commit")
        if sorted(info.get("platforms", {})) != sorted(plats) or sorted(info.get("contains", [])) != sorted(plats):
            problems.append("BUILD_INFO.json platforms / contains do not match the folders in the ZIP")
        if info.get("artifact") != zip_path.name:
            problems.append(f"BUILD_INFO.json artifact {info.get('artifact')} is not this file ({zip_path.name})")
        if len(plats) == 1:                      # a single-platform ZIP carries instructions for that platform only
            other = {"Windows": r"macOS|Apple|Gatekeeper|\.command|Homebrew", "macOS": r"Windows|\.bat|SmartScreen|Microsoft"}[plats[0]]
            docs = [r for r in rels if r.endswith((".txt", ".md")) and r.count("/") <= 1 and not r.startswith(plats[0] + "/licenses")]
            for r in docs:
                if re.search(other, zf.read(prefix + r).decode("utf-8", "replace")):
                    problems.append(f"{r}: mentions the other platform in a {plats[0]}-only ZIP")
        with tempfile.TemporaryDirectory() as tmp:
            zf.extractall(tmp)
            root = Path(tmp) / build.PKG_NAME
            for p in build.scan_tree(root):
                problems.append(p)
            if runtime:
                report.update(_verify_runtimes(root, info, problems, plats))
    report["problems"] = len(problems)
    return problems, report


def _verify_runtimes(root: Path, info: dict, problems: list[str], plats: list[str]) -> dict:
    out: dict = {"macos": {}}
    for arch in (("arm64", "x86_64") if "macOS" in plats else ()):
        rt = root / "macOS" / f"runtime-{arch}"
        survey = macho.survey(rt)
        wrong = sorted(k for k, v in survey["files"].items() if any(s["arch"] != arch for s in v))
        if wrong:
            problems.append(f"macOS runtime-{arch} has Mach-O files of another architecture: {wrong[:3]}")
        if not survey["files"]:
            problems.append(f"macOS runtime-{arch} has no Mach-O files")
        if survey["unsigned_arm64"]:
            problems.append(f"macOS runtime-{arch}: arm64 files without a code signature: {survey['unsigned_arm64'][:3]}")
        py = survey["files"].get(f"bin/python3.13")
        if not py or py[0]["arch"] != arch:
            problems.append(f"macOS runtime-{arch}/bin/python3.13 is not a {arch} executable")
        out["macos"][arch] = {"macho_files": len(survey["files"]), "archs": survey["archs"], "min_macos": survey["minos"],
                              "arm64_unsigned": len(survey["unsigned_arm64"]),
                              "python_signed": bool(py and py[0]["signed"])}
    for plat in plats:
        lic = root / plat / "licenses"
        comps = [d for d in lic.iterdir() if d.is_dir()] if lic.is_dir() else []
        if len(comps) < 15:
            problems.append(f"{plat}/licenses has only {len(comps)} component folders")
        for d in comps:
            if not any(f.is_file() for f in d.iterdir()):
                problems.append(f"{plat}/licenses/{d.name} has no licence file")
        notices = (root / plat / "THIRD_PARTY_NOTICES.txt").read_text(encoding="utf-8")
        for d in comps:
            if d.name.startswith(("CPython",)):
                continue
            name = d.name.rsplit("-", 1)[0]
            if name not in notices:
                problems.append(f"{plat}/THIRD_PARTY_NOTICES.txt does not mention {name}")
    if "Windows" in plats:
        win_info = info.get("windows", {})
        vc = (root / "Windows" / "runtime" / "vcruntime140.dll").is_file()
        if bool(win_info.get("vcruntime_bundled")) != vc:
            problems.append("BUILD_INFO vcruntime_bundled does not match the files")
        if vc and not (root / "Windows" / "MICROSOFT_DISTRIBUTABLE_CODE.txt").is_file():
            problems.append("vcruntime is bundled but Windows/MICROSOFT_DISTRIBUTABLE_CODE.txt is missing")
        for f in ("python.exe", "python313.dll"):
            if not (root / "Windows" / "runtime" / f).is_file():
                problems.append(f"Windows runtime lacks {f}")
        out["windows"] = {"vcruntime_bundled": vc}
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("zip", type=Path)
    ap.add_argument("--json", type=Path)
    a = ap.parse_args(argv)
    problems, report = verify_zip(a.zip)
    if a.json:
        a.json.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({k: v for k, v in report.items() if k != "build_info"}, indent=2, sort_keys=True))
    for p in problems:
        print("PROBLEM:", p)
    print("VERIFY PASS" if not problems else f"VERIFY FAIL ({len(problems)})")
    return 0 if not problems else 1


if __name__ == "__main__":
    sys.exit(main())
