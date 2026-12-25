"""What would be cut off (/api/v44/chaos/simulate) if a device or a cable on the map failed."""
from __future__ import annotations

import lannoc_automation as v41
from collections import deque
from typing import Any

from lannoc_common import node_ips


def simulate_chaos_failover(
    saved: dict[str, Any],
    topology: dict[str, Any],
    cut_node_ids: list[str] | None = None,
    cut_link_keys: list[str] | None = None,
) -> dict[str, Any]:
    nodes = [n for n in (topology.get("nodes") or []) if isinstance(n, dict) and n.get("id")]
    links = [lk for lk in (topology.get("links") or []) if isinstance(lk, dict)]
    cut_nodes, cut_links = (
        {str(x) for x in (ids if isinstance(ids, (list, tuple, set)) else [ids]) if x} for ids in (cut_node_ids, cut_link_keys))

    node_map = {str(n["id"]): n for n in nodes}
    adj: dict[str, set[str]] = {nid: set() for nid in node_map}
    adj_orig: dict[str, set[str]] = {nid: set() for nid in node_map}

    for lk in links:
        a, b = str(lk.get("from") or ""), str(lk.get("to") or "")
        if not a or not b or a not in node_map or b not in node_map:
            continue
        adj_orig[a].add(b)
        adj_orig[b].add(a)
        k1, k2 = f"{a}->{b}", f"{b}->{a}"
        if a in cut_nodes or b in cut_nodes or k1 in cut_links or k2 in cut_links:
            continue
        adj[a].add(b)
        adj[b].add(a)

    # The network hangs on the internet; without it on the map, on the modem, and else on the routers.
    orig_roots: list[str] = []
    for names in (("wan",), ("modem", "modem-isp"), ("router", "firewall", "gw-1")):
        found = [nid for nid, n in node_map.items() if str(n.get("category") or "").lower() in names or nid in names]
        if any(adj_orig[nid] for nid in found):
            orig_roots = found
            break
    orig_roots = orig_roots or list(node_map)[:1]
    roots = [nid for nid in orig_roots if nid not in cut_nodes]

    def _bfs(graph: dict[str, set[str]], start_ids: list[str]) -> dict[str, int]:
        """{device: steps from the start}"""
        seen = {nid: 0 for nid in start_ids}
        q = deque(start_ids)
        while q:
            cur = q.popleft()
            for nb in graph.get(cur, ()):
                if nb not in seen:
                    seen[nb] = seen[cur] + 1
                    q.append(nb)
        return seen

    before = _bfs(adj_orig, orig_roots)
    reachable_before, reachable_after = set(before), set(_bfs(adj, roots))

    isolated = sorted(
        [
            {
                "id": nid,
                "label": str(node_map[nid].get("label") or nid),
                "ip": next(iter(node_ips(node_map[nid])), ""),
                "critical": bool(node_map[nid].get("critical")),
                "category": str(node_map[nid].get("category") or ""),
            }
            for nid in (reachable_before - reachable_after - cut_nodes)
        ],
        key=lambda x: (not x["critical"], x["label"].lower()),
    )

    # Devices that lost their way to the internet and still reach it another way
    failover_survived = []
    for nid in sorted(reachable_after):
        if any(before[nb] < before.get(nid, 0) for nb in adj_orig[nid] - adj[nid] if nb in before):
            failover_survived.append({
                "id": nid,
                "label": str(node_map[nid].get("label") or nid),
                "remainingLinks": len(adj[nid]),
            })

    # The automations that would start: "device offline" for one of these, by its id, name or address, as the engine compares
    gone = set()
    for nid in (cut_nodes & set(node_map)) | {x["id"] for x in isolated}:
        gone |= {str(t).strip().lower() for t in (nid, node_map[nid].get("label"), *node_ips(node_map[nid])) if t}
    triggered_flows = []
    for fl in v41.list_flows(saved):
        targets = [str((fn.get("cfg") or {}).get("target") or "").strip() for fn in (fl.get("nodes") or [])
                   if isinstance(fn, dict) and fn.get("type") == "trigger_offline"]
        hit = next((tgt for tgt in targets if tgt.lower() in gone), "")
        if hit and fl.get("enabled", True):
            triggered_flows.append({"id": fl.get("id"), "name": fl.get("name"), "target": hit})

    return {
        "ok": True,
        "cutNodes": sorted(cut_nodes),
        "cutLinks": sorted(cut_links),
        "totalNodes": len(nodes),
        "reachableCount": len(reachable_after),
        "isolatedCount": len(isolated),
        "criticalIsolated": sum(1 for x in isolated if x["critical"]),
        "isolated": isolated,
        "failoverSurvived": failover_survived[:30],
        "triggeredFlows": triggered_flows,
    }


def _route_simulate(req: Any) -> None:
    body = req.body(allow_empty=True)
    req.send(200, simulate_chaos_failover(req.settings(), req.topology(), body.get("cutNodeIds") or [], body.get("cutLinkKeys") or []))


# HTTP routes (modules/core/lannoc_router.py)
ROUTES = [
    ("POST", "/api/v44/chaos/simulate", _route_simulate, None),
]
