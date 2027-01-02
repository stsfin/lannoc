"""The CMDB items that a ticket is about (/api/v57/tickets/items). A ticket keeps the key and the name of each: items = [{"key", "name"}]."""
from __future__ import annotations

from typing import Any

from z9_common import KeyedError
from z9_enterprise_store import _load_state, _now_iso_utc, _save_state, _STATE_LOCK
from z9_tickets import _ticket_owner, _ticket_scope

MOST = 30


def join_items(one: list[dict[str, Any]], more: list[dict[str, Any]]) -> list[dict[str, Any]]:
    there = {x["key"] for x in one}
    return [*one, *(x for x in more if x["key"] not in there)][:MOST]


def chosen_items(req: Any, keys: Any, customer_id: Any) -> list[dict[str, Any]]:
    """The items with these keys, as a ticket keeps them: only those that the caller may see, and none of another customer."""
    from z9_cmdb_items import find_item, load_items
    from z9_register_rights import may
    wanted = [str(k or "") for k in keys][:MOST] if isinstance(keys, list) else []
    if wanted and not may(req, "cmdb:read"):
        raise KeyedError("errNoPermission", "Missing permission: cmdb:read", {"permission": "cmdb:read"})
    items = load_items(req) if wanted else []
    out = []
    for key in dict.fromkeys(wanted):
        item = find_item(items, key)
        if not item:
            raise KeyedError("cmdbErrGone", f"There is no item {key}, or your account may not see it.", {"id": key[:80]})
        if customer_id and item.get("customerId") and item["customerId"] != customer_id:
            raise KeyedError("cmdbErrCustomer", f"{item['name']} belongs to another customer than the ticket.", {"name": item["name"]})
        out.append({"key": item["key"], "name": item["name"]})
    return join_items([], out)


def _route_items(req: Any) -> None:
    """{id, add: [keys], remove: [keys]}"""
    body = req.body(allow_empty=False)
    tid = str(body.get("id") or "")
    owner = _ticket_owner(req.data_dir, tid)
    if not _ticket_scope(req, owner)[0]:
        return
    add = chosen_items(req, body.get("add"), owner[0])
    drop = {str(k) for k in body["remove"]} if isinstance(body.get("remove"), list) else set()
    with _STATE_LOCK:
        st = _load_state(req.data_dir)
        ticket = next((t for t in st.get("tickets") or [] if t.get("id") == tid), None)
        if not ticket:
            raise KeyedError("tktErrGone", "This ticket is no longer there.")
        ticket["items"] = join_items([x for x in ticket.get("items") or [] if x.get("key") not in drop], add)
        ticket["updated_at"] = _now_iso_utc()
        _save_state(req.data_dir, st)
    req.send(200, {"ok": True, "items": ticket["items"]})


# HTTP routes (modules/core/z9_router.py)
ROUTES = [("POST", "/api/v57/tickets/items", _route_items, None)]
