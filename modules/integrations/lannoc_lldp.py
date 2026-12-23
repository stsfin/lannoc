"""Z9 Control Center: links from LLDP / CDP neighbours (/api/lldp/discover).

Asks the switches, routers, access points and servers on the map over SNMP, and the saved UniFi consoles over their API, who is
plugged into them, and draws or confirms the links between devices that are both on the map. Sign-in and the admin check run in serve_map before the router.
"""
from __future__ import annotations

import re
from typing import Any

from lannoc_common import node_ips
from lannoc_unifi import saved_neighbours
from snmp_client import poll_lldp_cdp_neighbors

_INFRA = {"switch", "unmanaged_switch", "router", "ap", "server"}


def _port_number(name: Any) -> int | None:
    """The trailing number of a port name ("ether7" is 7), when it can be a port of a switch."""
    m = re.search(r"(\d+)\s*$", str(name or "").strip())
    n = int(m.group(1)) if m else 0
    return n if 1 <= n <= 128 else None


def _targets(nodes: list[dict[str, Any]], only_host: str) -> list[tuple[dict[str, Any], str]]:
    out = []
    for n in nodes:
        host = str((n.get("snmp") or {}).get("host") or ((n.get("ips") or [""])[0])).strip()
        if not host or ":" in host or (only_host and host != only_host):
            continue
        if only_host or n.get("category") in _INFRA or isinstance(n.get("snmp"), dict):
            out.append((n, host))
    return out


def _index(nodes: list[dict[str, Any]], normalize_mac: Any) -> tuple[dict[str, dict[str, Any]], dict[str, dict[str, Any]]]:
    by_mac: dict[str, dict[str, Any]] = {}
    by_name: dict[str, dict[str, Any]] = {}
    for n in nodes:
        for m in [n.get("mac"), *(n.get("macs") or [])]:
            nm = normalize_mac(m or "")
            if nm:
                by_mac[nm] = n
        for raw in (n.get("label"), n.get("dhcpHostname"), n.get("dhcpName"), n.get("id")):
            s = str(raw or "").strip().lower()
            if s:
                by_name[s] = n
                if s.split(".")[0]:
                    by_name.setdefault(s.split(".")[0], n)
    return by_mac, by_name


def _draw(links: list[dict[str, Any]], src_id: str, dst_id: str, nb: dict[str, Any]) -> str:
    """Adds or confirms the link between two devices: "created", "confirmed", or "" when it was confirmed already."""
    sp, dp = _port_number(nb.get("localPort")), _port_number(nb.get("remotePort"))
    link = next((x for x in links if isinstance(x, dict) and {x.get("from"), x.get("to")} == {src_id, dst_id}), None)
    if link is None:
        link = {"id": f"lldp-{src_id}-{dst_id}-{len(links) + 1}", "from": src_id, "to": dst_id, "type": "ethernet", "confirmed": True,
                "label": f"{nb.get('protocol', 'LLDP')}: {nb.get('localPort') or '?'} ↔ {nb.get('remotePort') or '?'}"}
        link.update({k: v for k, v in (("srcPort", sp), ("dstPort", dp)) if v})
        links.append(link)
        return "created"
    ends = (("srcPort", sp), ("dstPort", dp)) if link.get("from") == src_id else (("srcPort", dp), ("dstPort", sp))
    for key, val in ends:
        if val and not link.get(key):
            link[key] = val
    if link.get("confirmed"):
        return ""
    link["confirmed"] = True
    return "confirmed"


def _route_discover(req: Any) -> None:
    try:
        body = req.body(allow_empty=True)
        cfg = req.service("network_clients")["snmp"]["client"]
        try:
            port = int(body.get("port"))
        except (TypeError, ValueError):
            port = 0
        ask = {
            "community": str(body.get("community") or cfg.community or "public").strip(),
            "version": str(body.get("version") or cfg.version or "v2c").strip().lower(),
            "port": port if 1 <= port <= 65535 else cfg.port,
            "timeout": max(0.5, min(10.0, float(cfg.timeout_sec or 2.0))),
        }
        polled = found = 0
        only_host = str(body.get("host") or "").strip()
        unifi = [] if only_host else saved_neighbours(req.settings())[0]  # before the lock: it may take seconds
        count = {"created": 0, "confirmed": 0, "": 0}
        details: list[dict[str, Any]] = []
        with req.service("scan_lock"):
            topo = req.topology()
            nodes = [n for n in topo.get("nodes") or [] if isinstance(n, dict)]
            links = topo.get("links") or []
            normalize_mac = req.service("home_router")["normalize_mac"]
            by_mac, by_name = _index(nodes, normalize_mac)
            heard: list[tuple[dict[str, Any], list[dict[str, Any]]]] = []
            for u in unifi:
                polled += 1
                src = next((by_mac[normalize_mac(m)] for m in u["macs"] if normalize_mac(m) in by_mac), None) or next((n for n in nodes if set(node_ips(n)) & set(u["ips"])), None)
                if src:
                    heard.append((src, u["neighbours"]))
            told = {str(s.get("id")) for s, _ in heard}
            for src, host in _targets(nodes, only_host):
                if str(src.get("id")) in told:
                    continue
                try:
                    heard.append((src, poll_lldp_cdp_neighbors(host, **ask)))
                    polled += 1
                except Exception:
                    continue
            for src, neighbours in heard:
                for nb in neighbours:
                    found += 1
                    name = str(nb.get("remoteName") or "").strip().lower()
                    dst = by_mac.get(normalize_mac(nb.get("remoteMac") or "") or "-") or (by_name.get(name) or by_name.get(name.split(".")[0]) if name else None)
                    if not dst or dst.get("id") == src.get("id"):
                        continue
                    count[_draw(links, src["id"], dst["id"], nb)] += 1
                    details.append({"from": src.get("label") or src["id"], "to": dst.get("label") or dst["id"], "protocol": nb.get("protocol", "LLDP"),
                                    "localPort": nb.get("localPort", ""), "remotePort": nb.get("remotePort", "")})
            if count["created"] or count["confirmed"]:
                topo["links"] = links
                req.service("save_topology")(topo)
        req.send(200, {"ok": True, "polled": polled, "neighborsFound": found, "linksCreated": count["created"], "linksConfirmed": count["confirmed"], "details": details[:40]})
    except Exception as exc:
        req.send(500, {"ok": False, "error": str(exc)})


ROUTES = [
    ("POST", "/api/lldp/discover", _route_discover, None),
]
