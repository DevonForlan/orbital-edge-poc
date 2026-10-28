"""SQLite persistence for the delivery service (standard library only).

Tables: events, deliveries (outbox), delivery_attempts, acknowledgments, audit_log,
endpoint_health (circuit breaker state, Issue #3; additive).
The audit log is append-only and hash-chained: each entry stores the hash of the
previous entry, so any later edit or deletion is detected by ``verify_audit()``.
Use path ":memory:" for tests and the default API; a file path for persistence.
Threading: one connection is shared by the API threads and the background dispatcher, so
every statement - reads included - runs under ``self.lock`` (Issue #37: unlocked reads
interleaving with writes on the same connection returned wrong rows or raised).
"""

from __future__ import annotations

import json
import sqlite3
import threading
from typing import Any

from orbital_edge.events.canonical import canonical_json, sha256_hex
from orbital_edge.events.model import EventObject

GENESIS = "0" * 64

SCHEMA = """
CREATE TABLE IF NOT EXISTS events (
    event_id TEXT PRIMARY KEY,
    priority_level INTEGER NOT NULL,
    deadline TEXT NOT NULL,
    state TEXT NOT NULL,
    body TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS deliveries (
    delivery_id TEXT PRIMARY KEY,
    event_id TEXT NOT NULL REFERENCES events(event_id),
    recipient TEXT NOT NULL,
    url TEXT,
    priority_level INTEGER NOT NULL,
    deadline TEXT NOT NULL,
    status TEXT NOT NULL,           -- pending | in_flight | delivered | failed | dead_letter
    attempts INTEGER NOT NULL DEFAULT 0,
    next_attempt_at TEXT,
    payload TEXT,                   -- exact JSON bytes sent on every attempt (stable for idempotency)
    payload_sha256 TEXT,
    receipt_id TEXT,
    last_error TEXT,
    created_at TEXT NOT NULL,
    delivered_at TEXT,
    UNIQUE (event_id, recipient)
);
CREATE TABLE IF NOT EXISTS delivery_attempts (
    delivery_id TEXT NOT NULL REFERENCES deliveries(delivery_id),
    attempt_no INTEGER NOT NULL,
    started_at TEXT NOT NULL,
    finished_at TEXT NOT NULL,
    http_status INTEGER,
    outcome TEXT NOT NULL,          -- success | retryable_http | permanent_http | gone | timeout | connection_error
    error TEXT,
    duration_ms INTEGER NOT NULL,
    PRIMARY KEY (delivery_id, attempt_no)
);
CREATE TABLE IF NOT EXISTS acknowledgments (
    ack_id TEXT PRIMARY KEY,
    event_id TEXT NOT NULL REFERENCES events(event_id),
    recipient TEXT NOT NULL,
    acknowledged_at TEXT NOT NULL,
    note TEXT
);
CREATE TABLE IF NOT EXISTS audit_log (
    seq INTEGER PRIMARY KEY,
    at TEXT NOT NULL,
    event_id TEXT,
    delivery_id TEXT,
    actor TEXT NOT NULL,
    action TEXT NOT NULL,
    detail TEXT NOT NULL,
    prev_hash TEXT NOT NULL,
    entry_hash TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS endpoint_health (
    endpoint_key TEXT PRIMARY KEY,
    state TEXT NOT NULL CHECK (state IN ('closed', 'open', 'half_open')),
    consecutive_failures INTEGER NOT NULL DEFAULT 0,
    opened_at TEXT,
    next_probe_at TEXT,
    open_seconds REAL,
    last_error TEXT,
    updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS delivery_redrives (
    redrive_id TEXT PRIMARY KEY,    -- idempotency key (client-supplied or derived)
    delivery_id TEXT NOT NULL REFERENCES deliveries(delivery_id),
    requested_at TEXT NOT NULL,
    actor TEXT NOT NULL,
    reason TEXT NOT NULL,
    prior_status TEXT NOT NULL,     -- failed | dead_letter
    prior_attempts INTEGER NOT NULL,
    result TEXT,                    -- null until the redriven delivery settles: delivered | failed | dead_letter
    completed_at TEXT
);
CREATE INDEX IF NOT EXISTS ix_redrives_delivery ON delivery_redrives(delivery_id);
CREATE INDEX IF NOT EXISTS ix_deliveries_due ON deliveries(status, next_attempt_at);
CREATE INDEX IF NOT EXISTS ix_audit_event ON audit_log(event_id);
"""


class DuplicateEvent(Exception):
    pass


class DeliveryStore:
    def __init__(self, path: str = ":memory:") -> None:
        self.path = path
        self.lock = threading.RLock()
        self.conn = sqlite3.connect(path, check_same_thread=False, isolation_level=None)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA foreign_keys = ON")
        self.conn.executescript(SCHEMA)

    def _one(self, sql: str, args: Any = ()) -> sqlite3.Row | None:
        """Run one read statement and fetch its first row while holding the lock."""
        with self.lock:
            return self.conn.execute(sql, args).fetchone()

    def _all(self, sql: str, args: Any = ()) -> list[sqlite3.Row]:
        """Run one read statement and fetch all rows while holding the lock."""
        with self.lock:
            return self.conn.execute(sql, args).fetchall()

    # ---------------------------------------------------------------- events

    def insert_event(self, ev: EventObject) -> None:
        with self.lock:
            try:
                self.conn.execute("INSERT INTO events VALUES (?,?,?,?,?)", self._event_row(ev))
            except sqlite3.IntegrityError as exc:
                raise DuplicateEvent(ev.event_id) from exc

    def update_event(self, ev: EventObject) -> None:
        with self.lock:
            eid, lvl, dl, state, body = self._event_row(ev)
            self.conn.execute("UPDATE events SET state=?, body=? WHERE event_id=?", (state, body, eid))

    @staticmethod
    def _event_row(ev: EventObject) -> tuple:
        return (ev.event_id, ev.derived.priority.level, ev.derived.sla.deadline.at.isoformat(),
                ev.lifecycle.state.value, json.dumps(ev.model_dump(mode="json"), ensure_ascii=False))

    def get_event(self, event_id: str) -> EventObject | None:
        row = self._one("SELECT body FROM events WHERE event_id=?", (event_id,))
        return None if row is None else EventObject.model_validate(json.loads(row["body"]))

    def list_events(self, priority_level: int | None, state: str | None, limit: int) -> tuple[int, list[EventObject]]:
        where, args = [], []
        if priority_level is not None:
            where.append("priority_level=?")
            args.append(priority_level)
        if state is not None:
            where.append("state=?")
            args.append(state)
        clause = (" WHERE " + " AND ".join(where)) if where else ""
        with self.lock:  # count and page from the same state
            n = self._one(f"SELECT COUNT(*) FROM events{clause}", args)[0]
            rows = self._all(f"SELECT body FROM events{clause} ORDER BY priority_level, deadline, event_id LIMIT ?",
                             [*args, limit])
        return n, [EventObject.model_validate(json.loads(r["body"])) for r in rows]

    # ------------------------------------------------------------ deliveries

    def insert_delivery(self, **row: Any) -> bool:
        """INSERT OR IGNORE keyed by delivery_id / (event_id, recipient). Returns True if created."""
        cols = ", ".join(row)
        qs = ", ".join("?" for _ in row)
        with self.lock:
            cur = self.conn.execute(f"INSERT OR IGNORE INTO deliveries ({cols}) VALUES ({qs})", list(row.values()))
            return cur.rowcount == 1

    def update_delivery(self, delivery_id: str, **fields: Any) -> None:
        sets = ", ".join(f"{k}=?" for k in fields)
        with self.lock:
            self.conn.execute(f"UPDATE deliveries SET {sets} WHERE delivery_id=?", [*fields.values(), delivery_id])

    def get_delivery(self, delivery_id: str) -> dict | None:
        row = self._one("SELECT * FROM deliveries WHERE delivery_id=?", (delivery_id,))
        return None if row is None else dict(row)

    def deliveries_for(self, event_id: str) -> list[dict]:
        return [dict(r) for r in self._all("SELECT * FROM deliveries WHERE event_id=? ORDER BY recipient",
                                           (event_id,))]

    def list_deliveries(self, status: str | None = None) -> list[dict]:
        if status:
            rows = self._all("SELECT * FROM deliveries WHERE status=? ORDER BY created_at, delivery_id", (status,))
        else:
            rows = self._all("SELECT * FROM deliveries ORDER BY created_at, delivery_id")
        return [dict(r) for r in rows]

    def due_deliveries(self, now_iso: str, limit: int) -> list[dict]:
        """Due pending deliveries in priority order: level, SLA deadline, creation, id."""
        return [dict(r) for r in self._all(
            "SELECT * FROM deliveries WHERE status='pending' AND next_attempt_at <= ? "
            "ORDER BY priority_level, deadline, created_at, delivery_id LIMIT ?", (now_iso, limit))]

    def recover_in_flight(self, now_iso: str) -> list[str]:
        """Return deliveries left 'in_flight' (e.g. by a crash mid-attempt) to 'pending', due now.
        The receiver de-duplicates by webhook-id, so a resend of an attempt that had in fact
        been accepted does not create a second workflow item."""
        with self.lock:
            ids = [r[0] for r in self.conn.execute(
                "SELECT delivery_id FROM deliveries WHERE status='in_flight' ORDER BY delivery_id").fetchall()]
            if ids:
                self.conn.execute("UPDATE deliveries SET status='pending', next_attempt_at=? WHERE status='in_flight'",
                                  (now_iso,))
            return ids

    def next_due_at(self) -> str | None:
        row = self._one("SELECT MIN(next_attempt_at) FROM deliveries WHERE status='pending'")
        return row[0]

    def insert_attempt(self, **row: Any) -> None:
        cols = ", ".join(row)
        with self.lock:
            self.conn.execute(f"INSERT INTO delivery_attempts ({cols}) VALUES ({', '.join('?' for _ in row)})",
                              list(row.values()))

    def attempts_for(self, delivery_id: str) -> list[dict]:
        return [dict(r) for r in self._all(
            "SELECT * FROM delivery_attempts WHERE delivery_id=? ORDER BY attempt_no", (delivery_id,))]

    # ------------------------------------------------------- endpoint health

    def get_endpoint_health(self, endpoint_key: str) -> dict | None:
        row = self._one("SELECT * FROM endpoint_health WHERE endpoint_key=?", (endpoint_key,))
        return dict(row) if row else None

    def put_endpoint_health(self, **row: Any) -> None:
        cols = ", ".join(row)
        with self.lock:
            self.conn.execute(f"INSERT OR REPLACE INTO endpoint_health ({cols}) VALUES ({', '.join('?' for _ in row)})",
                              list(row.values()))

    # ------------------------------------------------------- acknowledgments

    def insert_ack(self, ack_id: str, event_id: str, recipient: str, at_iso: str, note: str | None) -> dict | None:
        """Returns None if newly inserted, else the existing row (idempotent replay)."""
        with self.lock:
            row = self.conn.execute("SELECT * FROM acknowledgments WHERE ack_id=?", (ack_id,)).fetchone()
            if row is not None:
                return dict(row)
            self.conn.execute("INSERT INTO acknowledgments VALUES (?,?,?,?,?)", (ack_id, event_id, recipient, at_iso, note))
            return None

    def acks_for(self, event_id: str) -> list[dict]:
        return [dict(r) for r in self._all(
            "SELECT * FROM acknowledgments WHERE event_id=? ORDER BY acknowledged_at, ack_id", (event_id,))]

    # --------------------------------------------------------------- redrives

    def insert_redrive(self, **row: Any) -> bool:
        cols = ", ".join(row)
        qs = ", ".join("?" for _ in row)
        with self.lock:
            cur = self.conn.execute(f"INSERT OR IGNORE INTO delivery_redrives ({cols}) VALUES ({qs})",
                                    list(row.values()))
            return cur.rowcount == 1

    def update_redrive(self, redrive_id: str, **fields: Any) -> None:
        sets = ", ".join(f"{k}=?" for k in fields)
        with self.lock:
            self.conn.execute(f"UPDATE delivery_redrives SET {sets} WHERE redrive_id=?",
                              [*fields.values(), redrive_id])

    def get_redrive(self, redrive_id: str) -> dict | None:
        row = self._one("SELECT * FROM delivery_redrives WHERE redrive_id=?", (redrive_id,))
        return None if row is None else dict(row)

    def redrives_for(self, delivery_id: str) -> list[dict]:
        return [dict(r) for r in self._all(
            "SELECT * FROM delivery_redrives WHERE delivery_id=? ORDER BY requested_at, rowid", (delivery_id,))]

    def redrive_counts(self) -> dict[str, int]:
        return {r[0]: r[1] for r in self._all(
            "SELECT delivery_id, COUNT(*) FROM delivery_redrives GROUP BY delivery_id")}

    # ------------------------------------------------------------- audit log

    def audit(self, at_iso: str, actor: str, action: str, *, event_id: str | None = None,
              delivery_id: str | None = None, detail: dict | None = None) -> dict:
        with self.lock:
            last = self.conn.execute("SELECT seq, entry_hash FROM audit_log ORDER BY seq DESC LIMIT 1").fetchone()
            seq = 1 if last is None else last["seq"] + 1
            prev = GENESIS if last is None else last["entry_hash"]
            entry = {"seq": seq, "at": at_iso, "event_id": event_id, "delivery_id": delivery_id, "actor": actor,
                     "action": action, "detail": detail or {}, "prev_hash": prev}
            entry["entry_hash"] = sha256_hex(canonical_json(entry))
            self.conn.execute("INSERT INTO audit_log VALUES (?,?,?,?,?,?,?,?,?)",
                              (seq, at_iso, event_id, delivery_id, actor, action, canonical_json(entry["detail"]),
                               prev, entry["entry_hash"]))
            return entry

    def audit_entries(self, event_id: str | None = None) -> list[dict]:
        q = "SELECT * FROM audit_log" + (" WHERE event_id=?" if event_id else "") + " ORDER BY seq"
        rows = self._all(q, (event_id,) if event_id else ())
        out = []
        for r in rows:
            d = dict(r)
            d["detail"] = json.loads(d["detail"])
            out.append(d)
        return out

    def verify_audit(self) -> dict:
        prev, n = GENESIS, 0
        for e in self.audit_entries():
            n += 1
            body = {k: e[k] for k in ("seq", "at", "event_id", "delivery_id", "actor", "action", "detail")}
            body["prev_hash"] = e["prev_hash"]
            if e["prev_hash"] != prev or sha256_hex(canonical_json(body)) != e["entry_hash"] or e["seq"] != n:
                return {"valid": False, "entries": n, "first_bad_seq": e["seq"]}
            prev = e["entry_hash"]
        return {"valid": True, "entries": n, "head_hash": prev}
