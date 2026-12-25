"""16-stage Real Aviation Cinema Journey & unified portal login experience."""

from __future__ import annotations

import base64
import html as html_lib
import json
from pathlib import Path
from typing import Any

import streamlit as st
from streamlit import runtime

from auth.auth_manager import AuthManager
from ui.animations import render_takeoff_animation
from ui.logo import build_aeroguard_logo_html

PROJECT_ROOT = Path(__file__).resolve().parent.parent
MANIFEST_PATH = PROJECT_ROOT / "assets" / "cinematic" / "manifest.json"
STATIC_CINEMATIC_DIR = PROJECT_ROOT / "static" / "cinematic"
ASSETS_CINEMATIC_DIR = PROJECT_ROOT / "assets" / "cinematic"


def _resolve_media(rel_path: str) -> tuple[str, str]:
    """Return (filesystem_path, static_web_url) preferring static/cinematic."""
    rel = str(rel_path or "").strip().lstrip("/\\")
    if not rel:
        return "", ""
    static_candidate = STATIC_CINEMATIC_DIR / rel
    if static_candidate.is_file():
        return str(static_candidate), f"/app/static/cinematic/{rel.replace('\\', '/')}"
    asset_candidate = ASSETS_CINEMATIC_DIR / rel
    if asset_candidate.is_file():
        return str(asset_candidate), ""
    return "", ""


def _encode_file_data_uri(file_path: str, mime: str) -> str:
    data = Path(file_path).read_bytes()
    b64 = base64.b64encode(data).decode("ascii")
    return f"data:{mime};base64,{b64}"


def _register_runtime_media(file_path: str, mimetype: str, coord: str) -> str:
    """Register local media with Streamlit's live MediaFileManager so it serves at /media/<id>."""
    if not file_path:
        return ""
    try:
        if runtime.exists():
            rt = runtime.get_instance()
            return str(rt.media_file_mgr.add(file_path, mimetype, coord) or "")
    except Exception:
        return ""
    return ""


def load_cinematic_manifest() -> list[dict[str, Any]]:
    """Load the 16-stage airport journey metadata and resolve real video & poster assets."""
    if not MANIFEST_PATH.is_file():
        return []
    try:
        raw = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
        stages = raw.get("stages") or []
    except (OSError, ValueError):
        return []

    enriched: list[dict[str, Any]] = []
    for item in stages:
        if not isinstance(item, dict):
            continue
        vid_path, vid_url = _resolve_media(str(item.get("video") or ""))
        poster_path, poster_url = _resolve_media(str(item.get("poster") or ""))
        enriched.append(
            {
                **item,
                "phase": str(item.get("phase") or "OPERATIONS"),
                "has_video": bool(vid_path),
                "video_path": vid_path,
                "video_url": vid_url,
                "poster_path": poster_path,
                "poster_url": poster_url,
            }
        )
    return enriched


def render_cinematic_stage_viewer(
    stages: list[dict[str, Any]],
    *,
    stage_index: int = 0,
    sound_enabled: bool = False,
    reduced_motion: bool = False,
    short_welcome: bool = False,
    auto_advance: bool = True,
    height: int = 450,
    key_prefix: str = "login",
) -> None:
    """Render 16:9 real-world aviation cinema player in main DOM with /media/ streaming & poster fallback."""
    if not stages:
        st.info(
            "No stage manifest found. Configure `assets/cinematic/manifest.json` and add licensed MP4/WebM files in `static/cinematic/`."
        )
        return

    idx = max(0, min(stage_index, len(stages) - 1))
    current = stages[idx]

    has_any_video = any(s.get("has_video") for s in stages)
    if not has_any_video:
        poster_html = ""
        if current.get("poster_path"):
            p_ext = Path(current["poster_path"]).suffix.lower().lstrip(".") or "jpeg"
            poster_uri = _encode_file_data_uri(current["poster_path"], f"image/{p_ext}")
            poster_html = (
                f'<img src="{poster_uri}" alt="Aviation stage poster" '
                'style="position:absolute;inset:0;width:100%;height:100%;object-fit:cover;opacity:.42;" />'
            )

        safe_title = html_lib.escape(str(current.get("title") or "Airport Journey"))
        safe_sub = html_lib.escape(str(current.get("subtitle") or ""))
        st.markdown(
            f"""
            <div style="position:relative;width:100%;aspect-ratio:16/9;border-radius:16px;overflow:hidden;
                        background:#0b1f38;border:1px solid rgba(56,189,248,.35);display:flex;
                        align-items:center;justify-content:center;padding:24px;text-align:center;color:#e2e8f0;">
                {poster_html}
                <div style="position:relative;z-index:2;max-width:520px;background:rgba(6,17,29,.78);
                            padding:18px 22px;border-radius:14px;backdrop-filter:blur(10px);
                            border:1px solid rgba(125,211,252,.35);">
                    <div style="font-family:ui-monospace,monospace;font-size:11px;color:#38bdf8;font-weight:800;">
                        STAGE {int(current.get('id', idx + 1))} / 16 · REAL FOOTAGE NOT LOADED
                    </div>
                    <div style="font-size:20px;font-weight:800;margin-top:6px;">{safe_title}</div>
                    <div style="font-size:13px;color:#cbd5e1;margin-top:4px;">{safe_sub}</div>
                    <div style="font-size:12px;color:#94a3b8;margin-top:10px;">
                        Place licensed <code>.mp4</code> or <code>.webm</code> clips in <code>static/cinematic/</code> and
                        reference them in <code>assets/cinematic/manifest.json</code>.
                    </div>
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )
        return

    if short_welcome:
        short_ids = {10, 11, 12, 14, 15, 16}
        playlist = [s for s in stages if s.get("id") in short_ids and s.get("has_video")]
        start_pos = 0
    else:
        playlist = [s for s in stages if s.get("has_video")]
        start_pos = next((k for k, s in enumerate(playlist) if s.get("id") == current.get("id")), 0)

    # Register unique media files dynamically with Streamlit's MediaFileManager (/media/<hash>)
    # AND preserve /app/static/cinematic/... fallback URLs so playback works immediately without server restarts.
    registered_vid_urls: dict[str, str] = {}
    registered_poster_urls: dict[str, str] = {}
    for s in playlist:
        vp = str(s.get("video_path") or "")
        if vp and vp not in registered_vid_urls:
            mime = "video/webm" if vp.lower().endswith(".webm") else "video/mp4"
            registered_vid_urls[vp] = _register_runtime_media(vp, mime, f"ag_{key_prefix}_v_{Path(vp).stem}")
        pp = str(s.get("poster_path") or "")
        if pp and pp not in registered_poster_urls:
            registered_poster_urls[pp] = _register_runtime_media(pp, "image/jpeg", f"ag_{key_prefix}_p_{Path(pp).stem}")

    # Inline data-URI for the initial stage poster (~35 KB JPEG) guarantees immediate non-black visual frame.
    initial_poster_data = ""
    if current.get("poster_path"):
        try:
            initial_poster_data = _encode_file_data_uri(current["poster_path"], "image/jpeg")
        except OSError:
            initial_poster_data = ""

    js_stages = []
    for s in playlist:
        vp = str(s.get("video_path") or "")
        pp = str(s.get("poster_path") or "")
        urls = [u for u in (registered_vid_urls.get(vp, ""), str(s.get("video_url") or "")) if u]
        p_urls = [u for u in (registered_poster_urls.get(pp, ""), str(s.get("poster_url") or "")) if u]
        # Attach inline JPEG data-URI fallback to the starting stage cleanly
        if s.get("id") == current.get("id") and initial_poster_data:
            p_urls.append(initial_poster_data)
        js_stages.append(
            {
                "id": int(s.get("id", 1)),
                "phase": str(s.get("phase") or "OPERATIONS"),
                "title": str(s.get("title") or ""),
                "subtitle": str(s.get("subtitle") or ""),
                "videoUrls": urls,
                "posterUrls": p_urls,
                "license": str(s.get("license") or "Licensed Aviation Footage"),
            }
        )

    uid = html_lib.escape(f"{key_prefix}_{abs(hash(str(current.get('id', 0)))) % 100000}")
    payload = json.dumps(
        {
            "uid": uid,
            "stages": js_stages,
            "totalStages": len(stages),
            "startIdx": start_pos,
            "sound": bool(sound_enabled),
            "reducedMotion": bool(reduced_motion),
            "shortWelcome": bool(short_welcome),
            "autoAdvance": bool(auto_advance) and not bool(reduced_motion),
        }
    )
    init_vid = js_stages[start_pos]["videoUrls"][0] if js_stages and js_stages[start_pos]["videoUrls"] else ""
    init_poster = (
        initial_poster_data
        or (js_stages[start_pos]["posterUrls"][0] if js_stages and js_stages[start_pos]["posterUrls"] else "")
    )
    muted_attr = "" if sound_enabled else "muted"
    autoplay_attr = "" if reduced_motion else "autoplay"

    cinema_html = f"""
<style>
  .ag-cinema-shell-{uid} {{
    position: relative;
    width: 100%;
    aspect-ratio: 16 / 9;
    max-height: {max(340, int(height))}px;
    border-radius: 16px;
    overflow: hidden;
    background: #061221;
    border: 1px solid rgba(56, 189, 248, 0.38);
    box-shadow: 0 18px 44px rgba(8, 25, 48, 0.24);
    font-family: 'Segoe UI', system-ui, -apple-system, sans-serif;
  }}
  .ag-cinema-shell-{uid} video {{
    position: absolute;
    inset: 0;
    width: 100%;
    height: 100%;
    object-fit: cover;
    object-position: center center;
    opacity: 1;
    transition: opacity 0.45s ease;
    background: #061221;
  }}
  .ag-cinema-shell-{uid} video.fading {{ opacity: 0.22; }}
  .ag-cinema-shell-{uid} img.ag-poster-img {{
    display: none;
    position: absolute;
    inset: 0;
    width: 100%;
    height: 100%;
    object-fit: cover;
  }}
  .ag-cinema-shell-{uid} .ag-scrim-top {{
    position: absolute; top: 0; left: 0; right: 0; height: 76px; pointer-events: none; z-index: 2;
    background: linear-gradient(180deg, rgba(4, 12, 24, 0.72) 0%, rgba(4, 12, 24, 0) 100%);
  }}
  .ag-cinema-shell-{uid} .ag-scrim-bot {{
    position: absolute; bottom: 0; left: 0; right: 0; height: 118px; pointer-events: none; z-index: 2;
    background: linear-gradient(0deg, rgba(4, 12, 24, 0.84) 0%, rgba(4, 12, 24, 0.34) 55%, rgba(4, 12, 24, 0) 100%);
  }}
  .ag-cinema-shell-{uid} .ag-hud-top {{
    position: absolute; top: 12px; left: 14px; right: 14px; z-index: 3;
    display: flex; justify-content: space-between; align-items: center; gap: 10px;
    pointer-events: none; flex-wrap: wrap;
  }}
  .ag-cinema-shell-{uid} .ag-glass-pill {{
    display: inline-flex; align-items: center; gap: 7px;
    padding: 5px 11px; border-radius: 999px;
    background: rgba(6, 18, 34, 0.66);
    backdrop-filter: blur(10px); -webkit-backdrop-filter: blur(10px);
    border: 1px solid rgba(186, 230, 253, 0.34);
    color: #f8fafc; font-size: 10.5px; font-weight: 700;
    letter-spacing: 0.9px; font-family: ui-monospace, Menlo, Consolas, monospace;
  }}
  .ag-cinema-shell-{uid} .ag-dot-live {{
    width: 7px; height: 7px; border-radius: 50%; background: #38bdf8; box-shadow: 0 0 8px #38bdf8;
  }}
  .ag-cinema-shell-{uid} .ag-hud-bot {{
    position: absolute; bottom: 12px; left: 14px; right: 14px; z-index: 3;
    display: flex; flex-direction: column; gap: 7px;
  }}
  .ag-cinema-shell-{uid} .ag-meta-row {{
    display: flex; justify-content: space-between; align-items: flex-end; gap: 12px; flex-wrap: wrap;
  }}
  .ag-cinema-shell-{uid} .ag-title-box {{
    background: rgba(6, 18, 34, 0.58); backdrop-filter: blur(10px); -webkit-backdrop-filter: blur(10px);
    border: 1px solid rgba(186, 230, 253, 0.24); border-radius: 11px; padding: 8px 13px;
  }}
  .ag-cinema-shell-{uid} .ag-st-title {{ color: #ffffff; font-size: 16.5px; font-weight: 800; line-height: 1.2; }}
  .ag-cinema-shell-{uid} .ag-st-sub {{ color: #e2e8f0; font-size: 12px; margin-top: 2px; }}
  .ag-cinema-shell-{uid} .ag-mini-ctrls {{ display: flex; align-items: center; gap: 6px; }}
  .ag-cinema-shell-{uid} .ag-hud-btn {{
    cursor: pointer; background: rgba(6, 18, 34, 0.72); color: #ffffff !important;
    border: 1px solid rgba(186, 230, 253, 0.38); border-radius: 8px;
    padding: 5px 10px; font-size: 10.5px; font-weight: 700;
    font-family: ui-monospace, monospace; backdrop-filter: blur(8px);
  }}
  .ag-cinema-shell-{uid} .ag-hud-btn:hover {{ background: rgba(2, 132, 199, 0.78); border-color: #7dd3fc; }}
  .ag-cinema-shell-{uid} .ag-seg-bar {{ display: grid; grid-template-columns: repeat(16, 1fr); gap: 4px; width: 100%; }}
  .ag-cinema-shell-{uid} .ag-seg {{ height: 4px; border-radius: 99px; background: rgba(255, 255, 255, 0.24); transition: background 0.3s ease; }}
  .ag-cinema-shell-{uid} .ag-seg.done {{ background: rgba(56, 189, 248, 0.72); }}
  .ag-cinema-shell-{uid} .ag-seg.curr {{ background: #ffffff; box-shadow: 0 0 8px rgba(56, 189, 248, 0.9); }}
  .ag-cinema-shell-{uid} .ag-foot-row {{
    display: flex; justify-content: space-between; align-items: center;
    font-family: ui-monospace, monospace; font-size: 9.8px; color: #e2e8f0;
  }}
  .ag-cinema-shell-{uid} .ag-play-gate {{
    display: none; position: absolute; inset: 0; z-index: 4; align-items: center; justify-content: center;
    background: rgba(6, 18, 34, 0.36);
  }}
  .ag-cinema-shell-{uid} .ag-play-gate button {{
    cursor: pointer; background: rgba(2, 132, 199, 0.94); color: #ffffff !important;
    border: 1px solid #bae6fd; border-radius: 999px; padding: 10px 20px;
    font-size: 13px; font-weight: 800; letter-spacing: 0.6px;
  }}
</style>

<div class="ag-cinema-shell-{uid}" id="shell_{uid}">
  <video id="vid_{uid}" src="{html_lib.escape(init_vid)}" poster="{html_lib.escape(init_poster)}"
         {autoplay_attr} {muted_attr} playsinline preload="metadata"></video>
  <img id="poster_{uid}" class="ag-poster-img" src="{html_lib.escape(init_poster)}" alt="Aviation stage poster" />
  <div class="ag-scrim-top"></div>
  <div class="ag-scrim-bot"></div>

  <div class="ag-play-gate" id="gate_{uid}">
    <button type="button" id="mplay_{uid}">▶ PLAY AVIATION JOURNEY</button>
  </div>

  <div class="ag-hud-top">
    <div class="ag-glass-pill"><span class="ag-dot-live"></span><span id="brand_{uid}">AeroGuard AI</span></div>
    <div class="ag-glass-pill" id="sbadge_{uid}">STAGE {int(current.get('id', 1))} / {len(stages)} · {html_lib.escape(str(current.get('phase') or 'OPERATIONS'))}</div>
  </div>

  <div class="ag-hud-bot">
    <div class="ag-meta-row">
      <div class="ag-title-box">
        <div class="ag-st-title" id="stitle_{uid}">{html_lib.escape(str(current.get('title') or ''))}</div>
        <div class="ag-st-sub" id="ssub_{uid}">{html_lib.escape(str(current.get('subtitle') or ''))}</div>
      </div>
      <div class="ag-mini-ctrls">
        <button class="ag-hud-btn" id="pp_{uid}" type="button">⏸ PAUSE</button>
        <button class="ag-hud-btn" id="reel_{uid}" type="button">🔁 AUTO REEL: ON</button>
      </div>
    </div>
    <div class="ag-seg-bar" id="seg_{uid}"></div>
    <div class="ag-foot-row">
      <span id="lic_{uid}">🎥 {html_lib.escape(str(current.get('license') or 'Licensed Aviation Archive'))}</span>
      <span id="stat_{uid}">REAL FOOTAGE · HD 16:9</span>
    </div>
  </div>
</div>

<script>
(() => {{
  const cfg = {payload};
  const uid = cfg.uid;
  const list = cfg.stages || [];
  if (!list.length) return;

  const vid = document.getElementById('vid_' + uid);
  const posterImg = document.getElementById('poster_' + uid);
  const playGate = document.getElementById('gate_' + uid);
  const segBar = document.getElementById('seg_' + uid);
  const playPauseBtn = document.getElementById('pp_' + uid);
  const reelBtn = document.getElementById('reel_' + uid);
  if (!vid || !segBar) return;

  segBar.innerHTML = '';
  for (let k = 1; k <= cfg.totalStages; k++) {{
    const d = document.createElement('div');
    d.className = 'ag-seg';
    d.dataset.sid = String(k);
    segBar.appendChild(d);
  }}

  let idx = Math.max(0, Math.min(cfg.startIdx || 0, list.length - 1));
  let urlTry = 0;
  let autoReel = !!cfg.autoAdvance;
  let stageTimer = null;
  let isPaused = !!cfg.reducedMotion;

  vid.muted = !cfg.sound;
  if (cfg.shortWelcome) {{
    document.getElementById('brand_' + uid).textContent = 'WELCOME BACK · CONTINUOUS FLIGHT REEL';
  }}
  reelBtn.textContent = autoReel ? '🔁 AUTO REEL: ON' : '🔁 AUTO REEL: OFF';
  playPauseBtn.textContent = isPaused ? '▶ PLAY' : '⏸ PAUSE';

  function updateOverlay(s) {{
    document.getElementById('sbadge_' + uid).textContent = `STAGE ${{s.id}} / ${{cfg.totalStages}} · ${{s.phase}}`;
    document.getElementById('stitle_' + uid).textContent = s.title;
    document.getElementById('ssub_' + uid).textContent = s.subtitle;
    document.getElementById('lic_' + uid).textContent = `🎥 ${{s.license}}`;
    Array.from(segBar.children).forEach(el => {{
      const sid = Number(el.dataset.sid);
      el.className = 'ag-seg' + (sid < s.id ? ' done' : (sid === s.id ? ' curr' : ''));
    }});
  }}

  function clearTimer() {{
    if (stageTimer) {{ clearTimeout(stageTimer); stageTimer = null; }}
  }}

  function scheduleAdvance() {{
    clearTimer();
    if (!autoReel || isPaused || list.length <= 1) return;
    stageTimer = setTimeout(() => {{
      loadStage((idx + 1) % list.length, true);
    }}, 9500);
  }}

  function applyStageMedia(s) {{
    const vUrls = s.videoUrls || [];
    const pUrls = s.posterUrls || [];
    const vUrl = vUrls[urlTry] || '';
    const pUrl = pUrls[0] || '';
    if (pUrl) {{
      vid.poster = pUrl;
      posterImg.src = pUrl;
    }} else {{
      vid.removeAttribute('poster');
    }}
    if (!vUrl) {{
      if (pUrl) {{ posterImg.style.display = 'block'; vid.style.display = 'none'; }}
      document.getElementById('stat_' + uid).textContent = 'POSTER DISPLAYED (VIDEO UNAVAILABLE)';
      return;
    }}
    posterImg.style.display = 'none';
    vid.style.display = 'block';
    document.getElementById('stat_' + uid).textContent = 'REAL FOOTAGE · HD 16:9';
    if (vid.getAttribute('src') !== vUrl) {{
      vid.src = vUrl;
      vid.load();
    }}
  }}

  function loadStage(newIdx, fade) {{
    idx = (newIdx + list.length) % list.length;
    urlTry = 0;
    const s = list[idx];
    updateOverlay(s);
    clearTimer();

    const swap = () => {{
      applyStageMedia(s);
      vid.classList.remove('fading');
      if (isPaused) {{
        vid.pause();
        if ((s.posterUrls || []).length) posterImg.style.display = 'block';
        return;
      }}
      const p = vid.play();
      if (p && typeof p.then === 'function') {{
        p.then(() => {{
          playGate.style.display = 'none';
          scheduleAdvance();
        }}).catch(() => {{
          if (!vid.muted) {{
            vid.muted = true;
            vid.play().then(() => {{
              playGate.style.display = 'none';
              scheduleAdvance();
            }}).catch(() => {{ playGate.style.display = 'flex'; }});
          }} else {{
            playGate.style.display = 'flex';
          }}
        }});
      }} else {{
        scheduleAdvance();
      }}
    }};

    if (fade) {{
      vid.classList.add('fading');
      setTimeout(swap, 260);
    }} else {{
      swap();
    }}
  }}

  vid.addEventListener('ended', () => {{
    if (autoReel && !isPaused && list.length > 1) {{
      loadStage((idx + 1) % list.length, true);
    }} else if (!isPaused) {{
      vid.currentTime = 0;
      vid.play().catch(() => {{}});
    }}
  }});

  vid.addEventListener('error', () => {{
    const s = list[idx];
    const vUrls = (s && s.videoUrls) || [];
    if (urlTry + 1 < vUrls.length) {{
      urlTry += 1;
      applyStageMedia(s);
      if (!isPaused) vid.play().catch(() => {{}});
      return;
    }}
    const pUrls = (s && s.posterUrls) || [];
    if (pUrls.length) {{
      posterImg.src = pUrls[pUrls.length - 1];
      posterImg.style.display = 'block';
      vid.style.display = 'none';
    }}
    document.getElementById('stat_' + uid).textContent = 'POSTER FALLBACK ACTIVE (VIDEO STREAM UNAVAILABLE)';
  }});

  document.addEventListener('visibilitychange', () => {{
    if (document.hidden) {{
      vid.pause();
      clearTimer();
    }} else if (!isPaused) {{
      vid.play().catch(() => {{}});
      scheduleAdvance();
    }}
  }});

  document.getElementById('mplay_' + uid).addEventListener('click', () => {{
    isPaused = false;
    playGate.style.display = 'none';
    playPauseBtn.textContent = '⏸ PAUSE';
    posterImg.style.display = 'none';
    vid.style.display = 'block';
    vid.play().catch(() => {{}});
    scheduleAdvance();
  }});

  playPauseBtn.addEventListener('click', () => {{
    isPaused = !isPaused;
    playPauseBtn.textContent = isPaused ? '▶ PLAY' : '⏸ PAUSE';
    if (isPaused) {{
      vid.pause();
      clearTimer();
    }} else {{
      posterImg.style.display = 'none';
      vid.style.display = 'block';
      vid.play().catch(() => {{}});
      scheduleAdvance();
    }}
  }});

  reelBtn.addEventListener('click', () => {{
    autoReel = !autoReel;
    reelBtn.textContent = autoReel ? '🔁 AUTO REEL: ON' : '🔁 AUTO REEL: OFF';
    if (autoReel && !isPaused) {{
      scheduleAdvance();
    }} else {{
      clearTimer();
    }}
  }});

  loadStage(idx, false);
}})();
</script>
"""
    st.html(cinema_html, unsafe_allow_javascript=True)


def render_real_flight_gallery(key_prefix: str = "realclip") -> None:
    """Shared real-aviation WebM showcase widget usable inside authenticated portals."""
    stages = load_cinematic_manifest()
    featured_indices = [10, 9, 11, 12, 13, 14, 0, 5]
    options = [i for i in featured_indices if i < len(stages)]
    if not options:
        st.info("No local aviation clips configured in `assets/cinematic/manifest.json`.")
        return

    chosen_idx = st.selectbox(
        "Select Real Aviation Footage",
        options,
        format_func=lambda idx: f"Stage {stages[idx]['id']}/16 · {stages[idx]['title']} — {stages[idx]['subtitle']}",
        key=f"{key_prefix}_clip_select",
    )
    render_cinematic_stage_viewer(
        stages,
        stage_index=int(chosen_idx),
        sound_enabled=False,
        auto_advance=False,
        height=430,
        key_prefix=key_prefix,
    )


def _render_ambient_login_backdrop(stages: list[dict[str, Any]], *, reduced_motion: bool = False) -> None:
    """Render full-viewport automatic sunset-graded real aviation backdrop with zero player chrome."""
    ordered_ids = [11, 16, 12, 13, 14, 15, 10, 6, 1]
    by_id = {int(s.get("id", 0)): s for s in stages}
    playlist = [by_id[sid] for sid in ordered_ids if sid in by_id and by_id[sid].get("has_video")]
    if not playlist:
        playlist = [s for s in stages if s.get("has_video")]

    js_clips = []
    init_vid = ""
    init_poster = ""
    for s in playlist:
        vp = str(s.get("video_path") or "")
        pp = str(s.get("poster_path") or "")
        mime = "video/webm" if vp.lower().endswith(".webm") else "video/mp4"
        v_media = _register_runtime_media(vp, mime, f"ag_bg_v_{Path(vp).stem}")
        p_media = _register_runtime_media(pp, "image/jpeg", f"ag_bg_p_{Path(pp).stem}")
        v_urls = [u for u in (v_media, str(s.get("video_url") or "")) if u]
        p_urls = [u for u in (p_media, str(s.get("poster_url") or "")) if u]
        if not init_poster and pp:
            try:
                init_poster = _encode_file_data_uri(pp, "image/jpeg")
                p_urls.append(init_poster)
            except OSError:
                pass
        if not init_vid and v_urls:
            init_vid = v_urls[0]
        js_clips.append(
            {
                "phase": str(s.get("phase") or "FLIGHT"),
                "title": str(s.get("title") or ""),
                "videoUrls": v_urls,
                "posterUrls": p_urls,
            }
        )

    payload = json.dumps({"clips": js_clips, "reducedMotion": bool(reduced_motion)})
    auto_attr = "" if reduced_motion else "autoplay"

    backdrop_html = f"""
<style>
  html, body, .stApp {{
    background: #070f1d !important;
  }}
  [data-testid="stAppViewContainer"],
  [data-testid="stMain"],
  [data-testid="stAppViewContainer"] > .main,
  .block-container,
  [data-testid="stMainBlockContainer"],
  [data-testid="stVerticalBlock"] {{
    background: transparent !important;
    position: static !important;
    z-index: auto !important;
  }}
  .block-container,
  [data-testid="stMainBlockContainer"] {{
    padding-top: 2.0rem !important;
    max-width: 1440px !important;
  }}
  header[data-testid="stHeader"],
  [data-testid="stToolbar"] {{
    display: none !important;
  }}
  [data-testid="stHorizontalBlock"] {{
    position: relative !important;
    z-index: 10 !important;
    align-items: flex-start !important;
  }}
  .ag-login-bg {{
    position: fixed;
    inset: 0;
    width: 100vw;
    height: 100vh;
    z-index: 1;
    pointer-events: none;
    overflow: hidden;
    background: linear-gradient(180deg, #b45309 0%, #7c2d12 42%, #091322 100%);
  }}
  .ag-login-bg video,
  .ag-login-bg img.ag-bg-poster {{
    position: absolute;
    inset: 0;
    width: 100%;
    height: 100%;
    object-fit: cover;
    object-position: center center;
    filter: contrast(1.06) saturate(1.18) brightness(1.0);
    transition: opacity 0.9s ease;
  }}
  .ag-login-bg video.fading {{ opacity: 0.15; }}
  .ag-login-bg img.ag-bg-poster {{ display: none; }}
  .ag-login-sunset-wash {{
    position: absolute;
    inset: 0;
    background:
      linear-gradient(95deg, rgba(6, 15, 29, 0.56) 0%, rgba(6, 15, 29, 0.18) 36%, rgba(6, 15, 29, 0.0) 68%),
      linear-gradient(180deg, rgba(6, 15, 29, 0.16) 0%, rgba(6, 15, 29, 0.0) 45%, rgba(6, 15, 29, 0.36) 100%);
  }}
  .ag-login-brand-col {{
    padding: 8px 12px 12px 4px;
    max-width: 480px;
    color: #ffffff;
    text-shadow: 0 3px 20px rgba(0, 0, 0, 0.72);
  }}
  .ag-login-h1 {{
    font-size: 21px; font-weight: 800; line-height: 1.24;
    letter-spacing: -0.01em; color: #f8fafc !important; margin-top: 8px;
  }}
  .ag-login-lead {{
    font-size: 13.5px; line-height: 1.45; color: #e2e8f0;
    margin-top: 8px; max-width: 400px;
  }}
  .ag-login-scene-note {{
    display: inline-flex; align-items: center; gap: 7px; margin-top: 14px;
    padding: 4px 10px; border-radius: 999px;
    background: rgba(6, 17, 31, 0.52);
    border: 1px solid rgba(186, 230, 253, 0.28);
    backdrop-filter: blur(8px);
    color: #e0f2fe; font-family: ui-monospace, monospace; font-size: 10px;
  }}
  /* Advanced Animated Avionics Glass Login Card floating cleanly over live sunset sky */
  @keyframes agCardEnter {{
    0% {{ opacity: 0; transform: translateY(18px) scale(0.98); }}
    100% {{ opacity: 1; transform: translateY(0) scale(1); }}
  }}
  @keyframes agCardBorderGlow {{
    0%, 100% {{
      border-color: rgba(56, 189, 248, 0.38);
      box-shadow: 0 26px 68px rgba(2, 10, 24, 0.62), 0 0 26px rgba(56, 189, 248, 0.14);
    }}
    50% {{
      border-color: rgba(251, 191, 36, 0.45);
      box-shadow: 0 28px 74px rgba(2, 10, 24, 0.68), 0 0 34px rgba(251, 191, 36, 0.18);
    }}
  }}
  @keyframes agScanSweep {{
    0% {{ transform: translateX(-140%) skewX(-18deg); opacity: 0; }}
    20% {{ opacity: 0.75; }}
    80% {{ opacity: 0.75; }}
    100% {{ transform: translateX(240%) skewX(-18deg); opacity: 0; }}
  }}
  @keyframes agBtnShine {{
    0% {{ transform: translateX(-150%) skewX(-22deg); }}
    45%, 100% {{ transform: translateX(260%) skewX(-22deg); }}
  }}
  @keyframes agPulseLed {{
    0%, 100% {{ opacity: 0.55; transform: scale(0.9); box-shadow: 0 0 6px #34d399; }}
    50% {{ opacity: 1; transform: scale(1.2); box-shadow: 0 0 14px #34d399; }}
  }}

  [data-testid="stHorizontalBlock"] > [data-testid="stColumn"]:last-of-type > div {{
    position: relative;
    overflow: hidden;
    max-width: 365px;
    margin-left: auto;
    background: linear-gradient(150deg, rgba(7, 20, 38, 0.68) 0%, rgba(12, 31, 56, 0.60) 100%);
    backdrop-filter: blur(18px) saturate(150%);
    -webkit-backdrop-filter: blur(18px) saturate(150%);
    border: 1px solid rgba(56, 189, 248, 0.42);
    border-radius: 18px;
    padding: 14px 16px 12px;
    animation: agCardEnter 0.65s cubic-bezier(0.22, 1, 0.36, 1) forwards,
               agCardBorderGlow 5.5s ease-in-out infinite;
    transition: transform 0.25s ease;
  }}
  [data-testid="stHorizontalBlock"] > [data-testid="stColumn"]:last-of-type [data-testid="stVerticalBlock"] {{
    gap: 0.45rem !important;
  }}
  /* Prevent nested st.columns (Face Lock | Biometric buttons) from inheriting outer glass card */
  [data-testid="stHorizontalBlock"] [data-testid="stHorizontalBlock"] > [data-testid="stColumn"] > div {{
    background: transparent !important;
    border: none !important;
    border-radius: 0 !important;
    padding: 0 !important;
    box-shadow: none !important;
    backdrop-filter: none !important;
    -webkit-backdrop-filter: none !important;
    animation: none !important;
    max-width: none !important;
    margin: 0 !important;
    overflow: visible !important;
  }}
  [data-testid="stHorizontalBlock"] [data-testid="stHorizontalBlock"] > [data-testid="stColumn"] > div::before {{
    display: none !important;
  }}
  [data-testid="stHorizontalBlock"] > [data-testid="stColumn"]:last-of-type > div::before {{
    content: "";
    position: absolute;
    top: 0; left: 0; width: 45%; height: 100%;
    background: linear-gradient(90deg, transparent, rgba(125, 211, 252, 0.08), transparent);
    pointer-events: none;
    animation: agScanSweep 6.2s ease-in-out infinite;
  }}
  .ag-auth-header {{
    display: flex;
    justify-content: space-between;
    align-items: center;
    padding-bottom: 10px;
    margin-bottom: 6px;
    border-bottom: 1px solid rgba(125, 211, 252, 0.18);
  }}
  .ag-auth-tag {{
    display: inline-flex;
    align-items: center;
    gap: 8px;
    font-family: ui-monospace, Menlo, Consolas, monospace;
    font-size: 10.5px;
    font-weight: 800;
    letter-spacing: 1.5px;
    color: #7dd3fc;
  }}
  .ag-auth-led {{
    width: 7px; height: 7px; border-radius: 50%; background: #34d399;
    display: inline-block;
    animation: agPulseLed 2s ease-in-out infinite;
  }}
  .ag-auth-badge {{
    font-family: ui-monospace, monospace;
    font-size: 9.5px;
    font-weight: 700;
    color: #fde68a;
    background: rgba(245, 158, 11, 0.14);
    border: 1px solid rgba(251, 191, 36, 0.35);
    padding: 2px 8px;
    border-radius: 999px;
  }}
  [data-testid="stHorizontalBlock"] > [data-testid="stColumn"]:last-of-type [data-testid="stForm"] {{
    background: transparent !important;
    border: none !important;
    padding: 0 !important;
  }}
  [data-testid="stHorizontalBlock"] > [data-testid="stColumn"]:last-of-type p,
  [data-testid="stHorizontalBlock"] > [data-testid="stColumn"]:last-of-type label,
  [data-testid="stHorizontalBlock"] > [data-testid="stColumn"]:last-of-type span {{
    color: #e2e8f0 !important;
  }}
  [data-testid="stHorizontalBlock"] > [data-testid="stColumn"]:last-of-type [data-testid="stWidgetLabel"] p {{
    font-size: 11.5px !important;
    font-weight: 700 !important;
    letter-spacing: 0.7px !important;
    text-transform: uppercase !important;
    color: #bae6fd !important;
  }}
  [data-testid="stHorizontalBlock"] > [data-testid="stColumn"]:last-of-type input {{
    background: rgba(5, 14, 28, 0.72) !important;
    color: #ffffff !important;
    border: 1px solid rgba(125, 211, 252, 0.30) !important;
    border-radius: 10px !important;
    transition: border-color 0.22s ease, box-shadow 0.22s ease, background 0.22s ease !important;
  }}
  [data-testid="stHorizontalBlock"] > [data-testid="stColumn"]:last-of-type input::placeholder {{
    color: #94a3b8 !important;
  }}
  [data-testid="stHorizontalBlock"] > [data-testid="stColumn"]:last-of-type div[data-baseweb="input"]:focus-within {{
    border-color: #38bdf8 !important;
    box-shadow: 0 0 0 2px rgba(56, 189, 248, 0.35), 0 0 18px rgba(56, 189, 248, 0.22) !important;
  }}
  [data-testid="stHorizontalBlock"] > [data-testid="stColumn"]:last-of-type div[data-baseweb="input"] {{
    background: rgba(5, 14, 28, 0.72) !important;
    border-color: rgba(125, 211, 252, 0.28) !important;
    border-radius: 10px !important;
  }}
  [data-testid="stHorizontalBlock"] > [data-testid="stColumn"]:last-of-type div[data-baseweb="input"] svg {{
    fill: #cbd5e1 !important;
    color: #cbd5e1 !important;
  }}
  [data-testid="stHorizontalBlock"] > [data-testid="stColumn"]:last-of-type [data-baseweb="tab-list"] {{
    border-bottom: 1px solid rgba(125, 211, 252, 0.16) !important;
  }}
  [data-testid="stHorizontalBlock"] > [data-testid="stColumn"]:last-of-type [data-baseweb="tab"] p {{
    color: #94a3b8 !important;
    transition: color 0.2s ease !important;
  }}
  [data-testid="stHorizontalBlock"] > [data-testid="stColumn"]:last-of-type [data-baseweb="tab"][aria-selected="true"] span,
  [data-testid="stHorizontalBlock"] > [data-testid="stColumn"]:last-of-type [data-baseweb="tab"][aria-selected="true"] p {{
    color: #38bdf8 !important;
  }}
  [data-testid="stHorizontalBlock"] > [data-testid="stColumn"]:last-of-type [data-baseweb="tab-highlight"] {{
    background: linear-gradient(90deg, #38bdf8, #fbbf24) !important;
  }}
  [data-testid="stHorizontalBlock"] > [data-testid="stColumn"]:last-of-type code {{
    background: rgba(56, 189, 248, 0.16) !important;
    color: #7dd3fc !important;
    border: 1px solid rgba(56, 189, 248, 0.30) !important;
    padding: 1px 6px;
    border-radius: 6px;
  }}
  [data-testid="stHorizontalBlock"] > [data-testid="stColumn"]:last-of-type .stFormSubmitButton button {{
    position: relative !important;
    overflow: hidden !important;
    background: linear-gradient(125deg, #0284c7 0%, #0ea5e9 52%, #06b6d4 100%) !important;
    border: 1px solid rgba(186, 230, 253, 0.52) !important;
    border-radius: 11px !important;
    box-shadow: 0 8px 24px rgba(14, 165, 233, 0.36) !important;
    transition: transform 0.22s ease, box-shadow 0.22s ease !important;
  }}
  [data-testid="stHorizontalBlock"] > [data-testid="stColumn"]:last-of-type .stFormSubmitButton button::after {{
    content: "";
    position: absolute;
    top: 0; left: 0; width: 35%; height: 100%;
    background: linear-gradient(90deg, transparent, rgba(255, 255, 255, 0.34), transparent);
    animation: agBtnShine 4.2s ease-in-out infinite;
    pointer-events: none;
  }}
  [data-testid="stHorizontalBlock"] > [data-testid="stColumn"]:last-of-type .stFormSubmitButton button:hover {{
    transform: translateY(-2px) !important;
    box-shadow: 0 14px 32px rgba(56, 189, 248, 0.50) !important;
  }}
  [data-testid="stHorizontalBlock"] > [data-testid="stColumn"]:last-of-type [data-testid="stExpander"] {{
    background: rgba(8, 28, 52, 0.52) !important;
    border: 1px solid rgba(56, 189, 248, 0.28) !important;
    border-radius: 10px !important;
    margin-top: 4px !important;
  }}
  [data-testid="stHorizontalBlock"] > [data-testid="stColumn"]:last-of-type [data-testid="stExpander"] summary,
  [data-testid="stHorizontalBlock"] > [data-testid="stColumn"]:last-of-type [data-testid="stExpander"] summary p,
  [data-testid="stHorizontalBlock"] > [data-testid="stColumn"]:last-of-type [data-testid="stExpander"] summary svg {{
    color: #bae6fd !important;
    fill: #bae6fd !important;
  }}
  [data-testid="stHorizontalBlock"] > [data-testid="stColumn"]:last-of-type button[data-testid="stBaseButton-secondary"] {{
    background: rgba(8, 28, 52, 0.72) !important;
    border: 1px solid rgba(56, 189, 248, 0.42) !important;
    color: #e0f2fe !important;
    border-radius: 10px !important;
    transition: transform 0.2s ease, border-color 0.2s ease, background 0.2s ease !important;
  }}
  [data-testid="stHorizontalBlock"] > [data-testid="stColumn"]:last-of-type button[data-testid="stBaseButton-secondary"]:hover {{
    background: rgba(14, 116, 144, 0.55) !important;
    border-color: #38bdf8 !important;
    transform: translateY(-1px) !important;
  }}
  [data-testid="stHorizontalBlock"] > [data-testid="stColumn"]:last-of-type button[data-testid="stBaseButton-secondary"] * {{
    color: #e0f2fe !important;
  }}
  [data-testid="stHorizontalBlock"] > [data-testid="stColumn"]:last-of-type button[data-testid="stBaseButton-primary"] *,
  [data-testid="stHorizontalBlock"] > [data-testid="stColumn"]:last-of-type .stFormSubmitButton button *,
  [data-testid="stHorizontalBlock"] > [data-testid="stColumn"]:last-of-type .stFormSubmitButton button p {{
    color: #ffffff !important;
  }}
</style>

<div class="ag-login-bg" id="agLoginBg">
  <video id="agBgVid" src="{html_lib.escape(init_vid)}" poster="{html_lib.escape(init_poster)}"
         {auto_attr} muted playsinline preload="metadata"></video>
  <img id="agBgPoster" class="ag-bg-poster" src="{html_lib.escape(init_poster)}" alt="Sunset airport takeoff backdrop" />
  <div class="ag-login-sunset-wash"></div>
</div>

<script>
(() => {{
  const cfg = {payload};
  const clips = cfg.clips || [];
  const vid = document.getElementById('agBgVid');
  const posterImg = document.getElementById('agBgPoster');
  if (!vid || !clips.length) return;

  let idx = 0;
  let tryIdx = 0;
  let timer = null;

  function updateNote(c) {{
    const el = document.getElementById('agSceneWhisper');
    if (el && c) el.textContent = `✈ ${{c.phase}} · ${{c.title}}`;
  }}

  function setSrc(c) {{
    const vUrls = c.videoUrls || [];
    const pUrls = c.posterUrls || [];
    const vu = vUrls[tryIdx] || '';
    const pu = pUrls[0] || '';
    if (pu) {{ vid.poster = pu; posterImg.src = pu; }}
    if (!vu || cfg.reducedMotion) {{
      if (pu) {{ posterImg.style.display = 'block'; vid.style.display = 'none'; }}
      return;
    }}
    posterImg.style.display = 'none';
    vid.style.display = 'block';
    if (vid.getAttribute('src') !== vu) {{
      vid.src = vu;
      vid.load();
    }}
    vid.muted = true;
    vid.defaultMuted = true;
    vid.playsInline = true;
    vid.autoplay = true;
    vid.play().catch(() => {{
      if (pu) {{ posterImg.style.display = 'block'; vid.style.display = 'none'; }}
    }});
  }}

  function nextClip(fade) {{
    if (timer) {{ clearTimeout(timer); timer = null; }}
    idx = (idx + 1) % clips.length;
    tryIdx = 0;
    const c = clips[idx];
    updateNote(c);
    if (fade) {{
      vid.classList.add('fading');
      setTimeout(() => {{ setSrc(c); vid.classList.remove('fading'); }}, 350);
    }} else {{
      setSrc(c);
    }}
    if (!cfg.reducedMotion && clips.length > 1) {{
      timer = setTimeout(() => nextClip(true), 11000);
    }}
  }}

  vid.addEventListener('ended', () => {{
    if (!cfg.reducedMotion && clips.length > 1) nextClip(true);
    else {{ vid.currentTime = 0; vid.play().catch(() => {{}}); }}
  }});

  vid.addEventListener('error', () => {{
    const c = clips[idx];
    const vUrls = (c && c.videoUrls) || [];
    if (tryIdx + 1 < vUrls.length) {{
      tryIdx += 1;
      setSrc(c);
      return;
    }}
    const pUrls = (c && c.posterUrls) || [];
    if (pUrls.length) {{
      posterImg.src = pUrls[pUrls.length - 1];
      posterImg.style.display = 'block';
      vid.style.display = 'none';
    }}
  }});

  document.addEventListener('visibilitychange', () => {{
    if (document.hidden) vid.pause();
    else if (!cfg.reducedMotion) vid.play().catch(() => {{}});
  }});

  updateNote(clips[0]);
  setSrc(clips[0]);
  if (!cfg.reducedMotion && clips.length > 1) {{
    timer = setTimeout(() => nextClip(true), 11000);
  }}
}})();
</script>
"""
    st.html(backdrop_html, unsafe_allow_javascript=True)


def _complete_user_login_session(auth: AuthManager, res: dict[str, Any], *, skip_after: bool) -> None:
    """Populate authenticated Streamlit session state after password or biometric verification."""
    user = res["user"]
    prefs = auth.get_ui_preferences(user["username"])
    st.session_state.auth_user = user
    st.session_state.authenticated = True
    st.session_state.ui_prefs = prefs
    st.session_state.page = "Dashboard"
    if skip_after or prefs["cinematic_mode"] == "skip":
        st.session_state.post_login_cinematic = False
    elif res.get("is_first_login") or prefs["cinematic_mode"] == "always":
        st.session_state.post_login_cinematic = True
        st.session_state.post_login_short = False
    else:
        st.session_state.post_login_cinematic = True
        st.session_state.post_login_short = True


def render_login_and_cinematic_experience(auth: AuthManager) -> None:
    """Render seamless automatic sunset aviation backdrop behind the floating frosted-glass Login card."""
    stages = load_cinematic_manifest()
    auth.ensure_bootstrap_accounts()

    reduced = bool(st.session_state.get("reduced_motion", False))
    _render_ambient_login_backdrop(stages, reduced_motion=reduced)

    col_brand, col_auth = st.columns([2.15, 1.0])

    with col_brand:
        logo_html = build_aeroguard_logo_html(variant="hero", theme="dark", reduced_motion=reduced)
        brand_html = f"""
<div class="ag-login-brand-col">
{logo_html}
<div class="ag-login-h1">Flight Cancelled or Delayed? Recover &amp; Rebook Fast.</div>
<div class="ag-login-lead">Compare alternative flights, check your airline refund and rebooking rights, and choose the best route for your trip with full approval control.</div>
<div class="ag-login-scene-note"><span id="agSceneWhisper">✈ TAKEOFF · Runway Departure Sequence</span></div>
</div>
"""
        st.markdown(brand_html, unsafe_allow_html=True)

    with col_auth:
        st.markdown(
            """
            <div class="ag-auth-header">
                <div class="ag-auth-tag"><span class="ag-auth-led"></span> FLIGHT DECK AUTHENTICATION</div>
                <span class="ag-auth-badge">RBAC SECURED</span>
            </div>
            """,
            unsafe_allow_html=True,
        )
        with st.form("unified_login_form"):
            username = st.text_input("Username", placeholder="Enter username")
            password = st.text_input("Password", type="password")
            skip_after = st.checkbox("Skip post-login transition video", value=False)
            submitted = st.form_submit_button("AUTHENTICATE & ENTER PORTAL →", use_container_width=True)

        if submitted:
            res = auth.authenticate(username, password)
            if res.get("authenticated"):
                _complete_user_login_session(auth, res, skip_after=skip_after)
                st.rerun()
            else:
                st.error(res.get("error", "Authentication failed."))

        with st.expander("New here? Sign Up", expanded=False):
            with st.form("passenger_register_form"):
                reg_name = st.text_input("Full Name")
                reg_email = st.text_input("Email Address")
                reg_user = st.text_input("Choose Username *")
                reg_pass = st.text_input("Choose Password *", type="password")
                reg_btn = st.form_submit_button("SIGN UP", use_container_width=True)

            if reg_btn:
                try:
                    auth.register_passenger(
                        reg_user,
                        reg_pass,
                        full_name=reg_name,
                        email=reg_email,
                    )
                    st.success("Account created! Enter your credentials above to sign in.")
                except ValueError as err:
                    st.error(str(err))


def render_post_login_transition(auth: AuthManager, user: dict[str, Any], prefs: dict[str, Any]) -> None:
    """Show smart post-authentication real aviation cinema transition with Replay/Skip controls."""
    stages = load_cinematic_manifest()
    short_mode = bool(st.session_state.get("post_login_short", False))
    title = "Welcome Back — Terminal Sync" if short_mode else "Completing Airport Journey — Entering Portal"

    st.markdown(
        f"""
        <div class="ag-hero">
            <div class="ag-eyebrow">AUTHENTICATED · {user['portal'].upper()}</div>
            <div class="ag-hero-title">{title}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    render_cinematic_stage_viewer(
        stages,
        stage_index=10 if len(stages) > 10 else 0,
        sound_enabled=bool(prefs.get("sound_enabled", False)),
        reduced_motion=bool(prefs.get("reduced_motion", False)),
        short_welcome=short_mode,
        auto_advance=True,
        height=460,
        key_prefix="postlogin",
    )

    b1, b2, b3 = st.columns([1.4, 1.4, 2.2])
    if b1.button(f"ENTER {user['portal'].upper()} →", type="primary", use_container_width=True):
        st.session_state.post_login_cinematic = False
        st.rerun()
    if b2.button("Skip & Remember Preference", use_container_width=True):
        updated = auth.save_ui_preferences(user["username"], {"cinematic_mode": "skip"})
        st.session_state.ui_prefs = updated
        st.session_state.post_login_cinematic = False
        st.rerun()
    if b3.button("Replay Full 16-Stage Sequence", use_container_width=True):
        st.session_state.post_login_short = False
        st.rerun()
