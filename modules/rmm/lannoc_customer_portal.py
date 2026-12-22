"""Customer portal: a page per customer with its endpoints and tickets, behind its own password."""
from __future__ import annotations

import hashlib
import re
import secrets
import threading
import urllib.parse
from pathlib import Path
from typing import Any

from lannoc_common import now_iso as _now_iso, read_json as _read_json, write_json as _write_json

_LOCK = threading.Lock()


def _portals_path(data_dir: Path) -> Path:
    return data_dir / "customer_portals.json"


def _hash_pw(raw: str) -> str:
    salt = secrets.token_hex(8)
    dk = hashlib.pbkdf2_hmac("sha256", raw.encode("utf-8"), salt.encode("ascii"), 120_000).hex()
    return f"pbkdf2${salt}${dk}"


def _verify_pw(raw: str, stored: str) -> bool:
    if not stored:
        return True
    parts = stored.split("$")
    if len(parts) != 3 or parts[0] != "pbkdf2":
        return False
    dk = hashlib.pbkdf2_hmac("sha256", raw.encode("utf-8"), parts[1].encode("ascii"), 120_000).hex()
    return secrets.compare_digest(dk, parts[2])


def list_customer_portals(data_dir: Path) -> dict[str, Any]:
    rows = _read_json(_portals_path(data_dir), [])
    safe = []
    for r in rows if isinstance(rows, list) else []:
        if not isinstance(r, dict):
            continue
        item = {k: v for k, v in r.items() if k != "password_hash"}
        item["has_password"] = bool(r.get("password_hash"))
        safe.append(item)
    return {"ok": True, "portals": safe}


def save_customer_portal(data_dir: Path, payload: dict[str, Any]) -> dict[str, Any]:
    slug = re.sub(r"[^a-z0-9-]+", "-", str(payload.get("slug") or payload.get("customer_name") or "").strip().lower()).strip("-")
    if not slug:
        return {"ok": False, "error": "Portal slug is required"}
    with _LOCK:
        rows = _read_json(_portals_path(data_dir), [])
        if not isinstance(rows, list):
            rows = []
        prev = next((r for r in rows if isinstance(r, dict) and r.get("slug") == slug), {})
        pw_raw = str(payload.get("password") or "")
        pw_hash = _hash_pw(pw_raw) if (pw_raw and pw_raw != "__KEEP__") else str(prev.get("password_hash") or "")
        rec = {
            "slug": slug,
            "customer_id": str(payload.get("customer_id") or prev.get("customer_id") or "").strip(),
            "brand_name": str(payload.get("brand_name") or payload.get("customer_name") or slug).strip(),
            "brand_color": str(payload.get("brand_color") or "#38bdf8").strip(),
            "enabled": bool(payload.get("enabled", True)),
            "allow_ticket_submit": bool(payload.get("allow_ticket_submit", True)),
            "password_hash": pw_hash,
            "updated_at": _now_iso(),
        }
        rows = [r for r in rows if isinstance(r, dict) and r.get("slug") != slug]
        rows.append(rec)
        _write_json(_portals_path(data_dir), rows)
    safe = {k: v for k, v in rec.items() if k != "password_hash"}
    safe["has_password"] = bool(rec["password_hash"])
    return {"ok": True, "portal": safe}


def get_customer_portal_data(data_dir: Path, slug: str, password: str = "") -> dict[str, Any]:
    rows = _read_json(_portals_path(data_dir), [])
    rec = next((r for r in rows if isinstance(r, dict) and r.get("slug") == slug), None)
    if not rec or not rec.get("enabled"):
        return {"ok": False, "error": "Customer portal not found or disabled"}
    if rec.get("password_hash") and not _verify_pw(password, rec["password_hash"]):
        return {"ok": False, "auth_required": True, "error": "Portal password required"}

    cid = str(rec.get("customer_id") or "")
    agents_store = _read_json(data_dir / "rmm_agents.json", {"agents": {}})
    all_agents = list((agents_store.get("agents") or {}).values()) if isinstance(agents_store, dict) else []
    scoped_agents = [
        {
            "agent_id": a.get("agent_id"),
            "hostname": a.get("hostname"),
            "os": a.get("os"),
            "online": bool(a.get("online")),
            "pending_updates": len(a.get("available_updates") or []),
            "bitlocker_active": a.get("bitlocker_active"),
            "av_active": a.get("av_active"),
        }
        for a in all_agents
        if isinstance(a, dict) and (not cid or str(a.get("customer_id") or "") == cid)
    ]
    total_a = len(scoped_agents)
    up_to_date = sum(1 for a in scoped_agents if (a.get("pending_updates") or 0) == 0)
    patch_pct = round((up_to_date / total_a) * 100.0, 1) if total_a else 100.0
    online_a = sum(1 for a in scoped_agents if a.get("online"))
    uptime_pct = round((online_a / total_a) * 100.0, 1) if total_a else 100.0

    tickets_raw = _read_json(data_dir / "tickets_v57.json", [])
    scoped_tickets = [
        t for t in (tickets_raw if isinstance(tickets_raw, list) else [])
        if isinstance(t, dict) and (not cid or str(t.get("customer_id") or "") == cid or str(t.get("portal_slug") or "") == slug)
    ]
    return {
        "ok": True,
        "portal": {"slug": slug, "brand_name": rec["brand_name"], "brand_color": rec["brand_color"], "allow_ticket_submit": rec["allow_ticket_submit"]},
        "summary": {"asset_count": total_a, "online_count": online_a, "uptime_pct": uptime_pct, "patch_compliance_pct": patch_pct},
        "assets": scoped_agents,
        "tickets": list(reversed(scoped_tickets[-50:])),
    }


def submit_portal_ticket_hybrid(
    data_dir: Path,
    saved_settings: dict[str, Any],
    slug: str,
    payload: dict[str, Any],
) -> dict[str, Any]:
    """Hybrid ticket submit: forwards to external PSA when configured, and always tracks in Ticketing Lite (plus optional ITIL change-request link)."""
    rows = _read_json(_portals_path(data_dir), [])
    rec = next((r for r in rows if isinstance(r, dict) and r.get("slug") == slug), None)
    if not rec or not rec.get("enabled") or not rec.get("allow_ticket_submit"):
        return {"ok": False, "error": "Ticket submission is disabled for this portal"}
    subj = str(payload.get("subject") or "").strip()
    desc = str(payload.get("description") or "").strip()
    if not subj:
        return {"ok": False, "error": "Ticket subject is required"}
    prio = str(payload.get("priority") or "medium").strip().lower()
    kind = str(payload.get("kind") or "incident").strip().lower()  # incident | change_request

    lite_res = None
    try:
        from lannoc_msp import create_ticket as _create_lite  # type: ignore
        lite_res = _create_lite(data_dir, {
            "subject": f"[{rec['brand_name']}] {subj}",
            "description": desc,
            "priority": prio,
            "customer_id": rec.get("customer_id") or "",
            "portal_slug": slug,
            "kind": kind,
            "source": "customer_portal",
        })
    except Exception:
        pass

    psa_res = None
    try:
        from lannoc_msp import create_psa_ticket as _create_psa  # type: ignore
        if (saved_settings.get("helpdesk") or {}).get("enabled") or (saved_settings.get("psa") or {}).get("enabled"):
            psa_res = _create_psa(saved_settings, data_dir, f"[{rec['brand_name']}] {subj}", desc, priority=prio, source="customer_portal")
    except Exception:
        pass

    return {
        "ok": True,
        "routed": "hybrid_psa_and_lite" if psa_res else "ticketing_lite",
        "ticket": (lite_res or {}).get("ticket") or (psa_res or {}).get("ticket") or {"subject": subj, "priority": prio},
        "psa_synced": bool(psa_res and psa_res.get("ok")),
    }


def _route_list(req: Any) -> None:
    req.send(200, list_customer_portals(req.data_dir))


def _route_save(req: Any) -> None:
    req.send_result(save_customer_portal(req.data_dir, req.body()))


def _route_view(req: Any) -> None:
    slug = urllib.parse.unquote(req.path[len("/api/v60/portal/"):]).strip("/")
    req.send_result(get_customer_portal_data(req.data_dir, slug, password=req.query("password")), 403)


def _route_ticket(req: Any) -> None:
    if not req.path.endswith("/ticket"):
        req.send(404, {"ok": False, "error": "Unknown endpoint"})
        return
    slug = urllib.parse.unquote(req.path[len("/api/v60/portal/"):-len("/ticket")]).strip("/")
    req.send_result(submit_portal_ticket_hybrid(req.data_dir, req.settings(), slug, req.body()))


ROUTES = [
    ("GET", "/api/v60/portals",      _route_list, "portal"),
    ("POST", "/api/v60/portals/save", _route_save, "portal"),
    ("GET", "/api/v60/portal/*",     _route_view, "portal"),
    ("POST", "/api/v60/portal/*",     _route_ticket, "portal"),
]
