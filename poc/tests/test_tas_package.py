"""Cross-platform portable TAS demo package (packaging/tas-demo): offline contract and smoke tests.

The final ZIP needs internet access to build (python.org, GitHub releases, PyPI) and Windows / macOS machines to run, so
the normal suite cannot build or run it. These tests stage the *program part* of the package (``--no-runtime``:
launchers, application code, committed data, documents) in a temporary folder and run the real launcher from the
platform folders with the interpreter that runs the tests, so the layout, the path handling, the output location, the
verification and the labelling of fresh replay versus quick preview are exercised offline. The full ZIP is verified by
``packaging/tas-demo/verify_package.py`` (static) and by the clean-room scripts in ``packaging/tas-demo/cleanroom/``
(Windows: ``cleanroom_verify.ps1``; macOS: ``cleanroom_verify_macos.sh`` on GitHub's macOS runners).
"""

from __future__ import annotations

import importlib.util
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import time
import zipfile

import pytest

from conftest import POC_ROOT

ROOT = POC_ROOT.parent
TAS = ROOT / "packaging" / "tas-demo"
FORBIDDEN_CLAIMS = ("flight validated", "flight proven", "tas validated", "tas tested", "onboard proven",
                    "real satellite latency", "real mission sla", "operational readiness", "production ready",
                    "mission validated", "production-readiness claim")
DOCS = ("README_FIRST.txt", "README_FIRST_WINDOWS.txt", "README_FIRST_MACOS.txt", "README_WINDOWS.txt", "README_MACOS.txt",
        "NOTICE.txt", "NOTICE_WINDOWS.txt", "NOTICE_MACOS.txt", "RUNBOOK.txt", "EVIDENCE_SCOPE_AND_LIMITATIONS.txt",
        "MICROSOFT_DISTRIBUTABLE_CODE.txt")


def _load(name: str):
    spec = importlib.util.spec_from_file_location(name, TAS / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture(scope="module")
def build():
    return _load("build_tas_package")


@pytest.fixture(scope="module")
def macho():
    sys.path.insert(0, str(TAS))
    return _load("macho")


@pytest.fixture(scope="module")
def staged(tmp_path_factory, build):
    out = tmp_path_factory.mktemp("stage")
    assert build.main(["--no-runtime", "--no-zip", "--out", str(out)]) == 0
    return out / build.PKG_NAME


def _run_launcher(plat_dir, out_dir, *flags):
    env = dict(os.environ, OE_DEMO_OUTPUT=str(out_dir), OE_NO_PAUSE="1")
    env.pop("PYTHONPATH", None)
    return subprocess.run([sys.executable, "-B", str(plat_dir / "app" / "launcher" / "run_demo.py"), "--no-open", *flags],
                          capture_output=True, text=True, encoding="utf-8", errors="replace", env=env, timeout=600)


# --- layout and content ---------------------------------------------------------------------------------------------
def test_staged_package_has_the_documented_layout_and_only_that(staged):
    assert sorted(p.name for p in staged.iterdir()) == [
        "BUILD_INFO.json", "NOTICE.txt", "README_FIRST.txt", "SHA256SUMS.txt", "Windows", "docs", "macOS"]
    assert sorted(p.name for p in (staged / "docs").iterdir()) == ["EVIDENCE_SCOPE_AND_LIMITATIONS.txt", "RUNBOOK.txt"]
    assert sorted(p.name for p in (staged / "Windows").iterdir()) == [
        "README.txt", "Start_Demo.bat", "Start_Demo_Quick_Preview.bat", "app"]
    assert sorted(p.name for p in (staged / "macOS").iterdir()) == [
        "README.txt", "Start_Demo.command", "Start_Demo_Quick_Preview.command", "app"]
    for plat in ("Windows", "macOS"):
        assert sorted(p.name for p in (staged / plat / "app").iterdir()) == ["launcher", "poc", "reports"]
        assert sorted(p.name for p in (staged / plat / "app" / "poc").iterdir()) == ["policies", "scenarios", "schemas", "src"]
        assert sorted(p.name for p in (staged / plat / "app" / "reports").iterdir()) == ["e2e", "phase5", "runs"]


def test_shipped_text_files_are_lf_and_equal_the_committed_bytes(staged, build, tmp_path):
    crlf_bytes, lf_bytes = bytes([13, 10]), bytes([10])
    crlf = [p.relative_to(staged).as_posix() for p in (staged / "Windows" / "app").rglob("*")
            if p.is_file() and p.suffix in build.TEXT_SUFFIXES and crlf_bytes in p.read_bytes()]
    assert crlf == []
    src = tmp_path / "x.json"
    src.write_bytes(b'{"a": 1}' + crlf_bytes + b'{"b": 2}' + crlf_bytes)
    build.copy_normalised(src, tmp_path / "y.json")
    assert (tmp_path / "y.json").read_bytes() == b'{"a": 1}' + lf_bytes + b'{"b": 2}' + lf_bytes
    binary = bytes([0]) + crlf_bytes + bytes([1])
    (tmp_path / "z.bin").write_bytes(binary)
    build.copy_normalised(tmp_path / "z.bin", tmp_path / "w.bin")
    assert (tmp_path / "w.bin").read_bytes() == binary                       # not a text file: untouched


def test_the_windows_runtime_path_file_is_written_with_lf_whatever_the_builder(build):
    src = (TAS / "build_tas_package.py").read_text(encoding="utf-8")
    assert '"python313._pth").write_bytes(' in src and '"python313._pth").write_text(' not in src


def test_tree_digest_does_not_depend_on_the_builders_path_ordering(build, tmp_path):
    for name in ("B1.txt", "a2.txt", "C3.txt", "b4.txt"):         # Windows would order these case-insensitively
        (tmp_path / name).write_text(name, encoding="utf-8")
    import hashlib
    expect = hashlib.sha256()
    for name in sorted(("B1.txt", "a2.txt", "C3.txt", "b4.txt")):   # plain string order
        expect.update(name.encode() + bytes([0]) + hashlib.sha256(name.encode()).hexdigest().encode() + bytes([10]))
    assert build.tree_digest(tmp_path) == expect.hexdigest()


def test_both_platform_folders_carry_identical_program_and_data(staged, build):
    assert build.tree_digest(staged / "Windows" / "app") == build.tree_digest(staged / "macOS" / "app")


def test_staged_package_contains_no_prohibited_or_personal_content(staged, build):
    assert build.scan_tree(staged) == []
    names = {p.name for p in staged.rglob("*")}
    for bad in (".git", ".github", "CLAUDE.md", "agent_sessions", ".venv", "__pycache__", "local_reference", "local_review"):
        assert bad not in names
    assert not [p for p in staged.rglob("*") if p.suffix.lower() in (".pptx", ".docx", ".pdf", ".env", ".pem", ".key")]


def test_scanner_catches_planted_problems(tmp_path, build, monkeypatch):
    monkeypatch.setattr(build, "MAX_REL_PATH", 20)
    (tmp_path / "ok.txt").write_text("nothing here", encoding="utf-8")
    assert build.scan_tree(tmp_path) == []
    (tmp_path / ".github").mkdir()
    (tmp_path / "a.txt").write_text("C:" + chr(92) + "Users" + chr(92) + "somebody" + chr(92) + "x", encoding="utf-8")
    (tmp_path / "b.txt").write_text("-----BEGIN " + "RSA PRIVATE KEY-----", encoding="utf-8")
    (tmp_path / "c.txt").write_text("ghp_" + "a" * 36, encoding="utf-8")
    (tmp_path / "d.pdf").write_bytes(b"%PDF")
    (tmp_path / "e").mkdir()
    (tmp_path / "e" / ("x" * 30 + ".txt")).write_text("long", encoding="utf-8")
    found = " ".join(build.scan_tree(tmp_path))
    for needle in (".github", "a.txt", "b.txt", "c.txt", "d.pdf", "path longer than"):
        assert needle in found


def test_only_the_committed_data_the_dashboard_selects_is_shipped(staged):
    runs = staged / "Windows" / "app" / "reports" / "runs"
    scenarios = sorted(p.name for p in runs.iterdir())
    assert len(scenarios) == 10 and scenarios[0].startswith("S01") and scenarios[-1].startswith("S10")
    for s in runs.iterdir():
        (run,) = list(s.iterdir())                                 # exactly one run per scenario (the dashboard's pick)
        assert {f.name for f in run.iterdir()} <= {"manifest.json", "metrics.json", "comparison.md"}
    assert not list((staged / "macOS" / "app" / "reports").rglob("records_*.json"))
    assert (staged / "macOS" / "app" / "reports" / "e2e" / "S01" / "timeline.json").is_file()


def test_checksums_and_build_info_describe_the_staged_tree(staged, build):
    info = json.loads((staged / "BUILD_INFO.json").read_text(encoding="utf-8"))
    assert len(info["source"]["commit"]) == 40 and set(info["platforms"]) == {"Windows", "macOS"}
    for plat in ("Windows", "macOS"):
        assert info["platforms"][plat]["tree_sha256"] == build.tree_digest(staged / plat)
    sums = dict(line.split("  ", 1)[::-1] for line in (staged / "SHA256SUMS.txt").read_text(encoding="utf-8").splitlines())
    files = {p.relative_to(staged).as_posix() for p in staged.rglob("*") if p.is_file()} - {"SHA256SUMS.txt"}
    assert set(sums) == files
    for rel in files:
        assert sums[rel] == build.sha256_file(staged / rel), rel


def test_zip_modes_line_endings_and_static_verification(staged, build, tmp_path):
    out = tmp_path / "Orbital_Edge_PoC_Demo_CrossPlatform.zip"
    build.write_zip(staged, out)
    verify = _load("verify_package")
    problems, report = verify.verify_zip(out, runtime=False)
    assert problems == [], problems
    with zipfile.ZipFile(out) as zf:
        modes = {i.filename.split("/", 1)[1]: (i.external_attr >> 16) & 0o777 for i in zf.infolist()}
        assert modes["macOS/Start_Demo.command"] == 0o755 and modes["macOS/Start_Demo_Quick_Preview.command"] == 0o755
        assert modes["Windows/Start_Demo.bat"] == 0o644 and modes["README_FIRST.txt"] == 0o644
        assert zf.infolist()[0].filename.endswith("README_FIRST.txt")
        for n in ("macOS/Start_Demo.command", "macOS/README.txt"):
            assert b"\r" not in zf.read(f"Orbital_Edge_PoC_Demo/{n}")          # bash and TextEdit want LF
        for n in ("Windows/Start_Demo.bat", "Windows/README.txt", "README_FIRST.txt"):
            data = zf.read(f"Orbital_Edge_PoC_Demo/{n}")
            assert data.count(b"\r\n") == data.count(b"\n")                    # CRLF only, for cmd.exe and Notepad
    assert report["entries"] == len(modes)


def test_build_is_reproducible_for_one_tree(build, tmp_path):
    hashes = []
    for i in range(2):
        out = tmp_path / f"s{i}"
        assert build.main(["--no-runtime", "--out", str(out), "--zip-dir", str(tmp_path / f"z{i}")]) == 0
        hashes.append({p.name: build.sha256_file(p) for p in sorted((tmp_path / f"z{i}").glob("*.zip"))})
    assert hashes[0] == hashes[1] and set(hashes[0]) == {
        "Orbital_Edge_PoC_Demo_Windows.zip", "Orbital_Edge_PoC_Demo_macOS.zip", "Orbital_Edge_PoC_Demo_CrossPlatform.zip"}


def test_the_three_zips_hold_the_right_platforms_with_their_own_docs_and_checksums(staged, build, tmp_path):
    verify = _load("verify_package")
    prefix = build.PKG_NAME + "/"
    seen = {}
    for variant, plats in build.VARIANTS.items():
        z = tmp_path / f"{variant}.zip"
        build.write_zip(staged, z, variant)
        z2 = tmp_path / f"Orbital_Edge_PoC_Demo_{variant}.zip"
        z.rename(z2)
        problems, report = verify.verify_zip(z2, runtime=False)
        assert problems == [], (variant, problems)
        with zipfile.ZipFile(z2) as zf:
            tops = {n[len(prefix):].split("/")[0] for n in zf.namelist()}
            assert {"Windows", "macOS"} & tops == set(plats)
            info = json.loads(zf.read(prefix + "BUILD_INFO.json"))
            assert info["artifact"] == z2.name and info["contains"] == list(plats) and sorted(info["platforms"]) == sorted(plats)
            assert len(info["source"]["commit"]) == 40
            sums = zf.read(prefix + "SHA256SUMS.txt").decode()
            assert all(f"  {p}/" in sums for p in plats) and all(f"  {o}/" not in sums for o in {"Windows", "macOS"} - set(plats))
            seen[variant] = (zf.read(prefix + "README_FIRST.txt").decode(), zf.read(prefix + "NOTICE.txt").decode())
    assert "Windows" in seen["Windows"][0] and "macOS" not in seen["Windows"][0] and "Gatekeeper" not in seen["Windows"][1]
    assert "macOS" in seen["macOS"][0] and "Windows" not in seen["macOS"][0] and "Microsoft" not in seen["macOS"][1]
    assert "Windows" in seen["CrossPlatform"][0] and "macOS" in seen["CrossPlatform"][0]
    assert "python.exe" in seen["CrossPlatform"][1] and "ad-hoc" in seen["CrossPlatform"][1]


# --- the real launcher, from each platform folder ------------------------------------------------------------------
@pytest.mark.parametrize("plat", ["Windows", "macOS"])
def test_fresh_replay_from_the_staged_package_runs_and_reports_the_run_not_a_constant(staged, tmp_path, plat):
    out = tmp_path / "out"
    r = _run_launcher(staged / plat, out)
    assert r.returncode == 0, r.stdout + r.stderr
    assert "DEMO OK (FRESH REPLAY)" in r.stdout and "QUICK PREVIEW" not in r.stdout
    (run_dir,) = [p for p in out.iterdir() if p.name.startswith("run-")]
    manifest = json.loads((run_dir / "e2e" / "S01" / "manifest.json").read_text(encoding="utf-8"))
    c = manifest["counts"]
    # the launcher's printed numbers must be the manifest's numbers, whatever they are
    assert f"S01: {c['records']} records" in r.stdout
    assert f"space downlinked (simulated): {c['space']['downlinked']}" in r.stdout
    assert f"Event Queue lists {c['records']} events" in r.stdout
    assert manifest["audit"]["valid"] is True and "audit chain valid: True" in r.stdout
    html = (run_dir / "Orbital_Edge_Dashboard.html").read_text(encoding="utf-8")
    for section in ("Executive Overview", "End-to-End Flow", "Scenario Results", "Policy Comparison",
                    "Trade-offs and Limitations", "Event Queue", "Event Detail / Lifecycle", "Technical Evidence"):
        assert re.search(rf"<h2[^>]*>{re.escape(section)}</h2>", html), section
    assert "<script" not in html and "http://" not in html and "https://" not in html
    (log,) = list((out / "logs").glob("demo-*.log"))
    assert "DEMO OK" in log.read_text(encoding="utf-8") and f"LOG={log}" in r.stdout


def test_quick_preview_is_labelled_and_runs_no_replay(staged, tmp_path):
    out = tmp_path / "out"
    r = _run_launcher(staged / "macOS", out, "--quick")
    assert r.returncode == 0, r.stdout + r.stderr
    assert "DEMO OK (QUICK PREVIEW)" in r.stdout and "No replay was executed" in r.stdout
    assert "FRESH REPLAY: S01 was executed" not in r.stdout
    (run_dir,) = [p for p in out.iterdir() if p.name.startswith("run-")]
    assert run_dir.name.endswith("-preview") and (run_dir / "Orbital_Edge_Dashboard_QUICK_PREVIEW.html").is_file()
    assert not (run_dir / "e2e").exists()                          # nothing was replayed


def test_a_second_run_gets_its_own_folder_and_program_files_stay_unchanged(staged, tmp_path):
    def snapshot():
        return {p.relative_to(staged).as_posix(): p.stat().st_size for p in staged.rglob("*") if p.is_file()}

    before = snapshot()
    out = tmp_path / "out"
    assert _run_launcher(staged / "Windows", out, "--quick").returncode == 0
    time.sleep(1.1)                                                  # run folders are stamped to the second
    assert _run_launcher(staged / "Windows", out, "--quick").returncode == 0
    assert len([p for p in out.iterdir() if p.name.startswith("run-")]) == 2
    assert snapshot() == before and not list(staged.rglob("__pycache__"))


def test_an_incomplete_package_fails_clearly(staged, tmp_path):
    broken = tmp_path / "broken"
    shutil.copytree(staged / "macOS", broken)
    shutil.rmtree(broken / "app" / "reports" / "phase5")
    r = _run_launcher(broken, tmp_path / "out")
    assert r.returncode == 1
    assert "DEMO FAILED" in r.stdout and "package is incomplete" in r.stdout and "LOG=" in r.stdout


# --- launchers ------------------------------------------------------------------------------------------------------
def test_batch_launchers_are_thin_ascii_and_use_only_the_bundled_runtime():
    for name, extra in (("Start_Demo.bat", ""), ("Start_Demo_Quick_Preview.bat", "--quick")):
        raw = (TAS / "launcher" / "windows" / name).read_bytes()
        raw.decode("ascii")
        text = raw.decode("ascii").replace("\r\n", "\n")
        assert '"%ROOT%runtime\\python.exe" -I -X utf8 "%ROOT%app\\launcher\\run_demo.py"' in text
        assert (extra in text) if extra else ("--quick" not in text)
        for forbidden in ("pip", "powershell", "PATH", "py -", "curl", "Invoke-WebRequest", "ExecutionPolicy", "setx", "reg add"):
            assert forbidden not in text, (name, forbidden)
        assert "vcruntime140.dll" in text and "extract the WHOLE zip" in text and "OE_NO_PAUSE" in text
        assert 'set "OE_STRICT_RUNTIME=1"' in text


def test_command_launchers_are_thin_lf_bash_and_use_only_the_bundled_runtime():
    for name, quick in (("Start_Demo.command", False), ("Start_Demo_Quick_Preview.command", True)):
        raw = (TAS / "launcher" / "macos" / name).read_bytes()
        assert b"\r" not in raw
        text = raw.decode("utf-8")
        assert text.startswith("#!/bin/bash\n")
        assert ('QUICK_FLAG="--quick"' in text) == quick
        assert '"$HERE/runtime-$ARCH/bin/python3.13"' in text and "hw.optional.arm64" in text
        assert '-I -B -X utf8 "$HERE/app/launcher/run_demo.py"' in text and "OE_STRICT_RUNTIME=1" in text
        assert 'export PATH="/usr/bin:/bin:/usr/sbin:/sbin"' in text and "unset PYTHONHOME PYTHONPATH" in text
        scrubbed = text.replace('xattr -dr com.apple.quarantine \\"$HERE\\"', "")
        for forbidden in ("sudo", "brew", "pip", "curl", "wget", "spctl", "chmod", "defaults", "csrutil", "http://", "https://", "/Users/"):
            assert not re.search(rf"\b{re.escape(forbidden)}\b", scrubbed), (name, forbidden)
        # the only mention of the quarantine attribute is advice printed for the user (per folder, user-initiated)
        assert text.count("com.apple.quarantine") == 1 and 'echo "  2. In Terminal' in text


def _working_bash():
    exe = shutil.which("bash")
    if exe is None:
        return None
    try:                                           # on Windows `bash` can be the WSL stub without a distribution
        ok = subprocess.run([exe, "-c", "echo ok"], capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.SubprocessError):
        return None
    return exe if ok.returncode == 0 and ok.stdout.strip() == "ok" else None


@pytest.mark.skipif(_working_bash() is None, reason="needs a working bash")
def test_command_launchers_parse_and_refuse_politely_on_a_non_mac(tmp_path):
    bash = _working_bash()
    for name in ("Start_Demo.command", "Start_Demo_Quick_Preview.command"):
        script = TAS / "launcher" / "macos" / name
        assert subprocess.run([bash, "-n", str(script)], capture_output=True).returncode == 0
    if sys.platform != "darwin":
        r = subprocess.run([bash, str(TAS / "launcher" / "macos" / "Start_Demo.command")], capture_output=True, text=True,
                           env=dict(os.environ, OE_NO_PAUSE="1"))
        assert r.returncode == 1 and "for macOS" in r.stdout


def test_launcher_has_no_network_or_install_or_machine_specific_code():
    src = (TAS / "launcher" / "run_demo.py").read_text(encoding="utf-8")
    for forbidden in ("urllib", "requests", "socket", "pip", "http://", "https://", "C:" + chr(92), "/Users/", "shell=True"):
        assert forbidden not in src, forbidden
    assert "PYTHONPYCACHEPREFIX" in src and "PYTHONNOUSERSITE" in src


# --- dependencies, licences, Mach-O ----------------------------------------------------------------------------------
def test_runtime_requirements_equal_the_locked_versions_and_exclude_dev_tooling():
    lock = {}
    for line in (POC_ROOT / "requirements-lock.txt").read_text(encoding="utf-8").splitlines():
        if "==" in line and not line.startswith("#"):
            name, ver = line.strip().split("==")
            lock[name.lower().replace("_", "-")] = ver
    pinned = {}
    for line in (TAS / "runtime-requirements.txt").read_text(encoding="utf-8").splitlines():
        if "==" in line and not line.startswith("#"):
            name, ver = line.strip().split("==")
            pinned[name.lower().replace("_", "-")] = ver
    assert pinned and all(lock[n] == v for n, v in pinned.items())
    for dev in ("pytest", "jsonschema", "pluggy", "iniconfig", "pygments", "referencing", "rpds-py", "attrs", "packaging"):
        assert dev not in pinned


def test_reviewed_macos_cpython_licence_texts_are_committed_for_every_required_library(build):
    present = {p.name for p in build.MAC_LICENCE_DIR.glob("LICENSE.*.txt")}
    assert build.MAC_REQUIRED_LICENCES <= present
    for name in build.MAC_REQUIRED_LICENCES:
        assert len((build.MAC_LICENCE_DIR / name).read_text(encoding="utf-8", errors="replace").strip()) > 200, name
    src = json.loads((build.MAC_LICENCE_DIR / "SOURCE.json").read_text(encoding="utf-8"))
    assert set(src["metadata"]) == {"aarch64", "x86_64"}
    assert all(m["python_version"] == build.MAC_PY_VERSION for m in src["metadata"].values())
    assert src["metadata"]["aarch64"]["apple_sdk_deployment_target"] == build.MAC_RUNTIMES["arm64"]["min_macos"]
    assert src["metadata"]["x86_64"]["apple_sdk_deployment_target"] == build.MAC_RUNTIMES["x86_64"]["min_macos"]


def test_runtime_pins_are_complete_and_hashed(build):
    assert re.fullmatch(r"[0-9a-f]{64}", build.WIN_EMBED_SHA256)
    for arch, cfg in build.MAC_RUNTIMES.items():
        assert re.fullmatch(r"[0-9a-f]{64}", cfg["sha256"]) and cfg["triple"].endswith("apple-darwin")
        assert all(p.endswith(arch) for p in cfg["platforms"])
    assert build.WIN_REVIEWED_NATIVE >= set(build.VC_DLLS)


def _fake_macho(arch: int, signed: bool, minos: int = (11 << 16)) -> bytes:
    cmds = struct.pack("<IIII", 0x32, 24, 1, minos) + struct.pack("<II", 0, 0)       # LC_BUILD_VERSION (macOS)
    n = 1
    if signed:
        cmds += struct.pack("<IIII", 0x1D, 16, 0, 0)                                  # LC_CODE_SIGNATURE
        n = 2
    return struct.pack("<IiiIIIII", 0xFEEDFACF, arch, 0, 2, n, len(cmds), 0, 0) + cmds


def test_macho_inspector_reads_architecture_signature_and_minimum_version(macho, tmp_path):
    arm, x86 = 0x0100000C, 0x01000007
    (tmp_path / "a").write_bytes(_fake_macho(arm, True))
    (tmp_path / "b").write_bytes(_fake_macho(arm, False))
    (tmp_path / "c").write_bytes(_fake_macho(x86, False, 10 << 16 | 15 << 8))
    (tmp_path / "d.txt").write_text("not a binary", encoding="utf-8")
    assert macho.inspect(tmp_path / "a") == [{"arch": "arm64", "signed": True, "minos": "11.0.0"}]
    assert macho.inspect(tmp_path / "b")[0]["signed"] is False
    assert macho.inspect(tmp_path / "c") == [{"arch": "x86_64", "signed": False, "minos": "10.15.0"}]
    assert macho.inspect(tmp_path / "d.txt") is None
    s = macho.survey(tmp_path)
    assert s["archs"] == ["arm64", "x86_64"] and s["unsigned_arm64"] == ["b"]
    # a universal (fat) binary with both slices
    slice_a, slice_c = _fake_macho(arm, True), _fake_macho(x86, False)
    off = 8 + 2 * 20
    fat = struct.pack(">II", 0xCAFEBABE, 2) + struct.pack(">iiIII", arm, 0, off, len(slice_a), 0) \
        + struct.pack(">iiIII", x86, 3, off + len(slice_a), len(slice_c), 0) + slice_a + slice_c
    (tmp_path / "fat").write_bytes(fat)
    assert [x["arch"] for x in macho.inspect(tmp_path / "fat")] == ["arm64", "x86_64"]


def test_verifier_rejects_a_wrong_mode_a_missing_file_and_a_checksum_mismatch(staged, build, tmp_path):
    good = tmp_path / "Orbital_Edge_PoC_Demo_CrossPlatform.zip"
    build.write_zip(staged, good)
    verify = _load("verify_package")
    assert verify.verify_zip(good, runtime=False)[0] == []
    (tmp_path / "b").mkdir()
    bad = tmp_path / "b" / "Orbital_Edge_PoC_Demo_CrossPlatform.zip"
    with zipfile.ZipFile(good) as zin, zipfile.ZipFile(bad, "w", zipfile.ZIP_DEFLATED) as zout:
        for i in zin.infolist():
            data = zin.read(i.filename)
            if i.filename.endswith("macOS/Start_Demo.command"):
                i.external_attr = (0o100000 | 0o644) << 16                           # execute bit lost
            if i.filename.endswith("Windows/README.txt"):
                data += b"tampered"
            if i.filename.endswith("docs/RUNBOOK.txt"):
                continue
            zout.writestr(i, data)
    found = " ".join(verify.verify_zip(bad, runtime=False)[0])
    assert "Start_Demo.command: mode 0o644" in found and "missing docs/RUNBOOK.txt" in found
    assert "SHA256SUMS.txt does not match Windows/README.txt" in found


# --- documents ----------------------------------------------------------------------------------------------------------
def test_documents_state_the_evidence_boundary_and_make_no_positive_forbidden_claim():
    text = "\n".join((TAS / "docs" / n).read_text(encoding="utf-8") for n in DOCS).lower()
    for must in ("controlled simulation", "loopback", "nasa firms", "no tas mission data", "no flight validation",
                 "no mission validation", "no production-readiness claim", "no real end-to-end mission latency",
                 "not signed", "unblock", "windows 10", "apple silicon", "intel", "gatekeeper", "open anyway",
                 "not notarized", "do not disable gatekeeper"):
        assert must in text.replace("do not turn gatekeeper off", "do not disable gatekeeper"), must
    flat = re.sub(r"\s+", " ", text)
    for claim in FORBIDDEN_CLAIMS:
        for m in re.finditer(re.escape(claim), flat):
            assert re.search(r"\b(no|not|never|nor)\s+(?:\w+\s+){0,2}$", flat[max(0, m.start() - 24):m.start()]), (claim, flat[m.start() - 40:m.end()])


def test_readmes_do_not_list_developer_tools_as_requirements():
    for name, stop in (("README_FIRST.txt", "you may see a security prompt"), ("README_WINDOWS.txt", "if windows shows"),
                       ("README_MACOS.txt", "where the results are")):
        text = (TAS / "docs" / name).read_text(encoding="utf-8").lower()
        requirements = re.split(r"what you need|system requirements|requirements:", text, maxsplit=1)[1].split(stop)[0]
        for tool in ("python", "pip", "pypi", "homebrew", "docker", "xcode", "git"):
            for m in re.finditer(rf"\b{tool}\b", requirements):
                assert re.search(r"\bno\b[^.\n]*$", requirements[max(0, m.start() - 60):m.start()]), (name, tool)
        assert "administrator" in requirements and "internet" in requirements
    assert "no administrator rights are needed" in (TAS / "docs" / "README_WINDOWS.txt").read_text(encoding="utf-8").lower()
    assert "visual c++ redistributable" in (TAS / "docs" / "README_WINDOWS.txt").read_text(encoding="utf-8").lower()


def test_microsoft_runtime_terms_quote_pythons_licence_and_list_the_four_conditions():
    text = (TAS / "docs" / "MICROSOFT_DISTRIBUTABLE_CODE.txt").read_text(encoding="utf-8")
    for needle in ("Additional Conditions for this Windows binary build", "alter any copyright, trademark or patent notice",
                   "use Microsoft's trademarks", "Microsoft operating systems", "malicious, deceptive or unlawful",
                   "redistributing-visual-cpp-files", "unmodified"):
        assert needle in text, needle
    for n in range(1, 5):
        assert f"  {n}. " in text
