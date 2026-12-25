"""Persistent human approval safeguards and pre-approval rechecks for AeroGuard AI."""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

from agents.validation_agent import ValidationAgent
from database.db import db_session, init_db

logger = logging.getLogger(__name__)


class ApprovalManager:
    """Manage explicit passenger approval with duplicate-prevention and booking safeguards."""

    def __init__(self, db_path: str | Path | None = None) -> None:
        self.db_path = init_db(db_path)
        self._validator = ValidationAgent()

    @staticmethod
    def _row_to_dict(row: Any) -> dict[str, Any]:
        return {
            "case_id": row["case_id"],
            "passenger_key": row["passenger_key"],
            "selected_flight_number": row["selected_flight_number"],
            "selected_airline": row["selected_airline"],
            "search_fare": row["search_fare"],
            "approval_status": row["approval_status"],
            "booking_authorized": bool(row["booking_authorized"]),
            "approved_at": row["approved_at"],
            "notes": row["notes"],
        }

    def get_approval(self, case_id: str) -> dict[str, Any] | None:
        """Fetch an existing approval record for case_id if present."""
        cid = str(case_id or "").strip()
        if not cid:
            return None
        with db_session(self.db_path) as conn:
            row = conn.execute(
                "SELECT * FROM recovery_approvals WHERE case_id = ?;",
                (cid,),
            ).fetchone()
        return self._row_to_dict(row) if row is not None else None

    def list_approvals(self) -> list[dict[str, Any]]:
        """List all recorded approval decisions ordered newest first."""
        with db_session(self.db_path) as conn:
            rows = conn.execute(
                "SELECT * FROM recovery_approvals ORDER BY approved_at DESC;"
            ).fetchall()
        return [self._row_to_dict(row) for row in rows]

    def recheck_before_approval(
        self,
        case_data: dict[str, Any],
        selected_flight: dict[str, Any],
        flight_search_fn: Callable[[str, str, str], dict[str, Any]] | None = None,
        mct_minutes: int | None = None,
    ) -> dict[str, Any]:
        """Re-validate the selected flight and optionally recheck live search results."""
        normalized_flight = {
            "airline": selected_flight.get("airline"),
            "flight_number": selected_flight.get("flight_number") or selected_flight.get("flight_code"),
            "departure": selected_flight.get("departure"),
            "arrival": selected_flight.get("arrival"),
            "duration": selected_flight.get("duration") or selected_flight.get("duration_min"),
            "stops": selected_flight.get("stops", 0),
            "price": selected_flight.get("price") or selected_flight.get("price_inr"),
            "layovers": selected_flight.get("layovers"),
            "segments": selected_flight.get("segments"),
            "waiting_time": selected_flight.get("waiting_time") or selected_flight.get("layover_min"),
            "hub_code": selected_flight.get("hub_code"),
        }

        validation = self._validator.validate_recommendation(
            [normalized_flight],
            case_data.get("Policy"),
            mct_minutes=mct_minutes,
        )

        live_recheck: dict[str, Any] = {
            "attempted": False,
            "matched_in_search": None,
            "updated_fare": None,
            "note": "Live search recheck was not requested.",
        }

        if flight_search_fn is not None:
            origin = str(case_data.get("Departure") or "").strip()
            dest = str(case_data.get("Destination") or "").strip()
            travel_date = str(case_data.get("Date") or "").strip()
            target_code = str(normalized_flight.get("flight_number") or "").strip()

            if origin and dest and travel_date:
                live_recheck["attempted"] = True
                try:
                    search_res = flight_search_fn(origin, dest, travel_date)
                    if search_res.get("success"):
                        flights = search_res.get("flights") or []
                        match = next(
                            (
                                f
                                for f in flights
                                if str(f.get("flight_number") or "").strip() == target_code
                            ),
                            None,
                        )
                        if match:
                            live_recheck["matched_in_search"] = True
                            live_recheck["updated_fare"] = match.get("price")
                            live_recheck["note"] = (
                                f"Flight {target_code} still appears in search results "
                                f"(latest search fare: {match.get('price')}). "
                                "Seat inventory remains unconfirmed by airline."
                            )
                        else:
                            live_recheck["matched_in_search"] = False
                            live_recheck["note"] = (
                                f"Flight {target_code} was not returned in the latest search recheck."
                            )
                    else:
                        live_recheck["note"] = f"Live recheck failed: {search_res.get('error', 'unknown error')}"
                except Exception as exc:
                    live_recheck["note"] = f"Live recheck error: {exc}"

        return {
            "validation": validation,
            "live_recheck": live_recheck,
            "safe_to_approve": bool(validation.get("valid", False)),
            "booking_authorized": False,
        }

    def record_approval(
        self,
        case_id: str,
        selected_flight: dict[str, Any],
        *,
        explicit_confirmation: bool,
        passenger_key: str = "",
        notes: str = "",
        booking_api_authorized: bool = False,
    ) -> dict[str, Any]:
        """Record human approval while preventing duplicate approvals and unauthorized bookings."""
        cid = str(case_id or "").strip()
        if not cid:
            return {"approved": False, "error": "Case ID is required to record approval."}

        if not explicit_confirmation:
            return {
                "approved": False,
                "error": "Explicit passenger confirmation is required before recording approval.",
            }

        if not isinstance(selected_flight, dict):
            return {"approved": False, "error": "Selected flight details are required."}

        flight_number = str(
            selected_flight.get("flight_number") or selected_flight.get("flight_code") or ""
        ).strip()
        if not flight_number:
            return {"approved": False, "error": "Selected flight number is missing."}

        validation_status = str(selected_flight.get("validation_status") or "").upper()
        if validation_status == "FAIL":
            return {
                "approved": False,
                "error": "Cannot approve a flight that failed validation.",
            }

        existing = self.get_approval(cid)
        if existing is not None:
            return {
                "approved": False,
                "duplicate": True,
                "existing_approval": existing,
                "error": f"Case {cid} has already been approved ({existing['selected_flight_number']}). Duplicate approval blocked.",
            }

        raw_fare = selected_flight.get("price_inr", selected_flight.get("price"))
        fare_val: float | None = None
        if raw_fare is not None:
            try:
                fare_val = float(raw_fare)
            except (TypeError, ValueError):
                fare_val = None

        # Only permit booking_authorized when an authorized booking integration exists;
        # AeroGuard AI currently has no live airline booking API connected.
        effective_booking_auth = bool(booking_api_authorized and False)
        now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

        with db_session(self.db_path) as conn:
            conn.execute(
                """
                INSERT INTO recovery_approvals (
                    case_id,
                    passenger_key,
                    selected_flight_number,
                    selected_airline,
                    search_fare,
                    approval_status,
                    booking_authorized,
                    approved_at,
                    notes
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?);
                """,
                (
                    cid,
                    str(passenger_key or "").strip().lower(),
                    flight_number,
                    str(selected_flight.get("airline") or "").strip(),
                    fare_val,
                    "approved",
                    1 if effective_booking_auth else 0,
                    now_iso,
                    str(notes or "").strip(),
                ),
            )

        record = self.get_approval(cid)
        return {
            "approved": True,
            "duplicate": False,
            "approval": record,
            "booking_authorized": False,
            "booking_status": "Approved locally — not booked (no airline booking API connected)",
        }
