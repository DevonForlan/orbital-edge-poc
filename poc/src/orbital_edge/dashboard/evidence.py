"""Technical Evidence section (presentation only): run ids, seeds, fingerprints, sha256, schema versions, sources,
evidence classes and the Phase 5 sweep matrix. Nothing is removed from the earlier dashboard; it is moved below the
story and collapsed where it is long. Values are shown exactly as the generated artefacts carry them.
"""

from __future__ import annotations

from orbital_edge.dashboard.adapter import COMPARATORS, SWEEP_METRICS, RunView, SweepView, TimelineView
from orbital_edge.dashboard.components import EVIDENCE_CLASSES, POLICY_NAMES, class_chip, e
from orbital_edge.dashboard.timeline_view import fmt
from orbital_edge.experiments.report import _fmt


def _sources(sources) -> str:
    items = "".join(f'<li><code>{e(s.path)}</code><br><span class="muted small hash">sha256 {e(s.sha256)}</span></li>'
                    for s in sources)
    return f'<ul class="muted" style="margin:6px 0 0;padding-left:18px">{items}</ul>'


def _classes() -> str:
    rows = "".join(f'<tr><td>{class_chip(k)}</td><td class="tl" style="text-align:left">{e(v)}</td></tr>'
                   for k, v in EVIDENCE_CLASSES.items())
    return ('<div class="tablewrap"><table class="tl"><caption class="muted small">Every number in the repository carries '
            'one of these labels (<code>validation/CLAIMS_REGISTER.md</code>)</caption><thead><tr><th scope="col">Class</th>'
            f'<th scope="col">Meaning</th></tr></thead><tbody>{rows}</tbody></table></div>')


def _active_replay(tv: TimelineView) -> str:
    t = tv.timeline
    run = t.run
    schema = sorted({ev.provenance.event_schema_version for ev in tv.events})
    fields = [("scenario", run.scenario_id), ("seed", run.seed), ("policy", run.policy),
              ("run fingerprint", run.run_fingerprint), ("epoch (simulated)", run.epoch),
              ("ground run joined", fmt(run.ground_run))]
    dl = "".join(f'<dt>{e(k)}</dt><dd class="hash" data-src="timeline:run:{e(k)}">{e(v)}</dd>' for k, v in fields)
    m = tv.run_manifest
    mdl = ""
    if m:
        recv = m.get("receiver") or {}
        mf = [("run id", m.get("run_id")), ("generated (wall clock)", m.get("generated_at")),
              ("code version", m.get("package_version")), ("receiver", recv.get("mode")),
              ("receiver accepted / duplicates", f'{recv.get("accepted")} / {recv.get("duplicates")}'),
              ("failure injection", fmt(m.get("failure_injection") or "none")), ("recover", fmt(m.get("recover"))),
              ("retry", fmt(m.get("retry"))), ("breaker", fmt(m.get("breaker"))),
              ("space section sha256", m.get("space_section_sha256"))]
        mdl = '<h4>Run manifest (e2e-run-manifest/1.0)</h4><dl class="kv">' + "".join(
            f'<dt>{e(k)}</dt><dd class="hash">{e(v)}</dd>' for k, v in mf) + "</dl>"
        outs = "".join(f'<li><code>{e(k)}</code> <span class="muted small hash">sha256 {e(v)}</span></li>'
                       for k, v in (m.get("outputs") or {}).items())
        mdl += f'<p class="muted small">Output files recorded by the manifest:</p><ul class="muted">{outs}</ul>'
    return ('<div class="card"><h3>Active replay</h3>'
            f'<p class="muted small" data-src="timeline:disclaimer">{e(t.disclaimer)}</p><dl class="kv">{dl}'
            f'<dt>counts (as given)</dt><dd data-src="timeline:counts">'
            f'{e(", ".join(f"{k}: {v}" for k, v in sorted(t.counts.items())))}</dd>'
            f'<dt>schemas</dt><dd>{e(t.schema_version)}; Event Object {e(", ".join(schema))}</dd></dl>{mdl}'
            f'<p class="muted small">Source files:</p>{_sources(tv.sources)}</div>')


def _run_card(r: RunView) -> str:
    m = r.manifest
    rid = m["run_id"]
    fields = [("Scenario", m["scenario_id"]), ("Title", m.get("title", "")), ("Run", rid), ("Seed", m.get("seed")),
              ("Epoch (simulated)", m.get("epoch")), ("Baseline level", m.get("baseline_level")),
              ("Parameter origin", m.get("parameter_origin")),
              ("Input fingerprint", str(m.get("input_fingerprint_sha256", ""))),
              ("Events accepted / rejected", f'{m.get("events_accepted")} / {m.get("events_rejected")}'),
              ("Data origins", m.get("data_origins")),
              ("SLA feasibility (contact plan)", m.get("sla_feasibility_by_contact_plan")),
              ("Policies", ", ".join(r.policies))]
    dl = "".join(f'<dt>{e(k)}</dt><dd class="hash" data-src="run:{e(rid)}:manifest:{e(k)}">{e(v)}</dd>'
                 for k, v in fields)
    return (f'<details><summary>{e(m["scenario_id"])} <span class="muted small">{e(rid)}</span></summary>'
            f'<div class="card"><p class="muted small">{e(m["disclaimer"])}</p><dl class="kv">{dl}</dl>'
            f'{_sources(r.sources)}</div></details>')


def _sweep_matrix(s: SweepView) -> str:
    out = [f'<p class="muted small">{e(s.manifest.get("disclaimer"))} Sweep <code>{e(s.manifest.get("sweep_id"))}</code>. '
           'Labels and median deltas as generated in <code>paired_comparisons.json</code> (paired per seed, pre-declared '
           'tolerances).</p>']
    for comp in COMPARATORS:
        head = "".join(f'<th scope="col">{e(m)}</th>' for m in SWEEP_METRICS)
        rows = []
        for cell in s.cells:
            tds = []
            for m in SWEEP_METRICS:
                r = s.labels.get((cell, m, comp))
                if r is None:
                    tds.append('<td class="muted">n/a</td>')
                    continue
                tds.append(f'<td data-src="phase5:{e(cell)}:{e(m)}:{e(comp)}">{e(r["label"])} ({e(_fmt(r["median_delta"]))})</td>')
            rows.append(f'<tr><th scope="row">{e(cell)}</th>{"".join(tds)}</tr>')
        out.append(f'<div class="tablewrap tall"><table><caption class="muted small">Orbital Edge vs '
                   f'{e(POLICY_NAMES.get(comp, comp))}</caption><thead><tr><th scope="col">Cell</th>{head}</tr></thead>'
                   f'<tbody>{"".join(rows)}</tbody></table></div>')
    out.append(_sources(s.sources))
    return "".join(out)


def evidence_section(runs: list[RunView], sweep: SweepView | None, tv: TimelineView | None) -> str:
    parts = [_classes()]
    if tv is not None:
        parts.append(_active_replay(tv))
    parts.append('<h3 style="margin-top:24px">Scenario runs</h3><p class="muted small">Committed run outputs under '
                 '<code>reports/runs/</code>. Run ids contain the code hash; a newer commit gets a new run id.</p>'
                 + "".join(_run_card(r) for r in runs))
    if sweep is not None:
        parts.append('<h3 style="margin-top:24px">Phase 5 sweep detail</h3><details><summary>All 21 sweep cells, labels per '
                     f'metric</summary>{_sweep_matrix(sweep)}</details>')
    return ('<section class="block" id="evidence" aria-labelledby="h-ev"><h2 id="h-ev">Technical evidence</h2>'
            '<p class="sub">For reviewers who want to verify: run ids, seeds, fingerprints, hashes, schema versions, '
            'source files and evidence classes. Lower visual priority, nothing removed.</p>'
            + "".join(parts) + "</section>")
