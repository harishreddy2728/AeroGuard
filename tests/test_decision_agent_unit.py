"""Automated unit tests for the AeroGuard AI DecisionAgent."""

import math
import unittest

from agents.decision_agent import DecisionAgent


SAMPLE_FLIGHTS = [
    {
        "airline": "Akasa Air",
        "flight_number": "QP1846",
        "price": 6500,
        "duration": 125,
        "stops": 0,
        "arrival": "2026-12-20 10:05",
    },
    {
        "airline": "Air India",
        "flight_number": "AI2986",
        "price": 8200,
        "duration": 140,
        "stops": 0,
        "arrival": "2026-12-20 13:20",
    },
    {
        "airline": "Air India",
        "flight_number": "AI2556",
        "price": 8500,
        "duration": 155,
        "stops": 0,
        "arrival": "2026-12-20 15:10",
    },
    {
        "airline": "Air India Express",
        "flight_number": "IX1242 / IX2764",
        "price": 9200,
        "duration": 310,
        "stops": 1,
        "arrival": "2026-12-20 19:45",
    },
]


class TestDecisionAgent(unittest.TestCase):
    """Verify normalization, Option A weighted ranking, priorities, and edge cases."""

    def setUp(self) -> None:
        self.agent = DecisionAgent()

    def test_empty_flights_returns_empty_list(self) -> None:
        self.assertEqual(self.agent.rank_flights([]), [])

    def test_single_flight_scores_100(self) -> None:
        ranked = self.agent.rank_flights([SAMPLE_FLIGHTS[0]], "Balanced Option")
        self.assertEqual(len(ranked), 1)
        self.assertEqual(ranked[0]["rank"], 1)
        self.assertAlmostEqual(ranked[0]["score"], 100.0, places=2)

    def test_normalize_identical_values_returns_zeros(self) -> None:
        self.assertEqual(self.agent.normalize([5000, 5000, 5000]), [0.0, 0.0, 0.0])

    def test_lowest_ticket_price_priority(self) -> None:
        flights = [
            {"airline": "A", "flight_number": "F1", "price": 9000, "duration": 120, "stops": 0, "arrival": "2026-12-20 10:00"},
            {"airline": "B", "flight_number": "F2", "price": 6000, "duration": 180, "stops": 1, "arrival": "2026-12-20 12:00"},
            {"airline": "C", "flight_number": "F3", "price": 7500, "duration": 150, "stops": 0, "arrival": "2026-12-20 11:00"},
        ]
        ranked = self.agent.rank_flights(flights, "Lowest Ticket Price")
        self.assertEqual([f["flight_number"] for f in ranked], ["F2", "F3", "F1"])
        self.assertEqual([f["rank"] for f in ranked], [1, 2, 3])
        scores = [f["score"] for f in ranked]
        self.assertEqual(scores, sorted(scores, reverse=True))
        self.assertEqual(ranked[0]["ranking_method"], "Weighted lowest ticket price ranking")

    def test_lowest_ticket_price_no_score_inversion_on_near_tie_price(self) -> None:
        flights = [
            {"airline": "A", "flight_number": "A1", "price": 5000, "duration": 300, "stops": 2, "arrival": "2026-12-20 22:00"},
            {"airline": "B", "flight_number": "B1", "price": 5050, "duration": 90, "stops": 0, "arrival": "2026-12-20 09:00"},
            {"airline": "C", "flight_number": "C1", "price": 10000, "duration": 300, "stops": 2, "arrival": "2026-12-20 22:00"},
        ]
        ranked = self.agent.rank_flights(flights, "Lowest Ticket Price")
        scores = [f["score"] for f in ranked]
        self.assertEqual(scores, sorted(scores, reverse=True))
        self.assertEqual(ranked[0]["flight_number"], "B1")

    def test_earliest_arrival_priority(self) -> None:
        flights = [
            {"airline": "A", "flight_number": "F1", "price": 6800, "duration": 120, "stops": 0, "arrival": "2026-12-20 17:00"},
            {"airline": "B", "flight_number": "F2", "price": 7400, "duration": 125, "stops": 0, "arrival": "2026-12-20 09:30"},
            {"airline": "C", "flight_number": "F3", "price": 7100, "duration": 125, "stops": 0, "arrival": "2026-12-20 13:15"},
        ]
        ranked = self.agent.rank_flights(flights, "Earliest Arrival")
        self.assertEqual([f["flight_number"] for f in ranked], ["F2", "F3", "F1"])
        scores = [f["score"] for f in ranked]
        self.assertEqual(scores, sorted(scores, reverse=True))
        self.assertEqual(ranked[0]["ranking_method"], "Weighted earliest arrival ranking")

    def test_fewest_layovers_priority(self) -> None:
        flights = [
            {"airline": "A", "flight_number": "F1", "price": 5000, "duration": 200, "stops": 2, "arrival": "2026-12-20 14:00"},
            {"airline": "B", "flight_number": "F2", "price": 8000, "duration": 140, "stops": 0, "arrival": "2026-12-20 11:00"},
            {"airline": "C", "flight_number": "F3", "price": 6500, "duration": 170, "stops": 1, "arrival": "2026-12-20 13:00"},
        ]
        ranked = self.agent.rank_flights(flights, "Fewest Layovers")
        self.assertEqual([f["flight_number"] for f in ranked], ["F2", "F3", "F1"])
        scores = [f["score"] for f in ranked]
        self.assertEqual(scores, sorted(scores, reverse=True))
        self.assertEqual(ranked[0]["ranking_method"], "Weighted fewest layovers ranking")

    def test_balanced_option_higher_score_ranks_first(self) -> None:
        ranked = self.agent.rank_flights(SAMPLE_FLIGHTS, "Balanced Option")
        self.assertEqual(ranked[0]["ranking_method"], "Weighted balanced ranking")
        scores = [f["score"] for f in ranked]
        self.assertEqual(scores, sorted(scores, reverse=True))
        self.assertEqual([f["flight_number"] for f in ranked], ["QP1846", "AI2986", "AI2556", "IX1242 / IX2764"])

    def test_all_four_priorities_combined(self) -> None:
        all_priorities = [
            "Lowest Ticket Price",
            "Earliest Arrival",
            "Fewest Layovers",
            "Balanced Option",
        ]
        ranked = self.agent.rank_flights(SAMPLE_FLIGHTS, selected_priorities=all_priorities)
        self.assertEqual(ranked[0]["ranking_method"], "Combined weighted ranking")
        self.assertEqual(
            [f["flight_number"] for f in ranked],
            ["QP1846", "AI2986", "AI2556", "IX1242 / IX2764"],
        )
        scores = [f["score"] for f in ranked]
        self.assertEqual(scores, sorted(scores, reverse=True))
        self.assertAlmostEqual(ranked[0]["score"], 100.0, places=2)
        self.assertAlmostEqual(ranked[-1]["score"], 0.0, places=2)
        self.assertAlmostEqual(sum(ranked[0]["priority_weights"].values()), 1.0, places=5)

    def test_missing_arrival_times_redistribute_weight_to_duration(self) -> None:
        flights = [
            {"airline": "IndiGo", "flight_number": "6E101", "price": 8000, "duration": 180, "stops": 0},
            {"airline": "Air India", "flight_number": "AI202", "price": 6500, "duration": 300, "stops": 1},
            {"airline": "Akasa Air", "flight_number": "QP303", "price": 9000, "duration": 120, "stops": 0},
        ]
        ranked = self.agent.rank_flights(flights, "Balanced Option")
        self.assertEqual(ranked[0]["priority_weights"]["arrival"], 0.0)
        self.assertAlmostEqual(ranked[0]["priority_weights"]["duration"], 0.50, places=4)
        self.assertEqual(ranked[0]["score_breakdown"]["arrival"], 0.0)

    def test_timezone_and_naive_arrival_conversion_use_same_epoch_scale(self) -> None:
        t_z = self.agent.convert_arrival_time("2026-12-20T10:00:00Z")
        t_ist = self.agent.convert_arrival_time("2026-12-20T15:30:00+05:30")
        t_naive_utc = self.agent.convert_arrival_time("2026-12-20 10:00")
        self.assertIsNotNone(t_z)
        self.assertIsNotNone(t_ist)
        self.assertIsNotNone(t_naive_utc)
        self.assertAlmostEqual(t_z, t_ist, places=4)
        self.assertAlmostEqual(t_z, t_naive_utc, places=4)

    def test_waiting_time_factor_applied_when_supplied(self) -> None:
        flights = [
            {"airline": "IndiGo", "flight_number": "6E1", "price": 7000, "duration": 240, "stops": 1, "waiting_time": 180},
            {"airline": "IndiGo", "flight_number": "6E2", "price": 7000, "duration": 240, "stops": 1, "waiting_time": 45},
        ]
        ranked = self.agent.rank_flights(flights, "Balanced Option")
        self.assertEqual(ranked[0]["flight_number"], "6E2")
        self.assertIn("waiting_time", ranked[0]["score_breakdown"])
        self.assertAlmostEqual(sum(ranked[0]["priority_weights"].values()), 1.0, places=5)

    def test_passenger_preferences_influence_ranking(self) -> None:
        flights = [
            {"airline": "Akasa Air", "flight_number": "QP1", "price": 6900, "duration": 130, "stops": 0, "departure": "2026-12-20 08:30"},
            {"airline": "IndiGo", "flight_number": "6E1", "price": 6800, "duration": 130, "stops": 1, "departure": "2026-12-20 22:30"},
            {"airline": "Air India", "flight_number": "AI1", "price": 9800, "duration": 160, "stops": 0, "departure": "2026-12-20 14:00"},
        ]
        prefs = {
            "preferred_airlines": ["Akasa Air"],
            "max_budget": 7000,
            "max_layovers": 0,
            "preferred_departure_window": "morning",
        }
        ranked = self.agent.rank_flights(flights, "Balanced Option", preferences=prefs)
        self.assertEqual(ranked[0]["flight_number"], "QP1")
        self.assertIn("preferences", ranked[0]["score_breakdown"])
        self.assertTrue(ranked[0]["preference_notes"])
        self.assertEqual([f["score"] for f in ranked], sorted([f["score"] for f in ranked], reverse=True))

    def test_unverified_policy_not_factored_into_score(self) -> None:
        unverified_policy = {
            "success": True,
            "policy_verification": {
                "official_verification_completed": False,
                "eligibility_confirmed": False,
            },
        }
        ranked = self.agent.rank_flights(SAMPLE_FLIGHTS, "Balanced Option", policy_result=unverified_policy)
        self.assertNotIn("policy", ranked[0]["score_breakdown"])
        self.assertEqual(ranked[0]["policy_eligibility_status"], "Unverified (not factored into score)")

    def test_verified_policy_eligibility_factored_into_score(self) -> None:
        flights = [
            {**SAMPLE_FLIGHTS[0], "policy_eligible": False},
            {**SAMPLE_FLIGHTS[1], "policy_eligible": True},
        ]
        verified_policy = {
            "success": True,
            "policy_verification": {
                "official_verification_completed": True,
                "eligibility_confirmed": True,
            },
        }
        ranked = self.agent.rank_flights(flights, "Balanced Option", policy_result=verified_policy)
        self.assertIn("policy", ranked[0]["score_breakdown"])
        self.assertEqual(ranked[0]["policy_eligibility_status"], "Verified")

    def test_custom_weights_override_presets(self) -> None:
        ranked = self.agent.rank_flights(
            SAMPLE_FLIGHTS,
            custom_weights={"price": 0.1, "duration": 0.7, "stops": 0.1, "arrival": 0.1},
        )
        self.assertEqual(ranked[0]["ranking_method"], "Custom weighted ranking")
        self.assertEqual(ranked[0]["priority"], ["Custom Weights"])
        self.assertAlmostEqual(ranked[0]["priority_weights"]["duration"], 0.7, places=5)

    def test_invalid_flights_are_isolated_with_ranking_error(self) -> None:
        flights = [
            {"airline": "Good", "flight_number": "G1", "price": 7000, "duration": 120, "stops": 0},
            {"airline": "ZeroPrice", "flight_number": "B1", "price": 0, "duration": 120, "stops": 0},
            {"airline": "NegStops", "flight_number": "B2", "price": 7000, "duration": 120, "stops": -1},
            {"airline": "NaNDur", "flight_number": "B3", "price": 7000, "duration": math.nan, "stops": 0},
            {"airline": "BadWait", "flight_number": "B4", "price": 7000, "duration": 120, "stops": 1, "waiting_time": -5},
            "not-a-dict",
        ]
        ranked = self.agent.rank_flights(flights, "Balanced Option")
        self.assertEqual(len(ranked), 6)
        self.assertEqual(ranked[0]["flight_number"], "G1")
        self.assertEqual(ranked[0]["rank"], 1)
        for bad in ranked[1:]:
            self.assertIsNone(bad["score"])
            self.assertIn("ranking_error", bad)

    def test_unknown_priority_falls_back_to_balanced_option(self) -> None:
        ranked = self.agent.rank_flights(SAMPLE_FLIGHTS, selected_priorities=["NonExistent"])
        self.assertEqual(ranked[0]["priority"], ["Balanced Option"])


if __name__ == "__main__":
    unittest.main()
