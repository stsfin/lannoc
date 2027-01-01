"""Proxmox VE cluster resource discovery (nodes, QEMU VMs, and LXC containers)."""
from __future__ import annotations

import json
import re
import ssl
import urllib.error
import urllib.parse
import urllib.request
from typing import Any

from z9_client_sync import not_this_service
from z9_common import KeyedError, make_ssl_ctx, no_permission, number_between, open_url, service_refused, url_host, ipv6_literal


def proxmox_get(host: str, token_id: str, token_secret: str, port: int, verify_ssl: bool, path: str, timeout: float = 8) -> Any:
    """What Proxmox VE answers to GET /api2/json<path>: the value of "data"."""
    host_s = str(host or "").strip()
    if not host_s:
        raise KeyedError("hwErrHost", "Enter the device's host name or IP address.")
    if not token_id or not token_secret:
        raise KeyedError("pveErrNoToken", "Enter the ID and the secret of the Proxmox API token.")

    url = f"https://{url_host(host_s)}:{int(port)}/api2/json{path}"
    req = urllib.request.Request(
        url,
        headers={
            "Authorization": f"PVEAPIToken={token_id}={token_secret}",
            "Accept": "application/json",
        },
        method="GET",
    )
    try:
        with open_url(req, timeout, insecure=not verify_ssl) as resp:
            body = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        raise service_refused("Proxmox VE", exc.code, exc.reason) from exc
    except KeyedError as exc:
        if isinstance(getattr(exc.__cause__, "reason", None), ssl.SSLCertVerificationError):
            raise KeyedError("errCertRefused", f"{host_s} shows a certificate that this server does not trust, so nothing was sent to it. If you are sure that "
                             "it is the right device, untick Check the TLS certificate and try again.", {"host": host_s}) from exc
        raise
    except ValueError as exc:
        raise not_this_service("Proxmox VE") from exc
    return body.get("data") if isinstance(body, dict) else None


def fetch_proxmox_resources(
    host: str,
    token_id: str,
    token_secret: str,
    port: int = 8006,
    verify_ssl: bool = True,
) -> dict[str, Any]:
    """Query Proxmox VE /api2/json/cluster/resources for nodes, qemu VMs, and LXC containers."""
    host_s = str(host or "").strip()
    items = proxmox_get(host_s, token_id, token_secret, port, verify_ssl, "/cluster/resources") or []
    pve_nodes = []
    guests = []
    for item in items:
        rtype = item.get("type")
        if rtype == "node":
            maxmem = item.get("maxmem") or 1
            pve_nodes.append({
                "node": item.get("node"),
                "status": item.get("status"),
                "cpuPct": round((item.get("cpu") or 0) * 100, 1),
                "memPct": round(((item.get("mem") or 0) / maxmem) * 100, 1),
                "uptime": item.get("uptime", 0),
            })
        elif rtype in ("qemu", "lxc"):
            maxmem = item.get("maxmem") or 1
            guests.append({
                "vmid": item.get("vmid"),
                "name": item.get("name") or f"{rtype}-{item.get('vmid')}",
                "type": rtype,
                "template": bool(item.get("template")),
                "node": item.get("node"),
                "status": item.get("status"),
                "cpuPct": round((item.get("cpu") or 0) * 100, 1),
                "memPct": round(((item.get("mem") or 0) / maxmem) * 100, 1),
                "uptime": item.get("uptime", 0),
            })
    guests.sort(key=lambda g: (str(g.get("node")), int(g.get("vmid") or 0)))
    return {"ok": True, "host": host_s, "nodes": pve_nodes, "guests": guests}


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
    url = f"https://{url_host(host)}:{port}/api2/json/nodes/{urllib.parse.quote(str(node).strip(), safe='')}/{vt}/{str(vmid).strip()}/status/{act}"
    ctx = make_ssl_ctx(pve.get("verifyTls") is False)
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


def checked_connection(body: dict[str, Any], old: dict[str, Any]) -> dict[str, Any]:
    """The host and token that somebody typed. An empty secret keeps the saved one, but only for the same host."""
    host = str(body.get("host") or "").strip()
    port = body.get("port") or 8006
    if "/" in host or ":" in host:  # copied from the browser: https://pve:8006/#v1
        try:
            u = urllib.parse.urlsplit(host if "//" in host else f"//{url_host(host)}")
            host, port = u.hostname or "", u.port or port
        except ValueError:
            host = ""
    host = ipv6_literal(host) or host
    if not ipv6_literal(host) and not re.fullmatch(r"[A-Za-z0-9._-]{1,253}", host):
        raise KeyedError("pveErrHost", "The Proxmox address is not valid. Use a host name or an IP address.")
    tok = str(body.get("tokenId") or "").strip()
    if not re.fullmatch(r"[^\s!=@]+@[^\s!=@]+![^\s!=@]+", tok):
        raise KeyedError("pveErrToken", "The token ID has the form user@realm!name, for example root@pam!z9.")
    same = host == old.get("host")
    secret = str(body.get("tokenSecret") or "").strip() or (str(old.get("tokenSecret") or "") if same else "")
    if not secret or not secret.isprintable():
        raise KeyedError("pveErrSecret", "Enter the secret of the API token.")
    return {"host": host, "port": int(number_between("Port", port, 1, 65535)), "tokenId": tok, "tokenSecret": secret,
            "verifyTls": body.get("verifyTls") is not False}


def save_proxmox_config(saved: dict[str, Any], body: dict[str, Any]) -> dict[str, Any]:
    """The Proxmox host that quick actions, flows and rules use. An empty host forgets everything."""
    if str(body.get("host") or "").strip():
        saved["proxmox"] = checked_connection(body, saved["proxmox"] if isinstance(saved.get("proxmox"), dict) else {})
    else:
        saved.pop("proxmox", None)
    return proxmox_public_config(saved)


def _route_proxmox_config_get(req: Any) -> None:
    if not req.is_admin():
        req.send(403, no_permission("settings:write"))
        return
    req.send(200, {"ok": True, "config": proxmox_public_config(req.settings())})


def _route_proxmox_config_post(req: Any) -> None:
    body = req.body(allow_empty=False)
    req.send(200, {"ok": True, "config": req.update_settings(lambda cur: save_proxmox_config(cur, body))})


# ── HTTP routes (served through modules/core/z9_router.py) ──────────────

def route_post(req: Any) -> None:
    body = req.body(allow_empty=True)
    req.send(200, fetch_proxmox_resources(
        str(body.get("host") or ""),
        str(body.get("tokenId") or ""),
        str(body.get("tokenSecret") or ""),
        int(body.get("port") or 8006),
        body.get("verifySsl") is not False,
    ))


ROUTES = [
    ("POST", "/api/noc/proxmox", route_post, None),
    ("GET",  "/api/v37/proxmox/config",  _route_proxmox_config_get,   None),
    ("POST", "/api/v37/proxmox/config",  _route_proxmox_config_post,  None),
]
