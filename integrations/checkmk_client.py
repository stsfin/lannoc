#!/usr/bin/env python3
"""Zero-dependency Checkmk REST API v1 client (Raw / Enterprise / Cloud) for Z9 Control Center (Phase 19.1)."""
from __future__ import annotations

import json
import ssl
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from typing import Any

_STATE_LABELS = {0: "OK", 1: "WARN", 2: "CRIT", 3: "UNKNOWN"}


def _api_base(cfg: dict[str, Any]) -> str:
    base = str(cfg.get("url") or "").strip().rstrip("/")
    site = str(cfg.get("site") or "").strip().strip("/")
    if not base:
        raise ValueError("Checkmk URL is required")
    if not base.startswith(("http://", "https://")):
        base = "https://" + base
    if "/check_mk/api/" in base:
        return base.rstrip("/")
    if site:
        return f"{base}/{site}/check_mk/api/1.0"
    return f"{base}/check_mk/api/1.0"


def _cmk_request(cfg: dict[str, Any], method: str, endpoint: str, body: dict[str, Any] | None = None, timeout: int = 12) -> tuple[int, Any]:
    user = str(cfg.get("username") or "").strip()
    secret = str(cfg.get("secret") or "").strip()
    if not user or not secret:
        raise ValueError("Checkmk automation username and secret are required")
    url = _api_base(cfg) + "/" + endpoint.lstrip("/")
    hdrs = {
        "Authorization": f"Bearer {user} {secret}",
        "Accept": "application/json",
        "User-Agent": "LAN-NOC-Checkmk/1.0",
    }
    data = None
    if body is not None:
        hdrs["Content-Type"] = "application/json"
        data = json.dumps(body).encode("utf-8")
    ctx = None
    if url.startswith("https://") and bool(cfg.get("insecure", False)):
        ctx = ssl._create_unverified_context()
    req = urllib.request.Request(url, data=data, headers=hdrs, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout, context=ctx) as resp:
            raw = resp.read().decode("utf-8", errors="replace").strip()
            return resp.status, (json.loads(raw) if raw else {})
    except urllib.error.HTTPError as e:
        raw = e.read().decode("utf-8", errors="replace").strip()
        try:
            parsed = json.loads(raw) if raw else {"detail": e.reason}
        except Exception:
            parsed = {"detail": raw[:300] or str(e.reason)}
        return e.code, parsed


def test_checkmk_connection(cfg: dict[str, Any]) -> dict[str, Any]:
    try:
        st, ver = _cmk_request(cfg, "GET", "/version", timeout=8)
        if st != 200:
            return {"ok": False, "status": st, "error": str((ver or {}).get("detail") or (ver or {}).get("title") or f"HTTP {st}")}
        edition = (ver.get("edition") or "") if isinstance(ver, dict) else ""
        cmk_ver = ((ver.get("versions") or {}).get("checkmk") or ver.get("version") or "") if isinstance(ver, dict) else ""
        st_h, hosts_raw = _cmk_request(cfg, "GET", "/domain-types/host_config/collections/all", timeout=10)
        h_cnt = len((hosts_raw.get("value") or [])) if (st_h == 200 and isinstance(hosts_raw, dict)) else 0
        return {"ok": True, "edition": edition, "version": cmk_ver, "host_count": h_cnt}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


def fetch_checkmk_summary(cfg: dict[str, Any]) -> dict[str, Any]:
    if not cfg.get("enabled"):
        return {"ok": True, "enabled": False, "hosts": [], "problems": [], "counts": {"hosts": 0, "ok": 0, "warn": 0, "crit": 0, "unknown": 0, "downtime": 0}}
    try:
        st_h, h_raw = _cmk_request(cfg, "GET", "/domain-types/host_config/collections/all")
        if st_h != 200:
            return {"ok": False, "error": f"Checkmk hosts query failed (HTTP {st_h}): {h_raw}"}
        hosts_list = []
        for item in (h_raw.get("value") or [])[:500]:
            ext = item.get("extensions") or {}
            attrs = ext.get("attributes") or {}
            hosts_list.append({
                "id": item.get("id") or item.get("title") or "",
                "title": item.get("title") or item.get("id") or "",
                "ip": str(attrs.get("ipaddress") or ""),
                "folder": str(ext.get("folder") or "/"),
                "alias": str(attrs.get("alias") or ""),
            })

        qs = urllib.parse.urlencode([
            ("columns", "host_name"),
            ("columns", "description"),
            ("columns", "state"),
            ("columns", "plugin_output"),
            ("columns", "acknowledged"),
            ("columns", "scheduled_downtime_depth"),
        ])
        st_s, s_raw = _cmk_request(cfg, "GET", f"/domain-types/service/collections/all?{qs}")
        counts = {"hosts": len(hosts_list), "ok": 0, "warn": 0, "crit": 0, "unknown": 0, "downtime": 0}
        problems = []
        by_host: dict[str, dict[str, int]] = {}
        if st_s == 200 and isinstance(s_raw, dict):
            for sv in (s_raw.get("value") or [])[:2000]:
                ext = sv.get("extensions") or {}
                hname = str(ext.get("host_name") or sv.get("title") or "").strip()
                desc = str(ext.get("description") or "").strip()
                state = int(ext.get("state") if ext.get("state") is not None else 0)
                ack = bool(ext.get("acknowledged"))
                dt = int(ext.get("scheduled_downtime_depth") or 0) > 0
                if dt:
                    counts["downtime"] += 1
                lbl = _STATE_LABELS.get(state, "UNKNOWN").lower()
                if lbl in counts:
                    counts[lbl] += 1
                hb = by_host.setdefault(hname, {"ok": 0, "warn": 0, "crit": 0, "unknown": 0})
                if lbl in hb:
                    hb[lbl] += 1
                if state in (1, 2, 3):
                    problems.append({
                        "host_name": hname,
                        "service": desc,
                        "state": state,
                        "state_label": _STATE_LABELS.get(state, "UNKNOWN"),
                        "output": str(ext.get("plugin_output") or "")[:300],
                        "acknowledged": ack,
                        "in_downtime": dt,
                    })
        problems.sort(key=lambda x: (-x["state"], x["acknowledged"], x["host_name"].lower()))
        return {
            "ok": True,
            "enabled": True,
            "fetched_at": datetime.now(timezone.utc).isoformat(),
            "counts": counts,
            "hosts": hosts_list,
            "by_host": by_host,
            "problems": problems[:150],
        }
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


def acknowledge_checkmk_problem(
    cfg: dict[str, Any],
    host_name: str,
    service_description: str = "",
    comment: str = "Acknowledged via Z9 Control Center",
    sticky: bool = True,
) -> dict[str, Any]:
    hn = str(host_name or "").strip()
    if not hn:
        return {"ok": False, "error": "host_name is required"}
    svc = str(service_description or "").strip()
    try:
        if svc:
            payload = {
                "acknowledge_type": "service",
                "host_name": hn,
                "service_description": svc,
                "comment": str(comment or "Acknowledged via Z9 Control Center")[:240],
                "sticky": bool(sticky),
                "persistent": False,
                "notify": False,
            }
            st, res = _cmk_request(cfg, "POST", "/domain-types/acknowledge/collections/service", payload)
        else:
            payload = {
                "acknowledge_type": "host",
                "host_name": hn,
                "comment": str(comment or "Acknowledged via Z9 Control Center")[:240],
                "sticky": bool(sticky),
                "persistent": False,
                "notify": False,
            }
            st, res = _cmk_request(cfg, "POST", "/domain-types/acknowledge/collections/host", payload)
        if st in (200, 201, 204):
            return {"ok": True, "acknowledged": True, "host_name": hn, "service": svc}
        return {"ok": False, "status": st, "error": str((res or {}).get("detail") or res)}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


def schedule_checkmk_downtime(
    cfg: dict[str, Any],
    host_name: str,
    service_description: str = "",
    duration_min: int = 60,
    comment: str = "Scheduled via Z9 Control Center",
) -> dict[str, Any]:
    hn = str(host_name or "").strip()
    if not hn:
        return {"ok": False, "error": "host_name is required"}
    dur = max(5, min(10080, int(duration_min or 60)))
    now_dt = datetime.now(timezone.utc)
    end_dt = now_dt + timedelta(minutes=dur)
    svc = str(service_description or "").strip()
    try:
        payload: dict[str, Any] = {
            "downtime_type": "service" if svc else "host",
            "host_name": hn,
            "start_time": now_dt.isoformat(),
            "end_time": end_dt.isoformat(),
            "comment": str(comment or "Scheduled via Z9 Control Center")[:240],
        }
        if svc:
            payload["service_descriptions"] = [svc]
            ep = "/domain-types/downtime/collections/service"
        else:
            ep = "/domain-types/downtime/collections/host"
        st, res = _cmk_request(cfg, "POST", ep, payload)
        if st in (200, 201, 204):
            return {"ok": True, "scheduled": True, "host_name": hn, "service": svc, "duration_min": dur}
        return {"ok": False, "status": st, "error": str((res or {}).get("detail") or res)}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}
