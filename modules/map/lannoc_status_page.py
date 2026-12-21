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

# ── 2. Built-in /status Page & Uptime Kuma Sync ──────────────────────────────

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
        "title": str(sp.get("title") or "Z9 Control Center System Status"),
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


def fetch_uptime_kuma(saved: dict[str, Any]) -> dict[str, Any]:
    cfg = get_status_page_config(saved)
    if not cfg.get("kumaEnabled"):
        return {"ok": True, "enabled": False, "monitors": []}
    base = str(cfg.get("kumaUrl") or "").rstrip("/")
    slug = str(cfg.get("kumaSlug") or "").strip("/")
    if not base or not slug:
        return {"ok": True, "enabled": True, "configured": False, "monitors": []}
    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE
    req1 = urllib.request.Request(f"{base}/api/status-page/{urllib.parse.quote(slug)}", headers={"Accept": "application/json"})
    req2 = urllib.request.Request(f"{base}/api/status-page/heartbeat/{urllib.parse.quote(slug)}", headers={"Accept": "application/json"})
    with urllib.request.urlopen(req1, timeout=10, context=ctx if base.startswith("https://") else None) as r1:
        meta = json.loads(r1.read().decode("utf-8", errors="replace"))
    with urllib.request.urlopen(req2, timeout=10, context=ctx if base.startswith("https://") else None) as r2:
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
                "up": int(last.get("status", 0)) == 1 if last else None,
                "pingMs": last.get("ping"),
                "uptime24Pct": round(float(up24) * 100.0, 2) if up24 is not None else None,
            })
    return {"ok": True, "enabled": True, "configured": True, "monitors": monitors}


def build_status_page_data(saved: dict[str, Any], topology: dict[str, Any], data_dir: pathlib.Path) -> dict[str, Any]:
    cfg = get_status_page_config(saved)
    nodes = (topology or {}).get("nodes") or []
    critical = [n for n in nodes if n.get("critical") or n.get("category") in ("router", "modem", "switch", "server")]
    if not critical:
        critical = nodes[:20]
    items = []
    down_cnt = 0
    for n in critical[:30]:
        up = bool(n.get("online"))
        if not up:
            down_cnt += 1
        items.append({
            "name": str(n.get("label") or n.get("name") or n.get("id") or "?"),
            "category": str(n.get("category") or "device"),
            "room": str(n.get("room") or ""),
            "online": up,
            "pingMs": n.get("pingMs"),
        })
    kuma_monitors = []
    if cfg.get("kumaEnabled"):
        try:
            kuma_monitors = fetch_uptime_kuma(saved).get("monitors") or []
        except Exception:
            pass
    incidents = []
    inc_path = data_dir / "incidents.json"
    if inc_path.is_file():
        try:
            raw_inc = json.loads(inc_path.read_text(encoding="utf-8"))
            if isinstance(raw_inc, list):
                incidents = raw_inc[:5]
        except Exception:
            pass
    return {
        "ok": True,
        "title": cfg["title"],
        "overall": "degraded" if down_cnt > 0 else "operational",
        "onlineCount": len(items) - down_cnt,
        "totalCount": len(items),
        "services": items,
        "kumaMonitors": kuma_monitors,
        "incidents": incidents,
        "updatedAt": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
    }


def render_status_page_html(data: dict[str, Any]) -> str:
    title = html.escape(str(data.get("title") or "Z9 Control Center System Status"))
    ok = data.get("overall") == "operational"
    banner_bg = "rgba(34,197,94,0.14)" if ok else "rgba(239,68,68,0.14)"
    banner_col = "#4ade80" if ok else "#f87171"
    banner_txt = "All Systems Operational" if ok else f"Partial Outage ({data.get('totalCount', 0) - data.get('onlineCount', 0)} down)"
    rows = []
    for s in data.get("services") or []:
        st_col = "#22c55e" if s["online"] else "#ef4444"
        st_txt = "Operational" if s["online"] else "Offline"
        ms_txt = f"{s['pingMs']} ms" if s.get("pingMs") is not None else ""
        rows.append(
            f'<div class="row"><div><b>{html.escape(s["name"])}</b> <span class="muted">{html.escape(s["room"])}</span></div>'
            f'<div class="right"><span class="muted">{html.escape(ms_txt)}</span><span class="pill" style="color:{st_col};border-color:{st_col}">● {st_txt}</span></div></div>'
        )
    for km in data.get("kumaMonitors") or []:
        st_col = "#22c55e" if km.get("up") else "#ef4444"
        up_s = f"{km['uptime24Pct']}%" if km.get("uptime24Pct") is not None else ""
        rows.append(
            f'<div class="row"><div><b>{html.escape(str(km.get("name")))}</b> <span class="muted">Uptime Kuma</span></div>'
            f'<div class="right"><span class="muted">{html.escape(up_s)}</span><span class="pill" style="color:{st_col};border-color:{st_col}">● {"Up" if km.get("up") else "Down"}</span></div></div>'
        )
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="refresh" content="30">
<title>{title}</title>
<style>
  body{{margin:0;background:#0f1115;color:#e5e7eb;font-family:system-ui,-apple-system,Segoe UI,Roboto,sans-serif}}
  .wrap{{max-width:780px;margin:32px auto;padding:0 16px}}
  .banner{{padding:16px 20px;border-radius:12px;background:{banner_bg};border:1px solid {banner_col};color:{banner_col};font-weight:700;font-size:17px;display:flex;justify-content:space-between;align-items:center}}
  .card{{margin-top:16px;background:#161922;border:1px solid #262b38;border-radius:12px;overflow:hidden}}
  .row{{display:flex;justify-content:space-between;align-items:center;padding:11px 16px;border-bottom:1px solid #262b38;font-size:13.5px}}
  .row:last-child{{border-bottom:none}}
  .right{{display:flex;align-items:center;gap:10px}}
  .muted{{color:#94a3b8;font-size:12px}}
  .pill{{font-size:11.5px;padding:2px 9px;border-radius:999px;border:1px solid;font-weight:600}}
  .foot{{margin-top:14px;text-align:center;color:#64748b;font-size:12px}}
</style></head><body><div class="wrap">
  <h1 style="margin:0 0 14px;font-size:22px">🗺️ {title}</h1>
  <div class="banner"><span>{banner_txt}</span><span style="font-size:13px">{data.get('onlineCount',0)} / {data.get('totalCount',0)} online</span></div>
  <div class="card">{''.join(rows) or '<div class="row"><span class="muted">No monitored services yet.</span></div>'}</div>
  <div class="foot">Powered by Z9 Control Center · Updated {html.escape(str(data.get('updatedAt') or ''))} · Auto-refreshes every 30s</div>
</div></body></html>"""


# ── Routes (/api/v39: public status page settings, Uptime Kuma) ──

def _route_status_config_get(req: Any) -> None:
    req.send(200, {"ok": True, "config": get_status_page_config(req.settings())})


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
