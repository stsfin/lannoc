#!/usr/bin/env python3
"""
Zero-dependency Python 3.12 stdlib RMM / MSP API client for Z9 Control Center:
1. Syncro MSP REST API v1 (https://<subdomain>.syncromsp.com/api/v1)
2. Datto RMM API v2 (OAuth2 password grant -> /api/v2/account/devices & /alerts/open)
"""

from __future__ import annotations

import base64
import hashlib
import json
import ssl
import threading
import time
import urllib.parse
import urllib.request
from typing import Any

from lannoc_common import Remembered
from lannoc_msp_fleet_data import customer_scope

_datto_tok_lock = threading.Lock()
_datto_tok_cache: dict[str, Any] = {"key": "", "token": "", "exp": 0.0}
_syncro_answer, _datto_answer = Remembered(60), Remembered(60)
_MAX_PAGES = 10


def _http_json(url: str, headers: dict[str, str] | None = None, method: str = "GET", body: bytes | None = None, timeout: float = 8.0) -> Any:
    parsed = urllib.parse.urlparse(str(url or ""))
    if parsed.scheme.lower() != "https" or not parsed.hostname:
        raise ValueError("Cloud RMM API URL must use https://")
    req = urllib.request.Request(url, data=body, headers={"Accept": "application/json", **(headers or {})}, method=method)
    ctx = ssl.create_default_context()
    with urllib.request.urlopen(req, timeout=timeout, context=ctx) as resp:
        raw = resp.read().decode("utf-8", errors="replace")
        return json.loads(raw) if raw.strip() else {}


# ---------------------------------------------------------------------------
# 1. Syncro MSP REST API v1
# ---------------------------------------------------------------------------

def fetch_syncro_msp(settings: dict[str, Any], timeout: float = 8.0) -> dict[str, Any]:
    cfg = settings.get("syncroMsp") if isinstance(settings.get("syncroMsp"), dict) else {}
    raw_url = str(cfg.get("url") or "").strip().rstrip("/")
    api_key = str(cfg.get("apiKey") or "").strip()
    if not raw_url or not api_key:
        return {"ok": False, "configured": False, "provider": "syncro", "devices": [], "alerts": []}

    if not raw_url.startswith(("http://", "https://")):
        if "." not in raw_url:
            raw_url = f"https://{raw_url}.syncromsp.com"
        else:
            raw_url = f"https://{raw_url}"
    base = raw_url.rstrip("/")
    hdrs = {"Authorization": f"Bearer {api_key}"}

    try:
        raw_assets: list[Any] = []
        total = 0
        for page in range(1, _MAX_PAGES + 1):  # Syncro sends 25 or so at a time
            resp = _http_json(f"{base}/api/v1/customer_assets?page={page}", hdrs, timeout=timeout)
            resp = resp if isinstance(resp, dict) else {}
            meta = resp.get("meta") if isinstance(resp.get("meta"), dict) else {}
            raw_assets += resp.get("assets") or []
            total = int(meta.get("total_entries") or 0)
            if not resp.get("assets") or page >= int(meta.get("total_pages") or 1):
                break
        devices: list[dict[str, Any]] = []
        for a in raw_assets:
            if not isinstance(a, dict):
                continue
            props = a.get("properties") if isinstance(a.get("properties"), dict) else {}
            rmm = a.get("rmm_store") if isinstance(a.get("rmm_store"), dict) else {}
            ip = str(props.get("internal_ip") or props.get("ip_address") or rmm.get("internal_ip") or "").strip()
            os_name = str(props.get("os") or props.get("operating_system") or a.get("asset_type") or "").strip()
            cust = a.get("customer") if isinstance(a.get("customer"), dict) else {}
            devices.append({
                "id": str(a.get("id") or ""),
                "name": str(a.get("name") or f"Asset #{a.get('id')}"),
                "site": str(cust.get("business_name") or a.get("customer_name") or ""),
                "ip": ip,
                "os": os_name,
                "type": str(a.get("asset_type") or ""),
                "serial": str(a.get("asset_serial") or ""),
                "online": rmm["online"] if isinstance(rmm.get("online"), bool) else None,  # no agent there: nobody knows
                "portalUrl": f"{base}/customer_assets/{a.get('id')}" if a.get("id") else base,
            })

        alerts: list[dict[str, Any]] = []
        alerts_error = ""
        try:
            al_resp = _http_json(f"{base}/api/v1/rmm_alerts?status=active", hdrs, timeout=timeout)
            raw_al = al_resp.get("rmm_alerts") if isinstance(al_resp, dict) else []
            for al in (raw_al or [])[:30]:
                if not isinstance(al, dict):
                    continue
                alerts.append({
                    "id": str(al.get("id") or ""),
                    "device": str(al.get("computer_name") or al.get("asset_id") or ""),
                    "message": str(al.get("description") or al.get("formatted_output") or "RMM Alert")[:180],
                    "createdAt": str(al.get("created_at") or ""),
                })
        except Exception as exc:
            alerts_error = str(exc)

        return {
            "ok": True,
            "configured": True,
            "provider": "syncro",
            "url": base,
            "total": max(total, len(devices)),
            "online": sum(1 for d in devices if d["online"]),
            "devices": devices,
            "alerts": alerts,
            "alertsError": alerts_error,
            "checkedAt": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        }
    except Exception as exc:
        return {"ok": False, "configured": True, "provider": "syncro", "url": base, "error": str(exc), "devices": [], "alerts": []}


# ---------------------------------------------------------------------------
# 2. Datto RMM API v2 (OAuth2 Password Grant)
# ---------------------------------------------------------------------------

def _datto_get_token(base: str, api_key: str, api_secret: str, timeout: float = 8.0) -> str:
    cache_key = f"{base}|{api_key}|{hashlib.sha256(api_secret.encode('utf-8')).hexdigest()}"
    now = time.time()
    with _datto_tok_lock:
        if _datto_tok_cache["key"] == cache_key and _datto_tok_cache["token"] and now < _datto_tok_cache["exp"]:
            return str(_datto_tok_cache["token"])

    basic = base64.b64encode(b"public-client:public").decode("ascii")
    form = urllib.parse.urlencode({
        "grant_type": "password",
        "username": api_key,
        "password": api_secret,
    }).encode("utf-8")
    res = _http_json(
        f"{base}/auth/oauth/token",
        headers={"Authorization": f"Basic {basic}", "Content-Type": "application/x-www-form-urlencoded"},
        method="POST",
        body=form,
        timeout=timeout,
    )
    tok = str(res.get("access_token") or "")
    if not tok:
        raise RuntimeError("Datto RMM OAuth2 token response missing access_token")
    ttl = max(60, int(res.get("expires_in") or 3600) - 120)
    with _datto_tok_lock:
        _datto_tok_cache["key"] = cache_key
        _datto_tok_cache["token"] = tok
        _datto_tok_cache["exp"] = now + ttl
    return tok


def fetch_datto_rmm(settings: dict[str, Any], timeout: float = 8.0) -> dict[str, Any]:
    cfg = settings.get("dattoRmm") if isinstance(settings.get("dattoRmm"), dict) else {}
    raw_url = str(cfg.get("url") or "").strip().rstrip("/")
    api_key = str(cfg.get("apiKey") or "").strip()
    api_secret = str(cfg.get("apiSecret") or "").strip()
    if not raw_url or not api_key or not api_secret:
        return {"ok": False, "configured": False, "provider": "datto", "devices": [], "alerts": []}

    if not raw_url.startswith(("http://", "https://")):
        raw_url = f"https://{raw_url}"
    base = raw_url.rstrip("/")

    try:
        tok = _datto_get_token(base, api_key, api_secret, timeout=timeout)
        hdrs = {"Authorization": f"Bearer {tok}"}

        raw_devs: list[Any] = []
        total = 0
        for page in range(_MAX_PAGES):
            resp = _http_json(f"{base}/api/v2/account/devices?max=250&page={page}", hdrs, timeout=timeout)
            resp = resp if isinstance(resp, dict) else {}
            det = resp.get("pageDetails") if isinstance(resp.get("pageDetails"), dict) else {}
            raw_devs += resp.get("devices") or []
            total = int(det.get("totalCount") or 0)
            if not resp.get("devices") or not det.get("nextPageUrl"):
                break
        devices: list[dict[str, Any]] = []
        for d in raw_devs:
            if not isinstance(d, dict):
                continue
            dt = d.get("deviceType") if isinstance(d.get("deviceType"), dict) else {}
            pm = d.get("patchManagement") if isinstance(d.get("patchManagement"), dict) else {}
            devices.append({
                "id": str(d.get("uid") or d.get("id") or ""),
                "name": str(d.get("hostname") or d.get("uid") or "Device"),
                "site": str(d.get("siteName") or ""),
                "ip": str(d.get("intIpAddress") or ""),
                "extIp": str(d.get("extIpAddress") or ""),
                "os": str(d.get("operatingSystem") or ""),
                "type": str(dt.get("category") or dt.get("type") or ""),
                "online": bool(d.get("online", False)),
                "rebootRequired": bool(d.get("rebootRequired", False)),
                "patchStatus": str(pm.get("patchStatus") or ""),
                "portalUrl": str(d.get("portalUrl") or base),
            })

        alerts: list[dict[str, Any]] = []
        alerts_error = ""
        try:
            al_resp = _http_json(f"{base}/api/v2/account/alerts/open?max=30", hdrs, timeout=timeout)
            raw_al = al_resp.get("alerts") if isinstance(al_resp, dict) else []
            for al in (raw_al or [])[:30]:
                if not isinstance(al, dict):
                    continue
                src = al.get("alertSourceInfo") if isinstance(al.get("alertSourceInfo"), dict) else {}
                ctx_msg = al.get("alertContext") if isinstance(al.get("alertContext"), dict) else {}
                alerts.append({
                    "id": str(al.get("alertUid") or ""),
                    "device": str(src.get("deviceName") or ""),
                    "message": str(al.get("alertMessage") or ctx_msg.get("type") or "Datto RMM Alert")[:180],
                    "priority": str(al.get("priority") or ""),
                    "createdAt": str(al.get("timestamp") or ""),
                })
        except Exception as exc:
            alerts_error = str(exc)

        return {
            "ok": True,
            "configured": True,
            "provider": "datto",
            "url": base,
            "total": max(total, len(devices)),
            "online": sum(1 for d in devices if d["online"]),
            "devices": devices,
            "alerts": alerts,
            "alertsError": alerts_error,
            "checkedAt": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        }
    except Exception as exc:
        return {"ok": False, "configured": True, "provider": "datto", "url": base, "error": str(exc), "devices": [], "alerts": []}


# ── Routes (/api/v30/rmm: Syncro MSP and Datto RMM) ──

def _public_config(saved: dict[str, Any]) -> dict[str, Any]:
    """What the settings card shows: the addresses, and whether a key is saved."""
    s, d = ((saved.get(k) if isinstance(saved.get(k), dict) else {}) for k in ("syncroMsp", "dattoRmm"))
    return {"syncro": {"url": str(s.get("url") or ""), "hasKey": bool(s.get("apiKey"))},
            "datto": {"url": str(d.get("url") or ""), "hasKey": bool(d.get("apiKey")), "hasSecret": bool(d.get("apiSecret"))}}


def _both(saved: dict[str, Any], fresh: bool) -> dict[str, Any]:
    return {"ok": True,
            "syncro": _syncro_answer.get(saved.get("syncroMsp"), lambda: fetch_syncro_msp(saved), fresh),
            "datto": _datto_answer.get(saved.get("dattoRmm"), lambda: fetch_datto_rmm(saved), fresh)}


def _route_rmm(req: Any) -> None:
    if not req.is_admin() and customer_scope(req) is not None:  # their customers are not ours: the list cannot be split by role
        none = {"ok": False, "configured": False, "devices": [], "alerts": []}
        req.send(200, {"ok": True, "syncro": {**none, "provider": "syncro"}, "datto": {**none, "provider": "datto"}})
        return
    req.send(200, _both(req.settings(), req.query("fresh") == "1"))


def _route_rmm_config_get(req: Any) -> None:
    if not req.is_admin():
        req.send(403, {"ok": False, "error": "Missing permission: settings:write"})
        return
    req.send(200, {"ok": True, "config": _public_config(req.settings())})


def _route_rmm_config(req: Any) -> None:
    body = req.body(allow_empty=False)

    def _mut(cur: dict[str, Any]) -> dict[str, Any]:
        if isinstance(body.get("syncro"), dict):
            s = body["syncro"]
            prev = cur.get("syncroMsp") if isinstance(cur.get("syncroMsp"), dict) else {}
            ak = str(s.get("apiKey") or "").strip()
            cur["syncroMsp"] = {
                "url": str(s.get("url") or "").strip()[:240],
                "apiKey": ak if (ak or not s.get("url")) else str(prev.get("apiKey") or ""),
            }
        if isinstance(body.get("datto"), dict):
            d = body["datto"]
            prev = cur.get("dattoRmm") if isinstance(cur.get("dattoRmm"), dict) else {}
            ak = str(d.get("apiKey") or "").strip()
            asec = str(d.get("apiSecret") or "").strip()
            cur["dattoRmm"] = {
                "url": str(d.get("url") or "").strip()[:240],
                "apiKey": ak if (ak or not d.get("url")) else str(prev.get("apiKey") or ""),
                "apiSecret": asec if (asec or not d.get("url")) else str(prev.get("apiSecret") or ""),
            }
        return cur
    cur = req.update_settings(_mut)
    req.send(200, {**_both(cur, True), "config": _public_config(cur)})


ROUTES = [
    ("GET",  "/api/v30/rmm",         _route_rmm,         None),
    ("GET",  "/api/v30/rmm/config",  _route_rmm_config_get, None),
    ("POST", "/api/v30/rmm/config",  _route_rmm_config,  None),
]
