"""Ask My Network: a keyword search (English) over the map and the RMM endpoints."""
from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from lannoc_rmm_endpoint_tools import _load_agents, last_check_in, scoped_agent_ids



def ask_my_network(data_dir: Path, topology: dict[str, Any], query: str, agent_ids: set[str] | None = None) -> dict[str, Any]:
    q = str(query or "").strip()
    ql = q.lower()
    nodes = (topology.get("nodes") or []) if isinstance(topology, dict) else []
    agents = [a for aid, a in (_load_agents(data_dir).get("agents") or {}).items()
              if isinstance(a, dict) and not a.get("revoked") and (agent_ids is None or aid in agent_ids)]

    matched_nodes = []
    matched_agents = []
    if any(k in ql for k in ("bitlocker", "antivirus", "patch", "update", "agent", "windows", "linux", "macos", "server")):
        for a in agents:
            now = last_check_in(a)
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
            if "bitlocker off" in ql and now["bitlocker_active"] is not False:
                ok = False
            if ("av off" in ql or "antivirus off" in ql) and now["av_active"] is not False:
                ok = False
            m_p = re.search(r">\s*(\d+)\s*(?:critical\s*)?patch", ql)
            if m_p and now["pending_updates"] <= int(m_p.group(1)):
                ok = False
            if ok:
                matched_agents.append({"agent_id": a.get("agent_id"), "hostname": a.get("hostname"), "os": a.get("os"), "role": role, "pending_updates": now["pending_updates"], "bitlocker_active": now["bitlocker_active"]})

    for n in nodes:
        if not isinstance(n, dict):
            continue
        lbl = str(n.get("label") or n.get("id") or "").lower()
        cat = str(n.get("category") or n.get("type") or "").lower()
        online = n.get("online") is not False and str(n.get("status") or "").lower() != "offline"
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
    req.send(200, ask_my_network(req.data_dir, req.topology(), req.query("q"), agent_ids=scoped_agent_ids(req)))


ROUTES = [
    ("GET", "/api/v60/ask", _route_ask, "map"),
]
