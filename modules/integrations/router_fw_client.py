#!/usr/bin/env python3
"""
Z9 Control Center — Zero-Dependency OpenWrt, OPNsense, pfSense & VyOS API Client
Pure Python 3.12 stdlib only.
"""
from __future__ import annotations

import base64
import ipaddress
import json
import re
import ssl
import urllib.error
import urllib.parse
import urllib.request
from typing import Any

from z9_common import service_failed, url_host


def _ssl_ctx(verify: bool = False) -> ssl.SSLContext:
    ctx = ssl.create_default_context()
    if not verify:
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE
    return ctx


def _http_req(
    url: str,
    *,
    method: str = "GET",
    headers: dict[str, str] | None = None,
    body: bytes | None = None,
    verify_ssl: bool = False,
    timeout: float = 10.0,
) -> dict[str, Any]:
    req = urllib.request.Request(url, data=body, method=method, headers=headers or {"Accept": "application/json"})
    ctx = _ssl_ctx(verify_ssl) if url.startswith("https://") else None
    try:
        with urllib.request.urlopen(req, timeout=timeout, context=ctx) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
            return json.loads(raw) if raw.strip() else {}
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")[:240]
        raise RuntimeError(f"HTTP {exc.code}: {detail}") from exc


def get_fw_public_config(saved: dict[str, Any]) -> dict[str, Any]:
    f = (saved or {}).get("routerFirewall") or {}
    return {
        "enabled": bool(f.get("enabled", False)),
        "platform": str(f.get("platform") or "openwrt"),  # openwrt | opnsense | pfsense | vyos
        "host": str(f.get("host") or ""),
        "port": int(f.get("port") or 443),
        "https": bool(f.get("https", True)),
        "username": str(f.get("username") or ""),
        "hasSecret": bool(f.get("secret") or f.get("password")),
        "verifySsl": bool(f.get("verifySsl", False)),
    }


def save_fw_config(saved: dict[str, Any], body: dict[str, Any]) -> dict[str, Any]:
    f = dict((saved or {}).get("routerFirewall") or {})
    if "enabled" in body:
        f["enabled"] = bool(body.get("enabled"))
    for k in ("platform", "host", "username"):
        if k in body and isinstance(body[k], str):
            f[k] = body[k].strip()
    if f.get("platform") not in ("openwrt", "opnsense", "pfsense", "vyos"):
        f["platform"] = "openwrt"
    if "port" in body and body["port"]:
        f["port"] = max(1, min(65535, int(body["port"])))
    if "https" in body:
        f["https"] = bool(body["https"])
    if "verifySsl" in body:
        f["verifySsl"] = bool(body["verifySsl"])
    sec = str(body.get("secret") or body.get("password") or "").strip()
    if sec:
        f["secret"] = sec
    saved["routerFirewall"] = f
    return get_fw_public_config(saved)


def _base_url(cfg: dict[str, Any]) -> str:
    host = str(cfg.get("host") or "").strip()
    if not host:
        raise ValueError("Host / IP is required")
    if host.startswith("http://") or host.startswith("https://"):
        return host.rstrip("/")
    host = url_host(host)
    scheme = "https" if cfg.get("https", True) else "http"
    port = int(cfg.get("port") or (443 if scheme == "https" else 80))
    if (scheme == "https" and port == 443) or (scheme == "http" and port == 80):
        return f"{scheme}://{host}"
    return f"{scheme}://{host}:{port}"


def _poll_openwrt(base: str, user: str, secret: str, verify: bool) -> dict[str, Any]:
    ubus_url = f"{base}/ubus"

    def ubus_call(sid: str, obj: str, method: str, params: dict[str, Any] | None = None) -> Any:
        payload = json.dumps({
            "jsonrpc": "2.0",
            "id": 1,
            "method": "call",
            "params": [sid, obj, method, params or {}],
        }).encode("utf-8")
        res = _http_req(ubus_url, method="POST", headers={"Content-Type": "application/json"}, body=payload, verify_ssl=verify)
        r = res.get("result")
        if isinstance(r, list) and len(r) >= 2 and r[0] == 0:
            return r[1]
        if isinstance(r, list) and r and r[0] != 0:
            raise RuntimeError(f"OpenWrt ubus {obj}.{method} error code {r[0]}")
        return {}

    login = ubus_call("00000000000000000000000000000000", "session", "login", {"username": user or "root", "password": secret})
    sid = str(login.get("ubus_rpc_session") or "")
    if not sid:
        raise RuntimeError("OpenWrt ubus login failed (check username/password & uhttpd-mod-ubus)")

    board = ubus_call(sid, "system", "board") or {}
    info = ubus_call(sid, "system", "info") or {}
    ifaces_raw = {}
    try:
        ifaces_raw = ubus_call(sid, "network.interface", "dump") or {}
    except Exception:
        pass
    ifaces = []
    for it in (ifaces_raw.get("interface") or [])[:16]:
        ips = [a.get("address") for a in (it.get("ipv4-address") or []) if a.get("address")]
        ifaces.append({
            "name": it.get("interface") or it.get("l3_device") or "?",
            "up": bool(it.get("up")),
            "proto": it.get("proto") or "",
            "ip": ips[0] if ips else "",
        })
    clients = []
    try:
        leases_raw = ubus_call(sid, "luci-rpc", "getDHCPLeases") or {}
        for row in (leases_raw.get("dhcp_leases") or [])[:256]:
            if not isinstance(row, dict):
                continue
            mac = str(row.get("macaddr") or "").strip().upper()
            ip = str(row.get("ipaddr") or "").strip()
            if mac or ip:
                clients.append({"mac": mac, "ip": ip, "name": str(row.get("hostname") or ip or mac).strip()[:80], "online": False})  # a lease outlives the visit
    except Exception:
        pass
    mem = info.get("memory") or {}
    mem_pct = round(100.0 * (1.0 - (mem.get("available", mem.get("free", 0)) / max(1, mem.get("total", 1)))), 1) if mem else None
    rel = board.get("release") or {}
    return {
        "ok": True,
        "platform": "openwrt",
        "hostname": board.get("hostname") or "OpenWrt",
        "model": board.get("model") or board.get("board_name") or "OpenWrt",
        "version": rel.get("description") or rel.get("version") or "",
        "uptimeSec": int(info.get("uptime") or 0),
        "load": [round(x / 65536.0, 2) for x in (info.get("load") or [])[:3]],
        "memPct": mem_pct,
        "interfaces": ifaces,
        "clients": clients,
    }


def _poll_opnsense(base: str, key: str, secret: str, verify: bool) -> dict[str, Any]:
    if not key or not secret:
        raise ValueError("OPNsense API Key (username) and API Secret (password) are required")
    auth = base64.b64encode(f"{key}:{secret}".encode("utf-8")).decode("ascii")
    hdrs = {"Authorization": f"Basic {auth}", "Accept": "application/json"}
    fw = _http_req(f"{base}/api/core/firmware/status", headers=hdrs, verify_ssl=verify)
    ifaces = []
    try:
        st = _http_req(f"{base}/api/diagnostics/interface/getInterfaceStatistics", headers=hdrs, verify_ssl=verify)
        for name, d in list((st.get("statistics") or {}).items())[:16]:
            ifaces.append({
                "name": name,
                "up": None,  # the statistics do not say
                "proto": d.get("network") or "",
                "ip": d.get("address") or "",
            })
    except Exception:
        pass
    gateways = []
    try:
        gw = _http_req(f"{base}/api/routes/gateway/status", headers=hdrs, verify_ssl=verify)
        for g in (gw.get("items") or [])[:8]:
            gateways.append({"name": g.get("name"), "status": g.get("status_translated") or g.get("status"), "delay": g.get("delay")})
    except Exception:
        pass
    return {
        "ok": True,
        "platform": "opnsense",
        "hostname": fw.get("product", {}).get("product_name") or "OPNsense",
        "model": "OPNsense Firewall",
        "version": fw.get("product_version") or fw.get("product", {}).get("product_version") or "",
        "updatesAvailable": bool(fw.get("upgrade_packages") or fw.get("new_packages")),
        "interfaces": ifaces,
        "gateways": gateways,
    }


def _poll_pfsense(base: str, user: str, secret: str, verify: bool) -> dict[str, Any]:
    if not secret:
        raise ValueError("pfSense API Key (or Bearer token) is required")
    hdrs = {"X-API-Key": secret, "Authorization": f"Bearer {secret}", "Accept": "application/json"}
    if user:
        hdrs["Authorization"] = f"{user} {secret}" if " " not in user else f"Bearer {secret}"
    sys_info = {}
    for ep in ("/api/v2/status/system", "/api/v1/status/system"):
        try:
            sys_info = _http_req(f"{base}{ep}", headers=hdrs, verify_ssl=verify)
            break
        except Exception:
            continue
    data = sys_info.get("data") if isinstance(sys_info.get("data"), dict) else sys_info
    if not data:
        raise RuntimeError("pfSense REST API did not respond on /api/v2/status/system or /api/v1/status/system")
    ifaces = []
    for ep in ("/api/v2/status/interfaces", "/api/v1/status/interface"):
        try:
            ir = _http_req(f"{base}{ep}", headers=hdrs, verify_ssl=verify)
            items = ir.get("data") if isinstance(ir.get("data"), list) else []
            for it in items[:16]:
                ifaces.append({
                    "name": it.get("descr") or it.get("name") or it.get("if") or "?",
                    "up": str(it.get("status") or "").lower() in ("up", "active", "associated"),
                    "ip": it.get("ipaddr") or "",
                })
            break
        except Exception:
            continue
    clients = []
    for ep in ("/api/v2/status/dhcp_server/leases", "/api/v1/services/dhcpd/lease"):
        try:
            lr = _http_req(f"{base}{ep}", headers=hdrs, verify_ssl=verify)
            items = lr.get("data") if isinstance(lr.get("data"), list) else []
            for it in items[:256]:
                if not isinstance(it, dict):
                    continue
                mac = str(it.get("mac") or "").strip().upper()
                ip = str(it.get("ip") or "").strip()
                if not mac and not ip:
                    continue
                online = str(it.get("online_status") or it.get("online") or "").lower() in ("online", "active/online", "true", "1")
                clients.append({"mac": mac, "ip": ip, "name": str(it.get("hostname") or it.get("descr") or ip or mac).strip()[:80], "online": online})
            break
        except Exception:
            continue
    return {
        "ok": True,
        "platform": "pfsense",
        "hostname": data.get("hostname") or "pfSense",
        "model": data.get("platform") or "pfSense Firewall",
        "version": data.get("version") or data.get("os_version") or "",
        "cpuPct": data.get("cpu_usage"),
        "memPct": data.get("mem_usage"),
        "uptime": data.get("uptime") or "",
        "interfaces": ifaces,
        "clients": clients,
    }


def _vyos_clients(vyos_op: Any) -> list[dict[str, Any]]:
    """The leases of its DHCP server, and who is in its ARP table: a lease outlives the visit, and a fixed address has none.
    Only private addresses: the other neighbours are on the internet side."""
    found: dict[str, dict[str, Any]] = {}
    for path in (["dhcp", "server", "leases"], ["arp"]):
        try:
            text = str(vyos_op(path) or "")
        except Exception:
            continue  # no DHCP server, or an older version without this command
        columns: list[tuple[int, int]] = []
        head: list[str] = []
        previous = ""
        for line in text.splitlines():
            dashes = [(m.start(), m.end()) for m in re.finditer(r"-+", line)] if re.fullmatch(r"[-\s]*--[-\s]*", line) else []
            if dashes:  # the line under the headings shows where each column begins
                columns = [(a, dashes[i + 1][0] if i + 1 < len(dashes) else 10_000) for i, (a, _) in enumerate(dashes)]
                head = [previous[a:b].strip().lower() for a, b in columns]
            elif columns and line.strip():
                row = dict(zip(head, (line[a:b].strip() for a, b in columns)))
                ip = row.get("ip address") or row.get("address") or ""
                mac = (row.get("mac address") or row.get("hardware address") or row.get("link layer address") or "").upper()
                try:
                    if not re.fullmatch(r"(?:[0-9A-F]{2}:){5}[0-9A-F]{2}", mac) or not ipaddress.ip_address(ip).is_private:
                        continue
                except ValueError:
                    continue
                one = found.setdefault(mac, {"mac": mac, "ip": ip, "name": "", "online": False})
                if path == ["arp"]:
                    one["online"] = one["online"] or "REACHABLE" in row.get("state", "").upper()
                elif row.get("hostname", "-") != "-":
                    one["name"] = row["hostname"][:80]
            previous = line
    return list(found.values())[:256]


def _poll_vyos(base: str, api_key: str, verify: bool) -> dict[str, Any]:
    if not api_key:
        raise ValueError("VyOS HTTP API key is required")

    def vyos_op(path: list[str]) -> Any:
        form = urllib.parse.urlencode({
            "data": json.dumps({"op": "show", "path": path}),
            "key": api_key,
        }).encode("utf-8")
        res = _http_req(
            f"{base}/show",
            method="POST",
            headers={"Content-Type": "application/x-www-form-urlencoded", "Accept": "application/json"},
            body=form,
            verify_ssl=verify,
        )
        if not res.get("success", True):
            raise RuntimeError(str(res.get("error") or "VyOS API error"))
        return res.get("data")

    ver_txt = str(vyos_op(["version"]) or "")
    version = ""
    for line in ver_txt.splitlines():
        if "Version:" in line:
            version = line.split("Version:", 1)[1].strip()
            break
    ifaces = []
    try:
        if_txt = str(vyos_op(["interfaces"]) or "")
        for line in if_txt.splitlines():
            parts = line.split()
            if len(parts) >= 3 and parts[0] not in ("Codes:", "Interface", "---------"):
                ifaces.append({"name": parts[0], "ip": parts[1] if parts[1] != "-" else "", "up": "u/u" in line.lower()})
    except Exception:
        pass
    return {
        "ok": True,
        "clients": _vyos_clients(vyos_op),
        "platform": "vyos",
        "hostname": "VyOS",
        "model": "VyOS Router",
        "version": version or ver_txt.splitlines()[0][:60] if ver_txt else "VyOS",
        "interfaces": ifaces[:16],
    }


def fetch_fw_status(saved: dict[str, Any], override: dict[str, Any] | None = None) -> dict[str, Any]:
    cfg = dict((saved or {}).get("routerFirewall") or {})
    if override:
        for k in ("platform", "host", "port", "https", "username", "verifySsl"):
            if k in override and override[k] is not None and override[k] != "":
                cfg[k] = override[k]
        if override.get("secret") or override.get("password"):
            cfg["secret"] = str(override.get("secret") or override.get("password")).strip()
    enabled = bool(cfg.get("enabled", False)) if not override else True
    if not enabled:
        return {"ok": True, "enabled": False, "configured": False}
    if not cfg.get("host"):
        return {"ok": True, "enabled": True, "configured": False, "error_key": "rosHostRequired", "error": "Host / IP is required"}

    base = _base_url(cfg)
    plat = str(cfg.get("platform") or "openwrt").lower()
    user = str(cfg.get("username") or "").strip()
    from z9_secret_refs import resolve_secret
    sec = resolve_secret(str(cfg.get("secret") or cfg.get("password") or ""))
    verify = bool(cfg.get("verifySsl", False))

    if plat == "openwrt":
        res = _poll_openwrt(base, user, sec, verify)
    elif plat == "opnsense":
        res = _poll_opnsense(base, user, sec, verify)
    elif plat == "pfsense":
        res = _poll_pfsense(base, user, sec, verify)
    elif plat == "vyos":
        res = _poll_vyos(base, sec, verify)
    else:
        raise ValueError(f"Unsupported platform: {plat}")
    res["enabled"] = True
    res["configured"] = True
    return res


# ── Feature router handlers (/api/v38/fw/*) ──────────────────────────────────

def _route_fw_config_get(req: Any) -> None:
    req.send(200, {"ok": True, "config": get_fw_public_config(req.settings())})


def _route_fw_status(req: Any) -> None:
    try:
        req.send(200, fetch_fw_status(req.settings()))
    except Exception as exc:
        name = str((req.settings().get("routerFirewall") or {}).get("platform") or "openwrt")
        req.send(200, {"enabled": True, "configured": True, **service_failed(name, exc)})


def _route_fw_config_post(req: Any) -> None:
    body = req.body(allow_empty=False)
    pub = req.update_settings(lambda cur: save_fw_config(cur, body))
    req.send(200, {"ok": True, "config": pub})


def _route_fw_test(req: Any) -> None:
    body = req.body(allow_empty=True)
    body = body if isinstance(body, dict) and body else None
    try:
        req.send(200, fetch_fw_status(req.settings(), body))
    except Exception as exc:
        req.send(502, service_failed(str((body or {}).get("platform") or "openwrt"), exc))


ROUTES = [
    ("GET",  "/api/v38/fw/config", _route_fw_config_get,  None),
    ("GET",  "/api/v38/fw/status", _route_fw_status,      None),
    ("POST", "/api/v38/fw/config", _route_fw_config_post, None),
    ("POST", "/api/v38/fw/test",   _route_fw_test,        None),
]
