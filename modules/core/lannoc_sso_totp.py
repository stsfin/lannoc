"""Z9 Control Center: single sign-on (/api/v35/oidc/*) and 2FA codes of Business Mode accounts (/api/v37/totp/*).

Also the end of an SSO step-up: the callback files the result under the ticket that lannoc_rmm_step_up_routes handed out.
"""
from __future__ import annotations

import base64
import calendar
import concurrent.futures
import csv
import datetime
import hashlib
import hmac
import html
import http.client
import io
import ipaddress
import json
import pathlib
import platform
import re
import secrets
import socket
import ssl
import struct
import subprocess
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any
from business_mode import SignInError, get_session_user, login_or_provision_oidc_user
from lannoc_cloud_hybrid import _ssl_ctx



def _http_json(
    url: str,
    *,
    method: str = "GET",
    headers: dict[str, str] | None = None,
    body: bytes | None = None,
    timeout: float = 10.0,
    verify_ssl: bool = True,
) -> dict[str, Any]:
    import sys as _sys
    _fac = _sys.modules.get("lannoc_ops_features")
    _override = getattr(_fac, "_http_json", None) if _fac is not None else None
    if _override is not None and _override is not _http_json:
        return _override(url, method=method, headers=headers, body=body, timeout=timeout, verify_ssl=verify_ssl)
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
        "verifySsl": o.get("verifySsl") is not False,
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
    if "verifySsl" in body:
        o["verifySsl"] = body["verifySsl"] is not False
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

    disc = _http_json(f"{issuer}/.well-known/openid-configuration", verify_ssl=o.get("verifySsl") is not False)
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


def complete_oidc_callback(saved: dict[str, Any], code: str, state: str, same_browser: bool = True) -> dict[str, Any]:
    """same_browser: whether this browser started the sign-in. A step-up has its own ticket and user check instead."""
    st = _OIDC_STATES.pop(state, None)
    if not st or not (same_browser or st.get("stepUpUser")):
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
        verify_ssl=o.get("verifySsl") is not False,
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
                verify_ssl=o.get("verifySsl") is not False,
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




# ============================================================================
# Z9 Control Center v3.7.0 — Zero-Dependency TOTP 2FA (RFC 6238) &
#   Docker / Proxmox VE Quick-Actions (Start / Stop / Restart).
#   Pure Python 3.12 stdlib only.
# ============================================================================


# ── 1. Zero-Dependency RFC 6238 TOTP 2FA ────────────────────────────────────

def generate_totp_secret(num_bytes: int = 20) -> str:
    return base64.b32encode(secrets.token_bytes(num_bytes)).decode("ascii").rstrip("=")


def _totp_at(secret: str, counter: int, digits: int = 6) -> str:
    norm = secret.strip().replace(" ", "").upper()
    norm += "=" * (-len(norm) % 8)
    key = base64.b32decode(norm, casefold=True)
    msg = struct.pack(">Q", counter)
    digest = hmac.new(key, msg, hashlib.sha1).digest()
    offset = digest[-1] & 0x0F
    code_int = struct.unpack(">I", digest[offset:offset + 4])[0] & 0x7FFFFFFF
    return str(code_int % (10 ** digits)).zfill(digits)


def verify_totp(secret: str, code: str, window: int = 1, period: int = 30) -> bool:
    clean = "".join(ch for ch in str(code or "") if ch.isdigit())
    if len(clean) != 6 or not secret:
        return False
    now_step = int(time.time() // period)
    for delta in range(-window, window + 1):
        try:
            if hmac.compare_digest(_totp_at(secret, now_step + delta), clean):
                return True
        except Exception:
            return False
    return False


def build_otpauth_uri(username: str, secret: str, issuer: str = "Z9 Control Center") -> str:
    label = urllib.parse.quote(f"{issuer}:{username}")
    q_iss = urllib.parse.quote(issuer)
    return f"otpauth://totp/{label}?secret={secret}&issuer={q_iss}&algorithm=SHA1&digits=6&period=30"


def _totp_store(saved: dict[str, Any]) -> dict[str, dict[str, Any]]:
    bm = saved.setdefault("businessMode", {})
    if not isinstance(bm, dict):
        bm = {}
        saved["businessMode"] = bm
    st = bm.setdefault("totpUsers", {})
    if not isinstance(st, dict):
        st = {}
        bm["totpUsers"] = st
    return st


def get_user_totp_status(saved: dict[str, Any], username: str) -> dict[str, Any]:
    u = str(username or "").strip().lower()
    rec = _totp_store(saved).get(u) or {}
    return {"username": username, "enabled": bool(rec.get("enabled", False)), "hasPending": bool(rec.get("pendingSecret"))}


def is_user_totp_enabled(saved: dict[str, Any], username: str) -> bool:
    u = str(username or "").strip().lower()
    rec = ((saved or {}).get("businessMode") or {}).get("totpUsers", {}).get(u) or {}
    return bool(rec.get("enabled") and rec.get("secret"))


def verify_user_totp_login(saved: dict[str, Any], username: str, code: str) -> bool:
    u = str(username or "").strip().lower()
    rec = ((saved or {}).get("businessMode") or {}).get("totpUsers", {}).get(u) or {}
    if not rec.get("enabled") or not rec.get("secret"):
        return True
    return verify_totp(str(rec["secret"]), code)


class LoginCodeError(SignInError):
    """The password was right, but the 2FA code is missing or wrong."""


def check_login_code(saved: dict[str, Any], username: str, code: str) -> None:
    """username as the database has it, not as typed: a database may take different spellings for the same name."""
    if is_user_totp_enabled(saved, username) and not (code and verify_user_totp_login(saved, username, code)):
        raise LoginCodeError(*(("Wrong 2FA code.", "signInErrCodeWrong") if code else ("Enter your 2FA code.", "signInErrCodeNeeded")))


def setup_user_totp(saved: dict[str, Any], username: str) -> dict[str, Any]:
    u = str(username or "").strip().lower()
    if not u:
        raise ValueError("Username is required for TOTP setup")
    secret = generate_totp_secret()
    store = _totp_store(saved)
    rec = dict(store.get(u) or {})
    rec["pendingSecret"] = secret
    store[u] = rec
    uri = build_otpauth_uri(username, secret)
    return {"ok": True, "username": username, "secret": secret, "otpauthUri": uri}


def enable_user_totp(saved: dict[str, Any], username: str, code: str) -> dict[str, Any]:
    u = str(username or "").strip().lower()
    store = _totp_store(saved)
    rec = dict(store.get(u) or {})
    secret = str(rec.get("pendingSecret") or rec.get("secret") or "")
    if not secret:
        raise ValueError("Run TOTP setup first")
    if not verify_totp(secret, code):
        raise SignInError("Wrong 2FA code.", "signInErrCodeWrong")
    rec["secret"] = secret
    rec["enabled"] = True
    rec.pop("pendingSecret", None)
    store[u] = rec
    return {"ok": True, "enabled": True, "username": username}


def disable_user_totp(saved: dict[str, Any], username: str) -> dict[str, Any]:
    u = str(username or "").strip().lower()
    store = _totp_store(saved)
    store.pop(u, None)
    return {"ok": True, "enabled": False, "username": username}


# ── Routes ──────────────────────────────────────────────────────────────────

SSO_COOKIE_NAME = "z9_sso_state"

# SSO step-up results, picked up by the Z9 Control Center window through /step-up/sso-result (ticket -> result).
_STEP_UP_RESULTS: dict[str, dict[str, Any]] = {}
_STEP_UP_LOCK = threading.Lock()


def take_step_up_result(ticket: str, username: str | None) -> dict[str, Any] | None:
    """The SSO step-up result filed under ticket, handed out once and only to the user who started it."""
    now = time.time()
    with _STEP_UP_LOCK:
        for k in [k for k, v in _STEP_UP_RESULTS.items() if v["expires_at"] < now]:
            _STEP_UP_RESULTS.pop(k, None)
        rec = _STEP_UP_RESULTS.get(ticket) if ticket else None
        if rec and username is not None and username.lower() == rec["user"].lower():
            _STEP_UP_RESULTS.pop(ticket, None)
            return rec
    return None


def callback_url(req: Any) -> str:
    """Where the provider sends the browser back to: this server, as the browser reached it."""
    host_hdr = req.headers.get("Host") or f"127.0.0.1:{req.service('port')}"
    https = req.headers.get("X-Forwarded-Proto") == "https" or isinstance(req.http.connection, ssl.SSLSocket)
    return f"{'https' if https else 'http'}://{host_hdr}/api/v35/oidc/callback"


def _send_script_page(req: Any, script: str, text: str = "") -> None:
    nonce = secrets.token_urlsafe(16)
    shown = f'<p style="font-family:sans-serif">{html.escape(text)}</p>' if text else ""
    page = f'<!DOCTYPE html><meta charset=utf-8><title>Z9 Control Center</title>{shown}<script nonce="{nonce}">{script}</script>'
    req.send_bytes(200, "text/html; charset=utf-8", page.encode("utf-8"),
                   {"Content-Security-Policy": f"default-src 'none'; script-src 'nonce-{nonce}'"})


def _send_step_up_result(req: Any, info: dict[str, Any]) -> None:
    """End of an SSO step-up popup: hand the step-up token to the Z9 Control Center window that opened it."""
    from lannoc_rmm_agent import issue_step_up_token
    same_user = str(info.get("username") or "").strip().lower() == str(info.get("stepUpUser") or "").strip().lower()
    auth_t = info.get("authTime")
    fresh = auth_t is None or float(auth_t) >= float(info.get("stepUpStartedAt") or 0) - 120
    if same_user and fresh:
        res = issue_step_up_token(req.data_dir, operator=str(info.get("username") or ""), group_id=str(info.get("stepUpGroup") or "ugrp_admins"))
        result = {"ok": True, "step_up_token": res["step_up_token"], "expires_in_sec": res["expires_in_sec"]}
        text = "Verified. You can close this window and return to Z9 Control Center."
    else:
        result = {"ok": False, "error": "You signed in as a different user." if not same_user else "The sign-in was not fresh. Try again."}
        text = "Not verified: " + result["error"]
    ticket = str(info.get("stepUpTicket") or "")
    if ticket:
        with _STEP_UP_LOCK:
            _STEP_UP_RESULTS[ticket] = {"user": str(info.get("stepUpUser") or ""), "result": result, "expires_at": time.time() + 300}
    _send_script_page(req, "setTimeout(function(){window.close()},800)", text)


def _route_oidc_config_get(req: Any) -> None:
    cfg = get_oidc_public_config(req.settings())
    if not req.http._report_admin_ok():  # the sign-in screen needs no more, and anyone can ask
        cfg = {k: cfg[k] for k in ("enabled", "providerPreset")}
    req.send(200, {"ok": True, "config": cfg})


def _route_oidc_config_post(req: Any) -> None:
    body = req.body()
    req.send(200, {"ok": True, "config": req.update_settings(lambda cur: save_oidc_config(cur, body))})


def _route_oidc_login(req: Any) -> None:
    try:
        back = callback_url(req)
        url = build_oidc_authorize_url(req.settings(), back)
        state = urllib.parse.parse_qs(urllib.parse.urlparse(url).query)["state"][0]
    except Exception as exc:
        req.send(400, {"ok": False, "error": str(exc)})
        return
    req.send_bytes(302, "text/plain", b"", {
        "Location": url,
        # Only the browser that started a sign-in may finish it.
        "Set-Cookie": f"{SSO_COOKIE_NAME}={state}; Path=/api/v35/oidc; Max-Age=900; HttpOnly; SameSite=Lax{'; Secure' if back.startswith('https:') else ''}",
    })


def _route_oidc_callback(req: Any) -> None:
    try:
        saved, state = req.settings(), req.query("state")
        info = complete_oidc_callback(saved, req.query("code"), state, same_browser=req.http._cookie_token(SSO_COOKIE_NAME) == state)
        if info.get("stepUpUser"):
            _send_step_up_result(req, info)
            return
        tok = login_or_provision_oidc_user(
            saved, info["username"], info["displayName"], info["groupName"],
            ip_addr=req.http.client_address[0] if req.http.client_address else "",
            user_agent=str(req.headers.get("User-Agent") or ""),
        )
    except Exception as exc:
        req.send(400, {"ok": False, "error": f"OIDC callback failed: {exc}"})
        return
    req.http._set_session_cookie(tok)
    # The page hands the session to the UI: in an address it would end up in proxy logs and the history.
    _send_script_page(req, f"localStorage.setItem('lanmap_admin_token_v1',{json.dumps(tok)});"
                           "sessionStorage.removeItem('lanmap_auth_token_v1');location.replace('/')")


def _route_totp_status(req: Any) -> None:
    saved = req.settings()
    usr = get_session_user(saved, req.headers.get("X-LanMap-Token"))
    uname = str((usr or {}).get("username") or req.query("username", "admin")).strip()
    req.send(200, {"ok": True, **get_user_totp_status(saved, uname)})


def _change_totp(req: Any, change: Any) -> None:
    """change(saved, username, body). Everyone may protect their own account; the account of someone else needs users:manage."""
    body = req.body(allow_empty=True)
    who = req.service("caller")(req.headers)
    uname = str(body.get("username") or who["username"] or "admin").strip()
    if not (who["admin"] or who["user"]):
        req.send(401, {"ok": False, "error": "Login required"})
        return
    if not who["admin"] and uname.lower() != who["username"].lower() and "users:manage" not in who["permissions"]:
        req.send(403, {"ok": False, "error": "Missing permission: users:manage"})
        return
    try:
        req.send(200, req.update_settings(lambda cur: change(cur, uname, body)))
    except SignInError as exc:
        req.send(400, {"ok": False, "error": str(exc), "error_key": exc.error_key})


def _route_totp_setup(req: Any) -> None:
    _change_totp(req, lambda cur, uname, body: setup_user_totp(cur, uname))


def _route_totp_enable(req: Any) -> None:
    _change_totp(req, lambda cur, uname, body: enable_user_totp(cur, uname, str(body.get("code") or "")))


def _route_totp_disable(req: Any) -> None:
    _change_totp(req, lambda cur, uname, body: disable_user_totp(cur, uname))


ROUTES = [
    ("GET",  "/api/v35/oidc/config",   _route_oidc_config_get,  None),
    ("POST", "/api/v35/oidc/config",   _route_oidc_config_post, None),
    ("GET",  "/api/v35/oidc/login",    _route_oidc_login,       None),
    ("GET",  "/api/v35/oidc/callback", _route_oidc_callback,    None),
    ("GET",  "/api/v37/totp/status",   _route_totp_status,      None),
    ("POST", "/api/v37/totp/setup",    _route_totp_setup,       None),
    ("POST", "/api/v37/totp/enable",   _route_totp_enable,      None),
    ("POST", "/api/v37/totp/disable",  _route_totp_disable,     None),
]
