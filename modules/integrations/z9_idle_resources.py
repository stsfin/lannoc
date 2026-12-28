"""Machines that hardly do anything, or are switched off but still take up space.

Virtual machines and containers come from the last poll of the Proxmox hosts (vendor_live.json): their load is the one
reading of that poll. Servers come from the RMM: their load is the average of their check-ins, which are kept for 14 days, and
a server needs a day of them before it is judged. Monthly cost is computed only from the price typed for a machine or
the power that a server's iLO measured multiplied by the configured electricity rate — never from a fixed guess.
"""
from __future__ import annotations

import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from z9_common import NumberError, number_between, read_json, to_float, write_json
from z9_msp_fleet_data import customer_scope, fleet_agents

_OFF = ("stopped", "exited", "halted", "offline")
_MIN_HOURS = 24
_POLL_LASTS_SEC = 2 * 3600  # the hosts are read every 15 minutes
_HOURS_MONTH = 24.0 * 30.4
_LOCK = threading.Lock()


def _rates_path(data_dir: Path) -> Path:
    return Path(data_dir) / "v63_idle_rates.json"


def load_idle_host_rates(data_dir: Path) -> dict[str, Any]:
    raw = read_json(_rates_path(data_dir), {})
    if not isinstance(raw, dict):
        raw = {}
    rates = raw.get("host_rates") if isinstance(raw.get("host_rates"), dict) else {}
    clean: dict[str, float] = {}
    for k, v in rates.items():
        kk = str(k or "").strip()[:120]
        fv = to_float(v)
        if kk and fv is not None and fv >= 0:
            clean[kk] = round(fv, 2)
    default_cur = __import__("z9_currency").get_server_currency(data_dir)
    cur = str(raw.get("currency") or default_cur).strip().upper()[:8] or default_cur
    return {"host_rates": clean, "currency": cur}


def save_idle_host_rates(data_dir: Path, payload: dict[str, Any]) -> dict[str, Any]:
    with _LOCK:
        cur = load_idle_host_rates(data_dir)
        incoming = payload.get("host_rates")
        if isinstance(incoming, dict):
            merged = dict(cur["host_rates"])
            for k, v in incoming.items():
                kk = str(k or "").strip()[:120]
                if not kk:
                    continue
                if v in (None, ""):
                    merged.pop(kk, None)
                    continue
                fv = to_float(v)
                if fv is None or fv < 0 or fv > 1_000_000:
                    raise NumberError("rate", 0, 1_000_000)
                merged[kk] = round(fv, 2)
            cur["host_rates"] = merged
        if payload.get("currency"):
            cur["currency"] = str(payload["currency"]).strip().upper()[:8] or __import__("z9_currency").get_server_currency(data_dir)
        write_json(_rates_path(data_dir), cur)
    return {"ok": True, **cur}


def _measured_watts_by_key(topology: dict[str, Any] | None) -> dict[str, float]:
    from z9_spot_price import _measured_node_watts
    out: dict[str, float] = {}
    nodes = (topology or {}).get("nodes") if isinstance(topology, dict) else []
    for n in nodes or []:
        if not isinstance(n, dict):
            continue
        w, _source = _measured_node_watts(n)
        if w <= 0:
            continue
        for key in (n.get("id"), n.get("label"), n.get("ip"), *(n.get("ips") or [])):
            s = str(key or "").strip().lower()
            if s:
                out[s] = round(w, 1)
    return out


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


def scan_finops_idle_resources(
    data_dir: Path,
    cpu_threshold_pct: float = 2.0,
    idle_days: int = 14,
    scope: list[str] | None = None,
    topology: dict[str, Any] | None = None,
    settings: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """scope: the customers the caller's role is limited to. Virtual machines belong to no customer: only for a role that sees all."""
    from z9_rmm_db import average_cpu
    rate_cfg = load_idle_host_rates(data_dir)
    host_rates: dict[str, float] = rate_cfg["host_rates"]
    currency: str = rate_cfg["currency"]
    eur_per_kwh = to_float((settings or {}).get("v41PowerRateEur"))
    if eur_per_kwh is None or eur_per_kwh <= 0:
        eur_per_kwh = None
    watts_map = _measured_watts_by_key(topology)

    def _cost_for(fid: str, name: str, state: str, extra_keys: tuple[str, ...] = ()) -> tuple[float | None, str, float | None]:
        if fid in host_rates:
            return host_rates[fid], "host_rate", None
        if state != "stopped" and eur_per_kwh is not None:
            for k in (fid, name, *extra_keys):
                lk = str(k or "").strip().lower()
                if lk and lk in watts_map:
                    w = watts_map[lk]
                    return round((w / 1000.0) * _HOURS_MONTH * eur_per_kwh, 2), "measured_power", w
        return None, "", None

    findings: list[dict[str, Any]] = []
    guests, unread = _guests(data_dir) if scope is None else ([], [])
    checked, too_new = len(guests), 0
    for host, g in guests:
        cpu, status = to_float(g.get("cpuPct")), str(g.get("status") or "").lower()
        state = "stopped" if status in _OFF else "idle" if cpu is not None and cpu < cpu_threshold_pct else ""
        if state:
            fid = f"{host.get('id')}:{g.get('vmid')}"
            gname = str(g.get("name") or g.get("vmid"))
            hname = str(host.get("name") or "")
            mcost, csrc, watts = _cost_for(fid, "", state)
            findings.append({
                "id": fid, "name": gname, "provider": "Proxmox", "host": hname, "state": state,
                "cpu_pct": cpu if state == "idle" else None, "hours": None, "read_at": host.get("polledAt"),
                "monthly_cost": mcost, "cost_source": csrc, "watts": watts,
            })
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
            aname = str(a.get("hostname") or a["agent_id"])
            aip = str(a.get("ip") or "")
            mcost, csrc, watts = _cost_for(a["agent_id"], aname, "idle", extra_keys=(aip,))
            findings.append({
                "id": a["agent_id"], "name": aname, "provider": "RMM", "host": "", "state": "idle",
                "cpu_pct": m["cpu_pct"], "hours": m["hours"], "read_at": None,
                "monthly_cost": mcost, "cost_source": csrc, "watts": watts,
            })
    known_costs = [f["monthly_cost"] for f in findings if f["monthly_cost"] is not None]
    total_cost = round(sum(known_costs), 2) if known_costs else None
    return {
        "ok": True, "cpu_threshold_pct": cpu_threshold_pct, "idle_days": idle_days,
        "checked": checked, "too_new": too_new, "unread": unread,
        "finding_count": len(findings), "findings": findings,
        "currency": currency, "total_monthly_cost": total_cost, "host_rates": {f["id"]: host_rates[f["id"]] for f in findings if f["id"] in host_rates},
    }


def _route_radar(req: Any) -> None:
    try:
        cpu = number_between("cpu_pct", req.query("cpu_pct", "2"), 0, 100)
        days = int(number_between("days", req.query("days", "14"), 1, 14))
    except NumberError as exc:
        req.send(400, exc.refusal())
        return
    req.send(200, scan_finops_idle_resources(
        req.data_dir, cpu_threshold_pct=cpu, idle_days=days, scope=customer_scope(req),
        topology=req.topology(), settings=req.settings(),
    ))


def _route_rates(req: Any) -> None:
    try:
        req.send(200, save_idle_host_rates(req.data_dir, req.body()))
    except NumberError as exc:
        req.send(400, exc.refusal())


ROUTES = [
    ("GET",  "/api/v63/finops/radar", _route_radar, None),
    ("POST", "/api/v63/finops/rates", _route_rates, None),
]
