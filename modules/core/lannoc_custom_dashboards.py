"""Saved widget boards."""
from __future__ import annotations

import secrets
from pathlib import Path
from typing import Any

from lannoc_common import now_iso as utc_now_iso, read_json as load_json_file, write_json as atomic_write_json


def _dashboards_path(data_dir: Path) -> Path:
    return data_dir / "custom_dashboards.json"


DEFAULT_WIDGET_CATALOG = [
    {"type": "kpi_uptime", "title": "Fleet Uptime & Online KPI", "size": "sm"},
    {"type": "rmm_patch_ring", "title": "RMM Patch Compliance Ring", "size": "sm"},
    {"type": "open_tickets", "title": "Open Tickets & SLA Queue", "size": "md"},
    {"type": "top_talkers", "title": "NetFlow Top Bandwidth Talkers", "size": "md"},
    {"type": "warranty_expiry", "title": "Expiring Hardware Warranties", "size": "sm"},
    {"type": "finops_savings", "title": "FinOps Idle VM Savings Radar", "size": "sm"},
    {"type": "sparkline_latency", "title": "WAN Latency & Bufferbloat", "size": "md"},
    {"type": "alert_feed", "title": "Root-Cause Correlated Alerts", "size": "md"},
]


def list_custom_dashboards(data_dir: Path) -> dict[str, Any]:
    store = load_json_file(_dashboards_path(data_dir), {"dashboards": []})
    items = [d for d in (store.get("dashboards", []) if isinstance(store, dict) else []) if isinstance(d, dict)]
    return {"ok": True, "catalog": DEFAULT_WIDGET_CATALOG, "dashboards": items}


def save_custom_dashboard(data_dir: Path, payload: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(payload, dict):
        return {"ok": False, "error": "Invalid dashboard payload"}
    name = str(payload.get("name") or "Custom NOC Dashboard").strip()
    store = load_json_file(_dashboards_path(data_dir), {"dashboards": []})
    items = [d for d in (store.get("dashboards", []) if isinstance(store, dict) else []) if isinstance(d, dict)]
    did = str(payload.get("id") or "").strip() or f"dash_{secrets.token_hex(4)}"
    widgets = payload.get("widgets") if isinstance(payload.get("widgets"), list) else DEFAULT_WIDGET_CATALOG[:4]
    dash = {
        "id": did,
        "name": name,
        "shareable": bool(payload.get("shareable", True)),
        "widgets": widgets[:16],
        "updated_at": utc_now_iso(),
    }
    items = [d for d in items if d.get("id") != did]
    items.append(dash)
    atomic_write_json(_dashboards_path(data_dir), {"dashboards": items})
    return {"ok": True, "dashboard": dash}


def delete_custom_dashboard(data_dir: Path, dash_id: str) -> dict[str, Any]:
    store = load_json_file(_dashboards_path(data_dir), {"dashboards": []})
    items = [d for d in (store.get("dashboards", []) if isinstance(store, dict) else []) if isinstance(d, dict) and d.get("id") != dash_id]
    atomic_write_json(_dashboards_path(data_dir), {"dashboards": items})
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
