"""Automated unit tests for ApprovalManager safeguards and EmailNotificationService."""

from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

from database.approval_manager import ApprovalManager
from tools.email_tool import EmailNotificationService


SAMPLE_FLIGHT = {
    "airline": "Akasa Air",
    "flight_code": "QP1846",
    "departure": "2026-12-20 08:00",
    "arrival": "2026-12-20 10:05",
    "duration_min": 125,
    "stops": 0,
    "price_inr": 6500,
    "validation_status": "PASS",
}

SAMPLE_CASE = {
    "Case ID": "AG-TEST-100",
    "Passenger": "Alice",
    "Email": "alice@example.com",
    "Departure": "DEL",
    "Destination": "BOM",
    "Date": "2026-12-20",
    "Recommended": SAMPLE_FLIGHT,
    "Policy": {
        "success": True,
        "verification_required": True,
        "retrieved_policies": [{"source": "india_passenger_rights.txt", "content": "DGCA policy"}],
    },
}


class TestApprovalManager(unittest.TestCase):
    """Verify explicit confirmation, duplicate-approval prevention, recheck, and booking safeguards."""

    def setUp(self) -> None:
        self._tmp_dir = tempfile.TemporaryDirectory()
        self.db_path = Path(self._tmp_dir.name) / "test_approvals.db"
        self.mgr = ApprovalManager(db_path=self.db_path)

    def tearDown(self) -> None:
        self._tmp_dir.cleanup()

    def test_requires_explicit_confirmation(self) -> None:
        res = self.mgr.record_approval(
            "AG-1",
            SAMPLE_FLIGHT,
            explicit_confirmation=False,
            passenger_key="alice@example.com",
        )
        self.assertFalse(res["approved"])
        self.assertIn("explicit", res["error"].lower())
        self.assertIsNone(self.mgr.get_approval("AG-1"))

    def test_blocks_failed_validation_flight(self) -> None:
        failed = {**SAMPLE_FLIGHT, "validation_status": "FAIL"}
        res = self.mgr.record_approval(
            "AG-2",
            failed,
            explicit_confirmation=True,
        )
        self.assertFalse(res["approved"])
        self.assertIn("failed validation", res["error"].lower())

    def test_records_approval_and_blocks_duplicate(self) -> None:
        first = self.mgr.record_approval(
            "AG-3",
            SAMPLE_FLIGHT,
            explicit_confirmation=True,
            passenger_key="alice@example.com",
            booking_api_authorized=True,  # Still blocked because no booking API exists
        )
        self.assertTrue(first["approved"])
        self.assertFalse(first["duplicate"])
        self.assertFalse(first["booking_authorized"])
        self.assertEqual(first["approval"]["selected_flight_number"], "QP1846")

        second = self.mgr.record_approval(
            "AG-3",
            SAMPLE_FLIGHT,
            explicit_confirmation=True,
            passenger_key="alice@example.com",
        )
        self.assertFalse(second["approved"])
        self.assertTrue(second["duplicate"])
        self.assertIn("duplicate approval blocked", second["error"].lower())

    def test_recheck_before_approval_validates_and_checks_search(self) -> None:
        mock_search = MagicMock(
            return_value={
                "success": True,
                "flights": [{"flight_number": "QP1846", "price": 6700}],
            }
        )
        res = self.mgr.recheck_before_approval(
            SAMPLE_CASE,
            SAMPLE_FLIGHT,
            flight_search_fn=mock_search,
            mct_minutes=75,
        )
        self.assertTrue(res["safe_to_approve"])
        self.assertFalse(res["booking_authorized"])
        self.assertTrue(res["live_recheck"]["attempted"])
        self.assertTrue(res["live_recheck"]["matched_in_search"])
        self.assertEqual(res["live_recheck"]["updated_fare"], 6700)


class TestEmailNotificationService(unittest.TestCase):
    """Verify SMTP configuration checks, mocked sends, and booking-confirmation safeguards."""

    def test_unconfigured_smtp_returns_safe_preview(self) -> None:
        with patch.dict(
            os.environ,
            {"SMTP_HOST": "", "SMTP_USER": "", "SMTP_PASSWORD": "", "SMTP_SENDER": ""},
            clear=False,
        ), patch("tools.email_tool.load_dotenv"):
            svc = EmailNotificationService()

        self.assertFalse(svc.is_configured())
        res = svc.send_recovery_recommendation("alice@example.com", SAMPLE_CASE)
        self.assertFalse(res["sent"])
        self.assertFalse(res["configured"])
        self.assertIn("preview", res)
        self.assertIn("No airline reservation", res["preview"]["body"])

    def test_invalid_recipient_rejected(self) -> None:
        svc = EmailNotificationService(
            host="smtp.example.com",
            port=587,
            username="user@example.com",
            password="secret",
            sender="noreply@example.com",
        )
        res = svc.send_email("not-an-email", "Subj", "Body")
        self.assertFalse(res["sent"])
        self.assertIn("Invalid recipient", res["error"])

    def test_send_email_via_mocked_smtp_tls(self) -> None:
        svc = EmailNotificationService(
            host="smtp.example.com",
            port=587,
            username="user@example.com",
            password="secret",
            sender="noreply@example.com",
            use_tls=True,
        )
        with patch("tools.email_tool.smtplib.SMTP") as mock_smtp:
            server_instance = mock_smtp.return_value.__enter__.return_value
            res = svc.send_approval_status(
                "alice@example.com",
                {
                    "case_id": "AG-3",
                    "selected_airline": "Akasa Air",
                    "selected_flight_number": "QP1846",
                    "search_fare": 6500,
                    "approval_status": "approved",
                    "approved_at": "2026-12-20T05:00:00Z",
                    "booking_authorized": False,
                },
            )

        self.assertTrue(res["sent"])
        server_instance.starttls.assert_called_once()
        server_instance.login.assert_called_once_with("user@example.com", "secret")
        server_instance.send_message.assert_called_once()

    def test_refuses_booking_confirmation_email_when_not_genuinely_confirmed(self) -> None:
        svc = EmailNotificationService(
            host="smtp.example.com",
            port=587,
            username="user@example.com",
            password="secret",
            sender="noreply@example.com",
        )
        res = svc.send_booking_status(
            "alice@example.com",
            {"case_id": "AG-3", "booking_confirmed": False},
        )
        self.assertFalse(res["sent"])
        self.assertIn("not genuinely confirmed", res["error"].lower())


if __name__ == "__main__":
    unittest.main()
