"""What an incident has to do with (/api/v28/incidents/link and ticket): items of the CMDB, tickets, and a new ticket made from it.
An incident keeps items = [{"key", "name"}] and tickets = [numbers], beside the devices that Z9 saw go offline (affectedNodes)."""
from __future__ import annotations

from pathlib import Path
from typing import Any

from z9_common import KeyedError
from z9_incident_log import _incidents_lock, _load_incidents_raw, _save_incidents_raw

_MOST = 30
_PRIORITY = {"critical": "critical", "warning": "high", "info": "low"}


def _node_ids(inc: dict[str, Any]) -> list[str]:
    return [str(n.get("id")) for n in inc.get("affectedNodes") or [] if isinstance(n, dict) and n.get("id")]


def _short(inc: dict[str, Any]) -> dict[str, Any]:
    return {**{k: str(inc.get(k) or "") for k in ("id", "title", "titleKey", "status", "severity", "startedAt")}, "titleParams": inc.get("titleParams") or {}}


def incidents_of(data_dir: Path, keys: list[str]) -> list[dict[str, Any]]:
    """The incidents that name one of these items, the newest first."""
    mine = set(keys)
    return [_short(i) for i in _load_incidents_raw(Path(data_dir))
            if mine.intersection(x.get("key") for x in i.get("items") or []) or mine.intersection(f"device:{n}" for n in _node_ids(i))]


def incidents_by_ticket(data_dir: Path | str) -> dict[str, list[dict[str, Any]]]:
    out: dict[str, list[dict[str, Any]]] = {}
    for inc in _load_incidents_raw(Path(data_dir)):
        for tid in inc.get("tickets") or []:
            out.setdefault(str(tid), []).append(_short(inc))
    return out


def tickets_for(req: Any, incidents: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """Title and state of the tickets in these incidents, as far as the caller may see them. A merged one leads to where it went."""
    wanted = {str(t) for i in incidents for t in i.get("tickets") or []}
    if not wanted:
        return {}
    from z9_msp_fleet_data import customer_scope
    from z9_rmm_roles import in_scope
    from z9_tickets import final_ticket, list_tickets
    scope, rows = customer_scope(req), list_tickets(req.data_dir)["tickets"]
    out = {}
    for t in rows:
        if t.get("id") in wanted:
            now = final_ticket(rows, t) or t
            if in_scope(scope, now.get("customer_id"), now.get("site")):
                out[t["id"]] = {"id": now["id"], "title": now.get("title") or "", "status": now.get("status") or "open"}
    return out


def _change(data_dir: Path, inc_id: Any, run: Any) -> dict[str, Any]:
    with _incidents_lock:
        incidents = _load_incidents_raw(data_dir)
        inc = next((x for x in incidents if x.get("id") == str(inc_id or "")), None)
        if inc is None:
            raise KeyedError("incErrGone", "This incident is no longer there.")
        run(inc)
        _save_incidents_raw(data_dir, incidents)
        return dict(inc)


def _route_link(req: Any) -> None:
    """{id, items: [keys] to add, ticket: number to add, removeItem: key, removeTicket: number}"""
    from z9_ticket_cmdb import chosen_items, join_items
    from z9_tickets import _ticket_owner, _ticket_scope, list_tickets
    body = req.body(allow_empty=False)
    items, tid = chosen_items(req, body.get("items"), ""), str(body.get("ticket") or "")
    if tid:
        if all(t.get("id") != tid for t in list_tickets(req.data_dir)["tickets"]):
            raise KeyedError("tktErrGone", "This ticket is no longer there.")
        if not _ticket_scope(req, _ticket_owner(req.data_dir, tid))[0]:
            return

    def run(inc: dict[str, Any]) -> None:
        inc["items"] = join_items([x for x in inc.get("items") or [] if x.get("key") != body.get("removeItem")], items)
        inc["tickets"] = list(dict.fromkeys([*(x for x in inc.get("tickets") or [] if x != body.get("removeTicket")), *([tid] if tid else [])]))[:_MOST]
    req.send(200, {"ok": True, "incident": _change(req.data_dir, body.get("id"), run)})


def _route_ticket(req: Any) -> None:
    """{id, title}: a ticket for the incident, with its notes, and its devices and items. title: as the page shows it, in the language of whoever asks."""
    from z9_cmdb_items import find_item, load_items
    from z9_ticket_cmdb import join_items
    from z9_tickets import create_ticket
    body = req.body(allow_empty=False)
    inc = next((x for x in _load_incidents_raw(req.data_dir) if x.get("id") == str(body.get("id") or "")), None)
    if inc is None:
        raise KeyedError("incErrGone", "This incident is no longer there.")
    known = load_items(req)
    there = [i for i in (find_item(known, f"device:{n}") for n in _node_ids(inc)) if i]
    res = create_ticket(req.data_dir, {
        "title": str(body.get("title") or inc.get("title") or ""),
        "description": "\n\n".join(x for x in (str(inc.get("rootCause") or ""), str(inc.get("resolution") or "")) if x),
        "priority": _PRIORITY.get(str(inc.get("severity")), "medium"), "source": "alert",
        "cmdb_items": join_items([{"key": i["key"], "name": i["name"]} for i in there], inc.get("items") or []),
    }, actor=req.actor())
    if res.get("ok"):
        tid = res["ticket"]["id"]
        _change(req.data_dir, inc["id"], lambda x: x.update(tickets=[*(x.get("tickets") or []), tid][-_MOST:]))
    req.send_result(res)


# HTTP routes (modules/core/z9_router.py)
ROUTES = [
    ("POST", "/api/v28/incidents/link", _route_link, None),
    ("POST", "/api/v28/incidents/ticket", _route_ticket, None),
]
