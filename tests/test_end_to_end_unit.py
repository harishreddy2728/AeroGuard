"""End-to-end integration tests and Streamlit AppTest smoke verification for AeroGuard AI."""

from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from streamlit.testing.v1 import AppTest

import dashboard_integration
from agents.chat_agent import RecoveryChatAgent
from database.approval_manager import ApprovalManager
from database.passenger_memory import PassengerMemoryStore
from tools.email_tool import EmailNotificationService
from utils.report_generator import (
    compute_recovery_analytics,
    generate_case_json,
    generate_case_markdown,
    generate_cases_csv,
)


class TestEndToEndRecoveryFlow(unittest.TestCase):
    """Exercise the complete multi-agent recovery flow end-to-end."""

    def setUp(self) -> None:
        self._tmp_dir = tempfile.TemporaryDirectory()
        self.db_path = Path(self._tmp_dir.name) / "e2e_aeroguard.db"
        self.memory = PassengerMemoryStore(db_path=self.db_path)
        self.approvals = ApprovalManager(db_path=self.db_path)
        self.chat = RecoveryChatAgent()

    def tearDown(self) -> None:
        self._tmp_dir.cleanup()

    def test_complete_recovery_journey_with_safeguards_and_exports(self) -> None:
        # 1. Store consented passenger preferences
        pref_res = self.memory.save_preferences(
            "passenger@example.com",
            consent_granted=True,
            passenger_name="Aarav Mehta",
            email="passenger@example.com",
            preferred_airlines=["Akasa Air"],
            preferred_departure_window="morning",
            max_budget=8000,
            max_layovers=0,
            preferred_cabin="Economy",
            accessibility_requirements="Aisle seat",
        )
        self.assertTrue(pref_res["saved"])
        decision_prefs = PassengerMemoryStore.to_decision_preferences(
            self.memory.get_preferences("passenger@example.com")
        )

        # 2. Run LangGraph recovery workflow (with mocked SerpApi HTTP response)
        mock_serpapi_payload = {
            "best_flights": [
                {
                    "flights": [
                        {
                            "airline": "Akasa Air",
                            "flight_number": "QP1846",
                            "departure_airport": {"id": "DEL", "time": "2026-12-20 08:30"},
                            "arrival_airport": {"id": "BOM", "time": "2026-12-20 10:40"},
                            "duration": 130,
                        }
                    ],
                    "total_duration": 130,
                    "price": 6500,
                    "layovers": [],
                },
                {
                    "flights": [
                        {
                            "airline": "IndiGo",
                            "flight_number": "6E401",
                            "departure_airport": {"id": "DEL", "time": "2026-12-20 21:00"},
                            "arrival_airport": {"id": "BLR", "time": "2026-12-20 23:40"},
                            "duration": 160,
                        },
                        {
                            "airline": "IndiGo",
                            "flight_number": "6E402",
                            "departure_airport": {"id": "BLR", "time": "2026-12-21 00:30"},
                            "arrival_airport": {"id": "BOM", "time": "2026-12-21 02:10"},
                            "duration": 100,
                        },
                    ],
                    "total_duration": 310,
                    "price": 7900,
                    "layovers": [{"id": "BLR", "duration": 50}],
                },
            ],
            "other_flights": [],
        }

        with patch(
            "agents.flight_agent.fetch_google_flights",
            return_value={"success": True, "data": mock_serpapi_payload},
        ):
            workflow_result = dashboard_integration.execute_recovery(
                origin="Delhi",
                destination="Mumbai",
                departure_date="2026-12-20",
                selected_priorities=["Balanced Option", "Lowest Ticket Price"],
                selected_policy_questions=["Am I eligible for a refund after cancellation?"],
                disrupted_airline="IndiGo",
                disruption_type="airline_cancellation",
                mct_minutes=75,
                passenger_preferences=decision_prefs,
            )

        self.assertTrue(workflow_result["success"])
        report = workflow_result["recovery_report"]
        self.assertEqual(len(workflow_result["execution_trace"]), 6)
        self.assertFalse(workflow_result["booking_authorized"])

        rec_raw = report["recommended_flight"]
        self.assertEqual(rec_raw["flight_number"], "QP1846")
        self.assertFalse(rec_raw["is_bookable_confirmed"])

        # Adapt to dashboard case schema
        case_data = {
            "Case ID": "AG-E2E-001",
            "Created At": "2026-12-20 06:00",
            "Passenger": "Aarav Mehta",
            "Email": "passenger@example.com",
            "Booking Reference": "PNR99X",
            "Departure": workflow_result["origin_code"],
            "Departure City": workflow_result["origin_name"],
            "Destination": workflow_result["destination_code"],
            "Destination City": workflow_result["destination_name"],
            "Flight": "6E101",
            "Date": "2026-12-20",
            "Disruption": "Flight Cancelled by Airline",
            "Disrupted Airline": "IndiGo",
            "Priority": ["Balanced Option", "Lowest Ticket Price"],
            "Status": "Analyzed · Awaiting Approval",
            "Booking Authorized": False,
            "Recommended": {
                **rec_raw,
                "flight_code": rec_raw["flight_number"],
                "route": f"{rec_raw['departure']} → {rec_raw['arrival']}",
                "duration_label": "2h 10m",
                "duration_min": rec_raw["duration"],
                "price_inr": rec_raw["price"],
                "validation_status": "PASS",
            },
            "Alternatives": report["alternative_flights"],
            "Policy": workflow_result["policy_result"],
            "Validation": workflow_result["validation_result"],
        }

        # 3. Chat Assistant queries
        rank_chat = self.chat.respond("Why was this flight ranked #1?", case=case_data)
        self.assertIn("QP1846", rank_chat["reply"])
        policy_chat = self.chat.respond("Am I eligible for a refund?", case=case_data)
        self.assertTrue(policy_chat["citations"])
        book_chat = self.chat.respond("Confirm booking right now", case=case_data)
        self.assertFalse(book_chat["booking_confirmed"])

        # 4. Pre-approval recheck & human approval + duplicate prevention
        recheck = self.approvals.recheck_before_approval(
            case_data,
            case_data["Recommended"],
            mct_minutes=75,
        )
        self.assertTrue(recheck["safe_to_approve"])
        self.assertFalse(recheck["booking_authorized"])

        approval = self.approvals.record_approval(
            case_data["Case ID"],
            case_data["Recommended"],
            explicit_confirmation=True,
            passenger_key=case_data["Email"],
        )
        self.assertTrue(approval["approved"])
        self.assertFalse(approval["booking_authorized"])

        dup = self.approvals.record_approval(
            case_data["Case ID"],
            case_data["Recommended"],
            explicit_confirmation=True,
        )
        self.assertFalse(dup["approved"])
        self.assertTrue(dup["duplicate"])

        case_data["Status"] = "Recovered"

        # 5. Email notification safeguard & mocked SMTP send
        email_svc = EmailNotificationService(
            host="smtp.example.com",
            port=587,
            username="ops@example.com",
            password="secret",
            sender="ops@example.com",
        )
        with patch("tools.email_tool.smtplib.SMTP"):
            rec_mail = email_svc.send_recovery_recommendation(case_data["Email"], case_data)
            app_mail = email_svc.send_approval_status(case_data["Email"], approval["approval"])
        self.assertTrue(rec_mail["sent"])
        self.assertTrue(app_mail["sent"])

        refused_booking_mail = email_svc.send_booking_status(
            case_data["Email"], {"case_id": "AG-E2E-001", "booking_confirmed": False}
        )
        self.assertFalse(refused_booking_mail["sent"])

        # 6. Exportable reports & analytics
        md = generate_case_markdown(case_data)
        self.assertIn("QP1846", md)
        self.assertIn("not a confirmed reservation", md)
        self.assertIn("AG-E2E-001", generate_case_json(case_data))
        self.assertIn("AG-E2E-001", generate_cases_csv([case_data]))
        analytics = compute_recovery_analytics([case_data])
        self.assertEqual(analytics["approved_cases"], 1)


class TestStreamlitAppSmoke(unittest.TestCase):
    """Verify the Streamlit application boots cleanly to unified login and portals."""

    def test_app_boots_to_login_and_navigates_pages(self) -> None:
        app_path = str(Path(__file__).resolve().parents[1] / "app.py")
        with tempfile.TemporaryDirectory() as tmp_dir, patch.dict(
            os.environ,
            {
                "AEROGUARD_DB_PATH": str(Path(tmp_dir) / "smoke.db"),
                "AEROGUARD_PASSWORD": "test-password",
            },
            clear=False,
        ):
            at = AppTest.from_file(app_path, default_timeout=25)
            at.run()
            self.assertFalse(at.exception)

            from auth.auth_manager import AuthManager

            auth = AuthManager(db_path=Path(tmp_dir) / "smoke.db")
            auth.ensure_bootstrap_accounts()
            ops_res = auth.authenticate("ops", "test-password")
            at.session_state["authenticated"] = True
            at.session_state["auth_user"] = ops_res["user"]
            at.session_state["post_login_cinematic"] = False

            with patch("providers.opensky_provider.requests.get") as mock_sky, patch(
                "providers.weather_provider.requests.get", side_effect=Exception("offline smoke")
            ):
                mock_sky.return_value.status_code = 200
                mock_sky.return_value.headers = {}
                mock_sky.return_value.raise_for_status.return_value = None
                mock_sky.return_value.json.return_value = {"time": 1700000100, "states": []}

                for page_name in ("Dashboard", "Global Flights", "Airports", "AI Recovery", "Reports", "Settings"):
                    at.session_state["page"] = page_name
                    at.run()
                    self.assertFalse(at.exception, f"Exception on page {page_name}: {at.exception}")


if __name__ == "__main__":
    unittest.main()
