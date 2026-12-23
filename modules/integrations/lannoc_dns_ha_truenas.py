"""AdGuard/Pi-hole DNS blocker stats, TrueNAS pool telemetry, and Home Assistant power sensors.
Extracted from modules/core/lannoc_core_features.py.
"""
from __future__ import annotations

import base64
import collections
import concurrent.futures
import datetime
import http.client
import json
import os
import re
import secrets
import shutil
import socket
import ssl
import struct
import subprocess
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any, Callable

from lannoc_client_sync import ask_device_json, login_refused, not_this_service, refusal
from lannoc_common import KeyedError, build_base_url, to_float
from lannoc_router import error_answer
from lannoc_common import now_iso as _now_iso, read_json as _read_json, write_json as _write_json

# ---------------------------------------------------------------------------
# 1. AdGuard Home & Pi-hole Live DNS Integration
# ---------------------------------------------------------------------------

_dns_cache_lock = threading.Lock()
_dns_cache: dict[str, Any] = {"ts": 0.0, "key": "", "data": None}


def _ask(service: str, url: str, headers: dict[str, str] | None = None, body: Any = None, method: str = "GET") -> dict[str, Any]:
    data = None if body is None else json.dumps(body).encode("utf-8")
    req = urllib.request.Request(url, data=data, method=method, headers={"Accept": "application/json", "Content-Type": "application/json", **(headers or {})})
    out = ask_device_json(service, req, 4.5)
    if not isinstance(out, dict):
        raise not_this_service(service)
    return out


def _blocker_base(url: str) -> str:
    """The address without the path of the web page, which people copy along from the browser."""
    base, _ = build_base_url(url, "http")
    if not base:
        raise KeyedError("hwErrHost", "Enter the device's host name or IP address.")
    return base


def _fetch_adguard(base_url: str, username: str, password: str) -> dict[str, Any]:
    base = _blocker_base(base_url)
    hdrs: dict[str, str] = {}
    if username or password:
        tok = base64.b64encode(f"{username}:{password}".encode("utf-8")).decode("ascii")
        hdrs["Authorization"] = f"Basic {tok}"

    stats = _ask("AdGuard Home", f"{base}/control/stats", hdrs)
    if "num_dns_queries" not in stats:
        raise not_this_service("AdGuard Home")
    status = {}
    try:
        status = _ask("AdGuard Home", f"{base}/control/status", hdrs)
    except (OSError, ValueError):
        pass

    total_q = int(stats.get("num_dns_queries") or 0)
    blocked_q = int(stats.get("num_blocked_filtering") or 0)
    blocked_pct = round((blocked_q / total_q) * 100.0, 1) if total_q > 0 else 0.0
    avg_ms = round(float(stats.get("avg_processing_time") or 0.0) * 1000.0, 1)

    def _top_list(raw_items: Any, key_name: str = "domain") -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        if isinstance(raw_items, list):
            for entry in raw_items[:12]:
                if isinstance(entry, dict):
                    for k, v in entry.items():
                        out.append({key_name: str(k), "count": int(v or 0)})
        return out

    top_clients_raw = stats.get("top_clients") or []
    top_clients: list[dict[str, Any]] = []
    if isinstance(top_clients_raw, list):
        for entry in top_clients_raw[:25]:
            if isinstance(entry, dict):
                for k, v in entry.items():
                    top_clients.append({"ip": str(k), "name": str(k), "queries": int(v or 0)})

    return {
        "ok": True,
        "provider": "adguard",
        "url": base,
        "version": str(status.get("version") or ""),
        "protectionEnabled": status.get("protection_enabled"),
        "totalQueries": total_q,
        "blockedQueries": blocked_q,
        "blockedPct": blocked_pct,
        "avgProcessingMs": avg_ms,
        "topBlocked": _top_list(stats.get("top_blocked_domains"), "domain"),
        "topQueried": _top_list(stats.get("top_queried_domains"), "domain"),
        "topClients": top_clients,
        "checkedAt": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
    }


def _pihole_result(base: str, version: str, enabled: bool | None, total: Any, blocked: Any, pct: Any, domains: Any, **lists: list[dict[str, Any]]) -> dict[str, Any]:
    total_q, blocked_q = int(to_float(total) or 0), int(to_float(blocked) or 0)
    share = to_float(pct)
    return {
        "ok": True, "provider": "pihole", "url": base, "version": version, "protectionEnabled": enabled, "totalQueries": total_q, "blockedQueries": blocked_q,
        "blockedPct": round(share if share is not None else (blocked_q / total_q * 100.0 if total_q else 0.0), 1), "domainsBlocked": int(to_float(domains) or 0),
        "avgProcessingMs": 0.0, "topBlocked": lists["top_blocked"], "topQueried": lists["top_queried"], "topClients": lists["top_clients"],
        "checkedAt": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
    }


def _pihole_v6(base: str, password: str) -> dict[str, Any] | None:
    """Pi-hole 6: signs in with the password (or an app password), reads and signs out, since it allows only a few sessions at a
    time. None: this is no Pi-hole 6."""
    def ask(path: str, sid: str = "", **kw: Any) -> dict[str, Any]:
        return _ask("Pi-hole", f"{base}/api/{path}", {"X-FTL-SID": sid} if sid else {}, **kw)

    def more(path: str, key: str) -> list[dict[str, Any]]:
        try:
            rows = ask(path, sid).get(key)
        except KeyedError:  # the numbers count without them
            return []
        return [r for r in rows if isinstance(r, dict)] if isinstance(rows, list) else []

    def names(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
        return [{"domain": str(r.get("domain") or ""), "count": int(r.get("count") or 0)} for r in rows]

    sid = ""
    try:
        session = ask("auth", body={"password": password}, method="POST").get("session") if password else {}
        if not isinstance(session, dict):
            return None
        if password and not session.get("valid"):
            raise login_refused()
        sid = str(session.get("sid") or "")
        summary = ask("stats/summary", sid)
        queries, gravity = summary.get("queries"), summary.get("gravity") or {}
        if not isinstance(queries, dict):
            return None
        try:
            state = ask("dns/blocking", sid).get("blocking")
        except KeyedError:
            state = None
        return _pihole_result(base, "v6", {"enabled": True, "disabled": False}.get(state) if not isinstance(state, bool) else state,
                              queries.get("total"), queries.get("blocked"), queries.get("percent_blocked"), gravity.get("domains_being_blocked"),
                              top_blocked=names(more("stats/top_domains?blocked=true&count=10", "domains")), top_queried=names(more("stats/top_domains?count=10", "domains")),
                              top_clients=[{"ip": str(r.get("ip") or ""), "name": str(r.get("name") or r.get("ip") or ""), "queries": int(r.get("count") or 0)}
                                       for r in more("stats/top_clients?count=20", "clients")])
    except KeyedError as exc:
        if exc.key == "errNotThisService" or exc.params.get("status") in (400, 404, 405):  # version 5 answers so, with a page of its own
            return None
        raise
    finally:
        if sid:
            try:
                ask("auth", sid, method="DELETE")
            except KeyedError:
                pass


def _fetch_pihole(base_url: str, api_token: str) -> dict[str, Any]:
    base, tok = _blocker_base(base_url), (api_token or "").strip()
    # Version 6 first: it takes the password in the request's body. Version 5 only knows its token in the address.
    res = _pihole_v6(base, tok)
    if res:
        return res
    q_auth = f"&auth={urllib.parse.quote(tok)}" if tok else ""
    data = ask_device_json("Pi-hole", urllib.request.Request(f"{base}/admin/api.php?summaryRaw&topItems=10&getQuerySources=15{q_auth}", headers={"Accept": "application/json"}), 4.5)
    if data == []:  # what version 5 says to a missing or wrong token
        raise KeyedError("errTokenRefused", "Pi-hole refused the token. Create or copy a new one and save it in Settings.", {"service": "Pi-hole"})
    if not isinstance(data, dict) or not ("dns_queries_today" in data or "ads_blocked_today" in data):
        raise not_this_service("Pi-hole")

    def rows(key: str) -> list[tuple[str, int]]:
        d = data.get(key)
        return [(str(k), int(v or 0)) for k, v in d.items()][:25] if isinstance(d, dict) else []

    clients = []
    for who, n in rows("top_sources"):
        name, _, ip = who.partition("|")
        clients.append({"ip": (ip or name).strip(), "name": name.strip() or ip.strip(), "queries": n})
    return _pihole_result(base, "v5", str(data.get("status") or "enabled").lower() == "enabled", data.get("dns_queries_today"), data.get("ads_blocked_today"),
                          data.get("ads_percentage_today"), data.get("domains_being_blocked"), top_blocked=[{"domain": d, "count": n} for d, n in rows("top_ads")],
                          top_queried=[{"domain": d, "count": n} for d, n in rows("top_queries")], top_clients=clients)


def fetch_dns_guard_stats(cfg: dict[str, Any]) -> dict[str, Any]:
    """The numbers of one blocker: {"type", "url", "token"}, where AdGuard Home's token is user:password."""
    url, token = str(cfg.get("url") or "").strip(), str(cfg.get("token") or "").strip()
    if not url:
        raise KeyedError("hwErrHost", "Enter the device's host name or IP address.")
    if str(cfg.get("type") or "pihole").strip().lower() == "adguard":
        user, _, password = token.partition(":")
        res = _fetch_adguard(url, user, password)
    else:
        res = _fetch_pihole(url, token)
    return {**res, "type": res["provider"], "domainsBlocked": res.get("domainsBlocked", 0)}


def fetch_dns_blocker_stats(settings: dict[str, Any], force: bool = False) -> dict[str, Any]:
    """Fetch live AdGuard Home or Pi-hole DNS statistics based on saved settings."""
    provider = str(settings.get("dnsBlockerProvider") or "none").strip().lower()
    url = str(settings.get("dnsBlockerUrl") or "").strip()
    user = str(settings.get("dnsBlockerUser") or "").strip()
    secret = str(settings.get("dnsBlockerSecret") or "").strip()
    dg = settings.get("dnsGuard") if isinstance(settings.get("dnsGuard"), dict) else {}
    if (provider not in ("adguard", "pihole") or not url) and dg.get("enabled", bool(dg.get("url"))) and dg.get("url"):
        # Set up in the older "Pi-hole / AdGuard Home DNS" card, which is merged into this one.
        provider = "adguard" if str(dg.get("type") or "") == "adguard" else "pihole"
        url = str(dg.get("url") or "").strip()
        tok = str(dg.get("token") or "").strip()
        user, secret = (tok.split(":", 1) if provider == "adguard" and ":" in tok else ("", tok))

    if provider not in ("adguard", "pihole") or not url:
        return {"ok": False, "configured": False, "provider": "none", "error": "DNS Blocker not configured"}

    cache_key = f"{provider}|{url}|{user}"
    now = time.time()
    with _dns_cache_lock:
        if not force and _dns_cache["data"] and _dns_cache["key"] == cache_key and (now - _dns_cache["ts"]) < 15.0:
            return _dns_cache["data"]

    try:
        if provider == "adguard":
            res = _fetch_adguard(url, user, secret)
        else:
            res = _fetch_pihole(url, secret)
        res["configured"] = True
        with _dns_cache_lock:
            _dns_cache["ts"] = now
            _dns_cache["key"] = cache_key
            _dns_cache["data"] = res
        return res
    except Exception as exc:
        return {
            "configured": True,
            "provider": provider,
            "url": url,
            **refusal(exc),
        }



# ============================================================================

# ---------------------------------------------------------------------------
# 1. TrueNAS SCALE Storage Pool & ZFS Health
# ---------------------------------------------------------------------------

def fetch_truenas_pools(settings: dict[str, Any], ws_call_fn: Any = None, timeout: float = 5.0) -> dict[str, Any]:
    """Fetch ZFS storage pools from TrueNAS SCALE (WebSocket JSON-RPC 2.0 + REST fallback)."""
    integ = settings.get("integrations") if isinstance(settings.get("integrations"), dict) else {}
    host = str(integ.get("truenasHost") or settings.get("truenasHost") or "").strip()
    api_key = str(integ.get("truenasApiKey") or settings.get("truenasApiKey") or "").strip()
    if not host or not api_key:
        return {"ok": False, "configured": False, "pools": [], "error": "TrueNAS not configured"}

    raw_pools: Any = None
    err_msg = ""

    # Try WebSocket JSON-RPC (TrueNAS SCALE 25.04+) first if helper provided
    if callable(ws_call_fn):
        try:
            ws_base = host if host.startswith(("http://", "https://")) else f"https://{host}"
            raw_pools = ws_call_fn(ws_base.rstrip("/"), api_key, "pool.query", [])
        except Exception as exc:
            err_msg = str(exc)

    # Fallback: REST /api/v2.0/pool
    if not isinstance(raw_pools, list):
        base = host if host.startswith(("http://", "https://")) else f"https://{host}"
        base = base.rstrip("/")
        # Never http:// on its own: the key would cross the network readable, and TrueNAS cancels a key it gets that way.
        try:
            req = urllib.request.Request(
                f"{base}/api/v2.0/pool",
                headers={"Authorization": f"Bearer {api_key}", "Accept": "application/json"},
            )
            with urllib.request.urlopen(req, timeout=timeout, context=ssl._create_unverified_context()) as resp:
                raw_pools = json.loads(resp.read().decode("utf-8", errors="replace"))
        except Exception as exc:
            err_msg = str(exc)

    if not isinstance(raw_pools, list):
        return {"ok": False, "configured": True, "host": host, "pools": [], "error": err_msg or "Unable to query TrueNAS pools"}

    pools: list[dict[str, Any]] = []
    for p in raw_pools:
        if not isinstance(p, dict):
            continue
        size = int(p.get("size") or 0)
        allocated = int(p.get("allocated") or 0)
        free = int(p.get("free") or max(0, size - allocated))
        used_pct = round((allocated / size) * 100.0, 1) if size > 0 else 0.0
        scan = p.get("scan") if isinstance(p.get("scan"), dict) else {}
        status = str(p.get("status") or "UNKNOWN").upper()
        healthy = bool(p.get("healthy", status == "ONLINE"))
        pools.append({
            "id": p.get("id"),
            "name": str(p.get("name") or "pool"),
            "status": status,
            "healthy": healthy,
            "sizeBytes": size,
            "usedBytes": allocated,
            "freeBytes": free,
            "usedPct": used_pct,
            "scrubState": str(scan.get("state") or ""),
            "scrubErrors": int(scan.get("errors") or 0),
        })

    return {
        "ok": True,
        "configured": True,
        "host": host,
        "pools": pools,
        "checkedAt": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
    }


# ---------------------------------------------------------------------------
# 2. Home Assistant Live Power Sensors (W / kW) for Rack Designer
# ---------------------------------------------------------------------------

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


# ---------------------------------------------------------------------------
# 3. Custom Map Annotations & Wall-Jack Sticky Notes
# ---------------------------------------------------------------------------


# ── Routes (/api/v29: TrueNAS pools, Home Assistant power sensors) ──

def _route_truenas_pools(req: Any) -> None:
    saved = req.settings()
    try:
        from lannoc_ops import _truenas_ws_call as _tn_ws
    except Exception:
        _tn_ws = None
    req.send(200, fetch_truenas_pools(saved, ws_call_fn=_tn_ws))


def _route_ha_power_sensors(req: Any) -> None:
    req.send(200, fetch_ha_power_sensors(req.settings()))

def _route_dns_guard(req: Any) -> None:
    """Statistics of the DNS blocker: the one typed in the form, the saved dnsGuard, or the one of the DNS settings card."""
    try:
        body, saved = req.body(allow_empty=True), req.settings()
        cfg = body if body.get("url") else (saved.get("dnsGuard") or {})
        prov = str(saved.get("dnsBlockerProvider") or "none")
        if not (isinstance(cfg, dict) and cfg.get("url")) and prov in ("adguard", "pihole"):
            usr, sec = str(saved.get("dnsBlockerUser") or ""), str(saved.get("dnsBlockerSecret") or "")
            cfg = {"type": prov, "url": str(saved.get("dnsBlockerUrl") or ""), "token": f"{usr}:{sec}" if prov == "adguard" and usr else sec}
        req.send(200, fetch_dns_guard_stats(cfg))
    except Exception as exc:
        req.send(200, error_answer(exc, "dns-guard"))


def _route_dns_blocker(req: Any) -> None:
    force = str(req.query("force")).lower() in ("1", "true", "yes")
    req.send(200, fetch_dns_blocker_stats(req.settings(), force=force))


def _route_dns_blocker_save(req: Any) -> None:
    body = req.http._read_json_body(allow_empty=False) or {}
    prov = str(body.get("provider") or "none").strip().lower()
    if prov not in ("none", "adguard", "pihole"):
        raise ValueError("Invalid provider (expected none, adguard, or pihole)")

    def _save(cur: dict[str, Any]) -> dict[str, Any]:
        cur["dnsBlockerProvider"] = prov
        cur["dnsBlockerUrl"] = str(body.get("url") or "").strip()[:240]
        cur["dnsBlockerUser"] = str(body.get("user") or "").strip()[:120]
        sec = str(body.get("secret") or "")
        if sec or prov == "none":
            cur["dnsBlockerSecret"] = sec[:256]
        old = cur.get("dnsGuard") if isinstance(cur.get("dnsGuard"), dict) else {}
        if prov == "none" and old:
            cur["dnsGuard"] = {**old, "enabled": False}  # or the older card would switch it on again
        if prov != "none" and not cur.get("dnsBlockerSecret") and old.get("token"):
            # Carry the token over from the old Pi-hole / AdGuard card (merged into this one).
            tok = str(old["token"])
            if prov == "adguard" and ":" in tok:
                u, p = tok.split(":", 1)
                cur["dnsBlockerUser"] = cur.get("dnsBlockerUser") or u
                cur["dnsBlockerSecret"] = p
            else:
                cur["dnsBlockerSecret"] = tok
        return dict(cur)

    saved = req.update_settings(_save)
    stats = fetch_dns_blocker_stats(saved, force=True) if prov != "none" else {"ok": True, "configured": False, "provider": "none"}
    req.send(200, {"ok": True, "stats": stats})


ROUTES = [
    ("GET", "/api/v29/truenas-pools",     _route_truenas_pools,     None),
    ("GET", "/api/v29/ha-power-sensors",  _route_ha_power_sensors,  None),
    ("POST", "/api/dns-guard", _route_dns_guard, None),
    ("GET", "/api/v28/dns-blocker", _route_dns_blocker, None),
    ("POST", "/api/v28/dns-blocker/config", _route_dns_blocker_save, None),
]
