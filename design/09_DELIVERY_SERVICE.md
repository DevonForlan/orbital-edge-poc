# 09 — Event Delivery Service (Phase 6)

> Draft for internal review (2026-10-16), AI-assisted; requires human review. Implementation: `poc/src/orbital_edge/delivery/`. This is pre-validation software that delivers Event Objects over real HTTP **to local (loopback) endpoints only**. It is not connected to, and must not be connected to, any real emergency-response or operational system. Nothing here is a performance claim about any real system.

## 1. Scope

| Capability | Implemented | Notes |
|---|---|---|
| Event Delivery Service (outbox) | ✔ | One delivery per (event, routed recipient); SQLite persistence |
| Real webhook sending | ✔ | `httpx` POST, CloudEvents structured-mode JSON body, signed headers |
| Retry | ✔ | Exponential backoff, deterministic jitter, Retry-After, attempt cap, outcome classification |
| Idempotency | ✔ | Deterministic `delivery_id` = `webhook-id`; frozen payload; INSERT-OR-IGNORE enqueue; idempotent acknowledgments |
| Event lifecycle | ✔ | Existing v0.1 state machine, driven by delivery outcomes |
| Delivery audit trail | ✔ | Append-only, hash-chained `audit_log`; per-attempt records |
| Workflow acknowledgment | ✔ | API + service, routed recipients only, idempotency key |
| Mock receiver | ✔ | Local test double: signature check, de-duplication, scripted failures |
| Background dispatcher | ✔ (Phase 7, opt-in) | `delivery/dispatcher.py`, disabled by default; explicit dispatch unchanged (§9) |
| Delivery metrics per priority level | ✔ (Phase 7) | `delivery/metrics.py`, `GET /v0/delivery/metrics`, `cli delivery-metrics` (§9.4) |
| Authentication of the Orbital Edge API, TLS, secret rotation | ✘ | Out of PoC scope; localhost only |

## 2. Components

| Module | Responsibility |
|---|---|
| `delivery/config.py` | `Endpoint` (recipient, URL, `secret_env`, timeout) with a **loopback-only guard**; `RetryPolicy`; `DeliveryConfig` |
| `delivery/signing.py` | Standard Webhooks v1 scheme (D-26): `webhook-id`, `webhook-timestamp`, `webhook-signature: v1,<base64 HMAC-SHA256(id.timestamp.body)>`, `whsec_` secrets; verification with timestamp tolerance. Stdlib only; interoperability with other libraries not tested → no conformance claim |
| `delivery/store.py` | SQLite tables `events`, `deliveries`, `delivery_attempts`, `acknowledgments`, `audit_log`; hash-chain verification |
| `delivery/service.py` | Ingest → enqueue → dispatch → classify → retry / fail / dead-letter → lifecycle settle → acknowledge |
| `delivery/mock_receiver.py` | FastAPI test double with behaviours `ok`, `fail:<n>:<status>`, `always:<status>`, `slow:<s>`, `gone`, `retry_after:<n>:<s>` |
| `delivery/local_server.py` | Runs an ASGI app on 127.0.0.1 in a thread (tests, demo) |
| `delivery/dispatcher.py` | Background dispatcher thread: wake-up on enqueue, sleep until next due (capped), startup recovery, graceful stop (Phase 7, §9) |
| `delivery/metrics.py` | Per-priority-level delivery metrics from the store (Phase 7, §9.4) |
| `delivery/clock.py` | Injectable clock (`SystemClock`, `ManualClock` for deterministic tests) |
| `delivery/demo.py` | End-to-end demo on the 59 real FIRMS rows of the Italy subset |

The deterministic simulator (`simulator/`, `experiments/`) is unchanged; the delivery service reuses the shared contract (`events/`), rules (`policies/priority_rules.py`) and CloudEvents mapping.

## 3. Delivery semantics

* **Enqueue:** at ingest (when endpoints are configured) one row per routed recipient; `delivery_id = uuid5(event_id | recipient)`. The CloudEvent JSON is serialized once and stored (`payload`, `payload_sha256`), so every retry sends identical bytes. Recipients without an endpoint get a `failed` row with `no_endpoint_configured` (the event will end `failed` — never silently "delivered").
* **Dispatch order:** due `pending` rows ordered by priority level, SLA deadline, creation, id (the Orbital Edge priority applied to real delivery).
* **Outcome classification:**

| Response | Outcome | Next |
|---|---|---|
| 2xx | success (receipt id read from JSON if present) | delivered |
| 410 | gone | dead letter |
| 408, 425, 429, 5xx | retryable_http (Retry-After honoured, capped at `max_backoff_s`) | retry |
| timeout / connection error | timeout / connection_error | retry |
| other 4xx | permanent_http | failed |
| attempts = `max_attempts` | — | failed (`attempts_exhausted`) |

* **Backoff:** `min(max_backoff, base · factor^(n−1)) · (1 ± jitter)` with jitter from `unit_interval("backoff", delivery_id, n)` — deterministic and reproducible.
* **Idempotency at the receiver:** `webhook-id` is constant across retries; the mock receiver returns the original receipt with `duplicate: true` and creates no second workflow item (tested by simulating a lost response).

## 4. Lifecycle mapping (Event Object v0.1, unchanged schema)

```text
prioritized ──enqueue──► queued ──first attempt──► transmitting
transmitting ──all routed recipients 2xx──► delivered ─► workflow_entered ──first ack──► acknowledged
transmitting ──any recipient failed / dead-lettered / unroutable, none pending──► failed
```

Retries do not move the event back to `queued`; per-attempt detail is in `delivery_attempts` and the audit log. `delivery.channel = "webhook"` and `delivery.webhook_attempts` = total attempts across recipients. Timestamps use `basis: wall_clock`. The Event Object JSON Schema (`event_object.v0.1.0`) is unchanged; delivered and acknowledged events validate against it (tested).

## 5. Audit trail

Each entry: `seq, at, event_id, delivery_id, actor, action, detail, prev_hash, entry_hash` with `entry_hash = sha256(canonical(entry without entry_hash))` and `prev_hash` of the previous entry (genesis = 64 zeros). Actions: `event_ingested`, `event_rejected`, `delivery_enqueued`, `delivery_unroutable`, `lifecycle`, `attempt`, `retry_scheduled`, `delivered`, `delivery_failed`, `dead_lettered`, `acknowledged`, `ack_duplicate`, `ack_additional`. `verify_audit()` detects edits and deletions of non-final entries; truncation of the tail is only detectable against an externally recorded `head_hash` (limitation).

## 6. API additions (see `04_API_CONTRACT.md`)

`GET /v0/events/{id}/deliveries`, `GET /v0/events/{id}/audit`, `GET /v0/audit/verify`, `GET /v0/deliveries?status=`, `POST /v0/delivery/dispatch`; `POST /v0/events/{id}/ack` accepts `ack_id` or an `Idempotency-Key` header; `/health` reports `delivery.enabled`. With delivery enabled, the v0.1 `workflow-entry` stand-in returns 409.

## 7. Running locally (Windows)

```powershell
cd poc
.\.venv\Scripts\python -m orbital_edge.cli delivery-demo                 # self-contained, ~10 s
# manual, two terminals:
$env:OE_WHSEC_DASHBOARD = (.\.venv\Scripts\python -m orbital_edge.cli new-webhook-secret)   # repeat per endpoint
.\.venv\Scripts\python -m orbital_edge.cli mock-receiver --config delivery\endpoints.example.json --behavior dashboard=fail:2:503
$env:OE_DELIVERY_CONFIG = "delivery\endpoints.example.json"; $env:OE_STORE_PATH = "$env:TEMP\oe.sqlite"
.\.venv\Scripts\python -m uvicorn orbital_edge.api.app:app --port 8000
```

## 8. Known limitations

Background dispatcher is opt-in and single-threaded (§9.5); single process and single dispatcher; no TLS/auth on the API; secrets via environment variables only; no endpoint circuit breaker or rate limiting; dead letters have no redrive command yet; event-level lifecycle aggregates recipients (detail per recipient in deliveries); receiver idempotency is demonstrated only with the mock receiver; audit tail truncation needs an external anchor.

## 9. Background dispatcher (Phase 7, Issue #2)

> Added 2026-10-21, AI-assisted; requires human review. Loopback-only constraint unchanged.

### 9.1 Configuration

`DeliveryConfig.dispatcher` (`DispatcherConfig`, additive field; existing config files remain valid):

| Field | Default | Meaning |
|---|---|---|
| `enabled` | `false` | When false, behaviour is exactly Phase 6 (explicit dispatch only) |
| `poll_interval_s` | 1.0 (0.01–60) | Upper bound on sleep between rounds (fallback polling) |
| `batch_limit` | 100 | Maximum deliveries attempted per round |
| `shutdown_timeout_s` | 10 | Maximum wait in `stop()` for the current attempt |

### 9.2 Loop

1. `start()`: `DeliveryService.recover()` returns every `in_flight` row (left by an interrupted process) to `pending`, due now, and writes a `recovered_in_flight` audit entry; registers an enqueue listener; starts one daemon thread.
2. Round: `dispatch_due(batch_limit, should_stop)` — same priority order, same `dispatch_lock`, same outcome classification as explicit dispatch. Explicit `POST /v0/delivery/dispatch` stays available and is serialised with the dispatcher by the lock.
3. Sleep: `min(poll_interval_s, time until the next due delivery)`; an enqueue that creates deliveries wakes the thread immediately.
4. Errors in a round are recorded (`errors`, `last_error`); the loop backs off once for `poll_interval_s` and then retries the round.
5. Enqueue listeners are isolated: an exception in a listener is counted (`DeliveryService.listener_errors`, `last_listener_error`) and never turns a committed enqueue into an API error; later listeners still run.

### 9.3 Shutdown and restart semantics

* The stop flag is checked **between** deliveries and rounds, never during an HTTP attempt; `stop()` joins for up to `shutdown_timeout_s` (bounded by the endpoint timeout in practice). An attempt in progress therefore completes and its outcome is persisted.
* If the process dies mid-attempt, the row stays `in_flight`; the next `start()` resends it with the same `webhook-id` and payload. A receiver that de-duplicates by `webhook-id` (as the mock receiver does) creates no second workflow item. Delivery is therefore **at-least-once on the wire, exactly-once at a de-duplicating receiver** — not exactly-once in general.
* Tested with a file-backed store: stop after a partial batch, restart with a new service instance, all 20 deliveries arrive exactly once at the receiver and the audit chain verifies.

### 9.4 Metrics (`delivery-metrics/1.0`)

`GET /v0/delivery/metrics` and `cli delivery-metrics --store` return, overall and per priority level: delivery status counts, attempts, retries, success rate, first-attempt success rate and enqueue→delivered latency (p50/p95/max, nearest rank, seconds). Values are **local wall-clock measurements of the PoC with a mock receiver**, not performance evidence for any real system.

`/health` adds `dispatcher` (snapshot: running, rounds, counters, errors, `stopped_cleanly`) or `{"enabled": false, "running": false}`.

### 9.5 Limitations

Single thread, single process (no multi-worker leasing; two processes on one store could both send a due row — receiver de-duplication then prevents duplicate workflow items, but it is not prevented at the sender); no per-endpoint concurrency, circuit breaker or rate limit; wake-up only for enqueues in the same process; recovery resends rows the receiver may already have accepted (relies on receiver idempotency); metrics computed by full scan of the store (adequate for PoC volumes only).

## 10. Simulator bridge entry point (Issue #4, slice 4.2)

`DeliveryService.enqueue_event(ev, *, origin)` is the additive entry point for Event Objects that come out of the simulator via `bridge.project_space_hop` (design/11 §2). `ingest()` is unchanged.

| Check (in order) | Result on failure | Audit |
|---|---|---|
| `integrity.core_sha256` verifies | 422 `bridge_invalid` / `integrity_mismatch` | `bridge_refused` |
| `lifecycle.state == delivered`; last three entries `queued → transmitting → delivered`, all basis `simulated`; `delivery_completion_time` basis `simulated`; `delivery.channel == simulated_link`; at least one routed recipient | 422 `bridge_invalid` with the reason | `bridge_refused` |
| event id already stored with the **same** core hash | idempotent: returns `(stored, True)`; no new rows; ground state never rolled back | `bridge_duplicate` |
| event id already stored with a **different** core hash | 409 `bridge_conflict` | `bridge_conflict` |
| `check_ground_start_order(ev, now)`: simulated completion not after the wall-clock ground start | 409 `bridge_ordering` | `bridge_refused` |

On success the event is stored, one delivery per routed recipient is created exactly as for ingested events (same `delivery_id`, frozen payload, signing, retry, breaker), the dispatcher is woken, and `event_bridged` records the origin (scenario, seed, policy, fingerprint), the recipients, the core hash and the three simulated space-hop times with their basis.

**Ground hop of a bridged event** (`_settle` branch, wall clock): while any delivery is pending the event stays `delivered`; when every routed recipient accepted, `delivered → workflow_entered` (`workflow_entry_time` = last 2xx, basis `wall_clock`); otherwise `delivered → failed`. Only `delivery.webhook_attempts` changes; `delivery.attempts` / `partial_interruptions` (space hop) and `channel = simulated_link` are kept. Acknowledgment uses the existing path.

**No cross-basis duration.** The bridge only checks ordering between `simulated` and `wall_clock` times (owner decision D5 = A). No audit entry, field or metric subtracts one basis from the other. Space-hop values are controlled simulation results; ground-hop values are local loopback measurements.

## 11. Redrive (Issue #3, slice 3.3; owner decision D3 = A)

Operator-initiated re-send of a delivery that ended `failed` (or `dead_letter` with `force_gone`).

| Rule | Behaviour |
|---|---|
| Identity | Same `delivery_id` (= `webhook-id`) and the same frozen payload bytes (`payload_sha256` re-checked before the redrive). No new delivery row. |
| Idempotency | `redrive_id` (body, `Idempotency-Key` header, or derived as uuid5(`delivery_id`, attempts at request time)). The same id again returns the original record with `duplicate: true` (audited `delivery_redrive_duplicate`); the same id for another delivery is 409 `redrive_id_conflict`. A double submit without an id is de-duplicated by the derived id. |
| Allowed from | `failed`; `dead_letter` only with `force_gone` (otherwise 409 `gone_requires_force`). Any other status → 409 `not_redrivable`; unroutable rows (no endpoint at enqueue) → 409 `not_redrivable`; unknown → 404. A reason is required. |
| Effect | `status = pending`, `next_attempt_at = now`; the dispatcher is woken. Retry, backoff, signing and the circuit breaker apply unchanged (an open endpoint defers the redriven row without an attempt). |
| Budget | Each redrive grants `retry.max_attempts` further attempts (cap = attempts at the last redrive + `max_attempts`). |
| Persistence | Table `delivery_redrives` (`CREATE TABLE IF NOT EXISTS`, additive): `redrive_id`, `delivery_id`, `requested_at`, `actor`, `reason`, `prior_status`, `prior_attempts`, `result` (null until the redriven delivery settles), `completed_at`. Survives restart. |
| Audit | `delivery_redrive_requested` → `delivery_redrive_enqueued` → `delivery_redrive_completed` (result, current event state); `delivery_redrive_duplicate`. All in the existing hash chain. |
| Event Object | Never reopened: no `failed → queued`, no lifecycle or timestamp change for a terminal event. If the event had not settled yet (another recipient still pending), it settles normally. `GET /v0/events/{id}/deliveries` shows `event_state` and the derived `effective_delivery_status` (`delivered` / `pending` / `failed`). |
| Metrics | `delivery-metrics/1.0` gains the additive `redrives` count. |
| Receiver semantics | The receiver de-duplicates by `webhook-id`: if the original attempt was accepted but its response was lost, the redrive returns the stored receipt and no second workflow item is created. This is receiver-side exactly-once **application**; transport stays at-least-once. |

API `POST /v0/deliveries/{delivery_id}/redrive`; CLI `delivery-redrive --config --store --delivery-id --reason [--redrive-id] [--actor] [--force-gone]` (exit 2 with a JSON error). Tests: `poc/tests/test_redrive.py` (lost response, idempotency, status rules, budget, restart, breaker, API, CLI).
