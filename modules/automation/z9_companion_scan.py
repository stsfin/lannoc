"""What the network scan of Z9 Companion found, compared with the map (/api/v64/android-companion/scan*).

Android hides MAC addresses from apps, so the phone sends IP addresses only. Two sites may use the same ones: the answer counts
only when the phone is in the network of this server, or when its owner says that the map is about the network it is in.

The phone of an administrator can also add devices. That of another account that may see the map only reads, and with an account
that is limited to some customers or sites it reads nothing about the devices of others."""
from __future__ import annotations

import datetime
import re
from typing import Any

from z9_account_limits import own_map_device
from z9_arp_guard import _read_arp_table
from z9_common import KeyedError, node_ips, node_macs, to_float
from z9_probe_hub import _bump_and_save, _clean_host, _infer_host_category, _peer
from z9_rmm_customers import list_customers

MAX_HOSTS = 256


def map_reader(req: Any, admin: bool = False) -> dict[str, Any] | None:
    """The paired phone that asks, with the limits of its account, or None after answering."""
    from business_mode import account_rights
    from z9_android_companion import authenticate_device
    dev = authenticate_device(req.data_dir, req.settings(), str(req.headers.get("Authorization") or ""))
    if not dev:
        req.send(401, {"ok": False, "error": "This phone is no longer paired with the server."})
        return None
    if not dev.get("signInOnly"):
        return {**dev, "mayAdd": True, "limits": {}, "account": None}
    if admin:
        req.send(403, {"ok": False, "error": "This needs a phone that an administrator has paired."})
        return None
    rights = account_rights(req.settings(), str(dev.get("actor") or ""))  # now, and not when the phone was paired
    if not rights or "map:read" not in rights["permissions"]:
        req.send(403, {"ok": False, "error": "Your account may not see the map."})
        return None
    return {**dev, "mayAdd": False, "limits": rights["limits"], "account": rights}


def _hosts(body: dict[str, Any]) -> list[dict[str, Any]]:
    raw = body.get("hosts")
    if not isinstance(raw, list) or len(raw) > MAX_HOSTS:
        raise ValueError(f"hosts must be a list of at most {MAX_HOSTS} devices")
    hosts = {h["ip"]: h for h in map(_clean_host, raw) if h and h["ip"]}
    return [{**h, "mac": ""} for h in hosts.values()]


def _same_network(req: Any, body: dict[str, Any]) -> bool:
    """The request comes from the address that the phone has in its Wi-Fi: no VPN, router or proxy has changed it on the way."""
    own = str(body.get("ownIp") or "").strip()
    return bool(own) and _peer(req).removeprefix("::ffff:") == own


class _Known:
    """The devices of the map, and the MAC addresses that this server sees behind the IP addresses."""

    def __init__(self, topo: dict[str, Any], verified: bool) -> None:
        self.nodes = [n for n in topo.get("nodes") or [] if isinstance(n, dict)]
        self.verified = verified
        self.arp = {row["ip"]: row["mac"] for row in _read_arp_table()}

    def find(self, ip: str) -> dict[str, Any] | None:
        mac = self.arp.get(ip, "")
        if mac:
            node = next((n for n in self.nodes if mac in node_macs(n)), None)
            if node:
                return node
        same = [n for n in self.nodes if ip in node_ips(n) and not (mac and node_macs(n))]  # another MAC address: another device
        here = [n for n in same if n.get("source") != "remote-probe"]
        # devices of a probe are at another site: they count only when the owner says that the phone is there
        return next(iter(here or ([] if self.verified else same)), None)


def _maker(req: Any, node: dict[str, Any] | None, mac: str) -> str:
    info = (node or {}).get("macInfo") if isinstance((node or {}).get("macInfo"), dict) else {}
    vendor = str((node or {}).get("vendor") or "")
    return str((vendor if vendor.lower() != "unknown" else "") or info.get("company") or (req.service("mac_lookup").known_maker(mac) if mac else ""))[:80]


def _route_compare(req: Any) -> None:
    """Which devices of the phone's network scan are on the map, with their makers."""
    dev = map_reader(req)
    if not dev:
        return
    body = req.body(allow_empty=False)
    hosts, verified = _hosts(body), _same_network(req, body)
    if not verified and body.get("sure") is not True:
        req.send(200, {"ok": True, "sameNetwork": False, "devices": []})
        return
    known, devices = _Known(req.topology(), verified), []
    limited = bool(dev["limits"].get("customers"))
    customers = list_customers(req.data_dir)["customers"] if limited else []
    for h in hosts:
        node = known.find(h["ip"])
        if limited and not (node and own_map_device(node, dev["limits"], customers)):
            devices.append({"ip": h["ip"], "known": False})  # the same answer for what is not on the map and what is not theirs
            continue
        mac = known.arp.get(h["ip"]) or next(iter(node_macs(node)), "")
        devices.append({
            "ip": h["ip"],
            "known": node is not None,
            "name": str((node or {}).get("label") or "")[:80],
            "maker": _maker(req, node, mac),
            "mac": mac,
            "category": str((node or {}).get("category") or "")[:40],
            "model": str((node or {}).get("model") or "")[:80],
            "room": str((node or {}).get("room") or "")[:60],
            "notes": str((node or {}).get("notes") or "")[:200],
        })
    req.send(200, {"ok": True, "sameNetwork": True, "mayAdd": dev["mayAdd"], "limited": limited, "devices": devices})


def _free_place(nodes: list[dict[str, Any]]) -> tuple[int, int]:
    """Where the page puts new devices too (modules/map/z9-new-devices.js)."""
    taken = [(to_float(n.get("x")) or 0.0, to_float(n.get("y")) or 0.0) for n in nodes]
    x, y = 1540, 1300
    while any(abs(a - x) < 160 and abs(b - y) < 60 for a, b in taken):
        x += 180
        if x > 2200:
            x, y = 1160, y + 115
    return x, y


def _new_node(host: dict[str, Any], mac: str, maker: str, taken: set[str], now_iso: str) -> dict[str, Any]:
    name = host["hostname"] or maker or "New Device"
    last = host["ip"].rsplit(".", 1)[-1]
    base = f"dev-{last}-{re.sub('[^0-9a-f]', '', mac.lower())[-4:] or 'scan'}"
    node_id, n = base, 2
    while node_id in taken:
        node_id, n = f"{base}-{n}", n + 1
    return {
        "id": node_id, "label": f"{name} (.{last})", "category": _infer_host_category(host["hostname"], host["openPorts"]),
        "discovered": True, "confirmed": False,  # shown as not approved until somebody confirms it
        "ips": [host["ip"]], "mac": mac, "macs": [mac] if mac else [], "vendor": maker or "Unknown", "ports": host["openPorts"], "room": "",
        "notes": f"Found by the network scan of Z9 Companion on {now_iso[:10]}.", "online": True, "lastSeen": now_iso, "discoveredAt": now_iso,
    }


def _route_add(req: Any) -> None:
    """Put devices that the phone's network scan found on the map."""
    dev = map_reader(req, admin=True)
    if not dev:
        return
    body = req.body(allow_empty=False)
    hosts, verified = _hosts(body), _same_network(req, body)
    if not verified and body.get("sure") is not True:
        raise KeyedError("cmpScanOtherNet", "The server can't tell whether this phone is in the network of the map.")
    now_iso = datetime.datetime.now().astimezone().isoformat(timespec="seconds")
    added = []
    with req.service("scan_lock"):
        topo = req.topology()
        known = _Known(topo, verified)
        gateway = next((n for n in known.nodes if n.get("id") == "gw-1"), None) or next((n for n in known.nodes if n.get("category") == "router"), None)
        for h in hosts:
            if known.find(h["ip"]):
                continue
            mac = known.arp.get(h["ip"], "")
            node = _new_node(h, mac, _maker(req, None, mac), {str(n.get("id")) for n in known.nodes}, now_iso)
            node["x"], node["y"] = _free_place(known.nodes)
            topo.setdefault("nodes", []).append(node)
            known.nodes.append(node)
            if gateway:
                topo.setdefault("links", []).append({"id": f"l-{node['id']}", "from": gateway["id"], "to": node["id"], "type": "wifi", "label": "New?", "confirmed": False})
            added.append(node["label"])
        if added:
            _bump_and_save(req, topo)
    if added:
        from z9_compliance_log import append_compliance_audit
        append_compliance_audit(req.data_dir, str(dev.get("actor") or ""), "map.devices_added", "Z9 Companion", details={"devices": added[:50], "count": len(added)})
    req.send(200, {"ok": True, "added": len(added)})


# HTTP routes (modules/core/z9_router.py). "public": each checks the token of the phone
ROUTES = [
    ("POST", "/api/v64/android-companion/scan",     _route_compare, None, "public"),
    ("POST", "/api/v64/android-companion/scan/add", _route_add,     None, "public"),
]
