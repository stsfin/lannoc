"""VLAN and switch port audit: ports nobody uses, and links between devices in different VLANs."""
from __future__ import annotations

import time
from pathlib import Path
from typing import Any

from lannoc_common import read_json, to_float, write_json


def run_vlan_and_unused_port_audit(topology: dict[str, Any], stale_days: int = 30, data_dir: Path | None = None) -> dict[str, Any]:
    """Switch ports without a link for more than stale_days, and links between two devices in different VLANs.

    The map only says whether a port is up now, so the first time each port was seen down is kept in data_dir. A port that
    is down but not for that long yet is only counted (down_count)."""
    nodes = (topology.get("nodes") or []) if isinstance(topology, dict) else []
    links = (topology.get("links") or []) if isinstance(topology, dict) else []
    node_by_id = {str(n.get("id") or ""): n for n in nodes if isinstance(n, dict) and n.get("id")}
    now_ts = time.time()
    cutoff_sec = max(1, int(stale_days or 30)) * 86400

    unused_ports: list[dict[str, Any]] = []
    path = data_dir / "switch_port_down_since.json" if data_dir else None
    before = read_json(path, {}) if path else {}
    before = before if isinstance(before, dict) else {}
    down_since: dict[str, float] = {}
    vlan_mismatches: list[dict[str, Any]] = []

    # 1. Inspect switch port tables (if present on switch nodes)
    for n in nodes:
        if not isinstance(n, dict):
            continue
        cat = str(n.get("category") or n.get("type") or "").lower()
        if cat not in ("switch", "router", "firewall"):
            continue
        sw_label = str(n.get("label") or n.get("id"))
        ports = n.get("ports") or n.get("switchPorts") or []
        if isinstance(ports, list):
            for pt in ports:
                if not isinstance(pt, dict):
                    continue
                link_up = bool(pt.get("up") or pt.get("linkUp") or str(pt.get("status") or "").lower() in ("up", "active", "connected"))
                if link_up:
                    continue
                name = str(pt.get("name") or pt.get("port") or pt.get("id") or "?")
                key = f"{n.get('id')}|{name}"
                since = down_since[key] = to_float(pt.get("lastUpTs")) or to_float(before.get(key)) or now_ts
                if now_ts - since >= cutoff_sec:
                    unused_ports.append({
                        "switch_id": n.get("id"),
                        "switch_label": sw_label,
                        "port": name,
                        "vlan": str(pt.get("vlan") or ""),
                        "down_since": int(since),
                    })

    # 2. Check link VLAN mismatches (two connected nodes with different non-empty VLAN tags on an access link)
    for lk in links:
        if not isinstance(lk, dict):
            continue
        if lk.get("isTrunk") or str(lk.get("mode") or "").lower() == "trunk":
            continue
        a = node_by_id.get(str(lk.get("source") or lk.get("from") or ""))
        b = node_by_id.get(str(lk.get("target") or lk.get("to") or ""))
        if not a or not b:
            continue
        va = str(a.get("vlan") or "").strip()
        vb = str(b.get("vlan") or "").strip()
        if va and vb and va != vb:
            vlan_mismatches.append({
                "source": str(a.get("label") or a.get("id")),
                "source_vlan": va,
                "target": str(b.get("label") or b.get("id")),
                "target_vlan": vb,
                "port": str(lk.get("port") or lk.get("sourcePort") or ""),
            })

    if path and down_since != before:
        write_json(path, down_since)
    return {
        "ok": True,
        "down_count": len(down_since) - len(unused_ports),
        "stale_days": stale_days,
        "unused_ports": unused_ports,
        "unused_count": len(unused_ports),
        "vlan_mismatches": vlan_mismatches,
        "mismatch_count": len(vlan_mismatches),
    }


# --- routes --------------------------------------------------------------------------------------------------------

def _route_audit(req: Any) -> None:
    days = max(1, min(3650, int(to_float(req.query("stale_days")) or 30)))
    req.send(200, run_vlan_and_unused_port_audit(req.topology(), stale_days=days, data_dir=req.data_dir))


ROUTES = [
    ("GET", "/api/v59/vlan-audit", _route_audit, "audit"),
]
