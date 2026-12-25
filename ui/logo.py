"""Reusable lightweight SVG + CSS animated AeroGuard AI brand identity."""

from __future__ import annotations

import html
import streamlit as st


def build_aeroguard_logo_html(
    *,
    variant: str = "header",
    theme: str = "light",
    reduced_motion: bool = False,
    portal_label: str = "",
    subtitle: str = "",
) -> str:
    """Return HTML/CSS for the AeroGuard AI logo with small commercial jet takeoff, clouds & airflow.

    Parameters
    ----------
    variant:
        "hero" for the login/intro surface over open sky; "header" for the top bar across portals.
    theme:
        "light" (navy wordmark + sky blue AI) or "dark" (white wordmark + sky blue AI).
    reduced_motion:
        When True, renders clean static aircraft beside AeroGuard AI without looping animation.
    portal_label:
        Optional portal suffix rendered beside/under header branding (e.g., "PASSENGER PORTAL").
    subtitle:
        Optional compact subtitle under header wordmark.
    """
    is_hero = variant == "hero"
    is_dark_surface = is_hero or str(theme).lower() == "dark"

    uid = "hero" if is_hero else "hdr"
    primary_color = "#ffffff" if is_hero else ("#edf4fa" if is_dark_surface else "#0f2a4a")
    ai_color = "#7dd3fc" if is_hero else ("#38bdf8" if is_dark_surface else "#0284c7")
    plane_body = "#f8fafc" if is_dark_surface else "#0f2a4a"
    plane_wing = "#bae6fd" if is_dark_surface else "#0284c7"
    plane_accent = "#38bdf8" if is_dark_surface else "#0ea5e9"
    stream_color = "rgba(186, 230, 253, 0.72)" if is_dark_surface else "rgba(2, 132, 199, 0.48)"
    stream_soft = "rgba(226, 232, 240, 0.42)" if is_dark_surface else "rgba(56, 189, 248, 0.30)"
    cloud_top = "rgba(255, 255, 255, 0.92)" if is_dark_surface else "rgba(255, 255, 255, 0.96)"
    cloud_mid = "rgba(226, 232, 240, 0.74)" if is_dark_surface else "rgba(203, 213, 225, 0.85)"
    cloud_shadow = "rgba(148, 163, 184, 0.44)" if is_dark_surface else "rgba(100, 116, 139, 0.45)"

    svg_w = 430 if is_hero else 235
    svg_h = 104 if is_hero else 52
    word_size = "46px" if is_hero else "22px"
    word_top = "44px" if is_hero else "18px"
    plane_scale = 0.84
    plane_base_x = 24
    plane_base_y = 58

    motion_css = ""
    if not reduced_motion:
        motion_css = f"""
  @keyframes agJetTakeoff_{uid} {{
    0%   {{ opacity: 0;   transform: translate({plane_base_x}px, {plane_base_y}px) rotate(0deg) scale({plane_scale}); }}
    8%   {{ opacity: 1;   transform: translate({plane_base_x}px, {plane_base_y}px) rotate(0deg) scale({plane_scale}); }}
    24%  {{ opacity: 1;   transform: translate({plane_base_x + 28}px, {plane_base_y}px) rotate(-2deg) scale({plane_scale}); }}
    46%  {{ opacity: 1;   transform: translate({plane_base_x + 92}px, {plane_base_y - 16}px) rotate(-14deg) scale({round(plane_scale * 0.92, 2)}); }}
    68%  {{ opacity: 1;   transform: translate({plane_base_x + 178}px, {plane_base_y - 36}px) rotate(-19deg) scale({round(plane_scale * 0.72, 2)}); }}
    82%  {{ opacity: 0;   transform: translate({plane_base_x + 226}px, {plane_base_y - 44}px) rotate(-16deg) scale({round(plane_scale * 0.56, 2)}); }}
    92%  {{ opacity: 0;   transform: translate({plane_base_x}px, {plane_base_y}px) rotate(0deg) scale({plane_scale}); }}
    100% {{ opacity: 1;   transform: translate({plane_base_x}px, {plane_base_y}px) rotate(0deg) scale({plane_scale}); }}
  }}
  @keyframes agAirFlow_{uid} {{
    0%, 10% {{ opacity: 0; stroke-dashoffset: 130; }}
    24%     {{ opacity: 0.72; }}
    58%     {{ opacity: 0.65; stroke-dashoffset: 0; }}
    80%, 100% {{ opacity: 0; stroke-dashoffset: -120; }}
  }}
  @keyframes agCloudPartA_{uid} {{
    0%, 100% {{ transform: translate(0px, 0px); opacity: 0.86; }}
    50%      {{ transform: translate(8px, -2px); opacity: 0.96; }}
  }}
  @keyframes agCloudPartB_{uid} {{
    0%, 100% {{ transform: translate(0px, 0px); opacity: 0.80; }}
    52%      {{ transform: translate(12px, 2px); opacity: 0.92; }}
  }}
  @keyframes agParticle_{uid} {{
    0%, 16% {{ opacity: 0; transform: translateX(0px); }}
    36%     {{ opacity: 0.7; }}
    74%     {{ opacity: 0; transform: translateX(-26px); }}
    100%    {{ opacity: 0; transform: translateX(0px); }}
  }}
  .ag-logo-{uid} .ag-jet {{
    animation: agJetTakeoff_{uid} 9.5s cubic-bezier(0.35, 0.1, 0.25, 1) infinite;
  }}
  .ag-logo-{uid} .ag-stream-main {{
    animation: agAirFlow_{uid} 9.5s ease-in-out infinite;
  }}
  .ag-logo-{uid} .ag-stream-sub {{
    animation: agAirFlow_{uid} 9.5s ease-in-out 0.35s infinite;
  }}
  .ag-logo-{uid} .ag-cloud-1 {{
    animation: agCloudPartA_{uid} 9.5s ease-in-out infinite;
  }}
  .ag-logo-{uid} .ag-cloud-2 {{
    animation: agCloudPartB_{uid} 9.5s ease-in-out infinite;
  }}
  .ag-logo-{uid} .ag-p1 {{ animation: agParticle_{uid} 9.5s ease-out infinite; }}
  .ag-logo-{uid} .ag-p2 {{ animation: agParticle_{uid} 9.5s ease-out 0.45s infinite; }}
"""
    else:
        motion_css = f"""
  .ag-logo-{uid} .ag-jet {{
    transform: translate({plane_base_x + 14}px, {plane_base_y - 3}px) rotate(-7deg) scale({plane_scale});
  }}
  .ag-logo-{uid} .ag-stream-main,
  .ag-logo-{uid} .ag-stream-sub,
  .ag-logo-{uid} .ag-p1,
  .ag-logo-{uid} .ag-p2 {{ opacity: 0.45; }}
"""

    safe_portal = html.escape(portal_label.strip()) if portal_label else ""
    safe_sub = html.escape(subtitle.strip()) if subtitle else ""

    meta_block = ""
    if safe_portal or safe_sub:
        portal_chip = (
            f'<span class="ag-logo-portal-{uid}">{safe_portal}</span>'
            if safe_portal
            else ""
        )
        sub_line = f'<div class="ag-logo-sub-{uid}">{safe_sub}</div>' if safe_sub else ""
        meta_block = f'<div class="ag-logo-meta-{uid}">{portal_chip}{sub_line}</div>'

    raw_html = f"""
<style>
  .ag-logo-container-{uid} {{
    display: inline-flex;
    align-items: center;
    gap: 10px;
    background: transparent;
  }}
  .ag-logo-{uid} {{
    position: relative;
    width: {svg_w}px;
    max-width: 100%;
    height: {svg_h}px;
    overflow: visible;
    user-select: none;
  }}
  .ag-logo-{uid} svg {{
    display: block;
    width: 100%;
    height: 100%;
    overflow: visible;
  }}
  .ag-wordmark-{uid} {{
    position: absolute;
    left: {64 if is_hero else 38}px;
    top: {word_top};
    font-family: 'Segoe UI', system-ui, -apple-system, sans-serif;
    font-size: {word_size};
    font-weight: 800;
    letter-spacing: -0.02em;
    line-height: 1.08;
    color: {primary_color};
    white-space: nowrap;
    pointer-events: none;
    {"text-shadow: 0 2px 12px rgba(4, 12, 24, 0.45);" if is_hero else ""}
  }}
  .ag-wordmark-{uid} span.ai {{
    color: {ai_color};
    font-weight: 800;
  }}
  .ag-logo-meta-{uid} {{
    display: flex;
    flex-direction: column;
    gap: 2px;
  }}
  .ag-logo-portal-{uid} {{
    display: inline-block;
    font-family: ui-monospace, Menlo, Consolas, monospace;
    font-size: 10.5px;
    font-weight: 800;
    letter-spacing: 1.1px;
    color: {ai_color};
    text-transform: uppercase;
  }}
  .ag-logo-sub-{uid} {{
    font-size: 10px;
    font-weight: 600;
    color: {"#cbd5e1" if is_dark_surface else "#475569"};
    letter-spacing: 0.8px;
    text-transform: uppercase;
  }}
  @media (prefers-reduced-motion: reduce) {{
    .ag-logo-{uid} * {{
      animation: none !important;
      transition: none !important;
    }}
  }}
  {motion_css}
</style>

<div class="ag-logo-container-{uid}">
  <div class="ag-logo-{uid}" aria-label="AeroGuard AI Logo">
    <svg viewBox="0 0 360 88" preserveAspectRatio="xMinYMid meet" fill="none" xmlns="http://www.w3.org/2000/svg">
      <defs>
        <filter id="agCloudSoft_{uid}" x="-15%" y="-25%" width="130%" height="150%">
          <feGaussianBlur stdDeviation="2.1" />
        </filter>
        <linearGradient id="agCloudGrad_{uid}" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stop-color="{cloud_top}" />
          <stop offset="65%" stop-color="{cloud_mid}" />
          <stop offset="100%" stop-color="{cloud_shadow}" />
        </linearGradient>
        <linearGradient id="agAirGrad_{uid}" x1="0" y1="0" x2="1" y2="0">
          <stop offset="0%" stop-color="{stream_color}" stop-opacity="0" />
          <stop offset="45%" stop-color="{stream_color}" stop-opacity="0.9" />
          <stop offset="100%" stop-color="{stream_soft}" stop-opacity="0.1" />
        </linearGradient>
      </defs>

      <!-- Soft layered volumetric clouds positioned strictly above the climb path (never covering wordmark) -->
      <g class="ag-cloud-1" filter="url(#agCloudSoft_{uid})">
        <path d="M128 24 C128 16, 138 11, 148 13 C153 6, 168 5, 177 12 C186 11, 195 16, 195 23 C195 27, 190 29, 182 29 L136 29 C130 29, 128 27, 128 24 Z" fill="url(#agCloudGrad_{uid})" opacity="0.82"/>
      </g>
      <g class="ag-cloud-2" filter="url(#agCloudSoft_{uid})">
        <path d="M214 21 C214 14, 223 10, 232 12 C238 4, 255 3, 265 11 C275 9, 286 14, 286 21 C286 26, 280 28, 272 28 L222 28 C216 28, 214 25, 214 21 Z" fill="url(#agCloudGrad_{uid})" opacity="0.90"/>
        <path d="M276 26 C276 21, 283 18, 290 19 C295 14, 308 14, 315 19 C321 19, 327 22, 327 26 C327 29, 323 30, 317 30 L282 30 C278 30, 276 29, 276 26 Z" fill="url(#agCloudGrad_{uid})" opacity="0.65"/>
      </g>

      <!-- Smooth curved aerodynamic streamlines along takeoff trajectory -->
      <path class="ag-stream-main"
            d="M 18 58 Q 105 56, 236 16"
            stroke="url(#agAirGrad_{uid})"
            stroke-width="1.6"
            stroke-linecap="round"
            stroke-dasharray="78 130"
            fill="none" />
      <path class="ag-stream-sub"
            d="M 24 63 Q 112 61, 242 22"
            stroke="{stream_soft}"
            stroke-width="1.1"
            stroke-linecap="round"
            stroke-dasharray="54 140"
            fill="none" />

      <!-- Subtle micro air-wake particles -->
      <circle class="ag-p1" cx="78" cy="48" r="1.4" fill="{plane_accent}" />
      <circle class="ag-p2" cx="136" cy="36" r="1.2" fill="{cloud_top}" />

      <!-- Miniature realistic commercial passenger aircraft silhouette (smaller than wordmark) -->
      <g class="ag-jet">
        <!-- Vertical tail fin & horizontal stabilizer -->
        <path d="M-14 -1 L-21 -10 L-16 -10 L-9 -1 Z" fill="{plane_wing}" />
        <path d="M-14 0 L-19 3 L-15 3 L-10 0 Z" fill="{plane_body}" opacity="0.85" />
        <!-- Fuselage & nose cone -->
        <path d="M-16 0 C-16 -2.6, 10 -3.2, 18 -1.4 C21.5 -0.6, 22.5 0.5, 21.8 1.2 C20.4 2.1, 14 2.3, -13 2.0 Z" fill="{plane_body}" />
        <!-- Cockpit windshield -->
        <path d="M14.5 -1.6 L18.8 -0.8 L15.2 -0.3 Z" fill="{ai_color}" opacity="0.9" />
        <!-- Airline cheatline -->
        <path d="M-11 0.2 L14 0.1" stroke="{plane_accent}" stroke-width="0.9" stroke-linecap="round" />
        <!-- Swept wing & underwing turbofan nacelle -->
        <path d="M2 0.8 L-8 6.5 L-11.5 6.2 L-3 0.8 Z" fill="{plane_wing}" />
        <rect x="-1.5" y="2.0" width="6.2" height="2.4" rx="1.1" fill="{plane_body}" />
      </g>
    </svg>
    <div class="ag-wordmark-{uid}">AeroGuard</div>
  </div>
  {meta_block}
</div>
"""
    return "\n".join(line.strip() for line in raw_html.splitlines() if line.strip())


def render_aeroguard_logo(
    *,
    variant: str = "hero",
    theme: str = "light",
    reduced_motion: bool = False,
    portal_label: str = "",
    subtitle: str = "",
) -> None:
    """Render the AeroGuard AI animated SVG logo inside Streamlit."""
    st.markdown(
        build_aeroguard_logo_html(
            variant=variant,
            theme=theme,
            reduced_motion=reduced_motion,
            portal_label=portal_label,
            subtitle=subtitle,
        ),
        unsafe_allow_html=True,
    )
