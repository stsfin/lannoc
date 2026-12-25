#!/usr/bin/env python3
"""Z9 Control Center — Cross-Platform Native Rust RMM Agent Control Plane.

Implements the Zero-Trust outbound-only RMM agent model:
- Short-lived, single-use enrollment tokens (TTL default 15 min)
- Unique per-agent Bearer token + per-agent HMAC-SHA256 command signing key
- Instant 1-click server-side agent revocation
- Default least-privilege mode: read_only_telemetry (zero remote execution unless opted in)
- Signed, anti-replay (<= 60s TTL + nonce) Bash/PowerShell remote command dispatch
- Reusable Bash & PowerShell remediation script library (8 built-in + custom scripts)
- Immutable JSONL audit log (rmm_audit.jsonl)
- Linux systemd 1-line installer & Windows GPO/Intune silent installer generators
"""
from __future__ import annotations

import math
import re
import secrets
import threading
import time
import urllib.request
from pathlib import Path
from typing import Any

import lannoc_rmm_event_log as _event_log
import lannoc_session_log as _slog
from lannoc_rmm_intel import _OS_EOL_RULES, evaluate_os_eol, record_disk_trend_and_forecast  # noqa: F401
from lannoc_rmm_scripts import BUILTIN_RMM_SCRIPTS
from lannoc_rmm_customers import delete_customer, known_rmm_sites, list_customers, rmm_scope_agent_ids, rmm_scope_refusal, save_customer  # noqa: F401 (other files take these names from here)
from lannoc_rmm_installers import _check_download_sh, _download_agent_ps, _download_agent_sh, _MACOS_PYTHON_SH, generate_linux_installer_sh, generate_linux_python_installer_sh, generate_macos_installer_sh, generate_windows_installer_ps1, PY_AGENT_URL_PATH, python_agent_info  # noqa: F401 (other files take these names from here)
from lannoc_rmm_onboarding import _build_onboarding_apps_script, delete_onboarding_rule, list_onboarding_rules, retry_pending_onboarding, run_onboarding_automations_for_agent, save_onboarding_rule  # noqa: F401 (other files take these names from here)
from lannoc_rmm_inventory import _app_uninstall_finished, _clean_software_list, _drop_uninstalling, _inventory_command, _sh_quote, _WIN_INVENTORY_PS, build_app_uninstall_script, builtin_report_script, builtin_script_files, collect_agent_inventory_and_health, REPORT_KINDS, request_agent_report, reveal_escrow_recovery_key, uninstall_agent_app  # noqa: F401 (other files take these names from here)
from lannoc_rmm_log_alerts import _evaluate_log_alerts_in_lock, _log_rule_targets, delete_log_alert_rule, evaluate_due_log_file_scans, list_log_alert_rules, run_custom_log_scan_all, run_custom_log_scan_on_agent, save_log_alert_rule  # noqa: F401 (other files take these names from here)
from lannoc_rmm_map_links import confirm_rmm_topology_links, get_rmm_topology_links  # noqa: F401 (other files take these names from here)
from lannoc_rmm_processes import _PROCS_MAC, collect_agent_processes, run_agent_service_or_kill  # noqa: F401 (other files take these names from here)
from lannoc_rmm_warranty_digest import _look_up_warranty, get_warranty_expiry_digest, sync_agent_warranty, tick_weekly_warranty_refresh  # noqa: F401 (other files take these names from here)
from lannoc_rmm_asset_groups import _target_gone, asset_group_ids_of, delete_asset_group, dispatch_to_target, list_asset_groups, resolve_group_agent_ids, save_asset_group, shell_fits_os  # noqa: F401 (other files take these names from here)
from lannoc_rmm_bulk_actions import run_bulk_rmm_action  # noqa: F401 (other files take these names from here)
from lannoc_rmm_rolling_runs import _dispatch_rolling_step, abort_rolling_run, list_rolling_runs, start_rolling_run, tick_rolling_runs  # noqa: F401 (other files take these names from here)
from lannoc_rmm_schedules import delete_rmm_schedule, evaluate_due_rmm_schedules, list_agent_upcoming_runs, list_rmm_schedules, run_rmm_schedule_now, save_rmm_schedule  # noqa: F401 (other files take these names from here)
from lannoc_rmm_agent_updates import _maybe_auto_refresh_release, _resolve_release_binaries, _sanitize_tray_theme, fetch_github_agent_release, get_update_policy, public_update_policy, request_force_agent_update, save_update_policy  # noqa: F401 (other files take these names from here)
from lannoc_rmm_patch_policy import _build_scheduled_patch_script, _normalize_patch_policy, dispatch_patch_policy_to_target  # noqa: F401 (other files take these names from here)
from lannoc_rmm_power import build_reboot_script, identify_rmm_host, queue_agent_reboot, queue_agent_safe_mode, relay_wol_via_agent  # noqa: F401 (other files take these names from here)
from lannoc_rmm_updates import _normalize_available_updates, _update_scan_command, install_agent_updates, scan_agent_updates, set_agent_blocked_update  # noqa: F401 (other files take these names from here)
from lannoc_rmm_live_sessions import _agent_outdated_error, _dispatch_refusal, _live_launch_failed, _sent_cmd_id, _take_back_launch, agent_too_old_for_interactive, MIN_INTERACTIVE_AGENT_VERSION  # noqa: F401 (other files take these names from here)
from lannoc_rmm_remote_desktop import _build_macos_rd_relay_script, _build_windows_rd_relay_script, _RD_LOCK, _RD_SESSIONS, rd_agent_sync, rd_get_chat, rd_operator_input, rd_operator_poll, rd_send_chat, set_agent_rd_consent, start_rd_session, stop_rd_session  # noqa: F401 (other files take these names from here)
from lannoc_rmm_remote_desktop_webrtc import get_rd_webrtc_config, rd_rtc_poll, rd_rtc_signal, set_rd_webrtc_config  # noqa: F401 (other files take these names from here)
from lannoc_rmm_web_terminal import _PTY_LOCK, _PTY_RELAY_PY, _PTY_SESSIONS, install_python_on_mac, pty_agent_sync, pty_operator_input, pty_operator_poll, start_pty_session, stop_pty_session  # noqa: F401 (other files take these names from here)
from lannoc_rmm_alerts import _psa_alert_ticket, _psa_close_alert_tickets, _release_held_tickets, accept_admin_baseline, clear_agent_alert, drop_alerts, handle_script_callback, handle_support_request  # noqa: F401 (other files take these names from here)
from lannoc_rmm_command_queue import _quiet, _take_back, _trim_command_history, agent_command, append_command_chunk, cancel_queued_command, clear_command_history, CMD_HISTORY_PER_AGENT, dispatch_signed_command, end_overdue_commands, get_command_statuses, list_agent_command_history, MAX_COMMAND_TIMEOUT_SEC, MAX_SCRIPT_CHARS, RESTART_WAIT_SEC, submit_command_result, UPDATE_INSTALL_TIMEOUT_SEC, wait_for_agent_work, wake_agent  # noqa: F401 (other files take these names from here)
from lannoc_rmm_script_library import _script_too_long, delete_custom_script, list_script_library, save_custom_script  # noqa: F401 (other files take these names from here)
from lannoc_rmm_script_sdk import _fill_custom_field_placeholders, _MAC_CFG_SH, build_script_preamble  # noqa: F401 (other files take these names from here)
from lannoc_rmm_enrollment import authenticate_rmm_agent, create_enrollment_token, enrollment_token_valid, list_mass_enrollment_tokens, revoke_mass_enrollment_token  # noqa: F401 (other files take these names from here)
from lannoc_rmm_roles import check_rmm_permission, delete_user_group, list_user_groups, resolve_rmm_group_for_user, rmm_group_customer_scope, RMM_NO_ROLE, rmm_permission_error, RMM_PERMISSION_ERRORS, RMM_PERMISSIONS, RMM_UNAUTHENTICATED, save_user_group, set_group_signin_groups  # noqa: F401 (other files take these names from here)
from lannoc_rmm_step_up import issue_step_up_token, verify_step_up_token  # noqa: F401 (other files take these names from here)
from lannoc_rmm_live_events import emit_rmm_event, wait_rmm_events  # noqa: F401 (other files take these names from here)
from lannoc_rmm_signing import _attach_ed25519_sig, _server_ed25519_pubkey, MAX_COMMAND_TTL_SEC, sign_command_payload  # noqa: F401 (other files take these names from here)
from lannoc_rmm_store import _age_sec, _alert_i18n, _append_audit, _base_state, _default_tray_theme, _default_update_policy, _load_state, _load_state_ro, _now_iso, _private_copy, _save_state, _sha256_hex, _STATE_CACHE, _STATE_LOCK, _state_path, _TRAY_PALETTES, is_agent_online, keep_spare_copy, ONLINE_GRACE_SEC, os_kind, read_rmm_audit  # noqa: F401 (other files take these names from here)

from lannoc_common import KeyedError, ps_literal

# Automatic scans on endpoints with remote exec on (queued at check-in when due).
AUTO_UPDATE_SCAN_SEC = 4 * 3600      # available OS / app updates
AUTO_INVENTORY_SCAN_SEC = 8 * 3600   # installed software, disk health, encryption, OS build


def register_rmm_agent(data_dir: Path, body: dict[str, Any], source_ip: str = "") -> dict[str, Any]:
    enroll_tok = str(body.get("enroll_token") or "").strip()
    if not enroll_tok:
        return {"ok": False, "error": "Missing enroll_token"}

    tok_hash = _sha256_hex(enroll_tok)
    with _STATE_LOCK:
        st = _load_state(data_dir)
        now = time.time()
        matched = None
        remaining = []
        for t in st.get("enroll_tokens", []):
            if t.get("token_hash") == tok_hash and float(t.get("expires_at", 0)) >= now and matched is None:
                matched = t
            elif float(t.get("expires_at", 0)) >= now:
                remaining.append(t)
        if matched is None:
            return {"ok": False, "error": "Invalid or expired enrollment token"}
        if matched.get("multi_use"):
            # Reusable mass-deployment token: stays valid until it expires, is revoked or hits max_uses.
            if matched.get("max_uses") and int(matched.get("uses") or 0) >= int(matched["max_uses"]):
                return {"ok": False, "error": "Enrollment token has reached its device limit"}
            matched["uses"] = int(matched.get("uses") or 0) + 1
            remaining.append(matched)

        # Single-use tokens are consumed here
        st["enroll_tokens"] = remaining
        agent_id = "agt_" + secrets.token_hex(8)
        agent_token = "lnrmm_agt_" + secrets.token_urlsafe(32)
        signing_key = secrets.token_hex(32)

        hostname = str(body.get("hostname") or matched.get("label") or f"host-{agent_id[-4:]}").strip()[:120]
        os_name = str(body.get("os") or "linux").strip().lower()[:32]
        arch = str(body.get("arch") or "x86_64").strip().lower()[:32]
        # Remote execution is only enabled if BOTH enrollment token AND agent explicitly opt in
        agent_exec_optin = bool(body.get("allow_remote_exec", False))
        remote_exec_enabled = bool(matched.get("allow_remote_exec")) and agent_exec_optin

        device_role = str(matched.get("device_role") or "workstation").strip().lower()
        if device_role not in ("workstation", "server"):
            device_role = "workstation"
        allow_unattended_rd = bool(matched.get("allow_unattended_rd", False)) if device_role == "server" else False

        agent_rec = {
            "agent_id": agent_id,
            "hostname": hostname,
            "customer_id": str(matched.get("customer_id") or "").strip()[:64],
            "customer_name": str(matched.get("customer_name") or "").strip()[:100],
            "site": str(body.get("site") or matched.get("site") or "").strip()[:64],
            "device_role": device_role,
            "os": os_name,
            "os_version": str(body.get("os_version") or "").strip()[:120],
            "arch": arch,
            "agent_version": str(body.get("agent_version") or "1.0.0-rust").strip()[:32],
            "ip": str(body.get("ip") or source_ip or "").strip()[:64],
            "serial": str(body.get("serial") or "").strip()[:120],
            "manufacturer": str(body.get("manufacturer") or "").strip()[:120],
            "model": str(body.get("model") or "").strip()[:120],
            "form_factor": str(body.get("form_factor") or "").strip()[:40],
            "token_hash": _sha256_hex(agent_token),
            "signing_key": signing_key,
            "revoked": False,
            "capabilities": {
                "read_only_telemetry": True,
                "remote_exec": remote_exec_enabled,
                "allow_unattended_rd": allow_unattended_rd,
            },
            "rd_require_consent": True,
            "disk_config": {
                "win_drives": [],
                "extra_mounts": [],
                "exclude_mounts": [],
            },
            "custom_fields": {},
            "alerts": [],
            "artifacts": [],
            "activity_log": [],
            "blocked_updates": [],
            "onboarded_rules": [],
            "registered_at": _now_iso(),
            "enrolled_via": str(matched.get("token_id") or "single-use token"),
            "last_seen_ts": now,
            "last_seen": _now_iso(),
            "telemetry": {},
        }
        st.setdefault("agents", {})[agent_id] = agent_rec
        tok_gid = str(matched.get("group_id") or "")
        if tok_gid:
            grp = next((g for g in (st.get("asset_groups") or []) if g.get("id") == tok_gid), None)
            if grp is not None and agent_id not in (grp.get("agent_ids") or []):
                grp.setdefault("agent_ids", []).append(agent_id)
        _save_state(data_dir, st)
        _append_audit(data_dir, {
            "action": "agent_registered",
            "agent_id": agent_id,
            "hostname": hostname,
            "customer_id": agent_rec["customer_id"],
            "site": agent_rec["site"],
            "device_role": device_role,
            "os": os_name,
            "arch": arch,
            "remote_exec": remote_exec_enabled,
            "source_ip": source_ip,
        })

    # Fire any matching Agent Onboarding Automations outside _STATE_LOCK
    onboard_res = run_onboarding_automations_for_agent(data_dir, agent_id)
    # First scan of every new endpoint: installed software, disks and encryption status, so the inventory is
    # filled in right away. Recovery keys are not escrowed here; that stays a deliberate admin action.
    if remote_exec_enabled and os_kind(os_name) in ("windows", "linux", "macos"):
        try:
            collect_agent_inventory_and_health(data_dir, agent_id, actor="onboarding", escrow_recovery_key=False,
                                               script_name="[Onboarding] Scan software inventory")
        except Exception:
            pass
    return {
        "ok": True,
        "agent_id": agent_id,
        "agent_token": agent_token,
        "signing_key": signing_key,
        "ed25519_pubkey": _server_ed25519_pubkey(data_dir),
        "capabilities": agent_rec["capabilities"],
        "device_role": device_role,
        "onboarded_count": int(onboard_res.get("dispatched_count") or 0),
        "poll_interval_sec": 30,
    }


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


# ---------------------------------------------------------------------------
# Telemetry Ingestion & Pending Signed Command Delivery
# ---------------------------------------------------------------------------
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
            return {"ok": False, "error_key": "v84ErrAgentNotFound", "error": "Unknown or revoked agent"}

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
                    from lannoc_hardware_warranty import save_hardware_warranty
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
            if should_check:
                try:
                    from lannoc_hardware_warranty import detect_warranty_vendor, get_warranty_api_config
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
            "security_updates": sum(1 for u in open_updates if u.get("severity") in ("security", "critical")) if avail_updates else int(_num(body.get("security_updates")) or 0),
            "available_updates": avail_updates,
            "updates_scanned_at": _now_iso() if isinstance(raw_avail, list) and (body.get("updates_scanned") is True or not prev_tel.get("updates_scanned_at")) else str(prev_tel.get("updates_scanned_at") or ""),
            "containers": (body.get("containers") or [])[:32],
            "logged_in_users": cleaned_users,
            "user_accounts": cleaned_accounts,
            "critical_events": _crit_ev,
            "status_notes": _notes[:6],
            # The agent reads its event log every couple of minutes, and sends it only then.
            "event_logs_at": _now_iso() if "event_logs" in body else prev_tel.get("event_logs_at"),
            "arp_neighbors": (body.get("arp_neighbors") or [])[:128],
            "antivirus_active": body.get("antivirus_active") if "antivirus_active" in body else prev_tel.get("antivirus_active"),
            "bitlocker_active": body.get("bitlocker_active") if "bitlocker_active" in body else (("is On" in _fv) if _fv else prev_tel.get("bitlocker_active")),
            "reboot_pending": (body.get("reboot_pending") if body.get("reboot_pending") in (True, False) else None) if "reboot_pending" in body else prev_tel.get("reboot_pending"),
            "reboot_reasons": [str(x)[:80] for x in (body.get("reboot_reasons") or [])[:6]] if "reboot_pending" in body else (prev_tel.get("reboot_reasons") or []),
            "safe_mode": (str(body.get("safe_mode") or "").strip().lower()[:16] if "safe_mode" in body else ("network" if ag.get("safe_mode_requested") else str(prev_tel.get("safe_mode") or ""))),
            "serial_number": serial_num,
            "reported_at": _now_iso(),
        }
        try:
            import lannoc_rmm_services as _rmm_svc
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
            import lannoc_rmm_db as _rmm_db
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
        pol_eval: dict[str, Any] = {}
        try:
            import lannoc_policies as _pol
            pol_eval = _pol.evaluate_policy_thresholds(data_dir, ag)
            ag["policy_folder_id"] = pol_eval.get("folder_id") or ""
            ag["policy_alerts"] = pol_eval.get("breaches") or []
            if pol_eval.get("breaches"):
                emit_rmm_event("policy_threshold", {
                    "agent_id": agent_id,
                    "hostname": ag.get("hostname", ""),
                    "breaches": pol_eval["breaches"],
                })
        except Exception:
            pol_eval = {}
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
                "theme": _sanitize_tray_theme(upd_pol.get("win_tray_theme")),
                **({"brand_name": eff_tray} if eff_tray else {}),
            },
            "windows_policy": {
                "uninstall_pin_sha256": str(upd_pol.get("win_uninstall_pin_hash") or ""),
            },
            "policy": {
                "folder_id": pol_eval.get("folder_id") or "",
                "patch_schedule": eff_pol.get("patch_schedule") or {},
                "alert_thresholds": eff_pol.get("alert_thresholds") or {},
                "tray_brand_name": eff_tray,
            },
            "disk_config": ag.get("disk_config") or {"win_drives": [], "extra_mounts": [], "exclude_mounts": []},
        }
    try:
        tick_rolling_runs(data_dir)
    except Exception:
        pass
    return resp_out


# ---------------------------------------------------------------------------
# Capabilities, Revocation & Signed Command Dispatch
# ---------------------------------------------------------------------------
def set_agent_capabilities(data_dir: Path, agent_id: str, remote_exec: bool, actor: str = "admin") -> dict[str, Any]:
    with _STATE_LOCK:
        st = _load_state(data_dir)
        ag = st.get("agents", {}).get(agent_id)
        if not ag:
            return {"ok": False, "error_key": "v84ErrAgentNotFound", "error": "Agent not found"}
        ag.setdefault("capabilities", {})["remote_exec"] = bool(remote_exec)
        ag["capabilities"]["read_only_telemetry"] = True
        if not remote_exec:
            # Nothing is sent to it any more: what waits would run whenever remote control is turned on again.
            for c in (st.get("commands") or {}).values():
                if c.get("agent_id") == agent_id:
                    _take_back(st, c, actor)
        _save_state(data_dir, st)
        _append_audit(data_dir, {
            "actor": actor,
            "action": "agent_capability_updated",
            "agent_id": agent_id,
            "hostname": ag.get("hostname", ""),
            "remote_exec": bool(remote_exec),
        })
        return {"ok": True, "agent_id": agent_id, "capabilities": ag["capabilities"]}


def set_agent_location(data_dir: Path, agent_id: str, body: dict[str, Any], actor: str = "") -> dict[str, Any]:
    """Site, building, room/zone and floor/level of an endpoint, set in RMM. Empty values fall back to the
    linked map device in the console; only the keys present in `body` change."""
    with _STATE_LOCK:
        st = _load_state(data_dir)
        ag = st.get("agents", {}).get(agent_id)
        if not ag:
            return {"ok": False, "error_key": "v84ErrAgentNotFound", "error": "Agent not found"}
        loc = dict(ag.get("location") or {}) if isinstance(ag.get("location"), dict) else {}
        if "customer_id" in body:
            cid = str(body.get("customer_id") or "").strip()[:64]
            if cid:
                cust = next((c for c in (st.get("customers") or []) if str(c.get("id") or "") == cid), None)
                if cust is None:
                    return {"ok": False, "error": "Unknown customer"}
                ag["customer_id"], ag["customer_name"] = cid, str(cust.get("name") or "")
            else:
                ag["customer_id"], ag["customer_name"] = "", ""
        if "site" in body:
            ag["site"] = str(body.get("site") or "").strip()[:64]
        for key in ("building", "room", "floor"):
            if key in body:
                val = str(body.get(key) or "").strip()[:64]
                if val:
                    loc[key] = val
                else:
                    loc.pop(key, None)
        ag["location"] = loc
        _save_state(data_dir, st)
        _append_audit(data_dir, {
            "action": "agent_location_updated",
            "agent_id": agent_id,
            "hostname": ag.get("hostname", ""),
            "actor": actor,
            "site": ag.get("site", ""),
            "customer_id": ag.get("customer_id", ""),
            "location": loc,
        })
        return {"ok": True, "agent_id": agent_id, "customer_id": ag.get("customer_id", ""), "customer_name": ag.get("customer_name", ""),
                "site": ag.get("site", ""), "location": loc}


def _mount_key(mount: Any) -> str:
    """A mount path compared loosely: "/srv/" == "/srv", and on Windows "c:\\" == "C:"."""
    m = str(mount or "").strip().replace("\\", "/")
    if len(m) in (2, 3) and m[1] == ":" and m[0].isalpha() and m[2:] in ("", "/"):
        return m[0].upper() + ":"
    return m.rstrip("/") or "/"


def _apply_disk_config(disks: Any, dc: Any, is_windows: bool) -> list[dict[str, Any]]:
    """Applies an endpoint's "Choose drives" setting to the disks its agent reported: excluded mounts are
    dropped, and on Windows only the chosen drive letters stay (none chosen = every drive the agent found).
    Agents add the extra mount paths themselves, since only they can measure them."""
    out = [d for d in (disks if isinstance(disks, list) else []) if isinstance(d, dict)][:16]
    if not isinstance(dc, dict):
        return out
    excl = {_mount_key(m) for m in (dc.get("exclude_mounts") or []) if str(m).strip()}
    if excl:
        out = [d for d in out if _mount_key(d.get("mount")) not in excl]
    if is_windows:
        pick = {_mount_key(m) for m in (dc.get("win_drives") or []) if str(m).strip()}
        if pick:
            out = [d for d in out if _mount_key(d.get("mount")) in pick]
    return out


def set_agent_disk_config(
    data_dir: Path,
    agent_id: str,
    win_drives: list[str] | None = None,
    extra_mounts: list[str] | None = None,
    exclude_mounts: list[str] | None = None,
    actor: str = "admin",
) -> dict[str, Any]:
    with _STATE_LOCK:
        st = _load_state(data_dir)
        ag = st.get("agents", {}).get(agent_id)
        if not ag:
            return {"ok": False, "error_key": "v84ErrAgentNotFound", "error": "Agent not found"}
        dc = ag.get("disk_config") if isinstance(ag.get("disk_config"), dict) else {}
        if win_drives is not None:
            clean_drv = sorted({
                f"{str(d).strip().upper()[0]}:"
                for d in win_drives
                if str(d).strip() and str(d).strip()[0].isalpha()
            })
            dc["win_drives"] = clean_drv
        if extra_mounts is not None:
            dc["extra_mounts"] = [str(m).strip()[:240] for m in extra_mounts if str(m).strip()][:32]
        if exclude_mounts is not None:
            dc["exclude_mounts"] = [str(m).strip()[:240] for m in exclude_mounts if str(m).strip()][:32]
        ag["disk_config"] = {
            "win_drives": dc.get("win_drives") or [],
            "extra_mounts": dc.get("extra_mounts") or [],
            "exclude_mounts": dc.get("exclude_mounts") or [],
        }
        # Show the change at once instead of after the next heartbeat.
        tel = ag.get("telemetry") if isinstance(ag.get("telemetry"), dict) else None
        if tel is not None and isinstance(tel.get("disks"), list):
            tel["disks"] = _apply_disk_config(tel["disks"], ag["disk_config"], str(ag.get("os") or "").lower().startswith("win"))
        _save_state(data_dir, st)
        _append_audit(data_dir, {
            "actor": actor,
            "action": "agent_disk_config_updated",
            "agent_id": agent_id,
            "hostname": ag.get("hostname", ""),
            "disk_config": ag["disk_config"],
        })
        return {"ok": True, "agent_id": agent_id, "disk_config": ag["disk_config"]}


# Linux (systemd, OpenWrt procd, cron @reboot / Python agent) and macOS (launchd). Files are removed first and
# the service is stopped last: stopping it kills this script with it. No nohup: it fails under launchd.
# Keep in step with spawn_signed_self_uninstall in agent-rust/src/main.rs. [.] keeps pkill from finding and stopping the script itself.
_LINUX_UNINSTALL_SCRIPT = r"""( trap '' HUP; sleep 2
  if [ "$(uname -s)" = Darwin ]; then
    tccutil reset Accessibility com.stsfin.lannoc-agent 2>/dev/null || true
    tccutil reset ScreenCapture com.stsfin.lannoc-agent 2>/dev/null || true
    rm -f /usr/local/bin/lannoc-agent /usr/local/bin/lannoc-agent.py /Library/LaunchDaemons/io.lannoc.rmm-agent.plist
    rm -rf "/Library/Application Support/LAN-NOC"
    launchctl bootout system/io.lannoc.rmm-agent 2>/dev/null || true
  else
    systemctl disable lannoc-agent.service lannoc-rmm.service 2>/dev/null || true
    [ -x /etc/init.d/lannoc-rmm ] && /etc/init.d/lannoc-rmm disable 2>/dev/null
    crontab -l 2>/dev/null | grep -q lannoc-agent.py && (crontab -l 2>/dev/null | grep -v lannoc-agent.py | crontab - 2>/dev/null)
    rm -f /etc/systemd/system/lannoc-agent.service /etc/systemd/system/lannoc-rmm.service /etc/init.d/lannoc-rmm
    rm -f /usr/local/bin/lannoc-agent /usr/local/bin/lannoc-agent.py /usr/bin/lannoc-agent.py
    rm -rf /etc/lannoc-agent /etc/lannoc-rmm /var/lib/lannoc-agent
    systemctl daemon-reload 2>/dev/null || true
    pkill -f 'lannoc-agent[.]py run' 2>/dev/null
    systemctl stop lannoc-agent.service lannoc-rmm.service 2>/dev/null || true
  fi
) </dev/null >/dev/null 2>&1 &
echo 'LAN NOC agent uninstall scheduled.'"""

_WINDOWS_UNINSTALL_SCRIPT = (
    "$u = 'C:\\Program Files\\LAN-NOC-Agent\\Uninstall-LanNocAgent.ps1'\n"
    "if (Test-Path $u) {\n"
    "  Start-Process powershell.exe -WindowStyle Hidden -ArgumentList \"-NoProfile -ExecutionPolicy Bypass -File `\"$u`\" -ForceSigned\"\n"
    "} else {\n"
    "  Start-Process powershell.exe -WindowStyle Hidden -ArgumentList \"-NoProfile -Command Start-Sleep 2; Stop-Service LANNOCAgent -Force -EA SilentlyContinue; sc.exe delete LANNOCAgent; Unregister-ScheduledTask -TaskName LANNOCAgent -Confirm:`$false -EA SilentlyContinue; Remove-Item 'C:\\Program Files\\LAN-NOC-Agent','C:\\ProgramData\\LAN-NOC-Agent' -Recurse -Force -EA SilentlyContinue; Remove-Item 'HKLM:\\SOFTWARE\\LAN-NOC\\Agent','HKLM:\\SOFTWARE\\Microsoft\\Windows\\CurrentVersion\\Uninstall\\LANNOCAgent' -Recurse -Force -EA SilentlyContinue\"\n"
    "}\n"
    "Write-Output 'LAN NOC Windows agent uninstall scheduled.'"
)


def revoke_rmm_agent(
    data_dir: Path,
    agent_id: str,
    delete: bool = False,
    uninstall: bool = False,
    force_delete: bool = False,
    actor: str = "admin",
) -> dict[str, Any]:
    queue_uninstall_os = ""
    with _STATE_LOCK:
        st = _load_state(data_dir)
        ag = st.get("agents", {}).get(agent_id)
        if not ag:
            return {"ok": False, "error_key": "v84ErrAgentNotFound", "error": "Agent not found"}
        hostname = ag.get("hostname", "")
        if delete and uninstall and not force_delete and not ag.get("revoked"):
            if ag.get("pending_uninstall"):
                # Asked for before: removed now, the agent would never get the order and stay on the computer.
                return {"ok": True, "agent_id": agent_id, "deleted": False, "pending_uninstall": True}
            ag["pending_uninstall"] = True
            ag["uninstall_requested_at"] = _now_iso()
            if ag.get("capabilities", {}).get("remote_exec"):
                queue_uninstall_os = str(ag.get("os") or "linux").lower()
            _save_state(data_dir, st)
            _append_audit(data_dir, {
            "actor": actor,
                "action": "agent_uninstall_queued",
                "agent_id": agent_id,
                "hostname": hostname,
            })
        elif delete:
            st["agents"].pop(agent_id, None)
            _event_log.forget(data_dir, agent_id)
            _save_state(data_dir, st)
            _append_audit(data_dir, {
            "actor": actor,
                "action": "agent_deleted",
                "agent_id": agent_id,
                "hostname": hostname,
            })
            return {"ok": True, "agent_id": agent_id, "deleted": True, "pending_uninstall": False}
        else:
            ag["revoked"] = True
            ag["revoked_at"] = _now_iso()
            _save_state(data_dir, st)
            _append_audit(data_dir, {
            "actor": actor,
                "action": "agent_revoked",
                "agent_id": agent_id,
                "hostname": hostname,
            })
            return {"ok": True, "agent_id": agent_id, "deleted": False, "pending_uninstall": False}

    if queue_uninstall_os:
        is_win = os_kind(queue_uninstall_os) == "windows"
        dispatch_signed_command(
            data_dir,
            agent_id,
            _WINDOWS_UNINSTALL_SCRIPT if is_win else _LINUX_UNINSTALL_SCRIPT,
            shell="powershell" if is_win else "bash",
            script_name="Uninstall LAN NOC Agent",
            timeout_sec=30,
            actor=actor,
            inject_sdk=False,
            wait_sec=0,
        )
    return {"ok": True, "agent_id": agent_id, "deleted": False, "pending_uninstall": True}


UNINSTALL_QUIET_SEC = 150  # agents check in every 30 seconds


def _drop_uninstalled(data_dir: Path, st: dict[str, Any], now: float) -> bool:
    """Removes endpoints that got their uninstall order and have not checked in since (call under _STATE_LOCK and save)."""
    gone = [aid for aid, ag in (st.get("agents") or {}).items()
            if ag.get("uninstall_delivered_at") and now - float(ag.get("last_seen_ts") or 0) > UNINSTALL_QUIET_SEC]
    for aid in gone:
        ag = st["agents"].pop(aid)
        _event_log.forget(data_dir, aid)
        _append_audit(data_dir, {"action": "agent_uninstalled", "agent_id": aid, "hostname": ag.get("hostname", "")})
    return bool(gone)


def list_rmm_agents(data_dir: Path) -> dict[str, Any]:
    end_overdue_commands(data_dir)
    with _STATE_LOCK:
        # Its own copy, not the cache: the answer holds most of the state, and copying that out costs more than parsing it.
        st = _load_state(data_dir)
        now = time.time()
        if _drop_uninstalled(data_dir, st, now):
            _save_state(data_dir, st)
        out: list[dict[str, Any]] = []
        for ag in st.get("agents", {}).values():
            online = is_agent_online(ag, now)
            # Strip sensitive token_hash, signing_key & escrow_recovery_key from API output
            safe = {k: v for k, v in ag.items() if k not in ("token_hash", "signing_key", "escrow_recovery_key")}
            pend = (ag.get("inventory") or {}).get("uninstalling")
            if isinstance(pend, dict) and pend:
                # Only uninstalls whose command is still on its way count (older cancelled ones were left behind).
                live = {cid: v for cid, v in pend.items()
                        if str(((st.get("commands") or {}).get(cid) or {}).get("status") or "") in ("queued", "dispatched", "running")}
                if len(live) != len(pend):
                    safe["inventory"] = {**(ag.get("inventory") or {}), "uninstalling": live}
            safe["has_escrow_key"] = bool(ag.get("escrow_recovery_key"))
            safe["online"] = online
            if isinstance(safe.get("warranty"), dict) and safe["warranty"]:
                from lannoc_hardware_warranty import with_status
                safe["warranty"] = with_status(safe["warranty"])
            safe["os_eol"] = evaluate_os_eol(str(ag.get("os") or ""), str((ag.get("inventory") or {}).get("os_build") or ""))
            if isinstance(safe.get("fim_baseline"), dict):
                safe["fim_baseline"] = {
                    fp: {"sha256": str(meta.get("sha256") or ""), "updated_at": str(meta.get("accepted_at") or meta.get("ts") or ""), "missing": bool(meta.get("missing"))}
                    for fp, meta in safe["fim_baseline"].items()
                    if isinstance(meta, dict)
                }
            if safe.get("fim_events"):  # the file's whole text is only kept for accepting the change
                safe["fim_events"] = [{k: v for k, v in e.items() if k != "new_content"} for e in safe["fim_events"] if isinstance(e, dict)]
            safe["fim_default_paths"] = list(_DEFAULT_FIM_PATHS_WIN if os_kind(str(ag.get("os") or "")) == "windows" else _DEFAULT_FIM_PATHS_POSIX)
            eff_fim, eff_src = _resolve_fim_paths_for_agent(st, str(ag.get("agent_id") or ""), ag)
            safe["fim_effective_paths"] = eff_fim
            safe["fim_paths_source"] = eff_src
            try:
                import lannoc_rmm_services as _rmm_svc
                wl = _rmm_svc.get_effective_service_watchlist(st, str(ag.get("agent_id") or ""), data_dir)
                safe["service_watchlist"] = wl
            except Exception:
                safe["service_watchlist"] = {"watched": [], "ignored": [], "effective_watched": [], "effective_ignored": []}
            safe["service_inventory"] = ag.get("service_inventory") if isinstance(ag.get("service_inventory"), dict) else {}
            safe["watched_services_down"] = ag.get("watched_services_down") if isinstance(ag.get("watched_services_down"), list) else []
            out.append(safe)
        out.sort(key=lambda x: (not x["online"], str(x.get("hostname") or "").lower()))
        recent_cmds = [
            {**{k: v for k, v in c.items() if k != "script_shown"}, "script": c["script_shown"]} if c.get("script_shown") else c
            for c in [c for c in st.get("commands", {}).values() if not _quiet(c)][-40:]
        ]
        recent_cmds.reverse()
        pol_out = st.get("auto_update") or _default_update_policy()
    if pol_out.get("enabled", True):
        _maybe_auto_refresh_release(data_dir)
    return {"ok": True, "agents": out, "commands": recent_cmds, "auto_update": public_update_policy(pol_out)}


def query_agent_events(
    data_dir: Path,
    agent_id: str = "",
    log_name: str = "",
    level: str = "",
    event_id: str = "",
    source: str = "",
    q: str = "",
    limit: int = 100,
    only_agents: set[str] | None = None,
) -> dict[str, Any]:
    """Events of one or all endpoints, newest first. only_agents: the endpoints the caller may see (None = all)."""
    with _STATE_LOCK:
        st = _load_state_ro(data_dir)
        agents = st.get("agents") or {}
        ln_f = (log_name or "").strip().lower()
        lv_f = (level or "").strip().lower()
        eid_f = str(event_id or "").strip()
        src_f = (source or "").strip().lower()
        q_f = (q or "").strip().lower()

        matched: list[dict[str, Any]] = []
        for aid, ag in agents.items():
            if agent_id and aid != agent_id and str(ag.get("hostname") or "").lower() != agent_id.lower():
                continue
            if only_agents is not None and aid not in only_agents:
                continue
            tel = ag.get("telemetry") or {}
            raw_evts = _event_log.read(data_dir, aid, tel)
            if raw_evts is None:
                raw_evts = []
                # Agents that send no event log: rows from their short list of errors. It has no times, and the time of the
                # check-in would make every old error look new at each one.
                for s in tel.get("critical_events") or []:
                    txt = str(s)
                    eid_m = txt.split(":", 1)[0].strip() if ":" in txt else ""
                    raw_evts.append({
                        "time": "",
                        "log": "System",
                        "level": "Error",
                        "event_id": eid_m if eid_m.isdigit() else "",
                        "source": txt.split(":", 1)[1].split(" - ", 1)[0].strip()[:60] if ":" in txt else "",
                        "message": txt,
                    })
            for ev in raw_evts:
                if not isinstance(ev, dict):
                    continue
                ev_log = str(ev.get("log") or "System")
                ev_lvl = str(ev.get("level") or "Error")
                ev_id = str(ev.get("event_id") or "")
                ev_src = str(ev.get("source") or "")
                ev_msg = str(ev.get("message") or "")
                if ln_f and ln_f != "all" and ev_log.lower() != ln_f:
                    continue
                if lv_f and lv_f != "all" and ev_lvl.lower() != lv_f:
                    continue
                if eid_f and ev_id != eid_f:
                    continue
                if src_f and src_f not in ev_src.lower():
                    continue
                if q_f and q_f not in f"{ev_id} {ev_src} {ev_msg} {ev_log}".lower():
                    continue
                matched.append({
                    "agent_id": aid,
                    "hostname": ag.get("hostname") or aid,
                    "time": str(ev.get("time") or ""),
                    "log": ev_log,
                    "level": ev_lvl,
                    "event_id": ev_id,
                    "source": ev_src,
                    "message": ev_msg[:500],
                })
        matched.sort(key=lambda e: e["time"], reverse=True)
        return {"ok": True, "events": matched[:max(1, min(int(limit or 100), 300))], "total": len(matched)}


# Install-list package IDs (winget/choco/apt/brew) may contain "@" and "/" (brew taps, scoped names),
# so they get their own pattern. It must NOT reuse the name _SAFE_PKG_RE: redefining that name here
# used to replace the stricter update-ID pattern above for every caller in this module.
# First character may not be "-" so an ID can never be parsed as a command-line option.
_SAFE_INSTALL_PKG_RE = re.compile(r"^[A-Za-z0-9@][A-Za-z0-9._+@:/-]{0,119}$")

# The Windows agent runs as LocalSystem, where the winget alias is usually not on PATH: find winget.exe.
WINGET_RESOLVE_PS = (
    "$wg = (Get-Command winget -ErrorAction SilentlyContinue).Source; "
    "if (-not $wg) { $wg = (Get-ChildItem 'C:\\Program Files\\WindowsApps\\Microsoft.DesktopAppInstaller_*\\winget.exe' "
    "-ErrorAction SilentlyContinue | Sort-Object FullName | Select-Object -Last 1).FullName }"
)


def brew_as_owner_sh(args: str) -> str:
    """Shell lines that run `brew <args>` on a Mac. The agent is a root LaunchDaemon: launchd's PATH has no
    Homebrew and Homebrew refuses to run as root, so run it as the user who owns the Homebrew install."""
    return (
        'BREW=""; for b in /opt/homebrew/bin/brew /usr/local/bin/brew; do [ -x "$b" ] && BREW="$b" && break; done\n'
        'if [ -z "$BREW" ]; then echo "Homebrew is not installed on this Mac" >&2; exit 1; fi\n'
        'OWNER="$(stat -f %Su "$(dirname "$BREW")" 2>/dev/null)"\n'
        'if [ "$(id -u)" = 0 ] && [ -n "$OWNER" ] && [ "$OWNER" != root ]; then\n'
        f'  sudo -u "$OWNER" -H "$BREW" {args}\n'
        f'else\n  "$BREW" {args}\nfi'
    )


_WINGET_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9.+_-]{0,99}$")


def build_app_patch_script(kind: str, apps: list[dict[str, Any]]) -> tuple[str, str] | None:
    """Update the given third-party apps where they are installed (winget/choco, brew, apt/dnf/pacman/zypper/apk/flatpak/snap); None if none apply."""
    if kind == "windows":
        wg_ids = [str(a.get("winget") or "") for a in apps if _WINGET_ID_RE.match(str(a.get("winget") or ""))]
        ch_ids = [str(a.get("choco") or "") for a in apps if _SAFE_INSTALL_PKG_RE.fullmatch(str(a.get("choco") or ""))]
        if not wg_ids and not ch_ids:
            return None
        lines = [
            WINGET_RESOLVE_PS,
            "$ch = (Get-Command choco -ErrorAction SilentlyContinue).Source",
            "if (-not $wg -and -not $ch) { [Console]::Error.WriteLine('Neither winget nor choco is installed on this endpoint'); exit 1 }",
            "$up = 0; $fail = 0",
        ]
        if wg_ids:
            lst = ",".join("'" + i + "'" for i in wg_ids)
            lines.append(
                "if ($wg) {\n"
                f"  foreach ($id in @({lst})) {{\n"
                "    $out = & $wg upgrade --id $id --exact --silent --accept-package-agreements --accept-source-agreements --disable-interactivity 2>&1 | Out-String\n"
                # -1978335189: no update available; -1978335212: not installed. Neither is a failure.
                "    if ($LASTEXITCODE -eq 0) { $up++; Write-Output \"winget updated: $id\" } elseif ($LASTEXITCODE -in -1978335189, -1978335212) { } else { $fail++; Write-Output \"winget failed: $id ($LASTEXITCODE)\" }\n"
                "  }\n"
                "}"
            )
        if ch_ids:
            clst = ",".join("'" + i + "'" for i in ch_ids)
            lines.append(
                "if ($ch) {\n"
                "  $cInst = @(& $ch list --id-only 2>$null | ForEach-Object { $_.Trim().ToLowerInvariant() })\n"
                f"  foreach ($cid in @({clst})) {{\n"
                "    if ($cInst -contains $cid.ToLowerInvariant()) {\n"
                "      $cout = & $ch upgrade $cid -y --no-progress 2>&1 | Out-String\n"
                "      if ($LASTEXITCODE -eq 0) { $up++; Write-Output \"choco updated: $cid\" } else { $fail++; Write-Output \"choco failed: $cid ($LASTEXITCODE)\" }\n"
                "    }\n"
                "  }\n"
                "}"
            )
        lines.append("Write-Output \"$up app(s) updated, $fail failed.\"")
        lines.append("if ($fail) { exit 1 }")
        return "powershell", "\n".join(lines) + "\n"
    if kind == "macos":
        names = [str(a.get("brew") or "") for a in apps if _SAFE_INSTALL_PKG_RE.match(str(a.get("brew") or ""))]
        if not names:
            return None
        # brew upgrade fails as a whole on a name that is not installed: only pass the installed ones.
        return "bash", "INST=\"$(\n" + brew_as_owner_sh("list --versions 2>/dev/null || true") + "\n)\" || exit 1\n" + (
            "INST=\"$(printf '%s\\n' \"$INST\" | awk '{print $1}')\"\n"
            "HAVE=\"\"; for n in " + " ".join(names) + "; do printf '%s\\n' \"$INST\" | grep -qx \"$n\" && HAVE=\"$HAVE $n\"; done\n"
            "if [ -z \"$HAVE\" ]; then echo 'None of the apps are installed with Homebrew.'; exit 0; fi\n"
        ) + brew_as_owner_sh("upgrade $HAVE") + "\nRC=$?; [ $RC -eq 0 ] || { echo \"Homebrew could not update everything:$HAVE\" >&2; exit $RC; }\necho \"Updated where needed:$HAVE\""
    if kind == "linux":
        apt_pk = [str(a.get("apt") or "") for a in apps if _SAFE_INSTALL_PKG_RE.fullmatch(str(a.get("apt") or ""))]
        dnf_pk = [str(a.get("dnf") or "") for a in apps if _SAFE_INSTALL_PKG_RE.fullmatch(str(a.get("dnf") or ""))]
        pac_pk = [str(a.get("pacman") or "") for a in apps if _SAFE_INSTALL_PKG_RE.fullmatch(str(a.get("pacman") or ""))]
        zyp_pk = [str(a.get("zypper") or "") for a in apps if _SAFE_INSTALL_PKG_RE.fullmatch(str(a.get("zypper") or ""))]
        apk_pk = [str(a.get("apk") or "") for a in apps if _SAFE_INSTALL_PKG_RE.fullmatch(str(a.get("apk") or ""))]
        flp_pk = [str(a.get("flatpak") or "") for a in apps if _SAFE_INSTALL_PKG_RE.fullmatch(str(a.get("flatpak") or ""))]
        snp_pk = [str(a.get("snap") or "") for a in apps if _SAFE_INSTALL_PKG_RE.fullmatch(str(a.get("snap") or ""))]
        if not any((apt_pk, dnf_pk, pac_pk, zyp_pk, apk_pk, flp_pk, snp_pk)):
            return None
        # Only what is installed is named: apt and dnf update nothing at all when they do not know one of the names.
        def update(tool: str, names: list[str], installed: str, run: str, first: str = "") -> str:
            return (f"if command -v {tool} >/dev/null 2>&1; then\n  RAN=1; HAVE=\"\"\n"
                    f"  for p in {' '.join(names)}; do {installed} && HAVE=\"$HAVE $p\"; done\n"
                    f"  if [ -n \"$HAVE\" ]; then ALL=\"$ALL$HAVE\"; {first}{run} || FAIL=1; fi\nfi")
        sh = ['RAN=0; FAIL=0; ALL=""']
        rpm = 'rpm -q "$p" >/dev/null 2>&1'
        if apt_pk:
            sh.append(update("apt-get", apt_pk, "dpkg-query -W -f='${Status}' \"$p\" 2>/dev/null | grep -q 'ok installed'",
                             "apt-get install -y -qq --only-upgrade $HAVE", "export DEBIAN_FRONTEND=noninteractive; apt-get update -qq; "))
        if dnf_pk:
            sh.append(update("dnf", dnf_pk, rpm, "dnf upgrade -y -q $HAVE"))
            sh.append("if ! command -v dnf >/dev/null 2>&1; then\n" + update("yum", dnf_pk, rpm, "yum update -y -q $HAVE") + "\nfi")
        if pac_pk:
            sh.append(update("pacman", pac_pk, 'pacman -Qq "$p" >/dev/null 2>&1', "pacman -Sy --noconfirm --needed $HAVE"))
        if zyp_pk:  # 100 and up are remarks, such as "restart needed"
            sh.append(update("zypper", zyp_pk, rpm, "{ zypper --non-interactive update $HAVE || [ $? -ge 100 ]; }"))
        if apk_pk:
            sh.append(update("apk", apk_pk, 'apk info -e "$p" >/dev/null 2>&1', "apk upgrade --no-cache $HAVE"))
        if flp_pk:
            sh.append(update("flatpak", flp_pk, 'flatpak info "$p" >/dev/null 2>&1', "flatpak update -y --noninteractive $HAVE"))
        if snp_pk:
            sh.append(update("snap", snp_pk, 'snap list "$p" >/dev/null 2>&1', "snap refresh $HAVE"))
        sh.append('if [ "$RAN" -eq 0 ]; then echo "No package manager here that these apps are known for: nothing to do."; exit 0; fi')
        sh.append('if [ "$FAIL" -ne 0 ]; then echo "Not everything could be updated:$ALL" >&2; exit 1; fi')
        sh.append('if [ -n "$ALL" ]; then echo "Updated where needed:$ALL"; else echo "None of the apps are installed."; fi')
        return "bash", "\n".join(sh) + "\n"
    return None


def set_agent_app_patch_skip(data_dir: Path, agent_id: str, skip: bool, actor: str = "admin") -> dict[str, Any]:
    """Leave one endpoint out of third-party app auto-updates (e.g. a server with pinned versions)."""
    with _STATE_LOCK:
        st = _load_state(data_dir)
        ag = st.get("agents", {}).get(agent_id)
        if not ag:
            return {"ok": False, "error": "Unknown agent"}
        ag["app_patch_skip"] = bool(skip)
        _save_state(data_dir, st)
    _append_audit(data_dir, {"action": "app_patch_skip_set", "agent_id": agent_id, "skip": bool(skip), "actor": actor})
    return {"ok": True, "app_patch_skip": bool(skip)}


def dispatch_app_patching(data_dir: Path, apps: list[dict[str, Any]], actor: str = "app-patching", agent_ids: set[str] | None = None) -> dict[str, Any]:
    """Send the third-party app update script to every online endpoint that allows remote execution (of agent_ids, when given)."""
    with _STATE_LOCK:
        agents = [dict(a) for a in _load_state(data_dir).get("agents", {}).values()]
    sent, skipped = [], 0
    for ag in agents:
        if agent_ids is not None and str(ag.get("agent_id")) not in agent_ids:
            continue
        # A queued command would run whenever the endpoint comes back, also outside the maintenance window.
        online = time.time() - float(ag.get("last_seen_ts") or 0) <= ONLINE_GRACE_SEC
        if ag.get("revoked") or not online or not (ag.get("capabilities") or {}).get("remote_exec") or ag.get("app_patch_skip"):
            skipped += 1
            continue
        built = build_app_patch_script(os_kind(ag.get("os")), apps)
        if not built:
            skipped += 1
            continue
        shell, script = built
        r = dispatch_signed_command(data_dir, str(ag.get("agent_id")), script, shell=shell, script_name="[App patching] Update third-party apps",
                                    timeout_sec=3600, actor=actor, inject_sdk=False)
        if r.get("ok"):
            sent.append(str(ag.get("hostname") or ag.get("agent_id")))
        else:
            skipped += 1
    return {"ok": True, "sent": len(sent), "skipped": skipped, "endpoints": sent[:50]}


# Weekly agent maintenance windows live in the one store (modules/rmm/lannoc_maintenance.py); this API keeps
# its old shape (days / start_hour / end_hour / customer_id). No screen calls it.

def list_maintenance_windows(data_dir: Path) -> dict[str, Any]:
    import lannoc_maintenance as _mw
    return {"ok": True, "windows": _mw.agent_view(data_dir)}


def save_maintenance_window(data_dir: Path, body: dict[str, Any], actor: str = "admin") -> dict[str, Any]:
    import lannoc_maintenance as _mw
    res = _mw.save_agent_window(data_dir, body)
    if res.get("ok"):
        _append_audit(data_dir, {"action": "maintenance_window_saved", "window_id": (res.get("window") or {}).get("id"), "actor": actor})
    return res


def delete_maintenance_window(data_dir: Path, win_id: str, actor: str = "admin") -> dict[str, Any]:
    import lannoc_maintenance as _mw
    gone = bool(_mw.delete_window(data_dir, str(win_id or "")).get("ok"))
    if gone:
        _append_audit(data_dir, {"action": "maintenance_window_deleted", "window_id": str(win_id), "actor": actor})
    return {"ok": True, "deleted": gone}


def migrate_agent_maintenance_windows(data_dir: Path) -> int | None:
    """Move RMM state "maintenance_windows" into the one store once. None when there is nothing to move."""
    import lannoc_maintenance as _mw
    with _STATE_LOCK:
        st = _load_state(data_dir)
        if "maintenance_windows" not in st:
            return None
        rows = st.pop("maintenance_windows")
        n = _mw.migrate_agent_windows(data_dir, rows if isinstance(rows, list) else [])
        _save_state(data_dir, st)
        return n


def export_fleet_compliance_csv(data_dir: Path, only_agents: set[str] | None = None) -> str:
    """only_agents: the endpoints the caller's role may see, None for all."""
    import csv, io
    from lannoc_common import csv_cell
    res = list_rmm_agents(data_dir)
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow([
        "Hostname", "Customer", "Site", "Role", "Manufacturer", "Model", "Device Type",
        "Serial", "OS", "Online", "Package Managers", "Pending Updates", "Security Updates",
        "Encryption", "Warranty End", "Warranty Status", "Software Count", "Last Seen",
    ])
    for a in res.get("agents") or []:
        if only_agents is not None and str(a.get("agent_id") or "") not in only_agents:
            continue
        tel = a.get("telemetry") or {}
        inv = a.get("inventory") or {}
        war = a.get("warranty") if isinstance(a.get("warranty"), dict) else {}
        pms = ", ".join(a.get("package_managers") or []) if isinstance(a.get("package_managers"), list) else ""
        w.writerow(csv_cell(v) for v in [
            a.get("hostname", ""),
            a.get("customer_name", ""),
            a.get("site", ""),
            a.get("device_role", "workstation"),
            a.get("manufacturer", ""),
            a.get("model", ""),
            a.get("form_factor", ""),
            a.get("serial_number") or a.get("serial") or "",
            a.get("os", ""),
            "Online" if a.get("online") else "Offline",
            pms,
            int(tel.get("pending_updates") or 0),
            int(tel.get("security_updates") or 0),
            (inv.get("encryption") or {}).get("status", "unknown"),
            war.get("warranty_end", ""),
            war.get("status", ""),
            len(inv.get("software") or []),
            a.get("last_seen", ""),
        ])
    return buf.getvalue()


# ---------------------------------------------------------------------------
# Phase 22.2 & 22.3: Bulk RMM Actions & Rolling Cluster Execution
# ---------------------------------------------------------------------------


# ---------------------------------------------------------------------------
# Phase 22.9: OS Lifecycle & EOL Radar (_OS_EOL_RULES, evaluate_os_eol) moved to lannoc_rmm_intel.py (Phase 24.4).


# ---------------------------------------------------------------------------
# Phase 22.10: Lightweight File Integrity Monitor (FIM-Lite)
# ---------------------------------------------------------------------------
_DEFAULT_FIM_PATHS_POSIX = ["/etc/ssh/sshd_config", "/root/.ssh/authorized_keys", "/etc/hosts", "/etc/sudoers"]
_DEFAULT_FIM_PATHS_WIN = [r"C:\Windows\System32\drivers\etc\hosts"]


def _resolve_fim_paths_for_agent(st: dict[str, Any], agent_id: str, ag: dict[str, Any]) -> tuple[list[str], str]:
    """Resolve FIM watched file paths: endpoint override -> matching Asset Group(s) -> OS defaults."""
    own = [str(p).strip()[:260] for p in (ag.get("fim_paths") or []) if str(p).strip()][:20]
    if own:
        return own, "endpoint"
    grp_paths: list[str] = []
    seen: set[str] = set()
    for g in (st.get("asset_groups") or []):
        gp = g.get("fim_paths") or []
        if not gp:
            continue
        if agent_id in resolve_group_agent_ids(st, g):
            for p in gp:
                ps = str(p).strip()[:260]
                if ps and ps not in seen:
                    seen.add(ps)
                    grp_paths.append(ps)
                    if len(grp_paths) >= 20:
                        break
    if grp_paths:
        return grp_paths, "group"
    kind = os_kind(str(ag.get("os") or ""))
    return list(_DEFAULT_FIM_PATHS_WIN if kind == "windows" else _DEFAULT_FIM_PATHS_POSIX), "default"


def save_fim_paths(
    data_dir: Path,
    agent_id: str = "",
    paths: list[str] | None = None,
    actor: str = "admin",
    group_id: str = "",
) -> dict[str, Any]:
    """Persist custom FIM-Lite watched file paths on an endpoint or Asset Group (empty resets to inherited/defaults)."""
    clean_paths = [str(p).strip()[:260] for p in (paths or []) if str(p).strip() and "\n" not in str(p) and "\r" not in str(p)][:20]
    with _STATE_LOCK:
        st = _load_state(data_dir)
        if group_id:
            grp = next((g for g in (st.get("asset_groups") or []) if g.get("id") == group_id), None)
            if not grp:
                return {"ok": False, "error_key": "v90ErrGroupGone", "error": "Unknown asset group"}
            if clean_paths:
                grp["fim_paths"] = clean_paths
            else:
                grp.pop("fim_paths", None)
            _save_state(data_dir, st)
            _append_audit(data_dir, {"action": "rmm_fim_group_paths_saved", "group_id": group_id, "count": len(clean_paths), "actor": actor})
            return {"ok": True, "group_id": group_id, "paths": clean_paths}
        ag = (st.get("agents") or {}).get(agent_id)
        if not ag or ag.get("revoked"):
            return {"ok": False, "error_key": "v84ErrAgentNotFound", "error": "Unknown or revoked agent"}
        if clean_paths:
            ag["fim_paths"] = clean_paths
        else:
            ag.pop("fim_paths", None)
        eff, src = _resolve_fim_paths_for_agent(st, agent_id, ag)
        _save_state(data_dir, st)
    _append_audit(data_dir, {"action": "rmm_fim_paths_saved", "agent_id": agent_id, "count": len(clean_paths), "actor": actor})
    return {"ok": True, "paths": eff, "source": src}


def run_fim_check(data_dir: Path, agent_id: str, paths: list[str] | None = None, actor: str = "admin", background: bool = False) -> dict[str, Any]:
    """Dispatch a signed FIM-Lite check hashing watched config files and reporting via report_fim."""
    with _STATE_LOCK:
        st = _load_state(data_dir)
        ag = (st.get("agents") or {}).get(agent_id)
        if not ag or ag.get("revoked"):
            return {"ok": False, "error_key": "v84ErrAgentNotFound", "error": "Unknown or revoked agent"}
        if not (ag.get("capabilities") or {}).get("remote_exec"):
            return {"ok": False, "error_key": "v84ErrRemoteExecDisabled", "error": "Remote execution must be enabled on this endpoint"}
        kind = os_kind(str(ag.get("os") or ""))
        resolved_paths, _ = _resolve_fim_paths_for_agent(st, agent_id, ag)
    clean_paths = [str(p).strip()[:260] for p in (paths or []) if str(p).strip() and "\n" not in str(p) and "\r" not in str(p)][:20]
    if not clean_paths:
        clean_paths = resolved_paths
    from lannoc_rmm_file_integrity import build_check_script
    shell, script = build_check_script(kind, clean_paths)
    return dispatch_signed_command(
        data_dir,
        agent_id,
        script,
        shell=shell,
        script_name="FIM-Lite Integrity Check",
        timeout_sec=60,
        actor=actor,
        inject_sdk=True,
        background=background,
    )


def accept_fim_baseline(data_dir: Path, agent_id: str, path: str = "", actor: str = "admin") -> dict[str, Any]:
    """Accept current FIM drift event(s) as the new trusted baseline."""
    with _STATE_LOCK:
        st = _load_state(data_dir)
        ag = (st.get("agents") or {}).get(agent_id)
        if not ag:
            return {"ok": False, "error_key": "v84ErrAgentNotFound", "error": "Unknown agent"}
        from lannoc_rmm_file_integrity import accept
        accepted = accept(data_dir, ag, path)
        _save_state(data_dir, st)
    _append_audit(data_dir, {"action": "rmm_fim_baseline_accepted", "agent_id": agent_id, "path": path or "all", "count": accepted, "actor": actor})
    return {"ok": True, "accepted": accepted}


# ---------------------------------------------------------------------------
# Phase 23.3: Predictive "Days Until Disk Full" Forecast (record_disk_trend_and_forecast) moved to lannoc_rmm_intel.py (Phase 24.4).


