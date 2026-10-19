# GitHub Security Review — Orbital Edge PoC

> Review performed 2026-10-16 before the first commit, with AI assistance (Claude Code). The project owner must confirm this review before anything is pushed. Target: **private** repository `orbital-edge-poc`. A private repository is still an external service: the same care applies as for any external sharing (applicable AI usage policy: no sensitive data, credentials, customer data or confidential documents; AI-generated content requires human review; AI conversation logs are not shared).

## 1. Inventory results

| Check | Result |
|---|---|
| Git installed | Yes (2.54.0.windows.1) |
| GitHub CLI installed | Yes (gh 2.96.0) |
| GitHub CLI logged in | No (login must be done by the project owner via the official `gh auth login` flow) |
| Existing Git repository / history | **None** before this review (no `.git` in the project or any parent folder) → no history to clean |
| Existing remote | None |
| Git identity configured | None (to be set per repository before the first commit) |
| `core.autocrlf` | `true` at system level → repository sets `core.autocrlf=false` and adds `.gitattributes` so hash-verified datasets keep their exact bytes |

## 2. Secret and sensitive-content scan

Scanned all files except `poc/.venv/`, caches and the binary Office files.

| Pattern | Result |
|---|---|
| Webhook secrets (`whsec_…`), GitHub tokens (`ghp_`, `github_pat_`), `sk-…`, AWS keys, private keys, Slack tokens, `Bearer …`, `password=`, `api_key=`, FIRMS `MAP_KEY=` | **None found** |
| `.env` / `.env.*`, `*.key`, `*.pem`, credential files | **None found** |
| SQLite / database files | **None on disk** (delivery store defaults to `:memory:`; tests use temporary folders) — ignored by rule for the future |
| Log files | None outside `.claude/` |
| E-mail addresses | **None found** in candidate files |
| Absolute local paths / username | One occurrence in `poc/README.md` (Windows path with user name) → **replaced** with `<path-to-your-clone>` |
| Personal names | Proposal lead name ("Devon Tseng / Devonian Signal") appears in `README.md`, `research/04_SOURCE_REGISTER.md`, `spec/07_…`, `poc/README.md` — it is the project owner's own name as used in the proposal → kept; owner to confirm (§4) |
| Webhook secrets in code/config | None: secrets are read from environment variables or generated at runtime for tests; `Endpoint.secret` is excluded from serialization (tested); `delivery/endpoints.example.json` holds only environment-variable *names* |

## 3. Tracked vs excluded

### 3.1 Tracked

The exact final list is produced with `git add --dry-run -A` immediately before the first commit and reviewed by the owner (it is kept locally in `local_review/`, not in the repository). Content areas:

| Area | Content |
|---|---|
| Root | `README.md`, `DEVELOPMENT_STATUS.md`, `CLAUDE.md`, `CONTRIBUTING.md`, `.gitignore`, `.gitattributes` |
| `research/` | Domain research, dataset catalog, solutions comparison, source register, findings (AI-assisted, marked for human review). The register keeps only a neutral note for the third-party programme presentation (P-04) |
| `spec/`, `design/` | PoC specification v0.2, experiment matrix, Event Object contract, baselines, metrics, acceptance criteria, decisions; architecture, API, simulator, delivery service, UI wireframes, tests, roadmap |
| `poc/src`, `poc/tests`, `poc/tools` | Source code, tests (incl. golden regression snapshots), tools |
| `poc/policies`, `poc/scenarios`, `poc/sweeps`, `poc/schemas`, `poc/delivery` | Versioned configs, JSON Schemas, example delivery config (no secrets) |
| `poc/datasets/public/…` | NASA FIRMS NOAA-20 VIIRS NRT snapshot (7.0 MB) + two derived subsets + provenance sidecars + README with terms and acknowledgment — needed for reproducible, hash-verified tests |
| `reports/` | `RESULTS_SUMMARY.md`, `PHASE5_*.md`, `reports/phase5/` machine-readable results (≈6 MB), `reports/phase6/delivery_demo.json`, and per-run `manifest.json`, `metrics.json`, `comparison.md`, `rejections.json`, `event_objects_sample.json` |
| `.github/`, `docs/` | CI workflow, PR and issue templates, collaboration workflow, this security review |

### 3.2 Excluded by `.gitignore`

| Excluded | Reason |
|---|---|
| `.claude/` (Claude Code conversation logs and session state) | AI conversation logs; contain prompts and internal discussion |
| `local_reference/` | Local-only reference notes (e.g. the original P-04 register row describing the third-party programme presentation) |
| `local_review/` | Superseded pre-push / approval working documents (contain account details and review notes) |
| `poc/.venv/`, `__pycache__/`, `*.egg-info/`, `.pytest_cache/` | Machine-specific / regenerable |
| `.env*`, keys, credential files, `secrets/`, `*.whsec` | Secrets must never be committed |
| `*.sqlite*`, `*.db` | Runtime databases of the delivery service |
| `*.log`, temp files, Office lock files, OS files, editor settings | Local noise |
| `reports/runs/**/records_*.json` (≈29 MB) | Large and fully regenerable (`python -m orbital_edge.cli run-all`; deterministic, same run IDs) |
| All `*.pptx`, `*.docx`, `*.pdf`, contact sheets, slide renders | Proposal documents and meeting decks — kept local by owner decision (R1, R2) |
| `補充資料/` | Third-party programme presentation and images received in the Space Business Catalyst context — not ours to redistribute (R3) |

## 4. Owner decisions (2026-10-17) and their limits

| # | Item | Decision | Basis / limit |
|---|---|---|---|
| R1 | Proposal documents (Supporting Document, Reader Deck) | **Excluded** | Owner decision; their concepts are represented only through the owner's own positioning and technical concepts in `spec/` and `research/` |
| R2 | Meeting decks, contact sheets, renders | **Excluded** | Owner decision |
| R3 | `補充資料/` (third-party programme presentation, images) | **Excluded**; summary moved to `local_reference/` | Redistribution not confirmed |
| R4 | `.claude/` conversation logs | **Excluded** | Applicable AI usage policy |
| R5 | Project ownership and storage location | Personal account `DevonForlan`, **private** repository | **Owner statement:** independent personal project; no employer involvement, resources, code or internal data. Recorded as the owner's confirmation only — **not** a completed legal or third-party data-rights review. AI-generated content still requires human review |
| R6 | Owner's own name (proposal lead / project owner) | Kept | Owner's own name in own project documents |
| R7 | NASA FIRMS snapshot and derived files | **Included** | NASA CMR record for `VJ114IMGTDL_NRT` v2 (accessed 2026-10-17, source C-33): UseConstraints "None. See disclaimer", FreeAndOpenData true, AccessConstraints "No constraints"; NASA data use guidance CC0 (C-11, 2026-10-14); acknowledgment given in `poc/datasets/public/…/README.md`. Earthdata web pages could not be re-read automatically on 2026-10-17 (HTTP 403) |
| R8 | Commit author | `DevonForlan <172567406+DevonForlan@users.noreply.github.com>` | GitHub no-reply address |

## 4a. Content neutrality edits (2026-10-17, documentation only)

* Statements that could suggest employer participation were reworded to the actual status ("independent personal project; no organisational involvement or resource commitment") in `README.md`, `CLAUDE.md`, `poc/README.md`, `DEVELOPMENT_STATUS.md`, `spec/01`, `design/08`, `research/01`, `research/04`, this document.
* Policy references now read "applicable AI usage policy".
* `research/04` P-04 row replaced by a neutral note; original row kept in `local_reference/`.
* No core code, configuration, experiment data or results were changed.

## 5. Rules for the future

* Never commit secrets; use environment variables (`OE_WHSEC_*`) and `new-webhook-secret` for local testing.
* Delivery endpoints must stay loopback-only (enforced in code and tests); CI never sends webhooks outside the runner.
* New datasets need a provenance sidecar and a licence check before they are committed.
* Office/PDF documents stay ignored unless the owner explicitly approves an individual file (`git add -f <file>` after approval, recorded here).
* Re-run the scan in §2 before every release or before changing repository visibility. **The repository must remain private.**
