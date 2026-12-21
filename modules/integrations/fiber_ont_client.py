"""
Z9 Control Center — Fiber ONT & Residential Fiber Gateway Client

Zero-dependency telemetry & optical status prober supporting:
  - Inteno EG300AC / EG400AC (IOPSYS / OpenWrt `/ubus` JSON-RPC API)
  - Inteno FG101 (IOPSYS / HTTP / SNMP)
  - Huawei OptiXstar HN8012Ts-20 & HG8012Hv6 (HTTP/CGI optical status + SNMP fallback)
  - Genexis FiberTwist FT-XGS2120 (HTTP status + SNMP fallback)
  - Alcatel-Lucent / Nokia GPON & XGS-PON ONTs (HTTP/CGI status + SNMP fallback)
"""
from __future__ import annotations

import ipaddress
import json
import re
import ssl
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Any

HOSTNAME_RE = re.compile(r"^[A-Za-z0-9](?:[A-Za-z0-9.-]{0,251}[A-Za-z0-9])?$")

SUPPORTED_MODELS = {
    "auto": "Auto-Detect Fiber ONT / Gateway",
    "inteno_eg300ac": "Inteno EG300AC (IOPSYS /ubus)",
    "inteno_eg400ac": "Inteno EG400AC (IOPSYS /ubus)",
    "inteno_fg101": "Inteno FG101 (Fiber ONT)",
    "huawei_hn8012ts": "Huawei OptiXstar HN8012Ts-20 (XGS-PON)",
    "huawei_hg8012hv6": "Huawei OptiXstar HG8012Hv6 (GPON)",
    "genexis_xgs2120": "Genexis FiberTwist FT-XGS2120 (XGS-PON)",
    "alcatel_nokia": "Alcatel-Lucent / Nokia ONT (GPON / XGS-PON)",
    "google_wifi": "Google Wifi / Nest Wifi (Local /api/v1/status)",
    "huawei_hilink": "Huawei 4G / 5G HiLink Router (B535 / B818 / CPE Pro)",
    "airlink_os": "Sierra Wireless AirLink OS (EX400 / RX55 / XR60 / XR80 / XR90)",
    "zyxel_ee3110": "Zyxel EE3110 / EE4600 / ZyOS DAL (EE / EX / DX / NR)",
    "tplink_deco": "TP-Link Deco Mesh (BE85 / X60 / X20 / XE75)",
    "technicolor_docsis": "Technicolor CGA2121 / TC7230 (DOCSIS)",
    "arris_docsis": "ARRIS TG2492S / TG3442 (DOCSIS)",
    "telewell_vdsl": "Telewell EAV-510 (VDSL2 / Fiber)",
    "huawei_k572": "Huawei K572 / Wi-Fi 7 Mesh Router",
}


def _ssl_ctx(verify: bool = False) -> ssl.SSLContext:
    if verify:
        return ssl.create_default_context()
    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE
    return ctx


def validate_fiber_host(raw: Any) -> str:
    host = str(raw or "").strip()
    if not host:
        raise ValueError("Fiber ONT / Gateway host or IP is required")
    if any(ch.isspace() for ch in host) or any(ch in host for ch in ("/", "?", "#", "@", "\\", ":")):
        raise ValueError("Host must be an IPv4 address or hostname (without http:// or port)")
    try:
        ipaddress.IPv4Address(host)
        return host
    except ValueError:
        pass
    if not HOSTNAME_RE.match(host) or ".." in host:
        raise ValueError("Invalid host or IPv4 address")
    return host


def _http_req(
    url: str,
    *,
    method: str = "GET",
    headers: dict[str, str] | None = None,
    body: bytes | None = None,
    timeout: float = 6.0,
) -> tuple[int, str, dict[str, str]]:
    req = urllib.request.Request(url, data=body, method=method, headers=headers or {})
    ctx = _ssl_ctx(False) if url.startswith("https://") else None
    with urllib.request.urlopen(req, timeout=timeout, context=ctx) as resp:
        text = resp.read().decode("utf-8", errors="replace")
        hdrs = {k.lower(): v for k, v in resp.headers.items()}
        return int(resp.status), text, hdrs


def _to_float(val: Any) -> float | None:
    if val is None or isinstance(val, bool) or val == "":
        return None
    m = re.search(r"-?\d+(?:\.\d+)?", str(val))
    if not m:
        return None
    try:
        return round(float(m.group(0)), 2)
    except Exception:
        return None


def _to_int(val: Any) -> int | None:
    f = _to_float(val)
    return int(round(f)) if f is not None else None


def _parse_optical_from_html(html: str) -> dict[str, Any]:
    """Extract optical Rx/Tx dBm, temp, voltage, bias, and PON state from Huawei / Nokia / Genexis HTML/JS."""
    out: dict[str, Any] = {}
    if not html:
        return out

    # Huawei OptiXstar / EchoLife JS array: new stOpticInfo("...","txPower","rxPower","voltage","bias","temp",...)
    m_hw = re.search(
        r"stOpticInfo\s*\(\s*[^,]+,\s*['\"]([^'\"]*)['\"]\s*,\s*['\"]([^'\"]*)['\"]\s*,\s*['\"]([^'\"]*)['\"]\s*,\s*['\"]([^'\"]*)['\"]\s*,\s*['\"]([^'\"]*)['\"]",
        html,
        re.IGNORECASE,
    )
    if m_hw:
        out["txDbm"] = _to_float(m_hw.group(1))
        out["rxDbm"] = _to_float(m_hw.group(2))
        out["voltageV"] = _to_float(m_hw.group(3))
        out["biasMa"] = _to_float(m_hw.group(4))
        out["tempC"] = _to_float(m_hw.group(5))

    # Generic key-value / table patterns
    if out.get("rxDbm") is None:
        m = re.search(r"(?:rx[\s_-]*optical[\s_-]*power|receive[\s_-]*power|rx[\s_-]*power|optical[\s_-]*rx)[^0-9\-]{0,30}(-?\d+(?:\.\d+)?)\s*(?:dBm)?", html, re.I)
        if m:
            out["rxDbm"] = _to_float(m.group(1))
    if out.get("txDbm") is None:
        m = re.search(r"(?:tx[\s_-]*optical[\s_-]*power|transmit[\s_-]*power|tx[\s_-]*power|optical[\s_-]*tx)[^0-9\-]{0,30}(-?\d+(?:\.\d+)?)\s*(?:dBm)?", html, re.I)
        if m:
            out["txDbm"] = _to_float(m.group(1))
    if out.get("tempC") is None:
        m = re.search(r"(?:optic(?:al)?[\s_-]*temp(?:erature)?|transceiver[\s_-]*temp|temperature)[^0-9\-]{0,25}(-?\d+(?:\.\d+)?)\s*(?:°?C)?", html, re.I)
        if m:
            v = _to_float(m.group(1))
            if v is not None and -20 <= v <= 110:
                out["tempC"] = v
    if out.get("voltageV") is None:
        m = re.search(r"(?:supply[\s_-]*voltage|voltage)[^0-9]{0,20}(\d+(?:\.\d+)?)\s*(?:m?V)", html, re.I)
        if m:
            v = _to_float(m.group(1))
            if v is not None:
                out["voltageV"] = round(v / 1000.0, 2) if v > 100 else v

    # PON / Link state
    if re.search(r"\b(?:O5|Operation\s*State|Associated|Registered|Link\s*Up|Connected)\b", html, re.I):
        out["ponState"] = "O5 (Operational)"
    elif re.search(r"\b(?:O1|LOS|Link\s*Down|Disconnected|Offline)\b", html, re.I):
        out["ponState"] = "Down / LOS"

    # Model / Firmware hints
    m_mod = re.search(r"(HN8012Ts-20|HG8012Hv6|FT-XGS2120|EG300AC|EG400AC|FG101|I-010G[A-Z-]*|G-010G[A-Z-]*|XS-010X[A-Z-]*|G-240G[A-Z-]*)", html, re.I)
    if m_mod:
        out["detectedModel"] = m_mod.group(1)

    return out


# ── 1. Inteno EG300AC / EG400AC (IOPSYS / OpenWrt /ubus JSON-RPC) ───────────

def _ubus_call(base_url: str, sid: str, obj: str, method: str, params: dict[str, Any] | None = None, req_id: int = 1) -> dict[str, Any]:
    payload = {
        "jsonrpc": "2.0",
        "id": req_id,
        "method": "call",
        "params": [sid, obj, method, params or {}],
    }
    _, raw, _ = _http_req(
        f"{base_url}/ubus",
        method="POST",
        headers={"Content-Type": "application/json", "Accept": "application/json"},
        body=json.dumps(payload).encode("utf-8"),
        timeout=6.0,
    )
    data = json.loads(raw)
    res = data.get("result")
    if isinstance(res, list) and len(res) >= 2 and isinstance(res[1], dict):
        return res[1]
    return {}


def probe_inteno_iopsys(base_url: str, user: str, password: str, model_hint: str) -> dict[str, Any]:
    u = (user or "user").strip()
    p = (password or "").strip()
    login_res = _ubus_call(
        base_url,
        "00000000000000000000000000000000",
        "session",
        "login",
        {"username": u, "password": p},
        req_id=1,
    )
    sid = str(login_res.get("ubus_rpc_session") or "").strip()
    if not sid:
        raise RuntimeError("Inteno IOPSYS /ubus login failed (check username/password)")

    sys_info = {}
    board_info = {}
    ports_info = {}
    wan_info = {}
    sfp_info = {}

    for obj, meth in (("router.system", "info"), ("system", "info")):
        try:
            r = _ubus_call(base_url, sid, obj, meth, req_id=2)
            if r:
                sys_info = r
                break
        except Exception:
            pass

    for obj, meth in (("system", "board"), ("router.system", "board")):
        try:
            r = _ubus_call(base_url, sid, obj, meth, req_id=3)
            if r:
                board_info = r
                break
        except Exception:
            pass

    for obj, meth in (("router.ports", "status"), ("ethernet", "status")):
        try:
            r = _ubus_call(base_url, sid, obj, meth, req_id=4)
            if r:
                ports_info = r
                break
        except Exception:
            pass

    try:
        wan_info = _ubus_call(base_url, sid, "network.interface.wan", "status", req_id=5)
    except Exception:
        pass

    for obj, meth in (("sfp.ddm", "get"), ("sfp", "get"), ("optical", "get")):
        try:
            r = _ubus_call(base_url, sid, obj, meth, req_id=6)
            if r:
                sfp_info = r
                break
        except Exception:
            pass

    sys_sub = sys_info.get("system") if isinstance(sys_info.get("system"), dict) else sys_info
    model = (
        str(sys_sub.get("hardware") or sys_sub.get("model") or board_info.get("model") or board_info.get("board_name") or "").strip()
        or SUPPORTED_MODELS.get(model_hint, "Inteno IOPSYS Gateway")
    )
    firmware = str(
        sys_sub.get("firmware")
        or (board_info.get("release") or {}).get("version")
        or board_info.get("kernel")
        or ""
    ).strip()
    uptime = _to_int(sys_sub.get("uptime") or sys_info.get("uptime")) or 0

    wan_ip = ""
    if isinstance(wan_info.get("ipv4-address"), list) and wan_info["ipv4-address"]:
        wan_ip = str(wan_info["ipv4-address"][0].get("address") or "")

    ports: list[dict[str, Any]] = []
    if isinstance(ports_info, dict):
        for k, v in ports_info.items():
            if isinstance(v, dict):
                ports.append(
                    {
                        "name": str(v.get("name") or k),
                        "up": bool(v.get("link") or v.get("up") or str(v.get("status", "")).lower() == "up"),
                        "speed": str(v.get("speed") or ""),
                    }
                )

    rx_dbm = _to_float(sfp_info.get("rx_power") or sfp_info.get("rx_power_dbm") or sfp_info.get("rx"))
    tx_dbm = _to_float(sfp_info.get("tx_power") or sfp_info.get("tx_power_dbm") or sfp_info.get("tx"))
    temp_c = _to_float(sfp_info.get("temperature") or sfp_info.get("temp"))

    return {
        "ok": True,
        "protocol": "iopsys-ubus",
        "vendor": "Inteno",
        "model": model,
        "firmware": firmware,
        "uptimeSec": uptime,
        "ponState": "Up" if (wan_info.get("up") or any(pt["up"] for pt in ports)) else "Online",
        "wanIp": wan_ip,
        "rxDbm": rx_dbm,
        "txDbm": tx_dbm,
        "tempC": temp_c,
        "ports": ports[:12],
    }


# ── 2. Generic SNMP Fallback (works across Huawei, Genexis, Inteno, Nokia) ──

def _probe_snmp_fallback(host: str, community: str) -> dict[str, Any]:
    try:
        from snmp_client import poll_device_snmp
    except Exception:
        return {}
    try:
        res = poll_device_snmp(host, community=community or "public")
        if res and res.get("ok"):
            ifaces = res.get("interfaces") or []
            if_up = sum(1 for i in ifaces if isinstance(i, dict) and str(i.get("operStatus") or "").lower() in ("up", "1"))
            return {
                "ok": True,
                "protocol": "snmp",
                "model": str(res.get("sysDescr") or res.get("sysName") or "")[:90],
                "uptimeSec": int(res.get("uptimeSec") or 0),
                "ponState": f"SNMP Up ({if_up}/{len(ifaces)} ports)",
                "portsUp": if_up,
                "portsTotal": len(ifaces),
            }
    except Exception:
        pass
    return {}


# ── 3. HTTP / CGI Optical Probers (Huawei OptiXstar, Genexis, Nokia/Alcatel) ─

def _probe_http_ont(base_url: str, model_key: str, paths: list[str], vendor_label: str) -> dict[str, Any]:
    merged: dict[str, Any] = {}
    reachable = False
    last_err = ""
    for p in paths:
        try:
            code, html, _ = _http_req(f"{base_url}{p}", timeout=5.0)
            if 200 <= code < 400:
                reachable = True
                parsed = _parse_optical_from_html(html)
                for k, v in parsed.items():
                    if v is not None and k not in merged:
                        merged[k] = v
                if merged.get("rxDbm") is not None and merged.get("txDbm") is not None:
                    break
        except Exception as e:
            last_err = str(e)
            continue

    if not reachable:
        raise RuntimeError(last_err or f"{vendor_label} HTTP endpoint unreachable at {base_url}")

    return {
        "ok": True,
        "protocol": "http-ont",
        "vendor": vendor_label,
        "model": merged.get("detectedModel") or SUPPORTED_MODELS.get(model_key, vendor_label),
        "firmware": "",
        "uptimeSec": 0,
        "ponState": merged.get("ponState") or "Reachable (HTTP)",
        "rxDbm": merged.get("rxDbm"),
        "txDbm": merged.get("txDbm"),
        "tempC": merged.get("tempC"),
        "voltageV": merged.get("voltageV"),
        "biasMa": merged.get("biasMa"),
        "ports": [],
    }


# ── 2b. Google Wifi / Nest Wifi Local API (/api/v1/status) ──────────────────

def probe_google_wifi(base_url: str, host: str) -> dict[str, Any]:
    """Query Google Wifi / Nest Wifi local status API (olssonm/google-wifi-api)."""
    _, raw, _ = _http_req(
        f"{base_url}/api/v1/status",
        method="GET",
        headers={"Accept": "application/json"},
        timeout=5.0,
    )
    data = json.loads(raw)
    if not isinstance(data, dict) or not any(k in data for k in ("system", "wan", "software")):
        raise RuntimeError("Unexpected Google Wifi /api/v1/status response")
    sys_d = data.get("system") or {}
    sw_d = data.get("software") or {}
    wan_d = data.get("wan") or {}
    dns_d = data.get("dns") or {}
    model_id = str(sys_d.get("modelId") or sys_d.get("hardwareId") or "Google Wifi")
    role = str(sys_d.get("groupRole") or "root")
    online = bool(wan_d.get("online", True))
    return {
        "ok": True,
        "protocol": "google-wifi-v1",
        "vendor": "Google / Nest Wifi",
        "model": f"Google / Nest Wifi ({model_id}, {role})",
        "firmware": str(sw_d.get("softwareVersion") or ""),
        "uptimeSec": _to_int(sys_d.get("uptime")) or 0,
        "ponState": "WAN Online" if online else "WAN Offline",
        "wanIp": str(wan_d.get("localIpAddress") or ""),
        "gatewayIp": str(wan_d.get("gatewayIpAddress") or ""),
        "ethernetLink": bool(wan_d.get("ethernetLink", False)),
        "dnsMode": str(dns_d.get("mode") or ""),
        "groupRole": role,
        "host": host,
        "modelKey": "google_wifi",
        "ports": [],
    }


# ── 2c. Sierra Wireless AirLink OS REST API (EX400 / RX55 / XR60/80/90) ─────

def probe_airlink_os(base_url: str, host: str, user: str, password: str) -> dict[str, Any]:
    """Query Sierra Wireless / Semtech AirLink OS REST API (/api/v1/login + /api/v1/db/get or /api/v1/system)."""
    u = (user or "admin").strip()
    p = (password or "").strip()
    headers = {"Accept": "application/json", "Content-Type": "application/json"}
    token = ""
    cookie = ""

    # Try AirLink OS /api/v1/login (token or session cookie)
    if p:
        login_body = json.dumps({"username": u, "password": p}).encode("utf-8")
        for lp in ("/api/v1/login", "/api/v1/auth/login"):
            try:
                _, raw, hdrs = _http_req(f"{base_url}{lp}", method="POST", headers=headers, body=login_body, timeout=6.0)
                if hdrs.get("set-cookie"):
                    cookie = hdrs["set-cookie"].split(";", 1)[0]
                if raw.strip():
                    lj = json.loads(raw)
                    token = str(lj.get("token") or lj.get("access_token") or lj.get("jwt") or "")
                break
            except Exception:
                continue

    auth_hdrs = {"Accept": "application/json"}
    if token:
        auth_hdrs["Authorization"] = f"Bearer {token}"
    if cookie:
        auth_hdrs["Cookie"] = cookie

    def _al_get(path: str) -> dict[str, Any]:
        try:
            _, raw, _ = _http_req(f"{base_url}{path}", method="GET", headers=auth_hdrs, timeout=6.0)
            j = json.loads(raw) if raw.strip() else {}
            return j if isinstance(j, dict) else {"data": j}
        except Exception:
            return {}

    sys_d = _al_get("/api/v1/system") or _al_get("/api/v1/system/info") or _al_get("/api/v1/db/get?id=system")
    cell_d = _al_get("/api/v1/cellular") or _al_get("/api/v1/cellular/status") or _al_get("/api/v1/db/get?id=cellular")
    net_d = _al_get("/api/v1/network/interfaces") or _al_get("/api/v1/interfaces")

    if not sys_d and not cell_d and not net_d:
        raise RuntimeError(f"AirLink OS REST API did not respond at {base_url}/api/v1 (check HTTPS, port, and credentials)")

    model = str(sys_d.get("model") or sys_d.get("product") or sys_d.get("deviceModel") or "AirLink OS Gateway")
    fw = str(sys_d.get("firmware") or sys_d.get("version") or sys_d.get("osVersion") or "")
    uptime = _to_int(sys_d.get("uptime") or sys_d.get("uptimeSeconds")) or 0
    temp_c = _to_float(sys_d.get("temperature") or cell_d.get("temperature"))
    rsrp = _to_float(cell_d.get("rsrp") or cell_d.get("rssi"))
    sinr = _to_float(cell_d.get("sinr"))
    carrier = str(cell_d.get("carrier") or cell_d.get("operator") or cell_d.get("network") or "")
    tech = str(cell_d.get("technology") or cell_d.get("radioTechnology") or "")
    wan_ip = str(cell_d.get("ipAddress") or cell_d.get("ipv4") or "")

    state_parts = [x for x in (carrier, tech, f"SINR {sinr} dB" if sinr is not None else "") if x]
    return {
        "ok": True,
        "protocol": "airlink-os-v1",
        "vendor": "Sierra Wireless AirLink",
        "model": model,
        "firmware": fw,
        "uptimeSec": uptime,
        "ponState": " · ".join(state_parts) or "Connected (AirLink OS)",
        "wanIp": wan_ip,
        "rxDbm": rsrp,
        "tempC": temp_c,
        "host": host,
        "modelKey": "airlink_os",
        "ports": [],
    }


# ── 2d. Zyxel EE3110 BE5000 / ZyOS DAL REST API (/UserLogin + /cgi-bin/DAL) ─

def probe_zyxel_dal(base_url: str, host: str, user: str, password: str) -> dict[str, Any]:
    """Query Zyxel EE3110 BE5000 / EX / DX / NR gateways via ZyOS DAL JSON API."""
    import base64
    u = (user or "admin").strip()
    p = (password or "").strip()
    cookie = ""
    session_key = ""

    if p:
        pw_b64 = base64.b64encode(p.encode("utf-8")).decode("ascii")
        login_payload = json.dumps({
            "Input_Account": u,
            "Input_Passwd": pw_b64,
            "currLang": "en",
            "RememberPassword": 0,
            "SHA512_password": False,
        }).encode("utf-8")
        try:
            _, raw, hdrs = _http_req(
                f"{base_url}/UserLogin",
                method="POST",
                headers={"Content-Type": "application/json", "Accept": "application/json"},
                body=login_payload,
                timeout=6.0,
            )
            if hdrs.get("set-cookie"):
                cookie = hdrs["set-cookie"].split(";", 1)[0]
            if raw.strip():
                lj = json.loads(raw)
                session_key = str(lj.get("sessionkey") or "")
        except Exception:
            pass

    hdrs_q: dict[str, str] = {"Accept": "application/json"}
    if cookie:
        hdrs_q["Cookie"] = cookie

    def _dal(oid: str) -> dict[str, Any]:
        qs = f"oid={urllib.parse.quote(oid)}" + (f"&sessionkey={urllib.parse.quote(session_key)}" if session_key else "")
        try:
            _, raw, _ = _http_req(f"{base_url}/cgi-bin/DAL?{qs}", method="GET", headers=hdrs_q, timeout=6.0)
            j = json.loads(raw) if raw.strip() else {}
            if isinstance(j, dict):
                objs = j.get("Object")
                if isinstance(objs, list) and objs and isinstance(objs[0], dict):
                    return objs[0]
                return j
        except Exception:
            pass
        return {}

    st = _dal("status") or _dal("cardpage_status") or _dal("basic_status")
    dev = st.get("DeviceInfo") if isinstance(st.get("DeviceInfo"), dict) else st
    if not dev:
        raise RuntimeError(f"Zyxel ZyOS DAL API did not respond at {base_url}/cgi-bin/DAL (check HTTPS, credentials, or SNMP)")

    model = str(dev.get("ModelName") or dev.get("ProductClass") or "Zyxel EE3110 (BE5000)")
    fw = str(dev.get("SoftwareVersion") or dev.get("FirmwareVersion") or "")
    uptime = _to_int(dev.get("UpTime") or dev.get("Uptime")) or 0
    wan_ip = str(dev.get("WanIP") or dev.get("IPAddress") or "")
    return {
        "ok": True,
        "protocol": "zyxel-dal",
        "vendor": "Zyxel",
        "model": model,
        "firmware": fw,
        "uptimeSec": uptime,
        "ponState": "Online (ZyOS DAL)",
        "wanIp": wan_ip,
        "host": host,
        "modelKey": "zyxel_ee3110",
        "ports": [],
    }


def probe_fiber_ont(cfg: dict[str, Any]) -> dict[str, Any]:
    host = validate_fiber_host(cfg.get("host"))
    use_https = bool(cfg.get("https", False))
    port = int(cfg.get("port") or (443 if use_https else 80))
    model_key = str(cfg.get("model") or "auto").strip().lower()
    user = str(cfg.get("user") or "admin").strip()
    password = str(cfg.get("password") or "").strip()
    community = str(cfg.get("snmpCommunity") or "public").strip()
    base_url = f"{'https' if use_https else 'http'}://{host}:{port}"

    # Google Wifi / Nest Wifi Local API (/api/v1/status)
    if model_key == "google_wifi":
        return probe_google_wifi(base_url, host)

    # Sierra Wireless AirLink OS REST API (EX400 / RX55 / XR60/80/90)
    if model_key == "airlink_os":
        return probe_airlink_os(base_url, host, user, password)

    # Zyxel EE3110 BE5000 / ZyOS DAL
    if model_key == "zyxel_ee3110":
        try:
            return probe_zyxel_dal(base_url, host, user, password)
        except Exception as e:
            sn = _probe_snmp_fallback(host, community)
            if sn:
                sn.update({"host": host, "vendor": "Zyxel", "modelKey": model_key})
                return sn
            raise RuntimeError(str(e)) from e

    # TP-Link Deco Mesh / Technicolor / ARRIS / Telewell / Huawei K572
    if model_key in ("tplink_deco", "technicolor_docsis", "arris_docsis", "telewell_vdsl", "huawei_k572"):
        extra_paths = {
            "tplink_deco": ["/cgi-bin/luci/;stok=/locale?form=lang", "/webpages/index.html", "/"],
            "technicolor_docsis": ["/modals/broadband-modal.lp", "/status.lp", "/"],
            "arris_docsis": ["/cgi-bin/status_cgi", "/cmconnectionstatus.html", "/"],
            "telewell_vdsl": ["/status.htm", "/cgi-bin/status", "/"],
            "huawei_k572": ["/api/system/deviceinfo", "/api/system/HostInfo", "/"],
        }[model_key]
        vlabel = {
            "tplink_deco": "TP-Link Deco",
            "technicolor_docsis": "Technicolor",
            "arris_docsis": "ARRIS",
            "telewell_vdsl": "Telewell",
            "huawei_k572": "Huawei K572",
        }[model_key]
        try:
            res = _probe_http_ont(base_url, model_key, extra_paths, vlabel)
            res["host"] = host
            res["modelKey"] = model_key
            return res
        except Exception as e:
            sn = _probe_snmp_fallback(host, community)
            if sn:
                sn.update({"host": host, "vendor": vlabel, "modelKey": model_key})
                return sn
            raise RuntimeError(str(e)) from e

    # Huawei 4G / 5G HiLink XML API (hilinkapi / kenshaw/hilink)
    if model_key == "huawei_hilink":
        from lannoc_vendor_clients import probe_huawei_router
        res = probe_huawei_router(host, user, password)
        if not res.get("ok"):
            raise RuntimeError(res.get("error") or "Huawei HiLink probe failed")
        s = res.get("summary") or {}
        sig_parts = [p for p in (
            f"RSRP {s['rsrp']}" if s.get("rsrp") else "",
            f"SINR {s['sinr']}" if s.get("sinr") else "",
            f"5G NR {s['nrRsrp']}" if s.get("nrRsrp") else "",
            f"Band {s['band']}" if s.get("band") else "",
        ) if p]
        return {
            "ok": True,
            "protocol": "huawei-hilink",
            "vendor": "Huawei 4G/5G",
            "model": s.get("model") or "Huawei 4G/5G Router",
            "firmware": s.get("firmware") or "",
            "uptimeSec": int(s.get("uptimeSec") or 0),
            "ponState": " · ".join(p for p in (s.get("operator"), *sig_parts) if p) or "Connected (4G/5G)",
            "rxDbm": _to_float(s.get("rsrp")),
            "host": host,
            "modelKey": "huawei_hilink",
            "ports": [],
        }

    # Inteno EG300AC / EG400AC (IOPSYS /ubus)
    if model_key in ("inteno_eg300ac", "inteno_eg400ac"):
        try:
            res = probe_inteno_iopsys(base_url, user, password, model_key)
            res["host"] = host
            res["modelKey"] = model_key
            return res
        except Exception as e:
            sn = _probe_snmp_fallback(host, community)
            if sn:
                sn.update({"host": host, "vendor": "Inteno", "modelKey": model_key})
                return sn
            raise RuntimeError(str(e)) from e

    # Huawei OptiXstar HN8012Ts-20 / HG8012Hv6
    if model_key in ("huawei_hn8012ts", "huawei_hg8012hv6"):
        try:
            res = _probe_http_ont(
                base_url,
                model_key,
                ["/html/amp/opticinfo/opticinfo.asp", "/html/ssmp/deviceinfo/deviceinfo.asp", "/api/system/deviceinfo", "/"],
                "Huawei OptiXstar",
            )
            res["host"] = host
            res["modelKey"] = model_key
            return res
        except Exception as e:
            sn = _probe_snmp_fallback(host, community)
            if sn:
                sn.update({"host": host, "vendor": "Huawei OptiXstar", "modelKey": model_key})
                return sn
            raise RuntimeError(str(e)) from e

    # Genexis FiberTwist FT-XGS2120
    if model_key == "genexis_xgs2120":
        try:
            res = _probe_http_ont(
                base_url,
                model_key,
                ["/", "/status", "/api/status", "/cgi-bin/status"],
                "Genexis FiberTwist",
            )
            res["host"] = host
            res["modelKey"] = model_key
            return res
        except Exception as e:
            sn = _probe_snmp_fallback(host, community)
            if sn:
                sn.update({"host": host, "vendor": "Genexis FiberTwist", "modelKey": model_key})
                return sn
            raise RuntimeError(str(e)) from e

    # Inteno FG101
    if model_key == "inteno_fg101":
        try:
            res = probe_inteno_iopsys(base_url, user, password, model_key)
            res["host"] = host
            res["modelKey"] = model_key
            return res
        except Exception:
            try:
                res = _probe_http_ont(base_url, model_key, ["/", "/status.cgi", "/cgi-bin/luci"], "Inteno")
                res["host"] = host
                res["modelKey"] = model_key
                return res
            except Exception as e:
                sn = _probe_snmp_fallback(host, community)
                if sn:
                    sn.update({"host": host, "vendor": "Inteno", "modelKey": model_key})
                    return sn
                raise RuntimeError(str(e)) from e

    # Alcatel-Lucent / Nokia ONT
    if model_key == "alcatel_nokia":
        try:
            res = _probe_http_ont(
                base_url,
                model_key,
                ["/optic_status_app.cgi", "/status.cgi", "/device_status.cgi", "/"],
                "Alcatel-Lucent / Nokia",
            )
            res["host"] = host
            res["modelKey"] = model_key
            return res
        except Exception as e:
            sn = _probe_snmp_fallback(host, community)
            if sn:
                sn.update({"host": host, "vendor": "Alcatel-Lucent / Nokia", "modelKey": model_key})
                return sn
            raise RuntimeError(str(e)) from e

    # Auto-detect order: Google Wifi -> IOPSYS /ubus -> HTTP optical -> SNMP
    try:
        return probe_google_wifi(base_url, host)
    except Exception:
        pass
    if password:
        try:
            res = probe_inteno_iopsys(base_url, user, password, "auto")
            res["host"] = host
            res["modelKey"] = "auto"
            return res
        except Exception:
            pass
    try:
        res = _probe_http_ont(
            base_url,
            "auto",
            ["/html/amp/opticinfo/opticinfo.asp", "/optic_status_app.cgi", "/status.cgi", "/"],
            "Fiber ONT",
        )
        res["host"] = host
        res["modelKey"] = "auto"
        return res
    except Exception:
        pass
    sn = _probe_snmp_fallback(host, community)
    if sn:
        sn.update({"host": host, "vendor": "Fiber ONT", "modelKey": "auto"})
        return sn
    raise RuntimeError(f"No supported Fiber ONT / IOPSYS / SNMP endpoint responded at {base_url}")


def get_fiber_public_config(saved: dict[str, Any]) -> dict[str, Any]:
    f = (saved or {}).get("fiberOnt") or {}
    return {
        "enabled": bool(f.get("enabled", False)),
        "model": str(f.get("model") or "auto"),
        "host": str(f.get("host") or "192.168.100.1"),
        "port": int(f.get("port") or 80),
        "https": bool(f.get("https", False)),
        "user": str(f.get("user") or "admin"),
        "hasPassword": bool(f.get("password")),
        "snmpCommunity": str(f.get("snmpCommunity") or "public"),
    }


def save_fiber_config(saved: dict[str, Any], body: dict[str, Any]) -> dict[str, Any]:
    f = dict((saved or {}).get("fiberOnt") or {})
    if "enabled" in body:
        f["enabled"] = bool(body.get("enabled"))
    if "model" in body:
        m = str(body.get("model") or "auto").strip().lower()
        f["model"] = m if m in SUPPORTED_MODELS else "auto"
    if "host" in body:
        f["host"] = str(body.get("host") or "").strip()[:120]
    if "port" in body:
        try:
            p = int(body.get("port") or 80)
            f["port"] = p if 1 <= p <= 65535 else 80
        except Exception:
            f["port"] = 80
    if "https" in body:
        f["https"] = bool(body.get("https"))
    if "user" in body:
        f["user"] = str(body.get("user") or "admin").strip()[:80]
    if body.get("password"):
        f["password"] = str(body.get("password")).strip()
    elif body.get("clearPassword"):
        f["password"] = ""
    if "snmpCommunity" in body:
        f["snmpCommunity"] = str(body.get("snmpCommunity") or "public").strip()[:64]
    saved["fiberOnt"] = f
    return get_fiber_public_config(saved)


def fetch_fiber_overview(saved: dict[str, Any]) -> dict[str, Any]:
    f = (saved or {}).get("fiberOnt") or {}
    if not f.get("enabled"):
        return {"enabled": False, "configured": False}
    if not f.get("host"):
        return {"enabled": True, "configured": False, "error": "Fiber ONT host/IP is not configured"}
    try:
        res = probe_fiber_ont(f)
        res["enabled"] = True
        res["configured"] = True
        res["fetchedAt"] = int(time.time())
        return res
    except Exception as e:
        return {
            "ok": False,
            "enabled": True,
            "configured": True,
            "host": f.get("host"),
            "model": SUPPORTED_MODELS.get(str(f.get("model") or "auto"), "Fiber ONT"),
            "error": str(e),
            "fetchedAt": int(time.time()),
        }


# ── Routes (/api/v32/fiber: ONT overview, settings, test) ──

def _route_fiber_overview(req: Any) -> None:
    req.send(200, fetch_fiber_overview(req.settings()))


def _route_fiber_config_get(req: Any) -> None:
    req.send(200, {"ok": True, "config": get_fiber_public_config(req.settings())})


def _route_fiber_config_post(req: Any) -> None:
    body = req.body(allow_empty=False)
    req.send(200, {"ok": True, "config": req.update_settings(lambda cur: save_fiber_config(cur, body))})


def _route_fiber_test(req: Any) -> None:
    body = req.body(allow_empty=True)
    saved_f = dict(req.settings().get("fiberOnt") or {})
    merged = {
        "model": str(body.get("model") or saved_f.get("model") or "auto").strip(),
        "host": str(body.get("host") or saved_f.get("host") or "").strip(),
        "port": body.get("port") or saved_f.get("port") or 80,
        "https": bool(body.get("https") if "https" in body else saved_f.get("https", False)),
        "user": str(body.get("user") or saved_f.get("user") or "admin").strip(),
        "password": str(body.get("password") or saved_f.get("password") or "").strip(),
        "snmpCommunity": str(body.get("snmpCommunity") or saved_f.get("snmpCommunity") or "public").strip(),
    }
    req.send(200, probe_fiber_ont(merged))


ROUTES = [
    ("GET",  "/api/v32/fiber",         _route_fiber_overview,     None),
    ("GET",  "/api/v32/fiber/config",  _route_fiber_config_get,   None),
    ("POST", "/api/v32/fiber/config",  _route_fiber_config_post,  None),
    ("POST", "/api/v32/fiber/test",    _route_fiber_test,         None),
]
