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
    KeyedError,
    open_url,
    now_iso as _now_iso,
    read_json as _read_json,
    write_json as _write_json,
)
from lannoc_ops import validate_ipv4
import ssh_host_keys
from ssh_password import run_with_password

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


def _export_text(raw: str) -> str:
    """The configuration in an answer of RouterOS over REST, which may be packed as JSON. Empty when there is none in it."""
    if raw.lstrip()[:1] not in ('"', "{", "[", "<"):
        return raw
    try:
        data = json.loads(raw)
    except ValueError:  # a web page
        return ""
    if isinstance(data, dict):
        data = data.get("ret")
    return data if isinstance(data, str) else ""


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
    from lannoc_automation import require_secret
    try:
        ip_norm = validate_ipv4(ip)
        content = _capture(ip_norm, str(kind or "routeros").strip().lower(), str(username or ""), require_secret(password), int(port or 22))
    except KeyedError as exc:
        return exc.refusal()
    nid = _cfgstore.device_dir_name(str(node_id or ip_norm)) or "device"
    saved = _cfgstore.save_snapshot(data_dir, nid, content)
    if not saved.get("ok"):
        return saved
    return {"ok": True, "nodeId": saved["dir"], "file": saved["file"], "bytes": saved["bytes"]}


def _capture(ip: str, kind: str, username: str, password: str, port: int) -> str:
    if kind == "routeros_rest":
        auth = base64.b64encode(f"{username}:{password}".encode("utf-8")).decode("ascii")
        # Never http:// on its own: the password would cross the network readable. Without https:// SSH is tried.
        try:
            req = urllib.request.Request(
                f"https://{ip}/rest/export",
                data=b"{}",
                headers={"Authorization": f"Basic {auth}", "Content-Type": "application/json"},
                method="POST",
            )
            with open_url(req, 8, insecure=True) as resp:
                content = _export_text(resp.read().decode("utf-8", errors="replace"))
            if content.strip():
                return content
        except Exception:
            pass

    remote_cmd = "/export terse" if "routeros" in kind else "show running-config"
    if password:
        content = run_with_password(ip, port, username or "admin", password, remote_cmd, 15.0)
    else:
        content = _with_server_key(ip, port, username, remote_cmd)
    if not content.strip():
        raise KeyedError("cfgErrEmpty", "The device answered without a configuration.")
    return content


def _with_server_key(ip: str, port: int, username: str, command: str) -> str:
    """Without a password: the SSH key of the server."""
    ssh_bin = shutil.which("ssh")
    if not ssh_bin:
        raise KeyedError("errNoProgram", "The program ssh is not installed on the server that runs Z9 Control Center.", {"program": "ssh"})
    safe_user = re.sub(r"[^a-zA-Z0-9._-]", "", username or "admin").lstrip("-") or "admin"
    cmd = [
        ssh_bin,
        "-o", "BatchMode=yes",
        *ssh_host_keys.options(),
        "-o", "LogLevel=ERROR",
        "-o", "ConnectTimeout=6",
        "-p", str(port),
        "--",
        f"{safe_user}@{ip}",
        command,
    ]
    try:
        proc = subprocess.run(cmd, capture_output=True, stdin=subprocess.DEVNULL, text=True, encoding="utf-8", errors="replace", timeout=15)
        if proc.returncode == 0:
            return proc.stdout or ""
        if ssh_host_keys.refused(proc.stderr):
            raise ssh_host_keys.refusal(ip)
        why = " ".join((proc.stderr or f"SSH {proc.returncode}").split())[-220:]
    except (OSError, subprocess.TimeoutExpired) as exc:
        why = "SSH, 15 s" if isinstance(exc, subprocess.TimeoutExpired) else str(exc)
    if "permission denied" in why.lower():
        raise KeyedError("cfgErrKey", "The device does not accept the SSH key of the Z9 server. Enter a password, or add the key to the device.")
    raise KeyedError("v60WrFailed", f"{ip} did not answer: {why}", {"vendor": ip, "detail": why})


def list_config_backups(data_dir: Path, node_id: str) -> dict[str, Any]:
    nid = _cfgstore.device_dir_name(node_id)
    if not nid:
        return {"ok": True, "nodeId": "", "files": []}
    files = [s["id"] for s in _cfgstore.list_snapshots(data_dir, nid)]
    return {"ok": True, "nodeId": nid, "files": files[:50]}


def diff_config_backups(data_dir: Path, node_id: str, file_a: str, file_b: str) -> dict[str, Any]:
    nid = _cfgstore.device_dir_name(node_id)
    if not nid:
        return KeyedError("cfgErrNoFile", "That configuration backup is no longer there.").refusal()
    name_a = Path(str(file_a or "")).name
    name_b = Path(str(file_b or "")).name
    if not (name_a.endswith(".cfg") and name_b.endswith(".cfg")):
        return KeyedError("cfgErrNoFile", "That configuration backup is no longer there.").refusal()
    txt_a = _cfgstore.read_snapshot(data_dir, nid, name_a)
    txt_b = _cfgstore.read_snapshot(data_dir, nid, name_b)
    if txt_a is None or txt_b is None:
        return KeyedError("cfgErrNoFile", "That configuration backup is no longer there.").refusal()
    diff = _cfgstore.unified_diff(txt_a, txt_b, name_a, name_b)
    return {"ok": True, "diff": "\n".join(diff) if diff else "(No differences)", "same": not diff}
