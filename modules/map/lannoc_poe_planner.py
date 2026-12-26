"""The PoE planner (/api/v46/poe): what the devices on a switch draw beside what it can give."""
from __future__ import annotations

import uuid
from pathlib import Path
from typing import Any, Dict

from lannoc_common import read_json as _read_json, write_json as _write_json
from lannoc_disk_health import _opt_number


def _poe_file(data_dir: Path) -> Path:
    return data_dir / "v46_poe_planner.json"


_POE_CLASS_WATTS = {"802.3af": 15.4, "802.3at": 30.0, "802.3bt-60": 60.0, "802.3bt-90": 90.0}


def get_poe_planner(data_dir: Path) -> Dict[str, Any]:
    switches = _read_json(_poe_file(data_dir), [])
    if not isinstance(switches, list):
        switches = []
    enriched = []
    for sw in switches:
        item = dict(sw)
        budget = float(item.get("budgetWatts") or 120.0)
        devs = item.get("devices") or []
        used = round(sum(float(d.get("watts") or 0) for d in devs), 1)
        pct = round((used / budget) * 100, 1) if budget > 0 else 0.0
        item["usedWatts"] = used
        item["remainingWatts"] = round(budget - used, 1)
        item["utilizationPct"] = pct
        for gone in ("ambientTempC", "maxTempC"):  # a guessed temperature was shown from these
            item.pop(gone, None)
        item["warning"] = pct >= 80.0
        enriched.append(item)
    return {"ok": True, "switches": enriched}


def save_poe_switch(data_dir: Path, payload: Dict[str, Any]) -> Dict[str, Any]:
    switches = _read_json(_poe_file(data_dir), [])
    if not isinstance(switches, list):
        switches = []
    action = str(payload.get("action") or "save_switch")
    if action == "add_device":
        sw_id = str(payload.get("switchId") or "")
        for sw in switches:
            if sw.get("id") == sw_id:
                devs = list(sw.get("devices") or [])
                cls = str(payload.get("poeClass") or "802.3at")
                watts = float(payload.get("watts") or _POE_CLASS_WATTS.get(cls, 15.4))
                devs.append({
                    "id": f"pd-{uuid.uuid4().hex[:6]}",
                    "name": str(payload.get("name") or "PoE Device")[:48],
                    "poeClass": cls,
                    "watts": watts,
                })
                sw["devices"] = devs
                break
        _write_json(_poe_file(data_dir), switches)
        return get_poe_planner(data_dir)
    if action == "del_device":
        sw_id = str(payload.get("switchId") or "")
        dev_id = str(payload.get("deviceId") or "")
        for sw in switches:
            if sw.get("id") == sw_id:
                sw["devices"] = [d for d in (sw.get("devices") or []) if d.get("id") != dev_id]
        _write_json(_poe_file(data_dir), switches)
        return get_poe_planner(data_dir)
    if action == "del_switch":
        sw_id = str(payload.get("switchId") or "")
        switches = [s for s in switches if s.get("id") != sw_id]
        _write_json(_poe_file(data_dir), switches)
        return get_poe_planner(data_dir)

    name = str(payload.get("name") or "").strip()
    if not name:
        return {"ok": False, "error_key": "errEnterName", "error": "Enter a name."}
    budget = _opt_number(payload.get("budgetWatts"))
    if not budget or budget <= 0:
        return {"ok": False, "error_key": "v46PoeBudgetErr", "error": "Enter the switch's PoE budget in watts."}
    sid = str(payload.get("id") or "").strip() or f"psw-{uuid.uuid4().hex[:8]}"
    prev = next((s for s in switches if s.get("id") == sid), {})
    entry = {
        "id": sid,
        "name": name[:60],
        "budgetWatts": budget,
        "devices": prev.get("devices", []),
    }
    switches = [s for s in switches if s.get("id") != sid]
    switches.append(entry)
    _write_json(_poe_file(data_dir), switches)
    return get_poe_planner(data_dir)


def route_v46_poe_get(req: Any) -> None:
    req.send(200, get_poe_planner(req.data_dir))


def route_v46_poe_save(req: Any) -> None:
    req.send(200, save_poe_switch(req.data_dir, req.body()))


# HTTP routes (modules/core/lannoc_router.py)
ROUTES = [
    ("GET", "/api/v46/poe-planner", route_v46_poe_get, "rack_ipam"),
    ("POST", "/api/v46/poe-planner", route_v46_poe_save, "rack_ipam"),
]
