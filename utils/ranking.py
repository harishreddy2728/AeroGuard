"""Shared ranking formatting and comparison helpers for AeroGuard AI."""

from __future__ import annotations

from typing import Any


def format_duration_minutes(minutes: Any) -> str:
    """Convert numeric minutes into a compact hours/minutes string."""
    try:
        total = int(float(minutes))
    except (TypeError, ValueError):
        return "Unavailable"
    if total < 0:
        return "Unavailable"
    hrs, mins = divmod(total, 60)
    return f"{hrs}h {mins:02d}m"


def format_fare_inr(price: Any) -> str:
    """Format an INR fare cleanly without fabricating missing values."""
    if not isinstance(price, (int, float)):
        try:
            price = float(price)
        except (TypeError, ValueError):
            return "Not returned"
    return f"₹{price:,.0f}"


def summarize_score_breakdown(breakdown: dict[str, Any] | None) -> str:
    """Render a compact text summary of DecisionAgent score components."""
    if not isinstance(breakdown, dict) or not breakdown:
        return "No score breakdown available"

    parts = [
        f"{key.replace('_', ' ').title()}: {float(val):.2f}"
        for key, val in breakdown.items()
        if isinstance(val, (int, float))
    ]
    return ", ".join(parts) if parts else "No score breakdown available"


def compare_top_alternatives(flights: list[dict[str, Any]], limit: int = 5) -> list[dict[str, Any]]:
    """Build concise comparison rows for ranked recovery options."""
    rows: list[dict[str, Any]] = []
    for item in flights[:limit]:
        if not isinstance(item, dict):
            continue
        rows.append(
            {
                "rank": item.get("rank"),
                "airline": item.get("airline", "Airline"),
                "flight_code": item.get("flight_code") or item.get("flight_number") or "N/A",
                "duration_label": item.get("duration_label") or format_duration_minutes(item.get("duration")),
                "stops": item.get("stops", 0),
                "fare_label": format_fare_inr(item.get("price_inr", item.get("price"))),
                "score": item.get("score"),
                "validation_status": item.get("validation_status", "REVIEW REQUIRED"),
            }
        )
    return rows
