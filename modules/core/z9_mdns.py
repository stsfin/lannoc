"""The few parts of Bonjour (mDNS, RFC 6762) that Z9 needs: ask which devices offer a service, and read the answers."""
from __future__ import annotations

import select
import socket
import struct
import time
from collections.abc import Iterable
from typing import Any

GROUP = ("224.0.0.251", 5353)
A, PTR, TXT, SRV = 1, 12, 16, 33


def _query(names: Iterable[str | list[str]], rtype: int = PTR) -> bytes:
    questions = b""
    count = 0
    for name in names:
        labels = name.strip(".").split(".") if isinstance(name, str) else name  # the name of a device may hold a dot
        raw = [p.encode("utf-8")[:63] for p in labels]
        questions += b"".join(bytes([len(p)]) + p for p in raw) + b"\x00" + struct.pack(">HH", rtype, 1)
        count += 1
    return struct.pack(">HHHHHH", 0, 0, count, 0, 0, 0) + questions


def dns_name(pkt: bytes, at: int) -> tuple[list[str], int]:
    """The labels of a DNS name, and where the text after it starts. A name may point back to an earlier one."""
    labels: list[str] = []
    end = -1
    for _ in range(64):
        size = pkt[at]
        if size & 0xC0 == 0xC0:
            end = at + 2 if end < 0 else end
            at = (size & 0x3F) << 8 | pkt[at + 1]
        elif size == 0:
            return labels, at + 1 if end < 0 else end
        else:
            labels.append(pkt[at + 1:at + 1 + size].decode("utf-8", errors="replace"))
            at += 1 + size
    raise ValueError("a DNS name that never ends")


def _txt(raw: bytes) -> dict[str, str]:
    out: dict[str, str] = {}
    at = 0
    while at < len(raw) and len(out) < 40:
        key, _, val = raw[at + 1:at + 1 + raw[at]].partition(b"=")
        if key:
            out.setdefault(key.decode("utf-8", errors="replace").lower(), val.decode("utf-8", errors="replace"))
        at += 1 + raw[at]
    return out


def records(pkt: bytes) -> list[tuple[list[str], int, Any]]:
    """(name, type, content) of every PTR, TXT, SRV and A record. A broken packet gives what could be read."""
    out: list[tuple[list[str], int, Any]] = []
    try:
        questions, *counts = struct.unpack("!4H", pkt[4:12])
        at = 12
        for _ in range(questions):
            at = dns_name(pkt, at)[1] + 4
        for _ in range(sum(counts)):
            owner, at = dns_name(pkt, at)
            rtype, _cls, _ttl, size = struct.unpack("!HHIH", pkt[at:at + 10])
            at += 10
            if rtype == PTR:
                out.append((owner, PTR, dns_name(pkt, at)[0]))
            elif rtype == TXT:
                out.append((owner, TXT, _txt(pkt[at:at + size])))
            elif rtype == SRV:
                out.append((owner, SRV, dns_name(pkt, at + 6)[0]))
            elif rtype == A and size == 4:
                out.append((owner, A, socket.inet_ntoa(pkt[at:at + 4])))
            at += size
    except (IndexError, struct.error, ValueError, OSError):
        pass
    return out


def ptr_answers(pkt: bytes) -> list[tuple[str, str]]:
    """(service, instance name) for every PTR answer in an mDNS packet."""
    return [(".".join(owner), target[0] if target else "") for owner, rtype, target in records(pkt) if rtype == PTR]


def browse(services: list[str], timeout_sec: float = 1.5, own: Iterable[str] = ()) -> list[dict[str, Any]]:
    """Which devices offer these services ("_ipp._tcp.local"): [{"ip", "service", "name", "txt"}].

    own: the addresses of this server. The question goes out on each of those networks; without them the system picks one.
    A router that passes Bonjour between networks, or an Apple TV that speaks for a sleeping Mac, answers for others:
    the address in the answer counts then, not that of the sender."""
    found: dict[tuple[str, ...], dict[str, Any]] = {}
    wanted = {s.lower() for s in services}
    addresses: dict[str, str] = {}
    socks: list[socket.socket] = []
    asked: set[tuple[str, ...]] = set()
    try:
        for ip in sorted(set(own)) or [""]:
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM, socket.IPPROTO_UDP)
            try:
                if ip:
                    s.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_IF, socket.inet_aton(ip))
                s.sendto(_query(services), GROUP)
                socks.append(s)
            except OSError:
                s.close()
        deadline = time.monotonic() + max(0.4, min(4.0, timeout_sec))
        while socks and (left := deadline - time.monotonic()) > 0:
            for s in select.select(socks, [], [], left)[0]:
                try:
                    pkt, addr = s.recvfrom(9000)
                except OSError:  # Windows says so when a device refused an earlier packet
                    continue
                got = records(pkt)
                addresses.update({".".join(owner).lower(): val for owner, rtype, val in got if rtype == A})
                for owner, rtype, val in got:
                    if rtype == PTR and ".".join(owner).lower() in wanted and val and len(found) < 1000:
                        found.setdefault(tuple(val), {"sender": addr[0], "service": ".".join(owner).lower(), "name": val[0], "txt": {}, "host": ""})
                for owner, rtype, val in got:
                    entry = found.get(tuple(owner))
                    if entry and rtype == TXT:
                        entry["txt"] = val
                    elif entry and rtype == SRV:
                        entry["host"] = ".".join(val).lower()
                for inst, entry in found.items():  # a device that has only said its name is asked once for the rest
                    if entry["sender"] == addr[0] and inst not in asked and not entry["txt"]:
                        asked.add(inst)
                        try:
                            s.sendto(_query([list(inst)], TXT), GROUP)
                        except (OSError, ValueError):
                            pass
    finally:
        for s in socks:
            s.close()
    return [{"ip": addresses.get(e["host"]) or e["sender"], "service": e["service"], "name": e["name"], "txt": e["txt"]} for e in found.values()]
