"""A device got a new address: which settings still have the old one, and changing them (/api/settings/device-address).

The map follows a device by its MAC, so a scan moves it to its new address by itself. The settings of an integration hold an
address of their own. The old addresses come from the device's change history (lannoc_device_history) and from the devices
that were merged into it (mergedNodes), the list on the Device Merging card.
"""
from __future__ import annotations

import ipaddress
import re
from typing import Any

from lannoc_asus_sync import BRANDS, router_type
from lannoc_common import KeyedError, node_ips
from lannoc_device_history import address_changes

_ADDRESS_KEY = re.compile(r"(host|hosts|url|urls|ip|ips|address|server)$", re.I)
_SKIP = {"security"}
_NAMES = {
    "prusaHost": "PrusaLink", "truenasHost": "TrueNAS", "windowsHost": "Windows Server", "dirigera": "IKEA DIRIGERA", "hue": "Philips Hue",
    "homeAssistant": "Home Assistant", "homey": "Homey", "ilo": "HPE iLO", "nebula": "Zyxel Nebula", "aruba": "Aruba", "routeros": "MikroTik RouterOS",
    "sagemcom": "Sagemcom", "snmp": "SNMP", "swos": "MikroTik SwOS", "routerFirewall": "OPNsense / OpenWrt",
}


def _ipv4(value: Any) -> str:
    try:
        return str(ipaddress.IPv4Address(str(value or "").strip()))
    except ValueError:
        return ""


def _pattern(ip: str) -> "re.Pattern[str]":
    return re.compile(rf"(?<![\d.]){re.escape(ip)}(?!\d|\.\d)")


def change_address(settings: dict[str, Any], old: str, new: str = "") -> list[str]:
    """The names of the settings that have the old address. With a new one, it takes the place of the old one in them."""
    pat, found = _pattern(old), []

    def walk(box: Any, name: str) -> None:
        for key, val in list(box.items()) if isinstance(box, dict) else list(enumerate(box)):
            named = _NAMES.get(str(key)) or (str(val.get("name") or "").strip() if isinstance(val, dict) else "") or name
            if isinstance(val, (dict, list)):
                walk(val, named)
            elif isinstance(val, str) and (isinstance(box, list) or _ADDRESS_KEY.search(str(key))) and pat.search(val):
                if re.fullmatch(r"[\d.]+/\d+", val.strip()):
                    continue  # a network, not a device
                if new:
                    box[key] = pat.sub(new, val)
                if named not in found:
                    found.append(named)

    for section, val in settings.items():
        if section in _SKIP or not isinstance(val, (dict, list)):
            continue
        name = str(val.get("name") or "").strip() if isinstance(val, dict) else ""
        if section == "asus":
            name = name or BRANDS.get(router_type(settings), "ASUS")
        walk(val, name or _NAMES.get(section, section))
    return found


def _merged_away(node: dict[str, Any]) -> dict[str, str]:
    """{old address: when merged} of the devices merged into this one that were offline then: nothing answers there."""
    return {ip: str(entry.get("mergedAt") or "") for entry in node.get("mergedNodes") or [] if isinstance(entry, dict)
            and isinstance(entry.get("node"), dict) and entry["node"].get("online") is False for ip in map(_ipv4, node_ips(entry["node"])) if ip}


def moved_devices(settings: dict[str, Any], nodes: Any, history: dict[str, list[dict[str, Any]]]) -> list[dict[str, Any]]:
    """The devices whose old address is still in the settings, though no device on the map has it any more."""
    nodes = [n for n in nodes if isinstance(n, dict) and n.get("id")] if isinstance(nodes, list) else []
    in_use = {ip for n in nodes for ip in node_ips(n) if ip not in _merged_away(n)}
    latest: dict[str, tuple[str, dict[str, Any], str]] = {}
    for node in nodes:
        gone = _merged_away(node)
        now = [ip for ip in map(_ipv4, node_ips(node)) if ip and ip not in gone]
        if len(now) == 1:
            latest.update({old: (ts, node, now[0]) for old, ts in gone.items() if old not in in_use and ts >= latest.get(old, ("",))[0]})
        for ch in history.get(str(node["id"])) or []:
            before, after = ([_ipv4(x) for x in str(ch.get(k) or "").split(",")] for k in ("from", "to"))
            fresh = [ip for ip in now if ip in after and ip not in before] or (now if len(now) == 1 else [])
            for old in before:
                if old and fresh and old not in in_use and str(ch.get("ts") or "") >= latest.get(old, ("",))[0]:
                    latest[old] = (str(ch.get("ts") or ""), node, fresh[0])
    out = []
    for old, (_, node, new) in latest.items():
        names = change_address(settings, old)
        if names:
            out.append({"nodeId": str(node["id"]), "label": str(node.get("label") or node["id"]), "from": old, "to": new, "settings": names})
    return out


# ── HTTP routes ──────────────────────────────────────────────────────────────

def _route_get(req: Any) -> None:
    if not req.is_admin():
        req.send(200, {"ok": True, "moves": []})
        return
    asked = [ip for ip in map(_ipv4, req.query("from", "").split(",")) if ip]
    if asked:  # the dialog that combines two devices asks about the addresses of the one that is gone
        found = [{"from": ip, "settings": change_address(req.settings(), ip)} for ip in asked[:16]]
        req.send(200, {"ok": True, "moves": [f for f in found if f["settings"]]})
        return
    req.send(200, {"ok": True, "moves": moved_devices(req.settings(), req.topology().get("nodes"), address_changes(req.data_dir))})


def _route_change(req: Any) -> None:
    body = req.body(allow_empty=False)
    old, new = _ipv4(body.get("from")), _ipv4(body.get("to"))
    if not new or new not in {ip for n in req.topology().get("nodes") or [] if isinstance(n, dict) for ip in node_ips(n)}:
        raise KeyedError("errMovedTo", f"No device on the map has the address {new}.", {"to": new or str(body.get("to") or "")[:60]})
    names = req.service("apply_settings")(lambda s: change_address(s, old, new)) if old and old != new else []
    if not names:
        raise KeyedError("errMovedGone", f"No setting has the address {old} any more.", {"from": old or str(body.get("from") or "")[:60]})
    req.service("log")(f"The address {old} was changed to {new} in the settings of {', '.join(names)}")
    req.send(200, {"ok": True, "from": old, "to": new, "settings": names})


ROUTES = [
    ("GET",  "/api/settings/device-address", _route_get,    None),
    ("POST", "/api/settings/device-address", _route_change, None, "settings:write"),
]
