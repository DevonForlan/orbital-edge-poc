"""Delivery configuration: endpoint registry and retry policy.

Safety guard: every endpoint URL must point to a loopback host. This PoC must not
send Event Objects to real external (e.g. emergency-response) systems.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from urllib.parse import urlsplit

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

LOOPBACK_HOSTS = frozenset({"127.0.0.1", "localhost", "::1"})


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Endpoint(_Strict):
    recipient: str = Field(description="Routing recipient, e.g. 'workflow:duty-officer-alerts'")
    url: str
    secret_env: str | None = Field(default=None, description="Environment variable holding the whsec_ secret")
    secret: str | None = Field(default=None, exclude=True, repr=False,
                               description="Runtime-only secret (tests / demo); never serialized")
    timeout_s: float = Field(default=5.0, gt=0, le=60)
    enabled: bool = True

    @field_validator("url")
    @classmethod
    def _loopback_only(cls, v: str) -> str:
        parts = urlsplit(v)
        if parts.scheme not in ("http", "https"):
            raise ValueError("endpoint URL must be http(s)")
        if (parts.hostname or "").lower() not in LOOPBACK_HOSTS:
            raise ValueError("PoC safety guard: only loopback endpoints (127.0.0.1 / localhost / ::1) are allowed")
        return v

    def resolve_secret(self) -> str:
        if self.secret:
            return self.secret
        if self.secret_env and os.environ.get(self.secret_env):
            return os.environ[self.secret_env]
        raise RuntimeError(f"no webhook secret for {self.recipient} (set {self.secret_env or 'secret'})")


class RetryPolicy(_Strict):
    max_attempts: int = Field(default=5, ge=1, le=20)
    base_backoff_s: float = Field(default=2.0, gt=0)
    factor: float = Field(default=2.0, ge=1)
    max_backoff_s: float = Field(default=300.0, gt=0)
    jitter_ratio: float = Field(default=0.1, ge=0, lt=1)


class DispatcherConfig(_Strict):
    """Background dispatcher (Phase 7, Issue #2). Disabled by default: delivery is then
    triggered explicitly exactly as in Phase 6."""

    enabled: bool = False
    poll_interval_s: float = Field(default=1.0, ge=0.01, le=60.0,
                                   description="Upper bound on sleep between rounds (fallback polling)")
    batch_limit: int = Field(default=100, ge=1, le=10_000, description="Maximum deliveries attempted per round")
    shutdown_timeout_s: float = Field(default=10.0, gt=0, le=120.0)


class BreakerConfig(_Strict):
    """Per-endpoint circuit breaker (Phase 7, Issue #3; owner decision D4 = A). Disabled by
    default: delivery then behaves exactly as in Phase 6. State persists in ``endpoint_health``."""

    enabled: bool = False
    failure_threshold: int = Field(default=5, ge=1, le=1000, description="Consecutive transient failures that open")
    open_seconds: float = Field(default=60.0, gt=0, description="First cool-down before a half-open probe")
    factor: float = Field(default=2.0, ge=1, description="Cool-down multiplier after a failed probe")
    max_open_seconds: float = Field(default=900.0, gt=0)

    @model_validator(mode="after")
    def _cap(self) -> "BreakerConfig":
        if self.max_open_seconds < self.open_seconds:
            raise ValueError("max_open_seconds must be >= open_seconds")
        return self


class DeliveryConfig(_Strict):
    endpoints: list[Endpoint] = Field(default_factory=list)
    retry: RetryPolicy = RetryPolicy()
    signature_tolerance_s: int = 300
    dispatcher: DispatcherConfig = DispatcherConfig()
    breaker: BreakerConfig = BreakerConfig()

    @field_validator("endpoints")
    @classmethod
    def _unique(cls, v: list[Endpoint]) -> list[Endpoint]:
        names = [e.recipient for e in v]
        if len(set(names)) != len(names):
            raise ValueError("one endpoint per recipient")
        return v

    def endpoint_for(self, recipient: str) -> Endpoint | None:
        return next((e for e in self.endpoints if e.recipient == recipient and e.enabled), None)

    @property
    def enabled(self) -> bool:
        return bool(self.endpoints)


def load_delivery_config(path: str | Path) -> DeliveryConfig:
    return DeliveryConfig.model_validate(json.loads(Path(path).read_text(encoding="utf-8")))
