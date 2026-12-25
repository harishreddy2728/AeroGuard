"""Automated tests for AeroGuard AI platform transformation (themes, maps, cinematic, 3 portals)."""

from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

from streamlit.testing.v1 import AppTest

from auth.auth_manager import AuthManager
from ui.cinematic_login import load_cinematic_manifest
from ui.command_center import _compute_operational_metrics
from ui.logo import build_aeroguard_logo_html
from ui.maps import INDIA_MAJOR_HUBS, bbox_for_airport, get_airport_info, search_airports_catalog
from ui.theme import get_theme_tokens


class TestPlatformComponents(unittest.TestCase):
    """Verify Light Airport theme tokens, 16-stage manifest, airport catalog, and metrics."""

    def test_light_airport_theme_is_default_and_dark_supported(self) -> None:
        light = get_theme_tokens("light")
        dark = get_theme_tokens("dark")
        self.assertEqual(light["input_bg"], "#ffffff")
        self.assertEqual(dark["input_bg"], "#091827")
        self.assertNotEqual(light["text_primary"], dark["text_primary"])

    def test_cinematic_manifest_has_16_ordered_stages(self) -> None:
        stages = load_cinematic_manifest()
        self.assertEqual(len(stages), 16)
        self.assertEqual([s["id"] for s in stages], list(range(1, 17)))
        self.assertIn("Airport", stages[0]["title"])
        self.assertIn("Command Center", stages[-1]["title"])

    def test_india_major_hubs_and_airport_search(self) -> None:
        for code in INDIA_MAJOR_HUBS:
            info = get_airport_info(code)
            self.assertIsNotNone(info)
            self.assertTrue(info["icao"])
        matches = search_airports_catalog("Bengaluru")
        self.assertTrue(any(m["code"] == "BLR" for m in matches))
        bbox = bbox_for_airport("DEL", 2.5)
        self.assertEqual(len(bbox), 4)
        self.assertLess(bbox[0], bbox[2])

    def test_operational_metrics_computed_from_real_records(self) -> None:
        surveillance = [
            {"on_ground": False},
            {"on_ground": False},
            {"on_ground": True},
        ]
        cases = [
            {"Disruption": "Flight Cancelled by Airline", "Status": "Analyzed · Awaiting Approval"},
            {"Disruption": "Flight Delayed", "Status": "Recovered"},
        ]
        weather = [{"flight_category": "IFR"}, {"flight_category": "VFR"}]
        metrics = dict((lbl, val) for lbl, val, _ in _compute_operational_metrics(surveillance, cases, weather))
        self.assertEqual(metrics["TRACKED FLIGHTS"], 3)
        self.assertEqual(metrics["AIRBORNE"], 2)
        self.assertEqual(metrics["LANDED / GROUND"], 1)
        self.assertEqual(metrics["DELAYED CASES"], 1)
        self.assertEqual(metrics["CANCELLED CASES"], 1)
        self.assertEqual(metrics["ACTIVE ALERTS"], 3)
        self.assertEqual(metrics["PENDING APPROVALS"], 1)

    def test_reusable_animated_logo_renders_cleanly_for_hero_and_portals(self) -> None:
        hero_svg = build_aeroguard_logo_html(variant="hero", theme="dark", reduced_motion=False)
        hdr_light = build_aeroguard_logo_html(
            variant="header", theme="light", reduced_motion=False, portal_label="Passenger Portal"
        )
        hdr_static = build_aeroguard_logo_html(variant="header", theme="dark", reduced_motion=True)

        for snippet in (hero_svg, hdr_light, hdr_static):
            self.assertIn("AeroGuard", snippet)
            self.assertIn("<svg", snippet)
            self.assertNotIn("\n\n", snippet)
            self.assertNotIn("AEROGUARD AI", snippet)
            self.assertNotIn(">AI<", snippet)
        self.assertIn("@keyframes agJetTakeoff_hero", hero_svg)
        self.assertIn("@keyframes agAirFlow_hdr", hdr_light)
        self.assertNotIn("@keyframes agJetTakeoff", hdr_static)


class TestThreePortalsRBACAppTest(unittest.TestCase):
    """Verify unified login, portal routing, and RBAC page enforcement in Streamlit AppTest."""

    def test_passenger_operator_and_admin_portals_render_with_rbac(self) -> None:
        app_path = str(Path(__file__).resolve().parents[1] / "app.py")
        with tempfile.TemporaryDirectory() as tmp_dir:
            db_path = Path(tmp_dir) / "rbac_e2e.db"
            auth = AuthManager(db_path=db_path)
            with patch.dict(
                os.environ,
                {
                    "AEROGUARD_DB_PATH": str(db_path),
                    "AEROGUARD_PASSWORD": "PortalPassword123",
                    "SERPAPI_API_KEY": "",
                },
                clear=False,
            ):
                auth.ensure_bootstrap_accounts()
                mock_resp = MagicMock()
                mock_resp.status_code = 200
                mock_resp.headers = {}
                mock_resp.raise_for_status.return_value = None
                mock_resp.json.return_value = {"time": 1700000100, "states": []}

                with patch("providers.opensky_provider.requests.get", return_value=mock_resp), patch(
                    "providers.weather_provider.requests.get", side_effect=Exception("offline test")
                ):
                    # 1. Login screen boots cleanly with automatic ambient flight backdrop & login card
                    at = AppTest.from_file(app_path, default_timeout=25)
                    at.run()
                    self.assertFalse(at.exception)
                    login_html = "".join(h.body for h in at.get("html"))
                    self.assertIn("agLoginBg", login_html)
                    self.assertTrue(any("AUTHENTICATE" in b.label for b in at.button))

                    # 2. Passenger Portal + RBAC block on Admin page
                    pax_auth = auth.authenticate("passenger", "PortalPassword123")
                    at.session_state["authenticated"] = True
                    at.session_state["auth_user"] = pax_auth["user"]
                    at.session_state["post_login_cinematic"] = False
                    at.session_state["page"] = "Admin"
                    at.run()
                    self.assertFalse(at.exception)
                    self.assertEqual(at.session_state["page"], "Dashboard")

                    # 3. Operator Command Center pages
                    ops_auth = auth.authenticate("ops", "PortalPassword123")
                    at.session_state["auth_user"] = ops_auth["user"]
                    for pg in ("Dashboard", "Global Flights", "Airports", "Flight Monitoring", "AI Recovery", "AI Agents", "Reports", "Settings"):
                        at.session_state["page"] = pg
                        at.run()
                        self.assertFalse(at.exception, f"Exception on operator page {pg}: {at.exception}")

                    # 4. Administrator Portal page
                    adm_auth = auth.authenticate("admin", "PortalPassword123")
                    at.session_state["auth_user"] = adm_auth["user"]
                    at.session_state["page"] = "Admin"
                    at.run()
                    self.assertFalse(at.exception)


if __name__ == "__main__":
    unittest.main()
