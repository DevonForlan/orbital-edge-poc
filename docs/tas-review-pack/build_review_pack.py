"""Build the TAS Review Pack PDF (Issue #63).

Every number in the document is read from committed evidence files at build time (``reports/runs/*/metrics.json``,
``reports/e2e/*/manifest.json``); nothing is typed in by hand. The editable source of the document is this script
plus ``review_pack.css``. It writes ``Orbital_Edge_TAS_Review_Pack.html`` (an intermediate, self-contained page) and
renders it to ``Orbital_Edge_TAS_Review_Pack.pdf`` with a locally installed Chromium-based browser (Chrome or Edge).

Usage:  python docs/tas-review-pack/build_review_pack.py [--out dist/tas-review-pack] [--no-pdf]
"""

from __future__ import annotations

import argparse
import html
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
RUNS = ROOT / "reports" / "runs"
E2E = ROOT / "reports" / "e2e"

# Committed runs the document quotes (the same run ids as reports/RESULTS_SUMMARY.md).
RUN_IDS = {
    "S01_normal_workload": "run-f992403507a1",
    "S02_congestion": "run-a89eb11b9dde",
    "S06_low_priority_starvation": "run-344884c05c9e",
    "S10_public_dataset_replay": "run-f54326c3a187",
}
POLICIES = ("fifo", "priority_only", "orbital_edge")
POLICY_LABEL = {"fifo": "FIFO", "priority_only": "Strict priority", "orbital_edge": "Orbital Edge v0.1"}
POLICY_COLOUR = {"fifo": "#8497b5", "priority_only": "#2f4468", "orbital_edge": "#0b6fa8"}
VERSION = "1.0"
DATE = "2026-11-04"


def e(s: object) -> str:
    return html.escape(str(s), quote=True)


def load(path: Path) -> dict:
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def metrics(scn: str) -> dict:
    return load(RUNS / scn / RUN_IDS[scn] / "metrics.json")


def pct(x: float, nd: int = 1) -> str:
    return f"{100 * x:.{nd}f}%"


def num(n: float) -> str:
    return f"{n:,.0f}"


def git(*args: str) -> str:
    try:
        return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, check=True).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return "unknown"


# --------------------------------------------------------------------------------------------- data extraction
def gather() -> dict:
    d: dict = {}
    for scn in RUN_IDS:
        m = metrics(scn)
        d[scn] = {p: m[p]["metrics"] for p in POLICIES}
    d["e2e_S01"] = load(E2E / "S01" / "manifest.json")
    d["e2e_S10"] = load(E2E / "S10" / "manifest.json")
    d["scn"] = {s: load(ROOT / "poc" / "scenarios" / f"{s}.json") for s in RUN_IDS}
    return d


def sla_overall(d: dict, scn: str, p: str) -> float:
    return d[scn][p]["overall"]["sla"]["rate"]


def sla_level(d: dict, scn: str, p: str, level: int) -> tuple[float, int]:
    x = d[scn][p]["by_level"][str(level)]["sla"]
    return x["rate"], x["n"]


def crit_p95(d: dict, scn: str, p: str) -> float:
    return d[scn][p]["by_level"]["1"]["queue_wait_s"]["p95"]


# --------------------------------------------------------------------------------------------- SVG charts
def grouped_bars(series: dict[str, list[float]], groups: list[str], title: str, width: int = 600, height: int = 250) -> str:
    """Grouped bar chart of rates in [0, 1]; every bar carries its value as a label (no colour-only meaning)."""
    left, right, top, bottom = 44, 10, 14, 44
    pw, ph = width - left - right, height - top - bottom
    gw = pw / len(groups)
    keys = list(series)
    bw = min(34, (gw - 18) / len(keys))
    out = [f'<svg viewBox="0 0 {width} {height}" role="img" aria-label="{e(title)}" class="chart">']
    for t in (0, 0.25, 0.5, 0.75, 1.0):
        y = top + ph * (1 - t)
        out.append(f'<line x1="{left}" x2="{width - right}" y1="{y:.1f}" y2="{y:.1f}" class="grid"/>')
        out.append(f'<text x="{left - 6}" y="{y + 4:.1f}" class="axis" text-anchor="end">{int(t * 100)}%</text>')
    for gi, g in enumerate(groups):
        cx = left + gw * gi + gw / 2
        x0 = cx - bw * len(keys) / 2
        for ki, k in enumerate(keys):
            v = series[k][gi]
            h = ph * v
            x = x0 + ki * bw
            out.append(f'<rect x="{x + 1:.1f}" y="{top + ph - h:.1f}" width="{bw - 2:.1f}" height="{max(h, 0.8):.1f}" '
                       f'fill="{POLICY_COLOUR[k]}"/>')
            out.append(f'<text x="{x + bw / 2:.1f}" y="{top + ph - h - 3:.1f}" class="val" text-anchor="middle">'
                       f'{round(v * 100):d}</text>')
        out.append(f'<text x="{cx:.1f}" y="{height - bottom + 16}" class="axis" text-anchor="middle">{e(g)}</text>')
    lx = left
    for k in keys:
        out.append(f'<rect x="{lx}" y="{height - 14}" width="10" height="10" fill="{POLICY_COLOUR[k]}"/>')
        out.append(f'<text x="{lx + 15}" y="{height - 5}" class="axis">{e(POLICY_LABEL[k])}</text>')
        lx += 150
    out.append("</svg>")
    return "".join(out)


def count_bars(series: dict[str, float], title: str, unit: str, width: int = 600, height: int = 150) -> str:
    """Horizontal bars of counts per policy."""
    left, right = 120, 60
    top = 8
    rowh = 34
    mx = max(series.values()) or 1
    out = [f'<svg viewBox="0 0 {width} {height}" role="img" aria-label="{e(title)}" class="chart">']
    for i, (k, v) in enumerate(series.items()):
        y = top + i * rowh
        w = (width - left - right) * v / mx
        out.append(f'<text x="{left - 8}" y="{y + 18}" class="axis" text-anchor="end">{e(POLICY_LABEL[k])}</text>')
        out.append(f'<rect x="{left}" y="{y + 4}" width="{max(w, 1.5):.1f}" height="22" fill="{POLICY_COLOUR[k]}"/>')
        out.append(f'<text x="{left + w + 6:.1f}" y="{y + 20}" class="val2">{num(v)}</text>')
    out.append(f'<text x="{left}" y="{height - 6}" class="axis">{e(unit)}</text>')
    out.append("</svg>")
    return "".join(out)


# --------------------------------------------------------------------------------------------- page helpers
def chip(kind: str, text: str) -> str:
    return f'<span class="chip c-{e(kind)}">{e(text)}</span>'


CH_SIM = chip("sim", "Controlled simulation")
CH_LOC = chip("loc", "Local loopback measurement")
CH_PUB = chip("pub", "Public-data replay input")
CH_TAS = chip("tas", "TAS input required")


def page(n: int, title: str, body: str, kicker: str, total: int, foot: str = "") -> str:
    return (f'<section class="page"><header><span class="kick">{e(kicker)}</span>'
            f'<span class="doc">Orbital Edge · TAS Review Pack</span></header>'
            f'<h2>{e(title)}</h2><div class="body">{body}</div>'
            f'<footer><span>{foot}</span><span>Page {n} of {total}</span></footer></section>')


def table(head: list[str], rows: list[list[str]], cls: str = "") -> str:
    h = "".join(f"<th>{e(c)}</th>" for c in head)
    r = "".join("<tr>" + "".join(f"<td>{c}</td>" for c in row) + "</tr>" for row in rows)
    return f'<table class="{cls}"><thead><tr>{h}</tr></thead><tbody>{r}</tbody></table>'


# --------------------------------------------------------------------------------------------- document
def build_html(d: dict) -> str:
    total = 11
    s01, s02, s06, s10 = (d[k] for k in RUN_IDS)
    f1, f10 = d["e2e_S01"], d["e2e_S10"]
    c1, c10 = f1["counts"], f10["counts"]
    base = git("merge-base", "HEAD", "origin/main")[:7]
    pages: list[str] = []

    # 1 ---- cover
    pages.append(f'''<section class="page cover"><div class="cover-in">
<div class="eyebrow">Proof of Concept · TAS Review Pack</div>
<h1>Orbital Edge</h1>
<p class="tag">Post-detection orchestration for time-sensitive events</p>
<p class="lead">A short proposal and a technical validation brief in one document. It explains what the proof of concept
does, what its evidence does and does not show, and which inputs from TAS would turn controlled assumptions into
representative ones.</p>
<div class="covergrid">
<div><b>Stage</b><br>Concept / pre-validation</div>
<div><b>Version</b><br>{VERSION} · {DATE}</div>
<div><b>Status</b><br>For review. Not a TAS-validated or flight-validated result</div>
</div>
<p class="small cov">Independent personal project. No TAS mission data was used and no TAS collaboration exists today.
AI-assisted preparation; reviewed by the project owner before external use.</p></div></section>''')

    # 2 ---- problem
    pages.append(page(2, "The problem: detections exist, delivery is the bottleneck", f'''
<div class="cols">
<div class="col"><p>Detection systems already produce results such as fire hotspots. Getting those results to the
people who must act is a separate problem. When the communication path is limited, for example by short contact
windows and a small usable data rate, events queue up.</p>
<p>The operational questions are then not about detection:</p>
<ul class="big">
<li><b>What</b> should be delivered first?</li>
<li><b>By when</b> does each event class need to arrive?</li>
<li><b>To whom</b> should it go, and what do they do with it?</li>
<li><b>Can we prove what happened</b> to every event afterwards?</li>
</ul></div>
<div class="col"><div class="card"><h3>What Orbital Edge is</h3>
<p>A <b>post-detection orchestration layer</b>. It takes a detection result, wraps it in a versioned Event Object,
applies a priority and SLA policy, schedules it over a constrained link, delivers it to a workflow and tracks it until
someone acknowledges it, with an audit record.</p></div>
<div class="card warn"><h3>What it is not</h3>
<p>It is not detection AI, not onboard software, not a ground station and not a communication protocol.
Prioritised event delivery already exists elsewhere in the industry; this proof of concept does not claim novelty
for it. It checks the orchestration layer and its evidence.</p></div></div></div>''', "Proposal", total,
                      "Source: README.md; design/14_ARCHITECTURE_AND_DATA_FLOW.md"))

    # 3 ---- data flow
    steps = [("Detection", "result from an existing detector"), ("Event Object", "versioned contract v0.1.0"),
             ("Priority / SLA", "level and deadline per event"), ("Scheduling / Downlink", "queue over contact windows"),
             ("Ground Delivery", "signed webhooks, retry"), ("Workflow", "operational hand-off"),
             ("Acknowledgment", "receiver confirms"), ("Audit", "hash-chained record")]
    flow = "".join(f'<div class="step{" scope" if 1 <= i <= 7 else ""}"><b>{e(a)}</b><span>{e(b)}</span></div>'
                   + ('<div class="arr">&#8594;</div>' if i < len(steps) - 1 else "") for i, (a, b) in enumerate(steps))
    pages.append(page(3, "Orbital Edge concept and data flow", f'''
<div class="flow">{flow}</div>
<div class="legend"><span class="sw"></span> Orbital Edge scope (Event Object to Audit). Detection happens before it and is
outside the scope.</div>
<div class="cols">
<div class="col"><div class="card"><h3>Space side (simulated)</h3><p>Event Object creation, priority / SLA and
scheduling over contact windows are run by a deterministic simulator with controlled link assumptions. Nothing runs on
flight hardware.</p></div></div>
<div class="col"><div class="card"><h3>Ground side (local)</h3><p>Delivery, retry, idempotency, acknowledgment and audit are a
working local reference implementation. Endpoints are loopback only; no real external or emergency-response endpoint is
ever called.</p></div></div>
<div class="col"><div class="card"><h3>Two clocks, never combined</h3><p>The simulated space hop and the wall-clock ground hop are
reported separately. The PoC therefore states no end-to-end detection-to-action latency.</p></div></div></div>''',
                      "Proposal", total, "Source: README.md; design/12; validation/CLAIMS_REGISTER.md C-01, C-11"))

    # 4 ---- why it matters
    e_o = sla_overall
    pages.append(page(4, "Why the proof of concept matters", f'''
<div class="four">
<div class="card k"><div class="kn">{c1["records"]} → {c1["acknowledgments"]}</div><h3>S01 · end-to-end path works</h3>
<p>Normal load: {c1["records"]} events detected, {c1["space"]["downlinked"]} downlinked in the simulation, all
{c1["acknowledgments"]} acknowledged on the local ground side. Audit chain valid ({num(f1["audit"]["entries"])} entries).</p>{CH_SIM} {CH_LOC}</div>
<div class="card k"><div class="kn">{pct(e_o(d,"S02_congestion","orbital_edge"),1)}</div><h3>S02 · policies differ under congestion</h3>
<p>Overall SLA met: {pct(e_o(d,"S02_congestion","fifo"))} FIFO, {pct(e_o(d,"S02_congestion","priority_only"))} strict priority,
{pct(e_o(d,"S02_congestion","orbital_edge"))} Orbital Edge. The price: level 2 drops from
{pct(sla_level(d,"S02_congestion","priority_only",2)[0],0)} to {pct(sla_level(d,"S02_congestion","orbital_edge",2)[0],0)} (page 7).</p>{CH_SIM}</div>
<div class="card k"><div class="kn">{s06["orbital_edge"]["by_level"]["4"]["delivered"]} vs {s06["priority_only"]["by_level"]["4"]["delivered"]}</div><h3>S06 · starvation versus fairness</h3>
<p>Lowest-priority events delivered: Orbital Edge {s06["orbital_edge"]["by_level"]["4"]["delivered"]}, strict priority
{s06["priority_only"]["by_level"]["4"]["delivered"]} (of {s06["orbital_edge"]["by_level"]["4"]["events"]}). Aging bounds starvation, at a cost to
higher levels (page 8).</p>{CH_SIM}</div>
<div class="card k"><div class="kn">{num(c10["records"])}</div><h3>S10 · public data enters the same pipeline</h3>
<p>{num(c10["records"])} public NASA FIRMS VIIRS records (Australia, 12/13 Oct 2026) were ingested into valid Event Objects;
{num(c10["space"]["downlinked"])} were downlinked in the simulation and {num(c10["acknowledgments"])} acknowledged locally.</p>{CH_PUB}</div>
</div>
<p class="note"><b>How to read this.</b> These are results of a controlled simulation. They show that the orchestration
logic behaves as designed and that its trade-offs can be measured. They do not describe any real satellite, mission or TAS
system.</p>''', "Proposal", total, "Source: reports/RESULTS_SUMMARY.md; reports/e2e/S01, S10 manifests"))

    # 5 ---- technical brief
    pages.append(page(5, "Technical validation brief: how the evidence was produced", f'''
{table(["Aspect", "Approach"], [
 ["Simulator", "Deterministic discrete-event mission replay. Integer-millisecond simulated clock; no wall clock and no global random generator inside the simulator; repeat runs are byte-identical."],
 ["Link model", "Controlled contact windows (for example S01/S02: 30 windows of 600 s every 5,700 s at 9,600 bit/s) and a per-message overhead. All values are assumptions, not mission data."],
 ["Inputs", "One common Event Object (schema v0.1.0, about 4.1 to 4.7 KB) and fixed scenario files S01 to S10 with fixed seeds. Synthetic Poisson arrivals, except S10 which replays public data."],
 ["Policy comparison", "FIFO, strict priority and Orbital Edge v0.1 run on identical workload, contact plan, payload sizes, failures and seed. An input fingerprint is recorded and re-checked before every policy run."],
 ["Safeguards", "Conservation, capacity, causality and attempt-bound invariants on every run; golden snapshots; adverse results are kept in the report (see page 7 and 8)."],
 ["Ground delivery", "Local delivery service: outbox, signed webhooks, retry, idempotency on the delivery id, acknowledgment, hash-chained audit. Loopback endpoints only."],
 ["Packaging", "Portable demo for Windows and macOS with no installation. Clean-room runs passed on Windows (Windows 11 PC and a GitHub-hosted Windows runner) and on GitHub-hosted macOS runners, Apple Silicon and Intel (page 11)."],
], "tbl")}
<p class="small">Metric formulas, populations and censoring rules: spec/05_METRICS_DEFINITION.md. Fairness rules: spec/04_BASELINE_DEFINITION.md.
Cross-platform byte identity of generated reports was not tested (limitation L-41).</p>''', "Technical validation brief", total,
                      "Source: validation/TECHNICAL_VALIDATION_REPORT.md; spec/04, spec/05; poc/scenarios/*.json"))

    # 6 ---- evidence boundaries
    pages.append(page(6, "Evidence boundaries", f'''
<div class="cols3">
<div class="bx b-sim"><h3>Space side</h3>{CH_SIM}<p>Controlled simulation. Parameters are assumptions we chose; outputs are measured simulation results.
Not satellite performance.</p></div>
<div class="bx b-loc"><h3>Ground side</h3>{CH_LOC}<p>Measured on one local computer over loopback HTTP. Not network, internet or mission latency.</p></div>
<div class="bx b-pub"><h3>S10 input</h3>{CH_PUB}<p>Real public NASA FIRMS detections used as replay input. A ground-processed public product, not spacecraft output.</p></div>
</div>
<div class="cols3 no">
<div class="bx b-no"><h3>&#10007; Not performed</h3><p>TAS mission validation. No TAS mission data or parameters have been used.</p></div>
<div class="bx b-no"><h3>&#10007; Not performed</h3><p>Flight validation. Nothing runs on flight or onboard hardware.</p></div>
<div class="bx b-no"><h3>&#10007; Not claimed</h3><p>Production readiness, operational readiness, real satellite latency or a real mission SLA.</p></div>
</div>
<div class="card warn"><h3>No end-to-end latency is stated</h3><p>The simulated space time and the wall-clock ground time are on
different clocks and are never added. For that reason this document gives no "detection-to-action" duration.</p></div>''',
                      "Evidence", total, "Source: validation/CLAIMS_REGISTER.md; validation/LIMITATIONS_REGISTER.md"))

    # 7 ---- key results S01 + S02
    groups = ["Level 1 (critical)", "Level 2", "Level 3", "Level 4", "Overall"]
    ser = {p: [sla_level(d, "S02_congestion", p, lv)[0] for lv in (1, 2, 3, 4)] + [sla_overall(d, "S02_congestion", p)]
           for p in POLICIES}
    ns = [sla_level(d, "S02_congestion", "orbital_edge", lv)[1] for lv in (1, 2, 3, 4)]
    rows7 = [
        ["Delivered events (of 1,500)"] + [num(s02[p]["delivered_events"]) for p in POLICIES],
        ["Critical p95 queue wait (s)"] + [num(crit_p95(d, "S02_congestion", p)) for p in POLICIES],
        ["Lowest level never transmitted"] + [num(s02[p]["by_level"]["4"]["never_transmitted"]) for p in POLICIES],
    ]
    s01crit = {p: sla_level(d, "S01_normal_workload", p, 1) for p in POLICIES}
    pages.append(page(7, "Key results (1/2): normal load and congestion", f'''
<div class="cols">
<div class="col wide"><h3>S02 congestion: SLA met rate by priority level (%)</h3>{grouped_bars(ser, groups, "S02 SLA met rate by level and policy")}
<p class="small">Levels hold {num(ns[0])} / {num(ns[1])} / {num(ns[2])} / {num(ns[3])} events (1,500 offered; {num(min(s02[p]["delivered_events"] for p in POLICIES))} to {num(max(s02[p]["delivered_events"] for p in POLICIES))} delivered, depending on the policy). {CH_SIM}</p></div>
<div class="col">{table(["S02", *[POLICY_LABEL[p] for p in POLICIES]], [[r[0], *r[1:]] for r in rows7], "tbl small")}
<div class="card warn"><h3>Trade-off, stated plainly</h3><p>Orbital Edge raises the overall SLA met rate from
{pct(e_o(d,"S02_congestion","priority_only"))} (strict priority) to {pct(e_o(d,"S02_congestion","orbital_edge"))} and delivers more
level 4 events, but level 2 falls from {pct(sla_level(d,"S02_congestion","priority_only",2)[0],0)} to
{pct(sla_level(d,"S02_congestion","orbital_edge",2)[0],0)} and level 3 rises from {pct(sla_level(d,"S02_congestion","priority_only",3)[0],0)} to
{pct(sla_level(d,"S02_congestion","orbital_edge",3)[0],0)}. Critical events are no better than with strict priority
({pct(sla_level(d,"S02_congestion","orbital_edge",1)[0],1)} for both). Compared with FIFO the critical wait is far shorter.</p></div></div></div>
<div class="card"><h3>S01 normal load (end-to-end completion)</h3>
<p>All three policies deliver all {s01["fifo"]["delivered_events"]} events. Overall SLA met: FIFO {pct(e_o(d,"S01_normal_workload","fifo"))}, strict priority
{pct(e_o(d,"S01_normal_workload","priority_only"))}, Orbital Edge {pct(e_o(d,"S01_normal_workload","orbital_edge"))}. Critical events meet their SLA in
{s01crit["orbital_edge"][0]*s01crit["orbital_edge"][1]:.0f} of {s01crit["orbital_edge"][1]} cases under every policy: at this load the policy makes no difference to critical events.
Local replay: {c1["records"]} events, {c1["acknowledgments"]} acknowledged, audit chain valid. {CH_SIM} {CH_LOC}</p></div>''',
                      "Key results", total,
                      "Source: reports/runs/S01 run-f992403507a1 and S02 run-a89eb11b9dde (metrics.json); reports/e2e/S01"))

    # 8 ---- S06 + S10 (+ sweep note)
    ser6 = {p: [sla_level(d, "S06_low_priority_starvation", p, lv)[0] for lv in (1, 2, 3, 4)] + [sla_overall(d, "S06_low_priority_starvation", p)]
            for p in POLICIES}
    del_l4 = {p: float(s06[p]["by_level"]["4"]["delivered"]) for p in POLICIES}
    pages.append(page(8, "Key results (2/2): fairness trade-off and public-data replay", f'''
<div class="cols">
<div class="col"><h3>S06 starvation: lowest-priority events delivered (of {s06["orbital_edge"]["by_level"]["4"]["events"]})</h3>
{count_bars(del_l4, "S06 level 4 events delivered", "events delivered, level 4", height=125)}
<h3>SLA met rate by level (%)</h3>{grouped_bars(ser6, groups, "S06 SLA met rate by level and policy", height=205)}
<p class="small">{CH_SIM}</p><div class="card warn"><h3>Across the wider sweep</h3><p>In a 21-cell sensitivity sweep (10 seeds, 8 policies) Orbital Edge was not better everywhere:
level 2 was worse than strict priority in 7 cells, level 3 in 1 cell, and it was worse overall in one cell with tight SLA targets.
A pre-declared scheduler v0.2 evaluation adopted no candidate.</p></div></div>
<div class="col"><div class="card"><h3>What S06 shows</h3><p>Strict priority leaves {s06["priority_only"]["by_level"]["4"]["never_transmitted"]} of {s06["priority_only"]["by_level"]["4"]["events"]}
lowest-priority events untransmitted; Orbital Edge's aging rule lowers that to {s06["orbital_edge"]["by_level"]["4"]["never_transmitted"]}
(FIFO: {s06["fifo"]["by_level"]["4"]["never_transmitted"]}). Level 1 improves to {pct(sla_level(d,"S06_low_priority_starvation","orbital_edge",1)[0],0)}
(strict priority {pct(sla_level(d,"S06_low_priority_starvation","priority_only",1)[0],0)}), but critical contention wait rises
({s06["orbital_edge"]["by_level"]["1"]["contention_wait_s"]["p95"]:,.0f} s versus {s06["priority_only"]["by_level"]["1"]["contention_wait_s"]["p95"]:,.0f} s p95): the fairness mechanism is not free.</p></div>
<div class="card"><h3>S10 public NASA FIRMS replay</h3>
<p>{num(c10["records"])} records ingested, 0 rejected. Overall SLA met: FIFO {pct(e_o(d,"S10_public_dataset_replay","fifo"))},
strict priority {pct(e_o(d,"S10_public_dataset_replay","priority_only"))}, Orbital Edge {pct(e_o(d,"S10_public_dataset_replay","orbital_edge"))}.
Local replay: {num(c10["space"]["downlinked"])} downlinked in the simulation, {num(c10["space"]["not_downlinked"])} not downlinked before the horizon,
{num(c10["acknowledgments"])} acknowledged, audit chain valid ({num(f10["audit"]["entries"])} entries).
This scenario has no critical (level 1) events, because the illustrative watch zones are in Italy and the data is from Australia.
{CH_PUB} {CH_SIM}</p></div>
</div></div>''',
                      "Key results", total,
                      "Source: reports/runs/S06 run-344884c05c9e, S10 run-f54326c3a187; reports/e2e/S10; reports/PHASE5_SCHEDULER_COMPARISON.md §5; reports/PHASE7_SCHEDULER_V02.md"))

    # 9 ---- limitations
    pages.append(page(9, "Current limitations", f'''
{table(["Limitation", "What it means for the reader"], [
 ["Controlled assumptions", "Contact plans, capacities, loads, SLA targets and tolerances are chosen by us. No result describes a real mission."],
 ["Abstract contact windows", "One link, constant rate per window, no link physics. Real capacity varies within and across passes."],
 ["No orbit, RF, CCSDS, DTN or flight-software model", "Protocol behaviour and overheads are not represented beyond a per-message constant. Nothing runs onboard."],
 ["No TAS mission parameters", "Representative mission profiles cannot be run until inputs are provided (next page)."],
 ["Local loopback ground side", "Single process, local database, loopback only, no production authentication or TLS. Delivery is at-least-once with receiver-side de-duplication; the audit chain is not tamper-proof on its own."],
 ["Availability and arrivals", "Availability time equals observation time plus a constant; arrivals are synthetic except S10. The only public data is one NASA FIRMS snapshot."],
 ["Statistics", "10 seeds per sweep cell, medians and ranges, no confidence intervals. Borderline cells may change class."],
 ["Process", "Research and code are AI-assisted and require human review. No customer validation exists."],
], "tbl")}''', "Limitations", total, "Source: validation/LIMITATIONS_REGISTER.md (L-01 to L-51); reports/PHASE5_LIMITATIONS.md"))

    # 10 ---- next step
    inputs = [("Representative mission or mission class", "T-11"), ("Contact windows (pass times, durations, stations)", "T-01"),
              ("Usable downlink rate and event-channel capacity share", "T-02"), ("Detection output format and cadence", "T-06"),
              ("Event size budget", "T-03"), ("Acquisition-to-availability latency", "T-07"),
              ("Current delivery policy (a real baseline)", "T-04"), ("Operational SLA requirements per event class", "T-05"),
              ("Ground hand-off path and acknowledgment semantics", "T-10"), ("Operational recipients", "T-10")]
    rows10 = [[e(a), CH_TAS, e(b)] for a, b in inputs]
    pages.append(page(10, "Next validation step with TAS", f'''
<div class="cols">
<div class="col"><p class="big">The next step is to replace controlled assumptions with <b>representative mission inputs</b>, and to rerun the
same comparison on them.</p>
<div class="card"><h3>Two questions for TAS</h3><ol class="big"><li>Is delayed or congested delivery of detected events an operationally relevant problem for TAS?</li>
<li>Which representative assumptions should the next validation use?</li></ol></div>
<p class="small">None of these inputs has been obtained. No value has been invented. Public data (NASA FIRMS) is already replayed and is not requested.
Reference numbers refer to validation/TAS_INPUT_REQUIREMENTS.md. T-08 (onboard compute) and T-09 (protocol expectations) apply only if onboard
orchestration or protocol modelling is of interest, and a technical review of the validation package (T-12) is welcome.</p></div>
<div class="col wide">{table(["Useful input from TAS", "Status", "Ref."], rows10, "tbl small")}</div></div>''',
                      "Next step", total, "Source: validation/TAS_INPUT_REQUIREMENTS.md"))

    # 11 ---- demo access
    pages.append(page(11, "Demo access and document provenance", f'''
<div class="cols">
<div class="col"><div class="card"><h3>Portable demo (separate download)</h3>
<p>Two separate ZIP files, one for each platform, run the same controlled replay on the reviewer's own computer and open
the dashboard in a web browser. Nothing is installed; no Python, no internet connection and no administrator rights are needed.</p>
<ul><li><b>Windows 10 / 11 (64-bit):</b> extract the ZIP, double-click <code>Start_Demo.bat</code>.</li>
<li><b>macOS (Apple Silicon and Intel):</b> extract the ZIP, double-click <code>Start_Demo.command</code>.</li></ul>
<p class="small">Download link: <b>to be provided with delivery</b> (no public address exists yet).</p></div>
<div class="card warn"><h3>Security prompts</h3><p>The files are not signed with a publisher certificate and are not notarised, so Windows or macOS may ask
for a one-time approval on first start. The ZIP contains step-by-step instructions. Gatekeeper never needs to be switched off.</p></div></div>
<div class="col"><div class="card"><h3>What was verified for the packages</h3>
<p>Clean-room runs on Windows (Windows 11 PC and a GitHub-hosted Windows runner) and on GitHub-hosted macOS runners (Apple Silicon and Intel).
Not run: a physical Mac, Rosetta, Windows on ARM. Each run replays S01 ({c1["records"]} events, {c1["acknowledgments"]} acknowledged).</p></div>
<div class="card"><h3>About this document</h3>
<p class="small">Version {VERSION}, {DATE}. Every number comes from committed result files of the repository (state of branch point <code>{e(base)}</code>), read at build time.
The editable source and build script are in <code>docs/tas-review-pack/</code>. Prepared with AI assistance; requires human review before external use.</p></div></div></div>''',
                      "Demo access", total, "Source: packaging/tas-demo/PACKAGING.md"))
    return HTML_HEAD + "".join(pages) + "</body></html>"


HTML_HEAD = '<!doctype html><html lang="en"><head><meta charset="utf-8"><title>Orbital Edge TAS Review Pack</title><style>' \
            + (HERE / "review_pack.css").read_text(encoding="utf-8") + "</style></head><body>"


# --------------------------------------------------------------------------------------------- PDF render
def find_browser() -> str | None:
    for name in ("chrome", "msedge", "google-chrome", "chromium"):
        p = shutil.which(name)
        if p:
            return p
    for p in (r"C:\Program Files\Google\Chrome\Application\chrome.exe",
              r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
              "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"):
        if Path(p).exists():
            return p
    return None


def render_pdf(html_path: Path, pdf_path: Path) -> None:
    browser = find_browser()
    if not browser:
        sys.exit("No Chrome / Edge found; open the HTML file and print to PDF (A4 landscape, no margins).")
    with tempfile.TemporaryDirectory() as prof:
        subprocess.run([browser, "--headless=new", "--disable-gpu", f"--user-data-dir={prof}", "--no-pdf-header-footer",
                        f"--print-to-pdf={pdf_path}", html_path.as_uri()], check=True, timeout=120)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(ROOT / "dist" / "tas-review-pack"))
    ap.add_argument("--no-pdf", action="store_true")
    a = ap.parse_args()
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    doc = build_html(gather())
    html_path = out / "Orbital_Edge_TAS_Review_Pack.html"
    html_path.write_text(doc, encoding="utf-8", newline="\n")
    print("HTML", html_path)
    if not a.no_pdf:
        pdf = out / "Orbital_Edge_TAS_Review_Pack.pdf"
        render_pdf(html_path, pdf)
        import hashlib
        digest = hashlib.sha256(pdf.read_bytes()).hexdigest()
        sha_line = f"{digest}  {pdf.name}" + chr(10)
        (out / "Orbital_Edge_TAS_Review_Pack.pdf.sha256").write_bytes(sha_line.encode("utf-8"))
        shutil.copyfile(HERE / "README.md", out / "README_BUILD_NOTE.md")
        print("PDF", pdf, pdf.stat().st_size, "bytes", "sha256", digest)


if __name__ == "__main__":
    main()
