"""The PIN of an account: a quick way to open a locked page and to confirm risky actions, never a password for everywhere.

It works only in a browser where the account has signed in fully. Such a browser has a cookie with a random secret, and the hash of
it is stored here next to the PIN, in account_pins.json. After 5 wrong PINs, 30 days, a new password or a sign-out everywhere the
browser is a stranger again. In a new browser the PIN works only together with a "yes" on the paired phone. The page inside
Z9 Companion is on that phone already, so the app makes it known by itself.

The file is in no backup and not in the copy for a standby server: a PIN is short, so its hash would be found out quickly."""
from __future__ import annotations

import hashlib
import secrets
import threading
import time
from pathlib import Path
from typing import Any

import z9_android_companion as companion
from business_mode import (_hash_password, _open_accounts, _verify_password, account_key, accounts_on, get_session_user, log_audit,
                           logout_session, open_session)
from pg_client import sql_lit
from z9_common import KeyedError, caller_address, load_json, read_json, write_json
from z9_my_account import check_own_password, is_sso, signed_in
from z9_pin_move import after_sign_in

FILE = "account_pins.json"
COOKIE = "z9_browser"
KNOWN_SEC = 30 * 86400
TRIES = 5
MAX_BROWSERS = 20  # of one account; the oldest one goes
_LOCK = threading.Lock()


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _token(req: Any) -> str:
    return str(req.headers.get("X-Z9-Token") or "")


def _change(data_dir: Path, change: Any) -> Any:
    """change gets the accounts of the file, by account_key: {"pin": hash, "browsers": [...]}."""
    with _LOCK:
        rows = load_json(Path(data_dir) / FILE, {}, dict)
        before = repr(rows)
        out = change(rows)
        if repr(rows) != before:
            write_json(Path(data_dir) / FILE, rows)
        return out


def _account(saved: dict[str, Any], key: str) -> dict[str, Any] | None:
    with _open_accounts(saved) as pg:
        users = pg.query("SELECT id, username, display_name, password_hash, is_active, oidc_sub FROM lanmap_users;")
    return next((u for u in users if account_key(u["username"]) == key and u["is_active"]), None)


def _until(saved: dict[str, Any], user: dict[str, Any], browser: dict[str, Any]) -> float:
    """With single sign-on only as long as a session lasts: an account that was closed there must not go on here."""
    hours = int((saved.get("businessMode") or {}).get("sessionTtlHours") or 24)
    return float(browser["since"]) + (min(KNOWN_SEC, hours * 3600) if is_sso(user) else KNOWN_SEC)


def _drop_browser(rows: dict[str, Any], secret: str) -> None:
    for row in rows.values():
        row["browsers"] = [b for b in row["browsers"] if b["id"] != _sha(secret)]


def here(req: Any) -> dict[str, Any] | None:
    """The account whose PIN this browser may use: {"key", "user", "until"}."""
    secret = req.http._cookie_token(COOKIE)
    if not secret:
        return None
    for key, row in read_json(req.data_dir / FILE, {}, dict).items():
        for b in row["browsers"]:
            if b["id"] != _sha(secret):
                continue
            saved = req.settings()
            user = _account(saved, key) if accounts_on(saved) else None
            if b.get("phone") and not companion.is_paired(req.data_dir, b["phone"]):
                return None
            if user and b["password"] == _sha(user["password_hash"]) and b["wrong"] < TRIES and time.time() < _until(saved, user, b):
                return {"key": key, "user": user, "until": _until(saved, user, b)}
            return None
    return None


def for_sign_in(req: Any) -> dict[str, Any]:
    """What the sign-in page has to know, before anybody has signed in."""
    try:
        known = here(req)
    except Exception as exc:  # the database is down: the page still has to open
        req.service("log")(f"The PIN of an account cannot be checked: {exc}")
        known = None
    return {"pinFor": {"username": known["user"]["username"], "displayName": known["user"]["display_name"] or known["user"]["username"]} if known else None,
            "phoneSignIn": bool(read_json(req.data_dir / FILE, {}, dict)) and companion.has_phones(req.data_dir)}


def remember(req: Any, saved: dict[str, Any], token: str) -> None:
    """After a full sign-in: this browser now belongs to that account, and to nobody who used it before."""
    try:
        name = (get_session_user(saved, token) or {}).get("username")
        user = _account(saved, account_key(name)) if name else None
        old, new = req.http._cookie_token(COOKIE), secrets.token_urlsafe(32)

        def change(rows: dict[str, Any]) -> bool:
            _drop_browser(rows, old)
            row = rows.get(account_key(name)) if user else None
            if not row:
                return False
            row["browsers"] = [b for b in row["browsers"] if time.time() - b["since"] < KNOWN_SEC][-MAX_BROWSERS + 1:]
            row["browsers"].append({"id": _sha(new), "since": int(time.time()), "password": _sha(user["password_hash"]), "session": _sha(token), "wrong": 0})
            return True
        if _change(req.data_dir, change):
            req.http._set_browser_cookie(COOKIE, new, KNOWN_SEC)
        elif old:
            req.http._set_browser_cookie(COOKIE, "", 0)
    except Exception as exc:  # the sign-in itself was right
        req.service("log")(f"This browser is not remembered for the PIN: {exc}")
    after_sign_in(req, saved, token)


def for_phone(req: Any, dev: dict[str, Any]) -> str:
    """The cookie that makes the page inside Z9 Companion a known browser of the account that paired the phone, or "" when it has
    to sign in with its password. Wrong PINs count on, so that asking again gives no new tries."""
    saved, key, new = req.settings(), account_key(str(dev.get("actor") or "")), secrets.token_urlsafe(32)
    user = _account(saved, key) if accounts_on(saved) else None
    if not user or is_sso(user):
        return ""

    def change(rows: dict[str, Any]) -> bool:
        row = rows.get(key)
        if not row:
            return False
        fresh = [b for b in row["browsers"] if time.time() - b["since"] < KNOWN_SEC]
        wrong = max((b["wrong"] for b in fresh if b.get("phone") == dev["id"]), default=0)
        if wrong >= TRIES:
            return False
        row["browsers"] = [b for b in fresh if b.get("phone") != dev["id"]][-MAX_BROWSERS + 1:]
        row["browsers"].append({"id": _sha(new), "since": int(time.time()), "password": _sha(user["password_hash"]), "session": "",
                                "wrong": wrong, "phone": dev["id"]})
        return True
    return req.http._browser_cookie(COOKIE, new, KNOWN_SEC) if _change(req.data_dir, change) else ""


def forget_browser(req: Any) -> None:
    """After a sign-out. Locking the page keeps it."""
    secret = req.http._cookie_token(COOKIE)
    if secret:
        _change(req.data_dir, lambda rows: _drop_browser(rows, secret))
        req.http._set_browser_cookie(COOKIE, "", 0)


def forget_others(req: Any, name: str) -> None:
    keep = _sha(req.http._cookie_token(COOKIE))

    def change(rows: dict[str, Any]) -> None:
        if account_key(name) in rows:
            row = rows[account_key(name)]
            row["browsers"] = [b for b in row["browsers"] if b["id"] == keep]
    _change(req.data_dir, change)


def new_password(req: Any, saved: dict[str, Any], name: str) -> None:
    """The own password was changed in this browser, which stays signed in: it stays known too. For all others the old one is gone."""
    user, mine = _account(saved, account_key(name)), _sha(req.http._cookie_token(COOKIE))

    def change(rows: dict[str, Any]) -> None:
        for b in rows.get(account_key(name), {}).get("browsers", []):
            if user and b["id"] == mine:
                b["password"] = _sha(user["password_hash"])
    _change(req.data_dir, change)


def forget_session(data_dir: Path, prefix: str) -> None:
    """An administrator ended this sign-in: the PIN must not open it again."""
    def change(rows: dict[str, Any]) -> None:
        for row in rows.values():
            row["browsers"] = [b for b in row["browsers"] if not b["session"].startswith(prefix)]
    if prefix:
        _change(data_dir, change)


def forget_account(data_dir: Path, name: str) -> None:
    _change(data_dir, lambda rows: rows.pop(account_key(name), None))


def _wrong(left: int) -> KeyedError:
    if left > 0:
        return KeyedError("pinErrWrong", f"Wrong PIN. Tries left: {left}", {"n": left})
    return KeyedError("pinErrUsedUp", "Too many wrong PINs. Sign in with your password again.")


def check_here(req: Any, known: dict[str, Any], pin: Any) -> None:
    """Raises unless this is the PIN of the account that this browser knows. The try counts before it is checked, so many at the
    same moment cannot all slip through."""
    mine = _sha(req.http._cookie_token(COOKIE))

    def begin(rows: dict[str, Any]) -> tuple[str, int]:
        row = rows.get(known["key"]) or {"pin": "", "browsers": []}
        b = next((b for b in row["browsers"] if b["id"] == mine), None)
        if not b or b["wrong"] >= TRIES:
            return "", 0
        b["wrong"] += 1
        return row["pin"], TRIES - b["wrong"]
    pin_hash, left = _change(req.data_dir, begin)
    if not pin_hash or not _verify_password(str(pin or ""), pin_hash):
        raise _wrong(left)

    def good(rows: dict[str, Any]) -> None:
        for b in rows.get(known["key"], {}).get("browsers", []):
            if b["id"] == mine:
                b["wrong"] = 0
    _change(req.data_dir, good)


def own_pin(req: Any) -> dict[str, Any] | None:
    """here(), when it is also the account that is signed in: for confirming an action."""
    usr = get_session_user(req.settings(), _token(req))
    known = here(req) if usr else None
    return known if known and known["key"] == account_key(usr["username"]) else None


def confirm_with(req: Any) -> str:
    """What the person who asks types to confirm a risky action: "pin" (their own), "password" (of their account), "admin" (the Admin
    PIN, for who is signed in with it), or "" when there is nothing: with single sign-on, or after an emergency code."""
    if own_pin(req):
        return "pin"
    saved = req.settings()
    usr = get_session_user(saved, _token(req))
    if not usr:
        return "admin" if req.service("is_pin_enabled") else ""
    user = _account(saved, account_key(usr["username"]))
    return "password" if user and not is_sso(user) else ""


def checked_pin(req: Any, value: Any) -> str:
    shortest, longest = req.service("sign_in")["pin_length"]
    pin = str(value or "")
    if len(pin) < shortest:
        raise KeyedError("pinErrShort", f"The PIN needs at least {shortest} characters.", {"n": shortest})
    if len(pin) > longest or pin != pin.strip():
        raise KeyedError("pinErrBad", "The PIN is too long, or starts or ends with a space.")
    return pin


def save_pin(data_dir: Path, name: str, pin: str) -> None:
    pin_hash = _hash_password(pin)

    def change(rows: dict[str, Any]) -> None:
        rows.setdefault(account_key(name), {"browsers": []})["pin"] = pin_hash
    _change(data_dir, change)


def has_pin(data_dir: Path, name: str) -> bool:
    return account_key(name) in read_json(Path(data_dir) / FILE, {}, dict)


def for_account(req: Any, name: str) -> dict[str, Any]:
    known = own_pin(req)
    return {"set": has_pin(req.data_dir, name), "here": bool(known),
            "until": int(known["until"]) if known else 0, "min": req.service("sign_in")["pin_length"][0]}


def _caller(req: Any) -> tuple[str, str]:
    return (req.http.client_address[0] if req.http.client_address else ""), str(req.headers.get("User-Agent") or "")


def _route_set(req: Any) -> None:
    usr = signed_in(req)
    if usr is None:
        return
    body, saved, name = req.body(), req.settings(), usr["username"]
    if not name:
        raise KeyedError("acctUsePin", "Sign in with your account first.")
    if body.get("remove") is True:
        forget_account(req.data_dir, name)
    else:
        pin = checked_pin(req, body.get("newPin"))
        user = _account(saved, account_key(name))
        if is_sso(user):  # it has no password here
            if not req.require_step_up(body, "Confirm with single sign-on, a passkey or the PIN, and try again.", "commonStepUpNeeded")[0]:
                return
        else:
            check_own_password(req, saved, name, body.get("currentPassword"))
        save_pin(req.data_dir, name, pin)
        if not own_pin(req):
            remember(req, saved, _token(req))
    with _open_accounts(saved) as pg:
        log_audit(pg, int(usr["id"]), name, "pin.remove" if body.get("remove") is True else "pin.set", "", {})
    req.send(200, {"ok": True})


def _route_phone(req: Any) -> None:
    """The first step without a password: the phone of the account is asked. The answer is the same for a name that does not exist."""
    throttle, key = req.service("sign_in")["throttle"], f"login-phone:{req.http._client_key()}"
    wait = throttle.begin(key)
    if wait:
        raise KeyedError("authTooManyAttempts", f"Too many attempts. Try again in {wait} s.", {"s": wait})
    saved, typed = req.settings(), str(req.body().get("username") or "").strip()
    if not typed:
        raise KeyedError("pinErrNeedName", "Enter your username or email address first.")
    ch, name = None, ""
    if accounts_on(saved):
        from business_mode import account_name
        name = account_name(saved, typed)
        user = _account(saved, account_key(name)) if name else None
        if user and not is_sso(user) and account_key(name) in read_json(req.data_dir / FILE, {}, dict):
            ip, agent = _caller(req)
            ch = companion.create_sign_in_approval(req.data_dir, saved, user["username"], ip_addr=caller_address(req.headers, ip), user_agent=agent, no_password=True)
    req.send(200, {"ok": True, "signInApproval": ch or companion.pretend_sign_in_approval()})


def _route_open(req: Any) -> None:
    """A session for the PIN: in a browser that knows the account, or after its phone has said yes."""
    body, saved = req.body(), req.settings()
    approval, secret = str(body.get("approvalId") or ""), str(body.get("approvalSecret") or "")
    ip, agent = _caller(req)
    if approval:
        name, left = companion.try_sign_in_approval(approval, secret)
        user = _account(saved, account_key(name)) if name else None
        row = read_json(req.data_dir / FILE, {}, dict).get(account_key(name)) if user else None
        if not user or not row:
            raise KeyedError("signInErrApprovalInvalid", "Sign-in approval expired or was not confirmed.")
        if not _verify_password(str(body.get("pin") or ""), row["pin"]):
            raise _wrong(left)
        if not companion.consume_sign_in_approval(approval, secret, name):
            raise KeyedError("signInErrApprovalInvalid", "Sign-in approval expired or was not confirmed.")
        res = open_session(saved, user, "auth.login_phone_pin", ip_addr=ip, user_agent=agent)
        req.service("sign_in")["throttle"].success(f"login-phone:{req.http._client_key()}")
        remember(req, saved, res["token"])
    else:
        known = here(req)
        if not known:
            raise KeyedError("pinErrUnknown", "This browser does not know you any more. Sign in with your password.")
        check_here(req, known, body.get("pin"))
        res = open_session(saved, known["user"], "auth.login_pin", ip_addr=ip, user_agent=agent)
        mine = _sha(req.http._cookie_token(COOKIE))

        def change(rows: dict[str, Any]) -> None:
            for b in rows.get(known["key"], {}).get("browsers", []):
                if b["id"] == mine:
                    b["session"] = _sha(res["token"])
        _change(req.data_dir, change)
    req.send(200, res)


def _route_page(req: Any) -> None:
    """Lets the page inside Z9 Companion ask for the PIN only: the paired phone is the other half of the sign-in."""
    dev = companion.authenticate_device(req.data_dir, req.settings(), str(req.headers.get("Authorization") or ""))
    if not dev:
        req.send(401, {"ok": False, "error": "This phone is no longer paired with the server."})
        return
    req.send(200, {"ok": True, "cookie": for_phone(req, dev)})


def _route_lock(req: Any) -> None:
    """Ends the session and keeps the browser known, so that the PIN opens it again."""
    logout_session(req.settings(), _token(req))
    req.http._set_session_cookie("")
    req.send(200, {"ok": True})


ROUTES = [
    ("POST", "/api/v90/account/pin",           _route_set,   None, "signed_in"),
    ("POST", "/api/v90/account/lock",          _route_lock,  None, "signed_in"),
    ("POST", "/api/v34/business/login/phone",  _route_phone, None),
    ("POST", "/api/v34/business/login/pin",    _route_open,  None),
    ("POST", "/api/v64/android-companion/page", _route_page, None, "public"),  # it checks the token of the phone
]
