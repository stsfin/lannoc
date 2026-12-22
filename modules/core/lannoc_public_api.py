"""Z9 Control Center: the public API for other systems (/api/v1/*, described by /api/docs).

Reading the map summary and the devices, starting a scan, writing an event into the history and waking a device. An API key, the
Admin PIN session or a signed-in user works. Sign-in and the admin check of scan and webhook/event run in serve_map before the
router; waking a device checks for the "devices:power" permission here, because its path holds the device.
"""
from __future__ import annotations

import datetime
from typing import Any
from urllib.parse import unquote

from lannoc_automation import send_wol_magic_packet
from lannoc_ops import build_openapi_spec

_PREFIX = "/api/v1/devices/"


def _nodes(req: Any) -> list[dict[str, Any]]:
    return [n for n in (req.topology().get("nodes") or []) if isinstance(n, dict)]


def _route_docs(req: Any) -> None:
    req.send(200, build_openapi_spec())


def _route_summary(req: Any) -> None:
    topo = req.topology()
    nodes = [n for n in (topo.get("nodes") or []) if isinstance(n, dict)]
    meta = topo.get("meta") or {}
    req.send(200, {
        "ok": True,
        "version": meta.get("version"),
        "scannedAt": meta.get("scannedAt"),
        "nodesTotal": len(nodes),
        "online": sum(1 for n in nodes if n.get("online") is True),
        "offline": sum(1 for n in nodes if n.get("online") is False),
        "wan": meta.get("router") or {},
    })


def _route_devices(req: Any) -> None:
    devs = [{**{k: n.get(k) for k in ("id", "label", "category", "room", "online", "pingMs")},
             "ips": n.get("ips") or [], "mac": n.get("mac") or "", "vlan": n.get("vlan") or ""} for n in _nodes(req)]
    req.send(200, {"ok": True, "count": len(devs), "devices": devs})


def _route_device(req: Any) -> None:
    dev_id = unquote(req.path[len(_PREFIX):]).strip("/")
    node = next((n for n in _nodes(req) if n.get("id") == dev_id), None)
    if node:
        req.send(200, {"ok": True, "device": node})
    else:
        req.send(404, {"ok": False, "error": f"Device not found: {dev_id}"})


def _route_scan(req: Any) -> None:
    try:
        req.send(200, req.service("setup_tools")["quick_scan"]())
    except Exception as exc:
        req.service("log")(f"Quick scan error: {exc}")
        req.send(500, {"ok": False, "error": str(exc)})


def _route_event(req: Any) -> None:
    body = req.body(allow_empty=False)
    now_iso = datetime.datetime.now().astimezone().isoformat(timespec="seconds")
    text = lambda key, default="": str(body.get(key) or default).strip()
    req.service("history").add_event(text("kind", "info"), text("nodeId", "external"), text("title", "External Event"), text("detail"), now_iso, persist=True)
    req.send(200, {"ok": True, "ts": now_iso})


def _route_wake(req: Any) -> None:
    if not req.path.endswith("/wol"):
        req.send(404, {"ok": False, "error": "Not found"})
        return
    caller = req.service("caller")(req.headers)
    perms, groups = caller["permissions"], [str(g).lower() for g in caller["groups"]]
    if not (caller["admin"] or "*" in perms or "devices:power" in perms or "admin" in groups):
        req.send(403, {"ok": False, "error": "Admin PIN or devices:power permission required"})
        return
    dev_id = unquote(req.path[len(_PREFIX):-len("/wol")]).strip("/")
    node = next((n for n in _nodes(req) if n.get("id") == dev_id or str(n.get("label") or "").lower() == dev_id.lower()), None)
    macs = req.service("node_macs")(node) if node else []
    if not macs:
        req.send(404, {"ok": False, "error": f"Device or MAC not found for {dev_id}"})
        return
    for m in macs:  # a device with several network ports: wake it on each
        send_wol_magic_packet(m)
    req.send(200, {"ok": True, "id": node.get("id"), "mac": macs[0], "macs": macs})


ROUTES = [
    ("GET", "/api/docs", _route_docs, None),
    ("GET", "/api/v1/summary", _route_summary, None),
    ("GET", "/api/v1/devices", _route_devices, None),
    ("GET", "/api/v1/devices/*", _route_device, None),
    ("POST", "/api/v1/devices/*", _route_wake, None),
    ("POST", "/api/v1/scan", _route_scan, None),
    ("POST", "/api/v1/webhook/event", _route_event, None),
]
