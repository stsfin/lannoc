"""Z9 Control Center Modular HTTP Sub-Router for /api/v61/* to /api/v63/*.

Keeps serve_map.py lean by delegating the v61 to v63 GET and POST endpoints
to this self-contained router. Returns True if the path was handled, else False.
"""
from __future__ import annotations

import urllib.parse
from http import HTTPStatus
from pathlib import Path
from typing import Any, Callable

from lannoc_rmm_agent import check_rmm_permission, rmm_permission_error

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
    if not (path.startswith("/api/v61/") or path.startswith("/api/v62/") or path.startswith("/api/v63/")):
        return False
    try:
        body = handler._read_json_body(allow_empty=False) or {}

        # Enforce RMM RBAC & customer-scope isolation on the v63 RMM merge routes
        _perm_map = {
            "/api/v63/rmm/merge": "rmm_agent_admin",
            "/api/v63/rmm/unmerge": "rmm_agent_admin",
        }
        if path in _perm_map:
            gid = handler._rmm_group() if hasattr(handler, "_rmm_group") else "ugrp_admins"
            allowed, why_not = check_rmm_permission(data_dir, gid, _perm_map[path])
            if not allowed:
                handler._send_json(HTTPStatus.FORBIDDEN, rmm_permission_error(why_not))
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

        if path == "/api/v61/home-view":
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
