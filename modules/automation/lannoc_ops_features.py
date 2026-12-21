"""Z9 Control Center Operations compatibility facade + config backup v39 bridge.

Split into dedicated single-feature modules:
- modules/integrations/lannoc_cloud_hybrid.py
- modules/core/lannoc_sso_totp.py
- modules/integrations/lannoc_mesh_actions.py
- modules/automation/lannoc_site_alerts.py
- modules/map/lannoc_ipam_lldp.py
- modules/map/lannoc_status_page.py
- modules/automation/lannoc_ops_advisor.py
"""
from __future__ import annotations

import base64
import calendar
import concurrent.futures
import csv
import datetime
import hashlib
import hmac
import html
import http.client
import io
import ipaddress
import json
import pathlib
import platform
import re
import secrets
import socket
import ssl
import struct
import subprocess
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any
import lannoc_config_backup as _cfgstore

from lannoc_cloud_hybrid import (  # noqa: F401
    _aws_ec2_query,
    _http_req,
    _iter_tag,
    _sigv4_sign,
    _ssl_ctx,
    _strip_ns,
    check_public_ip,
    fetch_aws_overview,
    fetch_cloudflare_overview,
    get_cloud_public_config,
    power_cycle_plug,
    save_cloud_config,
)
from lannoc_sso_totp import (  # noqa: F401
    _OIDC_STATES,
    _http_json,
    _totp_at,
    _totp_store,
    build_oidc_authorize_url,
    build_otpauth_uri,
    complete_oidc_callback,
    disable_user_totp,
    enable_user_totp,
    generate_totp_secret,
    get_oidc_public_config,
    get_user_totp_status,
    is_user_totp_enabled,
    save_oidc_config,
    setup_user_totp,
    verify_totp,
    verify_user_totp_login,
)
from lannoc_mesh_actions import (  # noqa: F401
    _UnixHTTPConnection,
    build_v35_digest_summary,
    fetch_vpn_mesh_peers,
    get_vpn_mesh_public_config,
    run_docker_quick_action,
    run_proxmox_quick_action,
    save_vpn_mesh_config,
)
from lannoc_site_alerts import (  # noqa: F401
    DEFAULT_ROUTING,
    _AGENTS_LOCK,
    _AGENTS_STATE,
    generate_agent_script,
    get_alert_routing_config,
    ingest_agent_report,
    is_in_quiet_hours,
    list_remote_agents,
    save_alert_routing_config,
    send_routed_alert,
)
from lannoc_ipam_lldp import (  # noqa: F401
    _PING_HISTORY,
    _configured_networks,
    _dhcp_pool,
    _node_ips,
    _probe_target,
    apply_discovered_links,
    build_ipam_pro_summary,
    build_network_change_feed,
    build_port_matrix,
    build_routing_tunnels_overview,
    discover_lldp_cdp_links,
    export_netbox_csv,
    import_netbox_csv,
    qr_svg,
    run_ping_matrix,
)
from lannoc_status_page import (  # noqa: F401
    build_status_page_data,
    fetch_uptime_kuma,
    get_status_page_config,
    render_status_page_html,
    save_status_page_config,
)
from lannoc_ops_advisor import (  # noqa: F401
    RISKY_PORTS,
    _SELF_HEAL_OFFLINE_SINCE,
    _udp_dns_a_query,
    add_maintenance_window,
    build_health_advisor,
    delete_maintenance_window,
    delete_self_heal_rule,
    due_self_heal_rules,
    execute_self_heal_rule,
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

# ── 3. Oxidized-Lite Config Diff Viewer ──────────────────────────────────────

def _migrate_config_backups_json(data_dir: pathlib.Path) -> None:
    """One-time move of config_backups.json (pasted snapshots) into the shared config backup store.

    The file is kept as config_backups.json.migrated, never deleted."""
    src = data_dir / "config_backups.json"
    if not src.is_file():
        return
    try:
        raw = json.loads(src.read_text(encoding="utf-8"))
    except Exception as exc:
        print(f"[config-backup] config_backups.json not moved, unreadable: {exc}", flush=True)
        return
    moved = 0
    if isinstance(raw, dict):
        for did, snaps in raw.items():
            if not isinstance(snaps, list):
                continue
            for snap in reversed(snaps):  # stored newest first; save oldest first
                if not isinstance(snap, dict):
                    continue
                text = str(snap.get("config") or snap.get("content") or "")
                if text.strip():
                    res = _cfgstore.save_snapshot(data_dir, str(did), text, ts=str(snap.get("ts") or "") or None)
                    moved += 1 if res.get("ok") else 0
    src.replace(data_dir / "config_backups.json.migrated")
    print(f"[config-backup] moved {moved} snapshot(s) from config_backups.json", flush=True)


_cfgstore.register_migration(_migrate_config_backups_json)


def list_and_diff_configs(data_dir: pathlib.Path, device_id: str = "", idx_a: int = 1, idx_b: int = 0) -> dict[str, Any]:
    devices = [{"id": d["deviceId"], "count": d["count"]} for d in _cfgstore.list_devices(data_dir)]
    if not device_id and devices:
        device_id = devices[0]["id"]
    snaps = _cfgstore.list_snapshots(data_dir, device_id) if device_id else []  # newest first, like before
    diff_lines: list[str] = []
    if len(snaps) >= 2:
        a = snaps[min(max(0, idx_a), len(snaps) - 1)]
        b = snaps[min(max(0, idx_b), len(snaps) - 1)]
        diff_lines = _cfgstore.unified_diff(
            _cfgstore.read_snapshot(data_dir, device_id, a["id"]) or "",
            _cfgstore.read_snapshot(data_dir, device_id, b["id"]) or "",
            a["ts"] or f"snap-{idx_a}",
            b["ts"] or f"snap-{idx_b}",
        )[:400]
    elif len(snaps) == 1:
        text = _cfgstore.read_snapshot(data_dir, device_id, snaps[0]["id"]) or ""
        diff_lines = [f"  {ln}" for ln in text.splitlines()[:120]]
    return {
        "ok": True,
        "devices": devices,
        "deviceId": device_id,
        "snapshots": [{"idx": i, "ts": s["ts"] or f"#{i}", "size": s["bytes"]} for i, s in enumerate(snaps[:20])],
        "diff": diff_lines,
    }


def save_manual_config_snapshot(data_dir: pathlib.Path, device_id: str, content: str) -> dict[str, Any]:
    did = str(device_id or "").strip()
    if not did or not content.strip():
        raise ValueError("Device name/ID and config text are required")
    if not _cfgstore.device_dir_name(did):
        raise ValueError("Device name must contain letters or digits")
    res = _cfgstore.save_snapshot(data_dir, did, content)
    if not res.get("ok"):
        raise ValueError(res.get("error") or "Snapshot not saved")
    return {"ok": True, "deviceId": did, "count": len(_cfgstore.list_snapshots(data_dir, did))}


