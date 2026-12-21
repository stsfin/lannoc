#!/usr/bin/env python3
"""
Alternative router API connectors (MikroTik RouterOS, OPNsense/pfSense, UniFi Network,
TP-Link Omada, and Fritz!Box) for Z9 Control Center.
Extracted from modules/automation/lannoc_ops.py (zero-dependency Python 3.12 stdlib).
"""

from __future__ import annotations

import base64
import json
import re
import urllib.request
from typing import Any

from lannoc_common import (
    http_get_text as _http_get_text,
    make_ssl_ctx as _make_ssl_ctx,
)


def fetch_alt_router_test(router_type: str, host: str, port: int, use_https: bool, verify_ssl: bool, user: str, password: str) -> dict[str, Any]:
    """Test MikroTik RouterOS, OPNsense/pfSense, UniFi Network, TP-Link Omada, or Fritz!Box API connectivity."""
    rt = str(router_type or "asus").strip().lower()
    scheme = "https" if use_https else "http"
    base = f"{scheme}://{host}:{int(port or (443 if use_https else 80))}"
    token = base64.b64encode(f"{user}:{password}".encode("utf-8")).decode("ascii")
    headers = {"Authorization": f"Basic {token}", "Accept": "application/json"}
    if rt == "mikrotik":
        raw = _http_get_text(f"{base}/rest/system/resource", headers=headers, timeout_sec=3.0, insecure_ssl=not verify_ssl, secret_to_redact=password)
        d = json.loads(raw)
        return {"ok": True, "routerType": "mikrotik", "model": d.get("board-name") or "MikroTik", "version": d.get("version") or ""}
    if rt in ("opnsense", "pfsense"):
        raw = _http_get_text(f"{base}/api/diagnostics/interface/getArp", headers=headers, timeout_sec=3.0, insecure_ssl=not verify_ssl, secret_to_redact=password)
        d = json.loads(raw)
        cnt = len(d) if isinstance(d, list) else 0
        return {"ok": True, "routerType": rt, "arpCount": cnt}
    if rt == "unifi":
        opener = urllib.request.build_opener(
            urllib.request.HTTPCookieProcessor(),
            urllib.request.HTTPSHandler(context=_make_ssl_ctx(not verify_ssl)),
        )
        login_body = json.dumps({"username": user, "password": password}).encode("utf-8")
        unifi_os = False
        for login_path in ("/api/auth/login", "/api/login"):
            try:
                req = urllib.request.Request(
                    f"{base}{login_path}",
                    data=login_body,
                    method="POST",
                    headers={"Content-Type": "application/json", "Accept": "application/json"},
                )
                with opener.open(req, timeout=4.0) as resp:
                    if 200 <= int(getattr(resp, "status", 200)) < 300:
                        unifi_os = login_path.startswith("/api/auth")
                        break
            except Exception:
                if login_path == "/api/login":
                    raise
        prefix = "/proxy/network/api/s/default" if unifi_os else "/api/s/default"
        with opener.open(urllib.request.Request(f"{base}{prefix}/stat/sta", headers={"Accept": "application/json"}), timeout=4.0) as r1:
            sta = json.loads(r1.read().decode("utf-8", errors="replace")).get("data") or []
        poe_watts = 0.0
        ap_count = 0
        try:
            with opener.open(urllib.request.Request(f"{base}{prefix}/stat/device", headers={"Accept": "application/json"}), timeout=4.0) as r2:
                devs = json.loads(r2.read().decode("utf-8", errors="replace")).get("data") or []
                ap_count = len(devs)
                for dv in devs:
                    for pt in (dv.get("port_table") or []):
                        if isinstance(pt, dict) and pt.get("poe_power"):
                            try:
                                poe_watts += float(pt["poe_power"])
                            except Exception:
                                pass
        except Exception:
            pass
        return {
            "ok": True,
            "routerType": "unifi",
            "clientCount": len(sta),
            "apCount": ap_count,
            "poeWatts": round(poe_watts, 1),
        }
    if rt == "omada":
        raw = _http_get_text(f"{base}/api/info", headers={"Accept": "application/json"}, timeout_sec=3.5, insecure_ssl=not verify_ssl, secret_to_redact=password)
        d = json.loads(raw)
        res = d.get("result") if isinstance(d, dict) else {}
        return {
            "ok": True,
            "routerType": "omada",
            "model": (res or {}).get("controllerVer") or "TP-Link Omada",
            "cid": (res or {}).get("omadacId") or "",
        }
    if rt == "fritzbox":
        raw = _http_get_text(f"{base}/login_sid.lua?version=2", headers={"Accept": "application/xml,text/xml"}, timeout_sec=3.5, insecure_ssl=not verify_ssl, secret_to_redact=password)
        has_challenge = "<Challenge>" in raw
        return {"ok": True, "routerType": "fritzbox", "challengeReady": has_challenge}
    return {"ok": False, "error": f"Unsupported router type: {rt}"}


def fetch_alt_router_sync(router_type: str, host: str, port: int, use_https: bool, verify_ssl: bool, user: str, password: str) -> dict[str, Any]:
    """Pull clients, DHCP leases, APs, and WAN throughput from UniFi, OPNsense/pfSense, TP-Link Omada, or Fritz!Box."""
    rt = str(router_type or "asus").strip().lower()
    scheme = "https" if use_https else "http"
    base = f"{scheme}://{host}:{int(port or (443 if use_https else 80))}"
    token = base64.b64encode(f"{user}:{password}".encode("utf-8")).decode("ascii")
    headers = {"Authorization": f"Basic {token}", "Accept": "application/json"}
    clients: list[dict[str, Any]] = []
    leases: list[dict[str, Any]] = []
    aps: list[dict[str, Any]] = []
    wan: dict[str, Any] = {}

    if rt == "unifi":
        opener = urllib.request.build_opener(
            urllib.request.HTTPCookieProcessor(),
            urllib.request.HTTPSHandler(context=_make_ssl_ctx(not verify_ssl)),
        )
        login_body = json.dumps({"username": user, "password": password}).encode("utf-8")
        unifi_os = False
        for login_path in ("/api/auth/login", "/api/login"):
            try:
                req = urllib.request.Request(
                    f"{base}{login_path}",
                    data=login_body,
                    method="POST",
                    headers={"Content-Type": "application/json", "Accept": "application/json"},
                )
                with opener.open(req, timeout=5.0) as resp:
                    if 200 <= int(getattr(resp, "status", 200)) < 300:
                        unifi_os = login_path.startswith("/api/auth")
                        break
            except Exception:
                if login_path == "/api/login":
                    raise
        prefix = "/proxy/network/api/s/default" if unifi_os else "/api/s/default"
        with opener.open(urllib.request.Request(f"{base}{prefix}/stat/sta", headers={"Accept": "application/json"}), timeout=5.0) as r1:
            sta = json.loads(r1.read().decode("utf-8", errors="replace")).get("data") or []
            for st in sta:
                if not isinstance(st, dict):
                    continue
                clients.append({
                    "mac": str(st.get("mac") or "").upper(),
                    "ip": str(st.get("ip") or st.get("last_ip") or "").strip(),
                    "hostname": str(st.get("hostname") or st.get("name") or "").strip(),
                    "rssi": st.get("rssi"),
                    "apMac": str(st.get("ap_mac") or "").upper(),
                    "wired": bool(st.get("is_wired")),
                })
        try:
            with opener.open(urllib.request.Request(f"{base}{prefix}/stat/device", headers={"Accept": "application/json"}), timeout=5.0) as r2:
                devs = json.loads(r2.read().decode("utf-8", errors="replace")).get("data") or []
                for dv in devs:
                    if isinstance(dv, dict):
                        aps.append({
                            "mac": str(dv.get("mac") or "").upper(),
                            "name": str(dv.get("name") or dv.get("model") or "").strip(),
                            "ip": str(dv.get("ip") or "").strip(),
                            "model": str(dv.get("model") or "").strip(),
                            "clients": int(dv.get("num_sta") or 0),
                        })
        except Exception:
            pass
        try:
            with opener.open(urllib.request.Request(f"{base}{prefix}/stat/health", headers={"Accept": "application/json"}), timeout=5.0) as r3:
                health = json.loads(r3.read().decode("utf-8", errors="replace")).get("data") or []
                for h in health:
                    if isinstance(h, dict) and h.get("subsystem") == "wan":
                        wan["rxMbps"] = round(float(h.get("rx_bytes-r") or 0) * 8 / 1_000_000, 2)
                        wan["txMbps"] = round(float(h.get("tx_bytes-r") or 0) * 8 / 1_000_000, 2)
                        wan["up"] = str(h.get("status") or "").lower() == "ok"
                        break
        except Exception:
            pass
        return {"ok": True, "routerType": "unifi", "clients": clients, "leases": leases, "aps": aps, "wan": wan}

    if rt in ("opnsense", "pfsense"):
        raw = _http_get_text(f"{base}/api/diagnostics/interface/getArp", headers=headers, timeout_sec=5.0, insecure_ssl=not verify_ssl, secret_to_redact=password)
        arp = json.loads(raw)
        if isinstance(arp, list):
            for row in arp:
                if isinstance(row, dict):
                    clients.append({
                        "mac": str(row.get("mac") or "").upper(),
                        "ip": str(row.get("ip") or "").strip(),
                        "hostname": str(row.get("hostname") or "").strip(),
                        "wired": True,
                    })
        try:
            lraw = _http_get_text(f"{base}/api/dhcpv4/leases/searchLease", headers=headers, timeout_sec=5.0, insecure_ssl=not verify_ssl, secret_to_redact=password)
            ldata = json.loads(lraw)
            rows = ldata.get("rows") if isinstance(ldata, dict) else (ldata if isinstance(ldata, list) else [])
            for row in (rows or []):
                if isinstance(row, dict):
                    leases.append({
                        "mac": str(row.get("mac") or "").upper(),
                        "ip": str(row.get("address") or row.get("ip") or "").strip(),
                        "hostname": str(row.get("hostname") or "").strip(),
                        "static": str(row.get("type") or "").lower() == "static",
                    })
        except Exception:
            pass
        return {"ok": True, "routerType": rt, "clients": clients, "leases": leases, "aps": aps, "wan": wan}

    if rt == "omada":
        info = json.loads(_http_get_text(f"{base}/api/info", headers={"Accept": "application/json"}, timeout_sec=4.0, insecure_ssl=not verify_ssl, secret_to_redact=password))
        cid = str(((info or {}).get("result") or {}).get("omadacId") or "")
        if not cid:
            return {"ok": False, "error": "Omada Controller ID not found"}
        opener = urllib.request.build_opener(
            urllib.request.HTTPCookieProcessor(),
            urllib.request.HTTPSHandler(context=_make_ssl_ctx(not verify_ssl)),
        )
        login_req = urllib.request.Request(
            f"{base}/{cid}/api/v2/login",
            data=json.dumps({"username": user, "password": password}).encode("utf-8"),
            method="POST",
            headers={"Content-Type": "application/json", "Accept": "application/json"},
        )
        with opener.open(login_req, timeout=5.0) as rlog:
            lres = json.loads(rlog.read().decode("utf-8", errors="replace"))
        tok = str(((lres or {}).get("result") or {}).get("token") or "")
        o_hdrs = {"Accept": "application/json"}
        if tok:
            o_hdrs["Csrf-Token"] = tok
        with opener.open(urllib.request.Request(f"{base}/{cid}/api/v2/sites?currentPage=1&currentPageSize=10", headers=o_hdrs), timeout=5.0) as rs:
            sites = (((json.loads(rs.read().decode("utf-8", errors="replace")) or {}).get("result") or {}).get("data")) or []
        for s in sites[:3]:
            sid = s.get("id")
            if not sid:
                continue
            with opener.open(urllib.request.Request(f"{base}/{cid}/api/v2/sites/{sid}/clients?currentPage=1&currentPageSize=200&filters.active=true", headers=o_hdrs), timeout=5.0) as rc:
                cdata = (((json.loads(rc.read().decode("utf-8", errors="replace")) or {}).get("result") or {}).get("data")) or []
                for c in cdata:
                    if isinstance(c, dict):
                        clients.append({
                            "mac": str(c.get("mac") or "").upper(),
                            "ip": str(c.get("ip") or "").strip(),
                            "hostname": str(c.get("name") or c.get("hostName") or "").strip(),
                            "rssi": c.get("rssi"),
                            "apMac": str(c.get("apMac") or "").upper(),
                            "wired": not bool(c.get("wireless")),
                        })
        return {"ok": True, "routerType": "omada", "clients": clients, "leases": leases, "aps": aps, "wan": wan}

    if rt == "fritzbox":
        raw = _http_get_text(f"{base}/login_sid.lua?version=2", headers={"Accept": "application/xml,text/xml"}, timeout_sec=4.0, insecure_ssl=not verify_ssl, secret_to_redact=password)
        if "<Challenge>" not in raw:
            return {"ok": False, "error": "Fritz!Box login challenge not found"}
        tr_port = 49443 if use_https else 49000
        tr_base = f"{scheme}://{host}:{tr_port}"
        soap_hdrs = {
            "Content-Type": 'text/xml; charset="utf-8"',
            "SoapAction": '"urn:dslforum-org:service:Hosts:1#GetHostNumberOfEntries"',
        }
        soap_body = '<?xml version="1.0"?><s:Envelope xmlns:s="http://schemas.xmlsoap.org/soap/envelope/" s:encodingStyle="http://schemas.xmlsoap.org/soap/encoding/"><s:Body><u:GetHostNumberOfEntries xmlns:u="urn:dslforum-org:service:Hosts:1"/></s:Body></s:Envelope>'
        try:
            req = urllib.request.Request(f"{tr_base}/upnp/control/hosts", data=soap_body.encode("utf-8"), headers={**soap_hdrs, "Authorization": f"Basic {token}"}, method="POST")
            with urllib.request.urlopen(req, timeout=4.0, context=_make_ssl_ctx(not verify_ssl) if use_https else None) as rfb:
                xml_txt = rfb.read().decode("utf-8", errors="replace")
            m_cnt = re.search(r"<NewHostNumberOfEntries>(\d+)</NewHostNumberOfEntries>", xml_txt)
            cnt = min(100, int(m_cnt.group(1))) if m_cnt else 0
            for idx in range(cnt):
                ent_hdrs = {
                    "Content-Type": 'text/xml; charset="utf-8"',
                    "SoapAction": '"urn:dslforum-org:service:Hosts:1#GetGenericHostEntry"',
                    "Authorization": f"Basic {token}",
                }
                ent_body = f'<?xml version="1.0"?><s:Envelope xmlns:s="http://schemas.xmlsoap.org/soap/envelope/" s:encodingStyle="http://schemas.xmlsoap.org/soap/encoding/"><s:Body><u:GetGenericHostEntry xmlns:u="urn:dslforum-org:service:Hosts:1"><NewIndex>{idx}</NewIndex></u:GetGenericHostEntry></s:Body></s:Envelope>'
                er = urllib.request.Request(f"{tr_base}/upnp/control/hosts", data=ent_body.encode("utf-8"), headers=ent_hdrs, method="POST")
                with urllib.request.urlopen(er, timeout=2.5, context=_make_ssl_ctx(not verify_ssl) if use_https else None) as eresp:
                    ex = eresp.read().decode("utf-8", errors="replace")
                act = re.search(r"<NewActive>(\d)</NewActive>", ex)
                if act and act.group(1) == "1":
                    mac_m = re.search(r"<NewMACAddress>([^<]*)</NewMACAddress>", ex)
                    ip_m = re.search(r"<NewIPAddress>([^<]*)</NewIPAddress>", ex)
                    hn_m = re.search(r"<NewHostName>([^<]*)</NewHostName>", ex)
                    clients.append({
                        "mac": (mac_m.group(1) if mac_m else "").upper(),
                        "ip": (ip_m.group(1) if ip_m else "").strip(),
                        "hostname": (hn_m.group(1) if hn_m else "").strip(),
                        "wired": True,
                    })
        except Exception:
            pass
        return {"ok": True, "routerType": "fritzbox", "clients": clients, "leases": leases, "aps": aps, "wan": wan}

    return {"ok": False, "error": f"Unsupported router type: {rt}"}
