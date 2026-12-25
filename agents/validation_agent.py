"""Validation agent for AeroGuard AI recovery recommendations."""

from __future__ import annotations

import logging
from datetime import datetime
from math import isfinite
from typing import Any

logger = logging.getLogger(__name__)


class ValidationAgent:
    """Validate flight completeness, connection feasibility, policy evidence, and ranking consistency."""

    VALID_STATUSES = ("PASS", "WARNING", "FAIL", "REVIEW REQUIRED")

    # Conservative minimum connection time (minutes) for major airports when reliable
    # airport-specific guidance is available. Unknown airports fall back to caller MCT
    # or require manual review instead of guessing.
    AIRPORT_MCT_MINUTES: dict[str, int] = {
        "DEL": 90,
        "BOM": 90,
        "BLR": 60,
        "HYD": 60,
        "MAA": 60,
        "CCU": 60,
        "DXB": 75,
        "SIN": 60,
        "LHR": 90,
        "FRA": 60,
        "JFK": 90,
    }

    ABSOLUTE_MIN_TRANSFER_MINUTES = 30
    MAX_REASONABLE_DURATION_MINUTES = 2880  # 48 hours

    def __init__(self) -> None:
        logger.info("Validation Agent initialized successfully.")

    @staticmethod
    def _parse_timestamp(value: Any) -> datetime | None:
        """Parse an ISO-like timestamp string into a datetime object if possible."""
        if not value:
            return None
        if isinstance(value, datetime):
            return value
        try:
            return datetime.fromisoformat(str(value).strip().replace("Z", "+00:00"))
        except (ValueError, TypeError):
            return None

    def _extract_layover_durations(
        self,
        flight: dict[str, Any],
    ) -> list[tuple[str | None, float]]:
        """Extract (airport_code, layover_minutes) entries from available flight fields."""
        extracted: list[tuple[str | None, float]] = []

        layovers = flight.get("layovers")
        if isinstance(layovers, list) and layovers:
            for item in layovers:
                if isinstance(item, dict):
                    code = item.get("id") or item.get("airport") or item.get("code")
                    dur = item.get("duration")
                    if dur is not None:
                        extracted.append((str(code).upper() if code else None, float(dur)))
                elif isinstance(item, (int, float)):
                    extracted.append((None, float(item)))
            if extracted:
                return extracted

        for key in ("waiting_time", "layover_minutes", "layover_min"):
            raw = flight.get(key)
            if raw is not None:
                hub = flight.get("hub_code")
                extracted.append((str(hub).upper() if hub else None, float(raw)))
                return extracted

        segments = flight.get("segments")
        if isinstance(segments, list) and len(segments) > 1:
            for idx in range(len(segments) - 1):
                prev_seg = segments[idx]
                next_seg = segments[idx + 1]
                if not isinstance(prev_seg, dict) or not isinstance(next_seg, dict):
                    continue
                arr_dt = self._parse_timestamp(
                    (prev_seg.get("arrival_airport") or {}).get("time")
                    or prev_seg.get("arrival")
                )
                dep_dt = self._parse_timestamp(
                    (next_seg.get("departure_airport") or {}).get("time")
                    or next_seg.get("departure")
                )
                if arr_dt and dep_dt and ((arr_dt.tzinfo is None) == (dep_dt.tzinfo is None)):
                    diff_min = (dep_dt - arr_dt).total_seconds() / 60.0
                    code = (prev_seg.get("arrival_airport") or {}).get("id")
                    extracted.append((str(code).upper() if code else None, diff_min))

        return extracted

    def _resolve_mct(
        self,
        airport_code: str | None,
        mct_minutes: int | None,
        airport_mct: dict[str, int] | None,
    ) -> tuple[int | None, str]:
        """Resolve reliable MCT minutes for an airport and return (minutes, source_note)."""
        if airport_code:
            code = airport_code.upper()
            if isinstance(airport_mct, dict) and code in airport_mct:
                return int(airport_mct[code]), f"airport-specific MCT for {code}"
            if code in self.AIRPORT_MCT_MINUTES:
                return self.AIRPORT_MCT_MINUTES[code], f"reference MCT for {code}"

        if mct_minutes is not None and mct_minutes > 0:
            return int(mct_minutes), "configured default MCT"

        return None, "no airport-specific MCT available"

    def _validate_single_flight(
        self,
        index: int,
        flight: Any,
        mct_minutes: int | None,
        airport_mct: dict[str, int] | None,
    ) -> tuple[dict[str, Any], list[str], list[str]]:
        """Validate one flight candidate and return (validated_entry, errors, warnings)."""
        label = f"Flight {index + 1}"
        flight_errors: list[str] = []
        flight_warnings: list[str] = []
        review_notes: list[str] = []

        if not isinstance(flight, dict):
            msg = f"{label}: Flight entry must be a dictionary."
            return (
                {
                    "index": index + 1,
                    "flight_number": "",
                    "validation_status": "FAIL",
                    "validation_notes": [msg],
                    "bookable": False,
                },
                [msg],
                [],
            )

        flight_number = str(flight.get("flight_number") or flight.get("flight_code") or "").strip()
        if flight.get("ranking_error"):
            flight_errors.append(f"{label}: Ranking rejected flight ({flight['ranking_error']}).")

        for field in ("airline", "price", "duration", "stops"):
            value = flight.get(field)
            if value is None or (isinstance(value, str) and not value.strip()):
                flight_errors.append(f"{label}: Missing {field}.")

        if not flight_number:
            review_notes.append(f"{label}: Flight number missing; verify operating carrier and flight code.")
        if not flight.get("departure") or not flight.get("arrival"):
            review_notes.append(f"{label}: Departure or arrival timestamp missing; verify schedule.")

        price_val: float | None = None
        duration_val: float | None = None
        stops_val: int | None = None

        try:
            if flight.get("price") is not None:
                price_val = float(flight["price"])
                if not isfinite(price_val) or price_val <= 0:
                    flight_errors.append(f"{label}: Invalid ticket price.")
                elif price_val < 100 or price_val > 500000:
                    flight_warnings.append(
                        f"{label}: Unusual search fare ({price_val:.2f}); verify currency and fare breakdown."
                    )

            if flight.get("duration") is not None:
                duration_val = float(flight["duration"])
                if not isfinite(duration_val) or duration_val <= 0:
                    flight_errors.append(f"{label}: Invalid flight duration.")
                elif duration_val < 20:
                    flight_warnings.append(
                        f"{label}: Suspiciously short duration ({duration_val:.0f} min)."
                    )
                elif duration_val > self.MAX_REASONABLE_DURATION_MINUTES:
                    flight_warnings.append(
                        f"{label}: Very long itinerary duration ({duration_val:.0f} min)."
                    )

            if flight.get("stops") is not None:
                raw_stops = float(flight["stops"])
                if not isfinite(raw_stops) or raw_stops < 0 or not raw_stops.is_integer():
                    flight_errors.append(f"{label}: Invalid number of stops.")
                else:
                    stops_val = int(raw_stops)
                    if stops_val >= 3:
                        flight_warnings.append(
                            f"{label}: High layover count ({stops_val} stops) increases misconnection risk."
                        )
        except (ValueError, TypeError, OverflowError):
            flight_errors.append(f"{label}: Invalid numerical data.")

        # Check departure/arrival chronological consistency when timezone info aligns.
        dep_dt = self._parse_timestamp(flight.get("departure"))
        arr_dt = self._parse_timestamp(flight.get("arrival"))
        if dep_dt and arr_dt and dep_dt.tzinfo is not None and arr_dt.tzinfo is not None:
            if arr_dt <= dep_dt:
                flight_errors.append(f"{label}: Arrival time is not after departure time.")

        # Check layover count consistency & connection feasibility when stops > 0.
        layovers_raw = flight.get("layovers")
        if isinstance(layovers_raw, list) and stops_val is not None and len(layovers_raw) != stops_val:
            flight_warnings.append(
                f"{label}: Stop count ({stops_val}) does not match layover entries ({len(layovers_raw)})."
            )

        if stops_val is not None and stops_val > 0:
            try:
                layover_entries = self._extract_layover_durations(flight)
            except (ValueError, TypeError):
                layover_entries = []
                flight_errors.append(f"{label}: Invalid layover timing data.")

            if not layover_entries:
                review_notes.append(
                    f"{label}: Connecting itinerary has no layover timing data; verify MCT manually."
                )
            else:
                for airport_code, layover_min in layover_entries:
                    if not isfinite(layover_min) or layover_min <= 0:
                        flight_errors.append(
                            f"{label}: Unfeasible layover duration ({layover_min} min)."
                        )
                        continue

                    applicable_mct, mct_source = self._resolve_mct(
                        airport_code, mct_minutes, airport_mct
                    )
                    if layover_min < self.ABSOLUTE_MIN_TRANSFER_MINUTES:
                        flight_warnings.append(
                            f"{label}: Critically short connection ({layover_min:.0f} min"
                            + (f" at {airport_code}" if airport_code else "")
                            + ")."
                        )
                    elif applicable_mct is not None and layover_min < applicable_mct:
                        flight_warnings.append(
                            f"{label}: Tight connection ({layover_min:.0f} min < {applicable_mct} min {mct_source})."
                        )
                    elif applicable_mct is None:
                        review_notes.append(
                            f"{label}: Layover is {layover_min:.0f} min; {mct_source}, confirm transfer buffer."
                        )

        if flight_errors:
            status = "FAIL"
        elif flight_warnings:
            status = "WARNING"
        elif review_notes:
            status = "REVIEW REQUIRED"
        else:
            status = "PASS"

        notes = flight_errors + flight_warnings + review_notes
        if not notes:
            notes = [
                "Flight completeness and connection checks passed. "
                "Search result only — live inventory and bookable fare still require confirmation."
            ]

        validated_entry = {
            "index": index + 1,
            "rank": flight.get("rank", index + 1),
            "airline": flight.get("airline"),
            "flight_number": flight_number,
            "validation_status": status,
            "validation_notes": notes,
            "bookable": False,
        }
        return validated_entry, flight_errors, flight_warnings

    def _validate_ranking_consistency(self, flights: list[Any]) -> list[str]:
        """Verify that ranked flights have non-increasing scores and valid rank ordering."""
        consistency_warnings: list[str] = []
        scored_items = [
            f for f in flights
            if isinstance(f, dict) and isinstance(f.get("score"), (int, float)) and isfinite(float(f["score"]))
        ]
        if len(scored_items) < 2:
            return consistency_warnings

        for idx in range(len(scored_items) - 1):
            curr_score = float(scored_items[idx]["score"])
            next_score = float(scored_items[idx + 1]["score"])
            if curr_score < next_score:
                consistency_warnings.append(
                    "Recommendation inconsistency: ranked flights are not ordered by descending score."
                )
                break

        ranks = [f.get("rank") for f in scored_items if f.get("rank") is not None]
        if ranks and ranks != list(range(1, len(ranks) + 1)):
            consistency_warnings.append(
                "Recommendation inconsistency: flight rank numbers are not sequential starting at 1."
            )

        return consistency_warnings

    def _validate_policy_evidence(
        self,
        policy_result: dict[str, Any] | None,
    ) -> tuple[list[str], bool]:
        """Check policy retrieval completeness and verification status."""
        policy_warnings: list[str] = []

        if not policy_result:
            policy_warnings.append("Policy information is unavailable.")
            return policy_warnings, False

        if not policy_result.get("success", False):
            policy_warnings.append("Policy retrieval was unsuccessful.")
            return policy_warnings, False

        retrieved = policy_result.get("retrieved_policies")
        if not retrieved:
            policy_warnings.append("No supporting policy sources found.")
            return policy_warnings, False

        valid_citations = sum(
            1
            for item in retrieved
            if isinstance(item, dict)
            and str(item.get("source") or "").strip()
            and str(item.get("content") or "").strip()
        )
        if valid_citations == 0:
            policy_warnings.append("Retrieved policy entries are missing source citations or text.")
            return policy_warnings, False

        verification = policy_result.get("policy_verification") or {}
        verified = bool(
            verification.get("official_verification_completed") is True
            and not policy_result.get("verification_required", True)
        )
        if not verified:
            policy_warnings.append(
                "Policy excerpts retrieved, but official airline verification and eligibility checks remain required."
            )

        return policy_warnings, verified

    def validate_recommendation(
        self,
        flights: list[dict[str, Any]] | None,
        policy_result: dict[str, Any] | None = None,
        mct_minutes: int | None = None,
        airport_mct: dict[str, int] | None = None,
    ) -> dict[str, Any]:
        """Validate ranked flights, connections/MCT, policy evidence, and booking safeguards."""
        errors: list[str] = []
        warnings: list[str] = []
        validated_flights: list[dict[str, Any]] = []

        if not flights:
            errors.append("No alternative flights available.")
        else:
            for index, flight in enumerate(flights):
                entry, f_errors, f_warnings = self._validate_single_flight(
                    index,
                    flight,
                    mct_minutes=mct_minutes,
                    airport_mct=airport_mct,
                )
                validated_flights.append(entry)
                errors.extend(f_errors)
                warnings.extend(f_warnings)

            warnings.extend(self._validate_ranking_consistency(flights))

        policy_warnings, policy_verified = self._validate_policy_evidence(policy_result)
        warnings.extend(policy_warnings)

        # Safeguard notices: search results do not confirm bookable inventory.
        warnings.append(
            "Search results do not confirm live seat inventory or bookable fares."
        )
        warnings.append("Human approval is required before booking.")

        has_flight_review = any(
            item["validation_status"] == "REVIEW REQUIRED" for item in validated_flights
        )
        has_non_policy_warning = len(warnings) - len(policy_warnings) - 2 > 0

        if errors:
            overall_status = "FAIL"
        elif has_non_policy_warning:
            overall_status = "WARNING"
        elif not policy_verified or has_flight_review:
            overall_status = "REVIEW REQUIRED"
        else:
            overall_status = "PASS"

        return {
            "valid": len(errors) == 0,
            "status": overall_status,
            "errors": errors,
            "warnings": warnings,
            "validated_flights": validated_flights,
            "checks_summary": {
                "total_flights_checked": len(validated_flights),
                "pass_count": sum(1 for f in validated_flights if f["validation_status"] == "PASS"),
                "warning_count": sum(1 for f in validated_flights if f["validation_status"] == "WARNING"),
                "review_required_count": sum(
                    1 for f in validated_flights if f["validation_status"] == "REVIEW REQUIRED"
                ),
                "fail_count": sum(1 for f in validated_flights if f["validation_status"] == "FAIL"),
                "policy_verified": policy_verified,
            },
            "bookable_confirmed": False,
            "human_approval_required": True,
            "booking_authorized": False,
        }
