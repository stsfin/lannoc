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
from lannoc_alerts import mask_webhook_url
from lannoc_cloud_hybrid import _ssl_ctx
from lannoc_common import node_ips, to_float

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
    # Both values come from the request, so they stand only in these two string literals, never in the text or the code.
    return f'''#!/usr/bin/env python3
"""
Z9 Control Center Lightweight Remote Site Agent (Zero Dependencies — Python 3.8+)
Run on any remote Raspberry Pi, branch Linux box, or cloud VM behind NAT:
  LANNOC_API_KEY="lm_..." python3 lannoc-agent.py
The server address and the site name below can be changed with LANNOC_URL and LANNOC_SITE. The server's certificate is
checked. For a self-signed one, give its file in LANNOC_CA, or turn the check off with LANNOC_INSECURE=1: then anyone
between this machine and the server can read the API key.
"""
import json, os, platform, re, socket, ssl, subprocess, time, urllib.request

SERVER = os.environ.get("LANNOC_URL", {srv_lit}).rstrip("/")
API_KEY = os.environ.get("LANNOC_API_KEY", "")
SITE = os.environ.get("LANNOC_SITE", {site_lit})
INTERVAL = max(15, int(os.environ.get("LANNOC_INTERVAL", "60")))
CA_FILE = os.environ.get("LANNOC_CA", "")
INSECURE = os.environ.get("LANNOC_INSECURE", "") == "1"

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

def own_host():
    """This machine itself: it is never in its own neighbour table."""
    try:
        out = subprocess.check_output(["ip", "route", "get", "192.0.2.1"], text=True, timeout=5)
        m = re.search(r"\\bdev\\s+(\\S+).*?\\bsrc\\s+(\\d+\\.\\d+\\.\\d+\\.\\d+)", out, re.S)
        with open("/sys/class/net/" + m.group(1) + "/address", encoding="ascii") as f:
            mac = f.read().strip().upper()
        return [{{"ip": m.group(2), "mac": mac, "hostname": socket.gethostname(), "online": True}}] if mac else []
    except Exception:
        return []

def host_metrics():
    load1 = os.getloadavg()[0] if hasattr(os, "getloadavg") else 0.0
    return {{"hostname": socket.gethostname(), "os": platform.platform()[:60], "load1": round(load1, 2)}}

def push_once():
    payload = json.dumps({{
        "site": SITE,
        "agent": host_metrics(),
        "hosts": own_host() + read_arp(),
        "ts": time.time(),
    }}).encode("utf-8")
    req = urllib.request.Request(
        f"{{SERVER}}/api/v38/agent/report",
        data=payload,
        headers={{"Content-Type": "application/json", "X-Api-Key": API_KEY}},
        method="POST",
    )
    ctx = ssl.create_default_context(cafile=CA_FILE or None)
    if INSECURE:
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


MAX_AGENT_HOSTS = 1024
AGENT_ONLINE_SEC = 300


def seen_by_agent(node: dict[str, Any]) -> bool:
    """Whether a remote site agent reported this device in the last minutes: this server cannot reach it itself, so its
    own scan must not mark it offline."""
    try:  # agentEvery: how often a network probe reports, when that is less often than usual
        return time.time() - float(node.get("agentSeen") or 0) < max(AGENT_ONLINE_SEC, 3 * float(node.get("agentEvery") or 0))
    except (TypeError, ValueError):
        return False


def _macs(value: Any) -> list[str]:
    return [m.upper().replace("-", ":") for m in re.split(r"[/,;\s]+", str(value or "")) if m]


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
            "hostname": str(agent.get("hostname") or "agent")[:64],
            "os": str(agent.get("os") or "")[:64],
            "load1": to_float(agent.get("load1")),
            "sourceIp": ip_addr,
            "hostCount": len(hosts),
            "lastSeen": now_iso,
            "lastTs": time.time(),
        }
    nodes = topology.setdefault("nodes", [])
    prefix = f"agent-{id_site.lower().replace(' ', '-')}-"
    by_id = {str(n.get("id")): n for n in nodes if isinstance(n, dict)}
    by_mac: dict[str, dict[str, Any]] = {}
    by_ip: dict[str, tuple[dict[str, Any], bool]] = {}
    for n in by_id.values():  # every address of a device, or a known one would be added a second time
        macs = _macs(" ".join(str(x) for x in (n.get("mac") or "", *(n.get("macs") or []))))
        for m in macs:
            by_mac.setdefault(m, n)
        for ip in node_ips(n):
            by_ip.setdefault(ip, (n, bool(macs)))
    added = 0
    updated = 0
    changed: list[dict[str, Any]] = []  # devices that went online or offline
    now = time.time()
    reported: set[str] = set()
    for h in hosts[:MAX_AGENT_HOSTS]:
        if not isinstance(h, dict):
            continue
        try:
            hip = str(ipaddress.ip_address(str(h.get("ip") or "").strip()))
        except ValueError:  # what is no address ends up in no id and no map
            continue
        hmac_s = str(h.get("mac") or "").strip().upper().replace("-", ":")
        name = str(h.get("hostname") or "").strip()[:64] or hip
        nid = f"{prefix}{hip.replace('.', '-')}"
        same_ip, has_mac = by_ip.get(hip) or (None, False)
        if hmac_s and has_mac:  # two sites may use the same private address: another MAC is another device
            same_ip = None
        existing = (by_mac.get(hmac_s) if hmac_s else None) or by_id.get(nid) or same_ip
        up = bool(h.get("online", True))
        if existing:
            reported.add(str(existing.get("id")))
            if isinstance(existing.get("online"), bool) and existing["online"] != up:
                changed.append(existing)
            existing["online"] = up
            existing["agentSeen"] = now if up else 0
            updated += 1
        else:
            reported.add(nid)
            nodes.append({
                "id": nid,
                "label": name,
                "name": name,
                "ip": hip,
                "ips": [hip],
                "mac": hmac_s,
                "room": site,
                "category": "compute",
                "online": up,
                "agentSeen": now if up else 0,
                "notes": f"Discovered by remote site agent ({id_site})",
                "x": 160 + (len(nodes) % 8) * 140,
                "y": 140 + (len(nodes) // 8) * 90,
            })
            by_id[nid] = nodes[-1]
            added += 1
    gone = 0
    for n in nodes:  # devices this site reported before and no longer does
        if isinstance(n, dict) and str(n.get("id") or "") == f"{prefix}{str(n.get('ip') or '').replace('.', '-')}" and str(n["id"]) not in reported and n.get("online"):
            n["online"] = False
            n["agentSeen"] = 0
            changed.append(n)
            gone += 1
    return {"ok": True, "site": site, "added": added, "offline": gone, "updated": updated, "reported": len(hosts), "changed": changed}


def list_remote_agents() -> list[dict[str, Any]]:
    now = time.time()
    with _AGENTS_LOCK:
        out = []
        for a in _AGENTS_STATE.values():
            item = dict(a)
            item["online"] = (now - float(a.get("lastTs") or 0)) < AGENT_ONLINE_SEC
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
    if mask_secret:  # a webhook address is a password: whoever knows it can post there
        cfg["token"] = ""
        cfg["url"] = mask_webhook_url(str(cfg.get("url") or ""))
    return cfg


def _kept_webhook(new: Any, old: str) -> str:
    """The address to use: the masked form that the page was given stands for the saved one."""
    n = str(new or "").strip()
    return old if old and n == mask_webhook_url(old) else n


def save_alert_routing_config(saved: dict[str, Any], body: dict[str, Any]) -> dict[str, Any]:
    cur = get_alert_routing_config(saved, mask_secret=False)
    for k in ("preset", "quietStart", "quietEnd"):
        if k in body and isinstance(body[k], str):
            cur[k] = body[k].strip()
    if isinstance(body.get("url"), str):
        cur["url"] = _kept_webhook(body["url"], str(cur.get("url") or ""))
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
        for k in ("preset", "quietEnabled", "quietStart", "quietEnd", "bypassCritical"):
            if k in override and override[k] is not None:
                cfg[k] = override[k]
        if override.get("url") is not None:
            cfg["url"] = _kept_webhook(override["url"], str(cfg.get("url") or ""))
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
    title = " ".join(str(title or "").split())
    hdrs: dict[str, str] = {"User-Agent": "Z9-Control-Center"}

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
        # A header holds plain ASCII only; ntfy reads the RFC 2047 form of anything else.
        hdrs["Title"] = title if title.isascii() else "=?UTF-8?B?" + base64.b64encode(title.encode("utf-8")).decode("ascii") + "?="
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
            "Test notification from Z9 Control Center.",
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
    body = req.body(allow_empty=False)
    peer = req.http.client_address
    with req.service("scan_lock"):
        topo = req.topology()
        res = ingest_agent_report(body, topo, ip_addr=peer[0] if peer else "")
        changed = res.pop("changed")
        if res.get("added") or changed:  # a browser keeps its own copy of the map until the version goes up
            meta = topo.setdefault("meta", {})
            meta["version"] = int(meta.get("version") or 1) + 1
        if res.get("added") or res.get("updated") or changed:
            req.service("save_topology")(topo)
    for node in changed:
        req.service("device_status_changed")(node, datetime.datetime.now().astimezone().isoformat(timespec="seconds"))
    req.send(200, res)


ROUTES = [
    ("GET",  "/api/v38/agent/download",      _route_agent_download,     None),
    ("GET",  "/api/v38/agents",              _route_agents_list,        None),
    ("GET",  "/api/v38/alerts/routing",      _route_alert_routing_get,  None),
    ("POST", "/api/v38/alerts/routing",      _route_alert_routing_post, None),
    ("POST", "/api/v38/alerts/test-channel", _route_alert_test_channel, None),
    ("POST", "/api/v38/agent/report", _route_agent_report, None),
]


