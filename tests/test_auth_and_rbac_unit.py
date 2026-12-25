"""Automated unit tests for unified auth, backend RBAC, and per-user UI preferences."""

from __future__ import annotations

import hashlib
import json
import os
import struct
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec

from auth.auth_manager import AuthManager, PermissionErrorRBAC


class TestAuthAndRBAC(unittest.TestCase):
    """Verify bcrypt authentication, backend role enforcement, and preference persistence."""

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.db_path = Path(self._tmp.name) / "auth_test.db"
        self.auth = AuthManager(db_path=self.db_path)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_bootstrap_accounts_and_first_login_tracking(self) -> None:
        with patch.dict(os.environ, {"AEROGUARD_PASSWORD": "SecretPass123"}, clear=False):
            created = self.auth.ensure_bootstrap_accounts()
        self.assertEqual(set(created), {"admin", "ops", "passenger"})

        first = self.auth.authenticate("ops", "SecretPass123")
        self.assertTrue(first["authenticated"])
        self.assertTrue(first["is_first_login"])
        self.assertEqual(first["user"]["role"], "operator")
        self.assertEqual(first["portal"], "Airport Operations Command Center")

        second = self.auth.authenticate("ops", "SecretPass123")
        self.assertTrue(second["authenticated"])
        self.assertFalse(second["is_first_login"])

    def test_passenger_self_registration_cannot_escalate_privileges(self) -> None:
        user = self.auth.register_passenger("traveler1", "Pass1234", full_name="Traveler One")
        self.assertEqual(user["role"], "passenger")
        self.assertEqual(user["portal"], "Passenger Portal")
        self.assertFalse(self.auth.can_access_page(user, "Admin"))
        self.assertFalse(self.auth.can_access_page(user, "Flight Monitoring"))
        self.assertTrue(self.auth.can_access_page(user, "AI Recovery"))

        with self.assertRaises(PermissionErrorRBAC):
            self.auth.list_users(user)

        with self.assertRaises(PermissionErrorRBAC):
            self.auth.create_user_by_admin(user, "evil", "Pass1234", role="admin")

    def test_admin_can_provision_and_update_roles_and_block_self_demotion(self) -> None:
        with patch.dict(os.environ, {"AEROGUARD_PASSWORD": "AdminPass123"}, clear=False):
            self.auth.ensure_bootstrap_accounts()

        admin_user = self.auth.authenticate("admin", "AdminPass123")["user"]
        op = self.auth.create_user_by_admin(admin_user, "controller2", "OpsPass123", role="operator")
        self.assertEqual(op["role"], "operator")
        self.assertTrue(self.auth.can_access_page(op, "Flight Monitoring"))
        self.assertFalse(self.auth.can_access_page(op, "Admin"))

        promoted = self.auth.update_user_role(admin_user, "controller2", "admin")
        self.assertEqual(promoted["role"], "admin")
        self.assertTrue(self.auth.can_access_page(promoted, "Admin"))

        with self.assertRaises(ValueError):
            self.auth.update_user_role(admin_user, "admin", "passenger")

    def test_user_ui_preferences_default_to_light_theme_and_persist_layout(self) -> None:
        pax = self.auth.register_passenger("maya", "MayaPass99")
        prefs = self.auth.get_ui_preferences("maya")
        self.assertEqual(prefs["theme"], "light")
        self.assertEqual(prefs["cinematic_mode"], "smart")
        self.assertEqual(prefs["preferred_airport"], "DEL")

        updated = self.auth.save_ui_preferences(
            "maya",
            {
                "theme": "dark",
                "reduced_motion": True,
                "last_airport": "BOM",
                "onboarding_airport_done": True,
                "dashboard_layout": [
                    {"id": "global_map", "title": "Global Aviation Map", "visible": True, "width": 8},
                    {"id": "airport_ops", "title": "Airport Weather & Runway Ops", "visible": False, "width": 4},
                ],
            },
        )
        self.assertEqual(updated["theme"], "dark")
        self.assertTrue(updated["reduced_motion"])
        self.assertEqual(updated["last_airport"], "BOM")
        self.assertTrue(updated["onboarding_airport_done"])
        self.assertEqual(updated["dashboard_layout"][0]["width"], 8)
        self.assertFalse(updated["dashboard_layout"][1]["visible"])

    def test_webauthn_biometric_face_lock_enroll_verify_replay_and_revoke(self) -> None:
        pax = self.auth.register_passenger("flier_bio", "Pass9988", full_name="Bio Flier")
        priv = ec.generate_private_key(ec.SECP256R1())
        spki = priv.public_key().public_bytes(
            serialization.Encoding.DER,
            serialization.PublicFormat.SubjectPublicKeyInfo,
        )
        rp_hash = hashlib.sha256(b"localhost").digest()

        # 1. Enroll with register challenge + UV flag
        reg_ch = self.auth.issue_biometric_challenge(purpose="register", username="flier_bio")
        reg_client = json.dumps({
            "type": "webauthn.create",
            "challenge": reg_ch["challenge"],
            "origin": "http://localhost:8501",
        }).encode("utf-8")
        reg_auth_data = rp_hash + bytes([0x05]) + struct.pack(">I", 1)

        cred = self.auth.register_biometric_credential(
            pax,
            credential_id="cred-winhello-face-1",
            public_key_spki_b64=AuthManager._b64u_encode(spki),
            client_data_json_b64=AuthManager._b64u_encode(reg_client),
            authenticator_data_b64=AuthManager._b64u_encode(reg_auth_data),
            alg=-7,
            device_label="Windows Hello Face",
        )
        self.assertEqual(cred["username"], "flier_bio")

        # 2. Authenticate via signed WebAuthn assertion (ES256 + UV flag)
        auth_ch = self.auth.issue_biometric_challenge(purpose="authenticate")
        auth_client = json.dumps({
            "type": "webauthn.get",
            "challenge": auth_ch["challenge"],
            "origin": "http://localhost:8501",
        }).encode("utf-8")
        auth_data = rp_hash + bytes([0x05]) + struct.pack(">I", 2)
        sig = priv.sign(auth_data + hashlib.sha256(auth_client).digest(), ec.ECDSA(hashes.SHA256()))

        res = self.auth.authenticate_biometric(
            credential_id="cred-winhello-face-1",
            client_data_json_b64=AuthManager._b64u_encode(auth_client),
            authenticator_data_b64=AuthManager._b64u_encode(auth_data),
            signature_b64=AuthManager._b64u_encode(sig),
        )
        self.assertTrue(res["authenticated"])
        self.assertEqual(res["user"]["username"], "flier_bio")
        self.assertEqual(res["portal"], "Passenger Portal")

        # 3. Challenge replay must be rejected
        replay = self.auth.authenticate_biometric(
            credential_id="cred-winhello-face-1",
            client_data_json_b64=AuthManager._b64u_encode(auth_client),
            authenticator_data_b64=AuthManager._b64u_encode(auth_data),
            signature_b64=AuthManager._b64u_encode(sig),
        )
        self.assertFalse(replay["authenticated"])

        # 4. Revoke credential blocks future login
        self.assertTrue(self.auth.delete_biometric_credential(pax, "cred-winhello-face-1"))
        self.assertEqual(self.auth.list_biometric_credentials("flier_bio"), [])


if __name__ == "__main__":
    unittest.main()
