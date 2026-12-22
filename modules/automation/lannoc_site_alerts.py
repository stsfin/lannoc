"""Remote site agents and alert routing with quiet hours & native presets.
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

# Z9 Control Center v3.8.0 — Remote Site Agent Receiver, Alert Routing + Quiet Hours
#   (Slack / Microsoft Teams / Ntfy / Gotify), IPAM Pro (Utilization, Next Free IP,
#   NetBox CSV Export/Import), Continuous Ping & Jitter Matrix, and Network Change Feed.
#   Zero external runtime dependencies (Python 3.12 stdlib only).
# ============================================================================


# ── 1. Remote Site Agent Receiver & Script Generator ─────────────────────────

_AGENTS_LOCK = threading.Lock()
_AGENTS_STATE: dict[str, dict[str, Any]] = {}


def generate_agent_script(server_url: str, site_name: str = "Branch-Office") -> str:
    srv = (server_url or "http://your-lannoc-host:8765").rstrip("/")
    site = site_name or "Branch-Office"
    srv_lit = json.dumps(srv)
    site_lit = json.dumps(site)
    srv_doc = srv.replace('"""', "").replace("\n", "").replace("\r", "")
    site_doc = site.replace('"""', "").replace("\n", "").replace("\r", "")
    return f'''#!/usr/bin/env python3
"""
Z9 Control Center Lightweight Remote Site Agent (Zero Dependencies — Python 3.8+)
Run on any remote Raspberry Pi, branch Linux box, or cloud VM behind NAT:
  LANNOC_URL="{srv_doc}" LANNOC_API_KEY="lm_..." LANNOC_SITE="{site_doc}" python3 lannoc-agent.py
"""
import json, os, platform, re, socket, ssl, subprocess, time, urllib.request

SERVER = os.environ.get("LANNOC_URL", {srv_lit}).rstrip("/")
API_KEY = os.environ.get("LANNOC_API_KEY", "")
SITE = os.environ.get("LANNOC_SITE", {site_lit})
INTERVAL = max(15, int(os.environ.get("LANNOC_INTERVAL", "60")))

def read_arp():
    hosts = []
    try:
        out = subprocess.check_output(["ip", "neigh"], text=True, timeout=5)
        for ln in out.splitlines():
            m = re.match(r"^(\\d+\\.\\d+\\.\\d+\\.\\d+)\\s+dev\\s+\\S+\\s+lladdr\\s+([0-9a-f:]+)\\s+(\\S+)", ln, re.I)
            if m and m.group(3).upper() not in ("FAILED", "INCOMPLETE"):
                hosts.append({{"ip": m.group(1), "mac": m.group(2).upper(), "online": True}})
    except Exception:
        pass
    return hosts

def host_metrics():
    load1 = os.getloadavg()[0] if hasattr(os, "getloadavg") else 0.0
    return {{"hostname": socket.gethostname(), "os": platform.platform()[:60], "load1": round(load1, 2)}}

def push_once():
    payload = json.dumps({{
        "site": SITE,
        "agent": host_metrics(),
        "hosts": read_arp(),
        "ts": time.time(),
    }}).encode("utf-8")
    req = urllib.request.Request(
        f"{{SERVER}}/api/v38/agent/report",
        data=payload,
        headers={{"Content-Type": "application/json", "X-Api-Key": API_KEY}},
        method="POST",
    )
    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE
    with urllib.request.urlopen(req, timeout=15, context=ctx if SERVER.startswith("https://") else None) as r:
        print(f"[lannoc-agent] pushed site={{SITE}} -> HTTP {{r.status}}")

if __name__ == "__main__":
    if not API_KEY:
        print("Set LANNOC_API_KEY (create a Static API Key in Z9 Control Center Settings -> Security)")
    while True:
        try:
            push_once()
        except Exception as exc:
            print("[lannoc-agent] error:", exc)
        time.sleep(INTERVAL)
'''


def ingest_agent_report(body: dict[str, Any], topology: dict[str, Any], ip_addr: str = "") -> dict[str, Any]:
    site = str(body.get("site") or "").strip()[:48]
    id_site = site or "Remote Site"  # ids and keys stay as they were for existing maps
    agent = body.get("agent") if isinstance(body.get("agent"), dict) else {}
    hosts = body.get("hosts") if isinstance(body.get("hosts"), list) else []
    now_iso = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    key = f"{id_site}:{agent.get('hostname') or ip_addr}"
    with _AGENTS_LOCK:
        _AGENTS_STATE[key] = {
            "site": site,
            "hostname": str(agent.get("hostname") or "agent"),
            "os": str(agent.get("os") or ""),
            "load1": agent.get("load1"),
            "sourceIp": ip_addr,
            "hostCount": len(hosts),
            "lastSeen": now_iso,
            "lastTs": time.time(),
        }
    nodes = topology.setdefault("nodes", [])
    by_mac: dict[str, dict[str, Any]] = {}
    by_ip: dict[str, dict[str, Any]] = {}
    for n in nodes:  # every address of a device, or a known one would be added a second time
        for m in re.split(r"[/,;\s]+", " ".join(str(x) for x in (n.get("mac") or "", *(n.get("macs") or [])))):
            if m:
                by_mac.setdefault(m.upper().replace("-", ":"), n)
        for ip in (n.get("ip"), *(n.get("ips") or [])):
            if ip:
                by_ip.setdefault(str(ip).strip(), n)
    added = 0
    updated = 0
    for h in hosts[:120]:
        if not isinstance(h, dict):
            continue
        hip = str(h.get("ip") or "").strip()
        hmac_s = str(h.get("mac") or "").strip().upper().replace("-", ":")
        if not hip:
            continue
        existing = (by_mac.get(hmac_s) if hmac_s else None) or by_ip.get(hip)
        if existing:
            existing["online"] = bool(h.get("online", True))
            updated += 1
        else:
            nid = f"agent-{id_site.lower().replace(' ', '-')}-{hip.replace('.', '-')}"
            nodes.append({
                "id": nid,
                "label": str(h.get("hostname") or hip),
                "name": str(h.get("hostname") or hip),
                "ip": hip,
                "ips": [hip],
                "mac": hmac_s,
                "room": site,
                "category": "compute",
                "online": bool(h.get("online", True)),
                "notes": f"Discovered by remote site agent ({id_site})",
                "x": 160 + (len(nodes) % 8) * 140,
                "y": 140 + (len(nodes) // 8) * 90,
            })
            added += 1
    return {"ok": True, "site": site, "added": added, "updated": updated, "reported": len(hosts)}


def list_remote_agents() -> list[dict[str, Any]]:
    now = time.time()
    with _AGENTS_LOCK:
        out = []
        for a in _AGENTS_STATE.values():
            item = dict(a)
            item["online"] = (now - float(a.get("lastTs") or 0)) < 300
            out.append(item)
        return sorted(out, key=lambda x: x.get("lastSeen") or "", reverse=True)


# ── 2. Alert Routing, Quiet Hours & Native Presets (Slack/Teams/Ntfy/Gotify) ─

DEFAULT_ROUTING: dict[str, Any] = {
    "enabled": False,
    "preset": "slack",          # slack | teams | ntfy | gotify | discord | generic
    "url": "",
    "token": "",                # optional Bearer / Gotify X-Gotify-Key / Ntfy token
    "quietEnabled": False,
    "quietStart": "22:00",
    "quietEnd": "07:00",
    "bypassCritical": True,
    "events": {
        "outage": True,
        "unknownMac": True,
        "sslExpiry": True,
        "drift": True,
    },
}


def get_alert_routing_config(saved: dict[str, Any], mask_secret: bool = True) -> dict[str, Any]:
    raw = (saved or {}).get("alertRouting") if isinstance((saved or {}).get("alertRouting"), dict) else {}
    cfg = dict(DEFAULT_ROUTING)
    cfg.update(raw)
    ev = dict(DEFAULT_ROUTING["events"])
    if isinstance(raw.get("events"), dict):
        ev.update(raw["events"])
    cfg["events"] = ev
    cfg["hasToken"] = bool(cfg.get("token"))
    if mask_secret:
        cfg["token"] = ""
    return cfg


def save_alert_routing_config(saved: dict[str, Any], body: dict[str, Any]) -> dict[str, Any]:
    cur = get_alert_routing_config(saved, mask_secret=False)
    for k in ("preset", "url", "quietStart", "quietEnd"):
        if k in body and isinstance(body[k], str):
            cur[k] = body[k].strip()
    if cur["preset"] not in ("slack", "teams", "ntfy", "gotify", "discord", "generic"):
        cur["preset"] = "slack"
    for bk in ("enabled", "quietEnabled", "bypassCritical"):
        if bk in body:
            cur[bk] = bool(body[bk])
    if isinstance(body.get("events"), dict):
        for ek in ("outage", "unknownMac", "sslExpiry", "drift"):
            if ek in body["events"]:
                cur["events"][ek] = bool(body["events"][ek])
    tok = str(body.get("token") or "").strip()
    if tok:
        cur["token"] = tok
    saved["alertRouting"] = cur
    return get_alert_routing_config(saved, mask_secret=True)


def is_in_quiet_hours(cfg: dict[str, Any], now_dt: datetime.datetime | None = None) -> bool:
    if not cfg.get("quietEnabled"):
        return False
    now = now_dt or datetime.datetime.now()
    try:
        sh, sm = [int(x) for x in str(cfg.get("quietStart") or "22:00").split(":")]
        eh, em = [int(x) for x in str(cfg.get("quietEnd") or "07:00").split(":")]
    except Exception:
        return False
    cur_m = now.hour * 60 + now.minute
    s_m = sh * 60 + sm
    e_m = eh * 60 + em
    if s_m <= e_m:
        return s_m <= cur_m < e_m
    return cur_m >= s_m or cur_m < e_m


def send_routed_alert(saved: dict[str, Any], title: str, message: str, *, severity: str = "info", override: dict[str, Any] | None = None) -> dict[str, Any]:
    cfg = get_alert_routing_config(saved, mask_secret=False)
    if override:
        for k in ("preset", "url", "quietEnabled", "quietStart", "quietEnd", "bypassCritical"):
            if k in override and override[k] is not None:
                cfg[k] = override[k]
        if override.get("token"):
            cfg["token"] = str(override["token"]).strip()
    if not override and is_in_quiet_hours(cfg):
        if severity != "critical" or not cfg.get("bypassCritical", True):
            return {"ok": True, "suppressed": True, "reason": "quiet_hours"}

    url = str(cfg.get("url") or "").strip()
    if not url:
        raise ValueError("Webhook / Server URL is required")
    preset = cfg.get("preset") or "slack"
    tok = str(cfg.get("token") or "").strip()
    hdrs: dict[str, str] = {"User-Agent": "LAN-NOC-Alerts/3.8"}

    if preset == "slack":
        data = json.dumps({"text": f"*{title}*\n{message}"}).encode("utf-8")
        hdrs["Content-Type"] = "application/json"
    elif preset == "teams":
        data = json.dumps({
            "@type": "MessageCard",
            "@context": "https://schema.org/extensions",
            "summary": title,
            "themeColor": "EF4444" if severity == "critical" else "38BDF8",
            "title": title,
            "text": message,
        }).encode("utf-8")
        hdrs["Content-Type"] = "application/json"
    elif preset == "ntfy":
        data = message.encode("utf-8")
        hdrs["Title"] = title
        hdrs["Priority"] = "high" if severity == "critical" else "default"
        if tok:
            hdrs["Authorization"] = f"Bearer {tok}"
    elif preset == "gotify":
        data = json.dumps({"title": title, "message": message, "priority": 8 if severity == "critical" else 5}).encode("utf-8")
        hdrs["Content-Type"] = "application/json"
        if tok:
            hdrs["X-Gotify-Key"] = tok
    elif preset == "discord":
        data = json.dumps({"content": f"**{title}**\n{message}"}).encode("utf-8")
        hdrs["Content-Type"] = "application/json"
    else:
        data = json.dumps({"title": title, "message": message, "severity": severity}).encode("utf-8")
        hdrs["Content-Type"] = "application/json"
        if tok:
            hdrs["Authorization"] = f"Bearer {tok}"

    req = urllib.request.Request(url, data=data, headers=hdrs, method="POST")
    ctx = ssl.create_default_context() if url.startswith("https://") else None
    with urllib.request.urlopen(req, timeout=10, context=ctx) as resp:
        return {"ok": True, "preset": preset, "status": resp.status}


# ── Feature router handlers (/api/v38/agent/* & /api/v38/alerts/*) ───────────

def _route_agent_download(req: Any) -> None:
    proto = str(req.headers.get("X-Forwarded-Proto") or "http").split(",")[0].strip()
    host_hdr = str(req.headers.get("Host") or "localhost:8765").strip()
    site_q = req.query("site", "Branch-Office").strip()
    script_bytes = generate_agent_script(f"{proto}://{host_hdr}", site_q).encode("utf-8")
    req.send_bytes(200, "text/x-python; charset=utf-8", script_bytes,
                   {"Content-Disposition": 'attachment; filename="lannoc-agent.py"'})


def _route_agents_list(req: Any) -> None:
    req.send(200, {"ok": True, "agents": list_remote_agents()})


def _route_alert_routing_get(req: Any) -> None:
    req.send(200, {"ok": True, "config": get_alert_routing_config(req.settings())})


def _route_alert_routing_post(req: Any) -> None:
    try:
        body = req.body(allow_empty=False)
        pub = req.update_settings(lambda cur: save_alert_routing_config(cur, body))
        req.send(200, {"ok": True, "config": pub})
    except Exception as exc:
        req.send(400, {"ok": False, "error": str(exc)})


def _route_alert_test_channel(req: Any) -> None:
    try:
        body = req.body(allow_empty=True)
        res = send_routed_alert(
            req.settings(),
            "Z9 Control Center Test Alert",
            "Test notification from Z9 Control Center v3.8 Alert Routing.",
            severity="info",
            override=body if isinstance(body, dict) and body else None,
        )
        req.send(200, res)
    except Exception as exc:
        req.send(400, {"ok": False, "error": str(exc)})


def _route_agent_report(req: Any) -> None:
    """The hosts a remote site agent has found (API key, the Admin PIN session, or a user who may change the map)."""
    caller = req.service("caller")(req.headers)
    if not caller["admin"] and not caller["user"]:
        req.send(401, {"ok": False, "error": "Valid X-Api-Key or session required"})
        return
    if not caller["admin"] and "map:write" not in caller["permissions"]:
        req.send(403, {"ok": False, "error": "Missing permission: map:write"})
        return
    body = req.http._read_json_body(allow_empty=False) or {}
    peer = req.http.client_address
    with req.service("scan_lock"):
        topo = req.topology()
        res = ingest_agent_report(body, topo, ip_addr=peer[0] if peer else "")
        if res.get("added") or res.get("updated"):
            req.service("save_topology")(topo)
    req.send(200, res)


ROUTES = [
    ("GET",  "/api/v38/agent/download",      _route_agent_download,     None),
    ("GET",  "/api/v38/agents",              _route_agents_list,        None),
    ("GET",  "/api/v38/alerts/routing",      _route_alert_routing_get,  None),
    ("POST", "/api/v38/alerts/routing",      _route_alert_routing_post, None),
    ("POST", "/api/v38/alerts/test-channel", _route_alert_test_channel, None),
    ("POST", "/api/v38/agent/report", _route_agent_report, None),
]


