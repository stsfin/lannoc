"""Search All: one search over devices, endpoints, cables, racks, tickets, runbooks, warranties, flows, incidents, customers and cards.

"action" tells the page how to open a result, "id" what to open; a result without an action has no page of its own.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any, Callable, Iterable

from z9_common import KeyedError, first_node_ip
from z9_msp_fleet_data import (customer_scope, fleet_agents, fleet_customers, fleet_mdm_devices, fleet_tickets, fleet_warranties,
                                   incidents, map_nodes, node_kind)

# Cards outside Settings; the page searches its settings cards itself.
SETTINGS_SEARCH_CATALOG: list[dict[str, str]] = [
    {"id": "v59-dnsbl-audit-card", "cat": "audit", "action": "open_audit_card", "title": "DNSBL, Custom Domain Audit & MXToolbox Results", "keywords": "dnsbl mxtoolbox blacklist spf dmarc mx mailhost audit"},
]


def _item(item_id: Any, title: Any, about: Iterable[Any], status: Any = "", action: str = "", **more: Any) -> dict[str, Any]:
    return {"id": str(item_id or ""), "title": str(title or item_id or "")[:120], "status": str(status or "").lower(), "action": action,
            "subtitle": " · ".join(str(x) for x in about if x)[:160], **more}


def _online(value: Any) -> str:
    return {True: "online", False: "offline"}.get(value, "") if isinstance(value, bool) else ""


def omni_search(data_dir: Path, topology: dict[str, Any] | None, query: str, limit_per_group: int = 8,
                scope: list[str] | None = None, saved: dict[str, Any] | None = None, with_cmdb: bool = True) -> dict[str, Any]:
    """Every word of the query must be in the item. scope: the customers the caller's role is limited to. with_cmdb: the caller may read the CMDB."""
    from z9_flows import list_flows
    from z9_change_log import list_change_requests
    from z9_cmdb_items import items_for
    from z9_runbook_wiki import list_runbook_wiki
    words = (query or "").lower().split()

    def find(rows: Iterable[dict[str, Any]], text: Callable[[dict[str, Any]], Iterable[Any]], item: Callable[[dict[str, Any]], dict[str, Any]]) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        for row in rows:
            if not isinstance(row, dict):
                continue
            hay = " ".join(" ".join(str(y) for y in x) if isinstance(x, list) else str(x or "") for x in text(row)).lower()
            if all(word in hay for word in words):
                out.append(item(row))
                if len(out) >= limit_per_group:
                    break
        return out

    customers = fleet_customers(data_dir, scope)
    names = {str(c.get("id") or ""): str(c.get("name") or "") for c in customers}

    def customer(row: dict[str, Any]) -> str:
        return names.get(str(row.get("customer_id") or ""), "") or str(row.get("customer_name") or "")

    def ip(n: dict[str, Any]) -> str:
        return first_node_ip(n)

    def ticket(t: dict[str, Any]) -> dict[str, Any]:
        about = (t.get("id"), t.get("hostname"), customer(t))
        if t.get("helpdesk"):
            return _item("settings-v48-ticketing-card", t.get("title"), about, t.get("status") or "open", "open_settings_card", cat="rmm")
        if t.get("id"):
            return _item(t["id"], t.get("title"), about, t.get("status"), "open_ticket")
        if t.get("agent_id"):
            return _item(t["agent_id"], t.get("title"), about, t.get("status"), "open_rmm_agent")
        return _item(t.get("customer_id"), t.get("title"), about, t.get("status"), "open_customer" if t.get("customer_id") else "")

    known = {a["agent_id"] for a in fleet_agents(data_dir, scope)}

    def warranty(x: dict[str, Any]) -> dict[str, Any]:
        about = (x.get("vendor"), x.get("serial"), x.get("warranty_end"))
        status = {"expired": "expired", "expiring_soon": "expiring_soon"}.get(str(x.get("status") or ""), "")
        if x.get("device_id") in known:
            return _item(x["device_id"], x.get("hostname") or x.get("serial"), about, status, "open_rmm_agent")
        return _item("settings-v60-warranty-card", x.get("hostname") or x.get("serial"), about, status, "open_settings_card", cat="rmm")

    runbooks = [a for a in list_runbook_wiki(data_dir)["articles"]
                if scope is None or not a.get("customer_id") or str(a["customer_id"]) in scope]
    try:
        items = items_for(data_dir, topology or {}, scope) if words else []
    except KeyedError:  # its database is down; the rest can still be found
        items = []
    ids = {i["key"]: [i["id"], *i["otherIds"], i["serial"]] for i in items}
    groups = {
        "devices": find(map_nodes(topology),
                        lambda n: (n.get("id"), n.get("label"), n.get("hostname"), n.get("ip"), n.get("ips"), n.get("mac"), n.get("macs"), n.get("vendor"),
                                   n.get("model"), node_kind(n), n.get("vlan"), n.get("zone"), n.get("notes"), ids.get(f"device:{n.get('id')}")),
                        lambda n: _item(n.get("id"), n.get("label") or n.get("hostname") or ip(n), (ip(n), n.get("vendor")), _online(n.get("online")), "focus_device", category=node_kind(n))),
        "rmm_agents": find(fleet_agents(data_dir, scope),
                           lambda a: (a.get("agent_id"), a.get("hostname"), a.get("ip"), a.get("os"), a.get("site"), a.get("device_role"), a.get("serial_number"),
                                      a.get("manufacturer"), a.get("model"), a.get("tags"), a.get("notes"), customer(a), ids.get(f"endpoint:{a['agent_id']}")),
                           lambda a: _item(a["agent_id"], a.get("hostname"), (a.get("ip"), a.get("os"), customer(a), a.get("site")), _online(a["online"]), "open_rmm_agent")),
        "cmdb": find([i for i in items if with_cmdb and i["kind"] not in ("device", "endpoint")],
                     lambda i: (i["id"], i["otherIds"], i["name"], i["about"], i["place"], i["owner"], i["team"], (i.get("cable") or {}).get("note")),
                     lambda i: _item(i["key"], i["name"], (i["id"], i["about"], i["place"]), "", "open_item", kind=i["kind"])),
        "mdm_devices": find(fleet_mdm_devices(data_dir, scope),
                            lambda m: (m.get("id"), m.get("name"), m.get("serial"), m.get("os"), m.get("user"), m.get("provider"), m.get("compliance")),
                            lambda m: _item("settings-v60-mdm-card", m.get("name") or m.get("serial"), (m.get("os"), m.get("user"), m.get("serial")), m.get("compliance"), "open_settings_card", cat="rmm")),
        "tickets": find(fleet_tickets(data_dir, scope),
                        lambda t: (t.get("id"), t.get("title"), t.get("description"), t.get("hostname"), t.get("status"), t.get("priority"), t.get("customer_id"), customer(t)), ticket)
        + ([] if scope is not None else find(list_change_requests(data_dir)["changes"],
                                             lambda c: (c.get("id"), c.get("title"), c.get("device"), c.get("category"), c.get("note"), c.get("status")),
                                             lambda c: _item("v46-changes-card", c.get("title"), (c.get("id"), c.get("device"), c.get("category")), c.get("status"), "open_audit_card"))),
        "warranties": find(fleet_warranties(data_dir, scope),
                           lambda x: (x.get("hostname"), x.get("serial"), x.get("vendor"), x.get("support_tier"), x.get("warranty_end")), warranty),
        "wiki": find(runbooks, lambda a: (a.get("title"), a.get("body_md"), a.get("tags"), customer(a)),
                     lambda a: _item(a.get("id"), a.get("title"), (customer(a), ", ".join(a.get("tags") or [])), "", "open_wiki")),
        "flows": find(list_flows(saved or {}), lambda f: (f.get("id"), f.get("name"), f.get("description")),
                      lambda f: _item(f.get("id"), f.get("name"), (f.get("description"),), "enabled" if f.get("enabled", True) else "disabled", "open_flow")),
        "alerts": find(incidents(data_dir),
                       lambda i: (i.get("title"), i.get("severity"), i.get("rootCause"), i.get("resolution"),
                                  [x.get("label") or x.get("id") if isinstance(x, dict) else x for x in i.get("affectedNodes") or []]),
                       lambda i: _item("v28-incidents-card", i.get("title"), (str(i.get("startedAt") or "")[:16].replace("T", " "),),
                                       "resolved" if i.get("status") == "resolved" else i.get("severity"), "open_audit_card")),
        "customers": find(customers, lambda c: (c.get("id"), c.get("name"), c.get("sites"), c.get("contact"), c.get("notes")),
                          lambda c: _item(c.get("id"), c.get("name"), c.get("sites") or [], "", "open_customer")),
        "settings": find(SETTINGS_SEARCH_CATALOG, lambda s: (s["title"], s["keywords"], s["id"]),
                         lambda s: _item(s["id"], s["title"], (), "", s["action"], cat=s["cat"])),
    }
    groups["tickets"] = groups["tickets"][:limit_per_group]
    return {"ok": True, "query": (query or "").strip(), "total": sum(len(v) for v in groups.values()), "groups": groups}


def _route_search(req: Any) -> None:
    from z9_register_rights import may
    limit = req.query("limit", "8")
    req.send(200, omni_search(req.data_dir, req.topology(), req.query("q"), max(1, min(25, int(limit) if limit.isdecimal() else 8)),
                              customer_scope(req), req.settings(), may(req, "cmdb:read")))


ROUTES = [
    ("GET", "/api/v61/omni-search", _route_search, None),
]
