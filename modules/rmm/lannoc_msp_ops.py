"""Ticketing Lite, PSA webhooks, MSP config backup bridge, customer status pages, and AI root-cause correlator.
Extracted from modules/rmm/lannoc_msp.py.
"""
from __future__ import annotations

import base64
import csv
import datetime
import hashlib
import hmac
import html as _html
import importlib.util
import io
import json
import os
import re
import secrets
import sys
import threading
import time
import traceback
import urllib.error
import urllib.request
import uuid
from datetime import datetime as _dt, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
import lannoc_config_backup as _cfgstore

def _resolve_secret(val: str) -> str:
    s = str(val or "").strip()
    if not s:
        return ""
    from lannoc_automation import resolve_secret
    return resolve_secret(s)


def _mask(val: str) -> str:
    s = str(val or "")
    if not s:
        return ""
    if s.startswith("${"):
        return s
    return "••••••••" + s[-4:] if len(s) > 6 else "••••••"



# ============================================================================
# LAN NOC Phase 17 Backend Features (v5.4+):
#   - 17.1 Built-In Ticketing Lite & Two-Way PSA Webhooks (Zammad/Jira/Freshdesk/HaloPSA/ServiceNow)
#   - 17.2 Network Switch/Router Config Backup & Drift Detection
#   - 17.3 Per-Customer Public / Password-Protected Status Pages
#   - 17.4 Local AI Root-Cause Correlator (Ollama / Local NPU + Zero-Dep Deterministic Fallback)
#   - 17.6 Active-Passive High Availability (HA) Failover Config & Health Probe
#   - 17.7 Global Top-Bar Feature Visibility Config (Map & Settings locked ON)
#   - 17.8 Unified Scheduled Reports Center (6 MSP/RMM Reports + HTML/CSV/Print-PDF)
# ============================================================================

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
# Everything a schedule can e-mail: the RMM reports above plus the network reports and exports.
NETWORK_REPORTS = ("network_executive", "network_full", "network_inventory", "network_changes", "exec_report", "assets_csv", "compliance_pack")
SCHEDULABLE_REPORTS = _REPORT_TYPES + NETWORK_REPORTS
_EMAIL_RE = re.compile(r"^[^@\s,;<>]+@[^@\s,;<>]+\.[^@\s,;<>]+$")


def report_period_key(frequency: str, when: _dt) -> str:
    """Daily: the date; weekly: the ISO week (from Monday); monthly: the month. One run per period."""
    if frequency == "daily":
        return when.strftime("%Y-%m-%d")
    if frequency == "monthly":
        return when.strftime("%Y-%m")
    y, w, _ = when.isocalendar()
    return f"{y}-W{w:02d}"


def due_report_schedules(data_dir: Path | str, now: _dt | None = None) -> list[dict[str, Any]]:
    now = now or _dt.now(timezone.utc)
    out = []
    with _STATE_LOCK:
        st = _load_state(data_dir)
        for sc in st.get("report_schedules") or []:
            if not sc.get("enabled", True) or now.hour < int(sc.get("run_hour") or 0):
                continue
            if report_period_key(sc.get("frequency") or "weekly", now) == sc.get("last_period"):
                continue
            last_try = float(sc.get("last_attempt_ts") or 0)
            if last_try and now.timestamp() - last_try < 3600:
                continue  # failed recently: retry once an hour
            out.append(dict(sc))
    return out


def get_report_schedule(data_dir: Path | str, sched_id: str) -> dict[str, Any] | None:
    with _STATE_LOCK:
        st = _load_state(data_dir)
        sc = next((x for x in (st.get("report_schedules") or []) if x.get("id") == sched_id), None)
        return dict(sc) if sc else None


def mark_report_schedule_run(data_dir: Path | str, sched_id: str, ok: bool, error: str = "", manual: bool = False, now: _dt | None = None) -> None:
    now = now or _dt.now(timezone.utc)
    with _STATE_LOCK:
        st = _load_state(data_dir)
        for sc in st.get("report_schedules") or []:
            if sc.get("id") != sched_id:
                continue
            sc["last_run"] = now.isoformat(timespec="seconds")
            sc["last_status"] = "sent" if ok else "failed"
            sc["last_error"] = str(error or "")[:300]
            if ok:
                sc.pop("last_attempt_ts", None)
                if not manual:
                    sc["last_period"] = report_period_key(sc.get("frequency") or "weekly", now)
            elif not manual:
                sc["last_attempt_ts"] = now.timestamp()
            st.setdefault("report_history", []).append({
                "id": f"rh_{secrets.token_hex(4)}", "schedule_id": sched_id, "title": sc.get("name"), "report_type": ",".join(sc.get("report_types") or []),
                "customer_id": sc.get("customer_id") or "", "generated_at": now.isoformat(timespec="seconds"),
                "summary": {"status": sc["last_status"], "error": sc["last_error"], "manual": manual},
            })
            st["report_history"] = st["report_history"][-50:]
            break
        _save_state(data_dir, st)


def _now_iso_utc() -> str:
    return _dt.now(timezone.utc).isoformat()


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
        "timestamp": _now_iso_utc(),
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
        now_dt = _dt.now(timezone.utc)
        for t in items:
            due = str(t.get("sla_due_at") or "")
            breached = False
            if due and t.get("status") not in ("resolved", "closed"):
                try:
                    breached = now_dt > _dt.fromisoformat(due.replace("Z", "+00:00"))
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
    now_dt = _dt.now(timezone.utc)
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
                "at": _now_iso_utc(),
            })
        target["updated_at"] = _now_iso_utc()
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

# Config snapshots live in the shared config backup store (lannoc_config_backup), together with
# the NOC backups pulled from devices and the snapshots pasted on the Infra tab.

def _migrate_msp_config_backups(data_dir: Path) -> None:
    """One-time move of the MSP state file's config_backups into the shared store.

    The old entries stay in the state file, flagged as moved, and are never read again."""
    with _STATE_LOCK:
        st = _load_state(data_dir)
        baks = st.get("config_backups") or {}
        if not baks or st.get("config_backups_moved"):
            return
        moved = 0
        for dev_id, entry in baks.items():
            if not isinstance(entry, dict):
                continue
            new_baseline = ""
            for snap in entry.get("snapshots") or []:
                if not isinstance(snap, dict) or not str(snap.get("config_text") or "").strip():
                    continue
                res = _cfgstore.save_snapshot(
                    data_dir, dev_id, str(snap["config_text"]), ts=snap.get("captured_at"),
                    actor=str(snap.get("actor") or ""), note=str(snap.get("note") or ""), legacy_id=str(snap.get("id") or ""))
                if res.get("ok"):
                    moved += 1
                    if snap.get("id") and snap.get("id") == entry.get("baseline_id"):
                        new_baseline = res["file"]
            _cfgstore.update_device(data_dir, dev_id, label=entry.get("device_label"), vendor=entry.get("vendor"),
                                    ip=entry.get("ip"), baseline=new_baseline)
        st["config_backups_moved"] = True
        _save_state(data_dir, st)
    print(f"[config-backup] moved {moved} snapshot(s) from the MSP state file", flush=True)


_cfgstore.register_migration(_migrate_msp_config_backups)


def _baseline_of(dev: dict[str, Any], snaps_oldest_first: list[dict[str, Any]]) -> dict[str, Any] | None:
    """The accepted baseline, else the oldest snapshot (as before)."""
    if not snaps_oldest_first:
        return None
    return next((s for s in snaps_oldest_first if s["id"] == dev["baseline"]), snaps_oldest_first[0])


def _snap_out(s: dict[str, Any]) -> dict[str, Any]:
    return {"id": s["id"], "sha256": s.get("sha256", ""), "lines": s.get("lines", 0), "bytes": s["bytes"],
            "captured_at": s["ts"], "actor": s["actor"], "note": s["note"]}


def list_config_backups(data_dir: Path | str) -> dict[str, Any]:
    data_dir = Path(data_dir)
    out = []
    for dev in _cfgstore.list_devices(data_dir):
        snaps = list(reversed(_cfgstore.list_snapshots(data_dir, dev["deviceId"], with_hash=True)))
        latest = snaps[-1] if snaps else None
        baseline = _baseline_of(dev, snaps)
        out.append({
            "device_id": dev["deviceId"],
            "device_label": dev["label"],
            "vendor": dev["vendor"],
            "ip": dev["ip"],
            "baseline_id": baseline["id"] if baseline else "",
            "snapshot_count": len(snaps),
            "drifted": bool(latest and baseline and latest["sha256"] != baseline["sha256"]),
            "latest_at": latest["ts"] if latest else None,
            "latest_sha256": latest["sha256"] if latest else "",
            "snapshots": [_snap_out(s) for s in snaps[-15:]],
        })
    out.sort(key=lambda x: (not x["drifted"], x["device_label"].lower()))
    return {"ok": True, "devices": out}


def save_config_snapshot(data_dir: Path | str, body: dict[str, Any], actor: str = "admin") -> dict[str, Any]:
    data_dir = Path(data_dir)
    dev_id = str(body.get("device_id") or "").strip()[:80]
    cfg = str(body.get("config_text") or "")
    if not dev_id or not cfg.strip():
        return {"ok": False, "error": "device_id and config_text are required"}
    if not _cfgstore.device_dir_name(dev_id):
        return {"ok": False, "error": "device_id must contain letters or digits"}
    # Normalize line endings and cap size at 512 KB
    cfg = cfg.replace("\r\n", "\n")[:524288]
    before = list(reversed(_cfgstore.list_snapshots(data_dir, dev_id, with_hash=True)))
    base = _baseline_of(_cfgstore.get_device(data_dir, dev_id), before)
    res = _cfgstore.save_snapshot(data_dir, dev_id, cfg, actor=actor, note=str(body.get("note") or "").strip()[:200])
    if not res.get("ok"):
        return res
    _cfgstore.update_device(
        data_dir, dev_id,
        label=str(body.get("device_label") or "")[:120], vendor=str(body.get("vendor") or "")[:48],
        ip=str(body.get("ip") or "")[:64], baseline="" if before else res["file"])
    drifted = False
    diff_summary = ""
    if base and base["sha256"] != res["sha256"]:
        drifted = True
        diff_lines = _cfgstore.unified_diff(
            _cfgstore.read_snapshot(data_dir, dev_id, base["id"]) or "", cfg,
            f"baseline ({base['id']})", f"current ({res['file']})")
        diff_summary = "\n".join(diff_lines[:120])
    snap = {"id": res["file"], "sha256": res["sha256"], "lines": res["lines"], "bytes": res["bytes"],
            "captured_at": res["ts"], "actor": actor, "note": str(body.get("note") or "").strip()[:200]}
    return {"ok": True, "snapshot": snap, "drifted": drifted, "diff": diff_summary}


def get_config_diff(data_dir: Path | str, device_id: str, from_id: str = "", to_id: str = "") -> dict[str, Any]:
    data_dir = Path(data_dir)
    snaps = list(reversed(_cfgstore.list_snapshots(data_dir, device_id, with_hash=True)))
    if not snaps:
        return {"ok": False, "error": "No config snapshots found for device"}
    dev = _cfgstore.get_device(data_dir, device_id)
    want_from = _cfgstore.find_snapshot(data_dir, device_id, from_id) if from_id else ""
    want_to = _cfgstore.find_snapshot(data_dir, device_id, to_id) if to_id else ""
    s_from = next((s for s in snaps if s["id"] == want_from), None) or _baseline_of(dev, snaps)
    s_to = next((s for s in snaps if s["id"] == want_to), snaps[-1])
    diff_lines = _cfgstore.unified_diff(
        _cfgstore.read_snapshot(data_dir, device_id, s_from["id"]) or "",
        _cfgstore.read_snapshot(data_dir, device_id, s_to["id"]) or "",
        f"{s_from['id']} ({s_from['ts'][:19]})",
        f"{s_to['id']} ({s_to['ts'][:19]})",
    )
    added = sum(1 for ln in diff_lines if ln.startswith("+") and not ln.startswith("+++"))
    removed = sum(1 for ln in diff_lines if ln.startswith("-") and not ln.startswith("---"))
    return {
        "ok": True,
        "device_id": dev["deviceId"],
        "device_label": dev["label"],
        "from_id": s_from["id"],
        "to_id": s_to["id"],
        "drifted": s_from["sha256"] != s_to["sha256"],
        "added_lines": added,
        "removed_lines": removed,
        "diff": "\n".join(diff_lines[:400]),
    }


def accept_config_baseline(data_dir: Path | str, device_id: str, snapshot_id: str = "") -> dict[str, Any]:
    data_dir = Path(data_dir)
    snaps = _cfgstore.list_snapshots(data_dir, device_id)  # newest first
    if not snaps:
        return {"ok": False, "error": "Device not found"}
    target = _cfgstore.find_snapshot(data_dir, device_id, snapshot_id) or snaps[0]["id"]
    _cfgstore.update_device(data_dir, device_id, baseline=target)
    return {"ok": True, "device_id": device_id, "baseline_id": target}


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
            "updated_at": _now_iso_utc(),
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
        and (not cust_id or str(n.get("customer_id") or n.get("customer") or "") == cust_id)
        and (not site_filter or str(n.get("site") or n.get("building") or "").lower() == site_filter.lower())
    ]
    online_crit = sum(1 for n in crit_nodes if n.get("online", True))
    mw = [
        w for w in (maint_windows or [])
        if (not cust_id or w.get("customer_id") == cust_id)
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
        "generated_at": _now_iso_utc(),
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
        "generated_at": _now_iso_utc(),
        "confidence": confidence,
        "signals": signals,
        "impacted_count": len(offline_nodes) + len(offline_agents),
        "drifted_devices": drifted_devs,
        "summary": probable_cause,
        "suggested_script": remediation_script,
    }


# ── HTTP Router table (modules/core/lannoc_router.py) ────────────────────────
def _ticket_scope(req: Any, *customers: Any) -> tuple[bool, list[str] | None]:
    """(go on, the customers the caller's role is limited to or None). Answers 403 when one of these is not among them."""
    from lannoc_msp_fleet_data import customer_scope
    scope = customer_scope(req)
    if scope is None or all(str(c or "") in scope for c in customers):
        return True, scope
    req.send(403, {"ok": False, "error_key": "v63ErrScope", "error": "Your role is limited to some customers. It can only change what belongs to them."})
    return False, scope


def _ticket_customer(data_dir: Path | str, ticket_id: Any) -> str:
    rows = list_tickets(data_dir)["tickets"]
    return next((str(t.get("customer_id") or "") for t in rows if str(t.get("id") or "") == str(ticket_id or "")), "")


def route_v57_tickets_list(req: Any) -> None:
    res = list_tickets(req.data_dir, status=req.query("status").strip(), customer_id=req.query("customer_id").strip())
    _, scope = _ticket_scope(req)
    if scope is not None:
        res["tickets"] = [t for t in res["tickets"] if str(t.get("customer_id") or "") in scope]
    req.send(200, res)


def route_v57_tickets_create(req: Any) -> None:
    body = req.body(allow_empty=False)
    if _ticket_scope(req, body.get("customer_id"))[0]:
        req.send_result(create_ticket(req.data_dir, body))


def route_v57_tickets_update(req: Any) -> None:
    body = req.body(allow_empty=False)
    now = _ticket_customer(req.data_dir, body.get("id"))
    if _ticket_scope(req, now, body.get("customer_id", now))[0]:
        req.send_result(update_ticket(req.data_dir, body))


def route_v57_tickets_delete(req: Any) -> None:
    tid = str(req.body(allow_empty=False).get("id") or "")
    if _ticket_scope(req, _ticket_customer(req.data_dir, tid))[0]:
        req.send_result(delete_ticket(req.data_dir, tid))


def route_v57_tickets_psa_config(req: Any) -> None:
    req.send_result(save_psa_config(req.data_dir, req.body(allow_empty=False)))


def route_v57_status_pages_list(req: Any) -> None:
    req.send(200, list_status_pages(req.data_dir))


def route_v57_status_pages_save(req: Any) -> None:
    req.send_result(save_status_page(req.data_dir, req.body(allow_empty=False)))


def route_v57_status_pages_delete(req: Any) -> None:
    req.send_result(delete_status_page(req.data_dir, str(req.body(allow_empty=False).get("slug") or "")))


def route_v57_ai_correlate(req: Any) -> None:
    from lannoc_rmm_agent import list_rmm_agents
    ai_s = req.service("local_ai") or {}
    ag_list = list_rmm_agents(req.data_dir).get("agents") or []
    req.send(200, correlate_root_cause(
        req.data_dir,
        topology=req.topology(),
        rmm_agents=ag_list,
        ollama_url=str(ai_s.get("baseUrl") or ""),
        ollama_model=str(ai_s.get("model") or ""),
    ))


def _route_ticket_inbox(req: Any) -> None:
    """Tickets from a helpdesk system: no sign-in, but the inbound secret of the PSA settings."""
    secret = str(req.headers.get("X-PSA-Secret") or str(req.headers.get("Authorization") or "").replace("Bearer ", "")).strip()
    res = handle_psa_inbound_webhook(req.data_dir, secret, req.http._read_json_body(allow_empty=False) or {})
    req.send(int(res.pop("_status", 200 if res.get("ok") else 400)), res)


def public_status_page(data_dir: Path | str, slug: str, password: str, topology: dict[str, Any]) -> tuple[int, dict[str, Any]]:
    """(HTTP status, payload) of a public status page, for the JSON route and the /status/<slug> page in serve_map."""
    import lannoc_maintenance  # one store: running or starting within 7 days, banner on
    from lannoc_rmm_agent import list_rmm_agents
    res = build_status_page_payload(data_dir, slug, password=password, rmm_agents=(list_rmm_agents(data_dir).get("agents") or []),
                                    maint_windows=lannoc_maintenance.status_page_windows(data_dir), topology=topology)
    return int(res.pop("_status", 200 if res.get("ok") else 404)), res


def _route_public_status_page(req: Any) -> None:
    """No sign-in: the page is public, or has a password of its own (?pw= or X-Status-Password)."""
    slug = req.path[len("/api/v57/status-pages/"):].strip("/")
    req.send(*public_status_page(req.data_dir, slug, str(req.query("pw") or req.headers.get("X-Status-Password") or ""), req.topology()))


ROUTES = [
    ("GET", "/api/v57/tickets", route_v57_tickets_list, "psa_billing"),
    ("POST", "/api/v57/tickets/create", route_v57_tickets_create, "psa_billing"),
    ("POST", "/api/v57/tickets/update", route_v57_tickets_update, "psa_billing"),
    ("POST", "/api/v57/tickets/delete", route_v57_tickets_delete, "psa_billing"),
    ("POST", "/api/v57/tickets/psa-config", route_v57_tickets_psa_config, "psa_billing"),
    ("GET", "/api/v57/status-pages", route_v57_status_pages_list, "services_view"),
    ("POST", "/api/v57/status-pages/save", route_v57_status_pages_save, "services_view"),
    ("POST", "/api/v57/status-pages/delete", route_v57_status_pages_delete, "services_view"),
    ("POST", "/api/v57/ai/correlate", route_v57_ai_correlate, None),
    ("POST", "/api/v57/tickets/webhook-inbound", _route_ticket_inbox, None),
    ("GET", "/api/v57/status-pages/*", _route_public_status_page, None),
]
