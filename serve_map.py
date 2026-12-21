#!/usr/bin/env python3
"""
Z9 Control Center HTTP Server & Quick-Scan Daemon (Linux / Docker).

Zero external dependencies (Python 3.9+ stdlib + Linux `ping` & `ip`).
- Serves network-map.html and live topology-data.js
- Exposes POST /api/quick-scan for fast (~1-2s) MAC-bound online/offline checks
- Exposes GET /api/topology, GET /api/ping, POST /api/save-topology
- Optional background auto-scan loop via SCAN_INTERVAL_SECONDS env var

Run inside Docker with `network_mode: host` (and `NET_RAW` capability) so ARP
neighbor lookups see real LAN MAC addresses on your local subnet.
"""

from __future__ import annotations

import concurrent.futures
import datetime
import io
import ipaddress
import html
from html import escape as _html_escape  # do_GET has a local named html
import json
import mimetypes
import os
import re
import secrets
import shutil
import signal
import socket
import ssl
import subprocess
import sys

if sys.platform == "win32" and not getattr(subprocess.Popen, "_lannoc_no_window_patched", False):
    _orig_popen_init = subprocess.Popen.__init__
    _CREATE_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
    _CREATE_NEW_CONSOLE = getattr(subprocess, "CREATE_NEW_CONSOLE", 0x00000010)

    def _silent_popen_init(self, *args, **kwargs):
        cf = int(kwargs.get("creationflags") or 0)
        if not (cf & _CREATE_NEW_CONSOLE):
            kwargs["creationflags"] = cf | _CREATE_NO_WINDOW
        return _orig_popen_init(self, *args, **kwargs)

    subprocess.Popen.__init__ = _silent_popen_init  # type: ignore[method-assign]
    subprocess.Popen._lannoc_no_window_patched = True  # type: ignore[attr-defined]
import tempfile
import threading
import time
import zipfile
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
import urllib.parse
from urllib.parse import parse_qs, unquote, urlparse

# Feature modules live under modules/ (lang/ and svg/ stay at the root).
MODULE_DIRS = ("modules/core", "modules/map", "modules/iot", "modules/integrations", "modules/automation", "modules/security", "modules/rmm")
_BOOT_APP_DIR = Path(os.environ.get("APP_DIR", Path(__file__).resolve().parent))
for _mod_dir in MODULE_DIRS:
    _mod_path = str(_BOOT_APP_DIR / _mod_dir)
    if _mod_path not in sys.path:
        sys.path.insert(0, _mod_path)

try:
    from asus_client import AsusClient, AsusConfig
except ImportError:
    AsusClient = None  # type: ignore[assignment]
    AsusConfig = None  # type: ignore[assignment]

from dirigera_client import (
    DirigeraClient,
    DirigeraConfig,
    apply_dirigera_snapshot,
    remove_dirigera_map_nodes,
    validate_dirigera_host,
)
from hue_client import (
    HueClient,
    HueConfig,
    apply_hue_snapshot,
    discover_bridges as discover_hue_bridges,
    remove_hue_map_nodes,
    validate_hue_host,
)
from sagemcom_client import (
    SagemcomClient,
    SagemcomConfig,
    apply_sagemcom_snapshot,
    validate_sagemcom_host,
)
from snmp_client import (
    SnmpConfig,
    apply_snmp_snapshot,
    poll_device_snmp,
    poll_lldp_cdp_neighbors,
    validate_oid,
    validate_snmp_host,
)
from ilo_client import (
    IloClient,
    IloConfig,
    apply_ilo_snapshot,
    validate_ilo_host,
)
from swos_client import (
    SwosClient,
    SwosConfig,
    apply_swos_snapshot,
    validate_swos_host,
)
from routeros_client import (
    RouterOsClient,
    RouterOsConfig,
    apply_routeros_snapshot,
    validate_ros_host,
)
from nebula_client import (
    NebulaClient,
    NebulaConfig,
    apply_nebula_snapshot,
)
from aruba_client import (
    ArubaClient,
    ArubaConfig,
    apply_aruba_snapshot,
    validate_aruba_host,
)
from aruba_central_client import (
    ArubaCentralClient,
    ArubaCentralConfig,
    apply_aruba_central_snapshot,
    validate_central_url,
)
from homey_client import (
    HomeyClient,
    HomeyConfig,
    apply_homey_snapshot,
    remove_homey_map_nodes,
    validate_homey_host,
)
from ha_client import (
    HaConfig,
    HomeAssistantClient,
    apply_ha_snapshot,
    discover_matter_mdns,
    remove_ha_map_nodes,
    validate_ha_host,
)

from lannoc_auth import AuthManager
from lannoc_ops import (
    DIAG_PORT_SET,
    ImageStore,
    ImageValidationError,
    OpsNodeNotFoundError,
    WanLatencyMonitor,
    apply_metrics_results,
    build_digest_summary,
    build_openapi_spec,
    cloud_backup_gdrive,
    diff_golden_baseline,
    discover_ssdp_services,
    exchange_gdrive_oauth_code,
    fetch_alt_router_test,
    fetch_alt_router_sync,
    fetch_dns_guard_stats,
    fetch_docker_containers,
    fetch_nut_ups,
    fetch_vpn_peers,
    format_prometheus_metrics,
    plan_metrics_targets,
    probe_metrics_targets,
    test_gdrive_connection,
    remote_power_action,
    run_diagnostics,
    run_isp_speedtest,
    save_golden_baseline,
    fetch_speedtest_tracker,
    test_integration_connection,
)
from cert_domain_tracker import check_tracked_items
from report_mailer import (
    build_pdf_report,
    build_xml_report,
    exchange_oauth_code,
    get_oauth_url,
    send_report_email,
)
from lannoc_services import (
    ALERT_PROVIDERS,
    AlertDispatcher,
    BackupManager,
    BackupValidationError,
    HistoryStore,
    MacLookupClient,
    NodeNotFoundError,
    mask_webhook_url,
    probe_topology_services,
)
from lannoc_noc_features import (
    backup_device_config,
    cancel_deep_port_scan,
    create_guest_token,
    diff_config_backups,
    evaluate_rogue_devices,
    fetch_apc_smart_protocol,
    fetch_apcupsd_nis,
    fetch_proxmox_resources,
    fetch_snmp_bandwidth,
    fetch_snmp_ups,
    flush_latency_history,
    get_deep_port_scan_status,
    get_incidents_and_uptime,
    get_latency_history,
    get_maintenance_windows,
    get_saved_views,
    get_ups_power_mappings,
    is_in_maintenance,
    is_valid_guest_token,
    list_config_backups,
    list_guest_tokens,
    record_incident_transition,
    record_latency_sample,
    revoke_guest_token,
    save_maintenance_windows,
    save_saved_views,
    save_ups_power_mappings,
    start_deep_port_scan,
    update_rogue_mac,
)
from lannoc_vendor_clients import dispatch_vendor_probe
from lannoc_core_features import (
    analyze_dhcp_and_dns,
    analyze_firmware_eol,
    clear_syslog_traps,
    emit_test_syslog_trap,
    get_config_schedules,
    get_syslog_trap_state,
    get_vendor_configs,
    get_vendor_live_state,
    poll_all_vendor_configs,
    run_due_config_backups,
    save_config_schedules,
    save_vendor_configs,
    start_syslog_trap_listeners,
    stop_syslog_trap_listeners,
    trace_node_path,
)
from nokia_client import NokiaConfig, NokiaSwitchClient, apply_nokia_snapshot
from lannoc_core_features import (
    build_expiry_calendar,
    evaluate_due_wol_schedules,
    fetch_docker_containers,
    fetch_k8s_pods,
    fetch_truenas_apps,
    load_rack_cabinets,
    load_wol_config,
    run_iperf3_test,
    run_mesh_latency,
    save_rack_cabinets,
    save_wol_config,
)
from lannoc_core_features import (
    NetFlowCollector,
    check_github_update,
    compute_isp_sla,
    compute_vlan_and_nat_audit,
    get_vpn_overlay,
)
from lannoc_core_features import (
    compute_health_score,
    export_config_bundle,
    get_device_history,
    record_topology_changes,
    validate_and_extract_bundle,
)
from lannoc_core_features import (
    delete_incident,
    fetch_dns_blocker_stats,
    save_incident,
    sync_incidents_from_history,
)
from lannoc_core_features import (
    build_ansible_ini,
    build_ansible_inventory,
    compute_port_diff,
    fetch_ha_power_sensors,
    fetch_truenas_pools,
    load_annotations,
    load_profiles,
    save_annotations,
    save_port_baseline,
    save_profiles,
)
from lannoc_ansible import (
    fetch_bridge_status,
    get_job as get_ansible_job,
    list_jobs as list_ansible_jobs,
    list_playbooks,
    run_adhoc_action,
    run_playbook_async,
    save_playbook,
    trigger_bridge_template,
)
from rmm_client import (
    fetch_datto_rmm,
    fetch_syncro_msp,
)
from azure_client import (
    fetch_azure_overview,
    get_azure_public_config,
    save_azure_config,
    test_azure_connection,
)
from fiber_ont_client import (
    fetch_fiber_overview,
    get_fiber_public_config,
    probe_fiber_ont,
    save_fiber_config,
)
from lannoc_ops_features import (
    check_public_ip,
    fetch_aws_overview,
    fetch_cloudflare_overview,
    get_cloud_public_config,
    power_cycle_plug,
    save_cloud_config,
)
from business_mode import (
    delete_user as bm_delete_user,
    get_business_public_config,
    get_session_user as bm_get_session_user,
    get_user_prefs as bm_get_user_prefs,
    list_sessions_and_audit as bm_list_sessions_and_audit,
    list_users_and_groups as bm_list_users_and_groups,
    login_or_provision_oidc_user as bm_oidc_login_user,
    login_user as bm_login_user,
    logout_session as bm_logout_session,
    migrate_json_to_pg as bm_migrate_json_to_pg,
    pg_load_topology,
    pg_save_topology,
    revoke_session_prefix as bm_revoke_session_prefix,
    save_business_config,
    save_user_prefs as bm_save_user_prefs,
    test_pg_connection as bm_test_pg,
    upsert_group as bm_upsert_group,
    upsert_user as bm_upsert_user,
)
from lannoc_ops_features import (
    build_oidc_authorize_url,
    build_v35_digest_summary,
    complete_oidc_callback,
    fetch_vpn_mesh_peers,
    get_oidc_public_config,
    get_vpn_mesh_public_config,
    save_oidc_config,
    save_vpn_mesh_config,
)
from lannoc_git_backup import (
    diff_git_backup_commit,
    fetch_git_topology_at_sha,
    get_git_backup_config,
    maybe_schedule_auto_push,
    push_git_backup,
    save_git_backup_config,
    test_git_backup,
)
from gcp_client import (
    fetch_gcp_overview,
    get_gcp_public_config,
    save_gcp_config,
)
from lannoc_ops_features import (
    disable_user_totp,
    enable_user_totp,
    get_user_totp_status,
    is_user_totp_enabled,
    run_docker_quick_action,
    run_proxmox_quick_action,
    setup_user_totp,
    verify_user_totp_login,
)
from router_fw_client import (
    fetch_fw_status,
    get_fw_public_config,
    save_fw_config,
)
from lannoc_ops_features import (
    build_ipam_pro_summary,
    build_network_change_feed,
    export_netbox_csv,
    generate_agent_script,
    get_alert_routing_config,
    import_netbox_csv,
    ingest_agent_report,
    list_remote_agents,
    run_ping_matrix,
    save_alert_routing_config,
    send_routed_alert,
)
from lannoc_ops_features import (
    apply_discovered_links,
    build_port_matrix,
    build_routing_tunnels_overview,
    build_status_page_data,
    discover_lldp_cdp_links,
    fetch_uptime_kuma,
    get_status_page_config,
    list_and_diff_configs,
    render_status_page_html,
    save_manual_config_snapshot,
    save_status_page_config,
)
from lannoc_self_update import (
    check_latest_release,
    get_update_config,
    perform_self_update,
    save_update_config,
)
from lannoc_ops_features import (
    add_maintenance_window,
    build_health_advisor,
    delete_maintenance_window,
    delete_self_heal_rule,
    execute_self_heal_rule,
    due_self_heal_rules,
    export_assets_csv,
    list_assets,
    list_maintenance_windows,
    list_self_heal_rules,
    plan_cidr_subnets,
    render_executive_report_html,
    run_split_dns_check,
    save_self_heal_rule,
    simulate_power_outage,
    update_node_asset,
)
from lannoc_automation import (
    build_backup_audit,
    build_power_cost_summary,
    delete_boot_sequence,
    delete_console_script,
    delete_flow,
    delete_ssh_key,
    execute_flow,
    generate_ssh_key,
    import_ssh_key,
    list_boot_sequences,
    list_flows,
    list_saved_scripts,
    list_ssh_keys,
    run_boot_sequence,
    run_remote_script,
    save_boot_sequence,
    save_console_script,
    save_flow,
    send_wol_magic_packet,
)
from lannoc_visibility import (
    add_incident_entry,
    approve_arp_baseline,
    build_docker_port_map,
    check_arp_dhcp_guard,
    diff_timetravel_snapshot,
    ignore_discovery_item,
    list_discovery_inbox,
    list_runbooks_and_incidents,
    list_speed_history,
    list_timetravel_snapshots,
    resolve_incident_entry,
    run_speedtest_now,
    save_device_runbook,
    save_ssl_watch_targets,
    scan_ssl_watchtower,
    trace_visual_path,
)
from lannoc_automation import (
    delete_riser,
    ensure_flow_webhook,
    get_push_config,
    get_quick_actions_snapshot,
    get_secrets_config,
    list_flow_webhooks,
    delete_flow_webhook,
    list_risers,
    push_alert_event,
    save_push_config,
    save_riser,
    save_secrets_config,
    set_flow_webhook_enabled,
    test_secret_ref,
    trigger_flow_webhook,
)
from lannoc_visibility import (
    approve_config_baseline,
    build_compliance_audit_pack_zip,
    check_public_net_intel,
    get_config_drift_status,
    run_config_drift_check,
    simulate_chaos_failover,
)
from lannoc_visibility import (
    build_cable_book_labels_html,
    chat_ai_copilot,
    ai_complete,
    delete_cable_entry,
    delete_fw_rule,
    delete_proxy_route,
    delete_shutdown_seq,
    delete_watchdog,
    get_ai_config,
    get_fw_matrix,
    import_proxy_routes,
    list_ai_models,
    list_cable_book,
    list_proxy_routes,
    list_shutdown_seqs,
    list_watchdogs,
    probe_proxy_routes,
    run_shutdown_seq,
    run_watchdogs,
    save_ai_config,
    save_cable_entry,
    save_fw_rule,
    save_proxy_route,
    save_shutdown_seq,
    save_watchdog,
    seed_fw_matrix,
)
from lannoc_visibility import (
    auto_discover_cameras,
    clear_canary_hits,
    configure_canary,
    delete_camera,
    delete_change_request,
    delete_fed_site,
    delete_ping_target,
    delete_smart_disk,
    fetch_camera_snapshot,
    get_blame_meter,
    get_canary_status,
    get_ipv6_visualizer,
    get_poe_planner,
    list_cameras,
    list_change_requests,
    list_fed_sites,
    list_ping_matrix,
    list_smart_disks,
    poll_fed_sites,
    run_ping_matrix,
    save_camera,
    save_change_request,
    save_fed_site,
    save_ipv6_config,
    save_ping_target,
    save_poe_switch,
    save_smart_disk,
    scan_cve_radar,
)
from lannoc_guest_wifi import (
    build_guest_wifi_poster_html,
    get_guest_wifi_config,
    record_guest_wifi_delivery,
    rotate_guest_wifi,
    save_guest_wifi_config,
)
from lannoc_guest_wifi import (
    build_guest_wifi_infoscreen_html,
    build_guest_wifi_poster_pdf,
    build_guest_wifi_qr_png,
    build_guest_wifi_qr_svg,
    print_guest_wifi_poster,
    push_guest_wifi_ftp,
    start_guest_wifi_scheduler,
)
from lannoc_telemetry import (
    analyze_rack_redundancy,
    build_backup_bundle_zip,
    build_isp_evidence_pack_csv,
    build_isp_evidence_pack_html,
    capture_isp_evidence_probe,
    delete_rack_env_sensor,
    execute_switch_port_action,
    get_cloud_backup_config,
    get_isp_sla_config,
    get_netflow_matrix,
    get_rack_env_sensors,
    ingest_netflow_sample,
    list_switch_port_actions,
    poll_rack_env_sensors,
    run_gdrive_backup,
    run_truenas_backup,
    save_cloud_backup_config,
    save_isp_sla_config,
    save_rack_env_sensor,
    start_cloud_backup_scheduler,
    start_netflow_collector,
    stop_netflow_collector,
)
from lannoc_msp import (
    acquire_device_lock,
    delete_remote_edge_peer,
    delete_warroom_note,
    get_remote_edge_peers,
    get_warroom_state,
    list_plugins,
    open_or_update_warroom,
    pin_warroom_note,
    release_device_lock,
    reload_plugins,
    run_plugin_action,
    save_remote_edge_peer,
    scaffold_sample_plugin,
    toggle_plugin,
)
from lannoc_automation import list_flow_history, list_flow_templates
from lannoc_msp import (
    create_ticket,
    get_branding_config,
    get_itglue_config,
    get_itglue_links,
    get_ticketing_config,
    list_tickets,
    read_branding_logo,
    reset_branding_config,
    resolve_ticket,
    save_branding_config,
    save_itglue_config,
    save_ticketing_config,
    sync_itglue,
    test_itglue_connection,
    test_ticketing_connection,
)
from lannoc_visibility import (
    generate_postmortem,
    get_audio_config,
    get_cmdb_config,
    get_presence_dashboard,
    get_spot_price_config,
    get_spot_price_summary,
    list_postmortems,
    run_crypto_audit,
    save_audio_config,
    save_cmdb_config,
    save_presence_member,
    save_spot_price_config,
    scan_wifi_radar,
    sync_cmdb,
    test_cmdb_connection,
    toggle_presence_pause,
)
from lannoc_automation import (
    build_status_page_html,
    build_tco_forecast,
    decide_approval,
    evaluate_scheduled_flows,
    get_jsm_assets_config,
    get_scheduler_config,
    get_syslog_rules,
    list_approvals,
    list_quarantined,
    list_workspaces,
    quarantine_host,
    run_dr_backup_drill,
    save_jsm_assets_config,
    save_scheduler_config,
    save_syslog_rule,
    save_workspace,
    start_flow_scheduler,
    sync_jsm_assets,
    test_jsm_assets_connection,
)
from lannoc_automation import (
    ai_explain_diff_or_cve,
    ai_fuzzy_match_import,
    ai_nl_map_query,
    draft_ai_incident_report,
    generate_ai_exec_summary,
    generate_flow_from_prompt,
    get_v51_ai_options,
    save_v51_ai_options,
    set_v51_data_dir,
)
from lannoc_msp import (
    apply_netbrain_suggestion,
    authenticate_probe,
    create_enrollment_token as create_probe_enrollment_token,
    get_netbrain_config,
    import_probe_hosts,
    ingest_probe_report,
    list_probes,
    register_probe,
    revoke_probe,
    update_probe,
    run_netbrain_analysis,
    save_netbrain_config,
)
from lannoc_telemetry import (
    build_enterprise_demo_topology,
    generate_replay_clip_svg,
    get_multi_wan_config,
    probe_multi_wan,
    save_multi_wan_config,
)
from lannoc_msp import (
    accept_config_baseline,
    build_status_page_payload,
    correlate_root_cause,
    create_ticket,
    delete_report_schedule,
    delete_status_page,
    delete_ticket,
    generate_report,
    get_config_diff,
    get_ha_config,
    get_ui_visibility,
    handle_psa_inbound_webhook,
    list_config_backups,
    list_report_schedules,
    due_report_schedules,
    get_report_schedule,
    mark_report_schedule_run,
    list_status_pages,
    list_tickets,
    probe_ha_peers,
    render_status_page_html,
    save_config_snapshot,
    save_ha_config,
    save_psa_config,
    save_report_schedule,
    save_status_page,
    save_ui_visibility,
    update_ticket,
)
from checkmk_client import (
    acknowledge_checkmk_problem,
    fetch_checkmk_summary,
    schedule_checkmk_downtime,
    test_checkmk_connection,
)
from lannoc_rmm_routes import handle_v59_v60_get, handle_v59_v60_post
from lannoc_tls import (
    DEFAULT_HTTPS_PORT,
    TlsServerManager,
    run_tls_preflight,
)
import lannoc_session_log
import lannoc_status_history
import lannoc_file_relay
import lannoc_ops as _opsf  # noqa: E402  (see the note below)
import lannoc_noc_features as _nocf  # noqa: E402
import lannoc_ops_features as _v38f  # noqa: E402
import lannoc_ops_features as _v40f  # noqa: E402
import lannoc_msp as _v48f  # noqa: E402
# ^ Several feature modules export the same function name (run_ping_matrix, list_maintenance_windows,
#   delete_maintenance_window, fetch_docker_containers, list_config_backups, create_ticket, list_tickets).
#   The routes of the older module call it through these handles; a test checks no other clash appears.
from lannoc_rmm_agent import (
    authenticate_rmm_agent,
    set_agent_location,
    known_rmm_sites,
    check_rmm_permission,
    clear_command_history,
    request_force_agent_update,
    clear_agent_alert,
    collect_agent_inventory_and_health,
    request_agent_report,
    uninstall_agent_app,
    set_agent_app_patch_skip,
    list_agent_upcoming_runs,
    collect_agent_processes,
    delete_customer,
    delete_log_alert_rule,
    delete_maintenance_window,
    delete_onboarding_rule,
    delete_user_group,
    export_fleet_compliance_csv,
    install_agent_updates,
    issue_step_up_token,
    list_customers,
    list_log_alert_rules,
    list_maintenance_windows,
    list_onboarding_rules,
    list_user_groups,
    rd_agent_sync,
    rd_operator_input,
    rd_operator_poll,
    start_pty_session,
    install_python_on_mac,
    pty_operator_input,
    pty_agent_sync,
    pty_operator_poll,
    stop_pty_session,
    relay_wol_via_agent,
    reveal_escrow_recovery_key,
    run_agent_service_or_kill,
    run_custom_log_scan_all,
    evaluate_due_log_file_scans,
    save_customer,
    save_log_alert_rule,
    save_maintenance_window,
    save_onboarding_rule,
    save_user_group,
    scan_agent_updates,
    set_agent_blocked_update,
    set_agent_rd_consent,
    start_rd_session,
    stop_rd_session,
    verify_step_up_token,
    create_enrollment_token,
    list_agent_command_history,
    queue_agent_reboot,
    wait_for_agent_work,
    resolve_rmm_group_for_user,
    rmm_group_customer_scope,
    RMM_UNAUTHENTICATED,
    set_group_signin_groups,
    delete_asset_group,
    delete_custom_script,
    delete_rmm_schedule,
    dispatch_signed_command,
    dispatch_to_target,
    evaluate_due_rmm_schedules,
    fetch_github_agent_release,
    generate_linux_installer_sh,
    generate_linux_python_installer_sh,
    generate_macos_installer_sh,
    generate_windows_installer_ps1,
    get_update_policy,
    handle_script_callback,
    ingest_agent_telemetry,
    retry_pending_onboarding,
    list_asset_groups,
    list_rmm_agents,
    list_rmm_schedules,
    list_script_library,
    query_agent_events,
    read_rmm_audit,
    register_rmm_agent,
    revoke_rmm_agent,
    run_rmm_schedule_now,
    save_asset_group,
    save_custom_script,
    save_rmm_schedule,
    save_update_policy,
    set_agent_capabilities,
    set_agent_disk_config,
    submit_command_result,
)

_tls_manager: TlsServerManager | None = None


def _get_tls_manager() -> TlsServerManager:
    global _tls_manager
    if _tls_manager is None:
        _tls_manager = TlsServerManager(
            data_dir=DATA_DIR,
            handler_cls=LanMapHandler,
            bind_host=HOST,
            http_port=PORT,
            log_fn=log,
        )
    return _tls_manager

APP_DIR = Path(os.environ.get("APP_DIR", Path(__file__).resolve().parent))
import lannoc_rmm_agent as _rmm_agent_mod  # noqa: E402  (module handle for PY_AGENT_PATH)

_rmm_agent_mod.PY_AGENT_PATH = APP_DIR / "modules" / "rmm" / "lannoc-rmm-agent.py"
APP_VERSION = "5.23.1"


def _detect_build_meta() -> tuple[str, str]:
    branch = str(os.environ.get("LANNOC_BUILD_BRANCH") or "").strip()
    sha = str(os.environ.get("LANNOC_BUILD_SHA") or "").strip()[:7]
    if not branch or not sha:
        try:
            if not branch:
                cp = subprocess.run(["git", "rev-parse", "--abbrev-ref", "HEAD"], cwd=str(APP_DIR), capture_output=True, text=True, timeout=2)
                if cp.returncode == 0:
                    branch = cp.stdout.strip()
            if not sha:
                cp2 = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=str(APP_DIR), capture_output=True, text=True, timeout=2)
                if cp2.returncode == 0:
                    sha = cp2.stdout.strip()[:7]
        except Exception:
            pass
    return branch, sha


APP_BUILD_BRANCH, APP_BUILD_SHA = _detect_build_meta()
_presence_lock = threading.Lock()
_presence_clients: dict[str, dict[str, Any]] = {}
_bm_last_update_event: dict[str, Any] = {"pgVersion": 0, "updatedBy": "", "ts": 0.0}
_netflow = NetFlowCollector()
DATA_DIR = Path(os.environ.get("DATA_DIR", APP_DIR))
TOPOLOGY_PATH = Path(os.environ.get("TOPOLOGY_PATH", DATA_DIR / "topology.json"))
SETTINGS_PATH = Path(os.environ.get("SETTINGS_PATH", DATA_DIR / "settings.json"))
SEED_TOPOLOGY_PATH = APP_DIR / "topology.seed.json"
# Synthetic demo data (the demo map now, interactive feature demos later). Never real networks.
DEMO_DIR = APP_DIR / "modules" / "demo"
DEMO_TOPOLOGY_PATH = DEMO_DIR / "demo-topology.json"
HOST = os.environ.get("HOST", "0.0.0.0")
PORT = int(os.environ.get("PORT", "8765"))
PING_TIMEOUT_SEC = int(os.environ.get("PING_TIMEOUT_SEC", "1"))
PING_WORKERS = int(os.environ.get("PING_WORKERS", "64"))
SCAN_INTERVAL_SECONDS = int(os.environ.get("SCAN_INTERVAL_SECONDS", "0"))
SUBNET_OVERRIDE = os.environ.get("SUBNET", "").strip()

MAC_RE = re.compile(r"^([0-9A-F]{2}:){5}[0-9A-F]{2}$")
RTT_RE = re.compile(r"time[=<]([0-9.]+)\s*ms", re.IGNORECASE)

# Compact offline OUI vendor prefix table for new-device identification
OUI_MAP: dict[str, str] = {
    "08:BF:B8": "ASUS", "10:7C:61": "ASUS", "7C:10:C9": "ASUS", "04:92:26": "ASUS",
    "04:D4:C4": "ASUS", "2C:FD:A1": "ASUS", "38:D5:47": "ASUS", "AC:9E:17": "ASUS",
    "B0:6E:BF": "ASUS", "F0:2F:74": "ASUS", "A0:AD:9F": "ASUSTek",
    "40:ED:00": "TP-Link", "50:C7:BF": "TP-Link", "60:32:B1": "TP-Link", "B0:BE:76": "TP-Link",
    "18:E8:29": "Ubiquiti", "74:83:C2": "Ubiquiti", "FC:EC:DA": "Ubiquiti",
    "B8:27:EB": "Raspberry Pi", "DC:A6:32": "Raspberry Pi", "E4:5F:01": "Raspberry Pi",
    "D8:3A:DD": "Raspberry Pi", "2C:CF:67": "Raspberry Pi", "28:CD:C1": "Raspberry Pi",
    "18:B4:30": "Google Nest", "64:16:66": "Google Nest", "F4:F5:D8": "Google",
    "1C:53:F9": "Google", "1C:F2:9A": "Google", "38:8B:59": "Google", "54:60:09": "Google",
    "00:1C:B3": "Apple", "2C:F0:EE": "Apple", "3C:15:C2": "Apple", "A4:83:E7": "Apple",
    "DC:A9:04": "Apple", "F0:18:98": "Apple", "F4:5C:89": "Apple",
    "04:B9:E3": "Samsung", "70:2A:D5": "Samsung", "C8:12:0B": "Samsung", "D0:C2:4E": "Samsung",
    "00:E4:21": "Sony", "3C:38:F4": "Sony", "E0:F6:B5": "Nintendo",
    "80:7D:3A": "Espressif (IoT)", "BC:DD:C2": "Espressif (IoT)", "24:0A:C4": "Espressif (IoT)",
    "CC:7B:5C": "Espressif / Prusa", "88:49:2D": "Bilian / Prusa",
    "D8:A0:11": "WiZ / Espressif", "D8:1F:12": "Tuya Smart", "A0:92:08": "Tuya Smart",
    "FC:67:1F": "Tuya / Nedis", "68:EC:8A": "IKEA", "B0:4A:39": "Roborock",
    "C8:FF:77": "Dyson", "98:17:3C": "Govee", "00:55:DA": "Nanoleaf",
    "38:B4:D3": "BSH Home Connect", "FC:DD:55": "Toshiba", "B4:10:7B": "Airthings",
    "00:18:DD": "Silicondust", "00:A0:98": "NetApp / TrueNAS VM", "1C:86:0B": "HP",
    "00:E0:4C": "Realtek", "8C:A6:82": "XikeStor (10GbE)", "80:6D:97": "Intel",
    "98:BD:80": "Intel", "44:A3:BB": "Intel", "18:26:49": "Intel",
    "88:C9:B3": "PC / NIC", "98:CD:AC": "Shelly", "E8:68:E7": "Shelly",
    "00:17:88": "Philips Hue", "EC:B5:FA": "Philips Hue",
}

_scan_lock = threading.Lock()
_settings_lock = threading.Lock()
_rack_env_last_poll: float = 0.0
_nokia_sros_last_poll: float = 0.0


def _nokia_cfg_from(nc: dict[str, Any], body: dict[str, Any] | None = None) -> "NokiaConfig":
    body = body or {}
    mode = str(body.get("mode") or nc.get("mode") or "nsp").strip().lower()
    return NokiaConfig(
        enabled=True,
        mode=mode,
        host=str(body.get("host") or nc.get("host") or "").strip(),
        port=_parse_port(body.get("port") or nc.get("port"), 161 if mode == "sros" else 443),
        https=(body.get("https") if "https" in body else nc.get("https", True)) is not False,
        verify_ssl=bool(body.get("verifySsl", nc.get("verifySsl", False))),
        username=str(body.get("username") or nc.get("username") or "").strip(),
        password=str(body.get("password") or nc.get("password") or "").strip(),
        bearer_token=str(body.get("bearerToken") or nc.get("bearerToken") or "").strip(),
        community=str(body.get("community") or nc.get("community") or "").strip(),
        snmp_version=str(body.get("snmpVersion") or nc.get("snmpVersion") or "v2c").strip().lower(),
        timetra=(body.get("timetra") if "timetra" in body else nc.get("timetra", True)) is not False,
    )


def _nokia_record_sros(saved: dict[str, Any], polls: list[dict[str, Any]]) -> int:
    """Store SR OS service polls, alert on state changes. Returns the number of changes."""
    from nokia_sros_mib import record_poll
    events: list[dict[str, Any]] = []
    for d in polls:
        if not isinstance(d, dict) or d.get("error") or not d.get("host"):
            continue
        events += record_poll(DATA_DIR, str(d["host"]), str(d.get("name") or d["host"]), d)
    nc = saved.get("nokia") if isinstance(saved.get("nokia"), dict) else {}
    if events and nc.get("alertOnChange", True) is not False:
        bad = [e for e in events if e.get("severity") == "critical"]
        title = f"Nokia SR OS: {len(bad)} down, {len(events) - len(bad)} other change(s)" if bad else f"Nokia SR OS: {len(events)} change(s)"
        lines = [e["summary"] for e in (bad + [e for e in events if e not in bad])[:25]]
        if len(events) > 25:
            lines.append(f"… and {len(events) - 25} more")
        try:
            send_routed_alert(saved, title, "\n".join(lines), severity="critical" if bad else "info")
        except Exception as exc:
            log(f"Nokia SR OS alert failed: {exc}")
    return len(events)
_live_cache_lock = threading.Lock()
_live_fetch_lock = threading.Lock()
_stop_event = threading.Event()
_scan_wake_event = threading.Event()
_ops_wake_event = threading.Event()
_scan_interval: int = max(0, SCAN_INTERVAL_SECONDS)
_live_poll_seconds: int = 3
_auto_backup_hours: int = 0
_wan_monitor_enabled: bool = True
_last_auto_backup_ts: float = 0.0
_live_cache_ts: float = 0.0
_live_cache_payload: dict[str, Any] | None = None
_last_new_macs: list[dict[str, Any]] = []
_asus = AsusClient(AsusConfig.from_env()) if AsusClient and AsusConfig else None
_last_asus_status: dict[str, Any] = {
    "configured": bool(_asus and _asus.is_configured),
    "host": _asus.cfg.host if _asus else "",
    "autoRoam": bool(_asus and _asus.cfg.auto_roam),
    "connected": False,
    "lastSyncAt": None,
    "lastError": None,
    "router": None,
}
_dirigera = DirigeraClient(DirigeraConfig.from_env())
_last_dirigera_status: dict[str, Any] = {
    "configured": bool(_dirigera.is_configured),
    "connected": False,
    "lastSyncAt": None,
    "lastError": None,
    "hubName": "",
    "firmwareVersion": "",
    "totalDevices": 0,
    "reachableDevices": 0,
}
_hue = HueClient(HueConfig.from_env())
_last_hue_status: dict[str, Any] = {
    "configured": bool(_hue.is_configured),
    "connected": False,
    "lastSyncAt": None,
    "lastError": None,
    "hubName": "",
    "firmwareVersion": "",
    "totalDevices": 0,
    "reachableDevices": 0,
}
_sagemcom = SagemcomClient(SagemcomConfig.from_env())
_last_sagemcom_status: dict[str, Any] = {
    "configured": bool(_sagemcom.is_configured),
    "connected": False,
    "lastSyncAt": None,
    "lastError": None,
    "model": "",
    "firmwareVersion": "",
    "dsCount": 0,
    "usCount": 0,
}
_snmp_cfg = SnmpConfig.from_env()
_last_snmp_status: dict[str, Any] = {
    "enabled": bool(_snmp_cfg.enabled),
    "lastSyncAt": None,
    "lastError": None,
    "polledDevices": 0,
}
_ilo = IloClient(IloConfig.from_env())
_last_ilo_status: dict[str, Any] = {
    "configured": bool(_ilo.is_configured),
    "connected": False,
    "lastSyncAt": None,
    "lastError": None,
    "model": "",
    "iloVersion": "",
    "health": "",
}
_swos = SwosClient(SwosConfig.from_env())
_swos_switches: list[dict[str, Any]] = []
_last_swos_status: dict[str, Any] = {
    "configured": bool(_swos.is_configured),
    "connected": False,
    "lastSyncAt": None,
    "lastError": None,
    "board": "",
    "version": "",
    "upCount": 0,
    "portCount": 0,
}
_routeros = RouterOsClient(RouterOsConfig.from_env())
_routeros_devices: list[dict[str, Any]] = []
_last_routeros_status: dict[str, Any] = {"configured": False, "connected": False, "lastSyncAt": None, "lastError": None, "syncedCount": 0}
_nebula = NebulaClient(NebulaConfig.from_env())
_last_nebula_status: dict[str, Any] = {"configured": bool(_nebula.is_configured), "connected": False, "lastSyncAt": None, "lastError": None, "deviceCount": 0}
_aruba = ArubaClient(ArubaConfig.from_env())
_aruba_switches: list[dict[str, Any]] = []
_last_aruba_status: dict[str, Any] = {"configured": False, "connected": False, "lastSyncAt": None, "lastError": None, "syncedCount": 0}
_aruba_central = ArubaCentralClient(ArubaCentralConfig.from_env())
_last_aruba_central_status: dict[str, Any] = {"configured": bool(_aruba_central.is_configured), "connected": False, "lastSyncAt": None, "lastError": None, "apCount": 0}
_homey = HomeyClient(HomeyConfig.from_env())
_last_homey_status: dict[str, Any] = {"configured": bool(_homey.is_configured), "connected": False, "lastSyncAt": None, "lastError": None, "deviceCount": 0}
_ha = HomeAssistantClient(HaConfig())
_last_ha_status: dict[str, Any] = {
    "configured": False,
    "connected": False,
    "lastSyncAt": None,
    "lastError": None,
    "locationName": "",
    "version": "",
    "climateCount": 0,
}

ADMIN_PROTECTED_POST_PATHS = frozenset({
    "/api/save-topology",
    # Scans and probes that rewrite topology.json or reach any IP the caller names:
    "/api/quick-scan",
    "/api/service-check",
    "/api/node-metrics",
    "/api/discover-services",
    "/api/diagnostics",
    "/api/v45/ai/chat",
    "/api/ups-status",
    # Were reachable without the Admin PIN (guest tokens, onboarding reset, CA, pcap, app patching, ...):
    "/api/v59/agent-probe/ingest",
    "/api/v59/usb/event",
    "/api/v61/home-view",
    "/api/v61/msp-billing/rates",
    "/api/v61/green-energy/save",
    "/api/v61/green-energy/delete",
    "/api/v61/green-energy/run",
    "/api/v61/airgap/import-audit",
    "/api/v62/pcap/start",
    "/api/v62/ca/init",
    "/api/v62/ca/issue",
    "/api/v62/ca/revoke",
    "/api/v62/app-patching/policy",
    "/api/v62/app-patching/run",
    "/api/v62/wan-trace/run",
    "/api/v62/bufferbloat/record",
    "/api/noc/guest-tokens",
    "/api/noc/maintenance",
    "/api/noc/ups-mappings",
    "/api/noc/ups-probe",
    "/api/noc/vendor-configs",
    "/api/noc/vendor-probe",
    "/api/noc/vendor-poll",
    "/api/noc/syslog",
    "/api/noc/rogue",
    "/api/noc/proxmox",
    "/api/noc/deep-ports",
    "/api/noc/snmp-bandwidth",
    "/api/dns-guard",
    "/api/v40/dns-studio",
    "/api/onboarding/complete",
    "/api/alerts/digest",
    "/api/mac-enrich",
    "/api/asus-sync",
    "/api/asus-test",
    "/api/docker-containers",
    "/api/isp-speedtest",
    "/api/v24/perf/iperf3",
    "/api/v24/perf/mesh-ping",
    # v63 routes (golden templates, honeypot, mesh, dashboards, alert correlation, RMM merge/AI script):
    "/api/v63/replays/record",
    "/api/v63/golden-templates/save",
    "/api/v63/golden-templates/delete",
    "/api/v63/golden-templates/remediate",
    "/api/v63/mesh/peer/save",
    "/api/v63/mesh/peer/delete",
    "/api/v63/dashboards/save",
    "/api/v63/dashboards/delete",
    "/api/v63/alert-correlation/config",
    "/api/v63/alert-correlation/evaluate",
    "/api/v63/rmm/merge",
    "/api/v63/rmm/unmerge",
    "/api/v63/msp/contract",
    "/api/v63/ha/sync-snapshot",
    "/api/v63/honeypot/config",
    "/api/v63/honeypot/alert",
    "/api/v63/rmm/ai-script",
    "/api/settings",
    "/api/wol",
    "/api/backups",
    "/api/backups/restore",
    "/api/backups/offsite-config",
    "/api/backups/offsite-sync",
    "/api/import-bundle",
    "/api/images",
    "/api/images/delete",
    "/api/alerts/test",
    "/api/alerts/ack",
    "/api/domains-certs",
    "/api/domains-certs/check",
    "/api/reports/settings",
    "/api/reports/send",
    "/api/mac-cache/clear",
    "/api/onboarding/reset",
    "/api/v24/nokia/save",
    "/api/v24/nokia/test",
    "/api/v24/nokia/sync",
    "/api/integrations/test",
    "/api/noc/config-backups",
    "/api/noc/config-schedules",
    "/api/noc/saved-views",
    "/api/v24/containers/config",
    "/api/v24/racks",
    "/api/v24/wol-automation",
    "/api/v24/wol-automation/wake-group",
    "/api/v25/vpn/config",
    "/api/v25/isp-sla/config",
    "/api/v25/netflow/config",
    "/api/v25/runbook",
    "/api/v26/bundle/import",
    "/api/v28/dns-blocker/config",
    "/api/v28/incidents",
    "/api/v28/incidents/delete",
    "/api/v29/annotations",
    "/api/v29/port-baseline",
    "/api/v29/profiles",
    "/api/v30/ansible/playbooks",
    "/api/v30/ansible/run",
    "/api/v30/ansible/adhoc",
    "/api/v30/ansible/node-vars",
    "/api/v30/ansible/bridge/config",
    "/api/v30/ansible/bridge/trigger",
    "/api/v30/rmm/config",
    "/api/v31/azure/config",
    "/api/v31/azure/test",
    "/api/v32/fiber/config",
    "/api/v32/fiber/test",
    "/api/v33/cloud/config",
    "/api/v33/power-cycle",
    "/api/v34/business/config",
    "/api/v34/business/test",
    "/api/v34/business/migrate",
    "/api/v34/business/users",
    "/api/v34/business/users/delete",
    "/api/v34/business/groups",
    "/api/v34/business/sessions/revoke",
    "/api/v35/oidc/config",
    "/api/v35/vpn-mesh/config",
    "/api/v36/git-backup/config",
    "/api/v36/git-backup/test",
    "/api/v36/git-backup/push",
    "/api/v36/git-backup/diff",
    "/api/v36/git-backup/restore",
    "/api/v37/gcp/config",
    "/api/v37/gcp/test",
    "/api/v37/totp/setup",
    "/api/v37/totp/enable",
    "/api/v37/totp/disable",
    "/api/v37/quick-action",
    "/api/v37/security/require-login",
    "/api/v38/alerts/routing",
    "/api/v38/alerts/test-channel",
    "/api/v38/ipam/import-csv",
    "/api/v38/fw/config",
    "/api/v38/fw/test",
    "/api/v39/lldp/apply",
    "/api/v39/status-page/config",
    "/api/v39/config-snapshot",
    "/api/v39/update/config",
    "/api/v39/update/apply",
    "/api/v40/maintenance",
    "/api/v40/maintenance/delete",
    "/api/v40/assets/save",
    "/api/v40/self-heal",
    "/api/v40/self-heal/delete",
    "/api/v40/self-heal/run",
    "/api/v41/ssh-keys/generate",
    "/api/v41/ssh-keys/import",
    "/api/v41/ssh-keys/delete",
    "/api/v41/console/run",
    "/api/v41/scripts",
    "/api/v41/scripts/delete",
    "/api/v41/flows",
    "/api/v41/flows/delete",
    "/api/v41/flows/run",
    "/api/v41/wol/send",
    "/api/v41/boot-seq",
    "/api/v41/boot-seq/delete",
    "/api/v41/boot-seq/run",
    "/api/v41/power-cost/rate",
    "/api/v41/power/cost",
    "/api/v42/ssl/targets",
    "/api/v42/arp-guard/approve",
    "/api/v42/speedtest/run",
    "/api/v42/path-trace",
    "/api/v42/inbox/ignore",
    "/api/v42/runbooks/save",
    "/api/v42/incidents/add",
    "/api/v42/incidents/resolve",
    "/api/v43/flow-webhooks/rotate",
    "/api/v43/flow-webhooks/toggle",
    "/api/v43/flow-webhooks/delete",
    "/api/v43/secrets/config",
    "/api/v43/secrets/test",
    "/api/v43/risers",
    "/api/v43/risers/delete",
    "/api/v43/push/config",
    "/api/v43/push/test",
    "/api/v44/chaos/simulate",
    "/api/v44/config-drift/check",
    "/api/v44/config-drift/approve",
    "/api/v45/proxy-routes",
    "/api/v45/proxy-routes/delete",
    "/api/v45/proxy-routes/probe",
    "/api/v45/proxy-routes/import",
    "/api/v45/shutdown-seqs",
    "/api/v45/shutdown-seqs/delete",
    "/api/v45/shutdown-seqs/run",
    "/api/v45/watchdogs",
    "/api/v45/watchdogs/delete",
    "/api/v45/watchdogs/run",
    "/api/v45/cable-book",
    "/api/v45/cable-book/delete",
    "/api/v45/ai/config",
    "/api/v45/ai/models",
    "/api/v45/fw-matrix",
    "/api/v45/fw-matrix/delete",
    "/api/v45/fw-matrix/seed",
    "/api/v46/canary/config",
    "/api/v46/canary/clear",
    "/api/v46/federation/sites",
    "/api/v46/federation/delete",
    "/api/v46/federation/poll",
    "/api/v46/cameras",
    "/api/v46/cameras/delete",
    "/api/v46/cameras/discover",
    "/api/v46/smart",
    "/api/v46/smart/delete",
    "/api/v46/ipv6",
    "/api/v46/changes",
    "/api/v46/changes/delete",
    "/api/v46/ping-matrix",
    "/api/v46/ping-matrix/delete",
    "/api/v46/ping-matrix/run",
    "/api/v46/poe-planner",
    "/api/v47/guest-wifi",
    "/api/v47/guest-wifi/rotate",
    "/api/v47/guest-wifi/print",
    "/api/v47/guest-wifi/ftp-push",
    "/api/v48/branding",
    "/api/v48/branding/reset",
    "/api/v48/ticketing/config",
    "/api/v48/ticketing/test",
    "/api/v48/ticketing/create",
    "/api/v48/ticketing/resolve",
    "/api/v48/itglue/config",
    "/api/v48/itglue/test",
    "/api/v48/itglue/sync",
    "/api/v49/presence/members",
    "/api/v49/presence/pause",
    "/api/v49/spot-price/config",
    "/api/v49/cmdb/config",
    "/api/v49/cmdb/test",
    "/api/v49/cmdb/sync",
    "/api/v49/postmortem/generate",
    "/api/v49/audio/config",
    "/api/v50/scheduler/config",
    "/api/v50/scheduler/evaluate",
    "/api/v50/approvals/decide",
    "/api/v50/jsm-assets/config",
    "/api/v50/jsm-assets/test",
    "/api/v50/jsm-assets/sync",
    "/api/v50/workspaces",
    "/api/v50/quarantine",
    "/api/v50/syslog-rules",
    "/api/v50/dr-drill",
    "/api/v50/prusa/job-action",
    "/api/v50/prusa/upload",
    "/api/v50/prusa/start-print",
    "/api/v52/netflow/start",
    "/api/v52/netflow/stop",
    "/api/v52/netflow/ingest",
    "/api/v52/switch/port-action",
    "/api/v52/rack-env",
    "/api/v52/rack-env/delete",
    "/api/v52/rack-env/poll",
    "/api/v52/isp-sla",
    "/api/v52/isp-sla/probe",
    "/api/v52/cloud-backup/config",
    "/api/v52/cloud-backup/run-truenas",
    "/api/v52/cloud-backup/run-gdrive",
    "/api/v53/plugins/reload",
    "/api/v53/plugins/toggle",
    "/api/v53/plugins/run",
    "/api/v53/plugins/scaffold",
    "/api/v53/warroom/incident",
    "/api/v53/warroom/note",
    "/api/v53/warroom/note/delete",
    "/api/v53/warroom/lock",
    "/api/v53/warroom/unlock",
    "/api/v53/remote-edge",
    "/api/v53/remote-edge/delete",
    "/api/v51/ai/options",
    "/api/v51/ai/build-flow",
    "/api/v52/probe/enroll-token",
    "/api/v52/probe/import",
    "/api/v52/probe/revoke",
    "/api/v52/probe/update",
    "/api/v52/netbrain/config",
    "/api/v52/netbrain/apply",
    "/api/v51/ai/exec-summary",
    "/api/v51/ai/incident-report",
    "/api/v51/ai/fuzzy-match",
    "/api/v51/ai/explain",
    "/api/v51/ai/map-query",
    "/api/dirigera/pair/start",
    "/api/dirigera/pair/complete",
    "/api/dirigera/test",
    "/api/dirigera/sync",
    "/api/dirigera/clear-nodes",
    "/api/hue/discover",
    "/api/hue/pair",
    "/api/hue/test",
    "/api/hue/sync",
    "/api/hue/clear-nodes",
    "/api/sagemcom/test",
    "/api/sagemcom/sync",
    "/api/snmp/test",
    "/api/snmp/sync",
    "/api/lldp/discover",
    "/api/ilo/test",
    "/api/ilo/sync",
    "/api/swos/test",
    "/api/swos/sync",
    "/api/routeros/test",
    "/api/routeros/sync",
    "/api/nebula/test",
    "/api/nebula/sync",
    "/api/aruba/test",
    "/api/aruba/sync",
    "/api/aruba-central/test",
    "/api/aruba-central/sync",
    "/api/homey/test",
    "/api/homey/sync",
    "/api/homey/clear-nodes",
    "/api/speedtest-tracker/test",
    "/api/speedtest-tracker/sync",
    "/api/ha/test",
    "/api/ha/sync",
    "/api/ha/clear-nodes",
    "/api/ha/mdns-discover",
    "/api/ha/publish-sensors",
    "/api/baseline",
    "/api/power-action",
    "/api/cloud-backup",
    "/api/cloud-backup/test",
    "/api/v1/scan",
    "/api/v1/webhook/event",
    "/api/v55/multi-wan/config",
    "/api/v55/multi-wan/probe",
    "/api/v55/demo/enterprise",
    "/api/tls/config",
    "/api/tls/preflight",
    "/api/tls/letsencrypt/issue",
    "/api/tls/import",
    "/api/tls/clear",
    "/api/tls/self-signed",
    "/api/v56/rmm-agent/enroll-token",
    "/api/v56/rmm-agent/enroll-tokens/list",
    "/api/v56/rmm-agent/enroll-tokens/revoke",
    "/api/v56/rmm-agent/capabilities",
    "/api/v56/rmm-agent/disk-config",
    "/api/v56/rmm-agent/location",
    "/api/v56/rmm-agent/revoke",
    "/api/v56/rmm-agent/dispatch",
    "/api/v56/rmm-agent/scripts/save",
    "/api/v56/rmm-agent/scripts/delete",
    "/api/v56/rmm-agent/update-policy",
    "/api/v56/rmm-agent/update-check-github",
    "/api/v56/rmm-agent/commands/clear",
    "/api/v56/rmm-agent/commands/cancel",
    "/api/v56/rmm-agent/reboot",
    "/api/v56/rmm-agent/step-up/sso-start",
    "/api/v56/rmm-agent/step-up/passkey-start",
    "/api/v56/rmm-agent/step-up/passkey-verify",
    "/api/v81/noc-pro/probes/poll-now",
    "/api/v82/patch-enterprise/evaluate-now",
    "/api/v82/patch-enterprise/auto-install",
    "/api/v82/patch-policies/reorder",
    "/api/v82/config-compliance/run-scheduled",
    "/api/v86/cve/scan",
    "/api/v86/cve/patch",
    "/api/v86/laps/policy",
    "/api/v86/laps/rotate",
    "/api/v86/laps/reveal",
    "/api/v87/dns/provider/save",
    "/api/v87/dns/provider/delete",
    "/api/v87/dns/zone/save",
    "/api/v87/dns/zone/delete",
    "/api/v87/dns/zone/import",
    "/api/v87/dns/preview",
    "/api/v87/dns/push",
    "/api/v87/dns/acme/save",
    "/api/v87/dns/acme/delete",
    "/api/v87/dns/acme/renew",
    "/api/v56/rmm-agent/force-update",
    "/api/v56/rmm-agent/bulk-action",
    "/api/v56/rmm-agent/rolling-runs/abort",
    "/api/v56/rmm-agent/topology-links/confirm",
    "/api/v56/rmm-agent/ops/identify",
    "/api/v56/rmm-agent/ops/fim-scan",
    "/api/v56/rmm-agent/ops/fim-accept",
    "/api/v56/rmm-agent/ops/fim-paths",
    "/api/v56/rmm-agent/ops/safe-mode",
    "/api/v56/rmm-agent/ops/services",
    "/api/v56/rmm-agent/services/watchlist",
    "/api/v56/maintenance-windows/save",
    "/api/v56/maintenance-windows/delete",
    "/api/v56/rmm-agent/patch-rings/save",
    "/api/v56/rmm-agent/patch-rings/delete",
    "/api/v56/rmm-agent/patch-rings/evaluate",
    "/api/v56/rmm-agent/patch-rings/promote",
    "/api/v56/rmm-agent/patch-rings/halt",
    "/api/v56/rmm-agent/ops/logs",
    "/api/v56/rmm-agent/ops/logs/explain",
    "/api/v56/rmm-agent/ops/account-action",
    "/api/v56/tls-radar/targets/add",
    "/api/v56/tls-radar/targets/delete",
    "/api/v56/tls-radar/scan",
    "/api/v56/rmm-agent/ops/containers",
    "/api/v56/rmm-agent/rd/chat",
    "/api/v56/rmm-agent/rd/rtc/signal",
    "/api/v56/rmm-agent/rd/webrtc-config",
    "/api/v56/wan-speedtest/config",
    "/api/v56/wan-speedtest/run",
    "/api/v56/wan-speedtest/clear",
    "/api/v56/policies/save",
    "/api/v56/policies/delete",
    "/api/v56/policies/assign",
    "/api/v56/psa/time",
    "/api/v56/psa/contracts/save",
    "/api/v56/psa/invoices/generate",
    "/api/v56/psa/custom-fields/def",
    "/api/v56/psa/custom-fields/set",
    "/api/v56/psa/alerts/dedup",
    "/api/v56/psa/alerts/autoclose",
    "/api/v56/portal/tokens/create",
    "/api/v56/rmm-agent/ops/registry",
    "/api/v56/integrations/m365/save",
    "/api/v56/integrations/edr/save",
    "/api/v56/modules/save",
    "/api/v56/rmm-agent/ops/isolate",
    "/api/v56/rmm-agent/ops/canary-deploy",
    "/api/v56/noc/rules/save",
    "/api/v56/noc/rules/delete",
    "/api/v56/noc/rules/evaluate",
    "/api/v56/noc/probes/save",
    "/api/v56/noc/probes/delete",
    "/api/v56/noc/quick-jobs/create",
    "/api/v56/rmm-agent/groups/save",
    "/api/v56/rmm-agent/groups/delete",
    "/api/v56/rmm-agent/dispatch-target",
    "/api/v56/rmm-agent/schedules/save",
    "/api/v56/rmm-agent/schedules/delete",
    "/api/v56/rmm-agent/schedules/run-now",
    "/api/v56/rmm-agent/alerts/clear",
    "/api/v56/rmm-agent/updates/block",
    "/api/v56/rmm-agent/updates/scan",
    "/api/v56/rmm-agent/updates/install",
    "/api/v56/rmm-agent/customers/save",
    "/api/v56/rmm-agent/customers/delete",
    "/api/v56/rmm-agent/onboarding/save",
    "/api/v56/rmm-agent/onboarding/delete",
    "/api/v56/rmm-agent/user-groups/save",
    "/api/v56/rmm-agent/user-groups/signin-map",
    "/api/v56/rmm-agent/session-log/summarize",
    "/api/v56/rmm-agent/user-groups/delete",
    "/api/v56/rmm-agent/step-up",
    "/api/v56/rmm-agent/rd/consent",
    "/api/v56/rmm-agent/rd/start",
    "/api/v56/rmm-agent/rd/input",
    "/api/v56/rmm-agent/rd/stop",
    "/api/v56/rmm-agent/pty/start",
    "/api/v56/rmm-agent/pty/install-python",
    "/api/v56/rmm-agent/pty/input",
    "/api/v56/rmm-agent/pty/stop",
    "/api/v56/rmm-agent/fs/start",
    "/api/v56/rmm-agent/fs/request",
    "/api/v56/rmm-agent/fs/stop",
    "/api/v56/rmm-agent/log-alerts/save",
    "/api/v56/rmm-agent/log-alerts/delete",
    "/api/v56/rmm-agent/log-alerts/scan",
    "/api/v56/rmm-agent/ops/processes",
    "/api/v56/rmm-agent/ops/action",
    "/api/v56/rmm-agent/ops/inventory",
    "/api/v56/rmm-agent/ops/report-now",
    "/api/v56/rmm-agent/apps/uninstall",
    "/api/v56/rmm-agent/apps/auto-update",
    "/api/v56/rmm-agent/ops/escrow-key",
    "/api/v56/rmm-agent/ops/wol",
    "/api/v56/rmm-agent/maintenance-windows/save",
    "/api/v56/rmm-agent/maintenance-windows/delete",
    "/api/v56/i18n-overrides",
    "/api/v57/tickets/create",
    "/api/v57/tickets/update",
    "/api/v57/tickets/delete",
    "/api/v57/tickets/psa-config",
    "/api/v57/config-backup/save",
    "/api/v57/config-backup/accept-baseline",
    "/api/v57/status-pages/save",
    "/api/v57/status-pages/delete",
    "/api/v57/ai/correlate",
    "/api/v57/ha/config",
    "/api/v57/ha/probe",
    "/api/v57/ui-visibility",
    "/api/v57/reports/schedules/save",
    "/api/v57/reports/schedules/delete",
    "/api/v57/reports/schedules/run",
    "/api/v57/reports/generate",
    "/api/v59/checkmk/config",
    "/api/v59/checkmk/test",
    "/api/v59/checkmk/acknowledge",
    "/api/v59/checkmk/downtime",
    "/api/v59/agent-probe/toggle",
    "/api/v59/files/list",
    "/api/v59/files/download",
    "/api/v59/files/upload",
    "/api/v59/config/read",
    "/api/v59/config/write",
    "/api/v59/config/rollback",
    "/api/v59/software/save",
    "/api/v59/software/deploy",
    "/api/v59/agent/role",
    "/api/v59/usb/policy",
    "/api/v59/macos/filevault/escrow",
    "/api/v59/macos/filevault/reveal",
    "/api/v59/dnsbl-audit/config",
    "/api/v59/dnsbl-audit/run",
    "/api/v59/dhcp-arp/config",
    "/api/v59/dhcp-arp/evaluate",
    "/api/v59/traps/control",
    "/api/v59/traps/test",
    "/api/v59/netflow/control",
    "/api/v59/netflow/ingest",
    "/api/v60/portals/save",
    "/api/v60/stepup/policy",
    "/api/v60/stepup/passkeys/register",
    "/api/v60/stepup/passkeys/delete",
    "/api/v60/warranties/save",
    "/api/v60/warranties/lookup",
    "/api/v60/wiki/save",
    "/api/v60/wiki/delete",
    "/api/v60/port-exposure/run",
    "/api/v60/timemachine/snapshot",
    "/api/v60/walls/save",
    "/api/v60/mobile-push/config",
    "/api/v60/mobile-push/test",
    "/api/v60/packet-storm/evaluate",
    "/api/v60/packet-storm/approve",
    "/api/v60/mdm/config",
    "/api/v60/mdm/sync",
})

# RMM routes and the role permission each needs (RMM > User Groups). Checked centrally in the POST handler so
# a role cannot, for example, give itself more permissions through user-groups/save.
_RMM = "/api/v56/rmm-agent/"
RMM_PERMISSION_POST_PATHS: dict[str, str] = {
    _RMM + "customers/save": "settings_access",
    _RMM + "customers/delete": "settings_access",
    _RMM + "user-groups/save": "settings_access",
    _RMM + "user-groups/delete": "settings_access",
    _RMM + "enroll-token": "rmm_agent_admin",
    _RMM + "enroll-tokens/list": "rmm_agent_admin",
    _RMM + "enroll-tokens/revoke": "rmm_agent_admin",
    _RMM + "revoke": "rmm_agent_admin",
    _RMM + "update-policy": "rmm_agent_admin",
    _RMM + "groups/save": "rmm_agent_admin",
    _RMM + "groups/delete": "rmm_agent_admin",
    _RMM + "capabilities": "rmm_agent_admin",
    _RMM + "disk-config": "rmm_agent_admin",
    _RMM + "location": "rmm_agent_admin",
    _RMM + "ops/escrow-key": "rmm_agent_admin",
    _RMM + "ops/inventory": "rmm_scripting",
    _RMM + "ops/report-now": "rmm_updates",
    "/api/v62/app-patching/run": "rmm_updates",
    "/api/v62/app-patching/policy": "rmm_update_scheduler",
    _RMM + "rd/webrtc-config": "rmm_agent_admin",
    _RMM + "apps/uninstall": "rmm_scripting",
    _RMM + "apps/auto-update": "rmm_update_scheduler",
    _RMM + "ops/wol": "rmm_scripting",
    _RMM + "schedules/save": "scheduled_scripts",
    _RMM + "schedules/delete": "scheduled_scripts",
    _RMM + "schedules/run-now": "scheduled_scripts",
    _RMM + "updates/scan": "rmm_updates",
    _RMM + "updates/install": "rmm_updates",
    _RMM + "updates/block": "rmm_updates",
    _RMM + "maintenance-windows/save": "rmm_update_scheduler",
    _RMM + "maintenance-windows/delete": "rmm_update_scheduler",
    "/api/v30/ansible/adhoc": "ansible_adhoc",
}

SETTINGS_RBAC_POST_PATHS = frozenset({
    "/api/settings",
    "/api/v37/security/require-login",  # replaces "/api/settings/security", which had no handler
    "/api/tls/config",
    "/api/tls/preflight",
    "/api/tls/letsencrypt/issue",   # these were listed as acme-issue / upload-cert, routes that do not exist
    "/api/tls/import",
    "/api/tls/clear",
    "/api/tls/self-signed",
    "/api/v56/i18n-overrides",
    "/api/v57/ui-visibility",
    "/api/v57/ha/config",
    "/api/v57/reports/schedules/save",
    "/api/v57/reports/schedules/delete",
    "/api/v57/reports/schedules/run",
    "/api/v57/tickets/psa-config",
    "/api/v59/checkmk/config",
})

STATIC_ASSET_ALLOWLIST = frozenset({
    "network-map.html",
    "setup.html",
    "mobile.html",
    "sw.js",
    "lannoc-extras.css",
    "manifest.json",
    "topology-data.js",
    "topology.json",
    "favicon.ico",
    "lannoc-agent.ico",
    "lannoc-icon.png",
} | {
    f"svg/{p.name}"
    for p in ((APP_DIR / "svg").glob("*.svg") if (APP_DIR / "svg").is_dir() else ())
} | {
    f"modules/demo/{p.name}"
    for p in (DEMO_DIR.glob("*.json") if DEMO_DIR.is_dir() else ())
} | {
    f"{_d}/{p.name}"
    for _d in ("lang", *MODULE_DIRS)
    if (APP_DIR / _d).is_dir()
    for p in (APP_DIR / _d).glob("lannoc-*.js")
} | {p.name for p in APP_DIR.glob("lannoc-*.js")})


def _default_alert_settings() -> dict[str, Any]:
    return {
        "enabled": False,
        "provider": "discord",
        "webhookUrl": "",
        "telegramChatId": "",
        "authToken": "",
        "onNewMac": True,
        "onCriticalOffline": True,
        "onWanDown": True,
        "onRoam": False,
        "onServiceDown": True,
        "onBaselineDrift": False,
        "cooldownMinutes": 15,
    }


_alert_settings: dict[str, Any] = _default_alert_settings()


def _get_raw_alert_settings() -> dict[str, Any]:
    with _settings_lock:
        return dict(_alert_settings)


def _default_maclookup_settings() -> dict[str, Any]:
    return {
        "enabled": True,
        "autoEnrich": True,
        "cacheTtlDays": 30,
        "apiKey": "",
    }


_maclookup_settings: dict[str, Any] = _default_maclookup_settings()


def _get_raw_maclookup_settings() -> dict[str, Any]:
    with _settings_lock:
        return dict(_maclookup_settings)


def _default_integrations_settings() -> dict[str, Any]:
    return {
        "prusaHost": "",
        "prusaApiKey": "",
        "truenasHost": "",
        "truenasApiKey": "",
        "windowsHost": "",
        "windowsPort": 22,
        "windowsUser": "",
        "windowsPass": "",
    }


_integrations_settings: dict[str, Any] = _default_integrations_settings()


def _get_raw_integrations_settings() -> dict[str, Any]:
    with _settings_lock:
        return dict(_integrations_settings)


def _default_security_settings() -> dict[str, Any]:
    return {
        "pinHash": "",
        "readOnlyDefault": False,
    }


_security_settings: dict[str, Any] = _default_security_settings()


def _get_raw_security_settings() -> dict[str, Any]:
    with _settings_lock:
        return dict(_security_settings)


def _is_pin_enabled() -> bool:
    with _settings_lock:
        return bool(_security_settings.get("pinHash"))


# SSO step-up results, picked up by the Z9 Control Center window through /step-up/sso-result (ticket -> result).
_SSO_STEP_UP_RESULTS: dict[str, dict[str, Any]] = {}
_SSO_STEP_UP_LOCK = threading.Lock()


def _oidc_enabled() -> bool:
    with _settings_lock:
        o = (_read_settings_file().get("oidc") or {})
    return bool(o.get("enabled") and o.get("issuerUrl") and o.get("clientId"))


def _step_up_available() -> bool:
    """Sensitive RMM actions (remote desktop, terminal, scripts, restart) need a fresh Admin PIN, SSO
    sign-in or passkey / YubiKey touch whenever any of them is set up."""
    if _is_pin_enabled() or _oidc_enabled():
        return True
    try:
        from lannoc_rmm_features import passkey_stepup_available
        return passkey_stepup_available(DATA_DIR)
    except Exception:
        return False


def _is_require_login() -> bool:
    with _settings_lock:
        return bool(_security_settings.get("requireLogin", True))


SESSION_COOKIE_NAME = "lanmap_session"

# Exact origins (scheme://host[:port]) allowed to call the API cross-origin, comma-separated.
CORS_ALLOWED_ORIGINS = frozenset(
    o.strip().rstrip("/") for o in os.environ.get("LANMAP_CORS_ORIGINS", "").split(",") if o.strip()
)

# GET routes that stay reachable without a login session because they carry their own credential
# (enrollment token, guest token, status-page password, OAuth state) or must answer health checks.
LOGIN_GATE_EXEMPT_GET_PATHS = frozenset({
    "/api/ping",
    "/api/auth/status",
    "/api/onboarding/status",
    "/api/v34/business/status",
    "/api/v35/oidc/config",
    "/api/v35/oidc/login",
    "/api/v35/oidc/callback",
    "/api/v37/security/require-login",
    "/api/cloud-backup/oauth-callback",
    "/api/reports/oauth-callback",
    "/api/noc/guest/check",
    "/api/v52/probe/script",
    "/api/v56/rmm-agent/install.sh",
    "/api/v56/rmm-agent/install.ps1",
    "/api/v56/rmm-agent/install-mac.sh",
    "/api/v56/rmm-agent/install-py.sh",
    "/api/v56/rmm-agent/python-agent.py",
    "/api/v56/rmm-agent/companion-install.ps1",
    "/api/v56/rmm-agent/companion-install.sh",
    "/api/v56/rmm-agent/rd/agent-chat",
    "/api/v56/rmm-agent/rd/rtc/agent-signal",
    "/api/v56/portal/view",
})
LOGIN_GATE_EXEMPT_GET_PREFIXES = ("/api/v57/status-pages/",)
# Non-/api paths that expose topology or metrics and therefore need the same login.
LOGIN_GATE_DATA_PATHS = frozenset({"/topology-data.js", "/topology.json", "/metrics"})

# POSTs that must work without a signed-in session under require-login. Each one checks its own
# credential: PIN / setup flow, Business Mode login, agent or probe token, webhook secret, API key.
LOGIN_GATE_EXEMPT_POST_PATHS = frozenset({
    "/api/auth/unlock", "/api/auth/setup", "/api/auth/lock", "/api/auth/set-pin", "/api/auth/api-key",
    "/api/v34/business/login", "/api/v34/business/logout",
    "/api/v38/agent/report", "/api/v52/probe/register", "/api/v52/probe/report",
    "/api/v56/rmm-agent/register", "/api/v56/rmm-agent/telemetry", "/api/v56/rmm-agent/command-result", "/api/v56/rmm-agent/command-chunk",
    "/api/v56/rmm-agent/script-callback", "/api/v56/rmm-agent/services/callback", "/api/v56/rmm-agent/logs/callback", "/api/v56/rmm-agent/containers/callback", "/api/v56/rmm-agent/support-request", "/api/v56/rmm-agent/wake", "/api/v56/rmm-agent/fs/agent-sync",
    "/api/v56/rmm-agent/pty/agent-sync", "/api/v56/rmm-agent/rd/agent-sync", "/api/v56/rmm-agent/rd/agent-chat", "/api/v56/rmm-agent/rd/rtc/agent-signal", "/api/v56/rmm-agent/registry/callback", "/api/v56/portal/tickets/create", "/api/v56/portal/tickets/reply",
    "/api/v57/tickets/webhook-inbound",
})


# ---------------------------------------------------------------------------
# Mandatory Admin PIN (first-run setup lock)
#
# An Admin PIN is required on every install. Until one exists (fresh install,
# or an upgrade from a version where the PIN was optional), the server is in
# "setup required" mode: every API and data route is refused and the only thing
# that works is POST /api/auth/setup, which needs the one-time setup token that
# is printed to the server log and written to DATA_DIR/setup-token.txt.
# There is intentionally no switch to disable this, and the PIN cannot be cleared.
# ---------------------------------------------------------------------------
def _is_dev_build() -> bool:
    """Built from the dev branch (the :dev Docker image or a dev checkout). Release tags, main, the
    Windows installer and anything unknown count as release builds."""
    return APP_BUILD_BRANCH.strip().lower() == "dev"


# Shorter PINs are allowed on dev builds for testing; failed attempts are rate limited either way.
ADMIN_PIN_MIN_LEN = 4 if _is_dev_build() else 6
ADMIN_PIN_MAX_LEN = 128
SETUP_TOKEN_FILE_NAME = "setup-token.txt"
_setup_token_lock = threading.Lock()
_setup_token: str | None = None


def _setup_required() -> bool:
    return not _is_pin_enabled()


def _setup_token_path() -> Path:
    return DATA_DIR / SETUP_TOKEN_FILE_NAME


def _get_or_create_setup_token() -> str:
    """Return the current one-time setup token, creating and announcing it if needed."""
    global _setup_token
    with _setup_token_lock:
        if _setup_token:
            return _setup_token
        _setup_token = secrets.token_urlsafe(18)
        try:
            p = _setup_token_path()
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(_setup_token + "\n", encoding="utf-8")
            try:
                os.chmod(p, 0o600)
            except OSError:
                pass
        except OSError as exc:
            log(f"Could not write setup token file: {exc}")
        bar = "=" * 72
        log(bar)
        log("ADMIN PIN SETUP REQUIRED - Z9 Control Center is locked until an Admin PIN is set.")
        log(f"Open the web UI and enter this one-time setup token: {_setup_token}")
        log(f"(also saved to {_setup_token_path()})")
        log(bar)
        return _setup_token


def _consume_setup_token() -> None:
    global _setup_token
    with _setup_token_lock:
        _setup_token = None
        try:
            _setup_token_path().unlink(missing_ok=True)
        except OSError:
            pass


def _check_setup_token(candidate: Any) -> bool:
    if not isinstance(candidate, str) or not candidate:
        return False
    expected = _get_or_create_setup_token()
    return secrets.compare_digest(candidate.strip().encode("utf-8"), expected.encode("utf-8"))


class _AuthThrottle:
    """Per-client back-off for PIN / setup-token guesses (5 free tries, then 2^n s, max 15 min)."""

    FREE_ATTEMPTS = 5
    MAX_DELAY_SEC = 900

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._state: dict[str, tuple[int, float]] = {}

    def retry_after(self, key: str) -> int:
        with self._lock:
            _fails, until = self._state.get(key, (0, 0.0))
        remaining = until - time.monotonic()
        return int(remaining) + 1 if remaining > 0 else 0

    def failure(self, key: str) -> None:
        with self._lock:
            fails, _until = self._state.get(key, (0, 0.0))
            fails += 1
            delay = 0.0
            if fails > self.FREE_ATTEMPTS:
                delay = float(min(self.MAX_DELAY_SEC, 2 ** (fails - self.FREE_ATTEMPTS)))
            self._state[key] = (fails, time.monotonic() + delay)

    def success(self, key: str) -> None:
        with self._lock:
            self._state.pop(key, None)


_auth_throttle = _AuthThrottle()

# Routes that stay reachable while the Admin PIN setup is pending.
SETUP_OPEN_GET_PATHS = frozenset({"/api/auth/status", "/api/ping"})
SETUP_OPEN_POST_PATHS = frozenset({"/api/auth/setup"})
# Non-API routes that expose data and must stay closed during setup.
SETUP_BLOCKED_DATA_PATHS = frozenset({"/topology-data.js", "/topology.json", "/metrics", "/status", "/status/"})
# HTML entry points that are redirected to the setup page during setup.
SETUP_REDIRECT_PAGES = frozenset({"/", "", "/network-map.html", "/mobile", "/mobile/", "/mobile.html"})


_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0


_CONTAINER_NETS = (
    ipaddress.IPv4Network("10.42.0.0/16"),   # k3s / Flannel pod CIDR
    ipaddress.IPv4Network("10.244.0.0/16"),  # Kubernetes / Flannel default
    ipaddress.IPv4Network("172.17.0.0/16"),  # Docker default bridge
    ipaddress.IPv4Network("172.18.0.0/16"),  # Docker compose bridge
    ipaddress.IPv4Network("172.19.0.0/16"),
    ipaddress.IPv4Network("172.20.0.0/14"),
    ipaddress.IPv4Network("172.24.0.0/14"),
    ipaddress.IPv4Network("172.28.0.0/14"),
    ipaddress.IPv4Network("100.64.0.0/10"),  # CGNAT / Tailscale / mesh
)


def _is_container_internal_ip(ip_str: str) -> bool:
    try:
        addr = ipaddress.IPv4Address(ip_str.strip())
    except ValueError:
        return False
    if addr.is_loopback or addr.is_link_local:
        return True
    return any(addr in net for net in _CONTAINER_NETS)


def detect_local_networks(hint_ips: list[str] | None = None) -> list[tuple[str, str]]:
    """Return prioritized list of (subnet_cidr, gateway_ip) candidates for the external LAN."""
    candidates: list[tuple[str, str]] = []
    seen_subs: set[str] = set()

    def _add(sub_str: str, gw_str: str) -> None:
        if sub_str and sub_str not in seen_subs:
            seen_subs.add(sub_str)
            candidates.append((sub_str, gw_str))

    def _add_ip(ip_raw: str, gw_override: str = "") -> None:
        try:
            addr = ipaddress.IPv4Address(ip_raw.strip())
        except ValueError:
            return
        if not addr.is_private or _is_container_internal_ip(str(addr)):
            return
        net = ipaddress.IPv4Network(f"{addr}/24", strict=False)
        gw = gw_override or str(ipaddress.IPv4Address(int(net.network_address) + 1))
        _add(str(net), gw)

    # 1. Explicit SUBNET env var override
    if SUBNET_OVERRIDE:
        try:
            net = ipaddress.IPv4Network(SUBNET_OVERRIDE, strict=False)
            gw = str(ipaddress.IPv4Address(int(net.network_address) + 1))
            _add(str(net), gw)
        except ValueError:
            pass

    # 2. Configured ASUS router host IP
    asus_host = str(getattr(_asus, "host", "") or os.environ.get("ASUS_HOST", "")).strip()
    if asus_host:
        _add_ip(asus_host, gw_override=asus_host)

    # 3. Request Host / client IP hints (prioritized before socket IP so Docker/K8s NodePort sees the real LAN)
    for raw_hint in (hint_ips or []):
        candidate = str(raw_hint or "").strip()
        if not candidate:
            continue
        if ":" in candidate and not candidate.startswith("["):
            candidate = candidate.split(":", 1)[0].strip()
        _add_ip(candidate)

    # 4. Active outbound socket IP (skip if inside Docker/K8s pod network)
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("1.1.1.1", 80))
            _add_ip(s.getsockname()[0])
    except OSError:
        pass

    # 5. Additional local interface IPv4s
    try:
        for ai in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            _add_ip(ai[4][0])
    except OSError:
        pass

    if not candidates:
        candidates.append(("192.168.1.0/24", "192.168.1.1"))
    return candidates


def detect_local_network(hint_ips: list[str] | None = None) -> tuple[str, str]:
    """Best-effort detection of (subnet_cidr, gateway_ip) for the active external LAN."""
    return detect_local_networks(hint_ips=hint_ips)[0]


ONBOARDING_ROOM_NAMES = {"en": "Network", "fi": "Verkko", "sv": "Nätverk", "de": "Netzwerk", "fr": "Réseau", "cs": "Síť", "it": "Rete", "pl": "Sieć", "et": "Võrk", "lv": "Tīkls", "lt": "Tinklas"}


def _build_blank_topology(subnet_str: str | None = None, gw_ip: str | None = None, room_name: str = "Network") -> dict[str, Any]:
    det_sub, det_gw = detect_local_network()
    sub = subnet_str or det_sub
    gw = gw_ip or det_gw
    room = room_name or "Network"
    return {
        "meta": {"version": 1, "subnet": sub, "gateway": gw},
        "nodes": [
            {"id": "wan-1", "label": "Internet (WAN)", "ips": ["1.1.1.1"], "category": "wan", "room": room, "icon": "🌐", "x": 520, "y": 90, "online": True, "critical": True},
            {"id": "router-1", "label": "Main Router", "ips": [gw], "category": "router", "room": room, "icon": "📡", "x": 520, "y": 230, "online": True, "critical": True},
        ],
        "links": [{"id": "link-wan-router", "from": "wan-1", "to": "router-1", "type": "wan"}],
    }


def _get_wan_monitor_enabled() -> bool:
    with _settings_lock:
        return bool(_wan_monitor_enabled)


def _get_gateway_ip() -> str:
    try:
        topo = load_topology()
        gw = str((topo.get("meta") or {}).get("gateway") or "").strip()
        return gw or "192.168.0.1"
    except Exception:
        return "192.168.0.1"


def is_randomized_mac(mac: str) -> bool:
    return len(mac) >= 2 and mac[1].upper() in ("2", "6", "A", "E")


def lookup_vendor(mac: str) -> str:
    prefix = mac[:8].upper()
    if prefix in OUI_MAP:
        return OUI_MAP[prefix]
    if is_randomized_mac(mac):
        return "Private / Randomized MAC"
    return "Unknown Vendor"


def _lookup_new_mac_info(mac: str, fallback_vendor: str = "") -> tuple[str, dict[str, Any] | None]:
    vendor = fallback_vendor or lookup_vendor(mac)
    mac_info: dict[str, Any] | None = None
    try:
        info, _cached = _mac_lookup.lookup(mac)
        mac_info = info
        if info.get("found") and info.get("company"):
            if info.get("source") in ("maclookup.app", "macvendorlookup.com") or not fallback_vendor:
                vendor = info["company"]
    except Exception:
        pass
    return vendor, mac_info


_VENDOR_CATEGORY_ICON_RULES: tuple[tuple[tuple[str, ...], str, str, str], ...] = (
    (("raspberry pi",), "cluster", "cluster", "Raspberry Pi"),
    (("google", "nest"), "google", "google", "Google"),
    (("asustek", "asus"), "ap", "asus", "ASUS"),
    (("tp-link", "tplink"), "ap", "tplink", "TP-Link"),
    (("ubiquiti", "unifi"), "ap", "unifi", "Ubiquiti"),
    (("netgear",), "switch", "netgear", "NETGEAR"),
    (("fortinet", "fortigate"), "router", "fortinet", "Fortinet"),
    (("linksys",), "ap", "linksys", "Linksys"),
    (("huawei",), "ap", "huawei", "Huawei"),
    (("zte",), "modem", "zte", "ZTE"),
    (("sagemcom",), "modem", "sagemcom", "Sagemcom"),
    (("dna",), "modem", "dna", "DNA"),
    (("ikea", "dirigera"), "smarthome", "ikea", "IKEA"),
    (("philips", "signify", "hue"), "smarthome", "hue", "Philips Hue"),
    (("dyson",), "iot", "dyson", "Dyson"),
    (("roborock",), "iot", "roborock", "Roborock"),
    (("bosch", "bsh", "siemens"), "iot", "bosch", "Bosch"),
    (("tuya",), "iot", "tuya", "Tuya"),
    (("nanoleaf",), "iot", "nanoleaf", "Nanoleaf"),
    (("shelly", "sonoff", "tasmota", "espressif"), "iot", "shelly", ""),
    (("prusa",), "iot", "prusa", "Prusa"),
    (("xbox",), "media", "xbox", "Xbox"),
    (("steam", "steamdeck", "valve"), "media", "steam", "Steam"),
    (("mikrotik", "routerboard"), "router", "mikrotik", "MikroTik"),
    (("aruba",), "ap", "aruba", "Aruba"),
    (("opnsense", "pfsense"), "router", "opnsense", "OPNsense"),
    (("cisco",), "switch", "cisco", "Cisco"),
    (("nokia", "alcatel-lucent"), "switch", "nokia", "Nokia"),
    (("zyxel",), "switch", "zyxel", "Zyxel"),
    (("athom", "homey"), "smarthome", "homey", "Homey"),
    (("home assistant", "homeassistant", "hassio"), "smarthome", "homeassistant", "Home Assistant"),
    (("pihole", "pi-hole"), "server", "pihole", "Pi-hole"),
    (("adguard",), "server", "adguard", "AdGuard"),
    (("truenas", "ixsystems"), "server", "truenas", "TrueNAS"),
    (("qnap",), "server", "qnap", "QNAP"),
    (("synology", "asustor"), "server", "synology", ""),
    (("lenovo",), "pc", "lenovo", "Lenovo"),
    (("hewlett", "hp ", "hpe"), "pc", "hp", "HP"),
    (("dell",), "pc", "dell", "Dell"),
    (("apple",), "pc", "apple", "Apple"),
    (("intel",), "pc", "intel", "Intel"),
    (("microsoft",), "pc", "windows", "Microsoft"),
    (("acer", "msi", "micro-star"), "pc", "pc", ""),
    (("nintendo",), "media", "nintendo", "Nintendo"),
    (("playstation",), "media", "playstation", "PlayStation"),
    (("sony",), "media", "sony", "Sony"),
    (("samsung",), "media", "samsung", "Samsung"),
    (("lg electronics", "lg innotek", "lg "), "media", "lg", "LG"),
    (("nvidia",), "media", "nvidia", "NVIDIA"),
    (("sonos",), "media", "sonos", "Sonos"),
    (("roku",), "media", "media", ""),
    (("proxmox", "vmware"), "server", "proxmox", ""),
)


def _short_vendor_name(vendor: str) -> str:
    v = str(vendor or "").strip()
    if not v:
        return ""
    vl = v.lower()
    for needles, _cat, _icon, short in _VENDOR_CATEGORY_ICON_RULES:
        if short and any(n in vl for n in needles):
            return short
    cleaned = re.sub(r",?\s*\b(?:inc|ltd|corp|corporation|co\.|llc|gmbh|limited|technologies|technology)\b\.?", "", v, flags=re.IGNORECASE).strip(" ,.")
    return cleaned or v


def _infer_category_and_icon(vendor: str, hostname: str = "") -> tuple[str, str]:
    vl = str(vendor or "").lower()
    hl = str(hostname or "").lower()
    combined = f"{vl} {hl}"
    for needles, cat, icon, _short in _VENDOR_CATEGORY_ICON_RULES:
        if any(n in combined for n in needles):
            return cat, icon
    if any(k in hl for k in ("proxmox", "pve", "nas", "truenas", "server", "docker", "k3s")):
        return "server", "server"
    if any(k in hl for k in ("desktop", "laptop", "macbook", "imac", "pc", "workstation")):
        return "pc", "pc"
    if any(k in hl for k in ("router", "gateway", "fw", "opnsense", "pfsense")):
        return "router", "router"
    if any(k in hl for k in ("switch", "sw-")):
        return "switch", "switch"
    return "unknown", "unknown"


def resolve_hostname(ip: str) -> str:
    try:
        host, _, _ = socket.gethostbyaddr(ip)
        host = str(host or "").strip()
        if not host or host == ip:
            return ""
        try:
            ipaddress.ip_address(host)
            return ""
        except ValueError:
            pass
        short = host.split(".")[0].strip()
        if not short or short.isdigit():
            return ""
        return short
    except OSError:
        return ""


def send_wol(mac: str, subnet_str: str = "192.168.0.0/24") -> list[str]:
    """Send Wake-on-LAN 102-byte magic packet to broadcast addresses on UDP port 9."""
    nm = normalize_mac(mac)
    if not nm:
        raise ValueError(f"Invalid MAC address: {mac}")
    mac_bytes = bytes.fromhex(nm.replace(":", ""))
    packet = b"\xff" * 6 + mac_bytes * 16

    targets = ["255.255.255.255"]
    try:
        bcast = str(ipaddress.IPv4Network(subnet_str, strict=False).broadcast_address)
        if bcast not in targets:
            targets.append(bcast)
    except ValueError:
        pass

    sent_to: list[str] = []
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
        for dest in targets:
            try:
                sock.sendto(packet, (dest, 9))
                sent_to.append(f"{dest}:9")
            except OSError:
                pass
    if not sent_to:
        raise OSError("Failed to transmit WoL UDP broadcast packet")
    return sent_to


def log(msg: str) -> None:
    ts = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    print(f"[{ts}] {msg}", flush=True)


_backups = BackupManager(DATA_DIR / "backups", max_keep=10)
_history = HistoryStore(DATA_DIR / "history.json")
_alerts = AlertDispatcher(_get_raw_alert_settings, _history, logger=log)
_orig_alerts_notify = _alerts.notify


def _maintenance_aware_notify(kind: str, node_id: str, label: str, message: str, ts: str) -> None:
    if kind != "test" and is_in_maintenance(DATA_DIR, node_id=str(node_id or "")):
        return
    _orig_alerts_notify(kind, node_id, label, message, ts)


_alerts.notify = _maintenance_aware_notify  # type: ignore[method-assign]
_mac_lookup = MacLookupClient(DATA_DIR / "mac-cache.json", _get_raw_maclookup_settings, OUI_MAP, logger=log)
_auth = AuthManager(store_path=DATA_DIR / "auth_sessions.json")
_images = ImageStore(DATA_DIR / "images")
_wan_latency = WanLatencyMonitor(_get_wan_monitor_enabled, _get_gateway_ip)


def normalize_mac(raw: str | None) -> str | None:
    if not raw:
        return None
    clean = raw.strip().upper().replace("-", ":")
    if MAC_RE.match(clean) and clean not in ("00:00:00:00:00:00", "FF:FF:FF:FF:FF:FF"):
        return clean
    return None


def ip_sort_key(ip: str) -> tuple[int, ...]:
    try:
        return tuple(int(p) for p in ip.split("."))
    except ValueError:
        return (999, 999, 999, 999)


def get_node_mac_list(node: dict[str, Any]) -> list[str]:
    found: list[str] = []
    for m in node.get("macs") or []:
        nm = normalize_mac(m)
        if nm and nm not in found:
            found.append(nm)
    mac_str = node.get("mac") or ""
    for part in re.split(r"[/,;\s]+", mac_str):
        nm = normalize_mac(part)
        if nm and nm not in found:
            found.append(nm)
    return found


def ensure_topology_file() -> None:
    TOPOLOGY_PATH.parent.mkdir(parents=True, exist_ok=True)
    if not TOPOLOGY_PATH.exists():
        for candidate in (SEED_TOPOLOGY_PATH, APP_DIR / "topology.json"):
            if candidate.exists() and candidate.resolve() != TOPOLOGY_PATH.resolve():
                shutil.copy2(candidate, TOPOLOGY_PATH)
                log(f"Seeded {TOPOLOGY_PATH} from {candidate}")
                break


def load_topology() -> dict[str, Any]:
    try:
        with _settings_lock:
            saved = _read_settings_file()
        pg_res = pg_load_topology(saved)
        if pg_res is not None:
            return pg_res[0]
    except Exception:
        pass
    ensure_topology_file()
    with TOPOLOGY_PATH.open("r", encoding="utf-8-sig") as f:
        return json.load(f)


def save_topology(topo: dict[str, Any]) -> None:
    TOPOLOGY_PATH.parent.mkdir(parents=True, exist_ok=True)
    try:
        if TOPOLOGY_PATH.is_file():
            prev_topo = json.loads(TOPOLOGY_PATH.read_text(encoding="utf-8"))
            if isinstance(prev_topo, dict):
                record_topology_changes(DATA_DIR, prev_topo, topo)
    except Exception:
        pass
    fd, tmp_name = tempfile.mkstemp(prefix=".topology.", suffix=".tmp", dir=str(TOPOLOGY_PATH.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(topo, f, indent=2, ensure_ascii=False)
            f.write("\n")
        os.replace(tmp_name, TOPOLOGY_PATH)
    except Exception:
        if os.path.exists(tmp_name):
            os.unlink(tmp_name)
        raise

    # Also keep topology-data.js synced alongside topology.json if writable
    js_path = TOPOLOGY_PATH.parent / "topology-data.js"
    try:
        js_payload = "window.TOPOLOGY_DATA = " + json.dumps(topo, indent=2, ensure_ascii=False) + ";\n"
        js_path.write_text(js_payload, encoding="utf-8")
    except OSError:
        pass
    try:
        def _load_st():
            with _settings_lock:
                return _read_settings_file()
        def _save_st(st):
            with _settings_lock:
                _write_settings_file(st)
        maybe_schedule_auto_push(_load_st, _save_st, topo, DATA_DIR)
    except Exception:
        pass


def get_local_host_entries(network: ipaddress.IPv4Network) -> dict[str, dict[str, Any]]:
    """Discover local Linux interface IPv4(s) + MAC(s) inside the target subnet."""
    results: dict[str, dict[str, Any]] = {}
    iface_macs: dict[str, str] = {}

    sys_net = Path("/sys/class/net")
    if sys_net.exists():
        for iface_dir in sys_net.iterdir():
            addr_file = iface_dir / "address"
            if addr_file.exists():
                try:
                    nm = normalize_mac(addr_file.read_text(encoding="utf-8"))
                    if nm:
                        iface_macs[iface_dir.name] = nm
                except OSError:
                    pass

    try:
        out = subprocess.check_output(["ip", "-4", "-o", "addr", "show"], text=True, stderr=subprocess.DEVNULL)
        for line in out.splitlines():
            # e.g.: 2: eth0    inet 192.168.0.2/24 brd 192.168.0.255 scope global eth0
            parts = line.split()
            if len(parts) < 4:
                continue
            iface = parts[1].split("@")[0]
            ip_cidr = parts[3]
            ip_str = ip_cidr.split("/")[0]
            try:
                if ipaddress.IPv4Address(ip_str) in network:
                    results[ip_str] = {"mac": iface_macs.get(iface), "pingMs": 0}
            except ValueError:
                continue
    except (OSError, subprocess.SubprocessError):
        pass

    return results


def ping_one(ip: str) -> tuple[str, int | None]:
    """Run single ICMP echo (Windows or Linux/macOS) with fast TCP probe fallback for containers."""
    try:
        if os.name == "nt":
            cmd = ["ping", "-n", "1", "-w", str(max(1, PING_TIMEOUT_SEC) * 1000), ip]
        else:
            cmd = ["ping", "-c", "1", "-W", str(max(1, PING_TIMEOUT_SEC)), ip]
        proc = subprocess.run(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            text=True,
            timeout=PING_TIMEOUT_SEC + 1.5,
            creationflags=_NO_WINDOW,
        )
        if proc.returncode == 0:
            m = RTT_RE.search(proc.stdout)
            rtt = int(round(float(m.group(1)))) if m else 0
            return ip, rtt
    except (OSError, subprocess.SubprocessError, ValueError):
        pass

    # Fallback: fast TCP connect probe (works in unprivileged containers without CAP_NET_RAW or when ICMP is blocked)
    for port in (80, 443, 22, 445, 8080, 8443, 53):
        t_start = time.monotonic()
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
                s.settimeout(0.22)
                rc = s.connect_ex((ip, port))
                # rc == 0 (open) or ECONNREFUSED (111 Linux / 10061 Windows / 61 macOS) proves host is reachable
                if rc == 0 or rc in (61, 111, 10061):
                    rtt_ms = max(1, int(round((time.monotonic() - t_start) * 1000)))
                    return ip, rtt_ms
        except OSError:
            continue
    return ip, None


WAN_NODE_CATEGORIES = ("wan", "modem")


def is_wan_node(node: dict[str, Any]) -> bool:
    """Return True if topology node represents the ISP / WAN uplink or modem."""
    return str(node.get("category") or "").strip().lower() in WAN_NODE_CATEGORIES


def is_mesh_child_node(node: dict[str, Any]) -> bool:
    """Return True if topology node is a Zigbee / Matter child managed via a smart-home hub."""
    if not isinstance(node, dict):
        return False
    if node.get("dirigeraId") or node.get("hueId"):
        return True
    return str(node.get("protocol") or "").strip().lower() in ("zigbee", "matter")


def check_internet_connectivity() -> tuple[bool, int | None]:
    """Check public internet reachability via parallel ICMP ping with TCP fallback."""
    rtts: list[int] = []
    try:
        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
            for _ip, rtt in pool.map(ping_one, ("1.1.1.1", "8.8.8.8")):
                if rtt is not None:
                    rtts.append(rtt)
    except Exception:
        pass
    if rtts:
        return True, min(rtts)

    for host, port in (("1.1.1.1", 443), ("8.8.8.8", 53)):
        t0 = time.monotonic()
        try:
            with socket.create_connection((host, port), timeout=1.5):
                rtt_ms = int(round((time.monotonic() - t0) * 1000.0))
                return True, max(0, rtt_ms)
        except OSError:
            continue
    return False, None


def read_linux_arp(network: ipaddress.IPv4Network) -> dict[str, str]:
    """Read live IPv4 -> MAC mappings via `ip -4 neigh show` with `/proc/net/arp` fallback."""
    arp: dict[str, str] = {}

    # 1. Preferred: `ip -4 neigh show` (includes neighbor reachability state)
    try:
        out = subprocess.check_output(["ip", "-4", "neigh", "show"], text=True, stderr=subprocess.DEVNULL)
        for line in out.splitlines():
            parts = line.split()
            if not parts:
                continue
            ip_str = parts[0]
            try:
                if ipaddress.IPv4Address(ip_str) not in network:
                    continue
            except ValueError:
                continue
            state = parts[-1].upper()
            if state not in ("REACHABLE", "DELAY", "PROBE", "STALE", "PERMANENT"):
                continue
            if "lladdr" in parts:
                idx = parts.index("lladdr")
                if idx + 1 < len(parts):
                    mac = normalize_mac(parts[idx + 1])
                    if mac:
                        arp[ip_str] = mac
    except (OSError, subprocess.SubprocessError):
        pass

    # 2. Supplement/fallback: /proc/net/arp
    proc_arp = Path("/proc/net/arp")
    if proc_arp.exists():
        try:
            for line in proc_arp.read_text(encoding="utf-8").splitlines()[1:]:
                cols = line.split()
                if len(cols) < 4:
                    continue
                ip_str, _hw, flags, mac_raw = cols[0], cols[1], cols[2], cols[3]
                if flags == "0x0":
                    continue
                try:
                    if ipaddress.IPv4Address(ip_str) not in network:
                        continue
                except ValueError:
                    continue
                mac = normalize_mac(mac_raw)
                if mac and ip_str not in arp:
                    arp[ip_str] = mac
        except OSError:
            pass

    return arp


def run_os_discovery_tools(network: ipaddress.IPv4Network) -> dict[str, dict[str, Any]]:
    """Run OS-native discovery tools (nmap if installed, plus PowerShell Get-NetNeighbor on Windows)."""
    found: dict[str, dict[str, Any]] = {}
    nmap_bin = shutil.which("nmap")
    if nmap_bin:
        try:
            out = subprocess.check_output(
                [nmap_bin, "-sn", "-T4", str(network)],
                text=True,
                stderr=subprocess.DEVNULL,
                timeout=25,
                creationflags=_NO_WINDOW,
            )
            cur_ip: str | None = None
            for line in out.splitlines():
                m_rep = re.match(r"^Nmap scan report for\s+(?:(.+?)\s+\()?(\d{1,3}(?:\.\d{1,3}){3})\)?", line.strip())
                if m_rep:
                    cur_host = (m_rep.group(1) or "").strip() or None
                    cur_ip = m_rep.group(2)
                    try:
                        if ipaddress.IPv4Address(cur_ip) in network:
                            entry = found.setdefault(cur_ip, {})
                            if cur_host and cur_host != cur_ip:
                                short_h = cur_host.split(".")[0].strip()
                                if short_h and not short_h.isdigit():
                                    entry["hostname"] = short_h
                        else:
                            cur_ip = None
                    except ValueError:
                        cur_ip = None
                    continue
                if cur_ip:
                    m_mac = re.match(r"^MAC Address:\s+([0-9A-Fa-f:]{17})(?:\s+\((.+?)\))?", line.strip())
                    if m_mac:
                        mac = normalize_mac(m_mac.group(1))
                        if mac:
                            found[cur_ip]["mac"] = mac
                        vendor = (m_mac.group(2) or "").strip()
                        if vendor and vendor.lower() != "unknown":
                            found[cur_ip]["vendor"] = vendor
        except (OSError, subprocess.SubprocessError):
            pass
    return found


def _parse_port(val: Any, default_port: int) -> int:
    try:
        p = int(val)
        return p if 1 <= p <= 65535 else default_port
    except (TypeError, ValueError):
        return default_port


def _read_settings_file() -> dict[str, Any]:
    if not SETTINGS_PATH.exists():
        return {}
    try:
        raw = json.loads(SETTINGS_PATH.read_text(encoding="utf-8-sig"))
        return raw if isinstance(raw, dict) else {}
    except Exception as exc:
        log(f"Warning: could not read settings file {SETTINGS_PATH}: {exc}")
        return {}


def _write_settings_file(obj: dict[str, Any]) -> None:
    SETTINGS_PATH.parent.mkdir(parents=True, exist_ok=True)
    tmp_name = ""
    with tempfile.NamedTemporaryFile(
        mode="w", encoding="utf-8", dir=str(SETTINGS_PATH.parent), delete=False, suffix=".tmp"
    ) as tmp:
        tmp_name = tmp.name
        json.dump(obj, tmp, indent=2, ensure_ascii=False)
    try:
        if os.name == "posix":
            os.chmod(tmp_name, 0o600)
        os.replace(tmp_name, SETTINGS_PATH)
        if os.name == "posix":
            os.chmod(SETTINGS_PATH, 0o600)
    except Exception:
        if tmp_name and os.path.exists(tmp_name):
            try:
                os.unlink(tmp_name)
            except OSError:
                pass
        raise


def _apply_runtime_settings_locked(saved: dict[str, Any]) -> None:
    global _asus, _scan_interval, _live_poll_seconds, _auto_backup_hours, _wan_monitor_enabled
    global _alert_settings, _maclookup_settings, _integrations_settings, _security_settings
    global _live_cache_ts, _live_cache_payload
    scan_val = saved.get("scanIntervalSeconds")
    if scan_val is not None:
        try:
            _scan_interval = max(0, min(86400, int(scan_val)))
        except (TypeError, ValueError):
            _scan_interval = max(0, SCAN_INTERVAL_SECONDS)
    else:
        _scan_interval = max(0, SCAN_INTERVAL_SECONDS)

    live_val = saved.get("livePollSeconds")
    if live_val is not None:
        try:
            _live_poll_seconds = max(2, min(30, int(live_val)))
        except (TypeError, ValueError):
            _live_poll_seconds = 3
    else:
        _live_poll_seconds = 3

    abh_raw = saved.get("autoBackupHours")
    if abh_raw is not None and not isinstance(abh_raw, bool):
        try:
            abh_int = int(abh_raw)
            _auto_backup_hours = abh_int if abh_int in (0, 24, 168) else 0
        except (TypeError, ValueError):
            _auto_backup_hours = 0
    else:
        _auto_backup_hours = 0

    try:
        mb = int(saved.get("maxBackups") or 10)
        _backups.max_keep = max(3, min(100, mb))
    except (TypeError, ValueError):
        _backups.max_keep = 10

    if "wanMonitorEnabled" in saved and saved.get("wanMonitorEnabled") is not None:
        _wan_monitor_enabled = bool(saved.get("wanMonitorEnabled"))
    else:
        _wan_monitor_enabled = True

    defaults = _default_alert_settings()
    raw_alerts = saved.get("alerts") if isinstance(saved.get("alerts"), dict) else {}
    prov = str(raw_alerts.get("provider") or defaults["provider"]).strip().lower()
    if prov not in ALERT_PROVIDERS:
        prov = defaults["provider"]
    try:
        cooldown = max(0, min(1440, int(raw_alerts.get("cooldownMinutes", defaults["cooldownMinutes"]))))
    except (TypeError, ValueError):
        cooldown = defaults["cooldownMinutes"]
    _alert_settings = {
        "enabled": bool(raw_alerts.get("enabled", defaults["enabled"])),
        "provider": prov,
        "webhookUrl": str(raw_alerts.get("webhookUrl") or "").strip(),
        "telegramChatId": str(raw_alerts.get("telegramChatId") or "").strip(),
        "authToken": str(raw_alerts.get("authToken") or "").strip(),
        "onNewMac": bool(raw_alerts.get("onNewMac", defaults["onNewMac"])),
        "onCriticalOffline": bool(raw_alerts.get("onCriticalOffline", defaults["onCriticalOffline"])),
        "onWanDown": bool(raw_alerts.get("onWanDown", defaults["onWanDown"])),
        "onRoam": bool(raw_alerts.get("onRoam", defaults["onRoam"])),
        "onServiceDown": bool(raw_alerts.get("onServiceDown", defaults["onServiceDown"])),
        "onBaselineDrift": bool(raw_alerts.get("onBaselineDrift", defaults["onBaselineDrift"])),
        "cooldownMinutes": cooldown,
    }

    mac_defaults = _default_maclookup_settings()
    raw_mac = saved.get("maclookup") if isinstance(saved.get("maclookup"), dict) else {}
    try:
        mac_ttl = max(1, min(365, int(raw_mac.get("cacheTtlDays", mac_defaults["cacheTtlDays"]))))
    except (TypeError, ValueError):
        mac_ttl = mac_defaults["cacheTtlDays"]
    raw_api_key = raw_mac.get("apiKey")
    _maclookup_settings = {
        "enabled": bool(raw_mac.get("enabled", mac_defaults["enabled"])),
        "autoEnrich": bool(raw_mac.get("autoEnrich", mac_defaults["autoEnrich"])),
        "cacheTtlDays": mac_ttl,
        "apiKey": str(raw_api_key).strip() if raw_api_key is not None else "",
    }

    raw_int = saved.get("integrations") if isinstance(saved.get("integrations"), dict) else {}
    raw_prusa_host = raw_int.get("prusaHost")
    raw_prusa_key = raw_int.get("prusaApiKey")
    raw_tn_host = raw_int.get("truenasHost")
    raw_tn_key = raw_int.get("truenasApiKey")
    _integrations_settings = {
        "prusaHost": str(raw_prusa_host).strip() if raw_prusa_host is not None else "",
        "prusaApiKey": str(raw_prusa_key).strip() if raw_prusa_key is not None else "",
        "truenasHost": str(raw_tn_host).strip() if raw_tn_host is not None else "",
        "truenasApiKey": str(raw_tn_key).strip() if raw_tn_key is not None else "",
        "windowsHost": str(raw_int.get("windowsHost") or "").strip(),
        "windowsPort": int(raw_int.get("windowsPort") or 22),
        "windowsUser": str(raw_int.get("windowsUser") or "").strip(),
        "windowsPass": str(raw_int.get("windowsPass") or "").strip(),
    }

    raw_sec = saved.get("security") if isinstance(saved.get("security"), dict) else {}
    raw_pin_hash = raw_sec.get("pinHash")
    raw_api_hash = str(raw_sec.get("apiKeyHash") or "").strip()
    _auth.set_api_key_hash(raw_api_hash)
    _security_settings = {
        "pinHash": str(raw_pin_hash).strip() if raw_pin_hash is not None else "",
        "readOnlyDefault": bool(raw_sec.get("readOnlyDefault", False)),
        "apiKeyHash": raw_api_hash,
        "apiKeyPrefix": str(raw_sec.get("apiKeyPrefix") or ""),
        # v5.8.9 never copied this key into memory, so the "Require Sign-In" toggle had no effect.
        # Default is now ON (new installs and upgrades); an admin can still switch it off.
        "requireLogin": bool(raw_sec.get("requireLogin", True)),
    }

    with _live_cache_lock:
        _live_cache_ts = 0.0
        _live_cache_payload = None

    if AsusConfig and AsusClient:
        env_cfg = AsusConfig.from_env()
        sa = saved.get("asus") if isinstance(saved.get("asus"), dict) else {}
        host = str(sa["host"] or "").strip() if "host" in sa else env_cfg.host
        https = bool(sa["https"]) if "https" in sa else env_cfg.https
        fallback_port = 8443 if https else 80
        port = _parse_port(sa["port"], fallback_port) if "port" in sa else env_cfg.port
        verify_ssl = bool(sa["verifySsl"]) if "verifySsl" in sa else env_cfg.verify_ssl
        user = (str(sa["user"] or "").strip() or "admin") if "user" in sa else env_cfg.user
        password = str(sa["password"] or "") if "password" in sa else env_cfg.password
        auto_roam = bool(sa["autoRoam"]) if "autoRoam" in sa else env_cfg.auto_roam

        merged = AsusConfig(
            host=host,
            https=https,
            port=port,
            verify_ssl=verify_ssl,
            user=user,
            password=password,
            timeout_sec=env_cfg.timeout_sec,
            auto_roam=auto_roam,
        )
        if _asus is None:
            _asus = AsusClient(merged)
        else:
            _asus.update_config(merged)
        _last_asus_status["configured"] = _asus.is_configured
        _last_asus_status["host"] = _asus.cfg.host
        _last_asus_status["autoRoam"] = _asus.cfg.auto_roam

    env_d = DirigeraConfig.from_env()
    sd = saved.get("dirigera") if isinstance(saved.get("dirigera"), dict) else {}
    d_host = str(sd["host"] or "").strip() if "host" in sd else env_d.host
    d_port = _parse_port(sd["port"], 8443) if "port" in sd else env_d.port
    d_token = str(sd["token"] or "").strip() if "token" in sd else env_d.token
    d_enabled = bool(sd["enabled"]) if "enabled" in sd else env_d.enabled
    d_sync_map = bool(sd["syncToMap"]) if "syncToMap" in sd else env_d.sync_to_map
    d_auto_scan = bool(sd["autoSyncOnScan"]) if "autoSyncOnScan" in sd else env_d.auto_sync_on_scan
    d_verify_ssl = bool(sd["verifySsl"]) if "verifySsl" in sd else env_d.verify_ssl

    _dirigera.update_config(DirigeraConfig(
        host=d_host,
        port=d_port,
        token=d_token,
        enabled=d_enabled,
        verify_ssl=d_verify_ssl,
        sync_to_map=d_sync_map,
        auto_sync_on_scan=d_auto_scan,
        timeout_sec=env_d.timeout_sec,
    ))
    _last_dirigera_status["configured"] = _dirigera.is_configured

    env_hue = HueConfig.from_env()
    shue = saved.get("hue") if isinstance(saved.get("hue"), dict) else {}
    h_host = str(shue["host"] or "").strip() if "host" in shue else env_hue.host
    h_port = _parse_port(shue["port"], 443) if "port" in shue else env_hue.port
    h_key = str(shue["appKey"] or "").strip() if "appKey" in shue else env_hue.app_key
    h_enabled = bool(shue["enabled"]) if "enabled" in shue else env_hue.enabled
    h_sync_map = bool(shue["syncToMap"]) if "syncToMap" in shue else env_hue.sync_to_map
    h_auto_scan = bool(shue["autoSyncOnScan"]) if "autoSyncOnScan" in shue else env_hue.auto_sync_on_scan
    h_verify_ssl = bool(shue["verifySsl"]) if "verifySsl" in shue else env_hue.verify_ssl

    _hue.update_config(HueConfig(
        host=h_host,
        port=h_port,
        app_key=h_key,
        enabled=h_enabled,
        verify_ssl=h_verify_ssl,
        sync_to_map=h_sync_map,
        auto_sync_on_scan=h_auto_scan,
        timeout_sec=env_hue.timeout_sec,
    ))
    _last_hue_status["configured"] = _hue.is_configured

    env_sag = SagemcomConfig.from_env()
    ssag = saved.get("sagemcom") if isinstance(saved.get("sagemcom"), dict) else {}
    s_host = str(ssag["host"] or "").strip() if "host" in ssag else env_sag.host
    s_https = bool(ssag["https"]) if "https" in ssag else env_sag.https
    s_port = _parse_port(ssag["port"], 443 if s_https else 80) if "port" in ssag else env_sag.port
    s_user = str(ssag["user"] or "").strip() if "user" in ssag else env_sag.user
    s_pass = str(ssag["password"] or "") if "password" in ssag else env_sag.password
    s_enc = str(ssag["encryption"] or "auto").strip().lower() if "encryption" in ssag else env_sag.encryption
    s_enabled = bool(ssag["enabled"]) if "enabled" in ssag else env_sag.enabled
    s_auto = bool(ssag["autoSyncOnScan"]) if "autoSyncOnScan" in ssag else env_sag.auto_sync_on_scan
    _sagemcom.update_config(SagemcomConfig(
        enabled=s_enabled,
        host=s_host,
        port=s_port,
        https=s_https,
        verify_ssl=False,
        user=s_user,
        password=s_pass,
        encryption=s_enc,
        auto_sync_on_scan=s_auto,
        timeout_sec=env_sag.timeout_sec,
    ))
    _last_sagemcom_status["configured"] = _sagemcom.is_configured

    sha = saved.get("homeAssistant") if isinstance(saved.get("homeAssistant"), dict) else {}
    _ha.update_config(HaConfig(
        enabled=bool(sha.get("enabled", False)),
        host=str(sha.get("host") or "").strip(),
        port=_parse_port(sha.get("port"), 8123),
        https=bool(sha.get("https", False)),
        verify_ssl=bool(sha.get("verifySsl", False)),
        token=str(sha.get("token") or "").strip(),
        sync_to_map=bool(sha.get("syncToMap", True)),
        auto_on_scan=bool(sha.get("autoSyncOnScan", False)),
    ))
    _last_ha_status["configured"] = _ha.is_configured

    ssnmp = saved.get("snmp") if isinstance(saved.get("snmp"), dict) else {}
    env_snmp = SnmpConfig.from_env()
    _snmp_cfg.enabled = bool(ssnmp.get("enabled", env_snmp.enabled))
    _snmp_cfg.community = str(ssnmp.get("community") or env_snmp.community or "public").strip()
    _snmp_cfg.version = str(ssnmp.get("version") or env_snmp.version or "v2c").strip().lower()
    _snmp_cfg.port = _parse_port(ssnmp.get("port"), env_snmp.port)
    _snmp_cfg.timeout_sec = max(0.5, min(15.0, float(ssnmp.get("timeoutSec") or env_snmp.timeout_sec or 2.5)))
    _snmp_cfg.auto_sync_on_scan = bool(ssnmp.get("autoSyncOnScan", False))
    _snmp_cfg.queries = list(ssnmp.get("queries") or []) if isinstance(ssnmp.get("queries"), list) else []
    _last_snmp_status["enabled"] = _snmp_cfg.enabled

    silo = saved.get("ilo") if isinstance(saved.get("ilo"), dict) else {}
    env_ilo = IloConfig.from_env()
    _ilo.update_config(IloConfig(
        enabled=bool(silo["enabled"]) if "enabled" in silo else env_ilo.enabled,
        host=str(silo.get("host") or "").strip() if "host" in silo else env_ilo.host,
        port=_parse_port(silo.get("port"), env_ilo.port),
        user=str(silo.get("user") or "").strip() if "user" in silo else env_ilo.user,
        password=str(silo.get("password") or "") if "password" in silo else env_ilo.password,
        verify_ssl=bool(silo.get("verifySsl", env_ilo.verify_ssl)),
        auto_sync_on_scan=bool(silo.get("autoSyncOnScan", False)),
        timeout_sec=env_ilo.timeout_sec,
    ))
    _last_ilo_status["configured"] = _ilo.is_configured

    sswos = saved.get("swos") if isinstance(saved.get("swos"), dict) else {}
    env_swos = SwosConfig.from_env()
    _swos_switches.clear()
    if isinstance(sswos.get("switches"), list):
        for idx, item in enumerate(sswos["switches"]):
            if isinstance(item, dict) and str(item.get("host") or "").strip():
                _swos_switches.append({
                    "id": str(item.get("id") or f"swos-{idx + 1}"),
                    "name": str(item.get("name") or "").strip(),
                    "host": str(item.get("host") or "").strip(),
                    "port": _parse_port(item.get("port"), 80),
                    "user": str(item.get("user") or "admin").strip() or "admin",
                    "password": str(item.get("password") or ""),
                })
    elif str(sswos.get("host") or env_swos.host or "").strip():
        _swos_switches.append({
            "id": "swos-1",
            "name": "",
            "host": str(sswos.get("host") or env_swos.host).strip(),
            "port": _parse_port(sswos.get("port"), env_swos.port),
            "user": str(sswos.get("user") or env_swos.user or "admin").strip() or "admin",
            "password": str(sswos.get("password") or env_swos.password or ""),
        })
    _swos.update_config(SwosConfig(
        enabled=bool(sswos["enabled"]) if "enabled" in sswos else env_swos.enabled,
        host=_swos_switches[0]["host"] if _swos_switches else (str(sswos.get("host") or "").strip() if "host" in sswos else env_swos.host),
        port=_swos_switches[0]["port"] if _swos_switches else (_parse_port(sswos.get("port"), env_swos.port)),
        user=_swos_switches[0]["user"] if _swos_switches else (str(sswos.get("user") or "admin").strip() or "admin"),
        password=_swos_switches[0]["password"] if _swos_switches else (str(sswos.get("password") or "") if "password" in sswos else env_swos.password),
        auto_sync_on_scan=bool(sswos.get("autoSyncOnScan", False)),
        timeout_sec=env_swos.timeout_sec,
    ))
    _last_swos_status["configured"] = bool(_swos.cfg.enabled and any(s.get("host") and s.get("password") for s in _swos_switches))

    sros = saved.get("routeros") if isinstance(saved.get("routeros"), dict) else {}
    _routeros_devices.clear()
    for idx, item in enumerate(sros.get("devices") or [] if isinstance(sros.get("devices"), list) else []):
        if isinstance(item, dict) and str(item.get("host") or "").strip():
            _routeros_devices.append({
                "id": str(item.get("id") or f"ros-{idx + 1}"),
                "name": str(item.get("name") or "").strip(),
                "host": str(item.get("host") or "").strip(),
                "port": _parse_port(item.get("port"), 443),
                "mode": str(item.get("mode") or "rest").strip().lower(),
                "https": bool(item.get("https", True)),
                "verifySsl": bool(item.get("verifySsl", False)),
                "user": str(item.get("user") or "admin").strip() or "admin",
                "password": str(item.get("password") or ""),
            })
    _routeros.update_config(RouterOsConfig(
        enabled=bool(sros.get("enabled", False)),
        auto_sync_on_scan=bool(sros.get("autoSyncOnScan", False)),
    ))
    _last_routeros_status["configured"] = bool(_routeros.cfg.enabled and any(d.get("host") and d.get("password") for d in _routeros_devices))

    sneb = saved.get("nebula") if isinstance(saved.get("nebula"), dict) else {}
    env_neb = NebulaConfig.from_env()
    _nebula.update_config(NebulaConfig(
        enabled=bool(sneb["enabled"]) if "enabled" in sneb else env_neb.enabled,
        api_key=str(sneb.get("apiKey") or "") if "apiKey" in sneb else env_neb.api_key,
        org_id=str(sneb.get("orgId") or "").strip() if "orgId" in sneb else env_neb.org_id,
        site_id=str(sneb.get("siteId") or "").strip() if "siteId" in sneb else env_neb.site_id,
        base_url=str(sneb.get("baseUrl") or env_neb.base_url).strip() or env_neb.base_url,
        auto_sync_on_scan=bool(sneb.get("autoSyncOnScan", False)),
        timeout_sec=env_neb.timeout_sec,
    ))
    _last_nebula_status["configured"] = _nebula.is_configured

    sar = saved.get("aruba") if isinstance(saved.get("aruba"), dict) else {}
    _aruba_switches.clear()
    for idx, item in enumerate(sar.get("switches") or [] if isinstance(sar.get("switches"), list) else []):
        if isinstance(item, dict) and str(item.get("host") or "").strip():
            _aruba_switches.append({
                "id": str(item.get("id") or f"aruba-{idx + 1}"),
                "name": str(item.get("name") or "").strip(),
                "host": str(item.get("host") or "").strip(),
                "port": _parse_port(item.get("port"), 443),
                "https": bool(item.get("https", True)),
                "verifySsl": bool(item.get("verifySsl", False)),
                "user": str(item.get("user") or "admin").strip() or "admin",
                "password": str(item.get("password") or ""),
            })
    _aruba.update_config(ArubaConfig(
        enabled=bool(sar.get("enabled", False)),
        auto_sync_on_scan=bool(sar.get("autoSyncOnScan", False)),
    ))
    _last_aruba_status["configured"] = bool(_aruba.cfg.enabled and any(s.get("host") and s.get("password") for s in _aruba_switches))

    sac = saved.get("arubaCentral") if isinstance(saved.get("arubaCentral"), dict) else {}
    env_ac = ArubaCentralConfig.from_env()
    _aruba_central.update_config(ArubaCentralConfig(
        enabled=bool(sac["enabled"]) if "enabled" in sac else env_ac.enabled,
        base_url=str(sac.get("baseUrl") or env_ac.base_url).strip() or env_ac.base_url,
        access_token=str(sac.get("accessToken") or "") if "accessToken" in sac else env_ac.access_token,
        client_id=str(sac.get("clientId") or "").strip() if "clientId" in sac else env_ac.client_id,
        client_secret=str(sac.get("clientSecret") or "") if "clientSecret" in sac else env_ac.client_secret,
        refresh_token=str(sac.get("refreshToken") or "") if "refreshToken" in sac else env_ac.refresh_token,
        auto_sync_on_scan=bool(sac.get("autoSyncOnScan", False)),
        timeout_sec=env_ac.timeout_sec,
    ))
    _last_aruba_central_status["configured"] = _aruba_central.is_configured

    shomey = saved.get("homey") if isinstance(saved.get("homey"), dict) else {}
    env_hm = HomeyConfig.from_env()
    hm_https = bool(shomey["https"]) if "https" in shomey else env_hm.https
    _homey.update_config(HomeyConfig(
        enabled=bool(shomey["enabled"]) if "enabled" in shomey else env_hm.enabled,
        host=str(shomey.get("host") or "").strip() if "host" in shomey else env_hm.host,
        port=_parse_port(shomey.get("port"), 443 if hm_https else 80) if "port" in shomey else env_hm.port,
        https=hm_https,
        verify_ssl=bool(shomey.get("verifySsl", env_hm.verify_ssl)),
        token=str(shomey.get("token") or "") if "token" in shomey else env_hm.token,
        sync_to_map=bool(shomey.get("syncToMap", True)),
        auto_sync_on_scan=bool(shomey.get("autoSyncOnScan", False)),
        timeout_sec=env_hm.timeout_sec,
    ))
    _last_homey_status["configured"] = _homey.is_configured


def load_runtime_settings() -> None:
    with _settings_lock:
        _apply_runtime_settings_locked(_read_settings_file())


def _get_gdrive_cfg() -> dict[str, Any]:
    raw = _read_settings_file().get("googleDrive")
    return dict(raw) if isinstance(raw, dict) else {}


def _get_sanitized_settings() -> dict[str, Any]:
    with _settings_lock:
        interval = _scan_interval
        live_poll = _live_poll_seconds
        auto_backup_hours = _auto_backup_hours
        wan_monitor_enabled = _wan_monitor_enabled
        alerts_cfg = dict(_alert_settings)
        mac_cfg = dict(_maclookup_settings)
        int_cfg = dict(_integrations_settings)
        sec_cfg = dict(_security_settings)
    webhook_url = alerts_cfg.get("webhookUrl") or ""
    auth_token = alerts_cfg.get("authToken") or ""
    mac_cache_count = _mac_lookup.cache_count()
    return {
        "ok": True,
        "platform": sys.platform,
        "asusSupported": bool(_asus is not None),
        "settingsPath": str(SETTINGS_PATH),
        "asus": {
            "enabled": bool((_read_settings_file().get("asus") or {}).get("enabled", bool(_asus and _asus.is_configured))),
            "host": _asus.cfg.host if _asus else "",
            "port": _asus.cfg.port if _asus else 8443,
            "https": bool(_asus.cfg.https) if _asus else True,
            "verifySsl": bool(_asus.cfg.verify_ssl) if _asus else False,
            "user": _asus.cfg.user if _asus else "admin",
            "hasPassword": bool(_asus and _asus.cfg.password),
            "autoRoam": bool(_asus.cfg.auto_roam) if _asus else True,
            "configured": bool(_asus and _asus.is_configured),
            "connected": bool(_last_asus_status.get("connected")),
            "lastSyncAt": _last_asus_status.get("lastSyncAt"),
            "lastError": _last_asus_status.get("lastError"),
        },
        "scanIntervalSeconds": interval,
        "livePollSeconds": live_poll,
        "autoBackupHours": auto_backup_hours,
        "maxBackups": int(getattr(_backups, "max_keep", 10)),
        "cloudAutoBackupHours": int(_read_settings_file().get("cloudAutoBackupHours") or 0),
        "dnsBlockerProvider": str(_read_settings_file().get("dnsBlockerProvider") or "none"),
        "dnsBlockerUrl": str(_read_settings_file().get("dnsBlockerUrl") or ""),
        "dnsBlockerUser": str(_read_settings_file().get("dnsBlockerUser") or ""),
        "dnsBlockerHasSecret": bool(_read_settings_file().get("dnsBlockerSecret")),
        "googleDrive": (lambda gd: {
            "enabled": bool(gd.get("enabled", False)),
            "clientId": str(gd.get("clientId") or ""),
            "hasClientSecret": bool(gd.get("clientSecret")),
            "hasRefreshToken": bool(gd.get("refreshToken")),
            "hasAccessToken": bool(gd.get("accessToken")),
            "folderId": str(gd.get("folderId") or ""),
            "configured": bool(
                (gd.get("clientId") and gd.get("clientSecret") and gd.get("refreshToken"))
                or gd.get("accessToken")
            ),
        })(_get_gdrive_cfg()),
        "wanMonitorEnabled": bool(wan_monitor_enabled),
        "alerts": {
            "enabled": bool(alerts_cfg.get("enabled")),
            "provider": alerts_cfg.get("provider") or "discord",
            "hasWebhookUrl": bool(webhook_url),
            "webhookMasked": mask_webhook_url(webhook_url) if webhook_url else "",
            "telegramChatId": alerts_cfg.get("telegramChatId") or "",
            "hasAuthToken": bool(auth_token),
            "onNewMac": bool(alerts_cfg.get("onNewMac", True)),
            "onCriticalOffline": bool(alerts_cfg.get("onCriticalOffline", True)),
            "onWanDown": bool(alerts_cfg.get("onWanDown", True)),
            "onRoam": bool(alerts_cfg.get("onRoam", False)),
            "onServiceDown": bool(alerts_cfg.get("onServiceDown", True)),
            "onBaselineDrift": bool(alerts_cfg.get("onBaselineDrift", False)),
            "cooldownMinutes": int(alerts_cfg.get("cooldownMinutes", 15)),
        },
        "maclookup": {
            "enabled": bool(mac_cfg.get("enabled", True)),
            "autoEnrich": bool(mac_cfg.get("autoEnrich", True)),
            "cacheTtlDays": int(mac_cfg.get("cacheTtlDays", 30)),
            "hasApiKey": bool(mac_cfg.get("apiKey")),
            "cacheCount": mac_cache_count,
        },
        "integrations": {
            "prusaEnabled": bool(int_cfg.get("prusaEnabled", bool(int_cfg.get("prusaHost")))),
            "prusaHost": int_cfg.get("prusaHost") or "",
            "hasPrusaApiKey": bool(int_cfg.get("prusaApiKey")),
            "truenasEnabled": bool(int_cfg.get("truenasEnabled", bool(int_cfg.get("truenasHost")))),
            "truenasHost": int_cfg.get("truenasHost") or "",
            "hasTruenasApiKey": bool(int_cfg.get("truenasApiKey")),
            "windowsEnabled": bool(int_cfg.get("windowsEnabled", bool(int_cfg.get("windowsHost") or int_cfg.get("windowsServers")))),
            "windowsHost": int_cfg.get("windowsHost") or "",
            "windowsPort": int(int_cfg.get("windowsPort") or 22),
            "windowsUser": int_cfg.get("windowsUser") or "",
            "hasWindowsPass": bool(int_cfg.get("windowsPass")),
            "windowsServers": [
                {
                    "host": str(ws.get("host") or ""),
                    "port": int(ws.get("port") or 22),
                    "user": str(ws.get("user") or ""),
                    "hasPass": bool(ws.get("pass")),
                }
                for ws in (int_cfg.get("windowsServers") or [])
                if isinstance(ws, dict) and str(ws.get("host") or "").strip()
            ],
        },
        "security": {
            "pinEnabled": bool(sec_cfg.get("pinHash")),
            "readOnlyDefault": bool(sec_cfg.get("readOnlyDefault", False)),
            "hasApiKey": bool(sec_cfg.get("apiKeyHash")),
            "apiKeyPrefix": str(sec_cfg.get("apiKeyPrefix") or ""),
        },
        "dirigera": {
            "enabled": bool(_dirigera.cfg.enabled),
            "host": _dirigera.cfg.host,
            "port": int(_dirigera.cfg.port),
            "hasToken": bool(_dirigera.cfg.token),
            "configured": bool(_dirigera.is_configured),
            "syncToMap": bool(_dirigera.cfg.sync_to_map),
            "autoSyncOnScan": bool(_dirigera.cfg.auto_sync_on_scan),
            "connected": bool(_last_dirigera_status.get("connected")),
            "lastSyncAt": _last_dirigera_status.get("lastSyncAt"),
            "lastError": _last_dirigera_status.get("lastError"),
            "hubName": _last_dirigera_status.get("hubName") or "",
            "firmwareVersion": _last_dirigera_status.get("firmwareVersion") or "",
            "totalDevices": int(_last_dirigera_status.get("totalDevices") or 0),
            "reachableDevices": int(_last_dirigera_status.get("reachableDevices") or 0),
        },
        "hue": {
            "enabled": bool(_hue.cfg.enabled),
            "host": _hue.cfg.host,
            "port": int(_hue.cfg.port),
            "hasAppKey": bool(_hue.cfg.app_key),
            "configured": bool(_hue.is_configured),
            "syncToMap": bool(_hue.cfg.sync_to_map),
            "autoSyncOnScan": bool(_hue.cfg.auto_sync_on_scan),
            "connected": bool(_last_hue_status.get("connected")),
            "lastSyncAt": _last_hue_status.get("lastSyncAt"),
            "lastError": _last_hue_status.get("lastError"),
            "hubName": _last_hue_status.get("hubName") or "",
            "firmwareVersion": _last_hue_status.get("firmwareVersion") or "",
            "totalDevices": int(_last_hue_status.get("totalDevices") or 0),
            "reachableDevices": int(_last_hue_status.get("reachableDevices") or 0),
        },
        "sagemcom": {
            "enabled": bool(_sagemcom.cfg.enabled),
            "host": _sagemcom.cfg.host,
            "port": int(_sagemcom.cfg.port),
            "https": bool(_sagemcom.cfg.https),
            "user": _sagemcom.cfg.user,
            "hasPassword": bool(_sagemcom.cfg.password),
            "encryption": _sagemcom.cfg.encryption,
            "configured": bool(_sagemcom.is_configured),
            "autoSyncOnScan": bool(_sagemcom.cfg.auto_sync_on_scan),
            "connected": bool(_last_sagemcom_status.get("connected")),
            "lastSyncAt": _last_sagemcom_status.get("lastSyncAt"),
            "lastError": _last_sagemcom_status.get("lastError"),
            "model": _last_sagemcom_status.get("model") or "",
            "firmwareVersion": _last_sagemcom_status.get("firmwareVersion") or "",
            "dsCount": int(_last_sagemcom_status.get("dsCount") or 0),
            "usCount": int(_last_sagemcom_status.get("usCount") or 0),
        },
        "snmp": {
            "enabled": bool(_snmp_cfg.enabled),
            "hasCommunity": bool(_snmp_cfg.community),
            "version": _snmp_cfg.version,
            "port": int(_snmp_cfg.port),
            "timeoutSec": float(_snmp_cfg.timeout_sec),
            "autoSyncOnScan": bool(_snmp_cfg.auto_sync_on_scan),
            "queries": [
                {
                    "id": str(q.get("id") or ""),
                    "nodeId": str(q.get("nodeId") or ""),
                    "host": str(q.get("host") or ""),
                    "label": str(q.get("label") or ""),
                    "oid": str(q.get("oid") or ""),
                    "hasCommunity": bool(q.get("community")),
                    "unit": str(q.get("unit") or ""),
                }
                for q in (_snmp_cfg.queries or [])
                if isinstance(q, dict)
            ],
            "lastSyncAt": _last_snmp_status.get("lastSyncAt"),
            "lastError": _last_snmp_status.get("lastError"),
            "polledDevices": int(_last_snmp_status.get("polledDevices") or 0),
        },
        "ilo": {
            "enabled": bool(_ilo.cfg.enabled),
            "host": _ilo.cfg.host,
            "port": int(_ilo.cfg.port),
            "user": _ilo.cfg.user,
            "hasPassword": bool(_ilo.cfg.password),
            "verifySsl": bool(_ilo.cfg.verify_ssl),
            "configured": bool(_ilo.is_configured),
            "autoSyncOnScan": bool(_ilo.cfg.auto_sync_on_scan),
            "connected": bool(_last_ilo_status.get("connected")),
            "lastSyncAt": _last_ilo_status.get("lastSyncAt"),
            "lastError": _last_ilo_status.get("lastError"),
            "model": _last_ilo_status.get("model") or "",
            "iloVersion": _last_ilo_status.get("iloVersion") or "",
            "health": _last_ilo_status.get("health") or "",
        },
        "swos": {
            "enabled": bool(_swos.cfg.enabled),
            "host": _swos.cfg.host,
            "port": int(_swos.cfg.port),
            "user": _swos.cfg.user,
            "hasPassword": bool(_swos.cfg.password),
            "switches": [
                {
                    "id": str(s.get("id") or ""),
                    "name": str(s.get("name") or ""),
                    "host": str(s.get("host") or ""),
                    "port": int(s.get("port") or 80),
                    "user": str(s.get("user") or "admin"),
                    "hasPassword": bool(s.get("password")),
                }
                for s in _swos_switches
            ],
            "configured": bool(_last_swos_status.get("configured") or _swos.is_configured),
            "autoSyncOnScan": bool(_swos.cfg.auto_sync_on_scan),
            "connected": bool(_last_swos_status.get("connected")),
            "lastSyncAt": _last_swos_status.get("lastSyncAt"),
            "lastError": _last_swos_status.get("lastError"),
            "board": _last_swos_status.get("board") or "",
            "version": _last_swos_status.get("version") or "",
            "upCount": int(_last_swos_status.get("upCount") or 0),
            "portCount": int(_last_swos_status.get("portCount") or 0),
        },
        "routeros": {
            "enabled": bool(_routeros.cfg.enabled),
            "autoSyncOnScan": bool(_routeros.cfg.auto_sync_on_scan),
            "configured": bool(_last_routeros_status.get("configured")),
            "connected": bool(_last_routeros_status.get("connected")),
            "lastSyncAt": _last_routeros_status.get("lastSyncAt"),
            "lastError": _last_routeros_status.get("lastError"),
            "syncedCount": int(_last_routeros_status.get("syncedCount") or 0),
            "devices": [
                {
                    "id": str(d.get("id") or ""),
                    "name": str(d.get("name") or ""),
                    "host": str(d.get("host") or ""),
                    "port": int(d.get("port") or 443),
                    "mode": str(d.get("mode") or "rest"),
                    "https": bool(d.get("https", True)),
                    "verifySsl": bool(d.get("verifySsl", False)),
                    "user": str(d.get("user") or "admin"),
                    "hasPassword": bool(d.get("password")),
                }
                for d in _routeros_devices
            ],
        },
        "nebula": {
            "enabled": bool(_nebula.cfg.enabled),
            "orgId": _nebula.cfg.org_id,
            "siteId": _nebula.cfg.site_id,
            "hasApiKey": bool(_nebula.cfg.api_key),
            "configured": bool(_nebula.is_configured),
            "autoSyncOnScan": bool(_nebula.cfg.auto_sync_on_scan),
            "connected": bool(_last_nebula_status.get("connected")),
            "lastSyncAt": _last_nebula_status.get("lastSyncAt"),
            "lastError": _last_nebula_status.get("lastError"),
            "deviceCount": int(_last_nebula_status.get("deviceCount") or 0),
        },
        "aruba": {
            "enabled": bool(_aruba.cfg.enabled),
            "autoSyncOnScan": bool(_aruba.cfg.auto_sync_on_scan),
            "configured": bool(_last_aruba_status.get("configured")),
            "connected": bool(_last_aruba_status.get("connected")),
            "lastSyncAt": _last_aruba_status.get("lastSyncAt"),
            "lastError": _last_aruba_status.get("lastError"),
            "syncedCount": int(_last_aruba_status.get("syncedCount") or 0),
            "switches": [
                {
                    "id": str(s.get("id") or ""),
                    "name": str(s.get("name") or ""),
                    "host": str(s.get("host") or ""),
                    "port": int(s.get("port") or 443),
                    "https": bool(s.get("https", True)),
                    "verifySsl": bool(s.get("verifySsl", False)),
                    "user": str(s.get("user") or "admin"),
                    "hasPassword": bool(s.get("password")),
                }
                for s in _aruba_switches
            ],
        },
        "arubaCentral": {
            "enabled": bool(_aruba_central.cfg.enabled),
            "baseUrl": _aruba_central.cfg.base_url,
            "hasAccessToken": bool(_aruba_central.cfg.access_token),
            "clientId": _aruba_central.cfg.client_id,
            "hasClientSecret": bool(_aruba_central.cfg.client_secret),
            "hasRefreshToken": bool(_aruba_central.cfg.refresh_token),
            "configured": bool(_aruba_central.is_configured),
            "autoSyncOnScan": bool(_aruba_central.cfg.auto_sync_on_scan),
            "connected": bool(_last_aruba_central_status.get("connected")),
            "lastSyncAt": _last_aruba_central_status.get("lastSyncAt"),
            "lastError": _last_aruba_central_status.get("lastError"),
            "apCount": int(_last_aruba_central_status.get("apCount") or 0),
        },
        "homey": {
            "enabled": bool(_homey.cfg.enabled),
            "host": _homey.cfg.host,
            "port": int(_homey.cfg.port),
            "https": bool(_homey.cfg.https),
            "verifySsl": bool(_homey.cfg.verify_ssl),
            "hasToken": bool(_homey.cfg.token),
            "syncToMap": bool(_homey.cfg.sync_to_map),
            "autoSyncOnScan": bool(_homey.cfg.auto_sync_on_scan),
            "configured": bool(_homey.is_configured),
            "connected": bool(_last_homey_status.get("connected")),
            "lastSyncAt": _last_homey_status.get("lastSyncAt"),
            "lastError": _last_homey_status.get("lastError"),
            "deviceCount": int(_last_homey_status.get("deviceCount") or 0),
        },
        "uiPreferences": (lambda u: u if isinstance(u, dict) else {})(_read_settings_file().get("uiPreferences")),
        "dnsGuard": (lambda dg: {
            "enabled": bool(dg.get("enabled", bool(dg.get("url")))),
            "type": str(dg.get("type") or "pihole"),
            "url": str(dg.get("url") or ""),
            "hasToken": bool(dg.get("token")),
        })(_read_settings_file().get("dnsGuard") if isinstance(_read_settings_file().get("dnsGuard"), dict) else {}),
        "speedtestTracker": (lambda st_cfg: {
            "enabled": bool(st_cfg.get("enabled", False)),
            "host": str(st_cfg.get("host") or "192.168.0.2"),
            "port": int(st_cfg.get("port") or 80),
            "https": bool(st_cfg.get("https", False)),
            "hasToken": bool(st_cfg.get("token")),
            "autoSyncOnScan": bool(st_cfg.get("autoSyncOnScan", True)),
            "useForIspTest": bool(st_cfg.get("useForIspTest", False)),
        })(_read_settings_file().get("speedtestTracker") if isinstance(_read_settings_file().get("speedtestTracker"), dict) else {}),
        "homeAssistant": {
            "enabled": bool(_ha.cfg.enabled),
            "host": _ha.cfg.host,
            "port": int(_ha.cfg.port),
            "https": bool(_ha.cfg.https),
            "hasToken": bool(_ha.cfg.token),
            "configured": bool(_ha.is_configured),
            "syncToMap": bool(_ha.cfg.sync_to_map),
            "autoSyncOnScan": bool(_ha.cfg.auto_on_scan),
            "connected": bool(_last_ha_status.get("connected")),
            "lastSyncAt": _last_ha_status.get("lastSyncAt"),
            "lastError": _last_ha_status.get("lastError"),
            "locationName": _last_ha_status.get("locationName") or "",
            "version": _last_ha_status.get("version") or "",
            "climateCount": int(_last_ha_status.get("climateCount") or 0),
        },
    }


def update_runtime_settings(payload: dict[str, Any]) -> dict[str, Any]:
    with _settings_lock:
        saved = _read_settings_file()
        if isinstance(payload.get("asus"), dict):
            inc = payload["asus"]
            cur_cfg = _asus.cfg if _asus else (AsusConfig.from_env() if AsusConfig else None)
            sa = dict(saved.get("asus") or {}) if isinstance(saved.get("asus"), dict) else {}

            if "enabled" in inc:
                sa["enabled"] = bool(inc["enabled"])

            if "host" in inc:
                sa["host"] = str(inc["host"] or "").strip()
            elif "host" not in sa and cur_cfg:
                sa["host"] = cur_cfg.host

            if "https" in inc:
                sa["https"] = bool(inc["https"])
            elif "https" not in sa and cur_cfg:
                sa["https"] = cur_cfg.https

            sa_https = bool(sa.get("https", True))
            if "port" in inc:
                sa["port"] = _parse_port(inc["port"], 8443 if sa_https else 80)
            elif "port" not in sa and cur_cfg:
                sa["port"] = cur_cfg.port

            if "verifySsl" in inc:
                sa["verifySsl"] = bool(inc["verifySsl"])
            elif "verifySsl" not in sa and cur_cfg:
                sa["verifySsl"] = cur_cfg.verify_ssl

            if "user" in inc:
                sa["user"] = str(inc["user"] or "").strip() or "admin"
            elif "user" not in sa and cur_cfg:
                sa["user"] = cur_cfg.user

            if "autoRoam" in inc:
                sa["autoRoam"] = bool(inc["autoRoam"])
            elif "autoRoam" not in sa and cur_cfg:
                sa["autoRoam"] = cur_cfg.auto_roam

            if inc.get("clearPassword") is True:
                sa["password"] = ""
            elif "password" in inc and inc["password"] is not None and str(inc["password"]) != "":
                sa["password"] = str(inc["password"])

            saved["asus"] = sa
            _last_asus_status["lastError"] = None

        if "scanIntervalSeconds" in payload:
            try:
                v = max(0, min(86400, int(payload["scanIntervalSeconds"])))
            except (TypeError, ValueError):
                raise ValueError("Invalid scanIntervalSeconds value")
            saved["scanIntervalSeconds"] = v

        if "livePollSeconds" in payload:
            try:
                lv = max(2, min(30, int(payload["livePollSeconds"])))
            except (TypeError, ValueError):
                raise ValueError("Invalid livePollSeconds value")
            saved["livePollSeconds"] = lv

        if isinstance(payload.get("dnsGuard"), dict):
            dg = payload["dnsGuard"]
            cur_dg = saved.get("dnsGuard") if isinstance(saved.get("dnsGuard"), dict) else {}
            saved["dnsGuard"] = {
                "enabled": bool(dg["enabled"]) if "enabled" in dg else bool(cur_dg.get("enabled", bool(dg.get("url") or cur_dg.get("url")))),
                "type": str(dg.get("type") or cur_dg.get("type") or "pihole").strip().lower(),
                "url": str(dg.get("url") or "").strip(),
                "token": str(dg.get("token") or cur_dg.get("token") or "").strip(),
            }

        if isinstance(payload.get("alerts"), dict):
            inc_a = payload["alerts"]
            cur_a = dict(_alert_settings)
            sa_a = dict(saved.get("alerts") or {}) if isinstance(saved.get("alerts"), dict) else {}

            for bkey in ("enabled", "onNewMac", "onCriticalOffline", "onWanDown", "onRoam", "onServiceDown", "onBaselineDrift"):
                if bkey in inc_a:
                    sa_a[bkey] = bool(inc_a[bkey])
                elif bkey not in sa_a:
                    sa_a[bkey] = bool(cur_a.get(bkey))

            if "provider" in inc_a:
                prov = str(inc_a["provider"] or "").strip().lower()
                if prov not in ALERT_PROVIDERS:
                    raise ValueError(f"Invalid alert provider: {prov}")
                sa_a["provider"] = prov
            elif "provider" not in sa_a:
                sa_a["provider"] = cur_a.get("provider", "discord")

            if "telegramChatId" in inc_a:
                sa_a["telegramChatId"] = str(inc_a["telegramChatId"] or "").strip()
            elif "telegramChatId" not in sa_a:
                sa_a["telegramChatId"] = cur_a.get("telegramChatId", "")

            if "cooldownMinutes" in inc_a:
                try:
                    sa_a["cooldownMinutes"] = max(0, min(1440, int(inc_a["cooldownMinutes"])))
                except (TypeError, ValueError):
                    raise ValueError("Invalid cooldownMinutes value")
            elif "cooldownMinutes" not in sa_a:
                sa_a["cooldownMinutes"] = cur_a.get("cooldownMinutes", 15)

            if inc_a.get("clearWebhookUrl") is True:
                sa_a["webhookUrl"] = ""
            elif "webhookUrl" in inc_a and inc_a["webhookUrl"] is not None and str(inc_a["webhookUrl"]).strip() != "":
                sa_a["webhookUrl"] = str(inc_a["webhookUrl"]).strip()

            if inc_a.get("clearAuthToken") is True:
                sa_a["authToken"] = ""
            elif "authToken" in inc_a and inc_a["authToken"] is not None and str(inc_a["authToken"]).strip() != "":
                sa_a["authToken"] = str(inc_a["authToken"]).strip()

            saved["alerts"] = sa_a

        if isinstance(payload.get("maclookup"), dict):
            inc_m = payload["maclookup"]
            cur_m = dict(_maclookup_settings)
            sa_m = dict(saved.get("maclookup") or {}) if isinstance(saved.get("maclookup"), dict) else {}

            for bkey in ("enabled", "autoEnrich"):
                if bkey in inc_m:
                    sa_m[bkey] = bool(inc_m[bkey])
                elif bkey not in sa_m:
                    sa_m[bkey] = bool(cur_m.get(bkey, True))

            if "cacheTtlDays" in inc_m:
                try:
                    sa_m["cacheTtlDays"] = max(1, min(365, int(inc_m["cacheTtlDays"])))
                except (TypeError, ValueError):
                    raise ValueError("Invalid cacheTtlDays value")
            elif "cacheTtlDays" not in sa_m:
                sa_m["cacheTtlDays"] = int(cur_m.get("cacheTtlDays", 30))

            if inc_m.get("clearApiKey") is True:
                sa_m["apiKey"] = ""
            elif "apiKey" in inc_m and inc_m["apiKey"] is not None and str(inc_m["apiKey"]).strip() != "":
                sa_m["apiKey"] = str(inc_m["apiKey"]).strip()
            elif "apiKey" not in sa_m:
                raw_cur_key = cur_m.get("apiKey")
                sa_m["apiKey"] = str(raw_cur_key).strip() if raw_cur_key is not None else ""

            saved["maclookup"] = sa_m

        if "autoBackupHours" in payload:
            raw_abh = payload["autoBackupHours"]
            if raw_abh is None or isinstance(raw_abh, bool):
                raise ValueError("Invalid autoBackupHours value")
            try:
                abh = int(raw_abh)
            except (TypeError, ValueError) as exc:
                raise ValueError("Invalid autoBackupHours value") from exc
            if abh not in (0, 24, 168):
                raise ValueError("autoBackupHours must be 0, 24, or 168")
            saved["autoBackupHours"] = abh

        if "maxBackups" in payload:
            try:
                mb = max(3, min(100, int(payload["maxBackups"] or 10)))
            except (TypeError, ValueError):
                mb = 10
            saved["maxBackups"] = mb
            _backups.max_keep = mb

        if "cloudAutoBackupHours" in payload:
            try:
                cbh = int(payload["cloudAutoBackupHours"] or 0)
            except (TypeError, ValueError):
                cbh = 0
            saved["cloudAutoBackupHours"] = cbh if cbh in (0, 24, 168) else 0

        if "wanMonitorEnabled" in payload and payload["wanMonitorEnabled"] is not None:
            saved["wanMonitorEnabled"] = bool(payload["wanMonitorEnabled"])

        if isinstance(payload.get("integrations"), dict):
            inc_i = payload["integrations"]
            cur_i = dict(_integrations_settings)
            sa_i = dict(saved.get("integrations") or {}) if isinstance(saved.get("integrations"), dict) else {}

            for ek in ("prusaEnabled", "truenasEnabled", "windowsEnabled"):
                if ek in inc_i and inc_i[ek] is not None:
                    sa_i[ek] = bool(inc_i[ek])

            if "prusaHost" in inc_i:
                sa_i["prusaHost"] = str(inc_i["prusaHost"]).strip() if inc_i["prusaHost"] is not None else ""
            elif "prusaHost" not in sa_i:
                sa_i["prusaHost"] = cur_i.get("prusaHost", "")

            if inc_i.get("clearPrusaApiKey") is True:
                sa_i["prusaApiKey"] = ""
            elif "prusaApiKey" in inc_i and inc_i["prusaApiKey"] is not None and str(inc_i["prusaApiKey"]).strip() != "":
                sa_i["prusaApiKey"] = str(inc_i["prusaApiKey"]).strip()
            elif "prusaApiKey" not in sa_i:
                raw_pk = cur_i.get("prusaApiKey")
                sa_i["prusaApiKey"] = str(raw_pk).strip() if raw_pk is not None else ""

            if "truenasHost" in inc_i:
                sa_i["truenasHost"] = str(inc_i["truenasHost"]).strip() if inc_i["truenasHost"] is not None else ""
            elif "truenasHost" not in sa_i:
                sa_i["truenasHost"] = cur_i.get("truenasHost", "")

            if inc_i.get("clearTruenasApiKey") is True:
                sa_i["truenasApiKey"] = ""
            elif "truenasApiKey" in inc_i and inc_i["truenasApiKey"] is not None and str(inc_i["truenasApiKey"]).strip() != "":
                sa_i["truenasApiKey"] = str(inc_i["truenasApiKey"]).strip()
            elif "truenasApiKey" not in sa_i:
                raw_tk = cur_i.get("truenasApiKey")
                sa_i["truenasApiKey"] = str(raw_tk).strip() if raw_tk is not None else ""

            if "windowsHost" in inc_i:
                sa_i["windowsHost"] = str(inc_i["windowsHost"] or "").strip()
            elif "windowsHost" not in sa_i:
                sa_i["windowsHost"] = cur_i.get("windowsHost", "")

            if "windowsPort" in inc_i:
                try:
                    sa_i["windowsPort"] = max(1, min(65535, int(inc_i["windowsPort"] or 22)))
                except (TypeError, ValueError):
                    sa_i["windowsPort"] = 22
            elif "windowsPort" not in sa_i:
                sa_i["windowsPort"] = int(cur_i.get("windowsPort") or 22)

            if "windowsUser" in inc_i:
                sa_i["windowsUser"] = str(inc_i["windowsUser"] or "").strip()
            elif "windowsUser" not in sa_i:
                sa_i["windowsUser"] = cur_i.get("windowsUser", "")

            if inc_i.get("clearWindowsPass") is True:
                sa_i["windowsPass"] = ""
            elif "windowsPass" in inc_i and inc_i["windowsPass"] is not None and str(inc_i["windowsPass"]).strip() != "":
                sa_i["windowsPass"] = str(inc_i["windowsPass"]).strip()
            elif "windowsPass" not in sa_i:
                sa_i["windowsPass"] = str(cur_i.get("windowsPass") or "")

            if isinstance(inc_i.get("windowsServers"), list):
                prev_by_host = {
                    str(w.get("host") or "").strip(): str(w.get("pass") or "")
                    for w in (cur_i.get("windowsServers") or [])
                    if isinstance(w, dict)
                }
                cleaned_ws: list[dict[str, Any]] = []
                for item in inc_i["windowsServers"][:16]:
                    if not isinstance(item, dict):
                        continue
                    wh = str(item.get("host") or "").strip()
                    if not wh:
                        continue
                    try:
                        wp = max(1, min(65535, int(item.get("port") or 22)))
                    except (TypeError, ValueError):
                        wp = 22
                    wu = str(item.get("user") or "").strip()
                    raw_pw = str(item.get("pass") or "").strip()
                    cleaned_ws.append({
                        "host": wh,
                        "port": wp,
                        "user": wu,
                        "pass": raw_pw if raw_pw else prev_by_host.get(wh, ""),
                    })
                sa_i["windowsServers"] = cleaned_ws
            elif "windowsServers" not in sa_i and isinstance(cur_i.get("windowsServers"), list):
                sa_i["windowsServers"] = cur_i["windowsServers"]

            saved["integrations"] = sa_i

        if isinstance(payload.get("security"), dict):
            inc_s = payload["security"]
            cur_s = dict(_security_settings)
            sa_s = dict(saved.get("security") or {}) if isinstance(saved.get("security"), dict) else {}
            if "readOnlyDefault" in inc_s and inc_s["readOnlyDefault"] is not None:
                sa_s["readOnlyDefault"] = bool(inc_s["readOnlyDefault"])
            elif "readOnlyDefault" not in sa_s:
                sa_s["readOnlyDefault"] = bool(cur_s.get("readOnlyDefault", False))
            # PIN changes happen ONLY via /api/auth/set-pin; preserve existing pinHash
            if "pinHash" not in sa_s and cur_s.get("pinHash"):
                sa_s["pinHash"] = cur_s["pinHash"]
            saved["security"] = sa_s

        if isinstance(payload.get("dirigera"), dict):
            inc_d = payload["dirigera"]
            cur_d = _dirigera.cfg
            sa_d = dict(saved.get("dirigera") or {}) if isinstance(saved.get("dirigera"), dict) else {}

            if "host" in inc_d:
                raw_dh = str(inc_d["host"] or "").strip()
                sa_d["host"] = validate_dirigera_host(raw_dh) if raw_dh else ""
            elif "host" not in sa_d:
                sa_d["host"] = cur_d.host

            if "port" in inc_d:
                sa_d["port"] = _parse_port(inc_d["port"], 8443)
            elif "port" not in sa_d:
                sa_d["port"] = cur_d.port

            for py_k, js_k in (("enabled", "enabled"), ("sync_to_map", "syncToMap"), ("auto_sync_on_scan", "autoSyncOnScan")):
                if js_k in inc_d and inc_d[js_k] is not None:
                    sa_d[js_k] = bool(inc_d[js_k])
                elif js_k not in sa_d:
                    sa_d[js_k] = bool(getattr(cur_d, py_k))

            if inc_d.get("clearToken") is True:
                sa_d["token"] = ""
            elif "token" in inc_d and inc_d["token"] is not None and str(inc_d["token"]).strip() != "":
                sa_d["token"] = str(inc_d["token"]).strip()
            elif "token" not in sa_d and cur_d.token:
                sa_d["token"] = cur_d.token

            saved["dirigera"] = sa_d
            _last_dirigera_status["lastError"] = None

        if isinstance(payload.get("hue"), dict):
            inc_hue = payload["hue"]
            cur_hue = _hue.cfg
            sa_hue = dict(saved.get("hue") or {}) if isinstance(saved.get("hue"), dict) else {}

            if "host" in inc_hue:
                raw_hh = str(inc_hue["host"] or "").strip()
                sa_hue["host"] = validate_hue_host(raw_hh) if raw_hh else ""
            elif "host" not in sa_hue:
                sa_hue["host"] = cur_hue.host

            if "port" in inc_hue:
                sa_hue["port"] = _parse_port(inc_hue["port"], 443)
            elif "port" not in sa_hue:
                sa_hue["port"] = cur_hue.port

            for py_k, js_k in (("enabled", "enabled"), ("sync_to_map", "syncToMap"), ("auto_sync_on_scan", "autoSyncOnScan")):
                if js_k in inc_hue and inc_hue[js_k] is not None:
                    sa_hue[js_k] = bool(inc_hue[js_k])
                elif js_k not in sa_hue:
                    sa_hue[js_k] = bool(getattr(cur_hue, py_k))

            if inc_hue.get("clearAppKey") is True:
                sa_hue["appKey"] = ""
            elif "appKey" in inc_hue and inc_hue["appKey"] is not None and str(inc_hue["appKey"]).strip() != "":
                sa_hue["appKey"] = str(inc_hue["appKey"]).strip()
            elif "appKey" not in sa_hue and cur_hue.app_key:
                sa_hue["appKey"] = cur_hue.app_key

            saved["hue"] = sa_hue
            _last_hue_status["lastError"] = None

        if isinstance(payload.get("sagemcom"), dict):
            inc_sag = payload["sagemcom"]
            cur_sag = _sagemcom.cfg
            sa_sag = dict(saved.get("sagemcom") or {}) if isinstance(saved.get("sagemcom"), dict) else {}
            if "host" in inc_sag:
                raw_sh = str(inc_sag["host"] or "").strip()
                sa_sag["host"] = validate_sagemcom_host(raw_sh) if raw_sh else ""
            elif "host" not in sa_sag:
                sa_sag["host"] = cur_sag.host
            if "https" in inc_sag and inc_sag["https"] is not None:
                sa_sag["https"] = bool(inc_sag["https"])
            elif "https" not in sa_sag:
                sa_sag["https"] = bool(cur_sag.https)
            if "port" in inc_sag:
                sa_sag["port"] = _parse_port(inc_sag["port"], 443 if sa_sag.get("https") else 80)
            elif "port" not in sa_sag:
                sa_sag["port"] = cur_sag.port
            if "user" in inc_sag:
                sa_sag["user"] = str(inc_sag["user"] or "").strip() or "admin"
            elif "user" not in sa_sag:
                sa_sag["user"] = cur_sag.user
            if "encryption" in inc_sag:
                sa_sag["encryption"] = str(inc_sag["encryption"] or "auto").strip().lower()
            elif "encryption" not in sa_sag:
                sa_sag["encryption"] = cur_sag.encryption
            for py_k, js_k in (("enabled", "enabled"), ("auto_sync_on_scan", "autoSyncOnScan")):
                if js_k in inc_sag and inc_sag[js_k] is not None:
                    sa_sag[js_k] = bool(inc_sag[js_k])
                elif js_k not in sa_sag:
                    sa_sag[js_k] = bool(getattr(cur_sag, py_k))
            if inc_sag.get("clearPassword") is True:
                sa_sag["password"] = ""
            elif "password" in inc_sag and inc_sag["password"] is not None and str(inc_sag["password"]) != "":
                sa_sag["password"] = str(inc_sag["password"])
            elif "password" not in sa_sag and cur_sag.password:
                sa_sag["password"] = cur_sag.password
            saved["sagemcom"] = sa_sag
            _last_sagemcom_status["lastError"] = None

        if isinstance(payload.get("snmp"), dict):
            inc_sn = payload["snmp"]
            sa_sn = dict(saved.get("snmp") or {}) if isinstance(saved.get("snmp"), dict) else {}
            if "enabled" in inc_sn and inc_sn["enabled"] is not None:
                sa_sn["enabled"] = bool(inc_sn["enabled"])
            if "autoSyncOnScan" in inc_sn and inc_sn["autoSyncOnScan"] is not None:
                sa_sn["autoSyncOnScan"] = bool(inc_sn["autoSyncOnScan"])
            if "version" in inc_sn and inc_sn["version"]:
                v = str(inc_sn["version"]).strip().lower()
                sa_sn["version"] = "v1" if v in ("1", "v1") else "v2c"
            if "port" in inc_sn:
                sa_sn["port"] = _parse_port(inc_sn["port"], 161)
            if "timeoutSec" in inc_sn:
                try:
                    sa_sn["timeoutSec"] = max(0.5, min(15.0, float(inc_sn["timeoutSec"])))
                except Exception:
                    pass
            if inc_sn.get("clearCommunity") is True:
                sa_sn["community"] = "public"
            elif "community" in inc_sn and inc_sn["community"] is not None and str(inc_sn["community"]).strip() != "":
                sa_sn["community"] = str(inc_sn["community"]).strip()
            if isinstance(inc_sn.get("queries"), list):
                existing_comms = {
                    str(q.get("id") or ""): str(q.get("community") or "")
                    for q in (sa_sn.get("queries") or [])
                    if isinstance(q, dict)
                }
                cleaned_qs = []
                for idx, q in enumerate(inc_sn["queries"][:64]):
                    if not isinstance(q, dict):
                        continue
                    oid_raw = str(q.get("oid") or "").strip()
                    if not oid_raw:
                        continue
                    qid = str(q.get("id") or f"q-{idx + 1}")
                    q_comm = str(q.get("community") or "").strip()
                    if not q_comm and not q.get("clearCommunity"):
                        q_comm = existing_comms.get(qid, "")
                    cleaned_qs.append({
                        "id": qid,
                        "nodeId": str(q.get("nodeId") or "").strip(),
                        "host": validate_snmp_host(q["host"]) if str(q.get("host") or "").strip() else "",
                        "label": str(q.get("label") or oid_raw).strip()[:80],
                        "oid": validate_oid(oid_raw),
                        "community": q_comm,
                        "unit": str(q.get("unit") or "").strip()[:16],
                    })
                sa_sn["queries"] = cleaned_qs
            saved["snmp"] = sa_sn
            _last_snmp_status["lastError"] = None

        if isinstance(payload.get("ilo"), dict):
            inc_ilo = payload["ilo"]
            cur_ilo = _ilo.cfg
            sa_ilo = dict(saved.get("ilo") or {}) if isinstance(saved.get("ilo"), dict) else {}
            if "host" in inc_ilo:
                raw_ih = str(inc_ilo["host"] or "").strip()
                sa_ilo["host"] = validate_ilo_host(raw_ih) if raw_ih else ""
            elif "host" not in sa_ilo:
                sa_ilo["host"] = cur_ilo.host
            if "port" in inc_ilo:
                sa_ilo["port"] = _parse_port(inc_ilo["port"], 443)
            elif "port" not in sa_ilo:
                sa_ilo["port"] = cur_ilo.port
            if "user" in inc_ilo:
                sa_ilo["user"] = str(inc_ilo["user"] or "").strip() or "Administrator"
            elif "user" not in sa_ilo:
                sa_ilo["user"] = cur_ilo.user
            for py_k, js_k in (("enabled", "enabled"), ("verify_ssl", "verifySsl"), ("auto_sync_on_scan", "autoSyncOnScan")):
                if js_k in inc_ilo and inc_ilo[js_k] is not None:
                    sa_ilo[js_k] = bool(inc_ilo[js_k])
                elif js_k not in sa_ilo:
                    sa_ilo[js_k] = bool(getattr(cur_ilo, py_k))
            if inc_ilo.get("clearPassword") is True:
                sa_ilo["password"] = ""
            elif "password" in inc_ilo and inc_ilo["password"] is not None and str(inc_ilo["password"]) != "":
                sa_ilo["password"] = str(inc_ilo["password"])
            elif "password" not in sa_ilo and cur_ilo.password:
                sa_ilo["password"] = cur_ilo.password
            saved["ilo"] = sa_ilo
            _last_ilo_status["lastError"] = None

        if isinstance(payload.get("swos"), dict):
            inc_sw = payload["swos"]
            cur_sw = _swos.cfg
            sa_sw = dict(saved.get("swos") or {}) if isinstance(saved.get("swos"), dict) else {}
            if isinstance(inc_sw.get("switches"), list):
                existing_pws = {
                    str(s.get("id") or ""): str(s.get("password") or "")
                    for s in (sa_sw.get("switches") or [])
                    if isinstance(s, dict)
                }
                cleaned_sw: list[dict[str, Any]] = []
                for idx, item in enumerate(inc_sw["switches"][:32]):
                    if not isinstance(item, dict):
                        continue
                    raw_h = str(item.get("host") or "").strip()
                    if not raw_h:
                        continue
                    sid = str(item.get("id") or f"swos-{idx + 1}")
                    pw_val = "" if item.get("clearPassword") is True else (str(item.get("password") or "") or existing_pws.get(sid, ""))
                    cleaned_sw.append({
                        "id": sid,
                        "name": str(item.get("name") or "").strip()[:80],
                        "host": validate_swos_host(raw_h),
                        "port": _parse_port(item.get("port"), 80),
                        "user": str(item.get("user") or "admin").strip() or "admin",
                        "password": pw_val,
                    })
                sa_sw["switches"] = cleaned_sw
            for py_k, js_k in (("enabled", "enabled"), ("auto_sync_on_scan", "autoSyncOnScan")):
                if js_k in inc_sw and inc_sw[js_k] is not None:
                    sa_sw[js_k] = bool(inc_sw[js_k])
                elif js_k not in sa_sw:
                    sa_sw[js_k] = bool(getattr(cur_sw, py_k))
            saved["swos"] = sa_sw
            _last_swos_status["lastError"] = None

        if isinstance(payload.get("routeros"), dict):
            inc_r = payload["routeros"]
            sa_r = dict(saved.get("routeros") or {}) if isinstance(saved.get("routeros"), dict) else {}
            if "enabled" in inc_r and inc_r["enabled"] is not None:
                sa_r["enabled"] = bool(inc_r["enabled"])
            if "autoSyncOnScan" in inc_r and inc_r["autoSyncOnScan"] is not None:
                sa_r["autoSyncOnScan"] = bool(inc_r["autoSyncOnScan"])
            if isinstance(inc_r.get("devices"), list):
                ex_pws = {str(d.get("id") or ""): str(d.get("password") or "") for d in (sa_r.get("devices") or []) if isinstance(d, dict)}
                cleaned_r = []
                for idx, item in enumerate(inc_r["devices"][:32]):
                    if not isinstance(item, dict) or not str(item.get("host") or "").strip():
                        continue
                    did = str(item.get("id") or f"ros-{idx + 1}")
                    pw_v = "" if item.get("clearPassword") is True else (str(item.get("password") or "") or ex_pws.get(did, ""))
                    cleaned_r.append({
                        "id": did,
                        "name": str(item.get("name") or "").strip()[:80],
                        "host": validate_ros_host(str(item.get("host") or "").strip()),
                        "port": _parse_port(item.get("port"), 443),
                        "mode": str(item.get("mode") or "rest").strip().lower(),
                        "https": bool(item.get("https", True)),
                        "verifySsl": bool(item.get("verifySsl", False)),
                        "user": str(item.get("user") or "admin").strip() or "admin",
                        "password": pw_v,
                    })
                sa_r["devices"] = cleaned_r
            saved["routeros"] = sa_r
            _last_routeros_status["lastError"] = None

        if isinstance(payload.get("nebula"), dict):
            inc_n = payload["nebula"]
            sa_n = dict(saved.get("nebula") or {}) if isinstance(saved.get("nebula"), dict) else {}
            for k in ("enabled", "autoSyncOnScan"):
                if k in inc_n and inc_n[k] is not None:
                    sa_n[k] = bool(inc_n[k])
            if "orgId" in inc_n:
                sa_n["orgId"] = str(inc_n["orgId"] or "").strip()
            if "siteId" in inc_n:
                sa_n["siteId"] = str(inc_n["siteId"] or "").strip()
            if inc_n.get("clearApiKey") is True:
                sa_n["apiKey"] = ""
            elif "apiKey" in inc_n and inc_n["apiKey"] is not None and str(inc_n["apiKey"]).strip() != "":
                sa_n["apiKey"] = str(inc_n["apiKey"]).strip()
            saved["nebula"] = sa_n
            _last_nebula_status["lastError"] = None

        if isinstance(payload.get("aruba"), dict):
            inc_a = payload["aruba"]
            sa_a = dict(saved.get("aruba") or {}) if isinstance(saved.get("aruba"), dict) else {}
            if "enabled" in inc_a and inc_a["enabled"] is not None:
                sa_a["enabled"] = bool(inc_a["enabled"])
            if "autoSyncOnScan" in inc_a and inc_a["autoSyncOnScan"] is not None:
                sa_a["autoSyncOnScan"] = bool(inc_a["autoSyncOnScan"])
            if isinstance(inc_a.get("switches"), list):
                ex_pws = {str(s.get("id") or ""): str(s.get("password") or "") for s in (sa_a.get("switches") or []) if isinstance(s, dict)}
                cleaned_a = []
                for idx, item in enumerate(inc_a["switches"][:32]):
                    if not isinstance(item, dict) or not str(item.get("host") or "").strip():
                        continue
                    sid = str(item.get("id") or f"aruba-{idx + 1}")
                    pw_v = "" if item.get("clearPassword") is True else (str(item.get("password") or "") or ex_pws.get(sid, ""))
                    cleaned_a.append({
                        "id": sid,
                        "name": str(item.get("name") or "").strip()[:80],
                        "host": validate_aruba_host(str(item.get("host") or "").strip()),
                        "port": _parse_port(item.get("port"), 443),
                        "https": bool(item.get("https", True)),
                        "verifySsl": bool(item.get("verifySsl", False)),
                        "user": str(item.get("user") or "admin").strip() or "admin",
                        "password": pw_v,
                    })
                sa_a["switches"] = cleaned_a
            saved["aruba"] = sa_a
            _last_aruba_status["lastError"] = None

        if isinstance(payload.get("arubaCentral"), dict):
            inc_ac = payload["arubaCentral"]
            sa_ac = dict(saved.get("arubaCentral") or {}) if isinstance(saved.get("arubaCentral"), dict) else {}
            for k in ("enabled", "autoSyncOnScan"):
                if k in inc_ac and inc_ac[k] is not None:
                    sa_ac[k] = bool(inc_ac[k])
            if "baseUrl" in inc_ac and inc_ac["baseUrl"]:
                sa_ac["baseUrl"] = validate_central_url(str(inc_ac["baseUrl"]))
            if "clientId" in inc_ac:
                sa_ac["clientId"] = str(inc_ac["clientId"] or "").strip()
            if inc_ac.get("clearTokens") is True:
                sa_ac["accessToken"] = ""
                sa_ac["clientSecret"] = ""
                sa_ac["refreshToken"] = ""
            else:
                for sk in ("accessToken", "clientSecret", "refreshToken"):
                    if sk in inc_ac and inc_ac[sk] is not None and str(inc_ac[sk]).strip() != "":
                        sa_ac[sk] = str(inc_ac[sk]).strip()
            saved["arubaCentral"] = sa_ac
            _last_aruba_central_status["lastError"] = None

        if isinstance(payload.get("homey"), dict):
            inc_hm = payload["homey"]
            cur_hm = _homey.cfg
            sa_hm = dict(saved.get("homey") or {}) if isinstance(saved.get("homey"), dict) else {}
            if "host" in inc_hm:
                raw_hh = str(inc_hm["host"] or "").strip()
                sa_hm["host"] = validate_homey_host(raw_hh) if raw_hh else ""
            if "https" in inc_hm and inc_hm["https"] is not None:
                sa_hm["https"] = bool(inc_hm["https"])
            if "port" in inc_hm:
                sa_hm["port"] = _parse_port(inc_hm["port"], 443 if sa_hm.get("https") else 80)
            for k in ("enabled", "verifySsl", "syncToMap", "autoSyncOnScan"):
                if k in inc_hm and inc_hm[k] is not None:
                    sa_hm[k] = bool(inc_hm[k])
            if inc_hm.get("clearToken") is True:
                sa_hm["token"] = ""
            elif "token" in inc_hm and inc_hm["token"] is not None and str(inc_hm["token"]).strip() != "":
                sa_hm["token"] = str(inc_hm["token"]).strip()
            saved["homey"] = sa_hm
            _last_homey_status["lastError"] = None

        if isinstance(payload.get("uiPreferences"), dict):
            cur_ui = dict(saved.get("uiPreferences") or {}) if isinstance(saved.get("uiPreferences"), dict) else {}
            for k, v in payload["uiPreferences"].items():
                if isinstance(k, str) and len(k) <= 64:
                    cur_ui[k] = v
            saved["uiPreferences"] = cur_ui

        if isinstance(payload.get("speedtestTracker"), dict):
            inc_st = payload["speedtestTracker"]
            sa_st = dict(saved.get("speedtestTracker") or {}) if isinstance(saved.get("speedtestTracker"), dict) else {}
            if "enabled" in inc_st and inc_st["enabled"] is not None:
                sa_st["enabled"] = bool(inc_st["enabled"])
            if "host" in inc_st:
                sa_st["host"] = str(inc_st["host"] or "").strip()
            if "port" in inc_st:
                sa_st["port"] = _parse_port(inc_st["port"], 80)
            if "https" in inc_st and inc_st["https"] is not None:
                sa_st["https"] = bool(inc_st["https"])
            if "autoSyncOnScan" in inc_st and inc_st["autoSyncOnScan"] is not None:
                sa_st["autoSyncOnScan"] = bool(inc_st["autoSyncOnScan"])
            if "useForIspTest" in inc_st and inc_st["useForIspTest"] is not None:
                sa_st["useForIspTest"] = bool(inc_st["useForIspTest"])
            if inc_st.get("clearToken") is True:
                sa_st["token"] = ""
            elif "token" in inc_st and str(inc_st["token"] or "").strip() != "":
                sa_st["token"] = str(inc_st["token"]).strip()
            saved["speedtestTracker"] = sa_st

        if isinstance(payload.get("googleDrive"), dict):
            inc_gd = payload["googleDrive"]
            sa_gd = dict(saved.get("googleDrive") or {}) if isinstance(saved.get("googleDrive"), dict) else {}
            if inc_gd.get("clearCredentials") is True:
                sa_gd["clientSecret"] = ""
                sa_gd["refreshToken"] = ""
                sa_gd["accessToken"] = ""
            if "enabled" in inc_gd and inc_gd["enabled"] is not None:
                sa_gd["enabled"] = bool(inc_gd["enabled"])
            if "clientId" in inc_gd:
                sa_gd["clientId"] = str(inc_gd["clientId"] or "").strip()
            if "folderId" in inc_gd:
                sa_gd["folderId"] = str(inc_gd["folderId"] or "").strip()
            for sk in ("clientSecret", "refreshToken", "accessToken"):
                if sk in inc_gd and str(inc_gd[sk] or "").strip() != "":
                    sa_gd[sk] = str(inc_gd[sk]).strip()
            saved["googleDrive"] = sa_gd

        if isinstance(payload.get("homeAssistant"), dict):
            inc_h = payload["homeAssistant"]
            cur_h = _ha.cfg
            sa_h = dict(saved.get("homeAssistant") or {}) if isinstance(saved.get("homeAssistant"), dict) else {}
            if "host" in inc_h:
                raw_hh = str(inc_h["host"] or "").strip()
                sa_h["host"] = validate_ha_host(raw_hh) if raw_hh else ""
            elif "host" not in sa_h:
                sa_h["host"] = cur_h.host
            if "port" in inc_h:
                sa_h["port"] = _parse_port(inc_h["port"], 8123)
            elif "port" not in sa_h:
                sa_h["port"] = cur_h.port
            for py_k, js_k in (("enabled", "enabled"), ("https", "https"), ("sync_to_map", "syncToMap"), ("auto_on_scan", "autoSyncOnScan")):
                if js_k in inc_h and inc_h[js_k] is not None:
                    sa_h[js_k] = bool(inc_h[js_k])
                elif js_k not in sa_h:
                    sa_h[js_k] = bool(getattr(cur_h, py_k))
            if inc_h.get("clearToken") is True:
                sa_h["token"] = ""
            elif "token" in inc_h and inc_h["token"] is not None and str(inc_h["token"]).strip() != "":
                sa_h["token"] = str(inc_h["token"]).strip()
            elif "token" not in sa_h and cur_h.token:
                sa_h["token"] = cur_h.token
            saved["homeAssistant"] = sa_h
            _last_ha_status["lastError"] = None

        _write_settings_file(saved)
        _apply_runtime_settings_locked(saved)
        _scan_wake_event.set()
        _ops_wake_event.set()

    log(
        f"Updated settings (ASUS host={_asus.cfg.host if _asus else ''}, "
        f"hasPassword={bool(_asus and _asus.cfg.password)}, "
        f"scanInterval={_scan_interval}s, livePoll={_live_poll_seconds}s, "
        f"autoBackupHours={_auto_backup_hours}, wanMonitor={_wan_monitor_enabled}, "
        f"alertsEnabled={bool(_alert_settings.get('enabled'))}, "
        f"alertProvider={_alert_settings.get('provider')}, "
        f"macLookupEnabled={bool(_maclookup_settings.get('enabled'))}, "
        f"hasMacApiKey={bool(_maclookup_settings.get('apiKey'))}, "
        f"hasPrusaKey={bool(_integrations_settings.get('prusaApiKey'))}, "
        f"hasTruenasKey={bool(_integrations_settings.get('truenasApiKey'))}, "
        f"pinEnabled={bool(_security_settings.get('pinHash'))})"
    )
    return _get_sanitized_settings()


def _get_asus_live_payload() -> dict[str, Any]:
    global _live_cache_ts, _live_cache_payload
    if not _asus or not _asus.is_configured:
        return {
            "ok": False,
            "configured": False,
            "platform": sys.platform,
            "error": "ASUS router not configured",
        }

    now_mono = time.monotonic()
    with _live_cache_lock:
        if _live_cache_payload is not None and (now_mono - _live_cache_ts) < 1.5:
            return _live_cache_payload

    with _live_fetch_lock:
        now_mono = time.monotonic()
        with _live_cache_lock:
            if _live_cache_payload is not None and (now_mono - _live_cache_ts) < 1.5:
                return _live_cache_payload

        if not _asus or not _asus.is_configured:
            return {
                "ok": False,
                "configured": False,
                "platform": sys.platform,
                "error": "ASUS router not configured",
            }
        try:
            live = _asus.fetch_live_stats()
            _last_asus_status["connected"] = True
            _last_asus_status["lastError"] = None
            _history.record_telemetry(live)
            payload = {
                "ok": True,
                "configured": True,
                "live": live,
                "history": _history.get_telemetry(),
            }
            with _live_cache_lock:
                _live_cache_ts = time.monotonic()
                _live_cache_payload = payload
            return payload
        except Exception as exc:
            _last_asus_status.update({"connected": False, "lastError": str(exc)})
            return {
                "ok": False,
                "configured": True,
                "platform": sys.platform,
                "error": str(exc),
            }


def _get_asus_status() -> dict[str, Any]:
    return {
        "ok": True,
        "configured": bool(_asus and _asus.is_configured),
        "host": _asus.cfg.host if _asus else "",
        "autoRoam": bool(_asus and _asus.cfg.auto_roam),
        "connected": bool(_last_asus_status.get("connected")),
        "lastSyncAt": _last_asus_status.get("lastSyncAt"),
        "lastError": _last_asus_status.get("lastError"),
        "router": _last_asus_status.get("router"),
    }


def _get_dirigera_status() -> dict[str, Any]:
    cfg = _dirigera.cfg
    return {
        "ok": True,
        "enabled": bool(cfg.enabled),
        "configured": bool(_dirigera.is_configured),
        "host": cfg.host,
        "port": int(cfg.port),
        "hasToken": bool(cfg.token),
        "syncToMap": bool(cfg.sync_to_map),
        "autoSyncOnScan": bool(cfg.auto_sync_on_scan),
        "connected": bool(_last_dirigera_status.get("connected")),
        "lastSyncAt": _last_dirigera_status.get("lastSyncAt"),
        "lastError": _last_dirigera_status.get("lastError"),
        "hubName": _last_dirigera_status.get("hubName") or "",
        "firmwareVersion": _last_dirigera_status.get("firmwareVersion") or "",
        "totalDevices": int(_last_dirigera_status.get("totalDevices") or 0),
        "reachableDevices": int(_last_dirigera_status.get("reachableDevices") or 0),
    }


def _record_dirigera_success(snap: dict[str, Any], now_iso: str) -> None:
    hub = snap.get("hub") if isinstance(snap.get("hub"), dict) else {}
    _last_dirigera_status.update({
        "configured": bool(_dirigera.is_configured),
        "connected": True,
        "lastSyncAt": now_iso,
        "lastError": None,
        "hubName": hub.get("name") or "DIRIGERA Hub",
        "firmwareVersion": hub.get("firmwareVersion") or "",
        "totalDevices": int(snap.get("totalDevices") or 0),
        "reachableDevices": int(snap.get("reachableDevices") or 0),
    })


def run_dirigera_sync(sync_to_map: bool | None = None) -> dict[str, Any]:
    """Run a standalone live sync against the configured IKEA DIRIGERA hub."""
    if not _dirigera.is_configured:
        return {
            "ok": False,
            "configured": False,
            "error": "IKEA DIRIGERA hub not paired / configured (pair in Settings)",
        }

    use_sync_to_map = bool(_dirigera.cfg.sync_to_map) if sync_to_map is None else bool(sync_to_map)
    now_iso = datetime.datetime.now().astimezone().isoformat(timespec="seconds")
    t0 = time.monotonic()

    with _scan_lock:
        try:
            snap = _dirigera.fetch_snapshot()
        except Exception as exc:
            _last_dirigera_status.update({"connected": False, "lastError": str(exc)})
            raise

        topo = load_topology()
        d_res = apply_dirigera_snapshot(
            topo,
            snap,
            now_iso,
            host=_dirigera.cfg.host,
            sync_to_map=use_sync_to_map,
        )

        for ev in d_res.get("cameOnline") or []:
            _history.add_event("online", ev["id"], ev["label"], "Reachable (DIRIGERA)", now_iso, persist=False)
        for ev in d_res.get("wentOffline") or []:
            _history.add_event("offline", ev["id"], ev["label"], "Unreachable (DIRIGERA)", now_iso, persist=False)
        if d_res.get("cameOnline") or d_res.get("wentOffline"):
            _history.flush()

        meta = topo.setdefault("meta", {})
        meta["version"] = int(meta.get("version") or 1) + 1
        save_topology(topo)

        if _get_raw_alert_settings().get("onBaselineDrift"):
            try:
                base_path = str(Path(TOPOLOGY_PATH).parent / "baseline.json")
                if os.path.exists(base_path):
                    diff = diff_golden_baseline(base_path, topo)
                    miss_n = len(diff.get("missingNodes") or [])
                    add_n = len(diff.get("addedNodes") or [])
                    miss_l = len(diff.get("missingLinks") or [])
                    if miss_n or add_n or miss_l:
                        _alerts.notify(
                            "baseline_drift",
                            "baseline",
                            "Golden Baseline Drift",
                            f"{miss_n} missing node(s), {add_n} added node(s), {miss_l} missing link(s)",
                            now_iso,
                        )
            except Exception:
                pass
        _record_dirigera_success(snap, now_iso)

    duration_ms = int((time.monotonic() - t0) * 1000)
    log(
        f"DIRIGERA sync v{meta['version']} done in {duration_ms}ms: "
        f"{d_res['reachableDevices']}/{d_res['totalDevices']} reachable "
        f"(+{d_res['addedCount']} added, {d_res['updatedCount']} updated)"
    )
    return {
        "ok": True,
        "configured": True,
        "durationMs": duration_ms,
        "version": meta["version"],
        "hub": snap.get("hub"),
        "totalDevices": d_res["totalDevices"],
        "reachableDevices": d_res["reachableDevices"],
        "lowBatteryCount": d_res["lowBatteryCount"],
        "addedCount": d_res["addedCount"],
        "updatedCount": d_res["updatedCount"],
        "topology": topo,
    }


def _get_hue_status() -> dict[str, Any]:
    cfg = _hue.cfg
    return {
        "ok": True,
        "enabled": bool(cfg.enabled),
        "configured": bool(_hue.is_configured),
        "host": cfg.host,
        "port": int(cfg.port),
        "hasAppKey": bool(cfg.app_key),
        "syncToMap": bool(cfg.sync_to_map),
        "autoSyncOnScan": bool(cfg.auto_sync_on_scan),
        "connected": bool(_last_hue_status.get("connected")),
        "lastSyncAt": _last_hue_status.get("lastSyncAt"),
        "lastError": _last_hue_status.get("lastError"),
        "hubName": _last_hue_status.get("hubName") or "",
        "firmwareVersion": _last_hue_status.get("firmwareVersion") or "",
        "totalDevices": int(_last_hue_status.get("totalDevices") or 0),
        "reachableDevices": int(_last_hue_status.get("reachableDevices") or 0),
    }


def _record_hue_success(snap: dict[str, Any], now_iso: str) -> None:
    hub = snap.get("hub") if isinstance(snap.get("hub"), dict) else {}
    _last_hue_status.update({
        "configured": bool(_hue.is_configured),
        "connected": True,
        "lastSyncAt": now_iso,
        "lastError": None,
        "hubName": hub.get("name") or "Philips Hue Bridge",
        "firmwareVersion": hub.get("firmwareVersion") or "",
        "totalDevices": int(snap.get("totalDevices") or 0),
        "reachableDevices": int(snap.get("reachableDevices") or 0),
    })


def run_hue_sync(sync_to_map: bool | None = None) -> dict[str, Any]:
    """Run a standalone live sync against the configured Philips Hue Bridge."""
    if not _hue.is_configured:
        return {
            "ok": False,
            "configured": False,
            "error": "Philips Hue Bridge not paired / configured (pair in Settings)",
        }

    use_sync_to_map = bool(_hue.cfg.sync_to_map) if sync_to_map is None else bool(sync_to_map)
    now_iso = datetime.datetime.now().astimezone().isoformat(timespec="seconds")
    t0 = time.monotonic()

    with _scan_lock:
        try:
            snap = _hue.fetch_snapshot()
        except Exception as exc:
            _last_hue_status.update({"connected": False, "lastError": str(exc)})
            raise

        topo = load_topology()
        h_res = apply_hue_snapshot(
            topo,
            snap,
            now_iso,
            host=_hue.cfg.host,
            sync_to_map=use_sync_to_map,
        )

        for ev in h_res.get("cameOnline") or []:
            _history.add_event("online", ev["id"], ev["label"], "Reachable (Philips Hue)", now_iso, persist=False)
        for ev in h_res.get("wentOffline") or []:
            _history.add_event("offline", ev["id"], ev["label"], "Unreachable (Philips Hue)", now_iso, persist=False)
        if h_res.get("cameOnline") or h_res.get("wentOffline"):
            _history.flush()

        meta = topo.setdefault("meta", {})
        meta["version"] = int(meta.get("version") or 1) + 1
        save_topology(topo)
        _record_hue_success(snap, now_iso)

    duration_ms = int((time.monotonic() - t0) * 1000)
    log(
        f"Philips Hue sync v{meta['version']} done in {duration_ms}ms: "
        f"{h_res['reachableDevices']}/{h_res['totalDevices']} reachable "
        f"(+{h_res['addedCount']} added, {h_res['updatedCount']} updated)"
    )
    return {
        "ok": True,
        "configured": True,
        "durationMs": duration_ms,
        "version": meta["version"],
        "hub": snap.get("hub"),
        "totalDevices": h_res["totalDevices"],
        "reachableDevices": h_res["reachableDevices"],
        "lowBatteryCount": h_res["lowBatteryCount"],
        "addedCount": h_res["addedCount"],
        "updatedCount": h_res["updatedCount"],
        "topology": topo,
    }


def _record_sagemcom_success(snap: dict[str, Any], now_iso: str) -> None:
    _last_sagemcom_status.update({
        "configured": bool(_sagemcom.is_configured),
        "connected": True,
        "lastSyncAt": now_iso,
        "lastError": None,
        "model": snap.get("model") or "Sagemcom F-3896",
        "firmwareVersion": snap.get("firmwareVersion") or "",
        "dsCount": int(snap.get("dsCount") or 0),
        "usCount": int(snap.get("usCount") or 0),
    })


def run_sagemcom_sync(import_unmatched: bool = False) -> dict[str, Any]:
    """Run a live DOCSIS/device sync against the configured Sagemcom F-3896 modem."""
    if not _sagemcom.is_configured:
        return {"ok": False, "configured": False, "error": "Sagemcom modem not configured (enter credentials in Settings)"}
    now_iso = datetime.datetime.now().astimezone().isoformat(timespec="seconds")
    t0 = time.monotonic()
    with _scan_lock:
        try:
            snap = _sagemcom.fetch_snapshot()
        except Exception as exc:
            _last_sagemcom_status.update({"connected": False, "lastError": str(exc)})
            raise
        topo = load_topology()
        res = apply_sagemcom_snapshot(topo, snap, now_iso, host=_sagemcom.cfg.host, import_unmatched=import_unmatched)
        meta = topo.setdefault("meta", {})
        meta["version"] = int(meta.get("version") or 1) + 1
        save_topology(topo)
        _record_sagemcom_success(snap, now_iso)
    duration_ms = int((time.monotonic() - t0) * 1000)
    log(f"Sagemcom sync v{meta['version']} done in {duration_ms}ms: {snap.get('dsCount', 0)} DS / {snap.get('usCount', 0)} US")
    return {
        "ok": True,
        "durationMs": duration_ms,
        "version": meta["version"],
        "snapshot": snap,
        "modemNodeId": res.get("modemNodeId"),
        "matched": res.get("matched", 0),
        "imported": res.get("imported", 0),
        "unmatched": res.get("unmatched", 0),
        "unmatchedSample": res.get("unmatchedSample") or [],
        "topology": topo,
    }


def apply_asus_snapshot(
    topo: dict[str, Any],
    snap: dict[str, Any],
    now_iso: str,
    seen_ids: set[str] | None = None,
) -> dict[str, Any]:
    """Merge ASUSWRT router client/AiMesh/telemetry snapshot into topology dict."""
    nodes = topo.get("nodes", [])
    links = topo.get("links", [])
    mac_to_node: dict[str, dict[str, Any]] = {}
    ip_only_to_node: dict[str, dict[str, Any]] = {}
    ip_any_to_node: dict[str, dict[str, Any]] = {}
    node_by_id: dict[str, dict[str, Any]] = {}

    for node in nodes:
        node_by_id[node["id"]] = node
        macs = get_node_mac_list(node)
        node["macs"] = macs
        if macs:
            node["mac"] = " / ".join(macs)
        mac_ip_map: dict[str, list[str]] = {}
        for k, v in (node.get("macIpMap") or {}).items():
            nk = normalize_mac(k)
            if nk:
                mac_ip_map[nk] = list(v) if isinstance(v, list) else [str(v)]
        node["macIpMap"] = mac_ip_map
        for m in macs:
            mac_to_node[m] = node
        for ip in node.get("ips") or []:
            ip_any_to_node[ip] = node
            if not macs:
                ip_only_to_node[ip] = node

    # Map AiMesh AP MACs -> topology node IDs
    ap_mac_to_node_id: dict[str, str] = {}
    ap_client_counts: dict[str, int] = {}
    for am in snap.get("aimeshNodes") or []:
        amac = am.get("mac")
        aip = am.get("ip")
        tnode = mac_to_node.get(amac) if amac else None
        if not tnode and aip:
            tnode = ip_any_to_node.get(aip)
        if tnode and amac:
            ap_mac_to_node_id[amac] = tnode["id"]
            ap_client_counts.setdefault(tnode["id"], 0)

    roamed: list[str] = []
    ip_changes: list[str] = []
    asus_new_macs: list[dict[str, Any]] = []
    wireless_matched_ids: set[str] = set()
    wired_online_ids: set[str] = set()
    matched_clients = 0
    auto_roam = bool(_asus and _asus.cfg.auto_roam)
    prev_router = (topo.get("meta") or {}).get("router")
    prev_wan = prev_router.get("wanConnected") if isinstance(prev_router, dict) else None

    for mac, cl in (snap.get("clients") or {}).items():
        matched = mac_to_node.get(mac)
        cl_ip = str(cl.get("ip") or "").strip()
        if not matched and cl_ip and cl_ip in ip_only_to_node:
            matched = ip_only_to_node[cl_ip]
            if mac not in matched["macs"]:
                matched["macs"].append(mac)
                matched["mac"] = " / ".join(matched["macs"])
            mac_to_node[mac] = matched

        is_online = bool(cl.get("online"))
        if matched:
            matched_clients += 1
            if is_online:
                matched["online"] = True
                matched["lastSeen"] = now_iso
                if seen_ids is not None:
                    seen_ids.add(matched["id"])

                if cl_ip and re.match(r"^\d+\.\d+\.\d+\.\d+$", cl_ip):
                    old_ips = list(matched.get("ips") or [])
                    matched["macIpMap"][mac] = [cl_ip]
                    combined: list[str] = []
                    for mkey in matched["macs"]:
                        for ip_val in matched["macIpMap"].get(mkey, []):
                            if ip_val and ip_val not in combined:
                                combined.append(ip_val)
                    if combined and combined != old_ips and len(old_ips) <= 1:
                        ip_changes.append(
                            f"{matched.get('label', matched['id'])}: {','.join(old_ips)} -> {','.join(combined)}"
                        )
                        matched["ips"] = combined

            dhcp_name = cl.get("name") or cl.get("nickName") or ""
            if dhcp_name:
                matched["dhcpName"] = dhcp_name

            if cl.get("isWireless"):
                ap_mac = cl.get("apMac")
                ap_id = ap_mac_to_node_id.get(ap_mac) if ap_mac else None
                ap_node = node_by_id.get(ap_id) if ap_id else None
                ap_label = ap_node.get("label", ap_id) if ap_node else (ap_mac or "")
                if is_online and ap_id:
                    ap_client_counts[ap_id] = ap_client_counts.get(ap_id, 0) + 1

                if is_online or matched["id"] not in wireless_matched_ids:
                    matched["wifi"] = {
                        "band": cl.get("band") or "",
                        "rssi": cl.get("rssi"),
                        "txMbps": cl.get("txMbps"),
                        "rxMbps": cl.get("rxMbps"),
                        "apMac": ap_mac or "",
                        "apId": ap_id or "",
                        "apLabel": ap_label,
                        "dhcpName": dhcp_name,
                    }
                wireless_matched_ids.add(matched["id"])

                if is_online and cl.get("rssi") is not None:
                    _history.record_rssi(
                        matched["id"],
                        now_iso,
                        cl["rssi"],
                        cl.get("band") or "",
                        ap_label,
                        persist=False,
                    )

                # Auto-update existing Wi-Fi link parent when a device roams across AiMesh APs
                if is_online and auto_roam and ap_id and ap_id != matched["id"]:
                    for link in links:
                        if link.get("to") == matched["id"] and link.get("type") == "wifi":
                            old_from = link.get("from")
                            if old_from != ap_id:
                                old_ap = node_by_id.get(old_from, {})
                                old_lbl = old_ap.get("label", old_from or "?")
                                link["from"] = ap_id
                                if cl.get("band"):
                                    link["label"] = f"Wi-Fi ({cl['band']})"
                                detail = f"{old_lbl} -> {ap_label}"
                                node_label = matched.get("label", matched["id"])
                                roamed.append(f"{node_label}: {detail}")
                                _history.add_event("roam", matched["id"], node_label, detail, now_iso, persist=False)
                                _alerts.notify("roam", matched["id"], node_label, f"Roamed: {detail}", now_iso)
                            break
            elif is_online:
                wired_online_ids.add(matched["id"])
        elif is_online:
            ips = [cl_ip] if cl_ip else []
            vendor, mac_info = _lookup_new_mac_info(mac, str(cl.get("vendor") or "").strip())
            item: dict[str, Any] = {
                "mac": mac,
                "ips": ips,
                "vendor": vendor,
                "randomized": len(mac) >= 2 and mac[1].upper() in ("2", "6", "A", "E"),
                "hostname": cl.get("nickName") or cl.get("name") or (resolve_hostname(cl_ip) if cl_ip else ""),
                "pingMs": None,
                "seenAt": now_iso,
                "source": "asus-router",
            }
            if mac_info is not None:
                item["macInfo"] = mac_info
            asus_new_macs.append(item)

    for nid in wired_online_ids - wireless_matched_ids:
        node_by_id[nid].pop("wifi", None)

    # Attach live firmware & client count onto ASUS router / AiMesh AP nodes
    for am in snap.get("aimeshNodes") or []:
        tnid = ap_mac_to_node_id.get(am.get("mac") or "")
        if tnid and tnid in node_by_id:
            node_by_id[tnid]["aimesh"] = {
                "model": am.get("model") or "",
                "fwver": am.get("fwver") or "",
                "online": bool(am.get("online")),
                "clientCount": ap_client_counts.get(tnid, 0),
            }

    meta = topo.setdefault("meta", {})
    meta["router"] = snap.get("router")
    new_router = snap.get("router") or {}

    # Map router static DHCP leases & port forwards onto matching topology nodes
    static_macs_raw = new_router.get("staticMacs") if isinstance(new_router, dict) else None
    static_mac_set: set[str] = set()
    static_ip_set: set[str] = set()
    if isinstance(static_macs_raw, dict):
        for k, v in static_macs_raw.items():
            nm = normalize_mac(k)
            if nm:
                static_mac_set.add(nm)
            if isinstance(v, dict):
                sip = str(v.get("ip") or "").strip()
                if sip:
                    static_ip_set.add(sip)

    pf_raw = new_router.get("portForwards") if isinstance(new_router, dict) else None
    pf_by_ip: dict[str, list[dict[str, Any]]] = {}
    if isinstance(pf_raw, list):
        for rule in pf_raw:
            if isinstance(rule, dict):
                int_ip = str(rule.get("intIp") or "").strip()
                if int_ip:
                    pf_by_ip.setdefault(int_ip, []).append(rule)

    if isinstance(static_macs_raw, dict) or isinstance(pf_raw, list):
        for node in nodes:
            node_macs = node.get("macs") or []
            node_ips = [str(ip).strip() for ip in (node.get("ips") or []) if str(ip).strip()]
            if isinstance(static_macs_raw, dict):
                if node_macs or node_ips:
                    is_static = any(m in static_mac_set for m in node_macs) or any(
                        ip in static_ip_set for ip in node_ips
                    )
                    node["dhcpStatic"] = bool(is_static)
                else:
                    node.pop("dhcpStatic", None)
            if isinstance(pf_raw, list):
                node_pfs: list[dict[str, Any]] = []
                for ip in node_ips:
                    node_pfs.extend(pf_by_ip.get(ip, []))
                if node_pfs:
                    node["portForwards"] = node_pfs
                else:
                    node.pop("portForwards", None)

    new_wan = new_router.get("wanConnected") if isinstance(new_router, dict) else None
    if isinstance(new_wan, bool):
        for node in nodes:
            if isinstance(node, dict) and is_wan_node(node):
                node["online"] = new_wan
                if new_wan:
                    node["lastSeen"] = now_iso
    if new_wan is False:
        if prev_wan is not False:
            _history.add_event("wan", "wan", "WAN Uplink", "Router WAN disconnected", now_iso, persist=False)
        _alerts.notify("wan_down", "wan", "WAN Uplink", "ASUS router WAN link went down", now_iso)
    elif prev_wan is False and new_wan is True:
        _history.add_event("wan", "wan", "WAN Uplink", "Router WAN reconnected", now_iso, persist=False)

    _last_asus_status.update({
        "connected": True,
        "lastSyncAt": now_iso,
        "lastError": None,
        "router": snap.get("router"),
    })

    return {
        "matchedClients": matched_clients,
        "roamed": roamed,
        "ipChanges": ip_changes,
        "newMacs": asus_new_macs,
        "router": snap.get("router"),
    }


def run_asus_sync() -> dict[str, Any]:
    """Run a standalone live sync against the configured router (ASUSWRT or alternative adapters)."""
    global _last_new_macs
    rt = str((_read_settings_file().get("asus") or {}).get("routerType") or "asus").strip().lower()
    if rt in ("unifi", "opnsense", "pfsense", "omada", "fritzbox"):
        _asus_cfg = _asus.cfg if _asus else AsusConfig.from_env()
        if not _asus_cfg.host:
            return {"ok": False, "configured": False, "error": f"{rt} router host/IP is not configured"}
        with _scan_lock:
            topo = load_topology()
            now_iso = datetime.datetime.now().astimezone().isoformat(timespec="seconds")
            res = fetch_alt_router_sync(
                rt,
                _asus_cfg.host,
                _asus_cfg.port,
                _asus_cfg.https,
                _asus_cfg.verify_ssl,
                _asus_cfg.user,
                _asus_cfg.password,
            )
            if not res.get("ok"):
                return res
            by_mac = {}
            by_ip = {}
            for n in topo.get("nodes", []):
                if not isinstance(n, dict):
                    continue
                for m in [n.get("mac"), *(n.get("macs") or [])]:
                    nm = normalize_mac(m or "")
                    if nm:
                        by_mac[nm] = n
                for ip in (n.get("ips") or []):
                    if ip:
                        by_ip[str(ip).strip()] = n
            matched = 0
            for c in (res.get("clients") or []):
                cmac = normalize_mac(c.get("mac") or "")
                cip = str(c.get("ip") or "").strip()
                node = by_mac.get(cmac) or (by_ip.get(cip) if cip else None)
                if not node:
                    continue
                matched += 1
                node["online"] = True
                node["lastSeen"] = now_iso
                if c.get("rssi") is not None:
                    node["rssi"] = c["rssi"]
                if c.get("hostname") and not node.get("dhcpHostname"):
                    node["dhcpHostname"] = c["hostname"]
                if cip and cip not in (node.get("ips") or []):
                    node.setdefault("ips", []).append(cip)
            for l in (res.get("leases") or []):
                lmac = normalize_mac(l.get("mac") or "")
                lip = str(l.get("ip") or "").strip()
                node = by_mac.get(lmac) or (by_ip.get(lip) if lip else None)
                if node:
                    node["dhcpStatic"] = bool(l.get("static"))
                    if l.get("hostname") and not node.get("dhcpHostname"):
                        node["dhcpHostname"] = l["hostname"]
            wan = res.get("wan") or {}
            if wan:
                for n in topo.get("nodes", []):
                    if isinstance(n, dict) and n.get("category") == "router":
                        if wan.get("rxMbps") is not None:
                            n["wanRxMbps"] = wan["rxMbps"]
                        if wan.get("txMbps") is not None:
                            n["wanTxMbps"] = wan["txMbps"]
                        break
            meta = topo.setdefault("meta", {})
            meta["scannedAt"] = now_iso
            meta["version"] = int(meta.get("version") or 1) + 1
            save_topology(topo)
            return {
                "ok": True,
                "routerType": rt,
                "matched": matched,
                "clientCount": len(res.get("clients") or []),
                "apCount": len(res.get("aps") or []),
                "leasesCount": len(res.get("leases") or []),
            }

    if not _asus or not _asus.is_configured:
        return {
            "ok": False,
            "configured": False,
            "error": "ASUS router not configured (set ASUS_HOST, ASUS_USER, ASUS_PASS in .env)",
        }

    with _scan_lock:
        t0 = time.monotonic()
        topo = load_topology()
        prev_status = {
            str(n["id"]): n.get("online")
            for n in topo.get("nodes", [])
            if isinstance(n, dict) and n.get("id") and isinstance(n.get("online"), bool)
        }
        prev_new_macs_set = {d["mac"] for d in _last_new_macs if d.get("mac")}
        now_iso = datetime.datetime.now().astimezone().isoformat(timespec="seconds")
        try:
            snap = _asus.fetch_snapshot()
        except Exception as exc:
            _last_asus_status.update({"connected": False, "lastError": str(exc)})
            raise

        seen_ids: set[str] = set()
        asus_res = apply_asus_snapshot(topo, snap, now_iso, seen_ids=seen_ids)

        for n in topo.get("nodes", []):
            if not isinstance(n, dict) or not n.get("id"):
                continue
            nid = str(n["id"])
            if nid in seen_ids and prev_status.get(nid) is False:
                _history.add_event("online", nid, n.get("label", nid), "Online (ASUS sync)", now_iso, persist=False)

        online_count = sum(1 for n in topo.get("nodes", []) if n.get("online") is True)
        offline_count = sum(1 for n in topo.get("nodes", []) if n.get("online") is False)

        meta = topo.setdefault("meta", {})
        meta["scannedAt"] = now_iso
        meta["version"] = int(meta.get("version") or 1) + 1
        save_topology(topo)

        if _get_raw_alert_settings().get("onBaselineDrift"):
            try:
                base_path = str(Path(TOPOLOGY_PATH).parent / "baseline.json")
                if os.path.exists(base_path):
                    diff = diff_golden_baseline(base_path, topo)
                    miss_n = len(diff.get("missingNodes") or [])
                    add_n = len(diff.get("addedNodes") or [])
                    miss_l = len(diff.get("missingLinks") or [])
                    if miss_n or add_n or miss_l:
                        _alerts.notify(
                            "baseline_drift",
                            "baseline",
                            "Golden Baseline Drift",
                            f"{miss_n} missing node(s), {add_n} added node(s), {miss_l} missing link(s)",
                            now_iso,
                        )
            except Exception:
                pass

        if asus_res["newMacs"]:
            existing_by_mac = {d["mac"]: d for d in _last_new_macs if d.get("mac")}
            for item in asus_res["newMacs"]:
                mac = item.get("mac") or ""
                if mac:
                    existing_by_mac[mac] = item
                    label = item.get("hostname") or mac
                    vendor = item.get("vendor") or "Unknown"
                    ip_text = ", ".join(item.get("ips") or [])
                    if mac not in prev_new_macs_set:
                        _history.add_event("new_mac", mac, label, f"{mac} · {vendor}", now_iso, persist=False)
                    _alerts.notify("new_mac", mac, label, f"Unknown MAC {mac} ({vendor}, IP {ip_text or 'n/a'})", now_iso)
            _last_new_macs = list(existing_by_mac.values())

        _history.flush()

        duration_ms = int((time.monotonic() - t0) * 1000)
        log(
            f"ASUS sync v{meta['version']} done in {duration_ms}ms: "
            f"{asus_res['matchedClients']} matched, {len(asus_res['roamed'])} roamed, "
            f"{len(asus_res['newMacs'])} new MAC(s)"
        )
        return {
            "ok": True,
            "configured": True,
            "syncedAt": now_iso,
            "durationMs": duration_ms,
            "version": meta["version"],
            "online": online_count,
            "offline": offline_count,
            "matchedClients": asus_res["matchedClients"],
            "roamed": asus_res["roamed"],
            "ipChanges": asus_res["ipChanges"],
            "newMacs": _last_new_macs,
            "router": asus_res["router"],
            "topology": topo,
        }


def run_quick_scan(skip_mac_lookup: bool = False, subnet_override: str | None = None) -> dict[str, Any]:
    global _last_new_macs
    with _scan_lock:
        t0 = time.monotonic()
        topo = load_topology()

        subnet_str = (subnet_override or "").strip() or str((topo.get("meta") or {}).get("subnet") or "").strip() or SUBNET_OVERRIDE or "192.168.0.0/24"
        network = ipaddress.IPv4Network(subnet_str, strict=False)
        hosts = [str(h) for h in network.hosts()]
        # Safety cap: limit active sweep to /24 (254 hosts)
        if len(hosts) > 254:
            hosts = hosts[:254]

        live_by_ip = get_local_host_entries(network)
        targets = [ip for ip in hosts if ip not in live_by_ip]

        # 1. Parallel ICMP ping sweep (also populates kernel ARP table for ICMP-firewalled hosts)
        ping_responders: dict[str, int] = {}
        with concurrent.futures.ThreadPoolExecutor(max_workers=PING_WORKERS) as pool:
            inet_future = pool.submit(check_internet_connectivity)
            for ip, rtt in pool.map(ping_one, targets):
                if rtt is not None:
                    ping_responders[ip] = rtt
            try:
                internet_online, wan_rtt = inet_future.result(timeout=3.0)
            except Exception:
                internet_online, wan_rtt = False, None

        # Brief settle pause for kernel DELAY/PROBE ARP entries
        time.sleep(0.3)

        # 2. Read kernel neighbor/ARP table + OS discovery tools (nmap) when router API is not connected
        arp_by_ip = read_linux_arp(network)
        os_tools_by_ip: dict[str, dict[str, Any]] = {}
        if not (_asus and _asus.is_configured):
            os_tools_by_ip = run_os_discovery_tools(network)
            for ip, info in os_tools_by_ip.items():
                if info.get("mac") and ip not in arp_by_ip:
                    arp_by_ip[ip] = info["mac"]

        for ip, rtt in ping_responders.items():
            live_by_ip[ip] = {"mac": arp_by_ip.get(ip), "pingMs": rtt}
        for ip, mac in arp_by_ip.items():
            if ip not in live_by_ip:
                live_by_ip[ip] = {"mac": mac, "pingMs": None}
            elif not live_by_ip[ip].get("mac"):
                live_by_ip[ip]["mac"] = mac
        for ip, info in os_tools_by_ip.items():
            if ip not in live_by_ip:
                live_by_ip[ip] = {"mac": info.get("mac"), "pingMs": None}
            if info.get("hostname") and not live_by_ip[ip].get("hostname"):
                live_by_ip[ip]["hostname"] = info["hostname"]
            if info.get("vendor") and not live_by_ip[ip].get("vendor"):
                live_by_ip[ip]["vendor"] = info["vendor"]

        live_by_mac: dict[str, list[dict[str, Any]]] = {}
        for ip, entry in live_by_ip.items():
            mac = entry.get("mac")
            if mac:
                live_by_mac.setdefault(mac, []).append({"ip": ip, "pingMs": entry.get("pingMs")})

        # 3. MAC-bound matching against topology.json
        now_iso = datetime.datetime.now().astimezone().isoformat(timespec="seconds")
        mac_to_node: dict[str, dict[str, Any]] = {}
        ip_only_to_node: dict[str, dict[str, Any]] = {}
        prev_status: dict[str, bool] = {}

        for node in topo.get("nodes", []):
            if isinstance(node.get("online"), bool):
                prev_status[node["id"]] = node["online"]

            macs = get_node_mac_list(node)
            node["macs"] = macs
            if macs:
                node["mac"] = " / ".join(macs)

            mac_ip_map: dict[str, list[str]] = {}
            for k, v in (node.get("macIpMap") or {}).items():
                nk = normalize_mac(k)
                if nk:
                    mac_ip_map[nk] = list(v) if isinstance(v, list) else [str(v)]
            node["macIpMap"] = mac_ip_map

            for m in macs:
                mac_to_node[m] = node
            if not macs:
                for ip in node.get("ips") or []:
                    ip_only_to_node[ip] = node

        seen_ids: set[str] = set()
        ip_changes: list[str] = []
        new_macs: list[dict[str, Any]] = []

        for mac, entries in live_by_mac.items():
            scanned_ips = sorted({e["ip"] for e in entries}, key=ip_sort_key)
            matched = mac_to_node.get(mac)

            if not matched:
                for sip in scanned_ips:
                    if sip in ip_only_to_node:
                        matched = ip_only_to_node[sip]
                        if mac not in matched["macs"]:
                            matched["macs"].append(mac)
                            matched["mac"] = " / ".join(matched["macs"])
                        mac_to_node[mac] = matched
                        break

            if matched:
                seen_ids.add(matched["id"])
                old_ips = list(matched.get("ips") or [])
                matched["macIpMap"][mac] = scanned_ips

                combined: list[str] = []
                for mkey in matched["macs"]:
                    for ip_val in matched["macIpMap"].get(mkey, []):
                        if ip_val and ip_val not in combined:
                            combined.append(ip_val)
                if combined and combined != old_ips:
                    ip_changes.append(f"{matched.get('label', matched['id'])}: {','.join(old_ips)} -> {','.join(combined)}")
                    matched["ips"] = combined

                pings = [e["pingMs"] for e in entries if e.get("pingMs") is not None]
                if pings:
                    matched["pingMs"] = min(pings)
                matched["lastSeen"] = now_iso
                matched["online"] = True
                if not matched.get("vendor") or matched.get("id") == "router-1":
                    hint_v = next((str(e.get("vendor") or "").strip() for e in entries if e.get("vendor")), "")
                    if skip_mac_lookup:
                        m_vend = hint_v or lookup_vendor(mac)
                        m_info = None
                    else:
                        m_vend, m_info = _lookup_new_mac_info(mac, hint_v)
                    if m_vend and not matched.get("vendor"):
                        matched["vendor"] = m_vend
                    if m_info is not None and not matched.get("macInfo"):
                        matched["macInfo"] = m_info
                    if matched.get("id") == "router-1" and matched.get("vendor"):
                        if str(matched.get("label") or "").strip() == "Main Router":
                            sv = _short_vendor_name(matched["vendor"])
                            if sv:
                                matched["label"] = f"{sv} - Main Router"
                        if str(matched.get("icon") or "") in ("", "📡", "router"):
                            _rcat, ricon = _infer_category_and_icon(matched["vendor"])
                            if ricon and ricon != "unknown":
                                matched["icon"] = ricon
            else:
                first_ip = scanned_ips[0] if scanned_ips else ""
                pings = [e["pingMs"] for e in entries if e.get("pingMs") is not None]
                hint_vendor = next((str(e.get("vendor") or "").strip() for e in entries if e.get("vendor")), "")
                hint_host = next((str(e.get("hostname") or "").strip() for e in entries if e.get("hostname")), "")
                if skip_mac_lookup:
                    vendor = hint_vendor or lookup_vendor(mac)
                    mac_info = None
                    host_name = hint_host
                else:
                    vendor, mac_info = _lookup_new_mac_info(mac, hint_vendor)
                    host_name = hint_host or (resolve_hostname(first_ip) if first_ip else "")
                item: dict[str, Any] = {
                    "mac": mac,
                    "ips": scanned_ips,
                    "vendor": vendor,
                    "randomized": is_randomized_mac(mac),
                    "hostname": host_name,
                    "pingMs": min(pings) if pings else None,
                    "seenAt": now_iso,
                }
                if mac_info is not None:
                    item["macInfo"] = mac_info
                new_macs.append(item)

        # Fallback: ping/TCP-only hosts without ARP entry (e.g. across Docker/K8s NAT bridges)
        seen_new_ips = {ip_val for item in new_macs for ip_val in (item.get("ips") or [])}
        for ip, entry in sorted(live_by_ip.items(), key=lambda kv: ip_sort_key(kv[0])):
            if entry.get("mac"):
                continue
            matched_node = None
            for node in topo.get("nodes", []):
                node_ips = list(node.get("ips") or [])
                if node.get("ip") and node.get("ip") not in node_ips:
                    node_ips.append(node["ip"])
                if ip in node_ips:
                    matched_node = node
                    break
            if matched_node is not None:
                seen_ids.add(matched_node["id"])
                if entry.get("pingMs") is not None:
                    matched_node["pingMs"] = entry["pingMs"]
                matched_node["lastSeen"] = now_iso
                matched_node["online"] = True
            elif ip not in seen_new_ips:
                seen_new_ips.add(ip)
                hint_host = str(entry.get("hostname") or "").strip()
                if not hint_host and not skip_mac_lookup:
                    hint_host = resolve_hostname(ip)
                new_macs.append({
                    "mac": "",
                    "ips": [ip],
                    "vendor": str(entry.get("vendor") or "").strip(),
                    "randomized": False,
                    "hostname": hint_host,
                    "pingMs": entry.get("pingMs"),
                    "seenAt": now_iso,
                })

        came_online: list[str] = []
        went_offline: list[str] = []
        online_count = 0
        offline_count = 0
        asus_info: dict[str, Any] = {"configured": bool(_asus and _asus.is_configured), "synced": False, "roamed": [], "error": None}

        if _asus and _asus.is_configured:
            try:
                snap = _asus.fetch_snapshot()
                asus_res = apply_asus_snapshot(topo, snap, now_iso, seen_ids=seen_ids)
                asus_info.update({
                    "synced": True,
                    "roamed": asus_res["roamed"],
                    "matchedClients": asus_res["matchedClients"],
                    "router": asus_res["router"],
                })
                if asus_res["ipChanges"]:
                    ip_changes.extend(asus_res["ipChanges"])
                if asus_res["newMacs"]:
                    seen_new_macs = {d["mac"] for d in new_macs if d.get("mac")}
                    for item in asus_res["newMacs"]:
                        if item["mac"] not in seen_new_macs:
                            new_macs.append(item)
                            seen_new_macs.add(item["mac"])
            except Exception as exc:
                asus_info["error"] = str(exc)
                _last_asus_status.update({"connected": False, "lastError": str(exc)})
                log(f"ASUS quick-scan enrichment skipped: {exc}")

        dirigera_info: dict[str, Any] = {
            "configured": bool(_dirigera.is_configured),
            "synced": False,
            "error": None,
        }
        if _dirigera.cfg.enabled and _dirigera.is_configured and _dirigera.cfg.auto_sync_on_scan:
            try:
                dsnap = _dirigera.fetch_snapshot()
                d_res = apply_dirigera_snapshot(
                    topo,
                    dsnap,
                    now_iso,
                    host=_dirigera.cfg.host,
                    sync_to_map=bool(_dirigera.cfg.sync_to_map),
                )
                _record_dirigera_success(dsnap, now_iso)
                dirigera_info.update({
                    "synced": True,
                    "totalDevices": d_res["totalDevices"],
                    "reachableDevices": d_res["reachableDevices"],
                    "lowBatteryCount": d_res["lowBatteryCount"],
                    "addedCount": d_res["addedCount"],
                    "updatedCount": d_res["updatedCount"],
                })
            except Exception as exc:
                dirigera_info["error"] = str(exc)
                _last_dirigera_status.update({"connected": False, "lastError": str(exc)})
                log(f"DIRIGERA quick-scan sync skipped: {exc}")

        hue_info: dict[str, Any] = {
            "configured": bool(_hue.is_configured),
            "synced": False,
            "error": None,
        }
        if _hue.cfg.enabled and _hue.is_configured and _hue.cfg.auto_sync_on_scan:
            try:
                hsnap = _hue.fetch_snapshot()
                h_res = apply_hue_snapshot(
                    topo,
                    hsnap,
                    now_iso,
                    host=_hue.cfg.host,
                    sync_to_map=bool(_hue.cfg.sync_to_map),
                )
                _record_hue_success(hsnap, now_iso)
                hue_info.update({
                    "synced": True,
                    "totalDevices": h_res["totalDevices"],
                    "reachableDevices": h_res["reachableDevices"],
                    "lowBatteryCount": h_res["lowBatteryCount"],
                    "addedCount": h_res["addedCount"],
                    "updatedCount": h_res["updatedCount"],
                })
            except Exception as exc:
                hue_info["error"] = str(exc)
                _last_hue_status.update({"connected": False, "lastError": str(exc)})
                log(f"Philips Hue quick-scan sync skipped: {exc}")

        if _sagemcom.cfg.enabled and _sagemcom.is_configured and _sagemcom.cfg.auto_sync_on_scan:
            try:
                ssnap = _sagemcom.fetch_snapshot()
                apply_sagemcom_snapshot(topo, ssnap, now_iso, host=_sagemcom.cfg.host)
                _record_sagemcom_success(ssnap, now_iso)
            except Exception as exc:
                _last_sagemcom_status.update({"connected": False, "lastError": str(exc)})
                log(f"Sagemcom quick-scan sync skipped: {exc}")

        prev_new_macs_set = {d["mac"] for d in _last_new_macs if d.get("mac")}
        for node in topo.get("nodes", []):
            has_ip = bool(node.get("ips"))
            nid = node["id"]
            label = node.get("label", nid)
            if is_wan_node(node):
                if internet_online:
                    node["online"] = True
                    node["lastSeen"] = now_iso
                    if str(node.get("category") or "").strip().lower() == "wan" and wan_rtt is not None:
                        node["pingMs"] = wan_rtt
                    online_count += 1
                    if prev_status.get(nid) is False:
                        came_online.append(label)
                        detail = f"Internet connected ({wan_rtt}ms)" if wan_rtt is not None else "Internet connected"
                        _history.add_event("online", nid, label, detail, now_iso, persist=False)
                else:
                    node["online"] = False
                    offline_count += 1
                    if prev_status.get(nid) is True:
                        went_offline.append(label)
                        _history.add_event("offline", nid, label, "Internet disconnected", now_iso, persist=False)
                        if node.get("critical") is True:
                            _alerts.notify("critical_offline", nid, label, f"Critical device {label} went offline (Internet disconnected)", now_iso)
            elif is_mesh_child_node(node):
                cur_on = node.get("online")
                if cur_on is True:
                    online_count += 1
                    if prev_status.get(nid) is False:
                        came_online.append(label)
                        _history.add_event("online", nid, label, "Reachable (Mesh/DIRIGERA)", now_iso, persist=False)
                elif cur_on is False:
                    offline_count += 1
                    if prev_status.get(nid) is True:
                        went_offline.append(label)
                        _history.add_event("offline", nid, label, "Unreachable (Mesh/DIRIGERA)", now_iso, persist=False)
                        if node.get("critical") is True:
                            _alerts.notify("critical_offline", nid, label, f"Critical device {label} went offline", now_iso)
            elif nid in seen_ids:
                node["online"] = True
                online_count += 1
                if prev_status.get(nid) is False:
                    came_online.append(label)
                    ping_val = node.get("pingMs")
                    detail = f"Online ({ping_val}ms)" if ping_val is not None else "Online"
                    _history.add_event("online", nid, label, detail, now_iso, persist=False)
            elif node.get("discovered") or has_ip:
                node["online"] = False
                offline_count += 1
                if prev_status.get(nid) is True:
                    went_offline.append(label)
                    _history.add_event("offline", nid, label, "Device went offline", now_iso, persist=False)
                    if node.get("critical") is True:
                        _alerts.notify("critical_offline", nid, label, f"Critical device {label} went offline", now_iso)

        for item in new_macs:
            mac = item.get("mac") or ""
            if not mac:
                continue
            item_label = item.get("hostname") or mac
            vendor = item.get("vendor") or "Unknown"
            ip_text = ", ".join(item.get("ips") or [])
            if mac not in prev_new_macs_set:
                _history.add_event("new_mac", mac, item_label, f"{mac} · {vendor}", now_iso, persist=False)
            _alerts.notify("new_mac", mac, item_label, f"Unknown MAC {mac} ({vendor}, IP {ip_text or 'n/a'})", now_iso)

        svc_res = probe_topology_services(topo)
        _history.record_service_latency(topo, now_iso)
        for tr in svc_res.get("downTransitions") or []:
            _history.add_event(
                "service_down",
                tr["nodeId"],
                tr["label"],
                f"{tr['name']} (:{tr['port']}) unreachable",
                now_iso,
                persist=False,
            )
            _alerts.notify(
                "service_down",
                tr["nodeId"],
                tr["label"],
                f"Service {tr['name']} (:{tr['port']}) on {tr['label']} went down",
                now_iso,
            )
        for exp in svc_res.get("expiringTls") or []:
            _alerts.notify(
                "tls_expiring",
                exp["nodeId"],
                exp["label"],
                f"TLS certificate for {exp['name']} (:{exp['port']}) expires in {exp['tlsDaysLeft']}d",
                now_iso,
            )

        _history.flush()

        mac_cfg = _get_raw_maclookup_settings()
        if mac_cfg.get("enabled") and mac_cfg.get("autoEnrich"):
            try:
                _mac_lookup.enrich_topology(topo, only_missing=True, max_api_calls=6, stop_event=_stop_event)
            except Exception as exc:
                log(f"Scan MAC enrichment skipped: {exc}")

        meta = topo.setdefault("meta", {})
        meta["scannedAt"] = now_iso
        meta["version"] = int(meta.get("version") or 1) + 1
        save_topology(topo)

        if _get_raw_alert_settings().get("onBaselineDrift"):
            try:
                base_path = str(Path(TOPOLOGY_PATH).parent / "baseline.json")
                if os.path.exists(base_path):
                    diff = diff_golden_baseline(base_path, topo)
                    miss_n = len(diff.get("missingNodes") or [])
                    add_n = len(diff.get("addedNodes") or [])
                    miss_l = len(diff.get("missingLinks") or [])
                    if miss_n or add_n or miss_l:
                        _alerts.notify(
                            "baseline_drift",
                            "baseline",
                            "Golden Baseline Drift",
                            f"{miss_n} missing node(s), {add_n} added node(s), {miss_l} missing link(s)",
                            now_iso,
                        )
            except Exception:
                pass

        try:
            nodes = [n for n in (topo.get("nodes") or []) if isinstance(n, dict)]
            for n in nodes:
                nid_s = str(n.get('id') or '')
                ip_s = str(n.get('ip') or '').strip()
                if not ip_s and isinstance(n.get('ips'), list) and n['ips']:
                    ip_s = str(n['ips'][0] or '').strip()
                on_b = bool(n.get('online')) or str(n.get('status') or '').lower() == 'online'
                if ip_s:
                    record_latency_sample(DATA_DIR, ip_s, n.get('pingMs') if on_b else None, on_b, flush=False)
                if nid_s:
                    record_incident_transition(DATA_DIR, nid_s, str(n.get('label') or nid_s), ip_s, 'up' if on_b else 'down')
            flush_latency_history(DATA_DIR)
            evaluate_rogue_devices(DATA_DIR, nodes)
            run_due_config_backups(DATA_DIR, _alerts.notify)
        except Exception:
            pass

        duration_ms = int((time.monotonic() - t0) * 1000)
        _last_new_macs = list(new_macs)
        log(
            f"Quick scan v{meta['version']} done in {duration_ms}ms: "
            f"{online_count} online, {offline_count} offline, {len(new_macs)} unknown MAC(s)"
        )

        return {
            "ok": True,
            "scannedAt": now_iso,
            "durationMs": duration_ms,
            "version": meta["version"],
            "internetOnline": internet_online,
            "online": online_count,
            "offline": offline_count,
            "cameOnline": came_online,
            "wentOffline": went_offline,
            "ipChanges": ip_changes,
            "newMacs": new_macs,
            "asus": asus_info,
            "dirigera": dirigera_info,
            "hue": hue_info,
            "topology": topo,
        }


_MAX_BODY_DRAIN = 16 * 1024 * 1024


class _CountingReader:
    """Wraps a request's rfile and counts the bytes a handler consumes."""

    def __init__(self, raw: Any) -> None:
        self.raw = raw
        self.count = 0

    def read(self, n: int = -1) -> bytes:
        data = self.raw.read(n)
        self.count += len(data)
        return data

    def readline(self, limit: int = -1) -> bytes:
        data = self.raw.readline(limit)
        self.count += len(data)
        return data

    def read1(self, n: int = -1) -> bytes:
        data = self.raw.read1(n)
        self.count += len(data)
        return data

    def readinto(self, b: Any) -> int:
        got = self.raw.readinto(b) or 0
        self.count += got
        return got

    def __getattr__(self, name: str) -> Any:
        return getattr(self.raw, name)



USER_PREF_LANGS = frozenset("en fi sv de fr it pl et lv lt nb da nl el bg hu sk sl ga mt uk sq is sr es pt hi th ko ja cs".split())
_TZ_RE = re.compile(r"^(UTC|[A-Za-z_]+(/[A-Za-z0-9_+\-]+){1,2})$")


def clean_user_prefs(body: dict[str, Any]) -> tuple[dict[str, Any], list[str]]:
    """Per-user display preferences (language, date style, clock, time zone): known keys are checked, other
    keys (map view, panels) pass through as before. Returns (prefs to save, names of invalid keys)."""
    out: dict[str, Any] = {}
    bad: list[str] = []
    checks = {
        "lang": lambda v: v in USER_PREF_LANGS,
        "dateFormat": lambda v: v in ("dmy", "mdy", "ymd"),
        "timeFormat": lambda v: v in ("12h", "24h"),
        "timeZone": lambda v: v == "" or (len(v) <= 64 and bool(_TZ_RE.match(v))),
    }
    for k, v in (body or {}).items():
        if k in checks:
            v = str(v if v is not None else "").strip()
            if not checks[k](v):
                bad.append(k)
                continue
        out[str(k)[:64]] = v
    return out, bad


class LanMapHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt: str, *args: Any) -> None:
        # Keep container logs clean; scan/API events log explicitly
        pass

    def _request_origin_allowed(self) -> bool:
        """A request with no Origin (curl, agents, same-origin GET) or a same-origin/allowlisted one."""
        origin = str(self.headers.get("Origin") or "").strip()
        if not origin:
            return True
        if origin in CORS_ALLOWED_ORIGINS:
            return True
        try:
            o_host = (urlparse(origin).netloc or "").lower()
        except ValueError:
            return False
        hosts = {str(self.headers.get("Host") or "").strip().lower()}
        # Behind a reverse proxy the public host arrives in X-Forwarded-Host.
        hosts |= {h.strip().lower() for h in str(self.headers.get("X-Forwarded-Host") or "").split(",")}
        hosts.discard("")
        return bool(o_host) and o_host in hosts

    def _send_cors_headers(self) -> None:
        # The UI is same-origin and needs no CORS. v5.8.9 sent "Allow-Origin: *" plus
        # "Allow-Private-Network: true", which let any website the user visited read this API.
        # Cross-origin access is now opt-in per origin via LANMAP_CORS_ORIGINS; PNA is never granted.
        origin = str(self.headers.get("Origin") or "").strip()
        if origin and origin in CORS_ALLOWED_ORIGINS:
            self.send_header("Access-Control-Allow-Origin", origin)
            self.send_header("Vary", "Origin")
            self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
            self.send_header("Access-Control-Allow-Headers", "Content-Type, X-LanMap-Token, X-Api-Key, Authorization")

    def _cookie_token(self) -> str:
        raw = self.headers.get("Cookie") or ""
        for part in raw.split(";"):
            k, _, v = part.strip().partition("=")
            if k == SESSION_COOKIE_NAME:
                return v.strip()
        return ""

    def _companion_origin(self) -> str:
        """This Control Center's browser origin (scheme://host[:port]) for the Tech Companion's --allow-origin.

        Built from the request, so it is the address the technician's browser uses. Returns "" when the host
        is not a plain host name / IP (it is pasted into a PowerShell / bash command line).
        """
        host = str(self.headers.get("X-Forwarded-Host") or self.headers.get("Host") or "").split(",")[0].strip()
        if not re.fullmatch(r"(?:[A-Za-z0-9](?:[A-Za-z0-9.-]{0,252})|\[[0-9A-Fa-f:.]{2,45}\])(?::[0-9]{1,5})?", host):
            return ""
        is_https = isinstance(self.connection, ssl.SSLSocket) or \
            str(self.headers.get("X-Forwarded-Proto") or "").lower() == "https"
        return f"{'https' if is_https else 'http'}://{host.lower()}"

    def _set_session_cookie(self, token: str) -> None:
        """Queue a Set-Cookie for the read-only login session (sent by end_headers)."""
        secure = "; Secure" if isinstance(self.connection, ssl.SSLSocket) or \
            str(self.headers.get("X-Forwarded-Proto") or "").lower() == "https" else ""
        if token:
            self._pending_cookie = f"{SESSION_COOKIE_NAME}={token}; Path=/; HttpOnly; SameSite=Strict{secure}"
        else:
            self._pending_cookie = f"{SESSION_COOKIE_NAME}=; Path=/; Max-Age=0; HttpOnly; SameSite=Strict{secure}"

    def end_headers(self) -> None:
        pending = getattr(self, "_pending_cookie", None)
        if pending:
            self._pending_cookie = None
            self.send_header("Set-Cookie", pending)
        # Baseline browser hardening headers on every response.
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "SAMEORIGIN")
        self.send_header("Referrer-Policy", "no-referrer")
        # No includeSubDomains: served on a parent domain it would force HTTPS on every sibling host for a year.
        if isinstance(self.connection, ssl.SSLSocket) or str(self.headers.get("X-Forwarded-Proto") or "").lower() == "https":
            self.send_header("Strict-Transport-Security", "max-age=31536000")
        super().end_headers()

    def _post_session_ok(self) -> bool:
        """True when a POST comes from a signed-in admin / Business Mode session or carries an API key.

        Header only: the session cookie is deliberately not accepted for POSTs (CSRF).
        """
        tok = str(self.headers.get("X-LanMap-Token") or "").strip()
        if tok and _auth.is_valid_token(tok):
            return True
        auth_hdr = str(self.headers.get("Authorization") or "")
        api_key = str(self.headers.get("X-Api-Key") or (auth_hdr[7:].strip() if auth_hdr.lower().startswith("bearer ") else ""))
        if api_key and _auth.is_valid_api_key(api_key):
            return True
        if tok:
            with _settings_lock:
                return bm_get_session_user(_read_settings_file(), tok) is not None
        return False

    def _login_gate_ok(self, qs: dict[str, list[str]]) -> bool:
        """True when this GET may read data under require-login.

        Accepted: X-LanMap-Token header (admin / Business Mode session), the HttpOnly session
        cookie (lets <img>, <a download>, EventSource work), an API key, or a guest token.
        The cookie is only ever honoured here, for reads. Admin POSTs still need the header,
        so the cookie adds no CSRF exposure. Tokens in the query string are not accepted.
        """
        hdr_tok = str(self.headers.get("X-LanMap-Token") or "").strip()
        cookie_tok = self._cookie_token()
        for tok, from_header in ((hdr_tok, True), (cookie_tok, False)):
            if not tok:
                continue
            ok = _auth.is_valid_token(tok)
            if not ok:
                with _settings_lock:
                    ok = bm_get_session_user(_read_settings_file(), tok) is not None
            if ok:
                if from_header and tok != cookie_tok:
                    self._set_session_cookie(tok)
                return True
        if cookie_tok:
            self._set_session_cookie("")  # stale cookie: clear it
        api_key = str(self.headers.get("X-Api-Key") or "").strip()
        auth_hdr = str(self.headers.get("Authorization") or "")
        if not api_key and auth_hdr.lower().startswith("bearer "):
            api_key = auth_hdr[7:].strip()
        if api_key:
            try:
                with _settings_lock:
                    if _auth.is_valid_api_key(api_key):
                        return True
            except Exception:
                pass
        guest_tok = str(self.headers.get("X-Guest-Token") or (qs.get("guest") or [""])[0]).strip()
        if guest_tok and is_valid_guest_token(DATA_DIR, guest_tok):
            req_path = urlparse(self.path).path
            guest_allowed_exact = frozenset({
                "/topology-data.js", "/topology.json", "/api/topology", "/api/history",
                "/api/v48/branding", "/api/v56/i18n-overrides", "/api/v24/racks",
                "/api/v38/ipam/summary", "/api/v39/status-page/config", "/status", "/status/",
            })
            if req_path in guest_allowed_exact or req_path.startswith("/api/images/"):
                return True
        return False

    def _rmm_group(self, requested: str | None = None) -> str:
        """The RMM role (user group) this request acts as, decided by the server.

        Admin PIN sessions and API keys are full administrators and may pick any role (the role dropdown).
        A Business Mode / SSO user (via X-LanMap-Token header OR HttpOnly session cookie on GETs) gets only
        a role their sign-in groups are mapped to. Fails closed if no valid session resolves."""
        req = str(requested if requested is not None else (self.headers.get("X-LanMap-Rmm-Group") or "")).strip() or "ugrp_admins"
        cache = getattr(self, "_rmm_group_cache", None)
        if cache and cache[0] == req:
            return cache[1]
        hdr_tok = str(self.headers.get("X-LanMap-Token") or "").strip()
        cookie_tok = self._cookie_token()
        auth_hdr = self.headers.get("Authorization") or ""
        api_key = str(self.headers.get("X-Api-Key") or (auth_hdr[7:].strip() if auth_hdr.lower().startswith("bearer ") else "")).strip()
        is_admin = bool(
            (hdr_tok and _auth.is_valid_token(hdr_tok))
            or (cookie_tok and _auth.is_valid_token(cookie_tok))
            or (api_key and _auth.is_valid_api_key(api_key))
        )
        if is_admin:
            gid = req
        else:
            usr = None
            try:
                with _settings_lock:
                    saved = _read_settings_file()
                for cand_tok in (hdr_tok, cookie_tok):
                    if cand_tok:
                        usr = bm_get_session_user(saved, cand_tok)
                        if usr:
                            break
            except Exception:
                usr = None
            if usr:
                gid = resolve_rmm_group_for_user(DATA_DIR, list(usr.get("groups") or []), req)[0]
            else:
                gid = RMM_UNAUTHENTICATED
        self._rmm_group_cache = (req, gid)
        return gid

    def _build_scoped_report(self, rtype: str, cid: str) -> tuple[dict[str, Any] | None, Any]:
        """Generate an RMM report as the requesting user may see it: the role needs the report's RMM permission,
        and a role limited to some customers only gets those customers (asking for another one is refused)."""
        gid = self._rmm_group()
        perm = {"terminal_usage": "rmm_agent_admin", "rmm_audit_activity": "rmm_agent_admin", "patch_summary": "rmm_updates"}.get(rtype, "rmm_view")
        ok_p, err_p = check_rmm_permission(DATA_DIR, gid, perm)
        if not ok_p:
            return {"ok": False, "error": err_p}, HTTPStatus.FORBIDDEN
        scope = rmm_group_customer_scope(DATA_DIR, gid)
        if scope is not None and cid and cid != "all" and cid not in scope:
            return {"ok": False, "error": "Your role cannot see this customer."}, HTTPStatus.FORBIDDEN
        term_rows = lannoc_session_log.usage_rows(DATA_DIR, since_ts=time.time() - 30 * 86400) if rtype == "terminal_usage" else None
        res = generate_report(
            DATA_DIR, rtype, customer_id=cid, rmm_agents=(list_rmm_agents(DATA_DIR).get("agents") or []),
            rmm_audit=read_rmm_audit(DATA_DIR, limit=500), terminal_sessions=term_rows,
            allowed_customers=set(scope) if scope is not None else None,
        )
        return res, (HTTPStatus.OK if res.get("ok") else HTTPStatus.BAD_REQUEST)

    def _rmm_agent_scope_refusal(self, agent_ids: list[str]) -> str:
        """A role limited to some customers may only act on those customers' agents. This was only applied to the
        agent list, so a limited technician could run commands, kill processes or open sessions on any agent id."""
        ids = [str(a).strip() for a in agent_ids if str(a or "").strip()]
        if not ids:
            return ""
        scope = rmm_group_customer_scope(DATA_DIR, self._rmm_group())
        if scope is None:
            return ""
        allowed = set(scope)
        agents = {str(a.get("agent_id") or ""): a for a in (list_rmm_agents(DATA_DIR).get("agents") or [])}
        for aid in ids:
            ag = agents.get(aid)
            if ag is not None and str(ag.get("customer_id") or "") not in allowed:
                return "Your role cannot manage this customer's endpoints."
        return ""

    def _report_admin_ok(self) -> bool:
        """Administrator for reports: Admin PIN session (header or cookie, so download links work), an API key,
        or a Business Mode / SSO user with settings:write. Open when neither a PIN nor Business Mode is set up."""
        with _settings_lock:
            saved = _read_settings_file()
        bm_on = bool((saved.get("businessMode") or {}).get("enabled", False))
        if not (_is_pin_enabled() or bm_on):
            return True
        auth_hdr = str(self.headers.get("Authorization") or "")
        api_key = str(self.headers.get("X-Api-Key") or "").strip() or (auth_hdr[7:].strip() if auth_hdr.lower().startswith("bearer ") else "")
        if api_key and _auth.is_valid_api_key(api_key):
            return True
        for tok in (str(self.headers.get("X-LanMap-Token") or "").strip(), self._cookie_token()):
            if not tok:
                continue
            if _auth.is_valid_token(tok):
                return True
            usr = bm_get_session_user(saved, tok) if bm_on else None
            if usr and "settings:write" in set(usr.get("permissions") or []):
                return True
        return False

    def _known_sites(self) -> dict[str, Any]:
        """Every site name Z9 Control Center knows, for the site pickers: map devices and networks, sites created
        from a picker (topology meta.sites), RMM customers and endpoints (within the role's customer
        scope) and network probes. Nothing is invented: no site means an empty list."""
        found: dict[str, dict[str, Any]] = {}

        def add(name: Any, source: str) -> None:
            nm = str(name or "").strip()[:64]
            if not nm:
                return
            rec = found.setdefault(nm.casefold(), {"name": nm, "sources": []})
            if source not in rec["sources"]:
                rec["sources"].append(source)

        try:
            topo = load_topology()
        except Exception:
            topo = {}
        for n in topo.get("nodes") or []:
            if isinstance(n, dict):
                add(n.get("site"), "map")
        meta = topo.get("meta") if isinstance(topo.get("meta"), dict) else {}
        for net in meta.get("networks") or []:
            if isinstance(net, dict):
                add(net.get("site"), "network")
        for nm in meta.get("sites") or []:
            add(nm, "created")
        gid = self._rmm_group()
        if check_rmm_permission(DATA_DIR, gid, "rmm_view")[0]:
            scope = rmm_group_customer_scope(DATA_DIR, gid)
            for nm, src in known_rmm_sites(DATA_DIR, set(scope) if scope is not None else None):
                add(nm, src)
            for p in (list_probes(DATA_DIR).get("probes") or []):
                if not p.get("revoked"):
                    add(p.get("siteName"), "probe")
        sites = sorted(found.values(), key=lambda r: r["name"].casefold())
        return {"ok": True, "sites": sites}

    def _rmm_actor(self, step_up: dict[str, Any] | None = None) -> str:
        """Who is acting, for the audit and session logs: the signed-in user (Business Mode / SSO), else the
        user that passed an SSO step-up, else 'Admin PIN'. Never taken from the request body."""
        try:
            with _settings_lock:
                saved = _read_settings_file()
            usr = bm_get_session_user(saved, self.headers.get("X-LanMap-Token"))
            if usr and usr.get("username"):
                return str(usr["username"])[:64]
        except Exception:
            pass
        op = str((step_up or {}).get("operator") or "")
        if op and not op.startswith("ugrp_") and op != "admin":
            return op[:64]
        return "Admin PIN"

    def _send_step_up_result(self, info: dict[str, Any]) -> None:
        """End of an SSO step-up popup: hand the step-up token to the Z9 Control Center window that opened it."""
        same_user = str(info.get("username") or "").strip().lower() == str(info.get("stepUpUser") or "").strip().lower()
        auth_t = info.get("authTime")
        fresh = auth_t is None or float(auth_t) >= float(info.get("stepUpStartedAt") or 0) - 120
        if same_user and fresh:
            res = issue_step_up_token(DATA_DIR, operator=str(info.get("username") or ""), group_id=str(info.get("stepUpGroup") or "ugrp_admins"))
            result = {"ok": True, "step_up_token": res["step_up_token"], "expires_in_sec": res["expires_in_sec"]}
            text = "Verified. You can close this window and return to Z9 Control Center."
        else:
            result = {"ok": False, "error": "You signed in as a different user." if not same_user else "The sign-in was not fresh. Try again."}
            text = "Not verified: " + result["error"]
        ticket = str(info.get("stepUpTicket") or "")
        if ticket:
            with _SSO_STEP_UP_LOCK:
                _SSO_STEP_UP_RESULTS[ticket] = {"user": str(info.get("stepUpUser") or ""), "result": result, "expires_at": time.time() + 300}
        nonce = secrets.token_urlsafe(16)
        page = (
            "<!DOCTYPE html><meta charset=utf-8><title>Z9 Control Center</title>"
            f"<p style=\"font-family:sans-serif\">{html.escape(text)}</p>"
            f"<script nonce=\"{nonce}\">setTimeout(function(){{window.close()}},800)</script>"
        )
        self._send_bytes(HTTPStatus.OK, "text/html; charset=utf-8", page.encode("utf-8"), {
            "Content-Security-Policy": f"default-src 'none'; script-src 'nonce-{nonce}'",
            "Referrer-Policy": "no-referrer",
        })

    def _send_bytes(self, status: int, content_type: str, data: bytes, extra_headers: dict[str, str] | None = None) -> None:
        try:
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            for hk, hv in (extra_headers or {}).items():
                self.send_header(hk, hv)
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self._send_cors_headers()
            self.end_headers()
            if data:
                self.wfile.write(data)
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            pass

    def _send_json(self, status: int, payload: Any) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self._send_bytes(status, "application/json; charset=utf-8", body)

    def _send_error(
        self,
        status: int,
        error: str,
        error_key: str = "",
        error_params: dict[str, Any] | None = None,
        **extra: Any,
    ) -> None:
        payload: dict[str, Any] = {"ok": False, "error": error}
        if error_key:
            payload["error_key"] = error_key
        if error_params:
            payload["error_params"] = error_params
        if extra:
            payload.update(extra)
        self._send_json(status, payload)

    def _read_json_body(self, allow_empty: bool = True) -> Any:
        length = int(self.headers.get("Content-Length", "0") or "0")
        if length < 0 or length > 16 * 1024 * 1024:
            raise ValueError("Invalid Content-Length")
        if length == 0:
            if allow_empty:
                return {}
            raise ValueError("Empty request body")
        raw = getattr(self, "_json_body_raw", None)
        if raw is None:
            raw = self.rfile.read(length)
            self._json_body_raw = raw  # a pre-check (RMM customer scope) may read it before the route does
        if not raw.strip():
            if allow_empty:
                return {}
            raise ValueError("Empty request body")
        try:
            text = raw.decode("utf-8")
        except UnicodeDecodeError:
            # Windows PowerShell 5.1 Invoke-RestMethod sends string bodies as CP1252/Latin-1 on older agents.
            text = raw.decode("cp1252", errors="replace")
        return json.loads(text)

    def _client_key(self) -> str:
        return str((self.client_address or ("", 0))[0])

    def _send_setup_required(self) -> None:
        _get_or_create_setup_token()
        self._send_json(HTTPStatus.UNAUTHORIZED, {
            "ok": False,
            "setupRequired": True,
            "locked": True,
            "error": "Admin PIN setup required. Open the web UI and enter the setup token from the server log.",
        })

    def _setup_gate_get(self, path: str) -> bool:
        """Return True if the request was answered because Admin PIN setup is pending."""
        if not _setup_required():
            return False
        if path in SETUP_OPEN_GET_PATHS:
            return False
        if path in SETUP_REDIRECT_PAGES:
            _get_or_create_setup_token()
            self.send_response(HTTPStatus.FOUND)
            self.send_header("Location", "/setup.html")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", "0")
            self.end_headers()
            return True
        if path.startswith("/api/") or path in SETUP_BLOCKED_DATA_PATHS or path.startswith("/guest-wifi/"):
            self._send_setup_required()
            return True
        return False  # static assets (setup.html, icons, js/css) stay available

    def _setup_gate_post(self, path: str) -> bool:
        if not _setup_required() or path in SETUP_OPEN_POST_PATHS:
            return False
        self._send_setup_required()
        return True

    def do_OPTIONS(self) -> None:
        self._send_bytes(HTTPStatus.NO_CONTENT, "text/plain", b"")

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        path = parsed.path
        qs = parse_qs(parsed.query)

        # ACME HTTP-01 challenge responder (must always be reachable over plain HTTP without auth)
        if path.startswith("/.well-known/acme-challenge/"):
            tok = path[len("/.well-known/acme-challenge/") :].strip()
            val = _get_tls_manager().challenge_store.get(tok) if tok else None
            if val is not None:
                body = val.encode("ascii")
                self.send_response(HTTPStatus.OK)
                self.send_header("Content-Type", "text/plain; charset=ascii")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                return
            self.send_error(HTTPStatus.NOT_FOUND, "ACME challenge token not found")
            return

        # Optional HTTP -> HTTPS redirect (always exempts ACME challenges, /api/ping, and loopback healthchecks)
        is_https = isinstance(self.connection, ssl.SSLSocket) or (
            str(self.headers.get("X-Forwarded-Proto") or "").lower() == "https"
        )
        # Agents, probes and installer downloads stay on plain HTTP when asked so: an agent enrolled over HTTP
        # (or curl fetching an installer) must not be bounced to a certificate it cannot check.
        _no_redirect = path == "/api/ping" or path.startswith(("/api/v56/rmm-agent/", "/api/v52/probe", "/api/v52/msp/probe"))
        if not is_https and not _no_redirect:
            client_ip = str((self.client_address or ("", 0))[0])
            if client_ip not in ("127.0.0.1", "::1"):
                do_redir, cfg_dom, https_port = _get_tls_manager().should_redirect_http()
                if do_redir:
                    host_hdr = str(self.headers.get("Host") or "").split(":", 1)[0].strip()
                    if host_hdr and not re.match(r"^[A-Za-z0-9.\[\]:-]{1,253}$", host_hdr):
                        host_hdr = ""
                    target_host = cfg_dom or host_hdr or "localhost"
                    port_part = "" if https_port == 443 else f":{https_port}"
                    safe_path = self.path if self.path.startswith("/") and not self.path.startswith("//") else "/"
                    target_url = f"https://{target_host}{port_part}{safe_path}"
                    self.send_response(HTTPStatus.TEMPORARY_REDIRECT)
                    self.send_header("Location", target_url)
                    self.send_header("Content-Length", "0")
                    self.end_headers()
                    return

        if self._setup_gate_get(path):
            return

        if path in ("/status", "/status/"):
            with _settings_lock:
                saved = _read_settings_file()
            sp_cfg = get_status_page_config(saved)
            if not sp_cfg.get("enabled", True):
                self.send_error(HTTPStatus.NOT_FOUND, "Status page disabled")
                return
            if _is_require_login() and not sp_cfg.get("publicAccess", True):
                if not self._login_gate_ok(qs):
                    self.send_error(HTTPStatus.UNAUTHORIZED, "Authentication required for /status")
                    return
            html_bytes = build_status_page_html(saved, load_topology(), DATA_DIR).encode("utf-8")
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(html_bytes)))
            self.end_headers()
            self.wfile.write(html_bytes)
            return

        if path in ("/guest-wifi/qr.svg", "/guest-wifi/qr.png", "/guest-wifi/screen", "/guest-wifi/screen/"):
            with _settings_lock:
                saved = _read_settings_file()
            gw_cfg = get_guest_wifi_config(DATA_DIR).get("config") or {}
            if not gw_cfg.get("publicInfoscreen", True):
                tok = self.headers.get("X-LanMap-Token") or (qs.get("token") or [""])[0]
                if not (_auth.is_valid_token(tok) or bm_get_session_user(saved, tok) is not None):
                    self.send_error(HTTPStatus.NOT_FOUND, "Public Guest Wi-Fi Infoscreen is disabled")
                    return
            plang = str((qs.get("lang") or [""])[0]).strip()[:8]
            ptheme = str((qs.get("theme") or [""])[0]).strip()[:12]
            qr_only = str((qs.get("qr_only") or [""])[0]).strip() in ("1", "true", "yes")
            if path == "/guest-wifi/qr.svg":
                payload = build_guest_wifi_qr_svg(DATA_DIR, saved=saved, lang=plang, theme=ptheme, qr_only=qr_only)
                ctype = "image/svg+xml; charset=utf-8"
            elif path == "/guest-wifi/qr.png":
                payload = build_guest_wifi_qr_png(DATA_DIR, saved=saved, theme=ptheme, qr_only=qr_only)
                ctype = "image/png"
            else:
                payload = build_guest_wifi_infoscreen_html(DATA_DIR, saved=saved, lang=plang, theme=ptheme).encode("utf-8")
                ctype = "text/html; charset=utf-8"
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(payload)))
            self.send_header("Cache-Control", "no-store, max-age=0")
            self.end_headers()
            self.wfile.write(payload)
            return

        # Require-login gate (default ON): every /api/* GET plus the raw topology/metrics paths.
        gated = (
            (path.startswith("/api/") and path not in LOGIN_GATE_EXEMPT_GET_PATHS
             and not path.startswith(LOGIN_GATE_EXEMPT_GET_PREFIXES))
            or path in LOGIN_GATE_DATA_PATHS
        )
        if gated and _is_require_login() and not self._login_gate_ok(qs):
            if path == "/topology-data.js":
                # Loaded by a plain <script> tag. Serve an empty topology; the app pulls the real
                # one from /api/topology once the user has signed in.
                self._send_bytes(HTTPStatus.OK, "application/javascript; charset=utf-8",
                                 b"window.TOPOLOGY_DATA = null; window.LANMAP_LOGIN_REQUIRED = true;\n")
                return
            self._send_json(HTTPStatus.UNAUTHORIZED, {"ok": False, "requireLogin": True, "error": "Login required"})
            return
        if path.startswith("/api/v56/rmm-agent/") and (qs.get("agent_id") or qs.get("agentId")):
            why = self._rmm_agent_scope_refusal([str((qs.get("agent_id") or qs.get("agentId") or [""])[0])])
            if why:
                self._send_json(HTTPStatus.FORBIDDEN, {"ok": False, "error": why})
                return

        if path == "/api/onboarding/status":
            saved = _read_settings_file()
            ui_prefs = saved.get("uiPreferences") if isinstance(saved.get("uiPreferences"), dict) else {}
            xff = str(self.headers.get("X-Forwarded-For") or "").split(",")[0].strip()
            hint_ips = [
                self.headers.get("Host") or "",
                xff,
                self.headers.get("X-Real-IP") or "",
                self.client_address[0] if getattr(self, "client_address", None) else "",
            ]
            det_nets = detect_local_networks(hint_ips=hint_ips)
            det_sub, det_gw = det_nets[0]
            try:
                node_count = len((load_topology().get("nodes") or []))
            except Exception:
                node_count = 0
            needs_ob = (not bool(saved.get("onboardingComplete"))) and (node_count <= 2)
            self._send_json(HTTPStatus.OK, {
                "ok": True,
                "needsOnboarding": needs_ob,
                "detectedSubnet": det_sub,
                "detectedGateway": det_gw,
                "detectedSubnets": [{"subnet": s, "gateway": g} for s, g in det_nets],
                "hasDemo": DEMO_TOPOLOGY_PATH.is_file(),
                "isWindowsStandalone": False,
                "lang": str(ui_prefs.get("lang") or "en"),
                "theme": str(ui_prefs.get("theme") or "dark"),
            })
            return

        if path == "/api/ping":
            caps = [
                "quick-scan",
                "save-topology",
                "wol",
                "new-devices",
                "settings",
                "history",
                "backups",
                "service-check",
                "alerts",
                "mac-lookup",
                "diagnostics",
                "wan-latency",
                "node-metrics",
                "images",
                "auth",
                "dirigera",
            ]
            if _asus and _asus.is_configured:
                caps.extend(["asus-sync", "asus-live"])
            self._send_json(HTTPStatus.OK, {
                "ok": True,
                "service": "lanmap",
                "version": APP_VERSION,
                "buildBranch": APP_BUILD_BRANCH,
                "buildSha": APP_BUILD_SHA,
                "platform": sys.platform,
                "capabilities": caps,
                "asusConfigured": bool(_asus and _asus.is_configured),
                "dirigeraConfigured": bool(_dirigera.is_configured),
                "newMacCount": len(_last_new_macs),
            })
            return

        if path == "/api/settings":
            self._send_json(HTTPStatus.OK, _get_sanitized_settings())
            return

        if path == "/api/cloud-backup/oauth-url":
            from urllib.parse import urlencode
            cfg = _get_gdrive_cfg()
            client_id = str((qs.get("clientId") or [""])[0] or cfg.get("clientId") or "").strip()
            proto = str(self.headers.get("X-Forwarded-Proto") or "http").split(",")[0].strip()
            host_hdr = str(self.headers.get("Host") or "localhost:30027").strip()
            origin = str((qs.get("origin") or [""])[0] or f"{proto}://{host_hdr}").rstrip("/")
            redirect_uri = f"{origin}/api/cloud-backup/oauth-callback"
            if not client_id:
                self._send_json(HTTPStatus.OK, {"ok": False, "error": "Enter and save your OAuth2 Client ID first.", "redirectUri": redirect_uri})
                return
            if not self._report_admin_ok():
                self._send_json(HTTPStatus.FORBIDDEN, {"ok": False, "error": "Only an administrator can connect Google Drive."})
                return
            # One-time state, as for the report mailbox: the callback only accepts a sign-in this server
            # started, so nobody can link their own Drive and receive this server's backups.
            gd_state = f"gdrive_{secrets.token_urlsafe(24)}"
            with _REPORT_OAUTH_LOCK:
                now_t = time.time()
                for k in [k for k, v in _REPORT_OAUTH_STATES.items() if v[2] < now_t]:
                    _REPORT_OAUTH_STATES.pop(k, None)
                _REPORT_OAUTH_STATES[gd_state] = ("gdrive", redirect_uri, now_t + 900)
            auth_url = "https://accounts.google.com/o/oauth2/v2/auth?" + urlencode({
                "state": gd_state,
                "client_id": client_id,
                "redirect_uri": redirect_uri,
                "response_type": "code",
                "scope": "https://www.googleapis.com/auth/drive.file",
                "access_type": "offline",
                "prompt": "consent",
            })
            self._send_json(HTTPStatus.OK, {"ok": True, "url": auth_url, "redirectUri": redirect_uri})
            return

        if path == "/api/cloud-backup/oauth-callback":
            err = str((qs.get("error") or [""])[0]).strip()
            code = str((qs.get("code") or [""])[0]).strip()
            if err:
                html = f"<!doctype html><html><body style='font-family:sans-serif;background:#0f172a;color:#f8fafc;padding:24px'><h3>Google Drive Sign-In Cancelled</h3><p>{_html_escape(err[:300])}</p><button onclick='window.close()'>Close</button></body></html>"
                self._send_bytes(HTTPStatus.OK, "text/html; charset=utf-8", html.encode("utf-8"))
                return
            if not code:
                self._send_bytes(HTTPStatus.BAD_REQUEST, "text/html; charset=utf-8", b"Missing authorization code")
                return
            gd_state = str((qs.get("state") or [""])[0]).strip()
            with _REPORT_OAUTH_LOCK:
                gd_rec = _REPORT_OAUTH_STATES.pop(gd_state, None) if gd_state.startswith("gdrive_") else None
            if not gd_rec or gd_rec[2] < time.time():
                self._send_bytes(HTTPStatus.BAD_REQUEST, "text/html; charset=utf-8", b"This sign-in was not started from Z9 Control Center Settings (or it expired). Start it again there.")
                return
            try:
                cfg = _get_gdrive_cfg()
                client_id = str(cfg.get("clientId") or "").strip()
                client_secret = str(cfg.get("clientSecret") or "").strip()
                if not client_id or not client_secret:
                    raise ValueError("Save OAuth2 Client ID and Client Secret in Settings first.")
                proto = str(self.headers.get("X-Forwarded-Proto") or "http").split(",")[0].strip()
                host_hdr = str(self.headers.get("Host") or "localhost:30027").strip()
                redirect_uri = gd_rec[1] or f"{proto}://{host_hdr}/api/cloud-backup/oauth-callback"
                tokens = exchange_gdrive_oauth_code(client_id, client_secret, code, redirect_uri)
                upd: dict[str, Any] = {"enabled": True}
                if tokens.get("refreshToken"):
                    upd["refreshToken"] = tokens["refreshToken"]
                if tokens.get("accessToken"):
                    upd["accessToken"] = tokens["accessToken"]
                update_runtime_settings({"googleDrive": upd})
                html = (
                    "<!doctype html><html><body style='font-family:sans-serif;background:#0f172a;color:#f8fafc;padding:24px'>"
                    "<h3>✓ Google Drive Connected</h3><p>Tokens saved to LanMap settings. You can close this window.</p>"
                    "<script>try{if(window.opener){window.opener.postMessage({type:'lanmap-gdrive-oauth-ok'},'*');}}catch(e){}setTimeout(()=>window.close(),800);</script>"
                    "</body></html>"
                )
                self._send_bytes(HTTPStatus.OK, "text/html; charset=utf-8", html.encode("utf-8"))
            except Exception as exc:
                html = f"<!doctype html><html><body style='font-family:sans-serif;background:#0f172a;color:#f8fafc;padding:24px'><h3>Google Drive Sign-In Failed</h3><p>{_html_escape(str(exc)[:500])}</p><button onclick='window.close()'>Close</button></body></html>"
                self._send_bytes(HTTPStatus.OK, "text/html; charset=utf-8", html.encode("utf-8"))
            return

        if path == "/api/dirigera/status":
            self._send_json(HTTPStatus.OK, _get_dirigera_status())
            return

        if path == "/api/hue/status":
            self._send_json(HTTPStatus.OK, _get_hue_status())
            return

        if path == "/api/auth/status":
            self._handle_auth_status()
            return

        if path == "/api/wan-latency":
            self._handle_wan_latency()
            return

        if path.startswith("/api/images/"):
            self._handle_get_image(path)
            return

        if path == "/api/mac-lookup":
            self._handle_mac_lookup()
            return

        if path == "/api/asus-status":
            self._send_json(HTTPStatus.OK, _get_asus_status())
            return

        if path == "/api/asus-live":
            self._send_json(HTTPStatus.OK, _get_asus_live_payload())
            return

        if path == "/api/asus-stream":
            self._handle_asus_stream()
            return

        if path == "/api/history":
            self._send_json(HTTPStatus.OK, _history.get_payload())
            return

        if path == "/api/alerts/history":
            self._send_json(HTTPStatus.OK, {
                "ok": True,
                "alerts": _history.get_alerts(100),
                "serviceHistory": _history.get_service_history(),
            })
            return

        if path == "/api/domains-certs":
            saved = _read_settings_file()
            items = saved.get("trackedDomainsCerts") if isinstance(saved.get("trackedDomainsCerts"), list) else []
            self._send_json(HTTPStatus.OK, {"ok": True, "items": items})
            return

        if path == "/api/vpn-inventory":
            try:
                topo = load_topology()
                nodes = [n for n in (topo.get("nodes") or []) if isinstance(n, dict)]
                links = [l for l in (topo.get("links") or []) if isinstance(l, dict)]
                by_id = {n.get("id"): n for n in nodes if n.get("id")}
                by_ip = {}
                for n in nodes:
                    for ip in (n.get("ips") or []):
                        if ip:
                            by_ip[str(ip).strip()] = n
                inv: list[dict[str, Any]] = []
                vpn_res = fetch_vpn_peers()
                for p in (vpn_res.get("peers") or []):
                    if not isinstance(p, dict):
                        continue
                    tip = str(p.get("ip") or p.get("tunnelIp") or "").strip()
                    matched = by_ip.get(tip)
                    gw = next((n for n in nodes if n.get("category") == "router"), None)
                    inv.append({
                        "type": str(p.get("type") or "WireGuard"),
                        "name": str(p.get("name") or p.get("id") or tip or "Peer"),
                        "tunnelIp": tip,
                        "endpoint": str(p.get("endpoint") or ""),
                        "mac": str((matched or {}).get("mac") or ""),
                        "connectedTo": str((gw or {}).get("label") or "Gateway"),
                        "site": str((matched or {}).get("site") or ""),
                        "online": bool(p.get("online", True)),
                        "source": "vpn-peers",
                    })
                for l in links:
                    if l.get("type") == "s2s-vpn":
                        a = by_id.get(l.get("from")) or {}
                        b = by_id.get(l.get("to")) or {}
                        inv.append({
                            "type": "Site-to-Site VPN",
                            "name": f"{a.get('label', l.get('from'))} ↔ {b.get('label', l.get('to'))}",
                            "tunnelIp": str((b.get("ips") or [""])[0]),
                            "endpoint": str(l.get("label") or "Tunnel"),
                            "mac": str(b.get("mac") or ""),
                            "connectedTo": str(a.get("label") or ""),
                            "site": str(b.get("site") or a.get("site") or ""),
                            "online": bool(b.get("online", True)),
                            "source": "topology",
                        })
                self._send_json(HTTPStatus.OK, {"ok": True, "items": inv})
            except Exception as exc:
                self._send_json(HTTPStatus.INTERNAL_SERVER_ERROR, {"ok": False, "error": str(exc)})
            return

        if path == "/api/reports/settings":
            saved = _read_settings_file()
            rep = dict(saved.get("reports") or {}) if isinstance(saved.get("reports"), dict) else {}
            self._send_json(HTTPStatus.OK, {
                "ok": True,
                "reports": {
                    "enabled": bool(rep.get("enabled", False)),
                    "provider": str(rep.get("provider") or "smtp"),
                    "mode": str(rep.get("mode") or "executive"),
                    "format": str(rep.get("format") or "pdf"),
                    "scheduleHours": int(rep.get("scheduleHours") or 0),
                    "to": str(rep.get("to") or ""),
                    "from": str(rep.get("from") or ""),
                    "smtpHost": str(rep.get("smtpHost") or ""),
                    "smtpPort": int(rep.get("smtpPort") or 587),
                    "username": str(rep.get("username") or ""),
                    "clientId": str(rep.get("clientId") or ""),
                    "tenantId": str(rep.get("tenantId") or "common"),
                    "hasPassword": bool(rep.get("password")),
                    "hasClientSecret": bool(rep.get("clientSecret")),
                    "hasRefreshToken": bool(rep.get("refreshToken")),
                    "lastSentAt": str(rep.get("lastSentAt") or ""),
                    "lastError": str(rep.get("lastError") or ""),
                },
            })
            return

        if path == "/api/reports/download":
            try:
                fmt = str((qs.get("format") or ["pdf"])[0]).strip().lower()
                mode_raw = str((qs.get("mode") or ["executive"])[0]).strip().lower()
                mode = re.sub(r"[^a-z0-9_-]", "", mode_raw) or "executive"
                topo = load_topology()
                hist = _history.get_payload()
                saved = _read_settings_file()
                tracked = saved.get("trackedDomainsCerts") if isinstance(saved.get("trackedDomainsCerts"), list) else []
                wan_lat = (_wan_latency.snapshot() or None)
                base_path = str(Path(TOPOLOGY_PATH).parent / "baseline.json")
                bdiff = diff_golden_baseline(base_path, topo) if os.path.exists(base_path) else None
                if fmt == "xml":
                    raw_b = build_xml_report(topo, mode, hist, bdiff, tracked, wan_lat)
                    self.send_response(HTTPStatus.OK)
                    self.send_header("Content-Type", "application/xml; charset=utf-8")
                    self.send_header("Content-Disposition", f'attachment; filename="lannoc-{mode}-report.xml"')
                    self.send_header("Content-Length", str(len(raw_b)))
                    self.end_headers()
                    self.wfile.write(raw_b)
                else:
                    raw_b = build_pdf_report(topo, mode, hist, bdiff, tracked, wan_lat)
                    self.send_response(HTTPStatus.OK)
                    self.send_header("Content-Type", "application/pdf")
                    self.send_header("Content-Disposition", f'attachment; filename="lannoc-{mode}-report.pdf"')
                    self.send_header("Content-Length", str(len(raw_b)))
                    self.end_headers()
                    self.wfile.write(raw_b)
            except Exception as exc:
                self._send_json(HTTPStatus.INTERNAL_SERVER_ERROR, {"ok": False, "error": str(exc)})
            return

        if path == "/api/reports/oauth-url":
            prov = str((qs.get("provider") or ["gmail"])[0]).strip().lower()
            saved = _read_settings_file()
            rep = saved.get("reports") if isinstance(saved.get("reports"), dict) else {}
            cid = str((qs.get("clientId") or [""])[0] or rep.get("clientId") or "").strip()
            ten = str((qs.get("tenantId") or [""])[0] or rep.get("tenantId") or "common").strip()
            proto = str(self.headers.get("X-Forwarded-Proto") or "http").split(",")[0].strip()
            host_hdr = str(self.headers.get("Host") or "localhost:30027").strip()
            origin = str((qs.get("origin") or [""])[0] or f"{proto}://{host_hdr}").rstrip("/")
            redirect_uri = f"{origin}/api/reports/oauth-callback"
            if not cid:
                self._send_json(HTTPStatus.OK, {"ok": False, "error": "Save OAuth2 Client ID first.", "redirectUri": redirect_uri})
                return
            if not self._report_admin_ok():
                self._send_json(HTTPStatus.FORBIDDEN, {"ok": False, "error": "Only an administrator can connect the report mailbox."})
                return
            try:
                # One-time state: the callback only accepts a sign-in that this server started (no login CSRF,
                # which could otherwise link someone else's mailbox and send the reports from it).
                state = f"report_{prov}_{secrets.token_urlsafe(24)}"
                with _REPORT_OAUTH_LOCK:
                    now_t = time.time()
                    for k in [k for k, v in _REPORT_OAUTH_STATES.items() if v[2] < now_t]:
                        _REPORT_OAUTH_STATES.pop(k, None)
                    _REPORT_OAUTH_STATES[state] = (prov, redirect_uri, now_t + 900)
                url = get_oauth_url(prov, cid, redirect_uri, ten, state=state)
                self._send_json(HTTPStatus.OK, {"ok": True, "url": url, "redirectUri": redirect_uri})
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/reports/oauth-callback":
            err = str((qs.get("error") or [""])[0]).strip()
            code = str((qs.get("code") or [""])[0]).strip()
            state = str((qs.get("state") or [""])[0]).strip()
            with _REPORT_OAUTH_LOCK:
                st_rec = _REPORT_OAUTH_STATES.pop(state, None)
            if not st_rec or st_rec[2] < time.time():
                self._send_bytes(HTTPStatus.BAD_REQUEST, "text/html; charset=utf-8", b"<h3>Sign-in not recognised</h3><p>Start the mailbox connection again from Z9 Control Center (Settings, Automated Reports).</p>")
                return
            prov, started_redirect = st_rec[0], st_rec[1]
            if err:
                self._send_bytes(HTTPStatus.OK, "text/html; charset=utf-8", f"<html><body><h3>Sign-In Cancelled</h3><p>{_html_escape(err[:300])}</p></body></html>".encode("utf-8"))
                return
            if not code:
                self._send_bytes(HTTPStatus.BAD_REQUEST, "text/html; charset=utf-8", b"Missing authorization code")
                return
            try:
                with _settings_lock:
                    saved = _read_settings_file()
                    rep = dict(saved.get("reports") or {}) if isinstance(saved.get("reports"), dict) else {}
                    cid = str(rep.get("clientId") or "").strip()
                    csec = str(rep.get("clientSecret") or "").strip()
                    ten = str(rep.get("tenantId") or "common").strip()
                    toks = exchange_oauth_code(prov, code, cid, csec, started_redirect, ten)
                    rep["provider"] = prov
                    if toks.get("refresh_token"):
                        rep["refreshToken"] = toks["refresh_token"]
                    if toks.get("access_token"):
                        rep["accessToken"] = toks["access_token"]
                    saved["reports"] = rep
                    _write_settings_file(saved)
                html = "<!doctype html><html><body style='font-family:sans-serif;background:#0f172a;color:#f8fafc;padding:24px'><h3>Connected!</h3><p>You can close this window and return to Z9 Control Center.</p><script>setTimeout(()=>window.close(),1200)</script></body></html>"
                self._send_bytes(HTTPStatus.OK, "text/html; charset=utf-8", html.encode("utf-8"))
            except Exception as exc:
                self._send_bytes(HTTPStatus.INTERNAL_SERVER_ERROR, "text/html; charset=utf-8", f"<h3>OAuth Error</h3><pre>{_html_escape(str(exc)[:500])}</pre>".encode("utf-8"))
            return

        if path == "/api/backups":
            try:
                self._send_json(HTTPStatus.OK, {"ok": True, "backups": _backups.list_backups()})
            except Exception as exc:
                self._send_json(HTTPStatus.INTERNAL_SERVER_ERROR, {"ok": False, "error": str(exc)})
            return

        if path == "/api/backups/offsite-config":
            from lannoc_backup_offsite import load_offsite_config
            self._send_json(HTTPStatus.OK, {"ok": True, "config": load_offsite_config(DATA_DIR, redact=True)})
            return

        if path == "/api/backups/download":
            if _is_pin_enabled() and not _auth.is_valid_token(self.headers.get("X-LanMap-Token")):
                self._send_json(HTTPStatus.UNAUTHORIZED, {"ok": False, "error": "Admin PIN required"})
                return
            name = str((qs.get("name") or [""])[0]).strip()
            if not name or not re.fullmatch(r"[A-Za-z0-9._-]+\.json", name):
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": "Invalid backup name"})
                return
            bak_dir = (DATA_DIR / "backups").resolve()
            bak_path = (bak_dir / name).resolve()
            if bak_path.parent != bak_dir or not bak_path.is_file():
                self._send_json(HTTPStatus.NOT_FOUND, {"ok": False, "error": "Backup not found"})
                return
            raw = bak_path.read_bytes()
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Disposition", f'attachment; filename="{name}"')
            self.send_header("Content-Length", str(len(raw)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(raw)
            return

        if path == "/api/export-bundle":
            if _is_pin_enabled() and not _auth.is_valid_token(self.headers.get("X-LanMap-Token")):
                self._send_json(HTTPStatus.UNAUTHORIZED, {"ok": False, "error": "Admin PIN required"})
                return
            self._handle_export_bundle()
            return

        if path == "/api/ha/status":
            self._send_json(HTTPStatus.OK, {"ok": True, "homeAssistant": _get_sanitized_settings()["homeAssistant"]})
            return

        if path == "/api/asus-sync":
            self._handle_asus_sync()
            return

        if path == "/api/new-devices":
            self._send_json(HTTPStatus.OK, {"ok": True, "newMacs": _last_new_macs})
            return

        if path == "/metrics":
            topo = load_topology()
            txt = format_prometheus_metrics(topo, _wan_latency.snapshot())
            self._send_bytes(HTTPStatus.OK, "text/plain; version=0.0.4; charset=utf-8", txt.encode("utf-8"))
            return

        if path == "/api/docs":
            self._send_json(HTTPStatus.OK, build_openapi_spec())
            return

        if path == "/api/v1/summary":
            topo = load_topology()
            nodes = [n for n in (topo.get("nodes") or []) if isinstance(n, dict)]
            online = sum(1 for n in nodes if n.get("online") is True)
            offline = sum(1 for n in nodes if n.get("online") is False)
            meta = topo.get("meta") or {}
            self._send_json(HTTPStatus.OK, {
                "ok": True,
                "version": meta.get("version"),
                "scannedAt": meta.get("scannedAt"),
                "nodesTotal": len(nodes),
                "online": online,
                "offline": offline,
                "wan": meta.get("router") or {},
            })
            return

        if path == "/api/v1/devices":
            topo = load_topology()
            devs = [
                {
                    "id": n.get("id"),
                    "label": n.get("label"),
                    "category": n.get("category"),
                    "room": n.get("room"),
                    "ips": n.get("ips") or [],
                    "mac": n.get("mac") or "",
                    "online": n.get("online"),
                    "pingMs": n.get("pingMs"),
                    "vlan": n.get("vlan") or "",
                }
                for n in (topo.get("nodes") or [])
                if isinstance(n, dict)
            ]
            self._send_json(HTTPStatus.OK, {"ok": True, "count": len(devs), "devices": devs})
            return

        if path.startswith("/api/v1/devices/"):
            dev_id = urllib.parse.unquote(path[len("/api/v1/devices/"):]).strip("/")
            topo = load_topology()
            node = next((n for n in (topo.get("nodes") or []) if isinstance(n, dict) and n.get("id") == dev_id), None)
            if not node:
                self._send_json(HTTPStatus.NOT_FOUND, {"ok": False, "error": f"Device not found: {dev_id}"})
                return
            self._send_json(HTTPStatus.OK, {"ok": True, "device": node})
            return

        if path == "/api/v24/nokia":
            saved = _read_settings_file()
            nc = saved.get("nokia") if isinstance(saved.get("nokia"), dict) else {}
            self._send_json(HTTPStatus.OK, {
                "ok": True,
                "config": {
                    "enabled": bool(nc.get("enabled")),
                    "mode": str(nc.get("mode") or "nsp"),
                    "host": str(nc.get("host") or ""),
                    "port": int(nc.get("port") or 443),
                    "https": nc.get("https") is not False,
                    "verifySsl": bool(nc.get("verifySsl")),
                    "username": str(nc.get("username") or ""),
                    "hasPassword": bool(nc.get("password")),
                    "hasToken": bool(nc.get("bearerToken")),
                    "hasCommunity": bool(nc.get("community")),
                    "snmpVersion": str(nc.get("snmpVersion") or "v2c"),
                    "timetra": nc.get("timetra", True) is not False,
                    "pollMin": int(nc.get("pollMin", 5) if nc.get("pollMin") is not None else 5),
                    "alertOnChange": nc.get("alertOnChange", True) is not False,
                },
            })
            return

        if path == "/api/v24/nokia/services":
            from nokia_sros_mib import load_state
            st = load_state(DATA_DIR)
            self._send_json(HTTPStatus.OK, {"ok": True, "hosts": st.get("hosts") or {}, "events": list(reversed((st.get("events") or [])[-100:]))})
            return

        if path == "/api/v24/containers":
            saved = _read_settings_file()
            cc = saved.get("containers") if isinstance(saved.get("containers"), dict) else {}
            docker_res = fetch_docker_containers(str(cc.get("dockerUrl") or "")) if cc.get("dockerEnabled", True) else {"ok": False, "source": "docker", "containers": [], "disabled": True}
            k8s_res = fetch_k8s_pods(
                api_url=str(cc.get("k8sUrl") or ""),
                token=str(cc.get("k8sToken") or ""),
                namespace=str(cc.get("k8sNamespace") or ""),
                verify_ssl=bool(cc.get("k8sVerifySsl")),
            ) if cc.get("k8sEnabled", True) else {"ok": False, "source": "kubernetes", "pods": [], "disabled": True}
            raw_int = _get_raw_integrations_settings()
            tn_host = str(cc.get("truenasHost") or raw_int.get("truenasHost") or "").strip()
            tn_key = str(raw_int.get("truenasApiKey") or "").strip()
            tn_res = fetch_truenas_apps(tn_host, tn_key) if (cc.get("truenasEnabled", True) and tn_host and tn_key) else {"ok": False, "source": "truenas", "apps": [], "disabled": not (tn_host and tn_key)}
            self._send_json(HTTPStatus.OK, {
                "ok": True,
                "config": {
                    "dockerEnabled": cc.get("dockerEnabled", True),
                    "dockerUrl": str(cc.get("dockerUrl") or ""),
                    "k8sEnabled": cc.get("k8sEnabled", True),
                    "k8sUrl": str(cc.get("k8sUrl") or ""),
                    "k8sNamespace": str(cc.get("k8sNamespace") or ""),
                    "hasK8sToken": bool(cc.get("k8sToken")),
                    "truenasEnabled": cc.get("truenasEnabled", True),
                    "truenasConfigured": bool(tn_host and tn_key),
                    "truenasHost": tn_host,
                },
                "docker": docker_res,
                "kubernetes": k8s_res,
                "truenas": tn_res,
            })
            return

        if path == "/api/v24/racks":
            self._send_json(HTTPStatus.OK, {"ok": True, "cabinets": load_rack_cabinets(DATA_DIR)})
            return

        if path == "/api/v24/wol-automation":
            self._send_json(HTTPStatus.OK, {"ok": True, **load_wol_config(DATA_DIR)})
            return

        if path == "/api/v24/expiry-calendar":
            topo = load_topology()
            events = build_expiry_calendar(DATA_DIR, topo)
            self._send_json(HTTPStatus.OK, {"ok": True, "events": events})
            return

        if path == "/api/v25/vpn":
            with _settings_lock:
                saved = _read_settings_file()
            self._send_json(HTTPStatus.OK, get_vpn_overlay(saved))
            return

        if path == "/api/v25/isp-sla":
            with _settings_lock:
                saved = _read_settings_file()
            self._send_json(HTTPStatus.OK, compute_isp_sla(saved, _history.get_payload()))
            return

        if path == "/api/v25/vlan-audit":
            topo = load_topology()
            self._send_json(HTTPStatus.OK, compute_vlan_and_nat_audit(topo, (topo.get("meta") or {}).get("router")))
            return

        if path == "/api/v25/top-talkers":
            topo = load_topology()
            self._send_json(HTTPStatus.OK, _netflow.get_top_talkers(topo))
            return

        if path == "/api/v25/update-check":
            qs = parse_qs(urlparse(self.path).query)
            force = str((qs.get("force") or [""])[0]).lower() in ("1", "true", "yes")
            self._send_json(HTTPStatus.OK, check_github_update(APP_VERSION, force=force))
            return

        if path == "/api/v26/health-score":
            topo = load_topology()
            with _settings_lock:
                saved = _read_settings_file()
            sla = compute_isp_sla(saved, _history.get_payload())
            vlan_aud = compute_vlan_and_nat_audit(topo, (topo.get("meta") or {}).get("router"))
            exps = build_expiry_calendar(DATA_DIR, topo)
            self._send_json(HTTPStatus.OK, compute_health_score(topo, sla, vlan_aud, exps))
            return

        if path == "/api/v26/device-history":
            qs = parse_qs(urlparse(self.path).query)
            nid = str((qs.get("nodeId") or [""])[0]).strip()
            self._send_json(HTTPStatus.OK, get_device_history(DATA_DIR, nid, _history.get_payload()))
            return

        if path == "/api/v26/bundle/export":
            qs = parse_qs(urlparse(self.path).query)
            inc_sec = str((qs.get("secrets") or [""])[0]).lower() in ("1", "true", "yes")
            if inc_sec and not self._post_session_ok():
                self._send_json(HTTPStatus.UNAUTHORIZED, {"ok": False, "locked": True, "error": "Admin authentication required to export secrets"})
                return
            topo = load_topology()
            with _settings_lock:
                saved = _read_settings_file()
            self._send_json(HTTPStatus.OK, export_config_bundle(APP_VERSION, topo, saved, DATA_DIR, include_secrets=inc_sec))
            return

        if path == "/api/v28/dns-blocker":
            qs = parse_qs(urlparse(self.path).query)
            force = str((qs.get("force") or [""])[0]).lower() in ("1", "true", "yes")
            with _settings_lock:
                saved = _read_settings_file()
            self._send_json(HTTPStatus.OK, fetch_dns_blocker_stats(saved, force=force))
            return

        if path == "/api/v28/incidents":
            topo = load_topology()
            items = sync_incidents_from_history(DATA_DIR, _history.get_payload(), topo)
            self._send_json(HTTPStatus.OK, {"ok": True, "incidents": items})
            return

        if path == "/api/v29/truenas-pools":
            with _settings_lock:
                saved = _read_settings_file()
            try:
                from lannoc_ops import _truenas_ws_call as _tn_ws
            except Exception:
                _tn_ws = None
            self._send_json(HTTPStatus.OK, fetch_truenas_pools(saved, ws_call_fn=_tn_ws))
            return

        if path == "/api/v29/ha-power-sensors":
            with _settings_lock:
                saved = _read_settings_file()
            self._send_json(HTTPStatus.OK, fetch_ha_power_sensors(saved))
            return

        if path == "/api/v29/annotations":
            self._send_json(HTTPStatus.OK, {"ok": True, "annotations": load_annotations(DATA_DIR)})
            return

        if path == "/api/v29/port-baseline":
            topo = load_topology()
            self._send_json(HTTPStatus.OK, compute_port_diff(DATA_DIR, topo))
            return

        if path == "/api/v29/profiles":
            self._send_json(HTTPStatus.OK, {"ok": True, "profiles": load_profiles(DATA_DIR)})
            return

        if path == "/api/v29/ansible/inventory":
            qs = parse_qs(urlparse(self.path).query)
            fmt = str((qs.get("format") or ["json"])[0]).strip().lower()
            topo = load_topology()
            if fmt == "ini":
                raw = build_ansible_ini(topo).encode("utf-8")
                self.send_response(HTTPStatus.OK)
                self.send_header("Content-Type", "text/plain; charset=utf-8")
                self.send_header("Content-Disposition", 'attachment; filename="lannoc-inventory.ini"')
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)
                return
            self._send_json(HTTPStatus.OK, build_ansible_inventory(topo))
            return

        if path == "/api/v30/ansible/playbooks":
            self._send_json(HTTPStatus.OK, list_playbooks(DATA_DIR))
            return

        if path == "/api/v30/ansible/jobs":
            qs = parse_qs(urlparse(self.path).query)
            jid = str((qs.get("id") or [""])[0]).strip()
            if jid:
                j = get_ansible_job(jid)
                if not j:
                    self._send_json(HTTPStatus.NOT_FOUND, {"ok": False, "error": "Job not found"})
                    return
                self._send_json(HTTPStatus.OK, {"ok": True, "job": j})
                return
            self._send_json(HTTPStatus.OK, {"ok": True, "jobs": list_ansible_jobs()})
            return

        if path == "/api/v30/ansible/bridge":
            with _settings_lock:
                saved = _read_settings_file()
            self._send_json(HTTPStatus.OK, fetch_bridge_status(saved))
            return

        if path == "/api/v30/rmm":
            with _settings_lock:
                saved = _read_settings_file()
            self._send_json(HTTPStatus.OK, {
                "ok": True,
                "syncro": fetch_syncro_msp(saved),
                "datto": fetch_datto_rmm(saved),
            })
            return

        if path == "/api/v31/azure/config":
            with _settings_lock:
                saved = _read_settings_file()
            self._send_json(HTTPStatus.OK, {"ok": True, "config": get_azure_public_config(saved)})
            return

        if path == "/api/v32/fiber/config":
            with _settings_lock:
                saved = _read_settings_file()
            self._send_json(HTTPStatus.OK, {"ok": True, "config": get_fiber_public_config(saved)})
            return

        if path == "/api/v32/fiber":
            with _settings_lock:
                saved = _read_settings_file()
            self._send_json(HTTPStatus.OK, fetch_fiber_overview(saved))
            return

        if path == "/api/v33/cloud/config":
            with _settings_lock:
                saved = _read_settings_file()
            self._send_json(HTTPStatus.OK, {"ok": True, "config": get_cloud_public_config(saved)})
            return

        if path == "/api/v33/cloud":
            with _settings_lock:
                saved = _read_settings_file()
            local_cidrs = []
            try:
                topo = load_topology()
                s_meta = (topo.get("meta") or {}).get("subnet")
                if s_meta:
                    local_cidrs.append(str(s_meta))
                for net in (topo.get("networks") or []):
                    if isinstance(net, dict) and net.get("cidr"):
                        local_cidrs.append(str(net["cidr"]))
            except Exception:
                pass
            self._send_json(HTTPStatus.OK, {
                "ok": True,
                "aws": fetch_aws_overview(saved.get("aws") or {}, local_cidrs=local_cidrs),
                "cloudflare": fetch_cloudflare_overview(saved.get("cloudflare") or {}),
            })
            return

        if path == "/api/v33/public-ip":
            self._send_json(HTTPStatus.OK, check_public_ip(DATA_DIR))
            return

        if path == "/api/v34/business/config":
            with _settings_lock:
                saved = _read_settings_file()
            self._send_json(HTTPStatus.OK, {"ok": True, "config": get_business_public_config(saved)})
            return

        if path == "/api/v34/business/me":
            with _settings_lock:
                saved = _read_settings_file()
            tok = self.headers.get("X-LanMap-Token")
            usr = bm_get_session_user(saved, tok)
            prefs: dict[str, Any] = {}
            if usr:
                try:
                    prefs = bm_get_user_prefs(saved, usr["id"])  # language, date style, clock, time zone
                except Exception:
                    prefs = {}
            self._send_json(HTTPStatus.OK, {
                "ok": True,
                "enabled": bool((saved.get("businessMode") or {}).get("enabled", False)),
                "user": usr,
                "prefs": prefs,
            })
            return

        if path == "/api/v34/business/users":
            try:
                with _settings_lock:
                    saved = _read_settings_file()
                self._send_json(HTTPStatus.OK, bm_list_users_and_groups(saved))
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v34/business/sessions":
            try:
                with _settings_lock:
                    saved = _read_settings_file()
                self._send_json(HTTPStatus.OK, bm_list_sessions_and_audit(saved))
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v34/business/prefs":
            try:
                with _settings_lock:
                    saved = _read_settings_file()
                usr = bm_get_session_user(saved, self.headers.get("X-LanMap-Token"))
                if not usr:
                    self._send_json(HTTPStatus.OK, {"ok": True, "prefs": {}})
                    return
                self._send_json(HTTPStatus.OK, {"ok": True, "prefs": bm_get_user_prefs(saved, usr["id"])})
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v35/oidc/config":
            with _settings_lock:
                saved = _read_settings_file()
            self._send_json(HTTPStatus.OK, {"ok": True, "config": get_oidc_public_config(saved)})
            return

        if path == "/api/v35/oidc/login":
            try:
                with _settings_lock:
                    saved = _read_settings_file()
                host_hdr = self.headers.get("Host") or f"127.0.0.1:{PORT}"
                proto = "https" if (self.headers.get("X-Forwarded-Proto") == "https") else "http"
                redir = f"{proto}://{host_hdr}/api/v35/oidc/callback"
                url = build_oidc_authorize_url(saved, redir)
                self.send_response(HTTPStatus.FOUND)
                self.send_header("Location", url)
                self.end_headers()
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v35/oidc/callback":
            try:
                code = str((qs.get("code") or [""])[0])
                state = str((qs.get("state") or [""])[0])
                with _settings_lock:
                    saved = _read_settings_file()
                info = complete_oidc_callback(saved, code, state)
                if info.get("stepUpUser"):
                    self._send_step_up_result(info)
                    return
                tok = bm_oidc_login_user(
                    saved,
                    info["username"],
                    info["displayName"],
                    info["groupName"],
                    ip_addr=self.client_address[0] if self.client_address else "",
                    user_agent=str(self.headers.get("User-Agent") or ""),
                )
                self.send_response(HTTPStatus.FOUND)
                self.send_header("Location", f"/?bm_token={urllib.parse.quote(tok)}")
                self.end_headers()
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": f"OIDC callback failed: {exc}"})
            return

        if path == "/api/v35/vpn-mesh/config":
            with _settings_lock:
                saved = _read_settings_file()
            self._send_json(HTTPStatus.OK, {"ok": True, "config": get_vpn_mesh_public_config(saved)})
            return

        if path == "/api/v35/vpn-mesh":
            try:
                with _settings_lock:
                    saved = _read_settings_file()
                self._send_json(HTTPStatus.OK, fetch_vpn_mesh_peers(saved))
            except Exception as exc:
                self._send_json(HTTPStatus.OK, {"ok": False, "enabled": True, "configured": True, "error": str(exc)})
            return

        if path == "/api/v35/digest-preview":
            try:
                with _settings_lock:
                    saved = _read_settings_file()
                self._send_json(HTTPStatus.OK, build_v35_digest_summary(saved, load_topology()))
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v36/git-backup/config":
            with _settings_lock:
                saved = _read_settings_file()
            self._send_json(HTTPStatus.OK, {"ok": True, "config": get_git_backup_config(saved)})
            return

        if path == "/api/v37/gcp/config":
            with _settings_lock:
                saved = _read_settings_file()
            self._send_json(HTTPStatus.OK, {"ok": True, "config": get_gcp_public_config(saved)})
            return

        if path == "/api/v37/gcp/overview":
            try:
                with _settings_lock:
                    saved = _read_settings_file()
                self._send_json(HTTPStatus.OK, fetch_gcp_overview(saved, load_topology()))
            except Exception as exc:
                self._send_json(HTTPStatus.OK, {"ok": False, "enabled": True, "configured": True, "error": str(exc)})
            return

        if path == "/api/v37/totp/status":
            with _settings_lock:
                saved = _read_settings_file()
            usr = bm_get_session_user(saved, self.headers.get("X-LanMap-Token"))
            uname = str((usr or {}).get("username") or (qs.get("username") or ["admin"])[0]).strip()
            self._send_json(HTTPStatus.OK, {"ok": True, **get_user_totp_status(saved, uname)})
            return

        if path == "/api/v37/security/require-login":
            with _settings_lock:
                saved = _read_settings_file()
            sec = saved.get("security") if isinstance(saved.get("security"), dict) else {}
            bm_en = bool((saved.get("businessMode") or {}).get("enabled"))
            oidc = saved.get("oidc") if isinstance(saved.get("oidc"), dict) else {}
            oidc_en = bool(oidc.get("enabled") and oidc.get("issuerUrl") and oidc.get("clientId"))
            pin_en = bool(sec.get("pinHash"))
            tok = self.headers.get("X-LanMap-Token")
            authed = _auth.is_valid_token(tok) or (bm_get_session_user(saved, tok) is not None)
            # A valid read-only guest link skips the sign-in screen (the server still limits what it may read).
            guest_tok = str(self.headers.get("X-Guest-Token") or (qs.get("guest") or [""])[0]).strip()
            is_guest = bool(guest_tok and is_valid_guest_token(DATA_DIR, guest_tok))
            self._send_json(HTTPStatus.OK, {
                "ok": True,
                "requireLogin": _is_require_login(),
                "authenticated": authed,
                "guest": is_guest,
                "canEnable": bool(bm_en or oidc_en or pin_en),
                "businessEnabled": bm_en,
                "oidcEnabled": oidc_en,
                "oidcPreset": str(oidc.get("providerPreset") or "custom"),
                "pinEnabled": pin_en,
            })
            return

        if path == "/api/v38/agent/download":
            proto = str(self.headers.get("X-Forwarded-Proto") or "http").split(",")[0].strip()
            host_hdr = str(self.headers.get("Host") or "localhost:8765").strip()
            site_q = str((qs.get("site") or ["Branch-Office"])[0]).strip()
            script_bytes = generate_agent_script(f"{proto}://{host_hdr}", site_q).encode("utf-8")
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", "text/x-python; charset=utf-8")
            self.send_header("Content-Disposition", 'attachment; filename="lannoc-agent.py"')
            self.send_header("Content-Length", str(len(script_bytes)))
            self.end_headers()
            self.wfile.write(script_bytes)
            return

        if path == "/api/v38/agents":
            self._send_json(HTTPStatus.OK, {"ok": True, "agents": list_remote_agents()})
            return

        if path == "/api/v38/alerts/routing":
            with _settings_lock:
                saved = _read_settings_file()
            self._send_json(HTTPStatus.OK, {"ok": True, "config": get_alert_routing_config(saved)})
            return

        if path == "/api/v38/ipam/summary":
            self._send_json(HTTPStatus.OK, build_ipam_pro_summary(load_topology()))
            return

        if path == "/api/v38/ipam/netbox.csv":
            csv_bytes = export_netbox_csv(load_topology()).encode("utf-8")
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", "text/csv; charset=utf-8")
            self.send_header("Content-Disposition", 'attachment; filename="lannoc-netbox-ipam.csv"')
            self.send_header("Content-Length", str(len(csv_bytes)))
            self.end_headers()
            self.wfile.write(csv_bytes)
            return

        if path == "/api/v38/ping-matrix":
            with _settings_lock:
                saved = _read_settings_file()
            self._send_json(HTTPStatus.OK, _v38f.run_ping_matrix(saved, load_topology()))
            return

        if path == "/api/v38/changes":
            days_q = int((qs.get("days") or ["30"])[0] or 30)
            q_txt = str((qs.get("q") or [""])[0] or "")
            self._send_json(HTTPStatus.OK, build_network_change_feed(DATA_DIR, days=days_q, query=q_txt))
            return

        if path == "/api/v38/fw/config":
            with _settings_lock:
                saved = _read_settings_file()
            self._send_json(HTTPStatus.OK, {"ok": True, "config": get_fw_public_config(saved)})
            return

        if path == "/api/v38/fw/status":
            try:
                with _settings_lock:
                    saved = _read_settings_file()
                self._send_json(HTTPStatus.OK, fetch_fw_status(saved))
            except Exception as exc:
                self._send_json(HTTPStatus.OK, {"ok": False, "enabled": True, "configured": True, "error": str(exc)})
            return

        if path == "/api/v39/lldp/discover":
            try:
                with _settings_lock:
                    saved = _read_settings_file()
                self._send_json(HTTPStatus.OK, discover_lldp_cdp_links(saved, load_topology()))
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v39/status-page/config":
            with _settings_lock:
                saved = _read_settings_file()
            self._send_json(HTTPStatus.OK, {"ok": True, "config": get_status_page_config(saved)})
            return

        if path == "/api/v39/uptime-kuma":
            try:
                with _settings_lock:
                    saved = _read_settings_file()
                self._send_json(HTTPStatus.OK, fetch_uptime_kuma(saved))
            except Exception as exc:
                self._send_json(HTTPStatus.OK, {"ok": False, "enabled": True, "error": str(exc)})
            return

        if path == "/api/v39/config-diff":
            did = str((qs.get("device") or [""])[0]).strip()
            ia = int((qs.get("a") or ["1"])[0] or 1)
            ib = int((qs.get("b") or ["0"])[0] or 0)
            self._send_json(HTTPStatus.OK, list_and_diff_configs(DATA_DIR, device_id=did, idx_a=ia, idx_b=ib))
            return

        if path == "/api/v39/routing-tunnels":
            with _settings_lock:
                saved = _read_settings_file()
            self._send_json(HTTPStatus.OK, build_routing_tunnels_overview(saved, load_topology()))
            return

        if path == "/api/v39/port-matrix":
            res = build_port_matrix(load_topology())
            if str((qs.get("qr") or [""])[0]) == "1":
                # QR codes for printed cable labels (scan opens the far-end device)
                from lannoc_ops_features import qr_svg as _qr_svg
                base = str((qs.get("base") or [""])[0])[:120]
                for r in (res.get("rows") or [])[:120]:
                    r["qr"] = _qr_svg(f"{base}/?node={r.get('dstId')}", 72)
            self._send_json(HTTPStatus.OK, res)
            return

        if path == "/api/v39/update/check":
            try:
                force = str((qs.get("force") or ["0"])[0]).lower() in ("1", "true", "yes")
                with _settings_lock:
                    saved = _read_settings_file()
                self._send_json(HTTPStatus.OK, check_latest_release(APP_VERSION, APP_DIR, saved, force=force))
            except Exception as exc:
                self._send_json(HTTPStatus.OK, {"ok": False, "currentVersion": APP_VERSION, "updateAvailable": False, "error": str(exc)})
            return

        if path == "/api/v39/update/config":
            with _settings_lock:
                saved = _read_settings_file()
            self._send_json(HTTPStatus.OK, {"ok": True, "config": get_update_config(saved)})
            return

        if path == "/api/v40/advisor":
            with _settings_lock:
                saved = _read_settings_file()
            self._send_json(HTTPStatus.OK, build_health_advisor(saved, load_topology()))
            return

        if path == "/api/v40/exec-report":
            with _settings_lock:
                saved = _read_settings_file()
            html_bytes = render_executive_report_html(saved, load_topology()).encode("utf-8")
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(html_bytes)))
            self.end_headers()
            self.wfile.write(html_bytes)
            return

        if path == "/api/v40/maintenance":
            with _settings_lock:
                saved = _read_settings_file()
            self._send_json(HTTPStatus.OK, {"ok": True, "windows": _v40f.list_maintenance_windows(saved)})
            return

        if path == "/api/v40/power-sim":
            wh = float((qs.get("wh") or ["450"])[0] or 450)
            with _settings_lock:
                saved = _read_settings_file()
            self._send_json(HTTPStatus.OK, simulate_power_outage(saved, load_topology(), battery_wh=wh))
            return

        if path == "/api/v40/assets":
            self._send_json(HTTPStatus.OK, list_assets(load_topology()))
            return

        if path == "/api/v40/assets.csv":
            csv_bytes = export_assets_csv(load_topology()).encode("utf-8")
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", "text/csv; charset=utf-8")
            self.send_header("Content-Disposition", 'attachment; filename="lannoc-assets.csv"')
            self.send_header("Content-Length", str(len(csv_bytes)))
            self.end_headers()
            self.wfile.write(csv_bytes)
            return

        if path == "/api/v40/self-heal":
            with _settings_lock:
                saved = _read_settings_file()
            self._send_json(HTTPStatus.OK, {"ok": True, "rules": list_self_heal_rules(saved)})
            return

        if path == "/api/v41/ssh-keys":
            self._send_json(HTTPStatus.OK, {"ok": True, "keys": list_ssh_keys(DATA_DIR)})
            return

        if path == "/api/v41/scripts":
            with _settings_lock:
                saved = _read_settings_file()
            self._send_json(HTTPStatus.OK, {"ok": True, "scripts": list_saved_scripts(saved)})
            return

        if path == "/api/v41/flows":
            with _settings_lock:
                saved = _read_settings_file()
            self._send_json(HTTPStatus.OK, {"ok": True, "flows": list_flows(saved)})
            return

        if path == "/api/v41/boot-seq":
            with _settings_lock:
                saved = _read_settings_file()
            self._send_json(HTTPStatus.OK, {"ok": True, "sequences": list_boot_sequences(saved)})
            return

        if path == "/api/v41/backup-audit":
            with _settings_lock:
                saved = _read_settings_file()
            self._send_json(HTTPStatus.OK, build_backup_audit(saved, DATA_DIR))
            return

        if path in ("/api/v41/power-cost", "/api/v41/power/cost"):
            with _settings_lock:
                saved = _read_settings_file()
            topo = load_topology()
            raw_rate = (qs.get("rate") or [""])[0]
            rate = float(raw_rate) if raw_rate else None
            self._send_json(HTTPStatus.OK, build_power_cost_summary(saved, topo, eur_per_kwh=rate, cabinets=load_rack_cabinets(DATA_DIR)))
            return

        if path == "/api/v42/ssl":
            with _settings_lock:
                saved = _read_settings_file()
            self._send_json(HTTPStatus.OK, scan_ssl_watchtower(saved))
            return

        if path == "/api/v42/arp-guard":
            with _settings_lock:
                saved = _read_settings_file()
            self._send_json(HTTPStatus.OK, check_arp_dhcp_guard(saved, load_topology()))
            return

        if path == "/api/v42/speedtest":
            with _settings_lock:
                saved = _read_settings_file()
            self._send_json(HTTPStatus.OK, {"ok": True, "history": list_speed_history(saved)})
            return

        if path == "/api/v42/docker-map":
            self._send_json(HTTPStatus.OK, build_docker_port_map(load_topology()))
            return

        if path == "/api/v42/timetravel":
            sha = (qs.get("sha") or [""])[0].strip()
            if sha:
                try:
                    self._send_json(HTTPStatus.OK, diff_timetravel_snapshot(DATA_DIR, load_topology(), sha))
                except Exception as exc:
                    self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            else:
                self._send_json(HTTPStatus.OK, list_timetravel_snapshots(DATA_DIR))
            return

        if path == "/api/v42/inbox":
            with _settings_lock:
                saved = _read_settings_file()
            self._send_json(HTTPStatus.OK, list_discovery_inbox(saved, load_topology()))
            return

        if path == "/api/v42/runbooks":
            with _settings_lock:
                saved = _read_settings_file()
            self._send_json(HTTPStatus.OK, list_runbooks_and_incidents(saved))
            return

        if path == "/mobile" or path == "/mobile/":
            mp = APP_DIR / "mobile.html"
            if mp.is_file():
                data = mp.read_bytes()
                self.send_response(HTTPStatus.OK)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(data)))
                self.send_header("Cache-Control", "no-cache")
                self.end_headers()
                self.wfile.write(data)
            else:
                self._send_json(HTTPStatus.NOT_FOUND, {"ok": False, "error": "mobile.html not found"})
            return

        if path == "/api/v43/flow-webhooks":
            with _settings_lock:
                saved = _read_settings_file()
                res = list_flow_webhooks(saved)
                _write_settings_file(saved)
            self._send_json(HTTPStatus.OK, {"ok": True, **res})
            return

        if path == "/api/v43/secrets/config":
            with _settings_lock:
                saved = _read_settings_file()
            self._send_json(HTTPStatus.OK, {"ok": True, **get_secrets_config(saved)})
            return

        if path == "/api/v43/risers":
            with _settings_lock:
                saved = _read_settings_file()
            self._send_json(HTTPStatus.OK, {"ok": True, **list_risers(saved, load_topology())})
            return

        if path == "/api/v43/quick-actions":
            with _settings_lock:
                saved = _read_settings_file()
            self._send_json(HTTPStatus.OK, {"ok": True, **get_quick_actions_snapshot(saved, load_topology())})
            return

        if path == "/api/v43/push/config":
            with _settings_lock:
                saved = _read_settings_file()
            self._send_json(HTTPStatus.OK, {"ok": True, **get_push_config(saved)})
            return

        if path == "/api/v44/compliance-pack":
            # Holds the full topology, asset register and backup / TLS state: administrators only (as backups).
            if not self._report_admin_ok():
                self._send_json(HTTPStatus.FORBIDDEN, {"ok": False, "error": "Only an administrator can download the compliance pack."})
                return
            with _settings_lock:
                saved = _read_settings_file()
            raw_zip, fname = build_compliance_audit_pack_zip(saved, load_topology(), DATA_DIR)
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", "application/zip")
            self.send_header("Content-Disposition", f'attachment; filename="{fname}"')
            self.send_header("Content-Length", str(len(raw_zip)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(raw_zip)
            return

        if path == "/api/v44/net-intel":
            self._send_json(HTTPStatus.OK, check_public_net_intel())
            return

        if path == "/api/v44/config-drift":
            with _settings_lock:
                saved = _read_settings_file()
            self._send_json(HTTPStatus.OK, get_config_drift_status(saved, load_topology(), DATA_DIR))
            return

        if path == "/api/v45/proxy-routes":
            self._send_json(HTTPStatus.OK, list_proxy_routes(DATA_DIR, TOPOLOGY_PATH))
            return

        if path == "/api/v45/shutdown-seqs":
            self._send_json(HTTPStatus.OK, list_shutdown_seqs(DATA_DIR))
            return

        if path == "/api/v45/watchdogs":
            self._send_json(HTTPStatus.OK, list_watchdogs(DATA_DIR))
            return

        if path == "/api/v45/cable-book":
            self._send_json(HTTPStatus.OK, list_cable_book(DATA_DIR, TOPOLOGY_PATH))
            return

        if path == "/api/v45/cable-book/labels":
            clang = str((qs.get("lang") or [""])[0]).strip()[:8]
            raw_html = build_cable_book_labels_html(DATA_DIR, lang=clang).encode("utf-8")
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(raw_html)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(raw_html)
            return

        if path == "/api/v45/ai/config":
            self._send_json(HTTPStatus.OK, get_ai_config(DATA_DIR, redact=True))
            return

        if path == "/api/v45/fw-matrix":
            self._send_json(HTTPStatus.OK, get_fw_matrix(DATA_DIR, TOPOLOGY_PATH))
            return

        if path == "/api/v46/canary":
            self._send_json(HTTPStatus.OK, get_canary_status(DATA_DIR))
            return

        if path == "/api/v46/cve-radar":
            self._send_json(HTTPStatus.OK, scan_cve_radar(TOPOLOGY_PATH))
            return

        if path == "/api/v46/federation/sites":
            self._send_json(HTTPStatus.OK, list_fed_sites(DATA_DIR))
            return

        if path == "/api/v46/cameras":
            self._send_json(HTTPStatus.OK, list_cameras(DATA_DIR, TOPOLOGY_PATH))
            return

        if path == "/api/v46/cameras/snapshot":
            cid = str((qs.get("id") or [""])[0]).strip()
            raw_img, ctype = fetch_camera_snapshot(DATA_DIR, cid)
            if not raw_img:
                self._send_json(HTTPStatus.NOT_FOUND, {"ok": False, "error": "Snapshot unavailable"})
                return
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(raw_img)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(raw_img)
            return

        if path == "/api/v46/smart":
            self._send_json(HTTPStatus.OK, list_smart_disks(DATA_DIR))
            return

        if path == "/api/v46/blame-meter":
            self._send_json(HTTPStatus.OK, get_blame_meter(TOPOLOGY_PATH, _netflow))
            return

        if path == "/api/v46/ipv6":
            self._send_json(HTTPStatus.OK, get_ipv6_visualizer(DATA_DIR, TOPOLOGY_PATH))
            return

        if path == "/api/v46/changes":
            self._send_json(HTTPStatus.OK, list_change_requests(DATA_DIR))
            return

        if path == "/api/v46/ping-matrix":
            self._send_json(HTTPStatus.OK, list_ping_matrix(DATA_DIR))
            return

        if path == "/api/v46/poe-planner":
            self._send_json(HTTPStatus.OK, get_poe_planner(DATA_DIR))
            return

        if path == "/api/v47/guest-wifi":
            self._send_json(HTTPStatus.OK, get_guest_wifi_config(DATA_DIR))
            return

        if path == "/api/v47/guest-wifi/poster":
            plang = str((qs.get("lang") or [""])[0]).strip()[:8]
            raw_html = build_guest_wifi_poster_html(DATA_DIR, lang=plang).encode("utf-8")
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(raw_html)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(raw_html)
            return

        if path == "/api/v47/guest-wifi/poster.pdf":
            with _settings_lock:
                saved = _read_settings_file()
            plang = str((qs.get("lang") or [""])[0]).strip()[:8]
            pdf_bytes = build_guest_wifi_poster_pdf(DATA_DIR, saved=saved, lang=plang)
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", "application/pdf")
            self.send_header("Content-Disposition", 'inline; filename="guest-wifi-poster.pdf"')
            self.send_header("Content-Length", str(len(pdf_bytes)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(pdf_bytes)
            return

        if path == "/api/v41/flows/templates":
            self._send_json(HTTPStatus.OK, {"ok": True, "templates": list_flow_templates()})
            return

        if path == "/api/v41/flows/history":
            self._send_json(HTTPStatus.OK, {"ok": True, "history": list_flow_history(DATA_DIR)})
            return

        if path == "/api/v48/branding":
            with _settings_lock:
                saved = _read_settings_file()
            self._send_json(HTTPStatus.OK, get_branding_config(saved, DATA_DIR))
            return

        if path == "/api/v48/branding/logo":
            slot = str((qs.get("slot") or ["topbar"])[0]).strip().lower()
            with _settings_lock:
                saved = _read_settings_file()
            res = read_branding_logo(saved, DATA_DIR, slot=slot)
            if not res:
                self.send_error(HTTPStatus.NOT_FOUND, "Logo not found")
                return
            raw_bytes, mime = res
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", mime)
            self.send_header("Content-Length", str(len(raw_bytes)))
            self.send_header("Cache-Control", "no-cache")
            self.end_headers()
            self.wfile.write(raw_bytes)
            return

        if path == "/api/v48/ticketing/config":
            with _settings_lock:
                saved = _read_settings_file()
            self._send_json(HTTPStatus.OK, get_ticketing_config(saved))
            return

        if path == "/api/v48/ticketing/tickets":
            self._send_json(HTTPStatus.OK, {"ok": True, "tickets": _v48f.list_psa_tickets(DATA_DIR)})
            return

        if path == "/api/v48/itglue/config":
            with _settings_lock:
                saved = _read_settings_file()
            self._send_json(HTTPStatus.OK, get_itglue_config(saved, DATA_DIR))
            return

        if path == "/api/v48/itglue/links":
            self._send_json(HTTPStatus.OK, {"ok": True, "links": get_itglue_links(DATA_DIR)})
            return

        if path == "/api/v49/wifi-radar":
            with _settings_lock:
                saved = _read_settings_file()
            self._send_json(HTTPStatus.OK, scan_wifi_radar(saved, topology=load_topology()))
            return

        if path == "/api/v49/presence":
            with _settings_lock:
                saved = _read_settings_file()
            self._send_json(HTTPStatus.OK, get_presence_dashboard(saved, load_topology(), DATA_DIR))
            return

        if path == "/api/v49/spot-price":
            with _settings_lock:
                saved = _read_settings_file()
            self._send_json(HTTPStatus.OK, get_spot_price_summary(saved, load_topology(), DATA_DIR))
            return

        if path == "/api/v49/spot-price/config":
            with _settings_lock:
                saved = _read_settings_file()
            self._send_json(HTTPStatus.OK, get_spot_price_config(saved))
            return

        if path == "/api/v49/crypto-audit":
            with _settings_lock:
                saved = _read_settings_file()
            self._send_json(HTTPStatus.OK, run_crypto_audit(saved, load_topology()))
            return

        if path == "/api/v49/cmdb/config":
            with _settings_lock:
                saved = _read_settings_file()
            self._send_json(HTTPStatus.OK, get_cmdb_config(saved))
            return

        if path == "/api/v49/postmortem/list":
            self._send_json(HTTPStatus.OK, {"ok": True, "postmortems": list_postmortems(DATA_DIR)})
            return

        if path == "/api/v49/audio/config":
            with _settings_lock:
                saved = _read_settings_file()
            self._send_json(HTTPStatus.OK, get_audio_config(saved))
            return

        if path == "/api/v50/scheduler/status":
            with _settings_lock:
                saved = _read_settings_file()
            self._send_json(HTTPStatus.OK, get_scheduler_config(saved))
            return

        if path == "/api/v50/approvals":
            self._send_json(HTTPStatus.OK, {"ok": True, "approvals": list_approvals(DATA_DIR)})
            return

        if path == "/api/v50/jsm-assets/config":
            with _settings_lock:
                saved = _read_settings_file()
            self._send_json(HTTPStatus.OK, get_jsm_assets_config(saved))
            return

        if path == "/api/v50/workspaces":
            with _settings_lock:
                saved = _read_settings_file()
            self._send_json(HTTPStatus.OK, list_workspaces(saved, DATA_DIR))
            return

        if path == "/api/v50/quarantine":
            self._send_json(HTTPStatus.OK, {"ok": True, "quarantined": list_quarantined(DATA_DIR)})
            return

        if path == "/api/v52/netflow/matrix":
            self._send_json(HTTPStatus.OK, get_netflow_matrix(topology=load_topology()))
            return

        if path == "/api/v52/switch/port-actions":
            self._send_json(HTTPStatus.OK, list_switch_port_actions(DATA_DIR))
            return

        if path == "/api/v52/rack-env":
            self._send_json(HTTPStatus.OK, get_rack_env_sensors(DATA_DIR))
            return

        if path == "/api/v52/isp-sla":
            self._send_json(HTTPStatus.OK, get_isp_sla_config(DATA_DIR))
            return

        if path == "/api/v52/isp-sla/report.html":
            with _settings_lock:
                saved = _read_settings_file()
            raw_html = build_isp_evidence_pack_html(DATA_DIR, saved=saved).encode("utf-8")
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(raw_html)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(raw_html)
            return

        if path == "/api/v52/isp-sla/report.csv":
            raw_csv = build_isp_evidence_pack_csv(DATA_DIR)
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", "text/csv; charset=utf-8")
            self.send_header("Content-Disposition", 'attachment; filename="isp-sla-evidence.csv"')
            self.send_header("Content-Length", str(len(raw_csv)))
            self.end_headers()
            self.wfile.write(raw_csv)
            return

        if path == "/api/v52/rack-redundancy":
            sim = str((qs.get("simulate") or ["none"])[0]).strip().lower()
            self._send_json(HTTPStatus.OK, analyze_rack_redundancy(DATA_DIR, simulate_failure=sim))
            return

        if path == "/api/v52/cloud-backup/config":
            self._send_json(HTTPStatus.OK, get_cloud_backup_config(DATA_DIR))
            return

        if path == "/api/v52/cloud-backup/download.zip":
            fname, payload = build_backup_bundle_zip(DATA_DIR)
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", "application/zip")
            self.send_header("Content-Disposition", f'attachment; filename="{fname}"')
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)
            return

        if path == "/api/v53/plugins":
            self._send_json(HTTPStatus.OK, list_plugins(DATA_DIR, topology=load_topology()))
            return

        if path == "/api/v53/warroom":
            self._send_json(HTTPStatus.OK, get_warroom_state(DATA_DIR))
            return

        if path == "/api/v53/remote-edge":
            with _settings_lock:
                saved = _read_settings_file()
            self._send_json(HTTPStatus.OK, get_remote_edge_peers(DATA_DIR, saved=saved, topology=load_topology()))
            return

        if path == "/api/v50/syslog-rules":
            with _settings_lock:
                saved = _read_settings_file()
            self._send_json(HTTPStatus.OK, {"ok": True, "rules": get_syslog_rules(saved)})
            return

        if path == "/api/v50/tco-forecast":
            with _settings_lock:
                saved = _read_settings_file()
            self._send_json(HTTPStatus.OK, build_tco_forecast(saved, load_topology()))
            return

        if path == "/api/v51/ai/options":
            set_v51_data_dir(DATA_DIR)
            with _settings_lock:
                saved = _read_settings_file()
            self._send_json(HTTPStatus.OK, get_v51_ai_options(saved))
            return

        if path == "/api/v52/probe/list":
            self._send_json(HTTPStatus.OK, list_probes(DATA_DIR))
            return

        if path == "/api/v76/sites":
            self._send_json(HTTPStatus.OK, self._known_sites())
            return

        if path == "/api/v55/multi-wan":
            with _settings_lock:
                cfg = get_multi_wan_config(_read_settings_file())
            self._send_json(HTTPStatus.OK, {"ok": True, "config": cfg})
            return

        if path == "/api/v55/replay-clip":
            try:
                qs = parse_qs(parsed.query or "")
                hours = int((qs.get("hours") or ["6"])[0] or 6)
            except Exception:
                hours = 6
            topo = load_topology()
            hist = _history.read_events() if hasattr(_history, "read_events") else []
            res = generate_replay_clip_svg(topo, hist, hours=hours)
            self._send_json(HTTPStatus.OK, res)
            return

        if path == "/api/tls/status":
            _tm = _get_tls_manager()
            self._send_json(HTTPStatus.OK, {"ok": True, **_tm.get_status(), "pins": _tm.pin_info()})
            return

        if path == "/api/v56/rmm-agent/list":
            # The signed-in user's RMM role decides what is listed: it needs rmm_view, and a role limited to some
            # customers only sees those customers' agents and their commands.
            gid = self._rmm_group()
            ok_p, err_p = check_rmm_permission(DATA_DIR, gid, "rmm_view")
            if not ok_p:
                self._send_json(HTTPStatus.FORBIDDEN, {"ok": False, "error": err_p})
                return
            res = list_rmm_agents(DATA_DIR)
            scope = rmm_group_customer_scope(DATA_DIR, gid)
            if scope is not None:
                allowed = set(scope)
                res["agents"] = [a for a in res.get("agents") or [] if str(a.get("customer_id") or "") in allowed]
                ids = {str(a.get("agent_id") or "") for a in res["agents"]}
                res["commands"] = [c for c in res.get("commands") or [] if str(c.get("agent_id") or "") in ids]
            self._send_json(HTTPStatus.OK, res)
            return

        if path == "/api/v56/rmm-agent/scripts":
            self._send_json(HTTPStatus.OK, list_script_library(DATA_DIR))
            return

        if path == "/api/v56/rmm-agent/ops/processes":
            # Latest process snapshot of one agent (task-manager / top panel next to Remote Desktop and the terminal).
            ok_p, err_p = check_rmm_permission(DATA_DIR, self._rmm_group(), "rmm_view")
            if not ok_p:
                self._send_json(HTTPStatus.FORBIDDEN, {"ok": False, "error": err_p})
                return
            aid = str((qs.get("agent_id") or [""])[0])
            ag = next((a for a in (list_rmm_agents(DATA_DIR).get("agents") or []) if a.get("agent_id") == aid), None)
            if not ag:
                self._send_json(HTTPStatus.NOT_FOUND, {"ok": False, "error": "Unknown agent"})
                return
            self._send_json(HTTPStatus.OK, {"ok": True, "agent_id": aid, "os": ag.get("os"), "online": ag.get("online"),
                                            "processes": ag.get("live_processes") or [], "summary": ag.get("live_process_summary") or {},
                                            "at": ag.get("processes_at") or ""})
            return

        if path == "/api/v56/rmm-agent/audit":
            self._send_json(HTTPStatus.OK, {"ok": True, "events": read_rmm_audit(DATA_DIR)})
            return

        if path == "/api/v56/rmm-agent/events" and "text/event-stream" not in str(self.headers.get("Accept") or "").lower() and str((qs.get("stream") or [""])[0]) != "1":
            res = query_agent_events(
                DATA_DIR,
                agent_id=str((qs.get("agent_id") or [""])[0]),
                log_name=str((qs.get("log") or [""])[0]),
                level=str((qs.get("level") or [""])[0]),
                event_id=str((qs.get("event_id") or [""])[0]),
                source=str((qs.get("source") or [""])[0]),
                q=str((qs.get("q") or [""])[0]),
            )
            self._send_json(HTTPStatus.OK, res)
            return

        if path == "/api/v56/rmm-agent/update-policy":
            self._send_json(HTTPStatus.OK, get_update_policy(DATA_DIR))
            return

        if path == "/api/v56/rmm-agent/groups":
            self._send_json(HTTPStatus.OK, list_asset_groups(DATA_DIR))
            return

        if path == "/api/v56/rmm-agent/schedules":
            self._send_json(HTTPStatus.OK, list_rmm_schedules(DATA_DIR))
            return

        if path == "/api/v56/rmm-agent/upcoming":
            aid = str((qs.get("agent_id") or [""])[0]).strip()
            ok_p, err_p = check_rmm_permission(DATA_DIR, self._rmm_group(), "rmm_view")
            refusal = err_p if not ok_p else self._rmm_agent_scope_refusal([aid])
            if refusal:
                self._send_json(HTTPStatus.FORBIDDEN, {"ok": False, "error": refusal})
                return
            from lannoc_telemetry import get_app_patching_policy
            from lannoc_common import read_json
            raw_pol = read_json(DATA_DIR / "v62_app_patching.json", {})
            pol = get_app_patching_policy(DATA_DIR) if isinstance(raw_pol, dict) and raw_pol else {}
            res = list_agent_upcoming_runs(DATA_DIR, aid, app_patch_policy=pol)
            self._send_json(HTTPStatus.OK if res.get("ok") else HTTPStatus.BAD_REQUEST, res)
            return

        if path == "/api/v56/rmm-agent/customers":
            self._send_json(HTTPStatus.OK, list_customers(DATA_DIR))
            return

        if path == "/api/v56/rmm-agent/onboarding":
            self._send_json(HTTPStatus.OK, list_onboarding_rules(DATA_DIR))
            return

        if path == "/api/v56/rmm-agent/user-groups":
            self._send_json(HTTPStatus.OK, list_user_groups(DATA_DIR))
            return

        if path == "/api/v56/rmm-agent/log-alerts":
            self._send_json(HTTPStatus.OK, list_log_alert_rules(DATA_DIR))
            return

        if path == "/api/v56/rmm-agent/maintenance-windows":
            self._send_json(HTTPStatus.OK, list_maintenance_windows(DATA_DIR))
            return

        if path == "/api/v56/rmm-agent/compliance.csv":
            csv_txt = export_fleet_compliance_csv(DATA_DIR)
            self._send_bytes(HTTPStatus.OK, "text/csv; charset=utf-8", csv_txt.encode("utf-8"))
            return

        if path == "/api/v56/rmm-agent/rolling-runs":
            from lannoc_rmm_agent import list_rolling_runs
            self._send_json(HTTPStatus.OK, list_rolling_runs(DATA_DIR))
            return

        if path == "/api/v56/rmm-agent/topology-links":
            from lannoc_rmm_agent import get_rmm_topology_links
            self._send_json(HTTPStatus.OK, get_rmm_topology_links(DATA_DIR, TOPOLOGY_PATH))
            return

        if path == "/api/v56/rmm-agent/warranty-digest":
            from lannoc_rmm_agent import get_warranty_expiry_digest
            days = int((qs.get("days") or ["90"])[0] or 90)
            self._send_json(HTTPStatus.OK, get_warranty_expiry_digest(DATA_DIR, within_days=max(1, min(365, days))))
            return

        if path == "/api/v56/rmm-agent/db-stats":
            import lannoc_rmm_db as _rmm_db
            self._send_json(HTTPStatus.OK, _rmm_db.get_db_stats(DATA_DIR))
            return

        if path == "/api/v56/rmm-agent/events":
            # Phase 24.5: Server-Sent Events (SSE) live stream for RMM telemetry & command chunks
            from lannoc_rmm_agent import wait_rmm_events
            try:
                since = int((qs.get("since") or ["0"])[0] or 0)
            except (TypeError, ValueError):
                since = 0
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", "text/event-stream; charset=utf-8")
            self.send_header("Cache-Control", "no-cache")
            self.send_header("Connection", "keep-alive")
            self.end_headers()
            try:
                evs = wait_rmm_events(since_seq=since, timeout_sec=15.0)
                if evs:
                    for ev in evs:
                        chunk = f"id: {ev['seq']}\nevent: {ev['kind']}\ndata: {json.dumps(ev['data'])}\n\n".encode("utf-8")
                        self.wfile.write(chunk)
                else:
                    self.wfile.write(b": keepalive\n\n")
                self.wfile.flush()
            except Exception:
                pass
            return

        if path == "/api/v56/rmm-agent/my-roles":
            # Which RMM roles the role dropdown may offer this user (all of them for Admin PIN / API key).
            tok = self.headers.get("X-LanMap-Token")
            usr = None
            if not _auth.is_valid_token(tok):
                with _settings_lock:
                    saved = _read_settings_file()
                usr = bm_get_session_user(saved, tok)
            if usr:
                active, allowed = resolve_rmm_group_for_user(DATA_DIR, list(usr.get("groups") or []), str(self.headers.get("X-LanMap-Rmm-Group") or ""))
                self._send_json(HTTPStatus.OK, {"ok": True, "restricted": True, "allowed": allowed, "active": active, "user": usr.get("username"), "signin_groups": list(usr.get("groups") or [])})
            else:
                self._send_json(HTTPStatus.OK, {"ok": True, "restricted": False, "allowed": None, "active": self._rmm_group()})
            return

        if path == "/api/v86/cve/report":
            try:
                import lannoc_cve_laps as _p30
                self._send_json(HTTPStatus.OK, _p30.get_cve_scan_report(DATA_DIR))
            except Exception as exc:
                self._send_json(HTTPStatus.INTERNAL_SERVER_ERROR, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v86/laps/state":
            try:
                import lannoc_cve_laps as _p30
                self._send_json(HTTPStatus.OK, _p30.get_laps_state(DATA_DIR))
            except Exception as exc:
                self._send_json(HTTPStatus.INTERNAL_SERVER_ERROR, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v87/dns/state":
            try:
                import lannoc_dns_control as _dc
                self._send_json(HTTPStatus.OK, _dc.get_dns_control_state(DATA_DIR))
            except Exception as exc:
                self._send_json(HTTPStatus.INTERNAL_SERVER_ERROR, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v56/rmm-agent/signing-key":
            try:
                from lannoc_ed25519 import get_ed25519_public_info
                self._send_json(HTTPStatus.OK, get_ed25519_public_info(DATA_DIR))
            except Exception as exc:
                self._send_json(HTTPStatus.INTERNAL_SERVER_ERROR, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v56/rmm-agent/step-up/methods":
            with _settings_lock:
                saved = _read_settings_file()
            sso_user = bm_get_session_user(saved, self.headers.get("X-LanMap-Token")) if _oidc_enabled() else None
            try:
                from lannoc_rmm_features import passkey_stepup_available
                pk_avail = passkey_stepup_available(DATA_DIR)
            except Exception:
                pk_avail = False
            self._send_json(HTTPStatus.OK, {"ok": True, "pin": _is_pin_enabled(), "sso": bool(sso_user), "passkey": pk_avail, "required": _step_up_available()})
            return

        if path == "/api/v56/rmm-agent/step-up/sso-result":
            # Polled by the window that started an SSO step-up; the result is handed out once, to the same user.
            ticket = str((qs.get("ticket") or [""])[0]).strip()
            with _settings_lock:
                saved = _read_settings_file()
            usr = bm_get_session_user(saved, self.headers.get("X-LanMap-Token"))
            now = time.time()
            with _SSO_STEP_UP_LOCK:
                for k in [k for k, v in _SSO_STEP_UP_RESULTS.items() if v["expires_at"] < now]:
                    _SSO_STEP_UP_RESULTS.pop(k, None)
                rec = _SSO_STEP_UP_RESULTS.get(ticket) if ticket else None
                if rec and usr and str(usr.get("username") or "").lower() == rec["user"].lower():
                    _SSO_STEP_UP_RESULTS.pop(ticket, None)
                else:
                    rec = None
            self._send_json(HTTPStatus.OK, {"ok": True, "pending": rec is None, "result": rec["result"] if rec else None})
            return

        if path in ("/api/v56/rmm-agent/session-log", "/api/v56/rmm-agent/session-log/entry"):
            # Recordings and script output can contain anything that was on screen: agent admins only.
            gid = self._rmm_group()
            ok_p, err_p = check_rmm_permission(DATA_DIR, gid, "rmm_agent_admin")
            if not ok_p:
                self._send_json(HTTPStatus.FORBIDDEN, {"ok": False, "error": err_p})
                return
            q1 = lambda k, d="": str((qs.get(k) or [d])[0]).strip()
            if path.endswith("/entry"):
                res = lannoc_session_log.get_entry(DATA_DIR, q1("id"))
                self._send_json(HTTPStatus.OK if res.get("ok") else HTTPStatus.NOT_FOUND, res)
            else:
                self._send_json(HTTPStatus.OK, lannoc_session_log.list_entries(
                    DATA_DIR, kind=q1("kind"), agent_id=q1("agent_id"), query=q1("q"),
                    page=int(q1("page", "1") or 1), per_page=int(q1("per_page", "25") or 25)))
            return

        if path == "/api/v56/rmm-agent/commands/history":
            self._send_json(HTTPStatus.OK, list_agent_command_history(
                DATA_DIR,
                str((qs.get("agent_id") or [""])[0]).strip(),
                page=int((qs.get("page") or ["1"])[0] or 1),
                per_page=int((qs.get("per_page") or ["10"])[0] or 10),
            ))
            return

        if path == "/api/v56/rmm-agent/virtual-display-block":
            # PowerShell that installs the Virtual Display Driver (Fix Headless Display in the RD window).
            from lannoc_virtual_display import virtual_display_install_block

            self._send_json(HTTPStatus.OK, {"ok": True, "script": virtual_display_install_block()})
            return

        if path == "/api/v56/rmm-agent/rd/ws":
            import lannoc_ws as _ws
            if not _ws.is_ws_upgrade(self.headers):
                self._send_json(HTTPStatus.UPGRADE_REQUIRED, {"ok": False, "error": "WebSocket upgrade required"})
                return
            sid = str((qs.get("session_id") or [""])[0]).strip()
            init_res = rd_operator_poll(sid, since_frame=-1, since_clip=-1, wait=0.0)
            if not init_res.get("ok"):
                self._send_json(HTTPStatus.NOT_FOUND, init_res)
                return
            ws = _ws.accept_ws(self)
            if ws is None:
                return
            stop_ev = threading.Event()
            def _rd_ws_reader():
                try:
                    while not stop_ev.is_set() and not ws.closed:
                        msg = ws.recv_message(timeout=15.0)
                        if msg is None:
                            continue
                        op, data = msg
                        if op == _ws.OP_TEXT and data:
                            try:
                                payload = json.loads(data.decode("utf-8", "replace"))
                                if isinstance(payload, dict) and payload.get("type"):
                                    rd_operator_input(sid, payload)
                            except Exception:
                                pass
                except _ws.WebSocketClosed:
                    pass
                finally:
                    stop_ev.set()
            threading.Thread(target=_rd_ws_reader, daemon=True, name=f"rd-ws-in-{sid}").start()
            try:
                frame_seq = int(init_res.get("frame_seq") or 0)
                clip_seq = int(init_res.get("clip_seq") or 0)
                if not ws.send_json(init_res):
                    return
                while not stop_ev.is_set() and not ws.closed:
                    p = rd_operator_poll(sid, since_frame=frame_seq, since_clip=clip_seq, wait=8.0)
                    if not p.get("ok"):
                        ws.send_json(p)
                        break
                    if isinstance(p.get("frame_seq"), int):
                        frame_seq = p["frame_seq"]
                    if isinstance(p.get("clip_seq"), int):
                        clip_seq = p["clip_seq"]
                    if not ws.send_json(p):
                        break
                    if p.get("stop"):
                        break
            finally:
                stop_ev.set()
                ws.close()
            return

        if path == "/api/v56/rmm-agent/rd/webrtc-config":
            from lannoc_rmm_agent import get_rd_webrtc_config
            self._send_json(HTTPStatus.OK, {"ok": True, **get_rd_webrtc_config(DATA_DIR)})
            return

        if path == "/api/v56/rmm-agent/rd/rtc/signal":
            sid = str((qs.get("session_id") or [""])[0]).strip()
            since_raw = str((qs.get("since_ice") or ["0"])[0] or "0").strip()
            since = int(since_raw) if since_raw.isdigit() else 0
            from lannoc_rmm_agent import rd_rtc_poll
            res = rd_rtc_poll(DATA_DIR, sid, "operator", since_ice=since)
            self._send_json(HTTPStatus.OK if res.get("ok") else HTTPStatus.NOT_FOUND, res)
            return

        if path == "/api/v56/rmm-agent/rd/rtc/agent-signal":
            auth_hdr = str(self.headers.get("Authorization") or "")
            ag = authenticate_rmm_agent(DATA_DIR, auth_hdr)
            if not ag:
                self._send_json(HTTPStatus.UNAUTHORIZED, {"ok": False, "error": "Invalid or revoked agent token"})
                return
            sid = str((qs.get("session_id") or [""])[0]).strip()
            since_raw = str((qs.get("since_ice") or ["0"])[0] or "0").strip()
            since = int(since_raw) if since_raw.isdigit() else 0
            from lannoc_rmm_agent import rd_rtc_poll
            res = rd_rtc_poll(DATA_DIR, sid, "agent", since_ice=since, agent_id=str(ag.get("agent_id") or ""))
            self._send_json(HTTPStatus.OK if res.get("ok") else HTTPStatus.NOT_FOUND, res)
            return

        if path == "/api/v56/rmm-agent/rd/chat":
            sid = str((qs.get("session_id") or [""])[0]).strip()
            since = int((qs.get("since") or ["0"])[0] or 0)
            from lannoc_rmm_agent import rd_get_chat
            res = rd_get_chat(sid, since_seq=since)
            self._send_json(HTTPStatus.OK if res.get("ok") else HTTPStatus.NOT_FOUND, res)
            return

        if path == "/api/v56/rmm-agent/rd/rtc/agent-signal":
            try:
                auth_hdr = str(self.headers.get("Authorization") or "")
                ag = authenticate_rmm_agent(DATA_DIR, auth_hdr)
                if not ag:
                    self._send_json(HTTPStatus.UNAUTHORIZED, {"ok": False, "error": "Invalid or revoked agent token"})
                    return
                body = self._read_json_body(allow_empty=False) or {}
                from lannoc_rmm_agent import rd_rtc_signal
                res = rd_rtc_signal(DATA_DIR, str(body.get("session_id") or ""), "agent", body, agent_id=str(ag.get("agent_id") or ""))
                self._send_json(HTTPStatus.OK if res.get("ok") else HTTPStatus.BAD_REQUEST, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v56/rmm-agent/rd/webrtc-config":
            try:
                body = self._read_json_body(allow_empty=False) or {}
                from lannoc_rmm_agent import set_rd_webrtc_config
                cfg = set_rd_webrtc_config(DATA_DIR, body)
                self._send_json(HTTPStatus.OK, {"ok": True, **cfg})
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v56/rmm-agent/rd/rtc/signal":
            try:
                body = self._read_json_body(allow_empty=False) or {}
                from lannoc_rmm_agent import rd_rtc_signal
                res = rd_rtc_signal(DATA_DIR, str(body.get("session_id") or ""), "operator", body)
                self._send_json(HTTPStatus.OK if res.get("ok") else HTTPStatus.BAD_REQUEST, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v56/rmm-agent/rd/agent-chat":
            auth_hdr = str(self.headers.get("Authorization") or "")
            ag = authenticate_rmm_agent(DATA_DIR, auth_hdr)
            if not ag:
                self._send_json(HTTPStatus.UNAUTHORIZED, {"ok": False, "error": "Invalid or revoked agent token"})
                return
            sid = str((qs.get("session_id") or [""])[0]).strip()
            since = int((qs.get("since") or ["0"])[0] or 0)
            from lannoc_rmm_agent import rd_get_chat
            res = rd_get_chat(sid, since_seq=since, agent_id=str(ag.get("agent_id") or ""))
            self._send_json(HTTPStatus.OK if res.get("ok") else HTTPStatus.NOT_FOUND, res)
            return

        if path == "/api/v56/rmm-agent/rd/poll":
            sid = str((qs.get("session_id") or [""])[0]).strip()
            try:
                rd_since = int((qs.get("since_frame") or ["-1"])[0] or -1)
                rd_clip = int((qs.get("since_clip") or ["-1"])[0] or -1)
                rd_wait = float((qs.get("wait") or ["0"])[0] or 0)
            except ValueError:
                rd_since, rd_clip, rd_wait = -1, -1, 0.0
            res = rd_operator_poll(sid, since_frame=rd_since, since_clip=rd_clip, wait=rd_wait)
            self._send_json(HTTPStatus.OK if res.get("ok") else HTTPStatus.NOT_FOUND, res)
            return

        if path == "/api/v56/rmm-agent/fs/status":
            self._send_json(HTTPStatus.OK, lannoc_file_relay.session_info(str((qs.get("session_id") or [""])[0])))
            return

        if path == "/api/v56/rmm-agent/pty/ws":
            import lannoc_ws as _ws
            if not _ws.is_ws_upgrade(self.headers):
                self._send_json(HTTPStatus.UPGRADE_REQUIRED, {"ok": False, "error": "WebSocket upgrade required"})
                return
            sid = str((qs.get("session_id") or [""])[0]).strip()
            init_res = pty_operator_poll(sid, since_seq=0, wait=0.0)
            if not init_res.get("ok"):
                self._send_json(HTTPStatus.NOT_FOUND, init_res)
                return
            ws = _ws.accept_ws(self)
            if ws is None:
                return
            stop_ev = threading.Event()
            def _pty_ws_reader():
                try:
                    while not stop_ev.is_set() and not ws.closed:
                        msg = ws.recv_message(timeout=15.0)
                        if msg is None:
                            continue
                        op, data = msg
                        if op == _ws.OP_TEXT and data:
                            try:
                                payload = json.loads(data.decode("utf-8", "replace"))
                                if isinstance(payload, dict):
                                    pty_operator_input(sid, str(payload.get("data") or ""), payload.get("resize"))
                            except Exception:
                                pass
                except _ws.WebSocketClosed:
                    pass
                finally:
                    stop_ev.set()
            threading.Thread(target=_pty_ws_reader, daemon=True, name=f"pty-ws-in-{sid}").start()
            try:
                sseq = int(init_res.get("last_seq") or 0)
                if not ws.send_json(init_res):
                    return
                while not stop_ev.is_set() and not ws.closed:
                    p = pty_operator_poll(sid, since_seq=sseq, wait=8.0)
                    if not p.get("ok"):
                        ws.send_json(p)
                        break
                    if isinstance(p.get("last_seq"), int):
                        sseq = p["last_seq"]
                    if not ws.send_json(p):
                        break
                    if p.get("stop"):
                        break
            finally:
                stop_ev.set()
                ws.close()
            return

        if path == "/api/v56/rmm-agent/pty/poll":
            sid = str((qs.get("session_id") or [""])[0]).strip()
            try:
                sseq = int((qs.get("since_seq") or ["0"])[0] or 0)
            except ValueError:
                sseq = 0
            try:
                pwait = float((qs.get("wait") or ["0"])[0] or 0)
            except ValueError:
                pwait = 0.0
            res = pty_operator_poll(sid, since_seq=sseq, wait=pwait)
            self._send_json(HTTPStatus.OK if res.get("ok") else HTTPStatus.NOT_FOUND, res)
            return

        if path == "/api/v56/i18n-overrides":
            with _settings_lock:
                cur = _read_settings_file()
            ov = cur.get("i18nOverrides")
            self._send_json(HTTPStatus.OK, {"ok": True, "overrides": ov if isinstance(ov, dict) else {}})
            return

        if path == "/api/v56/rmm-agent/companion-install.ps1":
            # The companion runs as the technician (never inside the SYSTEM agent service) and only answers
            # the Control Center that served this script.
            comp_origin = self._companion_origin()
            ps_args = f"companion --allow-origin {comp_origin}" if comp_origin else "companion"
            ps_script = (
                "# Z9 Control Center Tech Companion Helper — Windows Per-User Installer (Zero RMM Enrollment)\r\n"
                "$ErrorActionPreference = 'Stop'\r\n"
                "$Arch = if ($env:PROCESSOR_ARCHITECTURE -eq 'ARM64') { 'aarch64' } else { 'x86_64' }\r\n"
                "$Bin = \"lannoc-agent-windows-$Arch.exe\"\r\n"
                "$Dir = Join-Path $env:LOCALAPPDATA 'LAN-NOC-Companion'\r\n"
                "New-Item -ItemType Directory -Force -Path $Dir | Out-Null\r\n"
                "$Exe = Join-Path $Dir 'lannoc-companion.exe'\r\n"
                "Write-Host \"Downloading $Bin (non-enrolled Tech Companion)...\"\r\n"
                "Invoke-WebRequest -UseBasicParsing -Uri \"https://github.com/stsfin/lannoc/releases/latest/download/$Bin\" -OutFile $Exe\r\n"
                "$RunKey = 'HKCU:\\Software\\Microsoft\\Windows\\CurrentVersion\\Run'\r\n"
                f"$CompArgs = '{ps_args}'\r\n"
                "Set-ItemProperty -Path $RunKey -Name 'LANNOCCompanion' -Value \"`\"$Exe`\" $CompArgs\" -Type String\r\n"
                "Get-Process -Name 'lannoc-companion' -ErrorAction SilentlyContinue | Stop-Process -Force -ErrorAction SilentlyContinue\r\n"
                "Start-Process -FilePath $Exe -ArgumentList $CompArgs -WindowStyle Hidden\r\n"
                "Write-Host 'Z9 Control Center Tech Companion installed & running on 127.0.0.1:17945 as your own user (not enrolled in RMM).' -ForegroundColor Green\r\n"
            )
            self._send_bytes(HTTPStatus.OK, "text/plain; charset=utf-8", ps_script.encode("utf-8"))
            return

        if path == "/api/v56/rmm-agent/companion-install.sh":
            comp_origin = self._companion_origin()
            sh_args = f"companion --allow-origin {comp_origin}" if comp_origin else "companion"
            sh_script = (
                "#!/usr/bin/env bash\n"
                "set -euo pipefail\n"
                "if [ \"$(id -u)\" = 0 ]; then\n"
                "  echo 'Run this as your own user, not root: the Tech Companion reads and writes files as the account it runs as.'\n"
                "  exit 1\n"
                "fi\n"
                "OS=$(uname -s | tr '[:upper:]' '[:lower:]')\n"
                "ARCH=$(uname -m)\n"
                "case \"$OS:$ARCH\" in\n"
                "  darwin:arm64|darwin:aarch64) BIN='lannoc-agent-macos-aarch64' ;;\n"
                "  darwin:x86_64)               BIN='lannoc-agent-macos-x86_64' ;;\n"
                "  linux:x86_64)                BIN='lannoc-agent-linux-x86_64' ;;\n"
                "  linux:aarch64|linux:arm64)   BIN='lannoc-agent-linux-aarch64' ;;\n"
                "  *) echo \"Unsupported platform: $OS/$ARCH\"; exit 1 ;;\n"
                "esac\n"
                "mkdir -p \"$HOME/.local/bin\"\n"
                "curl -fsSL \"https://github.com/stsfin/lannoc/releases/latest/download/$BIN\" -o \"$HOME/.local/bin/lannoc-companion\"\n"
                "chmod 0755 \"$HOME/.local/bin/lannoc-companion\"\n"
                "pkill -f 'lannoc-companion companion' 2>/dev/null || true\n"
                f"nohup \"$HOME/.local/bin/lannoc-companion\" {sh_args} >/dev/null 2>&1 &\n"
                "echo 'Z9 Control Center Tech Companion installed & running on 127.0.0.1:17945 as your own user (not enrolled in RMM).'\n"
            )
            self._send_bytes(HTTPStatus.OK, "text/plain; charset=utf-8", sh_script.encode("utf-8"))
            return

        if path == "/api/v56/rmm-agent/python-agent.py":
            # Not secret: the same file is in the public repository. Installers and self-updates check its SHA-256.
            try:
                raw = _rmm_agent_mod.PY_AGENT_PATH.read_bytes()
            except OSError:
                self._send_json(HTTPStatus.NOT_FOUND, {"ok": False, "error": "lannoc-rmm-agent.py not found"})
                return
            self._send_bytes(HTTPStatus.OK, "text/x-python; charset=utf-8", raw)
            return

        if path in ("/api/v56/rmm-agent/install.sh", "/api/v56/rmm-agent/install.ps1", "/api/v56/rmm-agent/install-mac.sh", "/api/v56/rmm-agent/install-py.sh"):
            tok = str((qs.get("token") or [""])[0]).strip()
            srv_url = str((qs.get("server") or [""])[0]).strip()
            if not srv_url:
                host_hdr = str(self.headers.get("Host") or f"127.0.0.1:{PORT}").strip()
                proto = "https" if isinstance(self.connection, ssl.SSLSocket) else "http"
                srv_url = f"{proto}://{host_hdr}"
            pin = str((qs.get("pin") or [""])[0]).strip()
            if not pin and srv_url.lower().startswith("https://"):
                # Self-signed LAN certificate: enrol the agent with its public-key pin so it can connect.
                pin = _get_tls_manager().pin_info().get("spki_sha256", "")
            allow_exec = str((qs.get("exec") or ["0"])[0]).strip() in ("1", "true", "yes")
            want_vdd = str((qs.get("vdisplay") or ["0"])[0]).strip() in ("1", "true", "yes")
            ha_urls = (get_ha_config(DATA_DIR).get("ha") or {}).get("standby_urls") or []
            if path.endswith("install-py.sh"):
                txt = generate_linux_python_installer_sh(srv_url, tok, cert_sha256=pin, allow_remote_exec=allow_exec)
                ctype = "text/x-shellscript; charset=utf-8"
            elif path.endswith("install-mac.sh"):
                txt = generate_macos_installer_sh(srv_url, tok, cert_sha256=pin, allow_remote_exec=allow_exec, failover_urls=ha_urls)
                ctype = "text/x-shellscript; charset=utf-8"
            elif path.endswith(".sh"):
                txt = generate_linux_installer_sh(srv_url, tok, cert_sha256=pin, allow_remote_exec=allow_exec)
                ctype = "text/x-shellscript; charset=utf-8"
            else:
                pol = (get_update_policy(DATA_DIR).get("policy") or {})
                txt = generate_windows_installer_ps1(
                    srv_url,
                    tok,
                    cert_sha256=pin,
                    allow_remote_exec=allow_exec,
                    uninstall_pin_hash=str(pol.get("win_uninstall_pin_hash") or ""),
                    virtual_display=want_vdd,
                )
                ctype = "text/plain; charset=utf-8"
            want_dl = str((qs.get("download") or [""])[0]).strip().lower() in ("1", "true", "yes")
            if want_dl:
                fname = "Install-LanNocAgent.ps1" if path.endswith(".ps1") else ("install-lannoc-agent-mac.sh" if path.endswith("mac.sh") else "install-lannoc-agent.sh")
                raw_b = txt.encode("utf-8")
                self.send_response(HTTPStatus.OK)
                self.send_header("Content-Type", ctype)
                self.send_header("Content-Disposition", f'attachment; filename="{fname}"')
                self.send_header("Content-Length", str(len(raw_b)))
                self.end_headers()
                self.wfile.write(raw_b)
                return
            self._send_bytes(HTTPStatus.OK, ctype, txt.encode("utf-8"))
            return

        # --- Phase 17 GET Endpoints (17.1-17.8) ---
        if path == "/api/v57/tickets":
            st_f = str((qs.get("status") or [""])[0]).strip()
            c_f = str((qs.get("customer_id") or [""])[0]).strip()
            self._send_json(HTTPStatus.OK, list_tickets(DATA_DIR, status=st_f, customer_id=c_f))
            return

        if path == "/api/v57/config-backup":
            self._send_json(HTTPStatus.OK, list_config_backups(DATA_DIR))
            return

        if path == "/api/v57/config-backup/diff":
            dev_id = str((qs.get("device_id") or [""])[0]).strip()
            f_id = str((qs.get("from_id") or [""])[0]).strip()
            t_id = str((qs.get("to_id") or [""])[0]).strip()
            res = get_config_diff(DATA_DIR, dev_id, from_id=f_id, to_id=t_id)
            self._send_json(HTTPStatus.OK if res.get("ok") else HTTPStatus.NOT_FOUND, res)
            return

        if path == "/api/v56/maintenance-windows":
            import lannoc_maintenance as _mw
            self._send_json(HTTPStatus.OK, _mw.list_windows(DATA_DIR))
            return

        if path == "/api/v56/maintenance-windows/active":
            import lannoc_maintenance as _mw
            self._send_json(HTTPStatus.OK, {"ok": True, "windows": _mw.get_active_windows(DATA_DIR)})
            return

        if path == "/api/v56/rmm-agent/patch-rings":
            import lannoc_patch_rings as _pr
            self._send_json(HTTPStatus.OK, _pr.list_rollouts(DATA_DIR))
            return

        if path == "/api/v56/rmm-agent/ops/logs":
            import lannoc_rmm_fleet as _flt
            aid = str((qs.get("agent_id") or [""])[0]).strip()
            self._send_json(HTTPStatus.OK, _flt.get_log_snapshot(DATA_DIR, aid))
            return

        if path == "/api/v56/rmm-agent/ops/admin-drift":
            import lannoc_rmm_fleet as _flt
            aid = str((qs.get("agent_id") or [""])[0]).strip()
            ag_obj = None
            if aid:
                ag_obj = next((a for a in (list_rmm_agents(DATA_DIR).get("agents") or []) if a.get("agent_id") == aid), None)
            self._send_json(HTTPStatus.OK, _flt.get_admin_drift_status(DATA_DIR, ag_obj))
            return

        if path == "/api/v56/tls-radar":
            import lannoc_tls_radar as _tls
            self._send_json(HTTPStatus.OK, _tls.list_targets_and_results(DATA_DIR))
            return

        if path == "/api/v56/wan-speedtest":
            import lannoc_wan_speedtest as _wan
            self._send_json(HTTPStatus.OK, _wan.get_status(DATA_DIR))
            return

        if path == "/api/v56/policies":
            import lannoc_policies as _pol
            self._send_json(HTTPStatus.OK, _pol.list_policies(DATA_DIR))
            return

        if path == "/api/v56/psa/summary":
            import lannoc_psa_ext as _psa
            self._send_json(HTTPStatus.OK, _psa.get_psa_summary(DATA_DIR))
            return

        if path == "/api/v56/psa/custom-fields":
            import lannoc_psa_ext as _psa
            sc = str((qs.get("scope") or ["asset"])[0]).strip()
            tid = str((qs.get("target_id") or [""])[0]).strip()
            self._send_json(HTTPStatus.OK, _psa.get_custom_field_values(DATA_DIR, sc, tid, redact_secrets=True))
            return

        if path == "/api/v56/rmm-agent/ops/registry":
            import lannoc_reg_portal as _rp
            aid = str((qs.get("agent_id") or [""])[0]).strip()
            self._send_json(HTTPStatus.OK, _rp.get_registry_snapshot(DATA_DIR, aid))
            return

        if path == "/api/v56/integrations/summary":
            import lannoc_reg_portal as _rp
            self._send_json(HTTPStatus.OK, _rp.get_integrations_summary(DATA_DIR))
            return

        if path == "/api/v56/modules":
            import lannoc_modules as _mods
            self._send_json(HTTPStatus.OK, _mods.get_modules_config(DATA_DIR))
            return

        if path == "/api/v56/rmm-agent/ops/security-ops":
            import lannoc_security_ops as _sec
            aid = str((qs.get("agent_id") or [""])[0]).strip()
            self._send_json(HTTPStatus.OK, _sec.get_security_ops_status(DATA_DIR, aid))
            return

        if path == "/api/v56/noc/pro-summary":
            import lannoc_noc_pro as _np
            from lannoc_rmm_agent import get_command_statuses
            self._send_json(HTTPStatus.OK, _np.get_noc_pro_summary(DATA_DIR, command_lookup=lambda ids: get_command_statuses(DATA_DIR, ids)))
            return

        if path == "/api/v82/overview":
            import lannoc_enterprise_ops as _eops
            import lannoc_comstore_scale as _csc
            import lannoc_modules as _mods
            ags = list_rmm_agents(DATA_DIR).get("agents") or []
            active_mods = (_mods.get_modules_config(DATA_DIR).get("modules") or {})
            self._send_json(HTTPStatus.OK, {
                "ok": True,
                "tenancy": _eops.get_tenancy_config(DATA_DIR),
                "patch_enterprise": _eops.get_patch_enterprise_state(DATA_DIR),
                "config_compliance": _eops.get_config_compliance_state(DATA_DIR),
                "scorecard": _eops.compute_executive_scorecard(ags),
                "comstore": _csc.get_comstore_state(DATA_DIR),
                "compliance_audit": _csc.query_compliance_audit(DATA_DIR, limit=25),
                "rd_recording": _csc.get_rd_recording_config(DATA_DIR),
                "scale": _csc.get_scale_config(DATA_DIR, active_mods),
                "flow_blocks": _csc.get_endpoint_flow_blocks(),
            })
            return

        if path == "/api/v82/scorecard":
            import lannoc_enterprise_ops as _eops
            ags = list_rmm_agents(DATA_DIR).get("agents") or []
            cid = str((qs.get("customer_id") or [""])[0]).strip()
            site = str((qs.get("site") or [""])[0]).strip()
            fmt = str((qs.get("format") or ["json"])[0]).lower()
            sc = _eops.compute_executive_scorecard(ags, customer_id=cid, site=site)
            if fmt == "html":
                nonce = secrets.token_urlsafe(16)
                self._send_bytes(
                    HTTPStatus.OK, "text/html; charset=utf-8", _eops.render_scorecard_html(sc, nonce=nonce).encode("utf-8"),
                    {"Content-Security-Policy": f"default-src 'none'; style-src 'unsafe-inline'; script-src 'self' 'nonce-{nonce}'; connect-src 'self'"},
                )
            else:
                self._send_json(HTTPStatus.OK, {"ok": True, "scorecard": sc})
            return

        if path == "/api/v82/compliance-audit":
            import lannoc_comstore_scale as _csc
            q = str((qs.get("q") or [""])[0])
            lim = int((qs.get("limit") or ["100"])[0] or 100)
            res = _csc.query_compliance_audit(DATA_DIR, query=q, limit=lim)
            self._send_json(HTTPStatus.OK, {"ok": True, **res})
            return

        if path == "/api/v82/flow-blocks":
            import lannoc_comstore_scale as _csc
            self._send_json(HTTPStatus.OK, {"ok": True, "blocks": _csc.get_endpoint_flow_blocks()})
            return

        if path == "/api/v56/portal/view":
            import lannoc_reg_portal as _rp
            import lannoc_psa_ext as _psa
            tok = str(self.headers.get("Authorization") or (qs.get("token") or [""])[0])
            pt = _rp.authenticate_portal_token(DATA_DIR, tok)
            if not pt:
                self._send_error(HTTPStatus.UNAUTHORIZED, "Invalid portal token", "v84ErrInvalidPortalTok")
                return
            ags = list_rmm_agents(DATA_DIR).get("agents") or []
            invs = _psa.get_psa_summary(DATA_DIR).get("invoices") or []
            self._send_json(HTTPStatus.OK, _rp.get_portal_view(DATA_DIR, pt["customer_id"], ags, invs))
            return

        if path == "/api/v56/rmm-agent/fleet/containers":
            import lannoc_rmm_fleet as _flt
            ags = {a.get("agent_id"): a for a in (list_rmm_agents(DATA_DIR).get("agents") or []) if a.get("agent_id")}
            self._send_json(HTTPStatus.OK, _flt.get_fleet_containers(DATA_DIR, ags))
            return

        if path == "/api/v57/status-pages":
            self._send_json(HTTPStatus.OK, list_status_pages(DATA_DIR))
            return

        if path.startswith("/api/v57/status-pages/"):
            slug = path.split("/api/v57/status-pages/", 1)[1].strip("/")
            pw = str((qs.get("pw") or [""])[0] or self.headers.get("X-Status-Password") or "")
            ag_list = (list_rmm_agents(DATA_DIR).get("agents") or [])
            mw_list = (list_maintenance_windows(DATA_DIR).get("windows") or [])
            try:
                import lannoc_maintenance as _mw_mod
                mw_list = list(mw_list) + _mw_mod.get_active_windows(DATA_DIR, banner_only=True)
            except Exception:
                pass
            res = build_status_page_payload(DATA_DIR, slug, password=pw, rmm_agents=ag_list, maint_windows=mw_list, topology=load_topology())
            code = int(res.pop("_status", 200 if res.get("ok") else 404))
            self._send_json(code, res)
            return

        if path.startswith("/status/"):
            slug = path.split("/status/", 1)[1].strip("/")
            pw = str((qs.get("pw") or [""])[0] or self.headers.get("X-Status-Password") or "")
            ag_list = (list_rmm_agents(DATA_DIR).get("agents") or [])
            mw_list = (list_maintenance_windows(DATA_DIR).get("windows") or [])
            try:
                import lannoc_maintenance as _mw_mod
                mw_list = list(mw_list) + _mw_mod.get_active_windows(DATA_DIR, banner_only=True)
            except Exception:
                pass
            res = build_status_page_payload(DATA_DIR, slug, password=pw, rmm_agents=ag_list, maint_windows=mw_list, topology=load_topology())
            code = int(res.pop("_status", 200 if res.get("ok") else 404))
            if code == 404:
                self._send_bytes(HTTPStatus.NOT_FOUND, "text/plain; charset=utf-8", b"Status page not found")
                return
            html_out = render_status_page_html(res)
            self._send_bytes(HTTPStatus.OK if code == 200 else HTTPStatus.UNAUTHORIZED, "text/html; charset=utf-8", html_out.encode("utf-8"))
            return

        if path == "/api/v57/ha/config":
            self._send_json(HTTPStatus.OK, get_ha_config(DATA_DIR))
            return

        if path == "/api/v57/ui-visibility":
            self._send_json(HTTPStatus.OK, get_ui_visibility(DATA_DIR))
            return

        if path == "/api/v57/reports/schedules":
            self._send_json(HTTPStatus.OK, list_report_schedules(DATA_DIR))
            return

        if path == "/api/v59/checkmk/status":
            with _settings_lock:
                cur = _read_settings_file()
            cmk_cfg = dict(cur.get("checkmk") or {})
            safe_cfg = {k: v for k, v in cmk_cfg.items() if not re.search(r"secret|password|token|key", k, re.I)}
            safe_cfg["has_secret"] = bool(cmk_cfg.get("secret"))
            summary = fetch_checkmk_summary(cmk_cfg)
            self._send_json(HTTPStatus.OK, {**summary, "config": safe_cfg})
            return

        if handle_v59_v60_get(self, path, qs, DATA_DIR, load_topology):
            return

        if path == "/api/v52/netbrain/config":
            with _settings_lock:
                saved_nb = _read_settings_file()
            self._send_json(HTTPStatus.OK, {"ok": True, "config": get_netbrain_config(saved_nb)})
            return

        if path == "/api/v52/netbrain/analyze":
            with _settings_lock:
                saved_nb = _read_settings_file()
            self._send_json(HTTPStatus.OK, {**run_netbrain_analysis({**saved_nb, "ai": _local_ai_for_features()}, load_topology()), "config": get_netbrain_config(saved_nb)})
            return

        if path == "/api/v52/probe/script":
            sp = APP_DIR / "modules" / "rmm" / "lannoc-agent.py"
            if not sp.exists():
                self._send_json(HTTPStatus.NOT_FOUND, {"ok": False, "error": "lannoc-agent.py not found"})
                return
            raw = sp.read_bytes()
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", "text/x-python; charset=utf-8")
            self.send_header("Content-Disposition", 'attachment; filename="lannoc-agent.py"')
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)
            return

        if path == "/api/v50/prusa/status":
            with _settings_lock:
                saved_p = _read_settings_file()
            raw_int = saved_p.get("integrations") if isinstance(saved_p.get("integrations"), dict) else {}
            mem_int = _get_raw_integrations_settings()
            host = str(raw_int.get("prusaHost") or mem_int.get("prusaHost") or "").strip()
            enabled = bool(raw_int.get("prusaEnabled", bool(host)))
            if not enabled or not host:
                self._send_json(HTTPStatus.OK, {"ok": True, "active": False})
                return
            key = str(raw_int.get("prusaApiKey") or mem_int.get("prusaApiKey") or "").strip()
            base_url = (host if host.startswith(("http://", "https://")) else f"http://{host}").rstrip("/")
            res = test_integration_connection("prusa", host, key)
            job_info: dict[str, Any] = {}
            if res.get("ok"):
                try:
                    import urllib.request as _ur
                    req = _ur.Request(f"{base_url}/api/v1/job", headers={"Accept": "application/json", **({"X-Api-Key": key} if key else {})})
                    with _ur.urlopen(req, timeout=2.5) as jr:
                        if jr.status == 200:
                            jraw = jr.read().decode("utf-8", errors="replace")
                            jdata = json.loads(jraw) if jraw.strip() else {}
                            if isinstance(jdata, dict) and jdata:
                                fobj = jdata.get("file") if isinstance(jdata.get("file"), dict) else {}
                                job_info = {
                                    "id": jdata.get("id"),
                                    "state": str(jdata.get("state") or ""),
                                    "fileName": str(fobj.get("display_name") or fobj.get("name") or ""),
                                    "fileSize": int(fobj.get("size") or 0),
                                    "progress": jdata.get("progress"),
                                    "timeRemaining": jdata.get("time_remaining"),
                                    "timePrinting": jdata.get("time_printing"),
                                }
                except Exception:
                    pass
            self._send_json(HTTPStatus.OK, {
                "ok": bool(res.get("ok")),
                "active": True,
                "host": host,
                "url": base_url,
                "details": res.get("details") or {},
                "jobInfo": job_info,
                "error": res.get("error") or "",
            })
            return

        if path == "/api/v50/prusa/storage":
            raw_int = _get_raw_integrations_settings()
            host = str(raw_int.get("prusaHost") or "").strip()
            if not host:
                self._send_json(HTTPStatus.OK, {"ok": False, "storage_list": [], "error": "PrusaLink not configured"})
                return
            key = str(raw_int.get("prusaApiKey") or "").strip()
            base_url = (host if host.startswith(("http://", "https://")) else f"http://{host}").rstrip("/")
            try:
                import urllib.request as _ur
                req = _ur.Request(f"{base_url}/api/v1/storage", headers={"Accept": "application/json", **({"X-Api-Key": key} if key else {})})
                with _ur.urlopen(req, timeout=4) as sr:
                    jdata = json.loads(sr.read().decode("utf-8", errors="replace") or "{}")
                self._send_json(HTTPStatus.OK, {"ok": True, "storage_list": jdata.get("storage_list") or []})
            except Exception as exc:
                self._send_json(HTTPStatus.OK, {"ok": False, "storage_list": [], "error": str(exc)})
            return

        if path == "/api/v50/prusa/files":
            raw_int = _get_raw_integrations_settings()
            host = str(raw_int.get("prusaHost") or "").strip()
            if not host:
                self._send_json(HTTPStatus.OK, {"ok": False, "children": [], "error": "PrusaLink not configured"})
                return
            key = str(raw_int.get("prusaApiKey") or "").strip()
            base_url = (host if host.startswith(("http://", "https://")) else f"http://{host}").rstrip("/")
            storage = re.sub(r"[^a-zA-Z0-9_-]", "", str((qs.get("storage") or ["usb"])[0]).strip()) or "usb"
            subpath = str((qs.get("path") or [""])[0]).strip().lstrip("/")
            if ".." in subpath:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": "Invalid path"})
                return
            try:
                import urllib.parse as _up, urllib.request as _ur
                encoded_sub = "/".join(_up.quote(seg, safe="") for seg in subpath.split("/") if seg)
                url = f"{base_url}/api/v1/files/{storage}" + (f"/{encoded_sub}" if encoded_sub else "")
                req = _ur.Request(url, headers={"Accept": "application/json", **({"X-Api-Key": key} if key else {})})
                with _ur.urlopen(req, timeout=5) as fr:
                    jdata = json.loads(fr.read().decode("utf-8", errors="replace") or "{}")
                children = jdata.get("children") if isinstance(jdata, dict) else []
                self._send_json(HTTPStatus.OK, {"ok": True, "storage": storage, "path": subpath, "children": children or []})
            except Exception as exc:
                self._send_json(HTTPStatus.OK, {"ok": False, "storage": storage, "path": subpath, "children": [], "error": str(exc)})
            return

        if path == "/api/v35/presence":
            cid = str((qs.get("clientId") or [""])[0]).strip()[:64]
            tab = str((qs.get("tab") or "map")[0]).strip()[:32]
            with _settings_lock:
                saved = _read_settings_file()
            usr = bm_get_session_user(saved, self.headers.get("X-LanMap-Token"))
            now = time.time()
            with _presence_lock:
                if cid:
                    _presence_clients[cid] = {
                        "username": (usr or {}).get("username") or "guest",
                        "displayName": (usr or {}).get("displayName") or "Guest",
                        "tab": tab,
                        "lastSeen": now,
                    }
                stale = [k for k, v in _presence_clients.items() if now - v["lastSeen"] > 45]
                for k in stale:
                    _presence_clients.pop(k, None)
                users_online = list(_presence_clients.values())
            self._send_json(HTTPStatus.OK, {"ok": True, "count": len(users_online), "users": users_online, "lastUpdate": _bm_last_update_event})
            return

        if path == "/api/v35/events":
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Cache-Control", "no-cache")
            self.send_header("Connection", "keep-alive")
            self.end_headers()
            last_ts = _bm_last_update_event.get("ts", 0.0)
            try:
                for _ in range(18):
                    time.sleep(2.5)
                    cur_ev = dict(_bm_last_update_event)
                    if cur_ev.get("ts", 0.0) > last_ts:
                        last_ts = cur_ev["ts"]
                        msg = f"event: topology_updated\ndata: {json.dumps(cur_ev)}\n\n"
                    else:
                        msg = f"event: ping\ndata: {json.dumps({'ts': time.time()})}\n\n"
                    self.wfile.write(msg.encode("utf-8"))
                    self.wfile.flush()
            except Exception:
                pass
            return

        if path == "/api/v31/azure":
            try:
                with _settings_lock:
                    saved = _read_settings_file()
                local_cidrs = []
                try:
                    topo = load_topology()
                    s_meta = (topo.get("meta") or {}).get("subnet")
                    if s_meta:
                        local_cidrs.append(str(s_meta))
                    for net in (topo.get("networks") or []):
                        if isinstance(net, dict) and net.get("cidr"):
                            local_cidrs.append(str(net["cidr"]))
                except Exception:
                    pass
                data = fetch_azure_overview(saved.get("azure") or {}, local_cidrs=local_cidrs)
                self._send_json(HTTPStatus.OK, {"ok": True, **data})
            except Exception as exc:
                self._send_json(HTTPStatus.OK, {"ok": False, "enabled": True, "configured": True, "error": str(exc)})
            return

        if path == "/api/topology":
            try:
                self._send_json(HTTPStatus.OK, load_topology())
            except Exception as exc:
                self._send_json(HTTPStatus.INTERNAL_SERVER_ERROR, {"ok": False, "error": str(exc)})
            return

        if path == "/api/quick-scan":
            self._handle_quick_scan()
            return

        if path == "/api/noc/guest/check":
            qs = parse_qs(urlparse(self.path).query)
            tok = (qs.get("guest") or [self.headers.get("X-Guest-Token") or ""])[0]
            self._send_json(HTTPStatus.OK, {"ok": True, "readOnly": is_valid_guest_token(DATA_DIR, tok)})
            return

        if path == "/api/noc/deep-ports":
            qs = parse_qs(urlparse(self.path).query)
            jid = (qs.get("jobId") or [""])[0]
            job = get_deep_port_scan_status(jid)
            if not job:
                self._send_json(HTTPStatus.NOT_FOUND, {"ok": False, "error": "Scan job not found"})
            else:
                self._send_json(HTTPStatus.OK, {"ok": True, **job})
            return

        if path == "/api/noc/latency":
            qs = parse_qs(urlparse(self.path).query)
            ip_q = (qs.get("ip") or [""])[0]
            self._send_json(HTTPStatus.OK, get_latency_history(DATA_DIR, ip_q))
            return

        if path == "/api/noc/rogue":
            topo = load_topology()
            self._send_json(HTTPStatus.OK, evaluate_rogue_devices(DATA_DIR, topo.get("nodes") or []))
            return

        if path == "/api/noc/maintenance":
            self._send_json(HTTPStatus.OK, {"ok": True, "windows": get_maintenance_windows(DATA_DIR)})
            return

        if path == "/api/noc/incidents":
            qs = parse_qs(urlparse(self.path).query)
            try:
                days = max(1, min(90, int((qs.get("days") or ["30"])[0])))
            except Exception:
                days = 30
            self._send_json(HTTPStatus.OK, get_incidents_and_uptime(DATA_DIR, days=days))
            return

        if path == "/api/noc/ups-mappings":
            self._send_json(HTTPStatus.OK, {"ok": True, "mappings": get_ups_power_mappings(DATA_DIR)})
            return

        if path == "/api/noc/config-backups":
            qs = parse_qs(urlparse(self.path).query)
            nid = (qs.get("nodeId") or [""])[0]
            self._send_json(HTTPStatus.OK, _nocf.list_config_backups(DATA_DIR, nid))
            return

        if path == "/api/noc/saved-views":
            self._send_json(HTTPStatus.OK, {"ok": True, "views": get_saved_views(DATA_DIR)})
            return

        if path == "/api/noc/guest-tokens":
            self._send_json(HTTPStatus.OK, {"ok": True, "tokens": list_guest_tokens(DATA_DIR)})
            return

        if path == "/api/noc/vendor-configs":
            self._send_json(HTTPStatus.OK, {"ok": True, "configs": get_vendor_configs(DATA_DIR)})
            return

        if path == "/api/noc/vendor-live":
            self._send_json(HTTPStatus.OK, get_vendor_live_state(DATA_DIR))
            return

        if path == "/api/noc/syslog":
            self._send_json(HTTPStatus.OK, get_syslog_trap_state(DATA_DIR))
            return

        if path == "/api/noc/trace-path":
            qs = parse_qs(urlparse(self.path).query)
            nid = (qs.get("nodeId") or [""])[0]
            self._send_json(HTTPStatus.OK, trace_node_path(DATA_DIR, load_topology(), nid))
            return

        if path == "/api/noc/dhcp-dns":
            self._send_json(HTTPStatus.OK, analyze_dhcp_and_dns(load_topology()))
            return

        if path == "/api/noc/config-schedules":
            self._send_json(HTTPStatus.OK, {"ok": True, "schedules": get_config_schedules(DATA_DIR)})
            return

        if path == "/api/noc/firmware-eol":
            self._send_json(HTTPStatus.OK, analyze_firmware_eol(DATA_DIR, load_topology()))
            return

        if path == "/topology-data.js":
            try:
                topo = load_topology()
                js = ("window.TOPOLOGY_DATA = " + json.dumps(topo, indent=2, ensure_ascii=False) + ";\n").encode("utf-8")
                self._send_bytes(HTTPStatus.OK, "application/javascript; charset=utf-8", js)
            except Exception as exc:
                self._send_bytes(HTTPStatus.INTERNAL_SERVER_ERROR, "text/plain; charset=utf-8", str(exc).encode("utf-8"))
            return

        if path == "/topology.json":
            try:
                self._send_json(HTTPStatus.OK, load_topology())
            except Exception as exc:
                self._send_json(HTTPStatus.INTERNAL_SERVER_ERROR, {"ok": False, "error": str(exc)})
            return

        rel = "network-map.html" if path in ("/", "") else path.lstrip("/")
        if rel not in STATIC_ASSET_ALLOWLIST:
            self._send_bytes(HTTPStatus.NOT_FOUND, "text/plain; charset=utf-8", b"Not Found")
            return
        candidate = APP_DIR / rel
        target = candidate.resolve()
        app_root = APP_DIR.resolve()
        if candidate.is_symlink() or not target.is_relative_to(app_root) or not target.is_file():
            self._send_bytes(HTTPStatus.NOT_FOUND, "text/plain; charset=utf-8", b"Not Found")
            return

        ctype, _ = mimetypes.guess_type(str(target))
        if not ctype:
            ctype = "application/octet-stream"
        if ctype.startswith(("text/", "application/javascript", "application/json")):
            ctype += "; charset=utf-8"
        raw_bytes = target.read_bytes()
        if rel == "network-map.html":
            bust = f"{APP_VERSION}-{APP_BUILD_SHA}" if APP_BUILD_SHA else APP_VERSION
            raw_bytes = re.sub(
                rb'(<script\s+src="(?:(?:lang|modules/(?:core|map|iot|integrations|automation|security|rmm))/)?lannoc-[^"?]+\.js)(")',
                rf'\1?v={bust}\2'.encode("ascii"),
                raw_bytes,
            )
        self._send_bytes(HTTPStatus.OK, ctype, raw_bytes)

    def do_POST(self) -> None:
        # Some handlers never read their request body. On a keep-alive connection the unread
        # bytes (e.g. "{}") would then be parsed as the start of the next request line
        # ("{}GET / HTTP/1.1" -> 501). Count what the handler consumes and drain the rest.
        try:
            length = max(0, int(self.headers.get("Content-Length") or 0))
        except ValueError:
            length = 0
        counter = _CountingReader(self.rfile)
        self.rfile = counter  # type: ignore[assignment]
        self._json_body_raw = None  # per request: the handler object is reused on keep-alive connections
        try:
            self._do_post_impl()
        finally:
            self.rfile = counter.raw  # type: ignore[assignment]
            remaining = length - counter.count
            if remaining > 0:
                if remaining > _MAX_BODY_DRAIN:
                    self.close_connection = True
                else:
                    try:
                        while remaining > 0:
                            chunk = self.rfile.read(min(65536, remaining))
                            if not chunk:
                                break
                            remaining -= len(chunk)
                    except OSError:
                        self.close_connection = True

    def _do_post_impl(self) -> None:
        global _last_new_macs
        path = urlparse(self.path).path

        # Browsers send Origin on cross-site POSTs. "Simple" POSTs (form or text/plain) skip CORS
        # preflight, so without this check any web page could drive non-admin POST routes.
        if not self._request_origin_allowed():
            self._send_json(HTTPStatus.FORBIDDEN, {"ok": False, "error": "Cross-origin request refused"})
            return

        if self._setup_gate_post(path):
            return
        if (path.startswith("/api/")
                and path not in LOGIN_GATE_EXEMPT_POST_PATHS
                and not path.startswith("/api/v41/flows/webhook/")
                and _is_require_login()
                and not self._post_session_ok()):
            self._send_json(HTTPStatus.UNAUTHORIZED, {"ok": False, "requireLogin": True, "error": "Login required"})
            return
        if (path.startswith("/api/v56/rmm-agent/") and path not in LOGIN_GATE_EXEMPT_POST_PATHS
                and "json" in str(self.headers.get("Content-Type") or "").lower()):
            try:
                pre = self._read_json_body(allow_empty=True)
            except Exception:
                pre = None
            if isinstance(pre, dict):
                ids = [pre.get("agent_id"), pre.get("agentId")] + list(pre.get("agent_ids") or [] if isinstance(pre.get("agent_ids"), list) else [])
                why = self._rmm_agent_scope_refusal([i for i in ids if isinstance(i, str)])
                if why:
                    self._send_json(HTTPStatus.FORBIDDEN, {"ok": False, "error": why})
                    return

        guest_tok = self.headers.get("X-Guest-Token") or (parse_qs(urlparse(self.path).query).get("guest") or [""])[0]
        if guest_tok and is_valid_guest_token(DATA_DIR, guest_tok):
            admin_tok = self.headers.get("X-LanMap-Token")
            if not (admin_tok and _auth.is_valid_token(admin_tok)):
                self._send_json(HTTPStatus.FORBIDDEN, {"ok": False, "readOnly": True, "error": "Read-only guest access"})
                return

        if path in SETTINGS_RBAC_POST_PATHS:
            _rbac_gid = self._rmm_group()
            if _rbac_gid != "ugrp_admins":
                _ok_s, _err_s = check_rmm_permission(DATA_DIR, _rbac_gid, "settings_access")
                if not _ok_s:
                    self._send_json(HTTPStatus.FORBIDDEN, {"ok": False, "error": _err_s or "Settings access denied for this user group."})
                    return

        _rmm_need = RMM_PERMISSION_POST_PATHS.get(path)
        if _rmm_need:
            _ok_r, _err_r = check_rmm_permission(DATA_DIR, self._rmm_group(), _rmm_need)
            if not _ok_r:
                self._send_json(HTTPStatus.FORBIDDEN, {"ok": False, "error": _err_r or "Not permitted for this RMM role."})
                return

        if path in ADMIN_PROTECTED_POST_PATHS:
            token = self.headers.get("X-LanMap-Token")
            auth_hdr = self.headers.get("Authorization") or ""
            bearer = auth_hdr[7:].strip() if auth_hdr.lower().startswith("bearer ") else ""
            api_key = self.headers.get("X-Api-Key") or bearer
            with _settings_lock:
                _bm_cur = _read_settings_file()
            _bm_on = bool((_bm_cur.get("businessMode") or {}).get("enabled", False))
            _bm_usr = bm_get_session_user(_bm_cur, token) if _bm_on else None
            if _is_pin_enabled() or _bm_on:
                if not (_auth.is_valid_token(token) or _auth.is_valid_api_key(api_key) or _bm_usr is not None):
                    self._send_json(HTTPStatus.UNAUTHORIZED, {
                        "ok": False,
                        "locked": True,
                        "error": "Business Mode login or Admin PIN required" if _bm_on else "Admin PIN or API Key required",
                    })
                    return
                if _bm_usr is not None and not (_auth.is_valid_token(token) or _auth.is_valid_api_key(api_key)):
                    perms = set(_bm_usr.get("permissions") or [])
                    req_perm = "users:manage" if path.startswith("/api/v34/business/users") or path.startswith("/api/v34/business/groups") or path.startswith("/api/v34/business/sessions") else ("map:write" if path == "/api/save-topology" else ("devices:power" if path in ("/api/wol", "/api/power-action", "/api/v33/power-cycle") else ("ansible:run" if path.startswith("/api/v30/ansible") else "settings:write")))
                    if req_perm not in perms:
                        self._send_json(HTTPStatus.FORBIDDEN, {"ok": False, "error": f"Missing permission: {req_perm}"})
                        return

        if path in ("/api/v24/nokia/save", "/api/v24/nokia/test", "/api/v24/nokia/sync"):
            try:
                body = self._read_json_body(allow_empty=True) or {}
                with _settings_lock:
                    saved = _read_settings_file()
                    cur_nc = dict(saved.get("nokia") or {}) if isinstance(saved.get("nokia"), dict) else {}
                    if path == "/api/v24/nokia/save":
                        cur_nc["enabled"] = bool(body.get("enabled", True))
                        cur_nc["mode"] = str(body.get("mode") or cur_nc.get("mode") or "nsp").strip().lower()
                        cur_nc["host"] = str(body.get("host") or "").strip()
                        cur_nc["port"] = _parse_port(body.get("port"), 161 if cur_nc["mode"] == "sros" else 443)
                        cur_nc["https"] = body.get("https") is not False
                        cur_nc["verifySsl"] = bool(body.get("verifySsl"))
                        cur_nc["username"] = str(body.get("username") or "").strip()
                        if str(body.get("password") or "").strip():
                            cur_nc["password"] = str(body["password"]).strip()
                        if str(body.get("bearerToken") or "").strip():
                            cur_nc["bearerToken"] = str(body["bearerToken"]).strip()
                        if str(body.get("community") or "").strip():
                            cur_nc["community"] = str(body["community"]).strip()
                        if str(body.get("snmpVersion") or "").strip().lower() in ("v1", "v2c"):
                            cur_nc["snmpVersion"] = str(body["snmpVersion"]).strip().lower()
                        if "timetra" in body:
                            cur_nc["timetra"] = body.get("timetra") is not False
                        if "pollMin" in body:
                            try:
                                cur_nc["pollMin"] = max(0, min(60, int(body.get("pollMin") or 0)))
                            except (TypeError, ValueError):
                                pass
                        if "alertOnChange" in body:
                            cur_nc["alertOnChange"] = body.get("alertOnChange") is not False
                        saved["nokia"] = cur_nc
                        _write_settings_file(saved)
                        self._send_json(HTTPStatus.OK, {"ok": True})
                        return
                cfg = _nokia_cfg_from(cur_nc, body if isinstance(body, dict) else {})
                client = NokiaSwitchClient(cfg)
                if path.endswith("/test"):
                    self._send_json(HTTPStatus.OK, client.test_connection())
                    return
                import_unmatched = bool(body.get("importUnmatched")) if isinstance(body, dict) else False
                now_iso = datetime.datetime.now().astimezone().isoformat(timespec="seconds")
                with _scan_lock:
                    snap = client.fetch_snapshot()
                    topo = load_topology()
                    ar = apply_nokia_snapshot(topo, snap, now_iso, import_unmatched=import_unmatched)
                    meta = topo.setdefault("meta", {})
                    meta["version"] = int(meta.get("version") or 1) + 1
                    save_topology(topo)
                sros_polls = [el.pop("sros") for el in (snap.get("elements") or []) if isinstance(el, dict) and isinstance(el.get("sros"), dict)]
                if sros_polls:
                    ar["sroschanges"] = _nokia_record_sros(saved, sros_polls)
                    for el in snap.get("elements") or []:  # keep the reply small: counts only
                        cnt = next((d.get("counts") for d in sros_polls if d.get("host") == el.get("ip")), None)
                        if cnt:
                            el["srosCounts"] = cnt
                self._send_json(HTTPStatus.OK, {
                    "ok": True,
                    "version": meta["version"],
                    "snapshot": snap,
                    "matched": ar.get("matched", 0),
                    "imported": ar.get("imported", 0),
                    "unmatched": ar.get("unmatched", 0),
                    "unmatchedSample": ar.get("unmatchedSample") or [],
                    "linksCreated": ar.get("linksCreated", 0),
                    "devicesAttached": ar.get("devicesAttached", 0),
                    "neighborsImported": ar.get("neighborsImported", 0),
                    "hostsImported": ar.get("hostsImported", 0),
                    "unknownMacs": ar.get("unknownMacs", 0),
                    "srosChanges": ar.get("sroschanges", 0),
                    "topology": topo,
                })
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v24/containers/config":
            try:
                body = self._read_json_body(allow_empty=True) or {}
                with _settings_lock:
                    saved = _read_settings_file()
                    cc = dict(saved.get("containers") or {}) if isinstance(saved.get("containers"), dict) else {}
                    cc["dockerEnabled"] = bool(body.get("dockerEnabled", True))
                    cc["dockerUrl"] = str(body.get("dockerUrl") or "").strip()
                    cc["k8sEnabled"] = bool(body.get("k8sEnabled", True))
                    cc["k8sUrl"] = str(body.get("k8sUrl") or "").strip()
                    cc["k8sNamespace"] = str(body.get("k8sNamespace") or "").strip()
                    cc["truenasEnabled"] = bool(body.get("truenasEnabled", True))
                    if str(body.get("k8sToken") or "").strip():
                        cc["k8sToken"] = str(body["k8sToken"]).strip()
                    saved["containers"] = cc
                    _write_settings_file(saved)
                self._send_json(HTTPStatus.OK, {"ok": True})
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v24/racks":
            try:
                body = self._read_json_body(allow_empty=True) or {}
                cabs = save_rack_cabinets(DATA_DIR, body.get("cabinets") or [])
                self._send_json(HTTPStatus.OK, {"ok": True, "cabinets": cabs})
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v24/wol-automation":
            try:
                body = self._read_json_body(allow_empty=True) or {}
                saved_wol = save_wol_config(DATA_DIR, body)
                self._send_json(HTTPStatus.OK, {"ok": True, **saved_wol})
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v24/wol-automation/wake-group":
            try:
                body = self._read_json_body(allow_empty=True) or {}
                gid = str(body.get("groupId") or "").strip()
                cfg = load_wol_config(DATA_DIR)
                grp = next((g for g in (cfg.get("groups") or []) if str(g.get("id") or "") == gid), None)
                if not grp:
                    self._send_json(HTTPStatus.NOT_FOUND, {"ok": False, "error": "Power group not found"})
                    return
                topo = load_topology()
                subnet_str = str((topo.get("meta") or {}).get("subnet") or SUBNET_OVERRIDE or "192.168.0.0/24")
                nodes_by_id = {str(n.get("id") or ""): n for n in (topo.get("nodes") or [])}
                macs: list[str] = []
                for m in (grp.get("macs") or []):
                    if m and str(m) not in macs:
                        macs.append(str(m))
                for nid in (grp.get("nodeIds") or []):
                    nd = nodes_by_id.get(str(nid))
                    if nd:
                        for m in (nd.get("macs") or ([nd.get("mac")] if nd.get("mac") else [])):
                            if m and str(m) not in macs:
                                macs.append(str(m))
                sent = 0
                for m in macs:
                    try:
                        send_wol(m, subnet_str)
                        sent += 1
                    except Exception:
                        pass
                self._send_json(HTTPStatus.OK, {"ok": True, "groupId": gid, "sent": sent, "macs": macs})
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v24/perf/mesh-ping":
            try:
                body = self._read_json_body(allow_empty=True) or {}
                topo = load_topology()
                targets = body.get("targets")
                if not isinstance(targets, list) or not targets:
                    targets = []
                    for n in (topo.get("nodes") or []):
                        ips = n.get("ips") or ([n.get("ip")] if n.get("ip") else [])
                        if ips and not is_wan_node(n):
                            targets.append({"id": n.get("id"), "label": n.get("label") or ips[0], "ip": ips[0]})
                results = run_mesh_latency(targets, ping_one, samples=int(body.get("samples") or 3))
                self._send_json(HTTPStatus.OK, {"ok": True, "results": results})
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v24/perf/iperf3":
            try:
                body = self._read_json_body(allow_empty=True) or {}
                res = run_iperf3_test(
                    target_ip=str(body.get("target") or ""),
                    port=int(body.get("port") or 5201),
                    duration=int(body.get("duration") or 5),
                    reverse=bool(body.get("reverse")),
                )
                self._send_json(HTTPStatus.OK, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v25/vpn/config":
            try:
                body = self._read_json_body(allow_empty=True) or {}
                with _settings_lock:
                    saved = _read_settings_file()
                    cur = saved.get("vpnOverlay") if isinstance(saved.get("vpnOverlay"), dict) else {}
                    cur["tailscaleTailnet"] = str(body.get("tailscaleTailnet") or cur.get("tailscaleTailnet") or "").strip()
                    if str(body.get("tailscaleApiKey") or "").strip():
                        cur["tailscaleApiKey"] = str(body.get("tailscaleApiKey")).strip()
                    saved["vpnOverlay"] = cur
                    _write_settings_file(saved)
                self._send_json(HTTPStatus.OK, {"ok": True})
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v25/isp-sla/config":
            try:
                body = self._read_json_body(allow_empty=True) or {}
                with _settings_lock:
                    saved = _read_settings_file()
                    saved["ispSla"] = {
                        "ispName": str(body.get("ispName") or "ISP").strip()[:80],
                        "planDownMbps": max(1.0, float(body.get("planDownMbps") or 1000)),
                        "planUpMbps": max(1.0, float(body.get("planUpMbps") or 100)),
                        "slaTargetPct": min(100.0, max(50.0, float(body.get("slaTargetPct") or 99.5))),
                    }
                    _write_settings_file(saved)
                self._send_json(HTTPStatus.OK, compute_isp_sla(saved, _history.get_payload()))
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v25/netflow/config":
            try:
                body = self._read_json_body(allow_empty=True) or {}
                enabled = bool(body.get("enabled"))
                port = max(1024, min(65535, int(body.get("port") or 2055)))
                with _settings_lock:
                    saved = _read_settings_file()
                    saved["netflow"] = {"enabled": enabled, "port": port}
                    _write_settings_file(saved)
                if enabled:
                    res = _netflow.start(port=port)
                else:
                    _netflow.stop()
                    res = {"ok": True, "running": False, "port": port}
                self._send_json(HTTPStatus.OK, {**res, "collector": _netflow.status()})
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v25/runbook":
            try:
                body = self._read_json_body(allow_empty=True) or {}
                nid = str(body.get("nodeId") or "").strip()
                if not nid:
                    raise ValueError("nodeId is required")
                with _scan_lock:
                    topo = load_topology()
                    target = next((n for n in (topo.get("nodes") or []) if isinstance(n, dict) and n.get("id") == nid), None)
                    if not target:
                        self._send_json(HTTPStatus.NOT_FOUND, {"ok": False, "error": f"Device not found: {nid}"})
                        return
                    if "runbook" in body:
                        target["runbook"] = str(body.get("runbook") or "")[:8000]
                    if "layer1" in body and isinstance(body["layer1"], dict):
                        l1 = body["layer1"]
                        target["layer1"] = {
                            "cableType": str(l1.get("cableType") or "")[:40],
                            "cableColor": str(l1.get("cableColor") or "")[:30],
                            "cableLength": str(l1.get("cableLength") or "")[:24],
                            "wallJack": str(l1.get("wallJack") or "")[:40],
                            "patchPort": str(l1.get("patchPort") or "")[:40],
                        }
                    save_topology(topo)
                self._send_json(HTTPStatus.OK, {"ok": True, "node": target})
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v26/bundle/import":
            try:
                body = self._read_json_body(allow_empty=False) or {}
                topo, settings_obj, racks, wol = validate_and_extract_bundle(body)
                if topo is not None:
                    with _scan_lock:
                        save_topology(topo)
                if settings_obj is not None:
                    with _settings_lock:
                        cur = _read_settings_file()
                        # Preserve existing secrets if imported bundle stripped them
                        for k, v in settings_obj.items():
                            if isinstance(v, dict) and isinstance(cur.get(k), dict):
                                merged = dict(cur[k])
                                for sk, sv in v.items():
                                    if sv != "" or sk not in merged:
                                        merged[sk] = sv
                                cur[k] = merged
                            else:
                                cur[k] = v
                        _write_settings_file(cur)
                        _apply_runtime_settings_locked(cur)
                if racks is not None:
                    (DATA_DIR / "racks.json").write_text(json.dumps(racks, indent=2), encoding="utf-8")
                if wol is not None:
                    (DATA_DIR / "wol-automation.json").write_text(json.dumps(wol, indent=2), encoding="utf-8")
                self._send_json(HTTPStatus.OK, {"ok": True, "restoredTopology": topo is not None, "restoredSettings": settings_obj is not None})
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v28/dns-blocker/config":
            try:
                body = self._read_json_body(allow_empty=False) or {}
                prov = str(body.get("provider") or "none").strip().lower()
                if prov not in ("none", "adguard", "pihole"):
                    raise ValueError("Invalid provider (expected none, adguard, or pihole)")
                with _settings_lock:
                    cur = _read_settings_file()
                    cur["dnsBlockerProvider"] = prov
                    cur["dnsBlockerUrl"] = str(body.get("url") or "").strip()[:240]
                    cur["dnsBlockerUser"] = str(body.get("user") or "").strip()[:120]
                    sec = str(body.get("secret") or "")
                    if sec or prov == "none":
                        cur["dnsBlockerSecret"] = sec[:256]
                    dg_old = cur.get("dnsGuard") if isinstance(cur.get("dnsGuard"), dict) else {}
                    if prov != "none" and not cur.get("dnsBlockerSecret") and dg_old.get("token"):
                        # Carry the token over from the old Pi-hole / AdGuard card (merged into this one).
                        tok = str(dg_old["token"])
                        if prov == "adguard" and ":" in tok:
                            u, p = tok.split(":", 1)
                            cur["dnsBlockerUser"] = cur.get("dnsBlockerUser") or u
                            cur["dnsBlockerSecret"] = p
                        else:
                            cur["dnsBlockerSecret"] = tok
                    _write_settings_file(cur)
                res = fetch_dns_blocker_stats(cur, force=True) if prov != "none" else {"ok": True, "configured": False, "provider": "none"}
                self._send_json(HTTPStatus.OK, {"ok": True, "stats": res})
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v28/incidents":
            try:
                body = self._read_json_body(allow_empty=False) or {}
                rec = save_incident(DATA_DIR, body)
                self._send_json(HTTPStatus.OK, {"ok": True, "incident": rec})
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v28/incidents/delete":
            try:
                body = self._read_json_body(allow_empty=False) or {}
                inc_id = str(body.get("id") or "").strip()
                deleted = delete_incident(DATA_DIR, inc_id)
                self._send_json(HTTPStatus.OK, {"ok": True, "deleted": deleted})
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v29/annotations":
            try:
                body = self._read_json_body(allow_empty=False) or {}
                items = save_annotations(DATA_DIR, body.get("annotations") or [])
                self._send_json(HTTPStatus.OK, {"ok": True, "annotations": items})
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v29/port-baseline":
            try:
                topo = load_topology()
                snap = save_port_baseline(DATA_DIR, topo)
                self._send_json(HTTPStatus.OK, {"ok": True, "baseline": snap})
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v29/profiles":
            try:
                body = self._read_json_body(allow_empty=False) or {}
                profs = save_profiles(DATA_DIR, body.get("profiles") or [])
                self._send_json(HTTPStatus.OK, {"ok": True, "profiles": profs})
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v30/ansible/playbooks":
            try:
                body = self._read_json_body(allow_empty=False) or {}
                res = save_playbook(DATA_DIR, str(body.get("name") or ""), str(body.get("content") or ""))
                self._send_json(HTTPStatus.OK, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v30/ansible/run":
            try:
                body = self._read_json_body(allow_empty=False) or {}
                topo = load_topology()
                res = run_playbook_async(
                    DATA_DIR,
                    topo,
                    str(body.get("playbook") or ""),
                    str(body.get("limit") or ""),
                    bool(body.get("check", False)),
                )
                self._send_json(HTTPStatus.OK, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v30/ansible/adhoc":
            try:
                body = self._read_json_body(allow_empty=False) or {}
                res = run_adhoc_action(
                    str(body.get("ip") or ""),
                    str(body.get("action") or "ping"),
                    str(body.get("user") or ""),
                    int(body.get("port") or 22),
                )
                self._send_json(HTTPStatus.OK, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v30/ansible/node-vars":
            try:
                body = self._read_json_body(allow_empty=False) or {}
                nid = str(body.get("nodeId") or "").strip()
                if not nid:
                    raise ValueError("nodeId is required")
                with _scan_lock:
                    topo = load_topology()
                    target = next((n for n in (topo.get("nodes") or []) if isinstance(n, dict) and n.get("id") == nid), None)
                    if not target:
                        raise ValueError("Device not found")
                    target["ansible"] = {
                        "user": str(body.get("user") or "").strip()[:64],
                        "port": max(1, min(65535, int(body.get("port") or 22))),
                        "connection": str(body.get("connection") or "ssh").strip().lower(),
                        "groups": str(body.get("groups") or "").strip()[:200],
                    }
                    save_topology(topo)
                self._send_json(HTTPStatus.OK, {"ok": True, "ansible": target["ansible"]})
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v30/ansible/bridge/config":
            try:
                body = self._read_json_body(allow_empty=False) or {}
                prov = str(body.get("provider") or "none").strip().lower()
                if prov not in ("none", "semaphore", "awx"):
                    raise ValueError("Invalid provider (expected none, semaphore, or awx)")
                with _settings_lock:
                    cur = _read_settings_file()
                    prev = cur.get("ansibleBridge") if isinstance(cur.get("ansibleBridge"), dict) else {}
                    tok = str(body.get("token") or "").strip()
                    cur["ansibleBridge"] = {
                        "provider": prov,
                        "url": str(body.get("url") or "").strip()[:240],
                        "projectId": str(body.get("projectId") or "1").strip()[:32],
                        "token": tok if (tok or prov == "none") else str(prev.get("token") or ""),
                    }
                    _write_settings_file(cur)
                st = fetch_bridge_status(cur) if prov != "none" else {"ok": True, "configured": False, "provider": "none"}
                self._send_json(HTTPStatus.OK, {"ok": True, "bridge": st})
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v30/ansible/bridge/trigger":
            try:
                body = self._read_json_body(allow_empty=False) or {}
                with _settings_lock:
                    saved = _read_settings_file()
                res = trigger_bridge_template(saved, body.get("templateId"))
                self._send_json(HTTPStatus.OK, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v30/rmm/config":
            try:
                body = self._read_json_body(allow_empty=False) or {}
                with _settings_lock:
                    cur = _read_settings_file()
                    if isinstance(body.get("syncro"), dict):
                        s = body["syncro"]
                        prev = cur.get("syncroMsp") if isinstance(cur.get("syncroMsp"), dict) else {}
                        ak = str(s.get("apiKey") or "").strip()
                        cur["syncroMsp"] = {
                            "url": str(s.get("url") or "").strip()[:240],
                            "apiKey": ak if (ak or not s.get("url")) else str(prev.get("apiKey") or ""),
                        }
                    if isinstance(body.get("datto"), dict):
                        d = body["datto"]
                        prev = cur.get("dattoRmm") if isinstance(cur.get("dattoRmm"), dict) else {}
                        ak = str(d.get("apiKey") or "").strip()
                        asec = str(d.get("apiSecret") or "").strip()
                        cur["dattoRmm"] = {
                            "url": str(d.get("url") or "").strip()[:240],
                            "apiKey": ak if (ak or not d.get("url")) else str(prev.get("apiKey") or ""),
                            "apiSecret": asec if (asec or not d.get("url")) else str(prev.get("apiSecret") or ""),
                        }
                    _write_settings_file(cur)
                self._send_json(HTTPStatus.OK, {
                    "ok": True,
                    "syncro": fetch_syncro_msp(cur),
                    "datto": fetch_datto_rmm(cur),
                })
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v31/azure/config":
            try:
                body = self._read_json_body(allow_empty=False) or {}
                with _settings_lock:
                    cur = _read_settings_file()
                    pub = save_azure_config(cur, body)
                    _write_settings_file(cur)
                self._send_json(HTTPStatus.OK, {"ok": True, "config": pub})
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v31/azure/test":
            try:
                body = self._read_json_body(allow_empty=True) or {}
                with _settings_lock:
                    cur = _read_settings_file()
                saved_az = dict(cur.get("azure") or {})
                merged = {
                    "tenantId": str(body.get("tenantId") or saved_az.get("tenantId") or "").strip(),
                    "clientId": str(body.get("clientId") or saved_az.get("clientId") or "").strip(),
                    "clientSecret": str(body.get("clientSecret") or saved_az.get("clientSecret") or "").strip(),
                    "subscriptionId": str(body.get("subscriptionId") or saved_az.get("subscriptionId") or "").strip(),
                }
                res = test_azure_connection(merged)
                self._send_json(HTTPStatus.OK, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v32/fiber/config":
            try:
                body = self._read_json_body(allow_empty=False) or {}
                with _settings_lock:
                    cur = _read_settings_file()
                    pub = save_fiber_config(cur, body)
                    _write_settings_file(cur)
                self._send_json(HTTPStatus.OK, {"ok": True, "config": pub})
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v32/fiber/test":
            try:
                body = self._read_json_body(allow_empty=True) or {}
                with _settings_lock:
                    cur = _read_settings_file()
                saved_f = dict(cur.get("fiberOnt") or {})
                merged = {
                    "model": str(body.get("model") or saved_f.get("model") or "auto").strip(),
                    "host": str(body.get("host") or saved_f.get("host") or "").strip(),
                    "port": body.get("port") or saved_f.get("port") or 80,
                    "https": bool(body.get("https") if "https" in body else saved_f.get("https", False)),
                    "user": str(body.get("user") or saved_f.get("user") or "admin").strip(),
                    "password": str(body.get("password") or saved_f.get("password") or "").strip(),
                    "snmpCommunity": str(body.get("snmpCommunity") or saved_f.get("snmpCommunity") or "public").strip(),
                }
                res = probe_fiber_ont(merged)
                self._send_json(HTTPStatus.OK, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v33/cloud/config":
            try:
                body = self._read_json_body(allow_empty=False) or {}
                with _settings_lock:
                    cur = _read_settings_file()
                    pub = save_cloud_config(cur, body)
                    _write_settings_file(cur)
                self._send_json(HTTPStatus.OK, {"ok": True, "config": pub})
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v33/power-cycle":
            try:
                body = self._read_json_body(allow_empty=False) or {}
                with _settings_lock:
                    cur = _read_settings_file()
                res = power_cycle_plug(cur, body)
                self._send_json(HTTPStatus.OK, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v34/business/config":
            try:
                body = self._read_json_body(allow_empty=False) or {}
                with _settings_lock:
                    cur = _read_settings_file()
                    pub = save_business_config(cur, body)
                    _write_settings_file(cur)
                self._send_json(HTTPStatus.OK, {"ok": True, "config": pub})
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v34/business/test":
            try:
                body = self._read_json_body(allow_empty=True) or {}
                with _settings_lock:
                    cur = _read_settings_file()
                dsn = str(body.get("dsn") or (cur.get("businessMode") or {}).get("dsn") or "").strip()
                self._send_json(HTTPStatus.OK, bm_test_pg(dsn))
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v34/business/migrate":
            try:
                body = self._read_json_body(allow_empty=True) or {}
                with _settings_lock:
                    cur = _read_settings_file()
                topo = load_topology()
                res = bm_migrate_json_to_pg(cur, topo, override_dsn=str(body.get("dsn") or ""))
                self._send_json(HTTPStatus.OK, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v34/business/login":
            try:
                body = self._read_json_body(allow_empty=False) or {}
                uname = str(body.get("username") or "")
                totp_code = str(body.get("totpCode") or "").strip()
                with _settings_lock:
                    cur = _read_settings_file()
                res = bm_login_user(
                    cur,
                    uname,
                    str(body.get("password") or ""),
                    ip_addr=self.client_address[0] if self.client_address else "",
                    user_agent=str(self.headers.get("User-Agent") or ""),
                )
                if is_user_totp_enabled(cur, uname):
                    if not totp_code:
                        bm_logout_session(cur, res.get("token"))
                        self._send_json(HTTPStatus.UNAUTHORIZED, {"ok": False, "requiresTotp": True, "error": "2FA code required"})
                        return
                    if not verify_user_totp_login(cur, uname, totp_code):
                        bm_logout_session(cur, res.get("token"))
                        self._send_json(HTTPStatus.UNAUTHORIZED, {"ok": False, "requiresTotp": True, "error": "Invalid 2FA code"})
                        return
                self._send_json(HTTPStatus.OK, res)
            except Exception as exc:
                self._send_json(HTTPStatus.UNAUTHORIZED, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v34/business/logout":
            try:
                with _settings_lock:
                    cur = _read_settings_file()
                bm_logout_session(cur, self.headers.get("X-LanMap-Token"))
                self._send_json(HTTPStatus.OK, {"ok": True})
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v34/business/users":
            try:
                body = self._read_json_body(allow_empty=False) or {}
                with _settings_lock:
                    cur = _read_settings_file()
                usr = bm_get_session_user(cur, self.headers.get("X-LanMap-Token"))
                self._send_json(HTTPStatus.OK, bm_upsert_user(cur, body, actor=(usr or {}).get("username", "admin")))
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v34/business/users/delete":
            try:
                body = self._read_json_body(allow_empty=False) or {}
                with _settings_lock:
                    cur = _read_settings_file()
                usr = bm_get_session_user(cur, self.headers.get("X-LanMap-Token"))
                bm_delete_user(cur, int(body.get("id") or 0), actor=(usr or {}).get("username", "admin"))
                self._send_json(HTTPStatus.OK, {"ok": True})
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v34/business/groups":
            try:
                body = self._read_json_body(allow_empty=False) or {}
                with _settings_lock:
                    cur = _read_settings_file()
                usr = bm_get_session_user(cur, self.headers.get("X-LanMap-Token"))
                self._send_json(HTTPStatus.OK, bm_upsert_group(cur, body, actor=(usr or {}).get("username", "admin")))
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v34/business/sessions/revoke":
            try:
                body = self._read_json_body(allow_empty=False) or {}
                with _settings_lock:
                    cur = _read_settings_file()
                usr = bm_get_session_user(cur, self.headers.get("X-LanMap-Token"))
                bm_revoke_session_prefix(cur, str(body.get("tokenPrefix") or ""), actor=(usr or {}).get("username", "admin"))
                self._send_json(HTTPStatus.OK, {"ok": True})
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v34/business/prefs":
            try:
                body = self._read_json_body(allow_empty=False) or {}
                with _settings_lock:
                    cur = _read_settings_file()
                usr = bm_get_session_user(cur, self.headers.get("X-LanMap-Token"))
                if not usr:
                    self._send_json(HTTPStatus.UNAUTHORIZED, {"ok": False, "error": "Business Mode login required"})
                    return
                clean, bad = clean_user_prefs(body)
                if bad:
                    self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": "Invalid value for: " + ", ".join(bad)})
                    return
                bm_save_user_prefs(cur, usr["id"], clean)
                self._send_json(HTTPStatus.OK, {"ok": True, "prefs": clean})
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v35/oidc/config":
            try:
                body = self._read_json_body(allow_empty=False) or {}
                with _settings_lock:
                    cur = _read_settings_file()
                    pub = save_oidc_config(cur, body)
                    _write_settings_file(cur)
                self._send_json(HTTPStatus.OK, {"ok": True, "config": pub})
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v35/vpn-mesh/config":
            try:
                body = self._read_json_body(allow_empty=False) or {}
                with _settings_lock:
                    cur = _read_settings_file()
                    pub = save_vpn_mesh_config(cur, body)
                    _write_settings_file(cur)
                self._send_json(HTTPStatus.OK, {"ok": True, "config": pub})
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v36/git-backup/config":
            try:
                body = self._read_json_body(allow_empty=False) or {}
                with _settings_lock:
                    cur = _read_settings_file()
                    pub = save_git_backup_config(cur, body)
                    _write_settings_file(cur)
                self._send_json(HTTPStatus.OK, {"ok": True, "config": pub})
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v36/git-backup/test":
            try:
                body = self._read_json_body(allow_empty=True) or {}
                with _settings_lock:
                    cur = _read_settings_file()
                res = test_git_backup(cur, body if isinstance(body, dict) else None)
                self._send_json(HTTPStatus.OK, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v36/git-backup/push":
            try:
                body = self._read_json_body(allow_empty=True) or {}
                reason = str(body.get("reason") or "Manual backup") if isinstance(body, dict) else "Manual backup"
                with _settings_lock:
                    cur = _read_settings_file()
                res = push_git_backup(cur, load_topology(), DATA_DIR, reason=reason)
                with _settings_lock:
                    _write_settings_file(cur)
                res["config"] = get_git_backup_config(cur)
                self._send_json(HTTPStatus.OK, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v36/git-backup/diff":
            try:
                body = self._read_json_body(allow_empty=False) or {}
                sha = str(body.get("sha") or "").strip()
                with _settings_lock:
                    cur = _read_settings_file()
                res = diff_git_backup_commit(cur, load_topology(), sha)
                self._send_json(HTTPStatus.OK, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v36/git-backup/restore":
            try:
                body = self._read_json_body(allow_empty=False) or {}
                sha = str(body.get("sha") or "").strip()
                with _settings_lock:
                    cur = _read_settings_file()
                old_topo = fetch_git_topology_at_sha(cur, sha)
                try:
                    _backups.create_snapshot(load_topology(), reason=f"pre-git-restore-{sha[:8]}")
                except Exception:
                    pass
                save_topology(old_topo)
                self._send_json(HTTPStatus.OK, {"ok": True, "sha": sha, "nodes": len(old_topo.get("nodes") or [])})
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v37/gcp/config":
            try:
                body = self._read_json_body(allow_empty=False) or {}
                with _settings_lock:
                    cur = _read_settings_file()
                    pub = save_gcp_config(cur, body)
                    _write_settings_file(cur)
                self._send_json(HTTPStatus.OK, {"ok": True, "config": pub})
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v37/gcp/test":
            try:
                body = self._read_json_body(allow_empty=True) or {}
                with _settings_lock:
                    cur = _read_settings_file()
                res = fetch_gcp_overview(cur, load_topology(), body if isinstance(body, dict) else None)
                self._send_json(HTTPStatus.OK, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v37/totp/setup":
            try:
                body = self._read_json_body(allow_empty=True) or {}
                with _settings_lock:
                    cur = _read_settings_file()
                    usr = bm_get_session_user(cur, self.headers.get("X-LanMap-Token"))
                    uname = str(body.get("username") or (usr or {}).get("username") or "admin").strip()
                    res = setup_user_totp(cur, uname)
                    _write_settings_file(cur)
                self._send_json(HTTPStatus.OK, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v37/totp/enable":
            try:
                body = self._read_json_body(allow_empty=False) or {}
                with _settings_lock:
                    cur = _read_settings_file()
                    usr = bm_get_session_user(cur, self.headers.get("X-LanMap-Token"))
                    uname = str(body.get("username") or (usr or {}).get("username") or "admin").strip()
                    res = enable_user_totp(cur, uname, str(body.get("code") or ""))
                    _write_settings_file(cur)
                self._send_json(HTTPStatus.OK, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v37/totp/disable":
            try:
                body = self._read_json_body(allow_empty=True) or {}
                with _settings_lock:
                    cur = _read_settings_file()
                    usr = bm_get_session_user(cur, self.headers.get("X-LanMap-Token"))
                    uname = str(body.get("username") or (usr or {}).get("username") or "admin").strip()
                    res = disable_user_totp(cur, uname)
                    _write_settings_file(cur)
                self._send_json(HTTPStatus.OK, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v37/quick-action":
            try:
                body = self._read_json_body(allow_empty=False) or {}
                target = str(body.get("target") or "").strip().lower()
                action = str(body.get("action") or "").strip().lower()
                if target == "docker":
                    res = run_docker_quick_action(
                        str(body.get("container") or ""),
                        action,
                        host=str(body.get("host") or ""),
                        port=int(body.get("port") or 2375),
                    )
                elif target == "proxmox":
                    with _settings_lock:
                        cur = _read_settings_file()
                    res = run_proxmox_quick_action(
                        cur,
                        str(body.get("node") or ""),
                        str(body.get("vmtype") or "qemu"),
                        body.get("vmid") or "",
                        action,
                        override=body.get("override") if isinstance(body.get("override"), dict) else None,
                    )
                else:
                    raise ValueError("target must be docker or proxmox")
                self._send_json(HTTPStatus.OK, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v37/security/require-login":
            try:
                body = self._read_json_body(allow_empty=False) or {}
                want = bool(body.get("requireLogin"))
                with _settings_lock:
                    cur = _read_settings_file()
                    sec = cur.setdefault("security", {})
                    if not isinstance(sec, dict):
                        sec = {}
                        cur["security"] = sec
                    bm_en = bool((cur.get("businessMode") or {}).get("enabled"))
                    oidc = cur.get("oidc") if isinstance(cur.get("oidc"), dict) else {}
                    oidc_en = bool(oidc.get("enabled") and oidc.get("issuerUrl") and oidc.get("clientId"))
                    pin_en = bool(sec.get("pinHash"))
                    if want and not (bm_en or oidc_en or pin_en):
                        raise ValueError("Enable Business Mode, OIDC/SSO, or set an Admin PIN before requiring login")
                    sec["requireLogin"] = want
                    _write_settings_file(cur)
                    _security_settings["requireLogin"] = want  # take effect now, not after restart
                self._send_json(HTTPStatus.OK, {"ok": True, "requireLogin": want})
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v38/agent/report":
            try:
                api_key = self.headers.get("X-Api-Key") or ""
                if not api_key and str(self.headers.get("Authorization") or "").startswith("Bearer "):
                    api_key = str(self.headers.get("Authorization"))[7:].strip()
                tok = self.headers.get("X-LanMap-Token") or ""
                with _settings_lock:
                    cur = _read_settings_file()
                authed = _auth.is_valid_token(tok) or (bm_get_session_user(cur, tok) is not None)
                if not authed and api_key:
                    try:
                        authed = bool(_auth.is_valid_api_key(api_key))
                    except Exception:
                        authed = False
                if not authed:
                    self._send_json(HTTPStatus.UNAUTHORIZED, {"ok": False, "error": "Valid X-Api-Key or session required"})
                    return
                body = self._read_json_body(allow_empty=False) or {}
                topo = load_topology()
                src_ip = self.client_address[0] if self.client_address else ""
                res = ingest_agent_report(body, topo, ip_addr=src_ip)
                if res.get("added") or res.get("updated"):
                    save_topology(topo)
                self._send_json(HTTPStatus.OK, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v38/alerts/routing":
            try:
                body = self._read_json_body(allow_empty=False) or {}
                with _settings_lock:
                    cur = _read_settings_file()
                    pub = save_alert_routing_config(cur, body)
                    _write_settings_file(cur)
                self._send_json(HTTPStatus.OK, {"ok": True, "config": pub})
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v38/alerts/test-channel":
            try:
                body = self._read_json_body(allow_empty=True) or {}
                with _settings_lock:
                    cur = _read_settings_file()
                res = send_routed_alert(
                    cur,
                    "Z9 Control Center Test Alert",
                    "Test notification from Z9 Control Center v3.8 Alert Routing.",
                    severity="info",
                    override=body if isinstance(body, dict) else None,
                )
                self._send_json(HTTPStatus.OK, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v38/ipam/import-csv":
            try:
                body = self._read_json_body(allow_empty=False) or {}
                topo = load_topology()
                res = import_netbox_csv(str(body.get("csv") or ""), topo)
                if not res.get("ok"):
                    self._send_json(HTTPStatus.BAD_REQUEST, res)
                    return
                if res.get("added") or res.get("updated"):
                    save_topology(topo)
                self._send_json(HTTPStatus.OK, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v38/fw/config":
            try:
                body = self._read_json_body(allow_empty=False) or {}
                with _settings_lock:
                    cur = _read_settings_file()
                    pub = save_fw_config(cur, body)
                    _write_settings_file(cur)
                self._send_json(HTTPStatus.OK, {"ok": True, "config": pub})
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v38/fw/test":
            try:
                body = self._read_json_body(allow_empty=True) or {}
                with _settings_lock:
                    cur = _read_settings_file()
                res = fetch_fw_status(cur, body if isinstance(body, dict) else None)
                self._send_json(HTTPStatus.OK, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v39/lldp/apply":
            try:
                body = self._read_json_body(allow_empty=False) or {}
                topo = load_topology()
                res = apply_discovered_links(topo, body.get("links") or [])
                if res.get("added"):
                    save_topology(topo)
                self._send_json(HTTPStatus.OK, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v39/status-page/config":
            try:
                body = self._read_json_body(allow_empty=False) or {}
                with _settings_lock:
                    cur = _read_settings_file()
                    pub = save_status_page_config(cur, body)
                    _write_settings_file(cur)
                self._send_json(HTTPStatus.OK, {"ok": True, "config": pub})
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v39/config-snapshot":
            try:
                body = self._read_json_body(allow_empty=False) or {}
                res = save_manual_config_snapshot(DATA_DIR, str(body.get("deviceId") or ""), str(body.get("config") or ""))
                self._send_json(HTTPStatus.OK, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v39/update/config":
            try:
                body = self._read_json_body(allow_empty=False) or {}
                with _settings_lock:
                    cur = _read_settings_file()
                    pub = save_update_config(cur, body)
                    _write_settings_file(cur)
                self._send_json(HTTPStatus.OK, {"ok": True, "config": pub})
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v39/update/apply":
            try:
                self._read_json_body(allow_empty=True)
                with _settings_lock:
                    cur = _read_settings_file()
                def _safety_bak() -> None:
                    _backups.create_backup(load_topology(), label=f"pre-self-update-{APP_VERSION}")
                res = perform_self_update(cur, APP_DIR, APP_VERSION, backup_fn=_safety_bak)
                self._send_json(HTTPStatus.OK, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v40/cidr/plan":
            try:
                body = self._read_json_body(allow_empty=False) or {}
                res = plan_cidr_subnets(str(body.get("supernet") or "10.10.0.0/22"), int(body.get("newPrefix") or 24))
                self._send_json(HTTPStatus.OK, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v40/dns-studio":
            try:
                body = self._read_json_body(allow_empty=False) or {}
                res = run_split_dns_check(str(body.get("domain") or ""))
                self._send_json(HTTPStatus.OK, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v40/maintenance":
            try:
                body = self._read_json_body(allow_empty=False) or {}
                with _settings_lock:
                    cur = _read_settings_file()
                    item = add_maintenance_window(cur, body)
                    _write_settings_file(cur)
                self._send_json(HTTPStatus.OK, {"ok": True, "item": item, "windows": _v40f.list_maintenance_windows(cur)})
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v40/maintenance/delete":
            try:
                body = self._read_json_body(allow_empty=False) or {}
                with _settings_lock:
                    cur = _read_settings_file()
                    wins = _v40f.delete_maintenance_window(cur, str(body.get("id") or ""))
                    _write_settings_file(cur)
                self._send_json(HTTPStatus.OK, {"ok": True, "windows": wins})
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v40/assets/save":
            try:
                body = self._read_json_body(allow_empty=False) or {}
                topo = load_topology()
                res = update_node_asset(topo, body)
                save_topology(topo)
                self._send_json(HTTPStatus.OK, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v40/self-heal":
            try:
                body = self._read_json_body(allow_empty=False) or {}
                with _settings_lock:
                    cur = _read_settings_file()
                    rule = save_self_heal_rule(cur, body)
                    _write_settings_file(cur)
                self._send_json(HTTPStatus.OK, {"ok": True, "rule": rule, "rules": list_self_heal_rules(cur)})
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v40/self-heal/delete":
            try:
                body = self._read_json_body(allow_empty=False) or {}
                with _settings_lock:
                    cur = _read_settings_file()
                    rules = delete_self_heal_rule(cur, str(body.get("id") or ""))
                    _write_settings_file(cur)
                self._send_json(HTTPStatus.OK, {"ok": True, "rules": rules})
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v40/self-heal/run":
            try:
                body = self._read_json_body(allow_empty=False) or {}
                with _settings_lock:
                    cur = _read_settings_file()
                    topo = load_topology()
                    res = execute_self_heal_rule(cur, topo, DATA_DIR, str(body.get("id") or ""))
                    _write_settings_file(cur)
                self._send_json(HTTPStatus.OK, {**res, "rules": list_self_heal_rules(cur)})
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v41/ssh-keys/generate":
            try:
                body = self._read_json_body(allow_empty=False) or {}
                meta = generate_ssh_key(DATA_DIR, str(body.get("name") or ""))
                self._send_json(HTTPStatus.OK, {"ok": True, "key": meta, "keys": list_ssh_keys(DATA_DIR)})
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v41/ssh-keys/import":
            try:
                body = self._read_json_body(allow_empty=False) or {}
                meta = import_ssh_key(DATA_DIR, str(body.get("name") or ""), str(body.get("privateKey") or ""), str(body.get("publicKey") or ""))
                self._send_json(HTTPStatus.OK, {"ok": True, "key": meta, "keys": list_ssh_keys(DATA_DIR)})
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v41/ssh-keys/delete":
            try:
                body = self._read_json_body(allow_empty=False) or {}
                keys = delete_ssh_key(DATA_DIR, str(body.get("id") or ""))
                self._send_json(HTTPStatus.OK, {"ok": True, "keys": keys})
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v41/console/run":
            try:
                body = self._read_json_body(allow_empty=False) or {}
                res = run_remote_script(
                    DATA_DIR,
                    host=str(body.get("host") or ""),
                    script=str(body.get("script") or ""),
                    mode=str(body.get("mode") or "bash_ssh"),
                    user=str(body.get("user") or "root"),
                    port=int(body.get("port") or 22),
                    key_id=str(body.get("keyId") or ""),
                    timeout=int(body.get("timeout") or 25),
                )
                self._send_json(HTTPStatus.OK, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v41/scripts":
            try:
                body = self._read_json_body(allow_empty=False) or {}
                with _settings_lock:
                    cur = _read_settings_file()
                    item = save_console_script(cur, body)
                    _write_settings_file(cur)
                self._send_json(HTTPStatus.OK, {"ok": True, "script": item, "scripts": list_saved_scripts(cur)})
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v41/scripts/delete":
            try:
                body = self._read_json_body(allow_empty=False) or {}
                with _settings_lock:
                    cur = _read_settings_file()
                    arr = delete_console_script(cur, str(body.get("id") or ""))
                    _write_settings_file(cur)
                self._send_json(HTTPStatus.OK, {"ok": True, "scripts": arr})
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v41/flows":
            try:
                body = self._read_json_body(allow_empty=False) or {}
                with _settings_lock:
                    cur = _read_settings_file()
                    fl = save_flow(cur, body)
                    _write_settings_file(cur)
                self._send_json(HTTPStatus.OK, {"ok": True, "flow": fl, "flows": list_flows(cur)})
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v41/flows/delete":
            try:
                body = self._read_json_body(allow_empty=False) or {}
                with _settings_lock:
                    cur = _read_settings_file()
                    flows = delete_flow(cur, str(body.get("id") or ""))
                    _write_settings_file(cur)
                self._send_json(HTTPStatus.OK, {"ok": True, "flows": flows})
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v41/flows/run":
            try:
                body = self._read_json_body(allow_empty=False) or {}
                with _settings_lock:
                    cur = _read_settings_file()
                topo = load_topology()
                res = execute_flow(cur, topo, DATA_DIR, str(body.get("id") or ""), dry_run=bool(body.get("dryRun", True)))
                self._send_json(HTTPStatus.OK, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v41/wol/send":
            try:
                body = self._read_json_body(allow_empty=False) or {}
                res = send_wol_magic_packet(str(body.get("mac") or ""), str(body.get("broadcast") or "255.255.255.255"), int(body.get("port") or 9))
                self._send_json(HTTPStatus.OK, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v41/boot-seq":
            try:
                body = self._read_json_body(allow_empty=False) or {}
                with _settings_lock:
                    cur = _read_settings_file()
                    seq = save_boot_sequence(cur, body)
                    _write_settings_file(cur)
                self._send_json(HTTPStatus.OK, {"ok": True, "sequence": seq, "sequences": list_boot_sequences(cur)})
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v41/boot-seq/delete":
            try:
                body = self._read_json_body(allow_empty=False) or {}
                with _settings_lock:
                    cur = _read_settings_file()
                    seqs = delete_boot_sequence(cur, str(body.get("id") or ""))
                    _write_settings_file(cur)
                self._send_json(HTTPStatus.OK, {"ok": True, "sequences": seqs})
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v41/boot-seq/run":
            try:
                body = self._read_json_body(allow_empty=False) or {}
                with _settings_lock:
                    cur = _read_settings_file()
                res = run_boot_sequence(cur, str(body.get("id") or ""))
                self._send_json(HTTPStatus.OK, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path in ("/api/v41/power-cost/rate", "/api/v41/power/cost"):
            try:
                body = self._read_json_body(allow_empty=False) or {}
                raw_r = body.get("rateEurKwh") if body.get("rateEurKwh") is not None else body.get("rate")
                with _settings_lock:
                    cur = _read_settings_file()
                    rate = max(0.01, min(5.0, float(raw_r if raw_r is not None else (cur.get("v41PowerRateEur") or 0.15))))
                    cur["v41PowerRateEur"] = rate
                    pcfg = dict(cur.get("v41PowerCfg") or {}) if isinstance(cur.get("v41PowerCfg"), dict) else {}
                    if "includeRack" in body:
                        pcfg["includeRack"] = bool(body["includeRack"])
                    if "extraDevices" in body and isinstance(body["extraDevices"], list):
                        pcfg["extraDevices"] = [
                            {"label": str(x.get("label") or "").strip()[:60], "watts": round(float(x.get("watts") or 0), 1)}
                            for x in body["extraDevices"][:50]
                            if isinstance(x, dict) and str(x.get("label") or "").strip() and float(x.get("watts") or 0) > 0
                        ]
                    cur["v41PowerCfg"] = pcfg
                    _write_settings_file(cur)
                topo = load_topology()
                self._send_json(HTTPStatus.OK, build_power_cost_summary(cur, topo, eur_per_kwh=rate, cabinets=load_rack_cabinets(DATA_DIR)))
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v42/ssl/targets":
            try:
                body = self._read_json_body(allow_empty=False) or {}
                with _settings_lock:
                    cur = _read_settings_file()
                    save_ssl_watch_targets(cur, body.get("targets") or [])
                    _write_settings_file(cur)
                self._send_json(HTTPStatus.OK, scan_ssl_watchtower(cur))
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v42/arp-guard/approve":
            try:
                with _settings_lock:
                    cur = _read_settings_file()
                    res = approve_arp_baseline(cur, load_topology())
                    _write_settings_file(cur)
                self._send_json(HTTPStatus.OK, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v42/speedtest/run":
            try:
                with _settings_lock:
                    cur = _read_settings_file()
                    res = run_speedtest_now(cur)
                    _write_settings_file(cur)
                self._send_json(HTTPStatus.OK, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v42/path-trace":
            try:
                body = self._read_json_body(allow_empty=False) or {}
                res = trace_visual_path(load_topology(), str(body.get("fromId") or ""), str(body.get("toId") or ""), str(body.get("externalHost") or ""))
                self._send_json(HTTPStatus.OK, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v42/inbox/ignore":
            try:
                body = self._read_json_body(allow_empty=False) or {}
                with _settings_lock:
                    cur = _read_settings_file()
                    res = ignore_discovery_item(cur, str(body.get("key") or ""))
                    _write_settings_file(cur)
                self._send_json(HTTPStatus.OK, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v42/runbooks/save":
            try:
                body = self._read_json_body(allow_empty=False) or {}
                with _settings_lock:
                    cur = _read_settings_file()
                    res = save_device_runbook(cur, str(body.get("nodeId") or ""), str(body.get("markdown") or ""))
                    _write_settings_file(cur)
                self._send_json(HTTPStatus.OK, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v42/incidents/add":
            try:
                body = self._read_json_body(allow_empty=False) or {}
                with _settings_lock:
                    cur = _read_settings_file()
                    res = add_incident_entry(cur, body)
                    _write_settings_file(cur)
                self._send_json(HTTPStatus.OK, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v42/incidents/resolve":
            try:
                body = self._read_json_body(allow_empty=False) or {}
                with _settings_lock:
                    cur = _read_settings_file()
                    incs = resolve_incident_entry(cur, str(body.get("id") or ""))
                    _write_settings_file(cur)
                self._send_json(HTTPStatus.OK, {"ok": True, "incidents": incs})
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path.startswith("/api/v41/flows/webhook/"):
            fid = path[len("/api/v41/flows/webhook/"):].strip("/")
            try:
                body = self._read_json_body(allow_empty=True) or {}
                auth_hdr = str(self.headers.get("Authorization") or "")
                bearer = auth_hdr[7:].strip() if auth_hdr.lower().startswith("bearer ") else ""
                qs = parse_qs(urlparse(self.path).query)
                provided_secret = (
                    str(self.headers.get("X-Webhook-Secret") or "").strip()
                    or bearer
                    or str((qs.get("secret") or [""])[0]).strip()
                    or str(body.get("secret") or "").strip()
                )
                src_ip = str(self.headers.get("X-Forwarded-For") or "").split(",")[0].strip() or (
                    self.client_address[0] if getattr(self, "client_address", None) else ""
                )
                with _settings_lock:
                    cur = _read_settings_file()
                    res = trigger_flow_webhook(cur, load_topology(), DATA_DIR, fid, provided_secret, body, src_ip)
                    if cur.get("v43Push", {}).get("notifyFlowTrigger", True):
                        push_alert_event(cur, f"Flow Triggered: {res.get('flowName') or fid}", f"Webhook from {src_ip or 'external'} ({len(res.get('trace') or [])} steps)", "info")
                    _write_settings_file(cur)
                self._send_json(HTTPStatus.OK, res)
            except PermissionError as exc:
                self._send_json(HTTPStatus.UNAUTHORIZED, {"ok": False, "error": str(exc)})
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v43/flow-webhooks/rotate":
            try:
                body = self._read_json_body(allow_empty=False) or {}
                with _settings_lock:
                    cur = _read_settings_file()
                    wh = ensure_flow_webhook(cur, str(body.get("flowId") or ""), rotate=True)
                    _write_settings_file(cur)
                self._send_json(HTTPStatus.OK, {"ok": True, "webhook": wh})
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v43/flow-webhooks/toggle":
            try:
                body = self._read_json_body(allow_empty=False) or {}
                with _settings_lock:
                    cur = _read_settings_file()
                    wh = set_flow_webhook_enabled(cur, str(body.get("flowId") or ""), bool(body.get("enabled", True)))
                    _write_settings_file(cur)
                self._send_json(HTTPStatus.OK, {"ok": True, "webhook": wh})
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v43/flow-webhooks/delete":
            try:
                body = self._read_json_body(allow_empty=False) or {}
                with _settings_lock:
                    cur = _read_settings_file()
                    res = delete_flow_webhook(cur, str(body.get("flowId") or ""))
                    _write_settings_file(cur)
                self._send_json(HTTPStatus.OK, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v43/secrets/config":
            try:
                body = self._read_json_body(allow_empty=False) or {}
                with _settings_lock:
                    cur = _read_settings_file()
                    res = save_secrets_config(cur, body)
                    _write_settings_file(cur)
                self._send_json(HTTPStatus.OK, {"ok": True, **res})
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v43/secrets/test":
            try:
                body = self._read_json_body(allow_empty=False) or {}
                with _settings_lock:
                    cur = _read_settings_file()
                res = test_secret_ref(cur, str(body.get("ref") or ""))
                self._send_json(HTTPStatus.OK, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v43/risers":
            try:
                body = self._read_json_body(allow_empty=False) or {}
                with _settings_lock:
                    cur = _read_settings_file()
                    rec = save_riser(cur, body)
                    _write_settings_file(cur)
                    res = list_risers(cur, load_topology())
                self._send_json(HTTPStatus.OK, {"ok": True, "riser": rec, **res})
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v43/risers/delete":
            try:
                body = self._read_json_body(allow_empty=False) or {}
                with _settings_lock:
                    cur = _read_settings_file()
                    delete_riser(cur, str(body.get("id") or ""))
                    _write_settings_file(cur)
                    res = list_risers(cur, load_topology())
                self._send_json(HTTPStatus.OK, {"ok": True, **res})
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v43/push/config":
            try:
                body = self._read_json_body(allow_empty=False) or {}
                with _settings_lock:
                    cur = _read_settings_file()
                    res = save_push_config(cur, body)
                    _write_settings_file(cur)
                self._send_json(HTTPStatus.OK, {"ok": True, **res})
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v43/push/test":
            try:
                body = self._read_json_body(allow_empty=True) or {}
                with _settings_lock:
                    cur = _read_settings_file()
                    ev = push_alert_event(
                        cur,
                        str(body.get("title") or "Z9 Control Center Test Alert"),
                        str(body.get("message") or "Push notification pipeline is active."),
                        str(body.get("severity") or "info"),
                    )
                    _write_settings_file(cur)
                self._send_json(HTTPStatus.OK, {"ok": True, "event": ev, "push": get_push_config(cur)})
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v44/chaos/simulate":
            try:
                body = self._read_json_body(allow_empty=True) or {}
                res = simulate_chaos_failover(
                    _read_settings_file(),
                    load_topology(),
                    body.get("cutNodeIds") or [],
                    body.get("cutLinkKeys") or [],
                )
                self._send_json(HTTPStatus.OK, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v44/config-drift/check":
            try:
                with _settings_lock:
                    cur = _read_settings_file()
                    res = run_config_drift_check(cur, load_topology(), DATA_DIR)
                    _write_settings_file(cur)
                self._send_json(HTTPStatus.OK, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v44/config-drift/approve":
            try:
                with _settings_lock:
                    cur = _read_settings_file()
                    res = approve_config_baseline(cur, load_topology(), DATA_DIR)
                    _write_settings_file(cur)
                self._send_json(HTTPStatus.OK, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v45/proxy-routes":
            try:
                body = self._read_json_body() or {}
                self._send_json(HTTPStatus.OK, save_proxy_route(DATA_DIR, body))
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v45/proxy-routes/delete":
            try:
                body = self._read_json_body() or {}
                self._send_json(HTTPStatus.OK, delete_proxy_route(DATA_DIR, str(body.get("id") or "")))
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v45/proxy-routes/probe":
            try:
                self._read_json_body(allow_empty=True)
                self._send_json(HTTPStatus.OK, probe_proxy_routes(DATA_DIR, TOPOLOGY_PATH))
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v45/proxy-routes/import":
            try:
                body = self._read_json_body() or {}
                res = import_proxy_routes(
                    DATA_DIR,
                    str(body.get("provider") or ""),
                    str(body.get("baseUrl") or ""),
                    str(body.get("token") or ""),
                    TOPOLOGY_PATH,
                )
                self._send_json(HTTPStatus.OK, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v45/shutdown-seqs":
            try:
                body = self._read_json_body() or {}
                self._send_json(HTTPStatus.OK, save_shutdown_seq(DATA_DIR, body))
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v45/shutdown-seqs/delete":
            try:
                body = self._read_json_body() or {}
                self._send_json(HTTPStatus.OK, delete_shutdown_seq(DATA_DIR, str(body.get("id") or "")))
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v45/shutdown-seqs/run":
            try:
                body = self._read_json_body() or {}
                res = run_shutdown_seq(DATA_DIR, str(body.get("id") or ""), dry_run=bool(body.get("dryRun", True)))
                self._send_json(HTTPStatus.OK, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v45/watchdogs":
            try:
                body = self._read_json_body() or {}
                self._send_json(HTTPStatus.OK, save_watchdog(DATA_DIR, body))
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v45/watchdogs/delete":
            try:
                body = self._read_json_body() or {}
                self._send_json(HTTPStatus.OK, delete_watchdog(DATA_DIR, str(body.get("id") or "")))
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v45/watchdogs/run":
            try:
                body = self._read_json_body(allow_empty=True) or {}
                self._send_json(HTTPStatus.OK, run_watchdogs(DATA_DIR, body.get("id")))
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v45/cable-book":
            try:
                body = self._read_json_body() or {}
                self._send_json(HTTPStatus.OK, save_cable_entry(DATA_DIR, body))
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v45/cable-book/delete":
            try:
                body = self._read_json_body() or {}
                self._send_json(HTTPStatus.OK, delete_cable_entry(DATA_DIR, str(body.get("id") or "")))
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v45/ai/config":
            try:
                body = self._read_json_body() or {}
                self._send_json(HTTPStatus.OK, save_ai_config(DATA_DIR, body))
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v45/ai/models":
            try:
                body = self._read_json_body(allow_empty=True) or {}
                res = list_ai_models(
                    DATA_DIR,
                    base_url=body.get("baseUrl"),
                    provider=body.get("provider"),
                    api_key=body.get("apiKey"),
                )
                self._send_json(HTTPStatus.OK, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v45/ai/chat":
            try:
                body = self._read_json_body() or {}
                with _settings_lock:
                    saved_ai = _read_settings_file()
                ui_lang = str(body.get("lang") or (saved_ai.get("uiPreferences") or {}).get("lang") or "en")
                res = chat_ai_copilot(
                    DATA_DIR,
                    TOPOLOGY_PATH,
                    DATA_DIR / "history.json",
                    str(body.get("prompt") or ""),
                    messages=body.get("messages"),
                    ui_lang=ui_lang,
                )
                self._send_json(HTTPStatus.OK, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v45/fw-matrix":
            try:
                body = self._read_json_body() or {}
                self._send_json(HTTPStatus.OK, save_fw_rule(DATA_DIR, body))
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v45/fw-matrix/delete":
            try:
                body = self._read_json_body() or {}
                self._send_json(HTTPStatus.OK, delete_fw_rule(DATA_DIR, str(body.get("id") or "")))
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v45/fw-matrix/seed":
            try:
                self._read_json_body(allow_empty=True)
                self._send_json(HTTPStatus.OK, seed_fw_matrix(DATA_DIR, TOPOLOGY_PATH))
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v46/canary/config":
            try:
                body = self._read_json_body() or {}
                self._send_json(HTTPStatus.OK, configure_canary(DATA_DIR, TOPOLOGY_PATH, body))
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v46/canary/clear":
            try:
                self._read_json_body(allow_empty=True)
                self._send_json(HTTPStatus.OK, clear_canary_hits(DATA_DIR))
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v46/federation/sites":
            try:
                body = self._read_json_body() or {}
                self._send_json(HTTPStatus.OK, save_fed_site(DATA_DIR, body))
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v46/federation/delete":
            try:
                body = self._read_json_body() or {}
                self._send_json(HTTPStatus.OK, delete_fed_site(DATA_DIR, str(body.get("id") or "")))
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v46/federation/poll":
            try:
                self._read_json_body(allow_empty=True)
                self._send_json(HTTPStatus.OK, poll_fed_sites(DATA_DIR))
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v46/cameras":
            try:
                body = self._read_json_body() or {}
                self._send_json(HTTPStatus.OK, save_camera(DATA_DIR, body))
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v46/cameras/delete":
            try:
                body = self._read_json_body() or {}
                self._send_json(HTTPStatus.OK, delete_camera(DATA_DIR, str(body.get("id") or "")))
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v46/cameras/discover":
            try:
                self._read_json_body(allow_empty=True)
                self._send_json(HTTPStatus.OK, auto_discover_cameras(DATA_DIR, TOPOLOGY_PATH))
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v46/smart":
            try:
                body = self._read_json_body() or {}
                self._send_json(HTTPStatus.OK, save_smart_disk(DATA_DIR, body))
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v46/smart/delete":
            try:
                body = self._read_json_body() or {}
                self._send_json(HTTPStatus.OK, delete_smart_disk(DATA_DIR, str(body.get("id") or "")))
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v46/ipv6":
            try:
                body = self._read_json_body() or {}
                self._send_json(HTTPStatus.OK, save_ipv6_config(DATA_DIR, TOPOLOGY_PATH, body))
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v46/changes":
            try:
                body = self._read_json_body() or {}
                self._send_json(HTTPStatus.OK, save_change_request(DATA_DIR, TOPOLOGY_PATH, body))
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v46/changes/delete":
            try:
                body = self._read_json_body() or {}
                self._send_json(HTTPStatus.OK, delete_change_request(DATA_DIR, str(body.get("id") or "")))
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v46/ping-matrix":
            try:
                body = self._read_json_body() or {}
                self._send_json(HTTPStatus.OK, save_ping_target(DATA_DIR, body))
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v46/ping-matrix/delete":
            try:
                body = self._read_json_body() or {}
                self._send_json(HTTPStatus.OK, delete_ping_target(DATA_DIR, str(body.get("id") or "")))
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v46/ping-matrix/run":
            try:
                self._read_json_body(allow_empty=True)
                self._send_json(HTTPStatus.OK, run_ping_matrix(DATA_DIR))
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v46/poe-planner":
            try:
                body = self._read_json_body() or {}
                self._send_json(HTTPStatus.OK, save_poe_switch(DATA_DIR, body))
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v47/guest-wifi":
            try:
                body = self._read_json_body() or {}
                self._send_json(HTTPStatus.OK, save_guest_wifi_config(DATA_DIR, body))
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v47/guest-wifi/rotate":
            try:
                body = self._read_json_body(allow_empty=True) or {}
                with _settings_lock:
                    saved = _read_settings_file()
                self._send_json(HTTPStatus.OK, rotate_guest_wifi(DATA_DIR, body, saved=saved))
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v47/guest-wifi/print":
            try:
                with _settings_lock:
                    saved = _read_settings_file()
                res = print_guest_wifi_poster(DATA_DIR, saved=saved)
                record_guest_wifi_delivery(DATA_DIR, "print", res)
                self._send_json(HTTPStatus.OK if res.get("ok") else HTTPStatus.BAD_REQUEST, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v47/guest-wifi/ftp-push":
            try:
                with _settings_lock:
                    saved = _read_settings_file()
                res = push_guest_wifi_ftp(DATA_DIR, saved=saved)
                record_guest_wifi_delivery(DATA_DIR, "ftp", res)
                self._send_json(HTTPStatus.OK if res.get("ok") else HTTPStatus.BAD_REQUEST, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v48/branding":
            try:
                body = self._read_json_body() or {}
                with _settings_lock:
                    cur = _read_settings_file()
                    res = save_branding_config(cur, DATA_DIR, body)
                    _write_settings_file(cur)
                self._send_json(HTTPStatus.OK, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v48/branding/reset":
            try:
                self._read_json_body(allow_empty=True)
                with _settings_lock:
                    cur = _read_settings_file()
                    res = reset_branding_config(cur, DATA_DIR)
                    _write_settings_file(cur)
                self._send_json(HTTPStatus.OK, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v48/ticketing/config":
            try:
                body = self._read_json_body() or {}
                with _settings_lock:
                    cur = _read_settings_file()
                    res = save_ticketing_config(cur, body)
                    _write_settings_file(cur)
                self._send_json(HTTPStatus.OK, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v48/ticketing/test":
            try:
                self._read_json_body(allow_empty=True)
                with _settings_lock:
                    cur = _read_settings_file()
                self._send_json(HTTPStatus.OK, test_ticketing_connection(cur))
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v48/ticketing/create":
            try:
                body = self._read_json_body() or {}
                with _settings_lock:
                    cur = _read_settings_file()
                res = _v48f.create_psa_ticket(
                    cur, DATA_DIR,
                    subject=str(body.get("subject") or "Z9 Control Center Alert"),
                    description=str(body.get("description") or ""),
                    node_id=str(body.get("nodeId") or ""),
                    node_ip=str(body.get("nodeIp") or ""),
                    priority=str(body.get("priority") or ""),
                    source=str(body.get("source") or "manual"),
                )
                self._send_json(HTTPStatus.OK, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v48/ticketing/resolve":
            try:
                body = self._read_json_body() or {}
                with _settings_lock:
                    cur = _read_settings_file()
                self._send_json(HTTPStatus.OK, resolve_ticket(cur, DATA_DIR, str(body.get("id") or ""), str(body.get("note") or "Resolved by Z9 Control Center")))
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v48/itglue/config":
            try:
                body = self._read_json_body() or {}
                with _settings_lock:
                    cur = _read_settings_file()
                    res = save_itglue_config(cur, DATA_DIR, body)
                    _write_settings_file(cur)
                self._send_json(HTTPStatus.OK, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v48/itglue/test":
            try:
                self._read_json_body(allow_empty=True)
                with _settings_lock:
                    cur = _read_settings_file()
                self._send_json(HTTPStatus.OK, test_itglue_connection(cur))
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v48/itglue/sync":
            try:
                body = self._read_json_body(allow_empty=True) or {}
                with _settings_lock:
                    cur = _read_settings_file()
                dry = bool(body.get("dryRun", False))
                res = sync_itglue(cur, load_topology(), DATA_DIR, dry_run=dry)
                if not dry and isinstance(cur.get("v48ItGlue"), dict):
                    with _settings_lock:
                        latest = _read_settings_file()
                        latest["v48ItGlue"] = cur["v48ItGlue"]
                        _write_settings_file(latest)
                self._send_json(HTTPStatus.OK, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v49/presence/members":
            try:
                body = self._read_json_body() or {}
                with _settings_lock:
                    cur = _read_settings_file()
                    members = save_presence_member(cur, body)
                    _write_settings_file(cur)
                self._send_json(HTTPStatus.OK, {"ok": True, "members": members})
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v49/presence/pause":
            try:
                body = self._read_json_body() or {}
                with _settings_lock:
                    cur = _read_settings_file()
                    res = toggle_presence_pause(cur, str(body.get("id") or ""), bool(body.get("paused", False)))
                    _write_settings_file(cur)
                self._send_json(HTTPStatus.OK, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v49/spot-price/config":
            try:
                body = self._read_json_body() or {}
                with _settings_lock:
                    cur = _read_settings_file()
                    res = save_spot_price_config(cur, body)
                    _write_settings_file(cur)
                self._send_json(HTTPStatus.OK, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v49/cmdb/config":
            try:
                body = self._read_json_body() or {}
                with _settings_lock:
                    cur = _read_settings_file()
                    res = save_cmdb_config(cur, body)
                    _write_settings_file(cur)
                self._send_json(HTTPStatus.OK, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v49/cmdb/test":
            try:
                self._read_json_body(allow_empty=True)
                with _settings_lock:
                    cur = _read_settings_file()
                self._send_json(HTTPStatus.OK, test_cmdb_connection(cur))
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v49/cmdb/sync":
            try:
                body = self._read_json_body(allow_empty=True) or {}
                with _settings_lock:
                    cur = _read_settings_file()
                dry = bool(body.get("dryRun", False))
                res = sync_cmdb(cur, load_topology(), DATA_DIR, dry_run=dry)
                if not dry and isinstance(cur.get("v49Cmdb"), dict):
                    with _settings_lock:
                        latest = _read_settings_file()
                        latest["v49Cmdb"] = cur["v49Cmdb"]
                        _write_settings_file(latest)
                self._send_json(HTTPStatus.OK, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v49/postmortem/generate":
            try:
                body = self._read_json_body(allow_empty=True) or {}
                with _settings_lock:
                    cur = _read_settings_file()
                self._send_json(HTTPStatus.OK, generate_postmortem(cur, load_topology(), DATA_DIR, body))
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v49/audio/config":
            try:
                body = self._read_json_body() or {}
                with _settings_lock:
                    cur = _read_settings_file()
                    res = save_audio_config(cur, body)
                    _write_settings_file(cur)
                self._send_json(HTTPStatus.OK, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v50/scheduler/config":
            try:
                body = self._read_json_body() or {}
                with _settings_lock:
                    cur = _read_settings_file()
                    res = save_scheduler_config(cur, body)
                    _write_settings_file(cur)
                self._send_json(HTTPStatus.OK, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v52/netflow/start":
            try:
                body = self._read_json_body(allow_empty=True) or {}
                res = start_netflow_collector(int(body.get("netflowPort") or 2055), int(body.get("sflowPort") or 6343))
                self._send_json(HTTPStatus.OK, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v52/netflow/stop":
            self._send_json(HTTPStatus.OK, stop_netflow_collector())
            return

        if path == "/api/v52/netflow/ingest":
            try:
                body = self._read_json_body(allow_empty=True) or {}
                self._send_json(HTTPStatus.OK, ingest_netflow_sample(body, topology=load_topology()))
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v52/switch/port-action":
            try:
                body = self._read_json_body() or {}
                with _settings_lock:
                    saved = _read_settings_file()
                res = execute_switch_port_action(DATA_DIR, saved, load_topology(), body, save_topology_fn=save_topology)
                self._send_json(HTTPStatus.OK if res.get("ok") else HTTPStatus.BAD_REQUEST, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v52/rack-env":
            try:
                body = self._read_json_body() or {}
                self._send_json(HTTPStatus.OK, save_rack_env_sensor(DATA_DIR, body))
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v52/rack-env/delete":
            try:
                body = self._read_json_body() or {}
                self._send_json(HTTPStatus.OK, delete_rack_env_sensor(DATA_DIR, str(body.get("id") or "")))
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v52/rack-env/poll":
            try:
                with _settings_lock:
                    saved = _read_settings_file()
                self._send_json(HTTPStatus.OK, poll_rack_env_sensors(DATA_DIR, saved))
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v52/isp-sla":
            try:
                body = self._read_json_body() or {}
                self._send_json(HTTPStatus.OK, save_isp_sla_config(DATA_DIR, body))
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v52/isp-sla/probe":
            try:
                self._send_json(HTTPStatus.OK, capture_isp_evidence_probe(DATA_DIR))
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v52/cloud-backup/config":
            try:
                body = self._read_json_body() or {}
                self._send_json(HTTPStatus.OK, save_cloud_backup_config(DATA_DIR, body))
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v52/cloud-backup/run-truenas":
            try:
                res = run_truenas_backup(DATA_DIR)
                self._send_json(HTTPStatus.OK if res.get("ok") else HTTPStatus.BAD_REQUEST, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v52/cloud-backup/run-gdrive":
            try:
                res = run_gdrive_backup(DATA_DIR)
                self._send_json(HTTPStatus.OK if res.get("ok") else HTTPStatus.BAD_REQUEST, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v53/plugins/reload":
            self._send_json(HTTPStatus.OK, reload_plugins(DATA_DIR, topology=load_topology()))
            return

        if path == "/api/v53/plugins/scaffold":
            self._send_json(HTTPStatus.OK, scaffold_sample_plugin(DATA_DIR, topology=load_topology()))
            return

        if path == "/api/v53/plugins/toggle":
            try:
                body = self._read_json_body() or {}
                res = toggle_plugin(DATA_DIR, str(body.get("id") or ""), bool(body.get("enabled", True)), topology=load_topology())
                self._send_json(HTTPStatus.OK, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v53/plugins/run":
            try:
                body = self._read_json_body() or {}
                res = run_plugin_action(
                    DATA_DIR,
                    str(body.get("id") or ""),
                    action=str(body.get("action") or "poll"),
                    params=body.get("params") if isinstance(body.get("params"), dict) else {},
                    topology=load_topology(),
                )
                self._send_json(HTTPStatus.OK if res.get("ok") else HTTPStatus.BAD_REQUEST, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v53/warroom/incident":
            try:
                body = self._read_json_body() or {}
                self._send_json(HTTPStatus.OK, open_or_update_warroom(DATA_DIR, body))
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v53/warroom/note":
            try:
                body = self._read_json_body() or {}
                res = pin_warroom_note(DATA_DIR, body)
                self._send_json(HTTPStatus.OK if res.get("ok") else HTTPStatus.BAD_REQUEST, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v53/warroom/note/delete":
            try:
                body = self._read_json_body() or {}
                self._send_json(HTTPStatus.OK, delete_warroom_note(DATA_DIR, str(body.get("id") or "")))
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v53/warroom/lock":
            try:
                body = self._read_json_body() or {}
                res = acquire_device_lock(DATA_DIR, body)
                code = HTTPStatus.OK if res.get("ok") else (HTTPStatus.CONFLICT if res.get("conflict") else HTTPStatus.BAD_REQUEST)
                self._send_json(code, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v53/warroom/unlock":
            try:
                body = self._read_json_body() or {}
                res = release_device_lock(DATA_DIR, str(body.get("nodeId") or ""), actor=str(body.get("owner") or "Admin"), force=bool(body.get("force", True)))
                self._send_json(HTTPStatus.OK if res.get("ok") else HTTPStatus.BAD_REQUEST, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v53/remote-edge":
            try:
                body = self._read_json_body() or {}
                self._send_json(HTTPStatus.OK, save_remote_edge_peer(DATA_DIR, body))
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v53/remote-edge/delete":
            try:
                body = self._read_json_body() or {}
                self._send_json(HTTPStatus.OK, delete_remote_edge_peer(DATA_DIR, str(body.get("id") or "")))
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v50/scheduler/evaluate":
            try:
                body = self._read_json_body(allow_empty=True) or {}
                with _settings_lock:
                    cur = _read_settings_file()
                self._send_json(HTTPStatus.OK, evaluate_scheduled_flows(cur, load_topology(), DATA_DIR, force_dry=bool(body.get("dryRun", True))))
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v50/approvals/decide":
            try:
                body = self._read_json_body() or {}
                res = decide_approval(DATA_DIR, str(body.get("id") or ""), str(body.get("decision") or "deny"))
                apr = res.get("approval") or {}
                if apr.get("status") == "approved" and apr.get("flowId") and apr.get("nodeId"):
                    # Approving used to only flip the status; the paused flow never continued.
                    with _settings_lock:
                        cur = _read_settings_file()
                    try:
                        run = execute_flow(cur, load_topology(), DATA_DIR, str(apr["flowId"]), dry_run=False,
                                               initial_ctx=dict(apr.get("ctx") or {}, **{"trigger.reason": f"Approved ({apr.get('id')})"}),
                                               start_after=str(apr["nodeId"]))
                        res["resumed"] = {"ok": True, "steps": len(run.get("trace") or []), "trace": run.get("trace") or []}
                    except Exception as exc:
                        res["resumed"] = {"ok": False, "error": str(exc)}
                self._send_json(HTTPStatus.OK, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v50/jsm-assets/config":
            try:
                body = self._read_json_body() or {}
                with _settings_lock:
                    cur = _read_settings_file()
                    res = save_jsm_assets_config(cur, body)
                    _write_settings_file(cur)
                self._send_json(HTTPStatus.OK, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v50/jsm-assets/test":
            try:
                self._read_json_body(allow_empty=True)
                with _settings_lock:
                    cur = _read_settings_file()
                self._send_json(HTTPStatus.OK, test_jsm_assets_connection(cur))
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v50/jsm-assets/sync":
            try:
                body = self._read_json_body(allow_empty=True) or {}
                with _settings_lock:
                    cur = _read_settings_file()
                dry = bool(body.get("dryRun", False))
                res = sync_jsm_assets(cur, load_topology(), dry_run=dry)
                if not dry and isinstance(cur.get("v50JsmAssets"), dict):
                    with _settings_lock:
                        latest = _read_settings_file()
                        latest["v50JsmAssets"] = cur["v50JsmAssets"]
                        _write_settings_file(latest)
                self._send_json(HTTPStatus.OK, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v50/workspaces":
            try:
                body = self._read_json_body() or {}
                with _settings_lock:
                    cur = _read_settings_file()
                    res = save_workspace(cur, DATA_DIR, body)
                    _write_settings_file(cur)
                self._send_json(HTTPStatus.OK, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v50/quarantine":
            try:
                body = self._read_json_body() or {}
                with _settings_lock:
                    cur = _read_settings_file()
                self._send_json(HTTPStatus.OK, quarantine_host(cur, DATA_DIR, ip=str(body.get("ip") or ""), mac=str(body.get("mac") or ""), reason=str(body.get("reason") or ""), release=bool(body.get("release", False))))
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v50/syslog-rules":
            try:
                body = self._read_json_body() or {}
                with _settings_lock:
                    cur = _read_settings_file()
                    rules = save_syslog_rule(cur, body)
                    _write_settings_file(cur)
                self._send_json(HTTPStatus.OK, {"ok": True, "rules": rules})
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v50/dr-drill":
            try:
                self._read_json_body(allow_empty=True)
                with _settings_lock:
                    cur = _read_settings_file()
                self._send_json(HTTPStatus.OK, run_dr_backup_drill(cur, DATA_DIR))
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v50/prusa/job-action":
            try:
                body = self._read_json_body() or {}
                action = str(body.get("action") or "").strip().lower()
                job_id = str(body.get("jobId") or "").strip()
                if action not in ("pause", "resume", "stop"):
                    raise ValueError("Action must be pause, resume, or stop")
                if not job_id or not job_id.isdigit():
                    raise ValueError("Valid numeric jobId is required")
                raw_int = _get_raw_integrations_settings()
                host = str(raw_int.get("prusaHost") or "").strip()
                if not host:
                    raise ValueError("PrusaLink host is not configured")
                key = str(raw_int.get("prusaApiKey") or "").strip()
                base_url = (host if host.startswith(("http://", "https://")) else f"http://{host}").rstrip("/")
                import urllib.request as _ur
                if action == "stop":
                    url, method = f"{base_url}/api/v1/job/{job_id}", "DELETE"
                else:
                    url, method = f"{base_url}/api/v1/job/{job_id}/{action}", "PUT"
                hdrs = {"Accept": "application/json"}
                if key:
                    hdrs["X-Api-Key"] = key
                req = _ur.Request(url, method=method, headers=hdrs)
                with _ur.urlopen(req, timeout=5) as resp:
                    self._send_json(HTTPStatus.OK, {"ok": True, "action": action, "jobId": int(job_id), "status": resp.status})
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v50/prusa/upload":
            try:
                import base64 as _b64, urllib.parse as _up, urllib.request as _ur
                body = self._read_json_body() or {}
                storage = re.sub(r"[^a-zA-Z0-9_-]", "", str(body.get("storage") or "usb").strip()) or "usb"
                target_path = str(body.get("path") or "").strip().lstrip("/")
                if not target_path or ".." in target_path:
                    raise ValueError("Target filename/path is required")
                b64_data = str(body.get("contentBase64") or "").strip()
                if not b64_data:
                    raise ValueError("File content is required")
                raw_bytes = _b64.b64decode(b64_data)
                raw_int = _get_raw_integrations_settings()
                host = str(raw_int.get("prusaHost") or "").strip()
                if not host:
                    raise ValueError("PrusaLink host is not configured")
                key = str(raw_int.get("prusaApiKey") or "").strip()
                base_url = (host if host.startswith(("http://", "https://")) else f"http://{host}").rstrip("/")
                encoded_sub = "/".join(_up.quote(seg, safe="") for seg in target_path.split("/") if seg)
                url = f"{base_url}/api/v1/files/{storage}/{encoded_sub}"
                hdrs = {
                    "Content-Type": "application/octet-stream",
                    "Content-Length": str(len(raw_bytes)),
                    "Overwrite": "?1",
                }
                if body.get("printAfterUpload"):
                    hdrs["Print-After-Upload"] = "?1"
                if key:
                    hdrs["X-Api-Key"] = key
                req = _ur.Request(url, data=raw_bytes, method="PUT", headers=hdrs)
                with _ur.urlopen(req, timeout=60) as resp:
                    self._send_json(HTTPStatus.OK, {"ok": True, "storage": storage, "path": target_path, "size": len(raw_bytes), "status": resp.status})
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v50/prusa/start-print":
            try:
                import urllib.parse as _up, urllib.request as _ur
                body = self._read_json_body() or {}
                storage = re.sub(r"[^a-zA-Z0-9_-]", "", str(body.get("storage") or "usb").strip()) or "usb"
                target_path = str(body.get("path") or "").strip().lstrip("/")
                if not target_path or ".." in target_path:
                    raise ValueError("File path is required")
                raw_int = _get_raw_integrations_settings()
                host = str(raw_int.get("prusaHost") or "").strip()
                if not host:
                    raise ValueError("PrusaLink host is not configured")
                key = str(raw_int.get("prusaApiKey") or "").strip()
                base_url = (host if host.startswith(("http://", "https://")) else f"http://{host}").rstrip("/")
                encoded_sub = "/".join(_up.quote(seg, safe="") for seg in target_path.split("/") if seg)
                url = f"{base_url}/api/v1/files/{storage}/{encoded_sub}"
                hdrs = {"Accept": "application/json", **({"X-Api-Key": key} if key else {})}
                req = _ur.Request(url, method="POST", headers=hdrs)
                with _ur.urlopen(req, timeout=8) as resp:
                    self._send_json(HTTPStatus.OK, {"ok": True, "storage": storage, "path": target_path, "status": resp.status})
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v51/ai/options":
            try:
                body = self._read_json_body() or {}
                with _settings_lock:
                    cur = _read_settings_file()
                    res = save_v51_ai_options(cur, body)
                    _write_settings_file(cur)
                self._send_json(HTTPStatus.OK, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v51/ai/build-flow":
            set_v51_data_dir(DATA_DIR)
            try:
                body = self._read_json_body() or {}
                with _settings_lock:
                    cur = _read_settings_file()
                self._send_json(HTTPStatus.OK, generate_flow_from_prompt(cur, str(body.get("prompt") or ""), lang=str(body.get("lang") or "")))
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v51/ai/exec-summary":
            set_v51_data_dir(DATA_DIR)
            try:
                body = self._read_json_body(allow_empty=True) or {}
                with _settings_lock:
                    cur = _read_settings_file()
                self._send_json(HTTPStatus.OK, generate_ai_exec_summary(cur, load_topology(), DATA_DIR, lang=str(body.get("lang") or "en")))
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v51/ai/incident-report":
            try:
                body = self._read_json_body(allow_empty=True) or {}
                with _settings_lock:
                    cur = _read_settings_file()
                self._send_json(HTTPStatus.OK, draft_ai_incident_report(cur, load_topology(), DATA_DIR, body))
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v51/ai/fuzzy-match":
            try:
                body = self._read_json_body() or {}
                with _settings_lock:
                    cur = _read_settings_file()
                self._send_json(HTTPStatus.OK, ai_fuzzy_match_import(cur, load_topology(), str(body.get("rawText") or "")))
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v51/ai/explain":
            try:
                body = self._read_json_body() or {}
                with _settings_lock:
                    cur = _read_settings_file()
                self._send_json(HTTPStatus.OK, ai_explain_diff_or_cve(cur, str(body.get("content") or ""), kind=str(body.get("kind") or "diff"), lang=str(body.get("lang") or "en")))
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v51/ai/map-query":
            try:
                body = self._read_json_body() or {}
                with _settings_lock:
                    cur = _read_settings_file()
                self._send_json(HTTPStatus.OK, ai_nl_map_query(cur, load_topology(), str(body.get("query") or "")))
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v55/multi-wan/config":
            try:
                body = self._read_json_body(allow_empty=False) or {}
                with _settings_lock:
                    cur = _read_settings_file()
                    saved = save_multi_wan_config(cur, body)
                    _write_settings_file(cur)
                self._send_json(HTTPStatus.OK, {"ok": True, "config": saved})
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v55/multi-wan/probe":
            try:
                with _settings_lock:
                    cur_mw = get_multi_wan_config(_read_settings_file())
                res = probe_multi_wan(cur_mw)
                with _settings_lock:
                    cur_all = _read_settings_file()
                    cur_all["multiWan"] = cur_mw
                    _write_settings_file(cur_all)
                self._send_json(HTTPStatus.OK, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v55/demo/enterprise":
            try:
                demo = build_enterprise_demo_topology()
                topo_payload = {
                    "meta": demo["meta"],
                    "nodes": demo["nodes"],
                    "links": demo["links"],
                }
                save_topology(topo_payload)
                with _settings_lock:
                    cur = _read_settings_file()
                    cur["multiWan"] = demo["multiWan"]
                    _write_settings_file(cur)
                self._send_json(HTTPStatus.OK, {
                    "ok": True,
                    "nodeCount": len(demo["nodes"]),
                    "linkCount": len(demo["links"]),
                    "sites": sorted({n.get("site") for n in demo["nodes"] if n.get("site")}),
                    "floors": sorted({n.get("floor") for n in demo["nodes"] if n.get("floor")}),
                })
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/tls/config":
            try:
                body = self._read_json_body(allow_empty=False) or {}
                res = _get_tls_manager().update_config(body)
                self._send_json(HTTPStatus.OK, {"ok": True, **res})
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/tls/preflight":
            try:
                body = self._read_json_body(allow_empty=True) or {}
                mgr = _get_tls_manager()
                cfg = mgr.load_config()
                dom = str(body.get("domain") if "domain" in body else cfg.get("domain") or "").strip()
                hport = int(body.get("https_port") or cfg.get("https_port") or DEFAULT_HTTPS_PORT)
                res = run_tls_preflight(dom, https_port=hport, http_port=mgr.http_port)
                self._send_json(HTTPStatus.OK, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/tls/letsencrypt/issue":
            try:
                body = self._read_json_body(allow_empty=True) or {}
                res = _get_tls_manager().issue_letsencrypt(
                    domain=body.get("domain"),
                    san_domains=body.get("san_domains"),
                    email=body.get("email"),
                    staging=body.get("staging"),
                )
                code = HTTPStatus.OK if res.get("ok") else HTTPStatus.BAD_REQUEST
                self._send_json(code, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/tls/import":
            try:
                body = self._read_json_body(allow_empty=False) or {}
                res = _get_tls_manager().import_custom_certificate(
                    cert_pem=str(body.get("cert_pem") or ""),
                    key_pem=str(body.get("key_pem") or ""),
                    chain_pem=str(body.get("chain_pem") or ""),
                    passphrase=str(body.get("passphrase") or ""),
                    enable_https=bool(body.get("enable_https", True)),
                )
                code = HTTPStatus.OK if res.get("ok") else HTTPStatus.BAD_REQUEST
                self._send_json(code, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/tls/self-signed":
            try:
                body = self._read_json_body(allow_empty=True) or {}
                names = [str(n) for n in (body.get("names") or []) if str(n).strip()]
                # The address the browser used (in Docker the container cannot see the host's LAN IP itself).
                host_hdr = str(self.headers.get("Host") or "").strip()
                if host_hdr.startswith("["):
                    host_hdr = host_hdr[1:].split("]", 1)[0]
                elif host_hdr.count(":") == 1:
                    host_hdr = host_hdr.split(":", 1)[0]
                if host_hdr and re.fullmatch(r"[A-Za-z0-9.:_-]{1,253}", host_hdr):
                    names.append(host_hdr)
                res = _get_tls_manager().create_self_signed(
                    extra_names=names,
                    enable_https=bool(body.get("enable_https", True)),
                    redirect_http=(bool(body["redirect_http"]) if "redirect_http" in body else None),
                )
                self._send_json(HTTPStatus.OK if res.get("ok") else HTTPStatus.BAD_REQUEST, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/tls/clear":
            try:
                res = _get_tls_manager().clear_certificate()
                self._send_json(HTTPStatus.OK, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v56/rmm-agent/enroll-token":
            try:
                body = self._read_json_body(allow_empty=True) or {}
                res = create_enrollment_token(
                    DATA_DIR,
                    label=str(body.get("label") or ""),
                    site=str(body.get("site") or ""),
                    allow_remote_exec=bool(body.get("allow_remote_exec", False)),
                    ttl_sec=int(body.get("ttl_sec") or 900),
                    customer_id=str(body.get("customer_id") or ""),
                    device_role=str(body.get("device_role") or "workstation"),
                    allow_unattended_rd=bool(body.get("allow_unattended_rd", False)),
                    multi_use=bool(body.get("multi_use", False)),
                    max_uses=int(body.get("max_uses") or 0),
                    group_id=str(body.get("group_id") or ""),
                    unlimited=bool(body.get("unlimited", False)),
                )
                if isinstance(res, dict) and res.get("ok", True):
                    # Self-signed HTTPS: the browser builds install commands that trust exactly this key.
                    res["tls_pin"] = _get_tls_manager().pin_info()
                self._send_json(HTTPStatus.OK, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v56/rmm-agent/enroll-tokens/list":
            self._send_json(HTTPStatus.OK, _rmm_agent_mod.list_mass_enrollment_tokens(DATA_DIR))
            return

        if path == "/api/v56/rmm-agent/enroll-tokens/revoke":
            body = self._read_json_body(allow_empty=True) or {}
            res = _rmm_agent_mod.revoke_mass_enrollment_token(DATA_DIR, str(body.get("token_id") or ""))
            self._send_json(HTTPStatus.OK if res.get("ok") else HTTPStatus.NOT_FOUND, res)
            return

        if path == "/api/v56/rmm-agent/register":
            try:
                body = self._read_json_body(allow_empty=False) or {}
                src_ip = str((self.client_address or ("", 0))[0])
                res = register_rmm_agent(DATA_DIR, body, source_ip=src_ip)
                self._send_json(HTTPStatus.OK if res.get("ok") else HTTPStatus.UNAUTHORIZED, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v56/rmm-agent/wake":
            # Long poll: answered as soon as work is queued for this agent, or with wake=false after ~25 s.
            try:
                ag = authenticate_rmm_agent(DATA_DIR, str(self.headers.get("Authorization") or ""))
                if not ag:
                    self._send_json(HTTPStatus.UNAUTHORIZED, {"ok": False, "error": "Invalid or revoked agent token"})
                    return
                self._send_json(HTTPStatus.OK, {"ok": True, "wake": wait_for_agent_work(DATA_DIR, ag["agent_id"])})
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v56/rmm-agent/services/callback":
            try:
                auth_hdr = str(self.headers.get("Authorization") or "")
                ag = authenticate_rmm_agent(DATA_DIR, auth_hdr)
                if not ag:
                    self._send_json(HTTPStatus.UNAUTHORIZED, {"ok": False, "error": "Invalid or revoked agent token"})
                    return
                body = self._read_json_body(allow_empty=False) or {}
                import lannoc_rmm_services as _rmm_svc
                res = _rmm_svc.ingest_service_inventory(DATA_DIR, str(ag.get("agent_id") or ""), body)
                self._send_json(HTTPStatus.OK if res.get("ok") else HTTPStatus.BAD_REQUEST, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v56/rmm-agent/rd/rtc/agent-signal":
            try:
                auth_hdr = str(self.headers.get("Authorization") or "")
                ag = authenticate_rmm_agent(DATA_DIR, auth_hdr)
                if not ag:
                    self._send_json(HTTPStatus.UNAUTHORIZED, {"ok": False, "error": "Invalid or revoked agent token"})
                    return
                body = self._read_json_body(allow_empty=False) or {}
                from lannoc_rmm_agent import rd_rtc_signal
                res = rd_rtc_signal(DATA_DIR, str(body.get("session_id") or ""), "agent", body, agent_id=str(ag.get("agent_id") or ""))
                self._send_json(HTTPStatus.OK if res.get("ok") else HTTPStatus.BAD_REQUEST, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v56/rmm-agent/rd/webrtc-config":
            try:
                body = self._read_json_body(allow_empty=False) or {}
                from lannoc_rmm_agent import set_rd_webrtc_config
                cfg = set_rd_webrtc_config(DATA_DIR, body)
                self._send_json(HTTPStatus.OK, {"ok": True, **cfg})
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v56/rmm-agent/rd/rtc/signal":
            try:
                body = self._read_json_body(allow_empty=False) or {}
                from lannoc_rmm_agent import rd_rtc_signal
                res = rd_rtc_signal(DATA_DIR, str(body.get("session_id") or ""), "operator", body)
                self._send_json(HTTPStatus.OK if res.get("ok") else HTTPStatus.BAD_REQUEST, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v56/rmm-agent/rd/agent-chat":
            try:
                auth_hdr = str(self.headers.get("Authorization") or "")
                ag = authenticate_rmm_agent(DATA_DIR, auth_hdr)
                if not ag:
                    self._send_json(HTTPStatus.UNAUTHORIZED, {"ok": False, "error": "Invalid or revoked agent token"})
                    return
                body = self._read_json_body(allow_empty=False) or {}
                from lannoc_rmm_agent import rd_send_chat
                res = rd_send_chat(
                    DATA_DIR,
                    str(body.get("session_id") or ""),
                    "user",
                    str(body.get("author") or ag.get("hostname") or "User"),
                    str(body.get("text") or ""),
                    agent_id=str(ag.get("agent_id") or ""),
                )
                self._send_json(HTTPStatus.OK if res.get("ok") else HTTPStatus.BAD_REQUEST, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v56/rmm-agent/rd/webrtc-config":
            from lannoc_rmm_agent import get_rd_webrtc_config
            self._send_json(HTTPStatus.OK, {"ok": True, **get_rd_webrtc_config(DATA_DIR)})
            return

        if path == "/api/v56/rmm-agent/rd/rtc/signal":
            sid = str((qs.get("session_id") or [""])[0]).strip()
            since_raw = str((qs.get("since_ice") or ["0"])[0] or "0").strip()
            since = int(since_raw) if since_raw.isdigit() else 0
            from lannoc_rmm_agent import rd_rtc_poll
            res = rd_rtc_poll(DATA_DIR, sid, "operator", since_ice=since)
            self._send_json(HTTPStatus.OK if res.get("ok") else HTTPStatus.NOT_FOUND, res)
            return

        if path == "/api/v56/rmm-agent/rd/rtc/agent-signal":
            auth_hdr = str(self.headers.get("Authorization") or "")
            ag = authenticate_rmm_agent(DATA_DIR, auth_hdr)
            if not ag:
                self._send_json(HTTPStatus.UNAUTHORIZED, {"ok": False, "error": "Invalid or revoked agent token"})
                return
            sid = str((qs.get("session_id") or [""])[0]).strip()
            since_raw = str((qs.get("since_ice") or ["0"])[0] or "0").strip()
            since = int(since_raw) if since_raw.isdigit() else 0
            from lannoc_rmm_agent import rd_rtc_poll
            res = rd_rtc_poll(DATA_DIR, sid, "agent", since_ice=since, agent_id=str(ag.get("agent_id") or ""))
            self._send_json(HTTPStatus.OK if res.get("ok") else HTTPStatus.NOT_FOUND, res)
            return

        if path == "/api/v56/rmm-agent/rd/chat":
            try:
                body = self._read_json_body(allow_empty=False) or {}
                from lannoc_rmm_agent import rd_send_chat
                res = rd_send_chat(
                    DATA_DIR,
                    str(body.get("session_id") or ""),
                    "tech",
                    str(body.get("author") or self._rmm_actor() or "Technician"),
                    str(body.get("text") or ""),
                )
                self._send_json(HTTPStatus.OK if res.get("ok") else HTTPStatus.BAD_REQUEST, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v56/rmm-agent/logs/callback":
            try:
                auth_hdr = str(self.headers.get("Authorization") or "")
                ag = authenticate_rmm_agent(DATA_DIR, auth_hdr)
                if not ag:
                    self._send_json(HTTPStatus.UNAUTHORIZED, {"ok": False, "error": "Invalid or revoked agent token"})
                    return
                body = self._read_json_body(allow_empty=False) or {}
                import lannoc_rmm_fleet as _flt
                res = _flt.store_log_snapshot(DATA_DIR, str(ag.get("agent_id") or ""), str(body.get("channel") or "System"), body.get("entries") or [])
                self._send_json(HTTPStatus.OK, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v56/rmm-agent/containers/callback":
            try:
                auth_hdr = str(self.headers.get("Authorization") or "")
                ag = authenticate_rmm_agent(DATA_DIR, auth_hdr)
                if not ag:
                    self._send_json(HTTPStatus.UNAUTHORIZED, {"ok": False, "error": "Invalid or revoked agent token"})
                    return
                body = self._read_json_body(allow_empty=False) or {}
                import lannoc_rmm_fleet as _flt
                res = _flt.store_container_snapshot(DATA_DIR, str(ag.get("agent_id") or ""), str(body.get("runtime") or "docker"), body.get("containers") or [], body.get("stats") or [])
                self._send_json(HTTPStatus.OK, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v56/rmm-agent/telemetry":
            try:
                auth_hdr = str(self.headers.get("Authorization") or "")
                ag = authenticate_rmm_agent(DATA_DIR, auth_hdr)
                if not ag:
                    self._send_json(HTTPStatus.UNAUTHORIZED, {"ok": False, "error": "Invalid or revoked agent token"})
                    return
                body = self._read_json_body(allow_empty=True) or {}
                src_ip = str((self.client_address or ("", 0))[0])
                res = ingest_agent_telemetry(DATA_DIR, ag["agent_id"], body, source_ip=src_ip)
                try:
                    if isinstance(body.get("local_users") or body.get("users"), list):
                        import lannoc_rmm_fleet as _flt
                        _flt.check_admin_drift(DATA_DIR, {"agent_id": ag["agent_id"], "hostname": ag.get("hostname") or body.get("hostname") or ag["agent_id"], "last_telemetry": body})
                    import lannoc_security_ops as _sec
                    _sec.record_device_snapshot_and_diff(DATA_DIR, ag["agent_id"], str(ag.get("hostname") or body.get("hostname") or ag["agent_id"]), body)
                    import lannoc_noc_pro as _np
                    from lannoc_rmm_agent import dispatch_signed_command
                    _np.flush_offline_quick_jobs(
                        DATA_DIR,
                        ag["agent_id"],
                        dispatch_fn=lambda a_id, scr, sh: dispatch_signed_command(DATA_DIR, a_id, scr, shell=sh, script_name="[QuickJob] Offline-queued", timeout_sec=60, actor="quickjob"),
                    )
                except Exception:
                    pass
                self._send_json(HTTPStatus.OK, res)
                retry_pending_onboarding(DATA_DIR, ag["agent_id"])
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v56/rmm-agent/support-request":
            try:
                body = self._read_json_body(allow_empty=False) or {}
                from lannoc_rmm_agent import handle_support_request
                res = handle_support_request(DATA_DIR, body)
                self._send_json(HTTPStatus.OK if res.get("ok") else HTTPStatus.BAD_REQUEST, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v56/rmm-agent/command-chunk":
            try:
                auth_hdr = str(self.headers.get("Authorization") or "")
                ag = authenticate_rmm_agent(DATA_DIR, auth_hdr)
                if not ag:
                    self._send_json(HTTPStatus.UNAUTHORIZED, {"ok": False, "error": "Invalid or revoked agent token"})
                    return
                body = self._read_json_body(allow_empty=False) or {}
                from lannoc_rmm_agent import append_command_chunk
                res = append_command_chunk(DATA_DIR, ag["agent_id"], body)
                self._send_json(HTTPStatus.OK if res.get("ok") else HTTPStatus.BAD_REQUEST, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v56/rmm-agent/command-result":
            try:
                auth_hdr = str(self.headers.get("Authorization") or "")
                ag = authenticate_rmm_agent(DATA_DIR, auth_hdr)
                if not ag:
                    self._send_json(HTTPStatus.UNAUTHORIZED, {"ok": False, "error": "Invalid or revoked agent token"})
                    return
                body = self._read_json_body(allow_empty=False) or {}
                res = submit_command_result(DATA_DIR, ag["agent_id"], body)
                self._send_json(HTTPStatus.OK if res.get("ok") else HTTPStatus.BAD_REQUEST, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v56/rmm-agent/capabilities":
            try:
                body = self._read_json_body(allow_empty=False) or {}
                res = set_agent_capabilities(DATA_DIR, str(body.get("agent_id") or ""), bool(body.get("remote_exec", False)))
                self._send_json(HTTPStatus.OK if res.get("ok") else HTTPStatus.BAD_REQUEST, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v56/rmm-agent/location":
            try:
                body = self._read_json_body(allow_empty=False) or {}
                if "customer_id" in body:
                    # A role limited to some customers may not move an endpoint to a customer outside them.
                    scope = rmm_group_customer_scope(DATA_DIR, self._rmm_group())
                    if scope is not None and str(body.get("customer_id") or "") not in set(scope):
                        self._send_json(HTTPStatus.FORBIDDEN, {"ok": False, "error": "Your role cannot manage this customer's endpoints."})
                        return
                res = set_agent_location(DATA_DIR, str(body.get("agent_id") or ""), body, actor=self._rmm_actor())
                self._send_json(HTTPStatus.OK if res.get("ok") else HTTPStatus.BAD_REQUEST, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v56/rmm-agent/disk-config":
            try:
                body = self._read_json_body(allow_empty=False) or {}
                res = set_agent_disk_config(
                    DATA_DIR,
                    str(body.get("agent_id") or ""),
                    win_drives=body.get("win_drives") if "win_drives" in body else None,
                    extra_mounts=body.get("extra_mounts") if "extra_mounts" in body else None,
                    exclude_mounts=body.get("exclude_mounts") if "exclude_mounts" in body else None,
                )
                self._send_json(HTTPStatus.OK if res.get("ok") else HTTPStatus.BAD_REQUEST, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v56/rmm-agent/revoke":
            try:
                body = self._read_json_body(allow_empty=False) or {}
                res = revoke_rmm_agent(
                    DATA_DIR,
                    str(body.get("agent_id") or ""),
                    delete=bool(body.get("delete", False)),
                    uninstall=bool(body.get("uninstall", False)),
                    force_delete=bool(body.get("force_delete", False)),
                )
                self._send_json(HTTPStatus.OK if res.get("ok") else HTTPStatus.BAD_REQUEST, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v56/rmm-agent/dispatch":
            try:
                body = self._read_json_body(allow_empty=False) or {}
                gid = self._rmm_group()
                ok_p, err_p = check_rmm_permission(DATA_DIR, gid, "rmm_scripting")
                if not ok_p:
                    self._send_json(HTTPStatus.FORBIDDEN, {"ok": False, "error": err_p})
                    return
                if _step_up_available():
                    stp = verify_step_up_token(str(self.headers.get("X-LanMap-StepUp-Token") or body.get("step_up_token") or ""))
                    if not stp:
                        self._send_json(HTTPStatus.FORBIDDEN, {"ok": False, "step_up_required": True, "error": "Fresh Admin PIN step-up verification is required before running remote scripts."})
                        return
                res = dispatch_signed_command(
                    DATA_DIR,
                    agent_id=str(body.get("agent_id") or ""),
                    script=str(body.get("script") or ""),
                    shell=str(body.get("shell") or ""),
                    script_name=str(body.get("script_name") or ""),
                    timeout_sec=int(body.get("timeout_sec") or 60),
                    variables=body.get("variables") if isinstance(body.get("variables"), dict) else None,
                    inject_sdk=bool(body.get("inject_sdk", True)),
                    actor=self._rmm_actor(stp if _step_up_available() else None),
                    log_as_script=True,
                )
                self._send_json(HTTPStatus.OK if res.get("ok") else HTTPStatus.BAD_REQUEST, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v56/rmm-agent/script-callback":
            try:
                auth_hdr = str(self.headers.get("Authorization") or "")
                ag = authenticate_rmm_agent(DATA_DIR, auth_hdr)
                if not ag:
                    self._send_json(HTTPStatus.UNAUTHORIZED, {"ok": False, "error": "Invalid or revoked agent token"})
                    return
                body = self._read_json_body(allow_empty=False) or {}
                res = handle_script_callback(DATA_DIR, ag["agent_id"], body)
                self._send_json(HTTPStatus.OK if res.get("ok") else HTTPStatus.BAD_REQUEST, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v56/rmm-agent/alerts/clear":
            try:
                body = self._read_json_body(allow_empty=False) or {}
                res = clear_agent_alert(DATA_DIR, str(body.get("agent_id") or ""), str(body.get("alert_id") or ""))
                self._send_json(HTTPStatus.OK if res.get("ok") else HTTPStatus.BAD_REQUEST, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v56/rmm-agent/updates/block":
            try:
                body = self._read_json_body(allow_empty=False) or {}
                res = set_agent_blocked_update(
                    DATA_DIR,
                    str(body.get("agent_id") or ""),
                    str(body.get("update_id") or ""),
                    blocked=bool(body.get("blocked", True)),
                )
                self._send_json(HTTPStatus.OK if res.get("ok") else HTTPStatus.BAD_REQUEST, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v56/rmm-agent/updates/scan":
            try:
                body = self._read_json_body(allow_empty=False) or {}
                res = scan_agent_updates(DATA_DIR, str(body.get("agent_id") or ""))
                self._send_json(HTTPStatus.OK if res.get("ok") else HTTPStatus.BAD_REQUEST, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v56/rmm-agent/updates/install":
            try:
                body = self._read_json_body(allow_empty=False) or {}
                res = install_agent_updates(
                    DATA_DIR,
                    str(body.get("agent_id") or ""),
                    update_ids=body.get("update_ids") if isinstance(body.get("update_ids"), list) else None,
                    install_all_unblocked=bool(body.get("install_all_unblocked", False)),
                )
                self._send_json(HTTPStatus.OK if res.get("ok") else HTTPStatus.BAD_REQUEST, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v56/rmm-agent/customers/save":
            try:
                body = self._read_json_body(allow_empty=False) or {}
                res = save_customer(DATA_DIR, body)
                self._send_json(HTTPStatus.OK if res.get("ok") else HTTPStatus.BAD_REQUEST, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v56/rmm-agent/customers/delete":
            try:
                body = self._read_json_body(allow_empty=False) or {}
                res = delete_customer(DATA_DIR, str(body.get("id") or ""))
                self._send_json(HTTPStatus.OK if res.get("ok") else HTTPStatus.BAD_REQUEST, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v56/rmm-agent/onboarding/save":
            try:
                body = self._read_json_body(allow_empty=False) or {}
                res = save_onboarding_rule(DATA_DIR, body)
                self._send_json(HTTPStatus.OK if res.get("ok") else HTTPStatus.BAD_REQUEST, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v56/rmm-agent/onboarding/delete":
            try:
                body = self._read_json_body(allow_empty=False) or {}
                res = delete_onboarding_rule(DATA_DIR, str(body.get("id") or ""))
                self._send_json(HTTPStatus.OK if res.get("ok") else HTTPStatus.BAD_REQUEST, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v56/rmm-agent/session-log/summarize":
            try:
                body = self._read_json_body(allow_empty=False) or {}
                ok_p, err_p = check_rmm_permission(DATA_DIR, self._rmm_group(), "rmm_agent_admin")
                if not ok_p:
                    self._send_json(HTTPStatus.FORBIDDEN, {"ok": False, "error": err_p})
                    return
                res = lannoc_session_log.summarize_entry(DATA_DIR, str(body.get("id") or ""), _session_summary_ai, requested_by=self._rmm_actor())
                self._send_json(HTTPStatus.OK if res.get("ok") else HTTPStatus.BAD_REQUEST, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v56/rmm-agent/user-groups/signin-map":
            try:
                body = self._read_json_body(allow_empty=False) or {}
                ok_p, err_p = check_rmm_permission(DATA_DIR, self._rmm_group(), "settings_access")
                if not ok_p:
                    self._send_json(HTTPStatus.FORBIDDEN, {"ok": False, "error": err_p})
                    return
                res = set_group_signin_groups(DATA_DIR, str(body.get("id") or ""), body.get("signin_groups"))
                self._send_json(HTTPStatus.OK if res.get("ok") else HTTPStatus.BAD_REQUEST, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v56/rmm-agent/user-groups/save":
            try:
                body = self._read_json_body(allow_empty=False) or {}
                res = save_user_group(DATA_DIR, body)
                self._send_json(HTTPStatus.OK if res.get("ok") else HTTPStatus.BAD_REQUEST, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v56/rmm-agent/user-groups/delete":
            try:
                body = self._read_json_body(allow_empty=False) or {}
                res = delete_user_group(DATA_DIR, str(body.get("id") or ""))
                self._send_json(HTTPStatus.OK if res.get("ok") else HTTPStatus.BAD_REQUEST, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v56/rmm-agent/step-up/passkey-start":
            try:
                from lannoc_rmm_features import issue_webauthn_stepup_challenge
                host_hdr = (urllib.parse.urlsplit("//" + str(self.headers.get("Host") or "").strip()).hostname or "")
                res = issue_webauthn_stepup_challenge(DATA_DIR, rp_id=host_hdr)
                self._send_json(HTTPStatus.OK if res.get("ok") else HTTPStatus.BAD_REQUEST, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v56/rmm-agent/step-up/passkey-verify":
            try:
                from lannoc_rmm_features import verify_webauthn_stepup_assertion
                body = self._read_json_body(allow_empty=False) or {}
                host_hdr = (urllib.parse.urlsplit("//" + str(self.headers.get("Host") or "").strip()).hostname or "")
                res = verify_webauthn_stepup_assertion(DATA_DIR, body, expected_rp_id=host_hdr)
                if not res.get("ok"):
                    self._send_json(HTTPStatus.FORBIDDEN, res)
                    return
                gid = self._rmm_group(str(body.get("group_id") or "") or None)
                tok = issue_step_up_token(DATA_DIR, operator=f"Passkey:{res.get('label') or res.get('user')}", group_id=gid)
                tok["passkey"] = {"id": res.get("passkey_id"), "label": res.get("label")}
                self._send_json(HTTPStatus.OK, tok)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v56/rmm-agent/step-up/sso-start":
            try:
                body = self._read_json_body(allow_empty=True) or {}
                with _settings_lock:
                    saved = _read_settings_file()
                usr = bm_get_session_user(saved, self.headers.get("X-LanMap-Token"))
                if not _oidc_enabled() or not usr:
                    self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": "SSO step-up needs SSO to be configured and a signed-in SSO user."})
                    return
                host_hdr = self.headers.get("Host") or f"127.0.0.1:{PORT}"
                proto = "https" if (self.headers.get("X-Forwarded-Proto") == "https" or isinstance(self.connection, ssl.SSLSocket)) else "http"
                redir = f"{proto}://{host_hdr}/api/v35/oidc/callback"
                gid = self._rmm_group(str(body.get("group_id") or "") or None)
                ticket = secrets.token_urlsafe(24)
                url = build_oidc_authorize_url(saved, redir, step_up_user=str(usr.get("username") or ""), step_up_group=gid, step_up_ticket=ticket)
                self._send_json(HTTPStatus.OK, {"ok": True, "url": url, "ticket": ticket})
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v56/rmm-agent/reboot":
            try:
                body = self._read_json_body(allow_empty=False) or {}
                gid = self._rmm_group()
                ok_p, err_p = check_rmm_permission(DATA_DIR, gid, "rmm_scripting")
                if not ok_p:
                    self._send_json(HTTPStatus.FORBIDDEN, {"ok": False, "error": err_p})
                    return
                # Always confirmed: a restart interrupts whoever works on that computer.
                if not _step_up_available():
                    self._send_json(HTTPStatus.FORBIDDEN, {"ok": False, "error": "Restarting an endpoint needs an Admin PIN or SSO for confirmation. Set one up under Settings first."})
                    return
                stp = verify_step_up_token(str(self.headers.get("X-LanMap-StepUp-Token") or body.get("step_up_token") or ""))
                if not stp:
                    self._send_json(HTTPStatus.FORBIDDEN, {"ok": False, "step_up_required": True, "error": "Fresh Admin PIN or SSO step-up verification is required before restarting an endpoint."})
                    return
                res = queue_agent_reboot(
                    DATA_DIR,
                    str(body.get("agent_id") or ""),
                    actor=self._rmm_actor(stp),
                    delay_sec=int(body.get("delay_sec") or 60),
                    allow_defer=bool(body.get("allow_defer", False)),
                    max_snooze=int(body.get("max_snooze") or 3),
                )
                self._send_json(HTTPStatus.OK if res.get("ok") else HTTPStatus.BAD_REQUEST, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v56/rmm-agent/step-up":
            try:
                body = self._read_json_body(allow_empty=True) or {}
                sec = _get_raw_security_settings()
                pin_hash = str(sec.get("pinHash") or "")
                sup_pin = str(body.get("pin") or "").strip()
                if not pin_hash and _oidc_enabled():
                    self._send_json(HTTPStatus.FORBIDDEN, {"ok": False, "error": "No Admin PIN is set: verify with SSO instead."})
                    return
                if pin_hash and not _auth.verify_pin(sup_pin, pin_hash):
                    self._send_error(HTTPStatus.FORBIDDEN, "Invalid Admin PIN for step-up verification.", "v84ErrInvalidPin")
                    return
                gid = self._rmm_group(str(body.get("group_id") or "") or None)
                res = issue_step_up_token(DATA_DIR, operator=self._rmm_actor(), group_id=gid)
                self._send_json(HTTPStatus.OK, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v56/rmm-agent/rd/consent":
            try:
                body = self._read_json_body(allow_empty=False) or {}
                gid = self._rmm_group()
                res = set_agent_rd_consent(DATA_DIR, str(body.get("agent_id") or ""), bool(body.get("require_consent", True)), group_id=gid)
                self._send_json(HTTPStatus.OK if res.get("ok") else HTTPStatus.FORBIDDEN, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v56/rmm-agent/rd/start":
            try:
                body = self._read_json_body(allow_empty=False) or {}
                if _step_up_available():
                    stp = verify_step_up_token(str(self.headers.get("X-LanMap-StepUp-Token") or body.get("step_up_token") or ""))
                    if not stp:
                        self._send_json(HTTPStatus.FORBIDDEN, {"ok": False, "step_up_required": True, "error": "Fresh Admin PIN step-up verification is required before starting Remote Desktop."})
                        return
                gid = self._rmm_group()
                res = start_rd_session(
                    DATA_DIR,
                    str(body.get("agent_id") or ""),
                    operator=self._rmm_actor(stp if _step_up_available() else None),
                    reason=str(body.get("reason") or ""),
                    group_id=gid,
                )
                self._send_json(HTTPStatus.OK if res.get("ok") else HTTPStatus.FORBIDDEN, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v56/rmm-agent/rd/input":
            try:
                body = self._read_json_body(allow_empty=False) or {}
                res = rd_operator_input(str(body.get("session_id") or ""), body)
                self._send_json(HTTPStatus.OK if res.get("ok") else HTTPStatus.BAD_REQUEST, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v56/rmm-agent/rd/stop":
            try:
                body = self._read_json_body(allow_empty=False) or {}
                res = stop_rd_session(DATA_DIR, str(body.get("session_id") or ""), actor=self._rmm_actor())
                self._send_json(HTTPStatus.OK, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v56/rmm-agent/pty/start":
            try:
                body = self._read_json_body(allow_empty=False) or {}
                if _step_up_available():
                    stp = verify_step_up_token(str(self.headers.get("X-LanMap-StepUp-Token") or body.get("step_up_token") or ""))
                    if not stp:
                        self._send_json(HTTPStatus.FORBIDDEN, {"ok": False, "step_up_required": True, "error": "Fresh Admin PIN step-up verification is required before starting an interactive PTY terminal."})
                        return
                gid = self._rmm_group()
                res = start_pty_session(
                    DATA_DIR,
                    str(body.get("agent_id") or ""),
                    operator=self._rmm_actor(stp if _step_up_available() else None),
                    group_id=gid,
                    idle_timeout_sec=int(body.get("idle_timeout_sec") or 300),
                    shell=str(body.get("shell") or ""),
                )
                self._send_json(HTTPStatus.OK if res.get("ok") else HTTPStatus.FORBIDDEN, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v56/rmm-agent/pty/install-python":
            try:
                body = self._read_json_body(allow_empty=False) or {}
                stp = None
                if _step_up_available():
                    stp = verify_step_up_token(str(self.headers.get("X-LanMap-StepUp-Token") or body.get("step_up_token") or ""))
                    if not stp:
                        self._send_json(HTTPStatus.FORBIDDEN, {"ok": False, "step_up_required": True, "error": "Fresh Admin PIN step-up verification is required."})
                        return
                res = install_python_on_mac(DATA_DIR, str(body.get("agent_id") or ""), operator=self._rmm_actor(stp), group_id=self._rmm_group())
                self._send_json(HTTPStatus.OK if res.get("ok") else HTTPStatus.FORBIDDEN, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v56/rmm-agent/pty/input":
            try:
                body = self._read_json_body(allow_empty=False) or {}
                res = pty_operator_input(str(body.get("session_id") or ""), str(body.get("data") or ""), body.get("resize"))
                self._send_json(HTTPStatus.OK if res.get("ok") else HTTPStatus.BAD_REQUEST, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v56/rmm-agent/pty/stop":
            try:
                body = self._read_json_body(allow_empty=False) or {}
                res = stop_pty_session(DATA_DIR, str(body.get("session_id") or ""))
                self._send_json(HTTPStatus.OK, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v56/rmm-agent/pty/agent-sync":
            try:
                ag = authenticate_rmm_agent(DATA_DIR, str(self.headers.get("Authorization") or ""))
                if not ag:
                    self._send_json(HTTPStatus.UNAUTHORIZED, {"ok": False, "error": "Invalid agent Bearer token", "stop": True})
                    return
                body = self._read_json_body(allow_empty=False) or {}
                res = pty_agent_sync(DATA_DIR, str(ag["agent_id"]), body)
                self._send_json(HTTPStatus.OK if res.get("ok") else HTTPStatus.BAD_REQUEST, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc), "stop": True})
            return

        # Remote file manager (lannoc_file_relay): same rules as the web terminal.
        if path == "/api/v56/rmm-agent/fs/start":
            try:
                body = self._read_json_body(allow_empty=False) or {}
                stp = None
                if _step_up_available():
                    stp = verify_step_up_token(str(self.headers.get("X-LanMap-StepUp-Token") or body.get("step_up_token") or ""))
                    if not stp:
                        self._send_json(HTTPStatus.FORBIDDEN, {"ok": False, "step_up_required": True, "error": "Fresh Admin PIN step-up verification is required before opening the file manager."})
                        return
                res = lannoc_file_relay.start_session(DATA_DIR, str(body.get("agent_id") or ""), self._rmm_actor(stp), self._rmm_group())
                self._send_json(HTTPStatus.OK if res.get("ok") else HTTPStatus.FORBIDDEN, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v56/rmm-agent/fs/request":
            try:
                body = self._read_json_body(allow_empty=False) or {}
                res = lannoc_file_relay.request(str(body.get("session_id") or ""), str(body.get("op") or ""), body)
                self._send_json(HTTPStatus.OK, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v56/rmm-agent/fs/stop":
            try:
                body = self._read_json_body(allow_empty=False) or {}
                self._send_json(HTTPStatus.OK, lannoc_file_relay.stop_session(str(body.get("session_id") or "")))
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v56/rmm-agent/fs/agent-sync":
            try:
                ag = authenticate_rmm_agent(DATA_DIR, str(self.headers.get("Authorization") or ""))
                if not ag:
                    self._send_json(HTTPStatus.UNAUTHORIZED, {"ok": False, "error": "Invalid agent Bearer token", "stop": True})
                    return
                body = self._read_json_body(allow_empty=False) or {}
                res = lannoc_file_relay.agent_sync(str(ag["agent_id"]), body)
                self._send_json(HTTPStatus.OK if res.get("ok") else HTTPStatus.BAD_REQUEST, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc), "stop": True})
            return

        if path == "/api/v56/rmm-agent/log-alerts/save":
            try:
                body = self._read_json_body(allow_empty=False) or {}
                res = save_log_alert_rule(DATA_DIR, body)
                self._send_json(HTTPStatus.OK if res.get("ok") else HTTPStatus.BAD_REQUEST, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v56/rmm-agent/log-alerts/delete":
            try:
                body = self._read_json_body(allow_empty=False) or {}
                res = delete_log_alert_rule(DATA_DIR, str(body.get("id") or ""))
                self._send_json(HTTPStatus.OK if res.get("ok") else HTTPStatus.BAD_REQUEST, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v56/rmm-agent/log-alerts/scan":
            try:
                body = self._read_json_body(allow_empty=False) or {}
                ok_p, err_p = check_rmm_permission(DATA_DIR, self._rmm_group(), "rmm_scripting")
                if not ok_p:
                    self._send_json(HTTPStatus.FORBIDDEN, {"ok": False, "error": err_p})
                    return
                res = run_custom_log_scan_all(DATA_DIR, str(body.get("rule_id") or ""), agent_id=str(body.get("agent_id") or ""))
                self._send_json(HTTPStatus.OK if res.get("ok") else HTTPStatus.BAD_REQUEST, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v56/rmm-agent/ops/processes":
            try:
                body = self._read_json_body(allow_empty=False) or {}
                ok_p, err_p = check_rmm_permission(DATA_DIR, self._rmm_group(), "rmm_view")
                if not ok_p:
                    self._send_json(HTTPStatus.FORBIDDEN, {"ok": False, "error": err_p})
                    return
                res = collect_agent_processes(DATA_DIR, str(body.get("agent_id") or ""))
                self._send_json(HTTPStatus.OK if res.get("ok") else HTTPStatus.BAD_REQUEST, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v56/rmm-agent/ops/action":
            try:
                body = self._read_json_body(allow_empty=False) or {}
                gid = self._rmm_group()
                ok_p, err_p = check_rmm_permission(DATA_DIR, gid, "rmm_scripting")
                if not ok_p:
                    self._send_json(HTTPStatus.FORBIDDEN, {"ok": False, "error": err_p})
                    return
                res = run_agent_service_or_kill(DATA_DIR, str(body.get("agent_id") or ""), str(body.get("action") or ""), str(body.get("target") or ""))
                self._send_json(HTTPStatus.OK if res.get("ok") else HTTPStatus.BAD_REQUEST, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v56/rmm-agent/ops/report-now":
            try:
                body = self._read_json_body(allow_empty=False) or {}
                what = body.get("what") if isinstance(body.get("what"), list) else None
                res = request_agent_report(DATA_DIR, str(body.get("agent_id") or ""), what, actor=self._rmm_actor())
                self._send_json(HTTPStatus.OK if res.get("ok") else HTTPStatus.BAD_REQUEST, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v56/rmm-agent/ops/inventory":
            try:
                body = self._read_json_body(allow_empty=False) or {}
                res = collect_agent_inventory_and_health(DATA_DIR, str(body.get("agent_id") or ""))
                self._send_json(HTTPStatus.OK if res.get("ok") else HTTPStatus.BAD_REQUEST, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v56/rmm-agent/apps/auto-update":
            try:
                body = self._read_json_body(allow_empty=False) or {}
                res = set_agent_app_patch_skip(DATA_DIR, str(body.get("agent_id") or ""), bool(body.get("skip")), actor=self._rmm_actor())
                self._send_json(HTTPStatus.OK if res.get("ok") else HTTPStatus.BAD_REQUEST, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v56/rmm-agent/apps/uninstall":
            try:
                body = self._read_json_body(allow_empty=False) or {}
                stp = None
                if _step_up_available():
                    stp = verify_step_up_token(str(self.headers.get("X-LanMap-StepUp-Token") or body.get("step_up_token") or ""))
                    if not stp:
                        self._send_json(HTTPStatus.FORBIDDEN, {"ok": False, "step_up_required": True, "error": "Fresh Admin PIN step-up verification is required to uninstall software."})
                        return
                res = uninstall_agent_app(DATA_DIR, str(body.get("agent_id") or ""), str(body.get("uid") or ""),
                                          actor=self._rmm_actor(stp), group_id=self._rmm_group())
                self._send_json(HTTPStatus.OK if res.get("ok") else HTTPStatus.BAD_REQUEST, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v56/rmm-agent/ops/escrow-key":
            try:
                body = self._read_json_body(allow_empty=False) or {}
                if _step_up_available():
                    stp = verify_step_up_token(str(self.headers.get("X-LanMap-StepUp-Token") or body.get("step_up_token") or ""))
                    if not stp:
                        self._send_json(HTTPStatus.FORBIDDEN, {"ok": False, "step_up_required": True, "error": "Fresh Admin PIN step-up verification required to reveal BitLocker recovery key."})
                        return
                res = reveal_escrow_recovery_key(DATA_DIR, str(body.get("agent_id") or ""))
                self._send_json(HTTPStatus.OK if res.get("ok") else HTTPStatus.BAD_REQUEST, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v56/rmm-agent/ops/wol":
            try:
                body = self._read_json_body(allow_empty=False) or {}
                res = relay_wol_via_agent(DATA_DIR, str(body.get("relay_agent_id") or ""), str(body.get("mac") or ""))
                self._send_json(HTTPStatus.OK if res.get("ok") else HTTPStatus.BAD_REQUEST, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v56/rmm-agent/maintenance-windows/save":
            try:
                body = self._read_json_body(allow_empty=False) or {}
                res = save_maintenance_window(DATA_DIR, body)
                self._send_json(HTTPStatus.OK if res.get("ok") else HTTPStatus.BAD_REQUEST, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v56/rmm-agent/maintenance-windows/delete":
            try:
                body = self._read_json_body(allow_empty=False) or {}
                res = delete_maintenance_window(DATA_DIR, str(body.get("id") or ""))
                self._send_json(HTTPStatus.OK if res.get("ok") else HTTPStatus.BAD_REQUEST, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        # --- Phase 17 POST Endpoints (17.1-17.8) ---
        if path == "/api/v57/tickets/create":
            try:
                body = self._read_json_body(allow_empty=False) or {}
                res = create_ticket(DATA_DIR, body)
                self._send_json(HTTPStatus.OK if res.get("ok") else HTTPStatus.BAD_REQUEST, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v57/tickets/update":
            try:
                body = self._read_json_body(allow_empty=False) or {}
                res = update_ticket(DATA_DIR, body)
                self._send_json(HTTPStatus.OK if res.get("ok") else HTTPStatus.BAD_REQUEST, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v57/tickets/delete":
            try:
                body = self._read_json_body(allow_empty=False) or {}
                res = delete_ticket(DATA_DIR, str(body.get("id") or ""))
                self._send_json(HTTPStatus.OK if res.get("ok") else HTTPStatus.BAD_REQUEST, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v57/tickets/psa-config":
            try:
                body = self._read_json_body(allow_empty=False) or {}
                res = save_psa_config(DATA_DIR, body)
                self._send_json(HTTPStatus.OK if res.get("ok") else HTTPStatus.BAD_REQUEST, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v57/tickets/webhook-inbound":
            try:
                body = self._read_json_body(allow_empty=False) or {}
                sec_hdr = str(self.headers.get("X-PSA-Secret") or self.headers.get("Authorization", "").replace("Bearer ", "")).strip()
                res = handle_psa_inbound_webhook(DATA_DIR, sec_hdr, body)
                code = int(res.pop("_status", 200 if res.get("ok") else 400))
                self._send_json(code, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v57/config-backup/save":
            try:
                body = self._read_json_body(allow_empty=False) or {}
                res = save_config_snapshot(DATA_DIR, body)
                self._send_json(HTTPStatus.OK if res.get("ok") else HTTPStatus.BAD_REQUEST, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v57/config-backup/accept-baseline":
            try:
                body = self._read_json_body(allow_empty=False) or {}
                res = accept_config_baseline(DATA_DIR, str(body.get("device_id") or ""), str(body.get("snapshot_id") or ""))
                self._send_json(HTTPStatus.OK if res.get("ok") else HTTPStatus.BAD_REQUEST, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v57/status-pages/save":
            try:
                body = self._read_json_body(allow_empty=False) or {}
                res = save_status_page(DATA_DIR, body)
                self._send_json(HTTPStatus.OK if res.get("ok") else HTTPStatus.BAD_REQUEST, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v57/status-pages/delete":
            try:
                body = self._read_json_body(allow_empty=False) or {}
                res = delete_status_page(DATA_DIR, str(body.get("slug") or ""))
                self._send_json(HTTPStatus.OK if res.get("ok") else HTTPStatus.BAD_REQUEST, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v57/ai/correlate":
            try:
                with _settings_lock:
                    cur_s = _read_settings_file()
                ai_s = _local_ai_for_features()
                ag_list = (list_rmm_agents(DATA_DIR).get("agents") or [])
                res = correlate_root_cause(
                    DATA_DIR,
                    topology=load_topology(),
                    rmm_agents=ag_list,
                    ollama_url=str(ai_s.get("baseUrl") or ""),
                    ollama_model=str(ai_s.get("model") or ""),
                )
                self._send_json(HTTPStatus.OK, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v57/ha/config":
            try:
                body = self._read_json_body(allow_empty=False) or {}
                res = save_ha_config(DATA_DIR, body)
                self._send_json(HTTPStatus.OK if res.get("ok") else HTTPStatus.BAD_REQUEST, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v57/ha/probe":
            try:
                res = probe_ha_peers(DATA_DIR)
                self._send_json(HTTPStatus.OK, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v57/ui-visibility":
            try:
                body = self._read_json_body(allow_empty=False) or {}
                res = save_ui_visibility(DATA_DIR, body)
                self._send_json(HTTPStatus.OK if res.get("ok") else HTTPStatus.BAD_REQUEST, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v57/reports/schedules/save":
            try:
                body = self._read_json_body(allow_empty=False) or {}
                res = save_report_schedule(DATA_DIR, body)
                self._send_json(HTTPStatus.OK if res.get("ok") else HTTPStatus.BAD_REQUEST, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v57/reports/schedules/run":
            try:
                body = self._read_json_body(allow_empty=False) or {}
                sc = get_report_schedule(DATA_DIR, str(body.get("id") or ""))
                if not sc:
                    self._send_json(HTTPStatus.NOT_FOUND, {"ok": False, "error": "Report schedule not found"})
                    return
                res = _run_report_schedule(sc, manual=True)
                self._send_json(HTTPStatus.OK if res.get("ok") else HTTPStatus.BAD_REQUEST, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v57/reports/schedules/delete":
            try:
                body = self._read_json_body(allow_empty=False) or {}
                res = delete_report_schedule(DATA_DIR, str(body.get("id") or ""))
                self._send_json(HTTPStatus.OK if res.get("ok") else HTTPStatus.BAD_REQUEST, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v57/reports/generate":
            try:
                body = self._read_json_body(allow_empty=False) or {}
                rtype = str(body.get("report_type") or "patch_summary").strip()
                cid = str(body.get("customer_id") or "").strip()
                fmt = str(body.get("format") or "json").strip().lower()
                res, status = self._build_scoped_report(rtype, cid)
                if not res.get("ok"):
                    self._send_json(status, res)
                    return
                if fmt == "csv":
                    self._send_bytes(HTTPStatus.OK, "text/csv; charset=utf-8", res["csv"].encode("utf-8"))
                elif fmt == "html":
                    self._send_bytes(HTTPStatus.OK, "text/html; charset=utf-8", res["html"].encode("utf-8"))
                else:
                    self._send_json(HTTPStatus.OK, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        # --- Phase 19.1 Checkmk REST API v1 Endpoints ---
        if path == "/api/v59/checkmk/config":
            try:
                body = self._read_json_body(allow_empty=False) or {}
                with _settings_lock:
                    cur = _read_settings_file()
                    cmk = dict(cur.get("checkmk") or {})
                    cmk["enabled"] = bool(body.get("enabled", False))
                    cmk["url"] = str(body.get("url") or "").strip()[:300]
                    cmk["site"] = str(body.get("site") or "").strip()[:80]
                    cmk["username"] = str(body.get("username") or "").strip()[:80]
                    if body.get("secret"):
                        cmk["secret"] = str(body["secret"]).strip()[:256]
                    cmk["insecure"] = bool(body.get("insecure", False))
                    cur["checkmk"] = cmk
                    _write_settings_file(cur)
                safe = {k: v for k, v in cmk.items() if k != "secret"}
                safe["has_secret"] = bool(cmk.get("secret"))
                self._send_json(HTTPStatus.OK, {"ok": True, "config": safe})
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v59/checkmk/test":
            try:
                body = self._read_json_body(allow_empty=True) or {}
                with _settings_lock:
                    saved_cmk = dict(_read_settings_file().get("checkmk") or {})
                merged = {**saved_cmk, **{k: v for k, v in body.items() if v not in (None, "")}}
                res = test_checkmk_connection(merged)
                self._send_json(HTTPStatus.OK if res.get("ok") else HTTPStatus.BAD_REQUEST, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v59/checkmk/acknowledge":
            try:
                body = self._read_json_body(allow_empty=False) or {}
                with _settings_lock:
                    saved_cmk = dict(_read_settings_file().get("checkmk") or {})
                res = acknowledge_checkmk_problem(
                    saved_cmk,
                    str(body.get("host_name") or ""),
                    service_description=str(body.get("service") or ""),
                    comment=str(body.get("comment") or "Acknowledged via Z9 Control Center"),
                )
                self._send_json(HTTPStatus.OK if res.get("ok") else HTTPStatus.BAD_REQUEST, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v59/checkmk/downtime":
            try:
                body = self._read_json_body(allow_empty=False) or {}
                with _settings_lock:
                    saved_cmk = dict(_read_settings_file().get("checkmk") or {})
                res = schedule_checkmk_downtime(
                    saved_cmk,
                    str(body.get("host_name") or ""),
                    service_description=str(body.get("service") or ""),
                    duration_min=int(body.get("duration_min") or 60),
                    comment=str(body.get("comment") or "Scheduled via Z9 Control Center"),
                )
                self._send_json(HTTPStatus.OK if res.get("ok") else HTTPStatus.BAD_REQUEST, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        def _read_settings_locked() -> dict[str, Any]:
            with _settings_lock:
                return _read_settings_file()
        if handle_v59_v60_post(self, path, DATA_DIR, load_topology, _read_settings_locked):
            return

        if path == "/api/v56/rmm-agent/rd/agent-sync":
            try:
                ag = authenticate_rmm_agent(DATA_DIR, str(self.headers.get("Authorization") or ""))
                if not ag:
                    self._send_json(HTTPStatus.UNAUTHORIZED, {"ok": False, "error": "Invalid agent Bearer token", "stop": True})
                    return
                body = self._read_json_body(allow_empty=False) or {}
                res = rd_agent_sync(DATA_DIR, str(ag["agent_id"]), body)
                self._send_json(HTTPStatus.OK if res.get("ok") else HTTPStatus.BAD_REQUEST, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc), "stop": True})
            return

        if path == "/api/v56/rmm-agent/scripts/save":
            try:
                body = self._read_json_body(allow_empty=False) or {}
                res = save_custom_script(DATA_DIR, body)
                self._send_json(HTTPStatus.OK if res.get("ok") else HTTPStatus.BAD_REQUEST, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v56/rmm-agent/scripts/delete":
            try:
                body = self._read_json_body(allow_empty=False) or {}
                res = delete_custom_script(DATA_DIR, str(body.get("id") or ""))
                self._send_json(HTTPStatus.OK, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v56/rmm-agent/update-policy":
            try:
                body = self._read_json_body(allow_empty=False) or {}
                res = save_update_policy(DATA_DIR, body)
                self._send_json(HTTPStatus.OK, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v56/rmm-agent/update-check-github":
            try:
                body = self._read_json_body(allow_empty=True) or {}
                res = fetch_github_agent_release(DATA_DIR, repo=str(body.get("repo") or "stsfin/lannoc"))
                self._send_json(HTTPStatus.OK, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v56/rmm-agent/commands/cancel":
            try:
                gid = self._rmm_group()
                ok_p, err_p = check_rmm_permission(DATA_DIR, gid, "rmm_scripting")
                if not ok_p:
                    self._send_json(HTTPStatus.FORBIDDEN, {"ok": False, "error": err_p})
                    return
                body = self._read_json_body(allow_empty=True) or {}
                res = _rmm_agent_mod.cancel_queued_command(DATA_DIR, cmd_id=str(body.get("cmd_id") or ""), agent_id=str(body.get("agent_id") or ""))
                self._send_json(HTTPStatus.OK if res.get("ok") else HTTPStatus.CONFLICT, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v56/rmm-agent/commands/clear":
            try:
                gid = self._rmm_group()
                ok_p, err_p = check_rmm_permission(DATA_DIR, gid, "rmm_agent_admin")
                if not ok_p:
                    self._send_json(HTTPStatus.FORBIDDEN, {"ok": False, "error": err_p})
                    return
                body = self._read_json_body(allow_empty=True) or {}
                res = clear_command_history(DATA_DIR, agent_id=str(body.get("agent_id") or ""))
                self._send_json(HTTPStatus.OK, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v56/rmm-agent/force-update":
            try:
                gid = self._rmm_group()
                ok_p, err_p = check_rmm_permission(DATA_DIR, gid, "rmm_agent_admin")
                if not ok_p:
                    self._send_json(HTTPStatus.FORBIDDEN, {"ok": False, "error": err_p})
                    return
                body = self._read_json_body(allow_empty=False) or {}
                res = request_force_agent_update(DATA_DIR, str(body.get("agent_id") or ""))
                self._send_json(HTTPStatus.OK if res.get("ok") else HTTPStatus.BAD_REQUEST, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v56/rmm-agent/bulk-action":
            try:
                body = self._read_json_body(allow_empty=False) or {}
                act = str(body.get("action") or "").strip().lower()
                gid = self._rmm_group()
                req_perm = "rmm_agent_admin" if act in ("force_update", "assign_location") else "rmm_scripting"
                ok_p, err_p = check_rmm_permission(DATA_DIR, gid, req_perm)
                if not ok_p:
                    self._send_json(HTTPStatus.FORBIDDEN, {"ok": False, "error": err_p})
                    return
                stp = None
                if act in ("reboot", "script") and _step_up_available():
                    stp = verify_step_up_token(str(self.headers.get("X-LanMap-StepUp-Token") or body.get("step_up_token") or ""))
                    if not stp:
                        self._send_json(HTTPStatus.FORBIDDEN, {"ok": False, "step_up_required": True, "error": "Fresh Admin PIN or SSO step-up verification is required."})
                        return
                from lannoc_rmm_agent import run_bulk_rmm_action
                actor = self._rmm_actor(stp) if hasattr(self, "_rmm_actor") else "admin"
                res = run_bulk_rmm_action(DATA_DIR, body, actor=actor)
                self._send_json(HTTPStatus.OK if res.get("ok") else HTTPStatus.BAD_REQUEST, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v56/rmm-agent/topology-links/confirm":
            try:
                body = self._read_json_body(allow_empty=False) or {}
                from lannoc_rmm_agent import confirm_rmm_topology_links
                res = confirm_rmm_topology_links(DATA_DIR, body.get("links") or [], actor=self._rmm_actor())
                self._send_json(HTTPStatus.OK if res.get("ok") else HTTPStatus.BAD_REQUEST, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v56/rmm-agent/ops/services":
            try:
                gid = self._rmm_group()
                ok_p, err_p = check_rmm_permission(DATA_DIR, gid, "rmm_scripting")
                if not ok_p:
                    self._send_json(HTTPStatus.FORBIDDEN, {"ok": False, "error": err_p})
                    return
                body = self._read_json_body(allow_empty=False) or {}
                import lannoc_rmm_services as _rmm_svc
                res = _rmm_svc.queue_service_operation(
                    DATA_DIR,
                    str(body.get("agent_id") or "").strip(),
                    str(body.get("action") or "").strip(),
                    service_name=str(body.get("service_name") or "").strip(),
                    startup=str(body.get("startup") or "").strip(),
                    actor=self._rmm_actor(),
                )
                self._send_json(HTTPStatus.OK if res.get("ok") else HTTPStatus.BAD_REQUEST, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v56/rmm-agent/services/watchlist":
            try:
                gid = self._rmm_group()
                ok_p, err_p = check_rmm_permission(DATA_DIR, gid, "rmm_scripting")
                if not ok_p:
                    self._send_json(HTTPStatus.FORBIDDEN, {"ok": False, "error": err_p})
                    return
                body = self._read_json_body(allow_empty=False) or {}
                import lannoc_rmm_services as _rmm_svc
                res = _rmm_svc.save_service_watchlist(
                    DATA_DIR,
                    str(body.get("target_type") or "agent").strip(),
                    str(body.get("target_id") or body.get("agent_id") or "").strip(),
                    body.get("watched") if "watched" in body else body.get("watched_services"),
                    body.get("ignored") if "ignored" in body else body.get("ignored_services"),
                    actor=self._rmm_actor(),
                )
                self._send_json(HTTPStatus.OK if res.get("ok") else HTTPStatus.BAD_REQUEST, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v56/maintenance-windows/save":
            try:
                body = self._read_json_body(allow_empty=False) or {}
                import lannoc_maintenance as _mw
                res = _mw.save_window(DATA_DIR, body)
                self._send_json(HTTPStatus.OK if res.get("ok") else HTTPStatus.BAD_REQUEST, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v56/maintenance-windows/delete":
            try:
                body = self._read_json_body(allow_empty=False) or {}
                import lannoc_maintenance as _mw
                res = _mw.delete_window(DATA_DIR, str(body.get("id") or ""))
                self._send_json(HTTPStatus.OK if res.get("ok") else HTTPStatus.NOT_FOUND, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v56/rmm-agent/patch-rings/save":
            try:
                body = self._read_json_body(allow_empty=False) or {}
                import lannoc_patch_rings as _pr
                res = _pr.create_rollout(DATA_DIR, body)
                self._send_json(HTTPStatus.OK if res.get("ok") else HTTPStatus.BAD_REQUEST, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v56/rmm-agent/patch-rings/delete":
            try:
                body = self._read_json_body(allow_empty=False) or {}
                import lannoc_patch_rings as _pr
                res = _pr.delete_rollout(DATA_DIR, str(body.get("id") or ""))
                self._send_json(HTTPStatus.OK if res.get("ok") else HTTPStatus.NOT_FOUND, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v56/rmm-agent/patch-rings/evaluate":
            try:
                body = self._read_json_body(allow_empty=False) or {}
                import lannoc_patch_rings as _pr
                ags = list_rmm_agents(DATA_DIR).get("agents") or []
                res = _pr.evaluate_rollout_health(DATA_DIR, str(body.get("id") or ""), ags)
                self._send_json(HTTPStatus.OK if res.get("ok") else HTTPStatus.NOT_FOUND, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v56/rmm-agent/patch-rings/promote":
            try:
                body = self._read_json_body(allow_empty=False) or {}
                import lannoc_patch_rings as _pr
                res = _pr.promote_rollout(DATA_DIR, str(body.get("id") or ""))
                self._send_json(HTTPStatus.OK if res.get("ok") else HTTPStatus.NOT_FOUND, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v56/rmm-agent/patch-rings/halt":
            try:
                body = self._read_json_body(allow_empty=False) or {}
                import lannoc_patch_rings as _pr
                res = _pr.halt_rollout(DATA_DIR, str(body.get("id") or ""), str(body.get("reason") or ""))
                self._send_json(HTTPStatus.OK if res.get("ok") else HTTPStatus.NOT_FOUND, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v56/rmm-agent/ops/logs":
            try:
                body = self._read_json_body(allow_empty=False) or {}
                aid = str(body.get("agent_id") or "").strip()
                ag = next((a for a in (list_rmm_agents(DATA_DIR).get("agents") or []) if a.get("agent_id") == aid), None)
                if not ag:
                    self._send_json(HTTPStatus.NOT_FOUND, {"ok": False, "error": "Agent not found"})
                    return
                import lannoc_rmm_fleet as _flt
                interp, script = _flt.build_log_tail_script(
                    str(ag.get("os") or "linux"),
                    channel=str(body.get("channel") or "System"),
                    level=str(body.get("level") or "all"),
                    lines=int(body.get("lines") or 50),
                    unit=str(body.get("unit") or ""),
                )
                from lannoc_rmm_agent import dispatch_signed_command
                res = dispatch_signed_command(DATA_DIR, aid, script, shell=interp, script_name="[Logs] Live Log Tail", timeout_sec=45, actor=self._rmm_actor())
                self._send_json(HTTPStatus.OK if res.get("ok") else HTTPStatus.BAD_REQUEST, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v56/rmm-agent/ops/logs/explain":
            try:
                body = self._read_json_body(allow_empty=False) or {}
                import lannoc_rmm_fleet as _flt
                ai_cfg = {}
                try:
                    p_ai = DATA_DIR / "ai_config.json"
                    if p_ai.exists():
                        ai_cfg = json.loads(p_ai.read_text(encoding="utf-8"))
                except Exception:
                    pass
                res = _flt.explain_log_entry_ai(
                    body.get("entry") if isinstance(body.get("entry"), dict) else body,
                    ollama_url=str(ai_cfg.get("ollama_url") or ""),
                    ollama_model=str(ai_cfg.get("ollama_model") or "llama3.2"),
                    os_kind=str(body.get("os") or ""),
                )
                self._send_json(HTTPStatus.OK if res.get("ok") else HTTPStatus.BAD_REQUEST, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v56/rmm-agent/ops/account-action":
            try:
                body = self._read_json_body(allow_empty=False) or {}
                aid = str(body.get("agent_id") or "").strip()
                action = str(body.get("action") or "").strip().lower()
                ag = next((a for a in (list_rmm_agents(DATA_DIR).get("agents") or []) if a.get("agent_id") == aid), None)
                if not ag:
                    self._send_json(HTTPStatus.NOT_FOUND, {"ok": False, "error": "Agent not found"})
                    return
                import lannoc_rmm_fleet as _flt
                if action == "accept_baseline":
                    res = _flt.accept_admin_baseline(DATA_DIR, ag)
                    self._send_json(HTTPStatus.OK, res)
                    return
                if _step_up_available():
                    stp = verify_step_up_token(str(self.headers.get("X-LanMap-StepUp-Token") or body.get("step_up_token") or ""))
                    pin_hash = str(_get_raw_security_settings().get("pinHash") or "")
                    pin_ok = bool(body.get("pin")) and bool(pin_hash) and _auth.verify_pin(str(body.get("pin") or ""), pin_hash)
                    if not stp and not pin_ok:
                        self._send_json(HTTPStatus.FORBIDDEN, {"ok": False, "step_up_required": True, "error": "Fresh Admin PIN or SSO step-up verification is required for account actions."})
                        return
                interp, script_or_err = _flt.build_account_action_script(
                    str(ag.get("os") or "linux"),
                    action,
                    str(body.get("username") or ""),
                    str(body.get("new_password") or ""),
                )
                if not interp:
                    self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": script_or_err})
                    return
                from lannoc_rmm_agent import dispatch_signed_command
                res = dispatch_signed_command(DATA_DIR, aid, script_or_err, shell=interp, script_name=f"[Account] {action}: {body.get('username','')}", timeout_sec=30, actor=self._rmm_actor())
                self._send_json(HTTPStatus.OK if res.get("ok") else HTTPStatus.BAD_REQUEST, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v56/tls-radar/targets/add":
            try:
                body = self._read_json_body(allow_empty=False) or {}
                import lannoc_tls_radar as _tls
                res = _tls.add_target(DATA_DIR, str(body.get("host") or ""), int(body.get("port") or 443), str(body.get("label") or ""))
                self._send_json(HTTPStatus.OK if res.get("ok") else HTTPStatus.BAD_REQUEST, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v56/tls-radar/targets/delete":
            try:
                body = self._read_json_body(allow_empty=False) or {}
                import lannoc_tls_radar as _tls
                res = _tls.delete_target(DATA_DIR, str(body.get("id") or ""))
                self._send_json(HTTPStatus.OK if res.get("ok") else HTTPStatus.NOT_FOUND, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v56/tls-radar/scan":
            try:
                import lannoc_tls_radar as _tls
                res = _tls.scan_all_targets(DATA_DIR)
                self._send_json(HTTPStatus.OK, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v56/wan-speedtest/config":
            try:
                body = self._read_json_body(allow_empty=False) or {}
                import lannoc_wan_speedtest as _wan
                res = _wan.save_config(DATA_DIR, body)
                self._send_json(HTTPStatus.OK, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v56/wan-speedtest/run":
            try:
                import lannoc_wan_speedtest as _wan
                res = _wan.run_speedtest(DATA_DIR, source="manual")
                self._send_json(HTTPStatus.OK if res.get("ok") else HTTPStatus.BAD_GATEWAY, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v56/wan-speedtest/clear":
            try:
                import lannoc_wan_speedtest as _wan
                self._send_json(HTTPStatus.OK, _wan.clear_history(DATA_DIR))
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v56/policies/save":
            try:
                import lannoc_policies as _pol
                res = _pol.save_policy_folder(DATA_DIR, self._read_json_body(allow_empty=False) or {})
                self._send_json(HTTPStatus.OK if res.get("ok") else HTTPStatus.BAD_REQUEST, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v56/policies/delete":
            try:
                import lannoc_policies as _pol
                body = self._read_json_body(allow_empty=False) or {}
                res = _pol.delete_policy_folder(DATA_DIR, str(body.get("id") or ""))
                self._send_json(HTTPStatus.OK if res.get("ok") else HTTPStatus.NOT_FOUND, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v56/policies/assign":
            try:
                import lannoc_policies as _pol
                body = self._read_json_body(allow_empty=False) or {}
                res = _pol.assign_agent_policy(DATA_DIR, str(body.get("agent_id") or ""), str(body.get("folder_id") or ""))
                self._send_json(HTTPStatus.OK if res.get("ok") else HTTPStatus.BAD_REQUEST, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v56/psa/time":
            try:
                import lannoc_psa_ext as _psa
                res = _psa.log_time_entry(DATA_DIR, self._read_json_body(allow_empty=False) or {}, actor=self._rmm_actor())
                self._send_json(HTTPStatus.OK if res.get("ok") else HTTPStatus.BAD_REQUEST, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v56/psa/contracts/save":
            try:
                import lannoc_psa_ext as _psa
                res = _psa.save_contract(DATA_DIR, self._read_json_body(allow_empty=False) or {})
                self._send_json(HTTPStatus.OK if res.get("ok") else HTTPStatus.BAD_REQUEST, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v56/psa/invoices/generate":
            try:
                import lannoc_psa_ext as _psa
                body = self._read_json_body(allow_empty=False) or {}
                ags = list_rmm_agents(DATA_DIR).get("agents") or []
                res = _psa.generate_invoice(DATA_DIR, str(body.get("customer_id") or ""), ags)
                self._send_json(HTTPStatus.OK if res.get("ok") else HTTPStatus.BAD_REQUEST, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v56/psa/custom-fields/def":
            try:
                import lannoc_psa_ext as _psa
                res = _psa.save_custom_field_def(DATA_DIR, self._read_json_body(allow_empty=False) or {})
                self._send_json(HTTPStatus.OK if res.get("ok") else HTTPStatus.BAD_REQUEST, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v56/psa/custom-fields/set":
            try:
                import lannoc_psa_ext as _psa
                body = self._read_json_body(allow_empty=False) or {}
                res = _psa.set_custom_field_values(DATA_DIR, str(body.get("scope") or "asset"), str(body.get("target_id") or ""), body.get("values") or {})
                self._send_json(HTTPStatus.OK if res.get("ok") else HTTPStatus.BAD_REQUEST, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v56/psa/alerts/dedup":
            try:
                import lannoc_psa_ext as _psa
                body = self._read_json_body(allow_empty=False) or {}
                res = _psa.ingest_alert_dedup(DATA_DIR, str(body.get("alert_key") or ""), str(body.get("title") or ""), str(body.get("priority") or "high"), str(body.get("agent_id") or ""), str(body.get("customer_id") or ""))
                self._send_json(HTTPStatus.OK if res.get("ok") else HTTPStatus.BAD_REQUEST, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v56/psa/alerts/autoclose":
            try:
                import lannoc_psa_ext as _psa
                body = self._read_json_body(allow_empty=False) or {}
                res = _psa.resolve_alert_autoclose(DATA_DIR, str(body.get("alert_key") or ""), str(body.get("reason") or "Condition cleared"))
                self._send_json(HTTPStatus.OK, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v56/portal/tokens/create":
            try:
                import lannoc_reg_portal as _rp
                body = self._read_json_body(allow_empty=False) or {}
                res = _rp.create_portal_token(DATA_DIR, str(body.get("customer_id") or ""), str(body.get("label") or "Primary Contact"))
                self._send_json(HTTPStatus.OK if res.get("ok") else HTTPStatus.BAD_REQUEST, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path in ("/api/v56/portal/tickets/create", "/api/v56/portal/tickets/reply"):
            try:
                import lannoc_reg_portal as _rp
                body = self._read_json_body(allow_empty=False) or {}
                pt = _rp.authenticate_portal_token(DATA_DIR, str(self.headers.get("Authorization") or body.get("token") or ""))
                if not pt:
                    self._send_json(HTTPStatus.UNAUTHORIZED, {"ok": False, "error": "Invalid portal token"})
                    return
                if path.endswith("/create"):
                    res = _rp.portal_create_ticket(DATA_DIR, pt["customer_id"], pt["label"], str(body.get("subject") or ""), str(body.get("body") or ""))
                else:
                    res = _rp.portal_reply_ticket(DATA_DIR, pt["customer_id"], str(body.get("ticket_id") or ""), pt["label"], str(body.get("text") or ""), role="customer")
                self._send_json(HTTPStatus.OK if res.get("ok") else HTTPStatus.BAD_REQUEST, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v56/rmm-agent/registry/callback":
            try:
                ag = authenticate_rmm_agent(DATA_DIR, str(self.headers.get("Authorization") or ""))
                if not ag:
                    self._send_json(HTTPStatus.UNAUTHORIZED, {"ok": False, "error": "Invalid or revoked agent token"})
                    return
                import lannoc_reg_portal as _rp
                res = _rp.store_registry_snapshot(DATA_DIR, str(ag.get("agent_id") or ""), self._read_json_body(allow_empty=False) or {})
                self._send_json(HTTPStatus.OK, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v56/rmm-agent/ops/registry":
            try:
                body = self._read_json_body(allow_empty=False) or {}
                act = str(body.get("action") or "list").strip().lower()
                if act in ("set", "delete_value") and _step_up_available():
                    stp = verify_step_up_token(str(self.headers.get("X-LanMap-StepUp-Token") or body.get("step_up_token") or ""))
                    pin_hash = str(_get_raw_security_settings().get("pinHash") or "")
                    pin_ok = bool(body.get("pin")) and bool(pin_hash) and _auth.verify_pin(str(body.get("pin") or ""), pin_hash)
                    if not stp and not pin_ok:
                        self._send_error(HTTPStatus.FORBIDDEN, "Step-Up Admin PIN required to edit Windows Registry.", "v84ErrAdminPinReq", step_up_required=True)
                        return
                import lannoc_reg_portal as _rp
                interp, script_or_err = _rp.build_registry_op_script(act, str(body.get("hive") or "HKLM"), str(body.get("subkey") or ""), str(body.get("name") or ""), str(body.get("value") or ""), str(body.get("reg_type") or "String"))
                if not interp:
                    self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": script_or_err})
                    return
                from lannoc_rmm_agent import dispatch_signed_command
                res = dispatch_signed_command(DATA_DIR, str(body.get("agent_id") or ""), script_or_err, shell=interp, script_name=f"[Registry] {act} {body.get('hive','HKLM')}\\{body.get('subkey','')}", timeout_sec=30, actor=self._rmm_actor())
                self._send_json(HTTPStatus.OK if res.get("ok") else HTTPStatus.BAD_REQUEST, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v56/integrations/m365/save":
            try:
                import lannoc_reg_portal as _rp
                res = _rp.save_m365_tenant(DATA_DIR, self._read_json_body(allow_empty=False) or {})
                self._send_json(HTTPStatus.OK if res.get("ok") else HTTPStatus.BAD_REQUEST, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v56/integrations/edr/save":
            try:
                import lannoc_reg_portal as _rp
                res = _rp.save_edr_connector(DATA_DIR, self._read_json_body(allow_empty=False) or {})
                self._send_json(HTTPStatus.OK if res.get("ok") else HTTPStatus.BAD_REQUEST, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v56/modules/save":
            try:
                import lannoc_modules as _mods
                res = _mods.save_modules_config(DATA_DIR, self._read_json_body(allow_empty=False) or {})
                self._send_json(HTTPStatus.OK, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v56/rmm-agent/ops/isolate":
            try:
                body = self._read_json_body(allow_empty=False) or {}
                if _step_up_available():
                    stp = verify_step_up_token(str(self.headers.get("X-LanMap-StepUp-Token") or body.get("step_up_token") or ""))
                    pin_hash = str(_get_raw_security_settings().get("pinHash") or "")
                    pin_ok = bool(body.get("pin")) and bool(pin_hash) and _auth.verify_pin(str(body.get("pin") or ""), pin_hash)
                    if not stp and not pin_ok:
                        self._send_error(HTTPStatus.FORBIDDEN, "Step-Up Admin PIN required to isolate/un-isolate a host.", "v84ErrAdminPinReq", step_up_required=True)
                        return
                aid = str(body.get("agent_id") or "").strip()
                ag = next((a for a in (list_rmm_agents(DATA_DIR).get("agents") or []) if a.get("agent_id") == aid), None)
                if not ag:
                    self._send_error(HTTPStatus.NOT_FOUND, "Agent not found", "v84ErrAgentNotFound")
                    return
                isolate = bool(body.get("isolate", True))
                host_hdr = str(self.headers.get("Host") or "127.0.0.1:8080")
                srv_host = str(body.get("server_host") or host_hdr.split(":")[0]).strip()
                srv_port = int(body.get("server_port") or (host_hdr.split(":")[1] if ":" in host_hdr and host_hdr.split(":")[1].isdigit() else 8080))
                import lannoc_security_ops as _sec
                interp, script_or_err = _sec.build_isolate_host_script(str(ag.get("os") or "linux"), isolate, srv_host, srv_port)
                if not interp:
                    self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": script_or_err})
                    return
                from lannoc_rmm_agent import dispatch_signed_command
                res = dispatch_signed_command(DATA_DIR, aid, script_or_err, shell=interp, script_name=f"[Security] {'Isolate' if isolate else 'Restore'} Host", timeout_sec=30, actor=self._rmm_actor())
                if res.get("ok"):
                    _sec.set_isolation_state(DATA_DIR, aid, isolate, str(body.get("reason") or ""), actor=self._rmm_actor())
                self._send_json(HTTPStatus.OK if res.get("ok") else HTTPStatus.BAD_REQUEST, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v56/rmm-agent/ops/canary-deploy":
            try:
                body = self._read_json_body(allow_empty=False) or {}
                aid = str(body.get("agent_id") or "").strip()
                ag = next((a for a in (list_rmm_agents(DATA_DIR).get("agents") or []) if a.get("agent_id") == aid), None)
                if not ag:
                    self._send_json(HTTPStatus.NOT_FOUND, {"ok": False, "error": "Agent not found"})
                    return
                import lannoc_security_ops as _sec
                interp, scr = _sec.build_canary_deploy_script(str(ag.get("os") or "linux"))
                from lannoc_rmm_agent import dispatch_signed_command
                res = dispatch_signed_command(DATA_DIR, aid, scr, shell=interp, script_name="[Security] Deploy Ransomware Canary", timeout_sec=30, actor=self._rmm_actor())
                if res.get("ok"):
                    _sec.mark_canary_deployed(DATA_DIR, aid, str(ag.get("os") or "linux"))
                self._send_json(HTTPStatus.OK if res.get("ok") else HTTPStatus.BAD_REQUEST, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v56/noc/rules/save":
            try:
                import lannoc_noc_pro as _np
                res = _np.save_auto_rule(DATA_DIR, self._read_json_body(allow_empty=False) or {})
                self._send_json(HTTPStatus.OK if res.get("ok") else HTTPStatus.BAD_REQUEST, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v56/noc/rules/delete":
            try:
                import lannoc_noc_pro as _np
                body = self._read_json_body(allow_empty=False) or {}
                res = _np.delete_auto_rule(DATA_DIR, str(body.get("id") or ""))
                self._send_json(HTTPStatus.OK if res.get("ok") else HTTPStatus.NOT_FOUND, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v56/noc/rules/evaluate":
            try:
                import lannoc_noc_pro as _np
                ags = list_rmm_agents(DATA_DIR).get("agents") or []
                results = [_np.evaluate_auto_rules_for_agent(DATA_DIR, a) for a in ags]
                self._send_json(HTTPStatus.OK, {"ok": True, "evaluated": len(results), "matched": sum(1 for r in results if r.get("matched_rules"))})
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v56/noc/probes/save":
            try:
                import lannoc_noc_pro as _np
                res = _np.save_custom_probe(DATA_DIR, self._read_json_body(allow_empty=False) or {})
                self._send_json(HTTPStatus.OK if res.get("ok") else HTTPStatus.BAD_REQUEST, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v56/noc/probes/delete":
            try:
                import lannoc_noc_pro as _np
                body = self._read_json_body(allow_empty=False) or {}
                res = _np.delete_custom_probe(DATA_DIR, str(body.get("id") or ""))
                self._send_json(HTTPStatus.OK if res.get("ok") else HTTPStatus.NOT_FOUND, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v56/noc/quick-jobs/create":
            try:
                body = self._read_json_body(allow_empty=False) or {}
                import lannoc_noc_pro as _np
                from lannoc_rmm_agent import dispatch_signed_command
                ags = {a.get("agent_id"): a for a in (list_rmm_agents(DATA_DIR).get("agents") or []) if a.get("agent_id")}
                res = _np.create_quick_job(
                    DATA_DIR,
                    str(body.get("name") or ""),
                    str(body.get("script") or ""),
                    str(body.get("shell") or "bash"),
                    body.get("target_agent_ids") or [],
                    ags,
                    queue_offline=bool(body.get("queue_offline", True)),
                    dispatch_fn=lambda a_id, scr, sh: dispatch_signed_command(DATA_DIR, a_id, scr, shell=sh, script_name=f"[QuickJob] {body.get('name','')}", timeout_sec=60, actor=self._rmm_actor()),
                )
                self._send_json(HTTPStatus.OK if res.get("ok") else HTTPStatus.BAD_REQUEST, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v82/tenancy/so":
            try:
                import lannoc_enterprise_ops as _eops
                import lannoc_comstore_scale as _csc
                body = self._read_json_body(allow_empty=False) or {}
                res = _eops.update_service_org(DATA_DIR, body)
                _csc.append_compliance_audit(DATA_DIR, self._rmm_actor(), "tenancy.update_so", res["service_org"]["name"])
                self._send_json(HTTPStatus.OK, {"ok": True, "tenancy": res})
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v82/tenancy/scope/save":
            try:
                import lannoc_enterprise_ops as _eops
                import lannoc_comstore_scale as _csc
                body = self._read_json_body(allow_empty=False) or {}
                entry = _eops.upsert_comanaged_scope(DATA_DIR, body)
                _csc.append_compliance_audit(DATA_DIR, self._rmm_actor(), "tenancy.upsert_scope", entry["principal"])
                self._send_json(HTTPStatus.OK, {"ok": True, "scope": entry})
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v82/tenancy/scope/delete":
            try:
                import lannoc_enterprise_ops as _eops
                body = self._read_json_body(allow_empty=False) or {}
                ok = _eops.delete_comanaged_scope(DATA_DIR, str(body.get("id") or ""))
                self._send_json(HTTPStatus.OK if ok else HTTPStatus.NOT_FOUND, {"ok": ok})
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v82/patch-policies/save":
            try:
                import lannoc_enterprise_ops as _eops
                import lannoc_comstore_scale as _csc
                entry = _eops.upsert_patch_policy(DATA_DIR, self._read_json_body(allow_empty=False) or {})
                _csc.append_compliance_audit(DATA_DIR, self._rmm_actor(), "patch.upsert_policy", entry["name"])
                self._send_json(HTTPStatus.OK, {"ok": True, "policy": entry})
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v82/patch-policies/reorder":
            try:
                import lannoc_enterprise_ops as _eops
                body = self._read_json_body(allow_empty=False) or {}
                res = _eops.reorder_patch_policies(DATA_DIR, list(body.get("ordered_ids") or []))
                self._send_json(HTTPStatus.OK, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v82/patch-policies/delete":
            try:
                import lannoc_enterprise_ops as _eops
                body = self._read_json_body(allow_empty=False) or {}
                ok = _eops.delete_patch_policy(DATA_DIR, str(body.get("id") or ""))
                self._send_json(HTTPStatus.OK if ok else HTTPStatus.NOT_FOUND, {"ok": ok})
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v82/patch-policies/evaluate":
            try:
                import lannoc_enterprise_ops as _eops
                res = _eops.evaluate_patch_item(DATA_DIR, self._read_json_body(allow_empty=False) or {})
                self._send_json(HTTPStatus.OK, {"ok": True, **res})
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v82/patch-cache/save":
            try:
                import lannoc_enterprise_ops as _eops
                entry = _eops.upsert_patch_cache_node(DATA_DIR, self._read_json_body(allow_empty=False) or {})
                self._send_json(HTTPStatus.OK, {"ok": True, "cache_node": entry})
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v82/config-compliance/save":
            try:
                import lannoc_enterprise_ops as _eops
                entry = _eops.upsert_compliance_rule(DATA_DIR, self._read_json_body(allow_empty=False) or {})
                self._send_json(HTTPStatus.OK, {"ok": True, "rule": entry})
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v82/config-compliance/delete":
            try:
                import lannoc_enterprise_ops as _eops
                body = self._read_json_body(allow_empty=False) or {}
                ok = _eops.delete_compliance_rule(DATA_DIR, str(body.get("id") or ""))
                self._send_json(HTTPStatus.OK if ok else HTTPStatus.NOT_FOUND, {"ok": ok})
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v86/cve/scan":
            try:
                import lannoc_cve_laps as _p30
                self._send_json(HTTPStatus.OK, _p30.scan_fleet_cves(DATA_DIR))
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v86/cve/patch":
            try:
                import lannoc_cve_laps as _p30
                body = self._read_json_body(allow_empty=False) or {}
                res = _p30.patch_vulnerable_app(
                    DATA_DIR,
                    str(body.get("agent_id") or ""),
                    str(body.get("cve") or ""),
                    actor=self._rmm_actor(),
                )
                self._send_json(HTTPStatus.OK if res.get("ok") else HTTPStatus.BAD_REQUEST, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v86/laps/policy":
            try:
                import lannoc_cve_laps as _p30
                body = self._read_json_body(allow_empty=False) or {}
                res = _p30.save_laps_policy(DATA_DIR, body, actor=self._rmm_actor())
                self._send_json(HTTPStatus.OK, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v86/laps/rotate":
            try:
                body = self._read_json_body(allow_empty=False) or {}
                stp = None
                if _step_up_available():
                    stp = verify_step_up_token(str(self.headers.get("X-LanMap-StepUp-Token") or body.get("step_up_token") or ""))
                    if not stp:
                        self._send_json(HTTPStatus.FORBIDDEN, {"ok": False, "step_up_required": True, "error": "Fresh Step-Up verification is required to rotate LAPS credentials."})
                        return
                import lannoc_cve_laps as _p30
                res = _p30.rotate_laps_password(
                    DATA_DIR,
                    str(body.get("agent_id") or ""),
                    actor=self._rmm_actor(stp),
                    account_override=str(body.get("account") or ""),
                )
                self._send_json(HTTPStatus.OK if res.get("ok") else HTTPStatus.BAD_REQUEST, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v86/laps/reveal":
            try:
                body = self._read_json_body(allow_empty=False) or {}
                stp = None
                if _step_up_available():
                    stp = verify_step_up_token(str(self.headers.get("X-LanMap-StepUp-Token") or body.get("step_up_token") or ""))
                    if not stp:
                        self._send_json(HTTPStatus.FORBIDDEN, {"ok": False, "step_up_required": True, "error": "Fresh Step-Up verification is required to reveal escrowed LAPS passwords."})
                        return
                import lannoc_cve_laps as _p30
                res = _p30.reveal_laps_password(
                    DATA_DIR,
                    str(body.get("agent_id") or ""),
                    actor=self._rmm_actor(stp),
                    reason=str(body.get("reason") or ""),
                )
                self._send_json(HTTPStatus.OK if res.get("ok") else HTTPStatus.NOT_FOUND, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v87/dns/provider/save":
            try:
                import lannoc_dns_control as _dc
                body = self._read_json_body(allow_empty=False) or {}
                res = _dc.save_provider(DATA_DIR, body)
                self._send_json(HTTPStatus.OK if res.get("ok") else HTTPStatus.BAD_REQUEST, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v87/dns/provider/delete":
            try:
                import lannoc_dns_control as _dc
                body = self._read_json_body(allow_empty=False) or {}
                res = _dc.delete_provider(DATA_DIR, str(body.get("id") or body.get("provider_id") or ""))
                self._send_json(HTTPStatus.OK if res.get("ok") else HTTPStatus.BAD_REQUEST, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v87/dns/zone/save":
            try:
                import lannoc_dns_control as _dc
                body = self._read_json_body(allow_empty=False) or {}
                res = _dc.save_zone(DATA_DIR, body)
                self._send_json(HTTPStatus.OK if res.get("ok") else HTTPStatus.BAD_REQUEST, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v87/dns/zone/delete":
            try:
                import lannoc_dns_control as _dc
                body = self._read_json_body(allow_empty=False) or {}
                res = _dc.delete_zone(DATA_DIR, str(body.get("domain") or ""))
                self._send_json(HTTPStatus.OK if res.get("ok") else HTTPStatus.BAD_REQUEST, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v87/dns/zone/import":
            try:
                import lannoc_dns_control as _dc
                body = self._read_json_body(allow_empty=False) or {}
                res = _dc.import_zone(
                    DATA_DIR,
                    str(body.get("provider_id") or ""),
                    str(body.get("domain") or ""),
                    zone_text=str(body.get("zone_text") or ""),
                )
                self._send_json(HTTPStatus.OK if res.get("ok") else HTTPStatus.BAD_REQUEST, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v87/dns/preview":
            try:
                import lannoc_dns_control as _dc
                body = self._read_json_body(allow_empty=True) or {}
                res = _dc.preview_changes(DATA_DIR, domain=str(body.get("domain") or ""), actor=self._rmm_actor())
                self._send_json(HTTPStatus.OK if res.get("ok") else HTTPStatus.BAD_REQUEST, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v87/dns/push":
            try:
                body = self._read_json_body(allow_empty=True) or {}
                if body.get("confirm") is not True:
                    self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "confirm_required": True, "error_key": "v87ErrPushConfirm",
                                                             "error": "Confirm the push first: it changes live DNS records."})
                    return
                stp = None
                if _step_up_available():
                    stp = verify_step_up_token(str(self.headers.get("X-LanMap-StepUp-Token") or body.get("step_up_token") or ""))
                    if not stp:
                        self._send_json(HTTPStatus.FORBIDDEN, {"ok": False, "step_up_required": True, "error_key": "v87StepUpNeeded", "error": "Fresh Step-Up verification is required to push DNS zone changes."})
                        return
                import lannoc_dns_control as _dc
                res = _dc.push_changes(DATA_DIR, domain=str(body.get("domain") or ""), actor=self._rmm_actor(stp))
                self._send_json(HTTPStatus.OK if res.get("ok") else HTTPStatus.BAD_REQUEST, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v87/dns/acme/save":
            try:
                import lannoc_dns_control as _dc
                body = self._read_json_body(allow_empty=False) or {}
                res = _dc.save_acme_cert(DATA_DIR, body)
                self._send_json(HTTPStatus.OK if res.get("ok") else HTTPStatus.BAD_REQUEST, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v87/dns/acme/delete":
            try:
                import lannoc_dns_control as _dc
                body = self._read_json_body(allow_empty=False) or {}
                res = _dc.delete_acme_cert(DATA_DIR, str(body.get("id") or body.get("cert_id") or ""))
                self._send_json(HTTPStatus.OK if res.get("ok") else HTTPStatus.BAD_REQUEST, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v87/dns/acme/renew":
            try:
                body = self._read_json_body(allow_empty=False) or {}
                dry_run = bool(body.get("dry_run", False))
                stp = None
                if not dry_run and _step_up_available():
                    stp = verify_step_up_token(str(self.headers.get("X-LanMap-StepUp-Token") or body.get("step_up_token") or ""))
                    if not stp:
                        self._send_json(HTTPStatus.FORBIDDEN, {"ok": False, "step_up_required": True, "error_key": "v87StepUpNeeded", "error": "Fresh Step-Up verification is required to issue or renew live ACME certificates."})
                        return
                import lannoc_dns_control as _dc
                res = _dc.run_acme_renew(
                    DATA_DIR,
                    str(body.get("id") or body.get("cert_id") or ""),
                    dry_run=dry_run,
                    actor=self._rmm_actor(stp),
                )
                self._send_json(HTTPStatus.OK if res.get("ok") else HTTPStatus.BAD_REQUEST, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v81/noc-pro/probes/poll-now":
            try:
                import lannoc_noc_pro as _np
                res = _np.poll_all_custom_probes(DATA_DIR)
                self._send_json(HTTPStatus.OK, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v82/patch-enterprise/evaluate-now":
            try:
                import lannoc_enterprise_ops as _eops
                res = _eops.run_auto_patch_approval(DATA_DIR, actor=self._rmm_actor())
                self._send_json(HTTPStatus.OK, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v82/patch-enterprise/auto-install":
            try:
                import lannoc_enterprise_ops as _eops
                import lannoc_comstore_scale as _csc
                body = self._read_json_body(allow_empty=False) or {}
                res = _eops.set_patch_auto_install(DATA_DIR, bool(body.get("enabled")))
                _csc.append_compliance_audit(DATA_DIR, self._rmm_actor(), "patch.auto_install", "on" if res["auto_install"] else "off")
                self._send_json(HTTPStatus.OK, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v82/config-compliance/run-scheduled":
            try:
                import lannoc_enterprise_ops as _eops
                res = _eops.run_scheduled_config_compliance(DATA_DIR)
                self._send_json(HTTPStatus.OK, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v82/config-compliance/check":
            try:
                import lannoc_enterprise_ops as _eops
                body = self._read_json_body(allow_empty=False) or {}
                res = _eops.evaluate_config_compliance(
                    DATA_DIR,
                    str(body.get("device_id") or "dev-1"),
                    str(body.get("device_name") or ""),
                    str(body.get("device_type") or "switch"),
                    str(body.get("config_text") or ""),
                    set_as_golden=bool(body.get("set_as_golden", False)),
                )
                self._send_json(HTTPStatus.OK, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v82/comstore/install":
            try:
                import lannoc_comstore_scale as _csc
                body = self._read_json_body(allow_empty=False) or {}
                rec = _csc.record_comstore_deployment(
                    DATA_DIR,
                    str(body.get("item_id") or ""),
                    body.get("target_agent_ids") or [],
                    actor=self._rmm_actor(),
                )
                _csc.append_compliance_audit(DATA_DIR, self._rmm_actor(), "comstore.deploy", rec["item_name"])
                self._send_json(HTTPStatus.OK, {"ok": True, "deployment": rec})
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v82/comstore/policies/save":
            try:
                import lannoc_comstore_scale as _csc
                entry = _csc.upsert_comstore_policy(DATA_DIR, self._read_json_body(allow_empty=False) or {})
                self._send_json(HTTPStatus.OK, {"ok": True, "policy": entry})
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v82/compliance-audit/append":
            try:
                import lannoc_comstore_scale as _csc
                body = self._read_json_body(allow_empty=False) or {}
                rec = _csc.append_compliance_audit(
                    DATA_DIR,
                    self._rmm_actor(),
                    str(body.get("action") or "manual.note"),
                    str(body.get("target") or ""),
                    framework=str(body.get("framework") or "NIS2/ISO27001"),
                    details=body.get("details") if isinstance(body.get("details"), dict) else {},
                )
                self._send_json(HTTPStatus.OK, {"ok": True, "record": rec})
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v82/rd-recording/save":
            try:
                import lannoc_comstore_scale as _csc
                cfg = _csc.update_rd_recording_config(DATA_DIR, self._read_json_body(allow_empty=False) or {})
                _csc.append_compliance_audit(DATA_DIR, self._rmm_actor(), "rd_recording.update", f"enabled={cfg['enabled']}")
                self._send_json(HTTPStatus.OK, {"ok": True, "rd_recording": cfg})
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v82/scale/save":
            try:
                import lannoc_comstore_scale as _csc
                import lannoc_modules as _mods
                active_mods = (_mods.get_modules_config(DATA_DIR).get("modules") or {})
                cfg = _csc.update_scale_config(DATA_DIR, self._read_json_body(allow_empty=False) or {}, active_mods)
                self._send_json(HTTPStatus.OK, {"ok": True, "scale": cfg})
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v82/flow-blocks/test":
            try:
                import lannoc_comstore_scale as _csc
                body = self._read_json_body(allow_empty=False) or {}
                res = _csc.simulate_endpoint_chain(body.get("blocks") or [], body.get("context") or {})
                self._send_json(HTTPStatus.OK, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v56/rmm-agent/ops/containers":
            try:
                body = self._read_json_body(allow_empty=False) or {}
                aid = str(body.get("agent_id") or "").strip()
                act = str(body.get("action") or "list").strip().lower()
                ag = next((a for a in (list_rmm_agents(DATA_DIR).get("agents") or []) if a.get("agent_id") == aid), None)
                if not ag:
                    self._send_json(HTTPStatus.NOT_FOUND, {"ok": False, "error": "Agent not found"})
                    return
                import lannoc_rmm_fleet as _flt
                interp, script_or_err = _flt.build_container_op_script(
                    str(ag.get("os") or "linux"),
                    action=act,
                    container_id=str(body.get("container_id") or ""),
                    image=str(body.get("image") or ""),
                )
                if not interp:
                    self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": script_or_err})
                    return
                from lannoc_rmm_agent import dispatch_signed_command
                res = dispatch_signed_command(DATA_DIR, aid, script_or_err, shell=interp, script_name=f"[Containers] {act}", timeout_sec=60, actor=self._rmm_actor())
                self._send_json(HTTPStatus.OK if res.get("ok") else HTTPStatus.BAD_REQUEST, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v56/rmm-agent/ops/safe-mode":
            try:
                gid = self._rmm_group()
                ok_p, err_p = check_rmm_permission(DATA_DIR, gid, "rmm_scripting")
                if not ok_p:
                    self._send_json(HTTPStatus.FORBIDDEN, {"ok": False, "error": err_p})
                    return
                body = self._read_json_body(allow_empty=False) or {}
                act = str(body.get("action") or "").strip().lower()
                actor = self._rmm_actor()
                if act in ("enter", "exit"):
                    if not _step_up_available():
                        self._send_json(HTTPStatus.FORBIDDEN, {"ok": False, "error": "Changing Windows Safe Mode boot requires an Admin PIN or SSO for confirmation. Set one up under Settings first."})
                        return
                    stp = verify_step_up_token(str(self.headers.get("X-LanMap-StepUp-Token") or body.get("step_up_token") or ""))
                    if not stp:
                        self._send_json(HTTPStatus.FORBIDDEN, {"ok": False, "step_up_required": True, "error": "Fresh Admin PIN or SSO step-up verification is required before rebooting into/out of Safe Mode."})
                        return
                    actor = self._rmm_actor(stp)
                from lannoc_rmm_agent import queue_agent_safe_mode
                res = queue_agent_safe_mode(
                    DATA_DIR,
                    str(body.get("agent_id") or "").strip(),
                    act,
                    delay_sec=int(body.get("delay_sec") or 15),
                    actor=actor,
                )
                self._send_json(HTTPStatus.OK if res.get("ok") else HTTPStatus.BAD_REQUEST, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v56/rmm-agent/ops/identify":
            try:
                gid = self._rmm_group()
                ok_p, err_p = check_rmm_permission(DATA_DIR, gid, "rmm_scripting")
                if not ok_p:
                    self._send_json(HTTPStatus.FORBIDDEN, {"ok": False, "error": err_p})
                    return
                body = self._read_json_body(allow_empty=False) or {}
                from lannoc_rmm_agent import identify_rmm_host
                res = identify_rmm_host(
                    DATA_DIR,
                    str(body.get("agent_id") or "").strip(),
                    int(body.get("duration_sec") or 30),
                    actor=self._rmm_actor(),
                )
                self._send_json(HTTPStatus.OK if res.get("ok") else HTTPStatus.BAD_REQUEST, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v56/rmm-agent/ops/fim-scan":
            try:
                gid = self._rmm_group()
                ok_p, err_p = check_rmm_permission(DATA_DIR, gid, "rmm_scripting")
                if not ok_p:
                    self._send_json(HTTPStatus.FORBIDDEN, {"ok": False, "error": err_p})
                    return
                body = self._read_json_body(allow_empty=False) or {}
                from lannoc_rmm_agent import run_fim_check
                res = run_fim_check(DATA_DIR, str(body.get("agent_id") or "").strip(), body.get("paths"), actor=self._rmm_actor())
                self._send_json(HTTPStatus.OK if res.get("ok") else HTTPStatus.BAD_REQUEST, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v56/rmm-agent/ops/fim-paths":
            try:
                gid = self._rmm_group()
                ok_p, err_p = check_rmm_permission(DATA_DIR, gid, "rmm_scripting")
                if not ok_p:
                    self._send_json(HTTPStatus.FORBIDDEN, {"ok": False, "error": err_p})
                    return
                body = self._read_json_body(allow_empty=False) or {}
                from lannoc_rmm_agent import save_fim_paths
                res = save_fim_paths(
                    DATA_DIR,
                    agent_id=str(body.get("agent_id") or "").strip(),
                    paths=body.get("paths"),
                    actor=self._rmm_actor(),
                    group_id=str(body.get("group_id") or "").strip(),
                )
                self._send_json(HTTPStatus.OK if res.get("ok") else HTTPStatus.BAD_REQUEST, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v56/rmm-agent/ops/fim-accept":
            try:
                gid = self._rmm_group()
                ok_p, err_p = check_rmm_permission(DATA_DIR, gid, "rmm_scripting")
                if not ok_p:
                    self._send_json(HTTPStatus.FORBIDDEN, {"ok": False, "error": err_p})
                    return
                body = self._read_json_body(allow_empty=False) or {}
                from lannoc_rmm_agent import accept_fim_baseline
                res = accept_fim_baseline(DATA_DIR, str(body.get("agent_id") or "").strip(), str(body.get("path") or "").strip(), actor=self._rmm_actor())
                self._send_json(HTTPStatus.OK if res.get("ok") else HTTPStatus.BAD_REQUEST, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v56/rmm-agent/rolling-runs/abort":
            try:
                gid = self._rmm_group()
                ok_p, err_p = check_rmm_permission(DATA_DIR, gid, "rmm_scripting")
                if not ok_p:
                    self._send_json(HTTPStatus.FORBIDDEN, {"ok": False, "error": err_p})
                    return
                body = self._read_json_body(allow_empty=False) or {}
                from lannoc_rmm_agent import abort_rolling_run
                actor = self._rmm_actor(None) if hasattr(self, "_rmm_actor") else "admin"
                res = abort_rolling_run(DATA_DIR, str(body.get("run_id") or ""), actor=actor)
                self._send_json(HTTPStatus.OK if res.get("ok") else HTTPStatus.BAD_REQUEST, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v56/rmm-agent/groups/save":
            try:
                body = self._read_json_body(allow_empty=False) or {}
                res = save_asset_group(DATA_DIR, body)
                self._send_json(HTTPStatus.OK if res.get("ok") else HTTPStatus.BAD_REQUEST, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v56/rmm-agent/groups/delete":
            try:
                body = self._read_json_body(allow_empty=False) or {}
                self._send_json(HTTPStatus.OK, delete_asset_group(DATA_DIR, str(body.get("id") or "")))
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v56/rmm-agent/dispatch-target":
            try:
                body = self._read_json_body(allow_empty=False) or {}
                gid = self._rmm_group()
                ok_p, err_p = check_rmm_permission(DATA_DIR, gid, "rmm_scripting")
                if not ok_p:
                    self._send_json(HTTPStatus.FORBIDDEN, {"ok": False, "error": err_p})
                    return
                stp = None
                if _step_up_available():
                    stp = verify_step_up_token(str(self.headers.get("X-LanMap-StepUp-Token") or body.get("step_up_token") or ""))
                    if not stp:
                        self._send_json(HTTPStatus.FORBIDDEN, {"ok": False, "step_up_required": True, "error": "Fresh Admin PIN or SSO step-up verification is required before running remote scripts."})
                        return
                res = dispatch_to_target(
                    DATA_DIR,
                    target_type=str(body.get("target_type") or "group"),
                    target_id=str(body.get("target_id") or ""),
                    script=str(body.get("script") or ""),
                    shell=str(body.get("shell") or ""),
                    script_name=str(body.get("script_name") or "Group Script"),
                    actor=self._rmm_actor(stp),
                )
                self._send_json(HTTPStatus.OK if res.get("ok") else HTTPStatus.BAD_REQUEST, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v56/rmm-agent/schedules/save":
            try:
                body = self._read_json_body(allow_empty=False) or {}
                res = save_rmm_schedule(DATA_DIR, body)
                self._send_json(HTTPStatus.OK if res.get("ok") else HTTPStatus.BAD_REQUEST, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v56/rmm-agent/schedules/delete":
            try:
                body = self._read_json_body(allow_empty=False) or {}
                self._send_json(HTTPStatus.OK, delete_rmm_schedule(DATA_DIR, str(body.get("id") or "")))
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v56/rmm-agent/schedules/run-now":
            try:
                body = self._read_json_body(allow_empty=False) or {}
                def _run_fl(fid: str) -> dict[str, Any]:
                    with _settings_lock:
                        cur = _read_settings_file()
                    return execute_flow(cur, load_topology(), DATA_DIR, fid, dry_run=False)
                res = run_rmm_schedule_now(DATA_DIR, str(body.get("id") or ""), run_flow_fn=_run_fl)
                self._send_json(HTTPStatus.OK if res.get("ok") else HTTPStatus.BAD_REQUEST, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v56/i18n-overrides":
            try:
                body = self._read_json_body(allow_empty=False) or {}
                with _settings_lock:
                    cur = _read_settings_file()
                    all_ov = cur.get("i18nOverrides")
                    if not isinstance(all_ov, dict):
                        all_ov = {}
                    if isinstance(body.get("all_overrides"), dict):
                        cleaned_all: dict[str, dict[str, str]] = {}
                        for lcode, lmap in body["all_overrides"].items():
                            lc = str(lcode or "").strip().lower()[:12]
                            if lc and isinstance(lmap, dict):
                                cleaned = {str(k)[:120]: str(v)[:1000] for k, v in lmap.items() if str(k).strip() and str(v).strip()}
                                if cleaned:
                                    cleaned_all[lc] = cleaned
                        all_ov = cleaned_all
                    else:
                        lc = str(body.get("lang") or "").strip().lower()[:12]
                        if not lc:
                            raise ValueError("Missing lang")
                        lmap = body.get("overrides") if isinstance(body.get("overrides"), dict) else {}
                        base_map = dict(all_ov.get(lc) or {}) if body.get("merge") else {}
                        for k, v in lmap.items():
                            ks = str(k or "").strip()[:120]
                            vs = str(v or "").strip()[:1000]
                            if not ks:
                                continue
                            if vs:
                                base_map[ks] = vs
                            else:
                                base_map.pop(ks, None)
                        if base_map:
                            all_ov[lc] = base_map
                        else:
                            all_ov.pop(lc, None)
                    cur["i18nOverrides"] = all_ov
                    _write_settings_file(cur)
                self._send_json(HTTPStatus.OK, {"ok": True, "overrides": all_ov})
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v52/probe/enroll-token":
            try:
                body = self._read_json_body(allow_empty=True) or {}
                res = create_probe_enrollment_token(
                    DATA_DIR,
                    site_name=str(body.get("siteName") or ""),
                    subnet=str(body.get("subnet") or ""),
                    ttl_sec=int(body.get("ttlSec") or 900),
                )
                self._send_json(HTTPStatus.OK, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v52/probe/register":
            try:
                body = self._read_json_body() or {}
                src_ip = str((self.client_address or ("",))[0])
                res = register_probe(DATA_DIR, body, source_ip=src_ip)
                self._send_json(HTTPStatus.OK, res)
            except PermissionError as exc:
                self._send_json(HTTPStatus.UNAUTHORIZED, {"ok": False, "error": str(exc)})
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v52/probe/report":
            try:
                auth_h = str(self.headers.get("Authorization") or "").strip()
                bearer = auth_h[7:].strip() if auth_h.lower().startswith("bearer ") else str(self.headers.get("X-Probe-Token") or "").strip()
                probe = authenticate_probe(DATA_DIR, bearer)
                if not probe:
                    self._send_json(HTTPStatus.UNAUTHORIZED, {"ok": False, "error": "Invalid or revoked probe token"})
                    return
                body = self._read_json_body() or {}
                now_iso = datetime.datetime.now().astimezone().isoformat(timespec="seconds")
                src_ip = str((self.client_address or ("",))[0])
                with _scan_lock:
                    topo = load_topology()
                    res = ingest_probe_report(DATA_DIR, topo, str(probe["id"]), body, now_iso, source_ip=src_ip)
                    if res.get("matched", 0) > 0:
                        meta = topo.setdefault("meta", {})
                        meta["version"] = int(meta.get("version") or 1) + 1
                        save_topology(topo)
                try:
                    ag_file = APP_DIR / "modules" / "rmm" / "lannoc-agent.py"
                    if ag_file.exists():
                        import hashlib as _hl
                        res["latestAgentSha256"] = _hl.sha256(ag_file.read_bytes()).hexdigest()
                except Exception:
                    pass
                self._send_json(HTTPStatus.OK, res)
            except PermissionError as exc:
                self._send_json(HTTPStatus.UNAUTHORIZED, {"ok": False, "error": str(exc)})
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v52/probe/import":
            try:
                body = self._read_json_body() or {}
                pid = str(body.get("probeId") or "").strip()
                now_iso = datetime.datetime.now().astimezone().isoformat(timespec="seconds")
                with _scan_lock:
                    topo = load_topology()
                    res = import_probe_hosts(DATA_DIR, topo, pid, now_iso)
                    meta = topo.setdefault("meta", {})
                    meta["version"] = int(meta.get("version") or 1) + 1
                    save_topology(topo)
                self._send_json(HTTPStatus.OK, {**res, "version": meta["version"], "topology": topo})
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v52/probe/update":
            try:
                body = self._read_json_body() or {}
                self._send_json(HTTPStatus.OK, update_probe(DATA_DIR, str(body.get("probeId") or ""), body))
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v52/probe/revoke":
            try:
                body = self._read_json_body() or {}
                res = revoke_probe(DATA_DIR, str(body.get("probeId") or ""), delete=bool(body.get("delete")))
                self._send_json(HTTPStatus.OK, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v52/netbrain/config":
            try:
                body = self._read_json_body() or {}
                with _settings_lock:
                    cur = _read_settings_file()
                    res = save_netbrain_config(cur, body)
                    _write_settings_file(cur)
                self._send_json(HTTPStatus.OK, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v52/netbrain/apply":
            try:
                body = self._read_json_body() or {}
                with _scan_lock:
                    topo = load_topology()
                    res = apply_netbrain_suggestion(topo, str(body.get("nodeId") or ""), str(body.get("category") or ""))
                    meta = topo.setdefault("meta", {})
                    meta["version"] = int(meta.get("version") or 1) + 1
                    save_topology(topo)
                self._send_json(HTTPStatus.OK, {**res, "version": meta["version"], "topology": topo})
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/onboarding/reset":
            try:
                self._read_json_body(allow_empty=True)
                xff = str(self.headers.get("X-Forwarded-For") or "").split(",")[0].strip()
                hint_ips = [
                    self.headers.get("Host") or "",
                    xff,
                    self.headers.get("X-Real-IP") or "",
                    self.client_address[0] if getattr(self, "client_address", None) else "",
                ]
                det_sub, det_gw = detect_local_network(hint_ips=hint_ips)
                with _settings_lock:
                    _write_settings_file({})
                    _apply_runtime_settings_locked({})
                with _scan_lock:
                    _last_new_macs = []
                    blank_topo = _build_blank_topology(subnet_str=det_sub, gw_ip=det_gw, room_name="Network")
                    blank_topo.setdefault("meta", {})["version"] = 1
                    save_topology(blank_topo)
                log("Factory reset completed via Settings -> Reset & Setup Wizard")
                self._send_json(HTTPStatus.OK, {"ok": True, "needsOnboarding": True})
            except Exception as exc:
                self._send_json(HTTPStatus.INTERNAL_SERVER_ERROR, {"ok": False, "error": str(exc)})
            return

        if path == "/api/onboarding/complete":
            try:
                body = self._read_json_body(allow_empty=True) or {}
                action = str(body.get("action") or "blank").strip().lower()
                lang = str(body.get("lang") or "").strip().lower()
                theme = str(body.get("theme") or "").strip().lower()

                with _settings_lock:
                    saved = _read_settings_file()
                    saved["onboardingComplete"] = True
                    ui_prefs = dict(saved.get("uiPreferences") or {}) if isinstance(saved.get("uiPreferences"), dict) else {}
                    if lang in ("en", "fi", "sv", "de", "fr", "cs", "it", "pl", "et", "lv", "lt", "nb", "da", "nl", "el", "bg", "hu", "sk", "sl", "ga", "mt", "uk", "sq", "is", "sr", "es", "pt", "hi", "th", "ko", "ja"):
                        ui_prefs["lang"] = lang
                    if theme in ("charcoal", "dark", "navy", "slate", "paper", "light"):
                        ui_prefs["theme"] = "charcoal" if theme == "dark" else theme
                    saved["uiPreferences"] = ui_prefs
                    _write_settings_file(saved)

                if action == "demo":
                    demo_path = DEMO_TOPOLOGY_PATH
                    if not demo_path.is_file():
                        self._send_json(HTTPStatus.NOT_FOUND, {"ok": False, "error": "modules/demo/demo-topology.json not found"})
                        return
                    demo_topo = json.loads(demo_path.read_text(encoding="utf-8-sig"))
                    with _scan_lock:
                        try:
                            prev_ver = int((load_topology().get("meta") or {}).get("version") or 1)
                        except Exception:
                            prev_ver = 1
                        demo_topo.setdefault("meta", {})["version"] = max(2, prev_ver + 1)
                        save_topology(demo_topo)
                    self._send_json(HTTPStatus.OK, {"ok": True, "action": "demo"})
                    return

                if action in ("scan", "blank"):
                    custom_subnet = str(body.get("subnet") or "").strip()
                    custom_gw = str(body.get("gateway") or "").strip()
                    sub_norm: str | None = None
                    gw_norm: str | None = None
                    if custom_subnet:
                        try:
                            net = ipaddress.IPv4Network(custom_subnet, strict=False)
                            sub_norm = str(net)
                            gw_norm = custom_gw or str(ipaddress.IPv4Address(int(net.network_address) + 1))
                        except ValueError:
                            self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": "Invalid subnet CIDR (e.g. 192.168.0.0/24)"})
                            return
                    else:
                        xff = str(self.headers.get("X-Forwarded-For") or "").split(",")[0].strip()
                        hint_ips = [
                            self.headers.get("Host") or "",
                            xff,
                            self.headers.get("X-Real-IP") or "",
                            self.client_address[0] if getattr(self, "client_address", None) else "",
                        ]
                        sub_norm, auto_gw = detect_local_network(hint_ips=hint_ips)
                        gw_norm = custom_gw or auto_gw
                    with _scan_lock:
                        try:
                            prev_ver = int((load_topology().get("meta") or {}).get("version") or 1)
                        except Exception:
                            prev_ver = 1
                        room_name = str(body.get("roomName") or "").strip() or ONBOARDING_ROOM_NAMES.get(lang, "Network")
                        blank_topo = _build_blank_topology(subnet_str=sub_norm, gw_ip=gw_norm, room_name=room_name)
                        blank_topo.setdefault("meta", {})["version"] = max(2, prev_ver + 1)
                        save_topology(blank_topo)
                    scan_res = None
                    if action == "scan":
                        mac_lookup_opt = bool(body.get("macLookup"))
                        if mac_lookup_opt:
                            with _settings_lock:
                                saved_ml = _read_settings_file()
                                ml_cfg = dict(saved_ml.get("macLookup") or {}) if isinstance(saved_ml.get("macLookup"), dict) else {}
                                ml_cfg["enabled"] = True
                                ml_cfg["autoEnrich"] = True
                                saved_ml["macLookup"] = ml_cfg
                                _write_settings_file(saved_ml)
                                _apply_runtime_settings_locked(saved_ml)
                        scan_res = run_quick_scan(skip_mac_lookup=not mac_lookup_opt, subnet_override=sub_norm)
                        discovered = list((scan_res or {}).get("newMacs") or [])
                        if discovered:
                            with _scan_lock:
                                cur_topo = load_topology()
                                nodes = cur_topo.setdefault("nodes", [])
                                links = cur_topo.setdefault("links", [])
                                existing_ips = {
                                    str(ip_v)
                                    for nd in nodes
                                    for ip_v in (list(nd.get("ips") or []) + ([nd.get("ip")] if nd.get("ip") else []))
                                    if ip_v
                                }
                                existing_ids = {str(nd.get("id") or "") for nd in nodes}
                                cols = 6
                                added_idx = 0
                                for item in discovered:
                                    item_ips = [str(x) for x in (item.get("ips") or []) if x]
                                    if any(ip_v in existing_ips for ip_v in item_ips):
                                        continue
                                    mac_val = str(item.get("mac") or "").strip()
                                    host_val = str(item.get("hostname") or "").strip()
                                    vend_val = str(item.get("vendor") or "").strip()
                                    label = host_val or (f"{vend_val} ({item_ips[0]})" if vend_val and item_ips else (item_ips[0] if item_ips else mac_val or "Device"))
                                    nid_base = re.sub(r"[^a-zA-Z0-9_-]+", "-", (host_val or (item_ips[0] if item_ips else mac_val or "dev"))).strip("-").lower() or "dev"
                                    nid = f"dev-{nid_base}"
                                    suffix = 2
                                    while nid in existing_ids:
                                        nid = f"dev-{nid_base}-{suffix}"
                                        suffix += 1
                                    existing_ids.add(nid)
                                    for ip_v in item_ips:
                                        existing_ips.add(ip_v)
                                    col = added_idx % cols
                                    row = added_idx // cols
                                    nx = 160 + col * 175
                                    ny = 380 + row * 120
                                    added_idx += 1
                                    inf_cat, inf_icon = _infer_category_and_icon(vend_val, host_val)
                                    new_node: dict[str, Any] = {
                                        "id": nid,
                                        "label": label,
                                        "ips": item_ips,
                                        "category": inf_cat,
                                        "room": room_name,
                                        "icon": inf_icon,
                                        "x": nx,
                                        "y": ny,
                                        "online": True,
                                        "pingMs": item.get("pingMs"),
                                        "lastSeen": item.get("seenAt") or "",
                                    }
                                    if mac_val:
                                        new_node["mac"] = mac_val
                                        new_node["macs"] = [mac_val]
                                    if vend_val:
                                        new_node["vendor"] = vend_val
                                    if item.get("macInfo") is not None:
                                        new_node["macInfo"] = item["macInfo"]
                                    nodes.append(new_node)
                                    links.append({"id": f"link-router-{nid}", "from": "router-1", "to": nid, "type": "lan"})
                                cur_topo.setdefault("meta", {})["version"] = int((cur_topo.get("meta") or {}).get("version") or 1) + 1
                                save_topology(cur_topo)
                                _last_new_macs.clear()
                                if isinstance(scan_res, dict):
                                    scan_res["newMacs"] = []
                        threading.Thread(target=_background_enrich_after_onboarding, daemon=True).start()
                    self._send_json(HTTPStatus.OK, {"ok": True, "action": action, "scan": scan_res})
                    return

                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": "Invalid onboarding action"})
            except Exception as exc:
                self._send_json(HTTPStatus.INTERNAL_SERVER_ERROR, {"ok": False, "error": str(exc)})
            return

        if path == "/api/auth/setup":
            self._handle_auth_setup()
            return

        if path == "/api/auth/unlock":
            self._handle_auth_unlock()
            return

        if path == "/api/auth/lock":
            self._handle_auth_lock()
            return

        if path == "/api/auth/set-pin":
            self._handle_auth_set_pin()
            return

        if path == "/api/auth/api-key":
            try:
                token = self.headers.get("X-LanMap-Token")
                if _is_pin_enabled() and not _auth.is_valid_token(token):
                    self._send_json(HTTPStatus.UNAUTHORIZED, {"ok": False, "error": "Unlock Admin PIN first to manage API keys"})
                    return
                body = self._read_json_body(allow_empty=True) or {}
                action = str(body.get("action") or "generate").strip().lower()
                with _settings_lock:
                    saved = _read_settings_file()
                    sec = dict(saved.get("security") or {}) if isinstance(saved.get("security"), dict) else {}
                    if action == "revoke":
                        sec["apiKeyHash"] = ""
                        sec["apiKeyPrefix"] = ""
                        saved["security"] = sec
                        _write_settings_file(saved)
                        _apply_runtime_settings_locked(saved)
                        self._send_json(HTTPStatus.OK, {"ok": True, "hasApiKey": False, "apiKeyPrefix": ""})
                        return
                    new_key = "lm_" + secrets.token_urlsafe(24)
                    sec["apiKeyHash"] = _auth.hash_api_key(new_key)
                    sec["apiKeyPrefix"] = new_key[:10]
                    saved["security"] = sec
                    _write_settings_file(saved)
                    _apply_runtime_settings_locked(saved)
                self._send_json(HTTPStatus.OK, {"ok": True, "apiKey": new_key, "apiKeyPrefix": new_key[:10], "hasApiKey": True})
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/v1/scan":
            self._handle_quick_scan()
            return

        if path == "/api/v1/webhook/event":
            try:
                body = self._read_json_body(allow_empty=False) or {}
                nid = str(body.get("nodeId") or "external").strip()
                title = str(body.get("title") or "External Event").strip()
                detail = str(body.get("detail") or "").strip()
                kind = str(body.get("kind") or "info").strip()
                now_iso = datetime.datetime.now().astimezone().isoformat(timespec="seconds")
                _history.add_event(kind, nid, title, detail, now_iso, persist=True)
                self._send_json(HTTPStatus.OK, {"ok": True, "ts": now_iso})
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path.startswith("/api/v1/devices/") and path.endswith("/wol"):
            tok = str(self.headers.get("X-LanMap-Token") or "").strip()
            auth_hdr = str(self.headers.get("Authorization") or "")
            api_key = str(self.headers.get("X-Api-Key") or (auth_hdr[7:].strip() if auth_hdr.lower().startswith("bearer ") else "")).strip()
            with _settings_lock:
                _s_wol = _read_settings_file()
            _bm_u = bm_get_session_user(_s_wol, tok) if tok else None
            _wol_ok = bool(
                (tok and _auth.is_valid_token(tok))
                or (api_key and _auth.is_valid_api_key(api_key))
                or (_bm_u and ("*" in (_bm_u.get("permissions") or []) or "devices:power" in (_bm_u.get("permissions") or []) or "admin" in [str(g).lower() for g in (_bm_u.get("groups") or [])]))
            )
            if not _wol_ok:
                self._send_json(HTTPStatus.FORBIDDEN, {"ok": False, "error": "Admin PIN or devices:power permission required"})
                return
            try:
                dev_id = urllib.parse.unquote(path[len("/api/v1/devices/"):-len("/wol")]).strip("/")
                topo = load_topology()
                node = next((n for n in (topo.get("nodes") or []) if isinstance(n, dict) and (n.get("id") == dev_id or str(n.get("label") or "").lower() == dev_id.lower())), None)
                if not node or not node.get("mac"):
                    self._send_json(HTTPStatus.NOT_FOUND, {"ok": False, "error": f"Device or MAC not found for {dev_id}"})
                    return
                mac = str(node["mac"]).strip()
                send_wol_magic_packet(mac)
                self._send_json(HTTPStatus.OK, {"ok": True, "id": node.get("id"), "mac": mac})
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/diagnostics":
            self._handle_diagnostics()
            return

        if path == "/api/docker-containers":
            try:
                body = self._read_json_body(allow_empty=True)
                ip_val = body.get("ip", "") if isinstance(body, dict) else ""
                self._send_json(HTTPStatus.OK, _opsf.fetch_docker_containers(ip_val, _get_raw_integrations_settings()))
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/isp-speedtest":
            try:
                body = self._read_json_body(allow_empty=True) or {}
                hist_path = str(Path(TOPOLOGY_PATH).parent / "isp-speed.json")
                sample_only = body.get("action") == "history"
                st_cfg = _read_settings_file().get("speedtestTracker")
                if not sample_only and isinstance(st_cfg, dict) and st_cfg.get("useForIspTest") and st_cfg.get("host"):
                    res = fetch_speedtest_tracker(
                        str(st_cfg.get("host")),
                        port=_parse_port(st_cfg.get("port", 80), 80),
                        use_https=bool(st_cfg.get("https", False)),
                        token=str(st_cfg.get("token") or ""),
                        history_path=hist_path,
                    )
                    self._send_json(HTTPStatus.OK, res)
                else:
                    self._send_json(HTTPStatus.OK, run_isp_speedtest(hist_path, sample_only=sample_only))
            except Exception as exc:
                self._send_json(HTTPStatus.OK, {"ok": False, "error": str(exc)})
            return

        if path == "/api/cloud-backup":
            self._send_json(HTTPStatus.OK, cloud_backup_gdrive(str(Path(TOPOLOGY_PATH).parent), _get_gdrive_cfg()))
            return

        if path == "/api/cloud-backup/test":
            try:
                body = self._read_json_body(allow_empty=True) or {}
                cfg = _get_gdrive_cfg()
                if isinstance(body, dict) and isinstance(body.get("googleDrive"), dict):
                    ov = body["googleDrive"]
                    for k in ("clientId", "clientSecret", "refreshToken", "accessToken", "folderId"):
                        if str(ov.get(k) or "").strip():
                            cfg[k] = str(ov[k]).strip()
                self._send_json(HTTPStatus.OK, test_gdrive_connection(cfg))
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/discover-services":
            try:
                found = discover_ssdp_services(1.5)
                self._send_json(HTTPStatus.OK, {"ok": True, "found": found})
            except Exception as exc:
                self._send_json(HTTPStatus.OK, {"ok": False, "found": [], "error": str(exc)})
            return

        if path == "/api/alerts/digest":
            try:
                topo = load_topology()
                msg = build_digest_summary(topo, _wan_latency.snapshot())
                now_iso = datetime.datetime.now().astimezone().isoformat(timespec="seconds")
                _alerts.notify("digest", "digest", "LanMap Homelab Digest", msg, now_iso)
                self._send_json(HTTPStatus.OK, {"ok": True, "summary": msg})
            except Exception as exc:
                self._send_json(HTTPStatus.OK, {"ok": False, "error": str(exc)})
            return

        if path == "/api/node-metrics":
            self._handle_node_metrics()
            return

        if path == "/api/images":
            self._handle_upload_image()
            return

        if path == "/api/images/delete":
            self._handle_delete_image()
            return

        if path == "/api/quick-scan":
            self._handle_quick_scan()
            return

        if path == "/api/asus-sync":
            self._handle_asus_sync()
            return

        if path == "/api/service-check":
            self._handle_service_check()
            return

        if path == "/api/backups":
            self._handle_create_backup()
            return

        if path == "/api/backups/restore":
            self._handle_restore_backup()
            return

        if path == "/api/backups/offsite-config":
            try:
                body = self._read_json_body(allow_empty=False) or {}
                from lannoc_backup_offsite import save_offsite_config
                res = save_offsite_config(DATA_DIR, body)
                self._send_json(HTTPStatus.OK if res.get("ok") else HTTPStatus.BAD_REQUEST, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/backups/offsite-sync":
            try:
                from lannoc_backup_offsite import sync_backup_offsite
                with _scan_lock:
                    topo = load_topology()
                res = sync_backup_offsite(DATA_DIR, topo, force=True)
                self._send_json(HTTPStatus.OK if res.get("ok") else HTTPStatus.BAD_REQUEST, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/alerts/test":
            self._handle_test_alert()
            return

        if path == "/api/alerts/ack":
            try:
                body = self._read_json_body(allow_empty=True)
                aid = str(body.get("id") or "").strip() if isinstance(body, dict) else ""
                ok = _history.acknowledge_alert(aid) if aid else False
                self._send_json(HTTPStatus.OK if ok else HTTPStatus.NOT_FOUND, {"ok": ok})
            except ValueError as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            except Exception as exc:
                self._send_json(HTTPStatus.INTERNAL_SERVER_ERROR, {"ok": False, "error": str(exc)})
            return

        if path in ("/api/domains-certs", "/api/domains-certs/check"):
            try:
                body = self._read_json_body(allow_empty=True)
                with _settings_lock:
                    saved = _read_settings_file()
                    items = body.get("items") if (path == "/api/domains-certs" and isinstance(body, dict) and isinstance(body.get("items"), list)) else (saved.get("trackedDomainsCerts") or [])
                    res = check_tracked_items(items)
                    saved["trackedDomainsCerts"] = res["items"]
                    _write_settings_file(saved)
                now_iso = datetime.datetime.now().astimezone().isoformat(timespec="seconds")
                for exp in (res.get("expiring") or []):
                    _alerts.notify("tls_expiring", exp.get("target", ""), exp.get("target", ""), f"{str(exp.get('type','')).upper()} {exp.get('target')} expires in {exp.get('daysLeft')}d", now_iso)
                self._send_json(HTTPStatus.OK, res)
            except Exception as exc:
                self._send_json(HTTPStatus.INTERNAL_SERVER_ERROR, {"ok": False, "error": str(exc)})
            return

        if path == "/api/reports/settings":
            try:
                body = self._read_json_body(allow_empty=True) or {}
                with _settings_lock:
                    saved = _read_settings_file()
                    rep = dict(saved.get("reports") or {}) if isinstance(saved.get("reports"), dict) else {}
                    for k in ("enabled", "provider", "mode", "format", "scheduleHours", "to", "from", "smtpHost", "smtpPort", "username", "clientId", "tenantId"):
                        if k in body:
                            rep[k] = body[k]
                    if body.get("password"):
                        rep["password"] = str(body["password"])
                    if body.get("clientSecret"):
                        rep["clientSecret"] = str(body["clientSecret"])
                    saved["reports"] = rep
                    _write_settings_file(saved)
                self._send_json(HTTPStatus.OK, {"ok": True})
            except Exception as exc:
                self._send_json(HTTPStatus.INTERNAL_SERVER_ERROR, {"ok": False, "error": str(exc)})
            return

        if path == "/api/reports/send":
            try:
                body = self._read_json_body(allow_empty=True) or {}
                saved = _read_settings_file()
                rep = dict(saved.get("reports") or {}) if isinstance(saved.get("reports"), dict) else {}
                mode = str(body.get("mode") or rep.get("mode") or "executive").strip().lower()
                fmt = str(body.get("format") or rep.get("format") or "pdf").strip().lower()
                topo = load_topology()
                hist = _history.get_payload()
                tracked = saved.get("trackedDomainsCerts") if isinstance(saved.get("trackedDomainsCerts"), list) else []
                wan_lat = (_wan_latency.snapshot() or None)
                base_path = str(Path(TOPOLOGY_PATH).parent / "baseline.json")
                bdiff = diff_golden_baseline(base_path, topo) if os.path.exists(base_path) else None
                atts = []
                if fmt in ("pdf", "both"):
                    atts.append((f"lannoc-{mode}-report.pdf", "application/pdf", build_pdf_report(topo, mode, hist, bdiff, tracked, wan_lat)))
                if fmt in ("xml", "both"):
                    atts.append((f"lannoc-{mode}-report.xml", "application/xml", build_xml_report(topo, mode, hist, bdiff, tracked, wan_lat)))
                subj = f"[Z9 Control Center] {mode.title()} Network Report"
                res = send_report_email(rep, subj, f"Attached is your automated Z9 Control Center {mode} report.", atts)
                with _settings_lock:
                    s2 = _read_settings_file()
                    r2 = dict(s2.get("reports") or {}) if isinstance(s2.get("reports"), dict) else {}
                    if res.get("ok"):
                        r2["lastSentAt"] = datetime.datetime.now().astimezone().isoformat(timespec="seconds")
                        r2["lastError"] = ""
                    else:
                        r2["lastError"] = str(res.get("error") or "")
                    s2["reports"] = r2
                    _write_settings_file(s2)
                self._send_json(HTTPStatus.OK if res.get("ok") else HTTPStatus.BAD_REQUEST, res)
            except Exception as exc:
                self._send_json(HTTPStatus.INTERNAL_SERVER_ERROR, {"ok": False, "error": str(exc)})
            return

        if path == "/api/mac-enrich":
            self._handle_mac_enrich()
            return

        if path == "/api/mac-cache/clear":
            self._handle_mac_cache_clear()
            return

        if path == "/api/dirigera/pair/start":
            self._handle_dirigera_pair_start()
            return

        if path == "/api/dirigera/pair/complete":
            self._handle_dirigera_pair_complete()
            return

        if path == "/api/dirigera/test":
            self._handle_dirigera_test()
            return

        if path == "/api/dirigera/sync":
            self._handle_dirigera_sync()
            return

        if path == "/api/dirigera/clear-nodes":
            self._handle_dirigera_clear_nodes()
            return

        if path == "/api/hue/discover":
            self._handle_hue_discover()
            return

        if path == "/api/hue/pair":
            self._handle_hue_pair()
            return

        if path == "/api/hue/test":
            self._handle_hue_test()
            return

        if path == "/api/hue/sync":
            self._handle_hue_sync()
            return

        if path == "/api/hue/clear-nodes":
            self._handle_hue_clear_nodes()
            return

        if path == "/api/sagemcom/test":
            self._handle_sagemcom_test()
            return

        if path == "/api/sagemcom/sync":
            self._handle_sagemcom_sync()
            return

        if path == "/api/snmp/test":
            self._handle_snmp_test()
            return

        if path == "/api/snmp/sync":
            self._handle_snmp_sync()
            return

        if path == "/api/lldp/discover":
            self._handle_lldp_discover()
            return

        if path == "/api/ilo/test":
            self._handle_ilo_test()
            return

        if path == "/api/ilo/sync":
            self._handle_ilo_sync()
            return

        if path == "/api/swos/test":
            self._handle_swos_test()
            return

        if path == "/api/swos/sync":
            self._handle_swos_sync()
            return

        if path == "/api/routeros/test":
            self._handle_routeros_test()
            return

        if path == "/api/routeros/sync":
            self._handle_routeros_sync()
            return

        if path == "/api/nebula/test":
            self._handle_nebula_test()
            return

        if path == "/api/nebula/sync":
            self._handle_nebula_sync()
            return

        if path == "/api/aruba/test":
            self._handle_aruba_test()
            return

        if path == "/api/aruba/sync":
            self._handle_aruba_sync()
            return

        if path == "/api/aruba-central/test":
            self._handle_aruba_central_test()
            return

        if path == "/api/aruba-central/sync":
            self._handle_aruba_central_sync()
            return

        if path == "/api/homey/test":
            self._handle_homey_test()
            return

        if path == "/api/homey/sync":
            self._handle_homey_sync()
            return

        if path == "/api/homey/clear-nodes":
            self._handle_homey_clear_nodes()
            return

        if path == "/api/speedtest-tracker/test":
            self._handle_speedtest_tracker(sync=False)
            return

        if path == "/api/speedtest-tracker/sync":
            self._handle_speedtest_tracker(sync=True)
            return

        if path == "/api/import-bundle":
            self._handle_import_bundle()
            return

        if path == "/api/ha/test":
            self._handle_ha_test()
            return

        if path == "/api/ha/sync":
            self._handle_ha_sync()
            return

        if path == "/api/ha/clear-nodes":
            self._handle_ha_clear_nodes()
            return

        if path == "/api/ha/mdns-discover":
            self._handle_ha_mdns()
            return

        if path == "/api/ha/publish-sensors":
            self._handle_ha_publish_sensors()
            return

        if path == "/api/baseline":
            try:
                body = self._read_json_body(allow_empty=True)
                action = str(body.get("action") or "diff").strip().lower() if isinstance(body, dict) else "diff"
                base_path = str(Path(TOPOLOGY_PATH).parent / "baseline.json")
                topo = load_topology()
                if action == "save":
                    self._send_json(HTTPStatus.OK, save_golden_baseline(base_path, topo))
                else:
                    self._send_json(HTTPStatus.OK, diff_golden_baseline(base_path, topo))
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/vpn-peers":
            self._send_json(HTTPStatus.OK, fetch_vpn_peers())
            return

        if path == "/api/dns-guard":
            try:
                body = self._read_json_body(allow_empty=True)
                saved_s = _read_settings_file()
                cfg = body if isinstance(body, dict) and body.get("url") else (saved_s.get("dnsGuard") or {})
                if not (isinstance(cfg, dict) and cfg.get("url")) and str(saved_s.get("dnsBlockerProvider") or "none") in ("adguard", "pihole"):
                    # The DNS settings card now saves dnsBlocker*; build the same config from it.
                    prov = str(saved_s.get("dnsBlockerProvider"))
                    usr, sec = str(saved_s.get("dnsBlockerUser") or ""), str(saved_s.get("dnsBlockerSecret") or "")
                    cfg = {"type": prov, "url": str(saved_s.get("dnsBlockerUrl") or ""), "token": f"{usr}:{sec}" if prov == "adguard" and usr else sec}
                self._send_json(HTTPStatus.OK, fetch_dns_guard_stats(cfg))
            except Exception as exc:
                self._send_json(HTTPStatus.OK, {"ok": False, "error": str(exc)})
            return

        if path == "/api/ups-status":
            try:
                body = self._read_json_body(allow_empty=True) or {}
                res = fetch_nut_ups(body.get("ip", ""), body.get("port", 3493), body.get("upsName", "ups"))
                self._send_json(HTTPStatus.OK, res)
            except Exception as exc:
                self._send_json(HTTPStatus.OK, {"ok": False, "error": str(exc)})
            return

        if path == "/api/integrations/test":
            try:
                body = self._read_json_body(allow_empty=True) or {}
                kind = str(body.get("kind") or "").strip().lower()
                raw_int = _get_raw_integrations_settings()
                if kind == "prusa":
                    host = str(body.get("host") or raw_int.get("prusaHost") or "").strip()
                    key = str(body.get("apiKey") or raw_int.get("prusaApiKey") or "").strip()
                elif kind == "truenas":
                    host = str(body.get("host") or raw_int.get("truenasHost") or "").strip()
                    key = str(body.get("apiKey") or raw_int.get("truenasApiKey") or "").strip()
                elif kind == "windows":
                    host = str(body.get("host") or raw_int.get("windowsHost") or "").strip()
                    key = str(body.get("apiKey") or raw_int.get("windowsPass") or "").strip()
                    wport = int(body.get("port") or raw_int.get("windowsPort") or 22)
                    wuser = str(body.get("user") or raw_int.get("windowsUser") or "").strip()
                    first_host = re.split(r"[,;\s]+", host)[0] if host else ""
                    self._send_json(HTTPStatus.OK, test_integration_connection(kind, first_host, key, port=wport, user=wuser))
                    return
                else:
                    self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": "Invalid integration kind"})
                    return
                self._send_json(HTTPStatus.OK, test_integration_connection(kind, host, key))
            except Exception as exc:
                self._send_json(HTTPStatus.OK, {"ok": False, "error": str(exc)})
            return

        if path == "/api/power-action":
            try:
                body = self._read_json_body(allow_empty=False)
                kind = str(body.get("kind") or "").strip().lower()
                host = str(body.get("host") or "").strip()
                action = str(body.get("action") or "").strip().lower()
                raw_int = _get_raw_integrations_settings()
                if kind == "windows":
                    res = remote_power_action(kind, host, action, user=str(raw_int.get("windowsUser") or ""), secret=str(raw_int.get("windowsPass") or ""), port=int(raw_int.get("windowsPort") or 22))
                elif kind == "truenas":
                    res = remote_power_action(kind, host, action, secret=str(raw_int.get("truenasApiKey") or ""))
                else:
                    res = {"ok": False, "error": "Unsupported power kind"}
                self._send_json(HTTPStatus.OK, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/settings":
            try:
                length = int(self.headers.get("Content-Length", "0"))
                raw = self.rfile.read(length) if length > 0 else b"{}"
                body = json.loads(raw.decode("utf-8"))
                if not isinstance(body, dict):
                    self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": "Invalid settings JSON"})
                    return
                res = update_runtime_settings(body)
                self._send_json(HTTPStatus.OK, res)
            except ValueError as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            except Exception as exc:
                log(f"Settings update error: {exc}")
                self._send_json(HTTPStatus.INTERNAL_SERVER_ERROR, {"ok": False, "error": str(exc)})
            return

        if path == "/api/asus-test":
            try:
                if not _asus or not AsusConfig:
                    self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": "ASUS client module is unavailable"})
                    return
                length = int(self.headers.get("Content-Length", "0"))
                raw = self.rfile.read(length) if length > 0 else b"{}"
                body = json.loads(raw.decode("utf-8")) if raw.strip() else {}
                inc = body.get("asus") if isinstance(body, dict) and isinstance(body.get("asus"), dict) else (
                    body if isinstance(body, dict) else {}
                )
                cur_cfg = _asus.cfg
                https = bool(inc["https"]) if "https" in inc else cur_cfg.https
                port = _parse_port(inc["port"], 8443 if https else 80) if "port" in inc else cur_cfg.port
                pw = "" if inc.get("clearPassword") is True else (
                    str(inc["password"])
                    if ("password" in inc and inc["password"] is not None and str(inc["password"]) != "")
                    else cur_cfg.password
                )
                test_cfg = AsusConfig(
                    host=str(inc["host"] or "").strip() if "host" in inc else cur_cfg.host,
                    https=https,
                    port=port,
                    verify_ssl=bool(inc["verifySsl"]) if "verifySsl" in inc else cur_cfg.verify_ssl,
                    user=(str(inc["user"] or "").strip() or "admin") if "user" in inc else cur_cfg.user,
                    password=pw,
                    timeout_sec=cur_cfg.timeout_sec,
                    auto_roam=bool(inc["autoRoam"]) if "autoRoam" in inc else cur_cfg.auto_roam,
                )
                res = _asus.test_connection(test_cfg)
                self._send_json(HTTPStatus.OK, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/save-topology":
            try:
                length = int(self.headers.get("Content-Length", "0"))
                raw = self.rfile.read(length)
                topo = json.loads(raw.decode("utf-8"))
                if not isinstance(topo, dict) or not isinstance(topo.get("nodes"), list) or not isinstance(topo.get("links"), list):
                    self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": "Invalid topology JSON"})
                    return
                with _scan_lock:
                    meta = topo.setdefault("meta", {})
                    meta["version"] = int(meta.get("version") or 1) + 1
                    with _settings_lock:
                        _bm_saved = _read_settings_file()
                    if (_bm_saved.get("businessMode") or {}).get("enabled"):
                        _bm_user = bm_get_session_user(_bm_saved, self.headers.get("X-LanMap-Token"))
                        try:
                            new_pg_v = pg_save_topology(
                                _bm_saved,
                                topo,
                                expected_version=meta.get("pgVersion"),
                                username=(_bm_user or {}).get("username", "admin"),
                                user_id=(_bm_user or {}).get("id"),
                            )
                            if new_pg_v is not None:
                                meta["pgVersion"] = new_pg_v
                                _bm_last_update_event["pgVersion"] = new_pg_v
                                _bm_last_update_event["updatedBy"] = (_bm_user or {}).get("username", "admin")
                                _bm_last_update_event["ts"] = time.time()
                        except RuntimeError as ce:
                            if str(ce).startswith("CONFLICT:"):
                                self._send_json(HTTPStatus.CONFLICT, {"ok": False, "conflict": True, "error": str(ce)})
                                return
                            raise
                    save_topology(topo)
                    _backups.create_backup(topo, label="save")
                    known_macs: set[str] = set()
                    for n in topo.get("nodes", []):
                        for m in get_node_mac_list(n):
                            known_macs.add(m)
                    _last_new_macs = [d for d in _last_new_macs if d.get("mac") not in known_macs]
                log(f"Saved topology v{meta['version']} ({len(topo['nodes'])} nodes, {len(topo['links'])} links)")
                self._send_json(HTTPStatus.OK, {
                    "ok": True,
                    "version": meta["version"],
                    "savedAt": datetime.datetime.now().astimezone().isoformat(timespec="seconds"),
                })
            except Exception as exc:
                self._send_json(HTTPStatus.INTERNAL_SERVER_ERROR, {"ok": False, "error": str(exc)})
            return

        if path == "/api/wol":
            try:
                length = int(self.headers.get("Content-Length", "0"))
                raw = self.rfile.read(length) if length > 0 else b"{}"
                body = json.loads(raw.decode("utf-8"))
                topo = load_topology()
                subnet_str = SUBNET_OVERRIDE or topo.get("meta", {}).get("subnet") or "192.168.0.0/24"

                macs_to_wake: list[str] = []
                if body.get("mac"):
                    for part in re.split(r"[/,;\s]+", str(body["mac"])):
                        nm = normalize_mac(part)
                        if nm and nm not in macs_to_wake:
                            macs_to_wake.append(nm)
                elif body.get("nodeId"):
                    for n in topo.get("nodes", []):
                        if n.get("id") == body["nodeId"]:
                            macs_to_wake = get_node_mac_list(n)
                            break

                if not macs_to_wake:
                    self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": "No valid MAC address provided"})
                    return

                sent_results = []
                for m in macs_to_wake:
                    dests = send_wol(m, subnet_str)
                    sent_results.append({"mac": m, "targets": dests})
                log(f"Sent Wake-on-LAN packet to {', '.join(macs_to_wake)}")
                self._send_json(HTTPStatus.OK, {"ok": True, "sent": sent_results})
            except Exception as exc:
                self._send_json(HTTPStatus.INTERNAL_SERVER_ERROR, {"ok": False, "error": str(exc)})
            return

        if path == "/api/noc/deep-ports":
            try:
                body = self._read_json_body(allow_empty=True) or {}
                if body.get("action") == "cancel":
                    ok = cancel_deep_port_scan(str(body.get("jobId") or ""))
                    self._send_json(HTTPStatus.OK, {"ok": ok})
                else:
                    job = start_deep_port_scan(body.get("ip", ""), str(body.get("profile") or "deep"))
                    self._send_json(HTTPStatus.OK, {"ok": True, **job})
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/noc/rogue":
            try:
                body = self._read_json_body(allow_empty=True) or {}
                self._send_json(HTTPStatus.OK, update_rogue_mac(DATA_DIR, str(body.get("mac") or ""), str(body.get("action") or "ack")))
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/noc/snmp-bandwidth":
            try:
                body = self._read_json_body(allow_empty=True) or {}
                res = fetch_snmp_bandwidth(str(body.get("ip") or ""), str(body.get("community") or "public"), int(body.get("port") or 161))
                self._send_json(HTTPStatus.OK, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/noc/maintenance":
            try:
                body = self._read_json_body(allow_empty=True) or {}
                saved = save_maintenance_windows(DATA_DIR, body.get("windows") or [])
                self._send_json(HTTPStatus.OK, {"ok": True, "windows": saved})
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/noc/ups-probe":
            try:
                body = self._read_json_body(allow_empty=True) or {}
                proto = str(body.get("protocol") or "nut").strip().lower()
                host_v = str(body.get("ip") or body.get("host") or "").strip()
                if proto == "snmp":
                    res = fetch_snmp_ups(host_v, str(body.get("community") or "public"), int(body.get("port") or 161))
                elif proto == "apcupsd":
                    res = fetch_apcupsd_nis(host_v, int(body.get("port") or 3551))
                elif proto == "apc_smart":
                    res = fetch_apc_smart_protocol(host_v, int(body.get("port") or 3000))
                else:
                    res = fetch_nut_ups(host_v, int(body.get("port") or 3493), str(body.get("upsName") or "ups"))
                self._send_json(HTTPStatus.OK, res)
            except Exception as exc:
                self._send_json(HTTPStatus.OK, {"ok": False, "error": str(exc)})
            return

        if path == "/api/noc/ups-mappings":
            try:
                body = self._read_json_body(allow_empty=True) or {}
                mappings = save_ups_power_mappings(DATA_DIR, str(body.get("upsId") or ""), list(body.get("nodeIds") or []))
                self._send_json(HTTPStatus.OK, {"ok": True, "mappings": mappings})
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/noc/proxmox":
            try:
                body = self._read_json_body(allow_empty=True) or {}
                res = fetch_proxmox_resources(
                    str(body.get("host") or ""),
                    str(body.get("tokenId") or ""),
                    str(body.get("tokenSecret") or ""),
                    int(body.get("port") or 8006),
                    bool(body.get("verifySsl", False)),
                )
                self._send_json(HTTPStatus.OK, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/noc/config-backups":
            try:
                body = self._read_json_body(allow_empty=True) or {}
                act = str(body.get("action") or "backup").strip().lower()
                nid = str(body.get("nodeId") or "")
                if act == "diff":
                    res = diff_config_backups(DATA_DIR, nid, str(body.get("fileA") or ""), str(body.get("fileB") or ""))
                else:
                    res = backup_device_config(
                        DATA_DIR,
                        nid,
                        str(body.get("ip") or ""),
                        str(body.get("kind") or "routeros"),
                        str(body.get("username") or ""),
                        str(body.get("password") or ""),
                        int(body.get("port") or 22),
                    )
                self._send_json(HTTPStatus.OK, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/noc/saved-views":
            try:
                body = self._read_json_body(allow_empty=True) or {}
                views = save_saved_views(DATA_DIR, list(body.get("views") or []))
                self._send_json(HTTPStatus.OK, {"ok": True, "views": views})
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/noc/guest-tokens":
            try:
                body = self._read_json_body(allow_empty=True) or {}
                if body.get("action") == "revoke":
                    res = revoke_guest_token(DATA_DIR, str(body.get("id") or ""))
                else:
                    res = create_guest_token(DATA_DIR, str(body.get("label") or "Read-Only Guest"))
                self._send_json(HTTPStatus.OK, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/noc/vendor-probe":
            try:
                body = self._read_json_body(allow_empty=True) or {}
                self._send_json(HTTPStatus.OK, dispatch_vendor_probe(body))
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/noc/vendor-configs":
            try:
                body = self._read_json_body(allow_empty=True) or {}
                saved = save_vendor_configs(DATA_DIR, list(body.get("configs") or []))
                self._send_json(HTTPStatus.OK, {"ok": True, "configs": saved})
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/noc/vendor-poll":
            try:
                self._send_json(HTTPStatus.OK, poll_all_vendor_configs(DATA_DIR))
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/noc/syslog":
            try:
                body = self._read_json_body(allow_empty=True) or {}
                act = str(body.get("action") or "start").strip().lower()
                if act == "stop":
                    res = stop_syslog_trap_listeners()
                elif act == "clear":
                    res = clear_syslog_traps(DATA_DIR)
                elif act == "test":
                    res = emit_test_syslog_trap(DATA_DIR, (load_topology() or {}).get("nodes") or [])
                else:
                    res = start_syslog_trap_listeners(
                        DATA_DIR,
                        load_topology,
                        int(body.get("syslogPort") or 5140),
                        int(body.get("trapPort") or 1620),
                    )
                self._send_json(HTTPStatus.OK, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/noc/config-schedules":
            try:
                body = self._read_json_body(allow_empty=True) or {}
                if body.get("action") == "run":
                    res = run_due_config_backups(DATA_DIR, _alerts.notify)
                else:
                    res = {"ok": True, "schedules": save_config_schedules(DATA_DIR, list(body.get("schedules") or []))}
                self._send_json(HTTPStatus.OK, res)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        self._send_json(HTTPStatus.NOT_FOUND, {"ok": False, "error": "Unknown endpoint"})

    def _handle_quick_scan(self) -> None:
        try:
            res = run_quick_scan()
            self._send_json(HTTPStatus.OK, res)
        except Exception as exc:
            log(f"Quick scan error: {exc}")
            self._send_json(HTTPStatus.INTERNAL_SERVER_ERROR, {"ok": False, "error": str(exc)})

    def _handle_asus_sync(self) -> None:
        try:
            res = run_asus_sync()
            status = HTTPStatus.OK if res.get("ok") else HTTPStatus.BAD_REQUEST
            self._send_json(status, res)
        except Exception as exc:
            log(f"ASUS sync error: {exc}")
            self._send_json(HTTPStatus.INTERNAL_SERVER_ERROR, {"ok": False, "configured": True, "error": str(exc)})

    def _handle_asus_stream(self) -> None:
        self.close_connection = True
        try:
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Cache-Control", "no-cache")
            self.send_header("Connection", "keep-alive")
            self.send_header("X-Accel-Buffering", "no")
            self._send_cors_headers()
            self.end_headers()
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError, OSError):
            return

        while not _stop_event.is_set():
            payload = _get_asus_live_payload()
            msg = f"event: stats\ndata: {json.dumps(payload, ensure_ascii=False)}\n\n".encode("utf-8")
            try:
                self.wfile.write(msg)
                self.wfile.flush()
            except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError, OSError, ValueError):
                break

            with _settings_lock:
                poll_sec = _live_poll_seconds
            if _stop_event.wait(timeout=max(2, min(30, poll_sec))):
                break

    def _handle_service_check(self) -> None:
        try:
            body = self._read_json_body(allow_empty=True)
            deep = bool(body.get("deep")) if isinstance(body, dict) else False
            only = body.get("nodeIds") if isinstance(body, dict) else None
            only = [str(x) for x in only if str(x).strip()] if isinstance(only, list) else None
            with _scan_lock:
                topo = load_topology()
                svc_res = probe_topology_services(topo, deep=deep, node_ids=only)
                now_iso = datetime.datetime.now().astimezone().isoformat(timespec="seconds")
                _history.record_service_latency(topo, now_iso)
                for tr in svc_res.get("downTransitions") or []:
                    _history.add_event(
                        "service_down",
                        tr["nodeId"],
                        tr["label"],
                        f"{tr['name']} (:{tr['port']}) unreachable",
                        now_iso,
                        persist=False,
                    )
                    _alerts.notify(
                        "service_down",
                        tr["nodeId"],
                        tr["label"],
                        f"Service {tr['name']} (:{tr['port']}) on {tr['label']} went down",
                        now_iso,
                    )
                for exp in svc_res.get("expiringTls") or []:
                    _alerts.notify(
                        "tls_expiring",
                        exp["nodeId"],
                        exp["label"],
                        f"TLS certificate for {exp['name']} (:{exp['port']}) expires in {exp['tlsDaysLeft']}d",
                        now_iso,
                    )
                if svc_res.get("downTransitions"):
                    _history.flush()
                save_topology(topo)
            log(
                f"Service check done in {svc_res['durationMs']}ms: "
                f"{svc_res['checked']} probed ({svc_res['up']} up, {svc_res['down']} down)"
            )
            self._send_json(HTTPStatus.OK, {
                "ok": True,
                "checked": svc_res["checked"],
                "up": svc_res["up"],
                "down": svc_res["down"],
                "durationMs": svc_res["durationMs"],
                "topology": topo,
            })
        except Exception as exc:
            log(f"Service check error: {exc}")
            self._send_json(HTTPStatus.INTERNAL_SERVER_ERROR, {"ok": False, "error": str(exc)})

    def _handle_create_backup(self) -> None:
        try:
            with _scan_lock:
                topo = load_topology()
                created = _backups.create_backup(topo, label="manual")
                backups = _backups.list_backups()
            log(f"Created manual topology backup {created['name']}")
            self._send_json(HTTPStatus.OK, {"ok": True, "backup": created, "backups": backups})
        except Exception as exc:
            log(f"Backup create error: {exc}")
            self._send_json(HTTPStatus.INTERNAL_SERVER_ERROR, {"ok": False, "error": str(exc)})

    def _handle_restore_backup(self) -> None:
        global _last_new_macs
        try:
            body = self._read_json_body(allow_empty=False)
            if not isinstance(body, dict) or not body.get("name"):
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": "Backup name is required"})
                return
            name = str(body["name"]).strip()
            with _scan_lock:
                current_topo = load_topology()
                restored = _backups.restore_backup(name, current_topo)
                save_topology(restored)
                known_macs: set[str] = set()
                for n in restored.get("nodes", []):
                    for m in get_node_mac_list(n):
                        known_macs.add(m)
                _last_new_macs = [d for d in _last_new_macs if d.get("mac") not in known_macs]
                backups = _backups.list_backups()
                ver = int((restored.get("meta") or {}).get("version") or 1)
            log(f"Restored topology v{ver} from backup {name}")
            self._send_json(HTTPStatus.OK, {
                "ok": True,
                "version": ver,
                "restoredFrom": name,
                "topology": restored,
                "backups": backups,
            })
        except BackupValidationError as exc:
            self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
        except FileNotFoundError as exc:
            self._send_json(HTTPStatus.NOT_FOUND, {"ok": False, "error": str(exc)})
        except (ValueError, json.JSONDecodeError) as exc:
            self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
        except Exception as exc:
            log(f"Backup restore error: {exc}")
            self._send_json(HTTPStatus.INTERNAL_SERVER_ERROR, {"ok": False, "error": str(exc)})

    def _handle_test_alert(self) -> None:
        try:
            body = self._read_json_body(allow_empty=True)
            if not isinstance(body, dict):
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": "Invalid alerts JSON"})
                return
            override: dict[str, Any] | None = None
            if isinstance(body.get("alerts"), dict):
                override = body["alerts"]
            elif any(
                k in body
                for k in (
                    "provider",
                    "webhookUrl",
                    "clearWebhookUrl",
                    "telegramChatId",
                    "authToken",
                    "clearAuthToken",
                )
            ):
                override = body
            ok, detail = _alerts.send_test_alert(override)
            if ok:
                self._send_json(HTTPStatus.OK, {"ok": True, "detail": detail})
            else:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": detail})
        except (ValueError, json.JSONDecodeError) as exc:
            self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
        except Exception as exc:
            self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})

    def _handle_mac_lookup(self) -> None:
        qs = parse_qs(urlparse(self.path).query)
        raw_mac = (qs.get("mac") or [""])[0].strip()
        refresh_raw = (qs.get("refresh") or [""])[0].strip().lower()
        force_refresh = refresh_raw in ("1", "true", "yes", "on")
        if not raw_mac:
            self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": "Query parameter 'mac' is required"})
            return
        try:
            info, cached = _mac_lookup.lookup(raw_mac, force_refresh=force_refresh)
            self._send_json(HTTPStatus.OK, {
                "ok": True,
                "mac": info["mac"],
                "cached": cached,
                "info": info,
            })
        except ValueError as exc:
            self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
        except Exception as exc:
            log(f"MAC lookup error: {exc}")
            self._send_json(HTTPStatus.INTERNAL_SERVER_ERROR, {"ok": False, "error": str(exc)})

    def _handle_mac_enrich(self) -> None:
        try:
            body = self._read_json_body(allow_empty=True)
            if not isinstance(body, dict):
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": "Invalid JSON body"})
                return
            raw_node_id = body.get("nodeId")
            node_id = str(raw_node_id).strip() if raw_node_id is not None and str(raw_node_id).strip() else None
            force_raw = body.get("force")
            if isinstance(force_raw, bool):
                force = force_raw
            elif force_raw is not None:
                force = str(force_raw).strip().lower() in ("1", "true", "yes", "on")
            else:
                force = False
            with _scan_lock:
                topo = load_topology()
                res = _mac_lookup.enrich_topology(topo, node_id=node_id, force=force)
                if res.get("enriched", 0) > 0:
                    save_topology(topo)
            log(
                f"MAC enrich done: {res['enriched']}/{res['totalNodes']} nodes "
                f"({res['fromCache']} cached, {res['apiCalls']} API calls, {res['errors']} errors)"
            )
            self._send_json(HTTPStatus.OK, {
                "ok": True,
                "totalNodes": res["totalNodes"],
                "enriched": res["enriched"],
                "fromCache": res["fromCache"],
                "apiCalls": res["apiCalls"],
                "errors": res["errors"],
                "cacheCount": res["cacheCount"],
                "topology": topo,
            })
        except NodeNotFoundError as exc:
            self._send_json(HTTPStatus.NOT_FOUND, {"ok": False, "error": str(exc)})
        except (ValueError, json.JSONDecodeError) as exc:
            self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
        except Exception as exc:
            log(f"MAC enrich error: {exc}")
            self._send_json(HTTPStatus.INTERNAL_SERVER_ERROR, {"ok": False, "error": str(exc)})

    def _handle_mac_cache_clear(self) -> None:
        try:
            count = _mac_lookup.clear_cache()
            log("Cleared MAC lookup cache")
            self._send_json(HTTPStatus.OK, {"ok": True, "cacheCount": count})
        except Exception as exc:
            log(f"MAC cache clear error: {exc}")
            self._send_json(HTTPStatus.INTERNAL_SERVER_ERROR, {"ok": False, "error": str(exc)})

    def _handle_diagnostics(self) -> None:
        try:
            body = self._read_json_body(allow_empty=False)
            if not isinstance(body, dict):
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": "Invalid JSON body"})
                return
            mode = str(body.get("mode") or "").strip().lower()
            raw_save = body.get("savePorts")
            if isinstance(raw_save, bool):
                save_ports = raw_save
            elif raw_save is None:
                save_ports = False
            else:
                save_ports = str(raw_save).strip().lower() in ("1", "true", "yes", "on")
            if mode == "ports" and save_ports and _is_pin_enabled():
                token = self.headers.get("X-LanMap-Token")
                if not _auth.is_valid_token(token):
                    self._send_json(HTTPStatus.UNAUTHORIZED, {
                        "ok": False,
                        "locked": True,
                        "error": "Admin PIN required",
                    })
                    return
            res = run_diagnostics(body.get("ip"), mode)
            if mode == "ports" and save_ports and body.get("nodeId"):
                node_id = str(body["nodeId"]).strip()
                if node_id:
                    with _scan_lock:
                        topo = load_topology()
                        for node in topo.get("nodes") or []:
                            if isinstance(node, dict) and node.get("id") == node_id:
                                existing: set[int] = set()
                                for raw_p in node.get("ports") or []:
                                    try:
                                        existing.add(int(raw_p))
                                    except (TypeError, ValueError):
                                        continue
                                custom_ports = {p for p in existing if p not in DIAG_PORT_SET}
                                node["ports"] = sorted(custom_ports | set(res["openPorts"]))
                                save_topology(topo)
                                res["topology"] = topo
                                break
            self._send_json(HTTPStatus.OK, res)
        except (ValueError, json.JSONDecodeError) as exc:
            self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
        except Exception as exc:
            log(f"Diagnostics error: {exc}")
            self._send_json(HTTPStatus.INTERNAL_SERVER_ERROR, {"ok": False, "error": str(exc)})

    def _handle_wan_latency(self) -> None:
        try:
            qs = parse_qs(urlparse(self.path).query)
            refresh_raw = (qs.get("refresh") or [""])[0].strip().lower()
            refresh = refresh_raw in ("1", "true", "yes", "on")
            res = _wan_latency.get_status(refresh=refresh)
            self._send_json(HTTPStatus.OK, res)
        except Exception as exc:
            log(f"WAN latency error: {exc}")
            self._send_json(HTTPStatus.INTERNAL_SERVER_ERROR, {"ok": False, "error": str(exc)})

    def _handle_node_metrics(self) -> None:
        try:
            t0 = time.monotonic()
            body = self._read_json_body(allow_empty=True)
            if not isinstance(body, dict):
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": "Invalid JSON body"})
                return
            raw_nid = body.get("nodeId")
            node_id = str(raw_nid).strip() if raw_nid is not None and str(raw_nid).strip() else None
            integrations_cfg = _get_raw_integrations_settings()
            with _scan_lock:
                topo = load_topology()
                jobs = plan_metrics_targets(topo, integrations_cfg, node_id=node_id)
            results = probe_metrics_targets(jobs, integrations_cfg)
            with _scan_lock:
                topo = load_topology()
                updated = apply_metrics_results(topo, results)
                if updated > 0:
                    save_topology(topo)
            duration_ms = int((time.monotonic() - t0) * 1000)
            log(f"Node metrics probe done in {duration_ms}ms: {updated}/{len(jobs)} updated")
            self._send_json(HTTPStatus.OK, {
                "ok": True,
                "updated": updated,
                "durationMs": duration_ms,
                "topology": topo,
            })
        except OpsNodeNotFoundError as exc:
            self._send_json(HTTPStatus.NOT_FOUND, {"ok": False, "error": str(exc)})
        except (ValueError, json.JSONDecodeError) as exc:
            self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
        except Exception as exc:
            log(f"Node metrics error: {exc}")
            self._send_json(HTTPStatus.INTERNAL_SERVER_ERROR, {"ok": False, "error": str(exc)})

    def _handle_get_image(self, path: str) -> None:
        try:
            raw_name = unquote(path[len("/api/images/"):])
            data, content_type = _images.read_image(raw_name)
            # Uploaded SVGs are only regex-sanitized (bypassable, e.g. "<svg/onload=...>"), and they
            # are served from the app's own origin. A sandboxing CSP stops any script in an image
            # from running even when the image URL is opened directly; <img> rendering is unaffected.
            self._send_bytes(HTTPStatus.OK, content_type, data, {
                "Content-Security-Policy": "default-src 'none'; img-src data:; style-src 'unsafe-inline'; sandbox",
                "X-Content-Type-Options": "nosniff",
                "Cross-Origin-Resource-Policy": "same-origin",
            })
        except ImageValidationError as exc:
            self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
        except FileNotFoundError as exc:
            self._send_json(HTTPStatus.NOT_FOUND, {"ok": False, "error": str(exc)})
        except Exception as exc:
            log(f"Get image error: {exc}")
            self._send_json(HTTPStatus.INTERNAL_SERVER_ERROR, {"ok": False, "error": str(exc)})

    def _handle_upload_image(self) -> None:
        try:
            body = self._read_json_body(allow_empty=False)
            if not isinstance(body, dict):
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": "Invalid JSON body"})
                return
            res = _images.save_data_url(body.get("dataUrl"), prefix=body.get("prefix", "device"))
            log(f"Uploaded image {res['filename']} ({res['sizeBytes']} bytes)")
            self._send_json(HTTPStatus.OK, res)
        except (ImageValidationError, ValueError, json.JSONDecodeError) as exc:
            self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
        except Exception as exc:
            log(f"Image upload error: {exc}")
            self._send_json(HTTPStatus.INTERNAL_SERVER_ERROR, {"ok": False, "error": str(exc)})

    def _handle_delete_image(self) -> None:
        try:
            body = self._read_json_body(allow_empty=False)
            if not isinstance(body, dict):
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": "Invalid JSON body"})
                return
            deleted = _images.delete_image(body.get("filename"))
            self._send_json(HTTPStatus.OK, {"ok": True, "deleted": deleted})
        except (ImageValidationError, ValueError, json.JSONDecodeError) as exc:
            self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
        except Exception as exc:
            log(f"Image delete error: {exc}")
            self._send_json(HTTPStatus.INTERNAL_SERVER_ERROR, {"ok": False, "error": str(exc)})

    def _handle_auth_status(self) -> None:
        sec = _get_raw_security_settings()
        pin_enabled = bool(sec.get("pinHash"))
        token = self.headers.get("X-LanMap-Token")
        unlocked = (not pin_enabled) or _auth.is_valid_token(token)
        if not unlocked and token:
            with _settings_lock:
                _st_bm = _read_settings_file()
            bm_u = bm_get_session_user(_st_bm, token)
            if bm_u is not None:
                perms = set(bm_u.get("permissions") or [])
                if not perms or "*" in perms or "admin" in perms or "settings:write" in perms or "edit" in perms or "topology:write" in perms:
                    unlocked = True
        if not pin_enabled:
            _get_or_create_setup_token()
            unlocked = False
        self._send_json(HTTPStatus.OK, {
            "ok": True,
            "pinEnabled": pin_enabled,
            "setupRequired": not pin_enabled,
            "pinMinLength": ADMIN_PIN_MIN_LEN,
            "devBuild": _is_dev_build(),
            "readOnlyDefault": bool(sec.get("readOnlyDefault", False)),
            "requireLogin": _is_require_login(),
            "unlocked": unlocked,
        })

    def _handle_auth_setup(self) -> None:
        """First-run (or post-upgrade) Admin PIN setup. Requires the one-time setup token."""
        key = "setup:" + self._client_key()
        wait = _auth_throttle.retry_after(key)
        if wait:
            self._send_json(HTTPStatus.TOO_MANY_REQUESTS, {"ok": False, "error": f"Too many attempts. Try again in {wait} s.", "retryAfterSec": wait})
            return
        try:
            body = self._read_json_body(allow_empty=False)
            if not isinstance(body, dict):
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": "Invalid JSON body"})
                return
            new_pin = body.get("newPin")
            if new_pin is None or isinstance(new_pin, bool) or len(str(new_pin)) < ADMIN_PIN_MIN_LEN:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": f"Admin PIN must be at least {ADMIN_PIN_MIN_LEN} characters"})
                return
            if len(str(new_pin)) > ADMIN_PIN_MAX_LEN:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": "Admin PIN is too long"})
                return
            with _settings_lock:
                saved = _read_settings_file()
                cur_sec = saved.get("security") if isinstance(saved.get("security"), dict) else dict(_security_settings)
                if str(cur_sec.get("pinHash") or "").strip():
                    self._send_json(HTTPStatus.CONFLICT, {"ok": False, "error": "Admin PIN is already set. Use Unlock instead."})
                    return
                if not _check_setup_token(body.get("setupToken")):
                    _auth_throttle.failure(key)
                    self._send_json(HTTPStatus.UNAUTHORIZED, {"ok": False, "error": "Invalid setup token. Copy it from the server log or setup-token.txt in the data folder."})
                    return
                sa_sec = dict(cur_sec)
                sa_sec.setdefault("readOnlyDefault", bool(_security_settings.get("readOnlyDefault", False)))
                sa_sec["pinHash"] = _auth.hash_pin(str(new_pin))
                saved["security"] = sa_sec
                _write_settings_file(saved)
                _apply_runtime_settings_locked(saved)
                # Drop every session issued while the server ran without a PIN.
                _auth.clear_tokens()
                fresh_token = _auth.issue_token()
            _consume_setup_token()
            _auth_throttle.success(key)
            log("Admin PIN set via first-run setup; server unlocked")
            self._send_json(HTTPStatus.OK, {"ok": True, "pinEnabled": True, "token": fresh_token, "expiresInSec": _auth.TOKEN_TTL_SEC})
        except (ValueError, json.JSONDecodeError) as exc:
            self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
        except Exception as exc:
            log(f"Auth setup error: {exc}")
            self._send_json(HTTPStatus.INTERNAL_SERVER_ERROR, {"ok": False, "error": "Internal error"})

    def _handle_auth_unlock(self) -> None:
        key = "unlock:" + self._client_key()
        wait = _auth_throttle.retry_after(key)
        if wait:
            self._send_json(HTTPStatus.TOO_MANY_REQUESTS, {"ok": False, "error": f"Too many attempts. Try again in {wait} s.", "retryAfterSec": wait})
            return
        try:
            body = self._read_json_body(allow_empty=False)
            if not isinstance(body, dict):
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": "Invalid JSON body"})
                return
            pin_raw = body.get("pin")
            sec = _get_raw_security_settings()
            pin_hash = str(sec.get("pinHash") or "")
            if not pin_hash:
                # Never hand out a session without a PIN: the server must be set up first.
                self._send_setup_required()
                return
            if pin_raw is None or isinstance(pin_raw, bool) or not _auth.verify_pin(str(pin_raw), pin_hash):
                _auth_throttle.failure(key)
                self._send_json(HTTPStatus.UNAUTHORIZED, {"ok": False, "error": "Invalid PIN"})
                return
            _auth_throttle.success(key)
            token = _auth.issue_token()
            self._send_json(HTTPStatus.OK, {
                "ok": True,
                "token": token,
                "expiresInSec": _auth.TOKEN_TTL_SEC,
            })
        except (ValueError, json.JSONDecodeError) as exc:
            self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
        except Exception as exc:
            log(f"Auth unlock error: {exc}")
            self._send_json(HTTPStatus.INTERNAL_SERVER_ERROR, {"ok": False, "error": str(exc)})

    def _handle_auth_lock(self) -> None:
        token = self.headers.get("X-LanMap-Token")
        _auth.revoke_token(token)
        cookie_tok = self._cookie_token()
        if cookie_tok and cookie_tok != token:
            _auth.revoke_token(cookie_tok)
        self._set_session_cookie("")
        self._send_json(HTTPStatus.OK, {"ok": True})

    def _handle_auth_set_pin(self) -> None:
        try:
            body = self._read_json_body(allow_empty=False)
            if not isinstance(body, dict):
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": "Invalid JSON body"})
                return
            token = self.headers.get("X-LanMap-Token")
            status_code: int = HTTPStatus.OK
            resp_payload: dict[str, Any] = {}

            with _settings_lock:
                saved = _read_settings_file()
                cur_sec = saved.get("security") if isinstance(saved.get("security"), dict) else dict(_security_settings)
                cur_hash = str(cur_sec.get("pinHash") or "").strip()
                pin_enabled = bool(cur_hash)
                throttle_key = "setpin:" + self._client_key()

                if not pin_enabled:
                    # The first PIN can only be set through /api/auth/setup (requires the setup token).
                    status_code = HTTPStatus.UNAUTHORIZED
                    resp_payload = {"ok": False, "setupRequired": True, "error": "Admin PIN setup required"}
                elif body.get("clearPin") is True:
                    status_code = HTTPStatus.BAD_REQUEST
                    resp_payload = {"ok": False, "error": "The Admin PIN is mandatory and cannot be removed. Set a new PIN instead."}
                elif _auth_throttle.retry_after(throttle_key):
                    wait = _auth_throttle.retry_after(throttle_key)
                    status_code = HTTPStatus.TOO_MANY_REQUESTS
                    resp_payload = {"ok": False, "error": f"Too many attempts. Try again in {wait} s.", "retryAfterSec": wait}
                else:
                    has_token = _auth.is_valid_token(token)
                    cur_pin = body.get("currentPin")
                    has_pin = (
                        cur_pin is not None
                        and not isinstance(cur_pin, bool)
                        and _auth.verify_pin(str(cur_pin), cur_hash)
                    )
                    if not (has_token or has_pin):
                        if cur_pin:
                            _auth_throttle.failure(throttle_key)
                        status_code = HTTPStatus.UNAUTHORIZED
                        resp_payload = {
                            "ok": False,
                            "locked": True,
                            "error": "Current PIN or valid admin token required",
                        }

                if status_code == HTTPStatus.OK:
                    sa_sec = dict(saved.get("security") or {}) if isinstance(saved.get("security"), dict) else {}
                    if "readOnlyDefault" not in sa_sec:
                        sa_sec["readOnlyDefault"] = bool(_security_settings.get("readOnlyDefault", False))

                    new_pin = body.get("newPin")
                    if new_pin is None or isinstance(new_pin, bool) or len(str(new_pin)) < ADMIN_PIN_MIN_LEN:
                        status_code = HTTPStatus.BAD_REQUEST
                        resp_payload = {"ok": False, "error": f"New PIN must be at least {ADMIN_PIN_MIN_LEN} characters"}
                    elif len(str(new_pin)) > ADMIN_PIN_MAX_LEN:
                        status_code = HTTPStatus.BAD_REQUEST
                        resp_payload = {"ok": False, "error": "New PIN is too long"}
                    else:
                        sa_sec["pinHash"] = _auth.hash_pin(str(new_pin))
                        saved["security"] = sa_sec
                        _write_settings_file(saved)
                        _apply_runtime_settings_locked(saved)
                        _auth.clear_tokens()
                        _auth_throttle.success(throttle_key)
                        fresh_token = _auth.issue_token()
                        log("Admin PIN updated")
                        resp_payload = {"ok": True, "pinEnabled": True, "token": fresh_token}

            self._send_json(status_code, resp_payload)
        except (ValueError, json.JSONDecodeError) as exc:
            self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
        except Exception as exc:
            log(f"Auth set-pin error: {exc}")
            self._send_json(HTTPStatus.INTERNAL_SERVER_ERROR, {"ok": False, "error": str(exc)})

    def _handle_dirigera_pair_start(self) -> None:
        try:
            body = self._read_json_body(allow_empty=True)
            if not isinstance(body, dict):
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": "Invalid JSON body"})
                return
            host = body.get("host") if "host" in body and body.get("host") is not None else _dirigera.cfg.host
            port = body.get("port") if "port" in body and body.get("port") is not None else _dirigera.cfg.port
            res = _dirigera.start_pairing(host, port)
            log(f"Started DIRIGERA pairing with {res['host']}:{res['port']}")
            self._send_json(HTTPStatus.OK, res)
        except ValueError as exc:
            self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
        except Exception as exc:
            self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})

    def _handle_dirigera_pair_complete(self) -> None:
        try:
            body = self._read_json_body(allow_empty=True)
            if not isinstance(body, dict):
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": "Invalid JSON body"})
                return
            client_name = str(body.get("name") or "LanMap").strip() or "LanMap"
            pair_res = _dirigera.complete_pairing(client_name=client_name)

            with _settings_lock:
                saved = _read_settings_file()
                cur_d = _dirigera.cfg
                sa_d = dict(saved.get("dirigera") or {}) if isinstance(saved.get("dirigera"), dict) else {}
                sa_d["host"] = pair_res["host"]
                sa_d["port"] = pair_res["port"]
                sa_d["token"] = pair_res["token"]
                sa_d["enabled"] = True
                if "syncToMap" not in sa_d:
                    sa_d["syncToMap"] = bool(cur_d.sync_to_map)
                if "autoSyncOnScan" not in sa_d:
                    sa_d["autoSyncOnScan"] = bool(cur_d.auto_sync_on_scan)
                saved["dirigera"] = sa_d
                _write_settings_file(saved)
                _apply_runtime_settings_locked(saved)

            hub_name = "DIRIGERA Hub"
            total_devices = 0
            reachable_devices = 0
            now_iso = datetime.datetime.now().astimezone().isoformat(timespec="seconds")
            try:
                snap = _dirigera.fetch_snapshot()
                _record_dirigera_success(snap, now_iso)
                hub = snap.get("hub") if isinstance(snap.get("hub"), dict) else {}
                hub_name = str(hub.get("name") or hub_name)
                total_devices = int(snap.get("totalDevices") or 0)
                reachable_devices = int(snap.get("reachableDevices") or 0)
            except Exception as exc:
                _last_dirigera_status.update({"connected": False, "lastError": str(exc)})

            log(f"Completed DIRIGERA pairing with {pair_res['host']}:{pair_res['port']} ({total_devices} devices)")
            self._send_json(HTTPStatus.OK, {
                "ok": True,
                "configured": True,
                "hasToken": True,
                "host": pair_res["host"],
                "port": pair_res["port"],
                "hubName": hub_name,
                "totalDevices": total_devices,
                "reachableDevices": reachable_devices,
            })
        except ValueError as exc:
            self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
        except Exception as exc:
            self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})

    def _handle_dirigera_test(self) -> None:
        try:
            body = self._read_json_body(allow_empty=True)
            if not isinstance(body, dict):
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": "Invalid JSON body"})
                return
            inc = body.get("dirigera") if isinstance(body.get("dirigera"), dict) else body
            host = inc.get("host") if ("host" in inc and inc.get("host") not in (None, "")) else _dirigera.cfg.host
            port = inc.get("port") if ("port" in inc and inc.get("port") not in (None, "")) else _dirigera.cfg.port
            raw_tok = inc.get("token")
            token = str(raw_tok).strip() if raw_tok is not None and str(raw_tok).strip() != "" else _dirigera.cfg.token

            snap = _dirigera.fetch_snapshot(host_override=host, port_override=port, token_override=token)
            hub = snap.get("hub") if isinstance(snap.get("hub"), dict) else {}
            now_iso = datetime.datetime.now().astimezone().isoformat(timespec="seconds")
            if validate_dirigera_host(host) == _dirigera.cfg.host and int(port) == int(_dirigera.cfg.port):
                _record_dirigera_success(snap, now_iso)
            self._send_json(HTTPStatus.OK, {
                "ok": True,
                "hubName": hub.get("name") or "DIRIGERA Hub",
                "model": hub.get("model") or "DIRIGERA Hub for smart products",
                "firmwareVersion": hub.get("firmwareVersion") or "",
                "totalDevices": int(snap.get("totalDevices") or 0),
                "reachableDevices": int(snap.get("reachableDevices") or 0),
                "lowBatteryCount": int(snap.get("lowBatteryCount") or 0),
            })
        except ValueError as exc:
            self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
        except Exception as exc:
            self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})

    def _handle_dirigera_sync(self) -> None:
        try:
            body = self._read_json_body(allow_empty=True)
            if not isinstance(body, dict):
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": "Invalid JSON body"})
                return
            sync_override: bool | None = None
            if "syncToMap" in body and body["syncToMap"] is not None:
                sync_override = bool(body["syncToMap"])
            res = run_dirigera_sync(sync_to_map=sync_override)
            status = HTTPStatus.OK if res.get("ok") else HTTPStatus.BAD_REQUEST
            self._send_json(status, res)
        except ValueError as exc:
            self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
        except Exception as exc:
            log(f"DIRIGERA sync error: {exc}")
            self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})

    def _handle_dirigera_clear_nodes(self) -> None:
        try:
            with _scan_lock:
                topo = load_topology()
                removed = remove_dirigera_map_nodes(topo)
                meta = topo.setdefault("meta", {})
                if removed > 0:
                    meta["version"] = int(meta.get("version") or 1) + 1
                    save_topology(topo)
            log(f"Removed {removed} synced DIRIGERA map node(s)")
            self._send_json(HTTPStatus.OK, {
                "ok": True,
                "removedCount": removed,
                "version": int(meta.get("version") or 1),
                "topology": topo,
            })
        except Exception as exc:
            log(f"DIRIGERA clear-nodes error: {exc}")
            self._send_json(HTTPStatus.INTERNAL_SERVER_ERROR, {"ok": False, "error": str(exc)})

    def _handle_hue_discover(self) -> None:
        try:
            bridges = discover_hue_bridges(timeout_sec=5.0)
            if not bridges:
                # Fallback to local SSDP scan for Philips Hue
                try:
                    ssdp = discover_ssdp_services(timeout_sec=2.0)
                    for item in ssdp:
                        blob = f"{item.get('server', '')} {item.get('st', '')} {item.get('usn', '')}".lower()
                        if "hue" in blob or "ipbridge" in blob:
                            ip = str(item.get("ip") or "").strip()
                            if ip:
                                bridges.append({"id": "", "host": ip, "port": 443})
                except Exception:
                    pass
            self._send_json(HTTPStatus.OK, {"ok": True, "bridges": bridges})
        except Exception as exc:
            self._send_json(HTTPStatus.INTERNAL_SERVER_ERROR, {"ok": False, "error": str(exc)})

    def _handle_hue_pair(self) -> None:
        try:
            body = self._read_json_body(allow_empty=True)
            if not isinstance(body, dict):
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": "Invalid JSON body"})
                return
            host = body.get("host") if "host" in body and body.get("host") is not None else _hue.cfg.host
            port = body.get("port") if "port" in body and body.get("port") is not None else _hue.cfg.port
            app_name = str(body.get("appName") or "lanmap#server").strip() or "lanmap#server"
            pair_res = _hue.pair(host, port, app_name=app_name)

            with _settings_lock:
                saved = _read_settings_file()
                cur_h = _hue.cfg
                sa_h = dict(saved.get("hue") or {}) if isinstance(saved.get("hue"), dict) else {}
                sa_h["host"] = pair_res["host"]
                sa_h["port"] = pair_res["port"]
                sa_h["appKey"] = pair_res["appKey"]
                sa_h["enabled"] = True
                if "syncToMap" not in sa_h:
                    sa_h["syncToMap"] = bool(cur_h.sync_to_map)
                if "autoSyncOnScan" not in sa_h:
                    sa_h["autoSyncOnScan"] = bool(cur_h.auto_sync_on_scan)
                saved["hue"] = sa_h
                _write_settings_file(saved)
                _apply_runtime_settings_locked(saved)

            hub_name = "Philips Hue Bridge"
            total_devices = 0
            reachable_devices = 0
            now_iso = datetime.datetime.now().astimezone().isoformat(timespec="seconds")
            try:
                snap = _hue.fetch_snapshot()
                _record_hue_success(snap, now_iso)
                hub = snap.get("hub") if isinstance(snap.get("hub"), dict) else {}
                hub_name = str(hub.get("name") or hub_name)
                total_devices = int(snap.get("totalDevices") or 0)
                reachable_devices = int(snap.get("reachableDevices") or 0)
            except Exception as exc:
                _last_hue_status.update({"connected": False, "lastError": str(exc)})

            log(f"Completed Philips Hue pairing with {pair_res['host']}:{pair_res['port']} ({total_devices} devices)")
            self._send_json(HTTPStatus.OK, {
                "ok": True,
                "configured": True,
                "hasAppKey": True,
                "host": pair_res["host"],
                "port": pair_res["port"],
                "hubName": hub_name,
                "totalDevices": total_devices,
                "reachableDevices": reachable_devices,
            })
        except ValueError as exc:
            self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
        except Exception as exc:
            self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})

    def _handle_hue_test(self) -> None:
        try:
            body = self._read_json_body(allow_empty=True)
            if not isinstance(body, dict):
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": "Invalid JSON body"})
                return
            inc = body.get("hue") if isinstance(body.get("hue"), dict) else body
            host = inc.get("host") if ("host" in inc and inc.get("host") not in (None, "")) else _hue.cfg.host
            port = inc.get("port") if ("port" in inc and inc.get("port") not in (None, "")) else _hue.cfg.port
            raw_key = inc.get("appKey")
            app_key = str(raw_key).strip() if raw_key is not None and str(raw_key).strip() != "" else _hue.cfg.app_key

            snap = _hue.fetch_snapshot(host_override=host, port_override=port, app_key_override=app_key)
            hub = snap.get("hub") if isinstance(snap.get("hub"), dict) else {}
            now_iso = datetime.datetime.now().astimezone().isoformat(timespec="seconds")
            if validate_hue_host(host) == _hue.cfg.host and int(port) == int(_hue.cfg.port):
                _record_hue_success(snap, now_iso)
            self._send_json(HTTPStatus.OK, {
                "ok": True,
                "hubName": hub.get("name") or "Philips Hue Bridge",
                "model": hub.get("model") or "Hue Bridge",
                "firmwareVersion": hub.get("firmwareVersion") or "",
                "totalDevices": int(snap.get("totalDevices") or 0),
                "reachableDevices": int(snap.get("reachableDevices") or 0),
                "lowBatteryCount": int(snap.get("lowBatteryCount") or 0),
            })
        except ValueError as exc:
            self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
        except Exception as exc:
            self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})

    def _handle_hue_sync(self) -> None:
        try:
            body = self._read_json_body(allow_empty=True)
            if not isinstance(body, dict):
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": "Invalid JSON body"})
                return
            sync_override: bool | None = None
            if "syncToMap" in body and body["syncToMap"] is not None:
                sync_override = bool(body["syncToMap"])
            res = run_hue_sync(sync_to_map=sync_override)
            status = HTTPStatus.OK if res.get("ok") else HTTPStatus.BAD_REQUEST
            self._send_json(status, res)
        except ValueError as exc:
            self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
        except Exception as exc:
            log(f"Philips Hue sync error: {exc}")
            self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})

    def _handle_hue_clear_nodes(self) -> None:
        try:
            with _scan_lock:
                topo = load_topology()
                removed = remove_hue_map_nodes(topo)
                meta = topo.setdefault("meta", {})
                if removed > 0:
                    meta["version"] = int(meta.get("version") or 1) + 1
                    save_topology(topo)
            log(f"Removed {removed} synced Philips Hue map node(s)")
            self._send_json(HTTPStatus.OK, {
                "ok": True,
                "removedCount": removed,
                "version": int(meta.get("version") or 1),
                "topology": topo,
            })
        except Exception as exc:
            log(f"Philips Hue clear-nodes error: {exc}")
            self._send_json(HTTPStatus.INTERNAL_SERVER_ERROR, {"ok": False, "error": str(exc)})

    def _handle_sagemcom_test(self) -> None:
        try:
            body = self._read_json_body(allow_empty=True)
            if not isinstance(body, dict):
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": "Invalid JSON body"})
                return
            inc = body.get("sagemcom") if isinstance(body.get("sagemcom"), dict) else body
            host = inc.get("host") if ("host" in inc and inc.get("host") not in (None, "")) else _sagemcom.cfg.host
            port = inc.get("port") if ("port" in inc and inc.get("port") not in (None, "")) else _sagemcom.cfg.port
            https = inc.get("https") if "https" in inc else _sagemcom.cfg.https
            user = inc.get("user") if ("user" in inc and inc.get("user") not in (None, "")) else _sagemcom.cfg.user
            raw_pw = inc.get("password")
            pw = str(raw_pw) if raw_pw not in (None, "") else _sagemcom.cfg.password
            enc = inc.get("encryption") or _sagemcom.cfg.encryption
            snap = _sagemcom.fetch_snapshot(host_override=host, port_override=port, https_override=https, user_override=user, password_override=pw, encryption_override=enc)
            self._send_json(HTTPStatus.OK, snap)
        except Exception as exc:
            self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})

    def _handle_sagemcom_sync(self) -> None:
        try:
            body = self._read_json_body(allow_empty=True) or {}
            import_unmatched = bool(body.get("importUnmatched")) if isinstance(body, dict) else False
            res = run_sagemcom_sync(import_unmatched=import_unmatched)
            self._send_json(HTTPStatus.OK if res.get("ok") else HTTPStatus.BAD_REQUEST, res)
        except Exception as exc:
            self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})

    def _handle_snmp_test(self) -> None:
        try:
            body = self._read_json_body(allow_empty=True)
            if not isinstance(body, dict):
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": "Invalid JSON body"})
                return
            host = str(body.get("host") or "").strip()
            comm = str(body.get("community") or "").strip() or _snmp_cfg.community or "public"
            ver = str(body.get("version") or _snmp_cfg.version or "v2c").strip()
            port = _parse_port(body.get("port"), _snmp_cfg.port or 161)
            oid = str(body.get("oid") or "").strip()
            custom_qs = [{"id": "test", "label": body.get("label") or oid, "oid": oid, "community": comm, "unit": body.get("unit") or ""}] if oid else []
            res = poll_device_snmp(host, community=comm, version=ver, port=port, timeout=_snmp_cfg.timeout_sec, custom_queries=custom_qs)
            self._send_json(HTTPStatus.OK, res)
        except Exception as exc:
            self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})

    def _handle_lldp_discover(self) -> None:
        try:
            body = self._read_json_body(allow_empty=True)
            req_host = str(body.get("host") or "").strip() if isinstance(body, dict) else ""
            comm = str((body.get("community") if isinstance(body, dict) else "") or _snmp_cfg.community or "public").strip()
            ver = str((body.get("version") if isinstance(body, dict) else "") or _snmp_cfg.version or "v2c").strip().lower()
            port = _parse_port(body.get("port") if isinstance(body, dict) else None, _snmp_cfg.port)
            timeout = max(0.5, min(10.0, float(_snmp_cfg.timeout_sec or 2.0)))

            def _extract_port_num(pstr: str) -> int | None:
                m = re.search(r"(\d+)\s*$", str(pstr or "").strip())
                if not m:
                    return None
                n = int(m.group(1))
                return n if 1 <= n <= 128 else None

            with _scan_lock:
                topo = load_topology()
                nodes = topo.get("nodes") or []
                links = topo.get("links") or []
                infra_cats = {"switch", "unmanaged_switch", "router", "ap", "server"}
                targets: list[tuple[dict[str, Any], str]] = []
                for n in nodes:
                    if not isinstance(n, dict):
                        continue
                    h = str((n.get("snmp") or {}).get("host") or ((n.get("ips") or [""])[0])).strip()
                    if not h or ":" in h:
                        continue
                    if req_host and h != req_host:
                        continue
                    if req_host or n.get("category") in infra_cats or isinstance(n.get("snmp"), dict):
                        targets.append((n, h))

                by_mac: dict[str, dict[str, Any]] = {}
                by_name: dict[str, dict[str, Any]] = {}
                for n in nodes:
                    if not isinstance(n, dict):
                        continue
                    for m in [n.get("mac"), *(n.get("macs") or [])]:
                        nm = normalize_mac(m or "")
                        if nm:
                            by_mac[nm] = n
                    for nm_raw in [n.get("label"), n.get("dhcpHostname"), n.get("id")]:
                        s = str(nm_raw or "").strip().lower()
                        if s:
                            by_name[s] = n
                            short = s.split(".")[0]
                            if short:
                                by_name.setdefault(short, n)

                polled = 0
                neighbors_found = 0
                links_created = 0
                links_confirmed = 0
                details: list[dict[str, Any]] = []

                for src_node, h in targets:
                    try:
                        nbrs = poll_lldp_cdp_neighbors(h, community=comm, version=ver, port=port, timeout=timeout)
                        polled += 1
                    except Exception:
                        continue
                    for nb in nbrs:
                        neighbors_found += 1
                        rmac = normalize_mac(nb.get("remoteMac") or "")
                        rname = str(nb.get("remoteName") or "").strip().lower()
                        dst_node = by_mac.get(rmac) if rmac else None
                        if not dst_node and rname:
                            dst_node = by_name.get(rname) or by_name.get(rname.split(".")[0])
                        if not dst_node or dst_node.get("id") == src_node.get("id"):
                            continue

                        src_id = src_node["id"]
                        dst_id = dst_node["id"]
                        sp = _extract_port_num(nb.get("localPort") or "")
                        dp = _extract_port_num(nb.get("remotePort") or "")

                        existing = next(
                            (l for l in links if isinstance(l, dict) and (
                                (l.get("from") == src_id and l.get("to") == dst_id) or
                                (l.get("from") == dst_id and l.get("to") == src_id)
                            )),
                            None,
                        )
                        if existing:
                            if not existing.get("confirmed"):
                                existing["confirmed"] = True
                                links_confirmed += 1
                            if existing.get("from") == src_id:
                                if sp and not existing.get("srcPort"):
                                    existing["srcPort"] = sp
                                if dp and not existing.get("dstPort"):
                                    existing["dstPort"] = dp
                            else:
                                if dp and not existing.get("srcPort"):
                                    existing["srcPort"] = dp
                                if sp and not existing.get("dstPort"):
                                    existing["dstPort"] = sp
                        else:
                            new_link: dict[str, Any] = {
                                "id": f"lldp-{src_id}-{dst_id}-{len(links) + 1}",
                                "from": src_id,
                                "to": dst_id,
                                "type": "ethernet",
                                "confirmed": True,
                                "label": f"{nb.get('protocol', 'LLDP')}: {nb.get('localPort') or '?'} ↔ {nb.get('remotePort') or '?'}",
                            }
                            if sp:
                                new_link["srcPort"] = sp
                            if dp:
                                new_link["dstPort"] = dp
                            links.append(new_link)
                            links_created += 1

                        details.append({
                            "from": src_node.get("label") or src_id,
                            "to": dst_node.get("label") or dst_id,
                            "protocol": nb.get("protocol", "LLDP"),
                            "localPort": nb.get("localPort", ""),
                            "remotePort": nb.get("remotePort", ""),
                        })

                if links_created or links_confirmed:
                    topo["links"] = links
                    save_topology(topo)

            self._send_json(HTTPStatus.OK, {
                "ok": True,
                "polled": polled,
                "neighborsFound": neighbors_found,
                "linksCreated": links_created,
                "linksConfirmed": links_confirmed,
                "details": details[:40],
            })
        except Exception as exc:
            self._send_json(HTTPStatus.INTERNAL_SERVER_ERROR, {"ok": False, "error": str(exc)})

    def _handle_snmp_sync(self) -> None:
        try:
            body = self._read_json_body(allow_empty=True)
            target_nid = str(body.get("nodeId") or "").strip() if isinstance(body, dict) else ""
            now_iso = datetime.datetime.now().astimezone().isoformat(timespec="seconds")
            t0 = time.monotonic()
            with _scan_lock:
                topo = load_topology()
                nodes = topo.get("nodes") or []
                by_nid = {n.get("id"): n for n in nodes if isinstance(n, dict) and n.get("id")}
                queries_by_nid: dict[str, list[dict[str, Any]]] = {}
                for q in (_snmp_cfg.queries or []):
                    if isinstance(q, dict) and q.get("nodeId"):
                        queries_by_nid.setdefault(str(q["nodeId"]), []).append(q)
                targets: list[tuple[dict[str, Any], str]] = []
                if target_nid and target_nid in by_nid:
                    n = by_nid[target_nid]
                    q_host = next((q.get("host") for q in queries_by_nid.get(target_nid, []) if q.get("host")), "")
                    h = str(q_host or (n.get("snmp") or {}).get("host") or ((n.get("ips") or [""])[0])).strip()
                    if h:
                        targets.append((n, h))
                else:
                    for nid, qs in queries_by_nid.items():
                        n = by_nid.get(nid)
                        if not n:
                            continue
                        h = str(next((q.get("host") for q in qs if q.get("host")), "") or (n.get("snmp") or {}).get("host") or ((n.get("ips") or [""])[0])).strip()
                        if h:
                            targets.append((n, h))
                    for n in nodes:
                        if not isinstance(n, dict) or n.get("id") in queries_by_nid:
                            continue
                        if isinstance(n.get("snmp"), dict) and n["snmp"].get("host"):
                            targets.append((n, str(n["snmp"]["host"]).strip()))
                polled = 0
                errors: list[str] = []
                for n, h in targets:
                    try:
                        snap = poll_device_snmp(
                            h,
                            community=_snmp_cfg.community or "public",
                            version=_snmp_cfg.version or "v2c",
                            port=_snmp_cfg.port or 161,
                            timeout=_snmp_cfg.timeout_sec,
                            custom_queries=queries_by_nid.get(str(n.get("id")), []),
                        )
                        apply_snmp_snapshot(n, snap, now_iso)
                        polled += 1
                    except Exception as exc:
                        errors.append(f"{n.get('label') or n.get('id')}: {exc}")
                meta = topo.setdefault("meta", {})
                meta["version"] = int(meta.get("version") or 1) + 1
                save_topology(topo)
                _last_snmp_status.update({"enabled": _snmp_cfg.enabled, "lastSyncAt": now_iso, "lastError": errors[0] if errors and polled == 0 else None, "polledDevices": polled})
            duration_ms = int((time.monotonic() - t0) * 1000)
            self._send_json(HTTPStatus.OK, {"ok": True, "polled": polled, "errors": errors, "durationMs": duration_ms, "version": meta["version"], "topology": topo})
        except Exception as exc:
            _last_snmp_status["lastError"] = str(exc)
            self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})

    def _handle_ilo_test(self) -> None:
        try:
            body = self._read_json_body(allow_empty=True)
            if not isinstance(body, dict):
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": "Invalid JSON body"})
                return
            inc = body.get("ilo") if isinstance(body.get("ilo"), dict) else body
            host = inc.get("host") if ("host" in inc and inc.get("host") not in (None, "")) else _ilo.cfg.host
            port = inc.get("port") if ("port" in inc and inc.get("port") not in (None, "")) else _ilo.cfg.port
            user = inc.get("user") if ("user" in inc and inc.get("user") not in (None, "")) else _ilo.cfg.user
            raw_pw = inc.get("password")
            pw = str(raw_pw) if raw_pw not in (None, "") else _ilo.cfg.password
            verify = inc.get("verifySsl") if "verifySsl" in inc else _ilo.cfg.verify_ssl
            snap = _ilo.fetch_snapshot(host_override=host, port_override=port, user_override=user, password_override=pw, verify_ssl_override=verify)
            self._send_json(HTTPStatus.OK, snap)
        except Exception as exc:
            self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})

    def _handle_ilo_sync(self) -> None:
        try:
            if not _ilo.is_configured:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": "HP iLO not configured (enable and enter host/password in Settings)"})
                return
            body = self._read_json_body(allow_empty=True) or {}
            import_unmatched = bool(body.get("importUnmatched")) if isinstance(body, dict) else False
            now_iso = datetime.datetime.now().astimezone().isoformat(timespec="seconds")
            t0 = time.monotonic()
            with _scan_lock:
                snap = _ilo.fetch_snapshot()
                topo = load_topology()
                res = apply_ilo_snapshot(topo, snap, now_iso, host=_ilo.cfg.host, import_unmatched=import_unmatched)
                meta = topo.setdefault("meta", {})
                meta["version"] = int(meta.get("version") or 1) + 1
                save_topology(topo)
                _last_ilo_status.update({
                    "configured": True,
                    "connected": True,
                    "lastSyncAt": now_iso,
                    "lastError": None,
                    "model": snap.get("model") or "HPE ProLiant",
                    "iloVersion": snap.get("iloVersion") or "",
                    "health": snap.get("health") or "OK",
                })
            duration_ms = int((time.monotonic() - t0) * 1000)
            self._send_json(HTTPStatus.OK, {
                "ok": True,
                "durationMs": duration_ms,
                "version": meta["version"],
                "snapshot": snap,
                "nodeId": res.get("nodeId"),
                "matched": res.get("matched", 0),
                "imported": res.get("imported", 0),
                "unmatched": res.get("unmatched", 0),
                "unmatchedSample": res.get("unmatchedSample") or [],
                "topology": topo,
            })
        except Exception as exc:
            _last_ilo_status.update({"connected": False, "lastError": str(exc)})
            self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})

    def _handle_swos_test(self) -> None:
        try:
            body = self._read_json_body(allow_empty=True)
            if not isinstance(body, dict):
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": "Invalid JSON body"})
                return
            inc = body.get("swos") if isinstance(body.get("swos"), dict) else body
            sid = str(inc.get("switchId") or "").strip()
            saved_sw = next((s for s in _swos_switches if s.get("id") == sid), None) if sid else None
            host = inc.get("host") if ("host" in inc and inc.get("host") not in (None, "")) else (saved_sw["host"] if saved_sw else _swos.cfg.host)
            port = inc.get("port") if ("port" in inc and inc.get("port") not in (None, "")) else (saved_sw["port"] if saved_sw else _swos.cfg.port)
            user = inc.get("user") if ("user" in inc and inc.get("user") not in (None, "")) else (saved_sw["user"] if saved_sw else _swos.cfg.user)
            raw_pw = inc.get("password")
            pw = str(raw_pw) if raw_pw not in (None, "") else (saved_sw["password"] if saved_sw else _swos.cfg.password)
            snap = _swos.fetch_snapshot(host_override=host, port_override=port, user_override=user, password_override=pw)
            self._send_json(HTTPStatus.OK, snap)
        except Exception as exc:
            self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})

    def _handle_swos_sync(self) -> None:
        try:
            body = self._read_json_body(allow_empty=True)
            sid = str(body.get("switchId") or "").strip() if isinstance(body, dict) else ""
            import_unmatched = bool(body.get("importUnmatched")) if isinstance(body, dict) else False
            if not _swos.cfg.enabled:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": "MikroTik SwOS is disabled in Settings"})
                return
            targets = [s for s in _swos_switches if (not sid or s.get("id") == sid) and s.get("host") and s.get("password")]
            if not targets and _swos.is_configured:
                targets = [{"id": "swos-1", "host": _swos.cfg.host, "port": _swos.cfg.port, "user": _swos.cfg.user, "password": _swos.cfg.password}]
            if not targets:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": "No configured MikroTik SwOS switches (add a switch with host & password in Settings)"})
                return
            now_iso = datetime.datetime.now().astimezone().isoformat(timespec="seconds")
            t0 = time.monotonic()
            synced = 0
            matched_tot = 0
            imported_tot = 0
            unmatched_tot = 0
            unmatched_sample: list[dict[str, Any]] = []
            last_snap = None
            errors: list[str] = []
            with _scan_lock:
                topo = load_topology()
                for sw in targets:
                    try:
                        snap = _swos.fetch_snapshot(
                            host_override=sw["host"],
                            port_override=sw["port"],
                            user_override=sw["user"],
                            password_override=sw["password"],
                        )
                        ar = apply_swos_snapshot(topo, snap, now_iso, host=sw["host"], import_unmatched=import_unmatched)
                        matched_tot += int(ar.get("matched") or 0)
                        imported_tot += int(ar.get("imported") or 0)
                        unmatched_tot += int(ar.get("unmatched") or 0)
                        unmatched_sample.extend(ar.get("unmatchedSample") or [])
                        synced += 1
                        last_snap = snap
                    except Exception as exc:
                        errors.append(f"{sw.get('name') or sw['host']}: {exc}")
                meta = topo.setdefault("meta", {})
                meta["version"] = int(meta.get("version") or 1) + 1
                save_topology(topo)
                if last_snap:
                    _last_swos_status.update({
                        "configured": True,
                        "connected": True,
                        "lastSyncAt": now_iso,
                        "lastError": errors[0] if errors and synced == 0 else None,
                        "board": last_snap.get("board") or "MikroTik SwOS",
                        "version": last_snap.get("version") or "",
                        "upCount": int(last_snap.get("upCount") or 0),
                        "portCount": int(last_snap.get("portCount") or 0),
                    })
                elif errors:
                    _last_swos_status.update({"connected": False, "lastError": errors[0]})
            duration_ms = int((time.monotonic() - t0) * 1000)
            self._send_json(HTTPStatus.OK, {
                "ok": True,
                "synced": synced,
                "matched": matched_tot,
                "imported": imported_tot,
                "unmatched": unmatched_tot,
                "unmatchedSample": unmatched_sample[:6],
                "errors": errors,
                "durationMs": duration_ms,
                "version": meta["version"],
                "snapshot": last_snap,
                "topology": topo,
            })
        except Exception as exc:
            _last_swos_status.update({"connected": False, "lastError": str(exc)})
            self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})

    def _handle_routeros_test(self) -> None:
        try:
            body = self._read_json_body(allow_empty=True) or {}
            inc = body.get("routeros") if isinstance(body.get("routeros"), dict) else body
            did = str(inc.get("deviceId") or "").strip()
            saved_d = next((d for d in _routeros_devices if d.get("id") == did), None) if did else None
            host = inc.get("host") or (saved_d["host"] if saved_d else "")
            port = _parse_port(inc.get("port") or (saved_d["port"] if saved_d else 443), 443)
            mode = str(inc.get("mode") or (saved_d["mode"] if saved_d else "rest")).strip().lower()
            https = bool(inc["https"]) if "https" in inc else (saved_d["https"] if saved_d else True)
            verify = bool(inc["verifySsl"]) if "verifySsl" in inc else (saved_d["verifySsl"] if saved_d else False)
            user = str(inc.get("user") or (saved_d["user"] if saved_d else "admin")).strip() or "admin"
            pw = str(inc.get("password") or "") or (saved_d["password"] if saved_d else "")
            snap = _routeros.fetch_snapshot(host=host, port=port, mode=mode, https=https, verify_ssl=verify, user=user, password=pw)
            self._send_json(HTTPStatus.OK, snap)
        except Exception as exc:
            self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})

    def _handle_routeros_sync(self) -> None:
        try:
            body = self._read_json_body(allow_empty=True) or {}
            did = str(body.get("deviceId") or "").strip() if isinstance(body, dict) else ""
            import_unmatched = bool(body.get("importUnmatched")) if isinstance(body, dict) else False
            if not _routeros.cfg.enabled:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": "MikroTik RouterOS is disabled in Settings"})
                return
            targets = [d for d in _routeros_devices if (not did or d.get("id") == did) and d.get("host") and d.get("password")]
            if not targets:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": "No configured MikroTik RouterOS devices"})
                return
            now_iso = datetime.datetime.now().astimezone().isoformat(timespec="seconds")
            t0 = time.monotonic()
            synced, errors, last_snap = 0, [], None
            matched_tot = imported_tot = unmatched_tot = 0
            unmatched_sample: list[dict[str, Any]] = []
            with _scan_lock:
                topo = load_topology()
                for d in targets:
                    try:
                        snap = _routeros.fetch_snapshot(host=d["host"], port=d["port"], mode=d["mode"], https=d["https"], verify_ssl=d["verifySsl"], user=d["user"], password=d["password"])
                        ar = apply_routeros_snapshot(topo, snap, now_iso, host=d["host"], import_unmatched=import_unmatched)
                        matched_tot += int(ar.get("matched") or 0)
                        imported_tot += int(ar.get("imported") or 0)
                        unmatched_tot += int(ar.get("unmatched") or 0)
                        unmatched_sample.extend(ar.get("unmatchedSample") or [])
                        synced += 1
                        last_snap = snap
                    except Exception as exc:
                        errors.append(f"{d.get('name') or d['host']}: {exc}")
                meta = topo.setdefault("meta", {})
                meta["version"] = int(meta.get("version") or 1) + 1
                save_topology(topo)
                _last_routeros_status.update({"configured": True, "connected": synced > 0, "lastSyncAt": now_iso, "lastError": errors[0] if errors and synced == 0 else None, "syncedCount": synced})
            self._send_json(HTTPStatus.OK, {
                "ok": True,
                "synced": synced,
                "matched": matched_tot,
                "imported": imported_tot,
                "unmatched": unmatched_tot,
                "unmatchedSample": unmatched_sample[:6],
                "errors": errors,
                "durationMs": int((time.monotonic() - t0) * 1000),
                "version": meta["version"],
                "snapshot": last_snap,
                "topology": topo,
            })
        except Exception as exc:
            _last_routeros_status.update({"connected": False, "lastError": str(exc)})
            self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})

    def _handle_nebula_test(self) -> None:
        try:
            body = self._read_json_body(allow_empty=True) or {}
            inc = body.get("nebula") if isinstance(body.get("nebula"), dict) else body
            snap = _nebula.fetch_snapshot(
                api_key_override=str(inc.get("apiKey") or ""),
                org_id_override=str(inc.get("orgId") or ""),
                site_id_override=str(inc.get("siteId") or ""),
            )
            self._send_json(HTTPStatus.OK, snap)
        except Exception as exc:
            self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})

    def _handle_nebula_sync(self) -> None:
        try:
            if not _nebula.is_configured:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": "Zyxel Nebula not configured (enable and enter API key + Org ID in Settings)"})
                return
            body = self._read_json_body(allow_empty=True) or {}
            import_unmatched = bool(body.get("importUnmatched"))
            now_iso = datetime.datetime.now().astimezone().isoformat(timespec="seconds")
            t0 = time.monotonic()
            with _scan_lock:
                snap = _nebula.fetch_snapshot()
                topo = load_topology()
                res = apply_nebula_snapshot(topo, snap, now_iso, import_unmatched=import_unmatched)
                meta = topo.setdefault("meta", {})
                meta["version"] = int(meta.get("version") or 1) + 1
                save_topology(topo)
                _last_nebula_status.update({"configured": True, "connected": True, "lastSyncAt": now_iso, "lastError": None, "deviceCount": int(snap.get("deviceCount") or 0)})
            self._send_json(HTTPStatus.OK, {
                "ok": True,
                "durationMs": int((time.monotonic() - t0) * 1000),
                "version": meta["version"],
                "snapshot": snap,
                "matched": res.get("matched", 0),
                "imported": res.get("imported", 0),
                "unmatched": res.get("unmatched", 0),
                "unmatchedSample": res.get("unmatchedSample") or [],
                "topologyResult": res.get("topology") or {},
                "topology": topo,
            })
        except Exception as exc:
            _last_nebula_status.update({"connected": False, "lastError": str(exc)})
            self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})

    def _handle_aruba_test(self) -> None:
        try:
            body = self._read_json_body(allow_empty=True) or {}
            inc = body.get("aruba") if isinstance(body.get("aruba"), dict) else body
            sid = str(inc.get("switchId") or "").strip()
            saved_s = next((s for s in _aruba_switches if s.get("id") == sid), None) if sid else None
            host = inc.get("host") or (saved_s["host"] if saved_s else "")
            port = _parse_port(inc.get("port") or (saved_s["port"] if saved_s else 443), 443)
            https = bool(inc["https"]) if "https" in inc else (saved_s["https"] if saved_s else True)
            verify = bool(inc["verifySsl"]) if "verifySsl" in inc else (saved_s["verifySsl"] if saved_s else False)
            user = str(inc.get("user") or (saved_s["user"] if saved_s else "admin")).strip() or "admin"
            pw = str(inc.get("password") or "") or (saved_s["password"] if saved_s else "")
            snap = _aruba.fetch_snapshot(host=host, port=port, https=https, verify_ssl=verify, user=user, password=pw)
            self._send_json(HTTPStatus.OK, snap)
        except Exception as exc:
            self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})

    def _handle_aruba_sync(self) -> None:
        try:
            body = self._read_json_body(allow_empty=True) or {}
            sid = str(body.get("switchId") or "").strip() if isinstance(body, dict) else ""
            import_unmatched = bool(body.get("importUnmatched")) if isinstance(body, dict) else False
            if not _aruba.cfg.enabled:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": "HP Aruba Switch API is disabled in Settings"})
                return
            targets = [s for s in _aruba_switches if (not sid or s.get("id") == sid) and s.get("host") and s.get("password")]
            if not targets:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": "No configured HP Aruba switches"})
                return
            now_iso = datetime.datetime.now().astimezone().isoformat(timespec="seconds")
            t0 = time.monotonic()
            synced, errors, last_snap = 0, [], None
            matched_tot = imported_tot = unmatched_tot = 0
            unmatched_sample: list[dict[str, Any]] = []
            with _scan_lock:
                topo = load_topology()
                for s in targets:
                    try:
                        snap = _aruba.fetch_snapshot(host=s["host"], port=s["port"], https=s["https"], verify_ssl=s["verifySsl"], user=s["user"], password=s["password"])
                        ar = apply_aruba_snapshot(topo, snap, now_iso, host=s["host"], import_unmatched=import_unmatched)
                        matched_tot += int(ar.get("matched") or 0)
                        imported_tot += int(ar.get("imported") or 0)
                        unmatched_tot += int(ar.get("unmatched") or 0)
                        unmatched_sample.extend(ar.get("unmatchedSample") or [])
                        synced += 1
                        last_snap = snap
                    except Exception as exc:
                        errors.append(f"{s.get('name') or s['host']}: {exc}")
                meta = topo.setdefault("meta", {})
                meta["version"] = int(meta.get("version") or 1) + 1
                save_topology(topo)
                _last_aruba_status.update({"configured": True, "connected": synced > 0, "lastSyncAt": now_iso, "lastError": errors[0] if errors and synced == 0 else None, "syncedCount": synced})
            self._send_json(HTTPStatus.OK, {
                "ok": True,
                "synced": synced,
                "matched": matched_tot,
                "imported": imported_tot,
                "unmatched": unmatched_tot,
                "unmatchedSample": unmatched_sample[:6],
                "errors": errors,
                "durationMs": int((time.monotonic() - t0) * 1000),
                "version": meta["version"],
                "snapshot": last_snap,
                "topology": topo,
            })
        except Exception as exc:
            _last_aruba_status.update({"connected": False, "lastError": str(exc)})
            self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})

    def _handle_aruba_central_test(self) -> None:
        try:
            body = self._read_json_body(allow_empty=True) or {}
            inc = body.get("arubaCentral") if isinstance(body.get("arubaCentral"), dict) else body
            snap = _aruba_central.fetch_snapshot(
                base_url_override=str(inc.get("baseUrl") or ""),
                access_token_override=str(inc.get("accessToken") or ""),
                client_id_override=str(inc.get("clientId") or ""),
                client_secret_override=str(inc.get("clientSecret") or ""),
                refresh_token_override=str(inc.get("refreshToken") or ""),
            )
            self._send_json(HTTPStatus.OK, snap)
        except Exception as exc:
            self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})

    def _handle_aruba_central_sync(self) -> None:
        try:
            if not _aruba_central.is_configured:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": "Aruba Central not configured (enable and enter Base URL + Token in Settings)"})
                return
            body = self._read_json_body(allow_empty=True) or {}
            import_unmatched = bool(body.get("importUnmatched")) if isinstance(body, dict) else False
            now_iso = datetime.datetime.now().astimezone().isoformat(timespec="seconds")
            t0 = time.monotonic()
            with _scan_lock:
                snap = _aruba_central.fetch_snapshot()
                topo = load_topology()
                res = apply_aruba_central_snapshot(topo, snap, now_iso, import_unmatched=import_unmatched)
                meta = topo.setdefault("meta", {})
                meta["version"] = int(meta.get("version") or 1) + 1
                save_topology(topo)
                _last_aruba_central_status.update({"configured": True, "connected": True, "lastSyncAt": now_iso, "lastError": None, "apCount": int(snap.get("apCount") or 0)})
            self._send_json(HTTPStatus.OK, {
                "ok": True,
                "durationMs": int((time.monotonic() - t0) * 1000),
                "version": meta["version"],
                "snapshot": snap,
                "matched": res.get("matched", 0),
                "imported": res.get("imported", 0),
                "unmatched": res.get("unmatched", 0),
                "unmatchedSample": res.get("unmatchedSample") or [],
                "topology": topo,
            })
        except Exception as exc:
            _last_aruba_central_status.update({"connected": False, "lastError": str(exc)})
            self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})

    def _handle_homey_test(self) -> None:
        try:
            body = self._read_json_body(allow_empty=True) or {}
            inc = body.get("homey") if isinstance(body.get("homey"), dict) else body
            snap = _homey.fetch_snapshot(
                host_override=str(inc.get("host") or ""),
                port_override=inc.get("port"),
                https_override=inc["https"] if "https" in inc else None,
                verify_ssl_override=inc["verifySsl"] if "verifySsl" in inc else None,
                token_override=str(inc.get("token") or ""),
            )
            self._send_json(HTTPStatus.OK, snap)
        except Exception as exc:
            self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})

    def _handle_homey_sync(self) -> None:
        try:
            if not _homey.is_configured:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": "Homey not configured (enable and enter host + Bearer token in Settings)"})
                return
            now_iso = datetime.datetime.now().astimezone().isoformat(timespec="seconds")
            t0 = time.monotonic()
            with _scan_lock:
                snap = _homey.fetch_snapshot()
                topo = load_topology()
                res = apply_homey_snapshot(topo, snap, now_iso, host=_homey.cfg.host, sync_to_map=_homey.cfg.sync_to_map)
                meta = topo.setdefault("meta", {})
                meta["version"] = int(meta.get("version") or 1) + 1
                save_topology(topo)
                _last_homey_status.update({"configured": True, "connected": True, "lastSyncAt": now_iso, "lastError": None, "deviceCount": int(snap.get("deviceCount") or 0)})
            self._send_json(HTTPStatus.OK, {"ok": True, "durationMs": int((time.monotonic() - t0) * 1000), "version": meta["version"], "snapshot": snap, **res, "topology": topo})
        except Exception as exc:
            _last_homey_status.update({"connected": False, "lastError": str(exc)})
            self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})

    def _handle_homey_clear_nodes(self) -> None:
        try:
            with _scan_lock:
                topo = load_topology()
                removed = remove_homey_map_nodes(topo)
                meta = topo.setdefault("meta", {})
                meta["version"] = int(meta.get("version") or 1) + 1
                save_topology(topo)
            self._send_json(HTTPStatus.OK, {"ok": True, "removed": removed, "version": meta["version"], "topology": topo})
        except Exception as exc:
            self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})

    def _handle_speedtest_tracker(self, sync: bool = False) -> None:
        try:
            body = self._read_json_body(allow_empty=True)
            saved = _read_settings_file()
            st_cfg = saved.get("speedtestTracker") if isinstance(saved.get("speedtestTracker"), dict) else {}
            inc = (body.get("speedtestTracker") if isinstance(body, dict) and isinstance(body.get("speedtestTracker"), dict) else body) if isinstance(body, dict) else {}
            host = str(inc.get("host") or st_cfg.get("host") or "192.168.0.2").strip()
            https = bool(inc["https"]) if "https" in inc and inc["https"] is not None else bool(st_cfg.get("https", False))
            port = _parse_port(inc.get("port") if inc.get("port") not in (None, "") else st_cfg.get("port", 80), 443 if https else 80)
            tok = str(inc.get("token") or st_cfg.get("token") or "").strip()
            hist_path = str(Path(TOPOLOGY_PATH).parent / "isp-speed.json") if sync else ""
            res = fetch_speedtest_tracker(host, port=port, use_https=https, token=tok, history_path=hist_path)
            self._send_json(HTTPStatus.OK, res)
        except Exception as exc:
            self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})

    def _handle_ha_test(self) -> None:
        try:
            body = self._read_json_body(allow_empty=True)
            cfg = _ha.cfg
            if isinstance(body, dict) and body:
                host_v = validate_ha_host(str(body.get("host") or cfg.host))
                port_v = _parse_port(body.get("port"), cfg.port or 8123)
                https_v = bool(body["https"]) if "https" in body and body["https"] is not None else cfg.https
                tok_v = str(body.get("token") or "").strip() or cfg.token
                client = HomeAssistantClient(HaConfig(enabled=True, host=host_v, port=port_v, https=https_v, token=tok_v))
            else:
                client = _ha
            res = client.test_connection()
            _last_ha_status.update({
                "connected": True,
                "lastError": None,
                "locationName": res.get("locationName", ""),
                "version": res.get("version", ""),
                "climateCount": int(res.get("climateCount") or 0),
            })
            self._send_json(HTTPStatus.OK, res)
        except Exception as exc:
            _last_ha_status["connected"] = False
            _last_ha_status["lastError"] = str(exc)
            self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})

    def _handle_ha_publish_sensors(self) -> None:
        try:
            res = _ha.publish_lanmap_sensors(load_topology())
            self._send_json(HTTPStatus.OK, res)
        except Exception as exc:
            self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})

    def _handle_ha_sync(self) -> None:
        try:
            climates = _ha.fetch_climate_devices()
            now_iso = datetime.datetime.now().astimezone().isoformat(timespec="seconds")
            with _scan_lock:
                topo = load_topology()
                summary = apply_ha_snapshot(topo, climates, _ha.cfg.host)
                meta = topo.setdefault("meta", {})
                meta["version"] = int(meta.get("version") or 1) + 1
                save_topology(topo)
            _last_ha_status.update({
                "connected": True,
                "lastSyncAt": now_iso,
                "lastError": None,
                "climateCount": len(climates),
            })
            self._send_json(HTTPStatus.OK, {
                "ok": True,
                "version": int(meta["version"]),
                "climates": climates,
                "summary": summary,
                "topology": topo,
                "homeAssistant": _get_sanitized_settings()["homeAssistant"],
            })
        except Exception as exc:
            _last_ha_status["connected"] = False
            _last_ha_status["lastError"] = str(exc)
            self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})

    def _handle_ha_publish_sensors(self) -> None:
        try:
            res = _ha.publish_lanmap_sensors(load_topology())
            self._send_json(HTTPStatus.OK, res)
        except Exception as exc:
            self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})

    def _handle_ha_clear_nodes(self) -> None:
        try:
            with _scan_lock:
                topo = load_topology()
                removed = remove_ha_map_nodes(topo)
                meta = topo.setdefault("meta", {})
                if removed > 0:
                    meta["version"] = int(meta.get("version") or 1) + 1
                    save_topology(topo)
            self._send_json(HTTPStatus.OK, {
                "ok": True,
                "removedCount": removed,
                "version": int(meta.get("version") or 1),
                "topology": topo,
            })
        except Exception as exc:
            self._send_json(HTTPStatus.INTERNAL_SERVER_ERROR, {"ok": False, "error": str(exc)})

    def _handle_ha_mdns(self) -> None:
        try:
            found = discover_matter_mdns(1.5)
            self._send_json(HTTPStatus.OK, {"ok": True, "devices": found})
        except Exception as exc:
            self._send_json(HTTPStatus.INTERNAL_SERVER_ERROR, {"ok": False, "error": str(exc)})

    def _handle_export_bundle(self) -> None:
        try:
            buf = io.BytesIO()
            with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
                topo = load_topology()
                zf.writestr("topology.json", json.dumps(topo, indent=2, ensure_ascii=False))
                if (DATA_DIR / "mac-cache.json").is_file():
                    zf.write(DATA_DIR / "mac-cache.json", "mac-cache.json")
                if (DATA_DIR / "history.json").is_file():
                    zf.write(DATA_DIR / "history.json", "history.json")
                img_dir = DATA_DIR / "images"
                if img_dir.is_dir():
                    for p in img_dir.iterdir():
                        if p.is_file() and re.match(r"^[a-zA-Z0-9._-]+$", p.name):
                            zf.write(p, f"images/{p.name}")
                ver = int((topo.get("meta") or {}).get("version") or 1)
                zf.writestr("manifest.json", json.dumps({
                    "exportedAt": datetime.datetime.now().astimezone().isoformat(timespec="seconds"),
                    "version": ver,
                    "format": "lanmap-bundle-v1",
                }, indent=2))
            data_bytes = buf.getvalue()
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", "application/zip")
            self.send_header("Content-Disposition", f'attachment; filename="lanmap-bundle-v{ver}.zip"')
            self.send_header("Content-Length", str(len(data_bytes)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(data_bytes)
        except Exception as exc:
            self._send_json(HTTPStatus.INTERNAL_SERVER_ERROR, {"ok": False, "error": str(exc)})

    def _handle_import_bundle(self) -> None:
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if length <= 0 or length > 25 * 1024 * 1024:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": "Invalid bundle size (max 25 MB)"})
                return
            raw = self.rfile.read(length)
            restored_images = 0
            with zipfile.ZipFile(io.BytesIO(raw), "r") as zf:
                if "topology.json" not in zf.namelist():
                    self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": "Bundle missing topology.json"})
                    return
                new_topo = json.loads(zf.read("topology.json").decode("utf-8"))
                if not isinstance(new_topo, dict) or not isinstance(new_topo.get("nodes"), list):
                    self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": "Invalid topology.json in bundle"})
                    return
                with _scan_lock:
                    try:
                        _backups.create_backup(load_topology(), reason="pre-bundle-import")
                    except Exception:
                        pass
                    meta = new_topo.setdefault("meta", {})
                    meta["version"] = int(meta.get("version") or 1) + 1
                    save_topology(new_topo)
                img_dir = DATA_DIR / "images"
                img_dir.mkdir(parents=True, exist_ok=True)
                for info in zf.infolist():
                    if info.is_dir():
                        continue
                    name = info.filename.replace("\\", "/")
                    if name.startswith("images/") and "/" not in name[7:] and re.match(r"^[a-zA-Z0-9._-]+$", name[7:]):
                        if info.file_size <= 5 * 1024 * 1024:
                            (img_dir / name[7:]).write_bytes(zf.read(info.filename))
                            restored_images += 1
            self._send_json(HTTPStatus.OK, {
                "ok": True,
                "version": int(meta["version"]),
                "restoredImages": restored_images,
                "topology": new_topo,
            })
        except zipfile.BadZipFile:
            self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": "Invalid ZIP archive"})
        except Exception as exc:
            self._send_json(HTTPStatus.INTERNAL_SERVER_ERROR, {"ok": False, "error": str(exc)})


def _background_enrich_after_onboarding() -> None:
    """Enrich unmapped MACs and topology vendors asynchronously after onboarding completes."""
    if _stop_event.wait(0.8):
        return
    try:
        with _scan_lock:
            items = list(_last_new_macs)
        for item in items:
            if _stop_event.is_set():
                return
            mac = str(item.get("mac") or "")
            if mac:
                try:
                    vendor, mac_info = _lookup_new_mac_info(mac, str(item.get("vendor") or ""))
                    if vendor:
                        item["vendor"] = vendor
                    if mac_info is not None:
                        item["macInfo"] = mac_info
                except Exception:
                    pass
            if not item.get("hostname"):
                ips = item.get("ips") or []
                if ips:
                    try:
                        hn = resolve_hostname(str(ips[0]))
                        if hn:
                            item["hostname"] = hn
                    except Exception:
                        pass
        # Also enrich auto-placed onboarding nodes in topology.json (hostnames + MAC info)
        with _scan_lock:
            topo = load_topology()
            nodes = topo.get("nodes") or []
            changed = False
            for node in nodes:
                if _stop_event.is_set():
                    return
                nid = str(node.get("id") or "")
                if not nid.startswith("dev-"):
                    continue
                ips = [str(x) for x in (node.get("ips") or []) if x]
                cur_lbl = str(node.get("label") or "").strip()
                if ips and (not cur_lbl or cur_lbl == ips[0]):
                    try:
                        hn = resolve_hostname(ips[0])
                        if hn:
                            node["label"] = hn
                            changed = True
                    except Exception:
                        pass
            if changed:
                meta = topo.setdefault("meta", {})
                meta["version"] = int(meta.get("version") or 1) + 1
                save_topology(topo)
        _startup_mac_enrich()
    except Exception as exc:
        log(f"Post-onboarding MAC enrichment skipped: {exc}")


def _startup_mac_enrich() -> None:
    if _stop_event.wait(2.0):
        return
    cfg = _get_raw_maclookup_settings()
    if not (cfg.get("enabled") and cfg.get("autoEnrich")):
        return
    try:
        with _scan_lock:
            if _stop_event.is_set():
                return
            topo = load_topology()
            res = _mac_lookup.enrich_topology(topo, only_missing=True, stop_event=_stop_event)
            if res.get("enriched", 0) > 0:
                save_topology(topo)
                log(
                    f"Startup MAC enrichment done: {res['enriched']} enriched "
                    f"({res['fromCache']} cached, {res['apiCalls']} API calls, {res['errors']} errors)"
                )
    except Exception as exc:
        log(f"Startup MAC enrichment skipped: {exc}")


_auto_backup_lock = threading.Lock()


def _maybe_run_auto_backup() -> None:
    global _last_auto_backup_ts
    with _settings_lock:
        hours = _auto_backup_hours
    if hours not in (24, 168):
        return
    with _auto_backup_lock:
        now = time.time()
        if _last_auto_backup_ts <= 0.0:
            try:
                existing = _backups.list_backups()
                if existing:
                    newest_path = _backups.backups_dir / existing[0]["name"]
                    if newest_path.is_file():
                        _last_auto_backup_ts = newest_path.stat().st_mtime
            except Exception:
                pass
        if (now - _last_auto_backup_ts) >= hours * 3600:
            with _scan_lock:
                topo = load_topology()
                created = _backups.create_backup(topo, label="auto-sched")
                _last_auto_backup_ts = time.time()
            log(f"Scheduled auto-backup ({hours}h) created {created['name']}")
            try:
                from lannoc_backup_offsite import sync_backup_offsite
                sync_backup_offsite(DATA_DIR, topo, force=False)
            except Exception as exc:
                log(f"Offsite backup sync error: {exc}")


_last_sched_report_ts: float = 0.0
_sched_report_lock = threading.Lock()
_REPORT_OAUTH_STATES: dict[str, tuple[str, str, float]] = {}
_REPORT_OAUTH_LOCK = threading.Lock()


def _maybe_run_scheduled_report() -> None:
    # Two background threads call this; only one may run it at a time.
    if not _sched_report_lock.acquire(blocking=False):
        return
    try:
        _maybe_run_scheduled_report_locked()
        for sc in due_report_schedules(DATA_DIR):
            _run_report_schedule(sc)
    except Exception as exc:
        log(f"Report schedules error: {exc}")
    finally:
        _sched_report_lock.release()


_NETWORK_REPORT_TITLES = {
    "network_executive": "Network Executive Summary (PDF)", "network_full": "Full Network Report (PDF)",
    "network_inventory": "Device Inventory (PDF)", "network_changes": "Changes & Drift (PDF)",
    "exec_report": "Executive Network Health Report (HTML)", "assets_csv": "Asset Register (CSV)",
    "compliance_pack": "Compliance & MSP Audit Pack (ZIP)",
}


def _report_schedule_attachments(sc: dict[str, Any]) -> tuple[list[tuple[str, str, bytes]], list[str]]:
    """Build every report in a schedule. Schedules are set up by administrators, so RMM reports cover every
    customer unless the schedule picks one; network-wide reports and exports are never per customer."""
    cid = str(sc.get("customer_id") or "")
    atts: list[tuple[str, str, bytes]] = []
    lines: list[str] = []
    with _settings_lock:
        saved = _read_settings_file()
    topo = load_topology()
    stamp = time.strftime("%Y-%m-%d")
    for rt in sc.get("report_types") or []:
        try:
            if rt.startswith("network_"):
                mode = rt.split("_", 1)[1]
                base_path = str(Path(TOPOLOGY_PATH).parent / "baseline.json")
                bdiff = diff_golden_baseline(base_path, topo) if os.path.exists(base_path) else None
                tracked = saved.get("trackedDomainsCerts") if isinstance(saved.get("trackedDomainsCerts"), list) else []
                atts.append((f"lannoc-{mode}-{stamp}.pdf", "application/pdf",
                             build_pdf_report(topo, mode, _history.get_payload(), bdiff, tracked, _wan_latency.snapshot() or None)))
                lines.append(f"- {_NETWORK_REPORT_TITLES[rt]}")
            elif rt == "exec_report":
                atts.append((f"lannoc-executive-health-{stamp}.html", "text/html", render_executive_report_html(saved, topo).encode("utf-8")))
                lines.append(f"- {_NETWORK_REPORT_TITLES[rt]}")
            elif rt == "assets_csv":
                atts.append((f"lannoc-assets-{stamp}.csv", "text/csv", export_assets_csv(topo).encode("utf-8")))
                lines.append(f"- {_NETWORK_REPORT_TITLES[rt]}")
            elif rt == "compliance_pack":
                raw_zip, fname = build_compliance_audit_pack_zip(saved, topo, DATA_DIR)
                atts.append((fname, "application/zip", raw_zip))
                lines.append(f"- {_NETWORK_REPORT_TITLES[rt]}")
            else:
                term_rows = lannoc_session_log.usage_rows(DATA_DIR, since_ts=time.time() - 30 * 86400) if rt == "terminal_usage" else None
                res = generate_report(DATA_DIR, rt, customer_id=cid, rmm_agents=(list_rmm_agents(DATA_DIR).get("agents") or []),
                                      rmm_audit=read_rmm_audit(DATA_DIR, limit=500), terminal_sessions=term_rows)
                if not res.get("ok"):
                    lines.append(f"- {rt}: could not be generated ({res.get('error')})")
                    continue
                atts.append((f"lannoc-{rt}-{stamp}.html", "text/html", res["html"].encode("utf-8")))
                atts.append((f"lannoc-{rt}-{stamp}.csv", "text/csv", res["csv"].encode("utf-8")))
                kpis = ", ".join(f"{k.replace('_', ' ')}: {v}" for k, v in (res.get("summary") or {}).items())
                lines.append(f"- {res['report']['title']}" + (f" ({kpis})" if kpis else ""))
        except Exception as exc:
            lines.append(f"- {rt}: could not be generated ({exc})")
    return atts, lines


def _run_report_schedule(sc: dict[str, Any], manual: bool = False) -> dict[str, Any]:
    with _settings_lock:
        rep = dict((_read_settings_file().get("reports") or {}))
    if sc.get("recipients"):
        rep["to"] = ", ".join(sc["recipients"])
    if not str(rep.get("to") or "").strip():
        res = {"ok": False, "error": "No recipients: add them to the schedule or set the report e-mail recipients."}
    elif not (rep.get("smtpHost") or rep.get("refreshToken")):
        res = {"ok": False, "error": "E-mail delivery is not set up (Settings, Automated Reports & Email)."}
    else:
        atts, lines = _report_schedule_attachments(sc)
        if not atts:
            res = {"ok": False, "error": "None of the reports could be generated: " + " ".join(lines)}
        else:
            body = (f"{sc.get('name') or 'Z9 Control Center reports'} ({sc.get('frequency')}"
                    + (f", customer {sc.get('customer_id')}" if sc.get("customer_id") else "") + ")\n\n"
                    + "\n".join(lines) + "\n\nThe reports are attached.")
            try:
                res = send_report_email(rep, f"[Z9 Control Center] {sc.get('name') or 'Scheduled reports'}", body, atts)
            except Exception as exc:
                res = {"ok": False, "error": str(exc)}
    mark_report_schedule_run(DATA_DIR, str(sc.get("id") or ""), bool(res.get("ok")), str(res.get("error") or ""), manual=manual)
    if not res.get("ok"):
        log(f"Report schedule '{sc.get('name')}' failed: {res.get('error')}")
    return res


def _maybe_run_scheduled_report_locked() -> None:
    global _last_sched_report_ts
    try:
        saved = _read_settings_file()
        rep = saved.get("reports") if isinstance(saved.get("reports"), dict) else {}
        if not rep.get("enabled"):
            return
        hours = int(rep.get("scheduleHours") or 0)
        if hours not in (24, 168):
            return
        now = time.time()
        if _last_sched_report_ts <= 0.0 and rep.get("lastSentAt"):
            try:
                _last_sched_report_ts = datetime.datetime.fromisoformat(str(rep["lastSentAt"])).timestamp()
            except Exception:
                _last_sched_report_ts = 0.0
        if (now - _last_sched_report_ts) < hours * 3600:
            return
        _last_sched_report_ts = now
        mode = str(rep.get("mode") or "executive").strip().lower()
        fmt = str(rep.get("format") or "pdf").strip().lower()
        topo = load_topology()
        hist = _history.get_payload()
        tracked = saved.get("trackedDomainsCerts") if isinstance(saved.get("trackedDomainsCerts"), list) else []
        wan_lat = (_wan_latency.snapshot() or None)
        base_path = str(Path(TOPOLOGY_PATH).parent / "baseline.json")
        bdiff = diff_golden_baseline(base_path, topo) if os.path.exists(base_path) else None
        atts = []
        if fmt in ("pdf", "both"):
            atts.append((f"lannoc-{mode}-report.pdf", "application/pdf", build_pdf_report(topo, mode, hist, bdiff, tracked, wan_lat)))
        if fmt in ("xml", "both"):
            atts.append((f"lannoc-{mode}-report.xml", "application/xml", build_xml_report(topo, mode, hist, bdiff, tracked, wan_lat)))
        res = send_report_email(rep, f"[Z9 Control Center] Scheduled {mode.title()} Report", f"Attached is your scheduled Z9 Control Center {mode} report.", atts)
        if not res.get("ok"):
            # Try again in an hour instead of waiting a whole day / week after a failed send.
            _last_sched_report_ts = now - hours * 3600 + 3600
        with _settings_lock:
            s2 = _read_settings_file()
            r2 = dict(s2.get("reports") or {}) if isinstance(s2.get("reports"), dict) else {}
            if res.get("ok"):
                r2["lastSentAt"] = datetime.datetime.now().astimezone().isoformat(timespec="seconds")
                r2["lastError"] = ""
            else:
                r2["lastError"] = str(res.get("error") or "")
            s2["reports"] = r2
            _write_settings_file(s2)
    except Exception as exc:
        log(f"Scheduled report error: {exc}")


def _sync_wan_nodes_from_latency(sample: dict[str, Any]) -> None:
    """Sync WAN/modem topology node status from periodic WAN latency checks on state transitions."""
    loss = sample.get("wanLossPct")
    dns_ms = sample.get("dnsMs")
    if loss is None and dns_ms is None:
        return

    try:
        internet_online = (loss is not None and float(loss) < 100.0) or (dns_ms is not None)
    except (TypeError, ValueError):
        internet_online = dns_ms is not None

    try:
        wan_rtt = int(round(float(sample["wanMs"]))) if sample.get("wanMs") is not None else None
    except (TypeError, ValueError):
        wan_rtt = None

    if not internet_online:
        internet_online, fallback_rtt = check_internet_connectivity()
        if fallback_rtt is not None:
            wan_rtt = fallback_rtt

    now_iso = datetime.datetime.now().astimezone().isoformat(timespec="seconds")
    with _scan_lock:
        topo = load_topology()
        wan_nodes = [n for n in topo.get("nodes", []) if isinstance(n, dict) and is_wan_node(n)]
        if not any(n.get("online") is not internet_online for n in wan_nodes):
            return

        any_went_down = False
        for node in wan_nodes:
            nid = str(node.get("id") or "")
            label = node.get("label", nid)
            prev_val = node.get("online")
            node["online"] = internet_online
            if internet_online:
                node["lastSeen"] = now_iso
                if str(node.get("category") or "").strip().lower() == "wan" and wan_rtt is not None:
                    node["pingMs"] = wan_rtt
                if prev_val is False:
                    detail = f"Internet connected ({wan_rtt}ms)" if wan_rtt is not None else "Internet connected"
                    _history.add_event("online", nid, label, detail, now_iso, persist=False)
            else:
                if prev_val is True:
                    any_went_down = True
                    _history.add_event("offline", nid, label, "Internet disconnected", now_iso, persist=False)
                    if node.get("critical") is True:
                        _alerts.notify("critical_offline", nid, label, f"Critical device {label} went offline (Internet disconnected)", now_iso)

        if any_went_down:
            _alerts.notify("wan_down", "wan", "WAN Uplink", "Internet connection lost", now_iso)

        _history.flush()
        meta = topo.setdefault("meta", {})
        meta["version"] = int(meta.get("version") or 1) + 1
        save_topology(topo)

        if _get_raw_alert_settings().get("onBaselineDrift"):
            try:
                base_path = str(Path(TOPOLOGY_PATH).parent / "baseline.json")
                if os.path.exists(base_path):
                    diff = diff_golden_baseline(base_path, topo)
                    miss_n = len(diff.get("missingNodes") or [])
                    add_n = len(diff.get("addedNodes") or [])
                    miss_l = len(diff.get("missingLinks") or [])
                    if miss_n or add_n or miss_l:
                        _alerts.notify(
                            "baseline_drift",
                            "baseline",
                            "Golden Baseline Drift",
                            f"{miss_n} missing node(s), {add_n} added node(s), {miss_l} missing link(s)",
                            now_iso,
                        )
            except Exception:
                pass


def background_ops_monitor() -> None:
    """Periodic 60s background monitor for WAN latency/jitter and scheduled backups."""
    if _stop_event.wait(1.5):
        return
    last_wan_mono = 0.0
    while not _stop_event.is_set():
        now_mono = time.monotonic()
        try:
            lannoc_status_history.maybe_record(DATA_DIR, load_topology)  # /status 30-day bars
            lannoc_file_relay.sweep_idle()  # end file manager sessions nobody uses any more
        except Exception as exc:
            log(f"Status history sample error: {exc}")
        if _get_wan_monitor_enabled() and (last_wan_mono == 0.0 or (now_mono - last_wan_mono) >= 58.0):
            try:
                sample = _wan_latency.sample_now()
                last_wan_mono = time.monotonic()
                _sync_wan_nodes_from_latency(sample)
            except Exception as exc:
                log(f"WAN latency monitor error: {exc}")

        try:
            _maybe_run_auto_backup()
            _maybe_run_scheduled_report()
        except Exception as exc:
            log(f"Scheduled auto-backup check failed: {exc}")

        if _ops_wake_event.wait(timeout=60.0):
            _ops_wake_event.clear()


def background_scanner() -> None:
    last_logged_interval: int | None = None
    while not _stop_event.is_set():
        with _settings_lock:
            interval = _scan_interval
        if interval != last_logged_interval:
            if interval > 0:
                log(f"Background auto-scan enabled every {interval}s")
            elif last_logged_interval is not None:
                log("Background auto-scan paused (interval = 0s)")
            last_logged_interval = interval

        if interval <= 0:
            _scan_wake_event.wait()
            _scan_wake_event.clear()
            continue

        deadline = time.monotonic() + interval
        interval_changed = False
        while not _stop_event.is_set():
            rem = deadline - time.monotonic()
            if rem <= 0:
                break
            if _scan_wake_event.wait(timeout=min(rem, 2.0)):
                _scan_wake_event.clear()
                with _settings_lock:
                    new_interval = _scan_interval
                if new_interval != interval:
                    interval_changed = True
                    break
        if _stop_event.is_set() or interval_changed:
            continue
        try:
            run_quick_scan()
        except Exception as exc:
            log(f"Scheduled scan failed: {exc}")
        try:
            _maybe_run_auto_backup()
            _maybe_run_scheduled_report()
        except Exception as exc:
            log(f"Scheduled auto-backup failed: {exc}")


def _local_ai_for_features() -> dict[str, Any]:
    """The Local AI settings (Settings > Local AI & Copilot) for features that call Ollama directly
    (NetBrain fallback, root-cause correlator). Empty unless it is switched on and is an Ollama server."""
    try:
        cfg = get_ai_config(DATA_DIR, redact=False)["config"]
    except Exception:
        return {}
    if not cfg.get("enabled") or str(cfg.get("provider") or "ollama") != "ollama":
        return {}
    return cfg


def _session_summary_ai(system: str, user: str) -> dict[str, Any]:
    with _settings_lock:
        saved = _read_settings_file()
    ui_lang = str((saved.get("uiPreferences") or {}).get("lang") or "en")
    return ai_complete(DATA_DIR, system, user, ui_lang=ui_lang, timeout=240)


def _session_log_ended(data_dir: Path, entry: dict[str, Any]) -> None:
    """Automatic AI summary of a Web Terminal session when it ends (Settings > Local AI & Copilot)."""
    if entry.get("kind") != "pty" or not int(entry.get("commands") or 0):
        return
    try:
        cfg = get_ai_config(data_dir, redact=False)["config"]
    except Exception:
        return
    if not (cfg.get("enabled") and cfg.get("summarizeTerminalSessions")):
        return
    threading.Thread(
        target=lambda: lannoc_session_log.summarize_entry(data_dir, str(entry.get("id") or ""), _session_summary_ai),
        name="session-summary", daemon=True,
    ).start()


lannoc_session_log.set_end_hook(_session_log_ended)


def run_due_canary_checks() -> int:
    """Send the ransomware canary check to online agents that have a deployed canary (every 5 min each);
    the result comes back as the `report_canary` script callback."""
    import lannoc_security_ops as _sec
    from lannoc_rmm_agent import dispatch_signed_command
    online = {
        str(a.get("agent_id")) for a in (list_rmm_agents(DATA_DIR).get("agents") or [])
        if a.get("agent_id") and a.get("online") and not a.get("revoked") and (a.get("capabilities") or {}).get("remote_exec")
    }
    sent = 0
    for aid_c, os_c in _sec.due_canary_checks(DATA_DIR, online):
        interp_c, scr_c = _sec.build_canary_check_script(os_c)
        if dispatch_signed_command(DATA_DIR, aid_c, scr_c, shell=interp_c, script_name="[Security] Ransomware Canary Check", timeout_sec=30, actor="z9-canary").get("ok"):
            sent += 1
    return sent


def create_http_server(host: str | None = None, port: int | None = None) -> ThreadingHTTPServer:
    """Initialize state, background threads, and return a bound ThreadingHTTPServer (used by Windows standalone & main)."""
    ensure_topology_file()
    load_runtime_settings()
    if _setup_required():
        # Fresh install or upgrade from a version where the PIN was optional:
        # stay locked and print the one-time setup token.
        _get_or_create_setup_token()
    else:
        _consume_setup_token()  # remove a stale setup-token.txt
    bind_host = host if host is not None else HOST
    bind_port = int(port) if port is not None else PORT
    server = ThreadingHTTPServer((bind_host, bind_port), LanMapHandler)
    server.daemon_threads = True

    threading.Thread(target=background_scanner, daemon=True).start()
    threading.Thread(target=background_ops_monitor, daemon=True).start()
    threading.Thread(target=_startup_mac_enrich, daemon=True).start()

    def _v24_wol_scheduler_loop() -> None:
        while not _stop_event.wait(30.0):
            try:
                topo = load_topology()
                sub = str((topo.get("meta") or {}).get("subnet") or SUBNET_OVERRIDE or "192.168.0.0/24")
                fired = evaluate_due_wol_schedules(DATA_DIR, topo, send_wol, sub)
                for f in fired:
                    log(f"Scheduled WoL fired: {f.get('name')} ({f.get('sent')} packets)")
                def _run_sched_flow(fid: str) -> dict[str, Any]:
                    with _settings_lock:
                        cur = _read_settings_file()
                    return execute_flow(cur, topo, DATA_DIR, fid, dry_run=False)
                rmm_fired = evaluate_due_rmm_schedules(DATA_DIR, run_flow_fn=_run_sched_flow)
                for rf in rmm_fired:
                    log(f"Scheduled RMM run fired: {rf.get('schedule_id')} -> {rf.get('summary')}")
                try:
                    if evaluate_due_log_file_scans(DATA_DIR):
                        log("Custom log file rules scanned")
                except Exception as lg_exc:
                    log(f"Log file scan schedule error: {lg_exc}")
                try:
                    from lannoc_telemetry import evaluate_due_app_patching
                    apr = evaluate_due_app_patching(DATA_DIR)
                    if apr:
                        log(f"Third-party app patching sent to {apr.get('sent', 0)} endpoint(s)")
                except Exception as ap_exc:
                    log(f"App patching schedule error: {ap_exc}")
                try:
                    run_due_canary_checks()
                except Exception as can_exc:
                    log(f"Ransomware canary check error: {can_exc}")
                # Phase 30.1: Active Custom Probes (SNMP OID / TCP / HTTP), Scheduled Config Compliance, Auto Patch Approval
                try:
                    import lannoc_noc_pro as _np30
                    if int(time.time()) % 60 < 30:
                        _np30.poll_all_custom_probes(DATA_DIR)
                except Exception as prb_exc:
                    log(f"Custom probe poll error: {prb_exc}")
                try:
                    import lannoc_enterprise_ops as _eops30
                    _eops30.run_scheduled_config_compliance(DATA_DIR)
                    if int(time.time()) % 900 < 30:
                        _eops30.run_auto_patch_approval(DATA_DIR, scheduled=True)
                except Exception as eops_exc:
                    log(f"Enterprise ops scheduler error: {eops_exc}")
                try:
                    import lannoc_cve_laps as _p30bg
                    if int(time.time()) % 3600 < 30:
                        _p30bg.rotate_due_laps_passwords(DATA_DIR)
                except Exception as laps_exc:
                    log(f"LAPS auto-rotate error: {laps_exc}")
                # Rack environment sensors: polled only from the button before.
                global _rack_env_last_poll
                if time.time() - _rack_env_last_poll >= 300:
                    _rack_env_last_poll = time.time()
                    try:
                        from lannoc_telemetry import poll_rack_env_sensors, get_rack_env_sensors
                        if get_rack_env_sensors(DATA_DIR).get("sensors"):
                            with _settings_lock:
                                cur_env = _read_settings_file()
                            poll_rack_env_sensors(DATA_DIR, cur_env)
                    except Exception as exc_env:
                        log(f"Rack sensor poll failed: {exc_env}")
                # Nokia SR OS: service / SAP / SDP / LSP state every pollMin minutes (alerts on changes)
                global _nokia_sros_last_poll
                try:
                    with _settings_lock:
                        cur_nk = _read_settings_file()
                    nk = cur_nk.get("nokia") if isinstance(cur_nk.get("nokia"), dict) else {}
                    every = int(nk.get("pollMin", 5) if nk.get("pollMin") is not None else 5) * 60
                    if (nk.get("enabled") and str(nk.get("mode") or "") == "sros" and nk.get("host")
                            and nk.get("timetra", True) is not False and every > 0
                            and time.time() - _nokia_sros_last_poll >= every):
                        _nokia_sros_last_poll = time.time()
                        polls = NokiaSwitchClient(_nokia_cfg_from(nk)).fetch_sros_services()
                        changed = _nokia_record_sros(cur_nk, polls)
                        if changed:
                            log(f"Nokia SR OS poll: {changed} state change(s)")
                except Exception as exc_nk:
                    log(f"Nokia SR OS poll failed: {exc_nk}")
                # Self-healing rules: "if <device> offline > N min -> action"
                with _settings_lock:
                    cur_sh = _read_settings_file()
                for rid in due_self_heal_rules(cur_sh, topo):
                    try:
                        res_sh = execute_self_heal_rule(cur_sh, topo, DATA_DIR, rid)
                        log(f"Self-healing rule {rid} fired: {res_sh.get('message')}")
                    except Exception as exc_sh:
                        log(f"Self-healing rule {rid} failed: {exc_sh}")
                    with _settings_lock:  # store lastRun (also after a failure, so the cooldown applies)
                        fresh = _read_settings_file()
                        stamp = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
                        for r_sh in (fresh.get("v40SelfHeal") or []):
                            if isinstance(r_sh, dict) and str(r_sh.get("id")) == rid:
                                r_sh["lastRun"] = stamp
                        _write_settings_file(fresh)
            except Exception as exc:
                log(f"Scheduled WoL/RMM tick error: {exc}")

    threading.Thread(target=_v24_wol_scheduler_loop, daemon=True).start()
    try:  # ACME DNS-01 auto-renew: twice a day, only while the DNS Zones module is on
        import lannoc_dns_control as _dc_auto
        import lannoc_modules as _mods_auto
        _dc_auto.start_auto_renew_loop(DATA_DIR, _stop_event, lambda: _mods_auto.is_module_enabled(DATA_DIR, "dns_zones"), log=log)
    except Exception as exc:
        log(f"ACME auto-renew not started: {exc}")
    try:  # SNMP trap receiver: start again if it was running before the restart
        from lannoc_rmm_features import autostart_snmp_trap_listener
        _tr = autostart_snmp_trap_listener(DATA_DIR, _read_settings_file, load_topology)
        if _tr.get("running"):
            log(f"SNMP trap receiver listening on UDP {_tr.get('port')}")
        elif _tr.get("error"):
            log(f"SNMP trap receiver: {_tr.get('error')}")
    except Exception as exc_tr:
        log(f"SNMP trap receiver autostart failed: {exc_tr}")
    start_guest_wifi_scheduler(DATA_DIR, _read_settings_file)
    start_cloud_backup_scheduler(DATA_DIR)
    global _tls_manager
    _tls_manager = TlsServerManager(
        data_dir=DATA_DIR,
        handler_cls=LanMapHandler,
        bind_host=bind_host,
        http_port=bind_port,
        log_fn=log,
    )
    _tls_manager.start_background_services()
    log(f"Z9 Control Center HTTP server listening on http://{bind_host}:{bind_port}/ (topology: {TOPOLOGY_PATH})")
    return server


def main() -> None:
    server = create_http_server(HOST, PORT)
    start_flow_scheduler(DATA_DIR, _read_settings_file, load_topology)

    def _shutdown(signum: int, _frame: Any) -> None:
        log(f"Received signal {signum}, shutting down...")
        _stop_event.set()
        _scan_wake_event.set()
        _ops_wake_event.set()
        if _tls_manager is not None:
            _tls_manager.shutdown()
        threading.Thread(target=server.shutdown, daemon=True).start()

    signal.signal(signal.SIGTERM, _shutdown)
    signal.signal(signal.SIGINT, _shutdown)

    try:
        server.serve_forever()
    finally:
        server.server_close()
        log("Server stopped cleanly.")


if __name__ == "__main__":
    main()
