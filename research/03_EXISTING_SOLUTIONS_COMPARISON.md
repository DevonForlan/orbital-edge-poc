# 03 — Existing Solutions Comparison

> Internal pre-validation research (2026-10-14), AI-assisted; requires human review. Source IDs → `04_SOURCE_REGISTER.md`. A missing row means "not found in this research", **not** "does not exist".

## 1. Space-domain capabilities vs. the Orbital Edge chain

Columns follow the Orbital Edge chain. ● = documented in the source; ◐ = partially / claimed without detail; ○ = not found in the sources read; — = not applicable.

| Offering | Detection | Event object / structured output | Priority / SLA | Delivery orchestration | API / dashboard | Workflow ack / lifecycle | Evidence tag | Sources |
|---|---|---|---|---|---|---|---|---|
| NASA EO-1 ASE (2003–2017) | ● onboard triggers | ◐ summary products | ◐ downlink replanning by value | ◐ onboard replanning | ○ | ○ | VPF | A-31 |
| ESA Φsat-2 (incl. PhiFireAI by TAS) | ● onboard AI apps | ◐ AI results | ◐ cloud app "enable prioritization of data to be downlinked" | ○ (KSAT pass → platform) | ◐ Insula platform | ○ | VPF | A-03..A-07 |
| Sentinel-2 | — (no onboard event product) | ○ (products only) | ○ | ● EDRS relay / ground stations | ● CDSE catalogue | ○ | VPF | A-08..A-13 |
| OroraTech OT-NRT (wildfire) | ● onboard ML | ● hotspots + clusters (GeoJSON) | ◐ "high priority downlink" (no public SLA) | ◐ | ● Fire API + WFS frontend | ◐ notifications; no ack documented | SDC | A-19, A-20 |
| Ubotica CogniSAT-6 | ● onboard AI | ◐ "insights", ship lists | ○ | ● ISL, ~10 min claim | ◐ mobile app | ○ | SDC | A-15, A-16 |
| Satellogic Merlin | ◐ edge processed | ○ | ○ | ◐ "Up To 10 mins Delivery" | ○ | ○ | SDC | A-26 |
| Planet Pelican + Subscriptions API | ◐ onboard demo (2026) | ◐ GeoJSON insights | ○ | ● cloud delivery | ● API, webhooks on progress | ○ | SDC / VPF (API docs) | A-24, A-25 |
| NASA FIRMS | ● ground processing of VIIRS/MODIS | ● CSV/SHP/JSON records | ○ (no priority; alerts "only if a fire/hotspot was detected") | ● NRT/RT/URT tiers | ● maps, API, email alerts | ○ | VPF | A-32, C-02, C-03 |
| EFFIS / GWIS | ● (uses FIRMS) | ● layers | ○ | ◐ periodic updates | ● portal | ○ | VPF | A-33, A-34 |
| Copernicus EMS Rapid Mapping | ● human/analyst | ● map products | ◐ activation-driven, rush mode | ● | ● portal | ◐ activation workflow | VPF | A-35 |
| CDSE subscriptions | — | ○ (product events created/modified/deleted) | ○ | ● PUSH/PULL | ● | ○ | VPF | A-36 |
| AWS Ground Station | — | — | ◐ SLA = scheduling-API uptime 99.9% | ● contact scheduling | ● API | ○ | VPF | A-37, A-38 |
| Leaf Space Leaf Line | — | — | ◐ "priority allocation" (terms not public) | ● | ● API | ○ | SDC | A-40 |
| KSAT (KSATlite / Hyper) | — | — | ○ (availability depends on "operational priorities") | ● | ● | ○ | SDC | A-41, A-42 |
| **Orbital Edge v0.1 PoC (this work)** | — (external, by design) | ● Event Object contract v0.1 | ● versioned rules, reason codes, SLA targets + feasibility | ◐ simulated only | ◐ API skeleton | ● lifecycle state machine, simulated webhook ack | Own code (not a product) | `poc/` |

**Reading the table (ENGINEERING_INFERENCE):** detection, transport and notification are well covered by existing actors. Every column for Orbital Edge is either a contract/policy definition or a simulation. The concept's distinct contribution, if any, would be in combining the last four columns *provider-neutrally* with measured, auditable per-event SLA accounting — which this table shows is not documented publicly, but which also has **no demonstrated demand** yet.

## 2. Overlap risk and positioning

| Risk | Evidence | Mitigation in the v0.1 spec |
|---|---|---|
| Re-inventing a vertical fire product | OroraTech chain (A-20) | Orbital Edge stays post-detection and source-agnostic; wildfire is a *test domain*, not a product claim |
| Promising latency that physics forbids | KSAT/OroraTech: dominant latency = waiting for contact (A-20, A-42) | Runner reports SLA feasibility per event against the contact plan; never hides infeasible SLAs |
| Claiming bandwidth reduction | v0.1 Event Object ≈4.1–4.7 KB (01 §F) | No reduction claim; compact encoding listed as future work |
| Confusion with "Orbital Edge Computing" (onboard) | Denby & Lucia ASPLOS '20 (B-26) | State explicitly: ground-side post-detection orchestration |
| Users reject event-only delivery | Φsat-2 pivot to full L1 release (A-07) | Event Objects carry evidence references; raw data path remains |

## 3. Open-source building blocks

| Project | URL | Licence (verified) | Maintenance (2026-10-14) | Core function | Deployment cost | Reuse level | Fit for this PoC |
|---|---|---|---|---|---|---|---|
| FastAPI | github.com/fastapi/fastapi | MIT | 0.143.0 (2026-10-08) | HTTP API | pip | Dependency | **Used** |
| Pydantic v2 | github.com/pydantic/pydantic | MIT | 2.14.1 (2026-10-11) | Models + JSON Schema 2020-12 | pip | Dependency | **Used** |
| pytest | github.com/pytest-dev/pytest | MIT | 9.1.1 | Tests | pip | Dependency | **Used** |
| jsonschema | (PyPI) | MIT (UNV — not checked in research) | 4.26.0 installed | Schema validation in tests | pip | Test dependency | **Used (tests only)** |
| uvicorn | (PyPI) | BSD-3-Clause (UNV) | 0.54.0 installed | ASGI server | pip | Runtime | **Used** |
| SimPy | gitlab.com/team-simpy/simpy | MIT | 4.1.2 (2026-05) | Process-based DES | pip, pure Python | Library | Considered; **not used in v0.1** (decision D-07) |
| salabim | github.com/salabim/salabim | MIT | 26.0.8 | DES + animation | pip | Library | Not needed |
| Ciw | github.com/CiwPython/Ciw | MIT | 3.2.7 (2025-12) | Queueing-network DES | pip | Library | Possible future cross-check |
| ION-DTN | github.com/nasa-jpl/ION-DTN | Caltech BSD-style | 4.2.0 (2026-08) | BPv7 stack + CGR | C build, Linux-first | Reference | Reference only |
| HDTN | github.com/nasa/HDTN | Apache-2.0 | v3.0.0 (2026-08) | High-rate DTN | C++/Boost build | Reference | Reference only |
| dtn7-rs | github.com/dtn7/dtn7-rs | MIT / Apache-2.0 | last release 2024-03 | BPv7 daemon | Rust | Reference | Reference only |
| pydtnsim | github.com/ducktec/pydtnsim | MIT | 0.1.1 (2021, dormant) | DTN sim with CGR | pip | Design reference | Read-only reference |
| JPL DtnSim | github.com/msancheznet/dtnsim | BSD-style vs Apache (conflict) | R2019b | DTN network sim | Python | Reference | Re-check licence before any use |
| Temporal | github.com/temporalio/temporal | MIT | v1.32.1 (2026-10) | Durable workflows | Server + DB | Reference | Possible production target; too heavy now |
| Prefect | github.com/PrefectHQ/prefect | Apache-2.0 | 3.8.8 | Data pipelines | Heavy deps | — | Not needed |
| Celery | github.com/celery/celery | BSD-3-Clause | 5.6.3 | Task queue | Broker; Windows unsupported | — | Avoid (Windows) |
| Airflow | github.com/apache/airflow | Apache-2.0 | 3.3.2 | Batch DAGs | POSIX only | — | Avoid |
| n8n | github.com/n8n-io/n8n | **Sustainable Use License** (not OSI) | 2.43.4 | Workflow automation | Node.js | — | **Avoid** (licence) |
| Argo Events | github.com/argoproj/argo-events | Apache-2.0 | v1.9.11 | K8s eventing | Kubernetes | — | Avoid (K8s) |
| Svix | github.com/svix/svix-webhooks | MIT | v2.8.0 | Webhook service | Server + Postgres + Redis | Reference | Reference for retry/signing |
| Convoy | github.com/frain-dev/convoy | **ELv2** since v24.9 (MPL-2.0 earlier) | v26.9.0 | Webhook gateway | Server | — | **Avoid** (licence) |
| Hook0 | github.com/hook0/hook0 | **SSPL v1** | 2026-09 | Webhook service | Server | — | **Avoid** (licence) |
| Standard Webhooks | github.com/standard-webhooks/standard-webhooks | Apache-2.0 (spec); lib MIT | spec v1.0.0 | Signing/idempotency spec | none | Spec | Adopt in v0.2 when real webhooks are sent |
| cloudevents sdk-python | github.com/cloudevents/sdk-python | Apache-2.0 | 2.2.0 ("things might … break") | CloudEvents | pip | Test oracle | Optional (v0.2) |
| OpenLineage / Marquez | github.com/OpenLineage/OpenLineage | Apache-2.0 | 1.54.0 | Pipeline lineage | Java + Postgres (Marquez) | — | Not adopted |
| prov | github.com/trungdong/prov | MIT | 3.2.2 | PROV-DM library | pip | Optional | Possible PROV-JSON export later |
| pystac | github.com/stac-utils/pystac | Apache-2.0 | 1.15.2 | STAC | pip | Optional | Only for evidence items later |

Sources: E-01..E-32, D-26. All third-party projects are used only as dependencies or design references; **no third-party code was copied.**
