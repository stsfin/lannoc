"""Customer contracts (SLA target, renewal date) and the wider MSP summary: renewals, open tickets and the patch level."""
from __future__ import annotations

import threading
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any

from lannoc_common import NumberError, active_map_file, node_ips, now_iso, number_between, read_json, write_json
from lannoc_msp_fleet_data import customer_scope, fleet_agents, fleet_customers, fleet_tickets, is_open, node_kind

_LOCK = threading.Lock()
_SOON_DAYS = 60
_OFTEN_OFF = {"pc", "laptop", "desktop", "workstation", "phone", "tablet"}  # switched off at night: that is no outage


def _contracts_path(data_dir: Path) -> Path:
    return data_dir / "msp_contracts.json"


def _contracts(data_dir: Path, scope: list[str] | None = None) -> dict[str, dict[str, Any]]:
    store = read_json(_contracts_path(data_dir), {})
    rows = store.get("contracts") if isinstance(store, dict) else None
    return {c: r for c, r in rows.items() if isinstance(r, dict) and (scope is None or c in scope)} if isinstance(rows, dict) else {}


def _day(value: Any) -> date | None:
    try:
        return date.fromisoformat(str(value or "").strip()[:10])
    except ValueError:
        return None


def save_msp_customer_contract(data_dir: Path, payload: dict[str, Any]) -> dict[str, Any]:
    cid, renewal = str(payload.get("customer_id") or "").strip(), str(payload.get("renewal_date") or "").strip()
    if not any(str(c.get("id") or "") == cid for c in fleet_customers(data_dir)):
        return {"ok": False, "error_key": "v63ErrCustomer", "error": "Pick a customer."}
    if renewal and _day(renewal) is None:
        return {"ok": False, "error_key": "v63ErrDate", "error": "Write the date as 2026-12-31."}
    try:
        sla = round(number_between("sla_target_pct", payload.get("sla_target_pct", 99.9), 90, 100), 3)
    except NumberError as exc:
        return exc.refusal()
    rec = {"customer_id": cid, "sla_target_pct": sla, "renewal_date": _day(renewal).isoformat() if renewal else "", "updated_at": now_iso()}
    with _LOCK:
        write_json(_contracts_path(data_dir), {"contracts": {**_contracts(data_dir), cid: rec}})
    return {"ok": True, "contract": rec}


def _customer_measured_uptime(
    data_dir: Path,
    contracts: dict[str, dict[str, Any]],
    names: dict[str, str],
) -> list[dict[str, Any]]:
    """The average uptime of each contracted customer's servers, network gear and other devices that are meant to stay on, over
    30 days, next to its SLA target. A device's customer is the one set on the map, otherwise that of the endpoint with its address."""
    if not contracts:
        return []
    from lannoc_device_uptime import get_incidents_and_uptime

    up_data = get_incidents_and_uptime(data_dir, days=30)
    up_by_id = {
        str(u.get("nodeId") or ""): u.get("uptime30d")
        for u in (up_data.get("uptime") or [])
        if isinstance(u, dict) and u.get("uptime30d") is not None
    }
    topo = read_json(active_map_file(data_dir), {})
    nodes = topo.get("nodes") if isinstance(topo, dict) and isinstance(topo.get("nodes"), list) else []

    ip_to_cid: dict[str, str] = {}
    for a in fleet_agents(data_dir):  # of every customer: two sites may use the same address, and then it tells nothing
        ip = str(a.get("ip") or "").strip()
        cid = str(a.get("customer_id") or "").strip()
        if ip:
            ip_to_cid[ip] = cid if ip_to_cid.get(ip, cid) == cid else ""

    by_cid: dict[str, list[float]] = {cid: [] for cid in contracts}
    for n in nodes:
        if not isinstance(n, dict) or not n.get("id") or node_kind(n) in _OFTEN_OFF:
            continue
        nid = str(n["id"])
        val = up_by_id.get(nid)
        if val is None:
            continue
        cid = str(n.get("customerId") or "").strip()
        if not cid and n.get("customer"):
            cname = str(n.get("customer")).strip().lower()
            cid = next((k for k, v in names.items() if v.strip().lower() == cname), "")
        if not cid:
            cid = next((ip_to_cid[ip] for ip in node_ips(n) if ip_to_cid.get(ip)), "")
        if cid in by_cid:
            by_cid[cid].append(float(val))

    out: list[dict[str, Any]] = []
    for cid, c in contracts.items():
        samples = by_cid.get(cid) or []
        measured = round(sum(samples) / len(samples), 2) if samples else None
        target = float(c.get("sla_target_pct") or 99.9)
        out.append({
            "customer_id": cid,
            "customer_name": names.get(cid) or cid,
            "sla_target_pct": target,
            "measured_uptime_pct": measured,
            "measured_devices": len(samples),
            "sla_met": None if measured is None else measured >= target,
        })
    out.sort(key=lambda r: (r["sla_met"] is not False, r["measured_uptime_pct"] is None, r["customer_name"].lower()))
    return out


def get_msp_expanded_summary(data_dir: Path, scope: list[str] | None = None) -> dict[str, Any]:
    """current_compliance_pct: endpoints without a waiting update, of those that have reported their updates. None: none has."""
    names = {str(c.get("id") or ""): str(c.get("name") or "") for c in fleet_customers(data_dir, scope)}
    contracts = {cid: c for cid, c in _contracts(data_dir, scope).items() if cid in names}  # not those of customers that were removed
    today = datetime.now(timezone.utc).date()
    renewals = sorted(({"customer_id": cid, "customer_name": names[cid], "renewal_date": day.isoformat(), "days_left": (day - today).days}
                       for cid, c in contracts.items() if (day := _day(c.get("renewal_date")))), key=lambda r: r["days_left"])
    agents = fleet_agents(data_dir, scope)
    known = [a for a in agents if a["updates_known"]]
    waiting = [t for t in fleet_tickets(data_dir, scope) if is_open(t)]
    sla_status = _customer_measured_uptime(data_dir, contracts, names)
    return {
        "ok": True,
        "contracts": contracts,
        "sla_status": sla_status,
        "sla_breaches": [s for s in sla_status if s["sla_met"] is False],
        "renewals_soon": [r for r in renewals if 0 <= r["days_left"] <= _SOON_DAYS],
        "renewals_overdue": [r for r in renewals if r["days_left"] < 0],
        "open_ticket_count": len(waiting),
        "open_tickets_queue": waiting[:12],
        "current_compliance_pct": round(sum(1 for a in known if not a["pending_updates"]) / len(known) * 100, 1) if known else None,
        "endpoints_known": len(known),
        "endpoints_total": len(agents),
    }


def _route_expanded(req: Any) -> None:
    req.send(200, get_msp_expanded_summary(req.data_dir, customer_scope(req)))


def _route_contract(req: Any) -> None:
    body, scope = req.body(), customer_scope(req)
    if scope is not None and str(body.get("customer_id") or "").strip() not in scope:
        req.send(403, {"ok": False, "error_key": "v63ErrScope", "error": "Your role is limited to some customers. It can only change what belongs to them."})
        return
    req.send_result(save_msp_customer_contract(req.data_dir, body))


ROUTES = [
    ("GET",  "/api/v63/msp/expanded", _route_expanded, None),
    ("POST", "/api/v63/msp/contract", _route_contract, None),
]
