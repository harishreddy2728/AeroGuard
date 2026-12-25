"""Automated unit tests for AirportAgent, flight_api tool, and FlightAgent."""

from __future__ import annotations

import os
import unittest
from unittest.mock import MagicMock, patch

import requests

from agents.airport_agent import find_airport
from agents.flight_agent import search_flights
from tools.flight_api import fetch_google_flights


class TestAirportAgent(unittest.TestCase):
    """Verify IATA, city override, exact/partial matching, and ambiguity handling."""

    def test_resolve_by_iata_code(self) -> None:
        res = find_airport("del")
        self.assertTrue(res["success"])
        self.assertEqual(res["code"], "DEL")

    def test_resolve_by_city_override(self) -> None:
        res = find_airport("Mumbai")
        self.assertTrue(res["success"])
        self.assertEqual(res["code"], "BOM")

        trv = find_airport("Thiruvananthapuram")
        self.assertTrue(trv["success"])
        self.assertEqual(trv["code"], "TRV")

    def test_ambiguous_city_returns_structured_suggestions(self) -> None:
        res = find_airport("London")
        self.assertFalse(res["success"])
        self.assertIn("Multiple airports found", res["error"])
        self.assertTrue(res["suggestions"])
        codes = {item["code"] for item in res["suggestions"]}
        self.assertIn("LHR", codes)

    def test_empty_and_unknown_inputs_fail_cleanly(self) -> None:
        self.assertFalse(find_airport("")["success"])
        self.assertFalse(find_airport("   ")["success"])
        self.assertFalse(find_airport("AtlantisNoAirport999")["success"])


class TestFlightAPIAndAgent(unittest.TestCase):
    """Verify SerpApi client error handling, filtering, connection analysis, and disclaimers."""

    def test_missing_api_key_returns_error(self) -> None:
        with patch.dict(os.environ, {"SERPAPI_API_KEY": ""}, clear=False), patch(
            "tools.flight_api.load_dotenv"
        ):
            res = fetch_google_flights("DEL", "BOM", "2026-12-20")
        self.assertFalse(res["success"])
        self.assertIn("API key", res["error"])

    def test_invalid_inputs_rejected_before_network_call(self) -> None:
        with patch.dict(os.environ, {"SERPAPI_API_KEY": "dummy"}, clear=False), patch(
            "tools.flight_api.requests.get"
        ) as mock_get:
            self.assertFalse(fetch_google_flights("DE", "BOM", "2026-12-20")["success"])
            self.assertFalse(fetch_google_flights("DEL", "DEL", "2026-12-20")["success"])
            self.assertFalse(fetch_google_flights("DEL", "BOM", "20-12-2026")["success"])
        mock_get.assert_not_called()

    def test_timeout_and_invalid_json_handled_cleanly(self) -> None:
        with patch.dict(os.environ, {"SERPAPI_API_KEY": "dummy"}, clear=False):
            with patch("tools.flight_api.requests.get", side_effect=requests.exceptions.Timeout("Read timed out")):
                res_timeout = fetch_google_flights("DEL", "BOM", "2026-12-20")
            self.assertFalse(res_timeout["success"])
            self.assertIn("timed out", res_timeout["error"])

            bad_resp = MagicMock()
            bad_resp.raise_for_status.return_value = None
            bad_resp.json.side_effect = ValueError("No JSON")
            with patch("tools.flight_api.requests.get", return_value=bad_resp):
                res_json = fetch_google_flights("DEL", "BOM", "2026-12-20")
            self.assertFalse(res_json["success"])
            self.assertIn("Invalid JSON", res_json["error"])

    def test_search_flights_parses_connections_filters_bad_rows_and_marks_unconfirmed(self) -> None:
        sample_payload = {
            "best_flights": [
                {
                    "flights": [
                        {
                            "airline": "Akasa Air",
                            "flight_number": "QP 1846",
                            "departure_airport": {"id": "BOM", "time": "2026-12-20 08:00"},
                            "arrival_airport": {"id": "HYD", "time": "2026-12-20 09:30"},
                            "duration": 90,
                        }
                    ],
                    "total_duration": 90,
                    "price": 5200,
                    "layovers": [],
                },
                {
                    # Invalid zero price should be filtered out
                    "flights": [
                        {
                            "airline": "BrokenAir",
                            "flight_number": "XX 001",
                            "departure_airport": {"id": "BOM", "time": "2026-12-20 10:00"},
                            "arrival_airport": {"id": "HYD", "time": "2026-12-20 12:00"},
                        }
                    ],
                    "total_duration": 120,
                    "price": 0,
                },
            ],
            "other_flights": [
                {
                    # Connecting flight without explicit layovers list -> derived from segments
                    "flights": [
                        {
                            "airline": "IndiGo",
                            "flight_number": "6E 101",
                            "departure_airport": {"id": "BOM", "time": "2026-12-20 07:00"},
                            "arrival_airport": {"id": "BLR", "name": "Bengaluru", "time": "2026-12-20 08:40"},
                            "duration": 100,
                        },
                        {
                            "airline": "IndiGo",
                            "flight_number": "6E 202",
                            "departure_airport": {"id": "BLR", "name": "Bengaluru", "time": "2026-12-20 10:10"},
                            "arrival_airport": {"id": "HYD", "time": "2026-12-20 11:20"},
                            "duration": 70,
                        },
                    ],
                    "total_duration": 260,
                    "price": 7400,
                }
            ],
        }

        with patch("agents.flight_agent.fetch_google_flights", return_value={"success": True, "data": sample_payload}):
            res = search_flights("BOM", "HYD", "2026-12-20")

        self.assertTrue(res["success"])
        self.assertEqual(res["total_results"], 2)
        self.assertEqual(res["filtered_out_count"], 1)

        nonstop, connecting = res["flights"]
        self.assertEqual(nonstop["stops"], 0)
        self.assertEqual(nonstop["waiting_time"], 0.0)
        self.assertEqual(nonstop["source_type"], "search_result")
        self.assertFalse(nonstop["is_bookable_confirmed"])

        self.assertEqual(connecting["stops"], 1)
        self.assertEqual(connecting["hub_code"], "BLR")
        self.assertEqual(connecting["waiting_time"], 90.0)
        self.assertEqual(connecting["layovers"][0]["duration"], 90.0)
        self.assertFalse(connecting["is_bookable_confirmed"])

    def test_search_flights_applies_optional_filters(self) -> None:
        sample_payload = {
            "best_flights": [
                {
                    "flights": [
                        {
                            "airline": "Akasa Air",
                            "flight_number": "QP1",
                            "departure_airport": {"id": "DEL", "time": "2026-12-20 08:00"},
                            "arrival_airport": {"id": "BOM", "time": "2026-12-20 10:00"},
                        }
                    ],
                    "total_duration": 120,
                    "price": 9000,
                },
                {
                    "flights": [
                        {
                            "airline": "IndiGo",
                            "flight_number": "6E1",
                            "departure_airport": {"id": "DEL", "time": "2026-12-20 09:00"},
                            "arrival_airport": {"id": "BOM", "time": "2026-12-20 11:00"},
                        }
                    ],
                    "total_duration": 120,
                    "price": 5500,
                },
            ]
        }

        with patch("agents.flight_agent.fetch_google_flights", return_value={"success": True, "data": sample_payload}):
            res = search_flights("DEL", "BOM", "2026-12-20", max_price=6000, preferred_airlines=["IndiGo"])

        self.assertTrue(res["success"])
        self.assertEqual(res["total_results"], 1)
        self.assertEqual(res["flights"][0]["flight_number"], "6E1")
        self.assertEqual(res["filtered_out_count"], 1)


if __name__ == "__main__":
    unittest.main()
