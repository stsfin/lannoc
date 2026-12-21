"""Z9 Control Center RMM Features compatibility facade.

Split into dedicated single-feature modules:
- modules/rmm/lannoc_rmm_endpoint_tools.py
- modules/security/lannoc_net_sensors.py
- modules/core/lannoc_portal_passkeys.py
- modules/rmm/lannoc_warranty_wiki.py
- modules/map/lannoc_floorplan_push_mdm.py
- modules/rmm/lannoc_fleet_intel.py
- modules/rmm/lannoc_ha_honeypot_ai.py
"""
from __future__ import annotations

import base64
import difflib
import hashlib
import html as _html
import html as html_lib
import ipaddress
import json
import math
import re
import secrets
import socket
import sys as _sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

_LOCK = threading.Lock()


def _now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _read_json(path: Path, default: Any) -> Any:
    try:
        if path.is_file():
            return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        pass
    return default


def _write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    tmp.replace(path)


def _audit(data_dir: Path, action: str, actor: str = "admin", agent_id: str = "", detail: str = "") -> None:
    try:
        from lannoc_rmm_agent import _append_audit  # type: ignore
        _append_audit(data_dir, action, agent_id=agent_id, actor=actor, detail=detail)
    except Exception:
        try:
            p = data_dir / "rmm_audit.jsonl"
            p.parent.mkdir(parents=True, exist_ok=True)
            entry = {"ts": _now_iso(), "action": action, "agent_id": agent_id, "actor": actor, "detail": detail}
            with p.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps(entry, ensure_ascii=False) + "\n")
        except Exception:
            pass


def _load_agents(data_dir: Path) -> dict[str, Any]:
    return _read_json(data_dir / "rmm_agents.json", {"agents": {}})


def _save_agents(data_dir: Path, store: dict[str, Any]) -> None:
    _write_json(data_dir / "rmm_agents.json", store)


def _queue_agent_cmd(data_dir: Path, agent_id: str, title: str, shell: str, script: str, actor: str = "admin") -> dict[str, Any]:
    try:
        from lannoc_rmm_agent import dispatch_signed_command  # type: ignore
        res = dispatch_signed_command(
            data_dir,
            agent_id,
            script=script,
            shell=shell,
            script_name=title,
            timeout_sec=300,
            actor=actor,
            inject_sdk=False,
        )
        if res.get("ok") and not res.get("command_id"):
            res["command_id"] = res.get("cmd_id") or (res.get("command") or {}).get("cmd_id")
        return res
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


def _agent_os_kind(agent: dict[str, Any]) -> str:
    os_s = str(agent.get("os") or agent.get("platform") or "").lower()
    # Check macOS first: "darwin" contains "win".
    if "mac" in os_s or "darwin" in os_s:
        return "macos"
    if "win" in os_s:
        return "windows"
    return "linux"



from lannoc_rmm_endpoint_tools import (  # noqa: F401
    BUILTIN_APP_CATALOG,
    _CATALOG_PKG_MANAGERS,
    _fv_path,
    _snapshots_path,
    _validate_remote_path,
    apply_usb_policy,
    deploy_catalog_app,
    get_macos_posture_summary,
    get_probe_vs_agent_guide,
    get_usb_policy,
    ingest_server_agent_probe,
    list_config_snapshots,
    list_server_probe_discoveries,
    list_software_catalog,
    queue_config_read,
    queue_config_write,
    queue_file_download,
    queue_file_list,
    queue_file_upload,
    record_usb_event,
    reveal_filevault_key,
    rollback_config_snapshot,
    save_custom_catalog_app,
    set_agent_device_role,
    store_filevault_escrow,
    toggle_agent_probe_mode,
)
from lannoc_net_sensors import (  # noqa: F401
    DNSBL_ZONES,
    _FLOW_LOCK,
    _FLOW_PORT,
    _FLOW_RUNNING,
    _FLOW_SOCK,
    _FLOW_TALKERS,
    _SEV_RANK,
    _TRAP_FLOW_LAST,
    _TRAP_LOCK,
    _TRAP_PORT,
    _TRAP_RUNNING,
    _TRAP_SOCK,
    _check_ip_dnsbls,
    _dhcp_arp_path,
    _dnsbl_cfg_path,
    _dnsbl_state_path,
    _query_mxtoolbox_blacklist,
    _trap_cfg_path,
    _trap_matches,
    _traps_path,
    autostart_snmp_trap_listener,
    evaluate_dhcp_and_arp_guard,
    get_dhcp_arp_config,
    get_dnsbl_audit_config,
    get_last_dnsbl_audit,
    get_netflow_top_talkers,
    get_snmp_traps_status,
    ingest_netflow_records,
    record_snmp_trap,
    run_dnsbl_and_domain_audit,
    run_vlan_and_unused_port_audit,
    save_dhcp_arp_config,
    save_dnsbl_audit_config,
    start_netflow_collector,
    start_snmp_trap_listener,
    stop_netflow_collector,
    stop_snmp_trap_listener,
)
from lannoc_portal_passkeys import (  # noqa: F401
    DEFAULT_STEPUP_ACTIONS,
    _PORTAL_LOCK,
    _WEBAUTHN_CHALLENGES,
    _audit_portal,
    _b64url_decode,
    _consume_webauthn_challenge,
    _hash_pw,
    _portals_path,
    _stepup_path,
    _usable_passkeys,
    _verify_pw,
    create_webauthn_challenge,
    delete_passkey,
    get_customer_portal_data,
    get_stepup_policy,
    issue_webauthn_stepup_challenge,
    list_customer_portals,
    passkey_stepup_available,
    register_passkey,
    save_customer_portal,
    save_stepup_policy,
    submit_portal_ticket_hybrid,
    verify_webauthn_stepup_assertion,
)
from lannoc_warranty_wiki import (  # noqa: F401
    HIGH_RISK_PORTS,
    _compute_warranty_status,
    _exposure_path,
    _extract_iso_dates,
    _tm_path,
    _warranty_api_cfg_path,
    _warranty_path,
    _wiki_path,
    delete_runbook_wiki,
    detect_warranty_vendor,
    diff_topology_snapshots,
    get_warranty_api_config,
    list_hardware_warranties,
    list_runbook_wiki,
    list_topology_snapshots,
    lookup_hardware_warranty,
    run_port_exposure_audit,
    save_hardware_warranty,
    save_runbook_wiki,
    save_topology_snapshot,
    save_warranty_api_config,
)
from lannoc_floorplan_push_mdm import (  # noqa: F401
    WALL_MATERIAL_DB,
    _STORM_PREV,
    _mdm_cfg_path,
    _mdm_devices_path,
    _mini_qr_svg,
    _old_hash_badge_unused,
    _push_path,
    _seg_intersect,
    _storm_path,
    _walls_path,
    approve_storm_port_isolation,
    ask_my_network,
    evaluate_packet_storm,
    generate_cable_qr_labels_html,
    get_floorplan_walls,
    get_mdm_config,
    get_mobile_push_config,
    list_mdm_devices,
    list_packet_storm_events,
    normalize_mdm_devices,
    save_floorplan_walls,
    save_mdm_config,
    save_mobile_push_config,
    send_mobile_push,
    simulate_rf_signal_dbm,
    sync_mdm_devices,
)
from lannoc_fleet_intel import (  # noqa: F401
    DEFAULT_WIDGET_CATALOG,
    _corr_path,
    _dashboards_path,
    _golden_path,
    _merges_path,
    _mesh_path,
    _read_data_json,
    _read_rmm_agents,
    _replays_path,
    compute_rack_thermal_power,
    delete_custom_dashboard,
    delete_golden_template,
    delete_mesh_peer,
    evaluate_alert_correlation,
    evaluate_golden_drift,
    get_alert_correlation_config,
    get_mesh_overlay,
    get_session_replay,
    list_custom_dashboards,
    list_golden_templates,
    list_rmm_merges,
    list_session_replays,
    merge_rmm_or_device_records,
    record_session_replay_event,
    remediate_golden_drift,
    save_alert_correlation_config,
    save_custom_dashboard,
    save_golden_template,
    save_mesh_peer,
    scan_finops_idle_resources,
    unmerge_rmm_record,
)
from lannoc_ha_honeypot_ai import (  # noqa: F401
    DEFAULT_HONEYPOT_DECOYS,
    _contracts_path,
    _honeypot_cfg_path,
    _honeypot_events_path,
    _strip_code_fences,
    apply_ha_sync_snapshot,
    build_warroom_postmortem,
    draft_or_explain_rmm_script,
    export_ha_sync_snapshot,
    get_ha_db_health,
    get_honeypot_config,
    get_msp_expanded_summary,
    list_honeypot_events,
    record_honeypot_hit,
    save_honeypot_config,
    save_msp_customer_contract,
)
