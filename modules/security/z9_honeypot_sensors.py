"""Decoy ports on servers and probes: configuration, live bound/in-use port status from probes & server agents,
and authenticated hit reporting (/api/v63/honeypot/sensor-report).
"""
from __future__ import annotations

import ipaddress
import re
import secrets
import threading
from pathlib import Path
from typing import Any

import z9_listen
from z9_common import NumberError, has_address, now_iso, number_between, read_json, write_json
from z9_msp_fleet_data import fleet_agents, map_nodes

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


def list_available_sensors(data_dir: Path) -> list[dict[str, str]]:
    """Return all eligible decoy sensors: server-role RMM agents and enrolled network probes."""
    from z9_probe_hub import list_probes
    out: list[dict[str, str]] = []
    for a in fleet_agents(data_dir):
        if str(a.get("device_role") or "").lower() == "server":
            aid = str(a.get("agent_id") or "").strip()
            if aid:
                out.append({"id": aid, "label": str(a.get("hostname") or aid), "kind": "server"})
    for p in list_probes(data_dir).get("probes") or []:
        pid = str(p.get("id") or "").strip()
        if pid and not p.get("agentId"):  # a server agent is in the list already
            out.append({"id": pid, "label": str(p.get("name") or p.get("hostname") or pid), "kind": "probe"})
    return out


def get_honeypot_config(data_dir: Path) -> dict[str, Any]:
    raw = read_json(_honeypot_cfg_path(data_dir), {})
    cfg = raw if isinstance(raw, dict) else {}
    enabled = cfg.get("enabled") is True
    sensor_ids = cfg.get("sensor_ids") if isinstance(cfg.get("sensor_ids"), list) else []
    status = {sid: st for sid, st in _load_sensor_status(data_dir).items() if enabled and sid in sensor_ids}  # not of one that was taken out
    listening = any(st.get("bound_ports") for st in status.values())
    return {"ok": True, "listening": listening, "sensor_status": status, "available_sensors": list_available_sensors(data_dir), "config": {
        "enabled": enabled,
        "acknowledged_risks": cfg.get("acknowledged_risks") is True,
        "sensor_ids": sensor_ids,
        "decoys": cfg.get("decoys") if isinstance(cfg.get("decoys"), list) else DEFAULT_HONEYPOT_DECOYS,
    }}


def get_sensor_decoys(data_dir: Path, sensor_id: str) -> list[dict[str, Any]]:
    """Return enabled decoy ports assigned to this server agent or probe."""
    sid = str(sensor_id or "").strip()
    if not sid:
        return []
    cfg = get_honeypot_config(data_dir)["config"]
    if not cfg.get("enabled") or sid not in (cfg.get("sensor_ids") or []):
        return []
    return [
        {"port": int(d["port"]), "service": str(d.get("service") or d["port"]), **({"ipv6": True} if z9_listen.ipv6_on() else {})}
        for d in (cfg.get("decoys") or []) if isinstance(d, dict) and d.get("enabled")
    ]


def report_sensor_status(data_dir: Path, sensor_id: str, bound_ports: list[int], failed_ports: list[dict[str, Any]],
                         firewall_closed: bool = False) -> dict[str, Any]:
    sid = str(sensor_id or "").strip()[:80]
    if not sid:
        return {"ok": False, "error": "sensor_id is required"}
    clean_bound = sorted({int(p) for p in (bound_ports or []) if str(p).isdigit() and 1 <= int(p) <= 65535})[:12]
    clean_failed = [
        {"port": int(f["port"]), "reason": str(f.get("reason") or "Port already in use")[:120]}
        for f in (failed_ports or [])[:12] if isinstance(f, dict) and str(f.get("port") or "").isdigit()
    ]
    entry: dict[str, Any] = {"bound_ports": clean_bound, "failed_ports": clean_failed, "updated_at": now_iso()}
    if firewall_closed is True and clean_bound:
        entry["firewall_closed"] = True
    with _LOCK:
        st = _load_sensor_status(data_dir)
        st[sid] = entry
        write_json(_honeypot_status_path(data_dir), st)
    return {"ok": True, "sensor_id": sid, **entry}


def save_honeypot_config(data_dir: Path, payload: dict[str, Any]) -> dict[str, Any]:
    from z9_probe_hub import list_probes
    enabled, ack = payload.get("enabled") is True, payload.get("acknowledged_risks") is True
    if enabled and not ack:
        return _refuse("honeypotErrHpAck", "Confirm the warnings first.")
    raw_ids = payload.get("sensor_ids")
    sensors = [str(x).strip() for x in raw_ids if str(x).strip()][:200] if isinstance(raw_ids, list) else []
    good = {a["agent_id"] for a in fleet_agents(data_dir) if str(a.get("device_role") or "").lower() == "server"}
    good |= {str(p.get("id") or "") for p in list_probes(data_dir).get("probes") or []}
    for sid in sensors:
        if sid not in good:
            return _refuse("honeypotErrHpSensor", f"{sid} cannot be a sensor: only servers and probes can.", id=sid)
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
    return {**get_honeypot_config(data_dir), "config": cfg}


def _mac(value: Any) -> str:
    return re.sub(r"[^0-9A-F]", "", str(value or "").upper())


def record_honeypot_hit(data_dir: Path, payload: dict[str, Any], topology: dict[str, Any] | None = None,
                        notify: Any = None) -> dict[str, Any]:
    raw_ip = str(payload.get("src_ip") or "").strip()[:60]
    try:
        src = z9_listen.sender((str(ipaddress.ip_address(raw_ip)),))
        port = int(number_between("dst_port", payload.get("dst_port", 2222), 1, 65535))
    except NumberError as exc:
        return exc.refusal()
    except ValueError:
        return _refuse("commonErrAddress", f"This is not an IP address: {raw_ip}", ip=raw_ip)
    mac = _mac(payload.get("src_mac"))
    mac = mac if len(mac) == 12 else ""
    node = next((n for n in map_nodes(topology)
                 if has_address(n, src) or (mac and _mac(n.get("mac")) == mac)), None)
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
    if not z9_listen.worth_an_alert(src):
        return {"ok": True, "event": ev}
    who = f"{ev['matched_node']['label']} ({src})" if ev["matched_node"] else src
    where = f" on {ev['sensor_id']}" if ev["sensor_id"] else ""
    svc = f" ({ev['service']})" if ev["service"] else ""
    text = f"Decoy port {port}{svc}{where} was touched from {who}"
    try:
        from z9_alert_tickets import ingest_alert_dedup
        ingest_alert_dedup(
            data_dir,
            f"decoy:{ev['sensor_id'] or 'api'}:{src}:{port}",
            text,
            "critical",
            i18n={"title_key": "canaryPortTkCanary", "title_params": {"name": who, "port": port}},
        )
    except Exception as exc:
        print(f"[honeypot] ticket failed: {exc}", flush=True)
    if callable(notify):
        try:
            node_id = str((ev["matched_node"] or {}).get("id") or f"decoy:{src}")
            label = str((ev["matched_node"] or {}).get("label") or src)
            notify("canary_hit", node_id, label, text, ev["ts"])
        except Exception as exc:
            print(f"[honeypot] notify failed: {exc}", flush=True)
    return {"ok": True, "event": ev}


def list_honeypot_events(data_dir: Path) -> dict[str, Any]:
    store = read_json(_honeypot_events_path(data_dir), {})
    rows = store.get("events") if isinstance(store, dict) else None
    events = [e for e in rows if isinstance(e, dict)] if isinstance(rows, list) else []
    return {"ok": True, "count": len(events), "events": events}


def _route_config_get(req: Any) -> None:
    from z9_rmm_endpoint_tools import scoped_agent_ids
    res, ids = get_honeypot_config(req.data_dir), scoped_agent_ids(req)
    if ids is not None:
        res["available_sensors"] = [s for s in res["available_sensors"] if s["id"] in ids]
        res["sensor_status"] = {k: v for k, v in res["sensor_status"].items() if k in ids}
    req.send(200, res)


def _route_config_save(req: Any) -> None:
    req.send_result(save_honeypot_config(req.data_dir, req.body()))


def _route_events(req: Any) -> None:
    req.send(200, list_honeypot_events(req.data_dir))


def _route_alert(req: Any) -> None:
    req.send_result(record_honeypot_hit(req.data_dir, req.body(), req.topology(), notify=req.alert_callback()))


def _route_sensor_report(req: Any) -> None:
    """Authenticated endpoint for enrolled server agents and network probes to report bound/in-use decoy ports and knocks."""
    import z9_rmm_agent as _rmm
    from z9_probe_hub import authenticate_probe
    sensor_id = ""
    auth_hdr = str(req.headers.get("Authorization") or "")
    bearer = auth_hdr[7:].strip() if auth_hdr.lower().startswith("bearer ") else ""
    ag_tok = bearer or str(req.headers.get("X-RMM-Agent-Token") or "").strip()
    if ag_tok:
        ag = _rmm.authenticate_rmm_agent(req.data_dir, ag_tok)
        if ag:
            sensor_id = str(ag.get("agent_id") or "")
    if not sensor_id:
        ptok = str(req.headers.get("X-Probe-Token") or "").strip() or bearer
        if ptok:
            pr = authenticate_probe(req.data_dir, ptok)
            if pr:
                sensor_id = str(pr.get("id") or "")
    if not sensor_id:
        return req.send(401, {"ok": False, "error": "Valid agent or probe token required"})
    body = req.body(allow_empty=False)
    out: dict[str, Any] = {"ok": True, "sensor_id": sensor_id}
    if "bound_ports" in body or "failed_ports" in body:
        out["status"] = report_sensor_status(req.data_dir, sensor_id, body.get("bound_ports") or [], body.get("failed_ports") or [],
                                             body.get("firewall_closed") is True)
    if body.get("hit") and isinstance(body["hit"], dict):
        out["event"] = record_honeypot_hit(req.data_dir, {**body["hit"], "sensor_id": sensor_id}, req.topology(), notify=req.alert_callback())
    out["decoys"] = get_sensor_decoys(req.data_dir, sensor_id)
    req.send(200, out)


ROUTES = [
    ("GET",  "/api/v63/honeypot/config",        _route_config_get,    None),
    ("POST", "/api/v63/honeypot/config",        _route_config_save,   None),
    ("GET",  "/api/v63/honeypot/events",        _route_events,        None),
    ("POST", "/api/v63/honeypot/alert",         _route_alert,         None),
    ("POST", "/api/v63/honeypot/sensor-report", _route_sensor_report, None),
]
