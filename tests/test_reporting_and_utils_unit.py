"""Automated unit tests for ranking utilities, report export, and dashboard analytics."""

from __future__ import annotations

import csv
import io
import json
import unittest

from utils.ranking import (
    compare_top_alternatives,
    format_duration_minutes,
    format_fare_inr,
    summarize_score_breakdown,
)
from utils.report_generator import (
    compute_recovery_analytics,
    generate_case_json,
    generate_case_markdown,
    generate_cases_csv,
)


SAMPLE_CASES = [
    {
        "Case ID": "AG-101",
        "Created At": "2026-12-20 09:00",
        "Passenger": "Alice",
        "Booking Reference": "PNR123",
        "Departure": "DEL",
        "Departure City": "Delhi",
        "Destination": "BOM",
        "Destination City": "Mumbai",
        "Flight": "6E101",
        "Date": "2026-12-20",
        "Disruption": "Flight Cancelled by Airline",
        "Priority": ["Lowest Ticket Price"],
        "Status": "Recovered",
        "Booking Authorized": False,
        "Recommended": {
            "rank": 1,
            "airline": "Akasa Air",
            "flight_code": "QP1846",
            "route": "2026-12-20 08:00 → 2026-12-20 10:05",
            "duration_label": "2h 05m",
            "stops": 0,
            "price_inr": 6500,
            "score": 96.0,
            "score_breakdown": {"price": 62.0, "duration": 20.0, "stops": 10.0, "arrival": 4.0},
            "validation_status": "PASS",
            "recommendation_reason": "Cheapest nonstop option.",
        },
        "Alternatives": [
            {
                "rank": 2,
                "airline": "IndiGo",
                "flight_code": "6E202",
                "duration_label": "2h 30m",
                "stops": 1,
                "price_inr": 7800,
                "score": 68.0,
                "validation_status": "WARNING",
            }
        ],
        "Validation": {
            "valid": True,
            "status": "REVIEW REQUIRED",
            "errors": [],
            "warnings": ["Human approval is required before booking."],
        },
        "Policy": {
            "success": True,
            "generated_explanation": "Generated explanation based strictly on retrieved excerpts.",
            "official_urls": ["https://www.dgca.gov.in/"],
        },
    },
    {
        "Case ID": "AG-102",
        "Created At": "2026-12-20 11:00",
        "Passenger": "Bob",
        "Departure": "BLR",
        "Destination": "HYD",
        "Flight": "AI505",
        "Date": "2026-12-20",
        "Disruption": "Missed Connecting Flight",
        "Status": "Analyzed · Awaiting Approval",
        "Booking Authorized": False,
        "Recommended": {
            "rank": 1,
            "airline": "IndiGo",
            "flight_code": "6E404",
            "price_inr": 4500,
            "score": 88.0,
            "validation_status": "PASS",
        },
        "Alternatives": [],
        "Validation": {"valid": True, "status": "PASS"},
    },
]


class TestRankingAndReportUtilities(unittest.TestCase):
    """Verify formatting, Markdown/JSON/CSV exports, and aggregate analytics."""

    def test_ranking_formatters_handle_valid_and_missing_values(self) -> None:
        self.assertEqual(format_duration_minutes(125), "2h 05m")
        self.assertEqual(format_duration_minutes("bad"), "Unavailable")
        self.assertEqual(format_fare_inr(6500), "₹6,500")
        self.assertEqual(format_fare_inr(None), "Not returned")
        summary = summarize_score_breakdown({"price": 50.0, "waiting_time": 8.5})
        self.assertIn("Price: 50.00", summary)
        self.assertIn("Waiting Time: 8.50", summary)
        self.assertEqual(len(compare_top_alternatives(SAMPLE_CASES[0]["Alternatives"])), 1)

    def test_markdown_and_json_export_contain_key_sections_and_disclaimer(self) -> None:
        md = generate_case_markdown(SAMPLE_CASES[0])
        self.assertIn("# AeroGuard AI Recovery Report — AG-101", md)
        self.assertIn("QP1846", md)
        self.assertIn("not a confirmed reservation", md)
        self.assertIn("https://www.dgca.gov.in/", md)

        parsed = json.loads(generate_case_json(SAMPLE_CASES[0]))
        self.assertEqual(parsed["Case ID"], "AG-101")
        self.assertFalse(parsed["Booking Authorized"])

    def test_csv_export_produces_valid_rows(self) -> None:
        csv_text = generate_cases_csv(SAMPLE_CASES)
        rows = list(csv.reader(io.StringIO(csv_text)))
        self.assertEqual(len(rows), 3)
        self.assertEqual(rows[1][0], "AG-101")
        self.assertEqual(rows[2][6], "6E404")

    def test_compute_recovery_analytics(self) -> None:
        analytics = compute_recovery_analytics(SAMPLE_CASES)
        self.assertEqual(analytics["total_cases"], 2)
        self.assertEqual(analytics["approved_cases"], 1)
        self.assertEqual(analytics["awaiting_approval"], 1)
        self.assertEqual(analytics["total_options_evaluated"], 3)
        self.assertEqual(analytics["avg_ai_score"], 92.0)
        self.assertEqual(analytics["avg_search_fare_inr"], 5500.0)
        self.assertEqual(analytics["validation_counts"]["PASS"], 1)
        self.assertEqual(analytics["validation_counts"]["REVIEW REQUIRED"], 1)


if __name__ == "__main__":
    unittest.main()
