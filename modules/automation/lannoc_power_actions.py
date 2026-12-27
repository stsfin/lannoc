"""Z9 Control Center: waking and switching devices (/api/wol, /api/power-action, /api/v33/power-cycle).

Wake-on-LAN for a device or MAC address, reboot and shutdown of the Windows and TrueNAS hosts set up in Settings, and
power-cycling a smart plug. Sign-in and the admin check run in serve_map before the router.
"""
from __future__ import annotations

import re
from typing import Any

from lannoc_smart_plugs import power_cycle_plug
from lannoc_common import build_base_url as _build_base_url, KeyedError, node_ips, redact_secret as _redact_secret, validate_ipv4
from lannoc_integration_settings import node_of_integration, switched_on, windows_logins
from lannoc_router import error_answer
from lannoc_truenas_client import _truenas_ws_call
from lannoc_warroom import lock_refusal
from ssh_password import run_with_password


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


def _set_up_host(cfg: dict[str, Any], topo: dict[str, Any], kind: str, host: str) -> dict[str, Any]:
    """Where the saved password or key may go: the Windows computer or TrueNAS of Settings that `host` names, by one of its
    addresses, with its sign-in. Sent to any address in the request, it could be read by whoever is at that address."""
    nodes = [n for n in topo.get("nodes") or [] if isinstance(n, dict)]
    node = next((n for n in nodes if host in node_ips(n)), None)
    names = {host.lower(), *(ip.lower() for ip in (node_ips(node) if node else []))}
    if kind == "windows":
        found = next((login for at, login in windows_logins(cfg).items() if at in names), None)
    else:
        url, name = _build_base_url(str(cfg.get("truenasHost") or "") if switched_on(cfg, "truenas") else "", "https")
        found = {"host": url, "port": 22, "user": "", "pass": str(cfg.get("truenasApiKey") or "")} if name and (name.lower() in names or node and node_of_integration(nodes, name, "truenas") == node.get("id")) else None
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
    res = remote_power_action(kind, to["host"], action, user=to["user"], secret=to["pass"], port=to["port"])
    req.service("log")(f"Power: {action} sent to {host}")
    req.send(200, res)


def _route_power_cycle(req: Any) -> None:
    body = req.body(allow_empty=False)
    if not lock_refusal(req, body, body.get("target"), body.get("nodeId")):
        req.send(200, power_cycle_plug(req.settings(), body))


def _validate_host_or_ip(host: str) -> str:
    h = str(host or "").strip()
    try:
        return validate_ipv4(h)
    except Exception:
        pass
    import ipaddress, re as _re
    try:
        return str(ipaddress.ip_address(h))
    except ValueError:
        pass
    if h and _re.fullmatch(r"[A-Za-z0-9](?:[A-Za-z0-9.-]{0,251}[A-Za-z0-9])?", h):
        return h
    raise KeyedError("hwErrHost", "Enter the device's host name or IP address.")


def remote_power_action(kind: str, host: str, action: str, user: str = "", secret: str = "", port: int = 22) -> dict[str, Any]:
    """Restarts or shuts down a Windows computer (over SSH) or a TrueNAS (its JSON-RPC interface; host may be its https:// address)."""
    k = str(kind or "").strip().lower()
    act = str(action or "").strip().lower()
    if act not in ("reboot", "shutdown"):
        raise ValueError("Action must be reboot or shutdown")
    if k == "windows":
        run_with_password(_validate_host_or_ip(host), int(port or 22), user, secret, f"shutdown {'/r' if act == 'reboot' else '/s'} /t 5", 15.0)
    elif k == "truenas":
        base, name = _build_base_url(host, "https")
        if not base.startswith("https://"):  # the key would cross the network readable, and TrueNAS cancels a key it gets that way
            raise KeyedError("pwrErrTruenasHttp", "TrueNAS takes its API key only over https://. Change its address in Settings.")
        if not secret:
            raise KeyedError("errSetUpFirst", "TrueNAS is not set up. Save its address and sign-in details in Settings first.", {"service": "TrueNAS"})
        try:
            _truenas_ws_call(base, secret, f"system.{act}", ["Z9 Control Center"])  # the reason, which TrueNAS asks for and logs
        except Exception as exc:
            why = _redact_secret(str(exc), secret)
            raise KeyedError("v60WrFailed", f"TrueNAS did not answer: {why}", {"vendor": f"TrueNAS ({name})", "detail": why}) from None
    else:
        raise ValueError("Unsupported power kind")
    return {"ok": True, "kind": k, "action": act, "host": host}


ROUTES = [
    ("POST", "/api/wol", _route_wol, None),
    ("POST", "/api/power-action", _route_power_action, None),
    ("POST", "/api/v33/power-cycle", _route_power_cycle, None),

]
