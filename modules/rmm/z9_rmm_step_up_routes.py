"""Z9 Control Center: RMM step-up and role API routes (/api/v56/rmm-agent/*).

The fresh confirmation that sensitive RMM actions ask for (own PIN or password, SSO sign-in, passkey / YubiKey touch), which
methods are set up, and which RMM roles the signed-in user may act as. Step-up tokens are issued and checked in
z9_rmm_step_up.py; passkeys live in z9_stepup_policy.py.

All of these need a signed-in caller (serve_map checks that before the router). The SSO result comes back through the
OIDC callback in z9_sso.py, which files it under the ticket that /step-up/sso-start handed out.
"""
from __future__ import annotations

import secrets
import urllib.parse
from typing import Any

import z9_rmm_agent as _rmm
from business_mode import account_key, account_may, get_session_user
from z9_sso import build_oidc_authorize_url, callback_url, take_step_up_result


def _session_user(req: Any, saved: dict[str, Any] | None = None) -> dict[str, Any] | None:
    """The Business Mode / SSO user of the X-Z9-Token header, or None."""
    return get_session_user(req.settings() if saved is None else saved, req.headers.get("X-Z9-Token"))


def _host_name(req: Any) -> str:
    return urllib.parse.urlsplit("//" + str(req.headers.get("Host") or "").strip()).hostname or ""


def _route_my_roles(req: Any) -> None:
    # Which RMM roles the role dropdown may offer this user (all of them for an emergency code / API key).
    tok = req.headers.get("X-Z9-Token")
    usr = None
    if not req.service("admin_token_valid")(tok):
        usr = _session_user(req)
    if usr:
        active, allowed = _rmm.resolve_rmm_group_for_user(req.data_dir, list(usr.get("groups") or []), str(req.headers.get("X-Z9-Rmm-Group") or ""))
        req.send(200, {"ok": True, "restricted": True, "allowed": allowed, "active": active, "user": usr.get("username"), "signin_groups": list(usr.get("groups") or []),
                       "limits": usr.get("limits") or {}})
    else:
        req.send(200, {"ok": True, "restricted": False, "allowed": None, "active": req.group()})


def _route_methods(req: Any) -> None:
    sso_user = _session_user(req) if req.service("oidc_enabled") else None
    try:
        from z9_stepup_policy import get_stepup_policy, passkey_stepup_available, routes_without_stepup
        pol = get_stepup_policy(req.data_dir)["policy"]
        pk_avail = passkey_stepup_available(req.data_dir)
        not_asked = routes_without_stepup(req.data_dir)
    except Exception:
        pol = {"allow_pin": True, "allow_sso": True, "allow_passkey": True}
        pk_avail, not_asked = False, []
    from z9_account_pin import confirm_with
    kind = confirm_with(req) if pol.get("allow_pin", True) else ""
    sso_ok = bool(sso_user and pol.get("allow_sso", True))
    from z9_webpush import can_confirm
    from z9_android_companion import can_confirm_companion
    push_ok = can_confirm(req.data_dir, req.actor()) or can_confirm_companion(req.data_dir, req.actor())
    req.send(200, {"ok": True, "pin": bool(kind), "own_pin": kind == "pin", "password": kind == "password", "sso": sso_ok, "passkey": pk_avail, "push": push_ok, "required": req.step_up_available(), "not_asked": not_asked})


def _route_step_up(req: Any) -> None:
    from z9_account_pin import confirm_with
    from z9_stepup_policy import get_stepup_policy
    body = req.body(allow_empty=True) or {}
    pol = get_stepup_policy(req.data_dir)["policy"]
    if not pol.get("allow_pin", True):
        req.send(403, {"ok": False, "error": "Confirming with a PIN or password is switched off. Use a passkey or single sign-on.", "error_key": "commonStepUpNeeded"})
        return
    kind = confirm_with(req)
    if not kind and req.service("oidc_enabled"):
        req.send(403, {"ok": False, "error": "Confirm with single sign-on.", "error_key": "stepUpSsoFailed"})
        return
    if not kind:  # signed in with an emergency code, or a script
        req.send(403, {"ok": False, "error": "Sign in with your account to confirm this. An emergency code is not enough.", "error_key": "stepUpNoWay"})
        return
    if not req.pin_ok(str(body.get("pin") or "").strip()):
        req.send(403, {"ok": False, "error": "Wrong PIN.", "error_key": "stPagePinWrong"})
        return
    gid = req.group(str(body.get("group_id") or "") or None)
    req.send(200, _rmm.issue_step_up_token(req.data_dir, operator=req.actor(), group_id=gid, user=req.actor()))


def _route_passkey_start(req: Any) -> None:
    from z9_stepup_policy import issue_webauthn_stepup_challenge
    req.send_result(issue_webauthn_stepup_challenge(req.data_dir, rp_id=_host_name(req)))


def _route_passkey_verify(req: Any) -> None:
    from z9_stepup_policy import verify_webauthn_stepup_assertion
    body = req.body() or {}
    res = verify_webauthn_stepup_assertion(req.data_dir, body, expected_rp_id=_host_name(req))
    if not res.get("ok"):
        req.send(403, res)
        return
    who, owner = str((_session_user(req) or {}).get("username") or ""), str(res.get("user") or "")
    if who and account_key(owner) != account_key(who) and account_may(req.settings(), owner, "map:read"):
        req.send(403, {"ok": False, "error": "This passkey belongs to another account.", "error_key": "stepUpSetPkErrVerify"})
        return
    gid = req.group(str(body.get("group_id") or "") or None)
    tok = _rmm.issue_step_up_token(req.data_dir, operator=f"Passkey:{res.get('label') or res.get('user')}", group_id=gid, user=req.actor())
    tok["passkey"] = {"id": res.get("passkey_id"), "label": res.get("label")}
    req.send(200, tok)


def _route_sso_start(req: Any) -> None:
    from z9_stepup_policy import get_stepup_policy
    if not get_stepup_policy(req.data_dir)["policy"].get("allow_sso", True):
        req.send(403, {"ok": False, "error": "SSO step-up is disabled by policy.", "error_key": "stepUpSsoFailed"})
        return
    body = req.body(allow_empty=True) or {}
    saved = req.settings()
    usr = _session_user(req, saved)
    if not req.service("oidc_enabled") or not usr:
        req.send(400, {"ok": False, "error": "SSO step-up needs SSO to be configured and a signed-in SSO user.", "error_key": "stepUpSsoFailed"})
        return
    gid = req.group(str(body.get("group_id") or "") or None)
    ticket = secrets.token_urlsafe(24)
    url = build_oidc_authorize_url(saved, callback_url(req), step_up_user=str(usr.get("username") or ""), step_up_group=gid, step_up_ticket=ticket)
    req.send(200, {"ok": True, "url": url, "ticket": ticket})


def _route_sso_result(req: Any) -> None:
    # Polled by the window that started an SSO step-up; the result is handed out once, to the same user.
    usr = _session_user(req)
    rec = take_step_up_result(str(req.query("ticket")).strip(), str(usr.get("username") or "") if usr else None)
    req.send(200, {"ok": True, "pending": rec is None, "result": rec["result"] if rec else None})


def _route_push_start(req: Any) -> None:
    from z9_rmm_step_up import create_push_step_up
    body = req.body(allow_empty=True) or {}
    gid = req.group(str(body.get("group_id") or "") or None)
    label = str(body.get("action_label") or "Protected action").strip()
    req.send(200, create_push_step_up(req.data_dir, user=req.actor(), group_id=gid, action_label=label))


def _route_push_result(req: Any) -> None:
    from z9_rmm_step_up import poll_push_step_up
    req_id = str(req.query("id") or "").strip()
    req.send(200, poll_push_step_up(req_id, user=req.actor()))


_R = "/api/v56/rmm-agent/"
ROUTES = [
    ("GET", _R + "my-roles", _route_my_roles, None),
    ("GET", _R + "step-up/methods", _route_methods, None),
    ("GET", _R + "step-up/sso-result", _route_sso_result, None),
    ("GET", _R + "step-up/push-result", _route_push_result, None),
    ("POST", _R + "step-up", _route_step_up, None),
    ("POST", _R + "step-up/passkey-start", _route_passkey_start, None),
    ("POST", _R + "step-up/passkey-verify", _route_passkey_verify, None),
    ("POST", _R + "step-up/sso-start", _route_sso_start, None),
    ("POST", _R + "step-up/push-start", _route_push_start, None),
]
