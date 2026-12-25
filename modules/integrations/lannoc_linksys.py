"""Linksys Smart Wi-Fi routers over JNAP."""
from __future__ import annotations

import base64
import json
import urllib.request
from typing import Any

from lannoc_vendor_http import device_url, failed, nothing, open_device, refused


def probe_linksys_jnap(host: str, password: str = "", username: str = "admin", port: int = 0) -> dict[str, Any]:
    """Query Linksys Smart Wi-Fi router using JNAP JSON-RPC (/JNAP/)."""
    host_s = str(host or "").strip()
    if not host_s:
        return {"ok": False, "error": "Linksys host/IP is required"}
    auth_b64 = base64.b64encode(f"{username or 'admin'}:{password}".encode("utf-8")).decode("ascii")

    def _jnap(action: str, payload: dict[str, Any] | None = None) -> dict[str, Any]:
        req = urllib.request.Request(
            f"{device_url(host_s, port)}/JNAP/",
            data=json.dumps(payload or {}).encode("utf-8"),
            headers={
                "Content-Type": "application/json",
                "X-JNAP-Action": action,
                "X-JNAP-Authorization": f"Basic {auth_b64}",
            },
            method="POST",
        )
        with open_device(req, 6) as resp:
            return json.loads(resp.read().decode("utf-8"))

    try:
        info = _jnap("http://linksys.com/jnap/core/GetDeviceInfo")
        if info.get("result") == "_ErrorUnauthorized":
            return refused()
        if info.get("result") != "OK":
            return nothing()
        devices = _jnap("http://linksys.com/jnap/devicelist/GetDevices3") if password else {}
        wan = _jnap("http://linksys.com/jnap/router/GetWANStatus3") if password else {}
        if "_ErrorUnauthorized" in (devices.get("result"), wan.get("result")):
            return refused()
        return {
            "ok": True,
            "protocol": "linksys-jnap",
            "host": host_s,
            "deviceInfo": info.get("output"),
            "wanStatus": wan.get("output"),
            "devices": (devices.get("output") or {}).get("devices"),
        }
    except Exception as exc:
        return failed(exc, host_s)
