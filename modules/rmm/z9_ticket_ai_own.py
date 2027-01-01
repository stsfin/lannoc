"""Writing tools with the team's own instructions (GET and POST /api/v51/ai/ticket-writing), in the writing menu of a ticket after those that
Z9 brings. An administrator writes them at Settings, Local AI. Saved as "ticketWriting" in the settings: [{"id", "name", "do"}]."""
from __future__ import annotations

import secrets
from typing import Any

from z9_common import KeyedError
from z9_mail_account import admin

_MOST = 10
# There until an administrator saves the list for the first time. The page shows it in its own language (z9-ticket-ai.js).
EXAMPLE = {"id": "example", "name": "Full e-mail from my notes",
           "do": "Write a complete, polite e-mail to the customer from these bullet points or this short summary. Use a greeting, short paragraphs and a closing line. "
                 "Add no facts, dates or promises that are not in the text."}


def own_tools(settings: dict[str, Any]) -> list[dict[str, str]]:
    rows = settings.get("ticketWriting", [EXAMPLE])
    return [x for x in rows if isinstance(x, dict) and x.get("id")] if isinstance(rows, list) else []


def checked(rows: Any) -> list[dict[str, str]]:
    res = []
    for x in rows if isinstance(rows, list) else []:
        name, do = " ".join(str(x.get("name") or "").split())[:60], str(x.get("do") or "").strip()[:1000]
        if not name and not do:
            continue
        if not name or not do:
            raise KeyedError("tktAiOwnErr", "Each writing tool needs a name and an instruction.")
        known = str(x.get("id") or "")[:16]
        res.append({"id": known if known and known != "example" else secrets.token_hex(4), "name": name, "do": do})
    if len(res) > _MOST:
        raise KeyedError("tktAiOwnErrMany", f"There can be {_MOST} writing tools at most.", {"n": _MOST})
    return res


def _route_get(req: Any) -> None:
    if admin(req):
        req.send(200, {"ok": True, "tools": own_tools(req.settings())})


def _route_save(req: Any) -> None:
    rows = checked(req.body(allow_empty=False).get("tools"))
    req.update_settings(lambda cur: cur.update(ticketWriting=rows))
    req.send(200, {"ok": True, "tools": rows})


ROUTES = [
    ("GET", "/api/v51/ai/ticket-writing", _route_get, None),
    ("POST", "/api/v51/ai/ticket-writing", _route_save, None),
]
