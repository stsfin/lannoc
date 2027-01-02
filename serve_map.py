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
import itertools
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

if sys.platform == "win32" and not getattr(subprocess.Popen, "_z9_no_window_patched", False):
    _orig_popen_init = subprocess.Popen.__init__
    _CREATE_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
    _CREATE_NEW_CONSOLE = getattr(subprocess, "CREATE_NEW_CONSOLE", 0x00000010)

    def _silent_popen_init(self, *args, **kwargs):
        cf = int(kwargs.get("creationflags") or 0)
        if not (cf & _CREATE_NEW_CONSOLE):
            kwargs["creationflags"] = cf | _CREATE_NO_WINDOW
        return _orig_popen_init(self, *args, **kwargs)

    subprocess.Popen.__init__ = _silent_popen_init  # type: ignore[method-assign]
    subprocess.Popen._z9_no_window_patched = True  # type: ignore[attr-defined]
import tempfile
import threading
import time
import zipfile
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Callable
import urllib.parse
from urllib.parse import parse_qs, unquote, urlparse

# The server's own settings were called LANMAP_… before 5.41. Until July 2027 or later each of them counts under its new name too, unless that is set.
for _name in [n for n in os.environ if n.startswith("LANMAP_")]:
    os.environ.setdefault("Z9_" + _name[7:], os.environ[_name])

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
    validate_dirigera_host,
)
from hue_client import (
    HueClient,
    HueConfig,
    validate_hue_host,
)
from sagemcom_client import (
    SagemcomClient,
    SagemcomConfig,
    validate_sagemcom_host,
)
from snmp_client import (
    SnmpConfig,
    validate_oid,
    validate_snmp_host,
)
from ilo_client import (
    IloClient,
    IloConfig,
    validate_ilo_host,
)
from swos_client import (
    SwosClient,
    SwosConfig,
    validate_swos_host,
)
from routeros_client import (
    RouterOsClient,
    RouterOsConfig,
    validate_ros_host,
)
from nebula_client import (
    NebulaClient,
    NebulaConfig,
)
from aruba_client import (
    ArubaClient,
    ArubaConfig,
    validate_aruba_host,
)
from aruba_central_client import (
    ArubaCentralClient,
    ArubaCentralConfig,
    validate_central_url,
)
from homey_client import (
    HomeyClient,
    HomeyConfig,
    validate_homey_host,
)
from ha_client import (
    HaConfig,
    HomeAssistantClient,
    validate_ha_host,
)

from z9_auth import AuthManager
from z9_baseline import alert_on_drift, report_diff
from z9_cables import keep_cable_ids
from z9_common import KeyedError, main_ip_follows, no_permission, node_macs as get_node_mac_list, on_damaged_file, one_caller, read_json, read_text_file, replace_file, sockets_apart
from z9_image_store import ImageStore
from z9_old_text_keys import new_keys_in as _new_text_keys_in
from z9_wan_latency import WanLatencyMonitor
import z9_register_rights
import z9_account_limits
import z9_mail_sender as _mail_sender
from z9_report_files import build_pdf_report, number_or
from z9_alerts import token_for
from z9_alerts import ALERT_PROVIDERS, AlertDispatcher, mask_webhook_url
from z9_backup import BackupManager
from z9_history import HistoryStore
from z9_mac_lookup import MacLookupClient
from z9_services import probe_topology_services, tell_changes as tell_service_changes
from z9_mac_lookup import enrich_saved_map
from z9_maintenance import is_in_maintenance
from z9_guest_links import is_valid_guest_token
from z9_vendor_clients import dispatch_vendor_probe
from z9_config_schedules import start_config_backup_scheduler
from z9_wake_schedules import evaluate_due_wol_schedules
from z9_cmdb_history import record_map_cables
from z9_itam_assets import note_removed
from z9_device_history import record_topology_changes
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
from z9_rmm_roles import role_with_limits
from business_mode import (
    delete_user as bm_delete_user,
    get_business_public_config,
    get_session_user as bm_get_session_user,
    get_user_prefs as bm_get_user_prefs,
    list_sessions_and_audit as bm_list_sessions_and_audit,
    list_users_and_groups as bm_list_users_and_groups,
    migrate_json_to_pg as bm_migrate_json_to_pg,
    MapConflict,
    pg_load_topology,
    pg_store_server_map,
    revoke_session_prefix as bm_revoke_session_prefix,
    save_business_config,
    save_user_prefs as bm_save_user_prefs,
    test_pg_connection as bm_test_pg,
    upsert_group as bm_upsert_group,
    upsert_user as bm_upsert_user,
)
from z9_git_backup import (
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
from router_fw_client import (
    fetch_fw_status,
    get_fw_public_config,
    save_fw_config,
)
from z9_ping_matrix import icmp_ms
from z9_status_page import get_status_page_config
from z9_asset_register import export_assets_csv
from z9_executive_report import render_executive_report_html
from z9_maintenance import delete_maintenance_window, list_maintenance_windows
from z9_alert_routing import configure_retry_queue, retry_routed_alerts_now
from z9_self_healing import due_self_heal_rules, execute_self_heal_rule
from z9_flow_engine import execute_flow
from z9_compliance_pack import build_compliance_audit_pack_zip
from z9_local_ai import ai_complete, get_ai_config
from z9_guest_wifi import start_guest_wifi_scheduler
from z9_guest_wifi_posters import build_guest_wifi_infoscreen_html, build_guest_wifi_qr_png, build_guest_wifi_qr_svg
from z9_guest_wifi_settings import get_guest_wifi_config
from z9_cloud_backup import start_cloud_backup_scheduler
from z9_rack_env_power import get_rack_env_sensors, poll_rack_env_sensors
from z9_tickets import create_ticket, list_tickets
from z9_presence import get_presence_dashboard
from z9_flow_scheduler import start_flow_scheduler
from z9_status_page import build_status_page_html
from z9_local_ai import set_v51_data_dir
from z9_scheduled_reports import generate_report
from z9_scheduled_reports import due_report_schedules, mark_report_schedule_run, report_period
from z9_status_pages import render_status_page_html
from z9_tickets import create_ticket, list_tickets
from checkmk_client import (
    acknowledge_checkmk_problem,
    fetch_checkmk_summary,
    schedule_checkmk_downtime,
    test_checkmk_connection,
)
from z9_http_server import OwnPortHTTPServer, listen_url
from z9_tls import TlsServerManager
import z9_session_log
import z9_static_files
import z9_status_history
import z9_live_session_sweep
from z9_rmm_agent import (
    authenticate_rmm_agent,
    set_agent_location,
    check_rmm_permission,
    rmm_role_may_act,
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
    rmm_permission_error,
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
            handler_cls=Z9Handler,
            bind_host=HOST,
            http_port=PORT,
            log_fn=log,
        )
    return _tls_manager

APP_DIR = Path(os.environ.get("APP_DIR", Path(__file__).resolve().parent))
import z9_rmm_agent as _rmm_agent_mod  # noqa: E402
import z9_rmm_installers as _rmm_installers_mod  # noqa: E402  (module handle for PY_AGENT_PATH)

_rmm_installers_mod.PY_AGENT_PATH = APP_DIR / "modules" / "rmm" / "z9-rmm-agent.py"
APP_VERSION = "6.2.1"


def _detect_build_meta() -> tuple[str, str]:
    branch = str(os.environ.get("Z9_BUILD_BRANCH") or "").strip()
    sha = str(os.environ.get("Z9_BUILD_SHA") or "").strip()[:7]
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
import z9_server_move as _server_move  # noqa: E402

DATA_DIR = Path(os.environ.get("DATA_DIR", APP_DIR))
TOPOLOGY_PATH = Path(os.environ.get("TOPOLOGY_PATH", DATA_DIR / "topology.json"))
SETTINGS_PATH = Path(os.environ.get("SETTINGS_PATH", DATA_DIR / "settings.json"))
_server_move.take_in(DATA_DIR, (TOPOLOGY_PATH, SETTINGS_PATH), APP_DIR)  # before anything reads them
SEED_TOPOLOGY_PATH = APP_DIR / "topology.seed.json"
# Synthetic demo data (the demo map now, interactive feature demos later). Never real networks.
DEMO_DIR = APP_DIR / "modules" / "demo"
DEMO_TOPOLOGY_PATH = DEMO_DIR / "demo-topology.json"

# Feature router (modules/core/z9_router.py). Features listed here declare their own routes in a
# ROUTES table; do_GET / _do_post_impl hand requests to it after the login and permission gates, and
# a route whose module switch is off answers 403 "moduleDisabled". See docs/MODULE-SPLIT-PLAN.md.
import z9_router as _router_mod  # noqa: E402
import z9_modules as _modules_cfg  # noqa: E402

import z9_dns_control as _dns_control  # noqa: E402
import z9_dns_certificates as _dns_certificates  # noqa: E402
import z9_guest_wifi as _guest_wifi  # noqa: E402
import ssh_host_keys as _ssh_host_keys  # noqa: E402

_ssh_host_keys.data_dir = lambda: DATA_DIR
import z9_config_backup as _config_backup  # noqa: E402
import z9_wan_speedtest as _wan_speedtest  # noqa: E402
import z9_saved_views as _saved_views  # noqa: E402
import z9_guest_links as _guest_links  # noqa: E402
import z9_port_scanner as _port_scanner  # noqa: E402
import z9_rogue_mac as _rogue_mac  # noqa: E402
import z9_latency as _latency_stats  # noqa: E402
import z9_snmp_bandwidth as _snmp_bw  # noqa: E402
import z9_device_uptime as _device_uptime  # noqa: E402
import scan_records  # noqa: E402
import z9_ups as _ups_mod  # noqa: E402
import z9_proxmox as _proxmox_mod  # noqa: E402
import z9_app_vulnerabilities as _app_vulnerabilities  # noqa: E402
import z9_laps as _laps  # noqa: E402
import z9_tls_radar as _tls_radar  # noqa: E402
import z9_maintenance as _maintenance  # noqa: E402
import z9_policies as _policies  # noqa: E402
import z9_policy_updates as _policy_updates  # noqa: E402
import z9_update_cache as _update_cache  # noqa: E402
import z9_psa_billing as _psa_billing  # noqa: E402
import z9_custom_fields as _custom_fields  # noqa: E402
import z9_alert_tickets as _alert_tickets  # noqa: E402
import z9_patch_rings as _patch_rings  # noqa: E402
import z9_fleet_scorecard as _fleet_scorecard  # noqa: E402
import z9_patch_approval as _patch_approval  # noqa: E402
import z9_config_rules as _config_rules  # noqa: E402
import z9_comstore as _comstore  # noqa: E402
import z9_endpoint_blocks as _endpoint_blocks  # noqa: E402
import z9_compliance_log as _compliance_log  # noqa: E402
import z9_firewall_matrix as _firewall_matrix_mod  # noqa: E402
import z9_canary_ports as _canary_ports_mod  # noqa: E402
import z9_cve_radar as _cve_radar_mod  # noqa: E402
import z9_linked_sites as _linked_sites_mod  # noqa: E402
import z9_cameras as _cameras_mod  # noqa: E402
import z9_disk_health as _disk_health_mod  # noqa: E402
import z9_blame_meter as _blame_meter_mod  # noqa: E402
import z9_ipv6_scan as _ipv6_scan  # noqa: E402
import z9_listen as _listen  # noqa: E402
import z9_ipv6_view as _ipv6_view_mod  # noqa: E402
import z9_change_log as _change_log_mod  # noqa: E402
import z9_poe_planner as _poe_planner_mod  # noqa: E402
import z9_proxy_routes as _proxy_routes_mod  # noqa: E402
import z9_watchdogs as _watchdogs_mod  # noqa: E402
import z9_cable_book as _cable_book_mod  # noqa: E402
import z9_local_ai as _local_ai_mod  # noqa: E402
import z9_ai_chat as _ai_chat_mod  # noqa: E402
import z9_postmortems as _postmortems_mod  # noqa: E402
import z9_wifi_radar as _wifi_radar_mod  # noqa: E402
import z9_presence as _presence_mod  # noqa: E402
import z9_spot_price as _spot_price_mod  # noqa: E402
import z9_crypto_audit as _crypto_audit_mod  # noqa: E402
import z9_cmdb as _cmdb_mod  # noqa: E402
import z9_audio_alerts as _audio_alerts_mod  # noqa: E402
import z9_arp_guard as _arp_guard_mod  # noqa: E402
import z9_discovery_inbox as _discovery_inbox_mod  # noqa: E402
import z9_failover_simulation as _failover_simulation_mod  # noqa: E402
import z9_compliance_pack as _compliance_pack_mod  # noqa: E402
import z9_net_intel as _net_intel_mod  # noqa: E402
import z9_shutdown_seq as _shutdown_seq  # noqa: E402
import z9_switch_port_notes as _switch_port_notes  # noqa: E402
import z9_netflow as _netflow_feature  # noqa: E402
import z9_racks as _racks_mod  # noqa: E402
import z9_wake_schedules as _wake_schedules_mod  # noqa: E402
import z9_path_trace as _path_trace_mod  # noqa: E402
import z9_dhcp_dns_check as _dhcp_dns_check_mod  # noqa: E402
import z9_firmware_age as _firmware_age_mod  # noqa: E402
import z9_iperf3 as _iperf3_mod  # noqa: E402
import z9_expiry_calendar as _expiry_calendar_mod  # noqa: E402
import z9_dns_blockers as _dns_blockers_mod  # noqa: E402
import z9_truenas_pools as _truenas_pools_mod  # noqa: E402
import z9_ha_power as _ha_power_mod  # noqa: E402
import z9_health_score as _health_score_mod  # noqa: E402
import z9_mobile_devices as _mobile_devices_mod  # noqa: E402
import z9_cis_benchmark as _cis_benchmark_mod  # noqa: E402
import z9_threat_radar as _threat_radar_mod  # noqa: E402
import z9_device_history as _device_history_mod  # noqa: E402
import z9_annotations as _annotations_mod  # noqa: E402
import z9_isp_uptime as _isp_uptime_mod  # noqa: E402
import z9_vlan_audit as _vlan_audit_mod  # noqa: E402
import z9_port_baseline as _port_baseline_mod  # noqa: E402
import z9_time_travel as _time_travel  # noqa: E402
import z9_rack_env_power as _rack_env_power  # noqa: E402
import z9_isp_evidence as _isp_evidence  # noqa: E402
import z9_multi_wan as _multi_wan  # noqa: E402
import z9_cloud_backup as _cloud_backup  # noqa: E402
import z9_plugins as _plugins  # noqa: E402
import z9_warroom as _warroom  # noqa: E402
import z9_remote_edge as _remote_edge  # noqa: E402
import z9_tickets as _tickets  # noqa: E402
import z9_status_pages as _status_pages  # noqa: E402
import z9_standby_servers as _standby_servers  # noqa: E402
import z9_ui_visibility as _ui_visibility  # noqa: E402
import z9_scheduled_reports as _scheduled_reports  # noqa: E402
import z9_branding as _branding  # noqa: E402
import z9_helpdesk as _helpdesk  # noqa: E402
import z9_itglue as _itglue  # noqa: E402
import z9_health_advisor as _health_advisor  # noqa: E402
import z9_executive_report as _executive_report  # noqa: E402
import z9_self_healing as _self_healing  # noqa: E402
import z9_power_outage as _power_outage  # noqa: E402
import z9_split_dns as _split_dns  # noqa: E402
import z9_asset_register as _asset_register  # noqa: E402
import z9_site_agents as _site_agents  # noqa: E402
import z9_alert_routing as _alert_routing  # noqa: E402
import z9_alert_followup as _alert_followup  # noqa: E402
import z9_ipam as _ipam  # noqa: E402
import z9_ping_matrix as _ping_matrix  # noqa: E402
import z9_change_feed as _change_feed  # noqa: E402
import z9_neighbour_links as _neighbour_links  # noqa: E402
import z9_routing_tunnels as _routing_tunnels  # noqa: E402
import z9_port_matrix as _port_matrix  # noqa: E402
import z9_cmdb_page as _cmdb_page  # noqa: E402
import z9_cmdb_edit as _cmdb_edit  # noqa: E402
import z9_itam_assets as _itam_assets  # noqa: E402
import z9_itam_stock as _itam_stock  # noqa: E402
import z9_itam_licenses as _itam_licenses  # noqa: E402
import z9_label_printer as _label_printer  # noqa: E402
import z9_guest_vouchers as _guest_vouchers  # noqa: E402
import router_fw_client as _router_fw  # noqa: E402
import z9_prusa as _prusa_mod  # noqa: E402
import z9_backup_audit as _backup_audit_mod  # noqa: E402
import z9_jsm_assets as _jsm_assets_mod  # noqa: E402
import z9_syslog_rules as _syslog_rules_mod  # noqa: E402
import z9_vpn_peers as _vpn_peers  # noqa: E402
import z9_probe_hub as _probe_hub  # noqa: E402
import z9_netbrain as _netbrain  # noqa: E402
import z9_containers as _containers_mod  # noqa: E402
import z9_docker as _z9_docker_mod  # noqa: E402
import z9_ansible as _ansible_mod  # noqa: E402
import z9_ansible_bridge as _ansible_bridge_mod  # noqa: E402
import rmm_client as _rmm_client_mod  # noqa: E402
import gcp_client as _gcp_client_mod  # noqa: E402
import z9_status_page as _status_page_mod  # noqa: E402
import z9_uptime_kuma as _uptime_kuma  # noqa: E402
import z9_vpn_mesh as _vpn_mesh  # noqa: E402
import z9_docker_actions as _docker_actions  # noqa: E402
import z9_digest_preview as _digest_preview  # noqa: E402
import z9_moved_device as _moved_device_mod  # noqa: E402
import z9_device_poll as _device_poll_mod  # noqa: E402
import z9_vendor_clients as _vendor_clients_mod  # noqa: E402
import z9_syslog_traps as _syslog_traps_mod  # noqa: E402
from z9_device_poll import poll_if_due as poll_vendors_if_due  # noqa: E402
import checkmk_client as _checkmk_client_routes_mod  # noqa: E402
import azure_client as _azure_client_routes_mod  # noqa: E402
import fiber_ont_client as _fiber_ont_client_routes_mod  # noqa: E402
import z9_cloud_accounts as _cloud_accounts  # noqa: E402
import z9_public_ip as _public_ip  # noqa: E402
import z9_git_backup as _z9_git_backup_routes_mod  # noqa: E402
import z9_incident_log as _z9_incident_log_routes_mod  # noqa: E402
import z9_incident_links as _z9_incident_links_mod  # noqa: E402
import z9_config_drift  # noqa: E402
import z9_endpoint_rules as _endpoint_rules  # noqa: E402
import z9_custom_probes as _custom_probes  # noqa: E402
import z9_quick_jobs as _quick_jobs  # noqa: E402
import z9_portal_access as _portal_access  # noqa: E402
import z9_m365_edr as _m365_edr  # noqa: E402
import z9_i18n_overrides as _z9_i18n_overrides_routes_mod  # noqa: E402
import z9_tls as _z9_tls_routes_mod  # noqa: E402
import z9_rmm_admin_routes as _z9_rmm_admin_routes_mod  # noqa: E402
import z9_rmm_ops_routes as _z9_rmm_ops_routes_mod  # noqa: E402
import z9_rmm_session_routes as _z9_rmm_session_routes_mod  # noqa: E402
import z9_rmm_enroll_routes as _z9_rmm_enroll_routes_mod  # noqa: E402
import z9_rmm_checkin_routes as _z9_rmm_checkin_routes_mod  # noqa: E402
import z9_rmm_step_up_routes as _z9_rmm_step_up_routes_mod  # noqa: E402
import z9_rmm_dispatch_routes as _z9_rmm_dispatch_routes_mod  # noqa: E402
import z9_smart_home_routes as _z9_smart_home_routes_mod  # noqa: E402
import z9_backup_routes as _z9_backup_routes_mod  # noqa: E402
import z9_offsite_restore as _z9_offsite_restore_mod  # noqa: E402
import z9_gdrive_backup as _z9_gdrive_backup_mod  # noqa: E402
import z9_backup_offsite as _z9_backup_offsite_mod  # noqa: E402
import z9_mail_account as _z9_mail_account_mod  # noqa: E402
import z9_report_mail_routes as _z9_report_mail_routes_mod  # noqa: E402
import z9_ticket_ai as _z9_ticket_ai_mod  # noqa: E402
import z9_ticket_ai_own as _z9_ticket_ai_own_mod  # noqa: E402
import z9_ticket_ai_wiki as _z9_ticket_ai_wiki_mod  # noqa: E402
import z9_ticket_checklist as _z9_ticket_checklist_mod  # noqa: E402
import z9_ticket_pending as _z9_ticket_pending_mod  # noqa: E402
import z9_ticket_people as _z9_ticket_people_mod  # noqa: E402
import z9_ticket_dashboard as _z9_ticket_dashboard_mod  # noqa: E402
import z9_ticket_tags as _z9_ticket_tags_mod  # noqa: E402
import z9_ticket_cmdb as _z9_ticket_cmdb_mod  # noqa: E402
import z9_passwords as _z9_passwords_mod  # noqa: E402
import z9_endpoint_knowledge as _z9_endpoint_knowledge_mod  # noqa: E402
import z9_ticket_links as _z9_ticket_links_mod  # noqa: E402
import z9_ticket_mail as _z9_ticket_mail_mod  # noqa: E402
import z9_ticket_mail_texts as _z9_ticket_mail_texts_mod  # noqa: E402
import z9_ticket_files as _z9_ticket_files_mod  # noqa: E402
import z9_ticket_pictures as _z9_ticket_pictures_mod  # noqa: E402
import z9_ticket_signature as _z9_ticket_signature_mod  # noqa: E402
import z9_alert_routes as _z9_alert_routes_mod  # noqa: E402
import z9_asus_sync as _z9_asus_sync_mod  # noqa: E402
import z9_network_devices as _z9_network_devices_mod  # noqa: E402
import nokia_client as _nokia_client_mod  # noqa: E402
import z9_mac_lookup as _z9_mac_lookup_mod  # noqa: E402
import z9_diagnostics as _z9_diagnostics_mod  # noqa: E402
import z9_services as _z9_services_mod  # noqa: E402
import z9_metrics_probes as _z9_metrics_probes_mod  # noqa: E402
import cert_domain_tracker as _cert_domain_tracker_mod  # noqa: E402
import z9_lldp as _z9_lldp_mod  # noqa: E402
import z9_power_actions as _z9_power_actions_mod  # noqa: E402
import z9_bundle_routes as _z9_bundle_routes_mod  # noqa: E402
import z9_onboarding_routes as _z9_onboarding_routes_mod  # noqa: E402
import z9_image_store as _z9_image_store_mod  # noqa: E402
import z9_baseline_routes as _z9_baseline_routes_mod  # noqa: E402
import z9_public_api as _z9_public_api_mod  # noqa: E402
import z9_history as _z9_history_mod  # noqa: E402
import z9_replay_clip as _replay_clip  # noqa: E402
import z9_demo_map as _demo_map  # noqa: E402
import z9_device_runbook as _z9_device_runbook_mod  # noqa: E402
import z9_sites as _z9_sites_mod  # noqa: E402
import z9_dashboard_profiles as _z9_dashboard_profiles_mod  # noqa: E402
import z9_ping as _z9_ping_mod  # noqa: E402
import z9_settings_routes as _z9_settings_routes_mod  # noqa: E402
import z9_self_update as _z9_self_update_mod  # noqa: E402
import z9_live_presence as _z9_live_presence_mod  # noqa: E402
import z9_map_routes as _z9_map_routes_mod  # noqa: E402
import z9_wan_latency as _z9_wan_latency_mod  # noqa: E402
import z9_integration_test as _z9_integration_test_mod  # noqa: E402
import z9_prometheus_metrics as _z9_prometheus_metrics_mod  # noqa: E402
import z9_ssdp_discovery as _z9_ssdp_discovery_mod  # noqa: E402
import z9_device_announcements as _z9_device_announcements_mod  # noqa: E402
import z9_digest as _z9_digest_mod  # noqa: E402
import z9_admin_pin_routes as _z9_admin_pin_routes_mod  # noqa: E402
import z9_pin_move  # noqa: E402
import z9_store_app  # noqa: E402
import z9_api_tokens as _z9_api_tokens_mod  # noqa: E402
import z9_truenas_rmm as _z9_truenas_rmm_mod  # noqa: E402
import z9_mcp_server as _z9_mcp_server_mod  # noqa: E402
import z9_proxmox_hosts as _z9_proxmox_hosts_mod  # noqa: E402
import z9_sso as _sso  # noqa: E402
import z9_external_lookups as _z9_external_lookups_mod  # noqa: E402
import z9_totp as _totp  # noqa: E402
import z9_my_account as _z9_my_account_mod  # noqa: E402
import z9_account_pin as _z9_account_pin_mod  # noqa: E402
import z9_rmm_probe_mode as _z9_rmm_probe_mode_mod  # noqa: E402
import z9_rmm_remote_files as _z9_rmm_remote_files_mod  # noqa: E402
import z9_rmm_config_editor as _z9_rmm_config_editor_mod  # noqa: E402
import z9_rmm_app_catalog as _z9_rmm_app_catalog_mod  # noqa: E402
import z9_rmm_usb_guard as _z9_rmm_usb_guard_mod  # noqa: E402
import z9_rmm_filevault as _z9_rmm_filevault_mod  # noqa: E402
import z9_dnsbl_audit as _z9_dnsbl_audit_mod  # noqa: E402
import z9_dhcp_arp_guard as _z9_dhcp_arp_guard_mod  # noqa: E402
import z9_snmp_trap_receiver as _z9_snmp_trap_receiver_mod  # noqa: E402
import z9_port_vlan_audit as _z9_port_vlan_audit_mod  # noqa: E402
import sagemcom_client as _sagemcom_client_mod  # noqa: E402
import z9_customer_portal as _z9_customer_portal_mod  # noqa: E402
import z9_stepup_policy as _z9_stepup_policy_mod  # noqa: E402
import z9_hardware_warranty as _z9_hardware_warranty_mod  # noqa: E402
import z9_runbook_wiki as _z9_runbook_wiki_mod  # noqa: E402
import z9_port_exposure as _z9_port_exposure_mod  # noqa: E402
import z9_cable_labels as _z9_cable_labels_mod  # noqa: E402
import z9_ask_network as _z9_ask_network_mod  # noqa: E402
import z9_ask_actions as _ask_actions  # noqa: E402
import z9_ask_summary as _ask_summary  # noqa: E402
import z9_mobile_push as _z9_mobile_push_mod  # noqa: E402
import z9_packet_storm as _z9_packet_storm_mod  # noqa: E402
import z9_storm_watch as _z9_storm_watch_mod  # noqa: E402
import z9_mdm_connectors as _z9_mdm_connectors_mod  # noqa: E402
import z9_omni_search as _z9_omni_search_mod  # noqa: E402
import z9_home_view as _z9_home_view_mod  # noqa: E402
import z9_msp_dashboard as _z9_msp_dashboard_mod  # noqa: E402
import z9_msp_billing as _z9_msp_billing_mod  # noqa: E402
import z9_flow_integrations as _z9_flow_integrations_mod  # noqa: E402
import z9_power_schedule as _z9_power_schedule_mod  # noqa: E402
import z9_airgap_bundle as _z9_airgap_bundle_mod  # noqa: E402
import z9_packet_capture as _z9_packet_capture_mod  # noqa: E402
import z9_private_ca as _z9_private_ca_mod  # noqa: E402
import z9_break_glass as _z9_break_glass_mod  # noqa: E402
import z9_app_patching as _z9_app_patching_mod  # noqa: E402
import z9_wan_trace as _z9_wan_trace_mod  # noqa: E402
import z9_subnet_planner as _subnet_planner  # noqa: E402
import z9_stale_addresses as _stale_addresses  # noqa: E402
import z9_dns_zone_export as _dns_zone_export  # noqa: E402
import z9_session_replays as _z9_session_replays_mod  # noqa: E402
import z9_rd_recording as _z9_rd_recording_mod  # noqa: E402
import z9_sos as _z9_sos_mod  # noqa: E402
import z9_golden_templates as _z9_golden_templates_mod  # noqa: E402
import z9_idle_resources as _z9_idle_resources_mod  # noqa: E402
import z9_rack_power as _z9_rack_power_mod  # noqa: E402
import z9_mesh_overlay as _z9_mesh_overlay_mod  # noqa: E402
import z9_custom_dashboards as _z9_custom_dashboards_mod  # noqa: E402
import z9_alert_correlation as _z9_alert_correlation_mod  # noqa: E402
import z9_endpoint_merge as _z9_endpoint_merge_mod  # noqa: E402
import z9_msp_contracts as _z9_msp_contracts_mod  # noqa: E402
import z9_ha_snapshot as _z9_ha_snapshot_mod  # noqa: E402
import z9_honeypot_sensors as _z9_honeypot_sensors_mod  # noqa: E402
import z9_warroom_report as _z9_warroom_report_mod  # noqa: E402
import z9_rmm_ai_script as _z9_rmm_ai_script_mod  # noqa: E402
import snmp_client as _snmp_client_mod  # noqa: E402
import ilo_client as _ilo_client_mod  # noqa: E402
import swos_client as _swos_client_mod  # noqa: E402
import routeros_client as _routeros_client_mod  # noqa: E402
import aruba_client as _aruba_client_mod  # noqa: E402
import nebula_client as _nebula_client_mod  # noqa: E402
import aruba_central_client as _aruba_central_client_mod  # noqa: E402
import z9_client_scan as _z9_client_scan_mod  # noqa: E402
import business_mode as _business_mode  # noqa: E402
_business_mode.local_dir = lambda: DATA_DIR
import z9_data_store as _data_store  # noqa: E402
_data_store.business_dsn = lambda: _business_mode._business_dsn(_read_settings_under_lock())

def _update_settings_and_apply(mutator: Any) -> Any:
    """Changes the saved settings and applies them to the running clients (as a Settings save does)."""
    with _settings_lock:
        saved = _read_settings_for_change()
        res = mutator(saved)
        _write_settings_file(saved)
        _apply_runtime_settings_locked(saved)
        return res


def _network_clients() -> dict[str, dict[str, Any]]:
    """The switch, router and server clients with their saved devices and last-known status, for z9_client_sync. They
    stay here because Settings (_apply_runtime_settings_locked) and the scan loop use them too."""
    return {
        "sagemcom": {"client": _sagemcom, "status": _last_sagemcom_status, "status_fields": _sagemcom_status_fields},
        "snmp": {"client": _snmp_cfg, "status": _last_snmp_status},
        "ilo": {"client": _ilo, "status": _last_ilo_status},
        "swos": {"client": _swos, "status": _last_swos_status, "devices": _swos_switches},
        "routeros": {"client": _routeros, "status": _last_routeros_status, "devices": _routeros_devices},
        "nebula": {"client": _nebula, "status": _last_nebula_status},
        "aruba": {"client": _aruba, "status": _last_aruba_status, "devices": _aruba_switches},
        "aruba_central": {"client": _aruba_central, "status": _last_aruba_central_status},
    }


def _smart_home_runtime() -> dict[str, Any]:
    """The smart-home hub clients and their last-known status, for z9_smart_home_routes. They stay here because
    Settings (_apply_runtime_settings_locked) and the scan loop's auto-sync use them too."""
    return {
        "dirigera": _dirigera, "dirigera_status": _last_dirigera_status, "record_dirigera": _record_dirigera_success,
        "hue": _hue, "hue_status": _last_hue_status, "record_hue": _record_hue_success,
        "homey": _homey, "homey_status": _last_homey_status,
        "ha": _ha, "ha_status": _last_ha_status, "ha_settings": lambda: _get_sanitized_settings()["homeAssistant"],
        "save_settings": _update_settings_and_apply,
        "history": _history,
        "alert_settings": _get_raw_alert_settings,
        "notify_alert": lambda *a: _alerts.notify(*a),
        "page_alert": _page_alert,
        "data_dir": DATA_DIR,
        "log": log,
    }


def _set_require_login(on: bool) -> None:
    with _settings_lock:
        _security_settings["requireLogin"] = on


def _sign_in_runtime() -> dict[str, Any]:
    """The sessions, the limit on tries and the first-run setup, for the sign-in routes. They stay here because the gates
    in front of the router use them too."""
    return {
        "auth": _auth, "throttle": _auth_throttle, "settings_lock": _settings_lock, "security": _get_raw_security_settings,
        "require_login": _is_require_login, "set_require_login": _set_require_login,
        "new_setup_token": _get_or_create_setup_token, "check_setup_token": _check_setup_token, "end_setup": _consume_setup_token,
        "setup_required": _setup_required, "reopen_setup": _reopen_setup,
        "pin_length": (ADMIN_PIN_MIN_LEN, ADMIN_PIN_MAX_LEN), "dev_build": _is_dev_build(),
    }


def _read_settings_under_lock() -> dict[str, Any]:
    with _settings_lock:
        return _read_settings_file()


def _update_settings_under_lock(mutator: Any) -> Any:
    with _settings_lock:
        cur = _read_settings_for_change()
        res = mutator(cur)
        _write_settings_file(cur)
        return res


# Secret references (${ENV:...}, ${VAULT:...}, ...) in integration settings are resolved by
# z9_secret_refs.resolve_secret(), which reads the settings through this. No lock: settings are
# written atomically, and some callers already hold _settings_lock.
import z9_secret_refs  # noqa: E402
import z9_client_networks  # noqa: E402
import z9_quick_actions  # noqa: E402
import z9_ssh_keys  # noqa: E402
import z9_remote_console  # noqa: E402
import z9_flows  # noqa: E402
import z9_git_library  # noqa: E402
import z9_webpush  # noqa: E402
import z9_android_companion  # noqa: E402
import z9_companion_device  # noqa: E402
import z9_companion_scan  # noqa: E402
import z9_companion_speedtest  # noqa: E402
import z9_smart_plug_meters  # noqa: E402
import z9_flow_engine  # noqa: E402
import z9_flow_webhooks  # noqa: E402
import z9_flow_scheduler  # noqa: E402
import z9_flow_approvals  # noqa: E402
import z9_ai_flow_builder  # noqa: E402
import z9_ai_reports  # noqa: E402
import z9_page_alerts  # noqa: E402
import z9_alert_choices  # noqa: E402
import z9_wake_on_lan  # noqa: E402
import z9_replacement_forecast  # noqa: E402
import z9_risers  # noqa: E402
import z9_power_cost  # noqa: E402
import z9_import_match  # noqa: E402
import z9_map_query  # noqa: E402
import z9_quarantine_list  # noqa: E402
z9_secret_refs.set_settings_reader(lambda: _read_settings_file())

ROUTED_FEATURES: tuple[Any, ...] = (
    _dns_control,
    _dns_certificates,
    _time_travel,
    _guest_wifi,
    _ssh_host_keys,
    _config_backup,
    _wan_speedtest,
    _saved_views,
    _guest_links,
    _port_scanner,
    _rogue_mac,
    _latency_stats,
    _snmp_bw,
    _device_uptime,
    z9_status_history,
    _ups_mod,
    _proxmox_mod,
    _app_vulnerabilities,
    _laps,
    _tls_radar,
    _maintenance,
    _policies,
    _update_cache,
    _psa_billing,
    _custom_fields,
    _alert_tickets,
    _modules_cfg,
    _patch_rings,
    _fleet_scorecard,
    _patch_approval,
    _config_rules,
    _comstore,
    _endpoint_blocks,
    _compliance_log,
    _firewall_matrix_mod,
    _canary_ports_mod,
    _cve_radar_mod,
    _linked_sites_mod,
    _cameras_mod,
    _disk_health_mod,
    _blame_meter_mod,
    _ipv6_view_mod,
    _change_log_mod,
    _poe_planner_mod,
    _proxy_routes_mod,
    _watchdogs_mod,
    _cable_book_mod,
    _shutdown_seq,
    _local_ai_mod,
    _ai_chat_mod,
    _postmortems_mod,
    _switch_port_notes,
    _netflow_feature,
    _rack_env_power,
    _isp_evidence,
    _multi_wan,
    _cloud_backup,
    _plugins,
    _warroom,
    _remote_edge,
    _tickets,
    _status_pages,
    _standby_servers,
    _ui_visibility,
    _scheduled_reports,
    _branding,
    _helpdesk,
    _itglue,
    _wifi_radar_mod,
    _presence_mod,
    _spot_price_mod,
    _crypto_audit_mod,
    _cmdb_mod,
    _audio_alerts_mod,
    _health_advisor,
    _executive_report,
    _self_healing,
    _power_outage,
    _split_dns,
    _asset_register,
    _site_agents,
    _alert_routing,
    _ipam,
    _ping_matrix,
    _change_feed,
    _neighbour_links,
    _routing_tunnels,
    _port_matrix, _label_printer, _guest_vouchers, _cmdb_page, _cmdb_edit, _itam_assets, _itam_stock, _itam_licenses, _z9_incident_links_mod,
    _router_fw,
    z9_secret_refs,
    z9_client_networks,
    z9_quick_actions,
    z9_ssh_keys,
    z9_remote_console,
    z9_flows,
    z9_git_library,
    z9_webpush,
    z9_android_companion,
    z9_companion_device,
    z9_companion_scan,
    z9_companion_speedtest,
    z9_smart_plug_meters,
    z9_flow_engine,
    z9_flow_webhooks,
    z9_flow_scheduler,
    z9_flow_approvals,
    z9_ai_flow_builder,
    z9_ai_reports,
    z9_page_alerts,
    z9_alert_choices,
    z9_wake_on_lan,
    z9_replacement_forecast,
    z9_risers,
    z9_power_cost,
    z9_import_match,
    z9_map_query,
    z9_quarantine_list,
    _prusa_mod,
    _backup_audit_mod,
    _jsm_assets_mod,
    _syslog_rules_mod,
    _vpn_peers,
    _business_mode,
    _arp_guard_mod,
    _discovery_inbox_mod,
    _racks_mod,
    _wake_schedules_mod,
    _probe_hub,
    _netbrain,
    _containers_mod,
    _z9_docker_mod,
    _path_trace_mod,
    _dhcp_dns_check_mod,
    _firmware_age_mod,
    _iperf3_mod,
    _expiry_calendar_mod,
    _ansible_mod,
    _ansible_bridge_mod,
    _rmm_client_mod,
    _gcp_client_mod,
    _status_page_mod,
    _uptime_kuma,
    _vpn_mesh,
    _docker_actions,
    _digest_preview,
    _dns_blockers_mod,
    _truenas_pools_mod,
    _ha_power_mod,
    _health_score_mod,
    _mobile_devices_mod,
    _cis_benchmark_mod,
    _threat_radar_mod,
    _device_history_mod,
    _annotations_mod,
    _moved_device_mod,
    _isp_uptime_mod,
    _vlan_audit_mod,
    _port_baseline_mod,
    _device_poll_mod,
    _vendor_clients_mod,
    _syslog_traps_mod,
    _checkmk_client_routes_mod,
    _azure_client_routes_mod,
    _fiber_ont_client_routes_mod,
    _cloud_accounts,
    _public_ip,
    _z9_git_backup_routes_mod,
    _z9_incident_log_routes_mod,
    _failover_simulation_mod,
    _compliance_pack_mod,
    _net_intel_mod,
    z9_config_drift,
    _endpoint_rules,
    _custom_probes,
    _quick_jobs,
    _portal_access,
    _m365_edr,
    _z9_i18n_overrides_routes_mod,
    _z9_tls_routes_mod,
    _z9_rmm_admin_routes_mod,
    _z9_rmm_ops_routes_mod,
    _z9_rmm_session_routes_mod,
    _z9_rmm_enroll_routes_mod,
    _z9_rmm_checkin_routes_mod,
    _z9_rmm_step_up_routes_mod,
    _z9_rmm_dispatch_routes_mod,
    _z9_smart_home_routes_mod,
    _z9_backup_routes_mod,
    _z9_offsite_restore_mod,
    _z9_gdrive_backup_mod,
    _z9_mail_account_mod,
    _z9_report_mail_routes_mod,
    _z9_ticket_checklist_mod,
    _z9_ticket_pending_mod,
    _z9_ticket_dashboard_mod,
    _z9_ticket_tags_mod,
    _z9_ticket_cmdb_mod,
    _z9_passwords_mod,
    _z9_endpoint_knowledge_mod,
    _z9_ticket_links_mod,
    _z9_ticket_mail_mod,
    _z9_ticket_mail_texts_mod,
    _z9_ticket_files_mod,
    _z9_ticket_pictures_mod,
    _z9_ticket_signature_mod,
    _z9_ticket_ai_mod,
    _z9_ticket_ai_own_mod,
    _z9_ticket_ai_wiki_mod,
    _z9_alert_routes_mod,
    _z9_asus_sync_mod,
    _z9_network_devices_mod,
    _nokia_client_mod,
    _z9_mac_lookup_mod,
    _z9_diagnostics_mod,
    _z9_services_mod,
    _z9_metrics_probes_mod,
    _cert_domain_tracker_mod,
    _z9_lldp_mod,
    _z9_power_actions_mod,
    _z9_bundle_routes_mod,
    _z9_onboarding_routes_mod,
    _z9_image_store_mod,
    _z9_baseline_routes_mod,
    _z9_public_api_mod,
    _z9_history_mod,
    _replay_clip,
    _demo_map,
    _z9_device_runbook_mod,
    _z9_sites_mod,
    _z9_dashboard_profiles_mod,
    _z9_ping_mod,
    _z9_settings_routes_mod,
    _z9_self_update_mod,
    _z9_live_presence_mod,
    _z9_map_routes_mod,
    _z9_wan_latency_mod,
    _z9_integration_test_mod,
    _z9_prometheus_metrics_mod,
    _z9_ssdp_discovery_mod,
    _z9_digest_mod,
    _z9_admin_pin_routes_mod,
    z9_store_app,
    _z9_api_tokens_mod,
    _z9_truenas_rmm_mod,
    _z9_mcp_server_mod,
    _z9_proxmox_hosts_mod,
    _sso,
    _z9_external_lookups_mod,
    _totp,
    _z9_my_account_mod,
    _z9_account_pin_mod,
    _z9_rmm_probe_mode_mod,
    _z9_rmm_remote_files_mod,
    _z9_rmm_config_editor_mod,
    _z9_rmm_app_catalog_mod,
    _z9_rmm_usb_guard_mod,
    _z9_rmm_filevault_mod,
    _z9_dnsbl_audit_mod,
    _z9_dhcp_arp_guard_mod,
    _z9_snmp_trap_receiver_mod,
    _z9_port_vlan_audit_mod,
    _sagemcom_client_mod,
    _z9_customer_portal_mod,
    _z9_stepup_policy_mod,
    _z9_hardware_warranty_mod,
    _z9_runbook_wiki_mod,
    _z9_port_exposure_mod,
    _z9_cable_labels_mod,
    _z9_ask_network_mod,
    _ask_actions,
    _ask_summary,
    _z9_mobile_push_mod,
    _z9_packet_storm_mod,
    _z9_storm_watch_mod,
    _z9_mdm_connectors_mod,
    _z9_omni_search_mod,
    _z9_home_view_mod,
    _z9_msp_dashboard_mod,
    _z9_msp_billing_mod,
    _z9_flow_integrations_mod,
    _z9_power_schedule_mod,
    _z9_airgap_bundle_mod,
    _z9_packet_capture_mod,
    _z9_private_ca_mod,
    _z9_break_glass_mod,
    _z9_app_patching_mod,
    _z9_wan_trace_mod,
    _subnet_planner,
    _stale_addresses,
    _dns_zone_export,
    _z9_session_replays_mod,
    _z9_rd_recording_mod,
    _z9_sos_mod,
    _z9_golden_templates_mod,
    _z9_idle_resources_mod,
    _z9_rack_power_mod,
    _z9_mesh_overlay_mod,
    _z9_custom_dashboards_mod,
    _z9_alert_correlation_mod,
    _z9_endpoint_merge_mod,
    _z9_msp_contracts_mod,
    _z9_ha_snapshot_mod,
    _z9_honeypot_sensors_mod,
    _z9_warroom_report_mod,
    _z9_rmm_ai_script_mod,
    _snmp_client_mod,
    _ilo_client_mod,
    _swos_client_mod,
    _routeros_client_mod,
    _aruba_client_mod,
    _nebula_client_mod,
    _aruba_central_client_mod,
)
# Every module switch is enforced: while it is off, its routes answer 403 "moduleDisabled". So a route only
# names a switch when everything on the page that calls it hides with that switch (the lists in
# z9-modules.js). What several parts of the page share, or a card outside the module, names none.
ENFORCED_MODULE_SWITCHES: frozenset[str] = frozenset(_modules_cfg.MODULE_KEYS)

ROUTER = _router_mod.add_all(_router_mod.Router(
    data_dir=lambda: DATA_DIR,
    enforced_modules=ENFORCED_MODULE_SWITCHES,
    module_enabled=lambda data_dir, key: _modules_cfg.is_module_enabled(data_dir, key),
    services={
        "step_up_available": lambda: _step_up_available(),
        "verify_step_up": lambda token, user: verify_step_up_token(token, user),
        "verify_admin_pin": lambda pin: _verify_admin_pin(pin),
        "read_settings": lambda: _read_settings_under_lock(),
        "update_settings": _update_settings_under_lock,
        "apply_settings": lambda: _update_settings_and_apply,
        "notify_alert": lambda *a: _alerts.notify(*a),
        "load_topology": lambda: load_topology(),
        "topology_path": lambda: TOPOLOGY_PATH,
        "save_topology": lambda: save_topology,
        "switch_workspace": lambda: _switch_workspace_runtime,
        "primary_paths": lambda: _primary_paths(),
        "local_ai": lambda: _local_ai_for_features(),
        "run_report_schedule": lambda: _run_report_schedule,
        "raw_integrations": lambda: _get_raw_integrations_settings(),
        "send_wol": lambda: send_wol,
        "wol_subnet_override": lambda: SUBNET_OVERRIDE,
        "is_wan_node": lambda: is_wan_node,
        "scan_lock": lambda: _scan_lock,
        "app_dir": lambda: APP_DIR,
        "topology_loader": lambda: load_topology,
        "history_payload": lambda: _history.get_payload(),
        "backups": lambda: _backups,
        "tls_manager": _get_tls_manager,
        "session_summary_ai": lambda: _session_summary_ai,
        "is_pin_enabled": lambda: _is_pin_enabled(),
        "oidc_enabled": lambda: _oidc_enabled(),
        "admin_token_valid": lambda: _auth.is_valid_token,
        "sign_in": lambda: _sign_in_runtime(),
        "port": lambda: PORT,
        "smart_home": lambda: _smart_home_runtime(),
        "log": lambda: log,
        "router": lambda: ROUTER,
        "caller": lambda: _caller,
        "app_version": lambda: APP_VERSION,
        "build": lambda: (APP_BUILD_BRANCH, APP_BUILD_SHA),
        "shown_settings": lambda: _get_sanitized_settings,
        "images": lambda: _images,
        "setup_tools": lambda: {
            "detect_networks": detect_local_networks, "blank_topology": _build_blank_topology, "infer_category": _infer_category_and_icon,
            "quick_scan": run_quick_scan, "enrich_later": _background_enrich_after_onboarding, "room_names": ONBOARDING_ROOM_NAMES, "demo_path": DEMO_TOPOLOGY_PATH,
        },
        "mac_lookup": lambda: _mac_lookup,
        "node_macs": lambda: get_node_mac_list,
        "network_clients": lambda: _network_clients(),
        "home_router": lambda: {"client": _asus, "status": _last_asus_status, "site": _z9_asus_sync_mod.home_site(_read_settings_file()), "apply": apply_asus_snapshot, "normalize_mac": normalize_mac},
        "new_macs": lambda: (lambda: _last_new_macs, _set_new_macs),
        "alert_settings": lambda: _get_raw_alert_settings(),
        "live_poll_seconds": lambda: _live_poll_seconds,
        "stop_event": lambda: _stop_event,
        "history": lambda: _history,
        "alerts": lambda: _alerts,
        "device_status_changed": lambda: _device_status_changed,
        "wan_latency": lambda: _wan_latency,
        "new_oauth_state": lambda: _new_oauth_state,
        "take_oauth_state": lambda: _take_oauth_state,
        "forget_new_macs_on_map": lambda: _forget_new_macs_on_map,
        "save_runtime_settings": lambda: update_runtime_settings,
        "update_and_apply_settings": lambda: _update_settings_and_apply,
    },
), ROUTED_FEATURES)
HOST = os.environ.get("HOST", "0.0.0.0")
PORT = int(os.environ.get("PORT", "8765"))
PING_TIMEOUT_SEC = int(os.environ.get("PING_TIMEOUT_SEC", "1"))
PING_WORKERS = int(os.environ.get("PING_WORKERS", "64"))
SCAN_INTERVAL_SECONDS = int(os.environ.get("SCAN_INTERVAL_SECONDS", "0"))
SUBNET_OVERRIDE = os.environ.get("SUBNET", "").strip()

MAC_RE = re.compile(r"^([0-9A-F]{2}:){5}[0-9A-F]{2}$")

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
# Re-entrant: load_topology() and other helpers take this lock themselves, and handlers call them while
# they hold it. A plain Lock hung the request and every later one that needed settings.
_settings_lock = threading.RLock()
_rack_env_last_poll: float = 0.0
_nokia_sros_last_poll: float = 0.0


_stop_event = threading.Event()
_scan_wake_event = threading.Event()
_ops_wake_event = threading.Event()
_scan_interval: int = max(0, SCAN_INTERVAL_SECONDS)
_live_poll_seconds: int = 3
_auto_backup_hours: int = 0
_wan_monitor_enabled: bool = True
_last_auto_backup_ts: float = 0.0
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
_aruba_central.save_tokens = _aruba_central_client_mod.token_saver(lambda change: _update_settings_and_apply(change))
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

# A Business Mode user needs "devices:power" for these, not "settings:write".
DEVICE_POWER_POST_PATHS = frozenset({"/api/wol", "/api/power-action", "/api/v33/power-cycle", "/api/v37/quick-action"})
# And "map:write" for these, as for saving the map: they change nothing else.
MAP_WRITE_POST_PATHS = frozenset({"/api/v38/ipam/import-csv", "/api/v39/lldp/apply", "/api/v29/annotations"})
# Tickets, labels and guest vouchers: for every account whose RMM role may do more than look. Deleting one needs "settings:write".
TICKET_POST_PATHS = frozenset({"/api/label-printers/print", "/api/guest-vouchers/make", "/api/guest-vouchers/delete", "/api/v57/tickets/create", "/api/v57/tickets/update", "/api/v57/tickets/bulk", "/api/v57/tickets/merge", "/api/v57/tickets/split", "/api/v57/tickets/link", "/api/v57/tickets/checklist", "/api/v57/tickets/pending", "/api/v57/tickets/tags", "/api/v57/tickets/items", "/api/v57/tickets/checklist-template", "/api/v57/tickets/reply", "/api/v57/tickets/ai-summary", "/api/v57/tickets/ai-wiki", "/api/v57/tickets/ai-draft", "/api/v57/tickets/ai-write", "/api/v57/tickets/ai-title"})
# RMM routes for whoever may change the settings of the server, whatever the RMM role says.
RMM_SETTINGS_POST_PATHS = frozenset({
    "/api/v56/rmm-agent/rd/webrtc-config", "/api/v56/rmm-agent/rd/recording-config", "/api/v56/rmm-agent/sos/config", "/api/v56/rmm-agent/user-groups/signin-map", "/api/v56/rmm-agent/update-check-github",
})
ADMIN_PROTECTED_POST_PATHS = frozenset({
    "/api/mcp/config",
    "/api/v56/rmm-agent/sos/config",
    "/api/v56/rmm-agent/sos/look",
    "/api/v56/rmm-agent/sos/start",
    "/api/v56/rmm-agent/rd/recording-config",
    "/api/save-topology",
    # Scans and probes that rewrite topology.json or reach any IP the caller names:
    "/api/quick-scan",
    "/api/service-check",
    "/api/node-metrics",
    "/api/discover-services",
    "/api/diagnostics",
    "/api/v45/ai/chat",
    "/api/ups-status",
    # Were reachable without a sign-in (guest tokens, onboarding reset, CA, pcap, app patching, ...):
    "/api/v59/usb/event",
    "/api/v59/usb/log",
    "/api/v61/home-view",
    "/api/v61/msp-billing/rates",
    "/api/v61/green-energy/save",
    "/api/v61/green-energy/delete",
    "/api/v61/green-energy/run",
    "/api/v61/airgap/import-audit",
    "/api/v61/airgap/delete",
    "/api/v62/pcap/start",
    "/api/v62/ca/init",
    "/api/v62/ca/issue",
    "/api/v62/ca/revoke",
    "/api/v62/ca/export-key",
    "/api/v62/ca/import-key",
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
    "/api/network-devices/save",
    "/api/network-devices/delete",
    "/api/network-devices/test",
    "/api/network-devices/sync",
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
    "/api/v63/dashboards/share",
    "/api/map/mobile-devices",
    "/api/v63/finops/rates",
    "/api/v63/dashboards/delete",
    "/api/v63/alert-correlation/config",
    "/api/v63/alert-correlation/evaluate",
    "/api/v63/alert-correlation/ack",
    "/api/security/cis-benchmark/scan",
    "/api/security/cis-benchmark/fix-safe",
    "/api/security/threat-radar/refresh",
    "/api/security/threat-radar/scan",
    "/api/v63/rmm/merge",
    "/api/v63/rmm/unmerge",
    "/api/v63/msp/contract",
    "/api/v63/ha/sync-snapshot",
    "/api/v63/ha/sync-config",
    "/api/v63/ha/push-now",
    "/api/v63/honeypot/config",
    "/api/v63/honeypot/alert",
    "/api/v63/rmm/ai-script",
    "/api/settings",
    "/api/wol",
    "/api/backups",
    "/api/backups/restore",
    "/api/backups/offsite-config",
    "/api/backups/offsite-sync",
    "/api/backups/offsite-restore",
    "/api/import-bundle",
    "/api/images",
    "/api/images/delete",
    "/api/alerts/test",
    "/api/alerts/ack",
    "/api/domains-certs",
    "/api/domains-certs/check",
    "/api/mail/settings",
    "/api/mail/test",
    "/api/mail/tickets",
    "/api/mail/tickets/check",
    "/api/mail/tickets/texts",
    "/api/mail/tickets/signature",
    "/api/mail/tickets/preview",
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
    "/api/v28/incidents/close-resolved",
    "/api/v28/incidents/link",
    "/api/v28/incidents/ticket",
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
    "/api/v34/business/groups/delete",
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
    "/api/v37/proxmox/config",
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
    "/api/v39/config-snapshot/delete",
    "/api/v39/config-retention",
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
    "/api/v45/fw-matrix/sync",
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
    "/api/v49/cmdb/push-preview",
    "/api/v49/cmdb/push-apply",
    "/api/v49/postmortem/generate",
    "/api/v49/postmortem/delete",
    "/api/v49/audio/config",
    "/api/v50/scheduler/config",
    "/api/v50/scheduler/evaluate",
    "/api/v50/approvals/decide",
    "/api/v50/jsm-assets/config",
    "/api/v50/jsm-assets/test",
    "/api/v50/jsm-assets/sync",
    "/api/v50/jsm-assets/push-preview",
    "/api/v50/jsm-assets/push-apply",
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
    "/api/v53/warroom/plug-links",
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
    "/api/ssh/known-devices/forget",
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
    "/api/v56/rmm-agent/update-cache",
    "/api/v56/rmm-agent/backup-state",
    "/api/v56/rmm-agent/notes",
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
    "/api/v56/rmm-agent/step-up/push-start",
    "/api/v56/rmm-agent/step-up/passkey-verify",
    "/api/v81/noc-pro/probes/poll-now",
    "/api/v82/patch-enterprise/evaluate-now",
    "/api/v82/patch-enterprise/auto-install",
    "/api/v82/patch-policies/reorder",
    "/api/v82/patch-policies/save",
    "/api/v82/patch-policies/delete",
    "/api/v82/config-compliance/run-scheduled",
    "/api/v82/config-compliance/save",
    "/api/v82/config-compliance/delete",
    "/api/v82/config-compliance/check",
    "/api/v82/compliance-audit/append",
    "/api/v82/comstore/policies/save",
    "/api/v82/comstore/policies/enforce",
    "/api/v82/comstore/policies/delete",
    "/api/v86/cve/scan",
    "/api/v86/cve/sync",
    "/api/v86/cve/feed-config",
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
    "/api/v56/psa/custom-fields/def/delete",
    "/api/v56/psa/custom-fields/set",
    "/api/v56/psa/alerts/dedup",
    "/api/v56/psa/alerts/autoclose",
    "/api/v56/portal/tokens/create",
    "/api/v56/portal/tokens/revoke",
    "/api/v56/rmm-agent/ops/registry",
    "/api/v56/integrations/m365/save",
    "/api/v56/integrations/edr/save",
    "/api/v56/integrations/read",
    "/api/v56/modules/save",
    "/api/v56/rmm-agent/ops/isolate",
    "/api/v56/rmm-agent/ask/act",
    "/api/v56/rmm-agent/ops/canary-deploy",
    "/api/v56/noc/rules/save",
    "/api/v56/noc/rules/delete",
    "/api/v56/noc/rules/evaluate",
    "/api/v56/noc/probes/save",
    "/api/v56/noc/probes/delete",
    "/api/v56/noc/quick-jobs/create",
    "/api/v56/noc/quick-jobs/cancel",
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
    "/api/v56/rmm-agent/rd/join",
    "/api/v56/rmm-agent/rd/guest",
    "/api/v56/rmm-agent/pty/start",
    "/api/v56/rmm-agent/pty/install-python",
    "/api/v56/rmm-agent/pty/input",
    "/api/v56/rmm-agent/pty/stop",
    "/api/v56/rmm-agent/pty/join",
    "/api/v56/rmm-agent/pty/guest",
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
    "/api/v57/tickets/bulk",
    "/api/v57/tickets/merge",
    "/api/v57/tickets/split",
    "/api/v57/tickets/link",
    "/api/v57/tickets/checklist", "/api/v57/tickets/pending", "/api/v57/tickets/tags", "/api/v57/tickets/items",
    "/api/v57/tickets/checklist-template",
    "/api/v57/tickets/reply",
    "/api/v57/tickets/ai-summary",
    "/api/v57/tickets/ai-write",
    "/api/v57/tickets/ai-title",
    "/api/v57/tickets/ai-wiki", "/api/v57/tickets/ai-draft", "/api/v51/ai/ticket-writing",
    "/api/v57/tickets/delete",
    "/api/v57/tickets/psa-config",
    "/api/v57/config-backup/save",
    "/api/v57/config-backup/accept-baseline",
    "/api/v57/status-pages/save",
    "/api/v57/status-pages/delete",
    "/api/v57/ha/config",
    "/api/v57/ha/probe",
    "/api/v57/ui-visibility",
    "/api/v57/reports/schedules/save",
    "/api/v57/reports/schedules/delete",
    "/api/v57/reports/schedules/run",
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
    "/api/v59/software/remove",
    "/api/v59/software/deploy",
    "/api/v59/agent/role",
    "/api/v59/usb/policy",
    "/api/v59/macos/filevault/enable",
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
    "/api/v60/portals/delete",
    "/api/v60/stepup/policy",
    "/api/v60/stepup/passkeys/register",
    "/api/v60/stepup/passkeys/delete",
    "/api/v60/warranties/config",
    "/api/v60/warranties/save",
    "/api/v60/warranties/delete",
    "/api/v60/warranties/lookup",
    "/api/v60/wiki/save",
    "/api/v60/wiki/reveal",
    "/api/v60/wiki/delete",
    "/api/v60/wiki/markdown",
    "/api/v60/wiki/image/upload",
    "/api/v60/wiki/image/delete",
    "/api/external-lookups",
    "/api/store-app",
    "/api/store-app/move-export",
    "/api/v60/port-exposure/config",
    "/api/v60/port-exposure/run",
    "/api/v60/timemachine/snapshot",
    "/api/v60/mobile-push/config",
    "/api/v60/mobile-push/test",
    "/api/v60/packet-storm/evaluate",
    "/api/v60/packet-storm/approve",
    "/api/v60/packet-storm/watch",
    "/api/v60/packet-storm/port",
    "/api/v60/mdm/config",
    "/api/v60/mdm/sync",
    "/api/v60/mdm/assign",
})

# RMM routes and the role permission each needs (RMM > User Groups). Checked centrally in the POST handler so
# a role cannot, for example, give itself more permissions through user-groups/save.
_RMM = "/api/v56/rmm-agent/"
RMM_PERMISSION_POST_PATHS: dict[str, str] = {
    _RMM + "alerts/clear": "rmm_agent_admin",
    _RMM + "rd/consent": "rmm_agent_admin",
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
    _RMM + "update-cache": "rmm_agent_admin",
    _RMM + "backup-state": "rmm_agent_admin",
    _RMM + "notes": "rmm_agent_admin",
    _RMM + "location": "rmm_agent_admin",
    _RMM + "ops/escrow-key": "rmm_agent_admin",
    _RMM + "ops/inventory": "rmm_scripting",
    _RMM + "ops/report-now": "rmm_updates",
    "/api/v62/app-patching/run": "rmm_updates",
    "/api/v62/app-patching/policy": "rmm_update_scheduler",
    _RMM + "rd/webrtc-config": "rmm_agent_admin",
    _RMM + "rd/recording-config": "rmm_agent_admin",
    _RMM + "sos/config": "rmm_agent_admin",
    _RMM + "sos/look": "rmm_remote_desktop",
    _RMM + "sos/start": "rmm_remote_desktop",
    _RMM + "apps/uninstall": "rmm_scripting",
    _RMM + "apps/auto-update": "rmm_update_scheduler",
    _RMM + "ops/wol": "rmm_scripting",
    # These send a signed script to the endpoint (or change its accounts) and had no role check, so a view-only role
    # could run them on the endpoints in its scope.
    _RMM + "ops/logs": "rmm_scripting",
    _RMM + "ops/registry": "rmm_scripting",
    _RMM + "ops/isolate": "rmm_scripting",
    _RMM + "ask/act": "rmm_view",  # each action checks its own permission too
    _RMM + "ops/canary-deploy": "rmm_scripting",
    _RMM + "ops/containers": "rmm_scripting",
    _RMM + "ops/account-action": "rmm_agent_admin",
    _RMM + "ops/logs/explain": "rmm_view",
    # Scripts, rules and rollouts that later run on endpoints: a view-only role could change them.
    _RMM + "scripts/save": "rmm_scripting",
    _RMM + "scripts/delete": "rmm_scripting",
    _RMM + "onboarding/save": "rmm_agent_admin",
    _RMM + "onboarding/delete": "rmm_agent_admin",
    _RMM + "log-alerts/save": "rmm_scripting",
    _RMM + "log-alerts/delete": "rmm_scripting",
    _RMM + "topology-links/confirm": "rmm_agent_admin",
    _RMM + "patch-rings/save": "rmm_update_scheduler",
    _RMM + "patch-rings/delete": "rmm_update_scheduler",
    _RMM + "patch-rings/evaluate": "rmm_update_scheduler",
    _RMM + "patch-rings/promote": "rmm_update_scheduler",
    _RMM + "patch-rings/halt": "rmm_update_scheduler",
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
    "/api/mcp/config",
    "/api/store-app",
    "/api/store-app/move-export",
    "/api/ssh/known-devices/forget",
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
    "secret-share.html",
    "sw.js",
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
    for p in (APP_DIR / _d).glob("z9-*.*")
    if p.suffix in (".js", ".css")
} | {p.name for p in APP_DIR.glob("z9-*.js")})


def _page_alert(kind: str, label: str, **params: Any) -> None:
    """An alert for the mobile page and the browser alerts. Everybody sees the kinds they chose."""
    try:
        _update_settings_under_lock(lambda cur: z9_page_alerts.add_page_alert(cur, kind, label, params))
    except Exception as exc:
        log(f"Page alert not saved: {exc}")


def _device_status_changed(node: dict[str, Any], now_iso: str) -> None:
    """History and alert for a device that another site reported online or offline; a scan of this network does its own."""
    nid, label, up = str(node.get("id") or ""), str(node.get("label") or node.get("id") or ""), node.get("online") is True
    if not up and node.get("mobileDevice"):
        return  # mobile device left premises -> away, not a fault or incident
    _history.add_event("online" if up else "offline", nid, label, "Online" if up else "Device went offline", now_iso)
    if not up and node.get("critical") is True:
        _alerts.notify("critical_offline", nid, label, f"Critical device {label} went offline", now_iso)
        _page_alert("critical_offline", label)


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
        "certWarnDays": 14,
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


def _verify_admin_pin(pin: str) -> bool:
    """True when pin is the Admin PIN of a server from before accounts."""
    pin_hash = str(_get_raw_security_settings().get("pinHash") or "")
    return bool(pin) and bool(pin_hash) and _auth.verify_pin(str(pin), pin_hash)


def _is_pin_enabled() -> bool:
    with _settings_lock:
        return bool(_security_settings.get("pinHash"))


def _oidc_enabled() -> bool:
    with _settings_lock:
        o = (_read_settings_file().get("oidc") or {})
    return bool(o.get("enabled") and o.get("issuerUrl") and o.get("clientId"))


def _step_up_available() -> bool:
    """Sensitive RMM actions (remote desktop, terminal, scripts, restart) need a fresh PIN, password, SSO sign-in or
    passkey / YubiKey touch on every server that has been set up."""
    return not _setup_required()


def _is_require_login() -> bool:
    with _settings_lock:
        return bool(_security_settings.get("requireLogin", True))


SESSION_COOKIE_NAME = "z9_session"
OLD_SESSION_COOKIE_NAME = "lanmap_session"  # before 5.41: still read, and cleared with the next sign-in or sign-out
# The sign-in headers people's own scripts and open pages send may keep their first names without an end.
OLD_HEADERS = {f"X-Z9-{n}": f"X-LanMap-{n}" for n in ("Token", "Pin", "StepUp-Token", "Rmm-Group")}

# Exact origins (scheme://host[:port]) allowed to call the API cross-origin, comma-separated.
CORS_ALLOWED_ORIGINS = frozenset(
    o.strip().rstrip("/") for o in os.environ.get("Z9_CORS_ORIGINS", "").split(",") if o.strip()
)

# GET routes that stay reachable without a login session because they carry their own credential
# (enrollment token, guest token, status-page password, OAuth state) or must answer health checks.
LOGIN_GATE_EXEMPT_GET_PATHS = frozenset({
    "/api/ping",
    "/api/auth/status",
    "/api/onboarding/status",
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
    "/api/v56/rmm-agent/rd/agent-ui",
    "/api/v56/rmm-agent/rd/rtc/agent-signal",
    "/api/v56/portal/view",
    "/api/v62/ca/crl.pem", "/api/v62/ca/crl.der",  # the signed list of revoked certificates: programs read it, and it holds only serial numbers and dates
    "/sos", "/api/sos/program",  # support with a PIN, when it is turned on: the page, and the program for the key of a request
    "/api/v64/android-companion/stream",  # paired Android app: checks its own Bearer token
    "/api/passwords/share/meta",  # one-time encrypted share link metadata (ciphertext stays encrypted; key only in URL fragment)
    "/api/passwords/script/items",  # scoped vault script token read (checks its own Bearer z9p_... token)
})
LOGIN_GATE_EXEMPT_GET_PREFIXES = ("/api/v57/status-pages/", "/api/v60/portal/", "/portal/", "/board/share/", "/federation/sso-accept")
# Non-/api paths that expose topology or metrics and therefore need the same login.
LOGIN_GATE_DATA_PATHS = frozenset({"/topology-data.js", "/topology.json", "/metrics"})
LOGIN_GATE_PAGES = ("/board/", "/federation/")

# POSTs that must work without a signed-in session under require-login. Each one checks its own
# credential: PIN / setup flow, Business Mode login, agent or probe token, webhook secret, API key.
LOGIN_GATE_EXEMPT_POST_PATHS = frozenset({
    "/api/auth/unlock", "/api/auth/setup", "/api/auth/setup-restore", "/api/auth/lock", "/api/auth/api-key", "/api/auth/break-glass", "/api/v63/ha/push-receive",
    "/api/v34/business/login", "/api/v34/business/login/approval-status", "/api/v34/business/login/pin", "/api/v34/business/login/phone", "/api/v34/business/logout",
    "/api/v38/agent/report", "/api/v52/probe/register", "/api/v52/probe/report",
    "/api/v56/rmm-agent/register", "/api/v56/rmm-agent/telemetry", "/api/v56/rmm-agent/command-result", "/api/v56/rmm-agent/command-chunk",
    "/api/v56/rmm-agent/script-callback", "/api/v56/rmm-agent/services/callback", "/api/v56/rmm-agent/logs/callback", "/api/v56/rmm-agent/containers/callback", "/api/v56/rmm-agent/support-request", "/api/v56/rmm-agent/wake", "/api/v56/rmm-agent/fs/agent-sync",
    "/api/v56/rmm-agent/pty/agent-sync", "/api/v56/rmm-agent/rd/agent-sync", "/api/v56/rmm-agent/rd/agent-chat", "/api/v56/rmm-agent/rd/rtc/agent-signal", "/api/v56/rmm-agent/registry/callback", "/api/v56/rmm-agent/usb-devices", "/api/v56/portal/tickets/create", "/api/v56/portal/tickets/reply",
    "/api/v57/tickets/webhook-inbound",
    "/api/v62/webpush/action",  # a phone notification: checks its own token
    "/api/v64/android-companion/pair",    # Android app pairing: checks its one-time code
    "/api/v64/android-companion/action",  # paired Android app: checks its own Bearer token
    "/api/v64/android-companion/device",  # the same
    "/api/v64/android-companion/scan",  # the same
    "/api/v64/android-companion/scan/add",  # the same
    "/api/v64/android-companion/speedtest",  # the same
    "/api/v64/android-companion/page",  # the same
    "/api/sos/start",  # support with a PIN, when it is turned on; the others check the key of the request
    "/api/sos/status", "/api/sos/wait", "/api/sos/stop",
    "/api/v59/agent-probe/ingest",  # server agent that scans its network: checks its own token
    "/api/v63/honeypot/sensor-report",  # enrolled server agent or probe: checks its own token
    "/api/passwords/share/claim",  # one-time encrypted share link claim (key is only in the URL fragment, never sent to server)
})
# The same for paths that end in an id: a flow webhook checks the secret of its flow, a customer portal its password.
LOGIN_GATE_EXEMPT_POST_PREFIXES = ("/api/v41/flows/webhook/", "/api/v60/portal/", "/portal/")


# ---------------------------------------------------------------------------
# The first setup
#
# Until somebody can sign in (a fresh install, or after the factory reset), the server is in "setup required" mode: every
# API and data route is refused and the only thing that works is POST /api/auth/setup, which makes the account of the first
# administrator. It needs the one-time setup token that is printed to the server log and written to DATA_DIR/setup-token.txt.
# A server from before accounts has an Admin PIN and counts as set up (z9_pin_move.py).
# There is intentionally no switch to disable this.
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


_accounts_ready = ""  # the data folder whose accounts have an administrator: asked for every request, read once


def _setup_required() -> bool:
    global _accounts_ready
    if _is_pin_enabled() or _accounts_ready == str(DATA_DIR):
        return False
    if not _business_mode.has_administrator(_read_settings_under_lock()):
        return True
    _accounts_ready = str(DATA_DIR)
    return False


def _reopen_setup() -> None:
    """After the factory reset."""
    global _accounts_ready
    _accounts_ready = ""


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
        log("SETUP REQUIRED - Z9 Control Center is locked until the first account is made.")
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

    def begin(self, key: str) -> int:
        """Counts a try before it is checked, so many at the same moment cannot all slip through. Gives the seconds to
        wait, or 0 to go on; success() forgets the count."""
        with self._lock:
            now = time.monotonic()
            fails, until = self._state.get(key, (0, 0.0))
            if until > now:
                return int(until - now) + 1
            if len(self._state) > 5000:  # names are typed by anyone
                self._state = {k: v for k, v in self._state.items() if now - v[1] < 3600}
            fails += 1
            self._state[key] = (fails, now + (float(min(self.MAX_DELAY_SEC, 2 ** (fails - self.FREE_ATTEMPTS))) if fails > self.FREE_ATTEMPTS else 0.0))
        return 0

    def success(self, key: str) -> None:
        with self._lock:
            self._state.pop(key, None)


_auth_throttle = _AuthThrottle()

# Routes that stay reachable while the first setup is pending.
SETUP_OPEN_GET_PATHS = frozenset({"/api/auth/status", "/api/ping"})
SETUP_OPEN_POST_PATHS = frozenset({"/api/auth/setup", "/api/auth/setup-restore"})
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
        return gw
    except Exception:
        return ""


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


_name_pool = concurrent.futures.ThreadPoolExecutor(max_workers=64, thread_name_prefix="names")
_name_answers: dict[str, tuple[float, concurrent.futures.Future]] = {}  # address -> when asked, and the answer


def name_new_devices(items: list[dict[str, Any]], wait_sec: float = 5.0) -> None:
    """Fills in "hostname" where it is empty, asking for all of them at once. An address without a name can take 5-10 s to
    say so: what is not there in time comes with a later scan, and nobody is asked again within 10 minutes."""
    asked = []
    for item in items:
        ip = str([*(item.get("ips") or []), *(item.get("ipv6") or []), ""][0])
        if item.get("hostname") or not ip:
            continue
        if time.monotonic() - _name_answers.get(ip, (-600.0, None))[0] >= 600:
            _name_answers[ip] = (time.monotonic(), _name_pool.submit(lambda ip=ip: "" if _stop_event.is_set() else resolve_hostname(ip)))
        asked.append((item, _name_answers[ip][1]))
    concurrent.futures.wait([f for _, f in asked], timeout=wait_sec)
    for item, f in asked:
        if f.done() and not f.cancelled() and not f.exception():
            item["hostname"] = f.result()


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
def _alert_settings_with_language() -> dict[str, Any]:
    from z9_page_text import resolve_report_lang
    return {**_get_raw_alert_settings(), "lang": resolve_report_lang(_saved_settings())}


_alerts = AlertDispatcher(_alert_settings_with_language, _history, logger=log, queue_path=DATA_DIR / "alerts_retry_queue.json")


def _tell_damaged_file(path: Path, kept: Path) -> None:
    text = f"{path.name} is damaged. It is kept as {kept.name}, and Z9 goes on without its data. Restore it from a backup."
    log(f"Warning: {text}")
    _alerts.notify("data_file_damaged", path.name, path.name, text)


on_damaged_file(_tell_damaged_file)
_orig_alerts_notify = _alerts.notify


def _maintenance_aware_notify(kind: str, node_id: str, label: str, message: str = "", ts: str | None = None) -> bool:
    """Whether the alert is on its way: False when alerts are off, in the pause after the last one, or in a maintenance window."""
    node: dict[str, Any] = {}
    if kind != "test":
        try:  # a window can name the device's address, network or room
            node = next((n for n in (load_topology().get("nodes") or []) if isinstance(n, dict) and n.get("id") == node_id), {})
        except Exception as exc:
            log(f"Maintenance windows: the map could not be read, only the name of {label} is compared: {exc}")
    if kind != "test" and is_in_maintenance(DATA_DIR, ip=str(node.get("ip") or ""), node_id=str(node_id or ""), label=str(label or ""), room=str(node.get("room") or "")):
        return False
    sent = _orig_alerts_notify(kind, node_id, label, message, ts)
    _alert_followup.start(DATA_DIR, _saved_settings, kind, str(node_id or ""), str(label or ""), str(message or ""), log,
                          lambda: _modules_cfg.is_module_enabled(DATA_DIR, "psa_billing"))
    return sent


_wan_alert_up: bool | None = None
_wan_down_since = ""


def _wan_changed(up: bool, detail: str, now_iso: str) -> None:
    """The alert for an internet connection that went down or came back. A scan, the latency check and the router sync
    can all notice it; the first one tells."""
    global _wan_alert_up, _wan_down_since
    if up == _wan_alert_up:
        return
    _wan_alert_up = up
    if not up:
        _wan_down_since = now_iso
    elif _wan_down_since:
        detail += f" (down since {_wan_down_since})"
    _alerts.notify("wan_restored" if up else "wan_down", "wan", "WAN Uplink", detail, now_iso)
    if up:
        _alerts.retry_now()
        retry_routed_alerts_now()


def _saved_settings() -> dict[str, Any]:
    with _settings_lock:
        return _read_settings_file()


_mail_sender.on_new_refresh_token = lambda old, new: _z9_mail_account_mod.keep_new_refresh_token(_update_settings_under_lock, old, new)


def _ticket_changed(event: str, ticket: dict[str, Any]) -> None:
    _z9_ticket_mail_mod.tell(DATA_DIR, _read_settings_under_lock, event, ticket, log)
    if event == "created":
        _z9_ticket_people_mod.tell_new(DATA_DIR, _read_settings_under_lock, _update_settings_under_lock, ticket, log)


_tickets.on_change = _ticket_changed


def _baseline_drift_wanted() -> bool:
    """The comparison costs time, so it runs only when the main alerts, the Alert Routing channel or Mobile Push ask for it."""
    return bool(_get_raw_alert_settings().get("onBaselineDrift")) or _alert_followup.anyone_wants(DATA_DIR, _saved_settings(), "drift")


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
            sockets_apart(pg_res[0])
            return pg_res[0]
    except Exception:
        pass
    ensure_topology_file()
    try:
        topo = json.loads(read_text_file(TOPOLOGY_PATH, "utf-8-sig"))
    except FileNotFoundError:  # a new installation: nothing was saved yet
        return {"meta": {}, "nodes": [], "links": [], "zones": []}
    sockets_apart(topo)
    return topo


def save_topology(topo: dict[str, Any], in_database: bool = False) -> None:
    """Saves the map. In Business Mode the database holds it, so it goes there first (unless in_database: it did already);
    that raises MapConflict when someone saved a newer one."""
    main_ip_follows(topo)
    sockets_apart(topo)
    try:
        prev_topo = read_json(TOPOLOGY_PATH, None, dict)  # a damaged map is kept before this one replaces it
    except Exception:
        prev_topo = None
    keep_cable_ids(prev_topo, topo)
    meta = topo.setdefault("meta", {})
    if _main_network:  # which client network this map belongs to: a page that still shows another one can't save over it
        meta["workspaceId"] = TOPOLOGY_PATH.parent.name
    else:
        meta.pop("workspaceId", None)
    if not in_database:
        kept = pg_store_server_map(_read_settings_under_lock(), topo)
        if kept:
            topo.setdefault("meta", {})["pgVersion"] = kept[0]
            if kept[1]:
                _z9_live_presence_mod.map_saved(kept[0], "Z9")
    TOPOLOGY_PATH.parent.mkdir(parents=True, exist_ok=True)
    try:
        if prev_topo is not None:
            sockets_apart(prev_topo)
            record_topology_changes(DATA_DIR, prev_topo, topo)
            record_map_cables(DATA_DIR, prev_topo, topo)
    except Exception:
        pass
    try:
        if prev_topo is not None and not _main_network:
            note_removed(DATA_DIR, prev_topo, topo)
    except Exception as exc:  # the map is saved all the same
        log(f"Assets of removed devices: {exc}")
    fd, tmp_name = tempfile.mkstemp(prefix=".topology.", suffix=".tmp", dir=str(TOPOLOGY_PATH.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(topo, f, indent=2, ensure_ascii=False)
            f.write("\n")
        replace_file(tmp_name, TOPOLOGY_PATH)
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
        maybe_schedule_auto_push(_load_st, _save_st, topo, DATA_DIR, settings_updater=_update_settings_under_lock)
    except Exception:
        pass


def _save_scanned_map(topo: dict[str, Any]) -> None:
    """save_topology() for background work, which goes on when the database does not take the map."""
    try:
        save_topology(topo)
    except MapConflict as exc:
        log(f"The map was edited during the scan, so the scan's changes to it are dropped: {exc}")
    except Exception as exc:
        log(f"The database did not take the map, saving it to the file only: {exc}")
        save_topology(topo, in_database=True)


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
    ms = icmp_ms(ip, max(1, PING_TIMEOUT_SEC))
    if ms is not None:
        return ip, int(round(ms))

    # Fallback: fast TCP connect probe (works in unprivileged containers without CAP_NET_RAW or when ICMP is blocked)
    for port in (80, 443, 22, 445, 8080, 8443, 53):
        t_start = time.monotonic()
        try:
            with socket.socket(socket.AF_INET6 if ":" in ip else socket.AF_INET, socket.SOCK_STREAM) as s:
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
    """A device behind a smart-home hub: the hub knows its state, a ping does not. One with an address of its own is pinged."""
    if not isinstance(node, dict):
        return False
    if node.get("dirigeraId") or node.get("hueId") or ((node.get("homeyId") or node.get("haEntityId")) and not node.get("ips")):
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
        raw = json.loads(read_text_file(SETTINGS_PATH, "utf-8-sig"))
        return raw if isinstance(raw, dict) else {}
    except Exception as exc:
        log(f"Warning: could not read settings file {SETTINGS_PATH}: {exc}")
        return {}


def _read_settings_for_change() -> dict[str, Any]:
    """The settings, to change and save them. A file that cannot be read stops the change, and a damaged one is kept under
    another name first: an empty set of settings would be saved over it."""
    if not SETTINGS_PATH.exists():
        return {}
    try:
        text = read_text_file(SETTINGS_PATH, "utf-8-sig")
        raw = json.loads(text)
        if isinstance(raw, dict):
            return raw
    except OSError as exc:
        raise KeyedError("setErrUnreadable", f"The settings file could not be read, so nothing was saved: {exc}", {"reason": str(exc)}) from exc
    except ValueError:
        pass
    kept = SETTINGS_PATH.with_name(f"settings.damaged-{time.strftime('%Y%m%d-%H%M%S')}.json")
    shutil.copy2(SETTINGS_PATH, kept)
    log(f"Warning: {SETTINGS_PATH} is damaged. It is kept as {kept.name}, and the settings start empty.")
    return {}


def _write_settings_file(obj: dict[str, Any]) -> None:
    SETTINGS_PATH.parent.mkdir(parents=True, exist_ok=True)
    tmp_name = ""
    with tempfile.NamedTemporaryFile(
        mode="w", encoding="utf-8", dir=str(SETTINGS_PATH.parent), delete=False, suffix=".tmp"
    ) as tmp:
        tmp_name = tmp.name
        json.dump(obj, tmp, indent=2, ensure_ascii=False)
        tmp.flush()
        os.fsync(tmp.fileno())  # a power cut right after the rename would leave an empty file
    try:
        if os.name == "posix":
            os.chmod(tmp_name, 0o600)
        replace_file(tmp_name, SETTINGS_PATH)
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
    _listen.follow(_ipv6_scan.is_on(saved))
    global _asus, _scan_interval, _live_poll_seconds, _auto_backup_hours, _wan_monitor_enabled
    global _alert_settings, _maclookup_settings, _integrations_settings, _security_settings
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
    try:
        cert_warn_days = max(1, min(180, int(raw_alerts.get("certWarnDays", defaults["certWarnDays"]))))
    except (TypeError, ValueError):
        cert_warn_days = defaults["certWarnDays"]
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
        "certWarnDays": cert_warn_days,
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
        "windowsServers": [w for w in raw_int.get("windowsServers") or [] if isinstance(w, dict)],
        # Before "switchesShown" the page showed every one as on, whatever was saved, and nothing looked at them.
        **{k: bool(raw_int[k]) for k in ("prusaEnabled", "truenasEnabled", "windowsEnabled") if k in raw_int and raw_int.get("switchesShown")},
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

    _z9_asus_sync_mod.forget_live()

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
        verify_ssl=bool(ssag.get("verifySsl", False)),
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
    _last_swos_status["configured"] = bool(_swos.cfg.enabled and any(s.get("host") for s in _swos_switches))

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
    _last_routeros_status["configured"] = bool(_routeros.cfg.enabled and any(d.get("host") for d in _routeros_devices))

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


_main_network: tuple[Path, Path] | None = None  # its map and settings files, while the server shows another client network


def _primary_paths() -> tuple[Path, Path]:
    return _main_network or (TOPOLOGY_PATH, SETTINGS_PATH)


def _switch_workspace_runtime(topo_path: Path, settings_path: Path) -> dict[str, Any]:
    """The server now works with the map and settings of another client network."""
    global TOPOLOGY_PATH, SETTINGS_PATH, _main_network
    with _scan_lock:
        with _settings_lock:
            main, new = _primary_paths(), (Path(topo_path), Path(settings_path))
            _main_network = None if new == main else main
            TOPOLOGY_PATH, SETTINGS_PATH = new
        load_runtime_settings()
        return load_topology()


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
            "routerType": _z9_asus_sync_mod.router_type(_read_settings_file()),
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
            "lastProblems": _last_asus_status.get("lastProblems") or [],
        },
        "scanIntervalSeconds": interval,
        "livePollSeconds": live_poll,
        "autoBackupHours": auto_backup_hours,
        "maxBackups": int(getattr(_backups, "max_keep", 10)),
        "cloudAutoBackupHours": int(_read_settings_file().get("cloudAutoBackupHours") or 0),
        "cloudAutoBackupLast": _z9_gdrive_backup_mod.auto_backup_status(DATA_DIR),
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
            "certWarnDays": int(alerts_cfg.get("certWarnDays", 14)),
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
            "lastProblems": _last_sagemcom_status.get("lastProblems") or [],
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
            "lastProblems": _last_snmp_status.get("lastProblems") or [],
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
            "lastProblems": _last_ilo_status.get("lastProblems") or [],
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
            "lastProblems": _last_swos_status.get("lastProblems") or [],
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
            "lastProblems": _last_routeros_status.get("lastProblems") or [],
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
            "lastProblems": _last_nebula_status.get("lastProblems") or [],
            "deviceCount": int(_last_nebula_status.get("deviceCount") or 0),
        },
        "aruba": {
            "enabled": bool(_aruba.cfg.enabled),
            "autoSyncOnScan": bool(_aruba.cfg.auto_sync_on_scan),
            "configured": bool(_last_aruba_status.get("configured")),
            "connected": bool(_last_aruba_status.get("connected")),
            "lastSyncAt": _last_aruba_status.get("lastSyncAt"),
            "lastError": _last_aruba_status.get("lastError"),
            "lastProblems": _last_aruba_status.get("lastProblems") or [],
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
            "lastProblems": _last_aruba_central_status.get("lastProblems") or [],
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
        **(lambda ci: ci)(__import__("z9_currency").get_server_currency_info(saved=_read_settings_file())),
        "dnsGuard": (lambda dg: {
            "enabled": bool(dg.get("enabled", bool(dg.get("url")))),
            "type": str(dg.get("type") or "pihole"),
            "url": str(dg.get("url") or ""),
            "hasToken": bool(dg.get("token")),
        })(_read_settings_file().get("dnsGuard") if isinstance(_read_settings_file().get("dnsGuard"), dict) else {}),
        "speedtestTracker": (lambda st_cfg: {
            "enabled": bool(st_cfg.get("enabled", False)),
            "host": str(st_cfg.get("host") or ""),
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
        saved = _read_settings_for_change()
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

            if "routerType" in inc:
                sa["routerType"] = _z9_asus_sync_mod.clean_router_type(inc["routerType"])
            if (sa.get("host"), _z9_asus_sync_mod.router_type({"asus": sa})) != (cur_cfg.host if cur_cfg else "", _z9_asus_sync_mod.router_type(saved)):
                _last_asus_status.update({"connected": False, "lastSyncAt": None, "router": None})  # another router: nothing known yet
            saved["asus"] = sa
            _last_asus_status.update({"lastError": None, "lastProblems": []})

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
                "url": str((dg if "url" in dg else cur_dg).get("url") or "").strip(),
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

            if "certWarnDays" in inc_a:
                try:
                    sa_a["certWarnDays"] = max(1, min(180, int(inc_a["certWarnDays"])))
                except (TypeError, ValueError):
                    raise ValueError("Invalid certWarnDays value")
            elif "certWarnDays" not in sa_a:
                sa_a["certWarnDays"] = cur_a.get("certWarnDays", 14)

            if inc_a.get("clearWebhookUrl") is True:
                sa_a["webhookUrl"] = ""
            elif "webhookUrl" in inc_a and inc_a["webhookUrl"] is not None and str(inc_a["webhookUrl"]).strip() != "":
                sa_a["webhookUrl"] = str(inc_a["webhookUrl"]).strip()

            sa_a["authToken"] = "" if inc_a.get("clearAuthToken") is True else token_for(sa_a, inc_a.get("authToken"), cur_a)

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
                    sa_i["switchesShown"] = True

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
            # The Admin PIN of a server from before accounts goes only with z9_pin_move.py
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
                    for s in _swos_switches  # also the one switch of an older version, which has no list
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

        if "currency" in payload and payload.get("currency") is not None:
            from z9_currency import normalize_currency
            saved["currency"] = normalize_currency(payload.get("currency"))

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


def _sagemcom_status_fields(snap: dict[str, Any]) -> dict[str, Any]:
    return {
        "model": snap.get("model") or "Sagemcom F-3896",
        "firmwareVersion": snap.get("firmwareVersion") or "",
        "dsCount": int(snap.get("dsCount") or 0),
        "usCount": int(snap.get("usCount") or 0),
    }


def apply_asus_snapshot(
    topo: dict[str, Any],
    snap: dict[str, Any],
    now_iso: str,
    seen_ids: set[str] | None = None,
    main: bool = True,
) -> dict[str, Any]:
    """Merges a router's clients, access points and figures into the map: the answer of AsusClient.fetch_snapshot(), or of
    another brand through as_snapshot(). main=False is a further router: it adds its clients, but does not speak for the
    internet line, the DHCP list and the port forwards."""
    brand = str(snap.get("brand") or "asus")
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

    for key, cl in (snap.get("clients") or {}).items():
        mac = normalize_mac(key) or ""  # a VPN client has only an address
        cl_ip = str(cl.get("ip") or "").strip()
        matched = mac_to_node.get(mac) if mac else ip_any_to_node.get(cl_ip)
        if not matched and mac and cl_ip and cl_ip in ip_only_to_node:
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

                if mac and cl_ip and re.match(r"^\d+\.\d+\.\d+\.\d+$", cl_ip):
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
            elif is_online and cl.get("isWireless") is not None:  # None: the router does not tell
                wired_online_ids.add(matched["id"])
        elif is_online and mac:
            ips = [cl_ip] if cl_ip else []
            vendor, mac_info = _lookup_new_mac_info(mac, str(cl.get("vendor") or "").strip())
            item: dict[str, Any] = {
                "mac": mac,
                "ips": ips,
                "vendor": vendor,
                "randomized": len(mac) >= 2 and mac[1].upper() in ("2", "6", "A", "E"),
                "hostname": cl.get("nickName") or cl.get("name") or "",
                "pingMs": None,
                "seenAt": now_iso,
                "source": f"{brand}-router",
            }
            if mac_info is not None:
                item["macInfo"] = mac_info
            asus_new_macs.append(item)
    name_new_devices(asus_new_macs)

    for nid in wired_online_ids - wireless_matched_ids:
        node_by_id[nid].pop("wifi", None)

    # Attach live firmware & client count onto ASUS router / AiMesh AP nodes
    for am in snap.get("aimeshNodes") or []:
        tnid = ap_mac_to_node_id.get(am.get("mac") or "")
        if tnid and tnid in node_by_id:
            if am.get("online") is True:  # its controller or main router says so, also when it does not answer a ping
                node_by_id[tnid]["online"] = True
                node_by_id[tnid]["lastSeen"] = now_iso
                if seen_ids is not None:
                    seen_ids.add(tnid)
            node_by_id[tnid]["aimesh"] = {
                "model": am.get("model") or "",
                "fwver": am.get("fwver") or "",
                "online": bool(am.get("online")),
                "clientCount": ap_client_counts.get(tnid, 0),
            }

    result = {
        "matchedClients": matched_clients,
        "roamed": roamed,
        "ipChanges": ip_changes,
        "newMacs": asus_new_macs,
        "router": snap.get("router"),
    }
    if not main:
        return result

    meta = topo.setdefault("meta", {})
    meta["router"] = snap.get("router")
    new_router = snap.get("router") or {}
    if isinstance(prev_router, dict) and str(prev_router.get("brand") or "asus") != brand:  # another router: the old one's figures say nothing any more
        for node in nodes:
            node.pop("dhcpStatic", None)
            node.pop("portForwards", None)
            if node.get("id") not in ap_client_counts:
                node.pop("aimesh", None)
            if prev_wan is False and is_wan_node(node):
                node.pop("online", None)
        prev_wan = None
    elif isinstance(prev_router, dict) and isinstance(new_router, dict) and not new_router.get("apMode"):  # not told this time: the last known stays
        for key in ("wanConnected", "staticMacs", "portForwards"):
            if new_router.get(key) is None and prev_router.get(key) is not None:
                new_router[key] = prev_router[key]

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
            _history.add_event("wan_down", "wan", "WAN Uplink", "Router WAN disconnected", now_iso, persist=False)
            _wan_changed(False, "The router's WAN link went down", now_iso)
    elif prev_wan is False and new_wan is True:
        _history.add_event("wan_up", "wan", "WAN Uplink", "Router WAN reconnected", now_iso, persist=False)
        _wan_changed(True, "The router's WAN link is up again", now_iso)

    _last_asus_status.update({
        "connected": True,
        "lastSyncAt": now_iso,
        "lastError": None,
        "lastProblems": [],
        "router": snap.get("router"),
    })
    return result


def _network_to_scan(*candidates: Any) -> ipaddress.IPv4Network:
    """The first of these that is a network, else the one this server is in."""
    for text in (*candidates, *(net for net, _ in detect_local_networks())):
        try:
            return ipaddress.IPv4Network(str(text or "").strip(), strict=False)
        except ValueError:
            continue
    raise KeyedError("scanErrNoNet", "Z9 Control Center does not know which network to scan. Run the setup wizard again, or start the server with SUBNET.")


_SCAN_CHUNK_SIZE = 254
_SCAN_MAX_HOSTS = 4094  # up to /20 in /24-sized chunks; never list(network.hosts()) on a /8


def _iter_scan_chunks(
    network: ipaddress.IPv4Network,
    chunk_size: int = _SCAN_CHUNK_SIZE,
    max_hosts: int = _SCAN_MAX_HOSTS,
) -> list[list[str]]:
    """Split a subnet into bounded /24-sized host chunks so /23../20 scans don't overflow ARP or block."""
    it = itertools.islice(network.hosts(), max(1, int(max_hosts)))
    chunks: list[list[str]] = []
    size = max(1, int(chunk_size))
    while True:
        batch = [str(h) for h in itertools.islice(it, size)]
        if not batch:
            break
        chunks.append(batch)
    return chunks


def run_quick_scan(skip_mac_lookup: bool = False, subnet_override: str | None = None) -> dict[str, Any]:
    global _last_new_macs
    with _scan_lock:
        t0 = time.monotonic()
        topo = load_topology()

        network = _network_to_scan(subnet_override, (topo.get("meta") or {}).get("subnet"), SUBNET_OVERRIDE)
        chunks = _iter_scan_chunks(network)

        live_by_ip = get_local_host_entries(network)

        # 1. Chunked parallel ICMP ping sweep + per-chunk ARP capture (prevents neighbor-table eviction on /23../20)
        ping_responders: dict[str, int] = {}
        arp_by_ip: dict[str, str] = {}
        internet_online, wan_rtt = False, None
        with concurrent.futures.ThreadPoolExecutor(max_workers=PING_WORKERS) as pool:
            inet_future = pool.submit(check_internet_connectivity)
            heard_future = pool.submit(_z9_device_announcements_mod.hear, network)
            for idx, chunk in enumerate(chunks):
                targets = [ip for ip in chunk if ip not in live_by_ip]
                for ip, rtt in pool.map(ping_one, targets):
                    if rtt is not None:
                        ping_responders[ip] = rtt
                if len(chunks) > 1:
                    time.sleep(0.05)
                    arp_by_ip.update(read_linux_arp(network))
            try:
                internet_online, wan_rtt = inet_future.result(timeout=3.0)
            except Exception:
                internet_online, wan_rtt = False, None
            try:
                heard = heard_future.result(timeout=10.0)
            except Exception as exc:
                heard = {}
                log(f"The scan could not listen to what devices say about themselves: {exc}")

        # Brief settle pause for kernel DELAY/PROBE ARP entries
        time.sleep(0.3)

        # 2. Read kernel neighbor/ARP table + OS discovery tools (nmap) when router API is not connected
        arp_by_ip.update(read_linux_arp(network))
        os_tools_by_ip: dict[str, dict[str, Any]] = {}
        if not (_asus and _asus.is_configured) or _z9_asus_sync_mod.router_type(_read_settings_file()) != "asus":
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
                pings = [e["pingMs"] for e in entries if e.get("pingMs") is not None]
                hint_vendor = next((str(e.get("vendor") or "").strip() for e in entries if e.get("vendor")), "")
                hint_host = next((str(e.get("hostname") or "").strip() for e in entries if e.get("hostname")), "")
                if skip_mac_lookup:
                    vendor = hint_vendor or lookup_vendor(mac)
                    mac_info = None
                    host_name = hint_host
                else:
                    vendor, mac_info = _lookup_new_mac_info(mac, hint_vendor)
                    host_name = hint_host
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
                new_macs.append({
                    "mac": "",
                    "ips": [ip],
                    "vendor": str(entry.get("vendor") or "").strip(),
                    "randomized": False,
                    "hostname": hint_host,
                    "pingMs": entry.get("pingMs"),
                    "seenAt": now_iso,
                })

        ipv6_on = _ipv6_scan.is_on(_read_settings_file())
        if ipv6_on:
            seen_ids |= _ipv6_scan.sync_on_scan(topo, now_iso, new_macs, (lambda m: (lookup_vendor(m), None)) if skip_mac_lookup else _lookup_new_mac_info)
        else:
            _ipv6_scan.forget(topo)

        _z9_device_announcements_mod.fill_in(heard, topo.get("nodes", []), new_macs)
        if not skip_mac_lookup:
            name_new_devices(new_macs)

        came_online: list[str] = []
        went_offline: list[str] = []
        online_count = 0
        offline_count = 0
        asus_info: dict[str, Any] = {"configured": bool(_asus and _asus.is_configured), "synced": False, "roamed": [], "error": None}

        router_settings = _read_settings_file()
        router_brand = _z9_asus_sync_mod.router_type(router_settings)
        home_router = {"client": _asus, "status": _last_asus_status, "site": _z9_asus_sync_mod.home_site(router_settings), "apply": apply_asus_snapshot, "normalize_mac": normalize_mac}
        device_told = _z9_network_devices_mod.scan_told(topo, now_iso, home_router, new_macs, seen_ids)
        if _z9_asus_sync_mod.is_ready(_asus):
            try:
                snap = _z9_asus_sync_mod.read_router(home_router, router_brand, now_iso)
                device_told("asus", None, snap, None)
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
                device_told("asus", None, None, exc)
                log(f"Router skipped in the scan ({_z9_asus_sync_mod.BRANDS[router_brand]}): {exc}")

        seen_ids |= _z9_network_devices_mod.sync_extras(
            _read_settings_file(), topo, now_iso, home_router, log, new_macs)

        hubs = _z9_smart_home_routes_mod.sync_on_scan(_smart_home_runtime(), topo, now_iso)

        seen_ids |= _z9_client_scan_mod.sync_on_scan(_network_clients(), topo, now_iso, log, device_told)
        # The iLO or iDRAC of a server that is switched off still answers: what it said just now counts, not that its address was found.
        seen_ids -= {n["id"] for n in topo.get("nodes", []) if isinstance(n.get("ilo"), dict) and n["ilo"].get("syncedAt") == now_iso and n["ilo"].get("powerState") == "Off"}
        _wan_speedtest.sync_on_scan(DATA_DIR, _read_settings_file(), log)

        prev_new_macs_set = {d["mac"] for d in _last_new_macs if d.get("mac")}
        for node in topo.get("nodes", []):
            has_ip = bool(node.get("ips") or node.get("ipv6SeenAt"))  # an IPv6 address that never answered says nothing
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
                        _wan_changed(True, "Internet connection restored", now_iso)
                else:
                    node["online"] = False
                    offline_count += 1
                    if prev_status.get(nid) is True:
                        went_offline.append(label)
                        _history.add_event("offline", nid, label, "Internet disconnected", now_iso, persist=False)
                        _wan_changed(False, "Internet connection lost", now_iso)
                        if node.get("critical") is True:
                            _alerts.notify("critical_offline", nid, label, f"Critical device {label} went offline (Internet disconnected)", now_iso)
                            _page_alert("critical_offline", label)
            elif is_mesh_child_node(node):
                cur_on = node.get("online")
                if cur_on is True:
                    online_count += 1
                    if prev_status.get(nid) is False:
                        came_online.append(label)
                        _history.add_event("online", nid, label, "Reachable (smart-home hub)", now_iso, persist=False)
                elif cur_on is False:
                    if node.get("mobileDevice"):
                        continue
                    offline_count += 1
                    if prev_status.get(nid) is True:
                        went_offline.append(label)
                        _history.add_event("offline", nid, label, "Unreachable (smart-home hub)", now_iso, persist=False)
                        if node.get("critical") is True:
                            _alerts.notify("critical_offline", nid, label, f"Critical device {label} went offline", now_iso)
                            _page_alert("critical_offline", label)
            elif nid in seen_ids:
                node["online"] = True
                online_count += 1
                if prev_status.get(nid) is False:
                    came_online.append(label)
                    ping_val = node.get("pingMs")
                    detail = f"Online ({ping_val}ms)" if ping_val is not None else "Online"
                    _history.add_event("online", nid, label, detail, now_iso, persist=False)
            elif _site_agents.seen_by_agent(node):  # behind another site's NAT: its agent knows, this scan does not
                online_count += 1 if node.get("online") else 0
            elif node.get("discovered") or has_ip or nid.startswith("rprobe-"):  # rprobe-: a network probe that stopped reporting
                node["online"] = False
                node["pingMs"] = None  # the last one says nothing about now
                if node.get("mobileDevice"):
                    continue  # mobile device away from premises: no offline incident or alarm
                offline_count += 1
                if prev_status.get(nid) is True:
                    went_offline.append(label)
                    _history.add_event("offline", nid, label, "Device went offline", now_iso, persist=False)
                    if node.get("critical") is True:
                        corr = _z9_alert_correlation_mod.correlate_offline_alert(DATA_DIR, topo, nid, label, f"Critical device {label} went offline")
                        if corr.get("send", True):
                            _alerts.notify("critical_offline", nid, label, str(corr.get("detail") or f"Critical device {label} went offline"), now_iso)
                            _page_alert("critical_offline", label)

        for item in new_macs:
            mac = item.get("mac") or ""
            if not mac:
                continue
            item_label = item.get("hostname") or mac
            vendor = item.get("vendor") or "Unknown"
            ip_text = ", ".join([*(item.get("ips") or []), *(item.get("ipv6") or [])])
            if mac not in prev_new_macs_set:
                taken = z9_page_alerts.important_device_at(topo, item.get("ips") or [])
                if taken:
                    _page_alert("rogue_arp", taken["label"], ip=taken["ip"], mac=mac)
                _history.add_event("new_mac", mac, item_label, f"{mac} · {vendor}", now_iso, persist=False)
            _alerts.notify("new_mac", mac, item_label, f"Unknown MAC {mac} ({vendor}, IP {ip_text or 'n/a'})", now_iso)

        cert_warn = int(_get_raw_alert_settings().get("certWarnDays", 14))
        svc_res = probe_topology_services(topo) if cert_warn == 14 else probe_topology_services(topo, cert_warn_days=cert_warn)
        _history.record_service_latency(topo, now_iso)
        tell_service_changes(svc_res, _history, _alerts.notify, now_iso)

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
        _save_scanned_map(topo)
        moves = _moved_device_mod.moved_devices(_read_settings_file(), topo.get("nodes"), _moved_device_mod.address_changes(DATA_DIR))
        if moves:  # on its own: a device that does not answer must not hold up the scan
            threading.Thread(target=_z9_network_devices_mod.follow_moves, args=(_read_settings_file(), moves, _update_settings_and_apply, log), daemon=True).start()

        if _baseline_drift_wanted():
            alert_on_drift(TOPOLOGY_PATH, topo, _alerts.notify, now_iso)

        scan_records.save(DATA_DIR, [n for n in (topo.get("nodes") or []) if isinstance(n, dict)], log)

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
            **hubs,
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



from business_mode import USER_PREF_LANGS, clean_user_prefs  # noqa: E402,F401  (moved; tests import it from here)


class Z9Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    disable_nagle_algorithm = True

    def parse_request(self) -> bool:
        # One handler serves every request of a connection, and a reverse proxy sends those of many people over one:
        # who asked before says nothing about this request.
        self._api_tok_state = self._api_token = self._rmm_group_cache = self._account_cache = None
        ok = super().parse_request()
        for new, old in OLD_HEADERS.items() if ok else ():
            if self.headers.get(new) is None and self.headers.get(old) is not None:
                self.headers[new] = self.headers[old]
        return ok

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
        # Cross-origin access is now opt-in per origin via Z9_CORS_ORIGINS; PNA is never granted.
        origin = str(self.headers.get("Origin") or "").strip()
        if origin and origin in CORS_ALLOWED_ORIGINS:
            self.send_header("Access-Control-Allow-Origin", origin)
            self.send_header("Vary", "Origin")
            self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
            self.send_header("Access-Control-Allow-Headers", "Content-Type, X-Z9-Token, X-LanMap-Token, X-Api-Key, Authorization")

    def _cookie_token(self, name: str = SESSION_COOKIE_NAME) -> str:
        raw = self.headers.get("Cookie") or ""
        for part in raw.split(";"):
            k, _, v = part.strip().partition("=")
            if k == name:
                return v.strip()
        return self._cookie_token(OLD_SESSION_COOKIE_NAME) if name == SESSION_COOKIE_NAME else ""

    def _set_session_cookie(self, token: str) -> None:
        """Queue a Set-Cookie for the read-only login session (sent by end_headers)."""
        secure = "; Secure" if isinstance(self.connection, ssl.SSLSocket) or \
            str(self.headers.get("X-Forwarded-Proto") or "").lower() == "https" else ""
        if token:
            self._pending_cookie = f"{SESSION_COOKIE_NAME}={token}; Path=/; HttpOnly; SameSite=Strict{secure}"
        else:
            self._pending_cookie = f"{SESSION_COOKIE_NAME}=; Path=/; Max-Age=0; HttpOnly; SameSite=Strict{secure}"

    def _browser_cookie(self, name: str, value: str, max_age: int) -> str:
        """A cookie that outlives the browser window and that no script can read."""
        secure = "; Secure" if isinstance(self.connection, ssl.SSLSocket) or \
            str(self.headers.get("X-Forwarded-Proto") or "").lower() == "https" else ""
        return f"{name}={value}; Path=/; Max-Age={int(max_age)}; HttpOnly; SameSite=Strict{secure}"

    def _set_browser_cookie(self, name: str, value: str, max_age: int) -> None:
        self._pending_browser_cookie = self._browser_cookie(name, value, max_age)

    def send_header(self, keyword: str, value: Any) -> None:
        """A line break in a value (a file name, an address) would start another header."""
        super().send_header(keyword, str(value).replace("\r", " ").replace("\n", " "))

    def end_headers(self) -> None:
        browser = getattr(self, "_pending_browser_cookie", None)
        if browser:
            self._pending_browser_cookie = None
            self.send_header("Set-Cookie", browser)
        pending = getattr(self, "_pending_cookie", None)
        if pending:
            self._pending_cookie = None
            self.send_header("Set-Cookie", pending)
            if OLD_SESSION_COOKIE_NAME in (self.headers.get("Cookie") or ""):
                self.send_header("Set-Cookie", f"{OLD_SESSION_COOKIE_NAME}=; Path=/; Max-Age=0; HttpOnly; SameSite=Strict")
        # Baseline browser hardening headers on every response.
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "SAMEORIGIN")
        # With "no-referrer" a browser sends the form of a page with "Origin: null", and _request_origin_allowed refuses it.
        has_form = str(getattr(self, "path", "")).startswith(("/portal/", "/status/"))
        self.send_header("Referrer-Policy", "same-origin" if has_form else "no-referrer")
        # No includeSubDomains: served on a parent domain it would force HTTPS on every sibling host for a year.
        if isinstance(self.connection, ssl.SSLSocket) or str(self.headers.get("X-Forwarded-Proto") or "").lower() == "https":
            self.send_header("Strict-Transport-Security", "max-age=31536000")
        super().end_headers()

    def _check_api_token(self, method: str = "", path: str = "", record_usage: bool = True) -> tuple[dict[str, Any] | None, int, dict[str, Any] | None]:
        """Resolve X-Api-Key / Bearer token once per request via z9_api_tokens (with legacy key migration)."""
        cached = getattr(self, "_api_tok_state", None)
        if cached is not None:
            return cached
        auth_hdr = str(self.headers.get("Authorization") or "")
        api_key = str(self.headers.get("X-Api-Key") or (auth_hdr[7:].strip() if auth_hdr.lower().startswith("bearer ") else "")).strip()
        if not api_key:
            res = (None, 0, None)
            self._api_tok_state = res
            return res
        # Skip agent/rd/portal bearer tokens so they are handled by their own routes without overhead
        if not self.headers.get("X-Api-Key") and api_key.startswith(("rdtok_", "z9p_")):
            res = (None, 0, None)
            self._api_tok_state = res
            return res
        saved = _read_settings_under_lock()
        sec = saved.get("security") if isinstance(saved.get("security"), dict) else {}
        m = method or getattr(self, "command", "GET")
        p = path or urlparse(self.path).path
        res = _z9_api_tokens_mod.verify_api_token(
            DATA_DIR, api_key, method=m, path=p, client_ip=str((self.client_address or ("", 0))[0]),
            legacy_hash=str(sec.get("apiKeyHash") or ""),
            legacy_prefix=str(sec.get("apiKeyPrefix") or ""),
            record_usage=record_usage,
        )
        self._api_tok_state = res
        if res[0] is not None:
            self._api_token = res[0]
        return res

    def _post_session_ok(self) -> bool:
        """True when this POST carries a valid session or API token.

        Header only: the session cookie is deliberately not accepted for POSTs (CSRF).
        """
        tok = str(self.headers.get("X-Z9-Token") or "").strip()
        if tok and _auth.is_valid_token(tok):
            return True
        api_tok, _, _ = self._check_api_token("POST", urlparse(self.path).path)
        if api_tok is not None:
            return True
        return bool(tok) and bm_get_session_user(_read_settings_under_lock(), tok) is not None  # asks the database: not under the lock

    def _login_gate_ok(self, qs: dict[str, list[str]]) -> bool:
        """True when this GET may read data under require-login.

        Accepted: X-Z9-Token header (admin / Business Mode session), the HttpOnly session
        cookie (lets <img>, <a download>, EventSource work), an API key, or a guest token.
        The cookie is only ever honoured here, for reads. Admin POSTs still need the header,
        so the cookie adds no CSRF exposure. Tokens in the query string are not accepted.
        """
        hdr_tok = str(self.headers.get("X-Z9-Token") or "").strip()
        cookie_tok = self._cookie_token()
        for tok, from_header in ((hdr_tok, True), (cookie_tok, False)):
            if not tok:
                continue
            ok = _auth.is_valid_token(tok)
            if not ok:
                ok = bm_get_session_user(_read_settings_under_lock(), tok) is not None  # asks the database: not under the lock
            if ok:
                if from_header and tok != cookie_tok:
                    self._set_session_cookie(tok)
                return True
        if cookie_tok:
            self._set_session_cookie("")  # stale cookie: clear it
        api_tok, _, _ = self._check_api_token("GET", urlparse(self.path).path)
        if api_tok is not None:
            return True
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

    def is_trusted_caller(self) -> bool:
        """An emergency code, the old Admin PIN or an API token: no account, so its permissions don't come from groups."""
        toks = [str(self.headers.get("X-Z9-Token") or "").strip(), self._cookie_token() if self.command == "GET" else ""]
        return any(tok and _auth.is_valid_token(tok) for tok in toks) or self._check_api_token()[0] is not None

    def signed_account(self) -> dict[str, Any] | None:
        """The account that asks, with its permissions, groups and limits. The cookie counts only for what reads (see _login_gate_ok)."""
        if getattr(self, "_account_cache", None) is None:
            saved, toks = _read_settings_under_lock(), [str(self.headers.get("X-Z9-Token") or "").strip(), self._cookie_token() if self.command == "GET" else ""]
            self._account_cache = (next((u for u in (bm_get_session_user(saved, tok) for tok in toks if tok) if u), None),)
        return self._account_cache[0]

    def _register_refused(self, path: str, open_to_all: bool) -> bool:
        """Answers 401 or 403 when the CMDB or ITAM is not for this account, or nothing else is (z9_register_rights.py)."""
        refused = z9_register_rights.refusal(self, self.command, path, ROUTER.permission_for(self.command, path), open_to_all)
        if refused:
            self._send_json(*refused)
        return refused is not None

    def _rmm_group(self, requested: str | None = None) -> str:
        """The RMM role (user group) this request acts as, decided by the server.

        Sessions of an emergency code or the old Admin PIN, and administrator API tokens, may pick any role (the role
        dropdown). Any other API token has the role made from its own areas and customers, whatever it asks for (z9_api_tokens.token_role).
        A Business Mode / SSO user (via X-Z9-Token header OR HttpOnly session cookie on GETs) gets only
        a role their sign-in groups are mapped to. Fails closed if no valid session resolves."""
        req = str(requested if requested is not None else (self.headers.get("X-Z9-Rmm-Group") or "")).strip() or "ugrp_admins"
        cache = getattr(self, "_rmm_group_cache", None)
        if cache and cache[0] == req:
            return cache[1]
        hdr_tok = str(self.headers.get("X-Z9-Token") or "").strip()
        cookie_tok = self._cookie_token()
        api_tok, _, _ = self._check_api_token()
        is_admin = bool(
            (hdr_tok and _auth.is_valid_token(hdr_tok))
            or (cookie_tok and _auth.is_valid_token(cookie_tok))
        )
        if is_admin or (api_tok is not None and _z9_api_tokens_mod.is_full_admin(api_tok)):
            gid = req
        elif api_tok is not None:
            gid = _z9_api_tokens_mod.role_id(api_tok)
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
                gid = role_with_limits(usr, resolve_rmm_group_for_user(DATA_DIR, list(usr.get("groups") or []), req)[0])
            else:
                gid = RMM_UNAUTHENTICATED
        self._rmm_group_cache = (req, gid)
        return gid

    def _build_scoped_report(self, rtype: str, cid: str, days: int = 30, lang: str = "") -> tuple[dict[str, Any] | None, Any]:
        """Generate an RMM report as the requesting user may see it: the role needs the report's RMM permission,
        and a role limited to some customers only gets those customers (asking for another one is refused)."""
        gid = self._rmm_group()
        perm = {"terminal_usage": "rmm_agent_admin", "rmm_audit_activity": "rmm_agent_admin", "patch_summary": "rmm_updates"}.get(rtype, "rmm_view")
        ok_p, err_p = check_rmm_permission(DATA_DIR, gid, perm)
        if not ok_p:
            return rmm_permission_error(err_p), HTTPStatus.FORBIDDEN
        scope = rmm_group_customer_scope(DATA_DIR, gid)
        if scope is not None and cid and cid != "all" and cid not in scope:
            return {"ok": False, "error": "Your role cannot see this customer."}, HTTPStatus.FORBIDDEN
        term_rows = z9_session_log.usage_rows(DATA_DIR, since_ts=time.time() - 30 * 86400) if rtype == "terminal_usage" else None
        from z9_page_text import resolve_report_lang
        now = datetime.datetime.now(datetime.timezone.utc)
        res = generate_report(
            DATA_DIR, rtype, period=(now - datetime.timedelta(days=days), now), lang=resolve_report_lang(_read_settings_under_lock(), lang=lang), customer_id=cid, rmm_agents=(list_rmm_agents(DATA_DIR).get("agents") or []),
            rmm_audit=read_rmm_audit(DATA_DIR, limit=500), terminal_sessions=term_rows,
            allowed_customers=set(scope) if scope is not None else None,
        )
        return res, (HTTPStatus.OK if res.get("ok") else HTTPStatus.BAD_REQUEST)

    def _rmm_agent_scope_refusal(self, agent_ids: list[str]) -> str:
        """A role limited to some customers may only act on those customers' agents. This was only applied to the
        agent list, so a limited technician could run commands, kill processes or open sessions on any agent id."""
        return _rmm_agent_mod.rmm_scope_refusal(DATA_DIR, self._rmm_group(), agent_ids)

    def _report_admin_ok(self) -> bool:
        """Administrator for reports: a session of an emergency code or the old Admin PIN (header or cookie, so download
        links work), an API token that may change settings, or a user with settings:write."""
        saved = _read_settings_under_lock()
        api_tok, _, _ = self._check_api_token()
        if api_tok is not None:
            return _z9_api_tokens_mod.sees_admin_details(api_tok)
        for tok in (str(self.headers.get("X-Z9-Token") or "").strip(), self._cookie_token()):
            if not tok:
                continue
            if _auth.is_valid_token(tok):
                return True
            usr = bm_get_session_user(saved, tok)
            if usr and "settings:write" in set(usr.get("permissions") or []):
                return True
        return False

    def _rmm_actor(self, step_up: dict[str, Any] | None = None) -> str:
        """Who is acting, for the audit and session logs: the signed-in user (Business Mode / SSO), API token name,
        the user that passed an SSO step-up, else 'Emergency code', or 'Admin PIN' on a server that still has one. Never taken
        from the request body."""
        api_tok = getattr(self, "_api_token", None)
        if isinstance(api_tok, dict) and api_tok.get("name"):
            return f"API Token: {api_tok['name']}"[:64]
        try:
            with _settings_lock:
                saved = _read_settings_file()
            usr = bm_get_session_user(saved, self.headers.get("X-Z9-Token"))
            if usr and usr.get("username"):
                return str(usr["username"])[:64]
        except Exception:
            pass
        op = str((step_up or {}).get("operator") or "")
        if op and not op.startswith("ugrp_") and op != "admin":
            return op[:64]
        return z9_pin_move.PIN_NAME if _is_pin_enabled() else "Emergency code"

    def _send_bytes(self, status: int, content_type: str, data: bytes, extra_headers: dict[str, str] | None = None,
                    cache: str = "no-store") -> None:
        try:
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            for hk, hv in (extra_headers or {}).items():
                self.send_header(hk, hv)
            if status != HTTPStatus.NOT_MODIFIED:  # its length would be that of the file that is not sent
                self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", cache)
            self._send_cors_headers()
            self.end_headers()
            if data:
                self.wfile.write(data)
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            pass

    def _send_json(self, status: int, payload: Any) -> None:
        body = _new_text_keys_in(json.dumps(payload, ensure_ascii=False).encode("utf-8"))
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
        path_only = (self.path or "").split("?", 1)[0]
        max_len = 128 * 1024 * 1024 if path_only == "/api/auth/setup-restore" \
            else 64 * 1024 * 1024 if path_only in ("/api/v63/ha/sync-snapshot", "/api/v63/ha/push-receive") \
            else 32 * 1024 * 1024 if path_only in ("/api/v57/tickets/create", "/api/v57/tickets/update", "/api/v57/tickets/reply", "/api/v60/wiki/save") else 16 * 1024 * 1024  # files and pictures
        if length < 0 or length > max_len:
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
        """The caller, for the limits on wrong passwords."""
        return one_caller((self.client_address or ("", 0))[0])

    def _send_setup_required(self) -> None:
        _get_or_create_setup_token()
        self._send_json(HTTPStatus.UNAUTHORIZED, {
            "ok": False,
            "setupRequired": True,
            "locked": True,
            "error_key": "authSetupRequired",
            "error": "This server is not set up yet. Open it in a browser and enter the setup token from the server log.",
        })

    def _setup_gate_get(self, path: str) -> bool:
        """Return True if the request was answered because the first setup is pending."""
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
        if path.startswith(("/api/", "/guest-wifi/", *LOGIN_GATE_PAGES)) or path in SETUP_BLOCKED_DATA_PATHS:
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

    def _public_page_is_off(self, path: str) -> bool:
        """Customer portals and status pages need no sign-in, so they go away with their module. True: answered."""
        module = next((m for start, m in (("/portal/", "portal"), ("/status/", "services_view")) if path.startswith(start)), "")
        if not module or _modules_cfg.is_module_enabled(DATA_DIR, module):
            return False
        self._send_bytes(HTTPStatus.NOT_FOUND, "text/plain; charset=utf-8", b"Not Found")
        return True

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        path = "/" + parsed.path.lstrip("/")  # "//topology.json" is the same file, and has to pass the same checks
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
                    raw_host = str(self.headers.get("Host") or "").strip()
                    if raw_host.startswith("["):
                        host_hdr = raw_host.split("]", 1)[0] + "]" if "]" in raw_host else ""
                    else:
                        host_hdr = raw_host.split(":", 1)[0].strip()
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
                tok = self.headers.get("X-Z9-Token") or (qs.get("token") or [""])[0] or self._cookie_token()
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

        if path.startswith("/api/"):
            _, _tok_err_code, _tok_err_body = self._check_api_token("GET", path)
            if _tok_err_code and _tok_err_body is not None:
                self._send_json(_tok_err_code, _tok_err_body)
                return

        # Require-login gate (default ON): every /api/* GET plus the raw topology/metrics paths.
        gated = (
            (path.startswith("/api/") and path not in LOGIN_GATE_EXEMPT_GET_PATHS
             and not path.startswith(LOGIN_GATE_EXEMPT_GET_PREFIXES))
            or path in LOGIN_GATE_DATA_PATHS
            or path.startswith(LOGIN_GATE_PAGES) and not path.startswith(LOGIN_GATE_EXEMPT_GET_PREFIXES)
        )
        if gated and _is_require_login() and not self._login_gate_ok(qs):
            if path == "/topology-data.js":
                # Loaded by a plain <script> tag. Serve an empty topology; the app pulls the real
                # one from /api/topology once the user has signed in.
                self._send_bytes(HTTPStatus.OK, "application/javascript; charset=utf-8",
                                 b"window.TOPOLOGY_DATA = null; window.Z9_LOGIN_REQUIRED = true;\n")
                return
            if path.startswith(LOGIN_GATE_PAGES):  # opened in a browser tab: to the sign-in
                self.send_response(HTTPStatus.FOUND)
                self.send_header("Location", "/")
                self.send_header("Content-Length", "0")
                self.end_headers()
                return
            self._send_json(HTTPStatus.UNAUTHORIZED, {"ok": False, "requireLogin": True, "error_key": "authLoginRequired", "error": "Login required"})
            return
        if gated and path.endswith("/topology-data.js") and z9_register_rights.has_only_these(self):  # a <script> of the page
            self._send_bytes(HTTPStatus.OK, "application/javascript; charset=utf-8", b"window.TOPOLOGY_DATA = null;\n")
            return
        if self._register_refused(path, not gated):
            return
        if path.startswith("/api/v56/rmm-agent/") and (qs.get("agent_id") or qs.get("agentId")):
            why = self._rmm_agent_scope_refusal([*qs.get("agent_id", []), *qs.get("agentId", [])])
            if why:
                self._send_json(HTTPStatus.FORBIDDEN, {"ok": False, "error": why})
                return

        if ROUTER.dispatch(self, "GET", path, qs):
            return

        ticket = re.fullmatch(r"/tickets/(TKT-[0-9A-Za-z]{1,16})/?", path)
        if ticket:  # z9-ticket-link.js opens it, after the sign-in
            self.send_response(HTTPStatus.FOUND)
            self.send_header("Location", f"/?ticket={ticket[1]}")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", "0")
            self.end_headers()
            return

        if path == "/mobile" or path == "/mobile/":
            mp = APP_DIR / "mobile.html"
            if mp.is_file():
                data, extra = z9_static_files.page_reply(
                    z9_static_files.with_fingerprints(mp.read_bytes(), APP_DIR), self.headers.get("Accept-Encoding"))
                self._send_bytes(HTTPStatus.OK, "text/html; charset=utf-8", data, extra, cache="no-cache")
            else:
                self._send_json(HTTPStatus.NOT_FOUND, {"ok": False, "error": "mobile.html not found"})
            return

        if path in ("/federation/wallboard", "/federation/wallboard/"):
            import z9_linked_sites as _fed_wb
            wb = _fed_wb.build_federation_wallboard(DATA_DIR, load_topology())
            self._send_bytes(HTTPStatus.OK, "text/html; charset=utf-8", _fed_wb.render_federation_wallboard_html(wb).encode("utf-8"))
            return

        if path == "/federation/sso-jump":
            import z9_linked_sites as _fed_wb
            q = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query)
            sid = str((q.get("id") or [""])[0]).strip()
            if not self._report_admin_ok():  # the ticket makes its holder an administrator of the other server
                page = _fed_wb.render_sso_page("errNoPermission", "Your account does not have the right for this ({permission}).", {"permission": "settings:write"})
                self._send_bytes(HTTPStatus.FORBIDDEN, "text/html; charset=utf-8", page.encode("utf-8"))
                return
            usr = bm_get_session_user(_read_settings_under_lock(), self._cookie_token()) or {}
            res = _fed_wb.issue_fed_sso_jump(DATA_DIR, sid, actor=str(usr.get("username") or self._rmm_actor()))
            if not res.get("ok"):
                page = _fed_wb.render_sso_page("fedSsoDenied", "This sign-in link is used, expired or not from a linked server. Open it again from the other server.")
                self._send_bytes(HTTPStatus.BAD_REQUEST, "text/html; charset=utf-8", page.encode("utf-8"))
                return
            self.send_response(HTTPStatus.FOUND)
            self.send_header("Location", res["jumpUrl"])
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", "0")
            self.end_headers()
            return

        if path == "/federation/sso-accept":
            import z9_linked_sites as _fed_wb
            q = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query)
            ticket = str((q.get("ticket") or [""])[0]).strip()
            res = _fed_wb.redeem_fed_sso_ticket(DATA_DIR, ticket)
            if not res.get("ok"):
                page = _fed_wb.render_sso_page("fedSsoDenied", "This sign-in link is used, expired or not from a linked server. Open it again from the other server.")
                self._send_bytes(HTTPStatus.FORBIDDEN, "text/html; charset=utf-8", page.encode("utf-8"))
                return
            tok = _auth.issue_token()
            self._set_session_cookie(tok)
            body = (
                "<!doctype html><html><head><meta charset='utf-8'/><title>Signing in…</title></head><body>"
                f"<script>try{{localStorage.removeItem('lanmap_admin_token_v1');localStorage.setItem('z9_admin_token_v1',{json.dumps(tok)});sessionStorage.setItem('z9_auth_token_v1',{json.dumps(tok)});"
                "sessionStorage.setItem('z9_unlocked_admin_v1','1');}catch(_){}location.replace('/');</script>"
                "</body></html>"
            ).encode("utf-8")
            self._send_bytes(HTTPStatus.OK, "text/html; charset=utf-8", body)
            return

        if path.startswith("/board/"):
            rest = path.split("/board/", 1)[1].strip("/")
            import z9_custom_dashboards as _cdb
            if rest.startswith("share/"):
                tok = rest.split("share/", 1)[1].strip("/")
                b = _cdb.find_board(DATA_DIR, share_token=tok) if tok else None
                ro = True
            else:
                b = _cdb.find_board(DATA_DIR, dash_id=rest)
                ro = False
            if not b:
                self._send_bytes(HTTPStatus.NOT_FOUND, "text/plain; charset=utf-8", b"Board not found")
                return
            from z9_rmm_agent import rmm_group_customer_scope
            # Whoever has the share link sees the numbers of the whole board; whoever signs in, those of their customers.
            scope = None if ro else rmm_group_customer_scope(DATA_DIR, self._rmm_group())
            live = _cdb.build_live_board(DATA_DIR, load_topology(), _read_settings_under_lock(), b, _wan_latency.snapshot(), scope)
            self._send_bytes(HTTPStatus.OK, "text/html; charset=utf-8", _cdb.render_board_html(live, readonly=ro).encode("utf-8"))
            return

        if self._public_page_is_off(path):
            return
        if path.startswith("/portal/"):
            rest = urllib.parse.unquote(path.split("/portal/", 1)[1]).strip("/")
            import z9_customer_portal as _cp
            pw = str(self.headers.get("X-Portal-Password") or "")
            tok = str(self.headers.get("Authorization") or (qs.get("token") or [""])[0] or "")
            caller = str((self.client_address or ("",))[0])
            if "/kb-image/" in rest:
                slug, img_tail = rest.split("/kb-image/", 1)
                parts = [p for p in img_tail.split("/") if p]
                if len(parts) == 2:
                    sess = str((qs.get("session") or [""])[0] or "")
                    code, ctype, raw = _cp.portal_kb_image(DATA_DIR, slug.strip("/"), parts[0], parts[1], password=pw, token=tok, session=sess, caller=caller)
                    self._send_bytes(code, ctype, raw)
                    return
                self._send_bytes(HTTPStatus.NOT_FOUND, "text/plain; charset=utf-8", b"Not Found")
                return
            al = str(self.headers.get("Accept-Language") or "")
            code, page = _cp.portal_page(DATA_DIR, rest, _read_settings_under_lock, password=pw, token=tok, caller=caller, accept_language=al)
            self._send_bytes(code, "text/html; charset=utf-8", page.encode("utf-8"))
            return

        if path.startswith("/status/"):
            slug = path.split("/status/", 1)[1].strip("/")
            pw = str((qs.get("pw") or [""])[0] or self.headers.get("X-Status-Password") or "")
            code, res = _status_pages.public_status_page(DATA_DIR, slug, pw, load_topology(), client=str((self.client_address or ("",))[0]))
            if code == 404:
                self._send_bytes(HTTPStatus.NOT_FOUND, "text/plain; charset=utf-8", b"Status page not found")
                return
            html_out = render_status_page_html(res, accept_language=str(self.headers.get("Accept-Language") or ""))
            self._send_bytes(code, "text/html; charset=utf-8", html_out.encode("utf-8"))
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
        if z9_static_files.is_asset(rel):
            status, body, cache, extra = z9_static_files.asset_reply(
                target, (qs.get("v") or [""])[0], self.headers.get("Accept-Encoding"), self.headers.get("If-None-Match"))
            self._send_bytes(status, ctype, body, extra, cache=cache)
            return
        body, extra = target.read_bytes(), None
        if rel in ("network-map.html", "mobile.html", "setup.html", "secret-share.html"):
            body, extra = z9_static_files.page_reply(
                z9_static_files.with_fingerprints(body, APP_DIR), self.headers.get("Accept-Encoding"))
        self._send_bytes(HTTPStatus.OK, ctype, body, extra)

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
        path = urlparse(self.path).path

        # Browsers send Origin on cross-site POSTs. "Simple" POSTs (form or text/plain) skip CORS
        # preflight, so without this check any web page could drive non-admin POST routes.
        if not self._request_origin_allowed():
            self._send_json(HTTPStatus.FORBIDDEN, {"ok": False, "error": "Cross-origin request refused"})
            return

        if self._setup_gate_post(path) or self._public_page_is_off(path):
            return
        if path.startswith("/portal/"):
            slug = urllib.parse.unquote(path.split("/portal/", 1)[1]).strip("/")
            import z9_customer_portal as _cp
            try:
                clen = min(65536, max(0, int(self.headers.get("Content-Length") or 0)))
                raw_form = self.rfile.read(clen).decode("utf-8", "replace") if clen else ""
                form = {k: v[0] for k, v in parse_qs(raw_form).items()}
            except Exception:
                form = {}
            code, page = _cp.portal_page(
                DATA_DIR, slug, _read_settings_under_lock,
                password=form.get("password") or str(self.headers.get("X-Portal-Password") or ""),
                token=str(self.headers.get("Authorization") or ""),
                caller=str((self.client_address or ("",))[0]),
                accept_language=str(self.headers.get("Accept-Language") or ""),
                form=form,
            )
            self._send_bytes(code, "text/html; charset=utf-8", page.encode("utf-8"))
            return

        if path.startswith("/status/"):
            slug = path.split("/status/", 1)[1].strip("/")
            try:
                clen = min(4096, max(0, int(self.headers.get("Content-Length") or 0)))
                raw_form = self.rfile.read(clen).decode("utf-8", "replace") if clen else ""
                pw = str((parse_qs(raw_form).get("pw") or [""])[0] or self.headers.get("X-Status-Password") or "")
            except Exception:
                pw = ""
            code, res = _status_pages.public_status_page(DATA_DIR, slug, pw, load_topology(), client=str((self.client_address or ("",))[0]))
            if code == 404:
                self._send_bytes(HTTPStatus.NOT_FOUND, "text/plain; charset=utf-8", b"Status page not found")
                return
            html_out = render_status_page_html(res, accept_language=str(self.headers.get("Accept-Language") or ""))
            self._send_bytes(code, "text/html; charset=utf-8", html_out.encode("utf-8"))
            return
        if path.startswith("/api/"):
            _, _tok_err_code, _tok_err_body = self._check_api_token("POST", path)
            if _tok_err_code and _tok_err_body is not None:
                self._send_json(_tok_err_code, _tok_err_body)
                return
        if (path.startswith("/api/")
                and path not in LOGIN_GATE_EXEMPT_POST_PATHS
                and not path.startswith(LOGIN_GATE_EXEMPT_POST_PREFIXES)
                and _is_require_login()
                and not self._post_session_ok()):
            self._send_json(HTTPStatus.UNAUTHORIZED, {"ok": False, "requireLogin": True, "error_key": "authLoginRequired", "error": "Login required"})
            return
        # Whatever the Content-Type says: the routes read the body as JSON in any case.
        if path.startswith("/api/v56/rmm-agent/") and path not in LOGIN_GATE_EXEMPT_POST_PATHS:
            try:
                pre = self._read_json_body(allow_empty=True)
            except Exception:
                pre = None
            if isinstance(pre, dict):
                import z9_rmm_scope_gate
                refused = z9_rmm_scope_gate.post_refusal(DATA_DIR, self._rmm_group(), path, pre)
                if refused:
                    self._send_json(HTTPStatus.FORBIDDEN, refused)
                    return

        guest_tok = self.headers.get("X-Guest-Token") or (parse_qs(urlparse(self.path).query).get("guest") or [""])[0]
        if guest_tok and is_valid_guest_token(DATA_DIR, guest_tok):
            admin_tok = self.headers.get("X-Z9-Token")
            if not (admin_tok and _auth.is_valid_token(admin_tok)):
                self._send_json(HTTPStatus.FORBIDDEN, {"ok": False, "readOnly": True, "error": "Read-only guest access"})
                return

        _tok = str(self.headers.get("X-Z9-Token") or "").strip()
        _refused = z9_account_limits.post_refusal(bm_get_session_user(_read_settings_under_lock(), _tok), path) if _tok.startswith("lmb_") else None
        if _refused:
            self._send_json(HTTPStatus.FORBIDDEN, _refused)
            return

        if self._register_refused(path, not path.startswith("/api/") or path in LOGIN_GATE_EXEMPT_POST_PATHS or path.startswith(LOGIN_GATE_EXEMPT_POST_PREFIXES)):
            return

        if path in SETTINGS_RBAC_POST_PATHS:
            _rbac_gid = self._rmm_group()
            if _rbac_gid != "ugrp_admins":
                _ok_s, _err_s = check_rmm_permission(DATA_DIR, _rbac_gid, "settings_access")
                if not _ok_s:
                    self._send_json(HTTPStatus.FORBIDDEN, rmm_permission_error(_err_s or "Settings access denied for this user group."))
                    return

        _rmm_need = RMM_PERMISSION_POST_PATHS.get(path)
        if _rmm_need:
            _ok_r, _err_r = check_rmm_permission(DATA_DIR, self._rmm_group(), _rmm_need)
            if not _ok_r:
                self._send_json(HTTPStatus.FORBIDDEN, rmm_permission_error(_err_r or "Not permitted for this RMM role."))
                return

        _route_perm = ROUTER.permission_for("POST", path)
        _enforced_perms = ("settings:write", "map:write", "devices:power", "users:manage", "ansible:run")
        if path in ADMIN_PROTECTED_POST_PATHS or _route_perm in _enforced_perms:
            token = self.headers.get("X-Z9-Token")
            api_tok, _, _ = self._check_api_token("POST", path)
            with _settings_lock:
                _bm_cur = _read_settings_file()
            _bm_usr = bm_get_session_user(_bm_cur, token)
            if not (_auth.is_valid_token(token) or api_tok is not None or _bm_usr is not None):
                _bm_on = _business_mode.accounts_on(_bm_cur)
                self._send_json(HTTPStatus.UNAUTHORIZED, {
                    "ok": False,
                    "locked": True,
                    "error_key": "authLoginRequired" if _bm_on else "baselineAuthReq",
                    "error": "Sign in with your account" if _bm_on else "Sign in as an administrator, or use an API key",
                })
                return
            if _bm_usr is not None and not (_auth.is_valid_token(token) or api_tok is not None):
                perms = set(_bm_usr.get("permissions") or [])
                req_perm = _route_perm if _route_perm in _enforced_perms else ("users:manage" if path.startswith("/api/v34/business/users") or path.startswith("/api/v34/business/groups") or path.startswith("/api/v34/business/sessions") else ("map:write" if path == "/api/save-topology" or path in MAP_WRITE_POST_PATHS else ("devices:power" if path in DEVICE_POWER_POST_PATHS else ("ansible:run" if path.startswith("/api/v30/ansible") else "settings:write"))))
                # What an account may do with endpoints is up to its RMM role, as the role says; only what changes settings needs this too.
                _by_role = path.startswith("/api/v56/rmm-agent/") and path not in SETTINGS_RBAC_POST_PATHS and path not in RMM_SETTINGS_POST_PATHS
                _by_role = _by_role or (path in TICKET_POST_PATHS and rmm_role_may_act(DATA_DIR, self._rmm_group()))
                if req_perm not in perms and not _by_role:
                    self._send_json(HTTPStatus.FORBIDDEN, no_permission(req_perm))
                    return

        if ROUTER.dispatch(self, "POST", path, parse_qs(urlparse(self.path).query)):
            return

        # Remote file manager (z9_file_relay): same rules as the web terminal.
        # --- Phase 19.1 Checkmk REST API v1 Endpoints ---
        self._send_json(HTTPStatus.NOT_FOUND, {"ok": False, "error": "Unknown endpoint"})


def _background_enrich_after_onboarding(mac_lookup: bool = True) -> None:
    """Enrich unmapped MACs and topology vendors asynchronously after onboarding completes. mac_lookup False: the wizard's
    box was not ticked, so no MAC address goes to the lookup service."""
    if _stop_event.wait(0.8):
        return
    try:
        with _scan_lock:
            items = list(_last_new_macs)
        name_new_devices(items, 30)
        for item in items:
            if _stop_event.is_set():
                return
            mac = str(item.get("mac") or "")
            if mac and mac_lookup:
                try:
                    vendor, mac_info = _lookup_new_mac_info(mac, str(item.get("vendor") or ""))
                    if vendor:
                        item["vendor"] = vendor
                    if mac_info is not None:
                        item["macInfo"] = mac_info
                except Exception:
                    pass
        # Also enrich auto-placed onboarding nodes in topology.json (hostnames + MAC info)
        placed = [{"ips": [str(x) for x in n.get("ips") or [] if x]} for n in load_topology().get("nodes") or [] if str(n.get("id") or "").startswith("dev-")]
        name_new_devices(placed, 30)  # before the lock: everything else on the map waits for it
        names = {p["ips"][0]: p.get("hostname") for p in placed if p["ips"]}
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
                    if names.get(ips[0]):
                        node["label"] = names[ips[0]]
                        changed = True
            if changed:
                meta = topo.setdefault("meta", {})
                meta["version"] = int(meta.get("version") or 1) + 1
                _save_scanned_map(topo)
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
        res, _topo = enrich_saved_map(_mac_lookup, _scan_lock, load_topology, _save_scanned_map, only_missing=True, stop_event=_stop_event)
        if res.get("enriched", 0) > 0:
            log(f"Startup MAC enrichment done: {res['enriched']} enriched ({res['fromCache']} cached, {res['apiCalls']} API calls, {res['errors']} errors)")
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
        if not 0 <= now - _last_auto_backup_ts < hours * 3600:  # a time in the future (the clock was wrong) must not hold backups back
            with _scan_lock:
                topo = load_topology()
                created = _backups.create_backup(topo, label="auto-sched")
                _last_auto_backup_ts = time.time()
            log(f"Scheduled auto-backup ({hours}h) created {created['name']}")


_cloud_auto_backup_lock = threading.Lock()
_offsite_backup_lock = threading.Lock()


def _start_upload(lock: threading.Lock, name: str, due: Callable[[], bool], job: Callable[[], Any]) -> None:
    """Starts a scheduled upload when it is due, in its own thread: it can take a minute."""
    if not lock.acquire(blocking=False):
        return  # one is still running
    started = False

    def _run() -> None:
        try:
            job()
        except Exception as exc:
            log(f"Scheduled {name} backup error: {exc}")
        finally:
            lock.release()

    try:
        if due():
            threading.Thread(target=_run, name=f"lannoc-{name}-auto-backup", daemon=True).start()
            started = True
    finally:
        if not started:
            lock.release()


def _maybe_run_cloud_auto_backup() -> None:
    saved = _read_settings_under_lock()
    gd = _z9_gdrive_backup_mod
    _start_upload(_cloud_auto_backup_lock, "gdrive", lambda: gd.auto_backup_due(DATA_DIR, saved),
                  lambda: gd.run_auto_backup(DATA_DIR, _primary_paths()[0].parent, saved, log, _alerts.notify))


def _maybe_run_offsite_backup() -> None:
    def _job() -> None:
        with _scan_lock:
            topo = load_topology()
        _z9_backup_offsite_mod.run_scheduled_offsite(DATA_DIR, topo, _alerts.notify, log)
    _start_upload(_offsite_backup_lock, "offsite", lambda: _z9_backup_offsite_mod.offsite_due(DATA_DIR, _auto_backup_hours), _job)


_last_sched_report_ts: float = 0.0
_sched_report_lock = threading.Lock()
_REPORT_OAUTH_STATES: dict[str, tuple[str, str, float]] = {}
_REPORT_OAUTH_LOCK = threading.Lock()


def _new_oauth_state(kind: str, redirect_uri: str) -> str:
    """A one-time OAuth state for a sign-in this server starts, valid for 15 minutes."""
    state = f"{kind}_{secrets.token_urlsafe(24)}"
    with _REPORT_OAUTH_LOCK:
        now_t = time.time()
        for k in [k for k, v in _REPORT_OAUTH_STATES.items() if v[2] < now_t]:
            _REPORT_OAUTH_STATES.pop(k, None)
        _REPORT_OAUTH_STATES[state] = (kind, redirect_uri, now_t + 900)
    return state


def _take_oauth_state(kind: str, state: str) -> tuple[str, str, float] | None:
    """The sign-in that _new_oauth_state() started for this kind, handed out once; None when unknown or expired."""
    with _REPORT_OAUTH_LOCK:
        rec = _REPORT_OAUTH_STATES.pop(state, None) if state.startswith(f"{kind}_") else None
    return rec if rec and rec[2] >= time.time() else None


def _caller(headers: Any) -> dict[str, Any]:
    """Who sent a request that the sign-in gate lets through: "admin" for an emergency code, the old Admin PIN or an API key, "user" for a
    signed-in Business Mode user, with that user's permissions and groups."""
    tok = str(headers.get("X-Z9-Token") or "").strip()
    auth = str(headers.get("Authorization") or "")
    key = str(headers.get("X-Api-Key") or (auth[7:] if auth.lower().startswith("bearer ") else "")).strip()
    usr = bm_get_session_user(_read_settings_under_lock(), tok) if tok else None
    return {
        "admin": bool((tok and _auth.is_valid_token(tok)) or (key and _auth.is_valid_api_key(key))),
        "user": usr is not None,
        "username": str((usr or {}).get("username") or ""),
        "permissions": list((usr or {}).get("permissions") or []),
        "groups": list((usr or {}).get("groups") or []),
    }


def _set_new_macs(items: list[dict[str, Any]]) -> None:
    global _last_new_macs
    _last_new_macs = items


def _forget_new_macs_on_map(topo: dict[str, Any]) -> None:
    """Drops devices that are on this map from the "new devices" list (call under _scan_lock)."""
    global _last_new_macs
    known = {m for n in topo.get("nodes", []) for m in get_node_mac_list(n)}
    _last_new_macs = [d for d in _last_new_macs if d.get("mac") not in known]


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
    from z9_page_text import resolve_report_lang
    with _settings_lock:
        saved = _read_settings_file()
    topo = load_topology()
    stamp = time.strftime("%Y-%m-%d")
    for rt in sc.get("report_types") or []:
        try:
            if rt.startswith("network_"):
                mode = rt.split("_", 1)[1]
                bdiff = report_diff(TOPOLOGY_PATH, topo)
                tracked = saved.get("trackedDomainsCerts") if isinstance(saved.get("trackedDomainsCerts"), list) else []
                atts.append((f"lannoc-{mode}-{stamp}.pdf", "application/pdf",
                             build_pdf_report(topo, mode, _history.get_payload(), bdiff, tracked, _wan_latency.snapshot() or None, lang=resolve_report_lang(saved))))
                lines.append(f"- {_NETWORK_REPORT_TITLES[rt]}")
            elif rt == "exec_report":
                atts.append((f"lannoc-executive-health-{stamp}.html", "text/html", render_executive_report_html(saved, topo, DATA_DIR).encode("utf-8")))
                lines.append(f"- {_NETWORK_REPORT_TITLES[rt]}")
            elif rt == "assets_csv":
                atts.append((f"lannoc-assets-{stamp}.csv", "text/csv", export_assets_csv(topo).encode("utf-8")))
                lines.append(f"- {_NETWORK_REPORT_TITLES[rt]}")
            elif rt == "compliance_pack":
                raw_zip, fname = build_compliance_audit_pack_zip(saved, topo, DATA_DIR)
                atts.append((fname, "application/zip", raw_zip))
                lines.append(f"- {_NETWORK_REPORT_TITLES[rt]}")
            else:
                term_rows = z9_session_log.usage_rows(DATA_DIR, since_ts=time.time() - 30 * 86400) if rt == "terminal_usage" else None
                res = generate_report(DATA_DIR, rt, period=report_period(str(sc.get("frequency") or "weekly"), datetime.datetime.now(datetime.timezone.utc)),
                                      lang=resolve_report_lang(saved), customer_id=cid, rmm_agents=(list_rmm_agents(DATA_DIR).get("agents") or []),
                                      rmm_audit=read_rmm_audit(DATA_DIR, limit=500), terminal_sessions=term_rows)
                if not res.get("ok"):
                    lines.append(f"- {rt}: could not be generated ({res.get('error')})")
                    continue
                atts.append((f"lannoc-{rt}-{stamp}.html", "text/html", res["html"].encode("utf-8")))
                atts.append((f"lannoc-{rt}-{stamp}.csv", "text/csv", res["csv"].encode("utf-8")))
                names = res.get("labels") or {}
                kpis = ", ".join(f"{names.get(k) or k.replace('_', ' ')}: {v}" for k, v in (res.get("summary") or {}).items())
                lines.append(f"- {res['report']['title']}" + (f" ({kpis})" if kpis else ""))
        except Exception as exc:
            lines.append(f"- {rt}: could not be generated ({exc})")
    return atts, lines


def _run_report_schedule(sc: dict[str, Any], manual: bool = False) -> dict[str, Any]:
    with _settings_lock:
        rep = _z9_mail_account_mod.to_reports(_read_settings_file())
    if sc.get("recipients"):
        rep["to"] = ", ".join(sc["recipients"])
    if not str(rep.get("to") or "").strip():
        res = {"ok": False, "error": "No recipients: add them to the schedule or set the report e-mail recipients."}
    elif not _mail_sender.mail_ready(rep):
        res = {"ok": False, "error": "E-mail is not set up (Settings, Email)."}
    else:
        atts, lines = _report_schedule_attachments(sc)
        if not atts:
            res = {"ok": False, "error": "None of the reports could be generated: " + " ".join(lines)}
        else:
            body = (f"{sc.get('name') or 'Z9 Control Center reports'} ({sc.get('frequency')}"
                    + (f", customer {sc.get('customer_id')}" if sc.get("customer_id") else "") + ")\n\n"
                    + "\n".join(lines) + "\n\nThe reports are attached.")
            res = _z9_report_mail_routes_mod.send(rep, f"[Z9 Control Center] {sc.get('name') or 'Scheduled reports'}", body, atts)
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
        hours = number_or(rep.get("scheduleHours"), 0)
        if hours not in (24, 168):
            return
        now = time.time()
        if _last_sched_report_ts <= 0.0 and rep.get("lastSentAt"):
            try:
                _last_sched_report_ts = datetime.datetime.fromisoformat(str(rep["lastSentAt"])).timestamp()
            except Exception:
                _last_sched_report_ts = 0.0
        if 0 <= now - _last_sched_report_ts < hours * 3600:  # in the future: the clock was ahead when the last one went out
            return
        mode = str(rep.get("mode") or "executive").strip().lower()
        fmt = str(rep.get("format") or "pdf").strip().lower()
        rm = _z9_report_mail_routes_mod
        # Try again in an hour instead of waiting a whole day / week after a failure.
        _last_sched_report_ts = now - hours * 3600 + 3600
        try:
            atts = rm.attachments(fmt, mode, load_topology(), _history.get_payload(), saved, _wan_latency.snapshot() or None, TOPOLOGY_PATH)
            res = rm.send(_z9_mail_account_mod.to_reports(saved), f"[Z9 Control Center] Scheduled {mode.title()} Report", f"Attached is your scheduled Z9 Control Center {mode} report.", atts)
        except Exception as exc:  # the report itself could not be made
            res = rm.refusal(exc)
        if res.get("ok"):
            _last_sched_report_ts = now
        else:
            log(f"Scheduled report could not be sent: {res.get('error')}")
        rm.remember_result(_update_settings_under_lock, res)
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
                    _wan_changed(True, "Internet connection restored", now_iso)
            else:
                if prev_val is True:
                    _wan_changed(False, "Internet connection lost", now_iso)
                    _history.add_event("offline", nid, label, "Internet disconnected", now_iso, persist=False)
                    if node.get("critical") is True:
                        _alerts.notify("critical_offline", nid, label, f"Critical device {label} went offline (Internet disconnected)", now_iso)
                        _page_alert("critical_offline", label)

        _history.flush()
        meta = topo.setdefault("meta", {})
        meta["version"] = int(meta.get("version") or 1) + 1
        _save_scanned_map(topo)
        moves = _moved_device_mod.moved_devices(_read_settings_file(), topo.get("nodes"), _moved_device_mod.address_changes(DATA_DIR))
        if moves:  # on its own: a device that does not answer must not hold up the scan
            threading.Thread(target=_z9_network_devices_mod.follow_moves, args=(_read_settings_file(), moves, _update_settings_and_apply, log), daemon=True).start()

        if _baseline_drift_wanted():
            alert_on_drift(TOPOLOGY_PATH, topo, _alerts.notify, now_iso)


def _ops_jobs() -> tuple[tuple[str, Any], ...]:
    """What background_ops_monitor() asks once a minute; each knows itself when it is due."""
    import z9_dhcp_arp_guard
    import z9_golden_templates
    import z9_threat_radar
    tell = _alerts.notify
    return (
        ("Copy to the standby server", lambda: _z9_ha_snapshot_mod.maybe_run_scheduled_ha_sync(DATA_DIR, load_topology)),
        ("Escalation of outages", lambda: _z9_alert_correlation_mod.check_due_escalations(
            DATA_DIR, lambda nid, lbl, msg, ts: tell("critical_offline", nid, lbl, msg, ts), load_topology())),
        ("Software policies", lambda: _comstore.maybe_enforce_comstore_policies(DATA_DIR)),
        ("Check of the golden templates", lambda: z9_golden_templates.maybe_run_scheduled_golden_checks(DATA_DIR, tell)),
        ("Search for DHCP servers", lambda: z9_dhcp_arp_guard.maybe_probe_rogue_dhcp(DATA_DIR, load_topology, tell)),
        ("Tickets that wait until a date", lambda: _z9_ticket_pending_mod.come_back(
            DATA_DIR, lambda ticket: _z9_ticket_people_mod.tell_back(DATA_DIR, _read_settings_under_lock, _update_settings_under_lock, ticket))),
        ("New e-mails for tickets", lambda: _z9_ticket_mail_mod.maybe_check(DATA_DIR, _read_settings_under_lock(), log)),
        ("Check against the threat lists", lambda: z9_threat_radar.maybe_check(DATA_DIR, _read_settings_under_lock(), load_topology, tell)),
    )


def background_ops_monitor() -> None:
    """Periodic 60s background monitor for WAN latency/jitter and scheduled backups."""
    if _stop_event.wait(1.5):
        return
    last_wan_mono = 0.0
    while not _stop_event.is_set():
        now_mono = time.monotonic()
        try:
            z9_status_history.maybe_record(DATA_DIR, load_topology)  # /status 30-day bars
        except Exception as exc:
            log(f"Status history sample error: {exc}")
        for what, job in _ops_jobs():
            try:
                job()
            except Exception as exc:
                log(f"{what} failed: {exc}")
        try:
            z9_live_session_sweep.sweep(DATA_DIR)  # sessions whose window or endpoint is gone
        except Exception as exc:
            log(f"Live session check failed: {exc}")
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
        try:
            _maybe_run_cloud_auto_backup()
        except Exception as exc:
            log(f"Scheduled Google Drive backup check failed: {exc}")
        try:
            _maybe_run_offsite_backup()
        except Exception as exc:
            log(f"Offsite backup check failed: {exc}")
        try:
            z9_config_drift.check_if_due(DATA_DIR, _read_settings_under_lock, _update_settings_under_lock, load_topology)
        except Exception as exc:
            log(f"Config drift check failed: {exc}")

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
    """The Local AI settings (Settings > Local AI & Copilot) for NetBrain. Empty unless it is switched on."""
    try:
        cfg = get_ai_config(DATA_DIR, redact=False)["config"]
    except Exception:
        return {}
    return cfg if cfg.get("enabled") else {}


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
        target=lambda: z9_session_log.summarize_entry(data_dir, str(entry.get("id") or ""), _session_summary_ai),
        name="session-summary", daemon=True,
    ).start()


z9_session_log.set_end_hook(_session_log_ended)


def run_due_canary_checks() -> int:
    """Send the ransomware canary check to online agents that have a deployed canary (every 5 min each);
    the result comes back as the `report_canary` script callback."""
    import z9_security_ops as _sec
    from z9_rmm_agent import dispatch_signed_command
    online = {
        str(a.get("agent_id")) for a in (list_rmm_agents(DATA_DIR).get("agents") or [])
        if a.get("agent_id") and a.get("online") and not a.get("revoked") and (a.get("capabilities") or {}).get("remote_exec")
    }
    sent = 0
    for aid_c, os_c in _sec.due_canary_checks(DATA_DIR, online):
        interp_c, scr_c = _sec.build_canary_check_script(os_c)
        if dispatch_signed_command(DATA_DIR, aid_c, scr_c, shell=interp_c, script_name="[Security] Ransomware Canary Check", timeout_sec=30, actor="z9-canary", background=True).get("ok"):
            sent += 1
    return sent


_tracker_busy = threading.Lock()


def _check_due_domains_certs() -> None:
    if not _tracker_busy.acquire(blocking=False):
        return
    try:
        from cert_domain_tracker import check_due
        with _settings_lock:
            saved = _read_settings_file()
        if n := check_due(saved, _update_settings_under_lock, _alerts.notify):
            log(f"Checked {n} tracked domain(s) and certificate(s)")
    except Exception as exc:
        log(f"Domain and certificate check error: {exc}")
    finally:
        _tracker_busy.release()


def create_http_server(host: str | None = None, port: int | None = None) -> ThreadingHTTPServer:
    """Initialize state, background threads, and return a bound ThreadingHTTPServer (used by Windows standalone & main)."""
    ensure_topology_file()
    load_runtime_settings()
    from z9_client_networks import paths_after_restart
    _open = paths_after_restart(DATA_DIR)
    if _open and not (_read_settings_file().get("businessMode") or {}).get("enabled"):
        _switch_workspace_runtime(*_open)
        log(f"Showing the client network {_open[0].parent.name}, as before the restart")
    _z9_network_devices_mod.keep_status_in(lambda: SETTINGS_PATH.parent / "network_device_status.json")
    set_v51_data_dir(DATA_DIR)  # flows and schedules read the AI settings there, also before anyone opens a page
    if _setup_required():
        # Fresh install or upgrade from a version where the PIN was optional:
        # stay locked and print the one-time setup token.
        _get_or_create_setup_token()
    else:
        _consume_setup_token()  # remove a stale setup-token.txt
        if z9_pin_move.required(_read_settings_file(), _is_pin_enabled()):
            _auth.clear_tokens()  # who was signed in with the PIN before the update makes the first account now
            log("This server now uses accounts: open it in a browser and make the first one, with the Admin PIN.")
    bind_host = host if host is not None else HOST
    bind_port = int(port) if port is not None else PORT
    server = OwnPortHTTPServer((bind_host, bind_port), Z9Handler)
    server.daemon_threads = True

    threading.Thread(target=background_scanner, daemon=True).start()
    threading.Thread(target=background_ops_monitor, daemon=True).start()
    threading.Thread(target=_startup_mac_enrich, daemon=True).start()

    def _v24_wol_scheduler_loop() -> None:
        _periodic_last = {"warranty": 0.0, "licenses": 0.0, "mdm": 0.0, "m365": 0.0, "cve": 0.0, "domains": 0.0, "patch": 0.0, "laps": 0.0}
        while not _stop_event.wait(30.0):
            try:
                topo = load_topology()
                mods = _modules_cfg.get_modules_config(DATA_DIR)["modules"]  # what belongs to a module that is off does not run
                try:
                    sub = str(SUBNET_OVERRIDE or (topo.get("meta") or {}).get("subnet") or "192.168.0.0/24")
                    for f in evaluate_due_wol_schedules(DATA_DIR, topo, send_wol, sub):
                        log(f"Scheduled Wake-on-LAN {f.get('name')}: {f.get('sent')} device(s)" + (f", not sent to {', '.join(f['failed'])}" if f.get("failed") else ""))
                except Exception as wol_exc:
                    log(f"Wake-on-LAN schedule error: {wol_exc}")
                def _run_sched_flow(fid: str, topo: dict[str, Any] = topo) -> dict[str, Any]:
                    with _settings_lock:
                        cur = _read_settings_file()
                    return execute_flow(cur, topo, DATA_DIR, fid, dry_run=False)
                try:
                    _rmm_agent_mod.end_overdue_commands(DATA_DIR)
                    _rmm_agent_mod.tick_rolling_runs(DATA_DIR)
                    _rmm_agent_mod.keep_spare_copy(DATA_DIR)
                except Exception as od_exc:
                    log(f"Overdue RMM commands error: {od_exc}")
                try:
                    rmm_fired = evaluate_due_rmm_schedules(DATA_DIR, run_flow_fn=_run_sched_flow, flows_in_background=True) if mods["rmm"] else []
                    for rf in rmm_fired:
                        log(f"Scheduled RMM run fired: {rf.get('schedule_id')} -> {rf.get('summary')}")
                except Exception as rmm_exc:
                    log(f"RMM schedule error: {rmm_exc}")
                try:
                    if mods["rmm"] and evaluate_due_log_file_scans(DATA_DIR):
                        log("Custom log file rules scanned")
                except Exception as lg_exc:
                    log(f"Log file scan schedule error: {lg_exc}")
                try:
                    from z9_app_patching import evaluate_due_app_patching
                    apr = evaluate_due_app_patching(DATA_DIR) if mods["rmm"] and mods["patching"] else None
                    if apr:
                        log(f"Third-party app patching sent to {apr.get('sent', 0)} endpoint(s)")
                except Exception as ap_exc:
                    log(f"App patching schedule error: {ap_exc}")
                try:
                    if mods["rmm"]:
                        for pu in _policy_updates.send_due_updates(DATA_DIR):
                            log(f"Updates of the policy folder '{pu.get('name')}' sent to {pu.get('sent')} endpoint(s), skipped {pu.get('skipped')}")
                except Exception as pu_exc:
                    log(f"Policy folder updates error: {pu_exc}")
                try:
                    pr_changed = _patch_rings.evaluate_due_patch_rings(DATA_DIR, notify_fn=_alerts.notify) if mods["rmm"] and mods["patching"] else []
                    for pr_row in pr_changed:
                        log(f"Canary patch ring '{pr_row.get('name')}' -> {pr_row.get('status')}")
                except Exception as pr_exc:
                    log(f"Patch rings evaluator error: {pr_exc}")
                _mono = time.monotonic()
                try:
                    if _mono - _periodic_last["warranty"] >= 3600:  # makers can answer slowly: not in this loop
                        _periodic_last["warranty"] = _mono
                        threading.Thread(target=_rmm_agent_mod.tick_weekly_warranty_refresh, args=(DATA_DIR,), daemon=True).start()
                except Exception as war_exc:
                    log(f"Warranty refresh error: {war_exc}")
                try:
                    if _mono - _periodic_last["licenses"] >= 3600:
                        _periodic_last["licenses"] = _mono
                        _itam_licenses.check_and_tell(DATA_DIR, _saved_settings(), _alerts.notify)
                except Exception as lic_exc:
                    log(f"License check error: {lic_exc}")
                try:
                    if _mono - _periodic_last["mdm"] >= 600:  # every 6 hours, for connectors that are on; the services can answer slowly
                        _periodic_last["mdm"] = _mono
                        threading.Thread(target=_z9_mdm_connectors_mod.sync_due_connectors, args=(DATA_DIR,), daemon=True).start()
                except Exception as mdm_exc:
                    log(f"MDM sync error: {mdm_exc}")
                try:
                    if _mono - _periodic_last["m365"] >= 600:  # Microsoft 365 and the antivirus services, each once an hour
                        _periodic_last["m365"] = _mono
                        if _modules_cfg.is_module_enabled(DATA_DIR, "integrations"):
                            threading.Thread(target=_m365_edr.read_due, args=(DATA_DIR, _alerts.notify), daemon=True).start()
                except Exception as m365_exc:
                    log(f"Microsoft 365 and antivirus services: {m365_exc}")
                try:
                    if _mono - _periodic_last["cve"] >= 600:  # scheduled public CVE & distro security feed sync (default every 24h)
                        _periodic_last["cve"] = _mono
                        threading.Thread(target=_app_vulnerabilities.sync_cve_feeds_if_due, args=(DATA_DIR,), kwargs={"settings": _read_settings_under_lock()}, daemon=True).start()
                except Exception as cve_exc:
                    log(f"CVE feed sync error: {cve_exc}")
                try:
                    if _mono - _periodic_last["domains"] >= 600 and not _tracker_busy.locked():  # the servers can answer slowly: not in this loop
                        _periodic_last["domains"] = _mono
                        threading.Thread(target=_check_due_domains_certs, daemon=True).start()
                except Exception as dom_exc:
                    log(f"Domain and certificate check error: {dom_exc}")
                try:
                    run_due_canary_checks()
                except Exception as can_exc:
                    log(f"Ransomware canary check error: {can_exc}")
                try:
                    import z9_rmm_endpoint_checks
                    if mods["rmm"]:
                        z9_rmm_endpoint_checks.run_due_checks(DATA_DIR)
                except Exception as chk_exc:
                    log(f"Endpoint check error: {chk_exc}")
                # Phase 30.1: Active Custom Probes (SNMP OID / TCP / HTTP), Scheduled Config Compliance, Auto Patch Approval
                try:
                    _custom_probes.poll_probes_if_due(DATA_DIR)
                except Exception as prb_exc:
                    log(f"Custom probe poll error: {prb_exc}")
                try:
                    _config_rules.run_scheduled_config_compliance(DATA_DIR, topology=load_topology(), alert_fn=_alerts.notify)
                    if mods["rmm"] and mods["patching"] and _mono - _periodic_last["patch"] >= 900:
                        _periodic_last["patch"] = _mono
                        _patch_approval.run_auto_patch_approval(DATA_DIR, scheduled=True)
                except Exception as eops_exc:
                    log(f"Enterprise ops scheduler error: {eops_exc}")
                try:
                    if mods["rmm"] and _mono - _periodic_last["laps"] >= 3600:
                        _periodic_last["laps"] = _mono
                        _laps.rotate_due_laps_passwords(DATA_DIR)
                except Exception as laps_exc:
                    log(f"LAPS auto-rotate error: {laps_exc}")
                # Rack environment sensors: polled only from the button before.
                global _rack_env_last_poll
                if _modules_cfg.is_module_enabled(DATA_DIR, "rack_ipam") and time.time() - _rack_env_last_poll >= 300:
                    _rack_env_last_poll = time.time()
                    try:
                        if get_rack_env_sensors(DATA_DIR).get("sensors"):
                            with _settings_lock:
                                cur_env = _read_settings_file()
                            poll_rack_env_sensors(DATA_DIR, cur_env, _alerts.notify)
                    except Exception as exc_env:
                        log(f"Rack sensor poll failed: {exc_env}")
                try:
                    poll_vendors_if_due(DATA_DIR, _saved_settings())
                except Exception as exc_vnd:
                    log(f"Saved integrations poll failed: {exc_vnd}")
                try:
                    z9_smart_plug_meters.maybe_poll_smart_plugs(DATA_DIR)
                except Exception as exc_spm:
                    log(f"Smart plug meter poll failed: {exc_spm}")
                try:
                    import z9_git_library as _git_lib_mod
                    _git_lib_mod.maybe_sync_due_git_repos(DATA_DIR, _update_settings_and_apply, log=log)
                except Exception as exc_gl:
                    log(f"Scheduled Git library sync failed: {exc_gl}")
                try:
                    _z9_power_schedule_mod.maybe_tick_power_schedules(DATA_DIR, load_topology)
                except Exception as exc_ps:
                    log(f"Off-hours power schedule tick failed: {exc_ps}")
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
                        polls = _nokia_client_mod.NokiaSwitchClient(_nokia_client_mod.config_from(nk)).fetch_sros_services()
                        changed = _nokia_client_mod.record_sros(DATA_DIR, cur_nk, polls, log)
                        if changed:
                            log(f"Nokia SR OS poll: {changed} state change(s)")
                except Exception as exc_nk:
                    log(f"Nokia SR OS poll failed: {exc_nk}")
                cur_sh = _saved_settings()
                try:
                    if cur_sh.get("v49PresenceMembers") and _modules_cfg.is_module_enabled(DATA_DIR, "iot"):
                        get_presence_dashboard(cur_sh, topo, DATA_DIR)
                    if _modules_cfg.is_module_enabled(DATA_DIR, "psa_billing"):
                        _alert_followup.resolve_recovered(DATA_DIR, cur_sh, topo)
                        _itglue.run_due_itglue_sync(cur_sh, topo, DATA_DIR, _update_settings_under_lock, log)
                except Exception as exc_bg:
                    log(f"Presence / helpdesk tick failed: {exc_bg}")
                try:
                    if _modules_cfg.is_module_enabled(DATA_DIR, "psa_billing"):
                        _z9_msp_billing_mod.keep_billing_month(DATA_DIR, topo)
                except Exception as exc_bill:
                    log(f"Saving this month's bill failed: {exc_bill}")
                # Self-healing rules: "if <device> offline > N min -> action"
                for rid in due_self_heal_rules(cur_sh, topo) if mods["flows"] else []:
                    try:
                        res_sh = execute_self_heal_rule(cur_sh, topo, DATA_DIR, rid)
                        if res_sh.get("skipped"):  # locked in the war room: try again later, without the cooldown
                            if res_sh.get("first"):
                                log(f"Self-healing rule {rid}: {res_sh.get('message')}")
                            continue
                        log(f"Self-healing rule {rid} fired: {res_sh.get('message')}")
                    except Exception as exc_sh:
                        log(f"Self-healing rule {rid} failed: {exc_sh}")
                    with _settings_lock:  # store lastRun (also after a failure, so the cooldown applies)
                        fresh = _read_settings_for_change()
                        stamp = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
                        for r_sh in (fresh.get("v40SelfHeal") or []):
                            if isinstance(r_sh, dict) and str(r_sh.get("id")) == rid:
                                r_sh["lastRun"] = stamp
                        _write_settings_file(fresh)
            except Exception as exc:
                log(f"Scheduled WoL/RMM tick error: {exc}")

    threading.Thread(target=_v24_wol_scheduler_loop, daemon=True).start()
    try:  # ACME DNS-01 auto-renew: twice a day, only while the DNS Zones module is on
        import z9_dns_certificates as _dc_auto
        import z9_modules as _mods_auto
        _dc_auto.start_auto_renew_loop(DATA_DIR, _stop_event, lambda: _mods_auto.is_module_enabled(DATA_DIR, "dns_zones"),
                                       log=log, notify_fn=_alerts.notify)
    except Exception as exc:
        log(f"ACME auto-renew not started: {exc}")
    try:  # Scheduled DNSBL blocklist audit: runs at user-selected interval when audit module is on
        import z9_modules as _mods_dnsbl
        _z9_dnsbl_audit_mod.start_dnsbl_scheduler(
            DATA_DIR,
            _stop_event,
            enabled=lambda: _mods_dnsbl.is_module_enabled(DATA_DIR, "audit"),
            settings_getter=_read_settings_file,
            notify_fn=_alerts.notify,
            log=log,
        )
    except Exception as exc:
        log(f"DNSBL scheduler not started: {exc}")
    try:  # Scheduled port-exposure drift audit: runs at user-selected interval when audit module is on
        import z9_modules as _mods_pe
        _z9_port_exposure_mod.start_port_exposure_scheduler(
            DATA_DIR,
            _stop_event,
            load_topology,
            enabled=lambda: _mods_pe.is_module_enabled(DATA_DIR, "audit"),
            settings_getter=_read_settings_file,
            notify_fn=_alerts.notify,
            log=log,
        )
    except Exception as exc:
        log(f"Port exposure scheduler not started: {exc}")
    try:  # Broadcast and multicast counters of the switches, when switched on in Audit
        import z9_modules as _mods_st
        _z9_storm_watch_mod.start_storm_watch(DATA_DIR, _stop_event, load_topology, _snmp_cfg, notify_fn=_alerts.notify, log=log,
                                              enabled=lambda: _mods_st.is_module_enabled(DATA_DIR, "audit"))
    except Exception as exc:
        log(f"Packet storm watch not started: {exc}")
    try:  # SNMP trap receiver: start again if it was running before the restart
        from z9_snmp_trap_receiver import autostart_snmp_trap_listener
        _tr = autostart_snmp_trap_listener(DATA_DIR, _read_settings_file, load_topology)
        if _tr.get("running"):
            log(f"SNMP trap receiver listening on UDP {_tr.get('port')}")
        elif _tr.get("error"):
            log(f"SNMP trap receiver: {_tr.get('error')}")
    except Exception as exc_tr:
        log(f"SNMP trap receiver autostart failed: {exc_tr}")
    try:  # syslog receiver: the same
        _sy = _syslog_traps_mod.autostart_syslog_trap_listeners(DATA_DIR, _read_settings_file, load_topology)
        if _sy.get("running") or _sy.get("lastError"):
            log(f"Syslog receiver: {_sy.get('lastError') or 'listening on UDP ' + str(_sy.get('syslogPort'))}")
    except Exception as exc_sy:
        log(f"Syslog receiver autostart failed: {exc_sy}")
    try:  # canary port trap: open it again if it was armed before the restart
        _can = _canary_ports_mod.autostart_canary(DATA_DIR, Path(TOPOLOGY_PATH), _alerts.notify)
        if _can.get("running"):
            log(f"Canary port trap listening on TCP {', '.join(map(str, _can['boundPorts']))}")
        if _can.get("failedPorts"):
            log(f"Canary port trap could not open TCP {', '.join(map(str, _can['failedPorts']))}")
    except Exception as exc_can:
        log(f"Canary port trap autostart failed: {exc_can}")
    _alerts.resume()  # the alerts that waited when the server stopped
    try:
        from z9_rmm_saved_secrets import encrypt_saved_secrets
        encrypt_saved_secrets(DATA_DIR, log=log)
    except Exception as exc_sec:
        log(f"Encrypting the secrets saved earlier failed: {exc_sec}")
    configure_retry_queue(DATA_DIR / "alert_routing_retry_queue.json", settings_getter=_saved_settings, logger=log)
    _watchdogs_mod.start_watchdog_checks(DATA_DIR, _stop_event, _alerts.notify, log)
    _linked_sites_mod.start_federation_polling(DATA_DIR, _stop_event, log)
    _shutdown_seq.start_ups_watch(DATA_DIR, _stop_event, _alerts.notify, log)
    start_guest_wifi_scheduler(DATA_DIR, _read_settings_file)
    start_cloud_backup_scheduler(DATA_DIR, _stop_event, _alerts.notify, log)
    start_config_backup_scheduler(DATA_DIR, _stop_event, _alerts.notify, log)
    _multi_wan.start_wan_watch(DATA_DIR, _stop_event, _read_settings_file, _update_settings_under_lock, _alerts.notify, log)
    _wan_speedtest.start_speedtest_scheduler(DATA_DIR, _stop_event, log=log, settings=_read_settings_file)
    try:  # the NetFlow switch on the Infra card is saved; start the collector again after a restart
        _nf_res = _netflow_feature.restore_from_settings(DATA_DIR, _read_settings_file())
        if _nf_res is not None:
            log("NetFlow collector started from saved settings" if _nf_res["ok"] else f"NetFlow collector autostart failed: {_nf_res['error']}")
    except Exception as exc_nf:
        log(f"NetFlow collector autostart failed: {exc_nf}")
    try:  # one Tailscale key for the VPN overlay and VPN Mesh cards: move the overlay card's old copy once
        with _settings_lock:
            _vpn_saved = _read_settings_file()
            if _vpn_mesh.migrate_vpn_overlay_key(_vpn_saved):
                _write_settings_file(_vpn_saved)
                log("VPN overlay Tailscale key moved to the shared VPN Mesh settings")
    except Exception as exc_vpn:
        log(f"VPN overlay key move failed: {exc_vpn}")
    try:  # the runbook card's incidents (settings "v42Incidents") join the incident log once
        from z9_incident_log import migrate_runbook_incidents as _migrate_rb_inc
        with _settings_lock:
            _inc_saved = _read_settings_file()
            _inc_moved = _migrate_rb_inc(DATA_DIR, _inc_saved)
            if _inc_moved is not None:
                _write_settings_file(_inc_saved)
                log(f"Runbook card incidents moved to the incident log: {_inc_moved}")
    except Exception as exc_inc:
        log(f"Runbook incident move failed: {exc_inc}")
    try:  # tickets customers sent with a portal token join the ticket desk once
        from z9_portal_access import move_old_portal_tickets as _move_portal_tickets
        if _ptk_moved := _move_portal_tickets(DATA_DIR):
            log(f"Customer portal tickets moved to the ticket desk: {_ptk_moved}")
    except Exception as exc_ptk:
        log(f"Customer portal ticket move failed: {exc_ptk}")
    try:  # the Ops Advisor card's windows (settings "v40Maintenance") and the RMM agent's weekly windows join the one store
        import z9_maintenance as _mw_boot
        from z9_rmm_agent import migrate_agent_maintenance_windows as _migrate_agent_mw
        with _settings_lock:
            _mw_saved = _read_settings_file()
            _mw_moved = _mw_boot.migrate_ops_advisor_windows(DATA_DIR, _mw_saved)
            if _mw_moved is not None:
                _write_settings_file(_mw_saved)
                log(f"Ops Advisor maintenance windows moved to the maintenance store: {_mw_moved}")
        _ag_moved = _migrate_agent_mw(DATA_DIR)
        if _ag_moved is not None:
            log(f"RMM agent maintenance windows moved to the maintenance store: {_ag_moved}")
    except Exception as exc_mw:
        log(f"Maintenance window move failed: {exc_mw}")
    global _tls_manager
    _tls_manager = TlsServerManager(
        data_dir=DATA_DIR,
        handler_cls=Z9Handler,
        bind_host=bind_host,
        http_port=bind_port,
        log_fn=log,
    )
    _tls_manager.start_background_services()
    z9_store_app.start(DATA_DIR, bind_port, Z9Handler, _tls_manager)
    log(f"Z9 Control Center HTTP server listening on {listen_url('http', bind_host, bind_port)} (topology: {TOPOLOGY_PATH})")
    return server


def main() -> None:
    if "--break-glass" in sys.argv[1:]:
        res = _z9_break_glass_mod.issue_break_glass_token(DATA_DIR, ttl_minutes=_z9_break_glass_mod.ttl_from_args(sys.argv[1:]))
        print(f"Break-glass token (valid {res['ttl_minutes']} min, until {res['expires_at']}):")
        print(res["token"])
        print("Open the page of this server, choose the emergency code when it asks you to sign in, and enter it. It works once.")
        return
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
