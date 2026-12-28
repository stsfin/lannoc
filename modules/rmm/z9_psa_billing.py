"""Working time on tickets, contracts per endpoint and the invoices made from them, and the summary for the page."""
from __future__ import annotations

import secrets
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from z9_common import KeyedError, to_float
from z9_psa_store import _LOCK, _customer_of, _load, _may, _now_iso, _now_utc, _save


def _amount(body: dict[str, Any], key: str) -> float:
    """A price from the request. "75,50" was saved as 0 and never billed, so what is no number is refused."""
    num = to_float(body.get(key))
    if num is None and body.get(key) not in (None, ""):
        raise KeyedError("errNotANumber", "A number in the request is not valid.")
    return max(0.0, num or 0.0)


def log_time_entry(data_dir: Path, body: dict[str, Any], actor: str = "admin") -> dict[str, Any]:
    tid = str(body.get("ticket_id") or "").strip()[:64]
    if not tid:
        return {"ok": False, "error": "ticket_id is required", "error_key": "psaErrTicketIdReq"}
    minutes = to_float(body.get("minutes") or 15)
    if minutes is None:
        return {"ok": False, "error": "minutes must be an integer 1..1440", "error_key": "psaErrMinutesRange"}
    mins = max(1, min(1440, int(minutes)))
    try:
        rate = min(10000.0, _amount(body, "hourly_rate"))
    except KeyedError as exc:
        return exc.refusal()
    billable = bool(body.get("billable", True))
    rec = {
        "id": f"tm_{secrets.token_hex(5)}",
        "ticket_id": tid,
        "customer_id": str(body.get("customer_id") or "").strip()[:64],
        "agent_id": str(body.get("agent_id") or "").strip()[:64],
        "actor": str(actor or "admin")[:64],
        "minutes": mins,
        "billable": billable,
        "hourly_rate": round(rate, 2),
        "amount": round((mins / 60.0) * rate, 2) if billable else 0.0,
        "note": str(body.get("note") or "").strip()[:300],
        "created_at": _now_iso(),
    }
    with _LOCK:
        st = _load(data_dir)
        st.setdefault("time_entries", []).insert(0, rec)
        # Only entries that need no invoice any more may fall off the end.
        st["time_entries"] = [te for i, te in enumerate(st["time_entries"])
                              if i < 1000 or (te.get("billable") and not te.get("invoiced_id") and float(te.get("amount") or 0) > 0)]
        _save(data_dir, st)
    return {"ok": True, "entry": rec}


def save_contract(data_dir: Path, body: dict[str, Any]) -> dict[str, Any]:
    name = str(body.get("name") or "").strip()[:96]
    cid = str(body.get("customer_id") or "").strip()[:64]
    if not name or not cid:
        return {"ok": False, "error": "name and customer_id are required", "error_key": "psaErrContractFieldsReq"}
    try:
        per_ep, base_fee = _amount(body, "rate_per_endpoint"), _amount(body, "base_monthly_fee")
    except KeyedError as exc:
        return exc.refusal()
    rec_id = str(body.get("id") or "").strip()[:48] or f"ctr_{secrets.token_hex(5)}"
    rec = {
        "id": rec_id,
        "name": name,
        "customer_id": cid,
        "billing_cycle": str(body.get("billing_cycle") or "monthly").lower() if str(body.get("billing_cycle") or "monthly").lower() in ("monthly", "quarterly", "annual") else "monthly",
        "base_monthly_fee": round(base_fee, 2),
        "rate_per_endpoint": round(per_ep, 2),
        "currency": str(body.get("currency") or __import__("z9_currency").get_server_currency(data_dir)).upper()[:8],
        "active": bool(body.get("active", True)),
        "updated_at": _now_iso(),
    }
    with _LOCK:
        st = _load(data_dir)
        items = st.setdefault("contracts", [])
        idx = next((i for i, x in enumerate(items) if x.get("id") == rec_id), -1)
        if idx >= 0:
            if items[idx].get("billed_until"):
                rec["billed_until"] = items[idx]["billed_until"]
            items[idx] = rec
        else:
            items.append(rec)
        _save(data_dir, st)
    return {"ok": True, "contract": rec}


_CYCLE_MONTHS = {"monthly": 1, "quarterly": 3, "annual": 12}


def _period_end(now: datetime, months: int) -> str:
    """First day after a period of whole calendar months that starts with this month (YYYY-MM-DD)."""
    n = now.year * 12 + now.month - 1 + months
    return f"{n // 12:04d}-{n % 12 + 1:02d}-01"


def generate_invoice(data_dir: Path, customer_id: str, agents: list[dict[str, Any]], again: bool = False) -> dict[str, Any]:
    """Draft invoice for a customer: contract fees of the current period plus the time not invoiced yet.

    A contract is billed once per period (month, quarter or year, from the month of the invoice); again=True bills
    it once more, for example after a wrong price. Each currency gets its own invoice, all of them in "invoices"."""
    cid = str(customer_id or "").strip()
    if not cid:
        return {"ok": False, "error": "customer_id is required", "error_key": "psaErrCustomerIdReq"}
    now = _now_utc()
    today = now.strftime("%Y-%m-%d")
    with _LOCK:
        st = _load(data_dir)
        contracts = [c for c in st.get("contracts", []) if c.get("customer_id") == cid and c.get("active", True)]
        ep_count = sum(1 for a in (agents or []) if not a.get("revoked") and str(a.get("customer_id") or a.get("customer") or "").strip() == cid)
        by_currency: dict[str, list[dict[str, Any]]] = {}
        billed_until = ""
        for c in contracts:
            if not again and str(c.get("billed_until") or "") > today:
                billed_until = max(billed_until, str(c["billed_until"]))
                continue
            months = _CYCLE_MONTHS.get(str(c.get("billing_cycle") or "monthly"), 1)
            lines = by_currency.setdefault(str(c.get("currency") or "EUR"), [])
            for label, qty, fee in (("Base Retainer", 1, float(c.get("base_monthly_fee") or 0)),
                                    (f"Managed Endpoints ({ep_count})", ep_count, float(c.get("rate_per_endpoint") or 0))):
                if fee > 0 and qty > 0:
                    lines.append({"description": f"{c['name']} — {label}" + (f" × {months} months" if months > 1 else ""),
                                  "qty": qty * months, "unit_price": fee, "total": round(qty * months * fee, 2)})
                    c["billed_until"] = _period_end(now, months)
        # Time entries carry no currency: they go with the customer's (first) contract.
        time_currency = str((contracts[0].get("currency") if contracts else "") or __import__("z9_currency").get_server_currency(data_dir))
        billed_time = [te for te in st.get("time_entries", [])
                       if te.get("customer_id") == cid and te.get("billable") and not te.get("invoiced_id") and float(te.get("amount") or 0) > 0]
        for te in billed_time:
            hrs = round(int(te.get("minutes") or 0) / 60.0, 2)
            by_currency.setdefault(time_currency, []).append(
                {"description": f"Ticket #{te['ticket_id']} ({hrs}h): {te.get('note') or 'Support time'}", "qty": hrs,
                 "unit_price": float(te.get("hourly_rate") or 0), "total": round(float(te["amount"]), 2)})
        invoices = []
        for currency, lines in by_currency.items():
            if lines:
                invoices.append({
                    "id": f"INV-{now.strftime('%Y%m')}-{secrets.token_hex(3).upper()}",
                    "customer_id": cid,
                    "endpoint_count": ep_count,
                    "currency": currency,
                    "lines": lines,
                    "subtotal": round(sum(float(l["total"]) for l in lines), 2),
                    "status": "draft",
                    "issued_at": _now_iso(),
                    "due_at": _now_iso(now + timedelta(days=14)),
                })
        if not invoices:
            if billed_until:
                return {"ok": False, "error": f"This customer is already invoiced until {billed_until}. Create another invoice anyway?",
                        "error_key": "psaErrAlreadyInvoiced", "error_params": {"date": billed_until}}
            # A typo'd or unknown customer used to get an empty 0.00 draft invoice.
            return {"ok": False, "error": "Nothing to invoice: no active contract and no unbilled time for this customer",
                    "error_key": "psaErrNothingToInvoice"}
        for te in billed_time:
            te["invoiced_id"] = next(i["id"] for i in invoices if i["currency"] == time_currency)
        st["invoices"] = invoices + st.get("invoices", [])
        _save(data_dir, st)
    return {"ok": True, "invoice": invoices[0], "invoices": invoices}


def mark_invoice_sent(data_dir: Path, invoice_id: str) -> dict[str, Any]:
    """From now on the customer sees it on the portal, which shows no drafts."""
    with _LOCK:
        st = _load(data_dir)
        inv = next((i for i in st["invoices"] if i.get("id") == invoice_id), None)
        if inv is None:
            return {"ok": False, "error": "Invoice not found"}
        if inv.get("status") == "draft":
            inv.update(status="sent", sent_at=_now_iso())
            _save(data_dir, st)
    return {"ok": True, "invoice": inv}


def get_psa_summary(data_dir: Path) -> dict[str, Any]:
    with _LOCK:
        st = _load(data_dir)
    now = _now_utc()
    open_tkts = []
    breached = 0
    for t in (st.get("dedup_tickets") or {}).values():
        if t.get("status") == "open":
            rec = dict(t)
            due_s = str(t.get("sla_resolve_due") or "").replace("Z", "+00:00")
            is_breach = False
            try:
                if due_s and now > datetime.fromisoformat(due_s):
                    is_breach = True
                    breached += 1
            except Exception:
                pass
            rec["sla_breached"] = is_breach
            open_tkts.append(rec)
    return {
        "ok": True,
        "time_entries": st.get("time_entries", []),
        "contracts": st.get("contracts", []),
        "invoices": st.get("invoices", []),
        "custom_field_defs": st.get("custom_field_defs", []),
        "dedup_open_tickets": open_tkts,
        "sla_breached_count": breached,
    }


def route_psa_summary(req: Any) -> None:
    from z9_rmm_scope_gate import own_rows
    res = get_psa_summary(req.data_dir)
    for key in ("time_entries", "contracts", "invoices", "dedup_open_tickets"):
        res[key] = own_rows(req, res[key])
    for key in ("time_entries", "invoices"):  # the newest of what the role may see
        res[key] = res[key][:50]
    res["sla_breached_count"] = sum(1 for t in res["dedup_open_tickets"] if t.get("sla_breached"))
    req.send(200, res)


def route_psa_time(req: Any) -> None:
    body = req.body(allow_empty=False)
    if _may(req, body.get("customer_id")):
        req.send_result(log_time_entry(req.data_dir, body, actor=req.actor()))


def route_psa_contracts_save(req: Any) -> None:
    body = req.body(allow_empty=False)
    cid = body.get("customer_id")
    if _may(req, cid, _customer_of(req.data_dir, "contracts", str(body.get("id") or "").strip()[:48], cid)):
        req.send_result(save_contract(req.data_dir, body))


def route_psa_invoices_generate(req: Any) -> None:
    from z9_rmm_agent import list_rmm_agents
    body = req.body(allow_empty=False)
    if not _may(req, body.get("customer_id")):
        return
    ags = list_rmm_agents(req.data_dir).get("agents") or []
    req.send_result(generate_invoice(req.data_dir, str(body.get("customer_id") or ""), ags, again=body.get("again") is True))


def route_psa_invoices_sent(req: Any) -> None:
    iid = str(req.body(allow_empty=False).get("id") or "")
    if _may(req, *[c for c in [_customer_of(req.data_dir, "invoices", iid, None)] if c is not None]):
        req.send_result(mark_invoice_sent(req.data_dir, iid), 404)


ROUTES = [
    ("GET", "/api/v56/psa/summary", route_psa_summary, "psa_billing"),
    ("POST", "/api/v56/psa/time", route_psa_time, "psa_billing"),
    ("POST", "/api/v56/psa/contracts/save", route_psa_contracts_save, "psa_billing"),
    ("POST", "/api/v56/psa/invoices/generate", route_psa_invoices_generate, "psa_billing"),
    ("POST", "/api/v56/psa/invoices/sent", route_psa_invoices_sent, "psa_billing", "settings:write"),
]
