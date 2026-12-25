"""Customer portal: a page per customer with its endpoints and tickets, behind its own password."""
from __future__ import annotations

import hashlib
import re
import secrets
import threading
import time
import urllib.parse
from pathlib import Path
from typing import Any

from lannoc_common import now_iso as _now_iso, read_json as _read_json, write_json as _write_json
from lannoc_rmm_endpoint_tools import _load_agents, last_check_in

_LOCK = threading.Lock()

# Wrong passwords per portal and caller: 10 within 15 minutes, then the portal stays closed to that caller until they are over.
_MAX_TRIES, _TRIES_SEC = 10, 900.0
_MIN_PASSWORD = 8
_TRIES: dict[tuple[str, str], list[float]] = {}


def _portals_path(data_dir: Path) -> Path:
    return data_dir / "customer_portals.json"


def _hash_pw(raw: str) -> str:
    salt = secrets.token_hex(8)
    dk = hashlib.pbkdf2_hmac("sha256", raw.encode("utf-8"), salt.encode("ascii"), 120_000).hex()
    return f"pbkdf2${salt}${dk}"


def _verify_pw(raw: str, stored: str) -> bool:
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
        new_pw = pw_raw if pw_raw != "__KEEP__" else ""
        if new_pw and len(new_pw) < _MIN_PASSWORD:
            return {"ok": False, "error": f"The password needs at least {_MIN_PASSWORD} characters: anyone who reaches this server can try it"}
        pw_hash = _hash_pw(new_pw) if new_pw else str(prev.get("password_hash") or "")
        cid = str(payload.get("customer_id") or prev.get("customer_id") or "").strip()
        if not cid:
            return {"ok": False, "error": "customer_id is required: a portal shows the endpoints and tickets of one customer"}
        if not pw_hash:
            return {"ok": False, "error": "A portal needs a password: it opens without a Z9 account"}
        if prev.get("customer_id") and prev["customer_id"] != cid and not new_pw:
            return {"ok": False, "error": "This portal belongs to another customer, who knows its password. Choose another slug or set a new password"}
        rec = {
            "slug": slug,
            "customer_id": cid,
            "brand_name": str(payload.get("brand_name") or payload.get("customer_name") or prev.get("brand_name") or slug).strip(),
            "brand_color": str(payload.get("brand_color") or prev.get("brand_color") or "#38bdf8").strip(),
            "enabled": payload.get("enabled", prev.get("enabled", True)) is True,
            "allow_ticket_submit": payload.get("allow_ticket_submit", prev.get("allow_ticket_submit", True)) is True,
            "password_hash": pw_hash,
            "updated_at": _now_iso(),
        }
        rows = [r for r in rows if isinstance(r, dict) and r.get("slug") != slug]
        rows.append(rec)
        _write_json(_portals_path(data_dir), rows)
    safe = {k: v for k, v in rec.items() if k != "password_hash"}
    safe["has_password"] = bool(rec["password_hash"])
    return {"ok": True, "portal": safe}


def _open_portal(data_dir: Path, slug: str, password: str, caller: str = "") -> tuple[dict[str, Any], dict[str, Any] | None]:
    """(portal, None) for the right password, otherwise ({}, refusal)."""
    rows = _read_json(_portals_path(data_dir), [])
    rec = next((r for r in (rows if isinstance(rows, list) else []) if isinstance(r, dict) and r.get("slug") == slug), None)
    if not rec or not rec.get("enabled") or not rec.get("customer_id"):
        return {}, {"ok": False, "error": "Customer portal not found or disabled"}
    if not password or not rec.get("password_hash"):  # older ones could be saved without a password
        return {}, {"ok": False, "auth_required": True, "error": "Portal password required"}
    key, now = (slug, caller), time.time()
    with _LOCK:
        tries = _TRIES[key] = [t for t in _TRIES.get(key, []) if now - t < _TRIES_SEC]
        if len(tries) >= _MAX_TRIES:
            return {}, {"ok": False, "too_many_tries": True, "error": "Too many wrong passwords. Try again in 15 minutes."}
        tries.append(now)  # counted before the check, so tries at the same moment count too
    if not _verify_pw(password, rec["password_hash"]):
        return {}, {"ok": False, "auth_required": True, "error": "Portal password required"}
    with _LOCK:
        _TRIES.pop(key, None)
    return rec, None


def get_customer_portal_data(data_dir: Path, slug: str, password: str = "", caller: str = "") -> dict[str, Any]:
    from lannoc_msp_ops import list_tickets
    rec, refusal = _open_portal(data_dir, slug, password, caller)
    if refusal:
        return refusal
    cid = str(rec["customer_id"])
    assets = [
        {"agent_id": a.get("agent_id"), "hostname": a.get("hostname"), "os": a.get("os"), **last_check_in(a)}
        for a in (_load_agents(data_dir).get("agents") or {}).values()
        if isinstance(a, dict) and not a.get("revoked") and str(a.get("customer_id") or "") == cid
    ]
    total = len(assets)
    online = sum(1 for a in assets if a["online"])
    up_to_date = sum(1 for a in assets if not a["pending_updates"])
    tickets = [{k: t.get(k) for k in ("id", "title", "description", "status", "priority", "created_at", "updated_at")}
               for t in list_tickets(data_dir, customer_id=cid).get("tickets") or []]
    return {
        "ok": True,
        "portal": {"slug": slug, "brand_name": rec["brand_name"], "brand_color": rec["brand_color"], "allow_ticket_submit": rec["allow_ticket_submit"]},
        "summary": {"asset_count": total, "online_count": online, "online_pct": round(online / total * 100.0, 1) if total else None,
                    "patch_compliance_pct": round(up_to_date / total * 100.0, 1) if total else None},
        "assets": assets,
        "tickets": tickets[:50],
    }


def submit_portal_ticket_hybrid(
    data_dir: Path,
    saved_settings: dict[str, Any],
    slug: str,
    payload: dict[str, Any],
    password: str = "",
    caller: str = "",
) -> dict[str, Any]:
    """Stores the ticket in Z9 and, when an outside helpdesk is set up, sends it there too."""
    rec, refusal = _open_portal(data_dir, slug, password, caller)
    if refusal:
        return refusal
    if not rec.get("allow_ticket_submit"):
        return {"ok": False, "error": "Ticket submission is disabled for this portal"}
    subj = str(payload.get("subject") or "").strip()
    desc = str(payload.get("description") or "").strip()
    if not subj:
        return {"ok": False, "error": "Ticket subject is required"}
    prio = str(payload.get("priority") or "medium").strip().lower()

    from lannoc_branding_psa import create_psa_ticket
    from lannoc_msp_ops import create_ticket
    title = f"[{rec['brand_name']}] {subj}"
    try:
        res = create_ticket(data_dir, {
            "title": title, "description": desc, "priority": prio, "customer_id": rec["customer_id"],
            "customer_name": rec["brand_name"], "source": "customer_portal",
        }, actor=f"portal:{slug}")
    except OSError as exc:
        res = {"ok": False, "error": f"The ticket could not be saved: {exc}"}
    if not res.get("ok"):
        return res

    psa_ok = None
    if (saved_settings.get("v48Ticketing") or {}).get("enabled"):
        try:
            psa_ok = bool(create_psa_ticket(saved_settings, data_dir, title, desc, priority=prio, source="customer_portal").get("ok"))
        except Exception:
            psa_ok = False
    return {"ok": True, "ticket": res["ticket"], "psa_synced": psa_ok}



def _route_list(req: Any) -> None:
    from lannoc_msp_fleet_data import customer_scope
    res, scope = list_customer_portals(req.data_dir), customer_scope(req)
    if scope is not None:  # a role limited to some customers
        res["portals"] = [p for p in res["portals"] if p.get("customer_id") in scope]
    req.send(200, res)


def _route_save(req: Any) -> None:
    req.send_result(save_customer_portal(req.data_dir, req.body()))


def _password(req: Any, body: dict[str, Any] | None = None) -> str:
    """The X-Portal-Password header or the body; the address (?password=) still works, but ends up in logs."""
    return str(req.headers.get("X-Portal-Password") or (body or {}).get("password") or req.query("password"))


def _answer(req: Any, res: dict[str, Any], fail_status: int) -> None:
    req.send_result(res, 429 if res.get("too_many_tries") else fail_status)


def _route_view(req: Any) -> None:
    slug = urllib.parse.unquote(req.path[len("/api/v60/portal/"):]).strip("/")
    _answer(req, get_customer_portal_data(req.data_dir, slug, password=_password(req), caller=req.http.client_address[0]), 403)


def _route_ticket(req: Any) -> None:
    if not req.path.endswith("/ticket"):
        req.send(404, {"ok": False, "error": "Unknown endpoint"})
        return
    slug = urllib.parse.unquote(req.path[len("/api/v60/portal/"):-len("/ticket")]).strip("/")
    body = req.body()
    _answer(req, submit_portal_ticket_hybrid(req.data_dir, req.settings(), slug, body, password=_password(req, body), caller=req.http.client_address[0]), 400)


ROUTES = [
    ("GET", "/api/v60/portals",      _route_list, "portal"),
    ("POST", "/api/v60/portals/save", _route_save, "portal"),
    ("GET", "/api/v60/portal/*",     _route_view, "portal"),
    ("POST", "/api/v60/portal/*",     _route_ticket, "portal"),
]
