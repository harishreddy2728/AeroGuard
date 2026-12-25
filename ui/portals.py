"""Global Flights, Airport Explorer, Flight Monitoring, Admin, and Settings portals."""

from __future__ import annotations

import html
from pathlib import Path
from typing import Any

import pandas as pd
import streamlit as st

from auth.auth_manager import AuthManager, VALID_ROLES
from providers.registry import ProviderRegistry
from ui.maps import (
    INDIA_MAJOR_HUBS,
    VIEW_SCOPES,
    bbox_for_airport,
    get_airport_info,
    render_geographic_map,
    search_airports_catalog,
)
from ui.theme import status_pill


def render_first_login_airport_selector(
    auth: AuthManager,
    user: dict[str, Any],
    prefs: dict[str, Any],
) -> bool:
    """Prompt user on first login to choose a preferred home airport (non-blocking)."""
    if prefs.get("onboarding_airport_done"):
        return False

    with st.container():
        st.info("✈ Welcome! Select your preferred home airport for live monitoring and recovery defaults.")
        c1, c2, c3 = st.columns([2.2, 1.4, 1.0])
        search_q = c1.text_input("Search airport by name, city, or IATA code", value="Delhi", key="onboard_apt_q")
        matches = search_airports_catalog(search_q, limit=15)
        options = [f"{m['code']} — {m['name']} ({m['city']}, {m['country']})" for m in matches]
        chosen_opt = c2.selectbox("Preferred Airport", options or ["DEL — Indira Gandhi Intl (Delhi, India)"])
        chosen_code = chosen_opt.split(" — ", 1)[0].strip()
        if c3.button("Set Home Airport", type="primary", use_container_width=True):
            updated = auth.save_ui_preferences(
                user["username"],
                {
                    "preferred_airport": chosen_code,
                    "last_airport": chosen_code,
                    "onboarding_airport_done": True,
                },
            )
            st.session_state.ui_prefs = updated
            st.rerun()
    return True


def render_global_flights_page(
    auth: AuthManager,
    user: dict[str, Any],
    prefs: dict[str, Any],
    registry: ProviderRegistry,
    cases: list[dict[str, Any]],
) -> None:
    """Dedicated Global Flight Tracking page with 3 map modes and 3 airport scopes."""
    st.markdown("## 🌍 Global Flight Tracking")
    st.caption(
        "Real-time surveillance from OpenSky Network (or fallback providers). "
        "Every record displays its source provider, freshness status, and last update timestamp."
    )

    last_apt = prefs.get("last_airport") or "DEL"

    c1, c2, c3, c4 = st.columns([1.3, 1.3, 1.6, 1.6])
    map_mode = c1.selectbox(
        "Map Mode",
        ["Light Geographical Map", "Satellite Map", "Interactive 3D Globe"],
        key="gf_map_mode",
    )
    view_scope = c2.selectbox(
        "View Level",
        ["India Map", "Global Map", "Individual Airport"],
        key="gf_view_scope",
    )
    apt_query = c3.text_input(
        "Search Airport (City, Name, IATA)",
        value="",
        placeholder="e.g. DEL, BOM, Bengaluru, London",
        key="gf_apt_search",
    )
    matches = search_airports_catalog(apt_query, limit=20)
    match_codes = [m["code"] for m in matches]
    if last_apt not in match_codes:
        match_codes.insert(0, last_apt)
    selected_apt = c4.selectbox(
        "Selected Airport",
        match_codes,
        index=match_codes.index(last_apt),
        format_func=lambda code: (
            f"{code} — {get_airport_info(code)['city']}"
            if get_airport_info(code)
            else code
        ),
        key="gf_selected_apt",
    )
    if selected_apt != last_apt:
        st.session_state.ui_prefs = auth.save_ui_preferences(
            user["username"], {"last_airport": selected_apt}
        )

    f1, f2, f3 = st.columns([1.6, 1.2, 1.2])
    callsign_filter = f1.text_input("Filter Callsign / ICAO24", placeholder="e.g. IGO, AIC, AKASA")
    air_filter = f2.selectbox("Flight State", ["All", "AIRBORNE", "ON GROUND"])
    if f3.button("↻ Refresh Live Airspace", use_container_width=True):
        st.rerun()

    bbox = (
        bbox_for_airport(selected_apt, 2.8)
        if view_scope == "Individual Airport"
        else VIEW_SCOPES[view_scope]["bbox"]
    )
    res = registry.fetch_live_airspace(f"gf_{view_scope}_{selected_apt}", bbox=bbox, limit=220)
    records = res.get("records") or []

    filtered = []
    q = callsign_filter.strip().lower()
    for rec in records:
        if air_filter != "All" and rec.get("status") != air_filter:
            continue
        if q and q not in str(rec.get("callsign", "")).lower() and q not in str(rec.get("icao24", "")).lower():
            continue
        filtered.append(rec)

    routes = []
    for c in cases[-5:]:
        o_info = get_airport_info(c.get("Departure", ""))
        d_info = get_airport_info(c.get("Destination", ""))
        if o_info and d_info:
            routes.append(
                {
                    "origin": o_info["code"],
                    "destination": d_info["code"],
                    "orig_lat": o_info["lat"],
                    "orig_lon": o_info["lon"],
                    "dest_lat": d_info["lat"],
                    "dest_lon": d_info["lon"],
                    "flight": (c.get("Recommended") or {}).get("flight_code", ""),
                }
            )

    render_geographic_map(
        map_mode=map_mode,
        view_scope=view_scope,
        selected_airport=selected_apt,
        aircraft=filtered,
        routes=routes,
        height=470,
    )

    st.markdown(
        f"**Provider:** `{res.get('provider')}` · "
        f"**Freshness:** {status_pill(res.get('freshness_status', 'unavailable'))} · "
        f"**Last Updated:** `{res.get('last_updated')}` · "
        f"**Showing:** `{len(filtered)}` aircraft",
        unsafe_allow_html=True,
    )
    if not res.get("success") and res.get("error"):
        st.warning(f"Live provider message: {res['error']}")

    if filtered:
        df = pd.DataFrame(filtered)[
            [
                "callsign",
                "icao24",
                "origin_country",
                "status",
                "altitude_ft",
                "velocity_kts",
                "heading_deg",
                "provider",
                "freshness_status",
                "last_updated",
            ]
        ]
        st.dataframe(df, use_container_width=True, hide_index=True)


def render_airports_page(
    auth: AuthManager,
    user: dict[str, Any],
    prefs: dict[str, Any],
    registry: ProviderRegistry,
) -> None:
    """Airport Explorer covering India major hubs + worldwide searchable airports & live METARs."""
    st.markdown("## 🛫 Airport Operations Directory")
    last_apt = prefs.get("last_airport") or "DEL"

    q_col, sel_col = st.columns([1.8, 1.5])
    query = q_col.text_input("Search Worldwide Airports (Name, City, or IATA)", placeholder="DEL, Mumbai, Kochi, LHR...")
    results = search_airports_catalog(query, limit=25)
    codes = [r["code"] for r in results]
    if last_apt not in codes:
        codes.insert(0, last_apt)
    chosen = sel_col.selectbox(
        "Inspect Airport",
        codes,
        index=codes.index(last_apt),
        format_func=lambda c: f"{c} — {get_airport_info(c)['name']}" if get_airport_info(c) else c,
    )
    if chosen != last_apt:
        st.session_state.ui_prefs = auth.save_ui_preferences(user["username"], {"last_airport": chosen})

    st.markdown("### Major India Hubs Quick-Select")
    hub_cols = st.columns(len(INDIA_MAJOR_HUBS))
    for idx, code in enumerate(INDIA_MAJOR_HUBS):
        info = get_airport_info(code)
        if info and hub_cols[idx].button(f"{code} · {info['city']}", key=f"hub_quick_{code}", use_container_width=True):
            st.session_state.ui_prefs = auth.save_ui_preferences(user["username"], {"last_airport": code})
            st.rerun()

    info = get_airport_info(chosen)
    if info:
        icao_targets = [info["icao"]] if info.get("icao") else []
        for c in INDIA_MAJOR_HUBS:
            h = get_airport_info(c)
            if h and h.get("icao") and h["icao"] not in icao_targets:
                icao_targets.append(h["icao"])

        wx_res = registry.fetch_airport_weather(icao_targets)
        wx_map = {w["icao"]: w for w in (wx_res.get("records") or [])}

        st.markdown(
            f"""
            <div class="ag-panel">
                <div class="ag-eyebrow">AIRPORT PROFILE · {html.escape(info['code'])} / {html.escape(info['icao'] or 'N/A')}</div>
                <h3 style="margin:6px 0;">{html.escape(info['name'])}</h3>
                <p><strong>City:</strong> {html.escape(info['city'])} · <strong>Country:</strong> {html.escape(info['country'])} ·
                   <strong>Coordinates:</strong> {info['lat']:.4f}, {info['lon']:.4f} · <strong>Timezone:</strong> {html.escape(info['tz'])}</p>
            </div>
            """,
            unsafe_allow_html=True,
        )

        station_wx = wx_map.get(info.get("icao", ""))
        if station_wx:
            st.success(f"Live NOAA METAR ({station_wx['flight_category']}): `{station_wx['raw_metar']}`")
        else:
            st.info(f"Live METAR unavailable ({wx_res.get('error', 'no station report')}).")

        render_geographic_map(
            map_mode="Light Geographical Map",
            view_scope="Individual Airport",
            selected_airport=chosen,
            height=360,
        )


def render_flight_monitoring_page(
    auth: AuthManager,
    user: dict[str, Any],
    registry: ProviderRegistry,
) -> None:
    """Operator/Admin Flight Monitoring & Multi-Provider Health Console."""
    auth.require_role(user, ("operator", "admin"))
    st.markdown("## 📡 Flight Monitoring & Provider Health")

    health_list = registry.get_all_health()
    cols = st.columns(len(health_list))
    for col, h in zip(cols, health_list):
        col.markdown(
            f"""
            <div class="ag-panel">
                <div style="display:flex;justify-content:space-between;align-items:center;">
                    <strong>{html.escape(h['provider_name'])}</strong>
                    {status_pill(h['status'])}
                </div>
                <div style="font-size:12px;margin-top:8px;">
                    Calls: <strong>{h['calls_count']}</strong> · Cache hits: <strong>{h['cache_hits']}</strong><br>
                    Quota remaining: <strong>{html.escape(h['rate_limit_remaining'] or 'N/A')}</strong><br>
                    Last success: <code>{html.escape(h['last_success_at'] or 'None yet')}</code>
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )
        if h.get("last_error"):
            col.caption(f"Last error: {h['last_error']}")


def render_admin_portal_page(
    auth: AuthManager,
    user: dict[str, Any],
    registry: ProviderRegistry,
) -> None:
    """Administrator Portal: backend-enforced RBAC user management, policy corpus & audit log."""
    auth.require_role(user, ("admin",))
    st.markdown("## 🛡️ Administrator Portal")

    t_users, t_policies, t_audit = st.tabs(["User & Role Management", "Policy Corpus & Providers", "Security Audit Log"])

    with t_users:
        users = auth.list_users(user)
        st.dataframe(pd.DataFrame(users), use_container_width=True, hide_index=True)

        c_new, c_upd = st.columns(2)
        with c_new:
            st.markdown("#### Create Staff or Passenger Account")
            with st.form("admin_create_user"):
                new_u = st.text_input("Username *")
                new_p = st.text_input("Initial Password *", type="password")
                new_name = st.text_input("Full Name")
                new_email = st.text_input("Email")
                new_role = st.selectbox("Assigned Role", list(VALID_ROLES))
                if st.form_submit_button("CREATE ACCOUNT", use_container_width=True):
                    try:
                        auth.create_user_by_admin(
                            user,
                            new_u,
                            new_p,
                            role=new_role,
                            full_name=new_name,
                            email=new_email,
                        )
                        st.success(f"Created '{new_u}' with role '{new_role}'.")
                        st.rerun()
                    except Exception as exc:
                        st.error(str(exc))

        with c_upd:
            st.markdown("#### Update Role or Account State")
            usernames = [u["username"] for u in users]
            with st.form("admin_update_role"):
                target_u = st.selectbox("Target User", usernames)
                target_role = st.selectbox("New Role", list(VALID_ROLES))
                target_active = st.checkbox("Account Active", value=True)
                if st.form_submit_button("APPLY ROLE CHANGE", use_container_width=True):
                    try:
                        auth.update_user_role(user, target_u, target_role, is_active=target_active)
                        st.success(f"Updated '{target_u}' -> {target_role} (active={target_active}).")
                        st.rerun()
                    except Exception as exc:
                        st.error(str(exc))

    with t_policies:
        policy_dir = Path(__file__).resolve().parent.parent / "data" / "policies"
        files = sorted(policy_dir.glob("*.txt")) if policy_dir.exists() else []
        st.markdown(f"**Policy Knowledge Base Files ({len(files)}):**")
        for f in files:
            st.caption(f"- `{f.name}` ({f.stat().st_size} bytes)")
        st.markdown("**Configured Data Providers:**")
        st.dataframe(pd.DataFrame(registry.get_all_health()), use_container_width=True, hide_index=True)

    with t_audit:
        events = auth.list_audit_events(user, limit=100)
        if events:
            st.dataframe(pd.DataFrame(events), use_container_width=True, hide_index=True)
        else:
            st.info("No audit events recorded yet.")


def render_settings_page(
    auth: AuthManager,
    user: dict[str, Any],
    prefs: dict[str, Any],
) -> None:
    """User-level Theme, Animation, Cinematic Mode, and Default Airport settings."""
    st.markdown("## ⚙️ Platform Settings & Preferences")

    with st.form("ui_settings_form"):
        c1, c2 = st.columns(2)
        with c1:
            theme = st.selectbox(
                "Visual Theme",
                ["light", "dark"],
                index=0 if prefs.get("theme", "light") == "light" else 1,
                format_func=lambda x: "Light Airport Glass (Default)" if x == "light" else "Dark Avionics Command",
            )
            reduced_motion = st.checkbox(
                "Reduced Motion (disable UI hover/transition animations)",
                value=bool(prefs.get("reduced_motion", False)),
            )
            sound_enabled = st.checkbox(
                "Enable sound in cinematic video playback (when audio track exists)",
                value=bool(prefs.get("sound_enabled", False)),
            )
        with c2:
            cinematic_modes = ["smart", "always", "skip"]
            curr_cin = prefs.get("cinematic_mode", "smart")
            cinematic_mode = st.selectbox(
                "Login Cinematic Mode",
                cinematic_modes,
                index=cinematic_modes.index(curr_cin) if curr_cin in cinematic_modes else 0,
                format_func=lambda m: {
                    "smart": "Smart (full journey on first login, short welcome later)",
                    "always": "Always play full 16-stage airport journey",
                    "skip": "Skip cinematic transitions",
                }[m],
            )
            hub_opts = list(INDIA_MAJOR_HUBS) + ["DXB", "LHR", "FRA", "SIN", "JFK"]
            curr_hub = prefs.get("preferred_airport", "DEL")
            if curr_hub not in hub_opts:
                hub_opts.insert(0, curr_hub)
            pref_airport = st.selectbox(
                "Preferred Home Airport",
                hub_opts,
                index=hub_opts.index(curr_hub),
            )

        if st.form_submit_button("SAVE SETTINGS", type="primary", use_container_width=True):
            updated = auth.save_ui_preferences(
                user["username"],
                {
                    "theme": theme,
                    "reduced_motion": reduced_motion,
                    "cinematic_mode": cinematic_mode,
                    "sound_enabled": sound_enabled,
                    "preferred_airport": pref_airport,
                    "last_airport": pref_airport,
                    "onboarding_airport_done": True,
                },
            )
            st.session_state.ui_prefs = updated
            st.success("Settings saved to your profile.")
            st.rerun()
