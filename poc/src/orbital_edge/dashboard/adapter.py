"""Read-only adapters from generated evidence to dashboard view models (Issue #5).

Nothing here computes a metric. Values are taken from generated artefacts as they are:
- run outputs ``reports/runs/<scenario>/<run_id>/{manifest,metrics}.json``. The comparison rows
  reuse ``experiments.report.ROWS`` and ``_fmt``, so the dashboard table cannot diverge from the
  committed ``comparison.md``;
- the Phase 5 sweep ``reports/phase5/{sweep_manifest,paired_comparisons}.json``
  (``phase5-results/1.0``). Paired labels and deltas are shown as generated;
- an ``e2e-timeline/1.0`` file (``bridge.timeline``), checked with ``validate_timeline``. Its values
  are shown as given; the dashboard adds no duration and never combines the two time bases.
  If an ``e2e-run-manifest/1.0`` (``manifest.json``) sits next to the timeline and records the sha256 of
  this very timeline file, its counts and audit verification are shown as given; otherwise it is ignored
  and the reason is displayed;
- the ``hypothesis`` text of a scenario, read from the committed scenario file
  ``poc/scenarios/<scenario_id>.json`` (shown as written; the run manifest's ``scenario_sha256`` is not a
  hash of that file, so no hash claim is made for it).
Every artefact is identified by its path relative to the repository and its sha256.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from pathlib import Path

from orbital_edge.bridge.timeline import Timeline, TimelineError, validate_timeline
from orbital_edge.experiments.report import ROWS, _fmt

PHASE5_SCHEMA = "phase5-results/1.0"
RUN_MANIFEST_SCHEMA = "e2e-run-manifest/1.0"
# Paired comparisons shown in the Baseline Comparison view (subject is always orbital_edge).
COMPARATORS = ("priority_only", "fifo")
SWEEP_METRICS = ("sla_overall", "sla_macro_by_level", "sla_L1", "sla_L2", "sla_L3", "sla_L4",
                 "crit_wait_p95_censored_lb_s", "lowest_never_transmitted", "wasted_bytes")


class EvidenceError(ValueError):
    """A generated artefact is missing or does not have the expected contract."""


@dataclass(frozen=True)
class Source:
    path: str  # relative to the repository root, forward slashes
    sha256: str


@dataclass
class RunView:
    manifest: dict
    policies: list[str]
    rows: list[tuple[str, dict[str, str]]]  # (row label, {policy: formatted value})
    sources: list[Source] = field(default_factory=list)
    hypothesis: str | None = None           # as written in poc/scenarios/<id>.json, if that file is present
    scenario_path: str | None = None


@dataclass
class SweepView:
    manifest: dict
    cells: list[str]
    labels: dict[tuple[str, str, str], dict]  # (cell, metric, comparator) -> paired row as generated
    adverse: list[dict]                       # rows labelled "worse" for orbital_edge vs COMPARATORS
    sources: list[Source] = field(default_factory=list)


@dataclass
class TimelineView:
    timeline: Timeline
    events: list  # TimelineEvent, in queue order (see ``queue_order``)
    sources: list[Source] = field(default_factory=list)
    run_manifest: dict | None = None        # e2e-run-manifest/1.0 matching this timeline file, if any
    manifest_note: str = ""                 # why no run manifest is shown (absent / does not match)


def _source(path: Path, root: Path) -> Source:
    return Source(path.resolve().relative_to(root.resolve()).as_posix(),
                  hashlib.sha256(path.read_bytes()).hexdigest())


def _source_or_name(path: Path, root: Path | None) -> Source:
    """Like ``_source`` but never exposes a local absolute path: outside ``root`` only the file name is shown."""
    try:
        return _source(path, root) if root is not None else Source(path.name, hashlib.sha256(path.read_bytes()).hexdigest())
    except ValueError:
        return Source(path.name, hashlib.sha256(path.read_bytes()).hexdigest())


def _json(path: Path) -> dict:
    if not path.is_file():
        raise EvidenceError(f"missing generated artefact: {path.name}")
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise EvidenceError(f"{path.name}: not valid JSON ({exc.msg})") from exc


def load_run(run_dir: Path, root: Path) -> RunView:
    man_p, met_p = run_dir / "manifest.json", run_dir / "metrics.json"
    manifest, results = _json(man_p), _json(met_p)
    for key in ("run_id", "scenario_id", "disclaimer", "policies"):
        if key not in manifest:
            raise EvidenceError(f"{man_p.name}: missing '{key}'")
    policies = [p for p in manifest["policies"] if p in results]
    rows = [(label, {p: _fmt(fn(results[p]["metrics"])) for p in policies}) for label, fn in ROWS]
    hypothesis, scenario_path = None, None
    scen = root / "poc" / "scenarios" / f"{manifest['scenario_id']}.json"
    if scen.is_file():
        try:
            hypothesis = json.loads(scen.read_text(encoding="utf-8")).get("hypothesis")
            scenario_path = scen.resolve().relative_to(root.resolve()).as_posix()
        except (json.JSONDecodeError, ValueError):
            hypothesis, scenario_path = None, None
    return RunView(manifest, policies, rows, [_source(man_p, root), _source(met_p, root)], hypothesis, scenario_path)


def load_sweep(phase5_dir: Path, root: Path) -> SweepView:
    man_p, pc_p = phase5_dir / "sweep_manifest.json", phase5_dir / "paired_comparisons.json"
    manifest, paired = _json(man_p), _json(pc_p)
    if paired.get("schema_version") != PHASE5_SCHEMA:
        raise EvidenceError(f"{pc_p.name}: expected {PHASE5_SCHEMA}, got {paired.get('schema_version')}")
    labels, cells = {}, []
    for r in paired["rows"]:
        if r["subject"] != "orbital_edge" or r["comparator"] not in COMPARATORS:
            continue
        if r["cell_id"] not in cells:
            cells.append(r["cell_id"])
        labels[(r["cell_id"], r["metric"], r["comparator"])] = r
    adverse = [r for r in paired["rows"]
               if r["subject"] == "orbital_edge" and r["comparator"] in COMPARATORS and r["label"] == "worse"]
    return SweepView(manifest, sorted(cells), labels, adverse, [_source(man_p, root), _source(pc_p, root)])


def latest_runs(runs_dir: Path) -> list[Path]:
    """One run directory per scenario: the committed run whose manifest lists the most policies
    (ties: lexicographically last run id). Selection only; no data is changed."""
    out = []
    for scen in sorted(p for p in runs_dir.iterdir() if p.is_dir()):
        runs = [r for r in sorted(scen.iterdir()) if (r / "manifest.json").is_file() and (r / "metrics.json").is_file()]
        if runs:
            out.append(max(runs, key=lambda r: (len(_json(r / "manifest.json")["policies"]), r.name)))
    return out


def queue_order(event) -> tuple:
    """Deterministic Event Queue order: priority level (1 = most urgent), then the simulated SLA
    deadline as given (ISO UTC strings of one basis sort chronologically), then event id. Ordering only."""
    return event.priority_level, event.space.sla_deadline, event.event_id


def load_timeline(path: Path, root: Path | None = None) -> TimelineView:
    """Read one ``e2e-timeline/1.0`` JSON file and validate it (``EvidenceError`` if missing or invalid)."""
    doc = _json(path)
    try:
        t = validate_timeline(doc)
    except TimelineError as exc:
        raise EvidenceError(f"{path.name}: not a valid e2e-timeline/1.0 document: {exc}") from exc
    sources = [_source_or_name(path, root)]
    manifest, note = _sibling_manifest(path, sources[0].sha256, root, sources)
    return TimelineView(t, sorted(t.events, key=queue_order), sources, manifest, note)


def _sibling_manifest(timeline_path: Path, timeline_sha: str, root: Path | None, sources: list) -> tuple[dict | None, str]:
    """The ``e2e-run-manifest/1.0`` next to the timeline, used only if it names this exact file (sha256)."""
    mp = timeline_path.with_name("manifest.json")
    if not mp.is_file():
        return None, "no run manifest next to the timeline"
    try:
        m = json.loads(mp.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return None, "the run manifest next to the timeline is not valid JSON"
    if m.get("schema_version") != RUN_MANIFEST_SCHEMA or not isinstance(m.get("counts"), dict):
        return None, f"the manifest next to the timeline is not {RUN_MANIFEST_SCHEMA}"
    if (m.get("outputs") or {}).get("timeline.json") != timeline_sha:
        return None, "the run manifest does not record the sha256 of this timeline file (ignored)"
    sources.append(_source_or_name(mp, root))
    return m, ""
