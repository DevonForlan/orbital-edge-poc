# NASA FIRMS — NOAA-20 VIIRS 375 m Active Fire NRT snapshot (2026-10-14)

**Acknowledgment** (wording requested in the FIRMS FAQ, source C-03): "We acknowledge the use of imagery from the NASA LANCE FIRMS ( https://earthdata.nasa.gov/firms ), part of the NASA Earth Science Data and Information System (ESDIS)." This repository uses FIRMS active-fire *data* (not imagery); the same acknowledgment is given. Short credit: "NASA FIRMS".

| Item | Value |
|---|---|
| Product | VIIRS (NOAA-20/JPSS-1) I Band 375 m Active Fire Product NRT — `VJ114IMGTDL_NRT`, version 2 |
| DOI | 10.5067/FIRMS/VIIRS/VJ114IMGT_NRT.002 |
| Data centre | NASA/GSFC/EOS/ESDIS/LANCE MODIS FIRMS |
| Retrieved | 2026-10-14T02:26:35Z from `https://firms.modaps.eosdis.nasa.gov/data/active_fire/noaa-20-viirs-c2/csv/J1_VIIRS_C2_Global_24h.csv` (public, no key) |
| Files | Raw snapshot + two regional subsets derived by `poc/tools/derive_firms_subset.py`; each has a `.provenance.json` sidecar with sha256, retrieval URL/time and derivation rule. Raw file must not be modified (tests verify the hashes) |

## Use and redistribution conditions (as published by NASA)

* NASA CMR collection record for this product (accessed 2026-10-17, source C-33): **UseConstraints: "None. See disclaimer"**, **FreeAndOpenData: true**, **AccessConstraints: "No constraints"**.
* NASA Earthdata data use guidance (accessed 2026-10-14, source C-11): data from NASA-led missions are licensed **CC0** unless otherwise marked; citation is strongly encouraged; use does not imply NASA endorsement.
* LANCE disclaimer (source C-12): data are provided "as is"; users bear responsibility for their use.

Re-check the conditions before any change of repository visibility or other redistribution. Source IDs refer to `research/04_SOURCE_REGISTER.md`.

These records contain no personal data (thermal-anomaly detections: coordinates, brightness temperatures, FRP, overpass time).
