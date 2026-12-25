"""The path between two devices along the links of the map (/api/noc/trace-path)."""
from __future__ import annotations

import collections
from pathlib import Path
from typing import Any

from lannoc_common import first_node_ip
from lannoc_ups import get_ups_power_mappings


def _link_end(link: dict[str, Any] | None, nid: str) -> str:
    """The port the link uses on this device."""
    if not link:
        return ""
    here = str(link.get("source") or link.get("from") or "") == nid
    return str(link.get("srcPort" if here else "dstPort") or link.get("port") or "")


def trace_node_path(data_dir: Path, topo: dict[str, Any], node_id: str) -> dict[str, Any]:
    nodes = [n for n in (topo.get("nodes") or []) if isinstance(n, dict)]
    links = [l for l in (topo.get("links") or []) if isinstance(l, dict)]
    by_id = {str(n.get("id")): n for n in nodes if n.get("id")}
    if node_id not in by_id:
        return {"ok": False, "error": "Device not found"}

    adj: dict[str, list[tuple[str, dict[str, Any]]]] = collections.defaultdict(list)
    for l in links:
        a = str(l.get("source") or l.get("from") or "")
        b = str(l.get("target") or l.get("to") or "")
        if a in by_id and b in by_id:
            adj[a].append((b, l))
            adj[b].append((a, l))

    # Find root (WAN or router)
    roots = [str(n.get("id")) for n in nodes if str(n.get("category") or "").lower() in ("wan", "modem", "router")]
    path_hops: list[dict[str, Any]] = []
    if roots:
        root_set = set(roots)
        q = collections.deque([(node_id, [(node_id, None)])])
        visited = {node_id}
        found_chain = None
        while q:
            cur, chain = q.popleft()
            if cur in root_set:
                found_chain = list(reversed(chain))
                break
            for nxt, lnk in adj.get(cur, []):
                if nxt not in visited:
                    visited.add(nxt)
                    q.append((nxt, chain + [(nxt, lnk)]))
        if found_chain:
            for nid, lnk in found_chain:
                nd = by_id[nid]
                path_hops.append({
                    "id": nid,
                    "label": nd.get("label") or nid,
                    "category": nd.get("category") or "",
                    "ip": first_node_ip(nd),
                    "port": _link_end(lnk, nid),
                    "vlan": (lnk or {}).get("vlan") or nd.get("vlan") or "",
                })
    reached = bool(path_hops)
    if not path_hops:
        nd = by_id[node_id]
        path_hops.append({"id": node_id, "label": nd.get("label") or node_id, "category": nd.get("category") or "", "ip": first_node_ip(nd), "port": "", "vlan": nd.get("vlan") or ""})

    # Find connected UPS from ups_mappings.json
    ups_map = get_ups_power_mappings(data_dir)
    powered_by = []
    for ups_id, dev_ids in ups_map.items():
        if node_id in (dev_ids or []):
            u_node = by_id.get(ups_id, {})
            powered_by.append({"upsId": ups_id, "label": u_node.get("label") or ups_id, "ip": first_node_ip(u_node)})

    # Build Rack Power Tree
    power_tree = []
    for ups_id, dev_ids in ups_map.items():
        u_node = by_id.get(ups_id, {})
        power_tree.append({
            "upsId": ups_id,
            "label": u_node.get("label") or ups_id,
            "ip": first_node_ip(u_node),
            "devices": [{"id": d, "label": (by_id.get(d) or {}).get("label") or d, "ip": first_node_ip(by_id.get(d) or {})} for d in (dev_ids or [])],
        })

    return {"ok": True, "nodeId": node_id, "reachesRouter": reached, "hops": path_hops, "poweredBy": powered_by, "powerTree": power_tree}


def _route_trace_path(req: Any) -> None:
    req.send(200, trace_node_path(req.data_dir, req.topology(), req.query("nodeId")))


# HTTP routes (modules/core/lannoc_router.py)
ROUTES = [
    ("GET",  "/api/noc/trace-path",       _route_trace_path,       None),
]
