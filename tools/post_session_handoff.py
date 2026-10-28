"""Post a Claude Code session's final response to GitHub (docs/COLLABORATION_WORKFLOW.md section 6, rule 7).

Usage (from the repository root):
    python tools/post_session_handoff.py --file handoff.md [--issue 39] [--dry-run]

The text is posted as one comment on the session-handoff log Issue, headed
"Session handoff — <UTC date>". Before posting, the text is scanned for content that
must never reach GitHub (secrets, credentials, local user paths); any finding aborts
the post with exit code 2 and lists the line numbers, never the matched value.
Standard library only; posting uses the authenticated `gh` CLI.
"""

from __future__ import annotations

import argparse
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

DEFAULT_ISSUE = 39
REPO = "DevonForlan/orbital-edge-poc"

# (name, pattern). Patterns are deliberately broad: a false positive only means the
# author redacts the line and posts again.
FORBIDDEN: list[tuple[str, re.Pattern[str]]] = [
    ("webhook secret", re.compile(r"whsec_[A-Za-z0-9+/=_-]{8,}")),
    ("GitHub token", re.compile(r"\b(?:gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,})")),
    ("Anthropic / OpenAI key", re.compile(r"\bsk-(?:ant-)?[A-Za-z0-9_-]{20,}")),
    ("AWS access key", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("private key block", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----")),
    ("authorization header", re.compile(r"(?i)\bauthorization\s*:\s*(?:bearer|basic|token)\s+\S+")),
    ("credential assignment",
     re.compile(r"(?i)\b(?:password|passwd|secret|api[_-]?key|access[_-]?token)\b\s*[:=]\s*['\"]?[^\s'\"`]{6,}")),
    ("local user path", re.compile(r"(?i)(?:[a-z]:[\\/]+users[\\/]+[^\\/\s]+|/home/[^/\s]+|/Users/[^/\s]+)")),
]


def scan(text: str) -> list[tuple[int, str]]:
    """Return (line number, finding name) for every forbidden match; never the value itself."""
    hits = []
    for no, line in enumerate(text.splitlines(), 1):
        for name, pat in FORBIDDEN:
            if pat.search(line):
                hits.append((no, name))
    return hits


def compose(text: str, now: datetime | None = None) -> str:
    stamp = (now or datetime.now(timezone.utc)).strftime("%Y-%m-%d %H:%M UTC")
    return (f"## Session handoff — {stamp}\n\n"
            "*Final response of an interactive Claude Code session (rule 7, `docs/COLLABORATION_WORKFLOW.md` §6). "
            "AI-assisted; requires human review. Authoritative state is in the linked Issues and PRs.*\n\n"
            f"{text.strip()}\n")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--file", required=True, type=Path, help="Markdown file with the final response")
    ap.add_argument("--issue", type=int, default=DEFAULT_ISSUE, help="session-handoff log Issue number")
    ap.add_argument("--repo", default=REPO)
    ap.add_argument("--dry-run", action="store_true", help="scan and print the comment, do not post")
    a = ap.parse_args(argv)
    text = a.file.read_text(encoding="utf-8")
    if not text.strip():
        print("refused: empty handoff", file=sys.stderr)
        return 2
    hits = scan(text)
    if hits:
        for no, name in hits:
            print(f"refused: line {no}: {name} (redact it and retry)", file=sys.stderr)
        return 2
    body = compose(text)
    if a.dry_run:
        print(body)
        return 0
    r = subprocess.run(["gh", "issue", "comment", str(a.issue), "--repo", a.repo, "--body-file", "-"],
                       input=body, text=True, encoding="utf-8", capture_output=True)
    if r.returncode != 0:
        print(f"gh failed ({r.returncode}): {r.stderr.strip()}", file=sys.stderr)
        return r.returncode
    print(r.stdout.strip())
    return 0


if __name__ == "__main__":
    sys.exit(main())
