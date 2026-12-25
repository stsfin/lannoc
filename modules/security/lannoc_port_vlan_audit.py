"""VLAN and switch port audit: ports nobody uses, and links between devices in different VLANs."""
from __future__ import annotations

import re
import time
from pathlib import Path
from typing import Any

from lannoc_common import read_json, to_float, write_json


# These carry several VLANs; the one on the map is that of their own address.
_CARRIES_VLANS = {"switch", "router", "firewall", "gateway", "ap", "modem"}


def _port_up(pt: dict[str, Any]) -> bool:
    return any(pt.get(k) is True for k in ("up", "linkUp")) or str(pt.get("status") or pt.get("operState") or "").lower() in ("up", "active", "connected")


def _vlan(raw: Any) -> str:
    """"VLAN 20" and 20 are the same."""
    text = str(raw or "").strip().lower()
    m = re.fullmatch(r"(?:vlan)?[ _-]*0*(\d+)", text)
    return m[1] if m else text


def _sockets(node: dict[str, Any]) -> list[Any]:
    """The sockets of a switch. Older maps have them in "ports", next to the numbers of open ports."""
    found = node.get("switchPorts") or node.get("ports")
    return found if isinstance(found, list) else []


def _link_vlan(node: dict[str, Any], port: Any) -> str:
    """The VLAN this end of a link is in, "" when the map does not say."""
    want = str(port or "").strip().lower()
    for pt in _sockets(node) if want else []:
        if isinstance(pt, dict) and want in (str(pt.get(k) or "").strip().lower() for k in ("port", "name", "id")):
            return "" if pt.get("tagged") or pt.get("trunk") else _vlan(pt.get("vlan"))
    return "" if str(node.get("category") or node.get("type") or "").lower() in _CARRIES_VLANS else _vlan(node.get("vlan"))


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
        ports = _sockets(n)
        if ports:
            for i, pt in enumerate(ports, 1):
                if not isinstance(pt, dict):
                    continue
                if _port_up(pt):
                    continue
                name = str(pt.get("name") or pt.get("port") or pt.get("id") or i)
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

    # 2. Links whose two ends are in different VLANs: a device against the switch port it is on, or two devices
    for lk in links:
        if not isinstance(lk, dict):
            continue
        if lk.get("isTrunk") or str(lk.get("mode") or "").lower() == "trunk":
            continue
        a = node_by_id.get(str(lk.get("source") or lk.get("from") or ""))
        b = node_by_id.get(str(lk.get("target") or lk.get("to") or ""))
        if not a or not b:
            continue
        pa, pb = lk.get("srcPort") or lk.get("sourcePort"), lk.get("dstPort") or lk.get("targetPort")
        va, vb = _link_vlan(a, pa), _link_vlan(b, pb)
        if va and vb and va != vb:
            vlan_mismatches.append({
                "source": str(a.get("label") or a.get("id")),
                "source_vlan": va,
                "target": str(b.get("label") or b.get("id")),
                "target_vlan": vb,
                "port": str(pa or pb or ""),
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
