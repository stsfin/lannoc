"""Z9 Control Center: the first setup, the way from the Admin PIN to accounts, the API key and the require-login switch (/api/auth/*,
/api/v37/security/require-login).

The one-time token makes the account of the first administrator. A server from before accounts has an Admin PIN: it makes the first
account, or signs in until an administrator uses an account (z9_pin_move.py). Nobody can set a new one. Also the API key, and what the
sign-in screen asks before anyone is signed in. The sessions, the limit on tries, the setup token and the security settings in memory
stay in serve_map, because the gates in front of the router use them; they come here as the "sign_in" service.

Business Mode accounts are in business_mode.py, single sign-on in z9_sso.py and 2FA in z9_totp.py.
"""
from __future__ import annotations

import secrets
import threading
from typing import Any

from business_mode import accounts_on, add_first_administrator, get_session_user, logout_session, open_session
import z9_pin_move as pin_move
from z9_account_pin import checked_pin, for_sign_in, has_pin, remember, save_pin
from z9_break_glass import code_waiting, redeem_break_glass_token
from z9_common import KeyedError
from z9_guest_links import is_valid_guest_token
from z9_my_account import MIN_PASSWORD

_FIRST = threading.Lock()  # two people with the token make one account, not two


class _Refused(Exception):
    """Ends a change before anything is saved, with the answer to send."""

    def __init__(self, status: int, error: str, key: str = "", params: dict[str, Any] | None = None, **more: Any) -> None:
        super().__init__(error)
        self.status = status
        self.answer = {"ok": False, **more, **({"error_key": key, "error_params": params or {}} if key else {}), "error": error}


def _too_many(wait: int) -> _Refused:
    return _Refused(429, f"Too many attempts. Try again in {wait} s.", "authTooManyAttempts", {"s": wait}, retryAfterSec=wait)


def _json_body(req: Any) -> dict[str, Any]:
    body = req.http._read_json_body(allow_empty=False)
    if not isinstance(body, dict):
        raise _Refused(400, "Invalid JSON body")
    return body


def _answer(req: Any, what: str, handler: Any) -> None:
    """Runs a PIN handler: a refusal has its own answer, bad input is 400, and anything else is logged, not shown."""
    try:
        handler(req)
    except _Refused as exc:
        req.send(exc.status, exc.answer)
    except KeyedError as exc:
        req.send(400, exc.refusal())
    except ValueError as exc:
        req.send(400, {"ok": False, "error": str(exc)})
    except Exception as exc:
        req.service("log")(f"Auth {what} error: {exc}")
        req.send(500, {"ok": False, "error": "Internal error"})


def _route_status(req: Any) -> None:
    si = req.service("sign_in")
    sec = si["security"]()
    pin_enabled = bool(sec.get("pinHash"))
    token = req.headers.get("X-Z9-Token")
    setup_required = si["setup_required"]()
    unlocked = not setup_required and si["auth"].is_valid_token(token)
    if not setup_required and not unlocked and token:
        usr = get_session_user(req.settings(), token)
        unlocked = bool({"map:write", "settings:write"} & set((usr or {}).get("permissions") or []))
    if setup_required:
        si["new_setup_token"]()
    req.send(200, {
        "ok": True,
        "pinEnabled": pin_enabled,
        "setupRequired": setup_required,
        "moveRequired": _move_required(req, si),
        "passwordMinLength": MIN_PASSWORD,
        "pinMinLength": si["pin_length"][0],
        "devBuild": si["dev_build"],
        "readOnlyDefault": bool(sec.get("readOnlyDefault", False)),
        "requireLogin": si["require_login"](),
        "unlocked": unlocked,
        "emergencyCode": code_waiting(req.data_dir),
    })


def _move_required(req: Any, si: dict[str, Any]) -> bool:
    return pin_move.required(req.settings(), bool(si["security"]().get("pinHash")))


def _refuse_old_pin(req: Any, si: dict[str, Any]) -> None:
    if _move_required(req, si):
        raise _Refused(409, "This server now uses accounts. Open it in a browser and make yours, with the Admin PIN.", "authMoveNeeded", moveRequired=True)


def _check_old_pin(req: Any, si: dict[str, Any], typed: Any) -> None:
    """The proof for the first account of a server that has an Admin PIN: that PIN, or an emergency code from the server."""
    key = "unlock:" + req.http._client_key()  # the same count as at the sign-in
    wait = si["throttle"].begin(key)
    if wait:
        raise _too_many(wait)
    text = typed if isinstance(typed, str) else ""
    address = req.http.client_address[0] if req.http.client_address else ""
    if not (si["auth"].verify_pin(text, str(si["security"]().get("pinHash") or "")) or redeem_break_glass_token(req.data_dir, text, address)):
        raise _Refused(401, "Invalid PIN", "invalidPin")
    si["throttle"].success(key)


def _check_first(si: dict[str, Any], key: str, body: dict[str, Any]) -> None:
    if not si["setup_required"]():
        raise _Refused(409, "This server is already set up. Sign in instead.", "authPinAlreadySet")
    if not si["check_setup_token"](body.get("setupToken")):
        si["throttle"].failure(key)
        raise _Refused(401, "Invalid setup token. Copy it from the server log or setup-token.txt in the data folder.", "authSetupTokenInvalid")


def _first_account(req: Any, si: dict[str, Any], key: str, body: dict[str, Any]) -> None:
    """The account of the first administrator, with a password and a PIN, signed in on this browser."""
    name, password = str(body.get("username") or "").strip(), str(body.get("password") or "")
    move = _move_required(req, si)
    if not move:
        _check_first(si, key, body)
    if not name:
        raise KeyedError("bmErrNeedName", "Enter a username.")
    if len(password) < MIN_PASSWORD:
        raise KeyedError("acctPasswordShort", f"The new password needs at least {MIN_PASSWORD} characters.", {"n": MIN_PASSWORD})
    pin = checked_pin(req, body.get("pin"))
    saved = req.settings()
    if move:
        _check_old_pin(req, si, body.get("currentPin"))  # last: an emergency code works only once
        req.service("log")(f"The data folder is backed up before the move to accounts: {pin_move.back_up(req.data_dir, req.service('primary_paths'))}")
    user = add_first_administrator(saved, name, password)
    save_pin(req.data_dir, name, pin)
    if move:
        pin_move.delete_pin(req, name)
    si["end_setup"]()
    si["throttle"].success(key)
    si["auth"].clear_tokens()
    req.service("log")(f"First setup: the administrator account {name} was made")
    address = req.http.client_address[0] if req.http.client_address else ""
    res = open_session(saved, user, "auth.first_setup", ip_addr=address, user_agent=str(req.headers.get("User-Agent") or ""))
    remember(req, saved, res["token"])
    req.send(200, res)


def _setup(req: Any) -> None:
    """The first setup. Requires the one-time setup token."""
    si = req.service("sign_in")
    key = "setup:" + req.http._client_key()
    wait = si["throttle"].retry_after(key)
    if wait:
        raise _too_many(wait)
    body = _json_body(req)
    with _FIRST:
        _first_account(req, si, key, body)


def _no_pin() -> _Refused:
    return _Refused(401, "Sign in with your account. For a script, use an API token.", "authNoPin")


def _unlock(req: Any) -> None:
    si = req.service("sign_in")
    key = "unlock:" + req.http._client_key()
    pin = _json_body(req).get("pin")
    pin_hash = str(si["security"]().get("pinHash") or "")
    if not pin_hash:
        if si["setup_required"]():
            req.http._send_setup_required()  # never a session without a PIN: the server must be set up first
            return
        raise _no_pin()
    _refuse_old_pin(req, si)
    wait = si["throttle"].begin(key)
    if wait:
        raise _too_many(wait)
    if pin is None or isinstance(pin, bool) or not si["auth"].verify_pin(str(pin), pin_hash):
        raise _Refused(401, "Invalid PIN", "invalidPin")
    si["throttle"].success(key)
    req.send(200, {"ok": True, "token": si["auth"].issue_token(), "expiresInSec": si["auth"].TOKEN_TTL_SEC})


def _setup_restore(req: Any) -> None:
    """First-start restore from a move file (.z9bak): requires setupRequired and the one-time setup token."""
    import base64
    from z9_backup_offsite import open_snapshot_archive
    from z9_common import append_audit
    from z9_ha_snapshot import check_accounts
    from z9_offsite_restore import apply_snapshot_bundle
    si = req.service("sign_in")
    key = "setup:" + req.http._client_key()
    wait = si["throttle"].retry_after(key)
    if wait:
        raise _too_many(wait)
    body = _json_body(req)
    with _FIRST:
        _check_first(si, key, body)
        raw_b64 = str(body.get("data") or "").strip()
        if not raw_b64:
            raise KeyedError("storeMoveErrNoFile", "Choose a move file first.")
        try:
            blob = base64.b64decode(raw_b64, validate=True)
        except ValueError:
            raise KeyedError("standbyErrHaFile", "This is no copy from a Z9 server.") from None
        passphrase = str(body.get("passphrase") or "")
        if not passphrase:
            raise KeyedError("storeMoveErrPass", "Choose a passphrase of at least 8 characters to protect the move file.", {"n": 8})
        bundle = open_snapshot_archive(blob, passphrase)
        if not bundle.get("accounts") or not check_accounts(bundle["accounts"]):
            raise KeyedError("storeMoveErrNoAccounts", "This file contains no Z9 accounts. Export a move file from Z9 Control Center.")
        done = apply_snapshot_bundle(req, bundle, restore_settings=True, restore_endpoints=True)
        si["end_setup"]()
        si["throttle"].success(key)
        si["auth"].clear_tokens()
        append_audit(req.data_dir, "first_setup_move_restored", actor="first-setup", detail=", ".join(done))
        req.service("log")(f"First setup: moved from another Z9 server ({', '.join(done)})")
        agents = (bundle.get("files") or {}).get("rmm_agents.json")
        ep_count = len(agents.get("agents") or {}) if isinstance(agents, dict) else 0
        req.send(200, {
            "ok": True,
            "restored": done,
            "devices": len((bundle.get("topology") or {}).get("nodes") or []),
            "endpoints": ep_count,
            "accounts": len((bundle.get("accounts") or {}).get("users") or []),
        })


def _route_setup_restore(req: Any) -> None:
    _answer(req, "setup-restore", _setup_restore)


def _route_setup(req: Any) -> None:
    _answer(req, "setup", _setup)


def _route_unlock(req: Any) -> None:
    _answer(req, "unlock", _unlock)


def _route_lock(req: Any) -> None:
    auth = req.service("sign_in")["auth"]
    for tok in {req.headers.get("X-Z9-Token"), req.http._cookie_token()}:
        if tok:
            auth.revoke_token(tok)
            try:
                logout_session(req.settings(), tok)
            except Exception as exc:  # the database is down: a session there ends by itself
                req.service("log")(f"The Business Mode session was not ended: {exc}")
    req.http._set_session_cookie("")
    req.send(200, {"ok": True})


def _route_api_key(req: Any) -> None:
    auth, token = req.service("sign_in")["auth"], req.headers.get("X-Z9-Token")
    if not auth.is_valid_token(token):  # the key opens everything, so a key or a smaller account cannot make one
        usr = get_session_user(req.settings(), token)
        if not {"users:manage", "settings:write"} <= set((usr or {}).get("permissions") or []):
            req.send(401, _Refused(401, "Only a signed-in administrator can manage the API key.", "apiKeyErrUnlock").answer)
            return
    action = str(req.body(allow_empty=True).get("action") or "generate").strip().lower()
    if action not in ("generate", "create", "revoke"):  # a new key ends the old one
        raise ValueError('action must be "generate" or "revoke"')
    revoke = action == "revoke"
    key = "" if revoke else "lm_" + secrets.token_urlsafe(24)

    def change(cur: dict[str, Any]) -> None:
        sec = dict(cur["security"]) if isinstance(cur.get("security"), dict) else {}
        cur["security"] = {**sec, "apiKeyHash": auth.hash_api_key(key) if key else "", "apiKeyPrefix": key[:10]}
    req.service("update_and_apply_settings")(change)
    import z9_api_tokens as _api_toks
    if revoke:
        _api_toks.remove_legacy_api_key(req.data_dir)
    else:
        _api_toks.migrate_legacy_api_key(req.data_dir, auth.hash_api_key(key), key[:10])
    req.send(200, {"ok": True, **({"apiKey": key} if key else {}), "apiKeyPrefix": key[:10], "hasApiKey": bool(key)})


def _ways_to_sign_in(saved: dict[str, Any]) -> dict[str, bool]:
    oidc = saved.get("oidc") if isinstance(saved.get("oidc"), dict) else {}
    sec = saved.get("security") if isinstance(saved.get("security"), dict) else {}
    business = bool((saved.get("businessMode") or {}).get("enabled"))
    return {
        "businessEnabled": business,
        "accountsEnabled": accounts_on(saved),
        "oidcEnabled": bool(business and oidc.get("enabled") and oidc.get("issuerUrl") and oidc.get("clientId")),
        "pinEnabled": bool(sec.get("pinHash")),
    }


def _route_require_login_get(req: Any) -> None:
    si = req.service("sign_in")
    saved = req.settings()
    ways = _ways_to_sign_in(saved)
    tok = req.headers.get("X-Z9-Token")
    # A valid read-only guest link skips the sign-in screen (the server still limits what it may read).
    usr = get_session_user(saved, tok)
    guest = str(req.headers.get("X-Guest-Token") or req.query("guest")).strip()
    req.send(200, {
        "ok": True,
        "requireLogin": si["require_login"](),
        "authenticated": si["auth"].is_valid_token(tok) or usr is not None,
        "guest": bool(guest and is_valid_guest_token(req.data_dir, guest)),
        "canEnable": any(ways.values()),
        "oidcPreset": str((saved.get("oidc") if isinstance(saved.get("oidc"), dict) else {}).get("providerPreset") or "custom"),
        **ways,
        "moveRequired": _move_required(req, si),
        "choosePin": usr is not None and not has_pin(req.data_dir, usr["username"]),
        **for_sign_in(req),
    })


def _route_require_login_post(req: Any) -> None:
    want = req.body().get("requireLogin")
    if not isinstance(want, bool):  # anything else used to open the server to everyone
        raise ValueError("requireLogin must be true or false")

    def change(cur: dict[str, Any]) -> None:
        if want and not any(_ways_to_sign_in(cur).values()):
            raise KeyedError("gateReqLoginNeedAuth", "Make an account for an administrator first, or nobody could sign in.")
        cur["security"] = {**(cur["security"] if isinstance(cur.get("security"), dict) else {}), "requireLogin": want}
    si = req.service("sign_in")
    with si["settings_lock"]:
        req.update_settings(change)
        si["set_require_login"](want)  # take effect now, not after restart
    req.send(200, {"ok": True, "requireLogin": want})


ROUTES = [
    ("GET",  "/api/auth/status",                _route_status,             None),
    ("POST", "/api/auth/setup",                 _route_setup,              None),
    ("POST", "/api/auth/setup-restore",         _route_setup_restore,      None),
    ("POST", "/api/auth/unlock",                _route_unlock,             None),
    ("POST", "/api/auth/lock",                  _route_lock,               None),
    ("POST", "/api/auth/api-key",               _route_api_key,            None),
    ("GET",  "/api/v37/security/require-login", _route_require_login_get,  None),
    ("POST", "/api/v37/security/require-login", _route_require_login_post, None),
]
