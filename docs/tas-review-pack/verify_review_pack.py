"""Quality gates for the TAS Review Pack PDF (Issue #63). Needs ``pymupdf`` (and optionally ``pyspellchecker``).

Checks: page count and size; every quoted number against ``reports/RESULTS_SUMMARY.md`` and the e2e manifests (a
source independent of the generator, which reads ``metrics.json``); forbidden claim wording only inside a negation;
no text or drawing outside the page margins and no body text over the footer; no local paths / secrets; spelling.

Usage:  python verify_review_pack.py <pdf>
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

import pymupdf

ROOT = Path(__file__).resolve().parents[2]
FORBIDDEN = ["flight validated", "flight proven", "onboard proven", "TAS validated", "TAS tested", "real satellite latency",
             "real mission SLA", "operational readiness", "production ready", "production readiness", "real-time guarantee",
             "tamper-proof", "mission validated", "end-to-end latency", "mission validation", "flight validation"]
NEGATION = re.compile("\\b(not|no|never|without|nothing|cannot)\\b|✗", re.I)
PATH_PAT = re.compile(r"[A-Za-z]:\\|/Users/|/home/|\\Users\\|@webcomm|devon|github_pat|ghp_|api[_-]?key|password", re.I)
OK_WORDS = {"sla", "fifo", "firms", "nasa", "viirs", "poc", "tas", "ccsds", "dtn", "zip", "macos", "unix", "api", "json",
            "loopback", "webhook", "webhooks", "idempotency", "orchestration", "downlink", "downlinked", "notarised",
            "gatekeeper", "readme", "sha", "csv", "url", "uri", "intel", "noaa", "hotspots", "hotspot", "workflow",
            "workflows", "poisson", "deterministic", "unsigned", "cli", "html", "metrics", "baselines", "untransmitted",
            "idempotent", "de-duplication", "rerun", "behaviour", "onboard", "prioritised", "versioned"}
POLICIES = ("fifo", "priority_only", "orbital_edge")


def summary_rows() -> dict[str, dict[str, list[str]]]:
    """Parse reports/RESULTS_SUMMARY.md: {scenario: {metric: [fifo, priority_only, orbital_edge]}} (first plain block)."""
    out: dict[str, dict[str, list[str]]] = {}
    cur = None
    for line in (ROOT / "reports" / "RESULTS_SUMMARY.md").read_text(encoding="utf-8").splitlines():
        m = re.match(r"## (S\d\d)_", line)
        if m:
            sid = m.group(1)
            if sid in out or "(EDF ablation run)" in line:
                cur = None                      # ablation / repeated blocks carry the same three policies; keep the first
            else:
                cur = sid
                out[cur] = {}
            continue
        if cur and line.startswith("| ") and not line.startswith("| Metric") and not line.startswith("|---"):
            cells = [c.strip() for c in line.strip("|").split("|")]
            out[cur].setdefault(cells[0], cells[1:4])
    return out


def main(pdf: str) -> int:
    fails: list[str] = []
    d = pymupdf.open(pdf)
    full = "\n".join(pg.get_text() for pg in d)
    flat = re.sub(r"\s+", " ", full)

    n = len(d)
    if not 8 <= n <= 12:
        fails.append(f"page count {n} outside 8-12")
    for i, pg in enumerate(d, 1):
        if abs(pg.rect.width - 841.9) > 2 or abs(pg.rect.height - 595.3) > 2:
            fails.append(f"page {i}: not A4 landscape ({pg.rect})")

    # numbers against sources independent of the generator
    rows = summary_rows()
    checks: list[tuple[str, str]] = []
    for scn in ("S01", "S02", "S10"):
        for i, pol in enumerate(POLICIES):
            checks.append((f"{scn} overall SLA {pol}", f"{float(rows[scn]['Overall SLA met rate'][i]) * 100:.1f}%"))
    for i in range(3):
        checks.append((f"S02 delivered {i}", rows["S02"]["Delivered events"][i]))
        checks.append((f"S02 critical p95 {i}", rows["S02"]["Critical p95 queue wait (s)"][i]))
        checks.append((f"S02 lowest never transmitted {i}", rows["S02"]["Lowest level never transmitted"][i]))
        checks.append((f"S06 lowest delivered {i}", rows["S06"]["Lowest level delivered"][i]))
        checks.append((f"S06 never transmitted {i}", rows["S06"]["Lowest level never transmitted"][i]))
    for scn, pol_i, lvl in (("S02", 1, "L2"), ("S02", 2, "L2"), ("S02", 1, "L3"), ("S02", 2, "L3"),
                            ("S06", 1, "L1"), ("S06", 2, "L1")):
        row = rows[scn]["SLA met rate by level (n)"][pol_i]
        v = re.search(lvl + r":([0-9.]+)\(", row).group(1)
        checks.append((f"{scn} {lvl} policy {pol_i}", f"{round(float(v) * 100)}%"))
    e1 = json.loads((ROOT / "reports/e2e/S01/manifest.json").read_text(encoding="utf-8"))
    e10 = json.loads((ROOT / "reports/e2e/S10/manifest.json").read_text(encoding="utf-8"))
    checks += [("S01 audit entries", f"{e1['audit']['entries']:,}"), ("S10 audit entries", f"{e10['audit']['entries']:,}"),
               ("S10 records", f"{e10['counts']['records']:,}"), ("S10 downlinked", f"{e10['counts']['space']['downlinked']:,}"),
               ("S10 not downlinked", f"{e10['counts']['space']['not_downlinked']:,}"),
               ("S10 acknowledged", f"{e10['counts']['acknowledgments']:,}")]
    for label, want in checks:
        if want not in flat:
            fails.append(f"number not found in PDF: {label} = {want}")
    if e1["counts"]["records"] != 150 or e1["counts"]["acknowledgments"] != 150:
        fails.append("S01 e2e manifest no longer 150 -> 150")

    # forbidden wording only inside a negation
    for ph in FORBIDDEN:
        for m in re.finditer(re.escape(ph), flat, re.I):
            window = flat[max(0, m.start() - 140): m.end() + 30]
            if not NEGATION.search(window):
                fails.append(f"forbidden wording without negation: {flat[max(0, m.start() - 60): m.end() + 20]!r}")

    # layout
    for i, pg in enumerate(d, 1):
        if i == 1:
            continue
        blocks = pg.get_text("blocks")
        foot_top = min(b[1] for b in blocks if re.search(r"Page \d+ of", b[4]))
        for b in blocks:
            x0, y0, x1, y1 = b[:4]
            if x0 < 30 or x1 > pg.rect.width - 30:
                fails.append(f"page {i}: text outside side margins {b[4][:40]!r}")
            if not re.search(r"Page \d+ of|^Source:", b[4]) and y1 > foot_top - 2:
                fails.append(f"page {i}: body text touches footer {b[4][:40]!r}")
        for dr in pg.get_drawings():
            r = dr["rect"]
            if (r.x1 > pg.rect.width + 1 or r.y1 > pg.rect.height + 1 or r.x0 < -1) and r.width < pg.rect.width * 0.99:
                fails.append(f"page {i}: drawing outside page {r}")

    for m in PATH_PAT.finditer(full):
        fails.append(f"suspicious string: {m.group(0)!r}")

    try:
        from spellchecker import SpellChecker
        stripped = re.sub(r"[A-Za-z0-9_./\\-]*[_/\\.][A-Za-z0-9_./\\-]*", " ", full)
        words = {w.lower() for w in re.findall(r"[A-Za-z][a-z]{3,}", stripped)}
        bad = sorted(w for w in SpellChecker().unknown(words) if w not in OK_WORDS)
        print("spelling: unknown words:", bad if bad else "none")
        if bad:
            fails.append("spelling review needed: " + ", ".join(bad))
    except ImportError:
        print("spelling: pyspellchecker not installed, skipped")
    print(f"pages={n}  numbers checked={len(checks)}")
    for f in fails:
        print("FAIL", f)
    print("VERIFY PASS" if not fails else f"VERIFY FAIL ({len(fails)})")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
