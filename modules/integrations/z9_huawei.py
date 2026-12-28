"""Huawei 4G and 5G routers over the HiLink XML API."""
from __future__ import annotations

import base64
import hashlib
import http.cookiejar
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from typing import Any

from z9_common import KeyedError
from z9_vendor_http import device_url, failed, nothing, open_device, refused


def _clients(base: str, hdrs: dict[str, str], cookies: tuple[Any, ...]) -> list[dict[str, Any]]:
    """Who is connected: by cable and Wi-Fi on the home routers, only by Wi-Fi on the older and the pocket ones."""
    for path in ("/api/lan/HostInfo", "/api/wlan/host-list"):
        try:
            with open_device(urllib.request.Request(base + path, headers=hdrs), 5, cookies) as r:
                root = ET.fromstring(r.read().decode("utf-8", errors="replace"))
        except Exception:
            continue
        if root.tag == "error":
            continue
        out = []
        for h in list(root.iter("Host"))[:256]:
            v = {c.tag: (c.text or "").strip() for c in h}
            kind = v.get("InterfaceType", "").lower()
            out.append({"mac": v.get("MacAddress", "").upper(), "ip": v.get("IpAddress", "").split(";")[0], "name": (v.get("ActualName") or v.get("HostName") or "")[:80],
                        "online": v.get("Active", "1") == "1", "wired": False if path.endswith("host-list") or kind in ("wireless", "wlan") else True if kind in ("ethernet", "lan") else None})
        return out
    return []


def probe_huawei_router(host: str, username: str = "", password: str = "", port: int = 0) -> dict[str, Any]:
    """Query Huawei LTE/5G CPE via HiLink XML API (SesTokInfo, optional SHA256 login, 4G/5G signal, PLMN, traffic)."""
    host_s = str(host or "").strip()
    if not host_s:
        return {"ok": False, "error": "Huawei router host/IP is required"}
    try:
        base = device_url(host_s, port)
    except KeyedError as exc:
        return exc.refusal()
    cookies = (urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()),)
    errors: set[str] = set()

    def _xml_to_dict(xml_str: str) -> dict[str, Any]:
        root = ET.fromstring(xml_str)
        if root.tag == "error":  # HTTP 200 all the same
            errors.add(str(root.findtext("code") or "").strip())
            return {}
        return {child.tag: (child.text or "").strip() for child in root}

    try:
        with open_device(urllib.request.Request(f"{base}/api/webserver/SesTokInfo"), 5, cookies) as r:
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
                with open_device(lreq, 5, cookies) as lr:
                    said = lr.read(4000).decode("utf-8", errors="replace")
                    if "<error>" in said and "108003" not in said:  # 108003: signed in already
                        return refused()
                    new_tok = lr.headers.get("__RequestVerificationToken") or lr.headers.get("__RequestVerificationTokenone")
                    if new_tok:
                        hdrs["__RequestVerificationToken"] = new_tok.split("#")[0]
                    set_c = lr.headers.get("Set-Cookie")
                    if set_c and "SessionID=" in set_c:
                        hdrs["Cookie"] = set_c.split(";", 1)[0]
            except urllib.error.HTTPError:
                pass  # older models have no sign-in here and answer without one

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
                with open_device(urllib.request.Request(base + path, headers=hdrs), 5, cookies) as r2:
                    out[key] = _xml_to_dict(r2.read().decode("utf-8", errors="replace"))
            except Exception:
                pass

        if not any(out.get(k) for k in ("status", "signal", "info")):
            return refused() if errors & {"100003", "125001", "125002", "125003"} else nothing()  # no rights, or no session
        sig = out.get("signal") or {}
        st_d = out.get("status") or {}
        inf = out.get("info") or {}
        trf = out.get("traffic") or {}
        plmn = out.get("plmn") or {}
        notif = out.get("notifications") or {}
        out["clients"] = _clients(base, hdrs, cookies)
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
        return failed(exc, host_s)
