"""OpenSky Network REST API live aircraft surveillance provider."""

from __future__ import annotations

import logging
import os
import time
from typing import Any

import requests
from dotenv import load_dotenv

from providers.base import FlightDataProvider

logger = logging.getLogger(__name__)

OPENSKY_STATES_URL = "https://opensky-network.org/api/states/all"
OPENSKY_TOKEN_URL = (
    "https://auth.opensky-network.org/auth/realms/opensky-network/protocol/openid-connect/token"
)


class OpenSkyProvider(FlightDataProvider):
    """Live ADS-B state vector provider using OpenSky Network REST API (OAuth2 or anonymous)."""

    provider_id = "opensky"
    provider_name = "OpenSky Network"

    def __init__(self, ttl_seconds: int = 30, timeout: int = 12) -> None:
        super().__init__(ttl_seconds=ttl_seconds, max_retries=2)
        self.timeout = timeout
        self._oauth_token: str | None = None
        self._oauth_expires_at: float = 0.0

    def _get_oauth_token(self) -> str | None:
        load_dotenv()
        client_id = os.getenv("OPENSKY_CLIENT_ID", "").strip()
        client_secret = os.getenv("OPENSKY_CLIENT_SECRET", "").strip()
        if not client_id or not client_secret:
            return None

        if self._oauth_token and time.monotonic() < self._oauth_expires_at - 30:
            return self._oauth_token

        try:
            resp = requests.post(
                OPENSKY_TOKEN_URL,
                data={
                    "grant_type": "client_credentials",
                    "client_id": client_id,
                    "client_secret": client_secret,
                },
                timeout=self.timeout,
            )
            resp.raise_for_status()
            token_data = resp.json()
            token = token_data.get("access_token")
            expires_in = int(token_data.get("expires_in", 1800))
            if token:
                self._oauth_token = token
                self._oauth_expires_at = time.monotonic() + expires_in
                return token
        except Exception as exc:
            logger.warning("OpenSky OAuth2 token acquisition failed: %s", type(exc).__name__)
        return None

    def _classify_freshness(self, api_time: int | None, last_contact: int | None) -> str:
        if not api_time or not last_contact:
            return "delayed"
        age = max(0, int(api_time) - int(last_contact))
        if age <= 60:
            return "live"
        if age <= 300:
            return "delayed"
        return "stale"

    def _fetch_raw(self, **kwargs: Any) -> dict[str, Any]:
        bbox = kwargs.get("bbox")
        params: dict[str, Any] = {}
        if isinstance(bbox, (tuple, list)) and len(bbox) == 4:
            params.update(
                {
                    "lamin": float(bbox[0]),
                    "lomin": float(bbox[1]),
                    "lamax": float(bbox[2]),
                    "lomax": float(bbox[3]),
                }
            )

        headers = {"Accept": "application/json"}
        token = self._get_oauth_token()
        if token:
            headers["Authorization"] = f"Bearer {token}"

        try:
            resp = requests.get(
                OPENSKY_STATES_URL,
                params=params,
                headers=headers,
                timeout=self.timeout,
            )
            remaining = resp.headers.get("X-Rate-Limit-Remaining")
            if resp.status_code == 429:
                return {
                    "success": False,
                    "rate_limited": True,
                    "error": "OpenSky rate limit reached (HTTP 429). Wait before refreshing.",
                    "rate_limit_remaining": remaining,
                }
            resp.raise_for_status()
            data = resp.json()
        except requests.exceptions.RequestException as exc:
            return {"success": False, "error": f"OpenSky request error: {exc}"}
        except ValueError:
            return {"success": False, "error": "OpenSky returned invalid JSON."}

        api_time = data.get("time")
        raw_states = data.get("states") or []
        now_str = self.now_iso()
        limit = int(kwargs.get("limit", 250))

        records: list[dict[str, Any]] = []
        for vec in raw_states:
            if not isinstance(vec, list) or len(vec) < 12:
                continue
            lon, lat = vec[5], vec[6]
            if lon is None or lat is None:
                continue

            callsign = str(vec[1] or "").strip() or str(vec[0] or "UNKNOWN").upper()
            on_ground = bool(vec[8])
            alt_m = vec[7] if vec[7] is not None else vec[13] if len(vec) > 13 else None
            velocity_ms = vec[9]
            freshness = self._classify_freshness(api_time, vec[4])

            records.append(
                {
                    "icao24": str(vec[0] or "").lower(),
                    "callsign": callsign,
                    "origin_country": str(vec[2] or ""),
                    "longitude": float(lon),
                    "latitude": float(lat),
                    "altitude_m": round(float(alt_m), 1) if alt_m is not None else None,
                    "altitude_ft": round(float(alt_m) * 3.28084) if alt_m is not None else None,
                    "velocity_kts": round(float(velocity_ms) * 1.94384) if velocity_ms is not None else None,
                    "heading_deg": round(float(vec[10]), 1) if vec[10] is not None else 0.0,
                    "on_ground": on_ground,
                    "status": "ON GROUND" if on_ground else "AIRBORNE",
                    "provider": self.provider_name,
                    "data_kind": "live_surveillance",
                    "freshness_status": freshness,
                    "last_updated": now_str,
                }
            )
            if len(records) >= limit:
                break

        return {
            "success": True,
            "records": records,
            "total_in_area": len(raw_states),
            "last_updated": now_str,
            "freshness_status": "live" if records else "live",
            "auth_mode": "oauth2" if token else "anonymous",
            "rate_limit_remaining": remaining,
        }
