"""The numbers of the ticket desk (GET /api/v57/tickets/dashboard): my own beside the average of everybody who has tickets, how the tickets
came in, and what happened last. Only from the tickets that the caller may see.

The time until the first answer is counted for tickets in which a customer waits: by e-mail, from the portal or the tray icon. Duplicates
and spam count nowhere.
"""
from __future__ import annotations

from collections import Counter, defaultdict
from datetime import datetime as _dt, timedelta, timezone
from pathlib import Path
from typing import Any, Callable

from z9_ticket_history import DONE, finishes, reopens
from z9_tickets import _FROM_OUTSIDE, _ticket_scope, list_tickets

_LAST = 15
_COUNTS = ("have", "in_progress", "overdue", "done", "reopened")


def _time(value: Any) -> _dt | None:
    try:
        at = _dt.fromisoformat(str(value or "").replace("Z", "+00:00"))
    except ValueError:
        return None
    return at if at.tzinfo else at.replace(tzinfo=timezone.utc)


def _first_answer(ticket: dict[str, Any]) -> tuple[str, _dt] | None:
    """Who answered first, and when. Without an address nobody can write to the customer: then the first note of a technician counts."""
    for n in ticket.get("notes") or []:
        by, at = str(n.get("author") or ""), _time(n.get("at"))
        if at and by and not by.startswith((*_FROM_OUTSIDE, "psa:")) and (n.get("mailed_to") or not ticket.get("requester_email")):
            return by, at
    return None


def _events(ticket: dict[str, Any]) -> list[dict[str, Any]]:
    """What happened: created, customer (wrote), answer (sent by e-mail), note, reopened, or the new state."""
    res = [{"at": ticket.get("created_at"), "by": ticket.get("created_by"), "what": "created"}]
    for n in ticket.get("notes") or []:
        if not n.get("from_ticket"):
            outside = str(n.get("author") or "").startswith(_FROM_OUTSIDE)
            res.append({"at": n.get("at"), "by": n.get("author"), "what": "customer" if outside else "answer" if n.get("mailed_to") else "note"})
    res += [{"at": h.get("at"), "by": h.get("by"), "what": "reopened" if reopens(h) else h.get("to")} for h in ticket.get("history") or []]
    return [{**e, "id": ticket["id"], "title": ticket.get("title") or ""} for e in res if _time(e["at"])]


def dashboard(tickets: list[dict[str, Any]], me: str, name_of: Callable[[str], str], days: int) -> dict[str, Any]:
    """name_of: the same name for everything that one person is called in tickets."""
    since = _dt.now(timezone.utc) - timedelta(days=days)
    counts: dict[str, Counter[str]] = defaultdict(Counter)
    waits: dict[str, list[float]] = defaultdict(list)
    ways: Counter[str] = Counter()

    def recent(value: Any) -> bool:
        at = _time(value)
        return bool(at and at >= since)

    for t in tickets:
        if t.get("merged_into") or t.get("close_reason") in ("spam", "duplicate"):
            continue
        if recent(t.get("created_at")):
            ways[t["way_in"]] += 1
        opened, answer = _time(t.get("created_at")), _first_answer(t) if t["way_in"] in ("email", "portal", "tray") else None
        if answer and opened and answer[1] >= since:
            waits[name_of(answer[0])].append(max(0.0, (answer[1] - opened).total_seconds()))
        who = name_of(str(t.get("assignee") or ""))
        if not who:
            continue
        if t.get("status") not in DONE:
            counts[who].update(have=1, in_progress=int(t.get("status") == "in_progress"), overdue=int(bool(t.get("sla_breached"))))
        changes = [h for h in t.get("history") or [] if recent(h.get("at"))]
        counts[who].update(done=int(t.get("status") in DONE and any(map(finishes, changes))), reopened=int(any(map(reopens, changes))))
    people = [who for who, c in counts.items() if +c]
    every = [x for xs in waits.values() for x in xs]
    mine, own = counts.get(name_of(me), Counter()), waits.get(name_of(me), [])
    return {
        "mine": {**{k: mine[k] for k in _COUNTS}, "answer": sum(own) / len(own) if own else None},
        "average": {**{k: round(sum(counts[p][k] for p in people) / len(people), 1) if people else 0 for k in _COUNTS}, "answer": sum(every) / len(every) if every else None},
        "people": len(people),
        "ways": dict(ways.most_common()),
        "events": sorted((e for t in tickets for e in _events(t)), key=lambda e: _time(e["at"]), reverse=True)[:_LAST],
    }


def _route_dashboard(req: Any) -> None:
    from z9_my_account import people
    from z9_rmm_customers import list_customers
    from z9_rmm_roles import in_scope
    _, scope = _ticket_scope(req)
    customer, site = req.query("customer").strip(), req.query("site").strip()
    days = {"7": 7, "90": 90}.get(req.query("days").strip(), 30)
    known = {c["id"] for c in list_customers(Path(req.data_dir))["customers"]} if customer == "-" else set()
    names = {n.casefold(): p["username"].casefold() for p in people(req.data_dir, req.settings()) for n in (p["displayName"], *p["names"]) if n}

    def shown(t: dict[str, Any]) -> bool:
        cid, where = str(t.get("customer_id") or ""), str(t.get("site") or "").strip()
        return ((scope is None or in_scope(scope, cid, t.get("site"))) and (cid not in known if customer == "-" else customer in ("", cid))
                and (not site or not where or where == site))
    rows = [t for t in list_tickets(req.data_dir)["tickets"] if shown(t)]
    req.send(200, {"ok": True, "days": days, **dashboard(rows, req.actor(), lambda n: names.get(n.casefold(), n.casefold()), days)})


ROUTES = [("GET", "/api/v57/tickets/dashboard", _route_dashboard, None)]
