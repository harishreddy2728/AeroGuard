"""Global Flight Tracking, Satellite/Light PyDeck maps, 3D Globe, and Airport Explorer."""

from __future__ import annotations

import json
import math
from typing import Any

import airportsdata
import pandas as pd
import pydeck as pdk
import streamlit as st
import streamlit.components.v1 as components

THREE_CDN = "https://unpkg.com/three@0.128.0/build/three.min.js"
TEX_BASE = "https://raw.githubusercontent.com/mrdoob/three.js/r128/examples/textures/planets/"

AIRPORTS_IATA: dict[str, dict[str, Any]] = airportsdata.load("IATA")

INDIA_MAJOR_HUBS: tuple[str, ...] = ("DEL", "BOM", "BLR", "HYD", "COK")
GLOBAL_MAJOR_HUBS: tuple[str, ...] = (
    "DEL", "BOM", "BLR", "HYD", "COK",
    "DXB", "DOH", "SIN", "LHR", "CDG", "FRA", "AMS", "JFK", "LAX", "HND", "SYD", "YYZ",
)

VIEW_SCOPES: dict[str, dict[str, Any]] = {
    "Global Map": {"lat": 24.0, "lon": 25.0, "zoom": 1.6, "bbox": (-55.0, -165.0, 72.0, 175.0)},
    "India Map": {"lat": 21.5, "lon": 78.9, "zoom": 4.2, "bbox": (6.0, 68.0, 36.5, 97.5)},
    "Individual Airport": {"lat": 28.5562, "lon": 77.1000, "zoom": 8.0, "bbox": (26.0, 74.5, 31.0, 79.6)},
}


def get_airport_info(code: str) -> dict[str, Any] | None:
    """Look up an airport record by 3-letter IATA code from airportsdata."""
    rec = AIRPORTS_IATA.get(str(code or "").strip().upper())
    if not rec:
        return None
    return {
        "code": str(code).upper(),
        "icao": rec.get("icao") or "",
        "name": rec.get("name") or "",
        "city": rec.get("city") or "",
        "country": rec.get("country") or "",
        "lat": float(rec["lat"]),
        "lon": float(rec["lon"]),
        "tz": rec.get("tz") or "",
    }


def search_airports_catalog(query: str, limit: int = 25) -> list[dict[str, Any]]:
    """Search global airports by IATA code, city, or airport name."""
    q = str(query or "").strip().lower()
    if not q:
        codes = list(INDIA_MAJOR_HUBS) + [c for c in GLOBAL_MAJOR_HUBS if c not in INDIA_MAJOR_HUBS]
        return [info for c in codes if (info := get_airport_info(c)) is not None][:limit]

    exact: list[dict[str, Any]] = []
    partial: list[dict[str, Any]] = []
    for code, rec in AIRPORTS_IATA.items():
        city = str(rec.get("city") or "").lower()
        name = str(rec.get("name") or "").lower()
        if q == code.lower() or q == city:
            exact.append(get_airport_info(code))  # type: ignore[arg-type]
        elif q in code.lower() or q in city or q in name:
            partial.append(get_airport_info(code))  # type: ignore[arg-type]
        if len(exact) + len(partial) >= limit * 2:
            break

    return [x for x in (exact + partial) if x is not None][:limit]


def bbox_for_airport(code: str, radius_deg: float = 2.5) -> tuple[float, float, float, float]:
    """Build (lamin, lomin, lamax, lomax) around an airport for focused surveillance."""
    info = get_airport_info(code)
    if not info:
        return (26.0, 74.5, 31.0, 79.6)
    return (
        round(max(-85.0, info["lat"] - radius_deg), 3),
        round(max(-179.0, info["lon"] - radius_deg), 3),
        round(min(85.0, info["lat"] + radius_deg), 3),
        round(min(179.0, info["lon"] + radius_deg), 3),
    )


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> int:
    """Compute great-circle distance in km."""
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return max(50, int(round(2 * r * math.atan2(math.sqrt(a), math.sqrt(1 - a)))))


def render_3d_globe_map(
    *,
    selected_airport: str = "DEL",
    routes: list[dict[str, Any]] | None = None,
    aircraft: list[dict[str, Any]] | None = None,
    height: int = 430,
) -> None:
    """Render an interactive Three.js 3D Earth globe with airports, routes, and live aircraft."""
    apt = get_airport_info(selected_airport) or get_airport_info("DEL")
    hub_pins = [
        get_airport_info(code)
        for code in GLOBAL_MAJOR_HUBS
        if get_airport_info(code) is not None
    ]
    if apt and all(p["code"] != apt["code"] for p in hub_pins if p):
        hub_pins.append(apt)

    payload = json.dumps(
        {
            "focus": apt,
            "airports": hub_pins,
            "routes": routes or [],
            "aircraft": (aircraft or [])[:120],
        }
    )

    html = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8" />
<style>
  * { box-sizing: border-box; margin: 0; padding: 0; }
  body { background: transparent; overflow: hidden; font-family: 'Segoe UI', system-ui, sans-serif; }
  .box { position: relative; width: 100%; height: __H__px; border-radius: 14px; overflow: hidden;
    border: 1px solid rgba(2,132,199,.32); background: radial-gradient(circle at 50% 45%, #0f2944, #051120 82%);
    cursor: grab; }
  .box:active { cursor: grabbing; }
  canvas { display: block; width: 100%; height: 100%; }
  .hud { position: absolute; top: 12px; left: 14px; right: 14px; display: flex; justify-content: space-between;
    pointer-events: none; font-family: ui-monospace, monospace; font-size: 11px; }
  .badge { background: rgba(6,18,32,.78); border: 1px solid rgba(56,189,248,.4); padding: 5px 10px; border-radius: 7px;
    color: #bae6fd; font-weight: 700; letter-spacing: 0.8px; }
  .note { position: absolute; bottom: 10px; left: 14px; background: rgba(6,18,32,.75); border: 1px solid rgba(148,163,184,.3);
    padding: 4px 10px; border-radius: 6px; font-family: ui-monospace, monospace; font-size: 10px; color: #cbd5e1; pointer-events: none; }
  .fallback { display: none; position: absolute; inset: 0; align-items: center; justify-content: center; color: #cbd5e1; font-size: 13px; padding: 20px; text-align: center; }
</style>
</head>
<body>
<div class="box">
  <canvas id="globe"></canvas>
  <div class="fallback" id="fallback">3D WebGL globe unavailable in this browser environment. Switch to Light Geographical Map or Satellite Map.</div>
  <div class="hud"><div class="badge" id="focusBadge">3D GLOBAL VIEW</div><div class="badge" id="countBadge">0 LIVE AIRCRAFT</div></div>
  <div class="note">Drag to rotate · Scroll to zoom · Teals = airports · Amber = live OpenSky positions</div>
</div>
<script src="__THREE__"></script>
<script>
(() => {
  const data = __PAYLOAD__;
  const BASE = '__TEX__';
  const $ = id => document.getElementById(id);
  if (typeof THREE === 'undefined') { $('fallback').style.display = 'flex'; return; }
  const canvas = $('globe');
  let renderer;
  try { renderer = new THREE.WebGLRenderer({ canvas, antialias: true, alpha: true }); }
  catch (e) { $('fallback').style.display = 'flex'; return; }
  renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));

  $('focusBadge').textContent = data.focus ? `FOCUS: ${data.focus.code} · ${data.focus.city}` : 'GLOBAL 3D';
  $('countBadge').textContent = `${data.aircraft.length} AIRCRAFT · ${data.airports.length} HUBS`;

  const scene = new THREE.Scene();
  const camera = new THREE.PerspectiveCamera(36, 1, .1, 200);
  camera.position.set(0, 0, 3.6);
  const toRad = Math.PI / 180;
  const llv = (lat, lon, r = 1) => {
    const phi = (90 - lat) * toRad, th = (lon + 180) * toRad;
    return new THREE.Vector3(-r * Math.sin(phi) * Math.cos(th), r * Math.cos(phi), r * Math.sin(phi) * Math.sin(th));
  };

  const loader = new THREE.TextureLoader(); loader.setCrossOrigin('anonymous');
  const flat = (hex) => {
    const c = document.createElement('canvas'); c.width = c.height = 4;
    const g = c.getContext('2d'); g.fillStyle = hex; g.fillRect(0, 0, 4, 4);
    return new THREE.CanvasTexture(c);
  };
  const earthMat = new THREE.MeshPhongMaterial({ map: flat('#1e4b7a'), shininess: 18 });
  loader.load(BASE + 'earth_atmos_2048.jpg', t => { earthMat.map = t; earthMat.needsUpdate = true; });

  const globe = new THREE.Group();
  globe.add(new THREE.Mesh(new THREE.SphereGeometry(1, 64, 48), earthMat));
  scene.add(globe);
  scene.add(new THREE.AmbientLight(0xdbeafe, 0.85));
  const sun = new THREE.DirectionalLight(0xffffff, 0.8); sun.position.set(5, 3, 5); scene.add(sun);

  // Airport markers
  (data.airports || []).forEach(ap => {
    const isFocus = data.focus && ap.code === data.focus.code;
    const m = new THREE.Mesh(
      new THREE.SphereGeometry(isFocus ? .022 : .013, 12, 10),
      new THREE.MeshBasicMaterial({ color: isFocus ? 0x38bdf8 : 0x2dd4bf })
    );
    m.position.copy(llv(ap.lat, ap.lon, 1.008));
    globe.add(m);
  });

  // Live aircraft positions
  (data.aircraft || []).forEach(ac => {
    const m = new THREE.Mesh(
      new THREE.SphereGeometry(.010, 8, 8),
      new THREE.MeshBasicMaterial({ color: ac.on_ground ? 0x94a3b8 : 0xfbbf24 })
    );
    m.position.copy(llv(ac.latitude, ac.longitude, ac.on_ground ? 1.006 : 1.02));
    globe.add(m);
  });

  // Recovery route arcs
  (data.routes || []).forEach(rt => {
    const A = llv(rt.orig_lat, rt.orig_lon), B = llv(rt.dest_lat, rt.dest_lon);
    const om = Math.acos(Math.max(-1, Math.min(1, A.dot(B)))), so = Math.sin(om) || 1e-6;
    const pts = [];
    for (let i = 0; i <= 48; i++) {
      const t = i / 48;
      const v = A.clone().multiplyScalar(Math.sin((1 - t) * om) / so).add(B.clone().multiplyScalar(Math.sin(t * om) / so)).normalize();
      pts.push(v.multiplyScalar(1.01 + (0.03 + om * 0.08) * Math.sin(Math.PI * t)));
    }
    const geo = new THREE.TubeGeometry(new THREE.CatmullRomCurve3(pts), 48, .004, 6, false);
    globe.add(new THREE.Mesh(geo, new THREE.MeshBasicMaterial({ color: 0x38bdf8 })));
  });

  if (data.focus) {
    globe.rotation.y = -(data.focus.lon + 90) * toRad;
    globe.rotation.x = Math.max(-0.8, Math.min(0.8, data.focus.lat * toRad * 0.6));
  }

  let drag = false, px = 0, py = 0;
  canvas.addEventListener('pointerdown', e => { drag = true; px = e.clientX; py = e.clientY; });
  window.addEventListener('pointerup', () => { drag = false; });
  window.addEventListener('pointermove', e => {
    if (!drag) return;
    globe.rotation.y += (e.clientX - px) * 0.006;
    globe.rotation.x = Math.max(-1.2, Math.min(1.2, globe.rotation.x + (e.clientY - py) * 0.006));
    px = e.clientX; py = e.clientY;
  });
  canvas.addEventListener('wheel', e => {
    e.preventDefault();
    camera.position.z = Math.max(1.8, Math.min(5.2, camera.position.z + e.deltaY * 0.002));
  }, { passive: false });

  function resize() {
    const w = canvas.clientWidth, h = canvas.clientHeight;
    renderer.setSize(w, h, false); camera.aspect = w / h; camera.updateProjectionMatrix();
  }
  window.addEventListener('resize', resize); resize();

  function tick() {
    if (!drag) globe.rotation.y += 0.0012;
    renderer.render(scene, camera);
    requestAnimationFrame(tick);
  }
  tick();
})();
</script>
</body>
</html>
"""
    rendered = (
        html.replace("__H__", str(height - 8))
        .replace("__THREE__", THREE_CDN)
        .replace("__TEX__", TEX_BASE)
        .replace("__PAYLOAD__", payload)
    )
    components.html(rendered, height=height)


def render_geographic_map(
    *,
    map_mode: str = "Light Geographical Map",
    view_scope: str = "India Map",
    selected_airport: str = "DEL",
    aircraft: list[dict[str, Any]] | None = None,
    routes: list[dict[str, Any]] | None = None,
    height: int = 440,
) -> None:
    """Render Light Geo, Satellite, or Interactive 3D Globe view of airports, routes, and live aircraft."""
    if map_mode == "Interactive 3D Globe":
        render_3d_globe_map(
            selected_airport=selected_airport,
            routes=routes,
            aircraft=aircraft,
            height=height,
        )
        return

    scope_cfg = VIEW_SCOPES.get(view_scope, VIEW_SCOPES["India Map"])
    center_lat, center_lon, zoom = scope_cfg["lat"], scope_cfg["lon"], scope_cfg["zoom"]
    if view_scope == "Individual Airport":
        apt_info = get_airport_info(selected_airport)
        if apt_info:
            center_lat, center_lon, zoom = apt_info["lat"], apt_info["lon"], 7.5

    hub_codes = list(INDIA_MAJOR_HUBS if view_scope == "India Map" else GLOBAL_MAJOR_HUBS)
    if selected_airport and selected_airport.upper() not in hub_codes:
        hub_codes.append(selected_airport.upper())

    airport_rows = []
    for code in hub_codes:
        info = get_airport_info(code)
        if info:
            is_sel = code == selected_airport.upper()
            airport_rows.append(
                {
                    "code": info["code"],
                    "name": info["name"],
                    "city": info["city"],
                    "lat": info["lat"],
                    "lon": info["lon"],
                    "radius": 26000 if is_sel else 16000,
                    "color": [2, 132, 199, 235] if is_sel else [14, 116, 144, 210],
                    "tooltip_label": f"Airport {info['code']} — {info['name']} ({info['city']})",
                }
            )

    layers: list[Any] = []

    if map_mode == "Satellite Map":
        st.caption(
            "Satellite Imagery: Esri World Imagery tiles (public tile service; falls back to light map style if blocked offline)."
        )
        layers.append(
            pdk.Layer(
                "TileLayer",
                data="https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}",
                min_zoom=0,
                max_zoom=18,
                tile_size=256,
            )
        )
    else:
        layers.append(
            pdk.Layer(
                "TileLayer",
                data="https://basemaps.cartocdn.com/light_all/{z}/{x}/{y}.png",
                min_zoom=0,
                max_zoom=18,
                tile_size=256,
            )
        )

    if routes:
        route_df = pd.DataFrame(
            [
                {
                    **rt,
                    "tooltip_label": f"Recovery Route: {rt.get('origin', '')} → {rt.get('destination', '')} ({rt.get('flight', '')})",
                }
                for rt in routes
            ]
        )
        layers.append(
            pdk.Layer(
                "ArcLayer",
                data=route_df,
                get_source_position=["orig_lon", "orig_lat"],
                get_target_position=["dest_lon", "dest_lat"],
                get_source_color=[2, 132, 199, 220],
                get_target_color=[16, 185, 129, 220],
                get_width=3,
                pickable=True,
            )
        )

    if airport_rows:
        ap_df = pd.DataFrame(airport_rows)
        layers.append(
            pdk.Layer(
                "ScatterplotLayer",
                data=ap_df,
                get_position=["lon", "lat"],
                get_fill_color="color",
                get_radius="radius",
                radius_min_pixels=5,
                radius_max_pixels=15,
                pickable=True,
            )
        )

    if aircraft:
        ac_df = pd.DataFrame(
            [
                {
                    "callsign": ac.get("callsign", "UNKNOWN"),
                    "icao24": ac.get("icao24", ""),
                    "lat": ac["latitude"],
                    "lon": ac["longitude"],
                    "color": [100, 116, 139, 200] if ac.get("on_ground") else [245, 158, 11, 235],
                    "tooltip_label": (
                        f"Flight {ac.get('callsign', 'UNKNOWN')} ({ac.get('status', 'AIRBORNE')}) | "
                        f"Alt: {ac.get('altitude_ft') or 'N/A'} ft | Spd: {ac.get('velocity_kts') or 'N/A'} kts | "
                        f"Src: {ac.get('provider', 'OpenSky')} [{ac.get('freshness_status', 'live')}]"
                    ),
                }
                for ac in aircraft
                if ac.get("latitude") is not None and ac.get("longitude") is not None
            ]
        )
        if not ac_df.empty:
            layers.append(
                pdk.Layer(
                    "ScatterplotLayer",
                    data=ac_df,
                    get_position=["lon", "lat"],
                    get_fill_color="color",
                    get_radius=12000,
                    radius_min_pixels=4,
                    radius_max_pixels=10,
                    pickable=True,
                )
            )

    deck = pdk.Deck(
        layers=layers,
        initial_view_state=pdk.ViewState(
            latitude=center_lat,
            longitude=center_lon,
            zoom=zoom,
            pitch=18 if routes else 0,
        ),
        map_style=None,
        tooltip={"text": "{tooltip_label}"},
    )
    st.pydeck_chart(deck, use_container_width=True, height=height)
