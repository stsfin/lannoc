#!/usr/bin/env python3
"""Z9 Control Center: the names of the RMM agent server in one place, for serve_map.py, the route tables and other modules.

No code lives here. Each part has its own lannoc_rmm_*.py: enrollment, registration, check-in, commands, signing and so
on. An agent only ever calls out, has its own token and signing key, and is read-only until remote control is allowed at
both ends. New code imports from the module that has it.
"""
from __future__ import annotations

from lannoc_rmm_intel import _OS_EOL_RULES, evaluate_os_eol, record_disk_trend_and_forecast  # noqa: F401
from lannoc_rmm_scripts import BUILTIN_RMM_SCRIPTS  # noqa: F401 (other files take these names from here)
from lannoc_rmm_agent_removal import _LINUX_UNINSTALL_SCRIPT, revoke_rmm_agent  # noqa: F401 (other files take these names from here)
from lannoc_rmm_checkin import AUTO_INVENTORY_SCAN_SEC, AUTO_UPDATE_SCAN_SEC, ingest_agent_telemetry  # noqa: F401 (other files take these names from here)
from lannoc_rmm_endpoint_list import export_fleet_compliance_csv, list_rmm_agents  # noqa: F401 (other files take these names from here)
from lannoc_rmm_endpoint_settings import _apply_disk_config, set_agent_capabilities, set_agent_disk_config, set_agent_location  # noqa: F401 (other files take these names from here)
from lannoc_rmm_maintenance_windows import delete_maintenance_window, list_maintenance_windows, migrate_agent_maintenance_windows, save_maintenance_window  # noqa: F401 (other files take these names from here)
from lannoc_rmm_package_tools import _SAFE_INSTALL_PKG_RE, brew_as_owner_sh, WINGET_RESOLVE_PS  # noqa: F401 (other files take these names from here)
from lannoc_rmm_registration import register_rmm_agent  # noqa: F401 (other files take these names from here)
from lannoc_app_patching import build_app_patch_script, dispatch_app_patching, set_agent_app_patch_skip  # noqa: F401 (other files take these names from here)
from lannoc_rmm_event_log import query_agent_events  # noqa: F401 (other files take these names from here)
from lannoc_rmm_file_integrity import accept_fim_baseline, run_fim_check, save_fim_paths  # noqa: F401 (other files take these names from here)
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
from lannoc_common import KeyedError, ps_literal  # noqa: F401 (other files take these names from here)
