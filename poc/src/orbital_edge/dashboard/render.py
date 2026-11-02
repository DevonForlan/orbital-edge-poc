"""Render the dashboard as one self-contained, offline, read-only HTML file (Issues #5 and #51).

Story first, evidence second: Executive overview, End-to-end flow, Scenario results, Policy comparison,
Trade-offs and limitations, Event queue, Event detail / lifecycle, Technical evidence. The page is a
presentation of generated artefacts: no external resource (no CDN, font, image or network call), inline CSS
only, no script. Value elements carry ``data-src`` naming the generated artefact field they show, so tests can
check the displayed values against the sources. Dark navy by default, light for ``prefers-color-scheme: light``.
"""

from __future__ import annotations

from orbital_edge.dashboard import evidence, scenarios, story, timeline_view
from orbital_edge.dashboard.adapter import RunView, SweepView, TimelineView
from orbital_edge.dashboard.components import chip, e
from orbital_edge.dashboard.story import DISCLAIMER  # noqa: F401  (re-exported: the page's evidence-scope statement)
from orbital_edge.dashboard.style import CSS

TITLE = "Orbital Edge — post-detection orchestration demo"


def _pending() -> str:
    return ('<section class="block" id="pending" aria-labelledby="h-pending"><h2 id="h-pending">Event Queue and Event '
            'Detail</h2><p class="sub">These views read the <code>e2e-timeline/1.0</code> export: the simulated space hop '
            'and the wall-clock ground hop in separate lanes, never on one duration axis. No timeline is loaded; run '
            '<code>start-demo.ps1</code> or build the page with <code>--timeline</code> to add them.</p></section>')


def render(runs: list[RunView], sweep: SweepView | None, *, generated_from: str,
           timeline: TimelineView | None = None) -> str:
    events_nav = ('<a href="#queue">Events</a>' if timeline is not None else '<a href="#pending">Events</a>')
    nav = ('<nav class="topnav" aria-label="Sections"><div class="wrap"><span class="brand">Orbital Edge</span>'
           '<a href="#overview">Overview</a><a href="#flow">Flow</a><a href="#scenarios">Scenarios</a>'
           '<a href="#policies">Policies</a><a href="#tradeoffs">Trade-offs</a>'
           f'{events_nav}<a href="#evidence">Evidence</a></div></nav>')
    css = CSS
    if timeline is not None:
        events = timeline_view.event_queue(timeline) + timeline_view.event_detail(timeline)
    else:
        events = _pending()
    hero = ('<header class="hero"><div class="eyebrow">Orbital Edge · proof of concept</div>'
            '<h1>Post-detection orchestration for time-sensitive events</h1>'
            '<p class="lede">What happens to a detection after it exists: prioritise it, schedule it over a '
            'constrained link, deliver it to a workflow, and prove what happened.</p>'
            f'<p>{chip("Space side: simulated", "accent")}{chip("Ground side: local loopback", "warn")}'
            f'{chip("Not a mission, flight or TAS result", "bad")}</p></header>')
    body = (story.overview(timeline) + story.flow() + scenarios.scenario_section(runs) + scenarios.policy_section(runs)
            + scenarios.tradeoff_section(runs, sweep) + events + evidence.evidence_section(runs, sweep, timeline))
    footer = (f'<footer><p>Read-only and offline. Generated from {e(generated_from)}. Values are generated artefacts; the '
              'page only arranges them (bars and markers are drawn from the displayed values; nothing is re-estimated). '
              'Orbital Edge is an independent personal proof of concept at the concept / pre-validation stage.</p></footer>')
    return ("<!doctype html><html lang=en><head><meta charset=utf-8>"
            '<meta name=viewport content="width=device-width,initial-scale=1">'
            f"<title>{e(TITLE)}</title><style>{css}</style></head><body>"
            f'<a class="skip" href="#main">Skip to content</a>{nav}'
            f'<main id="main" class="wrap">{hero}{body}{footer}</main></body></html>\n')
