"""UPS probes (SNMP UPS-MIB / APC PowerNet, apcupsd NIS, APC Smart Protocol, NUT) and UPS power mappings."""
from __future__ import annotations

import socket
import struct
import time
from pathlib import Path
from typing import Any

from lannoc_common import read_json as _read_json, write_json as _write_json
from lannoc_ops import validate_ipv4


def fetch_snmp_ups(raw_ip: str, community: str = "public", port: int = 161) -> dict[str, Any]:
    ip_norm = validate_ipv4(raw_ip)
    try:
        from snmp_client import snmp_get  # type: ignore
    except Exception as exc:
        return {"ok": False, "error": f"snmp_client unavailable: {exc}"}

    comm = str(community or "public").strip() or "public"
    oids = {
        "model": "1.3.6.1.2.1.33.1.1.2.0",
        "batteryStatus": "1.3.6.1.2.1.33.1.2.1.0",
        "estMinutes": "1.3.6.1.2.1.33.1.2.3.0",
        "chargePct": "1.3.6.1.2.1.33.1.2.4.0",
        "inputVolt": "1.3.6.1.2.1.33.1.3.3.1.3.1",
        "outputLoadPct": "1.3.6.1.2.1.33.1.4.4.1.5.1",
    }
    res: dict[str, Any] = {"ok": True, "ip": ip_norm, "protocol": "snmp-ups"}
    any_hit = False
    for k, oid in oids.items():
        try:
            got = snmp_get(ip_norm, [oid], community=comm, port=port, timeout=1.5)
            val = got.get(oid) if isinstance(got, dict) else None
            if val is not None:
                res[k] = val
                any_hit = True
        except Exception:
            pass
    if not any_hit:
        apc_oids = {
            "model": "1.3.6.1.4.1.318.1.1.1.1.1.1.0",
            "batteryStatus": "1.3.6.1.4.1.318.1.1.1.2.1.1.0",
            "chargePct": "1.3.6.1.4.1.318.1.1.1.2.2.1.0",
            "estMinutes": "1.3.6.1.4.1.318.1.1.1.2.2.3.0",
            "inputVolt": "1.3.6.1.4.1.318.1.1.1.3.2.1.0",
            "outputLoadPct": "1.3.6.1.4.1.318.1.1.1.4.2.3.0",
        }
        for k, oid in apc_oids.items():
            try:
                got = snmp_get(ip_norm, [oid], community=comm, port=port, timeout=1.5)
                val = got.get(oid) if isinstance(got, dict) else None
                if val is not None:
                    res[k] = val
                    any_hit = True
            except Exception:
                pass
        if any_hit:
            res["protocol"] = "apc-powernet-snmp"
    if not any_hit:
        return {"ok": False, "error": "No UPS-MIB or APC PowerNet-MIB SNMP response"}
    return res


def fetch_apcupsd_nis(raw_host: str, port: int = 3551) -> dict[str, Any]:
    """Query apcupsd Network Information Server (NIS) over TCP 3551 using the 'status' command."""
    host_s = str(raw_host or "").strip()
    if not host_s:
        return {"ok": False, "error": "apcupsd host is required"}
    try:
        with socket.create_connection((host_s, int(port or 3551)), timeout=4.0) as sock:
            cmd = b"status"
            sock.sendall(struct.pack("!H", len(cmd)) + cmd)
            chunks: list[bytes] = []
            while True:
                hdr = sock.recv(2)
                if len(hdr) < 2:
                    break
                length = struct.unpack("!H", hdr)[0]
                if length == 0:
                    break
                buf = b""
                while len(buf) < length:
                    part = sock.recv(length - len(buf))
                    if not part:
                        break
                    buf += part
                chunks.append(buf)
        raw_text = b"".join(chunks).decode("utf-8", errors="replace")
        parsed: dict[str, str] = {}
        for line in raw_text.splitlines():
            if ":" in line:
                k, v = line.split(":", 1)
                parsed[k.strip().upper()] = v.strip()
        if not parsed:
            return {"ok": False, "error": "Empty apcupsd NIS response"}
        return {
            "ok": True,
            "protocol": "apcupsd-nis",
            "host": host_s,
            "model": parsed.get("MODEL", ""),
            "status": parsed.get("STATUS", ""),
            "chargePct": parsed.get("BCHARGE", ""),
            "estMinutes": parsed.get("TIMELEFT", ""),
            "outputLoadPct": parsed.get("LOADPCT", ""),
            "inputVolt": parsed.get("LINEV", ""),
            "batteryVolt": parsed.get("BATTV", ""),
            "internalTemp": parsed.get("ITEMP", ""),
            "raw": parsed,
        }
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


def fetch_apc_smart_protocol(raw_host: str, port: int = 3000) -> dict[str, Any]:
    """Read-only APC Smart Protocol probe over TCP-to-Serial bridge."""
    host_s = str(raw_host or "").strip()
    if not host_s:
        return {"ok": False, "error": "APC Smart-UPS TCP bridge host is required"}

    def _ask(sock: socket.socket, cmd_char: bytes) -> str:
        sock.sendall(cmd_char)
        time.sleep(0.12)
        try:
            data = sock.recv(256)
            return data.decode("ascii", errors="replace").strip()
        except Exception:
            return ""

    try:
        with socket.create_connection((host_s, int(port or 3000)), timeout=3.5) as sock:
            sock.settimeout(1.2)
            sm = _ask(sock, b"Y")
            if "SM" not in sm:
                return {"ok": False, "error": f"Smart mode handshake failed (got {sm!r})"}
            return {
                "ok": True,
                "protocol": "apc-smart-protocol",
                "host": host_s,
                "model": _ask(sock, b"g"),
                "batteryVolt": _ask(sock, b"B"),
                "inputVolt": _ask(sock, b"L"),
                "outputVolt": _ask(sock, b"O"),
                "outputLoadPct": _ask(sock, b"P"),
                "chargePct": _ask(sock, b"f"),
                "estMinutes": _ask(sock, b"j"),
                "internalTemp": _ask(sock, b"C"),
                "statusHex": _ask(sock, b"Q"),
            }
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


def get_ups_power_mappings(data_dir: Path) -> dict[str, list[str]]:
    data = _read_json(data_dir / "ups_mappings.json", {})
    return data if isinstance(data, dict) else {}


def save_ups_power_mappings(data_dir: Path, ups_id: str, node_ids: list[str]) -> dict[str, list[str]]:
    data = get_ups_power_mappings(data_dir)
    data[str(ups_id)] = [str(x) for x in (node_ids or []) if str(x).strip()]
    _write_json(data_dir / "ups_mappings.json", data)
    return data


# ── HTTP routes (served through modules/core/lannoc_router.py) ──────────────

def route_probe(req: Any) -> None:
    try:
        body = req.body(allow_empty=True)
        proto = str(body.get("protocol") or "nut").strip().lower()
        host_v = str(body.get("ip") or body.get("host") or "").strip()
        if proto == "snmp":
            res = fetch_snmp_ups(host_v, str(body.get("community") or "public"), int(body.get("port") or 161))
        elif proto == "apcupsd":
            res = fetch_apcupsd_nis(host_v, int(body.get("port") or 3551))
        elif proto == "apc_smart":
            res = fetch_apc_smart_protocol(host_v, int(body.get("port") or 3000))
        else:
            from lannoc_ops import fetch_nut_ups
            res = fetch_nut_ups(host_v, int(body.get("port") or 3493), str(body.get("upsName") or "ups"))
        req.send(200, res)
    except Exception as exc:
        from lannoc_router import error_answer
        req.send(200, error_answer(exc, "ups-probe"))


def route_mappings_get(req: Any) -> None:
    req.send(200, {"ok": True, "mappings": get_ups_power_mappings(req.data_dir)})


def route_mappings_save(req: Any) -> None:
    body = req.body(allow_empty=True)
    req.send(200, {"ok": True, "mappings": save_ups_power_mappings(req.data_dir, str(body.get("upsId") or ""), list(body.get("nodeIds") or []))})

def _route_nut_status(req: Any) -> None:
    from lannoc_ops import fetch_nut_ups
    try:
        body = req.body(allow_empty=True)
        req.send(200, fetch_nut_ups(body.get("ip", ""), body.get("port", 3493), body.get("upsName", "ups")))
    except Exception as exc:
        req.send(200, {"ok": False, "error": str(exc)})


ROUTES = [
    ("POST", "/api/noc/ups-probe", route_probe, None),
    ("GET", "/api/noc/ups-mappings", route_mappings_get, None),
    ("POST", "/api/noc/ups-mappings", route_mappings_save, None),
    ("POST", "/api/ups-status", _route_nut_status, None),
]
