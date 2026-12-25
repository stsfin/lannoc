"""Proxmox VE cluster resource discovery (nodes, QEMU VMs, and LXC containers)."""
from __future__ import annotations

import json
import ssl
import urllib.error
import urllib.request
from typing import Any

from lannoc_client_sync import not_this_service
from lannoc_common import KeyedError, open_url, service_refused


def fetch_proxmox_resources(
    host: str,
    token_id: str,
    token_secret: str,
    port: int = 8006,
    verify_ssl: bool = True,
) -> dict[str, Any]:
    """Query Proxmox VE /api2/json/cluster/resources for nodes, qemu VMs, and LXC containers."""
    host_s = str(host or "").strip()
    if not host_s:
        raise KeyedError("hwErrHost", "Enter the device's host name or IP address.")
    if not token_id or not token_secret:
        raise KeyedError("pveErrNoToken", "Enter the ID and the secret of the Proxmox API token.")

    url = f"https://{host_s}:{int(port)}/api2/json/cluster/resources"
    req = urllib.request.Request(
        url,
        headers={
            "Authorization": f"PVEAPIToken={token_id}={token_secret}",
            "Accept": "application/json",
        },
        method="GET",
    )
    try:
        with open_url(req, 8, insecure=not verify_ssl) as resp:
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

    items = body.get("data", []) if isinstance(body, dict) else []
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


# ── HTTP routes (served through modules/core/lannoc_router.py) ──────────────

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
    ("POST", "/api/noc/proxmox", route_post, "integrations"),
]
