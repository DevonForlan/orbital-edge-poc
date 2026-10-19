"""JSON Schema drift tests and API contract tests (design/04)."""

from __future__ import annotations

import json

import jsonschema
import pytest
from fastapi.testclient import TestClient

from orbital_edge.api.app import create_app
from orbital_edge.cli import schemas

from conftest import POC_ROOT, make_detection

SCHEMA_DIR = POC_ROOT / "schemas"


@pytest.mark.parametrize("name", sorted(schemas()))
def test_committed_schema_matches_code(name):
    committed = json.loads((SCHEMA_DIR / f"{name}.schema.json").read_text(encoding="utf-8"))
    assert committed == schemas()[name], "run: python -m orbital_edge.cli export-schemas"


def test_event_validates_against_committed_json_schema(sim_event):
    sch = json.loads((SCHEMA_DIR / "event_object.v0.1.0.schema.json").read_text(encoding="utf-8"))
    jsonschema.Draft202012Validator.check_schema(sch)
    jsonschema.validate(sim_event().model_dump(mode="json"), sch, cls=jsonschema.Draft202012Validator)


def test_shipped_configs_validate_against_schemas():
    pol = json.loads((SCHEMA_DIR / "priority_policy.v0.1.0.schema.json").read_text(encoding="utf-8"))
    jsonschema.validate(json.loads((POC_ROOT / "policies" / "wildfire_priority_v0.1.0.json").read_text("utf-8")),
                        pol, cls=jsonschema.Draft202012Validator)
    sc = json.loads((SCHEMA_DIR / "scenario.v0.1.0.schema.json").read_text(encoding="utf-8"))
    for p in sorted((POC_ROOT / "scenarios").glob("S*.json")):
        jsonschema.validate(json.loads(p.read_text("utf-8")), sc, cls=jsonschema.Draft202012Validator)


@pytest.fixture(scope="module")
def client():
    return TestClient(create_app())


def _body(**kw):
    return make_detection(**kw).model_dump(mode="json")


def test_health(client):
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json()["event_schema_version"] == "0.1.0" and r.json()["storage"] == "in_memory"


def test_ingest_query_workflow_ack_roundtrip(client):
    r = client.post("/v0/events", json=_body(key="api-1", conf="high", lon=12.5, lat=41.5))
    assert r.status_code == 201
    ev = r.json()
    eid = ev["event_id"]
    assert ev["derived"]["priority"]["level"] == 1
    assert ev["timestamps"]["ingestion_time"]["basis"] == "wall_clock"
    assert ev["simulation"] is None
    assert client.post("/v0/events", json=_body(key="api-1")).status_code == 409
    assert client.get(f"/v0/events/{eid}").json()["event_id"] == eid
    assert client.get("/v0/events", params={"priority_level": 1}).json()["count"] >= 1
    # acknowledgment before workflow entry is an illegal transition
    assert client.post(f"/v0/events/{eid}/ack", json={"recipient": "workflow:duty-officer-alerts"}).status_code == 409
    assert client.post(f"/v0/events/{eid}/workflow-entry").json()["lifecycle"]["state"] == "workflow_entered"
    assert client.post(f"/v0/events/{eid}/ack", json={"recipient": "workflow:nobody"}).status_code == 403
    r = client.post(f"/v0/events/{eid}/ack", json={"recipient": "workflow:duty-officer-alerts"})
    assert r.status_code == 200 and r.json()["lifecycle"]["state"] == "acknowledged"
    assert r.json()["integrity"]["core_sha256"] == ev["integrity"]["core_sha256"]


def test_ack_before_workflow_entry_time_rejected(client):
    eid = client.post("/v0/events", json=_body(key="api-2")).json()["event_id"]
    client.post(f"/v0/events/{eid}/workflow-entry")
    r = client.post(f"/v0/events/{eid}/ack", json={"recipient": "workflow:operations-dashboard",
                                                   "acknowledged_at": "2000-01-01T00:00:00Z"})
    assert r.status_code == 422


def test_ingest_rejects_missing_provenance(client):
    body = _body(key="api-bad")
    body["source"]["data_origin"] = "public_dataset"
    r = client.post("/v0/events", json=body)
    assert r.status_code == 422 and r.json()["detail"]["rejected"] is True
    assert client.get("/v0/rejections").json()["count"] >= 1


def test_ingest_rejects_schema_violation(client):
    body = _body(key="api-bad2")
    body["confidence"] = {"scheme": "categorical_low_nominal_high", "value": 0.9, "source_value": "0.9"}
    assert client.post("/v0/events", json=body).status_code == 422


def test_unknown_event_404(client):
    assert client.get("/v0/events/00000000-0000-5000-8000-000000000000").status_code == 404


def test_scenarios_and_replay(client):
    items = client.get("/v0/scenarios").json()["items"]
    assert {i["scenario_id"][:3] for i in items} >= {f"S{n:02d}" for n in range(1, 11)}
    r = client.post("/v0/replays", json={"scenario_id": "S01_normal_workload"})
    assert r.status_code == 201
    run_id = r.json()["run_id"]
    res = client.get(f"/v0/experiments/{run_id}").json()
    assert set(res["results"]) == {"fifo", "priority_only", "orbital_edge"}
    assert client.post("/v0/replays", json={"scenario_id": "S99_missing"}).status_code == 404
    assert client.post("/v0/replays", json={"scenario_id": "S01_normal_workload",
                                            "policies": ["nope"]}).status_code == 422
