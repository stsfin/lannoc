"""Guest links (/api/noc/guest*): somebody opens the map without signing in, to look only. Only the hash of a link is kept."""
from __future__ import annotations

import hashlib
import secrets
import threading
import time
from pathlib import Path
from typing import Any

from lannoc_common import KeyedError, now_iso as _now_iso, number_between, read_json as _read_json, write_json as _write_json

_TOKENS_LOCK = threading.Lock()
_USED_EVERY_SEC = 300  # how often the last use of a guest link is saved


def list_guest_tokens(data_dir: Path) -> list[dict[str, Any]]:
    rows = _read_json(data_dir / "guest_tokens.json", [])
    return rows if isinstance(rows, list) else []


def create_guest_token(data_dir: Path, label: str = "Read-Only Guest", days: Any = 0) -> dict[str, Any]:
    """A new link. It ends after so many days, or never with 0."""
    days = number_between("days", days or 0, 0, 3650)
    tok = secrets.token_urlsafe(24)
    entry = {
        "id": secrets.token_hex(4),
        "label": str(label or "Read-Only Guest"),
        "tokenHash": hashlib.sha256(tok.encode("utf-8")).hexdigest(),
        "preview": tok[:6] + "..." + tok[-4:],
        "createdAt": _now_iso(),
        "endsTs": int(time.time() + days * 86400) if days else 0,
        "usedTs": 0,
    }
    with _TOKENS_LOCK:
        _write_json(data_dir / "guest_tokens.json", [*list_guest_tokens(data_dir), entry])
    return {"ok": True, "token": tok, "entry": _shown(entry)}


def _ended(entry: dict[str, Any]) -> bool:
    return bool(entry.get("endsTs")) and time.time() >= entry["endsTs"]


def _shown(entry: dict[str, Any]) -> dict[str, Any]:
    return {**{k: x for k, x in entry.items() if k != "tokenHash"}, "ended": _ended(entry)}


def revoke_guest_token(data_dir: Path, token_id: str) -> dict[str, Any]:
    with _TOKENS_LOCK:
        _write_json(data_dir / "guest_tokens.json", [t for t in list_guest_tokens(data_dir) if t.get("id") != token_id])
    return {"ok": True}


def is_valid_guest_token(data_dir: Path, raw_token: str) -> bool:
    if not raw_token:
        return False
    th = hashlib.sha256(raw_token.encode("utf-8")).hexdigest()
    entry = next((t for t in list_guest_tokens(data_dir) if t.get("tokenHash") == th), None)
    if not entry or _ended(entry):
        return False
    if time.time() - (entry.get("usedTs") or 0) >= _USED_EVERY_SEC:
        _mark_used(data_dir, th)
    return True


def _mark_used(data_dir: Path, token_hash: str) -> None:
    try:
        with _TOKENS_LOCK:
            tokens = list_guest_tokens(data_dir)
            for t in tokens:
                if t.get("tokenHash") == token_hash:
                    t["usedTs"] = int(time.time())
                    _write_json(data_dir / "guest_tokens.json", tokens)
    except (OSError, KeyedError):  # the link works although the time could not be saved
        pass


def route_tokens_list(req: Any) -> None:
    req.send(200, {"ok": True, "tokens": [_shown(t) for t in list_guest_tokens(req.data_dir)]})


def route_tokens_post(req: Any) -> None:
    body = req.body(allow_empty=True)
    if body.get("action") == "revoke":
        res = revoke_guest_token(req.data_dir, str(body.get("id") or ""))
    else:
        res = create_guest_token(req.data_dir, str(body.get("label") or "Read-Only Guest"), body.get("days"))
    req.send(200, res)


def route_guest_check(req: Any) -> None:
    tok = req.query("guest", req.headers.get("X-Guest-Token") or "")
    req.send(200, {"ok": True, "readOnly": is_valid_guest_token(req.data_dir, tok)})


# HTTP routes (modules/core/lannoc_router.py)
ROUTES = [
    ("GET", "/api/noc/guest/check", route_guest_check, None),  # answers without sign-in: opens a share link
    ("GET", "/api/noc/guest-tokens", route_tokens_list, None),
    ("POST", "/api/noc/guest-tokens", route_tokens_post, None),
]
