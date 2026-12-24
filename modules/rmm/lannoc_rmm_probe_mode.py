"""Probe mode of a server agent: the switch, the hosts reported for it, and the guide to agents and probes.

No agent reads the switch yet, so none scans its network by itself: the page says so and offers no switch."""
from __future__ import annotations

import ipaddress
from pathlib import Path
from typing import Any

from lannoc_common import KeyedError, clean_mac
from lannoc_rmm_endpoint_tools import (
    _agents_lock, _audit, _load_agents, _now_iso, _read_json,
    _save_agents, _write_json, allowed, visible,
)


def get_probe_vs_agent_guide() -> dict[str, Any]:
    return {
        "ok": True,
        "title": "Agent or network probe?",
        "summary": "The agent does not scan the network around it yet. To see the devices of another network, install a network probe there.",
        "when_use_server_agent": ["You want to manage the computer itself: its health, updates, scripts and remote desktop."],
        "when_use_standalone_probe": ["You want to find the devices of a network that Z9 does not reach by itself. One probe per network is enough."],
    }


def toggle_agent_probe_mode(
    data_dir: Path,
    agent_id: str,
    enabled: bool,
    subnet_cidr: str = "",
    actor: str = "admin",
) -> dict[str, Any]:
    aid = str(agent_id or "").strip()
    with _agents_lock():
        store = _load_agents(data_dir)
        agents = store.get("agents") or {}
        ag = agents.get(aid)
        if not isinstance(ag, dict):
            raise KeyedError("v84ErrAgentNotFound", "Unknown or revoked agent")
        role = str(ag.get("device_role") or "workstation").lower()
        if enabled and role != "server":
            return {
                "ok": False,
                "error": "Built-in Network Probe Mode is only available on Server agents (set device_role = server first).",
            }
        cidr = str(subnet_cidr or "").strip()
        if cidr:
            try:
                ipaddress.ip_network(cidr, strict=False)
            except ValueError:
                raise KeyedError("ipamErrCidr", f"{cidr} is not a network such as 192.168.10.0/24.", {"cidr": cidr[:60]}) from None
        ag["probe_mode_enabled"] = bool(enabled)
        ag["probe_subnet_cidr"] = cidr
        ag["probe_updated_at"] = _now_iso()
        _save_agents(data_dir, store)
    _audit(data_dir, "agent_probe_mode", actor=actor, agent_id=aid, detail=f"enabled={enabled} cidr={cidr}")
    return {
        "ok": True,
        "agent_id": aid,
        "probe_mode_enabled": bool(enabled),
        "probe_subnet_cidr": cidr,
    }


def ingest_server_agent_probe(
    data_dir: Path,
    agent_id: str,
    hosts: list[dict[str, Any]],
) -> dict[str, Any]:
    aid = str(agent_id or "").strip()
    if not isinstance(hosts, list):
        return {"ok": False, "error": "hosts must be a list"}
    now = _now_iso()
    with _agents_lock():
        store = _load_agents(data_dir)
        ag = (store.get("agents") or {}).get(aid)
        if not isinstance(ag, dict):
            raise KeyedError("v84ErrAgentNotFound", "Unknown or revoked agent")
        if not ag.get("probe_mode_enabled"):
            return {"ok": False, "error": "Probe mode is not enabled on this server agent"}
        disc_path = data_dir / "server_probe_discoveries.json"
        disc = _read_json(disc_path, {"hosts": {}})
        host_map = disc.get("hosts") if isinstance(disc.get("hosts"), dict) else {}
        added = 0
        updated = 0
        for h in hosts[:512]:
            if not isinstance(h, dict):
                continue
            try:
                ip = str(ipaddress.ip_address(str(h.get("ip") or "").strip()))
            except ValueError:
                continue
            mac = clean_mac(h.get("mac"))
            key = f"{aid}|{mac or ip}"  # two networks can use the same addresses
            existed = key in host_map
            host_map[key] = {
                "ip": ip,
                "mac": mac,
                "hostname": str(h.get("hostname") or "").strip()[:120],
                "vendor": str(h.get("vendor") or "").strip()[:120],
                "rtt_ms": h.get("rtt_ms"),
                "reported_by_agent": aid,
                "last_seen": now,
            }
            if existed:
                updated += 1
            else:
                added += 1
        disc["hosts"] = host_map
        disc["updated_at"] = now
        _write_json(disc_path, disc)
        ag["probe_last_ingest_at"] = now
        ag["probe_discovered_count"] = len(host_map)
        _save_agents(data_dir, store)
    return {"ok": True, "agent_id": aid, "added": added, "updated": updated, "total": len(host_map)}


def list_server_probe_discoveries(data_dir: Path) -> dict[str, Any]:
    disc = _read_json(data_dir / "server_probe_discoveries.json", {"hosts": {}})
    hosts = list((disc.get("hosts") or {}).values()) if isinstance(disc.get("hosts"), dict) else []
    return {"ok": True, "hosts": hosts, "count": len(hosts), "updated_at": disc.get("updated_at")}


# --- routes --------------------------------------------------------------------------------------------------------

def _route_guide(req: Any) -> None:
    req.send(200, get_probe_vs_agent_guide())


def _route_discoveries(req: Any) -> None:
    if allowed(req, "rmm_view", [req.query("agent_id")]):
        res = list_server_probe_discoveries(req.data_dir)
        res["hosts"] = visible(req, res["hosts"], "reported_by_agent")
        req.send(200, {**res, "count": len(res["hosts"])})


def _route_toggle(req: Any) -> None:
    body = req.body()
    aid = str(body.get("agent_id") or "")
    if allowed(req, "rmm_agent_admin", [aid]):
        req.send_result(toggle_agent_probe_mode(req.data_dir, aid, body.get("enabled") is True, subnet_cidr=str(body.get("subnet_cidr") or ""), actor=req.actor()))


def _route_ingest(req: Any) -> None:
    body = req.body()
    aid = str(body.get("agent_id") or "")
    if allowed(req, "rmm_agent_admin", [aid]):
        req.send_result(ingest_server_agent_probe(req.data_dir, aid, body.get("hosts") or []))


ROUTES = [
    ("GET", "/api/v59/probe-guide",        _route_guide, "rmm"),
    ("GET", "/api/v59/probe-discoveries",  _route_discoveries, "rmm"),
    ("POST", "/api/v59/agent-probe/toggle", _route_toggle, "rmm"),
    ("POST", "/api/v59/agent-probe/ingest", _route_ingest, "rmm"),
]
