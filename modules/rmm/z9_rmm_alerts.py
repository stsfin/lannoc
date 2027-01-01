"""Alerts of the endpoints: messages from scripts, tickets in the helpdesk, and requests for help from the tray icon."""
from __future__ import annotations

import re
import secrets
import time
from pathlib import Path
from typing import Any

from z9_old_text_keys import new_key
from z9_rmm_store import _age_sec, _alert_i18n, _append_audit, _load_state, _load_state_ro, _now_iso, _save_state, _STATE_LOCK


def _in_maintenance(data_dir: Path, ag: dict[str, Any]) -> bool:
    from z9_rmm_asset_groups import asset_group_ids_of
    import z9_maintenance as _mw
    if not _mw.get_active_windows(data_dir):
        return False
    groups = asset_group_ids_of(_load_state_ro(data_dir), str(ag.get("agent_id") or ""))
    return _mw.is_endpoint_in_maintenance(data_dir, {**ag, "group_ids": groups}) is not None


def _release_held_tickets(data_dir: Path, ag: dict[str, Any]) -> None:
    """Opens the tickets a maintenance window held back, for the alerts that are still there once it is over."""
    held = [a for a in ag.get("alerts") or [] if isinstance(a, dict) and a.get("ticket_held")]
    if not held or _in_maintenance(data_dir, ag):
        return
    for a in held:
        a.pop("ticket_held", None)
        _psa_alert_ticket(data_dir, ag, str(a.get("title") or ""), str(a.get("severity") or "warn"), a)


def _psa_alert_ticket(data_dir: Path, ag: dict[str, Any], title: str, severity: str, alert: dict[str, Any] | None = None, description: str = "") -> None:
    """Endpoint alerts open or group into a PSA ticket (27.6); a PSA failure never blocks the alert itself.
    A maintenance window that mutes alerts holds the ticket back (see _release_held_tickets), but not for critical alerts."""
    try:
        if isinstance(alert, dict) and severity != "critical" and _in_maintenance(data_dir, ag):
            alert["ticket_held"] = True
            return
        import z9_alert_tickets as _psa
        i18n = {k: alert[k] for k in ("title_key", "title_params") if isinstance(alert, dict) and k in alert}
        _psa.endpoint_alert_ticket(data_dir, str(ag.get("agent_id") or ""), title, severity, str(ag.get("customer_id") or ""), i18n, description)
    except Exception:
        pass


ALERTS_KEPT = 40


def put_alert(ag: dict[str, Any], alert: dict[str, Any]) -> None:
    """A new alert goes first; when the list is full, the oldest ones go."""
    ag["alerts"] = [alert, *(ag.get("alerts") or [])][:ALERTS_KEPT]


def drop_alerts(data_dir: Path, ag: dict[str, Any], title_key: str, keep: set[str] | None = None) -> None:
    """Removes the endpoint's alerts of one kind, whose cause is gone, and closes their tickets. keep: titles that stay."""
    gone = [a for a in ag.get("alerts") or [] if isinstance(a, dict) and new_key(a.get("title_key")) == title_key and a.get("title") not in (keep or ())]
    if gone:
        ag["alerts"] = [a for a in ag["alerts"] if a not in gone]
        for a in gone:
            _psa_close_alert_tickets(data_dir, str(ag.get("agent_id") or ""), str(a.get("title") or ""))


def _psa_close_alert_tickets(data_dir: Path, agent_id: str, title: str = "") -> None:
    try:
        import z9_alert_tickets as _psa
        _psa.close_endpoint_alert_tickets(data_dir, agent_id, title)
    except Exception:
        pass


def handle_script_callback(data_dir: Path, agent_id: str, body: dict[str, Any]) -> dict[str, Any]:
    """Process an authenticated outbound RMM Scripting SDK callback from a running agent script."""
    from z9_rmm_inventory import _clean_software_list
    from z9_rmm_updates import _normalize_available_updates
    action = str(body.get("action") or "").strip().lower()
    if action not in ("alert", "clear_alert", "log", "set_field", "create_ticket", "upload_artifact", "report_updates", "report_inventory", "report_processes", "report_fim", "report_canary", "report_cis"):
        return {"ok": False, "error": f"Unsupported callback action '{action}'"}
    news = True
    key_saved = False
    if action == "report_inventory":
        from z9_rmm_filevault import take_mac_report
        body, key_saved = take_mac_report(data_dir, agent_id, body)
    with _STATE_LOCK:
        st = _load_state(data_dir)
        ag = st.get("agents", {}).get(agent_id)
        if not ag or ag.get("revoked"):
            return {"ok": False, "error_key": "commonErrAgentNotFound", "error": "Unknown or revoked agent"}

        if action == "alert":
            title = str(body.get("title") or "Script Alert").strip()[:140]
            alerts = ag.setdefault("alerts", [])
            rec = {
                "id": "alrt_" + secrets.token_hex(5),
                "title": title,
                "message": str(body.get("message") or "").strip()[:500],
                "severity": str(body.get("severity") or "warn").strip().lower()[:16],
                "created_at": _now_iso(),
            }
            alerts[:] = [a for a in alerts if a.get("title") != title]
            alerts.insert(0, rec)
            del alerts[30:]
            _psa_alert_ticket(data_dir, ag, title, rec["severity"], rec)
        elif action == "clear_alert":
            title = str(body.get("title") or "").strip()
            aid_clr = str(body.get("alert_id") or "").strip()
            if aid_clr and not title:
                title = next((str(a.get("title") or "") for a in (ag.get("alerts") or []) if a.get("id") == aid_clr), "")
            if title or not aid_clr:
                _psa_close_alert_tickets(data_dir, agent_id, title)
            ag["alerts"] = [
                a for a in (ag.get("alerts") or [])
                if (title and a.get("title") != title) or (aid_clr and a.get("id") != aid_clr)
            ] if (title or aid_clr) else []
        elif action == "log":
            logs = ag.setdefault("activity_log", [])
            logs.insert(0, {"ts": _now_iso(), "message": str(body.get("message") or "").strip()[:500]})
            del logs[50:]
        elif action == "set_field":
            fname = str(body.get("name") or "").strip()[:64]
            if not fname:
                return {"ok": False, "error": "Field name is required"}
            fields = ag.setdefault("custom_fields", {})
            val = str(body.get("value") if body.get("value") is not None else "").strip()[:400]
            if val:
                fields[fname] = val
            else:
                fields.pop(fname, None)
        elif action == "upload_artifact":
            aname = str(body.get("name") or "artifact.txt").strip()[:100]
            arts = ag.setdefault("artifacts", [])
            rec = {
                "id": "art_" + secrets.token_hex(5),
                "name": aname,
                "content": str(body.get("content") or "")[:65536],
                "created_at": _now_iso(),
            }
            arts.insert(0, rec)
            del arts[20:]
        elif action == "create_ticket":
            logs = ag.setdefault("activity_log", [])
            subj = str(body.get("subject") or "RMM Script Incident").strip()[:160]
            logs.insert(0, {"ts": _now_iso(), "message": f"[Ticket:{body.get('priority','normal')}] {subj}"})
            del logs[50:]
            # rmm_create_ticket used to only write this log line; it now opens (or groups into) a PSA ticket.
            _psa_alert_ticket(data_dir, ag, subj, str(body.get("priority") or "normal"), description=str(body.get("description") or "").strip()[:2000])
        elif action == "report_updates":
            avail = _normalize_available_updates(body.get("updates") or [])
            blocked = set(ag.get("blocked_updates") or [])
            tel = ag.setdefault("telemetry", {})
            tel["available_updates"] = avail
            tel["updates_scanned_at"] = _now_iso()
            tel["pending_updates"] = sum(1 for u in avail if u.get("id") not in blocked)
            tel["security_updates"] = sum(1 for u in avail if u.get("id") not in blocked and u.get("severity") in ("security", "critical"))
        elif action == "report_inventory":
            inv = ag.setdefault("inventory", {})
            if isinstance(body.get("software"), list):
                inv["software"] = _clean_software_list(body["software"])
                inv["software_scanned_at"] = _now_iso()
            if isinstance(body.get("os_build"), str) and body["os_build"].strip():
                inv["os_build"] = re.sub(r"[\x00-\x1f]", "", body["os_build"]).strip()[:160]
            if isinstance(body.get("encryption"), dict):
                enc = body["encryption"]
                inv["encryption"] = {
                    "status": str(enc.get("status") or "unknown")[:48],
                    "method": str(enc.get("method") or "")[:64],
                    "has_recovery_key": key_saved or bool(enc.get("recovery_key")),
                }
                if enc.get("recovery_key"):
                    from z9_secret_box import encrypt_text
                    ag["escrow_recovery_key"] = encrypt_text(
                        data_dir, str(enc["recovery_key"])[:256], purpose="bitlocker-recovery-v1"
                    )
            if isinstance(body.get("hardware_health"), dict):
                hw = body["hardware_health"]
                disks_h = (hw.get("disks") or [])[:16]
                inv["hardware_health"] = {
                    "disks": disks_h,
                    "battery_pct": hw.get("battery_pct"),
                    "battery_health": str(hw.get("battery_health") or "")[:48],
                }
                # Phase 23.3: Immediate S.M.A.R.T. health degradation alert
                bad_disks = [
                    d for d in disks_h
                    if isinstance(d, dict) and re.search(r"unhealthy|warning|degraded|fail|pred|bad|error", str(d.get("health") or ""), re.I)
                ]
                def _smart_title(d: dict[str, Any]) -> str:
                    return f"S.M.A.R.T. Disk Warning: {str(d.get('model') or 'Disk')[:60]}"
                for bd in bad_disks[:4]:
                    title = _smart_title(bd)
                    if any(a.get("title") == title for a in ag.get("alerts") or []):
                        continue
                    put_alert(ag, {
                        "id": "smart_" + secrets.token_hex(4),
                        "title": title,
                        "message": f"Disk health reported as '{bd.get('health')}' ({bd.get('media') or 'storage'}).",
                        **_alert_i18n("rmmAlertSmartTitle", {"model": str(bd.get("model") or "—")[:60]},
                                      "rmmAlertSmartMsg", {"health": str(bd.get("health") or "")[:60]}),
                        "severity": "err",
                        "ts": _now_iso(),
                    })
                    _psa_alert_ticket(data_dir, ag, title, "err", ag["alerts"][0])
                if disks_h:  # a disk that was replaced or is fine again; "Unknown" says neither
                    doubtful = {_smart_title(d) for d in disks_h if isinstance(d, dict) and not re.fullmatch(r"(?i)healthy|ok|passed|good", str(d.get("health") or ""))}
                    drop_alerts(data_dir, ag, "rmmAlertSmartTitle", keep=doubtful)
            if isinstance(body.get("local_admins"), list):
                import z9_local_admins as _flt
                _flt.take_local_admins(data_dir, ag, body["local_admins"])
            inv["collected_at"] = _now_iso()
        elif action == "report_processes":
            ag["live_processes"] = [
                {
                    "pid": int(p.get("pid") or 0),
                    "name": str(p.get("name") or "")[:80],
                    "cpu": p.get("cpu"),
                    "mem_mb": p.get("mem_mb"),
                }
                for p in (body.get("processes") or [])[:60] if isinstance(p, dict)
            ]
            for p_rec, p_src in zip(ag["live_processes"], [x for x in (body.get("processes") or [])[:60] if isinstance(x, dict)]):
                if p_src.get("user") is not None:
                    p_rec["user"] = str(p_src.get("user") or "")[:40]
                if isinstance(p_src.get("mem_pct"), (int, float)):
                    p_rec["mem_pct"] = p_src.get("mem_pct")
            summ = body.get("summary") if isinstance(body.get("summary"), dict) else {}
            keep = ("load", "uptime_sec", "tasks", "cpu_pct", "mem_total_mb", "mem_used_mb", "swap_total_mb", "swap_used_mb", "cores")
            ag["live_process_summary"] = {k: summ.get(k) for k in keep if k in summ}
            ag["processes_at"] = _now_iso()
            news = False
        elif action == "report_fim":
            import z9_rmm_file_integrity as _fim
            news = _fim.take_report(data_dir, ag, body)
        elif action == "report_cis":
            import z9_cis_benchmark as _cis
            _cis.take_report(ag, body)
        elif action == "report_canary":
            import z9_security_ops as _sec
            res_c = _sec.evaluate_canary_report(data_dir, agent_id, str(ag.get("hostname") or agent_id), body)
            news = bool(res_c.get("new_trip"))
            if news:
                alerts = ag.setdefault("alerts", [])
                alerts.insert(0, {
                    "id": "alrt_" + secrets.token_hex(5),
                    "title": "Ransomware canary tripped",
                    "message": f"The canary file was {res_c['event']['file_path']}. Check this endpoint now and isolate it if needed."[:500],
                    **_alert_i18n("rmmAlertCanaryTitle", {},
                                  "rmmAlertCanaryMissing" if res_c.get("kind") == "missing" else "rmmAlertCanaryModified",
                                  {"path": str(res_c.get("path") or "")}),
                    "severity": "critical",
                    "created_at": _now_iso(),
                })
                del alerts[30:]
                _psa_alert_ticket(data_dir, ag, "Ransomware canary tripped", "critical", alerts[0])

        _save_state(data_dir, st)
        if not news:  # reports that repeat by themselves and found nothing new
            return {"ok": True, "action": action}
        _append_audit(data_dir, {
            "action": f"script_cb_{action}",
            "agent_id": agent_id,
            "hostname": ag.get("hostname", ""),
            "detail": str(body.get("title") or body.get("name") or body.get("subject") or body.get("message") or "")[:160],
        })
        return {"ok": True, "action": action, **({"key_saved": True} if key_saved else {})}


def accept_admin_baseline(data_dir: Path, agent_id: str, actor: str = "admin", seen: list[Any] | None = None) -> dict[str, Any]:
    """The administrators the last scan found are right: no longer reported as new."""
    import z9_local_admins as _flt
    with _STATE_LOCK:
        st = _load_state(data_dir)
        ag = (st.get("agents") or {}).get(agent_id) or {}
        res = _flt.accept_admin_baseline(data_dir, ag, seen)
        if res.get("ok") and not res["drift"]:
            drop_alerts(data_dir, ag, "rmmAlertAdminTitle")
            _save_state(data_dir, st)
    if res.get("ok"):
        _append_audit(data_dir, {"action": "rmm_admin_baseline_accepted", "agent_id": agent_id, "admins": res["baseline"][:50], "actor": actor})
    return res


def clear_agent_alert(data_dir: Path, agent_id: str, alert_id: str = "", actor: str = "admin") -> dict[str, Any]:
    res = handle_script_callback(data_dir, agent_id, {"action": "clear_alert", "alert_id": alert_id})
    if res.get("ok"):
        _append_audit(data_dir, {"action": "agent_alert_cleared", "agent_id": agent_id, "alert_id": alert_id or "all", "actor": actor})
    return res


SUPPORT_WINDOW_SEC = 600
SUPPORT_MAX_PER_AGENT = 5
SUPPORT_MAX_ALL = 40


def handle_support_request(data_dir: Path, body: dict[str, Any]) -> dict[str, Any]:
    """Receive an end-user 'Request Remote Support' submission from the Windows/macOS tray icon."""
    aid = str(body.get("agent_id") or "").strip()
    hostname = str(body.get("hostname") or "").strip()[:120]
    user = str(body.get("user") or "").strip()[:80]
    message = str(body.get("message") or "User requested remote support").strip()[:500]
    if not aid and not hostname:
        return {"ok": False, "error": "agent_id or hostname is required"}
    now_iso = _now_iso()
    matched_id = ""
    with _STATE_LOCK:
        st = _load_state(data_dir)
        agents = st.get("agents") or {}
        ag = agents.get(aid) if aid else None
        if not ag and hostname:
            # A computer enrolled again is in the list twice: the one that checked in last.
            same = [a for a in agents.values() if isinstance(a, dict) and not a.get("revoked") and str(a.get("hostname") or "").lower() == hostname.lower()]
            ag = max(same, key=lambda a: float(a.get("last_seen_ts") or 0), default=None)
        if not ag or ag.get("revoked"):
            return {"ok": False, "error": "Unknown endpoint"}
        matched_id = str(ag.get("agent_id") or "")
        # Anybody who can reach the server may send these, and each makes an alert and perhaps a helpdesk ticket.
        now = time.time()
        recent = [r for r in st.get("support_requests") or [] if _age_sec(r.get("ts"), now) < SUPPORT_WINDOW_SEC]
        if len(recent) >= SUPPORT_MAX_ALL or sum(r.get("agent_id") == matched_id for r in recent) >= SUPPORT_MAX_PER_AGENT:
            return {"ok": False, "too_many": True, "error_key": "authTooManyAttempts", "error_params": {"s": SUPPORT_WINDOW_SEC},
                    "error": "Too many support requests. Try again later."}
        req_id = "sup_" + secrets.token_hex(4)
        put_alert(ag, {
            "id": req_id,
            "title": f"Support Request from {user or hostname or matched_id}"[:140],
            "message": message,
            # The message is the end user's own text, so only the title is translated.
            **_alert_i18n("rmmAlertSupportTitle", {"who": str(user or hostname or matched_id)[:120]}),
            "severity": "warn",
            "ts": now_iso,
        })
        reqs = st.setdefault("support_requests", [])
        reqs.append({
            "id": req_id,
            "agent_id": matched_id,
            "hostname": str(ag.get("hostname") or hostname),
            "user": user,
            "message": message,
            "ts": now_iso,
        })
        st["support_requests"] = reqs[-100:]
        _save_state(data_dir, st)
        asked = {k: ag.get(k) for k in ("agent_id", "hostname", "customer_id", "customer_name")} | {"site": ag.get("site") or ""}
    try:
        from z9_tickets import take_support_request
        take_support_request(data_dir, asked, user, message)
    except Exception as exc:  # the alert is there already
        print(f"[rmm] A support request could not be made a ticket: {type(exc).__name__}", flush=True)
    _append_audit(data_dir, {"action": "rmm_support_request", "agent_id": matched_id, "user": user, "message": message[:160]})
    return {"ok": True, "request_id": req_id}
