"""Saved map views and read-only guest share tokens."""
from __future__ import annotations

import hashlib
import secrets
from pathlib import Path
from typing import Any

from lannoc_common import now_iso as _now_iso, read_json as _read_json, write_json as _write_json


def get_saved_views(data_dir: Path) -> list[dict[str, Any]]:
    rows = _read_json(data_dir / "saved_views.json", [])
    return rows if isinstance(rows, list) else []


def save_saved_views(data_dir: Path, views: list[dict[str, Any]]) -> list[dict[str, Any]]:
    cleaned: list[dict[str, Any]] = []
    for v in views or []:
        if not isinstance(v, dict):
            continue
        cleaned.append({
            "id": str(v.get("id") or secrets.token_hex(4)),
            "name": str(v.get("name") or "View"),
            "search": str(v.get("search") or ""),
            "category": str(v.get("category") or ""),
            "room": str(v.get("room") or ""),
            "layout": str(v.get("layout") or ""),
            "kioskSeconds": int(v.get("kioskSeconds") or 15),
        })
    _write_json(data_dir / "saved_views.json", cleaned)
    return cleaned


def list_guest_tokens(data_dir: Path) -> list[dict[str, Any]]:
    rows = _read_json(data_dir / "guest_tokens.json", [])
    return rows if isinstance(rows, list) else []


def create_guest_token(data_dir: Path, label: str = "Read-Only Guest") -> dict[str, Any]:
    tokens = list_guest_tokens(data_dir)
    tok = secrets.token_urlsafe(24)
    entry = {
        "id": secrets.token_hex(4),
        "label": str(label or "Read-Only Guest"),
        "tokenHash": hashlib.sha256(tok.encode("utf-8")).hexdigest(),
        "preview": tok[:6] + "..." + tok[-4:],
        "createdAt": _now_iso(),
    }
    tokens.append(entry)
    _write_json(data_dir / "guest_tokens.json", tokens)
    return {"ok": True, "token": tok, "entry": entry}


def revoke_guest_token(data_dir: Path, token_id: str) -> dict[str, Any]:
    tokens = [t for t in list_guest_tokens(data_dir) if t.get("id") != token_id]
    _write_json(data_dir / "guest_tokens.json", tokens)
    return {"ok": True}


def is_valid_guest_token(data_dir: Path, raw_token: str) -> bool:
    if not raw_token:
        return False
    th = hashlib.sha256(raw_token.encode("utf-8")).hexdigest()
    return any(t.get("tokenHash") == th for t in list_guest_tokens(data_dir))


# ── HTTP routes (served through modules/core/lannoc_router.py) ──────────────

def route_views_get(req: Any) -> None:
    req.send(200, {"ok": True, "views": get_saved_views(req.data_dir)})


def route_views_save(req: Any) -> None:
    body = req.body(allow_empty=True)
    req.send(200, {"ok": True, "views": save_saved_views(req.data_dir, list(body.get("views") or []))})


def route_tokens_list(req: Any) -> None:
    req.send(200, {"ok": True, "tokens": list_guest_tokens(req.data_dir)})


def route_tokens_post(req: Any) -> None:
    body = req.body(allow_empty=True)
    if body.get("action") == "revoke":
        res = revoke_guest_token(req.data_dir, str(body.get("id") or ""))
    else:
        res = create_guest_token(req.data_dir, str(body.get("label") or "Read-Only Guest"))
    req.send(200, res)


def route_guest_check(req: Any) -> None:
    tok = req.query("guest", req.headers.get("X-Guest-Token") or "")
    req.send(200, {"ok": True, "readOnly": is_valid_guest_token(req.data_dir, tok)})


ROUTES = [
    ("GET", "/api/noc/guest/check", route_guest_check, None),  # answers without sign-in: opens a share link
    ("GET", "/api/noc/saved-views", route_views_get, None),
    ("POST", "/api/noc/saved-views", route_views_save, None),
    ("GET", "/api/noc/guest-tokens", route_tokens_list, None),
    ("POST", "/api/noc/guest-tokens", route_tokens_post, None),
]
