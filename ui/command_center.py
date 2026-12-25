"""Customizable Airport Operations Command Center for AeroGuard AI."""

from __future__ import annotations

import html
from datetime import datetime, timezone
from typing import Any

import streamlit as st

from auth.auth_manager import AuthManager, DEFAULT_DASHBOARD_LAYOUT
from providers.registry import ProviderRegistry
from ui.animations import render_takeoff_animation
from ui.cinematic_login import render_real_flight_gallery
from ui.maps import (
    INDIA_MAJOR_HUBS,
    VIEW_SCOPES,
    bbox_for_airport,
    get_airport_info,
    render_geographic_map,
    search_airports_catalog,
)
from ui.theme import status_pill


def _compute_operational_metrics(
    surveillance_records: list[dict[str, Any]],
    cases: list[dict[str, Any]],
    weather_records: list[dict[str, Any]],
) -> list[tuple[str, Any, str]]:
    """Compute top-bar operational metrics strictly from live provider and session case data."""
    total_tracked = len(surveillance_records)
    airborne = sum(1 for r in surveillance_records if not r.get("on_ground"))
    on_ground = sum(1 for r in surveillance_records if r.get("on_ground"))
    departed = airborne  # Airborne state vectors currently en route

    delayed = sum(
        1 for c in cases
        if "delay" in str(c.get("Disruption") or "").lower()
        or "risk" in str(c.get("Disruption") or "").lower()
    )
    cancelled = sum(
        1 for c in cases
        if "cancel" in str(c.get("Disruption") or "").lower()
    )
    wx_alerts = sum(
        1 for w in weather_records
        if str(w.get("flight_category") or "").upper() in ("IFR", "LIFR", "MVFR")
    )
    active_alerts = len(cases) + wx_alerts
    pending_approvals = sum(1 for c in cases if c.get("Status") != "Recovered")

    return [
        ("TRACKED FLIGHTS", total_tracked, "Live surveillance scope"),
        ("AIRBORNE", airborne, "Active en-route vectors"),
        ("DEPARTED", departed, "Currently aloft"),
        ("LANDED / GROUND", on_ground, "On-ground transponders"),
        ("DELAYED CASES", delayed, "Session disruption log"),
        ("CANCELLED CASES", cancelled, "Session cancellation log"),
        ("ACTIVE ALERTS", active_alerts, "Disruptions + IFR/MVFR hubs"),
        ("PENDING APPROVALS", pending_approvals, "Awaiting human gate lock"),
    ]


def _render_layout_customizer(
    auth: AuthManager,
    user: dict[str, Any],
    layout: list[dict[str, Any]],
) -> None:
    """Allow authenticated users to move, resize, hide/show, save, and restore panels."""
    with st.expander("⚙ Customize Command Center Layout"):
        st.caption(
            "Reorder panels, adjust column width (4–12), toggle visibility, and save your personal layout."
        )
        updated_layout = [dict(item) for item in layout]

        for idx, panel in enumerate(updated_layout):
            c_name, c_vis, c_width, c_up, c_down = st.columns([2.6, 1.1, 1.8, 0.8, 0.8])
            c_name.markdown(f"**{panel['title']}**")
            panel["visible"] = c_vis.checkbox(
                "Visible",
                value=bool(panel.get("visible", True)),
                key=f"lay_vis_{panel['id']}",
            )
            widths = [4, 6, 8, 12]
            curr_w = int(panel.get("width", 12))
            panel["width"] = c_width.selectbox(
                "Width",
                widths,
                index=widths.index(curr_w) if curr_w in widths else 3,
                key=f"lay_w_{panel['id']}",
                label_visibility="collapsed",
            )
            if c_up.button("▲", key=f"lay_up_{panel['id']}", disabled=(idx == 0)):
                updated_layout[idx - 1], updated_layout[idx] = updated_layout[idx], updated_layout[idx - 1]
                st.session_state.ui_prefs = auth.save_ui_preferences(
                    user["username"], {"dashboard_layout": updated_layout}
                )
                st.rerun()
            if c_down.button("▼", key=f"lay_dn_{panel['id']}", disabled=(idx == len(updated_layout) - 1)):
                updated_layout[idx + 1], updated_layout[idx] = updated_layout[idx], updated_layout[idx + 1]
                st.session_state.ui_prefs = auth.save_ui_preferences(
                    user["username"], {"dashboard_layout": updated_layout}
                )
                st.rerun()

        b1, b2, _ = st.columns([1.6, 1.6, 4.0])
        if b1.button("Save Personal Layout", type="primary", use_container_width=True):
            st.session_state.ui_prefs = auth.save_ui_preferences(
                user["username"], {"dashboard_layout": updated_layout}
            )
            st.success("Dashboard layout saved to your profile.")
            st.rerun()
        if b2.button("Restore Default Layout", use_container_width=True):
            st.session_state.ui_prefs = auth.save_ui_preferences(
                user["username"], {"dashboard_layout": [dict(p) for p in DEFAULT_DASHBOARD_LAYOUT]}
            )
            st.info("Default layout restored.")
            st.rerun()


def _render_airport_ops_panel(
    selected_airport: str,
    weather_res: dict[str, Any],
    surveillance_res: dict[str, Any],
) -> None:
    """Left Operational Panel: Live METAR weather, airport info, and recent aircraft activity."""
    apt = get_airport_info(selected_airport) or get_airport_info("DEL")
    st.markdown(f"#### 🏢 Airport Operations · {apt['code']} ({apt['city']})")
    st.caption(f"{apt['name']} · ICAO `{apt['icao'] or 'N/A'}` · Country `{apt['country']}` · TZ `{apt['tz']}`")

    weather_records = weather_res.get("records") or []
    apt_wx = next((w for w in weather_records if w.get("icao") == apt.get("icao")), None)
    if apt_wx:
        st.markdown(
            f"**Live Weather (NOAA AWC):** {status_pill(apt_wx.get('flight_category', 'UNKNOWN'))} "
            f"&nbsp; Temp `{apt_wx.get('temp_c', 'N/A')}°C` · Wind `{apt_wx.get('wind_dir', 'VRB')}° @ {apt_wx.get('wind_kt', 0)} kt` · "
            f"Vis `{apt_wx.get('visibility', 'N/A')} mi`",
            unsafe_allow_html=True,
        )
        st.code(apt_wx.get("raw_metar", "METAR unavailable"), language="text")
    else:
        err = weather_res.get("error") or "METAR currently unavailable for this station."
        st.info(f"Weather status: {err} (No synthetic METAR generated.)")

    records = surveillance_res.get("records") or []
    st.markdown(
        f"**Recent Surveillance Activity** "
        f"({surveillance_res.get('provider', 'OpenSky')} · `{surveillance_res.get('freshness_status', 'unavailable')}`)"
    )
    if records:
        rows_html = []
        for ac in records[:6]:
            rows_html.append(
                "<tr>"
                f"<td><strong>{html.escape(str(ac.get('callsign', 'UNKNOWN')))}</strong></td>"
                f"<td>{html.escape(str(ac.get('status', 'AIRBORNE')))}</td>"
                f"<td>{html.escape(str(ac.get('altitude_ft') or 'GND'))} ft</td>"
                f"<td>{html.escape(str(ac.get('velocity_kts') or 0))} kt</td>"
                f"<td>{status_pill(ac.get('freshness_status', 'live'))}</td>"
                "</tr>"
            )
        st.markdown(
            "<div class='ag-fids'><div class='ag-fids-head'><span>LOCAL AIRSPACE MONITOR</span>"
            f"<span>UPDATED {html.escape(str(surveillance_res.get('last_updated', '')))}</span></div>"
            "<table><thead><tr><th>CALLSIGN</th><th>STATE</th><th>ALT</th><th>SPD</th><th>FEED</th></tr></thead>"
            f"<tbody>{''.join(rows_html)}</tbody></table></div>",
            unsafe_allow_html=True,
        )
    else:
        st.caption(f"No live aircraft vectors loaded ({surveillance_res.get('error', 'empty area')}).")


def _render_alerts_and_recovery_panel(
    cases: list[dict[str, Any]],
    weather_records: list[dict[str, Any]],
    mct_minutes: int,
) -> None:
    """Right Operational Panel: Active alerts, disruptions, AI risk cues, and pending approvals."""
    st.markdown("#### 🚨 Alerts, Disruptions & Pending Approvals")

    ifr_hubs = [w for w in weather_records if str(w.get("flight_category") or "").upper() in ("IFR", "LIFR", "MVFR")]
    if ifr_hubs:
        for hub in ifr_hubs[:3]:
            st.warning(
                f"Weather Advisory at **{hub['icao']}** ({hub.get('station_name', '')}): "
                f"Category **{hub['flight_category']}** — monitor inbound connection buffers (MCT {mct_minutes}m)."
            )

    if not cases:
        st.info("No active disruption recovery cases in this session. Launch a recovery case under **AI Recovery**.")
        return

    pending = [c for c in cases if c.get("Status") != "Recovered"]
    st.caption(f"Active Cases: **{len(cases)}** | Pending Human Approval: **{len(pending)}**")

    for c in reversed(cases[-5:]):
        rec = c.get("Recommended") or {}
        fare = rec.get("price_inr")
        fare_str = f"₹{fare:,.0f}" if isinstance(fare, (int, float)) else "N/A"
        st.markdown(
            f"""
            <div class="ag-panel" style="padding:12px 14px;margin-bottom:8px;">
                <div style="display:flex;justify-content:space-between;align-items:center;">
                    <strong>{html.escape(str(c.get('Case ID')))} · {html.escape(str(c.get('Flight')))} ({html.escape(str(c.get('Departure')))}→{html.escape(str(c.get('Destination')))})</strong>
                    {status_pill(rec.get('validation_status', 'REVIEW REQUIRED'))}
                </div>
                <div style="font-size:12px;margin-top:4px;">
                    Disruption: <strong>{html.escape(str(c.get('Disruption')))}</strong> ·
                    Top Reroute: <strong>{html.escape(str(rec.get('airline', '')))} {html.escape(str(rec.get('flight_code', '')))}</strong> ({fare_str}) ·
                    Status: <strong>{html.escape(str(c.get('Status')))}</strong>
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )


def _render_agent_timeline_panel(
    auth: AuthManager,
    user: dict[str, Any],
    cases: list[dict[str, Any]],
) -> None:
    """Bottom Section: Multi-agent execution timeline, recovery history, and audit events."""
    st.markdown("#### 🧠 Multi-Agent Execution Timeline & System Events")
    t1, t2 = st.tabs(["Latest LangGraph Execution Trace", "System Audit Events"])

    with t1:
        if not cases:
            st.caption("No LangGraph workflow execution trace recorded yet in this session.")
        else:
            latest = cases[-1]
            st.caption(f"Trace for **{latest.get('Case ID')}** ({latest.get('Departure')} → {latest.get('Destination')})")
            for step in latest.get("Agent Trace", []):
                st.markdown(
                    f"- **{step.get('agent')}** {status_pill(step.get('status', 'COMPLETED'))} — {html.escape(str(step.get('summary', '')))}",
                    unsafe_allow_html=True,
                )

    with t2:
        if user.get("role") in ("admin", "operator"):
            events = auth.list_audit_events(user, limit=15)
            if events:
                for ev in events:
                    st.caption(f"`{ev['timestamp']}` · **{ev['username']}** ({ev['role']}) · `{ev['action']}` — {ev['details']}")
            else:
                st.caption("No audit events logged yet.")
        else:
            st.caption("System-wide audit logs are restricted to Airport Operations and Admin roles.")


def render_operations_command_center(
    *,
    auth: AuthManager,
    user: dict[str, Any],
    prefs: dict[str, Any],
    registry: ProviderRegistry,
    cases: list[dict[str, Any]],
    mct_minutes: int,
) -> None:
    """Render the full-width customizable Airport Operations Command Center."""
    selected_airport = prefs.get("last_airport") or prefs.get("preferred_airport") or "DEL"

    # Fetch live surveillance & METARs (cached cleanly by ProviderRegistry)
    bbox = bbox_for_airport(selected_airport, radius_deg=3.0)
    surveillance_res = registry.fetch_live_airspace(f"cc_{selected_airport}", bbox=bbox, limit=120)
    apt_info = get_airport_info(selected_airport)
    icao_list = [get_airport_info(code)["icao"] for code in INDIA_MAJOR_HUBS if get_airport_info(code)]  # type: ignore[index]
    if apt_info and apt_info.get("icao") and apt_info["icao"] not in icao_list:
        icao_list.insert(0, apt_info["icao"])
    weather_res = registry.fetch_airport_weather([c for c in icao_list if c])

    surveillance_records = surveillance_res.get("records") or []
    weather_records = weather_res.get("records") or []

    # 1. Top Operational Metrics
    metrics = _compute_operational_metrics(surveillance_records, cases, weather_records)
    row1 = st.columns(4)
    for col, (lbl, val, sub) in zip(row1, metrics[:4]):
        col.markdown(
            f"<div class='ag-metric'><div class='ag-metric-label'>{lbl}</div>"
            f"<div class='ag-metric-val'>{val}</div><div class='ag-metric-sub'>{sub}</div></div>",
            unsafe_allow_html=True,
        )
    row2 = st.columns(4)
    for col, (lbl, val, sub) in zip(row2, metrics[4:]):
        col.markdown(
            f"<div class='ag-metric'><div class='ag-metric-label'>{lbl}</div>"
            f"<div class='ag-metric-val'>{val}</div><div class='ag-metric-sub'>{sub}</div></div>",
            unsafe_allow_html=True,
        )

    # 2. Layout Customizer
    layout = prefs.get("dashboard_layout") or [dict(p) for p in DEFAULT_DASHBOARD_LAYOUT]
    _render_layout_customizer(auth, user, layout)

    # Active recovery route arcs for map
    routes = []
    for c in cases[-3:]:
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

    def _draw_panel(panel_id: str) -> None:
        if panel_id == "global_map":
            t_surveil, t_real, t_takeoff = st.tabs(
                [
                    "🗺️ Live Global Surveillance Map",
                    "🎥 Real Flight Footage (HD)",
                    "🛫 3D Runway Takeoff Simulator (RWY 27L)",
                ]
            )
            with t_surveil:
                mc1, mc2, mc3 = st.columns([1.4, 1.4, 2.2])
                map_mode = mc1.selectbox(
                    "Map Style",
                    ["Light Geographical Map", "Satellite Map", "Interactive 3D Globe"],
                    key="cc_map_mode",
                )
                scope = mc2.selectbox(
                    "Geographic Scope",
                    ["India Map", "Global Map", "Individual Airport"],
                    key="cc_map_scope",
                )
                apt_matches = search_airports_catalog("", limit=15)
                codes = [a["code"] for a in apt_matches]
                if selected_airport not in codes:
                    codes.insert(0, selected_airport)
                chosen_apt = mc3.selectbox(
                    "Focus Airport",
                    codes,
                    index=codes.index(selected_airport),
                    key="cc_focus_apt",
                )
                if chosen_apt != selected_airport:
                    st.session_state.ui_prefs = auth.save_ui_preferences(
                        user["username"], {"last_airport": chosen_apt}
                    )
                    st.rerun()

                scope_bbox = (
                    bbox_for_airport(chosen_apt, 3.0)
                    if scope == "Individual Airport"
                    else VIEW_SCOPES[scope]["bbox"]
                )
                scope_air = registry.fetch_live_airspace(f"map_{scope}_{chosen_apt}", bbox=scope_bbox, limit=180)
                render_geographic_map(
                    map_mode=map_mode,
                    view_scope=scope,
                    selected_airport=chosen_apt,
                    aircraft=scope_air.get("records") or [],
                    routes=routes,
                    height=420,
                )
                st.caption(
                    f"Live Feed: **{scope_air.get('provider')}** · Status `{scope_air.get('freshness_status')}` · "
                    f"Updated `{scope_air.get('last_updated')}`"
                )
            with t_real:
                render_real_flight_gallery(key_prefix="ops_cc")
            with t_takeoff:
                render_takeoff_animation(height=450, auto_loop=True)
        elif panel_id == "airport_ops":
            _render_airport_ops_panel(selected_airport, weather_res, surveillance_res)
        elif panel_id == "alerts_recovery":
            _render_alerts_and_recovery_panel(cases, weather_records, mct_minutes)
        elif panel_id == "agent_timeline":
            _render_agent_timeline_panel(auth, user, cases)

    # 3. Render visible panels in user-configured order and paired widths
    visible_panels = [p for p in layout if p.get("visible", True)]
    i = 0
    while i < len(visible_panels):
        curr = visible_panels[i]
        curr_w = int(curr.get("width", 12))
        if curr_w < 12 and i + 1 < len(visible_panels) and int(visible_panels[i + 1].get("width", 12)) + curr_w <= 12:
            nxt = visible_panels[i + 1]
            nxt_w = int(nxt.get("width", 6))
            col_l, col_r = st.columns([curr_w, nxt_w])
            with col_l:
                _draw_panel(curr["id"])
            with col_r:
                _draw_panel(nxt["id"])
            i += 2
        else:
            _draw_panel(curr["id"])
            i += 1
