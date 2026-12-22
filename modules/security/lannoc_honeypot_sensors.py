"""Decoy ports on servers and probes: their settings, and the hits that are reported."""
from __future__ import annotations

import secrets
from pathlib import Path
from typing import Any

from lannoc_common import now_iso as utc_now_iso, read_json as load_json_file, write_json as atomic_write_json
from lannoc_golden_templates import _read_rmm_agents
from lannoc_idle_resources import _read_data_json


def _honeypot_cfg_path(data_dir: Path) -> Path:
    return data_dir / "honeypot_config.json"


def _honeypot_events_path(data_dir: Path) -> Path:
    return data_dir / "honeypot_events.json"


DEFAULT_HONEYPOT_DECOYS = [
    {"port": 2222, "service": "Fake SSH Trap", "enabled": True},
    {"port": 2323, "service": "Fake Telnet Trap", "enabled": True},
    {"port": 4450, "service": "Fake SMB Canary", "enabled": False},
    {"port": 3390, "service": "Fake RDP Canary", "enabled": False},
    {"port": 8088, "service": "Fake Router/NAS Admin Login", "enabled": True},
]


def get_honeypot_config(data_dir: Path) -> dict[str, Any]:
    cfg = load_json_file(_honeypot_cfg_path(data_dir), {})
    if not isinstance(cfg, dict):
        cfg = {}
    return {
        "ok": True,
        "config": {
            "enabled": bool(cfg.get("enabled", False)),
            "sensor_ids": cfg.get("sensor_ids") if isinstance(cfg.get("sensor_ids"), list) else [],
            "decoys": cfg.get("decoys") if isinstance(cfg.get("decoys"), list) else DEFAULT_HONEYPOT_DECOYS,
            "auto_isolate_approval": bool(cfg.get("auto_isolate_approval", True)),
        },
    }


def save_honeypot_config(data_dir: Path, payload: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(payload, dict):
        return {"ok": False, "error": "Invalid honeypot config"}
    enabled = bool(payload.get("enabled", False))
    ack = bool(payload.get("acknowledged_risks", False))
    if enabled and not ack:
        return {"ok": False, "error": "Admin must explicitly acknowledge honeypot warnings & caveats before enabling."}
    sensor_ids = [str(x).strip() for x in (payload.get("sensor_ids") or []) if str(x).strip()]
    # Strictly block workstations — only Server RMM Agents (device_role == "server") and dedicated Remote Probes are allowed
    agents_by_id = {str(a.get("agent_id") or ""): a for a in _read_rmm_agents(data_dir)}
    for sid in sensor_ids:
        ag = agents_by_id.get(sid)
        if ag and str(ag.get("device_role") or "workstation").lower() != "server":
            return {"ok": False, "error": f"Honeypot decoys are strictly limited to Servers & dedicated Probes (blocked on workstation '{sid}')."}
    decoys = payload.get("decoys") if isinstance(payload.get("decoys"), list) else DEFAULT_HONEYPOT_DECOYS
    cfg = {
        "enabled": enabled,
        "acknowledged_risks": ack,
        "servers_and_probes_only": True,
        "sensor_ids": sensor_ids,
        "decoys": decoys[:12],
        "auto_isolate_approval": bool(payload.get("auto_isolate_approval", True)),
        "updated_at": utc_now_iso(),
    }
    atomic_write_json(_honeypot_cfg_path(data_dir), cfg)
    return {"ok": True, "config": cfg}


def record_honeypot_hit(data_dir: Path, payload: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(payload, dict):
        return {"ok": False, "error": "Invalid honeypot hit payload"}
    src_ip = str(payload.get("src_ip") or "").strip()
    if not src_ip:
        return {"ok": False, "error": "src_ip is required"}
    src_mac = str(payload.get("src_mac") or "").strip().upper()
    dst_port = int(payload.get("dst_port") or 2222)
    service = str(payload.get("service") or f"Canary :{dst_port}").strip()
    sensor_id = str(payload.get("sensor_id") or "probe").strip()

    # Correlate against topology nodes
    data = _read_data_json(data_dir)
    matched_node = None
    for n in (data.get("nodes") or []):
        if not isinstance(n, dict):
            continue
        if str(n.get("ip") or "").strip() == src_ip or (src_mac and str(n.get("mac") or "").strip().upper() == src_mac):
            matched_node = {"id": n.get("id"), "label": n.get("label") or n.get("name") or src_ip}
            break

    ev = {
        "event_id": f"hp_{secrets.token_hex(5)}",
        "ts": utc_now_iso(),
        "severity": "critical",
        "sensor_id": sensor_id,
        "src_ip": src_ip,
        "src_mac": src_mac,
        "dst_port": dst_port,
        "service": service,
        "matched_node": matched_node,
        "detail": f"Lateral-movement canary hit on {service} (:{dst_port}) from {src_ip}",
    }
    store = load_json_file(_honeypot_events_path(data_dir), {"events": []})
    events = [e for e in (store.get("events", []) if isinstance(store, dict) else []) if isinstance(e, dict)]
    events.insert(0, ev)
    events = events[:200]
    atomic_write_json(_honeypot_events_path(data_dir), {"events": events})
    return {"ok": True, "event": ev}


def list_honeypot_events(data_dir: Path) -> dict[str, Any]:
    store = load_json_file(_honeypot_events_path(data_dir), {"events": []})
    events = [e for e in (store.get("events", []) if isinstance(store, dict) else []) if isinstance(e, dict)]
    return {"ok": True, "count": len(events), "events": events}


def _route_config_get(req: Any) -> None:
    req.send(200, get_honeypot_config(req.data_dir))


def _route_config_save(req: Any) -> None:
    req.send_result(save_honeypot_config(req.data_dir, req.body()))


def _route_events(req: Any) -> None:
    req.send(200, list_honeypot_events(req.data_dir))


def _route_alert(req: Any) -> None:
    req.send_result(record_honeypot_hit(req.data_dir, req.body()))


ROUTES = [
    ("GET",  "/api/v63/honeypot/config", _route_config_get,  None),
    ("POST", "/api/v63/honeypot/config", _route_config_save, None),
    ("GET",  "/api/v63/honeypot/events", _route_events,      None),
    ("POST", "/api/v63/honeypot/alert",  _route_alert,       None),
]
