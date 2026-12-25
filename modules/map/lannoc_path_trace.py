"""The path between two devices along the links of the map (/api/noc/trace-path)."""
from __future__ import annotations

import collections
import platform
import re
import subprocess
from pathlib import Path
from typing import Any

from lannoc_common import first_node_ip, KeyedError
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


def trace_visual_path(topology: dict[str, Any], from_id: str, to_id: str, external_host: str = "") -> dict[str, Any]:
    if external_host:
        safe_h = re.sub(r"[^a-zA-Z0-9._:-]", "", external_host.strip()).lstrip("-")
        if not safe_h:
            raise KeyedError("v47PtHint", "Enter an address or a host name.")
        is_win = platform.system().lower() == "windows"
        cmd = ["tracert", "-d", "-h", "10", "-w", "800", safe_h] if is_win else ["traceroute", "-n", "-m", "10", "-w", "1", safe_h]
        try:
            out: Any = subprocess.run(cmd, capture_output=True, text=True, errors="replace", timeout=25).stdout
        except subprocess.TimeoutExpired as exc:  # the hops found so far
            out = exc.stdout.decode("utf-8", errors="replace") if isinstance(exc.stdout, bytes) else exc.stdout
        except FileNotFoundError:
            raise KeyedError("v43SecErrCli", f"The command {cmd[0]} is not installed on the Z9 server.", {"name": cmd[0]}) from None
        hops = []
        for ln in str(out or "").splitlines():
            m = re.match(r"\s*(\d+)\s+\S", ln)
            if m:
                ip = re.search(r"\d{1,3}(?:\.\d{1,3}){3}", ln[m.end(1):])
                ms = re.search(r"(\d+(?:\.\d+)?)\s*ms", ln)
                hops.append({"hop": int(m.group(1)), "ip": ip.group(0) if ip else "*", "ms": ms.group(1) if ms else "*"})
        while hops and hops[-1]["ip"] == "*":
            hops.pop()
        return {"ok": True, "mode": "external", "target": safe_h, "hops": hops}

    nodes = {str(n.get("id")): n for n in ((topology or {}).get("nodes") or [])}
    adj: dict[str, list[str]] = {k: [] for k in nodes}
    for e in (topology or {}).get("links") or []:
        u, v = str(e.get("from") or ""), str(e.get("to") or "")
        if u in adj and v in adj:
            adj[u].append(v)
            adj[v].append(u)

    if from_id not in nodes or to_id not in nodes or from_id == to_id:
        raise KeyedError("v43ErrRiserNodes", "Choose two different devices that are on the map.")
    q: list[list[str]] = [[from_id]]
    seen = {from_id}
    found: list[str] = []
    while q:
        path = q.pop(0)
        cur = path[-1]
        if cur == to_id:
            found = path
            break
        for nxt in adj.get(cur, []):
            if nxt not in seen:
                seen.add(nxt)
                q.append(path + [nxt])
    hops = [{"id": nid, "label": str(nodes[nid].get("label") or nid), "ip": first_node_ip(nodes[nid])} for nid in found]
    return {"ok": True, "mode": "topology", "reachable": bool(found), "hops": hops}


def _route_path_trace(req: Any) -> None:
    body = req.body(allow_empty=False)
    req.send(200, trace_visual_path(req.topology(), str(body.get("fromId") or ""), str(body.get("toId") or ""), str(body.get("externalHost") or "")))


# HTTP routes (modules/core/lannoc_router.py)
ROUTES = [
    ("GET",  "/api/noc/trace-path",       _route_trace_path,       None),
    ("POST", "/api/v42/path-trace",         _route_path_trace,         None),
]
