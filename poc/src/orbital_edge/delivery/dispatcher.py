"""Background delivery dispatcher (Phase 7, Issue #2, design/09 §9).

One thread per service. Each round calls ``DeliveryService.dispatch_due`` (single
dispatcher, priority order), then sleeps until the next delivery is due — capped by
``poll_interval_s`` — or until a new delivery is enqueued (wake-up). Stopping never
interrupts an attempt: the stop flag is checked between deliveries and between rounds,
and ``stop()`` waits up to ``shutdown_timeout_s`` for the current attempt to finish.
On start, deliveries left ``in_flight`` by an interrupted process are made due again.
"""

from __future__ import annotations

import threading
import time
from dataclasses import dataclass, field

from orbital_edge.delivery.clock import iso, parse_iso
from orbital_edge.delivery.config import DispatcherConfig
from orbital_edge.delivery.service import DeliveryService


@dataclass
class DispatcherState:
    running: bool = False
    rounds: int = 0
    attempted: int = 0
    delivered: int = 0
    retry_scheduled: int = 0
    failed: int = 0
    dead_letter: int = 0
    recovered_in_flight: int = 0
    last_round_at: str | None = None
    last_error: str | None = None
    errors: int = 0
    stopped_cleanly: bool | None = None
    history: list = field(default_factory=list)  # last few round summaries (diagnostics)


class BackgroundDispatcher:
    def __init__(self, service: DeliveryService, config: DispatcherConfig | None = None) -> None:
        self.service = service
        self.config = config or service.config.dispatcher
        self.state = DispatcherState()
        self._stop = threading.Event()
        self._wake = threading.Event()
        self._thread: threading.Thread | None = None
        self._lock = threading.Lock()

    # ----------------------------------------------------------- lifecycle

    def start(self) -> None:
        with self._lock:
            if self._thread is not None and self._thread.is_alive():
                return
            self._stop.clear()
            self.state.recovered_in_flight += len(self.service.recover())
            self.service.add_enqueue_listener(self.wake)
            self._thread = threading.Thread(target=self._run, name="oe-delivery-dispatcher", daemon=True)
            self.state.running = True
            self.state.stopped_cleanly = None
            self._thread.start()

    def stop(self, timeout_s: float | None = None) -> bool:
        """Request stop, wait for the current attempt to finish. Returns True if the
        thread ended within the timeout."""
        with self._lock:
            thread = self._thread
            self._stop.set()
            self._wake.set()
            self.service.remove_enqueue_listener(self.wake)
        if thread is None:
            return True
        thread.join(timeout_s if timeout_s is not None else self.config.shutdown_timeout_s)
        ended = not thread.is_alive()
        self.state.running = not ended
        self.state.stopped_cleanly = ended
        return ended

    def wake(self) -> None:
        self._wake.set()

    @property
    def is_running(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def snapshot(self) -> dict:
        s = self.state
        return {"enabled": self.config.enabled, "running": self.is_running, "rounds": s.rounds,
                "attempted": s.attempted, "delivered": s.delivered, "retry_scheduled": s.retry_scheduled,
                "failed": s.failed, "dead_letter": s.dead_letter, "recovered_in_flight": s.recovered_in_flight,
                "errors": s.errors, "last_error": s.last_error, "last_round_at": s.last_round_at,
                "stopped_cleanly": s.stopped_cleanly, "poll_interval_s": self.config.poll_interval_s}

    # ---------------------------------------------------------------- loop

    def seconds_until_next(self) -> float:
        """Sleep before the next round: time until the next due delivery, capped by the poll interval."""
        nxt = self.service.store.next_due_at()
        cap = self.config.poll_interval_s
        if nxt is None:
            return cap
        wait = (parse_iso(nxt) - self.service.clock.now()).total_seconds()
        return min(cap, max(0.0, wait))

    def run_round(self) -> dict:
        summary = self.service.dispatch_due(self.config.batch_limit, should_stop=self._stop.is_set)
        s = self.state
        s.rounds += 1
        for k in ("attempted", "delivered", "retry_scheduled", "failed", "dead_letter"):
            setattr(s, k, getattr(s, k) + summary[k])
        s.last_round_at = iso(self.service.clock.now())
        if summary["attempted"]:
            s.history = (s.history + [{"at": s.last_round_at, **summary}])[-20:]
        return summary

    def _run(self) -> None:
        try:
            while not self._stop.is_set():
                try:
                    self.run_round()
                except Exception as exc:  # keep the dispatcher alive; record and back off
                    self.state.errors += 1
                    self.state.last_error = f"{type(exc).__name__}: {exc}"
                    self._wake.wait(self.config.poll_interval_s)  # back off once, then retry the round
                    self._wake.clear()
                    continue
                if self._stop.is_set():
                    break
                self._wake.wait(self.seconds_until_next())
                self._wake.clear()
        finally:
            self.state.running = False


def run_for(service: DeliveryService, seconds: float, config: DispatcherConfig | None = None) -> dict:
    """Run a background dispatcher for a fixed wall-clock duration (CLI helper)."""
    d = BackgroundDispatcher(service, config)
    d.start()
    try:
        time.sleep(seconds)
    finally:
        d.stop()
    return d.snapshot()
