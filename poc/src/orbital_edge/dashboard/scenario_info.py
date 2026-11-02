"""Reader-facing description of the scenarios S01-S10 (presentation text only).

Each "what we test" line restates the scenario's committed hypothesis (``poc/scenarios/<id>.json``) as a
neutral question: it describes the test condition and never a result. The generated values come from the run
artefacts. Which metrics a card highlights is a presentation choice; the full table stays available.
"""

from __future__ import annotations

# (group title, group subtitle, scenario id prefixes)
GROUPS = (
    ("Basic flow", "The pipeline when the link is not the constraint.", ("S01",)),
    ("Scheduling under stress",
     "Policies compared when demand exceeds the contact windows, deadlines collide or the link fails.",
     ("S02", "S03", "S04", "S05", "S06")),
    ("Ground handoff and governance",
     "Webhook handoff failures, and rejection of events that lack required provenance.", ("S07", "S08")),
    ("Trust and evidence",
     "Reproducibility, and a replay of public NASA FIRMS records used as input.", ("S09", "S10")),
)
OTHER_GROUP = ("Other scenarios", "Scenarios without a reader-facing description.")

WHAT_WE_TEST = {
    "S01": "Normal load, well below link capacity: does every policy deliver every event, and how close are they?",
    "S02": "Sustained overload (offered load exceeds link capacity): how do the policies trade timeliness, "
           "throughput and fairness?",
    "S03": "A critical event arrives behind a full queue: how long does it wait under each policy?",
    "S04": "More urgent events than capacity before their deadlines: how many deadlines can each policy still meet?",
    "S05": "Link outages and a 5% per-attempt transmission failure rate: do the invariants hold, and what happens "
           "to timeliness?",
    "S06": "Sustained high-priority load: are low-priority events starved, and what does aging cost the higher levels?",
    "S07": "Workflow handoff with a 30% per-attempt webhook failure rate and 2 attempts: is every event acknowledged "
           "or honestly marked failed?",
    "S08": "Records that claim public origin but lack required provenance: are they rejected at ingest and kept out "
           "of the queue?",
    "S09": "The same scenario and seed run again: are records and metrics identical for every policy?",
    "S10": "Real NASA FIRMS detections replayed as input: can public data become valid Event Objects and be replayed "
           "under identical controlled link conditions?",
}

# Metrics highlighted on a scenario card (labels of ``experiments.report.ROWS``).
KEY_METRICS = {
    "S01": ("Delivered events", "Overall SLA met rate", "Max backlog (events)"),
    "S02": ("Overall SLA met rate", "Critical SLA met rate", "Delivered events", "Lowest level never transmitted"),
    "S03": ("Critical SLA met rate", "Overall SLA met rate", "Critical p95 queue wait (s)"),
    "S04": ("Overall SLA met rate", "Critical SLA met rate", "Delivered events"),
    "S05": ("Overall SLA met rate", "Delivered events", "All invariants passed"),
    "S06": ("Lowest level never transmitted", "Overall SLA met rate", "Critical SLA met rate"),
    "S07": ("Webhook success rate", "Lifecycle completeness", "Delivered events"),
    "S08": ("Provenance completeness", "Delivered events", "Lifecycle completeness"),
    "S09": ("Repeat runs identical", "All invariants passed", "Delivered events"),
    "S10": ("Delivered events", "Overall SLA met rate", "Lowest level never transmitted"),
}
DEFAULT_KEY_METRICS = ("Delivered events", "Overall SLA met rate", "Max backlog (events)")


def short_id(scenario_id: str) -> str:
    return scenario_id.split("_", 1)[0]


def group_of(scenario_id: str) -> tuple[str, str]:
    sid = short_id(scenario_id)
    for title, sub, ids in GROUPS:
        if sid in ids:
            return title, sub
    return OTHER_GROUP
