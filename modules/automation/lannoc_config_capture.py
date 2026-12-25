"""Fetching the configuration of a device, over REST from RouterOS or over SSH, for the store in lannoc_config_backup.py."""
from __future__ import annotations

import base64
import json
import re
import shutil
import subprocess
import urllib.request
from pathlib import Path
from typing import Any

import lannoc_config_backup as _cfgstore
import ssh_host_keys
from lannoc_common import KeyedError, open_url
from lannoc_common import validate_ipv4
from ssh_password import run_with_password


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
    from lannoc_secret_refs import require_secret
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
