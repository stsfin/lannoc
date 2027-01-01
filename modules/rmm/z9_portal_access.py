"""Tokens a customer opens the portal with, and what one shows: their endpoints, tickets and invoices."""
from __future__ import annotations

import datetime
import hashlib
import secrets
from pathlib import Path
from typing import Any

from z9_msp_store import _LOCK, _load, _now_iso, _save


def _sha256(s: str) -> str:
    return hashlib.sha256(s.encode("utf-8")).hexdigest()


def _portal_expiry_meta(expires_at: str) -> dict[str, Any]:
    s = str(expires_at or "").strip()[:10]
    if not s:
        return {"expired": False, "expiring_soon": False, "days_left": None}
    try:
        days = (datetime.date.fromisoformat(s) - datetime.date.today()).days
        return {"expired": days < 0, "expiring_soon": 0 <= days <= 14, "days_left": days}
    except ValueError:
        return {"expired": False, "expiring_soon": False, "days_left": None}


def create_portal_token(data_dir: Path, customer_id: str, label: str = "Primary Contact", expires_at: str = "") -> dict[str, Any]:
    cid = str(customer_id or "").strip()[:64]
    if not cid:
        return {"ok": False, "error": "customer_id is required"}
    exp = str(expires_at or "").strip()[:10]
    if exp:
        try:
            datetime.date.fromisoformat(exp)
        except ValueError:
            return {"ok": False, "error": f"Invalid expiry date: {exp} (use YYYY-MM-DD)"}
    raw_tok = f"z9p_{secrets.token_urlsafe(24)}"
    rec = {
        "id": f"pt_{secrets.token_hex(5)}",
        "customer_id": cid,
        "label": str(label or "Customer Contact").strip()[:64],
        "token_hash": _sha256(raw_tok),
        "token_hint": raw_tok[:10] + "…",
        "expires_at": exp,
        "created_at": _now_iso(),
        "revoked": False,
    }
    with _LOCK:
        st = _load(data_dir)
        st.setdefault("portal_tokens", []).append(rec)
        _save(data_dir, st)
    return {"ok": True, "token": raw_tok, "record": {**{k: v for k, v in rec.items() if k != "token_hash"}, **_portal_expiry_meta(exp)}}


def authenticate_portal_token(data_dir: Path, raw_token: str) -> dict[str, Any] | None:
    tok = str(raw_token or "").strip()
    if tok.lower().startswith("bearer "):
        tok = tok[7:].strip()
    if not tok:
        return None
    h = _sha256(tok)
    with _LOCK:
        st = _load(data_dir)
        for rec in st.get("portal_tokens", []):
            if not rec.get("revoked") and rec.get("token_hash") == h:
                if _portal_expiry_meta(str(rec.get("expires_at") or ""))["expired"]:
                    return None
                return {"id": rec["id"], "customer_id": rec["customer_id"], "label": rec["label"]}
    return None


def _ticket_shown(t: dict[str, Any]) -> dict[str, Any]:
    """What the customer sees of a ticket: the notes the technicians write are their own."""
    own = [{"author": n["author"][7:], "text": n.get("text"), "ts": n.get("at")} for n in t.get("notes") or [] if str(n.get("author") or "").startswith("portal:")]
    first = {"author": t.get("customer_name") or "", "text": t.get("description"), "ts": t.get("created_at")}
    return {"id": t.get("id"), "customer_id": t.get("customer_id"), "subject": t.get("title"), "status": t.get("status"),
            "created_at": t.get("created_at"), "messages": [first, *own]}


def portal_create_ticket(data_dir: Path, customer_id: str, author: str, subject: str, body: str) -> dict[str, Any]:
    """The ticket goes to the ticket desk, like one from a portal page or a phone."""
    from z9_tickets import create_ticket
    res = create_ticket(data_dir, {"title": subject, "description": body, "customer_id": customer_id, "customer_name": author,
                                   "source": "customer_portal"}, actor=f"portal:{author}")
    return {"ok": True, "ticket": _ticket_shown(res["ticket"])} if res.get("ok") else res


def portal_reply_ticket(data_dir: Path, customer_id: str, ticket_id: str, author: str, text: str) -> dict[str, Any]:
    from z9_tickets import final_ticket, list_tickets, update_ticket
    if not str(text or "").strip():
        return {"ok": False, "error": "Reply text is required"}
    rows = list_tickets(data_dir)["tickets"]
    tkt = final_ticket(rows, next((t for t in rows if t.get("id") == ticket_id and t.get("customer_id") == customer_id), None))
    if not tkt:
        return {"ok": False, "error": "Ticket not found"}
    reopen = {"status": "open"} if tkt.get("status") in ("resolved", "closed", "pending") else {}
    res = update_ticket(data_dir, {"id": tkt["id"], "note": text, **reopen}, actor=f"portal:{author}")
    return {"ok": True, "ticket": _ticket_shown(res["ticket"])} if res.get("ok") else res


def move_old_portal_tickets(data_dir: Path) -> int:
    """Tickets used to be kept here, where no technician saw them. They join the ticket desk once."""
    from z9_tickets import create_ticket, update_ticket
    with _LOCK:
        st = _load(data_dir)
        old = [t for t in st.get("portal_tickets") or [] if isinstance(t, dict)]
        for t in reversed(old):
            first, *more = [m for m in t.get("messages") or [] if isinstance(m, dict)] or [{}]
            who = str(first.get("author") or "Customer")
            new = create_ticket(data_dir, {"title": t.get("subject") or t.get("id"), "description": first.get("text"), "customer_id": t.get("customer_id"),
                                           "customer_name": who, "source": "customer_portal"}, actor=f"portal:{who}")
            for m in more:
                update_ticket(data_dir, {"id": new["ticket"]["id"], "note": m.get("text")}, actor=f"portal:{m.get('author') or who}")
        if old:
            st["portal_tickets"] = []
            _save(data_dir, st)
    return len(old)


def list_portal_tokens(data_dir: Path) -> list[dict[str, Any]]:
    with _LOCK:
        return [
            {**{k: v for k, v in r.items() if k != "token_hash"}, **_portal_expiry_meta(str(r.get("expires_at") or ""))}
            for r in _load(data_dir)["portal_tokens"] if not r.get("revoked")
        ]


def revoke_portal_token(data_dir: Path, token_id: str) -> dict[str, Any]:
    with _LOCK:
        st = _load(data_dir)
        rec = next((r for r in st["portal_tokens"] if r.get("id") == token_id), None)
        if rec:
            rec["revoked"] = True
            _save(data_dir, st)
    if not rec:
        return {"ok": False, "error": "Invalid portal token", "error_key": "portalErrInvalidPortalTok"}
    return {"ok": True, "revoked": token_id}


def get_portal_view(data_dir: Path, customer_id: str, agents: list[dict[str, Any]], invoices: list[dict[str, Any]]) -> dict[str, Any]:
    cid = str(customer_id or "").strip()
    from z9_tickets import list_tickets
    tkts = [_ticket_shown(t) for t in list_tickets(data_dir)["tickets"] if cid and t.get("customer_id") == cid]
    my_assets = [
        {
            "agent_id": a.get("agent_id"),
            "hostname": a.get("hostname"),
            "os": a.get("os"),
            "online": bool(a.get("online")),
            "ip": a.get("ip") or a.get("source_ip") or "",
        }
        for a in (agents or [])
        if str(a.get("customer_id") or a.get("customer") or "").strip() == cid and not a.get("revoked")
    ]
    my_invs = [inv for inv in (invoices or []) if inv.get("customer_id") == cid and inv.get("status") != "draft"][:50]
    from z9_runbook_wiki import list_customer_kb
    kb_articles = list_customer_kb(data_dir, cid)[:100]
    return {"ok": True, "customer_id": cid, "tickets": tkts, "assets": my_assets, "invoices": my_invs, "kb_articles": kb_articles}


def _route_portal_view(req: Any) -> None:
    import z9_psa_billing as _psa
    from z9_rmm_agent import list_rmm_agents
    tok = str(req.headers.get("Authorization") or req.query("token"))
    pt = authenticate_portal_token(req.data_dir, tok)
    if not pt:
        req.send(401, {"ok": False, "error": "Invalid portal token", "error_key": "portalErrInvalidPortalTok"})
        return
    ags = list_rmm_agents(req.data_dir).get("agents") or []
    invs = _psa.get_psa_summary(req.data_dir).get("invoices") or []
    req.send(200, get_portal_view(req.data_dir, pt["customer_id"], ags, invs))


def _route_portal_tokens_create(req: Any) -> None:
    from z9_rmm_scope_gate import own_customers_only
    body = req.body()
    if not own_customers_only(req, body.get("customer_id")):
        return
    req.send_result(create_portal_token(req.data_dir, str(body.get("customer_id") or ""), str(body.get("label") or "Primary Contact"), expires_at=str(body.get("expires_at") or "")))


def _route_portal_tokens(req: Any) -> None:
    from z9_rmm_agent import rmm_group_customer_scope
    scope = rmm_group_customer_scope(req.data_dir, req.group())
    req.send(200, {"ok": True, "tokens": [r for r in list_portal_tokens(req.data_dir) if scope is None or r.get("customer_id") in scope]})


def _route_portal_tokens_revoke(req: Any) -> None:
    from z9_rmm_scope_gate import own_customers_only
    tid = str(req.body().get("id") or "")
    if own_customers_only(req, *[r.get("customer_id") for r in list_portal_tokens(req.data_dir) if r.get("id") == tid]):
        req.send_result(revoke_portal_token(req.data_dir, tid))


def _route_portal_tickets(req: Any) -> None:
    body = req.body()
    pt = authenticate_portal_token(req.data_dir, str(req.headers.get("Authorization") or body.get("token") or ""))
    if not pt:
        req.send(401, {"ok": False, "error": "Invalid portal token", "error_key": "portalErrInvalidPortalTok"})
        return
    if req.path.endswith("/create"):
        res = portal_create_ticket(req.data_dir, pt["customer_id"], pt["label"], str(body.get("subject") or ""), str(body.get("body") or ""))
    else:
        res = portal_reply_ticket(req.data_dir, pt["customer_id"], str(body.get("ticket_id") or ""), pt["label"], str(body.get("text") or ""))
    req.send_result(res)


ROUTES = [
    ("GET",  "/api/v56/portal/view",               _route_portal_view,          "portal"),
    ("POST", "/api/v56/portal/tokens/create",      _route_portal_tokens_create, "portal"),
    ("GET",  "/api/v56/portal/tokens",             _route_portal_tokens,        "portal"),
    ("POST", "/api/v56/portal/tokens/revoke",      _route_portal_tokens_revoke, "portal"),
    ("POST", "/api/v56/portal/tickets/create",     _route_portal_tickets,       "portal"),
    ("POST", "/api/v56/portal/tickets/reply",      _route_portal_tickets,       "portal"),
]
