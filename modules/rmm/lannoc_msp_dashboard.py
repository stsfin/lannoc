"""MSP dashboard: numbers over all endpoints, and a card per customer.

A percentage covers the endpoints that have reported the value, and is None when none has.
"""
from __future__ import annotations

import datetime
import time
from pathlib import Path
from typing import Any

from lannoc_common import now_iso
from lannoc_home_view import get_home_view_config
from lannoc_msp_fleet_data import (customer_scope, fleet_agents, fleet_customers, fleet_mdm_devices, fleet_tickets, fleet_warranties, incidents,
                                   is_open, map_nodes)

STALE_SEC = 7 * 86400


def _pct(values: list[bool]) -> float | None:
    return round(100.0 * sum(values) / len(values), 1) if values else None


def _expires_soon(warranty: dict[str, Any], today: datetime.date) -> bool:
    try:
        return 0 <= (datetime.date.fromisoformat(str(warranty.get("warranty_end") or "")[:10]) - today).days <= 90
    except ValueError:
        return False


def _customer_card(cid: str, name: str, agents: list[dict[str, Any]], open_tickets: int) -> dict[str, Any]:
    patched = _pct([a["pending_updates"] == 0 for a in agents if a["updates_known"]])
    online = _pct([a["online"] for a in agents])
    score = None
    if online is not None:
        parts = [(0.5, online), (0.15, max(0, 100 - open_tickets * 15))] + ([(0.35, patched)] if patched is not None else [])
        score = round(sum(weight * v for weight, v in parts) / sum(weight for weight, _ in parts))
    return {
        "customer_id": cid,
        "name": name,
        "agents": len(agents),
        "online": sum(1 for a in agents if a["online"]),
        "needing_updates": sum(1 for a in agents if a["pending_updates"] > 0),
        "unencrypted": sum(1 for a in agents if a["bitlocker_active"] is False),
        "open_tickets": open_tickets,
        "patch_compliance_pct": patched,
        "online_pct": online,
        "health_score": score,
        "status": "unknown" if score is None else "healthy" if score >= 85 else "warning" if score >= 60 else "critical",
    }


def get_msp_dashboard_summary(data_dir: Path, topology: dict[str, Any] | None = None, scope: list[str] | None = None) -> dict[str, Any]:
    now = time.time()
    agents = fleet_agents(data_dir, scope)
    tickets = [t for t in fleet_tickets(data_dir, scope) if is_open(t)]
    customers = {str(c.get("id") or ""): str(c.get("name") or c.get("id") or "") for c in fleet_customers(data_dir, scope)}

    by_customer: dict[str, list[dict[str, Any]]] = {cid: [] for cid in customers}
    for a in agents:
        # "": no customer, or one that was deleted
        cid = str(a.get("customer_id") or "")
        by_customer.setdefault(cid if cid in customers else "", []).append(a)
    cards = [_customer_card(cid or "default", customers.get(cid, ""), rows, sum(1 for t in tickets if cid and str(t.get("customer_id") or "") == cid))
             for cid, rows in by_customer.items()]
    cards.sort(key=lambda c: (c["health_score"] is None, c["health_score"] or 0, -c["agents"]))

    patched = _pct([a["pending_updates"] == 0 for a in agents if a["updates_known"]])
    online = sum(1 for a in agents if a["online"])
    today = datetime.date.today()
    return {
        "ok": True,
        "generated_at": now_iso(),
        "home_view_config": get_home_view_config(data_dir),
        "fleet": {
            "total_agents": len(agents),
            "online_agents": online,
            "offline_agents": len(agents) - online,
            "stale_agents_7d": sum(1 for a in agents if now - float(a.get("last_seen_ts") or 0) > STALE_SEC),
            "topology_devices": len(map_nodes(topology)),
            "mdm_devices": len(fleet_mdm_devices(data_dir, scope)),
        },
        "patching": {
            "patch_compliance_pct": patched,
            "not_updated_pct": None if patched is None else round(100.0 - patched, 1),
            "agents_needing_updates": sum(1 for a in agents if a["pending_updates"] > 0),
            "agents_up_to_date": sum(1 for a in agents if a["updates_known"] and a["pending_updates"] == 0),
        },
        "security": {
            "av_protected_pct": _pct([bool(a["av_active"]) for a in agents if a["av_active"] is not None]),
            "encryption_compliant_pct": _pct([bool(a["bitlocker_active"]) for a in agents if a["bitlocker_active"] is not None]),
            "active_critical_alerts": sum(1 for i in incidents(data_dir) if i.get("severity") == "critical" and i.get("status") != "resolved"),
        },
        "operations": {
            "open_tickets": len(tickets),
            "sla_breaches": sum(1 for t in tickets if t.get("sla_breached") or str(t.get("priority") or "").lower() == "critical"),
            "expiring_warranties_90d": sum(1 for x in fleet_warranties(data_dir, scope) if _expires_soon(x, today)),
        },
        "customers": cards,
    }


def _route_dashboard(req: Any) -> None:
    req.send(200, get_msp_dashboard_summary(req.data_dir, req.topology(), customer_scope(req)))


ROUTES = [
    ("GET", "/api/v61/msp-dashboard", _route_dashboard, "rmm"),
]
