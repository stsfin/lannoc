"""Z9 Control Center: the setup wizard and the factory reset (/api/onboarding/*).

The wizard starts the map empty, with the demo network, or with a scan whose devices it places on the map. The map that is
replaced is backed up first. Status needs no sign-in, because the wizard opens before there is one; the POST routes go through
the admin check in serve_map.

Finding the local networks, the blank map and the scan are in serve_map: the "setup_tools" service hands them over.
"""
from __future__ import annotations

import ipaddress
import json
import re
import threading
from typing import Any

from lannoc_backup_routes import backup_before_replacing

LANGS = frozenset("en fi sv de fr cs it pl et lv lt nb da nl el bg hu sk sl ga mt uk sq is sr es pt hi th ko ja".split())
THEMES = frozenset(("charcoal", "dark", "navy", "slate", "paper", "light"))
_COLUMNS = 6  # of the devices a first scan places


def _hint_ips(req: Any) -> list[str]:
    """Addresses that tell which network the browser is on."""
    http = req.http
    return [
        req.headers.get("Host") or "",
        str(req.headers.get("X-Forwarded-For") or "").split(",")[0].strip(),
        req.headers.get("X-Real-IP") or "",
        http.client_address[0] if getattr(http, "client_address", None) else "",
    ]


def _route_status(req: Any) -> None:
    tools, saved = req.service("setup_tools"), req.settings()
    prefs = saved.get("uiPreferences") if isinstance(saved.get("uiPreferences"), dict) else {}
    nets = tools["detect_networks"](hint_ips=_hint_ips(req))
    try:
        node_count = len(req.topology().get("nodes") or [])
    except Exception:
        node_count = 0
    req.send(200, {
        "ok": True,
        "needsOnboarding": not saved.get("onboardingComplete") and node_count <= 2,
        "detectedSubnet": nets[0][0],
        "detectedGateway": nets[0][1],
        "detectedSubnets": [{"subnet": s, "gateway": g} for s, g in nets],
        "hasDemo": tools["demo_path"].is_file(),
        "isWindowsStandalone": False,
        "lang": str(prefs.get("lang") or "en"),
        "theme": str(prefs.get("theme") or "dark"),
    })


def _route_reset(req: Any) -> None:
    tools = req.service("setup_tools")
    try:
        req.body(allow_empty=True)
        subnet, gateway = tools["detect_networks"](hint_ips=_hint_ips(req))[0]
        req.service("update_and_apply_settings")(lambda cur: cur.clear())
        with req.service("scan_lock"):
            req.service("new_macs")[1]([])
            backup_before_replacing(req, "the factory reset")
            topo = tools["blank_topology"](subnet_str=subnet, gw_ip=gateway, room_name="Network")
            topo.setdefault("meta", {})["version"] = 1
            req.service("save_topology")(topo)
        req.service("log")("Factory reset completed via Settings -> Reset & Setup Wizard")
        req.send(200, {"ok": True, "needsOnboarding": True})
    except Exception as exc:
        req.send(500, {"ok": False, "error": str(exc)})


def _replace_map(req: Any, topo: dict[str, Any]) -> None:
    with req.service("scan_lock"):
        try:
            prev = int((req.topology().get("meta") or {}).get("version") or 1)
        except Exception:
            prev = 1
        topo.setdefault("meta", {})["version"] = max(2, prev + 1)
        backup_before_replacing(req, "the setup wizard")
        req.service("save_topology")(topo)


def _new_node(item: dict[str, Any], ips: list[str], index: int, room: str, taken: set[str], infer: Any) -> dict[str, Any]:
    mac, host, vendor = (str(item.get(k) or "").strip() for k in ("mac", "hostname", "vendor"))
    first = ips[0] if ips else ""
    base = "dev-" + (re.sub(r"[^a-zA-Z0-9_-]+", "-", host or first or mac or "dev").strip("-").lower() or "dev")
    nid, n = base, 2
    while nid in taken:
        nid, n = f"{base}-{n}", n + 1
    taken.add(nid)
    category, icon = infer(vendor, host)
    node: dict[str, Any] = {
        "id": nid,
        "label": host or (f"{vendor} ({first})" if vendor and first else first or mac or "Device"),
        "ips": ips,
        "category": category,
        "room": room,
        "icon": icon,
        "x": 160 + index % _COLUMNS * 175,
        "y": 380 + index // _COLUMNS * 120,
        "online": True,
        "pingMs": item.get("pingMs"),
        "lastSeen": item.get("seenAt") or "",
    }
    if mac:
        node.update({"mac": mac, "macs": [mac]})
    if vendor:
        node["vendor"] = vendor
    if item.get("macInfo") is not None:
        node["macInfo"] = item["macInfo"]
    return node


def _place_found(req: Any, found: list[dict[str, Any]], room: str) -> None:
    """Puts the devices of the first scan on the map, in rows under the router."""
    with req.service("scan_lock"):
        topo = req.topology()
        nodes, links = topo.setdefault("nodes", []), topo.setdefault("links", [])
        known_ips = {str(ip) for n in nodes for ip in [*(n.get("ips") or []), n.get("ip")] if ip}
        taken = {str(n.get("id") or "") for n in nodes}
        placed = 0
        for item in found:
            ips = [str(x) for x in (item.get("ips") or []) if x]
            if known_ips & set(ips):
                continue
            known_ips |= set(ips)
            node = _new_node(item, ips, placed, room, taken, req.service("setup_tools")["infer_category"])
            placed += 1
            nodes.append(node)
            links.append({"id": f"link-router-{node['id']}", "from": "router-1", "to": node["id"], "type": "lan"})
        meta = topo.setdefault("meta", {})
        meta["version"] = int(meta.get("version") or 1) + 1
        req.service("save_topology")(topo)
        req.service("new_macs")[1]([])


def _scan(req: Any, subnet: str, room: str, mac_lookup: bool) -> dict[str, Any]:
    tools = req.service("setup_tools")
    if mac_lookup:
        def _mut(cur: dict[str, Any]) -> None:
            cfg = cur.get("macLookup")
            cur["macLookup"] = {**(cfg if isinstance(cfg, dict) else {}), "enabled": True, "autoEnrich": True}
        req.service("update_and_apply_settings")(_mut)
    res = tools["quick_scan"](skip_mac_lookup=not mac_lookup, subnet_override=subnet)
    found = list((res or {}).get("newMacs") or [])
    if found:
        _place_found(req, found, room)
        res["newMacs"] = []
    threading.Thread(target=tools["enrich_later"], daemon=True).start()
    return res


def _route_complete(req: Any) -> None:
    tools = req.service("setup_tools")
    try:
        body = req.body(allow_empty=True)
        action = str(body.get("action") or "blank").strip().lower()
        lang, theme = str(body.get("lang") or "").strip().lower(), str(body.get("theme") or "").strip().lower()

        def _mut(cur: dict[str, Any]) -> None:
            cur["onboardingComplete"] = True
            prefs = cur.get("uiPreferences")
            prefs = dict(prefs) if isinstance(prefs, dict) else {}
            if lang in LANGS:
                prefs["lang"] = lang
            if theme in THEMES:
                prefs["theme"] = "charcoal" if theme == "dark" else theme
            cur["uiPreferences"] = prefs

        req.update_settings(_mut)
        if action == "demo":
            if not tools["demo_path"].is_file():
                req.send(404, {"ok": False, "error": "modules/demo/demo-topology.json not found"})
                return
            _replace_map(req, json.loads(tools["demo_path"].read_text(encoding="utf-8-sig")))
            req.send(200, {"ok": True, "action": "demo"})
            return
        if action not in ("scan", "blank"):
            req.send(400, {"ok": False, "error": "Invalid onboarding action"})
            return
        subnet, gateway = str(body.get("subnet") or "").strip(), str(body.get("gateway") or "").strip()
        if subnet:
            try:
                net = ipaddress.IPv4Network(subnet, strict=False)
            except ValueError:
                req.send(400, {"ok": False, "error": "Invalid subnet CIDR (e.g. 192.168.0.0/24)"})
                return
            subnet, auto_gw = str(net), str(ipaddress.IPv4Address(int(net.network_address) + 1))
        else:
            subnet, auto_gw = tools["detect_networks"](hint_ips=_hint_ips(req))[0]
        room = str(body.get("roomName") or "").strip() or tools["room_names"].get(lang, "Network")
        _replace_map(req, tools["blank_topology"](subnet_str=subnet, gw_ip=gateway or auto_gw, room_name=room))
        res = _scan(req, subnet, room, bool(body.get("macLookup"))) if action == "scan" else None
        req.send(200, {"ok": True, "action": action, "scan": res})
    except Exception as exc:
        req.send(500, {"ok": False, "error": str(exc)})


ROUTES = [
    ("GET", "/api/onboarding/status", _route_status, None),
    ("POST", "/api/onboarding/complete", _route_complete, None),
    ("POST", "/api/onboarding/reset", _route_reset, None),
]
