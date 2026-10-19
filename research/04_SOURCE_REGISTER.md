# 04 — Source Register

> Internal pre-validation research, prepared 2026-10-14 with AI assistance. **Requires human review before any use** (applicable AI usage policy). Not official documentation.

Every source cited in `research/`, `spec/` and `design/` by ID is listed here. All web sources were accessed on **2026-10-14** unless the row says otherwise. Rows A–E are merged verbatim from the four research notes (scratchpad working notes), with only the column layout normalized.

Evidence tags used across the documents:

| Tag | Meaning |
|---|---|
| VERIFIED_PUBLIC_FACT | Read in the primary source (agency page, standard, RFC, paper full text, repo LICENSE, PyPI/GitHub API) or observed by a direct probe on 2026-10-14. |
| SOURCE_DOCUMENT_CLAIM | Read in the source, but it is the source's own assertion (vendor claim, target, self-description) or an existing project document's statement. Not independently checked. |
| ENGINEERING_INFERENCE | Our reasoning from the evidence. |
| CONTROLLED_ASSUMPTION | A parameter chosen by us for a controlled simulation. Not a claim about any real system. |
| UNVERIFIED | Snippet-level, secondary, or the primary source could not be opened. Do not rely on it without checking. |
| TAS_INPUT_REQUIRED | Cannot be determined from public sources; needs Thales Alenia Space input. |

## P — Project documents and artefacts (local)

| ID | Title | Owner | Location | Type | Access date | What it supports |
|---|---|---|---|---|---|---|
| P-01 | Orbital Edge as a Service — Supporting Explanatory Document for TAS Internal Assessment | Devon Tseng / Devonian Signal | `Orbital_Edge_Collaboration_Assessment_Supporting_Document.docx` | Project document | 2026-10-14 | Concept, H1–H4 hypotheses, Stage 0–4 path, indicative Event Object schema (App. A), candidate use cases — the de-facto v0.1 baseline (SOURCE_DOCUMENT_CLAIM) |
| P-02 | Orbital Edge as a Service — Early-Stage Collaboration Assessment Reader Deck (16 slides) | Devon Tseng / Devonian Signal | `Orbital_Edge_Collaboration_Assessment_Reader_Deck.pptx` | Project deck | 2026-10-14 | Same concept, status table, staged path |
| P-03 | Orbital Edge SBC meeting decks (5-page, SIMPLE 3-page, WITH_APPENDIX 8-page), 2026-10-12 | Devon Tseng | `Orbital_Edge_SBC_Meeting_Business_Value_*.pptx` | Project decks | 2026-10-14 | Current positioning, Appendix B Event Object fields, Appendix E 'what needs TAS input' |
| P-04 | Third-party programme presentation received in the Space Business Catalyst context | Thales Alenia Space | Not included in this repository (kept locally by the project owner; redistribution not confirmed) | Third-party document | 2026-10-14 | Programme context only; no content reproduced and no parameters used in this project |
| P-05 | Previous session logs (deck-building turns 1–3) | Claude Code session | `.claude/conversation-logs/` | Session log | 2026-10-14 | Confirms no PoC specification v0.1 was produced in earlier sessions |
| P-06 | NASA FIRMS NOAA-20 VIIRS C2 NRT keyless global CSV snapshot | NASA LANCE FIRMS (data) | `poc/datasets/public/firms_noaa20_viirs_nrt_global_24h/` (+ `.provenance.json`) | Public dataset snapshot | downloaded 2026-10-14T02:26:35Z | 84,229 detections, sha256 `2c40b471…f1e`; used by S10 and tests (VERIFIED_PUBLIC_FACT for header/values observed) |

## A — Topic A — Existing space capabilities

| ID | Title | Publisher | URL | Type | Access date | What it supports |
|---|---|---|---|---|---|---|
| A-01 | Φsat (Φsat-1 mission page) | ESA | https://www.esa.int/Applications/Observing_the_Earth/Phsat | official | 2026-10-14 | Φsat-1 launch, purpose, no figures |
| A-02 | CloudScout: A Deep Neural Network for On-Board Cloud Detection on Hyperspectral Images | MDPI Remote Sensing 12(14):2205 | https://www.mdpi.com/2072-4292/12/14/2205 | paper | 2026-10-14 (HTTP 403, not read) | Φsat-1 ground test accuracy (UNV) |
| A-03 | Φsat-2 mission page | ESA | https://www.esa.int/Applications/Observing_the_Earth/Phsat-2 | official | 2026-10-14 | Launch 16 Aug 2024, 6 apps, 1-yr life |
| A-04 | The ESA Φsat-2 mission: an AI empowered 6U CubeSat for EO (WGISS#61, Mar 2026) | ESA / CEOS | https://ceos.org/document_management/Working_Groups/WGISS/Meetings/WGISS-61/7.4_Phisat-2_ESA%20V3.pdf | official | 2026-10-14 | Φsat-2 specs, apps, cloud-based downlink prioritization, ops phase, extension, user stats |
| A-05 | Phisat-2 launch | Open Cosmos | https://open-cosmos.com/news/phisat-2-launch | company | 2026-10-14 | App list/developers, NMF upload |
| A-06 | AI for wildfire detection | ESA | https://www.esa.int/Applications/Observing_the_Earth/Phsat-2/AI_for_wildfire_detection | official | 2026-10-14 | PhiFireAI description |
| A-07 | Φsat-2 begins science phase for AI Earth images | ESA | https://www.esa.int/Applications/Observing_the_Earth/Phsat-2/Phsat-2_begins_science_phase_for_AI_Earth_images | official | 2026-10-14 | Commissioning end, pivot to full L1 release, KSAT Svalbard, Insula |
| A-08 | S2 Products | Copernicus SentiWiki | https://sentiwiki.copernicus.eu/web/s2-products | official | 2026-10-14 | Product levels and release policy |
| A-09 | S2 Mission | Copernicus SentiWiki | https://sentiwiki.copernicus.eu/web/s2-mission | official | 2026-10-14 | Revisit, 490 Mbps stream, L2A systematic |
| A-10 | Sentinel-2 Facts and figures | ESA | https://www.esa.int/Applications/Observing_the_Earth/Copernicus/Sentinel-2/Facts_and_figures | official | 2026-10-14 | Orbit, swath, EDRS laser link |
| A-11 | EDRS confirms services for Copernicus | ESA | https://www.esa.int/Applications/Observing_the_Earth/Copernicus/European_Data_Relay_System_confirms_services_for_Copernicus_in_cooperation_with_the_European_Commission | official | 2026-10-14 | 1.8 Gbps, S1/S2 anchor users, 2015-2021 (+2028 option) |
| A-12 | Laser communications (EDRS) | ESA | https://www.esa.int/Applications/Telecommunications_Integrated_Applications/EDRS/Laser_communications | official | 2026-10-14 | 10 of 100 min contact; x4 contact; 55 s link set-up |
| A-13 | Data relay satellite ready for service | ESA | https://www.esa.int/Applications/Connectivity_and_Secure_Communications/Data-relay_satellite_ready_for_service | official | 2026-10-14 | EDRS-C; up to 90 min delays without relay |
| A-14 | Timeliness and frequency of Sentinel products explained | CREODIAS (CloudFerro) | https://creodias.eu/cases/timeliness-and-frequency-of-sentinel-satellite-products-explained/ | company | 2026-10-14 | S2 NTC 24 h; Copernicus NRT <3 h |
| A-15 | Ubotica's CogniSAT-6 launch... Live Earth Intelligence | Ubotica | https://www.ubotica.com/news/uboticas-cognisat-6-spaceai-enabled-satellite-unlocks-live-earth-intelligence | company | 2026-10-14 | <5 min target, ISL, mobile app, ship messages |
| A-16 | One Year of CogniSAT-6 | Ubotica | https://www.ubotica.com/news/one-year-of-cognisat-6-pioneering-live-earth-intelligence | company | 2026-10-14 | 10 min capture-to-insight claim |
| A-17 | Flight of Dynamic Targeting on the CogniSAT-6 Spacecraft | arXiv 2509.05304 (JPL/Ubotica) | https://arxiv.org/abs/2509.05304 | paper | 2026-10-14 | DT concept, launch Mar 2024, status in progress |
| A-18 | CogniSAT-XE2 product page | Ubotica | https://ubotica.com/?p=9029 | company | 2026-10-14 | Heritage claims; no specs on page |
| A-19 | First on-orbit fire detection technology by OroraTech | OroraTech | https://ororatech.com/first-on-orbit-fire-detection-technology-by-ororatech/ | company | 2026-10-14 | 3-minute alert claim via ISL |
| A-20 | OroraTech Level-2 ActiveFire Product User Guide v1.0.2 (public) | OroraTech (hosted by NASA CSDA) | https://science.nasa.gov/wp-content/uploads/2026/09/ororatech-level-2-activefire-product-user-guide-v1-0-2-public.pdf | company | 2026-10-14 | Onboard AI, high-priority downlink, event notifications, Fire API |
| A-21 | CSDA Vendor: OroraTech | NASA | https://science.nasa.gov/earth-science/csda/vendor-ororatech/ | official | 2026-10-14 (snippet only) | Coverage/revisit plans (UNV) |
| A-22 | FireSat | Google Research | https://sites.research.google/gr/wildfires/firesat/ | company | 2026-10-14 | 5x5 m, 20 min targets, launch timeline |
| A-23 | Earth Fire Alliance home | Earth Fire Alliance | https://www.earthfirealliance.org/ | company (nonprofit) | 2026-10-14 | Operational constellation first light headline |
| A-24 | Planet Successfully Runs AI in Space | Planet Labs (investor relations) | https://investors.planet.com/news/news-details/2026/Planet-Successfully-Runs-AI-in-Space/ | company | 2026-10-14 | Pelican-4 Jetson onboard detection, 80%, minutes goal |
| A-25 | Subscriptions API | Planet Docs | https://docs.planet.com/develop/apis/subscriptions/ | official (vendor docs) | 2026-10-14 | Cloud delivery, webhooks |
| A-26 | CSDA Vendor Focus: Satellogic (Mar 2026) | Satellogic (hosted by NASA) | https://science.nasa.gov/wp-content/uploads/2026/03/csda-vendor-focus-satellogic-3-25-26.pdf | company | 2026-10-14 | Tasking/delivery latency, Merlin 10 min |
| A-27 | AWS successfully runs AWS compute and ML services on an orbiting satellite | AWS Public Sector Blog | https://aws.amazon.com/blogs/publicsector/aws-successfully-runs-aws-compute-machine-learning-services-orbiting-satellite-first-space-experiment | company | 2026-10-14 | 42% image size reduction, downlink selection |
| A-28 | AIX | ESA InCubed | https://incubed.esa.int/portfolio/aix/ | official | 2026-10-14 (snippet only) | D-Orbit/Planetek AIX app-store (UNV) |
| A-29 | First hyperspectral images processed by AI on board Intuition-1 | KP Labs | https://kplabs.space/blog/press-release-first-hyperspectral-images-processed-by-ai-on-board-intuition-1-satellite/ | company | 2026-10-14 | 192 bands, Leopard DPU, onboard filtering |
| A-30 | Mission complete for ESA's OPS-SAT flying laboratory | ESA | https://www.esa.int/Enabling_Support/Operations/Mission_complete_for_ESA_s_OPS-SAT_flying_laboratory | official | 2026-10-14 | OPS-SAT dates, experiments |
| A-31 | Autonomous Sciencecraft Experiment (ASE) | NASA JPL AI Group | https://ai.jpl.nasa.gov/public/projects/ase | official | 2026-10-14 | Onboard triggers + downlink replanning since 2003 |
| A-32 | FIRMS FAQ | NASA Earthdata | https://www.earthdata.nasa.gov/data/tools/firms/faq | official | 2026-10-14 | NRT/RT/URT latency, email alerts |
| A-33 | EFFIS active fire detection | Copernicus / JRC | https://forest-fire.emergency.copernicus.eu/about-effis/technical-background/active-fire-detection | official | 2026-10-14 | 6x daily, 2-3 h |
| A-34 | GWIS active fire detection | JRC | https://gwis.jrc.ec.europa.eu/about-gwis/technical-background/active-fire-detection | official | 2026-10-14 | Daily, within 1 day |
| A-35 | Copernicus EMS rapid mapping article | Copernicus (EU) | https://www.copernicus.eu/en/node/8232 | official | 2026-10-14 | Activation-based delivery, product types |
| A-36 | Subscriptions (CDSE APIs) | Copernicus Data Space Ecosystem | https://documentation.dataspace.copernicus.eu/APIs/Subscriptions.html | official | 2026-10-14 | PUSH/PULL notifications, limits |
| A-37 | AWS Ground Station SLA | AWS | https://aws.amazon.com/ground-station/sla/ | company (contract terms) | 2026-10-14 | 99.9% API-availability SLA |
| A-38 | AWS Ground Station features | AWS | https://aws.amazon.com/ground-station/features/ | company | 2026-10-14 | Per-minute scheduling, delivery, no priority |
| A-39 | Azure Orbital Ground Station retirement | Microsoft | https://azure.microsoft.com/en-us/updates?id=azure-orbital-ground-station-retirement | official | 2026-10-14 (timed out; not read) | Retirement 18 Dec 2024 (UNV via secondary) |
| A-40 | Leaf Space - Leaf Line | satsearch (supplier page) | https://satsearch.co/products/leafspace-leafline | company | 2026-10-14 | API, priority allocation, delivery protocols |
| A-41 | Ground Network Services | KSAT | https://www.ksat.no/ground-network-services/ | company | 2026-10-14 | 280+ antennas / 26 sites, KSATlite, Hyper |
| A-42 | KSATlite 10 years: building a global network that feels simple | KSAT | https://www.ksat.no/news/news-archive/2026/ksatlite-10-years-building-a-global-network-that-feels-simple/ | company | 2026-10-14 | Hyper relay, latency dominated by contact wait |

## B — Topic B — Space communication & scheduling

| ID | Title | Publisher | URL | Type | Access date | What it supports |
|---|---|---|---|---|---|---|
| B-01 | RFC 4838, Delay-Tolerant Networking Architecture (Apr 2007) | IETF/IRTF (RFC Editor) | https://www.rfc-editor.org/rfc/rfc4838.html | RFC (Informational) | 2026-10-14 | Contact types; store-and-forward; proactive/reactive fragmentation; custody concept |
| B-02 | RFC 9171, Bundle Protocol Version 7 (Jan 2022) | IETF | https://www.rfc-editor.org/rfc/rfc9171.html | RFC (Standards Track) | 2026-10-14 | No QoS markings in BPv7 (App. A); lifetime/expiry; custody → BIBE; no delivery guarantee |
| B-03 | RFC 5050, Bundle Protocol Specification (Nov 2007) | IRTF (RFC Editor) | https://www.rfc-editor.org/rfc/rfc5050.html | RFC (Experimental) | 2026-10-14 | BPv6 priority field bulk/normal/expedited |
| B-04 | RFC 9172, Bundle Protocol Security (BPSec) (Jan 2022); RFC 9173 default security contexts | IETF | https://www.rfc-editor.org/rfc/rfc9172.html ; https://www.rfc-editor.org/rfc/rfc9173.html | RFC (Standards Track) | 2026-10-14 | BPSec scope (out of PoC scope) |
| B-05 | RFC 5326, Licklider Transmission Protocol: Specification (Sep 2008) | IRTF (RFC Editor) | https://www.rfc-editor.org/rfc/rfc5326.html | RFC (Experimental) | 2026-10-14 | Red/green parts; timer suspension on scheduled outages |
| B-06 | CCSDS 734.2-B-1, CCSDS Bundle Protocol Specification, Blue Book Issue 1, Sep 2015 | CCSDS | https://ccsds.org/Pubs/734x2b1.pdf | Standard (Blue Book) | 2026-10-14 | BPv6-based CCSDS BP; ECOS (Annex C) priority/ordinal/critical |
| B-06b | CCSDS 734.2-P-1.1, CCSDS Bundle Protocol Specification, Draft (Pink Book) Issue 1.1, Apr 2023 | CCSDS | https://ccsds.org/wp-content/uploads/gravity_forms/9-6f599803174a64f5da08b9814720b5c4/2025/02/734x2p11e1.pdf | Draft standard | 2026-10-14 | BPv7 adoption via RFC 9171; custody omitted; will obsolete 734.2-B-1 |
| B-06c | CCSDS 734.20-O-1, CCSDS Bundle Protocol Specification, Experimental Spec (Orange Book) Issue 1, Apr 2025 | CCSDS | https://ccsds.org/wp-content/uploads/gravity_forms/5-448e85c647331d9cbaf66c096458bdd5/2025/06/734x20o1.pdf | Experimental spec | 2026-10-14 | CCSDS profile of RFC 9171; not standards track |
| B-07 | CCSDS 734.1-B-1, Licklider Transmission Protocol (LTP) for CCSDS, Blue Book Issue 1, May 2015 | CCSDS | https://ccsds.org/Pubs/734x1b1.pdf | Standard | 2026-10-14 | LTP across disconnections; derived from CFDP ack procedures |
| B-08 | CCSDS 734.3-B-1, Schedule-Aware Bundle Routing (SABR), Blue Book Issue 1, Jul 2019 | CCSDS | https://ccsds.org/Pubs/734x3b1.pdf | Standard | 2026-10-14 | Contact plan = contacts + range intervals; volume; EVC overhead; priority volume reservation; CGR |
| B-09 | CCSDS 727.0-B-5, CCSDS File Delivery Protocol (CFDP), Blue Book Issue 5, Jul 2020 | CCSDS | https://ccsds.org/Pubs/727x0b5e1.pdf | Standard | 2026-10-14 | Class 1/2; NAK modes; freeze/thaw on link state change |
| B-10 | CCSDS 131.0-B-5, TM Synchronization and Channel Coding, Blue Book Issue 5, Sep 2023 | CCSDS | https://ccsds.org/Pubs/131x0b5.pdf | Standard | 2026-10-14 | Coding layer (effective-rate abstraction) |
| B-11 | CCSDS 132.0-B-3, TM Space Data Link Protocol, Blue Book Issue 3, Oct 2021 | CCSDS | https://ccsds.org/Pubs/132x0b3.pdf | Standard | 2026-10-14 | Fixed frames, constant rate, no retransmission; VC multiplexing mission-specific |
| B-12 | CCSDS 732.0-B-4, AOS Space Data Link Protocol, Blue Book Issue 4, Oct 2021 | CCSDS | https://ccsds.org/Pubs/732x0b4.pdf | Standard | 2026-10-14 | Same as B-11 for AOS |
| B-13 | CCSDS 401.0-B-32, Radio Frequency and Modulation Systems, Part 1, Blue Book Issue 32, Oct 2021 | CCSDS | https://ccsds.org/Pubs/401x0b32.pdf | Standard | 2026-10-14 | RF context; aspect angle varies during pass |
| B-14 | CCSDS 902.1-B-1, Cross Support Service Management: Simple Schedule Format Specification, Issue 1, May 2018 (incl. TC1 Dec 2021) | CCSDS | https://ccsds.org/Pubs/902x1b1c1.pdf | Standard | 2026-10-14 | Ground-station aperture schedule exchange format |
| B-15 | CCSDS Blue Books index / review list | CCSDS | https://ccsds.org/publications/bluebooks/ | Index | 2026-10-14 | 131.0-P-5.1 under review; table did not render (currency unverified) |
| B-16 | ION-DTN repository | NASA JPL (GitHub) | https://github.com/nasa-jpl/ION-DTN | Software | 2026-10-14 | ION description; BPv7/LTP/BPSec/CFDP topics |
| B-17 | ionrc man page (ION open-source 4.1.4) | ION-DTN docs | https://ion-dtn.readthedocs.io/en/ion-open-source-4.1.4/man/ici/ionrc/ | Software documentation | 2026-10-14 | `a contact` / `a range` syntax; bytes/s; confidence |
| B-18 | HDTN repository | NASA Glenn (GitHub) | https://github.com/nasa/HDTN | Software | 2026-10-14 | BPv6/v7, LTP, TCPCL; JSON contact plan; Dijkstra router |
| B-19 | dtn7-rs repository / crate | Open source (gh0st42) | https://github.com/gh0st42/dtn7-rs | Software | 2026-10-14 | BPv7 research implementation (UNVERIFIED depth) |
| B-20 | draft-burleigh-dtn-ecos-00, Bundle Protocol Extended Class of Service (expired) | IETF datatracker | https://datatracker.ietf.org/doc/html/draft-burleigh-dtn-ecos-00 | Internet-Draft (expired) | 2026-10-14 | "BPv7 … defines no class of service designators" |
| B-21 | State-of-the-Art of Small Spacecraft Technology, Ch. 11 Ground Data Systems and Mission Operations (2026 ed., updated 2026-05-11) | NASA Small Spacecraft Systems Virtual Institute | https://www.nasa.gov/smallsat-institute/sst-soa/ground-data-systems-and-mission-operations | Agency report | 2026-10-14 | LEO partial line-of-sight; contact scheduling practice; GSaaS; buffering example |
| B-22 | IETF TVR WG: draft-ietf-tvr-schedule-yang; draft-blanchet-tvr-contactplan-02 | IETF datatracker | https://datatracker.ietf.org/doc/draft-ietf-tvr-schedule-yang/ ; https://datatracker.ietf.org/doc/html/draft-blanchet-tvr-contactplan-02 | Internet-Drafts | 2026-10-14 | Emerging contact-plan / schedule data models (UNVERIFIED status) |
| B-23 | Vasisht, Shenoy, Chandra, "L2D2: Low Latency Distributed Downlink for LEO Satellites", SIGCOMM '21 | ACM | https://conferences.sigcomm.org/sigcomm/2021/files/papers/3452296.3472932.pdf | Peer-reviewed paper | 2026-10-14 | ~10 min visibility, 4–5 good contacts/day; SNR vs elevation; delayed ack; latency claims |
| B-24 | Dwivedi et al., "Efficient Transmission Scheme for LEO Satellite-Based NB-IoT: A Data-Driven Perspective", arXiv:2406.14107v1 (2024) | arXiv | https://arxiv.org/abs/2406.14107 | Preprint | 2026-10-14 | 600 km zenith pass: ~4 min (30° mask) vs 13 min (0° mask) |
| B-25 | Karapetyan, Mitrovic-Minic, Malladi, Punnen, "Satellite downlink scheduling problem: A case study", Omega 53 (2015) 115–123 | Elsevier / arXiv | https://arxiv.org/abs/1206.5503 | Peer-reviewed paper | 2026-10-14 | Release/deadline/priority downlink model; non-preemption; oversubscription; urgent dominance |
| B-26 | Denby & Lucia, "Orbital Edge Computing: Nanosatellite Constellations as a New Class of Computer System", ASPLOS '20 | ACM | https://abstract.ece.cmu.edu/pubs/oec-asplos2020.pdf | Peer-reviewed paper | 2026-10-14 | Origin of "Orbital Edge Computing" term (abstract-level, UNVERIFIED full text) |
| B-27 | Erol, Lee, Mahajan, "EarthSight: A Distributed Framework for Low-latency Satellite Intelligence" (slides) | MLSys 2026 | https://mlsys.org/media/mlsys-2026/Slides/3792.pdf | Conference slides | 2026-10-14 | FIFO vs priority downlink over contact windows illustration |
| B-28 | Liu & Layland, "Scheduling Algorithms for Multiprogramming in a Hard-Real-Time Environment", JACM 20(1):46–61, 1973 | ACM (copy hosted by Univ. of Colorado) | https://doi.org/10.1145/321738.321743 (read via https://home.cs.colorado.edu/~rhan/CSCI_5573_Fall_2011/Papers/p46-liu.pdf) | Peer-reviewed paper | 2026-10-14 | EDF optimality & assumptions A1–A5; Theorem 7 |
| B-29 | Jeffay, Anderson, Martel, "On Optimal, Non-Preemptive Scheduling of Periodic and Sporadic Tasks", UNC TR90-019 (1990); cf. Jeffay, Stanat, Martel, IEEE RTSS 1991 | UNC Chapel Hill | https://techreports.cs.unc.edu/papers/90-019.pdf | Technical report | 2026-10-14 | Non-preemptive EDF optimal only without inserted idle time; NP-hardness |
| B-30 | Buttazzo, Spuri, Sensini, "Value vs. Deadline Scheduling in Overload Conditions", Proc. 16th IEEE RTSS, pp. 90–99, 1995 | IEEE | https://static.aminer.org/pdf/PDF/000/565/016/value_vs_deadline_scheduling_in_overload_conditions.pdf | Peer-reviewed paper | 2026-10-14 | Domino effect; EDF overload degradation; REDF; cumulative value metric |
| B-31 | Demers, Keshav, Shenker, "Analysis and Simulation of a Fair Queueing Algorithm", SIGCOMM '89 | ACM | https://web.stanford.edu/class/cs244/papers/demers-queueing.pdf | Peer-reviewed paper | 2026-10-14 | Fair queuing (bibliographic, UNVERIFIED DOI) |
| B-32 | Parekh & Gallager, "A Generalized Processor Sharing Approach to Flow Control in Integrated Services Networks: The Single-Node Case", IEEE/ACM ToN 1(3):344–357, 1993 | IEEE/ACM | https://doi.org/10.1109/90.234856 | Peer-reviewed paper | 2026-10-14 | GPS/WFQ delay guarantees (bibliographic, UNVERIFIED text) |
| B-33 | Chien et al., "Scheduling Onboard Processing for the Proposed HyspIRI Mission", IWPSS 2011 | NASA JPL | https://ai.jpl.nasa.gov/public/papers/chien-iwpss2011-scheduling.pdf | Workshop paper | 2026-10-14 | Oversubscribed downlink; event detection → summary downlink; prioritized scheduling |
| B-34 | Castaño et al., "Techniques for Onboard Prioritization of Science Data for Transmission", IPN PR 42-153, May 2003 | NASA JPL | https://ipnpr.jpl.nasa.gov/progress_report/42-153/153D.pdf | Agency report | 2026-10-14 | Data prioritization under downlink limits |

## C — Topic C — Public data

| ID | Title | Publisher | URL | Type | Access date | What it supports |
|---|---|---|---|---|---|---|
| C-01 | FIRMS keyless active-fire CSV (S-NPP 24h) | NASA LANCE FIRMS | https://firms.modaps.eosdis.nasa.gov/data/active_fire/suomi-npp-viirs-c2/csv/SUOMI_VIIRS_C2_Global_24h.csv | Data endpoint (probed) | 2026-10-14 | Exact VIIRS CSV header, keyless access, value formats |
| C-02 | Active Fire Data Attributes for MODIS and VIIRS | NASA Earthdata | https://www.earthdata.nasa.gov/data/tools/firms/active-fire-data-attributes-modis-viirs | Official doc | 2026-10-14 | Field definitions, VIIRS/MODIS confidence text, version, type, UTC |
| C-03 | FIRMS Frequently Asked Questions | NASA Earthdata | https://www.earthdata.nasa.gov/data/tools/firms/faq | Official doc | 2026-10-14 | Latency claims, URT/RT, NRT vs standard, coverage, citation, S-NPP end |
| C-04 | VNP14IMGTDL_NRT product page | NASA MODAPS/LANCE | https://modaps.modaps.eosdis.nasa.gov/services/about/products/viirs-land-c2-nrt/vnp14imgtdl_nrt.html | Official doc | 2026-10-14 | DOI, formats, latency "30 minutes to two hours", Type only in standard |
| C-05 | VJ214IMG_NRT (NOAA-21) landing page | NASA Earthdata | https://www.earthdata.nasa.gov/learn/find-data/near-real-time/firms/vj214imgtdlnrt | Official doc | 2026-10-14 | DOI, temporal extent, citation |
| C-06 | MODIS C6 and C6.1 Active Fire Product User's Guide v1.0 | UMD / NASA | https://modis-fire.umd.edu/files/MODIS_C6_C6.1_Fire_User_Guide_1.0.pdf (mirror: https://www.earthdata.nasa.gov/s3fs-public/2023-09/MODIS_C6_C6.1_Fire_User_Guide_1.0.pdf) | Official user guide (PDF) | 2026-10-14 | MODIS confidence thresholds (Table 11), MCD14ML columns (Table 10) |
| C-07 | Collection 2 VIIRS 375 m Active Fire Product User's Guide v1.2 (June 2025) | NOAA NESDIS / UMD | https://www.earthdata.nasa.gov/s3fs-public/2025-06/VIIRS_C2_AF-375m_User_Guide_1.2.pdf | Official user guide (PDF) | 2026-10-14 | Fire mask classes 7/8/9, VNP14IMGML "L/N/H", Type, data access, NRT vs standard |
| C-08 | MCD14DL product page | NASA Earthdata | https://www.earthdata.nasa.gov/learn/find-data/near-real-time/firms/mcd14dl | Official doc (via search summary) | 2026-10-14 | MODIS NRT C6.1 product, DOI context |
| C-09 | FIRMS keyless CSVs (NOAA-20, NOAA-21, MODIS; 24h/7d; SHP) | NASA LANCE FIRMS | https://firms.modaps.eosdis.nasa.gov/data/active_fire/noaa-21-viirs-c2/csv/J2_VIIRS_C2_Global_24h.csv (and siblings listed in §1.4/§2) | Data endpoints (probed) | 2026-10-14 | Keyless reachability, identical headers, MODIS header |
| C-10 | FIRMS Archive Download Tool | NASA LANCE FIRMS | https://firms.modaps.eosdis.nasa.gov/download/ | Official tool page | 2026-10-14 | Login options, archive coverage, SP replaces NRT (~5 months) |
| C-11 | Data Use Guidance (Open Data, Services & Software Policies) | NASA Earthdata | https://www.earthdata.nasa.gov/engage/open-data-services-software-policies/data-use-guidance | Policy | 2026-10-14 | CC0 licence, citation guidance |
| C-12 | LANCE project page / disclaimer | NASA Earthdata | https://www.earthdata.nasa.gov/data/projects/lance | Official doc | 2026-10-14 | "as is" disclaimer, NRT 1–3 h definition |
| C-13 | FIRMS API index | NASA LANCE FIRMS | https://firms.modaps.eosdis.nasa.gov/api/ | API doc | 2026-10-14 | List of services, country API unavailable |
| C-14 | FIRMS API — area | NASA LANCE FIRMS | https://firms.modaps.eosdis.nasa.gov/api/area/ | API doc | 2026-10-14 | URL patterns, sources, day range, limits, RT/URT removal |
| C-15 | FIRMS API — data_availability | NASA LANCE FIRMS | https://firms.modaps.eosdis.nasa.gov/api/data_availability/ | API doc | 2026-10-14 | Pattern, sensor IDs, MAP_KEY text |
| C-16 | FIRMS API — map_key | NASA LANCE FIRMS | https://firms.modaps.eosdis.nasa.gov/api/map_key/ | API doc | 2026-10-14 | Free MAP_KEY by email, 5000 tx / 10 min |
| C-17 | CDSE STAC API documentation | Copernicus Data Space Ecosystem | https://documentation.dataspace.copernicus.eu/APIs/STAC.html | Official doc | 2026-10-14 | STAC endpoints, collection IDs, query patterns |
| C-18 | CDSE Sentinel-2 data documentation | Copernicus Data Space Ecosystem | https://documentation.dataspace.copernicus.eu/Data/SentinelMissions/Sentinel2.html | Official doc | 2026-10-14 | Product types, coverage from 2015, Collection-1, constellation |
| C-19 | SentiWiki — S2 Products | ESA / Copernicus | https://sentiwiki.copernicus.eu/web/s2-products | Official doc | 2026-10-14 | L1C/L2A definitions, 110 km tiles, naming |
| C-20 | SentiWiki — S2 Mission | ESA / Copernicus | https://sentiwiki.copernicus.eu/web/s2-mission | Official doc | 2026-10-14 | Revisit, swath, bands, constellation status |
| C-21 | CDSE Terms and Conditions | Copernicus Data Space Ecosystem | https://dataspace.copernicus.eu/terms-and-conditions | Terms | 2026-10-14 | Free, full and open; registration |
| C-22 | CDSE Quotas and Limitations | Copernicus Data Space Ecosystem | https://documentation.dataspace.copernicus.eu/Quotas.html | Official doc | 2026-10-14 | Download quotas |
| C-23 | Φsat-2 Facts and figures | ESA | https://www.esa.int/Applications/Observing_the_Earth/FutureEO/Phsat-2/Facts_and_figures | Official mission page | 2026-10-14 | Orbit, size, payload, AI apps, comms, mission life |
| C-24 | PhiSat-2 mission page (Earth Online) | ESA | https://earth.esa.int/eogateway/missions/phisat-2 | Official mission page | 2026-10-14 | 4.75 m / 7 bands, data policy (Insula, free with registration) |
| C-25 | AI-enabled satellite enters operational phase | ESA Earth Online | https://earth.esa.int/eogateway/news/ai-enabled-satellite-enters-operational-phase | News | 2026-10-14 | Operational phase (Jul 2025), app list, qualitative latency claims |
| C-26 | EFFIS Data and services | European Commission JRC / CEMS | https://forest-fire.emergency.copernicus.eu/applications/data-and-services | Official portal | 2026-10-14 | Burnt areas, active fire layers, access |
| C-27 | GWIS | European Commission JRC | https://gwis.jrc.ec.europa.eu/ | Portal (not rendered) | 2026-10-14 | Mentioned only; unverified |
| C-28 | Copernicus EMS Mapping — Activations | European Commission | https://mapping.emergency.copernicus.eu/activations | Portal (probed) | 2026-10-14 | Rapid mapping activations; API auth observed |
| C-29 | GDACS API | EC JRC / UN OCHA | https://www.gdacs.org/gdacsapi/swagger/v1/swagger.json ; https://www.gdacs.org/gdacsapi/api/events/geteventlist/search | API (probed) | 2026-10-14 | Event/alert schema, keyless access |
| C-30 | LSA SAF Fire products | EUMETSAT LSA SAF | https://lsa-saf.eumetsat.int/en/data/products/fire-products/ | Official product page | 2026-10-14 | FRP-Pixel MSG/MTG, CC BY 4.0, registration |
| C-31 | NOAA GOES on AWS (Registry of Open Data) | NOAA NODD / AWS | https://registry.opendata.aws/noaa-goes/ (bucket listing https://noaa-goes19.s3.amazonaws.com/?list-type=2&prefix=ABI-L2-FDCC/) | Registry + bucket (probed) | 2026-10-14 | FDC products, licence, filename timestamps |
| C-32 | USGS Earthquake GeoJSON Summary Feed | USGS | https://earthquake.usgs.gov/earthquakes/feed/v1.0/geojson.php (feed probed: .../summary/significant_month.geojson) | Official feed doc + probe | 2026-10-14 | Alternative event domain, lifecycle fields |
| C-33 | CMR collection metadata — VIIRS (NOAA-20/JPSS-1) I Band 375 m Active Fire Product NRT (VJ114IMGTDL_NRT, version 2, DOI 10.5067/FIRMS/VIIRS/VJ114IMGT_NRT.002) | NASA Earthdata CMR (data centre NASA/GSFC/EOS/ESDIS/LANCE MODIS FIRMS) | https://cmr.earthdata.nasa.gov/search/collections.umm_json?short_name=VJ114IMGTDL_NRT | Official machine-readable catalogue record | 2026-10-17 | UseConstraints: "None. See disclaimer" (LANCE disclaimer); FreeAndOpenData: true; AccessConstraints: "No constraints" — use and redistribution conditions of the FIRMS NOAA-20 NRT data used in this repository |

## D/E — Topics D & E — Event data standards; open-source systems

| ID | Title | Publisher | URL | Type | Access date | What it supports |
|---|---|---|---|---|---|---|
| D-01 | CloudEvents spec v1.0.2 (spec.md) | CNCF CloudEvents | https://github.com/cloudevents/spec/blob/v1.0.2/cloudevents/spec.md | Spec | 2026-10-14 | Required and optional attributes, naming rules, type system, 64 KB |
| D-02 | cloudevents/spec releases | CNCF CloudEvents | https://github.com/cloudevents/spec/releases | Repo releases | 2026-10-14 | v1.0.2 is latest core |
| D-03 | CloudEvents HTTP Protocol Binding | CNCF CloudEvents | https://github.com/cloudevents/spec/blob/main/cloudevents/bindings/http-protocol-binding.md | Spec | 2026-10-14 | Structured, binary, and batch modes; media types |
| D-04 | CNCF announces graduation of CloudEvents | CNCF | https://www.cncf.io/announcements/2024/01/25/cloud-native-computing-foundation-announces-the-graduation-of-cloudevents/ | Press release | 2026-10-14 | Graduated 2024-01-25 |
| D-05 | stac-spec releases | Radiant Earth / STAC | https://github.com/radiantearth/stac-spec/releases | Repo releases | 2026-10-14 | v1.1.0 is latest |
| D-06 | STAC Item Specification | STAC | https://github.com/radiantearth/stac-spec/blob/master/item-spec/item-spec.md | Spec | 2026-10-14 | Item required fields, datetime, media type |
| D-07 | RFC 7946 The GeoJSON Format | IETF | https://www.rfc-editor.org/rfc/rfc7946 | Standard (RFC) | 2026-10-14 | lon,lat order, WGS 84, Feature rules, media type |
| D-08 | JSON Schema Specification | json-schema.org | https://json-schema.org/specification | Spec index | 2026-10-14 | 2020-12 is current |
| D-09 | Pydantic JSON Schema docs | Pydantic | https://pydantic.dev/docs/validation/latest/concepts/json_schema/ | Docs | 2026-10-14 | 2020-12 and OpenAPI 3.1 compliance, format extensions |
| D-10 | OGC API – Features – Part 1: Core (17-069r4) | OGC | https://docs.ogc.org/is/17-069r4/17-069r4.html | Standard | 2026-10-14 | v1.0.1, 2022-05-11 |
| D-11 | OGC docs DRAFTS directory | OGC | https://docs.ogc.org/DRAFTS | Index | 2026-10-14 | Drafts 17-069r5, 18-062r3, 19-086r7 |
| D-12 | OGC API – Processes – Part 1: Core (18-062r2) | OGC | https://docs.ogc.org/is/18-062r2/18-062r2.pdf | Standard | 2026-10-14 | v1.0.0, approved 2021-08-23 |
| D-13 | OGC approves EDR Part 2 Pub/Sub as standard | OGC | https://www.ogc.org/announcement/ogc-membership-approves-ogc-api-environmental-data-retrieval-part-2-publish-subscribe-workflow-as-an-official-ogc-standard/ | Announcement | 2026-10-14 | 23-057r1 is an approved standard |
| D-14 | OGC API – EDR – Part 2: Publish-Subscribe Workflow (23-057r1) | OGC | https://docs.ogc.org/is/23-057r1/23-057r1.html | Standard | 2026-10-14 | Requirement classes, MQTT/AMQP, AsyncAPI, WIS2, base 19-086r5 |
| D-15 | Discussion paper for Publish-Subscribe workflow in OGC APIs (23-013) | OGC | https://docs.ogc.org/dp/23-013.html | Discussion paper | 2026-10-14 | Not a standard. AsyncAPI recommendation |
| D-16 | OGC API overview | OGC | https://ogcapi.ogc.org/ | Index | 2026-10-14 | Approved vs non-approved OGC APIs |
| D-17 | OGC Publish/Subscribe Interface Standard 1.0 Core (13-131r1) | OGC | https://www.ogc.org/standard/pubsub/ ; https://portal.ogc.org/files/13-131r1 | Standard | 2026-10-14 | Legacy 2016 pub/sub |
| D-18 | AsyncAPI Specification (latest) | AsyncAPI Initiative | https://www.asyncapi.com/docs/reference/specification/latest | Spec | 2026-10-14 | v3.1.0, scope |
| D-19 | PROV-Overview | W3C | https://www.w3.org/TR/prov-overview/ | W3C Note (index) | 2026-10-14 | Recommendation vs Note status |
| D-20 | PROV-JSON | W3C | https://www.w3.org/submissions/prov-json/ | Member Submission | 2026-10-14 | Status 2013-04-24 |
| D-21 | OpenLineage Object Model | OpenLineage | https://openlineage.io/docs/spec/object-model | Spec docs | 2026-10-14 | Job, Run, Dataset; spec v1.54.0 |
| D-22 | OpenLineage Run Cycle | OpenLineage | https://openlineage.io/docs/spec/run-cycle | Spec docs | 2026-10-14 | Run states |
| D-23 | OpenLineage.json schema | OpenLineage | https://raw.githubusercontent.com/OpenLineage/OpenLineage/main/spec/OpenLineage.json | JSON Schema | 2026-10-14 | Required fields, 2020-12 dialect |
| D-24 | CAP v1.2 OASIS Standard | OASIS | https://docs.oasis-open.org/emergency/cap/v1.2/CAP-v1.2-os.html | Standard | 2026-10-14 | Required elements, lat,lon order, namespace |
| D-25 | EDXL-DE v2.0 | OASIS | https://docs.oasis-open.org/emergency/edxl-de/v2.0/edxl-de-v2.0.html | Committee Spec | 2026-10-14 | Distribution envelope |
| D-26 | Standard Webhooks spec | Standard Webhooks | https://github.com/standard-webhooks/standard-webhooks/blob/main/spec/standard-webhooks.md | Spec | 2026-10-14 | Headers, signing, retries |
| E-01 | SimPy (PyPI / GitLab) | Team SimPy | https://pypi.org/pypi/simpy/json ; https://gitlab.com/team-simpy/simpy | Package / repo | 2026-10-14 | MIT, 4.1.2 |
| E-02 | salabim | salabim | https://github.com/salabim/salabim ; https://pypi.org/pypi/salabim/json | Repo / package | 2026-10-14 | MIT, 26.0.8 |
| E-03 | Ciw | CiwPython | https://github.com/CiwPython/Ciw ; https://api.github.com/repos/CiwPython/Ciw | Repo | 2026-10-14 | MIT, 3.2.7 |
| E-04 | ION-DTN | NASA JPL | https://github.com/nasa-jpl/ION-DTN | Repo | 2026-10-14 | Caltech BSD-style, 4.2.0 |
| E-05 | HDTN | NASA Glenn | https://github.com/nasa/HDTN | Repo | 2026-10-14 | Apache-2.0, v3.0.0, Windows support |
| E-06 | dtn7-rs | dtn7 | https://github.com/dtn7/dtn7-rs | Repo | 2026-10-14 | MIT/Apache-2.0 dual |
| E-07 | dtn7-go | dtn7 | https://github.com/dtn7/dtn7-go | Repo | 2026-10-14 | GPL-3.0 |
| E-08 | pydtnsim | R. Wiewel (ducktec) | https://github.com/ducktec/pydtnsim | Repo | 2026-10-14 | MIT, CGR simulator, 0.1.1 (2021) |
| E-09 | DtnSim (JPL) | Caltech/JPL | https://github.com/msancheznet/dtnsim ; https://dtnsim.readthedocs.io/en/latest/ | Repo / docs | 2026-10-14 | BSD-style vs Apache conflict |
| E-10 | dtnsim (Ohsaki) | H. Ohsaki | https://github.com/h-ohsaki/dtnsim ; https://pypi.org/pypi/dtnsim/json | Repo / package | 2026-10-14 | GPLv3 |
| E-11 | pyion CGR mgmt / CGR search | NASA JPL | https://pyion.readthedocs.io/en/v4.1.2/_sources/Mgmt_Interface.rst.txt | Docs | 2026-10-14 | No standalone Python CGR lib |
| E-12 | APScheduler | A. Grönholm | https://github.com/agronholm/apscheduler | Repo | 2026-10-14 | MIT, 3.11.3 stable, 4.0 alpha |
| E-13 | Temporal | Temporal Technologies | https://github.com/temporalio/temporal | Repo | 2026-10-14 | MIT, v1.32.1 |
| E-14 | Prefect | PrefectHQ | https://github.com/PrefectHQ/prefect | Repo | 2026-10-14 | Apache-2.0, 3.8.8 |
| E-15 | Celery | Celery project | https://github.com/celery/celery | Repo | 2026-10-14 | BSD-3, Windows unsupported |
| E-16 | Apache Airflow + prerequisites | ASF | https://github.com/apache/airflow ; https://airflow.apache.org/docs/apache-airflow/2.9.2/installation/prerequisites.html | Repo / docs | 2026-10-14 | Apache-2.0, POSIX only |
| E-17 | n8n LICENSE.md | n8n GmbH | https://github.com/n8n-io/n8n/blob/master/LICENSE.md | License | 2026-10-14 | Sustainable Use License |
| E-18 | Argo Events | Argo Project | https://github.com/argoproj/argo-events | Repo | 2026-10-14 | Apache-2.0, Kubernetes |
| E-19 | CloudEvents Python SDK | CNCF CloudEvents | https://github.com/cloudevents/sdk-python ; https://pypi.org/pypi/cloudevents/json | Repo / package | 2026-10-14 | Apache-2.0, 2.2.0 |
| E-20 | Svix webhooks | Svix | https://github.com/svix/svix-webhooks | Repo | 2026-10-14 | MIT, v2.8.0 |
| E-21 | Convoy LICENSE (main and tags) + licensing docs | Frain Technologies | https://github.com/frain-dev/convoy/blob/main/LICENSE ; https://github.com/frain-dev/convoy/blob/v24.5.1/LICENSE ; https://docs.getconvoy.io/business-and-enterprise/licensing | License / docs | 2026-10-14 | ELv2 now, MPL-2.0 earlier |
| E-22 | Hook0 LICENSE.txt / README | Hook0 | https://github.com/hook0/hook0 | Repo | 2026-10-14 | SSPL v1 |
| E-23 | Standard Webhooks repo | Standard Webhooks | https://github.com/standard-webhooks/standard-webhooks ; https://www.standardwebhooks.com | Spec repo | 2026-10-14 | Apache-2.0, v1.0.2 |
| E-24 | OpenLineage repo | LF AI & Data | https://github.com/OpenLineage/OpenLineage | Repo | 2026-10-14 | Apache-2.0 |
| E-25 | Marquez | Marquez Project | https://github.com/MarquezProject/marquez | Repo | 2026-10-14 | Apache-2.0, 0.50.0 |
| E-26 | prov | T. D. Huynh | https://github.com/trungdong/prov | Repo | 2026-10-14 | MIT, 3.2.2 |
| E-27 | pystac | stac-utils | https://github.com/stac-utils/pystac | Repo | 2026-10-14 | Apache-2.0, 1.15.2 |
| E-28 | FastAPI | fastapi | https://github.com/fastapi/fastapi | Repo | 2026-10-14 | MIT, 0.143.0 |
| E-29 | pytest | pytest-dev | https://github.com/pytest-dev/pytest | Repo | 2026-10-14 | MIT, 9.1.1 |
| E-30 | Pydantic | Pydantic | https://github.com/pydantic/pydantic | Repo | 2026-10-14 | MIT, 2.14.1 |
| E-31 | GitHub REST API repo metadata (license SPDX, pushed_at) | GitHub | https://api.github.com/repos/OWNER/REPO | API | 2026-10-14 | Last push and license detection for all GitHub repos above |
| E-32 | PyPI JSON API | PSF | https://pypi.org/pypi/PACKAGE/json | API | 2026-10-14 | Versions, upload dates, license metadata |

## Known source discrepancies

| Topic | Discrepancy | Handling |
|---|---|---|
| Φsat-2 GSD | 4.8 m (A-04, ESA/CEOS deck) vs 4.75 m (C-24, ESA Earth Online) | Both recorded; value not used in any computation |
| NOAA-20 FIRMS archive start | 1 Jan 2020 (FAQ, C-03) vs 1 Apr 2018 (Archive Download page, C-10) | Not needed for v0.1 (uses a 2026-10 snapshot) |
| FIRMS URT/RT latency wording | URT 'within 5 minutes' vs 'within a minute'; RT 'within 30 minutes' vs 'within one hour' (C-03) | Quoted as SOURCE_DOCUMENT_CLAIM only; never used as a parameter |
| FIRMS keyless '24h' file span | File name says 24h; the 2026-10-14 snapshot spans 2026-10-12T00:39Z–2026-10-13T22:52Z (~46 h) (P-06) | Recorded in provenance sidecar; replay uses observed times only |
| JPL DtnSim licence | BSD-3-style in repo README vs Apache-2.0 on readthedocs (E-09) | Reference only; not a dependency |
| Sentinel-2 X-band 520 Mbit/s | Commonly quoted, not found in primary sources; SentiWiki states a 490 Mbps stream (A-09) | 520 Mbit/s not used |
