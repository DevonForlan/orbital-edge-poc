# Reproducibility manifest (`repro-manifest/1.0`)

> **Status:** format, schema and generator ready (Issue #6). A pre-merge record for the release-candidate stack is published on Issue #6 (§7); the manifest of the merged RC commit is produced after the merges. AI-assisted; requires human review.

## 1. Purpose
A third party can check that they run the same code, interpreter, dependencies, scenarios, policies, schemas, datasets and generated artefacts as the validation report. The manifest is a **file inventory**. It does not run anything and records no result.

## 2. Files
| File | Role |
|---|---|
| [`reproducibility_manifest.schema.json`](reproducibility_manifest.schema.json) | JSON Schema (draft 2020-12) of the manifest |
| `tools/build_repro_manifest.py` | Generator: stdlib only, offline, read-only on the repository |
| `poc/tests/test_repro_manifest.py` | Schema validation, coverage, no absolute paths or user names, determinism, dataset hashes match provenance sidecars |

## 3. Generate
From the repository root, with the PoC virtual environment active (so that `installed` versions are read from the same interpreter that runs the tests):

```bash
python tools/build_repro_manifest.py --out reproducibility_manifest.json
python tools/build_repro_manifest.py --generated-at 2026-01-01T00:00:00Z     # fixed time: byte-identical output for an unchanged tree
python tools/build_repro_manifest.py --artifact reports/phase6/delivery_demo.json   # add a repo-relative artefact (repeatable)
```

The output file name and location are the operator's choice. Do not commit a manifest generated from a branch: its `repository.sha` would not match the merged commit.

## 4. Content
| Field | Meaning |
|---|---|
| `manifest_version` | `repro-manifest/1.0` |
| `generated_at` | 2026-10-28 (pre-merge record) |
| `disclaimer` | evidence statement: inventory only, no mission / flight / partner measurement |
| `repository.sha`, `repository.dirty` | `git rev-parse HEAD`; whether tracked files were modified. `null` when git is unavailable |
| `python.version`, `python.implementation` | interpreter that ran the generator |
| `platform.system`, `platform.machine` | OS family and CPU architecture only (no host name, no user name) |
| `lockfile` | `poc/requirements-lock.txt` with sha256 |
| `dependencies[]` | `name`, `locked` (from the lock file), `installed` (from the running interpreter, or `null`) |
| `files.schemas` | `poc/schemas/*.json` |
| `files.scenarios`, `files.mission_profiles` | `poc/scenarios/*.json`, `poc/scenarios/mission_profiles/*.json` |
| `files.policies`, `files.sweep_configs`, `files.delivery_configs` | `poc/policies/*.json`, `poc/sweeps/*.json`, `poc/delivery/*.json` |
| `files.datasets` | public FIRMS snapshot and subsets plus their provenance sidecars (`poc/datasets/public/*/`) |
| `files.golden` | `poc/tests/golden/*.json` |
| `files.artifacts` | `reports/phase5/*.{json,csv}`, `reports/phase6/*.json`, `reports/runs/*/*/{manifest,metrics}.json` and `comparison.md`, plus any `--artifact` |

Every file entry is `{path, sha256, bytes}`. Lists are sorted by path.

## 5. Privacy and portability rules
- Paths are **repository-relative** with POSIX separators. The schema rejects a leading `/`, a drive letter, a backslash and any `..` segment; the generator refuses an `--artifact` outside the repository.
- No absolute path, home directory, host name or user name is written (tested).
- Text files are normalised to LF by `.gitattributes`, and `poc/datasets/**` and `*.csv` are stored byte-exact, so hashes are the same on Windows and Linux checkouts. Cross-platform byte identity of *regenerated* reports is not tested (L-41).
- No network access; no secret is read.

## 6. How a reviewer uses it
1. Check out `repository.sha`; create the venv with `poc/requirements-lock.txt`.
2. Run the generator with the same `--generated-at` value and compare with the published manifest (`diff`). Differences in `python`, `platform` or `installed` explain environment drift; any difference in `files` means different inputs or artefacts.
3. Regenerate artefacts with the commands in [`../demo/DEMO_RUNBOOK.md`](../demo/DEMO_RUNBOOK.md) §2 and re-run the generator: unchanged simulation artefacts must keep their sha256 (deterministic simulator). Ground-hop wall-clock artefacts differ between runs by nature (`design/12` §10) and are not expected to match.

## 7. Release-candidate manifest
| Item | Value |
|---|---|
| Commit | pre-merge record: `121f2ba` (stack, see `TECHNICAL_VALIDATION_REPORT.md` §1); merged RC commit: deferred until the merges |
| `generated_at` | 2026-10-28 (pre-merge record) |
| Manifest sha256 | `ee852644527fb17c8d4e55b12f93d6afcd125dacd9dc4d13e50c5ffe6bfcb618` (pre-merge record) |
| Where published | Issue #6 comment (pre-merge record); the RC-commit manifest goes to Issue #6 or a release asset (owner decision) |
