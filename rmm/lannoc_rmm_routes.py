"""LAN NOC Modular HTTP Sub-Router for /api/v59/* and /api/v60/* (Phase 20.2).

Keeps serve_map.py lean by delegating Phase 19 (v59/v60) GET and POST endpoints
to this self-contained router. Returns True if the path was handled, else False.
"""
from __future__ import annotations

import urllib.parse
from http import HTTPStatus
from pathlib import Path
from typing import Any, Callable

from lannoc_rmm_agent import check_rmm_permission

from lannoc_rmm_features import (
    apply_usb_policy,
    deploy_catalog_app,
    evaluate_dhcp_and_arp_guard,
    get_last_dnsbl_audit,
    get_macos_posture_summary,
    get_netflow_top_talkers,
    get_probe_vs_agent_guide,
    get_snmp_traps_status,
    get_usb_policy,
    ingest_netflow_records,
    ingest_server_agent_probe,
    list_config_snapshots,
    list_server_probe_discoveries,
    list_software_catalog,
    queue_config_read,
    queue_config_write,
    queue_file_download,
    queue_file_list,
    queue_file_upload,
    record_snmp_trap,
    record_usb_event,
    reveal_filevault_key,
    rollback_config_snapshot,
    run_dnsbl_and_domain_audit,
    run_vlan_and_unused_port_audit,
    save_custom_catalog_app,
    save_dhcp_arp_config,
    save_dnsbl_audit_config,
    set_agent_device_role,
    start_netflow_collector,
    start_snmp_trap_listener,
    stop_netflow_collector,
    stop_snmp_trap_listener,
    store_filevault_escrow,
    toggle_agent_probe_mode,
)
from lannoc_rmm_features import (
    approve_storm_port_isolation,
    ask_my_network,
    create_webauthn_challenge,
    delete_passkey,
    delete_runbook_wiki,
    diff_topology_snapshots,
    evaluate_packet_storm,
    generate_cable_qr_labels_html,
    get_customer_portal_data,
    get_floorplan_walls,
    get_mdm_config,
    get_mobile_push_config,
    get_stepup_policy,
    get_warranty_api_config,
    list_customer_portals,
    list_hardware_warranties,
    list_mdm_devices,
    list_packet_storm_events,
    list_runbook_wiki,
    list_topology_snapshots,
    lookup_hardware_warranty,
    register_passkey,
    run_port_exposure_audit,
    save_customer_portal,
    save_floorplan_walls,
    save_hardware_warranty,
    save_mdm_config,
    save_mobile_push_config,
    save_runbook_wiki,
    save_stepup_policy,
    save_topology_snapshot,
    save_warranty_api_config,
    send_mobile_push,
    submit_portal_ticket_hybrid,
    sync_mdm_devices,
)
from lannoc_msp import (
    delete_green_energy_schedule,
    export_airgap_audit_bundle,
    export_msp_billing_csv,
    get_home_view_config,
    get_integrations_status,
    get_msp_billing_rates,
    get_msp_billing_summary,
    get_msp_dashboard_summary,
    import_airgap_audit_bundle,
    list_green_energy_schedules,
    list_imported_airgap_sites,
    omni_search,
    run_green_energy_schedule,
    save_green_energy_schedule,
    save_home_view_config,
    save_msp_billing_rates,
)
from lannoc_telemetry import (
    calculate_subnet_cidr,
    export_dns_zone,
    find_stale_reserved_ips,
    get_app_patching_policy,
    get_bufferbloat_history,
    get_last_wan_traceroute,
    get_private_ca_status,
    init_private_ca,
    issue_internal_cert,
    list_pcap_captures,
    record_bufferbloat_sample,
    revoke_internal_cert,
    run_app_patching_dry_or_live,
    run_wan_traceroute,
    save_app_patching_policy,
    start_pcap_capture,
)
from lannoc_rmm_features import (
    compute_rack_thermal_power,
    delete_custom_dashboard,
    delete_golden_template,
    delete_mesh_peer,
    evaluate_alert_correlation,
    evaluate_golden_drift,
    get_alert_correlation_config,
    get_mesh_overlay,
    get_msp_expanded_summary,
    get_session_replay,
    list_custom_dashboards,
    list_golden_templates,
    list_rmm_merges,
    list_session_replays,
    merge_rmm_or_device_records,
    record_honeypot_hit,
    record_session_replay_event,
    remediate_golden_drift,
    save_alert_correlation_config,
    save_custom_dashboard,
    save_golden_template,
    save_honeypot_config,
    save_mesh_peer,
    save_msp_customer_contract,
    scan_finops_idle_resources,
    unmerge_rmm_record,
    apply_ha_sync_snapshot,
    build_warroom_postmortem,
    draft_or_explain_rmm_script,
    export_ha_sync_snapshot,
    get_ha_db_health,
    get_honeypot_config,
    list_honeypot_events,
)


def handle_v59_v60_get(
    handler: Any,
    path: str,
    qs: dict[str, list[str]],
    data_dir: Path,
    load_topology: Callable[[], dict[str, Any]],
) -> bool:
    if path == "/api/v59/probe-guide":
        handler._send_json(HTTPStatus.OK, get_probe_vs_agent_guide())
        return True
    if path in ("/api/v59/probe-discoveries", "/api/v59/config-snapshots", "/api/v59/usb/policy", "/api/v59/macos/posture"):
        gid = handler._rmm_group() if hasattr(handler, "_rmm_group") else "ugrp_admins"
        if not check_rmm_permission(data_dir, gid, "rmm_view"):
            handler._send_json(HTTPStatus.FORBIDDEN, {"ok": False, "error": "RMM view permission required"})
            return True
        aid_chk = str((qs.get("agent_id") or [""])[0]).strip()
        if aid_chk and hasattr(handler, "_rmm_agent_scope_refusal"):
            why = handler._rmm_agent_scope_refusal([aid_chk])
            if why:
                handler._send_json(HTTPStatus.FORBIDDEN, {"ok": False, "error": why})
                return True
    if path == "/api/v59/probe-discoveries":
        handler._send_json(HTTPStatus.OK, list_server_probe_discoveries(data_dir))
        return True
    if path == "/api/v59/config-snapshots":
        aid = str((qs.get("agent_id") or [""])[0]).strip()
        handler._send_json(HTTPStatus.OK, list_config_snapshots(data_dir, agent_id=aid))
        return True
    if path == "/api/v59/software-catalog":
        handler._send_json(HTTPStatus.OK, list_software_catalog(data_dir))
        return True
    if path == "/api/v59/usb/policy":
        aid = str((qs.get("agent_id") or [""])[0]).strip()
        res = get_usb_policy(data_dir, aid)
        handler._send_json(HTTPStatus.OK if res.get("ok") else HTTPStatus.BAD_REQUEST, res)
        return True
    if path == "/api/v59/macos/posture":
        handler._send_json(HTTPStatus.OK, get_macos_posture_summary(data_dir))
        return True
    if path == "/api/v59/dnsbl-audit":
        handler._send_json(HTTPStatus.OK, get_last_dnsbl_audit(data_dir))
        return True
    if path == "/api/v59/dhcp-arp":
        handler._send_json(HTTPStatus.OK, evaluate_dhcp_and_arp_guard(data_dir, load_topology()))
        return True
    if path == "/api/v59/traps":
        handler._send_json(HTTPStatus.OK, get_snmp_traps_status(data_dir))
        return True
    if path == "/api/v59/netflow/top-talkers":
        lim = int((qs.get("limit") or ["25"])[0] or 25)
        handler._send_json(HTTPStatus.OK, get_netflow_top_talkers(data_dir, limit=lim))
        return True
    if path == "/api/v59/vlan-audit":
        sd = int((qs.get("stale_days") or ["30"])[0] or 30)
        handler._send_json(HTTPStatus.OK, run_vlan_and_unused_port_audit(load_topology(), stale_days=sd))
        return True
    if path == "/api/v60/portals":
        handler._send_json(HTTPStatus.OK, list_customer_portals(data_dir))
        return True
    if path.startswith("/api/v60/portal/"):
        slug = urllib.parse.unquote(path[len("/api/v60/portal/"):]).strip("/")
        pw = str((qs.get("password") or [""])[0])
        res = get_customer_portal_data(data_dir, slug, password=pw)
        handler._send_json(HTTPStatus.OK if res.get("ok") else HTTPStatus.FORBIDDEN, res)
        return True
    if path == "/api/v60/stepup/policy":
        handler._send_json(HTTPStatus.OK, get_stepup_policy(data_dir))
        return True
    if path == "/api/v60/stepup/challenge":
        handler._send_json(HTTPStatus.OK, create_webauthn_challenge("create"))
        return True
    if path == "/api/v60/warranties":
        handler._send_json(HTTPStatus.OK, list_hardware_warranties(data_dir))
        return True
    if path == "/api/v60/warranties/config":
        handler._send_json(HTTPStatus.OK, {"ok": True, "config": get_warranty_api_config(data_dir, redact=True)})
        return True
    if path == "/api/v60/wiki":
        handler._send_json(HTTPStatus.OK, list_runbook_wiki(
            data_dir,
            query=str((qs.get("q") or [""])[0]),
            customer_id=str((qs.get("customer_id") or [""])[0]),
            device_id=str((qs.get("device_id") or [""])[0]),
        ))
        return True
    if path == "/api/v60/timemachine/snapshots":
        handler._send_json(HTTPStatus.OK, list_topology_snapshots(data_dir))
        return True
    if path == "/api/v60/timemachine/diff":
        fid = str((qs.get("from") or [""])[0])
        tid = str((qs.get("to") or [""])[0])
        res = diff_topology_snapshots(data_dir, fid, tid)
        handler._send_json(HTTPStatus.OK if res.get("ok") else HTTPStatus.BAD_REQUEST, res)
        return True
    if path == "/api/v60/cable-qr-labels":
        base_u = f"http://{handler.headers.get('Host') or 'localhost:8080'}"
        raw_html = generate_cable_qr_labels_html(load_topology(), base_url=base_u).encode("utf-8")
        handler.send_response(HTTPStatus.OK)
        handler.send_header("Content-Type", "text/html; charset=utf-8")
        handler.send_header("Content-Length", str(len(raw_html)))
        handler.end_headers()
        handler.wfile.write(raw_html)
        return True
    if path == "/api/v60/walls":
        fk = str((qs.get("floor") or [""])[0])
        handler._send_json(HTTPStatus.OK, get_floorplan_walls(data_dir, floor_key=fk))
        return True
    if path == "/api/v60/ask":
        q = str((qs.get("q") or [""])[0])
        handler._send_json(HTTPStatus.OK, ask_my_network(data_dir, load_topology(), q))
        return True
    if path == "/api/v60/mobile-push/config":
        handler._send_json(HTTPStatus.OK, {"ok": True, "config": get_mobile_push_config(data_dir, redact=True)})
        return True
    if path == "/api/v60/packet-storm/events":
        handler._send_json(HTTPStatus.OK, list_packet_storm_events(data_dir))
        return True
    if path == "/api/v60/mdm/devices":
        handler._send_json(HTTPStatus.OK, list_mdm_devices(data_dir))
        return True
    # --- Phase 20 (v61) GET Routes ---
    if path == "/api/v61/omni-search":
        q = str((qs.get("q") or [""])[0])
        lim = int((qs.get("limit") or ["8"])[0] or 8)
        handler._send_json(HTTPStatus.OK, omni_search(data_dir, load_topology(), q, limit_per_group=max(1, min(25, lim))))
        return True
    if path == "/api/v61/msp-dashboard":
        handler._send_json(HTTPStatus.OK, get_msp_dashboard_summary(data_dir, load_topology()))
        return True
    if path == "/api/v61/home-view":
        handler._send_json(HTTPStatus.OK, {"ok": True, **get_home_view_config(data_dir)})
        return True
    if path == "/api/v61/integrations/status":
        handler._send_json(HTTPStatus.OK, get_integrations_status(data_dir, load_topology()))
        return True
    if path == "/api/v61/msp-billing/summary":
        month = str((qs.get("month") or [""])[0])
        handler._send_json(HTTPStatus.OK, get_msp_billing_summary(data_dir, load_topology(), month=month))
        return True
    if path == "/api/v61/msp-billing/rates":
        handler._send_json(HTTPStatus.OK, {"ok": True, **get_msp_billing_rates(data_dir)})
        return True
    if path == "/api/v61/msp-billing/export.csv":
        month = str((qs.get("month") or [""])[0])
        raw_csv = export_msp_billing_csv(data_dir, load_topology(), month=month).encode("utf-8")
        handler.send_response(HTTPStatus.OK)
        handler.send_header("Content-Type", "text/csv; charset=utf-8")
        handler.send_header("Content-Disposition", f'attachment; filename="lannoc-msp-billing-{month or "current"}.csv"')
        handler.send_header("Content-Length", str(len(raw_csv)))
        handler.end_headers()
        handler.wfile.write(raw_csv)
        return True
    if path == "/api/v61/green-energy/schedules":
        handler._send_json(HTTPStatus.OK, list_green_energy_schedules(data_dir))
        return True
    if path == "/api/v61/airgap/sites":
        handler._send_json(HTTPStatus.OK, list_imported_airgap_sites(data_dir))
        return True
    if path == "/api/v61/airgap/export-audit":
        tag = str((qs.get("site_tag") or ["airgap-site"])[0])
        handler._send_json(HTTPStatus.OK, export_airgap_audit_bundle(data_dir, load_topology(), site_tag=tag))
        return True
    # --- Phase 20 (v62) GET Routes ---
    if path == "/api/v62/pcap/list":
        handler._send_json(HTTPStatus.OK, list_pcap_captures(data_dir))
        return True
    if path == "/api/v62/ca/status":
        handler._send_json(HTTPStatus.OK, get_private_ca_status(data_dir))
        return True
    if path == "/api/v62/app-patching/policy":
        handler._send_json(HTTPStatus.OK, get_app_patching_policy(data_dir))
        return True
    if path == "/api/v62/wan-trace/last":
        handler._send_json(HTTPStatus.OK, get_last_wan_traceroute(data_dir))
        return True
    if path == "/api/v62/bufferbloat/history":
        handler._send_json(HTTPStatus.OK, get_bufferbloat_history(data_dir))
        return True
    if path == "/api/v62/ipam/calc":
        cidr = str((qs.get("cidr") or ["192.168.1.0/24"])[0])
        sp_raw = str((qs.get("split") or [""])[0]).strip()
        sp = int(sp_raw) if sp_raw.isdigit() else None
        res = calculate_subnet_cidr(cidr, split_prefix=sp)
        handler._send_json(HTTPStatus.OK if res.get("ok") else HTTPStatus.BAD_REQUEST, res)
        return True
    if path == "/api/v62/ipam/stale":
        sd = int((qs.get("days") or ["60"])[0] or 60)
        handler._send_json(HTTPStatus.OK, find_stale_reserved_ips(load_topology(), stale_days=sd))
        return True
    if path == "/api/v62/ipam/export-dns":
        fmt = str((qs.get("format") or ["bind"])[0])
        dom = str((qs.get("domain") or ["lan.local"])[0])
        ns = str((qs.get("ns") or [""])[0])[:64]
        txt, ctype = export_dns_zone(load_topology(), fmt=fmt, domain=dom, ns_host=ns)
        raw = txt.encode("utf-8")
        handler.send_response(HTTPStatus.OK)
        handler.send_header("Content-Type", ctype)
        handler.send_header("Content-Length", str(len(raw)))
        handler.end_headers()
        handler.wfile.write(raw)
        return True
    # --- Phase 20 (v63) GET Routes (20.16–20.28) ---
    if path == "/api/v63/replays":
        handler._send_json(HTTPStatus.OK, list_session_replays(data_dir))
        return True
    if path.startswith("/api/v63/replays/"):
        sid = urllib.parse.unquote(path.split("/api/v63/replays/", 1)[1])
        res = get_session_replay(data_dir, sid)
        handler._send_json(HTTPStatus.OK if res.get("ok") else HTTPStatus.NOT_FOUND, res)
        return True
    if path == "/api/v63/golden-templates":
        handler._send_json(HTTPStatus.OK, list_golden_templates(data_dir))
        return True
    if path == "/api/v63/golden-templates/drift":
        tid = str((qs.get("id") or [""])[0])
        res = evaluate_golden_drift(data_dir, tid)
        handler._send_json(HTTPStatus.OK if res.get("ok") else HTTPStatus.BAD_REQUEST, res)
        return True
    if path == "/api/v63/finops/radar":
        thr = float((qs.get("cpu_pct") or ["2.0"])[0] or 2.0)
        days = int((qs.get("days") or ["14"])[0] or 14)
        handler._send_json(HTTPStatus.OK, scan_finops_idle_resources(data_dir, cpu_threshold_pct=thr, idle_days=days))
        return True
    if path == "/api/v63/rack/thermal-power":
        rid = str((qs.get("rack_id") or [""])[0])
        volts = float((qs.get("voltage") or ["230"])[0] or 230)
        amps = float((qs.get("circuit_amps") or ["16"])[0] or 16)
        handler._send_json(HTTPStatus.OK, compute_rack_thermal_power(data_dir, rack_id=rid, voltage=volts, circuit_amps=amps))
        return True
    if path == "/api/v63/mesh/overlay":
        handler._send_json(HTTPStatus.OK, get_mesh_overlay(data_dir))
        return True
    if path == "/api/v63/dashboards":
        handler._send_json(HTTPStatus.OK, list_custom_dashboards(data_dir))
        return True
    if path == "/api/v63/alert-correlation/config":
        handler._send_json(HTTPStatus.OK, get_alert_correlation_config(data_dir))
        return True
    if path == "/api/v63/alert-correlation/evaluate":
        handler._send_json(HTTPStatus.OK, evaluate_alert_correlation(data_dir))
        return True
    if path == "/api/v63/rmm/merges":
        handler._send_json(HTTPStatus.OK, list_rmm_merges(data_dir))
        return True
    if path == "/api/v63/msp/expanded":
        handler._send_json(HTTPStatus.OK, get_msp_expanded_summary(data_dir))
        return True
    if path == "/api/v63/ha/db-health":
        handler._send_json(HTTPStatus.OK, get_ha_db_health(data_dir))
        return True
    if path == "/api/v63/ha/sync-snapshot":
        handler._send_json(HTTPStatus.OK, export_ha_sync_snapshot(data_dir))
        return True
    if path == "/api/v63/honeypot/config":
        handler._send_json(HTTPStatus.OK, get_honeypot_config(data_dir))
        return True
    if path == "/api/v63/honeypot/events":
        handler._send_json(HTTPStatus.OK, list_honeypot_events(data_dir))
        return True
    if path == "/api/v63/warroom/postmortem":
        fmt = str((qs.get("format") or ["md"])[0])
        txt, ctype = build_warroom_postmortem(data_dir, fmt=fmt)
        raw = txt.encode("utf-8")
        handler.send_response(HTTPStatus.OK)
        handler.send_header("Content-Type", ctype)
        if fmt.lower() != "html":
            handler.send_header("Content-Disposition", 'attachment; filename="lannoc-incident-postmortem.md"')
        handler.send_header("Content-Length", str(len(raw)))
        handler.end_headers()
        handler.wfile.write(raw)
        return True
    return False


def handle_v59_v60_post(
    handler: Any,
    path: str,
    data_dir: Path,
    load_topology: Callable[[], dict[str, Any]],
    read_settings_fn: Callable[[], dict[str, Any]],
) -> bool:
    if not (path.startswith("/api/v59/") or path.startswith("/api/v60/") or path.startswith("/api/v61/") or path.startswith("/api/v62/") or path.startswith("/api/v63/")):
        return False
    if path.startswith("/api/v59/checkmk/"):
        return False
    try:
        allow_empty = path in ("/api/v59/dnsbl-audit/run", "/api/v59/dhcp-arp/evaluate", "/api/v59/traps/test", "/api/v60/port-exposure/run", "/api/v60/timemachine/snapshot", "/api/v60/mobile-push/test")
        body = handler._read_json_body(allow_empty=allow_empty) or {}

        # Enforce RMM RBAC & customer-scope isolation on v59 Deep Control & v63 RMM merge routes
        _v59_perm_map = {
            "/api/v59/agent-probe/toggle": "rmm_agent_admin",
            "/api/v59/files/list": "rmm_remote_exec",
            "/api/v59/files/download": "rmm_remote_exec",
            "/api/v59/files/upload": "rmm_remote_exec",
            "/api/v59/config/read": "rmm_remote_exec",
            "/api/v59/config/write": "rmm_agent_admin",
            "/api/v59/config/rollback": "rmm_agent_admin",
            "/api/v59/software/save": "rmm_agent_admin",
            "/api/v59/software/deploy": "rmm_updates",
            "/api/v59/agent/role": "rmm_agent_admin",
            "/api/v59/usb/policy": "rmm_agent_admin",
            "/api/v59/macos/filevault/escrow": "rmm_agent_admin",
            "/api/v59/macos/filevault/reveal": "rmm_agent_admin",
            "/api/v63/rmm/merge": "rmm_agent_admin",
            "/api/v63/rmm/unmerge": "rmm_agent_admin",
        }
        if path in _v59_perm_map:
            gid = handler._rmm_group() if hasattr(handler, "_rmm_group") else "ugrp_admins"
            if not check_rmm_permission(data_dir, gid, _v59_perm_map[path]):
                handler._send_json(HTTPStatus.FORBIDDEN, {"ok": False, "error": f"RMM permission '{_v59_perm_map[path]}' required"})
                return True
            if hasattr(handler, "_rmm_agent_scope_refusal"):
                target_ids = [
                    x for x in (
                        [body.get("agent_id"), body.get("primary_agent_id"), body.get("duplicate_agent_id")]
                        + (body.get("agent_ids") if isinstance(body.get("agent_ids"), list) else [])
                    ) if isinstance(x, str) and x.strip()
                ]
                if target_ids:
                    why = handler._rmm_agent_scope_refusal(target_ids)
                    if why:
                        handler._send_json(HTTPStatus.FORBIDDEN, {"ok": False, "error": why})
                        return True

        if path == "/api/v59/agent-probe/toggle":
            res = toggle_agent_probe_mode(data_dir, str(body.get("agent_id") or ""), bool(body.get("enabled")), subnet_cidr=str(body.get("subnet_cidr") or ""))
        elif path == "/api/v59/agent-probe/ingest":
            res = ingest_server_agent_probe(data_dir, str(body.get("agent_id") or ""), body.get("hosts") or [])
        elif path == "/api/v59/files/list":
            res = queue_file_list(data_dir, str(body.get("agent_id") or ""), str(body.get("path") or "/"))
        elif path == "/api/v59/files/download":
            res = queue_file_download(data_dir, str(body.get("agent_id") or ""), str(body.get("path") or ""))
        elif path == "/api/v59/files/upload":
            res = queue_file_upload(data_dir, str(body.get("agent_id") or ""), str(body.get("dest_path") or ""), str(body.get("content_b64") or ""))
        elif path == "/api/v59/config/read":
            res = queue_config_read(data_dir, str(body.get("agent_id") or ""), str(body.get("target_kind") or ""), str(body.get("key_or_path") or ""), str(body.get("value_name") or ""))
        elif path == "/api/v59/config/write":
            res = queue_config_write(data_dir, str(body.get("agent_id") or ""), str(body.get("target_kind") or ""), str(body.get("key_or_path") or ""), str(body.get("value_name") or ""), str(body.get("new_value") or ""), str(body.get("old_value") or ""))
        elif path == "/api/v59/config/rollback":
            res = rollback_config_snapshot(data_dir, str(body.get("snapshot_id") or ""))
        elif path == "/api/v59/software/save":
            res = save_custom_catalog_app(data_dir, body)
        elif path == "/api/v59/software/deploy":
            res = deploy_catalog_app(
                data_dir,
                str(body.get("app_id") or ""),
                action=str(body.get("action") or "install"),
                agent_ids=body.get("agent_ids") if isinstance(body.get("agent_ids"), list) else None,
                group_id=str(body.get("group_id") or ""),
                customer_id=str(body.get("customer_id") or ""),
                custom_pkg=str(body.get("custom_pkg") or ""),
                pkg_manager=str(body.get("pkg_manager") or ""),
                os_filter=str(body.get("os_filter") or ""),
                role_filter=str(body.get("role_filter") or ""),
            )
        elif path == "/api/v59/agent/role":
            res = set_agent_device_role(data_dir, str(body.get("agent_id") or ""), str(body.get("role") or "auto"), locked=bool(body.get("locked", True)))
        elif path == "/api/v59/usb/policy":
            res = apply_usb_policy(data_dir, str(body.get("agent_id") or ""), str(body.get("action") or ""), confirm_hid_lockout=bool(body.get("confirm_hid_lockout")))
        elif path == "/api/v59/usb/event":
            res = record_usb_event(data_dir, str(body.get("agent_id") or ""), body)
        elif path == "/api/v59/macos/filevault/escrow":
            res = store_filevault_escrow(data_dir, str(body.get("agent_id") or ""), recovery_key=str(body.get("recovery_key") or ""), filevault_enabled=bool(body.get("filevault_enabled", True)), sip_enabled=bool(body.get("sip_enabled", True)), gatekeeper_enabled=bool(body.get("gatekeeper_enabled", True)), firewall_enabled=bool(body.get("firewall_enabled", True)), mdm_enrolled=bool(body.get("mdm_enrolled", False)), mdm_vendor=str(body.get("mdm_vendor") or ""))
        elif path == "/api/v59/macos/filevault/reveal":
            res = reveal_filevault_key(data_dir, str(body.get("agent_id") or ""), reason=str(body.get("reason") or ""))
        elif path == "/api/v59/dnsbl-audit/config":
            res = save_dnsbl_audit_config(data_dir, body)
        elif path == "/api/v59/dnsbl-audit/run":
            res = run_dnsbl_and_domain_audit(data_dir, extra_targets=body.get("targets") if isinstance(body.get("targets"), list) else None, public_ip=str(body.get("public_ip") or ""), asn_info=str(body.get("asn_info") or ""))
        elif path == "/api/v59/dhcp-arp/config":
            res = save_dhcp_arp_config(data_dir, body)
        elif path == "/api/v59/dhcp-arp/evaluate":
            res = evaluate_dhcp_and_arp_guard(data_dir, load_topology(), observed_dhcp_servers=body.get("observed_dhcp_servers") if isinstance(body.get("observed_dhcp_servers"), list) else None)
        elif path == "/api/v59/traps/control":
            res = start_snmp_trap_listener(data_dir, port=int(body.get("port") or 1162), settings_loader=read_settings_fn, topo_loader=load_topology) if str(body.get("action") or "").lower() == "start" else stop_snmp_trap_listener(data_dir)
        elif path == "/api/v59/traps/test":
            res = record_snmp_trap(data_dir, str(body.get("source_ip") or "192.168.0.1"), str(body.get("oid") or "1.3.6.1.6.3.1.1.5.3"), str(body.get("summary") or "linkDown test trap"), severity=str(body.get("severity") or "warn"), trigger_flows=True, saved=read_settings_fn(), topology=load_topology())
        elif path == "/api/v59/netflow/control":
            res = start_netflow_collector(data_dir, port=int(body.get("port") or 2055)) if str(body.get("action") or "").lower() == "start" else stop_netflow_collector()
        elif path == "/api/v59/netflow/ingest":
            res = ingest_netflow_records(data_dir, body.get("records") or [])
        elif path == "/api/v60/portals/save":
            res = save_customer_portal(data_dir, body)
        elif path.startswith("/api/v60/portal/") and path.endswith("/ticket"):
            slug = urllib.parse.unquote(path[len("/api/v60/portal/"):-len("/ticket")]).strip("/")
            res = submit_portal_ticket_hybrid(data_dir, read_settings_fn(), slug, body)
        elif path == "/api/v60/stepup/policy":
            res = save_stepup_policy(data_dir, body)
        elif path == "/api/v60/stepup/passkeys/register":
            res = register_passkey(
                data_dir,
                str(body.get("label") or "Passkey"),
                str(body.get("attestation_object") or ""),
                str(body.get("client_data_json") or ""),
                str(body.get("credential_id") or ""),
                # The RP ID is this server's host name as the browser reached it, never a value from the body.
                rp_id=str(urllib.parse.urlsplit("//" + str(handler.headers.get("Host") or "").strip()).hostname or ""),
            )
        elif path == "/api/v60/stepup/passkeys/delete":
            res = delete_passkey(data_dir, str(body.get("id") or ""))
        elif path == "/api/v60/warranties/config":
            res = save_warranty_api_config(data_dir, body)
        elif path == "/api/v60/warranties/save":
            res = save_hardware_warranty(data_dir, body)
            if isinstance(res, dict) and res.get("ok") and body.get("device_id"):
                from lannoc_rmm_agent import sync_agent_warranty
                sync_agent_warranty(data_dir, str(body.get("device_id") or ""), res.get("item") or {})
        elif path == "/api/v60/warranties/lookup":
            res = lookup_hardware_warranty(
                data_dir,
                str(body.get("vendor") or "auto"),
                str(body.get("serial") or ""),
                device_id=str(body.get("device_id") or ""),
                hostname=str(body.get("hostname") or ""),
                api_key=str(body.get("api_key") or ""),
                manufacturer=str(body.get("manufacturer") or ""),
            )
            if isinstance(res, dict) and res.get("ok") and body.get("device_id"):
                from lannoc_rmm_agent import sync_agent_warranty
                sync_agent_warranty(data_dir, str(body.get("device_id") or ""), res.get("item") or {})
        elif path == "/api/v60/wiki/save":
            res = save_runbook_wiki(data_dir, body)
        elif path == "/api/v60/wiki/delete":
            res = delete_runbook_wiki(data_dir, str(body.get("id") or ""))
        elif path == "/api/v60/port-exposure/run":
            targets = body.get("targets") if isinstance(body.get("targets"), list) else []
            if not targets:
                for n in (load_topology().get("nodes") or [])[:16]:
                    ip = str(n.get("ip") or (n.get("ips")[0] if isinstance(n.get("ips"), list) and n["ips"] else "") or "")
                    if ip:
                        targets.append({"ip": ip, "label": n.get("label") or ip})
            res = run_port_exposure_audit(data_dir, targets)
        elif path == "/api/v60/timemachine/snapshot":
            res = save_topology_snapshot(data_dir, load_topology(), label=str(body.get("label") or ""))
        elif path == "/api/v60/walls/save":
            res = save_floorplan_walls(data_dir, str(body.get("floor_key") or "default"), body.get("walls") or [])
        elif path == "/api/v60/mobile-push/config":
            res = save_mobile_push_config(data_dir, body)
        elif path == "/api/v60/mobile-push/test":
            res = send_mobile_push(data_dir, str(body.get("title") or "LAN NOC Push Test"), str(body.get("message") or "Mobile push pipeline OK!"))
        elif path == "/api/v60/packet-storm/evaluate":
            res = evaluate_packet_storm(data_dir, str(body.get("device_id") or "switch"), str(body.get("interface") or "eth0"), int(body.get("bcast_pkts") or 0), int(body.get("mcast_pkts") or 0), int(body.get("err_pkts") or 0), threshold_pps=float(body.get("threshold_pps") or 1000.0))
        elif path == "/api/v60/packet-storm/approve":
            res = approve_storm_port_isolation(data_dir, str(body.get("storm_id") or ""))
        elif path == "/api/v60/mdm/config":
            res = save_mdm_config(data_dir, body)
        elif path == "/api/v60/mdm/sync":
            res = sync_mdm_devices(data_dir, str(body.get("provider") or "intune"))
        elif path == "/api/v61/home-view":
            res = save_home_view_config(data_dir, body)
        elif path == "/api/v61/msp-billing/rates":
            res = save_msp_billing_rates(data_dir, body)
        elif path == "/api/v61/green-energy/save":
            res = save_green_energy_schedule(data_dir, body)
        elif path == "/api/v61/green-energy/delete":
            res = delete_green_energy_schedule(data_dir, str(body.get("id") or ""))
        elif path == "/api/v61/green-energy/run":
            res = run_green_energy_schedule(data_dir, str(body.get("id") or ""), action=str(body.get("action") or "wake"), dry_run=bool(body.get("dry_run", True)))
        elif path == "/api/v61/airgap/import-audit":
            res = import_airgap_audit_bundle(data_dir, body)
        elif path == "/api/v62/pcap/start":
            res = start_pcap_capture(
                data_dir,
                str(body.get("agent_id") or ""),
                interface=str(body.get("interface") or "any"),
                bpf_filter=str(body.get("bpf_filter") or ""),
                duration_sec=int(body.get("duration_sec") or 20),
                max_mb=int(body.get("max_mb") or 10),
                os_hint=str(body.get("os") or "linux"),
            )
        elif path == "/api/v62/ca/init":
            res = init_private_ca(data_dir, root_cn=str(body.get("root_cn") or "LAN NOC Internal Root CA"), valid_days=int(body.get("valid_days") or 3650))
        elif path == "/api/v62/ca/issue":
            res = issue_internal_cert(data_dir, str(body.get("common_name") or ""), sans=body.get("sans"), device_label=str(body.get("device_label") or ""), valid_days=int(body.get("valid_days") or 397))
        elif path == "/api/v62/ca/revoke":
            res = revoke_internal_cert(data_dir, str(body.get("cert_id") or ""))
        elif path == "/api/v62/app-patching/policy":
            res = save_app_patching_policy(data_dir, body)
        elif path == "/api/v62/app-patching/run":
            res = run_app_patching_dry_or_live(data_dir, os_target=str(body.get("os") or "windows"), dry_run=bool(body.get("dry_run", True)),
                                               actor=str(getattr(handler, "_rmm_actor", lambda: "admin")()) if handler is not None else "admin")
        elif path == "/api/v62/wan-trace/run":
            res = run_wan_traceroute(data_dir, target=str(body.get("target") or "1.1.1.1"), max_hops=int(body.get("max_hops") or 12))
        elif path == "/api/v62/bufferbloat/record":
            res = record_bufferbloat_sample(data_dir, float(body.get("download_mbps") or 0), float(body.get("upload_mbps") or 0), float(body.get("unloaded_ms") or 0), float(body.get("loaded_ms") or 0), isp=str(body.get("isp") or ""))
        # --- Phase 20 (v63) POST Routes (20.16–20.28) ---
        elif path == "/api/v63/replays/record":
            res = record_session_replay_event(data_dir, str(body.get("session_id") or ""), kind=str(body.get("kind") or "rd"), agent_id=str(body.get("agent_id") or ""), operator=str(body.get("operator") or "Admin"), payload=body.get("payload") if isinstance(body.get("payload"), dict) else {})
        elif path == "/api/v63/golden-templates/save":
            res = save_golden_template(data_dir, body)
        elif path == "/api/v63/golden-templates/delete":
            res = delete_golden_template(data_dir, str(body.get("id") or ""))
        elif path == "/api/v63/golden-templates/remediate":
            res = remediate_golden_drift(data_dir, str(body.get("id") or ""), agent_ids=body.get("agent_ids") if isinstance(body.get("agent_ids"), list) else None)
        elif path == "/api/v63/mesh/peer/save":
            res = save_mesh_peer(data_dir, body)
        elif path == "/api/v63/mesh/peer/delete":
            res = delete_mesh_peer(data_dir, str(body.get("id") or ""))
        elif path == "/api/v63/dashboards/save":
            res = save_custom_dashboard(data_dir, body)
        elif path == "/api/v63/dashboards/delete":
            res = delete_custom_dashboard(data_dir, str(body.get("id") or ""))
        elif path == "/api/v63/alert-correlation/config":
            res = save_alert_correlation_config(data_dir, body)
        elif path == "/api/v63/alert-correlation/evaluate":
            res = evaluate_alert_correlation(data_dir, alerts=body.get("alerts") if isinstance(body.get("alerts"), list) else None)
        elif path == "/api/v63/rmm/merge":
            res = merge_rmm_or_device_records(data_dir, str(body.get("primary_agent_id") or ""), duplicate_agent_id=str(body.get("duplicate_agent_id") or ""), topology_node_id=str(body.get("topology_node_id") or ""), topology_node_label=str(body.get("topology_node_label") or ""))
        elif path == "/api/v63/rmm/unmerge":
            res = unmerge_rmm_record(data_dir, str(body.get("merge_id") or ""))
        elif path == "/api/v63/msp/contract":
            res = save_msp_customer_contract(data_dir, body)
        elif path == "/api/v63/ha/sync-snapshot":
            res = apply_ha_sync_snapshot(data_dir, body)
        elif path == "/api/v63/honeypot/config":
            res = save_honeypot_config(data_dir, body)
        elif path == "/api/v63/honeypot/alert":
            res = record_honeypot_hit(data_dir, body)
        elif path == "/api/v63/rmm/ai-script":
            res = draft_or_explain_rmm_script(
                data_dir,
                read_settings_fn(),
                str(body.get("prompt") or ""),
                os_name=str(body.get("os") or "linux"),
                mode=str(body.get("mode") or "draft"),
                existing_script=str(body.get("existing_script") or ""),
            )
        else:
            return False

        handler._send_json(HTTPStatus.OK if res.get("ok") else HTTPStatus.BAD_REQUEST, res)
        return True
    except Exception as exc:
        handler._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
        return True
