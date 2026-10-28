"""Issue #3 slice 3.1: circuit breaker state machine and endpoint_health persistence.

Pure state-machine tests (no network, no wall clock) plus SQLite round trips on a
temporary file. The breaker is not wired into dispatch in this slice.
"""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timedelta, timezone

import pytest
from pydantic import ValidationError

from orbital_edge.delivery import breaker as B
from orbital_edge.delivery.config import BreakerConfig, DeliveryConfig, load_delivery_config
from orbital_edge.delivery.store import DeliveryStore

from conftest import POC_ROOT

T0 = datetime(2026, 1, 1, tzinfo=timezone.utc)
URL = "http://127.0.0.1:8765/hooks/a"
CFG = BreakerConfig(enabled=True, failure_threshold=3, open_seconds=10, factor=2, max_open_seconds=25)


def at(s: float) -> datetime:
    return T0 + timedelta(seconds=s)


def fail(h, n=1, t=0.0, outcome="retryable_http"):
    for _ in range(n):
        h = B.record(h, CFG, outcome, at(t), "HTTP 503")
    return h


def opened(t=0.0):
    return fail(B.EndpointHealth(URL), CFG.failure_threshold, t)


@pytest.mark.parametrize("outcome", sorted(B.TRANSIENT))
def test_transient_failures_open_at_the_threshold(outcome):
    h = fail(B.EndpointHealth(URL), CFG.failure_threshold - 1, outcome=outcome)
    assert h.state == B.CLOSED and h.consecutive_failures == 2 and B.allow(h, CFG, at(0)).allowed
    h = fail(h, outcome=outcome)
    assert h.state == B.OPEN and h.opened_at == at(0) and h.next_probe_at == at(10) and h.open_seconds == 10


@pytest.mark.parametrize("outcome", ["permanent_http", "gone"])
def test_permanent_and_gone_are_not_counted_and_do_not_reset_open(outcome):
    h = fail(B.EndpointHealth(URL), 2)
    assert B.record(h, CFG, outcome, at(1)) == h
    o = opened()
    assert B.record(o, CFG, outcome, at(1)) == o


def test_open_defers_without_consuming_an_attempt():
    h = opened()
    d = B.allow(h, CFG, at(9.999))
    assert not d.allowed and d.defer_until == at(10) and d.health == h and not d.probe


def test_cooldown_gives_half_open_with_exactly_one_probe():
    d = B.allow(opened(), CFG, at(10))
    assert d.allowed and d.probe and d.health.state == B.HALF_OPEN
    second = B.allow(d.health, CFG, at(10))
    assert not second.allowed and second.defer_until == at(20)  # probe lease = current cool-down


def test_expired_probe_lease_allows_one_new_probe():
    probe = B.allow(opened(), CFG, at(10)).health
    d = B.allow(probe, CFG, at(20))
    assert d.allowed and d.probe and d.health.next_probe_at == at(30)


def test_probe_success_closes_and_resets():
    probe = B.allow(opened(), CFG, at(10)).health
    h = B.record(probe, CFG, "success", at(11))
    assert h == B.EndpointHealth(URL)
    # Cool-down is back to base: the next opening uses open_seconds again.
    assert fail(h, 3, t=12).next_probe_at == at(22)


def test_probe_failure_reopens_with_capped_backoff():
    h = opened()
    for cooldown in (20, 25, 25):  # 10 x 2, then capped at max_open_seconds
        t = (h.next_probe_at - T0).total_seconds()
        probe = B.allow(h, CFG, at(t)).health
        h = B.record(probe, CFG, "timeout", at(t))
        assert h.state == B.OPEN and h.open_seconds == cooldown and h.next_probe_at == at(t + cooldown)


@pytest.mark.parametrize("outcome", ["permanent_http", "gone"])
def test_non_counted_probe_outcome_releases_the_probe_slot(outcome):
    probe = B.allow(opened(), CFG, at(10)).health
    h = B.record(probe, CFG, outcome, at(11))
    assert h.state == B.HALF_OPEN and B.allow(h, CFG, at(11)).probe


def test_success_in_closed_resets_the_failure_count():
    h = B.record(fail(B.EndpointHealth(URL), 2), CFG, "success", at(1))
    assert h.consecutive_failures == 0 and fail(h, 2).state == B.CLOSED


def test_endpoints_are_independent():
    a, b = opened(), B.EndpointHealth("http://127.0.0.1:8765/hooks/b")
    assert not B.allow(a, CFG, at(1)).allowed and B.allow(b, CFG, at(1)).allowed


def test_disabled_breaker_never_defers_or_changes_state():
    off = BreakerConfig()
    assert off.enabled is False
    h = B.EndpointHealth(URL)
    for _ in range(50):
        h = B.record(h, off, "connection_error", at(0))
    assert h == B.EndpointHealth(URL) and B.allow(h, off, at(0)).allowed
    assert B.allow(opened(), off, at(0)).allowed  # even a stored open state is ignored when disabled


def test_unknown_outcome_is_rejected():
    with pytest.raises(ValueError, match="unknown attempt outcome"):
        B.record(B.EndpointHealth(URL), CFG, "teapot", at(0))


def test_state_survives_store_reopen(tmp_path):
    path = str(tmp_path / "delivery.sqlite")
    h = B.allow(fail(opened(), 1, t=1), CFG, at(10)).health
    s1 = DeliveryStore(path)
    s1.put_endpoint_health(**h.to_row(at(10)))
    s1.conn.close()
    s2 = DeliveryStore(path)
    row = s2.get_endpoint_health(URL)
    assert B.EndpointHealth.from_row(row) == h and row["updated_at"] == "2026-01-01T00:00:10.000000Z"
    assert s2.get_endpoint_health("http://127.0.0.1:1/none") is None
    s2.put_endpoint_health(**B.EndpointHealth(URL).to_row(at(11)))  # upsert, one row per endpoint
    assert s2.conn.execute("SELECT COUNT(*) FROM endpoint_health").fetchone()[0] == 1
    assert s2.verify_audit()["valid"]
    s2.conn.close()


def test_state_column_is_constrained(tmp_path):
    s = DeliveryStore(str(tmp_path / "d.sqlite"))
    with pytest.raises(sqlite3.IntegrityError):
        s.put_endpoint_health(**{**B.EndpointHealth(URL).to_row(at(0)), "state": "ajar"})
    s.conn.close()


def test_existing_database_without_the_table_opens_unchanged(tmp_path):
    """Additive migration: a Phase 6 database gains endpoint_health (and delivery_redrives), nothing else changes."""
    from orbital_edge.delivery import store as store_mod

    path = str(tmp_path / "old.sqlite")
    old_schema = store_mod.SCHEMA.split("CREATE TABLE IF NOT EXISTS endpoint_health")[0]
    conn = sqlite3.connect(path)
    conn.executescript(old_schema)
    conn.close()
    before_tables = {r[0] for r in sqlite3.connect(path).execute("SELECT name FROM sqlite_master WHERE type='table'")}
    assert "endpoint_health" not in before_tables and "deliveries" in before_tables
    s = DeliveryStore(path)
    tables = {r[0] for r in s.conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    assert tables == before_tables | {"endpoint_health", "delivery_redrives"}  # + additive 3.3 table
    s.conn.close()


def test_config_defaults_are_opt_in_and_existing_configs_validate():
    assert DeliveryConfig().breaker == BreakerConfig() and DeliveryConfig().breaker.enabled is False
    cfg = load_delivery_config(POC_ROOT / "delivery" / "endpoints.example.json")
    assert cfg.breaker.enabled is False
    raw = json.loads((POC_ROOT / "delivery" / "endpoints.example.json").read_text(encoding="utf-8"))
    assert "breaker" not in raw  # shipped config is unchanged and still validates
    with pytest.raises(ValidationError, match="max_open_seconds"):
        BreakerConfig(open_seconds=100, max_open_seconds=50)
    with pytest.raises(ValidationError):
        DeliveryConfig(breaker={"enabled": True, "unknown": 1})
