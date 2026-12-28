"""UDP Syslog (:5140) & SNMP Trap (:1620) receiver + live log stream."""
from __future__ import annotations

import re
import secrets
import socket
import threading
import time
from pathlib import Path
from typing import Any, Callable

import z9_listen
from z9_common import has_address, now_iso as _now_iso, number_between, read_json as _read_json, write_json as _write_json

# ---------------------------------------------------------------------------
# 2. UDP Syslog & SNMP Trap Receiver + Live Log Stream
# ---------------------------------------------------------------------------
_SYSLOG_LOCK = threading.Lock()
_SYSLOG_STOP = threading.Event()
_SYSLOG_THREADS: list[threading.Thread] = []
_SYSLOG_STATE: dict[str, Any] = {
    "running": False,
    "syslogPort": 5140,
    "trapPort": 1620,
    "lastError": "",
}
_SYSLOG_SEV_NAMES = ("emerg", "alert", "crit", "err", "warn", "notice", "info", "debug")


def _append_syslog_event(data_dir: Path, evt: dict[str, Any], topo_nodes: list[dict[str, Any]] | None = None) -> None:
    ip = evt.get("sourceIp", "")
    if topo_nodes and ip:
        for n in topo_nodes:
            if has_address(n, ip):
                evt["nodeId"] = n.get("id", "")
                evt["nodeName"] = n.get("label") or n.get("id") or ip
                break
    path = data_dir / "syslog_traps.json"
    with _SYSLOG_LOCK:
        rows = _read_json(path, [])
        if not isinstance(rows, list):
            rows = []
        rows.append(evt)
        if len(rows) > 500:
            rows = rows[-500:]
        _write_json(path, rows)


def _parse_syslog_packet(raw: bytes, src_ip: str) -> dict[str, Any]:
    text = raw.decode("utf-8", errors="replace").strip()
    severity = "info"
    facility = 1
    msg = text
    m = re.match(r"^<(\d{1,3})>(.*)$", text, flags=re.S)
    if m:
        pri = int(m.group(1))
        facility = pri >> 3
        sev_idx = pri & 7
        severity = _SYSLOG_SEV_NAMES[sev_idx] if 0 <= sev_idx < len(_SYSLOG_SEV_NAMES) else "info"
        msg = m.group(2).strip()
    return {
        "id": secrets.token_hex(5),
        "kind": "syslog",
        "sourceIp": src_ip,
        "facility": facility,
        "severity": severity,
        "message": msg[:800],
        "ts": _now_iso(),
    }


_TRAP_OID = "1.3.6.1.6.3.1.1.4.1.0"
_TRAP_NAMES = ("coldStart", "warmStart", "linkDown", "linkUp", "authenticationFailure", "egpNeighborLoss")
_CALM_TRAPS = ("coldStart", "warmStart", "linkUp")


def _read_trap(raw: bytes) -> tuple[str, list[str]]:
    """The name (or number) of an SNMP trap and what came with it. The community, which is a password, is left out."""
    from snmp_client import _decode_oid, _decode_tlv, _decode_value
    _, msg, _ = _decode_tlv(raw, 0)
    _, version, pos = _decode_tlv(msg, 0)
    if version[-1:] == b"\x03":
        return "SNMPv3 trap: Z9 cannot read version 3", []
    _, _community, pos = _decode_tlv(msg, pos)
    tag, pdu, _ = _decode_tlv(msg, pos)
    fields, pos = [], 0
    while pos < len(pdu):
        t, val, pos = _decode_tlv(pdu, pos)
        fields.append((t, val))
    if tag == 0xA4:  # version 1: enterprise, sender, generic, specific, time, values
        generic, specific = (int.from_bytes(fields[i][1] or b"\0", "big") for i in (2, 3))
        name = _TRAP_NAMES[generic] if generic < len(_TRAP_NAMES) else f"{_decode_oid(fields[0][1])}.0.{specific}"
    elif tag in (0xA6, 0xA7):
        name = ""
    else:
        raise ValueError("not a trap")
    parts, pos, rows = [], 0, fields[-1][1]
    while pos < len(rows):
        _, row, pos = _decode_tlv(rows, pos)
        _, oid_raw, p2 = _decode_tlv(row, 0)
        vtag, val, _ = _decode_tlv(row, p2)
        oid, value = _decode_oid(oid_raw), _decode_value(vtag, val)
        if oid == _TRAP_OID:
            head, _, last = str(value).rpartition(".")
            name = _TRAP_NAMES[int(last) - 1] if head == "1.3.6.1.6.3.1.1.5" and 1 <= int(last) <= len(_TRAP_NAMES) else str(value)
        elif oid != "1.3.6.1.2.1.1.3.0":  # the sender's uptime
            parts.append(f"{oid} = {value}")
    return name or "SNMP trap", parts


def _parse_snmp_trap_packet(raw: bytes, src_ip: str) -> dict[str, Any]:
    try:
        name, parts = _read_trap(raw)
    except (ValueError, IndexError):
        name, parts = f"SNMP trap ({len(raw)} bytes) that could not be read", []
    return {
        "id": secrets.token_hex(5),
        "kind": "snmp-trap",
        "sourceIp": src_ip,
        "severity": "notice" if name in _CALM_TRAPS else "warn",
        "message": " | ".join([name, *parts])[:800],
        "ts": _now_iso(),
    }


def _receive(data_dir: Path, evt: dict[str, Any], topology: dict[str, Any], saved: dict[str, Any]) -> None:
    """Keeps the message, then runs the rules that match it."""
    from z9_syslog_rules import apply_syslog_rules
    _append_syslog_event(data_dir, evt, topology.get("nodes") or [])
    apply_syslog_rules(data_dir, saved, topology, {"source": evt["sourceIp"], "message": evt["message"], "severity": evt["severity"], "label": evt.get("nodeName") or ""})


def _cfg_path(data_dir: Path) -> Path:
    return data_dir / "syslog_receiver_cfg.json"


def autostart_syslog_trap_listeners(data_dir: Path, settings_loader: Callable[[], dict[str, Any]], topo_loader: Callable[[], dict[str, Any]]) -> dict[str, Any]:
    """Starts the receiver again if it was running before the restart."""
    cfg = _read_json(_cfg_path(data_dir), {})
    if not isinstance(cfg, dict) or not cfg.get("autoStart"):
        return {"ok": True, "running": False, "lastError": ""}
    return start_syslog_trap_listeners(data_dir, topo_loader, int(cfg.get("syslogPort") or 5140), int(cfg.get("trapPort") or 1620), settings_loader=settings_loader)


def start_syslog_trap_listeners(
    data_dir: Path,
    topo_loader: Callable[[], dict[str, Any]],
    syslog_port: int = 5140,
    trap_port: int = 1620,
    settings_loader: Callable[[], dict[str, Any]] | None = None,
) -> dict[str, Any]:
    stop_syslog_trap_listeners()
    _SYSLOG_STOP.clear()
    _SYSLOG_STATE["syslogPort"] = int(syslog_port or 5140)
    _SYSLOG_STATE["trapPort"] = int(trap_port or 1620)
    _SYSLOG_STATE["lastError"] = ""

    def _udp_loop(sock: socket.socket, kind: str) -> None:
        try:
            while not _SYSLOG_STOP.is_set():
                try:
                    data, addr = sock.recvfrom(4096)
                    src = z9_listen.sender(addr)
                    topo = topo_loader() or {}
                    saved = (settings_loader() if settings_loader else None) or {}
                    _receive(data_dir, _parse_syslog_packet(data, src) if kind == "syslog" else _parse_snmp_trap_packet(data, src), topo, saved)
                except socket.timeout:
                    continue
                except Exception as exc:  # one bad message must not end the receiver
                    _SYSLOG_STATE["lastError"] = f"{kind}: {exc}"
                    time.sleep(0.2)
        finally:
            sock.close()

    errors = []
    for kind, port in (("syslog", _SYSLOG_STATE["syslogPort"]), ("trap", _SYSLOG_STATE["trapPort"])):
        try:
            sock = z9_listen.open_port(socket.SOCK_DGRAM, port, lambda s: s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1))
        except (OSError, OverflowError) as exc:
            errors.append(f"{kind} UDP :{port} bind failed: {exc}")
            continue
        sock.settimeout(1.0)
        th = threading.Thread(target=_udp_loop, args=(sock, kind), daemon=True, name=f"noc-{kind}")
        th.start()
        _SYSLOG_THREADS.append(th)
    _SYSLOG_STATE["lastError"] = "; ".join(errors)
    _SYSLOG_STATE["running"] = bool(_SYSLOG_THREADS)
    z9_listen.running("syslog", lambda: start_syslog_trap_listeners(data_dir, topo_loader, syslog_port, trap_port, settings_loader))
    return get_syslog_trap_state(data_dir)


def stop_syslog_trap_listeners() -> dict[str, Any]:
    z9_listen.running("syslog", None)
    _SYSLOG_STOP.set()
    for t in _SYSLOG_THREADS:
        t.join(timeout=1.5)
    _SYSLOG_THREADS.clear()
    _SYSLOG_STATE["running"] = False
    return {"ok": True, **_SYSLOG_STATE}


def get_syslog_trap_state(data_dir: Path) -> dict[str, Any]:
    rows = _read_json(data_dir / "syslog_traps.json", [])
    if not isinstance(rows, list):
        rows = []
    return {"ok": True, **_SYSLOG_STATE, "events": list(reversed(rows[-200:]))}


def clear_syslog_traps(data_dir: Path) -> dict[str, Any]:
    _write_json(data_dir / "syslog_traps.json", [])
    return get_syslog_trap_state(data_dir)


def emit_test_syslog_trap(data_dir: Path, topo_nodes: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    evt = {
        "id": secrets.token_hex(5),
        "kind": "syslog",
        "sourceIp": "127.0.0.1",
        "facility": 1,
        "severity": "notice",
        "message": "Z9 Control Center test message",
        "ts": _now_iso(),
    }
    _append_syslog_event(data_dir, evt, topo_nodes)
    return get_syslog_trap_state(data_dir)


# ── Routes (/api/noc/syslog: syslog and SNMP trap listeners) ──

def _route_syslog_get(req: Any) -> None:
    req.send(200, get_syslog_trap_state(req.data_dir))


def _route_syslog_post(req: Any) -> None:
    body = req.body(allow_empty=True)
    act = str(body.get("action") or "start").strip().lower()
    if act == "stop":
        res = stop_syslog_trap_listeners()
        _write_json(_cfg_path(req.data_dir), {"autoStart": False})
    elif act == "clear":
        res = clear_syslog_traps(req.data_dir)
    elif act == "test":
        res = emit_test_syslog_trap(req.data_dir, (req.topology() or {}).get("nodes") or [])
    else:
        res = start_syslog_trap_listeners(
            req.data_dir,
            req.service("topology_loader"),
            int(number_between("syslogPort", body.get("syslogPort") or 5140, 1, 65535)),
            int(number_between("trapPort", body.get("trapPort") or 1620, 1, 65535)),
            settings_loader=req.settings,
        )
        if res.get("running"):  # start again after a restart
            _write_json(_cfg_path(req.data_dir), {"autoStart": True, "syslogPort": res["syslogPort"], "trapPort": res["trapPort"]})
    req.send(200, res)


ROUTES = [
    ("GET",  "/api/noc/syslog",  _route_syslog_get,   None),
    ("POST", "/api/noc/syslog",  _route_syslog_post,  None),
]
