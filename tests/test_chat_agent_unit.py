"""Automated unit tests for the AeroGuard AI RecoveryChatAgent."""

from __future__ import annotations

import unittest

from agents.chat_agent import RecoveryChatAgent


SAMPLE_CASE = {
    "Case ID": "AG-2026122001",
    "Departure": "DEL",
    "Destination": "BOM",
    "Date": "2026-12-20",
    "Disruption": "Flight Cancelled by Airline",
    "Disrupted Airline": "IndiGo",
    "Priority": ["Lowest Ticket Price", "Balanced Option"],
    "Status": "Analyzed · Awaiting Approval",
    "Booking Authorized": False,
    "Recommended": {
        "rank": 1,
        "airline": "Akasa Air",
        "flight_code": "QP1846",
        "route": "2026-12-20 08:00 → 2026-12-20 10:05",
        "duration_label": "2h 05m",
        "stops": 0,
        "price_inr": 6500,
        "score": 96.5,
        "score_breakdown": {"price": 50.0, "duration": 25.0, "stops": 12.5, "arrival": 9.0},
        "recommendation_reason": "Ranked #1 based on Lowest Ticket Price and Balanced Option.",
        "validation_status": "PASS",
    },
    "Alternatives": [
        {
            "rank": 2,
            "airline": "IndiGo",
            "flight_code": "6E202",
            "route": "2026-12-20 11:00 → 2026-12-20 15:30",
            "duration_label": "4h 30m",
            "stops": 1,
            "price_inr": 7400,
            "score": 68.0,
            "validation_status": "WARNING",
        }
    ],
    "Validation": {
        "valid": True,
        "status": "WARNING",
        "errors": [],
        "warnings": [
            "Flight 2: Tight connection (55 min < 90 min reference MCT for DEL).",
            "Search results do not confirm live seat inventory or bookable fares.",
        ],
        "booking_authorized": False,
    },
}


class TestRecoveryChatAgent(unittest.TestCase):
    """Verify chat intents, policy citations, follow-ups, and anti-fabrication safeguards."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.agent = RecoveryChatAgent()

    def test_disruption_intake_asks_clarifying_questions(self) -> None:
        res = self.agent.respond("My IndiGo flight was cancelled and I missed my connecting flight")
        self.assertEqual(res["intent"], "disruption_intake")
        self.assertTrue(res["follow_up_questions"])
        self.assertFalse(res["booking_confirmed"])

    def test_explain_alternatives_lists_ranked_options(self) -> None:
        res = self.agent.respond("Show me the alternative flights", case=SAMPLE_CASE)
        self.assertEqual(res["intent"], "explain_alternatives")
        self.assertIn("QP1846", res["reply"])
        self.assertIn("6E202", res["reply"])
        self.assertFalse(res["booking_confirmed"])

    def test_explain_ranking_includes_score_breakdown(self) -> None:
        res = self.agent.respond("Why was this flight ranked #1?", case=SAMPLE_CASE)
        self.assertEqual(res["intent"], "explain_ranking")
        self.assertIn("96.5/100", res["reply"])
        self.assertIn("Price: 50.00", res["reply"])
        self.assertIn("6E202", res["reply"])

    def test_policy_question_uses_retrieved_evidence_and_citations(self) -> None:
        res = self.agent.respond("Am I eligible for a refund after cancellation?", case=SAMPLE_CASE)
        self.assertEqual(res["intent"], "policy_question")
        self.assertTrue(res["citations"])
        self.assertIn("Generated explanation based strictly on retrieved policy excerpts", res["reply"])
        self.assertFalse(res["booking_confirmed"])

    def test_validation_question_explains_mct_warning(self) -> None:
        res = self.agent.respond("What does validation say about MCT?", case=SAMPLE_CASE)
        self.assertEqual(res["intent"], "validation_check")
        self.assertIn("WARNING", res["reply"])
        self.assertIn("Tight connection", res["reply"])

    def test_approval_guidance_pending_and_already_approved(self) -> None:
        res_pending = self.agent.respond("Guide me through approval", case=SAMPLE_CASE)
        self.assertEqual(res_pending["intent"], "approval_guidance")
        self.assertIn("QP1846", res_pending["reply"])
        self.assertIn("never places an automated airline booking", res_pending["reply"])

        approved_case = {**SAMPLE_CASE, "Status": "Recovered"}
        res_done = self.agent.respond("How do I approve this?", case=approved_case)
        self.assertIn("already marked as approved", res_done["reply"])
        self.assertFalse(res_done["booking_confirmed"])

    def test_booking_safeguard_never_fabricates_confirmation(self) -> None:
        res = self.agent.respond("Please confirm booking and issue my ticket now", case=SAMPLE_CASE)
        self.assertEqual(res["intent"], "booking_safeguard")
        self.assertFalse(res["booking_confirmed"])
        self.assertIn("No booking has been confirmed", res["reply"])

    def test_empty_message_returns_helpful_prompt(self) -> None:
        res = self.agent.respond("   ", case=None)
        self.assertEqual(res["intent"], "general_help")
        self.assertFalse(res["booking_confirmed"])


if __name__ == "__main__":
    unittest.main()
