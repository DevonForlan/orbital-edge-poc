"""Portable TAS demo package (packaging/tas-demo): offline contract and smoke tests.

The ZIP itself needs internet access to build (python.org and PyPI) and a Windows machine to run, so CI cannot
build or run it. These tests stage the *program part* of the package (``--no-runtime``: launcher, application code,
committed data, documents) in a temporary folder and run the real launcher from that folder with the interpreter that
runs the tests, so the package layout, the path handling, the output location, the verification and the labelling of
fresh replay versus quick preview are all exercised offline. The Windows clean-room check of the final ZIP is
``packaging/tas-demo/cleanroom/cleanroom_verify.ps1`` (run by hand, results in the PR and on Issue #39).
"""

from __future__ import annotations

import importlib.util
import json
import os
import re
import subprocess
import sys

import pytest

from conftest import POC_ROOT

ROOT = POC_ROOT.parent
TAS = ROOT / "packaging" / "tas-demo"
FORBIDDEN_CLAIMS = ("flight validated", "flight proven", "tas validated", "tas tested", "onboard proven",
                    "real satellite latency", "real mission sla", "operational readiness", "production ready",
                    "mission validated", "production-ready")


def _load_build_module():
    spec = importlib.util.spec_from_file_location("build_tas_package", TAS / "build_tas_package.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture(scope="module")
def build():
    return _load_build_module()


@pytest.fixture(scope="module")
def staged(tmp_path_factory, build):
    out = tmp_path_factory.mktemp("stage")
    assert build.main(["--no-runtime", "--no-zip", "--out", str(out)]) == 0
    return out / build.PKG_NAME


def _run_launcher(pkg, out_dir, *flags):
    env = dict(os.environ, OE_DEMO_OUTPUT=str(out_dir), OE_NO_PAUSE="1")
    env.pop("PYTHONPATH", None)
    return subprocess.run([sys.executable, "-B", str(pkg / "app" / "launcher" / "run_demo.py"), "--no-open", *flags],
                          capture_output=True, text=True, encoding="utf-8", errors="replace", env=env, timeout=600)


def test_staged_package_has_the_documented_layout_and_only_that(staged):
    top = sorted(p.name for p in staged.iterdir())
    assert top == ["NOTICE.txt", "README.txt", "Start_Demo.bat", "Start_Demo_Quick_Preview.bat", "app", "docs"]
    assert sorted(p.name for p in (staged / "docs").iterdir()) == ["EVIDENCE_SCOPE_AND_LIMITATIONS.txt", "RUNBOOK.txt"]
    assert sorted(p.name for p in (staged / "app").iterdir()) == ["BUILD_INFO.json", "launcher", "poc", "reports"]
    assert sorted(p.name for p in (staged / "app" / "poc").iterdir()) == ["policies", "scenarios", "schemas", "src"]
    assert sorted(p.name for p in (staged / "app" / "reports").iterdir()) == ["e2e", "phase5", "runs"]


def test_staged_package_contains_no_prohibited_or_personal_content(staged, build):
    assert build.scan_tree(staged) == []
    names = {p.name for p in staged.rglob("*")}
    for bad in (".git", ".github", "CLAUDE.md", "agent_sessions", ".venv", "__pycache__", "local_reference", "local_review"):
        assert bad not in names
    assert not [p for p in staged.rglob("*") if p.suffix.lower() in (".pptx", ".docx", ".pdf", ".env", ".pem", ".key")]


def test_scanner_catches_planted_problems(tmp_path, build):
    (tmp_path / "ok.txt").write_text("nothing here", encoding="utf-8")
    assert build.scan_tree(tmp_path) == []
    (tmp_path / ".github").mkdir()
    (tmp_path / "a.txt").write_text("C:" + chr(92) + "Users" + chr(92) + "somebody" + chr(92) + "x", encoding="utf-8")
    (tmp_path / "b.txt").write_text("-----BEGIN " + "RSA PRIVATE KEY-----", encoding="utf-8")
    (tmp_path / "c.txt").write_text("ghp_" + "a" * 36, encoding="utf-8")
    (tmp_path / "d.pdf").write_bytes(b"%PDF")
    found = " ".join(build.scan_tree(tmp_path))
    for needle in (".github", "a.txt", "b.txt", "c.txt", "d.pdf"):
        assert needle in found


def test_only_the_committed_data_the_dashboard_selects_is_shipped(staged):
    runs = staged / "app" / "reports" / "runs"
    scenarios = sorted(p.name for p in runs.iterdir())
    assert len(scenarios) == 10 and scenarios[0].startswith("S01") and scenarios[-1].startswith("S10")
    for s in runs.iterdir():
        (run,) = list(s.iterdir())                                 # exactly one run per scenario (the dashboard's pick)
        assert {f.name for f in run.iterdir()} <= {"manifest.json", "metrics.json", "comparison.md"}
    assert not list((staged / "app" / "reports").rglob("records_*.json"))
    assert (staged / "app" / "reports" / "e2e" / "S01" / "timeline.json").is_file()


def test_fresh_replay_from_the_staged_package_runs_and_reports_the_run_not_a_constant(staged, tmp_path):
    out = tmp_path / "out"
    r = _run_launcher(staged, out)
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
    r = _run_launcher(staged, out, "--quick")
    assert r.returncode == 0, r.stdout + r.stderr
    assert "DEMO OK (QUICK PREVIEW)" in r.stdout and "No replay was executed" in r.stdout
    assert "FRESH REPLAY: S01 was executed" not in r.stdout
    (run_dir,) = [p for p in out.iterdir() if p.name.startswith("run-")]
    assert run_dir.name.endswith("-preview") and (run_dir / "Orbital_Edge_Dashboard_QUICK_PREVIEW.html").is_file()
    assert not (run_dir / "e2e").exists()                          # nothing was replayed


def test_a_second_run_gets_its_own_folder_and_program_files_stay_unchanged(staged, tmp_path):
    def snapshot():
        return {p.relative_to(staged).as_posix(): p.stat().st_size for p in (staged / "app").rglob("*") if p.is_file()}

    before = snapshot()
    out = tmp_path / "out"
    assert _run_launcher(staged, out, "--quick").returncode == 0
    import time
    time.sleep(1.1)                                                  # run folders are stamped to the second
    assert _run_launcher(staged, out, "--quick").returncode == 0
    assert len([p for p in out.iterdir() if p.name.startswith("run-")]) == 2
    assert snapshot() == before and not list(staged.rglob("__pycache__"))


def test_an_incomplete_package_fails_clearly(staged, tmp_path):
    import shutil
    broken = tmp_path / "broken"
    shutil.copytree(staged, broken)
    shutil.rmtree(broken / "app" / "reports" / "phase5")
    r = _run_launcher(broken, tmp_path / "out")
    assert r.returncode == 1
    assert "DEMO FAILED" in r.stdout and "package is incomplete" in r.stdout and "LOG=" in r.stdout


def test_batch_launchers_are_thin_ascii_and_use_only_the_bundled_runtime():
    for name, extra in (("Start_Demo.bat", ""), ("Start_Demo_Quick_Preview.bat", "--quick")):
        raw = (TAS / "launcher" / name).read_bytes()
        raw.decode("ascii")
        text = raw.decode("ascii").replace("\r\n", "\n")
        assert '"%ROOT%runtime\\python.exe" -I -X utf8 "%ROOT%app\\launcher\\run_demo.py"' in text
        assert (extra in text) if extra else ("--quick" not in text)
        for forbidden in ("pip", "powershell", "PATH", "py -", "curl", "Invoke-WebRequest", "ExecutionPolicy", "setx", "reg add"):
            assert forbidden not in text, (name, forbidden)
        assert "vcruntime140.dll" in text and "extract the WHOLE zip" in text and "OE_NO_PAUSE" in text


def test_launcher_has_no_network_or_install_or_machine_specific_code():
    src = (TAS / "launcher" / "run_demo.py").read_text(encoding="utf-8")
    for forbidden in ("urllib", "requests", "socket", "pip", "http://", "https://", "C:" + chr(92), "/Users/", "shell=True"):
        assert forbidden not in src, forbidden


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


def test_documents_state_the_evidence_boundary_and_make_no_positive_forbidden_claim():
    docs = [TAS / "docs" / n for n in ("README.txt", "NOTICE.txt", "RUNBOOK.txt", "EVIDENCE_SCOPE_AND_LIMITATIONS.txt")]
    text = "\n".join(p.read_text(encoding="utf-8") for p in docs).lower()
    for must in ("controlled simulation", "loopback", "nasa firms", "no tas mission data", "no flight validation",
                 "no mission validation", "no production-readiness claim", "no real end-to-end mission latency",
                 "not code-signed", "unblock", "windows 10", "x64"):
        assert must in text, must
    flat = re.sub(r"\s+", " ", text)
    for claim in FORBIDDEN_CLAIMS:
        for m in re.finditer(re.escape(claim), flat):
            assert re.search(r"\b(no|not|never|nor)\s+(?:\w+\s+){0,2}$", flat[max(0, m.start() - 24):m.start()]), (claim, flat[m.start() - 40:m.end()])
    readme = (TAS / "docs" / "README.txt").read_text(encoding="utf-8").lower()
    requirements = readme.split("system requirements")[1].split("if windows shows")[0]
    for not_required in ("python", "pip", "pypi", "docker", "git"):
        assert not_required not in requirements, not_required
    assert "no administrator rights are needed" in requirements and "no internet connection is used" in requirements
