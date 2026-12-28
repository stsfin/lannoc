"""Canary ports (/api/v46/canary*): traps on the Z9 server that raise an alert when somebody touches them."""
from __future__ import annotations

import socket
import threading
import time
import uuid
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

import z9_listen
from z9_common import exact_now_iso, has_address, load_nodes, read_json as _read_json, write_json as _write_json

_canary_lock = threading.Lock()
_canary_sockets: List[socket.socket] = []
_canary_running = False
_canary_bound_ports: List[int] = []
_canary_failed_ports: List[int] = []
_BIND_HOST = "0.0.0.0"  # a trap has to be reachable from the network
_TICKET_EVERY_SEC = 60.0  # a port scanner touches the trap many times a second
_last_ticket: Dict[str, float] = {}
_notify: Optional[Callable[..., Any]] = None  # AlertDispatcher.notify(kind, node_id, label, detail, ts)


def _canary_cfg_file(data_dir: Path) -> Path:
    return data_dir / "v46_canary_cfg.json"


def _canary_hits_file(data_dir: Path) -> Path:
    return data_dir / "v46_canary_hits.json"


def _record_canary_hit(data_dir: Path, topology_path: Path, src_ip: str, port: int) -> None:
    match = next((n for n in load_nodes(topology_path) if has_address(n, src_ip)), None)
    label = str((match or {}).get("label") or (match or {}).get("name") or src_ip)
    hit = {
        "id": f"hit-{uuid.uuid4().hex[:8]}",
        "ts": exact_now_iso(),
        "sourceIp": src_ip,
        "port": int(port),
        "nodeId": match.get("id", "") if match else "",
        "nodeLabel": label,
        "mac": match.get("mac", "") if match else "",
    }
    with _canary_lock:
        hits = _read_json(_canary_hits_file(data_dir), [])
        if not isinstance(hits, list):
            hits = []
        hits.insert(0, hit)
        _write_json(_canary_hits_file(data_dir), hits[:200])
        now = time.monotonic()
        for ip in [ip for ip, at in _last_ticket.items() if now - at >= _TICKET_EVERY_SEC]:
            del _last_ticket[ip]
        tell = src_ip not in _last_ticket and z9_listen.worth_an_alert(src_ip)
        if tell:
            _last_ticket[src_ip] = time.monotonic()
    if tell:
        _tell(data_dir, hit)


def _tell(data_dir: Path, hit: Dict[str, Any]) -> None:
    """One ticket per source, and an alert through the map's alert channel (which has its own cooldown)."""
    who = hit["nodeLabel"] if hit["nodeLabel"] == hit["sourceIp"] else f"{hit['nodeLabel']} ({hit['sourceIp']})"
    text = f"Canary port {hit['port']} was opened from {who}"
    try:
        from z9_alert_tickets import ingest_alert_dedup
        ingest_alert_dedup(data_dir, f"canary:{hit['sourceIp']}", text, "critical",
                           i18n={"title_key": "canaryPortTkCanary", "title_params": {"name": who, "port": hit["port"]}})
    except Exception as exc:
        print(f"[canary] ticket failed: {exc}", flush=True)
    if _notify:
        _notify("canary_hit", hit["nodeId"], hit["nodeLabel"], text, hit["ts"])


def _canary_accept_loop(sock: socket.socket, port: int, data_dir: Path, topology_path: Path) -> None:
    banner = b"SSH-2.0-OpenSSH_7.4\r\n" if port in (2222, 22222) else b"Login: "
    while True:
        try:
            conn, addr = sock.accept()
            src_ip = z9_listen.sender(addr) or "unknown"
            try:
                conn.settimeout(1.0)
                conn.sendall(banner)
            except Exception:
                pass
            finally:
                try:
                    conn.close()
                except Exception:
                    pass
            _record_canary_hit(data_dir, topology_path, src_ip, port)
        except OSError:
            break
        except Exception:
            time.sleep(0.2)


def stop_canary_listeners() -> None:
    global _canary_running, _canary_bound_ports
    z9_listen.running("canary", None)
    with _canary_lock:
        for s in _canary_sockets:
            z9_listen.close(s)
        _canary_sockets.clear()
        _canary_bound_ports = []
        _canary_running = False


def start_canary_listeners(data_dir: Path, topology_path: Path, ports: List[int]) -> List[int]:
    global _canary_running, _canary_bound_ports, _canary_failed_ports
    stop_canary_listeners()
    bound: List[int] = []
    failed: List[int] = []
    with _canary_lock:
        for p in ports[:8]:
            pi = int(p)
            s = None
            try:
                # On Windows, SO_REUSEADDR would take a port that another program is using.
                s = z9_listen.open_port(socket.SOCK_STREAM, pi, lambda x: x.setsockopt(socket.SOL_SOCKET, getattr(socket, "SO_EXCLUSIVEADDRUSE", socket.SO_REUSEADDR), 1), _BIND_HOST)
                s.listen(8)
                _canary_sockets.append(s)
                bound.append(pi)
                th = threading.Thread(
                    target=_canary_accept_loop,
                    args=(s, pi, data_dir, topology_path),
                    daemon=True,
                )
                th.start()
            except OSError:
                if s:
                    s.close()
                failed.append(pi)
        _canary_bound_ports = bound
        _canary_failed_ports = failed
        _canary_running = bool(bound)
    z9_listen.running("canary", lambda: start_canary_listeners(data_dir, topology_path, ports))
    return bound


def get_canary_status(data_dir: Path) -> Dict[str, Any]:
    cfg = _read_json(_canary_cfg_file(data_dir), {"enabled": False, "ports": [2323, 4450, 6379]})
    hits = _read_json(_canary_hits_file(data_dir), [])
    if not isinstance(hits, list):
        hits = []
    return {
        "ok": True,
        "enabled": bool(cfg.get("enabled", False)),
        "running": _canary_running,
        "ports": cfg.get("ports", [2323, 4450, 6379]),
        "boundPorts": list(_canary_bound_ports),
        "failedPorts": list(_canary_failed_ports) if cfg.get("enabled") else [],
        "hits": hits[:50],
        "hitCount": len(hits),
    }


def configure_canary(data_dir: Path, topology_path: Path, payload: Dict[str, Any]) -> Dict[str, Any]:
    enabled = bool(payload.get("enabled", False))
    raw_ports = payload.get("ports", [2323, 4450, 6379])
    if isinstance(raw_ports, str):
        raw_ports = [x for x in raw_ports.replace(";", ",").split(",") if x.strip()]
    ports = list(dict.fromkeys(int(x) if str(x).strip().isdigit() else 0 for x in (raw_ports or [])))
    if enabled and (not 1 <= len(ports) <= 8 or not all(1024 <= p <= 65535 for p in ports)):
        return {"ok": False, "error_key": "canaryPortBadPorts", "error": "Enter 1 to 8 ports between 1024 and 65535."}
    ports = [p for p in ports if 1024 <= p <= 65535][:8]
    _write_json(_canary_cfg_file(data_dir), {"enabled": enabled, "ports": ports})
    if enabled:
        start_canary_listeners(data_dir, topology_path, ports)
    else:
        stop_canary_listeners()
    return get_canary_status(data_dir)


def autostart_canary(data_dir: Path, topology_path: Path, notify: Optional[Callable[..., Any]] = None) -> Dict[str, Any]:
    """At server start: open the trap again if it was armed, and connect it to the alerts."""
    global _notify
    _notify = notify
    cfg = _read_json(_canary_cfg_file(data_dir), {})
    if cfg.get("enabled") and cfg.get("ports"):
        start_canary_listeners(data_dir, topology_path, cfg["ports"])
    return get_canary_status(data_dir)


def clear_canary_hits(data_dir: Path) -> Dict[str, Any]:
    _write_json(_canary_hits_file(data_dir), [])
    return get_canary_status(data_dir)


def route_v46_canary_get(req: Any) -> None:
    req.send(200, get_canary_status(req.data_dir))


def route_v46_canary_config(req: Any) -> None:
    req.send(200, configure_canary(req.data_dir, req.topology_path(), req.body()))


def route_v46_canary_clear(req: Any) -> None:
    req.body(allow_empty=True)
    req.send(200, clear_canary_hits(req.data_dir))


# HTTP routes (modules/core/z9_router.py)
ROUTES = [
    ("GET", "/api/v46/canary", route_v46_canary_get, "audit"),
    ("POST", "/api/v46/canary/config", route_v46_canary_config, "audit"),
    ("POST", "/api/v46/canary/clear", route_v46_canary_clear, "audit"),
]
