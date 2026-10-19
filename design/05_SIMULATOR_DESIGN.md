# 05 — Simulator Design (Mission Replay)

> Draft for internal review (2026-10-14), AI-assisted; requires human review. Implementation: `poc/src/orbital_edge/simulator/engine.py`. This is a ground-side queueing simulation over abstract contact windows. It does **not** implement CCSDS, BP/LTP/CFDP, DTN routing or any flight software, and its parameters do not describe a real mission.

## 1. Model

| Element | Definition | Grounding |
|---|---|---|
| Time | Integer milliseconds from scenario epoch | Determinism |
| Link | One logical link, one queue | B-recommended minimal model |
| Contact window | `[start_ms, end_ms)`, constant `rate_bps`; windows must not overlap | SABR contact abstraction (B-08), ION `a contact` fields (B-17) — *consistent with*, not compatible with |
| Effective windows | Windows clipped to horizon minus outage intervals (a window split by an outage becomes `W.0`, `W.1`) | Scripted interruptions |
| Message size | `size_bytes` (canonical Event Object + inline evidence) + `per_message_overhead_bytes` | SABR EVC overhead concept (B-08) |
| Transmission time | `⌈bytes · 8000 / rate_bps⌉` ms | — |
| Service | Non-preemptive within a window; re-decision after each completion/interruption | Karapetyan non-preemption (B-25) |
| Partial transmission | At window end: `resume` keeps remaining bytes (sent = ⌊(end − t)·rate/8000⌋); `restart` resets to full size (bytes wasted) | Reactive fragmentation (B-01), CFDP freeze/thaw (B-09) |
| Failure | After a completed attempt: fail iff `unit_interval(seed, "link", event_id, attempt) < p`; retry from full size until `max_attempts`, then `failed` | Common random numbers (D-08) |
| Deadline | `deliver_late` (default) or `drop` (expired entries removed at decision points, status `expired_dropped`) | BPv7 lifetime analogue (B-02) |
| Horizon | Remaining queued / not-yet-arrived events → `undelivered_at_horizon` | Conservation |
| Handoff | `ready = completed + ground_processing_ms`; webhook attempt k at `ready + (k−1)·backoff`, fails iff `unit_interval(seed, "webhook", id, k) < p`; success → workflow entry, ack = entry + `ack_delay_ms`; else `webhook_failed` | S07 |

## 2. Algorithm (per policy run)

```text
eff ← effective_windows(windows, outages, horizon)
for w in eff:
    t ← max(t, w.start)
    while t < w.end:
        admit arrivals with available_at ≤ t (queue_entry = available_at)
        drop expired (drop mode only)
        sample backlog (count, bytes)
        if queue empty: jump t to next arrival inside w, else leave window
        q ← policy.select(queue, t, LinkView(w.rate, w.end))     # heap if key is time-invariant
        dur ← tx_ms(q.remaining, w.rate)
        if t + dur ≤ w.end: complete attempt (success → delivered | failure → retry/failed)
        else: partial send until w.end, interruption++, t ← w.end
finalize leftovers → undelivered_at_horizon / expired_dropped
apply handoff to delivered records
```

Complexity: O(D log N) for static-key policies (heap), O(D·N) for Orbital Edge (scan, inlined), where D = decisions and N = backlog. The heap path is tested to give identical decisions, records and backlog to the scan path.

## 2a. Phase 5 additions

* **Irregular contact plans** (`contact_plan.kind = "irregular"`): window durations and gaps drawn uniformly from configured ranges with a plan-specific seed (`plan_seed`), independent of the workload seed, so all policies and all workload seeds of a cell see the same windows.
* **SLA scaling** (`scenario.sla_scale`): every SLA target of the priority policy is multiplied; the derived policy gets a distinct id (e.g. `wildfire-priority-sla-x0.5@0.1.0`).
* **Mechanism switches** on the Orbital Edge policy (`aging_enabled`, `deadline_order`, `demote_unmeetable`) and named variants in `policies.scheduling.ABLATIONS`: `oe_no_aging`, `oe_no_sla_order`, `oe_no_feasibility`, `priority_edf`. A variant is the same code with exactly the named mechanism(s) off; the inlined selection is tested equal to `min(sort_key)` for every variant.
* **Diagnostic flag** `SimEvent.sla_feasible` (idle-link feasibility) propagated to delivery records for feasible-only metrics; it does not influence scheduling.
* **Finding P5-06:** with feasibility demotion, a partially transmitted message that becomes unmeetable is passed over at the next decision point; its sent bytes are wasted (`wasted_bytes`). Left unchanged in v0.1 so the policy under test stays fixed.

## 3. v0.1 conditions vs future enhancements

| Condition | v0.1 | Future |
|---|---|---|
| Event arrivals (synthetic seeded / real public replay) | ✔ | Multi-source arrivals with de-duplication |
| Communication windows, capacity | ✔ constant rate | Elevation-dependent rate profile (B-23); multiple stations; probabilistic contacts (ION confidence) |
| Payload serialization size | ✔ | Compact encodings; per-class evidence sizes |
| Queue congestion | ✔ | — |
| Partial transmissions | ✔ resume / restart | Fit-check mode (do not start what cannot finish); proactive fragmentation |
| Link interruptions | ✔ scripted | Stochastic interruptions, Monte-Carlo sweeps |
| Retries | ✔ bounded, CRN | Ack-latency reliability classes (CFDP Class 2 / LTP red) |
| Deadline misses, failed delivery | ✔ | Value-decay functions instead of hard deadlines |
| Workflow acknowledgment | ✔ simulated | Real HTTP webhook sender (Standard Webhooks) |
| Load sweeps / sensitivity analysis | ✘ | v0.2 (spec/06 §3 item 5) |

## 4. Determinism guarantees (tested)

* No wall clock, no threads, no global RNG; workload generator uses `random.Random(f"{seed}|{scenario_id}|workload")`.
* Deterministic IDs (uuid5) and total-order tie-breaking in every policy.
* `test_engine_is_deterministic`, `test_written_outputs_are_byte_identical`, S09 repeat digests.

## 5. Known simplifications (must be stated with any result)

1. Queue entry = availability (zero ingest latency).
2. Single link; windows cannot overlap.
3. Constant rate per window; no coding/framing model beyond a fixed overhead.
4. The Orbital Edge "unmeetable" test uses the current window rate (heuristic if later windows are faster).
5. Lifecycle history in replay records first transmission start and counters, not every intermediate transition time.
6. Availability offset is a single controlled constant, not a distribution.
