"""Issue #3 slice 3.3: delivery-level redrive (owner decision D3 = A), real loopback HTTP.

Same delivery_id (= webhook-id) and the same frozen payload bytes; redrive_id is the
idempotency key; a failed Event Object is never reopened. The receiver de-duplicates by
webhook-id, which gives receiver-side exactly-once *application*; this is not a claim of
exactly-once transport. All times are local loopback measurements (basis wall_clock).
"""

from __future__ import annotations

import itertools
import json
import time
from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient

from orbital_edge.api.app import create_app
from orbital_edge.cli import main as cli_main
from orbital_edge.delivery import signing
from orbital_edge.delivery.clock import ManualClock, parse_iso
from orbital_edge.delivery.config import BreakerConfig, DeliveryConfig, Endpoint, RetryPolicy
from orbital_edge.delivery.local_server import LocalServer
from orbital_edge.delivery.metrics import delivery_metrics
from orbital_edge.delivery.mock_receiver import MockReceiver
from orbital_edge.delivery.service import DeliveryError, DeliveryService, delivery_id_for
from orbital_edge.delivery.store import DeliveryStore
from orbital_edge.events.model import LifecycleState as S
from orbital_edge.policies.priority_rules import load_priority_policy

from conftest import POC_ROOT, make_detection

POLICY = load_priority_policy(POC_ROOT / "policies" / "wildfire_priority_v0.1.0.json")
DASH = "workflow:operations-dashboard"
FAST = RetryPolicy(max_attempts=2, base_backoff_s=0.01, max_backoff_s=0.05)
_names = itertools.count()


@pytest.fixture(scope="module")
def receiver():
    rx = MockReceiver({}, {})
    with LocalServer(rx.app()) as srv:
        yield rx, srv


@pytest.fixture
def clock():
    return ManualClock(datetime.now(timezone.utc).replace(microsecond=0))


@pytest.fixture
def make_service(receiver, clock):
    rx, srv = receiver
    rx.now_fn = lambda: clock.now().timestamp()

    def _make(behavior: str, *, retry: RetryPolicy = FAST, timeout_s: float = 5.0, store=None,
              breaker: BreakerConfig | None = None):
        name = f"rd{next(_names)}"
        rx.secrets[name] = signing.new_secret()
        rx.behaviors[name] = behavior
        ep = Endpoint(recipient=DASH, url=srv.url(f"/hooks/{name}"), secret=rx.secrets[name], timeout_s=timeout_s)
        cfg = DeliveryConfig(endpoints=[ep], retry=retry, breaker=breaker or BreakerConfig())
        return DeliveryService(store or DeliveryStore(), cfg, POLICY, clock=clock), name
    return _make


def drive(svc: DeliveryService, clock: ManualClock, rounds: int = 20) -> None:
    for _ in range(rounds):
        svc.dispatch_due()
        nxt = svc.store.next_due_at()
        if nxt is None:
            return
        clock.advance(max(0.0, (parse_iso(nxt) - clock.now()).total_seconds()) + 0.001)


def failed_delivery(svc, clock, key="r1"):
    ev = svc.ingest(make_detection(key=key, conf="high", frp=5.0)).event   # level 3 -> DASH only
    drive(svc, clock)
    did = delivery_id_for(ev.event_id, DASH)
    return ev.event_id, did


def actions(svc, **kw) -> list[str]:
    return [e["action"] for e in svc.store.audit_entries(**kw)]


def test_failed_delivery_redrives_to_delivered_and_event_stays_failed(make_service, clock, receiver):
    svc, name = make_service("fail:2:503")
    eid, did = failed_delivery(svc, clock)
    before = svc.store.get_delivery(did)
    assert before["status"] == "failed" and before["attempts"] == 2
    assert svc.store.get_event(eid).lifecycle.state is S.FAILED

    view, dup = svc.redrive(did, reason="endpoint fixed", actor="ops")
    assert not dup and view["delivery"]["status"] == "pending" and view["redrive"]["result"] is None
    drive(svc, clock)

    after = svc.store.get_delivery(did)
    assert after["status"] == "delivered" and after["delivery_id"] == did
    assert after["payload"] == before["payload"] and after["payload_sha256"] == before["payload_sha256"]
    assert after["attempts"] == 3
    ev = svc.store.get_event(eid)
    assert ev.lifecycle.state is S.FAILED                                  # never reopened
    assert S.QUEUED not in [h.state for h in ev.lifecycle.history[-2:]]
    rep = svc.delivery_report(eid)
    assert rep["event_state"] == "failed" and rep["effective_delivery_status"] == "delivered"
    (rd,) = rep["deliveries"][0]["redrives"]
    assert rd["result"] == "delivered" and rd["prior_status"] == "failed" and rd["prior_attempts"] == 2
    rx, _ = receiver
    sent = [r for r in rx.request_log if r["endpoint"] == name]
    assert {r["webhook_id"] for r in sent} == {did}                        # same webhook-id every time
    assert {r["body_sha256"] for r in sent} == {before["payload_sha256"]}  # same bytes every time
    acts = actions(svc, event_id=eid)
    assert acts.index("delivery_redrive_requested") < acts.index("delivery_redrive_enqueued") \
        < acts.index("delivery_redrive_completed")
    assert svc.store.verify_audit()["valid"]
    assert delivery_metrics(svc.store)["overall"]["redrives"] == 1


def test_same_redrive_id_is_idempotent(make_service, clock):
    svc, _ = make_service("fail:2:503")
    _, did = failed_delivery(svc, clock)
    v1, d1 = svc.redrive(did, reason="retry", redrive_id="rd-1")
    v2, d2 = svc.redrive(did, reason="retry", redrive_id="rd-1")
    assert (d1, d2) == (False, True) and v1["redrive"] == v2["redrive"]
    drive(svc, clock)
    v3, d3 = svc.redrive(did, reason="retry", redrive_id="rd-1")           # after completion: still the same
    assert d3 and v3["redrive"]["result"] == "delivered"
    assert len(svc.store.redrives_for(did)) == 1
    acts = actions(svc)
    assert acts.count("delivery_redrive_requested") == 1 and acts.count("delivery_redrive_duplicate") == 2
    assert svc.store.get_delivery(did)["attempts"] == 3


def test_derived_redrive_id_deduplicates_a_double_submit(make_service, clock):
    svc, _ = make_service("fail:2:503")
    _, did = failed_delivery(svc, clock)
    v1, d1 = svc.redrive(did, reason="retry")
    v2, d2 = svc.redrive(did, reason="retry")
    assert not d1 and d2 and v1["redrive"]["redrive_id"] == v2["redrive"]["redrive_id"]


def test_redrive_id_reused_for_another_delivery_conflicts(make_service, clock):
    svc, _ = make_service("always:503")
    _, did1 = failed_delivery(svc, clock, "a")
    _, did2 = failed_delivery(svc, clock, "b")
    svc.redrive(did1, reason="x", redrive_id="shared")
    with pytest.raises(DeliveryError) as exc:
        svc.redrive(did2, reason="x", redrive_id="shared")
    assert (exc.value.status, exc.value.reason) == (409, "redrive_id_conflict")


def test_lost_response_is_applied_once_by_the_receiver(make_service, clock, receiver):
    """The receiver accepted the original, but the sender timed out before the response."""
    rx, _ = receiver
    svc, name = make_service("slow:0.6", retry=RetryPolicy(max_attempts=1), timeout_s=0.2)
    eid, did = failed_delivery(svc, clock, "lost")
    row = svc.store.get_delivery(did)
    assert row["status"] == "failed" and svc.store.attempts_for(did)[0]["outcome"] == "timeout"
    deadline = time.monotonic() + 10
    while not rx.inbox.get(name) and time.monotonic() < deadline:
        time.sleep(0.05)
    assert len(rx.inbox[name]) == 1                                         # applied once already
    rx.behaviors[name] = "ok"
    svc.redrive(did, reason="sender saw a timeout")
    drive(svc, clock)
    assert svc.store.get_delivery(did)["status"] == "delivered"
    assert len(rx.inbox[name]) == 1                                         # still one workflow item
    sent = [r for r in rx.request_log if r["endpoint"] == name]
    assert len(sent) == 2 and {r["webhook_id"] for r in sent} == {did}
    assert {r["body_sha256"] for r in sent} == {row["payload_sha256"]}
    assert svc.store.get_event(eid).lifecycle.state is S.FAILED


def test_status_rules(make_service, clock):
    svc, _ = make_service("gone")
    _, did = failed_delivery(svc, clock)
    assert svc.store.get_delivery(did)["status"] == "dead_letter"
    with pytest.raises(DeliveryError) as exc:
        svc.redrive(did, reason="x")
    assert (exc.value.status, exc.value.reason) == (409, "gone_requires_force")
    view, _ = svc.redrive(did, reason="endpoint re-registered", force_gone=True)
    assert view["delivery"]["status"] == "pending" and view["redrive"]["prior_status"] == "dead_letter"
    with pytest.raises(DeliveryError) as exc:
        svc.redrive(did, reason="again", redrive_id="other")               # pending now
    assert (exc.value.status, exc.value.reason) == (409, "not_redrivable")
    with pytest.raises(DeliveryError) as exc:
        svc.redrive("00000000-0000-5000-8000-000000000000", reason="x")
    assert exc.value.status == 404
    with pytest.raises(DeliveryError) as exc:
        svc.redrive(did, reason="  ")
    assert exc.value.reason == "reason_required"


def test_each_redrive_grants_max_attempts_more(make_service, clock):
    svc, _ = make_service("always:503")
    _, did = failed_delivery(svc, clock)
    assert svc.store.get_delivery(did)["attempts"] == 2
    svc.redrive(did, reason="first")
    drive(svc, clock)
    row = svc.store.get_delivery(did)
    assert row["status"] == "failed" and row["attempts"] == 4
    assert svc.store.redrives_for(did)[0]["result"] == "failed"
    svc.redrive(did, reason="second")                                       # new derived id (attempts changed)
    drive(svc, clock)
    assert svc.store.get_delivery(did)["attempts"] == 6 and len(svc.store.redrives_for(did)) == 2


def test_restart_after_redrive_request(make_service, clock, receiver, tmp_path):
    rx, _ = receiver
    path = str(tmp_path / "redrive.sqlite")
    svc, name = make_service("fail:2:503", store=DeliveryStore(path))
    eid, did = failed_delivery(svc, clock)
    svc.redrive(did, reason="before restart", redrive_id="rr")
    svc.close()
    svc.store.conn.close()

    svc2 = DeliveryService(DeliveryStore(path), svc.config, POLICY, clock=clock)
    assert svc2.store.get_delivery(did)["status"] == "pending"
    drive(svc2, clock)
    assert svc2.store.get_delivery(did)["status"] == "delivered"
    assert svc2.store.get_redrive("rr")["result"] == "delivered"
    _, dup = svc2.redrive(did, reason="before restart", redrive_id="rr")
    assert dup
    assert len(rx.inbox[name]) == 1 and svc2.store.verify_audit()["valid"]


def test_breaker_open_defers_a_redriven_delivery(make_service, clock):
    br = BreakerConfig(enabled=True, failure_threshold=2, open_seconds=30, max_open_seconds=60)
    svc, _ = make_service("always:503", breaker=br)
    _, did = failed_delivery(svc, clock)
    assert svc.endpoint_states()[0]["state"] == "open"
    svc.redrive(did, reason="try again")
    summary = svc.dispatch_due()
    assert summary["attempted"] == 0 and summary["breaker_deferred"] == 1
    assert svc.store.get_delivery(did)["attempts"] == 2                     # deferral is not an attempt


def test_api_and_cli(make_service, clock, tmp_path, receiver):
    rx, srv = receiver
    path = str(tmp_path / "api.sqlite")
    svc, name = make_service("fail:2:503", store=DeliveryStore(path))
    eid, did = failed_delivery(svc, clock)
    app = create_app(delivery_config=svc.config, store_path=path, clock=clock)
    with TestClient(app) as c:
        r = c.post(f"/v0/deliveries/{did}/redrive", json={"reason": "api"}, headers={"Idempotency-Key": "k1"})
        assert r.status_code == 200, r.text
        body = r.json()
        assert body["redrive"]["redrive_id"] == "k1" and not body["duplicate"] and "payload" not in body["delivery"]
        assert c.post(f"/v0/deliveries/{did}/redrive", json={"reason": "api", "redrive_id": "k1"}).json()["duplicate"]
        r = c.post(f"/v0/deliveries/{did}/redrive", json={"reason": "api", "redrive_id": "k2"})
        assert r.status_code == 409 and r.json()["detail"]["reason"] == "not_redrivable"
        assert c.post("/v0/deliveries/nope/redrive", json={"reason": "x"}).status_code == 404
        assert c.post(f"/v0/deliveries/{did}/redrive", json={"reason": ""}).status_code == 422
        assert c.post(f"/v0/deliveries/{did}/redrive", json={"reason": "x", "bogus": 1}).status_code == 422

    # CLI on a second failed delivery in the same store.
    rx.behaviors[name] = "always:503"
    eid2, did2 = failed_delivery(svc, clock, "cli")
    cfg_path = tmp_path / "endpoints.json"
    cfg_path.write_text(json.dumps({"endpoints": [{"recipient": DASH, "url": srv.url(f"/hooks/{name}"),
                                                   "secret_env": "OE_WHSEC_REDRIVE_TEST"}]}), encoding="utf-8")
    rc = cli_main(["delivery-redrive", "--config", str(cfg_path), "--store", path, "--delivery-id", did2,
                   "--reason", "cli", "--redrive-id", "c1"])
    assert rc == 0
    assert DeliveryStore(path).get_redrive("c1")["delivery_id"] == did2
    rc = cli_main(["delivery-redrive", "--config", str(cfg_path), "--store", path, "--delivery-id", "nope",
                   "--reason", "cli"])
    assert rc == 2


def test_ingest_path_without_redrive_is_unchanged(make_service, clock):
    svc, _ = make_service("ok")
    eid, did = failed_delivery(svc, clock, "ok")
    assert svc.store.get_event(eid).lifecycle.state is S.WORKFLOW_ENTERED
    assert svc.store.redrives_for(did) == [] and "delivery_redrive_requested" not in actions(svc)
    rep = svc.delivery_report(eid)
    assert rep["effective_delivery_status"] == "delivered" and rep["deliveries"][0]["redrives"] == []
