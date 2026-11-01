"""One-click demo launcher (start-demo.ps1 / start-demo.bat): static contract checks.

The launcher itself is exercised on Windows by hand and in the PR (first run, second run, failure path);
these tests keep its contract from drifting: required behaviour, no machine-specific paths, no secrets,
no write path into the repository, a thin batch wrapper, CRLF for batch files.
"""

from __future__ import annotations

import re
import shutil
import subprocess

import pytest

from conftest import POC_ROOT

ROOT = POC_ROOT.parent
PS1 = ROOT / "start-demo.ps1"
BAT = ROOT / "start-demo.bat"


@pytest.fixture(scope="module")
def ps1() -> str:
    return PS1.read_text(encoding="ascii")


@pytest.fixture(scope="module")
def bat() -> str:
    return BAT.read_text(encoding="ascii")


def test_launchers_exist_at_the_repository_root_and_are_ascii():
    for f in (PS1, BAT):
        assert f.is_file(), f
        f.read_bytes().decode("ascii")  # PowerShell 5.1 reads BOM-less files as ANSI: keep them ASCII


def test_powershell_launcher_covers_the_required_behaviour(ps1):
    for needle in (
        "$PSScriptRoot",                      # runs from the repository root whatever the caller's directory
        "3.11", "311",                        # Python check
        "poc\\.venv", "requirements-lock.txt",
        "-c', 'requirements-lock.txt'",       # install with the lock file as constraints
        "Test-Venv",                          # no reinstall when the venv already works
        "oe-demo",                            # temporary workspace outside the repository
        "e2e-replay", "S01",
        "orbital_edge.dashboard", "--timeline",
        "Event Queue", "Event Detail",        # the page is checked for the timeline data
        "Start-Process",                      # opens the dashboard
        "LOG=",                               # log path printed on success and failure
        "exit 1",                             # non-zero on failure
        "DEMO FAILED", "stage", "error",
        "DEMO OK",
    ):
        assert needle in ps1, needle
    for flag in ("$NoOpen", "$SkipReplay", "$Reset"):
        assert f"[switch]{flag}" in ps1, flag


def test_launcher_has_no_machine_specific_paths_secrets_or_external_endpoints(ps1, bat):
    for name, text in (("ps1", ps1), ("bat", bat)):
        assert not re.search(r"[A-Za-z]:\\", text), f"{name}: absolute drive path"
        assert not re.search(r"/Users/|\\Users\\|/home/", text), f"{name}: user path"
        assert not re.search(r"whsec_|OE_WHSEC|ghp_|github_pat_|password|token", text, re.I), f"{name}: secret-like text"
        urls = re.findall(r"https?://[^\s\"')]+", text)
        assert set(urls) <= {"https://www.python.org/downloads/", "https://keepachangelog.com"}, (name, urls)
    code = re.sub(r"<#.*?#>", "", ps1, flags=re.S)  # the help block may say that Docker is NOT needed
    assert "docker" not in code.lower()


def test_launcher_writes_only_outside_the_repository(ps1):
    # Both generated artefacts are written with an explicit --out below the temp demo workspace.
    assert re.search(r"'--out', \$ReplayOut", ps1)
    assert re.search(r"'--out', \$Html", ps1)
    assert "$ReplayOut = Join-Path $Demo 'e2e'" in ps1 and "$Html = Join-Path $Demo 'dashboard.html'" in ps1
    # The committed evidence is only ever read (-SkipReplay) and never a target of a write command.
    code = re.sub(r"<#.*?#>", "", ps1, flags=re.S)
    mentions = [l.strip() for l in code.splitlines() if "reports\\" in l]
    assert len(mentions) == 2, mentions
    assert all(l.startswith(("$Timeline =", "$ReplayOut =")) for l in mentions), mentions
    for bad in ("Remove-Item", "Set-Content", "Out-File", "Copy-Item", "Move-Item", "git "):
        for line in ps1.splitlines():
            if bad in line:
                assert "$Demo" in line and "oe-demo" in ps1, (bad, line)
    assert "refusing to reset an unexpected path" in ps1  # -Reset is limited to the temp workspace


def test_batch_file_is_a_thin_wrapper_that_keeps_the_window_open_on_failure(bat):
    lines = [l for l in bat.splitlines() if l.strip() and not l.lower().startswith("rem")]
    assert len(lines) <= 16
    assert "start-demo.ps1" in bat and "-NoProfile" in bat and "-ExecutionPolicy Bypass" in bat
    assert "%*" in bat                                   # forwards -NoOpen / -SkipReplay / -Reset
    assert "pause" in bat and "exit /b %RC%" in bat      # window stays open and the exit code is returned
    assert "pip" not in bat and "python" not in bat.lower()


def test_gitattributes_keeps_batch_files_crlf():
    attrs = (ROOT / ".gitattributes").read_text(encoding="utf-8")
    assert re.search(r"^\*\.bat\s+text\s+eol=crlf\s*$", attrs, re.M)


@pytest.mark.skipif(shutil.which("powershell") is None, reason="Windows PowerShell not available")
def test_powershell_launcher_parses_without_errors():
    cmd = ("$e=$null;$t=$null;[void][System.Management.Automation.Language.Parser]::ParseFile("
           f"'{PS1}',[ref]$t,[ref]$e); if ($e.Count) {{ $e | ForEach-Object {{ $_.Message }}; exit 1 }}")
    r = subprocess.run(["powershell", "-NoProfile", "-Command", cmd], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stdout + r.stderr
