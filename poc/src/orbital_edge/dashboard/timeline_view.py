"""Screens 2 (Event Queue) and 3 (Event Detail / Workflow) from ``e2e-timeline/1.0`` (Issue #5).

Values are shown exactly as the validated timeline carries them. Each value element has a
``data-src`` of the form ``tl:<event_id>:<dotted path>`` (detail) or ``queue:<event_id>:<column>``
(queue), so tests can resolve it against the source document.

Time-basis rule (owner decision D5 = A): the simulated space hop and the wall-clock ground hop
are rendered in separate panels (``data-basis="simulated"`` / ``data-basis="wall_clock"``), each
with an explicit basis label. Only durations that the timeline itself carries inside one section
are shown. The page never subtracts a simulated time from a wall-clock time; the one cross-basis
item shown is the result of the contract's ordering check, which ``validate_timeline`` enforces.
"""

from __future__ import annotations

import json
from html import escape

from orbital_edge.dashboard.adapter import TimelineView

NOT_IN_TIMELINE = "not in timeline"
CSS = """
.basis-row{display:grid;grid-template-columns:1fr 1fr;gap:12px}@media (max-width:820px){.basis-row{grid-template-columns:1fr}}
.panel{border:2px solid var(--line);border-radius:8px;padding:10px;margin:8px 0;overflow-x:auto}
.panel.sim{border-color:#4a6fa5}.panel.wall{border-color:#8a6d1f}
.panel>h4{margin:0 0 6px;font-size:14px}.basis{font-family:ui-monospace,monospace;font-size:12px}
.ni{color:var(--muted);font-style:italic}.order{border:1px dashed var(--line);border-radius:6px;padding:6px 10px}
"""


def _e(v) -> str:
    return escape(str(v), quote=True)


def fmt(v) -> str:
    """Display form of a timeline value: given as is; ``None`` means not applicable."""
    if v is None:
        return "—"
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, (dict, list)):
        return json.dumps(v, sort_keys=True)
    return str(v)


def _anchor(event_id: str) -> str:
    return f"ev-{event_id}"


def _dl(eid: str, prefix: str, obj, fields: list[str]) -> str:
    rows = "".join(f'<dt>{_e(f)}</dt><dd data-src="tl:{_e(eid)}:{_e(prefix + f)}">{_e(fmt(getattr(obj, f)))}</dd>'
                   for f in fields)
    return f"<dl>{rows}</dl>"


def _ni(what: str) -> str:
    return f'<p class=ni>{_e(what)}: {NOT_IN_TIMELINE}.</p>'


def _evidence(e, tv: TimelineView) -> str:
    g = e.ground
    ground = (f'<dd data-src="tl:{_e(e.event_id)}:ground.evidence">{_e(g.evidence)}</dd>' if g
              else f'<dd class=ni>no ground section</dd>')
    return (f'<div class=card><b>Evidence classification</b><dl>'
            f'<dt>space</dt><dd data-src="tl:{_e(e.event_id)}:space.evidence">{_e(e.space.evidence)}</dd>'
            f'<dt>ground</dt>{ground}'
            f'<dt>parameters</dt><dd>{_e(tv.timeline.evidence_labels.get("parameters", "—"))}</dd></dl></div>')


# ------------------------------------------------------------------ Screen 2

QUEUE_COLUMNS = ("event id", "priority", "space outcome (simulated)", "outcome", "ground attempts", "ack",
                 "evidence")


def _queue_row(e) -> str:
    g, eid = e.ground, e.event_id

    def td(col: str, value: str, inner: str | None = None) -> str:
        return f'<td data-src="queue:{_e(eid)}:{col}">{inner if inner is not None else _e(value)}</td>'

    attempts = str(sum(len(d.attempts) for d in g.deliveries)) if g else "—"
    ack = (f"{g.acknowledgments}" if g else "—")
    evidence = e.space.evidence + (" + " + g.evidence if g else "")
    return ("<tr>" + td("event_id", eid, f'<a href="#{_e(_anchor(eid))}"><code>{_e(eid)}</code></a>')
            + td("priority", f"{e.priority_level} {e.priority_label}") + td("space_outcome", e.space.simulator_status)
            + td("outcome", e.outcome) + td("ground_attempts", attempts) + td("acknowledgments", ack)
            + td("evidence", evidence) + "</tr>")


def event_queue(tv: TimelineView) -> str:
    t = tv.timeline
    run = t.run
    run_fields = [("scenario", run.scenario_id), ("seed", run.seed), ("policy", run.policy),
                  ("run fingerprint", run.run_fingerprint), ("epoch (simulated)", run.epoch),
                  ("ground run joined", fmt(run.ground_run))]
    run_dl = "".join(f'<dt>{_e(k)}</dt><dd data-src="timeline:run:{_e(k)}">{_e(v)}</dd>' for k, v in run_fields)
    counts = ", ".join(f"{k}: {v}" for k, v in sorted(t.counts.items()))
    head = "".join(f"<th>{_e(c)}</th>" for c in QUEUE_COLUMNS)
    body = "".join(_queue_row(e) for e in tv.events)
    return ('<h2 id="queue">Event Queue</h2><p><span class=badge>simulated</span><span class=badge>local loopback</span>'
            f'From <code>{_e(t.schema_version)}</code>. One row per event, ordered by priority level, then simulated SLA '
            'deadline, then event id (ordering only). "space outcome" is the simulator status (basis simulated); '
            '"outcome" is the joined timeline outcome; ground attempts and acknowledgments are wall-clock ground-hop '
            'counts as carried by the timeline. Select an event id for its detail.</p>'
            f'<div class=card><p class=muted data-src="timeline:disclaimer">{_e(t.disclaimer)}</p><dl>{run_dl}'
            f'<dt>counts (as given)</dt><dd data-src="timeline:counts">{_e(counts)}</dd></dl>'
            f'<table><tr>{head}</tr>{body}</table>' + _sources(tv) + '</div>')


def _sources(tv: TimelineView) -> str:
    items = "".join(f"<li><code>{_e(s.path)}</code> <span class=muted>sha256 {_e(s.sha256[:16])}…</span></li>"
                    for s in tv.sources)
    return f'<p class=muted>Source (validated e2e-timeline/1.0):</p><ul class=muted>{items}</ul>'


# ------------------------------------------------------------------ Screen 3

SPACE_FIELDS = ["simulator_status", "availability_time", "sla_deadline", "queue_entry_time", "transmission_start_time",
                "delivery_completion_time", "link_attempts", "partial_interruptions", "availability_to_delivery_s",
                "within_sla"]
GROUND_FIELDS_WORKFLOW = ["enqueued_at", "workflow_entry_time", "enqueue_to_workflow_s"]
GROUND_FIELDS_ACK = ["acknowledgment_time", "acknowledgments", "workflow_to_ack_s"]


def _space_panel(e) -> str:
    sp = e.space
    return ('<section class="panel sim" data-basis="simulated"><h4>Space lifecycle '
            f'<span class=basis>basis: <span data-src="tl:{_e(e.event_id)}:space.basis">{_e(sp.basis)}</span></span></h4>'
            '<p class=muted>Controlled simulation (CONTROLLED_ASSUMPTION parameters). Durations here are simulated − '
            'simulated only.</p>' + _dl(e.event_id, "space.", sp, SPACE_FIELDS) + '</section>')


def _delivery(eid: str, i: int, d) -> str:
    p = f"ground.deliveries[{i}]."
    head = _dl(eid, p, d, ["delivery_id", "recipient", "status", "created_at", "delivered_at"])
    rows = "".join("<tr>" + "".join(f'<td data-src="tl:{_e(eid)}:{_e(p)}attempts[{j}].{f}">{_e(fmt(getattr(a, f)))}</td>'
                                    for f in ("attempt_no", "started_at", "finished_at", "outcome", "http_status"))
                   + "</tr>" for j, a in enumerate(d.attempts))
    attempts = ('<table><tr><th>attempt</th><th>started_at</th><th>finished_at</th><th>outcome</th><th>HTTP</th></tr>'
                f'{rows}</table>' if d.attempts else '<p class=muted>no attempts recorded</p>')
    breaker = ('<h5>Breaker</h5>' + _dl(eid, p, d, ["breaker_deferrals", "half_open_probes"])
               + '<p class=ni>Breaker state and endpoint key: ' + NOT_IN_TIMELINE + '.</p>')
    if d.redrives:
        rr = "".join("<tr>" + "".join(f'<td data-src="tl:{_e(eid)}:{_e(p)}redrives[{j}].{f}">{_e(fmt(getattr(r, f)))}</td>'
                                      for f in ("redrive_id", "requested_at", "detail")) + "</tr>"
                     for j, r in enumerate(d.redrives))
        redrive = f'<h5>Redrive</h5><table><tr><th>redrive_id</th><th>requested_at</th><th>detail</th></tr>{rr}</table>'
    else:
        redrive = '<h5>Redrive</h5><p class=muted>no redrive recorded</p>'
    return (f'<div class=card><b>Delivery {i + 1}</b>{head}<h5>Ground delivery attempts</h5>{attempts}'
            f'{breaker}{redrive}</div>')


def _ground_panel(e) -> str:
    g, eid = e.ground, e.event_id
    if g is None:
        why = ("the event was not downlinked in the simulation" if e.outcome == "not_downlinked"
               else "the ground hop has not run for this event")
        return ('<section class="panel wall" data-basis="wall_clock"><h4>Ground hop '
                '<span class=basis>basis: wall_clock</span></h4>'
                f'<p class=ni>No ground section: {_e(why)}. Ground delivery, breaker, redrive, workflow, ack and '
                f'audit: {NOT_IN_TIMELINE}.</p></section>')
    deliveries = "".join(_delivery(eid, i, d) for i, d in enumerate(g.deliveries)) or \
        '<p class=muted>no delivery rows</p>'
    audit = (f'<h5>Audit</h5><dl><dt>audit_seqs</dt><dd data-src="tl:{_e(eid)}:ground.audit_seqs">'
             f'{_e(fmt(g.audit_seqs))}</dd></dl>'
             '<p class=ni>Audit entry contents and chain hashes: ' + NOT_IN_TIMELINE
             + ' (verify the sequence numbers with <code>verify_audit()</code> on the delivery store).</p>')
    return ('<section class="panel wall" data-basis="wall_clock"><h4>Ground hop '
            f'<span class=basis>basis: <span data-src="tl:{_e(eid)}:ground.basis">{_e(g.basis)}</span></span></h4>'
            '<p class=muted>Local loopback webhook run (LOCAL_MEASUREMENT). Durations here are wall clock − wall clock '
            'only.</p>' + deliveries
            + '<h5>Workflow</h5>' + _dl(eid, "ground.", g, GROUND_FIELDS_WORKFLOW)
            + '<h5>Ack</h5>' + _dl(eid, "ground.", g, GROUND_FIELDS_ACK) + audit + '</section>')


def _ordering(e) -> str:
    if e.ground is None:
        result = "not applicable (no ground section)"
    else:
        result = "holds (enforced by validate_timeline)"
    return ('<p class=order><b>Cross-basis ordering check</b> (the only cross-basis rule; no duration is derived): '
            'simulated downlink completion ≤ wall-clock ground enqueue — '
            f'<span data-src="tl:{_e(e.event_id)}:ordering">{_e(result)}</span></p>')


def _event_detail(e, tv: TimelineView) -> str:
    eid, pv = e.event_id, e.provenance
    detection = ('<div class=card><b>Detection</b>'
                 + _dl(eid, "provenance.", pv, ["data_origin", "provider", "dataset", "record_key", "core_sha256",
                                                "event_schema_version"])
                 + _ni("Detection payload (event type, observation time, location, source confidence)") + '</div>')
    priority = ('<div class=card><b>Priority</b>'
                + _dl(eid, "", e, ["priority_level", "priority_label", "sla_class", "sla_target_s"])
                + _dl(eid, "provenance.", pv, ["priority_policy"])
                + _ni("Priority reasons and effective (aged) level") + '</div>')
    return (f'<article class=card id="{_e(_anchor(eid))}"><h3><code>{_e(eid)}</code> '
            f'<span class=badge data-src="tl:{_e(eid)}:outcome">{_e(e.outcome)}</span></h3>'
            f'<p><a href="#queue">back to Event Queue</a></p>{detection}{priority}'
            f'<div class=basis-row>{_space_panel(e)}{_ground_panel(e)}</div>{_ordering(e)}{_evidence(e, tv)}</article>')


def event_detail(tv: TimelineView) -> str:
    return ('<h2 id="detail">Event Detail / Workflow</h2><p><span class=badge>simulated</span>'
            '<span class=badge>local loopback</span>Per event: detection provenance, priority, the simulated space '
            'lifecycle and the wall-clock ground hop in separate panels, the ordering check and the evidence class. '
            'Items the timeline does not carry are marked "' + NOT_IN_TIMELINE + '".</p>'
            + "".join(_event_detail(e, tv) for e in tv.events))
