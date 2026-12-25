"""The inbox of new devices (/api/v42/inbox*): seen on the network, but not on the map."""
from __future__ import annotations

from typing import Any

from lannoc_arp_guard import _read_arp_table
from lannoc_common import node_ips, node_macs


def list_discovery_inbox(saved: dict[str, Any], topology: dict[str, Any]) -> dict[str, Any]:
    nodes = (topology or {}).get("nodes") or []
    known = {x for n in nodes for x in (*node_ips(n), *node_macs(n))}
    ignored = set((saved or {}).get("v42IgnoredDiscovery") or [])
    items = [row for row in _read_arp_table() if not {row["ip"], row["mac"]} & (known | ignored)]
    return {"ok": True, "items": items[:40], "total": len(items), "ignoredCount": len(ignored)}


def ignore_discovery_item(saved: dict[str, Any], key: str, reset: bool = False) -> dict[str, Any]:
    old = [] if reset else [str(x) for x in (saved or {}).get("v42IgnoredDiscovery") or []]
    key = str(key or "").strip().upper()
    saved["v42IgnoredDiscovery"] = ([x for x in old if x != key] + ([key] if key else []))[-500:]
    return {"ok": True, "ignoredCount": len(saved["v42IgnoredDiscovery"])}


def _route_inbox(req: Any) -> None:
    saved = req.settings()
    req.send(200, list_discovery_inbox(saved, req.topology()))


def _route_inbox_ignore(req: Any) -> None:
    body = req.body(allow_empty=False)
    req.send(200, req.update_settings(lambda cur: ignore_discovery_item(cur, str(body.get("key") or ""), bool(body.get("reset")))))


# HTTP routes (modules/core/lannoc_router.py)
ROUTES = [
    ("GET",  "/api/v42/inbox",              _route_inbox,              None),
    ("POST", "/api/v42/inbox/ignore",       _route_inbox_ignore,       None),
]
