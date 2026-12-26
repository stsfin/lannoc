"""The public address of this network (/api/v44/net-intel): its provider, its name, and three blocklists."""
from __future__ import annotations

import json
import socket
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Any

from lannoc_common import ip_or_blank
from lannoc_external_lookups import lookup_allowed

DNSBL_ZONES = [
    ("Spamhaus ZEN", "zen.spamhaus.org"),
    ("SpamCop", "bl.spamcop.net"),
    ("Barracuda", "b.barracudacentral.org"),
]


def _http_get_text(url: str, timeout: float = 4.0) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": "Z9-Control-Center"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read().decode("utf-8", errors="replace").strip()


def check_public_net_intel(settings: dict[str, Any] | None = None) -> dict[str, Any]:
    ipv4 = ""
    ipv6 = ""
    asn = ""
    org = ""
    country = ""
    rdns = ""

    if not lookup_allowed(settings, "publicIp"):
        return {
            "ok": True,
            "disabled": True,
            "ipv4": "",
            "ipv6": "",
            "asn": "",
            "org": "",
            "country": "",
            "rdns": "",
            "dnsbl": [],
            "dnsblOff": not lookup_allowed(settings, "dnsbl"),
            "listedCount": 0,
            "checkedAt": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        }

    try:
        j = json.loads(_http_get_text("https://ipwho.is/", timeout=4.5))
        if j.get("success") is not False:
            ipv4, ipv6 = ip_or_blank(j.get("ip"), 4), ip_or_blank(j.get("ip"), 6)
            conn = j.get("connection") if isinstance(j.get("connection"), dict) else {}
            if conn.get("asn"):
                asn = f"AS{conn['asn']}"
            org = str(conn.get("isp") or conn.get("org") or "")
            country = str(j.get("country_code") or "")
    except Exception:
        pass

    if not ipv4:
        try:
            ipv4 = ip_or_blank(_http_get_text("https://api.ipify.org", timeout=3.5), 4)
        except Exception:
            pass

    try:
        ipv6 = ip_or_blank(_http_get_text("https://api6.ipify.org", timeout=2.5), 6) or ipv6
    except Exception:
        pass

    if ipv4 or ipv6:
        try:
            rdns = socket.gethostbyaddr(ipv4 or ipv6)[0]
        except Exception:
            rdns = ""

    dnsbl: list[dict[str, Any]] = []
    if ipv4 and lookup_allowed(settings, "dnsbl"):
        from lannoc_dnsbl_audit import lookup_dnsbl
        for label, zone in DNSBL_ZONES:
            listed, ans = lookup_dnsbl(ipv4, zone)
            dnsbl.append({"name": label, "zone": zone, "listed": bool(listed), "checked": listed is not None, "code": ans if listed else ""})

    return {
        "ok": True,
        "ipv4": ipv4,
        "ipv6": ipv6,
        "asn": asn,
        "org": org,
        "country": country,
        "rdns": rdns,
        "dnsbl": dnsbl,
        "dnsblOff": not lookup_allowed(settings, "dnsbl"),
        "listedCount": sum(1 for x in dnsbl if x["listed"]),
        "checkedAt": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
    }


_KEEP_SEC = 600  # the card asks at every visit, and each answer costs several requests to outside services
_kept: dict[str, Any] = {}


def _route_net_intel(req: Any) -> None:
    saved = req.settings()
    allowed = (lookup_allowed(saved, "publicIp"), lookup_allowed(saved, "dnsbl"))
    if req.query("fresh") or _kept.get("allowed") != allowed or time.monotonic() - _kept["at"] > _KEEP_SEC:
        _kept.update(allowed=allowed, answer=check_public_net_intel(settings=saved), at=time.monotonic())
    req.send(200, _kept["answer"])


# HTTP routes (modules/core/lannoc_router.py)
ROUTES = [
    ("GET", "/api/v44/net-intel", _route_net_intel, None),
]
