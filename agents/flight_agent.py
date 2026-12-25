"""Flight Search Agent with itinerary parsing, filtering, and connection analysis."""

from __future__ import annotations

import logging
from datetime import datetime
from math import isfinite
from typing import Any

from tools.flight_api import fetch_google_flights

logger = logging.getLogger(__name__)


def _parse_time(value: Any) -> datetime | None:
    """Parse an ISO-like departure or arrival string if available."""
    if not value:
        return None
    try:
        return datetime.fromisoformat(str(value).strip().replace("Z", "+00:00"))
    except (ValueError, TypeError):
        return None


def _extract_segments(raw_segments: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Normalize segment dictionaries from a SerpApi flight group."""
    normalized: list[dict[str, Any]] = []
    for seg in raw_segments:
        if not isinstance(seg, dict):
            continue
        dep_info = seg.get("departure_airport") or {}
        arr_info = seg.get("arrival_airport") or {}
        normalized.append(
            {
                "airline": seg.get("airline"),
                "flight_number": seg.get("flight_number"),
                "airplane": seg.get("airplane"),
                "duration": seg.get("duration"),
                "departure_airport": {
                    "id": dep_info.get("id"),
                    "name": dep_info.get("name"),
                    "time": dep_info.get("time"),
                },
                "arrival_airport": {
                    "id": arr_info.get("id"),
                    "name": arr_info.get("name"),
                    "time": arr_info.get("time"),
                },
            }
        )
    return normalized


def _extract_layovers(
    group: dict[str, Any],
    segments: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Extract layover details from SerpApi layovers or derive them from adjacent segments."""
    raw_layovers = group.get("layovers")
    layovers: list[dict[str, Any]] = []

    if isinstance(raw_layovers, list) and raw_layovers:
        for item in raw_layovers:
            if not isinstance(item, dict):
                continue
            layovers.append(
                {
                    "id": item.get("id"),
                    "name": item.get("name"),
                    "duration": item.get("duration"),
                    "overnight": bool(item.get("overnight", False)),
                }
            )
        if layovers:
            return layovers

    if len(segments) > 1:
        for idx in range(len(segments) - 1):
            prev_arr = segments[idx]["arrival_airport"]
            next_dep = segments[idx + 1]["departure_airport"]
            arr_dt = _parse_time(prev_arr.get("time"))
            dep_dt = _parse_time(next_dep.get("time"))
            duration_min: float | None = None
            if arr_dt and dep_dt and ((arr_dt.tzinfo is None) == (dep_dt.tzinfo is None)):
                diff = (dep_dt - arr_dt).total_seconds() / 60.0
                if diff >= 0:
                    duration_min = round(diff, 1)
            layovers.append(
                {
                    "id": prev_arr.get("id") or next_dep.get("id"),
                    "name": prev_arr.get("name") or next_dep.get("name"),
                    "duration": duration_min,
                    "overnight": bool(arr_dt and dep_dt and dep_dt.date() > arr_dt.date()),
                }
            )

    return layovers


def _is_valid_itinerary(
    flight: dict[str, Any],
    max_stops: int | None = None,
    max_price: float | None = None,
    preferred_airlines: list[str] | None = None,
) -> tuple[bool, str | None]:
    """Check whether a parsed itinerary is complete and passes optional caller filters."""
    if not str(flight.get("airline") or "").strip():
        return False, "Missing airline"

    try:
        price = float(flight["price"])
        duration = float(flight["duration"])
        stops = int(flight["stops"])
    except (KeyError, TypeError, ValueError):
        return False, "Missing or non-numeric price/duration/stops"

    if not isfinite(price) or price <= 0:
        return False, "Invalid ticket price"
    if not isfinite(duration) or duration <= 0:
        return False, "Invalid flight duration"
    if stops < 0:
        return False, "Invalid stop count"

    if max_stops is not None and stops > max_stops:
        return False, f"Exceeds max_stops ({stops} > {max_stops})"
    if max_price is not None and price > max_price:
        return False, f"Exceeds max_price ({price} > {max_price})"
    if preferred_airlines:
        airline_lower = flight["airline"].lower()
        if not any(pref.strip().lower() in airline_lower for pref in preferred_airlines if pref.strip()):
            return False, "Airline excluded by filter"

    return True, None


def search_flights(
    origin: str,
    destination: str,
    departure_date: str,
    max_stops: int | None = None,
    max_price: float | None = None,
    preferred_airlines: list[str] | None = None,
) -> dict[str, Any]:
    """Search alternative flights via SerpApi and return filtered itineraries with connection analysis."""
    api_response = fetch_google_flights(origin, destination, departure_date)
    if not api_response.get("success"):
        return {
            "success": False,
            "error": api_response.get("error", "Flight search failed."),
            "flights": [],
        }

    data = api_response.get("data") or {}
    flight_groups = list(data.get("best_flights", [])) + list(data.get("other_flights", []))

    results: list[dict[str, Any]] = []
    filtered_out: list[dict[str, Any]] = []

    for group in flight_groups:
        raw_segments = group.get("flights", [])
        if not raw_segments:
            continue

        segments = _extract_segments(raw_segments)
        if not segments:
            continue

        airlines = list(
            dict.fromkeys(
                seg.get("airline")
                for seg in segments
                if seg.get("airline")
            )
        )
        flight_numbers = [
            seg.get("flight_number")
            for seg in segments
            if seg.get("flight_number")
        ]

        first_segment = segments[0]
        last_segment = segments[-1]
        layovers = _extract_layovers(group, segments)
        stops = max(len(layovers), max(0, len(segments) - 1))

        layover_durations = [
            float(lay["duration"])
            for lay in layovers
            if lay.get("duration") is not None
        ]
        waiting_time: float | None
        if stops == 0:
            waiting_time = 0.0
        elif len(layover_durations) == len(layovers) and layover_durations:
            waiting_time = round(sum(layover_durations), 1)
        else:
            waiting_time = None

        hub_codes = [str(lay["id"]).upper() for lay in layovers if lay.get("id")]

        itinerary: dict[str, Any] = {
            "airline": ", ".join(airlines),
            "flight_number": " / ".join(flight_numbers),
            "departure": first_segment["departure_airport"].get("time"),
            "arrival": last_segment["arrival_airport"].get("time"),
            "duration": group.get("total_duration"),
            "stops": stops,
            "price": group.get("price"),
            "layovers": layovers,
            "segments": segments,
            "hub_codes": hub_codes,
            "hub_code": ", ".join(hub_codes) if hub_codes else None,
            "waiting_time": waiting_time,
            "source_type": "search_result",
            "is_bookable_confirmed": False,
            "inventory_disclaimer": (
                "Search result from Google Flights via SerpApi; live seat inventory and "
                "bookable fare rules are not confirmed."
            ),
        }

        is_valid, reason = _is_valid_itinerary(
            itinerary,
            max_stops=max_stops,
            max_price=max_price,
            preferred_airlines=preferred_airlines,
        )
        if is_valid:
            results.append(itinerary)
        else:
            filtered_out.append({"flight_number": itinerary.get("flight_number"), "reason": reason})

    return {
        "success": True,
        "flights": results,
        "total_results": len(results),
        "raw_results_count": len(flight_groups),
        "filtered_out_count": len(filtered_out),
        "filtered_out": filtered_out,
        "data_source": "SerpApi Google Flights (search results only - not confirmed inventory)",
    }
