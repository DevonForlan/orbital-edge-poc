"""Injectable clocks: the system clock in operation, a manual clock in tests."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Protocol


class Clock(Protocol):
    def now(self) -> datetime: ...


class SystemClock:
    def now(self) -> datetime:
        return datetime.now(timezone.utc)


class ManualClock:
    """Deterministic clock for tests: time only moves when advance() is called."""

    def __init__(self, start: datetime) -> None:
        if start.tzinfo is None:
            raise ValueError("ManualClock needs an aware datetime")
        self._t = start

    def now(self) -> datetime:
        return self._t

    def advance(self, seconds: float) -> datetime:
        self._t = self._t + timedelta(seconds=seconds)
        return self._t


def iso(t: datetime) -> str:
    """Fixed-width UTC ISO format; lexicographic order equals time order."""
    return t.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def parse_iso(s: str) -> datetime:
    return datetime.strptime(s, "%Y-%m-%dT%H:%M:%S.%fZ").replace(tzinfo=timezone.utc)
