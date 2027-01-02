"""The pages of the CMDB (/api/cmdb/*): the list of all items, and one item with what it is connected to, what depends on it and its history.
What people write into it is saved in z9_cmdb_edit.py."""
from __future__ import annotations

import urllib.parse
from pathlib import Path
from typing import Any

from z9_backup import map_version
from z9_cable_book import set_entry_id
from z9_cables import has_cable, link_ends, page_address
from z9_cable_register import node_name
from z9_change_log import list_change_requests
import z9_data_store
from z9_cmdb_items import find_item, items_for, load_items
from z9_cmdb_store import all_keys, details_of, read_store, set_item_tag
from z9_common import KeyedError
from z9_currency import get_server_currency_info
from z9_device_history import add_changes, epoch_of, get_device_history, now_text, read_changes
from z9_failover_simulation import simulate_chaos_failover
from z9_itam_assets import is_equipment, read_itam, shown, today, years_of_use
from z9_qr_code import qr_svg
from z9_racks import saved_racks, set_rack_tag
from z9_register_rights import customers_of, has_only_these, may, rights_of
from z9_ups import get_ups_power_mappings

_IN_LIST = ("key", "kind", "id", "ownId", "otherIds", "name", "about", "place", "serial", "online", "faults", "category", "agentId", "macs", "ips", "hostname", "stage", "owner", "technical", "team", "customerId", "site")


def _row(rel: str, other: dict[str, Any] | None, name: str, about: str = "", **more: Any) -> dict[str, Any]:
    return {"rel": rel, "key": other["key"] if other else "", "id": other["id"] if other else "", "name": other["name"] if other else name,
            "about": about, "online": other["online"] if other else None, **more}


def connections(item: dict[str, Any], items: list[dict[str, Any]], topology: dict[str, Any], racks: list[dict[str, Any]], ups: dict[str, list[str]]) -> list[dict[str, Any]]:
    by_key = {i["key"]: i for i in items}
    nodes = {str(n["id"]): n for n in topology.get("nodes") or [] if isinstance(n, dict) and n.get("id")}
    out: list[dict[str, Any]] = []
    if item["kind"] == "cable":
        row = item["cable"]
        for end in ("src", "dst"):
            if row[f"{end}Id"] or row[f"{end}Name"]:
                out.append(_row("end", by_key.get(f"device:{row[f'{end}Id']}"), row[f"{end}Name"] or row[f"{end}Id"], row[f"{end}Port"].replace("—", "")))
        return out
    if item["kind"] == "rack":
        rack = next((r for r in racks if r.get("id") == item["rackId"]), {})
        for s in sorted(rack.get("slots") or [], key=lambda s: -s["startU"]):
            top = s["startU"] + s["heightU"] - 1
            out.append(_row("mounted", by_key.get(f"device:{s['nodeId']}"), s["label"], f"U{s['startU']}" + (f"–{top}" if s["heightU"] > 1 else ""), rear=s["side"] == "rear"))
        return out
    nid = item.get("nodeId")
    if not nid:
        return out
    cables = {i["cable"]["linkId"]: i for i in items if i["kind"] == "cable" and i["cable"]["linkId"]}
    for link in topology.get("links") or []:
        ends = link_ends(link) if isinstance(link, dict) else ()
        if nid not in ends or ends[0] == ends[1]:
            continue
        here, there = ("srcPort", "dstPort") if ends[0] == nid else ("dstPort", "srcPort")
        other = ends[1] if ends[0] == nid else ends[0]
        cable = cables.get(str(link.get("id") or "")) if has_cable(link, nodes) else None
        ports = " → ".join(x for x in (str(link.get(here) or ""), str(link.get(there) or "")) if x)
        out.append(_row("cable" if cable else "link", by_key.get(f"device:{other}"), node_name(nodes.get(other) or {}, other), ports,
                        type=str(link.get("type") or ""), **({"cable": {"key": cable["key"], "id": cable["id"]}} if cable else {})))
    for c in items:  # cables that are only in the cable book
        if c["kind"] == "cable" and not c["cable"]["linkId"] and nid in (c["cable"]["srcId"], c["cable"]["dstId"]):
            far = "dst" if c["cable"]["srcId"] == nid else "src"
            out.append(_row("cable", by_key.get(f"device:{c['cable'][f'{far}Id']}"), c["cable"][f"{far}Name"] or c["cable"]["wallJack"], c["about"],
                            cable={"key": c["key"], "id": c["id"]}))
    for r in racks:
        for s in r.get("slots") or []:
            if s.get("nodeId") == nid:
                out.append(_row("rack", by_key.get(f"rack:{r['id']}"), str(r.get("name") or ""), f"U{s['startU']}", rear=s["side"] == "rear"))
    for uid, fed in ups.items():
        if nid in fed and uid != nid:
            out.append(_row("fed_by", by_key.get(f"device:{uid}"), node_name(nodes.get(uid) or {}, uid)))
    return out


def what_depends(item: dict[str, Any], items: list[dict[str, Any]], saved: dict[str, Any], topology: dict[str, Any], racks: list[dict[str, Any]],
                 ups: dict[str, list[str]]) -> list[dict[str, Any]]:
    """What fails with this item: the devices that lose their power or their way to the network, and everything that people said needs one of these."""
    by_key = {i["key"]: i for i in items}
    cut: list[str] = []
    links: list[str] = []
    if item["kind"] == "cable":
        row = item["cable"]
        pair = {row["srcId"], row["dstId"]}
        if row["linkId"] and sum(1 for k in topology.get("links") or [] if isinstance(k, dict) and set(link_ends(k)) == pair) == 1:
            links = [f"{row['srcId']}->{row['dstId']}"]  # with a second connection between the two, nothing is cut off
    elif item["kind"] == "rack":
        cut = [s["nodeId"] for r in racks if r.get("id") == item["rackId"] for s in r.get("slots") or [] if s.get("nodeId")]
    elif item.get("nodeId"):
        cut = [item["nodeId"]]
    found: list[tuple[str, str]] = []
    if cut or links:
        found = _cut_off(cut, links, by_key, saved, topology, ups)
    rows = [_row(why, by_key.get(f"device:{nid}"), nid) for nid, why in found if f"device:{nid}" in by_key]
    down = list(dict.fromkeys([item["key"], *(f"device:{nid}" for nid in cut), *(r["key"] for r in rows)]))
    for key in down:  # grows while it runs: what needs an application fails with the server of the application
        for other in items:
            if other["key"] not in down and any(n["key"] == key for n in other["needs"]):
                down.append(other["key"])
                rows.append(_row("needs", other, "", by_key[key]["name"] if key in by_key and key != item["key"] else ""))
    return rows


def _cut_off(cut: list[str], links: list[str], by_key: dict[str, Any], saved: dict[str, Any], topology: dict[str, Any], ups: dict[str, list[str]]) -> list[tuple[str, str]]:
    """The devices without power or without a way to the network, as the map shows it."""
    dark: list[str] = []
    queue = list(cut)
    while queue:  # what hangs on a UPS goes dark with it
        for nid in ups.get(queue.pop(0)) or []:
            if nid not in cut and nid not in dark and f"device:{nid}" in by_key:
                dark.append(nid)
                queue.append(nid)
    gone = simulate_chaos_failover(saved, topology, [*cut, *dark], links)["isolated"]
    return [(nid, "power") for nid in dark] + [(x["id"], "network") for x in gone]


def details(item: dict[str, Any], items: list[dict[str, Any]], data_dir: Path, scope: list[str] | None) -> dict[str, Any]:
    """What people wrote about the item, with the titles of the articles that the caller may read, and the items it needs and that need it."""
    from z9_runbook_wiki import list_runbook_wiki
    store = read_store(data_dir)
    d = details_of(store, all_keys(item))
    facts = {k: d.get(k) or {"rows": [], "links": []} for k in ("specs", "config")}
    titles: dict[str, str] = {}
    if any(x.get("article") for f in facts.values() for x in f["links"]):
        titles = {a["id"]: str(a.get("title") or "") for a in list_runbook_wiki(data_dir)["articles"]
                  if scope is None or not a.get("customer_id") or a["customer_id"] in scope}
    by_key = {i["key"]: i for i in items}
    return {
        **{k: {"rows": f["rows"], "links": [{**x, "title": titles.get(x["article"], "")} if x.get("article") else x for x in f["links"]]} for k, f in facts.items()},
        "notes": str(d.get("notes") or ""),
        "needs": [_row(n["rel"], by_key[n["key"]], "", by_key[n["key"]]["about"]) for n in item["needs"]],
        "neededBy": [_row(n["rel"], i, "", i["about"]) for i in items for n in i["needs"] if n["key"] == item["key"]],
    }


def tickets_of(item: dict[str, Any], data_dir: Path, scope: list[str] | None) -> list[dict[str, Any]]:
    """The tickets that name this item, or its endpoint."""
    from z9_msp_fleet_data import fleet_tickets
    mine = set(all_keys(item))
    rows = [t for t in fleet_tickets(data_dir, scope) if t.get("id") and (mine.intersection(x.get("key") for x in t.get("items") or []) or (item.get("agentId") and t.get("agent_id") == item["agentId"]))]
    return sorted(({"id": str(t["id"]), "title": str(t.get("title") or ""), "status": str(t.get("status") or "open"), "at": str(t.get("created_at") or "")} for t in rows), key=lambda t: epoch_of(t["at"]), reverse=True)


def history_of(item: dict[str, Any], data_dir: Path, events: dict[str, Any], tickets: list[dict[str, Any]], incidents: list[dict[str, Any]]) -> list[dict[str, Any]]:
    nid = item.get("nodeId") or item.get("formerNode") or ""
    keys = all_keys(item)
    rows = get_device_history(data_dir, nid, events)["entries"] if nid else []
    rows += read_changes(data_dir, [k.removeprefix("device:") for k in keys if k != f"device:{nid}"], nid)
    words = {str(x).strip().lower() for x in (nid, item["id"], item["name"], item.get("hostname"), *(item.get("ips") or [])) if x}
    rows += [{"ts": c.get("ts"), "field": "change", "from": "", "to": " · ".join(str(c[k]) for k in ("id", "title") if c.get(k))}
             for c in list_change_requests(data_dir)["changes"] if str(c.get("device") or "").strip().lower() in words]
    rows += [{"ts": t["at"], "field": "ticket", "from": "", "to": " · ".join(x for x in (t["id"], t["title"]) if x), "ticket": t["id"]} for t in tickets]
    rows += [{"ts": x["startedAt"], "field": "incident", "from": "", "to": x["title"], "titleKey": x["titleKey"], "titleParams": x["titleParams"]} for x in incidents]
    return sorted(rows, key=lambda e: epoch_of(e.get("ts")), reverse=True)[:80]


# What somebody who may only use ITAM does not get of an item, and what stays in its history. And what one without ITAM does not get.
_NETWORK = ("ips", "macs", "hostname", "os", "online", "agentId", "nodeId", "needs", "technical", "team")
_ITAM_FIELDS = ("purchase", "handed_out", "returned")
_ITAM_HISTORY = (*_ITAM_FIELDS, "stage", "item_added", "name", "item_id")
_MONEY = ("price", "asset", "holder")


def _seen(req: Any, item: dict[str, Any]) -> dict[str, Any]:
    """The item as the caller may see it."""
    have = rights_of(req.http)
    off = (*(_NETWORK if "cmdb:read" not in have else ()), *(_MONEY if "itam:read" not in have else ()))
    return {k: v for k, v in item.items() if k not in off}


def _route_items(req: Any) -> None:
    req.send(200, {"ok": True, "items": [_seen(req, {k: i[k] for k in _IN_LIST if k in i}) for i in load_items(req)], "types": read_store(req.data_dir)["types"],
                   "adviseDatabase": not z9_data_store.is_external() and req.is_admin()})


def _wanted(items: list[dict[str, Any]], ref: str) -> dict[str, Any]:
    item = find_item(items, ref)
    if not item:
        raise KeyedError("cmdbErrGone", f"There is no item {ref}, or your account may not see it.", {"id": str(ref)[:80]})
    return item


def _asset_of(req: Any, item: dict[str, Any]) -> dict[str, Any] | None:
    if not is_equipment(item) or not may(req, "itam:read"):
        return None
    return {**shown(item, years_of_use(read_itam(req.data_dir)), today()), **get_server_currency_info(saved=req.settings())}


def _route_item(req: Any) -> None:
    from z9_incident_links import incidents_of
    from z9_msp_fleet_data import customer_scope, fleet_customers
    items, scope, have = load_items(req), customer_scope(req), rights_of(req.http)
    try:
        item = _wanted(items, req.query("ref")[:200])
    except KeyedError as exc:
        req.send(404, exc.refusal())
        return
    if item.get("customerId"):
        item["customer"] = next((str(c.get("name") or "") for c in fleet_customers(req.data_dir, customers_of(req)) if c.get("id") == item["customerId"]), "")
    if "cmdb:read" not in have:
        rows = [e for e in history_of(item, req.data_dir, {}, [], []) if e["field"] in _ITAM_HISTORY]
        req.send(200, {"ok": True, "item": _seen(req, item), "asset": _asset_of(req, item), "types": read_store(req.data_dir)["types"], "history": rows, "onlyAsset": True})
        return
    topo, racks, ups = req.topology(), saved_racks(req.data_dir), get_ups_power_mappings(req.data_dir)
    # The code has the ID that is made from the key, which also works after somebody gave it another one.
    link = item["cable"]["open"] if item["kind"] == "cable" else "/?" + urllib.parse.urlencode({"item": item["otherIds"][0]})
    tickets, incidents = tickets_of(item, req.data_dir, scope), [] if has_only_these(req.http) else incidents_of(req.data_dir, all_keys(item))
    req.send(200, {
        "ok": True, "item": _seen(req, item), "asset": _asset_of(req, item), "details": details(item, items, req.data_dir, scope), "types": read_store(req.data_dir)["types"],
        "tickets": tickets, "incidents": incidents, "link": link, "qr": qr_svg(page_address(req) + link, 112),
        "connections": [c for c in connections(item, items, topo, racks, ups) if c["key"] or customers_of(req) is None],  # not the names of what others have
        "depends": what_depends(item, items, req.settings(), topo, racks, ups),
        "history": [e for e in history_of(item, req.data_dir, req.service("history").get_payload(), tickets, incidents) if "itam:read" in have or e["field"] not in _ITAM_FIELDS],
    })


def save_on_map(req: Any, change: Any) -> None:
    with req.service("scan_lock"):
        topo = req.topology()
        change(topo)
        topo.setdefault("meta", {})["version"] = map_version(topo) + 1  # other browsers load the map when it goes up
        req.service("save_topology")(topo)


def _set_id(req: Any, item: dict[str, Any], new: str) -> None:
    """Writes the ID to where the item is kept. Empty: the automatic one again."""
    if item.get("nodeId"):
        def on_device(topo: dict[str, Any]) -> None:
            node = next(n for n in topo["nodes"] if str(n.get("id")) == item["nodeId"])
            node["asset"] = {**(node.get("asset") if isinstance(node.get("asset"), dict) else {}), "tag": new}
        save_on_map(req, on_device)
    if item.get("agentId"):  # one that was given before it came on the map
        _set_tag_of_agent(req.data_dir, item["agentId"], "" if item.get("nodeId") else new)
    if item["kind"] == "rack":
        set_rack_tag(req.data_dir, item["rackId"], new, req.actor())
    if item["kind"] == "cable":
        row = item["cable"]
        if row["linkId"]:
            def on_link(topo: dict[str, Any]) -> None:
                next(k for k in topo["links"] if str(k.get("id")) == row["linkId"])["cableId"] = new
            save_on_map(req, on_link)
        if row["bookId"]:
            set_entry_id(req.data_dir, row["bookId"], new)
    if item.get("ownItem"):
        set_item_tag(req.data_dir, item["ownItem"], new)
    if item["kind"] == "endpoint" or item.get("ownItem") or (item["kind"] == "cable" and not item["cable"]["linkId"]):  # the others are recorded where they are saved
        add_changes(req.data_dir, {item["key"]: [{"ts": now_text(), "field": "item_id", "from": item["id"], "to": new, "by": req.actor()}]})


def _set_tag_of_agent(data_dir: Path, agent_id: str, tag: str) -> None:
    from z9_rmm_store import _STATE_LOCK, _load_state, _save_state
    with _STATE_LOCK:
        state = _load_state(data_dir)
        agent = (state.get("agents") or {}).get(agent_id)
        if agent is not None and str(agent.get("asset_tag") or "") != tag:
            agent["asset_tag"] = tag
            _save_state(data_dir, state)


def _route_set_id(req: Any) -> None:
    body = req.body()
    items = load_items(req)
    item = _wanted(items, str(body.get("key") or ""))
    new = " ".join(str(body.get("id") or "").split())[:40]
    if new.lower() in [str(x).lower() for x in item["otherIds"][:1]]:
        new = ""  # the automatic one, typed in
    known = {i["key"] for i in items}
    everything = items if customers_of(req) is None else items_for(req.data_dir, req.topology(), None)
    other = next((i for i in everything if new and i["key"] != item["key"] and new.lower() in (i["id"].lower(), *(str(x).lower() for x in i["otherIds"]))), None)
    if other:
        name = other["name"] if other["key"] in known else "…"  # of another customer
        raise KeyedError("cmdbErrTaken", f"The ID {new} already belongs to {name}.", {"id": new, "name": name})
    if item.get("kept"):
        raise KeyedError("cmdbErrKept", "It is no longer there, so its ID can't be changed.")
    _set_id(req, item, new)
    req.send(200, {"ok": True, "item": _seen(req, _wanted(load_items(req), item["key"]))})


# HTTP routes (modules/core/z9_router.py)
ROUTES = [
    ("GET", "/api/cmdb/items", _route_items, None, "register:read"),
    ("GET", "/api/cmdb/item", _route_item, None, "register:read"),
    ("POST", "/api/cmdb/item/id", _route_set_id, None, "cmdb:write"),
]
