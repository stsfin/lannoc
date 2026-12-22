"""Z9 Control Center Modular HTTP Sub-Router for /api/v63/*.

Keeps serve_map.py lean by delegating the v63 GET and POST endpoints
to this self-contained router. Returns True if the path was handled, else False.
"""
from __future__ import annotations

import urllib.parse
from http import HTTPStatus
from pathlib import Path
from typing import Any, Callable

from lannoc_rmm_agent import check_rmm_permission, rmm_permission_error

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
    if not path.startswith("/api/v63/"):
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

        # --- Phase 20 (v63) POST Routes (20.16–20.28) ---
        if path == "/api/v63/replays/record":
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
