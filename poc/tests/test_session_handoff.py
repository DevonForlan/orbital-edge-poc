"""tools/post_session_handoff.py: secret / local-path scan and dry run (Issue #40). No network."""

from __future__ import annotations

import importlib.util
from datetime import datetime, timezone

import pytest

from conftest import POC_ROOT

_spec = importlib.util.spec_from_file_location("post_session_handoff",
                                               POC_ROOT.parent / "tools" / "post_session_handoff.py")
handoff = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(handoff)

FAKE = "x" * 24  # never a real credential


@pytest.mark.parametrize("line, finding", [
    (f"secret whsec_{FAKE}", "webhook secret"),
    (f"token ghp_{FAKE}", "GitHub token"),
    (f"github_pat_{FAKE}", "GitHub token"),
    (f"key sk-ant-{FAKE}", "Anthropic / OpenAI key"),
    ("AKIAABCDEFGHIJKLMNOP", "AWS access key"),
    ("-----BEGIN OPENSSH PRIVATE KEY-----", "private key block"),
    ("Authorization: Bearer abc.def", "authorization header"),
    ("password = hunter22", "credential assignment"),
    ("api_key: 'abcdef123'", "credential assignment"),
    (r"log at C:\Users\someone\AppData\x.log", "local user path"),
    ("see /home/someone/.config", "local user path"),
])
def test_scan_flags_forbidden_content(line, finding):
    hits = handoff.scan(f"ok line\n{line}\n")
    assert (2, finding) in hits


def test_scan_accepts_a_normal_handoff():
    text = ("### Completed\n- PR #35 head `b683cf5`, CI 2/2 green, 231 passed\n"
            "- worktree `C:\\oe-dev\\wt3`; secret_env `OE_WHSEC_DASH` (name only)\n"
            "- delivery to http://127.0.0.1:8765/hooks/a (loopback)\n")
    assert handoff.scan(text) == []


def test_findings_never_echo_the_value(tmp_path, capsys):
    f = tmp_path / "h.md"
    f.write_text(f"leak whsec_{FAKE}\n", encoding="utf-8")
    assert handoff.main(["--file", str(f), "--dry-run"]) == 2
    err = capsys.readouterr().err
    assert "line 1: webhook secret" in err and FAKE not in err


def test_dry_run_composes_without_posting(tmp_path, capsys, monkeypatch):
    monkeypatch.setattr(handoff.subprocess, "run", lambda *a, **k: pytest.fail("must not call gh in dry run"))
    f = tmp_path / "h.md"
    f.write_text("### Completed\n- nothing secret\n", encoding="utf-8")
    assert handoff.main(["--file", str(f), "--dry-run"]) == 0
    out = capsys.readouterr().out
    assert out.startswith("## Session handoff — ") and "- nothing secret" in out


def test_empty_handoff_is_refused(tmp_path):
    f = tmp_path / "h.md"
    f.write_text("  \n", encoding="utf-8")
    assert handoff.main(["--file", str(f), "--dry-run"]) == 2


def test_compose_header_is_utc_dated():
    body = handoff.compose("x", now=datetime(2026, 10, 27, 3, 4, tzinfo=timezone.utc))
    assert body.startswith("## Session handoff — 2026-10-27 03:04 UTC")
