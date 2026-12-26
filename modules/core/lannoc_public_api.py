"""Z9 Control Center: the public API for other systems (/api/v1/*, described by /api/docs).

Reading the map summary and the devices, starting a scan, writing an event into the history and waking a device. An API key, the
Admin PIN session or a signed-in user works. Sign-in and the admin check of scan and webhook/event run in serve_map before the
router; waking a device checks for the "devices:power" permission here, because its path holds the device.
"""
from __future__ import annotations

import datetime
import re
from typing import Any
from urllib.parse import unquote

from lannoc_wake_on_lan import send_wol_magic_packet
from lannoc_common import node_ips, node_macs

_PREFIX = "/api/v1/devices/"

_KIND = re.compile(r"^[a-z][a-z0-9_-]{0,31}$")
_EVENT_LIMITS = {"nodeId": 120, "title": 180, "detail": 2000}


def _op(summary: str, answer: str, *, params: tuple[dict[str, Any], ...] = (), body: dict[str, Any] | None = None,
        security: list[dict[str, list[str]]] | None = None, **errors: str) -> dict[str, Any]:
    out: dict[str, Any] = {"summary": summary, "responses": {
        "200": {"description": answer}, **{k.lstrip("e"): {"description": v} for k, v in errors.items()}}}
    if params:
        out["parameters"] = list(params)
    if body is not None:
        out["requestBody"] = {"required": bool(body.get("required")), "content": {"application/json": {"schema": {"type": "object", **body}}}}
    if security is not None:
        out["security"] = security
    return out


def build_openapi_spec() -> dict[str, Any]:
    """What other systems may call, as OpenAPI 3.0.3."""
    text, denied = {"type": "string"}, "No valid API key or sign-in"
    dev = {"name": "id", "in": "path", "required": True, "schema": text}
    flow = {**dev, "name": "flowId"}
    return {
        "openapi": "3.0.3",
        "info": {"title": "Z9 Control Center API", "version": "1.1.0",
                 "description": "The map, scans, events, Wake-on-LAN and webhooks for other systems. Make the API key under Settings, Security & API."},
        "security": [{"apiKey": []}, {"bearer": []}],
        "components": {"securitySchemes": {
            "apiKey": {"type": "apiKey", "in": "header", "name": "X-Api-Key"},
            "bearer": {"type": "http", "scheme": "bearer"},
            "flowSecret": {"type": "apiKey", "in": "header", "name": "X-Webhook-Secret"},
            "ticketSecret": {"type": "apiKey", "in": "header", "name": "X-PSA-Secret"},
        }},
        "paths": {
            "/api/v1/summary": {"get": _op("How many devices there are and are online, and the internet connection", "The summary", e401=denied)},
            "/api/v1/devices": {"get": _op("All devices", "The devices", e401=denied)},
            "/api/v1/devices/{id}": {"get": _op("One device with everything the map holds of it", "The device", params=(dev,), e401=denied, e404="No such device")},
            "/api/v1/devices/{id}/wol": {"post": _op("Wake a device, by its id or its name", "The Wake-on-LAN packet was sent", params=(dev,), e401=denied, e403="The user may not switch devices", e404="No such device, or it has no MAC address")},
            "/api/v1/scan": {"post": _op("Scan the network now", "The result, once the scan is done", e401=denied)},
            "/api/v1/webhook/event": {"post": _op("Write an event into the history", "The event was written", body={
                "properties": {k: {"type": "string", "maxLength": n} for k, n in _EVENT_LIMITS.items()} | {"kind": {"type": "string", "default": "info", "pattern": _KIND.pattern}},
                "required": ["title"]}, e400="No title and no detail", e401=denied)},
            "/api/v41/flows/webhook/{flowId}": {"post": _op("Start a flow with its own secret", "What the flow did", params=(flow,), body={
                "properties": {"dryRun": {"type": "boolean", "default": False}, "event": text, "ip": text, "node": text, "message": text},
                "additionalProperties": True}, security=[{"flowSecret": []}, {"bearer": []}], e401="Wrong secret, or the webhook or the flow is turned off")},
            "/api/v57/tickets/webhook-inbound": {"post": _op("Open or change a ticket from a helpdesk", "The ticket", body={
                "properties": {k: text for k in ("external_id", "ticket_id", "title", "description", "status", "priority", "assignee", "note", "provider")}},
                security=[{"ticketSecret": []}, {"bearer": []}], e400="The ticket no longer exists", e401="Wrong secret")},
            "/metrics": {"get": _op("Prometheus metrics", "The metrics as text", e401=denied)},
            "/api/docs": {"get": _op("This description", "OpenAPI 3.0.3")},
        },
    }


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
             "ips": node_ips(n), "mac": n.get("mac") or " / ".join(node_macs(n)), "vlan": n.get("vlan") or ""} for n in _nodes(req)]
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
    said = {k: str(body.get(k) or "").strip()[:n] for k, n in _EVENT_LIMITS.items()}
    if not said["title"] and not said["detail"]:
        req.send(400, {"ok": False, "error": "title or detail is required"})
        return
    kind = str(body.get("kind") or "").strip().lower()
    now_iso = datetime.datetime.now().astimezone().isoformat(timespec="seconds")
    req.service("history").add_event(kind if _KIND.match(kind) else "info", said["nodeId"] or "external", said["title"] or "External Event", said["detail"], now_iso, persist=True)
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
    ("POST", "/api/v1/devices/*", _route_wake, None, "api_key"),
    ("POST", "/api/v1/scan", _route_scan, None),
    ("POST", "/api/v1/webhook/event", _route_event, None),
]
