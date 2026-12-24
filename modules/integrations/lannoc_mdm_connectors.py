"""MDM connectors: the devices managed in Microsoft Intune and Omnissa Workspace ONE UEM."""
from __future__ import annotations

import json
import secrets
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

from lannoc_common import (KeyedError, build_base_url, now_iso, open_url, read_json as _read_json, secret_for, service_refused,
                           write_json as _write_json)

_LOCK = threading.Lock()
MAX_DEVICES = 50_000
SYNC_EVERY_SEC = 6 * 3600.0
NAMES = {"intune": "Microsoft Intune", "workspace_one": "Workspace ONE"}


def _mdm_cfg_path(data_dir: Path) -> Path:
    return data_dir / "mdm_connectors.json"


def _mdm_devices_path(data_dir: Path) -> Path:
    return data_dir / "mdm_devices.json"


def _state_path(data_dir: Path) -> Path:
    return data_dir / "mdm_sync_state.json"


def _state(data_dir: Path) -> dict[str, Any]:
    st = _read_json(_state_path(data_dir), {})
    return st if isinstance(st, dict) else {}


def _note(data_dir: Path, prov: str, **fields: Any) -> None:
    """Remembers how the last sync went: the page shows it, and the timer counts from it."""
    with _LOCK:
        st = _state(data_dir)
        st[prov] = {**(st.get(prov) or {}), **fields}
        _write_json(_state_path(data_dir), st)


def _web_address(url: str) -> str:
    if url and not build_base_url(url, "")[0]:
        raise KeyedError("cbErrUrl", "Enter the server address first, starting with http:// or https://.")
    return url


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
        "ws1_token_url": str(cfg.get("ws1_token_url") or ""),
        "ws1_has_secret": bool(cfg.get("ws1_client_secret")),
    }
    if not redact:
        out["intune_client_secret"] = str(cfg.get("intune_client_secret") or "")
        out["ws1_client_secret"] = str(cfg.get("ws1_client_secret") or "")
    return out


def save_mdm_config(data_dir: Path, payload: dict[str, Any]) -> dict[str, Any]:
    with _LOCK:
        old = get_mdm_config(data_dir, redact=False)
        cur = dict(old)
        for k in ("intune_enabled", "ws1_enabled"):
            if k in payload:
                cur[k] = payload[k] is True
        for k in ("intune_tenant_id", "intune_client_id", "ws1_api_url", "ws1_tenant_code", "ws1_client_id", "ws1_token_url"):
            if k in payload:
                cur[k] = str(payload[k] or "").strip()
        for k in ("ws1_api_url", "ws1_token_url"):
            _web_address(cur[k])
        for sk in ("intune_client_secret", "ws1_client_secret"):
            if sk in payload and str(payload[sk] or "") != "__KEEP__":
                cur[sk] = str(payload[sk] or "").strip()
            elif sk == "ws1_client_secret":  # the saved one goes only where it was meant to go
                for k in ("ws1_api_url", "ws1_token_url"):
                    if cur[k]:
                        secret_for("", old[sk], cur[k], old[k])
        _write_json(_mdm_cfg_path(data_dir), cur)
        # Without an address nothing can update these devices any more, and they would be billed for ever.
        gone = {p for p, k in (("intune", "intune_tenant_id"), ("workspace_one", "ws1_api_url")) if old[k] and not cur[k]}
        if gone:
            db = _read_json(_mdm_devices_path(data_dir), {})
            _write_json(_mdm_devices_path(data_dir), {k: v for k, v in db.items() if isinstance(v, dict) and v.get("provider") not in gone})
            _write_json(_state_path(data_dir), {k: v for k, v in _state(data_dir).items() if k not in gone})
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
                "encrypted": it.get("isEncrypted"),  # None: not said
                "user": str(it.get("userPrincipalName") or ""),
                "last_sync": str(it.get("lastSyncDateTime") or ""),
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
                "encrypted": it.get("IsEncrypted"),
                "user": str(it.get("UserName") or ""),
                "last_sync": str(it.get("LastSeen") or ""),
            })
    return out


def _ask(name: str, url: str, data: dict[str, str] | None = None, headers: dict[str, str] | None = None) -> dict[str, Any]:
    """The JSON answer, or a KeyedError with the reason. Redirects are not followed: the request carries a secret."""
    body = urllib.parse.urlencode(data).encode("utf-8") if data else None
    req = urllib.request.Request(url, data=body, headers={"Accept": "application/json", **(headers or {})}, method="POST" if data else "GET")
    try:
        with open_url(req, timeout=15.0) as r:
            raw = r.read().decode("utf-8", errors="replace")
        out = json.loads(raw) if raw.strip() else {}  # no content: no (more) devices
        if not isinstance(out, dict):
            raise ValueError("unexpected answer")
        return out
    except KeyedError:
        raise
    except urllib.error.HTTPError as exc:
        try:
            said = json.loads(exc.read().decode("utf-8", errors="replace"))
            err = said.get("error")
            why = err.get("message") if isinstance(err, dict) else said.get("error_description") or said.get("message") or err
        except (ValueError, AttributeError):
            why = ""
        raise service_refused(name, exc.code, why or exc.reason) from exc
    except (OSError, ValueError) as exc:
        raise KeyedError("v60ErrMdmSync", f"{name}: sync failed ({exc})", {"name": name, "detail": str(exc)}) from exc


def _token(name: str, url: str, client_id: str, secret: str, **more: str) -> str:
    got = _ask(name, url, data={"grant_type": "client_credentials", "client_id": client_id, "client_secret": secret, **more})
    if not got.get("access_token"):
        raise KeyedError("v60ErrMdmSync", f"{name}: sync failed (no access token)", {"name": name, "detail": "no access token"})
    return str(got["access_token"])


def _intune_devices(cfg: dict[str, Any]) -> list[dict[str, Any]]:
    name = NAMES["intune"]
    tok = _token(name, f"https://login.microsoftonline.com/{urllib.parse.quote(cfg['intune_tenant_id'], safe='')}/oauth2/v2.0/token",
                 cfg["intune_client_id"], cfg["intune_client_secret"], scope="https://graph.microsoft.com/.default")
    graph = "https://graph.microsoft.com/"
    url, found = graph + "v1.0/deviceManagement/managedDevices?$top=200", []
    while url:
        if not url.startswith(graph) or len(found) >= MAX_DEVICES:  # the token goes to Microsoft only
            raise KeyedError("v60ErrMdmSync", f"{name}: sync failed (unexpected next page)", {"name": name, "detail": "unexpected next page"})
        page = _ask(name, url, headers={"Authorization": f"Bearer {tok}"})
        found += page.get("value") or []
        url = str(page.get("@odata.nextLink") or "")
    return found


def _workspace_one_devices(cfg: dict[str, Any]) -> list[dict[str, Any]]:
    name = NAMES["workspace_one"]
    headers = {"aw-tenant-code": cfg["ws1_tenant_code"]}
    if cfg["ws1_client_id"]:  # OAuth: a client signs in and gets a token for an hour
        headers["Authorization"] = "Bearer " + _token(name, cfg["ws1_token_url"], cfg["ws1_client_id"], cfg["ws1_client_secret"])
    elif cfg["ws1_client_secret"]:
        headers["Authorization"] = f"Bearer {cfg['ws1_client_secret']}"
    found: list[dict[str, Any]] = []
    for n in range(MAX_DEVICES // 500):
        page = _ask(name, f"{cfg['ws1_api_url'].rstrip('/')}/API/mdm/devices/search?page={n}&pagesize=500", headers=headers)
        found += page.get("Devices") or []
        if not page.get("Devices") or len(found) >= int(page.get("Total") or 0):
            break
    return found


def _missing(cfg: dict[str, Any], prov: str) -> bool:
    need = ["intune_tenant_id", "intune_client_id", "intune_client_secret"] if prov == "intune" else ["ws1_api_url", "ws1_tenant_code"]
    if prov != "intune" and (cfg["ws1_client_id"] or cfg["ws1_token_url"]):
        need += ["ws1_client_id", "ws1_token_url", "ws1_client_secret"]
    return not all(cfg[k] for k in need)


def sync_mdm_devices(data_dir: Path, provider: str, raw_override: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    """Reads what the MDM manages now; that becomes the list. raw_override: the devices of a test instead."""
    prov = {"intune": "intune", "workspace_one": "workspace_one", "ws1": "workspace_one"}.get(str(provider).lower(), "")
    if not prov:
        raise KeyedError("errUnknownAction", f"Unknown provider: {str(provider)[:40]}")
    cfg = get_mdm_config(data_dir, redact=False)
    if raw_override is None and _missing(cfg, prov):
        raise KeyedError("v60ErrMdmFields", f"Fill in all the fields of {NAMES[prov]} first.", {"name": NAMES[prov]})
    _note(data_dir, prov, tried_ts=time.time())
    try:
        raw = raw_override if raw_override is not None else _intune_devices(cfg) if prov == "intune" else _workspace_one_devices(cfg)
    except KeyedError as exc:
        why = exc.refusal()
        _note(data_dir, prov, error={k: why[k] for k in ("error", "error_key", "error_params")})
        raise
    items = normalize_mdm_devices(prov, raw)

    with _LOCK:
        prev = _read_json(_mdm_devices_path(data_dir), {})
        if not isinstance(prev, dict):
            prev = {}
        prev = {k: v for k, v in prev.items() if isinstance(v, dict) and v.get("provider") != prov}
        for it in items:
            prev[it["id"]] = it
        _write_json(_mdm_devices_path(data_dir), prev)
    _note(data_dir, prov, synced_at=now_iso(), error=None)
    return {"ok": True, "provider": prov, "synced": len(items), "total_mdm_devices": len(prev)}


def list_mdm_devices(data_dir: Path) -> dict[str, Any]:
    db = _read_json(_mdm_devices_path(data_dir), {})
    items = list(db.values()) if isinstance(db, dict) else []
    return {"ok": True, "devices": items, "count": len(items), "config": get_mdm_config(data_dir, redact=True), "state": _state(data_dir)}


def sync_due_connectors(data_dir: Path, now: float | None = None) -> int:
    """Syncs the connectors that are on, every six hours. Returns how many were synced."""
    now, done, cfg, st = time.time() if now is None else now, 0, get_mdm_config(data_dir, redact=False), _state(data_dir)
    for prov, switch in (("intune", "intune_enabled"), ("workspace_one", "ws1_enabled")):
        if cfg[switch] and not _missing(cfg, prov) and now - float((st.get(prov) or {}).get("tried_ts") or 0) >= SYNC_EVERY_SEC:
            try:
                sync_mdm_devices(data_dir, prov)
                done += 1
            except KeyedError:
                pass  # kept in the state, and shown on the card
    return done


def _route_devices(req: Any) -> None:
    from lannoc_msp_fleet_data import customer_scope
    res = list_mdm_devices(req.data_dir)
    if customer_scope(req) is not None:  # the devices belong to no customer: only for a role that sees all
        res.update(devices=[], count=0)
    req.send(200, res)


def _route_config_save(req: Any) -> None:
    req.send_result(save_mdm_config(req.data_dir, req.body()))


def _route_sync(req: Any) -> None:
    req.send_result(sync_mdm_devices(req.data_dir, str(req.body().get("provider") or "")))


ROUTES = [
    ("GET", "/api/v60/mdm/devices", _route_devices, "rmm"),
    ("POST", "/api/v60/mdm/config",  _route_config_save, "rmm"),
    ("POST", "/api/v60/mdm/sync",    _route_sync, "rmm"),
]
