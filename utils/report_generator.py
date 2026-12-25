"""Exportable recovery report builders and analytics utilities for AeroGuard AI."""

from __future__ import annotations

import csv
import io
import json
from typing import Any

from utils.ranking import compare_top_alternatives, format_fare_inr, summarize_score_breakdown


def generate_case_markdown(case: dict[str, Any]) -> str:
    """Generate a structured Markdown recovery report for a single case."""
    rec = case.get("Recommended") or {}
    alts = case.get("Alternatives") or []
    all_flights = ([rec] if rec else []) + list(alts)
    policy = case.get("Policy") or {}
    validation = case.get("Validation") or {}

    lines: list[str] = [
        f"# AeroGuard AI Recovery Report — {case.get('Case ID', 'N/A')}",
        "",
        "## Case Overview",
        f"- **Created At:** {case.get('Created At', 'N/A')}",
        f"- **Passenger:** {case.get('Passenger', 'N/A')}",
        f"- **Booking Reference (PNR):** {case.get('Booking Reference') or 'Not provided'}",
        f"- **Route:** {case.get('Departure', 'N/A')} ({case.get('Departure City', '')}) → "
        f"{case.get('Destination', 'N/A')} ({case.get('Destination City', '')})",
        f"- **Disrupted Flight:** {case.get('Flight', 'N/A')} | **Date:** {case.get('Date', 'N/A')}",
        f"- **Disruption:** {case.get('Disruption', 'N/A')}",
        f"- **Selected Priorities:** {', '.join(case.get('Priority') or ['Balanced Option'])}",
        f"- **Case Status:** {case.get('Status', 'N/A')}",
        f"- **Booking Authorized:** {bool(case.get('Booking Authorized', False))} (AI recommendation only — not a confirmed reservation)",
        "",
        "## Top Recommended Option",
    ]

    if rec:
        lines.extend(
            [
                f"- **Airline & Flight:** {rec.get('airline', 'N/A')} {rec.get('flight_code', 'N/A')}",
                f"- **Schedule:** {rec.get('route', 'N/A')}",
                f"- **Duration & Stops:** {rec.get('duration_label', 'N/A')} · {rec.get('stops', 0)} stop(s)",
                f"- **Search Fare:** {format_fare_inr(rec.get('price_inr', rec.get('price')))} *(search result only; not confirmed)*",
                f"- **AI Score:** {rec.get('score', 'N/A')}/100",
                f"- **Score Breakdown:** {summarize_score_breakdown(rec.get('score_breakdown'))}",
                f"- **Validation Status:** {rec.get('validation_status', 'REVIEW REQUIRED')}",
            ]
        )
        if rec.get("recommendation_reason"):
            lines.append(f"- **Rationale:** {rec['recommendation_reason']}")
    else:
        lines.append("- No recommended flight available.")

    comp_rows = compare_top_alternatives(all_flights)
    if comp_rows:
        lines.extend(
            [
                "",
                "## Ranked Alternatives Comparison",
                "| Rank | Airline | Flight | Duration | Stops | Search Fare | Score | Validation |",
                "| --- | --- | --- | --- | --- | --- | --- | --- |",
            ]
        )
        for row in comp_rows:
            lines.append(
                f"| #{row['rank']} | {row['airline']} | {row['flight_code']} | "
                f"{row['duration_label']} | {row['stops']} | {row['fare_label']} | "
                f"{row['score']} | {row['validation_status']} |"
            )

    lines.extend(
        [
            "",
            "## Validation Summary",
            f"- **Overall Status:** {validation.get('status', 'REVIEW REQUIRED')} (valid={validation.get('valid', False)})",
        ]
    )
    for err in validation.get("errors") or []:
        lines.append(f"- **ERROR:** {err}")
    for warn in validation.get("warnings") or []:
        lines.append(f"- **WARNING:** {warn}")

    lines.extend(
        [
            "",
            "## Policy Evidence & Citations",
            f"- **Retrieval Status:** {'Retrieved' if policy.get('success') else 'No successful retrieval'}",
        ]
    )
    if policy.get("generated_explanation"):
        lines.extend(["", policy["generated_explanation"]])
    for url in policy.get("official_urls") or []:
        lines.append(f"- Official Source: {url}")

    return "\n".join(lines) + "\n"


def generate_case_json(case: dict[str, Any]) -> str:
    """Serialize a recovery case cleanly to pretty-printed JSON."""
    return json.dumps(case, indent=2, default=str, ensure_ascii=False)


def generate_cases_csv(cases: list[dict[str, Any]]) -> str:
    """Export multiple recovery cases as a clean CSV table."""
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        [
            "Case ID",
            "Created At",
            "Passenger",
            "Flight",
            "Route",
            "Disruption",
            "Recommended Flight",
            "AI Score",
            "Search Fare INR",
            "Validation Status",
            "Case Status",
            "Booking Authorized",
        ]
    )
    for case in cases:
        rec = case.get("Recommended") or {}
        val = case.get("Validation") or {}
        writer.writerow(
            [
                case.get("Case ID", ""),
                case.get("Created At", ""),
                case.get("Passenger", ""),
                case.get("Flight", ""),
                f"{case.get('Departure', '')}-{case.get('Destination', '')}",
                case.get("Disruption", ""),
                rec.get("flight_code", ""),
                rec.get("score", ""),
                rec.get("price_inr", ""),
                val.get("status", rec.get("validation_status", "")),
                case.get("Status", ""),
                bool(case.get("Booking Authorized", False)),
            ]
        )
    return buf.getvalue()


def compute_recovery_analytics(cases: list[dict[str, Any]]) -> dict[str, Any]:
    """Compute honest aggregate analytics across recorded recovery cases."""
    total_cases = len(cases)
    approved_cases = sum(1 for c in cases if c.get("Status") == "Recovered")
    awaiting_approval = total_cases - approved_cases

    scores: list[float] = []
    fares: list[float] = []
    disruption_counts: dict[str, int] = {}
    validation_counts: dict[str, int] = {}
    total_options = 0

    for case in cases:
        rec = case.get("Recommended") or {}
        alts = case.get("Alternatives") or []
        total_options += (1 if rec else 0) + len(alts)

        score = rec.get("score")
        if isinstance(score, (int, float)):
            scores.append(float(score))

        fare = rec.get("price_inr")
        if isinstance(fare, (int, float)):
            fares.append(float(fare))

        disruption = str(case.get("Disruption") or "Unknown")
        disruption_counts[disruption] = disruption_counts.get(disruption, 0) + 1

        val_status = str((case.get("Validation") or {}).get("status") or "REVIEW REQUIRED")
        validation_counts[val_status] = validation_counts.get(val_status, 0) + 1

    return {
        "total_cases": total_cases,
        "approved_cases": approved_cases,
        "awaiting_approval": awaiting_approval,
        "total_options_evaluated": total_options,
        "avg_ai_score": round(sum(scores) / len(scores), 2) if scores else None,
        "avg_search_fare_inr": round(sum(fares) / len(fares), 2) if fares else None,
        "disruption_counts": disruption_counts,
        "validation_counts": validation_counts,
    }
