"""RMM endpoint tools: probe mode, remote file browser, registry/sysctl editor, app catalog, USB guard, and macOS FileVault escrow.
Extracted from modules/rmm/lannoc_rmm_features.py.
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
    _fac = _sys.modules.get("lannoc_rmm_features")
    _ov = getattr(_fac, "_queue_agent_cmd", None) if _fac is not None else None
    if _ov is not None and _ov is not _queue_agent_cmd:
        return _ov(data_dir, agent_id, title, shell, script, actor=actor)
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



# ---------------------------------------------------------------------------
# 19.2 Unified Server RMM Agent Built-In Network Probe Mode + Guide
# ---------------------------------------------------------------------------

def get_probe_vs_agent_guide() -> dict[str, Any]:
    return {
        "ok": True,
        "title": "Unified Server RMM Agent Probe vs. Standalone Remote Probe",
        "summary": (
            "Any enrolled Server RMM Agent can double as a local LAN/VLAN discovery probe "
            "(ARP, ICMP, mDNS, SNMP neighbor relay) so you do not need to install a separate "
            "Remote Probe on network segments that already have a Server RMM Agent."
        ),
        "when_use_server_agent": [
            "You already have a Windows or Linux Server running the LAN NOC RMM Agent in that subnet/VLAN.",
            "You want single-agent simplicity (telemetry, patching, scripts, and local LAN discovery in one binary).",
        ],
        "when_use_standalone_probe": [
            "No Server RMM Agent exists in that remote network segment or DMZ.",
            "Servers in that segment are strictly firewalled and cannot perform outbound LAN ARP/ICMP/SNMP scans.",
            "You only use LAN NOC's network mapping & monitoring tools and prefer not to enable RMM endpoint management.",
        ],
    }


def toggle_agent_probe_mode(
    data_dir: Path,
    agent_id: str,
    enabled: bool,
    subnet_cidr: str = "",
    actor: str = "admin",
) -> dict[str, Any]:
    aid = str(agent_id or "").strip()
    if not aid:
        return {"ok": False, "error": "agent_id is required"}
    with _LOCK:
        store = _load_agents(data_dir)
        agents = store.get("agents") or {}
        ag = agents.get(aid)
        if not isinstance(ag, dict):
            return {"ok": False, "error": f"Agent '{aid}' not found"}
        role = str(ag.get("device_role") or "workstation").lower()
        if enabled and role != "server":
            return {
                "ok": False,
                "error": "Built-in Network Probe Mode is only available on Server agents (set device_role = server first).",
            }
        cidr = str(subnet_cidr or "").strip()
        if cidr:
            try:
                ipaddress.ip_network(cidr, strict=False)
            except Exception:
                return {"ok": False, "error": f"Invalid subnet CIDR: {cidr}"}
        ag["probe_mode_enabled"] = bool(enabled)
        ag["probe_subnet_cidr"] = cidr
        ag["probe_updated_at"] = _now_iso()
        _save_agents(data_dir, store)
    _audit(data_dir, "agent_probe_mode", actor=actor, agent_id=aid, detail=f"enabled={enabled} cidr={cidr}")
    return {
        "ok": True,
        "agent_id": aid,
        "probe_mode_enabled": bool(enabled),
        "probe_subnet_cidr": cidr,
    }


def ingest_server_agent_probe(
    data_dir: Path,
    agent_id: str,
    hosts: list[dict[str, Any]],
) -> dict[str, Any]:
    aid = str(agent_id or "").strip()
    if not aid:
        return {"ok": False, "error": "agent_id is required"}
    if not isinstance(hosts, list):
        return {"ok": False, "error": "hosts must be a list"}
    now = _now_iso()
    with _LOCK:
        store = _load_agents(data_dir)
        ag = (store.get("agents") or {}).get(aid)
        if not isinstance(ag, dict):
            return {"ok": False, "error": f"Agent '{aid}' not found"}
        if not ag.get("probe_mode_enabled"):
            return {"ok": False, "error": "Probe mode is not enabled on this server agent"}
        disc_path = data_dir / "server_probe_discoveries.json"
        disc = _read_json(disc_path, {"hosts": {}})
        host_map = disc.get("hosts") if isinstance(disc.get("hosts"), dict) else {}
        added = 0
        updated = 0
        for h in hosts[:512]:
            if not isinstance(h, dict):
                continue
            ip = str(h.get("ip") or "").strip()
            mac = str(h.get("mac") or "").strip().upper()
            key = mac or ip
            if not key:
                continue
            existed = key in host_map
            host_map[key] = {
                "ip": ip,
                "mac": mac,
                "hostname": str(h.get("hostname") or "").strip(),
                "vendor": str(h.get("vendor") or "").strip(),
                "rtt_ms": h.get("rtt_ms"),
                "reported_by_agent": aid,
                "last_seen": now,
            }
            if existed:
                updated += 1
            else:
                added += 1
        disc["hosts"] = host_map
        disc["updated_at"] = now
        _write_json(disc_path, disc)
        ag["probe_last_ingest_at"] = now
        ag["probe_discovered_count"] = len(host_map)
        _save_agents(data_dir, store)
    return {"ok": True, "agent_id": aid, "added": added, "updated": updated, "total": len(host_map)}


def list_server_probe_discoveries(data_dir: Path) -> dict[str, Any]:
    disc = _read_json(data_dir / "server_probe_discoveries.json", {"hosts": {}})
    hosts = list((disc.get("hosts") or {}).values()) if isinstance(disc.get("hosts"), dict) else []
    return {"ok": True, "hosts": hosts, "count": len(hosts), "updated_at": disc.get("updated_at")}


# ---------------------------------------------------------------------------
# 19.3 Remote File Browser & Transfer (Outbound Agent Channel)
# ---------------------------------------------------------------------------

def _validate_remote_path(raw_path: str) -> str:
    p = str(raw_path or "").strip()
    if not p or "\x00" in p or "\n" in p or "\r" in p:
        raise ValueError("Invalid remote path")
    if len(p) > 512:
        raise ValueError("Path too long")
    return p


def queue_file_list(data_dir: Path, agent_id: str, path: str, actor: str = "admin") -> dict[str, Any]:
    clean_path = _validate_remote_path(path)
    store = _load_agents(data_dir)
    ag = (store.get("agents") or {}).get(agent_id)
    if not isinstance(ag, dict):
        return {"ok": False, "error": f"Agent '{agent_id}' not found"}
    os_k = _agent_os_kind(ag)
    safe_q = clean_path.replace("'", "''" if os_k == "windows" else "'\\''")
    if os_k == "windows":
        shell = "powershell"
        script = (
            f"Get-ChildItem -Force -LiteralPath '{safe_q}' | "
            "Select-Object Name,PSIsContainer,Length,LastWriteTime | ConvertTo-Json -Compress"
        )
    else:
        shell = "bash"
        script = f"ls -la --time-style=full-iso '{safe_q}' 2>&1 || ls -la '{safe_q}'"
    res = _queue_agent_cmd(data_dir, agent_id, f"File List: {clean_path}", shell, script, actor=actor)
    _audit(data_dir, "rmm_file_list", actor=actor, agent_id=agent_id, detail=clean_path)
    return {**res, "path": clean_path, "op": "list"}


def queue_file_download(data_dir: Path, agent_id: str, path: str, actor: str = "admin") -> dict[str, Any]:
    clean_path = _validate_remote_path(path)
    store = _load_agents(data_dir)
    ag = (store.get("agents") or {}).get(agent_id)
    if not isinstance(ag, dict):
        return {"ok": False, "error": f"Agent '{agent_id}' not found"}
    os_k = _agent_os_kind(ag)
    safe_q = clean_path.replace("'", "''" if os_k == "windows" else "'\\''")
    if os_k == "windows":
        shell = "powershell"
        script = (
            f"$f=Get-Item -LiteralPath '{safe_q}'; if($f.Length -gt 10485760){{throw 'File exceeds 10MB limit'}}; "
            f"[Convert]::ToBase64String([IO.File]::ReadAllBytes('{safe_q}'))"
        )
    else:
        shell = "bash"
        script = (
            f"sz=$(wc -c < '{safe_q}'); if [ \"$sz\" -gt 10485760 ]; then echo 'File exceeds 10MB limit' >&2; exit 1; fi; "
            f"base64 '{safe_q}'"
        )
    res = _queue_agent_cmd(data_dir, agent_id, f"File Download: {clean_path}", shell, script, actor=actor)
    _audit(data_dir, "rmm_file_download", actor=actor, agent_id=agent_id, detail=clean_path)
    return {**res, "path": clean_path, "op": "download"}


def queue_file_upload(
    data_dir: Path,
    agent_id: str,
    dest_path: str,
    content_b64: str,
    actor: str = "admin",
) -> dict[str, Any]:
    clean_path = _validate_remote_path(dest_path)
    raw_b64 = re.sub(r"\s+", "", str(content_b64 or ""))
    try:
        raw_bytes = base64.b64decode(raw_b64, validate=True)
    except Exception:
        return {"ok": False, "error": "Invalid base64 payload"}
    if len(raw_bytes) > 5 * 1024 * 1024:
        return {"ok": False, "error": "Upload exceeds 5 MB limit"}
    sha = hashlib.sha256(raw_bytes).hexdigest()
    store = _load_agents(data_dir)
    ag = (store.get("agents") or {}).get(agent_id)
    if not isinstance(ag, dict):
        return {"ok": False, "error": f"Agent '{agent_id}' not found"}
    os_k = _agent_os_kind(ag)
    safe_q = clean_path.replace("'", "''" if os_k == "windows" else "'\\''")
    if os_k == "windows":
        shell = "powershell"
        script = (
            f"[IO.File]::WriteAllBytes('{safe_q}', [Convert]::FromBase64String('{raw_b64}')); "
            f"(Get-FileHash -Algorithm SHA256 -LiteralPath '{safe_q}').Hash"
        )
    else:
        shell = "bash"
        script = f"printf '%s' '{raw_b64}' | base64 -d > '{safe_q}' && sha256sum '{safe_q}'"
    res = _queue_agent_cmd(data_dir, agent_id, f"File Upload: {clean_path}", shell, script, actor=actor)
    _audit(data_dir, "rmm_file_upload", actor=actor, agent_id=agent_id, detail=f"{clean_path} sha256={sha[:16]} bytes={len(raw_bytes)}")
    return {**res, "path": clean_path, "sha256": sha, "bytes": len(raw_bytes), "op": "upload"}


# ---------------------------------------------------------------------------
# 19.4 Remote Windows Registry & Linux/macOS Sysctl/Config Editor + Rollback
# ---------------------------------------------------------------------------

def _snapshots_path(data_dir: Path) -> Path:
    return data_dir / "rmm_config_snapshots.json"


def list_config_snapshots(data_dir: Path, agent_id: str = "") -> dict[str, Any]:
    rows = _read_json(_snapshots_path(data_dir), [])
    if not isinstance(rows, list):
        rows = []
    if agent_id:
        rows = [r for r in rows if r.get("agent_id") == agent_id]
    return {"ok": True, "snapshots": list(reversed(rows[-100:]))}


def queue_config_read(
    data_dir: Path,
    agent_id: str,
    target_kind: str,
    key_or_path: str,
    value_name: str = "",
    actor: str = "admin",
) -> dict[str, Any]:
    tk = str(target_kind or "").strip().lower()
    kp = _validate_remote_path(key_or_path)
    vn = str(value_name or "").strip()
    store = _load_agents(data_dir)
    ag = (store.get("agents") or {}).get(agent_id)
    if not isinstance(ag, dict):
        return {"ok": False, "error": f"Agent '{agent_id}' not found"}
    if tk == "registry":
        if not re.match(r"^(HKLM|HKCU|HKCR|HKU):\\", kp, re.I):
            return {"ok": False, "error": "Registry path must start with HKLM:\\, HKCU:\\, HKCR:\\, or HKU:\\"}
        sq = kp.replace("'", "''")
        if vn:
            sv = vn.replace("'", "''")
            script = f"(Get-ItemProperty -LiteralPath '{sq}' -Name '{sv}').'{sv}'"
        else:
            script = f"Get-ItemProperty -LiteralPath '{sq}' | ConvertTo-Json -Compress"
        res = _queue_agent_cmd(data_dir, agent_id, f"Reg Read: {kp}", "powershell", script, actor=actor)
    elif tk == "sysctl":
        if not re.match(r"^[a-zA-Z0-9._-]+$", kp):
            return {"ok": False, "error": "Invalid sysctl key"}
        res = _queue_agent_cmd(data_dir, agent_id, f"Sysctl Read: {kp}", "bash", f"sysctl '{kp}'", actor=actor)
    elif tk == "etc_file":
        if not (kp.startswith("/etc/") or kp.startswith("/Library/Preferences/")):
            return {"ok": False, "error": "Config file path must be under /etc/ or /Library/Preferences/"}
        if ".." in kp:
            return {"ok": False, "error": "Path traversal not allowed"}
        sq = kp.replace("'", "'\\''")
        res = _queue_agent_cmd(data_dir, agent_id, f"Config Read: {kp}", "bash", f"cat '{sq}'", actor=actor)
    else:
        return {"ok": False, "error": "target_kind must be registry, sysctl, or etc_file"}
    _audit(data_dir, "rmm_config_read", actor=actor, agent_id=agent_id, detail=f"{tk}:{kp} {vn}".strip())
    return {**res, "target_kind": tk, "key_or_path": kp}


def queue_config_write(
    data_dir: Path,
    agent_id: str,
    target_kind: str,
    key_or_path: str,
    value_name: str,
    new_value: str,
    old_value: str = "",
    actor: str = "admin",
) -> dict[str, Any]:
    tk = str(target_kind or "").strip().lower()
    kp = _validate_remote_path(key_or_path)
    vn = str(value_name or "").strip()
    nv = str(new_value if new_value is not None else "")
    ov = str(old_value if old_value is not None else "")
    store = _load_agents(data_dir)
    ag = (store.get("agents") or {}).get(agent_id)
    if not isinstance(ag, dict):
        return {"ok": False, "error": f"Agent '{agent_id}' not found"}

    if tk == "registry":
        if not re.match(r"^(HKLM|HKCU|HKCR|HKU):\\", kp, re.I):
            return {"ok": False, "error": "Registry path must start with HKLM:\\, HKCU:\\, HKCR:\\, or HKU:\\"}
        if not vn:
            return {"ok": False, "error": "value_name is required for Registry writes"}
        sq = kp.replace("'", "''")
        sv = vn.replace("'", "''")
        snv = nv.replace("'", "''")
        script = f"New-Item -Path '{sq}' -Force | Out-Null; Set-ItemProperty -LiteralPath '{sq}' -Name '{sv}' -Value '{snv}'"
        shell = "powershell"
    elif tk == "sysctl":
        if not re.match(r"^[a-zA-Z0-9._-]+$", kp):
            return {"ok": False, "error": "Invalid sysctl key"}
        snv = nv.replace("'", "'\\''")
        script = f"sysctl -w '{kp}={snv}'"
        shell = "bash"
    elif tk == "etc_file":
        if not (kp.startswith("/etc/") or kp.startswith("/Library/Preferences/")) or ".." in kp:
            return {"ok": False, "error": "Config file path must be under /etc/ or /Library/Preferences/ without .."}
        b64 = base64.b64encode(nv.encode("utf-8")).decode("ascii")
        sq = kp.replace("'", "'\\''")
        script = f"cp -p '{sq}' '{sq}.lannoc.bak' 2>/dev/null || true; printf '%s' '{b64}' | base64 -d > '{sq}'"
        shell = "bash"
    else:
        return {"ok": False, "error": "target_kind must be registry, sysctl, or etc_file"}

    diff_lines = list(difflib.unified_diff(ov.splitlines(), nv.splitlines(), fromfile="before", tofile="after", lineterm=""))
    snap = {
        "id": "cfg_" + secrets.token_hex(5),
        "agent_id": agent_id,
        "target_kind": tk,
        "key_or_path": kp,
        "value_name": vn,
        "old_value": ov,
        "new_value": nv,
        "diff": "\n".join(diff_lines[:80]),
        "actor": actor,
        "created_at": _now_iso(),
        "rolled_back": False,
    }
    with _LOCK:
        rows = _read_json(_snapshots_path(data_dir), [])
        if not isinstance(rows, list):
            rows = []
        rows.append(snap)
        _write_json(_snapshots_path(data_dir), rows[-250:])

    res = _queue_agent_cmd(data_dir, agent_id, f"Config Write ({tk}): {kp}", shell, script, actor=actor)
    _audit(data_dir, "rmm_config_write", actor=actor, agent_id=agent_id, detail=f"{snap['id']} {tk}:{kp} {vn}")
    return {**res, "snapshot": snap}


def rollback_config_snapshot(data_dir: Path, snapshot_id: str, actor: str = "admin") -> dict[str, Any]:
    sid = str(snapshot_id or "").strip()
    with _LOCK:
        rows = _read_json(_snapshots_path(data_dir), [])
        target = next((r for r in rows if isinstance(r, dict) and r.get("id") == sid), None)
        if not target:
            return {"ok": False, "error": f"Snapshot '{sid}' not found"}
        target["rolled_back"] = True
        target["rolled_back_at"] = _now_iso()
        _write_json(_snapshots_path(data_dir), rows)
    res = queue_config_write(
        data_dir,
        agent_id=str(target["agent_id"]),
        target_kind=str(target["target_kind"]),
        key_or_path=str(target["key_or_path"]),
        value_name=str(target.get("value_name") or ""),
        new_value=str(target.get("old_value") or ""),
        old_value=str(target.get("new_value") or ""),
        actor=actor,
    )
    _audit(data_dir, "rmm_config_rollback", actor=actor, agent_id=str(target["agent_id"]), detail=f"rollback {sid}")
    return {**res, "rolled_back_snapshot_id": sid}


# ---------------------------------------------------------------------------
# 19.5 Zero-Touch Software Deployment Catalog ("App Store" for Fleet)
# ---------------------------------------------------------------------------

_CATALOG_PKG_MANAGERS = ("winget", "choco", "apt", "dnf", "pacman", "zypper", "apk", "flatpak", "snap", "brew")

BUILTIN_APP_CATALOG: list[dict[str, Any]] = [
    {"id": "app_7zip", "name": "7-Zip", "category": "Utilities", "winget": "7zip.7zip", "choco": "7zip", "apt": "p7zip-full", "dnf": "p7zip", "pacman": "p7zip", "zypper": "p7zip", "apk": "p7zip", "brew": "sevenzip"},
    {"id": "app_firefox", "name": "Mozilla Firefox", "category": "Browser", "winget": "Mozilla.Firefox", "choco": "firefox", "apt": "firefox", "dnf": "firefox", "pacman": "firefox", "zypper": "MozillaFirefox", "apk": "firefox", "flatpak": "org.mozilla.firefox", "snap": "firefox", "brew": "firefox"},
    {"id": "app_chrome", "name": "Google Chrome", "category": "Browser", "winget": "Google.Chrome", "choco": "googlechrome", "apt": "google-chrome-stable", "dnf": "google-chrome-stable", "flatpak": "com.google.Chrome", "brew": "google-chrome"},
    {"id": "app_vscode", "name": "Visual Studio Code", "category": "Developer", "winget": "Microsoft.VisualStudioCode", "choco": "vscode", "apt": "code", "dnf": "code", "pacman": "code", "zypper": "code", "flatpak": "com.visualstudio.code", "snap": "code", "brew": "visual-studio-code"},
    {"id": "app_git", "name": "Git", "category": "Developer", "winget": "Git.Git", "choco": "git", "apt": "git", "dnf": "git", "pacman": "git", "zypper": "git", "apk": "git", "brew": "git"},
    {"id": "app_notepadpp", "name": "Notepad++", "category": "Utilities", "winget": "Notepad++.Notepad++", "choco": "notepadplusplus", "apt": "", "dnf": "", "brew": ""},
    {"id": "app_vlc", "name": "VLC Media Player", "category": "Media", "winget": "VideoLAN.VLC", "choco": "vlc", "apt": "vlc", "dnf": "vlc", "pacman": "vlc", "zypper": "vlc", "apk": "vlc", "flatpak": "org.videolan.VLC", "snap": "vlc", "brew": "vlc"},
    {"id": "app_wireguard", "name": "WireGuard VPN", "category": "Network", "winget": "WireGuard.WireGuard", "choco": "wireguard", "apt": "wireguard", "dnf": "wireguard-tools", "pacman": "wireguard-tools", "zypper": "wireguard-tools", "apk": "wireguard-tools", "brew": "wireguard-tools"},
    {"id": "app_tailscale", "name": "Tailscale", "category": "Network", "winget": "Tailscale.Tailscale", "choco": "tailscale", "apt": "tailscale", "dnf": "tailscale", "pacman": "tailscale", "zypper": "tailscale", "apk": "tailscale", "brew": "tailscale"},
    {"id": "app_libreoffice", "name": "LibreOffice", "category": "Productivity", "winget": "TheDocumentFoundation.LibreOffice", "choco": "libreoffice-fresh", "apt": "libreoffice", "dnf": "libreoffice", "pacman": "libreoffice-fresh", "zypper": "libreoffice", "flatpak": "org.libreoffice.LibreOffice", "snap": "libreoffice", "brew": "libreoffice"},
    {"id": "app_htop", "name": "htop / System Monitor", "category": "Admin", "winget": "", "apt": "htop", "dnf": "htop", "pacman": "htop", "zypper": "htop", "apk": "htop", "brew": "htop"},
    {"id": "app_curl_jq", "name": "jq JSON CLI", "category": "Admin", "winget": "jqlang.jq", "choco": "jq", "apt": "jq", "dnf": "jq", "pacman": "jq", "zypper": "jq", "apk": "jq", "brew": "jq"},
]


def list_software_catalog(data_dir: Path) -> dict[str, Any]:
    custom = _read_json(data_dir / "rmm_app_catalog.json", [])
    if not isinstance(custom, list):
        custom = []
    deploys = _read_json(data_dir / "rmm_app_deployments.json", [])
    if not isinstance(deploys, list):
        deploys = []
    return {
        "ok": True,
        "catalog": BUILTIN_APP_CATALOG + custom,
        "deployments": list(reversed(deploys[-100:])),
    }


def save_custom_catalog_app(data_dir: Path, payload: dict[str, Any]) -> dict[str, Any]:
    name = str(payload.get("name") or "").strip()
    if not name:
        return {"ok": False, "error": "App name is required"}
    from lannoc_rmm_agent import _SAFE_INSTALL_PKG_RE
    for k in _CATALOG_PKG_MANAGERS:
        v = str(payload.get(k) or "").strip()
        if v and not _SAFE_INSTALL_PKG_RE.fullmatch(v):
            return {"ok": False, "error": f"Invalid {k} package ID '{v}'"}
    app = {
        "id": str(payload.get("id") or ("app_" + secrets.token_hex(4))),
        "name": name,
        "category": str(payload.get("category") or "Custom").strip(),
        **{k: str(payload.get(k) or "").strip() for k in _CATALOG_PKG_MANAGERS},
        "custom": True,
    }
    with _LOCK:
        custom = _read_json(data_dir / "rmm_app_catalog.json", [])
        if not isinstance(custom, list):
            custom = []
        custom = [c for c in custom if isinstance(c, dict) and c.get("id") != app["id"]]
        custom.append(app)
        _write_json(data_dir / "rmm_app_catalog.json", custom)
    return {"ok": True, "app": app}


def deploy_catalog_app(
    data_dir: Path,
    app_id: str,
    action: str = "install",
    agent_ids: list[str] | None = None,
    group_id: str = "",
    customer_id: str = "",
    actor: str = "admin",
    custom_pkg: str = "",
    pkg_manager: str = "",
    os_filter: str = "",
    role_filter: str = "",
) -> dict[str, Any]:
    from lannoc_rmm_agent import WINGET_RESOLVE_PS, _SAFE_INSTALL_PKG_RE, brew_as_owner_sh, resolve_group_agent_ids
    act = "uninstall" if str(action).lower() == "uninstall" else "install"
    custom_pkg = str(custom_pkg or "").strip()
    pkg_manager = str(pkg_manager or "").strip().lower()
    if custom_pkg and not _SAFE_INSTALL_PKG_RE.fullmatch(custom_pkg):
        return {"ok": False, "error": f"Invalid package ID '{custom_pkg}'"}
    if custom_pkg and pkg_manager in _CATALOG_PKG_MANAGERS:
        app = {
            "id": app_id or f"adhoc_{pkg_manager}_{custom_pkg}",
            "name": f"{custom_pkg} ({pkg_manager})",
            **{k: (custom_pkg if k == pkg_manager else "") for k in _CATALOG_PKG_MANAGERS},
        }
    else:
        cat = list_software_catalog(data_dir)["catalog"]
        app = next((a for a in cat if a.get("id") == app_id), None)
        if not app:
            return {"ok": False, "error": f"App '{app_id}' not found in catalog"}
    for k in _CATALOG_PKG_MANAGERS:
        v = str(app.get(k) or "").strip()
        if v and not _SAFE_INSTALL_PKG_RE.fullmatch(v):
            return {"ok": False, "error": f"Invalid {k} package ID '{v}' in catalog entry '{app.get('name')}'"}

    store = _load_agents(data_dir)
    all_agents = store.get("agents") or {}
    # Asset-group membership is computed (members, filters), not stored on the agent.
    group_members: set[str] | None = None
    if group_id:
        grp = next((g for g in (store.get("asset_groups") or []) if isinstance(g, dict) and g.get("id") == group_id), None)
        if not grp:
            return {"ok": False, "error": f"Asset group '{group_id}' not found"}
        group_members = set(resolve_group_agent_ids(store, grp))
    targets: list[tuple[str, dict[str, Any]]] = []
    if agent_ids:
        for aid in agent_ids:
            if aid in all_agents and not all_agents[aid].get("revoked"):
                targets.append((aid, all_agents[aid]))
    else:
        for aid, ag in all_agents.items():
            if not isinstance(ag, dict) or ag.get("revoked"):
                continue
            if customer_id and str(ag.get("customer_id") or "") != customer_id:
                continue
            if group_members is not None and aid not in group_members:
                continue
            if os_filter and _agent_os_kind(ag) != os_filter.lower():
                continue
            if role_filter and str(ag.get("device_role") or "workstation").lower() != role_filter.lower():
                continue
            targets.append((aid, ag))

    if not targets:
        return {"ok": False, "error": "No matching target endpoints found"}

    results = []
    for aid, ag in targets:
        os_k = _agent_os_kind(ag)
        if os_k == "windows":
            pkg_w = app.get("winget") or ""
            pkg_c = app.get("choco") or ""
            if not pkg_w and not pkg_c:
                results.append({"agent_id": aid, "status": "skipped", "reason": "No winget or choco package ID"})
                continue
            shell = "powershell"
            wg_args = (f"install --id '{pkg_w}' -e --silent --accept-package-agreements --accept-source-agreements"
                       if act == "install" else f"uninstall --id '{pkg_w}' -e --silent")
            choco_cmd = f"choco {act} '{pkg_c}' -y --no-progress; exit $LASTEXITCODE"
            if pkg_c and (pkg_manager == "choco" or not pkg_w):
                cmd = choco_cmd
            elif pkg_w and pkg_c:
                cmd = (
                    f"{WINGET_RESOLVE_PS}\n"
                    f"if ($wg) {{ & $wg {wg_args}; exit $LASTEXITCODE }} "
                    f"elseif (Get-Command choco -ErrorAction SilentlyContinue) {{ {choco_cmd} }} "
                    f"else {{ Write-Error 'Neither winget nor choco is installed on this Windows host.'; exit 1 }}"
                )
            else:
                cmd = (f"{WINGET_RESOLVE_PS}\n"
                       f"if (-not $wg) {{ Write-Error 'winget is not installed on this Windows host.'; exit 1 }}\n"
                       f"& $wg {wg_args}; exit $LASTEXITCODE")
        elif os_k == "macos":
            pkg = app.get("brew") or ""
            if not pkg:
                results.append({"agent_id": aid, "status": "skipped", "reason": "No Homebrew package ID"})
                continue
            shell = "bash"
            cmd = brew_as_owner_sh(f"{act} '{pkg}'")
        else:
            pkg_apt = app.get("apt") or ""
            pkg_dnf = app.get("dnf") or ""
            pkg_pac = app.get("pacman") or ""
            pkg_zyp = app.get("zypper") or ""
            pkg_apk = app.get("apk") or ""
            pkg_flp = app.get("flatpak") or ""
            pkg_snp = app.get("snap") or ""
            if not any((pkg_apt, pkg_dnf, pkg_pac, pkg_zyp, pkg_apk, pkg_flp, pkg_snp)):
                results.append({"agent_id": aid, "status": "skipped", "reason": "No Linux package ID"})
                continue
            shell = "bash"
            branches = []
            if pkg_apt:
                upd = "apt-get update -qq && " if act == "install" else ""
                verb = "install" if act == "install" else "remove"
                branches.append(f"command -v apt-get >/dev/null 2>&1; then export DEBIAN_FRONTEND=noninteractive; {upd}apt-get {verb} -y '{pkg_apt}'")
            if pkg_dnf:
                verb = "install" if act == "install" else "remove"
                branches.append(f"command -v dnf >/dev/null 2>&1; then dnf {verb} -y '{pkg_dnf}'")
                branches.append(f"command -v yum >/dev/null 2>&1; then yum {verb} -y '{pkg_dnf}'")
            if pkg_pac:
                pac_cmd = f"pacman -Sy --noconfirm --needed '{pkg_pac}'" if act == "install" else f"pacman -R --noconfirm '{pkg_pac}'"
                branches.append(f"command -v pacman >/dev/null 2>&1; then {pac_cmd}")
            if pkg_zyp:
                verb = "install" if act == "install" else "remove"
                branches.append(f"command -v zypper >/dev/null 2>&1; then zypper --non-interactive {verb} '{pkg_zyp}'")
            if pkg_apk:
                apk_cmd = f"apk add --no-cache '{pkg_apk}'" if act == "install" else f"apk del '{pkg_apk}'"
                branches.append(f"command -v apk >/dev/null 2>&1; then {apk_cmd}")
            if pkg_flp:
                flp_cmd = f"flatpak install -y --noninteractive '{pkg_flp}'" if act == "install" else f"flatpak uninstall -y --noninteractive '{pkg_flp}'"
                branches.append(f"command -v flatpak >/dev/null 2>&1; then {flp_cmd}")
            if pkg_snp:
                snp_cmd = f"snap install '{pkg_snp}'" if act == "install" else f"snap remove '{pkg_snp}'"
                branches.append(f"command -v snap >/dev/null 2>&1; then {snp_cmd}")
            # A host with none of the matching package managers must fail, not report success.
            cmd = "if " + "; elif ".join(branches) + "; else echo 'No supported Linux package manager (apt/dnf/pacman/zypper/apk/flatpak/snap) for this package' >&2; exit 1; fi"

        q = _queue_agent_cmd(data_dir, aid, f"App {act.title()}: {app['name']}", shell, cmd, actor=actor)
        results.append({"agent_id": aid, "hostname": ag.get("hostname") or aid, "status": "queued" if q.get("ok") else "failed", "command_id": q.get("command_id"), "error": q.get("error")})

    dep_rec = {
        "id": "dep_" + secrets.token_hex(5),
        "app_id": app_id,
        "app_name": app["name"],
        "action": act,
        "actor": actor,
        "ts": _now_iso(),
        "results": results,
    }
    with _LOCK:
        deploys = _read_json(data_dir / "rmm_app_deployments.json", [])
        if not isinstance(deploys, list):
            deploys = []
        deploys.append(dep_rec)
        _write_json(data_dir / "rmm_app_deployments.json", deploys[-200:])
    _audit(data_dir, f"rmm_app_{act}", actor=actor, detail=f"{app['name']} -> {len(results)} endpoint(s)")
    return {"ok": True, "deployment": dep_rec}


# ---------------------------------------------------------------------------
# 19.6 USB & Removable Media Guard / Policy Control + Manual/Auto Server Role
# ---------------------------------------------------------------------------

def set_agent_device_role(
    data_dir: Path,
    agent_id: str,
    role: str,
    locked: bool = True,
    actor: str = "admin",
) -> dict[str, Any]:
    aid = str(agent_id or "").strip()
    r_norm = str(role or "").strip().lower()
    if r_norm not in ("server", "workstation", "auto"):
        return {"ok": False, "error": "role must be 'server', 'workstation', or 'auto'"}
    with _LOCK:
        store = _load_agents(data_dir)
        ag = (store.get("agents") or {}).get(aid)
        if not isinstance(ag, dict):
            return {"ok": False, "error": f"Agent '{aid}' not found"}
        if r_norm == "auto":
            ag["role_locked"] = False
            os_s = str(ag.get("os") or "").lower()
            ag["device_role"] = "server" if any(k in os_s for k in ("server", "ubuntu", "debian", "rhel", "rocky", "alma", "centos", "proxmox")) else "workstation"
        else:
            ag["device_role"] = r_norm
            ag["role_locked"] = bool(locked)
        _save_agents(data_dir, store)
    _audit(data_dir, "rmm_set_role", actor=actor, agent_id=aid, detail=f"role={ag['device_role']} locked={ag.get('role_locked')}")
    return {"ok": True, "agent_id": aid, "device_role": ag["device_role"], "role_locked": bool(ag.get("role_locked"))}


def get_usb_policy(data_dir: Path, agent_id: str) -> dict[str, Any]:
    store = _load_agents(data_dir)
    ag = (store.get("agents") or {}).get(agent_id)
    if not isinstance(ag, dict):
        return {"ok": False, "error": f"Agent '{agent_id}' not found"}
    pol = ag.get("usb_policy") if isinstance(ag.get("usb_policy"), dict) else {}
    events = _read_json(data_dir / "rmm_usb_events.json", [])
    if not isinstance(events, list):
        events = []
    ag_evs = [e for e in events if isinstance(e, dict) and e.get("agent_id") == agent_id]
    return {
        "ok": True,
        "agent_id": agent_id,
        "device_role": str(ag.get("device_role") or "workstation"),
        "role_locked": bool(ag.get("role_locked")),
        "policy": {
            "mode": pol.get("mode") or "allow",
            "temp_grant_expires_at": pol.get("temp_grant_expires_at") or "",
            "updated_at": pol.get("updated_at") or "",
            "updated_by": pol.get("updated_by") or "",
        },
        "events": list(reversed(ag_evs[-50:])),
    }


def apply_usb_policy(
    data_dir: Path,
    agent_id: str,
    action: str,
    confirm_hid_lockout: bool = False,
    actor: str = "admin",
) -> dict[str, Any]:
    act = str(action or "").strip().lower()
    if act not in ("disable_removable", "grant_temp_30m", "enable_removable", "disable_all_usb_server"):
        return {"ok": False, "error": "Invalid USB policy action"}
    with _LOCK:
        store = _load_agents(data_dir)
        ag = (store.get("agents") or {}).get(agent_id)
        if not isinstance(ag, dict):
            return {"ok": False, "error": f"Agent '{agent_id}' not found"}
        role = str(ag.get("device_role") or "workstation").lower()
        if act == "disable_all_usb_server":
            if role != "server":
                return {"ok": False, "error": "Full USB Port Disable is strictly blocked on workstations to prevent HID keyboard/mouse lockout. Assign Server role first if this is a headless server."}
            if not confirm_hid_lockout:
                return {"ok": False, "error": "Explicit HID lockout confirmation (confirm_hid_lockout=true) is required before disabling all USB ports on a server."}

        os_k = _agent_os_kind(ag)
        expires_iso = ""
        if os_k == "windows":
            shell = "powershell"
            if act == "disable_removable":
                script = "Set-ItemProperty -Path 'HKLM:\\SYSTEM\\CurrentControlSet\\Services\\USBSTOR' -Name 'Start' -Value 4"
            elif act == "enable_removable":
                script = "Set-ItemProperty -Path 'HKLM:\\SYSTEM\\CurrentControlSet\\Services\\USBSTOR' -Name 'Start' -Value 3"
            elif act == "grant_temp_30m":
                expires_iso = datetime.fromtimestamp(time.time() + 1800, tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
                script = (
                    "Set-ItemProperty -Path 'HKLM:\\SYSTEM\\CurrentControlSet\\Services\\USBSTOR' -Name 'Start' -Value 3; "
                    "$t=(Get-Date).AddMinutes(30).ToString('HH:mm'); "
                    "schtasks /Create /TN 'LanNocUsbRelock' /SC ONCE /ST $t /TR \"powershell -NoProfile -Command Set-ItemProperty -Path 'HKLM:\\SYSTEM\\CurrentControlSet\\Services\\USBSTOR' -Name 'Start' -Value 4\" /RU SYSTEM /F"
                )
            else:
                script = "Get-PnpDevice -Class USB -Status OK | Disable-PnpDevice -Confirm:$false"
        else:
            shell = "bash"
            if act == "disable_removable":
                script = "printf 'blacklist usb-storage\\nblacklist uas\\n' > /etc/modprobe.d/lannoc-usb-block.conf && (modprobe -r usb-storage uas 2>/dev/null || true)"
            elif act == "enable_removable":
                script = "rm -f /etc/modprobe.d/lannoc-usb-block.conf && (modprobe usb-storage 2>/dev/null || true)"
            elif act == "grant_temp_30m":
                expires_iso = datetime.fromtimestamp(time.time() + 1800, tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
                script = (
                    "rm -f /etc/modprobe.d/lannoc-usb-block.conf && (modprobe usb-storage 2>/dev/null || true); "
                    "(sleep 1800 && printf 'blacklist usb-storage\\nblacklist uas\\n' > /etc/modprobe.d/lannoc-usb-block.conf && (modprobe -r usb-storage uas 2>/dev/null || true)) >/dev/null 2>&1 &"
                )
            else:
                script = "for d in /sys/bus/usb/devices/usb*; do echo 0 > \"$d/authorized_default\" 2>/dev/null || true; done"

        mode_map = {
            "disable_removable": "removable_blocked",
            "grant_temp_30m": "temp_30m_grant",
            "enable_removable": "allow",
            "disable_all_usb_server": "all_usb_disabled_server",
        }
        ag["usb_policy"] = {
            "mode": mode_map[act],
            "temp_grant_expires_at": expires_iso,
            "updated_at": _now_iso(),
            "updated_by": actor,
        }
        _save_agents(data_dir, store)

    res = _queue_agent_cmd(data_dir, agent_id, f"USB Policy: {act}", shell, script, actor=actor)
    _audit(data_dir, f"rmm_usb_{act}", actor=actor, agent_id=agent_id, detail=f"mode={mode_map[act]} expires={expires_iso}")
    return {**res, "policy": ag["usb_policy"]}


def record_usb_event(data_dir: Path, agent_id: str, event: dict[str, Any]) -> dict[str, Any]:
    ev = {
        "id": "usb_" + secrets.token_hex(4),
        "agent_id": str(agent_id or ""),
        "vid": str(event.get("vid") or ""),
        "pid": str(event.get("pid") or ""),
        "serial": str(event.get("serial") or ""),
        "product": str(event.get("product") or "USB Device"),
        "user": str(event.get("user") or ""),
        "action": str(event.get("action") or "attached"),
        "ts": _now_iso(),
    }
    with _LOCK:
        rows = _read_json(data_dir / "rmm_usb_events.json", [])
        if not isinstance(rows, list):
            rows = []
        rows.append(ev)
        _write_json(data_dir / "rmm_usb_events.json", rows[-500:])
    return {"ok": True, "event": ev}


# ---------------------------------------------------------------------------
# 19.7 macOS FileVault Recovery Key Escrow & MDM / Security Posture Check
# ---------------------------------------------------------------------------

def _fv_path(data_dir: Path) -> Path:
    return data_dir / "rmm_filevault_escrow.json"


def store_filevault_escrow(
    data_dir: Path,
    agent_id: str,
    recovery_key: str = "",
    filevault_enabled: bool = True,
    sip_enabled: bool = True,
    gatekeeper_enabled: bool = True,
    firewall_enabled: bool = True,
    mdm_enrolled: bool = False,
    mdm_vendor: str = "",
    actor: str = "agent",
) -> dict[str, Any]:
    aid = str(agent_id or "").strip()
    if not aid:
        return {"ok": False, "error": "agent_id is required"}
    rk = str(recovery_key or "").strip()
    hint = (rk[:4] + "-****-" + rk[-4:]) if len(rk) >= 8 else ("****" if rk else "")
    with _LOCK:
        db = _read_json(_fv_path(data_dir), {})
        if not isinstance(db, dict):
            db = {}
        prev = db.get(aid) if isinstance(db.get(aid), dict) else {}
        rec = {
            "agent_id": aid,
            "filevault_enabled": bool(filevault_enabled),
            "recovery_key": rk or prev.get("recovery_key") or "",
            "key_hint": hint or prev.get("key_hint") or "",
            "sip_enabled": bool(sip_enabled),
            "gatekeeper_enabled": bool(gatekeeper_enabled),
            "firewall_enabled": bool(firewall_enabled),
            "mdm_enrolled": bool(mdm_enrolled),
            "mdm_vendor": str(mdm_vendor or "").strip(),
            "updated_at": _now_iso(),
        }
        db[aid] = rec
        _write_json(_fv_path(data_dir), db)
    _audit(data_dir, "rmm_filevault_escrow", actor=actor, agent_id=aid, detail=f"fv={filevault_enabled} sip={sip_enabled} mdm={mdm_enrolled}")
    safe = {k: v for k, v in rec.items() if k != "recovery_key"}
    safe["has_escrow_key"] = bool(rec["recovery_key"])
    return {"ok": True, "posture": safe}


def reveal_filevault_key(data_dir: Path, agent_id: str, actor: str = "admin", reason: str = "") -> dict[str, Any]:
    aid = str(agent_id or "").strip()
    db = _read_json(_fv_path(data_dir), {})
    rec = db.get(aid) if isinstance(db, dict) else None
    if not isinstance(rec, dict) or not rec.get("recovery_key"):
        return {"ok": False, "error": f"No escrowed FileVault recovery key found for '{aid}'"}
    _audit(data_dir, "rmm_filevault_reveal", actor=actor, agent_id=aid, detail=f"reason={reason or 'manual_reveal'}")
    return {"ok": True, "agent_id": aid, "recovery_key": rec["recovery_key"], "updated_at": rec.get("updated_at")}


def get_macos_posture_summary(data_dir: Path) -> dict[str, Any]:
    db = _read_json(_fv_path(data_dir), {})
    items = []
    if isinstance(db, dict):
        for aid, rec in db.items():
            if not isinstance(rec, dict):
                continue
            safe = {k: v for k, v in rec.items() if k != "recovery_key"}
            safe["has_escrow_key"] = bool(rec.get("recovery_key"))
            items.append(safe)
    return {"ok": True, "items": items, "count": len(items)}


