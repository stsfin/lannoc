"""The items of the CMDB in one list: devices, endpoints, racks and cables, each read from the place where it is kept, and the items that
people made themselves (z9_cmdb_store.py).

Every item has a key that never changes ("device:sw-1", "endpoint:…", "rack:…", "cable:…") and an ID to read and print: one that
somebody gave it, or one made from the key. Both open it. An endpoint that is linked to a device on the map is one item with it.
"""
from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Any

from z9_cable_book import read_book
from z9_cable_register import NOT_ON_MAP, all_cables, node_name
from z9_cmdb_store import all_keys, details_of, read_store
from z9_common import node_ips, node_macs, to_float
from z9_itam_assets import add_assets, read_itam

# What makers leave in the place of a serial number.
_NO_SERIAL = {"to be filled by o.e.m.", "default string", "system serial number", "not specified", "not applicable", "not available",
              "unknown", "none", "n/a", "serial", "123456789", "0123456789"}


def made_id(prefix: str, key: str) -> str:
    return f"{prefix}-{hashlib.sha1(key.encode('utf-8')).hexdigest()[:8].upper()}"


def real_serial(value: Any) -> str:
    text = str(value or "").strip()
    return "" if text.lower() in _NO_SERIAL or len(text) < 4 or len(set(text)) < 2 else text


def _item(kind: str, key: str, prefix: str, own: Any, name: str, **more: Any) -> dict[str, Any]:
    full = f"{kind}:{key}"
    own = str(own or "").strip()
    made = made_id(prefix, full)
    return {"key": full, "kind": kind, "id": own or made, "ownId": bool(own), "otherIds": [made], "name": name or made, "about": "",
            "place": "", "serial": "", "online": None, "faults": [], **more}


def _of_agent(agent: dict[str, Any], warranty: dict[str, Any]) -> dict[str, Any]:
    return {
        "agentId": str(agent.get("agent_id") or ""),
        "hostname": str(agent.get("hostname") or ""),
        "os": str(agent.get("os") or ""),
        "customerId": str(agent.get("customer_id") or ""),
        "site": str(agent.get("site") or ""),
        "warrantyEnd": str(warranty.get("warranty_end") or ""),
        "purchaseDate": str(warranty.get("purchase_date") or ""),
    }


def _device(node: dict[str, Any], agent: dict[str, Any], warranty: dict[str, Any], place: str) -> dict[str, Any]:
    nid = str(node["id"])
    asset = node.get("asset") if isinstance(node.get("asset"), dict) else {}
    seen = _of_agent(agent, warranty) if agent else {}
    written, told = real_serial(asset.get("serial")), real_serial(agent.get("serial_number"))
    vendor, model = str(node.get("vendor") or agent.get("manufacturer") or ""), str(node.get("model") or agent.get("model") or "")
    online = agent.get("online") if agent else node.get("online")
    item = _item("device", nid, "DEV", asset.get("tag") or agent.get("asset_tag"), node_name(node, nid),
                 category=str(node.get("category") or ""), vendor=vendor, model=model, ips=node_ips(node), macs=node_macs(node),
                 about=" · ".join(x for x in (next(iter(node_ips(node)), ""), " ".join(x for x in (vendor, model) if x)) if x),
                 place=place or str(node.get("room") or seen.get("site") or ""), serial=str(asset.get("serial") or told),
                 online=online if isinstance(online, bool) else None, nodeId=nid, **seen)
    item["price"] = to_float(asset.get("cost")) or 0
    item["warrantyEnd"] = str(asset.get("warrantyEnd") or seen.get("warrantyEnd") or "")
    item["purchaseDate"] = str(asset.get("purchaseDate") or seen.get("purchaseDate") or "")
    if agent:  # a label that was printed before the two were linked still opens it
        item["otherIds"] += [made_id("EP", f"endpoint:{seen['agentId']}"), str(agent.get("asset_tag") or "")]
    if written and told and written.lower() != told.lower():
        item["faults"].append({"kind": "serial_differs", "map": written, "endpoint": told})
    return item


def _endpoint(agent: dict[str, Any], warranty: dict[str, Any], on_map: dict[str, Any]) -> dict[str, Any]:
    about = _of_agent(agent, warranty)
    item = _item("endpoint", about["agentId"], "EP", agent.get("asset_tag"), about["hostname"],
                 vendor=str(agent.get("manufacturer") or ""), model=str(agent.get("model") or ""), category=str(agent.get("device_role") or ""),
                 ips=[str(agent["ip"])] if agent.get("ip") else [], macs=[str(agent["mac"])] if agent.get("mac") else [],
                 about=" · ".join(str(x) for x in (agent.get("ip"), agent.get("os")) if x), place=about["site"],
                 serial=real_serial(agent.get("serial_number")), online=agent.get("online"), **about)
    linked = str(agent.get("linked_topology_node_id") or "")
    if linked and linked not in on_map:
        item["faults"].append({"kind": "gone", "name": str(agent.get("linked_topology_node_label") or linked)})
    return item


def _rack(rack: dict[str, Any], on_map: dict[str, Any]) -> dict[str, Any]:
    item = _item("rack", str(rack.get("id") or ""), "RACK", rack.get("tag"), str(rack.get("name") or ""), rackId=str(rack.get("id") or ""),
                 about=f"{rack.get('totalU')}U · {str(rack.get('width') or '').replace('in', '″')}")
    for slot in rack.get("slots") or []:
        if slot.get("nodeId") and slot["nodeId"] not in on_map:
            item["faults"].append({"kind": "gone", "name": str(slot.get("label") or slot["nodeId"])})
    return item


def _end(name: str, port: str) -> str:
    return f"{name} {port}".strip() if port not in ("", "—") else name


def _cable(row: dict[str, Any], entry: dict[str, Any], on_map: dict[str, Any], link_ids: set[str]) -> dict[str, Any]:
    panel = f"{row['patchPanel']}/{row['patchPort']}" if row["patchPort"] else ""
    ends = [_end(row["srcName"], row["srcPort"]), _end(row["dstName"], row["dstPort"]) or row["wallJack"]]
    item = _item("cable", row["linkId"] or row["bookId"] or row["cableId"], "CBL", "", " ↔ ".join(x for x in ends if x) or row["cableId"],
                 about=" · ".join(x for x in (row["cableType"] or row["label"] or row["type"], row["wallJack"], panel) if x),
                 place=row["room"], cable={k: v for k, v in row.items() if k != "otherIds"})
    item.update(id=row["cableId"], ownId=row["ownId"], otherIds=[x for x in row["otherIds"] if x])
    gone = [name for nid, name in ((row["srcId"], row["srcName"]), (row["dstId"], row["dstName"] or row["dstId"])) if nid and nid not in on_map]
    if str(entry.get("linkId") or "") not in ("", NOT_ON_MAP, *link_ids):
        gone.append(row["cableId"])
    item["faults"] += [{"kind": "gone", "name": name} for name in gone]
    return item


def _own(row: dict[str, Any]) -> dict[str, Any]:
    """An item of one's own. Its kind is its type, and its key stays when it gets another type."""
    item = _item("item", str(row["id"]), "CI", row.get("tag"), str(row.get("name") or ""), ownItem=str(row["id"]), customerId=str(row.get("customerId") or ""),
                 site=str(row.get("site") or ""), place=str(row.get("site") or ""))
    return {**item, "kind": str(row.get("type") or "")}


def _add_details(items: list[dict[str, Any]], store: dict[str, Any], all_seen: bool) -> None:
    """What people wrote about the items. all_seen: the list has every item, so what is not in it is gone."""
    known = {key: i for i in items if not i.get("kept") for key in reversed(all_keys(i))}
    for item in items:
        d = details_of(store, all_keys(item))
        item.update({k: str(d.get(k) or "") for k in ("stage", "owner", "technical", "team")})
        item["stages"] = d.get("stages") or []
        item["stageSince"] = item["stages"][-1]["at"] if item["stages"] and item["stages"][-1]["stage"] == item["stage"] else ""
        item["needs"] = [{"key": known[n["key"]]["key"], "rel": n.get("rel")} for n in d.get("needs") or [] if n.get("key") in known]
        if all_seen:
            item["faults"] += [{"kind": "gone", "name": str(n.get("name") or n.get("key")), "need": str(n.get("key"))} for n in d.get("needs") or [] if n.get("key") not in known]


def _mark_doubles(items: list[dict[str, Any]]) -> None:
    for field, fault in (("id", "double_id"), ("serial", "double_serial")):
        same: dict[str, list[dict[str, Any]]] = {}
        for item in items:
            value = item["id"] if field == "id" else real_serial(item["serial"])
            if value:
                same.setdefault(value.lower(), []).append(item)
        for group in same.values():
            for item in group if len(group) > 1 else ():
                item["faults"].append({"kind": fault, "value": item[field], "others": [{"key": x["key"], "name": x["name"]} for x in group if x is not item][:5]})


def build_items(topology: dict[str, Any], book: list[dict[str, Any]], racks: list[dict[str, Any]], agents: list[dict[str, Any]],
                warranties: list[dict[str, Any]], store: dict[str, Any] | None = None, all_seen: bool = True, itam: dict[str, Any] | None = None,
                others: set[str] = frozenset(), may_see: Any = lambda customer_id, site: True) -> list[dict[str, Any]]:
    """itam: what is written down about the equipment (z9_itam_assets.py). others: the keys of what exists and the caller may not see."""
    nodes = [n for n in (topology or {}).get("nodes") or [] if isinstance(n, dict) and n.get("id") and str(n.get("category") or "") != "wan"]
    on_map = {str(n["id"]): n for n in (topology or {}).get("nodes") or [] if isinstance(n, dict) and n.get("id")}
    link_ids = {str(k.get("id") or "") for k in (topology or {}).get("links") or [] if isinstance(k, dict)}
    places = {str(s["nodeId"]): f"{r.get('name')} · U{s.get('startU')}" for r in racks for s in r.get("slots") or [] if s.get("nodeId")}
    warranty = {str(w.get("device_id") or ""): w for w in warranties}
    typed_dates = (itam or {}).get("assets") or {}
    linked: dict[str, dict[str, Any]] = {}
    for a in agents:  # of two that are linked to one device, the second stays an item of its own
        linked.setdefault(str(a.get("linked_topology_node_id") or ""), a)
    linked.pop("", None)

    def paper(agent: dict[str, Any]) -> dict[str, Any]:
        """The dates from the maker, but what somebody typed counts more."""
        typed = typed_dates.get(f"device:{agent.get('linked_topology_node_id')}") or typed_dates.get(f"endpoint:{agent.get('agent_id')}") or {}
        said = warranty.get(str(agent.get("agent_id") or "")) or agent.get("warranty") or {}
        return {**said, **{k: typed[w] for k, w in (("warranty_end", "warrantyEnd"), ("purchase_date", "purchaseDate")) if typed.get(w)}}

    devices = [_device(n, linked.get(str(n["id"])) or {}, paper(linked.get(str(n["id"])) or {}), places.get(str(n["id"]), "")) for n in nodes]
    shown = {d["agentId"] for d in devices if d.get("agentId")}
    endpoints = [_endpoint(a, paper(a), on_map) for a in agents if str(a.get("agent_id") or "") not in shown]
    entries = {str(e.get("id") or ""): e for e in book}
    cables = [_cable(r, entries.get(r["bookId"]) or {}, on_map, link_ids) for r in all_cables(topology, book)]
    items = [*devices, *endpoints, *(_rack(r, on_map) for r in racks), *cables, *(_own(x) for x in (store or {}).get("items") or [])]
    add_assets(items, itam or {"assets": {}}, (store or {}).get("details") or {}, {i["key"] for i in items} | others, may_see)
    _add_details(items, store or {"details": {}}, all_seen)
    _mark_doubles(items)
    return items


def load_items(req: Any) -> list[dict[str, Any]]:
    """The items that the caller may see: of the endpoints and of the items that people made only those of the customers of their role, and for
    somebody who may only use ITAM, equipment. Who may use neither is refused by the routes of both, and gets here only through a ticket."""
    from z9_itam_assets import is_equipment
    from z9_register_rights import customers_of, rights_of
    items, have = items_for(req.data_dir, req.topology(), customers_of(req)), rights_of(req.http)
    return [{**i, "needs": []} for i in items if is_equipment(i)] if "itam:read" in have and "cmdb:read" not in have else items


def items_for(data_dir: Path, topology: dict[str, Any], scope: list[str] | None) -> list[dict[str, Any]]:
    from z9_msp_fleet_data import fleet_agents, fleet_customers, fleet_warranties
    from z9_racks import saved_racks
    from z9_rmm_roles import in_scope
    store = read_store(data_dir)
    store["items"] = [x for x in store["items"] if in_scope(scope, x.get("customerId"), x.get("site"))]
    agents = fleet_agents(data_dir, scope)
    others = {f"endpoint:{a['agent_id']}" for a in (agents if scope is None else fleet_agents(data_dir))}
    racks = saved_racks(data_dir)
    items = build_items(topology, read_book(data_dir), racks, agents, fleet_warranties(data_dir, scope), store, scope is None,
                        read_itam(data_dir), others, lambda customer_id, site: in_scope(scope, customer_id, site))
    return items if scope is None else _only_theirs(items, topology, racks, fleet_customers(data_dir), lambda customer_id, site: in_scope(scope, customer_id, site))


def _only_theirs(items: list[dict[str, Any]], topology: dict[str, Any], racks: list[dict[str, Any]], customers: list[dict[str, Any]], may_see: Any) -> list[dict[str, Any]]:
    """Without the devices of the map that belong to other customers or to nobody, and without the racks and cables that lead to one of them."""
    from z9_account_limits import customer_of_device
    theirs = {str(n["id"]) for n in topology.get("nodes") or [] if isinstance(n, dict) and n.get("id") and may_see(customer_of_device(n, customers), n.get("site"))}
    theirs |= {i["nodeId"] for i in items if i.get("nodeId") and i.get("agentId")}  # its endpoint is theirs
    holds = {str(r.get("id") or ""): {str(x["nodeId"]) for x in r.get("slots") or [] if x.get("nodeId")} for r in racks}

    def shown(i: dict[str, Any]) -> bool:
        if i["kind"] in ("rack", "cable"):
            ids = holds.get(i["rackId"], set()) if i["kind"] == "rack" else {x for x in (i["cable"]["srcId"], i["cable"]["dstId"]) if x}
            return bool(ids) and ids <= theirs
        return not i.get("nodeId") or i["nodeId"] in theirs
    left = [i for i in items if shown(i)]
    keys = {i["key"] for i in left}
    for i in left:
        i["needs"] = [n for n in i["needs"] if n["key"] in keys]
        i["faults"] = [f if "others" not in f else {**f, "others": [x for x in f["others"] if x["key"] in keys]} for f in i["faults"]]
        i["faults"] = [f for f in i["faults"] if f.get("others") != []]
    return left


def find_item(items: list[dict[str, Any]], ref: str) -> dict[str, Any] | None:
    """By its key, its ID, the serial number, or an ID it had before; the endpoint of a device leads to the device."""
    want = str(ref or "").strip().lower()
    if not want:
        return None
    for match in (lambda i: i["key"].lower() == want, lambda i: i["id"].lower() == want,
                  lambda i: want in (str(x).lower() for x in i["otherIds"]), lambda i: bool(i.get("agentId")) and want == f"endpoint:{i['agentId']}".lower(),
                  lambda i: bool(i.get("cable")) and want in (f"cable:{i['cable']['bookId']}".lower(), i["cable"]["bookId"].lower()),
                  lambda i: real_serial(i["serial"]).lower() == want):
        hit = next((i for i in items if match(i)), None)
        if hit:
            return hit
    return None
