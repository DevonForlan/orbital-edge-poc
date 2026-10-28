# 11 — Sprint 2 implementation readiness: #3 Retry Recovery & Circuit Breaker, #4 Simulator-to-Webhook E2E

> **Status: design only, for review (2026-10-23; self-review amendments 2026-10-24, see §6).**
> - Nothing here is implemented. Product implementation of #3 / #4 starts only after the owner records a decision on #12.
> - AI-assisted; requires human review.
> - Facts below are taken from `main` @ `ebe4e4d`: `events/lifecycle.py`, `events/model.py`, `delivery/store.py`, `delivery/service.py`,
>   `experiments/runner.py`, `api/app.py`.
> - Delivery stays loopback-only. No external service, no non-public data.

## 0. Ground truth this design is built on

| Fact | Where | Consequence |
|---|---|---|
| `failed`, `expired`, `rejected`, `acknowledged` and `undelivered_at_horizon` are **terminal**; `FAILED: frozenset()` | `events/lifecycle.py` | Reopening a failed event is a **contract change** |
| Allowed transitions: `delivered → workflow_entered \| failed`, and `workflow_entered → acknowledged` | same | A ground outcome *after* `delivered` fits v0.1 without new states |
| `Lifecycle` validates transitions and `state == last history state` only, with **no time ordering across history entries** | `events/model.py` | History may carry entries with different time bases |
| `EventTimestamps` checks ordering of `simulated_availability_time → queue_entry → scheduled → delivery_completion → workflow_entry → acknowledgment` **by `at`, regardless of basis** | `events/model.py` | Mixing a simulated `delivery_completion_time` with a wall-clock `workflow_entry_time` passes only if the simulated clock lies before the wall clock. **This is the main risk for #4 (§2.4).** |
| `apply_record` already projects a *simulated* webhook hop: `delivered → workflow_entered → acknowledged`, or `failed`, from `DeliveryRecord.webhook_*` | `experiments/runner.py` | #4 must not reuse that projection for real ground delivery. It needs an additive "space-hop only" projection |
| Delivery tables: `events`, `deliveries` (status `pending \| in_flight \| delivered \| failed \| dead_letter`, UNIQUE (event, recipient)), `delivery_attempts`, `acknowledgments`, hash-chained `audit_log` | `delivery/store.py` | #3 and #4 can be added with **new tables / additive columns only** |
| Dispatch picks `status='pending' AND next_attempt_at <= now`, in priority order; 410 → `dead_letter`; 4xx or exhausted attempts → `failed`; retryable → backoff | `delivery/service.py` | Breaker deferral = moving `next_attempt_at`, without an attempt |
| Ingest entry point accepts only `DetectionInput` | `DeliveryService.ingest` | #4 needs an **additive** entry point for an already-built Event Object |
| Event Object schema `event_object.v0.1.0`, CloudEvents `dataschema …v0.1.0` | `events/`, `schemas/` | Unchanged in the recommended options |

## 1. Shared principle: two lifecycles, one record

| Layer | Owns | Time basis | Where |
|---|---|---|---|
| **Space / simulation lifecycle** | detection → link queue → transmission → downlink (`delivered`) | `simulated` (and `source` for observation) | Event Object lifecycle + timestamps |
| **Ground delivery lifecycle** | webhook attempts, retries, breaker deferrals, redrives, receipts, acks | `wall_clock` | `deliveries`, `delivery_attempts`, `acknowledgments`, `audit_log`, new #3 tables |

The Event Object records only **the outcome** of the ground hop, which v0.1 already allows after `delivered`: `workflow_entered` and `acknowledged`, or `failed`. Every ground *detail* lives in the delivery rows and the audit chain.

**Is this separation sufficient?**
- **#4: yes**, with one timestamp caveat (Owner Decision D-E1).
- **#3 circuit breaker: yes**, because it is purely ground-side.
- **#3 redrive: only partially.** A redrive can succeed on the ground, but the Event Object cannot leave `failed` without a contract change (Owner Decision D-R1).

## 2. Issue #4 — Simulator-to-Webhook E2E

### 2.1 End-to-end flow
```text
scenario (S01 / S10) ── runner.prepare + simulate (unchanged, deterministic) ──► DeliveryRecord per event
   │  space hop only: queued → transmitting → delivered (basis: simulated)       (no simulated webhook projection)
   ▼
bridge.project_space_hop(ev, record, epoch)      [new, additive; does NOT modify apply_record or golden outputs]
   ▼
DeliveryService.enqueue_event(ev, origin={scenario_id, seed, run_fingerprint})   [new, additive entry point]
   │  stores the Event Object (state: delivered), one deliveries row per routed recipient, audit "event_bridged"
   ▼
BackgroundDispatcher / dispatch_due (unchanged) ── signed webhooks ──► mock receiver (loopback)
   │  all routed recipients 2xx → event: delivered → workflow_entered (wall_clock)
   │  any failed/dead-lettered, none pending → event: delivered → failed (wall_clock)
   ▼
ack API (unchanged) → workflow_entered → acknowledged (wall_clock)
   ▼
timeline export (new): one row per event joining the simulated space hop and the wall-clock ground hop, never mixing bases in one metric
```
Only events whose space hop ends `delivered` are bridged. Simulator `failed`, `expired_dropped` and `undelivered_at_horizon` records are reported in the export as "not downlinked" and create no delivery rows.

### 2.2 Event Object lifecycle mapping (no schema change)
| Step | State appended | Basis | Set by |
|---|---|---|---|
| detection ingested / validated / prioritised | `created → validated → prioritized` | wall_clock or simulated, as today | runner (unchanged) |
| link queue, transmission start, downlink complete | `queued → transmitting → delivered` | **simulated** | bridge (`project_space_hop`) |
| ground: every routed recipient 2xx | `workflow_entered` | **wall_clock** | service settle (new branch for bridged events) |
| ground: failure, none pending | `failed` (note `ground_delivery_failed: …`) | wall_clock | service settle |
| owner/recipient ack | `acknowledged` | wall_clock | existing ack path |

`delivery.channel` stays `simulated_link`, which describes the space hop. **Code fact (self-review):** the existing settle helper `DeliveryService._with_attempts()` sets `channel = "webhook"`. The bridged settle branch therefore must **not** reuse it; it updates only `delivery.webhook_attempts` (and `attempts`) from the rows and keeps `channel` unchanged. Tested.

### 2.3 Delivery record ownership
* The **simulator** owns the space hop. Its records stay in `reports/` run outputs and are unchanged.
* The **delivery service** owns everything after downlink.
  - The `deliveries` rows are created by `enqueue_event`. They reuse `delivery_id = uuid5(event_id | recipient)`, so a re-run does not duplicate deliveries: `INSERT OR IGNORE` plus UNIQUE (event, recipient).
  - **Event row on re-run (self-review):** `DeliveryStore.insert_event` raises `DuplicateEvent` for an existing `event_id`. `enqueue_event` therefore catches it and compares the stored event's `integrity.core_sha256` with the incoming one: equal means an idempotent no-op that returns the stored event (its ground state is never rolled back); different means it is refused with a clear error (`bridge_conflict`, audited). This makes re-running the bridge idempotent at both the event and delivery level.
  - New `audit_log` actions: `event_bridged` (scenario id, seed, run fingerprint, simulated times as strings with basis) and `bridge_skipped` (not downlinked).
* No table changes are needed for #4. The optional `bridge_runs` table (run id, scenario, seed, fingerprint, started/finished, counts) makes the export self-describing; it is additive. If it is used, slice 4.2 also touches `delivery/store.py`, which slice 3.1 changes too, so the two must be serialised (§4 D-S1).

### 2.4 Simulated time vs wall clock

**Hard rule:** no metric or duration combines times of different bases. Space-hop metrics (link wait, downlink latency) use `simulated`; ground metrics (enqueue → 2xx, → ack) use `wall_clock`. The export carries one column group per basis.

**Caveat:** `EventTimestamps` orders `delivery_completion_time` (simulated) before `workflow_entry_time` (wall clock) by raw `at`. Today's epochs (S01 `2026-01-01`, S10 first observation hour) lie before the wall clock, so validation passes, but only incidentally. → **Owner Decision D-E1.**

### 2.5 Additive entry point
```python
DeliveryService.enqueue_event(ev: EventObject, *, origin: dict) -> EventObject   # new
```
*As implemented (slice 4.2):* the method returns `(event, duplicate)` like `acknowledge`, so callers can count idempotent re-runs. Refusals: 422 `bridge_invalid` (integrity, state, basis, channel, routing; audited `bridge_refused`), 409 `bridge_ordering` (audited `bridge_refused`), 409 `bridge_conflict` (audited). Success is audited `event_bridged`; a duplicate `bridge_duplicate`. See `09_DELIVERY_SERVICE.md` §10.
- Accepts an Event Object whose state is `delivered`, whose space-hop entries are `simulated`, and whose routing is present.
- Rejects other states with a clear error.
- Stores the event and creates the deliveries rows.
- Never re-enters `queued` (that would be illegal from `delivered`).
- The existing `ingest(DetectionInput)` and its `queued → transmitting → delivered` webhook semantics are unchanged.
- `_settle` gets a branch for bridged events: from `delivered` to `workflow_entered` or `failed`. The existing branch for ingested events is untouched.
- API: no new public endpoint is required. The bridge is a CLI command (`cli e2e-replay --scenario S10 --seed 1001 --out …`). Exposing a POST endpoint later would be additive.

### 2.6 Schema impact and backward compatibility
| Artefact | Change |
|---|---|
| Event Object JSON Schema v0.1.0 | **none** (recommended option) |
| CloudEvents envelope | none |
| SQLite | none required; optional new table `bridge_runs` |
| Simulator, golden snapshots, Phase 5/7 outputs | none: a new projection function instead of changing `apply_record` |
| Public API | none required; optional additive endpoint later |
| New artefact | `e2e-timeline/1.0` export (JSON + CSV) with a data dictionary in `design/` |

### 2.7 Integration-test plan
| Test | Level |
|---|---|
| `project_space_hop` gives the legal history `…→ delivered`, all space entries `simulated`; golden S01/S02 unchanged | unit |
| `enqueue_event` rejects states other than `delivered`, wrong bases, missing routing | unit |
| Bridged event + all 2xx → `workflow_entered`; failure → `failed`; ack → `acknowledged`; Event Object validates against v0.1.0 | integration (ManualClock + in-process transport) |
| Re-running the bridge on the same run: no duplicate deliveries, audit has `event_bridged` once per event | integration |
| Every simulated-delivered event appears exactly once in the service; not-downlinked events appear only in the export | integration (S10, 59 real FIRMS rows) |
| No exported metric mixes bases (column groups and units checked) | unit, on the export |
| One real-loopback run with the mock receiver, including `fail:2:503` and `gone` endpoints | integration (bounded time) |
| `verify_audit()` valid after the bridge plus dispatch | integration |

### 2.8 Acceptance criteria (#4)
- [ ] S10 and S01 (one seed) bridge end to end. Each downlinked event has exactly one delivery set and a valid lifecycle and audit chain.
- [ ] The Event Object schema is unchanged (schema drift check green), and golden snapshots are unchanged.
- [ ] The `e2e-timeline/1.0` export and data dictionary are documented, with no mixed-basis metric (tested).
- [ ] Idempotent re-run (tested). Loopback only; results labelled MEASURED_SIMULATION_RESULT / local demo measurement.

### 2.9 Implementation slices (#4)
| # | Slice | Est. | Depends |
|---|---|---|---|
| 4.1 | `project_space_hop` and tests (no service change) | S | — |
| 4.2 | `DeliveryService.enqueue_event` and the bridged `_settle` branch, with unit and integration tests | M | 4.1, D-E1 |
| 4.3 | Bridge CLI `e2e-replay` and idempotency | S | 4.2 |
| 4.4 | `e2e-timeline/1.0` export, data dictionary and basis-separation test | M | 4.3 |
| 4.5 | Docs: `design/09` §10, `design/05`, `spec/03` mapping note, `DEVELOPMENT_STATUS` | S | 4.4 |

## 3. Issue #3 — Retry Recovery & Endpoint Circuit Breaker

### 3.1 Architecture
```text
dispatch_due ─► select due rows ─► group by endpoint ─► breaker.allow(endpoint)?
                                         │ no  → defer: next_attempt_at = breaker.next_probe_at (no attempt, audited once per open period)
                                         │ yes → _attempt (unchanged classification) ─► breaker.record(outcome)
operator ─► redrive(delivery_id, reason, idempotency_key) ─► failed|dead_letter → pending (same delivery_id, same payload)
```
All of this is ground-side. The Event Object is touched only as described in D-R1.

### 3.2 Circuit breaker state machine (per endpoint = recipient URL)
```text
closed ──(consecutive transient failures ≥ threshold)──► open
open ──(now ≥ next_probe_at)──► half_open      (exactly one probe delivery allowed)
half_open ──(probe 2xx)──► closed      (reset counters, cool-down back to base)
half_open ──(probe transient failure)──► open   (cool-down × factor, capped)
```
- **Counted as failures:** `timeout`, `connection_error`, `retryable_http` (5xx, 408, 425, 429).
- **Not counted:** `permanent_http` (4xx) and `gone` (410). These are per-delivery outcomes and keep today's behaviour (`failed` / `dead_letter`).
- A deferral is **not an attempt**: `attempts` is unchanged, `max_attempts` is not consumed, and the `delivery_attempts` table gets no row.
- **Head-of-line:** deferral is per endpoint, so other endpoints continue in normal priority order.
- Config (additive `DeliveryConfig.breaker`): `enabled`, `failure_threshold` (5), `open_seconds` (60), `factor` (2), `max_open_seconds` (900). The default value of `enabled` is **D-R2**.

### 3.3 Retry / redrive semantics
* **Allowed from** `failed` (`permanent_http`, `attempts_exhausted`) and `dead_letter` (410). Redrive of 410 requires `force_gone: true`.
* **Effect:** `status = pending`, `next_attempt_at = now`, same `delivery_id` (= `webhook-id`), **same frozen payload** and `payload_sha256`. The receiver's de-duplication therefore still holds; tested with the lost-response scenario.
* **Attempt budget:** each redrive grants `max_attempts` new attempts. Effective limit = `max_attempts × (1 + redrives)`, computed from `delivery_redrives`, so no column change is needed.
* **Idempotency:** `redrive_id` (client-supplied or derived) is UNIQUE, so a replayed request returns the original result.
* **Audit:** `redrive_requested` (actor, reason, previous status, previous attempts) and the normal attempt entries afterwards.
* **Dispatcher wake-up (self-review):** a redrive calls the existing enqueue listeners (as `enqueue` does), so an opt-in background dispatcher (#2) wakes immediately instead of waiting up to `poll_interval_s`. Breaker deferrals simply move `next_attempt_at`, which the dispatcher already honours through `next_due_at()`.
* **Metrics (self-review):** `delivery-metrics/1.0` counts attempts cumulatively, so a redriven delivery inflates `retries`. Add the fields `redrives` and `breaker_deferrals` (counts) per level. This is an additive change to the same schema version, and existing fields keep their meaning.
* **Event Object:** see D-R1.

### 3.4 Data model / SQLite changes (additive only)
```sql
CREATE TABLE IF NOT EXISTS endpoint_health (
  endpoint_key TEXT PRIMARY KEY,           -- recipient URL (loopback)
  state TEXT NOT NULL,                     -- closed | open | half_open
  consecutive_failures INTEGER NOT NULL DEFAULT 0,
  opened_at TEXT, next_probe_at TEXT, open_seconds REAL,
  last_error TEXT, updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS delivery_redrives (
  redrive_id TEXT PRIMARY KEY,
  delivery_id TEXT NOT NULL REFERENCES deliveries(delivery_id),
  requested_at TEXT NOT NULL, actor TEXT NOT NULL, reason TEXT,
  previous_status TEXT NOT NULL, previous_attempts INTEGER NOT NULL
);
```
- **Migration:** `CREATE TABLE IF NOT EXISTS` on store open. Existing databases keep working and no existing table is altered.
- **Rollback:** the tables are ignored by the old code.
- Persistence is **D-R3**.

### 3.5 API / CLI surface (additive)
| Method & path | Purpose |
|---|---|
| `GET /v0/delivery/endpoints` | breaker state per endpoint |
| `POST /v0/deliveries/{delivery_id}/redrive` | body `{reason, redrive_id?, force_gone?}`; returns 200 with the row; 409 if not in `failed`/`dead_letter`; 404 if unknown |
| `/health` | adds `breaker: {open, half_open}` counts |
| CLI | `delivery-redrive --store --delivery-id --reason`, `delivery-endpoints --store` |

No existing endpoint changes its contract.

### 3.6 Failure scenarios
| Scenario | Expected |
|---|---|
| Endpoint returns 503 × threshold | breaker opens; due rows deferred (no attempts); other endpoints unaffected |
| Cool-down elapses, probe succeeds | closed; deferred rows go out in priority order |
| Probe fails | open again with a longer cool-down (capped) |
| Process restart while open | with SQLite persistence (D-R3 A) still open; with in-memory (B) closed again, which can send a burst |
| Redrive after the receiver had in fact accepted (lost response) | same `webhook-id`; the receiver returns `duplicate: true`; exactly one workflow item |
| Redrive replayed (same `redrive_id`) | no second redrive |
| Redrive of 410 without `force_gone` | 409 |
| Breaker and dispatcher stop/start | no lost or duplicate deliveries (reuse the #2 restart test) |

### 3.7 Test matrix
| Area | Tests |
|---|---|
| Breaker unit | closed→open threshold; open defers without attempts; half-open single probe; success→closed; failure→open with backoff and cap; 4xx/410 not counted |
| Dispatch integration (loopback, scripted mock) | `always:503` opens; `fail:3:503` recovers; two endpoints, one open, the other unaffected (no head-of-line) |
| Redrive | allowed states; 409 otherwise; budget extension; idempotent `redrive_id`; lost-response exactly-once; audit chain valid |
| Persistence | restart with `endpoint_health` keeps the state (if D-R3 = A) |
| Regression | all Phase 6 and #2 delivery tests unchanged with `breaker.enabled=false` |

### 3.8 Migration risk
Low: additive tables and config; breaker opt-in (if D-R2 = off); no change to existing rows or transitions unless D-R1 = B.

### 3.9 Acceptance criteria (#3)
- [ ] Breaker opens after N consecutive transient failures, half-opens after the cool-down and closes on success. All transitions are audited and `verify_audit()` is valid.
- [ ] A redrive delivers exactly once at the receiver, including the lost-response case.
- [ ] No existing delivery test changes; the API is additive only; the Event Object schema is unchanged (D-R1 = A).
- [ ] `design/09` documents the semantics and limits.
- [ ] Loopback-only: every test uses the mock receiver; no external endpoint. Delivery timings are labelled as local demo measurements, not performance evidence. No TAS or non-public data.

### 3.10 Implementation slices (#3)
| # | Slice | Est. | Depends |
|---|---|---|---|
| 3.1 | `endpoint_health` store and breaker state machine (pure), unit tests | S | D-R3 |
| 3.2 | Dispatch integration (deferral, probe), loopback tests, `/health`, `GET /v0/delivery/endpoints` | M | 3.1, D-R2 |
| 3.3 | `delivery_redrives`, service `redrive`, API and CLI, exactly-once tests | M | D-R1 |
| 3.4 | Docs (`design/09` §10, `spec/07`), `DEVELOPMENT_STATUS` | S | 3.3 |

## 4. Owner decisions (not adopted here)

### D-R1 — Event Object state after a successful redrive (#3)
| | Option A — delivery-level redrive only (**recommended**) | Option B — reopen `failed` |
|---|---|---|
| What | The event stays `failed` (immutable history). The redrive and its result live in deliveries and audit; `delivery_report` shows `effective_delivery_state` derived from the rows | Add the transition `failed → queued` (or `→ transmitting`) to the lifecycle contract |
| Contract | unchanged v0.1.0 | **contract change** (spec/03, `lifecycle.py`, schema version note); consumers relying on "failed is terminal" break |
| Ack after redrive | **not possible** via the Event Object (ack needs `workflow_entered`); possible as a delivery-level receipt | possible |
| Irreversible impact | low: B can be added later | high: once consumers see reopened events, terminal semantics are gone |
| Recommended default | **A** | — |

### D-R2 — Circuit breaker enabled by default?
- **Option A:** off by default (opt-in, like the dispatcher; **recommended**). Zero behaviour change for existing configs.
- **Option B:** on by default. It protects demos, but changes Phase 6 dispatch timing for every config.
- Irreversible impact: none; it is a config default.

### D-R3 — Breaker state persistence
- **Option A:** SQLite `endpoint_health` (**recommended**). It survives restarts, is consistent with the #2 restart semantics, and is additive.
- **Option B:** in-memory. It is simpler, but a restart closes every breaker, which can send a burst.
- Irreversible impact: low; the table can be dropped.

### D-E1 — Cross-basis ordering in `EventTimestamps` for bridged events (#4)
| | Option A — keep v0.1, constrain the bridge (**recommended**) | Option B — exclude cross-basis pairs from the ordering check | Option C — keep ground times off the Event Object |
|---|---|---|---|
| What | The bridge asserts that the simulated space hop ends before the wall-clock ground hop starts (true for S01/S10 epochs) and refuses otherwise with a clear error | Validator change: compare times only within one basis | Event Object stops at `delivered`; workflow and ack only in rows and audit |
| Contract | unchanged | validator semantics change (spec/03 note; schema JSON unchanged, behaviour change) | unchanged, but the ack API cannot be used for bridged events |
| Irreversible impact | none | medium | none, but it limits the demo (#6) |
| Recommended default | **A**; revisit with B only if a scenario epoch must lie in the future | — | — |

### D-S1 — Sprint 2 order (from #12)
The recommendation is unchanged:
1. A design PR (this document).
2. The #3 breaker slices 3.1–3.2, in parallel with the #4 slice 4.1.
3. #4 slices 4.2–4.5 and #3 redrive 3.3, after D-R1 and D-E1.

#3 and #4 both touch `delivery/service.py`. They are **serialised at slice level**: 3.2 and 4.2 must not be open at the same time.
Safe in parallel (self-review):
- **4.1**: a pure projection function in a new bridge module, with no `delivery/` change;
- **3.1**: the breaker state machine and the `endpoint_health` table in `delivery/store.py`.

Serialise:
- **3.2, 3.3 and 4.2**, because each touches `delivery/service.py`;
- **3.1 with 4.2**, if 4.2 adds the optional `bridge_runs` table to `store.py`.

## 5. Not recommended now
- Any change to the Event Object schema or lifecycle (unless D-R1 = B or D-E1 = B is chosen explicitly).
- Multi-process leasing.
- Real endpoints, TLS or auth.
- Dashboard (#5) before `e2e-timeline/1.0` exists.
- Scheduler changes: v0.1 stays default/reference; #1 decisions are still open.

## 6. Self-review (2026-10-24)

The design was checked against the code on `main` (`7088176`).

**Consistent:**
- **Event Object v0.1.0:** no schema change in the recommended options.
- **Lifecycle:** `delivered → workflow_entered | failed`, then `workflow_entered → acknowledged`; `failed` is terminal.
- **`acknowledge()`:** requires a legal transition to `acknowledged`, so bridged events can be acknowledged after `workflow_entered`.
- **Audit:** the hash chain is append-only; new actions are additive.
- **Dispatcher (#2):** `next_due_at()` = MIN(`next_attempt_at`) over pending rows, so breaker deferral needs no dispatcher change.
- **Scheduler v0.1:** untouched.
- **Time basis:** `Timestamp.basis` exists and is used for every bridged entry; no cross-basis metric is computed.

**Corrected:**
1. `delivery.channel` would be overwritten by `_with_attempts()`; the bridged settle branch must not use it (§2.2).
2. `insert_event` is not idempotent; `enqueue_event` handles `DuplicateEvent` via `integrity.core_sha256` (§2.3).

**Added:**
- the redrive wake-up of the dispatcher (§3.3);
- the additive metrics fields `redrives` / `breaker_deferrals` (§3.3);
- loopback-only and evidence-label acceptance criteria for #3 (§3.9);
- the precise parallel / serial slice rules (§4 D-S1).

**Two-hop lifecycle, recommended layering (unchanged; contract-free):**
- *Event Object lifecycle*: the space hop (`simulated`) up to `delivered`, plus only the ground **outcome** (`workflow_entered` / `failed` / `acknowledged`, `wall_clock`).
- *Delivery lifecycle*: rows plus attempts, covering ground → workflow attempts, retries, breaker deferrals and redrives (`wall_clock`).
- *Audit records*: the provenance of both hops (`event_bridged` with simulated times as strings carrying their basis; attempt and redrive entries).

Extending the Event Object state machine is **not** needed for #3 or #4.

**Remaining owner choices:** D-R1, D-R2, D-R3, D-E1 (§4) and the Sprint 2 scope (#12). No other open design question was found.
