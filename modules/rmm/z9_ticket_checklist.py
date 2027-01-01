"""Checklists of tickets and the templates they come from (/api/v57/tickets/checklist and /checklist-template).

An item of a ticket is {"id", "text", "done_by", "done_at"}, or {"id", "ticket"}: that one is done when the other ticket is. A template is
{"id", "name", "items": [texts], "ways": [...]}. A new ticket gets the templates that name the way it came in (z9_tickets.way_in).
"""
from __future__ import annotations

import secrets
from pathlib import Path
from typing import Any

from z9_common import KeyedError
from z9_enterprise_store import _load_state, _now_iso_utc, _save_state, _STATE_LOCK

_MOST = 100  # items of a list, and templates


def _texts(value: Any) -> list[str]:
    rows = value if isinstance(value, list) else str(value or "").splitlines()
    return [x for x in (" ".join(str(r).split())[:200] for r in rows) if x]


def _fits(rows: list[Any]) -> list[Any]:
    if len(rows) > _MOST:
        raise KeyedError("tktListErrFull", f"A checklist can have {_MOST} items at most.", {"n": _MOST})
    return rows


def _items(texts: list[str]) -> list[dict[str, Any]]:
    return [{"id": f"item_{secrets.token_hex(4)}", "text": x} for x in texts]


def find_template(st: dict[str, Any], ref: Any) -> dict[str, Any] | None:
    """By its ID or, as in a flow, by its name."""
    ref = str(ref or "").strip()
    return next((x for x in st.get("checklist_templates") or [] if ref and (x["id"] == ref or x["name"].casefold() == ref.casefold())), None)


def first_items(st: dict[str, Any], way: str, ref: Any = "") -> list[dict[str, Any]]:
    """What a new ticket begins with: the template that was chosen for it, and those for the way it came in."""
    chosen = find_template(st, ref)
    use = [*([chosen] if chosen else []), *(x for x in st.get("checklist_templates") or [] if way in x.get("ways", []) and x is not chosen)]
    return _items([text for x in use for text in x["items"]])[:_MOST]


def change_checklist(data_dir: Path | str, body: dict[str, Any], actor: str) -> dict[str, Any]:
    """add: texts, use: a template, add_ticket: another ticket. Or for one item: done, text, move (-1 is up, 1 is down) or remove."""
    with _STATE_LOCK:
        st = _load_state(data_dir)
        ticket = next((t for t in st.get("tickets") or [] if t.get("id") == body.get("id")), None)
        if not ticket:
            raise KeyedError("tktErrGone", "This ticket is no longer there.")
        rows = list(ticket.get("checklist") or [])
        if body.get("item"):
            at = next((i for i, x in enumerate(rows) if x["id"] == body["item"]), -1)
            if at < 0:
                raise KeyedError("tktListErrGone", "This item is no longer there.")
            item = rows[at]
            if item.get("ticket") and ("done" in body or "text" in body):
                raise ValueError("This item is a ticket: it is done when that one is, and has its title.")
            if "done" in body:
                for k in ("done_by", "done_at"):
                    item.pop(k, None)
                if body["done"]:
                    item.update(done_by=actor, done_at=_now_iso_utc())
            if "text" in body:
                item["text"] = (_texts([body["text"]]) or [item["text"]])[0]
            if body.get("move"):
                rows.insert(max(0, at + (1 if int(body["move"]) > 0 else -1)), rows.pop(at))
            if body.get("remove"):
                rows.pop(at)
        elif body.get("add_ticket"):
            far = str(body["add_ticket"])
            if far == ticket["id"] or not any(t.get("id") == far for t in st["tickets"]):
                raise ValueError("Name another ticket.")
            if all(x.get("ticket") != far for x in rows):
                rows.append({"id": f"item_{secrets.token_hex(4)}", "ticket": far})
        else:
            template = find_template(st, body.get("use"))
            if body.get("use") and not template:
                raise KeyedError("tktListErrGone", "This item is no longer there.")
            rows += _items(template["items"] if template else _texts(body.get("add")))
        ticket["checklist"] = _fits(rows)
        ticket["updated_at"] = _now_iso_utc()
        _save_state(data_dir, st)
    return {"ok": True, "checklist": rows}


def save_template(data_dir: Path | str, body: dict[str, Any]) -> dict[str, Any]:
    """Makes or changes a template; delete: true takes it away. Tickets that have its items keep them."""
    from z9_tickets import WAYS_IN
    with _STATE_LOCK:
        st = _load_state(data_dir)
        rows = st.get("checklist_templates") or []
        old = next((x for x in rows if x["id"] == body.get("id")), None)
        if body.get("delete"):
            st["checklist_templates"] = [x for x in rows if x is not old]
            _save_state(data_dir, st)
            return {"ok": True}
        name, items = " ".join(str(body.get("name") or "").split())[:80], _fits(_texts(body.get("items")))
        if not name or not items:
            raise ValueError("A template needs a name and at least one item.")
        if find_template(st, name) not in (None, old):
            raise KeyedError("tktListErrName", "There is already a template with this name.")
        ways = body["ways"] if isinstance(body.get("ways"), list) else []
        new = {"id": old["id"] if old else f"list_{secrets.token_hex(4)}", "name": name, "items": items, "ways": [x for x in WAYS_IN if x in ways]}
        st["checklist_templates"] = _fits([new if x is old else x for x in rows] + ([] if old else [new]))
        _save_state(data_dir, st)
    return {"ok": True, "template": new}


def templates(data_dir: Path | str) -> list[dict[str, Any]]:
    with _STATE_LOCK:
        return sorted(_load_state(data_dir).get("checklist_templates") or [], key=lambda x: x["name"].casefold())


def _route_checklist(req: Any) -> None:
    from z9_tickets import _ticket_owner, _ticket_scope
    body = req.body(allow_empty=False)
    if _ticket_scope(req, *[_ticket_owner(req.data_dir, body[k]) for k in ("id", "add_ticket") if body.get(k)])[0]:
        req.send_result(change_checklist(req.data_dir, body, req.actor()))


def _route_template(req: Any) -> None:
    from z9_tickets import _ticket_scope
    body = req.body(allow_empty=False)
    if _ticket_scope(req)[1] is not None:  # templates are for the tickets of every customer
        req.send(403, {"ok": False, "error_key": "commonErrScope", "error": "Your role is limited to some customers. It can only change what belongs to them."})
        return
    req.send_result(save_template(req.data_dir, body))


ROUTES = [
    ("POST", "/api/v57/tickets/checklist", _route_checklist, None),
    ("POST", "/api/v57/tickets/checklist-template", _route_template, None),
]
