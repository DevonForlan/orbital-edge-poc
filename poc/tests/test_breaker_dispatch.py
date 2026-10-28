"""Issue #3 slice 3.2: circuit breaker wired into dispatch (real loopback HTTP, mock receiver).

ManualClock drives cool-downs and retries deterministically; the webhook calls are real
loopback requests. Timings are local measurements of a PoC, not performance claims.
"""

from __future__ import annotations

import itertools
import time
from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient

from orbital_edge.api.app import create_app
from orbital_edge.delivery import signing
from orbital_edge.delivery.clock import ManualClock, SystemClock, iso
from orbital_edge.delivery.config import BreakerConfig, DeliveryConfig, DispatcherConfig, Endpoint, RetryPolicy
from orbital_edge.delivery.dispatcher import BackgroundDispatcher
from orbital_edge.delivery.local_server import LocalServer
from orbital_edge.delivery.metrics import delivery_metrics
from orbital_edge.delivery.mock_receiver import MockReceiver
from orbital_edge.delivery.service import DeliveryService
from orbital_edge.delivery.store import DeliveryStore
from orbital_edge.events.model import LifecycleState as S
from orbital_edge.policies.priority_rules import load_priority_policy

from conftest import POC_ROOT, make_detection

POLICY = load_priority_policy(POC_ROOT / "policies" / "wildfire_priority_v0.1.0.json")
DASH, DUTY = "workflow:operations-dashboard", "workflow:duty-officer-alerts"
BREAKER = BreakerConfig(enabled=True, failure_threshold=2, open_seconds=30, factor=2, max_open_seconds=60)
RETRY = RetryPolicy(max_attempts=3, base_backoff_s=1.0, max_backoff_s=1.0, jitter_ratio=0)
# Start the manual clock at the real time: the mock receiver checks the signature timestamp
# against its own clock (signature_tolerance_s); tests advance by seconds only.
T0 = datetime.now(timezone.utc).replace(microsecond=0)
_n = itertools.count()


@pytest.fixture(scope="module")
def receiver():
    rx = MockReceiver({}, {})
    with LocalServer(rx.app()) as srv:
        yield rx, srv


def endpoints(receiver, behaviors: dict[str, str]) -> list[Endpoint]:
    rx, srv = receiver
    eps = []
    for recipient, behavior in behaviors.items():
        name = f"b{next(_n)}"
        rx.secrets[name], rx.behaviors[name] = signing.new_secret(), behavior
        eps.append(Endpoint(recipient=recipient, url=srv.url(f"/hooks/{name}"), secret=rx.secrets[name]))
    return eps


def service(eps, *, breaker=BREAKER, store=None, clock=None, retry=RETRY, dispatcher=None) -> DeliveryService:
    cfg = DeliveryConfig(endpoints=eps, retry=retry, breaker=breaker,
                         dispatcher=dispatcher or DispatcherConfig())
    return DeliveryService(store or DeliveryStore(), cfg, POLICY, clock=clock or ManualClock(T0))


def standard(key):
    return make_detection(key=key, conf="high", frp=5.0)  # level 3 -> dashboard only


def critical(key):
    return make_detection(key=key, conf="high", lon=12.5, lat=41.5)  # level 1 -> duty officer + dashboard


def only(svc) -> dict:
    (d,) = svc.store.list_deliveries()
    return d


def actions(svc) -> list[str]:
    return [e["action"] for e in svc.store.audit_entries()]


def open_dash(svc, clock, key="a") -> str:
    """Two transient failures on DASH -> breaker open. Returns the delivery id."""
    ev = svc.ingest(standard(key)).event
    svc.dispatch_due()                       # attempt 1: 503
    clock.advance(1.0)
    svc.dispatch_due()                       # attempt 2: 503 -> threshold
    (d,) = svc.store.deliveries_for(ev.event_id)
    assert svc.endpoint_health(d["url"]).state == "open"
    return d["delivery_id"]


def test_threshold_opens_and_due_rows_are_deferred_without_attempts(receiver):
    clock = ManualClock(T0)
    svc = service(endpoints(receiver, {DASH: "always:503"}), clock=clock)
    did = open_dash(svc, clock)
    ev_before = svc.store.get_event(only(svc)["event_id"])
    h = svc.endpoint_health(only(svc)["url"])
    assert h.consecutive_failures == 2 and h.open_seconds == 30 and h.next_probe_at > clock.now()
    clock.advance(1.0)                                       # retry is due, breaker still open
    summary = svc.dispatch_due()
    d = svc.store.get_delivery(did)
    assert summary["attempted"] == 0 and summary["breaker_deferred"] == 1
    assert d["attempts"] == 2 and d["status"] == "pending" and len(svc.store.attempts_for(did)) == 2
    assert d["next_attempt_at"] == iso(h.next_probe_at)    # deferred to the probe time, not a retry slot
    assert svc.store.get_event(d["event_id"]).lifecycle == ev_before.lifecycle  # Event Object untouched
    assert actions(svc).count("breaker_opened") == 1 and actions(svc).count("breaker_deferred") == 1
    assert delivery_metrics(svc.store)["overall"]["breaker_deferrals"] == 1
    assert svc.dispatch_due()["attempted"] == 0              # not due again before the probe time
    assert svc.store.verify_audit()["valid"]


def test_deferral_keeps_the_retry_budget_and_probe_success_closes(receiver):
    clock = ManualClock(T0)
    svc = service(endpoints(receiver, {DASH: "fail:2:503"}), clock=clock)   # max_attempts = 3
    did = open_dash(svc, clock, "budget")
    second = svc.ingest(standard("budget-2")).event          # due now, endpoint open -> deferred
    assert svc.dispatch_due()["breaker_deferred"] == 1
    for _ in range(5):                                       # repeated deferrals consume nothing
        clock.advance(1.0)
        svc.dispatch_due()
    assert svc.store.get_delivery(did)["attempts"] == 2
    clock.advance(30)
    summary = svc.dispatch_due()                             # probe (3rd request -> 200), then closed
    assert summary["delivered"] == 2 and summary.get("breaker_deferred", 0) == 0
    assert svc.store.get_delivery(did)["attempts"] == 3      # the 3rd and last allowed attempt succeeded
    h = svc.endpoint_health(svc.store.get_delivery(did)["url"])
    assert h.state == "closed" and h.consecutive_failures == 0
    for eid in (svc.store.get_delivery(did)["event_id"], second.event_id):
        assert svc.store.get_event(eid).lifecycle.state is S.WORKFLOW_ENTERED
    acts = actions(svc)
    assert acts.index("breaker_opened") < acts.index("breaker_half_open") < acts.index("breaker_closed")
    assert svc.store.verify_audit()["valid"]


def test_half_open_allows_exactly_one_probe_and_a_failed_probe_reopens_with_capped_backoff(receiver):
    clock = ManualClock(T0)
    svc = service(endpoints(receiver, {DASH: "always:503"}), clock=clock,
                  retry=RetryPolicy(max_attempts=20, base_backoff_s=1.0, max_backoff_s=1.0, jitter_ratio=0))
    open_dash(svc, clock, "p0")
    for k in ("p1", "p2"):
        svc.ingest(standard(k))
    svc.dispatch_due()                                       # p1, p2 deferred
    url = svc.store.list_deliveries()[0]["url"]
    for cooldown in (60, 60):                                # 30 x 2 = 60, then capped at 60
        clock.advance(svc.endpoint_health(url).open_seconds)
        before = sum(len(svc.store.attempts_for(d["delivery_id"])) for d in svc.store.list_deliveries())
        summary = svc.dispatch_due()
        after = sum(len(svc.store.attempts_for(d["delivery_id"])) for d in svc.store.list_deliveries())
        assert summary["attempted"] == 1 and after - before == 1 and summary["breaker_deferred"] == 2
        h = svc.endpoint_health(url)
        assert h.state == "open" and h.open_seconds == cooldown
        assert {d["next_attempt_at"] for d in svc.store.list_deliveries()} >= {iso(h.next_probe_at)}
    assert actions(svc).count("breaker_half_open") == 2 and actions(svc).count("breaker_opened") == 3


def test_open_endpoint_does_not_block_another_endpoint(receiver):
    clock = ManualClock(T0)
    svc = service(endpoints(receiver, {DASH: "always:503", DUTY: "ok"}), clock=clock)
    open_dash(svc, clock, "iso-a")
    ev = svc.ingest(critical("iso-crit")).event              # routed to DUTY and DASH
    summary = svc.dispatch_due()
    by = {d["recipient"]: d for d in svc.store.deliveries_for(ev.event_id)}
    assert by[DUTY]["status"] == "delivered" and by[DUTY]["attempts"] == 1
    assert by[DASH]["status"] == "pending" and by[DASH]["attempts"] == 0
    assert summary["delivered"] == 1 and summary["breaker_deferred"] >= 1
    assert svc.endpoint_health(by[DUTY]["url"]).state == "closed"


def test_open_state_survives_restart(receiver, tmp_path):
    path = str(tmp_path / "cb.sqlite")
    clock = ManualClock(T0)
    eps = endpoints(receiver, {DASH: "always:503"})
    svc = service(eps, store=DeliveryStore(path), clock=clock)
    did = open_dash(svc, clock, "restart")
    svc.store.conn.close()
    clock.advance(1.0)
    again = service(eps, store=DeliveryStore(path), clock=clock)       # new process, same file
    assert again.endpoint_health(again.store.get_delivery(did)["url"]).state == "open"
    summary = again.dispatch_due()
    assert summary["attempted"] == 0 and summary["breaker_deferred"] == 1
    assert again.store.get_delivery(did)["attempts"] == 2
    assert again.store.verify_audit()["valid"]


def test_disabled_breaker_keeps_phase6_behaviour(receiver):
    clock = ManualClock(T0)
    svc = service(endpoints(receiver, {DASH: "always:503"}), clock=clock, breaker=BreakerConfig())
    svc.ingest(standard("off"))
    summaries = []
    for _ in range(3):
        summaries.append(svc.dispatch_due())
        clock.advance(1.0)
    d = only(svc)
    assert d["status"] == "failed" and d["attempts"] == 3   # every due retry attempted; budget exhausted
    assert all("breaker_deferred" not in s for s in summaries)
    assert svc.store.get_endpoint_health(d["url"]) is None  # nothing persisted when disabled
    assert not any(a.startswith("breaker_") for a in actions(svc))
    assert delivery_metrics(svc.store)["overall"]["breaker_deferrals"] == 0


def test_endpoints_api_and_health_show_breaker_state_without_secrets(receiver, tmp_path):
    clock = ManualClock(T0)
    eps = endpoints(receiver, {DASH: "always:503", DUTY: "ok"})
    cfg = DeliveryConfig(endpoints=eps, retry=RETRY, breaker=BREAKER)
    app = create_app(delivery_config=cfg, store_path=str(tmp_path / "api.sqlite"), clock=clock)
    with TestClient(app) as client:
        client.post("/v0/events", json=standard("api-a").model_dump(mode="json"))
        client.post("/v0/delivery/dispatch")
        clock.advance(1.0)
        client.post("/v0/delivery/dispatch")
        r = client.get("/v0/delivery/endpoints")
        assert r.status_code == 200
        body = r.json()
        states = {i["recipient"]: i["state"] for i in body["items"]}
        assert body["breaker_enabled"] is True and states == {DASH: "open", DUTY: "closed"}
        assert all(e.secret not in r.text for e in eps) and "whsec_" not in r.text and "secret" not in r.text
        h = client.get("/health").json()["breaker"]
        assert h == {"enabled": True, "endpoints": 2, "open": 1, "half_open": 0}
    off = TestClient(create_app()).get("/health").json()["breaker"]
    assert off == {"enabled": False, "endpoints": 0, "open": 0, "half_open": 0}


def test_background_dispatcher_with_open_breaker_does_not_busy_loop(receiver):
    eps = endpoints(receiver, {DASH: "always:503"})
    svc = service(eps, clock=SystemClock(), breaker=BreakerConfig(enabled=True, failure_threshold=1, open_seconds=30),
                  dispatcher=DispatcherConfig(enabled=True, poll_interval_s=0.2))
    d = BackgroundDispatcher(svc)
    d.start()
    try:
        svc.ingest(standard("bg"))
        end = time.monotonic() + 60
        while time.monotonic() < end and svc.endpoint_health(eps[0].url).state != "open":
            time.sleep(0.05)
        assert svc.endpoint_health(eps[0].url).state == "open", svc.store.list_deliveries()
        attempted, rounds = d.snapshot()["attempted"], d.snapshot()["rounds"]
        time.sleep(1.0)
        snap = d.snapshot()
        assert snap["attempted"] == attempted                 # nothing attempted while open
        assert snap["rounds"] - rounds <= 1.0 / 0.2 + 3       # polling cadence only, no spin
        assert snap["errors"] == 0
    finally:
        assert d.stop(timeout_s=10.0)
