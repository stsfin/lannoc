"""IT asset management (/api/itam/assets, purchase, hand-out, return, dispose, options): what was paid for the equipment in the CMDB, what it is worth today, who has it,
and how it was disposed of.

Every asset is an item of the CMDB, so its ID, label, tickets and history are there. This is what is added to it, under the key of the item (the
document itam.json of z9_data_store.py):
{"assets": {key: {"price", "purchaseDate", "warrantyEnd", "serial", "vendor", "model", "supplier", "invoice", "years",
                  "loans": [{"person", "customerId", "customer", "site", "from", "due", "to", "note"}], "disposal": {"at", "how", "note"},
                  "last": what it was called when it was last seen, "gone": the day it left the map}},
 "options": {"depreciation": {"years"}}}
The price, the dates and the serial number of a device on the map are on the map, as the asset register has them (z9_asset_register.py).
"""
from __future__ import annotations

import datetime
from pathlib import Path
from typing import Any, Callable

import z9_data_store
from z9_cmdb_store import HARDWARE, all_keys, details_of, read_store, save_details
from z9_common import KeyedError, number_between, to_float

DOC = "itam.json"
HOW = ("sold", "recycled", "given_away", "returned", "lost", "destroyed")
NOT_EQUIPMENT = ("cable", "os", "application", "database", "service", "cloud", "saas")
OUT = ("retired", "disposed")
_WORDS = {"serial": 64, "vendor": 80, "model": 120, "supplier": 120, "invoice": 80}
_MOST_LOANS = 100
_LAST = ("name", "kind", "category", "vendor", "model", "serial", "customerId", "site", "place", "agentId", "hostname", "price", "purchaseDate", "warrantyEnd")


def read_itam(data_dir: Path | str) -> dict[str, Any]:
    return z9_data_store.read(data_dir, DOC)


def change_itam(data_dir: Path | str, run: Callable[[dict[str, Any]], Any]) -> Any:
    return z9_data_store.change(data_dir, DOC, run)


def line(value: Any, most: int) -> str:
    return " ".join(str(value or "").split())[:most]


def day(value: Any, empty: str = "") -> str:
    """A date as 2027-01-31. empty: what nothing typed stands for."""
    text = str(value or "").strip()[:10] or empty
    if text:
        try:
            datetime.date.fromisoformat(text)
        except ValueError:
            raise KeyedError("itamErrDate", f"{text} is not a date.", {"date": text}) from None
    return text


def today() -> str:
    return datetime.date.today().isoformat()


# ── What it is worth ──

def value_today(price: Any, bought: str, years: Any, now: str) -> float | None:
    """The price less an equal part for every full month of use. None without a price or a purchase date."""
    price, years = to_float(price) or 0.0, to_float(years) or 0.0
    try:
        a, b = datetime.date.fromisoformat(bought[:10]), datetime.date.fromisoformat(now)
    except ValueError:
        return None
    if price <= 0 or years <= 0:
        return None
    months = (b.year - a.year) * 12 + b.month - a.month - (b.day < a.day)
    return round(price * (1 - min(max(months, 0) / (years * 12), 1)), 2)


def years_of_use(doc: dict[str, Any]) -> float:
    return to_float((doc["options"].get("depreciation") or {}).get("years")) or 3.0


# ── With the items of the CMDB ──

def add_assets(items: list[dict[str, Any]], doc: dict[str, Any], details: dict[str, Any], there: set[str], may_see: Callable[[Any, Any], bool]) -> None:
    """Adds to every item what was written about it, and the items that are gone from the map or from RMM but are still written down here.
    there: the keys of everything that exists, also of what the caller may not see."""
    agents = {i["agentId"]: i for i in items if i.get("agentId")}
    for key, rec in doc["assets"].items():
        last = rec.get("last") or {}
        if key in there or not last or not (rec.get("gone") or key.startswith("endpoint:")):
            continue
        if last.get("agentId") in agents:  # the device left the map, its endpoint is still in RMM: it goes on there
            agents[last["agentId"]].setdefault("formerKeys", []).append(key)
        elif f"endpoint:{last.get('agentId')}" not in there and may_see(last.get("customerId"), last.get("site")):
            items.append(_kept(key, rec, last, details))
    for item in items:
        rec = details_of({"details": doc["assets"]}, all_keys(item))
        for field in ("serial", "vendor", "model"):
            item[field] = item.get(field) or rec.get(field) or ""
        for field in ("price", "purchaseDate", "warrantyEnd"):
            item[field] = item.get(field) or rec.get(field) or ("" if field != "price" else 0)
        item["asset"] = {k: rec.get(k) for k in ("supplier", "invoice", "years", "loans", "disposal") if rec.get(k)}
        loans = rec.get("loans") or []
        item["holder"] = loans[-1] if loans and not loans[-1].get("to") else None


def _kept(key: str, rec: dict[str, Any], last: dict[str, Any], details: dict[str, Any]) -> dict[str, Any]:
    from z9_cmdb_items import made_id
    kind, _, own = key.partition(":")
    made = made_id("EP" if kind == "endpoint" else "DEV", key)
    about = " · ".join(x for x in (str(last.get("vendor") or ""), str(last.get("model") or "")) if x)
    item = {"key": key, "kind": kind, "id": str(last.get("id") or made), "ownId": bool(last.get("id")), "otherIds": [made], "name": str(last.get("name") or own), "about": about,
            "place": str(last.get("place") or ""), "online": None, "faults": [], "ips": [], "macs": [], "kept": True, "gone": str(rec.get("gone") or ""),
            "serial": str(last.get("serial") or ""), **{k: last.get(k) or "" for k in ("category", "vendor", "model", "customerId", "site", "price", "purchaseDate", "warrantyEnd")}}
    if kind == "device":
        item["formerNode"] = own
    if (details.get(key) or {}).get("stage") not in OUT:
        item["faults"].append({"kind": "off_map"})
    return item


def _snapshot(item: dict[str, Any]) -> dict[str, Any]:
    return {**{k: item[k] for k in _LAST if item.get(k)}, **({"id": item["id"]} if item.get("ownId") else {})}


def _own(doc: dict[str, Any], item: dict[str, Any]) -> dict[str, Any]:
    """The record under the newest key of the item, to change it."""
    keys = all_keys(item)
    now = details_of({"details": doc["assets"]}, keys)
    for key in keys:
        doc["assets"].pop(key, None)
    if not item.get("kept"):
        now["last"] = _snapshot(item)
        now.pop("gone", None)
    doc["assets"][keys[0]] = now
    return now


def note_removed(data_dir: Path, before: dict[str, Any], after: dict[str, Any]) -> None:
    """A device that left the map stays in the list when something was written down about it. One that is back is no longer gone."""
    def nodes(topo: dict[str, Any]) -> dict[str, Any]:
        return {str(n["id"]): n for n in topo.get("nodes") or [] if isinstance(n, dict) and n.get("id")}
    old, new = nodes(before), nodes(after)
    left, back = [old[i] for i in old if i not in new], [f"device:{i}" for i in new if i not in old]
    if not left and not back:
        return
    from z9_cmdb_items import items_for
    doc, written = read_itam(data_dir), read_store(data_dir)["details"]
    back = [k for k in back if (doc["assets"].get(k) or {}).get("gone")]

    def worth(node: dict[str, Any]) -> bool:
        asset, d = node.get("asset") if isinstance(node.get("asset"), dict) else {}, written.get(f"device:{node['id']}") or {}
        return bool(f"device:{node['id']}" in doc["assets"] or any(asset.get(k) for k in ("serial", "cost", "purchaseDate", "warrantyEnd")) or any(d.get(k) for k in ("stage", "owner", "specs", "notes")))
    left = [n for n in left if worth(n)]
    if not left and not back:
        return
    was = {i["key"]: i for i in items_for(data_dir, before, None)} if left else {}

    def run(d: dict[str, Any]) -> None:
        for key in back:
            d["assets"][key].pop("gone", None)
        for node in left:
            item = was.get(f"device:{node['id']}")
            if item:
                _own(d, item)["gone"] = today()
    change_itam(data_dir, run)


def forget(data_dir: Path, item: dict[str, Any]) -> None:
    def run(doc: dict[str, Any]) -> None:
        for key in all_keys(item):
            doc["assets"].pop(key, None)
    if any(k in read_itam(data_dir)["assets"] for k in all_keys(item)):
        change_itam(data_dir, run)


# ── Changes ──

def save_purchase(data_dir: Path, item: dict[str, Any], body: dict[str, Any], save_on_map: Callable[[dict[str, Any]], None]) -> list[str]:
    """What was bought, when, where and for how much. Gives the fields that changed."""
    new: dict[str, Any] = {k: line(body[k], most) for k, most in _WORDS.items() if k in body}
    new.update({k: day(body[k]) for k in ("purchaseDate", "warrantyEnd") if k in body})
    if "price" in body:
        new["price"] = number_between("price", body["price"] or 0, 0, 1_000_000_000)
    if "years" in body:
        new["years"] = number_between("years", body["years"] or 0, 0, 50)
    now = {**item["asset"], **{k: item.get(k) for k in ("serial", "vendor", "model", "price", "purchaseDate", "warrantyEnd")}}
    changed = [k for k, v in new.items() if (now.get(k) or "") != (v or "")]
    on_map = {k: new.pop(k) for k in ("serial", "price", "purchaseDate", "warrantyEnd") if k in new and item.get("nodeId")}
    if any(k in changed for k in on_map):  # what the maker or the endpoint said is not written down as if somebody had typed it
        save_on_map({k: v for k, v in on_map.items() if k in changed})
    if any(k in changed for k in new):
        def run(doc: dict[str, Any]) -> None:
            rec = _own(doc, item)
            rec.update({k: v for k, v in new.items() if k in changed})
            if item.get("kept"):  # what it had when it was last seen no longer counts for these
                rec["last"] = {k: v for k, v in (rec.get("last") or {}).items() if k not in changed}
        change_itam(data_dir, run)
    return changed


def _close_loan(rec: dict[str, Any], at: str, note: str = "") -> dict[str, Any] | None:
    loan = (rec.get("loans") or [None])[-1]
    if not loan or loan.get("to"):
        return None
    if at < loan["from"]:
        raise KeyedError("itamErrBefore", f"It was handed out on {loan['from']}. It can't come back before that.", {"date": loan["from"]})
    loan["to"] = at
    if note:
        loan["note"] = " · ".join(x for x in (loan.get("note"), note) if x)
    return loan


def hand_out(data_dir: Path, item: dict[str, Any], body: dict[str, Any], customer: str) -> dict[str, Any]:
    """To a person, or to a customer and a place. Whoever had it until now gives it up on that day."""
    new = {"person": line(body.get("person"), 120), "customerId": line(body.get("customerId"), 64), "customer": customer, "site": line(body.get("site"), 120),
           "from": day(body.get("from"), today()), "due": day(body.get("due")), "to": "", "note": line(body.get("note"), 300)}
    if not (new["person"] or new["customerId"] or new["site"]):
        raise KeyedError("itamErrWho", "Enter a person, or choose a customer or a place.")
    if new["due"] and new["due"] < new["from"]:
        raise KeyedError("itamErrDue", "It can't be due back before it is handed out.")

    def run(doc: dict[str, Any]) -> None:
        rec = _own(doc, item)
        _close_loan(rec, new["from"])
        rec["loans"] = [*(rec.get("loans") or []), new][-_MOST_LOANS:]
        rec.pop("disposal", None)
    change_itam(data_dir, run)
    save_details(data_dir, item, {"stage": "in_use", "stageAt": new["from"]})
    return new


def give_back(data_dir: Path, item: dict[str, Any], body: dict[str, Any]) -> dict[str, Any]:
    at, stage = day(body.get("at"), today()), str(body.get("stage") or "stock")

    def run(doc: dict[str, Any]) -> dict[str, Any]:
        loan = _close_loan(_own(doc, item), at, line(body.get("note"), 300))
        if loan is None:
            raise KeyedError("itamErrNotOut", "Nobody has it at the moment.")
        return loan
    loan = change_itam(data_dir, run)
    save_details(data_dir, item, {"stage": stage, "stageAt": at})
    return loan


def dispose(data_dir: Path, item: dict[str, Any], body: dict[str, Any]) -> dict[str, Any]:
    new = {"at": day(body.get("at"), today()), "how": str(body.get("how") or ""), "note": line(body.get("note"), 300)}
    if new["how"] not in HOW:
        raise ValueError("Unknown way to dispose of it.")

    def run(doc: dict[str, Any]) -> None:
        rec = _own(doc, item)
        _close_loan(rec, new["at"])
        rec["disposal"] = new
    change_itam(data_dir, run)
    save_details(data_dir, item, {"stage": "disposed", "stageAt": new["at"]})
    return new


# ── Pages ──

def is_equipment(item: dict[str, Any]) -> bool:
    return item["kind"] not in NOT_EQUIPMENT


def shown(item: dict[str, Any], years: float, now: str) -> dict[str, Any]:
    """An item as the list of assets has it."""
    keys = ("key", "kind", "id", "name", "category", "vendor", "model", "serial", "place", "customerId", "site", "stage", "stageSince", "owner", "price", "purchaseDate", "warrantyEnd", "holder", "kept", "gone", "online")
    out = {k: item[k] for k in keys if item.get(k) not in (None, "")}
    return {**out, "value": None if item.get("stage") == "disposed" else value_today(item["price"], item["purchaseDate"], item["asset"].get("years") or years, now),
            "yearsOfUse": item["asset"].get("years") or years, "ownYears": item["asset"].get("years") or 0, "hardware": item["kind"] in HARDWARE,
            **{k: item["asset"][k] for k in ("supplier", "invoice", "disposal", "loans") if k in item["asset"]}}


def _route_assets(req: Any) -> None:
    from z9_cmdb_items import load_items
    from z9_currency import get_server_currency_info
    years, now = years_of_use(read_itam(req.data_dir)), today()
    rows = [shown(i, years, now) for i in load_items(req) if is_equipment(i)]
    for r in rows:
        r.pop("loans", None)
    req.send(200, {"ok": True, "assets": rows, "years": years, "types": read_store(req.data_dir)["types"], **get_server_currency_info(saved=req.settings()),
                   "adviseDatabase": not z9_data_store.is_external() and req.is_admin()})


def _wanted(req: Any, body: dict[str, Any]) -> dict[str, Any]:
    from z9_cmdb_edit import wanted
    from z9_cmdb_items import load_items
    item = wanted(load_items(req), body.get("key"))
    if not is_equipment(item):
        raise ValueError("This item is no equipment.")
    return item


def _route_purchase(req: Any) -> None:
    from z9_asset_register import update_node_asset
    from z9_cmdb_edit import record
    from z9_cmdb_page import save_on_map
    body = req.body(allow_empty=False)
    item = _wanted(req, body)

    def on_map(new: dict[str, Any]) -> None:
        def run(topo: dict[str, Any]) -> None:
            node = next(n for n in topo["nodes"] if str(n.get("id")) == item["nodeId"])
            asset = node.get("asset") if isinstance(node.get("asset"), dict) else {}
            update_node_asset(topo, {**asset, **{("cost" if k == "price" else k): v for k, v in new.items()}, "nodeId": item["nodeId"]})
        save_on_map(req, run)
    changed = save_purchase(req.data_dir, item, body, on_map)
    record(req, item, [{"field": "purchase"}] if changed else [])
    req.send(200, {"ok": True, "changed": changed})


def _who(loan: dict[str, Any]) -> str:
    return " · ".join(x for x in (loan.get("person"), loan.get("customer"), loan.get("site")) if x)


def _route_hand_out(req: Any) -> None:
    from z9_cmdb_edit import record
    from z9_msp_fleet_data import fleet_customers
    from z9_register_rights import customers_of
    body = req.body(allow_empty=False)
    item = _wanted(req, body)
    cid, customer = str(body.get("customerId") or ""), ""
    if cid:
        customer = next((str(c.get("name") or "") for c in fleet_customers(req.data_dir, customers_of(req)) if c.get("id") == cid), "")
        if not customer:
            raise KeyedError("commonErrScope", "Your role is limited to some customers. It can only change what belongs to them.")
    loan = hand_out(req.data_dir, item, body, customer)
    record(req, item, [{"field": "handed_out", "to": _who(loan)}])
    req.send(200, {"ok": True})


def _route_return(req: Any) -> None:
    from z9_cmdb_edit import record
    body = req.body(allow_empty=False)
    item = _wanted(req, body)
    record(req, item, [{"field": "returned", "from": _who(give_back(req.data_dir, item, body))}])
    req.send(200, {"ok": True})


def _route_dispose(req: Any) -> None:
    from z9_cmdb_edit import record
    body = req.body(allow_empty=False)
    item = _wanted(req, body)
    done = dispose(req.data_dir, item, body)
    record(req, item, [{"field": "stage", "from": item.get("stage") or "—", "to": "disposed", "name": done["note"]}])
    req.send(200, {"ok": True})


def _route_options(req: Any) -> None:
    years = number_between("years", req.body(allow_empty=False).get("years"), 1, 50)
    change_itam(req.data_dir, lambda doc: doc["options"].update(depreciation={"years": years}))
    req.send(200, {"ok": True, "years": years})


# HTTP routes (modules/core/z9_router.py)
ROUTES = [
    ("GET", "/api/itam/assets", _route_assets, None, "itam:read"),
    ("POST", "/api/itam/purchase", _route_purchase, None, "itam:write"),
    ("POST", "/api/itam/hand-out", _route_hand_out, None, "itam:write"),
    ("POST", "/api/itam/return", _route_return, None, "itam:write"),
    ("POST", "/api/itam/dispose", _route_dispose, None, "itam:write"),
    ("POST", "/api/itam/options", _route_options, None, "settings:write"),
]
