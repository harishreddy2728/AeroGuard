"""Browser W3C WebAuthn (Windows Hello Face Lock & Fingerprint Biometrics) bridge."""

from __future__ import annotations

import json
from typing import Any

import streamlit as st


def render_webauthn_bridge(
    *,
    key_prefix: str,
    ceremony: dict[str, Any] | None,
    device_label: str = "Windows Hello / Face Lock",
) -> dict[str, Any] | None:
    """Render hidden Streamlit bridge widgets and run WebAuthn ceremony when triggered.

    Returns the parsed WebAuthn payload dict once submitted by the browser, or None.
    """
    payload_key = f"{key_prefix}_bio_payload"
    submit_key = f"{key_prefix}_bio_submit"

    # Hide the bridge input & submit button off-screen without removing them from React's DOM.
    st.markdown(
        f"""
        <style>
          .st-key-{payload_key}, .st-key-{submit_key},
          div[class*="{payload_key}"], div[class*="{submit_key}"] {{
            position: fixed !important;
            left: -9999px !important;
            top: -9999px !important;
            width: 1px !important;
            height: 1px !important;
            opacity: 0 !important;
            pointer-events: none !important;
            overflow: hidden !important;
          }}
        </style>
        """,
        unsafe_allow_html=True,
    )

    raw_json = st.text_input("webauthn_payload", key=payload_key, label_visibility="collapsed")
    clicked = st.button("SUBMIT_WEBAUTHN", key=submit_key)

    if clicked and raw_json:
        try:
            parsed = json.loads(raw_json)
            if isinstance(parsed, dict):
                return parsed
        except ValueError:
            st.error("Malformed biometric response payload received from browser.")
            return None

    if not ceremony:
        return None

    cfg = json.dumps(
        {
            "payloadKey": payload_key,
            "submitKey": submit_key,
            "purpose": ceremony["purpose"],
            "challenge": ceremony["challenge"],
            "username": ceremony.get("username") or "",
            "allowCredentials": ceremony.get("allow_credentials") or [],
            "deviceLabel": device_label,
        }
    )

    bridge_html = f"""
<div id="agBioStatus_{key_prefix}" style="font-family:ui-monospace,monospace;font-size:11px;color:#7dd3fc;padding:4px 2px;">
  🪪 Initializing Windows Hello / Biometric prompt...
</div>
<script>
(() => {{
  const cfg = {cfg};
  const statusEl = document.getElementById('agBioStatus_{key_prefix}');
  if (!statusEl) return;

  window.__agBioDone = window.__agBioDone || {{}};
  if (window.__agBioDone[cfg.challenge]) return;
  window.__agBioDone[cfg.challenge] = true;

  const b64uToBuf = (str) => {{
    const pad = '='.repeat((4 - (str.length % 4)) % 4);
    const b64 = (str + pad).replace(/-/g, '+').replace(/_/g, '/');
    const bin = atob(b64);
    const out = new Uint8Array(bin.length);
    for (let i = 0; i < bin.length; i++) out[i] = bin.charCodeAt(i);
    return out.buffer;
  }};

  const bufToB64u = (buf) => {{
    const bytes = new Uint8Array(buf);
    let bin = '';
    for (let i = 0; i < bytes.length; i++) bin += String.fromCharCode(bytes[i]);
    return btoa(bin).replace(/\\+/g, '-').replace(/\\//g, '_').replace(/=+$/, '');
  }};

  const submitPayload = (obj) => {{
    const inp = document.querySelector(`.st-key-${{cfg.payloadKey}} input, div[class*="${{cfg.payloadKey}}"] input`);
    const btn = document.querySelector(`.st-key-${{cfg.submitKey}} button, div[class*="${{cfg.submitKey}}"] button`);
    if (!inp || !btn) {{
      statusEl.textContent = 'Biometric bridge controls unavailable in DOM.';
      return;
    }}
    const setter = Object.getOwnPropertyDescriptor(window.HTMLInputElement.prototype, 'value').set;
    setter.call(inp, JSON.stringify(obj));
    inp.dispatchEvent(new Event('input', {{ bubbles: true }}));
    inp.dispatchEvent(new Event('change', {{ bubbles: true }}));
    setTimeout(() => btn.click(), 120);
  }};

  async function run() {{
    if (!window.PublicKeyCredential || !navigator.credentials) {{
      statusEl.style.color = '#fca5a5';
      statusEl.textContent = 'WebAuthn Biometric API is not supported in this browser. Use Chrome/Edge on localhost/HTTPS.';
      return;
    }}
    const rpId = window.location.hostname || 'localhost';
    try {{
      if (cfg.purpose === 'register') {{
        const enc = new TextEncoder();
        const cred = await navigator.credentials.create({{
          publicKey: {{
            challenge: b64uToBuf(cfg.challenge),
            rp: {{ id: rpId, name: 'AeroGuard AI' }},
            user: {{
              id: enc.encode(cfg.username || 'user'),
              name: cfg.username || 'user',
              displayName: cfg.username || 'AeroGuard User'
            }},
            pubKeyCredParams: [
              {{ type: 'public-key', alg: -7 }},
              {{ type: 'public-key', alg: -257 }}
            ],
            authenticatorSelection: {{
              authenticatorAttachment: 'platform',
              userVerification: 'required',
              residentKey: 'preferred'
            }},
            timeout: 60000
          }}
        }});
        if (!cred || !cred.response) throw new Error('Enrollment cancelled.');
        const spki = cred.response.getPublicKey ? cred.response.getPublicKey() : null;
        if (!spki) throw new Error('Browser did not expose SPKI public key. Update Edge/Chrome.');
        const alg = cred.response.getPublicKeyAlgorithm ? cred.response.getPublicKeyAlgorithm() : -7;
        statusEl.style.color = '#6ee7b7';
        statusEl.textContent = '✅ Biometric verified! Saving passkey...';
        submitPayload({{
          credential_id: cred.id,
          public_key_spki_b64: bufToB64u(spki),
          client_data_json_b64: bufToB64u(cred.response.clientDataJSON),
          authenticator_data_b64: bufToB64u(cred.response.getAuthenticatorData()),
          alg: alg,
          device_label: cfg.deviceLabel
        }});
      }} else {{
        const allowList = (cfg.allowCredentials || []).map(c => ({{
          type: 'public-key',
          id: b64uToBuf(c.id),
          transports: c.transports || ['internal', 'hybrid']
        }}));
        const assertion = await navigator.credentials.get({{
          publicKey: {{
            challenge: b64uToBuf(cfg.challenge),
            rpId: rpId,
            allowCredentials: allowList,
            userVerification: 'required',
            timeout: 60000
          }}
        }});
        if (!assertion || !assertion.response) throw new Error('Biometric unlock cancelled.');
        statusEl.style.color = '#6ee7b7';
        statusEl.textContent = '✅ Face / Biometric matched! Verifying signature...';
        submitPayload({{
          credential_id: assertion.id,
          client_data_json_b64: bufToB64u(assertion.response.clientDataJSON),
          authenticator_data_b64: bufToB64u(assertion.response.authenticatorData),
          signature_b64: bufToB64u(assertion.response.signature)
        }});
      }}
    }} catch (err) {{
      statusEl.style.color = '#fca5a5';
      statusEl.textContent = `Biometric prompt failed: ${{err && err.message ? err.message : err}}`;
    }}
  }}

  run();
}})();
</script>
"""
    st.html(bridge_html, unsafe_allow_javascript=True)
    return None
