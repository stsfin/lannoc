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

from business_mode import forget_all_accounts
from z9_backup import map_version
from z9_backup_routes import replace_map
from z9_baseline import baseline_path
from z9_common import KeyedError
from z9_msp_fleet_data import customer_scope
from z9_rmm_endpoint_tools import confirmed_actor

LANGS = frozenset("en fi sv de fr cs it pl et lv lt nb da nl el bg hu sk sl ga mt uk sq is sr es pt hi th ko ja ro hr tr pt-br id fil zh-cn zh-tw ar ur".split())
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
    try:
        node_count = len(req.topology().get("nodes") or [])
    except Exception:
        node_count = 0
    needed = not saved.get("onboardingComplete") and node_count <= 2
    # Once Z9 is set up, only an administrator (who can open the wizard again) is told the networks of the server.
    nets = tools["detect_networks"](hint_ips=_hint_ips(req)) if needed or req.is_admin() else []
    req.send(200, {
        "ok": True,
        "needsOnboarding": needed,
        "detectedSubnet": nets[0][0] if nets else "",
        "detectedGateway": nets[0][1] if nets else "",
        "detectedSubnets": [{"subnet": s, "gateway": g} for s, g in nets],
        "hasDemo": tools["demo_path"].is_file(),
        "lang": str(prefs.get("lang") or "en"),
        "theme": str(prefs.get("theme") or "dark"),
    })


def _route_reset(req: Any) -> None:
    if customer_scope(req) is not None or not req.is_admin():
        req.send(403, {"ok": False, "error_key": "obErrScope", "error": "Only an administrator who sees every customer can reset this server."})
        return
    if not confirmed_actor(req, req.body(allow_empty=True)):
        return
    tools = req.service("setup_tools")
    subnet, gateway = tools["detect_networks"](hint_ips=_hint_ips(req))[0]

    def _clear() -> None:
        # Before the blank map is saved: with Business Mode off it goes to the file, and the shared one in the database stays.
        req.service("update_and_apply_settings")(lambda cur: cur.clear())
        req.service("new_macs")[1]([])
        baseline_path(req.topology_path()).unlink(missing_ok=True)  # of the map that is gone
        forget_all_accounts(req)
        req.service("sign_in")["reopen_setup"]()
    replace_map(req, tools["blank_topology"](subnet_str=subnet, gw_ip=gateway, room_name="Network"), "the factory reset", _clear)
    req.service("log")("Factory reset completed via Settings -> Reset & Setup Wizard")
    req.send(200, {"ok": True, "needsOnboarding": True})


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
        topo.setdefault("meta", {})["version"] = map_version(topo) + 1
        req.service("save_topology")(topo)
        req.service("new_macs")[1]([])


def _scan(req: Any, subnet: str, room: str, mac_lookup: bool) -> dict[str, Any]:
    tools = req.service("setup_tools")
    if mac_lookup:
        def _mut(cur: dict[str, Any]) -> None:
            cfg = cur.get("maclookup")
            cur["maclookup"] = {**(cfg if isinstance(cfg, dict) else {}), "enabled": True, "autoEnrich": True}
        req.service("update_and_apply_settings")(_mut)
    res = tools["quick_scan"](skip_mac_lookup=not mac_lookup, subnet_override=subnet)
    found = list((res or {}).get("newMacs") or [])
    if found:
        _place_found(req, found, room)
        res["newMacs"] = []
    threading.Thread(target=tools["enrich_later"], args=(mac_lookup,), daemon=True).start()
    return res


def _network(req: Any, body: dict[str, Any]) -> tuple[str, str]:
    """The subnet and the router's address the wizard asked for, or else the detected ones."""
    subnet, gateway = str(body.get("subnet") or "").strip(), str(body.get("gateway") or "").strip()
    if subnet:
        try:
            net = ipaddress.IPv4Network(subnet, strict=False)
        except ValueError:
            net = None
        if net is None or not 8 <= net.prefixlen <= 30:
            raise KeyedError("obInvalidSubnet", "Invalid subnet CIDR (e.g. 192.168.0.0/24)")
        subnet, found = str(net), str(net.network_address + 1)
    else:
        subnet, found = req.service("setup_tools")["detect_networks"](hint_ips=_hint_ips(req))[0]
    if gateway:
        try:
            gateway = str(ipaddress.IPv4Address(gateway))
        except ValueError:
            raise KeyedError("obErrGateway", "The address of the router is not a valid IPv4 address.") from None
    return subnet, gateway or found


def _finish(req: Any, lang: str, theme: str) -> None:
    def _mut(cur: dict[str, Any]) -> None:
        cur["onboardingComplete"] = True
        prefs = dict(cur["uiPreferences"]) if isinstance(cur.get("uiPreferences"), dict) else {}
        if lang in LANGS:
            prefs["lang"] = lang
        if theme in THEMES:
            prefs["theme"] = "charcoal" if theme == "dark" else theme
        cur["uiPreferences"] = prefs
    req.update_settings(_mut)


def _route_complete(req: Any) -> None:
    """Checks everything first: the wizard counts as done only once the new map is there, or it would not come back."""
    tools, body = req.service("setup_tools"), req.body(allow_empty=True)
    action = str(body.get("action") or "blank").strip().lower()
    lang, theme = str(body.get("lang") or "").strip().lower(), str(body.get("theme") or "").strip().lower()
    if action not in ("demo", "scan", "blank"):
        raise KeyedError("obErrAction", "Choose the demo, a scan or an empty map.")
    res = None
    if action == "demo":
        try:
            topo = json.loads(tools["demo_path"].read_text(encoding="utf-8-sig"))
        except (OSError, ValueError) as exc:
            raise KeyedError("obErrDemo", "The demo network is missing from this installation.") from exc
        replace_map(req, topo, "the setup wizard")
    else:
        subnet, gateway = _network(req, body)
        room = str(body.get("roomName") or "").strip()[:60] or tools["room_names"].get(lang, "Network")
        replace_map(req, tools["blank_topology"](subnet_str=subnet, gw_ip=gateway, room_name=room), "the setup wizard")
        if action == "scan":
            res = _scan(req, subnet, room, bool(body.get("macLookup")))
    _finish(req, lang, theme)
    req.send(200, {"ok": True, "action": action, **({"scan": res} if action != "demo" else {})})


ROUTES = [
    ("GET", "/api/onboarding/status", _route_status, None),
    ("POST", "/api/onboarding/complete", _route_complete, None),
    ("POST", "/api/onboarding/reset", _route_reset, None),
]
