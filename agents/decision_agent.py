"""Multi-criteria flight ranking agent for AeroGuard AI."""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from math import isfinite
from typing import Any

logger = logging.getLogger(__name__)


class DecisionAgent:
    """Rank recovery flight itineraries using normalized multi-criteria scoring."""

    PRIORITIES: dict[str, dict[str, float]] = {
        "Lowest Ticket Price": {
            "price": 0.65,
            "duration": 0.20,
            "stops": 0.10,
            "arrival": 0.05,
        },
        "Earliest Arrival": {
            "price": 0.15,
            "duration": 0.15,
            "stops": 0.10,
            "arrival": 0.60,
        },
        "Fewest Layovers": {
            "price": 0.10,
            "duration": 0.20,
            "stops": 0.65,
            "arrival": 0.05,
        },
        "Balanced Option": {
            "price": 0.35,
            "duration": 0.30,
            "stops": 0.15,
            "arrival": 0.20,
        },
    }

    DEPARTURE_WINDOWS: dict[str, tuple[int, int]] = {
        "morning": (5, 11),
        "afternoon": (12, 16),
        "evening": (17, 20),
        "night": (21, 4),
    }

    def __init__(self) -> None:
        logger.info("Decision Agent initialized successfully.")

    def normalize(self, values: list[float]) -> list[float]:
        """Min-max normalize values into [0.0, 1.0] penalty scores (0.0 is best)."""
        if not values:
            return []

        minimum = min(values)
        maximum = max(values)

        if maximum == minimum:
            return [0.0] * len(values)

        span = maximum - minimum
        return [(value - minimum) / span for value in values]

    def convert_arrival_time(self, arrival: Any) -> float | None:
        """Parse an arrival timestamp into UTC epoch minutes for fair comparison."""
        if not arrival:
            return None

        try:
            if isinstance(arrival, datetime):
                parsed = arrival
            else:
                parsed = datetime.fromisoformat(str(arrival).strip().replace("Z", "+00:00"))

            if parsed.tzinfo is None:
                parsed = parsed.replace(tzinfo=timezone.utc)
            else:
                parsed = parsed.astimezone(timezone.utc)

            return parsed.timestamp() / 60.0
        except (ValueError, TypeError, OverflowError):
            return None

    def _extract_departure_hour(self, departure: Any) -> int | None:
        """Extract hour of day (0-23) from a departure timestamp or HH:MM string."""
        if not departure:
            return None

        text = str(departure).strip()
        try:
            parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
            return parsed.hour
        except (ValueError, TypeError):
            pass

        if ":" in text:
            head = text.split(":", 1)[0]
            if head.isdigit():
                hour = int(head)
                if 0 <= hour <= 23:
                    return hour
        return None

    def _extract_waiting_time(self, flight: dict[str, Any]) -> float | None:
        """Read optional layover/waiting time in minutes from a flight dict."""
        for key in ("waiting_time", "layover_minutes", "layover_min"):
            raw = flight.get(key)
            if raw is not None:
                value = float(raw)
                if not isfinite(value) or value < 0:
                    raise ValueError(f"Invalid {key}")
                return value
        return None

    def validate_flight(self, flight: dict[str, Any]) -> dict[str, Any]:
        """Validate and normalize core numeric fields on a flight candidate."""
        if not isinstance(flight, dict):
            raise ValueError("Flight must be a dictionary")

        price = float(flight["price"])
        duration = float(flight["duration"])
        stops_value = float(flight["stops"])

        if not all(isfinite(value) for value in (price, duration, stops_value)):
            raise ValueError("Non-finite flight value")

        if price <= 0 or duration <= 0:
            raise ValueError("Invalid price or duration")

        if stops_value < 0 or not stops_value.is_integer():
            raise ValueError("Invalid number of stops")

        waiting_time = self._extract_waiting_time(flight)

        flight_data = flight.copy()
        flight_data["price"] = price
        flight_data["duration"] = duration
        flight_data["stops"] = int(stops_value)
        if waiting_time is not None:
            flight_data["waiting_time"] = waiting_time

        return flight_data

    def calculate_weights(
        self,
        selected_priorities: str | list[str] | None,
        custom_weights: dict[str, float] | None = None,
    ) -> tuple[dict[str, float], list[str]]:
        """Combine selected priority presets or custom weights into normalized weights."""
        if custom_weights:
            mapped = {
                "price": max(0.0, float(custom_weights.get("price", 0.0))),
                "duration": max(
                    0.0,
                    float(custom_weights.get("duration", custom_weights.get("speed", 0.0))),
                ),
                "stops": max(
                    0.0,
                    float(custom_weights.get("stops", custom_weights.get("layovers", 0.0))),
                ),
                "arrival": max(
                    0.0,
                    float(custom_weights.get("arrival", custom_weights.get("reliability", 0.0))),
                ),
            }
            total = sum(mapped.values())
            if total > 0:
                normalized = {k: v / total for k, v in mapped.items()}
                return normalized, ["Custom Weights"]

        if isinstance(selected_priorities, str):
            selected_priorities = [selected_priorities]

        if not selected_priorities:
            selected_priorities = ["Balanced Option"]

        valid_priorities: list[str] = []
        for priority in selected_priorities:
            if priority in self.PRIORITIES and priority not in valid_priorities:
                valid_priorities.append(priority)

        if not valid_priorities:
            valid_priorities = ["Balanced Option"]

        combined_weights = {"price": 0.0, "duration": 0.0, "stops": 0.0, "arrival": 0.0}
        for priority in valid_priorities:
            for factor, weight in self.PRIORITIES[priority].items():
                combined_weights[factor] += weight

        count = len(valid_priorities)
        averaged = {factor: weight / count for factor, weight in combined_weights.items()}
        return averaged, valid_priorities

    def _rescale_and_add_weight(
        self,
        weights: dict[str, float],
        new_factor: str,
        new_weight: float,
    ) -> None:
        """Scale existing weights by (1 - new_weight) and assign new_weight to new_factor."""
        scale = 1.0 - new_weight
        for factor in list(weights):
            weights[factor] *= scale
        weights[new_factor] = new_weight

    def _has_active_preferences(self, preferences: dict[str, Any] | None) -> bool:
        """Return True when preferences contain at least one actionable criterion."""
        if not isinstance(preferences, dict) or not preferences:
            return False

        return bool(
            preferences.get("preferred_airlines")
            or preferences.get("max_budget") is not None
            or preferences.get("budget") is not None
            or preferences.get("max_stops") is not None
            or preferences.get("max_layovers") is not None
            or preferences.get("preferred_departure_window")
        )

    def _score_preference_match(
        self,
        flight: dict[str, Any],
        preferences: dict[str, Any],
    ) -> tuple[float, list[str]]:
        """Return preference match score in [0.0, 1.0] and explanatory notes."""
        checks: list[float] = []
        notes: list[str] = []

        preferred_airlines = preferences.get("preferred_airlines") or []
        if preferred_airlines:
            flight_airline = str(flight.get("airline", "")).lower()
            matched = any(
                str(pref).strip().lower() in flight_airline
                for pref in preferred_airlines
                if str(pref).strip()
            )
            checks.append(1.0 if matched else 0.0)
            notes.append("Matches preferred airline" if matched else "Outside preferred airlines")

        budget_raw = preferences.get("max_budget", preferences.get("budget"))
        if budget_raw is not None:
            try:
                budget = float(budget_raw)
                if budget > 0:
                    within_budget = flight["price"] <= budget
                    checks.append(1.0 if within_budget else 0.0)
                    notes.append(
                        f"Within budget (<= {budget:.0f})"
                        if within_budget
                        else f"Exceeds budget ({budget:.0f})"
                    )
            except (TypeError, ValueError):
                pass

        max_stops_raw = preferences.get("max_stops", preferences.get("max_layovers"))
        if max_stops_raw is not None:
            try:
                max_stops = int(max_stops_raw)
                if max_stops >= 0:
                    ok_stops = flight["stops"] <= max_stops
                    checks.append(1.0 if ok_stops else 0.0)
                    notes.append(
                        f"Within layover limit (<= {max_stops})"
                        if ok_stops
                        else f"Exceeds layover limit ({max_stops})"
                    )
            except (TypeError, ValueError):
                pass

        window = str(preferences.get("preferred_departure_window") or "").strip().lower()
        if window in self.DEPARTURE_WINDOWS:
            dep_hour = self._extract_departure_hour(flight.get("departure"))
            if dep_hour is not None:
                start_h, end_h = self.DEPARTURE_WINDOWS[window]
                if start_h <= end_h:
                    in_window = start_h <= dep_hour <= end_h
                else:
                    in_window = dep_hour >= start_h or dep_hour <= end_h
                checks.append(1.0 if in_window else 0.0)
                notes.append(
                    f"Matches {window} departure"
                    if in_window
                    else f"Outside {window} departure window"
                )

        if not checks:
            return 1.0, notes

        return sum(checks) / len(checks), notes

    def _is_policy_verified(self, policy_result: dict[str, Any] | None) -> bool:
        """Only allow policy eligibility scoring when official verification is confirmed."""
        if not isinstance(policy_result, dict):
            return False
        verification = policy_result.get("policy_verification")
        if not isinstance(verification, dict):
            return False
        return bool(
            verification.get("official_verification_completed") is True
            and verification.get("eligibility_confirmed") is True
        )

    def _tie_break_key(
        self,
        flight: dict[str, Any],
        arrival_minutes: float | None,
        valid_priorities: list[str],
    ) -> tuple[Any, ...]:
        """Return deterministic tie-breaking tuple when two flights share the same score."""
        arrival_key = (arrival_minutes is None, arrival_minutes or 0.0)
        if len(valid_priorities) == 1:
            primary = valid_priorities[0]
            if primary == "Lowest Ticket Price":
                return (flight["price"], flight["duration"], flight["stops"], arrival_key)
            if primary == "Earliest Arrival":
                return (arrival_key, flight["duration"], flight["price"], flight["stops"])
            if primary == "Fewest Layovers":
                return (flight["stops"], flight["duration"], flight["price"], arrival_key)

        return (flight["price"], flight["duration"], flight["stops"], arrival_key)

    def generate_recommendation_reason(
        self,
        flight: dict[str, Any],
        rank: int,
        priorities: list[str],
        weights: dict[str, float],
    ) -> str:
        """Build a concise explanation of why a flight achieved its rank."""
        factor_names = {
            "price": "ticket price",
            "duration": "journey duration",
            "stops": "number of layovers",
            "arrival": "arrival time",
            "waiting_time": "layover waiting time",
            "preferences": "passenger preferences",
            "policy": "verified policy eligibility",
        }

        highest_weight = max(weights.values())
        main_factors = [
            factor_names.get(factor, factor)
            for factor, weight in weights.items()
            if abs(weight - highest_weight) < 1e-6
        ]

        if len(main_factors) == 1:
            importance_text = f"Your highest priority factor is {main_factors[0]}."
        else:
            importance_text = f"Your highest priority factors are {', '.join(main_factors)}."

        reason = (
            f"Ranked #{rank} (score {flight['score']:.2f}/100) based on: "
            f"{', '.join(priorities)}. {importance_text}"
        )
        reason += (
            f" Fare: {flight['price']:.2f}; "
            f"duration: {flight['duration']:.0f} minutes; "
            f"layovers: {flight['stops']}."
        )

        if flight.get("waiting_time") is not None:
            reason += f" Waiting time: {flight['waiting_time']:.0f} minutes."
        if flight.get("arrival"):
            reason += f" Arrival: {flight['arrival']}."
        if flight.get("preference_notes"):
            reason += f" Preferences: {', '.join(flight['preference_notes'])}."

        return reason

    def rank_flights(
        self,
        flights: list[dict[str, Any]],
        priority: str | list[str] = "Balanced Option",
        selected_priorities: str | list[str] | None = None,
        preferences: dict[str, Any] | None = None,
        policy_result: dict[str, Any] | None = None,
        custom_weights: dict[str, float] | None = None,
    ) -> list[dict[str, Any]]:
        """Score and rank flight alternatives so higher scores always rank higher."""
        if not flights:
            return []

        if selected_priorities is None:
            selected_priorities = priority if isinstance(priority, list) else [priority]

        weights, valid_priorities = self.calculate_weights(
            selected_priorities,
            custom_weights=custom_weights,
        )

        valid_flights: list[dict[str, Any]] = []
        invalid_flights: list[dict[str, Any]] = []

        for raw_flight in flights:
            try:
                valid_flights.append(self.validate_flight(raw_flight))
            except (KeyError, TypeError, ValueError, OverflowError) as error:
                invalid_data = (
                    raw_flight.copy()
                    if isinstance(raw_flight, dict)
                    else {"flight": raw_flight}
                )
                invalid_data["score"] = None
                invalid_data["ranking_error"] = str(error)
                invalid_flights.append(invalid_data)

        if not valid_flights:
            return invalid_flights

        normalized_prices = self.normalize([f["price"] for f in valid_flights])
        normalized_durations = self.normalize([f["duration"] for f in valid_flights])
        normalized_stops = self.normalize([float(f["stops"]) for f in valid_flights])

        arrivals = [self.convert_arrival_time(f.get("arrival")) for f in valid_flights]
        available_arrivals = [value for value in arrivals if value is not None]

        if not available_arrivals:
            weights["duration"] += weights["arrival"]
            weights["arrival"] = 0.0
            normalized_arrivals = [0.0] * len(valid_flights)
        else:
            known_normalized = self.normalize(available_arrivals)
            normalized_arrivals = []
            known_index = 0
            for value in arrivals:
                if value is None:
                    normalized_arrivals.append(1.0)
                else:
                    normalized_arrivals.append(known_normalized[known_index])
                    known_index += 1

        # Optional waiting/layover time factor (only active when data supplies it).
        has_waiting_data = any("waiting_time" in f for f in valid_flights)
        normalized_waiting: list[float] | None = None
        if has_waiting_data:
            waiting_values = [
                float(f.get("waiting_time", 0.0 if f["stops"] == 0 else f["duration"]))
                for f in valid_flights
            ]
            normalized_waiting = self.normalize(waiting_values)
            self._rescale_and_add_weight(weights, "waiting_time", 0.10)

        # Optional passenger preference factor.
        active_preferences = self._has_active_preferences(preferences)
        preference_scores: list[float] | None = None
        if active_preferences and preferences is not None:
            self._rescale_and_add_weight(weights, "preferences", 0.15)
            preference_scores = []
            for flight in valid_flights:
                pref_score, pref_notes = self._score_preference_match(flight, preferences)
                preference_scores.append(pref_score)
                flight["preference_notes"] = pref_notes

        # Optional verified policy eligibility factor (never applied if unverified).
        policy_verified = self._is_policy_verified(policy_result)
        policy_scores: list[float] | None = None
        if policy_verified:
            self._rescale_and_add_weight(weights, "policy", 0.10)
            policy_scores = [
                1.0 if flight.get("policy_eligible", True) else 0.0
                for flight in valid_flights
            ]

        for index, flight in enumerate(valid_flights):
            breakdown: dict[str, float] = {
                "price": round((1.0 - normalized_prices[index]) * weights["price"] * 100.0, 2),
                "duration": round((1.0 - normalized_durations[index]) * weights["duration"] * 100.0, 2),
                "stops": round((1.0 - normalized_stops[index]) * weights["stops"] * 100.0, 2),
                "arrival": round((1.0 - normalized_arrivals[index]) * weights["arrival"] * 100.0, 2),
            }
            if normalized_waiting is not None:
                breakdown["waiting_time"] = round(
                    (1.0 - normalized_waiting[index]) * weights["waiting_time"] * 100.0, 2
                )
            if preference_scores is not None:
                breakdown["preferences"] = round(
                    preference_scores[index] * weights["preferences"] * 100.0, 2
                )
            if policy_scores is not None:
                breakdown["policy"] = round(
                    policy_scores[index] * weights["policy"] * 100.0, 2
                )

            flight["score"] = round(sum(breakdown.values()), 2)
            flight["score_breakdown"] = breakdown
            flight["priority"] = valid_priorities
            flight["priority_weights"] = {k: round(v, 6) for k, v in weights.items()}
            flight["policy_eligibility_status"] = (
                "Verified" if policy_verified else "Unverified (not factored into score)"
            )
            flight["_arrival_minutes"] = arrivals[index]

        if custom_weights and valid_priorities == ["Custom Weights"]:
            ranking_method = "Custom weighted ranking"
        elif len(valid_priorities) == 1:
            selected = valid_priorities[0]
            ranking_method = (
                "Weighted balanced ranking"
                if selected == "Balanced Option"
                else f"Weighted {selected.lower()} ranking"
            )
        else:
            ranking_method = "Combined weighted ranking"

        ranked_flights = sorted(
            valid_flights,
            key=lambda flight: (
                -flight["score"],
                self._tie_break_key(flight, flight.get("_arrival_minutes"), valid_priorities),
            ),
        )

        for index, flight in enumerate(ranked_flights, start=1):
            flight.pop("_arrival_minutes", None)
            flight["rank"] = index
            flight["ranking_method"] = ranking_method
            flight["recommendation_reason"] = self.generate_recommendation_reason(
                flight,
                index,
                valid_priorities,
                weights,
            )

        return ranked_flights + invalid_flights
