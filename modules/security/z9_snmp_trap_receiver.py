"""SNMP trap receiver: a UDP listener that keeps the last traps and starts the flows that wait for one."""
from __future__ import annotations

import re
import secrets
import socket
import sys
import threading
import time
from pathlib import Path
from typing import Any, Callable

import z9_listen
from z9_common import KeyedError, has_address, ipv6_literal, now_iso as _now_iso, number_between, read_json as _read_json, to_float, write_json as _write_json


_TRAP_LOCK = threading.Lock()
_TRAP_SOCK: socket.socket | None = None
_TRAP_THREAD: threading.Thread | None = None
_TRAP_RUNNING = False
_TRAP_PORT = 1162


def _traps_path(data_dir: Path) -> Path:
    return data_dir / "snmp_traps_v59.json"


def record_snmp_trap(
    data_dir: Path,
    source_ip: str,
    trap_oid: str,
    summary: str,
    severity: str = "warn",
    trigger_flows: bool = True,
    saved: dict[str, Any] | None = None,
    topology: dict[str, Any] | None = None,
    varbinds: list[tuple[str, Any]] | None = None,
    background: bool = False,
) -> dict[str, Any]:
    """background: the flows run in threads of their own, so that a slow one does not hold up the next trap."""
    ev = {
        "id": "trap_" + secrets.token_hex(5),
        "ts": _now_iso(),
        "source_ip": str(source_ip or ""),
        "oid": str(trap_oid or "1.3.6.1.6.3.1.1.5"),
        "summary": str(summary or "SNMP Trap received")[:500],
        "severity": str(severity or "warn"),
        "varbinds": [[str(o), str(v)[:120]] for o, v in (varbinds or [])[:12]],
        "triggered_flows": [],
    }
    label = next((str(n.get("label") or "") for n in (topology or {}).get("nodes") or [] if has_address(n, ev["source_ip"])), "")
    if trigger_flows and isinstance(saved, dict):
        from z9_flow_engine import execute_flow
        from z9_flow_scheduler import start_flow_in_background
        flows = saved.get("v41Flows") or saved.get("flows") or []
        for fl in flows if isinstance(flows, list) else []:
            if not isinstance(fl, dict) or not fl.get("enabled", True):
                continue
            try:  # one broken flow must not stop the others
                starts = tuple(str(n.get("id")) for n in fl.get("nodes") or [] if isinstance(n, dict)
                               and n.get("type") == "trigger_snmp_trap" and _trap_matches(n.get("config") or n.get("cfg") or {}, ev))
                if not starts:
                    continue
                fid = str(fl.get("id") or "")
                now = time.time()
                if now - _TRAP_FLOW_LAST.get(fid, 0.0) < 60:  # a trap storm must not start the same flow 100 times
                    ev["triggered_flows"].append({"flow_id": fid, "ok": False, "skipped": "ran less than 60 s ago"})
                    continue
                _TRAP_FLOW_LAST[fid] = now
                ctx = {"trigger.reason": f"SNMP trap from {ev['source_ip']}: {ev['summary']}", "node.ip": ev["source_ip"],
                       "trap.oid": ev["oid"], "trap.summary": ev["summary"], "trap.severity": ev["severity"],
                       "prev.output": ev["summary"]}
                if label:
                    ctx["node.label"] = label
                def run(fid: str = fid, ctx: dict[str, str] = ctx, starts: tuple[str, ...] = starts) -> dict[str, Any]:
                    return execute_flow(saved, topology or {"nodes": []}, data_dir, fid, dry_run=False, initial_ctx=ctx, start_at=starts)
                if background:
                    ev["triggered_flows"].append({"flow_id": fid, "ok": True} if start_flow_in_background(fid, run) else {"flow_id": fid, "ok": False, "skipped": "still running"})
                    continue
                r = run()
                ev["triggered_flows"].append({"flow_id": fid, "ok": bool(r.get("ok", True))})
            except Exception as exc:
                ev["flow_error"] = str(exc)[:200]
    if isinstance(saved, dict):
        from z9_syslog_rules import apply_syslog_rules
        ev["rules"] = apply_syslog_rules(data_dir, saved, topology or {}, {"source": ev["source_ip"], "message": f"{ev['oid']} {ev['summary']}",
                                                                         "severity": ev["severity"], "label": label})
    with _TRAP_LOCK:
        rows = _read_json(_traps_path(data_dir), [])
        if not isinstance(rows, list):
            rows = []
        rows.append(ev)
        _write_json(_traps_path(data_dir), rows[-250:])
    return {"ok": True, "trap": ev}


_TRAP_FLOW_LAST: dict[str, float] = {}
_SEV_RANK = {"info": 0, "warn": 1, "critical": 2}


def _trap_matches(cfg: dict[str, Any], ev: dict[str, Any]) -> bool:
    """trigger_snmp_trap filters: OID prefixes (comma separated), source IPs, minimum severity, text."""
    prefixes = [p.strip().lstrip(".") for p in str(cfg.get("oidPrefix") or "").split(",") if p.strip()]
    if prefixes and not any(ev["oid"] == p or ev["oid"].startswith(p + ".") for p in prefixes):
        return False
    sources = [ipv6_literal(x) or x.strip() for x in str(cfg.get("source") or "").split(",") if x.strip()]
    if sources and ev["source_ip"] not in sources:
        return False
    if _SEV_RANK.get(ev["severity"], 1) < _SEV_RANK.get(str(cfg.get("minSeverity") or "info"), 0):
        return False
    contains = str(cfg.get("contains") or "").strip().lower()
    return not contains or contains in ev["summary"].lower()


def _trap_cfg_path(data_dir: Path) -> Path:
    return data_dir / "snmp_traps_v59_cfg.json"


def _saved_port(data_dir: Path) -> int:
    cfg = _read_json(_trap_cfg_path(data_dir), {})
    return int(to_float(cfg.get("port")) or 1162) if isinstance(cfg, dict) else 1162


def get_snmp_traps_status(data_dir: Path) -> dict[str, Any]:
    rows = _read_json(_traps_path(data_dir), [])
    if not isinstance(rows, list):
        rows = []
    return {
        "ok": True,
        "running": _TRAP_RUNNING,
        "port": _TRAP_PORT if _TRAP_RUNNING else _saved_port(data_dir),
        "traps": list(reversed(rows[-100:])),
        "count": len(rows),
    }


def listener_running() -> bool:
    return _TRAP_RUNNING


def _close_listener() -> None:
    """Call with _TRAP_LOCK held."""
    global _TRAP_SOCK, _TRAP_RUNNING
    old, _TRAP_SOCK, _TRAP_RUNNING = _TRAP_SOCK, None, False
    z9_listen.running("traps", None)
    if old is not None:
        z9_listen.close(old, _TRAP_THREAD)


def start_snmp_trap_listener(
    data_dir: Path,
    port: int = 1162,
    settings_loader: Callable[[], dict[str, Any]] | None = None,
    topo_loader: Callable[[], dict[str, Any]] | None = None,
    remember: bool = True,
) -> dict[str, Any]:
    global _TRAP_SOCK, _TRAP_RUNNING, _TRAP_PORT, _TRAP_THREAD
    p = max(1, min(65535, int(port or 1162)))
    def _loop(sock: socket.socket) -> None:
        # Its own socket: a listener that was stopped ends itself, never the one started after it.
        while _TRAP_SOCK is sock:
            try:
                raw, addr = sock.recvfrom(65535)
                src = z9_listen.sender(addr)
                from nokia_sros_mib import decode_snmp_trap, describe_trap, inform_response
                trap = decode_snmp_trap(raw)
                if trap is None:  # SNMPv3 or garbage: keep the readable text, as before
                    text_hint = re.sub(r"[^a-zA-Z0-9._:/ -]+", " ", raw.decode("latin-1", errors="ignore")).strip()[:160]
                    record_snmp_trap(data_dir, src, "", text_hint or f"Undecodable SNMP packet ({len(raw)} bytes)", severity="warn", trigger_flows=False)
                    continue
                if trap.get("pdu") == "inform":
                    resp = inform_response(raw)
                    if resp:
                        try:
                            sock.sendto(resp, addr)
                        except Exception:
                            pass
                summary, sev = describe_trap(trap)
                saved = topo = None
                try:
                    saved = settings_loader() if settings_loader else None
                    topo = topo_loader() if topo_loader else None
                except Exception:
                    pass
                # A v1 trap names the device that sent it. Many write 0.0.0.0 or 127.0.0.1 there.
                named = str(trap.get("agentAddr") or "")
                record_snmp_trap(data_dir, src if named in ("", "0.0.0.0") or named.startswith("127.") else named, trap.get("trapOid") or "", summary, severity=sev,
                                 trigger_flows=saved is not None, saved=saved, topology=topo, varbinds=trap.get("varbinds"), background=True)
            except socket.timeout:
                continue
            except Exception as exc:  # one bad packet, or Windows reporting that an answer was not received
                if _TRAP_SOCK is sock:
                    print(f"SNMP trap receiver: {exc}", flush=True)
                    time.sleep(0.2)

    with _TRAP_LOCK:
        if not (_TRAP_RUNNING and _TRAP_PORT == p):
            _close_listener()  # it listens on another port
            try:
                # Linux keeps the port of a closed socket until its thread wakes up: without this, stop and start at once fails.
                # On Windows it would share the port with another program, and each would get only some of the traps.
                s = z9_listen.open_port(socket.SOCK_DGRAM, p, lambda x: sys.platform == "win32" or x.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1))
                s.settimeout(0.5)
            except OSError as exc:
                return {"ok": False, "error_key": "netTrapBind", "error_params": {"port": p, "reason": str(exc)},
                        "error": f"Could not listen on UDP port {p}: {exc}"}
            _TRAP_SOCK, _TRAP_PORT, _TRAP_RUNNING = s, p, True
            _TRAP_THREAD = threading.Thread(target=_loop, args=(s,), daemon=True, name=f"snmp-trap-{p}")
            _TRAP_THREAD.start()

            def again() -> None:
                with _TRAP_LOCK:
                    _close_listener()
                start_snmp_trap_listener(data_dir, p, settings_loader, topo_loader, remember=False)
            z9_listen.running("traps", again)
    if remember:  # start again after a restart
        _write_json(_trap_cfg_path(data_dir), {"autoStart": True, "port": p})
    return {"ok": True, "running": True, "port": p}


def autostart_snmp_trap_listener(data_dir: Path, settings_loader=None, topo_loader=None) -> dict[str, Any]:
    cfg = _read_json(_trap_cfg_path(data_dir), {})
    if isinstance(cfg, dict) and cfg.get("autoStart"):
        return start_snmp_trap_listener(data_dir, _saved_port(data_dir), settings_loader, topo_loader, remember=False)
    return {"ok": True, "running": False}


def stop_snmp_trap_listener(data_dir: Path | None = None) -> dict[str, Any]:
    if data_dir is not None:
        _write_json(_trap_cfg_path(data_dir), {"autoStart": False, "port": _TRAP_PORT if _TRAP_RUNNING else _saved_port(data_dir)})
    with _TRAP_LOCK:
        _close_listener()
    return {"ok": True, "running": False}


# --- routes --------------------------------------------------------------------------------------------------------

def _route_status(req: Any) -> None:
    req.send(200, get_snmp_traps_status(req.data_dir))


def _route_control(req: Any) -> None:
    body = req.body()
    action = str(body.get("action") or "").lower()
    if action == "start":
        port = int(number_between("port", body.get("port") or _saved_port(req.data_dir), 1, 65535))
        req.send_result(start_snmp_trap_listener(req.data_dir, port=port, settings_loader=req.settings, topo_loader=req.topology))
    elif action == "stop":
        req.send_result(stop_snmp_trap_listener(req.data_dir))
    else:
        raise KeyedError("errUnknownAction", "Unknown action.")


def _route_test(req: Any) -> None:
    body = req.body(allow_empty=True)
    req.send_result(record_snmp_trap(req.data_dir, str(body.get("source_ip") or "127.0.0.1"), str(body.get("oid") or "1.3.6.1.6.3.1.1.5.3"),
                                     str(body.get("summary") or "linkDown test trap"), severity=str(body.get("severity") or "warn"),
                                     trigger_flows=True, saved=req.settings(), topology=req.topology()))


ROUTES = [
    ("GET", "/api/v59/traps",         _route_status, "audit"),
    ("POST", "/api/v59/traps/control", _route_control, "audit"),
    ("POST", "/api/v59/traps/test",    _route_test, "audit"),
]
