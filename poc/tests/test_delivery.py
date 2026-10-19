"""Phase 6: Event Delivery Service over REAL loopback HTTP to a local mock receiver.

No external system is contacted: the config layer refuses non-loopback URLs and every
test talks to a uvicorn server bound to 127.0.0.1.
"""

from __future__ import annotations

import hashlib
import itertools
import json
import sqlite3
from datetime import datetime, timezone

import jsonschema
import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from orbital_edge.api.app import create_app
from orbital_edge.delivery import signing
from orbital_edge.delivery.clock import ManualClock, parse_iso
from orbital_edge.delivery.config import DeliveryConfig, Endpoint, RetryPolicy
from orbital_edge.delivery.local_server import LocalServer
from orbital_edge.delivery.mock_receiver import MockReceiver
from orbital_edge.delivery.service import DeliveryError, DeliveryService, delivery_id_for
from orbital_edge.delivery.store import DeliveryStore
from orbital_edge.events.model import LifecycleState as S
from orbital_edge.policies.priority_rules import load_priority_policy

from conftest import POC_ROOT, make_detection

POLICY = load_priority_policy(POC_ROOT / "policies" / "wildfire_priority_v0.1.0.json")
DUTY, DASH, ARCHIVE = "workflow:duty-officer-alerts", "workflow:operations-dashboard", "workflow:batch-archive"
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

    def _make(behaviors: dict[str, str], *, retry: RetryPolicy | None = None, timeout_s: float = 5.0,
              store: DeliveryStore | None = None, extra: list[Endpoint] | None = None):
        eps = []
        names = {}
        for recipient, behavior in behaviors.items():
            name = f"ep{next(_names)}"
            rx.secrets[name] = signing.new_secret()
            rx.behaviors[name] = behavior
            names[recipient] = name
            eps.append(Endpoint(recipient=recipient, url=srv.url(f"/hooks/{name}"), secret=rx.secrets[name],
                                timeout_s=timeout_s))
        cfg = DeliveryConfig(endpoints=eps + (extra or []), retry=retry or RetryPolicy())
        return DeliveryService(store or DeliveryStore(), cfg, POLICY, clock=clock), names
    return _make


def drive(svc: DeliveryService, clock: ManualClock, rounds: int = 20) -> list[dict]:
    out = []
    for _ in range(rounds):
        out.append(svc.dispatch_due())
        nxt = svc.store.next_due_at()
        if nxt is None:
            break
        clock.advance(max(0.0, (parse_iso(nxt) - clock.now()).total_seconds()) + 0.001)
    return out


def critical(key="c1"):
    return make_detection(key=key, conf="high", lon=12.5, lat=41.5)  # level 1 -> DUTY + DASH


def standard(key="s1"):
    return make_detection(key=key, conf="high", frp=5.0)  # level 3 -> DASH


# ------------------------------------------------------------- signing / guard


def test_signature_roundtrip_and_rejections():
    sec = signing.new_secret()
    h = signing.headers(sec, "msg-1", 1_700_000_000, b'{"a":1}')
    assert signing.verify(sec, h, b'{"a":1}', 1_700_000_010) == "msg-1"
    with pytest.raises(signing.SignatureError):
        signing.verify(sec, h, b'{"a":2}', 1_700_000_010)            # tampered body
    with pytest.raises(signing.SignatureError):
        signing.verify(signing.new_secret(), h, b'{"a":1}', 1_700_000_010)  # wrong secret
    with pytest.raises(signing.SignatureError):
        signing.verify(sec, h, b'{"a":1}', 1_700_001_000)             # stale timestamp
    with pytest.raises(signing.SignatureError):
        signing.sign("not-a-secret", "m", 1, b"")


@pytest.mark.parametrize("url", ["https://example.org/hook", "http://10.0.0.5/hook", "http://192.168.1.10:8080/x",
                                 "ftp://127.0.0.1/x"])
def test_non_loopback_endpoints_are_refused(url):
    with pytest.raises(ValidationError, match="loopback|http"):
        Endpoint(recipient=DASH, url=url, secret=signing.new_secret())


def test_secret_never_serialized():
    ep = Endpoint(recipient=DASH, url="http://127.0.0.1:9/h", secret=signing.new_secret())
    assert "secret" not in ep.model_dump() and "whsec_" not in ep.model_dump_json()


# ------------------------------------------------------------------ delivery


def test_happy_path_real_http_cloudevent(make_service, receiver, clock):
    rx, _ = receiver
    svc, names = make_service({DASH: "ok"})
    ev = svc.ingest(standard("happy")).event
    assert ev.lifecycle.state is S.QUEUED and ev.timestamps.queue_entry_time is not None
    summary = svc.dispatch_due()
    assert summary["delivered"] == 1 and summary["next_due_at"] is None
    ev = svc.store.get_event(ev.event_id)
    assert [h.state.value for h in ev.lifecycle.history][-4:] == ["queued", "transmitting", "delivered",
                                                                  "workflow_entered"]
    assert ev.delivery.channel == "webhook" and ev.delivery.webhook_attempts == 1
    item = rx.inbox[names[DASH]][-1]
    assert item["event_id"] == ev.event_id and item["type"] == "org.orbitaledge.wildfire.potential_fire.v0"
    d = svc.store.get_delivery(delivery_id_for(ev.event_id, DASH))
    assert d["receipt_id"] and d["status"] == "delivered"
    assert hashlib.sha256(d["payload"].encode()).hexdigest() == d["payload_sha256"]


def test_retry_with_backoff_then_success_and_identical_payload(make_service, receiver, clock):
    rx, _ = receiver
    svc, names = make_service({DASH: "fail:2:503"})
    ev = svc.ingest(standard("retry")).event
    assert svc.dispatch_due()["retry_scheduled"] == 1
    assert svc.dispatch_due()["attempted"] == 0          # not due before the backoff elapses
    drive(svc, clock)
    rep = svc.delivery_report(ev.event_id)["deliveries"][0]
    assert rep["status"] == "delivered" and rep["attempts"] == 3
    outcomes = [a["outcome"] for a in rep["attempt_log"]]
    assert outcomes == ["retryable_http", "retryable_http", "success"]
    delays = [e["detail"]["delay_s"] for e in svc.store.audit_entries(ev.event_id) if e["action"] == "retry_scheduled"]
    assert 1.8 <= delays[0] <= 2.2 and 3.6 <= delays[1] <= 4.4          # base 2 s x2, +-10 % deterministic jitter
    shas = {r["body_sha256"] for r in rx.request_log if r["webhook_id"] == rep["delivery_id"]}
    assert len(shas) == 1                                                # every attempt carried the same bytes
    assert {r["webhook_id"] for r in rx.request_log if r["endpoint"] == names[DASH]} == {rep["delivery_id"]}


def test_backoff_is_deterministic(make_service):
    svc, _ = make_service({DASH: "ok"})
    assert svc.backoff_s("d1", 3) == svc.backoff_s("d1", 3)
    assert svc.backoff_s("d1", 20) <= 300 * 1.1


def test_attempts_exhausted_marks_event_failed(make_service, clock):
    svc, _ = make_service({DASH: "always:500"}, retry=RetryPolicy(max_attempts=3, base_backoff_s=1))
    ev = svc.ingest(standard("exhaust")).event
    drive(svc, clock)
    rep = svc.delivery_report(ev.event_id)["deliveries"][0]
    assert rep["status"] == "failed" and rep["attempts"] == 3
    ev = svc.store.get_event(ev.event_id)
    assert ev.lifecycle.state is S.FAILED and "undeliverable" in ev.lifecycle.history[-1].note
    reasons = [e["detail"].get("reason") for e in svc.store.audit_entries(ev.event_id) if e["action"] == "delivery_failed"]
    assert reasons == ["attempts_exhausted"]


def test_non_retryable_4xx_fails_immediately(make_service, clock):
    svc, _ = make_service({DASH: "always:400"})
    ev = svc.ingest(standard("bad400")).event
    drive(svc, clock)
    rep = svc.delivery_report(ev.event_id)["deliveries"][0]
    assert rep["status"] == "failed" and rep["attempts"] == 1 and rep["attempt_log"][0]["outcome"] == "permanent_http"


def test_410_gone_dead_letters(make_service, clock):
    svc, _ = make_service({DASH: "gone"})
    ev = svc.ingest(standard("gone")).event
    drive(svc, clock)
    assert [d["status"] for d in svc.store.list_deliveries("dead_letter")] == ["dead_letter"]
    assert svc.store.get_event(ev.event_id).lifecycle.state is S.FAILED


def test_timeout_is_retryable(make_service, clock):
    svc, _ = make_service({DASH: "slow:1.0"}, timeout_s=0.2, retry=RetryPolicy(max_attempts=2, base_backoff_s=1))
    ev = svc.ingest(standard("slow")).event
    svc.dispatch_due()
    rep = svc.delivery_report(ev.event_id)["deliveries"][0]
    assert rep["attempt_log"][0]["outcome"] == "timeout" and rep["status"] == "pending"


def test_connection_error_is_retryable(make_service, clock):
    dead = Endpoint(recipient=DASH, url="http://127.0.0.1:9/hooks/nothing-listens", secret=signing.new_secret(),
                    timeout_s=1)
    svc, _ = make_service({}, extra=[dead])
    ev = svc.ingest(standard("conn")).event
    svc.dispatch_due()
    rep = svc.delivery_report(ev.event_id)["deliveries"][0]
    # Linux refuses a closed port immediately (connection_error); Windows retries the SYN and the
    # client times out first (timeout). Both are retryable network failures.
    assert rep["attempt_log"][0]["outcome"] in ("connection_error", "timeout") and rep["status"] == "pending"


def test_retry_after_is_honoured(make_service, clock):
    svc, _ = make_service({DASH: "retry_after:1:30"})
    ev = svc.ingest(standard("ratelimit")).event
    svc.dispatch_due()
    delay = [e for e in svc.store.audit_entries(ev.event_id) if e["action"] == "retry_scheduled"][0]["detail"]["delay_s"]
    assert delay >= 30


def test_priority_order_of_dispatch(make_service, receiver):
    rx, _ = receiver
    svc, names = make_service({DASH: "ok", DUTY: "ok"})
    low = svc.ingest(standard("first-low")).event
    crit = svc.ingest(critical("then-critical")).event
    assert svc.dispatch_due(limit=1)["delivered"] == 1
    delivered = svc.store.list_deliveries("delivered")
    assert [d["event_id"] for d in delivered] == [crit.event_id]     # critical first despite arriving later
    assert svc.store.get_delivery(delivery_id_for(low.event_id, DASH))["status"] == "pending"


# --------------------------------------------------------------- idempotency


def test_enqueue_idempotent_and_duplicate_ingest_rejected(make_service):
    svc, _ = make_service({DASH: "ok"})
    ev = svc.ingest(standard("idem")).event
    svc.enqueue(svc.store.get_event(ev.event_id))
    assert len(svc.store.deliveries_for(ev.event_id)) == 1
    with pytest.raises(DeliveryError) as e:
        svc.ingest(standard("idem"))
    assert e.value.status == 409


def test_receiver_deduplicates_redelivery_after_lost_response(make_service, receiver, clock):
    """Simulate a crash after the receiver accepted but before the sender recorded success."""
    rx, _ = receiver
    svc, names = make_service({DASH: "ok"})
    ev = svc.ingest(standard("lost-response")).event
    svc.dispatch_due()
    did = delivery_id_for(ev.event_id, DASH)
    first = svc.store.get_delivery(did)["receipt_id"]
    svc.store.update_delivery(did, status="pending", next_attempt_at=svc.store.get_delivery(did)["delivered_at"])
    svc.dispatch_due()
    assert svc.store.get_delivery(did)["receipt_id"] == first      # same receipt returned
    assert len(rx.inbox[names[DASH]]) == 1                          # only one workflow item created


# ------------------------------------------------------------- lifecycle / ack


def test_multi_recipient_lifecycle_and_schema_compatibility(make_service, clock):
    svc, _ = make_service({DASH: "ok", DUTY: "fail:1:502"})
    ev = svc.ingest(critical("multi")).event
    svc.dispatch_due()
    assert svc.store.get_event(ev.event_id).lifecycle.state is S.TRANSMITTING   # one recipient still pending
    drive(svc, clock)
    ev = svc.store.get_event(ev.event_id)
    assert ev.lifecycle.state is S.WORKFLOW_ENTERED and ev.delivery.webhook_attempts == 3
    ev, dup = svc.acknowledge(ev.event_id, DUTY)
    assert ev.lifecycle.state is S.ACKNOWLEDGED and not dup
    t = ev.timestamps
    assert t.queue_entry_time.at <= t.scheduled_time.at <= t.delivery_completion_time.at <= t.workflow_entry_time.at \
        <= t.acknowledgment_time.at
    schema = json.loads((POC_ROOT / "schemas" / "event_object.v0.1.0.schema.json").read_text(encoding="utf-8"))
    jsonschema.validate(ev.model_dump(mode="json"), schema, cls=jsonschema.Draft202012Validator)


def test_unroutable_recipient_fails_event_honestly(make_service, clock):
    svc, _ = make_service({DASH: "ok"})                                # no endpoint for DUTY
    ev = svc.ingest(critical("unroutable")).event
    drive(svc, clock)
    ev = svc.store.get_event(ev.event_id)
    assert ev.lifecycle.state is S.FAILED and DUTY in ev.lifecycle.history[-1].note
    assert "delivery_unroutable" in [e["action"] for e in svc.store.audit_entries(ev.event_id)]


def test_ack_rules_and_idempotency(make_service, clock):
    svc, _ = make_service({DASH: "ok", DUTY: "ok"})
    ev = svc.ingest(critical("ack")).event
    with pytest.raises(DeliveryError) as e:
        svc.acknowledge(ev.event_id, DUTY)                             # before workflow entry
    assert e.value.status == 409
    drive(svc, clock)
    with pytest.raises(DeliveryError) as e:
        svc.acknowledge(ev.event_id, ARCHIVE)                          # not routed
    assert e.value.status == 403
    _, dup1 = svc.acknowledge(ev.event_id, DUTY, ack_id="k-1")
    _, dup2 = svc.acknowledge(ev.event_id, DUTY, ack_id="k-1")
    _, dup3 = svc.acknowledge(ev.event_id, DASH)
    assert (dup1, dup2, dup3) == (False, True, False)
    assert len(svc.store.acks_for(ev.event_id)) == 2
    actions = [x["action"] for x in svc.store.audit_entries(ev.event_id)]
    assert actions[-3:] == ["acknowledged", "ack_duplicate", "ack_additional"]


# ------------------------------------------------------------- audit / storage


def test_audit_chain_detects_tampering_and_deletion(make_service, clock):
    svc, _ = make_service({DASH: "fail:1:503"})
    svc.ingest(standard("audit"))
    drive(svc, clock)
    ok = svc.store.verify_audit()
    assert ok["valid"] and ok["entries"] >= 6
    svc.store.conn.execute("UPDATE audit_log SET detail='{\"forged\":true}' WHERE seq=3")
    assert svc.store.verify_audit() == {"valid": False, "entries": 3, "first_bad_seq": 3}
    svc2, _ = make_service({DASH: "ok"})
    svc2.ingest(standard("audit2"))
    svc2.dispatch_due()
    svc2.store.conn.execute("DELETE FROM audit_log WHERE seq=2")
    assert svc2.store.verify_audit()["valid"] is False


def test_file_store_persists_across_reopen(make_service, clock, tmp_path):
    path = str(tmp_path / "oe.sqlite")
    svc, _ = make_service({DASH: "ok"}, store=DeliveryStore(path))
    ev = svc.ingest(standard("persist")).event
    svc.dispatch_due()
    svc.store.conn.close()
    again = DeliveryStore(path)
    assert again.get_event(ev.event_id).lifecycle.state is S.WORKFLOW_ENTERED
    assert again.deliveries_for(ev.event_id)[0]["status"] == "delivered"
    assert again.verify_audit()["valid"]
    with pytest.raises(sqlite3.IntegrityError):
        again.conn.execute("INSERT INTO deliveries (delivery_id, event_id, recipient, priority_level, deadline, status, "
                           "created_at) VALUES ('x', 'missing-event', 'r', 1, 'd', 'pending', 'c')")


# ----------------------------------------------------------------------- API


def test_api_end_to_end_with_delivery(receiver, clock):
    rx, srv = receiver
    rx.now_fn = lambda: clock.now().timestamp()
    name = f"ep{next(_names)}"
    rx.secrets[name], rx.behaviors[name] = signing.new_secret(), "ok"
    cfg = DeliveryConfig(endpoints=[Endpoint(recipient=DASH, url=srv.url(f"/hooks/{name}"), secret=rx.secrets[name])])
    client = TestClient(create_app(delivery_config=cfg, clock=clock))
    h = client.get("/health").json()
    assert h["delivery"] == {"enabled": True, "endpoints": 1, "loopback_only": True}
    ev = client.post("/v0/events", json=standard("api").model_dump(mode="json")).json()
    eid = ev["event_id"]
    assert ev["lifecycle"]["state"] == "queued"
    assert client.get("/v0/deliveries", params={"status": "pending"}).json()["count"] == 1
    assert client.post(f"/v0/events/{eid}/workflow-entry").status_code == 409   # handled by webhook delivery
    assert client.post("/v0/delivery/dispatch").json()["delivered"] == 1
    assert client.get(f"/v0/events/{eid}").json()["lifecycle"]["state"] == "workflow_entered"
    r1 = client.post(f"/v0/events/{eid}/ack", json={"recipient": DASH}, headers={"Idempotency-Key": "abc"})
    r2 = client.post(f"/v0/events/{eid}/ack", json={"recipient": DASH}, headers={"Idempotency-Key": "abc"})
    assert r1.status_code == r2.status_code == 200 and r2.json()["ack_duplicate"] is True
    rep = client.get(f"/v0/events/{eid}/deliveries").json()
    assert rep["deliveries"][0]["attempt_log"][0]["http_status"] == 200 and len(rep["acknowledgments"]) == 1
    audit = client.get(f"/v0/events/{eid}/audit").json()
    assert audit["chain"]["valid"] and audit["items"][0]["action"] == "event_ingested"
    assert client.get("/v0/audit/verify").json()["valid"] is True


# ------------------------------------------------------------- config / demo


def test_example_config_loads_without_secrets():
    from orbital_edge.delivery.config import load_delivery_config

    cfg = load_delivery_config(POC_ROOT / "delivery" / "endpoints.example.json")
    assert {e.recipient for e in cfg.endpoints} == {DUTY, DASH, ARCHIVE}
    assert all(e.secret is None and e.secret_env for e in cfg.endpoints)


def test_delivery_demo_on_real_firms_rows(tmp_path):
    from orbital_edge.delivery.demo import run_demo

    rep = run_demo(tmp_path / "demo.json")
    assert rep["events_ingested"] == 59 and rep["events_rejected"] == 0
    assert rep["delivery_status"] == {"delivered": 59}
    assert rep["attempts_total"] == 59 + 3                       # three scripted 503s were retried
    assert rep["event_states_after_ack"] == {"acknowledged": 59}
    assert rep["audit_chain"]["valid"] and rep["receiver_stats"]["rejected_signature"] == 0
