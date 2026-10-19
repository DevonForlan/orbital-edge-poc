# 02 — Experiment & Validation Matrix

> Draft for internal review (2026-10-14), AI-assisted; requires human review. All S01–S10 are **Level 1 controlled simulations**; every contact, link, workload and SLA parameter is a CONTROLLED_ASSUMPTION unless the row says otherwise. Expected results are written as *what will be measured*, never as "Orbital Edge will win".

## Common controlled parameters (all scenarios unless overridden)

| Parameter | Value | Origin |
|---|---|---|
| Policies under test | `fifo`, `priority_only`, `orbital_edge` (+ `edf` as ablation in S02/S06 reports) | Brief / B-29, B-30 |
| Priority policy | `wildfire-priority@0.1.0` | CONTROLLED_ASSUMPTION |
| Epoch / horizon | 2026-01-01T00:00Z / 172,800 s (S10: first-observation hour / 259,200 s) | CONTROLLED_ASSUMPTION |
| Seed | 20261014 | Fixed |
| Contact plan | first window at 1,800 s, period 5,700 s, duration 600 s, 30 windows (S10: 45), 9,600 bit/s | CONTROLLED_ASSUMPTION (shape inspired by B-23; values not from any mission) |
| Per-message overhead | 64 bytes | CONTROLLED_ASSUMPTION (SABR's max(3%,100 B) rule, B-08, noted as alternative) |
| Inline evidence bytes | 20,000 per event (S10: 0) | CONTROLLED_ASSUMPTION, identical for every policy |
| Partial transmission | `resume` | CONTROLLED_ASSUMPTION (CFDP freeze/thaw analogue, B-09) |
| Expired handling | `deliver_late` | CONTROLLED_ASSUMPTION |
| Handoff | 2 s ground processing, 1 s ack delay, webhook retries with 5 s backoff | CONTROLLED_ASSUMPTION |
| Availability offset | 0 s | CONTROLLED_ASSUMPTION |

**Fairness rule (all scenarios):** one prepared workload (events, sizes, priorities, deadlines), one contact plan, one link/handoff model, one seed per scenario; the runner records an input fingerprint and re-checks it before every policy run. Policies differ only in *which queued entry is sent next*.

## Matrix

| ID | Hypothesis (measurable) | Input dataset | Controlled parameters (beyond common) | Baseline | Policy under test | Measurement methods | Expected invariant | Acceptance criteria | Limitations |
|---|---|---|---|---|---|---|---|---|---|
| **S01** Normal workload | With offered load well below capacity, all policies deliver all events; the difference in critical-event wait is reported as measured. | Synthetic, 150 detections, Poisson over 24 h, 10% in watch zones | — | FIFO, Priority-only | Orbital Edge | Per-policy metrics (`05`): delivered, queue/contention wait p50/p95 by level, SLA met, feasibility counts | I1–I7 hold; all events delivered | AC-F1..F4, AC-R1, AC-I1 | Synthetic attribute mix; single link |
| **S02** Congestion | Under sustained overload, priority-aware policies change critical-event wait relative to FIFO; the cost to lower levels (SLA, starvation) is measured. | Synthetic, 1,500 detections / 24 h | — | FIFO, Priority-only (+EDF ablation) | Orbital Edge | Critical queue & contention wait; SLA by level; lowest-level delivered / never transmitted; max backlog | I1–I6; offered load > capacity (utilization ≈ 1) | AC-F*, AC-I1, AC-M1 (all metrics reported incl. adverse) | Arrival process synthetic |
| **S03** Critical arrives late | A critical event arriving behind a large backlog waits for the backlog under FIFO; under priority-aware policies it is served at the next decision point. Measured per injected event. | Synthetic, 900 over 12 h + 3 injected level-1 events at 30,000 / 36,000 / 41,000 s | Injections in WZ-A, high confidence, FRP 80 MW | FIFO, Priority-only | Orbital Edge | Records of `*-inj-*` events: queue wait, completion, SLA, feasibility flag | Injected events present in every policy's records | AC-F*, AC-I1; per-injection table reported | 3 injected events only — illustrative, not statistical |
| **S04** SLA conflict | When urgent deadlines cannot all be met, a deadline-aware policy may meet more or fewer of them; met/missed and infeasible counts are reported. | Synthetic, 600 / 6 h, 60% in watch zones, 50% high confidence | — | FIFO, Priority-only | Orbital Edge | SLA met by level; infeasible-by-contact-plan counts | Infeasible events are counted as misses under every policy | AC-F*, AC-I1, AC-S1 | Deadline structure follows policy file |
| **S05** Link outage | Outages (whole windows and a 100 s mid-pass interruption) plus 5% per-attempt failure raise latency under every policy; invariants still hold. | Synthetic, 400 / 24 h | Outages 13,000–25,000 s and 41,600–41,700 s; failure 5%, 3 attempts | FIFO, Priority-only | Orbital Edge | Partial interruptions; attempts; failed; capacity after outages; latency/SLA | I1–I6; identical failure fate per (event, attempt) across policies (common random numbers) | AC-F*, AC-I1 | Scripted outages only |
| **S06** Low-priority starvation | Strict priority can leave low-priority events undelivered; aging bounds that wait at some cost to higher levels. Both effects measured. | Synthetic, 1,200 / 24 h, 45% in watch zones | — | FIFO, Priority-only (+EDF ablation) | Orbital Edge (aging step 1,800 s, max +2 levels, floor 2) | Lowest level delivered / never transmitted / max wait; level-1 wait (must not degrade by aging rule) | Aging never lets level ≥2 overtake level 1 (unit-tested invariant) | AC-F*, AC-I1, AC-M1 | One aging configuration |
| **S07** Workflow handoff | Delivered Event Objects enter a workflow via webhook with retries; with 30% per-attempt failure and 2 attempts, some fail; every delivered event ends acknowledged or failed — never silently lost. | Synthetic, 150 / 24 h | Webhook failure 30%, 2 attempts, 30 s backoff | — (policy-independent) | All three | Webhook success rate, attempts, workflow-entry latency, lifecycle completeness | acknowledged + webhook_failed = delivered; failed events have no workflow entry | AC-W1, AC-L1 | Simulated webhook; no real HTTP sender in v0.1 |
| **S08** Invalid event / missing provenance | Records claiming public origin without required provenance are rejected with reason codes and never queued. | Synthetic 50 + 4 injections (3 degraded, 1 control) | Degraded records relabelled as `public_dataset` with named fields removed | — | Ingest validator | Rejections with reason codes; accepted count; provenance completeness of accepted events | Exactly the removed fields are reported | AC-V1, AC-P1 | Synthetic relabelled records (declared) |
| **S09** Reproducibility | Same scenario + seed → byte-identical records and metrics, for every policy. | S02 workload | `repeat_runs = 5` | — | All | sha256 of records per run; output files compared byte-wise in tests | Identical digests | AC-R1, AC-R2 | Same machine/Python; cross-platform reproducibility not yet tested |
| **S10** Public dataset replay | Real FIRMS detections can be ingested into valid Event Objects with complete provenance and replayed under identical controlled link conditions. | **Real public data**: NASA FIRMS NOAA-20 VIIRS NRT snapshot 2026-10-14, Australia subset, 7,585 detections (P-06) | 45 windows; inline evidence 0; availability offset 0 (CONTROLLED_ASSUMPTION) | FIFO, Priority-only | Orbital Edge | Adapter errors; rejections; provenance completeness; per-policy metrics | Raw file hash verified; confidence stays categorical | AC-D1, AC-P1, AC-F* | Contact plan is not NOAA-20's; watch zones are in Italy, so no level-1 events in this subset; offset 0 is not an onboard time |

## Additional functional (non-scheduler) experiment

Event Object *added value* (contract completeness, provenance, lifecycle, workflow entry) is assessed separately from scheduler performance (S07, S08, S10, API tests). It is **not** mixed into the FIFO / Priority-only / Orbital Edge performance comparison: all three policies carry the same Event Object payload and the same workflow model.

## Phase 5 sensitivity sweep (added 2026-10-14)

Config `poc/sweeps/phase5_sensitivity.json` (all values CONTROLLED_ASSUMPTION), run with `python -m orbital_edge.cli sweep`. Center point + one-factor-at-a-time + 8 interaction cells = 21 cells, × 10 paired workload seeds, plus anchors A01 (S02 original) and A02 (S10 public replay); 8 policies (FIFO, Priority-only, EDF, Priority-only + EDF, Orbital Edge and three single-mechanism ablations) → 1,696 policy runs.

| Factor | Levels |
|---|---|
| A Workload | low 0.3 / medium 0.7 / high 1.0 (center) / overload 1.5 / severe overload 3.0 × reference capacity |
| B Capacity | 4,800 / 9,600 (center) / 19,200 bit/s |
| C Event distribution | critical-heavy / balanced (center) / low-priority-heavy |
| D Communication | regular (center) / irregular windows / interrupted (lost windows, mid-pass cuts, 5% attempt failure) |
| E SLA | relaxed ×2 / moderate ×1 (center) / tight ×0.5 |

Hypotheses are the seven Phase 5 questions (validation report §4); no outcome is presupposed. Outputs: `reports/phase5/*` (CSV/JSON), `reports/PHASE5_*.md`.

## Level 2 / Level 3 experiments (defined, not runnable)

| ID | Description | Status |
|---|---|---|
| L2-S2 | Replay with the Sentinel-2 public profile | Blocked: contact windows, event-channel share and availability latency not public (`L2_sentinel2.json`) |
| L2-P2 | Replay with the Φsat-2 public profile | Blocked: downlink rate, contact windows, event size and availability latency not public (`L2_phisat2.json`) |
| L3-TAS | Replay with a TAS representative operational baseline, comparing Orbital Edge to **TAS's current delivery policy** | Blocked: all parameters TAS_INPUT_REQUIRED (`L3_tas_template.json`) |

The runner refuses these with `ScenarioNotRunnable` and lists the missing parameters (tested).
