"""Automated unit tests for the AeroGuard AI ValidationAgent."""

import math
import unittest

from agents.validation_agent import ValidationAgent


VERIFIED_POLICY = {
    "success": True,
    "verification_required": False,
    "retrieved_policies": [
        {
            "source": "india_passenger_rights.txt",
            "content": "DGCA passenger rights and alternate flight provisions.",
        }
    ],
    "policy_verification": {
        "retrieval_successful": True,
        "official_verification_completed": True,
        "eligibility_confirmed": True,
    },
}

UNVERIFIED_POLICY = {
    "success": True,
    "verification_required": True,
    "retrieved_policies": [
        {
            "source": "indigo_policy.txt",
            "content": "IndiGo cancellation policy excerpt.",
        }
    ],
    "policy_verification": {
        "retrieval_successful": True,
        "official_verification_completed": False,
        "eligibility_confirmed": False,
    },
}


class TestValidationAgent(unittest.TestCase):
    """Verify flight, MCT/connection, policy, and consistency checks."""

    def setUp(self) -> None:
        self.agent = ValidationAgent()

    def test_empty_flights_returns_fail(self) -> None:
        result = self.agent.validate_recommendation([], VERIFIED_POLICY)
        self.assertFalse(result["valid"])
        self.assertEqual(result["status"], "FAIL")
        self.assertFalse(result["bookable_confirmed"])
        self.assertTrue(result["human_approval_required"])
        self.assertFalse(result["booking_authorized"])

    def test_valid_nonstop_with_verified_policy_passes(self) -> None:
        flights = [
            {
                "rank": 1,
                "score": 95.0,
                "airline": "Akasa Air",
                "flight_number": "QP1846",
                "departure": "2026-12-20T08:00:00+05:30",
                "arrival": "2026-12-20T10:05:00+05:30",
                "price": 6500,
                "duration": 125,
                "stops": 0,
            }
        ]
        result = self.agent.validate_recommendation(flights, VERIFIED_POLICY)
        self.assertTrue(result["valid"])
        self.assertEqual(result["status"], "PASS")
        self.assertEqual(result["validated_flights"][0]["validation_status"], "PASS")
        self.assertFalse(result["validated_flights"][0]["bookable"])
        self.assertFalse(result["bookable_confirmed"])
        self.assertFalse(result["booking_authorized"])

    def test_valid_nonstop_with_unverified_policy_requires_review(self) -> None:
        flights = [
            {
                "rank": 1,
                "score": 95.0,
                "airline": "IndiGo",
                "flight_number": "6E101",
                "departure": "2026-12-20 08:00",
                "arrival": "2026-12-20 10:30",
                "price": 7200,
                "duration": 150,
                "stops": 0,
            }
        ]
        result = self.agent.validate_recommendation(flights, UNVERIFIED_POLICY)
        self.assertTrue(result["valid"])
        self.assertEqual(result["status"], "REVIEW REQUIRED")
        self.assertEqual(result["validated_flights"][0]["validation_status"], "PASS")

    def test_missing_and_invalid_numeric_fields_fail(self) -> None:
        flights = [
            {"airline": None, "flight_number": "X1", "price": -100, "duration": 0, "stops": -1},
            {"airline": "IndiGo", "flight_number": "X2", "price": math.nan, "duration": 120, "stops": 1.5},
        ]
        result = self.agent.validate_recommendation(flights, VERIFIED_POLICY)
        self.assertFalse(result["valid"])
        self.assertEqual(result["status"], "FAIL")
        self.assertEqual(result["checks_summary"]["fail_count"], 2)

    def test_chronological_timezone_inversion_fails(self) -> None:
        flights = [
            {
                "airline": "Air India",
                "flight_number": "AI202",
                "departure": "2026-12-20T14:00:00Z",
                "arrival": "2026-12-20T12:00:00Z",
                "price": 7500,
                "duration": 120,
                "stops": 0,
            }
        ]
        result = self.agent.validate_recommendation(flights, VERIFIED_POLICY)
        self.assertFalse(result["valid"])
        self.assertEqual(result["status"], "FAIL")

    def test_connecting_flight_without_layover_timing_is_review_required(self) -> None:
        flights = [
            {
                "airline": "Air India",
                "flight_number": "AI101 / AI102",
                "departure": "2026-12-20 08:00",
                "arrival": "2026-12-20 14:00",
                "price": 8000,
                "duration": 360,
                "stops": 1,
            }
        ]
        result = self.agent.validate_recommendation(flights, VERIFIED_POLICY)
        self.assertTrue(result["valid"])
        self.assertEqual(result["status"], "REVIEW REQUIRED")
        self.assertEqual(result["validated_flights"][0]["validation_status"], "REVIEW REQUIRED")

    def test_airport_specific_mct_triggers_warning_and_pass(self) -> None:
        tight_flight = {
            "rank": 1,
            "score": 85.0,
            "airline": "Air India",
            "flight_number": "AI101 / AI102",
            "departure": "2026-12-20 08:00",
            "arrival": "2026-12-20 14:00",
            "price": 8000,
            "duration": 360,
            "stops": 1,
            "layovers": [{"id": "DEL", "duration": 55}],
        }
        safe_flight = {
            "rank": 2,
            "score": 80.0,
            "airline": "Air India",
            "flight_number": "AI103 / AI104",
            "departure": "2026-12-20 08:00",
            "arrival": "2026-12-20 15:00",
            "price": 8200,
            "duration": 420,
            "stops": 1,
            "layovers": [{"id": "DEL", "duration": 110}],
        }
        result = self.agent.validate_recommendation([tight_flight, safe_flight], VERIFIED_POLICY)
        self.assertTrue(result["valid"])
        self.assertEqual(result["status"], "WARNING")
        self.assertEqual(result["validated_flights"][0]["validation_status"], "WARNING")
        self.assertEqual(result["validated_flights"][1]["validation_status"], "PASS")

    def test_unknown_airport_without_caller_mct_requests_manual_review(self) -> None:
        flight = {
            "airline": "IndiGo",
            "flight_number": "6E501 / 6E502",
            "departure": "2026-12-20 08:00",
            "arrival": "2026-12-20 13:00",
            "price": 7500,
            "duration": 300,
            "stops": 1,
            "layovers": [{"id": "XYZ", "duration": 70}],
        }
        result = self.agent.validate_recommendation([flight], VERIFIED_POLICY)
        self.assertEqual(result["validated_flights"][0]["validation_status"], "REVIEW REQUIRED")

    def test_unfeasible_zero_or_negative_layover_fails(self) -> None:
        flight = {
            "airline": "IndiGo",
            "flight_number": "6E501 / 6E502",
            "departure": "2026-12-20 08:00",
            "arrival": "2026-12-20 13:00",
            "price": 7500,
            "duration": 300,
            "stops": 1,
            "layovers": [{"id": "BOM", "duration": 0}],
        }
        result = self.agent.validate_recommendation([flight], VERIFIED_POLICY)
        self.assertFalse(result["valid"])
        self.assertEqual(result["status"], "FAIL")

    def test_segment_timestamps_used_for_connection_check(self) -> None:
        flight = {
            "airline": "Vistara",
            "flight_number": "UK101 / UK102",
            "departure": "2026-12-20T08:00:00+05:30",
            "arrival": "2026-12-20T13:00:00+05:30",
            "price": 9000,
            "duration": 300,
            "stops": 1,
            "segments": [
                {"arrival_airport": {"id": "BOM", "time": "2026-12-20T10:00:00+05:30"}},
                {"departure_airport": {"id": "BOM", "time": "2026-12-20T10:40:00+05:30"}},
            ],
        }
        result = self.agent.validate_recommendation([flight], VERIFIED_POLICY)
        self.assertEqual(result["status"], "WARNING")
        self.assertEqual(result["validated_flights"][0]["validation_status"], "WARNING")

    def test_ranking_inconsistency_warns(self) -> None:
        flights = [
            {
                "rank": 1,
                "score": 60.0,
                "airline": "IndiGo",
                "flight_number": "6E1",
                "departure": "2026-12-20 08:00",
                "arrival": "2026-12-20 10:00",
                "price": 6500,
                "duration": 120,
                "stops": 0,
            },
            {
                "rank": 2,
                "score": 90.0,
                "airline": "Akasa Air",
                "flight_number": "QP1",
                "departure": "2026-12-20 09:00",
                "arrival": "2026-12-20 11:00",
                "price": 6200,
                "duration": 120,
                "stops": 0,
            },
        ]
        result = self.agent.validate_recommendation(flights, VERIFIED_POLICY)
        self.assertTrue(result["valid"])
        self.assertEqual(result["status"], "WARNING")
        self.assertTrue(any("inconsistency" in w.lower() for w in result["warnings"]))

    def test_extreme_stops_and_stop_layover_mismatch_warn(self) -> None:
        flight = {
            "airline": "Carrier",
            "flight_number": "XX1",
            "departure": "2026-12-20 08:00",
            "arrival": "2026-12-21 06:00",
            "price": 12000,
            "duration": 1320,
            "stops": 3,
            "layovers": [{"id": "DEL", "duration": 120}],
        }
        result = self.agent.validate_recommendation([flight], VERIFIED_POLICY)
        self.assertEqual(result["status"], "WARNING")
        self.assertEqual(result["validated_flights"][0]["validation_status"], "WARNING")


if __name__ == "__main__":
    unittest.main()
