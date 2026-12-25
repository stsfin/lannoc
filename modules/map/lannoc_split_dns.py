"""The split-DNS check (/api/v40/dns-studio): what the own resolver and two public ones answer for a name."""
from __future__ import annotations

import ipaddress
import secrets
import socket
import struct
from typing import Any


def _udp_dns_a_query(domain: str, resolver_ip: str, timeout: float = 2.0) -> list[str]:
    txid = secrets.randbelow(65535)
    header = struct.pack(">HHHHHH", txid, 0x0100, 1, 0, 0, 0)
    # "idna" turns ä into the form that DNS uses, and refuses a part that is too long
    qname = b"".join(bytes([len(p)]) + p for p in domain.strip(".").encode("idna").split(b".") if p) + b"\x00"
    packet = header + qname + struct.pack(">HH", 1, 1)  # QTYPE=A, QCLASS=IN
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.settimeout(timeout)
    try:
        sock.sendto(packet, (resolver_ip, 53))
        data, _ = sock.recvfrom(1024)
    finally:
        sock.close()
    if len(data) < 12 or data[:2] != header[:2]:
        raise ValueError("Not an answer to this question")
    ancount = struct.unpack(">H", data[6:8])[0]
    idx = 12
    while idx < len(data) and data[idx] != 0:
        idx += data[idx] + 1
    idx += 5  # null + QTYPE + QCLASS
    ips: list[str] = []
    for _ in range(ancount):
        if idx + 12 > len(data):
            break
        if (data[idx] & 0xC0) == 0xC0:
            idx += 2
        else:
            while idx < len(data) and data[idx] != 0:
                idx += data[idx] + 1
            idx += 1
        if idx + 10 > len(data):
            break
        rtype, _rclass, _ttl, rdlen = struct.unpack(">HHIH", data[idx:idx + 10])
        idx += 10
        if rtype == 1 and rdlen == 4 and idx + 4 <= len(data):
            ips.append(socket.inet_ntoa(data[idx:idx + 4]))
        idx += rdlen
    return ips


def run_split_dns_check(domain: str) -> dict[str, Any]:
    dom = str(domain or "").strip()
    if not dom:
        raise ValueError("Hostname / domain is required")
    local_ips: list[str] = []
    try:
        local_ips = sorted({ai[4][0] for ai in socket.getaddrinfo(dom, None, socket.AF_INET)})
    except Exception:
        pass
    answers: dict[str, list[str]] = {}  # only the resolvers that answered; an empty list means "no such name"
    for resolver in ("1.1.1.1", "8.8.8.8"):
        try:
            answers[resolver] = sorted(set(_udp_dns_a_query(dom, resolver)))
        except Exception:
            pass
    cf_ips, gg_ips = answers.get("1.1.1.1", []), answers.get("8.8.8.8", [])
    sinkholed = any(ip in ("0.0.0.0", "127.0.0.1") for ip in local_ips)
    # Split DNS: the local resolver knows a private address that the public ones do not give. Two different public
    # addresses prove nothing, because large sites answer everyone differently.
    public = {ip for ips in answers.values() for ip in ips}
    split_detected = bool(answers) and not sinkholed and any(not ipaddress.ip_address(ip).is_global and ip not in public for ip in local_ips)
    return {
        "ok": True,
        "domain": dom,
        "local": local_ips,
        "cloudflare": cf_ips,
        "google": gg_ips,
        "answered": sorted(answers),
        "sinkholed": sinkholed,
        "splitDns": split_detected,
    }


def _route_dns_studio(req: Any) -> None:
    try:
        body = req.body(allow_empty=False)
        req.send(200, run_split_dns_check(str(body.get("domain") or "")))
    except Exception as exc:
        req.send(400, {"ok": False, "error": str(exc)})


# HTTP routes (modules/core/lannoc_router.py)
ROUTES = [
    ("POST", "/api/v40/dns-studio",         _route_dns_studio,         None),
]
