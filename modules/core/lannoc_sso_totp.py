"""Z9 Control Center: single sign-on (/api/v35/oidc/*) and 2FA codes of Business Mode accounts (/api/v37/totp/*).

Also the end of an SSO step-up: the callback files the result under the ticket that lannoc_rmm_step_up_routes handed out.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import html
import json
import secrets
import ssl
import struct
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Any

from business_mode import SignInError, account_key, account_name, get_session_user, log_audit, login_or_provision_oidc_user, open_db_client
from lannoc_cloud_hybrid import _ssl_ctx
from lannoc_common import KeyedError, _origin, no_permission, open_url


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
        # What carries the client secret or the user's token does not follow a redirect to somewhere else.
        secret = body is not None or "Authorization" in (headers or {})
        with (open_url(req, timeout, context=ctx) if secret else urllib.request.urlopen(req, timeout=timeout, context=ctx)) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
            return json.loads(raw) if raw.strip() else {}
    except urllib.error.HTTPError as e:
        detail = e.read().decode("utf-8", errors="replace")[:240]
        raise RuntimeError(f"HTTP {e.code}: {detail}") from e


# ── 1. OIDC / SSO (Authentik / Authelia / Keycloak / Microsoft Entra ID) ────

_OIDC_STATES: dict[str, dict[str, Any]] = {}
_OIDC_LOCK = threading.Lock()
_MAX_STATES = 1000  # anyone can start a sign-in


def get_oidc_public_config(saved: dict[str, Any]) -> dict[str, Any]:
    o = (saved or {}).get("oidc") or {}
    return {
        "enabled": bool(o.get("enabled", False)),
        "needsBusinessMode": bool(o.get("enabled") and not ((saved or {}).get("businessMode") or {}).get("enabled")),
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
    old = o.get("issuerUrl")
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
    elif _origin(old) != _origin(o.get("issuerUrl")):
        o.pop("clientSecret", None)  # it was for the old address
    if o.get("enabled"):
        try:
            url = urllib.parse.urlsplit(str(o.get("issuerUrl") or ""))
            fits = url.scheme in ("http", "https") and bool(url.hostname) and "<" not in str(o["issuerUrl"])
        except ValueError:
            fits = False
        if not fits or not o.get("clientId"):
            raise KeyedError("oidcErrAddress", "Enter the address of the sign-in service and the Client ID first.")
    saved["oidc"] = o
    return get_oidc_public_config(saved)


def build_oidc_authorize_url(saved: dict[str, Any], redirect_uri: str, step_up_user: str = "", step_up_group: str = "", step_up_ticket: str = "") -> str:
    """Sign-in URL. With step_up_user it is a re-authentication for a sensitive action: the provider must
    ask for the credentials again (prompt=login, max_age=0), and the callback only accepts the same user."""
    o = (saved or {}).get("oidc") or {}
    if not o.get("enabled"):
        raise SignInError("Single sign-on is not set up.", "signInErrSsoOff")
    issuer = str(o.get("issuerUrl") or "").rstrip("/")
    cid = str(o.get("clientId") or "").strip()
    if not issuer or not cid:
        raise SignInError("Single sign-on is not set up.", "signInErrSsoOff")

    disc = _http_json(f"{issuer}/.well-known/openid-configuration", verify_ssl=o.get("verifySsl") is not False)
    auth_ep = disc.get("authorization_endpoint")
    token_ep = disc.get("token_endpoint")
    userinfo_ep = disc.get("userinfo_endpoint")
    if not auth_ep or not token_ep:
        raise RuntimeError("OIDC discovery document missing authorization_endpoint or token_endpoint")

    state = secrets.token_urlsafe(24)
    verifier = secrets.token_urlsafe(48)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode("ascii")).digest()).rstrip(b"=").decode("ascii")
    now = time.time()
    rec: dict[str, Any] = {"verifier": verifier, "redirectUri": redirect_uri, "tokenEndpoint": token_ep,
                           "userinfoEndpoint": userinfo_ep, "createdAt": now}
    if step_up_user:
        rec.update(stepUpUser=step_up_user, stepUpGroup=step_up_group or "ugrp_admins", stepUpTicket=step_up_ticket)
    with _OIDC_LOCK:
        for k in [k for k, v in _OIDC_STATES.items() if now - v["createdAt"] > 900]:
            _OIDC_STATES.pop(k, None)
        for k in list(_OIDC_STATES)[:max(0, len(_OIDC_STATES) - _MAX_STATES + 1)]:  # the oldest
            _OIDC_STATES.pop(k, None)
        _OIDC_STATES[state] = rec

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
    with _OIDC_LOCK:
        st = _OIDC_STATES.pop(state, None)
    if not st or not (same_browser or st.get("stepUpUser")):
        raise SignInError("The sign-in took too long or was started in another browser. Try again.", "signInErrSsoState")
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
            if not (claims.get("groups") or claims.get("roles")):
                raise  # without its groups an administrator would be saved as a viewer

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
    admin_emails = {e.strip().lower() for e in str(o.get("adminEmails") or "").split(",") if e.strip()}
    eng_emails = {e.strip().lower() for e in str(o.get("engineerEmails") or "").split(",") if e.strip()}
    if str(claims.get("email_verified")).strip().lower() in ("false", "0"):
        # Anyone could have typed it. Some services mark every address so, hence it is only refused where it would count.
        if allowed_dom or email in admin_emails | eng_emails or not (claims.get("preferred_username") or claims.get("sub")):
            raise SignInError("The sign-in service has not checked that this email address is yours, so you were not signed in.", "signInErrSsoEmail")
        email = ""
        if not claims.get("preferred_username"):
            username = str(claims["sub"]).strip()
    if allowed_dom:
        hd = str(claims.get("hd") or "").strip().lower()
        email_dom = email.split("@", 1)[1] if "@" in email else ""
        if hd != allowed_dom and email_dom != allowed_dom:
            raise SignInError("Your email address is not from the allowed domain.", "signInErrSsoDomain")

    display_name = str(claims.get("name") or username).strip()
    raw_groups = claims.get("groups") or claims.get("roles") or []
    if isinstance(raw_groups, str):
        raw_groups = [raw_groups]
    idp_groups = {str(g).strip() for g in raw_groups}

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




# ── 2. 2FA codes (TOTP, RFC 6238) of Business Mode accounts ─────────────────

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


def _code_period(secret: str, code: str, window: int = 1, period: int = 30) -> int | None:
    """The 30-second period this code belongs to, or None when it is wrong."""
    clean = "".join(ch for ch in str(code or "") if ch.isdigit())
    if len(clean) != 6 or not secret:
        return None
    now_step = int(time.time() // period)
    for step in range(now_step - window, now_step + window + 1):
        try:
            if hmac.compare_digest(_totp_at(secret, step), clean):
                return step
        except Exception:
            return None
    return None


def verify_totp(secret: str, code: str, window: int = 1, period: int = 30) -> bool:
    return _code_period(secret, code, window, period) is not None


_USED_CODES: dict[str, int] = {}  # secret -> the period of the last code that was used
_USED_LOCK = threading.Lock()


def use_code(secret: str, code: str) -> None:
    """Raises unless the code is right and was not used before: someone may have seen it being typed."""
    step = _code_period(secret, code)
    if step is None:
        raise LoginCodeError("Wrong 2FA code.", "signInErrCodeWrong")
    with _USED_LOCK:
        for k in [k for k, v in _USED_CODES.items() if v < step - 5]:
            del _USED_CODES[k]
        if step <= _USED_CODES.get(secret, -1):
            raise LoginCodeError("This code was already used. Wait for the next one.", "signInErrCodeUsed")
        _USED_CODES[secret] = step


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


class LoginCodeError(SignInError):
    """The password was right, but the 2FA code is missing or wrong."""


def check_login_code(saved: dict[str, Any], username: str, code: str) -> None:
    """username as the database has it, not as typed: a database may take different spellings for the same name."""
    if not is_user_totp_enabled(saved, username):
        return
    if not code:
        raise LoginCodeError("Enter your 2FA code.", "signInErrCodeNeeded")
    use_code(str(saved["businessMode"]["totpUsers"][str(username).strip().lower()]["secret"]), code)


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
        raise ValueError("Create a 2FA secret first")
    use_code(secret, code)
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


def _finish_step_up(req: Any, ticket: str, user: str, result: dict[str, Any]) -> None:
    """End of an SSO step-up popup: files the result for the Z9 Control Center window that waits for it, which also tells
    the user. The popup only shows whether it worked."""
    if ticket:
        with _STEP_UP_LOCK:
            _STEP_UP_RESULTS[ticket] = {"user": user, "result": result, "expires_at": time.time() + 300}
    _send_script_page(req, "setTimeout(function(){window.close()},800)", "\u2713" if result["ok"] else "\u2715")


def _step_up_result(req: Any, info: dict[str, Any]) -> dict[str, Any]:
    from lannoc_rmm_agent import issue_step_up_token
    if str(info.get("username") or "").strip().lower() != str(info.get("stepUpUser") or "").strip().lower():
        return SignInError("You signed in as a different user.", "stepUpErrOtherUser").refusal()
    auth_t = info.get("authTime")
    if auth_t is not None and float(auth_t) < float(info.get("stepUpStartedAt") or 0) - 120:
        return SignInError("The sign-in was not fresh. Try again.", "stepUpErrNotFresh").refusal()
    res = issue_step_up_token(req.data_dir, operator=str(info.get("username") or ""), group_id=str(info.get("stepUpGroup") or "ugrp_admins"))
    return {"ok": True, "step_up_token": res["step_up_token"], "expires_in_sec": res["expires_in_sec"]}


def _provider_failed(req: Any, exc: Exception) -> SignInError:
    """The refusal for the user. What the provider or the database said goes to the log: it may name inner servers."""
    if isinstance(exc, SignInError):
        return exc
    req.service("log")(f"Single sign-on failed: {exc}")
    return SignInError("The sign-in service did not answer as expected. The server log says more.", "signInErrSsoProvider")


def _back_to_page(req: Any, why: SignInError) -> None:
    """The browser is on an address of the server now, so the page shows why, in the user's language."""
    req.send_bytes(302, "text/plain", b"", {"Location": f"/#sign-in-error={why.error_key}"})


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
        if not (req.settings().get("businessMode") or {}).get("enabled"):  # the accounts are kept there
            raise SignInError("Single sign-on is not set up.", "signInErrSsoOff")
        back = callback_url(req)
        url = build_oidc_authorize_url(req.settings(), back)
        state = urllib.parse.parse_qs(urllib.parse.urlparse(url).query)["state"][0]
    except Exception as exc:
        _back_to_page(req, _provider_failed(req, exc))
        return
    req.send_bytes(302, "text/plain", b"", {
        "Location": url,
        # Only the browser that started a sign-in may finish it.
        "Set-Cookie": f"{SSO_COOKIE_NAME}={state}; Path=/api/v35/oidc; Max-Age=900; HttpOnly; SameSite=Lax{'; Secure' if back.startswith('https:') else ''}",
    })


def _route_oidc_callback(req: Any) -> None:
    saved, state = req.settings(), req.query("state")
    with _OIDC_LOCK:
        started = dict(_OIDC_STATES.get(state) or {})
    ticket, waiting = str(started.get("stepUpTicket") or ""), str(started.get("stepUpUser") or "")
    try:
        if req.query("error"):
            with _OIDC_LOCK:
                _OIDC_STATES.pop(state, None)
            if req.query("error") != "access_denied":
                raise RuntimeError(f"the provider answered {req.query('error')[:80]}: {req.query('error_description')[:200]}")
            raise SignInError("The sign-in was cancelled at the sign-in service.", "signInErrSsoCancelled")
        info = complete_oidc_callback(saved, req.query("code"), state, same_browser=req.http._cookie_token(SSO_COOKIE_NAME) == state)
        if info.get("stepUpUser"):
            _finish_step_up(req, ticket, waiting, _step_up_result(req, info))
            return
        tok = login_or_provision_oidc_user(
            saved, info["username"], info["displayName"], info["groupName"],
            ip_addr=req.http.client_address[0] if req.http.client_address else "",
            user_agent=str(req.headers.get("User-Agent") or ""),
        )
    except Exception as exc:
        why = _provider_failed(req, exc)
        if waiting:
            _finish_step_up(req, ticket, waiting, why.refusal())
        else:
            _back_to_page(req, why)
        return
    req.http._set_session_cookie(tok)
    # The page hands the session to the UI: in an address it would end up in proxy logs and the history.
    _send_script_page(req, f"localStorage.setItem('lanmap_admin_token_v1',{json.dumps(tok)});"
                           "sessionStorage.removeItem('lanmap_auth_token_v1');location.replace('/')")


def _route_totp_status(req: Any) -> None:
    saved = req.settings()
    who = req.service("caller")(req.headers)
    uname = who["username"] or (req.query("username", "admin").strip() if who["admin"] else "")
    if not uname:
        req.send(200, {"ok": True, "available": False})
        return
    req.send(200, {"ok": True, "available": bool((saved.get("businessMode") or {}).get("enabled")), "own": bool(who["user"]),
                   **get_user_totp_status(saved, uname)})


def _change_totp(req: Any, what: str, change: Any) -> None:
    """change(saved, account name, body). Everyone may protect their own account; the account of someone else needs users:manage.
    An open browser is not enough to replace or turn off your own 2FA: that takes a current code."""
    body = req.body(allow_empty=True)
    who = req.service("caller")(req.headers)
    if not (who["admin"] or who["user"]):
        req.send(401, SignInError("Login required", "authLoginRequired").refusal())
        return
    uname = str(body.get("username") or who["username"] or "admin").strip()
    own = who["user"] and account_key(uname) == account_key(who["username"])
    if not (own or who["admin"] or "users:manage" in who["permissions"]):
        req.send(403, no_permission("users:manage"))
        return
    saved = req.settings()
    if not (saved.get("businessMode") or {}).get("enabled"):
        raise KeyedError("totpErrNeedsBm", "2FA protects the accounts of Business Mode. Turn Business Mode on first.")
    name = account_name(saved, uname)
    if not name:
        raise KeyedError("bmErrNoUser", "This account or group no longer exists. Load the page again.")
    if own:
        throttle, key = req.service("sign_in")["throttle"], f"2fa:{req.http._client_key()}:{account_key(name)}"
        wait = throttle.begin(key)
        if wait:
            req.send(429, {**KeyedError("authTooManyAttempts", f"Too many attempts. Try again in {wait} s.", {"s": wait}).refusal(), "retryAfterSec": wait})
            return
        if what != "enable":
            check_login_code(saved, name, str(body.get("code") or "").strip())
    res = req.update_settings(lambda cur: change(cur, name, body))
    if own:
        throttle.success(key)
    if what != "setup":
        with open_db_client(saved["businessMode"]["dsn"]) as db:
            log_audit(db, None, who["username"] or "admin", f"user.2fa_{what}", name)
    req.send(200, res)


def _route_totp_setup(req: Any) -> None:
    _change_totp(req, "setup", lambda cur, uname, body: setup_user_totp(cur, uname))


def _route_totp_enable(req: Any) -> None:
    _change_totp(req, "enable", lambda cur, uname, body: enable_user_totp(cur, uname, str(body.get("code") or "")))


def _route_totp_disable(req: Any) -> None:
    _change_totp(req, "disable", lambda cur, uname, body: disable_user_totp(cur, uname))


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
