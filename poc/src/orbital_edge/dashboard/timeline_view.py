"""Event Queue and Event Detail / Lifecycle from ``e2e-timeline/1.0`` (Issues #5 and #51; presentation only).

Values are shown exactly as the validated timeline carries them. Value elements have a ``data-src``:
``tl:<event_id>:<dotted path>`` (technical detail, equal to the source field), ``queue:<event_id>:<column>``
(queue) and ``lc:<event_id>:<step>`` (lifecycle state words, derived by the rules in this module from the
source fields named in each rule). The reader sees the queue and one lifecycle at a time (CSS ``:target``,
no script); the full technical detail of every event stays in the page inside a collapsed block.

Time-basis rule (owner decision D5 = A): the simulated space hop and the wall-clock ground hop are rendered
in separate lanes and panels (``data-basis="simulated"`` / ``data-basis="wall_clock"``), each with an explicit
basis label. Only durations that the timeline itself carries inside one section are shown. The page never
subtracts a simulated time from a wall-clock time; the one cross-basis item shown is the result of the
contract's ordering check, which ``validate_timeline`` enforces.
"""

from __future__ import annotations

import json

from orbital_edge.dashboard.adapter import TimelineView
from orbital_edge.dashboard.components import chip, class_chip, e, status

NOT_IN_TIMELINE = "not in timeline"
DASH = "—"


def fmt(v) -> str:
    """Display form of a timeline value: given as is; ``None`` means not applicable."""
    if v is None:
        return DASH
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, (dict, list)):
        return json.dumps(v, sort_keys=True)
    return str(v)


def _anchor(event_id: str) -> str:
    return f"ev-{event_id}"


def _dl(eid: str, prefix: str, obj, fields: list[str]) -> str:
    rows = "".join(f'<dt>{e(f)}</dt><dd data-src="tl:{e(eid)}:{e(prefix + f)}">{e(fmt(getattr(obj, f)))}</dd>'
                   for f in fields)
    return f'<dl class="kv">{rows}</dl>'


def _ni(what: str) -> str:
    return f'<p class="ni">{e(what)}: {NOT_IN_TIMELINE}.</p>'


# ------------------------------------------------------------------ states derived from timeline fields

_GROUND_WORD = {"delivered": ("ok", "delivered"), "failed": ("bad", "failed"), "dead_letter": ("bad", "dead letter"),
                "pending": ("open", "pending"), "in_flight": ("open", "in flight")}


def space_label(simulator_status: str) -> tuple[str, str]:
    """Rule: simulator status ``delivered`` is shown as ``downlinked``; any other status is shown as given."""
    if simulator_status == "delivered":
        return "ok", "downlinked"
    return "bad", simulator_status.replace("_", " ")


def ground_state(ev) -> tuple[str, str]:
    """From ``ground.deliveries[].status`` (and ``redrives``): one status when equal, else counts."""
    g = ev.ground
    if g is None or not g.deliveries:
        return "open", DASH
    statuses = [d.status for d in g.deliveries]
    redriven = " (redriven)" if any(d.redrives for d in g.deliveries) else ""
    uniq = sorted(set(statuses))
    if len(uniq) == 1:
        kind, word = _GROUND_WORD[uniq[0]]
        return kind, word + redriven
    return "warn", ", ".join(f"{statuses.count(s)} {_GROUND_WORD[s][1]}" for s in uniq) + redriven


def workflow_state(ev) -> tuple[str, str]:
    """From ``ground.workflow_entry_time`` (entered), else the timeline ``outcome`` (failed / dead_letter)."""
    g = ev.ground
    if g is None:
        return "open", DASH
    if g.workflow_entry_time:
        return "ok", "entered"
    if ev.outcome in ("failed", "dead_letter"):
        return "bad", "not entered"
    return "open", "pending"


def ack_state(ev) -> tuple[str, str]:
    """From ``ground.acknowledgment_time`` / ``ground.workflow_entry_time``."""
    g = ev.ground
    if g is None:
        return "open", DASH
    if g.acknowledgment_time:
        return "ok", "acknowledged"
    if g.workflow_entry_time:
        return "open", "awaiting ack"
    return "open", DASH


# ------------------------------------------------------------------ Event Queue

QUEUE_COLUMNS = (("event_id", "Event ID"), ("priority", "Priority"), ("space_outcome", "Space outcome"),
                 ("ground_delivery", "Ground delivery"), ("workflow", "Workflow"), ("ack", "Ack"))


def _state_cell(eid: str, col: str, kind: str, word: str) -> str:
    if word == DASH:
        return f'<td data-src="queue:{e(eid)}:{col}">{DASH}</td>'
    return f'<td>{status(kind, word, src=f"queue:{eid}:{col}")}</td>'


def _queue_row(ev) -> str:
    eid = ev.event_id
    sk, sw = space_label(ev.space.simulator_status)
    gk, gw = ground_state(ev)
    wk, ww = workflow_state(ev)
    ak, aw = ack_state(ev)
    return ("<tr>"
            f'<td data-src="queue:{e(eid)}:event_id"><a href="#{e(_anchor(eid))}"><code>{e(eid)}</code></a></td>'
            f'<td data-src="queue:{e(eid)}:priority">{e(ev.priority_level)} {e(ev.priority_label)}</td>'
            + _state_cell(eid, "space_outcome", sk, sw) + _state_cell(eid, "ground_delivery", gk, gw)
            + _state_cell(eid, "workflow", wk, ww) + _state_cell(eid, "ack", ak, aw) + "</tr>")


def event_queue(tv: TimelineView) -> str:
    t = tv.timeline
    chips = "".join(chip(f"{k}: {v}") for k, v in sorted(t.counts.items()))
    head = "".join(f'<th scope="col">{e(label)}</th>' for _, label in QUEUE_COLUMNS)
    body = "".join(_queue_row(ev) for ev in tv.events)
    return ('<section class="block" id="queue" aria-labelledby="h-queue"><h2 id="h-queue">Event Queue</h2>'
            '<p class="sub">One row per event, ordered by priority level, then simulated SLA deadline, then event id '
            '(ordering only). Space outcome is the simulator result; ground delivery, workflow and acknowledgment come '
            'from the local loopback run. Select an event id to open its lifecycle below. The queue is read-only.</p>'
            f'<div class="qhead"><span class="muted small">Counts as given by the timeline:</span>{chips}'
            f'{class_chip("MEASURED_SIMULATION_RESULT")}{class_chip("LOCAL_MEASUREMENT")}</div>'
            '<div class="tablewrap tall"><table class="tl"><caption class="muted small">Events of the active replay, '
            f'{len(tv.events)} rows</caption><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table></div></section>')


# ------------------------------------------------------------------ Event Detail / Lifecycle


def ts(value: str | None, missing: str) -> str:
    """A timestamp exactly as given, in monospace on its own line (or the given placeholder)."""
    return f'<span class="mono ts">{e(value)}</span>' if value and value != DASH else e(missing)


def _step(eid: str, key: str, name: str, kind: str, word: str, note: str) -> str:
    cls = kind if kind in ("ok", "bad", "warn") else ""
    word = "not reached" if word == DASH else word      # a bare dash tells a screen reader nothing
    return (f'<li class="step {cls}"><div class="nm">{e(name)}</div>'
            f'<div class="nm">{status(kind, word, src=f"lc:{eid}:{key}")}</div><div class="nt">{note}</div></li>')


def lifecycle(ev) -> str:
    """Seven steps in two lanes. Rules (source fields in brackets): Detection and Prioritised always hold for an
    event in the timeline; Queued [space.queue_entry_time]; Downlinked [space.simulator_status,
    space.delivery_completion_time]; Ground delivery [ground.deliveries[].status]; Workflow
    [ground.workflow_entry_time]; Acknowledged [ground.acknowledgment_time]."""
    eid, sp, g = ev.event_id, ev.space, ev.ground
    sk, sw = space_label(sp.simulator_status)
    gk, gw = ground_state(ev)
    wk, ww = workflow_state(ev)
    ak, aw = ack_state(ev)
    ground_note = "no ground section"
    if g:
        attempts = sum(len(d.attempts) for d in g.deliveries)
        defer = sum(d.breaker_deferrals for d in g.deliveries)
        redr = sum(len(d.redrives) for d in g.deliveries)
        n = len(g.deliveries)
        ground_note = (f"{n} {'delivery' if n == 1 else 'deliveries'} · attempts {attempts} · breaker deferrals {defer}"
                       f" · redrives {redr}<br>enqueued {ts(g.enqueued_at, DASH)}")
    sla = f" · within SLA: {e(fmt(sp.within_sla))}" if sp.within_sla is not None else ""
    wf_time = (g.workflow_entry_time if g else None) or DASH
    ack_time = (g.acknowledgment_time if g else None) or DASH
    space = (
        _step(eid, "detection", "Detection", "ok", "recorded", e(ev.provenance.data_origin))
        + _step(eid, "prioritised", "Prioritised", "ok", f"level {ev.priority_level}",
                f"{e(ev.priority_label)} · SLA {e(ev.sla_target_s)} s")
        + _step(eid, "queued", "Queued", "ok" if sp.queue_entry_time else "open",
                "queued" if sp.queue_entry_time else DASH, ts(sp.queue_entry_time, "not queued"))
        + _step(eid, "downlinked", "Downlinked", sk, sw, ts(sp.delivery_completion_time, "no downlink") + sla))
    ground = (_step(eid, "ground", "Ground delivery", gk, gw, ground_note)
              + _step(eid, "workflow", "Workflow", wk, ww, ts(wf_time, DASH))
              + _step(eid, "acknowledged", "Acknowledged", ak, aw, ts(ack_time, DASH)))
    return ('<div class="lifewrap">'
            '<div class="laneblock sim"><span class="lane-tag">Space side · simulated</span>'
            f'<ol class="lifecycle" aria-label="Space lifecycle">{space}</ol></div>'
            '<div class="laneblock local"><span class="lane-tag">Ground side · wall clock</span>'
            f'<ol class="lifecycle" aria-label="Ground lifecycle">{ground}</ol></div></div>')


SPACE_FIELDS = ["simulator_status", "availability_time", "sla_deadline", "queue_entry_time", "transmission_start_time",
                "delivery_completion_time", "link_attempts", "partial_interruptions", "availability_to_delivery_s",
                "within_sla"]
GROUND_FIELDS_WORKFLOW = ["enqueued_at", "workflow_entry_time", "enqueue_to_workflow_s"]
GROUND_FIELDS_ACK = ["acknowledgment_time", "acknowledgments", "workflow_to_ack_s"]


def _space_panel(ev) -> str:
    sp = ev.space
    return ('<section class="panel sim" data-basis="simulated"><h4>Space lifecycle '
            f'<span class="basis">basis: <span data-src="tl:{e(ev.event_id)}:space.basis">{e(sp.basis)}</span></span></h4>'
            '<p class="muted small">Controlled simulation (CONTROLLED_ASSUMPTION parameters). Durations here are '
            'simulated − simulated only.</p>' + _dl(ev.event_id, "space.", sp, SPACE_FIELDS) + "</section>")


def _delivery(eid: str, i: int, d) -> str:
    p = f"ground.deliveries[{i}]."
    head = _dl(eid, p, d, ["delivery_id", "recipient", "status", "created_at", "delivered_at"])
    rows = "".join("<tr>" + "".join(f'<td data-src="tl:{e(eid)}:{e(p)}attempts[{j}].{f}">{e(fmt(getattr(a, f)))}</td>'
                                    for f in ("attempt_no", "started_at", "finished_at", "outcome", "http_status"))
                   + "</tr>" for j, a in enumerate(d.attempts))
    attempts = ('<div class="tablewrap"><table class="tl"><thead><tr><th scope="col">attempt</th><th scope="col">started_at'
                '</th><th scope="col">finished_at</th><th scope="col">outcome</th><th scope="col">HTTP</th></tr></thead>'
                f'<tbody>{rows}</tbody></table></div>' if d.attempts else '<p class="muted">no attempts recorded</p>')
    breaker = ("<h4>Breaker</h4>" + _dl(eid, p, d, ["breaker_deferrals", "half_open_probes"])
               + '<p class="ni">Breaker state and endpoint key: ' + NOT_IN_TIMELINE + ".</p>")
    if d.redrives:
        rr = "".join("<tr>" + "".join(f'<td data-src="tl:{e(eid)}:{e(p)}redrives[{j}].{f}">{e(fmt(getattr(r, f)))}</td>'
                                      for f in ("redrive_id", "requested_at", "detail")) + "</tr>"
                     for j, r in enumerate(d.redrives))
        redrive = ('<h4>Redrive</h4><div class="tablewrap"><table class="tl"><thead><tr><th scope="col">redrive_id</th>'
                   '<th scope="col">requested_at</th><th scope="col">detail</th></tr></thead>'
                   f'<tbody>{rr}</tbody></table></div>')
    else:
        redrive = '<h4>Redrive</h4><p class="muted">no redrive recorded</p>'
    return (f'<div class="card flat"><b>Delivery {i + 1}</b>{head}<h4>Ground delivery attempts</h4>{attempts}'
            f"{breaker}{redrive}</div>")


def _ground_panel(ev) -> str:
    g, eid = ev.ground, ev.event_id
    if g is None:
        why = ("the event was not downlinked in the simulation" if ev.outcome == "not_downlinked"
               else "the ground hop has not run for this event")
        return ('<section class="panel wall" data-basis="wall_clock"><h4>Ground hop '
                '<span class="basis">basis: wall_clock</span></h4>'
                f'<p class="ni">No ground section: {e(why)}. Ground delivery, breaker, redrive, workflow, ack and '
                f"audit: {NOT_IN_TIMELINE}.</p></section>")
    deliveries = "".join(_delivery(eid, i, d) for i, d in enumerate(g.deliveries)) or \
        '<p class="muted">no delivery rows</p>'
    audit = (f'<h4>Audit</h4><dl class="kv"><dt>audit_seqs</dt><dd data-src="tl:{e(eid)}:ground.audit_seqs">'
             f"{e(fmt(g.audit_seqs))}</dd></dl>"
             '<p class="ni">Audit entry contents and chain hashes: ' + NOT_IN_TIMELINE
             + " (verify the sequence numbers with <code>verify_audit()</code> on the delivery store).</p>")
    return ('<section class="panel wall" data-basis="wall_clock"><h4>Ground hop '
            f'<span class="basis">basis: <span data-src="tl:{e(eid)}:ground.basis">{e(g.basis)}</span></span></h4>'
            '<p class="muted small">Local loopback webhook run (LOCAL_MEASUREMENT). Durations here are wall clock '
            '− wall clock only.</p>' + deliveries
            + "<h4>Workflow</h4>" + _dl(eid, "ground.", g, GROUND_FIELDS_WORKFLOW)
            + "<h4>Ack</h4>" + _dl(eid, "ground.", g, GROUND_FIELDS_ACK) + audit + "</section>")


def _ordering(ev) -> str:
    result = ("not applicable (no ground section)" if ev.ground is None
              else "holds (enforced by validate_timeline)")
    return ('<p class="order"><b>Cross-basis ordering check</b> (the only cross-basis rule; no duration is derived): '
            'simulated downlink completion ≤ wall-clock ground enqueue — '
            f'<span data-src="tl:{e(ev.event_id)}:ordering">{e(result)}</span></p>')


def _evidence(ev, tv: TimelineView) -> str:
    g, eid = ev.ground, ev.event_id
    ground = (f'<dd data-src="tl:{e(eid)}:ground.evidence">{e(g.evidence)}</dd>' if g
              else '<dd class="ni">no ground section</dd>')
    param = tv.timeline.evidence_labels.get("parameters", DASH)
    return ('<div class="card flat"><b>Evidence classification</b><dl class="kv">'
            f'<dt>space</dt><dd data-src="tl:{e(eid)}:space.evidence">{e(ev.space.evidence)}</dd>'
            f'<dt>ground</dt>{ground}<dt>parameters</dt><dd>{e(param)}</dd></dl></div>')


def _event_detail(ev, tv: TimelineView) -> str:
    eid, pv = ev.event_id, ev.provenance
    anchor = e(_anchor(eid))
    detection = ('<div class="card flat"><b>Detection</b>'
                 + _dl(eid, "provenance.", pv, ["data_origin", "provider", "dataset", "record_key", "core_sha256",
                                                "event_schema_version"])
                 + _ni("Detection payload (event type, observation time, location, source confidence)") + "</div>")
    priority = ('<div class="card flat"><b>Priority</b>'
                + _dl(eid, "", ev, ["priority_level", "priority_label", "sla_class", "sla_target_s"])
                + _dl(eid, "provenance.", pv, ["priority_policy"])
                + _ni("Priority reasons and effective (aged) level") + "</div>")
    tech = ('<details class="tech"><summary>Technical details: provenance, priority rules, timestamps, attempts</summary>'
            f'{detection}{priority}<div class="basis-row">{_space_panel(ev)}{_ground_panel(ev)}</div></details>')
    prio = chip("priority " + str(ev.priority_level) + " " + ev.priority_label)
    return (f'<article class="card ev" id="{anchor}" aria-labelledby="h-{anchor}">'
            f'<h3 id="h-{anchor}"><code>{e(eid)}</code> '
            f'<span class="chip chip-accent" data-src="tl:{e(eid)}:outcome">{e(ev.outcome)}</span>{prio}</h3>'
            '<p class="small"><a href="#queue">← back to Event Queue</a></p>'
            f"{lifecycle(ev)}{_ordering(ev)}{_evidence(ev, tv)}{tech}</article>")


def event_detail(tv: TimelineView) -> str:
    return ('<section class="block" id="detail" aria-labelledby="h-detail"><h2 id="h-detail">Event Detail / Lifecycle</h2>'
            '<p class="sub">One event from detection to acknowledgment. The space lifecycle is simulated; the ground '
            'lifecycle is the wall-clock loopback run; they are shown in separate lanes and never combined. '
            'Words such as “downlinked” or “entered” are derived from the timeline fields named in '
            'the technical block; items the timeline does not carry are marked “' + NOT_IN_TIMELINE + '”.</p>'
            '<p class="hint">Select an event id in the Event Queue; the first event is shown until you do.</p>'
            f'<div class="detail-list">{"".join(_event_detail(ev, tv) for ev in tv.events)}</div></section>')
