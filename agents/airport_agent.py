"""Airport resolution and disambiguation agent for AeroGuard AI."""

from __future__ import annotations

import re
import unicodedata
from typing import Any

import airportsdata

# Common city-to-primary-airport mappings for unambiguous single-hub queries.
CITY_CODE_OVERRIDES: dict[str, str] = {
    "mumbai": "BOM",
    "delhi": "DEL",
    "hyderabad": "HYD",
    "kochi": "COK",
    "bangalore": "BLR",
    "bengaluru": "BLR",
    "chennai": "MAA",
    "kolkata": "CCU",
    "pune": "PNQ",
    "ahmedabad": "AMD",
    "jaipur": "JAI",
    "lucknow": "LKO",
    "trivandrum": "TRV",
    "thiruvananthapuram": "TRV",
    "kozhikode": "CCJ",
    "calicut": "CCJ",
}

AIRPORTS: dict[str, dict[str, Any]] = airportsdata.load("IATA")


def normalize(value: str) -> str:
    """Normalize names by stripping accents, punctuation, and case for matching."""
    ascii_text = unicodedata.normalize("NFKD", value).encode("ascii", "ignore").decode("ascii")
    return re.sub(r"[^a-z0-9]", "", ascii_text.lower())


def _airport_payload(code: str, airport: dict[str, Any]) -> dict[str, Any]:
    return {
        "code": code,
        "name": airport["name"],
        "city": airport["city"],
        "country": airport["country"],
    }


def find_airport(location: str) -> dict[str, Any]:
    """Resolve an IATA code, city name, or airport name with disambiguation suggestions."""
    if not isinstance(location, str) or not location.strip():
        return {
            "success": False,
            "error": "Please enter an airport or city name.",
            "suggestions": [],
        }

    query = location.strip()
    normalized_query = normalize(query)

    if not normalized_query:
        return {
            "success": False,
            "error": "Please enter a valid airport name, city, or 3-letter IATA code.",
            "suggestions": [],
        }

    # 1. Known unambiguous city mappings
    if normalized_query in CITY_CODE_OVERRIDES:
        code = CITY_CODE_OVERRIDES[normalized_query]
        airport = AIRPORTS.get(code)
        if airport:
            return {"success": True, **_airport_payload(code, airport)}

    # 2. Exact 3-letter IATA code
    code = query.upper()
    if len(code) == 3 and code in AIRPORTS:
        airport = AIRPORTS[code]
        return {"success": True, **_airport_payload(code, airport)}

    # 3. Exact city or airport name matches
    matches: list[tuple[str, dict[str, Any]]] = []
    for iata_code, airport in AIRPORTS.items():
        city = normalize(airport.get("city", ""))
        name = normalize(airport.get("name", ""))
        if normalized_query == city or normalized_query == name:
            matches.append((iata_code, airport))

    # 4. Partial matches fallback
    if not matches:
        for iata_code, airport in AIRPORTS.items():
            city = normalize(airport.get("city", ""))
            name = normalize(airport.get("name", ""))
            if normalized_query in city or normalized_query in name:
                matches.append((iata_code, airport))

    if not matches:
        return {
            "success": False,
            "error": f"No matching airport found for '{location}'.",
            "suggestions": [],
        }

    if len(matches) > 1:
        suggestion_dicts = [_airport_payload(iata_code, airport) for iata_code, airport in matches[:10]]
        suggestion_lines = [
            f"{item['name']} - {item['city']} ({item['code']})"
            for item in suggestion_dicts
        ]
        return {
            "success": False,
            "error": (
                "Multiple airports found. Please enter a specific airport name or IATA code:\n"
                + "\n".join(suggestion_lines)
            ),
            "suggestions": suggestion_dicts,
        }

    iata_code, airport = matches[0]
    return {"success": True, **_airport_payload(iata_code, airport)}
