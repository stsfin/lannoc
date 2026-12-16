#!/usr/bin/env python3
"""
LAN NOC v2.8.0 Backend Features (zero-dependency Python 3.12 stdlib):
1. AdGuard Home & Pi-hole (v5/v6) Live DNS Blocker Integration
2. Incident Timeline & Post-Mortem Log (auto-grouped outages + manual root-cause notes)
"""

from __future__ import annotations

import base64
import datetime
import json
import ssl
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

# ---------------------------------------------------------------------------
# 1. AdGuard Home & Pi-hole Live DNS Integration
# ---------------------------------------------------------------------------

_dns_cache_lock = threading.Lock()
_dns_cache: dict[str, Any] = {"ts": 0.0, "key": "", "data": None}


def _http_json(url: str, headers: dict[str, str] | None = None, timeout: float = 4.5) -> dict[str, Any]:
    req = urllib.request.Request(url, headers={"Accept": "application/json", **(headers or {})})
    ctx = ssl._create_unverified_context()
    with urllib.request.urlopen(req, timeout=timeout, context=ctx) as resp:
        raw = resp.read().decode("utf-8", errors="replace")
        return json.loads(raw) if raw.strip() else {}


def _fetch_adguard(base_url: str, username: str, password: str) -> dict[str, Any]:
    base = base_url.strip().rstrip("/")
    if not base.startswith(("http://", "https://")):
        base = "http://" + base
    hdrs: dict[str, str] = {}
    if username or password:
        tok = base64.b64encode(f"{username}:{password}".encode("utf-8")).decode("ascii")
        hdrs["Authorization"] = f"Basic {tok}"

    stats = _http_json(f"{base}/control/stats", hdrs)
    status = {}
    try:
        status = _http_json(f"{base}/control/status", hdrs)
    except Exception:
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
        "protectionEnabled": bool(status.get("protection_enabled", True)),
        "totalQueries": total_q,
        "blockedQueries": blocked_q,
        "blockedPct": blocked_pct,
        "avgProcessingMs": avg_ms,
        "topBlocked": _top_list(stats.get("top_blocked_domains"), "domain"),
        "topQueried": _top_list(stats.get("top_queried_domains"), "domain"),
        "topClients": top_clients,
        "checkedAt": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
    }


def _fetch_pihole(base_url: str, api_token: str) -> dict[str, Any]:
    base = base_url.strip().rstrip("/")
    if not base.startswith(("http://", "https://")):
        base = "http://" + base
    tok = (api_token or "").strip()

    # Try Pi-hole v5 API first (/admin/api.php)
    try:
        q_auth = f"&auth={urllib.parse.quote(tok)}" if tok else ""
        summary = _http_json(f"{base}/admin/api.php?summaryRaw{q_auth}")
        if isinstance(summary, dict) and ("dns_queries_today" in summary or "ads_blocked_today" in summary):
            total_q = int(summary.get("dns_queries_today") or 0)
            blocked_q = int(summary.get("ads_blocked_today") or 0)
            blocked_pct = round(float(summary.get("ads_percentage_today") or (blocked_q / total_q * 100.0 if total_q else 0.0)), 1)
            top_blocked: list[dict[str, Any]] = []
            top_queried: list[dict[str, Any]] = []
            top_clients: list[dict[str, Any]] = []
            if tok:
                try:
                    tops = _http_json(f"{base}/admin/api.php?topItems=10&getQuerySources=15{q_auth}")
                    for dom, cnt in (tops.get("top_ads") or {}).items():
                        top_blocked.append({"domain": str(dom), "count": int(cnt or 0)})
                    for dom, cnt in (tops.get("top_queries") or {}).items():
                        top_queried.append({"domain": str(dom), "count": int(cnt or 0)})
                    for cli, cnt in (tops.get("top_sources") or {}).items():
                        parts = str(cli).split("|")
                        ip = parts[-1].strip() if len(parts) > 1 else parts[0].strip()
                        name = parts[0].strip() or ip
                        top_clients.append({"ip": ip, "name": name, "queries": int(cnt or 0)})
                except Exception:
                    pass
            return {
                "ok": True,
                "provider": "pihole",
                "url": base,
                "version": "v5",
                "protectionEnabled": str(summary.get("status") or "enabled").lower() == "enabled",
                "totalQueries": total_q,
                "blockedQueries": blocked_q,
                "blockedPct": blocked_pct,
                "avgProcessingMs": 0.0,
                "topBlocked": top_blocked[:12],
                "topQueried": top_queried[:12],
                "topClients": top_clients[:25],
                "checkedAt": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            }
    except Exception:
        pass

    # Fallback: Pi-hole v6 REST API (/api/stats/summary)
    hdrs: dict[str, str] = {}
    if tok:
        hdrs["X-FTL-SID"] = tok
    summary = _http_json(f"{base}/api/stats/summary", hdrs)
    queries = summary.get("queries") if isinstance(summary.get("queries"), dict) else {}
    total_q = int(queries.get("total") or 0)
    blocked_q = int(queries.get("blocked") or 0)
    blocked_pct = round(float(queries.get("percent_blocked") or (blocked_q / total_q * 100.0 if total_q else 0.0)), 1)
    top_blocked = []
    top_queried = []
    top_clients = []
    try:
        tb = _http_json(f"{base}/api/stats/top_domains?blocked=true&count=10", hdrs)
        for item in (tb.get("domains") or [])[:12]:
            top_blocked.append({"domain": str(item.get("domain") or ""), "count": int(item.get("count") or 0)})
    except Exception:
        pass
    try:
        tq = _http_json(f"{base}/api/stats/top_domains?count=10", hdrs)
        for item in (tq.get("domains") or [])[:12]:
            top_queried.append({"domain": str(item.get("domain") or ""), "count": int(item.get("count") or 0)})
    except Exception:
        pass
    try:
        tc = _http_json(f"{base}/api/stats/top_clients?count=20", hdrs)
        for item in (tc.get("clients") or [])[:25]:
            top_clients.append({
                "ip": str(item.get("ip") or ""),
                "name": str(item.get("name") or item.get("ip") or ""),
                "queries": int(item.get("count") or 0),
            })
    except Exception:
        pass

    return {
        "ok": True,
        "provider": "pihole",
        "url": base,
        "version": "v6",
        "protectionEnabled": True,
        "totalQueries": total_q,
        "blockedQueries": blocked_q,
        "blockedPct": blocked_pct,
        "avgProcessingMs": 0.0,
        "topBlocked": top_blocked,
        "topQueried": top_queried,
        "topClients": top_clients,
        "checkedAt": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
    }


def fetch_dns_blocker_stats(settings: dict[str, Any], force: bool = False) -> dict[str, Any]:
    """Fetch live AdGuard Home or Pi-hole DNS statistics based on saved settings."""
    provider = str(settings.get("dnsBlockerProvider") or "none").strip().lower()
    url = str(settings.get("dnsBlockerUrl") or "").strip()
    user = str(settings.get("dnsBlockerUser") or "").strip()
    secret = str(settings.get("dnsBlockerSecret") or "").strip()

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
            "ok": False,
            "configured": True,
            "provider": provider,
            "url": url,
            "error": str(exc),
        }


# ---------------------------------------------------------------------------
# 2. Incident Timeline & Post-Mortem Log
# ---------------------------------------------------------------------------

_incidents_lock = threading.Lock()


def _incidents_file(data_dir: Path) -> Path:
    return data_dir / "incidents.json"


def _load_incidents_raw(data_dir: Path) -> list[dict[str, Any]]:
    fp = _incidents_file(data_dir)
    if fp.is_file():
        try:
            raw = json.loads(fp.read_text(encoding="utf-8-sig"))
            if isinstance(raw, list):
                return [x for x in raw if isinstance(x, dict)]
        except Exception:
            pass
    return []


def _save_incidents_raw(data_dir: Path, items: list[dict[str, Any]]) -> None:
    items_sorted = sorted(items, key=lambda x: str(x.get("startedAt") or ""), reverse=True)[:150]
    _incidents_file(data_dir).write_text(json.dumps(items_sorted, indent=2), encoding="utf-8")


def _parse_iso_ts(val: str) -> float:
    if not val:
        return 0.0
    try:
        s = val.replace("Z", "+00:00")
        return datetime.datetime.fromisoformat(s).timestamp()
    except Exception:
        return 0.0


def sync_incidents_from_history(
    data_dir: Path,
    history_payload: dict[str, Any] | None,
    topology: dict[str, Any] | None,
) -> list[dict[str, Any]]:
    """Auto-group recent outage events from history into incidents without duplicating existing ones."""
    with _incidents_lock:
        incidents = _load_incidents_raw(data_dir)
        existing_windows = {str(x.get("autoKey") or "") for x in incidents if x.get("autoKey")}
        node_labels = {
            str(n.get("id") or ""): str(n.get("label") or n.get("id") or "")
            for n in ((topology or {}).get("nodes") or [])
            if isinstance(n, dict)
        }

        events = list((history_payload or {}).get("events") or [])
        outage_events: list[tuple[float, dict[str, Any]]] = []
        for ev in events:
            if not isinstance(ev, dict):
                continue
            kind = str(ev.get("type") or ev.get("kind") or ev.get("event") or "").lower()
            msg = str(ev.get("message") or ev.get("summary") or "").lower()
            if any(w in kind for w in ("offline", "down", "outage")) or "went offline" in msg or "wan down" in msg:
                # History events carry "ts" as an ISO string ("2026-12-16T12:41:42+00:00"), older ones as epoch seconds.
                raw_ts = ev.get("ts")
                try:
                    ts = float(raw_ts or 0.0)
                except (TypeError, ValueError):
                    ts = _parse_iso_ts(str(raw_ts))
                ts = ts or _parse_iso_ts(str(ev.get("timestamp") or ev.get("time") or ""))
                if ts > 0:
                    outage_events.append((ts, ev))

        outage_events.sort(key=lambda x: x[0])

        # Group outage events within 15 minutes (900s) of each other
        groups: list[list[tuple[float, dict[str, Any]]]] = []
        for item in outage_events:
            if not groups or (item[0] - groups[-1][-1][0]) > 900.0:
                groups.append([item])
            else:
                groups[-1].append(item)

        changed = False
        for grp in groups[-25:]:
            start_ts = grp[0][0]
            end_ts = grp[-1][0]
            auto_key = f"auto-{int(start_ts // 900)}"
            if auto_key in existing_windows:
                continue
            affected_map: dict[str, str] = {}
            is_wan = False
            for _, ev in grp:
                nid = str(ev.get("nodeId") or ev.get("id") or "")
                lbl = str(ev.get("label") or node_labels.get(nid) or nid or "Network")
                if "wan" in str(ev.get("type") or "").lower() or "wan" in lbl.lower():
                    is_wan = True
                if nid or lbl:
                    affected_map[nid or lbl] = lbl
            affected = [{"id": k, "label": v} for k, v in list(affected_map.items())[:20]]
            sev = "critical" if (is_wan or len(affected) >= 3) else "warning"
            title = (
                f"WAN / Multi-Device Outage ({len(affected)} affected)"
                if is_wan or len(affected) >= 2
                else f"{affected[0]['label']} went offline"
                if affected
                else "Network Outage"
            )
            started_iso = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(start_ts))
            dur_min = max(1, int(round((end_ts - start_ts) / 60.0)))
            incidents.append({
                "id": f"inc-{int(start_ts)}-{len(incidents)}",
                "autoKey": auto_key,
                "autoGrouped": True,
                "title": title[:120],
                "severity": sev,
                "status": "resolved" if (time.time() - end_ts) > 1800 else "open",
                "startedAt": started_iso,
                "resolvedAt": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(end_ts)) if (time.time() - end_ts) > 1800 else "",
                "durationMin": dur_min,
                "affectedNodes": affected,
                "rootCause": "",
                "resolution": "",
            })
            existing_windows.add(auto_key)
            changed = True

        if changed:
            _save_incidents_raw(data_dir, incidents)
        return sorted(incidents, key=lambda x: str(x.get("startedAt") or ""), reverse=True)


def save_incident(data_dir: Path, payload: dict[str, Any]) -> dict[str, Any]:
    """Create or update an incident with post-mortem root cause & resolution notes."""
    if not isinstance(payload, dict):
        raise ValueError("Invalid incident payload")
    with _incidents_lock:
        incidents = _load_incidents_raw(data_dir)
        inc_id = str(payload.get("id") or "").strip()
        existing = next((x for x in incidents if x.get("id") == inc_id), None) if inc_id else None

        now_iso = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        sev = str(payload.get("severity") or (existing or {}).get("severity") or "warning").lower()
        if sev not in ("critical", "warning", "info"):
            sev = "warning"
        status = str(payload.get("status") or (existing or {}).get("status") or "open").lower()
        if status not in ("open", "resolved"):
            status = "open"

        if existing is not None:
            if "title" in payload and str(payload["title"]).strip():
                existing["title"] = str(payload["title"]).strip()[:120]
            existing["severity"] = sev
            existing["status"] = status
            if status == "resolved" and not existing.get("resolvedAt"):
                existing["resolvedAt"] = now_iso
            elif status == "open":
                existing["resolvedAt"] = ""
            if "rootCause" in payload:
                existing["rootCause"] = str(payload.get("rootCause") or "")[:2000]
            if "resolution" in payload:
                existing["resolution"] = str(payload.get("resolution") or "")[:2000]
            if isinstance(payload.get("affectedNodes"), list):
                existing["affectedNodes"] = payload["affectedNodes"][:30]
            record = existing
        else:
            title = str(payload.get("title") or "").strip()[:120]
            if not title:
                raise ValueError("Incident title is required")
            record = {
                "id": f"inc-{int(time.time() * 1000)}",
                "autoKey": "",
                "autoGrouped": False,
                "title": title,
                "severity": sev,
                "status": status,
                "startedAt": str(payload.get("startedAt") or now_iso),
                "resolvedAt": now_iso if status == "resolved" else "",
                "durationMin": int(payload.get("durationMin") or 0),
                "affectedNodes": payload.get("affectedNodes") if isinstance(payload.get("affectedNodes"), list) else [],
                "rootCause": str(payload.get("rootCause") or "")[:2000],
                "resolution": str(payload.get("resolution") or "")[:2000],
            }
            incidents.append(record)

        _save_incidents_raw(data_dir, incidents)
        return record


def delete_incident(data_dir: Path, inc_id: str) -> bool:
    with _incidents_lock:
        incidents = _load_incidents_raw(data_dir)
        before = len(incidents)
        incidents = [x for x in incidents if x.get("id") != inc_id]
        if len(incidents) != before:
            _save_incidents_raw(data_dir, incidents)
            return True
        return False
