"""Automated unit tests for multi-provider live flight and weather abstraction."""

from __future__ import annotations

import os
import unittest
from typing import Any
from unittest.mock import MagicMock, patch

from providers.base import FlightDataProvider
from providers.opensky_provider import OpenSkyProvider
from providers.registry import ProviderRegistry
from providers.weather_provider import AviationWeatherProvider


class _DummyFallbackProvider(FlightDataProvider):
    provider_id = "dummy_backup"
    provider_name = "Backup Surveillance"

    def _fetch_raw(self, **kwargs: Any) -> dict[str, Any]:
        return {
            "success": True,
            "records": [
                {
                    "icao24": "abc123",
                    "callsign": "AI101",
                    "latitude": 28.55,
                    "longitude": 77.10,
                    "status": "AIRBORNE",
                    "provider": self.provider_name,
                    "freshness_status": "live",
                    "last_updated": self.now_iso(),
                }
            ],
            "freshness_status": "live",
            "last_updated": self.now_iso(),
        }


class TestProvidersLayer(unittest.TestCase):
    """Verify OpenSky normalization, caching, 429 handling, fallback, and NOAA METAR."""

    def test_opensky_normalizes_state_vectors_and_caches(self) -> None:
        resp = MagicMock()
        resp.status_code = 200
        resp.headers = {"X-Rate-Limit-Remaining": "399"}
        resp.raise_for_status.return_value = None
        resp.json.return_value = {
            "time": 1700000100,
            "states": [
                [
                    "800abc",
                    "IGO204  ",
                    "India",
                    1700000080,
                    1700000090,
                    77.10,
                    28.55,
                    9500.0,
                    False,
                    220.0,
                    145.0,
                    0.0,
                    None,
                    9600.0,
                ],
                # Missing coordinates should be skipped without error
                ["800def", "BAD1", "India", 1700000080, 1700000090, None, None],
            ],
        }
        provider = OpenSkyProvider(ttl_seconds=60)
        with patch.dict(os.environ, {"OPENSKY_CLIENT_ID": "", "OPENSKY_CLIENT_SECRET": ""}, clear=False), patch(
            "providers.opensky_provider.requests.get", return_value=resp
        ) as mock_get:
            first = provider.fetch("k1", bbox=(6.0, 68.0, 36.0, 97.0))
            second = provider.fetch("k1", bbox=(6.0, 68.0, 36.0, 97.0))

        mock_get.assert_called_once()
        self.assertTrue(first["success"])
        self.assertFalse(first["from_cache"])
        self.assertTrue(second["from_cache"])
        self.assertEqual(len(first["records"]), 1)
        rec = first["records"][0]
        self.assertEqual(rec["callsign"], "IGO204")
        self.assertEqual(rec["provider"], "OpenSky Network")
        self.assertEqual(rec["freshness_status"], "live")
        self.assertEqual(provider.get_health()["rate_limit_remaining"], "399")

    def test_opensky_rate_limit_429_triggers_registry_fallback(self) -> None:
        resp_429 = MagicMock()
        resp_429.status_code = 429
        resp_429.headers = {"X-Rate-Limit-Remaining": "0"}

        primary = OpenSkyProvider(ttl_seconds=30)
        backup = _DummyFallbackProvider()
        registry = ProviderRegistry(surveillance_providers=[primary, backup])

        with patch.dict(os.environ, {"OPENSKY_CLIENT_ID": "", "OPENSKY_CLIENT_SECRET": ""}, clear=False), patch(
            "providers.opensky_provider.requests.get", return_value=resp_429
        ):
            res = registry.fetch_live_airspace("india", (6.0, 68.0, 36.0, 97.0))

        self.assertTrue(res["success"])
        self.assertEqual(res["provider"], "Backup Surveillance")
        self.assertEqual(primary.get_health()["status"], "rate_limited")

    def test_noaa_metar_provider_normalizes_real_fields(self) -> None:
        resp = MagicMock()
        resp.status_code = 200
        resp.raise_for_status.return_value = None
        resp.json.return_value = [
            {
                "icaoId": "VIDP",
                "name": "Indira Gandhi Intl",
                "rawOb": "VIDP 131630Z 29006KT 4000 HZ SCT025 18/12 Q1016",
                "fltCat": "MVFR",
                "temp": 18,
                "wdir": 290,
                "wspd": 6,
                "visib": "2.5",
                "reportTime": "2026-12-13T16:30:00Z",
            }
        ]
        weather = AviationWeatherProvider()
        with patch("providers.weather_provider.requests.get", return_value=resp):
            res = weather.fetch("metar:VIDP", icao_codes=["VIDP"])

        self.assertTrue(res["success"])
        self.assertEqual(res["records"][0]["icao"], "VIDP")
        self.assertEqual(res["records"][0]["flight_category"], "MVFR")
        self.assertEqual(res["records"][0]["provider"], "NOAA Aviation Weather Center")


if __name__ == "__main__":
    unittest.main()
