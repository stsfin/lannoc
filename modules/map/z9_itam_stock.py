"""What is in stock (/api/itam/stock*): things that are counted and have no entry of their own, such as patch cords or mice, and how many pieces of
equipment of each model wait in storage.

{"stock": [{"id", "name", "place", "customerId", "count", "min", "price", "log": [{"at", "by", "change", "who"}]}]} in itam.json (z9_itam_assets.py)
"""
from __future__ import annotations

import secrets
from typing import Any

from z9_common import KeyedError, number_between
from z9_itam_assets import change_itam, day, is_equipment, line, read_itam, today

_MOST, _MOST_LOG, _MOST_PIECES = 2000, 100, 1_000_000


def _mine(req: Any) -> Any:
    from z9_register_rights import customers_of
    from z9_rmm_roles import in_scope
    scope = customers_of(req)
    return lambda x: in_scope(scope, x.get("customerId"), "")


def _find(rows: list[dict[str, Any]], row_id: Any, mine: Any) -> dict[str, Any]:
    row = next((x for x in rows if x["id"] == str(row_id or "") and mine(x)), None)
    if row is None:
        raise KeyedError("itamErrGone", "It is no longer there. Somebody else may have deleted it.")
    return row


def on_the_shelf(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The equipment in storage, counted by model."""
    out: dict[tuple[str, str], dict[str, Any]] = {}
    for i in items:
        if i.get("stage") == "stock" and is_equipment(i):
            model = " ".join(x for x in (i.get("vendor"), i.get("model")) if x) or i["name"]
            row = out.setdefault((i["kind"], model.lower()), {"kind": i["kind"], "model": model, "items": []})
            row["items"].append({"key": i["key"], "name": i["name"]})
    return sorted(out.values(), key=lambda r: r["model"].lower())


def _route_stock(req: Any) -> None:
    from z9_cmdb_items import load_items
    from z9_cmdb_store import read_store
    from z9_currency import get_server_currency_info
    mine = _mine(req)
    req.send(200, {"ok": True, "stock": [x for x in read_itam(req.data_dir)["stock"] if mine(x)], "shelf": on_the_shelf(load_items(req)),
                   "types": read_store(req.data_dir)["types"], **get_server_currency_info(saved=req.settings())})


def _route_save(req: Any) -> None:
    body, mine = req.body(allow_empty=False), _mine(req)
    new = {"name": line(body.get("name"), 120), "place": line(body.get("place"), 120), "customerId": line(body.get("customerId"), 64),
           "min": int(number_between("min", body.get("min") or 0, 0, _MOST_PIECES)), "price": number_between("price", body.get("price") or 0, 0, 1_000_000_000)}
    if not new["name"]:
        raise KeyedError("commonErrName", "Enter a name.")
    if not mine(new):
        raise KeyedError("commonErrScope", "Your role is limited to some customers. It can only change what belongs to them.")

    def run(doc: dict[str, Any]) -> str:
        if body.get("id"):
            row = _find(doc["stock"], body["id"], mine)
        else:
            if len(doc["stock"]) >= _MOST:
                raise KeyedError("cmdbErrFull", f"No more than {_MOST} are possible.", {"n": _MOST})
            start = int(number_between("count", body.get("count") or 0, 0, _MOST_PIECES))
            row = {"id": secrets.token_hex(6), "count": start, "log": [{"at": today(), "by": req.actor(), "change": start, "who": ""}] if start else []}
            doc["stock"].append(row)
        row.update(new)
        return row["id"]
    req.send(200, {"ok": True, "id": change_itam(req.data_dir, run)})


def _route_book(req: Any) -> None:
    """{id, change, who}: pieces put in (more than 0) or taken out (less than 0), and for whom or from where."""
    body, mine = req.body(allow_empty=False), _mine(req)
    change = int(number_between("change", body.get("change"), -_MOST_PIECES, _MOST_PIECES))
    if not change:
        raise KeyedError("itamErrPieces", "Enter how many pieces.")
    entry = {"at": day(body.get("at"), today()), "by": req.actor(), "change": change, "who": line(body.get("who"), 160)}

    def run(doc: dict[str, Any]) -> int:
        row = _find(doc["stock"], body.get("id"), mine)
        if row["count"] + change < 0:
            raise KeyedError("itamErrShort", f"There are only {row['count']}.", {"n": row["count"]})
        row["count"] += change
        row["log"] = [*row["log"], entry][-_MOST_LOG:]
        return row["count"]
    req.send(200, {"ok": True, "count": change_itam(req.data_dir, run)})


def _route_delete(req: Any) -> None:
    body, mine = req.body(allow_empty=False), _mine(req)
    change_itam(req.data_dir, lambda doc: doc["stock"].remove(_find(doc["stock"], body.get("id"), mine)))
    req.send(200, {"ok": True})


# HTTP routes (modules/core/z9_router.py)
ROUTES = [
    ("GET", "/api/itam/stock", _route_stock, None, "itam:read"),
    ("POST", "/api/itam/stock/save", _route_save, None, "itam:write"),
    ("POST", "/api/itam/stock/book", _route_book, None, "itam:write"),
    ("POST", "/api/itam/stock/delete", _route_delete, None, "itam:write"),
]
