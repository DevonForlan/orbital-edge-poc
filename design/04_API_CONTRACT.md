# 04 — API Contract (v0)

> Draft for internal review (2026-10-14), AI-assisted; requires human review. Implementation: `poc/src/orbital_edge/api/app.py` (FastAPI). Interactive OpenAPI 3.1 docs at `/docs` when running (`uvicorn orbital_edge.api.app:app`). Pre-validation PoC: in-memory, single process, **no authentication** — not for exposure beyond localhost.

## Conventions
* Prefix `/v0` (unstable). JSON bodies; timestamps RFC 3339 UTC.
* Errors: `{"detail": {...}}` with `reason` codes. 404 not found, 409 conflict / illegal transition / not runnable, 422 validation or contract rejection.
* API-created Event Objects use `basis: wall_clock`, `simulation: null`, SLA reference `ingestion_time`.

## Endpoints

| Method & path | Purpose | Request | Success | Errors |
|---|---|---|---|---|
| `GET /health` | Liveness + versions | — | 200 `{status, version, event_schema_version, priority_policy, storage}` | — |
| `POST /v0/events` | **Event ingestion**: DetectionInput → Event Object | `DetectionInput` (schema `detection_input.v0.1.0`) | 201 Event Object | 422 schema violation; 422 `{rejected: true, record_key, reason_codes}` (V01–V04); 409 duplicate `event_id` |
| `GET /v0/events` | **Event query** | query: `priority_level?`, `state?`, `limit` (1–1000, default 100) | 200 `{count, items[]}` ordered by (level, deadline, event_id) | 422 bad query |
| `GET /v0/events/{event_id}` | Event detail | — | 200 Event Object | 404 |
| `POST /v0/events/{event_id}/workflow-entry` | v0.1 stand-in for a real delivery path: moves `prioritized → queued → transmitting → delivered → workflow_entered` (all `api_direct_handoff`) | — | 200 Event Object | 404; 409 not in `prioritized` |
| `POST /v0/events/{event_id}/ack` | **Workflow acknowledgment** | `{recipient, acknowledged_at?, note?}` | 200 Event Object (`acknowledged`, integrity hash unchanged) | 404; 403 recipient not routed; 409 illegal transition (e.g. not yet `workflow_entered`); 422 ack time earlier than workflow entry |
| `GET /v0/rejections` | Ingest rejections | — | 200 `{count, items[]}` | — |
| `GET /v0/scenarios` | **Scenario listing** | — | 200 `{count, items[{scenario_id, title, baseline_level, parameter_origin, policies}]}` | — |
| `POST /v0/replays` | **Replay execution** (synchronous) | `{scenario_id, policies?}` | 201 `{run_id, manifest}` | 404 unknown scenario; 422 invalid policy list; 409 `scenario_not_runnable` (e.g. incomplete L2/L3 profile) |
| `GET /v0/experiments/{run_id}` | **Experiment results** of a replay run in this process | — | 200 `{manifest, results{policy → {policy, metrics}}, rejections, adapter_errors}` | 404 |

## Phase 6 additions (2026-10-16) — Event Delivery Service

Events are now stored by the delivery service (SQLite, `:memory:` unless `OE_STORE_PATH` is set). Delivery is enabled only when a delivery config with loopback endpoints is supplied (`OE_DELIVERY_CONFIG` or `create_app(delivery_config=...)`); otherwise the v0.1 behaviour above is unchanged. Details: `09_DELIVERY_SERVICE.md`.

| Method & path | Purpose | Success | Errors |
|---|---|---|---|
| `POST /v0/events` (delivery enabled) | Ingest + enqueue one webhook delivery per routed recipient | 201 Event Object in `queued` | as above |
| `POST /v0/delivery/dispatch?limit=` | Attempt every due delivery once, priority order | 200 `{attempted, delivered, retry_scheduled, failed, dead_letter, next_due_at}` | — |
| `GET /v0/deliveries?status=` | Delivery rows (payload omitted) | 200 `{count, items}` | 422 bad status |
| `GET /v0/events/{id}/deliveries` | Deliveries with per-attempt log and acknowledgments | 200 | 404 |
| `GET /v0/events/{id}/audit` | Hash-chained audit entries for the event + chain verification | 200 | 404 |
| `GET /v0/audit/verify` | Verify the whole audit chain | 200 `{valid, entries, head_hash \| first_bad_seq}` | — |
| `POST /v0/events/{id}/ack` | Now idempotent: `ack_id` in body or `Idempotency-Key` header (default key per event+recipient); a replay returns 200 with `ack_duplicate: true` | 200 | 403 / 404 / 409 / 422 as before |
| `POST /v0/events/{id}/workflow-entry` | Manual stand-in; **409 `delivery_service_enabled`** when webhook delivery is configured | 200 | 404 / 409 |
| `GET /health` | adds `delivery: {enabled, endpoints, loopback_only}`; Phase 7 adds `dispatcher` (snapshot, or `{enabled: false, running: false}`) | 200 | — |
| `GET /v0/delivery/metrics` | Phase 7 (additive): per-priority-level delivery metrics, schema `delivery-metrics/1.0` (design/09 §9.4); Issue #3 adds `breaker_deferrals` and `redrives` | 200 | — |
| `GET /v0/delivery/endpoints` | Issue #3: circuit-breaker state per configured endpoint (no secrets) | 200 `{breaker_enabled, items}` | — |
| `POST /v0/deliveries/{delivery_id}/redrive` | Issue #3 slice 3.3: re-send a `failed` (or, with `force_gone`, `dead_letter`) delivery with the same `delivery_id` and payload. Body `{reason, redrive_id?, actor?, force_gone?}`; idempotent per `redrive_id` or `Idempotency-Key` header (a replay returns `duplicate: true`). The Event Object is never reopened | 200 `{delivery, redrive, duplicate}` | 404 `not_found`; 409 `not_redrivable` / `gone_requires_force` / `redrive_id_conflict` / `payload_integrity`; 422 invalid body |
| `GET /v0/events/{id}/deliveries` (Issue #3 additions) | adds `event_state`, derived `effective_delivery_status` (delivery/report layer only) and per-delivery `redrives` | 200 | 404 |

Outbound webhook (Orbital Edge → recipient): `POST <endpoint>` with body = CloudEvents structured JSON (`application/cloudevents+json`), headers `webhook-id` (= delivery_id, stable across retries), `webhook-timestamp`, `webhook-signature` (`v1,` HMAC-SHA256). Expected receiver answers: 2xx (optionally `{"receipt_id": ...}`), 410 to disable, 429/5xx to request retry.

## Example — ingest

```http
POST /v0/events
{
  "source": {"provider": "orbital_edge.synthetic", "dataset": "synthetic:demo", "record_key": "demo-1",
             "data_origin": "synthetic"},
  "source_native": {"record_format": "synthetic_detection", "attributes": {"id": "demo-1", "confidence": "h"}},
  "observation_time": "2026-01-01T00:00:00Z",
  "longitude": 12.5, "latitude": 41.5,
  "confidence": {"scheme": "categorical_low_nominal_high", "value": "high", "source_value": "h"},
  "attributes": {"frp_mw": 30.0, "day_night": "day"}
}
→ 201 { "schema_version": "0.1.0", "event_id": "…", "derived": {"priority": {"level": 1,
        "reason_codes": ["R01_WATCH_ZONE_HIGH_CONF", "R03_WATCH_ZONE_ANY", "R05_HIGH_CONF"], …}, …}, … }
```

## Not in v0 (planned)
Authentication; persistence; asynchronous replay jobs; outbound webhook sender with Standard Webhooks signatures (D-26) and CloudEvents structured-mode bodies; pagination cursors; SSE/WebSocket stream for the dashboard; rate limiting.
