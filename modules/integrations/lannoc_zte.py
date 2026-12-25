"""ZTE 4G and 5G modems and routers over the Goform API."""
from __future__ import annotations

import base64
import hashlib
import http.cookiejar
import json
import urllib.parse
import urllib.request
from typing import Any

from lannoc_common import KeyedError
from lannoc_vendor_http import device_url, failed, nothing, open_device, refused


def probe_zte_goform(host: str, password: str = "", port: int = 80) -> dict[str, Any]:
    """Query ZTE LTE/5G modem/router via Goform API (/goform/goform_get_cmd_process).
    Supports unauthenticated status reads and optional login (plain/base64 + LD SHA256).
    """
    host_s = str(host or "").strip()
    if not host_s:
        return {"ok": False, "error": "ZTE modem host/IP is required"}
    try:
        base = device_url(host_s, int(port or 80))
    except KeyedError as exc:
        return exc.refusal()
    cookies = (urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()),)
    headers = {"Referer": f"{base}/index.html", "X-Requested-With": "XMLHttpRequest"}

    def _get_cmds(cmds: str) -> dict[str, Any]:
        q = urllib.parse.urlencode({"isTest": "false", "cmd": cmds, "multi_data": "1"})
        req = urllib.request.Request(f"{base}/goform/goform_get_cmd_process?{q}", headers=headers, method="GET")
        with open_device(req, 5, cookies) as resp:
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
            with open_device(lreq, 5, cookies) as lresp:
                try:
                    result = str(json.loads(lresp.read().decode("utf-8", errors="replace")).get("result"))
                except (ValueError, AttributeError):
                    result = ""
            if result not in ("0", "4"):  # 0: signed in, 4: signed in already
                return refused()

        fields = (
            "modem_main_state,network_type,signalbar,rssi,rsrp,rsrq,sinr,lte_rsrp,lte_rsrq,"
            "wan_ipaddr,ppp_status,realtime_rx_thrpt,realtime_tx_thrpt,monthly_rx_bytes,"
            "monthly_tx_bytes,station_list,battery_vol_percent,battery_charging,sms_unread_num"
        )
        data = _get_cmds(fields)
        if not isinstance(data, dict) or not any(str(v or "").strip() for v in data.values()):
            return nothing()
        return {"ok": True, "protocol": "zte-goform", "host": host_s, "data": data}
    except Exception as exc:
        return failed(exc, host_s)
