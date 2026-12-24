"""IPAM tools: subnet calculator, addresses of devices that have been gone for long, and the DNS export of the map."""
from __future__ import annotations

import csv
import datetime
import io
import ipaddress
import re
import time
import unicodedata
from typing import Any

from lannoc_common import KeyedError
from lannoc_msp_fleet_data import node_kind


def calculate_subnet_cidr(cidr: str, split_prefix: int | None = None) -> dict[str, Any]:
    try:
        net = ipaddress.ip_network(str(cidr or "192.168.1.0/24").strip(), strict=False)
    except Exception as exc:
        return {"ok": False, "error_key": "ipamErrCidr", "error": f"Not a network in CIDR form: {exc}"}
    # computed, not listed (listing hosts() was skipped above 65536 addresses, and was wrong for IPv6)
    if net.version == 4 and net.prefixlen < 31:
        first_usable, last_usable = str(net.network_address + 1), str(net.broadcast_address - 1)
        usable_count = net.num_addresses - 2
    elif net.version == 6 and net.prefixlen < 127:
        # IPv6 has no broadcast; the subnet-router anycast address (the first one) is not a host
        first_usable, last_usable = str(net.network_address + 1), str(net.broadcast_address)
        usable_count = net.num_addresses - 1
    else:
        first_usable, last_usable = str(net.network_address), str(net.broadcast_address)
        usable_count = net.num_addresses
    subnets: list[str] = []
    subnet_total = 0
    split_error = ""
    split_params: dict[str, int] = {}
    if split_prefix is not None:
        sp = int(split_prefix)
        if net.prefixlen < sp <= net.max_prefixlen:
            subnet_total = 2 ** (sp - net.prefixlen)
            for idx, sub in enumerate(net.subnets(new_prefix=sp)):
                if idx >= 256:
                    break
                subnets.append(str(sub))
        else:
            split_params = {"min": net.prefixlen, "max": net.max_prefixlen}
            split_error = f"Split prefix must be longer than /{net.prefixlen} and at most /{net.max_prefixlen}"
    return {
        "ok": True,
        "cidr": str(net),
        "network": str(net.network_address),
        "broadcast": str(net.broadcast_address),
        "netmask": str(net.netmask),
        "prefixlen": net.prefixlen,
        "total_addresses": net.num_addresses,
        "usable_hosts": usable_count,
        "usable_text": str(usable_count),  # a browser rounds the size of an IPv6 network
        "first_usable": first_usable,
        "last_usable": last_usable,
        "subnets": subnets,
        "subnet_total": subnet_total,  # the list stops at 256; this says how many there are
        "split_error": split_error,
        **({"split_error_key": "ipamErrSplit", "split_error_params": split_params} if split_error else {}),
    }


def find_stale_reserved_ips(topology: dict[str, Any] | None, stale_days: int = 60) -> dict[str, Any]:
    now_ts = time.time()
    cutoff = now_ts - max(1, int(stale_days)) * 86400
    nodes = (topology or {}).get("nodes") if isinstance(topology, dict) else []
    stale: list[dict[str, Any]] = []
    for n in (nodes if isinstance(nodes, list) else []):
        if not isinstance(n, dict):
            continue
        if n.get("online", True):
            continue
        ls = n.get("lastSeenTs") or n.get("last_seen_ts") or 0
        if not ls and n.get("lastSeen"):
            # nodes only carry an ISO "lastSeen", so this check never found anything
            try:
                dt = datetime.datetime.fromisoformat(str(n["lastSeen"]).replace("Z", "+00:00"))
                if dt.tzinfo is None:
                    dt = dt.astimezone()
                ls = dt.timestamp()
            except ValueError:
                ls = 0
        if isinstance(ls, (int, float)) and 0 < ls < cutoff:
            ip = str(n.get("ip") or ((n.get("ips") or [""])[0] if isinstance(n.get("ips"), list) else ""))
            stale.append({
                "id": str(n.get("id") or ""),
                "label": str(n.get("label") or ip or "Device"),
                "ip": ip,
                "mac": str(n.get("mac") or ""),
                "days_offline": int((now_ts - float(ls)) // 86400),
            })
    stale.sort(key=lambda x: -x["days_offline"])
    return {"ok": True, "stale_days": stale_days, "count": len(stale), "items": stale}


_LABEL_RE = re.compile(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?")


def _host_name(node: dict[str, Any]) -> str:
    """The name of a device as one DNS label: "Työhuone" is tyohuone, and the host name nas.example.lan is nas."""
    full = str(node.get("hostname") or "").strip().rstrip(".")
    try:
        ipaddress.ip_address(full)
    except ValueError:
        full = full.split(".")[0]
    text = unicodedata.normalize("NFKD", full or str(node.get("label") or node.get("id") or ""))
    text = re.sub(r"[^a-zA-Z0-9]+", "-", "".join(c for c in text if not unicodedata.combining(c)))
    return text.strip("-").lower()[:48].strip("-") or "host"


def export_dns_zone(topology: dict[str, Any] | None, fmt: str = "bind", domain: str = "lan.local", ns_host: str = "") -> tuple[str, str]:
    """KeyedError for a domain or name server that would give a file no DNS server accepts."""
    dom, ns = str(domain or "lan.local").strip().strip(".").lower() or "lan.local", str(ns_host or "").strip()
    if len(dom) > 200 or not all(_LABEL_RE.fullmatch(p) for p in dom.split(".")):
        raise KeyedError("ipamErrDomain", "Give a domain such as home.arpa: letters, digits, hyphens and dots.")
    if ns:
        try:
            ns = str(ipaddress.ip_address(ns))
        except ValueError:
            raise KeyedError("ipamErrNs", "Give the IP address of the name server. A BIND zone does not load without it.") from None
    f = str(fmt or "bind").lower()
    nodes = (topology or {}).get("nodes") if isinstance(topology, dict) else []
    entries: list[tuple[str, str, str]] = []
    used_names: dict[str, str] = {"ns1": ""} if ns else {}  # ns1 is the name server of the zone
    for n in (nodes if isinstance(nodes, list) else []):
        if not isinstance(n, dict) or node_kind(n) == "wan":  # the internet is on the map, but not in this zone
            continue
        ips = [str(x).strip() for x in ([n.get("ip")] + list(n.get("ips") or [] if isinstance(n.get("ips"), list) else [])) if x]
        ips = list(dict.fromkeys(ips))
        if not ips:
            continue
        host = _host_name(n)
        nid = str(n.get("id") or host)
        if used_names.get(host, nid) != nid:  # two devices called "Cam" became two "cam" records
            i = 2
            while f"{host}-{i}" in used_names:
                i += 1
            host = f"{host}-{i}"
        used_names[host] = nid
        mac = str(n.get("mac") or "").strip()
        mac = mac if re.fullmatch(r"[0-9A-Fa-f:.-]{12,23}", mac) else ""
        for ip in ips:
            try:
                ipaddress.ip_address(ip)
            except ValueError:
                continue
            entries.append((host, ip, mac))

    if f == "dnsmasq" or f == "pihole":
        lines = [f"# Z9 Control Center: dnsmasq / Pi-hole export ({dom})"] + [f"address=/{h}.{dom}/{ip}" for h, ip, _ in entries]
        return "\n".join(lines) + "\n", "text/plain; charset=utf-8"
    if f == "adguard":
        lines = [f"# Z9 Control Center: AdGuard Home rewrites ({dom})"] + [f"||{h}.{dom}^$dnsrewrite={ip}" for h, ip, _ in entries]
        return "\n".join(lines) + "\n", "text/plain; charset=utf-8"
    if f == "csv":
        buf = io.StringIO()
        w = csv.writer(buf)
        w.writerow(["Hostname", "FQDN", "IP", "MAC"])
        for h, ip, mac in entries:
            w.writerow([h, f"{h}.{dom}", ip, mac])
        return buf.getvalue(), "text/csv; charset=utf-8"
    # Default: BIND zone file
    serial = time.strftime("%Y%m%d%H")  # changes on every export hour, so secondaries pick up new records
    if not ns and "ns1" not in used_names:
        raise KeyedError("ipamErrNs", "Give the IP address of the name server. A BIND zone does not load without it.")
    lines = [
        f"$ORIGIN {dom}.",
        "$TTL 300",
        f"@ IN SOA ns1.{dom}. hostmaster.{dom}. ( {serial} 3600 600 604800 300 )",
        f"@ IN NS ns1.{dom}.",
    ]
    if ns:  # glue for the name server the zone points at (it was declared but never defined)
        lines.append(f"{'ns1':<28} IN {'AAAA' if ':' in ns else 'A'} {ns}")
    lines += [f"{h:<28} IN {'AAAA' if ':' in ip else 'A'} {ip}" for h, ip, _ in entries]
    return "\n".join(lines) + "\n", "text/plain; charset=utf-8"


# --- routes --------------------------------------------------------------------------------------------------------

def _route_calc(req: Any) -> None:
    split = req.query("split").strip()
    req.send_result(calculate_subnet_cidr(req.query("cidr", "192.168.1.0/24"), split_prefix=int(split) if split.isdigit() else None))


def _days(text: str) -> int:
    return max(1, min(3650, int(text))) if text.isdigit() else 60


def _route_stale(req: Any) -> None:
    req.send(200, find_stale_reserved_ips(req.topology(), stale_days=_days(req.query("days", "60"))))


def _route_export_dns(req: Any) -> None:
    text, ctype = export_dns_zone(req.topology(), fmt=req.query("format", "bind"), domain=req.query("domain", "lan.local"), ns_host=req.query("ns")[:64])
    req.send_bytes(200, ctype, text.encode("utf-8"), {"Content-Disposition": f'attachment; filename="{_FILE_NAMES.get(req.query("format", "bind").lower(), "lan.zone")}"'})


_FILE_NAMES = {"pihole": "pihole-dnsmasq.conf", "dnsmasq": "pihole-dnsmasq.conf", "adguard": "adguard-rewrites.txt", "csv": "dhcp-dns-export.csv"}

ROUTES = [
    ("GET", "/api/v62/ipam/calc",       _route_calc, None),
    ("GET", "/api/v62/ipam/stale",      _route_stale, None),
    ("GET", "/api/v62/ipam/export-dns", _route_export_dns, None),
]
