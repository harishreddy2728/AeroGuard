"""SerpApi Google Flights search provider wrapped in the unified FlightDataProvider interface."""

from __future__ import annotations

import os
from typing import Any

from dotenv import load_dotenv

from agents.flight_agent import search_flights
from providers.base import FlightDataProvider


class SerpApiFlightProvider(FlightDataProvider):
    """Alternative flight itinerary search provider via SerpApi Google Flights."""

    provider_id = "serpapi"
    provider_name = "SerpApi Google Flights"

    def __init__(self, ttl_seconds: int = 180) -> None:
        super().__init__(ttl_seconds=ttl_seconds, max_retries=2)

    def is_configured(self) -> bool:
        load_dotenv()
        return bool(os.getenv("SERPAPI_API_KEY", "").strip())

    def _fetch_raw(self, **kwargs: Any) -> dict[str, Any]:
        origin = str(kwargs.get("origin") or "")
        destination = str(kwargs.get("destination") or "")
        departure_date = str(kwargs.get("departure_date") or "")

        res = search_flights(origin, destination, departure_date)
        if not res.get("success"):
            err = str(res.get("error") or "SerpApi search failed.")
            return {
                "success": False,
                "error": err,
                "rate_limited": "429" in err or "limit" in err.lower(),
            }

        now_str = self.now_iso()
        records = []
        for item in res.get("flights", []):
            enriched = dict(item)
            enriched["provider"] = self.provider_name
            enriched["data_kind"] = "schedule_search"
            enriched["freshness_status"] = "delayed"
            enriched["last_updated"] = now_str
            records.append(enriched)

        return {
            "success": True,
            "records": records,
            "last_updated": now_str,
            "freshness_status": "delayed",
        }
