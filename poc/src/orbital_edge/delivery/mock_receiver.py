"""Local mock webhook receiver (stands in for an operational workflow system).

* Verifies Standard-Webhooks-style signatures (401 on failure).
* Idempotent: a repeated ``webhook-id`` that was already accepted returns the same
  receipt with ``duplicate: true`` and does not create a second workflow item.
* Scripted behaviours per endpoint for testing retries: ``ok``; ``fail:<n>:<status>``
  (first n requests answer <status>, then ok); ``always:<status>``; ``slow:<seconds>``;
  ``gone`` (410); ``retry_after:<n>:<seconds>`` (n x 429 with Retry-After).
* Exposes ``GET /_inbox/{name}`` and ``GET /_stats`` for inspection.
Runs on loopback only. It is a test double, not a model of any real system.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import threading
import time
import uuid

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from orbital_edge.delivery import signing


class MockReceiver:
    def __init__(self, secrets: dict[str, str], behaviors: dict[str, str] | None = None,
                 tolerance_s: int = 300, now_fn=time.time) -> None:
        self.secrets = secrets
        self.now_fn = now_fn  # injectable so tests can drive the sender with a manual clock
        self.behaviors = behaviors or {}
        self.tolerance_s = tolerance_s
        self.lock = threading.Lock()
        self.requests: dict[str, int] = {}  # per endpoint, all requests
        self.accepted: dict[str, dict[str, dict]] = {}  # endpoint -> webhook-id -> receipt
        self.inbox: dict[str, list[dict]] = {}
        self.request_log: list[dict] = []  # every correctly signed request: endpoint, webhook-id, body sha256
        self.stats = {"requests": 0, "accepted": 0, "duplicates": 0, "rejected_signature": 0, "scripted_errors": 0}

    def _scripted(self, name: str, n: int):
        b = self.behaviors.get(name, "ok")
        kind, *args = b.split(":")
        if kind == "fail" and n <= int(args[0]):
            return int(args[1]), {}
        if kind == "always":
            return int(args[0]), {}
        if kind == "gone":
            return 410, {}
        if kind == "retry_after" and n <= int(args[0]):
            return 429, {"retry-after": args[1]}
        return None, {}

    def _delay(self, name: str) -> float:
        kind, *args = self.behaviors.get(name, "ok").split(":")
        return float(args[0]) if kind == "slow" else 0.0

    def app(self) -> FastAPI:
        app = FastAPI(title="Orbital Edge mock webhook receiver (local test double)")

        @app.post("/hooks/{name}")
        async def hook(name: str, request: Request):
            body = await request.body()
            with self.lock:
                self.stats["requests"] += 1
                n = self.requests[name] = self.requests.get(name, 0) + 1
            secret = self.secrets.get(name)
            if secret is None:
                return JSONResponse({"error": "unknown endpoint"}, status_code=404)
            try:
                msg_id = signing.verify(secret, dict(request.headers), body, int(self.now_fn()), self.tolerance_s)
            except signing.SignatureError as exc:
                with self.lock:
                    self.stats["rejected_signature"] += 1
                return JSONResponse({"error": str(exc)}, status_code=401)
            with self.lock:
                self.request_log.append({"endpoint": name, "webhook_id": msg_id,
                                         "body_sha256": hashlib.sha256(body).hexdigest()})
                prior = self.accepted.get(name, {}).get(msg_id)
            if prior is not None:
                with self.lock:
                    self.stats["duplicates"] += 1
                return JSONResponse({**prior, "duplicate": True}, status_code=200)
            if self._delay(name):
                await asyncio.sleep(self._delay(name))
            status, extra_headers = self._scripted(name, n)
            if status is not None:
                with self.lock:
                    self.stats["scripted_errors"] += 1
                return JSONResponse({"error": f"scripted {status}"}, status_code=status, headers=extra_headers)
            ce = json.loads(body)
            receipt = {"receipt_id": str(uuid.uuid4()), "event_id": ce.get("id"), "webhook_id": msg_id,
                       "accepted": True}
            with self.lock:
                self.accepted.setdefault(name, {})[msg_id] = receipt
                self.inbox.setdefault(name, []).append({"webhook_id": msg_id, "event_id": ce.get("id"),
                                                        "type": ce.get("type"), "bytes": len(body)})
                self.stats["accepted"] += 1
            return JSONResponse({**receipt, "duplicate": False}, status_code=200)

        @app.get("/_inbox/{name}")
        def inbox(name: str):
            with self.lock:
                return {"name": name, "items": list(self.inbox.get(name, []))}

        @app.get("/_stats")
        def stats():
            with self.lock:
                return {**self.stats, "per_endpoint_requests": dict(self.requests)}

        return app
