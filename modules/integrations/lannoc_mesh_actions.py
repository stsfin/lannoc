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
from lannoc_common import KeyedError, number_between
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
    was = (v.get("provider") or "tailscale", v.get("baseUrl") or "")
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
    elif (v.get("provider") or "tailscale", v.get("baseUrl") or "") != was:
        v.pop("apiToken", None)  # the token of the old service is not sent to another one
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


from lannoc_vpn_peers import fetch_vpn_mesh_peers  # noqa: E402,F401  (one VPN peer lookup)


def build_v35_digest_summary(saved: dict[str, Any], data_dir: Path) -> dict[str, Any]:
    from lannoc_wan_speedtest import list_v42_history
    speed_hist = [r for r in list_v42_history(data_dir, saved) if not r["error"] and r["downMbps"] > 0]
    latest_speed = speed_hist[-1] if speed_hist else None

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
        "speedtestCount": len(speed_hist),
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
    host = str(host or "").strip()
    if ":" in host:  # typed as host:port, or as Docker writes it: tcp://host:port
        try:
            u = urllib.parse.urlsplit(host if "//" in host else f"//{host}")
            host, port = u.hostname or "", u.port or port
        except ValueError:
            raise KeyedError("qaErrHost", "The Docker address is not valid. Use host or host:port.") from None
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
            try:
                body = json.loads(body)["message"]
            except (ValueError, KeyError, TypeError):
                pass
            raise RuntimeError(f"Docker HTTP {resp.status}: {str(body)[:200]}")
        return {"ok": True, "target": "docker", "container": container_id, "action": act, "status": resp.status}
    finally:
        conn.close()


def run_proxmox_quick_action(
    saved: dict[str, Any],
    node: str,
    vmtype: str,
    vmid: str | int,
    action: str,
) -> dict[str, Any]:
    act = str(action or "").strip().lower()
    if act not in ("start", "stop", "reboot", "shutdown"):
        raise ValueError("Action must be start, stop, shutdown, or reboot")
    vt = str(vmtype or "qemu").strip().lower()
    if vt not in ("qemu", "lxc"):
        raise ValueError("vmtype must be qemu or lxc")
    pve = dict((saved or {}).get("proxmox") or {})
    host = str(pve.get("host") or "").strip()
    port = int(pve.get("port") or 8006)
    tok_id = str(pve.get("tokenId") or "").strip()
    tok_sec = str(pve.get("tokenSecret") or "").strip()
    if not host or not tok_id or not tok_sec:
        raise KeyedError("pveErrSetup", "Enter the Proxmox address and its API token first (Docker & Proxmox VE).")
    if not str(node or "").strip() or not str(vmid or "").strip().isdigit():
        raise KeyedError("pveErrTarget", "Enter the Proxmox node and the number of the VM or container.")
    url = f"https://{host}:{port}/api2/json/nodes/{urllib.parse.quote(str(node).strip(), safe='')}/{vt}/{str(vmid).strip()}/status/{act}"
    ctx = _ssl_ctx(pve.get("verifyTls") is not False)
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
        raise RuntimeError(f"Proxmox HTTP {exc.code}: {str(exc.reason)[:220]}") from exc  # Proxmox says why in the status line


def proxmox_public_config(saved: dict[str, Any]) -> dict[str, Any]:
    pve = (saved or {}).get("proxmox") if isinstance((saved or {}).get("proxmox"), dict) else {}
    return {"host": str(pve.get("host") or ""), "port": int(pve.get("port") or 8006), "tokenId": str(pve.get("tokenId") or ""),
            "hasSecret": bool(pve.get("tokenSecret")), "verifyTls": pve.get("verifyTls") is not False}


def save_proxmox_config(saved: dict[str, Any], body: dict[str, Any]) -> dict[str, Any]:
    """The Proxmox host that quick actions, flows and rules use. An empty secret keeps the saved one, but only for the
    same host; an empty host forgets everything."""
    old = (saved or {}).get("proxmox") if isinstance((saved or {}).get("proxmox"), dict) else {}
    host = str(body.get("host") or "").strip()
    port = body.get("port") or 8006
    if not host:
        saved.pop("proxmox", None)
        return proxmox_public_config(saved)
    if "/" in host or ":" in host:  # copied from the browser: https://pve:8006/#v1
        try:
            u = urllib.parse.urlsplit(host if "//" in host else f"//{host}")
            host, port = u.hostname or "", u.port or port
        except ValueError:
            host = ""
    if not re.fullmatch(r"[A-Za-z0-9._-]{1,253}", host):
        raise KeyedError("pveErrHost", "The Proxmox address is not valid. Use a host name or an IP address.")
    tok = str(body.get("tokenId") or "").strip()
    if not re.fullmatch(r"[^\s!=@]+@[^\s!=@]+![^\s!=@]+", tok):
        raise KeyedError("pveErrToken", "The token ID has the form user@realm!name, for example root@pam!z9.")
    same = host == old.get("host")
    secret = str(body.get("tokenSecret") or "").strip() or (str(old.get("tokenSecret") or "") if same else "")
    if not secret or not secret.isprintable():
        raise KeyedError("pveErrSecret", "Enter the secret of the API token.")
    saved["proxmox"] = {"host": host, "port": int(number_between("Port", port, 1, 65535)), "tokenId": tok, "tokenSecret": secret,
                        "verifyTls": body.get("verifyTls") is not False}
    return proxmox_public_config(saved)


# ── Routes (/api/v37: Docker container and Proxmox VM power actions, the Proxmox host they use) ──

def _route_proxmox_config_get(req: Any) -> None:
    if not req.is_admin():
        req.send(403, {"ok": False, "error": "Missing permission: settings:write"})
        return
    req.send(200, {"ok": True, "config": proxmox_public_config(req.settings())})


def _route_proxmox_config_post(req: Any) -> None:
    body = req.body(allow_empty=False)
    req.send(200, {"ok": True, "config": req.update_settings(lambda cur: save_proxmox_config(cur, body))})


def _route_quick_action(req: Any) -> None:
    body = req.body(allow_empty=False)
    target = str(body.get("target") or "").strip().lower()
    action = str(body.get("action") or "").strip().lower()
    if target == "docker":
        res = run_docker_quick_action(
            str(body.get("container") or ""),
            action,
            host=str(body.get("host") or ""),
            port=int(body.get("port") or 2375),
        )
    elif target == "proxmox":
        res = run_proxmox_quick_action(
            req.settings(),
            str(body.get("node") or ""),
            str(body.get("vmtype") or "qemu"),
            body.get("vmid") or "",
            action,
        )
    else:
        raise ValueError("target must be docker or proxmox")
    req.send(200, res)



# ── Routes (/api/v35: VPN mesh settings, daily digest preview) ──

def _route_vpn_mesh_config_get(req: Any) -> None:
    req.send(200, {"ok": True, "config": get_vpn_mesh_public_config(req.settings())})


def _route_vpn_mesh_config_post(req: Any) -> None:
    body = req.body(allow_empty=False)
    req.send(200, {"ok": True, "config": req.update_settings(lambda cur: save_vpn_mesh_config(cur, body))})


def _route_digest_preview(req: Any) -> None:
    try:
        saved = req.settings()
        req.send(200, build_v35_digest_summary(saved, req.data_dir))
    except Exception as exc:
        req.send(400, {"ok": False, "error": str(exc)})


def _route_vpn_overlay_save(req: Any) -> None:
    body = req.body(allow_empty=True)
    req.update_settings(lambda cur: save_vpn_overlay_config(cur, body))
    req.send(200, {"ok": True})


ROUTES = [
    ("POST", "/api/v37/quick-action",  _route_quick_action,  None),
    ("GET",  "/api/v37/proxmox/config",  _route_proxmox_config_get,   None),
    ("POST", "/api/v37/proxmox/config",  _route_proxmox_config_post,  None),
    ("GET",  "/api/v35/vpn-mesh/config",  _route_vpn_mesh_config_get,   None),
    ("GET",  "/api/v35/digest-preview",   _route_digest_preview,        None),
    ("POST", "/api/v35/vpn-mesh/config",  _route_vpn_mesh_config_post,  None),
    ("POST", "/api/v25/vpn/config", _route_vpn_overlay_save, None),
]
