"""UPS probes (SNMP UPS-MIB / APC PowerNet, apcupsd NIS, APC Smart Protocol, NUT) and UPS power mappings."""
from __future__ import annotations

import re
import socket
import struct
import time
from pathlib import Path
from typing import Any

from z9_client_sync import device_said, not_this_service
from z9_common import KeyedError, number_between, read_json as _read_json, to_float as _to_float, validate_ipv4, write_json as _write_json, ipv6_literal
from z9_router import error_answer
import snmp_client


# The bits of the status byte of an APC Smart-UPS, in the words that NUT uses.
_APC_FLAGS = ((0x08, "OL"), (0x10, "OB"), (0x40, "LB"), (0x80, "RB"), (0x20, "OVER"), (0x04, "BOOST"), (0x02, "TRIM"), (0x01, "CAL"))


def _number(text: Any) -> float | None:
    """The number at the start of a value such as "100.0 Percent" or "0327:"."""
    m = re.match(r"\s*(-?\d+(?:\.\d+)?)", str(text or ""))
    return float(m.group(1)) if m else None


def _silent(host: str, port: Any, exc: Exception) -> KeyedError:
    return KeyedError("v60WrFailed", f"{host}:{port} did not answer: {exc}", {"vendor": f"{host}:{port}", "detail": str(exc)})


def fetch_snmp_ups(raw_ip: str, community: str = "public", port: int = 161) -> dict[str, Any]:
    ip_norm = validate_ipv4(raw_ip)
    comm = str(community or "public").strip() or "public"
    oids = {
        "model": "1.3.6.1.2.1.33.1.1.2.0",
        "batteryStatus": "1.3.6.1.2.1.33.1.2.1.0",
        "estMinutes": "1.3.6.1.2.1.33.1.2.3.0",
        "chargePct": "1.3.6.1.2.1.33.1.2.4.0",
        "inputVolt": "1.3.6.1.2.1.33.1.3.3.1.3.1",
        "outputLoadPct": "1.3.6.1.2.1.33.1.4.4.1.5.1",
    }
    apc_oids = {
        "model": "1.3.6.1.4.1.318.1.1.1.1.1.1.0",
        "batteryStatus": "1.3.6.1.4.1.318.1.1.1.2.1.1.0",
        "chargePct": "1.3.6.1.4.1.318.1.1.1.2.2.1.0",
        "estMinutes": "1.3.6.1.4.1.318.1.1.1.2.2.3.0",
        "inputVolt": "1.3.6.1.4.1.318.1.1.1.3.2.1.0",
        "outputLoadPct": "1.3.6.1.4.1.318.1.1.1.4.2.3.0",
    }

    def ask(wanted: dict[str, str]) -> dict[str, Any]:
        """All values with one question."""
        for last in (False, True):  # a packet can get lost
            try:
                got = snmp_client.snmp_get(ip_norm, list(wanted.values()), community=comm, port=port, timeout=1.5)
                return {k: got[oid] for k, oid in wanted.items() if got.get(oid) is not None}
            except TimeoutError:
                if last:
                    raise
            except RuntimeError:  # the device refused the question
                break
        return {}

    res: dict[str, Any] = {"ok": True, "ip": ip_norm, "protocol": "snmp-ups"}
    try:
        found = ask(oids)
        if not found:
            found = ask(apc_oids)
            res["protocol"] = "apc-powernet-snmp"
            ticks = _to_float(found.get("estMinutes"))
            if ticks is not None:  # this one counts in hundredths of a second
                found["estMinutes"] = round(ticks / 6000.0, 1)
    except OSError:
        found = {}
    res.update(found)
    if not found:
        raise KeyedError("snmpErrNoAnswer", f"{ip_norm} did not answer over SNMP. Check the address, that SNMP is switched on there, and the community and version.", {"host": ip_norm})
    return res


def fetch_apcupsd_nis(raw_host: str, port: int = 3551) -> dict[str, Any]:
    """Query apcupsd Network Information Server (NIS) over TCP 3551 using the 'status' command."""
    host_s = str(raw_host or "").strip()
    if not host_s:
        raise KeyedError("hwErrHost", "Enter the device's host name or IP address.")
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
            raise not_this_service("apcupsd")
        return {
            "ok": True,
            "protocol": "apcupsd-nis",
            "host": host_s,
            "model": parsed.get("MODEL", ""),
            "status": parsed.get("STATUS", ""),
            "chargePct": _number(parsed.get("BCHARGE")),
            "estMinutes": _number(parsed.get("TIMELEFT")),
            "outputLoadPct": _number(parsed.get("LOADPCT")),
            "inputVolt": _number(parsed.get("LINEV")),
            "batteryVolt": _number(parsed.get("BATTV")),
            "internalTemp": _number(parsed.get("ITEMP")),
            "raw": parsed,
        }
    except OSError as exc:
        raise _silent(host_s, port or 3551, exc) from exc


def fetch_apc_smart_protocol(raw_host: str, port: int = 3000) -> dict[str, Any]:
    """Read-only APC Smart Protocol probe over TCP-to-Serial bridge."""
    host_s = str(raw_host or "").strip()
    if not host_s:
        raise KeyedError("hwErrHost", "Enter the device's host name or IP address.")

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
                raise not_this_service("APC Smart-UPS")
            flags = int(m.group(0), 16) if (m := re.match(r"[0-9A-Fa-f]{2}", _ask(sock, b"Q"))) else None
            return {
                "ok": True,
                "protocol": "apc-smart-protocol",
                "host": host_s,
                "model": _ask(sock, b"\x01"),
                "status": " ".join(word for bit, word in _APC_FLAGS if flags & bit) if flags is not None else "",
                "batteryVolt": _number(_ask(sock, b"B")),
                "inputVolt": _number(_ask(sock, b"L")),
                "outputVolt": _number(_ask(sock, b"O")),
                "outputLoadPct": _number(_ask(sock, b"P")),
                "chargePct": _number(_ask(sock, b"f")),
                "estMinutes": _number(_ask(sock, b"j")),
                "internalTemp": _number(_ask(sock, b"C")),
            }
    except OSError as exc:
        raise _silent(host_s, port or 3000, exc) from exc


def get_ups_power_mappings(data_dir: Path) -> dict[str, list[str]]:
    data = _read_json(data_dir / "ups_mappings.json", {})
    return data if isinstance(data, dict) else {}


def save_ups_power_mappings(data_dir: Path, ups_id: str, node_ids: list[str]) -> dict[str, list[str]]:
    data = get_ups_power_mappings(data_dir)
    data[str(ups_id)] = [str(x) for x in (node_ids or []) if str(x).strip()]
    _write_json(data_dir / "ups_mappings.json", data)
    return data


def _nut_ask(sock: socket.socket, line: str, end: bytes) -> list[str]:
    """The lines of a NUT server's answer to a LIST command. KeyedError for its ERR answer, as when it wants a password."""
    sock.sendall(line.encode("ascii") + b"\n")
    buf = b""
    while not (b"\n" + end in buf or (buf.startswith(b"ERR") and buf.endswith(b"\n"))):
        chunk = sock.recv(4096)
        if not chunk:
            break
        buf += chunk
    text = buf.decode("utf-8", errors="replace")
    if text.startswith("ERR"):
        code = text.split("\n")[0][3:].strip()
        raise device_said("NUT", code)
    return [ln.strip() for ln in text.splitlines()]


def fetch_nut_ups(raw_host: str, port: int = 3493, ups_name: str = "ups") -> dict[str, Any]:
    """The state of a UPS from a Network UPS Tools (NUT) server. Without such a name there, the server's first UPS."""
    host = str(raw_host or "").strip()
    host = ipv6_literal(host) or host
    if not ipv6_literal(host) and not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,252}", host):
        raise KeyedError("hwErrHost", "Enter the device's host name or IP address.")
    p = int(number_between("port", port or 3493, 1, 65535))
    wanted = re.sub(r"[^a-zA-Z0-9._-]", "", str(ups_name or ""))
    try:
        with socket.create_connection((host, p), timeout=2.5) as sock:
            sock.settimeout(2.5)
            names = [ln.split()[1] for ln in _nut_ask(sock, "LIST UPS", b"END LIST UPS") if re.match(r'^UPS\s+\S+', ln)]
            name = wanted if wanted in names else (names[0] if names and wanted in ("", "ups") else "")
            if not name:
                raise KeyedError("nutErrName", f"This server has no UPS called {wanted}. It has: {', '.join(names) or '-'}", {"name": wanted, "list": ", ".join(names) or "-"})
            lines = _nut_ask(sock, f"LIST VAR {name}", b"END LIST VAR")
            try:
                sock.sendall(b"LOGOUT\n")
            except OSError:
                pass
    except OSError as exc:
        raise KeyedError("v60WrFailed", f"{host}:{p} did not answer: {exc}", {"vendor": f"{host}:{p}", "detail": str(exc)}) from exc
    vals = {m.group(1): m.group(2) for ln in lines if (m := re.match(r'^VAR\s+\S+\s+(\S+)\s+"(.*)"$', ln))}
    if not vals:
        raise KeyedError("metricsErrNothing", "It answered, but gave no readings.")
    runtime = _to_float(vals.get("battery.runtime"))
    load_pct = _to_float(vals.get("ups.load"))
    real_w = _to_float(vals.get("ups.realpower"))
    if real_w is None and load_pct is not None:
        nom_w = _to_float(vals.get("ups.realpower.nominal"))
        if nom_w is not None and nom_w > 0:
            real_w = round(nom_w * load_pct / 100.0, 1)
    return {
        "ok": True,
        "host": host,
        "ups": name,
        "upsNames": names,
        "status": vals.get("ups.status", ""),
        "chargePct": _to_float(vals.get("battery.charge")),
        "runtimeSec": None if runtime is None else int(runtime),
        "loadPct": load_pct,
        "realPowerW": real_w,
        "model": vals.get("ups.model") or vals.get("device.model", ""),
    }


def apply_ups_snapshot(topo: dict[str, Any], res: dict[str, Any], now_iso: str, *, node_id: str = "") -> dict[str, Any]:
    """Attach live UPS/NUT status and powerWatts onto its matching map node."""
    nodes = [n for n in (topo.get("nodes") or []) if isinstance(n, dict)]
    host = str(res.get("host") or res.get("ip") or "").strip()
    target = next((n for n in nodes if node_id and str(n.get("id") or "") == node_id), None)
    if target is None and host:
        target = next((n for n in nodes if host in (n.get("ips") or []) or str(n.get("ip") or "") == host), None)
    if target is None:
        return {"matched": 0, "nodeId": None}
    watts = _to_float(res.get("realPowerW") if res.get("realPowerW") is not None else res.get("powerWatts"))
    target["ups"] = {
        "protocol": str(res.get("protocol") or "nut"),
        "host": host,
        "ups": str(res.get("ups") or ""),
        "model": str(res.get("model") or ""),
        "status": str(res.get("status") or ""),
        "chargePct": _to_float(res.get("chargePct")),
        "loadPct": _to_float(res.get("loadPct") if res.get("loadPct") is not None else res.get("outputLoadPct")),
        "runtimeSec": res.get("runtimeSec"),
        "powerWatts": round(watts, 1) if watts is not None else None,
        "syncedAt": now_iso,
    }
    return {"matched": 1, "nodeId": target.get("id")}


# ── HTTP routes (served through modules/core/z9_router.py) ──────────────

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
            res = fetch_nut_ups(host_v, int(body.get("port") or 3493), str(body.get("upsName") or "ups"))
        if res.get("ok") and hasattr(req, "topology"):
            try:
                from z9_common import now_iso as _now_iso
                with req.service("scan_lock"):
                    topo = req.topology()
                    applied = apply_ups_snapshot(topo, res, _now_iso(), node_id=str(body.get("nodeId") or "").strip())
                    if applied.get("matched"):
                        meta = topo.setdefault("meta", {})
                        meta["version"] = int(meta.get("version") or 1) + 1
                        req.service("save_topology")(topo)
            except Exception:
                pass
        req.send(200, res)
    except Exception as exc:
        req.send(200, error_answer(exc, "ups-probe"))


def route_mappings_get(req: Any) -> None:
    req.send(200, {"ok": True, "mappings": get_ups_power_mappings(req.data_dir)})


def route_mappings_save(req: Any) -> None:
    body = req.body(allow_empty=True)
    req.send(200, {"ok": True, "mappings": save_ups_power_mappings(req.data_dir, str(body.get("upsId") or ""), list(body.get("nodeIds") or []))})

def _route_nut_status(req: Any) -> None:
    try:
        body = req.body(allow_empty=True)
        req.send(200, fetch_nut_ups(body.get("ip", ""), body.get("port", 3493), body.get("upsName", "ups")))
    except Exception as exc:
        req.send(200, error_answer(exc, "ups-status"))


ROUTES = [
    ("POST", "/api/noc/ups-probe", route_probe, None),
    ("GET", "/api/noc/ups-mappings", route_mappings_get, None),
    ("POST", "/api/noc/ups-mappings", route_mappings_save, None),
    ("POST", "/api/ups-status", _route_nut_status, None),

]
