"""The quarantine list: devices marked as quarantined; nothing is blocked."""
from __future__ import annotations

import ipaddress
import re
import secrets
import threading
from pathlib import Path
from typing import Any

from lannoc_common import KeyedError, list_full, now_iso, read_json, write_json

_QUARANTINE_LOCK = threading.Lock()


def _quarantine_path(data_dir: Path) -> Path:
    return Path(data_dir) / "v50_quarantine.json"


def list_quarantined(data_dir: Path) -> list[dict[str, Any]]:
    arr = read_json(_quarantine_path(data_dir), [])
    return [x for x in arr if isinstance(x, dict)] if isinstance(arr, list) else []


def _ip_or_mac(target: str) -> tuple[str, str]:
    raw = str(target or "").strip()
    try:
        return str(ipaddress.ip_address(raw)), ""
    except ValueError:
        pass
    if re.fullmatch(r"([0-9a-fA-F]{2}[:-]?){5}[0-9a-fA-F]{2}", raw):
        digits = re.sub(r"[^0-9a-f]", "", raw.lower())
        return "", ":".join(digits[i:i + 2] for i in range(0, 12, 2))
    raise KeyedError("errIpOrMac", "Enter an IP address or a MAC address.")


def quarantine_host(saved: dict[str, Any], data_dir: Path, ip: str = "", mac: str = "", reason: str = "", release: bool = False, target: str = "") -> dict[str, Any]:
    del saved
    ip_s, mac_s = _ip_or_mac(target or ip or mac)
    with _QUARANTINE_LOCK:
        arr = [x for x in list_quarantined(data_dir) if not ((ip_s and x.get("ip") == ip_s) or (mac_s and x.get("mac") == mac_s))]
        res: dict[str, Any] = {"ok": True, "action": "released"}
        if not release:
            if len(arr) >= 200:
                raise list_full(200)
            rec = {"id": "q_" + secrets.token_hex(4), "ip": ip_s, "mac": mac_s, "reason": str(reason or "").strip()[:160], "createdAt": now_iso()}
            arr.insert(0, rec)
            res = {"ok": True, "action": "quarantined", "blocked": False, "record": rec}
        write_json(_quarantine_path(data_dir), arr)
    return {**res, "quarantined": arr}


def _route_quarantine_get(req: Any) -> None:
    req.send(200, {"ok": True, "quarantined": list_quarantined(req.data_dir)})


def _route_quarantine_post(req: Any) -> None:
    body = req.body(allow_empty=False)
    req.send(200, quarantine_host(req.settings(), req.data_dir, ip=str(body.get("ip") or ""), mac=str(body.get("mac") or ""),
                                  target=str(body.get("target") or ""), reason=str(body.get("reason") or ""), release=bool(body.get("release", False))))


# HTTP routes (modules/core/lannoc_router.py)
ROUTES = [
    ("GET",  "/api/v50/quarantine",         _route_quarantine_get,        None),
    ("POST", "/api/v50/quarantine",         _route_quarantine_post,       None),
]
