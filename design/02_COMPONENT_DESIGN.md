# 02 — Component Design

> Draft for internal review (2026-10-14), AI-assisted; requires human review. Paths relative to `poc/src/orbital_edge/`.

The brief's suggested `poc/backend`, `poc/simulator`, `poc/policies` folders are realised as sub-packages of one importable package (`orbital_edge`) to avoid generic top-level module names; configuration folders (`poc/policies`, `poc/scenarios`, `poc/schemas`, `poc/datasets`) sit beside it.

| Component | Module(s) | Responsibility | Inputs → Outputs | Must not |
|---|---|---|---|---|
| Event contract | `events/model.py` | Pydantic models for DetectionInput and Event Object v0.1; validators for timestamps, geometry, confidence, lifecycle, simulation consistency | dict ↔ model | Contain business rules |
| Lifecycle | `events/lifecycle.py` | Allowed transitions, terminal/complete states | state list → ok / `LifecycleError` | — |
| Canonical / IDs | `events/canonical.py` | `oe-c14n-v1`, sha256, uuid5 event IDs, trace IDs, core hash, `unit_interval` deterministic draws | values → strings/floats | Use global RNG |
| Factory | `events/factory.py` | Ingest checks (V01–V04), build Event Object, finalize size + integrity, verify integrity | DetectionInput + policy + time → `IngestResult` (event or rejection) | Read clocks itself (time is injected) |
| CloudEvents mapping | `events/cloudevents.py` | Envelope mapping | Event Object → dict | Claim certification |
| Priority rules | `policies/priority_rules.py` | Load/validate versioned rule file; evaluate level + reason codes; watch zones; aging spec | DetectionInput → (level, codes) | Evaluate arbitrary expressions |
| Scheduling policies | `policies/scheduling.py` | `fifo`, `priority_only`, `orbital_edge`, `edf` behind `select(queue, now_ms, link)` | queue snapshot → chosen entry | Mutate entries; change sizes/capacity |
| Simulator | `simulator/engine.py`, `simulator/types.py` | Effective windows (outages), deterministic replay, partial/restart, failures, expiry, handoff | SimEvents + windows + models + policy → `SimResult` | Perform I/O; read clocks |
| Scenario | `experiments/scenario.py` | Scenario schema (workload, contact plan, outages, link, handoff, policies) | JSON → `Scenario` | — |
| Mission profiles | `experiments/mission_profile.py` | L2/L3 parameter records with sourcing rules; `missing_required()` | JSON → `MissionProfile` | Fill missing values |
| Runner | `experiments/runner.py` | Prepare shared inputs, SLA feasibility, fingerprints, run policies, lifecycle projection, completeness metrics, manifest, outputs | Scenario → result dict (+ files) | Mix policies' inputs |
| Metrics | `experiments/metrics.py` | KPI formulas (spec/05) | `SimResult` → dict | Fill missing values with 0 |
| Invariants | `experiments/invariants.py` | I1–I7 checks | `SimResult` → dict | — |
| Report | `experiments/report.py` | Markdown comparison generated from metrics | result → markdown | Contain numbers not computed |
| Ingest adapters | `ingest/firms.py`, `ingest/synthetic.py` | FIRMS CSV → DetectionInput (verbatim source, scheme-faithful confidence); seeded synthetic detections labelled `synthetic` | file / config → detections or row errors | Guess unknown codes; present synthetic as public |
| API | `api/app.py` | HTTP surface (design/04) | HTTP ↔ contract | Use simulated time |
| CLI | `cli.py` | `list-scenarios`, `run`, `run-all`, `export-schemas`, `validate-policy` | args → files/exit code | — |
| Tools | `poc/tools/derive_firms_subset.py` | Reproducible regional subsets with provenance | raw CSV → subset + sidecar | Modify raw file |

## Key interfaces

```python
# policies/scheduling.py
class SchedulingPolicy(Protocol):
    name: str; version: str
    time_invariant_key: bool          # True → engine may use a heap (same result)
    def sort_key(self, entry: QueueEntry, now_ms: int, link: LinkView) -> tuple: ...
    def select(self, queue: Sequence[QueueEntry], now_ms: int, link: LinkView) -> QueueEntry: ...

# simulator/engine.py
def run(events, windows, outages, link: LinkModel, handoff: HandoffModel, policy, *, seed: int, horizon_ms: int) -> SimResult

# events/factory.py
def build_event(d: DetectionInput, policy: PriorityPolicy, *, ingestion_time: Timestamp,
                simulation: SimulationContext | None = None) -> IngestResult

# experiments/runner.py
def run_scenario(s: Scenario, *, poc_root: Path = POC_ROOT, out_dir: Path | None = None) -> dict
```

Adding a new policy: implement `sort_key` (and optionally an optimized `select` with an equality test against `min(sort_key)`), register in `make_policy`, add the name to `Scenario.policies` literal. Adding a source: write an adapter producing `DetectionInput`, a confidence scheme if new, and a public-data test on a pinned snapshot.
