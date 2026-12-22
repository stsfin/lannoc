"""Ask My Network: a keyword search (English) over the map and the RMM endpoints."""
from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from lannoc_common import read_json as _read_json


def ask_my_network(data_dir: Path, topology: dict[str, Any], query: str) -> dict[str, Any]:
    q = str(query or "").strip()
    ql = q.lower()
    nodes = (topology.get("nodes") or []) if isinstance(topology, dict) else []
    agents_store = _read_json(data_dir / "rmm_agents.json", {"agents": {}})
    agents = list((agents_store.get("agents") or {}).values()) if isinstance(agents_store, dict) else []

    matched_nodes = []
    matched_agents = []
    if any(k in ql for k in ("bitlocker", "antivirus", "patch", "update", "agent", "windows", "linux", "macos", "server")):
        for a in agents:
            if not isinstance(a, dict):
                continue
            os_s = str(a.get("os") or "").lower()
            role = str(a.get("device_role") or "").lower()
            ok = True
            if "windows" in ql and "win" not in os_s:
                ok = False
            if "linux" in ql and "linux" not in os_s and "ubuntu" not in os_s and "debian" not in os_s:
                ok = False
            if "macos" in ql and "mac" not in os_s and "darwin" not in os_s:
                ok = False
            if "server" in ql and role != "server" and "server" not in os_s:
                ok = False
            if "bitlocker off" in ql and a.get("bitlocker_active") is not False:
                ok = False
            if ("av off" in ql or "antivirus off" in ql) and a.get("av_active") is not False:
                ok = False
            m_p = re.search(r">\s*(\d+)\s*(?:critical\s*)?patch", ql)
            if m_p and len(a.get("available_updates") or []) <= int(m_p.group(1)):
                ok = False
            if ok:
                matched_agents.append({"agent_id": a.get("agent_id"), "hostname": a.get("hostname"), "os": a.get("os"), "role": role, "pending_updates": len(a.get("available_updates") or []), "bitlocker_active": a.get("bitlocker_active")})

    for n in nodes:
        if not isinstance(n, dict):
            continue
        lbl = str(n.get("label") or n.get("id") or "").lower()
        cat = str(n.get("category") or n.get("type") or "").lower()
        online = bool(n.get("online")) or str(n.get("status") or "").lower() == "online"
        if "offline" in ql and not online:
            matched_nodes.append({"id": n.get("id"), "label": n.get("label"), "category": cat, "online": False})
        elif "switch" in ql and "switch" in cat:
            matched_nodes.append({"id": n.get("id"), "label": n.get("label"), "category": cat, "online": online})
        elif "router" in ql and "router" in cat:
            matched_nodes.append({"id": n.get("id"), "label": n.get("label"), "category": cat, "online": online})
        elif q and (ql in lbl or ql in cat):
            matched_nodes.append({"id": n.get("id"), "label": n.get("label"), "category": cat, "online": online})

    return {
        "ok": True,
        "query": q,
        "parser_mode": "heuristic_en",
        "language_notice": "Keyword search, English keywords only; Local AI is not used here.",
        "matched_nodes": matched_nodes[:50],
        "matched_agents": matched_agents[:50],
        "total_matches": len(matched_nodes) + len(matched_agents),
    }


def _route_ask(req: Any) -> None:
    req.send(200, ask_my_network(req.data_dir, req.topology(), req.query("q")))


ROUTES = [
    ("GET", "/api/v60/ask", _route_ask, "map"),
]
