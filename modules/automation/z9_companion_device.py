"""The device behind a printed QR label, for Z9 Companion (/api/v64/android-companion/device).

The labels name a device of the map: /mobile?device=<id> (z9_cable_labels.py) or /?node=<id> (z9-asset-stickers.js). Ids such as
"gw-1" exist on many servers, so the app says when a label names another address than the server that it has asked."""
from __future__ import annotations

from typing import Any

from z9_account_limits import own_map_device
from z9_common import node_ips, node_macs
from z9_companion_scan import _maker, map_reader
from z9_rmm_customers import list_customers
from z9_rmm_roles import check_rmm_permission, in_scope, resolve_rmm_group_for_user, rmm_group_customer_scope, role_with_limits
from z9_rmm_store import _STATE_LOCK, _load_state_ro, is_agent_online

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


def _endpoint(req: Any, node: dict[str, Any], account: dict[str, Any] | None) -> dict[str, Any] | None:
    """The managed endpoint of a device, as the device table finds it (z9-device-table.js), if the RMM role of the account may see it."""
    role = "ugrp_admins"
    if account is not None:
        role = role_with_limits(account, resolve_rmm_group_for_user(req.data_dir, account["groups"])[0])
    if not check_rmm_permission(req.data_dir, role, "rmm_view")[0]:
        return None
    scope, ips, name = rmm_group_customer_scope(req.data_dir, role), set(node_ips(node)), _text(node, "label").lower()
    with _STATE_LOCK:
        agents = [a for a in (_load_state_ro(req.data_dir).get("agents") or {}).values() if not a.get("revoked")]
    found = next((a for a in agents if str(a.get("linked_topology_node_id") or "") == str(node["id"])), None) or next(
        (a for a in agents if ips & {str(a.get("ip") or "").strip(), str(a.get("source_ip") or "").strip()}
         or name and name == str(a.get("hostname") or "").strip().lower()), None)
    if not found or not in_scope(scope, found.get("customer_id"), found.get("site")):
        return None
    return {"name": _text(found, "hostname"), "os": _text(found, "os"), "online": is_agent_online(found)}


def _route_device(req: Any) -> None:
    dev = map_reader(req)
    if not dev:
        return
    node_id, topo = str(req.body(allow_empty=False).get("id") or "").strip()[:200], req.topology()
    limits = dev["limits"]
    customers = list_customers(req.data_dir)["customers"]
    own = {str(n["id"]): n for n in topo.get("nodes") or [] if isinstance(n, dict) and n.get("id") and own_map_device(n, limits, customers)}
    node = own.get(node_id)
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
