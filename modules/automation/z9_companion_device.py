"""The device behind a printed QR label, for Z9 Companion (/api/v64/android-companion/device).

The labels name a device of the map: /mobile?device=<id> (z9_cable_labels.py) or /?node=<id> (z9-asset-stickers.js). An endpoint
that was not on the map when its label was printed has the id "rmm:<endpoint>" (z9-asset-picker.js). Ids such as
"gw-1" exist on many servers, so the app says when a label names another address than the server that it has asked."""
from __future__ import annotations

from typing import Any

from z9_account_limits import own_map_device
from z9_common import node_ips, node_macs
from z9_companion_scan import _maker, map_reader
from z9_rmm_customers import list_customers
from z9_rmm_roles import check_rmm_permission, in_scope, resolve_rmm_group_for_user, rmm_group_customer_scope, role_with_limits
from z9_rmm_store import _STATE_LOCK, _load_state_ro, is_agent_online

RMM_LABEL = "rmm:"
NOT_FOUND = {"ok": False, "notFound": True, "error": "This device is not on the map."}


def _text(row: dict[str, Any], key: str, longest: int = 80) -> str:
    return str(row.get(key) or "").strip()[:longest]


def _connected(node_id: str, links: list[Any], names: dict[str, str]) -> list[dict[str, str]]:
    """The cables of a device: its own port, and the device and port at the other end. names: the devices that may be named."""
    out = []
    for ln in links:
        if not isinstance(ln, dict) or node_id not in (str(ln.get("from")), str(ln.get("to"))):
            continue
        here, there = ("src", "dst") if str(ln.get("from")) == node_id else ("dst", "src")
        other = names.get(str(ln.get("to" if here == "src" else "from")))
        if other is not None:
            out.append({"name": other, "port": _text(ln, f"{here}Port", 40), "otherPort": _text(ln, f"{there}Port", 40), "label": _text(ln, "label")})
    return out[:100]


def _seen_agent(req: Any, account: dict[str, Any] | None, find: Any) -> dict[str, Any] | None:
    """The endpoint that find() picks from all endpoints, if the RMM role of the account may see it."""
    role = "ugrp_admins"
    if account is not None:
        role = role_with_limits(account, resolve_rmm_group_for_user(req.data_dir, account["groups"])[0])
    if not check_rmm_permission(req.data_dir, role, "rmm_view")[0]:
        return None
    scope = rmm_group_customer_scope(req.data_dir, role)
    with _STATE_LOCK:
        agents = [a for a in (_load_state_ro(req.data_dir).get("agents") or {}).values() if not a.get("revoked")]
    found = find(agents)
    return found if found and in_scope(scope, found.get("customer_id"), found.get("site")) else None


def _state(agent: dict[str, Any]) -> dict[str, Any]:
    return {"name": _text(agent, "hostname"), "os": _text(agent, "os"), "online": is_agent_online(agent)}


def _endpoint(req: Any, node: dict[str, Any], account: dict[str, Any] | None) -> dict[str, Any] | None:
    """The managed endpoint of a device, as the device table finds it (z9-device-table.js)."""
    ips, name = set(node_ips(node)), _text(node, "label").lower()
    found = _seen_agent(req, account, lambda agents: next((a for a in agents if str(a.get("linked_topology_node_id") or "") == str(node["id"])), None) or next(
        (a for a in agents if ips & {str(a.get("ip") or "").strip(), str(a.get("source_ip") or "").strip()}
         or name and name == str(a.get("hostname") or "").strip().lower()), None))
    return _state(found) if found else None


def _only_in_rmm(agent: dict[str, Any], label_id: str) -> dict[str, Any]:
    """An endpoint without a map device, with the same fields as a device of the map."""
    place = agent["location"] if isinstance(agent.get("location"), dict) else {}
    warranty = agent["warranty"] if isinstance(agent.get("warranty"), dict) else {}
    ip, mac = _text(agent, "ip"), _text(agent, "mac")
    return {
        "id": label_id, "name": _text(agent, "hostname") or _text(agent, "agent_id"), "category": "",
        "ips": [ip] if ip else [], "macs": [mac] if mac else [],
        "maker": _text(agent, "manufacturer"), "model": _text(agent, "model"),
        "customer": _text(agent, "customer_name"), "site": _text(agent, "site"),
        **{k: _text(place, k) for k in ("building", "floor", "room")}, "rack": "", "notes": "",
        "serial": _text(agent, "serial") or _text(agent, "serial_number"), "warrantyEnd": _text(warranty, "warranty_end", 20),
        "online": is_agent_online(agent), "links": [], "endpoint": _state(agent),
    }


def _route_device(req: Any) -> None:
    dev = map_reader(req)
    if not dev:
        return
    node_id, topo = str(req.body(allow_empty=False).get("id") or "").strip()[:200], req.topology()
    limits = dev["limits"]
    customers = list_customers(req.data_dir)["customers"]
    own = {str(n["id"]): n for n in topo.get("nodes") or [] if isinstance(n, dict) and n.get("id") and own_map_device(n, limits, customers)}
    node = own.get(node_id)
    if node is None and node_id.startswith(RMM_LABEL):
        agent = _seen_agent(req, dev["account"], lambda agents: next((a for a in agents if a.get("agent_id") == node_id[len(RMM_LABEL):]), None))
        node = own.get(str(agent.get("linked_topology_node_id") or "")) if agent else None  # it may have come on the map since
        if agent and node is None:
            req.send(200, {"ok": True, "device": _only_in_rmm(agent, node_id)})
            return
        node_id = str(node["id"]) if node else node_id
    if node is None:  # the same answer for a device of somebody else
        req.send(404, dict(NOT_FOUND))
        return
    macs = node_macs(node)
    asset = node["asset"] if isinstance(node.get("asset"), dict) else {}
    customer = next((c.get("name") for c in customers if c.get("id") == node.get("customerId")), "") if node.get("customerId") else ""
    req.send(200, {"ok": True, "device": {
        "id": node_id,
        "name": _text(node, "label") or node_id,
        "category": _text(node, "category", 40),
        "ips": node_ips(node)[:20],
        "macs": sorted(macs)[:20],
        "maker": _maker(req, node, next(iter(sorted(macs)), "")),
        "model": _text(node, "model"),
        "customer": str(customer or _text(node, "customer"))[:80],
        **{k: _text(node, k) for k in ("site", "building", "floor", "room", "rack")},
        "notes": _text(node, "notes", 2000),
        "serial": _text(asset, "serial"),
        "warrantyEnd": _text(asset, "warrantyEnd", 20),
        "online": node["online"] if isinstance(node.get("online"), bool) else None,
        "links": _connected(node_id, topo.get("links") or [], {i: _text(n, "label") or i for i, n in own.items()}),
        "endpoint": _endpoint(req, node, dev["account"]),
    }})


# HTTP routes (modules/core/z9_router.py). "public": it checks the token of the phone
ROUTES = [
    ("POST", "/api/v64/android-companion/device", _route_device, None, "public"),
]
