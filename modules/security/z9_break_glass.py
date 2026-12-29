"""Local-only break-glass emergency sign-in for when single sign-on or the database of the accounts is down, or a password is forgotten.

A break-glass token can NEVER be created over HTTP — only locally on the server host via:
    python3 serve_map.py --break-glass     (the installed Windows program: LAN-NOC.exe --break-glass)

Only its SHA-256 hash is stored in DATA_DIR/.break_glass.json (0600). It works once, expires after
its short TTL (default 15 minutes), writes an audit entry, and triggers a security alert on use.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import os
import secrets
import sys
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from z9_common import append_audit, now_iso

_LOCK = threading.Lock()
_FILENAME = ".break_glass.json"
DEFAULT_TTL_MINUTES = 15


def _bg_path(data_dir: Path) -> Path:
    return Path(data_dir) / _FILENAME


def _sha256_hex(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def ttl_from_args(args: list[str]) -> int:
    """The minutes after --ttl on a command line."""
    try:
        return int(args[args.index("--ttl") + 1])
    except (ValueError, IndexError):
        return DEFAULT_TTL_MINUTES


def issue_break_glass_token(data_dir: Path, ttl_minutes: int = DEFAULT_TTL_MINUTES, note: str = "") -> dict[str, Any]:
    """Create a single-use short-lived break-glass token on local disk (stores SHA-256 hash only)."""
    ttl = max(1, min(60, int(ttl_minutes or DEFAULT_TTL_MINUTES)))
    raw = "bg_" + secrets.token_urlsafe(24)
    now = time.time()
    exp = now + ttl * 60
    rec = {
        "token_hash": _sha256_hex(raw),
        "created_at": now_iso(),
        "expires_at": exp,
        "expires_iso": datetime.fromtimestamp(exp, tz=timezone.utc).isoformat().replace("+00:00", "Z"),
        "note": str(note or "").strip()[:160],
    }
    p = _bg_path(data_dir)
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".json.tmp")
    with _LOCK:
        tmp.write_text(json.dumps(rec, indent=2), encoding="utf-8")
        try:
            os.chmod(tmp, 0o600)
        except OSError:
            pass
        os.replace(tmp, p)
        try:
            os.chmod(p, 0o600)
        except OSError:
            pass
    append_audit(data_dir, "break_glass_issued", actor="local-cli", detail=f"ttl={ttl}m")
    return {"token": raw, "expires_at": rec["expires_iso"], "ttl_minutes": ttl}


def code_waiting(data_dir: Path) -> bool:
    """Is there a code that nobody has used yet and that still works? The sign-in windows offer the field only then."""
    try:
        return float(json.loads(_bg_path(data_dir).read_text(encoding="utf-8"))["expires_at"]) > time.time()
    except (OSError, ValueError, KeyError, TypeError):
        return False


def redeem_break_glass_token(data_dir: Path, raw_token: str, client_ip: str = "") -> bool:
    """Validate and immediately consume a one-time break-glass token."""
    cand = str(raw_token or "").strip()
    if not cand or not cand.startswith("bg_"):
        return False
    p = _bg_path(data_dir)
    with _LOCK:
        if not p.is_file():
            return False
        try:
            rec = json.loads(p.read_text(encoding="utf-8"))
        except Exception:
            return False
        if not isinstance(rec, dict):
            return False
        exp = float(rec.get("expires_at") or 0)
        if exp <= time.time():
            try:
                p.unlink(missing_ok=True)
            except OSError:
                pass
            return False
        expected = str(rec.get("token_hash") or "")
        if not expected or not hmac.compare_digest(_sha256_hex(cand), expected):
            return False
        try:
            p.unlink(missing_ok=True)
        except OSError:
            pass
    append_audit(data_dir, "break_glass_redeemed", actor="break-glass", detail=f"ip={client_ip or 'unknown'}")
    return True


def _route_break_glass(req: Any) -> None:
    si = req.service("sign_in")
    throttle = si["throttle"]
    key = f"break_glass:{req.http._client_key()}"
    wait = throttle.begin(key)
    if wait:
        req.send(429, {"ok": False, "error_key": "authTooManyAttempts", "error_params": {"s": wait},
                       "error": f"Too many attempts. Try again in {wait} s.", "retryAfterSec": wait})
        return
    body = req.body()
    raw = str(body.get("token") or "").strip()
    client_ip = req.http.client_address[0] if getattr(req.http, "client_address", None) else ""
    if not redeem_break_glass_token(req.data_dir, raw, client_ip=client_ip):
        req.send(401, {"ok": False, "error_key": "bgErr", "error": "This code is wrong, used or expired. Make a new one on the server."})
        return
    throttle.success(key)
    tok = si["auth"].issue_token()
    req.http._set_session_cookie(tok)
    try:
        notify = req.alert_callback()
        if notify:
            notify("break_glass_used", f"break-glass-{int(time.time())}",  # each use is told, also a second one the same day
                   "Break-Glass Sign-In",
                   f"Emergency break-glass administrator session redeemed from {client_ip or 'unknown'}", now_iso())
    except Exception as exc:  # the sign-in must work even when the alert does not
        print(f"[break-glass] the alert could not be sent: {exc}", file=sys.stderr, flush=True)
    from business_mode import database_down
    req.send(200, {"ok": True, "token": tok, "breakGlass": True, "databaseDown": database_down(req.settings())})


ROUTES = [
    ("POST", "/api/auth/break-glass", _route_break_glass, None),
]
