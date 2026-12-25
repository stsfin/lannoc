"""Apple HomeKit accessories over IP (HAP). Apple's own HMHomeManager exists only on iOS and macOS."""
from __future__ import annotations

import json
import urllib.error
import urllib.request
from typing import Any

from lannoc_vendor_http import device_host, device_url, open_device


def probe_homekit_hap(host: str, port: int = 51827) -> dict[str, Any]:
    """Probe a HomeKit Accessory Protocol (HAP) IP accessory/bridge endpoint (/accessories).
    Note: Apple's HMHomeManager API is iOS/macOS-only; Z9 probes HAP over IP directly.
    """
    host_s = str(host or "").strip()
    if not host_s:
        return {"ok": False, "error": "HAP accessory host/IP is required"}
    name = device_host(host_s)
    for p in dict.fromkeys((int(port or 51827), 80, 51826, 21064)):
        try:
            with open_device(urllib.request.Request(f"{device_url(name, p)}/accessories", method="GET"), 2.5) as resp:
                raw = json.loads(resp.read().decode("utf-8", errors="replace"))
            if isinstance(raw, dict) and "accessories" in raw:  # any other JSON is some other web server
                return {"ok": True, "protocol": "homekit-hap", "host": host_s, "port": p, "raw": raw}
        except urllib.error.HTTPError as he:
            # Only HomeKit answers 470. A 401 may come from any web page with a password: HomeKit's names its own code or type.
            if he.code == 470 or he.code == 401 and ("hap+json" in str(he.headers.get("Content-Type")) or b"-70401" in he.read(2000)):
                return {"ok": True, "protocol": "homekit-hap", "host": host_s, "port": p, "pairedRequired": True, "httpStatus": he.code}
        except Exception:
            continue
    return {"ok": False, "error": "No HAP HTTP endpoint responded on common ports (51827, 80, 51826, 21064)"}
