"""The apps of a TrueNAS."""
from __future__ import annotations

import json
import urllib.parse
import urllib.request
from typing import Any

from lannoc_common import http_get_text as _http_get_text, open_url
from lannoc_truenas_client import _truenas_ws_call


def _fetch_truenas_apps(base_url: str, api_key: str) -> list[dict[str, Any]] | None:
    """Query TrueNAS SCALE installed Docker Applications via JSON-RPC `app.query` or REST `/api/v2.0/app`.
    Raises the reason of the first when neither answers."""
    apps_raw: Any = None
    why: Exception | None = None
    try:
        apps_raw = _truenas_ws_call(base_url, api_key, "app.query", [])
    except Exception as exc:
        why = exc
    if not isinstance(apps_raw, list):
        try:
            headers = {"Accept": "application/json"}
            if api_key:
                headers["Authorization"] = f"Bearer {api_key}"
            raw = _http_get_text(f"{base_url}/api/v2.0/app", headers=headers, timeout_sec=3.0, insecure_ssl=True, secret_to_redact=api_key)
            apps_raw = json.loads(raw)
        except Exception as exc:
            raise why or exc from None
    if not isinstance(apps_raw, list):
        return None
    out: list[dict[str, Any]] = []
    for app_item in apps_raw:
        if not isinstance(app_item, dict):
            continue
        app_name = str(app_item.get("name") or app_item.get("id") or "app")
        app_state = str(app_item.get("state") or "UNKNOWN")
        app_ver = str(app_item.get("human_version") or app_item.get("version") or "")
        upgrade_avail = bool(app_item.get("upgrade_available")) if "upgrade_available" in app_item else None
        portals_raw = app_item.get("portals") if isinstance(app_item.get("portals"), dict) else {}
        host_only = urllib.parse.urlparse(base_url).hostname or ""
        urls: list[str] = [str(u).strip() for u in portals_raw.values() if isinstance(u, str) and u.strip().startswith(("http://", "https://"))]
        aw = app_item.get("active_workloads") if isinstance(app_item.get("active_workloads"), dict) else {}
        used_ports_raw = aw.get("used_ports") if isinstance(aw.get("used_ports"), list) else []
        app_ports = sorted({int(p.get("host_port")) for p in used_ports_raw if isinstance(p, dict) and p.get("host_port")})
        if not urls and host_only and app_ports:
            urls = [f"http://{host_only}:{p}" for p in app_ports]
        cdetails = aw.get("container_details") if isinstance(aw.get("container_details"), list) else []
        if cdetails:
            for c in cdetails:
                if not isinstance(c, dict):
                    continue
                out.append({
                    "id": str(c.get("id") or "")[:12],
                    "name": str(c.get("service_name") or c.get("name") or app_name),
                    "image": str(c.get("image") or app_ver),
                    "state": str(c.get("state") or app_state).lower(),
                    "status": str(c.get("state") or app_state),
                    "stack": app_name,
                    "ports": app_ports,
                    "urls": urls,
                    "upgradeAvailable": upgrade_avail,
                })
        else:
            out.append({
                "id": str(app_item.get("id") or app_name)[:12],
                "name": app_name,
                "image": app_ver,
                "state": app_state.lower(),
                "status": app_state,
                "stack": app_name,
                "ports": app_ports,
                "urls": urls,
                "upgradeAvailable": upgrade_avail,
            })
    return out


def fetch_truenas_apps(host: str, api_key: str, timeout: float = 5.0) -> dict[str, Any]:
    """Query TrueNAS SCALE 25.04+ JSON-RPC 2.0 WebSocket (`app.query` on `/api/current`) with legacy REST fallback."""
    h = str(host or "").strip().rstrip("/")
    k = str(api_key or "").strip()
    if not h or not k:
        return {"ok": False, "source": "truenas", "error": "TrueNAS SCALE host or API key not configured", "apps": []}
    # Never http:// on its own: the key would cross the network readable, and TrueNAS cancels a key it gets that way.
    base = h if h.startswith(("http://", "https://")) else f"https://{h}"
    hdrs = {"Authorization": f"Bearer {k}", "Accept": "application/json"}

    raw_items: list[dict[str, Any]] | None = None
    last_err = ""

    # 1. TrueNAS SCALE 25.04+ JSON-RPC 2.0 over WebSocket (/api/current -> app.query)
    try:
        from lannoc_truenas_client import _truenas_ws_call
    except Exception:
        _truenas_ws_call = None

    if _truenas_ws_call is not None:
        try:
            ws_res = _truenas_ws_call(base, k, "app.query", [])
            if isinstance(ws_res, list):
                raw_items = ws_res
        except Exception as exc:
            last_err = str(exc)

    # 2. Legacy TrueNAS SCALE 24.x / 23.x REST API fallback
    for ep in ("/api/v2.0/app", "/api/v2.0/chart/release") if raw_items is None else ():
        try:
            with open_url(urllib.request.Request(f"{base}{ep}", headers=hdrs), timeout, insecure=True) as r:
                data = json.loads(r.read().decode("utf-8", errors="replace"))
            if isinstance(data, list):
                raw_items = data
                break
        except Exception as exc:
            last_err = str(exc)

    if raw_items is None:
        return {"ok": False, "source": "truenas", "error": last_err or "Failed to query TrueNAS SCALE apps", "apps": []}

    apps: list[dict[str, Any]] = []
    for item in raw_items:
        if not isinstance(item, dict):
            continue
        name = str(item.get("name") or item.get("id") or "").strip()
        state = str(item.get("state") or item.get("status") or "UNKNOWN").upper()
        running = state in ("RUNNING", "ACTIVE", "DEPLOYING")
        version = str(item.get("human_version") or item.get("version") or (item.get("metadata") or {}).get("app_version") or "").strip()
        portals: list[str] = []
        raw_portals = item.get("portals") or {}
        if isinstance(raw_portals, dict):
            for _pk, pv in raw_portals.items():
                if isinstance(pv, str) and pv.startswith(("http://", "https://")):
                    portals.append(pv)
                elif isinstance(pv, list):
                    for u in pv:
                        if isinstance(u, str) and u.startswith(("http://", "https://")):
                            portals.append(u)
        ports: list[str] = []
        for wp in (item.get("active_workloads") or {}).get("used_ports") or []:
            if isinstance(wp, dict) and wp.get("host_ports"):
                for hp in wp["host_ports"]:
                    if isinstance(hp, dict) and hp.get("host_port"):
                        entry = f"{hp['host_port']}->{wp.get('container_port', '')}/{wp.get('protocol', 'tcp')}"
                        if entry not in ports:  # IPv4 and IPv6 bindings of the same port
                            ports.append(entry)
        apps.append({
            "name": name,
            "state": state,
            "running": running,
            "version": version,
            "portals": portals[:4],
            "ports": ports[:6],
            "host": h.replace("https://", "").replace("http://", "").split("/")[0],
            "kind": "truenas",
        })
    return {
        "ok": True,
        "source": "truenas",
        "host": h,
        "total": len(apps),
        "running": sum(1 for a in apps if a["running"]),
        "apps": apps,
    }
