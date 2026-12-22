"""Saved widget boards: a name and the order of the widgets. There is no page that shows a board yet (docs/ROADMAP.md)."""
from __future__ import annotations

import secrets
import threading
from pathlib import Path
from typing import Any

from lannoc_common import now_iso, read_json, write_json

_LOCK = threading.Lock()
_MAX_BOARDS = 50


def _dashboards_path(data_dir: Path) -> Path:
    return data_dir / "custom_dashboards.json"


# The screens name a widget by its type (language packs: v63W_<type>); the titles here are for the API.
DEFAULT_WIDGET_CATALOG = [
    {"type": "kpi_uptime", "title": "Devices online"},
    {"type": "rmm_patch_ring", "title": "Patch level of the endpoints"},
    {"type": "open_tickets", "title": "Open tickets"},
    {"type": "top_talkers", "title": "Top talkers (NetFlow)"},
    {"type": "warranty_expiry", "title": "Warranties that end soon"},
    {"type": "finops_savings", "title": "Idle machines"},
    {"type": "sparkline_latency", "title": "Internet latency"},
    {"type": "alert_feed", "title": "Grouped alerts"},
]
_TYPES = [w["type"] for w in DEFAULT_WIDGET_CATALOG]


def _load(data_dir: Path) -> list[dict[str, Any]]:
    raw = read_json(_dashboards_path(data_dir), {})
    rows = raw.get("dashboards") if isinstance(raw, dict) else None
    return [d for d in rows if isinstance(d, dict)] if isinstance(rows, list) else []


def _widgets(value: Any) -> list[dict[str, str]]:
    """Known widgets only, each once, in the order given."""
    types = [w.get("type") for w in value if isinstance(w, dict)] if isinstance(value, list) else []
    return [{"type": x} for x in dict.fromkeys(types) if x in _TYPES]


def _gone() -> dict[str, Any]:
    return {"ok": False, "error_key": "v63ErrGone", "error": "Dashboard not found"}


def list_custom_dashboards(data_dir: Path) -> dict[str, Any]:
    boards = [{"id": d.get("id"), "name": str(d.get("name") or ""), "widgets": _widgets(d.get("widgets")), "updated_at": d.get("updated_at")} for d in _load(data_dir)]
    return {"ok": True, "catalog": DEFAULT_WIDGET_CATALOG, "dashboards": boards}


def save_custom_dashboard(data_dir: Path, payload: dict[str, Any]) -> dict[str, Any]:
    name, did = str(payload.get("name") or "").strip()[:80], str(payload.get("id") or "").strip()
    if not name:
        return {"ok": False, "error_key": "v63ErrName", "error": "Enter a name."}
    with _LOCK:
        rows = _load(data_dir)
        old = next((d for d in rows if d.get("id") == did), None)
        if did and old is None:
            return _gone()
        if old is None and len(rows) >= _MAX_BOARDS:
            return {"ok": False, "error_key": "v63ErrFull", "error": f"At most {_MAX_BOARDS} can be saved. Delete one first.", "error_params": {"n": _MAX_BOARDS}}
        widgets = payload["widgets"] if "widgets" in payload else (old or {}).get("widgets", DEFAULT_WIDGET_CATALOG[:4])
        dash = {"id": did or f"dash_{secrets.token_hex(4)}", "name": name, "widgets": _widgets(widgets), "updated_at": now_iso()}
        write_json(_dashboards_path(data_dir), {"dashboards": [d for d in rows if d.get("id") != did] + [dash]})
    return {"ok": True, "dashboard": dash}


def delete_custom_dashboard(data_dir: Path, dash_id: str) -> dict[str, Any]:
    with _LOCK:
        rows = _load(data_dir)
        left = [d for d in rows if d.get("id") != dash_id]
        if len(left) == len(rows):
            return _gone()
        write_json(_dashboards_path(data_dir), {"dashboards": left})
    return {"ok": True, "deleted": dash_id}


def _route_list(req: Any) -> None:
    req.send(200, list_custom_dashboards(req.data_dir))


def _route_save(req: Any) -> None:
    req.send_result(save_custom_dashboard(req.data_dir, req.body()))


def _route_delete(req: Any) -> None:
    req.send_result(delete_custom_dashboard(req.data_dir, str(req.body().get("id") or "")))


ROUTES = [
    ("GET",  "/api/v63/dashboards",        _route_list,   None),
    ("POST", "/api/v63/dashboards/save",   _route_save,   None),
    ("POST", "/api/v63/dashboards/delete", _route_delete, None),
]
