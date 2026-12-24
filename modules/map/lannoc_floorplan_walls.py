"""Walls drawn on a floor plan, and the Wi-Fi signal behind them."""
from __future__ import annotations

import math
import threading
from pathlib import Path
from typing import Any

from lannoc_common import list_full, to_float, read_json as _read_json, write_json as _write_json

_LOCK = threading.Lock()


WALL_MATERIAL_DB = {"glass": 2.0, "drywall": 3.5, "wood": 4.0, "brick": 8.0, "concrete": 12.0, "metal": 20.0}


def _walls_path(data_dir: Path) -> Path:
    return data_dir / "floorplan_walls.json"


def get_floorplan_walls(data_dir: Path, floor_key: str = "") -> dict[str, Any]:
    db = _read_json(_walls_path(data_dir), {})
    if floor_key:
        return {"ok": True, "floor_key": floor_key, "walls": db.get(floor_key) or [], "materials": WALL_MATERIAL_DB}
    return {"ok": True, "floors": db, "materials": WALL_MATERIAL_DB}


def save_floorplan_walls(data_dir: Path, floor_key: str, walls: list[dict[str, Any]]) -> dict[str, Any]:
    fk = str(floor_key or "default").strip()
    if len(fk) > 120:
        return {"ok": False, "error": "floor_key: at most 120 characters"}
    clean = []
    for w in (walls if isinstance(walls, list) else [])[:200]:
        if not isinstance(w, dict):
            continue
        mat = str(w.get("material") or "").lower()
        mat = mat if mat in WALL_MATERIAL_DB else "drywall"
        pos = {k: to_float(w.get(k) or 0) for k in ("x1", "y1", "x2", "y2")}
        if None in pos.values():
            continue
        loss = to_float(w.get("loss_db"))
        clean.append({**pos, "material": mat, "loss_db": WALL_MATERIAL_DB[mat] if loss is None else min(100.0, max(0.0, loss))})
    with _LOCK:
        db = _read_json(_walls_path(data_dir), {})
        if not isinstance(db, dict):
            db = {}
        if fk not in db and len(db) >= 200:
            raise list_full(200)
        db[fk] = clean
        _write_json(_walls_path(data_dir), db)
    return {"ok": True, "floor_key": fk, "wall_count": len(clean)}


def _seg_intersect(ax: float, ay: float, bx: float, by: float, cx: float, cy: float, dx: float, dy: float) -> bool:
    def ccw(p1x: float, p1y: float, p2x: float, p2y: float, p3x: float, p3y: float) -> bool:
        return (p3y - p1y) * (p2x - p1x) > (p2y - p1y) * (p3x - p1x)
    return (ccw(ax, ay, cx, cy, dx, dy) != ccw(bx, by, cx, cy, dx, dy)) and (ccw(ax, ay, bx, by, cx, cy) != ccw(ax, ay, bx, by, dx, dy))


def simulate_rf_signal_dbm(
    ap_x: float, ap_y: float, pt_x: float, pt_y: float,
    walls: list[dict[str, Any]], tx_dbm: float = -30.0, px_per_meter: float = 20.0,
) -> dict[str, Any]:
    dist_m = max(0.5, math.hypot(pt_x - ap_x, pt_y - ap_y) / max(1.0, px_per_meter))
    fspl = 20.0 * math.log10(dist_m)
    wall_loss = 0.0
    walls_crossed = 0
    for w in walls:
        if _seg_intersect(ap_x, ap_y, pt_x, pt_y, w["x1"], w["y1"], w["x2"], w["y2"]):
            wall_loss += float(w.get("loss_db", 3.5))
            walls_crossed += 1
    rssi = round(tx_dbm - fspl - wall_loss, 1)
    return {"rssi_dbm": rssi, "distance_m": round(dist_m, 2), "walls_crossed": walls_crossed, "wall_loss_db": round(wall_loss, 1)}


def _route_walls(req: Any) -> None:
    req.send(200, get_floorplan_walls(req.data_dir, floor_key=req.query("floor")))


def _route_save(req: Any) -> None:
    body = req.body()
    req.send_result(save_floorplan_walls(req.data_dir, str(body.get("floor_key") or "default"), body.get("walls") or []))


ROUTES = [
    ("GET", "/api/v60/walls",      _route_walls, "map"),
    ("POST", "/api/v60/walls/save", _route_save, "map"),
]
