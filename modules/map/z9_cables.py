"""What counts as a cable, and the ID and the link on its labels: /?node=<far end>&cable=<ID of the connection>."""
from __future__ import annotations

import hashlib
import ssl
import urllib.parse
from typing import Any

_NEVER = ("virtual", "vm", "vpn", "s2s-vpn", "zigbee", "matter", "thread", "bluetooth", "ble", "zwave", "z-wave")
_RADIO = ("wifi", "wireless", "wlan", "backhaul", "mesh")
_SWITCHES = ("switch", "unmanaged_switch")


def link_ends(link: dict[str, Any]) -> tuple[str, str]:
    return str(link.get("from") or link.get("source") or ""), str(link.get("to") or link.get("target") or "")


def has_cable(link: dict[str, Any], by_id: dict[str, dict[str, Any]]) -> bool:
    """Whether there is a cable to put a label on. A device that a scan has found is entered as Wi-Fi, and a mesh may have a
    cable: a port number, or a switch at one end, says that there is one."""
    kind = str(link.get("type") or "ethernet").strip().lower()
    label = str(link.get("label") or "").strip().lower().rstrip("0123456789").split()
    if kind in _NEVER or (label and label[-1] in ("vm", "vms")):
        return False
    return kind not in _RADIO or bool(link.get("srcPort") or link.get("dstPort")) or any(
        (by_id.get(end) or {}).get("category") in _SWITCHES for end in link_ends(link))


def _own_id(link: dict[str, Any]) -> str:
    return str(link.get("cableId") or "").strip()


def _made_id(text: str) -> str:
    return "CBL-" + hashlib.sha1(text.encode("utf-8")).hexdigest()[:6].upper()


def _id_from_ends(link: dict[str, Any]) -> str:
    src, dst = link_ends(link)
    return _made_id("|".join(sorted([f"{src}:{link.get('srcPort') or ''}", f"{dst}:{link.get('dstPort') or ''}"])))


def cable_id(link: dict[str, Any]) -> str:
    """The ID that somebody gave the cable, or one made from its two ends."""
    return _own_id(link) or _id_from_ends(link)


def keep_cable_ids(before: Any, topo: dict[str, Any]) -> None:
    """A cable that is plugged in elsewhere keeps the ID that is printed on it, and a new one in its old place gets another."""
    if not isinstance(before, dict):
        return
    by_id = {str(n.get("id")): n for n in before.get("nodes") or [] if isinstance(n, dict)}
    old = {str(k["id"]): k for k in before.get("links") or [] if isinstance(k, dict) and k.get("id") and has_cable(k, by_id)}
    links = [k for k in topo.get("links") or [] if isinstance(k, dict)]
    for link in links:
        was = old.get(str(link.get("id") or ""))
        if not was or _own_id(link):
            continue
        emptied = "cableId" in link and _own_id(was)  # somebody wants the automatic ID again
        if not emptied and cable_id(was) != cable_id(link):
            link["cableId"] = cable_id(was)
    taken = {_own_id(k) for k in links}
    for link in links:
        if link.get("id") and not _own_id(link) and _id_from_ends(link) in taken:
            link["cableId"] = _made_id(str(link["id"]))


def cable_link(cable: str, node: str = "") -> str:
    """Where the code of a label leads. The Android app opens the device; the browser opens the cable."""
    return "/?" + urllib.parse.urlencode({k: v for k, v in (("node", node), ("cable", cable)) if v}, quote_via=urllib.parse.quote)


def page_address(req: Any) -> str:
    """The address under which the browser has opened Z9."""
    https = str(req.headers.get("X-Forwarded-Proto") or "").lower() == "https" or isinstance(req.http.connection, ssl.SSLSocket)
    return f"{'https' if https else 'http'}://{req.headers.get('Host') or 'localhost:8080'}"
