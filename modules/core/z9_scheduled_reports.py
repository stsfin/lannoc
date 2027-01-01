"""Reports about the endpoints and the schedules that e-mail them (/api/v57/reports/*)."""
from __future__ import annotations

import csv
import html as _html
import io
import re
import secrets
from datetime import datetime as _dt, timedelta, timezone
from pathlib import Path
from typing import Any, Callable

from z9_common import csv_cell
from z9_enterprise_store import _load_state, _now_iso_utc, _save_state, _STATE_LOCK
from z9_page_text import html_lang, ui_text

_REPORT_TYPES = (
    "patch_summary",
    "disk_smart_health",
    "security_encryption",
    "software_eol",
    "customer_exec_summary",
    "rmm_audit_activity",
    "terminal_usage",
    "ticket_desk",
)

# Everything a schedule can e-mail: the RMM reports above plus the network reports and exports.
NETWORK_REPORTS = ("network_executive", "network_full", "network_inventory", "network_changes", "exec_report", "assets_csv", "compliance_pack")
SCHEDULABLE_REPORTS = _REPORT_TYPES + NETWORK_REPORTS
_EMAIL_RE = re.compile(r"^[^@\s,;<>]+@[^@\s,;<>]+\.[^@\s,;<>]+$")


def report_period_key(frequency: str, when: _dt) -> str:
    """Daily: the date; weekly: the ISO week (from Monday); monthly: the month. One run per period."""
    if frequency == "daily":
        return when.strftime("%Y-%m-%d")
    if frequency == "monthly":
        return when.strftime("%Y-%m")
    y, w, _ = when.isocalendar()
    return f"{y}-W{w:02d}"


def report_period(frequency: str, now: _dt) -> tuple[_dt, _dt]:
    """The last whole day, week or month before now: what a report of this schedule is about."""
    end = now.astimezone(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
    if frequency == "daily":
        return end - timedelta(days=1), end
    if frequency == "monthly":
        end = end.replace(day=1)
        return (end - timedelta(days=1)).replace(day=1), end
    end -= timedelta(days=end.weekday())
    return end - timedelta(days=7), end


def due_report_schedules(data_dir: Path | str, now: _dt | None = None) -> list[dict[str, Any]]:
    now = now or _dt.now(timezone.utc)
    out = []
    with _STATE_LOCK:
        st = _load_state(data_dir)
        for sc in st.get("report_schedules") or []:
            if not sc.get("enabled", True) or now.hour < int(sc.get("run_hour") or 0):
                continue
            if report_period_key(sc.get("frequency") or "weekly", now) == sc.get("last_period"):
                continue
            last_try = float(sc.get("last_attempt_ts") or 0)
            if last_try and now.timestamp() - last_try < 3600:
                continue  # failed recently: retry once an hour
            out.append(dict(sc))
    return out


def get_report_schedule(data_dir: Path | str, sched_id: str) -> dict[str, Any] | None:
    with _STATE_LOCK:
        st = _load_state(data_dir)
        sc = next((x for x in (st.get("report_schedules") or []) if x.get("id") == sched_id), None)
        return dict(sc) if sc else None


def mark_report_schedule_run(data_dir: Path | str, sched_id: str, ok: bool, error: str = "", manual: bool = False, now: _dt | None = None) -> None:
    now = now or _dt.now(timezone.utc)
    with _STATE_LOCK:
        st = _load_state(data_dir)
        for sc in st.get("report_schedules") or []:
            if sc.get("id") != sched_id:
                continue
            sc["last_run"] = now.isoformat(timespec="seconds")
            sc["last_status"] = "sent" if ok else "failed"
            sc["last_error"] = str(error or "")[:300]
            if ok:
                sc.pop("last_attempt_ts", None)
                if not manual:
                    sc["last_period"] = report_period_key(sc.get("frequency") or "weekly", now)
            elif not manual:
                sc["last_attempt_ts"] = now.timestamp()
            st.setdefault("report_history", []).append({
                "id": f"rh_{secrets.token_hex(4)}", "schedule_id": sched_id, "title": sc.get("name"), "report_type": ",".join(sc.get("report_types") or []),
                "customer_id": sc.get("customer_id") or "", "generated_at": now.isoformat(timespec="seconds"),
                "summary": {"status": sc["last_status"], "error": sc["last_error"], "manual": manual},
            })
            st["report_history"] = st["report_history"][-50:]
            break
        _save_state(data_dir, st)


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
    period: tuple[_dt, _dt] | None = None,
    lang: str = "en",
) -> dict[str, Any]:
    """allowed_customers: None = every customer; otherwise the customer IDs this user's role may see. period and lang: of the ticket
    report, without a period the last 30 days. The other reports are in English."""
    if report_type not in _REPORT_TYPES:
        return {"ok": False, "error": f"Unknown report_type '{report_type}'"}
    if report_type == "ticket_desk":
        from z9_ticket_report import ticket_report
        now = _dt.now(timezone.utc)
        got = ticket_report(data_dir, customer_id, allowed_customers, period or (now - timedelta(days=30), now), lang)
        return _finished(data_dir, report_type, customer_id, brand_name, got["title"], got["summary"], got["rows"], got["labels"], lang, got["ways"], got["nothing"])
    agents = [a for a in (rmm_agents or []) if not a.get("revoked") and _in_scope(a, customer_id, allowed_customers)]
    scoped = bool(customer_id and customer_id != "all") or allowed_customers is not None
    agent_ids = {a.get("agent_id") for a in agents}
    now_dt = _dt.now(timezone.utc)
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

    return _finished(data_dir, report_type, customer_id, brand_name, title, summary, rows)


def _table(rows: list[dict[str, Any]], label: Callable[[str], str], nothing: str) -> str:
    th = "".join(f"<th>{_html.escape(label(k))}</th>" for k in (rows[0] if rows else ["info"]))
    trs = "".join("<tr>" + "".join(f"<td>{_html.escape(str(v))}</td>" for v in r.values()) + "</tr>" for r in rows)
    return f"<table><thead><tr>{th}</tr></thead><tbody>{trs or f'<tr><td>{_html.escape(nothing)}</td></tr>'}</tbody></table>"


def _finished(data_dir: Path | str, report_type: str, customer_id: str, brand_name: str, title: str, summary: dict[str, Any], rows: list[dict[str, Any]],
              labels: dict[str, str] | None = None, lang: str = "en", ways: list[dict[str, Any]] | None = None, nothing: str = "No records matched the selected filter.") -> dict[str, Any]:
    """The page to print and the CSV file of a report, and its entry in the history. labels: the names of the numbers and columns in lang."""
    names = labels or {}

    def label(key: str) -> str:
        return names.get(key) or str(key).replace("_", " ").title()

    csv_buf = io.StringIO()
    if rows:
        csv.writer(csv_buf).writerow([names.get(k, k) for k in rows[0]])
        csv.DictWriter(csv_buf, fieldnames=list(rows[0])).writerows({k: csv_cell(v) for k, v in r.items()} for r in rows)
    csv_text = csv_buf.getvalue()
    now_iso = _now_iso_utc()
    cards = "".join(f"<div class='kpi'><div class='kv'>{_html.escape(str(v))}</div><div class='kl'>{_html.escape(label(k))}</div></div>" for k, v in summary.items())
    made = ui_text(lang, "generatedWord", "Generated")
    html_doc = f"""<!doctype html><html {html_lang(lang)}><head><meta charset="utf-8"><title>{_html.escape(title)}</title>
<style>body{{font-family:system-ui,sans-serif;background:#0b1220;color:#e2e8f0;padding:24px}}
.kpis{{display:flex;flex-wrap:wrap;gap:12px;margin:16px 0}}.kpi{{background:#111c32;border:1px solid #1e293b;border-radius:8px;padding:12px 18px;min-width:130px}}
.kv{{font-size:22px;font-weight:700;color:#38bdf8}}.kl{{font-size:12px;color:#94a3b8}}
table{{width:100%;border-collapse:collapse;background:#111c32;border-radius:8px;overflow:hidden}}
th,td{{padding:9px 12px;border-bottom:1px solid #1e293b;text-align:start;font-size:13px}}th{{background:#0f172a;color:#94a3b8}}
@media print{{body{{background:#fff;color:#000}}.kpi,table,th{{background:#fff;color:#000;border-color:#ccc}}}}</style></head>
<body><h1>{_html.escape(title)}</h1><div style="color:#94a3b8;font-size:13px">{_html.escape(brand_name)} · {_html.escape(made)} {now_iso[:16].replace('T', ' ')} UTC</div>
<div class="kpis">{cards}</div>{_table(ways, label, nothing) + "<br>" if ways else ""}{_table(rows, label, nothing)}</body></html>"""

    rec = {"id": f"rh_{secrets.token_hex(4)}", "report_type": report_type, "title": title, "customer_id": customer_id, "generated_at": now_iso, "summary": summary}
    with _STATE_LOCK:
        st = _load_state(data_dir)
        st.setdefault("report_history", []).append(rec)
        st["report_history"] = st["report_history"][-50:]
        _save_state(data_dir, st)

    return {"ok": True, "report": rec, "summary": summary, "labels": names, "rows": rows, "csv": csv_text, "html": html_doc}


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
    days = {"7": 7, "90": 90}.get(str(body.get("days") or ""), 30)  # of the ticket report
    res, status = req.http._build_scoped_report(rtype, cid, days, str(body.get("lang") or ""))
    if not res.get("ok"):
        req.send(status, res)
        return
    if fmt == "csv":
        req.send_bytes(200, "text/csv; charset=utf-8", res["csv"].encode("utf-8"))
    elif fmt == "html":
        req.send_bytes(200, "text/html; charset=utf-8", res["html"].encode("utf-8"))
    else:
        req.send(200, res)


# HTTP routes (modules/core/z9_router.py)
ROUTES = [
    ("GET", "/api/v57/reports/schedules", route_v57_report_schedules_list, None),
    ("POST", "/api/v57/reports/schedules/save", route_v57_report_schedules_save, None),
    ("POST", "/api/v57/reports/schedules/run", route_v57_report_schedules_run, None),
    ("POST", "/api/v57/reports/schedules/delete", route_v57_report_schedules_delete, None),
    ("POST", "/api/v57/reports/generate", route_v57_reports_generate, None),
]
