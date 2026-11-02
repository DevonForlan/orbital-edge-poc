"""Small HTML building blocks shared by the dashboard sections (presentation only).

Nothing here changes a value. ``num`` only reads the already formatted text of a generated value so that a
bar can be drawn; the text shown next to every bar is always the generated value itself.
"""

from __future__ import annotations

from html import escape

POLICY_ORDER = ("fifo", "priority_only", "orbital_edge", "edf")
POLICY_NAMES = {"fifo": "FIFO", "priority_only": "Priority-only", "orbital_edge": "Orbital Edge",
                "edf": "EDF (reference)"}
POLICY_DEFS = {
    "fifo": "arrival order only",
    "priority_only": "strict priority level, then arrival",
    "orbital_edge": "v0.1: priority with aging, SLA-feasibility and deadline ordering",
    "edf": "earliest deadline first (ablation reference)",
}
EVIDENCE_CLASSES = {
    "CONTROLLED_ASSUMPTION": "A parameter we chose (loads, capacities, windows, SLA targets, tolerances). Not a real satellite value.",
    "MEASURED_SIMULATION_RESULT": "A number produced by the deterministic simulator under controlled assumptions. Not mission performance.",
    "LOCAL_MEASUREMENT": "Measured on one local machine over loopback HTTP. Not network or mission latency.",
    "PUBLIC_DATA_REPLAY": "Real public records (NASA FIRMS) replayed as input. Ground source data, not spacecraft output.",
    "TAS_INPUT_REQUIRED": "Cannot be settled without input from Thales Alenia Space or another mission partner. None obtained.",
}
HIGHER_IS_BETTER = frozenset({"Delivered events", "Overall SLA met rate", "Critical SLA met rate",
                              "Webhook success rate", "Lifecycle completeness", "Provenance completeness"})
LOWER_IS_BETTER = frozenset({"Lowest level never transmitted", "Max backlog (events)", "Critical p95 queue wait (s)"})


def e(v) -> str:
    return escape(str(v), quote=True)


def num(text) -> float | None:
    """The number inside a formatted generated value, or ``None`` (``n/a``, ``yes``, ...)."""
    try:
        return float(str(text).replace(",", ""))
    except ValueError:
        return None


def chip(text: str, kind: str = "") -> str:
    return f'<span class="chip{(" chip-" + kind) if kind else ""}">{e(text)}</span>'


def class_chip(cls: str) -> str:
    kind = {"CONTROLLED_ASSUMPTION": "warn", "MEASURED_SIMULATION_RESULT": "accent", "LOCAL_MEASUREMENT": "warn",
            "PUBLIC_DATA_REPLAY": "accent", "TAS_INPUT_REQUIRED": "bad"}.get(cls, "")
    return f'<span class="chip chip-class{(" chip-" + kind) if kind else ""}" title="{e(EVIDENCE_CLASSES.get(cls, ""))}">{e(cls)}</span>'


def status(kind: str, text: str, symbol: str | None = None, *, src: str | None = None) -> str:
    """A status marker: a symbol, a word and a colour. Colour is never the only carrier of meaning."""
    sym = symbol or {"ok": "✓", "bad": "✗", "open": "○", "warn": "!"}[kind]
    attr = f' data-src="{e(src)}"' if src else ""
    return f'<span class="st {kind}"><i aria-hidden="true">{sym}</i><span{attr}>{e(text)}</span></span>'


def bar_chart(title: str, question: str, rows: list[tuple[str, str]], *, scale: float, key: str,
              scale_note: str, mark_best: str | None = None) -> str:
    """One horizontal bar list. ``rows`` = (policy, generated value text). Bars start at zero; ``scale`` is the
    value that fills the track. ``mark_best`` is ``"high"`` / ``"low"`` / ``None``."""
    vals = {p: num(t) for p, t in rows}
    present = [v for v in vals.values() if v is not None]
    best = None
    if mark_best and len(set(present)) > 1:
        best = max(present) if mark_best == "high" else min(present)
    items = []
    for p, text in rows:
        v = vals[p]
        width = 0.0 if v is None or scale <= 0 else max(0.0, min(100.0, 100.0 * v / scale))
        fill = f'<span class="bar-fill p-{e(p)}" style="width:{width:.1f}%"></span>' if v is not None else ""
        tag = ' <span class="best">▲ best</span>' if best is not None and v == best else ""
        items.append(
            f'<li class="bar-row{" is-oe" if p == "orbital_edge" else ""}"><span class="bar-label">{e(POLICY_NAMES.get(p, p))}{tag}'
            f'</span><span class="bar-track" aria-hidden="true">{fill}</span>'
            f'<span class="bar-value" data-src="chart:{e(key)}:{e(p)}">{e(text)}</span></li>')
    return (f'<figure class="chart"><figcaption>{e(title)}</figcaption><p class="q">{e(question)}</p>'
            f'<ul class="bars">{"".join(items)}</ul><p class="scale">{e(scale_note)}</p></figure>')
