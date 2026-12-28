"""The apps of a TrueNAS, for the containers card and for the TrueNAS on the map."""
from __future__ import annotations

import json
import urllib.parse
from typing import Any

from z9_common import http_get_text as _http_get_text, url_host
from z9_truenas_client import _truenas_ws_call


def _ask_apps(base: str, api_key: str, timeout: float) -> list[dict[str, Any]]:
    """The apps as TrueNAS tells them: over its JSON-RPC interface (25.04 and later), else from the older REST pages.
    RuntimeError with every reason when nothing answers. The address is taken as it is: never http:// on its own, because
    the key would cross the network readable, and TrueNAS cancels a key it gets that way."""
    why: list[str] = []
    try:
        apps = _truenas_ws_call(base, api_key, "app.query", [])
        if isinstance(apps, list):
            return [a for a in apps if isinstance(a, dict)]
    except Exception as exc:
        why.append(str(exc))
    headers = {"Accept": "application/json", **({"Authorization": f"Bearer {api_key}"} if api_key else {})}
    for page in ("/api/v2.0/app", "/api/v2.0/chart/release"):
        if any("timed out" in w for w in why):
            break  # nobody there: do not wait again
        try:
            apps = json.loads(_http_get_text(f"{base}{page}", headers=headers, timeout_sec=timeout, insecure_ssl=True, secret_to_redact=api_key))
            if isinstance(apps, list):
                return [a for a in apps if isinstance(a, dict)]
        except Exception as exc:
            why.append(str(exc))
    raise RuntimeError(" | ".join(dict.fromkeys(w for w in why if w)) or "no list of apps")


def _host_ports(app: dict[str, Any]) -> list[tuple[int, Any, str]]:
    """(port on the TrueNAS, port in the container, protocol) of an app. The same port on IPv4 and IPv6 is one."""
    load = app.get("active_workloads") if isinstance(app.get("active_workloads"), dict) else {}
    out: list[tuple[int, Any, str]] = []
    for used in load.get("used_ports") if isinstance(load.get("used_ports"), list) else []:
        for hp in (used.get("host_ports") or []) if isinstance(used, dict) else []:
            if isinstance(hp, dict) and str(hp.get("host_port") or "").isdigit():
                row = (int(hp["host_port"]), used.get("container_port", ""), str(used.get("protocol") or "tcp"))
                if row not in out:
                    out.append(row)
    return out


def _portals(app: dict[str, Any]) -> list[str]:
    """The web pages an app says it has."""
    raw = app.get("portals") if isinstance(app.get("portals"), dict) else {}
    urls = [u for val in raw.values() for u in (val if isinstance(val, list) else [val])]
    return [u.strip() for u in urls if isinstance(u, str) and u.strip().startswith(("http://", "https://"))]


def truenas_app_containers(base_url: str, api_key: str) -> list[dict[str, Any]]:
    """The containers of the apps, for the device panel: each with the name of its app as the stack. Raises when nothing answers."""
    out: list[dict[str, Any]] = []
    for app in _ask_apps(base_url, api_key, 3.0):
        name, state = str(app.get("name") or app.get("id") or "app"), str(app.get("state") or "UNKNOWN")
        version = str(app.get("human_version") or app.get("version") or "")
        ports = sorted({p for p, _, _ in _host_ports(app)})
        host = urllib.parse.urlparse(base_url).hostname or ""
        load = app.get("active_workloads") if isinstance(app.get("active_workloads"), dict) else {}
        shared = {"stack": name, "ports": ports, "urls": _portals(app) or [f"http://{url_host(host)}:{p}" for p in ports if host],
                  "upgradeAvailable": bool(app["upgrade_available"]) if "upgrade_available" in app else None}
        parts = [c for c in load.get("container_details") or [] if isinstance(c, dict)]
        for c in parts or [{"id": app.get("id") or name, "service_name": name, "image": version, "state": state}]:
            now = str(c.get("state") or state)
            out.append({"id": str(c.get("id") or "")[:12], "name": str(c.get("service_name") or c.get("name") or name), "image": str(c.get("image") or version),
                        "state": now.lower(), "status": now, **shared})
    return out


def fetch_truenas_apps(host: str, api_key: str, timeout: float = 5.0) -> dict[str, Any]:
    """The apps for the containers card."""
    h, k = str(host or "").strip().rstrip("/"), str(api_key or "").strip()
    if not h or not k:
        return {"ok": False, "source": "truenas", "error": "TrueNAS SCALE host or API key not configured", "apps": []}
    try:
        raw = _ask_apps(h if h.startswith(("http://", "https://")) else f"https://{url_host(h)}", k, timeout)
    except Exception as exc:
        return {"ok": False, "source": "truenas", "error": str(exc), "apps": []}
    apps: list[dict[str, Any]] = []
    for item in raw:
        state = str(item.get("state") or item.get("status") or "UNKNOWN").upper()
        meta = item.get("metadata") if isinstance(item.get("metadata"), dict) else {}
        apps.append({
            "name": str(item.get("name") or item.get("id") or "").strip(),
            "state": state,
            "running": state in ("RUNNING", "ACTIVE", "DEPLOYING"),
            "version": str(item.get("human_version") or item.get("version") or meta.get("app_version") or "").strip(),
            "portals": _portals(item)[:4],
            "ports": [f"{p}->{inside}/{proto}" for p, inside, proto in _host_ports(item)][:6],
            "host": h.replace("https://", "").replace("http://", "").split("/")[0],
            "kind": "truenas",
        })
    return {"ok": True, "source": "truenas", "host": h, "total": len(apps), "running": sum(1 for a in apps if a["running"]), "apps": apps}
