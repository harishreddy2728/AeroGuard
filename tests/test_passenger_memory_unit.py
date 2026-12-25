"""Automated unit tests for SQLite database and PassengerMemoryStore."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import dashboard_integration
from database.passenger_memory import PassengerMemoryStore


class TestPassengerMemoryStore(unittest.TestCase):
    """Verify consent enforcement, CRUD operations, validation, and LangGraph integration."""

    def setUp(self) -> None:
        self._tmp_dir = tempfile.TemporaryDirectory()
        self.db_path = Path(self._tmp_dir.name) / "test_aeroguard.db"
        self.store = PassengerMemoryStore(db_path=self.db_path)

    def tearDown(self) -> None:
        self._tmp_dir.cleanup()

    def test_save_rejected_without_consent(self) -> None:
        res = self.store.save_preferences(
            "alice@example.com",
            consent_granted=False,
            passenger_name="Alice",
            preferred_airlines=["IndiGo"],
            max_budget=8000,
        )
        self.assertFalse(res["saved"])
        self.assertIn("consent", res["error"].lower())
        self.assertIsNone(self.store.get_preferences("alice@example.com"))
        self.assertEqual(self.store.list_profiles(), [])

    def test_save_get_list_update_and_delete_with_consent(self) -> None:
        save_res = self.store.save_preferences(
            "Bob@Example.com",
            consent_granted=True,
            passenger_name="Bob",
            email="Bob@Example.com",
            preferred_airlines="IndiGo, Akasa Air",
            preferred_departure_window="morning",
            max_budget=9500,
            max_layovers=1,
            preferred_cabin="Premium Economy",
            accessibility_requirements="Wheelchair assistance",
        )
        self.assertTrue(save_res["saved"])

        fetched = self.store.get_preferences("bob@example.com")
        self.assertIsNotNone(fetched)
        self.assertEqual(fetched["preferred_airlines"], ["IndiGo", "Akasa Air"])
        self.assertEqual(fetched["preferred_departure_window"], "morning")
        self.assertEqual(fetched["max_budget"], 9500.0)
        self.assertEqual(fetched["max_layovers"], 1)
        self.assertEqual(fetched["preferred_cabin"], "Premium Economy")
        self.assertEqual(fetched["accessibility_requirements"], "Wheelchair assistance")

        profiles = self.store.list_profiles()
        self.assertEqual(len(profiles), 1)

        upd_res = self.store.update_preferences(
            "bob@example.com",
            {"max_budget": 7500, "max_layovers": 0},
        )
        self.assertTrue(upd_res["updated"])
        self.assertEqual(upd_res["preferences"]["max_budget"], 7500.0)
        self.assertEqual(upd_res["preferences"]["max_layovers"], 0)

        deleted = self.store.delete_preferences("bob@example.com")
        self.assertTrue(deleted)
        self.assertIsNone(self.store.get_preferences("bob@example.com"))
        self.assertFalse(self.store.delete_preferences("bob@example.com"))

    def test_withdrawing_consent_via_update_deletes_profile(self) -> None:
        self.store.save_preferences("carol@example.com", consent_granted=True, passenger_name="Carol")
        self.assertIsNotNone(self.store.get_preferences("carol@example.com"))

        res = self.store.update_preferences("carol@example.com", {"consent_granted": False})
        self.assertTrue(res["updated"])
        self.assertTrue(res["deleted"])
        self.assertIsNone(self.store.get_preferences("carol@example.com"))

    def test_validation_rejects_invalid_budget_layovers_window_and_cabin(self) -> None:
        with self.assertRaises(ValueError):
            self.store.save_preferences("a@b.com", consent_granted=True, max_budget=-100)
        with self.assertRaises(ValueError):
            self.store.save_preferences("a@b.com", consent_granted=True, max_layovers=-1)
        with self.assertRaises(ValueError):
            self.store.save_preferences("a@b.com", consent_granted=True, preferred_departure_window="midnight")
        with self.assertRaises(ValueError):
            self.store.save_preferences("a@b.com", consent_granted=True, preferred_cabin="Cargo")

    def test_stored_preferences_integrate_with_langgraph_decision(self) -> None:
        self.store.save_preferences(
            "dana@example.com",
            consent_granted=True,
            preferred_airlines=["Akasa Air"],
            preferred_departure_window="morning",
            max_budget=7500,
            max_layovers=0,
        )
        decision_prefs = PassengerMemoryStore.to_decision_preferences(
            self.store.get_preferences("dana@example.com")
        )
        sample_flights = [
            {
                "airline": "IndiGo",
                "flight_number": "6E1",
                "departure": "2026-12-20 22:00",
                "arrival": "2026-12-21 01:00",
                "duration": 180,
                "stops": 1,
                "price": 7400,
            },
            {
                "airline": "Akasa Air",
                "flight_number": "QP1",
                "departure": "2026-12-20 08:30",
                "arrival": "2026-12-20 10:30",
                "duration": 120,
                "stops": 0,
                "price": 7500,
            },
            {
                "airline": "Air India",
                "flight_number": "AI1",
                "departure": "2026-12-20 14:00",
                "arrival": "2026-12-20 16:30",
                "duration": 150,
                "stops": 0,
                "price": 11000,
            },
        ]

        with patch(
            "graph.nodes.search_flights",
            return_value={"success": True, "flights": sample_flights, "total_results": 3},
        ):
            result = dashboard_integration.execute_recovery(
                origin="DEL",
                destination="BOM",
                departure_date="2026-12-20",
                selected_priorities=["Balanced Option"],
                passenger_preferences=decision_prefs,
            )

        self.assertTrue(result["success"])
        recommended = result["recovery_report"]["recommended_flight"]
        self.assertEqual(recommended["flight_number"], "QP1")
        self.assertIn("preferences", recommended["score_breakdown"])


if __name__ == "__main__":
    unittest.main()
