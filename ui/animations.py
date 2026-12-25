"""Interactive 3D WebGL & guaranteed 2D Canvas fallback flight/takeoff animations."""

from __future__ import annotations

import json
import streamlit.components.v1 as components

THREE_CDN = "https://cdnjs.cloudflare.com/ajax/libs/three.js/r128/three.min.js"
TEX_BASE = "https://cdn.jsdelivr.net/gh/mrdoob/three.js@r128/examples/textures/planets/"


def render_takeoff_animation(height: int = 460, auto_loop: bool = True) -> None:
    """Render a real-time 3D WebGL dawn takeoff (with automatic 2D Canvas runway takeoff fallback)."""
    frame_h = max(300, int(height) - 14)
    html = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8" />
<style>
  * { box-sizing: border-box; margin: 0; padding: 0; }
  body { background: transparent; overflow: hidden; font-family: 'Segoe UI', system-ui, sans-serif; }
  .frame { position: relative; width: 100%; height: __FRAME_H__px; border-radius: 16px; overflow: hidden;
    border: 1px solid rgba(56,189,248,.42); box-shadow: 0 22px 54px rgba(8,24,44,.28); background: #050e1a; }
  canvas { display: block; width: 100%; height: 100%; }
  .hud-top { position: absolute; top: 14px; left: 16px; right: 16px; display: flex;
    justify-content: space-between; align-items: flex-start; pointer-events: none; gap: 10px; }
  .brand-badge, .t-card, .progress-wrap { background: rgba(5,14,25,.72); backdrop-filter: blur(10px);
    border: 1px solid rgba(67,212,195,.36); }
  .brand-badge { border-radius: 12px; padding: 9px 14px; pointer-events: auto; }
  .eyebrow { color: #38bdf8; font-size: 10px; font-weight: 800; letter-spacing: 2.2px; }
  .title { color: #f8fafc; font-size: 16px; font-weight: 800; letter-spacing: 1.4px; margin-top: 2px; }
  .sim-note { color: #94a3b8; font-size: 9.5px; font-family: ui-monospace, monospace; margin-top: 3px; }
  .callout-box { display: flex; flex-direction: column; align-items: flex-end; gap: 6px; pointer-events: auto; }
  .phase-row { display: flex; align-items: center; gap: 8px; }
  .phase-pill { display: flex; align-items: center; gap: 8px; background: rgba(5,14,25,.80);
    backdrop-filter: blur(10px); border: 1px solid rgba(67,212,195,.55); border-radius: 999px; padding: 7px 14px;
    color: #f8fafc; font-family: ui-monospace, Menlo, Consolas, monospace; font-size: 11.5px; font-weight: 700; letter-spacing: 1.1px; }
  .replay-btn { cursor: pointer; background: linear-gradient(135deg, #0369a1, #0284c7); color: #ffffff;
    border: 1px solid rgba(125,211,252,.65); border-radius: 999px; padding: 7px 13px;
    font-family: ui-monospace, monospace; font-size: 11px; font-weight: 800; letter-spacing: .8px; }
  .replay-btn:hover { background: linear-gradient(135deg, #0284c7, #0ea5e9); }
  .sub-pill { background: rgba(5,14,25,.72); border: 1px solid rgba(241,200,157,.38); border-radius: 999px;
    padding: 4px 12px; color: #fde68a; font-family: ui-monospace, monospace; font-size: 10px; letter-spacing: 1.1px; }
  .dot { width: 8px; height: 8px; border-radius: 50%; background: #43d4c3; box-shadow: 0 0 12px #43d4c3;
    animation: pulse .8s infinite alternate; }
  .hud-bottom { position: absolute; bottom: 12px; left: 16px; right: 16px; display: flex;
    justify-content: space-between; align-items: flex-end; gap: 10px; pointer-events: none; flex-wrap: wrap; }
  .pfd-strip { display: flex; gap: 7px; flex-wrap: wrap; }
  .t-card { border-radius: 9px; padding: 6px 10px; min-width: 78px; border-color: rgba(158,178,197,.28); }
  .t-label { font-size: 9px; letter-spacing: 1.3px; color: #94a3b8; font-family: ui-monospace, monospace; }
  .t-val { font-size: 13px; font-weight: 700; color: #f8fafc; font-family: ui-monospace, monospace; margin-top: 2px; }
  .t-val.cyan { color: #38bdf8; }
  .progress-wrap { width: 210px; border-radius: 9px; padding: 7px 11px; border-color: rgba(158,178,197,.28); }
  .progress-text { display: flex; justify-content: space-between; font-size: 9px; letter-spacing: 1.3px;
    color: #cbd5e1; font-family: ui-monospace, monospace; margin-bottom: 5px; }
  .bar-bg { width: 100%; height: 5px; background: rgba(255,255,255,.14); border-radius: 99px; overflow: hidden; }
  .bar-fill { width: 0%; height: 100%; background: linear-gradient(90deg,#0284c7,#38bdf8,#43d4c3); border-radius: 99px; }
  @keyframes pulse { from { opacity: .45; transform: scale(.85); } to { opacity: 1; transform: scale(1.2); } }
</style>
</head>
<body>
<div class="frame" id="frame">
  <canvas id="scene"></canvas>
  <div class="hud-top">
    <div class="brand-badge">
      <div class="eyebrow">AEROGUARD AI · FLIGHT DECK N787AG</div>
      <div class="title">CLEARED FOR TAKEOFF · RWY 27L</div>
      <div class="sim-note">Illustrative avionics takeoff visualization · Not live ATC telemetry</div>
    </div>
    <div class="callout-box">
      <div class="phase-row">
        <div class="phase-pill"><span class="dot"></span><span id="phaseLabel">THRUST SET · SPOOLING</span></div>
        <button class="replay-btn" id="replayBtn" type="button">↺ REPLAY</button>
      </div>
      <div class="sub-pill" id="atcCallout">ATC: WIND 270/12KT · QNH 1013 · CLIMB FL180</div>
    </div>
  </div>
  <div class="hud-bottom">
    <div class="pfd-strip">
      <div class="t-card"><div class="t-label">N1 THRUST</div><div class="t-val cyan" id="n1Val">24.0%</div></div>
      <div class="t-card"><div class="t-label">IAS</div><div class="t-val" id="iasVal">0 KTS</div></div>
      <div class="t-card"><div class="t-label">ALTITUDE</div><div class="t-val" id="altVal">0 FT</div></div>
      <div class="t-card"><div class="t-label">VERT SPD</div><div class="t-val" id="vsVal">+0 FPM</div></div>
      <div class="t-card"><div class="t-label">PITCH</div><div class="t-val" id="pitchVal">0.0°</div></div>
      <div class="t-card"><div class="t-label">FLAPS</div><div class="t-val" id="flapsVal">15°</div></div>
      <div class="t-card"><div class="t-label">GEAR</div><div class="t-val" id="gearVal">DOWN</div></div>
    </div>
    <div class="progress-wrap">
      <div class="progress-text"><span>TAKEOFF TELEMETRY</span><span id="pctVal">0%</span></div>
      <div class="bar-bg"><div class="bar-fill" id="barFill"></div></div>
    </div>
  </div>
</div>
<script src="__THREE__"></script>
<script>
(() => {
  const $ = id => document.getElementById(id);
  const AUTO_LOOP = __AUTO_LOOP__;
  const DURATION = 7800;
  const PAUSE_MS = 2200;
  const clamp = (v, a, b) => Math.max(a, Math.min(b, v));
  const lerp = (a, b, t) => a + (b - a) * t;
  const smooth = (a, b, x) => { const t = clamp((x - a) / (b - a), 0, 1); return t * t * (3 - 2 * t); };
  const hud = {
    phase: $('phaseLabel'), atc: $('atcCallout'), n1: $('n1Val'), ias: $('iasVal'),
    alt: $('altVal'), vs: $('vsVal'), pitch: $('pitchVal'), flaps: $('flapsVal'),
    gear: $('gearVal'), pct: $('pctVal'), bar: $('barFill')
  };

  function updateHUD(p, climb, pitchDeg, flapAmt, gearAmt) {
    const n1 = 24 + smooth(0, .14, p) * 74.4 - smooth(.84, 1, p) * 7.2;
    const ias = Math.round(smooth(.04, .45, p) * 162 + smooth(.45, 1, p) * 138);
    const alt = Math.round(Math.pow(climb, 1.55) * 14200);
    const vs = Math.round(smooth(.44, .62, p) * 3100 - smooth(.84, 1, p) * 400);
    let phase = 'THRUST SET · TOGA', atc = 'ATC: CLEARED FOR TAKEOFF RWY 27L · WIND 270/12KT';
    if (p > .12 && p <= .26) { phase = '80 KNOTS · THRUST CHECK'; atc = 'FO: 80 KNOTS · CAPT: CHECKED · AIRSPEED ALIVE'; }
    else if (p > .26 && p <= .42) { phase = 'V1 · DECISION SPEED'; atc = 'PFD: V1 COMMITTED · APPROACHING VR'; }
    else if (p > .42 && p <= .55) { phase = 'ROTATE (VR) · LIFTOFF'; atc = 'FO: ROTATE · PITCH 15° NOSE UP · AIRBORNE'; }
    else if (p > .55 && p <= .70) { phase = 'POSITIVE RATE · GEAR UP'; atc = 'CAPT: GEAR UP · CLIMBING THROUGH 1,500 FT'; }
    else if (p > .70 && p <= .88) { phase = 'FLAPS UP · LNAV / VNAV'; atc = 'DEP: RADAR CONTACT · CLIMB & MAINTAIN FL180'; }
    else if (p > .88) { phase = 'AEROGUARD COMMAND READY'; atc = 'ALL RECOVERY AGENTS SYNCHRONIZED · OPS ONLINE'; }
    hud.phase.textContent = phase; hud.atc.textContent = atc;
    hud.n1.textContent = n1.toFixed(1) + '%'; hud.ias.textContent = ias + ' KTS';
    hud.alt.textContent = alt.toLocaleString() + ' FT'; hud.vs.textContent = (vs >= 0 ? '+' : '') + vs.toLocaleString() + ' FPM';
    hud.pitch.textContent = Math.abs(pitchDeg).toFixed(1) + '°';
    hud.flaps.textContent = flapAmt > .6 ? '15°' : flapAmt > .05 ? 'TRANS' : 'UP';
    hud.gear.textContent = gearAmt < .3 ? 'DOWN' : gearAmt < .95 ? 'TRANS' : 'UP';
    hud.pct.textContent = Math.round(p * 100) + '%'; hud.bar.style.width = (p * 100).toFixed(1) + '%';
  }

  function startCanvas2DFallback() {
    const canvas = $('scene');
    const ctx = canvas.getContext('2d');
    if (!ctx) return;
    let t0 = performance.now();
    $('replayBtn').addEventListener('click', () => { t0 = performance.now(); });

    function resize() {
      const dpr = Math.min(window.devicePixelRatio || 1, 2);
      canvas.width = Math.max(320, canvas.clientWidth * dpr);
      canvas.height = Math.max(200, canvas.clientHeight * dpr);
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    }
    window.addEventListener('resize', resize);
    resize();

    const clouds = Array.from({ length: 8 }, (_, k) => ({
      x: 100 + k * 170, y: 75 + (k % 3) * 34, s: 26 + (k % 4) * 12
    }));

    function draw2D(now) {
      let el = now - t0;
      if (AUTO_LOOP && el > DURATION + PAUSE_MS) { t0 = now; el = 0; }
      const p = clamp(el / DURATION, 0, 1);
      const climb = smooth(.45, 1, p);
      const gearAmt = smooth(.57, .70, p);
      const flapAmt = 1 - smooth(.74, .88, p);
      const pitchDeg = smooth(.39, .56, p) * 16.5 - smooth(.78, 1, p) * 3.8;
      updateHUD(p, climb, pitchDeg, flapAmt, gearAmt);

      const W = canvas.clientWidth || 800, H = canvas.clientHeight || 400;
      const horizonY = H * 0.67 + climb * (H * 0.24);

      // Dawn sky gradient
      const skyG = ctx.createLinearGradient(0, 0, 0, Math.max(H, horizonY));
      skyG.addColorStop(0, '#07162c');
      skyG.addColorStop(0.55, '#194572');
      skyG.addColorStop(0.88, '#e39662');
      skyG.addColorStop(1, '#fbd0a3');
      ctx.fillStyle = skyG;
      ctx.fillRect(0, 0, W, H);

      // Sun glow
      const sunG = ctx.createRadialGradient(W * 0.84, horizonY - 22, 6, W * 0.84, horizonY - 22, 130);
      sunG.addColorStop(0, 'rgba(255,244,210,.95)');
      sunG.addColorStop(0.35, 'rgba(251,180,108,.45)');
      sunG.addColorStop(1, 'rgba(251,180,108,0)');
      ctx.fillStyle = sunG;
      ctx.fillRect(0, 0, W, H);

      // Moving clouds
      const scrollX = p * p * 1800;
      ctx.fillStyle = 'rgba(255,255,255,.18)';
      clouds.forEach(c => {
        const cx = ((c.x - scrollX * 0.25) % (W + 220) + (W + 220)) % (W + 220) - 110;
        const cy = c.y + climb * 55;
        ctx.beginPath();
        ctx.ellipse(cx, cy, c.s * 1.9, c.s * 0.55, 0, 0, Math.PI * 2);
        ctx.ellipse(cx - c.s * 0.6, cy + 4, c.s, c.s * 0.42, 0, 0, Math.PI * 2);
        ctx.fill();
      });

      // Terrain & Runway
      if (horizonY < H) {
        ctx.fillStyle = '#253129';
        ctx.fillRect(0, horizonY, W, H - horizonY);

        // Terminal skyline silhouettes + ATC Tower
        const tScroll = (scrollX * 0.45) % (W + 400);
        const baseTx = W * 0.65 - tScroll;
        ctx.fillStyle = '#142336';
        ctx.fillRect(baseTx, horizonY - 28, 170, 28);
        ctx.fillStyle = '#fbbf24';
        for (let wx = baseTx + 10; wx < baseTx + 160; wx += 14) {
          ctx.fillRect(wx, horizonY - 19, 7, 6);
        }
        ctx.fillStyle = '#94a3b8';
        ctx.fillRect(baseTx + 195, horizonY - 56, 7, 56);
        ctx.fillStyle = '#1e293b';
        ctx.fillRect(baseTx + 188, horizonY - 64, 21, 9);
        if (Math.sin(now * 0.008) > 0) {
          ctx.fillStyle = '#34d399';
          ctx.beginPath(); ctx.arc(baseTx + 198.5, horizonY - 68, 3.2, 0, Math.PI * 2); ctx.fill();
        }

        // Runway strip
        ctx.fillStyle = '#2c333c';
        ctx.fillRect(0, horizonY + 4, W, H - horizonY - 4);
        ctx.fillStyle = '#e2e8f0';
        ctx.fillRect(0, horizonY + 8, W, 2.5);
        // Scrolling centerline dashes & edge lights
        const dashOffset = scrollX % 76;
        for (let x = -dashOffset; x < W + 76; x += 76) {
          ctx.fillStyle = '#f8fafc';
          ctx.fillRect(x, horizonY + 26, 42, 4);
          ctx.fillStyle = 'rgba(253,224,71,.9)';
          ctx.beginPath(); ctx.arc(x + 14, horizonY + 12, 2.5, 0, Math.PI * 2); ctx.fill();
        }
      }

      // Commercial twin-jet positioned dynamically
      const planeX = lerp(W * 0.24, W * 0.62, smooth(0, 1, p));
      const baseGroundY = horizonY + 10;
      const planeY = p <= 0.45 ? baseGroundY : baseGroundY - Math.pow(climb, 1.25) * (H * 0.46);
      ctx.save();
      ctx.translate(planeX, planeY);
      ctx.rotate((-pitchDeg * Math.PI) / 180);

      // Engine contrail when rotating/airborne
      if (p > 0.35) {
        const tg = ctx.createLinearGradient(-150, 10, -18, 10);
        tg.addColorStop(0, 'rgba(255,255,255,0)');
        tg.addColorStop(1, 'rgba(186,230,253,.55)');
        ctx.strokeStyle = tg;
        ctx.lineWidth = 4;
        ctx.beginPath(); ctx.moveTo(-18, 8); ctx.lineTo(-155, 8); ctx.stroke();
      }

      // Landing gear (retracts cleanly)
      if (gearAmt < 0.92) {
        const gScale = 1 - gearAmt;
        ctx.strokeStyle = '#cbd5e1'; ctx.lineWidth = 2.4;
        ctx.beginPath(); ctx.moveTo(28, 7); ctx.lineTo(28, 7 + 12 * gScale); ctx.stroke();
        ctx.beginPath(); ctx.moveTo(-6, 7); ctx.lineTo(-6, 7 + 12 * gScale); ctx.stroke();
        ctx.fillStyle = '#0f172a';
        ctx.beginPath(); ctx.arc(28, 7 + 13 * gScale, 3.2, 0, Math.PI * 2); ctx.fill();
        ctx.beginPath(); ctx.arc(-6, 7 + 13 * gScale, 3.8, 0, Math.PI * 2); ctx.fill();
      }

      // Tail fin (AeroGuard Teal)
      ctx.fillStyle = '#0284c7';
      ctx.beginPath(); ctx.moveTo(-26, -4); ctx.lineTo(-44, -27); ctx.lineTo(-33, -27); ctx.lineTo(-14, -4); ctx.closePath(); ctx.fill();

      // Fuselage
      ctx.fillStyle = '#f8fafc';
      ctx.beginPath();
      ctx.moveTo(-40, -2);
      ctx.lineTo(36, -6);
      ctx.quadraticCurveTo(56, -2, 58, 4);
      ctx.quadraticCurveTo(46, 9, 28, 9);
      ctx.lineTo(-34, 7);
      ctx.closePath();
      ctx.fill();

      // Teal cheatline & cockpit
      ctx.fillStyle = '#0ea5e9';
      ctx.fillRect(-30, 1, 66, 2.6);
      ctx.fillStyle = '#0f172a';
      ctx.beginPath(); ctx.moveTo(41, -4); ctx.lineTo(51, 0); ctx.lineTo(42, 0); ctx.closePath(); ctx.fill();

      // Cabin windows
      ctx.fillStyle = '#334155';
      for (let wx = -22; wx < 34; wx += 5.5) ctx.fillRect(wx, -2.5, 3, 2);

      // Wing & engine nacelle
      ctx.fillStyle = '#cbd5e1';
      ctx.beginPath(); ctx.moveTo(10, 3); ctx.lineTo(-18, 12); ctx.lineTo(-26, 11); ctx.lineTo(-6, 3); ctx.closePath(); ctx.fill();
      ctx.fillStyle = '#0f2a4a';
      ctx.fillRect(-2, 7, 14, 7);
      ctx.restore();

      requestAnimationFrame(draw2D);
    }
    requestAnimationFrame(draw2D);
  }

  if (typeof THREE === 'undefined') { startCanvas2DFallback(); return; }
  const canvas = $('scene');
  let renderer;
  try { renderer = new THREE.WebGLRenderer({ canvas, antialias: true, powerPreference: 'high-performance' }); }
  catch (e) { startCanvas2DFallback(); return; }

  const lerp3 = lerp;
  const reduced = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
  renderer.shadowMap.enabled = true;
  renderer.shadowMap.type = THREE.PCFSoftShadowMap;
  renderer.outputEncoding = THREE.sRGBEncoding;
  renderer.toneMapping = THREE.ACESFilmicToneMapping;
  renderer.toneMappingExposure = 1.0;
  const maxAniso = renderer.capabilities.getMaxAnisotropy();

  const scene = new THREE.Scene();
  scene.fog = new THREE.Fog(0xb4a79b, 500, 4200);
  const camera = new THREE.PerspectiveCamera(42, 1, 1, 9000);
  const SUN = new THREE.Vector3(0.93, 0.09, -0.36).normalize();

  const sky = new THREE.Mesh(
    new THREE.SphereGeometry(6000, 32, 16),
    new THREE.ShaderMaterial({
      side: THREE.BackSide, depthWrite: false, fog: false,
      uniforms: { sunDir: { value: SUN.clone() } },
      vertexShader: 'varying vec3 vP; void main(){ vP = normalize(position); gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }',
      fragmentShader: `varying vec3 vP; uniform vec3 sunDir;
        void main(){
          float h = clamp(vP.y, 0.0, 1.0);
          vec3 top = vec3(0.07, 0.16, 0.33), mid = vec3(0.36, 0.52, 0.72), hor = vec3(0.98, 0.68, 0.45);
          vec3 c = mix(hor, mid, smoothstep(0.0, 0.22, h));
          c = mix(c, top, smoothstep(0.18, 0.8, h));
          float s = max(dot(normalize(vP), sunDir), 0.0);
          c += vec3(1.0, 0.62, 0.3) * pow(s, 6.0) * 0.55 + vec3(1.0, 0.88, 0.62) * pow(s, 160.0) * 1.8;
          gl_FragColor = vec4(c, 1.0);
        }`
    })
  );
  scene.add(sky);

  scene.add(new THREE.HemisphereLight(0x9fb8d6, 0x3a3028, 0.65));
  const sun = new THREE.DirectionalLight(0xffc58f, 2.6);
  sun.castShadow = true;
  sun.shadow.mapSize.set(2048, 2048);
  const sc = sun.shadow.camera; sc.left = -90; sc.right = 90; sc.top = 90; sc.bottom = -90; sc.near = 10; sc.far = 900;
  sun.shadow.bias = -0.0004;
  scene.add(sun); scene.add(sun.target);

  function canvasTex(w, h, draw, repeat) {
    const c = document.createElement('canvas'); c.width = w; c.height = h;
    draw(c.getContext('2d'), w, h);
    const t = new THREE.CanvasTexture(c);
    t.anisotropy = maxAniso; t.encoding = THREE.sRGBEncoding;
    if (repeat) { t.wrapS = t.wrapT = THREE.RepeatWrapping; t.repeat.set(repeat[0], repeat[1]); }
    return t;
  }
  const glowTex = canvasTex(64, 64, (g) => {
    const r = g.createRadialGradient(32, 32, 0, 32, 32, 32);
    r.addColorStop(0, 'rgba(255,255,255,1)'); r.addColorStop(.25, 'rgba(255,255,255,.55)'); r.addColorStop(1, 'rgba(255,255,255,0)');
    g.fillStyle = r; g.fillRect(0, 0, 64, 64);
  });
  const smokeTex = canvasTex(64, 64, (g) => {
    const r = g.createRadialGradient(32, 32, 0, 32, 32, 32);
    r.addColorStop(0, 'rgba(255,255,255,.7)'); r.addColorStop(1, 'rgba(255,255,255,0)');
    g.fillStyle = r; g.fillRect(0, 0, 64, 64);
  });

  const grass = canvasTex(256, 256, (g, w, h) => {
    g.fillStyle = '#3d4632'; g.fillRect(0, 0, w, h);
    for (let i = 0; i < 4000; i++) {
      const v = 48 + Math.random() * 34 | 0;
      g.fillStyle = `rgba(${v},${v + 12},${v - 8},.5)`; g.fillRect(Math.random() * w, Math.random() * h, 2, 2);
    }
  }, [90, 90]);
  const ground = new THREE.Mesh(new THREE.PlaneGeometry(9000, 9000), new THREE.MeshStandardMaterial({ map: grass, roughness: 1 }));
  ground.rotation.x = -Math.PI / 2; ground.receiveShadow = true; scene.add(ground);

  const RWY_LEN = 3200, RWY_W = 30, RWY_X0 = -200;
  const rwyTex = canvasTex(4096, 128, (g, w, h) => {
    g.fillStyle = '#2c3138'; g.fillRect(0, 0, w, h);
    g.fillStyle = '#d8dde2';
    g.fillRect(0, 5, w, 3); g.fillRect(0, 120, w, 3);
    for (let x = 260; x < w - 100; x += 64) g.fillRect(x, 62, 38, 4);
    for (let k = 0; k < 8; k++) g.fillRect(30, 14 + k * 13, 120, 7);
    for (let m = 0; m < 3; m++) { g.fillRect(420 + m * 180, 24, 70, 9); g.fillRect(420 + m * 180, 95, 70, 9); }
  });
  const runway = new THREE.Mesh(new THREE.PlaneGeometry(RWY_LEN, RWY_W), new THREE.MeshStandardMaterial({ map: rwyTex, roughness: .85 }));
  runway.rotation.x = -Math.PI / 2; runway.position.set(RWY_X0 + RWY_LEN / 2, .05, 0); runway.receiveShadow = true; scene.add(runway);

  const apron = new THREE.Mesh(new THREE.PlaneGeometry(1800, 70), new THREE.MeshStandardMaterial({ color: 0x3a4048, roughness: .9 }));
  apron.rotation.x = -Math.PI / 2; apron.position.set(500, .04, -85); apron.receiveShadow = true; scene.add(apron);

  (function lights() {
    const pos = [], col = [];
    for (let x = RWY_X0; x <= RWY_X0 + RWY_LEN; x += 45) {
      [-1, 1].forEach(s => { pos.push(x, 1.1, s * (RWY_W / 2 + 1.5)); col.push(1, .92, .72); });
    }
    for (let z = -13; z <= 13; z += 2.6) { pos.push(RWY_X0 + 2, 1.1, z); col.push(.2, 1, .45); pos.push(RWY_X0 + RWY_LEN - 2, 1.1, z); col.push(1, .2, .2); }
    const g = new THREE.BufferGeometry();
    g.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3));
    g.setAttribute('color', new THREE.Float32BufferAttribute(col, 3));
    scene.add(new THREE.Points(g, new THREE.PointsMaterial({ size: 9, map: glowTex, vertexColors: true, transparent: true, blending: THREE.AdditiveBlending, depthWrite: false, fog: false })));
  })();

  const winBase = canvasTex(256, 64, (g, w, h) => {
    g.fillStyle = '#26384d'; g.fillRect(0, 0, w, h);
    for (let x = 4; x < w; x += 16) for (let y = 6; y < h; y += 20) { g.fillStyle = '#7dd3fc'; g.fillRect(x, y, 11, 11); }
  }, [14, 1]);
  const terminal = new THREE.Mesh(new THREE.BoxGeometry(620, 26, 52),
    new THREE.MeshStandardMaterial({ map: winBase, emissive: 0x0284c7, emissiveIntensity: .35, roughness: .5 }));
  terminal.position.set(480, 13, -150); terminal.castShadow = true; terminal.receiveShadow = true; scene.add(terminal);

  const tower = new THREE.Group();
  const shaft = new THREE.Mesh(new THREE.CylinderGeometry(3.4, 5, 78, 20), new THREE.MeshStandardMaterial({ color: 0xb8c2cc, roughness: .6 }));
  shaft.position.y = 39; tower.add(shaft);
  const cab = new THREE.Mesh(new THREE.CylinderGeometry(9, 6.4, 11, 20), new THREE.MeshStandardMaterial({ color: 0x1b2a3a, emissive: 0x6fe6da, emissiveIntensity: .5 }));
  cab.position.y = 84; tower.add(cab);
  const beacon = new THREE.Sprite(new THREE.SpriteMaterial({ map: glowTex, color: 0x43f5a5, transparent: true, blending: THREE.AdditiveBlending, depthWrite: false, fog: false }));
  beacon.scale.set(14, 14, 1); beacon.position.y = 98; tower.add(beacon);
  tower.position.set(820, 0, -105); scene.add(tower);

  const white = new THREE.MeshStandardMaterial({ color: 0xf3f6f9, roughness: .32, metalness: .25 });
  const grey = new THREE.MeshStandardMaterial({ color: 0xaab6c2, roughness: .45, metalness: .5 });
  const dark = new THREE.MeshStandardMaterial({ color: 0x10151b, roughness: .5, metalness: .3 });
  const teal = new THREE.MeshStandardMaterial({ color: 0x0284c7, roughness: .35, metalness: .3 });
  const rubber = new THREE.MeshStandardMaterial({ color: 0x15181c, roughness: .9 });
  const chrome = new THREE.MeshStandardMaterial({ color: 0xd2dbe4, roughness: .25, metalness: .9 });

  const prof = [[0, 5.3], [.16, 5.1], [.33, 4.7], [.45, 4.1], [.52, 3.4], [.55, 2.6], [.55, -2.2], [.52, -3.3], [.43, -4.2], [.28, -4.9], [.12, -5.3], [0, -5.45]];
  const latheFrom = (pts, scale, phiStart, phiLen, mat) => {
    const v = pts.slice().reverse().map(p => new THREE.Vector2(p[0] * scale, p[1]));
    const m = new THREE.Mesh(new THREE.LatheGeometry(v, 48, phiStart, phiLen), mat);
    m.rotation.z = -Math.PI / 2; m.castShadow = true; return m;
  };
  const planform = (pts, depth) => {
    const s = new THREE.Shape(); s.moveTo(pts[0][0], pts[0][1]);
    for (let i = 1; i < pts.length; i++) s.lineTo(pts[i][0], pts[i][1]);
    s.closePath();
    const g = new THREE.ExtrudeGeometry(s, { depth, bevelEnabled: false });
    g.rotateX(Math.PI / 2); return g;
  };
  const wheel = (r, w) => {
    const g = new THREE.Group();
    const tire = new THREE.Mesh(new THREE.CylinderGeometry(r, r, w, 16), rubber); tire.rotation.x = Math.PI / 2; g.add(tire);
    const hub = new THREE.Mesh(new THREE.CylinderGeometry(r * .5, r * .5, w * 1.04, 12), chrome); hub.rotation.x = Math.PI / 2; g.add(hub);
    return g;
  };

  const jetRoot = new THREE.Group();
  const pitchGrp = new THREE.Group();
  const body = new THREE.Group();
  body.position.set(0.7, 1.87, 0);
  jetRoot.add(pitchGrp); pitchGrp.add(body);
  jetRoot.scale.setScalar(2.5);
  body.add(latheFrom(prof, 1, 0, Math.PI * 2, white));
  const stripeProf = prof.filter(p => p[1] < 3.6 && p[1] > -3.9);
  body.add(latheFrom(stripeProf, 1.006, .16, .13, teal));
  body.add(latheFrom(stripeProf, 1.006, Math.PI - .29, .13, teal));
  const cockpit = new THREE.Mesh(new THREE.BoxGeometry(.3, .13, .56), dark); cockpit.position.set(4.12, .27, 0); cockpit.rotation.z = -.35; body.add(cockpit);

  const wingPts = [[1.1, .4], [-1.9, 5.6], [-2.5, 5.6], [-2.4, .4]];
  const wings = [], flaps = [];
  [1, -1].forEach(s => {
    const grp = new THREE.Group(); grp.position.set(0, -.25, 0);
    const w = new THREE.Mesh(planform(wingPts, .1), white); w.scale.z = s; w.castShadow = true; grp.add(w);
    const tip = new THREE.Mesh(planform([[-1.6, 5.6], [-2.5, 5.6], [-2.45, 5.2], [-1.75, 5.2]], .12), teal); tip.scale.z = s; grp.add(tip);
    const fl = new THREE.Group(); fl.position.set(-2.44, -.04, s * .9);
    const fm = new THREE.Mesh(planform([[0, 0], [-.7, 0], [-.72, 3.2], [0, 3.2]], .06), grey); fm.scale.z = s; fl.add(fm);
    grp.add(fl); flaps.push(fl);
    body.add(grp); wings.push({ grp, s });
  });
  [1, -1].forEach(s => {
    const st = new THREE.Mesh(planform([[-4.1, .2], [-5.4, 2.6], [-5.9, 2.6], [-5.5, .2]], .07), white); st.scale.z = s; st.position.y = .2; body.add(st);
  });
  {
    const sh = new THREE.Shape(); sh.moveTo(-3.3, .3); sh.lineTo(-4.9, 3.0); sh.lineTo(-5.5, 3.0); sh.lineTo(-5.3, .3); sh.closePath();
    const fg = new THREE.ExtrudeGeometry(sh, { depth: .1, bevelEnabled: false }); fg.translate(0, 0, -.05);
    const fin = new THREE.Mesh(fg, teal); fin.castShadow = true; body.add(fin);
  }
  const fans = [];
  [1, -1].forEach(s => {
    const eg = new THREE.Group(); eg.position.set(.55, -.72, s * 1.9);
    const nac = new THREE.Mesh(new THREE.CylinderGeometry(.44, .39, 1.9, 24), white); nac.rotation.z = Math.PI / 2; eg.add(nac);
    const lip = new THREE.Mesh(new THREE.TorusGeometry(.42, .05, 10, 24), chrome); lip.rotation.y = Math.PI / 2; lip.position.x = .96; eg.add(lip);
    const inlet = new THREE.Mesh(new THREE.CircleGeometry(.4, 24), dark); inlet.rotation.y = Math.PI / 2; inlet.position.x = .93; eg.add(inlet);
    const fan = new THREE.Group(); fan.position.x = .9;
    for (let i = 0; i < 12; i++) {
      const a = i / 12 * Math.PI * 2;
      const b = new THREE.Mesh(new THREE.BoxGeometry(.02, .3, .07), grey); b.rotation.x = a; b.position.set(0, Math.cos(a) * .2, Math.sin(a) * .2); fan.add(b);
    }
    eg.add(fan); fans.push(fan);
    const pylon = new THREE.Mesh(new THREE.BoxGeometry(1.2, .5, .1), white); pylon.position.set(.1, .5, 0); eg.add(pylon);
    body.add(eg);
  });

  const noseGear = new THREE.Group(); noseGear.position.set(3.7, -.35, 0);
  { const st = new THREE.Mesh(new THREE.CylinderGeometry(.05, .06, 1.2, 10), chrome); st.position.y = -.6; noseGear.add(st);
    [-.14, .14].forEach(z => { const w = wheel(.26, .16); w.position.set(0, -1.25, z); noseGear.add(w); }); }
  body.add(noseGear);
  const mainGears = [];
  [1, -1].forEach(s => {
    const g = new THREE.Group(); g.position.set(-.7, -.4, s * 1.15);
    const st = new THREE.Mesh(new THREE.CylinderGeometry(.07, .08, 1.2, 10), chrome); st.position.y = -.6; g.add(st);
    [-.4, .4].forEach(x => [-.15, .15].forEach(z => { const w = wheel(.27, .17); w.position.set(x, -1.2, z); g.add(w); }));
    body.add(g); mainGears.push({ g, s });
  });

  const mkLight = (color, size, x, y, z) => {
    const sp = new THREE.Sprite(new THREE.SpriteMaterial({ map: glowTex, color, transparent: true, blending: THREE.AdditiveBlending, depthWrite: false, fog: false }));
    sp.scale.set(size, size, 1); sp.position.set(x, y, z); body.add(sp); return sp;
  };
  mkLight(0xff2a2a, .5, -2.5, -.2, -5.65);
  mkLight(0x2aff7a, .5, -2.5, -.2, 5.65);
  const strobes = [mkLight(0xffffff, 1.4, -2.55, -.2, 5.7), mkLight(0xffffff, 1.4, -2.55, -.2, -5.7)];
  const tipL = new THREE.Object3D(); tipL.position.set(-2.5, -.25, 5.6); body.add(tipL);
  const tipR = new THREE.Object3D(); tipR.position.set(-2.5, -.25, -5.6); body.add(tipR);
  scene.add(jetRoot);

  const TRAIL = 60;
  const mkTrail = () => {
    const g = new THREE.BufferGeometry(); const a = new Float32Array(TRAIL * 3);
    g.setAttribute('position', new THREE.BufferAttribute(a, 3));
    const p = new THREE.Points(g, new THREE.PointsMaterial({ size: 4.5, map: smokeTex, transparent: true, opacity: .3, depthWrite: false, color: 0xffffff }));
    p.frustumCulled = false; p.visible = false; scene.add(p); return { pts: p, arr: a };
  };
  const trails = [mkTrail(), mkTrail()];
  const tmp = new THREE.Vector3();

  function resize() {
    const w = canvas.clientWidth, h = canvas.clientHeight;
    if (w > 0 && h > 0) { renderer.setSize(w, h, false); camera.aspect = w / h; camera.updateProjectionMatrix(); }
  }
  window.addEventListener('resize', resize); resize();

  let t0 = null, camInit = false;
  const offA = new THREE.Vector3(-46, 7, 52), offB = new THREE.Vector3(-26, 6, 56), offC = new THREE.Vector3(-90, 40, 92);
  const desired = new THREE.Vector3(), look = new THREE.Vector3();

  function resetFlight(now) {
    t0 = now;
    camInit = false;
    trails.forEach(tr => { tr.pts.visible = false; tr.arr.fill(0); });
  }
  $('replayBtn').addEventListener('click', () => { resetFlight(performance.now()); });

  function frame(now) {
    if (t0 === null) t0 = now;
    let el = now - t0;
    if (AUTO_LOOP && el > DURATION + PAUSE_MS) { resetFlight(now); el = 0; }
    const p = clamp(el / DURATION, 0, 1), ts = el / 1000;

    const climb = smooth(.45, 1, p), gearAmt = smooth(.57, .70, p);
    const flapAmt = 1 - smooth(.74, .88, p), thrust = smooth(0, .14, p);
    const pitchDeg = smooth(.39, .56, p) * 16.5 - smooth(.78, 1, p) * 3.8;

    const x = 1300 * p * p;
    const y = p > .45 ? 260 * Math.pow(climb, 1.3) : 0;
    jetRoot.position.set(x, y, Math.sin(ts * 1.2) * .6 * climb);
    pitchGrp.rotation.z = pitchDeg * Math.PI / 180;
    pitchGrp.rotation.x = Math.sin(ts * 1.7) * .02 * climb;
    wings.forEach(w => { w.grp.rotation.x = -w.s * smooth(.4, .56, p) * .07; });
    flaps.forEach(f => { f.rotation.z = flapAmt * .5; });
    noseGear.rotation.z = gearAmt * 1.5; noseGear.visible = gearAmt < .98;
    mainGears.forEach(m => { m.g.rotation.x = m.s * gearAmt * 1.4; m.g.visible = gearAmt < .98; });
    fans.forEach(f => { f.rotation.x += .1 + thrust * .9; });
    const ph = ts % 1.1; const strobeOn = (ph < .07) || (ph > .14 && ph < .21);
    strobes.forEach(s => { s.visible = strobeOn; });
    beacon.visible = Math.sin(ts * 3.5) > 0;

    if (p > .47) {
      [tipL, tipR].forEach((tp, i) => {
        const tr = trails[i]; tr.pts.visible = true;
        tr.arr.copyWithin(3, 0, TRAIL * 3 - 3);
        tp.getWorldPosition(tmp); tr.arr[0] = tmp.x; tr.arr[1] = tmp.y; tr.arr[2] = tmp.z;
        tr.pts.geometry.attributes.position.needsUpdate = true;
      });
    }

    sun.position.copy(jetRoot.position).addScaledVector(SUN, 400);
    sun.target.position.copy(jetRoot.position);
    const o = new THREE.Vector3().lerpVectors(offA, offB, smooth(0, .46, p)).lerp(offC, smooth(.46, 1, p));
    desired.copy(jetRoot.position).add(o);
    if (!camInit) { camera.position.copy(desired); camInit = true; } else camera.position.lerp(desired, .2);
    look.copy(jetRoot.position).add(new THREE.Vector3(28, 5 + y * .06, 0));
    camera.lookAt(look);
    sky.position.copy(camera.position);

    updateHUD(p, climb, pitchDeg, flapAmt, gearAmt);
    renderer.render(scene, camera);
    requestAnimationFrame(frame);
  }
  requestAnimationFrame(frame);
})();
</script>
</body>
</html>
"""
    rendered = (
        html.replace("__FRAME_H__", str(frame_h))
        .replace("__THREE__", THREE_CDN)
        .replace("__AUTO_LOOP__", "true" if auto_loop else "false")
    )
    components.html(rendered, height=height)


def render_route_radar(
    origin_code: str,
    dest_code: str,
    origin_coords: tuple[float, float],
    dest_coords: tuple[float, float],
    hub_code: str | None = None,
    hub_coords: tuple[float, float] | None = None,
    flight_code: str = "AG-REC",
    distance_km: int = 0,
    height: int = 360,
) -> None:
    """Render interactive 3D Earth route arc with animated aircraft and guaranteed 2D Canvas radar fallback."""
    payload = json.dumps(
        {
            "origin": {"code": origin_code, "lat": origin_coords[0], "lon": origin_coords[1]},
            "dest": {"code": dest_code, "lat": dest_coords[0], "lon": dest_coords[1]},
            "hub": (
                {"code": hub_code, "lat": hub_coords[0], "lon": hub_coords[1]}
                if hub_code and hub_coords
                else None
            ),
            "flight": flight_code,
            "distanceKm": distance_km,
        }
    )

    html = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8" />
<style>
  * { box-sizing: border-box; margin: 0; padding: 0; }
  body { background: transparent; overflow: hidden; font-family: 'Segoe UI', system-ui, sans-serif; }
  .box { position: relative; width: 100%; height: __H__px; border-radius: 16px; overflow: hidden;
    border: 1px solid rgba(56,189,248,.42); background: radial-gradient(circle at 50% 45%, #0e2640, #030911 80%);
    box-shadow: 0 18px 40px rgba(8,24,44,.28); cursor: grab; }
  .box:active { cursor: grabbing; }
  canvas { display: block; width: 100%; height: 100%; }
  .top { position: absolute; top: 12px; left: 16px; right: 16px; display: flex; justify-content: space-between;
    pointer-events: none; font-family: ui-monospace, monospace; font-size: 11px; }
  .badge { background: rgba(6,17,29,.82); border: 1px solid rgba(67,212,195,.48); padding: 5px 11px; border-radius: 7px;
    color: #7dd3fc; font-weight: 700; letter-spacing: 1px; backdrop-filter: blur(8px); }
  .note { position: absolute; bottom: 12px; left: 16px; background: rgba(6,17,29,.78); border: 1px solid rgba(130,170,200,.28);
    padding: 4px 10px; border-radius: 6px; font-family: ui-monospace, monospace; font-size: 10px; color: #cbd5e1; pointer-events: none; }
</style>
</head>
<body>
<div class="box" id="box">
  <canvas id="globe"></canvas>
  <div class="top"><div class="badge" id="routeBadge">ROUTE</div><div class="badge" id="distBadge">GREAT-CIRCLE</div></div>
  <div class="note" id="note">Drag to rotate · Illustrative great-circle path (not live ADS-B tracking)</div>
</div>
<script src="__THREE__"></script>
<script>
(() => {
  const data = __PAYLOAD__;
  const BASE = '__TEX__';
  const $ = id => document.getElementById(id);
  const clamp = (v, a, b) => Math.max(a, Math.min(b, v));
  const toRad = Math.PI / 180;
  const hav = (a, b) => {
    const dp = (b.lat - a.lat) * toRad, dl = (b.lon - a.lon) * toRad;
    const h = Math.sin(dp / 2) ** 2 + Math.cos(a.lat * toRad) * Math.cos(b.lat * toRad) * Math.sin(dl / 2) ** 2;
    return Math.round(2 * 6371 * Math.atan2(Math.sqrt(h), Math.sqrt(1 - h)));
  };
  $('routeBadge').textContent = data.hub
    ? `${data.flight} · ${data.origin.code} ➔ ${data.hub.code} ➔ ${data.dest.code}`
    : `${data.flight} · ${data.origin.code} ➔ ${data.dest.code}`;
  const km = data.distanceKm || (data.hub ? hav(data.origin, data.hub) + hav(data.hub, data.dest) : hav(data.origin, data.dest));
  $('distBadge').textContent = `${km.toLocaleString()} KM · GREAT-CIRCLE`;

  function start2DRadarFallback() {
    const c = $('globe');
    const ctx = c.getContext('2d');
    if (!ctx) return;
    $('note').textContent = '2D Radar Mode · Illustrative great-circle path (not live ADS-B tracking)';
    function resize() {
      const dpr = Math.min(window.devicePixelRatio || 1, 2);
      c.width = Math.max(300, c.clientWidth * dpr);
      c.height = Math.max(180, c.clientHeight * dpr);
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    }
    window.addEventListener('resize', resize); resize();
    const t0 = performance.now();
    function loop(now) {
      const W = c.clientWidth || 640, H = c.clientHeight || 320;
      const t = ((now - t0) / 7000) % 1;
      ctx.fillStyle = '#07172a'; ctx.fillRect(0, 0, W, H);
      ctx.strokeStyle = 'rgba(56,189,248,.14)'; ctx.lineWidth = 1;
      for (let r = 45; r < W; r += 55) { ctx.beginPath(); ctx.arc(W/2, H/2, r, 0, Math.PI*2); ctx.stroke(); }

      const p1 = { x: W * 0.18, y: H * 0.64 };
      const p2 = { x: W * 0.82, y: H * 0.42 };
      const cp = { x: W * 0.50, y: H * 0.14 };

      ctx.strokeStyle = 'rgba(148,163,184,.35)'; ctx.setLineDash([6, 6]); ctx.lineWidth = 2;
      ctx.beginPath(); ctx.moveTo(p1.x, p1.y); ctx.quadraticCurveTo(cp.x, cp.y, p2.x, p2.y); ctx.stroke();
      ctx.setLineDash([]);

      // Moving aircraft along Bezier arc
      const u = t;
      const ax = (1-u)*(1-u)*p1.x + 2*(1-u)*u*cp.x + u*u*p2.x;
      const ay = (1-u)*(1-u)*p1.y + 2*(1-u)*u*cp.y + u*u*p2.y;
      const dx = 2*(1-u)*(cp.x-p1.x) + 2*u*(p2.x-cp.x);
      const dy = 2*(1-u)*(cp.y-p1.y) + 2*u*(p2.y-cp.y);
      const ang = Math.atan2(dy, dx);

      ctx.strokeStyle = '#38bdf8'; ctx.lineWidth = 3;
      ctx.beginPath(); ctx.moveTo(p1.x, p1.y);
      for (let k = 0.05; k <= u; k += 0.05) {
        const bx = (1-k)*(1-k)*p1.x + 2*(1-k)*k*cp.x + k*k*p2.x;
        const by = (1-k)*(1-k)*p1.y + 2*(1-k)*k*cp.y + k*k*p2.y;
        ctx.lineTo(bx, by);
      }
      ctx.stroke();

      [p1, p2].forEach((pt, idx) => {
        ctx.fillStyle = '#43d4c3'; ctx.beginPath(); ctx.arc(pt.x, pt.y, 6, 0, Math.PI*2); ctx.fill();
        ctx.fillStyle = '#f8fafc'; ctx.font = 'bold 12px ui-monospace, monospace';
        ctx.fillText(idx === 0 ? data.origin.code : data.dest.code, pt.x - 14, pt.y + 22);
      });

      ctx.save(); ctx.translate(ax, ay); ctx.rotate(ang);
      ctx.fillStyle = '#ffffff';
      ctx.beginPath(); ctx.moveTo(11, 0); ctx.lineTo(-7, -7); ctx.lineTo(-3, 0); ctx.lineTo(-7, 7); ctx.closePath(); ctx.fill();
      ctx.restore();
      requestAnimationFrame(loop);
    }
    requestAnimationFrame(loop);
  }

  if (typeof THREE === 'undefined') { start2DRadarFallback(); return; }
  const canvas = $('globe'), box = $('box');
  let renderer;
  try { renderer = new THREE.WebGLRenderer({ canvas, antialias: true, alpha: true }); }
  catch (e) { start2DRadarFallback(); return; }
  renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
  const reduced = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  const scene = new THREE.Scene();
  const camera = new THREE.PerspectiveCamera(36, 1, .1, 200);
  camera.position.set(0, 0, 3.7);
  const SUN = new THREE.Vector3(.45, .25, .85).normalize();
  const llv = (lat, lon, r = 1) => {
    const phi = (90 - lat) * toRad, th = (lon + 180) * toRad;
    return new THREE.Vector3(-r * Math.sin(phi) * Math.cos(th), r * Math.cos(phi), r * Math.sin(phi) * Math.sin(th));
  };
  const flat = (hex) => {
    const c = document.createElement('canvas'); c.width = c.height = 4;
    const g = c.getContext('2d'); g.fillStyle = hex; g.fillRect(0, 0, 4, 4);
    return new THREE.CanvasTexture(c);
  };
  const loader = new THREE.TextureLoader(); loader.setCrossOrigin('anonymous');
  const dayTex = { value: flat('#1d4b73') }, nightTex = { value: flat('#04101d') };
  loader.load(BASE + 'earth_atmos_2048.jpg', t => { dayTex.value = t; });
  loader.load(BASE + 'earth_lights_2048.png', t => { nightTex.value = t; });

  const globe = new THREE.Group(); scene.add(globe);
  const earth = new THREE.Mesh(
    new THREE.SphereGeometry(1, 64, 48),
    new THREE.ShaderMaterial({
      uniforms: { dayMap: dayTex, nightMap: nightTex, sunDir: { value: SUN } },
      vertexShader: `varying vec2 vUv; varying vec3 vN; void main(){ vUv = uv; vN = normalize(mat3(modelMatrix) * normal); gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }`,
      fragmentShader: `uniform sampler2D dayMap; uniform sampler2D nightMap; uniform vec3 sunDir; varying vec2 vUv; varying vec3 vN;
        void main(){ float d = dot(normalize(vN), normalize(sunDir)); vec3 day = texture2D(dayMap, vUv).rgb * (0.28 + 0.9 * max(d, 0.0));
          vec3 night = texture2D(nightMap, vUv).rgb * vec3(1.0, 0.8, 0.5); gl_FragColor = vec4(mix(night, day, smoothstep(-0.15, 0.25, d)), 1.0); }`
    })
  );
  globe.add(earth);

  const nodes = [data.origin].concat(data.hub ? [data.hub] : [], [data.dest]);
  const arc = (a, b, n) => {
    const A = llv(a.lat, a.lon), B = llv(b.lat, b.lon);
    const om = Math.acos(clamp(A.dot(B), -1, 1)), so = Math.sin(om) || 1e-6, lift = .04 + om * .1, pts = [];
    for (let i = 0; i <= n; i++) {
      const t = i / n;
      const v = A.clone().multiplyScalar(Math.sin((1 - t) * om) / so).add(B.clone().multiplyScalar(Math.sin(t * om) / so)).normalize();
      pts.push(v.multiplyScalar(1.006 + lift * Math.sin(Math.PI * t)));
    }
    return pts;
  };
  let pts = [];
  for (let i = 0; i < nodes.length - 1; i++) { const seg = arc(nodes[i], nodes[i + 1], 80); pts = pts.concat(i ? seg.slice(1) : seg); }
  const curve = new THREE.CatmullRomCurve3(pts);
  const SEG = 220, RAD = 6;
  globe.add(new THREE.Mesh(new THREE.TubeGeometry(curve, SEG, .004, RAD, false), new THREE.MeshBasicMaterial({ color: 0xa5d0e8, transparent: true, opacity: .3 })));
  const doneGeo = new THREE.TubeGeometry(curve, SEG, .0055, RAD, false);
  const done = new THREE.Mesh(doneGeo, new THREE.MeshBasicMaterial({ color: 0x43d4c3 }));
  doneGeo.setDrawRange(0, 0); globe.add(done);

  const jet = new THREE.Group();
  const wm = new THREE.MeshBasicMaterial({ color: 0xffffff });
  const fus = new THREE.Mesh(new THREE.ConeGeometry(.022, .08, 12), wm); fus.rotation.z = -Math.PI / 2; jet.add(fus);
  const wing = new THREE.Mesh(new THREE.BoxGeometry(.018, .004, .09), new THREE.MeshBasicMaterial({ color: 0x38bdf8 })); jet.add(wing);
  globe.add(jet);

  const mid = pts[Math.floor(pts.length / 2)].clone().normalize();
  const target = new THREE.Quaternion().setFromUnitVectors(mid, new THREE.Vector3(0, 0, 1));
  globe.quaternion.copy(target);
  let interacting = false, last = null;
  const AX = new THREE.Vector3(1, 0, 0), AY = new THREE.Vector3(0, 1, 0);
  box.addEventListener('pointerdown', e => { interacting = true; last = [e.clientX, e.clientY]; box.setPointerCapture(e.pointerId); });
  box.addEventListener('pointermove', e => {
    if (!interacting) return;
    globe.rotateOnWorldAxis(AY, (e.clientX - last[0]) * .006);
    globe.rotateOnWorldAxis(AX, (e.clientY - last[1]) * .006);
    last = [e.clientX, e.clientY];
  });
  const up = () => { interacting = false; };
  box.addEventListener('pointerup', up); box.addEventListener('pointercancel', up);

  function resize() {
    const w = canvas.clientWidth, h = canvas.clientHeight;
    if (w > 0 && h > 0) { renderer.setSize(w, h, false); camera.aspect = w / h; camera.updateProjectionMatrix(); }
  }
  window.addEventListener('resize', resize); resize();

  const startT = performance.now(), m4 = new THREE.Matrix4(), q = new THREE.Quaternion();
  function loop(now) {
    const t = (now - startT) / 1000;
    if (!interacting && !reduced) globe.rotateOnWorldAxis(AY, .001);
    const u = clamp((t % 9.5) / 8.5, 0, 1);
    done.geometry.setDrawRange(0, Math.floor(u * SEG) * RAD * 6);
    const P = curve.getPointAt(u), T = curve.getTangentAt(u).normalize(), N = P.clone().normalize();
    const Z = new THREE.Vector3().crossVectors(T, N).normalize(), Y = new THREE.Vector3().crossVectors(Z, T).normalize();
    m4.makeBasis(T, Y, Z); q.setFromRotationMatrix(m4);
    jet.position.copy(P); jet.quaternion.copy(q);
    renderer.render(scene, camera);
    requestAnimationFrame(loop);
  }
  requestAnimationFrame(loop);
})();
</script>
</body>
</html>
"""
    rendered = (
        html.replace("__H__", str(max(240, int(height) - 12)))
        .replace("__THREE__", THREE_CDN)
        .replace("__TEX__", TEX_BASE)
        .replace("__PAYLOAD__", payload)
    )
    components.html(rendered, height=height)
