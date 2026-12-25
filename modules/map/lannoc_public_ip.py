"""The public IP address (/api/v33/public-ip) and when it changed."""
from __future__ import annotations

import datetime
import json
import socket
from pathlib import Path
from typing import Any

from lannoc_cloud_accounts import _http_req
from lannoc_common import ip_or_blank, KeyedError, read_json, write_json
from lannoc_external_lookups import lookup_allowed


def check_public_ip(data_dir: Path, settings: dict[str, Any] | None = None) -> dict[str, Any]:
    hist_path = data_dir / "public-ip-history.json"
    now_iso = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    if not lookup_allowed(settings, "publicIp"):
        history: list[dict[str, Any]] = read_json(hist_path, [], list)
        return {
            "ok": False,
            "disabled": True,
            "ipv4": "",
            "ipv6": "",
            "asn": "",
            "org": "",
            "location": "",
            "rdns": "",
            "changed": False,
            "history": history[:15],
            "checkedAt": now_iso,
        }
    ipv4 = ""
    ipv6 = ""
    asn = ""
    org = ""
    country = ""
    city = ""
    rdns = ""

    try:
        _, raw = _http_req("https://ipinfo.io/json", timeout=6.0)
        j = json.loads(raw)
        ipv4, ipv6 = ip_or_blank(j.get("ip"), 4), ip_or_blank(j.get("ip"), 6)
        org = str(j.get("org") or "")
        if org.startswith("AS"):
            asn = org.split(" ", 1)[0]
        country = str(j.get("country") or "")
        city = str(j.get("city") or "")
    except Exception:
        pass
    if not ipv4:
        try:
            _, raw = _http_req("https://api.ipify.org?format=json", timeout=5.0)
            ipv4 = ip_or_blank(json.loads(raw).get("ip"), 4)
        except Exception:
            pass

    try:
        _, raw6 = _http_req("https://api6.ipify.org?format=json", timeout=4.0)
        ipv6 = ip_or_blank(json.loads(raw6).get("ip"), 6) or ipv6
    except Exception:
        pass

    if ipv4 or ipv6:
        try:
            rdns = socket.gethostbyaddr(ipv4 or ipv6)[0]
        except Exception:
            rdns = ""

    history: list[dict[str, Any]] = read_json(hist_path, [], list)

    changed = False
    now_iso = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    last = history[0] if history and isinstance(history[0], dict) else {}
    # A lookup that failed is not a changed address: an IPv6 address counts only when both are known.
    is_new = bool(ipv4) and (last.get("ipv4") != ipv4 or bool(ipv6 and last.get("ipv6") and last["ipv6"] != ipv6))
    if ipv6 and last and not is_new and not last.get("ipv6"):
        last["ipv6"] = ipv6  # saved with the next change
    if is_new:
        changed = bool(history)
        history.insert(0, {"ts": now_iso, "ipv4": ipv4, "ipv6": ipv6, "org": org, "rdns": rdns})
        history = history[:40]
        try:
            write_json(hist_path, history)
        except (KeyedError, OSError):
            pass

    return {
        "ok": bool(ipv4 or ipv6),
        "ipv4": ipv4,
        "ipv6": ipv6,
        "asn": asn,
        "org": org,
        "location": ", ".join(x for x in (city, country) if x),
        "rdns": rdns,
        "changed": changed,
        "history": history[:15],
        "checkedAt": now_iso,
    }


def _route_public_ip(req: Any) -> None:
    req.send(200, check_public_ip(req.data_dir, settings=req.settings()))


# HTTP routes (modules/core/lannoc_router.py)
ROUTES = [
    ("GET", "/api/v33/public-ip", _route_public_ip, None),
]
