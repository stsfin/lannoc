#!/usr/bin/env python3
"""LAN NOC Phase 17 Backend Features (v5.4+):
- 17.1 Built-In Ticketing Lite & Two-Way PSA Webhooks (Zammad/Jira/Freshdesk/HaloPSA/ServiceNow)
- 17.2 Network Switch/Router Config Backup & Drift Detection
- 17.3 Per-Customer Public / Password-Protected Status Pages
- 17.4 Local AI Root-Cause Correlator (Ollama / Local NPU + Zero-Dep Deterministic Fallback)
- 17.6 Active-Passive High Availability (HA) Failover Config & Health Probe
- 17.7 Global Top-Bar Feature Visibility Config (Map & Settings locked ON)
- 17.8 Unified Scheduled Reports Center (6 MSP/RMM Reports + HTML/CSV/Print-PDF)
"""
from __future__ import annotations

import csv
import difflib
import hashlib
import hmac
import html as _html
import io
import json
import os
import re
import secrets
import threading
import time
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

_STATE_LOCK = threading.RLock()

_TICKET_STATUSES = ("open", "in_progress", "pending", "resolved", "closed")
_TICKET_PRIORITIES = ("low", "medium", "high", "critical")
_PSA_PROVIDERS = ("none", "zammad", "jira", "freshdesk", "halopsa", "servicenow", "generic")
_SLA_HOURS = {"critical": 4, "high": 8, "medium": 24, "low": 72}
_TOGGLEABLE_TABS = ("table", "rack", "ipam", "zigbee", "services", "campus", "stats", "audit", "rmm", "tools")
_REPORT_TYPES = (
    "patch_summary",
    "disk_smart_health",
    "security_encryption",
    "software_eol",
    "customer_exec_summary",
    "rmm_audit_activity",
    "terminal_usage",
)


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _state_path(data_dir: Path | str) -> Path:
    p = Path(data_dir)
    p.mkdir(parents=True, exist_ok=True)
    return p / "v57_enterprise.json"


def _default_state() -> dict[str, Any]:
    return {
        "tickets": [],
        "psa_config": {
            "enabled": False,
            "provider": "none",
            "webhook_url": "",
            "api_token": "",
            "inbound_secret": secrets.token_hex(16),
            "auto_push_on_create": True,
            "auto_push_on_update": True,
        },
        "config_backups": {},  # device_id -> {"device_label", "vendor", "snapshots": [...], "baseline_id": str}
        "status_pages": {},    # slug -> {slug, customer_id, title, subtitle, enabled, password_hash, show_maintenance, show_wan, custom_notice, updated_at}
        "ha_config": {
            "enabled": False,
            "primary_url": "",
            "standby_urls": [],
            "failover_threshold": 3,
            "health_check_sec": 30,
            "last_check": None,
            "standby_status": {},
        },
        "ui_visibility": {
            # Single-user global visibility map; 'map' and 'settings' are ALWAYS forced True
            "hidden_tabs": [],
        },
        "report_schedules": [],  # [{id, name, report_types, frequency, run_hour, customer_id, channels, enabled, last_run, last_status}]
        "report_history": [],    # [{id, report_type, title, customer_id, generated_at, summary}]
    }


def _load_state(data_dir: Path | str) -> dict[str, Any]:
    p = _state_path(data_dir)
    base = _default_state()
    if not p.exists():
        return base
    try:
        raw = json.loads(p.read_text(encoding="utf-8"))
        if isinstance(raw, dict):
            for k, v in base.items():
                if k not in raw:
                    raw[k] = v
            return raw
    except Exception:
        pass
    return base


def _save_state(data_dir: Path | str, st: dict[str, Any]) -> None:
    p = _state_path(data_dir)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(st, indent=2, ensure_ascii=False), encoding="utf-8")
    tmp.replace(p)


def _hash_secret(val: str) -> str:
    salt = secrets.token_hex(8)
    dk = hashlib.pbkdf2_hmac("sha256", val.encode("utf-8"), salt.encode("utf-8"), 100_000).hex()
    return f"pbkdf2${salt}${dk}"


def _verify_secret(val: str, stored: str) -> bool:
    if not stored:
        return True
    parts = stored.split("$")
    if len(parts) != 3 or parts[0] != "pbkdf2":
        return False
    _, salt, expected = parts
    dk = hashlib.pbkdf2_hmac("sha256", val.encode("utf-8"), salt.encode("utf-8"), 100_000).hex()
    return hmac.compare_digest(dk, expected)


# ===========================================================================
# 17.1 Built-In Ticketing Lite & Two-Way PSA Webhooks
# ===========================================================================

def _push_psa_webhook(psa: dict[str, Any], event: str, ticket: dict[str, Any]) -> dict[str, Any]:
    url = str(psa.get("webhook_url") or "").strip()
    if not psa.get("enabled") or not url or not url.startswith(("http://", "https://")):
        return {"pushed": False, "reason": "disabled"}
    payload = {
        "source": "lan-noc",
        "provider": psa.get("provider") or "generic",
        "event": event,
        "ticket": ticket,
        "timestamp": _now_iso(),
    }
    headers = {"Content-Type": "application/json", "User-Agent": "LAN-NOC-PSA-Sync/1.0"}
    tok = str(psa.get("api_token") or "").strip()
    if tok:
        headers["Authorization"] = f"Bearer {tok}"
    req = urllib.request.Request(url, data=json.dumps(payload).encode("utf-8"), headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=6) as resp:
            return {"pushed": True, "status": resp.status}
    except Exception as exc:
        return {"pushed": False, "error": str(exc)[:200]}


def list_tickets(data_dir: Path | str, status: str = "", customer_id: str = "") -> dict[str, Any]:
    with _STATE_LOCK:
        st = _load_state(data_dir)
        items = list(st.get("tickets") or [])
        if status and status != "all":
            items = [t for t in items if t.get("status") == status]
        if customer_id and customer_id != "all":
            items = [t for t in items if t.get("customer_id") == customer_id]
        # Compute live SLA breach flag
        now_dt = datetime.now(timezone.utc)
        for t in items:
            due = str(t.get("sla_due_at") or "")
            breached = False
            if due and t.get("status") not in ("resolved", "closed"):
                try:
                    breached = now_dt > datetime.fromisoformat(due.replace("Z", "+00:00"))
                except Exception:
                    pass
            t["sla_breached"] = breached
        items.sort(key=lambda x: str(x.get("updated_at") or ""), reverse=True)
        psa = dict(st.get("psa_config") or {})
        psa_safe = {k: v for k, v in psa.items() if k != "api_token"}
        psa_safe["has_api_token"] = bool(psa.get("api_token"))
        return {"ok": True, "tickets": items, "psa_config": psa_safe}


def create_ticket(data_dir: Path | str, body: dict[str, Any], actor: str = "admin") -> dict[str, Any]:
    title = str(body.get("title") or body.get("subject") or "").strip()[:180]
    if not title:
        return {"ok": False, "error": "Ticket title is required"}
    prio = str(body.get("priority") or "medium").strip().lower()
    if prio not in _TICKET_PRIORITIES:
        prio = "medium"
    now_dt = datetime.now(timezone.utc)
    sla_due = (now_dt + timedelta(hours=_SLA_HOURS[prio])).isoformat()
    tkt = {
        "id": f"TKT-{secrets.token_hex(3).upper()}",
        "title": title,
        "description": str(body.get("description") or "").strip()[:4000],
        "status": "open",
        "priority": prio,
        "assignee": str(body.get("assignee") or "").strip()[:80],
        "customer_id": str(body.get("customer_id") or "").strip()[:64],
        "customer_name": str(body.get("customer_name") or "").strip()[:120],
        "site": str(body.get("site") or "").strip()[:80],
        "agent_id": str(body.get("agent_id") or "").strip()[:64],
        "hostname": str(body.get("hostname") or "").strip()[:120],
        "source": str(body.get("source") or "manual").strip()[:48],
        "external_id": str(body.get("external_id") or "").strip()[:96],
        "sla_due_at": sla_due,
        "sla_breached": False,
        "notes": [],
        "created_by": actor,
        "created_at": now_dt.isoformat(),
        "updated_at": now_dt.isoformat(),
    }
    with _STATE_LOCK:
        st = _load_state(data_dir)
        st.setdefault("tickets", []).append(tkt)
        st["tickets"] = st["tickets"][-500:]
        psa = dict(st.get("psa_config") or {})
        _save_state(data_dir, st)
    psa_res = _push_psa_webhook(psa, "ticket.created", tkt) if psa.get("auto_push_on_create") else {"pushed": False}
    return {"ok": True, "ticket": tkt, "psa_sync": psa_res}


def update_ticket(data_dir: Path | str, body: dict[str, Any], actor: str = "admin") -> dict[str, Any]:
    tid = str(body.get("id") or "").strip()
    if not tid:
        return {"ok": False, "error": "Ticket id is required"}
    with _STATE_LOCK:
        st = _load_state(data_dir)
        target = next((t for t in st.get("tickets", []) if t.get("id") == tid), None)
        if not target:
            return {"ok": False, "error": "Ticket not found"}
        if "status" in body:
            ns = str(body["status"]).strip().lower()
            if ns in _TICKET_STATUSES:
                target["status"] = ns
        if "priority" in body:
            np = str(body["priority"]).strip().lower()
            if np in _TICKET_PRIORITIES:
                target["priority"] = np
        if "assignee" in body:
            target["assignee"] = str(body["assignee"] or "").strip()[:80]
        if "title" in body and str(body["title"]).strip():
            target["title"] = str(body["title"]).strip()[:180]
        if "external_id" in body:
            target["external_id"] = str(body["external_id"] or "").strip()[:96]
        note_txt = str(body.get("note") or "").strip()[:2000]
        if note_txt:
            target.setdefault("notes", []).append({
                "id": f"note_{secrets.token_hex(4)}",
                "author": actor,
                "text": note_txt,
                "at": _now_iso(),
            })
        target["updated_at"] = _now_iso()
        psa = dict(st.get("psa_config") or {})
        _save_state(data_dir, st)
    psa_res = _push_psa_webhook(psa, "ticket.updated", target) if psa.get("auto_push_on_update") else {"pushed": False}
    return {"ok": True, "ticket": target, "psa_sync": psa_res}


def delete_ticket(data_dir: Path | str, ticket_id: str) -> dict[str, Any]:
    tid = str(ticket_id or "").strip()
    with _STATE_LOCK:
        st = _load_state(data_dir)
        before = len(st.get("tickets", []))
        st["tickets"] = [t for t in st.get("tickets", []) if t.get("id") != tid]
        if len(st["tickets"]) == before:
            return {"ok": False, "error": "Ticket not found"}
        _save_state(data_dir, st)
    return {"ok": True, "deleted": tid}


def save_psa_config(data_dir: Path | str, body: dict[str, Any]) -> dict[str, Any]:
    provider = str(body.get("provider") or "none").strip().lower()
    if provider not in _PSA_PROVIDERS:
        return {"ok": False, "error": f"Unsupported PSA provider '{provider}'"}
    with _STATE_LOCK:
        st = _load_state(data_dir)
        cur = st.setdefault("psa_config", _default_state()["psa_config"])
        cur["enabled"] = bool(body.get("enabled", False))
        cur["provider"] = provider
        cur["webhook_url"] = str(body.get("webhook_url") or "").strip()[:400]
        if body.get("api_token"):
            cur["api_token"] = str(body["api_token"]).strip()[:256]
        if body.get("rotate_inbound_secret"):
            cur["inbound_secret"] = secrets.token_hex(16)
        cur["auto_push_on_create"] = bool(body.get("auto_push_on_create", True))
        cur["auto_push_on_update"] = bool(body.get("auto_push_on_update", True))
        _save_state(data_dir, st)
        safe = {k: v for k, v in cur.items() if k != "api_token"}
        safe["has_api_token"] = bool(cur.get("api_token"))
    return {"ok": True, "psa_config": safe}


def handle_psa_inbound_webhook(data_dir: Path | str, secret_hdr: str, body: dict[str, Any]) -> dict[str, Any]:
    with _STATE_LOCK:
        st = _load_state(data_dir)
        expected = str((st.get("psa_config") or {}).get("inbound_secret") or "")
    if not expected or not hmac.compare_digest(str(secret_hdr or "").strip(), expected):
        return {"ok": False, "error": "Invalid PSA webhook secret", "_status": 401}
    tid = str(body.get("ticket_id") or body.get("id") or "").strip()
    ext_id = str(body.get("external_id") or "").strip()
    if not tid and ext_id:
        with _STATE_LOCK:
            st = _load_state(data_dir)
            m = next((t for t in st.get("tickets", []) if t.get("external_id") == ext_id), None)
            if m:
                tid = m["id"]
    if tid:
        return update_ticket(data_dir, {
            "id": tid,
            "status": body.get("status"),
            "priority": body.get("priority"),
            "assignee": body.get("assignee"),
            "note": body.get("note") or body.get("comment") or "",
            "external_id": ext_id,
        }, actor=f"psa:{body.get('provider') or 'webhook'}")
    # Otherwise create new ticket from inbound PSA event
    return create_ticket(data_dir, {
        "title": body.get("title") or body.get("subject") or "Inbound PSA Ticket",
        "description": body.get("description") or "",
        "priority": body.get("priority") or "medium",
        "external_id": ext_id,
        "source": f"psa:{body.get('provider') or 'webhook'}",
    }, actor="psa:webhook")


# ===========================================================================
# 17.2 Network Switch/Router Config Backup & Drift Detection
# ===========================================================================

def list_config_backups(data_dir: Path | str) -> dict[str, Any]:
    with _STATE_LOCK:
        st = _load_state(data_dir)
        out = []
        for dev_id, entry in (st.get("config_backups") or {}).items():
            snaps = entry.get("snapshots") or []
            latest = snaps[-1] if snaps else None
            baseline_id = entry.get("baseline_id") or (snaps[0]["id"] if snaps else "")
            baseline = next((s for s in snaps if s["id"] == baseline_id), snaps[0] if snaps else None)
            drifted = bool(latest and baseline and latest["sha256"] != baseline["sha256"])
            out.append({
                "device_id": dev_id,
                "device_label": entry.get("device_label") or dev_id,
                "vendor": entry.get("vendor") or "generic",
                "ip": entry.get("ip") or "",
                "baseline_id": baseline_id,
                "snapshot_count": len(snaps),
                "drifted": drifted,
                "latest_at": latest["captured_at"] if latest else None,
                "latest_sha256": latest["sha256"] if latest else "",
                "snapshots": [
                    {k: v for k, v in s.items() if k != "config_text"}
                    for s in snaps[-15:]
                ],
            })
        out.sort(key=lambda x: (not x["drifted"], x["device_label"].lower()))
        return {"ok": True, "devices": out}


def save_config_snapshot(data_dir: Path | str, body: dict[str, Any], actor: str = "admin") -> dict[str, Any]:
    dev_id = str(body.get("device_id") or "").strip()[:80]
    cfg = str(body.get("config_text") or "")
    if not dev_id or not cfg.strip():
        return {"ok": False, "error": "device_id and config_text are required"}
    # Normalize line endings and cap size at 512 KB
    cfg = cfg.replace("\r\n", "\n")[:524288]
    sha = hashlib.sha256(cfg.encode("utf-8")).hexdigest()
    snap = {
        "id": f"cfg_{secrets.token_hex(5)}",
        "sha256": sha,
        "lines": len(cfg.splitlines()),
        "bytes": len(cfg.encode("utf-8")),
        "captured_at": _now_iso(),
        "actor": actor,
        "note": str(body.get("note") or "").strip()[:200],
        "config_text": cfg,
    }
    drifted = False
    diff_summary = ""
    with _STATE_LOCK:
        st = _load_state(data_dir)
        baks = st.setdefault("config_backups", {})
        entry = baks.setdefault(dev_id, {
            "device_label": str(body.get("device_label") or dev_id)[:120],
            "vendor": str(body.get("vendor") or "generic")[:48],
            "ip": str(body.get("ip") or "")[:64],
            "baseline_id": "",
            "snapshots": [],
        })
        if body.get("device_label"):
            entry["device_label"] = str(body["device_label"])[:120]
        if body.get("vendor"):
            entry["vendor"] = str(body["vendor"])[:48]
        if body.get("ip"):
            entry["ip"] = str(body["ip"])[:64]
        snaps = entry.setdefault("snapshots", [])
        if not snaps:
            entry["baseline_id"] = snap["id"]
        else:
            base = next((s for s in snaps if s["id"] == entry.get("baseline_id")), snaps[0])
            if base["sha256"] != sha:
                drifted = True
                diff_lines = list(difflib.unified_diff(
                    base["config_text"].splitlines(),
                    cfg.splitlines(),
                    fromfile=f"baseline ({base['id']})",
                    tofile=f"current ({snap['id']})",
                    lineterm="",
                ))
                diff_summary = "\n".join(diff_lines[:120])
        snaps.append(snap)
        entry["snapshots"] = snaps[-25:]
        _save_state(data_dir, st)
    return {
        "ok": True,
        "snapshot": {k: v for k, v in snap.items() if k != "config_text"},
        "drifted": drifted,
        "diff": diff_summary,
    }


def get_config_diff(data_dir: Path | str, device_id: str, from_id: str = "", to_id: str = "") -> dict[str, Any]:
    with _STATE_LOCK:
        st = _load_state(data_dir)
        entry = (st.get("config_backups") or {}).get(device_id)
        if not entry or not entry.get("snapshots"):
            return {"ok": False, "error": "No config snapshots found for device"}
        snaps = entry["snapshots"]
        s_from = next((s for s in snaps if s["id"] == (from_id or entry.get("baseline_id"))), snaps[0])
        s_to = next((s for s in snaps if s["id"] == to_id), snaps[-1])
    diff_lines = list(difflib.unified_diff(
        s_from["config_text"].splitlines(),
        s_to["config_text"].splitlines(),
        fromfile=f"{s_from['id']} ({s_from['captured_at'][:19]})",
        tofile=f"{s_to['id']} ({s_to['captured_at'][:19]})",
        lineterm="",
    ))
    added = sum(1 for ln in diff_lines if ln.startswith("+") and not ln.startswith("+++"))
    removed = sum(1 for ln in diff_lines if ln.startswith("-") and not ln.startswith("---"))
    return {
        "ok": True,
        "device_id": device_id,
        "device_label": entry.get("device_label") or device_id,
        "from_id": s_from["id"],
        "to_id": s_to["id"],
        "drifted": s_from["sha256"] != s_to["sha256"],
        "added_lines": added,
        "removed_lines": removed,
        "diff": "\n".join(diff_lines[:400]),
    }


def accept_config_baseline(data_dir: Path | str, device_id: str, snapshot_id: str = "") -> dict[str, Any]:
    with _STATE_LOCK:
        st = _load_state(data_dir)
        entry = (st.get("config_backups") or {}).get(device_id)
        if not entry or not entry.get("snapshots"):
            return {"ok": False, "error": "Device not found"}
        snaps = entry["snapshots"]
        target = next((s for s in snaps if s["id"] == snapshot_id), snaps[-1])
        entry["baseline_id"] = target["id"]
        _save_state(data_dir, st)
    return {"ok": True, "device_id": device_id, "baseline_id": target["id"]}


# ===========================================================================
# 17.3 Per-Customer Public / Password-Protected Status Pages
# ===========================================================================

_SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9-]{1,48}$")


def list_status_pages(data_dir: Path | str) -> dict[str, Any]:
    with _STATE_LOCK:
        st = _load_state(data_dir)
        out = []
        for slug, sp in (st.get("status_pages") or {}).items():
            safe = {k: v for k, v in sp.items() if k != "password_hash"}
            safe["password_protected"] = bool(sp.get("password_hash"))
            out.append(safe)
        out.sort(key=lambda x: str(x.get("title") or x.get("slug")).lower())
        return {"ok": True, "pages": out}


def save_status_page(data_dir: Path | str, body: dict[str, Any]) -> dict[str, Any]:
    raw_slug = str(body.get("slug") or "").strip().lower()
    raw_slug = re.sub(r"[^a-z0-9-]+", "-", raw_slug).strip("-")
    if not _SLUG_RE.fullmatch(raw_slug):
        return {"ok": False, "error": "Slug must be 2-49 lowercase letters, digits, or hyphens"}
    with _STATE_LOCK:
        st = _load_state(data_dir)
        pages = st.setdefault("status_pages", {})
        cur = pages.get(raw_slug) or {}
        pw_hash = cur.get("password_hash") or ""
        if body.get("clear_password"):
            pw_hash = ""
        elif body.get("password"):
            pw_hash = _hash_secret(str(body["password"]))
        sp = {
            "slug": raw_slug,
            "customer_id": str(body.get("customer_id") or cur.get("customer_id") or "").strip()[:64],
            "site": str(body.get("site") if "site" in body else cur.get("site") or "").strip()[:80],
            "title": str(body.get("title") or cur.get("title") or raw_slug.title()).strip()[:120],
            "subtitle": str(body.get("subtitle") or cur.get("subtitle") or "Live Infrastructure & Service Status").strip()[:200],
            "enabled": bool(body.get("enabled", True)),
            "password_hash": pw_hash,
            "show_wan": bool(body.get("show_wan", True)),
            "show_maintenance": bool(body.get("show_maintenance", True)),
            "custom_notice": str(body.get("custom_notice") or "").strip()[:500],
            "updated_at": _now_iso(),
        }
        pages[raw_slug] = sp
        _save_state(data_dir, st)
        safe = {k: v for k, v in sp.items() if k != "password_hash"}
        safe["password_protected"] = bool(pw_hash)
    return {"ok": True, "page": safe}


def delete_status_page(data_dir: Path | str, slug: str) -> dict[str, Any]:
    with _STATE_LOCK:
        st = _load_state(data_dir)
        if slug not in (st.get("status_pages") or {}):
            return {"ok": False, "error": "Status page not found"}
        del st["status_pages"][slug]
        _save_state(data_dir, st)
    return {"ok": True, "deleted": slug}


def build_status_page_payload(
    data_dir: Path | str,
    slug: str,
    password: str = "",
    rmm_agents: list[dict[str, Any]] | None = None,
    maint_windows: list[dict[str, Any]] | None = None,
    topology: dict[str, Any] | None = None,
) -> dict[str, Any]:
    with _STATE_LOCK:
        st = _load_state(data_dir)
        sp = (st.get("status_pages") or {}).get(slug)
        if not sp or not sp.get("enabled"):
            return {"ok": False, "error": "Status page not found", "_status": 404}
        if sp.get("password_hash") and not _verify_secret(password, sp["password_hash"]):
            return {"ok": False, "password_required": True, "title": sp.get("title"), "error": "Password required", "_status": 401}
        cust_id = sp.get("customer_id") or ""
        site_filter = sp.get("site") or ""
        open_tickets = [
            {"id": t["id"], "title": t["title"], "priority": t["priority"], "status": t["status"], "updated_at": t["updated_at"]}
            for t in (st.get("tickets") or [])
            if t.get("status") in ("open", "in_progress")
            and (not cust_id or t.get("customer_id") == cust_id)
            and (not site_filter or str(t.get("site") or "").lower() == site_filter.lower())
        ][:10]

    agents = [
        a for a in (rmm_agents or [])
        if not a.get("revoked")
        and (not cust_id or a.get("customer_id") == cust_id)
        and (not site_filter or str(a.get("site") or "").lower() == site_filter.lower())
    ]
    online_ag = sum(1 for a in agents if a.get("online"))
    nodes = (topology or {}).get("nodes") or []
    crit_nodes = [
        n for n in nodes
        if n.get("critical")
        and (not site_filter or str(n.get("site") or n.get("building") or "").lower() == site_filter.lower())
    ]
    online_crit = sum(1 for n in crit_nodes if n.get("online", True))
    mw = [
        w for w in (maint_windows or [])
        if (not cust_id or not w.get("customer_id") or w.get("customer_id") == cust_id)
        and (not site_filter or not w.get("site") or str(w.get("site") or "").lower() == site_filter.lower())
    ]

    overall = "operational"
    if any(not n.get("online", True) for n in crit_nodes) or (agents and online_ag < len(agents)):
        overall = "degraded"
    if (crit_nodes and online_crit == 0) or (agents and online_ag == 0):
        overall = "outage"

    return {
        "ok": True,
        "slug": slug,
        "customer_id": cust_id,
        "site": site_filter,
        "title": sp.get("title"),
        "subtitle": sp.get("subtitle"),
        "custom_notice": sp.get("custom_notice") or "",
        "overall_status": overall,
        "generated_at": _now_iso(),
        "summary": {
            "agents_online": online_ag,
            "agents_total": len(agents),
            "critical_services_online": online_crit,
            "critical_services_total": len(crit_nodes),
            "active_incidents": len(open_tickets),
        },
        "components": [
            {"name": a.get("hostname") or a.get("agent_id"), "site": a.get("site") or "", "role": a.get("device_role") or "workstation", "status": "operational" if a.get("online") else "outage"}
            for a in agents[:60]
        ],
        "incidents": open_tickets,
        "maintenance_windows": mw[:10] if sp.get("show_maintenance") else [],
    }


def render_status_page_html(payload: dict[str, Any], brand_name: str = "LAN NOC") -> str:
    if payload.get("password_required"):
        title = _html.escape(str(payload.get("title") or brand_name))
        return f"""<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>{title}</title>
<style>body{{margin:0;background:#0b1220;color:#e2e8f0;font-family:system-ui,sans-serif;display:flex;min-height:100vh;align-items:center;justify-content:center}}
.card{{background:#111c32;border:1px solid #1e293b;border-radius:12px;padding:28px;max-width:360px;width:90%}}
input{{width:100%;box-sizing:border-box;padding:10px;border-radius:8px;border:1px solid #334155;background:#0f172a;color:#fff;margin:10px 0}}
button{{width:100%;padding:10px;border-radius:8px;border:0;background:#0284c7;color:#fff;font-weight:600;cursor:pointer}}</style></head>
<body><form class="card" method="GET"><h2 style="margin:0 0 6px">{title}</h2><p style="color:#94a3b8;font-size:13px;margin:0 0 12px">This status page is password-protected.</p>
<input type="password" name="pw" placeholder="Enter status page password" required autofocus><button type="submit">Unlock Status Page</button></form></body></html>"""

    st_map = {"operational": ("#10b981", "All Systems Operational"), "degraded": ("#f59e0b", "Partial Degradation"), "outage": ("#ef4444", "Service Outage")}
    col, st_lbl = st_map.get(payload.get("overall_status") or "operational", ("#10b981", "Operational"))
    title = _html.escape(str(payload.get("title") or brand_name))
    sub = _html.escape(str(payload.get("subtitle") or ""))
    notice = _html.escape(str(payload.get("custom_notice") or ""))
    comps_html = "".join(
        f"<div class='row'><span>{_html.escape(c['name'])} <small style='color:#64748b'>{_html.escape(c.get('site',''))}</small></span>"
        f"<span style='color:{'#10b981' if c['status']=='operational' else '#ef4444'};font-weight:600'>{c['status'].upper()}</span></div>"
        for c in (payload.get("components") or [])
    ) or "<div class='row' style='color:#64748b'>No monitored endpoints assigned yet.</div>"
    inc_html = "".join(
        f"<div class='row'><span><b>{_html.escape(i['id'])}</b> {_html.escape(i['title'])}</span><span style='color:#f59e0b'>{_html.escape(i['status'].upper())}</span></div>"
        for i in (payload.get("incidents") or [])
    ) or "<div class='row' style='color:#64748b'>No active incidents.</div>"
    mw_html = "".join(
        f"<div class='row'><span>{_html.escape(w.get('name','Maintenance'))}</span><span style='color:#38bdf8'>{_html.escape(str(w.get('start_iso',''))[:16])}</span></div>"
        for w in (payload.get("maintenance_windows") or [])
    ) or "<div class='row' style='color:#64748b'>No upcoming maintenance windows.</div>"

    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>{title}</title>
<style>body{{margin:0;background:#0b1220;color:#e2e8f0;font-family:system-ui,sans-serif;padding:28px 16px}}
.wrap{{max-width:780px;margin:0 auto}}.banner{{background:{col}22;border:1px solid {col};border-radius:10px;padding:16px 20px;margin:18px 0;font-weight:700;color:{col}}}
.box{{background:#111c32;border:1px solid #1e293b;border-radius:10px;padding:16px;margin-bottom:16px}}
.row{{display:flex;justify-content:space-between;padding:8px 0;border-bottom:1px solid #1e293b;font-size:14px}}.row:last-child{{border-bottom:0}}</style></head>
<body><div class="wrap"><h1 style="margin:0">{title}</h1><div style="color:#94a3b8;font-size:14px;margin-top:4px">{sub}</div>
<div class="banner">{st_lbl}</div>{f'<div class="box" style="border-color:#38bdf8">{notice}</div>' if notice else ''}
<div class="box"><h3 style="margin:0 0 10px">Monitored Endpoints</h3>{comps_html}</div>
<div class="box"><h3 style="margin:0 0 10px">Active Incidents</h3>{inc_html}</div>
<div class="box"><h3 style="margin:0 0 10px">Scheduled Maintenance</h3>{mw_html}</div>
<div style="color:#64748b;font-size:12px;text-align:center">Powered by {_html.escape(brand_name)} · Updated {_html.escape(str(payload.get('generated_at',''))[:19])} UTC</div></div></body></html>"""


# ===========================================================================
# 17.4 Local AI Root-Cause Correlator (Ollama / Local NPU + Heuristic Fallback)
# ===========================================================================

def correlate_root_cause(
    data_dir: Path | str,
    topology: dict[str, Any] | None = None,
    rmm_agents: list[dict[str, Any]] | None = None,
    ollama_url: str = "",
    ollama_model: str = "",
) -> dict[str, Any]:
    nodes = (topology or {}).get("nodes") or []
    offline_nodes = [n for n in nodes if n.get("online") is False]
    agents = [a for a in (rmm_agents or []) if not a.get("revoked")]
    offline_agents = [a for a in agents if not a.get("online")]
    alert_spikes = []
    for a in agents:
        for al in (a.get("alerts") or []):
            alert_spikes.append({"hostname": a.get("hostname"), "severity": al.get("severity"), "message": al.get("message") or al.get("title")})
    with _STATE_LOCK:
        st = _load_state(data_dir)
        drifted_devs = []
        for dev_id, entry in (st.get("config_backups") or {}).items():
            snaps = entry.get("snapshots") or []
            if len(snaps) >= 2:
                base = next((s for s in snaps if s["id"] == entry.get("baseline_id")), snaps[0])
                if base["sha256"] != snaps[-1]["sha256"]:
                    drifted_devs.append({"device_id": dev_id, "label": entry.get("device_label") or dev_id})

    # Build deterministic local correlation first (zero cloud leak, instant)
    signals = []
    probable_cause = "No active multi-device outage detected; fleet appears healthy."
    confidence = 0.85
    remediation_script = "# Fleet healthy — run routine verification\nhostname && uptime"

    if drifted_devs and (offline_nodes or offline_agents):
        probable_cause = (
            f"Configuration drift on {drifted_devs[0]['label']} coincides with "
            f"{len(offline_nodes)} offline network node(s) and {len(offline_agents)} offline RMM agent(s). "
            "A recent VLAN, ACL, or routing change likely severed upstream connectivity."
        )
        confidence = 0.91
        remediation_script = f"# Inspect recent config diff on {drifted_devs[0]['label']} and verify gateway reachability\nping -c 4 1.1.1.1"
    elif len(offline_nodes) >= 2 or len(offline_agents) >= 2:
        sites = sorted({str(n.get("site") or n.get("building") or "Primary") for n in offline_nodes} | {str(a.get("site") or "Primary") for a in offline_agents})
        probable_cause = (
            f"Simultaneous outage across {len(offline_nodes) + len(offline_agents)} endpoints in {', '.join(sites[:3])}. "
            "Pattern indicates an upstream switch, firewall, or ISP/WAN link failure rather than isolated endpoint crashes."
        )
        confidence = 0.88
        remediation_script = "# Check upstream gateway & DNS resolution from an online peer\nip route; ping -c 3 $(ip route | awk '/default/{print $3; exit}')"
    elif alert_spikes:
        top = alert_spikes[0]
        probable_cause = (
            f"Elevated log/event alert activity ({len(alert_spikes)} active alert(s)), led by "
            f"{top.get('hostname')}: {top.get('message')}. Check recent patches or auth brute-force attempts."
        )
        confidence = 0.82
        remediation_script = "# Inspect recent critical system logs\njournalctl -p err -n 40 --no-pager 2>/dev/null || wevtutil qe System /c:20 /rd:true /f:text"

    if offline_nodes:
        signals.append(f"{len(offline_nodes)} offline topology node(s)")
    if offline_agents:
        signals.append(f"{len(offline_agents)} offline RMM agent(s)")
    if alert_spikes:
        signals.append(f"{len(alert_spikes)} active RMM/log alert(s)")
    if drifted_devs:
        signals.append(f"{len(drifted_devs)} switch/router config drift(s)")

    engine = "local_heuristic"
    # Optional local Ollama refinement (never sends data to cloud)
    if ollama_url and ollama_url.startswith(("http://127.0.0.1", "http://localhost", "http://192.168.", "http://10.", "http://172.")):
        try:
            prompt = (
                "You are a local NOC root-cause correlator. Given these signals: "
                f"{json.dumps({'signals': signals, 'offline_nodes': [n.get('label') for n in offline_nodes[:8]], 'offline_agents': [a.get('hostname') for a in offline_agents[:8]], 'alerts': alert_spikes[:6], 'drifted': drifted_devs[:4]})}. "
                "Reply with a concise 2-sentence root cause summary."
            )
            req = urllib.request.Request(
                ollama_url.rstrip("/") + "/api/generate",
                data=json.dumps({"model": ollama_model or "llama3.2", "prompt": prompt, "stream": False}).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=8) as resp:
                oj = json.loads(resp.read().decode("utf-8"))
                if oj.get("response"):
                    probable_cause = str(oj["response"]).strip()[:1200]
                    engine = f"ollama:{ollama_model or 'llama3.2'}"
        except Exception:
            pass

    return {
        "ok": True,
        "engine": engine,
        "generated_at": _now_iso(),
        "confidence": confidence,
        "signals": signals,
        "impacted_count": len(offline_nodes) + len(offline_agents),
        "drifted_devices": drifted_devs,
        "summary": probable_cause,
        "suggested_script": remediation_script,
    }


# ===========================================================================
# 17.6 Active-Passive High Availability (HA) Failover
# ===========================================================================

def get_ha_config(data_dir: Path | str) -> dict[str, Any]:
    with _STATE_LOCK:
        st = _load_state(data_dir)
        return {"ok": True, "ha": dict(st.get("ha_config") or _default_state()["ha_config"])}


def save_ha_config(data_dir: Path | str, body: dict[str, Any]) -> dict[str, Any]:
    standbys = []
    raw_sb = body.get("standby_urls")
    if isinstance(raw_sb, str):
        raw_sb = [x.strip() for x in re.split(r"[\r\n,]+", raw_sb) if x.strip()]
    if isinstance(raw_sb, list):
        for u in raw_sb[:6]:
            s = str(u).strip().rstrip("/")
            if s.startswith(("http://", "https://")):
                standbys.append(s)
    primary = str(body.get("primary_url") or "").strip().rstrip("/")
    if primary and not primary.startswith(("http://", "https://")):
        return {"ok": False, "error": "primary_url must start with http:// or https://"}
    with _STATE_LOCK:
        st = _load_state(data_dir)
        ha = st.setdefault("ha_config", _default_state()["ha_config"])
        ha["enabled"] = bool(body.get("enabled", False))
        ha["primary_url"] = primary
        ha["standby_urls"] = standbys
        ha["failover_threshold"] = max(1, min(10, int(body.get("failover_threshold") or 3)))
        ha["health_check_sec"] = max(10, min(300, int(body.get("health_check_sec") or 30)))
        _save_state(data_dir, st)
        return {"ok": True, "ha": dict(ha)}


def probe_ha_peers(data_dir: Path | str) -> dict[str, Any]:
    with _STATE_LOCK:
        st = _load_state(data_dir)
        ha = dict(st.get("ha_config") or _default_state()["ha_config"])
    urls = ([ha["primary_url"]] if ha.get("primary_url") else []) + list(ha.get("standby_urls") or [])
    results = {}
    for u in urls:
        t0 = time.monotonic()
        try:
            req = urllib.request.Request(u + "/api/health", method="GET")
            with urllib.request.urlopen(req, timeout=4) as resp:
                results[u] = {"online": resp.status == 200, "status": resp.status, "latency_ms": round((time.monotonic() - t0) * 1000, 1)}
        except Exception as exc:
            results[u] = {"online": False, "error": str(exc)[:120], "latency_ms": round((time.monotonic() - t0) * 1000, 1)}
    with _STATE_LOCK:
        st = _load_state(data_dir)
        st["ha_config"]["last_check"] = _now_iso()
        st["ha_config"]["standby_status"] = results
        _save_state(data_dir, st)
    return {"ok": True, "checked_at": _now_iso(), "peers": results}


# ===========================================================================
# 17.7 Global Top-Bar Feature Visibility (Single-User; Map & Settings locked ON)
# ===========================================================================

def get_ui_visibility(data_dir: Path | str) -> dict[str, Any]:
    with _STATE_LOCK:
        st = _load_state(data_dir)
        vis = dict(st.get("ui_visibility") or {"hidden_tabs": []})
    # Enforce hard invariant: 'map' and 'settings' can NEVER be hidden
    hidden = [t for t in (vis.get("hidden_tabs") or []) if t in _TOGGLEABLE_TABS]
    return {"ok": True, "hidden_tabs": hidden, "toggleable_tabs": list(_TOGGLEABLE_TABS), "locked_tabs": ["map", "settings"]}


def save_ui_visibility(data_dir: Path | str, body: dict[str, Any]) -> dict[str, Any]:
    raw = body.get("hidden_tabs")
    if not isinstance(raw, list):
        return {"ok": False, "error": "hidden_tabs must be a list"}
    # Strip 'map', 'settings', or any unknown tab id so single-user mode can never lock itself out
    hidden = sorted({str(t).strip().lower() for t in raw if str(t).strip().lower() in _TOGGLEABLE_TABS})
    with _STATE_LOCK:
        st = _load_state(data_dir)
        st["ui_visibility"] = {"hidden_tabs": hidden}
        _save_state(data_dir, st)
    return {"ok": True, "hidden_tabs": hidden, "locked_tabs": ["map", "settings"]}


# ===========================================================================
# 17.8 Unified Scheduled Reports Center (6 MSP/RMM Reports)
# ===========================================================================

def list_report_schedules(data_dir: Path | str) -> dict[str, Any]:
    with _STATE_LOCK:
        st = _load_state(data_dir)
        return {
            "ok": True,
            "schedules": list(st.get("report_schedules") or []),
            "history": list(st.get("report_history") or [])[-30:],
            "available_types": list(_REPORT_TYPES),
        }


def save_report_schedule(data_dir: Path | str, body: dict[str, Any]) -> dict[str, Any]:
    name = str(body.get("name") or "").strip()[:120]
    if not name:
        return {"ok": False, "error": "Schedule name is required"}
    rtypes = [r for r in (body.get("report_types") or ["patch_summary"]) if r in _REPORT_TYPES]
    if not rtypes:
        rtypes = ["patch_summary"]
    freq = str(body.get("frequency") or "weekly").strip().lower()
    if freq not in ("daily", "weekly", "monthly"):
        freq = "weekly"
    rid = str(body.get("id") or f"rpt_{secrets.token_hex(5)}")
    sched = {
        "id": rid,
        "name": name,
        "report_types": rtypes,
        "frequency": freq,
        "run_hour": max(0, min(23, int(body.get("run_hour") if body.get("run_hour") is not None else 7))),
        "customer_id": str(body.get("customer_id") or "").strip()[:64],
        "channels": [str(c).strip() for c in (body.get("channels") or ["email"]) if str(c).strip()][:6],
        "enabled": bool(body.get("enabled", True)),
        "updated_at": _now_iso(),
    }
    with _STATE_LOCK:
        st = _load_state(data_dir)
        arr = st.setdefault("report_schedules", [])
        idx = next((i for i, x in enumerate(arr) if x.get("id") == rid), None)
        if idx is not None:
            sched["last_run"] = arr[idx].get("last_run")
            arr[idx] = sched
        else:
            arr.append(sched)
        _save_state(data_dir, st)
    return {"ok": True, "schedule": sched}


def delete_report_schedule(data_dir: Path | str, sched_id: str) -> dict[str, Any]:
    with _STATE_LOCK:
        st = _load_state(data_dir)
        before = len(st.get("report_schedules", []))
        st["report_schedules"] = [s for s in st.get("report_schedules", []) if s.get("id") != sched_id]
        if len(st["report_schedules"]) == before:
            return {"ok": False, "error": "Report schedule not found"}
        _save_state(data_dir, st)
    return {"ok": True, "deleted": sched_id}


def generate_report(
    data_dir: Path | str,
    report_type: str,
    customer_id: str = "",
    rmm_agents: list[dict[str, Any]] | None = None,
    rmm_audit: list[dict[str, Any]] | None = None,
    brand_name: str = "LAN NOC",
    terminal_sessions: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    if report_type not in _REPORT_TYPES:
        return {"ok": False, "error": f"Unknown report_type '{report_type}'"}
    agents = [a for a in (rmm_agents or []) if not a.get("revoked") and (not customer_id or customer_id == "all" or a.get("customer_id") == customer_id)]
    now_iso = _now_iso()
    rows: list[dict[str, Any]] = []
    summary: dict[str, Any] = {"endpoints": len(agents)}
    title = report_type.replace("_", " ").title()

    if report_type == "patch_summary":
        title = "Patch Summary Report (Missing, Needed & Critical)"
        crit_total = needed_total = blocked_total = uptodate = 0
        for a in agents:
            tel = a.get("telemetry") or {}
            pend = int(tel.get("pending_updates") or 0)
            sec = int(tel.get("security_updates") or 0)
            blk = len(a.get("blocked_updates") or [])
            crit_total += sec
            needed_total += max(0, pend - sec)
            blocked_total += blk
            if pend == 0 and blk == 0:
                uptodate += 1
            rows.append({
                "hostname": a.get("hostname"), "customer": a.get("customer_name") or "", "site": a.get("site") or "",
                "os": a.get("os") or "", "critical": sec, "needed": max(0, pend - sec),
                "missing_or_blocked": blk, "status": "Up-to-Date" if pend == 0 else ("Critical" if sec > 0 else "Needed"),
            })
        summary.update({"critical": crit_total, "needed": needed_total, "missing_or_blocked": blocked_total, "up_to_date": uptodate})

    elif report_type == "disk_smart_health":
        title = "Disk Space, S.M.A.R.T. & Hardware Health Report"
        warn_disks = smart_warn = stale = 0
        for a in agents:
            tel = a.get("telemetry") or {}
            inv = a.get("inventory") or {}
            hw = inv.get("hardware_health") or {}
            disks = tel.get("disks") or []
            max_pct = max([float(d.get("used_pct") or 0) for d in disks] or [0.0])
            if max_pct >= 80:
                warn_disks += 1
            bad_smart = [d for d in (hw.get("disks") or []) if str(d.get("health") or "OK").upper() not in ("OK", "HEALTHY", "PASSED")]
            if bad_smart:
                smart_warn += 1
            if not a.get("online"):
                stale += 1
            rows.append({
                "hostname": a.get("hostname"), "online": bool(a.get("online")), "max_disk_pct": round(max_pct, 1),
                "smart_status": "WARN" if bad_smart else "OK", "battery_pct": hw.get("battery_pct"),
            })
        summary.update({"disks_over_80pct": warn_disks, "smart_warnings": smart_warn, "offline_endpoints": stale})

    elif report_type == "security_encryption":
        title = "Security & Encryption Posture Report"
        unencrypted = no_escrow = alerts_tot = 0
        for a in agents:
            enc = (a.get("inventory") or {}).get("encryption") or {}
            enc_st = str(enc.get("status") or "unknown").lower()
            is_prot = enc_st in ("protected", "encrypted", "on", "active")
            if not is_prot:
                unencrypted += 1
            if not a.get("has_escrow_key"):
                no_escrow += 1
            al_cnt = len(a.get("alerts") or [])
            alerts_tot += al_cnt
            rows.append({
                "hostname": a.get("hostname"), "encryption": enc_st, "escrow_key": bool(a.get("has_escrow_key")),
                "active_alerts": al_cnt, "agent_version": a.get("agent_version") or "",
            })
        summary.update({"unencrypted": unencrypted, "missing_escrow_key": no_escrow, "active_alerts": alerts_tot})

    elif report_type == "software_eol":
        title = "Software Inventory & OS End-of-Life Report"
        eol_count = 0
        eol_markers = ("windows 7", "windows 8", "windows 10", "server 2012", "server 2016", "ubuntu 18", "ubuntu 20", "centos 7", "debian 10")
        for a in agents:
            osv = str(a.get("os_version") or "").lower()
            is_eol = any(m in osv for m in eol_markers)
            if is_eol:
                eol_count += 1
            sw = (a.get("inventory") or {}).get("software") or []
            rows.append({
                "hostname": a.get("hostname"), "os_version": a.get("os_version") or a.get("os") or "",
                "eol_risk": is_eol, "software_count": len(sw),
            })
        summary.update({"eol_os_endpoints": eol_count})

    elif report_type == "customer_exec_summary":
        title = f"{brand_name} — Monthly MSP Executive Summary"
        online_cnt = sum(1 for a in agents if a.get("online"))
        patched_cnt = sum(1 for a in agents if int((a.get("telemetry") or {}).get("pending_updates") or 0) == 0)
        enc_cnt = sum(1 for a in agents if str(((a.get("inventory") or {}).get("encryption") or {}).get("status") or "").lower() in ("protected", "encrypted", "on"))
        with _STATE_LOCK:
            st = _load_state(data_dir)
            resolved_tkts = sum(1 for t in (st.get("tickets") or []) if t.get("status") in ("resolved", "closed") and (not customer_id or t.get("customer_id") == customer_id))
        n = max(1, len(agents))
        summary.update({
            "uptime_pct": round((online_cnt / n) * 100, 1) if agents else 100.0,
            "patch_compliance_pct": round((patched_cnt / n) * 100, 1) if agents else 100.0,
            "encryption_pct": round((enc_cnt / n) * 100, 1) if agents else 100.0,
            "tickets_resolved": resolved_tkts,
        })
        rows = [{"metric": k.replace("_", " ").title(), "value": v} for k, v in summary.items()]

    elif report_type == "rmm_audit_activity":
        title = "RMM Audit & Remote Access Activity Report"
        aud = list(rmm_audit or [])[-100:]
        rd_cnt = sum(1 for e in aud if "rd_" in str(e.get("action") or ""))
        scr_cnt = sum(1 for e in aud if "command" in str(e.get("action") or "") or "dispatch" in str(e.get("action") or ""))
        key_cnt = sum(1 for e in aud if "escrow" in str(e.get("action") or ""))
        summary.update({"remote_desktop_events": rd_cnt, "script_events": scr_cnt, "escrow_key_reveals": key_cnt, "total_events": len(aud)})
        rows = [
            {"at": e.get("ts") or e.get("at") or "", "action": e.get("action") or "", "actor": e.get("actor") or "", "hostname": e.get("hostname") or e.get("agent_id") or ""}
            for e in aud[-50:]
        ]

    elif report_type == "terminal_usage":
        title = "Web Terminal Usage Report (last 30 days)"
        ids = {a.get("agent_id") for a in agents}
        names = {a.get("hostname") for a in agents}
        sess = [r for r in (terminal_sessions or []) if not customer_id or customer_id == "all" or r.get("agent_id") in ids or r.get("endpoint") in names]
        rows = [{k: v for k, v in r.items() if k != "agent_id"} for r in sess]
        summary.pop("endpoints", None)  # enrolled-endpoint count says nothing about terminal use
        minutes = sum(float(r.get("minutes") or 0) for r in rows)
        summary.update({
            "sessions": len(rows),
            "users": len({r.get("user") for r in rows if r.get("user")}),
            "endpoints_accessed": len({r.get("endpoint") for r in rows if r.get("endpoint")}),
            "hours_total": round(minutes / 60, 1),
            "commands_typed": sum(int(r.get("commands") or 0) for r in rows),
            "with_ai_summary": sum(1 for r in rows if r.get("ai_summary")),
        })

    # Build CSV & Print-ready HTML
    csv_buf = io.StringIO()
    if rows:
        writer = csv.DictWriter(csv_buf, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)
    csv_text = csv_buf.getvalue()

    th = "".join(f"<th>{_html.escape(str(k).replace('_',' ').title())}</th>" for k in (rows[0].keys() if rows else ["Info"]))
    trs = "".join(
        "<tr>" + "".join(f"<td>{_html.escape(str(v))}</td>" for v in r.values()) + "</tr>"
        for r in rows
    ) or "<tr><td>No records matched the selected filter.</td></tr>"
    cards = "".join(
        f"<div class='kpi'><div class='kv'>{_html.escape(str(v))}</div><div class='kl'>{_html.escape(str(k).replace('_',' ').title())}</div></div>"
        for k, v in summary.items()
    )
    html_doc = f"""<!doctype html><html lang="en"><head><meta charset="utf-8"><title>{_html.escape(title)}</title>
<style>body{{font-family:system-ui,sans-serif;background:#0b1220;color:#e2e8f0;padding:24px}}
.kpis{{display:flex;flex-wrap:wrap;gap:12px;margin:16px 0}}.kpi{{background:#111c32;border:1px solid #1e293b;border-radius:8px;padding:12px 18px;min-width:130px}}
.kv{{font-size:22px;font-weight:700;color:#38bdf8}}.kl{{font-size:12px;color:#94a3b8}}
table{{width:100%;border-collapse:collapse;background:#111c32;border-radius:8px;overflow:hidden}}
th,td{{padding:9px 12px;border-bottom:1px solid #1e293b;text-align:left;font-size:13px}}th{{background:#0f172a;color:#94a3b8}}
@media print{{body{{background:#fff;color:#000}}.kpi,table,th{{background:#fff;color:#000;border-color:#ccc}}}}</style></head>
<body><h1>{_html.escape(title)}</h1><div style="color:#94a3b8;font-size:13px">{_html.escape(brand_name)} · Generated {now_iso[:19]} UTC</div>
<div class="kpis">{cards}</div><table><thead><tr>{th}</tr></thead><tbody>{trs}</tbody></table></body></html>"""

    rec = {"id": f"rh_{secrets.token_hex(4)}", "report_type": report_type, "title": title, "customer_id": customer_id, "generated_at": now_iso, "summary": summary}
    with _STATE_LOCK:
        st = _load_state(data_dir)
        st.setdefault("report_history", []).append(rec)
        st["report_history"] = st["report_history"][-50:]
        _save_state(data_dir, st)

    return {"ok": True, "report": rec, "summary": summary, "rows": rows, "csv": csv_text, "html": html_doc}
