"""Abstract provider base, TTL caching, retry, and health monitoring for AeroGuard AI."""

from __future__ import annotations

import logging
import time
from abc import ABC, abstractmethod
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from typing import Any

logger = logging.getLogger(__name__)


@dataclass
class ProviderHealth:
    """Operational telemetry for a single aviation data provider."""

    provider_id: str
    provider_name: str
    status: str = "unknown"  # healthy | degraded | rate_limited | unavailable | unconfigured
    last_success_at: str = ""
    last_attempt_at: str = ""
    last_error: str = ""
    calls_count: int = 0
    cache_hits: int = 0
    rate_limit_remaining: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class FlightDataProvider(ABC):
    """Base abstraction for live surveillance, schedule search, and weather providers."""

    provider_id: str = "base"
    provider_name: str = "Base Provider"

    def __init__(self, ttl_seconds: int = 45, max_retries: int = 2) -> None:
        self.ttl_seconds = max(5, int(ttl_seconds))
        self.max_retries = max(1, int(max_retries))
        self._cache: dict[str, tuple[float, dict[str, Any]]] = {}
        self.health = ProviderHealth(
            provider_id=self.provider_id,
            provider_name=self.provider_name,
            status="healthy",
        )

    @staticmethod
    def now_iso() -> str:
        return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    def is_configured(self) -> bool:
        """Override when credentials are strictly required."""
        return True

    def get_health(self) -> dict[str, Any]:
        if not self.is_configured():
            self.health.status = "unconfigured"
        return self.health.to_dict()

    @abstractmethod
    def _fetch_raw(self, **kwargs: Any) -> dict[str, Any]:
        """Provider-specific network fetch returning normalized response dict."""

    def fetch(self, cache_key: str, **kwargs: Any) -> dict[str, Any]:
        """Fetch with TTL cache, transient retries, rate-limit handling, and stale fallback."""
        now_mono = time.monotonic()
        cached = self._cache.get(cache_key)
        if cached and (now_mono - cached[0]) <= self.ttl_seconds:
            self.health.cache_hits += 1
            payload = dict(cached[1])
            payload["from_cache"] = True
            return payload

        if not self.is_configured():
            self.health.status = "unconfigured"
            self.health.last_error = f"{self.provider_name} is not configured."
            return {
                "success": False,
                "provider_id": self.provider_id,
                "provider": self.provider_name,
                "freshness_status": "unavailable",
                "last_updated": self.health.last_success_at or self.now_iso(),
                "error": self.health.last_error,
                "records": [],
            }

        self.health.calls_count += 1
        self.health.last_attempt_at = self.now_iso()

        last_err = ""
        rate_limited = False
        for attempt in range(1, self.max_retries + 1):
            try:
                result = self._fetch_raw(**kwargs)
                if result.get("success"):
                    timestamp = result.get("last_updated") or self.now_iso()
                    result["last_updated"] = timestamp
                    result["provider_id"] = self.provider_id
                    result["provider"] = self.provider_name
                    result["from_cache"] = False
                    self.health.status = "healthy"
                    self.health.last_success_at = timestamp
                    self.health.last_error = ""
                    if result.get("rate_limit_remaining") is not None:
                        self.health.rate_limit_remaining = str(result["rate_limit_remaining"])
                    self._cache[cache_key] = (now_mono, result)
                    return result

                last_err = str(result.get("error") or "Provider request failed.")
                rate_limited = bool(result.get("rate_limited"))
                if rate_limited:
                    break
            except Exception as exc:
                last_err = str(exc)
                logger.warning("%s attempt %d failed: %s", self.provider_name, attempt, exc)

        self.health.last_error = last_err
        self.health.status = "rate_limited" if rate_limited else "degraded"

        # If we have expired cached data, return it honestly marked as 'stale' instead of faking data.
        if cached:
            stale = dict(cached[1])
            stale["from_cache"] = True
            stale["freshness_status"] = "stale"
            stale["stale_reason"] = last_err
            for rec in stale.get("records", []):
                if isinstance(rec, dict):
                    rec["freshness_status"] = "stale"
            return stale

        self.health.status = "rate_limited" if rate_limited else "unavailable"
        return {
            "success": False,
            "provider_id": self.provider_id,
            "provider": self.provider_name,
            "freshness_status": "unavailable",
            "last_updated": self.health.last_success_at or self.now_iso(),
            "error": last_err or "Provider unavailable.",
            "rate_limited": rate_limited,
            "records": [],
        }
