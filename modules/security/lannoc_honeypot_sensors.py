"""Decoy ports on servers and probes: their settings, and hits that something else reports through the API.

The agents and probes cannot open decoy ports yet (docs/ROADMAP.md): "listening" is always False. The trap that works today is
the canary on this server, in lannoc_canary_cve.py.
"""
from __future__ import annotations

import ipaddress
import re
import secrets
import threading
from pathlib import Path
from typing import Any

from lannoc_common import NumberError, now_iso, number_between, read_json, write_json
from lannoc_msp_fleet_data import fleet_agents, map_nodes

_LOCK = threading.Lock()


def _honeypot_cfg_path(data_dir: Path) -> Path:
    return data_dir / "honeypot_config.json"


def _honeypot_events_path(data_dir: Path) -> Path:
    return data_dir / "honeypot_events.json"


DEFAULT_HONEYPOT_DECOYS = [
    {"port": 2222, "service": "SSH", "enabled": True},
    {"port": 2323, "service": "Telnet", "enabled": True},
    {"port": 4450, "service": "SMB", "enabled": False},
    {"port": 3390, "service": "RDP", "enabled": False},
    {"port": 8088, "service": "HTTP", "enabled": True},
]


def _refuse(key: str, error: str, **params: str) -> dict[str, Any]:
    return {"ok": False, "error_key": key, "error": error, **({"error_params": params} if params else {})}


def get_honeypot_config(data_dir: Path) -> dict[str, Any]:
    raw = read_json(_honeypot_cfg_path(data_dir), {})
    cfg = raw if isinstance(raw, dict) else {}
    return {"ok": True, "listening": False, "config": {
        "enabled": cfg.get("enabled") is True,
        "acknowledged_risks": cfg.get("acknowledged_risks") is True,
        "sensor_ids": cfg.get("sensor_ids") if isinstance(cfg.get("sensor_ids"), list) else [],
        "decoys": cfg.get("decoys") if isinstance(cfg.get("decoys"), list) else DEFAULT_HONEYPOT_DECOYS,
    }}


def save_honeypot_config(data_dir: Path, payload: dict[str, Any]) -> dict[str, Any]:
    from lannoc_probe_netbrain import list_probes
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


ROUTES = [
    ("GET",  "/api/v63/honeypot/config", _route_config_get,  None),
    ("POST", "/api/v63/honeypot/config", _route_config_save, None),
    ("GET",  "/api/v63/honeypot/events", _route_events,      None),
    ("POST", "/api/v63/honeypot/alert",  _route_alert,       None),
]
