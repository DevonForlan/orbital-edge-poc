# Demo checklist — Orbital Edge PoC

> **Status:** skeleton (Issue #6). Tick each item during the final rehearsal on a clean checkout of the release-candidate commit; record results in [`DEMO_RUNBOOK.md`](DEMO_RUNBOOK.md) §7. Every result is `TBD_FROM_FINAL_RUN` until then. AI-assisted; requires human review.

## 1. Pre-flight (clean checkout)
- [ ] Fresh clone at commit `TBD_FROM_FINAL_RUN`; `git status --short` empty.
- [ ] venv created with `poc/requirements-lock.txt`; `python -m orbital_edge.cli --help` lists the expected commands. Result: `TBD_FROM_FINAL_RUN`
- [ ] Full `pytest` green. Counts: `TBD_FROM_FINAL_RUN`
- [ ] `export-schemas` leaves `poc/schemas/` unchanged.
- [ ] Reproducibility manifest generated (`tools/build_repro_manifest.py`); sha256 `TBD_FROM_FINAL_RUN`
- [ ] No `OE_WHSEC_*` value in any file, shell history export or screenshot; secrets only in the session environment.
- [ ] Network: no endpoint other than 127.0.0.1 configured (the loopback guard refuses others).
- [ ] Browser opens the dashboard HTML from disk; no network access needed.
- [ ] Screen sharing: no file paths with user names, no unrelated windows, no company material.

## 2. Run-through
| Mode | Steps | Result |
|---|---|---|
| A — Happy Path | A1–A3, A5, A7 (A4, A6, A8 PENDING) | `TBD_FROM_FINAL_RUN` |
| B — Failure / Recovery | B1–B5, B7 (B6 optional; B8, B9 PENDING) | `TBD_FROM_FINAL_RUN` |
| C — Public FIRMS Replay | C1–C4 (C5 PENDING) | `TBD_FROM_FINAL_RUN` |
| Clean-up | runbook §6; `git status --short` empty | `TBD_FROM_FINAL_RUN` |

## 3. Content review (before any external use)
- [ ] Every number shown or spoken carries an evidence label (CONTROLLED_ASSUMPTION, MEASURED_SIMULATION_RESULT, LOCAL_MEASUREMENT, PUBLIC_DATA_REPLAY, TAS_INPUT_REQUIRED).
- [ ] The level-2 trade-off is shown together with the overall SLA result (C-02).
- [ ] Adverse findings are shown, not filtered.
- [ ] No wording from the "Global forbidden wording" list of [`../validation/CLAIMS_REGISTER.md`](../validation/CLAIMS_REGISTER.md) appears in slides, script, voice-over or captions.
- [ ] No partner (TAS) data, no partner-validated or partner-tested claim, no mission performance claim.
- [ ] NASA FIRMS is described as public-data replay input only.
- [ ] Delivery is described as loopback-only, local measurements.
- [ ] No end-to-end / cross-basis latency is stated.
- [ ] No novelty claim for prioritised event delivery.
- [ ] Third-party material (decks, programme material) excluded.
- [ ] Owner review recorded on Issue #6 before any external use: `TBD_FROM_FINAL_RUN`
