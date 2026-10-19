"""Render a run's computed metrics as a Markdown comparison table (no hand-entered numbers)."""

from __future__ import annotations


def _fmt(v) -> str:
    if v is None:
        return "n/a"
    if isinstance(v, bool):
        return "yes" if v else "NO"
    if isinstance(v, float):
        return f"{v:.3f}" if abs(v) < 1000 else f"{v:,.0f}"
    return str(v)


ROWS = [
    ("Delivered events", lambda m: m["delivered_events"]),
    ("Overall p50 delivery latency (s)", lambda m: m["overall"]["delivery_latency_s"]["p50"]),
    ("Overall p95 delivery latency (s)", lambda m: m["overall"]["delivery_latency_s"]["p95"]),
    ("Overall SLA met rate", lambda m: m["overall"]["sla"]["rate"]),
    ("Critical events (n)", lambda m: m["critical"]["events"]),
    ("Critical p50 queue wait (s)", lambda m: m["critical"]["queue_wait_s"]["p50"]),
    ("Critical p95 queue wait (s)", lambda m: m["critical"]["queue_wait_s"]["p95"]),
    ("Critical p95 contention wait (s)", lambda m: (m["critical"]["contention_wait_s"] or {}).get("p95")),
    ("Critical p95 delivery latency (s)", lambda m: m["critical"]["delivery_latency_s"]["p95"]),
    ("Critical SLA met rate", lambda m: m["critical"]["sla"]["rate"]),
    ("Lowest level delivered", lambda m: m["starvation"]["lowest_level_delivered"]),
    ("Lowest level never transmitted", lambda m: m["by_level"][str(m["starvation"]["lowest_level"])]["never_transmitted"]
     if m["starvation"]["lowest_level"] is not None else None),
    ("Lowest level max queue wait (s)", lambda m: m["starvation"]["lowest_level_max_queue_wait_s"]),
    ("Max backlog (events)", lambda m: m["max_backlog_events"]),
    ("Transmitted bytes", lambda m: m["transmitted_bytes"]),
    ("Link utilization", lambda m: m["link_utilization"]),
    ("Workflow entry p95 latency (s)", lambda m: m["workflow_entry_latency_s"]["p95"]),
    ("Webhook success rate", lambda m: m["webhook"]["success_rate"]),
    ("Lifecycle completeness", lambda m: m["lifecycle_completeness"]),
    ("Provenance completeness", lambda m: m["provenance_completeness"]),
    ("Repeat runs identical", lambda m: m["repeatability"]["identical"]),
    ("All invariants passed", lambda m: m["invariants"]["all_passed"]),
]


def comparison_markdown(out: dict) -> str:
    man = out["manifest"]
    pols = list(out["results"])
    lines = [
        f"# {man['scenario_id']} - {man['title']}",
        "",
        f"> {man['disclaimer']}",
        "",
        f"- run_id: `{man['run_id']}`  |  baseline level: `{man['baseline_level']}`  |  parameter origin: "
        f"`{man['parameter_origin']}`",
        f"- input fingerprint (identical for all policies): `{man['input_fingerprint_sha256'][:16]}...`",
        f"- events accepted / rejected: {man['events_accepted']} / {man['events_rejected']}  |  data origins: "
        f"{man['data_origins']}",
        f"- SLA feasibility by contact plan (idle-link lower bound): {man['sla_feasibility_by_contact_plan']}",
        "",
        "| Metric | " + " | ".join(pols) + " |",
        "|---|" + "---|" * len(pols),
    ]
    for label, fn in ROWS:
        lines.append(f"| {label} | " + " | ".join(_fmt(fn(out["results"][p]["metrics"])) for p in pols) + " |")
    lines += ["", "Metric definitions: spec/05_METRICS_DEFINITION.md. Values are computed by the runner; "
              "none are entered by hand.", ""]
    return "\n".join(lines)
