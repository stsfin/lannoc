#!/usr/bin/env python3
"""
Zero-dependency Python 3.12 stdlib RMM / MSP API client for Z9 Control Center:
1. Syncro MSP REST API v1 (https://<subdomain>.syncromsp.com/api/v1)
2. Datto RMM API v2 (OAuth2 password grant -> /api/v2/account/devices & /alerts/open)
"""

from __future__ import annotations

import base64
import json
import ssl
import threading
import time
import urllib.parse
import urllib.request
from typing import Any

_datto_tok_lock = threading.Lock()
_datto_tok_cache: dict[str, Any] = {"key": "", "token": "", "exp": 0.0}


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
        assets_resp = _http_json(f"{base}/api/v1/customer_assets?page=1", hdrs, timeout=timeout)
        raw_assets = assets_resp.get("assets") if isinstance(assets_resp, dict) else []
        devices: list[dict[str, Any]] = []
        for a in (raw_assets or [])[:150]:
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
                "online": bool(rmm.get("online", True)),
                "portalUrl": f"{base}/customer_assets/{a.get('id')}" if a.get("id") else base,
            })

        alerts: list[dict[str, Any]] = []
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
        except Exception:
            pass

        return {
            "ok": True,
            "configured": True,
            "provider": "syncro",
            "url": base,
            "total": len(devices),
            "online": sum(1 for d in devices if d["online"]),
            "devices": devices,
            "alerts": alerts,
            "checkedAt": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        }
    except Exception as exc:
        return {"ok": False, "configured": True, "provider": "syncro", "url": base, "error": str(exc), "devices": [], "alerts": []}


# ---------------------------------------------------------------------------
# 2. Datto RMM API v2 (OAuth2 Password Grant)
# ---------------------------------------------------------------------------

def _datto_get_token(base: str, api_key: str, api_secret: str, timeout: float = 8.0) -> str:
    cache_key = f"{base}|{api_key}"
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

        dev_resp = _http_json(f"{base}/api/v2/account/devices?max=150", hdrs, timeout=timeout)
        raw_devs = dev_resp.get("devices") if isinstance(dev_resp, dict) else []
        devices: list[dict[str, Any]] = []
        for d in (raw_devs or [])[:150]:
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
        except Exception:
            pass

        return {
            "ok": True,
            "configured": True,
            "provider": "datto",
            "url": base,
            "total": len(devices),
            "online": sum(1 for d in devices if d["online"]),
            "devices": devices,
            "alerts": alerts,
            "checkedAt": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        }
    except Exception as exc:
        return {"ok": False, "configured": True, "provider": "datto", "url": base, "error": str(exc), "devices": [], "alerts": []}


# ── Routes (/api/v30/rmm: Syncro MSP and Datto RMM) ──

def _route_rmm(req: Any) -> None:
    saved = req.settings()
    req.send(200, {"ok": True, "syncro": fetch_syncro_msp(saved), "datto": fetch_datto_rmm(saved)})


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
    req.send(200, {"ok": True, "syncro": fetch_syncro_msp(cur), "datto": fetch_datto_rmm(cur)})


ROUTES = [
    ("GET",  "/api/v30/rmm",         _route_rmm,         None),
    ("POST", "/api/v30/rmm/config",  _route_rmm_config,  None),
]
