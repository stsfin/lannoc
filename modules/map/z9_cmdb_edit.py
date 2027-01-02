"""Saving what people write into the CMDB (/api/cmdb/item/save, delete, details and need, /api/cmdb/type/*), with its line in the history."""
from __future__ import annotations

from typing import Any

from z9_cmdb_items import find_item, load_items
from z9_cmdb_store import delete_item, delete_type, save_details, save_item, save_type, set_need
from z9_common import KeyedError
from z9_device_history import add_changes, forget_changes, now_text
from z9_itam_assets import forget


def wanted(items: list[dict[str, Any]], ref: Any) -> dict[str, Any]:
    item = find_item(items, str(ref or ""))
    if not item:
        raise KeyedError("cmdbErrGone", f"There is no item {ref}, or your account may not see it.", {"id": str(ref)[:80]})
    return item


def record(req: Any, item: dict[str, Any], rows: list[dict[str, Any]]) -> None:
    now, who = now_text(), req.actor()
    if rows:  # the history of a device is under its id alone
        add_changes(req.data_dir, {item.get("nodeId") or item.get("formerNode") or item["key"]: [{"ts": now, "by": who, "from": "", "to": "", **r} for r in rows]})


def _route_save(req: Any) -> None:
    """Makes an item, or changes the name, type, customer and site of one that people made."""
    from z9_msp_fleet_data import customer_scope
    from z9_rmm_roles import in_scope
    body = req.body(allow_empty=False)
    if body.get("id"):
        wanted(load_items(req), f"item:{body['id']}")
    if not in_scope(customer_scope(req), body.get("customerId"), body.get("site")):
        raise KeyedError("commonErrScope", "Your role is limited to some customers. It can only change what belongs to them.")
    row, before = save_item(req.data_dir, body)
    key = f"item:{row['id']}"
    if before is None:
        record(req, {"key": key}, [{"field": "item_added", "to": row["name"]}])
    elif before["name"] != row["name"]:
        record(req, {"key": key}, [{"field": "name", "from": before["name"], "to": row["name"]}])
    req.send(200, {"ok": True, "key": key})


def _route_delete(req: Any) -> None:
    item = wanted(load_items(req), req.body(allow_empty=False).get("key"))
    if not (item.get("ownItem") or item.get("kept")):
        raise ValueError("Only items that somebody made here, and what is left of a device that is gone, can be deleted here.")
    delete_item(req.data_dir, item["key"])
    forget(req.data_dir, item)
    forget_changes(req.data_dir, item.get("formerNode") or item["key"])
    req.send(200, {"ok": True})


def _route_details(req: Any) -> None:
    body = req.body(allow_empty=False)
    item = wanted(load_items(req), body.get("key"))
    changed = save_details(req.data_dir, item, body)
    record(req, item, [{"field": field, "from": a or ("—" if b else ""), "to": b or ("—" if a else "")} for field, a, b in changed])
    req.send(200, {"ok": True, "changed": [field for field, _, _ in changed]})


def _route_need(req: Any) -> None:
    """{key, other, rel}: the item needs the other one. rel "" takes that away, also for one that is gone."""
    body = req.body(allow_empty=False)
    items = load_items(req)
    item, rel = wanted(items, body.get("key")), str(body.get("rel") or "")
    gone = next((f for f in item["faults"] if f.get("need") and f["need"] == body.get("other")), None)
    other = {"key": gone["need"], "name": gone["name"]} if gone and not rel else wanted(items, body.get("other"))
    if set_need(req.data_dir, item, other, rel):
        record(req, item, [{"field": "need_added" if rel else "need_removed", "to": other["name"]}])
    req.send(200, {"ok": True})


def _route_type_save(req: Any) -> None:
    req.send(200, {"ok": True, "type": save_type(req.data_dir, req.body(allow_empty=False))})


def _route_type_delete(req: Any) -> None:
    delete_type(req.data_dir, str(req.body(allow_empty=False).get("id") or ""))
    req.send(200, {"ok": True})


# HTTP routes (modules/core/z9_router.py)
ROUTES = [
    ("POST", "/api/cmdb/item/save", _route_save, None),
    ("POST", "/api/cmdb/item/delete", _route_delete, None),
    ("POST", "/api/cmdb/item/details", _route_details, None),
    ("POST", "/api/cmdb/item/need", _route_need, None),
    ("POST", "/api/cmdb/type/save", _route_type_save, None),
    ("POST", "/api/cmdb/type/delete", _route_type_delete, None),
]
