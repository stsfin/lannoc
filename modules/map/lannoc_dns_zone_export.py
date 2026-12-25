"""DNS export of the map (/api/v62/ipam/export-dns): a BIND zone, dnsmasq / Pi-hole, AdGuard Home or CSV."""
from __future__ import annotations

import csv
import io
import ipaddress
import re
import time
import unicodedata
from typing import Any

from lannoc_common import KeyedError
from lannoc_msp_fleet_data import node_kind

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


def _route_export_dns(req: Any) -> None:
    text, ctype = export_dns_zone(req.topology(), fmt=req.query("format", "bind"), domain=req.query("domain", "lan.local"), ns_host=req.query("ns")[:64])
    req.send_bytes(200, ctype, text.encode("utf-8"), {"Content-Disposition": f'attachment; filename="{_FILE_NAMES.get(req.query("format", "bind").lower(), "lan.zone")}"'})


_FILE_NAMES = {"pihole": "pihole-dnsmasq.conf", "dnsmasq": "pihole-dnsmasq.conf", "adguard": "adguard-rewrites.txt", "csv": "dhcp-dns-export.csv"}


# HTTP routes (modules/core/lannoc_router.py)
ROUTES = [
    ("GET", "/api/v62/ipam/export-dns", _route_export_dns, None),
]
