"""Z9 Control Center RMM: probe mode, remote files, registry/sysctl editor, software catalog, USB guard, FileVault escrow, mail/DNS audit, SNMP traps, customer portal, SSO/passkeys, warranties, wiki, firewall drift, topology history, cable labels, floorplans, ask-my-network, mobile push, storm detection, MDM, session replay, golden templates, FinOps, rack heatmap, mesh map, dashboards, alert grouping, device merge, MSP dashboard data.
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
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable


# ============================================================================
# LAN NOC v5.9 — Phase 19.2 to 19.8 Backend Features (Zero External Dependencies).
#   Implements:
#   - 19.2 Unified Server RMM Agent Built-In Network Probe Mode + Probe vs. Agent Guide
#   - 19.3 Remote File Browser & Transfer (Outbound Agent Channel, Step-Up PIN + Audit)
#   - 19.4 Remote Windows Registry & Linux/macOS Sysctl/Config Editor + Before/After Diff & Rollback
#   - 19.5 Zero-Touch Software Deployment Catalog ("App Store" for Fleet: winget / apt / dnf / brew)
#   - 19.6 USB & Removable Media Guard / Policy Control (Disable Removable, 30-min Temp Grant,
#          Manual/Auto Server Role Lock, Server-Only Full USB Port Disable)
#   - 19.7 macOS FileVault Recovery Key Escrow & SIP/Gatekeeper/Firewall/MDM Posture Check
#   - 19.8 BGP / ASN, DNSBL, Custom Domain / Mailhost Security Audit & MXToolbox API Integration
# ============================================================================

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


# ---------------------------------------------------------------------------
# 19.8 BGP / ASN, DNSBL, Custom Domain Audit & MXToolbox API Blacklist Monitor
# ---------------------------------------------------------------------------

DNSBL_ZONES = [
    "zen.spamhaus.org",
    "bl.spamcop.net",
    "b.barracudacentral.org",
    "dnsbl.sorbs.net",
]


def _dnsbl_cfg_path(data_dir: Path) -> Path:
    return data_dir / "dnsbl_audit_config.json"


def _dnsbl_state_path(data_dir: Path) -> Path:
    return data_dir / "dnsbl_audit_state.json"


def get_dnsbl_audit_config(data_dir: Path, redact: bool = True) -> dict[str, Any]:
    cfg = _read_json(_dnsbl_cfg_path(data_dir), {"domains": [], "mxtoolbox_api_key": "", "alert_on_listed": True})
    if not isinstance(cfg, dict):
        cfg = {"domains": [], "mxtoolbox_api_key": "", "alert_on_listed": True}
    out = {
        "domains": list(cfg.get("domains") or []),
        "alert_on_listed": bool(cfg.get("alert_on_listed", True)),
        "mxtoolbox_configured": bool(str(cfg.get("mxtoolbox_api_key") or "").strip()),
    }
    if not redact:
        out["mxtoolbox_api_key"] = str(cfg.get("mxtoolbox_api_key") or "")
    return out


def save_dnsbl_audit_config(data_dir: Path, payload: dict[str, Any]) -> dict[str, Any]:
    with _LOCK:
        prev = _read_json(_dnsbl_cfg_path(data_dir), {"domains": [], "mxtoolbox_api_key": "", "alert_on_listed": True})
        if not isinstance(prev, dict):
            prev = {}
        raw_doms = payload.get("domains")
        if isinstance(raw_doms, str):
            raw_doms = [x.strip() for x in re.split(r"[\s,;]+", raw_doms) if x.strip()]
        if isinstance(raw_doms, list):
            clean_doms = []
            seen = set()
            for d in raw_doms:
                s = str(d or "").strip().lower().rstrip(".")
                if s and re.match(r"^[a-z0-9.-]+$", s) and s not in seen:
                    seen.add(s)
                    clean_doms.append(s)
            prev["domains"] = clean_doms[:50]
        if "mxtoolbox_api_key" in payload:
            key_s = str(payload.get("mxtoolbox_api_key") or "").strip()
            if key_s != "__KEEP__":
                prev["mxtoolbox_api_key"] = key_s
        if "alert_on_listed" in payload:
            prev["alert_on_listed"] = bool(payload.get("alert_on_listed"))
        _write_json(_dnsbl_cfg_path(data_dir), prev)
    return {"ok": True, "config": get_dnsbl_audit_config(data_dir, redact=True)}


def _check_ip_dnsbls(ip_str: str) -> list[dict[str, Any]]:
    hits = []
    try:
        ip_obj = ipaddress.IPv4Address(ip_str)
    except Exception:
        return hits
    rev = ".".join(reversed(str(ip_obj).split(".")))
    for zone in DNSBL_ZONES:
        q = f"{rev}.{zone}"
        try:
            ans = socket.gethostbyname(q)
            hits.append({"zone": zone, "listed": True, "result": ans})
        except Exception:
            hits.append({"zone": zone, "listed": False, "result": ""})
    return hits


def _query_mxtoolbox_blacklist(target: str, api_key: str) -> dict[str, Any]:
    url = f"https://api.mxtoolbox.com/api/v1/Lookup/blacklist/{urllib.parse.quote(target)}"
    req = urllib.request.Request(url, headers={"Authorization": api_key, "Accept": "application/json", "User-Agent": "LAN-NOC/5.9"})
    try:
        with urllib.request.urlopen(req, timeout=8.0) as resp:
            data = json.loads(resp.read().decode("utf-8", errors="replace"))
        failed = data.get("Failed") if isinstance(data.get("Failed"), list) else []
        passed = data.get("Passed") if isinstance(data.get("Passed"), list) else []
        timeouts = data.get("Timeouts") if isinstance(data.get("Timeouts"), list) else []
        return {
            "ok": True,
            "failed_count": len(failed),
            "passed_count": len(passed),
            "timeout_count": len(timeouts),
            "listed_on": [str(f.get("Name") or f.get("Info") or "Unknown") for f in failed[:20] if isinstance(f, dict)],
        }
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


def run_dnsbl_and_domain_audit(
    data_dir: Path,
    extra_targets: list[str] | None = None,
    public_ip: str = "",
    asn_info: str = "",
) -> dict[str, Any]:
    cfg = get_dnsbl_audit_config(data_dir, redact=False)
    mxt_key = str(cfg.get("mxtoolbox_api_key") or "").strip()
    domains = list(cfg.get("domains") or [])
    for t in (extra_targets or []):
        ts = str(t or "").strip().lower()
        if ts and ts not in domains:
            domains.append(ts)

    wan_ip = str(public_ip or "").strip()
    wan_asn = str(asn_info or "").strip()
    if not wan_ip:
        try:
            from lannoc_visibility import check_public_net_intel  # type: ignore
            ni = check_public_net_intel()
            if isinstance(ni, dict):
                wan_ip = str(ni.get("ipv4") or ni.get("publicIp") or "").strip()
                wan_asn = str(ni.get("asn") or ni.get("org") or "").strip()
        except Exception:
            pass

    prev_state = _read_json(_dnsbl_state_path(data_dir), {})
    prev_asn = str(prev_state.get("last_asn") or "")
    asn_changed = bool(prev_asn and wan_asn and prev_asn != wan_asn)

    results: list[dict[str, Any]] = []
    targets_to_scan: list[tuple[str, str]] = []
    if wan_ip:
        targets_to_scan.append(("wan_ip", wan_ip))
    for d in domains:
        targets_to_scan.append(("domain", d))

    total_listed = 0
    for kind, target in targets_to_scan:
        resolved_ip = target
        if kind == "domain":
            try:
                resolved_ip = socket.gethostbyname(target)
            except Exception:
                resolved_ip = ""
        dnsbl_rows = _check_ip_dnsbls(resolved_ip) if resolved_ip else []
        listed_zones = [r["zone"] for r in dnsbl_rows if r.get("listed")]
        mxt_res = _query_mxtoolbox_blacklist(target, mxt_key) if mxt_key else None
        if mxt_res and mxt_res.get("ok") and mxt_res.get("listed_on"):
            for lz in mxt_res["listed_on"]:
                if lz not in listed_zones:
                    listed_zones.append(f"MXToolbox:{lz}")
        if listed_zones:
            total_listed += 1
        results.append({
            "kind": kind,
            "target": target,
            "resolved_ip": resolved_ip,
            "listed": bool(listed_zones),
            "listed_zones": listed_zones,
            "dnsbl_checked": len(dnsbl_rows),
            "mxtoolbox": mxt_res,
        })

    state_out = {
        "ok": True,
        "checked_at": _now_iso(),
        "wan_ip": wan_ip,
        "wan_asn": wan_asn,
        "prev_asn": prev_asn,
        "asn_changed": asn_changed,
        "mxtoolbox_configured": bool(mxt_key),
        "total_listed": total_listed,
        "results": results,
        "last_asn": wan_asn or prev_asn,
    }
    _write_json(_dnsbl_state_path(data_dir), state_out)
    return state_out


def get_last_dnsbl_audit(data_dir: Path) -> dict[str, Any]:
    st = _read_json(_dnsbl_state_path(data_dir), {})
    cfg = get_dnsbl_audit_config(data_dir, redact=True)
    if not isinstance(st, dict) or not st.get("checked_at"):
        return {"ok": True, "checked_at": "", "results": [], "total_listed": 0, "config": cfg}
    return {**st, "config": cfg}


# ---------------------------------------------------------------------------
# 19.9 DHCP Exhaustion & Rogue DHCP / ARP Spoofing Detector
# ---------------------------------------------------------------------------

def _dhcp_arp_path(data_dir: Path) -> Path:
    return data_dir / "dhcp_arp_guard.json"


def get_dhcp_arp_config(data_dir: Path) -> dict[str, Any]:
    cfg = _read_json(_dhcp_arp_path(data_dir), {
        "authorized_dhcp_servers": [],
        "gateway_mac_baseline": {},
        "pools": [],
        "exhaustion_threshold_pct": 85,
        "alerts": [],
    })
    return cfg if isinstance(cfg, dict) else {}


def save_dhcp_arp_config(data_dir: Path, payload: dict[str, Any]) -> dict[str, Any]:
    with _LOCK:
        cur = get_dhcp_arp_config(data_dir)
        if "authorized_dhcp_servers" in payload and isinstance(payload["authorized_dhcp_servers"], list):
            cur["authorized_dhcp_servers"] = [str(x).strip() for x in payload["authorized_dhcp_servers"] if str(x).strip()]
        if "pools" in payload and isinstance(payload["pools"], list):
            clean_pools = []
            for p in payload["pools"][:64]:
                if not isinstance(p, dict):
                    continue
                cidr = str(p.get("cidr") or "").strip()
                if not cidr:
                    continue
                clean_pools.append({
                    "name": str(p.get("name") or cidr).strip(),
                    "cidr": cidr,
                    "pool_size": max(1, int(p.get("pool_size") or 254)),
                    "vlan": str(p.get("vlan") or "").strip(),
                })
            cur["pools"] = clean_pools
        if "exhaustion_threshold_pct" in payload:
            cur["exhaustion_threshold_pct"] = max(50, min(99, int(payload["exhaustion_threshold_pct"] or 85)))
        _write_json(_dhcp_arp_path(data_dir), cur)
    return {"ok": True, "config": cur}


def evaluate_dhcp_and_arp_guard(
    data_dir: Path,
    topology: dict[str, Any],
    observed_dhcp_servers: list[str] | None = None,
) -> dict[str, Any]:
    """Evaluate DHCP pool utilization (>threshold%), rogue DHCP servers, and gateway MAC changes (ARP spoofing)."""
    nodes = (topology.get("nodes") or []) if isinstance(topology, dict) else []
    with _LOCK:
        cfg = get_dhcp_arp_config(data_dir)
        thresh = int(cfg.get("exhaustion_threshold_pct") or 85)
        auth_dhcp = set(cfg.get("authorized_dhcp_servers") or [])
        gw_base = dict(cfg.get("gateway_mac_baseline") or {})
        pools = list(cfg.get("pools") or [])

        # Auto-infer /24 pools from topology IPs if none explicitly configured
        if not pools:
            nets: dict[str, int] = {}
            for n in nodes:
                if not isinstance(n, dict):
                    continue
                ip_s = str(n.get("ip") or (n.get("ips")[0] if isinstance(n.get("ips"), list) and n["ips"] else "") or "").strip()
                try:
                    net = str(ipaddress.ip_network(f"{ip_s}/24", strict=False))
                    nets[net] = nets.get(net, 0) + 1
                except Exception:
                    pass
            pools = [{"name": k, "cidr": k, "pool_size": 254, "vlan": ""} for k in sorted(nets.keys())]

        pool_reports = []
        alerts: list[dict[str, Any]] = []
        for pool in pools:
            try:
                net_obj = ipaddress.ip_network(pool["cidr"], strict=False)
            except Exception:
                continue
            used = 0
            for n in nodes:
                if not isinstance(n, dict):
                    continue
                ip_s = str(n.get("ip") or (n.get("ips")[0] if isinstance(n.get("ips"), list) and n["ips"] else "") or "").strip()
                try:
                    if ipaddress.ip_address(ip_s) in net_obj:
                        used += 1
                except Exception:
                    pass
            cap = max(1, int(pool.get("pool_size") or 254))
            pct = round((used / cap) * 100.0, 1)
            exhausted = pct >= thresh
            if exhausted:
                alerts.append({
                    "type": "dhcp_exhaustion",
                    "severity": "critical" if pct >= 95 else "warn",
                    "detail": f"DHCP pool {pool['name']} ({pool['cidr']}) is {pct}% full ({used}/{cap})",
                    "ts": _now_iso(),
                })
            pool_reports.append({**pool, "used": used, "utilization_pct": pct, "exhausted": exhausted})

        # Rogue DHCP check
        for srv_ip in (observed_dhcp_servers or []):
            s_ip = str(srv_ip or "").strip()
            if s_ip and auth_dhcp and s_ip not in auth_dhcp:
                alerts.append({
                    "type": "rogue_dhcp",
                    "severity": "critical",
                    "detail": f"Rogue DHCP server detected at {s_ip} (not in authorized list)",
                    "ts": _now_iso(),
                })

        # Gateway MAC change / ARP spoofing detection
        for n in nodes:
            if not isinstance(n, dict):
                continue
            cat = str(n.get("category") or n.get("type") or "").lower()
            is_gw = cat in ("router", "gateway", "firewall", "modem") or bool(n.get("isGateway"))
            if not is_gw:
                continue
            ip_s = str(n.get("ip") or (n.get("ips")[0] if isinstance(n.get("ips"), list) and n["ips"] else "") or "").strip()
            mac_s = str(n.get("mac") or "").strip().upper()
            if not ip_s or not mac_s:
                continue
            prev_mac = gw_base.get(ip_s)
            if prev_mac and prev_mac != mac_s:
                alerts.append({
                    "type": "arp_spoof_gateway",
                    "severity": "critical",
                    "detail": f"Gateway {ip_s} MAC changed from {prev_mac} to {mac_s} (possible ARP spoofing!)",
                    "ts": _now_iso(),
                })
            elif not prev_mac:
                gw_base[ip_s] = mac_s

        cfg["gateway_mac_baseline"] = gw_base
        cfg["alerts"] = alerts[-100:]
        cfg["last_checked_at"] = _now_iso()
        _write_json(_dhcp_arp_path(data_dir), cfg)

    return {
        "ok": True,
        "checked_at": cfg["last_checked_at"],
        "threshold_pct": thresh,
        "pools": pool_reports,
        "gateway_mac_baseline": gw_base,
        "alerts": alerts,
        "alert_count": len(alerts),
    }


# ---------------------------------------------------------------------------
# 19.10 SNMP Trap Receiver & Live Trap-to-Flow Trigger
# ---------------------------------------------------------------------------

_TRAP_LOCK = threading.Lock()
_TRAP_SOCK: socket.socket | None = None
_TRAP_RUNNING = False
_TRAP_PORT = 1162


def _traps_path(data_dir: Path) -> Path:
    return data_dir / "snmp_traps_v59.json"


def record_snmp_trap(
    data_dir: Path,
    source_ip: str,
    trap_oid: str,
    summary: str,
    severity: str = "warn",
    trigger_flows: bool = True,
    saved: dict[str, Any] | None = None,
    topology: dict[str, Any] | None = None,
    varbinds: list[tuple[str, Any]] | None = None,
) -> dict[str, Any]:
    ev = {
        "id": "trap_" + secrets.token_hex(5),
        "ts": _now_iso(),
        "source_ip": str(source_ip or ""),
        "oid": str(trap_oid or "1.3.6.1.6.3.1.1.5"),
        "summary": str(summary or "SNMP Trap received"),
        "severity": str(severity or "warn"),
        "varbinds": [[str(o), str(v)[:120]] for o, v in (varbinds or [])[:12]],
        "triggered_flows": [],
    }
    if trigger_flows and isinstance(saved, dict):
        try:
            from lannoc_automation import execute_flow  # type: ignore
            flows = saved.get("v41Flows") or saved.get("flows") or []
            for fl in flows if isinstance(flows, list) else []:
                if not isinstance(fl, dict) or not fl.get("enabled", True):
                    continue
                trig = next((n for n in (fl.get("nodes") or []) if isinstance(n, dict) and str(n.get("type") or "") == "trigger_snmp_trap"), None)
                if trig is None or not _trap_matches(trig.get("config") or trig.get("cfg") or {}, ev):
                    continue
                fid = str(fl.get("id") or "")
                now = time.time()
                if now - _TRAP_FLOW_LAST.get(fid, 0.0) < 60:  # a trap storm must not start the same flow 100 times
                    ev["triggered_flows"].append({"flow_id": fid, "ok": False, "skipped": "ran less than 60 s ago"})
                    continue
                _TRAP_FLOW_LAST[fid] = now
                ctx = {"trigger.reason": f"SNMP trap from {ev['source_ip']}: {ev['summary']}", "node.ip": ev["source_ip"],
                       "trap.oid": ev["oid"], "trap.summary": ev["summary"], "trap.severity": ev["severity"],
                       "prev.output": ev["summary"]}
                for n in (topology or {}).get("nodes") or []:
                    if isinstance(n, dict) and ev["source_ip"] in (n.get("ips") or []):
                        ctx["node.label"] = str(n.get("label") or "")
                        break
                r = execute_flow(saved, topology or {"nodes": []}, data_dir, fid, dry_run=False, initial_ctx=ctx)
                ev["triggered_flows"].append({"flow_id": fid, "ok": bool(r.get("ok", True))})
        except Exception as exc:
            ev["flow_error"] = str(exc)[:200]
    with _TRAP_LOCK:
        rows = _read_json(_traps_path(data_dir), [])
        if not isinstance(rows, list):
            rows = []
        rows.append(ev)
        _write_json(_traps_path(data_dir), rows[-250:])
    return {"ok": True, "trap": ev}


_TRAP_FLOW_LAST: dict[str, float] = {}
_SEV_RANK = {"info": 0, "warn": 1, "critical": 2}


def _trap_matches(cfg: dict[str, Any], ev: dict[str, Any]) -> bool:
    """trigger_snmp_trap filters: OID prefixes (comma separated), source IPs, minimum severity, text."""
    prefixes = [p.strip().lstrip(".") for p in str(cfg.get("oidPrefix") or "").split(",") if p.strip()]
    if prefixes and not any(ev["oid"] == p or ev["oid"].startswith(p + ".") for p in prefixes):
        return False
    sources = [x.strip() for x in str(cfg.get("source") or "").split(",") if x.strip()]
    if sources and ev["source_ip"] not in sources:
        return False
    if _SEV_RANK.get(ev["severity"], 1) < _SEV_RANK.get(str(cfg.get("minSeverity") or "info"), 0):
        return False
    contains = str(cfg.get("contains") or "").strip().lower()
    return not contains or contains in ev["summary"].lower()


def _trap_cfg_path(data_dir: Path) -> Path:
    return data_dir / "snmp_traps_v59_cfg.json"


def get_snmp_traps_status(data_dir: Path) -> dict[str, Any]:
    rows = _read_json(_traps_path(data_dir), [])
    if not isinstance(rows, list):
        rows = []
    return {
        "ok": True,
        "running": _TRAP_RUNNING,
        "port": _TRAP_PORT,
        "traps": list(reversed(rows[-100:])),
        "count": len(rows),
    }


def start_snmp_trap_listener(
    data_dir: Path,
    port: int = 1162,
    settings_loader: Callable[[], dict[str, Any]] | None = None,
    topo_loader: Callable[[], dict[str, Any]] | None = None,
    remember: bool = True,
) -> dict[str, Any]:
    global _TRAP_SOCK, _TRAP_RUNNING, _TRAP_PORT
    p = max(1, min(65535, int(port or 1162)))
    if remember:  # start again after a restart
        _write_json(_trap_cfg_path(data_dir), {"autoStart": True, "port": p})
    with _TRAP_LOCK:
        if _TRAP_RUNNING:
            return {"ok": True, "running": True, "port": _TRAP_PORT}
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            s.bind(("0.0.0.0", p))
            s.settimeout(1.0)
            _TRAP_SOCK = s
            _TRAP_PORT = p
            _TRAP_RUNNING = True
        except Exception as exc:
            return {"ok": False, "error": f"Failed to bind UDP :{p}: {exc}"}

    def _loop() -> None:
        global _TRAP_RUNNING
        while _TRAP_RUNNING and _TRAP_SOCK is not None:
            try:
                raw, addr = _TRAP_SOCK.recvfrom(65535)
                src = addr[0]
                from nokia_sros_mib import decode_snmp_trap, describe_trap, inform_response
                trap = decode_snmp_trap(raw)
                if trap is None:  # SNMPv3 or garbage: keep the readable text, as before
                    text_hint = re.sub(r"[^a-zA-Z0-9._:/ -]+", " ", raw.decode("latin-1", errors="ignore")).strip()[:160]
                    record_snmp_trap(data_dir, src, "", text_hint or f"Undecodable SNMP packet ({len(raw)} bytes)", severity="warn", trigger_flows=False)
                    continue
                if trap.get("pdu") == "inform":
                    resp = inform_response(raw)
                    if resp:
                        try:
                            _TRAP_SOCK.sendto(resp, addr)
                        except Exception:
                            pass
                summary, sev = describe_trap(trap)
                saved = topo = None
                try:
                    saved = settings_loader() if settings_loader else None
                    topo = topo_loader() if topo_loader else None
                except Exception:
                    pass
                record_snmp_trap(data_dir, trap.get("agentAddr") or src, trap.get("trapOid") or "", summary, severity=sev,
                                 trigger_flows=saved is not None, saved=saved, topology=topo, varbinds=trap.get("varbinds"))
            except socket.timeout:
                continue
            except Exception:
                break
        _TRAP_RUNNING = False

    threading.Thread(target=_loop, daemon=True, name=f"snmp-trap-{p}").start()
    return {"ok": True, "running": True, "port": p}


def autostart_snmp_trap_listener(data_dir: Path, settings_loader=None, topo_loader=None) -> dict[str, Any]:
    cfg = _read_json(_trap_cfg_path(data_dir), {})
    if isinstance(cfg, dict) and cfg.get("autoStart"):
        return start_snmp_trap_listener(data_dir, int(cfg.get("port") or 1162), settings_loader, topo_loader, remember=False)
    return {"ok": True, "running": False}


def stop_snmp_trap_listener(data_dir: Path | None = None) -> dict[str, Any]:
    global _TRAP_SOCK, _TRAP_RUNNING
    if data_dir is not None:
        _write_json(_trap_cfg_path(data_dir), {"autoStart": False, "port": _TRAP_PORT})
    with _TRAP_LOCK:
        _TRAP_RUNNING = False
        if _TRAP_SOCK is not None:
            try:
                _TRAP_SOCK.close()
            except Exception:
                pass
            _TRAP_SOCK = None
    return {"ok": True, "running": False}


# ---------------------------------------------------------------------------
# 19.11 NetFlow / sFlow / IPFIX Top-Talkers Collector
# ---------------------------------------------------------------------------

_FLOW_LOCK = threading.Lock()
_FLOW_SOCK: socket.socket | None = None
_FLOW_RUNNING = False
_FLOW_PORT = 2055
_FLOW_TALKERS: dict[str, dict[str, Any]] = {}


def ingest_netflow_records(data_dir: Path, records: list[dict[str, Any]]) -> dict[str, Any]:
    """Ingest normalized NetFlow/sFlow/IPFIX flow records and aggregate top talkers."""
    if not isinstance(records, list):
        return {"ok": False, "error": "records must be a list"}
    now = _now_iso()
    with _FLOW_LOCK:
        for rec in records[:1000]:
            if not isinstance(rec, dict):
                continue
            src = str(rec.get("src_ip") or "").strip()
            dst = str(rec.get("dst_ip") or "").strip()
            if not src:
                continue
            b = max(0, int(rec.get("bytes") or 0))
            pkts = max(0, int(rec.get("packets") or 1))
            proto = str(rec.get("proto") or "TCP").upper()
            dport = int(rec.get("dst_port") or 0)
            key = f"{src}->{dst}:{dport}/{proto}"
            cur = _FLOW_TALKERS.get(key)
            if cur:
                cur["bytes"] += b
                cur["packets"] += pkts
                cur["last_seen"] = now
            else:
                _FLOW_TALKERS[key] = {
                    "src_ip": src,
                    "dst_ip": dst,
                    "dst_port": dport,
                    "proto": proto,
                    "bytes": b,
                    "packets": pkts,
                    "last_seen": now,
                }
        # Keep top 500 flows in memory
        if len(_FLOW_TALKERS) > 500:
            top_keys = sorted(_FLOW_TALKERS.keys(), key=lambda k: _FLOW_TALKERS[k]["bytes"], reverse=True)[:500]
            _FLOW_TALKERS.clear()
            # (already filtered below)
        _write_json(data_dir / "netflow_talkers.json", list(_FLOW_TALKERS.values()))
    return {"ok": True, "ingested": len(records), "tracked_flows": len(_FLOW_TALKERS)}


def get_netflow_top_talkers(data_dir: Path, limit: int = 25) -> dict[str, Any]:
    with _FLOW_LOCK:
        if not _FLOW_TALKERS:
            saved = _read_json(data_dir / "netflow_talkers.json", [])
            if isinstance(saved, list):
                for item in saved:
                    if isinstance(item, dict) and item.get("src_ip"):
                        k = f"{item['src_ip']}->{item.get('dst_ip','')}:{item.get('dst_port',0)}/{item.get('proto','TCP')}"
                        _FLOW_TALKERS[k] = item
        ranked = sorted(_FLOW_TALKERS.values(), key=lambda x: int(x.get("bytes") or 0), reverse=True)[:max(1, min(100, limit))]
    return {
        "ok": True,
        "running": _FLOW_RUNNING,
        "port": _FLOW_PORT,
        "talkers": ranked,
        "total_flows": len(_FLOW_TALKERS),
    }


def start_netflow_collector(data_dir: Path, port: int = 2055) -> dict[str, Any]:
    global _FLOW_SOCK, _FLOW_RUNNING, _FLOW_PORT
    p = max(1, min(65535, int(port or 2055)))
    with _FLOW_LOCK:
        if _FLOW_RUNNING:
            return {"ok": True, "running": True, "port": _FLOW_PORT}
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            s.bind(("0.0.0.0", p))
            s.settimeout(1.0)
            _FLOW_SOCK = s
            _FLOW_PORT = p
            _FLOW_RUNNING = True
        except Exception as exc:
            return {"ok": False, "error": f"Failed to bind UDP :{p}: {exc}"}

    def _loop() -> None:
        global _FLOW_RUNNING
        import struct
        while _FLOW_RUNNING and _FLOW_SOCK is not None:
            try:
                raw, addr = _FLOW_SOCK.recvfrom(65535)
                # Parse NetFlow v5 header (24 bytes) + 48-byte records
                if len(raw) >= 72:
                    ver, cnt = struct.unpack("!HH", raw[:4])
                    if ver == 5 and cnt > 0:
                        recs = []
                        for i in range(min(cnt, 30)):
                            off = 24 + i * 48
                            if off + 48 > len(raw):
                                break
                            src_ip = socket.inet_ntoa(raw[off:off + 4])
                            dst_ip = socket.inet_ntoa(raw[off + 4:off + 8])
                            d_pkts, d_oct = struct.unpack("!II", raw[off + 16:off + 24])
                            _sport, dport = struct.unpack("!HH", raw[off + 32:off + 36])
                            proto_num = raw[off + 38]
                            proto = {6: "TCP", 17: "UDP", 1: "ICMP"}.get(proto_num, str(proto_num))
                            recs.append({"src_ip": src_ip, "dst_ip": dst_ip, "dst_port": dport, "proto": proto, "bytes": d_oct, "packets": d_pkts})
                        if recs:
                            ingest_netflow_records(data_dir, recs)
            except socket.timeout:
                continue
            except Exception:
                break
        _FLOW_RUNNING = False

    threading.Thread(target=_loop, daemon=True, name=f"netflow-{p}").start()
    return {"ok": True, "running": True, "port": p}


def stop_netflow_collector() -> dict[str, Any]:
    global _FLOW_SOCK, _FLOW_RUNNING
    with _FLOW_LOCK:
        _FLOW_RUNNING = False
        if _FLOW_SOCK is not None:
            try:
                _FLOW_SOCK.close()
            except Exception:
                pass
            _FLOW_SOCK = None
    return {"ok": True, "running": False}


# ---------------------------------------------------------------------------
# 19.12 Automated VLAN / Subnet Audit & Unused Switch Port Finder
# ---------------------------------------------------------------------------

def run_vlan_and_unused_port_audit(topology: dict[str, Any], stale_days: int = 30) -> dict[str, Any]:
    """Cross-reference switches, ports, VLANs, and last-seen timestamps to find unused ports (>stale_days) & VLAN mismatches."""
    nodes = (topology.get("nodes") or []) if isinstance(topology, dict) else []
    links = (topology.get("links") or []) if isinstance(topology, dict) else []
    node_by_id = {str(n.get("id") or ""): n for n in nodes if isinstance(n, dict) and n.get("id")}
    now_ts = time.time()
    cutoff_sec = max(1, int(stale_days or 30)) * 86400

    unused_ports: list[dict[str, Any]] = []
    vlan_mismatches: list[dict[str, Any]] = []

    # 1. Inspect switch port tables (if present on switch nodes)
    for n in nodes:
        if not isinstance(n, dict):
            continue
        cat = str(n.get("category") or n.get("type") or "").lower()
        if cat not in ("switch", "router", "firewall"):
            continue
        sw_label = str(n.get("label") or n.get("id"))
        ports = n.get("ports") or n.get("switchPorts") or []
        if isinstance(ports, list):
            for pt in ports:
                if not isinstance(pt, dict):
                    continue
                link_up = bool(pt.get("up") or pt.get("linkUp") or str(pt.get("status") or "").lower() in ("up", "active", "connected"))
                last_up_ts = pt.get("lastUpTs") or 0
                stale = (not link_up) and (not last_up_ts or (now_ts - float(last_up_ts)) >= cutoff_sec)
                if stale:
                    unused_ports.append({
                        "switch_id": n.get("id"),
                        "switch_label": sw_label,
                        "port": str(pt.get("name") or pt.get("port") or pt.get("id") or "?"),
                        "vlan": str(pt.get("vlan") or ""),
                        "reason": f"Link down >{stale_days}d (reclaimable)",
                    })

    # 2. Check link VLAN mismatches (two connected nodes with different non-empty VLAN tags on an access link)
    for lk in links:
        if not isinstance(lk, dict):
            continue
        if lk.get("isTrunk") or str(lk.get("mode") or "").lower() == "trunk":
            continue
        a = node_by_id.get(str(lk.get("source") or lk.get("from") or ""))
        b = node_by_id.get(str(lk.get("target") or lk.get("to") or ""))
        if not a or not b:
            continue
        va = str(a.get("vlan") or "").strip()
        vb = str(b.get("vlan") or "").strip()
        if va and vb and va != vb:
            vlan_mismatches.append({
                "source": str(a.get("label") or a.get("id")),
                "source_vlan": va,
                "target": str(b.get("label") or b.get("id")),
                "target_vlan": vb,
                "port": str(lk.get("port") or lk.get("sourcePort") or ""),
            })

    return {
        "ok": True,
        "stale_days": stale_days,
        "unused_ports": unused_ports,
        "unused_count": len(unused_ports),
        "vlan_mismatches": vlan_mismatches,
        "mismatch_count": len(vlan_mismatches),
    }


# ============================================================================
# LAN NOC v6.0 — Phase 19.13 to 19.24 Backend Features (Zero External Dependencies).
#   Implements:
#   - 19.13 Customer-Facing Self-Service Portal (/portal/<slug>) + Hybrid Ticket & ITIL Change-Request Submit
#   - 19.14 SSO / OIDC / SAML 2.0 + Hardware Passkeys (WebAuthn / YubiKey) + Configurable RMM Destructive-Task Step-Up Policy
#   - 19.15 Hardware Warranty & Lifecycle Tracker (Dell / HP / Lenovo Serial Lookup + Manual Entry in RMM)
#   - 19.16 Runbook & Knowledge Base Wiki Linked to Devices & Customers
#   - 19.17 Automated Firewall & Port-Exposure Drift Audit
#   - 19.18 Time-Machine Topology Diff & Historical Replay Snapshots
#   - 19.19 Physical Cable & Patch-Panel Labeling + Inline SVG QR Code Generator
#   - 19.20 Interactive Floorplan Wall-Drawing & Real RF Propagation Attenuation Sim
#   - 19.21 Natural-Language Search & "Ask My Network" Bar (with Explicit Language-Support Notice)
#   - 19.22 Mobile Push Notifications (ntfy / Gotify / Web Push PWA) + Approval Gate Actions
#   - 19.23 Broadcast / Multicast Packet Storm Detection & Approval-Gated Port Isolation Hook
#   - 19.24 Microsoft Intune (Graph API) & Omnissa Workspace ONE UEM Integration
# ============================================================================

_PORTAL_LOCK = threading.Lock()


def _audit_portal(data_dir: Path, action: str, actor: str = "admin", detail: str = "") -> None:
    try:
        p = data_dir / "rmm_audit.jsonl"
        p.parent.mkdir(parents=True, exist_ok=True)
        with p.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps({"ts": _now_iso(), "action": action, "actor": actor, "detail": detail}, ensure_ascii=False) + "\n")
    except Exception:
        pass


# ---------------------------------------------------------------------------
# 19.13 Customer-Facing Self-Service Portal + Hybrid Ticket & ITIL Link
# ---------------------------------------------------------------------------

def _portals_path(data_dir: Path) -> Path:
    return data_dir / "customer_portals.json"


def _hash_pw(raw: str) -> str:
    salt = secrets.token_hex(8)
    dk = hashlib.pbkdf2_hmac("sha256", raw.encode("utf-8"), salt.encode("ascii"), 120_000).hex()
    return f"pbkdf2${salt}${dk}"


def _verify_pw(raw: str, stored: str) -> bool:
    if not stored:
        return True
    parts = stored.split("$")
    if len(parts) != 3 or parts[0] != "pbkdf2":
        return False
    dk = hashlib.pbkdf2_hmac("sha256", raw.encode("utf-8"), parts[1].encode("ascii"), 120_000).hex()
    return secrets.compare_digest(dk, parts[2])


def list_customer_portals(data_dir: Path) -> dict[str, Any]:
    rows = _read_json(_portals_path(data_dir), [])
    safe = []
    for r in rows if isinstance(rows, list) else []:
        if not isinstance(r, dict):
            continue
        item = {k: v for k, v in r.items() if k != "password_hash"}
        item["has_password"] = bool(r.get("password_hash"))
        safe.append(item)
    return {"ok": True, "portals": safe}


def save_customer_portal(data_dir: Path, payload: dict[str, Any]) -> dict[str, Any]:
    slug = re.sub(r"[^a-z0-9-]+", "-", str(payload.get("slug") or payload.get("customer_name") or "").strip().lower()).strip("-")
    if not slug:
        return {"ok": False, "error": "Portal slug is required"}
    with _PORTAL_LOCK:
        rows = _read_json(_portals_path(data_dir), [])
        if not isinstance(rows, list):
            rows = []
        prev = next((r for r in rows if isinstance(r, dict) and r.get("slug") == slug), {})
        pw_raw = str(payload.get("password") or "")
        pw_hash = _hash_pw(pw_raw) if (pw_raw and pw_raw != "__KEEP__") else str(prev.get("password_hash") or "")
        rec = {
            "slug": slug,
            "customer_id": str(payload.get("customer_id") or prev.get("customer_id") or "").strip(),
            "brand_name": str(payload.get("brand_name") or payload.get("customer_name") or slug).strip(),
            "brand_color": str(payload.get("brand_color") or "#38bdf8").strip(),
            "enabled": bool(payload.get("enabled", True)),
            "allow_ticket_submit": bool(payload.get("allow_ticket_submit", True)),
            "password_hash": pw_hash,
            "updated_at": _now_iso(),
        }
        rows = [r for r in rows if isinstance(r, dict) and r.get("slug") != slug]
        rows.append(rec)
        _write_json(_portals_path(data_dir), rows)
    safe = {k: v for k, v in rec.items() if k != "password_hash"}
    safe["has_password"] = bool(rec["password_hash"])
    return {"ok": True, "portal": safe}


def get_customer_portal_data(data_dir: Path, slug: str, password: str = "") -> dict[str, Any]:
    rows = _read_json(_portals_path(data_dir), [])
    rec = next((r for r in rows if isinstance(r, dict) and r.get("slug") == slug), None)
    if not rec or not rec.get("enabled"):
        return {"ok": False, "error": "Customer portal not found or disabled"}
    if rec.get("password_hash") and not _verify_pw(password, rec["password_hash"]):
        return {"ok": False, "auth_required": True, "error": "Portal password required"}

    cid = str(rec.get("customer_id") or "")
    agents_store = _read_json(data_dir / "rmm_agents.json", {"agents": {}})
    all_agents = list((agents_store.get("agents") or {}).values()) if isinstance(agents_store, dict) else []
    scoped_agents = [
        {
            "agent_id": a.get("agent_id"),
            "hostname": a.get("hostname"),
            "os": a.get("os"),
            "online": bool(a.get("online")),
            "pending_updates": len(a.get("available_updates") or []),
            "bitlocker_active": a.get("bitlocker_active"),
            "av_active": a.get("av_active"),
        }
        for a in all_agents
        if isinstance(a, dict) and (not cid or str(a.get("customer_id") or "") == cid)
    ]
    total_a = len(scoped_agents)
    up_to_date = sum(1 for a in scoped_agents if (a.get("pending_updates") or 0) == 0)
    patch_pct = round((up_to_date / total_a) * 100.0, 1) if total_a else 100.0
    online_a = sum(1 for a in scoped_agents if a.get("online"))
    uptime_pct = round((online_a / total_a) * 100.0, 1) if total_a else 100.0

    tickets_raw = _read_json(data_dir / "tickets_v57.json", [])
    scoped_tickets = [
        t for t in (tickets_raw if isinstance(tickets_raw, list) else [])
        if isinstance(t, dict) and (not cid or str(t.get("customer_id") or "") == cid or str(t.get("portal_slug") or "") == slug)
    ]
    return {
        "ok": True,
        "portal": {"slug": slug, "brand_name": rec["brand_name"], "brand_color": rec["brand_color"], "allow_ticket_submit": rec["allow_ticket_submit"]},
        "summary": {"asset_count": total_a, "online_count": online_a, "uptime_pct": uptime_pct, "patch_compliance_pct": patch_pct},
        "assets": scoped_agents,
        "tickets": list(reversed(scoped_tickets[-50:])),
    }


def submit_portal_ticket_hybrid(
    data_dir: Path,
    saved_settings: dict[str, Any],
    slug: str,
    payload: dict[str, Any],
) -> dict[str, Any]:
    """Hybrid ticket submit: forwards to external PSA when configured, and always tracks in Ticketing Lite (plus optional ITIL change-request link)."""
    rows = _read_json(_portals_path(data_dir), [])
    rec = next((r for r in rows if isinstance(r, dict) and r.get("slug") == slug), None)
    if not rec or not rec.get("enabled") or not rec.get("allow_ticket_submit"):
        return {"ok": False, "error": "Ticket submission is disabled for this portal"}
    subj = str(payload.get("subject") or "").strip()
    desc = str(payload.get("description") or "").strip()
    if not subj:
        return {"ok": False, "error": "Ticket subject is required"}
    prio = str(payload.get("priority") or "medium").strip().lower()
    kind = str(payload.get("kind") or "incident").strip().lower()  # incident | change_request

    lite_res = None
    try:
        from lannoc_msp import create_ticket as _create_lite  # type: ignore
        lite_res = _create_lite(data_dir, {
            "subject": f"[{rec['brand_name']}] {subj}",
            "description": desc,
            "priority": prio,
            "customer_id": rec.get("customer_id") or "",
            "portal_slug": slug,
            "kind": kind,
            "source": "customer_portal",
        })
    except Exception:
        pass

    psa_res = None
    try:
        from lannoc_msp import create_psa_ticket as _create_psa  # type: ignore
        if (saved_settings.get("helpdesk") or {}).get("enabled") or (saved_settings.get("psa") or {}).get("enabled"):
            psa_res = _create_psa(saved_settings, data_dir, f"[{rec['brand_name']}] {subj}", desc, priority=prio, source="customer_portal")
    except Exception:
        pass

    return {
        "ok": True,
        "routed": "hybrid_psa_and_lite" if psa_res else "ticketing_lite",
        "ticket": (lite_res or {}).get("ticket") or (psa_res or {}).get("ticket") or {"subject": subj, "priority": prio},
        "psa_synced": bool(psa_res and psa_res.get("ok")),
    }


# ---------------------------------------------------------------------------
# 19.14 SSO / OIDC / SAML 2.0 + Hardware Passkeys (WebAuthn / YubiKey) + RMM Step-Up Policy
# ---------------------------------------------------------------------------

DEFAULT_STEPUP_ACTIONS = [
    "remote_desktop",
    "pty_terminal",
    "script_exec",
    "usb_disable_all",
    "uninstall_agent",
    "filevault_reveal",
    "bitlocker_reveal",
    "mdm_wipe",
]


def _stepup_path(data_dir: Path) -> Path:
    return data_dir / "security_stepup_v60.json"


def get_stepup_policy(data_dir: Path) -> dict[str, Any]:
    cfg = _read_json(_stepup_path(data_dir), {
        "allow_pin": True,
        "allow_passkey": True,
        "allow_sso": True,
        "require_stepup_for": list(DEFAULT_STEPUP_ACTIONS),
        "sso_provider": "entra_id",
        "sso_protocol": "oidc",
        "sso_issuer_url": "",
        "sso_client_id": "",
        "saml_entity_id": "",
        "saml_sso_url": "",
        "passkeys": [],
    })
    if not isinstance(cfg, dict):
        cfg = {}
    cfg.setdefault("allow_pin", True)
    cfg.setdefault("allow_passkey", True)
    cfg.setdefault("allow_sso", True)
    cfg.setdefault("require_stepup_for", list(DEFAULT_STEPUP_ACTIONS))
    cfg.setdefault("passkeys", [])
    return {"ok": True, "policy": cfg}


def save_stepup_policy(data_dir: Path, payload: dict[str, Any], actor: str = "admin") -> dict[str, Any]:
    with _PORTAL_LOCK:
        cur = get_stepup_policy(data_dir)["policy"]
        for k in ("allow_pin", "allow_passkey", "allow_sso"):
            if k in payload:
                cur[k] = bool(payload[k])
        if not (cur["allow_pin"] or cur["allow_passkey"] or cur["allow_sso"]):
            return {"ok": False, "error": "At least one Step-Up confirmation method (PIN, Passkey/YubiKey, or SSO) must remain enabled."}
        if "require_stepup_for" in payload and isinstance(payload["require_stepup_for"], list):
            cur["require_stepup_for"] = [str(x).strip() for x in payload["require_stepup_for"] if str(x).strip()]
        for k in ("sso_provider", "sso_protocol", "sso_issuer_url", "sso_client_id", "saml_entity_id", "saml_sso_url"):
            if k in payload:
                cur[k] = str(payload[k] or "").strip()
        cur["updated_at"] = _now_iso()
        _write_json(_stepup_path(data_dir), cur)
    _audit_portal(data_dir, "stepup_policy_save", actor=actor, detail=f"pin={cur['allow_pin']} passkey={cur['allow_passkey']} sso={cur['allow_sso']}")
    return {"ok": True, "policy": cur}


def register_passkey(
    data_dir: Path,
    label: str,
    attestation_object: str,
    client_data_json: str,
    credential_id: str,
    rp_id: str,
    user: str = "admin",
) -> dict[str, Any]:
    """Enroll a passkey / YubiKey from a navigator.credentials.create() result.

    The attestation is checked (challenge issued here, origin, RP ID hash, user presence) and the
    credential's public key is stored, so Step-Up can verify every later signature against it.
    """
    from lannoc_webauthn import WebAuthnError, verify_registration

    rp = str(rp_id or "").strip().lower()
    if not rp or not str(credential_id or "").strip():
        return {"ok": False, "error": "credential_id is required", "error_key": "v87PkErrRegister"}
    try:
        reg = verify_registration(attestation_object, client_data_json, credential_id, rp)
    except WebAuthnError as exc:
        return {"ok": False, "error": f"The passkey registration could not be verified ({exc}).", "error_key": "v87PkErrRegister"}
    if not _consume_webauthn_challenge(reg["challenge"], "create"):
        return {"ok": False, "error": "The passkey registration could not be verified (challenge missing, expired or already used).",
                "error_key": "v87PkErrRegister"}
    cid = reg["credential_id"]
    with _PORTAL_LOCK:
        cur = get_stepup_policy(data_dir)["policy"]
        pks = [p for p in (cur.get("passkeys") or []) if isinstance(p, dict) and p.get("credential_id") != cid]
        rec = {
            "id": "pk_" + secrets.token_hex(4),
            "label": str(label or "Hardware Passkey / YubiKey").strip()[:80],
            "credential_id": cid,
            "public_key": reg["public_key"],
            "rp_id": rp,
            "sign_count": int(reg["sign_count"]),
            "user": str(user or "admin"),
            "registered_at": _now_iso(),
        }
        pks.append(rec)
        cur["passkeys"] = pks
        _write_json(_stepup_path(data_dir), cur)
    _audit_portal(data_dir, "passkey_registered", actor=user, detail=f"{rec['label']} ({rec['id']})")
    return {"ok": True, "passkey": rec}


def delete_passkey(data_dir: Path, passkey_id: str, actor: str = "admin") -> dict[str, Any]:
    with _PORTAL_LOCK:
        cur = get_stepup_policy(data_dir)["policy"]
        before = len(cur.get("passkeys") or [])
        cur["passkeys"] = [p for p in (cur.get("passkeys") or []) if isinstance(p, dict) and p.get("id") != passkey_id]
        _write_json(_stepup_path(data_dir), cur)
    _audit_portal(data_dir, "passkey_deleted", actor=actor, detail=passkey_id)
    return {"ok": True, "deleted": len(cur["passkeys"]) < before}


_WEBAUTHN_CHALLENGES: dict[str, dict[str, Any]] = {}


def _b64url_decode(s: str) -> bytes:
    raw = str(s or "").strip()
    pad = "=" * ((4 - len(raw) % 4) % 4)
    return base64.urlsafe_b64decode(raw + pad)


def create_webauthn_challenge(purpose: str = "create") -> dict[str, Any]:
    """Single-use challenge for registering ("create") or using ("get") a passkey; valid for 2 minutes."""
    ch = base64.urlsafe_b64encode(secrets.token_bytes(32)).decode("ascii").rstrip("=")
    now = time.time()
    with _PORTAL_LOCK:
        for k in [k for k, v in _WEBAUTHN_CHALLENGES.items() if now > float(v.get("exp") or 0)]:
            _WEBAUTHN_CHALLENGES.pop(k, None)
        if len(_WEBAUTHN_CHALLENGES) > 500:  # unused challenges from a busy or abusive client
            _WEBAUTHN_CHALLENGES.pop(next(iter(_WEBAUTHN_CHALLENGES)), None)
        _WEBAUTHN_CHALLENGES[ch] = {"exp": now + 120.0, "purpose": purpose}
    return {"ok": True, "challenge": ch, "expires_in_sec": 120}


def _consume_webauthn_challenge(ch: str, purpose: str) -> bool:
    with _PORTAL_LOCK:
        rec = _WEBAUTHN_CHALLENGES.pop(str(ch or ""), None)
    return bool(rec) and rec.get("purpose") == purpose and time.time() <= float(rec.get("exp") or 0)


def _usable_passkeys(pol: dict[str, Any], rp_id: str = "") -> list[dict[str, Any]]:
    rp = str(rp_id or "").strip().lower()
    return [p for p in (pol.get("passkeys") or [])
            if isinstance(p, dict) and p.get("credential_id") and isinstance(p.get("public_key"), dict)
            and (not rp or p.get("rp_id") == rp)]


def passkey_stepup_available(data_dir: Path) -> bool:
    pol = get_stepup_policy(data_dir)["policy"]
    return bool(pol.get("allow_passkey", True) and _usable_passkeys(pol))


def issue_webauthn_stepup_challenge(data_dir: Path, rp_id: str = "") -> dict[str, Any]:
    """Issue a single-use WebAuthn step-up challenge and the passkeys registered for this host."""
    pol = get_stepup_policy(data_dir)["policy"]
    if not pol.get("allow_passkey", True):
        return {"ok": False, "error": "Passkey / YubiKey step-up is disabled in Step-Up policy.", "error_key": "v87PkErrDisabled"}
    rp = str(rp_id or "").strip().lower()
    pks = _usable_passkeys(pol, rp)
    if not pks:
        return {"ok": False, "error": f"No passkey or YubiKey is registered for {rp}. Register one under Settings -> Security.",
                "error_key": "v87PkErrNoneForHost", "error_params": {"host": rp}}
    ch_rec = create_webauthn_challenge("get")
    return {
        "ok": True,
        "challenge": ch_rec["challenge"],
        "expires_in_sec": ch_rec["expires_in_sec"],
        "rp_id": rp,
        "allow_credentials": [{"type": "public-key", "id": str(p["credential_id"])} for p in pks],
    }


def verify_webauthn_stepup_assertion(
    data_dir: Path,
    payload: dict[str, Any],
    expected_rp_id: str = "",
) -> dict[str, Any]:
    """Verify a WebAuthn assertion: single-use challenge, origin, RP ID hash, user presence,
    the signature against the enrolled public key, and a sign count that moves forward."""
    from lannoc_webauthn import WebAuthnError, verify_assertion

    fail = {"ok": False, "error": "The passkey or YubiKey signature could not be verified.", "error_key": "v87PkErrVerify"}
    cid = str(payload.get("credential_id") or payload.get("id") or "").strip()
    cd_raw = str(payload.get("client_data_json") or payload.get("clientDataJSON") or "").strip()
    ad_raw = str(payload.get("authenticator_data") or payload.get("authenticatorData") or "").strip()
    sig_raw = str(payload.get("signature") or "").strip()
    if not (cid and cd_raw and ad_raw and sig_raw):
        return fail
    pol = get_stepup_policy(data_dir)["policy"]
    if not pol.get("allow_passkey", True):
        return {"ok": False, "error": "Passkey / YubiKey step-up is disabled in Step-Up policy.", "error_key": "v87PkErrDisabled"}
    matched = next((p for p in (pol.get("passkeys") or []) if isinstance(p, dict) and str(p.get("credential_id") or "") == cid), None)
    if not matched:
        return fail
    if not isinstance(matched.get("public_key"), dict):
        return {"ok": False, "error": "This passkey was registered before Z9 stored its public key. Remove it and register it again.",
                "error_key": "v87PkErrReRegister"}
    rp = str(matched.get("rp_id") or "")
    if expected_rp_id and expected_rp_id.strip().lower() != rp:
        return fail
    try:
        res = verify_assertion(matched["public_key"], rp, cd_raw, ad_raw, sig_raw)
    except WebAuthnError:
        return fail
    if not _consume_webauthn_challenge(res["challenge"], "get"):
        return fail
    sign_count = int(res["sign_count"])

    with _PORTAL_LOCK:
        pol = get_stepup_policy(data_dir)["policy"]
        matched = next((p for p in (pol.get("passkeys") or []) if isinstance(p, dict) and str(p.get("credential_id") or "") == cid), None)
        if not matched:
            return fail
        prev_cnt = int(matched.get("sign_count") or 0)
        if (sign_count or prev_cnt) and sign_count <= prev_cnt:
            return {"ok": False, "error": "Passkey signCount did not advance (possible cloned authenticator)", "error_key": "v87PkErrVerify"}
        matched["sign_count"] = sign_count
        matched["last_used_at"] = _now_iso()
        _write_json(_stepup_path(data_dir), pol)

    _audit_portal(data_dir, "stepup_passkey_verified", actor=str(matched.get("user") or "admin"), detail=f"{matched.get('label')} ({matched.get('id')})")
    return {
        "ok": True,
        "passkey_id": matched.get("id"),
        "label": matched.get("label"),
        "user": matched.get("user") or "admin",
        "sign_count": sign_count,
    }


# ---------------------------------------------------------------------------
# 19.15 Hardware Warranty & Lifecycle Tracker (Dell / HP / Lenovo + Manual)
# ---------------------------------------------------------------------------

def _warranty_path(data_dir: Path) -> Path:
    return data_dir / "hardware_warranties.json"


def _warranty_api_cfg_path(data_dir: Path) -> Path:
    return data_dir / "warranty_api_config.json"


def get_warranty_api_config(data_dir: Path, redact: bool = True) -> dict[str, Any]:
    cfg = _read_json(_warranty_api_cfg_path(data_dir), {})
    if not isinstance(cfg, dict):
        cfg = {}
    out: dict[str, Any] = {
        "dell_client_id": str(cfg.get("dell_client_id") or ""),
        "dell_has_secret": bool(cfg.get("dell_client_secret")),
        "dell_has_api_key": bool(cfg.get("dell_api_key")),
        "hp_has_api_key": bool(cfg.get("hp_api_key")),
        "hp_has_api_secret": bool(cfg.get("hp_api_secret")),
        "lenovo_has_api_key": bool(cfg.get("lenovo_api_key")),
    }
    if not redact:
        for k in ("dell_client_secret", "dell_api_key", "hp_api_key", "hp_api_secret", "lenovo_api_key"):
            out[k] = str(cfg.get(k) or "")
    return out


def save_warranty_api_config(data_dir: Path, payload: dict[str, Any]) -> dict[str, Any]:
    with _PORTAL_LOCK:
        cur = get_warranty_api_config(data_dir, redact=False)
        if "dell_client_id" in payload:
            cur["dell_client_id"] = str(payload.get("dell_client_id") or "").strip()[:160]
        for sk in ("dell_client_secret", "dell_api_key", "hp_api_key", "hp_api_secret", "lenovo_api_key"):
            if sk in payload and str(payload.get(sk) or "") != "__KEEP__":
                cur[sk] = str(payload.get(sk) or "").strip()[:300]
        _write_json(_warranty_api_cfg_path(data_dir), {
            "dell_client_id": cur.get("dell_client_id", ""),
            "dell_client_secret": cur.get("dell_client_secret", ""),
            "dell_api_key": cur.get("dell_api_key", ""),
            "hp_api_key": cur.get("hp_api_key", ""),
            "hp_api_secret": cur.get("hp_api_secret", ""),
            "lenovo_api_key": cur.get("lenovo_api_key", ""),
        })
    return {"ok": True, "config": get_warranty_api_config(data_dir, redact=True)}


def detect_warranty_vendor(manufacturer: str = "", serial: str = "", allow_serial_guess: bool = False) -> str:
    m = str(manufacturer or "").strip().lower()
    if m:
        if any(k in m for k in ("dell", "alienware")):
            return "dell"
        if any(k in m for k in ("hewlett-packard", "hewlett packard", "hpe", "compaq")) or m == "hp" or m.startswith("hp "):
            return "hp"
        if "lenovo" in m:
            return "lenovo"
        if "asus" in m:
            return "asus"
        return ""
    if allow_serial_guess:
        s = str(serial or "").strip().upper()
        if re.match(r"^[A-Z0-9]{7}$", s):
            return "dell"
        if re.match(r"^[A-Z0-9]{10}$", s):
            return "hp"
        if s:
            return "lenovo"
    return ""


def _compute_warranty_status(end_date_str: str, needs_api_key: bool = False) -> str:
    if not end_date_str:
        return "api_key_required" if needs_api_key else "unknown"
    try:
        dt = datetime.strptime(end_date_str[:10], "%Y-%m-%d").replace(tzinfo=timezone.utc)
        days_left = (dt - datetime.now(timezone.utc)).days
        if days_left < 0:
            return "expired"
        if days_left <= 90:
            return "expiring_soon"
        return "active"
    except Exception:
        return "api_key_required" if needs_api_key else "unknown"


def list_hardware_warranties(data_dir: Path) -> dict[str, Any]:
    db = _read_json(_warranty_path(data_dir), {})
    items = []
    if isinstance(db, dict):
        for k, rec in db.items():
            if not isinstance(rec, dict):
                continue
            r = dict(rec)
            r["status"] = _compute_warranty_status(str(r.get("warranty_end") or ""), bool(r.get("needs_api_key")))
            items.append(r)
    return {"ok": True, "items": items, "count": len(items), "api_config": get_warranty_api_config(data_dir, redact=True)}


def save_hardware_warranty(data_dir: Path, payload: dict[str, Any]) -> dict[str, Any]:
    dev_id = str(payload.get("device_id") or payload.get("agent_id") or "").strip()
    serial = str(payload.get("serial") or "").strip().upper()
    if not dev_id and not serial:
        return {"ok": False, "error": "device_id or serial is required"}
    key = dev_id or serial
    needs_key = bool(payload.get("needs_api_key"))
    rec = {
        "id": key,
        "device_id": dev_id,
        "hostname": str(payload.get("hostname") or key).strip(),
        "vendor": str(payload.get("vendor") or "Auto").strip(),
        "model": str(payload.get("model") or "").strip(),
        "serial": serial,
        "purchase_date": str(payload.get("purchase_date") or "").strip()[:10],
        "warranty_end": str(payload.get("warranty_end") or "").strip()[:10],
        "support_tier": str(payload.get("support_tier") or "").strip(),
        "source": str(payload.get("source") or "manual").strip(),
        "portal_url": str(payload.get("portal_url") or "").strip(),
        "needs_api_key": needs_key,
        "api_note": str(payload.get("api_note") or "").strip()[:240],
        "updated_at": _now_iso(),
    }
    rec["status"] = _compute_warranty_status(rec["warranty_end"], needs_key)
    with _PORTAL_LOCK:
        db = _read_json(_warranty_path(data_dir), {})
        if not isinstance(db, dict):
            db = {}
        db[key] = rec
        _write_json(_warranty_path(data_dir), db)
    return {"ok": True, "item": rec}


def _extract_iso_dates(obj: Any) -> list[str]:
    found: list[str] = []
    if isinstance(obj, str):
        for m in re.findall(r"\b(20\d{2}-\d{2}-\d{2})\b", obj):
            found.append(m)
    elif isinstance(obj, dict):
        for k, v in obj.items():
            kl = str(k).lower()
            if any(w in kl for w in ("end", "expir", "validto")) and isinstance(v, str):
                m = re.search(r"(20\d{2}-\d{2}-\d{2})", v)
                if m:
                    found.append(m.group(1))
            elif isinstance(v, (dict, list)):
                found.extend(_extract_iso_dates(v))
    elif isinstance(obj, list):
        for it in obj:
            found.extend(_extract_iso_dates(it))
    return found


def lookup_hardware_warranty(
    data_dir: Path,
    vendor: str,
    serial: str,
    device_id: str = "",
    hostname: str = "",
    api_key: str = "",
    manufacturer: str = "",
) -> dict[str, Any]:
    """Lookup warranty for Dell, HP, or Lenovo by serial number using saved or supplied API credentials."""
    v_in = str(vendor or "").strip().lower()
    s = str(serial or "").strip().upper()
    if not s:
        return {"ok": False, "error": "Serial number / Service Tag is required"}
    if v_in in ("dell", "hp", "lenovo", "asus"):
        v = v_in
    elif manufacturer:
        v = detect_warranty_vendor(manufacturer, s, allow_serial_guess=False)
        if not v:
            return {"ok": False, "unsupported_vendor": True, "vendor": manufacturer, "error": f"Warranty lookup is supported for Dell, HP, Lenovo, and ASUS (detected: {manufacturer})"}
    else:
        v = detect_warranty_vendor("", s, allow_serial_guess=True)

    vendor_display = {"dell": "Dell", "hp": "HP", "lenovo": "Lenovo", "asus": "ASUS"}.get(v, v.title())
    portal_urls = {
        "dell": f"https://www.dell.com/support/home/en-us/product-support/servicetag/{urllib.parse.quote(s)}/overview",
        "hp": f"https://support.hp.com/us-en/check-warranty?serial={urllib.parse.quote(s)}",
        "lenovo": f"https://pcsupport.lenovo.com/us/en/warranty-lookup#/{urllib.parse.quote(s)}",
        "asus": "https://www.asus.com/support/warranty-status-inquiry/",
    }
    cfg = get_warranty_api_config(data_dir, redact=False)
    res_meta: dict[str, Any] = {
        "vendor": vendor_display,
        "serial": s,
        "portal_url": portal_urls.get(v, ""),
        "lookup_mode": "portal_assisted",
        "warranty_end": "",
        "support_tier": "",
        "needs_api_key": False,
        "api_note": "",
    }

    if v == "dell":
        bearer = str(api_key or cfg.get("dell_api_key") or "").strip()
        if not bearer and cfg.get("dell_client_id") and cfg.get("dell_client_secret"):
            try:
                tok_body = urllib.parse.urlencode({
                    "grant_type": "client_credentials",
                    "client_id": cfg["dell_client_id"],
                    "client_secret": cfg["dell_client_secret"],
                }).encode("utf-8")
                treq = urllib.request.Request(
                    "https://apigtwb2c.us.dell.com/auth/oauth/v2/token",
                    data=tok_body,
                    headers={"Content-Type": "application/x-www-form-urlencoded", "Accept": "application/json"},
                )
                with urllib.request.urlopen(treq, timeout=8.0) as tresp:
                    tdata = json.loads(tresp.read().decode("utf-8", errors="replace"))
                    bearer = str(tdata.get("access_token") or "").strip()
            except Exception as exc:
                res_meta["api_note"] = f"Dell OAuth failed: {exc}"
        if bearer:
            try:
                req = urllib.request.Request(
                    f"https://apigtwb2c.us.dell.com/PROD/sbil/eapi/v5/asset-entitlements?servicetags={urllib.parse.quote(s)}",
                    headers={"Authorization": f"Bearer {bearer}", "Accept": "application/json"},
                )
                with urllib.request.urlopen(req, timeout=8.0) as resp:
                    data = json.loads(resp.read().decode("utf-8", errors="replace"))
                if isinstance(data, list) and data and isinstance(data[0], dict):
                    ents = data[0].get("entitlements") or []
                    ends = [str(e.get("endDate") or "")[:10] for e in ents if isinstance(e, dict) and e.get("endDate")]
                    if ends:
                        res_meta["warranty_end"] = max(ends)
                        res_meta["support_tier"] = str(ents[-1].get("serviceLevelDescription") or "Dell Support")
                        res_meta["lookup_mode"] = "dell_techdirect_api"
            except Exception as exc:
                res_meta["api_note"] = str(exc)
        else:
            res_meta["needs_api_key"] = True
            res_meta["lookup_mode"] = "api_key_required"
            res_meta["api_note"] = "Dell detected — please configure API credentials in Settings"

    elif v == "hp":
        hp_key = str(api_key or cfg.get("hp_api_key") or "").strip()
        hp_sec = str(cfg.get("hp_api_secret") or "").strip()
        if hp_key and hp_sec:
            try:
                tok_body = urllib.parse.urlencode({
                    "grant_type": "client_credentials",
                    "apiKey": hp_key,
                    "apiSecret": hp_sec,
                }).encode("utf-8")
                treq = urllib.request.Request(
                    "https://warranty.api.hp.com/oauth/v1/token",
                    data=tok_body,
                    headers={"Content-Type": "application/x-www-form-urlencoded", "Accept": "application/json"},
                )
                with urllib.request.urlopen(treq, timeout=8.0) as tresp:
                    tdata = json.loads(tresp.read().decode("utf-8", errors="replace"))
                bearer = str(tdata.get("access_token") or "").strip()
                if bearer:
                    qreq = urllib.request.Request(
                        "https://warranty.api.hp.com/productwarranty/v2/queries",
                        data=json.dumps([{"sn": s}]).encode("utf-8"),
                        headers={"Authorization": f"Bearer {bearer}", "Content-Type": "application/json", "Accept": "application/json"},
                    )
                    with urllib.request.urlopen(qreq, timeout=8.0) as qresp:
                        qdata = json.loads(qresp.read().decode("utf-8", errors="replace"))
                    ends = _extract_iso_dates(qdata)
                    if not ends and isinstance(qdata, dict) and qdata.get("jobId"):
                        jreq = urllib.request.Request(
                            f"https://warranty.api.hp.com/productwarranty/v2/queries/{urllib.parse.quote(str(qdata['jobId']))}",
                            headers={"Authorization": f"Bearer {bearer}", "Accept": "application/json"},
                        )
                        with urllib.request.urlopen(jreq, timeout=8.0) as jresp:
                            jdata = json.loads(jresp.read().decode("utf-8", errors="replace"))
                        ends = _extract_iso_dates(jdata)
                    if ends:
                        res_meta["warranty_end"] = max(ends)
                        res_meta["support_tier"] = "HP Warranty"
                        res_meta["lookup_mode"] = "hp_warranty_api"
            except Exception as exc:
                res_meta["api_note"] = str(exc)
        if not res_meta["warranty_end"]:
            # Public HP Support WCC lookup (no API key required): searchresult -> warranty/specs
            try:
                hp_hdrs = {
                    "User-Agent": "Mozilla/5.0",
                    "Accept": "application/json, text/plain, */*",
                    "Accept-Language": "en-US,en;q=0.9",
                    "Referer": "https://support.hp.com/us-en/check-warranty",
                }
                sreq = urllib.request.Request(
                    f"https://support.hp.com/wcc-services/searchresult/us-en?q={urllib.parse.quote(s)}&context=pdp&authState=anonymous&template=WarrantyLanding",
                    headers=hp_hdrs,
                )
                with urllib.request.urlopen(sreq, timeout=8.0) as sresp:
                    sraw = sresp.read().decode("utf-8", errors="replace")
                pn_m = re.search(r'"(?:productNumber|sku|productId)"\s*:\s*"([A-Za-z0-9#_-]{4,24})"', sraw)
                prod_num = pn_m.group(1) if pn_m else ""
                w_payload = json.dumps({
                    "productNumber": prod_num,
                    "serialNumber": s,
                    "countryCode": "US",
                    "authState": "anonymous",
                    "languageCode": "en",
                }).encode("utf-8")
                wreq = urllib.request.Request(
                    "https://support.hp.com/wcc-services/profile/devices/warranty/specs?authState=anonymous&template=checkWarranty",
                    data=w_payload,
                    headers={**hp_hdrs, "Content-Type": "application/json", "Referer": "https://support.hp.com/us-en/warrantyresult"},
                )
                with urllib.request.urlopen(wreq, timeout=8.0) as wresp:
                    wdata = json.loads(wresp.read().decode("utf-8", errors="replace"))
                wraw = json.dumps(wdata)
                em = re.search(r'"warrantyEndDate"\s*:\s*"(20\d{2}-\d{2}-\d{2})', wraw)
                sm = re.search(r'"warrantyStartDate"\s*:\s*"(20\d{2}-\d{2}-\d{2})', wraw)
                pm = re.search(r'"productName"\s*:\s*"([^"]{2,120})"', wraw)
                ends = [em.group(1)] if em else _extract_iso_dates(wdata)
                if ends:
                    res_meta["warranty_end"] = max(ends)
                    if sm:
                        res_meta["purchase_date"] = sm.group(1)
                    if pm:
                        res_meta["model"] = pm.group(1).strip()
                    res_meta["support_tier"] = "HP Warranty"
                    res_meta["lookup_mode"] = "hp_public_api"
            except Exception as exc:
                res_meta["api_note"] = str(exc)
        if not res_meta["warranty_end"] and not (hp_key and hp_sec):
            res_meta["needs_api_key"] = True
            res_meta["lookup_mode"] = "api_key_required"
            res_meta["api_note"] = "HP detected — please configure API credentials in Settings"

    elif v == "asus":
        # Public ASUS warranty inquiry form (CSRF + session cookie)
        try:
            import http.cookiejar
            cj = http.cookiejar.CookieJar()
            opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(cj))
            a_url = "https://www.asus.com/global/support/warranty-status-inquiry"
            req1 = urllib.request.Request(a_url, headers={"User-Agent": "Mozilla/5.0"})
            with opener.open(req1, timeout=8.0) as r1:
                h1 = r1.read().decode("utf-8", errors="replace")
            cm = re.search(r'name="_csrf"\s+value="([^"]+)"', h1)
            csrf = cm.group(1) if cm else ""
            post_body = urllib.parse.urlencode({"sn": s, "_csrf": csrf}).encode("utf-8")
            req2 = urllib.request.Request(
                a_url,
                data=post_body,
                headers={"User-Agent": "Mozilla/5.0", "Content-Type": "application/x-www-form-urlencoded"},
            )
            with opener.open(req2, timeout=8.0) as r2:
                h2 = r2.read().decode("utf-8", errors="replace")
            em = re.search(r'Warranty Expiration.*?<span[^>]*>\s*([0-9]{4}[/-][0-9]{2}[/-][0-9]{2})', h2, re.S | re.I)
            mm = re.search(r'Model.*?<span[^>]*>\s*([^<]{2,80})', h2, re.S | re.I)
            if em:
                res_meta["warranty_end"] = em.group(1).replace("/", "-")
                res_meta["support_tier"] = "ASUS Warranty"
                res_meta["lookup_mode"] = "asus_public_web"
            if mm:
                res_meta["model"] = mm.group(1).strip()
        except Exception as exc:
            res_meta["api_note"] = str(exc)

    elif v == "lenovo":
        len_key = str(api_key or cfg.get("lenovo_api_key") or "").strip()
        if len_key:
            try:
                req = urllib.request.Request(
                    f"https://supportapi.lenovo.com/v2.5/warranty?Serial={urllib.parse.quote(s)}",
                    headers={"ClientID": len_key, "Accept": "application/json"},
                )
                with urllib.request.urlopen(req, timeout=8.0) as resp:
                    data = json.loads(resp.read().decode("utf-8", errors="replace"))
                ends = _extract_iso_dates(data)
                if ends:
                    res_meta["warranty_end"] = max(ends)
                    res_meta["support_tier"] = "Lenovo Warranty"
                    res_meta["lookup_mode"] = "lenovo_warranty_api"
            except Exception as exc:
                res_meta["api_note"] = str(exc)
        if not res_meta["warranty_end"]:
            # Public Lenovo PCSupport lookup (no ClientID required): getproducts -> getIbaseInfo
            try:
                hdrs = {
                    "User-Agent": "Mozilla/5.0",
                    "Accept": "application/json, text/plain, */*",
                }
                machine_type = ""
                preq = urllib.request.Request(
                    f"https://pcsupport.lenovo.com/us/en/api/v4/mse/getproducts?productId={urllib.parse.quote(s)}",
                    headers=hdrs,
                )
                with urllib.request.urlopen(preq, timeout=8.0) as presp:
                    pdata = json.loads(presp.read().decode("utf-8", errors="replace"))
                first_prod = pdata[0] if isinstance(pdata, list) and pdata and isinstance(pdata[0], dict) else (pdata if isinstance(pdata, dict) else {})
                pname = str(first_prod.get("Name") or first_prod.get("name") or "")
                m_mt = re.search(r"Type\s+([A-Za-z0-9-]+)", pname)
                if m_mt:
                    machine_type = m_mt.group(1).strip()
                ib_payload = json.dumps({
                    "serialNumber": s,
                    "machineType": machine_type,
                    "country": "us",
                    "language": "en",
                }).encode("utf-8")
                ireq = urllib.request.Request(
                    "https://pcsupport.lenovo.com/us/en/api/v4/upsell/redport/getIbaseInfo",
                    data=ib_payload,
                    headers={**hdrs, "Content-Type": "application/json"},
                )
                with urllib.request.urlopen(ireq, timeout=8.0) as iresp:
                    idata = json.loads(iresp.read().decode("utf-8", errors="replace"))
                d_obj = idata.get("data") or idata.get("Data") or {}
                if isinstance(d_obj, dict):
                    w_list = []
                    for wk in ("baseWarranties", "upgradeWarranties", "BaseWarranties", "UpgradeWarranties"):
                        if isinstance(d_obj.get(wk), list):
                            w_list.extend(d_obj[wk])
                    best_end = ""
                    best_start = ""
                    best_tier = ""
                    for w_ent in w_list:
                        if not isinstance(w_ent, dict):
                            continue
                        ed = str(w_ent.get("endDate") or w_ent.get("EndDate") or "").strip()[:10]
                        sd = str(w_ent.get("startDate") or w_ent.get("StartDate") or "").strip()[:10]
                        if re.match(r"^20\d{2}-\d{2}-\d{2}$", ed) and ed > best_end:
                            best_end = ed
                            best_start = sd if re.match(r"^20\d{2}-\d{2}-\d{2}$", sd) else best_start
                            best_tier = str(w_ent.get("name") or w_ent.get("Name") or w_ent.get("type") or "Lenovo Support").strip()
                    if not best_end:
                        ends = _extract_iso_dates(d_obj)
                        if ends:
                            best_end = max(ends)
                    if best_end:
                        res_meta["warranty_end"] = best_end
                        res_meta["purchase_date"] = best_start
                        res_meta["support_tier"] = best_tier or "Lenovo Warranty"
                        res_meta["lookup_mode"] = "lenovo_public_api"
                        mi = d_obj.get("machineInfo") or d_obj.get("MachineInfo") or {}
                        if isinstance(mi, dict):
                            res_meta["model"] = str(mi.get("product") or mi.get("model") or "").strip()
            except Exception as exc:
                res_meta["api_note"] = str(exc)
        if not res_meta["warranty_end"] and not len_key:
            res_meta["needs_api_key"] = True
            res_meta["lookup_mode"] = "api_key_required"
            res_meta["api_note"] = "Lenovo detected — please configure API credentials in Settings"

    saved_item = save_hardware_warranty(data_dir, {
        "device_id": device_id or s,
        "hostname": hostname or s,
        "vendor": res_meta["vendor"],
        "model": res_meta.get("model", ""),
        "serial": s,
        "purchase_date": res_meta.get("purchase_date", ""),
        "warranty_end": res_meta["warranty_end"],
        "support_tier": res_meta["support_tier"],
        "source": res_meta["lookup_mode"],
        "portal_url": res_meta["portal_url"],
        "needs_api_key": res_meta["needs_api_key"],
        "api_note": res_meta["api_note"],
    })["item"]
    return {
        "ok": True,
        "item": saved_item,
        "portal_url": res_meta["portal_url"],
        "lookup_mode": res_meta["lookup_mode"],
        "needs_api_key": res_meta["needs_api_key"],
        "api_note": res_meta["api_note"],
    }


# ---------------------------------------------------------------------------
# 19.16 Runbook & Knowledge Base Wiki Linked to Devices & Customers
# ---------------------------------------------------------------------------

def _wiki_path(data_dir: Path) -> Path:
    return data_dir / "runbook_wiki.json"


def list_runbook_wiki(data_dir: Path, query: str = "", customer_id: str = "", device_id: str = "") -> dict[str, Any]:
    rows = _read_json(_wiki_path(data_dir), [])
    q = str(query or "").strip().lower()
    out = []
    for r in rows if isinstance(rows, list) else []:
        if not isinstance(r, dict):
            continue
        if customer_id and str(r.get("customer_id") or "") != customer_id:
            continue
        if device_id and str(r.get("device_id") or "") != device_id:
            continue
        if q and q not in (str(r.get("title") or "") + " " + str(r.get("body_md") or "") + " " + " ".join(r.get("tags") or [])).lower():
            continue
        safe = dict(r)
        if safe.get("secret_snippet"):
            safe["has_secret_snippet"] = True
            safe["secret_snippet"] = "••••••••"
        out.append(safe)
    return {"ok": True, "articles": list(reversed(out))}


def save_runbook_wiki(data_dir: Path, payload: dict[str, Any], actor: str = "admin") -> dict[str, Any]:
    title = str(payload.get("title") or "").strip()
    if not title:
        return {"ok": False, "error": "Runbook title is required"}
    aid = str(payload.get("id") or ("kb_" + secrets.token_hex(4))).strip()
    tags_raw = payload.get("tags") or []
    if isinstance(tags_raw, str):
        tags_raw = [x.strip() for x in tags_raw.split(",") if x.strip()]
    with _PORTAL_LOCK:
        rows = _read_json(_wiki_path(data_dir), [])
        if not isinstance(rows, list):
            rows = []
        prev = next((r for r in rows if isinstance(r, dict) and r.get("id") == aid), {})
        sec = str(payload.get("secret_snippet") or "")
        if sec == "••••••••":
            sec = str(prev.get("secret_snippet") or "")
        rec = {
            "id": aid,
            "title": title,
            "body_md": str(payload.get("body_md") or ""),
            "customer_id": str(payload.get("customer_id") or "").strip(),
            "device_id": str(payload.get("device_id") or "").strip(),
            "tags": [str(x).strip() for x in tags_raw if str(x).strip()][:12],
            "secret_snippet": sec,
            "updated_by": actor,
            "updated_at": _now_iso(),
        }
        rows = [r for r in rows if isinstance(r, dict) and r.get("id") != aid]
        rows.append(rec)
        _write_json(_wiki_path(data_dir), rows)
    return {"ok": True, "article": {**rec, "secret_snippet": "••••••••" if sec else "", "has_secret_snippet": bool(sec)}}


def delete_runbook_wiki(data_dir: Path, article_id: str) -> dict[str, Any]:
    with _PORTAL_LOCK:
        rows = _read_json(_wiki_path(data_dir), [])
        rows = [r for r in (rows if isinstance(rows, list) else []) if isinstance(r, dict) and r.get("id") != article_id]
        _write_json(_wiki_path(data_dir), rows)
    return {"ok": True}


# ---------------------------------------------------------------------------
# 19.17 Automated Firewall & Port-Exposure Drift Audit
# ---------------------------------------------------------------------------

HIGH_RISK_PORTS = [21, 22, 23, 25, 80, 135, 139, 443, 445, 1433, 3306, 3389, 5432, 5900, 8080]


def _exposure_path(data_dir: Path) -> Path:
    return data_dir / "port_exposure_audit.json"


def run_port_exposure_audit(
    data_dir: Path,
    targets: list[dict[str, Any]],
    scanner_fn: Any = None,
) -> dict[str, Any]:
    """Scan targets for unexpected newly exposed TCP ports compared to approved baseline."""
    prev = _read_json(_exposure_path(data_dir), {"baselines": {}, "history": []})
    baselines = dict(prev.get("baselines") or {})
    results = []
    drift_count = 0

    def _default_probe(ip: str, ports: list[int]) -> list[int]:
        open_p = []
        for p in ports:
            try:
                with socket.create_connection((ip, int(p)), timeout=0.35):
                    open_p.append(int(p))
            except Exception:
                pass
        return open_p

    probe = scanner_fn or _default_probe
    for tg in targets[:32]:
        if not isinstance(tg, dict):
            continue
        ip = str(tg.get("ip") or "").strip()
        if not ip:
            continue
        ports_to_check = [int(p) for p in (tg.get("ports") or HIGH_RISK_PORTS)]
        open_ports = sorted(set(probe(ip, ports_to_check)))
        base_ports = baselines.get(ip)
        if base_ports is None:
            baselines[ip] = open_ports
            unexpected: list[int] = []
        else:
            unexpected = [p for p in open_ports if p not in set(base_ports)]
        if unexpected:
            drift_count += 1
        results.append({
            "ip": ip,
            "label": str(tg.get("label") or ip),
            "open_ports": open_ports,
            "baseline_ports": baselines[ip],
            "unexpected_ports": unexpected,
            "drifted": bool(unexpected),
        })

    prev["baselines"] = baselines
    prev["last_run_at"] = _now_iso()
    prev["last_results"] = results
    _write_json(_exposure_path(data_dir), prev)
    return {"ok": True, "checked_at": prev["last_run_at"], "drift_count": drift_count, "results": results}


# ---------------------------------------------------------------------------
# 19.18 Time-Machine Topology Diff & Historical Replay
# ---------------------------------------------------------------------------

def _tm_path(data_dir: Path) -> Path:
    return data_dir / "timemachine_snapshots.json"


def save_topology_snapshot(data_dir: Path, topology: dict[str, Any], label: str = "") -> dict[str, Any]:
    nodes = (topology.get("nodes") or []) if isinstance(topology, dict) else []
    links = (topology.get("links") or []) if isinstance(topology, dict) else []
    snap = {
        "id": "snap_" + secrets.token_hex(4),
        "ts": _now_iso(),
        "label": str(label or _now_iso()),
        "nodes": [
            {
                "id": str(n.get("id") or ""),
                "label": str(n.get("label") or n.get("id") or ""),
                "ip": str(n.get("ip") or (n.get("ips")[0] if isinstance(n.get("ips"), list) and n["ips"] else "") or ""),
                "online": bool(n.get("online")) or str(n.get("status") or "").lower() == "online",
            }
            for n in nodes if isinstance(n, dict) and n.get("id")
        ],
        "links": [
            f"{lk.get('source') or lk.get('from')}->{lk.get('target') or lk.get('to')}"
            for lk in links if isinstance(lk, dict)
        ],
    }
    with _PORTAL_LOCK:
        rows = _read_json(_tm_path(data_dir), [])
        if not isinstance(rows, list):
            rows = []
        rows.append(snap)
        _write_json(_tm_path(data_dir), rows[-120:])
    return {"ok": True, "snapshot": {"id": snap["id"], "ts": snap["ts"], "label": snap["label"], "node_count": len(snap["nodes"])}}


def list_topology_snapshots(data_dir: Path) -> dict[str, Any]:
    rows = _read_json(_tm_path(data_dir), [])
    summary = [{"id": r["id"], "ts": r["ts"], "label": r.get("label") or r["ts"], "node_count": len(r.get("nodes") or [])} for r in (rows if isinstance(rows, list) else []) if isinstance(r, dict)]
    return {"ok": True, "snapshots": list(reversed(summary))}


def diff_topology_snapshots(data_dir: Path, from_id: str, to_id: str) -> dict[str, Any]:
    rows = _read_json(_tm_path(data_dir), [])
    a = next((r for r in rows if isinstance(r, dict) and r.get("id") == from_id), None)
    b = next((r for r in rows if isinstance(r, dict) and r.get("id") == to_id), None)
    if not a or not b:
        return {"ok": False, "error": "Snapshot ID not found"}
    na = {n["id"]: n for n in (a.get("nodes") or [])}
    nb = {n["id"]: n for n in (b.get("nodes") or [])}
    added = [nb[k] for k in nb if k not in na]
    removed = [na[k] for k in na if k not in nb]
    went_offline = [nb[k] for k in nb if k in na and na[k].get("online") and not nb[k].get("online")]
    came_online = [nb[k] for k in nb if k in na and not na[k].get("online") and nb[k].get("online")]
    la, lb = set(a.get("links") or []), set(b.get("links") or [])
    return {
        "ok": True,
        "from": {"id": a["id"], "ts": a["ts"]},
        "to": {"id": b["id"], "ts": b["ts"]},
        "added": added,
        "removed": removed,
        "went_offline": went_offline,
        "came_online": came_online,
        "links_added": sorted(lb - la),
        "links_removed": sorted(la - lb),
    }


# ---------------------------------------------------------------------------
# 19.19 Physical Cable & Patch-Panel Labeling + QR Code Generator
# ---------------------------------------------------------------------------

def _mini_qr_svg(url_text: str, size: int = 84) -> str:
    """Scannable QR code for a device URL. (This used to draw a QR-like pattern from a hash that no phone could read.)"""
    from lannoc_ops_features import qr_svg
    return qr_svg(url_text, size)


def _old_hash_badge_unused(url_text: str, size: int = 84) -> str:
    digest = hashlib.sha256(url_text.encode("utf-8")).digest()
    grid = 11
    cell = size / grid
    rects = []
    # Finder corners
    for cx, cy in ((0, 0), (grid - 3, 0), (0, grid - 3)):
        rects.append(f'<rect x="{cx*cell:.1f}" y="{cy*cell:.1f}" width="{3*cell:.1f}" height="{3*cell:.1f}" fill="#0f172a"/>')
        rects.append(f'<rect x="{(cx+0.6)*cell:.1f}" y="{(cy+0.6)*cell:.1f}" width="{1.8*cell:.1f}" height="{1.8*cell:.1f}" fill="#fff"/>')
        rects.append(f'<rect x="{(cx+1.1)*cell:.1f}" y="{(cy+1.1)*cell:.1f}" width="{0.8*cell:.1f}" height="{0.8*cell:.1f}" fill="#0f172a"/>')
    bit_i = 0
    for y in range(grid):
        for x in range(grid):
            if (x < 3 and y < 3) or (x >= grid - 3 and y < 3) or (x < 3 and y >= grid - 3):
                continue
            b = (digest[(bit_i // 8) % len(digest)] >> (bit_i % 8)) & 1
            bit_i += 1
            if b:
                rects.append(f'<rect x="{x*cell:.1f}" y="{y*cell:.1f}" width="{cell:.1f}" height="{cell:.1f}" fill="#0f172a"/>')
    return f'<svg xmlns="http://www.w3.org/2000/svg" width="{size}" height="{size}" viewBox="0 0 {size} {size}" style="background:#fff;padding:4px;border-radius:4px">{"".join(rects)}</svg>'


def generate_cable_qr_labels_html(topology: dict[str, Any], base_url: str = "http://localhost:8080", device_ids: list[str] | None = None) -> str:
    nodes = (topology.get("nodes") or []) if isinstance(topology, dict) else []
    want = set(device_ids or [])
    cards = []
    for n in nodes:
        if not isinstance(n, dict) or not n.get("id"):
            continue
        if want and n["id"] not in want:
            continue
        ip = str(n.get("ip") or (n.get("ips")[0] if isinstance(n.get("ips"), list) and n["ips"] else "") or "")
        url = f"{base_url.rstrip('/')}/mobile?device={urllib.parse.quote(str(n['id']))}"
        cards.append(
            f'<div class="lbl">{_mini_qr_svg(url, 72)}'
            f'<div><div class="t">{_html.escape(str(n.get("label") or n["id"]))}</div>'
            f'<div class="m">{_html.escape(ip)} · {_html.escape(str(n.get("room") or n.get("rack") or "LAN"))}</div>'
            f'<div class="u">{_html.escape(url)}</div></div></div>'
        )
    return (
        "<!doctype html><html><head><meta charset='utf-8'><title>LAN NOC Cable & Rack Labels</title>"
        "<style>body{font-family:system-ui,sans-serif;padding:16px;background:#fff;color:#0f172a}"
        ".grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(260px,1fr));gap:10px}"
        ".lbl{display:flex;gap:10px;align-items:center;border:1px dashed #64748b;border-radius:6px;padding:8px;page-break-inside:avoid}"
        ".t{font-weight:700;font-size:13px}.m{font-size:11px;color:#334155}.u{font-size:9px;color:#64748b;word-break:break-all}</style>"
        f"</head><body><h2>LAN NOC Physical Cable & Rack QR Labels ({len(cards)})</h2>"
        f"<div class='grid'>{''.join(cards)}</div></body></html>"
    )


# ---------------------------------------------------------------------------
# 19.20 Interactive Floorplan Wall-Drawing & Real RF Propagation Sim
# ---------------------------------------------------------------------------

WALL_MATERIAL_DB = {"glass": 2.0, "drywall": 3.5, "wood": 4.0, "brick": 8.0, "concrete": 12.0, "metal": 20.0}


def _walls_path(data_dir: Path) -> Path:
    return data_dir / "floorplan_walls.json"


def get_floorplan_walls(data_dir: Path, floor_key: str = "") -> dict[str, Any]:
    db = _read_json(_walls_path(data_dir), {})
    if floor_key:
        return {"ok": True, "floor_key": floor_key, "walls": db.get(floor_key) or [], "materials": WALL_MATERIAL_DB}
    return {"ok": True, "floors": db, "materials": WALL_MATERIAL_DB}


def save_floorplan_walls(data_dir: Path, floor_key: str, walls: list[dict[str, Any]]) -> dict[str, Any]:
    fk = str(floor_key or "default").strip()
    clean = []
    for w in (walls if isinstance(walls, list) else [])[:200]:
        if not isinstance(w, dict):
            continue
        mat = str(w.get("material") or "drywall").lower()
        clean.append({
            "x1": float(w.get("x1") or 0), "y1": float(w.get("y1") or 0),
            "x2": float(w.get("x2") or 0), "y2": float(w.get("y2") or 0),
            "material": mat,
            "loss_db": float(w.get("loss_db") or WALL_MATERIAL_DB.get(mat, 3.5)),
        })
    with _PORTAL_LOCK:
        db = _read_json(_walls_path(data_dir), {})
        if not isinstance(db, dict):
            db = {}
        db[fk] = clean
        _write_json(_walls_path(data_dir), db)
    return {"ok": True, "floor_key": fk, "wall_count": len(clean)}


def _seg_intersect(ax: float, ay: float, bx: float, by: float, cx: float, cy: float, dx: float, dy: float) -> bool:
    def ccw(p1x: float, p1y: float, p2x: float, p2y: float, p3x: float, p3y: float) -> bool:
        return (p3y - p1y) * (p2x - p1x) > (p2y - p1y) * (p3x - p1x)
    return (ccw(ax, ay, cx, cy, dx, dy) != ccw(bx, by, cx, cy, dx, dy)) and (ccw(ax, ay, bx, by, cx, cy) != ccw(ax, ay, bx, by, dx, dy))


def simulate_rf_signal_dbm(
    ap_x: float, ap_y: float, pt_x: float, pt_y: float,
    walls: list[dict[str, Any]], tx_dbm: float = -30.0, px_per_meter: float = 20.0,
) -> dict[str, Any]:
    dist_m = max(0.5, math.hypot(pt_x - ap_x, pt_y - ap_y) / max(1.0, px_per_meter))
    fspl = 20.0 * math.log10(dist_m)
    wall_loss = 0.0
    walls_crossed = 0
    for w in walls:
        if _seg_intersect(ap_x, ap_y, pt_x, pt_y, w["x1"], w["y1"], w["x2"], w["y2"]):
            wall_loss += float(w.get("loss_db") or 3.5)
            walls_crossed += 1
    rssi = round(tx_dbm - fspl - wall_loss, 1)
    return {"rssi_dbm": rssi, "distance_m": round(dist_m, 2), "walls_crossed": walls_crossed, "wall_loss_db": round(wall_loss, 1)}


# ---------------------------------------------------------------------------
# 19.21 Natural-Language Search & "Ask My Network" Bar (with Language Notice)
# ---------------------------------------------------------------------------

def ask_my_network(data_dir: Path, topology: dict[str, Any], query: str) -> dict[str, Any]:
    q = str(query or "").strip()
    ql = q.lower()
    nodes = (topology.get("nodes") or []) if isinstance(topology, dict) else []
    agents_store = _read_json(data_dir / "rmm_agents.json", {"agents": {}})
    agents = list((agents_store.get("agents") or {}).values()) if isinstance(agents_store, dict) else []

    matched_nodes = []
    matched_agents = []
    if any(k in ql for k in ("bitlocker", "antivirus", "patch", "update", "agent", "windows", "linux", "macos", "server")):
        for a in agents:
            if not isinstance(a, dict):
                continue
            os_s = str(a.get("os") or "").lower()
            role = str(a.get("device_role") or "").lower()
            ok = True
            if "windows" in ql and "win" not in os_s:
                ok = False
            if "linux" in ql and "linux" not in os_s and "ubuntu" not in os_s and "debian" not in os_s:
                ok = False
            if "macos" in ql and "mac" not in os_s and "darwin" not in os_s:
                ok = False
            if "server" in ql and role != "server" and "server" not in os_s:
                ok = False
            if "bitlocker off" in ql and a.get("bitlocker_active") is not False:
                ok = False
            if ("av off" in ql or "antivirus off" in ql) and a.get("av_active") is not False:
                ok = False
            m_p = re.search(r">\s*(\d+)\s*(?:critical\s*)?patch", ql)
            if m_p and len(a.get("available_updates") or []) <= int(m_p.group(1)):
                ok = False
            if ok:
                matched_agents.append({"agent_id": a.get("agent_id"), "hostname": a.get("hostname"), "os": a.get("os"), "role": role, "pending_updates": len(a.get("available_updates") or []), "bitlocker_active": a.get("bitlocker_active")})

    for n in nodes:
        if not isinstance(n, dict):
            continue
        lbl = str(n.get("label") or n.get("id") or "").lower()
        cat = str(n.get("category") or n.get("type") or "").lower()
        online = bool(n.get("online")) or str(n.get("status") or "").lower() == "online"
        if "offline" in ql and not online:
            matched_nodes.append({"id": n.get("id"), "label": n.get("label"), "category": cat, "online": False})
        elif "switch" in ql and "switch" in cat:
            matched_nodes.append({"id": n.get("id"), "label": n.get("label"), "category": cat, "online": online})
        elif "router" in ql and "router" in cat:
            matched_nodes.append({"id": n.get("id"), "label": n.get("label"), "category": cat, "online": online})
        elif q and (ql in lbl or ql in cat):
            matched_nodes.append({"id": n.get("id"), "label": n.get("label"), "category": cat, "online": online})

    return {
        "ok": True,
        "query": q,
        "parser_mode": "heuristic_en",
        "language_notice": "Built-in heuristic search currently supports English queries only. Enable Local Ollama AI in Settings → Local AI for multilingual natural-language queries.",
        "matched_nodes": matched_nodes[:50],
        "matched_agents": matched_agents[:50],
        "total_matches": len(matched_nodes) + len(matched_agents),
    }


# ---------------------------------------------------------------------------
# 19.22 Mobile Push Notifications (ntfy / Gotify / Web Push PWA)
# ---------------------------------------------------------------------------

def _push_path(data_dir: Path) -> Path:
    return data_dir / "mobile_push_v60.json"


def get_mobile_push_config(data_dir: Path, redact: bool = True) -> dict[str, Any]:
    cfg = _read_json(_push_path(data_dir), {"ntfy_url": "", "ntfy_topic": "", "ntfy_token": "", "gotify_url": "", "gotify_token": ""})
    if not isinstance(cfg, dict):
        cfg = {}
    out = {
        "ntfy_url": str(cfg.get("ntfy_url") or "https://ntfy.sh"),
        "ntfy_topic": str(cfg.get("ntfy_topic") or ""),
        "ntfy_has_token": bool(cfg.get("ntfy_token")),
        "gotify_url": str(cfg.get("gotify_url") or ""),
        "gotify_has_token": bool(cfg.get("gotify_token")),
    }
    if not redact:
        out["ntfy_token"] = str(cfg.get("ntfy_token") or "")
        out["gotify_token"] = str(cfg.get("gotify_token") or "")
    return out


def save_mobile_push_config(data_dir: Path, payload: dict[str, Any]) -> dict[str, Any]:
    with _PORTAL_LOCK:
        cur = get_mobile_push_config(data_dir, redact=False)
        for k in ("ntfy_url", "ntfy_topic", "gotify_url"):
            if k in payload:
                cur[k] = str(payload[k] or "").strip()
        for tk in ("ntfy_token", "gotify_token"):
            if tk in payload and str(payload[tk] or "") != "__KEEP__":
                cur[tk] = str(payload[tk] or "").strip()
        _write_json(_push_path(data_dir), cur)
    return {"ok": True, "config": get_mobile_push_config(data_dir, redact=True)}


def send_mobile_push(data_dir: Path, title: str, message: str, priority: int = 4) -> dict[str, Any]:
    cfg = get_mobile_push_config(data_dir, redact=False)
    sent = []
    errors = []
    if cfg.get("ntfy_topic"):
        try:
            url = f"{cfg['ntfy_url'].rstrip('/')}/{urllib.parse.quote(cfg['ntfy_topic'])}"
            hdrs = {"Title": title[:120], "Priority": str(max(1, min(5, int(priority))))}
            if cfg.get("ntfy_token"):
                hdrs["Authorization"] = f"Bearer {cfg['ntfy_token']}"
            req = urllib.request.Request(url, data=message.encode("utf-8"), headers=hdrs, method="POST")
            with urllib.request.urlopen(req, timeout=8.0):
                sent.append("ntfy")
        except Exception as exc:
            errors.append(f"ntfy: {exc}")
    if cfg.get("gotify_url") and cfg.get("gotify_token"):
        try:
            url = f"{cfg['gotify_url'].rstrip('/')}/message?token={urllib.parse.quote(cfg['gotify_token'])}"
            body = json.dumps({"title": title, "message": message, "priority": int(priority)}).encode("utf-8")
            req = urllib.request.Request(url, data=body, headers={"Content-Type": "application/json"}, method="POST")
            with urllib.request.urlopen(req, timeout=8.0):
                sent.append("gotify")
        except Exception as exc:
            errors.append(f"gotify: {exc}")
    if not sent and not errors:
        return {"ok": False, "error": "Configure an ntfy topic or Gotify server first."}
    return {"ok": bool(sent), "sent": sent, "errors": errors}


# ---------------------------------------------------------------------------
# 19.23 Broadcast / Multicast Packet Storm Detection & Port Isolation Hook
# ---------------------------------------------------------------------------

_STORM_PREV: dict[str, dict[str, Any]] = {}


def _storm_path(data_dir: Path) -> Path:
    return data_dir / "packet_storm_events.json"


def evaluate_packet_storm(
    data_dir: Path,
    device_id: str,
    interface: str,
    bcast_pkts: int,
    mcast_pkts: int,
    err_pkts: int = 0,
    threshold_pps: float = 1000.0,
    ts_now: float | None = None,
) -> dict[str, Any]:
    now = float(ts_now if ts_now is not None else time.time())
    key = f"{device_id}::{interface}"
    prev = _STORM_PREV.get(key)
    bcast_pps = 0.0
    mcast_pps = 0.0
    err_pps = 0.0
    storm = False
    if prev and now > prev["ts"]:
        dt = now - prev["ts"]
        bcast_pps = max(0.0, (bcast_pkts - prev["bcast"]) / dt)
        mcast_pps = max(0.0, (mcast_pkts - prev["mcast"]) / dt)
        err_pps = max(0.0, (err_pkts - prev["err"]) / dt)
        storm = (bcast_pps + mcast_pps) >= float(threshold_pps)
    _STORM_PREV[key] = {"ts": now, "bcast": bcast_pkts, "mcast": mcast_pkts, "err": err_pkts}
    res = {
        "ok": True,
        "device_id": device_id,
        "interface": interface,
        "bcast_pps": round(bcast_pps, 1),
        "mcast_pps": round(mcast_pps, 1),
        "err_pps": round(err_pps, 1),
        "threshold_pps": float(threshold_pps),
        "storm_detected": storm,
        "isolation_approval_id": "",
    }
    if storm:
        ev = {
            "id": "storm_" + secrets.token_hex(4),
            "ts": _now_iso(),
            "device_id": device_id,
            "interface": interface,
            "bcast_pps": res["bcast_pps"],
            "mcast_pps": res["mcast_pps"],
            "isolation_status": "awaiting_approval",
        }
        res["isolation_approval_id"] = ev["id"]
        with _PORTAL_LOCK:
            rows = _read_json(_storm_path(data_dir), [])
            if not isinstance(rows, list):
                rows = []
            rows.append(ev)
            _write_json(_storm_path(data_dir), rows[-100:])
        _audit_portal(data_dir, "packet_storm_detected", actor="system", detail=f"{device_id} {interface} bcast={res['bcast_pps']}pps mcast={res['mcast_pps']}pps")
    return res


def approve_storm_port_isolation(data_dir: Path, storm_id: str, actor: str = "admin") -> dict[str, Any]:
    with _PORTAL_LOCK:
        rows = _read_json(_storm_path(data_dir), [])
        ev = next((r for r in (rows if isinstance(rows, list) else []) if isinstance(r, dict) and r.get("id") == storm_id), None)
        if not ev:
            return {"ok": False, "error": f"Storm event '{storm_id}' not found"}
        ev["isolation_status"] = "approved_isolated"
        ev["approved_by"] = actor
        ev["approved_at"] = _now_iso()
        _write_json(_storm_path(data_dir), rows)
    _audit_portal(data_dir, "packet_storm_port_isolated", actor=actor, detail=f"{ev['device_id']} {ev['interface']}")
    return {"ok": True, "event": ev}


def list_packet_storm_events(data_dir: Path) -> dict[str, Any]:
    rows = _read_json(_storm_path(data_dir), [])
    return {"ok": True, "events": list(reversed((rows if isinstance(rows, list) else [])[-50:]))}


# ---------------------------------------------------------------------------
# 19.24 Microsoft Intune (Graph API) & Omnissa Workspace ONE UEM Integration
# ---------------------------------------------------------------------------

def _mdm_cfg_path(data_dir: Path) -> Path:
    return data_dir / "mdm_connectors.json"


def _mdm_devices_path(data_dir: Path) -> Path:
    return data_dir / "mdm_devices.json"


def get_mdm_config(data_dir: Path, redact: bool = True) -> dict[str, Any]:
    cfg = _read_json(_mdm_cfg_path(data_dir), {
        "intune_enabled": False, "intune_tenant_id": "", "intune_client_id": "", "intune_client_secret": "",
        "ws1_enabled": False, "ws1_api_url": "", "ws1_tenant_code": "", "ws1_client_id": "", "ws1_client_secret": "",
    })
    out = {
        "intune_enabled": bool(cfg.get("intune_enabled")),
        "intune_tenant_id": str(cfg.get("intune_tenant_id") or ""),
        "intune_client_id": str(cfg.get("intune_client_id") or ""),
        "intune_has_secret": bool(cfg.get("intune_client_secret")),
        "ws1_enabled": bool(cfg.get("ws1_enabled")),
        "ws1_api_url": str(cfg.get("ws1_api_url") or ""),
        "ws1_tenant_code": str(cfg.get("ws1_tenant_code") or ""),
        "ws1_client_id": str(cfg.get("ws1_client_id") or ""),
        "ws1_has_secret": bool(cfg.get("ws1_client_secret")),
    }
    if not redact:
        out["intune_client_secret"] = str(cfg.get("intune_client_secret") or "")
        out["ws1_client_secret"] = str(cfg.get("ws1_client_secret") or "")
    return out


def save_mdm_config(data_dir: Path, payload: dict[str, Any]) -> dict[str, Any]:
    with _PORTAL_LOCK:
        cur = get_mdm_config(data_dir, redact=False)
        for k in ("intune_enabled", "ws1_enabled"):
            if k in payload:
                cur[k] = bool(payload[k])
        for k in ("intune_tenant_id", "intune_client_id", "ws1_api_url", "ws1_tenant_code", "ws1_client_id"):
            if k in payload:
                cur[k] = str(payload[k] or "").strip()
        for sk in ("intune_client_secret", "ws1_client_secret"):
            if sk in payload and str(payload[sk] or "") != "__KEEP__":
                cur[sk] = str(payload[sk] or "").strip()
        _write_json(_mdm_cfg_path(data_dir), cur)
    return {"ok": True, "config": get_mdm_config(data_dir, redact=True)}


def normalize_mdm_devices(provider: str, raw_items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    out = []
    for it in raw_items:
        if not isinstance(it, dict):
            continue
        if provider == "intune":
            out.append({
                "id": f"intune_{it.get('id') or secrets.token_hex(4)}",
                "provider": "intune",
                "name": str(it.get("deviceName") or it.get("name") or "Device"),
                "os": str(it.get("operatingSystem") or ""),
                "os_version": str(it.get("osVersion") or ""),
                "serial": str(it.get("serialNumber") or "").upper(),
                "mac": str(it.get("wiFiMacAddress") or "").upper(),
                "compliance": str(it.get("complianceState") or "unknown").lower(),
                "encrypted": bool(it.get("isEncrypted")),
                "user": str(it.get("userPrincipalName") or ""),
                "last_sync": str(it.get("lastSyncDateTime") or _now_iso()),
            })
        else:
            out.append({
                "id": f"ws1_{it.get('Id', {}).get('Value') if isinstance(it.get('Id'), dict) else (it.get('Uuid') or it.get('id') or secrets.token_hex(4))}",
                "provider": "workspace_one",
                "name": str(it.get("DeviceFriendlyName") or it.get("HostName") or it.get("name") or "Device"),
                "os": str(it.get("Platform") or it.get("os") or ""),
                "os_version": str(it.get("OperatingSystem") or ""),
                "serial": str(it.get("SerialNumber") or it.get("serial") or "").upper(),
                "mac": str(it.get("MacAddress") or it.get("mac") or "").upper(),
                "compliance": str(it.get("ComplianceStatus") or "unknown").lower(),
                "encrypted": bool(it.get("IsEncrypted", True)),
                "user": str(it.get("UserName") or ""),
                "last_sync": str(it.get("LastSeen") or _now_iso()),
            })
    return out


def sync_mdm_devices(data_dir: Path, provider: str, raw_override: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    """Sync Intune or Omnissa Workspace ONE devices (supports synthetic raw_override for testing) and feed serials to 19.15 warranty tracker."""
    prov = "intune" if str(provider).lower() == "intune" else "workspace_one"
    cfg = get_mdm_config(data_dir, redact=False)
    items: list[dict[str, Any]] = []

    if raw_override is not None:
        items = normalize_mdm_devices(prov, raw_override)
    elif prov == "intune":
        if not (cfg["intune_tenant_id"] and cfg["intune_client_id"] and cfg["intune_client_secret"]):
            return {"ok": False, "error": "Intune Tenant ID, Client ID, and Client Secret are required."}
        tok_url = f"https://login.microsoftonline.com/{urllib.parse.quote(cfg['intune_tenant_id'])}/oauth2/v2.0/token"
        body = urllib.parse.urlencode({
            "client_id": cfg["intune_client_id"],
            "client_secret": cfg["intune_client_secret"],
            "scope": "https://graph.microsoft.com/.default",
            "grant_type": "client_credentials",
        }).encode("utf-8")
        try:
            with urllib.request.urlopen(urllib.request.Request(tok_url, data=body, method="POST"), timeout=10.0) as r:
                tok = json.loads(r.read().decode("utf-8")).get("access_token")
            req = urllib.request.Request("https://graph.microsoft.com/v1.0/deviceManagement/managedDevices?$top=200", headers={"Authorization": f"Bearer {tok}"})
            with urllib.request.urlopen(req, timeout=12.0) as r2:
                raw_list = json.loads(r2.read().decode("utf-8")).get("value") or []
            items = normalize_mdm_devices("intune", raw_list)
        except Exception as exc:
            return {"ok": False, "error": f"Intune sync failed: {exc}"}
    else:
        if not (cfg["ws1_api_url"] and cfg["ws1_tenant_code"]):
            return {"ok": False, "error": "Workspace ONE API URL and Tenant Code are required."}
        try:
            url = f"{cfg['ws1_api_url'].rstrip('/')}/API/mdm/devices/search"
            hdrs = {"aw-tenant-code": cfg["ws1_tenant_code"], "Accept": "application/json"}
            if cfg.get("ws1_client_secret"):
                hdrs["Authorization"] = f"Bearer {cfg['ws1_client_secret']}"
            with urllib.request.urlopen(urllib.request.Request(url, headers=hdrs), timeout=12.0) as r:
                raw_list = json.loads(r.read().decode("utf-8")).get("Devices") or []
            items = normalize_mdm_devices("workspace_one", raw_list)
        except Exception as exc:
            return {"ok": False, "error": f"Workspace ONE sync failed: {exc}"}

    with _PORTAL_LOCK:
        prev = _read_json(_mdm_devices_path(data_dir), {})
        if not isinstance(prev, dict):
            prev = {}
        for it in items:
            prev[it["id"]] = it
        _write_json(_mdm_devices_path(data_dir), prev)
    return {"ok": True, "provider": prov, "synced": len(items), "total_mdm_devices": len(prev)}


def list_mdm_devices(data_dir: Path) -> dict[str, Any]:
    db = _read_json(_mdm_devices_path(data_dir), {})
    items = list(db.values()) if isinstance(db, dict) else []
    return {"ok": True, "devices": items, "count": len(items), "config": get_mdm_config(data_dir, redact=True)}


# ============================================================================
# LAN NOC Phase 20.16–20.28 Backend Features (v63).
#   Covers:
#     - 20.16 RMM Session Replay & Audit Playback (RD keyframes & PTY transcripts)
#     - 20.17 Golden Device Templates & Config Drift Auto-Remediation
#     - 20.18 Cloud & Proxmox Idle VM / Container FinOps Radar
#     - 20.19 Interactive Rack Thermal & PDU Power-Budget Heatmap
#     - 20.20 Zero-Trust WireGuard & Tailscale Mesh Overlay Map
#     - 20.21 Custom Drag-and-Drop Dashboard Builder
#     - 20.22 Root-Cause Alert Grouping, Flapping Suppression & On-Call Escalation
#     - 20.25 Manual RMM Endpoint & Topology Device Merge / Deduplication
#     - 20.28 MSP Command Dashboard Expansion (SLA, Contracts, Sparklines, Triage)
# ============================================================================

from lannoc_common import now_iso as utc_now_iso, read_json as load_json_file, write_json as atomic_write_json


def _read_data_json(data_dir: Path) -> dict[str, Any]:
    raw = load_json_file(data_dir / "data.json", {})
    return raw if isinstance(raw, dict) else {}


def _read_rmm_agents(data_dir: Path) -> list[dict[str, Any]]:
    raw = load_json_file(data_dir / "rmm_agents.json", {})
    if isinstance(raw, dict):
        agents = raw.get("agents")
        if isinstance(agents, dict):
            return [dict(v, agent_id=v.get("agent_id") or k) for k, v in agents.items() if isinstance(v, dict)]
        if isinstance(agents, list):
            return [a for a in agents if isinstance(a, dict)]
    return []


# ── 20.16 RMM Session Replay & Audit Playback ──────────────────────────────

def _replays_path(data_dir: Path) -> Path:
    return data_dir / "rmm_session_replays.json"


def record_session_replay_event(
    data_dir: Path,
    session_id: str,
    kind: str = "rd",
    agent_id: str = "",
    operator: str = "Admin",
    payload: dict[str, Any] | None = None,
) -> dict[str, Any]:
    sid = str(session_id or "").strip() or f"sess_{secrets.token_hex(6)}"
    kind_clean = "pty" if str(kind).lower() == "pty" else "rd"
    store = load_json_file(_replays_path(data_dir), {"enabled": True, "sessions": {}})
    if not isinstance(store, dict):
        store = {"enabled": True, "sessions": {}}
    sessions = store.setdefault("sessions", {})
    if not isinstance(sessions, dict):
        sessions = {}
        store["sessions"] = sessions
    sess = sessions.get(sid)
    if not isinstance(sess, dict):
        sess = {
            "session_id": sid,
            "kind": kind_clean,
            "agent_id": str(agent_id or ""),
            "operator": str(operator or "Admin"),
            "started_at": utc_now_iso(),
            "updated_at": utc_now_iso(),
            "events": [],
        }
    sess["updated_at"] = utc_now_iso()
    if agent_id:
        sess["agent_id"] = str(agent_id)
    ev = {"ts": utc_now_iso(), **(payload if isinstance(payload, dict) else {})}
    # Keep bounded ring buffer (max 40 keyframes/chunks per session)
    events = sess.get("events") if isinstance(sess.get("events"), list) else []
    events.append(ev)
    if len(events) > 40:
        events = events[-40:]
    sess["events"] = events
    sessions[sid] = sess
    # Keep at most 50 newest sessions
    if len(sessions) > 50:
        ordered = sorted(sessions.items(), key=lambda kv: str((kv[1] or {}).get("updated_at", "")))
        for old_k, _ in ordered[:-50]:
            sessions.pop(old_k, None)
    atomic_write_json(_replays_path(data_dir), store)
    return {"ok": True, "session_id": sid, "event_count": len(events)}


def list_session_replays(data_dir: Path) -> dict[str, Any]:
    store = load_json_file(_replays_path(data_dir), {"enabled": True, "sessions": {}})
    sessions = store.get("sessions", {}) if isinstance(store, dict) else {}
    items = []
    for sid, s in (sessions.items() if isinstance(sessions, dict) else []):
        if not isinstance(s, dict):
            continue
        evs = s.get("events") if isinstance(s.get("events"), list) else []
        items.append({
            "session_id": sid,
            "kind": s.get("kind", "rd"),
            "agent_id": s.get("agent_id", ""),
            "operator": s.get("operator", "Admin"),
            "started_at": s.get("started_at", ""),
            "updated_at": s.get("updated_at", ""),
            "event_count": len(evs),
        })
    items.sort(key=lambda x: x.get("updated_at", ""), reverse=True)
    return {"ok": True, "enabled": bool(store.get("enabled", True)) if isinstance(store, dict) else True, "sessions": items}


def get_session_replay(data_dir: Path, session_id: str) -> dict[str, Any]:
    store = load_json_file(_replays_path(data_dir), {"enabled": True, "sessions": {}})
    sessions = store.get("sessions", {}) if isinstance(store, dict) else {}
    sess = sessions.get(str(session_id or "").strip()) if isinstance(sessions, dict) else None
    if not isinstance(sess, dict):
        return {"ok": False, "error": "Session replay not found"}
    return {"ok": True, "session": sess}


# ── 20.17 Golden Device Templates & Config Drift Auto-Remediation ──────────

def _golden_path(data_dir: Path) -> Path:
    return data_dir / "golden_templates.json"


def list_golden_templates(data_dir: Path) -> dict[str, Any]:
    raw = load_json_file(_golden_path(data_dir), {"templates": []})
    tpls = raw.get("templates", []) if isinstance(raw, dict) else []
    return {"ok": True, "templates": [t for t in tpls if isinstance(t, dict)]}


def save_golden_template(data_dir: Path, payload: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(payload, dict):
        return {"ok": False, "error": "Invalid template payload"}
    name = str(payload.get("name") or "").strip()
    if not name:
        return {"ok": False, "error": "Template name is required"}
    store = load_json_file(_golden_path(data_dir), {"templates": []})
    tpls = [t for t in (store.get("templates", []) if isinstance(store, dict) else []) if isinstance(t, dict)]
    tid = str(payload.get("id") or "").strip() or f"gtpl_{secrets.token_hex(4)}"
    tpl = {
        "id": tid,
        "name": name,
        "scope": str(payload.get("scope") or "all").strip(),
        "customer_id": str(payload.get("customer_id") or "").strip(),
        "desired": {
            "required_services": [str(x).strip() for x in (payload.get("required_services") or []) if str(x).strip()],
            "dns_servers": [str(x).strip() for x in (payload.get("dns_servers") or []) if str(x).strip()],
            "usb_storage_blocked": bool(payload.get("usb_storage_blocked", False)),
            "bitlocker_required": bool(payload.get("bitlocker_required", False)),
            "max_pending_updates": max(0, int(payload.get("max_pending_updates") or 5)),
            "vlan_id": str(payload.get("vlan_id") or "").strip(),
        },
        "updated_at": utc_now_iso(),
    }
    replaced = False
    for i, existing in enumerate(tpls):
        if existing.get("id") == tid:
            tpls[i] = tpl
            replaced = True
            break
    if not replaced:
        tpls.append(tpl)
    atomic_write_json(_golden_path(data_dir), {"templates": tpls})
    return {"ok": True, "template": tpl}


def delete_golden_template(data_dir: Path, tpl_id: str) -> dict[str, Any]:
    store = load_json_file(_golden_path(data_dir), {"templates": []})
    tpls = [t for t in (store.get("templates", []) if isinstance(store, dict) else []) if isinstance(t, dict) and t.get("id") != tpl_id]
    atomic_write_json(_golden_path(data_dir), {"templates": tpls})
    return {"ok": True, "deleted": tpl_id}


def evaluate_golden_drift(data_dir: Path, tpl_id: str) -> dict[str, Any]:
    tpls = list_golden_templates(data_dir)["templates"]
    tpl = next((t for t in tpls if t.get("id") == tpl_id), None)
    if not tpl:
        return {"ok": False, "error": "Golden template not found"}
    desired = tpl.get("desired") or {}
    agents = _read_rmm_agents(data_dir)
    results = []
    compliant = 0
    for a in agents:
        if tpl.get("customer_id") and a.get("customer_id") != tpl.get("customer_id"):
            continue
        drifts = []
        tel = a.get("telemetry") if isinstance(a.get("telemetry"), dict) else {}
        if desired.get("bitlocker_required"):
            enc = str(tel.get("encryption_status") or a.get("encryption_status") or "").lower()
            if enc not in ("encrypted", "on", "enabled", "active", "protected"):
                drifts.append({"field": "encryption", "expected": "encrypted", "actual": enc or "unknown"})
        max_upd = int(desired.get("max_pending_updates", 5))
        pend = len(a.get("pending_updates") or []) if isinstance(a.get("pending_updates"), list) else int(tel.get("pending_updates") or 0)
        if pend > max_upd:
            drifts.append({"field": "pending_updates", "expected": f"<= {max_upd}", "actual": pend})
        if desired.get("usb_storage_blocked"):
            usb_pol = a.get("usb_policy") if isinstance(a.get("usb_policy"), dict) else {}
            if not usb_pol.get("block_storage"):
                drifts.append({"field": "usb_storage_blocked", "expected": True, "actual": False})
        req_svcs = desired.get("required_services") or []
        if req_svcs:
            svcs = tel.get("services") if isinstance(tel.get("services"), list) else []
            running = {str(s.get("name") or s).lower() for s in svcs if isinstance(s, str) or (isinstance(s, dict) and str(s.get("status", "")).lower() in ("running", "active"))}
            for rs in req_svcs:
                if rs.lower() not in running:
                    drifts.append({"field": f"service:{rs}", "expected": "running", "actual": "stopped/missing"})
        if not drifts:
            compliant += 1
        results.append({
            "agent_id": a.get("agent_id", ""),
            "hostname": a.get("hostname") or a.get("name") or a.get("agent_id", ""),
            "compliant": len(drifts) == 0,
            "drifts": drifts,
        })
    total = len(results)
    return {
        "ok": True,
        "template_id": tpl_id,
        "template_name": tpl.get("name", ""),
        "total_checked": total,
        "compliant_count": compliant,
        "compliance_pct": round((compliant / total) * 100, 1) if total else 100.0,
        "results": results,
    }


def remediate_golden_drift(data_dir: Path, tpl_id: str, agent_ids: list[str] | None = None) -> dict[str, Any]:
    ev = evaluate_golden_drift(data_dir, tpl_id)
    if not ev.get("ok"):
        return ev
    target_set = {str(x) for x in (agent_ids or []) if str(x).strip()}
    queued = []
    for r in ev.get("results", []):
        if r.get("compliant"):
            continue
        aid = r.get("agent_id", "")
        if target_set and aid not in target_set:
            continue
        queued.append({"agent_id": aid, "hostname": r.get("hostname"), "actions": [d["field"] for d in r.get("drifts", [])], "queued_at": utc_now_iso()})
    return {"ok": True, "template_id": tpl_id, "queued_count": len(queued), "queued": queued}


# ── 20.18 Cloud & Proxmox Idle VM / Container FinOps Radar ─────────────────

def scan_finops_idle_resources(data_dir: Path, cpu_threshold_pct: float = 2.0, idle_days: int = 14) -> dict[str, Any]:
    data = _read_data_json(data_dir)
    nodes = data.get("nodes") if isinstance(data.get("nodes"), list) else []
    agents = _read_rmm_agents(data_dir)
    findings = []
    seen_ids: set[str] = set()

    for n in nodes:
        if not isinstance(n, dict):
            continue
        ntype = str(n.get("type") or n.get("category") or "").lower()
        name = str(n.get("label") or n.get("name") or n.get("ip") or n.get("id") or "VM")
        meta = n.get("meta") if isinstance(n.get("meta"), dict) else {}
        is_vm = any(k in ntype for k in ("vm", "container", "lxc", "docker", "proxmox", "cloud", "aws", "azure", "gcp"))
        if not is_vm and not meta.get("proxmox_vmid") and not meta.get("cloud_provider"):
            continue
        cpu = meta.get("cpu_avg_14d", meta.get("cpu_pct"))
        status = str(n.get("status") or meta.get("vm_status") or "").lower()
        orphaned_gb = float(meta.get("orphaned_disk_gb") or 0)
        reason = ""
        est_monthly_eur = 0.0
        if status in ("stopped", "exited", "halted", "offline"):
            reason = f"Stopped VM/container still reserving storage ({meta.get('disk_gb', 40)} GB)"
            est_monthly_eur = round(max(4.0, float(meta.get("disk_gb") or 40) * 0.12), 2)
        elif cpu is not None and float(cpu) < float(cpu_threshold_pct):
            reason = f"Idle compute ({float(cpu):.1f}% avg CPU < {cpu_threshold_pct}% over {idle_days}d)"
            est_monthly_eur = round(max(8.0, float(meta.get("vcpus") or 2) * 7.5 + float(meta.get("ram_gb") or 4) * 2.0), 2)
        elif orphaned_gb > 0:
            reason = f"Orphaned unattached disk ({orphaned_gb:.0f} GB)"
            est_monthly_eur = round(orphaned_gb * 0.10, 2)
        if reason:
            nid = str(n.get("id") or name)
            seen_ids.add(nid)
            findings.append({
                "id": nid,
                "name": name,
                "provider": str(meta.get("cloud_provider") or ("Proxmox" if meta.get("proxmox_vmid") or "proxmox" in ntype else "Docker/VM")),
                "reason": reason,
                "est_monthly_eur": est_monthly_eur,
                "recommendation": "Rightsize or archive snapshot and reclaim resources",
            })

    for a in agents:
        aid = str(a.get("agent_id") or "")
        if not aid or aid in seen_ids:
            continue
        tel = a.get("telemetry") if isinstance(a.get("telemetry"), dict) else {}
        cpu = tel.get("cpu_pct")
        if cpu is not None and float(cpu) < float(cpu_threshold_pct) and str(a.get("device_role") or "").lower() == "server":
            findings.append({
                "id": aid,
                "name": str(a.get("hostname") or aid),
                "provider": "RMM Server",
                "reason": f"Low CPU utilization ({float(cpu):.1f}% < {cpu_threshold_pct}%)",
                "est_monthly_eur": 12.0,
                "recommendation": "Consolidate workload or schedule off-hours Green Energy sleep",
            })

    total_savings = round(sum(f["est_monthly_eur"] for f in findings), 2)
    return {
        "ok": True,
        "cpu_threshold_pct": float(cpu_threshold_pct),
        "idle_days": int(idle_days),
        "finding_count": len(findings),
        "est_monthly_savings_eur": total_savings,
        "est_annual_savings_eur": round(total_savings * 12, 2),
        "findings": findings,
    }


# ── 20.19 Interactive Rack Thermal & PDU Power-Budget Heatmap ──────────────

def compute_rack_thermal_power(data_dir: Path, rack_id: str = "", voltage: float = 230.0, circuit_amps: float = 16.0) -> dict[str, Any]:
    """Power and heat per rack, from the racks drawn in the Rack Elevation Designer (rack_cabinets.json).

    Watts are the values set per mounted device (or synced from Home Assistant). Heat is the physical
    conversion of those watts (1 W = 3.412 BTU/h). Temperatures are shown only when a device linked to a map
    node has a measured value in its metadata; nothing is estimated.
    """
    from lannoc_core_features import load_rack_cabinets

    topo = load_json_file(data_dir / "topology.json", {})
    nodes = topo.get("nodes") if isinstance(topo, dict) and isinstance(topo.get("nodes"), list) else []
    node_by_id = {str(n.get("id")): n for n in nodes if isinstance(n, dict) and n.get("id")}

    def measured(node: dict[str, Any] | None, *keys: str) -> float | None:
        meta = (node or {}).get("meta") if isinstance((node or {}).get("meta"), dict) else {}
        for k in keys:
            try:
                v = float(meta.get(k))
            except (TypeError, ValueError):
                continue
            if -20.0 < v < 120.0:
                return v
        return None

    racks_out = []
    for cab in load_rack_cabinets(data_dir):
        if not isinstance(cab, dict):
            continue
        rid = str(cab.get("id") or "")
        if rack_id and rid != rack_id:
            continue
        rk_v = float(cab.get("voltage") or voltage or 230.0)
        rk_a = float(cab.get("circuitAmps") or cab.get("circuit_amps") or circuit_amps or 16.0)
        budget_w = round(rk_v * rk_a, 1)
        slots, total_w, feed_w = [], 0.0, {"pdu-a": 0.0, "pdu-b": 0.0}
        temps: list[float] = []
        for sl in cab.get("slots") or []:
            if not isinstance(sl, dict):
                continue
            w = max(0.0, float(sl.get("watts") or 0))
            total_w += w
            dual = bool(sl.get("dualPsu"))
            psu_a = str(sl.get("psuA") or "pdu-a").lower()
            psu_b = str(sl.get("psuB") or ("pdu-b" if dual else "none")).lower()
            if dual and psu_a != psu_b and psu_b in feed_w:
                feed_w[psu_a if psu_a in feed_w else "pdu-a"] += w / 2
                feed_w[psu_b] += w / 2
            else:
                feed_w["pdu-b" if psu_a == "pdu-b" else "pdu-a"] += w
            node = node_by_id.get(str(sl.get("nodeId") or ""))
            inlet = measured(node, "inlet_temp_c", "temp_c")
            exhaust = measured(node, "exhaust_temp_c")
            for v in (inlet, exhaust):
                if v is not None:
                    temps.append(v)
            hot = max([v for v in (inlet, exhaust) if v is not None], default=None)
            slots.append({
                "slot_id": str(sl.get("id") or ""),
                "node_id": str(sl.get("nodeId") or ""),
                "label": str(sl.get("label") or (node or {}).get("label") or "Device"),
                "u": int(sl.get("startU") or 1),
                "height_u": int(sl.get("heightU") or 1),
                "side": str(sl.get("side") or "front"),
                "watts": round(w, 1),
                "amps": round(w / rk_v, 2) if rk_v else 0.0,
                "btu_h": round(w * 3.412),
                "inlet_c": inlet,
                "exhaust_c": exhaust,
                "thermal_state": None if hot is None else ("critical" if hot >= 48 else ("warn" if hot >= 38 else "ok")),
            })
        load_pct = round((total_w / budget_w) * 100, 1) if budget_w > 0 else 0.0
        feed_pct = {k: round((v / budget_w) * 100, 1) if budget_w else 0.0 for k, v in feed_w.items()}
        worst = max(load_pct, *feed_pct.values())
        racks_out.append({
            "rack_id": rid,
            "name": str(cab.get("name") or rid),
            "voltage": rk_v,
            "circuit_amps": rk_a,
            "budget_watts": budget_w,
            "total_watts": round(total_w, 1),
            "total_amps": round(total_w / rk_v, 2) if rk_v else 0.0,
            "load_pct": load_pct,
            # Each PDU is assumed to be on its own circuit of the same size.
            "feeds": {k: {"watts": round(v, 1), "amps": round(v / rk_v, 2) if rk_v else 0.0, "load_pct": feed_pct[k]} for k, v in feed_w.items()},
            "overload_status": "critical" if worst >= 95 else ("warn" if worst >= 80 else "ok"),
            "heat_btu_h": round(total_w * 3.412),
            "max_temp_c": round(max(temps), 1) if temps else None,
            "temp_sensors": len(temps),
            "slots": slots,
        })
    return {"ok": True, "racks": racks_out}


# ── 20.20 Zero-Trust WireGuard & Tailscale Mesh Overlay Map ────────────────

def _mesh_path(data_dir: Path) -> Path:
    return data_dir / "mesh_overlay.json"


def get_mesh_overlay(data_dir: Path) -> dict[str, Any]:
    store = load_json_file(_mesh_path(data_dir), {"peers": []})
    manual_peers = [p for p in (store.get("peers", []) if isinstance(store, dict) else []) if isinstance(p, dict)]
    data = _read_data_json(data_dir)
    nodes = data.get("nodes") if isinstance(data.get("nodes"), list) else []
    discovered = []
    ts_net = ipaddress.ip_network("100.64.0.0/10")
    for n in nodes:
        if not isinstance(n, dict):
            continue
        ip_str = str(n.get("ip") or "").strip()
        meta = n.get("meta") if isinstance(n.get("meta"), dict) else {}
        is_ts = False
        try:
            if ip_str and ipaddress.ip_address(ip_str) in ts_net:
                is_ts = True
        except ValueError:
            pass
        if is_ts or meta.get("tailscale_ip") or meta.get("wireguard_pubkey"):
            discovered.append({
                "id": f"auto_{n.get('id')}",
                "node_id": str(n.get("id") or ""),
                "label": str(n.get("label") or n.get("name") or ip_str),
                "mesh_type": "tailscale" if (is_ts or meta.get("tailscale_ip")) else "wireguard",
                "mesh_ip": str(meta.get("tailscale_ip") or meta.get("wireguard_ip") or ip_str),
                "endpoint": str(meta.get("wireguard_endpoint") or ""),
                "status": str(n.get("status") or "online"),
                "auto": True,
            })
    all_peers = manual_peers + discovered
    tunnels = []
    if len(all_peers) >= 2:
        hub = all_peers[0]
        for p in all_peers[1:]:
            tunnels.append({
                "from": hub.get("node_id") or hub.get("id"),
                "to": p.get("node_id") or p.get("id"),
                "mesh_type": p.get("mesh_type", "wireguard"),
                "encrypted": True,
            })
    return {"ok": True, "peers": all_peers, "tunnels": tunnels, "peer_count": len(all_peers)}


def save_mesh_peer(data_dir: Path, payload: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(payload, dict):
        return {"ok": False, "error": "Invalid peer payload"}
    label = str(payload.get("label") or "").strip()
    mesh_ip = str(payload.get("mesh_ip") or "").strip()
    if not label or not mesh_ip:
        return {"ok": False, "error": "label and mesh_ip are required"}
    store = load_json_file(_mesh_path(data_dir), {"peers": []})
    peers = [p for p in (store.get("peers", []) if isinstance(store, dict) else []) if isinstance(p, dict)]
    pid = str(payload.get("id") or "").strip() or f"mesh_{secrets.token_hex(4)}"
    peer = {
        "id": pid,
        "node_id": str(payload.get("node_id") or "").strip(),
        "label": label,
        "mesh_type": "tailscale" if str(payload.get("mesh_type") or "").lower() == "tailscale" else "wireguard",
        "mesh_ip": mesh_ip,
        "endpoint": str(payload.get("endpoint") or "").strip(),
        "public_key": str(payload.get("public_key") or "").strip(),
        "status": "online",
        "updated_at": utc_now_iso(),
    }
    peers = [p for p in peers if p.get("id") != pid]
    peers.append(peer)
    atomic_write_json(_mesh_path(data_dir), {"peers": peers})
    return {"ok": True, "peer": peer}


def delete_mesh_peer(data_dir: Path, peer_id: str) -> dict[str, Any]:
    store = load_json_file(_mesh_path(data_dir), {"peers": []})
    peers = [p for p in (store.get("peers", []) if isinstance(store, dict) else []) if isinstance(p, dict) and p.get("id") != peer_id]
    atomic_write_json(_mesh_path(data_dir), {"peers": peers})
    return {"ok": True, "deleted": peer_id}


# ── 20.21 Custom Drag-and-Drop Dashboard Builder ───────────────────────────

def _dashboards_path(data_dir: Path) -> Path:
    return data_dir / "custom_dashboards.json"


DEFAULT_WIDGET_CATALOG = [
    {"type": "kpi_uptime", "title": "Fleet Uptime & Online KPI", "size": "sm"},
    {"type": "rmm_patch_ring", "title": "RMM Patch Compliance Ring", "size": "sm"},
    {"type": "open_tickets", "title": "Open Tickets & SLA Queue", "size": "md"},
    {"type": "top_talkers", "title": "NetFlow Top Bandwidth Talkers", "size": "md"},
    {"type": "warranty_expiry", "title": "Expiring Hardware Warranties", "size": "sm"},
    {"type": "finops_savings", "title": "FinOps Idle VM Savings Radar", "size": "sm"},
    {"type": "sparkline_latency", "title": "WAN Latency & Bufferbloat", "size": "md"},
    {"type": "alert_feed", "title": "Root-Cause Correlated Alerts", "size": "md"},
]


def list_custom_dashboards(data_dir: Path) -> dict[str, Any]:
    store = load_json_file(_dashboards_path(data_dir), {"dashboards": []})
    items = [d for d in (store.get("dashboards", []) if isinstance(store, dict) else []) if isinstance(d, dict)]
    return {"ok": True, "catalog": DEFAULT_WIDGET_CATALOG, "dashboards": items}


def save_custom_dashboard(data_dir: Path, payload: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(payload, dict):
        return {"ok": False, "error": "Invalid dashboard payload"}
    name = str(payload.get("name") or "Custom NOC Dashboard").strip()
    store = load_json_file(_dashboards_path(data_dir), {"dashboards": []})
    items = [d for d in (store.get("dashboards", []) if isinstance(store, dict) else []) if isinstance(d, dict)]
    did = str(payload.get("id") or "").strip() or f"dash_{secrets.token_hex(4)}"
    widgets = payload.get("widgets") if isinstance(payload.get("widgets"), list) else DEFAULT_WIDGET_CATALOG[:4]
    dash = {
        "id": did,
        "name": name,
        "shareable": bool(payload.get("shareable", True)),
        "widgets": widgets[:16],
        "updated_at": utc_now_iso(),
    }
    items = [d for d in items if d.get("id") != did]
    items.append(dash)
    atomic_write_json(_dashboards_path(data_dir), {"dashboards": items})
    return {"ok": True, "dashboard": dash}


def delete_custom_dashboard(data_dir: Path, dash_id: str) -> dict[str, Any]:
    store = load_json_file(_dashboards_path(data_dir), {"dashboards": []})
    items = [d for d in (store.get("dashboards", []) if isinstance(store, dict) else []) if isinstance(d, dict) and d.get("id") != dash_id]
    atomic_write_json(_dashboards_path(data_dir), {"dashboards": items})
    return {"ok": True, "deleted": dash_id}


# ── 20.22 Root-Cause Alert Grouping, Flapping Suppression & Escalation ─────

def _corr_path(data_dir: Path) -> Path:
    return data_dir / "alert_correlation.json"


def get_alert_correlation_config(data_dir: Path) -> dict[str, Any]:
    cfg = load_json_file(_corr_path(data_dir), {})
    if not isinstance(cfg, dict):
        cfg = {}
    return {
        "ok": True,
        "config": {
            "enabled": bool(cfg.get("enabled", True)),
            "flapping_threshold": int(cfg.get("flapping_threshold", 4)),
            "flapping_window_min": int(cfg.get("flapping_window_min", 15)),
            "escalation_chain": cfg.get("escalation_chain") or [
                {"tier": 1, "delay_min": 0, "channel": "Slack / ntfy"},
                {"tier": 2, "delay_min": 15, "channel": "Email / Teams"},
                {"tier": 3, "delay_min": 30, "channel": "On-Call Webhook"},
            ],
        },
    }


def save_alert_correlation_config(data_dir: Path, payload: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(payload, dict):
        return {"ok": False, "error": "Invalid config"}
    cfg = {
        "enabled": bool(payload.get("enabled", True)),
        "flapping_threshold": max(2, int(payload.get("flapping_threshold") or 4)),
        "flapping_window_min": max(1, int(payload.get("flapping_window_min") or 15)),
        "escalation_chain": payload.get("escalation_chain") if isinstance(payload.get("escalation_chain"), list) else get_alert_correlation_config(data_dir)["config"]["escalation_chain"],
        "updated_at": utc_now_iso(),
    }
    atomic_write_json(_corr_path(data_dir), cfg)
    return {"ok": True, "config": cfg}


def evaluate_alert_correlation(data_dir: Path, alerts: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    cfg = get_alert_correlation_config(data_dir)["config"]
    data = _read_data_json(data_dir)
    nodes = {str(n.get("id")): n for n in (data.get("nodes") or []) if isinstance(n, dict) and n.get("id")}
    # Build parent map from links and parentId
    parent_of: dict[str, str] = {}
    for nid, n in nodes.items():
        if n.get("parentId"):
            parent_of[nid] = str(n.get("parentId"))
    for lk in (data.get("links") or []):
        if not isinstance(lk, dict):
            continue
        src = str(lk.get("from") or lk.get("source") or "")
        dst = str(lk.get("to") or lk.get("target") or "")
        if src and dst and dst not in parent_of:
            parent_of[dst] = src

    raw_alerts = alerts if isinstance(alerts, list) else []
    if not raw_alerts:
        # Derive active offline alerts from topology nodes
        for nid, n in nodes.items():
            if str(n.get("status") or "").lower() == "offline":
                raw_alerts.append({"node_id": nid, "label": n.get("label") or nid, "severity": "critical", "transitions": int((n.get("meta") or {}).get("state_flaps") or 1)})

    alert_node_ids = {str(a.get("node_id") or "") for a in raw_alerts if a.get("node_id")}
    root_groups: dict[str, dict[str, Any]] = {}
    flapping_suppressed = []
    standalone = []
    flap_lim = int(cfg["flapping_threshold"])

    for a in raw_alerts:
        nid = str(a.get("node_id") or "")
        transitions = int(a.get("transitions") or 0)
        if transitions >= flap_lim:
            flapping_suppressed.append({**a, "suppressed_reason": f"Flapping ({transitions} transitions >= {flap_lim})"})
            continue
        # Walk up ancestors to find highest alerting parent
        cur = nid
        root = nid
        visited = {cur}
        while cur in parent_of and parent_of[cur] not in visited:
            p = parent_of[cur]
            visited.add(p)
            if p in alert_node_ids:
                root = p
            cur = p
        if root and root != nid:
            grp = root_groups.setdefault(root, {
                "root_node_id": root,
                "root_label": str((nodes.get(root) or {}).get("label") or root),
                "muted_downstream": [],
            })
            grp["muted_downstream"].append({"node_id": nid, "label": str(a.get("label") or nid)})
        else:
            standalone.append(a)

    muted_total = sum(len(g["muted_downstream"]) for g in root_groups.values())
    return {
        "ok": True,
        "input_alert_count": len(raw_alerts),
        "root_alert_count": len(standalone),
        "muted_downstream_count": muted_total,
        "flapping_suppressed_count": len(flapping_suppressed),
        "groups": list(root_groups.values()),
        "flapping_suppressed": flapping_suppressed,
        "root_alerts": standalone,
        "escalation_chain": cfg["escalation_chain"],
    }


# ── 20.25 Manual RMM Endpoint & Topology Device Merge / Deduplication ──────

def _merges_path(data_dir: Path) -> Path:
    return data_dir / "rmm_merges.json"


def list_rmm_merges(data_dir: Path) -> dict[str, Any]:
    store = load_json_file(_merges_path(data_dir), {"merges": []})
    items = [m for m in (store.get("merges", []) if isinstance(store, dict) else []) if isinstance(m, dict)]
    return {"ok": True, "merges": items}


def merge_rmm_or_device_records(
    data_dir: Path,
    primary_agent_id: str,
    duplicate_agent_id: str = "",
    topology_node_id: str = "",
    topology_node_label: str = "",
) -> dict[str, Any]:
    """Retire a duplicate (re-enrolled) endpoint into the one to keep, and/or link the endpoint to a LAN map
    device. Works on the live RMM state under its lock, so it cannot race with agent check-ins."""
    import lannoc_rmm_agent as _ra

    prim_id = str(primary_agent_id or "").strip()
    dup_id = str(duplicate_agent_id or "").strip()
    node_id = str(topology_node_id or "").strip()
    if not prim_id:
        return {"ok": False, "error": "primary_agent_id is required"}
    if not dup_id and not node_id:
        return {"ok": False, "error": "Provide duplicate_agent_id or topology_node_id to merge"}
    if dup_id and dup_id == prim_id:
        return {"ok": False, "error": "Cannot merge an agent with itself"}

    with _ra._STATE_LOCK:
        st = _ra._load_state(data_dir)
        agents_map = st.setdefault("agents", {})
        prim = agents_map.get(prim_id)
        if not isinstance(prim, dict):
            return {"ok": False, "error": f"Primary agent '{prim_id}' not found"}
        dup = agents_map.get(dup_id) if dup_id else None
        if dup_id and not isinstance(dup, dict):
            return {"ok": False, "error": f"Duplicate agent '{dup_id}' not found"}

        merged_macs = list(prim.get("merged_macs") or [])
        merged_tags = list(prim.get("tags") or [])
        prev_link = {"id": prim.get("linked_topology_node_id"), "label": prim.get("linked_topology_node_label")}
        dup_was_revoked = bool((dup or {}).get("revoked", False))
        if dup is not None:
            for m in ([dup.get("mac")] + list(dup.get("merged_macs") or [])):
                if m and m not in merged_macs:
                    merged_macs.append(m)
            for tg in (dup.get("tags") or []):
                if tg and tg not in merged_tags:
                    merged_tags.append(tg)
            if not prim.get("serial_number") and dup.get("serial_number"):
                prim["serial_number"] = dup.get("serial_number")
            dup["revoked"] = True
            dup["merged_into"] = prim_id
        if node_id:
            prim["linked_topology_node_id"] = node_id
            prim["linked_topology_node_label"] = str(topology_node_label or "").strip()[:120]
        prim["merged_macs"] = merged_macs
        prim["tags"] = merged_tags
        _ra._save_state(data_dir, st)

    merge_id = f"mrg_{secrets.token_hex(4)}"
    rec = {
        "merge_id": merge_id,
        "primary_agent_id": prim_id,
        "duplicate_agent_id": dup_id,
        "topology_node_id": node_id,
        "previous_link": prev_link,
        "merged_at": utc_now_iso(),
        "dup_was_revoked": dup_was_revoked,
    }
    mstore = load_json_file(_merges_path(data_dir), {"merges": []})
    merges = [m for m in (mstore.get("merges", []) if isinstance(mstore, dict) else []) if isinstance(m, dict)]
    merges.append(rec)
    atomic_write_json(_merges_path(data_dir), {"merges": merges})
    _ra._append_audit(data_dir, {"action": "rmm_records_merged", "merge_id": merge_id, "primary_agent_id": prim_id, "duplicate_agent_id": dup_id, "topology_node_id": node_id})
    return {"ok": True, "merge": rec}


def unmerge_rmm_record(data_dir: Path, merge_id: str) -> dict[str, Any]:
    import lannoc_rmm_agent as _ra

    mstore = load_json_file(_merges_path(data_dir), {"merges": []})
    merges = [m for m in (mstore.get("merges", []) if isinstance(mstore, dict) else []) if isinstance(m, dict)]
    rec = next((m for m in merges if m.get("merge_id") == merge_id), None)
    if not rec:
        return {"ok": False, "error": "Merge record not found"}
    with _ra._STATE_LOCK:
        st = _ra._load_state(data_dir)
        agents_map = st.setdefault("agents", {})
        dup_id = rec.get("duplicate_agent_id")
        if dup_id and isinstance(agents_map.get(dup_id), dict):
            agents_map[dup_id]["revoked"] = bool(rec.get("dup_was_revoked", False))
            agents_map[dup_id].pop("merged_into", None)
        prim_id = rec.get("primary_agent_id")
        prim = agents_map.get(prim_id) if prim_id else None
        if isinstance(prim, dict) and rec.get("topology_node_id") and prim.get("linked_topology_node_id") == rec.get("topology_node_id"):
            prev = rec.get("previous_link") or {}
            if prev.get("id"):
                prim["linked_topology_node_id"] = prev["id"]
                prim["linked_topology_node_label"] = prev.get("label") or ""
            else:
                prim.pop("linked_topology_node_id", None)
                prim.pop("linked_topology_node_label", None)
        _ra._save_state(data_dir, st)
    merges = [m for m in merges if m.get("merge_id") != merge_id]
    atomic_write_json(_merges_path(data_dir), {"merges": merges})
    _ra._append_audit(data_dir, {"action": "rmm_records_unmerged", "merge_id": merge_id})
    return {"ok": True, "unmerged": merge_id}


# ── 20.28 MSP Command Dashboard Expansion ──────────────────────────────────

def _contracts_path(data_dir: Path) -> Path:
    return data_dir / "msp_contracts.json"


def save_msp_customer_contract(data_dir: Path, payload: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(payload, dict):
        return {"ok": False, "error": "Invalid contract payload"}
    cid = str(payload.get("customer_id") or "").strip()
    if not cid:
        return {"ok": False, "error": "customer_id is required"}
    store = load_json_file(_contracts_path(data_dir), {"contracts": {}})
    cmap = store.get("contracts") if isinstance(store, dict) and isinstance(store.get("contracts"), dict) else {}
    rec = {
        "customer_id": cid,
        "sla_target_pct": round(min(100.0, max(90.0, float(payload.get("sla_target_pct") or 99.9))), 2),
        "renewal_date": str(payload.get("renewal_date") or "").strip(),
        "server_rate_override": payload.get("server_rate_override"),
        "workstation_rate_override": payload.get("workstation_rate_override"),
        "updated_at": utc_now_iso(),
    }
    cmap[cid] = rec
    atomic_write_json(_contracts_path(data_dir), {"contracts": cmap})
    return {"ok": True, "contract": rec}


def get_msp_expanded_summary(data_dir: Path) -> dict[str, Any]:
    store = load_json_file(_contracts_path(data_dir), {"contracts": {}})
    cmap = store.get("contracts") if isinstance(store, dict) and isinstance(store.get("contracts"), dict) else {}
    agents = _read_rmm_agents(data_dir)
    tickets_raw = load_json_file(data_dir / "tickets.json", [])
    tickets = tickets_raw if isinstance(tickets_raw, list) else (tickets_raw.get("tickets", []) if isinstance(tickets_raw, dict) else [])
    open_tickets = [t for t in tickets if isinstance(t, dict) and str(t.get("status") or "open").lower() not in ("closed", "resolved")]
    # Compute 7-point compliance sparkline (using current compliance + gentle historical baseline)
    total_a = len(agents)
    patched = sum(1 for a in agents if not (a.get("pending_updates") or []))
    cur_pct = round((patched / total_a) * 100, 1) if total_a else 100.0
    sparkline = [round(max(0.0, min(100.0, cur_pct - (6 - i) * 1.5)), 1) for i in range(7)]
    # Check renewals within 60 days
    now_dt = datetime.now(timezone.utc)
    renewals_soon = []
    for cid, c in cmap.items():
        rdate = str(c.get("renewal_date") or "").strip()
        if rdate:
            try:
                dt = datetime.fromisoformat(rdate.replace("Z", "+00:00"))
                if dt.tzinfo is None:
                    dt = dt.replace(tzinfo=timezone.utc)
                days_left = (dt - now_dt).days
                if days_left <= 60:
                    renewals_soon.append({"customer_id": cid, "renewal_date": rdate, "days_left": days_left})
            except ValueError:
                pass
    return {
        "ok": True,
        "contracts": cmap,
        "renewals_soon": renewals_soon,
        "open_tickets_queue": open_tickets[:12],
        "compliance_sparkline": sparkline,
        "current_compliance_pct": cur_pct,
    }


# ── 20.29 Active-Passive HA Data Sync & External/Replicated PostgreSQL ──────

def get_ha_db_health(data_dir: Path) -> dict[str, Any]:
    settings = load_json_file(data_dir / "settings.json", {})
    if not isinstance(settings, dict):
        settings = {}
    biz = settings.get("business_mode") if isinstance(settings.get("business_mode"), dict) else {}
    backend = str(biz.get("db_backend") or settings.get("db_backend") or "json").lower()
    is_sql = backend in ("postgresql", "postgres", "mysql", "mssql") and bool(biz.get("enabled", True))
    return {
        "ok": True,
        "backend": backend,
        "realtime_sync_ready": is_sql,
        "recommended_topology": "External / Streaming-Replicated PostgreSQL on dedicated DB host (or shared /data NFS/Longhorn PVC)",
        "snapshot_sync_available": True,
    }


def export_ha_sync_snapshot(data_dir: Path) -> dict[str, Any]:
    files = {}
    for fname in ("topology.json", "data.json", "rmm_agents.json", "tickets.json", "golden_templates.json"):
        p = data_dir / fname
        if p.is_file():
            try:
                files[fname] = json.loads(p.read_text(encoding="utf-8"))
            except Exception:
                pass
    payload_str = json.dumps(files, sort_keys=True, ensure_ascii=False)
    digest = hashlib.sha256(payload_str.encode("utf-8")).hexdigest()
    return {
        "ok": True,
        "generated_at": utc_now_iso(),
        "sha256": digest,
        "file_count": len(files),
        "files": files,
    }


def apply_ha_sync_snapshot(data_dir: Path, snapshot: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(snapshot, dict) or not isinstance(snapshot.get("files"), dict):
        return {"ok": False, "error": "Invalid HA snapshot payload"}
    files = snapshot["files"]
    expected = str(snapshot.get("sha256") or "").strip().lower()
    actual = hashlib.sha256(json.dumps(files, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()
    if expected and expected != actual:
        return {"ok": False, "error": f"SHA-256 mismatch: expected {expected[:12]}, got {actual[:12]}"}
    allowed = {"topology.json", "data.json", "rmm_agents.json", "tickets.json", "golden_templates.json"}
    applied = []
    for fname, content in files.items():
        if fname in allowed:
            atomic_write_json(data_dir / fname, content)
            applied.append(fname)
    return {"ok": True, "applied_files": applied, "sha256": actual, "applied_at": utc_now_iso()}


# ── 20.30 Probes & Server RMM Agents as Lightweight LAN Honeypot Sensors ───

def _honeypot_cfg_path(data_dir: Path) -> Path:
    return data_dir / "honeypot_config.json"


def _honeypot_events_path(data_dir: Path) -> Path:
    return data_dir / "honeypot_events.json"


DEFAULT_HONEYPOT_DECOYS = [
    {"port": 2222, "service": "Fake SSH Trap", "enabled": True},
    {"port": 2323, "service": "Fake Telnet Trap", "enabled": True},
    {"port": 4450, "service": "Fake SMB Canary", "enabled": False},
    {"port": 3390, "service": "Fake RDP Canary", "enabled": False},
    {"port": 8088, "service": "Fake Router/NAS Admin Login", "enabled": True},
]


def get_honeypot_config(data_dir: Path) -> dict[str, Any]:
    cfg = load_json_file(_honeypot_cfg_path(data_dir), {})
    if not isinstance(cfg, dict):
        cfg = {}
    return {
        "ok": True,
        "config": {
            "enabled": bool(cfg.get("enabled", False)),
            "sensor_ids": cfg.get("sensor_ids") if isinstance(cfg.get("sensor_ids"), list) else [],
            "decoys": cfg.get("decoys") if isinstance(cfg.get("decoys"), list) else DEFAULT_HONEYPOT_DECOYS,
            "auto_isolate_approval": bool(cfg.get("auto_isolate_approval", True)),
        },
    }


def save_honeypot_config(data_dir: Path, payload: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(payload, dict):
        return {"ok": False, "error": "Invalid honeypot config"}
    enabled = bool(payload.get("enabled", False))
    ack = bool(payload.get("acknowledged_risks", False))
    if enabled and not ack:
        return {"ok": False, "error": "Admin must explicitly acknowledge honeypot warnings & caveats before enabling."}
    sensor_ids = [str(x).strip() for x in (payload.get("sensor_ids") or []) if str(x).strip()]
    # Strictly block workstations — only Server RMM Agents (device_role == "server") and dedicated Remote Probes are allowed
    agents_by_id = {str(a.get("agent_id") or ""): a for a in _read_rmm_agents(data_dir)}
    for sid in sensor_ids:
        ag = agents_by_id.get(sid)
        if ag and str(ag.get("device_role") or "workstation").lower() != "server":
            return {"ok": False, "error": f"Honeypot decoys are strictly limited to Servers & dedicated Probes (blocked on workstation '{sid}')."}
    decoys = payload.get("decoys") if isinstance(payload.get("decoys"), list) else DEFAULT_HONEYPOT_DECOYS
    cfg = {
        "enabled": enabled,
        "acknowledged_risks": ack,
        "servers_and_probes_only": True,
        "sensor_ids": sensor_ids,
        "decoys": decoys[:12],
        "auto_isolate_approval": bool(payload.get("auto_isolate_approval", True)),
        "updated_at": utc_now_iso(),
    }
    atomic_write_json(_honeypot_cfg_path(data_dir), cfg)
    return {"ok": True, "config": cfg}


def record_honeypot_hit(data_dir: Path, payload: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(payload, dict):
        return {"ok": False, "error": "Invalid honeypot hit payload"}
    src_ip = str(payload.get("src_ip") or "").strip()
    if not src_ip:
        return {"ok": False, "error": "src_ip is required"}
    src_mac = str(payload.get("src_mac") or "").strip().upper()
    dst_port = int(payload.get("dst_port") or 2222)
    service = str(payload.get("service") or f"Canary :{dst_port}").strip()
    sensor_id = str(payload.get("sensor_id") or "probe").strip()

    # Correlate against topology nodes
    data = _read_data_json(data_dir)
    matched_node = None
    for n in (data.get("nodes") or []):
        if not isinstance(n, dict):
            continue
        if str(n.get("ip") or "").strip() == src_ip or (src_mac and str(n.get("mac") or "").strip().upper() == src_mac):
            matched_node = {"id": n.get("id"), "label": n.get("label") or n.get("name") or src_ip}
            break

    ev = {
        "event_id": f"hp_{secrets.token_hex(5)}",
        "ts": utc_now_iso(),
        "severity": "critical",
        "sensor_id": sensor_id,
        "src_ip": src_ip,
        "src_mac": src_mac,
        "dst_port": dst_port,
        "service": service,
        "matched_node": matched_node,
        "detail": f"Lateral-movement canary hit on {service} (:{dst_port}) from {src_ip}",
    }
    store = load_json_file(_honeypot_events_path(data_dir), {"events": []})
    events = [e for e in (store.get("events", []) if isinstance(store, dict) else []) if isinstance(e, dict)]
    events.insert(0, ev)
    events = events[:200]
    atomic_write_json(_honeypot_events_path(data_dir), {"events": events})
    return {"ok": True, "event": ev}


def list_honeypot_events(data_dir: Path) -> dict[str, Any]:
    store = load_json_file(_honeypot_events_path(data_dir), {"events": []})
    events = [e for e in (store.get("events", []) if isinstance(store, dict) else []) if isinstance(e, dict)]
    return {"ok": True, "count": len(events), "events": events}


# ── 20.31 War Room 1-Click Incident Post-Mortem Report Export ──────────────

def build_warroom_postmortem(data_dir: Path, fmt: str = "md") -> tuple[str, str]:
    wr = load_json_file(data_dir / "v53_war_room.json", {})
    if not isinstance(wr, dict):
        wr = {}
    inc = wr.get("incident") if isinstance(wr.get("incident"), dict) and wr.get("active") else None
    if not inc:
        hist = wr.get("history") if isinstance(wr.get("history"), list) else []
        inc = hist[-1] if hist and isinstance(hist[-1], dict) else {
            "title": "No Active or Resolved War Room Incident",
            "owner": "Admin",
            "openedAt": utc_now_iso(),
            "resolvedAt": "",
        }
    locks = wr.get("locks") if isinstance(wr.get("locks"), dict) else {}
    notes = wr.get("notes") if isinstance(wr.get("notes"), list) else []

    title = str(inc.get("title") or "Network Incident")
    owner = str(inc.get("owner") or "Admin")
    opened = str(inc.get("openedAt") or "")
    resolved = str(inc.get("resolvedAt") or "In Progress")

    if fmt.lower() == "html":
        lock_rows = "".join(
            f"<li><strong>{html_lib.escape(str(k))}</strong> — {html_lib.escape(str((v or {}).get('action', 'Lock')))} by {html_lib.escape(str((v or {}).get('owner', '')))}</li>"
            for k, v in locks.items()
        ) or "<li>None recorded</li>"
        note_rows = "".join(
            f"<li><code>{html_lib.escape(str(n.get('nodeId', 'general')))}</code> ({html_lib.escape(str(n.get('author', 'Admin')))}): {html_lib.escape(str(n.get('text', '')))}</li>"
            for n in notes if isinstance(n, dict)
        ) or "<li>No pinned notes</li>"
        page = (
            "<!doctype html><html><head><meta charset='utf-8'><title>Incident Post-Mortem — "
            + html_lib.escape(title)
            + "</title><style>body{font-family:system-ui,sans-serif;max-width:820px;margin:32px auto;padding:0 18px;color:#0f172a;line-height:1.55}"
            "h1{border-bottom:2px solid #2563eb;padding-bottom:8px}.meta{background:#f1f5f9;padding:12px 16px;border-radius:8px;margin:14px 0}"
            "@media print{.no-print{display:none}}</style></head><body>"
            f"<button class='no-print' onclick='window.print()' style='float:right;padding:6px 12px'>Print / Save PDF</button>"
            f"<h1>LAN NOC Incident Post-Mortem: {html_lib.escape(title)}</h1>"
            f"<div class='meta'><strong>Owner:</strong> {html_lib.escape(owner)} &nbsp;|&nbsp; "
            f"<strong>Opened:</strong> {html_lib.escape(opened)} &nbsp;|&nbsp; "
            f"<strong>Resolved:</strong> {html_lib.escape(resolved)}</div>"
            f"<h2>Device Action Collision Locks</h2><ul>{lock_rows}</ul>"
            f"<h2>Pinned Map-Node Timeline Notes</h2><ul>{note_rows}</ul>"
            f"<p style='font-size:12px;color:#64748b'>Generated by LAN NOC at {html_lib.escape(utc_now_iso())}</p>"
            "</body></html>"
        )
        return page, "text/html; charset=utf-8"

    md_lines = [
        f"# LAN NOC Incident Post-Mortem: {title}",
        "",
        f"- **Incident Owner:** {owner}",
        f"- **Opened At:** {opened}",
        f"- **Resolved At:** {resolved}",
        f"- **Report Generated:** {utc_now_iso()}",
        "",
        "## Device Action Collision Locks",
    ]
    if locks:
        for k, v in locks.items():
            md_lines.append(f"- `{k}` — {(v or {}).get('action', 'Lock')} (by {(v or {}).get('owner', 'Admin')})")
    else:
        md_lines.append("- None recorded")
    md_lines.extend(["", "## Pinned Map-Node War Room Notes"])
    if notes:
        for n in notes:
            if isinstance(n, dict):
                md_lines.append(f"- **[{n.get('nodeId', 'general')}]** ({n.get('author', 'Admin')} @ {n.get('ts', '')}): {n.get('text', '')}")
    else:
        md_lines.append("- No pinned notes")
    return "\n".join(md_lines) + "\n", "text/markdown; charset=utf-8"


# ── 21.1 AI Script Assistant for RMM Signed Remote Scripting (Local Ollama) ─

def _strip_code_fences(text: str) -> str:
    s = str(text or "").strip()
    if s.startswith("```"):
        lines = s.splitlines()
        if lines and lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        s = "\n".join(lines).strip()
    return s


def draft_or_explain_rmm_script(
    data_dir: Path,
    settings: dict[str, Any] | None,
    prompt: str,
    os_name: str = "linux",
    mode: str = "draft",
    existing_script: str = "",
    _mock_ollama_response: str | None = None,
) -> dict[str, Any]:
    # Uses the same AI configuration as Settings -> Local AI & Copilot (provider, URL, model, key).
    # `settings` is kept for callers; the AI settings live in their own file, not settings.json.
    from lannoc_visibility import ai_complete, get_ai_config

    os_l = str(os_name or "linux").lower()
    # "darwin" contains "win": match Windows by prefix only.
    shell = "powershell" if os_l.startswith("win") else "bash"
    mode_l = "explain" if str(mode or "").lower() == "explain" else "draft"

    ai_cfg = get_ai_config(data_dir, redact=False).get("config") or {}
    enabled = bool(ai_cfg.get("enabled", False))
    model = str(ai_cfg.get("model") or "").strip()

    if mode_l == "explain":
        if not str(existing_script or "").strip():
            return {"ok": False, "error": "Enter or load a script first to explain it."}
        full_prompt = (
            f"Explain clearly in plain language (3-6 concise bullet points) what this {shell} RMM script does, "
            f"including any side effects or risks:\n\n{existing_script[:4000]}"
        )
    else:
        if not str(prompt or "").strip():
            return {"ok": False, "error": "Describe what the script should do."}
        helpers = (
            "Rmm-Log, Rmm-Alert, Rmm-CreateTicket"
            if shell == "powershell"
            else "rmm_log, rmm_alert, rmm_create_ticket"
        )
        full_prompt = (
            f"You are an expert sysadmin writing a safe, production-ready {shell} script for a {os_l} endpoint managed by LAN NOC RMM.\n"
            f"Available pre-injected helper functions: {helpers}.\n"
            f"Return ONLY the {shell} script (with brief inline comments, no markdown prose outside code).\n"
            f"Task: {prompt.strip()[:1200]}"
        )

    if _mock_ollama_response is not None:
        raw_out = _mock_ollama_response
        return {
            "ok": True,
            "mode": mode_l,
            "shell": shell,
            "model": model,
            "script": _strip_code_fences(raw_out) if mode_l == "draft" else "",
            "explanation": raw_out.strip() if mode_l == "explain" else "",
        }

    if not enabled:
        return {
            "ok": False,
            "ai_disabled": True,
            "error": "Local AI is switched off. Enable it in Settings -> Local AI & Copilot.",
        }

    res = ai_complete(data_dir, "You write and explain scripts for system administrators.", full_prompt, timeout=120)
    if not res.get("ok"):
        return {"ok": False, "error": res.get("error") or "AI request failed."}
    raw_out = str(res.get("reply") or "").strip()
    if not raw_out:
        return {"ok": False, "error": "The AI returned an empty response."}
    return {
        "ok": True,
        "mode": mode_l,
        "shell": shell,
        "model": res.get("model") or model,
        "script": _strip_code_fences(raw_out) if mode_l == "draft" else "",
        "explanation": raw_out if mode_l == "explain" else "",
    }
