"""Z9 Control Center: waking and switching devices (/api/wol, /api/power-action, /api/v33/power-cycle).

Wake-on-LAN for a device or MAC address, reboot and shutdown of the Windows and TrueNAS hosts set up in Settings, and
power-cycling a smart plug. Sign-in and the admin check run in serve_map before the router.
"""
from __future__ import annotations

import re
from typing import Any

from lannoc_cloud_hybrid import power_cycle_plug
from lannoc_ops import remote_power_action
from lannoc_plugins_warroom import lock_refusal


def _route_wol(req: Any) -> None:
    try:
        body = req.body(allow_empty=True)
        topo = req.topology()
        subnet = req.service("wol_subnet_override") or (topo.get("meta") or {}).get("subnet") or "192.168.0.0/24"
        macs: list[str] = []
        if body.get("mac"):
            normalize_mac = req.service("home_router")["normalize_mac"]
            macs = list(dict.fromkeys(m for m in (normalize_mac(part) for part in re.split(r"[/,;\s]+", str(body["mac"]))) if m))
        elif body.get("nodeId"):
            node = next((n for n in topo.get("nodes", []) if n.get("id") == body["nodeId"]), None)
            macs = req.service("node_macs")(node) if node else []
        if not macs:
            req.send(400, {"ok": False, "error": "No valid MAC address provided"})
            return
        sent = [{"mac": m, "targets": req.service("send_wol")(m, subnet)} for m in macs]
        req.service("log")(f"Sent Wake-on-LAN packet to {', '.join(macs)}")
        req.send(200, {"ok": True, "sent": sent})
    except Exception as exc:
        req.send(500, {"ok": False, "error": str(exc)})


def _route_power_action(req: Any) -> None:
    body = req.body(allow_empty=False)
    kind, host, action = str(body.get("kind") or "").strip().lower(), str(body.get("host") or "").strip(), str(body.get("action") or "").strip().lower()
    if lock_refusal(req, body, host):
        return
    cfg = req.service("raw_integrations")
    if kind == "windows":
        res = remote_power_action(kind, host, action, user=str(cfg.get("windowsUser") or ""), secret=str(cfg.get("windowsPass") or ""), port=int(cfg.get("windowsPort") or 22))
    elif kind == "truenas":
        res = remote_power_action(kind, host, action, secret=str(cfg.get("truenasApiKey") or ""))
    else:
        res = {"ok": False, "error": "Unsupported power kind"}
    req.send(200, res)


def _route_power_cycle(req: Any) -> None:
    body = req.body(allow_empty=False)
    if not lock_refusal(req, body, body.get("target"), body.get("nodeId")):
        req.send(200, power_cycle_plug(req.settings(), body))


ROUTES = [
    ("POST", "/api/wol", _route_wol, None),
    ("POST", "/api/power-action", _route_power_action, None),
    ("POST", "/api/v33/power-cycle", _route_power_cycle, None),
]
