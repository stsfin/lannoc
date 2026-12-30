"""The SSDP search for devices that announce themselves (/api/discover-services)."""
from __future__ import annotations

import os
import re
import select
import socket
import subprocess
import time
from typing import Any

from z9_common import KeyedError
from z9_router import error_answer


def _local_ipv4_addresses() -> set[str]:
    own: set[str] = set()
    try:
        own.update(ip for ip in socket.gethostbyname_ex(socket.gethostname())[2] if not ip.startswith("127."))
    except OSError:
        pass
    if os.name != "nt":
        try:
            out = subprocess.check_output(["ip", "-4", "-o", "addr", "show"], text=True, timeout=2.0, stderr=subprocess.DEVNULL)
            for m in re.finditer(r"\binet\s+(\d+\.\d+\.\d+\.\d+)/", out):
                ip = m.group(1)
                if not ip.startswith("127."):
                    own.add(ip)
        except (OSError, subprocess.SubprocessError):
            pass
    return own


def discover_ssdp_services(timeout_sec: float = 1.5) -> list[dict[str, Any]]:
    """Send SSDP M-SEARCH multicast discovery to 239.255.255.250:1900."""
    msg = (
        "M-SEARCH * HTTP/1.1\r\n"
        "HOST: 239.255.255.250:1900\r\n"
        "MAN: \"ssdp:discover\"\r\n"
        "MX: 1\r\n"
        "ST: ssdp:all\r\n\r\n"
    ).encode("ascii")
    found: dict[str, dict[str, Any]] = {}
    # On every network the server is in: without an address the system sends it to one of them only.
    own = _local_ipv4_addresses()
    socks: list[socket.socket] = []
    sent: Exception | None = None
    try:
        for ip in ["", *sorted(own)]:
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM, socket.IPPROTO_UDP)
            socks.append(s)
            try:
                if ip:
                    s.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_IF, socket.inet_aton(ip))
                s.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_TTL, 2)
                s.sendto(msg, ("239.255.255.250", 1900))
            except OSError as exc:
                sent = exc
                socks.remove(s)
                s.close()
        if not socks:
            raise KeyedError("commonWrFailed", f"SSDP did not answer: {sent}", {"vendor": "SSDP", "detail": str(sent)})
        deadline = time.monotonic() + max(0.5, min(4.0, timeout_sec))
        while (left := deadline - time.monotonic()) > 0:
            for s in select.select(socks, [], [], left)[0]:
                try:
                    pkt, addr = s.recvfrom(4096)
                except OSError:  # Windows says so when a device refused an earlier packet
                    continue
                txt = pkt.decode("utf-8", errors="replace")
                said = {k: (m.group(1).strip()[:120] if (m := re.search(rf"^{k}:\s*(.+)$", txt, re.IGNORECASE | re.MULTILINE)) else "") for k in ("SERVER", "ST", "LOCATION")}
                entry = found.setdefault(addr[0], {"ip": addr[0], "server": "", "st": "", "location": "", "locations": [], "services": []})
                for key, val in (("server", said["SERVER"][:80]), ("st", said["ST"][:80]), ("location", said["LOCATION"])):
                    entry[key] = entry[key] or val
                if said["LOCATION"] and said["LOCATION"] not in entry["locations"] and len(entry["locations"]) < 8:
                    entry["locations"].append(said["LOCATION"])
                if said["ST"] and said["ST"] not in entry["services"] and len(entry["services"]) < 30:
                    entry["services"].append(said["ST"])
    finally:
        for s in socks:
            s.close()
    return list(found.values())


def _route_discover(req: Any) -> None:
    try:
        req.send(200, {"ok": True, "found": discover_ssdp_services(1.5)})
    except Exception as exc:
        req.send(200, {"found": [], **error_answer(exc, "discover-services")})


# HTTP routes (modules/core/z9_router.py)
ROUTES = [
    ("POST", "/api/discover-services", _route_discover, None),
]
