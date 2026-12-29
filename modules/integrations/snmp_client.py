#!/usr/bin/env python3
"""
Lightweight, zero-dependency SNMPv1 / SNMPv2c client for Z9 Control Center.

Implements BER/ASN.1 encoding & decoding over UDP for:
  - GET (single OID) & GETNEXT (subtree walk)
  - Standard health OIDs (MIB-II system + IF-MIB interface summary)
  - Custom per-device OID queries configured in Settings
"""

from __future__ import annotations

import datetime
import os
import random
import socket
import struct
import time
from dataclasses import dataclass, field
from typing import Any

from z9_client_sync import NoneAnswered, client_state, error_line, failed, form, problem, read_all, refusal, switched_off, synced
from z9_common import KeyedError, first_node_ip

# Standard MIB-II / IF-MIB OIDs
OID_SYS_DESCR = "1.3.6.1.2.1.1.1.0"
OID_SYS_OBJECT_ID = "1.3.6.1.2.1.1.2.0"
OID_SYS_UPTIME = "1.3.6.1.2.1.1.3.0"
OID_SYS_NAME = "1.3.6.1.2.1.1.5.0"
OID_IF_NUMBER = "1.3.6.1.2.1.2.1.0"
OID_IF_OPER_STATUS_PREFIX = "1.3.6.1.2.1.2.2.1.8"  # 1=up, 2=down

# ASN.1 BER tags
TAG_INTEGER = 0x02
TAG_OCTET_STRING = 0x04
TAG_NULL = 0x05
TAG_OID = 0x06
TAG_SEQUENCE = 0x30
TAG_IPADDRESS = 0x40
TAG_COUNTER32 = 0x41
TAG_GAUGE32 = 0x42
TAG_TIMETICKS = 0x43
TAG_OPAQUE = 0x44
TAG_COUNTER64 = 0x46
TAG_NO_SUCH_OBJECT = 0x80
TAG_NO_SUCH_INSTANCE = 0x81
TAG_END_OF_MIB = 0x82
TAG_GET_REQUEST = 0xA0
TAG_GETNEXT_REQUEST = 0xA1
TAG_GET_RESPONSE = 0xA2
TAG_SET_REQUEST = 0xA3
TAG_GETBULK_REQUEST = 0xA5


def validate_snmp_host(host: str) -> str:
    h = str(host or "").strip()
    if not h:
        raise KeyedError("hwErrHost", "Enter the device's host name or IP address.")
    if len(h) > 253 or any(c.isspace() for c in h):
        raise KeyedError("shErrHost", "SNMP: type only an IP address or a host name, without http://, a port or a path.", {"name": "SNMP"})
    return h


def _peer(host: str, port: int) -> tuple[int, Any]:
    """(kind of socket, address to send to) of a device. A name with both an IPv4 and an IPv6 address is asked over IPv4."""
    found = socket.getaddrinfo(host, port, type=socket.SOCK_DGRAM)
    family, _type, _proto, _name, address = min(found, key=lambda a: a[0] != socket.AF_INET)
    return family, address


def validate_oid(oid: str) -> str:
    o = str(oid or "").strip().lstrip(".")
    parts = o.split(".")
    if len(parts) < 2 or not all(p.isdigit() for p in parts):
        raise KeyedError("snmpErrOid", f"This is not an OID: {oid}", {"oid": str(oid)})
    return ".".join(str(int(p)) for p in parts)


def _encode_length(n: int) -> bytes:
    if n < 0x80:
        return bytes([n])
    raw = n.to_bytes((n.bit_length() + 7) // 8, "big")
    return bytes([0x80 | len(raw)]) + raw


def _tlv(tag: int, payload: bytes) -> bytes:
    return bytes([tag]) + _encode_length(len(payload)) + payload


def _encode_int(val: int) -> bytes:
    if val == 0:
        return _tlv(TAG_INTEGER, b"\x00")
    neg = val < 0
    length = max(1, (val.bit_length() + 8) // 8)
    raw = val.to_bytes(length, "big", signed=True)
    # Trim redundant leading 0x00 / 0xFF
    while len(raw) > 1:
        if not neg and raw[0] == 0x00 and (raw[1] & 0x80) == 0:
            raw = raw[1:]
        elif neg and raw[0] == 0xFF and (raw[1] & 0x80) != 0:
            raw = raw[1:]
        else:
            break
    return _tlv(TAG_INTEGER, raw)


def _encode_oid(oid: str) -> bytes:
    arcs = [int(x) for x in validate_oid(oid).split(".")]
    out = bytearray()
    for arc in (arcs[0] * 40 + arcs[1], *arcs[2:]):  # the first two share a number, which can be large below 2.
        if arc < 0x80:
            out.append(arc)
        else:
            chunks = []
            v = arc
            while v > 0:
                chunks.append(v & 0x7F)
                v >>= 7
            chunks.reverse()
            for i, c in enumerate(chunks):
                out.append(c | (0x80 if i < len(chunks) - 1 else 0))
    return _tlv(TAG_OID, bytes(out))


def _decode_length(buf: bytes, idx: int) -> tuple[int, int]:
    if idx < 0 or idx >= len(buf):
        raise ValueError("Truncated BER length")
    b = buf[idx]
    idx += 1
    if b < 0x80:
        return b, idx
    num_bytes = b & 0x7F
    if num_bytes == 0 or num_bytes > 4 or idx + num_bytes > len(buf):
        raise ValueError("Invalid or truncated BER length")
    val = int.from_bytes(buf[idx:idx + num_bytes], "big")
    return val, idx + num_bytes


def _decode_tlv(buf: bytes, idx: int) -> tuple[int, bytes, int]:
    if idx < 0 or idx >= len(buf):
        raise ValueError("Truncated BER TLV")
    tag = buf[idx]
    length, pos = _decode_length(buf, idx + 1)
    end = pos + length
    if end > len(buf):
        raise ValueError("BER TLV length exceeds buffer")
    return tag, buf[pos:end], end


def _decode_oid(payload: bytes) -> str:
    if not payload:
        return ""
    arcs: list[int] = []
    val = 0
    for b in payload:
        val = (val << 7) | (b & 0x7F)
        if not (b & 0x80):
            arcs += [val] if arcs else [min(val // 40, 2), val - 40 * min(val // 40, 2)]
            val = 0
    return ".".join(str(a) for a in arcs)


def _decode_value(tag: int, payload: bytes) -> Any:
    if tag == TAG_INTEGER:
        return int.from_bytes(payload or b"\x00", "big", signed=True)
    if tag in (TAG_COUNTER32, TAG_GAUGE32, TAG_TIMETICKS, TAG_COUNTER64):
        return int.from_bytes(payload or b"\x00", "big", signed=False)
    if tag == TAG_IPADDRESS and len(payload) == 4:
        return ".".join(str(b) for b in payload)
    if tag == TAG_OID:
        return _decode_oid(payload)
    if tag == TAG_OCTET_STRING:
        if len(payload) == 6 and any(b < 32 or b > 126 for b in payload):
            return ":".join(f"{b:02X}" for b in payload)
        try:
            txt = payload.decode("utf-8")
            if all(c == "\n" or c == "\r" or c == "\t" or 32 <= ord(c) <= 126 or ord(c) >= 160 for c in txt):
                return txt.strip()
        except Exception:
            pass
        return payload.hex()
    if tag in (TAG_NULL, TAG_NO_SUCH_OBJECT, TAG_NO_SUCH_INSTANCE, TAG_END_OF_MIB):
        return None
    return payload.hex()


def _build_packet(version: int, community: str, pdu_tag: int, req_id: int, oids: list[str], *, field2: int = 0, field3: int = 0,
                  value: int | None = None) -> bytes:
    # field2/field3 are error-status/error-index, or non-repeaters/max-repetitions for GETBULK.
    varbinds = b"".join(_tlv(TAG_SEQUENCE, _encode_oid(o) + (_tlv(TAG_NULL, b"") if value is None else _encode_int(value))) for o in oids)
    pdu_body = _encode_int(req_id) + _encode_int(field2) + _encode_int(field3) + _tlv(TAG_SEQUENCE, varbinds)
    msg_body = _encode_int(version) + _tlv(TAG_OCTET_STRING, community.encode("utf-8")) + _tlv(pdu_tag, pdu_body)
    return _tlv(TAG_SEQUENCE, msg_body)


def _parse_response(data: bytes, raw_octets: bool = False) -> tuple[int, int, list[tuple[str, int, Any]]]:
    tag, msg_body, _ = _decode_tlv(data, 0)
    if tag != TAG_SEQUENCE:
        raise ValueError("Invalid SNMP message")
    _, _ver_bytes, pos = _decode_tlv(msg_body, 0)
    _, _comm_bytes, pos = _decode_tlv(msg_body, pos)
    pdu_tag, pdu_body, _ = _decode_tlv(msg_body, pos)
    if pdu_tag != TAG_GET_RESPONSE:
        raise ValueError("Unexpected SNMP PDU")
    _, req_bytes, pos = _decode_tlv(pdu_body, 0)
    req_id = int.from_bytes(req_bytes or b"\x00", "big", signed=True)
    _, err_bytes, pos = _decode_tlv(pdu_body, pos)
    err_status = int.from_bytes(err_bytes or b"\x00", "big", signed=True)
    _, _err_idx, pos = _decode_tlv(pdu_body, pos)
    _, vb_list_bytes, _ = _decode_tlv(pdu_body, pos)
    results: list[tuple[str, int, Any]] = []
    vpos = 0
    while vpos < len(vb_list_bytes):
        _, vb_bytes, vpos = _decode_tlv(vb_list_bytes, vpos)
        _, oid_bytes, p2 = _decode_tlv(vb_bytes, 0)
        vtag, val_bytes, _ = _decode_tlv(vb_bytes, p2)
        # raw_octets: hand OCTET STRINGs back as bytes (BITS, binary indexes) instead of guessing text vs hex
        val = bytes(val_bytes) if (raw_octets and vtag == TAG_OCTET_STRING) else _decode_value(vtag, val_bytes)
        results.append((_decode_oid(oid_bytes), vtag, val))
    return req_id, err_status, results


def _exchange(sock: socket.socket, peer: Any, version: int, community: str, pdu_tag: int, oids: list[str], *,
              field3: int = 0, raw_octets: bool = False, value: int | None = None) -> tuple[int, list[tuple[str, int, Any]]]:
    """Sends one question: (error status, rows) of its answer. Late answers to an earlier question are skipped."""
    req_id = random.randint(1000, 0x7FFFFFFF)
    sock.sendto(_build_packet(version, community or "public", pdu_tag, req_id, oids, field3=field3, value=value), peer)
    until = time.monotonic() + (sock.gettimeout() or 2.5)
    while True:
        rid, err_status, items = _parse_response(sock.recvfrom(65535)[0], raw_octets)
        if rid == req_id:
            return err_status, items
        if time.monotonic() > until:
            raise TimeoutError("timed out")


def snmp_get(
    host: str,
    oids: list[str],
    *,
    community: str = "public",
    version: str = "v2c",
    port: int = 161,
    timeout: float = 2.5,
    raw_octets: bool = False,
) -> dict[str, Any]:
    clean_host = validate_snmp_host(host)
    clean_oids = [validate_oid(o) for o in oids]
    ver_num = 0 if str(version).strip().lower() in ("1", "v1") else 1
    family, peer = _peer(clean_host, int(port))
    with socket.socket(family, socket.SOCK_DGRAM) as sock:
        sock.settimeout(max(0.5, float(timeout)))
        err_status, items = _exchange(sock, peer, ver_num, community, TAG_GET_REQUEST, clean_oids, raw_octets=raw_octets)
        if err_status != 0 and len(clean_oids) > 1:  # SNMPv1 refuses all of them when the device lacks one
            items = []
            for o in clean_oids:
                err, got = _exchange(sock, peer, ver_num, community, TAG_GET_REQUEST, [o], raw_octets=raw_octets)
                items += [] if err else got
            err_status = 0
    if err_status != 0:
        raise RuntimeError(f"SNMP error status {err_status}")
    out: dict[str, Any] = {}
    for oid, vtag, val in items:
        if vtag not in (TAG_NO_SUCH_OBJECT, TAG_NO_SUCH_INSTANCE, TAG_END_OF_MIB):
            out[oid] = val
    return out


def snmp_set_integer(host: str, oid: str, value: int, *, community: str, version: str = "v2c", port: int = 161, timeout: float = 2.5) -> None:
    """Changes one number on the device. RuntimeError when it refuses, TimeoutError when it says nothing (a community it does not know)."""
    family, peer = _peer(validate_snmp_host(host), int(port))
    with socket.socket(family, socket.SOCK_DGRAM) as sock:
        sock.settimeout(max(0.5, float(timeout)))
        err_status, _ = _exchange(sock, peer, 0 if str(version).strip().lower() in ("1", "v1") else 1, community, TAG_SET_REQUEST, [oid], value=int(value))
    if err_status != 0:
        raise RuntimeError(f"SNMP error status {err_status}")


def snmp_walk(
    host: str,
    root_oid: str,
    *,
    community: str = "public",
    version: str = "v2c",
    port: int = 161,
    timeout: float = 2.5,
    max_rows: int = 64,
    raw_octets: bool = False,
) -> list[tuple[str, Any]]:
    clean_host = validate_snmp_host(host)
    prefix = validate_oid(root_oid)
    ver_num = 0 if str(version).strip().lower() in ("1", "v1") else 1
    cur_oid = prefix
    rows: list[tuple[str, Any]] = []
    family, peer = _peer(clean_host, int(port))
    sock = socket.socket(family, socket.SOCK_DGRAM)
    sock.settimeout(max(0.5, float(timeout)))
    try:
        for _ in range(max_rows):
            err_status, items = _exchange(sock, peer, ver_num, community, TAG_GETNEXT_REQUEST, [cur_oid], raw_octets=raw_octets)
            if err_status != 0 or not items:
                break
            next_oid, vtag, val = items[0]
            if vtag in (TAG_NO_SUCH_OBJECT, TAG_NO_SUCH_INSTANCE, TAG_END_OF_MIB):
                break
            if not (next_oid == prefix or next_oid.startswith(prefix + ".")):
                break
            rows.append((next_oid, val))
            cur_oid = next_oid
    finally:
        sock.close()
    return rows


def snmp_bulk_walk(
    host: str,
    root_oid: str,
    *,
    community: str = "public",
    version: str = "v2c",
    port: int = 161,
    timeout: float = 2.5,
    max_rows: int = 2048,
    max_repetitions: int = 32,
    raw_octets: bool = False,
) -> list[tuple[str, Any]]:
    """Walk a subtree with GETBULK (SNMPv2c): a few round trips instead of one per row.

    Falls back to GETNEXT for SNMPv1, which has no GETBULK.
    """
    if str(version).strip().lower() in ("1", "v1"):
        return snmp_walk(host, root_oid, community=community, version=version, port=port, timeout=timeout, max_rows=max_rows, raw_octets=raw_octets)
    clean_host = validate_snmp_host(host)
    prefix = validate_oid(root_oid)
    reps = max(1, min(int(max_repetitions), 64))
    cur_oid = prefix
    rows: list[tuple[str, Any]] = []
    family, peer = _peer(clean_host, int(port))
    sock = socket.socket(family, socket.SOCK_DGRAM)
    sock.settimeout(max(0.5, float(timeout)))
    try:
        while len(rows) < max_rows:
            err_status, items = _exchange(sock, peer, 1, community, TAG_GETBULK_REQUEST, [cur_oid], field3=reps, raw_octets=raw_octets)
            if err_status != 0 or not items:
                break
            done = False
            for next_oid, vtag, val in items:
                if vtag in (TAG_NO_SUCH_OBJECT, TAG_NO_SUCH_INSTANCE, TAG_END_OF_MIB) or not next_oid.startswith(prefix + "."):
                    done = True
                    break
                rows.append((next_oid, val))
                if len(rows) >= max_rows:
                    done = True
                    break
            if done or items[-1][0] == cur_oid:
                break
            cur_oid = items[-1][0]
    finally:
        sock.close()
    return rows


@dataclass
class SnmpQuerySpec:
    id: str = ""
    node_id: str = ""
    host: str = ""
    label: str = ""
    oid: str = ""
    community: str = ""
    unit: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "nodeId": self.node_id,
            "host": self.host,
            "label": self.label,
            "oid": self.oid,
            "community": self.community,
            "unit": self.unit,
        }


@dataclass
class SnmpConfig:
    enabled: bool = False
    community: str = "public"
    version: str = "v2c"
    port: int = 161
    timeout_sec: float = 2.5
    auto_sync_on_scan: bool = False
    queries: list[dict[str, Any]] = field(default_factory=list)

    @classmethod
    def from_env(cls) -> "SnmpConfig":
        return cls(
            enabled=os.environ.get("Z9_SNMP_ENABLED", "").lower() in ("1", "true", "yes"),
            community=os.environ.get("Z9_SNMP_COMMUNITY", "public") or "public",
            version=os.environ.get("Z9_SNMP_VERSION", "v2c") or "v2c",
            port=int(os.environ.get("Z9_SNMP_PORT", "161") or 161),
        )


def poll_device_snmp(
    host: str,
    *,
    community: str = "public",
    version: str = "v2c",
    port: int = 161,
    timeout: float = 2.5,
    custom_queries: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    try:
        std = snmp_get(host, [OID_SYS_DESCR, OID_SYS_UPTIME, OID_SYS_NAME, OID_IF_NUMBER], community=community, version=version, port=port, timeout=timeout)
    except OSError as exc:  # a device is silent when it does not know the community
        raise KeyedError("snmpErrNoAnswer", f"{host} did not answer over SNMP. Check the address, that SNMP is switched on there, and the community and version.", {"host": host}) from exc
    if_up = 0
    if_total = int(std.get(OID_IF_NUMBER) or 0)
    try:
        if_rows = snmp_bulk_walk(host, OID_IF_OPER_STATUS_PREFIX, community=community, version=version, port=port, timeout=timeout, max_rows=1024)
        if if_rows:
            if_total = max(if_total, len(if_rows))
            if_up = sum(1 for _, v in if_rows if int(v or 0) == 1)
    except Exception:
        pass

    custom_results: list[dict[str, Any]] = []
    for q in custom_queries or []:
        oid = str(q.get("oid") or "").strip()
        if not oid:
            continue
        q_comm = str(q.get("community") or "").strip() or community
        q_host = str(q.get("host") or "").strip() or host
        entry = {
            "id": str(q.get("id") or ""),
            "label": str(q.get("label") or oid),
            "oid": oid,
            "unit": str(q.get("unit") or ""),
            "value": None,
            "error": None,
        }
        try:
            entry["value"] = snmp_get(q_host, [oid], community=q_comm, version=version, port=port, timeout=timeout).get(validate_oid(oid))
            fault = None if entry["value"] is not None else KeyedError("snmpErrNoValue", "The device has no value for this OID.")
        except RuntimeError:
            fault = KeyedError("snmpErrNoValue", "The device has no value for this OID.")
        except OSError:
            fault = KeyedError("snmpErrNoAnswer", f"{q_host} did not answer over SNMP. Check the address, that SNMP is switched on there, and the community and version.", {"host": q_host})
        except ValueError:
            fault = KeyedError("snmpErrOid", f"This is not an OID: {oid}", {"oid": oid})
        if fault:
            entry.update(problem(fault))
        custom_results.append(entry)

    uptime_ticks = std.get(OID_SYS_UPTIME)
    uptime_sec = int(uptime_ticks // 100) if isinstance(uptime_ticks, int) else 0
    return {
        "ok": True,
        "host": host,
        "sysName": str(std.get(OID_SYS_NAME) or ""),
        "sysDescr": str(std.get(OID_SYS_DESCR) or ""),
        "uptimeSec": uptime_sec,
        "ifTotal": if_total,
        "ifUp": if_up,
        "custom": custom_results,
    }


def apply_snmp_snapshot(node: dict[str, Any], snap: dict[str, Any], now_iso: str) -> None:
    node["online"] = True
    node["lastSeen"] = now_iso
    node["snmp"] = {
        "host": snap.get("host") or "",
        "sysName": snap.get("sysName") or "",
        "sysDescr": snap.get("sysDescr") or "",
        "uptimeSec": int(snap.get("uptimeSec") or 0),
        "ifTotal": int(snap.get("ifTotal") or 0),
        "ifUp": int(snap.get("ifUp") or 0),
        "custom": snap.get("custom") or [],
        "syncedAt": now_iso,
    }


OID_LLDP_LOC_PORT_ID = "1.0.8802.1.1.2.1.3.7.1.3"
OID_LLDP_REM_CHASSIS_ID = "1.0.8802.1.1.2.1.4.1.1.5"
OID_LLDP_REM_PORT_ID = "1.0.8802.1.1.2.1.4.1.1.7"
OID_LLDP_REM_PORT_DESC = "1.0.8802.1.1.2.1.4.1.1.8"
OID_LLDP_REM_SYS_NAME = "1.0.8802.1.1.2.1.4.1.1.9"
OID_CDP_DEV_ID = "1.3.6.1.4.1.9.9.23.1.2.1.1.6"
OID_CDP_DEV_PORT = "1.3.6.1.4.1.9.9.23.1.2.1.1.7"


def _format_mac_or_str(val: Any) -> str:
    if isinstance(val, (bytes, bytearray)) and len(val) == 6:
        return ":".join(f"{b:02X}" for b in val)
    s = str(val or "").strip()
    if len(s) == 6 and any(ord(c) < 32 or ord(c) > 126 for c in s):
        return ":".join(f"{ord(c):02X}" for c in s)
    return s


def poll_lldp_cdp_neighbors(
    host: str,
    community: str = "public",
    version: str = "v2c",
    port: int = 161,
    timeout: float = 2.0,
) -> list[dict[str, str]]:
    """Query LLDP-MIB and Cisco CDP neighbor tables via SNMP."""
    host = validate_snmp_host(host)
    neighbors: list[dict[str, str]] = []

    try:
        loc_ports = snmp_walk(host, OID_LLDP_LOC_PORT_ID, community=community, version=version, port=port, timeout=timeout, max_rows=128)
        loc_map = {}
        for oid, val in loc_ports:
            idx = oid.rsplit(".", 1)[-1]
            loc_map[idx] = str(val or idx).strip()

        rem_names = snmp_walk(host, OID_LLDP_REM_SYS_NAME, community=community, version=version, port=port, timeout=timeout, max_rows=128)
        rem_ports = snmp_walk(host, OID_LLDP_REM_PORT_ID, community=community, version=version, port=port, timeout=timeout, max_rows=128)
        rem_descs = snmp_walk(host, OID_LLDP_REM_PORT_DESC, community=community, version=version, port=port, timeout=timeout, max_rows=128)
        rem_chassis = snmp_walk(host, OID_LLDP_REM_CHASSIS_ID, community=community, version=version, port=port, timeout=timeout, max_rows=128)

        by_suffix: dict[str, dict[str, str]] = {}
        for oid, val in rem_names:
            sfx = oid[len(OID_LLDP_REM_SYS_NAME) + 1:] if oid.startswith(OID_LLDP_REM_SYS_NAME + ".") else oid.rsplit(".", 2)[-2]
            by_suffix.setdefault(sfx, {})["remoteName"] = str(val or "").strip()
        for oid, val in rem_ports:
            sfx = oid[len(OID_LLDP_REM_PORT_ID) + 1:] if oid.startswith(OID_LLDP_REM_PORT_ID + ".") else oid.rsplit(".", 2)[-2]
            by_suffix.setdefault(sfx, {})["remotePort"] = str(val or "").strip()
        for oid, val in rem_descs:
            sfx = oid[len(OID_LLDP_REM_PORT_DESC) + 1:] if oid.startswith(OID_LLDP_REM_PORT_DESC + ".") else oid.rsplit(".", 2)[-2]
            by_suffix.setdefault(sfx, {})["remotePortDesc"] = str(val or "").strip()
        for oid, val in rem_chassis:
            sfx = oid[len(OID_LLDP_REM_CHASSIS_ID) + 1:] if oid.startswith(OID_LLDP_REM_CHASSIS_ID + ".") else oid.rsplit(".", 2)[-2]
            by_suffix.setdefault(sfx, {})["remoteMac"] = _format_mac_or_str(val)

        for sfx, item in by_suffix.items():
            parts = sfx.split(".")
            loc_idx = parts[1] if len(parts) >= 2 else parts[0]
            local_port = loc_map.get(loc_idx, loc_idx)
            rname = item.get("remoteName") or item.get("remoteMac") or ""
            rport = item.get("remotePort") or item.get("remotePortDesc") or ""
            if rname or item.get("remoteMac"):
                neighbors.append({
                    "protocol": "LLDP",
                    "localPort": local_port,
                    "remoteName": rname,
                    "remotePort": rport,
                    "remoteMac": item.get("remoteMac", ""),
                })
    except Exception:
        pass

    try:
        cdp_names = snmp_walk(host, OID_CDP_DEV_ID, community=community, version=version, port=port, timeout=timeout, max_rows=128)
        cdp_ports = snmp_walk(host, OID_CDP_DEV_PORT, community=community, version=version, port=port, timeout=timeout, max_rows=128)
        cdp_map: dict[str, dict[str, str]] = {}
        for oid, val in cdp_names:
            sfx = oid[len(OID_CDP_DEV_ID) + 1:] if oid.startswith(OID_CDP_DEV_ID + ".") else oid.rsplit(".", 2)[-2]
            cdp_map.setdefault(sfx, {})["remoteName"] = str(val or "").strip()
        for oid, val in cdp_ports:
            sfx = oid[len(OID_CDP_DEV_PORT) + 1:] if oid.startswith(OID_CDP_DEV_PORT + ".") else oid.rsplit(".", 2)[-2]
            cdp_map.setdefault(sfx, {})["remotePort"] = str(val or "").strip()
        for sfx, item in cdp_map.items():
            if item.get("remoteName"):
                neighbors.append({
                    "protocol": "CDP",
                    "localPort": sfx.split(".")[0],
                    "remoteName": item["remoteName"],
                    "remotePort": item.get("remotePort", ""),
                    "remoteMac": "",
                })
    except Exception:
        pass

    return neighbors


# ── HTTP Router table (modules/core/z9_router.py) ────────────────────────
# Sign-in and the admin check run in serve_map before the router. The shared Test / Sync code is in z9_client_sync.py.

def _port(val: Any, default: int) -> int:
    try:
        p = int(val)
        return p if 1 <= p <= 65535 else default
    except (TypeError, ValueError):
        return default


def _route_test(req: Any) -> None:
    body = form(req, "snmp")
    if body is None:
        return
    cfg = client_state(req, "snmp")["client"]
    host, oid = str(body.get("host") or "").strip(), str(body.get("oid") or "").strip()
    # A saved query with a community of its own: the page does not know it, and it stays with its device.
    saved = next((q for q in cfg.queries or [] if isinstance(q, dict) and q.get("id") and q["id"] == body.get("queryId")), {})
    own = str(saved.get("community") or "") if host in ("", str(saved.get("host") or "")) else ""
    comm = str(body.get("community") or "").strip() or own or cfg.community or "public"
    req.send(200, poll_device_snmp(
        host or str(saved.get("host") or ""),
        community=comm,
        version=str(body.get("version") or cfg.version or "v2c").strip(),
        port=_port(body.get("port"), cfg.port or 161),
        timeout=cfg.timeout_sec,
        custom_queries=[{"id": "test", "label": body.get("label") or oid, "oid": oid, "community": comm, "unit": body.get("unit") or ""}] if oid else [],
    ))


def _poll_targets(nodes: list[Any], queries: dict[str, list[dict[str, Any]]], only: str) -> list[tuple[dict[str, Any], str]]:
    """(map node, address) to poll: the devices with saved queries, then those that already have an SNMP address; or
    just the one named by only."""
    by_id = {n["id"]: n for n in nodes if isinstance(n, dict) and n.get("id")}

    def address(n: dict[str, Any]) -> str:
        saved = next((q.get("host") for q in queries.get(str(n["id"]), []) if q.get("host")), "")
        return str(saved or (n.get("snmp") or {}).get("host") or first_node_ip(n)).strip()

    if only and only in by_id:
        picked = [by_id[only]]
    else:
        picked = [by_id[nid] for nid in queries if nid in by_id]
        picked += [n for nid, n in by_id.items() if nid not in queries and isinstance(n.get("snmp"), dict) and n["snmp"].get("host")]
    return [(n, address(n)) for n in picked if address(n)]


def read_targets(cfg: SnmpConfig, nodes: list[Any], only: str = "") -> list[tuple[dict[str, Any], dict[str, Any] | None, Exception | None]]:
    """Polls the map devices that have SNMP: [(map node, answer or None, error or None)]."""
    queries: dict[str, list[dict[str, Any]]] = {}
    for q in cfg.queries or []:
        if isinstance(q, dict) and q.get("nodeId"):
            queries.setdefault(str(q["nodeId"]), []).append(q)
    read = read_all(_poll_targets(nodes, queries, only), lambda t: poll_device_snmp(
        t[1], community=cfg.community or "public", version=cfg.version or "v2c", port=cfg.port or 161, timeout=cfg.timeout_sec, custom_queries=queries.get(str(t[0].get("id")), [])))
    return [(t[0], snap, exc) for t, snap, exc in read]


def problems(read: list[tuple[dict[str, Any], Any, Exception | None]]) -> list[dict[str, Any]]:
    return [problem(exc, str(n.get("label") or n.get("id"))) for n, _, exc in read if exc is not None]


def _route_sync(req: Any) -> None:
    state = client_state(req, "snmp")
    cfg, last = state["client"], state["status"]
    try:
        only = str(req.body(allow_empty=True).get("nodeId") or "").strip()
        if not cfg.enabled:
            req.send(400, {"ok": False, **switched_off("SNMP")})
            return
        now_iso = datetime.datetime.now().astimezone().isoformat(timespec="seconds")
        t0 = time.monotonic()
        read = read_targets(cfg, req.topology().get("nodes") or [], only)
        errors, answers = problems(read), {str(n.get("id")): snap for n, snap, exc in read if exc is None}
        if not read:
            raise KeyedError("snmpErrNothing", "There is no device to read yet. Add an OID for one, or choose a device.")
        if not answers:  # nothing answered: say so and leave the map as it is
            raise NoneAnswered(errors)
        with req.service("scan_lock"):
            topo = req.topology()
            for n in topo.get("nodes") or []:
                if str(n.get("id")) in answers:
                    apply_snmp_snapshot(n, answers[str(n["id"])], now_iso)
            meta = topo.setdefault("meta", {})
            meta["version"] = int(meta.get("version") or 1) + 1
            req.service("save_topology")(topo)
            synced(last, now_iso, {"enabled": cfg.enabled, "polledDevices": len(answers)})
        req.send(200, {"ok": True, "polled": len(answers), "errors": [error_line(e) for e in errors], "errorList": errors,
                       "durationMs": int((time.monotonic() - t0) * 1000), "version": meta["version"], "topology": topo})
    except Exception as exc:
        failed(last, exc)
        req.send(400, refusal(exc))


ROUTES = [
    ("POST", "/api/snmp/test", _route_test, None),
    ("POST", "/api/snmp/sync", _route_sync, None),
]
