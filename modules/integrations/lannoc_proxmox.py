"""Proxmox VE cluster resource discovery (nodes, QEMU VMs, and LXC containers)."""
from __future__ import annotations

import json
import ssl
import urllib.request
from typing import Any


def fetch_proxmox_resources(
    host: str,
    token_id: str,
    token_secret: str,
    port: int = 8006,
    verify_ssl: bool = False,
) -> dict[str, Any]:
    """Query Proxmox VE /api2/json/cluster/resources for nodes, qemu VMs, and LXC containers."""
    host_s = str(host or "").strip()
    if not host_s:
        return {"ok": False, "error": "Proxmox host is required"}
    if not token_id or not token_secret:
        return {"ok": False, "error": "Proxmox API token ID and secret are required"}

    url = f"https://{host_s}:{int(port)}/api2/json/cluster/resources"
    ctx = ssl.create_default_context()
    if not verify_ssl:
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE
    req = urllib.request.Request(
        url,
        headers={
            "Authorization": f"PVEAPIToken={token_id}={token_secret}",
            "Accept": "application/json",
        },
        method="GET",
    )
    try:
        with urllib.request.urlopen(req, timeout=8, context=ctx) as resp:
            body = json.loads(resp.read().decode("utf-8"))
    except Exception as exc:
        return {"ok": False, "error": str(exc)}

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
        bool(body.get("verifySsl", False)),
    ))


ROUTES = [
    ("POST", "/api/noc/proxmox", route_post, "integrations"),
]
