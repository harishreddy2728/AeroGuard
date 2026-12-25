"""Reusable Light Airport Glass & Dark Avionics design system for AeroGuard AI."""

from __future__ import annotations

import html
from typing import Any

import streamlit as st

from ui.logo import build_aeroguard_logo_html


LIGHT_TOKENS = {
    "bg_gradient": (
        "radial-gradient(circle at 86% 8%, rgba(56, 189, 248, 0.16), transparent 34%), "
        "radial-gradient(circle at 12% 16%, rgba(186, 230, 253, 0.42), transparent 42%), "
        "linear-gradient(175deg, #f8fbff 0%, #eef4fa 52%, #e6eef7 100%)"
    ),
    "surface": "rgba(255, 255, 255, 0.86)",
    "surface_solid": "#ffffff",
    "surface_alt": "rgba(241, 246, 252, 0.92)",
    "border": "rgba(15, 42, 74, 0.12)",
    "border_strong": "rgba(2, 132, 199, 0.30)",
    "text_primary": "#0b1f38",
    "text_secondary": "#3e5773",
    "text_muted": "#647d99",
    "accent": "#0284c7",
    "accent_secondary": "#0ea5e9",
    "navy": "#0f2a4a",
    "amber": "#b45309",
    "amber_bg": "rgba(245, 158, 11, 0.14)",
    "success": "#047857",
    "success_bg": "rgba(16, 185, 129, 0.14)",
    "danger": "#be123c",
    "danger_bg": "rgba(244, 63, 94, 0.13)",
    "shadow": "0 12px 32px rgba(15, 42, 74, 0.08)",
    "hero_bg": (
        "radial-gradient(circle at 92% 18%, rgba(56, 189, 248, 0.20), transparent 36%), "
        "linear-gradient(135deg, #ffffff 0%, #f0f7ff 60%, #e4effb 100%)"
    ),
    "input_bg": "#ffffff",
    "input_text": "#0b1f38",
    "fids_bg": "#0b1f38",
    "fids_text": "#edf6ff",
}

DARK_TOKENS = {
    "bg_gradient": (
        "radial-gradient(circle at 82% 10%, rgba(35, 118, 146, 0.24), transparent 36%), "
        "radial-gradient(circle at 12% 18%, rgba(16, 62, 98, 0.38), transparent 44%), "
        "linear-gradient(165deg, #040b14 0%, #081829 52%, #050f1a 100%)"
    ),
    "surface": "rgba(14, 32, 51, 0.86)",
    "surface_solid": "#0e2033",
    "surface_alt": "rgba(8, 22, 37, 0.90)",
    "border": "rgba(67, 212, 195, 0.22)",
    "border_strong": "rgba(67, 212, 195, 0.44)",
    "text_primary": "#edf4fa",
    "text_secondary": "#b7cadb",
    "text_muted": "#86a2bc",
    "accent": "#43d4c3",
    "accent_secondary": "#38bdf8",
    "navy": "#10273e",
    "amber": "#f3c669",
    "amber_bg": "rgba(243, 198, 105, 0.16)",
    "success": "#43d4c3",
    "success_bg": "rgba(67, 212, 195, 0.16)",
    "danger": "#ff7c89",
    "danger_bg": "rgba(255, 92, 108, 0.16)",
    "shadow": "0 18px 38px rgba(0, 0, 0, 0.38)",
    "hero_bg": (
        "radial-gradient(circle at 90% 20%, rgba(67, 212, 195, 0.22), transparent 34%), "
        "linear-gradient(125deg, #132c45 0%, #0b1c2e 65%, #081524 100%)"
    ),
    "input_bg": "#091827",
    "input_text": "#ffffff",
    "fids_bg": "#06111d",
    "fids_text": "#dceaf7",
}


def get_theme_tokens(theme: str = "light") -> dict[str, str]:
    """Return CSS palette tokens for 'light' (default) or 'dark' airport theme."""
    return DARK_TOKENS if str(theme).lower() == "dark" else LIGHT_TOKENS


def inject_design_system(theme: str = "light", reduced_motion: bool = False) -> None:
    """Inject global Light/Dark Airport Glass CSS, adaptive animations, and clean layout."""
    t = get_theme_tokens(theme)
    transition_css = (
        "transition: none !important; animation: none !important;"
        if reduced_motion
        else "transition: transform .22s ease, box-shadow .22s ease, border-color .22s ease;"
    )
    hover_lift = "" if reduced_motion else "transform: translateY(-2px);"

    st.markdown(
        f"""
<style>
.stApp {{
    background: {t['bg_gradient']};
    color: {t['text_primary']};
}}

/* Hide Streamlit default chrome clutter & keep top-nav command layout dominant */
[data-testid="stSidebar"], [data-testid="collapsedControl"] {{
    display: none !important;
}}
header[data-testid="stHeader"] {{
    background: transparent;
    height: 1.5rem;
}}

.block-container {{
    max-width: 1520px;
    padding-top: 1.1rem;
    padding-bottom: 2.5rem;
}}

h1, h2, h3, h4, h5, h6 {{
    color: {t['text_primary']} !important;
    letter-spacing: -0.015em;
}}

.stMarkdown p,
.stMarkdown li,
[data-testid="stCaptionContainer"] p,
[data-testid="stWidgetLabel"] p,
[data-testid="stWidgetLabel"] label {{
    color: {t['text_secondary']} !important;
}}

[data-testid="stCheckbox"] label p,
[data-testid="stRadio"] label p,
[data-testid="stAlertContainer"] p {{
    color: {t['text_primary']} !important;
}}

[data-baseweb="tab"] p,
[data-baseweb="tab"] span {{
    color: {t['text_secondary']} !important;
    font-weight: 700 !important;
}}

[data-baseweb="tab"][aria-selected="true"] p,
[data-baseweb="tab"][aria-selected="true"] span {{
    color: {t['accent']} !important;
}}

[data-testid="stExpander"] summary,
[data-testid="stExpander"] summary p {{
    color: {t['text_primary']} !important;
    font-weight: 700 !important;
}}

.ag-topbar {{
    display: flex;
    justify-content: space-between;
    align-items: center;
    flex-wrap: wrap;
    gap: 14px;
    padding: 12px 18px;
    border-radius: 14px;
    background: {t['surface']};
    backdrop-filter: blur(14px);
    -webkit-backdrop-filter: blur(14px);
    border: 1px solid {t['border']};
    box-shadow: {t['shadow']};
    margin-bottom: 12px;
}}

.ag-brand {{
    display: flex;
    align-items: center;
    gap: 12px;
}}

.ag-brand-title {{
    font-size: 16px;
    font-weight: 800;
    color: {t['text_primary']};
    letter-spacing: 0.6px;
}}

.ag-brand-sub {{
    font-size: 10.5px;
    font-weight: 700;
    color: {t['accent']};
    letter-spacing: 1.6px;
    text-transform: uppercase;
}}

.ag-status-cluster {{
    display: flex;
    align-items: center;
    flex-wrap: wrap;
    gap: 8px;
}}

.ag-chip {{
    display: inline-flex;
    align-items: center;
    gap: 6px;
    padding: 5px 10px;
    border-radius: 999px;
    background: {t['surface_alt']};
    border: 1px solid {t['border']};
    font-size: 11px;
    font-weight: 600;
    color: {t['text_primary']};
    font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
}}

.ag-dot-ok {{
    width: 7px; height: 7px; border-radius: 50%;
    background: {t['success']}; display: inline-block;
}}
.ag-dot-warn {{
    width: 7px; height: 7px; border-radius: 50%;
    background: {t['amber']}; display: inline-block;
}}
.ag-dot-err {{
    width: 7px; height: 7px; border-radius: 50%;
    background: {t['danger']}; display: inline-block;
}}

.ag-hero {{
    padding: 22px 26px;
    border-radius: 16px;
    background: {t['hero_bg']};
    border: 1px solid {t['border_strong']};
    box-shadow: {t['shadow']};
    margin-bottom: 16px;
}}

.ag-eyebrow {{
    font-size: 11px;
    font-weight: 800;
    letter-spacing: 2px;
    text-transform: uppercase;
    color: {t['accent']};
}}

.ag-hero-title {{
    font-size: 28px;
    font-weight: 800;
    color: {t['text_primary']};
    margin-top: 4px;
}}

.ag-panel {{
    background: {t['surface']};
    backdrop-filter: blur(12px);
    -webkit-backdrop-filter: blur(12px);
    border: 1px solid {t['border']};
    border-radius: 14px;
    padding: 16px 18px;
    margin-bottom: 14px;
    box-shadow: {t['shadow']};
    {transition_css}
}}
.ag-panel:hover {{
    {hover_lift}
    border-color: {t['border_strong']};
}}

.ag-metric {{
    background: {t['surface']};
    backdrop-filter: blur(12px);
    border: 1px solid {t['border']};
    border-radius: 13px;
    padding: 14px 16px;
    box-shadow: {t['shadow']};
    min-height: 98px;
    {transition_css}
}}
.ag-metric:hover {{
    {hover_lift}
    border-color: {t['border_strong']};
}}
.ag-metric-label {{
    font-size: 10px;
    font-weight: 800;
    letter-spacing: 1.4px;
    text-transform: uppercase;
    color: {t['text_muted']};
}}
.ag-metric-val {{
    font-size: 25px;
    font-weight: 800;
    color: {t['text_primary']};
    margin-top: 6px;
    font-variant-numeric: tabular-nums;
}}
.ag-metric-sub {{
    font-size: 11px;
    color: {t['accent']};
    margin-top: 2px;
}}

.ag-fids {{
    background: {t['fids_bg']};
    color: {t['fids_text']};
    border-radius: 14px;
    border: 1px solid {t['border_strong']};
    overflow: hidden;
    box-shadow: {t['shadow']};
    margin-bottom: 14px;
}}
.ag-fids-head {{
    display: flex; justify-content: space-between; align-items: center;
    padding: 10px 16px;
    background: rgba(255, 255, 255, 0.05);
    border-bottom: 1px solid rgba(255, 255, 255, 0.12);
    font-family: ui-monospace, monospace;
    font-size: 11.5px; font-weight: 800; letter-spacing: 1.5px;
    color: #7dd3fc;
}}
.ag-fids table {{
    width: 100%; border-collapse: collapse;
    font-family: ui-monospace, monospace; font-size: 12px;
    font-variant-numeric: tabular-nums;
}}
.ag-fids th {{
    text-align: left; padding: 9px 12px;
    font-size: 10px; letter-spacing: 1.3px; text-transform: uppercase;
    color: #94a3b8; border-bottom: 1px solid rgba(255,255,255,0.1);
}}
.ag-fids td {{
    padding: 9px 12px; color: #e2e8f0;
    border-bottom: 1px solid rgba(255,255,255,0.06);
    white-space: nowrap;
}}

.ag-pill {{
    display: inline-block;
    padding: 2px 9px;
    border-radius: 999px;
    font-size: 10px;
    font-weight: 800;
    letter-spacing: 0.7px;
    font-family: ui-monospace, monospace;
}}
.ag-pill-ok {{ background: {t['success_bg']}; color: {t['success']}; border: 1px solid {t['success']}; }}
.ag-pill-warn {{ background: {t['amber_bg']}; color: {t['amber']}; border: 1px solid {t['amber']}; }}
.ag-pill-err {{ background: {t['danger_bg']}; color: {t['danger']}; border: 1px solid {t['danger']}; }}

.boarding-pass {{
    display: flex; flex-wrap: wrap;
    background: {t['surface_solid']};
    border: 1px solid {t['border_strong']};
    border-top: 4px solid {t['accent']};
    border-radius: 16px;
    overflow: hidden;
    margin-bottom: 16px;
    box-shadow: {t['shadow']};
}}
.bp-main {{
    flex: 2.3; min-width: 280px; padding: 20px 24px;
    border-right: 2px dashed {t['border_strong']};
}}
.bp-stub {{
    flex: 1; min-width: 200px; padding: 20px;
    background: {t['surface_alt']};
    display: flex; flex-direction: column; justify-content: space-between;
}}
.bp-iata {{
    font-size: 32px; font-weight: 900; color: {t['text_primary']};
    font-family: ui-monospace, monospace; letter-spacing: 2px;
}}
.bp-city {{ font-size: 11px; color: {t['text_muted']}; text-transform: uppercase; }}
.bp-arc {{
    flex: 1; text-align: center; color: {t['accent']};
    font-family: ui-monospace, monospace; font-size: 12px;
    border-bottom: 1px dashed {t['border_strong']}; padding-bottom: 6px;
}}
.bp-route {{ display: flex; align-items: center; justify-content: space-between; gap: 12px; margin: 12px 0; }}
.bp-meta {{ display: flex; gap: 18px; flex-wrap: wrap; font-size: 12px; color: {t['text_secondary']}; }}

.stTextInput input,
.stTextArea textarea,
.stNumberInput input,
.stSelectbox div[data-baseweb="select"] > div {{
    background: {t['input_bg']} !important;
    color: {t['input_text']} !important;
    border-color: {t['border_strong']} !important;
}}

.stSelectbox div[data-baseweb="select"] span,
.stSelectbox div[data-baseweb="select"] input {{
    color: {t['input_text']} !important;
}}

/* Crisp, high-contrast button hierarchy across Light Airport Glass & Dark Avionics */
.stButton button,
.stButton button[kind="secondary"],
.stButton button[data-testid="stBaseButton-secondary"] {{
    background: {"rgba(255, 255, 255, 0.96)" if str(theme).lower() != "dark" else "rgba(15, 39, 64, 0.94)"} !important;
    color: {"#0b1f38" if str(theme).lower() != "dark" else "#edf4fa"} !important;
    border: 1px solid {"rgba(15, 42, 74, 0.22)" if str(theme).lower() != "dark" else "rgba(67, 212, 195, 0.36)"} !important;
    border-radius: 10px !important;
    font-weight: 700 !important;
    box-shadow: {"0 4px 12px rgba(15, 42, 74, 0.06)" if str(theme).lower() != "dark" else "0 6px 16px rgba(0, 0, 0, 0.28)"} !important;
    {transition_css}
}}

.stButton button *,
.stButton button p,
.stButton button span,
.stButton button div,
.stButton button[kind="secondary"] *,
.stButton button[kind="secondary"] p {{
    color: {"#0b1f38" if str(theme).lower() != "dark" else "#edf4fa"} !important;
}}

.stButton button[kind="secondary"]:hover,
.stButton button[data-testid="stBaseButton-secondary"]:hover {{
    background: {"#e0f2fe" if str(theme).lower() != "dark" else "#163a5c"} !important;
    border-color: {t['accent']} !important;
    {hover_lift}
}}

.stButton button[kind="secondary"]:hover *,
.stButton button[kind="secondary"]:hover p {{
    color: {"#0369a1" if str(theme).lower() != "dark" else "#43d4c3"} !important;
}}

.stButton button[kind="primary"],
.stButton button[data-testid="stBaseButton-primary"],
.stFormSubmitButton button,
.stDownloadButton button {{
    background: {"linear-gradient(135deg, #0369a1 0%, #0284c7 100%)" if str(theme).lower() != "dark" else "linear-gradient(135deg, #0f766e 0%, #0284c7 100%)"} !important;
    color: #ffffff !important;
    border: 1px solid {"#0369a1" if str(theme).lower() != "dark" else "#38bdf8"} !important;
    border-radius: 10px !important;
    font-weight: 700 !important;
    box-shadow: 0 6px 18px rgba(2, 132, 199, 0.24) !important;
    {transition_css}
}}

.stButton button[kind="primary"] *,
.stButton button[kind="primary"] p,
.stButton button[kind="primary"] span,
.stButton button[kind="primary"] div,
.stButton button[data-testid="stBaseButton-primary"] *,
.stButton button[data-testid="stBaseButton-primary"] p,
.stFormSubmitButton button *,
.stFormSubmitButton button p,
.stDownloadButton button *,
.stDownloadButton button p {{
    color: #ffffff !important;
}}

.stButton button[kind="primary"]:hover,
.stButton button[data-testid="stBaseButton-primary"]:hover,
.stFormSubmitButton button:hover,
.stDownloadButton button:hover {{
    opacity: 0.95 !important;
    box-shadow: 0 10px 22px rgba(2, 132, 199, 0.34) !important;
    {hover_lift}
}}

.stButton button:disabled {{
    opacity: 0.45 !important;
}}

@media (prefers-reduced-motion: reduce) {{
    *, *::before, *::after {{ transition: none !important; animation: none !important; }}
}}

.ag-footer {{
    text-align: center; color: {t['text_muted']};
    font-size: 11px; letter-spacing: 1.5px; padding: 24px 8px 8px;
}}
</style>
""",
        unsafe_allow_html=True,
    )


def status_pill(status: str) -> str:
    """Return styled HTML status pill safely escaped."""
    norm = str(status or "REVIEW REQUIRED").upper()
    if norm in ("PASS", "APPROVED", "HEALTHY", "LIVE", "ONLINE", "LANDED", "ACTIVE"):
        cls = "ag-pill-ok"
    elif norm in ("FAIL", "FLAGGED", "CANCELLED", "UNAVAILABLE", "ERROR", "OFFLINE"):
        cls = "ag-pill-err"
    else:
        cls = "ag-pill-warn"
    return f'<span class="ag-pill {cls}">{html.escape(norm)}</span>'


def render_top_operational_bar(
    *,
    user: dict[str, Any],
    selected_airport: str,
    local_time_str: str,
    provider_health_summary: str,
    provider_ok: bool,
    alerts_count: int,
    current_theme: str,
    reduced_motion: bool = False,
) -> dict[str, bool]:
    """Render the airport top operational bar with animated AeroGuard AI logo and action clicks."""
    dot_cls = "ag-dot-ok" if provider_ok else "ag-dot-warn"
    safe_user = html.escape(str(user.get("full_name") or user.get("username") or "User"))
    safe_portal = html.escape(str(user.get("portal") or "Passenger Portal"))
    safe_role = html.escape(str(user.get("role") or "passenger").upper())
    safe_airport = html.escape(str(selected_airport or "DEL").upper())
    safe_time = html.escape(local_time_str)
    safe_health = html.escape(provider_health_summary)

    logo_html = build_aeroguard_logo_html(
        variant="header",
        theme=current_theme,
        reduced_motion=reduced_motion,
        portal_label=safe_portal,
        subtitle="Aviation Operations & Recovery",
    )

    topbar_html = f"""
<div class="ag-topbar">
<div class="ag-brand">{logo_html}</div>
<div class="ag-status-cluster">
<span class="ag-chip">✈ APT: {safe_airport}</span>
<span class="ag-chip">🕒 {safe_time}</span>
<span class="ag-chip"><span class="{dot_cls}"></span> {safe_health}</span>
<span class="ag-chip">🔔 ALERTS: {int(alerts_count)}</span>
<span class="ag-chip">👤 {safe_user} ({safe_role})</span>
</div>
</div>
"""
    st.markdown(topbar_html, unsafe_allow_html=True)

    c_theme, c_replay, c_logout, _ = st.columns([1.2, 1.4, 1.0, 5.4])
    toggle_label = "🌙 Dark Mode" if current_theme == "light" else "☀ Light Airport"
    actions = {
        "toggle_theme": c_theme.button(toggle_label, key="top_theme_toggle", use_container_width=True),
        "replay_cinematic": c_replay.button("🎬 Replay Journey", key="top_replay_cinematic", use_container_width=True),
        "logout": c_logout.button("Sign Out", key="top_logout_btn", use_container_width=True),
    }
    return actions


def render_top_navigation(allowed_pages: tuple[str, ...], active_page: str) -> str:
    """Render horizontal top navigation bar constrained to backend-authorized pages."""
    cols = st.columns(len(allowed_pages))
    selected = active_page if active_page in allowed_pages else allowed_pages[0]

    for idx, page_name in enumerate(allowed_pages):
        is_active = page_name == selected
        btn_type = "primary" if is_active else "secondary"
        if cols[idx].button(
            page_name,
            key=f"topnav_{page_name}",
            type=btn_type,
            use_container_width=True,
        ):
            selected = page_name
    return selected
