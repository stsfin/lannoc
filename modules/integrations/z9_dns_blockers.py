"""AdGuard Home and Pi-hole (/api/dns-guard, /api/v28/dns-blocker*): how many questions they answered and blocked."""
from __future__ import annotations

import base64
import json
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Any

from z9_common import secret_for
from z9_client_sync import ask_device_json, login_refused, not_this_service, refusal
from z9_common import build_base_url, KeyedError, to_float
from z9_router import error_answer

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


def _no_pihole_6() -> KeyedError:
    return KeyedError("piholeErrVersion", "No Pi-hole 6 answered at this address. Z9 Control Center works with Pi-hole 6 and newer: update an older one, or check the address.")


def _fetch_pihole(base_url: str, password: str) -> dict[str, Any]:
    """Pi-hole 6 and newer: signs in with the password (or an app password), reads and signs out, since it allows only a few
    sessions at a time. Version 5 is not supported: it takes its token only in the web address, where logs keep it."""
    base, password = _blocker_base(base_url), (password or "").strip()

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
            raise _no_pihole_6()
        if password and not session.get("valid"):
            raise login_refused()
        sid = str(session.get("sid") or "")
        summary = ask("stats/summary", sid)
        queries, gravity = summary.get("queries"), summary.get("gravity") or {}
        if not isinstance(queries, dict):
            raise _no_pihole_6()
        try:
            state = ask("dns/blocking", sid).get("blocking")
        except KeyedError:
            state = None
        total_q, blocked_q = int(to_float(queries.get("total")) or 0), int(to_float(queries.get("blocked")) or 0)
        share = to_float(queries.get("percent_blocked"))
        return {
            "ok": True, "provider": "pihole", "url": base, "version": "v6",
            "protectionEnabled": state if isinstance(state, bool) else {"enabled": True, "disabled": False}.get(state),
            "totalQueries": total_q, "blockedQueries": blocked_q,
            "blockedPct": round(share if share is not None else (blocked_q / total_q * 100.0 if total_q else 0.0), 1),
            "domainsBlocked": int(to_float(gravity.get("domains_being_blocked")) or 0), "avgProcessingMs": 0.0,
            "topBlocked": names(more("stats/top_domains?blocked=true&count=10", "domains")),
            "topQueried": names(more("stats/top_domains?count=10", "domains")),
            "topClients": [{"ip": str(r.get("ip") or ""), "name": str(r.get("name") or r.get("ip") or ""), "queries": int(r.get("count") or 0)}
                           for r in more("stats/top_clients?count=20", "clients")],
            "checkedAt": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        }
    except KeyedError as exc:
        if exc.key == "errNotThisService" or exc.params.get("status") in (400, 404, 405):  # version 5 answers so, with a page of its own
            raise _no_pihole_6() from exc
        raise
    finally:
        if sid:
            try:
                ask("auth", sid, method="DELETE")
            except KeyedError:
                pass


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
        url = str(body.get("url") or "").strip()[:240]
        old = cur.get("dnsGuard") if isinstance(cur.get("dnsGuard"), dict) else {}
        if prov != "none" and not body.get("secret"):  # what is saved goes only to the address it was saved for
            if cur.get("dnsBlockerSecret"):
                secret_for("", cur["dnsBlockerSecret"], url, cur.get("dnsBlockerUrl"))
            else:
                secret_for("", old.get("token"), url, old.get("url"))
        cur["dnsBlockerProvider"] = prov
        cur["dnsBlockerUrl"] = url
        cur["dnsBlockerUser"] = str(body.get("user") or "").strip()[:120]
        sec = str(body.get("secret") or "")
        if sec or prov == "none":
            cur["dnsBlockerSecret"] = sec[:256]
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


# HTTP routes (modules/core/z9_router.py)
ROUTES = [
    ("POST", "/api/dns-guard", _route_dns_guard, None),
    ("GET", "/api/v28/dns-blocker", _route_dns_blocker, None),
    ("POST", "/api/v28/dns-blocker/config", _route_dns_blocker_save, None),
]
