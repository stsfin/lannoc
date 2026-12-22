"""Public status page configuration, Uptime Kuma fetch, and HTML renderer.
Extracted from modules/automation/lannoc_ops_features.py.
"""
from __future__ import annotations

import base64
import calendar
import concurrent.futures
import csv
import datetime
import hashlib
import hmac
import html
import http.client
import io
import ipaddress
import json
import pathlib
import platform
import re
import secrets
import socket
import ssl
import struct
import subprocess
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any
from lannoc_cloud_hybrid import _ssl_ctx
from lannoc_common import build_base_url

# ── 2. Built-in /status Page & Uptime Kuma Sync ──────────────────────────────

DEFAULT_TITLE = "Z9 Control Center System Status"
_KUMA_STATE = {0: "down", 1: "up", 2: "pending", 3: "maintenance"}


def get_status_page_config(saved: dict[str, Any]) -> dict[str, Any]:
    sp = (saved or {}).get("statusPage") or {}
    fm = str(sp.get("filterMode") or "all").strip().lower()
    if fm not in ("all", "online_only", "offline_only", "critical_only", "custom"):
        fm = "all"
    try:
        max_dev = max(1, min(500, int(sp.get("maxDevices", 100))))
    except Exception:
        max_dev = 100
    inc = [str(x).strip() for x in (sp.get("includeIds") or []) if str(x).strip()]
    exc = [str(x).strip() for x in (sp.get("excludeIds") or []) if str(x).strip()]
    return {
        "enabled": bool(sp.get("enabled", True)),
        "publicAccess": bool(sp.get("publicAccess", True)),
        "title": str(sp.get("title") or DEFAULT_TITLE),
        "kumaEnabled": bool(sp.get("kumaEnabled", False)),
        "kumaUrl": str(sp.get("kumaUrl") or ""),
        "kumaSlug": str(sp.get("kumaSlug") or ""),
        "filterMode": fm,
        "showOnline": bool(sp.get("showOnline", True)),
        "showOffline": bool(sp.get("showOffline", True)),
        "showIps": bool(sp.get("showIps", False)),
        "maxDevices": max_dev,
        "includeIds": inc,
        "excludeIds": exc,
    }


def save_status_page_config(saved: dict[str, Any], body: dict[str, Any]) -> dict[str, Any]:
    sp = dict((saved or {}).get("statusPage") or {})
    for bk in ("enabled", "publicAccess", "kumaEnabled", "showOnline", "showOffline", "showIps"):
        if bk in body:
            sp[bk] = bool(body[bk])
    for sk in ("title", "kumaUrl", "kumaSlug"):
        if sk in body and isinstance(body[sk], str):
            sp[sk] = body[sk].strip()
    if "filterMode" in body:
        fm = str(body.get("filterMode") or "all").strip().lower()
        if fm in ("all", "online_only", "offline_only", "critical_only", "custom"):
            sp["filterMode"] = fm
    if "maxDevices" in body:
        try:
            sp["maxDevices"] = max(1, min(500, int(body.get("maxDevices", 100))))
        except Exception:
            pass
    for lk in ("includeIds", "excludeIds"):
        if lk in body and isinstance(body[lk], list):
            sp[lk] = [str(x).strip() for x in body[lk] if str(x).strip()][:500]
    saved["statusPage"] = sp
    return get_status_page_config(saved)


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


# ── Routes (/api/v39: public status page settings, Uptime Kuma) ──

def _route_status_config_get(req: Any) -> None:
    cfg = get_status_page_config(req.settings())
    if not req.is_admin():  # guests may read this: not where the Kuma server is, nor which devices are hidden
        cfg = {k: v for k, v in cfg.items() if k not in ("kumaUrl", "kumaSlug", "includeIds", "excludeIds")}
    req.send(200, {"ok": True, "config": cfg})


def _route_status_config_post(req: Any) -> None:
    body = req.body(allow_empty=False)
    req.send(200, {"ok": True, "config": req.update_settings(lambda cur: save_status_page_config(cur, body))})


def _route_uptime_kuma(req: Any) -> None:
    try:
        req.send(200, fetch_uptime_kuma(req.settings()))
    except Exception as exc:
        req.send(200, {"ok": False, "enabled": True, "error": str(exc)})


ROUTES = [
    ("GET",  "/api/v39/status-page/config",  _route_status_config_get,   None),
    ("GET",  "/api/v39/uptime-kuma",         _route_uptime_kuma,         None),
    ("POST", "/api/v39/status-page/config",  _route_status_config_post,  None),
]
