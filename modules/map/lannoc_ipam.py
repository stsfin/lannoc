"""IP address management (/api/v38/ipam/*): how full the subnets are, conflicts, and the CSV files of NetBox."""
from __future__ import annotations

import csv
import io
import ipaddress
import re
from typing import Any

from lannoc_common import csv_cell, node_ips


def _node_ips(n: dict[str, Any]) -> list[str]:
    ips = [str(x).strip() for x in (n.get("ips") or []) if x]
    prim = str(n.get("ip") or "").strip()
    if prim and prim not in ips:
        ips.insert(0, prim)
    return ips


def _configured_networks(topology: dict[str, Any]) -> list[Any]:
    meta = (topology or {}).get("meta") or {}
    out: list[Any] = []
    for raw in [x.get("cidr") if isinstance(x, dict) else x for x in (meta.get("networks") or [])] + [meta.get("subnet")]:
        try:
            net = ipaddress.ip_network(str(raw or "").strip(), strict=False)
        except ValueError:
            continue
        if net.version == 4 and net.prefixlen >= 8 and net not in out:
            out.append(net)
    return out


def _dhcp_pool(topology: dict[str, Any]) -> tuple[int, int] | None:
    pool = (((topology or {}).get("meta") or {}).get("router") or {}).get("dhcpPool")
    if not isinstance(pool, dict):
        return None
    try:
        lo, hi = ipaddress.IPv4Address(str(pool.get("start")).strip()), ipaddress.IPv4Address(str(pool.get("end")).strip())
        return int(min(lo, hi)), int(max(lo, hi))
    except ValueError:
        return None


def build_ipam_pro_summary(topology: dict[str, Any]) -> dict[str, Any]:
    nodes = (topology or {}).get("nodes") or []
    nets = _configured_networks(topology)
    pool = _dhcp_pool(topology)
    subnets: dict[str, dict[str, Any]] = {}
    ip_to_online_nodes: dict[str, list[tuple[str, str, str]]] = {}
    mac_to_nodes: dict[str, dict[str, str]] = {}

    def net_for(addr: ipaddress.IPv4Address) -> Any:
        best = None
        for net in nets:
            if addr in net and (best is None or net.prefixlen > best.prefixlen):
                best = net
        # not in a configured network: assume a /24 (as before)
        return best or ipaddress.IPv4Network(f"{addr}/24", strict=False)

    for n in nodes:
        nid = str(n.get("id") or "")
        lbl = str(n.get("label") or n.get("name") or nid or "?")
        raw_mac = str(n.get("mac") or "").strip().upper()
        single_macs = [m.strip() for m in re.split(r"[/,\s]+", raw_mac) if re.match(r"^[0-9A-F]{2}(:[0-9A-F]{2}){5}$", m.strip())]
        ips = _node_ips(n)
        primary_ip = ips[0] if ips else ""
        if primary_ip:
            try:
                ipaddress.IPv4Address(primary_ip)
                if n.get("online") or n.get("dhcpStatic"):
                    ip_to_online_nodes.setdefault(primary_ip, []).append((nid or lbl, lbl, single_macs[0] if single_macs else ""))
            except ValueError:
                pass
            for sm in single_macs:
                mac_to_nodes.setdefault(sm, {})[nid or lbl] = primary_ip
        for ip_s in ips:
            try:
                addr = ipaddress.IPv4Address(ip_s)
            except ValueError:
                continue
            net = net_for(addr)
            s = subnets.setdefault(str(net), {"net": net, "used": set(), "online": 0, "static": 0})
            s["used"].add(int(addr))
            if n.get("online"):
                s["online"] += 1
            if n.get("dhcpStatic"):
                s["static"] += 1

    conflicts = []
    for ip, entries in ip_to_online_nodes.items():
        ids = list(dict.fromkeys(e[0] for e in entries))
        macs = {e[2] for e in entries}
        # Two or more devices on one IP is a conflict unless every record carries the same MAC (one device
        # listed twice). It used to be hidden whenever only one of the two had a MAC.
        if len(ids) > 1 and not (len(macs) == 1 and "" not in macs):
            conflicts.append({"ip": ip, "devices": list(dict.fromkeys(e[1] for e in entries))})

    mac_flaps = [
        {"mac": m, "ips": sorted(set(node_ips.values()))}
        for m, node_ips in mac_to_nodes.items()
        if len(node_ips) > 1 and len(set(node_ips.values())) > 1
    ]

    for net in nets:  # configured but still empty networks are worth listing too
        subnets.setdefault(str(net), {"net": net, "used": set(), "online": 0, "static": 0})

    subnet_list = []
    for cidr, info in sorted(subnets.items(), key=lambda kv: (int(kv[1]["net"].network_address), kv[1]["net"].prefixlen)):
        net = info["net"]
        if net.prefixlen >= 31:
            first, last = int(net.network_address), int(net.broadcast_address)
        else:
            first, last = int(net.network_address) + 1, int(net.broadcast_address) - 1
        size = max(0, last - first + 1)
        used = {u for u in info["used"] if first <= u <= last}
        next_free = None
        for v in range(first, last + 1):
            if v in used or (pool and pool[0] <= v <= pool[1]):
                continue  # skip addresses in use and the DHCP pool (the router hands those out)
            if net.prefixlen < 31 and v == first:
                continue  # usually the gateway
            next_free = str(ipaddress.IPv4Address(v))
            break
        subnet_list.append({
            "cidr": cidr,
            "size": size,
            "used": len(used),
            "free": max(0, size - len(used)),
            "pct": round((len(used) / size) * 100.0, 1) if size else 0.0,
            "online": info["online"],
            "static": info["static"],
            "nextFreeIp": next_free,
        })

    return {
        "ok": True,
        "subnets": subnet_list,
        "conflicts": conflicts[:20],
        "macFlaps": mac_flaps[:20],
    }


def export_netbox_csv(topology: dict[str, Any]) -> str:
    """NetBox IP-address import columns. Role / tenant were filled with our category and room, which NetBox rejects
    (its IP roles are loopback, vip, ...); every address got /24; only the first IPv4 was exported."""
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["address", "status", "dns_name", "description"])
    nets = _configured_networks(topology)
    for n in (topology or {}).get("nodes") or []:
        name = str(n.get("label") or n.get("name") or "")
        desc = str(n.get("notes") or n.get("vendor") or "")
        for ip_s in _node_ips(n):
            try:
                addr = ipaddress.ip_address(ip_s)
            except ValueError:
                continue
            if addr.version == 4:
                plen = max((nt.prefixlen for nt in nets if addr in nt), default=24)
            else:
                plen = 64
            w.writerow([f"{addr}/{plen}", "active", csv_cell(name), csv_cell(desc)])
    return buf.getvalue()


def import_netbox_csv(csv_text: str, topology: dict[str, Any]) -> dict[str, Any]:
    reader = csv.DictReader(io.StringIO(csv_text or ""))
    # NetBox and spreadsheets differ in header case and spacing ("Address", "DNS name"): normalise them
    norm = lambda k: re.sub(r"[^a-z0-9]", "", str(k or "").lower())
    nodes = topology.setdefault("nodes", [])
    # Nodes keep their addresses in "ips"; matching on "ip" only turned every row into a duplicate node.
    by_ip: dict[str, dict[str, Any]] = {}
    for n in nodes:
        for ip_s in _node_ips(n):
            by_ip.setdefault(ip_s, n)
    added = updated = skipped = 0
    seen_address_column = False
    for raw_row in reader:
        row = {norm(k): (v or "").strip() for k, v in raw_row.items() if k}
        raw_addr = row.get("address") or row.get("ipaddress") or row.get("ip") or ""
        if raw_addr:
            seen_address_column = True
        ip_s = raw_addr.split("/", 1)[0].strip()
        try:
            ip_s = str(ipaddress.ip_address(ip_s))
        except ValueError:
            skipped += 1
            continue
        name = row.get("dnsname") or row.get("name") or row.get("hostname") or ip_s
        desc = row.get("description") or row.get("notes") or ""
        if ip_s in by_ip:
            node = by_ip[ip_s]
            changed = False
            if desc and not node.get("notes"):
                node["notes"] = desc
                changed = True
            if name and name != ip_s and not node.get("label"):
                node["label"] = name
                changed = True
            updated += 1 if changed else 0
        else:
            nodes.append({
                "id": f"csv-{re.sub(r'[^0-9a-fA-F]', '-', ip_s)}",
                "label": name,
                "name": name,
                "ips": [ip_s],
                "room": row.get("room") or row.get("site") or "Imported",
                "category": "unknown",
                # the CSV's status says nothing about whether the device is reachable now
                "notes": desc,
                "x": 140 + (len(nodes) % 8) * 140,
                "y": 120 + (len(nodes) // 8) * 90,
            })
            by_ip[ip_s] = nodes[-1]
            added += 1
    if not seen_address_column and (added + updated) == 0:
        return {"ok": False, "error": "No address column found: the CSV needs an 'address' (or 'ip') column.", "added": 0, "updated": 0}
    return {"ok": True, "added": added, "updated": updated, "skipped": skipped}


def _route_ipam_summary(req: Any) -> None:
    req.send(200, build_ipam_pro_summary(req.topology()))


def _route_ipam_netbox_csv(req: Any) -> None:
    csv_bytes = export_netbox_csv(req.topology()).encode("utf-8")
    req.send_bytes(200, "text/csv; charset=utf-8", csv_bytes,
                   {"Content-Disposition": 'attachment; filename="lannoc-netbox-ipam.csv"'})


def _route_ipam_import_csv(req: Any) -> None:
    try:
        body = req.body(allow_empty=False)
        with req.service("scan_lock"):  # a scan saving its older copy of the map would undo the import
            topo = req.topology()
            res = import_netbox_csv(str(body.get("csv") or ""), topo)
            if res.get("ok") and (res.get("added") or res.get("updated")):
                req.service("save_topology")(topo)
        req.send(200 if res.get("ok") else 400, res)
    except Exception as exc:
        req.send(400, {"ok": False, "error": str(exc)})


# HTTP routes (modules/core/lannoc_router.py)
ROUTES = [
    ("GET",  "/api/v38/ipam/summary",    _route_ipam_summary,    None),
    ("GET",  "/api/v38/ipam/netbox.csv", _route_ipam_netbox_csv, None),
    ("POST", "/api/v38/ipam/import-csv", _route_ipam_import_csv, None),
]
