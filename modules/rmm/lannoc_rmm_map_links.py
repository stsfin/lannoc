"""Which device on the map is which endpoint: suggestions, and confirming them."""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from lannoc_rmm_store import _append_audit, _load_state, _save_state, _STATE_LOCK


def _norm_mac_hex(v: Any) -> str:
    return re.sub(r"[^0-9a-f]", "", str(v or "").lower())


def _topology_nodes(topology_path: Path) -> list[dict[str, Any]] | None:
    """The devices on the map, None when it cannot be read."""
    try:
        topo = json.loads(topology_path.read_text(encoding="utf-8"))
        return [n for n in (topo.get("nodes") or []) if isinstance(n, dict) and n.get("id")]
    except (OSError, ValueError, AttributeError):
        return None


def get_rmm_topology_links(data_dir: Path, topology_path: Path) -> dict[str, Any]:
    """Return linked node->RMM summaries plus suggested auto-matches for unlinked endpoints."""
    from lannoc_rmm_agent import list_rmm_agents
    nodes = _topology_nodes(topology_path) or []
    on_map = {str(n["id"]) for n in nodes}

    res = list_rmm_agents(data_dir)
    agents = [a for a in (res.get("agents") or []) if isinstance(a, dict) and not a.get("revoked")]
    linked: dict[str, dict[str, Any]] = {}
    used_nodes: set[str] = set()

    def _summary(ag: dict[str, Any]) -> dict[str, Any]:
        m = ag.get("telemetry") or {}
        blocked = ag.get("blocked_updates") or []
        inv = ag.get("inventory") or {}
        war = ag.get("warranty") or {}
        return {
            "agent_id": str(ag.get("agent_id") or ""),
            "hostname": str(ag.get("hostname") or ""),
            "online": bool(ag.get("online")),
            "os": str(ag.get("os") or ""),
            "os_eol": ag.get("os_eol") or {},
            "ip": str(ag.get("ip") or ""),
            "cpu_pct": m.get("cpu_pct"),
            "mem_pct": m.get("mem_pct"),
            "updates_count": sum(1 for u in m.get("available_updates") or [] if u.get("id") not in blocked),
            "reboot_required": m.get("reboot_pending") is True,
            "warranty_status": str(war.get("status") or ""),
            "warranty_end_date": str(war.get("warranty_end") or ""),
            "manufacturer": str(ag.get("manufacturer") or ""),
            "model": str(ag.get("model") or ""),
            "os_build": str(inv.get("os_build") or ""),
        }

    for ag in agents:
        nid = str(ag.get("linked_topology_node_id") or "").strip()
        if nid in on_map:
            linked[nid] = _summary(ag)
            used_nodes.add(nid)

    # Index topology nodes for fast matching
    suggestions: list[dict[str, Any]] = []
    node_mac_idx: dict[str, dict[str, Any]] = {}
    node_ip_idx: dict[str, dict[str, Any]] = {}
    node_host_idx: dict[str, dict[str, Any]] = {}
    for n in nodes:
        nid = str(n.get("id") or "")
        if nid in used_nodes:
            continue
        mh = _norm_mac_hex(n.get("mac"))
        if len(mh) == 12:
            node_mac_idx[mh] = n
        for ip in ([n.get("ip")] + list(n.get("ips") or [])):
            ips = str(ip or "").strip()
            if ips:
                node_ip_idx[ips] = n
        for nm in (n.get("hostname"), n.get("label"), n.get("name"), n.get("dhcpName")):
            ns = str(nm or "").strip().lower()
            if ns and len(ns) >= 2:
                node_host_idx[ns] = n
                short = ns.split(".")[0]
                if len(short) >= 2:
                    node_host_idx.setdefault(short, n)

    suggested_nodes: set[str] = set()
    for ag in agents:
        if str(ag.get("linked_topology_node_id") or "") in on_map:
            continue
        match_node = None
        reason = ""
        conf = ""
        # 1. MAC match
        for mc in ([ag.get("mac")] + list(ag.get("merged_macs") or [])):
            mh = _norm_mac_hex(mc)
            if len(mh) == 12 and mh in node_mac_idx and str(node_mac_idx[mh].get("id")) not in suggested_nodes:
                match_node = node_mac_idx[mh]
                reason = "MAC"
                conf = "high"
                break
        # 2. IP match
        if not match_node:
            aip = str(ag.get("ip") or "").strip()
            if aip and aip in node_ip_idx and str(node_ip_idx[aip].get("id")) not in suggested_nodes:
                match_node = node_ip_idx[aip]
                reason = "IP"
                conf = "high"
        # 3. Hostname match
        if not match_node:
            ah = str(ag.get("hostname") or "").strip().lower()
            for cand in (ah, ah.split(".")[0] if "." in ah else ""):
                if cand and cand in node_host_idx and str(node_host_idx[cand].get("id")) not in suggested_nodes:
                    match_node = node_host_idx[cand]
                    reason = "Hostname"
                    conf = "medium"
                    break
        if match_node:
            nid = str(match_node.get("id"))
            suggested_nodes.add(nid)
            suggestions.append({
                "agent_id": str(ag.get("agent_id") or ""),
                "hostname": str(ag.get("hostname") or ""),
                "ip": str(ag.get("ip") or ""),
                "node_id": nid,
                "node_label": str(match_node.get("label") or match_node.get("name") or nid),
                "match_reason": reason,
                "confidence": conf,
                "summary": _summary(ag),
            })

    return {"ok": True, "linked": linked, "suggestions": suggestions}


def confirm_rmm_topology_links(data_dir: Path, links: list[dict[str, Any]], actor: str = "admin") -> dict[str, Any]:
    """Confirm one or more RMM endpoint <-> LAN Map node links (idempotent)."""
    if not isinstance(links, list) or not links:
        return {"ok": False, "error": "links list is required"}
    confirmed: list[dict[str, str]] = []
    with _STATE_LOCK:
        st = _load_state(data_dir)
        agents = st.get("agents") or {}
        for item in links[:200]:
            if not isinstance(item, dict):
                continue
            aid = str(item.get("agent_id") or "").strip()
            nid = str(item.get("node_id") or "").strip()
            nlbl = str(item.get("node_label") or nid).strip()[:120]
            if not aid or not nid or aid not in agents:
                continue
            ag = agents[aid]
            if ag.get("revoked"):
                continue
            ag["linked_topology_node_id"] = nid
            ag["linked_topology_node_label"] = nlbl
            confirmed.append({"agent_id": aid, "node_id": nid, "node_label": nlbl})
        if confirmed:
            _save_state(data_dir, st)
    if confirmed:
        _append_audit(data_dir, {"action": "rmm_topology_links_confirmed", "count": len(confirmed), "links": confirmed[:20], "actor": actor})
    return {"ok": True, "confirmed": len(confirmed), "links": confirmed}
