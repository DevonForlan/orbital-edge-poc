# 02 — Public Dataset Catalog

> Internal pre-validation research (2026-10-14), AI-assisted; requires human review. Source IDs → `04_SOURCE_REGISTER.md`. Tags: VPF = VERIFIED_PUBLIC_FACT, SDC = SOURCE_DOCUMENT_CLAIM, EI = ENGINEERING_INFERENCE, UNV = UNVERIFIED.

## Cross-cutting rules (apply to every source)

1. **Confidence semantics differ per product** and are carried in the source's own scheme. VIIRS categorical confidence is never mapped to a number; MODIS 0–100 is kept on its own scale and flagged `is_probability: false`. (VPF C-02, C-06; rule = EI)
2. **Event priority ≠ detection confidence.** Priority is computed by a separate, versioned rule set where confidence is one input (`policies/wildfire_priority_v0.1.0.json`). (EI)
3. **Historical observation timestamps are not onboard detection-availability timestamps.** Any availability time in the PoC is `simulated` and derived by an explicit CONTROLLED_ASSUMPTION (`availability_offset_s`). (VPF fields C-02; rule = EI)
4. Raw downloads are stored immutable with a `.provenance.json` sidecar (URL, retrieval time, sha256, licence note); the runner refuses a file whose hash does not match. Derived subsets record their parent hash and the derivation rule.

## Summary matrix

| Source | Login / key | Real data provided | Cannot provide | PoC suitability | Reproducible |
|---|---|---|---|---|---|
| NASA FIRMS VIIRS 375 m (NOAA-20/21, S-NPP) | Keyless 24h/48h/7d CSV; API needs free MAP_KEY; archive needs Earthdata login or email code | Real detections: position, BT, FRP, categorical confidence, overpass time | Availability/downlink/publish time; ground truth; event IDs; priority | **High — primary input (used)** | Only as a pinned snapshot (rolling files, NRT → SP replacement) |
| NASA FIRMS MODIS C6.1 | Same as VIIRS | Real detections with 0–100 confidence | Same; coarser 1 km | Medium — heterogeneous-confidence test case | Snapshot / archive |
| Sentinel-2 L1C/L2A (CDSE) | Catalogue open; download needs token | Imagery, STAC metadata incl. `datetime` vs `published` | Fire detections; onboard timing | Low as trigger; useful for evidence size/latency context | Stable product IDs; baselines change |
| ESA Φsat-2 | Registration on Insula | Imagery and AI results (scope UNV) | Downlink rate, contact schedule, volume, latency | Context only (Level 2 profile not runnable) | Unknown |
| Others (EFFIS, GDACS, LSA SAF, GOES FDC, USGS) | Varies | See §6 | — | Design references / future multi-source | Varies |

---

## 1. NASA FIRMS — VIIRS 375 m Active Fire (NRT)

| # | Item | Content | Tag |
|---|---|---|---|
| 1 | Official URLs | Attributes C-02; FAQ C-03; product pages C-04, C-05; VIIRS C2 User Guide v1.2 C-07; keyless files `https://firms.modaps.eosdis.nasa.gov/data/active_fire/noaa-20-viirs-c2/csv/J1_VIIRS_C2_Global_24h.csv` (also `suomi-npp-viirs-c2/…SUOMI_…`, `noaa-21-viirs-c2/…J2_…`) | VPF |
| 2 | Fields | Keyless CSV: `latitude, longitude, bright_ti4, scan, track, acq_date, acq_time, satellite, confidence, version, bright_ti5, frp, daynight`. No `instrument`, no `type`. `satellite` N / N20 / N21; `version` `2.0NRT`; `acq_time` HHMM UTC; `frp` MW; brightness temperatures K | VPF (C-02, C-09; re-observed in P-06) |
| 3 | Temporal coverage | S-NPP from 20 Jan 2012; NOAA-20 from 1 Apr 2018 (archive page) or 1 Jan 2020 (FAQ) — discrepancy; NOAA-21 from Jan 2024; keyless files = last 24 h / 48 h / 7 d only; S-NPP delivery ends 2 Nov 2026 | VPF (discrepancy noted) |
| 4 | Access | Keyless CSV/SHP over HTTPS; FIRMS API `/api/area/csv/[MAP_KEY]/[SOURCE]/[AREA]/[DAY_RANGE]/[DATE]` (1–5 days); Archive Download Tool (emailed); standard swath via LP DAAC/LAADS | VPF (C-13, C-14, C-10) |
| 5 | Login / key | Keyless files: none (confirmed by our download). API: free MAP_KEY, 5000 transactions / 10 min. Archive: Earthdata login or one-time email code | VPF |
| 6 | Licence | NASA data CC0 unless marked; citation "very strongly urged"; FIRMS acknowledgment text; LANCE "as is" disclaimer | VPF (C-03, C-11, C-12) |
| 7 | Real data provided | Per-pixel thermal-anomaly detections with real positions, brightness temperatures, FRP, categorical confidence, overpass times | VPF |
| 8 | Cannot provide | Onboard availability time, downlink time, publish time per record; fire/no-fire truth; incident IDs; asset exposure; probability of fire; stable unique record ID | VPF (absence in header) / EI |
| 9 | PoC suitability | **High** as externally produced detections for the post-detection layer. Availability timing must be simulated | EI |
| 10 | Reproducibility | Keyless files roll hourly → **not reproducible unless snapshotted**; NRT replaced by standard data after ~5 months; URT/RT removed after NRT arrives. PoC pins a hashed snapshot | VPF (C-03, C-10, C-14) / EI |

**Confidence definition (verbatim excerpt, C-02):** "Confidence values are set to low, nominal and high. Low confidence daytime fire pixels are typically associated with areas of sun glint and lower relative temperature anomaly (<15K) in the mid-infrared channel I4. Nominal confidence pixels are those free of potential sun glint contamination during the day and marked by strong (>15K) temperature anomaly in either day or nighttime data. High confidence fire pixels are associated with day or nighttime saturated pixels." — VPF. Encodings by product: keyless CSV `low/nominal/high` (observed); swath fire mask 7/8/9; monthly VNP14IMGML `L/N/H` (C-07); API/archive `l/n/h` (UNV). The PoC adapter accepts `l/n/h` and `low/nominal/high` (case-insensitive), keeps the verbatim value, and **rejects** anything else rather than guessing.

**Latency statements (SDC, C-03):** "FIRMS makes the NRT data available within 3 hours of a satellite observation (on a best-effort basis); the RT data are available within 30 minutes of overpass and the URT within 5 minutes." These are published targets, not per-record measurements, and are not used as simulation parameters.

### 1a. Snapshot used in this PoC (P-06)

| Field | Value |
|---|---|
| File | `poc/datasets/public/firms_noaa20_viirs_nrt_global_24h/J1_VIIRS_C2_Global_24h_20261014.csv` |
| Retrieved | 2026-10-14T02:26:35Z, HTTPS GET without key |
| sha256 | `2c40b471577aebb75c37a9cf6d0119c22ea74c2af7d164ed966e1d9f8be48f1e` (7,041,434 bytes) |
| Rows | 84,229 (confidence: nominal 69,025 / low 11,101 / high 4,103; all `2.0NRT`, all `N20`) |
| Observed acquisition span | 2026-10-12T00:39Z – 2026-10-13T22:52Z (~46 h, despite "24h" name) |
| Derived subsets | `subset_australia_20261014.csv` (bbox 110,−45,155,−10; 7,585 rows; used by S10) and `subset_italy_20261014.csv` (bbox 6,36,19,47.5; 59 rows; used by tests), produced by `poc/tools/derive_firms_subset.py`, rows verbatim, parent hash recorded |

## 2. NASA FIRMS — MODIS C6.1 (MCD14DL NRT / MCD14ML)

| # | Item | Content | Tag |
|---|---|---|---|
| 1 | URLs | C-02, C-03, C-06 (User Guide), C-08; keyless `…/data/active_fire/modis-c6.1/csv/MODIS_C6_1_Global_24h.csv` | VPF |
| 2 | Fields | `latitude, longitude, brightness, scan, track, acq_date, acq_time, satellite, confidence, version, bright_t31, frp, daynight`; `confidence` integer 0–100; `satellite` A/T; `version` `6.1NRT` | VPF (probe) |
| 3 | Coverage | Terra Nov 2000, Aqua Jul 2002 – present | VPF |
| 4 | Access | As VIIRS (`MODIS_NRT`, `MODIS_SP` in API) | VPF |
| 5 | Login | As VIIRS | VPF |
| 6 | Licence | As VIIRS | VPF |
| 7 | Provides | 1 km thermal anomalies with numeric confidence; guide classes 0–<30 low, 30–<80 nominal, 80–100 high (C-06 Table 11) | VPF |
| 8 | Cannot | As VIIRS; the 0–100 value is not a calibrated probability | EI |
| 9 | Suitability | Secondary; exercises the `percent_0_100` confidence scheme (adapter + test implemented; no MODIS file downloaded in v0.1) | EI |
| 10 | Reproducibility | MCD14ML standard with 2–3 month lag; NRT `daynight` assignment differs from standard | VPF |

## 3. Sentinel-2 L1C / L2A (Copernicus Data Space Ecosystem)

| # | Item | Content | Tag |
|---|---|---|---|
| 1 | URLs | CDSE STAC docs C-17 (`https://stac.dataspace.copernicus.eu/v1/`), S2 docs C-18, SentiWiki C-19/C-20, T&C C-21, quotas C-22 | VPF |
| 2 | Fields | STAC properties incl. `datetime`, `created`, `published`, `processing:*`, `product:timeliness`, `eo:cloud_cover`, `grid:code`, per-band assets | VPF (probe) |
| 3 | Coverage | L1C globally from 2015 | VPF |
| 4 | Access | STAC, OData catalogue, OData download, S3 | VPF |
| 5 | Login | Search open; download → HTTP 401 without token; registration required | VPF (probe) |
| 6 | Licence | "free, full and open" per CDSE T&C; exact attribution wording not read | VPF / UNV |
| 7 | Provides | Imagery; one observed L2A product of 130,222,032 bytes; one observed sensing→publication ≈ 1 h 52 min (single sample, not a statistic) | VPF (single observations) |
| 8 | Cannot | Fire detections; onboard timing; 5-day revisit is not a monitoring trigger | EI |
| 9 | Suitability | Evidence enrichment and data-volume context; not a trigger | EI |
| 10 | Reproducibility | Stable product names; processing baseline changes | VPF / EI |

## 4. ESA Φsat-2

| # | Item | Content | Tag |
|---|---|---|---|
| 1 | URLs | C-23, C-24, C-25; A-03, A-04, A-06, A-07; data platform phisat2.insula.earth | VPF |
| 2 | Parameters | Launch 16 Aug 2024; SSO 510 km; 6U, 9 kg; 7 bands + PAN; GSD 4.8 m (A-04) vs 4.75 m (C-24); S-band TT&C, X-band payload downlink, KSAT ground stations; six onboard apps incl. wildfire detection (PhiFireAI, TAS) | VPF |
| 3 | Coverage | Operational from 2025 (science phase Jul 2025); ops phase to end Mar 2026 with planned extension (A-04) | VPF / UNV (current status) |
| 4 | Access | Insula platform | VPF |
| 5 | Login | Free after registration; ESA data T&C | VPF |
| 6 | Licence | ESA T&C for use of ESA data (PDF not read) | UNV |
| 7 | Provides | Imagery and AI results (whether onboard fire outputs with onboard timestamps are downloadable: UNV) | VPF / UNV |
| 8 | Cannot | **No published** downlink rate, contact schedule, data volume or onboard-to-ground latency | VPF (absence) |
| 9 | Suitability | Mission context only; Level 2 profile recorded and marked not runnable | EI |
| 10 | Reproducibility | Unknown | UNV |

## 5. Mission-parameter use in Level 2 profiles

Each public mission is recorded as a **separate** profile in `poc/scenarios/mission_profiles/` with value, unit, definition, status and source IDs per parameter. Parameters of different missions are never combined. Required simulation parameters that are not public are `null` with status `to_be_obtained`; the runner refuses to execute an incomplete profile.

## 6. Other public event datasets (short)

| Source | What it offers | Access | Licence | Relevance |
|---|---|---|---|---|
| EFFIS (C-26) | Burnt areas, active-fire layers, fire danger (EU/MENA) | Open downloads; historic via request form | EFFIS data licence (not read, UNV) | Delayed outcome labels; future evaluation |
| GWIS (C-27) | Global burnt areas/statistics | Not verified | Not checked | UNV |
| Copernicus EMS Rapid Mapping (C-28) | Activation list incl. wildfires | Portal open; API requires credentials | © EU, T&C not read | High-severity reference labels |
| GDACS (C-29) | Multi-hazard alerts with `alertlevel` separate from detection | Keyless API/RSS | Not checked | **Design reference**: alert level ≠ detection |
| EUMETSAT LSA SAF (C-30) | Geostationary FRP (MSG 15 min, MTG 10 min demo) | Registration | CC BY 4.0 | Future multi-source timing comparison |
| NOAA GOES-R ABI FDC on AWS (C-31) | Fire product files with scan start/end and creation time in the file name | Anonymous S3 | Open, attribution requested | Best public per-file latency proxy (ground processing, not onboard) |
| USGS Earthquake GeoJSON (C-32) | Events with `time`/`updated`/`status` | Keyless | Public domain (UNV) | Alternative domain; lifecycle/versioning reference |

## 7. What no public source provides (and therefore remains simulated or TAS input)

* Onboard detection-availability time for any mission.
* Contact schedules, link rates and link shares for an event channel of a specific mission (except headline system figures such as EDRS 1.8 Gbit/s).
* Operational latency requirements of real users.
* The current delivery policy of a real mission (the true operational baseline).

These are listed as Level 3 parameters in `spec/04_BASELINE_DEFINITION.md` §6.
