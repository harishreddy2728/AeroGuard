"""SQLite database initialization and connection management for AeroGuard AI."""

from __future__ import annotations

import os
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_DB_PATH = PROJECT_ROOT / "data" / "aeroguard.db"


def get_db_path(db_path: str | Path | None = None) -> Path:
    """Resolve the SQLite database file path."""
    if db_path is not None:
        return Path(db_path)
    env_path = os.getenv("AEROGUARD_DB_PATH", "").strip()
    if env_path:
        return Path(env_path)
    return DEFAULT_DB_PATH


def get_connection(db_path: str | Path | None = None) -> sqlite3.Connection:
    """Open a SQLite connection with Row factory and foreign keys enabled."""
    target = get_db_path(db_path)
    target.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(target), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


@contextmanager
def db_session(db_path: str | Path | None = None) -> Iterator[sqlite3.Connection]:
    """Yield a managed SQLite connection that commits and explicitly closes on exit."""
    conn = get_connection(db_path)
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db(db_path: str | Path | None = None) -> Path:
    """Initialize required AeroGuard AI database tables if they do not exist."""
    target = get_db_path(db_path)
    with db_session(target) as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS passenger_preferences (
                passenger_key TEXT PRIMARY KEY,
                passenger_name TEXT NOT NULL DEFAULT '',
                email TEXT NOT NULL DEFAULT '',
                consent_granted INTEGER NOT NULL DEFAULT 0,
                consent_timestamp TEXT NOT NULL DEFAULT '',
                preferred_airlines TEXT NOT NULL DEFAULT '[]',
                preferred_departure_window TEXT NOT NULL DEFAULT '',
                max_budget REAL,
                max_layovers INTEGER,
                preferred_cabin TEXT NOT NULL DEFAULT 'Economy',
                accessibility_requirements TEXT NOT NULL DEFAULT '',
                updated_at TEXT NOT NULL
            );
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS recovery_approvals (
                case_id TEXT PRIMARY KEY,
                passenger_key TEXT NOT NULL DEFAULT '',
                selected_flight_number TEXT NOT NULL,
                selected_airline TEXT NOT NULL DEFAULT '',
                search_fare REAL,
                approval_status TEXT NOT NULL,
                booking_authorized INTEGER NOT NULL DEFAULT 0,
                approved_at TEXT NOT NULL,
                notes TEXT NOT NULL DEFAULT ''
            );
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS users (
                username TEXT PRIMARY KEY,
                email TEXT NOT NULL DEFAULT '',
                full_name TEXT NOT NULL DEFAULT '',
                role TEXT NOT NULL,
                password_hash TEXT NOT NULL,
                is_active INTEGER NOT NULL DEFAULT 1,
                created_at TEXT NOT NULL,
                last_login_at TEXT NOT NULL DEFAULT '',
                login_count INTEGER NOT NULL DEFAULT 0
            );
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS user_ui_preferences (
                username TEXT PRIMARY KEY,
                theme TEXT NOT NULL DEFAULT 'light',
                reduced_motion INTEGER NOT NULL DEFAULT 0,
                cinematic_mode TEXT NOT NULL DEFAULT 'smart',
                sound_enabled INTEGER NOT NULL DEFAULT 0,
                preferred_airport TEXT NOT NULL DEFAULT 'DEL',
                last_airport TEXT NOT NULL DEFAULT 'DEL',
                onboarding_airport_done INTEGER NOT NULL DEFAULT 0,
                dashboard_layout TEXT NOT NULL DEFAULT '',
                updated_at TEXT NOT NULL
            );
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS audit_events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                timestamp TEXT NOT NULL,
                username TEXT NOT NULL,
                role TEXT NOT NULL,
                action TEXT NOT NULL,
                details TEXT NOT NULL DEFAULT ''
            );
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS user_biometrics (
                credential_id TEXT PRIMARY KEY,
                username TEXT NOT NULL,
                public_key_spki_b64 TEXT NOT NULL,
                alg INTEGER NOT NULL DEFAULT -7,
                sign_count INTEGER NOT NULL DEFAULT 0,
                device_label TEXT NOT NULL DEFAULT 'Windows Hello / Face Lock',
                created_at TEXT NOT NULL,
                last_used_at TEXT NOT NULL DEFAULT ''
            );
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS biometric_challenges (
                challenge_b64 TEXT PRIMARY KEY,
                username TEXT NOT NULL,
                purpose TEXT NOT NULL,
                expires_at TEXT NOT NULL,
                used INTEGER NOT NULL DEFAULT 0
            );
            """
        )
    return target
