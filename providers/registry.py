"""Provider registry orchestrating primary/fallback surveillance, search, and weather."""

from __future__ import annotations

from typing import Any

from providers.base import FlightDataProvider
from providers.opensky_provider import OpenSkyProvider
from providers.serpapi_provider import SerpApiFlightProvider
from providers.weather_provider import AviationWeatherProvider


class ProviderRegistry:
    """Central multi-provider coordinator with health monitoring and automatic fallback."""

    def __init__(
        self,
        surveillance_providers: list[FlightDataProvider] | None = None,
        search_provider: FlightDataProvider | None = None,
        weather_provider: FlightDataProvider | None = None,
    ) -> None:
        self.surveillance_providers: list[FlightDataProvider] = surveillance_providers or [
            OpenSkyProvider()
        ]
        self.search_provider: FlightDataProvider = search_provider or SerpApiFlightProvider()
        self.weather_provider: FlightDataProvider = weather_provider or AviationWeatherProvider()

    def register_surveillance_provider(self, provider: FlightDataProvider) -> None:
        """Register an additional live surveillance provider for fallback or priority."""
        self.surveillance_providers.append(provider)

    def fetch_live_airspace(
        self,
        region_key: str,
        bbox: tuple[float, float, float, float],
        limit: int = 200,
    ) -> dict[str, Any]:
        """Try surveillance providers in order until one succeeds or returns stale cache."""
        errors: list[str] = []
        for provider in self.surveillance_providers:
            cache_key = f"airspace:{region_key}:{bbox}:{limit}"
            res = provider.fetch(cache_key, bbox=bbox, limit=limit)
            if res.get("success"):
                return res
            errors.append(f"{provider.provider_name}: {res.get('error', 'unavailable')}")

        return {
            "success": False,
            "provider": "No live surveillance provider available",
            "freshness_status": "unavailable",
            "last_updated": FlightDataProvider.now_iso(),
            "error": " | ".join(errors) if errors else "No providers configured.",
            "records": [],
        }

    def fetch_airport_weather(self, icao_codes: list[str]) -> dict[str, Any]:
        """Fetch live airport METARs from NOAA AWC without fabricating weather."""
        cleaned = sorted({str(c).strip().upper() for c in icao_codes if str(c).strip()})
        if not cleaned:
            return {"success": False, "records": [], "error": "No ICAO codes supplied."}
        cache_key = f"metar:{','.join(cleaned)}"
        return self.weather_provider.fetch(cache_key, icao_codes=cleaned)

    def get_all_health(self) -> list[dict[str, Any]]:
        """Return health summaries across all surveillance, search, and weather providers."""
        providers = list(self.surveillance_providers) + [
            self.search_provider,
            self.weather_provider,
        ]
        return [p.get_health() for p in providers]

    def overall_health_summary(self) -> tuple[str, bool]:
        """Return compact (label, is_ok) for the top operational bar."""
        statuses = [h["status"] for h in self.get_all_health()]
        healthy = sum(1 for s in statuses if s == "healthy")
        if healthy == len(statuses):
            return f"PROVIDERS {healthy}/{len(statuses)} OK", True
        if healthy > 0:
            return f"PROVIDERS {healthy}/{len(statuses)} ACTIVE", True
        return "PROVIDERS DEGRADED", False
