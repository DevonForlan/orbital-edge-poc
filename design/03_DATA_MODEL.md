# 03 — Data Model

> Draft for internal review (2026-10-14), AI-assisted; requires human review. Normative definitions are the code and the exported JSON Schemas in `poc/schemas/`. "Implemented as" names the authoritative artefact.

| Entity | Implemented as | Schema file | Persistence (v0.1) |
|---|---|---|---|
| Detection Input | `events.model.DetectionInput` | `detection_input.v0.1.0.schema.json` | API request body; not stored |
| Event Object | `events.model.EventObject` | `event_object.v0.1.0.schema.json` | API in-memory store; samples in run outputs |
| Policy Configuration | `policies.priority_rules.PriorityPolicy` | `priority_policy.v0.1.0.schema.json` | `poc/policies/*.json` (versioned files) |
| Scenario Configuration | `experiments.scenario.Scenario` | `scenario.v0.1.0.schema.json` | `poc/scenarios/S*.json` |
| Mission Profile | `experiments.mission_profile.MissionProfile` | `mission_profile.v0.1.0.schema.json` | `poc/scenarios/mission_profiles/*.json` |
| Queue Entry | `simulator.types.QueueEntry` (dataclass) | — (internal) | In-memory during a run |
| Delivery Record | `simulator.types.DeliveryRecord` | — (JSON output) | `records_<policy>.json` |
| Workflow Record | Fields of `DeliveryRecord` (`workflow_entry_ms`, `ack_ms`, `webhook_attempts`, `webhook_status`) + Event Object lifecycle | — | as above |
| Experiment Run | manifest dict from `runner.run_scenario` | — (JSON output) | `manifest.json` |
| Metric Result | dict from `metrics.compute_metrics` + completeness + invariants | — (JSON output) | `metrics.json`, `comparison.md` |
| Source Registry | `research/04_SOURCE_REGISTER.md` + dataset `*.provenance.json` sidecars | — | Files |

## 1. Detection Input

```text
DetectionInput {
  source: SourceReference{provider, dataset, product_version?, record_key, retrieval_uri?, retrieved_at?,
                          license_note?, data_origin: public_dataset|synthetic|partner_provided}
  source_native: {record_format, attributes{str → scalar|null}}
  observation_time: UTC datetime          // source-stated
  longitude, latitude: float
  confidence: Confidence (discriminated by scheme)
  attributes: {frp_mw?, brightness_k?, brightness_field?, day_night?, platform?, instrument?}
  evidence: EvidenceRef[]                  // optional; default source-record URN
  detection_method_note?: str
}
```

## 2. Event Object
See `spec/03_EVENT_OBJECT_CONTRACT.md` (normative field tables).

## 3. Policy Configuration

```text
PriorityPolicy {
  policy_id, policy_version (semver), nature: "controlled_assumption", description,
  levels[]: {level, label, sla_class, sla_target_s},
  rules[]: {code R##_NAME, level, when: Conditions, description},
  default_rule_code, default_level,
  watch_zones[]: {zone_id, bbox[4], origin, note?},
  recipients_by_level: {"1": [..], ...},
  aging: {step_s, max_promotion_levels, floor_level}
}
Conditions { confidence_category_in?, confidence_percent_gte?, frp_mw_gte?, in_watch_zone?, day_night_in? }
```

## 4. Scenario Configuration

```text
Scenario {
  scenario_id "S##_name", title, hypothesis,
  baseline_level: L1_controlled_simulation | L2_public_mission_profile | L3_tas_operational,
  parameter_origin: controlled_assumption | public_mission_profile | tas_input,
  epoch: datetime | "first_observation_hour", horizon_s, seed, repeat_runs,
  availability_offset_s, inline_evidence_bytes,
  workload: Synthetic{count, arrival{process, start_s, end_s}, region_bbox, confidence_weights,
                      frp_mw_choices, watch_zone_fraction, day_fraction, injections[]}
          | PublicReplay{adapter: firms_csv, dataset_path, max_records?},
  contact_plan: Periodic{first_start_s, period_s, duration_s, count, rate_bps} | Explicit{windows[]},
  outages[]: {start_s, end_s, reason},
  link: {per_message_overhead_bytes, partial_transmission, failure_probability, max_attempts, expired_handling},
  handoff: {ground_processing_ms, webhook_failure_probability, webhook_max_attempts, webhook_retry_backoff_ms, ack_delay_ms},
  priority_policy: path, mission_profile?: path,
  policies[]: fifo|priority_only|orbital_edge|edf, demote_unmeetable, critical_level, notes[]
}
```

## 5. Mission Profile

```text
MissionProfile { profile_id, baseline_level (L2|L3), mission, description, notes[],
  parameters{name → ParameterRecord{value?, unit?, definition,
             status: verified_public_fact|source_document_claim|to_be_obtained|tas_input_required,
             source_ids[], applicability?, required_for_simulation}} }
```
Validation: sourced status ⇒ value and ≥1 source id; unobtained status ⇒ value must be null.

## 6. Queue Entry (runtime)

```text
QueueEntry { event: SimEvent{event_id, available_at_ms, size_bytes, priority_level, deadline_ms?},
             remaining_bytes, queue_entry_ms, attempts, partial_interruptions, bytes_transmitted,
             first_tx_start_ms? }
LinkView   { rate_bps, window_end_ms }      // what a policy may know at a decision
```

## 7. Delivery Record (incl. workflow fields)

```text
DeliveryRecord { event_id, priority_level, size_bytes, available_at_ms, deadline_ms?,
  queue_entry_ms?, first_tx_start_ms?, completed_ms?,
  status: delivered | failed | expired_dropped | undelivered_at_horizon,
  attempts, partial_interruptions, bytes_transmitted,
  workflow_entry_ms?, ack_ms?, webhook_attempts, webhook_status: acknowledged | webhook_failed | not_applicable }
```

## 8. Experiment Run (manifest)

```text
{ run_id = "run-" + sha256(manifest)[:12], scenario_id, title, baseline_level, parameter_origin,
  measurement: "simulated", code_version, code_sha256, python, platform_family, seed, epoch,
  input_fingerprint_sha256, scenario_sha256, priority_policy, policies[],
  events_accepted, events_rejected, adapter_errors, data_origins{}, sla_feasibility_by_contact_plan{},
  disclaimer }
```

## 9. Metric Result

Per policy: `{policy{name, version, params?}, metrics{measurement, events_total, status_counts, delivered_events,
overall{queue_wait_s, contention_wait_s, delivery_latency_s, sla, events, delivered, never_transmitted},
critical{…}, by_level{level → …}, max_backlog_events, max_backlog_bytes, transmitted_bytes,
delivered_payload_bytes, offered_capacity_bytes, link_utilization, workflow_entry_latency_s, webhook{…},
starvation{…}, lifecycle_completeness, provenance_completeness, repeatability{runs, identical, records_sha256},
invariants{all_passed, checks{}}}}`. Distribution blocks are `{n, p50, p95, max, mean}`.

## 10. Source Registry

* Research sources: `research/04_SOURCE_REGISTER.md` (IDs A-, B-, C-, D-, E-, P-).
* Dataset provenance sidecar (`<file>.provenance.json`): `dataset, instrument, provider, product, retrieval_uri, retrieved_at, sha256, rows, license_note, caveats[]`, and for derived files `derived_from{file, sha256}`, `derivation{tool, bbox, label, rule}`.
* Mission-profile parameters reference register IDs in `source_ids`.
