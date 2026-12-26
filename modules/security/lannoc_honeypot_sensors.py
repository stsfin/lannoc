"""Decoy ports on servers and probes: configuration, DecoyPortListener with port-in-use detection,
authenticated sensor status/hit reporting (/api/v63/honeypot/sensor-report), and event log.
"""
from __future__ import annotations

import ipaddress
import re
import secrets
import socket
import threading
from pathlib import Path
from typing import Any, Callable

from lannoc_common import NumberError, now_iso, number_between, read_json, write_json
from lannoc_msp_fleet_data import fleet_agents, map_nodes

_LOCK = threading.Lock()


def _honeypot_cfg_path(data_dir: Path) -> Path:
    return data_dir / "honeypot_config.json"


def _honeypot_events_path(data_dir: Path) -> Path:
    return data_dir / "honeypot_events.json"


def _honeypot_status_path(data_dir: Path) -> Path:
    return data_dir / "honeypot_sensor_status.json"


DEFAULT_HONEYPOT_DECOYS = [
    {"port": 2222, "service": "SSH", "enabled": True},
    {"port": 2323, "service": "Telnet", "enabled": True},
    {"port": 4450, "service": "SMB", "enabled": False},
    {"port": 3390, "service": "RDP", "enabled": False},
    {"port": 8088, "service": "HTTP", "enabled": True},
]


def _refuse(key: str, error: str, **params: str) -> dict[str, Any]:
    return {"ok": False, "error_key": key, "error": error, **({"error_params": params} if params else {})}


def _load_sensor_status(data_dir: Path) -> dict[str, dict[str, Any]]:
    raw = read_json(_honeypot_status_path(data_dir), {})
    return {str(k): v for k, v in raw.items() if isinstance(v, dict)} if isinstance(raw, dict) else {}


def get_honeypot_config(data_dir: Path) -> dict[str, Any]:
    raw = read_json(_honeypot_cfg_path(data_dir), {})
    cfg = raw if isinstance(raw, dict) else {}
    enabled = cfg.get("enabled") is True
    sensor_ids = cfg.get("sensor_ids") if isinstance(cfg.get("sensor_ids"), list) else []
    status = _load_sensor_status(data_dir)
    listening = bool(enabled and any(status.get(sid, {}).get("bound_ports") for sid in sensor_ids))
    return {"ok": True, "listening": listening, "sensor_status": status, "config": {
        "enabled": enabled,
        "acknowledged_risks": cfg.get("acknowledged_risks") is True,
        "sensor_ids": sensor_ids,
        "decoys": cfg.get("decoys") if isinstance(cfg.get("decoys"), list) else DEFAULT_HONEYPOT_DECOYS,
    }}


def get_sensor_decoys(data_dir: Path, sensor_id: str) -> list[dict[str, Any]]:
    """Return enabled decoy ports assigned to this server agent or probe (empty list if disabled/unassigned)."""
    sid = str(sensor_id or "").strip()
    if not sid:
        return []
    cfg = get_honeypot_config(data_dir)["config"]
    if not cfg.get("enabled") or sid not in (cfg.get("sensor_ids") or []):
        return []
    return [
        {"port": int(d["port"]), "service": str(d.get("service") or d["port"])}
        for d in (cfg.get("decoys") or []) if isinstance(d, dict) and d.get("enabled")
    ]


def report_sensor_status(data_dir: Path, sensor_id: str, bound_ports: list[int], failed_ports: list[dict[str, Any]]) -> dict[str, Any]:
    sid = str(sensor_id or "").strip()[:80]
    if not sid:
        return {"ok": False, "error": "sensor_id is required"}
    clean_bound = sorted({int(p) for p in (bound_ports or []) if 1 <= int(p) <= 65535})[:12]
    clean_failed = [
        {"port": int(f["port"]), "reason": str(f.get("reason") or "Port already in use")[:120]}
        for f in (failed_ports or [])[:12] if isinstance(f, dict) and str(f.get("port") or "").isdigit()
    ]
    entry = {"bound_ports": clean_bound, "failed_ports": clean_failed, "updated_at": now_iso()}
    with _LOCK:
        st = _load_sensor_status(data_dir)
        st[sid] = entry
        write_json(_honeypot_status_path(data_dir), st)
    return {"ok": True, "sensor_id": sid, **entry}


class DecoyPortListener:
    """Bind decoy TCP ports on a probe or server, warning on ports already in use and reporting knocks."""

    def __init__(self, decoys: list[dict[str, Any]], on_hit: Callable[[str, int, str], None], bind_host: str = "0.0.0.0") -> None:
        self._decoys = decoys
        self._on_hit = on_hit
        self._bind_host = bind_host
        self._sockets: list[socket.socket] = []
        self.bound_ports: list[int] = []
        self.failed_ports: list[dict[str, Any]] = []

    def start(self) -> tuple[list[int], list[dict[str, Any]]]:
        self.stop()
        for d in self._decoys[:12]:
            port = int(d["port"])
            svc = str(d.get("service") or port)
            s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            try:
                s.bind((self._bind_host, port))
                s.listen(8)
                self._sockets.append(s)
                self.bound_ports.append(port)
                threading.Thread(target=self._accept_loop, args=(s, port, svc), daemon=True, name=f"decoy-{port}").start()
            except OSError as exc:
                try:
                    s.close()
                except OSError:
                    pass
                self.failed_ports.append({"port": port, "reason": f"Port already in use or unavailable ({exc})"})
        return list(self.bound_ports), list(self.failed_ports)

    def _accept_loop(self, sock: socket.socket, port: int, service: str) -> None:
        while True:
            try:
                conn, addr = sock.accept()
            except OSError:
                break
            src_ip = addr[0] if addr else "127.0.0.1"
            try:
                conn.close()
            except OSError:
                pass
            try:
                self._on_hit(src_ip, port, service)
            except Exception as exc:
                print(f"[decoy:{port}] hit callback failed: {exc}")

    def stop(self) -> None:
        for s in self._sockets:
            try:
                s.close()
            except OSError:
                pass
        self._sockets.clear()
        self.bound_ports.clear()
        self.failed_ports.clear()


def save_honeypot_config(data_dir: Path, payload: dict[str, Any]) -> dict[str, Any]:
    from lannoc_probe_hub import list_probes
    enabled, ack = payload.get("enabled") is True, payload.get("acknowledged_risks") is True
    if enabled and not ack:
        return _refuse("v63ErrHpAck", "Confirm the warnings first.")
    raw_ids = payload.get("sensor_ids")
    sensors = [str(x).strip() for x in raw_ids if str(x).strip()][:200] if isinstance(raw_ids, list) else []
    good = {a["agent_id"] for a in fleet_agents(data_dir) if str(a.get("device_role") or "").lower() == "server"}
    good |= {str(p.get("id") or "") for p in list_probes(data_dir).get("probes") or []}
    for sid in sensors:
        if sid not in good:
            return _refuse("v63ErrHpSensor", f"{sid} cannot be a sensor: only servers and probes can.", id=sid)
    decoys = []
    raw_decoys = payload["decoys"] if isinstance(payload.get("decoys"), list) else DEFAULT_HONEYPOT_DECOYS
    try:
        for d in raw_decoys[:12]:
            d = d if isinstance(d, dict) else {}
            port = int(number_between("port", d.get("port"), 1, 65535))
            decoys.append({"port": port, "service": str(d.get("service") or port).strip()[:60], "enabled": d.get("enabled") is True})
    except NumberError as exc:
        return exc.refusal()
    cfg = {"enabled": enabled, "acknowledged_risks": ack, "sensor_ids": sensors, "decoys": decoys, "updated_at": now_iso()}
    with _LOCK:
        write_json(_honeypot_cfg_path(data_dir), cfg)
    return {"ok": True, "listening": False, "config": cfg}


def _mac(value: Any) -> str:
    return re.sub(r"[^0-9A-F]", "", str(value or "").upper())


def record_honeypot_hit(data_dir: Path, payload: dict[str, Any], topology: dict[str, Any] | None = None) -> dict[str, Any]:
    raw_ip = str(payload.get("src_ip") or "").strip()[:60]
    try:
        src = str(ipaddress.ip_address(raw_ip))
        port = int(number_between("dst_port", payload.get("dst_port", 2222), 1, 65535))
    except NumberError as exc:
        return exc.refusal()
    except ValueError:
        return _refuse("v63ErrAddress", f"This is not an IP address: {raw_ip}", ip=raw_ip)
    mac = _mac(payload.get("src_mac"))
    mac = mac if len(mac) == 12 else ""
    node = next((n for n in map_nodes(topology)
                 if src in [n.get("ip"), *(n.get("ips") if isinstance(n.get("ips"), list) else [])] or (mac and _mac(n.get("mac")) == mac)), None)
    ev = {
        "event_id": f"hp_{secrets.token_hex(5)}",
        "ts": now_iso(),
        "severity": "critical",
        "sensor_id": str(payload.get("sensor_id") or "").strip()[:80],
        "src_ip": src,
        "src_mac": ":".join(mac[i:i + 2] for i in range(0, 12, 2)) if mac else "",
        "dst_port": port,
        "service": str(payload.get("service") or "").strip()[:60],
        "matched_node": {"id": node.get("id"), "label": str(node.get("label") or src)} if node else None,
    }
    with _LOCK:
        write_json(_honeypot_events_path(data_dir), {"events": [ev, *list_honeypot_events(data_dir)["events"]][:200]})
    return {"ok": True, "event": ev}


def list_honeypot_events(data_dir: Path) -> dict[str, Any]:
    store = read_json(_honeypot_events_path(data_dir), {})
    rows = store.get("events") if isinstance(store, dict) else None
    events = [e for e in rows if isinstance(e, dict)] if isinstance(rows, list) else []
    return {"ok": True, "count": len(events), "events": events}


def _route_config_get(req: Any) -> None:
    req.send(200, get_honeypot_config(req.data_dir))


def _route_config_save(req: Any) -> None:
    req.send_result(save_honeypot_config(req.data_dir, req.body()))


def _route_events(req: Any) -> None:
    req.send(200, list_honeypot_events(req.data_dir))


def _route_alert(req: Any) -> None:
    req.send_result(record_honeypot_hit(req.data_dir, req.body(), req.topology()))


def _route_sensor_report(req: Any) -> None:
    """Authenticated endpoint for enrolled server agents or probes to report bound/in-use decoy ports and knocks."""
    import lannoc_rmm_agent as _rmm
    sensor_id = ""
    auth_hdr = str(req.headers.get("Authorization") or "")
    tok = auth_hdr[7:].strip() if auth_hdr.lower().startswith("bearer ") else str(req.headers.get("X-RMM-Agent-Token") or "").strip()
    if tok:
        ag = _rmm.authenticate_rmm_agent(req.data_dir, tok)
        if ag:
            sensor_id = str(ag.get("agent_id") or "")
    if not sensor_id:
        ptok = str(req.headers.get("X-Probe-Token") or "").strip()
        if ptok:
            from lannoc_probe_hub import list_probes
            for pr in list_probes(req.data_dir).get("probes") or []:
                if isinstance(pr, dict) and pr.get("token") and secrets.compare_digest(str(pr["token"]), ptok):
                    sensor_id = str(pr.get("id") or "")
                    break
    if not sensor_id:
        return req.send(401, {"ok": False, "error": "Valid agent or probe token required"})
    body = req.body(allow_empty=False)
    out: dict[str, Any] = {"ok": True, "sensor_id": sensor_id}
    if "bound_ports" in body or "failed_ports" in body:
        out["status"] = report_sensor_status(req.data_dir, sensor_id, body.get("bound_ports") or [], body.get("failed_ports") or [])
    if body.get("hit") and isinstance(body["hit"], dict):
        hit_payload = {**body["hit"], "sensor_id": sensor_id}
        out["event"] = record_honeypot_hit(req.data_dir, hit_payload, req.topology())
    out["decoys"] = get_sensor_decoys(req.data_dir, sensor_id)
    req.send(200, out)


ROUTES = [
    ("GET",  "/api/v63/honeypot/config",        _route_config_get,    None),
    ("POST", "/api/v63/honeypot/config",        _route_config_save,   None),
    ("GET",  "/api/v63/honeypot/events",        _route_events,        None),
    ("POST", "/api/v63/honeypot/alert",         _route_alert,         None),
    ("POST", "/api/v63/honeypot/sensor-report", _route_sensor_report, None),
]
