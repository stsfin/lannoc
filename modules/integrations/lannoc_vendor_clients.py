#!/usr/bin/env python3
"""
Zero-dependency Python 3.12 stdlib clients for additional routers, LTE modems, and IoT APIs:
1. TP-Link Smart Home (local TCP :9999 XOR protocol) & TP-Link Cloud (Kasa JSON-RPC) & Archer C6U
2. Apple HomeKit Accessory Protocol (HAP) local IP/port probe (note: HMHomeManager is iOS/macOS native)
3. Netgear SOAP (:5000 / :80 /soap/server_sa/)
4. Linksys Smart Wi-Fi / JNAP (/JNAP/)
5. Fortinet FortiOS REST API (/api/v2/monitor/...)
6. ZTE Goform / MF286 / CPE (/goform/goform_get_cmd_process & goform_set_cmd_process)
7. Huawei Router / HiLink XML API (/api/webserver/SesTokInfo, /api/monitoring/status, etc.)
"""

from __future__ import annotations

import base64
import hashlib
import http.cookiejar
import json
import re
import socket
import ssl
import struct
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from typing import Any

from lannoc_common import KeyedError, number_between


def _refused() -> dict[str, Any]:
    return {"ok": False, "error_key": "vndErrLogin", "error": "The device refused the sign-in. Check the user name and the password."}


def _nothing() -> dict[str, Any]:
    return {"ok": False, "error_key": "vndErrNoData", "error": "The device answered, but not with this brand's data. Check the brand and the address."}


def _with_port(host: str, port: int, usual: int = 80) -> str:
    """host:port, unless it is the usual port or the address names one already."""
    return host if not port or port == usual or re.search(r":\d+$", host) else f"{host}:{port}"


def _ssl_ctx(verify: bool = False) -> ssl.SSLContext:
    ctx = ssl.create_default_context()
    if not verify:
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE
    return ctx


# ---------------------------------------------------------------------------
# 1. TP-Link SmartHome Local (:9999), TP-Link Cloud, TP-Link Archer C6U
# ---------------------------------------------------------------------------
def _tplink_xor_encrypt(plain: str) -> bytes:
    key = 171
    out = bytearray()
    for ch in plain.encode("utf-8"):
        a = key ^ ch
        key = a
        out.append(a)
    return struct.pack(">I", len(out)) + bytes(out)


def _tplink_xor_decrypt(cipher: bytes) -> str:
    key = 171
    out = bytearray()
    for b in cipher:
        a = key ^ b
        key = b
        out.append(a)
    return out.decode("utf-8", errors="replace")


def probe_tplink_smarthome(host: str, port: int = 9999) -> dict[str, Any]:
    """Query local TP-Link Kasa SmartHome device via TCP :9999 XOR-JSON protocol."""
    host_s = str(host or "").strip()
    if not host_s:
        return {"ok": False, "error": "Host/IP is required"}
    cmd = json.dumps({"system": {"get_sysinfo": {}}, "emeter": {"get_realtime": {}}})
    try:
        with socket.create_connection((host_s, int(port or 9999)), timeout=4.0) as sock:
            sock.sendall(_tplink_xor_encrypt(cmd))
            hdr = sock.recv(4)
            if len(hdr) < 4:
                return {"ok": False, "error": "Empty SmartHome response"}
            length = struct.unpack(">I", hdr)[0]
            buf = b""
            while len(buf) < length and len(buf) < 65536:
                part = sock.recv(min(4096, length - len(buf)))
                if not part:
                    break
                buf += part
        data = json.loads(_tplink_xor_decrypt(buf))
        sysinfo = (data.get("system") or {}).get("get_sysinfo") or {}
        return {
            "ok": True,
            "protocol": "tplink-smarthome",
            "host": host_s,
            "alias": sysinfo.get("alias"),
            "model": sysinfo.get("model"),
            "mac": sysinfo.get("mac"),
            "relayState": sysinfo.get("relay_state"),
            "rssi": sysinfo.get("rssi"),
            "emeter": (data.get("emeter") or {}).get("get_realtime"),
            "raw": data,
        }
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


def probe_tplink_cloud(username: str, password: str) -> dict[str, Any]:
    """Authenticate to TP-Link Cloud (Kasa) and list cloud-bound devices."""
    if not username or not password:
        return {"ok": False, "error": "TP-Link Cloud username and password are required"}
    import uuid
    term_id = str(uuid.uuid4())
    login_body = {
        "method": "login",
        "params": {
            "appType": "Kasa_Android",
            "cloudUserName": username,
            "cloudPassword": password,
            "terminalUUID": term_id,
        },
    }
    try:
        req = urllib.request.Request(
            "https://wap.tplinkcloud.com",
            data=json.dumps(login_body).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=8) as resp:
            res = json.loads(resp.read().decode("utf-8"))
        if res.get("error_code", -1) != 0:
            return {"ok": False, "error": res.get("msg") or f"TP-Link Cloud error {res.get('error_code')}"}
        token = (res.get("result") or {}).get("token")
        list_req = urllib.request.Request(
            f"https://wap.tplinkcloud.com?token={urllib.parse.quote(str(token))}",
            data=json.dumps({"method": "getDeviceList"}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(list_req, timeout=8) as resp2:
            dev_res = json.loads(resp2.read().decode("utf-8"))
        devices = ((dev_res.get("result") or {}).get("deviceList") or [])
        return {"ok": True, "protocol": "tplink-cloud", "deviceCount": len(devices), "devices": devices}
    except Exception as exc:
        err_s = re.sub(r"token=[^&\s'\"]+", "token=***", str(exc))
        return {"ok": False, "error": err_s}


def probe_tplink_archer_c6u(host: str, password: str = "") -> dict[str, Any]:
    """Probe TP-Link Archer C6U / web UI endpoints (/cgi-bin/luci/;stok=... or public status)."""
    host_s = str(host or "").strip()
    if not host_s:
        return {"ok": False, "error": "Archer C6U host/IP is required"}
    base = host_s if host_s.startswith(("http://", "https://")) else f"http://{host_s}"
    try:
        # Check web login page / model info
        req = urllib.request.Request(f"{base}/cgi-bin/luci/;stok=/login?form=auth", method="GET")
        with urllib.request.urlopen(req, timeout=5, context=_ssl_ctx()) as resp:
            resp.read(2000)
        return {"ok": True, "protocol": "tplink-archer-c6u", "host": host_s, "reachable": True, "onlyReachable": True}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


# ---------------------------------------------------------------------------
# 2. Apple HomeKit / HAP Local Probe
# ---------------------------------------------------------------------------
def probe_homekit_hap(host: str, port: int = 51827) -> dict[str, Any]:
    """Probe a HomeKit Accessory Protocol (HAP) IP accessory/bridge endpoint (/accessories).
    Note: Apple's HMHomeManager API is iOS/macOS-only; Z9 probes HAP over IP directly.
    """
    host_s = str(host or "").strip()
    if not host_s:
        return {"ok": False, "error": "HAP accessory host/IP is required"}
    for p in (int(port or 51827), 80, 51826, 21064):
        try:
            req = urllib.request.Request(f"http://{host_s}:{p}/accessories", method="GET")
            with urllib.request.urlopen(req, timeout=2.5) as resp:
                raw = json.loads(resp.read().decode("utf-8", errors="replace"))
            if isinstance(raw, dict) and "accessories" in raw:  # any other JSON is some other web server
                return {"ok": True, "protocol": "homekit-hap", "host": host_s, "port": p, "raw": raw}
        except urllib.error.HTTPError as he:
            # HAP returns 401/470 when pairing is required — confirms live HAP endpoint!
            if he.code in (401, 470):
                return {"ok": True, "protocol": "homekit-hap", "host": host_s, "port": p, "pairedRequired": True, "httpStatus": he.code}
        except Exception:
            continue
    return {"ok": False, "error": "No HAP HTTP endpoint responded on common ports (51827, 80, 51826, 21064)"}


# ---------------------------------------------------------------------------
# 3. Netgear SOAP (netgear_client)
# ---------------------------------------------------------------------------
def probe_netgear_soap(host: str, username: str = "admin", password: str = "", port: int = 5000) -> dict[str, Any]:
    """Authenticate and query Netgear router via SOAP (/soap/server_sa/)."""
    host_s = str(host or "").strip()
    if not host_s:
        return {"ok": False, "error": "Netgear host/IP is required"}
    session_id = "A7D88AE69687E58D9A00"

    def _soap_call(service: str, method: str, body_xml: str) -> str:
        envelope = (
            '<?xml version="1.0" encoding="utf-8" standalone="no"?>'
            '<SOAP-ENV:Envelope xmlns:SOAPSDK1="http://www.w3.org/2001/XMLSchema" '
            'xmlns:SOAPSDK2="http://www.w3.org/2001/XMLSchema-instance" '
            'xmlns:SOAPSDK3="http://schemas.xmlsoap.org/soap/encoding/" '
            'xmlns:SOAP-ENV="http://schemas.xmlsoap.org/soap/envelope/">'
            f'<SOAP-ENV:Header><SessionID>{session_id}</SessionID></SOAP-ENV:Header>'
            f'<SOAP-ENV:Body><M1:{method} xmlns:M1="urn:NETGEAR-ROUTER:service:{service}:1">'
            f'{body_xml}</M1:{method}></SOAP-ENV:Body></SOAP-ENV:Envelope>'
        )
        req = urllib.request.Request(
            f"http://{host_s}:{int(port or 5000)}/soap/server_sa/",
            data=envelope.encode("utf-8"),
            headers={
                "Content-Type": "text/xml; charset=utf-8",
                "SOAPAction": f"urn:NETGEAR-ROUTER:service:{service}:1#{method}",
            },
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=6) as resp:
            return resp.read().decode("utf-8", errors="replace")

    try:
        from xml.sax.saxutils import escape as _xml_esc
        signed_in = _soap_call("ParentalControl", "Authenticate", f"<NewPassword>{_xml_esc(str(password or ''))}</NewPassword><NewUsername>{_xml_esc(str(username or 'admin'))}</NewUsername>")
        code = re.search(r"<ResponseCode>\s*(\d+)", signed_in)
        if code and int(code.group(1)):
            return _refused()
        info_xml = _soap_call("DeviceInfo", "GetInfo", "")
        code = re.search(r"<ResponseCode>\s*(\d+)", info_xml)
        if code and int(code.group(1)):
            return _refused() if code.group(1) == "401" else _nothing()
        if "GetInfoResponse" not in info_xml and "ModelName" not in info_xml:
            return _nothing()
        att_xml = ""
        try:
            att_xml = _soap_call("DeviceInfo", "GetAttachDevice", "")
        except Exception:
            pass
        return {
            "ok": True,
            "protocol": "netgear-soap",
            "host": host_s,
            "deviceInfoXml": info_xml[:1500],
            "attachedDevicesXml": att_xml[:2000],
        }
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


# ---------------------------------------------------------------------------
# 4. Linksys Smart Wi-Fi / JNAP
# ---------------------------------------------------------------------------
def probe_linksys_jnap(host: str, password: str = "", username: str = "admin") -> dict[str, Any]:
    """Query Linksys Smart Wi-Fi router using JNAP JSON-RPC (/JNAP/)."""
    host_s = str(host or "").strip()
    if not host_s:
        return {"ok": False, "error": "Linksys host/IP is required"}
    url = f"http://{host_s}/JNAP/"
    auth_b64 = base64.b64encode(f"{username or 'admin'}:{password}".encode("utf-8")).decode("ascii")

    def _jnap(action: str, payload: dict[str, Any] | None = None) -> dict[str, Any]:
        req = urllib.request.Request(
            url,
            data=json.dumps(payload or {}).encode("utf-8"),
            headers={
                "Content-Type": "application/json",
                "X-JNAP-Action": action,
                "X-JNAP-Authorization": f"Basic {auth_b64}",
            },
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=6) as resp:
            return json.loads(resp.read().decode("utf-8"))

    try:
        info = _jnap("http://linksys.com/jnap/core/GetDeviceInfo")
        if info.get("result") == "_ErrorUnauthorized":
            return _refused()
        if info.get("result") != "OK":
            return _nothing()
        devices = _jnap("http://linksys.com/jnap/devicelist/GetDevices3") if password else {}
        wan = _jnap("http://linksys.com/jnap/router/GetWANStatus3") if password else {}
        if "_ErrorUnauthorized" in (devices.get("result"), wan.get("result")):
            return _refused()
        return {
            "ok": True,
            "protocol": "linksys-jnap",
            "host": host_s,
            "deviceInfo": info.get("output"),
            "wanStatus": wan.get("output"),
            "devices": (devices.get("output") or {}).get("devices"),
        }
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


# ---------------------------------------------------------------------------
# 5. Fortinet FortiOS REST API
# ---------------------------------------------------------------------------
def probe_fortinet_api(host: str, api_token: str, port: int = 443, verify_ssl: bool = False) -> dict[str, Any]:
    """Query FortiGate FortiOS REST API (/api/v2/monitor/system/status & user/device/query)."""
    host_s = str(host or "").strip()
    if not host_s or not api_token:
        return {"ok": False, "error": "FortiGate host and API token are required"}
    base = f"https://{host_s}:{int(port or 443)}"
    headers = {"Authorization": f"Bearer {api_token}", "Accept": "application/json"}
    ctx = _ssl_ctx(verify_ssl)

    def _get(path: str) -> dict[str, Any]:
        req = urllib.request.Request(base + path, headers=headers, method="GET")
        with urllib.request.urlopen(req, timeout=7, context=ctx) as resp:
            return json.loads(resp.read().decode("utf-8"))

    try:
        status = _get("/api/v2/monitor/system/status")
        devices = {}
        try:
            devices = _get("/api/v2/monitor/user/device/query")
        except Exception:
            pass
        return {
            "ok": True,
            "protocol": "fortios-rest",
            "host": host_s,
            "status": status.get("results"),
            "devices": devices.get("results"),
        }
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


# ---------------------------------------------------------------------------
# 6. ZTE GSM/LTE Modem & CPE (Goform / MF286 / zte-cpe)
# ---------------------------------------------------------------------------
def probe_zte_goform(host: str, password: str = "", port: int = 80) -> dict[str, Any]:
    """Query ZTE LTE/5G modem/router via Goform API (/goform/goform_get_cmd_process).
    Supports unauthenticated status reads and optional login (plain/base64 + LD SHA256).
    """
    host_s = str(host or "").strip()
    if not host_s:
        return {"ok": False, "error": "ZTE modem host/IP is required"}
    base = f"http://{host_s}:{int(port or 80)}"
    cj = http.cookiejar.CookieJar()
    opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(cj))
    headers = {"Referer": f"{base}/index.html", "X-Requested-With": "XMLHttpRequest"}

    def _get_cmds(cmds: str) -> dict[str, Any]:
        q = urllib.parse.urlencode({"isTest": "false", "cmd": cmds, "multi_data": "1"})
        req = urllib.request.Request(f"{base}/goform/goform_get_cmd_process?{q}", headers=headers, method="GET")
        with opener.open(req, timeout=5) as resp:
            return json.loads(resp.read().decode("utf-8", errors="replace"))

    try:
        if password:
            # Try LD token + SHA256(SHA256(pw)+LD) first (MF286D/MC801A), fallback to base64
            ld_val = ""
            try:
                ld_res = _get_cmds("LD")
                ld_val = str(ld_res.get("LD") or "")
            except Exception:
                pass
            if ld_val:
                p1 = hashlib.sha256(password.encode("utf-8")).hexdigest().upper()
                pw_enc = hashlib.sha256((p1 + ld_val).encode("utf-8")).hexdigest().upper()
            else:
                pw_enc = base64.b64encode(password.encode("utf-8")).decode("ascii")
            form = urllib.parse.urlencode({"isTest": "false", "goformId": "LOGIN", "password": pw_enc}).encode("utf-8")
            lreq = urllib.request.Request(f"{base}/goform/goform_set_cmd_process", data=form, headers=headers, method="POST")
            with opener.open(lreq, timeout=5) as lresp:
                try:
                    result = str(json.loads(lresp.read().decode("utf-8", errors="replace")).get("result"))
                except (ValueError, AttributeError):
                    result = ""
            if result not in ("0", "4"):  # 0: signed in, 4: signed in already
                return _refused()

        fields = (
            "modem_main_state,network_type,signalbar,rssi,rsrp,rsrq,sinr,lte_rsrp,lte_rsrq,"
            "wan_ipaddr,ppp_status,realtime_rx_thrpt,realtime_tx_thrpt,monthly_rx_bytes,"
            "monthly_tx_bytes,station_list,battery_vol_percent,battery_charging,sms_unread_num"
        )
        data = _get_cmds(fields)
        if not isinstance(data, dict) or not any(str(v or "").strip() for v in data.values()):
            return _nothing()
        return {"ok": True, "protocol": "zte-goform", "host": host_s, "data": data}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


# ---------------------------------------------------------------------------
# 7. Huawei 4G/5G Router / HiLink XML API (hilinkapi / kenshaw/hilink)
# ---------------------------------------------------------------------------
def probe_huawei_router(host: str, username: str = "", password: str = "") -> dict[str, Any]:
    """Query Huawei LTE/5G CPE via HiLink XML API (SesTokInfo, optional SHA256 login, 4G/5G signal, PLMN, traffic)."""
    host_s = str(host or "").strip()
    if not host_s:
        return {"ok": False, "error": "Huawei router host/IP is required"}
    base = f"http://{host_s}"
    cj = http.cookiejar.CookieJar()
    opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(cj))

    def _xml_to_dict(xml_str: str) -> dict[str, Any]:
        root = ET.fromstring(xml_str)
        return {child.tag: (child.text or "").strip() for child in root}

    try:
        with opener.open(urllib.request.Request(f"{base}/api/webserver/SesTokInfo"), timeout=5) as r:
            st = _xml_to_dict(r.read().decode("utf-8", errors="replace"))
        tok = st.get("TokInfo", "")
        ses = st.get("SesInfo", "")
        hdrs = {"__RequestVerificationToken": tok}
        if ses:
            hdrs["Cookie"] = ses

        # Optional HiLink password_type=4 login (needed on newer Huawei 4G/5G CPE Pro / B535 / B818 firmware)
        if password:
            u = (username or "admin").strip()
            pw_sha = hashlib.sha256(password.encode("utf-8")).hexdigest()
            pw_b64 = base64.b64encode(pw_sha.encode("utf-8")).decode("ascii")
            comb = hashlib.sha256((u + pw_b64 + tok).encode("utf-8")).hexdigest()
            final_pw = base64.b64encode(comb.encode("utf-8")).decode("ascii")
            from xml.sax.saxutils import escape as _xml_esc
            login_xml = (
                f'<?xml version="1.0" encoding="UTF-8"?>'
                f'<request><Username>{_xml_esc(u)}</Username><Password>{_xml_esc(final_pw)}</Password><password_type>4</password_type></request>'
            ).encode("utf-8")
            lreq = urllib.request.Request(
                f"{base}/api/user/login",
                data=login_xml,
                method="POST",
                headers={**hdrs, "Content-Type": "application/xml"},
            )
            try:
                with opener.open(lreq, timeout=5) as lr:
                    said = lr.read(4000).decode("utf-8", errors="replace")
                    if "<error>" in said and "108003" not in said:  # 108003: signed in already
                        return _refused()
                    new_tok = lr.headers.get("__RequestVerificationToken") or lr.headers.get("__RequestVerificationTokenone")
                    if new_tok:
                        hdrs["__RequestVerificationToken"] = new_tok.split("#")[0]
                    set_c = lr.headers.get("Set-Cookie")
                    if set_c and "SessionID=" in set_c:
                        hdrs["Cookie"] = set_c.split(";", 1)[0]
            except Exception:
                pass

        out: dict[str, Any] = {"ok": True, "protocol": "huawei-hilink", "host": host_s}
        for key, path in (
            ("status", "/api/monitoring/status"),
            ("signal", "/api/device/signal"),
            ("traffic", "/api/monitoring/traffic-statistics"),
            ("info", "/api/device/information"),
            ("plmn", "/api/net/current-plmn"),
            ("notifications", "/api/monitoring/check-notifications"),
        ):
            try:
                with opener.open(urllib.request.Request(base + path, headers=hdrs), timeout=5) as r2:
                    out[key] = _xml_to_dict(r2.read().decode("utf-8", errors="replace"))
            except Exception:
                pass

        if not any(out.get(k) for k in ("status", "signal", "info")):
            return _nothing()
        sig = out.get("signal") or {}
        st_d = out.get("status") or {}
        inf = out.get("info") or {}
        trf = out.get("traffic") or {}
        plmn = out.get("plmn") or {}
        notif = out.get("notifications") or {}
        out["summary"] = {
            "model": inf.get("DeviceName") or "Huawei 4G/5G Router",
            "firmware": inf.get("SoftwareVersion") or "",
            "operator": plmn.get("FullName") or plmn.get("ShortName") or "",
            "connectionStatus": st_d.get("ConnectionStatus") or "",
            "networkType": st_d.get("CurrentNetworkTypeEx") or st_d.get("CurrentNetworkType") or "",
            "rsrp": sig.get("rsrp") or "",
            "rsrq": sig.get("rsrq") or "",
            "sinr": sig.get("sinr") or "",
            "nrRsrp": sig.get("nrrsrp") or "",
            "nrSinr": sig.get("nrsinr") or "",
            "band": sig.get("band") or "",
            "wifiClients": st_d.get("CurrentWifiUser") or "",
            "uptimeSec": int(trf.get("CurrentConnectTime") or 0) if str(trf.get("CurrentConnectTime") or "").isdigit() else 0,
            "unreadSms": int(notif.get("UnreadMessage") or 0) if str(notif.get("UnreadMessage") or "").isdigit() else 0,
        }
        return out
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


def dispatch_vendor_probe(body: dict[str, Any]) -> dict[str, Any]:
    vendor = str(body.get("vendor") or "").strip().lower()
    host = str(body.get("host") or body.get("ip") or "").strip()
    user = str(body.get("username") or "").strip()
    pw = str(body.get("password") or "").strip()
    tok = str(body.get("apiToken") or body.get("token") or "").strip()
    port = int(number_between("port", body.get("port") or 0, 0, 65535))
    if not host and vendor != "tplink_cloud":
        return KeyedError("hwErrHost", "Enter the device's host name or IP address.").refusal()

    if vendor == "tplink_smarthome":
        return probe_tplink_smarthome(host, port or 9999)
    if vendor == "tplink_cloud":
        return probe_tplink_cloud(user, pw)
    if vendor == "tplink_c6u":
        return probe_tplink_archer_c6u(_with_port(host, port), pw)
    if vendor == "homekit_hap":
        return probe_homekit_hap(host, port or 51827)
    if vendor == "netgear_soap":
        return probe_netgear_soap(host, user or "admin", pw, port or 5000)
    if vendor == "linksys_jnap":
        return probe_linksys_jnap(_with_port(host, port), pw, user or "admin")
    if vendor == "fortinet":
        return probe_fortinet_api(host, tok or pw, port or 443)
    if vendor == "zte_goform":
        return probe_zte_goform(host, pw, port or 80)
    if vendor == "huawei":
        return probe_huawei_router(_with_port(host, port), user, pw)
    return {"ok": False, "error": f"Unknown vendor: {vendor}"}


# ── Routes (/api/noc/vendor-probe: one-off vendor API test) ──

def _route_vendor_probe(req: Any) -> None:
    req.send(200, dispatch_vendor_probe(req.body(allow_empty=True)))


ROUTES = [
    ("POST", "/api/noc/vendor-probe",  _route_vendor_probe,  None),
]
