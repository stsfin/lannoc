"""Status pages for customers (/api/v57/status-pages*): public or behind a password."""
from __future__ import annotations

import hashlib
import hmac
import html as _html
import re
import secrets
import time
from pathlib import Path
from typing import Any

from z9_common import one_caller
from z9_enterprise_store import _load_state, _now_iso_utc, _save_state, _STATE_LOCK
from z9_page_text import html_lang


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
            "customer_id": str(body.get("customer_id") if "customer_id" in body else cur.get("customer_id") or "").strip()[:64],
            "site": str(body.get("site") if "site" in body else cur.get("site") or "").strip()[:80],
            "title": str(body.get("title") or cur.get("title") or raw_slug.title()).strip()[:120],
            "subtitle": str(body.get("subtitle") or cur.get("subtitle") or "Live Infrastructure & Service Status").strip()[:200],
            "enabled": bool(body.get("enabled", True)),
            "password_hash": pw_hash,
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
        if (not cust_id or w.get("customer_id") == cust_id or str(w.get("scope_type") or "").lower() == "all")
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
            {"name": a.get("hostname") or a.get("agent_id"), "site": a.get("site") or "", "status": "operational" if a.get("online") else "outage"}
            for a in agents[:60]
        ],
        "incidents": open_tickets,
        "maintenance_windows": [{k: w.get(k) for k in ("name", "start_iso", "duration_min", "active_now")} for w in mw[:10]] if sp.get("show_maintenance") else [],
    }


_SP_KEYS: dict[str, tuple[str, str]] = {
    "op": ("spOp", "All Systems Operational"),
    "deg": ("spDeg", "Partial Degradation"),
    "out": ("spOut", "Service Outage"),
    "pw_msg": ("spPwMsg", "This status page is password-protected."),
    "pw_ph": ("spPwPh", "Enter status page password"),
    "pw_btn": ("spPwBtn", "Unlock Status Page"),
    "ep": ("spEp", "Monitored Endpoints"),
    "ep_none": ("spEpNone", "No monitored endpoints assigned yet."),
    "inc": ("spInc", "Active Incidents"),
    "inc_none": ("spIncNone", "No active incidents."),
    "mw": ("spMw", "Scheduled Maintenance"),
    "mw_none": ("spMwNone", "No upcoming maintenance windows."),
    "powered": ("spPowered", "Powered by"),
    "updated": ("spUpdated", "Updated"),
    "state_operational": ("spStateOp", "Operational"),
    "state_outage": ("spStateOut", "Outage"),
    "state_open": ("spStateOpen", "Open"),
    "state_in_progress": ("spStateInProg", "In Progress"),
    "state_resolved": ("spStateResolved", "Resolved"),
    "state_closed": ("spStateClosed", "Closed"),
}


def _pick_lang(accept_language: str) -> tuple[str, dict[str, str]]:
    from z9_page_text import pick_lang, ui_text
    code = pick_lang(accept_language)
    return code, {k: ui_text(code, ui_k, fb) for k, (ui_k, fb) in _SP_KEYS.items()}


def _state_label(tr: dict[str, str], raw_state: str) -> str:
    key = "state_" + str(raw_state or "").strip().lower().replace("-", "_").replace(" ", "_")
    return tr.get(key) or str(raw_state or "").upper()


def render_status_page_html(payload: dict[str, Any], brand_name: str = "Z9 Control Center", accept_language: str = "") -> str:
    lang, tr = _pick_lang(accept_language)
    if payload.get("password_required"):
        title = _html.escape(str(payload.get("title") or brand_name))
        msg = _html.escape(str(payload.get("message") or tr["pw_msg"]))
        return f"""<!doctype html><html {html_lang(lang)}><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>{title}</title>
<style>body{{margin:0;background:#0b1220;color:#e2e8f0;font-family:system-ui,sans-serif;display:flex;min-height:100vh;align-items:center;justify-content:center}}
.card{{background:#111c32;border:1px solid #1e293b;border-radius:12px;padding:28px;max-width:360px;width:90%}}
input{{width:100%;box-sizing:border-box;padding:10px;border-radius:8px;border:1px solid #334155;background:#0f172a;color:#fff;margin:10px 0}}
button{{width:100%;padding:10px;border-radius:8px;border:0;background:#0284c7;color:#fff;font-weight:600;cursor:pointer}}</style></head>
<body><form class="card" method="POST"><h2 style="margin:0 0 6px">{title}</h2><p style="color:#94a3b8;font-size:13px;margin:0 0 12px">{msg}</p>
<input type="password" name="pw" placeholder="{_html.escape(tr['pw_ph'])}" required autofocus><button type="submit">{_html.escape(tr['pw_btn'])}</button></form></body></html>"""

    st_map = {"operational": ("#10b981", tr["op"]), "degraded": ("#f59e0b", tr["deg"]), "outage": ("#ef4444", tr["out"])}
    col, st_lbl = st_map.get(payload.get("overall_status") or "operational", ("#10b981", tr["op"]))
    title = _html.escape(str(payload.get("title") or brand_name))
    sub = _html.escape(str(payload.get("subtitle") or ""))
    notice = _html.escape(str(payload.get("custom_notice") or ""))
    comps_html = "".join(
        f"<div class='row'><span>{_html.escape(c['name'])} <small style='color:#64748b'>{_html.escape(c.get('site',''))}</small></span>"
        f"<span style='color:{'#10b981' if c['status']=='operational' else '#ef4444'};font-weight:600'>{_html.escape(_state_label(tr, c['status']))}</span></div>"
        for c in (payload.get("components") or [])
    ) or f"<div class='row' style='color:#64748b'>{_html.escape(tr['ep_none'])}</div>"
    inc_html = "".join(
        f"<div class='row'><span><b>{_html.escape(i['id'])}</b> {_html.escape(i['title'])}</span><span style='color:#f59e0b'>{_html.escape(_state_label(tr, i['status']))}</span></div>"
        for i in (payload.get("incidents") or [])
    ) or f"<div class='row' style='color:#64748b'>{_html.escape(tr['inc_none'])}</div>"
    mw_html = "".join(
        f"<div class='row'><span>{_html.escape(w.get('name','Maintenance'))}</span><span style='color:#38bdf8'>{_html.escape(str(w.get('start_iso',''))[:16])}</span></div>"
        for w in (payload.get("maintenance_windows") or [])
    ) or f"<div class='row' style='color:#64748b'>{_html.escape(tr['mw_none'])}</div>"

    return f"""<!doctype html><html {html_lang(lang)}><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>{title}</title>
<style>body{{margin:0;background:#0b1220;color:#e2e8f0;font-family:system-ui,sans-serif;padding:28px 16px}}
.wrap{{max-width:780px;margin:0 auto}}.banner{{background:{col}22;border:1px solid {col};border-radius:10px;padding:16px 20px;margin:18px 0;font-weight:700;color:{col}}}
.box{{background:#111c32;border:1px solid #1e293b;border-radius:10px;padding:16px;margin-bottom:16px}}
.row{{display:flex;justify-content:space-between;padding:8px 0;border-bottom:1px solid #1e293b;font-size:14px}}.row:last-child{{border-bottom:0}}</style></head>
<body><div class="wrap"><h1 style="margin:0">{title}</h1><div style="color:#94a3b8;font-size:14px;margin-top:4px">{sub}</div>
<div class="banner">{_html.escape(st_lbl)}</div>{f'<div class="box" style="border-color:#38bdf8">{notice}</div>' if notice else ''}
<div class="box"><h3 style="margin:0 0 10px">{_html.escape(tr['ep'])}</h3>{comps_html}</div>
<div class="box"><h3 style="margin:0 0 10px">{_html.escape(tr['inc'])}</h3>{inc_html}</div>
<div class="box"><h3 style="margin:0 0 10px">{_html.escape(tr['mw'])}</h3>{mw_html}</div>
<div style="color:#64748b;font-size:12px;text-align:center">{_html.escape(tr['powered'])} {_html.escape(brand_name)} · {_html.escape(tr['updated'])} {_html.escape(str(payload.get('generated_at',''))[:19])} UTC</div></div></body></html>"""


def route_v57_status_pages_list(req: Any) -> None:
    from z9_msp_fleet_data import customer_scope
    from z9_rmm_roles import in_scope
    res, scope = list_status_pages(req.data_dir), customer_scope(req)
    if scope is not None:
        res["pages"] = [p for p in res["pages"] if in_scope(scope, p.get("customer_id"), p.get("site"))]
    req.send(200, res)


def route_v57_status_pages_save(req: Any) -> None:
    req.send_result(save_status_page(req.data_dir, req.body(allow_empty=False)))


def route_v57_status_pages_delete(req: Any) -> None:
    req.send_result(delete_status_page(req.data_dir, str(req.body(allow_empty=False).get("slug") or "")))


_GUESS_MAX, _GUESS_SEC = 10, 900
_guesses: dict[tuple[str, str], list[float]] = {}


def public_status_page(data_dir: Path | str, slug: str, password: str, topology: dict[str, Any], client: str = "") -> tuple[int, dict[str, Any]]:
    """(HTTP status, payload) of a public status page, for the JSON route and the /status/<slug> page in serve_map.
    Ten wrong passwords from one address lock that page for the address for up to 15 minutes."""
    who, now = (slug, one_caller(client)), time.monotonic()
    with _STATE_LOCK:
        wrong = [t for t in _guesses.get(who, []) if now - t < _GUESS_SEC]
    if password and len(wrong) >= _GUESS_MAX:
        text = "Too many wrong passwords. Try again in 15 minutes."
        return 429, {"ok": False, "password_required": True, "error": text, "message": text}
    import z9_maintenance  # one store: running or starting within 7 days, banner on
    from z9_rmm_agent import list_rmm_agents
    res = build_status_page_payload(data_dir, slug, password=password, rmm_agents=(list_rmm_agents(data_dir).get("agents") or []),
                                    maint_windows=z9_maintenance.status_page_windows(data_dir), topology=topology)
    if password and res.get("password_required"):
        with _STATE_LOCK:
            if len(_guesses) > 2000:
                _guesses.clear()
            _guesses[who] = [*wrong, now]
        res["message"] = "Wrong password."
    return int(res.pop("_status", 200 if res.get("ok") else 404)), res


def _route_public_status_page(req: Any) -> None:
    """No sign-in: the page is public, or has a password of its own (?pw= or X-Status-Password)."""
    slug = req.path[len("/api/v57/status-pages/"):].strip("/")
    req.send(*public_status_page(req.data_dir, slug, str(req.query("pw") or req.headers.get("X-Status-Password") or ""), req.topology(),
                                  client=str((req.http.client_address or ("",))[0])))


# HTTP routes (modules/core/z9_router.py)
ROUTES = [
    ("GET", "/api/v57/status-pages", route_v57_status_pages_list, "services_view"),
    ("POST", "/api/v57/status-pages/save", route_v57_status_pages_save, "services_view"),
    ("POST", "/api/v57/status-pages/delete", route_v57_status_pages_delete, "services_view"),
    ("GET", "/api/v57/status-pages/*", _route_public_status_page, "services_view"),
]
