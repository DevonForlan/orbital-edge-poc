"""Story sections of the dashboard: Executive Overview, Evidence Scope, End-to-End Flow (presentation only).

Headline numbers are the generated values of the active timeline (and of the run manifest that records that
timeline's sha256); nothing is estimated or rounded into a new claim.
"""

from __future__ import annotations

from orbital_edge.dashboard.adapter import TimelineView
from orbital_edge.dashboard.components import class_chip, e, status

DISCLAIMER = ("Controlled simulation (CONTROLLED_ASSUMPTION parameters; MEASURED_SIMULATION_RESULT values) and "
              "public-data replay. Not a mission, flight or TAS measurement; not TAS-validated. Adverse results are "
              "shown, not hidden.")
PURPOSE = ("Orbital Edge is a post-detection orchestration layer: it takes a detection result, turns it into a "
           "versioned Event Object, prioritises it against an SLA, schedules it over a constrained downlink, delivers "
           "it to a workflow and tracks it until someone acknowledges it. It is built for time-sensitive events under "
           "constrained communication resources.")
BOUNDARY = ("It does not detect anything, does not run onboard and does not implement link protocols. Prioritised "
            "event delivery already exists elsewhere; this PoC checks the orchestration layer and its evidence, not "
            "novelty.")


def _tile(label: str, value: str, of: str | None, note: str, cls: str, src: str, extra: str = "") -> str:
    tail = f' <span class="of">/ {e(of)}</span>' if of is not None else ""
    return (f'<div class="card kpi"><div class="num" data-src="{e(src)}">{e(value)}</div>'
            f'<div class="lbl">{e(label)}{tail}</div><div class="muted small">{e(note)}</div>'
            f'<div class="src">{class_chip(cls)}{extra}</div></div>')


def _kpis(tv: TimelineView) -> str:
    t = tv.timeline
    counts = t.counts
    events = counts.get("events", len(t.events))
    tiles = [_tile("Events", str(events), None, "detections replayed in this run", "MEASURED_SIMULATION_RESULT",
                   "kpi:events")]
    m = tv.run_manifest
    if m:
        space = m["counts"].get("space", {})
        ground = m["counts"].get("ground", {})
        if "downlinked" in space:
            tiles.append(_tile("Downlinked", str(space["downlinked"]), str(events), "simulated space hop completed",
                               "MEASURED_SIMULATION_RESULT", "kpi:downlinked"))
        if "deliveries" in ground:
            delivered = (ground.get("by_status") or {}).get("delivered", 0)
            tiles.append(_tile("Ground deliveries accepted", str(delivered), str(ground["deliveries"]),
                               "workflow endpoints, local loopback", "LOCAL_MEASUREMENT", "kpi:deliveries"))
    tiles.append(_tile("Acknowledged", str(counts.get("acknowledged", 0)), str(events),
                       "events acknowledged by the workflow", "LOCAL_MEASUREMENT", "kpi:acknowledged"))
    if m and isinstance(m.get("audit"), dict) and "valid" in m["audit"]:
        au = m["audit"]
        ok = bool(au["valid"])
        mark = status("ok" if ok else "bad", "valid" if ok else "INVALID")
        tiles.append(f'<div class="card kpi"><div class="num" data-src="kpi:audit">{mark}</div>'
                     f'<div class="lbl">Audit chain</div><div class="muted small">hash chain verified, '
                     f'{e(au.get("entries", "?"))} entries</div><div class="src">{class_chip("LOCAL_MEASUREMENT")}</div></div>')
    return f'<div class="grid g-kpi" role="group" aria-label="Headline numbers of the active replay">' \
           f'{"".join(tiles)}</div>'


def overview(tv: TimelineView | None) -> str:
    if tv is not None:
        r = tv.timeline.run
        active = (f'<p class="muted">Active replay: scenario <code>{e(r.scenario_id)}</code>, policy '
                  f'<code>{e(r.policy)}</code>, seed <code>{e(r.seed)}</code>. Numbers below are generated values of '
                  f'this run.</p>{_kpis(tv)}')
        if tv.run_manifest is None:
            active += f'<p class="muted small">Run manifest not shown: {e(tv.manifest_note)}.</p>'
    else:
        active = ('<p class="muted">No replay timeline is loaded, so there are no live headline numbers. Build the page '
                  'with <code>--timeline</code> (or run <code>start-demo.ps1</code>) to add them.</p>')
    steps = "".join(f'<li><span class="s">{e(s)}</span></li>' for s in
                    ("Detection", "Prioritise", "Schedule", "Deliver", "Workflow", "Acknowledge"))
    return ('<section class="block" id="overview" aria-labelledby="h-overview"><h2 id="h-overview">Executive overview</h2>'
            f'<p class="sub">{e(PURPOSE)}</p><ol class="strip" aria-label="Orbital Edge flow">{steps}</ol>'
            f'{active}<p class="muted small">{e(BOUNDARY)}</p>{scope()}</section>')


def scope() -> str:
    rows = [
        ("Space side", "Controlled simulation: scheduling, downlink and SLA results of a deterministic simulator.",
         ("CONTROLLED_ASSUMPTION", "MEASURED_SIMULATION_RESULT")),
        ("Ground side", "Local loopback measurement on one machine: signed webhooks, retry, breaker, redrive, "
                        "acknowledgment, audit.", ("LOCAL_MEASUREMENT",)),
        ("Public data", "NASA FIRMS records replayed as input in S10: public ground data, not spacecraft output.",
         ("PUBLIC_DATA_REPLAY",)),
        ("TAS / mission validation", "Not performed. No TAS or mission data was used; no mission performance is "
                                     "stated.", ("TAS_INPUT_REQUIRED",)),
    ]
    dl = "".join(f'<dt>{e(a)}</dt><dd>{e(b)}<div class="chips">{"".join(class_chip(c) for c in cs)}</div></dd>'
                 for a, b, cs in rows)
    return ('<aside class="scope" aria-labelledby="h-scope"><h3 id="h-scope">Evidence scope</h3>'
            '<p class="muted small">What the numbers on this page are, and are not. Each section repeats only a short '
            f'label.</p><dl>{dl}</dl><div class="muted small" data-src="disclaimer">{e(DISCLAIMER)}</div></aside>')


def flow() -> str:
    space = [
        ("Detection", "A detection result arrives (here synthetic hotspots or replayed NASA FIRMS records)."),
        ("Event Object", "Versioned v0.1.0 object with provenance, source-native confidence and an integrity hash."),
        ("Priority / SLA", "Priority level and SLA target from the rule set; priority is not confidence."),
        ("Scheduling / downlink", "A policy orders events over limited contact windows of a simulated link."),
    ]
    local = [
        ("Ground delivery", "Signed webhooks to loopback endpoints with retry, circuit breaker and redrive."),
        ("Workflow", "The receiving endpoint accepts the event: workflow entry."),
        ("Acknowledgment", "The workflow acknowledges the event."),
        ("Audit", "Every step is appended to a hash-chained audit log."),
    ]

    def lane(cls: str, title: str, basis: str, kind: str, items) -> str:
        li = "".join(f"<li><b>{e(a)}</b>{e(b)}</li>" for a, b in items)
        return (f'<div class="lane {cls}"><h3>{e(title)} <span class="chip chip-{kind}">basis: {e(basis)}</span></h3>'
                f'<ol>{li}</ol></div>')

    return ('<section class="block" id="flow" aria-labelledby="h-flow"><h2 id="h-flow">End-to-end flow</h2>'
            '<p class="sub">One event travels from detection to acknowledgment. The space side is simulated; the '
            'ground side is a real HTTP run on this machine. The two sides use separate clocks.</p>'
            '<div class="lanes">' + lane("sim", "Space side (simulated)", "simulated", "accent", space)
            + '<div class="bridge" aria-hidden="true">→</div>'
            + lane("local", "Ground side (local, wall clock)", "wall_clock", "warn", local) + '</div>'
            '<p class="note"><b>Ordering check only.</b> The one rule between the two sides is that the simulated '
            'downlink completes before the wall-clock ground delivery starts. The two time bases are never subtracted '
            'and never shown as one combined latency.</p></section>')
