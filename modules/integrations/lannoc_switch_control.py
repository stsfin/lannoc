"""Live switch port control for makes Z9 Control Center already signs in to.

Supports changing a port's VLAN, description/label, PoE state (on/off), and bouncing PoE on:
  - HP Aruba (ArubaOS-Switch REST API `/rest/v7/...`)
  - MikroTik RouterOS (v7 REST API `/rest/...`)
  - MikroTik SwOS (HTTP Digest `/link.b`, `/vlan.b`, `/poe.b`)
  - Ubiquiti UniFi Controller (REST API `power-cycle` / `port_overrides`)

All outbound HTTP calls go through an injectable ``opener`` so synthetic tests can verify
exact vendor URLs, headers, payloads, and error handling without touching real hardware.
"""
from __future__ import annotations

import base64
import json
import ssl
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Any, Callable

from lannoc_common import first_node_ip, make_ssl_ctx, node_ips


def _http_call(
    url: str,
    *,
    method: str = "GET",
    headers: dict[str, str] | None = None,
    body: bytes | None = None,
    verify_ssl: bool = False,
    timeout: float = 8.0,
    opener: Callable[..., Any] | None = None,
) -> tuple[int, bytes, Any]:
    req = urllib.request.Request(url, data=body, headers=headers or {}, method=method)
    if opener is not None:
        return opener(req, timeout=timeout)
    ctx = make_ssl_ctx(verify_ssl) if url.lower().startswith("https://") else None
    try:
        with urllib.request.urlopen(req, timeout=timeout, context=ctx) as resp:
            return int(getattr(resp, "status", 200)), resp.read(), resp.headers
    except urllib.error.HTTPError as exc:
        return int(exc.code), exc.read(), exc.headers


def find_managed_switch_credentials(saved: dict[str, Any], node: dict[str, Any]) -> dict[str, Any] | None:
    """Match a topology switch node to configured credentials in Settings (aruba, routeros, swos, unifi)."""
    if not isinstance(saved, dict) or not isinstance(node, dict):
        return None
    ips = {ip.lower() for ip in node_ips(node)}
    lbl = str(node.get("label") or "").strip().lower()
    mac = str(node.get("mac") or "").strip().lower()

    # 1. Unified network devices list (aruba, routeros, swos, unifi)
    try:
        import lannoc_network_devices as _nd
        devs = _nd.devices(saved)
    except Exception:
        devs = []
    for d in devs:
        if not isinstance(d, dict):
            continue
        dtype = str(d.get("type") or "").strip().lower()
        if dtype not in ("aruba", "routeros", "swos", "unifi"):
            continue
        host = str(d.get("host") or "").strip().lower()
        name = str(d.get("name") or "").strip().lower()
        if (host and host in ips) or (name and lbl and name == lbl):
            return {**d, "vendor": dtype}

    # 2. Direct settings sections (aruba.switches, routeros.devices, swos.switches)
    for vendor, key in (("aruba", "switches"), ("routeros", "devices"), ("swos", "switches")):
        sec = saved.get(vendor)
        if not isinstance(sec, dict):
            continue
        for row in (sec.get(key) or []):
            if not isinstance(row, dict):
                continue
            host = str(row.get("host") or "").strip().lower()
            name = str(row.get("name") or "").strip().lower()
            if (host and host in ips) or (name and lbl and name == lbl):
                return {**row, "vendor": vendor}

    # 3. Direct UniFi controller (settings["asus"] with routerType == "unifi")
    asus = saved.get("asus")
    if isinstance(asus, dict) and str(asus.get("routerType") or "").lower() == "unifi" and asus.get("host"):
        if node.get("unifi") or "unifi" in str(node.get("vendor") or "").lower() or mac:
            if node.get("unifi") or "unifi" in str(node.get("vendor") or "").lower():
                return {**asus, "vendor": "unifi", "switch_mac": mac}
    return None


def _resolve_port_name(node: dict[str, Any], port: str, vendor: str) -> str:
    """Resolve physical port number (e.g. '4') to vendor interface name (e.g. 'ether4' on RouterOS)."""
    ports = node.get("switchPorts") if isinstance(node.get("switchPorts"), list) else []
    for p in ports:
        if isinstance(p, dict) and str(p.get("port") or "") == str(port):
            nm = str(p.get("name") or "").strip()
            if nm:
                return nm
    if vendor == "routeros" and str(port).isdigit():
        return f"ether{port}"
    return str(port)


def _aruba_apply(
    creds: dict[str, Any],
    port: str,
    action: str,
    *,
    vlan: str = "",
    label: str = "",
    poe_enabled: bool = True,
    bounce_sec: float = 2.0,
    opener: Callable[..., Any] | None = None,
) -> dict[str, Any]:
    host = str(creds.get("host") or "").strip()
    hp = int(creds.get("port") or 443)
    scheme = "https" if creds.get("useHttps", True) else "http"
    verify = bool(creds.get("verifySsl", False))
    base = f"{scheme}://{host}:{hp}/rest/v7"
    user = str(creds.get("user") or creds.get("username") or "").strip()
    pw = str(creds.get("password") or "")
    if not host or not user:
        return {"ok": False, "error": "HP Aruba credentials (host, user) are incomplete."}

    st, raw, _ = _http_call(
        f"{base}/login-sessions",
        method="POST",
        headers={"Content-Type": "application/json", "Accept": "application/json"},
        body=json.dumps({"userName": user, "password": pw}).encode("utf-8"),
        verify_ssl=verify,
        opener=opener,
    )
    if st not in (200, 201):
        return {"ok": False, "error": f"HP Aruba login failed (HTTP {st})"}
    try:
        cookie = str(json.loads(raw.decode("utf-8") or "{}").get("cookie") or "")
    except Exception:
        cookie = ""
    hdrs = {"Content-Type": "application/json", "Accept": "application/json", **({"Cookie": cookie} if cookie else {})}
    try:
        if action == "set_label":
            st2, _, _ = _http_call(
                f"{base}/ports/{urllib.parse.quote(port)}",
                method="PUT",
                headers=hdrs,
                body=json.dumps({"id": port, "name": label}).encode("utf-8"),
                verify_ssl=verify,
                opener=opener,
            )
            if st2 not in (200, 204):
                return {"ok": False, "error": f"HP Aruba rejected port label change (HTTP {st2})"}
        elif action == "set_vlan":
            st2, _, _ = _http_call(
                f"{base}/vlans-ports/{int(vlan)}-{urllib.parse.quote(port)}",
                method="PUT",
                headers=hdrs,
                body=json.dumps({"vlan_id": int(vlan), "port_id": port, "port_mode": "POM_UNTAGGED"}).encode("utf-8"),
                verify_ssl=verify,
                opener=opener,
            )
            if st2 not in (200, 201, 204):
                return {"ok": False, "error": f"HP Aruba rejected VLAN change (HTTP {st2})"}
        elif action == "set_poe":
            st2, _, _ = _http_call(
                f"{base}/ports/{urllib.parse.quote(port)}/poe",
                method="PUT",
                headers=hdrs,
                body=json.dumps({"port_id": port, "is_poe_enabled": bool(poe_enabled)}).encode("utf-8"),
                verify_ssl=verify,
                opener=opener,
            )
            if st2 not in (200, 204):
                return {"ok": False, "error": f"HP Aruba rejected PoE toggle (HTTP {st2})"}
        elif action == "poe_bounce":
            for state in (False, True):
                st2, _, _ = _http_call(
                    f"{base}/ports/{urllib.parse.quote(port)}/poe",
                    method="PUT",
                    headers=hdrs,
                    body=json.dumps({"port_id": port, "is_poe_enabled": state}).encode("utf-8"),
                    verify_ssl=verify,
                    opener=opener,
                )
                if st2 not in (200, 204):
                    return {"ok": False, "error": f"HP Aruba PoE bounce failed while setting PoE={'on' if state else 'off'} (HTTP {st2})"}
                if not state and bounce_sec > 0:
                    time.sleep(min(5.0, float(bounce_sec)))
        return {"ok": True, "vendor": "aruba", "host": host}
    finally:
        try:
            _http_call(f"{base}/login-sessions", method="DELETE", headers=hdrs, verify_ssl=verify, opener=opener)
        except Exception:
            pass


def _routeros_apply(
    creds: dict[str, Any],
    if_name: str,
    action: str,
    *,
    vlan: str = "",
    label: str = "",
    poe_enabled: bool = True,
    opener: Callable[..., Any] | None = None,
) -> dict[str, Any]:
    host = str(creds.get("host") or "").strip()
    hp = int(creds.get("port") or 443)
    scheme = "https" if creds.get("useHttps", True) else "http"
    verify = bool(creds.get("verifySsl", False))
    user = str(creds.get("user") or creds.get("username") or "").strip()
    pw = str(creds.get("password") or "")
    if not host or not user:
        return {"ok": False, "error": "MikroTik RouterOS credentials (host, user) are incomplete."}
    auth = "Basic " + base64.b64encode(f"{user}:{pw}".encode("utf-8")).decode("ascii")
    hdrs = {"Authorization": auth, "Content-Type": "application/json", "Accept": "application/json"}
    base = f"{scheme}://{host}:{hp}/rest"
    qif = urllib.parse.quote(if_name, safe="")

    if action == "set_label":
        st, _, _ = _http_call(f"{base}/interface/ethernet/{qif}", method="PATCH", headers=hdrs, body=json.dumps({"comment": label}).encode("utf-8"), verify_ssl=verify, opener=opener)
    elif action == "set_vlan":
        st, _, _ = _http_call(f"{base}/interface/bridge/port/{qif}", method="PATCH", headers=hdrs, body=json.dumps({"pvid": str(vlan)}).encode("utf-8"), verify_ssl=verify, opener=opener)
    elif action == "set_poe":
        st, _, _ = _http_call(f"{base}/interface/ethernet/poe/{qif}", method="PATCH", headers=hdrs, body=json.dumps({"poe-out": "auto-on" if poe_enabled else "off"}).encode("utf-8"), verify_ssl=verify, opener=opener)
    elif action == "poe_bounce":
        st, _, _ = _http_call(f"{base}/interface/ethernet/poe/power-cycle", method="POST", headers=hdrs, body=json.dumps({"numbers": if_name, "duration": "3s"}).encode("utf-8"), verify_ssl=verify, opener=opener)
    else:
        return {"ok": False, "error": f"Unsupported action: {action}"}
    if st not in (200, 201, 204):
        return {"ok": False, "error": f"MikroTik RouterOS rejected {action} on {if_name} (HTTP {st})"}
    return {"ok": True, "vendor": "routeros", "host": host, "interface": if_name}


def _swos_apply(
    creds: dict[str, Any],
    port: str,
    action: str,
    *,
    vlan: str = "",
    label: str = "",
    poe_enabled: bool = True,
    bounce_sec: float = 2.0,
    opener: Callable[..., Any] | None = None,
) -> dict[str, Any]:
    host = str(creds.get("host") or "").strip()
    hp = int(creds.get("port") or 80)
    user = str(creds.get("user") or creds.get("username") or "admin").strip()
    pw = str(creds.get("password") or "")
    if not host:
        return {"ok": False, "error": "MikroTik SwOS host is missing."}
    idx = max(0, int(port) - 1) if str(port).isdigit() else 0
    base = f"http://{host}:{hp}"

    def _post_swos(endpoint: str, payload_str: str) -> int:
        url = f"{base}/{endpoint}"
        if opener is not None:
            st, _, _ = opener(urllib.request.Request(url, data=payload_str.encode("ascii"), method="POST", headers={"Content-Type": "text/plain"}), timeout=8.0)
            return st
        mgr = urllib.request.HTTPPasswordMgrWithDefaultRealm()
        mgr.add_password(None, base + "/", user, pw)
        op = urllib.request.build_opener(urllib.request.HTTPDigestAuthHandler(mgr))
        req = urllib.request.Request(url, data=payload_str.encode("ascii"), method="POST", headers={"Content-Type": "text/plain"})
        try:
            with op.open(req, timeout=8.0) as resp:
                return int(getattr(resp, "status", 200))
        except urllib.error.HTTPError as exc:
            return int(exc.code)

    if action == "set_label":
        hex_lbl = label.encode("utf-8")[:16].hex()
        st = _post_swos("link.b", f"{{nm:[{','.join([repr(hex_lbl) if i == idx else '' for i in range(idx + 1)])}]}}")
    elif action == "set_vlan":
        hex_v = f"0x{int(vlan):04x}"
        st = _post_swos("vlan.b", f"{{dvid:[{','.join([hex_v if i == idx else '' for i in range(idx + 1)])}]}}")
    elif action == "set_poe":
        mode_hex = "0x02" if poe_enabled else "0x00"
        st = _post_swos("poe.b", f"{{poe:[{','.join([mode_hex if i == idx else '' for i in range(idx + 1)])}]}}")
    elif action == "poe_bounce":
        st_off = _post_swos("poe.b", f"{{poe:[{','.join(['0x00' if i == idx else '' for i in range(idx + 1)])}]}}")
        if st_off not in (200, 204):
            return {"ok": False, "error": f"MikroTik SwOS PoE off failed (HTTP {st_off})"}
        if bounce_sec > 0:
            time.sleep(min(5.0, float(bounce_sec)))
        st = _post_swos("poe.b", f"{{poe:[{','.join(['0x02' if i == idx else '' for i in range(idx + 1)])}]}}")
    else:
        return {"ok": False, "error": f"Unsupported action: {action}"}
    if st not in (200, 204):
        return {"ok": False, "error": f"MikroTik SwOS rejected {action} on port {port} (HTTP {st})"}
    return {"ok": True, "vendor": "swos", "host": host}


def _unifi_apply(
    creds: dict[str, Any],
    node: dict[str, Any],
    port: str,
    action: str,
    *,
    vlan: str = "",
    label: str = "",
    poe_enabled: bool = True,
    opener: Callable[..., Any] | None = None,
) -> dict[str, Any]:
    host = str(creds.get("host") or "").strip()
    hp = int(creds.get("port") or 443)
    site = str(creds.get("site") or "default").strip()
    verify = bool(creds.get("verifySsl", False))
    api_key = str(creds.get("password") or creds.get("apiKey") or "").strip()
    sw_mac = str(creds.get("switch_mac") or node.get("mac") or "").strip().lower()
    if not host or not api_key or not sw_mac:
        return {"ok": False, "error": "UniFi controller host, API key, and switch MAC are required."}
    hdrs = {"Content-Type": "application/json", "Accept": "application/json", "X-API-KEY": api_key}
    base = f"https://{host}:{hp}/proxy/network/api/s/{urllib.parse.quote(site)}"
    pidx = int(port) if str(port).isdigit() else 1

    if action == "poe_bounce":
        st, _, _ = _http_call(
            f"{base}/cmd/devmgr",
            method="POST",
            headers=hdrs,
            body=json.dumps({"cmd": "power-cycle", "mac": sw_mac, "port_idx": pidx}).encode("utf-8"),
            verify_ssl=verify,
            opener=opener,
        )
        if st not in (200, 204):
            return {"ok": False, "error": f"UniFi rejected PoE power-cycle (HTTP {st})"}
        return {"ok": True, "vendor": "unifi", "host": host}

    dev_id = str((node.get("unifi") or {}).get("_id") or sw_mac)
    override: dict[str, Any] = {"port_idx": pidx}
    if action == "set_label":
        override["name"] = label
    elif action == "set_vlan":
        override["native_vlan"] = int(vlan)
    elif action == "set_poe":
        override["poe_mode"] = "auto" if poe_enabled else "off"
    st, _, _ = _http_call(
        f"{base}/rest/device/{urllib.parse.quote(dev_id)}",
        method="PUT",
        headers=hdrs,
        body=json.dumps({"port_overrides": [override]}).encode("utf-8"),
        verify_ssl=verify,
        opener=opener,
    )
    if st not in (200, 204):
        return {"ok": False, "error": f"UniFi rejected {action} on port {port} (HTTP {st})"}
    return {"ok": True, "vendor": "unifi", "host": host}


def apply_switch_port_change(
    saved: dict[str, Any],
    node: dict[str, Any],
    port: str,
    action: str,
    *,
    vlan: str = "",
    label: str = "",
    poe_enabled: bool = True,
    bounce_sec: float = 2.0,
    opener: Callable[..., Any] | None = None,
) -> dict[str, Any]:
    """Dispatch a live port change to the switch if Z9 has credentials for it."""
    creds = find_managed_switch_credentials(saved, node)
    if not creds:
        return {"ok": False, "unmanaged": True, "error": "No switch management credentials found in Settings for this device."}
    vendor = str(creds.get("vendor") or "").lower()
    if vendor == "aruba":
        return _aruba_apply(creds, port, action, vlan=vlan, label=label, poe_enabled=poe_enabled, bounce_sec=bounce_sec, opener=opener)
    if vendor == "routeros":
        if_name = _resolve_port_name(node, port, vendor)
        return _routeros_apply(creds, if_name, action, vlan=vlan, label=label, poe_enabled=poe_enabled, opener=opener)
    if vendor == "swos":
        return _swos_apply(creds, port, action, vlan=vlan, label=label, poe_enabled=poe_enabled, bounce_sec=bounce_sec, opener=opener)
    if vendor == "unifi":
        return _unifi_apply(creds, node, port, action, vlan=vlan, label=label, poe_enabled=poe_enabled, opener=opener)
    return {"ok": False, "unmanaged": True, "error": f"Live port control is not supported for vendor '{vendor}'."}
