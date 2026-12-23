"""Z9 Control Center: waking and switching devices (/api/wol, /api/power-action, /api/v33/power-cycle).

Wake-on-LAN for a device or MAC address, reboot and shutdown of the Windows and TrueNAS hosts set up in Settings, and
power-cycling a smart plug. Sign-in and the admin check run in serve_map before the router.
"""
from __future__ import annotations

import re
from typing import Any

from lannoc_cloud_hybrid import power_cycle_plug
from lannoc_common import KeyedError, build_base_url, node_ips, to_float
from lannoc_metrics_probes import node_of_integration
from lannoc_ops import remote_power_action
from lannoc_plugins_warroom import lock_refusal
from lannoc_router import error_answer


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
            raise KeyedError("wolErrMac", "This device has no valid MAC address, which waking it needs.")
        sent = [{"mac": m, "targets": req.service("send_wol")(m, subnet)} for m in macs]
        req.service("log")(f"Sent Wake-on-LAN packet to {', '.join(macs)}")
        req.send(200, {"ok": True, "sent": sent})
    except KeyedError as exc:
        req.send(400, exc.refusal())
    except Exception as exc:
        req.send(500, error_answer(exc, "wol"))


def _set_up_host(cfg: dict[str, Any], topo: dict[str, Any], kind: str, host: str) -> str:
    """Where the saved password or key may go: the Windows computer or TrueNAS of Settings that `host` names, by one of its
    addresses. Sent to any address in the request, it could be read by whoever is at that address."""
    nodes = [n for n in topo.get("nodes") or [] if isinstance(n, dict)]
    node = next((n for n in nodes if host in node_ips(n)), None)
    names = {host.lower(), *(ip.lower() for ip in (node_ips(node) if node else []))}
    if kind == "windows":
        found = next((h for h in re.split(r"[,;\s]+", str(cfg.get("windowsHost") or "")) if h and h.lower() in names), "")
    else:
        url, name = build_base_url(str(cfg.get("truenasHost") or ""), "https")
        found = url if name and (name.lower() in names or node and node_of_integration(nodes, name, "truenas") == node.get("id")) else ""
    if not found:
        raise KeyedError("pwrErrHost", f"{host} is not set up in Settings, so the saved password or key is not sent there. Add its address there first.", {"host": host or "-"})
    return found


def _route_power_action(req: Any) -> None:
    body = req.body(allow_empty=False)
    kind, host, action = str(body.get("kind") or "").strip().lower(), str(body.get("host") or "").strip(), str(body.get("action") or "").strip().lower()
    if lock_refusal(req, body, host):
        return
    if kind not in ("windows", "truenas") or action not in ("reboot", "shutdown"):
        raise ValueError("kind must be windows or truenas, and action reboot or shutdown")
    cfg = req.service("raw_integrations")
    to = _set_up_host(cfg, req.topology(), kind, host)
    if kind == "windows":
        res = remote_power_action(kind, to, action, user=str(cfg.get("windowsUser") or ""), secret=str(cfg.get("windowsPass") or ""), port=int(to_float(cfg.get("windowsPort")) or 22))
    else:
        res = remote_power_action(kind, to, action, secret=str(cfg.get("truenasApiKey") or ""))
    req.service("log")(f"Power: {action} sent to {host}")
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
