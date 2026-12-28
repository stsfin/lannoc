"""Network scan of a server agent (agent-rust/src/agent/net_scan.rs): the switch, and the reports of the devices it finds.

The server is told at check-in how often to scan. Its reports go to the network probes (z9_probe_hub.py), where the endpoint
has a probe of its own, so its finds are matched, added to the map and shown as online the same way."""
from __future__ import annotations

import ipaddress
from pathlib import Path
from typing import Any

import z9_probe_hub as _hub
from z9_rmm_store import _append_audit, _load_state, _load_state_ro, _save_state, _STATE_LOCK, is_agent_online

FEATURE = "network-scan"
MIN_MINUTES, MAX_MINUTES, USUAL_MINUTES = 5, 1440, 15


def _is_server(ag: dict[str, Any]) -> bool:
    return str(ag.get("device_role") or "").lower() == "server"


def _can(ag: dict[str, Any]) -> bool:
    return FEATURE in (ag.get("features") or [])


def _setting(ag: dict[str, Any]) -> dict[str, Any]:
    own = ag.get("network_scan") if isinstance(ag.get("network_scan"), dict) else {}
    return {"enabled": own.get("enabled") is True, "every_min": int(own.get("every_min") or USUAL_MINUTES), "subnet": str(own.get("subnet") or "")}


def scans(ag: dict[str, Any]) -> bool:
    return _setting(ag)["enabled"] and _is_server(ag) and _can(ag) and not ag.get("revoked")


def save_settings(data_dir: Path, agent_id: str, enabled: bool, every_min: Any = USUAL_MINUTES, subnet: str = "", actor: str = "admin") -> dict[str, Any]:
    try:
        minutes = int(every_min)
    except (TypeError, ValueError):
        minutes = 0
    if enabled and not MIN_MINUTES <= minutes <= MAX_MINUTES:
        return {"ok": False, "error_key": "nscErrMinutes", "error_params": {"a": MIN_MINUTES, "b": MAX_MINUTES}, "error": f"Enter a time between {MIN_MINUTES} and {MAX_MINUTES} minutes."}
    cidr = str(subnet or "").strip()
    if cidr:
        try:
            cidr = str(ipaddress.IPv4Network(cidr, strict=False))
        except ValueError:
            return {"ok": False, "error_key": "ipamErrCidr", "error_params": {"cidr": cidr[:60]}, "error": f"{cidr[:60]} is not a network such as 192.168.10.0/24."}
    with _STATE_LOCK:
        st = _load_state(data_dir)
        ag = (st.get("agents") or {}).get(agent_id)
        if not ag:
            return {"ok": False, "error_key": "commonErrAgentNotFound", "error": "Agent not found"}
        if enabled and not _is_server(ag):
            return {"ok": False, "error_key": "nscErrRole", "error": "Only an endpoint with the role server can scan its network."}
        if enabled and not _can(ag):
            return {"ok": False, "error_key": "updCacheErrOld", "error": "The agent of this endpoint is too old for this. Update it first."}
        ag["network_scan"] = {"enabled": True, "every_min": minutes, "subnet": cidr} if enabled else {**_setting(ag), "enabled": False}
        _save_state(data_dir, st)
        _append_audit(data_dir, {"actor": actor, "action": "agent_network_scan", "agent_id": agent_id, "hostname": ag.get("hostname", ""), **ag["network_scan"]})
        out = {"ok": True, "agent_id": agent_id, "network_scan": ag["network_scan"]}
    if not enabled:
        _hub.forget_agent_probe(data_dir, agent_id)
    return out


def _decoys(data_dir: Path, agents: dict[str, Any]) -> list[str]:
    """"address:port" of the decoy ports (z9_honeypot_sensors.py): a scan that knocks on one would raise an alert."""
    from z9_honeypot_sensors import get_honeypot_config
    cfg = get_honeypot_config(data_dir)["config"]
    if not cfg["enabled"]:
        return []
    where = {p["id"]: p.get("sourceIp") for p in _hub.list_probes(data_dir)["probes"]} | {aid: a.get("ip") for aid, a in agents.items()}
    ports = [d["port"] for d in cfg["decoys"] if isinstance(d, dict) and d.get("enabled")]
    return sorted(f"{where[s]}:{port}" for s in cfg["sensor_ids"] if where.get(s) for port in ports)


def for_check_in(data_dir: Path, agents: dict[str, Any], ag: dict[str, Any]) -> dict[str, Any]:
    """The part of the answer to a check-in: how often this server scans, or None."""
    if not _can(ag):
        return {}
    own = _setting(ag)
    return {"network_scan": {"every_min": own["every_min"], "subnet": own["subnet"], "skip": _decoys(data_dir, agents)} if scans(ag) else None}


def state_of_all(data_dir: Path) -> list[dict[str, Any]]:
    """Every server endpoint: whether it can scan, its setting, and what its last scan found."""
    probes = {p["agentId"]: p for p in _hub.list_probes(data_dir)["probes"] if p.get("agentId")}
    with _STATE_LOCK:
        agents = [dict(a, agent_id=aid) for aid, a in (_load_state_ro(data_dir).get("agents") or {}).items()]
    out = []
    for ag in agents:
        if ag.get("revoked") or not _is_server(ag):
            continue
        p = probes.get(ag["agent_id"]) or {}
        out.append({"agent_id": ag["agent_id"], "hostname": str(ag.get("hostname") or ""), "online": is_agent_online(ag), "can": _can(ag), **_setting(ag),
                    "probe_id": p.get("id") or "", "last_scan": p.get("lastSeen") or "", "networks": p.get("subnet") or "", "fault": p.get("fault") or "",
                    "found": p.get("onlineCount") or 0, "matched": p.get("matchedCount") or 0, "new": p.get("unmatchedCount") or 0,
                    "took_ms": p.get("scanDurationMs") or 0})
    return sorted(out, key=lambda r: r["hostname"].casefold())


# --- routes --------------------------------------------------------------------------------------------------------

def _route_state(req: Any) -> None:
    from z9_rmm_endpoint_tools import allowed, visible
    if allowed(req, "rmm_view"):
        req.send(200, {"ok": True, "servers": visible(req, state_of_all(req.data_dir))})


def _route_toggle(req: Any) -> None:
    from z9_rmm_endpoint_tools import allowed
    body = req.body()
    aid = str(body.get("agent_id") or "")
    if allowed(req, "rmm_agent_admin", [aid]):
        req.send_result(save_settings(req.data_dir, aid, body.get("enabled") is True, body.get("every_min", USUAL_MINUTES),
                                      str(body.get("subnet_cidr") or ""), actor=req.actor()))


def _route_ingest(req: Any) -> None:
    """What a server has found, with the token of its agent."""
    from z9_rmm_enrollment import authenticate_rmm_agent
    ag = authenticate_rmm_agent(req.data_dir, str(req.headers.get("Authorization") or ""))
    if not ag:
        return req.send(401, {"ok": False, "error": "Invalid or revoked agent token"})
    if not scans(ag):
        return req.send(409, {"ok": False, "error": "The network scan of this endpoint is off"})
    req.send(200, _hub.take_report(req, _hub.agent_probe(req.data_dir, ag), req.body()))


ROUTES = [
    ("GET", "/api/v59/probe-discoveries",  _route_state, "rmm"),
    ("POST", "/api/v59/agent-probe/toggle", _route_toggle, "rmm"),
    ("POST", "/api/v59/agent-probe/ingest", _route_ingest, None),
]
