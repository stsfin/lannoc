"""The health of disks (/api/v46/smart-disks*): what the agents report, and disks entered by hand."""
from __future__ import annotations

import re
import uuid
from pathlib import Path
from typing import Any, Dict, List, Optional

from lannoc_common import exact_now_iso, read_json as _read_json, write_json as _write_json


def _smart_file(data_dir: Path) -> Path:
    return data_dir / "v46_smart_disks.json"


def _opt_number(v: Any) -> Optional[float]:
    """A number, or None while nobody has given one."""
    if v is None or str(v).strip() == "":
        return None
    f = float(v)
    return int(f) if f == int(f) else round(f, 1)


def _disk_warning(d: Dict[str, Any]) -> bool:
    return ((d.get("wearPct") or 0) >= 80 or (d.get("reallocated") or 0) > 0 or (d.get("tempC") or 0) >= 55
            or bool(re.search(r"unhealthy|warning|degraded|fail|pred|bad|error", str(d.get("raidStatus") or ""), re.I)))


def agent_disks(agents: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """The disks the RMM agents report in their inventory (SMART, NVMe wear)."""
    out = []
    for a in agents:
        inv = a.get("inventory") if isinstance(a.get("inventory"), dict) else {}
        for i, d in enumerate((inv.get("hardware_health") or {}).get("disks") or []):
            if isinstance(d, dict):
                out.append({"id": f"agent-{a.get('agent_id')}-{i}", "source": "agent", "host": str(a.get("hostname") or a.get("agent_id") or ""),
                            "device": str(d.get("model") or ""), "tempC": d.get("temp_c"), "powerOnHours": d.get("power_on_hours"),
                            "reallocated": d.get("read_errors"), "wearPct": d.get("wear_pct"), "raidStatus": str(d.get("health") or "")})
    return out


def list_smart_disks(data_dir: Path, agents: Optional[List[Dict[str, Any]]] = None) -> Dict[str, Any]:
    disks = _read_json(_smart_file(data_dir), [])
    disks = [{**d, "source": "manual"} for d in disks if isinstance(d, dict)] if isinstance(disks, list) else []
    disks = agent_disks(agents or []) + disks
    for d in disks:
        d["warning"] = _disk_warning(d)
    return {"ok": True, "disks": disks, "total": len(disks), "warnings": sum(1 for d in disks if d["warning"])}


def save_smart_disk(data_dir: Path, payload: Dict[str, Any]) -> Dict[str, Any]:
    """A disk Z9 has no agent for, by hand. What is not given stays unknown."""
    host = str(payload.get("host") or "").strip()
    if not host:
        return {"ok": False, "error_key": "hwErrHost", "error": "Enter the device's host name or IP address."}
    disks = _read_json(_smart_file(data_dir), [])
    if not isinstance(disks, list):
        disks = []
    did = str(payload.get("id") or "").strip() or f"dsk-{uuid.uuid4().hex[:8]}"
    wear = _opt_number(payload.get("wearPct"))
    entry = {
        "id": did,
        "host": host[:60],
        "device": str(payload.get("device") or "").strip()[:40],
        "model": str(payload.get("model") or "").strip()[:60],
        "tempC": _opt_number(payload.get("tempC")),
        "powerOnHours": _opt_number(payload.get("powerOnHours")),
        "reallocated": _opt_number(payload.get("reallocated")),
        "wearPct": None if wear is None else max(0, min(100, wear)),
        "raidStatus": str(payload.get("raidStatus") or "").strip()[:24],
        "updatedAt": exact_now_iso(),
    }
    disks = [d for d in disks if d.get("id") != did]
    disks.append(entry)
    _write_json(_smart_file(data_dir), disks)
    return list_smart_disks(data_dir)


def delete_smart_disk(data_dir: Path, disk_id: str) -> Dict[str, Any]:
    disks = _read_json(_smart_file(data_dir), [])
    disks = [d for d in (disks if isinstance(disks, list) else []) if d.get("id") != disk_id]
    _write_json(_smart_file(data_dir), disks)
    return list_smart_disks(data_dir)


def route_v46_smart_list(req: Any) -> None:
    from lannoc_rmm_agent import check_rmm_permission
    from lannoc_rmm_endpoint_tools import _load_agents, visible
    agents = [{**a, "agent_id": aid} for aid, a in (_load_agents(req.data_dir).get("agents") or {}).items() if not a.get("revoked")]
    may_see = check_rmm_permission(req.data_dir, req.group(), "rmm_view")[0]
    req.send(200, list_smart_disks(req.data_dir, visible(req, agents) if may_see else []))


def route_v46_smart_save(req: Any) -> None:
    req.send(200, save_smart_disk(req.data_dir, req.body()))


def route_v46_smart_delete(req: Any) -> None:
    req.send(200, delete_smart_disk(req.data_dir, str(req.body().get("id") or "")))


# HTTP routes (modules/core/lannoc_router.py)
ROUTES = [
    ("GET", "/api/v46/smart", route_v46_smart_list, None),
    ("POST", "/api/v46/smart", route_v46_smart_save, None),
    ("POST", "/api/v46/smart/delete", route_v46_smart_delete, None),
]
