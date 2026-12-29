"""The check-in of an endpoint: stores what the agent reports, and answers with its commands, updates and settings.

Every command, update and uninstall order leaves here signed for that one endpoint and is valid for a minute."""
from __future__ import annotations

import datetime
import math
import re
import secrets
import threading
import time
from pathlib import Path
from typing import Any

import z9_rmm_event_log as _event_log
import z9_rmm_probe_mode as _network_scan
import z9_update_cache as _update_cache
from z9_external_lookups import lookup_allowed_in
from z9_rmm_agent_updates import _sanitize_tray_theme
from z9_rmm_alerts import _release_held_tickets
from z9_rmm_command_queue import end_overdue_commands
from z9_rmm_endpoint_settings import _apply_disk_config
from z9_rmm_installers import PY_AGENT_URL_PATH, python_agent_info
from z9_rmm_intel import record_disk_trend_and_forecast
from z9_rmm_inventory import builtin_report_script, REPORT_KINDS
from z9_rmm_live_events import emit_rmm_event
from z9_rmm_log_alerts import _evaluate_log_alerts_in_lock
from z9_rmm_rolling_runs import tick_rolling_runs
from z9_rmm_signing import _attach_ed25519_sig, _server_ed25519_pubkey, MAX_COMMAND_TTL_SEC, sign_command_payload
from z9_rmm_store import _age_sec, _append_audit, _load_state, _now_iso, _save_state, _STATE_LOCK, os_kind
from z9_rmm_updates import _normalize_available_updates
from z9_rmm_warranty_digest import _look_up_warranty


# Automatic scans on endpoints with remote exec on (queued at check-in when due).
AUTO_UPDATE_SCAN_SEC = 4 * 3600      # available OS / app updates
AUTO_INVENTORY_SCAN_SEC = 8 * 3600   # installed software, disk health, encryption, OS build

_SERVICE_ACCOUNT_EXACT = {
    "defaultaccount", "wdagutilityaccount", "wsiaccount", "system", "local service",
    "network service", "anonymous logon", "iusr", "iwam", "aspnet",
    "sqldebugger", "sshd", "inteltelemetryagent", "defaultapppool",
    "iis_iusrs", "nobody", "daemon",
}
_SERVICE_ACCOUNT_PREFIXES = (
    "dwm-", "umfd-", "iusr_", "iwam_", "nt authority\\", "nt service\\",
    "font driver host\\", "window manager\\", "healthmailbox", "sm_",
    "mssql", "sql", "sshd_", "__vmware", "inteltelemetry",
)


def _is_service_account(name: str) -> bool:
    n = str(name or "").strip()
    if not n or n.endswith("$"):
        return True
    low = n.lower()
    return low in _SERVICE_ACCOUNT_EXACT or low.startswith(_SERVICE_ACCOUNT_PREFIXES)


def _clean_user_accounts(raw_accounts: Any, raw_logged_in: Any) -> tuple[list[str], list[dict[str, Any]]]:
    """Strip Windows/Linux service & machine accounts, deduplicate, and preserve disabled flags."""
    accounts: list[dict[str, Any]] = []
    seen: set[str] = set()
    if isinstance(raw_accounts, list):
        for item in raw_accounts[:32]:
            if isinstance(item, dict):
                name = str(item.get("name") or item.get("user") or "").strip()[:80]
                if not name or _is_service_account(name) or name.lower() in seen:
                    continue
                seen.add(name.lower())
                accounts.append({
                    "name": name,
                    "disabled": bool(item.get("disabled")),
                    "signed_in": bool(item.get("signed_in")),
                })
    if isinstance(raw_logged_in, list):
        for u in raw_logged_in[:32]:
            if isinstance(u, dict):
                name = str(u.get("name") or u.get("user") or "").strip()[:80]
                dis = bool(u.get("disabled"))
            else:
                name = str(u or "").strip()[:80]
                dis = False
            if not name or _is_service_account(name) or name.lower() in seen:
                continue
            seen.add(name.lower())
            accounts.append({"name": name, "disabled": dis, "signed_in": True})
    accounts = accounts[:24]
    return [a["name"] for a in accounts[:16]], accounts


# Lists of a check-in: anything else in their place is ignored.
_TELEMETRY_LISTS = ("critical_events", "disks", "services", "containers", "event_logs", "arp_neighbors", "reboot_reasons",
                    "logged_in_users", "user_accounts")
MAX_TELEMETRY_ENTRY_CHARS = 4000


def _short_entry(entry: Any) -> Any:
    """One entry of a check-in's list, cut to MAX_TELEMETRY_ENTRY_CHARS: it is stored with every endpoint."""
    left = MAX_TELEMETRY_ENTRY_CHARS

    def cut(v: Any, depth: int) -> Any:
        nonlocal left
        left -= 8
        if left <= 0 or depth > 5:
            return None
        if isinstance(v, str):
            v = v[:left]
            left -= len(v)
            return v
        if isinstance(v, list):
            return [cut(x, depth + 1) for x in v[:100] if left > 0]
        if isinstance(v, dict):
            return {cut(k, depth + 1): cut(x, depth + 1) for k, x in list(v.items())[:100] if left > 0}
        return v if v is None or isinstance(v, (bool, float)) or (isinstance(v, int) and abs(v) < 2**63) else None

    return cut(entry, 0)


def ingest_agent_telemetry(data_dir: Path, agent_id: str, body: dict[str, Any], source_ip: str = "") -> dict[str, Any]:
    end_overdue_commands(data_dir, agent_id)  # first: what waited too long must not be sent now
    with _STATE_LOCK:
        st = _load_state(data_dir)
        ag = st.get("agents", {}).get(agent_id)
        if not ag or ag.get("revoked"):
            return {"ok": False, "error_key": "commonErrAgentNotFound", "error": "Unknown or revoked agent"}

        now = time.time()
        ag["last_seen_ts"] = now
        ag["last_seen"] = _now_iso()
        if source_ip:
            ag["source_ip"] = source_ip
        if "local_remote_exec" in body:
            ag["local_remote_exec"] = bool(body.get("local_remote_exec"))
        for k in ("hostname", "os", "os_version", "arch", "agent_version", "ip", "serial", "manufacturer", "model", "form_factor", "bios"):
            if body.get(k):
                ag[k] = str(body[k])[:160]

        if body.get("serial_number"):  # the Rust agent's name for it; the UI shows ag["serial"]
            ag["serial"] = str(body["serial_number"])[:160]
        # The macOS agent sends FileVault and battery status as "critical events": they are status notes,
        # not alerts (every Mac used to count as an endpoint with alerts).
        body = {**body, **{k: [_short_entry(x) for x in v[:500]] if isinstance(v := body.get(k), list) else [] for k in _TELEMETRY_LISTS if k in body}}
        _raw_ev = [str(x)[:300] for x in (body.get("critical_events") or [])[:40]]
        _notes = [e for e in _raw_ev if e.startswith(("FileVault:", "Battery:"))]
        _crit_ev = [e for e in _raw_ev if e not in _notes][:25]
        _fv = next((e for e in _notes if e.startswith("FileVault:")), "")

        def _num(v: Any) -> Any:
            try:
                n = float(v) if v is not None and v != "" else math.nan
                return round(n, 1) if math.isfinite(n) else None
            except (TypeError, ValueError, OverflowError):
                return None

        prev_tel = ag.get("telemetry") if isinstance(ag.get("telemetry"), dict) else {}
        raw_avail = body.get("available_updates")
        # Windows agents up to 5.10.3 always sent an empty list (they cannot list updates themselves), which
        # wiped the results of the "Scan Available Updates" script on the next heartbeat. An empty list only
        # counts when the agent says it scanned, or for agents that list updates themselves (Linux/macOS).
        is_win_rep = str(body.get("os") or ag.get("os") or "").lower().startswith("win")
        if isinstance(raw_avail, list) and not raw_avail and body.get("updates_scanned") is not True and (is_win_rep or "updates_scanned" in body):
            raw_avail = None
        # The agent sends the list of its last search with every check-in, and how old that is (from 5.34.1; without the age
        # the check-in counts). An older search than the one that is saved, such as a scan script's, must not replace it.
        scanned_at = str(prev_tel.get("updates_scanned_at") or "")
        if isinstance(raw_avail, list):
            scan_age = max(0.0, _num(body.get("updates_scan_age_sec")) or 0.0)
            if scan_age and scan_age > _age_sec(scanned_at, now) + 60 >= 60:
                raw_avail = None
            else:
                scanned_at = datetime.datetime.fromtimestamp(now - min(scan_age, now), datetime.timezone.utc).isoformat()
        if isinstance(raw_avail, list):
            avail_updates = _normalize_available_updates(raw_avail)
        else:
            avail_updates = prev_tel.get("available_updates") or []
        open_updates = [u for u in avail_updates if u.get("id") not in (ag.get("blocked_updates") or [])]

        serial_num = str(body.get("serial_number") or body.get("serial") or ag.get("serial_number") or "").strip()[:80]
        mfg_now = str(body.get("manufacturer") or ag.get("manufacturer") or "").strip()[:120]
        agent_w_end = str(body.get("warranty_end") or "").strip()[:10]
        agent_w_tier = str(body.get("warranty_tier") or "").strip()[:120]
        if agent_w_end and re.match(r"^20\d{2}-\d{2}-\d{2}$", agent_w_end):
            had = ag.get("warranty") if isinstance(ag.get("warranty"), dict) else {}
            same_machine = had.get("warranty_end") and str(had.get("serial") or "") == serial_num.upper()
            # At every check-in: nothing to write when it says the same, and what a person entered stays.
            if not (same_machine and (had.get("source") == "manual" or had["warranty_end"] == agent_w_end)):
                try:
                    from z9_hardware_warranty import save_hardware_warranty
                    w_saved = save_hardware_warranty(data_dir, {
                        "device_id": agent_id,
                        "hostname": str(ag.get("hostname") or ""),
                        "vendor": mfg_now or "Apple",
                        "model": str(ag.get("model") or ""),
                        "serial": serial_num,
                        "warranty_end": agent_w_end,
                        "support_tier": agent_w_tier or "AppleCare / Limited Warranty",
                        "source": "macos_local_applecare",
                        "portal_url": "https://checkcoverage.apple.com/",
                        "needs_api_key": False,
                    })
                    if isinstance(w_saved, dict) and w_saved.get("ok") and isinstance(w_saved.get("item"), dict):
                        ag["warranty"] = w_saved["item"]
                        ag["warranty_auto_checked"] = _now_iso()
                except Exception:
                    pass
        elif serial_num:
            prev_serial = str(ag.get("serial_number") or "")
            prev_mfg = str(ag.get("_warranty_vendor_checked") or "")
            ag["serial_number"] = serial_num
            prev_w = ag.get("warranty") if isinstance(ag.get("warranty"), dict) else {}
            should_check = (
                serial_num != prev_serial
                or (mfg_now and mfg_now != prev_mfg)
                or not ag.get("warranty_auto_checked")
                # With the key now entered; if the maker still refuses it, not again at every check-in.
                or (prev_w.get("needs_api_key") is True and _age_sec(ag.get("warranty_auto_checked"), now) > 3600)
            )
            if should_check and lookup_allowed_in(data_dir, "warranty"):
                try:
                    from z9_hardware_warranty import detect_warranty_vendor, get_warranty_api_config
                    w_vendor = detect_warranty_vendor(mfg_now, serial_num, allow_serial_guess=(not mfg_now))
                    if w_vendor:
                        # Avoid re-hitting remote API on every heartbeat when key is still missing
                        api_cfg = get_warranty_api_config(data_dir, redact=True)
                        has_key = (
                            (w_vendor == "dell" and (api_cfg.get("dell_has_api_key") or (api_cfg.get("dell_client_id") and api_cfg.get("dell_has_secret"))))
                            or (w_vendor == "hp" and api_cfg.get("hp_has_api_key") and api_cfg.get("hp_has_api_secret"))
                            or (w_vendor == "lenovo" and api_cfg.get("lenovo_has_api_key"))
                        )
                        if not (prev_w.get("needs_api_key") and not has_key and ag.get("warranty_auto_checked") and serial_num == prev_serial and mfg_now == prev_mfg):
                            ag["warranty_auto_checked"] = _now_iso()
                            ag["_warranty_vendor_checked"] = mfg_now
                            threading.Thread(target=_look_up_warranty, daemon=True, args=(
                                data_dir, agent_id, w_vendor, serial_num, str(ag.get("hostname") or ""), mfg_now)).start()
                    else:
                        ag["warranty_auto_checked"] = _now_iso()
                        ag["_warranty_vendor_checked"] = mfg_now
                except Exception:
                    pass

        cleaned_users, cleaned_accounts = _clean_user_accounts(
            body.get("user_accounts"), body.get("logged_in_users")
        )
        ag["telemetry"] = {
            "cpu_pct": _num(body.get("cpu_pct")),
            "mem_pct": _num(body.get("mem_pct")),
            "mem_used_mb": _num(body.get("mem_used_mb")),
            "mem_total_mb": _num(body.get("mem_total_mb")),
            "load_1m": _num(body.get("load_1m")),
            "uptime_sec": _num(body.get("uptime_sec")),
            "disks": _apply_disk_config(body.get("disks"), ag.get("disk_config"), is_win_rep),
            # Every mount the agent found, before the "Choose drives" filter (the drive picker marks these).
            "disks_found": [str(d.get("mount") or "")[:240] for d in (body.get("disks") or [])[:16] if isinstance(d, dict)],
            "services": (body.get("services") or [])[:64],
            # From the list when there is one, so that blocked updates stay out; else what the agent counted.
            "pending_updates": len(open_updates) if avail_updates else int(_num(body.get("pending_updates") if raw_avail is not None else None) or 0),
            "security_updates": sum(1 for u in open_updates if u.get("severity") in ("security", "critical")) if avail_updates else int(_num(body.get("security_updates") if raw_avail is not None else None) or 0),
            "available_updates": avail_updates,
            "updates_scanned_at": scanned_at,
            "containers": (body.get("containers") or [])[:32],
            "logged_in_users": cleaned_users,
            "user_accounts": cleaned_accounts,
            "critical_events": _crit_ev,
            "status_notes": _notes[:6],
            # The agent reads its event log every couple of minutes, and sends it only then.
            "event_logs_at": _now_iso() if "event_logs" in body else prev_tel.get("event_logs_at"),
            "arp_neighbors": (body.get("arp_neighbors") or [])[:128],
            "open_connections": [
                {"ip": str(c.get("ip") or "").strip()[:64], "port": int(c.get("port") or 0)}
                for c in (body.get("open_connections") or [])[:128]
                if isinstance(c, dict) and str(c.get("ip") or "").strip()
            ],  # an agent leaves an empty list out: keeping the old one would raise the same alert for ever
            "dns_queries": [
                str(d).strip().rstrip(".").lower()[:253]
                for d in (body.get("dns_queries") or [])[:128]
                if isinstance(d, str) and "." in d
            ],
            "file_hashes": [
                {"path": str(f.get("path") or "").strip()[:240], "sha256": str(f.get("sha256") or "").strip().lower()[:64]}
                for f in (body.get("file_hashes") or [])[:64]
                if isinstance(f, dict) and len(str(f.get("sha256") or "").strip()) == 64
            ],
            "antivirus_active": body.get("antivirus_active") if "antivirus_active" in body else prev_tel.get("antivirus_active"),
            "bitlocker_active": body.get("bitlocker_active") if "bitlocker_active" in body else (("is On" in _fv) if _fv else prev_tel.get("bitlocker_active")),
            "reboot_pending": (body.get("reboot_pending") if body.get("reboot_pending") in (True, False) else None) if "reboot_pending" in body else prev_tel.get("reboot_pending"),
            "reboot_reasons": [str(x)[:80] for x in (body.get("reboot_reasons") or [])[:6]] if "reboot_pending" in body else (prev_tel.get("reboot_reasons") or []),
            "safe_mode": (str(body.get("safe_mode") or "").strip().lower()[:16] if "safe_mode" in body else ("network" if ag.get("safe_mode_requested") else str(prev_tel.get("safe_mode") or ""))),
            "serial_number": serial_num,
            "update_cache": _update_cache.reported(body.get("update_cache")),
            "reported_at": _now_iso(),
        }
        try:
            import z9_rmm_services as _rmm_svc
            _rmm_svc.note_telemetry_services(data_dir, st, agent_id)
        except Exception:
            pass
        if "safe_mode" in body:
            ag["safe_mode_requested"] = bool(ag["telemetry"]["safe_mode"])
        try:
            record_disk_trend_and_forecast(ag, ag["telemetry"].get("disks") or [], now)
        except Exception:
            pass
        try:
            import z9_rmm_db as _rmm_db
            _rmm_db.record_heartbeat(
                data_dir,
                agent_id,
                cpu_pct=ag["telemetry"].get("cpu_pct"),
                mem_pct=ag["telemetry"].get("mem_pct"),
                disks=ag["telemetry"].get("disks") or [],
                pending_updates=int(ag["telemetry"].get("pending_updates") or 0),
                ts=now,
            )
        except Exception:
            pass
        _release_held_tickets(data_dir, ag)
        emit_rmm_event("telemetry", {"agent_id": agent_id, "hostname": ag.get("hostname", ""), "cpu_pct": ag["telemetry"].get("cpu_pct"), "mem_pct": ag["telemetry"].get("mem_pct")})
        if isinstance(body.get("features"), list):
            ag["features"] = [str(x)[:40] for x in body["features"][:32]]
        if isinstance(body.get("package_managers"), list):
            ag["package_managers"] = [str(x)[:32] for x in body["package_managers"][:16] if str(x).strip()]

        # Automatic scans: the update list every AUTO_UPDATE_SCAN_SEC, the software / disk / encryption
        # inventory every AUTO_INVENTORY_SCAN_SEC. With remote exec on they run as signed scripts; a
        # read-only agent that has the scans built in ("report-now") is asked to run its own copy.
        kind_now = os_kind(ag.get("os"))
        exec_on = bool(ag.get("capabilities", {}).get("remote_exec"))
        builtin = "report-now" in (ag.get("features") or [])
        for what, every, ts_key in (("inventory", AUTO_INVENTORY_SCAN_SEC, "last_auto_inventory_ts"),
                                    ("updates", AUTO_UPDATE_SCAN_SEC, "last_auto_update_scan_ts")):
            if now - float(ag.get(ts_key) or 0) < every:
                continue
            if exec_on:
                # A recovery key is first collected when an administrator asks (the scan button); then it is kept up to date.
                sh_a, scr_a, to_a, name_a = builtin_report_script(kind_now, what, escrow_recovery_key=bool(ag.get("escrow_recovery_key")))
                if any(c.get("agent_id") == agent_id and c.get("script_name") == name_a and c.get("status") in ("queued", "dispatched")
                       for c in st.get("commands", {}).values()):
                    continue
                cid_a = f"cmd_{secrets.token_hex(6)}"
                st.setdefault("commands", {})[cid_a] = {
                    "cmd_id": cid_a, "agent_id": agent_id, "hostname": ag.get("hostname") or agent_id,
                    "script_name": name_a, "shell": sh_a, "script": scr_a[:24000], "timeout_sec": to_a,
                    "status": "queued", "created_at": _now_iso(), "actor": "schedule",
                }
            elif builtin:
                ag["report_now"] = sorted(set(ag.get("report_now") or []) | {what})
            else:
                continue
            ag[ts_key] = now

        if exec_on and ag.get("fv_key_tries_left"):
            from z9_rmm_filevault import queue_key_pickup
            queue_key_pickup(st, ag, agent_id, now)

        # Collect queued commands for this agent and freshly sign them with a <= 60s anti-replay window!
        pending_signed: list[dict[str, Any]] = []
        if ag.get("capabilities", {}).get("remote_exec"):
            for cid, cmd in st.get("commands", {}).items():
                if cmd.get("agent_id") == agent_id and cmd.get("status") == "queued":
                    issued_at = int(now)
                    expires_at = issued_at + MAX_COMMAND_TTL_SEC
                    nonce = secrets.token_hex(16)
                    payload = {
                        "cmd_id": cid,
                        "agent_id": agent_id,
                        "shell": cmd["shell"],
                        "script": cmd["script"],
                        "timeout_sec": int(cmd.get("timeout_sec") or 60),
                        "issued_at": issued_at,
                        "expires_at": expires_at,
                        "nonce": nonce,
                    }
                    sig = sign_command_payload(ag["signing_key"], payload)
                    cmd["status"] = "dispatched"
                    cmd["dispatched_at"] = _now_iso()
                    cmd["nonce"] = nonce
                    pending_signed.append(_attach_ed25519_sig(data_dir, payload, {"payload": payload, "signature": sig, "alg": "HMAC-SHA256"}))

        # Signed Zero-Trust Uninstall envelope (triggered by Delete & Uninstall)
        signed_uninstall: dict[str, Any] | None = None
        if ag.get("pending_uninstall"):
            issued_at = int(now)
            un_payload = {
                "action": "uninstall",
                "agent_id": agent_id,
                "expires_at": issued_at + MAX_COMMAND_TTL_SEC,
                "issued_at": issued_at,
                "nonce": secrets.token_hex(16),
            }
            signed_uninstall = _attach_ed25519_sig(data_dir, un_payload, {
                "payload": un_payload,
                "signature": sign_command_payload(ag["signing_key"], un_payload),
                "alg": "HMAC-SHA256",
            })
            # The answer may get lost on the way. The endpoint stays, and gets the order again, until it no longer
            # checks in (see _drop_uninstalled); removed at once, the agent would be left running for good.
            if not ag.get("uninstall_delivered_at"):
                _append_audit(data_dir, {
                    "action": "agent_uninstall_delivered",
                    "agent_id": agent_id,
                    "hostname": ag.get("hostname", ""),
                })
            ag["uninstall_delivered_at"] = _now_iso()

        pol_eval: dict[str, Any] = {}
        try:
            import z9_policies as _pol
            pol_eval = _pol.note_policy_limits(data_dir, ag, now)
        except Exception as exc:  # a broken policy file must not keep the endpoint from checking in
            print(f"[RMM] policy folder of {agent_id} could not be read: {type(exc).__name__}: {exc}", flush=True)
        _save_state(data_dir, st)

        # Evaluate Phase 16.3 Custom Log & Event Alert Rules against freshly ingested telemetry
        if "event_logs" in body:
            _event_log.save(data_dir, agent_id, body["event_logs"])
        _evaluate_log_alerts_in_lock(data_dir, st, agent_id, ag)

        # Signed Zero-Trust Auto-Update envelope (if enabled OR force-update requested & agent is behind target_version)
        signed_update: dict[str, Any] | None = None
        upd_pol = st.get("auto_update") or {}
        tgt_ver = str(upd_pol.get("target_version") or "").strip().lstrip("v")
        cur_ver = str(ag.get("agent_version") or "").strip().lstrip("v")
        py_info = python_agent_info() if cur_ver.endswith("-py") else {}
        if cur_ver.endswith("-py"):
            # The Python edition updates from this server's copy: never hand it a native binary.
            tgt_ver = py_info.get("version", "")
        force_req = bool(ag.get("force_update_requested"))
        def _vt(v: str) -> tuple[int, ...]:
            parts = []
            for p in str(v or "0").split("-")[0].split("."):
                try:
                    parts.append(int(p))
                except Exception:
                    parts.append(0)
            return tuple(parts or [0])
        # A force update may reinstall the target version, but never downgrades a newer agent (a test
        # build, or an agent updated before this server learned about the new release).
        needs_upd = bool(tgt_ver) and (
            _vt(cur_ver) < _vt(tgt_ver) or (force_req and cur_ver != tgt_ver and _vt(cur_ver) <= _vt(tgt_ver))
        )
        if force_req and not needs_upd and _vt(cur_ver) >= _vt(tgt_ver or "0"):
            # Already up to date: clear the request so it cannot fire later when the version changes.
            ag["force_update_requested"] = False
            _save_state(data_dir, st)
        if (upd_pol.get("enabled") or force_req) and needs_upd:
            os_n = str(ag.get("os") or "").lower()
            arch_n = str(ag.get("arch") or "").lower()
            if arch_n in ("amd64", "x64"):
                arch_n = "x86_64"
            elif arch_n == "arm64":
                arch_n = "aarch64"
            elif arch_n in ("armv6l", "armv7l", "armv8l", "armhf"):
                arch_n = "arm"
            plat_key = f"{os_n}-{arch_n}"
            binfo = (upd_pol.get("binaries") or {}).get(plat_key) or {}
            if cur_ver.endswith("-py"):
                binfo = {"url": PY_AGENT_URL_PATH, "sha256": py_info.get("sha256", "")}
            dl_url = str(binfo.get("url") or "").strip()
            dl_sha = str(binfo.get("sha256") or "").strip().lower()
            # Loop guard: an agent that keeps reporting an old version after installing this exact binary
            # (e.g. one built without its version stamped) is not sent it again and again.
            recently_sent = (
                not force_req
                and ag.get("update_sent_sha256") == dl_sha
                and now - float(ag.get("update_sent_ts") or 0) < 6 * 3600
            )
            if dl_url and len(dl_sha) == 64 and not recently_sent:
                ag["update_sent_sha256"] = dl_sha
                ag["update_sent_ts"] = now
                _save_state(data_dir, st)
                issued_at = int(now)
                upd_payload = {
                    "agent_id": agent_id,
                    "download_url": dl_url,
                    "expires_at": issued_at + MAX_COMMAND_TTL_SEC,
                    "issued_at": issued_at,
                    "nonce": secrets.token_hex(16),
                    "sha256": dl_sha,
                    "version": tgt_ver,
                }
                signed_update = _attach_ed25519_sig(data_dir, upd_payload, {
                    "payload": upd_payload,
                    "signature": sign_command_payload(ag["signing_key"], upd_payload),
                    "alg": "HMAC-SHA256",
                })
                if force_req:
                    ag["force_update_requested"] = False
                    ag["force_update_dispatched_at"] = _now_iso()
                    _save_state(data_dir, st)

        report_now = [w for w in (ag.pop("report_now", None) or []) if w in REPORT_KINDS]
        if report_now:
            _save_state(data_dir, st)
        eff_pol = pol_eval.get("effective") or {}
        eff_tray = str(eff_pol.get("tray_brand_name") or "").strip()
        resp_out = {
            "ok": True,
            "agent_id": agent_id,
            "ed25519_pubkey": _server_ed25519_pubkey(data_dir),
            "capabilities": ag["capabilities"],
            "commands": pending_signed,
            "report_now": report_now,
            "update": signed_update,
            "uninstall": signed_uninstall,
            "windows_tray": {
                "show_tray_icon": bool(upd_pol.get("win_show_tray_icon", True)),
                "icon_path": str(upd_pol.get("win_tray_icon_path") or r"C:\Program Files\LAN-NOC-Agent\lannoc-agent.ico"),
                # The tray reads the name from its theme.
                "theme": {**_sanitize_tray_theme(upd_pol.get("win_tray_theme")), **({"brand_name": eff_tray[:64]} if eff_tray else {})},
                **({"brand_name": eff_tray} if eff_tray else {}),
            },
            "windows_policy": {
                "uninstall_pin_sha256": str(upd_pol.get("win_uninstall_pin_hash") or ""),
            },
            "policy": {
                "folder_id": pol_eval.get("folder_id") or "",
                "alert_thresholds": eff_pol.get("alert_thresholds") or {},
                "tray_brand_name": eff_tray,
            },
            "disk_config": ag.get("disk_config") or {"win_drives": [], "extra_mounts": [], "exclude_mounts": []},
            **_update_cache.for_check_in(st.get("agents") or {}, ag, now),
            **_network_scan.for_check_in(data_dir, st.get("agents") or {}, ag),
            "usb_log": ag.get("usb_log") is True,
        }
    try:
        tick_rolling_runs(data_dir)
    except Exception:
        pass
    return resp_out
