"""Unified authentication, server-side RBAC, and per-user UI preferences."""

from __future__ import annotations

import base64
import hashlib
import json
import os
import secrets
import struct
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

import bcrypt
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec, padding, rsa

from database.db import db_session, init_db

VALID_ROLES: tuple[str, ...] = ("passenger", "operator", "admin")

ROLE_TO_PORTAL: dict[str, str] = {
    "passenger": "Passenger Portal",
    "operator": "Airport Operations Command Center",
    "admin": "Administrator Portal",
}

ROLE_ALLOWED_PAGES: dict[str, tuple[str, ...]] = {
    "passenger": (
        "Dashboard",
        "Global Flights",
        "Airports",
        "AI Recovery",
        "Reports",
        "Settings",
    ),
    "operator": (
        "Dashboard",
        "Global Flights",
        "Airports",
        "Flight Monitoring",
        "AI Recovery",
        "AI Agents",
        "Reports",
        "Settings",
    ),
    "admin": (
        "Dashboard",
        "Global Flights",
        "Airports",
        "Flight Monitoring",
        "AI Recovery",
        "AI Agents",
        "Reports",
        "Admin",
        "Settings",
    ),
}

DEFAULT_DASHBOARD_LAYOUT: list[dict[str, Any]] = [
    {"id": "global_map", "title": "Global Aviation Map", "visible": True, "width": 12},
    {"id": "airport_ops", "title": "Airport Weather & Runway Ops", "visible": True, "width": 6},
    {"id": "alerts_recovery", "title": "Alerts & Pending Approvals", "visible": True, "width": 6},
    {"id": "agent_timeline", "title": "Multi-Agent Timeline & Events", "visible": True, "width": 12},
]


class PermissionErrorRBAC(PermissionError):
    """Raised when an authenticated user lacks backend role permissions."""


class AuthManager:
    """Manage bcrypt-authenticated users, role enforcement, and user UI preferences."""

    def __init__(self, db_path: str | Path | None = None) -> None:
        self.db_path = init_db(db_path)

    @staticmethod
    def _now_iso() -> str:
        return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    @staticmethod
    def _b64u_encode(raw: bytes) -> str:
        return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")

    @staticmethod
    def _b64u_decode(val: str) -> bytes:
        s = str(val or "").strip()
        if not s:
            return b""
        pad = "=" * ((4 - len(s) % 4) % 4)
        return base64.urlsafe_b64decode(s + pad)

    @staticmethod
    def normalize_username(username: str) -> str:
        return str(username or "").strip().lower()

    @staticmethod
    def hash_password(password: str) -> str:
        if not isinstance(password, str) or len(password) < 4:
            raise ValueError("Password must be at least 4 characters long.")
        return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")

    @staticmethod
    def verify_password(password: str, password_hash: str) -> bool:
        if not password or not password_hash:
            return False
        try:
            return bcrypt.checkpw(password.encode("utf-8"), password_hash.encode("utf-8"))
        except ValueError:
            return False

    @staticmethod
    def portal_for_role(role: str) -> str:
        return ROLE_TO_PORTAL.get(role, "Passenger Portal")

    @staticmethod
    def allowed_pages_for_role(role: str) -> tuple[str, ...]:
        return ROLE_ALLOWED_PAGES.get(role, ROLE_ALLOWED_PAGES["passenger"])

    @staticmethod
    def can_access_page(user: dict[str, Any] | None, page: str) -> bool:
        if not isinstance(user, dict) or not user.get("is_active", False):
            return False
        role = str(user.get("role") or "")
        return page in ROLE_ALLOWED_PAGES.get(role, ())

    @staticmethod
    def require_role(user: dict[str, Any] | None, allowed_roles: tuple[str, ...]) -> None:
        if not isinstance(user, dict) or not user.get("is_active", False):
            raise PermissionErrorRBAC("Active authenticated user required.")
        if user.get("role") not in allowed_roles:
            raise PermissionErrorRBAC(
                f"Role '{user.get('role')}' is not authorized for this action."
            )

    def log_event(self, username: str, role: str, action: str, details: str = "") -> None:
        with db_session(self.db_path) as conn:
            conn.execute(
                """
                INSERT INTO audit_events (timestamp, username, role, action, details)
                VALUES (?, ?, ?, ?, ?);
                """,
                (self._now_iso(), username, role, action, details),
            )

    def list_audit_events(self, actor: dict[str, Any], limit: int = 50) -> list[dict[str, Any]]:
        self.require_role(actor, ("admin", "operator"))
        with db_session(self.db_path) as conn:
            rows = conn.execute(
                "SELECT * FROM audit_events ORDER BY id DESC LIMIT ?;",
                (int(limit),),
            ).fetchall()
        return [dict(r) for r in rows]

    def get_user(self, username: str) -> dict[str, Any] | None:
        uname = self.normalize_username(username)
        if not uname:
            return None
        with db_session(self.db_path) as conn:
            row = conn.execute(
                """
                SELECT username, email, full_name, role, is_active, created_at, last_login_at, login_count
                FROM users WHERE username = ?;
                """,
                (uname,),
            ).fetchone()
        if row is None:
            return None
        data = dict(row)
        data["is_active"] = bool(data["is_active"])
        data["portal"] = self.portal_for_role(data["role"])
        return data

    def list_users(self, actor: dict[str, Any]) -> list[dict[str, Any]]:
        self.require_role(actor, ("admin",))
        with db_session(self.db_path) as conn:
            rows = conn.execute(
                """
                SELECT username, email, full_name, role, is_active, created_at, last_login_at, login_count
                FROM users ORDER BY created_at ASC;
                """
            ).fetchall()
        result: list[dict[str, Any]] = []
        for row in rows:
            item = dict(row)
            item["is_active"] = bool(item["is_active"])
            item["portal"] = self.portal_for_role(item["role"])
            result.append(item)
        return result

    def _insert_user(
        self,
        username: str,
        password: str,
        *,
        role: str,
        full_name: str = "",
        email: str = "",
    ) -> dict[str, Any]:
        uname = self.normalize_username(username)
        if not uname or len(uname) < 3:
            raise ValueError("Username must be at least 3 characters.")
        if role not in VALID_ROLES:
            raise ValueError(f"Invalid role '{role}'. Must be one of {VALID_ROLES}.")

        pw_hash = self.hash_password(password)
        now = self._now_iso()
        with db_session(self.db_path) as conn:
            existing = conn.execute(
                "SELECT username FROM users WHERE username = ?;", (uname,)
            ).fetchone()
            if existing is not None:
                raise ValueError(f"User '{uname}' already exists.")
            conn.execute(
                """
                INSERT INTO users (username, email, full_name, role, password_hash, is_active, created_at)
                VALUES (?, ?, ?, ?, ?, 1, ?);
                """,
                (uname, email.strip().lower(), full_name.strip(), role, pw_hash, now),
            )
            conn.execute(
                """
                INSERT OR IGNORE INTO user_ui_preferences (username, updated_at, dashboard_layout)
                VALUES (?, ?, ?);
                """,
                (uname, now, json.dumps(DEFAULT_DASHBOARD_LAYOUT)),
            )

        user = self.get_user(uname)
        assert user is not None
        return user

    def register_passenger(
        self,
        username: str,
        password: str,
        *,
        full_name: str = "",
        email: str = "",
    ) -> dict[str, Any]:
        """Public self-registration strictly assigns the 'passenger' role on the backend."""
        user = self._insert_user(
            username,
            password,
            role="passenger",
            full_name=full_name,
            email=email,
        )
        self.log_event(user["username"], "passenger", "REGISTER", "Self-registered passenger account")
        return user

    def create_user_by_admin(
        self,
        actor: dict[str, Any],
        username: str,
        password: str,
        *,
        role: str,
        full_name: str = "",
        email: str = "",
    ) -> dict[str, Any]:
        """Allow administrators to provision accounts with explicit roles."""
        self.require_role(actor, ("admin",))
        user = self._insert_user(
            username,
            password,
            role=role,
            full_name=full_name,
            email=email,
        )
        self.log_event(
            actor["username"],
            actor["role"],
            "CREATE_USER",
            f"Created user '{user['username']}' with role '{role}'",
        )
        return user

    def update_user_role(
        self,
        actor: dict[str, Any],
        target_username: str,
        new_role: str,
        *,
        is_active: bool | None = None,
    ) -> dict[str, Any]:
        """Update a user's role or activation state (admin only)."""
        self.require_role(actor, ("admin",))
        if new_role not in VALID_ROLES:
            raise ValueError(f"Invalid role '{new_role}'.")
        uname = self.normalize_username(target_username)
        existing = self.get_user(uname)
        if existing is None:
            raise ValueError(f"User '{uname}' not found.")
        if uname == actor["username"] and (new_role != "admin" or is_active is False):
            raise ValueError("Administrators cannot demote or deactivate their own active account.")

        active_flag = int(existing["is_active"] if is_active is None else bool(is_active))
        with db_session(self.db_path) as conn:
            conn.execute(
                "UPDATE users SET role = ?, is_active = ? WHERE username = ?;",
                (new_role, active_flag, uname),
            )
        self.log_event(
            actor["username"],
            actor["role"],
            "UPDATE_ROLE",
            f"Updated '{uname}' -> role={new_role}, active={bool(active_flag)}",
        )
        updated = self.get_user(uname)
        assert updated is not None
        return updated

    def ensure_bootstrap_accounts(self) -> list[str]:
        """Seed initial role accounts from environment passwords if no users exist yet."""
        with db_session(self.db_path) as conn:
            count_row = conn.execute("SELECT COUNT(*) AS cnt FROM users;").fetchone()
            if count_row and int(count_row["cnt"]) > 0:
                return []

        base_pw = os.getenv("AEROGUARD_PASSWORD", "").strip()
        admin_pw = os.getenv("AEROGUARD_ADMIN_PASSWORD", "").strip() or base_pw
        ops_pw = os.getenv("AEROGUARD_OPERATOR_PASSWORD", "").strip() or base_pw
        pax_pw = os.getenv("AEROGUARD_PASSENGER_PASSWORD", "").strip() or base_pw

        created: list[str] = []
        for uname, pw, role, name in (
            ("admin", admin_pw, "admin", "System Administrator"),
            ("ops", ops_pw, "operator", "Airport Operations Controller"),
            ("passenger", pax_pw, "passenger", "Demo Passenger"),
        ):
            if pw and len(pw) >= 4:
                self._insert_user(
                    uname,
                    pw,
                    role=role,
                    full_name=name,
                    email=f"{uname}@aeroguard.local",
                )
                created.append(uname)
        return created

    def authenticate(self, username: str, password: str) -> dict[str, Any]:
        """Verify credentials and return user record + portal redirect target."""
        uname = self.normalize_username(username)
        if not uname or not password:
            return {"authenticated": False, "error": "Username and password are required."}

        with db_session(self.db_path) as conn:
            row = conn.execute("SELECT * FROM users WHERE username = ?;", (uname,)).fetchone()

        if row is None or not self.verify_password(password, row["password_hash"]):
            self.log_event(uname or "anonymous", "anonymous", "LOGIN_FAILED", "Invalid credentials")
            return {"authenticated": False, "error": "Invalid username or password."}

        if not bool(row["is_active"]):
            self.log_event(uname, row["role"], "LOGIN_BLOCKED", "Account disabled")
            return {"authenticated": False, "error": "This account is deactivated."}

        prev_login_count = int(row["login_count"] or 0)
        return self._complete_login(
            uname,
            prev_login_count,
            action="LOGIN_SUCCESS",
            details=f"Password verified",
        )

    def _complete_login(
        self,
        uname: str,
        prev_login_count: int,
        *,
        action: str,
        details: str,
    ) -> dict[str, Any]:
        """Finalize login accounting, audit event, and RBAC portal payload."""
        now = self._now_iso()
        with db_session(self.db_path) as conn:
            conn.execute(
                "UPDATE users SET last_login_at = ?, login_count = ? WHERE username = ?;",
                (now, prev_login_count + 1, uname),
            )

        user = self.get_user(uname)
        assert user is not None
        self.log_event(uname, user["role"], action, f"{details} -> {user['portal']}")
        return {
            "authenticated": True,
            "user": user,
            "portal": user["portal"],
            "is_first_login": prev_login_count == 0,
        }

    def get_ui_preferences(self, username: str) -> dict[str, Any]:
        """Fetch saved theme, animation, cinematic, airport, and layout prefs for user."""
        uname = self.normalize_username(username)
        defaults = {
            "username": uname,
            "theme": "light",
            "reduced_motion": False,
            "cinematic_mode": "smart",
            "sound_enabled": False,
            "preferred_airport": "DEL",
            "last_airport": "DEL",
            "onboarding_airport_done": False,
            "dashboard_layout": [dict(p) for p in DEFAULT_DASHBOARD_LAYOUT],
        }
        if not uname:
            return defaults

        with db_session(self.db_path) as conn:
            row = conn.execute(
                "SELECT * FROM user_ui_preferences WHERE username = ?;", (uname,)
            ).fetchone()

        if row is None:
            return defaults

        try:
            layout = json.loads(row["dashboard_layout"] or "[]")
            if not isinstance(layout, list) or not layout:
                layout = [dict(p) for p in DEFAULT_DASHBOARD_LAYOUT]
        except ValueError:
            layout = [dict(p) for p in DEFAULT_DASHBOARD_LAYOUT]

        return {
            "username": uname,
            "theme": row["theme"] if row["theme"] in ("light", "dark") else "light",
            "reduced_motion": bool(row["reduced_motion"]),
            "cinematic_mode": (
                row["cinematic_mode"] if row["cinematic_mode"] in ("smart", "always", "skip") else "smart"
            ),
            "sound_enabled": bool(row["sound_enabled"]),
            "preferred_airport": str(row["preferred_airport"] or "DEL").upper(),
            "last_airport": str(row["last_airport"] or "DEL").upper(),
            "onboarding_airport_done": bool(row["onboarding_airport_done"]),
            "dashboard_layout": layout,
        }

    def save_ui_preferences(self, username: str, updates: dict[str, Any]) -> dict[str, Any]:
        """Persist per-user UI, theme, cinematic, airport, and layout preferences."""
        uname = self.normalize_username(username)
        if not uname:
            raise ValueError("Username is required.")

        current = self.get_ui_preferences(uname)
        theme = updates.get("theme", current["theme"])
        if theme not in ("light", "dark"):
            theme = "light"

        cinematic_mode = updates.get("cinematic_mode", current["cinematic_mode"])
        if cinematic_mode not in ("smart", "always", "skip"):
            cinematic_mode = "smart"

        reduced_motion = bool(updates.get("reduced_motion", current["reduced_motion"]))
        sound_enabled = bool(updates.get("sound_enabled", current["sound_enabled"]))
        preferred_airport = str(updates.get("preferred_airport", current["preferred_airport"]) or "DEL").upper()[:3]
        last_airport = str(updates.get("last_airport", current["last_airport"]) or "DEL").upper()[:3]
        onboarding_done = bool(updates.get("onboarding_airport_done", current["onboarding_airport_done"]))
        layout = updates.get("dashboard_layout", current["dashboard_layout"])
        if not isinstance(layout, list) or not layout:
            layout = [dict(p) for p in DEFAULT_DASHBOARD_LAYOUT]

        now = self._now_iso()
        with db_session(self.db_path) as conn:
            conn.execute(
                """
                INSERT INTO user_ui_preferences (
                    username, theme, reduced_motion, cinematic_mode, sound_enabled,
                    preferred_airport, last_airport, onboarding_airport_done, dashboard_layout, updated_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(username) DO UPDATE SET
                    theme = excluded.theme,
                    reduced_motion = excluded.reduced_motion,
                    cinematic_mode = excluded.cinematic_mode,
                    sound_enabled = excluded.sound_enabled,
                    preferred_airport = excluded.preferred_airport,
                    last_airport = excluded.last_airport,
                    onboarding_airport_done = excluded.onboarding_airport_done,
                    dashboard_layout = excluded.dashboard_layout,
                    updated_at = excluded.updated_at;
                """,
                (
                    uname,
                    theme,
                    int(reduced_motion),
                    cinematic_mode,
                    int(sound_enabled),
                    preferred_airport,
                    last_airport,
                    int(onboarding_done),
                    json.dumps(layout),
                    now,
                ),
            )
        return self.get_ui_preferences(uname)

    # ==========================================
    # WEBAUTHN BIOMETRIC & FACE LOCK AUTHENTICATION
    # ==========================================

    def list_biometric_credentials(self, username: str | None = None) -> list[dict[str, Any]]:
        """List registered WebAuthn biometric/face-lock credentials (optionally filtered by user)."""
        with db_session(self.db_path) as conn:
            if username:
                uname = self.normalize_username(username)
                rows = conn.execute(
                    """
                    SELECT credential_id, username, alg, sign_count, device_label, created_at, last_used_at
                    FROM user_biometrics WHERE username = ? ORDER BY created_at DESC;
                    """,
                    (uname,),
                ).fetchall()
            else:
                rows = conn.execute(
                    """
                    SELECT credential_id, username, alg, sign_count, device_label, created_at, last_used_at
                    FROM user_biometrics ORDER BY created_at DESC;
                    """
                ).fetchall()
        return [dict(r) for r in rows]

    def delete_biometric_credential(self, actor: dict[str, Any], credential_id: str) -> bool:
        """Delete a registered biometric credential owned by the authenticated user (or admin)."""
        if not isinstance(actor, dict) or not actor.get("is_active", False):
            raise PermissionErrorRBAC("Active authenticated user required.")
        with db_session(self.db_path) as conn:
            row = conn.execute(
                "SELECT username FROM user_biometrics WHERE credential_id = ?;",
                (credential_id,),
            ).fetchone()
            if row is None:
                return False
            if row["username"] != actor["username"] and actor.get("role") != "admin":
                raise PermissionErrorRBAC("Cannot revoke another user's biometric credential.")
            conn.execute("DELETE FROM user_biometrics WHERE credential_id = ?;", (credential_id,))
        self.log_event(actor["username"], actor["role"], "BIOMETRIC_REVOKED", f"Removed {credential_id[:16]}...")
        return True

    def issue_biometric_challenge(
        self,
        *,
        purpose: str,
        username: str | None = None,
    ) -> dict[str, Any]:
        """Issue a single-use cryptographic WebAuthn challenge bound to purpose ('register' | 'authenticate')."""
        if purpose not in ("register", "authenticate"):
            raise ValueError("Challenge purpose must be 'register' or 'authenticate'.")
        uname = self.normalize_username(username or "")
        if purpose == "register":
            user = self.get_user(uname)
            if user is None or not user["is_active"]:
                raise ValueError("Active account required for biometric enrollment.")

        creds = self.list_biometric_credentials(uname or None)
        if purpose == "authenticate" and not creds:
            raise ValueError(
                "No Biometric / Face Lock credential enrolled yet. Sign in with password first and enroll under Settings."
            )

        challenge = self._b64u_encode(secrets.token_bytes(32))
        expires_at = (datetime.now(timezone.utc) + timedelta(minutes=5)).strftime("%Y-%m-%dT%H:%M:%SZ")
        with db_session(self.db_path) as conn:
            # Prune old expired challenges opportunistically
            conn.execute("DELETE FROM biometric_challenges WHERE expires_at < ?;", (self._now_iso(),))
            conn.execute(
                """
                INSERT INTO biometric_challenges (challenge_b64, username, purpose, expires_at, used)
                VALUES (?, ?, ?, ?, 0);
                """,
                (challenge, uname, purpose, expires_at),
            )

        return {
            "challenge": challenge,
            "username": uname,
            "purpose": purpose,
            "allow_credentials": [
                {"id": c["credential_id"], "type": "public-key", "transports": ["internal", "hybrid"]}
                for c in creds
            ],
        }

    def _consume_biometric_challenge(self, challenge: str, expected_purpose: str) -> dict[str, Any]:
        """Validate and atomically mark a single-use biometric challenge as consumed."""
        now = self._now_iso()
        with db_session(self.db_path) as conn:
            row = conn.execute(
                "SELECT * FROM biometric_challenges WHERE challenge_b64 = ?;",
                (challenge,),
            ).fetchone()
            if row is None or int(row["used"]) != 0 or row["purpose"] != expected_purpose:
                raise ValueError("Invalid or already-used biometric challenge.")
            if row["expires_at"] < now:
                raise ValueError("Biometric challenge expired. Please try again.")
            conn.execute(
                "UPDATE biometric_challenges SET used = 1 WHERE challenge_b64 = ?;",
                (challenge,),
            )
            return dict(row)

    @staticmethod
    def _parse_client_data(client_data_b64: str, expected_type: str) -> tuple[bytes, dict[str, Any], str]:
        raw = AuthManager._b64u_decode(client_data_b64)
        if not raw:
            raise ValueError("Missing clientDataJSON.")
        obj = json.loads(raw.decode("utf-8"))
        if obj.get("type") != expected_type:
            raise ValueError(f"Unexpected WebAuthn ceremony type '{obj.get('type')}'.")
        origin = str(obj.get("origin") or "")
        parsed = urlparse(origin)
        host = (parsed.hostname or "").lower()
        if not host:
            raise ValueError("Invalid WebAuthn origin.")
        return raw, obj, host

    @staticmethod
    def _parse_auth_data(auth_data_b64: str, expected_host: str, *, require_uv: bool) -> tuple[bytes, int, int]:
        raw = AuthManager._b64u_decode(auth_data_b64)
        if len(raw) < 37:
            raise ValueError("Malformed WebAuthn authenticatorData.")
        rp_id_hash = raw[:32]
        flags = raw[32]
        sign_count = struct.unpack(">I", raw[33:37])[0]
        if rp_id_hash != hashlib.sha256(expected_host.encode("utf-8")).digest():
            raise ValueError("WebAuthn RP ID hash mismatch.")
        if not (flags & 0x01):  # UP: User Present
            raise ValueError("Biometric user-presence check failed.")
        if require_uv and not (flags & 0x04):  # UV: User Verified (Face / Fingerprint / PIN)
            raise ValueError("Biometric user-verification (Face/Fingerprint) flag not set.")
        return raw, flags, sign_count

    def register_biometric_credential(
        self,
        authenticated_user: dict[str, Any],
        *,
        credential_id: str,
        public_key_spki_b64: str,
        client_data_json_b64: str,
        authenticator_data_b64: str,
        alg: int = -7,
        device_label: str = "Windows Hello / Face Lock",
    ) -> dict[str, Any]:
        """Verify and enroll a WebAuthn platform biometric/face-lock public key for an active user."""
        if not isinstance(authenticated_user, dict) or not authenticated_user.get("is_active", False):
            raise PermissionErrorRBAC("Authenticated active account required to enroll biometrics.")

        uname = self.normalize_username(authenticated_user["username"])
        _, client_obj, host = self._parse_client_data(client_data_json_b64, "webauthn.create")
        ch_row = self._consume_biometric_challenge(str(client_obj.get("challenge") or ""), "register")
        if ch_row["username"] != uname:
            raise ValueError("Biometric registration challenge does not match authenticated user.")

        _, _, sign_count = self._parse_auth_data(authenticator_data_b64, host, require_uv=True)

        spki_bytes = self._b64u_decode(public_key_spki_b64)
        if not spki_bytes:
            raise ValueError("Browser did not return a public key. Use Chrome, Edge, or Firefox.")
        pub_key = serialization.load_der_public_key(spki_bytes)
        if not isinstance(pub_key, (ec.EllipticCurvePublicKey, rsa.RSAPublicKey)):
            raise ValueError("Unsupported biometric public key algorithm.")

        clean_cred = str(credential_id or "").strip()
        if not clean_cred:
            raise ValueError("Missing credential ID.")

        now = self._now_iso()
        clean_label = str(device_label or "Windows Hello / Face Lock").strip()[:80]
        with db_session(self.db_path) as conn:
            conn.execute(
                """
                INSERT INTO user_biometrics (
                    credential_id, username, public_key_spki_b64, alg, sign_count, device_label, created_at, last_used_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, '')
                ON CONFLICT(credential_id) DO UPDATE SET
                    username = excluded.username,
                    public_key_spki_b64 = excluded.public_key_spki_b64,
                    alg = excluded.alg,
                    device_label = excluded.device_label;
                """,
                (clean_cred, uname, self._b64u_encode(spki_bytes), int(alg), int(sign_count), clean_label, now),
            )
        self.log_event(uname, authenticated_user["role"], "BIOMETRIC_ENROLLED", clean_label)
        return {
            "credential_id": clean_cred,
            "username": uname,
            "device_label": clean_label,
            "created_at": now,
        }

    def authenticate_biometric(
        self,
        *,
        credential_id: str,
        client_data_json_b64: str,
        authenticator_data_b64: str,
        signature_b64: str,
        expected_username: str | None = None,
    ) -> dict[str, Any]:
        """Cryptographically verify a W3C WebAuthn assertion and authenticate the owning user."""
        clean_cred = str(credential_id or "").strip()
        if not clean_cred:
            return {"authenticated": False, "error": "Missing biometric credential ID."}

        with db_session(self.db_path) as conn:
            cred_row = conn.execute(
                "SELECT * FROM user_biometrics WHERE credential_id = ?;",
                (clean_cred,),
            ).fetchone()
            if cred_row is None:
                self.log_event("anonymous", "anonymous", "BIOMETRIC_LOGIN_FAILED", "Unknown credential ID")
                return {"authenticated": False, "error": "Unrecognized biometric key. Enroll it in Settings first."}
            user_row = conn.execute(
                "SELECT * FROM users WHERE username = ?;",
                (cred_row["username"],),
            ).fetchone()

        if user_row is None or not bool(user_row["is_active"]):
            return {"authenticated": False, "error": "Account is unavailable or deactivated."}

        uname = cred_row["username"]
        if expected_username and self.normalize_username(expected_username) != uname:
            return {"authenticated": False, "error": "Biometric credential does not belong to that username."}

        try:
            client_raw, client_obj, host = self._parse_client_data(client_data_json_b64, "webauthn.get")
            self._consume_biometric_challenge(str(client_obj.get("challenge") or ""), "authenticate")
            auth_raw, _, sign_count = self._parse_auth_data(authenticator_data_b64, host, require_uv=True)

            stored_count = int(cred_row["sign_count"] or 0)
            if stored_count > 0 and sign_count > 0 and sign_count <= stored_count:
                raise ValueError("Biometric signature counter did not advance (possible cloned key).")

            spki_bytes = self._b64u_decode(cred_row["public_key_spki_b64"])
            pub_key = serialization.load_der_public_key(spki_bytes)
            sig_bytes = self._b64u_decode(signature_b64)
            signed_payload = auth_raw + hashlib.sha256(client_raw).digest()

            if isinstance(pub_key, ec.EllipticCurvePublicKey):
                pub_key.verify(sig_bytes, signed_payload, ec.ECDSA(hashes.SHA256()))
            elif isinstance(pub_key, rsa.RSAPublicKey):
                pub_key.verify(sig_bytes, signed_payload, padding.PKCS1v15(), hashes.SHA256())
            else:
                raise ValueError("Unsupported stored biometric key type.")
        except (ValueError, InvalidSignature, Exception) as exc:
            self.log_event(uname, user_row["role"], "BIOMETRIC_LOGIN_FAILED", str(exc)[:120])
            return {"authenticated": False, "error": f"Biometric verification failed: {exc}"}

        now = self._now_iso()
        with db_session(self.db_path) as conn:
            conn.execute(
                "UPDATE user_biometrics SET sign_count = ?, last_used_at = ? WHERE credential_id = ?;",
                (max(stored_count, sign_count), now, clean_cred),
            )

        return self._complete_login(
            uname,
            int(user_row["login_count"] or 0),
            action="BIOMETRIC_LOGIN_SUCCESS",
            details=f"Verified Windows Hello / Biometric ({cred_row['device_label']})",
        )
