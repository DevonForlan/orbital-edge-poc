# Demo checklist — Orbital Edge PoC

> **Status:** final (Issue #6). Tick each item during the final rehearsal on a clean checkout of the release-candidate commit; record results in [`DEMO_RUNBOOK.md`](DEMO_RUNBOOK.md) §7. Rehearsal of 2026-10-28 recorded below (stack worktree; the fresh-clone run of the merged commit is RC-20). AI-assisted; requires human review.

## 1. Pre-flight (clean checkout)
- [x] Clean tree at `7d1389e` (stack worktree); `git status --short` empty after the run. Fresh clone from GitHub at `30872f7`: install, tests and demo modes A / B / C (S01, S02 failure / recovery, S10) pass; repeat on the merged commit: RC_CHECKLIST post-merge steps 2–3.
- [ ] venv created with `poc/requirements-lock.txt`; `python -m orbital_edge.cli --help` lists the expected commands. Result: pass (CLI smoke of the RC regression)
- [x] Full `pytest` green. Counts: 348 passed, 0 failed, 0 skipped, 1 warning (Starlette TestClient deprecation, Q-10)
- [x] `export-schemas` leaves `poc/schemas/` unchanged.
- [ ] Reproducibility manifest generated (`tools/build_repro_manifest.py`); sha256 `f3b7f81ad1c99298ba310faf2d0eecd4a065a905ab2708a2c63482da88003ce3` (pre-merge record)
- [ ] No `OE_WHSEC_*` value in any file, shell history export or screenshot; secrets only in the session environment.
- [ ] Network: no endpoint other than 127.0.0.1 configured (the loopback guard refuses others).
- [ ] Browser opens the dashboard HTML from disk; no network access needed.
- [ ] Screen sharing: no file paths with user names, no unrelated windows, no company material.

## 2. Run-through
| Mode | Steps | Result |
|---|---|---|
| A — Happy Path | A1–A8 | PASS |
| B — Failure / Recovery | B1–B9 | PASS |
| C — Public FIRMS Replay | C1–C5 | PASS |
| Clean-up | runbook §6; `git status --short` empty | PASS (no new file under `poc/` or `reports/`) |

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
- [x] Owner review recorded on Issue #6 (RC-23, conditional owner approval in #51). Any **external** use or sharing of the materials still needs the owner's review.
