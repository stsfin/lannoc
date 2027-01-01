"""Tickets that wait until a date (/api/v57/tickets/pending). Then they come back as open, or close by themselves.

The ticket keeps {"pending_until", "pending_then": "open" or "close", "pending_since"}. Any other state takes them away (z9_tickets).
"""
from __future__ import annotations

from datetime import datetime as _dt, timezone
from pathlib import Path
from typing import Any, Callable

from z9_common import KeyedError
from z9_enterprise_store import _load_state, _now_iso_utc, _save_state, _STATE_LOCK
from z9_tickets import _FROM_OUTSIDE, _ticket_owner, _ticket_scope, update_ticket


def _time(value: Any) -> _dt | None:
    try:
        at = _dt.fromisoformat(str(value or "").replace("Z", "+00:00"))
    except ValueError:
        return None
    return at if at.tzinfo else at.replace(tzinfo=timezone.utc)


def wait_until(data_dir: Path | str, body: dict[str, Any], actor: str) -> dict[str, Any]:
    """Lets a ticket wait. until: a time with its zone, or "" for no date. then: "open" or "close"."""
    until = _time(body.get("until"))
    if body.get("until") and not until:
        raise ValueError("until must be a time such as 2027-01-31T08:00:00Z.")
    if until and until <= _dt.now(timezone.utc):
        raise KeyedError("tktPendErrPast", "Choose a time in the future.")
    res = update_ticket(data_dir, {"id": body.get("id"), "status": "pending"}, actor=actor)
    if not res.get("ok"):
        return res
    with _STATE_LOCK:
        st = _load_state(data_dir)
        ticket = next(t for t in st["tickets"] if t["id"] == res["ticket"]["id"])
        for k in ("pending_until", "pending_then", "pending_since"):
            ticket.pop(k, None)
        if until:
            ticket.update(pending_until=until.astimezone(timezone.utc).isoformat(), pending_then="close" if body.get("then") == "close" else "open",
                          pending_since=_now_iso_utc())
        _save_state(data_dir, st)
    return {**res, "ticket": ticket}


def come_back(data_dir: Path | str, tell: Callable[[dict[str, Any]], Any]) -> list[str]:
    """Once a minute: opens or closes the tickets whose date has come. tell gets those that are open again."""
    now = _dt.now(timezone.utc)
    with _STATE_LOCK:
        due = [dict(t) for t in _load_state(data_dir).get("tickets") or [] if t.get("status") == "pending" and (_time(t.get("pending_until")) or now) < now]
    for t in due:
        since = _time(t.get("pending_since")) or now
        # Somebody has to read what the customer wrote meanwhile, so such a ticket doesn't close.
        answered = any(str(n.get("author") or "").startswith(_FROM_OUTSIDE) and (_time(n.get("at")) or now) >= since for n in t.get("notes") or [])
        closes = t.get("pending_then") == "close" and not answered
        res = update_ticket(data_dir, {"id": t["id"], **({"status": "closed", "close_reason": "no_reply"} if closes else {"status": "open"})}, actor="z9")
        if res.get("ok") and not closes:
            tell(res["ticket"])
    return [t["id"] for t in due]


def _route_pending(req: Any) -> None:
    body = req.body(allow_empty=False)
    if _ticket_scope(req, _ticket_owner(req.data_dir, body.get("id")))[0]:
        req.send_result(wait_until(req.data_dir, body, req.actor()))


ROUTES = [("POST", "/api/v57/tickets/pending", _route_pending, None)]
