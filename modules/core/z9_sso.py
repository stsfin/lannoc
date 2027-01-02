"""Single sign-on (/api/v35/oidc/*) through an OpenID Connect provider.

Also the end of an SSO step-up: the callback files the result under the ticket that z9_rmm_step_up_routes handed out.
"""
from __future__ import annotations

import base64
import hashlib
import html
import json
import secrets
import ssl
import threading
import time
import urllib.parse
from typing import Any

from business_mode import login_or_provision_oidc_user, oidc_user_is, SignInError
from z9_common import _origin, fetch_json, KeyedError

_OIDC_STATES: dict[str, dict[str, Any]] = {}
_OIDC_LOCK = threading.Lock()
_MAX_STATES = 1000  # anyone can start a sign-in


def _is_google(issuer: str) -> bool:
    """Google writes its address with and without https://. Only the host counts, not a name that contains it."""
    return urllib.parse.urlsplit(issuer if "//" in issuer else f"//{issuer}").hostname == "accounts.google.com"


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

    disc = fetch_json(f"{issuer}/.well-known/openid-configuration", verify_ssl=o.get("verifySsl") is not False)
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
        "scope": str(o.get("scopes") or ("openid profile email" if _is_google(issuer) else "openid profile email groups")),
        "state": state,
        "code_challenge": challenge,
        "code_challenge_method": "S256",
    }
    if step_up_user:
        params["prompt"] = "login"
        params["max_age"] = "0"
        params["login_hint"] = step_up_user
    allowed_dom = str(o.get("allowedDomain") or "").strip().lstrip("@").lower()
    if allowed_dom and _is_google(issuer):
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

    tok_res = fetch_json(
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

    # Who it is comes from the ID token: the second answer below may miss, or name the person in another way.
    id_sub, id_iss = claims.get("sub"), claims.get("iss")
    access_tok = str(tok_res.get("access_token") or "")
    if access_tok and st.get("userinfoEndpoint"):
        try:
            ui = fetch_json(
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

    raw_sub = str(id_sub or claims.get("sub") or "").strip()
    iss = str(id_iss or o.get("issuerUrl") or "").strip().rstrip("/")
    oidc_sub = f"{iss}|{raw_sub}" if raw_sub else ""
    out = {"username": username, "displayName": display_name, "groupName": mapped_group, "providerGroups": idp_groups, "sub": oidc_sub,
           # Anybody can have a Google account, so without a domain it says nothing about who may come in.
           "mayBeNew": bool(allowed_dom) or mapped_group != "Viewers" or not _is_google(iss)}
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
    from z9_rmm_agent import issue_step_up_token
    if not oidc_user_is(req.settings(), str(info.get("stepUpUser") or ""), str(info.get("username") or ""), str(info.get("sub") or "")):
        return SignInError("You signed in as a different user.", "stepUpErrOtherUser").refusal()
    auth_t = info.get("authTime")
    if auth_t is None:
        return SignInError("Your sign-in provider did not report when you signed in, so SSO step-up cannot be verified. Use a passkey instead.", "stepUpErrNoAuthTime").refusal()
    if float(auth_t) < float(info.get("stepUpStartedAt") or 0) - 120:
        return SignInError("The sign-in was not fresh. Try again.", "stepUpErrNotFresh").refusal()
    res = issue_step_up_token(req.data_dir, operator=str(info.get("stepUpUser") or ""), group_id=str(info.get("stepUpGroup") or "ugrp_admins"),
                              user=str(info.get("stepUpUser") or "")[:64])  # cut like req.actor()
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
        next_path = "/mobile" if str(req.query("next") or "").strip() == "/mobile" else "/"
        with _OIDC_LOCK:
            if state in _OIDC_STATES:
                _OIDC_STATES[state]["next"] = next_path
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
            oidc_sub=str(info.get("sub") or ""), may_be_new=info["mayBeNew"], provider_groups=info.get("providerGroups"),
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
    from z9_account_pin import remember
    remember(req, saved, tok)
    req.http._set_session_cookie(tok)
    next_path = "/mobile" if started.get("next") == "/mobile" else "/"
    uname = str(info.get("displayName") or info.get("username") or "")
    # The page hands the session to the UI: in an address it would end up in proxy logs and the history.
    _send_script_page(
        req,
        # The names from before 5.41 go: the page would move them over the new ones.
        "localStorage.removeItem('lanmap_admin_token_v1');localStorage.removeItem('lanmap_auth_user_v1');"
        f"localStorage.setItem('z9_admin_token_v1',{json.dumps(tok)});"
        f"localStorage.setItem('z9_auth_user_v1',{json.dumps(uname)});"
        f"sessionStorage.removeItem('z9_auth_token_v1');location.replace({json.dumps(next_path)})",
    )


# HTTP routes (modules/core/z9_router.py)
ROUTES = [
    ("GET",  "/api/v35/oidc/config",   _route_oidc_config_get,  None),
    ("POST", "/api/v35/oidc/config",   _route_oidc_config_post, None),
    ("GET",  "/api/v35/oidc/login",    _route_oidc_login,       None),
    ("GET",  "/api/v35/oidc/callback", _route_oidc_callback,    None),
]
