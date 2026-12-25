"""Automated unit tests for the AeroGuard AI LangGraph workflow and nodes."""

from __future__ import annotations

import unittest
from unittest.mock import patch

from langgraph.checkpoint.memory import MemorySaver

import dashboard_integration
from graph.workflow import build_workflow


SAMPLE_SEARCH_FLIGHTS = [
    {
        "airline": "Akasa Air",
        "flight_number": "QP1846",
        "departure": "2026-12-20 08:00",
        "arrival": "2026-12-20 10:05",
        "duration": 125,
        "stops": 0,
        "price": 6500,
    },
    {
        "airline": "IndiGo",
        "flight_number": "6E402 / 6E409",
        "departure": "2026-12-20 09:00",
        "arrival": "2026-12-20 14:30",
        "duration": 330,
        "stops": 1,
        "price": 7100,
        "layovers": [{"id": "XYZ", "duration": 50}],
    },
]


class TestLangGraphWorkflow(unittest.TestCase):
    """Verify state management, conditional routing, retries, trace, and safeguards."""

    def test_full_workflow_end_to_end_with_mocked_flight_api(self) -> None:
        mock_response = {"success": True, "flights": SAMPLE_SEARCH_FLIGHTS, "total_results": 2}
        with patch("graph.nodes.search_flights", return_value=mock_response) as mock_search:
            app = build_workflow()
            result = app.invoke(
                {
                    "origin": "Mumbai",
                    "destination": "Hyderabad",
                    "departure_date": "2026-12-20",
                    "selected_priorities": ["Lowest Ticket Price", "Balanced Option"],
                    "selected_policy_questions": ["Am I eligible for a refund after cancellation?"],
                    "disrupted_airline": "IndiGo",
                    "disruption_type": "airline_cancellation",
                    "mct_minutes": 75,
                    "retry_backoff_seconds": 0.0,
                }
            )

        mock_search.assert_called_once_with("BOM", "HYD", "2026-12-20")
        self.assertTrue(result["success"])
        self.assertEqual(result["origin_code"], "BOM")
        self.assertEqual(result["destination_code"], "HYD")
        self.assertEqual(result["search_attempts"], 1)
        self.assertTrue(result["human_approval_required"])
        self.assertFalse(result["booking_authorized"])
        self.assertEqual(result["approval_status"], "pending")

        trace = result["execution_trace"]
        self.assertEqual(len(trace), 6)
        self.assertEqual(
            [item["agent"] for item in trace],
            [
                "01 | Airport Identification",
                "02 | Flight Search Agent",
                "03 | Policy Retrieval Agent",
                "04 | Decision Agent",
                "05 | Validation Agent",
                "06 | Recovery Report",
            ],
        )

        report = result["recovery_report"]
        self.assertEqual(report["recommended_flight"]["flight_number"], "QP1846")
        self.assertEqual(report["validation"]["status"], "WARNING")
        self.assertTrue(report["policy_references"])

    def test_same_origin_and_destination_stops_at_airport_stage(self) -> None:
        with patch("graph.nodes.search_flights") as mock_search:
            app = build_workflow()
            result = app.invoke(
                {
                    "origin": "BOM",
                    "destination": "Mumbai",
                    "departure_date": "2026-12-20",
                }
            )

        mock_search.assert_not_called()
        self.assertFalse(result["success"])
        self.assertEqual(result["failed_stage"], "Airport Identification")
        self.assertEqual(len(result["execution_trace"]), 1)

    def test_invalid_departure_date_fails_without_calling_api(self) -> None:
        with patch("graph.nodes.search_flights") as mock_search:
            app = build_workflow()
            result = app.invoke(
                {
                    "origin": "DEL",
                    "destination": "BOM",
                    "departure_date": "20-12-2026",
                }
            )

        mock_search.assert_not_called()
        self.assertFalse(result["success"])
        self.assertEqual(result["failed_stage"], "Flight Search")
        self.assertEqual(result["search_attempts"], 0)

    def test_transient_flight_search_error_retries_and_succeeds(self) -> None:
        side_effects = [
            {"success": False, "error": "HTTPSConnectionPool: Read timed out."},
            {"success": True, "flights": SAMPLE_SEARCH_FLIGHTS[:1], "total_results": 1},
        ]
        with patch("graph.nodes.search_flights", side_effect=side_effects) as mock_search:
            app = build_workflow()
            result = app.invoke(
                {
                    "origin": "DEL",
                    "destination": "BOM",
                    "departure_date": "2026-12-20",
                    "max_search_retries": 2,
                    "retry_backoff_seconds": 0.0,
                    "selected_policy_questions": ["What are my rights?"],
                }
            )

        self.assertEqual(mock_search.call_count, 2)
        self.assertTrue(result["success"])
        self.assertEqual(result["search_attempts"], 2)

    def test_non_transient_api_error_does_not_retry(self) -> None:
        with patch(
            "graph.nodes.search_flights",
            return_value={"success": False, "error": "Invalid API key."},
        ) as mock_search:
            app = build_workflow()
            result = app.invoke(
                {
                    "origin": "DEL",
                    "destination": "BOM",
                    "departure_date": "2026-12-20",
                    "max_search_retries": 3,
                    "retry_backoff_seconds": 0.0,
                }
            )

        self.assertEqual(mock_search.call_count, 1)
        self.assertFalse(result["success"])
        self.assertEqual(result["failed_stage"], "Flight Search")
        self.assertEqual(result["search_attempts"], 1)

    def test_all_invalid_flights_stop_at_decision_stage(self) -> None:
        bad_flights = [{"airline": "IndiGo", "flight_number": "6E1", "price": -50, "duration": 100, "stops": 0}]
        with patch(
            "graph.nodes.search_flights",
            return_value={"success": True, "flights": bad_flights, "total_results": 1},
        ):
            app = build_workflow()
            result = app.invoke(
                {
                    "origin": "DEL",
                    "destination": "BOM",
                    "departure_date": "2026-12-20",
                    "selected_policy_questions": ["Am I eligible for a refund?"],
                }
            )

        self.assertFalse(result["success"])
        self.assertEqual(result["failed_stage"], "Decision Making")
        self.assertNotIn("recovery_report", result)

    def test_fatal_validation_error_stops_before_report(self) -> None:
        bad_connection = [
            {
                "airline": "IndiGo",
                "flight_number": "6E1 / 6E2",
                "departure": "2026-12-20 08:00",
                "arrival": "2026-12-20 12:00",
                "price": 6500,
                "duration": 240,
                "stops": 1,
                "layovers": [{"id": "DEL", "duration": 0}],
            }
        ]
        with patch(
            "graph.nodes.search_flights",
            return_value={"success": True, "flights": bad_connection, "total_results": 1},
        ):
            app = build_workflow()
            result = app.invoke(
                {
                    "origin": "COK",
                    "destination": "BLR",
                    "departure_date": "2026-12-20",
                    "selected_policy_questions": ["What assistance should the airline provide?"],
                }
            )

        self.assertFalse(result["success"])
        self.assertEqual(result["failed_stage"], "Recommendation Validation")
        self.assertEqual(result["validation_result"]["status"], "FAIL")
        self.assertNotIn("recovery_report", result)

    def test_custom_weights_and_checkpointer_supported(self) -> None:
        with patch(
            "graph.nodes.search_flights",
            return_value={"success": True, "flights": SAMPLE_SEARCH_FLIGHTS, "total_results": 2},
        ):
            app = build_workflow(checkpointer=MemorySaver())
            result = app.invoke(
                {
                    "origin": "DEL",
                    "destination": "BOM",
                    "departure_date": "2026-12-20",
                    "custom_weights": {"price": 0.1, "duration": 0.7, "stops": 0.1, "arrival": 0.1},
                    "selected_policy_questions": ["Am I eligible for a refund?"],
                },
                config={"configurable": {"thread_id": "test-thread-1"}},
            )

        self.assertTrue(result["success"])
        self.assertTrue(result["recovery_report"]["custom_weights_applied"])
        self.assertEqual(
            result["recovery_report"]["recommended_flight"]["ranking_method"],
            "Custom weighted ranking",
        )

    def test_dashboard_integration_execute_recovery_passes_mct_and_weights(self) -> None:
        with patch(
            "graph.nodes.search_flights",
            return_value={"success": True, "flights": SAMPLE_SEARCH_FLIGHTS, "total_results": 2},
        ):
            result = dashboard_integration.execute_recovery(
                origin="Mumbai",
                destination="Hyderabad",
                departure_date="2026-12-20",
                selected_priorities=["Balanced Option"],
                mct_minutes=90,
                custom_weights={"price": 0.5, "duration": 0.5, "stops": 0.0, "arrival": 0.0},
            )

        self.assertTrue(result["success"])
        self.assertEqual(result["recovery_report"]["mct_minutes_configured"], 90)
        self.assertTrue(result["recovery_report"]["custom_weights_applied"])


if __name__ == "__main__":
    unittest.main()
