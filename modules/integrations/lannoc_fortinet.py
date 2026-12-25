"""Fortinet FortiGate over the REST API of FortiOS."""
from __future__ import annotations

import json
import urllib.request
from typing import Any

from lannoc_vendor_http import device_url, failed, nothing, open_device


def probe_fortinet_api(host: str, api_token: str, port: int = 443, verify_ssl: bool = False) -> dict[str, Any]:
    """Query FortiGate FortiOS REST API (/api/v2/monitor/system/status & user/device/query)."""
    host_s = str(host or "").strip()
    if not host_s or not api_token:
        return {"ok": False, "error": "FortiGate host and API token are required"}
    headers = {"Authorization": f"Bearer {api_token}", "Accept": "application/json"}

    def _get(path: str) -> dict[str, Any]:
        req = urllib.request.Request(device_url(host_s, int(port or 443), "https") + path, headers=headers, method="GET")
        with open_device(req, 7, verify=verify_ssl) as resp:
            return json.loads(resp.read().decode("utf-8"))

    try:
        status = _get("/api/v2/monitor/system/status")
        if not isinstance(status.get("results"), dict):
            return nothing()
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
            "serial": status.get("serial"),  # these two stand beside the results
            "version": status.get("version"),
            "devices": devices.get("results"),
        }
    except Exception as exc:
        return failed(exc, host_s)
