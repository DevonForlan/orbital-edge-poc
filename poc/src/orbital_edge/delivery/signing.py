"""Webhook signing following the Standard Webhooks v1 scheme (research source D-26 / E-23).

Headers: ``webhook-id``, ``webhook-timestamp`` (unix seconds), ``webhook-signature``
(``v1,<base64 HMAC-SHA256>``) over ``f"{id}.{timestamp}.{body}"`` with a ``whsec_``
base64 secret. Implemented with the standard library only; interoperability with
other Standard Webhooks libraries has not been tested, so no conformance is claimed.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import os

PREFIX = "whsec_"


class SignatureError(ValueError):
    pass


def new_secret() -> str:
    """Random secret for LOCAL testing only. Never commit secrets to the repository."""
    return PREFIX + base64.b64encode(os.urandom(24)).decode("ascii")


def _key(secret: str) -> bytes:
    if not secret.startswith(PREFIX):
        raise SignatureError("secret must start with 'whsec_'")
    return base64.b64decode(secret[len(PREFIX):])


def sign(secret: str, msg_id: str, timestamp: int, body: bytes) -> str:
    mac = hmac.new(_key(secret), f"{msg_id}.{timestamp}.".encode() + body, hashlib.sha256).digest()
    return "v1," + base64.b64encode(mac).decode("ascii")


def headers(secret: str, msg_id: str, timestamp: int, body: bytes) -> dict[str, str]:
    return {"webhook-id": msg_id, "webhook-timestamp": str(timestamp),
            "webhook-signature": sign(secret, msg_id, timestamp, body)}


def verify(secret: str, hdrs: dict[str, str], body: bytes, now_unix: int, tolerance_s: int = 300) -> str:
    """Return the message id if valid, else raise SignatureError."""
    low = {k.lower(): v for k, v in hdrs.items()}
    try:
        msg_id, ts, sigs = low["webhook-id"], int(low["webhook-timestamp"]), low["webhook-signature"]
    except (KeyError, ValueError) as exc:
        raise SignatureError("missing or malformed webhook headers") from exc
    if abs(now_unix - ts) > tolerance_s:
        raise SignatureError("timestamp outside tolerance")
    expected = sign(secret, msg_id, ts, body)
    if not any(hmac.compare_digest(expected, s) for s in sigs.split(" ")):
        raise SignatureError("signature mismatch")
    return msg_id
