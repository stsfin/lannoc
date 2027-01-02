"""Tickets (/api/v57/tickets*) and the two-way link to a helpdesk system (PSA).
"""
from __future__ import annotations

import json
import re
import secrets
import threading
import urllib.error
import urllib.request
from datetime import datetime as _dt, timedelta, timezone
from pathlib import Path
from typing import Any, Callable

from z9_common import KeyedError, same_secret
from z9_enterprise_store import _default_state, _load_state, _now_iso_utc, _save_state, _STATE_LOCK
from z9_ticket_checklist import find_template, first_items, templates
from z9_ticket_files import take_in, tidy_files
from z9_ticket_history import set_status
from z9_ticket_pictures import body_of, tidy

_TICKET_STATUSES = ("open", "in_progress", "pending", "resolved", "closed")
_TICKET_PRIORITIES = ("low", "medium", "high", "critical")
_PSA_PROVIDERS = ("none", "zammad", "jira", "freshdesk", "halopsa", "servicenow", "generic")
# Called with ("created" or "done", the ticket): serve_map lets z9_ticket_mail send the e-mails.
on_change: Callable[[str, dict[str, Any]], Any] | None = None
_SLA_HOURS = {"critical": 4, "high": 8, "medium": 24, "low": 72}
_CLOSE_REASONS = ("solved", "no_reply", "duplicate", "spam", "not_ours")
# How a ticket came in, from its source. The first four are what a technician can choose for a new one.
_WAY_IN = {"phone": "phone", "call": "call", "person": "person", "email": "email", "tray": "tray", "customer_portal": "portal", "flow": "flow",
           "syslog": "alert", "alert": "alert"}
WAYS_IN = (*dict.fromkeys(_WAY_IN.values()), "helpdesk", "other")
_FROM_OUTSIDE = ("mail:", "portal:", "tray:")  # authors of notes that are not technicians


def way_in(source: Any) -> str:
    source = str(source or "")
    return "helpdesk" if source.startswith("psa:") else _WAY_IN.get(source, "other")


def _last_contact(t: dict[str, Any]) -> str:
    """When the customer last wrote, or was last written to. Notes that only technicians see don't count."""
    notes = [n for n in t.get("notes") or [] if n.get("mailed_to") or str(n.get("author") or "").startswith(_FROM_OUTSIDE)]
    return str((notes[-1].get("at") if notes else "") or t.get("created_at") or "")


def final_ticket(rows: list[dict[str, Any]], ticket: dict[str, Any] | None) -> dict[str, Any] | None:
    """The ticket itself, or the one that it was merged into."""
    seen: set[str] = set()
    while ticket and ticket.get("merged_into") and ticket["id"] not in seen:
        seen.add(ticket["id"])
        ticket = next((t for t in rows if t.get("id") == ticket["merged_into"]), None) or ticket
    return ticket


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
        by_id = {t.get("id"): t for t in items}
        for x in (x for t in items for x in t.get("checklist") or []):  # an item that is a ticket is done when that one is
            x["done"] = (final_ticket(items, by_id.get(x["ticket"])) or {}).get("status") in ("resolved", "closed") if x.get("ticket") else bool(x.get("done_at"))
        if status and status != "all":
            items = [t for t in items if t.get("status") == status]
        if customer_id and customer_id != "all":
            items = [t for t in items if t.get("customer_id") == customer_id]
        # Compute live SLA breach flag and resolve linked KB article titles
        from z9_runbook_wiki import list_runbook_wiki
        linked = any(t.get("kb_article_id") for t in items)
        articles = {a["id"]: a for a in list_runbook_wiki(Path(data_dir))["articles"] if a.get("id")} if linked else {}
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
            t["way_in"] = way_in(t.get("source"))
            t["last_contact_at"] = _last_contact(t)
            kbid = str(t.get("kb_article_id") or "").strip()
            t["kb_article_id"] = kbid
            kb = articles.get(kbid) or {}  # the title of another customer's article is not for everybody who sees this ticket
            t["kb_article_title"] = kb.get("title", "") if kb.get("customer_id") in ("", None, t.get("customer_id")) else ""
        items.sort(key=lambda x: str(x.get("updated_at") or ""), reverse=True)
        psa = dict(st.get("psa_config") or {})
        return {"ok": True, "tickets": items, "psa_config": _psa_without_secrets(psa)}


def _psa_without_secrets(psa: dict[str, Any]) -> dict[str, Any]:
    """Every signed-in user reads the tickets; the secrets would let them write tickets from outside."""
    safe = {k: v for k, v in psa.items() if k not in ("api_token", "inbound_secret")}
    return {**safe, "has_api_token": bool(psa.get("api_token")), "has_inbound_secret": bool(psa.get("inbound_secret"))}


def _newest_tickets(rows: list[dict[str, Any]], keep: int = 500) -> list[dict[str, Any]]:
    """Over the limit the oldest finished tickets go first; an open one only when nothing else is left."""
    extra = len(rows) - keep
    if extra <= 0:
        return rows
    done = [t for t in rows if t.get("status") in ("resolved", "closed")]
    drop = {id(t) for t in (done + [t for t in rows if t not in done])[:extra]}
    return [t for t in rows if id(t) not in drop]


def _tidy(data_dir: Path | str, left: list[dict[str, Any]], gone: list[dict[str, Any]]) -> None:
    tidy(data_dir, left, gone)
    tidy_files(data_dir, left, gone)


def create_ticket(data_dir: Path | str, body: dict[str, Any], actor: str = "admin") -> dict[str, Any]:
    title = str(body.get("title") or body.get("subject") or "").strip()[:180]
    if not title:
        return {"ok": False, "error": "Ticket title is required"}
    prio = str(body.get("priority") or "medium").strip().lower()
    if prio not in _TICKET_PRIORITIES:
        prio = "medium"
    about = body_of(data_dir, body, "description", 4000)
    files = body.get("kept_files") or take_in(data_dir, body.get("files"))
    now_dt = _dt.now(timezone.utc)
    sla_due = (now_dt + timedelta(hours=_SLA_HOURS[prio])).isoformat()
    tkt = {
        "id": f"TKT-{secrets.token_hex(3).upper()}",
        "title": title,
        "description": about["text"],
        **({"html": about["html"]} if "html" in about else {}),
        **({"files": files} if files else {}),
        "status": "open",
        "priority": prio,
        "assignee": str(body.get("assignee") or "").strip()[:80],
        "customer_id": str(body.get("customer_id") or "").strip()[:64],
        "customer_name": str(body.get("customer_name") or "").strip()[:120],
        "site": str(body.get("site") or "").strip()[:80],
        "agent_id": str(body.get("agent_id") or "").strip()[:64],
        "hostname": str(body.get("hostname") or "").strip()[:120],
        "kb_article_id": str(body.get("kb_article_id") or "").strip()[:48],
        "items": body.get("cmdb_items") or [],  # z9_ticket_cmdb
        "source": str(body.get("source") or "manual").strip()[:48],
        "external_id": str(body.get("external_id") or "").strip()[:96],
        "sla_due_at": sla_due,
        "sla_breached": False,
        "requester_email": str(body.get("requester_email") or "").strip().lower()[:254],
        "mail_ids": [str(x)[:300] for x in body.get("mail_ids") or []][-30:] if isinstance(body.get("mail_ids"), list) else [],
        "notes": [],
        **({"no_mail": True} if body.get("no_mail") is True else {}),  # Z9 tells this customer nothing by itself
        "created_by": actor,
        "created_at": now_dt.isoformat(),
        "updated_at": now_dt.isoformat(),
    }
    with _STATE_LOCK:
        st = _load_state(data_dir)
        tkt["checklist"] = first_items(st, way_in(tkt["source"]), body.get("checklist"))
        missing = {"checklist_missing": str(body["checklist"])[:80]} if body.get("checklist") and not find_template(st, body["checklist"]) else {}
        st.setdefault("tickets", []).append(tkt)
        before, st["tickets"] = st["tickets"], _newest_tickets(st["tickets"])
        psa = dict(st.get("psa_config") or {})
        _save_state(data_dir, st)
        if len(before) > len(st["tickets"]):
            stay = {t["id"] for t in st["tickets"]}
            _tidy(data_dir, st["tickets"], [t for t in before if t["id"] not in stay])
    if on_change:
        on_change("created", dict(tkt))
    psa_res = _push_psa_webhook(psa, "ticket.created", tkt) if psa.get("auto_push_on_create") and not actor.startswith("psa:") else {"pushed": False}
    return {"ok": True, "ticket": tkt, "psa_sync": psa_res, **missing}


def update_ticket(data_dir: Path | str, body: dict[str, Any], actor: str = "admin", push: bool = True) -> dict[str, Any]:
    """push: also tell the helpdesk that is connected, when it is set up to hear of changes."""
    tid = str(body.get("id") or "").strip()
    if not tid:
        return {"ok": False, "error": "Ticket id is required"}
    note = body_of(data_dir, body, "note", 2000)
    files = body.get("kept_files") or take_in(data_dir, body.get("files"))
    with _STATE_LOCK:
        st = _load_state(data_dir)
        target = next((t for t in st.get("tickets", []) if t.get("id") == tid), None)
        if not target:
            return {"ok": False, "error": "Ticket not found"}
        was_done = target.get("status") in ("resolved", "closed")
        if "status" in body:
            ns = str(body["status"]).strip().lower()
            if ns in _TICKET_STATUSES:
                set_status(target, ns, actor)
                if ns != "pending":
                    for k in ("pending_until", "pending_then", "pending_since"):  # z9_ticket_pending
                        target.pop(k, None)
                if ns != "closed":
                    target.pop("close_reason", None)
                    target.pop("merged_into", None)
                elif str(body.get("close_reason") or "") in _CLOSE_REASONS:
                    target["close_reason"] = body["close_reason"]
        if "priority" in body:
            np = str(body["priority"]).strip().lower()
            if np in _TICKET_PRIORITIES and np != target.get("priority"):
                target["priority"] = np
                try:  # the deadline follows the priority, counted from when the ticket was opened
                    opened = _dt.fromisoformat(str(target.get("created_at") or "").replace("Z", "+00:00"))
                    target["sla_due_at"] = (opened + timedelta(hours=_SLA_HOURS[np])).isoformat()
                except ValueError:
                    pass
        if "customer_id" in body:
            cid = str(body["customer_id"] or "").strip()[:64]
            if cid != str(target.get("customer_id") or ""):
                target["site"] = ""  # a site belongs to its customer
            target.update(customer_id=cid, customer_name=str(body.get("customer_name") or "").strip()[:120])
        if "site" in body:
            target["site"] = str(body["site"] or "").strip()[:80]
        if "requester_email" in body:
            target["requester_email"] = str(body["requester_email"] or "").strip().lower()[:254]
        if "no_mail" in body:
            target["no_mail"] = body["no_mail"] is True
        if "assignee" in body:
            target["assignee"] = str(body["assignee"] or "").strip()[:80]
        if "title" in body and str(body["title"]).strip():
            target["title"] = str(body["title"]).strip()[:180]
        if "external_id" in body:
            target["external_id"] = str(body["external_id"] or "").strip()[:96]
        if "kb_article_id" in body:
            target["kb_article_id"] = str(body["kb_article_id"] or "").strip()[:48]
        if note["text"] or files:
            target.setdefault("notes", []).append({
                "id": f"note_{secrets.token_hex(4)}",
                "author": actor,
                **note,
                **({"files": files} if files else {}),
                "at": _now_iso_utc(),
                **({"mailed_to": str(body["mailed_to"])[:254]} if body.get("mailed_to") else {}),
            })
        if body.get("mail_id"):  # an answer to this e-mail belongs to this ticket
            target["mail_ids"] = [*(target.get("mail_ids") or []), str(body["mail_id"])[:300]][-30:]
        if body.get("first_mailed_to"):  # the text the ticket was opened with went out as an e-mail
            target["mailed_to"] = str(body["first_mailed_to"])[:254]
        target["updated_at"] = _now_iso_utc()
        psa = dict(st.get("psa_config") or {})
        _save_state(data_dir, st)
    if on_change and target.get("status") in ("resolved", "closed") and not was_done:
        on_change("done", dict(target))
    # What came from the helpdesk does not go back to it, or the two would answer each other without end.
    psa_res = _push_psa_webhook(psa, "ticket.updated", target) if push and psa.get("auto_push_on_update") and not actor.startswith("psa:") else {"pushed": False}
    return {"ok": True, "ticket": target, "psa_sync": psa_res}


def update_tickets(data_dir: Path | str, ids: list[str], change: dict[str, Any], actor: str) -> dict[str, Any]:
    """The same change for several tickets. The helpdesk hears of them afterwards: a slow one must not hold up the page."""
    done = [r["ticket"] for r in (update_ticket(data_dir, {**change, "id": tid}, actor=actor, push=False) for tid in ids) if r.get("ok")]
    with _STATE_LOCK:
        psa = dict(_load_state(data_dir).get("psa_config") or {})
    if done and psa.get("auto_push_on_update"):
        threading.Thread(target=lambda: [_push_psa_webhook(psa, "ticket.updated", t) for t in done], name="ticket-psa", daemon=True).start()
    return {"ok": True, "changed": [t["id"] for t in done]}


def take_support_request(data_dir: Path | str, agent: dict[str, Any], user: str, message: str) -> dict[str, Any]:
    """Somebody asked for help with the tray icon of the agent. While their ticket is open, asking again adds a note to it."""
    agent_id, who = str(agent.get("agent_id") or ""), f"tray:{user or agent.get('hostname') or agent.get('agent_id')}"
    rows = list_tickets(data_dir)["tickets"]
    theirs = (final_ticket(rows, t) or t for t in rows if t.get("source") == "tray" and t.get("agent_id") == agent_id and t.get("created_by") == who)
    known = next((t for t in theirs if t.get("status") not in ("resolved", "closed")), None)
    if known:
        return update_ticket(data_dir, {"id": known["id"], "note": message, "status": "open"}, actor=who)
    return create_ticket(data_dir, {
        "title": message.splitlines()[0][:120] if message.strip() else "User requested remote support", "description": message, "source": "tray",
        "agent_id": agent_id, "hostname": agent.get("hostname"), "customer_id": agent.get("customer_id"), "customer_name": agent.get("customer_name"),
        "site": agent.get("site"),
    }, actor=who)


def delete_ticket(data_dir: Path | str, ticket_id: str) -> dict[str, Any]:
    tid = str(ticket_id or "").strip()
    with _STATE_LOCK:
        st = _load_state(data_dir)
        before = len(st.get("tickets", []))
        gone = next((t for t in st.get("tickets", []) if t.get("id") == tid), {})
        st["tickets"] = [t for t in st.get("tickets", []) if t.get("id") != tid]
        if len(st["tickets"]) == before:
            return {"ok": False, "error": "Ticket not found"}
        for t in st["tickets"]:
            for x in t.get("checklist") or []:
                if x.get("ticket") == tid:  # it stays as an item that somebody ticks off
                    del x["ticket"]
                    x["text"] = gone.get("title") or tid
            if t.get("links"):
                t["links"] = [x for x in t["links"] if x.get("id") != tid]
            if t.get("merged_into") == tid:
                del t["merged_into"]
        _save_state(data_dir, st)
        _tidy(data_dir, st["tickets"], [gone])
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
        typed = str(body.get("inbound_secret") or "").strip()[:256]
        if typed:
            cur["inbound_secret"] = typed
        elif body.get("rotate_inbound_secret") or not cur.get("inbound_secret"):
            cur["inbound_secret"] = secrets.token_hex(16)
        cur["auto_push_on_create"] = bool(body.get("auto_push_on_create", True))
        cur["auto_push_on_update"] = bool(body.get("auto_push_on_update", True))
        _save_state(data_dir, st)
        safe = _psa_without_secrets(cur)
    return {"ok": True, "psa_config": {**safe, "inbound_secret": cur["inbound_secret"]}}  # administrators only


_INBOX_LOCK = threading.Lock()  # two reports of one new helpdesk ticket at the same moment must not open it twice
_HELPDESK_STATUS = {  # how helpdesks call it
    "new": "open", "reopened": "open", "in progress": "in_progress", "in-progress": "in_progress", "working": "in_progress",
    "on hold": "pending", "on-hold": "pending", "waiting": "pending", "solved": "resolved", "done": "resolved", "completed": "resolved",
}


def _ticket_for(data_dir: Path | str, refs: list[str]) -> dict[str, Any] | None:
    """The ticket one of these numbers means: Z9's own number, or the helpdesk's."""
    with _STATE_LOCK:
        tickets = _load_state(data_dir).get("tickets", [])
    for field in ("id", "external_id"):
        for ref in refs:
            found = next((t for t in tickets if ref and t.get(field) == ref), None)
            if found:
                return found
    return None


def handle_psa_inbound_webhook(data_dir: Path | str, secret_hdr: str, body: dict[str, Any]) -> dict[str, Any]:
    with _STATE_LOCK:
        expected = str((_load_state(data_dir).get("psa_config") or {}).get("inbound_secret") or "")
    if not same_secret(secret_hdr, expected):
        return {"ok": False, "error": "Invalid PSA webhook secret", "_status": 401}
    refs = [str(body.get(k) or "").strip()[:96] for k in ("ticket_id", "id", "external_id")]
    theirs = next((r for r in (refs[2], refs[1], refs[0]) if r and not r.startswith("TKT-")), "")
    source = f"psa:{str(body.get('provider') or 'webhook')[:40]}"
    # Only what the helpdesk sent: a status change must not empty the assignee or the outside number.
    change = {k: body[k] for k in ("status", "priority", "assignee", "title") if body.get(k) is not None}
    if "status" in change:
        said = str(change["status"]).strip().lower()
        change["status"] = _HELPDESK_STATUS.get(said, said)
    if theirs:
        change["external_id"] = theirs
    change["note"] = body.get("note") or body.get("comment") or ""
    with _INBOX_LOCK:
        known = _ticket_for(data_dir, refs)
        if known:
            return update_ticket(data_dir, {**change, "id": known["id"]}, actor=source)
        if any(refs) and not theirs:  # only a number of Z9's own, and that ticket is gone
            return {"ok": False, "error": "Ticket not found"}
        res = create_ticket(data_dir, {
            "title": body.get("title") or body.get("subject") or "Inbound PSA Ticket",
            "description": body.get("description") or "",
            "priority": body.get("priority") or "medium",
            "assignee": body.get("assignee") or "",
            "external_id": theirs,
            "source": source,
        }, actor="psa:webhook")
        if res.get("ok") and (change["note"] or change.get("status") not in (None, "open")):
            res = update_ticket(data_dir, {"id": res["ticket"]["id"], "note": change["note"], **({"status": change["status"]} if "status" in change else {})}, actor=source)
        return res


def _ticket_scope(req: Any, *owners: tuple[Any, Any]) -> tuple[bool, list[str] | None]:
    """(go on, the customers the caller is limited to or None). Answers 403 when one of these (customer, site) is not among them."""
    from z9_msp_fleet_data import customer_scope
    from z9_rmm_roles import in_scope
    scope = customer_scope(req)
    if all(in_scope(scope, *o) for o in owners):
        return True, scope
    req.send(403, {"ok": False, "error_key": "commonErrScope", "error": "Your role is limited to some customers. It can only change what belongs to them."})
    return False, scope


def _ticket_owner(data_dir: Path | str, ticket_id: Any) -> tuple[str, str]:
    """The customer and the site of a ticket."""
    rows = list_tickets(data_dir)["tickets"]
    return next(((str(t.get("customer_id") or ""), str(t.get("site") or "")) for t in rows if str(t.get("id") or "") == str(ticket_id or "")), ("", ""))


def _with_site(req: Any, body: dict[str, Any]) -> dict[str, Any]:
    """A new ticket of an account that sees only one customer, or one site of it, belongs there."""
    from z9_rmm_roles import rmm_group_customer_scope, user_limits
    if not user_limits(req.group()).get("customers"):
        return body
    scope = rmm_group_customer_scope(req.data_dir, req.group())
    mine = [*scope, *getattr(scope, "sites", {})]
    if len(mine) == 1 and not str(body.get("customer_id") or ""):
        body = {**body, "customer_id": mine[0]}
    sites = getattr(scope, "sites", {}).get(str(body.get("customer_id") or ""), ())
    if not sites or str(body.get("site") or "").strip():
        return body
    if len(sites) > 1:
        raise KeyedError("ticketErrSite", "Choose the site on top of the sidebar first.")
    return {**body, "site": next(iter(sites))}


def _checked(req: Any, body: dict[str, Any]) -> dict[str, Any]:
    """What a technician typed: a customer that exists, with its own name, and an address that is one."""
    if body.get("customer_id"):
        from z9_rmm_customers import list_customers
        found = next((c for c in list_customers(Path(req.data_dir))["customers"] if c["id"] == body["customer_id"]), None)
        body = {**body, "customer_name": (found or {}).get("name") or body.get("customer_name") or ""}
    address = str(body.get("requester_email") or "").strip()
    if address and not re.fullmatch(r"[^@\s<>\",;:()]+@[^@\s<>\",;:()]+\.[^@\s<>\",;:()]+", address):
        raise KeyedError("emlErrAddress", f"{address[:100]} is not an e-mail address.", {"address": address[:100]})
    return body


def route_v57_tickets_list(req: Any) -> None:
    res = list_tickets(req.data_dir, status=req.query("status").strip(), customer_id=req.query("customer_id").strip())
    from z9_mail_account import account
    from z9_mail_sender import mail_ready
    from z9_register_rights import without_items
    from z9_rmm_roles import in_scope
    from z9_ticket_ai import tools
    from z9_ticket_ai_own import own_tools
    from z9_incident_links import incidents_by_ticket
    res["incidents"] = incidents_by_ticket(req.data_dir)
    res.update(can_mail=mail_ready(account(req.settings())), ai={**tools(req.data_dir, req.settings()), "own": [{"id": x["id"], "name": x["name"]} for x in own_tools(req.settings())]}, checklist_templates=templates(req.data_dir))  # which buttons the page has
    _, scope = _ticket_scope(req)
    if scope is not None:
        res["tickets"] = [t for t in res["tickets"] if in_scope(scope, t.get("customer_id"), t.get("site"))]
    res["tickets"] = without_items(req, res["tickets"])
    req.send(200, res)


def route_v57_tickets_create(req: Any) -> None:
    body = _checked(req, {k: v for k, v in _with_site(req, req.body(allow_empty=False)).items() if k not in ("mail_ids", "kept_files", "cmdb_items")})
    if _ticket_scope(req, (body.get("customer_id"), body.get("site")))[0]:
        if body.get("items"):
            from z9_ticket_cmdb import chosen_items
            body["cmdb_items"] = chosen_items(req, body["items"], body.get("customer_id"))
        req.send_result(create_ticket(req.data_dir, body, actor=req.actor()))


def route_v57_tickets_update(req: Any) -> None:
    body = _checked(req, {k: v for k, v in req.body(allow_empty=False).items() if k not in ("mailed_to", "mail_id", "first_mailed_to", "kept_files")})
    now = _ticket_owner(req.data_dir, body.get("id"))
    if _ticket_scope(req, now, (body.get("customer_id", now[0]), body.get("site", now[1])))[0]:
        res = update_ticket(req.data_dir, body, actor=req.actor())
        if res.get("ok") and (body.get("note") or body.get("html")):
            from z9_ticket_people import tell_named
            res["named"] = tell_named(req, res["ticket"], str(res["ticket"]["notes"][-1]["text"] if res["ticket"].get("notes") else ""))
        req.send_result(res)


def route_v57_tickets_bulk(req: Any) -> None:
    """Assigns or closes several tickets at once."""
    body = req.body(allow_empty=False)
    ids = [str(x) for x in body["ids"]][:500] if isinstance(body.get("ids"), list) else []
    change = {k: body[k] for k in ("status", "assignee", "close_reason") if k in body}
    if not ids or not change:
        raise ValueError("Name the tickets and what to change.")
    if _ticket_scope(req, *[_ticket_owner(req.data_dir, tid) for tid in ids])[0]:
        req.send_result(update_tickets(req.data_dir, ids, change, req.actor()))


def route_v57_tickets_delete(req: Any) -> None:
    tid = str(req.body(allow_empty=False).get("id") or "")
    if _ticket_scope(req, _ticket_owner(req.data_dir, tid))[0]:
        req.send_result(delete_ticket(req.data_dir, tid))


def route_v57_tickets_psa_config(req: Any) -> None:
    req.send_result(save_psa_config(req.data_dir, req.body(allow_empty=False)))


def _route_ticket_inbox(req: Any) -> None:
    """Tickets from a helpdesk system: no sign-in, but the inbound secret of the PSA settings."""
    auth = str(req.headers.get("Authorization") or "").strip()
    secret = str(req.headers.get("X-PSA-Secret") or (auth[7:] if auth.lower().startswith("bearer ") else auth)).strip()
    res = handle_psa_inbound_webhook(req.data_dir, secret, req.body(allow_empty=False))
    req.send(int(res.pop("_status", 200 if res.get("ok") else 400)), res)


# HTTP routes (modules/core/z9_router.py)
ROUTES = [
    ("GET", "/api/v57/tickets", route_v57_tickets_list, None),
    ("POST", "/api/v57/tickets/create", route_v57_tickets_create, None),
    ("POST", "/api/v57/tickets/update", route_v57_tickets_update, None),
    ("POST", "/api/v57/tickets/bulk", route_v57_tickets_bulk, None),
    ("POST", "/api/v57/tickets/delete", route_v57_tickets_delete, None),
    ("POST", "/api/v57/tickets/psa-config", route_v57_tickets_psa_config, None),
    ("POST", "/api/v57/tickets/webhook-inbound", _route_ticket_inbox, None),
]
