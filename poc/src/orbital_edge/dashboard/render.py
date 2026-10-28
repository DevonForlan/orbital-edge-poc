"""Render the read-only dashboard as one self-contained HTML file (Issue #5).

No external resources (no CDN, fonts, images or network calls); inline CSS only, no script.
Every value cell carries ``data-src`` naming the generated artefact field it shows, so tests
can check displayed values against the sources. Light and dark themes follow the system.
"""

from __future__ import annotations

from html import escape

from orbital_edge.dashboard import timeline_view
from orbital_edge.dashboard.adapter import COMPARATORS, SWEEP_METRICS, RunView, SweepView, TimelineView
from orbital_edge.experiments.report import _fmt

DISCLAIMER = ("Controlled simulation (CONTROLLED_ASSUMPTION parameters; MEASURED_SIMULATION_RESULT values) and "
              "public-data replay. Not a mission, flight or TAS measurement; not TAS-validated. Adverse results are "
              "shown, not hidden.")
CSS = """
:root{--bg:#fbfbfa;--fg:#1d1f21;--muted:#5d6166;--line:#d9dcdf;--card:#ffffff;--warn-bg:#fff4e5;--warn-fg:#7a4100;
--bad:#a3261b;--good:#1e6b3a;--tie:#5d6166;--mixed:#7a5d00;--badge:#e8ecf1}
@media (prefers-color-scheme:dark){:root{--bg:#141618;--fg:#e6e8ea;--muted:#a3a8ad;--line:#33373b;--card:#1b1e21;
--warn-bg:#3a2a12;--warn-fg:#f3c98b;--bad:#ff8a7a;--good:#7fd69c;--tie:#a3a8ad;--mixed:#e7c75f;--badge:#2a2f34}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--fg);
font:14px/1.45 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif}
header,main{max-width:1200px;margin:0 auto;padding:16px}h1{font-size:20px;margin:0 0 4px}h2{font-size:17px;margin:28px 0 8px}
h3{font-size:15px;margin:18px 0 6px}nav a{margin-right:14px;color:inherit}
.banner{background:var(--warn-bg);color:var(--warn-fg);border-radius:6px;padding:8px 12px;margin:10px 0}
.badge{display:inline-block;background:var(--badge);border-radius:4px;padding:1px 6px;margin-right:6px;font-size:12px}
.card{background:var(--card);border:1px solid var(--line);border-radius:8px;padding:12px;margin:10px 0;overflow-x:auto}
table{border-collapse:collapse;width:100%}th,td{border-bottom:1px solid var(--line);padding:4px 8px;text-align:right;
white-space:nowrap}th:first-child,td:first-child{text-align:left}th{font-weight:600}
.l-worse{color:var(--bad);font-weight:600}.l-better{color:var(--good)}.l-tie{color:var(--tie)}.l-mixed{color:var(--mixed)}
.muted{color:var(--muted)}code{font-size:12px}dl{display:grid;grid-template-columns:max-content auto;gap:2px 12px;margin:0}
dt{color:var(--muted)}dd{margin:0}
"""


def _e(v) -> str:
    return escape(str(v), quote=True)


def _cell(value: str, src: str, cls: str = "") -> str:
    c = f' class="{cls}"' if cls else ""
    return f'<td{c} data-src="{_e(src)}">{_e(value)}</td>'


def _sources(sources) -> str:
    items = "".join(f"<li><code>{_e(s.path)}</code> <span class=muted>sha256 {_e(s.sha256[:16])}…</span></li>"
                    for s in sources)
    return f'<p class=muted>Sources (generated artefacts):</p><ul class=muted>{items}</ul>'


def _mission_replay(runs: list[RunView]) -> str:
    out = ['<h2 id="replay">Mission Replay</h2><p><span class=badge>simulated</span>'
           '<span class=badge>controlled assumptions</span>Run summary per scenario, from the committed run '
           'manifests. Contact-window timelines need the <code>e2e-replay</code> export (#4) and are not shown yet.</p>']
    for r in runs:
        m = r.manifest
        rid = m["run_id"]
        fields = [("Scenario", m["scenario_id"]), ("Title", m.get("title", "")), ("Run", rid), ("Seed", m.get("seed")),
                  ("Epoch (simulated)", m.get("epoch")), ("Baseline level", m.get("baseline_level")),
                  ("Parameter origin", m.get("parameter_origin")),
                  ("Input fingerprint", str(m.get("input_fingerprint_sha256", ""))[:16] + "…"),
                  ("Events accepted / rejected", f'{m.get("events_accepted")} / {m.get("events_rejected")}'),
                  ("Data origins", m.get("data_origins")), ("SLA feasibility (contact plan)",
                                                            m.get("sla_feasibility_by_contact_plan")),
                  ("Policies", ", ".join(r.policies))]
        dl = "".join(f'<dt>{_e(k)}</dt><dd data-src="run:{_e(rid)}:manifest:{_e(k)}">{_e(v)}</dd>' for k, v in fields)
        keep = ("Delivered events", "Max backlog (events)", "Link utilization", "Lowest level never transmitted",
                "All invariants passed", "Repeat runs identical")
        head = "".join(f"<th>{_e(p)}</th>" for p in r.policies)
        body = "".join("<tr><td>" + _e(label) + "</td>" + "".join(_cell(vals[p], f"run:{rid}:{p}:{label}")
                                                                     for p in r.policies) + "</tr>"
                       for label, vals in r.rows if label in keep)
        out.append(f'<div class=card><h3>{_e(m["scenario_id"])}</h3><p class=muted>{_e(m["disclaimer"])}</p>'
                   f'<dl>{dl}</dl><table><tr><th>Outcome</th>{head}</tr>{body}</table>{_sources(r.sources)}</div>')
    return "".join(out)


def _run_comparison(runs: list[RunView]) -> str:
    out = ['<h3>Per-scenario comparison (same rows as the generated <code>comparison.md</code>)</h3>']
    for r in runs:
        rid = r.manifest["run_id"]
        head = "".join(f"<th>{_e(p)}</th>" for p in r.policies)
        body = "".join("<tr><td>" + _e(label) + "</td>" + "".join(_cell(vals[p], f"run:{rid}:{p}:{label}")
                                                                     for p in r.policies) + "</tr>"
                       for label, vals in r.rows)
        out.append(f'<details class=card><summary><b>{_e(r.manifest["scenario_id"])}</b> <span class=muted>'
                   f'{_e(rid)}</span></summary><table><tr><th>Metric</th>{head}</tr>{body}</table></details>')
    return "".join(out)


def _sweep(s: SweepView) -> str:
    out = [f'<h3>Phase 5 sweep: Orbital Edge v0.1 vs baselines</h3><p class=muted>{_e(s.manifest.get("disclaimer"))}'
           f' Sweep <code>{_e(s.manifest.get("sweep_id"))}</code>. Labels and median deltas are taken from '
           '<code>paired_comparisons.json</code> as generated (paired per seed, pre-declared tolerances).</p>']
    for comp in COMPARATORS:
        head = "".join(f"<th>{_e(m)}</th>" for m in SWEEP_METRICS)
        rows = []
        for cell in s.cells:
            tds = []
            for m in SWEEP_METRICS:
                r = s.labels.get((cell, m, comp))
                if r is None:
                    tds.append('<td class=muted>n/a</td>')
                    continue
                txt = f'{r["label"]} ({_fmt(r["median_delta"])})'
                tds.append(_cell(txt, f"phase5:{cell}:{m}:{comp}", f'l-{r["label"]}'))
            rows.append(f"<tr><td>{_e(cell)}</td>{''.join(tds)}</tr>")
        out.append(f'<div class=card><b>vs {_e(comp)}</b><table><tr><th>Cell</th>{head}</tr>{"".join(rows)}</table>'
                   '</div>')
    adv = "".join(f'<tr><td>{_e(r["cell_id"])}</td><td style="text-align:left">{_e(r["metric"])}</td>'
                  f'<td style="text-align:left">{_e(r["comparator"])}</td>'
                  + _cell(_fmt(r["median_delta"]), f'adverse:{r["cell_id"]}:{r["metric"]}:{r["comparator"]}', "l-worse")
                  + f'<td>{_e(r["worse"])} / {_e(r["n"])}</td></tr>' for r in s.adverse)
    out.append(f'<div class=card id="adverse"><b>Adverse findings ({len(s.adverse)} cell × metric × comparator '
               'labelled <span class=l-worse>worse</span>)</b><table><tr><th>Cell</th><th>Metric</th><th>Comparator'
               f'</th><th>Median delta</th><th>Seeds worse / n</th></tr>{adv}</table></div>')
    out.append(_sources(s.sources))
    return "".join(out)


def render(runs: list[RunView], sweep: SweepView | None, *, generated_from: str,
           timeline: TimelineView | None = None) -> str:
    """Without ``timeline`` the page is unchanged (Screens 1 and 4 plus a pending note); with a
    validated ``e2e-timeline/1.0`` view, Screens 2 (Event Queue) and 3 (Event Detail) replace the note."""
    events_nav = ('<a href="#queue">Event Queue</a><a href="#detail">Event Detail</a>' if timeline is not None
                  else '<a href="#pending">Event Queue / Detail</a>')
    nav = '<nav><a href="#replay">Mission Replay</a><a href="#baseline">Baseline Comparison</a>' \
          f'<a href="#adverse">Adverse findings</a>{events_nav}</nav>'
    baseline = '<h2 id="baseline">Baseline Comparison</h2><p><span class=badge>simulated</span>' \
               '<span class=badge>not a mission result</span>Metric definitions: <code>spec/05_METRICS_DEFINITION.md' \
               '</code>. Scheduler v0.1 is the reference; the v0.2 evaluation found no candidate passing all ' \
               'pre-declared guardrails (<code>reports/PHASE7_SCHEDULER_V02.md</code>).</p>'
    baseline += _run_comparison(runs) + (_sweep(sweep) if sweep else "<p class=muted>Phase 5 sweep not loaded.</p>")
    pending = '<h2 id="pending">Event Queue and Event Detail / Workflow</h2><p class=muted>These views read the ' \
              '<code>e2e-timeline/1.0</code> export (Issue #4): simulated space hop and wall-clock ground hop shown ' \
              'in separate sections, never on one duration axis. Added after the #4 slices are merged.</p>'
    css = CSS
    if timeline is not None:
        pending = timeline_view.event_queue(timeline) + timeline_view.event_detail(timeline)
        css += timeline_view.CSS
    return ("<!doctype html><html lang=en><head><meta charset=utf-8>"
            "<meta name=viewport content=\"width=device-width,initial-scale=1\">"
            "<title>Orbital Edge PoC — Mission Replay Dashboard</title>"
            f"<style>{css}</style></head><body><header><h1>Orbital Edge PoC — Mission Replay Dashboard</h1>"
            f'<div class=banner role=note data-src="disclaimer">{_e(DISCLAIMER)}</div>{nav}'
            f'<p class=muted>Read-only, offline. Generated from {_e(generated_from)}. No value on this page is '
            "computed by the dashboard.</p></header><main>"
            f"{_mission_replay(runs)}{baseline}{pending}</main></body></html>\n")
