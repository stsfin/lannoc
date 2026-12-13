"""LAN NOC Phase 20 (v61) Backend Features:
- 20.3 Unified Front-Page Omni-Search ("Search Everything Everywhere All at Once")
- 20.4 Configurable MSP Command Dashboard (Alternative First Page)
- 20.5 Integration-Sensitive Flow Builder Node Palette Status API
- 20.6 Multi-Tenant MSP Billing & Asset Seat Summary + CSV Export
- 20.7 Green Energy Power Scheduler (Off-Hours Shutdown + Morning WoL + kWh/Cost Savings)
- 20.8 Air-Gapped / Offline Bundle Updater & USB Audit-Pull Sync (SHA-256 Verified)
"""
from __future__ import annotations

import csv
import datetime
import hashlib
import io
import json
import os
import time
import uuid
from pathlib import Path
from typing import Any

from lanmap_common import read_json as load_json_file, write_json as save_json_file


def _now_iso() -> str:
    return datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")


def _safe_list_agents(data_dir: Path) -> list[dict[str, Any]]:
    raw = load_json_file(data_dir / "rmm_agents.json", {})
    if isinstance(raw, dict):
        if isinstance(raw.get("agents"), list):
            return [a for a in raw["agents"] if isinstance(a, dict)]
        if isinstance(raw.get("agents"), dict):
            return [v for v in raw["agents"].values() if isinstance(v, dict)]
        # Some builds store agents keyed directly by agent_id
        vals = [v for v in raw.values() if isinstance(v, dict) and (v.get("agent_id") or v.get("hostname"))]
        if vals:
            return vals
    if isinstance(raw, list):
        return [a for a in raw if isinstance(a, dict)]
    return []


def _safe_list_customers(data_dir: Path) -> list[dict[str, Any]]:
    raw = load_json_file(data_dir / "rmm_customers.json", {})
    if isinstance(raw, dict) and isinstance(raw.get("customers"), list):
        return [c for c in raw["customers"] if isinstance(c, dict)]
    if isinstance(raw, list):
        return [c for c in raw if isinstance(c, dict)]
    return []


def _safe_list_tickets(data_dir: Path) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for fname in ("tickets.json", "change_requests.json", "v60_portal_tickets.json"):
        raw = load_json_file(data_dir / fname, [])
        items = raw.get("tickets") if isinstance(raw, dict) else raw
        if isinstance(items, list):
            for it in items:
                if isinstance(it, dict):
                    out.append(it)
    return out


def _safe_list_wiki(data_dir: Path) -> list[dict[str, Any]]:
    raw = load_json_file(data_dir / "v60_runbook_wiki.json", {})
    items = raw.get("articles") if isinstance(raw, dict) else raw
    return [a for a in items if isinstance(a, dict)] if isinstance(items, list) else []


def _safe_list_mdm(data_dir: Path) -> list[dict[str, Any]]:
    raw = load_json_file(data_dir / "v60_mdm_devices.json", {})
    items = raw.get("devices") if isinstance(raw, dict) else raw
    return [d for d in items if isinstance(d, dict)] if isinstance(items, list) else []


def _safe_list_warranties(data_dir: Path) -> list[dict[str, Any]]:
    raw = load_json_file(data_dir / "v60_hardware_warranties.json", {})
    items = raw.get("warranties") if isinstance(raw, dict) else raw
    if isinstance(items, dict):
        return [v for v in items.values() if isinstance(v, dict)]
    return [w for w in items if isinstance(w, dict)] if isinstance(items, list) else []


def _safe_list_flows(data_dir: Path) -> list[dict[str, Any]]:
    raw = load_json_file(data_dir / "automation_flows.json", {})
    items = raw.get("flows") if isinstance(raw, dict) else raw
    return [f for f in items if isinstance(f, dict)] if isinstance(items, list) else []


def _safe_list_alerts(data_dir: Path) -> list[dict[str, Any]]:
    for fname in ("alerts_history.json", "alert_log.json", "events.json"):
        raw = load_json_file(data_dir / fname, [])
        items = raw.get("alerts") or raw.get("events") if isinstance(raw, dict) else raw
        if isinstance(items, list) and items:
            return [a for a in items if isinstance(a, dict)]
    return []


# ---------------------------------------------------------------------------
# 20.3 Unified Front-Page Omni-Search ("Search Everything Everywhere All at Once")
# ---------------------------------------------------------------------------

SETTINGS_SEARCH_CATALOG: list[dict[str, str]] = [
    {"id": "settings-v56-rmm-agent-card", "cat": "rmm", "title": "RMM Agent Settings & Auto-Update Policy", "keywords": "rmm agent update pin tray icon windows uninstall"},
    {"id": "settings-v60-mdm-card", "cat": "rmm", "title": "Microsoft Intune & Omnissa Workspace ONE MDM", "keywords": "intune mdm workspace one omnissa graph entra"},
    {"id": "settings-v60-stepup-card", "cat": "security", "title": "SSO / Passkeys & RMM Step-Up Policy", "keywords": "sso oidc saml yubikey passkey webauthn pin security"},
    {"id": "settings-v61-homeview-card", "cat": "appearance", "title": "Default Home View (LAN Map vs MSP Command Dashboard)", "keywords": "msp dashboard first page home view landing"},
    {"id": "settings-v61-airgap-card", "cat": "backups", "title": "Air-Gapped Offline Bundle & USB Audit-Pull Sync", "keywords": "airgap offline usb audit bundle sneakernet sync"},
    {"id": "settings-v61-green-card", "cat": "automation", "title": "Green Energy Power Scheduler (Shutdown + WoL)", "keywords": "green energy power schedule wol shutdown kwh savings"},
    {"id": "settings-smtp-relay-card", "cat": "alerts", "title": "Email Relay (SMTP / Google Workspace / M365)", "keywords": "email smtp relay google workspace m365 office365 mail"},
    {"id": "settings-checkmk-card", "cat": "integrations", "title": "Checkmk REST API v1 Integration", "keywords": "checkmk monitoring nagios host service"},
    {"id": "settings-proxmox-card", "cat": "integrations", "title": "Proxmox VE & Hypervisor Integration", "keywords": "proxmox pve vm container hypervisor"},
    {"id": "settings-unifi-card", "cat": "routers", "title": "UniFi / Omada / Aruba / MikroTik Controllers", "keywords": "unifi omada aruba mikrotik router switch wifi ap"},
    {"id": "settings-ha-card", "cat": "integrations", "title": "Home Assistant & Smart Plugs", "keywords": "home assistant zigbee matter smart plug shelly tasmota"},
    {"id": "settings-ai-card", "cat": "integrations", "title": "Local Ollama AI & Natural Language Search", "keywords": "ollama ai llm triage ask network"},
    {"id": "settings-v59-mxtoolbox-card", "cat": "security", "title": "MXToolbox API Key & DNSBL Domain Audit Settings", "keywords": "mxtoolbox api key dnsbl blacklist spf dmarc mx mailhost"},
    {"id": "v59-dnsbl-audit-card", "cat": "audit", "action": "open_audit_card", "title": "DNSBL, Custom Domain Audit & MXToolbox Results", "keywords": "dnsbl mxtoolbox blacklist spf dmarc mx mailhost audit"},
    {"id": "settings-backup-card", "cat": "backup", "title": "Backup, Export & Scheduled Reports Center", "keywords": "backup restore scheduled reports pdf csv"},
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
    for ag in _safe_list_agents(data_dir):
        if _matches(ag.get("agent_id"), ag.get("hostname"), ag.get("ip"), ag.get("os"), ag.get("site"),
                    ag.get("customer_id"), ag.get("device_role"), ag.get("serial"), ag.get("version"),
                    " ".join(ag.get("tags") or [])):
            groups["rmm_agents"].append({
                "id": str(ag.get("agent_id") or ""),
                "title": str(ag.get("hostname") or ag.get("agent_id") or "Agent"),
                "subtitle": " · ".join(x for x in [str(ag.get("ip") or ""), str(ag.get("os") or ""), str(ag.get("site") or "")] if x),
                "status": "online" if ag.get("online") else "offline",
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


# ---------------------------------------------------------------------------
# 20.4 Configurable MSP Command Dashboard (Alternative First Page)
# ---------------------------------------------------------------------------

def get_home_view_config(data_dir: Path) -> dict[str, Any]:
    cfg = load_json_file(data_dir / "home_view_config.json", {})
    if not isinstance(cfg, dict):
        cfg = {}
    default_view = str(cfg.get("default_home_view") or "map").lower()
    if default_view not in ("map", "msp"):
        default_view = "map"
    return {
        "default_home_view": default_view,
        "group_overrides": cfg.get("group_overrides") if isinstance(cfg.get("group_overrides"), dict) else {},
        "updated_at": str(cfg.get("updated_at") or ""),
    }


def save_home_view_config(data_dir: Path, payload: dict[str, Any]) -> dict[str, Any]:
    cur = get_home_view_config(data_dir)
    dv = str(payload.get("default_home_view") or cur["default_home_view"]).lower()
    if dv not in ("map", "msp"):
        dv = "map"
    overrides = payload.get("group_overrides")
    if not isinstance(overrides, dict):
        overrides = cur["group_overrides"]
    cleaned_overrides = {str(k): ("msp" if str(v).lower() == "msp" else "map") for k, v in overrides.items()}
    new_cfg = {
        "default_home_view": dv,
        "group_overrides": cleaned_overrides,
        "updated_at": _now_iso(),
    }
    save_json_file(data_dir / "home_view_config.json", new_cfg)
    return {"ok": True, **new_cfg}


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
        "generated_at": _now_iso(),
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


# ---------------------------------------------------------------------------
# 20.5 Integration-Sensitive Flow Builder Node Palette Status
# ---------------------------------------------------------------------------

def get_integrations_status(data_dir: Path, topology: dict[str, Any] | None = None) -> dict[str, Any]:
    """Return configured/enabled booleans for every Flow Builder integration block."""
    def _has_cfg(fname: str, key: str = "") -> bool:
        d = load_json_file(data_dir / fname, {})
        if not isinstance(d, dict) or not d:
            return False
        if key:
            return bool(d.get(key))
        return bool(d.get("enabled") or d.get("url") or d.get("host") or d.get("api_key") or d.get("token"))

    agents = _safe_list_agents(data_dir)
    nodes = (topology or {}).get("nodes") if isinstance(topology, dict) else []
    has_smart_plug = any(
        isinstance(n, dict) and (
            str(n.get("type") or "").lower() in ("smart_plug", "plug", "pdu", "ups")
            or bool(n.get("smart_plug") or n.get("tasmota_ip") or n.get("shelly_ip"))
        )
        for n in (nodes if isinstance(nodes, list) else [])
    ) or _has_cfg("homeassistant_config.json", "url")

    smtp_cfg = load_json_file(data_dir / "email_relay_config.json", {})
    has_email = isinstance(smtp_cfg, dict) and bool(smtp_cfg.get("host") or smtp_cfg.get("smtp_host") or smtp_cfg.get("provider"))

    psa_cfg = load_json_file(data_dir / "psa_config.json", {})
    if not isinstance(psa_cfg, dict):
        psa_cfg = {}

    integrations = {
        "core": True,
        "proxmox": _has_cfg("proxmox_config.json"),
        "smart_plugs": bool(has_smart_plug),
        "ansible": _has_cfg("ansible_config.json") or _has_cfg("semaphore_config.json"),
        "semaphore": _has_cfg("semaphore_config.json"),
        "rmm": len(agents) > 0 or _has_cfg("rmm_update_policy.json"),
        "email_relay": has_email,
        "checkmk": _has_cfg("checkmk_config.json"),
        "itglue": bool(psa_cfg.get("itglue_api_key")) or _has_cfg("itglue_config.json"),
        "netbox": bool(psa_cfg.get("netbox_url")) or _has_cfg("netbox_config.json"),
        "snipeit": bool(psa_cfg.get("snipeit_url")) or _has_cfg("snipeit_config.json"),
        "jsm": bool(psa_cfg.get("jsm_url") or psa_cfg.get("jira_url")) or _has_cfg("jsm_config.json"),
        "ai_triage": _has_cfg("ai_config.json") or _has_cfg("ollama_config.json") or bool(os.environ.get("OLLAMA_HOST")),
        "unifi": _has_cfg("unifi_config.json"),
        "homeassistant": _has_cfg("homeassistant_config.json"),
        "tickets": True,
    }
    settings_hints = {
        "proxmox": {"cat": "integrations", "label": "Settings → Integrations (Proxmox)"},
        "smart_plugs": {"cat": "integrations", "label": "Settings → Integrations (Smart Plugs / HA)"},
        "ansible": {"cat": "integrations", "label": "Settings → Integrations (Ansible / Semaphore)"},
        "semaphore": {"cat": "integrations", "label": "Settings → Integrations (Semaphore)"},
        "rmm": {"cat": "rmm", "label": "Settings → MSP & RMM"},
        "email_relay": {"cat": "alerts", "label": "Settings → Alerts & Notifications (Email Relay)"},
        "checkmk": {"cat": "integrations", "label": "Settings → Integrations (Checkmk)"},
        "itglue": {"cat": "integrations", "label": "Settings → Integrations (IT Glue)"},
        "netbox": {"cat": "integrations", "label": "Settings → Integrations (NetBox)"},
        "snipeit": {"cat": "integrations", "label": "Settings → Integrations (Snipe-IT)"},
        "jsm": {"cat": "integrations", "label": "Settings → Integrations (JSM Assets)"},
        "ai_triage": {"cat": "integrations", "label": "Settings → Integrations (Local Ollama AI)"},
    }
    return {"ok": True, "integrations": integrations, "settings_hints": settings_hints}


# ---------------------------------------------------------------------------
# 20.6 Multi-Tenant MSP Billing & Asset Seat Summary
# ---------------------------------------------------------------------------

DEFAULT_BILLING_RATES: dict[str, float] = {
    "server": 25.0,
    "workstation": 8.0,
    "network_gear": 12.0,
    "backup_seat": 10.0,
    "mdm_device": 4.0,
}


def get_msp_billing_rates(data_dir: Path) -> dict[str, Any]:
    raw = load_json_file(data_dir / "v61_billing_rates.json", {})
    if not isinstance(raw, dict):
        raw = {}
    rates = {k: float(raw.get(k, v)) for k, v in DEFAULT_BILLING_RATES.items()}
    return {
        "currency": str(raw.get("currency") or "EUR"),
        "rates": rates,
    }


def save_msp_billing_rates(data_dir: Path, payload: dict[str, Any]) -> dict[str, Any]:
    cur = get_msp_billing_rates(data_dir)
    rates = dict(cur["rates"])
    in_rates = payload.get("rates") if isinstance(payload.get("rates"), dict) else payload
    for k in DEFAULT_BILLING_RATES:
        if k in in_rates:
            try:
                rates[k] = max(0.0, round(float(in_rates[k]), 2))
            except Exception:
                pass
    currency = str(payload.get("currency") or cur["currency"]).upper()[:6]
    saved = {"currency": currency, **rates, "updated_at": _now_iso()}
    save_json_file(data_dir / "v61_billing_rates.json", saved)
    return {"ok": True, "currency": currency, "rates": rates}


def get_msp_billing_summary(data_dir: Path, topology: dict[str, Any] | None = None, month: str = "") -> dict[str, Any]:
    """Auto-count billable Servers, Workstations, Network Gear, Backup & MDM seats per Customer."""
    billing_month = (month or datetime.date.today().strftime("%Y-%m"))[:7]
    rate_cfg = get_msp_billing_rates(data_dir)
    rates = rate_cfg["rates"]
    currency = rate_cfg["currency"]

    agents = _safe_list_agents(data_dir)
    customers = _safe_list_customers(data_dir)
    mdm_devices = _safe_list_mdm(data_dir)
    nodes = (topology or {}).get("nodes") if isinstance(topology, dict) else []
    if not isinstance(nodes, list):
        nodes = []

    rows: dict[str, dict[str, Any]] = {}

    def _ensure(cid: str, name: str = "") -> dict[str, Any]:
        key = cid or "default"
        if key not in rows:
            rows[key] = {
                "customer_id": key,
                "customer_name": name or ("Default / Internal" if key == "default" else key),
                "servers": 0,
                "workstations": 0,
                "network_gear": 0,
                "backup_seats": 0,
                "mdm_devices": 0,
            }
        return rows[key]

    for c in customers:
        _ensure(str(c.get("id") or c.get("name") or "default"), str(c.get("name") or ""))

    for ag in agents:
        cid = str(ag.get("customer_id") or ag.get("site") or "default")
        r = _ensure(cid)
        role = str(ag.get("device_role") or "").lower()
        os_str = str(ag.get("os") or "").lower()
        if role == "server" or "server" in os_str or "linux" in os_str:
            r["servers"] += 1
        else:
            r["workstations"] += 1
        if ag.get("backup_enabled") or ag.get("has_backup"):
            r["backup_seats"] += 1

    net_types = {"router", "switch", "firewall", "ap", "access_point", "gateway", "modem", "core_switch"}
    for n in nodes:
        if not isinstance(n, dict):
            continue
        ntype = str(n.get("type") or "").lower()
        if ntype in net_types:
            cid = str(n.get("customer_id") or n.get("site") or "default")
            _ensure(cid)["network_gear"] += 1

    for m in mdm_devices:
        cid = str(m.get("customer_id") or m.get("tenant") or "default")
        _ensure(cid)["mdm_devices"] += 1

    summary_rows: list[dict[str, Any]] = []
    grand_total = 0.0
    total_seats = 0
    for r in rows.values():
        seats = r["servers"] + r["workstations"] + r["network_gear"] + r["backup_seats"] + r["mdm_devices"]
        amount = round(
            r["servers"] * rates["server"]
            + r["workstations"] * rates["workstation"]
            + r["network_gear"] * rates["network_gear"]
            + r["backup_seats"] * rates["backup_seat"]
            + r["mdm_devices"] * rates["mdm_device"],
            2,
        )
        grand_total = round(grand_total + amount, 2)
        total_seats += seats
        summary_rows.append({**r, "total_seats": seats, "monthly_total": amount})

    summary_rows.sort(key=lambda x: (-x["monthly_total"], x["customer_name"]))
    return {
        "ok": True,
        "month": billing_month,
        "currency": currency,
        "rates": rates,
        "total_seats": total_seats,
        "grand_total": grand_total,
        "customers": summary_rows,
    }


def export_msp_billing_csv(data_dir: Path, topology: dict[str, Any] | None = None, month: str = "") -> str:
    data = get_msp_billing_summary(data_dir, topology, month)
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["Month", "Customer ID", "Customer Name", "Servers", "Workstations", "Network Gear", "Backup Seats", "MDM Devices", "Total Seats", f"Monthly Total ({data['currency']})"])
    for r in data["customers"]:
        w.writerow([
            data["month"], r["customer_id"], r["customer_name"],
            r["servers"], r["workstations"], r["network_gear"], r["backup_seats"], r["mdm_devices"],
            r["total_seats"], f"{r['monthly_total']:.2f}",
        ])
    return buf.getvalue()


# ---------------------------------------------------------------------------
# 20.7 Green Energy Power Scheduler (Off-Hours Shutdown + Morning WoL)
# ---------------------------------------------------------------------------

def _calc_schedule_savings(sched: dict[str, Any]) -> dict[str, float]:
    targets = sched.get("targets") if isinstance(sched.get("targets"), list) else []
    n_dev = max(1, len(targets))
    watts = max(1.0, float(sched.get("watts_per_device") or 65.0))
    kwh_rate = max(0.01, float(sched.get("kwh_rate") or 0.18))
    days = sched.get("days") if isinstance(sched.get("days"), list) else ["mon", "tue", "wed", "thu", "fri"]
    days_per_week = max(1, min(7, len(days)))

    def _to_min(hhmm: str, default_min: int) -> int:
        try:
            parts = str(hhmm).split(":")
            return int(parts[0]) * 60 + int(parts[1])
        except Exception:
            return default_min

    off_m = _to_min(str(sched.get("shutdown_time") or "20:00"), 20 * 60)
    on_m = _to_min(str(sched.get("wake_time") or "07:00"), 7 * 60)
    off_hours = ((on_m - off_m) % (24 * 60)) / 60.0
    if off_hours <= 0:
        off_hours = 11.0

    monthly_kwh = round((n_dev * watts / 1000.0) * off_hours * (days_per_week * 4.33), 2)
    monthly_cost = round(monthly_kwh * kwh_rate, 2)
    annual_kwh = round(monthly_kwh * 12.0, 1)
    annual_cost = round(monthly_cost * 12.0, 2)
    annual_co2_kg = round(annual_kwh * 0.23, 1)
    return {
        "off_hours_per_day": round(off_hours, 1),
        "monthly_kwh_saved": monthly_kwh,
        "monthly_cost_saved": monthly_cost,
        "annual_kwh_saved": annual_kwh,
        "annual_cost_saved": annual_cost,
        "annual_co2_kg_saved": annual_co2_kg,
    }


def list_green_energy_schedules(data_dir: Path) -> dict[str, Any]:
    raw = load_json_file(data_dir / "v61_green_energy.json", {})
    items = raw.get("schedules") if isinstance(raw, dict) else []
    if not isinstance(items, list):
        items = []
    enriched = []
    tot_mkwh = 0.0
    tot_mcost = 0.0
    tot_co2 = 0.0
    currency = "EUR"
    for s in items:
        if not isinstance(s, dict):
            continue
        est = _calc_schedule_savings(s)
        if s.get("enabled", True):
            tot_mkwh += est["monthly_kwh_saved"]
            tot_mcost += est["monthly_cost_saved"]
            tot_co2 += est["annual_co2_kg_saved"]
        currency = str(s.get("currency") or currency)
        enriched.append({**s, "savings": est})
    return {
        "ok": True,
        "schedules": enriched,
        "totals": {
            "currency": currency,
            "monthly_kwh_saved": round(tot_mkwh, 2),
            "monthly_cost_saved": round(tot_mcost, 2),
            "annual_cost_saved": round(tot_mcost * 12.0, 2),
            "annual_co2_kg_saved": round(tot_co2, 1),
        },
    }


def save_green_energy_schedule(data_dir: Path, payload: dict[str, Any]) -> dict[str, Any]:
    cur = load_json_file(data_dir / "v61_green_energy.json", {"schedules": []})
    schedules = cur.get("schedules") if isinstance(cur, dict) and isinstance(cur.get("schedules"), list) else []
    sid = str(payload.get("id") or "").strip() or f"grn_{uuid.uuid4().hex[:10]}"
    targets = payload.get("targets")
    if isinstance(targets, str):
        targets = [x.strip() for x in targets.split(",") if x.strip()]
    if not isinstance(targets, list):
        targets = []
    days = payload.get("days")
    if not isinstance(days, list) or not days:
        days = ["mon", "tue", "wed", "thu", "fri"]
    rec = {
        "id": sid,
        "name": str(payload.get("name") or "Off-Hours Power Saver").strip()[:100],
        "targets": [str(t) for t in targets[:200]],
        "shutdown_time": str(payload.get("shutdown_time") or "20:00")[:5],
        "wake_time": str(payload.get("wake_time") or "07:00")[:5],
        "days": [str(d).lower()[:3] for d in days[:7]],
        "watts_per_device": max(1.0, float(payload.get("watts_per_device") or 65.0)),
        "kwh_rate": max(0.01, float(payload.get("kwh_rate") or 0.18)),
        "currency": str(payload.get("currency") or "EUR").upper()[:6],
        "enabled": bool(payload.get("enabled", True)),
        "updated_at": _now_iso(),
    }
    schedules = [s for s in schedules if isinstance(s, dict) and s.get("id") != sid]
    schedules.append(rec)
    save_json_file(data_dir / "v61_green_energy.json", {"schedules": schedules})
    return {"ok": True, "schedule": {**rec, "savings": _calc_schedule_savings(rec)}}


def delete_green_energy_schedule(data_dir: Path, schedule_id: str) -> dict[str, Any]:
    cur = load_json_file(data_dir / "v61_green_energy.json", {"schedules": []})
    schedules = cur.get("schedules") if isinstance(cur, dict) and isinstance(cur.get("schedules"), list) else []
    before = len(schedules)
    schedules = [s for s in schedules if isinstance(s, dict) and s.get("id") != schedule_id]
    save_json_file(data_dir / "v61_green_energy.json", {"schedules": schedules})
    return {"ok": True, "deleted": len(schedules) < before}


def run_green_energy_schedule(data_dir: Path, schedule_id: str, action: str = "wake", dry_run: bool = True) -> dict[str, Any]:
    cur = list_green_energy_schedules(data_dir)
    sched = next((s for s in cur["schedules"] if s.get("id") == schedule_id), None)
    if not sched:
        return {"ok": False, "error": "Schedule not found"}
    act = "shutdown" if str(action).lower() == "shutdown" else "wake"
    targets = sched.get("targets") or []
    results = [
        {"target": t, "action": act, "status": "simulated" if dry_run else "queued"}
        for t in targets
    ]
    return {
        "ok": True,
        "schedule_id": schedule_id,
        "action": act,
        "dry_run": bool(dry_run),
        "target_count": len(results),
        "results": results,
        "executed_at": _now_iso(),
    }


# ---------------------------------------------------------------------------
# 20.8 Air-Gapped / Offline Bundle Updater & USB Audit-Pull Sync
# ---------------------------------------------------------------------------

def _canonical_sha256(obj: Any) -> str:
    raw = json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def export_airgap_audit_bundle(
    data_dir: Path,
    topology: dict[str, Any] | None = None,
    site_tag: str = "airgap-site",
    app_version: str = "5.7.0",
) -> dict[str, Any]:
    """Build a SHA-256 verifiable USB Audit-Pull bundle (audit log, compliance, topology, tickets)."""
    audit_lines: list[dict[str, Any]] = []
    audit_path = data_dir / "rmm_audit.jsonl"
    if audit_path.exists():
        try:
            lines = audit_path.read_text(encoding="utf-8", errors="replace").splitlines()[-500:]
            for ln in lines:
                ln = ln.strip()
                if not ln:
                    continue
                try:
                    audit_lines.append(json.loads(ln))
                except Exception:
                    audit_lines.append({"raw": ln})
        except Exception:
            pass

    msp = get_msp_dashboard_summary(data_dir, topology)
    nodes = (topology or {}).get("nodes") if isinstance(topology, dict) else []
    slim_nodes = [
        {
            "id": n.get("id"),
            "label": n.get("label"),
            "ip": n.get("ip"),
            "mac": n.get("mac"),
            "type": n.get("type"),
            "vendor": n.get("vendor"),
            "online": n.get("online", True),
        }
        for n in (nodes if isinstance(nodes, list) else [])[:500]
        if isinstance(n, dict)
    ]

    payload = {
        "site_tag": str(site_tag or "airgap-site").strip()[:64],
        "exported_at": _now_iso(),
        "app_version": app_version,
        "fleet_summary": msp["fleet"],
        "patching_summary": msp["patching"],
        "security_summary": msp["security"],
        "operations_summary": msp["operations"],
        "topology_nodes": slim_nodes,
        "audit_log_entries": audit_lines,
        "open_tickets": _safe_list_tickets(data_dir)[:200],
    }
    digest = _canonical_sha256(payload)
    return {
        "ok": True,
        "format": "lannoc-airgap-audit-v1",
        "sha256": digest,
        "payload": payload,
    }


def import_airgap_audit_bundle(data_dir: Path, bundle: dict[str, Any]) -> dict[str, Any]:
    """Verify SHA-256 manifest of an imported USB Audit-Pull bundle and store it as a remote site."""
    if not isinstance(bundle, dict) or bundle.get("format") != "lannoc-airgap-audit-v1":
        return {"ok": False, "error": "Invalid bundle format (expected lannoc-airgap-audit-v1)"}
    payload = bundle.get("payload")
    expected_sha = str(bundle.get("sha256") or "").strip().lower()
    if not isinstance(payload, dict) or len(expected_sha) != 64:
        return {"ok": False, "error": "Missing payload or SHA-256 manifest"}
    actual_sha = _canonical_sha256(payload)
    if actual_sha != expected_sha:
        return {"ok": False, "error": "SHA-256 integrity check failed — bundle may be corrupted or tampered"}

    site_tag = str(payload.get("site_tag") or "airgap-site").strip()[:64]
    safe_slug = "".join(ch if ch.isalnum() or ch in "-_" else "_" for ch in site_tag.lower()).strip("_") or "airgap_site"
    sites_dir = data_dir / "airgap_sites"
    sites_dir.mkdir(parents=True, exist_ok=True)
    record = {
        "site_id": safe_slug,
        "site_tag": site_tag,
        "imported_at": _now_iso(),
        "exported_at": str(payload.get("exported_at") or ""),
        "app_version": str(payload.get("app_version") or ""),
        "sha256": actual_sha,
        "verified": True,
        "fleet_summary": payload.get("fleet_summary") or {},
        "patching_summary": payload.get("patching_summary") or {},
        "security_summary": payload.get("security_summary") or {},
        "operations_summary": payload.get("operations_summary") or {},
        "node_count": len(payload.get("topology_nodes") or []),
        "audit_entry_count": len(payload.get("audit_log_entries") or []),
        "ticket_count": len(payload.get("open_tickets") or []),
    }
    save_json_file(sites_dir / f"{safe_slug}.json", {"meta": record, "payload": payload})
    return {"ok": True, "site": record}


def list_imported_airgap_sites(data_dir: Path) -> dict[str, Any]:
    sites_dir = data_dir / "airgap_sites"
    sites: list[dict[str, Any]] = []
    if sites_dir.exists():
        for p in sorted(sites_dir.glob("*.json")):
            d = load_json_file(p, {})
            if isinstance(d, dict) and isinstance(d.get("meta"), dict):
                sites.append(d["meta"])
    sites.sort(key=lambda x: str(x.get("imported_at") or ""), reverse=True)
    return {"ok": True, "sites": sites, "count": len(sites)}
