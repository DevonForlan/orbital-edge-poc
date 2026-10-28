"""End-to-end replay: simulator -> space hop -> loopback ground hop -> e2e-timeline/1.0 (Issue #4, 4.3/4.4b).

One run takes a scenario, runs the unchanged deterministic simulator for one policy, projects the
simulated space hop of every record (``project_space_hop``), hands the downlinked events to a real
``DeliveryService`` (``enqueue_event``) and delivers them over loopback HTTP to the local mock
receiver started for the run (or to the loopback endpoints of a delivery config). It then writes:

* ``timeline.json`` / ``timeline.csv`` (``e2e-timeline/1.0``, validated before writing),
* ``manifest.json`` (``e2e-run-manifest/1.0``: inputs, hashes, configuration, counts, audit check),
* ``summary.md`` (human-readable counts with evidence labels).

Loopback only: the delivery config layer refuses non-loopback URLs and the built-in receiver binds
127.0.0.1. Webhook secrets of the built-in receiver are generated per run and never written.
The space part (simulated) is reproducible bit for bit; the ground part is a fresh local wall-clock
measurement of each run. No duration across the two bases is computed (owner decision D5 = A).
"""

from __future__ import annotations

import hashlib
import json
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field

from orbital_edge import EVENT_SCHEMA_VERSION, __version__
from orbital_edge.bridge.space_hop import project_space_hop
from orbital_edge.bridge.timeline import (
    GROUND_EVIDENCE,
    SCHEMA_VERSION as TIMELINE_SCHEMA,
    SPACE_EVIDENCE,
    Timeline,
    build_timeline,
    to_csv,
    validate_timeline,
)
from orbital_edge.delivery import signing
from orbital_edge.delivery.clock import iso
from orbital_edge.delivery.config import BreakerConfig, DeliveryConfig, Endpoint, RetryPolicy
from orbital_edge.delivery.local_server import LocalServer
from orbital_edge.delivery.mock_receiver import MockReceiver
from orbital_edge.delivery.service import DeliveryService
from orbital_edge.delivery.store import DeliveryStore
from orbital_edge.events.canonical import canonical_bytes, sha256_hex
from orbital_edge.events.model import LifecycleState as S
from orbital_edge.experiments import runner
from orbital_edge.experiments.runner import POC_ROOT
from orbital_edge.experiments.scenario import load_scenario

MANIFEST_SCHEMA = "e2e-run-manifest/1.0"
REPO_ROOT = POC_ROOT.parent
# CONTROLLED_ASSUMPTION for replay runs: short backoff so a loopback run finishes in seconds.
REPLAY_RETRY = RetryPolicy(max_attempts=5, base_backoff_s=0.05, factor=2.0, max_backoff_s=1.0, jitter_ratio=0.1)


class InputFile(BaseModel):
    model_config = ConfigDict(extra="forbid")
    path: str = Field(description="Repository-relative path (no machine paths)")
    sha256: str


class RunManifest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    schema_version: str = MANIFEST_SCHEMA
    run_id: str
    generated_at: str = Field(description="wall_clock; local run")
    package_version: str
    event_schema_version: str
    timeline_schema_version: str
    scenario_id: str
    seed: int
    policy: str
    run_fingerprint: str
    epoch: str
    inputs: list[InputFile]
    receiver: dict
    retry: dict
    breaker: dict
    failure_injection: dict[str, str]
    recover: bool
    outage_window_s: float | None
    ack: str
    max_events: int | None
    counts: dict
    audit: dict
    outputs: dict[str, str] = Field(description="file name -> sha256")
    space_section_sha256: str = Field(description="sha256 of the simulated part of the timeline; reproducible")
    evidence_labels: dict[str, str]
    limitations: list[str]


@dataclass
class ReplayResult:
    timeline: Timeline
    manifest: RunManifest
    files: dict[str, Path] = field(default_factory=dict)


def _rel(p: Path) -> str:
    p = Path(p).resolve()
    try:
        return p.relative_to(REPO_ROOT.resolve()).as_posix()
    except ValueError:
        return p.name  # outside the repository: never record the machine path


def _sha_file(p: Path) -> str:
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def space_section_sha256(t: Timeline) -> str:
    """Hash of the simulated part only (event id, priority, space section, provenance)."""
    rows = [{"event_id": e.event_id, "priority_level": e.priority_level, "space": e.space.model_dump(mode="json"),
             "provenance": e.provenance.model_dump(mode="json")} for e in t.events]
    return sha256_hex(canonical_bytes({"run": {k: v for k, v in t.run.model_dump(mode="json").items()
                                               if k != "ground_run"}, "events": rows}))


def _scenario_path(sid: str) -> Path:
    p = Path(sid)
    if p.suffix == ".json" and p.exists():
        return p
    hits = sorted((POC_ROOT / "scenarios").glob(f"{sid}*.json"))
    if len(hits) != 1:
        raise ValueError(f"scenario '{sid}' not found or ambiguous ({len(hits)} matches)")
    return hits[0]


def _drain(svc: DeliveryService, max_wait_s: float, *, window: bool = False) -> None:
    """Dispatch until nothing is pending. With ``window`` (outage phase of ``recover``) it stops
    after ``max_wait_s`` instead of failing: a persistent outage behind an open breaker cannot drain."""
    deadline = time.monotonic() + max_wait_s
    while True:
        svc.dispatch_due(limit=10_000)
        nxt = svc.store.next_due_at()
        if nxt is None:
            return
        if time.monotonic() > deadline:
            if window:
                return
            raise TimeoutError(f"deliveries still pending after {max_wait_s} s (next due {nxt}); "
                               "a persistent outage needs --recover")
        wait = (datetime.fromisoformat(nxt.replace("Z", "+00:00")) - svc.clock.now()).total_seconds()
        if wait > 0:
            time.sleep(min(wait, 1.0))


def run_e2e_replay(scenario: str, out_dir: Path, *, policy: str = "orbital_edge", seed: int | None = None,
                   behaviors: dict[str, str] | None = None, breaker: BreakerConfig | None = None,
                   retry: RetryPolicy = REPLAY_RETRY, recover: bool = False, ack: str = "all",
                   max_events: int | None = None, store_path: str = ":memory:", max_wait_s: float = 600.0,
                   outage_s: float = 5.0,
                   config: DeliveryConfig | None = None) -> ReplayResult:
    """Run one end-to-end replay and write timeline / manifest / summary into ``out_dir``.

    ``behaviors`` maps a recipient to a mock-receiver behaviour (``fail:N:STATUS``, ``always:STATUS``,
    ``gone``, ``slow:S``, ``retry_after:N:S``) for failure injection. ``recover`` then switches every
    endpoint back to ``ok`` and redrives the failed / dead-lettered deliveries (same delivery id and
    payload) after an outage window of ``outage_s`` seconds; deliveries still pending then (retrying,
    or deferred by an open breaker) continue once the endpoint answers again. ``ack`` is ``all`` (acknowledge each event that entered the workflow) or ``none``.
    """
    if ack not in ("all", "none"):
        raise ValueError("ack must be 'all' or 'none'")
    spath = _scenario_path(scenario)
    s = load_scenario(spath)
    if seed is not None:
        s = s.model_validate({**s.model_dump(mode="json"), "seed": seed})
    p = runner.prepare(s)
    result, _ = runner.simulate(p, s, policy)
    records = list(result.records)[:max_events] if max_events else list(result.records)
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    origin = {"scenario_id": s.scenario_id, "seed": s.seed, "policy": policy, "fingerprint": p.fingerprint}
    recipients = sorted({r for ev in p.events.values() for r in ev.derived.routing.recipients})
    behaviors = dict(behaviors or {})
    unknown = sorted(set(behaviors) - set(recipients))
    if unknown:
        raise ValueError(f"failure injection for unknown recipients: {unknown}")

    rx = MockReceiver({}, {})
    with LocalServer(rx.app()) as srv:
        if config is None:
            eps = []
            for i, rcp in enumerate(recipients):
                name = f"r{i}"
                rx.secrets[name] = signing.new_secret()   # per run, in memory only
                rx.behaviors[name] = behaviors.get(rcp, "ok")
                eps.append(Endpoint(recipient=rcp, url=srv.url(f"/hooks/{name}"), secret=rx.secrets[name]))
            config = DeliveryConfig(endpoints=eps, retry=retry, breaker=breaker or BreakerConfig())
            receiver = {"mode": "built_in_mock_receiver", "bind": "127.0.0.1", "endpoints": len(eps)}
        else:
            receiver = {"mode": "delivery_config", "endpoints": len(config.endpoints), "loopback_only": True}
        store = DeliveryStore(store_path)
        svc = DeliveryService(store, config, p.policy)
        try:
            for r in records:
                projected = project_space_hop(p.events[r.event_id], r, p.epoch)
                if projected is not None:
                    svc.enqueue_event(projected, origin=origin)
            _drain(svc, outage_s if recover else max_wait_s, window=recover)
            if recover:
                for name in list(rx.behaviors):
                    rx.behaviors[name] = "ok"
                for d in store.list_deliveries():
                    if d["status"] in ("failed", "dead_letter") and d["payload"] is not None:
                        svc.redrive(d["delivery_id"], reason="e2e-replay --recover: endpoint restored",
                                    actor="e2e-replay", force_gone=d["status"] == "dead_letter")
                _drain(svc, max_wait_s)
            acks = 0
            if ack == "all":
                for r in records:
                    ev = store.get_event(r.event_id)
                    if ev is not None and ev.lifecycle.state is S.WORKFLOW_ENTERED:
                        svc.acknowledge(ev.event_id, ev.derived.routing.recipients[0], note="e2e-replay")
                        acks += 1
            timeline = build_timeline(scenario_id=s.scenario_id, seed=s.seed, policy=policy,
                                      run_fingerprint=p.fingerprint, epoch=p.epoch, records=records,
                                      events=p.events, store=store)
            doc = json.loads(timeline.model_dump_json())
            timeline = validate_timeline(doc)
            audit = store.verify_audit()
            receiver["accepted"] = rx.stats["accepted"]
            receiver["duplicates"] = rx.stats["duplicates"]
            receiver["requests"] = rx.stats["requests"]
            receiver["workflow_items"] = sum(len(v) for v in rx.inbox.values())
        finally:
            svc.close()

    files = {"timeline.json": out_dir / "timeline.json", "timeline.csv": out_dir / "timeline.csv"}
    # LF on every OS, so the committed files match the hashes in the manifest.
    files["timeline.json"].write_text(json.dumps(doc, indent=1, sort_keys=True) + "\n", encoding="utf-8",
                                      newline="\n")
    files["timeline.csv"].write_text(to_csv(timeline), encoding="utf-8", newline="\n")
    deliveries = [d for e in timeline.events if e.ground for d in e.ground.deliveries]
    counts = {
        "records": len(records),
        "events_by_outcome": dict(sorted((k, v) for k, v in timeline.counts.items() if k != "events")),
        "space": {"downlinked": sum(1 for e in timeline.events if e.space.simulator_status == "delivered"),
                  "not_downlinked": sum(1 for e in timeline.events if e.space.simulator_status != "delivered")},
        "ground": {"deliveries": len(deliveries),
                   "by_status": dict(sorted({st: sum(1 for d in deliveries if d.status == st)
                                             for st in {d.status for d in deliveries}}.items())),
                   "attempts": sum(len(d.attempts) for d in deliveries),
                   "breaker_deferrals": sum(d.breaker_deferrals for d in deliveries),
                   "redrives": sum(len(d.redrives) for d in deliveries)},
        "acknowledgments": acks,
    }
    inputs = [InputFile(path=_rel(spath), sha256=_sha_file(spath)),
              InputFile(path=_rel(POC_ROOT / s.priority_policy), sha256=_sha_file(POC_ROOT / s.priority_policy))]
    ds = getattr(s.workload, "dataset_path", None)
    if ds:
        inputs.append(InputFile(path=_rel(POC_ROOT / ds), sha256=_sha_file(POC_ROOT / ds)))
    for sch in ("event_object.v0.1.0.schema.json", "e2e_timeline.v1.0.schema.json"):
        inputs.append(InputFile(path=_rel(POC_ROOT / "schemas" / sch), sha256=_sha_file(POC_ROOT / "schemas" / sch)))
    space_hash = space_section_sha256(timeline)
    manifest = RunManifest(
        run_id=f"e2e-{space_hash[:12]}-{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')}",
        generated_at=iso(datetime.now(timezone.utc)), package_version=__version__,
        event_schema_version=EVENT_SCHEMA_VERSION, timeline_schema_version=TIMELINE_SCHEMA,
        scenario_id=s.scenario_id, seed=s.seed, policy=policy, run_fingerprint=p.fingerprint, epoch=iso(p.epoch),
        inputs=inputs, receiver=receiver, retry=config.retry.model_dump(), breaker=config.breaker.model_dump(),
        failure_injection=behaviors, recover=recover,
        outage_window_s=outage_s if recover else None, ack=ack, max_events=max_events, counts=counts,
        audit={k: v for k, v in audit.items() if k != "head_hash"},
        outputs={n: _sha_file(f) for n, f in files.items()}, space_section_sha256=space_hash,
        evidence_labels={"space": SPACE_EVIDENCE, "ground": GROUND_EVIDENCE, "parameters": "CONTROLLED_ASSUMPTION",
                         **({"input_data": "PUBLIC_DATA_REPLAY"} if ds else {})},
        limitations=[
            "Space hop: deterministic simulation under CONTROLLED_ASSUMPTION parameters; not a mission measurement.",
            "Ground hop: local loopback HTTP to a mock receiver on this machine; not a real endpoint or network.",
            "No duration across the simulated and wall-clock bases is computed; only their ordering is checked.",
            "A redriven delivery can succeed while its Event Object stays 'failed' (never reopened).",
        ])
    files["manifest.json"] = out_dir / "manifest.json"
    files["manifest.json"].write_text(manifest.model_dump_json(indent=1) + "\n", encoding="utf-8", newline="\n")
    files["summary.md"] = out_dir / "summary.md"
    files["summary.md"].write_text(summary_markdown(manifest), encoding="utf-8", newline="\n")
    return ReplayResult(timeline=timeline, manifest=manifest, files=files)


def summary_markdown(m: RunManifest) -> str:
    c = m.counts
    lines = [f"# E2E replay {m.scenario_id} (seed {m.seed}, policy {m.policy})", "",
             "Space hop: MEASURED_SIMULATION_RESULT (simulated basis, CONTROLLED_ASSUMPTION parameters). "
             "Ground hop: LOCAL_MEASUREMENT (wall clock, loopback mock receiver). Not a mission, flight or TAS "
             "measurement; no cross-basis latency.", "",
             f"* Run `{m.run_id}`; fingerprint `{m.run_fingerprint}`; space section sha256 `{m.space_section_sha256}`",
             f"* Records: {c['records']}; downlinked (simulated): {c['space']['downlinked']}; "
             f"not downlinked: {c['space']['not_downlinked']}",
             f"* Ground deliveries: {c['ground']['deliveries']} {c['ground']['by_status']}; attempts "
             f"{c['ground']['attempts']}; breaker deferrals {c['ground']['breaker_deferrals']}; redrives "
             f"{c['ground']['redrives']}",
             f"* Acknowledgments: {c['acknowledgments']}",
             f"* Outcomes: {c['events_by_outcome']}",
             f"* Failure injection: {m.failure_injection or 'none'}; recover: {m.recover} "
             f"(outage window {m.outage_window_s} s)",
             f"* Audit chain valid: {m.audit.get('valid')} ({m.audit.get('entries')} entries)", ""]
    return "\n".join(lines)


def manifest_json_schema() -> dict:
    return RunManifest.model_json_schema()
