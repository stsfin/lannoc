"""Start page: the map or the MSP dashboard."""
from __future__ import annotations

from pathlib import Path
from typing import Any

from lannoc_common import now_iso, read_json as load_json_file, write_json as save_json_file


def get_home_view_config(data_dir: Path) -> dict[str, Any]:
    cfg = load_json_file(data_dir / "home_view_config.json", {})
    if not isinstance(cfg, dict):
        cfg = {}
    default_view = str(cfg.get("default_home_view") or "map").lower()
    if default_view not in ("map", "msp"):
        default_view = "map"
    return {
        "default_home_view": default_view,
        "group_overrides": cfg.get("group_overrides") if isinstance(cfg.get("group_overrides"), dict) else {},
        "updated_at": str(cfg.get("updated_at") or ""),
    }


def save_home_view_config(data_dir: Path, payload: dict[str, Any]) -> dict[str, Any]:
    cur = get_home_view_config(data_dir)
    dv = str(payload.get("default_home_view") or cur["default_home_view"]).lower()
    if dv not in ("map", "msp"):
        dv = "map"
    overrides = payload.get("group_overrides")
    if not isinstance(overrides, dict):
        overrides = cur["group_overrides"]
    cleaned_overrides = {str(k): ("msp" if str(v).lower() == "msp" else "map") for k, v in overrides.items()}
    new_cfg = {
        "default_home_view": dv,
        "group_overrides": cleaned_overrides,
        "updated_at": now_iso(),
    }
    save_json_file(data_dir / "home_view_config.json", new_cfg)
    return {"ok": True, **new_cfg}


def _route_get(req: Any) -> None:
    req.send(200, {"ok": True, **get_home_view_config(req.data_dir)})


def _route_save(req: Any) -> None:
    req.send_result(save_home_view_config(req.data_dir, req.body()))


ROUTES = [
    ("GET",  "/api/v61/home-view", _route_get,  None),
    ("POST", "/api/v61/home-view", _route_save, None),
]
