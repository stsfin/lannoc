"""The monitors of Uptime Kuma (/api/v39/uptime-kuma), also for the public status page."""
from __future__ import annotations

import json
import ssl
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Any

from lannoc_common import build_base_url, service_failed
from lannoc_status_page import get_status_page_config

_KUMA_STATE = {0: "down", 1: "up", 2: "pending", 3: "maintenance"}


def fetch_uptime_kuma(saved: dict[str, Any], timeout: float = 10) -> dict[str, Any]:
    cfg = get_status_page_config(saved)
    if not cfg.get("kumaEnabled"):
        return {"ok": True, "enabled": False, "monitors": []}
    raw = str(cfg.get("kumaUrl") or "").strip().rstrip("/")
    base = raw if raw.startswith(("http://", "https://")) else build_base_url(raw, "http")[0]
    slug = str(cfg.get("kumaSlug") or "").strip("/")
    if not base or not slug:
        return {"ok": True, "enabled": True, "configured": False, "monitors": []}
    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE
    req1 = urllib.request.Request(f"{base}/api/status-page/{urllib.parse.quote(slug)}", headers={"Accept": "application/json"})
    req2 = urllib.request.Request(f"{base}/api/status-page/heartbeat/{urllib.parse.quote(slug)}", headers={"Accept": "application/json"})
    with urllib.request.urlopen(req1, timeout=timeout, context=ctx if base.startswith("https://") else None) as r1:
        meta = json.loads(r1.read().decode("utf-8", errors="replace"))
    with urllib.request.urlopen(req2, timeout=timeout, context=ctx if base.startswith("https://") else None) as r2:
        hb = json.loads(r2.read().decode("utf-8", errors="replace"))
    hb_list = hb.get("heartbeatList") or {}
    uptime_list = hb.get("uptimeList") or {}
    monitors = []
    for grp in meta.get("publicGroupList") or []:
        for m in grp.get("monitorList") or []:
            mid = str(m.get("id"))
            beats = hb_list.get(mid) or []
            last = beats[-1] if beats else {}
            up24 = uptime_list.get(f"{mid}_24")
            monitors.append({
                "id": mid,
                "name": m.get("name") or f"Monitor #{mid}",
                "group": grp.get("name") or "",
                "up": last.get("status") == 1 if last else None,
                "state": _KUMA_STATE.get(last.get("status"), "unknown") if last else "unknown",
                "pingMs": last.get("ping"),
                "uptime24Pct": round(float(up24) * 100.0, 2) if up24 is not None else None,
            })
    return {"ok": True, "enabled": True, "configured": True, "monitors": monitors}


_kuma_lock = threading.Lock()
_kuma_last: dict[str, Any] = {"key": None, "at": 0.0, "res": {}}


def kuma_for_status_page(saved: dict[str, Any]) -> dict[str, Any]:
    """The Uptime Kuma monitors for /status, asked at most every 30 seconds: anybody may open and reload that page."""
    cfg = get_status_page_config(saved)
    if not cfg["kumaEnabled"] or not cfg["kumaUrl"] or not cfg["kumaSlug"]:
        return {"ok": True, "monitors": []}
    key = (cfg["kumaUrl"], cfg["kumaSlug"])
    with _kuma_lock:
        if _kuma_last["key"] != key or time.monotonic() - _kuma_last["at"] > 30:
            try:
                res = fetch_uptime_kuma(saved, timeout=4)
            except Exception:  # the reason may name the address of the Kuma server
                res = {"ok": False, "monitors": []}
            _kuma_last.update(key=key, at=time.monotonic(), res=res)
        return _kuma_last["res"]


def _route_uptime_kuma(req: Any) -> None:
    try:
        req.send(200, fetch_uptime_kuma(req.settings()))
    except Exception as exc:
        req.send(200, {"enabled": True, **service_failed("Uptime Kuma", exc)})


# HTTP routes (modules/core/lannoc_router.py)
ROUTES = [
    ("GET",  "/api/v39/uptime-kuma",         _route_uptime_kuma,         None),
]
