"""MikroTik Neighbor Discovery Protocol (MNDP, UDP port 5678) parser and passive/active listener.

Used by MikroTik SwOS switches (which do not expose an SNMP LLDP/CDP neighbour table) and RouterOS
devices to advertise their MAC, identity, board model, SwOS/RouterOS version, interface, and IP.
Zero external dependencies (Python stdlib only).
"""
from __future__ import annotations

import ipaddress
import socket
import struct
import time
from typing import Any

MNDP_PORT = 5678

# MNDP TLV type IDs
TLV_MAC = 1
TLV_IDENTITY = 5
TLV_VERSION = 7
TLV_PLATFORM = 8
TLV_UPTIME = 10
TLV_SOFTWARE_ID = 11
TLV_BOARD = 12
TLV_IPV6 = 15
TLV_INTERFACE = 16
TLV_IPV4 = 17


def parse_mndp_packet(data: bytes, source_ip: str = "") -> dict[str, Any] | None:
    """Decode a raw MNDP UDP payload into a structured neighbor dict, or None if invalid."""
    if not isinstance(data, (bytes, bytearray)) or len(data) < 4:
        return None
    _ptype, ttl, seq = struct.unpack("!BBH", data[:4])
    off = 4
    out: dict[str, Any] = {
        "protocol": "MNDP",
        "sourceIp": str(source_ip or ""),
        "ttl": ttl,
        "seq": seq,
        "mac": "",
        "identity": "",
        "version": "",
        "platform": "",
        "board": "",
        "interface": "",
        "ip": str(source_ip or ""),
        "ipv6": "",
        "uptimeSec": None,
        "softwareId": "",
    }
    tlv_count = 0
    while off + 4 <= len(data):
        tlv_type, tlv_len = struct.unpack("!HH", data[off:off + 4])
        off += 4
        if off + tlv_len > len(data):
            break
        val = data[off:off + tlv_len]
        off += tlv_len
        tlv_count += 1
        if tlv_type == TLV_MAC and len(val) == 6:
            out["mac"] = ":".join(f"{b:02x}" for b in val)
        elif tlv_type == TLV_IDENTITY:
            out["identity"] = val.decode("utf-8", "replace").strip("\x00 ")
        elif tlv_type == TLV_VERSION:
            out["version"] = val.decode("utf-8", "replace").strip("\x00 ")
        elif tlv_type == TLV_PLATFORM:
            out["platform"] = val.decode("utf-8", "replace").strip("\x00 ")
        elif tlv_type == TLV_BOARD:
            out["board"] = val.decode("utf-8", "replace").strip("\x00 ")
        elif tlv_type == TLV_SOFTWARE_ID:
            out["softwareId"] = val.decode("utf-8", "replace").strip("\x00 ")
        elif tlv_type == TLV_INTERFACE:
            out["interface"] = val.decode("utf-8", "replace").strip("\x00 ")
        elif tlv_type == TLV_UPTIME and len(val) == 4:
            out["uptimeSec"] = struct.unpack("<I", val)[0]
        elif tlv_type == TLV_IPV4 and len(val) == 4:
            out["ip"] = str(ipaddress.IPv4Address(val))
        elif tlv_type == TLV_IPV6 and len(val) == 16:
            out["ipv6"] = str(ipaddress.IPv6Address(val))
    if not tlv_count or not (out["mac"] or out["identity"]):
        return None
    return out


def build_mndp_packet(
    mac: str = "",
    identity: str = "",
    version: str = "",
    platform: str = "MikroTik",
    board: str = "",
    interface: str = "",
    ipv4: str = "",
    uptime_sec: int | None = None,
    ttl: int = 120,
    seq: int = 1,
) -> bytes:
    """Build a valid MNDP binary packet (used for synthetic verification and tests)."""
    parts = [struct.pack("!BBH", 0, ttl & 0xFF, seq & 0xFFFF)]

    def _add(t: int, b: bytes) -> None:
        parts.append(struct.pack("!HH", t, len(b)) + b)

    if mac:
        raw_mac = bytes(int(x, 16) for x in mac.replace("-", ":").split(":"))
        if len(raw_mac) == 6:
            _add(TLV_MAC, raw_mac)
    if identity:
        _add(TLV_IDENTITY, identity.encode("utf-8"))
    if version:
        _add(TLV_VERSION, version.encode("utf-8"))
    if platform:
        _add(TLV_PLATFORM, platform.encode("utf-8"))
    if board:
        _add(TLV_BOARD, board.encode("utf-8"))
    if interface:
        _add(TLV_INTERFACE, interface.encode("utf-8"))
    if uptime_sec is not None:
        _add(TLV_UPTIME, struct.pack("<I", max(0, int(uptime_sec))))
    if ipv4:
        _add(TLV_IPV4, ipaddress.IPv4Address(ipv4).packed)
    return b"".join(parts)


def discover_mndp_neighbors(listen_sec: float = 1.5, bind_ip: str = "0.0.0.0") -> list[dict[str, Any]]:
    """Broadcast an MNDP probe and listen briefly on UDP 5678 for MikroTik SwOS/RouterOS neighbors."""
    dur = max(0.2, min(10.0, float(listen_sec or 1.5)))
    found: dict[str, dict[str, Any]] = {}
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
        except OSError:
            pass
        sock.bind((bind_ip, MNDP_PORT))
        try:
            sock.sendto(b"\x00\x00\x00\x00", ("255.255.255.255", MNDP_PORT))
        except OSError:
            pass
        deadline = time.monotonic() + dur
        while True:
            rem = deadline - time.monotonic()
            if rem <= 0:
                break
            sock.settimeout(min(0.4, rem))
            try:
                pkt, addr = sock.recvfrom(4096)
            except socket.timeout:
                continue
            except OSError:
                break
            parsed = parse_mndp_packet(pkt, source_ip=addr[0] if addr else "")
            if parsed:
                key = parsed["mac"] or parsed["identity"] or parsed["ip"]
                found[key] = parsed
    except OSError:
        return []
    finally:
        sock.close()
    return list(found.values())
