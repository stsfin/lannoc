"""Live switch port control for makes Z9 Control Center already signs in to.

HP Aruba (ArubaOS-Switch REST API), MikroTik RouterOS (v7 REST API), Ubiquiti UniFi (read-modify-write
of ``port_overrides`` so other ports keep their settings), and MikroTik SwOS (read-modify-write of
``link.b``, ``vlan.b``, and ``poe.b``): VLAN, label, PoE on/off, and PoE restart.
Written from the makers' documents and tested with made-up answers, not with real switches.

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


# What can be changed on each make.
WRITES = {
    "aruba": ("set_vlan", "set_label", "set_poe", "poe_bounce"),
    "routeros": ("set_vlan", "set_label", "set_poe", "poe_bounce"),
    "unifi": ("set_vlan", "set_label", "set_poe", "poe_bounce"),
    "swos": ("set_vlan", "set_label", "set_poe", "poe_bounce"),
}


def find_managed_switch_credentials(saved: dict[str, Any], node: dict[str, Any]) -> dict[str, Any] | None:
    """The saved sign-in for this switch, found by its address (UniFi: a UniFi switch of the controller), never by its name
    alone: two switches can share a name, and the wrong one would lose its port."""
    if not isinstance(saved, dict) or not isinstance(node, dict):
        return None
    ips = {ip.lower() for ip in node_ips(node)}
    mac = str(node.get("mac") or "").strip().lower()

    # 1. Unified network devices list (aruba, routeros, swos, unifi)
    import lannoc_network_devices as _nd
    for d in _nd.devices(saved):
        if not isinstance(d, dict):
            continue
        dtype = str(d.get("type") or "").strip().lower()
        if dtype not in WRITES:
            continue
        host = str(d.get("host") or "").strip().lower()
        if host and host in ips and dtype != "unifi":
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
            if host and host in ips:
                return {**row, "vendor": vendor}

    # 3. Direct UniFi controller (settings["asus"] with routerType == "unifi")
    asus = saved.get("asus")
    if isinstance(asus, dict) and str(asus.get("routerType") or "").lower() == "unifi" and asus.get("host"):
        if mac and (node.get("unifi") or "unifi" in str(node.get("vendor") or "").lower()):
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
            member = json.dumps({"vlan_id": int(vlan), "port_id": port, "port_mode": "POM_UNTAGGED"}).encode("utf-8")
            st2, _, _ = _http_call(f"{base}/vlans-ports/{int(vlan)}-{urllib.parse.quote(port)}", method="PUT", headers=hdrs,
                                   body=member, verify_ssl=verify, opener=opener)
            if st2 == 404:  # the port is not a member of that VLAN yet
                st2, _, _ = _http_call(f"{base}/vlans-ports", method="POST", headers=hdrs, body=member, verify_ssl=verify, opener=opener)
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
        # A bridge port has no name of its own: it is found by its interface and changed by its number (*1, *2, ...).
        st, raw, _ = _http_call(f"{base}/interface/bridge/port?interface={qif}", headers=hdrs, verify_ssl=verify, opener=opener)
        try:
            rows = json.loads(raw.decode("utf-8") or "[]") if st == 200 else []
        except ValueError:
            rows = []
        row = next((r for r in rows if isinstance(r, dict) and r.get("interface") == if_name and r.get(".id")), None) if isinstance(rows, list) else None
        if row is None:
            return {"ok": False, "error": f"MikroTik RouterOS: {if_name} is not a port of a bridge (HTTP {st})"}
        st, _, _ = _http_call(f"{base}/interface/bridge/port/{urllib.parse.quote(str(row['.id']), safe='*')}", method="PATCH", headers=hdrs, body=json.dumps({"pvid": str(vlan)}).encode("utf-8"), verify_ssl=verify, opener=opener)
    elif action == "set_poe":
        st, _, _ = _http_call(f"{base}/interface/ethernet/poe/{qif}", method="PATCH", headers=hdrs, body=json.dumps({"poe-out": "auto-on" if poe_enabled else "off"}).encode("utf-8"), verify_ssl=verify, opener=opener)
    elif action == "poe_bounce":
        st, _, _ = _http_call(f"{base}/interface/ethernet/poe/power-cycle", method="POST", headers=hdrs, body=json.dumps({"numbers": if_name, "duration": "3s"}).encode("utf-8"), verify_ssl=verify, opener=opener)
    else:
        return {"ok": False, "error": f"Unsupported action: {action}"}
    if st not in (200, 201, 204):
        return {"ok": False, "error": f"MikroTik RouterOS rejected {action} on {if_name} (HTTP {st})"}
    return {"ok": True, "vendor": "routeros", "host": host, "interface": if_name}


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

    if action not in ("set_label", "set_poe", "set_vlan"):
        return {"ok": False, "unmanaged": True, "error": f"Unsupported UniFi action: {action}"}

    # Safe read-modify-write: fetch the full existing port_overrides list so no other port is ever reset.
    st_g, raw_g, _ = _http_call(f"{base}/stat/device/{urllib.parse.quote(sw_mac)}", method="GET", headers=hdrs, verify_ssl=verify, opener=opener)
    if st_g != 200:
        return {"ok": False, "error": f"UniFi failed to read switch state before update (HTTP {st_g})"}
    try:
        devs = (json.loads(raw_g.decode("utf-8") or "{}") or {}).get("data") or []
        dev = devs[0] if isinstance(devs, list) and devs else {}
    except Exception:
        dev = {}
    dev_id = str(dev.get("_id") or "").strip()
    if not dev_id:
        return {"ok": False, "error": "UniFi switch _id not found; refusing to overwrite port_overrides."}
    overrides = [dict(o) for o in (dev.get("port_overrides") or []) if isinstance(o, dict)]
    target = next((o for o in overrides if int(o.get("port_idx") or -1) == pidx), None)
    if target is None:
        target = {"port_idx": pidx}
        overrides.append(target)

    if action == "set_label":
        target["name"] = label
    elif action == "set_poe":
        target["poe_mode"] = "auto" if poe_enabled else "off"
    elif action == "set_vlan":
        want_vlan = int(vlan)
        st_n, raw_n, _ = _http_call(f"{base}/rest/networkconf", method="GET", headers=hdrs, verify_ssl=verify, opener=opener)
        if st_n != 200:
            return {"ok": False, "error": f"UniFi failed to read VLAN networks (HTTP {st_n})"}
        try:
            nets = (json.loads(raw_n.decode("utf-8") or "{}") or {}).get("data") or []
        except Exception:
            nets = []
        matched = None
        for net in (nets if isinstance(nets, list) else []):
            if not isinstance(net, dict) or not net.get("_id"):
                continue
            nv = net.get("vlan")
            if nv is not None and str(nv).isdigit() and int(nv) == want_vlan:
                matched = net
                break
            if want_vlan == 1 and not net.get("vlan_enabled") and str(net.get("purpose") or "") == "corporate":
                matched = net
        if not matched:
            return {"ok": False, "error": f"UniFi: VLAN {want_vlan} not found in networkconf."}
        target["native_networkconf_id"] = str(matched["_id"])

    st_p, _, _ = _http_call(
        f"{base}/rest/device/{urllib.parse.quote(dev_id)}",
        method="PUT",
        headers=hdrs,
        body=json.dumps({"port_overrides": overrides}).encode("utf-8"),
        verify_ssl=verify,
        opener=opener,
    )
    if st_p not in (200, 204):
        return {"ok": False, "error": f"UniFi rejected {action} on port {pidx} (HTTP {st_p})"}
    return {"ok": True, "vendor": "unifi", "host": host}


def _swos_http(
    base_url: str,
    path: str,
    user: str,
    password: str,
    *,
    method: str = "GET",
    body: bytes | None = None,
    opener: Callable[..., Any] | None = None,
) -> tuple[int, bytes]:
    url = f"{base_url}{path}"
    hdrs = {"Content-Type": "text/plain"} if body is not None else {}
    if opener is not None:
        st, raw, _ = _http_call(url, method=method, headers=hdrs, body=body, opener=opener)
        return st, raw
    pm = urllib.request.HTTPPasswordMgrWithDefaultRealm()
    pm.add_password(None, base_url, user, password)
    h = urllib.request.HTTPDigestAuthHandler(pm)
    op = urllib.request.build_opener(h)
    req = urllib.request.Request(url, data=body, headers=hdrs, method=method)
    try:
        with op.open(req, timeout=8.0) as resp:
            return int(getattr(resp, "status", 200)), resp.read()
    except urllib.error.HTTPError as exc:
        return int(exc.code), exc.read()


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
    """Read-modify-write MikroTik SwOS port settings via /link.b, /vlan.b, and /poe.b."""
    from swos_client import parse_swos_object
    host = str(creds.get("host") or "").strip()
    hp = int(creds.get("port") or 80)
    user = str(creds.get("user") or creds.get("username") or "admin").strip()
    pw = str(creds.get("password") or "")
    if not host or not str(port).isdigit():
        return {"ok": False, "error": "MikroTik SwOS host and numeric port are required."}
    idx = int(port) - 1
    if idx < 0:
        return {"ok": False, "error": "Invalid SwOS port number."}
    base_url = f"http://{host}:{hp}"

    if action == "set_label":
        st, raw = _swos_http(base_url, "/link.b", user, pw, opener=opener)
        if st != 200:
            return {"ok": False, "error": f"MikroTik SwOS failed to read /link.b (HTTP {st})"}
        obj = parse_swos_object(raw.decode("utf-8", errors="replace").strip())
        names = list(obj.get("nm") or [])
        if idx >= len(names):
            return {"ok": False, "error": f"MikroTik SwOS port {port} out of range."}
        names[idx] = label.encode("utf-8").hex()
        payload = ("{nm:[" + ",".join(f"'{n}'" for n in names) + "]}").encode("ascii")
        st2, _ = _swos_http(base_url, "/link.b", user, pw, method="POST", body=payload, opener=opener)
        if st2 not in (200, 204):
            return {"ok": False, "error": f"MikroTik SwOS rejected port label (HTTP {st2})"}
        return {"ok": True, "vendor": "swos", "host": host}

    if action == "set_vlan":
        st, raw = _swos_http(base_url, "/vlan.b", user, pw, opener=opener)
        if st != 200:
            return {"ok": False, "error": f"MikroTik SwOS failed to read /vlan.b (HTTP {st})"}
        obj = parse_swos_object(raw.decode("utf-8", errors="replace").strip())
        dvids = list(obj.get("dvid") or [])
        if idx >= len(dvids):
            return {"ok": False, "error": f"MikroTik SwOS port {port} out of range in /vlan.b."}
        dvids[idx] = int(vlan)
        payload = ("{dvid:[" + ",".join(f"0x{int(v):04x}" for v in dvids) + "]}").encode("ascii")
        st2, _ = _swos_http(base_url, "/vlan.b", user, pw, method="POST", body=payload, opener=opener)
        if st2 not in (200, 204):
            return {"ok": False, "error": f"MikroTik SwOS rejected VLAN change (HTTP {st2})"}
        return {"ok": True, "vendor": "swos", "host": host}

    if action in ("set_poe", "poe_bounce"):
        st, raw = _swos_http(base_url, "/poe.b", user, pw, opener=opener)
        if st != 200:
            return {"ok": False, "error": f"MikroTik SwOS failed to read /poe.b (HTTP {st})"}
        obj = parse_swos_object(raw.decode("utf-8", errors="replace").strip())
        modes = list(obj.get("poe") or [])
        if idx >= len(modes):
            return {"ok": False, "error": f"MikroTik SwOS port {port} has no PoE entry in /poe.b."}
        seq = (0, 1) if action == "poe_bounce" else (1 if poe_enabled else 0,)
        for step_i, val in enumerate(seq):
            modes[idx] = val
            payload = ("{poe:[" + ",".join(f"0x{int(m):02x}" for m in modes) + "]}").encode("ascii")
            st2, _ = _swos_http(base_url, "/poe.b", user, pw, method="POST", body=payload, opener=opener)
            if st2 not in (200, 204):
                return {"ok": False, "error": f"MikroTik SwOS rejected PoE change (HTTP {st2})"}
            if action == "poe_bounce" and step_i == 0 and bounce_sec > 0:
                time.sleep(min(5.0, float(bounce_sec)))
        return {"ok": True, "vendor": "swos", "host": host}

    return {"ok": False, "unmanaged": True, "error": f"Unsupported SwOS action: {action}"}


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
    if vendor == "unifi":
        return _unifi_apply(creds, node, port, action, vlan=vlan, label=label, poe_enabled=poe_enabled, opener=opener)
    if vendor == "swos":
        return _swos_apply(creds, port, action, vlan=vlan, label=label, poe_enabled=poe_enabled, bounce_sec=bounce_sec, opener=opener)
    return {"ok": False, "unmanaged": True, "error": f"Live port control is not supported for vendor '{vendor}'."}
