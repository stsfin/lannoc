"""The IPv6 view (/api/v46/ipv6): the prefixes in use and the devices in them."""
from __future__ import annotations

import uuid
from pathlib import Path
from typing import Any, Dict, List

from z9_common import first_node_ip, load_nodes, read_json as _read_json, write_json as _write_json


def _ipv6_file(data_dir: Path) -> Path:
    return data_dir / "v46_ipv6.json"


def get_ipv6_visualizer(data_dir: Path, topology_path: Path) -> Dict[str, Any]:
    cfg = _read_json(_ipv6_file(data_dir), {
        "ispPrefix": "",
        "prevPrefix": "",
        "allocations": [],
    })
    nodes = load_nodes(topology_path)
    hosts: List[Dict[str, Any]] = []
    for n in nodes:
        raw = n.get("ipv6")
        for v6 in dict.fromkeys([*(raw if isinstance(raw, list) else [raw]), *(n.get("ipv6Found") or [])]):
            v6 = str(v6 or "").strip()
            if not v6:
                continue
            mode = "Link-Local" if v6.lower().startswith("fe80:") else ("SLAAC (EUI-64)" if "ff:fe" in v6.lower() else "SLAAC / DHCPv6")
            hosts.append({
                "nodeId": n.get("id", ""),
                "label": n.get("label") or n.get("name") or first_node_ip(n) or v6,
                "ipv6": v6,
                "vlan": n.get("vlan") or "",
                "mode": mode,
            })
    rotated = bool(cfg.get("prevPrefix") and cfg.get("ispPrefix") and cfg["prevPrefix"] != cfg["ispPrefix"])
    return {
        "ok": True,
        "ispPrefix": cfg.get("ispPrefix", ""),
        "prevPrefix": cfg.get("prevPrefix", ""),
        "prefixRotated": rotated,
        "allocations": cfg.get("allocations", []),
        "hosts": hosts,
        "hostCount": len({h["nodeId"] for h in hosts}),
    }


def save_ipv6_config(data_dir: Path, topology_path: Path, payload: Dict[str, Any]) -> Dict[str, Any]:
    cur = _read_json(_ipv6_file(data_dir), {"ispPrefix": "", "prevPrefix": "", "allocations": []})
    if payload.get("dismissPrefixChange"):
        cur["prevPrefix"] = cur.get("ispPrefix", "")
        _write_json(_ipv6_file(data_dir), cur)
        return get_ipv6_visualizer(data_dir, topology_path)
    new_pref = str(payload.get("ispPrefix") or cur.get("ispPrefix") or "").strip()
    if cur.get("ispPrefix") and new_pref and new_pref != cur["ispPrefix"]:
        cur["prevPrefix"] = cur["ispPrefix"]
    cur["ispPrefix"] = new_pref
    if payload.get("addAllocation"):
        al = payload["addAllocation"]
        allocs = list(cur.get("allocations") or [])
        allocs.append({
            "id": f"v6-{uuid.uuid4().hex[:8]}",
            "vlan": str(al.get("vlan") or "LAN").strip()[:40],
            "subnet": str(al.get("subnet") or "").strip()[:64],
            "mode": str(al.get("mode") or "SLAAC + RDNSS").strip()[:32],
        })
        cur["allocations"] = allocs
    if payload.get("deleteAllocationId"):
        cur["allocations"] = [a for a in (cur.get("allocations") or []) if a.get("id") != payload["deleteAllocationId"]]
    _write_json(_ipv6_file(data_dir), cur)
    return get_ipv6_visualizer(data_dir, topology_path)


def route_v46_ipv6_get(req: Any) -> None:
    req.send(200, get_ipv6_visualizer(req.data_dir, req.topology_path()))


def route_v46_ipv6_save(req: Any) -> None:
    req.send(200, save_ipv6_config(req.data_dir, req.topology_path(), req.body()))


# HTTP routes (modules/core/z9_router.py)
ROUTES = [
    ("GET", "/api/v46/ipv6", route_v46_ipv6_get, "rack_ipam"),
    ("POST", "/api/v46/ipv6", route_v46_ipv6_save, "rack_ipam"),
]
