"""MSP dashboard: numbers over all endpoints, and a card per customer."""
from __future__ import annotations

import datetime
import time
from pathlib import Path
from typing import Any

from lannoc_common import now_iso
from lannoc_home_view import get_home_view_config
from lannoc_msp_fleet_data import (
    _safe_list_agents,
    _safe_list_alerts,
    _safe_list_customers,
    _safe_list_mdm,
    _safe_list_tickets,
    _safe_list_warranties,
)


def _is_stale_7d(agent: dict[str, Any], now_ts: float) -> bool:
    ls = agent.get("last_seen_ts") or agent.get("last_seen_epoch")
    if isinstance(ls, (int, float)) and ls > 0:
        return (now_ts - float(ls)) > 7 * 86400
    iso = str(agent.get("last_seen") or "")
    if iso:
        try:
            dt = datetime.datetime.fromisoformat(iso.replace("Z", "+00:00"))
            return (now_ts - dt.timestamp()) > 7 * 86400
        except Exception:
            pass
    return False


def get_msp_dashboard_summary(data_dir: Path, topology: dict[str, Any] | None = None) -> dict[str, Any]:
    """Compute fleet-wide MSP Command Dashboard KPIs and per-customer health cards."""
    now_ts = time.time()
    agents = _safe_list_agents(data_dir)
    customers = _safe_list_customers(data_dir)
    tickets = _safe_list_tickets(data_dir)
    warranties = _safe_list_warranties(data_dir)
    alerts = _safe_list_alerts(data_dir)
    mdm_devices = _safe_list_mdm(data_dir)
    nodes = (topology or {}).get("nodes") if isinstance(topology, dict) else []
    if not isinstance(nodes, list):
        nodes = []

    total_agents = len(agents)
    online_agents = 0
    offline_agents = 0
    stale_agents = 0
    agents_needing_updates = 0
    critical_patches_total = 0
    av_ok = 0
    enc_ok = 0

    cust_map: dict[str, dict[str, Any]] = {}
    for c in customers:
        cid = str(c.get("id") or c.get("name") or "default")
        cust_map[cid] = {
            "customer_id": cid,
            "name": str(c.get("name") or cid),
            "site": str(c.get("site") or ""),
            "agents": 0,
            "online": 0,
            "needing_updates": 0,
            "unencrypted": 0,
            "open_tickets": 0,
        }

    for ag in agents:
        is_on = bool(ag.get("online"))
        if is_on:
            online_agents += 1
        else:
            offline_agents += 1
            if _is_stale_7d(ag, now_ts):
                stale_agents += 1

        tel = ag.get("telemetry") if isinstance(ag.get("telemetry"), dict) else {}
        pend = int(ag.get("pending_updates") or tel.get("pending_updates") or 0)
        crit = int(ag.get("critical_updates") or tel.get("critical_updates") or 0)
        if pend > 0 or crit > 0:
            agents_needing_updates += 1
            critical_patches_total += crit

        av_status = str(ag.get("av_status") or tel.get("av_status") or "").lower()
        if av_status in ("ok", "active", "protected", "enabled", "healthy") or ag.get("av_enabled") is True:
            av_ok += 1

        enc = ag.get("bitlocker_enabled") or ag.get("filevault_enabled") or tel.get("disk_encrypted")
        if enc is True or str(enc).lower() in ("on", "enabled", "encrypted", "active"):
            enc_ok += 1

        cid = str(ag.get("customer_id") or ag.get("site") or "default")
        if cid not in cust_map:
            cust_map[cid] = {
                "customer_id": cid,
                "name": "Default / Internal" if cid == "default" else cid,
                "site": str(ag.get("site") or ""),
                "agents": 0,
                "online": 0,
                "needing_updates": 0,
                "unencrypted": 0,
                "open_tickets": 0,
            }
        cm = cust_map[cid]
        cm["agents"] += 1
        if is_on:
            cm["online"] += 1
        if pend > 0 or crit > 0:
            cm["needing_updates"] += 1
        if not (enc is True or str(enc).lower() in ("on", "enabled", "encrypted", "active")):
            cm["unencrypted"] += 1

    open_tickets = 0
    sla_breaches = 0
    for tk in tickets:
        st = str(tk.get("status") or "open").lower()
        if st not in ("closed", "resolved", "completed", "done"):
            open_tickets += 1
            if tk.get("sla_breached") or str(tk.get("priority") or "").lower() == "critical":
                sla_breaches += 1
            cid = str(tk.get("customer_id") or tk.get("customer") or "default")
            if cid in cust_map:
                cust_map[cid]["open_tickets"] += 1

    expiring_warranties_90d = 0
    today = datetime.date.today()
    for w in warranties:
        exp = str(w.get("expires_at") or w.get("warranty_end") or "")[:10]
        if len(exp) == 10:
            try:
                d = datetime.date.fromisoformat(exp)
                if (d - today).days <= 90:
                    expiring_warranties_90d += 1
            except Exception:
                pass

    active_critical_alerts = sum(
        1 for a in alerts
        if str(a.get("severity") or "").lower() in ("critical", "error", "high") and not a.get("acked")
    )

    patch_compliance_pct = round(((total_agents - agents_needing_updates) / total_agents) * 100, 1) if total_agents else 100.0
    not_updated_pct = round((agents_needing_updates / total_agents) * 100, 1) if total_agents else 0.0
    av_protected_pct = round((av_ok / total_agents) * 100, 1) if total_agents else 100.0
    encryption_compliant_pct = round((enc_ok / total_agents) * 100, 1) if total_agents else 100.0

    customer_cards: list[dict[str, Any]] = []
    for cm in cust_map.values():
        ag_n = cm["agents"]
        p_pct = round(((ag_n - cm["needing_updates"]) / ag_n) * 100, 1) if ag_n else 100.0
        on_pct = round((cm["online"] / ag_n) * 100, 1) if ag_n else 100.0
        score = max(0, min(100, round(0.5 * on_pct + 0.35 * p_pct + 0.15 * (100 if cm["open_tickets"] == 0 else max(0, 100 - cm["open_tickets"] * 15)))))
        customer_cards.append({
            **cm,
            "patch_compliance_pct": p_pct,
            "online_pct": on_pct,
            "health_score": score,
            "status": "healthy" if score >= 85 else ("warning" if score >= 60 else "critical"),
        })
    customer_cards.sort(key=lambda x: (x["health_score"], -x["agents"]))

    return {
        "ok": True,
        "generated_at": now_iso(),
        "home_view_config": get_home_view_config(data_dir),
        "fleet": {
            "total_agents": total_agents,
            "online_agents": online_agents,
            "offline_agents": offline_agents,
            "stale_agents_7d": stale_agents,
            "topology_devices": len(nodes),
            "mdm_devices": len(mdm_devices),
        },
        "patching": {
            "patch_compliance_pct": patch_compliance_pct,
            "not_updated_pct": not_updated_pct,
            "agents_needing_updates": agents_needing_updates,
            "agents_up_to_date": max(0, total_agents - agents_needing_updates),
            "critical_patches_total": critical_patches_total,
        },
        "security": {
            "av_protected_pct": av_protected_pct,
            "encryption_compliant_pct": encryption_compliant_pct,
            "active_critical_alerts": active_critical_alerts,
        },
        "operations": {
            "open_tickets": open_tickets,
            "sla_breaches": sla_breaches,
            "expiring_warranties_90d": expiring_warranties_90d,
        },
        "customers": customer_cards,
    }


def _route_dashboard(req: Any) -> None:
    req.send(200, get_msp_dashboard_summary(req.data_dir, req.topology()))


ROUTES = [
    ("GET", "/api/v61/msp-dashboard", _route_dashboard, "rmm"),
]
