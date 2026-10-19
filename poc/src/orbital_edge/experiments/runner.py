"""Experiment runner: one scenario, identical inputs, one run per policy.

Fairness guarantees enforced here (spec/04_BASELINE_DEFINITION.md section 3):
* the workload (SimEvents incl. sizes, priorities, deadlines) is built ONCE and
  shared by every policy;
* contact plan, outages, link, handoff, seed and horizon are shared;
* a fingerprint of all of the above is recorded and re-checked per policy run.
Outputs contain no wall-clock values, so re-running gives identical files.
"""

from __future__ import annotations

import hashlib
import json
import platform
import random
import sys
from dataclasses import asdict, dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path

from orbital_edge import __version__
from orbital_edge.events.canonical import canonical_json, sha256_hex
from orbital_edge.events.factory import Rejection, build_event, finalize_event
from orbital_edge.events.lifecycle import COMPLETE_END_STATES
from orbital_edge.events.model import (
    EventObject,
    EventTimestamps,
    Lifecycle,
    LifecycleState,
    SimulationContext,
    SlaFeasibility,
    TimeBasis,
    Timestamp,
)
from orbital_edge.experiments.invariants import check_invariants
from orbital_edge.experiments.metrics import compute_metrics
from orbital_edge.experiments.mission_profile import load_mission_profile
from orbital_edge.experiments.scenario import IrregularContactPlan, PeriodicContactPlan, Scenario
from orbital_edge.ingest import firms, synthetic
from orbital_edge.policies.priority_rules import PriorityPolicy, load_priority_policy
from orbital_edge.policies.scheduling import OrbitalEdgeParams, make_policy
from orbital_edge.simulator import engine
from orbital_edge.simulator.types import (
    ContactWindow,
    DeliveryRecord,
    HandoffModel,
    LinkModel,
    Outage,
    SimEvent,
)

POC_ROOT = Path(__file__).resolve().parents[3]
PACKAGE_ROOT = Path(__file__).resolve().parents[1]


def code_fingerprint() -> str:
    """sha256 over the package's .py sources (path + content, sorted, newline-normalized),
    so any code change produces a different run_id."""
    h = hashlib.sha256()
    for f in sorted(PACKAGE_ROOT.rglob("*.py")):
        h.update(f.relative_to(PACKAGE_ROOT).as_posix().encode("utf-8"))
        h.update(f.read_bytes().replace(bytes([13, 10]), bytes([10])))  # CRLF -> LF
    return h.hexdigest()


class ScenarioNotRunnable(RuntimeError):
    pass


@dataclass
class PreparedInputs:
    epoch: datetime
    events: dict[str, EventObject]
    rejections: list[Rejection]
    adapter_errors: list[str]
    sim_events: list[SimEvent]
    windows: list[ContactWindow]
    outages: list[Outage]
    link: LinkModel
    handoff: HandoffModel
    policy: PriorityPolicy
    fingerprint: str = ""
    data_origins: dict[str, int] = field(default_factory=dict)


def _ms(epoch: datetime, t: datetime) -> int:
    return round((t - epoch).total_seconds() * 1000)


def _windows(s: Scenario) -> list[ContactWindow]:
    cp = s.contact_plan
    if isinstance(cp, IrregularContactPlan):
        # Deterministic irregular plan: gaps and durations drawn from a plan-specific seed,
        # independent of the workload seed, so every policy and every workload seed sees
        # the same windows (CONTROLLED_ASSUMPTION).
        rng = random.Random(f"contact-plan|{cp.plan_seed}")
        out, t = [], cp.first_start_s
        for i in range(cp.count):
            dur = rng.randint(cp.duration_s_range[0], cp.duration_s_range[1])
            out.append(ContactWindow(f"W{i:03d}", t * 1000, (t + dur) * 1000, cp.rate_bps))
            t += dur + rng.randint(cp.gap_s_range[0], cp.gap_s_range[1])
        return out
    if isinstance(cp, PeriodicContactPlan):
        return [
            ContactWindow(f"W{i:03d}", (cp.first_start_s + i * cp.period_s) * 1000,
                          (cp.first_start_s + i * cp.period_s + cp.duration_s) * 1000, cp.rate_bps)
            for i in range(cp.count)
        ]
    return [ContactWindow(w.window_id, w.start_s * 1000, w.end_s * 1000, w.rate_bps) for w in cp.windows]


def _detections(s: Scenario, policy: PriorityPolicy, poc_root: Path):
    wl = s.workload
    if wl.kind == "synthetic":
        if s.epoch == "first_observation_hour":
            raise ScenarioNotRunnable("synthetic workloads need an explicit epoch")
        return synthetic.generate(wl, policy, epoch=s.epoch, seed=s.seed, scenario_id=s.scenario_id), []
    path = poc_root / wl.dataset_path
    side = path.with_name(path.name + ".provenance.json")
    if not path.exists() or not side.exists():
        raise ScenarioNotRunnable(f"public dataset or provenance sidecar missing: {wl.dataset_path}")
    meta = json.loads(side.read_text(encoding="utf-8"))
    actual = sha256_hex(path.read_bytes())
    if actual != meta["sha256"]:
        raise ScenarioNotRunnable(f"dataset hash mismatch for {wl.dataset_path} (raw data must not be modified)")
    prov = firms.FirmsFileProvenance(
        dataset=meta["dataset"], instrument=meta["instrument"], retrieval_uri=meta["retrieval_uri"],
        retrieved_at=datetime.fromisoformat(meta["retrieved_at"]), license_note=meta["license_note"], sha256=actual,
    )
    dets, errors = [], []
    for item in firms.read_firms_csv(path, prov, wl.max_records):
        (errors if isinstance(item, Exception) else dets).append(item if not isinstance(item, Exception) else str(item))
    return dets, errors


def earliest_completion_ms(start_ms: int, n_bytes: int, windows: list[ContactWindow]) -> int | None:
    """Completion time on an otherwise idle link (lower bound used for SLA feasibility)."""
    remaining = n_bytes
    for w in windows:
        if w.end_ms <= start_ms:
            continue
        t0 = max(start_ms, w.start_ms)
        cap = (w.end_ms - t0) * w.rate_bps // 8000
        if cap >= remaining:
            return t0 + (remaining * 8000 + w.rate_bps - 1) // w.rate_bps
        remaining -= cap
    return None


def scaled_policy(policy: PriorityPolicy, scale: float) -> PriorityPolicy:
    """SLA-condition variant of a priority policy: every SLA target multiplied by `scale`.
    The derived policy gets a distinct policy_id so results stay traceable."""
    if scale == 1.0:
        return policy
    data = policy.model_dump()
    for lv in data["levels"]:
        lv["sla_target_s"] = max(1, round(lv["sla_target_s"] * scale))
    data["policy_id"] = f"{policy.policy_id}-sla-x{scale:g}"
    data["description"] = f"{policy.description} [Derived: SLA targets x{scale:g}]"
    return PriorityPolicy.model_validate(data)


def oe_params_for(prepared: "PreparedInputs", s: Scenario) -> OrbitalEdgeParams:
    return OrbitalEdgeParams(
        aging_step_s=prepared.policy.aging.step_s,
        max_promotion_levels=prepared.policy.aging.max_promotion_levels,
        floor_level=prepared.policy.aging.floor_level,
        demote_unmeetable=s.demote_unmeetable,
    )


def simulate(prepared: "PreparedInputs", s: Scenario, name: str):
    """One policy run on the shared prepared inputs (re-checks the fairness fingerprint)."""
    if fingerprint(prepared, s) != prepared.fingerprint:
        raise AssertionError("fairness violation: inputs changed between policy runs")
    pol = make_policy(name, oe_params=oe_params_for(prepared, s))
    result = engine.run(prepared.sim_events, prepared.windows, prepared.outages, prepared.link,
                        prepared.handoff, pol, seed=s.seed, horizon_ms=s.horizon_s * 1000)
    metrics = compute_metrics(result, s.critical_level,
                              engine.effective_windows(prepared.windows, prepared.outages, s.horizon_s * 1000),
                              prepared.link.per_message_overhead_bytes)
    metrics["invariants"] = check_invariants(result, prepared.sim_events, prepared.link, name)
    return result, metrics


def prepare(s: Scenario, poc_root: Path = POC_ROOT) -> PreparedInputs:
    if s.baseline_level != "L1_controlled_simulation":
        # Level 2/3 runs require a complete mission profile; never fill gaps silently.
        if s.mission_profile is None:
            raise ScenarioNotRunnable(f"{s.scenario_id}: {s.baseline_level} requires a mission_profile")
        profile = load_mission_profile(poc_root / s.mission_profile)
        missing = profile.missing_required()
        if missing:
            raise ScenarioNotRunnable(
                f"{s.scenario_id}: mission profile {profile.profile_id} is incomplete; missing {missing}")
        raise ScenarioNotRunnable(
            f"{s.scenario_id}: mapping complete mission profiles to contact plans is not implemented in v0.1")
    policy = scaled_policy(load_priority_policy(poc_root / s.priority_policy), s.sla_scale)
    detections, adapter_errors = _detections(s, policy, poc_root)
    if s.epoch == "first_observation_hour":
        if not detections:
            raise ScenarioNotRunnable("no detections to anchor the epoch")
        first = min(d.observation_time for d in detections)
        epoch = first.replace(minute=0, second=0, microsecond=0)
    else:
        epoch = s.epoch

    link = LinkModel(**s.link.model_dump())
    handoff = HandoffModel(**s.handoff.model_dump())
    windows = _windows(s)
    outages = [Outage(o.start_s * 1000, o.end_s * 1000, o.reason) for o in s.outages]
    horizon_ms = s.horizon_s * 1000
    eff = engine.effective_windows(windows, outages, horizon_ms)

    events: dict[str, EventObject] = {}
    rejections: list[Rejection] = []
    origins: dict[str, int] = {}
    sim_ctx = SimulationContext(scenario_id=s.scenario_id, availability_offset_s=s.availability_offset_s,
                                inline_evidence_bytes=s.inline_evidence_bytes)
    for d in detections:
        avail = d.observation_time + timedelta(seconds=s.availability_offset_s)
        res = build_event(d, policy, ingestion_time=Timestamp(at=avail, basis=TimeBasis.SIMULATED), simulation=sim_ctx)
        if res.rejection is not None:
            rejections.append(res.rejection)
            continue
        ev = res.event
        assert ev is not None
        if ev.event_id in events:
            rejections.append(Rejection(d.source.record_key, ["V05_DUPLICATE_EVENT_ID"]))
            continue
        origins[d.source.data_origin.value] = origins.get(d.source.data_origin.value, 0) + 1
        events[ev.event_id] = ev

    sim_events: list[SimEvent] = []
    for ev in sorted(events.values(), key=lambda e: e.event_id):
        avail_ms = _ms(epoch, ev.timestamps.simulated_availability_time.at)  # type: ignore[union-attr]
        deadline_ms = _ms(epoch, ev.derived.sla.deadline.at)
        size = ev.delivery.serialized_size_bytes + s.inline_evidence_bytes
        done = earliest_completion_ms(avail_ms, size + link.per_message_overhead_bytes, eff)
        if done is None or (first_w := next((w for w in eff if w.end_ms > avail_ms), None)) is None \
                or first_w.start_ms > deadline_ms:
            feas = SlaFeasibility.INFEASIBLE_NO_CONTACT
        elif done > deadline_ms:
            feas = SlaFeasibility.INFEASIBLE_CAPACITY
        else:
            feas = SlaFeasibility.FEASIBLE_BY_CONTACT_PLAN
        sla = ev.derived.sla.model_copy(update={"feasibility": feas})
        ev = finalize_event(ev.model_copy(update={"derived": ev.derived.model_copy(update={"sla": sla})}))
        events[ev.event_id] = ev
        size = ev.delivery.serialized_size_bytes + s.inline_evidence_bytes
        sim_events.append(SimEvent(ev.event_id, avail_ms, size, ev.derived.priority.level, deadline_ms,
                                   sla_feasible=feas is SlaFeasibility.FEASIBLE_BY_CONTACT_PLAN))

    p = PreparedInputs(epoch, events, rejections, adapter_errors, sim_events, windows, outages, link, handoff,
                       policy, data_origins=origins)
    p.fingerprint = fingerprint(p, s)
    return p


def fingerprint(p: PreparedInputs, s: Scenario) -> str:
    return sha256_hex(canonical_json({
        "sim_events": [asdict(e) for e in p.sim_events],
        "windows": [asdict(w) for w in p.windows],
        "outages": [asdict(o) for o in p.outages],
        "link": asdict(p.link),
        "handoff": asdict(p.handoff),
        "seed": s.seed,
        "horizon_ms": s.horizon_s * 1000,
        "priority_policy": p.policy.ref,
    }))


# ---------------------------------------------------------------- lifecycle


def apply_record(ev: EventObject, r: DeliveryRecord, epoch: datetime) -> EventObject:
    """Project a simulated delivery record onto the Event Object lifecycle."""

    def ts(ms: int | None) -> Timestamp | None:
        return None if ms is None else Timestamp(at=epoch + timedelta(milliseconds=ms), basis=TimeBasis.SIMULATED)

    S = LifecycleState
    hist = list(ev.lifecycle.history)
    add = lambda st, ms, note=None: hist.append(  # noqa: E731
        type(hist[0])(state=st, at=ts(ms), note=note))
    if r.queue_entry_ms is not None:
        add(S.QUEUED, r.queue_entry_ms)
    if r.first_tx_start_ms is not None:
        note = f"attempts={r.attempts}, partial_interruptions={r.partial_interruptions}"
        add(S.TRANSMITTING, r.first_tx_start_ms, note)
    end_ms = r.completed_ms if r.completed_ms is not None else (r.first_tx_start_ms or r.queue_entry_ms or r.available_at_ms)
    if r.status == "delivered":
        add(S.DELIVERED, r.completed_ms)
        if r.webhook_status == "acknowledged":
            add(S.WORKFLOW_ENTERED, r.workflow_entry_ms)
            add(S.ACKNOWLEDGED, r.ack_ms)
        else:
            add(S.FAILED, r.completed_ms, f"webhook_failed after {r.webhook_attempts} attempts")
    elif r.status == "failed":
        add(S.FAILED, end_ms, f"link attempts exhausted ({r.attempts})")
    elif r.status == "expired_dropped":
        if r.first_tx_start_ms is not None:
            add(S.QUEUED, r.first_tx_start_ms, "partial transmission interrupted")
        add(S.EXPIRED, max(end_ms, r.deadline_ms or end_ms))
    else:
        if r.queue_entry_ms is None:
            add(S.QUEUED, r.available_at_ms, "arrived after horizon")
        add(S.UNDELIVERED_AT_HORIZON, max(end_ms, r.queue_entry_ms or r.available_at_ms))

    times = ev.timestamps.model_copy(update={
        "queue_entry_time": ts(r.queue_entry_ms),
        "scheduled_time": ts(r.first_tx_start_ms),
        "delivery_completion_time": ts(r.completed_ms),
        "workflow_entry_time": ts(r.workflow_entry_ms),
        "acknowledgment_time": ts(r.ack_ms),
    })
    delivery = ev.delivery.model_copy(update={"attempts": r.attempts, "partial_interruptions": r.partial_interruptions,
                                              "webhook_attempts": r.webhook_attempts})
    # Validate the changed sub-models (timestamp ordering, lifecycle transitions); the
    # rest of the event was validated when it was built and is not modified here.
    times = EventTimestamps.model_validate(times.model_dump())
    lifecycle = Lifecycle(state=hist[-1].state, history=hist)
    return ev.model_copy(update={"timestamps": times, "delivery": delivery, "lifecycle": lifecycle})


REQUIRED_TIMES = {
    LifecycleState.ACKNOWLEDGED: ("queue_entry_time", "scheduled_time", "delivery_completion_time",
                                  "workflow_entry_time", "acknowledgment_time"),
}


def lifecycle_complete(ev: EventObject) -> bool:
    if ev.lifecycle.state not in COMPLETE_END_STATES:
        return False
    return all(getattr(ev.timestamps, n) is not None for n in REQUIRED_TIMES.get(ev.lifecycle.state, ()))


def provenance_complete(ev: EventObject) -> bool:
    from orbital_edge.events.canonical import canonical_bytes
    from orbital_edge.events.factory import REQUIRED_PROVENANCE

    src = ev.provenance.source
    if any(getattr(src, f) in (None, "") for f in REQUIRED_PROVENANCE[src.data_origin]):
        return False
    steps = {p.step for p in ev.provenance.processing}
    if steps != {"ingest", "normalize", "validate", "prioritize", "route", "serialize"}:
        return False
    return ev.provenance.source_record_sha256 == sha256_hex(canonical_bytes(ev.source_native.attributes))


# ---------------------------------------------------------------------- run


def run_scenario(s: Scenario, *, poc_root: Path = POC_ROOT, out_dir: Path | None = None) -> dict:
    prepared = prepare(s, poc_root)
    per_policy: dict[str, dict] = {}
    records_out: dict[str, list[dict]] = {}
    for name in s.policies:
        digests = []
        result = metrics = None
        for _ in range(s.repeat_runs):
            result, metrics = simulate(prepared, s, name)
            digests.append(sha256_hex(canonical_json([r.to_dict() for r in result.records])))
        assert result is not None and metrics is not None
        finals = [apply_record(prepared.events[r.event_id], r, prepared.epoch) for r in result.records]
        n = len(finals)
        metrics["lifecycle_completeness"] = (sum(lifecycle_complete(e) for e in finals) / n) if n else None
        metrics["provenance_completeness"] = (sum(provenance_complete(e) for e in finals) / n) if n else None
        metrics["repeatability"] = {"runs": s.repeat_runs, "identical": len(set(digests)) == 1,
                                    "records_sha256": digests[0]}
        per_policy[name] = {"policy": result.policy, "metrics": metrics}
        records_out[name] = [r.to_dict() for r in result.records]

    feas: dict[str, int] = {}
    for ev in prepared.events.values():
        k = ev.derived.sla.feasibility.value
        feas[k] = feas.get(k, 0) + 1
    manifest = {
        "scenario_id": s.scenario_id,
        "title": s.title,
        "baseline_level": s.baseline_level,
        "parameter_origin": s.parameter_origin,
        "measurement": "simulated",
        "code_version": __version__,
        "code_sha256": code_fingerprint(),
        "python": f"{sys.version_info.major}.{sys.version_info.minor}",
        "platform_family": platform.system(),
        "seed": s.seed,
        "epoch": prepared.epoch.isoformat(),
        "input_fingerprint_sha256": prepared.fingerprint,
        "scenario_sha256": sha256_hex(canonical_json(s.model_dump(mode="json"))),
        "priority_policy": prepared.policy.ref,
        "policies": s.policies,
        "events_accepted": len(prepared.events),
        "events_rejected": len(prepared.rejections),
        "adapter_errors": len(prepared.adapter_errors),
        "data_origins": dict(sorted(prepared.data_origins.items())),
        "sla_feasibility_by_contact_plan": dict(sorted(feas.items())),
        "disclaimer": "Simulated, controlled-parameter results. Not a measurement of any real mission, "
                      "not TAS-validated, not evidence of flight performance.",
    }
    run_id = "run-" + sha256_hex(canonical_json({"m": manifest}))[:12]
    manifest["run_id"] = run_id
    out = {"manifest": manifest, "results": per_policy,
           "rejections": [asdict(r) for r in prepared.rejections], "adapter_errors": prepared.adapter_errors}
    if out_dir is not None:
        _write(out_dir / s.scenario_id / run_id, out, records_out, prepared)
    return out


def _write(d: Path, out: dict, records: dict[str, list[dict]], p: PreparedInputs) -> None:
    from orbital_edge.experiments.report import comparison_markdown

    d.mkdir(parents=True, exist_ok=True)
    dump = lambda name, obj: (d / name).write_text(  # noqa: E731
        json.dumps(obj, indent=2, sort_keys=True, ensure_ascii=False) + "\n", encoding="utf-8")
    dump("manifest.json", out["manifest"])
    dump("metrics.json", out["results"])
    dump("rejections.json", {"rejections": out["rejections"], "adapter_errors": out["adapter_errors"]})
    for name, recs in records.items():
        dump(f"records_{name}.json", recs)
    sample = sorted(p.events.values(), key=lambda e: e.event_id)[:3]
    dump("event_objects_sample.json", [e.model_dump(mode="json") for e in sample])
    (d / "comparison.md").write_text(comparison_markdown(out), encoding="utf-8")


def now_utc() -> datetime:  # only used by the API layer, never by experiment outputs
    return datetime.now(timezone.utc)
