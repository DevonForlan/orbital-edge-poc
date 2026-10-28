"""tools/build_repro_manifest.py: schema, repo-relative paths, no user data, determinism (Issue #6). No network."""

from __future__ import annotations

import getpass
import importlib.util
import json
from pathlib import Path

import jsonschema
import pytest

from conftest import POC_ROOT

REPO = POC_ROOT.parent
_spec = importlib.util.spec_from_file_location("build_repro_manifest",
                                               REPO / "tools" / "build_repro_manifest.py")
manifest_mod = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(manifest_mod)

SCHEMA = json.loads((REPO / "validation" / "reproducibility_manifest.schema.json").read_text(encoding="utf-8"))
FIXED = "2026-01-01T00:00:00Z"


@pytest.fixture(scope="module")
def doc():
    return manifest_mod.build(REPO, generated_at=FIXED)


def test_manifest_validates_against_schema(doc):
    jsonschema.Draft202012Validator.check_schema(SCHEMA)
    jsonschema.Draft202012Validator(SCHEMA).validate(doc)


def test_manifest_covers_schemas_scenarios_datasets_and_lockfile(doc):
    paths = {g: {e["path"] for e in doc["files"][g]} for g in doc["files"]}
    assert "poc/schemas/event_object.v0.1.0.schema.json" in paths["schemas"]
    assert "poc/scenarios/S10_public_dataset_replay.json" in paths["scenarios"]
    assert "poc/datasets/public/firms_noaa20_viirs_nrt_global_24h/subset_australia_20261014.csv" in paths["datasets"]
    assert {"poc/tests/golden/S01_normal_workload.json", "poc/tests/golden/S02_congestion.json"} <= paths["golden"]
    assert "reports/phase5/paired_comparisons.json" in paths["artifacts"]
    assert doc["lockfile"]["path"] == "poc/requirements-lock.txt"
    assert {d["name"] for d in doc["dependencies"]} >= {"pydantic", "fastapi", "httpx"}


def test_dataset_hashes_match_provenance_sidecars(doc):
    by_path = {e["path"]: e["sha256"] for e in doc["files"]["datasets"]}
    for side in (REPO / "poc" / "datasets" / "public").glob("*/*.provenance.json"):
        text = side.read_text(encoding="utf-8")
        data_path = side.with_name(side.name.removesuffix(".provenance.json"))
        digest = by_path[data_path.relative_to(REPO).as_posix()]
        assert digest in text, f"sidecar {side.name} does not carry the file hash"


def test_no_absolute_paths_or_user_names(doc):
    text = json.dumps(doc)
    assert str(REPO.resolve()) not in text
    assert str(REPO.resolve()).replace("\\", "/") not in text
    assert str(Path.home()) not in text
    assert "\\\\" not in text
    try:
        user = getpass.getuser()
    except Exception:  # noqa: BLE001 - no user name available is fine
        user = None
    if user and len(user) >= 3:
        assert user.lower() not in text.lower()


def test_fixed_timestamp_gives_identical_output():
    a = manifest_mod.build(REPO, generated_at=FIXED)
    b = manifest_mod.build(REPO, generated_at=FIXED)
    assert json.dumps(a, sort_keys=True) == json.dumps(b, sort_keys=True)


def test_extra_artifact_must_be_repo_relative(tmp_path):
    outside = tmp_path / "x.json"
    outside.write_text("{}", encoding="utf-8")
    with pytest.raises(ValueError):
        manifest_mod.build(REPO, generated_at=FIXED, extra_artifacts=[str(outside)])
    with pytest.raises(ValueError):
        manifest_mod.build(REPO, generated_at=FIXED, extra_artifacts=["../outside.json"])
    doc = manifest_mod.build(REPO, generated_at=FIXED, extra_artifacts=["validation/reproducibility_manifest.schema.json"])
    assert "validation/reproducibility_manifest.schema.json" in {e["path"] for e in doc["files"]["artifacts"]}
