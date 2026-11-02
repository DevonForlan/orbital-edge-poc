"""Scenario cards, policy comparison and trade-offs (presentation only).

Every number shown is a generated value of ``reports/runs/<scenario>/<run>/metrics.json`` (formatted by
``experiments.report._fmt``, exactly as in ``comparison.md``) or a label of the Phase 5 sweep. The page only
chooses which values to put where and draws zero-based bars from them. The "better / worse" markers compare
two displayed single-run values with the stated direction rule (higher or lower is better); they are a
reading aid, not a new metric, and they are not the paired multi-seed labels of the sweep.
"""

from __future__ import annotations

from collections import Counter

from orbital_edge.dashboard.adapter import COMPARATORS, SWEEP_METRICS, RunView, SweepView
from orbital_edge.dashboard.components import (
    HIGHER_IS_BETTER, LOWER_IS_BETTER, POLICY_DEFS, POLICY_NAMES, POLICY_ORDER, bar_chart, class_chip, e, num)
from orbital_edge.dashboard.scenario_info import (
    DEFAULT_KEY_METRICS, GROUPS, KEY_METRICS, OTHER_GROUP, WHAT_WE_TEST, group_of, short_id)
from orbital_edge.experiments.report import _fmt

TRADE_METRICS = ("Overall SLA met rate", "Critical SLA met rate", "Delivered events", "Lowest level never transmitted",
                 "Max backlog (events)", "Critical p95 queue wait (s)")
BASELINES = ("fifo", "priority_only")


def _vals(run: RunView, label: str) -> dict[str, str] | None:
    return next((v for lab, v in run.rows if lab == label), None)


def _rid(run: RunView) -> str:
    return run.manifest["run_id"]


def _direction(label: str) -> str | None:
    return "high" if label in HIGHER_IS_BETTER else "low" if label in LOWER_IS_BETTER else None


def _best_policies(vals: dict[str, str], label: str) -> set[str]:
    d = _direction(label)
    nums = {p: num(t) for p, t in vals.items() if num(t) is not None}
    if not d or len(set(nums.values())) < 2:
        return set()
    best = max(nums.values()) if d == "high" else min(nums.values())
    return {p for p, v in nums.items() if v == best}


def _policy_head(policies: list[str]) -> str:
    return "".join(f'<th scope="col" title="{e(POLICY_DEFS.get(p, ""))}">{e(POLICY_NAMES.get(p, p))}</th>'
                   for p in policies)


# ------------------------------------------------------------------ scenario cards


def _full_table(run: RunView) -> str:
    rid = _rid(run)
    body = "".join(
        f'<tr><th scope="row">{e(label)}</th>'
        + "".join(f'<td data-src="run:{e(rid)}:{e(p)}:{e(label)}">{e(vals[p])}</td>' for p in run.policies) + "</tr>"
        for label, vals in run.rows)
    return (f'<div class="tablewrap"><table><caption class="muted small">All metrics of this run, same rows as the '
            f'generated <code>comparison.md</code></caption><thead><tr><th scope="col">Metric</th>{_policy_head(run.policies)}'
            f'</tr></thead><tbody>{body}</tbody></table></div>')


def _card(run: RunView) -> str:
    m, rid = run.manifest, _rid(run)
    sid = m["scenario_id"]
    sh = short_id(sid)
    test = WHAT_WE_TEST.get(sh) or run.hypothesis or m.get("title", "")
    labels = [lab for lab in KEY_METRICS.get(sh, DEFAULT_KEY_METRICS) if _vals(run, lab) is not None]
    rows = []
    for lab in labels:
        vals = _vals(run, lab)
        best = _best_policies(vals, lab)
        items = "".join(
            f'<span class="pv{" is-oe" if p == "orbital_edge" else ""}"><span class="pv-name">'
            f'{e(POLICY_NAMES.get(p, p))}</span><span class="pv-val"><span data-src="card:{e(rid)}:{e(p)}:{e(lab)}">'
            f'{e(vals[p])}</span>'
            + (' <span class="best" title="best of the policies shown">\u25b2</span>' if p in best else "")
            + "</span></span>" for p in run.policies)
        rows.append(f'<div class="kr"><dt>{e(lab)}</dt><dd>{items}</dd></div>')
    accepted, rejected = m.get("events_accepted"), m.get("events_rejected")
    origin = ", ".join(f"{k} {v}" for k, v in (m.get("data_origins") or {}).items())
    meta = (f'<p class="muted small">{e(accepted)} events accepted, {e(rejected)} rejected'
            f'{" · input: " + e(origin) if origin else ""}</p>')
    hyp = ""
    if run.hypothesis:
        hyp = (f'<h4>Hypothesis (as written in <code>{e(run.scenario_path)}</code>)</h4>'
               f'<p class="muted small">{e(run.hypothesis)}</p>')
    chips = class_chip("PUBLIC_DATA_REPLAY") if "public_dataset" in (m.get("data_origins") or {}) else ""
    return (f'<article class="card scn" id="scn-{e(sh)}" aria-labelledby="t-{e(sh)}"><h3 id="t-{e(sh)}"><span class="id">{e(sh)}'
            f'</span> {e(m.get("title", sid))}</h3><p class="test"><b>What we test.</b> {e(test)}</p>'
            f'<dl class="keyres" aria-label="Key results of {e(sh)} by policy">{"".join(rows)}</dl>{meta}'
            f'<p>{class_chip("MEASURED_SIMULATION_RESULT")}{chips}</p>'
            f'<details><summary>All metrics and hypothesis</summary>{_full_table(run)}{hyp}</details></article>')


def scenario_section(runs: list[RunView]) -> str:
    placed, blocks = set(), []
    groups = [(t, s, ids) for t, s, ids in GROUPS] + [(OTHER_GROUP[0], OTHER_GROUP[1], None)]
    for title, sub, ids in groups:
        members = [r for r in runs if (short_id(r.manifest["scenario_id"]) in ids if ids else
                                       short_id(r.manifest["scenario_id"]) not in placed)]
        if not members:
            continue
        placed.update(short_id(r.manifest["scenario_id"]) for r in members)
        blocks.append(f'<div class="group"><h3>{e(title)}</h3><p>{e(sub)}</p></div><div class="grid g-cards">'
                      f'{"".join(_card(r) for r in members)}</div>')
    nav = "".join(f'<a href="#scn-{e(short_id(r.manifest["scenario_id"]))}">{e(short_id(r.manifest["scenario_id"]))}</a> '
                  for r in runs)
    return ('<section class="block" id="scenarios" aria-labelledby="h-scn"><h2 id="h-scn">Scenario Results</h2>'
            '<p class="sub">Ten controlled scenarios, each with the same workload, contact plan, payload sizes, failures '
            'and seed for every policy. Pick the question you care about; every card ends in the full metric table.</p>'
            f'<p class="small" aria-label="Jump to a scenario">{nav}</p>{"".join(blocks)}'
            f'<p class="muted small">{class_chip("CONTROLLED_ASSUMPTION")} Parameters of every scenario are '
            'controlled assumptions, not mission values. Highlight ▲ = best value among the policies shown '
            '(higher is better for rates and delivered events, lower for backlog, never-transmitted and waits).</p></section>')


# ------------------------------------------------------------------ policy comparison

QUESTIONS = (
    ("Timeliness", "How many events met their SLA?", (("Overall SLA met rate", "rate"), ("Critical SLA met rate", "rate"))),
    ("Throughput", "How many events were delivered?", (("Delivered events", "accepted"),)),
    ("Fairness", "How many low-priority events were never transmitted?", (("Lowest level never transmitted", "max"),)),
    ("Resource pressure", "How large did the backlog get?", (("Max backlog (events)", "max"),)),
)


def _chart(run: RunView, label: str, kind: str, title: str, question: str, prefix: str = "") -> str:
    vals = _vals(run, label)
    if vals is None:
        return ""
    rows = [(p, vals[p]) for p in run.policies]
    nums = [num(t) for _, t in rows if num(t) is not None]
    accepted = run.manifest.get("events_accepted")
    if kind == "rate":
        scale, note = 1.0, "Bars start at 0; a full bar is 1.000."
    elif kind == "accepted" and isinstance(accepted, int) and accepted > 0:
        scale, note = float(accepted), f"Bars start at 0; a full bar is all {accepted} accepted events."
    else:
        scale = max(nums) if nums else 1.0
        shown = f"{scale:,.0f}" if scale == int(scale) else _fmt(scale)
        note = f"Bars start at 0; a full bar is the largest value shown ({shown if nums else 'n/a'})."
    return bar_chart(title, question, rows, scale=scale, key=f"{prefix}{_rid(run)}:{label}", scale_note=note,
                     mark_best=_direction(label))


def _utilization(run: RunView) -> str:
    vals = _vals(run, "Link utilization")
    if vals is None:
        return ""
    txt = " · ".join(f"{POLICY_NAMES.get(p, p)} {vals[p]}" for p in run.policies)
    return f'<p class="vals">Link utilization (same for the compared policies when equal): {e(txt)}</p>'


def policy_section(runs: list[RunView]) -> str:
    if not runs:
        return ""
    featured = next((r for r in runs if short_id(r.manifest["scenario_id"]) == "S02"), None) or \
        max(runs, key=lambda r: r.manifest.get("events_accepted") or 0)
    fsid = short_id(featured.manifest["scenario_id"])
    policies = [p for p in POLICY_ORDER if any(p in r.policies for r in runs)]
    legend = "".join(f'<li><span class="sw p-{e(p)}" aria-hidden="true"></span><span><b>{e(POLICY_NAMES[p])}</b> '
                     f'<span class="muted small">{e(POLICY_DEFS[p])}</span></span></li>' for p in policies)
    cards = []
    for qname, qtext, metrics in QUESTIONS:
        figs = "".join(_chart(featured, lab, kind, lab, qtext) for lab, kind in metrics)
        extra = _utilization(featured) if qname == "Resource pressure" else ""
        cards.append(f'<div class="card"><h3>{e(qname)}</h3>{figs}{extra}</div>')
    allq = []
    for qname, qtext, metrics in QUESTIONS:
        lab, kind = metrics[0]
        figs = "".join(f'<div class="card">{_chart(r, lab, kind, short_id(r.manifest["scenario_id"]) + " " + r.manifest.get("title", ""), qtext, "all:")}</div>'
                       for r in runs if _vals(r, lab) is not None)
        allq.append(f'<h4>{e(qname)}: {e(qtext)}</h4><div class="grid g-two">{figs}</div>')
    return ('<section class="block" id="policies" aria-labelledby="h-pol"><h2 id="h-pol">Policy Comparison</h2>'
            '<p class="sub">Why the scheduling policy matters when resources are constrained. The same events, windows '
            'and failures are given to every policy; only the order in which events are sent differs. Featured: '
            f'<b>{e(fsid)}</b> {e(featured.manifest.get("title", ""))}.</p>'
            f'<ul class="legend" aria-label="Policies">{legend}</ul><div class="grid g-two">{"".join(cards)}</div>'
            f'<p class="muted small">{class_chip("MEASURED_SIMULATION_RESULT")} {class_chip("CONTROLLED_ASSUMPTION")} '
            'Generated single-run values of the featured scenario; not a mission result.</p>'
            f'<details><summary>The same questions for every scenario</summary>{"".join(allq)}</details></section>')


# ------------------------------------------------------------------ trade-offs and limitations


def _compare(run: RunView, label: str) -> tuple[str, str, str] | None:
    """(kind, sentence, figures) of Orbital Edge vs the two baselines for one metric, from displayed values."""
    vals = _vals(run, label)
    d = _direction(label)
    if vals is None or d is None or "orbital_edge" not in vals:
        return None
    oe = num(vals["orbital_edge"])
    if oe is None:
        return None
    better, worse, tied = [], [], []
    for b in BASELINES:
        bv = num(vals.get(b, "n/a"))
        if bv is None:
            continue
        if bv == oe:
            tied.append(b)
        elif (oe > bv) == (d == "high"):
            better.append(b)
        else:
            worse.append(b)
    if not (better or worse or tied):
        return None
    names = lambda xs: " and ".join(POLICY_NAMES[x] for x in xs)  # noqa: E731
    if better and not worse:
        kind, text = "plus", f"better than {names(better)}" + (f", equal to {names(tied)}" if tied else "")
    elif worse and not better:
        kind, text = "minus", f"worse than {names(worse)}" + (f", equal to {names(tied)}" if tied else "")
    elif better and worse:
        kind, text = "mixed", f"better than {names(better)}, worse than {names(worse)}"
    else:
        kind, text = "eq", f"equal to {names(tied)}"
    figs = " · ".join(f"{POLICY_NAMES[p]} {vals[p]}" for p in ("orbital_edge",) + BASELINES if p in vals)
    return kind, text, figs


def _tradeoff_card(run: RunView) -> str:
    m = run.manifest
    sh = short_id(m["scenario_id"])
    lines = []
    for label in TRADE_METRICS:
        c = _compare(run, label)
        if c is None:
            continue
        kind, text, figs = c
        mark = {"plus": "+", "minus": "−", "mixed": "±", "eq": "="}[kind]
        lines.append(f'<li><span class="mk {kind}" aria-hidden="true">{mark}</span><span><b>{e(label)}</b>: {e(text)}'
                     f'<br><span class="vals">{e(figs)}</span></span></li>')
    body = f'<ul>{"".join(lines)}</ul>' if lines else '<p class="muted">No directional metric to compare.</p>'
    return (f'<article class="card tradeoff" id="tr-{e(sh)}"><h3><span class="id mono">{e(sh)}</span> '
            f'{e(m.get("title", ""))}</h3>{body}</article>')


def _sweep_tally(s: SweepView) -> str:
    tally = {c: Counter(r["label"] for (cell, met, comp), r in s.labels.items() if comp == c) for c in COMPARATORS}
    labels = sorted({lab for c in tally.values() for lab in c}, key=lambda x: (x != "better", x))
    head = "".join(f'<th scope="col">vs {e(POLICY_NAMES.get(c, c))}</th>' for c in COMPARATORS)
    body = "".join(f'<tr><th scope="row">{e(lab)}</th>' + "".join(f'<td>{tally[c].get(lab, 0)}</td>' for c in COMPARATORS)
                   + "</tr>" for lab in labels)
    return (f'<div class="tablewrap"><table><caption class="muted small">Count of generated labels over '
            f'{len(s.cells)} sweep cells × {len(SWEEP_METRICS)} metrics</caption><thead><tr><th scope="col">Label</th>'
            f'{head}</tr></thead><tbody>{body}</tbody></table></div>')


def _adverse(s: SweepView) -> str:
    rows = "".join(
        f'<tr><td>{e(r["cell_id"])}</td><td>{e(r["metric"])}</td><td>{e(POLICY_NAMES.get(r["comparator"], r["comparator"]))}</td>'
        f'<td data-src="adverse:{e(r["cell_id"])}:{e(r["metric"])}:{e(r["comparator"])}">{e(_fmt(r["median_delta"]))}</td>'
        f'<td>{e(r["worse"])} / {e(r["n"])}</td></tr>' for r in s.adverse)
    return (f'<div class="tablewrap tall" id="adverse"><table class="tl"><caption class="muted small">{len(s.adverse)} '
            'cell × metric × comparator combinations labelled <b>worse</b> for Orbital Edge (paired per seed, '
            'pre-declared tolerances)</caption><thead><tr><th scope="col">Sweep cell</th><th scope="col">Metric</th>'
            '<th scope="col">Comparator</th><th scope="col">Median delta</th><th scope="col">Seeds worse / n</th></tr>'
            f'</thead><tbody>{rows}</tbody></table></div>')


LIMITS = (
    ("L-01", "Every scenario parameter (loads, capacities, windows, SLA targets) is a controlled assumption; no TAS or "
             "mission data was used."),
    ("L-02 / L-03", "A single link with a constant rate per window and no protocol model (no CCSDS or DTN)."),
    ("L-20 / L-21", "S10 uses one public NASA FIRMS snapshot and contains no level-1 (critical) events."),
    ("L-30", "Ground delivery is loopback-only; its timings are local measurements, not network or mission latency."),
    ("L-34", "Delivery is at-least-once with receiver de-duplication; no exactly-once claim."),
    ("L-40", "The simulated space hop and the wall-clock ground hop are separate clocks; no end-to-end latency exists."),
)


def tradeoff_section(runs: list[RunView], sweep: SweepView | None) -> str:
    cards = "".join(_tradeoff_card(r) for r in runs)
    sweep_html = ""
    if sweep is not None:
        sweep_html = ('<h3 style="margin-top:28px">Across load and SLA conditions (Phase 5 sweep)</h3>'
                      f'<p class="muted">{e(sweep.manifest.get("disclaimer"))} Sweep <code>{e(sweep.manifest.get("sweep_id"))}'
                      '</code>. Labels are those generated in <code>paired_comparisons.json</code>; adverse results stay '
                      f'visible below.</p>{_sweep_tally(sweep)}<div style="height:12px"></div>{_adverse(sweep)}')
    limits = "".join(f'<li><span class="chip chip-class">{e(i)}</span> {e(t)}</li>' for i, t in LIMITS)
    return ('<section class="block" id="tradeoffs" aria-labelledby="h-tr"><h2 id="h-tr">Trade-offs and Limitations</h2>'
            '<p class="sub">Where Orbital Edge v0.1 does better, where it does worse or trades something away. '
            'Nothing is hidden: each marker compares the displayed single-run values with the baselines '
            '(FIFO, Priority-only). + better, − worse, ± mixed, = equal. A marker flags any difference in the '
            'displayed values, however small; the sweep further down applies pre-declared tolerances.</p>'
            f'<div class="grid g-cards">{cards}</div>{sweep_html}'
            '<h3 style="margin-top:28px">Limitations that bound every reading</h3>'
            f'<ul class="legend" style="display:grid;gap:8px">{limits}</ul>'
            '<p class="muted small">Full register: <code>validation/LIMITATIONS_REGISTER.md</code>. Scheduler v0.1 is the '
            'reference; the v0.2 evaluation found no candidate passing all pre-declared guardrails '
            '(<code>reports/PHASE7_SCHEDULER_V02.md</code>).</p></section>')
