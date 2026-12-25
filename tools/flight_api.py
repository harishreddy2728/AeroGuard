"""SerpApi Google Flights API client for AeroGuard AI."""

from __future__ import annotations

import logging
import os
from datetime import datetime
from typing import Any

import requests
from dotenv import load_dotenv

logger = logging.getLogger(__name__)

SERPAPI_SEARCH_URL = "https://serpapi.com/search.json"


def _get_serpapi_key() -> str | None:
    """Load SERPAPI_API_KEY from environment or .env without logging the secret."""
    load_dotenv()
    key = os.getenv("SERPAPI_API_KEY", "").strip()
    return key or None


def fetch_google_flights(
    origin: str,
    destination: str,
    departure_date: str,
    currency: str = "INR",
    timeout: int = 30,
) -> dict[str, Any]:
    """Fetch raw flight search results from SerpApi Google Flights."""
    api_key = _get_serpapi_key()
    if not api_key:
        return {
            "success": False,
            "error": "API key not found. Check your .env file.",
        }

    origin_code = str(origin or "").strip().upper()
    destination_code = str(destination or "").strip().upper()
    date_str = str(departure_date or "").strip()

    if len(origin_code) != 3 or not origin_code.isalpha():
        return {"success": False, "error": f"Invalid origin IATA code: '{origin}'."}
    if len(destination_code) != 3 or not destination_code.isalpha():
        return {"success": False, "error": f"Invalid destination IATA code: '{destination}'."}
    if origin_code == destination_code:
        return {"success": False, "error": "Origin and destination airports must be different."}

    try:
        datetime.strptime(date_str, "%Y-%m-%d")
    except ValueError:
        return {"success": False, "error": "Invalid departure date format. Expected YYYY-MM-DD."}

    params = {
        "engine": "google_flights",
        "departure_id": origin_code,
        "arrival_id": destination_code,
        "outbound_date": date_str,
        "type": "2",
        "currency": currency,
        "hl": "en",
        "gl": "in",
        "api_key": api_key,
    }

    try:
        response = requests.get(SERPAPI_SEARCH_URL, params=params, timeout=timeout)
        response.raise_for_status()
        data = response.json()

        if not isinstance(data, dict):
            return {"success": False, "error": "Unexpected response format received from SerpApi."}

        if "error" in data:
            return {"success": False, "error": str(data["error"])}

        logger.info(
            "SerpApi returned %d best and %d other flights for %s->%s on %s",
            len(data.get("best_flights", [])),
            len(data.get("other_flights", [])),
            origin_code,
            destination_code,
            date_str,
        )
        return {"success": True, "data": data}

    except requests.exceptions.RequestException as error:
        logger.warning("SerpApi request failed: %s", type(error).__name__)
        return {"success": False, "error": str(error)}
    except ValueError:
        return {"success": False, "error": "Invalid JSON response received from SerpApi."}
