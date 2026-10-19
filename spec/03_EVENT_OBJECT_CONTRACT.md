# 03 — Event Object Contract v0.1 (schema_version "0.1.0")

> Draft for internal review (2026-10-14), AI-assisted; requires human review. **Normative implementation:** `poc/src/orbital_edge/events/model.py`. **Normative JSON Schema (2020-12):** `poc/schemas/event_object.v0.1.0.schema.json` (generated; a test fails if code and committed schema diverge). This contract is illustrative for the selected use case and will be refined with domain input; it does not claim conformance to CloudEvents, STAC, CAP, OGC or W3C PROV.

## 1. Design rules

1. **Four attribute classes are physically separated:** `source_native` (verbatim), `normalized` (same meaning, common shape), `derived` (computed by Orbital Edge), `simulation` (exists only in replay runs).
2. **Every timestamp has a basis:** `source` (stated by the provider), `wall_clock` (measured by this system), `simulated` (produced by the replay simulator).
3. **Confidence is never converted between schemes** and is never a probability unless the source documents calibration.
4. **Priority is derived**, versioned, explained by reason codes, and independent of confidence semantics.
5. **Unknown fields are rejected** (`additionalProperties: false` throughout).
6. **Coordinates follow GeoJSON (RFC 7946)**: `[longitude, latitude]`, WGS 84 (D-07). (CAP uses the opposite order — D-24.)

## 2. Top-level structure

| Field | Type | Class | Required | Description |
|---|---|---|---|---|
| `schema_version` | const `"0.1.0"` | — | ✔ | Contract version |
| `event_id` | UUID v5 string | derived | ✔ | `uuid5(NAMESPACE, provider|dataset|record_key)` — deterministic: the same source record always yields the same ID |
| `trace_id` | 32 hex | derived | ✔ | `sha256("trace|"+event_id)[:32]` — length-compatible with W3C trace-context trace IDs |
| `timestamps` | object | mixed (see §4) | ✔ | All time points with basis |
| `source_native` | object | source-native | ✔ | `record_format` + verbatim `attributes` |
| `normalized` | object | normalized | ✔ | `detection_type`, `geometry`, `confidence`, `attributes` |
| `derived` | object | derived | ✔ | `event_type`, `priority`, `sla`, `routing` |
| `evidence` | array ≥1 | normalized/derived | ✔ | Evidence references |
| `provenance` | object | normalized/derived | ✔ | Source reference, source-record hash, processing steps |
| `delivery` | object | derived (operational) | ✔ | Size, channel, attempts |
| `lifecycle` | object | derived (operational) | ✔ | State + validated history |
| `simulation` | object or null | **simulation-only** | present iff `timestamps.simulated_availability_time` present | Scenario context |
| `integrity` | object | derived | ✔ | Canonicalization + core hash |

## 3. Attribute classification (field level)

| Field path | Class | Notes |
|---|---|---|
| `source_native.attributes.*` | source-native | e.g. FIRMS row verbatim (`confidence: "nominal"`, `acq_time: "0054"`); empty strings stored as `null` |
| `normalized.geometry` | normalized | GeoJSON Point from source lat/lon |
| `normalized.confidence` | normalized | Discriminated union by `scheme` (§5) |
| `normalized.attributes.frp_mw`, `brightness_k`, `brightness_field`, `day_night`, `platform`, `instrument` | normalized | Unit-labelled copies; `brightness_field` records which source field (`bright_ti4` / `brightness`) |
| `normalized.detection_type` | normalized | `thermal_anomaly_hotspot` |
| `derived.event_type` | derived | `wildfire.potential_fire` |
| `derived.priority.*` | derived | Level, label, policy id/version, reason codes |
| `derived.sla.*` | derived | Class, target, reference time, deadline, nature, feasibility |
| `derived.routing.*` | derived | Recipients, routing rule codes |
| `timestamps.observation_time`, `source_publication_time` | source (basis `source`) | |
| `timestamps.ingestion_time` | derived (basis `wall_clock` in API, `simulated` in replay) | |
| `timestamps.simulated_availability_time` | **simulation-only** (basis `simulated`) | CONTROLLED_ASSUMPTION |
| `timestamps.queue_entry_time` … `acknowledgment_time` | derived operational (basis `simulated` in replay, `wall_clock` in API) | |
| `simulation.*` | **simulation-only** | `simulation_only: true`, scenario/run IDs, offset, inline evidence bytes |

## 4. Timestamps

| Field | Meaning | Basis allowed | Never confuse with |
|---|---|---|---|
| `observation_time` | Sensor acquisition / overpass time stated by source (FIRMS `acq_date`+`acq_time`, UTC) | `source` only | detection availability |
| `source_publication_time` | When the provider published the record (unknown for FIRMS rows → null) | `source` only | ingestion |
| `ingestion_time` | When Orbital Edge created the object | `wall_clock` / `simulated` | publication |
| `simulated_availability_time` | When, in simulation, the detection is assumed available to Orbital Edge = observation + `availability_offset_s` | `simulated` only | real onboard availability |
| `queue_entry_time` | Entry into the delivery queue (v0.1: = availability; zero ingest latency) | `simulated` / `wall_clock` | — |
| `scheduled_time` | Start of the first transmission attempt | idem | completion |
| `delivery_completion_time` | Last byte of the successful attempt transmitted | idem | workflow entry |
| `workflow_entry_time` | Accepted by the receiving workflow (webhook success) | idem | acknowledgment |
| `acknowledgment_time` | Acknowledged by the recipient | idem | — |

Validators: observation/publication must be `source`; availability must be `simulated` and ≥ observation; the chain availability ≤ queue entry ≤ scheduled ≤ delivered ≤ workflow entry ≤ ack must be non-decreasing where present; observation time must be UTC (ingest rule V04).

## 5. Confidence representation

| `scheme` | `value` | `is_probability` | Used for |
|---|---|---|---|
| `categorical_low_nominal_high` | `low` / `nominal` / `high` + verbatim `source_value` | const `false` | VIIRS (C-02) |
| `percent_0_100` | integer 0–100 + `source_value` | const `false` | MODIS (C-06) — source scale, not probability |
| `calibrated_probability` | 0–1 + **required** `calibration_reference` | const `true` | Only sources that document calibration (none in v0.1) |
| `not_provided` | — | — | Sources without confidence |

Adapters must reject unknown codes (e.g. `"0.7"` for VIIRS) instead of guessing (tested).

## 6. Priority, SLA, routing

```text
derived.priority = {level: 1..9 (1 = most urgent), label, policy_id, policy_version, reason_codes[≥1]}
derived.sla      = {sla_class, target_latency_s > 0, reference_time, deadline{at, basis},
                    nature: "controlled_simulation_target",
                    feasibility: unchecked | feasible_by_contact_plan |
                                 infeasible_no_contact_before_deadline | infeasible_capacity_before_deadline}
derived.routing  = {recipients[≥1], rule_codes[≥1]}
```

## 7. Evidence and provenance

* `evidence[]`: `{kind: source_record | image_chip | product_granule | documentation | other, uri, media_type?, description?, retrievable}`. If the source supplies none, a `source_record` URN is created with `retrievable: false`.
* `provenance.source`: `{provider, dataset, product_version?, record_key, retrieval_uri?, retrieved_at?, license_note?, data_origin: public_dataset | synthetic | partner_provided}`.
* **Required provenance by origin** (ingest rule V01, rejection if missing): `public_dataset` → `product_version, retrieval_uri, retrieved_at, license_note`; `partner_provided` → `product_version, retrieved_at, license_note`; `synthetic` → none beyond the always-required fields.
* `provenance.source_record_sha256`: sha256 of canonical `source_native.attributes`.
* `provenance.processing[]`: `ingest, normalize, validate, prioritize, route, serialize` steps with agent, agent version, time, parameters (e.g. `wildfire-priority@0.1.0`). Terminology is PROV-inspired (D-19); no PROV conformance claimed.

## 8. Delivery metadata and integrity

* `delivery.serialized_size_bytes` = length of the canonical JSON of the object **excluding** `simulation` (self-consistent fixpoint); `size_basis: canonical_json_utf8`; `channel`; `attempts`; `partial_interruptions`; `webhook_attempts`.
* `integrity.canonicalization = "oe-c14n-v1"`: JSON, sorted keys, compact separators, UTF-8, NaN rejected. **Not claimed RFC 8785-conformant.**
* `integrity.core_sha256` covers `schema_version, event_id, source_native, normalized, derived, evidence, provenance` — sections that must not change after creation. Lifecycle, timestamps and delivery counters may change without breaking integrity; any change to covered sections is detected (tested).

## 9. Lifecycle

```text
created → validated → prioritized → queued → transmitting → delivered → workflow_entered → acknowledged
                │            │                    │   ↑            │              │
                └→ rejected  └→ rejected          │   └─ queued ←──┘ (partial / retry)
                                                  ├→ failed (attempts exhausted)
         queued → expired (drop mode) | undelivered_at_horizon
         transmitting → undelivered_at_horizon     delivered → failed (webhook attempts exhausted)
```

Allowed transitions are enforced on every object (`events/lifecycle.py`). Complete end states for metrics: `acknowledged, rejected, failed, expired, undelivered_at_horizon`. v0.1 replay records first transmission start and summary counters (attempts, partial interruptions) rather than every intermediate transition time.

**Phase 6 (real webhook delivery, no schema change):** the same states and validators are driven by the Event Delivery Service (`design/09_DELIVERY_SERVICE.md`): `queued` at enqueue, `transmitting` at the first attempt, `delivered` + `workflow_entered` when every routed recipient answered 2xx, `acknowledged` at the first acknowledgment of a routed recipient, `failed` if any recipient ends failed, dead-lettered or unroutable. Timestamps carry `basis: wall_clock`; `delivery.channel = "webhook"`; `delivery.webhook_attempts` counts attempts across recipients. Delivered and acknowledged objects validate against `event_object.v0.1.0.schema.json` (tested).

## 10. Ingest validation reason codes

| Code | Meaning |
|---|---|
| `V01_MISSING_PROVENANCE:<field>` | Required provenance field missing for the record's origin |
| `V02_EMPTY_SOURCE_NATIVE` | No verbatim source attributes |
| `V03_COORDINATES_OUT_OF_RANGE` | Lat/lon out of range |
| `V04_OBSERVATION_TIME_NOT_UTC` | Observation time not UTC |
| `V05_DUPLICATE_EVENT_ID` | Same source record ingested twice in one run |
| (schema) | Any Pydantic/JSON Schema violation → HTTP 422 at the API |

## 11. CloudEvents mapping (optional envelope)

`orbital_edge.events.cloudevents.to_cloudevent()` produces `{specversion "1.0", id = event_id, source = urn:orbital-edge:<provider>:<dataset>, type = org.orbitaledge.wildfire.potential_fire.v0, time = ingestion time, subject = event_id, datacontenttype application/json, dataschema = urn:orbital-edge:schema:event_object.v0.1.0, data = Event Object}`. SLA/priority stay inside `data` because CloudEvents extension names allow only `[a-z0-9]` (D-01). Tested for required attributes; not a certified implementation.

## 12. Example (abridged, real FIRMS row, replay context)

```json
{
  "schema_version": "0.1.0",
  "event_id": "…uuid5…",
  "timestamps": {
    "observation_time": {"at": "2026-10-12T03:24:00Z", "basis": "source"},
    "ingestion_time": {"at": "2026-10-12T03:24:00Z", "basis": "simulated"},
    "simulated_availability_time": {"at": "2026-10-12T03:24:00Z", "basis": "simulated"}
  },
  "source_native": {"record_format": "firms_viirs_csv",
    "attributes": {"latitude": "…", "acq_time": "0324", "confidence": "nominal", "version": "2.0NRT", "frp": "…"}},
  "normalized": {"detection_type": "thermal_anomaly_hotspot",
    "geometry": {"type": "Point", "coordinates": [lon, lat]},
    "confidence": {"scheme": "categorical_low_nominal_high", "value": "nominal", "source_value": "nominal", "is_probability": false}},
  "derived": {"event_type": "wildfire.potential_fire",
    "priority": {"level": 3, "label": "standard", "policy_id": "wildfire-priority", "policy_version": "0.1.0", "reason_codes": ["R06_NOMINAL_CONF"]},
    "sla": {"sla_class": "SIM-P3", "target_latency_s": 10800, "nature": "controlled_simulation_target", "feasibility": "feasible_by_contact_plan", "…": "…"}},
  "provenance": {"source": {"provider": "NASA FIRMS", "dataset": "VIIRS_NOAA20_NRT", "product_version": "2.0NRT", "data_origin": "public_dataset", "…": "…"}},
  "simulation": {"simulation_only": true, "scenario_id": "S10_public_dataset_replay", "availability_offset_s": 0}
}
```

Full generated examples: `reports/runs/<scenario>/<run_id>/event_objects_sample.json`.
