"""VPN mesh peers (Tailscale/Headscale/ZeroTier), digest summary, and Docker/Proxmox quick actions.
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
from lannoc_sso_totp import _http_json

# ── 2. Tailscale / Headscale / NetBird Live VPN Mesh ────────────────────────

def get_vpn_mesh_public_config(saved: dict[str, Any]) -> dict[str, Any]:
    v = (saved or {}).get("vpnMesh") or {}
    return {
        "enabled": bool(v.get("enabled", False)),
        "provider": str(v.get("provider") or "tailscale"),  # tailscale | headscale | netbird
        "baseUrl": str(v.get("baseUrl") or ""),
        "tailnet": str(v.get("tailnet") or "-"),
        "hasToken": bool(v.get("apiToken")),
    }


def save_vpn_mesh_config(saved: dict[str, Any], body: dict[str, Any]) -> dict[str, Any]:
    v = dict((saved or {}).get("vpnMesh") or {})
    if "enabled" in body:
        v["enabled"] = bool(body.get("enabled"))
    if "provider" in body:
        p = str(body.get("provider") or "tailscale").strip().lower()
        v["provider"] = p if p in ("tailscale", "headscale", "netbird") else "tailscale"
    if "baseUrl" in body:
        v["baseUrl"] = str(body.get("baseUrl") or "").strip().rstrip("/")
    if "tailnet" in body:
        v["tailnet"] = str(body.get("tailnet") or "-").strip() or "-"
    if body.get("apiToken"):
        v["apiToken"] = str(body.get("apiToken")).strip()
    saved["vpnMesh"] = v
    return get_vpn_mesh_public_config(saved)


# The VPN overlay card (Services, /api/v25/vpn) and the VPN Mesh card (/api/v35/vpn-mesh) share one Tailscale API
# key, kept here in settings["vpnMesh"]. The overlay card used to keep its own copy in settings["vpnOverlay"].

def _mesh_is_other_provider(v: dict[str, Any]) -> bool:
    return bool(str(v.get("apiToken") or "").strip()) and str(v.get("provider") or "tailscale").lower() != "tailscale"


def migrate_vpn_overlay_key(saved: dict[str, Any]) -> bool:
    """Move the overlay card's old Tailscale key into vpnMesh, once. Returns True when settings changed.
    If VPN Mesh is set up for Headscale or NetBird there is no Tailscale slot, so the old key stays put."""
    old = (saved or {}).get("vpnOverlay")
    if not isinstance(old, dict) or not str(old.get("tailscaleApiKey") or "").strip():
        return False
    v = dict((saved or {}).get("vpnMesh") or {})
    if _mesh_is_other_provider(v):
        return False
    if not str(v.get("apiToken") or "").strip():
        v.setdefault("enabled", True)
        v["provider"] = "tailscale"
        v["apiToken"] = str(old["tailscaleApiKey"]).strip()
        if str(old.get("tailscaleTailnet") or "").strip():
            v["tailnet"] = str(old["tailscaleTailnet"]).strip()
    saved["vpnMesh"] = v
    rest = {k: x for k, x in old.items() if k not in ("tailscaleApiKey", "tailscaleTailnet")}
    if rest:
        saved["vpnOverlay"] = rest
    else:
        saved.pop("vpnOverlay", None)
    return True


def vpn_overlay_tailscale_config(saved: dict[str, Any]) -> dict[str, Any]:
    """The Tailscale key and tailnet the overlay card uses: the shared vpnMesh one when VPN Mesh is on Tailscale."""
    v = (saved or {}).get("vpnMesh") or {}
    if str(v.get("apiToken") or "").strip() and not _mesh_is_other_provider(v):
        tn = str(v.get("tailnet") or "-").strip()
        return {"tailscaleApiKey": str(v["apiToken"]).strip(), "tailscaleTailnet": "" if tn == "-" else tn}
    old = (saved or {}).get("vpnOverlay")
    return dict(old) if isinstance(old, dict) else {}


def save_vpn_overlay_config(saved: dict[str, Any], body: dict[str, Any]) -> None:
    """The overlay card's Save: into vpnMesh, unless VPN Mesh is set up for another provider (then the old place)."""
    tailnet = str(body.get("tailscaleTailnet") or "").strip()
    key = str(body.get("tailscaleApiKey") or "").strip()
    v = (saved or {}).get("vpnMesh") or {}
    if _mesh_is_other_provider(v):
        cur = dict(saved.get("vpnOverlay") or {}) if isinstance(saved.get("vpnOverlay"), dict) else {}
        cur["tailscaleTailnet"] = tailnet or cur.get("tailscaleTailnet") or ""
        if key:
            cur["tailscaleApiKey"] = key
        saved["vpnOverlay"] = cur
        return
    upd: dict[str, Any] = {"provider": "tailscale"}
    if tailnet:
        upd["tailnet"] = tailnet
    if key:
        upd["apiToken"] = key
        if "enabled" not in v:
            upd["enabled"] = True
    save_vpn_mesh_config(saved, upd)


def fetch_vpn_mesh_peers(saved: dict[str, Any]) -> dict[str, Any]:
    v = (saved or {}).get("vpnMesh") or {}
    if not v.get("enabled"):
        return {"enabled": False, "configured": False}
    tok = str(v.get("apiToken") or "").strip()
    prov = str(v.get("provider") or "tailscale").lower()
    if not tok:
        return {"enabled": True, "configured": False, "error": "VPN Mesh API token is required"}

    peers: list[dict[str, Any]] = []
    if prov == "tailscale":
        tn = urllib.parse.quote(str(v.get("tailnet") or "-"))
        data = _http_json(
            f"https://api.tailscale.com/api/v2/tailnet/{tn}/devices",
            headers={"Authorization": f"Bearer {tok}", "Accept": "application/json"},
        )
        for d in (data.get("devices") or []):
            ips = d.get("addresses") or []
            last_seen = str(d.get("lastSeen") or "")
            peers.append({
                "id": str(d.get("id") or ""),
                "name": str(d.get("hostname") or d.get("name") or ""),
                "ip": str(ips[0]) if ips else "",
                "os": str(d.get("os") or ""),
                "online": bool(d.get("connectedToControl", False)),
                "exitNode": bool(d.get("isExitNode") or d.get("advertisedRoutes")),
                "expires": str(d.get("expires") or "")[:10],
                "lastSeen": last_seen[:19],
            })
    elif prov == "headscale":
        base = str(v.get("baseUrl") or "").rstrip("/")
        if not base:
            raise ValueError("Headscale Base URL is required")
        data = _http_json(
            f"{base}/api/v1/node",
            headers={"Authorization": f"Bearer {tok}", "Accept": "application/json"},
            verify_ssl=False,
        )
        for d in (data.get("nodes") or data.get("machines") or []):
            ips = d.get("ipAddresses") or []
            peers.append({
                "id": str(d.get("id") or ""),
                "name": str(d.get("givenName") or d.get("name") or ""),
                "ip": str(ips[0]) if ips else "",
                "os": "",
                "online": bool(d.get("online", False)),
                "exitNode": False,
                "expires": str(d.get("expiry") or "")[:10],
                "lastSeen": str(d.get("lastSeen") or "")[:19],
            })
    elif prov == "netbird":
        base = (str(v.get("baseUrl") or "").rstrip("/")) or "https://api.netbird.io"
        req = urllib.request.Request(
            f"{base}/api/peers",
            headers={"Authorization": f"Token {tok}", "Accept": "application/json"},
        )
        with urllib.request.urlopen(req, timeout=10.0, context=_ssl_ctx(False)) as resp:
            arr = json.loads(resp.read().decode("utf-8", errors="replace"))
        if isinstance(arr, list):
            for d in arr:
                peers.append({
                    "id": str(d.get("id") or ""),
                    "name": str(d.get("name") or d.get("hostname") or ""),
                    "ip": str(d.get("ip") or ""),
                    "os": str(d.get("os") or ""),
                    "online": bool(d.get("connected", False)),
                    "exitNode": False,
                    "expires": "",
                    "lastSeen": str(d.get("last_seen") or "")[:19],
                })

    return {
        "ok": True,
        "enabled": True,
        "configured": True,
        "provider": prov,
        "peers": peers[:80],
        "onlineCount": sum(1 for p in peers if p["online"]),
        "total": len(peers),
        "fetchedAt": int(time.time()),
    }


# ── 3. Digest Preview (Speedtest + Fiber ONT Optical + Audit Log) ───────────

def build_v35_digest_summary(saved: dict[str, Any], topo: dict[str, Any]) -> dict[str, Any]:
    meta = (topo or {}).get("meta") or {}
    speed_hist = meta.get("speedtestHistory") or []
    latest_speed = speed_hist[-1] if isinstance(speed_hist, list) and speed_hist else None

    fiber_summary = None
    if (saved.get("fiberOnt") or {}).get("enabled"):
        try:
            from fiber_ont_client import fetch_fiber_overview
            fiber_summary = fetch_fiber_overview(saved)
        except Exception:
            fiber_summary = None

    audit_rows = []
    if (saved.get("businessMode") or {}).get("enabled"):
        try:
            from business_mode import list_sessions_and_audit
            audit_rows = (list_sessions_and_audit(saved).get("audit") or [])[:10]
        except Exception:
            audit_rows = []

    return {
        "ok": True,
        "latestSpeedtest": latest_speed,
        "speedtestCount": len(speed_hist) if isinstance(speed_hist, list) else 0,
        "fiberOnt": fiber_summary,
        "recentAudit": audit_rows,
        "generatedAt": int(time.time()),
    }


# ── 2. Docker & Proxmox VE Quick-Actions ────────────────────────────────────

from lannoc_common import UnixHTTPConnection as _UnixHTTPConnection  # noqa: E402  (shared Docker socket helper)


def run_docker_quick_action(
    container_id: str,
    action: str,
    host: str = "",
    port: int = 2375,
    sock_path: str = "/var/run/docker.sock",
) -> dict[str, Any]:
    act = str(action or "").strip().lower()
    if act not in ("start", "stop", "restart"):
        raise ValueError("Action must be start, stop, or restart")
    cid = urllib.parse.quote(str(container_id or "").strip(), safe="")
    if not cid:
        raise ValueError("Container ID or name is required")
    path = f"/containers/{cid}/{act}"
    if host and host not in ("unix", "local", "localhost-sock"):
        conn: http.client.HTTPConnection = http.client.HTTPConnection(host, int(port or 2375), timeout=15)
    else:
        if not hasattr(socket, "AF_UNIX"):
            raise RuntimeError("Local Docker Unix socket is not available on Windows; specify Docker TCP host:2375.")
        conn = _UnixHTTPConnection(sock_path, timeout=15)
    try:
        conn.request("POST", path, headers={"Host": "docker"})
        resp = conn.getresponse()
        body = resp.read().decode("utf-8", errors="replace")
        if resp.status not in (200, 204, 304):
            raise RuntimeError(f"Docker HTTP {resp.status}: {body[:200]}")
        return {"ok": True, "target": "docker", "container": container_id, "action": act, "status": resp.status}
    finally:
        conn.close()


def run_proxmox_quick_action(
    saved: dict[str, Any],
    node: str,
    vmtype: str,
    vmid: str | int,
    action: str,
    override: dict[str, Any] | None = None,
) -> dict[str, Any]:
    act = str(action or "").strip().lower()
    if act not in ("start", "stop", "reboot", "shutdown"):
        raise ValueError("Action must be start, stop, shutdown, or reboot")
    vt = str(vmtype or "qemu").strip().lower()
    if vt not in ("qemu", "lxc"):
        raise ValueError("vmtype must be qemu or lxc")
    pve = dict((saved or {}).get("proxmox") or {})
    if override:
        pve.update({k: v for k, v in override.items() if v})
    host = str(pve.get("host") or "").strip()
    port = int(pve.get("port") or 8006)
    tok_id = str(pve.get("tokenId") or "").strip()
    tok_sec = str(pve.get("tokenSecret") or "").strip()
    if not host or not tok_id or not tok_sec:
        raise ValueError("Proxmox VE host and API Token (tokenId + tokenSecret) must be configured")
    url = f"https://{host}:{port}/api2/json/nodes/{urllib.parse.quote(str(node))}/{vt}/{urllib.parse.quote(str(vmid))}/status/{act}"
    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE
    req = urllib.request.Request(
        url,
        data=b"",
        method="POST",
        headers={
            "Authorization": f"PVEAPIToken={tok_id}={tok_sec}",
            "Accept": "application/json",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=15, context=ctx) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
            j = json.loads(raw) if raw.strip() else {}
            return {"ok": True, "target": "proxmox", "node": node, "vmtype": vt, "vmid": vmid, "action": act, "upid": j.get("data")}
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")[:220]
        raise RuntimeError(f"Proxmox HTTP {exc.code}: {detail}") from exc


# ============================================================================
