"""Build the dashboard: ``python -m orbital_edge.dashboard [--out PATH] [--scenario S02_congestion ...] [--timeline FILE]``.

Writes one self-contained HTML file (default ``poc/frontend/dist/dashboard.html``, git-ignored).
Open it in a browser; no server and no network are needed. ``--timeline`` adds Screens 2 (Event
Queue) and 3 (Event Detail / Workflow) from one validated ``e2e-timeline/1.0`` JSON file.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from orbital_edge.dashboard.adapter import latest_runs, load_run, load_sweep, load_timeline
from orbital_edge.dashboard.render import render
from orbital_edge.experiments.runner import POC_ROOT

REPO_ROOT = POC_ROOT.parent


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m orbital_edge.dashboard", description=__doc__.splitlines()[0])
    ap.add_argument("--out", type=Path, default=POC_ROOT / "frontend" / "dist" / "dashboard.html")
    ap.add_argument("--runs", type=Path, default=REPO_ROOT / "reports" / "runs")
    ap.add_argument("--phase5", type=Path, default=REPO_ROOT / "reports" / "phase5")
    ap.add_argument("--scenario", action="append", help="limit to these scenario ids (repeatable)")
    ap.add_argument("--timeline", type=Path, help="e2e-timeline/1.0 JSON file: adds Event Queue and Event Detail")
    a = ap.parse_args(argv)
    dirs = [d for d in latest_runs(a.runs) if not a.scenario or d.parent.name in a.scenario]
    runs = [load_run(d, REPO_ROOT) for d in dirs]
    sweep = load_sweep(a.phase5, REPO_ROOT) if (a.phase5 / "paired_comparisons.json").is_file() else None
    timeline = load_timeline(a.timeline, REPO_ROOT) if a.timeline else None
    origin = "committed run outputs and the Phase 5 sweep" + (" and one e2e-timeline/1.0 file" if timeline else "")
    html = render(runs, sweep, generated_from=origin, timeline=timeline)
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_text(html, encoding="utf-8", newline="\n")
    print(f"wrote {a.out} ({len(runs)} runs, sweep={'yes' if sweep else 'no'}, "
          f"timeline={len(timeline.events) if timeline else 'no'} events)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
