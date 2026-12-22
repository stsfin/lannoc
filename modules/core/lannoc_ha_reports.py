"""HA failover config, UI visibility settings, scheduled reports, and OS EOL support dates.
Extracted from modules/rmm/lannoc_msp.py.
"""
from __future__ import annotations

import csv
import html as _html
import io
import re
import secrets
import time
import urllib.error
import urllib.request
from datetime import datetime as _dt, timedelta, timezone
from pathlib import Path
from typing import Any
from lannoc_common import csv_cell
from lannoc_msp_ops import (
    SCHEDULABLE_REPORTS,
    _EMAIL_RE,
    _REPORT_TYPES,
    _STATE_LOCK,
    _TOGGLEABLE_TABS,
    _default_state,
    _load_state,
    _now_iso_utc,
    _save_state,
    get_report_schedule,
    report_period_key,
)

def _resolve_secret(val: str) -> str:
    s = str(val or "").strip()
    if not s:
        return ""
    from lannoc_automation import resolve_secret
    return resolve_secret(s)


def _mask(val: str) -> str:
    s = str(val or "")
    if not s:
        return ""
    if s.startswith("${"):
        return s
    return "••••••••" + s[-4:] if len(s) > 6 else "••••••"




# Server addresses end up in install scripts that run as administrator: plain host, port and path only.
SERVER_URL_RE = re.compile(r"https?://(?:[A-Za-z0-9][A-Za-z0-9._-]{0,252}|\[[0-9A-Fa-f:.]{2,45}\])(?::[0-9]{1,5})?(?:/[A-Za-z0-9._~/-]*)?")


def failover_urls(data_dir: Path | str) -> list[str]:
    """The standby servers a newly installed agent gets, when failover is on."""
    ha = get_ha_config(data_dir)["ha"]
    return [u for u in ha.get("standby_urls") or [] if SERVER_URL_RE.fullmatch(str(u))] if ha.get("enabled") else []


def get_ha_config(data_dir: Path | str) -> dict[str, Any]:
    with _STATE_LOCK:
        st = _load_state(data_dir)
        return {"ok": True, "ha": dict(st.get("ha_config") or _default_state()["ha_config"])}


def save_ha_config(data_dir: Path | str, body: dict[str, Any]) -> dict[str, Any]:
    standbys = []
    raw_sb = body.get("standby_urls")
    if isinstance(raw_sb, str):
        raw_sb = [x.strip() for x in re.split(r"[\r\n,]+", raw_sb) if x.strip()]
    if isinstance(raw_sb, list):
        standbys = [str(u).strip().rstrip("/") for u in raw_sb[:6] if str(u).strip()]
    primary = str(body.get("primary_url") or "").strip().rstrip("/")
    for u in [primary] * bool(primary) + standbys:
        if not SERVER_URL_RE.fullmatch(u):
            return {"ok": False, "error": f"This is no server address: {u[:120]}", "error_key": "haErrUrl", "error_params": {"url": u[:120]}}
    with _STATE_LOCK:
        st = _load_state(data_dir)
        ha = st.setdefault("ha_config", _default_state()["ha_config"])
        ha["enabled"] = bool(body.get("enabled", False))
        ha["primary_url"] = primary
        ha["standby_urls"] = standbys
        _save_state(data_dir, st)
        return {"ok": True, "ha": dict(ha)}


def probe_ha_peers(data_dir: Path | str) -> dict[str, Any]:
    with _STATE_LOCK:
        st = _load_state(data_dir)
        ha = dict(st.get("ha_config") or _default_state()["ha_config"])
    urls = ([ha["primary_url"]] if ha.get("primary_url") else []) + list(ha.get("standby_urls") or [])
    results = {}
    for u in urls:
        t0 = time.monotonic()
        try:
            req = urllib.request.Request(u + "/api/health", method="GET")
            with urllib.request.urlopen(req, timeout=4) as resp:
                results[u] = {"online": resp.status == 200, "status": resp.status, "latency_ms": round((time.monotonic() - t0) * 1000, 1)}
        except Exception as exc:
            results[u] = {"online": False, "error": str(exc)[:120], "latency_ms": round((time.monotonic() - t0) * 1000, 1)}
    with _STATE_LOCK:
        st = _load_state(data_dir)
        st["ha_config"]["last_check"] = _now_iso_utc()
        st["ha_config"]["standby_status"] = results
        _save_state(data_dir, st)
    return {"ok": True, "checked_at": _now_iso_utc(), "peers": results}


# ===========================================================================
# 17.7 Global Top-Bar Feature Visibility (Single-User; Map & Settings locked ON)
# ===========================================================================

def get_ui_visibility(data_dir: Path | str) -> dict[str, Any]:
    with _STATE_LOCK:
        st = _load_state(data_dir)
        vis = dict(st.get("ui_visibility") or {"hidden_tabs": []})
    # Enforce hard invariant: 'map' and 'settings' can NEVER be hidden
    hidden = [t for t in (vis.get("hidden_tabs") or []) if t in _TOGGLEABLE_TABS]
    return {"ok": True, "hidden_tabs": hidden, "toggleable_tabs": list(_TOGGLEABLE_TABS), "locked_tabs": ["map", "settings"]}


def save_ui_visibility(data_dir: Path | str, body: dict[str, Any]) -> dict[str, Any]:
    raw = body.get("hidden_tabs")
    if not isinstance(raw, list):
        return {"ok": False, "error": "hidden_tabs must be a list"}
    # Strip 'map', 'settings', or any unknown tab id so single-user mode can never lock itself out
    hidden = sorted({str(t).strip().lower() for t in raw if str(t).strip().lower() in _TOGGLEABLE_TABS})
    with _STATE_LOCK:
        st = _load_state(data_dir)
        st["ui_visibility"] = {"hidden_tabs": hidden}
        _save_state(data_dir, st)
    return {"ok": True, "hidden_tabs": hidden, "locked_tabs": ["map", "settings"]}


# ===========================================================================
# 17.8 Unified Scheduled Reports Center (6 MSP/RMM Reports)
# ===========================================================================

def list_report_schedules(data_dir: Path | str) -> dict[str, Any]:
    with _STATE_LOCK:
        st = _load_state(data_dir)
        return {
            "ok": True,
            "schedules": list(st.get("report_schedules") or []),
            "history": list(st.get("report_history") or [])[-30:],
            "available_types": list(SCHEDULABLE_REPORTS),
        }


def save_report_schedule(data_dir: Path | str, body: dict[str, Any]) -> dict[str, Any]:
    name = str(body.get("name") or "").strip()[:120]
    if not name:
        return {"ok": False, "error": "Schedule name is required"}
    rtypes = [r for r in (body.get("report_types") or ["patch_summary"]) if r in SCHEDULABLE_REPORTS][:12]
    if not rtypes:
        rtypes = ["patch_summary"]
    freq = str(body.get("frequency") or "weekly").strip().lower()
    if freq not in ("daily", "weekly", "monthly"):
        freq = "weekly"
    rid = str(body.get("id") or f"rpt_{secrets.token_hex(5)}")
    sched = {
        "id": rid,
        "name": name,
        "report_types": rtypes,
        "frequency": freq,
        "run_hour": max(0, min(23, int(body.get("run_hour") if body.get("run_hour") is not None else 7))),
        "customer_id": str(body.get("customer_id") or "").strip()[:64],
        "recipients": [r for r in (str(x).strip() for x in (body.get("recipients") if isinstance(body.get("recipients"), list) else str(body.get("recipients") or "").replace(";", ",").split(","))) if _EMAIL_RE.match(r)][:10],
        "channels": ["email"],
        "enabled": bool(body.get("enabled", True)),
        "updated_at": _now_iso_utc(),
    }
    with _STATE_LOCK:
        st = _load_state(data_dir)
        arr = st.setdefault("report_schedules", [])
        idx = next((i for i, x in enumerate(arr) if x.get("id") == rid), None)
        if idx is not None:
            for k in ("last_run", "last_status", "last_error", "last_period", "last_attempt_ts"):
                if arr[idx].get(k) is not None:
                    sched[k] = arr[idx][k]
            arr[idx] = sched
        else:
            # The first e-mail goes out in the next period; "Send now" sends one straight away.
            sched["last_period"] = report_period_key(freq, _dt.now(timezone.utc))
            arr.append(sched)
        _save_state(data_dir, st)
    return {"ok": True, "schedule": sched}


def delete_report_schedule(data_dir: Path | str, sched_id: str) -> dict[str, Any]:
    with _STATE_LOCK:
        st = _load_state(data_dir)
        before = len(st.get("report_schedules", []))
        st["report_schedules"] = [s for s in st.get("report_schedules", []) if s.get("id") != sched_id]
        if len(st["report_schedules"]) == before:
            return {"ok": False, "error": "Report schedule not found"}
        _save_state(data_dir, st)
    return {"ok": True, "deleted": sched_id}


# Support end dates (vendor standard support; Debian: end of LTS). Checked against today's date, so the report
# stays right without code changes until a new release line appears.
_OS_SUPPORT_END = {
    ("windows", "7"): "2020-01-14", ("windows", "8"): "2016-01-12", ("windows", "8.1"): "2023-01-10",
    ("windows", "10"): "2025-10-14",
    ("server", "2008"): "2020-01-14", ("server", "2012"): "2023-10-10", ("server", "2016"): "2027-01-12",
    ("server", "2019"): "2029-01-09", ("server", "2022"): "2031-10-14",
    ("ubuntu", "16.04"): "2021-04-30", ("ubuntu", "18.04"): "2023-05-31", ("ubuntu", "20.04"): "2025-05-29",
    ("ubuntu", "22.04"): "2027-06-01", ("ubuntu", "24.04"): "2029-05-31",
    ("debian", "9"): "2022-06-30", ("debian", "10"): "2024-06-30", ("debian", "11"): "2026-08-31", ("debian", "12"): "2028-06-30",
    ("centos", "7"): "2024-06-30", ("centos", "8"): "2021-12-31",
}


def os_support_end(os_version: str) -> tuple[str, str]:
    """(product line, support end date) for an agent's os_version, or ("", "") when unknown."""
    v = str(os_version or "").lower()
    m = re.search(r"windows server (\d{4})", v)
    if m:
        return f"Windows Server {m.group(1)}", _OS_SUPPORT_END.get(("server", m.group(1)), "")
    m = re.search(r"windows (11|10|8\.1|8|7)\b", v)
    if m:
        ver = m.group(1)
        # Some agents report Windows 11 as "Windows 10" (registry ProductName); build 22000+ is Windows 11.
        b = re.search(r"\b(2[2-9]\d{3})\b", v)
        if ver == "10" and b:
            ver = "11"
        return f"Windows {ver}", _OS_SUPPORT_END.get(("windows", ver), "")
    m = re.search(r"ubuntu (\d\d\.\d\d)", v)
    if m:
        return f"Ubuntu {m.group(1)}", _OS_SUPPORT_END.get(("ubuntu", m.group(1)), "")
    m = re.search(r"debian\D*(\d+)", v)
    if m:
        return f"Debian {m.group(1)}", _OS_SUPPORT_END.get(("debian", m.group(1)), "")
    m = re.search(r"centos\D*(\d)", v)
    if m:
        return f"CentOS {m.group(1)}", _OS_SUPPORT_END.get(("centos", m.group(1)), "")
    return "", ""


def _encryption_state(a: dict[str, Any]) -> str:
    """protected / not_protected / unknown, from the inventory scan, else the heartbeat's BitLocker flag."""
    st = str((((a.get("inventory") or {}).get("encryption") or {}).get("status")) or "").strip().lower()
    if st in ("protected", "encrypted", "on", "active", "1"):
        return "protected"
    if st in ("unprotected", "unencrypted", "off", "0", "not_protected"):
        return "not_protected"
    bl = (a.get("telemetry") or {}).get("bitlocker_active")
    if bl is True:
        return "protected"
    if bl is False:
        return "not_protected"
    return "unknown"


def _in_scope(agent: dict[str, Any], customer_id: str, allowed_customers: Any) -> bool:
    cid = str(agent.get("customer_id") or "")
    if allowed_customers is not None and cid not in allowed_customers:
        return False
    return not customer_id or customer_id == "all" or cid == customer_id


def generate_report(
    data_dir: Path | str,
    report_type: str,
    customer_id: str = "",
    rmm_agents: list[dict[str, Any]] | None = None,
    rmm_audit: list[dict[str, Any]] | None = None,
    brand_name: str = "Z9 Control Center",
    terminal_sessions: list[dict[str, Any]] | None = None,
    allowed_customers: Any = None,
) -> dict[str, Any]:
    """allowed_customers: None = every customer; otherwise the customer IDs this user's role may see."""
    if report_type not in _REPORT_TYPES:
        return {"ok": False, "error": f"Unknown report_type '{report_type}'"}
    agents = [a for a in (rmm_agents or []) if not a.get("revoked") and _in_scope(a, customer_id, allowed_customers)]
    scoped = bool(customer_id and customer_id != "all") or allowed_customers is not None
    agent_ids = {a.get("agent_id") for a in agents}
    now_dt = _dt.now(timezone.utc)
    now_iso = _now_iso_utc()
    rows: list[dict[str, Any]] = []
    summary: dict[str, Any] = {"endpoints": len(agents)}
    title = report_type.replace("_", " ").title()

    if report_type == "patch_summary":
        title = "Patch Summary Report (Missing, Needed & Critical)"
        crit_total = needed_total = blocked_total = uptodate = not_scanned = reboot_cnt = 0
        for a in agents:
            tel = a.get("telemetry") or {}
            pend = int(tel.get("pending_updates") or 0)
            sec = int(tel.get("security_updates") or 0)
            blk = len(a.get("blocked_updates") or [])
            scanned = bool(tel.get("updates_scanned_at"))
            if not scanned:
                not_scanned += 1
                status = "Not scanned"
            else:
                crit_total += sec
                needed_total += max(0, pend - sec)
                blocked_total += blk
                status = "Up-to-Date" if pend == 0 else ("Critical" if sec > 0 else "Needed")
                if pend == 0:
                    uptodate += 1
            rows.append({
                "hostname": a.get("hostname"), "customer": a.get("customer_name") or "", "site": a.get("site") or "",
                "os": a.get("os") or "", "critical": sec if scanned else "", "needed": max(0, pend - sec) if scanned else "",
                "blocked": blk,
                "reboot_pending": {True: "Yes", False: "No"}.get(tel.get("reboot_pending"), "Unknown"),
                "last_scan": str(tel.get("updates_scanned_at") or "")[:16].replace("T", " "), "status": status,
            })
            reboot_cnt += 1 if tel.get("reboot_pending") is True else 0
        summary.update({"critical": crit_total, "needed": needed_total, "blocked": blocked_total, "up_to_date": uptodate, "not_scanned": not_scanned, "reboot_pending": reboot_cnt})

    elif report_type == "disk_smart_health":
        title = "Disk Space, S.M.A.R.T. & Hardware Health Report"
        warn_disks = smart_warn = stale = no_smart = 0
        for a in agents:
            tel = a.get("telemetry") or {}
            hw = (a.get("inventory") or {}).get("hardware_health") or {}
            disks = tel.get("disks") or []
            max_pct = max([float(d.get("used_pct") or 0) for d in disks] or [0.0])
            if max_pct >= 80:
                warn_disks += 1
            hw_disks = hw.get("disks") or []
            bad_smart = [d for d in hw_disks if str(d.get("health") or "OK").upper() not in ("OK", "HEALTHY", "PASSED")]
            if bad_smart:
                smart_warn += 1
                smart = "WARN"
            elif hw_disks:
                smart = "OK"
            else:
                no_smart += 1
                smart = "No data"  # no hardware scan yet, or a platform that reports no disk health
            if not a.get("online"):
                stale += 1
            rows.append({
                "hostname": a.get("hostname"), "online": bool(a.get("online")), "max_disk_pct": round(max_pct, 1) if disks else "",
                "smart_status": smart, "battery_pct": hw.get("battery_pct") if hw.get("battery_pct") is not None else "",
            })
        summary.update({"disks_over_80pct": warn_disks, "smart_warnings": smart_warn, "smart_no_data": no_smart, "offline_endpoints": stale})

    elif report_type == "security_encryption":
        title = "Security & Encryption Posture Report"
        counts = {"protected": 0, "not_protected": 0, "unknown": 0}
        no_escrow = alerts_tot = 0
        for a in agents:
            state = _encryption_state(a)
            counts[state] += 1
            if state == "protected" and not a.get("has_escrow_key"):
                no_escrow += 1
            al_cnt = len(a.get("alerts") or [])
            alerts_tot += al_cnt
            rows.append({
                "hostname": a.get("hostname"), "encryption": state.replace("_", " "), "escrow_key": bool(a.get("has_escrow_key")),
                "active_alerts": al_cnt, "agent_version": a.get("agent_version") or "",
            })
        summary.update({"encrypted": counts["protected"], "not_encrypted": counts["not_protected"], "encryption_unknown": counts["unknown"],
                        "encrypted_without_escrow_key": no_escrow, "active_alerts": alerts_tot})

    elif report_type == "software_eol":
        title = "Software Inventory & OS End-of-Life Report"
        eol = soon = unknown = 0
        for a in agents:
            osv = str(a.get("os_version") or a.get("os") or "")
            product, end = os_support_end(osv)
            if not product:
                status = "Unknown"
                unknown += 1
            elif not end:
                status = "Supported"
            else:
                days = (_dt.fromisoformat(end).replace(tzinfo=timezone.utc) - now_dt).days
                if days < 0:
                    status = "End of life"
                    eol += 1
                elif days <= 183:
                    status = f"Ends in {days} days"
                    soon += 1
                else:
                    status = "Supported"
            sw = (a.get("inventory") or {}).get("software") or []
            rows.append({
                "hostname": a.get("hostname"), "os_version": osv, "os_line": product, "support_ends": end,
                "status": status, "software_count": len(sw) if sw else "",
            })
        summary.update({"end_of_life": eol, "ending_within_6_months": soon, "os_unknown": unknown})

    elif report_type == "customer_exec_summary":
        title = f"{brand_name} — MSP Executive Summary"
        n = len(agents)
        online_cnt = sum(1 for a in agents if a.get("online"))
        scanned = [a for a in agents if (a.get("telemetry") or {}).get("updates_scanned_at")]
        patched_cnt = sum(1 for a in scanned if int((a.get("telemetry") or {}).get("pending_updates") or 0) == 0)
        enc_known = [a for a in agents if _encryption_state(a) != "unknown"]
        enc_cnt = sum(1 for a in enc_known if _encryption_state(a) == "protected")
        since = (now_dt - timedelta(days=30)).isoformat()
        with _STATE_LOCK:
            st = _load_state(data_dir)
            resolved_tkts = sum(
                1 for t in (st.get("tickets") or [])
                if t.get("status") in ("resolved", "closed") and str(t.get("updated_at") or "") >= since
                and (not scoped or t.get("customer_id") in ({customer_id} if customer_id and customer_id != "all" else set(allowed_customers or [])))
            )
        pct = lambda a, b: round(a / b * 100, 1) if b else "n/a"
        summary.update({
            "online_now_pct": pct(online_cnt, n),
            "patch_compliance_pct": pct(patched_cnt, len(scanned)),
            "not_scanned_for_updates": n - len(scanned),
            "encryption_pct": pct(enc_cnt, len(enc_known)),
            "encryption_unknown": n - len(enc_known),
            "tickets_resolved_30_days": resolved_tkts,
        })
        rows = [{"metric": k.replace("_", " ").title(), "value": v} for k, v in summary.items()]

    elif report_type == "rmm_audit_activity":
        title = "RMM Audit & Remote Access Activity Report"
        aud = list(rmm_audit or [])  # newest first
        if scoped:
            aud = [e for e in aud if e.get("agent_id") in agent_ids]
        act = lambda e: str(e.get("action") or "")
        summary.update({
            "remote_desktop_events": sum(1 for e in aud if act(e).startswith("rd_") or "_rd_" in act(e)),
            "script_events": sum(1 for e in aud if "command" in act(e) or "dispatch" in act(e) or "script" in act(e)),
            "escrow_key_reveals": sum(1 for e in aud if "escrow" in act(e) and ("reveal" in act(e) or "view" in act(e))),
            "total_events": len(aud),
        })
        summary.pop("endpoints", None)
        rows = [
            {"at": str(e.get("ts") or e.get("at") or "")[:19].replace("T", " "), "action": act(e), "actor": e.get("actor") or e.get("operator") or "",
             "hostname": e.get("hostname") or e.get("agent_id") or ""}
            for e in aud[:100]
        ]

    elif report_type == "terminal_usage":
        title = "Web Terminal Usage Report (last 30 days)"
        sess = [r for r in (terminal_sessions or []) if not scoped or r.get("agent_id") in agent_ids]
        rows = [{k: v for k, v in r.items() if k != "agent_id"} for r in sess]
        summary.pop("endpoints", None)  # enrolled-endpoint count says nothing about terminal use
        minutes = sum(float(r.get("minutes") or 0) for r in rows)
        summary.update({
            "sessions": len(rows),
            "users": len({r.get("user") for r in rows if r.get("user")}),
            "endpoints_accessed": len({r.get("endpoint") for r in rows if r.get("endpoint")}),
            "hours_total": round(minutes / 60, 1),
            "commands_typed": sum(int(r.get("commands") or 0) for r in rows),
            "with_ai_summary": sum(1 for r in rows if r.get("ai_summary")),
        })

    # Build CSV & Print-ready HTML
    csv_buf = io.StringIO()
    if rows:
        writer = csv.DictWriter(csv_buf, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows({k: csv_cell(v) for k, v in r.items()} for r in rows)
    csv_text = csv_buf.getvalue()

    th = "".join(f"<th>{_html.escape(str(k).replace('_',' ').title())}</th>" for k in (rows[0].keys() if rows else ["Info"]))
    trs = "".join(
        "<tr>" + "".join(f"<td>{_html.escape(str(v))}</td>" for v in r.values()) + "</tr>"
        for r in rows
    ) or "<tr><td>No records matched the selected filter.</td></tr>"
    cards = "".join(
        f"<div class='kpi'><div class='kv'>{_html.escape(str(v))}</div><div class='kl'>{_html.escape(str(k).replace('_',' ').title())}</div></div>"
        for k, v in summary.items()
    )
    html_doc = f"""<!doctype html><html lang="en"><head><meta charset="utf-8"><title>{_html.escape(title)}</title>
<style>body{{font-family:system-ui,sans-serif;background:#0b1220;color:#e2e8f0;padding:24px}}
.kpis{{display:flex;flex-wrap:wrap;gap:12px;margin:16px 0}}.kpi{{background:#111c32;border:1px solid #1e293b;border-radius:8px;padding:12px 18px;min-width:130px}}
.kv{{font-size:22px;font-weight:700;color:#38bdf8}}.kl{{font-size:12px;color:#94a3b8}}
table{{width:100%;border-collapse:collapse;background:#111c32;border-radius:8px;overflow:hidden}}
th,td{{padding:9px 12px;border-bottom:1px solid #1e293b;text-align:left;font-size:13px}}th{{background:#0f172a;color:#94a3b8}}
@media print{{body{{background:#fff;color:#000}}.kpi,table,th{{background:#fff;color:#000;border-color:#ccc}}}}</style></head>
<body><h1>{_html.escape(title)}</h1><div style="color:#94a3b8;font-size:13px">{_html.escape(brand_name)} · Generated {now_iso[:19]} UTC</div>
<div class="kpis">{cards}</div><table><thead><tr>{th}</tr></thead><tbody>{trs}</tbody></table></body></html>"""

    rec = {"id": f"rh_{secrets.token_hex(4)}", "report_type": report_type, "title": title, "customer_id": customer_id, "generated_at": now_iso, "summary": summary}
    with _STATE_LOCK:
        st = _load_state(data_dir)
        st.setdefault("report_history", []).append(rec)
        st["report_history"] = st["report_history"][-50:]
        _save_state(data_dir, st)

    return {"ok": True, "report": rec, "summary": summary, "rows": rows, "csv": csv_text, "html": html_doc}


# ── HTTP Router table (modules/core/lannoc_router.py) ────────────────────────
def route_v57_ha_config_get(req: Any) -> None:
    req.send(200, get_ha_config(req.data_dir))


def route_v57_ha_config_save(req: Any) -> None:
    req.send_result(save_ha_config(req.data_dir, req.body(allow_empty=False)))


def route_v57_ha_probe(req: Any) -> None:
    req.send(200, probe_ha_peers(req.data_dir))


def route_v57_ui_vis_get(req: Any) -> None:
    req.send(200, get_ui_visibility(req.data_dir))


def route_v57_ui_vis_save(req: Any) -> None:
    req.send_result(save_ui_visibility(req.data_dir, req.body(allow_empty=False)))


def route_v57_report_schedules_list(req: Any) -> None:
    res = list_report_schedules(req.data_dir)
    if not req.http._report_admin_ok():  # the page still shows the schedules, without the e-mail addresses
        res["schedules"] = [{k: v for k, v in sc.items() if k != "recipients"} for sc in res["schedules"]]
    req.send(200, res)


def route_v57_report_schedules_save(req: Any) -> None:
    req.send_result(save_report_schedule(req.data_dir, req.body(allow_empty=False)))


def route_v57_report_schedules_run(req: Any) -> None:
    body = req.body(allow_empty=False)
    sc = get_report_schedule(req.data_dir, str(body.get("id") or ""))
    if not sc:
        req.send(404, {"ok": False, "error": "Report schedule not found"})
        return
    runner = req.service("run_report_schedule")
    req.send_result(runner(sc, manual=True))


def route_v57_report_schedules_delete(req: Any) -> None:
    req.send_result(delete_report_schedule(req.data_dir, str(req.body(allow_empty=False).get("id") or "")))


def route_v57_reports_generate(req: Any) -> None:
    body = req.body(allow_empty=False)
    rtype = str(body.get("report_type") or "patch_summary").strip()
    cid = str(body.get("customer_id") or "").strip()
    fmt = str(body.get("format") or "json").strip().lower()
    res, status = req.http._build_scoped_report(rtype, cid)
    if not res.get("ok"):
        req.send(status, res)
        return
    if fmt == "csv":
        req.send_bytes(200, "text/csv; charset=utf-8", res["csv"].encode("utf-8"))
    elif fmt == "html":
        req.send_bytes(200, "text/html; charset=utf-8", res["html"].encode("utf-8"))
    else:
        req.send(200, res)


ROUTES = [
    ("GET", "/api/v57/ha/config", route_v57_ha_config_get, None),
    ("POST", "/api/v57/ha/config", route_v57_ha_config_save, None),
    ("POST", "/api/v57/ha/probe", route_v57_ha_probe, None),
    ("GET", "/api/v57/ui-visibility", route_v57_ui_vis_get, None),
    ("POST", "/api/v57/ui-visibility", route_v57_ui_vis_save, None),
    ("GET", "/api/v57/reports/schedules", route_v57_report_schedules_list, None),
    ("POST", "/api/v57/reports/schedules/save", route_v57_report_schedules_save, None),
    ("POST", "/api/v57/reports/schedules/run", route_v57_report_schedules_run, None),
    ("POST", "/api/v57/reports/schedules/delete", route_v57_report_schedules_delete, None),
    ("POST", "/api/v57/reports/generate", route_v57_reports_generate, None),
]


