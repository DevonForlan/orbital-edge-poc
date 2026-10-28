"""``e2e-timeline/1.0``: one record per simulated event, joining the space hop and the ground hop.

Issue #4 slice 4.4 (data contract). Owner decision D5 = A: the two time bases are never
combined. Each event has a ``space`` section (basis ``simulated``: controlled simulation
result) and a ``ground`` section (basis ``wall_clock``: local loopback measurement); every
duration is computed inside one section from timestamps of that section's basis only. There
is no field that subtracts a simulated time from a wall-clock time, and ``validate_timeline``
rejects documents that try.

Events whose space hop did not end ``delivered`` stay in the timeline with outcome
``not_downlinked`` and no ground section. Inputs are the simulator records of one policy run,
the prepared Event Objects, and optionally the delivery store that carried the ground hop.
"""

from __future__ import annotations

import csv
import io
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from orbital_edge import EVENT_SCHEMA_VERSION
from orbital_edge.bridge.space_hop import project_space_hop
from orbital_edge.delivery.clock import iso, parse_iso
from orbital_edge.events.model import EventObject, LifecycleState, TimeBasis
from orbital_edge.simulator.types import DeliveryRecord

SCHEMA_VERSION = "e2e-timeline/1.0"
SPACE_EVIDENCE = "MEASURED_SIMULATION_RESULT"
GROUND_EVIDENCE = "LOCAL_MEASUREMENT"
DISCLAIMER = ("Controlled simulation (space hop, CONTROLLED_ASSUMPTION parameters) joined with a local loopback "
              "webhook run (ground hop). Not a mission, flight or TAS measurement; no cross-basis latency exists.")
Outcome = Literal["not_downlinked", "downlinked", "delivered_to_workflow", "failed", "dead_letter", "acknowledged"]


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Attempt(_Strict):
    attempt_no: int = Field(ge=1)
    started_at: str
    finished_at: str
    outcome: str
    http_status: int | None


class Redrive(_Strict):
    redrive_id: str | None
    requested_at: str
    detail: dict


class GroundDelivery(_Strict):
    delivery_id: str
    recipient: str
    status: Literal["pending", "in_flight", "delivered", "failed", "dead_letter"]
    created_at: str
    delivered_at: str | None
    attempts: list[Attempt]
    breaker_deferrals: int = Field(ge=0)
    half_open_probes: int = Field(ge=0)
    redrives: list[Redrive]


class Ground(_Strict):
    basis: Literal["wall_clock"] = "wall_clock"
    evidence: Literal["LOCAL_MEASUREMENT"] = GROUND_EVIDENCE
    enqueued_at: str
    deliveries: list[GroundDelivery]
    workflow_entry_time: str | None
    acknowledgment_time: str | None
    acknowledgments: int = Field(ge=0)
    enqueue_to_workflow_s: float | None = Field(ge=0, description="wall_clock - wall_clock only")
    workflow_to_ack_s: float | None = Field(ge=0, description="wall_clock - wall_clock only")
    audit_seqs: list[int]


class Space(_Strict):
    basis: Literal["simulated"] = "simulated"
    evidence: Literal["MEASURED_SIMULATION_RESULT"] = SPACE_EVIDENCE
    simulator_status: Literal["delivered", "failed", "expired_dropped", "undelivered_at_horizon"]
    availability_time: str
    sla_deadline: str
    queue_entry_time: str | None
    transmission_start_time: str | None
    delivery_completion_time: str | None
    link_attempts: int = Field(ge=0)
    partial_interruptions: int = Field(ge=0)
    availability_to_delivery_s: float | None = Field(ge=0, description="simulated - simulated only")
    within_sla: bool | None = Field(description="simulated completion <= simulated deadline")


class Provenance(_Strict):
    data_origin: str
    provider: str
    dataset: str
    record_key: str
    priority_policy: str
    event_schema_version: str
    core_sha256: str


class TimelineEvent(_Strict):
    event_id: str
    priority_level: int = Field(ge=1, le=9)
    priority_label: str
    sla_class: str
    sla_target_s: int = Field(gt=0)
    outcome: Outcome
    space: Space
    ground: Ground | None
    provenance: Provenance


class Run(_Strict):
    scenario_id: str
    seed: int
    policy: str
    run_fingerprint: str
    epoch: str
    ground_run: bool


class Timeline(_Strict):
    schema_version: Literal["e2e-timeline/1.0"] = SCHEMA_VERSION
    disclaimer: str = DISCLAIMER
    evidence_labels: dict[str, str]
    run: Run
    counts: dict[str, int]
    events: list[TimelineEvent]


def _s(t: datetime | None) -> str | None:
    return None if t is None else iso(t)


def _secs(a: str | None, b: str | None) -> float | None:
    if a is None or b is None:
        return None
    return round((parse_iso(b) - parse_iso(a)).total_seconds(), 6)


def _space(ev: EventObject, r: DeliveryRecord, projected: EventObject | None) -> Space:
    t = (projected or ev).timestamps
    avail = _s(ev.timestamps.simulated_availability_time.at)  # type: ignore[union-attr]
    done = _s(t.delivery_completion_time.at) if projected and t.delivery_completion_time else None
    deadline = _s(ev.derived.sla.deadline.at)
    return Space(simulator_status=r.status, availability_time=avail, sla_deadline=deadline,
                 queue_entry_time=_s(t.queue_entry_time.at) if projected and t.queue_entry_time else None,
                 transmission_start_time=_s(t.scheduled_time.at) if projected and t.scheduled_time else None,
                 delivery_completion_time=done, link_attempts=r.attempts, partial_interruptions=r.partial_interruptions,
                 availability_to_delivery_s=_secs(avail, done),
                 within_sla=None if done is None or ev.derived.sla.deadline.basis is not TimeBasis.SIMULATED
                 else parse_iso(done) <= parse_iso(deadline))


def _ground(store, event_id: str) -> tuple[Ground | None, EventObject | None]:
    stored = store.get_event(event_id) if store is not None else None
    if stored is None:
        return None, None
    entries = store.audit_entries(event_id)
    per: dict[str, dict[str, list]] = {}
    for e in entries:
        if e["delivery_id"]:
            per.setdefault(e["delivery_id"], {}).setdefault(e["action"], []).append(e)
    deliveries = []
    for d in store.deliveries_for(event_id):
        acts = per.get(d["delivery_id"], {})
        deliveries.append(GroundDelivery(
            delivery_id=d["delivery_id"], recipient=d["recipient"], status=d["status"], created_at=d["created_at"],
            delivered_at=d["delivered_at"],
            attempts=[Attempt(attempt_no=a["attempt_no"], started_at=a["started_at"], finished_at=a["finished_at"],
                              outcome=a["outcome"], http_status=a["http_status"])
                      for a in store.attempts_for(d["delivery_id"])],
            breaker_deferrals=len(acts.get("breaker_deferred", [])),
            half_open_probes=len(acts.get("breaker_half_open", [])),
            redrives=[Redrive(redrive_id=e["detail"].get("redrive_id"), requested_at=e["at"], detail=e["detail"])
                      for e in acts.get("delivery_redrive_requested", [])]))
    gt = stored.timestamps
    wf = _s(gt.workflow_entry_time.at) if gt.workflow_entry_time else None
    ack = _s(gt.acknowledgment_time.at) if gt.acknowledgment_time else None
    enq = min((d.created_at for d in deliveries), default=None)
    if enq is None:
        return None, stored
    return Ground(enqueued_at=enq, deliveries=deliveries, workflow_entry_time=wf, acknowledgment_time=ack,
                  acknowledgments=len(store.acks_for(event_id)), enqueue_to_workflow_s=_secs(enq, wf),
                  workflow_to_ack_s=_secs(wf, ack), audit_seqs=[e["seq"] for e in entries]), stored


def _outcome(projected: EventObject | None, ground: Ground | None, stored: EventObject | None) -> str:
    if projected is None:
        return "not_downlinked"
    if ground is None or stored is None:
        return "downlinked"
    st = stored.lifecycle.state
    if st is LifecycleState.ACKNOWLEDGED:
        return "acknowledged"
    if st is LifecycleState.WORKFLOW_ENTERED:
        return "delivered_to_workflow"
    if st is LifecycleState.FAILED:
        return "dead_letter" if any(d.status == "dead_letter" for d in ground.deliveries) else "failed"
    return "downlinked"


def build_timeline(*, scenario_id: str, seed: int, policy: str, run_fingerprint: str, epoch: datetime,
                   records: list[DeliveryRecord], events: dict[str, EventObject], store=None) -> Timeline:
    """Join simulator records (space hop) with the delivery store (ground hop), one entry per record."""
    out = []
    for r in records:
        ev = events[r.event_id]
        projected = project_space_hop(ev, r, epoch)
        ground, stored = _ground(store, r.event_id) if projected is not None else (None, None)
        src = ev.provenance.source
        out.append(TimelineEvent(
            event_id=ev.event_id, priority_level=ev.derived.priority.level, priority_label=ev.derived.priority.label,
            sla_class=ev.derived.sla.sla_class, sla_target_s=ev.derived.sla.target_latency_s,
            outcome=_outcome(projected, ground, stored), space=_space(ev, r, projected), ground=ground,
            provenance=Provenance(data_origin=src.data_origin.value, provider=src.provider, dataset=src.dataset,
                                  record_key=src.record_key,
                                  priority_policy=f"{ev.derived.priority.policy_id}@{ev.derived.priority.policy_version}",
                                  event_schema_version=EVENT_SCHEMA_VERSION, core_sha256=ev.integrity.core_sha256)))
    counts: dict[str, int] = {"events": len(out)}
    for e in out:
        counts[e.outcome] = counts.get(e.outcome, 0) + 1
    return Timeline(evidence_labels={"space": SPACE_EVIDENCE, "ground": GROUND_EVIDENCE,
                                     "parameters": "CONTROLLED_ASSUMPTION"},
                    run=Run(scenario_id=scenario_id, seed=seed, policy=policy, run_fingerprint=run_fingerprint,
                            epoch=iso(epoch), ground_run=store is not None),
                    counts=counts, events=out)


# ------------------------------------------------------------------ validation

FORBIDDEN_KEY_PARTS = ("space_to_ground", "end_to_end", "detection_to_workflow", "cross_basis")


class TimelineError(ValueError):
    pass


def validate_timeline(doc: dict) -> Timeline:
    """Strict model validation plus the semantic rules of the contract (raises ``TimelineError``)."""
    _no_cross_basis_keys(doc)
    try:
        t = Timeline.model_validate(doc)
    except ValueError as exc:
        raise TimelineError(str(exc)) from exc
    ids, dids = set(), set()
    for e in t.events:
        if e.event_id in ids:
            raise TimelineError(f"duplicate event {e.event_id}")
        ids.add(e.event_id)
        sp = e.space
        _monotonic(e.event_id, "space", [sp.availability_time, sp.queue_entry_time, sp.transmission_start_time,
                                          sp.delivery_completion_time])
        if e.outcome == "not_downlinked":
            if sp.simulator_status == "delivered" or e.ground is not None or sp.delivery_completion_time is not None:
                raise TimelineError(f"{e.event_id}: not_downlinked must have no downlink and no ground section")
            continue
        if sp.simulator_status != "delivered" or sp.delivery_completion_time is None:
            raise TimelineError(f"{e.event_id}: outcome {e.outcome} needs a simulated downlink")
        g = e.ground
        if g is None:
            if e.outcome != "downlinked":
                raise TimelineError(f"{e.event_id}: outcome {e.outcome} needs a ground section")
            continue
        for d in g.deliveries:
            if d.delivery_id in dids:
                raise TimelineError(f"duplicate delivery {d.delivery_id}")
            dids.add(d.delivery_id)
            nos = [a.attempt_no for a in d.attempts]
            if nos != list(range(1, len(nos) + 1)):
                raise TimelineError(f"{d.delivery_id}: attempt numbers {nos} not consecutive from 1")
            _monotonic(d.delivery_id, "attempts", [d.created_at] + [x for a in d.attempts
                                                                   for x in (a.started_at, a.finished_at)])
        _monotonic(e.event_id, "ground", [g.enqueued_at, g.workflow_entry_time, g.acknowledgment_time])
        # The only cross-basis rule (D5 = A): ordering, never a duration. The bridge refuses an event
        # whose simulated downlink ends after the wall-clock ground start.
        if parse_iso(sp.delivery_completion_time) > parse_iso(g.enqueued_at):
            raise TimelineError(f"{e.event_id}: simulated downlink ends after the ground start (ordering)")
        if g.acknowledgment_time and not g.workflow_entry_time:
            raise TimelineError(f"{e.event_id}: acknowledgment without workflow entry")
        if e.outcome == "acknowledged" and not g.acknowledgment_time:
            raise TimelineError(f"{e.event_id}: acknowledged without acknowledgment time")
    if t.counts.get("events") != len(t.events):
        raise TimelineError("counts.events does not match the number of events")
    return t


def _monotonic(key: str, section: str, times: list[str | None]) -> None:
    seen = [parse_iso(x) for x in times if x is not None]
    if any(b < a for a, b in zip(seen, seen[1:])):
        raise TimelineError(f"{key}: {section} timestamps are not in order")


def _no_cross_basis_keys(node, path: str = "") -> None:
    if isinstance(node, dict):
        for k, v in node.items():
            if any(part in k for part in FORBIDDEN_KEY_PARTS):
                raise TimelineError(f"cross-basis field not allowed: {path}{k}")
            _no_cross_basis_keys(v, f"{path}{k}.")
    elif isinstance(node, list):
        for v in node:
            _no_cross_basis_keys(v, path)


# ------------------------------------------------------------------- export

CSV_COLUMNS = [
    "event_id", "priority_level", "priority_label", "sla_class", "sla_target_s", "outcome",
    "space_basis", "space_simulator_status", "space_availability_time", "space_sla_deadline",
    "space_queue_entry_time", "space_transmission_start_time", "space_delivery_completion_time",
    "space_link_attempts", "space_availability_to_delivery_s", "space_within_sla",
    "ground_basis", "ground_enqueued_at", "ground_deliveries", "ground_attempts", "ground_breaker_deferrals",
    "ground_half_open_probes", "ground_redrives", "ground_workflow_entry_time", "ground_acknowledgment_time",
    "ground_enqueue_to_workflow_s", "ground_workflow_to_ack_s",
    "data_origin", "dataset", "record_key", "priority_policy", "event_schema_version",
]


def to_csv(t: Timeline) -> str:
    """One row per event; ``space_*`` columns are simulated, ``ground_*`` columns are wall clock."""
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=CSV_COLUMNS, lineterminator="\n")
    w.writeheader()
    for e in t.events:
        sp, g, p = e.space, e.ground, e.provenance
        ds = g.deliveries if g else []
        w.writerow({
            "event_id": e.event_id, "priority_level": e.priority_level, "priority_label": e.priority_label,
            "sla_class": e.sla_class, "sla_target_s": e.sla_target_s, "outcome": e.outcome,
            "space_basis": sp.basis, "space_simulator_status": sp.simulator_status,
            "space_availability_time": sp.availability_time, "space_sla_deadline": sp.sla_deadline,
            "space_queue_entry_time": sp.queue_entry_time or "",
            "space_transmission_start_time": sp.transmission_start_time or "",
            "space_delivery_completion_time": sp.delivery_completion_time or "",
            "space_link_attempts": sp.link_attempts,
            "space_availability_to_delivery_s": "" if sp.availability_to_delivery_s is None
            else sp.availability_to_delivery_s,
            "space_within_sla": "" if sp.within_sla is None else str(sp.within_sla).lower(),
            "ground_basis": g.basis if g else "", "ground_enqueued_at": g.enqueued_at if g else "",
            "ground_deliveries": len(ds), "ground_attempts": sum(len(d.attempts) for d in ds),
            "ground_breaker_deferrals": sum(d.breaker_deferrals for d in ds),
            "ground_half_open_probes": sum(d.half_open_probes for d in ds),
            "ground_redrives": sum(len(d.redrives) for d in ds),
            "ground_workflow_entry_time": (g.workflow_entry_time or "") if g else "",
            "ground_acknowledgment_time": (g.acknowledgment_time or "") if g else "",
            "ground_enqueue_to_workflow_s": "" if not g or g.enqueue_to_workflow_s is None else g.enqueue_to_workflow_s,
            "ground_workflow_to_ack_s": "" if not g or g.workflow_to_ack_s is None else g.workflow_to_ack_s,
            "data_origin": p.data_origin, "dataset": p.dataset, "record_key": p.record_key,
            "priority_policy": p.priority_policy, "event_schema_version": p.event_schema_version,
        })
    return buf.getvalue()


def json_schema() -> dict:
    return Timeline.model_json_schema()
