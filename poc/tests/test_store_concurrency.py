"""Issue #37: one shared sqlite3 connection, one writer thread, several reader threads.

Before the fix, reads ran without ``DeliveryStore.lock`` and 7.6-8.8 % of them returned a
wrong result (``None`` -> HTTP 404, ``body`` ``None``, malformed rows) or raised
``InterfaceError`` / ``JSONDecodeError`` while a dispatcher-like writer used the same
connection. Every read now holds the existing RLock; these tests run that workload and
require zero wrong reads, for an in-memory and a file database.
"""

from __future__ import annotations

import collections
import threading
import time
from datetime import datetime, timezone

import pytest

from orbital_edge.delivery.store import DeliveryStore
from orbital_edge.events.factory import build_event
from orbital_edge.events.model import TimeBasis, Timestamp
from orbital_edge.policies.priority_rules import load_priority_policy

from conftest import POC_ROOT, make_detection

RUN_S = 2.0
T = "2026-01-01T00:00:00.000000Z"


def _event():
    policy = load_priority_policy(POC_ROOT / "policies" / "wildfire_priority_v0.1.0.json")
    ts = Timestamp(at=datetime(2026, 1, 1, tzinfo=timezone.utc), basis=TimeBasis.WALL_CLOCK)
    return build_event(make_detection(key="c37"), policy, ingestion_time=ts).event


def _hammer(store: DeliveryStore, readers: int = 3) -> tuple[collections.Counter, int, int]:
    ev = _event()
    store.insert_event(ev)
    store.insert_delivery(delivery_id="d-37", event_id=ev.event_id, recipient="workflow:test",
                          url="http://127.0.0.1:9/hooks/x", priority_level=1, deadline=T, status="pending",
                          attempts=0, next_attempt_at=T, payload="{}", payload_sha256="0" * 64, created_at=T)
    stop = time.monotonic() + RUN_S
    errors: collections.Counter = collections.Counter()
    counts = {"reads": 0, "writes": 0}

    def writer():
        n = 0
        while time.monotonic() < stop:
            n += 1
            store.update_event(ev)
            store.update_delivery("d-37", attempts=n % 5, next_attempt_at=T)
            store.insert_attempt(delivery_id="d-37", attempt_no=n, started_at=T, finished_at=T, http_status=503,
                                 outcome="retryable_http", error="HTTP 503", duration_ms=1)
            store.audit(T, "test", "attempt", event_id=ev.event_id, delivery_id="d-37", detail={"n": n})
            counts["writes"] += 1

    def reader():
        while time.monotonic() < stop:
            try:
                got = store.get_event(ev.event_id)
                if got is None or got.event_id != ev.event_id:
                    errors["get_event wrong result"] += 1
                d = store.get_delivery("d-37")
                if d is None or d["delivery_id"] != "d-37":
                    errors["get_delivery wrong result"] += 1
                if [x["delivery_id"] for x in store.deliveries_for(ev.event_id)] != ["d-37"]:
                    errors["deliveries_for wrong result"] += 1
                if store.next_due_at() != T:
                    errors["next_due_at wrong result"] += 1
                n, evs = store.list_events(None, None, 10)
                if n != 1 or [e.event_id for e in evs] != [ev.event_id]:
                    errors["list_events wrong result"] += 1
                store.attempts_for("d-37")
                store.audit_entries(ev.event_id)
            except Exception as exc:  # noqa: BLE001 - any exception is a wrong read here
                errors[type(exc).__name__] += 1
            counts["reads"] += 1

    threads = [threading.Thread(target=writer)] + [threading.Thread(target=reader) for _ in range(readers)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    return errors, counts["reads"], counts["writes"]


@pytest.mark.parametrize("where", ["memory", "file"])
def test_concurrent_reads_and_writes_on_one_connection_are_consistent(where, tmp_path):
    store = DeliveryStore(":memory:" if where == "memory" else str(tmp_path / "c37.sqlite"))
    errors, reads, writes = _hammer(store)
    assert reads > 0 and writes > 0
    assert not errors, f"{sum(errors.values())} wrong reads of {reads} ({writes} write rounds): {dict(errors)}"
    assert store.verify_audit()["valid"] is True
    store.conn.close()


def test_reads_wait_for_the_lock():
    """A read blocks while another thread holds the store lock (the fix, observed directly)."""
    store = DeliveryStore()
    done = threading.Event()
    with store.lock:
        t = threading.Thread(target=lambda: (store.next_due_at(), done.set()))
        t.start()
        assert not done.wait(0.2)
    assert done.wait(5.0)
    t.join()
