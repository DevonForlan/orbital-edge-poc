"""Phase 7 / Issue #2: Background Delivery Dispatcher (real loopback HTTP, bounded real-time waits)."""

from __future__ import annotations

import itertools
import time
from collections import Counter
from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient

from orbital_edge.api.app import create_app
from orbital_edge.delivery import signing
from orbital_edge.delivery.clock import ManualClock, iso
from orbital_edge.delivery.config import DeliveryConfig, DispatcherConfig, Endpoint, RetryPolicy
from orbital_edge.delivery.dispatcher import BackgroundDispatcher
from orbital_edge.delivery.local_server import LocalServer
from orbital_edge.delivery.metrics import delivery_metrics
from orbital_edge.delivery.mock_receiver import MockReceiver
from orbital_edge.delivery.service import DeliveryService
from orbital_edge.delivery.store import DeliveryStore
from orbital_edge.policies.priority_rules import load_priority_policy

from conftest import POC_ROOT, make_detection

POLICY = load_priority_policy(POC_ROOT / "policies" / "wildfire_priority_v0.1.0.json")
DASH, DUTY = "workflow:operations-dashboard", "workflow:duty-officer-alerts"
_n = itertools.count()


@pytest.fixture(scope="module")
def receiver():
    rx = MockReceiver({}, {})
    with LocalServer(rx.app()) as srv:
        yield rx, srv


def endpoints(receiver, behaviors: dict[str, str], timeout_s: float = 5.0) -> tuple[list[Endpoint], dict]:
    rx, srv = receiver
    eps, names = [], {}
    for recipient, behavior in behaviors.items():
        name = f"d{next(_n)}"
        rx.secrets[name], rx.behaviors[name] = signing.new_secret(), behavior
        names[recipient] = name
        eps.append(Endpoint(recipient=recipient, url=srv.url(f"/hooks/{name}"), secret=rx.secrets[name],
                            timeout_s=timeout_s))
    return eps, names


def service(eps, *, store=None, clock=None, poll=0.05, retry=None) -> DeliveryService:
    cfg = DeliveryConfig(endpoints=eps, retry=retry or RetryPolicy(base_backoff_s=0.1, max_backoff_s=1.0),
                         dispatcher=DispatcherConfig(enabled=True, poll_interval_s=poll))
    return DeliveryService(store or DeliveryStore(), cfg, POLICY, clock=clock)


def standard(key):
    return make_detection(key=key, conf="high", frp=5.0)  # level 3 -> dashboard only


# Budget for "eventually completes" waits. wait_until returns as soon as the condition holds,
# so a generous budget costs nothing on a healthy run but survives a loaded machine. Timing
# properties (wake-up latency, bounded shutdown, single backoff) are asserted separately.
EVENTUAL_S = 60.0


def wait_until(cond, timeout=EVENTUAL_S, step=0.02) -> bool:
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if cond():
            return True
        time.sleep(step)
    return cond()


def all_delivered(svc) -> bool:
    ds = svc.store.list_deliveries()
    return bool(ds) and all(d["status"] == "delivered" for d in ds)


def status_counts(svc) -> dict:
    return dict(Counter(d["status"] for d in svc.store.list_deliveries()))


# ---------------------------------------------------------------- configuration


def test_dispatcher_disabled_by_default_and_api_unchanged():
    assert DeliveryConfig().dispatcher.enabled is False
    h = TestClient(create_app()).get("/health").json()
    assert h["dispatcher"] == {"enabled": False, "running": False}


def test_sleep_until_next_due_is_capped_by_poll_interval(receiver):
    eps, _ = endpoints(receiver, {DASH: "ok"})
    clock = ManualClock(datetime(2026, 1, 1, tzinfo=timezone.utc))
    svc = service(eps, clock=clock, poll=1.0)
    d = BackgroundDispatcher(svc)
    assert d.seconds_until_next() == 1.0                          # nothing due -> poll interval
    svc.ingest(standard("sleep"))                                  # due now
    assert d.seconds_until_next() == 0.0
    did = svc.store.list_deliveries()[0]["delivery_id"]
    svc.store.update_delivery(did, next_attempt_at=iso(datetime(2026, 1, 1, 0, 0, 0, 200_000, tzinfo=timezone.utc)))
    assert d.seconds_until_next() == pytest.approx(0.2)
    svc.store.update_delivery(did, next_attempt_at=iso(datetime(2026, 1, 1, 0, 0, 5, tzinfo=timezone.utc)))
    assert d.seconds_until_next() == 1.0                          # capped


def test_should_stop_is_checked_between_deliveries(receiver):
    eps, _ = endpoints(receiver, {DASH: "ok"})
    svc = service(eps)
    for i in range(3):
        svc.ingest(standard(f"stop-{i}"))
    calls = iter([False, True, True])
    s = svc.dispatch_due(should_stop=lambda: next(calls))
    assert s["attempted"] == 1 and sum(d["status"] == "pending" for d in svc.store.list_deliveries()) == 2


# ---------------------------------------------------------------- background behaviour


def test_background_delivery_without_manual_dispatch(receiver):
    rx, _ = receiver
    eps, names = endpoints(receiver, {DASH: "ok"})
    svc = service(eps)
    d = BackgroundDispatcher(svc)
    d.start()
    try:
        for i in range(10):
            svc.ingest(standard(f"bg-{i}"))
        assert wait_until(lambda: all_delivered(svc)), status_counts(svc)
    finally:
        assert d.stop() is True
    assert d.snapshot()["stopped_cleanly"] is True and not d.is_running
    assert len(rx.inbox[names[DASH]]) == 10 and svc.store.verify_audit()["valid"]


def test_enqueue_wakes_the_dispatcher(receiver):
    eps, _ = endpoints(receiver, {DASH: "ok"})
    svc = service(eps, poll=30.0)                                   # polling alone would take 30 s
    d = BackgroundDispatcher(svc)
    d.start()
    try:
        time.sleep(0.2)                                             # dispatcher is now sleeping
        t0 = time.monotonic()
        svc.ingest(standard("wake"))
        assert wait_until(lambda: all_delivered(svc), timeout=5.0)
        assert time.monotonic() - t0 < 5.0
    finally:
        d.stop()


def test_retries_progress_in_background(receiver):
    eps, _ = endpoints(receiver, {DASH: "fail:2:503"})
    svc = service(eps)
    d = BackgroundDispatcher(svc)
    d.start()
    try:
        svc.ingest(standard("retry-bg"))
        assert wait_until(lambda: all_delivered(svc)), status_counts(svc)
    finally:
        d.stop()
    assert svc.store.list_deliveries()[0]["attempts"] == 3


def test_stop_and_restart_loses_nothing_and_duplicates_nothing(receiver, tmp_path):
    rx, _ = receiver
    path = str(tmp_path / "oe.sqlite")
    eps, names = endpoints(receiver, {DASH: "slow:0.05"})
    svc1 = service(eps, store=DeliveryStore(path))
    for i in range(20):
        svc1.ingest(standard(f"restart-{i}"))
    d1 = BackgroundDispatcher(svc1)
    d1.start()
    wait_until(lambda: sum(x["status"] == "delivered" for x in svc1.store.list_deliveries()) >= 3)
    assert d1.stop() is True
    partial = sum(x["status"] == "delivered" for x in svc1.store.list_deliveries())
    assert partial >= 3
    assert not [x for x in svc1.store.list_deliveries() if x["status"] == "in_flight"]   # no attempt cut off
    svc1.store.conn.close()

    svc2 = service(eps, store=DeliveryStore(path))
    d2 = BackgroundDispatcher(svc2)
    d2.start()
    try:
        assert wait_until(lambda: all_delivered(svc2)), status_counts(svc2)
    finally:
        d2.stop()
    ids = [x["webhook_id"] for x in rx.inbox[names[DASH]]]
    assert len(ids) == 20 and len(set(ids)) == 20                   # exactly once at the receiver
    assert svc2.store.verify_audit()["valid"]


def test_in_flight_rows_are_recovered_on_start(receiver, tmp_path):
    rx, _ = receiver
    path = str(tmp_path / "crash.sqlite")
    eps, names = endpoints(receiver, {DASH: "ok"})
    svc = service(eps, store=DeliveryStore(path))
    svc.ingest(standard("crash"))
    did = svc.store.list_deliveries()[0]["delivery_id"]
    svc.store.update_delivery(did, status="in_flight", attempts=1)  # simulate a crash mid-attempt
    d = BackgroundDispatcher(svc)
    d.start()
    try:
        assert wait_until(lambda: all_delivered(svc)), status_counts(svc)
    finally:
        d.stop()
    assert d.snapshot()["recovered_in_flight"] == 1
    assert "recovered_in_flight" in [e["action"] for e in svc.store.audit_entries()]
    assert len(rx.inbox[names[DASH]]) == 1


def test_shutdown_waits_for_in_flight_attempt_and_is_bounded(receiver):
    eps, _ = endpoints(receiver, {DASH: "slow:1.0"}, timeout_s=5.0)
    svc = service(eps)
    svc.ingest(standard("slow-stop"))
    d = BackgroundDispatcher(svc)
    d.start()
    assert wait_until(lambda: svc.store.list_deliveries()[0]["status"] == "in_flight")
    t0 = time.monotonic()
    assert d.stop(timeout_s=5.0) is True
    assert time.monotonic() - t0 < 5.0
    assert svc.store.list_deliveries()[0]["status"] == "delivered"  # the attempt completed, not cut off


# ---------------------------------------------------------------- metrics and API


def test_delivery_metrics_per_level(receiver):
    eps, _ = endpoints(receiver, {DASH: "fail:1:503", DUTY: "ok"})
    clock = ManualClock(datetime.now(timezone.utc).replace(microsecond=0))
    svc = service(eps, clock=clock)
    svc.ingest(standard("m-low"))                                   # level 3 -> DASH (first attempt fails)
    svc.ingest(make_detection(key="m-crit", conf="high", lon=12.5, lat=41.5))   # level 1 -> DUTY + DASH
    clock.advance(10)
    svc.dispatch_due()
    clock.advance(10)
    svc.dispatch_due()
    m = delivery_metrics(svc.store)
    assert m["overall"]["deliveries"] == 3 and m["overall"]["status"]["delivered"] == 3
    assert set(m["by_level"]) == {"1", "3"}
    assert m["overall"]["retries"] == 1 and m["overall"]["first_attempt_success_rate"] == pytest.approx(2 / 3)
    assert m["by_level"]["1"]["enqueue_to_delivered_s"]["p50"] in (10.0, 20.0)


def event_state(client, eid: str) -> str:
    """Lifecycle state via the API; a non-200 answer fails with its status and body (#37),
    instead of surfacing as a KeyError on the error document."""
    r = client.get(f"/v0/events/{eid}")
    assert r.status_code == 200, f"GET /v0/events/{eid} -> {r.status_code}: {r.text[:300]}"
    return r.json()["lifecycle"]["state"]


def test_api_lifespan_runs_dispatcher_and_exposes_metrics(receiver):
    eps, _ = endpoints(receiver, {DASH: "ok"})
    cfg = DeliveryConfig(endpoints=eps, dispatcher=DispatcherConfig(enabled=True, poll_interval_s=0.05))
    app = create_app(delivery_config=cfg)
    with TestClient(app) as client:
        assert client.get("/health").json()["dispatcher"]["running"] is True
        eid = client.post("/v0/events", json=standard("api-bg").model_dump(mode="json")).json()["event_id"]
        assert wait_until(lambda: event_state(client, eid) == "workflow_entered")
        m = client.get("/v0/delivery/metrics").json()
        assert m["schema_version"] == "delivery-metrics/1.0" and m["overall"]["status"]["delivered"] == 1
    assert app.state.dispatcher.is_running is False and app.state.dispatcher.snapshot()["stopped_cleanly"] is True


# ---------------------------------------------------------------- review follow-ups (PR #10)


def test_failing_enqueue_listener_does_not_fail_ingest(receiver):
    eps, _ = endpoints(receiver, {DASH: "ok"})
    svc = service(eps)
    calls = []
    svc.add_enqueue_listener(lambda: (_ for _ in ()).throw(RuntimeError("observer down")))
    svc.add_enqueue_listener(lambda: calls.append(1))              # later listeners still run
    svc.ingest(standard("listener-err"))                           # must not raise
    assert len(svc.store.list_deliveries()) == 1
    assert svc.listener_errors == 1 and "observer down" in svc.last_listener_error and calls == [1]


def test_round_error_backs_off_once_then_retries(receiver):
    eps, _ = endpoints(receiver, {DASH: "ok"})
    svc = service(eps, poll=0.2)
    d = BackgroundDispatcher(svc)
    original, failures = svc.dispatch_due, []

    def flaky(*a, **k):
        if not failures:
            failures.append(time.monotonic())
            raise RuntimeError("transient")
        return original(*a, **k)

    svc.dispatch_due = flaky
    svc.ingest(standard("flaky"))
    d.start()
    try:
        assert wait_until(lambda: all_delivered(svc)), status_counts(svc)
        delivered_after = time.monotonic() - failures[0]
    finally:
        d.stop()
    assert d.snapshot()["errors"] == 1 and "transient" in d.snapshot()["last_error"]
    assert delivered_after < 0.2 + 0.15                             # one backoff, not backoff + another sleep
