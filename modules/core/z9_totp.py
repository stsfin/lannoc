"""2FA codes (TOTP, RFC 6238) of Business Mode accounts (/api/v37/totp/*)."""
from __future__ import annotations

import base64
import hashlib
import hmac
import secrets
import struct
import threading
import time
import urllib.parse
from typing import Any

from business_mode import _open_accounts, account_key, account_name, accounts_on, log_audit, SignInError
from z9_common import KeyedError, no_permission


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


def _route_totp_status(req: Any) -> None:
    saved = req.settings()
    who = req.service("caller")(req.headers)
    uname = who["username"] or (req.query("username").strip() if who["admin"] else "")
    if not uname:
        req.send(200, {"ok": True, "available": False})
        return
    req.send(200, {"ok": True, "available": accounts_on(saved), "own": bool(who["user"]),
                   **get_user_totp_status(saved, uname)})


def _change_totp(req: Any, what: str, change: Any) -> None:
    """change(saved, account name, body). Everyone may protect their own account; the account of someone else needs users:manage.
    An open browser is not enough to replace or turn off your own 2FA: that takes a current code."""
    body = req.body(allow_empty=True)
    who = req.service("caller")(req.headers)
    if not (who["admin"] or who["user"]):
        req.send(401, SignInError("Login required", "authLoginRequired").refusal())
        return
    uname = str(body.get("username") or who["username"] or "").strip()
    if not uname:  # an emergency code or an API key is nobody's account
        raise KeyedError("acctUsePin", "Sign in with your account first.")
    own = who["user"] and account_key(uname) == account_key(who["username"])
    if not (own or who["admin"] or "users:manage" in who["permissions"]):
        req.send(403, no_permission("users:manage"))
        return
    saved = req.settings()
    if not accounts_on(saved):
        raise KeyedError("totpErrNeedsAccount", "2FA protects an account. Add an account for yourself in the settings first.")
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
        with _open_accounts(saved) as db:
            log_audit(db, None, who["username"] or "admin", f"user.2fa_{what}", name)
    req.send(200, res)


def _route_totp_setup(req: Any) -> None:
    _change_totp(req, "setup", lambda cur, uname, body: setup_user_totp(cur, uname))


def _route_totp_enable(req: Any) -> None:
    _change_totp(req, "enable", lambda cur, uname, body: enable_user_totp(cur, uname, str(body.get("code") or "")))


def _route_totp_disable(req: Any) -> None:
    _change_totp(req, "disable", lambda cur, uname, body: disable_user_totp(cur, uname))


# HTTP routes (modules/core/z9_router.py)
ROUTES = [
    ("GET",  "/api/v37/totp/status",   _route_totp_status,      None),
    ("POST", "/api/v37/totp/setup",    _route_totp_setup,       None, "signed_in"),
    ("POST", "/api/v37/totp/enable",   _route_totp_enable,      None, "signed_in"),
    ("POST", "/api/v37/totp/disable",  _route_totp_disable,     None, "signed_in"),
]
