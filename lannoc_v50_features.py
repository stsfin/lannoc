#!/usr/bin/env python3
"""
LAN NOC v5.0 — Phase 9 Autonomous Engine, Cross-Integration Pipelines, Multi-Tenant MSP & Quality Hardening:
1. 24/7 Background Flow Scheduler & Event Engine (cron/offline/spot-price/presence + flap-damping cooldowns)
2. Human-in-the-Loop Flow Approval Queue (pending/approve/deny)
3. Atlassian JSM Assets (Insight) CMDB Integration
4. Multi-Tenant / Client Workspace Switcher (MSP Mode)
5. White-Label Public / Internal Status Page (/status)
6. Automated Rogue-Host Quarantine (OPNsense / MikroTik / UniFi / Aruba + ledger)
7. Live Syslog / SNMP Trap Regex Trigger Rules
8. Hardware Lifecycle & 3-Year Replacement / TCO Budget Forecast
9. Disaster-Recovery Backup Drill & Integrity Verifier
"""

from __future__ import annotations

import base64
import datetime as _dt
import hashlib
import html as _html
import json
import re
import secrets
import sqlite3
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Callable


def _resolve_secret(val: str) -> str:
    s = str(val or "").strip()
    if not s:
        return ""
    try:
        from lannoc_v44_features import resolve_secret
        return resolve_secret(s)
    except Exception:
        return s


def _mask(val: str) -> str:
    s = str(val or "")
    if not s:
        return ""
    if s.startswith("${"):
        return s
    return "••••••••" + s[-4:] if len(s) > 6 else "••••••"


# ── 1. 24/7 Background Flow Scheduler & Flap-Damping ─────────────────────────

_SCHED_STATE: dict[str, Any] = {
    "running": False,
    "lastTickAt": "",
    "ticks": 0,
    "autoRuns": 0,
    "lastAutoRun": {},
    "recentEvents": [],
    "runTimestamps": {},  # flowId -> list[float] for circuit-breaker / cooldown
}
_SCHED_LOCK = threading.Lock()


def get_scheduler_config(saved: dict[str, Any]) -> dict[str, Any]:
    raw = (saved or {}).get("v50Scheduler")
    cfg = raw if isinstance(raw, dict) else {}
    with _SCHED_LOCK:
        st = {
            "running": _SCHED_STATE["running"],
            "lastTickAt": _SCHED_STATE["lastTickAt"],
            "ticks": _SCHED_STATE["ticks"],
            "autoRuns": _SCHED_STATE["autoRuns"],
            "lastAutoRun": dict(_SCHED_STATE["lastAutoRun"]),
            "recentEvents": list(_SCHED_STATE["recentEvents"][:20]),
        }
    return {
        "ok": True,
        "enabled": bool(cfg.get("enabled", False)),
        "intervalSec": max(30, min(3600, int(cfg.get("intervalSec") or 60))),
        "maxRunsPerHour": max(1, min(60, int(cfg.get("maxRunsPerHour") or 3))),
        "cooldownSec": max(60, min(86400, int(cfg.get("cooldownSec") or 300))),
        "state": st,
    }


def save_scheduler_config(saved: dict[str, Any], body: dict[str, Any]) -> dict[str, Any]:
    cur = (saved or {}).get("v50Scheduler")
    cfg = dict(cur) if isinstance(cur, dict) else {}
    if "enabled" in body:
        cfg["enabled"] = bool(body.get("enabled"))
    if "intervalSec" in body:
        cfg["intervalSec"] = max(30, min(3600, int(body.get("intervalSec") or 60)))
    if "maxRunsPerHour" in body:
        cfg["maxRunsPerHour"] = max(1, min(60, int(body.get("maxRunsPerHour") or 3)))
    if "cooldownSec" in body:
        cfg["cooldownSec"] = max(60, min(86400, int(body.get("cooldownSec") or 300)))
    saved["v50Scheduler"] = cfg
    return get_scheduler_config(saved)


def check_circuit_breaker(flow_id: str, max_per_hour: int = 3, cooldown_sec: int = 300) -> tuple[bool, str]:
    now = time.time()
    with _SCHED_LOCK:
        arr = [ts for ts in _SCHED_STATE["runTimestamps"].get(flow_id, []) if (now - ts) < 3600]
        _SCHED_STATE["runTimestamps"][flow_id] = arr
        if arr and (now - arr[-1]) < cooldown_sec:
            rem = int(cooldown_sec - (now - arr[-1]))
            return False, f"Cooldown active ({rem}s remaining)"
        if len(arr) >= max_per_hour:
            return False, f"Circuit-breaker tripped ({len(arr)}/{max_per_hour} runs in last hour)"
        return True, f"Allowed ({len(arr)}/{max_per_hour} runs in last hour)"


def record_circuit_run(flow_id: str) -> None:
    now = time.time()
    with _SCHED_LOCK:
        arr = [ts for ts in _SCHED_STATE["runTimestamps"].get(flow_id, []) if (now - ts) < 3600]
        arr.append(now)
        _SCHED_STATE["runTimestamps"][flow_id] = arr


def _cron_matches_now(expr: str, now_dt: _dt.datetime) -> bool:
    parts = str(expr or "").strip().split()
    if len(parts) != 5:
        return False
    checks = [
        (parts[0], now_dt.minute),
        (parts[1], now_dt.hour),
        (parts[2], now_dt.day),
        (parts[3], now_dt.month),
        (parts[4], (now_dt.weekday() + 1) % 7),
    ]
    for tok, val in checks:
        if tok == "*":
            continue
        if tok.startswith("*/") and tok[2:].isdigit():
            step = max(1, int(tok[2:]))
            if val % step != 0:
                return False
        elif tok.isdigit():
            if int(tok) != val:
                return False
        else:
            return False
    return True


# Per-trigger memory between scheduler ticks, so a trigger fires once when its condition starts
# (device goes offline, latency crosses the limit, battery drops below the threshold, ...) and not on
# every tick while it lasts. Cron remembers the last minute it checked so no minute is skipped when the
# tick interval is longer than a minute or the loop drifts.
_TRIG_STATE: dict[str, Any] = {"cronLast": {}, "active": {}, "offlineSince": {}, "seenEvents": {}, "presenceSeen": {}}


def _edge(key: str, cond: bool, commit: bool) -> bool:
    """True only on the tick where cond turns from False to True."""
    was = bool(_TRIG_STATE["active"].get(key))
    if commit:
        _TRIG_STATE["active"][key] = bool(cond)
    return bool(cond) and not was


def _tcp_rtt_ms(host: str, port: int, timeout: float = 2.0) -> float | None:
    import socket
    t0 = time.monotonic()
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return (time.monotonic() - t0) * 1000.0
    except OSError:
        return None


def _flow_trigger_reason(saved: dict[str, Any], topology: dict[str, Any], data_dir: Path, fid: str, nid: str, nt: str,
                         nc: dict[str, Any], now_dt: "_dt.datetime", commit: bool, cache: dict[str, Any]) -> tuple[str, dict[str, str]]:
    """Return (reason, context) when this trigger node fires now, else ("", {})."""
    key = f"{fid}:{nid}"
    tgt = str(nc.get("target") or "").strip()
    if nt == "trigger_cron":
        expr = str(nc.get("cron") or "")
        cur_min = now_dt.replace(second=0, microsecond=0)
        last = _TRIG_STATE["cronLast"].get(key)
        minutes = [cur_min] if last is None else []
        if last is not None:
            m = last + _dt.timedelta(minutes=1)
            while m <= cur_min and len(minutes) < 180:
                minutes.append(m)
                m += _dt.timedelta(minutes=1)
        if commit:
            _TRIG_STATE["cronLast"][key] = cur_min
        hit = next((m for m in minutes if _cron_matches_now(expr, m)), None)
        return (f"Cron matched ({expr} at {hit.strftime('%H:%M')})", {}) if hit else ("", {})
    if nt == "trigger_offline":
        if not tgt:
            return "", {}
        node = next((n for n in (topology.get("nodes") or []) if tgt in (str(n.get("ip") or ""), str(n.get("id") or ""), str(n.get("label") or ""))), None)
        off = bool(node) and (node.get("online") is False or str(node.get("status") or "").lower() == "offline")
        since = _TRIG_STATE["offlineSince"].get(key)
        if off and since is None and commit:
            _TRIG_STATE["offlineSince"][key] = since = time.time()
        if not off and commit:
            _TRIG_STATE["offlineSince"].pop(key, None)
        need = max(0.0, float(nc.get("offlineMin") or 0)) * 60.0
        long_enough = off and since is not None and (time.time() - since) >= need
        ctx = {"node.ip": str((node or {}).get("ip") or tgt), "node.label": str((node or {}).get("label") or tgt)}
        return (f"{ctx['node.label']} offline for {int(need // 60)}+ min", ctx) if _edge(key, long_enough, commit) else ("", {})
    if nt == "trigger_latency":
        if not tgt:
            return "", {}
        limit = float(nc.get("ms") or 150)
        port = int(nc.get("port") or 0)
        rtt = None
        for pt in ([port] if port else [443, 80, 22, 53]):
            rtt = _tcp_rtt_ms(tgt, pt)
            if rtt is not None:
                break
        high = rtt is None or rtt > limit
        ctx = {"node.ip": tgt, "node.label": tgt, "prev.output": "unreachable" if rtt is None else f"{rtt:.0f}"}
        return (f"{tgt} latency {'unreachable' if rtt is None else f'{rtt:.0f} ms'} > {limit:.0f} ms", ctx) if _edge(key, high, commit) else ("", {})
    if nt == "trigger_spot_price":
        try:
            if "spot" not in cache:
                from lannoc_v49_features import get_spot_price_summary
                cache["spot"] = get_spot_price_summary(saved, topology, data_dir)
            cents = float(cache["spot"].get("currentTotalCents") or 0.0)
        except Exception:
            return "", {}
        thresh = float(nc.get("centsKwh") or 25.0)
        return (f"Spot price {cents} >= {thresh} c/kWh", {"spot.cents": str(cents)}) if _edge(key, cents >= thresh, commit) else ("", {})
    if nt == "trigger_ups_battery":
        thresh = float(nc.get("thresholdPct") or 20)
        host = tgt or str(((saved.get("integrations") or {}).get("upsHost")) or "")
        if not host:
            return "", {}
        try:
            from lannoc_ops import fetch_nut_ups
            ck = f"ups:{host}"
            if ck not in cache:
                cache[ck] = fetch_nut_ups(host, int(nc.get("port") or 3493), str(nc.get("upsName") or "ups"))
            u = cache[ck] or {}
            charge = u.get("chargePct")
            charge = None if charge is None else float(charge)
        except Exception:
            return "", {}
        low = charge is not None and charge <= thresh
        return (f"UPS {host} battery {charge:.0f}% <= {thresh:.0f}%", {"node.ip": host, "prev.output": str(charge)}) if _edge(key, low, commit) else ("", {})
    if nt == "trigger_ssl_expiry":
        days = int(nc.get("daysLeft") or 14)
        items = [x for x in (saved.get("trackedDomainsCerts") or []) if isinstance(x, dict)]
        soon = [x for x in items if isinstance(x.get("daysLeft"), (int, float)) and x["daysLeft"] <= days and (not tgt or tgt in str(x.get("target") or ""))]
        first = soon[0] if soon else {}
        ctx = {"node.label": str(first.get("target") or ""), "prev.output": ", ".join(f"{x.get('target')} {x.get('daysLeft')}d" for x in soon[:5])}
        return (f"{len(soon)} certificate/domain(s) expire within {days} days", ctx) if _edge(key, bool(soon), commit) else ("", {})
    if nt == "trigger_presence":
        want = str(nc.get("event") or "arrived").lower()
        try:
            if "presence" not in cache:
                from lannoc_v49_features import get_presence_dashboard
                cache["presence"] = get_presence_dashboard(saved, topology, data_dir)
            evs = cache["presence"].get("events") or []
        except Exception:
            return "", {}
        seen = _TRIG_STATE["presenceSeen"].get(key)
        sig = lambda e: f"{e.get('date')} {e.get('ts')} {e.get('memberId')} {e.get('event')}"
        new_evs = []
        for e in evs:
            if seen is not None and sig(e) == seen:
                break
            new_evs.append(e)
        if commit and evs:
            _TRIG_STATE["presenceSeen"][key] = sig(evs[0])
        if seen is None:
            return "", {}  # first tick only records where the log stands
        hit = next((e for e in new_evs if str(e.get("event")) == want and (not tgt or tgt.lower() in str(e.get("name") or "").lower())), None)
        return (f"{hit.get('name')} {want}", {"node.label": str(hit.get("name") or "")}) if hit else ("", {})
    if nt == "trigger_rmm_endpoint":
        try:
            if "agents" not in cache:
                from lannoc_rmm_agent import list_rmm_agents
                cache["agents"] = list_rmm_agents(data_dir).get("agents") or []
        except Exception:
            return "", {}
        aid = str(nc.get("agentId") or "").strip()
        cond = str(nc.get("condition") or "service_down").strip()
        svc = str(nc.get("serviceName") or "").strip().lower()
        hits = []
        for ag in cache["agents"]:
            if aid and aid not in (ag.get("agent_id"), ag.get("hostname")):
                continue
            tel = ag.get("telemetry") or {}
            if cond in ("agent_offline", "offline"):
                bad = not ag.get("online")
            elif cond in ("disk_full", "disk_low"):
                bad = any(float(d.get("used_pct") or 0) >= float(nc.get("thresholdPct") or 90) for d in (tel.get("disks") or []) if isinstance(d, dict))
            elif cond in ("cpu_high",):
                bad = float(tel.get("cpu_pct") or 0) >= float(nc.get("thresholdPct") or 90)
            else:
                bad = any(str(x.get("name") or "").lower() == svc and str(x.get("status") or "").lower() != "running" for x in (tel.get("services") or []) if isinstance(x, dict))
            if bad:
                hits.append(ag)
        first = hits[0] if hits else {}
        ctx = {"node.label": str(first.get("hostname") or ""), "node.ip": str(first.get("ip") or first.get("lan_ip") or "")}
        what = f"{cond}{': ' + svc if svc and cond == 'service_down' else ''}"
        return (f"RMM {what} on {first.get('hostname')}", ctx) if _edge(key, bool(hits), commit) else ("", {})
    if nt == "trigger_win_event":
        try:
            from lannoc_rmm_agent import query_agent_events
            res = query_agent_events(data_dir, agent_id=str(nc.get("agentId") or ""), log_name=str(nc.get("logName") or ""),
                                     level=str(nc.get("level") or ""), event_id=str(nc.get("eventId") or ""), q=str(nc.get("contains") or ""), limit=20)
        except Exception:
            return "", {}
        evs = res.get("events") or []
        sigs = [f"{e.get('agent_id')}|{e.get('ts') or e.get('time')}|{e.get('event_id')}|{str(e.get('message') or '')[:60]}" for e in evs]
        seen = _TRIG_STATE["seenEvents"].get(key)
        if commit:
            _TRIG_STATE["seenEvents"][key] = set(sigs) | (seen or set())
        if seen is None:
            return "", {}  # first tick only learns the events that already exist
        new = [e for e, sg in zip(evs, sigs) if sg not in seen]
        if not new:
            return "", {}
        e0 = new[0]
        return (f"Event {e0.get('event_id')} on {e0.get('hostname')}", {"node.label": str(e0.get("hostname") or ""),
                "prev.output": f"[{e0.get('log')}] Event {e0.get('event_id')} ({e0.get('source')}): {e0.get('message')}"})
    return "", {}


def evaluate_scheduled_flows(saved: dict[str, Any], topology: dict[str, Any], data_dir: Path, force_dry: bool = False) -> dict[str, Any]:
    cfg = (saved or {}).get("v50Scheduler") or {}
    max_hr = max(1, min(60, int(cfg.get("maxRunsPerHour") or 3)))
    cool_s = max(60, min(86400, int(cfg.get("cooldownSec") or 300)))
    now_dt = _dt.datetime.now()
    triggered: list[dict[str, Any]] = []

    try:
        from lannoc_v41_features import execute_flow, list_flows
    except Exception:
        return {"ok": False, "triggered": []}

    topology = topology or {}
    cache: dict[str, Any] = {}
    commit = not force_dry  # a test run (force_dry) must not move the trigger state on
    for fl in list_flows(saved):
        if not fl.get("enabled", True):
            continue
        fid = str(fl.get("id") or "")
        reason, tctx = "", {}
        for nd in (fl.get("nodes") or []):
            nt = str(nd.get("type") or "")
            if not nt.startswith("trigger_"):
                continue
            nc = nd.get("cfg") if isinstance(nd.get("cfg"), dict) else {}
            try:
                r, c = _flow_trigger_reason(saved, topology, data_dir, fid, str(nd.get("id") or nt), nt, nc, now_dt, commit, cache)
            except Exception:
                r, c = "", {}
            if r and not reason:
                reason, tctx = r, c
        if not reason:
            continue
        ok_cb, cb_msg = check_circuit_breaker(fid, max_per_hour=max_hr, cooldown_sec=cool_s)
        if not ok_cb and not force_dry:
            continue
        res = execute_flow(saved, topology, data_dir, fid, dry_run=force_dry, initial_ctx=dict(tctx, **{"trigger.reason": reason}))
        if not force_dry:
            record_circuit_run(fid)
        ev = {
            "ts": time.strftime("%H:%M:%S"),
            "flowId": fid,
            "flowName": str(fl.get("name") or fid),
            "reason": reason,
            "dryRun": force_dry,
            "steps": len(res.get("trace") or []),
        }
        triggered.append(ev)
        with _SCHED_LOCK:
            _SCHED_STATE["autoRuns"] += 1
            _SCHED_STATE["lastAutoRun"][fid] = ev["ts"]
            _SCHED_STATE["recentEvents"].insert(0, ev)
            _SCHED_STATE["recentEvents"] = _SCHED_STATE["recentEvents"][:25]

    with _SCHED_LOCK:
        _SCHED_STATE["ticks"] += 1
        _SCHED_STATE["lastTickAt"] = time.strftime("%Y-%m-%d %H:%M:%S")
    return {"ok": True, "triggered": triggered, "ticks": _SCHED_STATE["ticks"]}


def start_flow_scheduler(
    data_dir: Path,
    read_settings_fn: Callable[[], dict[str, Any]],
    load_topology_fn: Callable[[], dict[str, Any]],
) -> None:
    with _SCHED_LOCK:
        if _SCHED_STATE["running"]:
            return
        _SCHED_STATE["running"] = True

    def _loop() -> None:
        while True:
            interval = 60
            try:
                saved = read_settings_fn() or {}
                cfg = saved.get("v50Scheduler") or {}
                interval = max(30, min(3600, int(cfg.get("intervalSec") or 60)))
                if cfg.get("enabled"):
                    evaluate_scheduled_flows(saved, load_topology_fn() or {}, data_dir, force_dry=False)
            except Exception:
                pass
            time.sleep(interval)

    th = threading.Thread(target=_loop, name="lannoc-flow-scheduler", daemon=True)
    th.start()


# ── 2. Human-in-the-Loop Approval Queue ──────────────────────────────────────

def _approvals_path(data_dir: Path) -> Path:
    return Path(data_dir) / "v50_approvals.json"


def list_approvals(data_dir: Path) -> list[dict[str, Any]]:
    p = _approvals_path(data_dir)
    if not p.is_file():
        return []
    try:
        arr = json.loads(p.read_text(encoding="utf-8"))
        return arr if isinstance(arr, list) else []
    except Exception:
        return []


def create_approval_request(data_dir: Path, flow_id: str, flow_name: str, node_id: str, prompt: str, ctx: dict[str, Any] | None = None) -> dict[str, Any]:
    arr = list_approvals(data_dir)
    rec = {
        "id": "apr_" + secrets.token_hex(4),
        "flowId": flow_id,
        "flowName": flow_name,
        "nodeId": node_id,
        "prompt": str(prompt or "Approve automated recovery action?")[:240],
        "status": "pending",
        "createdAt": time.strftime("%Y-%m-%d %H:%M:%S"),
        # what fired the flow, so an approved flow continues with the same device / payload
        "ctx": {str(k): str(v)[:500] for k, v in (ctx or {}).items() if not str(k).startswith("prev.")},
    }
    arr.insert(0, rec)
    _approvals_path(data_dir).write_text(json.dumps(arr[:50], indent=2), encoding="utf-8")
    return rec


def decide_approval(data_dir: Path, approval_id: str, decision: str) -> dict[str, Any]:
    arr = list_approvals(data_dir)
    dec = "approved" if str(decision).lower() in ("approve", "approved", "ok", "yes") else "denied"
    target = next((x for x in arr if x.get("id") == approval_id), None)
    if not target:
        raise ValueError("Approval request not found")
    if target.get("status") != "pending":
        raise ValueError(f"This request was already {target.get('status')}")
    target["status"] = dec
    target["decidedAt"] = time.strftime("%Y-%m-%d %H:%M:%S")
    _approvals_path(data_dir).write_text(json.dumps(arr[:50], indent=2), encoding="utf-8")
    return {"ok": True, "approval": target}


# ── 3. Atlassian JSM Assets (Insight) CMDB Integration ───────────────────────

def get_jsm_assets_config(saved: dict[str, Any]) -> dict[str, Any]:
    raw = (saved or {}).get("v50JsmAssets")
    cfg = raw if isinstance(raw, dict) else {}
    return {
        "enabled": bool(cfg.get("enabled", False)),
        "baseUrl": str(cfg.get("baseUrl") or "https://api.atlassian.com"),
        "workspaceId": str(cfg.get("workspaceId") or ""),
        "schemaId": str(cfg.get("schemaId") or "1"),
        "objectTypeId": str(cfg.get("objectTypeId") or ""),
        "email": str(cfg.get("email") or ""),
        "apiTokenMasked": _mask(str(cfg.get("apiToken") or "")),
        "hasToken": bool(cfg.get("apiToken")),
        "autoLinkTickets": bool(cfg.get("autoLinkTickets", True)),
        "lastSyncAt": str(cfg.get("lastSyncAt") or ""),
        "lastSyncSummary": str(cfg.get("lastSyncSummary") or ""),
    }


def save_jsm_assets_config(saved: dict[str, Any], body: dict[str, Any]) -> dict[str, Any]:
    cur = (saved or {}).get("v50JsmAssets")
    cfg = dict(cur) if isinstance(cur, dict) else {}
    for k in ("enabled", "autoLinkTickets"):
        if k in body:
            cfg[k] = bool(body.get(k))
    for k in ("baseUrl", "workspaceId", "schemaId", "objectTypeId", "email"):
        if k in body:
            cfg[k] = str(body.get(k) or "").strip().rstrip("/")
    new_tok = str(body.get("apiToken") or "").strip()
    if new_tok and not new_tok.startswith("••"):
        cfg["apiToken"] = new_tok
    saved["v50JsmAssets"] = cfg
    return get_jsm_assets_config(saved)


def _jsm_headers(cfg: dict[str, Any]) -> dict[str, str]:
    email = str(cfg.get("email") or "").strip()
    tok = _resolve_secret(str(cfg.get("apiToken") or ""))
    b64 = base64.b64encode(f"{email}:{tok}".encode("utf-8")).decode("ascii")
    return {"Authorization": f"Basic {b64}", "Accept": "application/json", "Content-Type": "application/json"}


def test_jsm_assets_connection(saved: dict[str, Any]) -> dict[str, Any]:
    cfg = (saved or {}).get("v50JsmAssets") or {}
    ws = str(cfg.get("workspaceId") or "").strip()
    base = str(cfg.get("baseUrl") or "https://api.atlassian.com").rstrip("/")
    if not ws or not cfg.get("apiToken"):
        raise ValueError("Workspace ID and API Token are required")
    url = f"{base}/jsm/assets/workspace/{ws}/v1/objectschema/list"
    req = urllib.request.Request(url, headers=_jsm_headers(cfg), method="GET")
    with urllib.request.urlopen(req, timeout=10) as resp:
        data = json.loads(resp.read().decode("utf-8", errors="replace"))
    vals = data.get("values") if isinstance(data, dict) else []
    return {"ok": True, "schemaCount": len(vals or []), "schemas": [{"id": s.get("id"), "name": s.get("name")} for s in (vals or [])[:10]]}


def sync_jsm_assets(saved: dict[str, Any], topology: dict[str, Any], dry_run: bool = False) -> dict[str, Any]:
    cfg = (saved or {}).get("v50JsmAssets") or {}
    nodes = (topology or {}).get("nodes") or []
    ws = str(cfg.get("workspaceId") or "").strip()
    base = str(cfg.get("baseUrl") or "https://api.atlassian.com").rstrip("/")
    remote_count = 0
    errors: list[str] = []

    if not dry_run and ws and cfg.get("apiToken"):
        try:
            url = f"{base}/jsm/assets/workspace/{ws}/v1/object/aql?maxResults=50"
            payload = json.dumps({"qlQuery": f"objectSchemaId = {cfg.get('schemaId') or '1'}"}).encode("utf-8")
            req = urllib.request.Request(url, data=payload, headers=_jsm_headers(cfg), method="POST")
            with urllib.request.urlopen(req, timeout=10) as resp:
                res = json.loads(resp.read().decode("utf-8", errors="replace"))
            remote_count = int(res.get("totalFilterCount") or len(res.get("values") or []))
        except Exception as exc:
            errors.append(str(exc))

    summary = f"JSM Assets: {len(nodes)} LAN devices ready (remote objects={remote_count})"
    if not dry_run and isinstance(saved.get("v50JsmAssets"), dict):
        saved["v50JsmAssets"]["lastSyncAt"] = time.strftime("%Y-%m-%d %H:%M:%S")
        saved["v50JsmAssets"]["lastSyncSummary"] = summary
    return {"ok": len(errors) == 0, "dryRun": dry_run, "deviceCount": len(nodes), "remoteCount": remote_count, "summary": summary, "errors": errors}


# ── 4. Multi-Tenant / Client Workspace Switcher (MSP Mode) ───────────────────

def _workspaces_index_path(data_dir: Path) -> Path:
    d = Path(data_dir) / "workspaces"
    d.mkdir(parents=True, exist_ok=True)
    return d / "index.json"


def list_workspaces(saved: dict[str, Any], data_dir: Path) -> dict[str, Any]:
    p = _workspaces_index_path(data_dir)
    items = []
    if p.is_file():
        try:
            items = json.loads(p.read_text(encoding="utf-8"))
        except Exception:
            items = []
    if not items:
        items = [{"id": "default", "name": "Primary Network", "client": "Default", "itglueOrgId": "", "createdAt": time.strftime("%Y-%m-%d")}]
    active = str((saved or {}).get("v50ActiveWorkspace") or "default")
    return {"ok": True, "activeId": active, "workspaces": items}


def save_workspace(saved: dict[str, Any], data_dir: Path, body: dict[str, Any]) -> dict[str, Any]:
    cur = list_workspaces(saved, data_dir)["workspaces"]
    if body.get("deleteId") and str(body.get("deleteId")) != "default":
        did = str(body.get("deleteId"))
        cur = [w for w in cur if w.get("id") != did]
        if saved.get("v50ActiveWorkspace") == did:
            saved["v50ActiveWorkspace"] = "default"
    elif body.get("activateId"):
        aid = str(body.get("activateId"))
        if any(w.get("id") == aid for w in cur):
            saved["v50ActiveWorkspace"] = aid
    elif body.get("renameId") and str(body.get("newName") or "").strip():
        rid = str(body.get("renameId"))
        new_name = str(body.get("newName") or "").strip()[:60]
        for w in cur:
            if w.get("id") == rid:
                w["name"] = new_name
                if rid != "default":
                    w["client"] = new_name
                if "itglueOrgId" in body:
                    w["itglueOrgId"] = str(body.get("itglueOrgId") or "").strip()
                break
    else:
        name = str(body.get("name") or "New Client").strip()[:60]
        slug = re.sub(r"[^a-z0-9_-]", "-", name.lower()).strip("-") or ("ws-" + secrets.token_hex(3))
        item = {
            "id": str(body.get("id") or slug),
            "name": name,
            "client": str(body.get("client") or name).strip()[:60],
            "itglueOrgId": str(body.get("itglueOrgId") or "").strip(),
            "notes": str(body.get("notes") or "").strip()[:200],
            "createdAt": time.strftime("%Y-%m-%d"),
        }
        cur = [w for w in cur if w.get("id") != item["id"]]
        cur.append(item)
        ws_dir = Path(data_dir) / "workspaces" / item["id"]
        ws_dir.mkdir(parents=True, exist_ok=True)
    _workspaces_index_path(data_dir).write_text(json.dumps(cur[:30], indent=2), encoding="utf-8")
    return list_workspaces(saved, data_dir)


# ── 5. White-Label Public / Internal Status Page (/status) ───────────────────

_STATUS_SETTINGS_JS = '\n(function(){\n  var KEY = "lanmap_status_tok_v1";\n  var tok = ""; try { tok = sessionStorage.getItem(KEY) || ""; } catch (e) {}\n  var paused = false;\n  // Refresh every 30 s, but not while the settings are open or the tab is hidden.\n  setInterval(function(){ if (!paused && !document.hidden) location.reload(); }, 30000);\n  var tr = function(k, fb){ return (window.LanMapI18n && window.LanMapI18n.t) ? window.LanMapI18n.t("ui." + k, fb) : fb; };\n  var esc = function(x){ return String(x == null ? "" : x).replace(/[&<>"\']/g, function(c){ return {"&":"&amp;","<":"&lt;",">":"&gt;",\'"\':"&quot;","\'":"&#39;"}[c]; }); };\n  var ov = document.getElementById("st-ov"), body = ov.querySelector(".st-ov-body");\n  var hdr = function(){ return {"Content-Type": "application/json", "X-LanMap-Token": tok}; };\n  var open = function(){ paused = true; ov.style.display = "flex"; document.getElementById("st-ov-title").textContent = tr("v69StSetTitle", "Status page settings"); if (tok) load(); else pinForm(""); };\n  var close = function(){ paused = false; ov.style.display = "none"; };\n  document.getElementById("st-gear").addEventListener("click", open);\n  document.getElementById("st-ov-close").addEventListener("click", close);\n  ov.addEventListener("click", function(e){ if (e.target === ov) close(); });\n  document.addEventListener("keydown", function(e){ if (e.key === "Escape" && ov.style.display === "flex") close(); });\n\n  function pinForm(err){\n    body.innerHTML = \'<p class="muted" style="margin:0 0 8px">\' + esc(tr("v69StPinHint", "Enter the LAN NOC Admin PIN to change which devices this page shows.")) + \'</p>\'\n      + \'<form id="st-pin-f" style="display:flex;gap:6px"><input type="password" id="st-pin" autocomplete="current-password" style="flex:1" placeholder="\' + esc(tr("v69StPinPh", "Admin PIN")) + \'"><button class="pri" type="submit">\' + esc(tr("v69StUnlock", "Unlock")) + \'</button></form>\'\n      + (err ? \'<p style="color:#f87171;font-size:12.5px;margin:8px 0 0">\' + esc(err) + \'</p>\' : \'\');\n    var f = document.getElementById("st-pin-f");\n    document.getElementById("st-pin").focus();\n    f.addEventListener("submit", function(e){\n      e.preventDefault();\n      fetch("/api/auth/unlock", {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify({pin: document.getElementById("st-pin").value})})\n        .then(function(r){ return r.json().then(function(j){ return [r, j]; }); })\n        .then(function(x){\n          if (!x[0].ok || !x[1].token) { pinForm(x[1].error || tr("v69StPinWrong", "Wrong PIN.")); return; }\n          tok = x[1].token; try { sessionStorage.setItem(KEY, tok); } catch (e2) {}\n          load();\n        }).catch(function(){ pinForm(tr("v69StNetErr", "Could not reach LAN NOC.")); });\n    });\n  }\n\n  function load(){\n    body.innerHTML = \'<p class="muted">…</p>\';\n    Promise.all([\n      fetch("/api/v39/status-page/config", {headers: hdr()}),\n      fetch("/api/topology", {headers: hdr()})\n    ]).then(function(rs){\n      if (rs[0].status === 401 || rs[1].status === 401) { tok = ""; try { sessionStorage.removeItem(KEY); } catch (e) {} pinForm(""); return null; }\n      return Promise.all([rs[0].json(), rs[1].json()]);\n    }).then(function(x){ if (x) render(x[0].config || {}, (x[1].nodes || []).filter(function(n){ return n && n.id; })); })\n      .catch(function(){ body.innerHTML = \'<p style="color:#f87171">\' + esc(tr("v69StNetErr", "Could not reach LAN NOC.")) + \'</p>\'; });\n  }\n\n  function render(cfg, nodes){\n    var custom = cfg.filterMode === "custom";\n    var inc = new Set(cfg.includeIds || []), exc = new Set(cfg.excludeIds || []);\n    nodes.sort(function(a, b){ return String(a.label || a.id).localeCompare(String(b.label || b.id)); });\n    var modes = [["all", tr("v69StModeAll", "All devices")], ["critical_only", tr("v69StModeCrit", "Only critical and infrastructure devices")], ["online_only", tr("v69StModeOn", "Only devices that are online")], ["offline_only", tr("v69StModeOff", "Only devices that are offline")], ["custom", tr("v69StModeCustom", "Only the devices ticked below")]];\n    body.innerHTML =\n      \'<label class="muted" for="st-c-title">\' + esc(tr("v69StTitleLbl", "Page title")) + \'</label><input id="st-c-title" style="width:100%;margin:2px 0 8px" value="\' + esc(cfg.title || "") + \'">\'\n      + \'<label class="muted" for="st-c-mode">\' + esc(tr("v69StShowLbl", "Show")) + \'</label><select id="st-c-mode" style="width:100%;margin:2px 0 8px">\' + modes.map(function(m){ return \'<option value="\' + m[0] + \'"\' + (cfg.filterMode === m[0] ? " selected" : "") + \'>\' + esc(m[1]) + \'</option>\'; }).join("") + \'</select>\'\n      + \'<div style="display:flex;flex-wrap:wrap;gap:4px 14px;font-size:12.5px;margin-bottom:8px">\'\n      + \'<label><input type="checkbox" id="st-c-on"\' + (cfg.showOnline !== false ? " checked" : "") + \'> \' + esc(tr("v69StShowOn", "List online devices")) + \'</label>\'\n      + \'<label><input type="checkbox" id="st-c-off"\' + (cfg.showOffline !== false ? " checked" : "") + \'> \' + esc(tr("v69StShowOff", "List offline devices")) + \'</label>\'\n      + \'<label><input type="checkbox" id="st-c-ips"\' + (cfg.showIps ? " checked" : "") + \'> \' + esc(tr("v69StShowIps", "Show IP addresses")) + \'</label>\'\n      + \'<label>\' + esc(tr("v69StMax", "At most")) + \' <input type="number" id="st-c-max" min="1" max="500" value="\' + esc(cfg.maxDevices || 100) + \'" style="width:70px"></label></div>\'\n      + \'<div class="muted" id="st-c-listhint"></div>\'\n      + \'<input id="st-c-q" type="search" style="width:100%;margin-top:6px" placeholder="\' + esc(tr("v69StSearch", "Search devices…")) + \'">\'\n      + \'<div style="display:flex;gap:6px;margin-top:6px"><button type="button" id="st-c-all">\' + esc(tr("v69StTickAll", "Tick all")) + \'</button><button type="button" id="st-c-none">\' + esc(tr("v69StTickNone", "Untick all")) + \'</button></div>\'\n      + \'<div class="st-devs">\' + nodes.map(function(n){\n          var on = custom ? inc.has(n.id) : !exc.has(n.id);\n          var st = n.online === true ? "●" : (n.online === false ? "○" : "·");\n          return \'<label data-q="\' + esc(((n.label || "") + " " + (n.ips || []).join(" ") + " " + (n.room || "")).toLowerCase()) + \'"><input type="checkbox" value="\' + esc(n.id) + \'"\' + (on ? " checked" : "") + \'> <span title="\' + (n.online === true ? "online" : n.online === false ? "offline" : "unknown") + \'">\' + st + \'</span> \' + esc(n.label || n.id) + \' <span class="muted">\' + esc((n.ips || [])[0] || "") + \' \' + esc(n.room || "") + \'</span></label>\';\n        }).join("") + \'</div>\'\n      + \'<div style="display:flex;gap:6px;justify-content:space-between;margin-top:10px;flex-wrap:wrap"><button type="button" id="st-c-lock">\' + esc(tr("v69StLock", "Lock")) + \'</button><span><span class="muted" id="st-c-msg"></span> <button type="button" class="pri" id="st-c-save">\' + esc(tr("v69StSave", "Save")) + \'</button></span></div>\';\n    var modeSel = document.getElementById("st-c-mode");\n    var hint = function(){ document.getElementById("st-c-listhint").textContent = modeSel.value === "custom" ? tr("v69StHintCustom", "Ticked devices are shown; nothing else is.") : tr("v69StHintExclude", "Unticked devices are never shown (excluded)."); };\n    modeSel.addEventListener("change", hint); hint();\n    document.getElementById("st-c-q").addEventListener("input", function(e){ var q = e.target.value.toLowerCase(); body.querySelectorAll(".st-devs label").forEach(function(l){ l.style.display = l.dataset.q.indexOf(q) >= 0 ? "" : "none"; }); });\n    var tick = function(v){ body.querySelectorAll(".st-devs label").forEach(function(l){ if (l.style.display !== "none") l.querySelector("input").checked = v; }); };\n    document.getElementById("st-c-all").addEventListener("click", function(){ tick(true); });\n    document.getElementById("st-c-none").addEventListener("click", function(){ tick(false); });\n    document.getElementById("st-c-lock").addEventListener("click", function(){ tok = ""; try { sessionStorage.removeItem(KEY); } catch (e) {} close(); });\n    document.getElementById("st-c-save").addEventListener("click", function(){\n      var boxes = Array.prototype.slice.call(body.querySelectorAll(".st-devs input"));\n      var isCustom = modeSel.value === "custom";\n      var payload = {\n        title: document.getElementById("st-c-title").value.trim(),\n        filterMode: modeSel.value,\n        showOnline: document.getElementById("st-c-on").checked,\n        showOffline: document.getElementById("st-c-off").checked,\n        showIps: document.getElementById("st-c-ips").checked,\n        maxDevices: parseInt(document.getElementById("st-c-max").value || "100", 10),\n        includeIds: isCustom ? boxes.filter(function(b){ return b.checked; }).map(function(b){ return b.value; }) : (cfg.includeIds || []),\n        excludeIds: isCustom ? (cfg.excludeIds || []) : boxes.filter(function(b){ return !b.checked; }).map(function(b){ return b.value; })\n      };\n      fetch("/api/v39/status-page/config", {method: "POST", headers: hdr(), body: JSON.stringify(payload)})\n        .then(function(r){ return r.json().then(function(j){ return [r, j]; }); })\n        .then(function(x){\n          if (x[0].status === 401) { tok = ""; pinForm(""); return; }\n          if (!x[1].ok) { document.getElementById("st-c-msg").textContent = "❌ " + (x[1].error || x[0].status); return; }\n          paused = false; location.reload();\n        });\n    });\n  }\n})();\n'


def build_status_page_html(saved: dict[str, Any], topology: dict[str, Any], data_dir: Path) -> str:
    brand_name = "LAN NOC"
    brand_sub = "Live Network & Service Status"
    logo_html = ""
    try:
        from lannoc_v48_features import get_branding_config
        br = get_branding_config(saved, data_dir)
        if br.get("enabled"):
            brand_name = br.get("brandName") or "LAN NOC"
            brand_sub = br.get("brandSubtitle") or brand_sub
            url = br.get("reportLogoUrl") or br.get("topbarLogoUrl") or ""
            if url:
                logo_html = f'<img src="{_html.escape(url)}" alt="{_html.escape(brand_name)}" style="max-height:38px;max-width:180px;object-fit:contain;margin-right:12px" />'
    except Exception:
        pass

    try:
        from lannoc_v39_features import get_status_page_config
        sp_cfg = get_status_page_config(saved)
    except Exception:
        sp_cfg = {"filterMode": "all", "showOnline": True, "showOffline": True, "maxDevices": 100, "includeIds": [], "excludeIds": []}

    raw_nodes = (topology or {}).get("nodes") or []
    fmode = str(sp_cfg.get("filterMode") or "all")
    show_on = bool(sp_cfg.get("showOnline", True))
    show_off = bool(sp_cfg.get("showOffline", True))
    if fmode == "online_only":
        show_on, show_off = True, False
    elif fmode == "offline_only":
        show_on, show_off = False, True
    inc_set = set(sp_cfg.get("includeIds") or [])
    exc_set = set(sp_cfg.get("excludeIds") or [])
    max_dev = max(1, min(500, int(sp_cfg.get("maxDevices", 100) or 100)))

    def _state(n: dict[str, Any]) -> str:
        # Never-scanned devices are "unknown", not "Operational".
        if n.get("online") is False or str(n.get("status") or "").lower() == "offline":
            return "down"
        return "up" if n.get("online") is True else "unknown"

    def _is_up(n: dict[str, Any]) -> bool:
        return _state(n) == "up"

    def _is_crit(n: dict[str, Any]) -> bool:
        if n.get("critical") or n.get("isCritical"):
            return True
        return str(n.get("category") or n.get("type") or "").lower() in ("router", "gateway", "firewall", "switch", "server", "nas", "ap", "modem")

    nodes = []
    for n in raw_nodes:
        nid = str(n.get("id") or "")
        if fmode == "custom":
            if nid not in inc_set:
                continue
        else:
            if nid in exc_set:
                continue
            if fmode == "critical_only" and not _is_crit(n):
                continue
        st = _state(n)
        if st == "up" and not show_on:
            continue
        if st == "down" and not show_off:
            continue
        nodes.append(n)

    online = [n for n in nodes if _state(n) == "up"]
    offline = [n for n in nodes if _state(n) == "down"]
    all_ok = len(offline) == 0
    banner_col = "#16a34a" if all_ok else ("#d97706" if len(offline) <= 2 else "#dc2626")
    banner_txt = "All Systems Operational" if all_ok else f"{len(offline)} Device(s) Currently Offline"

    # Maintenance: only windows running now or still to come (past ones used to stay listed for ever).
    now_local = time.strftime("%Y-%m-%dT%H:%M")
    maint = [m for m in ((saved or {}).get("v40Maintenance") or []) if isinstance(m, dict) and (not m.get("end") or str(m["end"])[:16] >= now_local)]
    def _when(m: dict[str, Any]) -> str:
        st_, en_ = str(m.get("start") or "")[:16].replace("T", " "), str(m.get("end") or "")[:16].replace("T", " ")
        running = (not st_ or st_ <= now_local.replace("T", " "))
        return ("Now" if running else st_) + (f" – {en_}" if en_ else "")
    maint_html = "".join(
        f'<div class="row"><span>{_html.escape(str(m.get("target") or "Maintenance"))} <span class="muted">{_html.escape(str(m.get("reason") or ""))}</span></span><span class="pill warn">{_html.escape(_when(m))}</span></div>'
        for m in maint[:6]
    ) or '<div class="muted">No active maintenance windows.</div>'

    try:
        from lannoc_status_history import device_history
        hist = device_history(data_dir)
    except Exception:
        hist = {}
    show_ips = bool(sp_cfg.get("showIps", False))
    pill_txt = {"up": "Operational", "down": "Offline", "unknown": "Unknown"}
    pill_cls = {"up": "ok", "down": "bad", "unknown": "unk"}
    order = {"down": 0, "unknown": 1, "up": 2}
    svc_rows = []
    for n in sorted(nodes, key=lambda x: (order[_state(x)], str(x.get("label") or "").lower()))[:max_dev]:
        st = _state(n)
        lbl = str(n.get("label") or n.get("id") or "Device")
        ip = str((n.get("ips") or [n.get("ip") or ""])[0] or "") if show_ips else ""
        h = hist.get(str(n.get("id") or "")) or {}
        bars = "".join(f'<span class="bar {c}"></span>' for c in (h.get("bars") or ["none"] * 30))
        up_pct = h.get("uptime_pct")
        svc_rows.append(
            f'<div class="row"><div><b>{_html.escape(lbl)}</b> <span class="muted">{_html.escape(ip)}</span></div>'
            f'<div style="display:flex;align-items:center;gap:10px"><span class="muted" title="30-day uptime">{"" if up_pct is None else f"{up_pct:g}%"}</span><div class="bars" title="Last 30 days, oldest first">{bars}</div>'
            f'<span class="pill {pill_cls[st]}">{pill_txt[st]}</span></div></div>'
        )

    now_str = time.strftime("%Y-%m-%d %H:%M:%S UTC", time.gmtime())
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{_html.escape(brand_name)} — Status</title>
<style>
body{{margin:0;font-family:system-ui,-apple-system,sans-serif;background:#0b1120;color:#e2e8f0;line-height:1.5}}
.wrap{{max-width:860px;margin:28px auto;padding:0 18px}}
.hdr{{display:flex;align-items:center;justify-content:space-between;margin-bottom:18px;gap:10px}}
.banner{{background:{banner_col};color:#fff;padding:14px 18px;border-radius:12px;font-weight:700;font-size:16px;margin-bottom:18px;display:flex;justify-content:space-between;align-items:center}}
.card{{background:#111827;border:1px solid #1f2937;border-radius:12px;padding:14px 16px;margin-bottom:16px}}
.row{{display:flex;justify-content:space-between;align-items:center;gap:12px;padding:8px 0;border-bottom:1px solid #1f2937;font-size:13px;flex-wrap:wrap}}
.row:last-child{{border-bottom:none}}
.bars{{display:flex;gap:2px}}.bar{{width:4px;height:16px;border-radius:2px;background:#334155}}.bar.ok{{background:#22c55e}}.bar.partial{{background:#f59e0b}}.bar.down{{background:#ef4444}}
.pill{{padding:2px 9px;border-radius:999px;font-size:11px;font-weight:700}}
.pill.ok{{background:rgba(34,197,94,.16);color:#4ade80}}.pill.bad{{background:rgba(239,68,68,.16);color:#f87171}}.pill.warn{{background:rgba(245,158,11,.16);color:#fbbf24}}.pill.unk{{background:rgba(148,163,184,.16);color:#cbd5e1}}
.muted{{color:#94a3b8;font-size:12px}}
#st-gear{{position:fixed;right:14px;bottom:14px;width:38px;height:38px;border-radius:50%;border:1px solid #334155;background:#111827;color:#cbd5e1;font-size:18px;cursor:pointer}}
#st-ov{{position:fixed;inset:0;background:rgba(2,6,23,.72);display:none;align-items:flex-start;justify-content:center;padding:30px 12px;overflow:auto;z-index:9}}
.st-ov-box{{background:#111827;border:1px solid #334155;border-radius:12px;padding:16px;width:100%;max-width:560px;box-sizing:border-box}}
.st-ov-box input,.st-ov-box select{{background:#0b1120;color:#e2e8f0;border:1px solid #334155;border-radius:6px;padding:6px 8px;font-size:13px;box-sizing:border-box}}
.st-ov-box button{{background:#1e293b;color:#e2e8f0;border:1px solid #334155;border-radius:6px;padding:6px 12px;cursor:pointer;font-size:13px}}
.st-ov-box button.pri{{background:#2563eb;border-color:#2563eb}}
.st-devs{{max-height:300px;overflow:auto;border:1px solid #1f2937;border-radius:8px;padding:4px 8px;margin-top:6px}}
.st-devs label{{display:flex;gap:8px;align-items:center;padding:3px 0;font-size:12.5px}}
</style></head><body><div class="wrap">
<div class="hdr"><div style="display:flex;align-items:center">{logo_html}<div><h1 style="margin:0;font-size:20px">{_html.escape(brand_name)}</h1><div class="muted" id="st-sub">{_html.escape(brand_sub)}</div></div></div><div class="muted"><span id="st-upd-lbl">Updated</span> {_html.escape(now_str)}</div></div>
<div class="banner"><span id="st-banner" data-all-ok="{"1" if all_ok else "0"}" data-off-cnt="{len(offline)}">{"✓" if all_ok else "⚠"} {_html.escape(banner_txt)}</span><span id="st-online-cnt" style="font-size:13px;opacity:.92">{len(online)} / {len(nodes)} Online</span></div>
<div class="card"><h3 id="st-hdr-infra" style="margin:0 0 8px;font-size:14px">Monitored Infrastructure (30-Day History)</h3>{"".join(svc_rows) or '<div class="muted" id="st-no-dev">No devices discovered yet.</div>'}</div>
<div class="card"><h3 id="st-hdr-maint" style="margin:0 0 8px;font-size:14px">Planned Maintenance Windows</h3>{maint_html}</div>
</div>
<button type="button" id="st-gear" title="Status page settings (Admin PIN)" aria-label="Status page settings">⚙</button>
<div id="st-ov" role="dialog" aria-modal="true"><div class="st-ov-box"><div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px"><b id="st-ov-title">Status page settings</b><button type="button" id="st-ov-close" aria-label="Close">✕</button></div><div class="st-ov-body"></div></div></div>
<script src="/lannoc-i18n.js"></script>
<script src="/lannoc-i18n-en.js"></script>
<script>
(function(){{
  try {{
    var l = (localStorage.getItem("lanmap_lang_v1") || "en").toLowerCase();
    if (l && l !== "en" && /^[a-z]{{2}}$/.test(l)) {{
      var s = document.createElement("script");
      s.src = "/lannoc-i18n-" + l + ".js";
      s.onload = function() {{
        try {{
          window.LanMapI18n && window.LanMapI18n.setLang && window.LanMapI18n.setLang(l, {{ silent: true }});
          var tr = function(k, fb){{ return (window.LanMapI18n && window.LanMapI18n.t) ? window.LanMapI18n.t("ui." + k, fb) : fb; }};
          var onTxt = tr("v56OnlineLbl", "Online");
          var offTxt = tr("v56OfflineLbl", "Offline");
          var opTxt = tr("v50StOperational", "Operational");
          var sub = document.getElementById("st-sub");
          if (sub && sub.textContent.trim() === "Live Network & Service Status") sub.textContent = tr("v50StSub", "Live Network & Service Status");
          var upd = document.getElementById("st-upd-lbl");
          if (upd) upd.textContent = tr("v50StUpdated", "Updated");
          var cnt = document.getElementById("st-online-cnt");
          if (cnt) cnt.textContent = cnt.textContent.replace("Online", onTxt);
          var b = document.getElementById("st-banner");
          if (b) {{
            if (b.dataset.allOk === "1") b.textContent = "✓ " + tr("v50StAllOk", "All Systems Operational");
            else b.textContent = "⚠ " + (b.dataset.offCnt || "0") + " " + tr("v50StDevOff", "Device(s) Currently Offline");
          }}
          var hi = document.getElementById("st-hdr-infra");
          if (hi) hi.textContent = tr("v50StInfraHdr", "Monitored Infrastructure (30-Day History)");
          var hm = document.getElementById("st-hdr-maint");
          if (hm) hm.textContent = tr("v50StMaintHdr", "Planned Maintenance Windows");
          var nd = document.getElementById("st-no-dev");
          if (nd) nd.textContent = tr("v50StNoDev", "No devices discovered yet.");
          document.querySelectorAll(".card .muted").forEach(function(el){{
            if (el.textContent.trim() === "No active maintenance windows.") el.textContent = tr("v50StNoMaint", "No active maintenance windows.");
          }});
          document.querySelectorAll(".pill.ok").forEach(function(el){{
            var tx = el.textContent.trim();
            if (tx === "Operational") el.textContent = opTxt;
            else if (tx === "Online") el.textContent = onTxt;
          }});
          document.querySelectorAll(".pill.bad").forEach(function(el){{ if (el.textContent.trim() === "Offline") el.textContent = offTxt; }});
          document.querySelectorAll(".pill.unk").forEach(function(el){{ el.textContent = tr("v69StUnknown", "Unknown"); }});
        }} catch(e) {{}}
      }};
      document.head.appendChild(s);
    }}
  }} catch(e) {{}}
}})();
</script>
<script>""" + _STATUS_SETTINGS_JS + """</script></body></html>"""


# ── 6. Automated Rogue-Host Quarantine ───────────────────────────────────────

def _quarantine_path(data_dir: Path) -> Path:
    return Path(data_dir) / "v50_quarantine.json"


def list_quarantined(data_dir: Path) -> list[dict[str, Any]]:
    p = _quarantine_path(data_dir)
    if not p.is_file():
        return []
    try:
        arr = json.loads(p.read_text(encoding="utf-8"))
        return arr if isinstance(arr, list) else []
    except Exception:
        return []


def quarantine_host(saved: dict[str, Any], data_dir: Path, ip: str = "", mac: str = "", reason: str = "Honeypot / ARP Guard", release: bool = False) -> dict[str, Any]:
    arr = list_quarantined(data_dir)
    ip_s = str(ip or "").strip()
    mac_s = str(mac or "").strip().lower()
    if not ip_s and not mac_s:
        raise ValueError("IP or MAC address is required")
    if release:
        arr = [x for x in arr if not ((ip_s and x.get("ip") == ip_s) or (mac_s and x.get("mac") == mac_s))]
        _quarantine_path(data_dir).write_text(json.dumps(arr[:100], indent=2), encoding="utf-8")
        return {"ok": True, "action": "released", "quarantined": arr}
    rec = {
        "id": "q_" + secrets.token_hex(4),
        "ip": ip_s,
        "mac": mac_s,
        "reason": str(reason or "Quarantined")[:160],
        "method": str(((saved or {}).get("router") or {}).get("type") or "firewall_ledger"),
        "createdAt": time.strftime("%Y-%m-%d %H:%M:%S"),
    }
    arr = [x for x in arr if not ((ip_s and x.get("ip") == ip_s) or (mac_s and x.get("mac") == mac_s))]
    arr.insert(0, rec)
    _quarantine_path(data_dir).write_text(json.dumps(arr[:100], indent=2), encoding="utf-8")
    return {"ok": True, "action": "quarantined", "record": rec, "quarantined": arr}


# ── 7. Live Syslog / SNMP Trap Regex Trigger Rules ───────────────────────────

def get_syslog_rules(saved: dict[str, Any]) -> list[dict[str, Any]]:
    arr = (saved or {}).get("v50SyslogRules")
    return list(arr) if isinstance(arr, list) else []


def save_syslog_rule(saved: dict[str, Any], body: dict[str, Any]) -> list[dict[str, Any]]:
    arr = get_syslog_rules(saved)
    if body.get("deleteId"):
        arr = [r for r in arr if r.get("id") != str(body.get("deleteId"))]
    else:
        pat = str(body.get("pattern") or "").strip()
        if not pat:
            raise ValueError("Regex pattern is required")
        re.compile(pat)  # validate regex
        rid = str(body.get("id") or ("sr_" + secrets.token_hex(4)))
        item = {
            "id": rid,
            "name": str(body.get("name") or pat)[:60],
            "pattern": pat[:160],
            "action": str(body.get("action") or "flow"),  # flow | ticket
            "flowId": str(body.get("flowId") or ""),
            "enabled": bool(body.get("enabled", True)),
        }
        arr = [r for r in arr if r.get("id") != rid]
        arr.insert(0, item)
    saved["v50SyslogRules"] = arr[:40]
    return arr


# ── 8. Hardware Lifecycle & 3-Year Replacement / TCO Budget Forecast ─────────

def build_tco_forecast(saved: dict[str, Any], topology: dict[str, Any]) -> dict[str, Any]:
    assets = (saved or {}).get("v40Assets") or {}
    nodes = (topology or {}).get("nodes") or []
    node_map = {str(n.get("id")): n for n in nodes}
    cur_year = _dt.datetime.now().year
    years = {cur_year: 0.0, cur_year + 1: 0.0, cur_year + 2: 0.0}
    expiring: list[dict[str, Any]] = []

    if isinstance(assets, dict):
        for nid, a in assets.items():
            if not isinstance(a, dict):
                continue
            cost = float(a.get("cost") or a.get("replacementCost") or 0.0)
            eol = str(a.get("warrantyEnd") or a.get("eol") or "").strip()
            yr = cur_year + 2
            m = re.search(r"(20\d{2})", eol)
            if m:
                yr = int(m.group(1))
            if yr in years:
                years[yr] = round(years[yr] + cost, 2)
            elif yr < cur_year:
                years[cur_year] = round(years[cur_year] + cost, 2)
            lbl = str(a.get("name") or (node_map.get(nid) or {}).get("label") or nid)
            if eol or cost > 0:
                expiring.append({"nodeId": nid, "name": lbl, "eol": eol or f"{yr}-12-31", "cost": cost, "serial": str(a.get("serial") or "")})

    expiring.sort(key=lambda x: x["eol"])
    total_3y = round(sum(years.values()), 2)
    return {
        "ok": True,
        "total3YearEur": total_3y,
        "assetCount": len(expiring),
        "byYear": [{"year": y, "eur": years[y]} for y in sorted(years)],
        "items": expiring[:20],
    }


# ── 9. Disaster-Recovery Backup Drill & Integrity Verifier ───────────────────

def run_dr_backup_drill(saved: dict[str, Any], data_dir: Path) -> dict[str, Any]:
    d = Path(data_dir)
    checks: list[dict[str, Any]] = []

    for fname in ("topology.json", "settings.json"):
        fp = d / fname
        if not fp.is_file():
            checks.append({"name": fname, "ok": False, "detail": "Missing file"})
        else:
            try:
                raw = fp.read_bytes()
                parsed = json.loads(raw.decode("utf-8"))
                sha = hashlib.sha256(raw).hexdigest()[:12]
                extra = f"{len(parsed.get('nodes') or [])} nodes" if fname == "topology.json" else f"{len(parsed)} keys"
                checks.append({"name": fname, "ok": True, "detail": f"Valid JSON ({extra}, sha256:{sha})"})
            except Exception as exc:
                checks.append({"name": fname, "ok": False, "detail": f"Corrupt JSON: {exc}"})

    bdir = d / "backups"
    snaps = sorted(bdir.glob("*.json"), key=lambda p: p.stat().st_mtime, reverse=True) if bdir.is_dir() else []
    if snaps:
        latest = snaps[0]
        try:
            j = json.loads(latest.read_text(encoding="utf-8"))
            checks.append({"name": "Latest Local Snapshot", "ok": True, "detail": f"{latest.name} ({len(j.get('nodes') or [])} nodes, {len(snaps)} total)"})
        except Exception as exc:
            checks.append({"name": "Latest Local Snapshot", "ok": False, "detail": f"{latest.name}: {exc}"})
    else:
        checks.append({"name": "Latest Local Snapshot", "ok": False, "detail": "No local backup snapshots in /data/backups/"})

    db_path = d / "lannoc_business.db"
    if db_path.is_file():
        try:
            conn = sqlite3.connect(str(db_path))
            res = conn.execute("PRAGMA integrity_check").fetchone()
            conn.close()
            ok_db = bool(res and str(res[0]).lower() == "ok")
            checks.append({"name": "SQLite Business DB", "ok": ok_db, "detail": f"PRAGMA integrity_check → {res[0] if res else 'unknown'}"})
        except Exception as exc:
            checks.append({"name": "SQLite Business DB", "ok": False, "detail": str(exc)})

    passed = sum(1 for c in checks if c["ok"])
    score = round((passed / max(1, len(checks))) * 100)
    return {
        "ok": passed == len(checks),
        "score": score,
        "grade": "A+" if score == 100 else ("B" if score >= 66 else "C"),
        "checkedAt": time.strftime("%Y-%m-%d %H:%M:%S"),
        "checks": checks,
    }
