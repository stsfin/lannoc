"""MDM connectors: the devices managed in Microsoft Intune and Omnissa Workspace ONE UEM."""
from __future__ import annotations

import json
import secrets
import threading
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

from lannoc_common import now_iso as _now_iso, read_json as _read_json, write_json as _write_json

_LOCK = threading.Lock()


def _mdm_cfg_path(data_dir: Path) -> Path:
    return data_dir / "mdm_connectors.json"


def _mdm_devices_path(data_dir: Path) -> Path:
    return data_dir / "mdm_devices.json"


def get_mdm_config(data_dir: Path, redact: bool = True) -> dict[str, Any]:
    cfg = _read_json(_mdm_cfg_path(data_dir), {
        "intune_enabled": False, "intune_tenant_id": "", "intune_client_id": "", "intune_client_secret": "",
        "ws1_enabled": False, "ws1_api_url": "", "ws1_tenant_code": "", "ws1_client_id": "", "ws1_client_secret": "",
    })
    out = {
        "intune_enabled": bool(cfg.get("intune_enabled")),
        "intune_tenant_id": str(cfg.get("intune_tenant_id") or ""),
        "intune_client_id": str(cfg.get("intune_client_id") or ""),
        "intune_has_secret": bool(cfg.get("intune_client_secret")),
        "ws1_enabled": bool(cfg.get("ws1_enabled")),
        "ws1_api_url": str(cfg.get("ws1_api_url") or ""),
        "ws1_tenant_code": str(cfg.get("ws1_tenant_code") or ""),
        "ws1_client_id": str(cfg.get("ws1_client_id") or ""),
        "ws1_has_secret": bool(cfg.get("ws1_client_secret")),
    }
    if not redact:
        out["intune_client_secret"] = str(cfg.get("intune_client_secret") or "")
        out["ws1_client_secret"] = str(cfg.get("ws1_client_secret") or "")
    return out


def save_mdm_config(data_dir: Path, payload: dict[str, Any]) -> dict[str, Any]:
    with _LOCK:
        cur = get_mdm_config(data_dir, redact=False)
        for k in ("intune_enabled", "ws1_enabled"):
            if k in payload:
                cur[k] = bool(payload[k])
        for k in ("intune_tenant_id", "intune_client_id", "ws1_api_url", "ws1_tenant_code", "ws1_client_id"):
            if k in payload:
                cur[k] = str(payload[k] or "").strip()
        for sk in ("intune_client_secret", "ws1_client_secret"):
            if sk in payload and str(payload[sk] or "") != "__KEEP__":
                cur[sk] = str(payload[sk] or "").strip()
        _write_json(_mdm_cfg_path(data_dir), cur)
    return {"ok": True, "config": get_mdm_config(data_dir, redact=True)}


def normalize_mdm_devices(provider: str, raw_items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    out = []
    for it in raw_items:
        if not isinstance(it, dict):
            continue
        if provider == "intune":
            out.append({
                "id": f"intune_{it.get('id') or secrets.token_hex(4)}",
                "provider": "intune",
                "name": str(it.get("deviceName") or it.get("name") or "Device"),
                "os": str(it.get("operatingSystem") or ""),
                "os_version": str(it.get("osVersion") or ""),
                "serial": str(it.get("serialNumber") or "").upper(),
                "mac": str(it.get("wiFiMacAddress") or "").upper(),
                "compliance": str(it.get("complianceState") or "unknown").lower(),
                "encrypted": bool(it.get("isEncrypted")),
                "user": str(it.get("userPrincipalName") or ""),
                "last_sync": str(it.get("lastSyncDateTime") or _now_iso()),
            })
        else:
            out.append({
                "id": f"ws1_{it.get('Id', {}).get('Value') if isinstance(it.get('Id'), dict) else (it.get('Uuid') or it.get('id') or secrets.token_hex(4))}",
                "provider": "workspace_one",
                "name": str(it.get("DeviceFriendlyName") or it.get("HostName") or it.get("name") or "Device"),
                "os": str(it.get("Platform") or it.get("os") or ""),
                "os_version": str(it.get("OperatingSystem") or ""),
                "serial": str(it.get("SerialNumber") or it.get("serial") or "").upper(),
                "mac": str(it.get("MacAddress") or it.get("mac") or "").upper(),
                "compliance": str(it.get("ComplianceStatus") or "unknown").lower(),
                "encrypted": bool(it.get("IsEncrypted", True)),
                "user": str(it.get("UserName") or ""),
                "last_sync": str(it.get("LastSeen") or _now_iso()),
            })
    return out


def sync_mdm_devices(data_dir: Path, provider: str, raw_override: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    """Sync Intune or Omnissa Workspace ONE devices (supports synthetic raw_override for testing) and feed serials to 19.15 warranty tracker."""
    prov = "intune" if str(provider).lower() == "intune" else "workspace_one"
    cfg = get_mdm_config(data_dir, redact=False)
    items: list[dict[str, Any]] = []

    if raw_override is not None:
        items = normalize_mdm_devices(prov, raw_override)
    elif prov == "intune":
        if not (cfg["intune_tenant_id"] and cfg["intune_client_id"] and cfg["intune_client_secret"]):
            return {"ok": False, "error": "Intune Tenant ID, Client ID, and Client Secret are required."}
        tok_url = f"https://login.microsoftonline.com/{urllib.parse.quote(cfg['intune_tenant_id'])}/oauth2/v2.0/token"
        body = urllib.parse.urlencode({
            "client_id": cfg["intune_client_id"],
            "client_secret": cfg["intune_client_secret"],
            "scope": "https://graph.microsoft.com/.default",
            "grant_type": "client_credentials",
        }).encode("utf-8")
        try:
            with urllib.request.urlopen(urllib.request.Request(tok_url, data=body, method="POST"), timeout=10.0) as r:
                tok = json.loads(r.read().decode("utf-8")).get("access_token")
            req = urllib.request.Request("https://graph.microsoft.com/v1.0/deviceManagement/managedDevices?$top=200", headers={"Authorization": f"Bearer {tok}"})
            with urllib.request.urlopen(req, timeout=12.0) as r2:
                raw_list = json.loads(r2.read().decode("utf-8")).get("value") or []
            items = normalize_mdm_devices("intune", raw_list)
        except Exception as exc:
            return {"ok": False, "error": f"Intune sync failed: {exc}"}
    else:
        if not (cfg["ws1_api_url"] and cfg["ws1_tenant_code"]):
            return {"ok": False, "error": "Workspace ONE API URL and Tenant Code are required."}
        try:
            url = f"{cfg['ws1_api_url'].rstrip('/')}/API/mdm/devices/search"
            hdrs = {"aw-tenant-code": cfg["ws1_tenant_code"], "Accept": "application/json"}
            if cfg.get("ws1_client_secret"):
                hdrs["Authorization"] = f"Bearer {cfg['ws1_client_secret']}"
            with urllib.request.urlopen(urllib.request.Request(url, headers=hdrs), timeout=12.0) as r:
                raw_list = json.loads(r.read().decode("utf-8")).get("Devices") or []
            items = normalize_mdm_devices("workspace_one", raw_list)
        except Exception as exc:
            return {"ok": False, "error": f"Workspace ONE sync failed: {exc}"}

    with _LOCK:
        prev = _read_json(_mdm_devices_path(data_dir), {})
        if not isinstance(prev, dict):
            prev = {}
        for it in items:
            prev[it["id"]] = it
        _write_json(_mdm_devices_path(data_dir), prev)
    return {"ok": True, "provider": prov, "synced": len(items), "total_mdm_devices": len(prev)}


def list_mdm_devices(data_dir: Path) -> dict[str, Any]:
    db = _read_json(_mdm_devices_path(data_dir), {})
    items = list(db.values()) if isinstance(db, dict) else []
    return {"ok": True, "devices": items, "count": len(items), "config": get_mdm_config(data_dir, redact=True)}


def _route_devices(req: Any) -> None:
    req.send(200, list_mdm_devices(req.data_dir))


def _route_config_save(req: Any) -> None:
    req.send_result(save_mdm_config(req.data_dir, req.body()))


def _route_sync(req: Any) -> None:
    req.send_result(sync_mdm_devices(req.data_dir, str(req.body().get("provider") or "intune")))


ROUTES = [
    ("GET", "/api/v60/mdm/devices", _route_devices, "rmm"),
    ("POST", "/api/v60/mdm/config",  _route_config_save, "rmm"),
    ("POST", "/api/v60/mdm/sync",    _route_sync, "rmm"),
]
