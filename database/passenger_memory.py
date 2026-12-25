"""Consent-gated passenger preference memory backed by SQLite."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from database.db import db_session, init_db


class PassengerMemoryStore:
    """Store, retrieve, update, and delete passenger preferences with explicit consent."""

    VALID_DEPARTURE_WINDOWS = ("", "morning", "afternoon", "evening", "night")
    VALID_CABINS = ("Economy", "Premium Economy", "Business", "First")

    def __init__(self, db_path: str | Path | None = None) -> None:
        self.db_path = init_db(db_path)

    @staticmethod
    def normalize_key(identifier: str) -> str:
        """Normalize an email or passenger identifier into a stable lookup key."""
        return str(identifier or "").strip().lower()

    @staticmethod
    def _parse_airlines(raw: Any) -> list[str]:
        if raw is None:
            return []
        if isinstance(raw, str):
            items = [part.strip() for part in raw.split(",")]
        elif isinstance(raw, (list, tuple, set)):
            items = [str(part).strip() for part in raw]
        else:
            raise ValueError("preferred_airlines must be a list or comma-separated string.")
        return list(dict.fromkeys(item for item in items if item))

    @classmethod
    def _validate_fields(
        cls,
        *,
        preferred_departure_window: str = "",
        max_budget: float | None = None,
        max_layovers: int | None = None,
        preferred_cabin: str = "Economy",
    ) -> tuple[str, float | None, int | None, str]:
        window = str(preferred_departure_window or "").strip().lower()
        if window not in cls.VALID_DEPARTURE_WINDOWS:
            raise ValueError(
                f"preferred_departure_window must be one of {cls.VALID_DEPARTURE_WINDOWS}."
            )

        budget_val: float | None = None
        if max_budget is not None and str(max_budget).strip() != "":
            budget_val = float(max_budget)
            if budget_val <= 0:
                raise ValueError("max_budget must be greater than zero.")

        layovers_val: int | None = None
        if max_layovers is not None and str(max_layovers).strip() != "":
            layovers_val = int(max_layovers)
            if layovers_val < 0:
                raise ValueError("max_layovers cannot be negative.")

        cabin = str(preferred_cabin or "Economy").strip() or "Economy"
        if cabin not in cls.VALID_CABINS:
            raise ValueError(f"preferred_cabin must be one of {cls.VALID_CABINS}.")

        return window, budget_val, layovers_val, cabin

    @staticmethod
    def _row_to_dict(row: Any) -> dict[str, Any]:
        try:
            airlines = json.loads(row["preferred_airlines"] or "[]")
            if not isinstance(airlines, list):
                airlines = []
        except ValueError:
            airlines = []

        return {
            "passenger_key": row["passenger_key"],
            "passenger_name": row["passenger_name"],
            "email": row["email"],
            "consent_granted": bool(row["consent_granted"]),
            "consent_timestamp": row["consent_timestamp"],
            "preferred_airlines": airlines,
            "preferred_departure_window": row["preferred_departure_window"],
            "max_budget": row["max_budget"],
            "max_layovers": row["max_layovers"],
            "preferred_cabin": row["preferred_cabin"],
            "accessibility_requirements": row["accessibility_requirements"],
            "updated_at": row["updated_at"],
        }

    def save_preferences(
        self,
        passenger_key: str,
        *,
        consent_granted: bool,
        passenger_name: str = "",
        email: str = "",
        preferred_airlines: list[str] | str | None = None,
        preferred_departure_window: str = "",
        max_budget: float | None = None,
        max_layovers: int | None = None,
        preferred_cabin: str = "Economy",
        accessibility_requirements: str = "",
    ) -> dict[str, Any]:
        """Persist passenger preferences only when explicit consent is granted."""
        key = self.normalize_key(passenger_key or email)
        if not key:
            return {"saved": False, "error": "Passenger identifier or email is required."}

        if not consent_granted:
            return {
                "saved": False,
                "error": "Explicit passenger consent is required before storing preferences.",
            }

        airlines = self._parse_airlines(preferred_airlines)
        window, budget_val, layovers_val, cabin = self._validate_fields(
            preferred_departure_window=preferred_departure_window,
            max_budget=max_budget,
            max_layovers=max_layovers,
            preferred_cabin=preferred_cabin,
        )

        now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        with db_session(self.db_path) as conn:
            conn.execute(
                """
                INSERT INTO passenger_preferences (
                    passenger_key,
                    passenger_name,
                    email,
                    consent_granted,
                    consent_timestamp,
                    preferred_airlines,
                    preferred_departure_window,
                    max_budget,
                    max_layovers,
                    preferred_cabin,
                    accessibility_requirements,
                    updated_at
                )
                VALUES (?, ?, ?, 1, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(passenger_key) DO UPDATE SET
                    passenger_name = excluded.passenger_name,
                    email = excluded.email,
                    consent_granted = 1,
                    preferred_airlines = excluded.preferred_airlines,
                    preferred_departure_window = excluded.preferred_departure_window,
                    max_budget = excluded.max_budget,
                    max_layovers = excluded.max_layovers,
                    preferred_cabin = excluded.preferred_cabin,
                    accessibility_requirements = excluded.accessibility_requirements,
                    updated_at = excluded.updated_at;
                """,
                (
                    key,
                    str(passenger_name or "").strip(),
                    str(email or "").strip().lower(),
                    now_iso,
                    json.dumps(airlines),
                    window,
                    budget_val,
                    layovers_val,
                    cabin,
                    str(accessibility_requirements or "").strip(),
                    now_iso,
                ),
            )
            conn.commit()

        saved_record = self.get_preferences(key)
        return {"saved": True, "preferences": saved_record}

    def get_preferences(self, passenger_key: str) -> dict[str, Any] | None:
        """Fetch stored preferences for a passenger if consent is active."""
        key = self.normalize_key(passenger_key)
        if not key:
            return None

        with db_session(self.db_path) as conn:
            row = conn.execute(
                "SELECT * FROM passenger_preferences WHERE passenger_key = ? AND consent_granted = 1;",
                (key,),
            ).fetchone()

        return self._row_to_dict(row) if row is not None else None

    def list_profiles(self) -> list[dict[str, Any]]:
        """List all consented passenger preference profiles ordered by most recently updated."""
        with db_session(self.db_path) as conn:
            rows = conn.execute(
                "SELECT * FROM passenger_preferences WHERE consent_granted = 1 ORDER BY updated_at DESC;"
            ).fetchall()

        return [self._row_to_dict(row) for row in rows]

    def update_preferences(
        self,
        passenger_key: str,
        updates: dict[str, Any],
    ) -> dict[str, Any]:
        """Update specific fields on an existing consented preference profile."""
        key = self.normalize_key(passenger_key)
        existing = self.get_preferences(key)
        if existing is None:
            return {"updated": False, "error": "No stored preference profile found for this passenger."}

        if updates.get("consent_granted") is False:
            self.delete_preferences(key)
            return {
                "updated": True,
                "deleted": True,
                "message": "Consent withdrawn; stored preferences have been deleted.",
            }

        merged = {
            "passenger_name": updates.get("passenger_name", existing["passenger_name"]),
            "email": updates.get("email", existing["email"]),
            "preferred_airlines": updates.get("preferred_airlines", existing["preferred_airlines"]),
            "preferred_departure_window": updates.get(
                "preferred_departure_window", existing["preferred_departure_window"]
            ),
            "max_budget": updates.get("max_budget", existing["max_budget"]),
            "max_layovers": updates.get("max_layovers", existing["max_layovers"]),
            "preferred_cabin": updates.get("preferred_cabin", existing["preferred_cabin"]),
            "accessibility_requirements": updates.get(
                "accessibility_requirements", existing["accessibility_requirements"]
            ),
        }

        res = self.save_preferences(key, consent_granted=True, **merged)
        if not res.get("saved"):
            return {"updated": False, "error": res.get("error", "Update failed.")}
        return {"updated": True, "preferences": res["preferences"]}

    def delete_preferences(self, passenger_key: str) -> bool:
        """Permanently delete stored preferences for a passenger."""
        key = self.normalize_key(passenger_key)
        if not key:
            return False

        with db_session(self.db_path) as conn:
            cursor = conn.execute(
                "DELETE FROM passenger_preferences WHERE passenger_key = ?;",
                (key,),
            )
            return cursor.rowcount > 0

    @staticmethod
    def to_decision_preferences(record: dict[str, Any] | None) -> dict[str, Any] | None:
        """Convert a stored profile record into DecisionAgent preferences."""
        if not isinstance(record, dict):
            return None

        prefs: dict[str, Any] = {}
        if record.get("preferred_airlines"):
            prefs["preferred_airlines"] = list(record["preferred_airlines"])
        if record.get("max_budget") is not None:
            prefs["max_budget"] = float(record["max_budget"])
        if record.get("max_layovers") is not None:
            prefs["max_layovers"] = int(record["max_layovers"])
        if record.get("preferred_departure_window"):
            prefs["preferred_departure_window"] = record["preferred_departure_window"]
        if record.get("preferred_cabin"):
            prefs["preferred_cabin"] = record["preferred_cabin"]
        if record.get("accessibility_requirements"):
            prefs["accessibility_requirements"] = record["accessibility_requirements"]

        return prefs or None
