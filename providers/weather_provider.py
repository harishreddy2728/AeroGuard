"""NOAA Aviation Weather Center (AWC) keyless METAR provider."""

from __future__ import annotations

from typing import Any

import requests

from providers.base import FlightDataProvider

AWC_METAR_URL = "https://aviationweather.gov/api/data/metar"


class AviationWeatherProvider(FlightDataProvider):
    """Fetch real global METAR weather observations from NOAA Aviation Weather Center."""

    provider_id = "noaa_awc"
    provider_name = "NOAA Aviation Weather Center"

    def __init__(self, ttl_seconds: int = 300, timeout: int = 10) -> None:
        super().__init__(ttl_seconds=ttl_seconds, max_retries=2)
        self.timeout = timeout

    def _fetch_raw(self, **kwargs: Any) -> dict[str, Any]:
        icao_codes = [
            str(code).strip().upper()
            for code in (kwargs.get("icao_codes") or [])
            if str(code).strip()
        ]
        if not icao_codes:
            return {"success": False, "error": "At least one ICAO code is required."}

        try:
            resp = requests.get(
                AWC_METAR_URL,
                params={"ids": ",".join(icao_codes), "format": "json"},
                timeout=self.timeout,
            )
            if resp.status_code == 429:
                return {"success": False, "rate_limited": True, "error": "NOAA AWC rate limit reached."}
            resp.raise_for_status()
            payload = resp.json()
        except requests.exceptions.RequestException as exc:
            return {"success": False, "error": f"NOAA METAR request failed: {exc}"}
        except ValueError:
            return {"success": False, "error": "NOAA AWC returned invalid JSON."}

        if not isinstance(payload, list):
            return {"success": False, "error": "Unexpected NOAA METAR payload format."}

        now_str = self.now_iso()
        records: list[dict[str, Any]] = []
        for item in payload:
            if not isinstance(item, dict):
                continue
            flt_cat = str(item.get("fltCat") or "UNKNOWN").upper()
            records.append(
                {
                    "icao": str(item.get("icaoId") or "").upper(),
                    "station_name": str(item.get("name") or ""),
                    "raw_metar": str(item.get("rawOb") or ""),
                    "flight_category": flt_cat,
                    "temp_c": item.get("temp"),
                    "wind_dir": item.get("wdir"),
                    "wind_kt": item.get("wspd"),
                    "visibility": item.get("visib"),
                    "observed_at": str(item.get("reportTime") or now_str),
                    "provider": self.provider_name,
                    "freshness_status": "live",
                    "last_updated": now_str,
                }
            )

        return {
            "success": True,
            "records": records,
            "last_updated": now_str,
            "freshness_status": "live",
        }
