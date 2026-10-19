# 01 — Domain Research (Phase 1)

> Internal pre-validation research for the Orbital Edge as a Service concept. Prepared 2026-10-14 with AI assistance; **requires human review before use** (applicable AI usage policy). Not official documentation, not legal or commercial advice. Source IDs refer to `04_SOURCE_REGISTER.md`.

## 0. Inputs and method

| Input | Status |
|---|---|
| `orbital_edge_poc_context.md` | **Not found** anywhere in the project directory (searched 2026-10-14). Listed as a missing input. |
| "Orbital Edge PoC Specification v0.1" | **Not found** as a file. The earlier session logs (P-05) contain only deck-building work. The **Supporting Document (P-01)** and **Reader Deck (P-02)** contain the closest thing to a v0.1 baseline (hypotheses H1–H4, Stages 0–4, indicative schema). This research treats P-01/P-02 + the task brief as the v0.1 baseline. |
| Existing proposal / decks | Read in full: P-01, P-02, P-03 (the owner's proposal and meeting decks), P-04 (third-party programme presentation; content not reproduced). |
| Existing code | None existed before this round. |

Method: four parallel research passes (Topics A, B, C, D+E) that read primary sources (ESA, NASA, CCSDS, IETF, OGC, W3C, official GitHub repos, peer-reviewed papers). Search snippets were used only to locate sources. Where a primary source could not be opened, the claim is tagged UNVERIFIED. **Absence of evidence is never interpreted as absence of competitors.**

---

## A. Existing space capabilities

### A.1 Findings

| # | Finding | Tag | Sources |
|---|---|---|---|
| A1 | Onboard detection with downlink prioritization is a >20-year-old concept: NASA EO-1 Autonomous Sciencecraft (2003–2017) detected trigger conditions onboard and re-planned activities "including downlink" to "downlink only the highest value science data". | VERIFIED_PUBLIC_FACT | A-31 |
| A2 | ESA Φsat-2 (launched 16 Aug 2024; 6U, SSO 510 km, S/X-band) runs six uploadable/chainable onboard AI apps, including **PhiFireAI developed by Thales Alenia Space**, which "if no fire or burnt areas are detected" returns no data. The cloud app is meant to "enable prioritization of data to be downlinked". | VERIFIED_PUBLIC_FACT | A-03, A-04, A-06 |
| A3 | Φsat-2 originally planned to send only AI results, but ESA "now provide[s] users with an entire collection of Level 1 data products". | VERIFIED_PUBLIC_FACT | A-07 |
| A4 | No published Φsat-1/Φsat-2 figures were found for data-reduction ratio, alert latency or in-orbit PhiFireAI performance. | ENGINEERING_INFERENCE (absence ≠ non-existence) | A-01, A-03..A-07, C-23..C-25 |
| A5 | Sentinel-2 is product-first: only L1C/L2A are released; data reach ground via core stations and the EDRS laser relay (system rate up to 1.8 Gbit/s); without relay "delays of up to 90 minutes". No onboard event product. | VERIFIED_PUBLIC_FACT | A-08..A-13 |
| A6 | **OroraTech** documents an operational chain for wildfire: onboard ML detection → "high priority downlink" → clustering → notifications → REST "Fire API" with GeoJSON; "the primary source of latency stems from waiting for ground station overpasses". | SOURCE_DOCUMENT_CLAIM (vendor guide hosted by NASA CSDA) | A-19, A-20 |
| A7 | Ubotica CogniSAT-6 claims "end-to-end latency of just 10 minutes, from image capture to insight delivery" over ISL; Satellogic Merlin "Up To 10 mins Delivery (Edge Processed, Intersatellite Delivery)"; Planet Pelican-4 ran onboard detection (2026). | SOURCE_DOCUMENT_CLAIM | A-16, A-24, A-26 |
| A8 | Ground-side fire alerting exists and is free: NASA FIRMS email alerts by AOI (NRT within ~3–4 h, best effort); EFFIS (2–3 h), GWIS (daily). | VERIFIED_PUBLIC_FACT (the latency figures are SOURCE_DOCUMENT_CLAIM) | A-32..A-34, C-03 |
| A9 | Product-arrival notification plumbing exists: CDSE PUSH/PULL subscriptions; Planet Subscriptions API with webhooks. | VERIFIED_PUBLIC_FACT | A-25, A-36 |
| A10 | Ground-station-as-a-service SLAs found are API-availability SLAs (AWS Ground Station 99.9% on scheduling API calls), not per-event delivery-latency SLAs. Leaf Space advertises "priority allocation" without public terms. Azure Orbital Ground Station was retired (Dec 2024). | VERIFIED_PUBLIC_FACT (AWS); SOURCE_DOCUMENT_CLAIM (Leaf); UNVERIFIED (Azure: primary page timed out) | A-37..A-40 |
| A11 | No public, contractual, per-event delivery-latency SLA was found. | ENGINEERING_INFERENCE — absence of evidence only; such terms may exist privately | — |

### A.2 Answers to the research questions

**What already exists?** Onboard detection and filtering (many missions), onboard app platforms, low-latency transport (EDRS, commercial ISL claims), closed single-vertical event-first delivery (OroraTech), free ground-side alerts (FIRMS), notification plumbing (CDSE, Planet) and API-scheduled ground stations. (ENGINEERING_INFERENCE from A1–A10.)

**What can Orbital Edge reuse rather than build?** Detection outputs (FIRMS, vendor APIs, Φsat-style app outputs), ground contact (GSaaS APIs), notification patterns (webhooks, PUSH/PULL), and existing event shapes (FIRMS fields, OroraTech hotspot/cluster model, GDACS alert levels). Orbital Edge should not build detection models, onboard runtimes or ground stations — consistent with its post-detection positioning. (ENGINEERING_INFERENCE.)

**Which differentiators lack evidence?**

| Assumed differentiator | Evidence status |
|---|---|
| "Nobody delivers prioritized events" | **Contradicted for wildfire** (A6). Must not be claimed. |
| Minutes-scale latency | Already claimed by several vendors (A6, A7). A ground-side layer cannot remove the dominant term — waiting for the next contact (A6, A-42). |
| Bandwidth reduction via "compact" Event Objects | Not evidenced. Our own measurement: a v0.1 Event Object in canonical JSON is ~4.3–4.7 KB (see §F). No reduction claim is supported yet. |
| Per-event SLA guarantee | No public evidence of offer or demand (A10, A11). |
| Event-only delivery replacing imagery | Weakened by Φsat-2's move to full L1 release (A3). |

**Is Orbital Edge just integration?** **Yes — every component exists** (ENGINEERING_INFERENCE). What was *not* found publicly is a **provider-neutral post-detection layer** that (a) normalizes heterogeneous detections into one contract without distorting source semantics, (b) applies customer-defined, versioned priority and **measures** SLA compliance per event, (c) orchestrates delivery under constraints with honest feasibility reporting, and (d) hands events into operational workflows with lifecycle, provenance and acknowledgment. Vertically integrated offerings (OroraTech) and data plumbing (CDSE, Planet) each cover part of this.

**Where is the testable integration value?** (ENGINEERING_INFERENCE — hypotheses, not conclusions.)
1. A verifiable per-event timeline (observation → availability → queue → delivery → workflow → ack), with p50/p95 — the PoC measures this in simulation.
2. Priority-aware delivery that does not starve low-priority events and does not pretend infeasible SLAs are achievable — the PoC tests this against FIFO and strict priority.
3. Source-faithful normalization (e.g., categorical vs percent confidence) with complete provenance — the PoC tests this on real FIRMS data.
4. SLA *accounting and escalation* rather than SLA *promises*.
5. Multi-source fusion / de-duplication — **not** in v0.1, future work.

---

## B. Space communication and scheduling

| # | Finding | Tag | Sources |
|---|---|---|---|
| B1 | CCSDS 734.3-B-1 (SABR, July 2019) models a contact as start, end, sender, receiver and a **mean rate**; volume = duration × rate; contacts cannot overlap. ION's `a contact` uses the same fields (rate in bytes/s). | VERIFIED_PUBLIC_FACT | B-08, B-17 |
| B2 | SABR estimates per-bundle convergence-layer overhead as max(3% of size, 100 bytes) and assumes strict priority between levels. | VERIFIED_PUBLIC_FACT | B-08 |
| B3 | **BPv7 (RFC 9171) removed QoS markings** ("Removes Quality of Service markings"); BPv6 (RFC 5050) had bulk/normal/expedited; CCSDS 734.2-B-1 (BPv6-based) adds ECOS (critical flag + 0–255 ordinal). An ECOS-for-BPv7 draft expired. | VERIFIED_PUBLIC_FACT | B-02, B-03, B-06 |
| B4 | CCSDS BPv7 exists as Pink Book 734.2-P-1.1 (Apr 2023) and Experimental Orange Book 734.20-O-1 (Apr 2025); no BPv7 Blue Book was found. | VERIFIED_PUBLIC_FACT (documents); UNVERIFIED (absence of a newer Blue Book — index did not render) | B-06b, B-06c |
| B5 | Interruptions: RFC 4838 reactive fragmentation for partially transferred bundles; CFDP (727.0-B-5) freezes/thaws transactions at window boundaries; LTP suspends timers across scheduled outages; TM/AOS link layers do no retransmission, and virtual-channel multiplexing priority is "mission specific". | VERIFIED_PUBLIC_FACT | B-01, B-05, B-07, B-09, B-11, B-12 |
| B6 | Pass durations depend strongly on geometry: "around ten minutes" and "four to five good contacts every day" (L2D2, SIGCOMM '21); ~4 min (30° mask) vs 13 min (0° mask) for a 600 km zenith pass. | SOURCE_DOCUMENT_CLAIM | B-23, B-24 |
| B7 | EDF is optimal for preemptive scheduling under Liu & Layland assumptions; non-preemptive EDF is optimal only among non-idling schedulers; under overload EDF suffers a "domino effect", and deadline-then-value scheduling with rejection performs better. | VERIFIED_PUBLIC_FACT (papers read); simulation results SOURCE_DOCUMENT_CLAIM | B-28, B-29, B-30 |
| B8 | Real EO downlink scheduling (RADARSAT-2) has deadlines, priorities, non-preemption, and is "usually oversubscribed". | VERIFIED_PUBLIC_FACT | B-25 |
| B9 | "Orbital Edge Computing" is an established academic term (Denby & Lucia, ASPLOS '20). | UNVERIFIED (abstract-level) | B-26 |

**Appropriate for ground simulation (ENGINEERING_INFERENCE):** contact windows as `[start, end)` with constant rate; per-message size + overhead; gaps; deadlines; priority classes; partial transmission with resume or restart; non-preemptive message service; scripted outages; seeded failures; FIFO / strict priority / EDF / priority-aware deadline policy with aging.

**Must not be claimed:** CCSDS/BP/LTP/CFDP compliance, DTN or CGR support, flight software, EDF "proven optimal" for this setting, link-physics fidelity, mission-specific pass figures, or that the ground layer controls space-segment downlink order.

**Implication for positioning (ENGINEERING_INFERENCE):** since BPv7 carries no priority and TM/AOS leave multiplexing to missions, priority/SLA is legitimately an *application/orchestration-layer* concern — which is where Orbital Edge sits. The name's proximity to "Orbital Edge Computing" (B9) should be acknowledged in external material to avoid confusion with onboard computing.

---

## C. Public data (summary — full catalog in `02_PUBLIC_DATASET_CATALOG.md`)

| # | Finding | Tag | Sources |
|---|---|---|---|
| C1 | FIRMS keyless NRT CSV header (VIIRS): `latitude,longitude,bright_ti4,scan,track,acq_date,acq_time,satellite,confidence,version,bright_ti5,frp,daynight` — no `instrument`, no `type`. Confirmed again in our own snapshot (P-06). | VERIFIED_PUBLIC_FACT | C-09, P-06 |
| C2 | VIIRS `confidence` is categorical (low/nominal/high), defined by sun glint, a 15 K I4 anomaly and saturation — **not a probability**. The keyless CSV uses full words; other products use L/N/H or 7/8/9. | VERIFIED_PUBLIC_FACT | C-02, C-07 |
| C3 | MODIS `confidence` is 0–100%, with guide classes 0–<30 low, 30–<80 nominal, 80–100 high. | VERIFIED_PUBLIC_FACT | C-02, C-06 |
| C4 | `acq_date`/`acq_time` are overpass times (UTC). FIRMS records carry **no** downlink, processing-complete or publish time. | VERIFIED_PUBLIC_FACT (fields) / ENGINEERING_INFERENCE (consequence) | C-02 |
| C5 | FIRMS NRT "within 3 hours of a satellite observation (on a best-effort basis)"; RT/URT (US/Canada) faster. | SOURCE_DOCUMENT_CLAIM | C-03 |
| C6 | Data licence: NASA data CC0 unless marked; FIRMS asks for acknowledgment; LANCE data "as is". | VERIFIED_PUBLIC_FACT | C-03, C-11, C-12 |
| C7 | S-NPP observation delivery ends 2 Nov 2026; use NOAA-20/21. | VERIFIED_PUBLIC_FACT | C-03 |
| C8 | Φsat-2 publishes no downlink rate, contact schedule, data volume or onboard-to-ground latency. | VERIFIED_PUBLIC_FACT (absence on official pages) | C-23..C-25 |

---

## D. Event data standards

| Standard | Status (verified) | Fit for Event Object | Decision |
|---|---|---|---|
| CloudEvents 1.0.2 | Latest core spec; CNCF graduated 2024-01-25. Required: `id`, `source`, `specversion`, `type`; extension names `[a-z0-9]` only | Envelope | **Adopt as a mapping** (`orbital_edge.events.cloudevents`); SLA/priority stay in `data`. Claim only "envelope intended to satisfy CloudEvents required attributes" (tested). |
| GeoJSON RFC 7946 | Proposed Standard, 2016; `[lon, lat]`, WGS 84 | Geometry | **Adopt** for `normalized.geometry` (validated ranges). |
| JSON Schema 2020-12 | Current; Pydantic v2 emits 2020-12-compatible schemas, no `$schema` by default | Contract | **Adopt**: committed schemas with `$schema`/`$id`, drift test. |
| STAC 1.1.0 | Catalog of assets | Evidence references only | Not adopted for events; **no conformance claim**. |
| OGC API Features / Processes / EDR; EDR Part 2 Pub/Sub (23-057r1, approved 2024) | Approved standards, EDR-scoped pub/sub | Not an operational event model | Reference only; **no claim**. OGC 23-013 is a Discussion Paper, not a standard. |
| W3C PROV (DM/O Recommendations; PROV-JSON a Member Submission) | — | Provenance vocabulary | "PROV-inspired" block; **no conformance claim**. |
| OpenLineage 2-0-2 | Pipeline lineage | Poor per-event fit, heavy | Not adopted. |
| CAP 1.2 (OASIS) | Alerting standard; **lat,lon order** (opposite of GeoJSON) | Priority vocabulary, future export | Not in v0.1; possible future CAP export adapter. |
| Standard Webhooks v1 | Spec (Apache-2.0) | Webhook signing / idempotency | Future (v0.2) when a real webhook sender exists. |

Sources: D-01..D-26. Over-engineering avoided: no STAC/OGC API server, no message broker, no PROV-O RDF, no CloudEvents binary/batch modes.

---

## E. Comparable open-source systems (summary — full table in `03_EXISTING_SOLUTIONS_COMPARISON.md`)

* **Used:** FastAPI (MIT), Pydantic 2 (MIT), pytest (MIT), uvicorn, httpx, jsonschema, Python stdlib (`heapq`, `hashlib`, `csv`).
* **Considered, not used in v0.1:** SimPy (MIT) — our model is small enough that a ~200-line deterministic engine with integer-millisecond time, no generators and common-random-number failure draws is easier to reason about and test; SimPy remains a drop-in option if process-style models are needed later (decision D-07 in `spec/07`).
* **Reference only:** ION-DTN, HDTN, dtn7-rs, pydtnsim, JPL DtnSim, Temporal, Svix.
* **Avoid as components (licence/platform):** n8n (Sustainable Use License), Convoy (ELv2 since v24.9), Hook0 (SSPL), dtn7-go / Ohsaki dtnsim (GPL-3.0), Celery/Airflow (no native Windows), Argo Events (Kubernetes).
* No third-party code was copied.

---

## F. Own measurements made during this round (ENGINEERING_INFERENCE from the PoC code)

| Observation | Value | How measured |
|---|---|---|
| Size of a v0.1 Event Object (canonical JSON, excluding `simulation` block) | ≈4.1–4.7 KB per event (synthetic 4.1–4.4 KB; real FIRMS rows 4.6–4.7 KB; measured in S01, S02, S10) | `delivery.serialized_size_bytes`, computed by `finalize_event` for S01/S10 events |
| Time span of the FIRMS keyless "24h" NOAA-20 file downloaded 2026-10-14 | ~46 h of acquisitions | `acq_date`/`acq_time` min/max in P-06 |
| SLA feasibility under the S01–S09 controlled contact plan (95-min period, 10-min windows) | a 900 s critical target is physically unmeetable for detections that become available during the ~85-min gap | runner's idle-link feasibility check (`sla_feasibility_by_contact_plan`) |

The first point matters for positioning: the v0.1 contract is verbose by design (explicit provenance, timestamps with basis, verbatim source attributes). Any bandwidth argument would require a separate compact encoding and its own validation; none is claimed.
