"""The user menu: who is signed in, their own name, picture and password, and the names and pictures of everybody for the pages
that show who did something.

The accounts are where business_mode.py keeps them, the pictures are in profiles.json. The Admin PIN of a server from before accounts
has its name there too, for the older entries of the logs."""
from __future__ import annotations

import base64
import binascii
import hashlib
import re
import threading
from collections.abc import Callable
from pathlib import Path
from typing import Any

from business_mode import _ensure_columns, _open_accounts, _verify_password, account_key, accounts_on, get_session_user, log_audit, upsert_user
from pg_client import sql_lit
from z9_common import KeyedError, read_json, write_json
from z9_totp import get_user_totp_status

PIN = "Admin PIN"  # how the logs name whoever signed in with the PIN
MAX_PICTURE = 48 * 1024  # the page makes it 128 x 128 before it sends it
MIN_PASSWORD = 8
MAX_SIGNATURE = 1000
_LOCK = threading.Lock()
_PICTURE = re.compile(r"data:image/(png|jpeg|webp);base64,([A-Za-z0-9+/=]+)")


def _path(data_dir: Path | str) -> Path:
    return Path(data_dir) / "profiles.json"


def _profiles(data_dir: Path | str) -> dict[str, dict[str, Any]]:
    raw = read_json(_path(data_dir), {})
    return {str(k): v for k, v in raw.items() if isinstance(v, dict)} if isinstance(raw, dict) else {}


def _key(username: str) -> str:
    """No account can be called like the PIN: "" is its key."""
    return account_key(username)


def checked_picture(value: Any) -> str:
    """The picture as it may be stored: a small PNG, JPEG or WebP that is what it says. "" takes it away."""
    text = str(value or "").strip()
    if not text:
        return ""
    if len(text) > MAX_PICTURE * 4 // 3 + 64:
        raise KeyedError("acctPictureTooBig", "This picture is too large.")
    m = _PICTURE.fullmatch(text)
    try:
        raw = base64.b64decode(m[2], validate=True) if m else b""
    except (binascii.Error, ValueError):
        raw = b""
    real = {"png": raw.startswith(b"\x89PNG\r\n\x1a\n"), "jpeg": raw.startswith(b"\xff\xd8\xff"),
            "webp": raw[:4] == b"RIFF" and raw[8:12] == b"WEBP"}
    if not m or not real[m[1]]:
        raise KeyedError("acctPictureBad", "Choose a PNG, JPEG or WebP picture.")
    return text


def _change_profile(data_dir: Path | str, username: str, **change: Any) -> None:
    with _LOCK:
        rows = _profiles(data_dir)
        row = {k: v for k, v in {**rows.get(_key(username), {}), **change}.items() if v}
        rows[_key(username)] = row
        write_json(_path(data_dir), {k: v for k, v in rows.items() if v})


def own_profile(data_dir: Path | str, person: str) -> dict[str, Any]:
    """What a person has saved for themselves, by the name in the logs."""
    return _profiles(data_dir).get("" if person == PIN else _key(person), {})


def alert_choices(data_dir: Path | str) -> Callable[[str], dict[str, bool]]:
    """What each person has chosen, by the name in the logs (z9_alert_choices.py)."""
    rows = _profiles(data_dir)

    def of(person: str) -> dict[str, bool]:
        own = rows.get("" if person == PIN else _key(person), {}).get("alerts")
        return own if isinstance(own, dict) else {}
    return of


def save_alert_choices(data_dir: Path | str, username: str, picked: dict[str, bool]) -> None:
    _change_profile(data_dir, username, alerts={**alert_choices(data_dir)(username or PIN), **picked})


def forget_profile(data_dir: Path | str, username: str) -> None:
    """The picture and the alerts of a deleted account: a new account with the same name must not get them."""
    with _LOCK:
        rows = _profiles(data_dir)
        if _key(username) and rows.pop(_key(username), None) is not None:
            write_json(_path(data_dir), rows)


def people(data_dir: Path | str, saved: dict[str, Any]) -> list[dict[str, Any]]:
    """Everybody who can sign in: the names the logs use for them, the name to show and the picture."""
    profiles = _profiles(data_dir)
    accounts: list[dict[str, Any]] = []
    if accounts_on(saved):
        with _open_accounts(saved) as pg:
            accounts = pg.query("SELECT username, display_name, is_active FROM lanmap_users ORDER BY username;")
    pin = profiles.get("", {})
    pin_set = bool((saved.get("security") or {}).get("pinHash"))
    # Older entries of the logs call the PIN "admin". With an account of that name, they mean the account.
    names = [PIN] if any(account_key(u["username"]) == "admin" for u in accounts) else [PIN, "admin"]
    return [{"names": names, "username": PIN, "displayName": pin.get("displayName", ""), "picture": pin.get("picture", ""), "active": pin_set}] + [
        {"names": [u["username"]], "username": u["username"], "displayName": u["display_name"] or u["username"],
         "picture": profiles.get(account_key(u["username"]), {}).get("picture", ""), "active": bool(u["is_active"])}
        for u in accounts]


def _token(req: Any) -> str:
    return str(req.headers.get("X-Z9-Token") or "")


def signed_in(req: Any) -> dict[str, Any] | None:
    """The account (its "username" is "" for the PIN). None after answering 401. An API key is nobody's own account."""
    usr = get_session_user(req.settings(), _token(req))
    if usr:
        return usr
    if req.service("sign_in")["auth"].is_valid_token(_token(req)):
        return {"username": ""}
    req.send(401, {"ok": False, "error_key": "authLoginRequired", "error": "Sign in first."})
    return None


def _account_row(pg: Any, username: str) -> dict[str, Any]:
    _ensure_columns(pg)
    return pg.query(f"SELECT id, username, password_hash, oidc_sub, email FROM lanmap_users WHERE username = {sql_lit(username)};")[0]


def is_sso(row: dict[str, Any]) -> bool:
    return str(row.get("oidc_sub") or "") not in ("", "local")


def check_own_password(req: Any, saved: dict[str, Any], username: str, password: Any) -> None:
    """Raises unless this is the password of the account that asks. An open browser alone must not change how somebody signs in."""
    throttle, key = req.service("sign_in")["throttle"], f"own-password:{req.http._client_key()}:{account_key(username)}"
    wait = throttle.begin(key)
    if wait:
        raise KeyedError("authTooManyAttempts", f"Too many attempts. Try again in {wait} s.", {"s": wait})
    with _open_accounts(saved) as pg:
        row = _account_row(pg, username)
    if is_sso(row):
        throttle.success(key)
        raise KeyedError("acctSsoOnly", "You sign in with single sign-on. Your password and second step are set there.")
    if not _verify_password(str(password or ""), row["password_hash"]):
        raise KeyedError("acctWrongPassword", "This is not your current password.")
    throttle.success(key)


def _route_account(req: Any) -> None:
    usr = signed_in(req)
    if usr is None:
        return
    saved, name = req.settings(), usr["username"]
    kind = "user" if name else "pin" if req.service("is_pin_enabled") else "emergency"
    mine = _profiles(req.data_dir).get(_key(name), {}) if kind != "emergency" else {}
    out = {"ok": True, "kind": kind, "username": name or req.actor(), "admin": req.is_admin(), "picture": mine.get("picture", ""), "signature": mine.get("signature", ""), "phone": mine.get("phone", ""),
           "displayName": usr.get("displayName") or mine.get("displayName", ""), "groups": usr.get("groups") or [],
           "permissions": usr.get("permissions") or [], "minPassword": MIN_PASSWORD}
    if name:
        with _open_accounts(saved) as pg:
            row = _account_row(pg, name)
            open_now = pg.query(f"SELECT COUNT(*) AS n FROM lanmap_sessions WHERE user_id = {int(row['id'])} AND expires_at > NOW();")
        from z9_account_pin import for_account
        out.update(pin=for_account(req, name), email=row["email"], sso=is_sso(row), sessions=int(open_now[0]["n"]), twoFactor=get_user_totp_status(saved, name)["enabled"])
    req.send(200, out)


def _route_profile(req: Any) -> None:
    usr = signed_in(req)
    if usr is None:
        return
    body, saved, name = req.body(), req.settings(), usr["username"]
    if not name and not req.service("is_pin_enabled"):  # an emergency code is nobody
        raise KeyedError("acctUsePin", "Sign in with your account first.")
    if "picture" in body:
        _change_profile(req.data_dir, name, picture=checked_picture(body["picture"]))
    if "signature" in body:  # z9_ticket_signature.py
        _change_profile(req.data_dir, name, signature="\n".join(x.rstrip() for x in str(body["signature"] or "")[:MAX_SIGNATURE].splitlines()).strip())
    if "phone" in body:  # for the signature of the company
        _change_profile(req.data_dir, name, phone=" ".join(str(body["phone"] or "").split())[:40])
    if "displayName" in body:
        shown = " ".join(str(body["displayName"] or "").split())[:80]
        if not name:
            _change_profile(req.data_dir, "", displayName=shown)
        elif (shown or name) != usr["displayName"]:
            with _open_accounts(saved) as pg:
                sso = is_sso(_account_row(pg, name))
            if sso:  # the next sign-in would put the old one back
                raise KeyedError("acctNameFromSso", "Your name comes from your single sign-on. Change it there.")
            upsert_user(saved, {"username": name, "displayName": shown or name}, actor=name, keep_token=_token(req))
    req.send(200, {"ok": True})


def _route_password(req: Any) -> None:
    usr = signed_in(req)
    if usr is None:
        return
    body, saved, name = req.body(), req.settings(), usr["username"]
    if not name:
        raise KeyedError("acctUsePin", "Sign in with your account first.")
    new = str(body.get("newPassword") or "")
    check_own_password(req, saved, name, body.get("currentPassword"))
    if len(new) < MIN_PASSWORD:
        raise KeyedError("acctPasswordShort", f"The new password needs at least {MIN_PASSWORD} characters.", {"n": MIN_PASSWORD})
    upsert_user(saved, {"username": name, "password": new}, actor=name, keep_token=_token(req))  # ends the other sessions
    from z9_account_pin import new_password
    new_password(req, saved, name)
    req.send(200, {"ok": True})


def _route_sign_out_others(req: Any) -> None:
    usr = signed_in(req)
    if usr is None:
        return
    if not usr["username"]:
        req.send(200, {"ok": True, "ended": req.service("sign_in")["auth"].revoke_others(_token(req))})
        return
    mine = hashlib.sha256(_token(req).encode("utf-8")).hexdigest()
    with _open_accounts(req.settings()) as pg:
        others = f"user_id = {int(usr['id'])} AND token_hash <> {sql_lit(mine)}"
        n = int(pg.query(f"SELECT COUNT(*) AS n FROM lanmap_sessions WHERE {others} AND expires_at > NOW();")[0]["n"])
        pg.query(f"DELETE FROM lanmap_sessions WHERE {others};")
        log_audit(pg, int(usr["id"]), usr["username"], "session.revoke_others", "", {"ended": n})
    from z9_account_pin import forget_others
    forget_others(req, usr["username"])
    req.send(200, {"ok": True, "ended": n})


def _route_people(req: Any) -> None:
    if signed_in(req) is not None:
        req.send(200, {"ok": True, "people": people(req.data_dir, req.settings())})


ROUTES = [
    ("GET",  "/api/v90/account",                 _route_account,         None, "signed_in"),
    ("GET",  "/api/v90/people",                  _route_people,          None, "signed_in"),
    ("POST", "/api/v90/account/profile",         _route_profile,         None, "signed_in"),
    ("POST", "/api/v90/account/password",        _route_password,        None, "signed_in"),
    ("POST", "/api/v90/account/sign-out-others", _route_sign_out_others, None, "signed_in"),
]
