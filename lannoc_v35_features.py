"""
LAN NOC v3.5.0 — Tailscale / Headscale / NetBird Live VPN Mesh,
OIDC / SSO Discovery & PKCE Helper, and Speedtest / Fiber / Audit Digest.
Zero external runtime dependencies (Python 3.12 stdlib only).
"""
from __future__ import annotations

import base64
import hashlib
import json
import secrets
import ssl
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Any


def _ssl_ctx(verify: bool = True) -> ssl.SSLContext:
    if verify:
        return ssl.create_default_context()
    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE
    return ctx


def _http_json(
    url: str,
    *,
    method: str = "GET",
    headers: dict[str, str] | None = None,
    body: bytes | None = None,
    timeout: float = 10.0,
    verify_ssl: bool = True,
) -> dict[str, Any]:
    req = urllib.request.Request(url, data=body, method=method, headers=headers or {})
    ctx = _ssl_ctx(verify_ssl) if url.startswith("https://") else None
    try:
        with urllib.request.urlopen(req, timeout=timeout, context=ctx) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
            return json.loads(raw) if raw.strip() else {}
    except urllib.error.HTTPError as e:
        detail = e.read().decode("utf-8", errors="replace")[:240]
        raise RuntimeError(f"HTTP {e.code}: {detail}") from e


# ── 1. OIDC / SSO (Authentik / Authelia / Keycloak / Microsoft Entra ID) ────

_OIDC_STATES: dict[str, dict[str, Any]] = {}


def get_oidc_public_config(saved: dict[str, Any]) -> dict[str, Any]:
    o = (saved or {}).get("oidc") or {}
    return {
        "enabled": bool(o.get("enabled", False)),
        "providerPreset": str(o.get("providerPreset") or "custom"),
        "issuerUrl": str(o.get("issuerUrl") or ""),
        "clientId": str(o.get("clientId") or ""),
        "hasSecret": bool(o.get("clientSecret")),
        "scopes": str(o.get("scopes") or ""),
        "allowedDomain": str(o.get("allowedDomain") or ""),
        "adminEmails": str(o.get("adminEmails") or ""),
        "engineerEmails": str(o.get("engineerEmails") or ""),
        "adminGroup": str(o.get("adminGroup") or ""),
        "engineerGroup": str(o.get("engineerGroup") or ""),
        "operatorGroup": str(o.get("operatorGroup") or ""),
    }


def save_oidc_config(saved: dict[str, Any], body: dict[str, Any]) -> dict[str, Any]:
    o = dict((saved or {}).get("oidc") or {})
    for k in (
        "providerPreset", "issuerUrl", "clientId", "scopes",
        "allowedDomain", "adminEmails", "engineerEmails",
        "adminGroup", "engineerGroup", "operatorGroup",
    ):
        if k in body:
            o[k] = str(body.get(k) or "").strip()
    if "enabled" in body:
        o["enabled"] = bool(body.get("enabled"))
    if body.get("clientSecret"):
        o["clientSecret"] = str(body.get("clientSecret")).strip()
    saved["oidc"] = o
    return get_oidc_public_config(saved)


def build_oidc_authorize_url(saved: dict[str, Any], redirect_uri: str, step_up_user: str = "", step_up_group: str = "", step_up_ticket: str = "") -> str:
    """Sign-in URL. With step_up_user it is a re-authentication for a sensitive action: the provider must
    ask for the credentials again (prompt=login, max_age=0), and the callback only accepts the same user."""
    o = (saved or {}).get("oidc") or {}
    if not o.get("enabled"):
        raise ValueError("OIDC / SSO is disabled")
    issuer = str(o.get("issuerUrl") or "").rstrip("/")
    cid = str(o.get("clientId") or "").strip()
    if not issuer or not cid:
        raise ValueError("OIDC Issuer URL and Client ID are required")

    disc = _http_json(f"{issuer}/.well-known/openid-configuration", verify_ssl=False)
    auth_ep = disc.get("authorization_endpoint")
    token_ep = disc.get("token_endpoint")
    userinfo_ep = disc.get("userinfo_endpoint")
    if not auth_ep or not token_ep:
        raise RuntimeError("OIDC discovery document missing authorization_endpoint or token_endpoint")

    state = secrets.token_urlsafe(24)
    verifier = secrets.token_urlsafe(48)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode("ascii")).digest()).rstrip(b"=").decode("ascii")
    _OIDC_STATES[state] = {
        "verifier": verifier,
        "redirectUri": redirect_uri,
        "tokenEndpoint": token_ep,
        "userinfoEndpoint": userinfo_ep,
        "createdAt": time.time(),
    }
    if step_up_user:
        _OIDC_STATES[state]["stepUpUser"] = step_up_user
        _OIDC_STATES[state]["stepUpGroup"] = step_up_group or "ugrp_admins"
        _OIDC_STATES[state]["stepUpTicket"] = step_up_ticket
    # Prune stale states > 15m
    now = time.time()
    for k in [k for k, v in _OIDC_STATES.items() if now - v["createdAt"] > 900]:
        _OIDC_STATES.pop(k, None)

    params = {
        "response_type": "code",
        "client_id": cid,
        "redirect_uri": redirect_uri,
        "scope": str(o.get("scopes") or ("openid profile email" if "accounts.google.com" in issuer else "openid profile email groups")),
        "state": state,
        "code_challenge": challenge,
        "code_challenge_method": "S256",
    }
    if step_up_user:
        params["prompt"] = "login"
        params["max_age"] = "0"
        params["login_hint"] = step_up_user
    allowed_dom = str(o.get("allowedDomain") or "").strip().lstrip("@").lower()
    if allowed_dom and "accounts.google.com" in issuer:
        params["hd"] = allowed_dom
    qs = urllib.parse.urlencode(params)
    return f"{auth_ep}{'&' if '?' in auth_ep else '?'}{qs}"


def complete_oidc_callback(saved: dict[str, Any], code: str, state: str) -> dict[str, Any]:
    st = _OIDC_STATES.pop(state, None)
    if not st:
        raise ValueError("Invalid or expired OIDC state")
    o = (saved or {}).get("oidc") or {}
    form = {
        "grant_type": "authorization_code",
        "client_id": str(o.get("clientId") or ""),
        "code": code,
        "redirect_uri": st["redirectUri"],
        "code_verifier": st["verifier"],
    }
    if o.get("clientSecret"):
        form["client_secret"] = str(o["clientSecret"])

    tok_res = _http_json(
        st["tokenEndpoint"],
        method="POST",
        headers={"Content-Type": "application/x-www-form-urlencoded", "Accept": "application/json"},
        body=urllib.parse.urlencode(form).encode("utf-8"),
        verify_ssl=False,
    )
    claims: dict[str, Any] = {}
    id_tok = str(tok_res.get("id_token") or "")
    if id_tok.count(".") >= 2:
        try:
            b64 = id_tok.split(".")[1]
            b64 += "=" * (-len(b64) % 4)
            claims = json.loads(base64.urlsafe_b64decode(b64).decode("utf-8"))
        except Exception:
            claims = {}

    access_tok = str(tok_res.get("access_token") or "")
    if access_tok and st.get("userinfoEndpoint"):
        try:
            ui = _http_json(
                st["userinfoEndpoint"],
                headers={"Authorization": f"Bearer {access_tok}", "Accept": "application/json"},
                verify_ssl=False,
            )
            claims.update(ui)
        except Exception:
            pass

    username = str(
        claims.get("preferred_username")
        or claims.get("email")
        or claims.get("sub")
        or ""
    ).strip()
    if not username:
        raise RuntimeError("OIDC provider did not return preferred_username or email")
    email = str(claims.get("email") or "").strip().lower()
    allowed_dom = str(o.get("allowedDomain") or "").strip().lstrip("@").lower()
    if allowed_dom:
        hd = str(claims.get("hd") or "").strip().lower()
        email_dom = email.split("@", 1)[1] if "@" in email else ""
        if hd != allowed_dom and email_dom != allowed_dom:
            raise ValueError(f"Email domain is not allowed (required: @{allowed_dom})")

    display_name = str(claims.get("name") or username).strip()
    raw_groups = claims.get("groups") or claims.get("roles") or []
    if isinstance(raw_groups, str):
        raw_groups = [raw_groups]
    idp_groups = {str(g).strip() for g in raw_groups}
    admin_emails = {e.strip().lower() for e in str(o.get("adminEmails") or "").split(",") if e.strip()}
    eng_emails = {e.strip().lower() for e in str(o.get("engineerEmails") or "").split(",") if e.strip()}

    mapped_group = "Viewers"
    if (email and email in admin_emails) or str(o.get("adminGroup") or "Administrators") in idp_groups:
        mapped_group = "Administrators"
    elif (email and email in eng_emails) or str(o.get("engineerGroup") or "Network Engineers") in idp_groups:
        mapped_group = "Network Engineers"
    elif str(o.get("operatorGroup") or "Operators") in idp_groups:
        mapped_group = "Operators"

    out = {"username": username, "displayName": display_name, "groupName": mapped_group}
    if st.get("stepUpUser"):
        out["stepUpUser"] = st["stepUpUser"]
        out["stepUpGroup"] = st.get("stepUpGroup") or "ugrp_admins"
        out["stepUpTicket"] = st.get("stepUpTicket") or ""
        out["stepUpStartedAt"] = st["createdAt"]
        try:
            out["authTime"] = float(claims.get("auth_time")) if claims.get("auth_time") is not None else None
        except (TypeError, ValueError):
            out["authTime"] = None
    return out


# ── 2. Tailscale / Headscale / NetBird Live VPN Mesh ────────────────────────

def get_vpn_mesh_public_config(saved: dict[str, Any]) -> dict[str, Any]:
    v = (saved or {}).get("vpnMesh") or {}
    return {
        "enabled": bool(v.get("enabled", False)),
        "provider": str(v.get("provider") or "tailscale"),  # tailscale | headscale | netbird
        "baseUrl": str(v.get("baseUrl") or ""),
        "tailnet": str(v.get("tailnet") or "-"),
        "hasToken": bool(v.get("apiToken")),
    }


def save_vpn_mesh_config(saved: dict[str, Any], body: dict[str, Any]) -> dict[str, Any]:
    v = dict((saved or {}).get("vpnMesh") or {})
    if "enabled" in body:
        v["enabled"] = bool(body.get("enabled"))
    if "provider" in body:
        p = str(body.get("provider") or "tailscale").strip().lower()
        v["provider"] = p if p in ("tailscale", "headscale", "netbird") else "tailscale"
    if "baseUrl" in body:
        v["baseUrl"] = str(body.get("baseUrl") or "").strip().rstrip("/")
    if "tailnet" in body:
        v["tailnet"] = str(body.get("tailnet") or "-").strip() or "-"
    if body.get("apiToken"):
        v["apiToken"] = str(body.get("apiToken")).strip()
    saved["vpnMesh"] = v
    return get_vpn_mesh_public_config(saved)


def fetch_vpn_mesh_peers(saved: dict[str, Any]) -> dict[str, Any]:
    v = (saved or {}).get("vpnMesh") or {}
    if not v.get("enabled"):
        return {"enabled": False, "configured": False}
    tok = str(v.get("apiToken") or "").strip()
    prov = str(v.get("provider") or "tailscale").lower()
    if not tok:
        return {"enabled": True, "configured": False, "error": "VPN Mesh API token is required"}

    peers: list[dict[str, Any]] = []
    if prov == "tailscale":
        tn = urllib.parse.quote(str(v.get("tailnet") or "-"))
        data = _http_json(
            f"https://api.tailscale.com/api/v2/tailnet/{tn}/devices",
            headers={"Authorization": f"Bearer {tok}", "Accept": "application/json"},
        )
        for d in (data.get("devices") or []):
            ips = d.get("addresses") or []
            last_seen = str(d.get("lastSeen") or "")
            peers.append({
                "id": str(d.get("id") or ""),
                "name": str(d.get("hostname") or d.get("name") or ""),
                "ip": str(ips[0]) if ips else "",
                "os": str(d.get("os") or ""),
                "online": bool(d.get("connectedToControl", False)),
                "exitNode": bool(d.get("isExitNode") or d.get("advertisedRoutes")),
                "expires": str(d.get("expires") or "")[:10],
                "lastSeen": last_seen[:19],
            })
    elif prov == "headscale":
        base = str(v.get("baseUrl") or "").rstrip("/")
        if not base:
            raise ValueError("Headscale Base URL is required")
        data = _http_json(
            f"{base}/api/v1/node",
            headers={"Authorization": f"Bearer {tok}", "Accept": "application/json"},
            verify_ssl=False,
        )
        for d in (data.get("nodes") or data.get("machines") or []):
            ips = d.get("ipAddresses") or []
            peers.append({
                "id": str(d.get("id") or ""),
                "name": str(d.get("givenName") or d.get("name") or ""),
                "ip": str(ips[0]) if ips else "",
                "os": "",
                "online": bool(d.get("online", False)),
                "exitNode": False,
                "expires": str(d.get("expiry") or "")[:10],
                "lastSeen": str(d.get("lastSeen") or "")[:19],
            })
    elif prov == "netbird":
        base = (str(v.get("baseUrl") or "").rstrip("/")) or "https://api.netbird.io"
        req = urllib.request.Request(
            f"{base}/api/peers",
            headers={"Authorization": f"Token {tok}", "Accept": "application/json"},
        )
        with urllib.request.urlopen(req, timeout=10.0, context=_ssl_ctx(False)) as resp:
            arr = json.loads(resp.read().decode("utf-8", errors="replace"))
        if isinstance(arr, list):
            for d in arr:
                peers.append({
                    "id": str(d.get("id") or ""),
                    "name": str(d.get("name") or d.get("hostname") or ""),
                    "ip": str(d.get("ip") or ""),
                    "os": str(d.get("os") or ""),
                    "online": bool(d.get("connected", False)),
                    "exitNode": False,
                    "expires": "",
                    "lastSeen": str(d.get("last_seen") or "")[:19],
                })

    return {
        "ok": True,
        "enabled": True,
        "configured": True,
        "provider": prov,
        "peers": peers[:80],
        "onlineCount": sum(1 for p in peers if p["online"]),
        "total": len(peers),
        "fetchedAt": int(time.time()),
    }


# ── 3. Digest Preview (Speedtest + Fiber ONT Optical + Audit Log) ───────────

def build_v35_digest_summary(saved: dict[str, Any], topo: dict[str, Any]) -> dict[str, Any]:
    meta = (topo or {}).get("meta") or {}
    speed_hist = meta.get("speedtestHistory") or []
    latest_speed = speed_hist[-1] if isinstance(speed_hist, list) and speed_hist else None

    fiber_summary = None
    if (saved.get("fiberOnt") or {}).get("enabled"):
        try:
            from fiber_ont_client import fetch_fiber_overview
            fiber_summary = fetch_fiber_overview(saved)
        except Exception:
            fiber_summary = None

    audit_rows = []
    if (saved.get("businessMode") or {}).get("enabled"):
        try:
            from business_mode import list_sessions_and_audit
            audit_rows = (list_sessions_and_audit(saved).get("audit") or [])[:10]
        except Exception:
            audit_rows = []

    return {
        "ok": True,
        "latestSpeedtest": latest_speed,
        "speedtestCount": len(speed_hist) if isinstance(speed_hist, list) else 0,
        "fiberOnt": fiber_summary,
        "recentAudit": audit_rows,
        "generatedAt": int(time.time()),
    }
