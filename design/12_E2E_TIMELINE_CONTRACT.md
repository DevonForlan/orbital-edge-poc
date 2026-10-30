# 12 — `e2e-timeline/1.0`: end-to-end timeline data contract (Issue #4)

> **Status:** contract and builder implemented (`poc/src/orbital_edge/bridge/timeline.py`, JSON Schema `poc/schemas/e2e_timeline.v1.0.schema.json`). The CLI export (`e2e-replay`, slice 4.3) writes it. AI-assisted; requires human review.
> **Evidence:**
> - The space section is a MEASURED_SIMULATION_RESULT under CONTROLLED_ASSUMPTION parameters.
> - The ground section is a LOCAL_MEASUREMENT of a loopback webhook run.
> - Neither is a mission, flight or TAS measurement.

## 1. Purpose
One record per simulated event, joining:
- the **space hop**: detection → link queue → downlink, from the deterministic simulator, basis `simulated`;
- the **ground hop**: bridged enqueue → webhook attempts → workflow → acknowledgment, from the Event Delivery Service, basis `wall_clock`.

The dashboard (#5) and the validation package (#6) read this artefact. They never recompute simulation results.

## 2. Time-basis rule (owner decision D5 = A)
- Every timestamp belongs to exactly one section. Every duration is computed **inside** one section, from timestamps of that section's basis only:
  - `space.availability_to_delivery_s` (simulated − simulated);
  - `ground.enqueue_to_workflow_s` and `ground.workflow_to_ack_s` (wall clock − wall clock).
- **There is no space-to-ground, end-to-end or detection-to-workflow latency.** `validate_timeline` rejects any field whose name contains `space_to_ground`, `end_to_end`, `detection_to_workflow` or `cross_basis`.
- The only cross-basis rule is **ordering**: the simulated downlink must not end after the wall-clock ground start (`space.delivery_completion_time ≤ ground.enqueued_at`). The bridge refuses such an event (`check_ground_start_order`), and the validator rejects such a document.

## 3. Document
| Field | Type | Meaning |
|---|---|---|
| `schema_version` | `"e2e-timeline/1.0"` | contract version |
| `disclaimer` | string | fixed evidence statement |
| `evidence_labels` | object | `space: MEASURED_SIMULATION_RESULT`, `ground: LOCAL_MEASUREMENT`, `parameters: CONTROLLED_ASSUMPTION` |
| `run` | object | `scenario_id`, `seed`, `policy`, `run_fingerprint` (fairness fingerprint of the prepared inputs), `epoch` (simulation epoch, ISO UTC), `ground_run` (whether a delivery store was joined) |
| `counts` | object | `events` plus one count per outcome present |
| `events[]` | array | one entry per simulator record, in simulator record order |

## 4. Event entry
| Field | Meaning |
|---|---|
| `event_id` | Event Object id (v0.1.0) |
| `priority_level`, `priority_label` | from `derived.priority` |
| `sla_class`, `sla_target_s` | from `derived.sla` (controlled simulation target, not a contract term) |
| `outcome` | see §5 |
| `space` | §6 |
| `ground` | §7, or `null` when the event was not downlinked or not bridged |
| `provenance` | `data_origin` (`public` / `synthetic`), `provider`, `dataset`, `record_key`, `priority_policy` (`id@version`), `event_schema_version`, `core_sha256` (Event Object integrity hash) |

## 5. Outcomes
| Outcome | Meaning |
|---|---|
| `not_downlinked` | the simulator record ended `failed`, `expired_dropped` or `undelivered_at_horizon`. The event is **kept**, with no ground section |
| `downlinked` | the space hop ended `delivered`; the ground hop has not run or has not finished |
| `delivered_to_workflow` | every routed recipient accepted (Event Object `workflow_entered`) |
| `acknowledged` | a routed recipient acknowledged (Event Object `acknowledged`) |
| `failed` | the ground hop ended without success and no delivery is dead-lettered (Event Object `failed`) |
| `dead_letter` | as `failed`, with at least one delivery dead-lettered (HTTP 410) |

## 6. `space` (basis `simulated`)
| Field | Meaning |
|---|---|
| `simulator_status` | `delivered` / `failed` / `expired_dropped` / `undelivered_at_horizon` |
| `availability_time` | simulated availability (observation + controlled offset) |
| `sla_deadline` | SLA deadline |
| `queue_entry_time`, `transmission_start_time`, `delivery_completion_time` | the projected space hop (`null` if not downlinked) |
| `link_attempts`, `partial_interruptions` | simulator counts |
| `availability_to_delivery_s` | completion − availability, both simulated |
| `within_sla` | completion ≤ deadline (only when the deadline is also simulated) |

## 7. `ground` (basis `wall_clock`)
| Field | Meaning |
|---|---|
| `enqueued_at` | earliest delivery row creation |
| `deliveries[]` | `delivery_id`, `recipient`, `status`, `created_at`, `delivered_at`, `attempts[]` (`attempt_no`, `started_at`, `finished_at`, `outcome`, `http_status`), `breaker_deferrals`, `half_open_probes`, `redrives[]` (from `delivery_redrive_requested` audit entries) |
| `workflow_entry_time`, `acknowledgment_time` | Event Object ground outcome times |
| `acknowledgments` | number of acknowledgment rows |
| `enqueue_to_workflow_s`, `workflow_to_ack_s` | wall clock − wall clock |
| `audit_seqs` | sequence numbers of this event's audit entries (verify with `verify_audit()`) |

## 8. Validation (`validate_timeline`)
- strict model (unknown fields rejected) plus the JSON Schema;
- unique `event_id` and unique `delivery_id`;
- attempt numbers consecutive from 1; attempt times in order;
- space times in order, and ground times in order;
- acknowledgment only after workflow entry;
- `not_downlinked` has no downlink and no ground section;
- the cross-basis ordering rule (§2), with no cross-basis field names;
- `counts.events` equals the number of entries.

## 9. CSV
- One row per event; the columns are `CSV_COLUMNS`.
- Every time or duration column is prefixed `space_` (simulated) or `ground_` (wall clock), with an explicit `space_basis` / `ground_basis` column.
- Empty cells mean "not applicable".

## 10. Determinism
- For fixed inputs (scenario, seed, policy, code), the space section and every field derived from the simulator are byte-identical across runs (tested).
- Ground fields are wall-clock measurements of a local run and differ between runs by nature. Their structure and ordering rules still hold.

## 11. Producer: `cli e2e-replay` (slices 4.3 / 4.4b)

```powershell
cd poc
.\.venv\Scripts\python -m orbital_edge.cli e2e-replay S01 S10                     # -> ..\reports\e2e\<id>\
.\.venv\Scripts\python -m orbital_edge.cli e2e-replay S02 --out ..\reports\e2e\failure_recovery `
    --behavior workflow:duty-officer-alerts=always:503 --behavior workflow:batch-archive=gone --breaker --recover
```

`bridge/replay.py` runs the unchanged simulator for one policy, projects every record (`project_space_hop`), hands the downlinked events to a real `DeliveryService` via `enqueue_event`, and delivers them over loopback HTTP to a mock receiver started for the run on 127.0.0.1 (per-run in-memory secrets, never written), or to the loopback endpoints of `--config`. Options:
- `--behavior recipient=behaviour`: failure injection (`fail:N:STATUS`, `always:STATUS`, `gone`, `slow:S`, `retry_after:N:S`);
- `--breaker`: enables the breaker with replay settings (threshold 3, open 1 s, max 5 s; CONTROLLED_ASSUMPTION);
- `--recover`: after an outage window (`--outage-seconds`, default 5), restores every endpoint and redrives the failed / dead-lettered deliveries; pending ones (retrying, or deferred by an open breaker) continue;
- `--ack all|none`, `--max-events N`, `--store FILE`, `--seed N`, `--policy P`.

Retry for replay runs: 5 attempts, backoff 0.05 s × 2ⁿ ≤ 1 s (CONTROLLED_ASSUMPTION, so a loopback run finishes in seconds). Without `--recover`, a persistent outage behind an open breaker cannot drain and the run stops with a clear `TimeoutError`.

Outputs per scenario: `timeline.json` (validated by `validate_timeline` before writing), `timeline.csv`, `manifest.json` (`e2e-run-manifest/1.0`, schema `poc/schemas/e2e_run_manifest.v1.0.schema.json`: repo-relative inputs with sha256, receiver mode, retry / breaker config, failure injection, counts, audit verification, output hashes, `space_section_sha256`, evidence labels, limitations; no machine paths, no secrets) and `summary.md`. `export-schemas` now also writes both report schemas (LF line endings on every OS).

**Reproducibility.** `space_section_sha256` covers only the simulated part and is identical across runs (tested); the ground part is a fresh local wall-clock measurement of each run.

**Committed evidence runs** (`reports/e2e/`; the S10 and S02 timelines are 16 MB / 1.5 MB and stay local, their hashes are in the manifests):

| Run | Scenario | Records | Downlinked / not (simulated) | Ground deliveries | Attempts | Breaker deferrals | Redrives | Acks | Audit valid | Space sha256 |
|---|---|---|---|---|---|---|---|---|---|---|
| Happy path | `S01_normal_workload` seed 20261014 | 150 | 150 / 0 | 157 {'delivered': 157} | 157 | 0 | 0 | 150 | True | `ca1f1de27b38` |
| Public FIRMS replay | `S10_public_dataset_replay` seed 20261014 | 7585 | 6846 / 739 | 6846 {'delivered': 6846} | 6846 | 0 | 0 | 6846 | True | `0ef35daec6fe` |
| Failure / recovery (duty 503 always, archive 410, breaker, recover) | `S02_congestion` seed 20261014 | 1500 | 881 / 619 | 982 {'delivered': 982} | 1195 | 199 | 209 | 672 | True | `086b39f73380` |

In the failure / recovery run, every delivery ends `delivered` after recovery (its ground attempt and breaker-deferral counts are wall-clock dependent and vary between runs; the space part and the delivery, redrive and ack counts are stable); events whose delivery had failed before the redrive keep the Event Object outcome `failed` (never reopened, owner decision D3 = A) while their deliveries show the redrive. The dashboard renders `reports/e2e/S01/timeline.json` with `python -m orbital_edge.dashboard --timeline ..\reports\e2e\S01\timeline.json` (#5).
