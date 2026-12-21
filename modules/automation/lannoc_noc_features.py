#!/usr/bin/env python3
"""Compatibility re-export shim for split NOC feature modules + device config backup capture.

The 7 features that originally lived here have been split into single-feature modules:
  - modules/security/lannoc_port_scanner.py
  - modules/map/lannoc_latency.py
  - modules/security/lannoc_rogue_mac.py
  - modules/integrations/lannoc_snmp_bandwidth.py
  - modules/automation/lannoc_incidents.py
  - modules/integrations/lannoc_ups.py
  - modules/integrations/lannoc_proxmox.py
  - modules/map/lannoc_saved_views.py
"""
from __future__ import annotations

import base64
import json
import os
import re
import shutil
import ssl
import subprocess
import urllib.request
from pathlib import Path
from typing import Any

import lannoc_config_backup as _cfgstore
from lannoc_common import (  # noqa: F401
    now_iso as _now_iso,
    read_json as _read_json,
    write_json as _write_json,
)
from lannoc_ops import validate_ipv4

# Re-exports keeping all legacy `from lannoc_noc_features import ...` callers intact
from lannoc_port_scanner import (  # noqa: F401
    _port_service_name,
    cancel_deep_port_scan,
    get_deep_port_scan_status,
    start_deep_port_scan,
)
from lannoc_latency import (  # noqa: F401
    _LATENCY_CACHE,
    _summarize_latency,
    flush_latency_history,
    get_latency_history,
    record_latency_sample,
)
from lannoc_rogue_mac import (  # noqa: F401
    evaluate_rogue_devices,
    update_rogue_mac,
)
from lannoc_snmp_bandwidth import (  # noqa: F401
    fetch_snmp_bandwidth,
)
from lannoc_incidents import (  # noqa: F401
    get_incidents_and_uptime,
    get_maintenance_windows,
    is_in_maintenance,
    record_incident_transition,
    save_maintenance_windows,
    send_pushover_alert,
    send_slack_alert,
)
from lannoc_ups import (  # noqa: F401
    fetch_apc_smart_protocol,
    fetch_apcupsd_nis,
    fetch_snmp_ups,
    get_ups_power_mappings,
    save_ups_power_mappings,
)
from lannoc_proxmox import (  # noqa: F401
    fetch_proxmox_resources,
)
from lannoc_saved_views import (  # noqa: F401
    create_guest_token,
    get_saved_views,
    is_valid_guest_token,
    list_guest_tokens,
    revoke_guest_token,
    save_saved_views,
)


def backup_device_config(
    data_dir: Path,
    node_id: str,
    ip: str,
    kind: str = "routeros",
    username: str = "",
    password: str = "",
    port: int = 22,
) -> dict[str, Any]:
    """Capture a text configuration snapshot for RouterOS or generic SSH device and save to the unified store."""
    ip_norm = validate_ipv4(ip)
    nid = _cfgstore.device_dir_name(str(node_id or ip_norm)) or "device"
    kind_l = str(kind or "routeros").strip().lower()
    content = ""

    if kind_l == "routeros_rest":
        auth = base64.b64encode(f"{username}:{password}".encode("utf-8")).decode("ascii")
        ctx = ssl.create_default_context()
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE
        for scheme in ("https", "http"):
            try:
                req = urllib.request.Request(
                    f"{scheme}://{ip_norm}/rest/export",
                    data=json.dumps({}).encode("utf-8"),
                    headers={"Authorization": f"Basic {auth}", "Content-Type": "application/json"},
                    method="POST",
                )
                with urllib.request.urlopen(req, timeout=8, context=ctx if scheme == "https" else None) as resp:
                    content = resp.read().decode("utf-8", errors="replace")
                    break
            except Exception:
                continue

    if not content:
        ssh_bin = shutil.which("ssh")
        if not ssh_bin:
            return {"ok": False, "error": "SSH client not available and REST export failed"}
        remote_cmd = "/export terse" if "routeros" in kind_l else "show running-config"
        safe_user = re.sub(r"[^a-zA-Z0-9._-]", "", str(username or "admin")).lstrip("-") or "admin"
        cmd = []
        run_env = os.environ.copy()
        if password and shutil.which("sshpass"):
            cmd = ["sshpass", "-e"]
            run_env["SSHPASS"] = str(password)
        cmd += [
            ssh_bin,
            "-o", "StrictHostKeyChecking=no",
            "-o", "UserKnownHostsFile=/dev/null",
            "-o", "ConnectTimeout=6",
            "-p", str(int(port or 22)),
            "--",
            f"{safe_user}@{ip_norm}",
            remote_cmd,
        ]
        try:
            proc = subprocess.run(cmd, capture_output=True, text=True, timeout=15, env=run_env)
            if proc.returncode != 0 or not proc.stdout.strip():
                return {"ok": False, "error": (proc.stderr or "Empty SSH config output").strip()[:300]}
            content = proc.stdout
        except Exception as exc:
            return {"ok": False, "error": str(exc)}

    saved = _cfgstore.save_snapshot(data_dir, nid, content)
    if not saved.get("ok"):
        return saved
    return {"ok": True, "nodeId": saved["dir"], "file": saved["file"], "bytes": saved["bytes"]}


def list_config_backups(data_dir: Path, node_id: str) -> dict[str, Any]:
    nid = _cfgstore.device_dir_name(node_id)
    if not nid:
        return {"ok": True, "nodeId": "", "files": []}
    files = [s["id"] for s in _cfgstore.list_snapshots(data_dir, nid)]
    return {"ok": True, "nodeId": nid, "files": files[:50]}


def diff_config_backups(data_dir: Path, node_id: str, file_a: str, file_b: str) -> dict[str, Any]:
    nid = _cfgstore.device_dir_name(node_id)
    if not nid:
        return {"ok": False, "error": "Invalid node ID"}
    name_a = Path(str(file_a or "")).name
    name_b = Path(str(file_b or "")).name
    if not (name_a.endswith(".cfg") and name_b.endswith(".cfg")):
        return {"ok": False, "error": "Only .cfg backup files may be diffed"}
    txt_a = _cfgstore.read_snapshot(data_dir, nid, name_a)
    txt_b = _cfgstore.read_snapshot(data_dir, nid, name_b)
    if txt_a is None or txt_b is None:
        return {"ok": False, "error": "Backup file not found"}
    diff = _cfgstore.unified_diff(txt_a, txt_b, name_a, name_b)
    return {"ok": True, "diff": "\n".join(diff) if diff else "(No differences)"}
