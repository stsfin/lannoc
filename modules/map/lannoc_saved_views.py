"""Saved views of the map (/api/noc/saved-views)."""
from __future__ import annotations

import secrets
import threading
from pathlib import Path
from typing import Any

from lannoc_common import number_between, read_json as _read_json, write_json as _write_json

_VIEWS_LOCK = threading.Lock()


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
            "kioskSeconds": int(number_between("kioskSeconds", v.get("kioskSeconds") or 15, 1, 86400)),
        })
    _write_json(data_dir / "saved_views.json", cleaned)
    return cleaned


def add_saved_view(data_dir: Path, view: dict[str, Any]) -> list[dict[str, Any]]:
    with _VIEWS_LOCK:
        return save_saved_views(data_dir, [*get_saved_views(data_dir), {**view, "id": ""}])


def delete_saved_view(data_dir: Path, view_id: str) -> list[dict[str, Any]]:
    with _VIEWS_LOCK:
        return save_saved_views(data_dir, [v for v in get_saved_views(data_dir) if isinstance(v, dict) and v.get("id") != view_id])


def route_views_get(req: Any) -> None:
    req.send(200, {"ok": True, "views": get_saved_views(req.data_dir)})


def route_views_save(req: Any) -> None:
    body = req.body(allow_empty=True)
    if body.get("action") == "add":
        views = add_saved_view(req.data_dir, body.get("view") if isinstance(body.get("view"), dict) else {})
    elif body.get("action") == "delete":
        views = delete_saved_view(req.data_dir, str(body.get("id") or ""))
    else:
        with _VIEWS_LOCK:
            views = save_saved_views(req.data_dir, list(body.get("views") or []))
    req.send(200, {"ok": True, "views": views})


# HTTP routes (modules/core/lannoc_router.py)
ROUTES = [
    ("GET", "/api/noc/saved-views", route_views_get, None),
    ("POST", "/api/noc/saved-views", route_views_save, None),
]
