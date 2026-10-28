# 14 — Architecture and data flow (validation view)

> **Status:** 2026-10-28, Issue #6. Consolidated view of the components on `main` (#48, #49) and the release-candidate stack (#52 slice 3.3, the slice 4.3 / 4.4b PR), for the validation package. It restates decisions recorded elsewhere (`design/09`, `design/11`, `design/12`, owner decision D5 = A on #12) and adds none. AI-assisted; requires human review.
>
> **Evidence:** the simulated plane produces MEASURED_SIMULATION_RESULTs under CONTROLLED_ASSUMPTIONs; the ground plane produces LOCAL_MEASUREMENTs over loopback. Neither is a mission, flight, onboard or partner measurement.

## 1. Architecture

```mermaid
flowchart LR
  subgraph IN["Inputs"]
    FIRMS["NASA FIRMS snapshot<br/>(public-data replay input,<br/>sha256 + provenance sidecar)"]
    SYN["Seeded synthetic detections"]
    SCN["Scenarios, policies, contact plans<br/>(CONTROLLED_ASSUMPTION)"]
  end

  subgraph SIM["Simulated plane — basis: simulated (integer-ms clock, no wall clock)"]
    ING["Ingest adapters<br/>ingest/"]
    EO["Event Object v0.1.0<br/>events/"]
    PRI["Priority / SLA rules<br/>policies/priority_rules.py"]
    SCH["Scheduling policies<br/>policies/scheduling.py"]
    SIMU["Mission replay simulator<br/>simulator/, experiments/"]
    HOP["Space-hop projection<br/>bridge/space_hop.py"]
  end

  ORD{{"Ordering check only<br/>check_ground_start_order<br/>(no cross-basis duration)"}}

  subgraph GND["Loopback ground plane — basis: wall_clock (127.0.0.1 only)"]
    ENQ["enqueue_event<br/>(#48, slice 4.2)"]
    DS["Event Delivery Service<br/>outbox, retry, idempotency<br/>delivery/service.py"]
    BRK["Circuit breaker (opt-in)<br/>delivery/breaker.py"]
    RED["Operator redrive<br/>(#52, slice 3.3)"]
    DSP["Background dispatcher<br/>delivery/dispatcher.py"]
    STO[("SQLite store<br/>events, deliveries, attempts,<br/>endpoint_health, acknowledgments,<br/>hash-chained audit_log")]
    RCV["Local mock receiver<br/>signature check, de-dup"]
    ACK["Workflow entry → acknowledgment<br/>API /v0/events/{id}/ack"]
  end

  subgraph OUT["Read-only outputs"]
    RUNS["Run outputs, Phase 5 / 7 reports<br/>reports/"]
    TL["e2e-timeline/1.0 JSON / CSV<br/>bridge/timeline.py"]
    DASH["Offline dashboard<br/>dashboard/"]
    API["FastAPI<br/>api/app.py"]
  end

  FIRMS --> ING
  SYN --> ING
  SCN --> SIMU
  ING --> EO --> PRI --> SCH --> SIMU
  SIMU --> RUNS
  SIMU --> HOP --> ORD --> ENQ --> DS
  DS <--> STO
  DSP --> DS
  BRK -. allow / defer .-> DS
  RED -. new attempt budget .-> DS
  DS -- "signed CloudEvent (HTTP POST)" --> RCV
  RCV -- "2xx / 4xx / 5xx" --> DS
  DS --> ACK --> STO
  STO --> TL
  HOP --> TL
  RUNS --> DASH
  TL -- "--timeline (#49)" --> DASH
  STO --> API
```

## 2. Data flow

### 2.1 Simulated plane (basis `simulated`)
1. **Detection → Event Object.** Ingest adapters normalise FIRMS rows (public-data replay input) or seeded synthetic detections into Event Objects v0.1.0 with provenance. Source timestamps keep basis `source`. Confidence stays in the source's scheme.
2. **Priority / SLA.** `priority_rules.py` derives priority level and SLA class. Priority is not confidence.
3. **Scheduler → mission replay.** The simulator replays the workload over the controlled contact plan for every policy on identical inputs (fingerprint enforced). Clock: integer milliseconds from the scenario epoch. No wall clock, no global RNG.
4. **Simulated downlink.** Each simulator record ends `delivered`, `failed`, `expired_dropped` or `undelivered_at_horizon`.
5. **Space-hop projection.** `project_space_hop` appends `queued → transmitting → delivered` (basis `simulated`) to delivered events only. Not-downlinked events are kept in the timeline with outcome `not_downlinked` and have no ground section.

### 2.2 Boundary: ordering only
- `check_ground_start_order` requires `space.delivery_completion_time ≤ ground.enqueued_at`. A violating event is refused (`bridge_ordering`).
- This is the **only** rule that involves both bases. It compares order; it never subtracts one basis from the other.
- Consequently there is no detection-to-workflow, space-to-ground or end-to-end latency anywhere (`design/12` §2; `validate_timeline` rejects such field names).

### 2.3 Loopback ground plane (basis `wall_clock`)
1. **Enqueue** (`enqueue_event`, slice 4.2, #48): one delivery row per routed recipient, `delivery_id = uuid5(event | recipient)`; re-enqueue is a no-op.
2. **Dispatch.** Due rows in priority order (level, SLA deadline, creation, id). The opt-in breaker may defer a row to `next_probe_at` without consuming an attempt.
3. **Webhook.** Signed CloudEvent over HTTP to 127.0.0.1 only (non-loopback URLs are refused at configuration load). Classification: 2xx success; 410 dead letter; 408 / 425 / 429 / 5xx / timeout / connection error retry; other 4xx permanent.
4. **Receiver.** The mock receiver verifies the signature and de-duplicates on `webhook-id`.
5. **Workflow → Ack.** Event Object `delivered → workflow_entered → acknowledged` (or `failed`), timestamps at basis `wall_clock`. Acknowledgments are idempotent.
6. **Audit.** Every transition is appended to the hash-chained `audit_log`; `verify_audit()` checks it.
7. **Redrive** (slice 3.3, #52): an operator gives a `failed` / `dead_letter` delivery a new attempt budget with the same `delivery_id` and frozen payload; the Event Object is not reopened.

### 2.4 Outputs
| Output | Basis | Evidence class | Contract |
|---|---|---|---|
| Run outputs, Phase 5 / Phase 7 reports | simulated | MEASURED_SIMULATION_RESULT | `spec/05`, `reports/phase5/DATA_DICTIONARY.md` |
| `e2e-timeline/1.0` space section | simulated | MEASURED_SIMULATION_RESULT | `design/12` §6 |
| `e2e-timeline/1.0` ground section | wall_clock | LOCAL_MEASUREMENT | `design/12` §7 |
| `delivery-metrics/1.0` | wall_clock | LOCAL_MEASUREMENT | `design/09` §9.4 |
| Dashboard | reads the above | as the source artefact | `design/13` |

## 3. Invariants that cross both planes
| Rule | Enforced by |
|---|---|
| Event Object schema v0.1.0 for both planes | drift test; schema validation in bridge and delivery tests |
| Every timestamp carries its basis | `EventTimestamps` model |
| No duration across bases | `validate_timeline`, `check_ground_start_order` |
| Simulator outputs and golden snapshots unchanged by the ground plane | golden tests S01 / S02 |
| Loopback only | `delivery/config.py` guard |

## 4. References
`design/01_TECHNICAL_ARCHITECTURE.md`, `design/05_SIMULATOR_DESIGN.md`, `design/09_DELIVERY_SERVICE.md`, `design/11_SPRINT2_READINESS.md` §1–§3, `design/12_E2E_TIMELINE_CONTRACT.md`, `design/13_DASHBOARD.md`, `validation/FAILURE_RECOVERY_MATRIX.md`.
