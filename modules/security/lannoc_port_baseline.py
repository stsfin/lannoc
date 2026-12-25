"""The open-port baseline (/api/v29/port-baseline): which ports are open now that were not when the baseline was saved."""
from __future__ import annotations

import json
import threading
import time
from pathlib import Path
from typing import Any

from lannoc_common import first_node_ip, node_ports, write_json as _write_json

_port_lock = threading.Lock()


def _port_baseline_file(data_dir: Path) -> Path:
    return data_dir / "port_baseline.json"


def _extract_node_ports(topology: dict[str, Any]) -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    for n in (topology.get("nodes") or []):
        if not isinstance(n, dict):
            continue
        nid = str(n.get("id") or "")
        if not nid:
            continue
        ports = node_ports(n)
        if ports:
            out[nid] = {
                "label": str(n.get("label") or nid),
                "ip": first_node_ip(n),
                "ports": ports,
            }
    return out


def save_port_baseline(data_dir: Path, topology: dict[str, Any]) -> dict[str, Any]:
    snap = {
        "savedAt": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "devices": _extract_node_ports(topology),
    }
    with _port_lock:
        _write_json(_port_baseline_file(data_dir), snap)
    return snap


def compute_port_diff(data_dir: Path, topology: dict[str, Any]) -> dict[str, Any]:
    current = _extract_node_ports(topology)
    with _port_lock:
        fp = _port_baseline_file(data_dir)
        baseline = None
        if fp.is_file():
            try:
                baseline = json.loads(fp.read_text(encoding="utf-8-sig"))
            except Exception:
                baseline = None

    if not isinstance(baseline, dict) or not isinstance(baseline.get("devices"), dict):
        return {
            "ok": True,
            "hasBaseline": False,
            "savedAt": "",
            "trackedDevices": len(current),
            "changes": [],
        }

    base_devs = baseline["devices"]
    changes: list[dict[str, Any]] = []
    on_map = {str(n.get("id") or "") for n in topology.get("nodes") or [] if isinstance(n, dict)}
    for nid in [*current, *(k for k in base_devs if k not in current)]:  # the latter: every port closed, or no longer on the map
        cur = current.get(nid) or {**base_devs[nid], "ports": []}
        cur_set = set(cur["ports"])
        prev_set = set((base_devs.get(nid) or {}).get("ports") or [])
        added = sorted(cur_set - prev_set)
        removed = sorted(prev_set - cur_set)
        if added or removed:
            changes.append({
                "nodeId": nid,
                "label": cur.get("label") or nid,
                "ip": cur.get("ip") or "",
                "state": "new" if nid not in base_devs else "" if nid in on_map else "gone",
                "addedPorts": added,
                "removedPorts": removed,
            })

    return {
        "ok": True,
        "hasBaseline": True,
        "savedAt": str(baseline.get("savedAt") or ""),
        "trackedDevices": len(current),
        "changes": changes,
    }


def _route_port_baseline_get(req: Any) -> None:
    req.send(200, compute_port_diff(req.data_dir, req.topology()))


def _route_port_baseline_post(req: Any) -> None:
    req.send(200, {"ok": True, "baseline": save_port_baseline(req.data_dir, req.topology())})


# HTTP routes (modules/core/lannoc_router.py)
ROUTES = [
    ("GET",  "/api/v29/port-baseline",  _route_port_baseline_get,   None),
    ("POST", "/api/v29/port-baseline",  _route_port_baseline_post,  None),
]
