"""Search All: one search over devices, endpoints, tickets, runbooks, flows, alerts, customers and cards."""
from __future__ import annotations

import time
from pathlib import Path
from typing import Any

from lannoc_msp_fleet_data import (
    _safe_list_agents,
    _safe_list_customers,
    _safe_list_tickets,
    _safe_list_wiki,
    _safe_list_mdm,
    _safe_list_flows,
    _safe_list_alerts,
)


SETTINGS_SEARCH_CATALOG: list[dict[str, str]] = [
    {"id": "v59-dnsbl-audit-card", "cat": "audit", "action": "open_audit_card", "title": "DNSBL, Custom Domain Audit & MXToolbox Results", "keywords": "dnsbl mxtoolbox blacklist spf dmarc mx mailhost audit"},
]


def omni_search(
    data_dir: Path,
    topology: dict[str, Any] | None,
    query: str,
    limit_per_group: int = 8,
) -> dict[str, Any]:
    """Search simultaneously across devices, RMM agents, MDM, tickets, wiki, flows, alerts, customers, and settings."""
    q_raw = (query or "").strip()
    q = q_raw.lower()
    tokens = [tok for tok in q.split() if tok]

    def _matches(*fields: Any) -> bool:
        if not tokens:
            return True
        hay = " ".join(str(f or "") for f in fields).lower()
        return all(tok in hay for tok in tokens)

    groups: dict[str, list[dict[str, Any]]] = {
        "devices": [],
        "rmm_agents": [],
        "mdm_devices": [],
        "tickets": [],
        "wiki": [],
        "flows": [],
        "alerts": [],
        "customers": [],
        "settings": [],
    }

    # 1. Topology Devices
    nodes = (topology or {}).get("nodes") if isinstance(topology, dict) else []
    if isinstance(nodes, list):
        for n in nodes:
            if not isinstance(n, dict):
                continue
            ips = n.get("ips") if isinstance(n.get("ips"), list) else []
            ip_str = str(n.get("ip") or (ips[0] if ips else ""))
            if _matches(n.get("id"), n.get("label"), n.get("hostname"), ip_str, " ".join(str(x) for x in ips),
                        n.get("mac"), n.get("vendor"), n.get("type"), n.get("vlan"), n.get("zone"), n.get("notes")):
                groups["devices"].append({
                    "id": str(n.get("id") or ""),
                    "title": str(n.get("label") or n.get("hostname") or ip_str or n.get("id") or "Device"),
                    "subtitle": " · ".join(x for x in [ip_str, str(n.get("vendor") or ""), str(n.get("type") or "")] if x),
                    "status": "online" if n.get("online", True) else "offline",
                    "action": "focus_device",
                })
                if len(groups["devices"]) >= limit_per_group:
                    break

    # 2. RMM Endpoints
    _now_ts = time.time()
    for ag in _safe_list_agents(data_dir):
        if _matches(ag.get("agent_id"), ag.get("id"), ag.get("hostname"), ag.get("ip"), ag.get("os"), ag.get("site"),
                    ag.get("customer_id"), ag.get("device_role"), ag.get("serial"), ag.get("version"),
                    " ".join(ag.get("tags") or [])):
            _ls = ag.get("last_seen") or ag.get("last_seen_ts") or 0
            _is_on = bool(ag.get("online")) or (isinstance(_ls, (int, float)) and _ls > 0 and (_now_ts - float(_ls)) < 180)
            groups["rmm_agents"].append({
                "id": str(ag.get("agent_id") or ag.get("id") or ""),
                "title": str(ag.get("hostname") or ag.get("agent_id") or ag.get("id") or "Agent"),
                "subtitle": " · ".join(x for x in [str(ag.get("ip") or ""), str(ag.get("os") or ""), str(ag.get("site") or "")] if x),
                "status": "online" if _is_on else "offline",
                "action": "open_rmm_agent",
            })
            if len(groups["rmm_agents"]) >= limit_per_group:
                break

    # 3. MDM Devices (Intune / Workspace ONE)
    for m in _safe_list_mdm(data_dir):
        if _matches(m.get("id"), m.get("name"), m.get("serial"), m.get("os"), m.get("user"), m.get("source"), m.get("compliance")):
            groups["mdm_devices"].append({
                "id": str(m.get("id") or m.get("serial") or ""),
                "title": str(m.get("name") or m.get("serial") or "MDM Device"),
                "subtitle": " · ".join(x for x in [str(m.get("source") or "MDM"), str(m.get("os") or ""), str(m.get("compliance") or "")] if x),
                "status": str(m.get("compliance") or "unknown").lower(),
                "action": "open_rmm",
            })
            if len(groups["mdm_devices"]) >= limit_per_group:
                break

    # 4. Tickets & Change-Requests
    for tk in _safe_list_tickets(data_dir):
        if _matches(tk.get("id"), tk.get("title"), tk.get("subject"), tk.get("description"),
                    tk.get("device"), tk.get("customer"), tk.get("status"), tk.get("priority")):
            groups["tickets"].append({
                "id": str(tk.get("id") or ""),
                "title": str(tk.get("title") or tk.get("subject") or "Ticket"),
                "subtitle": " · ".join(x for x in [str(tk.get("status") or "open"), str(tk.get("priority") or ""), str(tk.get("device") or tk.get("customer") or "")] if x),
                "status": str(tk.get("status") or "open").lower(),
                "action": "open_tickets",
            })
            if len(groups["tickets"]) >= limit_per_group:
                break

    # 5. Runbook Wiki
    for wk in _safe_list_wiki(data_dir):
        if _matches(wk.get("id"), wk.get("title"), wk.get("category"), wk.get("content"), wk.get("scope"),
                    " ".join(wk.get("tags") or [])):
            groups["wiki"].append({
                "id": str(wk.get("id") or ""),
                "title": str(wk.get("title") or "Runbook"),
                "subtitle": " · ".join(x for x in [str(wk.get("category") or "SOP"), str(wk.get("scope") or "")] if x),
                "status": "wiki",
                "action": "open_wiki",
            })
            if len(groups["wiki"]) >= limit_per_group:
                break

    # 6. Automation Flows
    for fl in _safe_list_flows(data_dir):
        if _matches(fl.get("id"), fl.get("name"), fl.get("description"), fl.get("trigger")):
            groups["flows"].append({
                "id": str(fl.get("id") or ""),
                "title": str(fl.get("name") or "Flow"),
                "subtitle": str(fl.get("description") or ("Enabled" if fl.get("enabled", True) else "Disabled")),
                "status": "online" if fl.get("enabled", True) else "offline",
                "action": "open_flows",
            })
            if len(groups["flows"]) >= limit_per_group:
                break

    # 7. Alerts
    for al in _safe_list_alerts(data_dir)[:100]:
        if _matches(al.get("title"), al.get("message"), al.get("device"), al.get("severity"), al.get("category")):
            groups["alerts"].append({
                "id": str(al.get("id") or ""),
                "title": str(al.get("title") or al.get("message") or "Alert")[:100],
                "subtitle": " · ".join(x for x in [str(al.get("severity") or "info"), str(al.get("device") or ""), str(al.get("ts") or al.get("timestamp") or "")] if x),
                "status": str(al.get("severity") or "info").lower(),
                "action": "open_audit",
            })
            if len(groups["alerts"]) >= limit_per_group:
                break

    # 8. Customers / Sites
    for cu in _safe_list_customers(data_dir):
        if _matches(cu.get("id"), cu.get("name"), cu.get("site"), cu.get("contact"), cu.get("notes")):
            groups["customers"].append({
                "id": str(cu.get("id") or ""),
                "title": str(cu.get("name") or cu.get("id") or "Customer"),
                "subtitle": str(cu.get("site") or cu.get("contact") or "MSP Tenant"),
                "status": "tenant",
                "action": "open_customer",
            })
            if len(groups["customers"]) >= limit_per_group:
                break

    # 9. Settings & Audit Feature Cards
    for sc in SETTINGS_SEARCH_CATALOG:
        if _matches(sc["title"], sc["keywords"], sc["cat"], sc["id"]):
            act = sc.get("action") or "open_settings_card"
            groups["settings"].append({
                "id": sc["id"],
                "title": sc["title"],
                "subtitle": "Audit Tab" if act == "open_audit_card" else f"Settings → {sc['cat'].upper()}",
                "cat": sc["cat"],
                "status": "audit" if act == "open_audit_card" else "settings",
                "action": act,
            })
            if len(groups["settings"]) >= limit_per_group:
                break

    total = sum(len(v) for v in groups.values())
    return {
        "ok": True,
        "query": q_raw,
        "total": total,
        "groups": groups,
    }


def _route_search(req: Any) -> None:
    lim = int(req.query("limit", "8") or 8)
    req.send(200, omni_search(req.data_dir, req.topology(), req.query("q"), limit_per_group=max(1, min(25, lim))))


ROUTES = [
    ("GET", "/api/v61/omni-search", _route_search, None),
]
