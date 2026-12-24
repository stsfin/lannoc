"""Machines that hardly do anything, or are switched off but still take up space.

Virtual machines and containers come from the last poll of the Proxmox hosts (vendor_live.json): their load is the one
reading of that poll. Servers come from the RMM: their load is the average of their check-ins, which are kept for 14 days, and
a server needs a day of them before it is judged. No price is given: Z9 does not know what a machine costs.
"""
from __future__ import annotations

import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from lannoc_common import NumberError, number_between, read_json, to_float
from lannoc_msp_fleet_data import customer_scope, fleet_agents

_OFF = ("stopped", "exited", "halted", "offline")
_MIN_HOURS = 24
_POLL_LASTS_SEC = 2 * 3600  # the hosts are read every 15 minutes


def _is_fresh(value: Any) -> bool:
    try:
        ts = datetime.fromisoformat(str(value or "").replace("Z", "+00:00"))
    except ValueError:
        return False
    return time.time() - (ts if ts.tzinfo else ts.replace(tzinfo=timezone.utc)).timestamp() < _POLL_LASTS_SEC


def _guests(data_dir: Path) -> tuple[list[tuple[dict[str, Any], dict[str, Any]]], list[str]]:
    """(host, machine) of every Proxmox host that was read lately, and the names of the hosts that were not. A template is no machine."""
    live = read_json(data_dir / "vendor_live.json", {})
    items = live.get("items") if isinstance(live, dict) else None
    hosts = [h for h in items or [] if isinstance(h, dict) and h.get("vendor") == "proxmox"]
    good = [h for h in hosts if h.get("ok") and _is_fresh(h.get("polledAt"))]
    return ([(h, g) for h in good for g in h.get("guests") or [] if isinstance(g, dict) and not g.get("template")],
            [str(h.get("name") or h.get("host") or "Proxmox") for h in hosts if h not in good])


def scan_finops_idle_resources(data_dir: Path, cpu_threshold_pct: float = 2.0, idle_days: int = 14, scope: list[str] | None = None) -> dict[str, Any]:
    """scope: the customers the caller's role is limited to. Virtual machines belong to no customer: only for a role that sees all."""
    from lannoc_rmm_db import average_cpu
    findings: list[dict[str, Any]] = []
    guests, unread = _guests(data_dir) if scope is None else ([], [])
    checked, too_new = len(guests), 0
    for host, g in guests:
        cpu, status = to_float(g.get("cpuPct")), str(g.get("status") or "").lower()
        state = "stopped" if status in _OFF else "idle" if cpu is not None and cpu < cpu_threshold_pct else ""
        if state:
            findings.append({"id": f"{host.get('id')}:{g.get('vmid')}", "name": str(g.get("name") or g.get("vmid")), "provider": "Proxmox",
                             "host": str(host.get("name") or ""), "state": state, "cpu_pct": cpu if state == "idle" else None, "hours": None,
                             "read_at": host.get("polledAt")})
    measured = average_cpu(data_dir, time.time() - idle_days * 86400)
    for a in fleet_agents(data_dir, scope):
        if str(a.get("device_role") or "").lower() != "server":
            continue
        m = measured.get(a["agent_id"])
        if not m or m["hours"] < _MIN_HOURS:
            too_new += 1
            continue
        checked += 1
        if m["cpu_pct"] < cpu_threshold_pct:
            findings.append({"id": a["agent_id"], "name": str(a.get("hostname") or a["agent_id"]), "provider": "RMM", "host": "", "state": "idle",
                             "cpu_pct": m["cpu_pct"], "hours": m["hours"], "read_at": None})
    return {"ok": True, "cpu_threshold_pct": cpu_threshold_pct, "idle_days": idle_days, "checked": checked, "too_new": too_new, "unread": unread,
            "finding_count": len(findings), "findings": findings}


def _route_radar(req: Any) -> None:
    try:
        cpu = number_between("cpu_pct", req.query("cpu_pct", "2"), 0, 100)
        days = int(number_between("days", req.query("days", "14"), 1, 14))
    except NumberError as exc:
        req.send(400, exc.refusal())
        return
    req.send(200, scan_finops_idle_resources(req.data_dir, cpu_threshold_pct=cpu, idle_days=days, scope=customer_scope(req)))


ROUTES = [
    ("GET", "/api/v63/finops/radar", _route_radar, None),
]
