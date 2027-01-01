"""Customer portal: a page per customer with its endpoints and tickets, behind its own password."""
from __future__ import annotations

import hashlib
import html as _html
import re
import secrets
import threading
import time
import urllib.parse
from pathlib import Path
from typing import Any

from z9_common import now_iso as _now_iso, one_caller, read_json as _read_json, write_json as _write_json
from z9_page_text import html_lang
from z9_rmm_endpoint_tools import _audit, _load_agents, last_check_in

_PORTAL_KEYS: dict[str, tuple[str, str]] = {
    "title": ("cpTitle", "Customer Portal"),
    "pw_req": ("cpPwReq", "Portal password required"),
    "pw_ph": ("cpPwPh", "Password"),
    "sign_in": ("cpSignIn", "Sign In"),
    "endpoints": ("cpEndpoints", "Managed Endpoints"),
    "online": ("cpOnline", "Online"),
    "offline": ("cpOffline", "Offline"),
    "patched": ("cpPatched", "Patch Compliance"),
    "tickets": ("cpTickets", "Support Tickets"),
    "invoices": ("cpInvoices", "Invoices"),
    "empty": ("cpEmpty", "None"),
    "new_ticket": ("cpNewTicket", "New Support Ticket"),
    "ticket_subj_ph": ("cpTicketSubjPh", "Subject"),
    "ticket_desc_ph": ("cpTicketDescPh", "Describe the issue…"),
    "prio_low": ("cpTicketPrioLow", "Low"),
    "prio_medium": ("cpTicketPrioMed", "Medium"),
    "prio_high": ("cpTicketPrioHigh", "High"),
    "ticket_submit": ("cpTicketSubmit", "Submit Ticket"),
    "ticket_sent": ("cpTicketSent", "Ticket submitted."),
    "ticket_failed": ("cpTicketFailed", "The ticket could not be sent. Try again later."),
    "too_many": ("cpTooMany", "Too many wrong passwords. Try again in 15 minutes."),
    "state_open": ("spStateOpen", "Open"),
    "state_in_progress": ("spStateInProg", "In Progress"),
    "state_pending": ("dnsCtlStPending", "Pending"),
    "state_resolved": ("spStateResolved", "Resolved"),
    "state_closed": ("spStateClosed", "Closed"),
    "inv_paid": ("cpInvPaid", "Paid"),
    "inv_sent": ("cpInvSent", "Sent"),
    "inv_overdue": ("cpInvOverdue", "Overdue"),
    "kb": ("kbTitle", "Knowledge Base"),
}


def _pick_portal_lang(accept_language: str) -> str:
    from z9_page_text import pick_lang
    return pick_lang(accept_language)


def _portal_labels(lang: str) -> dict[str, str]:
    from z9_page_text import ui_text
    return {k: ui_text(lang, ui_k, fb) for k, (ui_k, fb) in _PORTAL_KEYS.items()}


def _portal_state_label(labels: dict[str, str], prefix: str, raw: str) -> str:
    key = prefix + str(raw or "").strip().lower().replace("-", "_").replace(" ", "_")
    return labels.get(key) or str(raw or "")

_LOCK = threading.Lock()

# Wrong passwords per portal and caller: 10 within 15 minutes, then the portal stays closed to that caller until they are over.
_MAX_TRIES, _TRIES_SEC = 10, 900.0
_MIN_PASSWORD = 8
_TRIES: dict[tuple[str, str], list[float]] = {}
_SESSION_SEC = 3600.0
_SESSIONS: dict[str, dict[str, Any]] = {}  # an opened page: its form signs in with this, so the password never stands in the page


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


def _slug(raw: Any) -> str:
    return re.sub(r"[^a-z0-9-]+", "-", str(raw or "").strip().lower()).strip("-")


_NOT_YOURS = {"ok": False, "error_key": "commonErrScope", "error": "Your role is limited to some customers. It can only change what belongs to them."}


def save_customer_portal(data_dir: Path, payload: dict[str, Any], scope: list[str] | None = None) -> dict[str, Any]:
    """scope: the customers the caller is limited to. Both the portal's customer until now and the new one have to be among them."""
    slug = _slug(payload.get("slug") or payload.get("customer_name"))
    if not slug:
        return {"ok": False, "error_key": "errFillFields", "error": "Portal slug is required"}
    with _LOCK:
        rows = _read_json(_portals_path(data_dir), [])
        if not isinstance(rows, list):
            rows = []
        prev = next((r for r in rows if isinstance(r, dict) and r.get("slug") == slug), {})
        if scope is not None and prev and str(prev.get("customer_id") or "") not in scope:
            return dict(_NOT_YOURS)
        pw_raw = str(payload.get("password") or "")
        new_pw = pw_raw if pw_raw != "__KEEP__" else ""
        if new_pw and len(new_pw) < _MIN_PASSWORD:
            return {"ok": False, "error_key": "cpErrPw", "error_params": {"n": _MIN_PASSWORD}, "error": f"The password needs at least {_MIN_PASSWORD} characters: anyone who reaches this server can try it"}
        pw_hash = _hash_pw(new_pw) if new_pw else str(prev.get("password_hash") or "")
        cid = str(payload.get("customer_id") or prev.get("customer_id") or "").strip()
        if scope is not None and cid not in scope:
            return dict(_NOT_YOURS)
        if not cid:
            return {"ok": False, "error_key": "errFillFields", "error": "customer_id is required: a portal shows the endpoints and tickets of one customer"}
        if not pw_hash:
            return {"ok": False, "error_key": "cpErrPw", "error_params": {"n": _MIN_PASSWORD}, "error": "A portal needs a password: it opens without a Z9 account"}
        if prev.get("customer_id") and prev["customer_id"] != cid and not new_pw:
            return {"ok": False, "error_key": "cpErrOtherCust", "error": "This portal belongs to another customer, who knows its password. Choose another slug or set a new password"}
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


def _start_session(rec: dict[str, Any], token: str) -> str:
    sid, now = secrets.token_urlsafe(24), time.time()
    with _LOCK:
        for old in [k for k, s in _SESSIONS.items() if s["until"] < now]:
            del _SESSIONS[old]
        _SESSIONS[sid] = {"slug": rec["slug"], "password_hash": rec.get("password_hash"), "token": token, "until": now + _SESSION_SEC, "sent": set()}
    return sid


def _open_portal(data_dir: Path, slug: str, password: str, caller: str = "", token: str = "", session: str = "") -> tuple[dict[str, Any], dict[str, Any] | None]:
    """(portal, None) for the right password, a valid v56 customer portal token or a page opened with one of them, otherwise ({}, refusal)."""
    rows = _read_json(_portals_path(data_dir), [])
    rec = next((r for r in (rows if isinstance(rows, list) else []) if isinstance(r, dict) and r.get("slug") == slug), None)
    if not rec or not rec.get("enabled") or not rec.get("customer_id"):
        return {}, {"ok": False, "error": "Customer portal not found or disabled"}
    with _LOCK:
        s = _SESSIONS.get(session)
    if s and s["slug"] == slug and s["until"] > time.time() and s["password_hash"] == rec.get("password_hash"):  # a new password ends it
        if not s["token"]:
            return rec, None
        token = s["token"]  # may have been revoked since
    if token:
        from z9_portal_access import authenticate_portal_token
        pt = authenticate_portal_token(data_dir, token)
        if pt and str(pt.get("customer_id") or "") == str(rec["customer_id"]):
            return rec, None
    if not password or not rec.get("password_hash"):  # older ones could be saved without a password
        return {}, {"ok": False, "auth_required": True, "error": "Portal password required"}
    key, now = (slug, one_caller(caller)), time.time()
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


def get_customer_portal_data(data_dir: Path, slug: str, password: str = "", caller: str = "", token: str = "", accept_language: str = "", session: str = "") -> dict[str, Any]:
    from z9_tickets import list_tickets
    rec, refusal = _open_portal(data_dir, slug, password, caller, token=token, session=session)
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
    import z9_psa_billing as _psa
    from z9_runbook_wiki import list_customer_kb, shown
    invoices = [{"id": i.get("id"), "number": i.get("number") or i.get("id"), "total": i.get("total") or i.get("subtotal"), "currency": i.get("currency"),
                 "status": i.get("status"), "issued_at": i.get("issued_at")}
                for i in _psa.get_psa_summary(data_dir).get("invoices") or [] if str(i.get("customer_id") or "") == cid and i.get("status") != "draft"]
    kb_articles = [shown(a, lambda im, aid=a["id"]: f"/portal/{urllib.parse.quote(slug)}/kb-image/{aid}/{im}") for a in list_customer_kb(data_dir, cid)]
    lang = _pick_portal_lang(accept_language)
    return {
        "ok": True,
        "lang": lang,
        "labels": _portal_labels(lang),
        "portal": {"slug": slug, "brand_name": rec["brand_name"], "brand_color": rec["brand_color"], "allow_ticket_submit": rec["allow_ticket_submit"]},
        "summary": {"asset_count": total, "online_count": online, "online_pct": round(online / total * 100.0, 1) if total else None,
                    "patch_compliance_pct": round(up_to_date / total * 100.0, 1) if total else None},
        "assets": assets,
        "tickets": tickets[:50],
        "invoices": invoices[:50],
        "kb_articles": kb_articles,
    }


def render_customer_portal_html(
    res: dict[str, Any],
    slug: str,
    accept_language: str = "",
    session: str = "",
    notice: str = "",
    notice_error: bool = False,
) -> str:
    lang = _pick_portal_lang(accept_language)
    L = _portal_labels(lang)
    if not res.get("ok"):
        if res.get("auth_required"):
            return (
                f"<!doctype html><html {html_lang(lang)}><head><meta charset='utf-8'/><meta name='viewport' content='width=device-width,initial-scale=1'/>"
                f"<title>{_html.escape(L['title'])}</title>"
                "<style>body{margin:0;background:#0b1120;color:#e2e8f0;font-family:system-ui,sans-serif;display:flex;align-items:center;justify-content:center;min-height:100vh}"
                ".box{background:#111827;border:1px solid #1f2937;border-radius:12px;padding:24px;width:min(360px,92vw)}input,button{width:100%;padding:10px;border-radius:8px;box-sizing:border-box;margin-top:10px}"
                "input{background:#0b1120;color:#e2e8f0;border:1px solid #334155}button{background:#0284c7;color:#fff;border:none;font-weight:600;cursor:pointer}</style></head><body>"
                f"<form class='box' method='POST' action='/portal/{_html.escape(urllib.parse.quote(slug))}'>"
                f"<h2 style='margin:0 0 8px'>{_html.escape(L['title'])}</h2><p style='margin:0;font-size:13px;color:#94a3b8'>{_html.escape(L['pw_req'])}</p>"
                f"<input type='password' name='password' required placeholder='{_html.escape(L['pw_ph'])}' autofocus/>"
                f"<button type='submit'>{_html.escape(L['sign_in'])}</button></form></body></html>"
            )
        return f"<!doctype html><html {html_lang(lang)}><meta charset='utf-8'/><body><p>{_html.escape(L['too_many'] if res.get('too_many_tries') else str(res.get('error') or 'Error'))}</p></body></html>"
    p = res.get("portal") or {}
    s = res.get("summary") or {}
    brand = _html.escape(str(p.get("brand_name") or L["title"]))
    color = _html.escape(str(p.get("brand_color") or "#38bdf8"))
    ep_rows = "".join(
        f"<tr><td>{_html.escape(str(a.get('hostname') or a.get('agent_id')))}</td><td>{_html.escape(str(a.get('os') or '—'))}</td>"
        f"<td style='color:{'#34d399' if a.get('online') else '#f87171'}'>{_html.escape(L['online'] if a.get('online') else L['offline'])}</td></tr>"
        for a in (res.get("assets") or [])
    ) or f"<tr><td colspan='3'>{_html.escape(L['empty'])}</td></tr>"
    tkt_rows = "".join(
        f"<tr><td>{_html.escape(str(tk.get('title') or ''))}</td><td>{_html.escape(_portal_state_label(L, 'state_', str(tk.get('status') or 'open')))}</td></tr>"
        for tk in (res.get("tickets") or [])
    ) or f"<tr><td colspan='2'>{_html.escape(L['empty'])}</td></tr>"
    inv_rows = "".join(
        f"<tr><td>{_html.escape(str(iv.get('number') or iv.get('id') or ''))}</td><td>{_html.escape(str(iv.get('total') or 0))} {_html.escape(str(iv.get('currency') or ''))}</td><td>{_html.escape(_portal_state_label(L, 'inv_', str(iv.get('status') or '')))}</td></tr>"
        for iv in (res.get("invoices") or [])
    ) or f"<tr><td colspan='3'>{_html.escape(L['empty'])}</td></tr>"
    kb_list = res.get("kb_articles") or []
    kb_card_html = ""
    if kb_list:
        q_sess = f"?session={urllib.parse.quote(session)}" if session else ""
        slug_q = urllib.parse.quote(slug)
        kb_items = []
        for art in kb_list:
            cat_badge = f" <span class='kb-cat'>{_html.escape(str(art.get('category') or ''))}</span>" if art.get("category") else ""
            imgs_html = "".join(
                f"<img src='/portal/{slug_q}/kb-image/{urllib.parse.quote(str(art.get('id') or ''))}/{urllib.parse.quote(str(im.get('id') or ''))}{q_sess}' alt='{_html.escape(str(im.get('name') or ''))}' style='max-width:100%;max-height:360px;border-radius:8px;margin-top:8px;display:block'/>"
                for im in (art.get("images") or []) if not im.get("in_text")
            )
            text = re.sub(r'<img src="([^"]+)"', lambda m: f'<img src="{m[1]}{q_sess}" loading="lazy"', str(art.get("body_html") or ""))
            kb_items.append(
                f"<details class='kb-item'><summary><b>{_html.escape(str(art.get('title') or ''))}</b>{cat_badge}</summary>"
                f"<div class='kb-text'>{text}</div>{imgs_html}</details>"
            )
        kb_card_html = f"<div class='card' style='grid-column:1/-1'><h3>{_html.escape(L['kb'])} ({len(kb_list)})</h3>{''.join(kb_items)}</div>"
    notice_html = ""
    if notice:
        ncol = "#ef4444" if notice_error else "#10b981"
        notice_html = f"<div style='margin-top:12px;padding:10px 14px;border-radius:8px;border:1px solid {ncol};background:{ncol}22;color:{ncol};font-size:13px'>{_html.escape(notice)}</div>"
    ticket_form_html = ""
    if p.get("allow_ticket_submit"):
        auth_hidden = f"<input type='hidden' name='session' value='{_html.escape(session, quote=True)}'/><input type='hidden' name='once' value='{secrets.token_hex(8)}'/>"
        ticket_form_html = (
            f"<div class='card'><h3>{_html.escape(L['new_ticket'])}</h3>"
            f"<form method='POST' action='/portal/{_html.escape(urllib.parse.quote(slug))}'>"
            f"<input type='hidden' name='action' value='new_ticket'/>{auth_hidden}"
            f"<input type='text' name='subject' required maxlength='200' placeholder='{_html.escape(L['ticket_subj_ph'])}'/>"
            f"<textarea name='description' rows='3' maxlength='5000' placeholder='{_html.escape(L['ticket_desc_ph'])}'></textarea>"
            f"<select name='priority'>"
            f"<option value='low'>{_html.escape(L['prio_low'])}</option>"
            f"<option value='medium' selected>{_html.escape(L['prio_medium'])}</option>"
            f"<option value='high'>{_html.escape(L['prio_high'])}</option>"
            f"</select>"
            f"<button type='submit'>{_html.escape(L['ticket_submit'])}</button></form></div>"
        )
    return (
        f"<!doctype html><html {html_lang(lang)}><head><meta charset='utf-8'/><meta name='viewport' content='width=device-width,initial-scale=1'/>"
        f"<title>{brand} — {_html.escape(L['title'])}</title>"
        "<style>:root{color-scheme:dark}body{margin:0;background:#0b1120;color:#e2e8f0;font-family:system-ui,sans-serif;padding:24px}"
        ".grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(260px,1fr));gap:14px;margin-top:16px;align-items:start}.list{max-height:420px;overflow:auto}"
        ".card{background:#111827;border:1px solid #1f2937;border-radius:12px;padding:16px}table{width:100%;border-collapse:collapse;font-size:13px}td{padding:6px 4px;border-bottom:1px solid #1e293b}"
        ".kb-item{border-bottom:1px solid #1e293b;padding:8px 0}.kb-item summary{cursor:pointer;font-size:13.5px}.kb-text{font-size:13px;line-height:1.5;margin-top:8px;color:#cbd5e1;overflow-wrap:anywhere}.kb-text a{color:#38bdf8}.kb-text img{max-width:100%;height:auto;border-radius:8px}.kb-text table{width:auto;margin:6px 0}.kb-text th,.kb-text td{padding:6px 14px 6px 4px;text-align:start}.kb-text pre{white-space:pre-wrap;background:#0b1120;padding:8px;border-radius:8px}.kb-text h3,.kb-text h4{margin:10px 0 4px}.kb-cat{display:inline-block;padding:1px 7px;border-radius:999px;background:#1e293b;color:#94a3b8;font-size:11px;margin-inline-start:6px}"
        "input,textarea,select,button{width:100%;padding:8px 10px;border-radius:8px;box-sizing:border-box;margin-top:8px;font:inherit;font-size:13px}"
        "input,textarea,select{background:#0b1120;color:#e2e8f0;border:1px solid #334155}"
        "button{background:#0284c7;color:#fff;border:none;font-weight:600;cursor:pointer}</style></head><body>"
        f"<h1 style='margin:0;border-left:4px solid {color};padding-left:10px'>{brand}</h1>{notice_html}"
        f"<div class='grid'><div class='card'><h3>{_html.escape(L['endpoints'])} ({s.get('online_count',0)}/{s.get('asset_count',0)})</h3><div class='list'><table>{ep_rows}</table></div></div>"
        f"<div class='card'><h3>{_html.escape(L['tickets'])}</h3><div class='list'><table>{tkt_rows}</table></div></div>"
        f"{ticket_form_html}"
        f"<div class='card'><h3>{_html.escape(L['invoices'])}</h3><div class='list'><table>{inv_rows}</table></div></div>{kb_card_html}</div></body></html>"
    )


def submit_portal_ticket_hybrid(
    data_dir: Path,
    saved_settings: dict[str, Any],
    slug: str,
    payload: dict[str, Any],
    password: str = "",
    caller: str = "",
    token: str = "",
    session: str = "",
) -> dict[str, Any]:
    """Stores the ticket in Z9 and, when an outside helpdesk is set up, sends it there too."""
    rec, refusal = _open_portal(data_dir, slug, password, caller, token=token, session=session)
    if refusal:
        return refusal
    if not rec.get("allow_ticket_submit"):
        return {"ok": False, "error": "Ticket submission is disabled for this portal"}
    subj = str(payload.get("subject") or "").strip()
    desc = str(payload.get("description") or "").strip()
    if not subj:
        return {"ok": False, "error": "Ticket subject is required"}
    prio = str(payload.get("priority") or "medium").strip().lower()

    from z9_helpdesk import create_psa_ticket
    from z9_tickets import create_ticket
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


def _send_form_ticket(data_dir: Path, settings: Any, slug: str, form: dict[str, str], access: dict[str, str]) -> dict[str, Any]:
    """Saves the ticket of the page's form once, also when the browser sends the same form again on a reload."""
    once = form.get("once", "")
    with _LOCK:
        sent = (_SESSIONS.get(access["session"]) or {}).get("sent")
        if once and sent is not None:
            if once in sent:
                return {"ok": True}
            sent.add(once)
    res = submit_portal_ticket_hybrid(data_dir, settings(), slug, {k: form.get(k, "") for k in ("subject", "description", "priority")}, **access)
    if not res.get("ok") and sent is not None:
        with _LOCK:
            sent.discard(once)
    return res


def portal_page(data_dir: Path, slug: str, settings: Any, password: str = "", token: str = "", caller: str = "",
                accept_language: str = "", form: dict[str, str] | None = None) -> tuple[int, str]:
    """(HTTP status, HTML) of /portal/<slug>; `form` is what its sign-in or ticket form sent, `settings` a function that reads the settings."""
    form = form or {}
    access = {"password": password, "caller": caller, "token": token, "session": form.get("session", "")}
    labels, notice, failed, res = _portal_labels(_pick_portal_lang(accept_language)), "", False, None
    if form.get("action") == "new_ticket":
        sent = _send_form_ticket(data_dir, settings, slug, form, access)
        if sent.get("auth_required") or sent.get("too_many_tries"):
            res = sent  # asking again would count as a second wrong try
        failed = not sent.get("ok")
        notice = labels["ticket_failed" if failed else "ticket_sent"]
    if res is None:
        res = get_customer_portal_data(data_dir, slug, accept_language=accept_language, **access)
    session = ""
    if res.get("ok"):
        with _LOCK:
            known = access["session"] in _SESSIONS
        rec = next(r for r in _read_json(_portals_path(data_dir), []) if r.get("slug") == slug)
        session = access["session"] if known and not (password or token) else _start_session(rec, "" if password else token)
    code = 200 if res.get("ok") else 429 if res.get("too_many_tries") else 401 if res.get("auth_required") else 404
    return code, render_customer_portal_html(res, slug, accept_language=accept_language, session=session, notice=notice, notice_error=failed)



def delete_customer_portal(data_dir: Path, slug: str, scope: list[str] | None = None) -> dict[str, Any]:
    clean = _slug(slug)
    with _LOCK:
        rows = _read_json(_portals_path(data_dir), [])
        rows = rows if isinstance(rows, list) else []
        rec = next((r for r in rows if isinstance(r, dict) and r.get("slug") == clean), None)
        if not rec:
            return {"ok": False, "error_key": "commonErrGone", "error": "Customer portal not found"}
        if scope is not None and str(rec.get("customer_id") or "") not in scope:
            return dict(_NOT_YOURS)
        _write_json(_portals_path(data_dir), [r for r in rows if r is not rec])
        for sid in [k for k, v in _SESSIONS.items() if v.get("slug") == clean]:
            _SESSIONS.pop(sid, None)
    return {"ok": True, "deleted": clean, "customer_id": rec.get("customer_id")}


def _route_list(req: Any) -> None:
    from z9_msp_fleet_data import customer_scope
    res, scope = list_customer_portals(req.data_dir), customer_scope(req)
    if scope is not None:  # a role limited to some customers
        res["portals"] = [p for p in res["portals"] if p.get("customer_id") in scope]
    req.send(200, res)


def _route_save(req: Any) -> None:
    from z9_msp_fleet_data import customer_scope
    res = save_customer_portal(req.data_dir, req.body(), customer_scope(req))
    if res["ok"]:
        p = res["portal"]
        _audit(req.data_dir, "customer_portal_save", actor=req.actor(), detail=f"/portal/{p['slug']} customer={p['customer_id']} enabled={p['enabled']}")
    req.send_result(res, fail_status=403 if res.get("error_key") == "commonErrScope" else 400)


def _route_delete(req: Any) -> None:
    from z9_msp_fleet_data import customer_scope
    res = delete_customer_portal(req.data_dir, str(req.body().get("slug") or ""), customer_scope(req))
    if res["ok"]:
        _audit(req.data_dir, "customer_portal_delete", actor=req.actor(), detail=f"/portal/{res['deleted']} customer={res['customer_id']}")
    req.send_result(res, fail_status=403 if res.get("error_key") == "commonErrScope" else 404)


def _password(req: Any, body: dict[str, Any] | None = None) -> str:
    """The X-Portal-Password header or the body; the address (?password=) still works, but ends up in logs."""
    return str(req.headers.get("X-Portal-Password") or (body or {}).get("password") or req.query("password"))


def _answer(req: Any, res: dict[str, Any], fail_status: int) -> None:
    req.send_result(res, 429 if res.get("too_many_tries") else fail_status)


def portal_kb_image(
    data_dir: Path,
    slug: str,
    article_id: str,
    image_id: str,
    *,
    password: str = "",
    token: str = "",
    session: str = "",
    caller: str = "",
) -> tuple[int, str, bytes]:
    """Serve an attached KB image to an authenticated customer portal visitor (customer-visible articles for that customer only)."""
    rec, refusal = _open_portal(data_dir, slug, password, caller, token=token, session=session)
    if refusal:
        code = 429 if refusal.get("too_many_tries") else 401 if refusal.get("auth_required") else 404
        return code, "text/plain; charset=utf-8", str(refusal.get("error") or "Unauthorized").encode("utf-8")
    from z9_runbook_wiki import get_kb_image_file
    found = get_kb_image_file(data_dir, article_id, image_id, customer_id=str(rec["customer_id"]))
    if not found:
        return 404, "text/plain; charset=utf-8", b"Image not found"
    mime, raw = found
    return 200, mime, raw


def _route_view(req: Any) -> None:
    rest = urllib.parse.unquote(req.path[len("/api/v60/portal/"):]).strip("/")
    tok = str(req.headers.get("Authorization") or req.query("token") or "")
    if "/kb-image/" in rest:
        slug, img_tail = rest.split("/kb-image/", 1)
        parts = [p for p in img_tail.split("/") if p]
        if len(parts) != 2:
            req.send(404, {"ok": False, "error": "Image not found"})
            return
        code, ctype, raw = portal_kb_image(
            req.data_dir, slug.strip("/"), parts[0], parts[1],
            password=_password(req), token=tok, session=req.query("session"), caller=req.http.client_address[0],
        )
        req.http._send_bytes(code, ctype, raw)
        return
    _answer(req, get_customer_portal_data(req.data_dir, rest, password=_password(req), caller=req.http.client_address[0], token=tok, accept_language=str(req.headers.get("Accept-Language") or "")), 403)


def _route_ticket(req: Any) -> None:
    if not req.path.endswith("/ticket"):
        req.send(404, {"ok": False, "error": "Unknown endpoint"})
        return
    slug = urllib.parse.unquote(req.path[len("/api/v60/portal/"):-len("/ticket")]).strip("/")
    body = req.body()
    _answer(req, submit_portal_ticket_hybrid(req.data_dir, req.settings(), slug, body, password=_password(req, body), caller=req.http.client_address[0]), 400)


ROUTES = [
    ("GET", "/api/v60/portals",        _route_list,   "portal"),
    ("POST", "/api/v60/portals/save",  _route_save,   "portal"),
    ("POST", "/api/v60/portals/delete", _route_delete, "portal"),
    ("GET", "/api/v60/portal/*",       _route_view,   "portal"),
    ("POST", "/api/v60/portal/*",      _route_ticket, "portal"),
]
