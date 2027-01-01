"""The ticket desk as a report: what was opened and completed in a time, what took too long, and how the tickets came in.

z9_scheduled_reports.py makes the page and the CSV file from it, and sends them. Duplicates and spam count nowhere, as in the overview
of the desk (z9_ticket_dashboard.py).
"""
from __future__ import annotations

from collections import Counter
from datetime import datetime as _dt
from pathlib import Path
from typing import Any

from z9_page_text import ui_text
from z9_rmm_roles import in_scope
from z9_ticket_dashboard import _first_answer, _time
from z9_ticket_history import DONE, finishes
from z9_tickets import WAYS_IN, list_tickets

_LABELS = {
    "opened": ("tktRptOpened", "Opened"), "completed": ("tktDashDone", "Completed"), "open_now": ("tktRptNow", "Open now"),
    "over_time_limit": ("tktDashLate", "Over their time limit"), "hours_first_answer": ("tktRptAnswer", "Hours until the first answer"),
    "hours_completion": ("tktRptSolve", "Hours until completion"), "number": ("custFieldFtNumber", "Number"), "title": ("flowBlkCfgTitle", "Title"),
    "customer": ("commonCustomer", "Customer"), "came_in": ("tktVia", "How it came in"), "priority": ("flowBlkCfgPriority", "Priority"),
    "status": ("commonStatus", "Status"), "assigned_to": ("tktAssigned", "Assigned to"), "tickets": ("mobTabTickets", "Tickets"),
}
# The same names as in z9-ticket-desk.js.
_WAYS = {
    "phone": ("tktViaPhone", "They called"), "call": ("tktViaCall", "We called"), "person": ("tktViaPerson", "In person"), "email": ("setCatEmail", "Email"),
    "tray": ("tktViaTray", "Tray icon"), "portal": ("cpTitle", "Customer Portal"), "alert": ("epListFltAlerts", "Alerts"),
    "flow": ("searchAllGrpFlows", "Automation Flows"), "helpdesk": ("tktHelpdesk", "Helpdesk"), "other": ("tktViaOther", "Other"),
}
_STATES = {"open": ("spStateOpen", "Open"), "in_progress": ("searchAllStInProgress", "In Progress"), "pending": ("tktPending", "Waiting"),
           "resolved": ("spStateResolved", "Resolved"), "closed": ("spStateClosed", "Closed")}
_PRIORITIES = {"low": ("mobPrLow", "Low"), "medium": ("mobPrMed", "Medium"), "high": ("mobPrHigh", "High"), "critical": ("mobPrCrit", "Critical")}


def _completed_at(ticket: dict[str, Any]) -> _dt | None:
    """When a ticket that is completed was. One from before Z9 kept the changes of states: when it was last changed."""
    if ticket.get("status") not in DONE:
        return None
    return next((_time(h.get("at")) for h in reversed(ticket.get("history") or []) if finishes(h)), None) or _time(ticket.get("updated_at"))


def _hours(times: list[float]) -> float | str:
    return round(sum(times) / len(times) / 3600, 1) if times else "–"


def ticket_report(data_dir: Path | str, customer_id: str, allowed: Any, period: tuple[_dt, _dt], lang: str) -> dict[str, Any]:
    """period: from the first moment up to the second one. allowed: the customers that the reader may see, None for all."""
    since, until = period

    def within(at: _dt | None) -> bool:
        return bool(at and since <= at < until)

    def name(table: dict[str, tuple[str, str]], key: Any) -> str:
        return ui_text(lang, *table[key]) if key in table else str(key or "")

    n: Counter[str] = Counter()
    ways: Counter[str] = Counter()
    answers, solved, rows = [], [], []
    for t in list_tickets(data_dir)["tickets"]:
        if t.get("merged_into") or t.get("close_reason") in ("spam", "duplicate") or not in_scope(allowed, t.get("customer_id"), t.get("site")):
            continue
        if customer_id not in ("", "all", str(t.get("customer_id") or "")):
            continue
        opened, done, due = _time(t.get("created_at")), _completed_at(t), _time(t.get("sla_due_at"))
        late = bool(due and within(due) and not (done and done <= due))
        answer = _first_answer(t) if t["way_in"] in ("email", "portal", "tray") else None
        n["open_now"] += done is None
        n["opened"] += within(opened)
        n["completed"] += within(done)
        n["over_time_limit"] += late
        ways[t["way_in"]] += within(opened)
        if answer and opened and within(answer[1]):
            answers.append(max(0.0, (answer[1] - opened).total_seconds()))
        if opened and done and within(done):
            solved.append(max(0.0, (done - opened).total_seconds()))
        if within(opened) or within(done) or late:
            rows.append({
                "number": t["id"], "title": t.get("title") or "", "customer": t.get("customer_name") or "", "came_in": name(_WAYS, t["way_in"]),
                "priority": name(_PRIORITIES, t.get("priority")), "status": name(_STATES, t.get("status")), "assigned_to": t.get("assignee") or "",
                "opened": opened.strftime("%Y-%m-%d %H:%M") if opened else "", "completed": done.strftime("%Y-%m-%d %H:%M") if done else "",
                "over_time_limit": ui_text(lang, "epOverYes", "Yes") if late else "",
            })
    last = (until.date() if until.time() != until.time().min else _dt.fromordinal(until.toordinal() - 1).date())  # midnight belongs to the next day
    return {
        "title": f"{ui_text(lang, 'tktRptTitle', 'Ticket report')} {since:%Y-%m-%d} – {last:%Y-%m-%d}",
        "summary": {"opened": n["opened"], "completed": n["completed"], "open_now": n["open_now"], "over_time_limit": n["over_time_limit"],
                    "hours_first_answer": _hours(answers), "hours_completion": _hours(solved)},
        "rows": sorted(rows, key=lambda r: r["opened"]),
        "ways": [{"came_in": name(_WAYS, w), "tickets": ways[w]} for w in sorted(WAYS_IN, key=lambda w: -ways[w]) if ways[w]],
        "labels": {k: ui_text(lang, *v) for k, v in _LABELS.items()},
        "nothing": ui_text(lang, "tktRptNone", "No tickets in this period."),
    }
