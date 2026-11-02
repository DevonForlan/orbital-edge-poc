"""Issue #4 slices 4.3 / 4.4b: ``e2e-replay`` (simulator -> space hop -> loopback ground hop -> timeline).

Space part: controlled simulation result; ground part: local loopback measurement. Loopback only.
"""

from __future__ import annotations

import csv
import getpass
import json

import jsonschema
import pytest

from orbital_edge.bridge.replay import manifest_json_schema, run_e2e_replay
from orbital_edge.bridge.timeline import CSV_COLUMNS, validate_timeline
from orbital_edge.cli import main as cli_main
from orbital_edge.delivery.config import BreakerConfig

from conftest import POC_ROOT

SCHEMAS = POC_ROOT / "schemas"
DUTY, ARCHIVE = "workflow:duty-officer-alerts", "workflow:batch-archive"


def load(name):
    return json.loads((SCHEMAS / name).read_text(encoding="utf-8"))


def test_s01_replay_writes_valid_timeline_csv_and_manifest(tmp_path):
    res = run_e2e_replay("S01", tmp_path / "S01")
    t, m = res.timeline, res.manifest
    assert t.counts == {"events": 150, "acknowledged": 150}
    assert m.counts["ground"]["by_status"] == {"delivered": 157} and m.counts["acknowledgments"] == 150
    assert m.audit["valid"] and m.receiver["workflow_items"] == 157 and m.receiver["duplicates"] == 0

    doc = json.loads(res.files["timeline.json"].read_text(encoding="utf-8"))
    validate_timeline(doc)
    jsonschema.validate(doc, load("e2e_timeline.v1.0.schema.json"), cls=jsonschema.Draft202012Validator)
    rows = list(csv.DictReader(res.files["timeline.csv"].open(encoding="utf-8")))
    assert len(rows) == 150 and list(rows[0]) == CSV_COLUMNS
    assert {r["space_basis"] for r in rows} == {"simulated"} and {r["ground_basis"] for r in rows} == {"wall_clock"}

    man = json.loads(res.files["manifest.json"].read_text(encoding="utf-8"))
    jsonschema.validate(man, load("e2e_run_manifest.v1.0.schema.json"), cls=jsonschema.Draft202012Validator)
    assert man["outputs"]["timeline.json"] == m.outputs["timeline.json"]
    assert {i["path"] for i in man["inputs"]} >= {"poc/scenarios/S01_normal_workload.json",
                                                   "poc/schemas/event_object.v0.1.0.schema.json"}
    text = res.files["manifest.json"].read_text(encoding="utf-8") + res.files["summary.md"].read_text(encoding="utf-8")
    assert str(tmp_path) not in text and ":\\" not in text and getpass.getuser() not in text   # no machine paths
    assert "whsec_" not in text + res.files["timeline.json"].read_text(encoding="utf-8")       # no secrets


def test_space_section_is_reproducible_and_ground_is_fresh(tmp_path):
    a = run_e2e_replay("S01", tmp_path / "a", max_events=30).manifest
    b = run_e2e_replay("S01", tmp_path / "b", max_events=30).manifest
    assert a.space_section_sha256 == b.space_section_sha256
    assert a.run_fingerprint == b.run_fingerprint and a.counts == b.counts
    assert a.max_events == 30 and a.counts["records"] == 30


def test_failure_injection_breaker_and_recover(tmp_path):
    br = BreakerConfig(enabled=True, failure_threshold=2, open_seconds=0.5, max_open_seconds=1.0)
    res = run_e2e_replay("S01", tmp_path / "f", behaviors={DUTY: "always:503", ARCHIVE: "gone"}, breaker=br,
                         recover=True, outage_s=2.0)
    m, t = res.manifest, res.timeline
    assert m.counts["ground"]["by_status"] == {"delivered": 157}          # every delivery recovered
    assert m.counts["ground"]["redrives"] > 0 and m.audit["valid"]
    assert m.recover and m.outage_window_s == 2.0 and m.failure_injection[DUTY] == "always:503"
    failed = [e for e in t.events if e.outcome in ("failed", "dead_letter")]
    assert failed                                                        # never reopened ...
    assert all(any(d.redrives for d in e.ground.deliveries) for e in failed)  # ... but redriven
    assert m.receiver["workflow_items"] == 157                           # one workflow item per delivery
    validate_timeline(json.loads(res.files["timeline.json"].read_text(encoding="utf-8")))


def test_persistent_outage_without_recover_times_out(tmp_path):
    br = BreakerConfig(enabled=True, failure_threshold=1, open_seconds=30, max_open_seconds=60)
    with pytest.raises(TimeoutError, match="--recover"):
        run_e2e_replay("S01", tmp_path / "o", behaviors={ARCHIVE: "always:503"}, breaker=br, max_events=20,
                       max_wait_s=1.0)


def test_rejects_unknown_recipient_and_ack_mode(tmp_path):
    with pytest.raises(ValueError, match="unknown recipients"):
        run_e2e_replay("S01", tmp_path, behaviors={"workflow:nobody": "gone"})
    with pytest.raises(ValueError):
        run_e2e_replay("S01", tmp_path, ack="some")


def test_ack_none_leaves_events_in_workflow(tmp_path):
    t = run_e2e_replay("S01", tmp_path, ack="none", max_events=10).timeline
    assert t.counts == {"events": 10, "delivered_to_workflow": 10}


def test_s10_public_replay_subset(tmp_path):
    m = run_e2e_replay("S10", tmp_path, max_events=200).manifest
    assert m.evidence_labels["input_data"] == "PUBLIC_DATA_REPLAY"
    assert any(i.path.startswith("poc/datasets/public/") for i in m.inputs)
    assert m.counts["records"] == 200 and m.audit["valid"]


def test_cli_e2e_replay(tmp_path, capsys):
    rc = cli_main(["e2e-replay", "S01", "--max-events", "5", "--out", str(tmp_path)])
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert out["counts"]["records"] == 5 and out["audit_valid"]
    assert (tmp_path / "S01" / "manifest.json").exists()


def test_committed_manifest_schema_matches_code():
    assert load("e2e_run_manifest.v1.0.schema.json") == manifest_json_schema(), \
        "run: python -m orbital_edge.cli export-schemas"


def test_dashboard_renders_the_committed_s01_replay_consistently():
    """#5 x #4 integration: the dashboard shows the committed real replay output value for value."""
    from orbital_edge.dashboard.adapter import load_timeline
    from orbital_edge.dashboard.render import render
    from dashboard_page import parse

    path = POC_ROOT.parent / "reports" / "e2e" / "S01" / "timeline.json"
    doc = json.loads(path.read_text(encoding="utf-8"))
    man = json.loads(path.with_name("manifest.json").read_text(encoding="utf-8"))
    import hashlib
    assert hashlib.sha256(path.read_bytes()).hexdigest() == man["outputs"]["timeline.json"]
    html = render([], None, generated_from="test", timeline=load_timeline(path, POC_ROOT.parent))
    p = parse(html)
    assert "<script" not in html.lower() and "https://" not in html
    for e in doc["events"]:
        eid = e["event_id"]
        c = {k.split(":", 2)[2]: v[0] for k, v in p.cells.items() if k.startswith(f"queue:{eid}:")}
        assert (c["space_outcome"], c["ground_delivery"], c["workflow"], c["ack"]) == (
            "downlinked", "delivered", "entered", "acknowledged")                       # queue states (simplified columns)
        assert p.cells[f"tl:{eid}:outcome"][0] == e["outcome"] == "acknowledged"      # technical block: values as given
        assert p.cells[f"tl:{eid}:ground.acknowledgments"][0] == str(e["ground"]["acknowledgments"])
        shown = sum(1 for k in p.cells if k.startswith(f"tl:{eid}:ground.deliveries[") and k.endswith("].attempt_no"))
        assert shown == sum(len(d["attempts"]) for d in e["ground"]["deliveries"])


def test_rerun_on_the_same_store_does_not_duplicate_deliveries(tmp_path):
    """R4-5: re-running the bridge on the same persistent store is idempotent (bridge_duplicate)."""
    from orbital_edge.delivery.store import DeliveryStore

    store = str(tmp_path / "rerun.sqlite")
    first = run_e2e_replay("S01", tmp_path / "1", max_events=12, store_path=store).manifest
    second = run_e2e_replay("S01", tmp_path / "2", max_events=12, store_path=store).manifest
    assert first.counts["ground"] == second.counts["ground"]            # same delivery rows, same attempts
    assert second.receiver["requests"] == 0                             # nothing re-sent
    assert second.counts["acknowledgments"] == 0                         # already acknowledged, not again
    s = DeliveryStore(store)
    acts = [e["action"] for e in s.audit_entries()]
    assert acts.count("event_bridged") == 12 and acts.count("bridge_duplicate") == 12
    assert len(s.list_deliveries()) == first.counts["ground"]["deliveries"] and s.verify_audit()["valid"]
