"""Links from LLDP and CDP (/api/v39/lldp/*): who a switch says is plugged in where, as links for the map."""
from __future__ import annotations

import concurrent.futures
from snmp_client import poll_lldp_cdp_neighbors, snmp_get
from typing import Any

from lannoc_common import node_ips
from lannoc_lldp import _index as _device_index, _port_number
from lannoc_unifi import saved_neighbours


def _find_node(nodes: list[dict[str, Any]], by_mac: dict[str, dict[str, Any]], norm: Any, device: dict[str, Any]) -> dict[str, Any] | None:
    """The map device of a UniFi device: by any of its MAC addresses, else by address."""
    hit = next((by_mac[norm(m)] for m in device["macs"] if norm(m) in by_mac), None)
    return hit or next((n for n in nodes if isinstance(n, dict) and set(node_ips(n)) & set(device["ips"])), None)


def discover_lldp_cdp_links(topology: dict[str, Any], ask: dict[str, Any] | None = None, normalize_mac: Any = None, settings: dict[str, Any] | None = None) -> dict[str, Any]:
    """The links that the neighbour tables (LLDP and CDP over SNMP) of the switches, routers and access points show.
    `ask` holds community, version, port and timeout from the SNMP card. The UniFi consoles in `settings` give their neighbour
    tables without SNMP. Nothing is changed: the page shows the list."""
    nodes = (topology or {}).get("nodes") or []
    links = (topology or {}).get("links") or []
    existing_pairs = set()
    for lk in links:
        a, b = str(lk.get("from") or lk.get("source") or ""), str(lk.get("to") or lk.get("target") or "")
        if a and b:
            existing_pairs.add(tuple(sorted((a, b))))

    norm = normalize_mac or (lambda m: str(m or "").strip().upper().replace("-", ":"))
    by_mac, by_name = _device_index([n for n in nodes if isinstance(n, dict)], norm)
    discovered: list[dict[str, Any]] = []
    unifi, unifi_failed = saved_neighbours(settings or {})
    unifi_nodes = [_find_node(nodes, by_mac, norm, u) for u in unifi]
    told = {str(n.get("id")) for n in unifi_nodes if n}  # no need to ask these over SNMP
    infra = [(n, node_ips(n)[0]) for n in nodes if n.get("category") in ("switch", "router", "ap", "unmanaged_switch") and node_ips(n) and str(n.get("id")) not in told][:24]

    def neighbours(host: str) -> list[dict[str, str]] | None:
        """None: the device does not answer over SNMP. The poll itself gives an empty list for that too."""
        opts = ask or {"timeout": 1.2}
        try:
            found = poll_lldp_cdp_neighbors(host, **opts)
            if not found:
                snmp_get(host, ["1.3.6.1.2.1.1.3.0"], **opts)
            return found
        except Exception:  # no answer, or an address SNMP cannot use
            return None

    # 1a. Neighbour tables, several devices at a time: one that does not answer costs seconds
    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
        answers = list(pool.map(neighbours, [ip for _, ip in infra]))
    not_on_map: list[dict[str, str]] = []
    heard = [(sw, "", found) for (sw, _ip), found in zip(infra, answers)] + [(n, u["name"], u["neighbours"]) for n, u in zip(unifi_nodes, unifi)]
    for sw, sw_name, found in heard:
        if sw is None and found:
            not_on_map.append({"name": sw_name, "mac": "", "port": "", "seenBy": ""})
        for nb in found or []:
            name = str(nb.get("remoteName") or "").strip().lower()
            target = by_mac.get(norm(nb.get("remoteMac") or "") or "-") or (by_name.get(name) or by_name.get(name.split(".")[0]) if name else None)
            if not target:
                not_on_map.append({"name": str(nb.get("remoteName") or ""), "mac": str(nb.get("remoteMac") or ""), "port": str(nb.get("remotePort") or ""),
                                   "seenBy": sw_name or str((sw or {}).get("label") or "")})
            if not target or not sw or target.get("id") == sw.get("id"):
                continue
            discovered.append({
                "srcId": str(sw["id"]),
                "srcLabel": str(sw.get("label") or sw.get("name") or sw["id"]),
                "dstId": str(target["id"]),
                "dstLabel": str(target.get("label") or target.get("name") or target["id"]),
                "srcPort": str(nb.get("localPort") or ""),
                "dstPort": str(nb.get("remotePort") or ""),
                "protocol": str(nb.get("protocol") or "LLDP"),
                "alreadyExists": tuple(sorted((str(sw["id"]), str(target["id"])))) in existing_pairs,
            })

    # 1b. Topology uplink/parent metadata heuristic (unwired nodes sharing uplinkId or switchPort)
    for n in nodes:
        nid = str(n.get("id") or "")
        up = str(n.get("uplinkId") or n.get("parentId") or "").strip()
        if nid and up and up != nid:
            dst = next((x for x in nodes if str(x.get("id")) == up), None)
            if dst:
                pair = tuple(sorted((nid, up)))
                if pair not in existing_pairs:
                    discovered.append({
                        "srcId": up,
                        "srcLabel": str(dst.get("label") or dst.get("name") or up),
                        "dstId": nid,
                        "dstLabel": str(n.get("label") or n.get("name") or nid),
                        "srcPort": str(n.get("switchPort") or ""),
                        "protocol": "Metadata",
                        "alreadyExists": False,
                    })

    # Both ends of a cable report it: list it once
    seen_p = set()
    unique = []
    for d in discovered:
        k = tuple(sorted((d["srcId"], d["dstId"])))
        if k not in seen_p:
            seen_p.add(k)
            unique.append(d)

    return {"ok": True, "probedSwitches": len(infra) + len(unifi) + unifi_failed, "answered": sum(1 for a in answers if a is not None) + len(unifi),
            "links": unique, "notOnMap": not_on_map[:40]}


def apply_discovered_links(topology: dict[str, Any], to_add: list[dict[str, Any]]) -> dict[str, Any]:
    links = topology.setdefault("links", [])
    existing = {tuple(sorted((str(lk.get("from") or lk.get("source") or ""), str(lk.get("to") or lk.get("target") or "")))) for lk in links if isinstance(lk, dict)}
    known = {str(n.get("id")) for n in (topology.get("nodes") or []) if isinstance(n, dict)}
    added = 0
    for item in to_add if isinstance(to_add, list) else []:
        if not isinstance(item, dict) or str(item.get("srcId")) not in known or str(item.get("dstId")) not in known:
            continue
        src = str(item.get("srcId") or "").strip()
        dst = str(item.get("dstId") or "").strip()
        if not src or not dst or src == dst:
            continue
        pair = tuple(sorted((src, dst)))
        if pair in existing:
            continue
        lk: dict[str, Any] = {
            "id": f"lldp-{src}-{dst}-{len(links) + 1}",
            "from": src,
            "to": dst,
            "type": "ethernet",
            "label": f"{str(item.get('protocol') or 'LLDP')[:12]}: {str(item.get('srcPort') or '?')[:40]} ↔ {str(item.get('dstPort') or '?')[:40]}",
        }
        for key in ("srcPort", "dstPort"):
            if _port_number(item.get(key)):
                lk[key] = _port_number(item.get(key))
        links.append(lk)
        existing.add(pair)
        added += 1
    return {"ok": True, "added": added, "totalLinks": len(links)}


def _route_lldp_discover(req: Any) -> None:
    try:
        cfg = req.service("network_clients")["snmp"]["client"]
        ask = {"community": cfg.community or "public", "version": cfg.version or "v2c", "port": cfg.port or 161,
               "timeout": max(0.5, min(5.0, float(cfg.timeout_sec or 2.0)))}
        req.send(200, discover_lldp_cdp_links(req.topology(), ask, req.service("home_router")["normalize_mac"], req.settings()))
    except Exception as exc:
        req.send(400, {"ok": False, "error": str(exc)})


def _route_lldp_apply(req: Any) -> None:
    body = req.body(allow_empty=False)
    with req.service("scan_lock"):
        topo = req.topology()
        res = apply_discovered_links(topo, body.get("links") or [])
        if res.get("added"):
            req.service("save_topology")(topo)
    req.send(200, res)


# HTTP routes (modules/core/lannoc_router.py)
ROUTES = [
    ("GET",  "/api/v39/lldp/discover",   _route_lldp_discover,   None),
    ("POST", "/api/v39/lldp/apply",      _route_lldp_apply,      None),
]
