"""Power readings from Home Assistant (/api/v29/ha-power-sensors), and the address and token it is reached with."""
from __future__ import annotations

import json
import ssl
import urllib.error
import urllib.parse
import urllib.request
from typing import Any


def ha_url_and_token(settings: dict[str, Any]) -> tuple[str, str]:
    """Home Assistant base URL and token as Settings stores them (homeAssistant.host/port/https/token).
    The rack features read a `url` / `haUrl` key that is never written, so they always said "not configured"."""
    ha = settings.get("homeAssistant") if isinstance(settings.get("homeAssistant"), dict) else {}
    token = str(ha.get("token") or settings.get("haToken") or "").strip()
    url = str(ha.get("url") or settings.get("haUrl") or "").strip().rstrip("/")
    host = str(ha.get("host") or "").strip()
    if not url and host:
        if host.startswith(("http://", "https://")):
            url = host.rstrip("/")
        else:
            h = f"[{host}]" if ":" in host and not host.startswith("[") else host
            try:
                port = int(ha.get("port") or 8123)
            except (TypeError, ValueError):
                port = 8123
            url = f"{'https' if ha.get('https') else 'http'}://{h}:{port}"
    return url, token


def fetch_ha_power_sensors(settings: dict[str, Any], timeout: float = 4.5) -> dict[str, Any]:
    """Query Home Assistant /api/states for power-monitoring sensors (Watts / kW)."""
    url, token = ha_url_and_token(settings)
    if not url or not token:
        return {"ok": False, "configured": False, "sensors": [], "error": "Home Assistant not configured"}
    if not url.startswith(("http://", "https://")):
        url = "http://" + url
    try:
        req = urllib.request.Request(
            f"{url}/api/states",
            headers={"Authorization": f"Bearer {token}", "Accept": "application/json"},
        )
        ctx = ssl._create_unverified_context()
        with urllib.request.urlopen(req, timeout=timeout, context=ctx) as resp:
            states = json.loads(resp.read().decode("utf-8", errors="replace"))
        sensors: list[dict[str, Any]] = []
        if isinstance(states, list):
            for st in states:
                if not isinstance(st, dict):
                    continue
                eid = str(st.get("entity_id") or "")
                if not eid.startswith("sensor."):
                    continue
                attrs = st.get("attributes") if isinstance(st.get("attributes"), dict) else {}
                unit = str(attrs.get("unit_of_measurement") or "").strip()
                dcls = str(attrs.get("device_class") or "").strip().lower()
                if unit not in ("W", "kW", "w", "kw") and dcls != "power":
                    continue
                try:
                    val = float(st.get("state"))
                except (TypeError, ValueError):
                    continue
                watts = val * 1000.0 if unit.lower() == "kw" else val
                if watts < 0 or watts > 50000:
                    continue
                sensors.append({
                    "entityId": eid,
                    "name": str(attrs.get("friendly_name") or eid)[:80],
                    "watts": round(watts, 1),
                })
        sensors.sort(key=lambda x: x["name"].lower())
        return {"ok": True, "configured": True, "sensors": sensors[:150]}
    except Exception as exc:
        return {"ok": False, "configured": True, "sensors": [], "error": str(exc)}


def _route_ha_power_sensors(req: Any) -> None:
    req.send(200, fetch_ha_power_sensors(req.settings()))


# HTTP routes (modules/core/lannoc_router.py)
ROUTES = [
    ("GET", "/api/v29/ha-power-sensors",  _route_ha_power_sensors,  None),
]
