"""Full-screen real-time 3D WebGL sunset aircraft takeoff intro for AeroGuard AI."""

from __future__ import annotations

import json
from pathlib import Path

import streamlit as st
from streamlit import runtime

THREE_CDN = "https://cdnjs.cloudflare.com/ajax/libs/three.js/r128/three.min.js"
PROJECT_ROOT = Path(__file__).resolve().parent.parent
LOCAL_THREE_PATH = PROJECT_ROOT / "static" / "js" / "three.min.js"


def _get_three_script_urls() -> list[str]:
    """Return ordered list of Three.js script URLs (local runtime/static first, CDN fallback)."""
    urls: list[str] = []
    if LOCAL_THREE_PATH.is_file():
        try:
            if runtime.exists():
                rt = runtime.get_instance()
                m_url = rt.media_file_mgr.add(
                    str(LOCAL_THREE_PATH),
                    "application/javascript",
                    "aeroguard_three_r128",
                )
                if m_url:
                    urls.append(str(m_url))
        except Exception:
            pass
        urls.append("/app/static/js/three.min.js")
    urls.append(THREE_CDN)
    return urls


def render_fullscreen_3d_takeoff_intro(*, reduced_motion: bool = False) -> None:
    """Render full-viewport real-time Three.js 3D sunset takeoff intro, transitioning to Login."""
    three_urls = json.dumps(_get_three_script_urls())
    reduced_js = "true" if reduced_motion else "false"

    # Discreet native Streamlit button used both for manual skip and JS auto-transition on animation end.
    clicked_skip = st.button("Skip Intro →", key="skip_3d_intro_btn", type="secondary")
    if clicked_skip:
        st.session_state.intro_done = True
        st.rerun()

    intro_html = f"""
<style>
  html, body, .stApp {{
    overflow: hidden !important;
    height: 100vh !important;
    margin: 0 !important;
    padding: 0 !important;
    background: #090c14 !important;
  }}
  header[data-testid="stHeader"],
  [data-testid="stSidebar"],
  [data-testid="collapsedControl"],
  [data-testid="stToolbar"],
  #MainMenu,
  footer {{
    display: none !important;
  }}
  .block-container,
  [data-testid="stMainBlockContainer"] {{
    padding: 0 !important;
    margin: 0 !important;
    max-width: 100vw !important;
  }}
  /* Position the Skip Intro button discreetly above the full-screen canvas */
  .st-key-skip_3d_intro_btn,
  div[class*="skip_3d_intro_btn"] {{
    position: fixed !important;
    right: 26px !important;
    bottom: 22px !important;
    z-index: 100020 !important;
    width: auto !important;
  }}
  .st-key-skip_3d_intro_btn button,
  div[class*="skip_3d_intro_btn"] button {{
    background: rgba(10, 18, 30, 0.58) !important;
    color: #fef3c7 !important;
    border: 1px solid rgba(251, 191, 36, 0.42) !important;
    border-radius: 999px !important;
    padding: 6px 16px !important;
    font-size: 12px !important;
    font-weight: 700 !important;
    letter-spacing: 0.6px !important;
    backdrop-filter: blur(10px) !important;
    -webkit-backdrop-filter: blur(10px) !important;
    box-shadow: 0 8px 24px rgba(0, 0, 0, 0.35) !important;
  }}
  .st-key-skip_3d_intro_btn button *,
  div[class*="skip_3d_intro_btn"] button * {{
    color: #fef3c7 !important;
  }}
  .st-key-skip_3d_intro_btn button:hover,
  div[class*="skip_3d_intro_btn"] button:hover {{
    background: rgba(217, 119, 6, 0.85) !important;
    border-color: #fde68a !important;
  }}

  #agIntroRoot {{
    position: fixed;
    inset: 0;
    width: 100vw;
    height: 100vh;
    z-index: 100000;
    overflow: hidden;
    background: radial-gradient(circle at 50% 42%, #f59e0b 0%, #c2410c 42%, #1e1b2e 82%, #070b14 100%);
    opacity: 1;
    transition: opacity 0.85s ease;
    pointer-events: none;
  }}
  #agIntroRoot.fade-out {{
    opacity: 0;
  }}
  #agIntroCanvas {{
    display: block;
    width: 100%;
    height: 100%;
  }}
  #agIntroBrand {{
    position: absolute;
    left: 50%;
    top: 22%;
    transform: translate(-50%, 10px);
    text-align: center;
    opacity: 0;
    transition: opacity 1.1s ease, transform 1.1s ease;
    pointer-events: none;
    text-shadow: 0 6px 28px rgba(0, 0, 0, 0.55);
  }}
  #agIntroBrand.visible {{
    opacity: 1;
    transform: translate(-50%, 0);
  }}
  .ag-intro-eyebrow {{
    font-family: ui-monospace, Menlo, Consolas, monospace;
    font-size: 11.5px;
    font-weight: 800;
    letter-spacing: 4.5px;
    color: #fef3c7;
    text-transform: uppercase;
  }}
  .ag-intro-logo {{
    font-family: 'Segoe UI', system-ui, -apple-system, sans-serif;
    font-size: clamp(32px, 5vw, 56px);
    font-weight: 900;
    letter-spacing: 5px;
    color: #ffffff;
    margin-top: 6px;
  }}
  .ag-intro-sub {{
    font-size: 13.5px;
    font-weight: 600;
    letter-spacing: 1.8px;
    color: #fde68a;
    margin-top: 4px;
  }}
  #agSceneTag {{
    position: absolute;
    left: 26px;
    bottom: 24px;
    padding: 6px 13px;
    border-radius: 999px;
    background: rgba(10, 18, 30, 0.45);
    border: 1px solid rgba(251, 191, 36, 0.28);
    backdrop-filter: blur(8px);
    color: #fde68a;
    font-family: ui-monospace, Menlo, Consolas, monospace;
    font-size: 10.5px;
    font-weight: 700;
    letter-spacing: 1.6px;
    opacity: 0.85;
  }}
</style>

<div id="agIntroRoot">
  <canvas id="agIntroCanvas"></canvas>
  <div id="agIntroBrand">
    <div class="ag-intro-eyebrow">INTELLIGENT AVIATION OPERATIONS &amp; RECOVERY</div>
    <div class="ag-intro-logo">AEROGUARD AI</div>
    <div class="ag-intro-sub">PREPARING UNIFIED PORTAL ACCESS</div>
  </div>
  <div id="agSceneTag">RWY 27L · SUNSET DEPARTURE</div>
</div>

<script>
(() => {{
  const THREE_URLS = {three_urls};
  const REDUCED = {reduced_js};
  const root = document.getElementById('agIntroRoot');
  const canvas = document.getElementById('agIntroCanvas');
  const brand = document.getElementById('agIntroBrand');
  const tag = document.getElementById('agSceneTag');
  if (!root || !canvas) return;

  let finished = false;
  function triggerSkipToLogin() {{
    if (finished) return;
    finished = true;
    root.classList.add('fade-out');
    setTimeout(() => {{
      const btn = Array.from(document.querySelectorAll('button')).find(
        b => b.innerText && b.innerText.includes('Skip Intro')
      );
      if (btn) btn.click();
    }}, 750);
  }}

  function loadScriptSeq(urls, idx, onReady, onFail) {{
    if (typeof window.THREE !== 'undefined') {{ onReady(); return; }}
    if (idx >= urls.length) {{ onFail(); return; }}
    const sc = document.createElement('script');
    sc.src = urls[idx];
    sc.async = true;
    sc.onload = () => {{
      if (typeof window.THREE !== 'undefined') onReady();
      else loadScriptSeq(urls, idx + 1, onReady, onFail);
    }};
    sc.onerror = () => loadScriptSeq(urls, idx + 1, onReady, onFail);
    document.head.appendChild(sc);
  }}

  function startScene() {{
    const THREE = window.THREE;
    let renderer;
    try {{
      renderer = new THREE.WebGLRenderer({{ canvas, antialias: true, powerPreference: 'high-performance' }});
    }} catch (e) {{
      brand.classList.add('visible');
      setTimeout(triggerSkipToLogin, 2200);
      return;
    }}

    const clamp = (v, a, b) => Math.max(a, Math.min(b, v));
    const lerp = (a, b, t) => a + (b - a) * t;
    const smooth = (a, b, x) => {{
      const t = clamp((x - a) / (b - a), 0, 1);
      return t * t * (3 - 2 * t);
    }};

    renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
    renderer.shadowMap.enabled = true;
    renderer.shadowMap.type = THREE.PCFSoftShadowMap;
    renderer.outputEncoding = THREE.sRGBEncoding;
    renderer.toneMapping = THREE.ACESFilmicToneMapping;
    renderer.toneMappingExposure = 1.08;
    const maxAniso = renderer.capabilities.getMaxAnisotropy();

    const scene = new THREE.Scene();
    scene.fog = new THREE.FogExp2(0x3a2521, 0.00024);
    const camera = new THREE.PerspectiveCamera(40, window.innerWidth / Math.max(1, window.innerHeight), 1, 14000);
    // Low golden sunset straight ahead along +X slightly angled to catch wing/fuselage rim highlights
    const SUN_DIR = new THREE.Vector3(0.985, 0.145, -0.095).normalize();

    // ---------- 1. Sunset Sky Dome Shader (golden-orange reference gradient) ----------
    const sky = new THREE.Mesh(
      new THREE.SphereGeometry(9500, 36, 24),
      new THREE.ShaderMaterial({{
        side: THREE.BackSide,
        depthWrite: false,
        fog: false,
        uniforms: {{ sunDir: {{ value: SUN_DIR.clone() }} }},
        vertexShader: `
          varying vec3 vDir;
          void main() {{
            vDir = normalize(position);
            gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
          }}`,
        fragmentShader: `
          varying vec3 vDir;
          uniform vec3 sunDir;
          void main() {{
            vec3 d = normalize(vDir);
            float h = clamp(d.y, -0.08, 1.0);
            vec3 horizon = vec3(1.00, 0.60, 0.14);
            vec3 midSky  = vec3(0.95, 0.44, 0.10);
            vec3 upper   = vec3(0.42, 0.22, 0.24);
            vec3 zenith  = vec3(0.10, 0.12, 0.22);

            vec3 col = mix(horizon, midSky, smoothstep(-0.02, 0.18, h));
            col = mix(col, upper, smoothstep(0.16, 0.48, h));
            col = mix(col, zenith, smoothstep(0.45, 0.92, h));

            float sunAmt = max(dot(d, sunDir), 0.0);
            col += vec3(1.0, 0.72, 0.26) * pow(sunAmt, 5.0) * 0.48;
            col += vec3(1.0, 0.92, 0.68) * pow(sunAmt, 90.0) * 1.15;
            gl_FragColor = vec4(col, 1.0);
          }}`
      }})
    );
    scene.add(sky);

    // ---------- 2. Lighting (golden sun + warm dusk skylight) ----------
    scene.add(new THREE.HemisphereLight(0xffb668, 0x1a1c28, 0.72));
    const sunLight = new THREE.DirectionalLight(0xffa94d, 2.8);
    sunLight.castShadow = true;
    sunLight.shadow.mapSize.set(2048, 2048);
    const sc = sunLight.shadow.camera;
    sc.left = -110; sc.right = 110; sc.top = 110; sc.bottom = -110; sc.near = 10; sc.far = 1100;
    sunLight.shadow.bias = -0.0004;
    scene.add(sunLight);
    scene.add(sunLight.target);

    // Subtle cool apron bounce light on underside for realistic sunset fill
    const fillLight = new THREE.DirectionalLight(0x6e85b8, 0.45);
    fillLight.position.set(-120, -40, 90);
    scene.add(fillLight);

    // ---------- Helper procedural textures ----------
    function canvasTex(w, h, draw, repeat) {{
      const c = document.createElement('canvas'); c.width = w; c.height = h;
      draw(c.getContext('2d'), w, h);
      const t = new THREE.CanvasTexture(c);
      t.anisotropy = maxAniso; t.encoding = THREE.sRGBEncoding;
      if (repeat) {{ t.wrapS = t.wrapT = THREE.RepeatWrapping; t.repeat.set(repeat[0], repeat[1]); }}
      return t;
    }}
    const glowTex = canvasTex(64, 64, (g) => {{
      const r = g.createRadialGradient(32, 32, 0, 32, 32, 32);
      r.addColorStop(0, 'rgba(255,255,255,1)');
      r.addColorStop(0.28, 'rgba(255,240,210,0.62)');
      r.addColorStop(1, 'rgba(255,200,140,0)');
      g.fillStyle = r; g.fillRect(0, 0, 64, 64);
    }});

    // ---------- 3. Sunset International Airport Ground, Runways, Taxiways & Distant Ridge ----------
    const ground = new THREE.Mesh(
      new THREE.PlaneGeometry(14000, 14000),
      new THREE.MeshStandardMaterial({{ color: 0x161922, roughness: 0.96, metalness: 0.05 }})
    );
    ground.rotation.x = -Math.PI / 2;
    ground.receiveShadow = true;
    scene.add(ground);

    const RWY_LEN = 4200, RWY_W = 44, RWY_X0 = -400;
    const rwyTex = canvasTex(4096, 128, (g, w, h) => {{
      g.fillStyle = '#20242c'; g.fillRect(0, 0, w, h);
      g.fillStyle = 'rgba(10,12,16,0.42)';
      for (let k = 0; k < 55; k++) {{
        g.fillRect(380 + Math.random() * 900, 34 + Math.random() * 14, 24 + Math.random() * 65, 2);
        g.fillRect(380 + Math.random() * 900, 80 + Math.random() * 14, 24 + Math.random() * 65, 2);
      }}
      g.fillStyle = '#e2e8f0';
      g.fillRect(0, 4, w, 3); g.fillRect(0, 121, w, 3);
      for (let x = 260; x < w - 120; x += 64) g.fillRect(x, 62, 36, 4);
      for (let k = 0; k < 8; k++) g.fillRect(28, 14 + k * 13, 120, 7);
    }});
    const runway = new THREE.Mesh(
      new THREE.PlaneGeometry(RWY_LEN, RWY_W),
      new THREE.MeshStandardMaterial({{ map: rwyTex, roughness: 0.65, metalness: 0.15 }})
    );
    runway.rotation.x = -Math.PI / 2;
    runway.position.set(RWY_X0 + RWY_LEN / 2, 0.06, 0);
    runway.receiveShadow = true;
    scene.add(runway);

    // Parallel runway & cross taxiway strips
    const taxiMat = new THREE.MeshStandardMaterial({{ color: 0x1b1f27, roughness: 0.8 }});
    [-160, 185].forEach(zPos => {{
      const tw = new THREE.Mesh(new THREE.PlaneGeometry(3800, 22), taxiMat);
      tw.rotation.x = -Math.PI / 2; tw.position.set(1600, 0.04, zPos); scene.add(tw);
    }});
    [-200, 450, 1200, 2100, 3000].forEach(xPos => {{
      const link = new THREE.Mesh(new THREE.PlaneGeometry(24, 340), taxiMat);
      link.rotation.x = -Math.PI / 2; link.position.set(xPos, 0.03, 10); scene.add(link);
    }});

    // Dense realistic airport runway + blue taxiway + amber apron lights (matching reference photo!)
    (function buildAirportLights() {{
      const pos = [], col = [];
      // Main RWY 27L edge & centerline
      for (let x = RWY_X0; x <= RWY_X0 + RWY_LEN; x += 48) {{
        [-1, 1].forEach(s => {{
          pos.push(x, 1.3, s * (RWY_W / 2 + 2.2));
          col.push(1.0, 0.88, 0.56);
        }});
        pos.push(x, 0.6, 0); col.push(0.95, 0.95, 0.9);
      }}
      // Threshold green / end red
      for (let z = -18; z <= 18; z += 3) {{
        pos.push(RWY_X0 + 4, 1.3, z); col.push(0.25, 1.0, 0.45);
        pos.push(RWY_X0 + RWY_LEN - 4, 1.3, z); col.push(1.0, 0.25, 0.25);
      }}
      // Parallel taxiways (blue edge lights) & sprawling airport ground lights
      [-172, -148, 173, 197].forEach(zPos => {{
        for (let x = -300; x <= 3400; x += 55) {{
          pos.push(x, 1.1, zPos); col.push(0.28, 0.66, 1.0);
        }}
      }});
      for (let x = -200; x <= 3200; x += 140) {{
        for (let z = -420; z <= 420; z += 95) {{
          if (Math.abs(z) < 40) continue;
          pos.push(x + (z % 47), 1.4, z);
          if ((x + z) % 3 === 0) col.push(1.0, 0.78, 0.30);
          else col.push(0.45, 0.76, 1.0);
        }}
      }}
      const g = new THREE.BufferGeometry();
      g.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3));
      g.setAttribute('color', new THREE.Float32BufferAttribute(col, 3));
      scene.add(new THREE.Points(g, new THREE.PointsMaterial({{
        size: 10.5, map: glowTex, vertexColors: true, transparent: true,
        blending: THREE.AdditiveBlending, depthWrite: false, fog: false
      }})));
    }})();

    // Terminal & distant ridge silhouettes right under the glowing sunset horizon
    const termMat = new THREE.MeshStandardMaterial({{ color: 0x161c24, emissive: 0xffb347, emissiveIntensity: 0.45, roughness: 0.6 }});
    const terminal = new THREE.Mesh(new THREE.BoxGeometry(720, 26, 60), termMat);
    terminal.position.set(850, 13, -320); scene.add(terminal);

    const ridgeMat = new THREE.MeshStandardMaterial({{ color: 0x201516, roughness: 1, flatShading: true }});
    for (let i = -8; i <= 14; i++) {{
      const h = 150 + ((Math.abs(i * 67) % 140));
      const r = 460 + ((Math.abs(i * 93) % 260));
      const hill = new THREE.Mesh(new THREE.ConeGeometry(r, h, 7), ridgeMat);
      hill.position.set(4900, h * 0.44, i * 430);
      hill.scale.set(0.7, 1.0, 1.8);
      scene.add(hill);
    }}

    // Soft sunset horizon clouds floating at climb altitude
    const cloudGrp = new THREE.Group();
    const cloudMat = new THREE.MeshBasicMaterial({{ map: glowTex, color: 0xffc785, transparent: true, opacity: 0.22, depthWrite: false }});
    for (let i = 0; i < 24; i++) {{
      const sp = new THREE.Sprite(cloudMat);
      sp.position.set(1600 + i * 240, 340 + (i % 5) * 90, -1400 + ((i * 397) % 2800));
      sp.scale.set(950, 230, 1);
      cloudGrp.add(sp);
    }}
    scene.add(cloudGrp);

    // ---------- 4. Detailed Real-Time 3D Commercial Passenger Airliner ----------
    const white = new THREE.MeshStandardMaterial({{ color: 0xf4f6f9, roughness: 0.26, metalness: 0.34 }});
    const silver = new THREE.MeshStandardMaterial({{ color: 0xbac4d0, roughness: 0.28, metalness: 0.68 }});
    const dark = new THREE.MeshStandardMaterial({{ color: 0x0f151e, roughness: 0.4, metalness: 0.4 }});
    const livery = new THREE.MeshStandardMaterial({{ color: 0x0b3b66, roughness: 0.3, metalness: 0.4 }});
    const rubber = new THREE.MeshStandardMaterial({{ color: 0x15181d, roughness: 0.9 }});
    const chrome = new THREE.MeshStandardMaterial({{ color: 0xdbe4ee, roughness: 0.18, metalness: 0.92 }});

    const prof = [[0, 6.4], [0.19, 6.1], [0.38, 5.6], [0.52, 4.9], [0.60, 3.9], [0.64, 2.8], [0.64, -2.8], [0.59, -4.1], [0.47, -5.2], [0.30, -6.1], [0.13, -6.6], [0, -6.85]];
    const radiusAt = (x) => {{
      for (let i = 0; i < prof.length - 1; i++) {{
        const a = prof[i], b = prof[i + 1];
        if (x <= a[1] && x >= b[1]) return lerp(a[0], b[0], (a[1] - x) / (a[1] - b[1]));
      }}
      return 0;
    }};
    const latheFrom = (pts, scale, phiStart, phiLen, mat) => {{
      const v = pts.slice().reverse().map(p => new THREE.Vector2(p[0] * scale, p[1]));
      const m = new THREE.Mesh(new THREE.LatheGeometry(v, 56, phiStart, phiLen), mat);
      m.rotation.z = -Math.PI / 2; m.castShadow = true; return m;
    }};
    const planform = (pts, depth) => {{
      const s = new THREE.Shape(); s.moveTo(pts[0][0], pts[0][1]);
      for (let i = 1; i < pts.length; i++) s.lineTo(pts[i][0], pts[i][1]);
      s.closePath();
      const g = new THREE.ExtrudeGeometry(s, {{ depth, bevelEnabled: false }});
      g.rotateX(Math.PI / 2); return g;
    }};
    const wheel = (r, w) => {{
      const g = new THREE.Group();
      const tire = new THREE.Mesh(new THREE.CylinderGeometry(r, r, w, 20), rubber); tire.rotation.x = Math.PI / 2; tire.castShadow = true; g.add(tire);
      const hub = new THREE.Mesh(new THREE.CylinderGeometry(r * 0.5, r * 0.5, w * 1.04, 12), chrome); hub.rotation.x = Math.PI / 2; g.add(hub);
      return g;
    }};

    const jetRoot = new THREE.Group();
    const pitchGrp = new THREE.Group();
    const body = new THREE.Group();
    body.position.set(0.8, 2.05, 0);
    jetRoot.add(pitchGrp);
    pitchGrp.add(body);
    jetRoot.scale.setScalar(2.8);

    // Widebody fuselage + belly metal sheen + navy airline livery stripe
    body.add(latheFrom(prof, 1, 0, Math.PI * 2, white));
    const stripeProf = prof.filter(p => p[1] < 4.5 && p[1] > -4.8);
    body.add(latheFrom(stripeProf, 1.005, 0.14, 0.14, livery));
    body.add(latheFrom(stripeProf, 1.005, Math.PI - 0.28, 0.14, livery));
    const cockpit = new THREE.Mesh(new THREE.BoxGeometry(0.36, 0.15, 0.66), dark);
    cockpit.position.set(5.0, 0.31, 0); cockpit.rotation.z = -0.34; body.add(cockpit);

    // Illuminated cabin windows
    {{
      const wm = new THREE.InstancedMesh(
        new THREE.BoxGeometry(0.11, 0.09, 0.03),
        new THREE.MeshStandardMaterial({{ color: 0xffe4b5, emissive: 0xffc56e, emissiveIntensity: 0.9, roughness: 0.2 }}),
        180
      );
      const d = new THREE.Object3D(); let n = 0;
      for (let x = -4.5; x < 4.3; x += 0.21) {{
        const r = radiusAt(x); if (r < 0.34) continue;
        [-1, 1].forEach(s => {{
          d.position.set(x, 0.16, s * Math.sqrt(Math.max(r * r - 0.02, 0)) * 1.003);
          d.updateMatrix(); wm.setMatrixAt(n++, d.matrix);
        }});
      }}
      wm.count = n; body.add(wm);
    }}

    // Swept main wings with natural dihedral + animated wing flex + winglets + flaps
    const wingPts = [[1.4, 0.45], [-2.2, 6.8], [-2.95, 6.8], [-2.85, 0.45]];
    const wings = [], flaps = [];
    [1, -1].forEach(s => {{
      const grp = new THREE.Group();
      grp.position.set(0, -0.26, 0);
      grp.rotation.x = -s * 0.045; // Subtle realistic static dihedral
      const w = new THREE.Mesh(planform(wingPts, 0.11), white); w.scale.z = s; w.castShadow = true; grp.add(w);
      // Winglet
      const wl = new THREE.Mesh(new THREE.BoxGeometry(0.65, 0.55, 0.06), livery);
      wl.position.set(-2.55, 0.25, s * 6.76); wl.rotation.x = s * 0.28; wl.rotation.y = s * -0.15; grp.add(wl);
      // Flap
      const fl = new THREE.Group(); fl.position.set(-2.85, -0.04, s * 1.0);
      const fm = new THREE.Mesh(planform([[0, 0], [-0.75, 0], [-0.78, 3.8], [0, 3.8]], 0.06), silver);
      fm.scale.z = s; fm.castShadow = true; fl.add(fm);
      grp.add(fl); flaps.push(fl);
      body.add(grp); wings.push({{ grp, s }});
    }});

    // Horizontal & vertical stabilizers (tail assembly prominent in rear-tracking view)
    [1, -1].forEach(s => {{
      const st = new THREE.Mesh(planform([[-5.1, 0.25], [-6.6, 3.1], [-7.2, 3.1], [-6.7, 0.25]], 0.07), white);
      st.scale.z = s; st.position.y = 0.24; st.castShadow = true; body.add(st);
    }});
    {{
      const sh = new THREE.Shape();
      sh.moveTo(-4.1, 0.35); sh.lineTo(-6.0, 3.55); sh.lineTo(-6.8, 3.55); sh.lineTo(-6.5, 0.35); sh.closePath();
      const fg = new THREE.ExtrudeGeometry(sh, {{ depth: 0.11, bevelEnabled: false }});
      fg.translate(0, 0, -0.055);
      const fin = new THREE.Mesh(fg, livery); fin.castShadow = true; body.add(fin);
    }}

    // Twin high-bypass underwing turbofans with rotating fans & subtle warm exhaust glow
    const fans = [];
    [1, -1].forEach(s => {{
      const eg = new THREE.Group(); eg.position.set(0.65, -0.82, s * 2.35);
      const nac = new THREE.Mesh(new THREE.CylinderGeometry(0.50, 0.44, 2.2, 28), white);
      nac.rotation.z = Math.PI / 2; nac.castShadow = true; eg.add(nac);
      const lip = new THREE.Mesh(new THREE.TorusGeometry(0.48, 0.055, 12, 28), chrome);
      lip.rotation.y = Math.PI / 2; lip.position.x = 1.1; eg.add(lip);
      const inlet = new THREE.Mesh(new THREE.CircleGeometry(0.45, 28), dark);
      inlet.rotation.y = Math.PI / 2; inlet.position.x = 1.07; eg.add(inlet);
      const fan = new THREE.Group(); fan.position.x = 1.04;
      for (let i = 0; i < 16; i++) {{
        const a = (i / 16) * Math.PI * 2;
        const b = new THREE.Mesh(new THREE.BoxGeometry(0.02, 0.34, 0.08), silver);
        b.rotation.x = a; b.position.set(0, Math.cos(a) * 0.22, Math.sin(a) * 0.22); fan.add(b);
      }}
      eg.add(fan); fans.push(fan);
      const cone = new THREE.Mesh(new THREE.ConeGeometry(0.24, 0.9, 18), silver);
      cone.rotation.z = Math.PI / 2; cone.position.x = -1.42; eg.add(cone);
      const exGlow = new THREE.Sprite(new THREE.SpriteMaterial({{
        map: glowTex, color: 0xff8c2b, transparent: true, opacity: 0.45, blending: THREE.AdditiveBlending, depthWrite: false
      }}));
      exGlow.scale.set(1.5, 1.5, 1); exGlow.position.x = -1.75; eg.add(exGlow);
      const pylon = new THREE.Mesh(new THREE.BoxGeometry(1.4, 0.55, 0.12), white);
      pylon.position.set(0.1, 0.55, 0); eg.add(pylon);
      body.add(eg);
    }});

    // Articulated 3-strut landing gear (kept visible during initial liftoff like photo, then retracted)
    const noseGear = new THREE.Group(); noseGear.position.set(4.5, -0.4, 0);
    {{
      const st = new THREE.Mesh(new THREE.CylinderGeometry(0.06, 0.07, 1.3, 10), chrome); st.position.y = -0.65; noseGear.add(st);
      [-0.16, 0.16].forEach(z => {{ const w = wheel(0.28, 0.17); w.position.set(0, -1.35, z); noseGear.add(w); }});
    }}
    body.add(noseGear);
    const mainGears = [];
    [1, -1].forEach(s => {{
      const g = new THREE.Group(); g.position.set(-0.85, -0.45, s * 1.45);
      const st = new THREE.Mesh(new THREE.CylinderGeometry(0.08, 0.09, 1.35, 10), chrome); st.position.y = -0.68; st.castShadow = true; g.add(st);
      [-0.45, 0.45].forEach(x => [-0.17, 0.17].forEach(z => {{ const w = wheel(0.29, 0.18); w.position.set(x, -1.35, z); g.add(w); }}));
      body.add(g); mainGears.push({{ g, s }});
    }});

    // Aircraft nav lights, strobes, anti-collision beacon, landing beam & subtle wingtip trails
    const mkLight = (color, size, x, y, z) => {{
      const sp = new THREE.Sprite(new THREE.SpriteMaterial({{
        map: glowTex, color, transparent: true, blending: THREE.AdditiveBlending, depthWrite: false, fog: false
      }}));
      sp.scale.set(size, size, 1); sp.position.set(x, y, z); body.add(sp); return sp;
    }};
    mkLight(0xff2b2b, 0.65, -2.9, -0.15, -6.82);
    mkLight(0x2aff7a, 0.65, -2.9, -0.15, 6.82);
    const strobes = [mkLight(0xffffff, 1.6, -2.95, -0.15, 6.85), mkLight(0xffffff, 1.6, -2.95, -0.15, -6.85), mkLight(0xffffff, 1.4, -6.65, 0.35, 0)];
    const beaconRed = mkLight(0xff3030, 1.1, 0.0, 0.66, 0);
    const landingLight = new THREE.SpotLight(0xfff0d0, 2.0, 320, 0.32, 0.65, 1.1);
    landingLight.position.set(5.4, -0.25, 0);
    landingLight.target.position.set(80, -7, 0);
    body.add(landingLight); body.add(landingLight.target);
    scene.add(jetRoot);

    function resize() {{
      const w = window.innerWidth, h = window.innerHeight;
      renderer.setSize(w, h, false);
      camera.aspect = w / Math.max(1, h);
      camera.updateProjectionMatrix();
    }}
    window.addEventListener('resize', resize);
    resize();

    // ---------- 5. Continuous 6-Scene Takeoff Choreography (~10.5s) ----------
    const TOTAL_MS = REDUCED ? 3400 : 10500;
    let t0 = null, camInit = false;
    // Camera tracking behind the jet:
    // offA (runway hold behind right), offB (acceleration close chase), offC (hero rear climbing view below tail matching photo!)
    const offA = new THREE.Vector3(-56, 8.5, 12);
    const offB = new THREE.Vector3(-46, 7.2, 4);
    const offC = new THREE.Vector3(-72, -11.5, 3);
    const desired = new THREE.Vector3(), look = new THREE.Vector3();

    function frame(now) {{
      if (t0 === null) t0 = now;
      const el = now - t0;
      const p = REDUCED ? 0.63 : clamp(el / TOTAL_MS, 0, 1);
      const ts = el / 1000;

      const thrust = smooth(0.02, 0.18, p);
      const liftoff = smooth(0.42, 0.50, p);
      const climb = smooth(0.44, 1.0, p);
      // Gear stays down through early liftoff (Scene 4 photo perspective!) then retracts cleanly in Scene 5
      const gearAmt = smooth(0.68, 0.80, p);
      const flapAmt = 1 - smooth(0.76, 0.90, p);
      const pitchDeg = smooth(0.36, 0.56, p) * 16.0 - smooth(0.80, 1.0, p) * 2.5;

      // Forward distance & graceful exponential climb
      const x = 1950 * p * p;
      const y = p > 0.44 ? 390 * Math.pow(climb, 1.34) : 0;
      const zSway = Math.sin(ts * 0.9) * 1.1 * climb;
      jetRoot.position.set(x, y, zSway);
      pitchGrp.rotation.z = (pitchDeg * Math.PI) / 180;
      pitchGrp.rotation.x = Math.sin(ts * 1.1) * 0.022 * climb;

      const flex = smooth(0.38, 0.56, p) * 0.055;
      wings.forEach(w => {{ w.grp.rotation.x = -w.s * (0.045 + flex); }});
      flaps.forEach(f => {{ f.rotation.z = flapAmt * 0.45; }});
      noseGear.rotation.z = gearAmt * 1.45;
      noseGear.visible = gearAmt < 0.97;
      mainGears.forEach(m => {{ m.g.rotation.x = m.s * gearAmt * 1.4; m.g.visible = gearAmt < 0.97; }});
      landingLight.visible = gearAmt < 0.95;
      fans.forEach(f => {{ f.rotation.x += 0.14 + thrust * 0.95; }});

      const ph = ts % 1.15;
      const strobeOn = (ph < 0.07) || (ph > 0.15 && ph < 0.22);
      strobes.forEach(s => {{ s.visible = strobeOn; }});
      beaconRed.visible = Math.sin(ts * 6.5) > 0.25;

      sunLight.position.copy(jetRoot.position).addScaledVector(SUN_DIR, 480);
      sunLight.target.position.copy(jetRoot.position);

      // Cinematic rear tracking camera choreography
      const camOff = new THREE.Vector3()
        .lerpVectors(offA, offB, smooth(0.0, 0.42, p))
        .lerp(offC, smooth(0.44, 0.78, p));
      desired.copy(jetRoot.position).add(camOff);
      const rollShake = REDUCED ? 0 : Math.sin(ts * 48) * (1 - liftoff) * smooth(0.14, 0.42, p) * 0.18;
      desired.y += rollShake;
      if (!camInit) {{ camera.position.copy(desired); camInit = true; }}
      else {{ camera.position.lerp(desired, 0.18); }}

      // Keep aircraft framed cleanly above the shrinking sunset runway
      look.copy(jetRoot.position).add(new THREE.Vector3(18, -3.5 * climb, 0));
      camera.lookAt(look);
      sky.position.copy(camera.position);

      // Scene phase caption & Scene 6 branding reveal
      if (p < 0.16) tag.textContent = 'SCENE 1 · AIRPORT AT SUNSET · RWY 27L';
      else if (p < 0.36) tag.textContent = 'SCENE 2 · TAKEOFF ACCELERATION';
      else if (p < 0.50) tag.textContent = 'SCENE 3 · ROTATION (VR)';
      else if (p < 0.72) tag.textContent = 'SCENE 4 · LIFTOFF & POSITIVE CLIMB';
      else if (p < 0.88) tag.textContent = 'SCENE 5 · CINEMATIC SUNSET CLIMB';
      else {{
        tag.textContent = 'SCENE 6 · ENTERING AEROGUARD AI';
        brand.classList.add('visible');
      }}

      renderer.render(scene, camera);

      if (REDUCED) {{
        brand.classList.add('visible');
        setTimeout(triggerSkipToLogin, 2600);
        return;
      }}
      if (p < 1) {{
        requestAnimationFrame(frame);
      }} else {{
        setTimeout(triggerSkipToLogin, 450);
      }}
    }}
    requestAnimationFrame(frame);
  }}

  loadScriptSeq(
    THREE_URLS,
    0,
    startScene,
    () => {{
      brand.classList.add('visible');
      setTimeout(triggerSkipToLogin, 2000);
    }}
  );
}})();
</script>
"""
    st.html(intro_html, unsafe_allow_javascript=True)
