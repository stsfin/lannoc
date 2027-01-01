"""The texts of the e-mails that Z9 sends to customers by itself (/api/mail/tickets/texts): the ones of Z9, or your own.

Own texts are in the settings under "ticketMailTexts". In them {id}, {title} and {name} stand for the number and title of the ticket and
the name of the customer. Without an own text, the one of Z9 goes out in the language of the customer.
"""
from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from z9_mail_account import admin
from z9_page_text import fmt_text, resolve_report_lang
from z9_rmm_customers import list_customers

MAX_TEXT = 2000
# received: an e-mail opened a ticket. logged: a technician entered it, for somebody who called. done: the ticket is completed.
STANDARD = {
    "received": ("tktMailGotIt", "We have received your message. Its number is {id}. To add something, reply to this e-mail."),
    "logged": ("tktMailLogged", "We have opened a ticket for your request. Its number is {id}. To add something, reply to this e-mail."),
    "done": ("tktMailDone", "Your request {id} has been completed. If something is still missing, reply to this e-mail."),
}


def own_texts(settings: dict[str, Any]) -> dict[str, str]:
    saved = settings.get("ticketMailTexts")
    return {k: str(saved[k]) for k in STANDARD if saved.get(k)} if isinstance(saved, dict) else {}


def _filled(text: str, values: dict[str, str]) -> str:
    """In one go: a title that contains "{name}" stays as it is. Without a name, "Hello {name}," becomes "Hello,"."""
    def put(m: re.Match[str]) -> str:
        value = values[m[2]]
        return m[1] + value if value else ""
    return re.sub(r"([ \t]?)\{(id|title|name)\}", put, text)


def text_for(data_dir: Path | str, settings: dict[str, Any], kind: str, ticket: dict[str, Any]) -> str:
    customer = next((c for c in list_customers(Path(data_dir))["customers"] if c["id"] == ticket.get("customer_id")), None) if ticket.get("customer_id") else None
    name = str(ticket.get("customer_name") or "")
    return _filled(own_texts(settings).get(kind) or fmt_text(resolve_report_lang(settings, customer=customer), *STANDARD[kind]),
                   {"id": str(ticket["id"]), "title": str(ticket.get("title") or ""), "name": "" if "@" in name else name})  # an address is no name


def _route_texts(req: Any) -> None:
    if admin(req):
        req.send(200, {"ok": True, "own": own_texts(req.settings())})


def _route_texts_save(req: Any) -> None:
    given = req.body(allow_empty=False).get("own")
    if not isinstance(given, dict):
        raise ValueError("own must be an object with texts for: " + ", ".join(STANDARD))
    texts = {k: "\n".join(x.rstrip() for x in str(given.get(k) or "")[:MAX_TEXT].splitlines()).strip() for k in STANDARD}

    def _mut(cur: dict[str, Any]) -> None:
        cur["ticketMailTexts"] = {k: v for k, v in texts.items() if v}

    req.update_settings(_mut)
    req.send(200, {"ok": True, "own": own_texts(req.settings())})


ROUTES = [
    ("GET", "/api/mail/tickets/texts", _route_texts, None),
    ("POST", "/api/mail/tickets/texts", _route_texts_save, None),
]
