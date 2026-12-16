#!/usr/bin/env python3
"""
LAN NOC v4.1 — Phase 1 Automation, Power & Recovery Engine (zero-dependency Python 3.12 stdlib):
1. Secure SSH Key Vault (/data/ssh_keys/, 0600 perms, Ed25519 keygen, import, never exposes private key)
2. Quick Remote Console & Script Runner (Bash via SSH, PowerShell via SSH or local)
3. Visual Automation & Recovery Flow Builder Engine (node-graph DAG executor + dry-run trace)
4. Wake-on-LAN (WoL) Magic Packet & Dependency Boot Orchestrator
5. 3-2-1 Backup Health Auditor
6. Rack Power Cost (€/month) & Thermal (BTU/hr) Calculator
"""

from __future__ import annotations

import base64
import hashlib
import json
import os
import re
import secrets
import shutil
import socket
import subprocess
import time
from pathlib import Path
from typing import Any


# ── 1. Secure SSH Key Vault ──────────────────────────────────────────────────

def _ssh_vault_dir(data_dir: Path) -> Path:
    d = Path(data_dir) / "ssh_keys"
    d.mkdir(parents=True, exist_ok=True)
    try:
        os.chmod(d, 0o700)
    except OSError:
        pass
    return d


def _vault_index_path(data_dir: Path) -> Path:
    return _ssh_vault_dir(data_dir) / "index.json"


def _read_vault_index(data_dir: Path) -> list[dict[str, Any]]:
    p = _vault_index_path(data_dir)
    if not p.is_file():
        return []
    try:
        raw = json.loads(p.read_text(encoding="utf-8"))
        return raw if isinstance(raw, list) else []
    except Exception:
        return []


def _write_vault_index(data_dir: Path, items: list[dict[str, Any]]) -> None:
    p = _vault_index_path(data_dir)
    p.write_text(json.dumps(items, indent=2), encoding="utf-8")


def _safe_key_chmod(path: Path) -> None:
    try:
        os.chmod(path, 0o600)
    except OSError:
        pass


def _fingerprint_for(path: Path, fallback_bytes: bytes) -> str:
    keygen = shutil.which("ssh-keygen")
    if keygen and path.is_file():
        try:
            cp = subprocess.run([keygen, "-lf", str(path)], capture_output=True, text=True, timeout=5)
            if cp.returncode == 0 and cp.stdout.strip():
                parts = cp.stdout.strip().split()
                if len(parts) >= 2:
                    return parts[1]
        except Exception:
            pass
    digest = hashlib.sha256(fallback_bytes).digest()
    return "SHA256:" + base64.b64encode(digest).decode("ascii").rstrip("=")[:32]


def list_ssh_keys(data_dir: Path) -> list[dict[str, Any]]:
    """Return SSH key metadata only — NEVER returns private key material.
    Also auto-discovers manually placed or Docker read-only mounted *.key / id_* files in /data/ssh_keys/.
    """
    d = _ssh_vault_dir(data_dir)
    out: list[dict[str, Any]] = []
    seen_files: set[str] = set()
    for it in _read_vault_index(data_dir):
        kid = str(it.get("id") or "")
        fp = d / f"{kid}.key"
        if not kid or not fp.is_file():
            continue
        seen_files.add(fp.name)
        out.append({
            "id": kid,
            "name": str(it.get("name") or kid),
            "keyType": str(it.get("keyType") or "ed25519"),
            "fingerprint": str(it.get("fingerprint") or ""),
            "publicKey": str(it.get("publicKey") or ""),
            "createdAt": str(it.get("createdAt") or ""),
            "manual": False,
        })
    # Auto-discover manually mounted/placed keys (e.g. Docker :ro bind mounts)
    for fp in sorted(d.iterdir()):
        if not fp.is_file() or fp.name in seen_files or fp.name == "index.json" or fp.name.endswith(".pub"):
            continue
        if not (fp.name.endswith((".key", ".pem")) or fp.name.startswith("id_")):
            continue
        kid = fp.stem if fp.name.endswith((".key", ".pem")) else fp.name
        pub_fp = Path(str(fp) + ".pub")
        pub_txt = pub_fp.read_text(encoding="utf-8", errors="replace").strip() if pub_fp.is_file() else ""
        fp_str = _fingerprint_for(pub_fp if pub_fp.is_file() else fp, fp.name.encode("utf-8"))
        out.append({
            "id": f"file:{fp.name}",
            "name": f"{kid} (mounted)",
            "keyType": "manual",
            "fingerprint": fp_str,
            "publicKey": pub_txt,
            "createdAt": time.strftime("%Y-%m-%d", time.gmtime(fp.stat().st_mtime)),
            "manual": True,
        })
    return out


def generate_ssh_key(data_dir: Path, name: str) -> dict[str, Any]:
    label = str(name or "").strip()[:60]
    if not label:
        raise ValueError("Key name is required")
    keygen = shutil.which("ssh-keygen")
    if not keygen:
        raise RuntimeError("ssh-keygen is not installed on this host")
    d = _ssh_vault_dir(data_dir)
    kid = "k_" + secrets.token_hex(6)
    priv_path = d / f"{kid}.key"
    pub_path = d / f"{kid}.key.pub"
    comment = re.sub(r"[^a-zA-Z0-9._@-]", "-", f"lannoc-{label}")
    cp = subprocess.run(
        [keygen, "-t", "ed25519", "-N", "", "-C", comment, "-f", str(priv_path)],
        capture_output=True, text=True, timeout=15,
    )
    if cp.returncode != 0 or not priv_path.is_file():
        raise RuntimeError(cp.stderr.strip() or "ssh-keygen failed")
    _safe_key_chmod(priv_path)
    pub_txt = pub_path.read_text(encoding="utf-8", errors="replace").strip() if pub_path.is_file() else ""
    fp = _fingerprint_for(pub_path if pub_path.is_file() else priv_path, pub_txt.encode("utf-8"))
    meta = {
        "id": kid,
        "name": label,
        "keyType": "ed25519",
        "fingerprint": fp,
        "publicKey": pub_txt,
        "createdAt": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
    }
    items = _read_vault_index(data_dir)
    items.insert(0, meta)
    _write_vault_index(data_dir, items[:50])
    return meta


def import_ssh_key(data_dir: Path, name: str, private_key: str, public_key: str = "") -> dict[str, Any]:
    label = str(name or "").strip()[:60]
    pem = str(private_key or "").strip()
    if not label:
        raise ValueError("Key name is required")
    if "PRIVATE KEY" not in pem or "-----BEGIN " not in pem:
        raise ValueError("Valid PEM / OpenSSH private key is required")
    d = _ssh_vault_dir(data_dir)
    kid = "k_" + secrets.token_hex(6)
    priv_path = d / f"{kid}.key"
    priv_path.write_text(pem.replace("\r\n", "\n") + "\n", encoding="utf-8", newline="\n")
    _safe_key_chmod(priv_path)

    pub_txt = str(public_key or "").strip()
    if not pub_txt and shutil.which("ssh-keygen"):
        try:
            cp = subprocess.run([shutil.which("ssh-keygen"), "-y", "-f", str(priv_path)], capture_output=True, text=True, timeout=5)
            if cp.returncode == 0 and cp.stdout.strip():
                pub_txt = cp.stdout.strip()
        except Exception:
            pass
    if pub_txt:
        (d / f"{kid}.key.pub").write_text(pub_txt + "\n", encoding="utf-8", newline="\n")

    ktype = "ed25519" if "ed25519" in pub_txt else ("rsa" if "rsa" in pub_txt.lower() else "imported")
    fp = _fingerprint_for(priv_path, (pub_txt or pem).encode("utf-8"))
    meta = {
        "id": kid,
        "name": label,
        "keyType": ktype,
        "fingerprint": fp,
        "publicKey": pub_txt,
        "createdAt": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
    }
    items = _read_vault_index(data_dir)
    items.insert(0, meta)
    _write_vault_index(data_dir, items[:50])
    return meta


def delete_ssh_key(data_dir: Path, key_id: str) -> list[dict[str, Any]]:
    kid = re.sub(r"[^a-zA-Z0-9_-]", "", str(key_id or ""))
    d = _ssh_vault_dir(data_dir)
    for suffix in (".key", ".key.pub"):
        fp = d / f"{kid}{suffix}"
        if fp.is_file():
            try:
                fp.unlink()
            except OSError:
                pass
    items = [it for it in _read_vault_index(data_dir) if str(it.get("id")) != kid]
    _write_vault_index(data_dir, items)
    return list_ssh_keys(data_dir)


def resolve_ssh_key_path(data_dir: Path, key_id: str) -> Path | None:
    raw = str(key_id or "").strip()
    if not raw:
        return None
    if raw.startswith("file:"):
        fname = Path(raw[5:]).name
        p = _ssh_vault_dir(data_dir) / fname
        return p if p.is_file() else None
    kid = re.sub(r"[^a-zA-Z0-9_-]", "", raw)
    if not kid:
        return None
    p = _ssh_vault_dir(data_dir) / f"{kid}.key"
    return p if p.is_file() else None


# ── 2. Quick Remote Console & Script Runner (Bash / PowerShell) ──────────────

def run_remote_script(
    data_dir: Path,
    host: str,
    script: str,
    mode: str = "bash_ssh",
    user: str = "root",
    port: int = 22,
    key_id: str = "",
    timeout: int = 25,
) -> dict[str, Any]:
    """Execute Bash over SSH, PowerShell over SSH (Windows OpenSSH), or local PowerShell."""
    mode = str(mode or "bash_ssh").strip().lower()
    script_text = str(script or "").strip()
    if not script_text:
        raise ValueError("Script or command is required")
    timeout = max(3, min(120, int(timeout or 25)))
    t0 = time.monotonic()

    if mode == "powershell_local":
        ps_bin = shutil.which("pwsh") or shutil.which("powershell")
        if not ps_bin:
            raise RuntimeError("PowerShell (powershell / pwsh) is not installed on this host")
        enc = base64.b64encode(script_text.encode("utf-16le")).decode("ascii")
        cp = subprocess.run(
            [ps_bin, "-NoProfile", "-NonInteractive", "-EncodedCommand", enc],
            capture_output=True, text=True, timeout=timeout,
        )
        return {
            "ok": cp.returncode == 0,
            "exitCode": cp.returncode,
            "stdout": (cp.stdout or "")[-12000:],
            "stderr": (cp.stderr or "")[-6000:],
            "durationMs": int((time.monotonic() - t0) * 1000),
            "mode": mode,
            "host": "localhost",
        }

    safe_host = re.sub(r"[^a-zA-Z0-9._:-]", "", str(host or "").strip())
    if not safe_host:
        raise ValueError("Target host / IP is required")
    safe_user = re.sub(r"[^a-zA-Z0-9._@-]", "", str(user or "root").strip()) or "root"
    safe_port = max(1, min(65535, int(port or 22)))
    ssh_bin = shutil.which("ssh")
    if not ssh_bin:
        raise RuntimeError("ssh client is not installed on this host")

    cmd = [
        ssh_bin,
        "-o", "BatchMode=yes",
        "-o", "StrictHostKeyChecking=no",
        "-o", "ConnectTimeout=6",
        "-p", str(safe_port),
    ]
    key_path = resolve_ssh_key_path(data_dir, key_id)
    if key_path:
        cmd += ["-i", str(key_path), "-o", "IdentitiesOnly=yes"]

    target = f"{safe_user}@{safe_host}"
    if mode == "powershell_ssh":
        enc = base64.b64encode(script_text.encode("utf-16le")).decode("ascii")
        cmd += [target, f"powershell -NoProfile -NonInteractive -EncodedCommand {enc}"]
        stdin_data = None
    else:
        cmd += [target, "bash -s"]
        stdin_data = script_text + "\n"

    cp = subprocess.run(cmd, input=stdin_data, capture_output=True, text=True, timeout=timeout)
    return {
        "ok": cp.returncode == 0,
        "exitCode": cp.returncode,
        "stdout": (cp.stdout or "")[-12000:],
        "stderr": (cp.stderr or "")[-6000:],
        "durationMs": int((time.monotonic() - t0) * 1000),
        "mode": mode,
        "host": safe_host,
    }


# ── 3. Visual Automation & Recovery Flow Builder Engine ──────────────────────

DEFAULT_STARTER_FLOW: dict[str, Any] = {
    "id": "flow_ont_recovery",
    "name": "Fiber ONT Auto-Recovery",
    "enabled": True,
    "nodes": [
        {"id": "n1", "type": "trigger_offline", "label": "Device Offline", "x": 30, "y": 120, "cfg": {"target": "192.168.0.1", "offlineMin": 2}},
        {"id": "n2", "type": "logic_maint", "label": "Maintenance Check", "x": 270, "y": 120, "cfg": {"target": "Fiber ONT"}},
        {"id": "n3", "type": "act_plug", "label": "Smart Plug Cycle", "x": 510, "y": 120, "cfg": {"plug": "Shelly ONT Power", "offSec": 10}},
        {"id": "n4", "type": "logic_ping", "label": "Wait & Ping Check", "x": 750, "y": 120, "cfg": {"host": "192.168.0.1", "port": 80, "delaySec": 5}},
        {"id": "n5", "type": "notify_alert", "label": "Recovered Alert", "x": 1010, "y": 40, "cfg": {"message": "Fiber ONT recovered automatically!"}},
        {"id": "n6", "type": "act_ansible", "label": "Ansible Failover", "x": 1010, "y": 210, "cfg": {"playbook": "ping-all.yml", "limit": ""}},
    ],
    "edges": [
        {"from": "n1", "to": "n2", "branch": "ok"},
        {"from": "n2", "to": "n3", "branch": "ok"},
        {"from": "n3", "to": "n4", "branch": "ok"},
        {"from": "n4", "to": "n5", "branch": "ok"},
        {"from": "n4", "to": "n6", "branch": "fail"},
    ],
}


FLOW_TEMPLATES: list[dict[str, Any]] = [
    {
        "id": "tpl_wan_ticket",
        "name": "WAN Outage → Plug Reboot → Verify → Ticket",
        "description": "Auto-cycle smart plug on WAN outage, re-verify reachability, and open a Zendesk/Jira ticket if still down.",
        "nodes": [
            {"id": "n1", "type": "trigger_offline", "label": "WAN Gateway Offline", "x": 30, "y": 120, "cfg": {"target": "192.168.0.1", "offlineMin": 2}},
            {"id": "n2", "type": "logic_maint", "label": "Maintenance Check", "x": 260, "y": 120, "cfg": {"target": "Gateway"}},
            {"id": "n3", "type": "act_plug", "label": "Smart Plug Cycle", "x": 490, "y": 120, "cfg": {"plug": "Modem Plug", "offSec": 15}},
            {"id": "n4", "type": "logic_ping", "label": "Verify Online", "x": 720, "y": 120, "cfg": {"host": "192.168.0.1", "port": 80}},
            {"id": "n5", "type": "notify_audio", "label": "Recovery Chime", "x": 960, "y": 40, "cfg": {"kind": "recovery", "message": "WAN Gateway recovered!"}},
            {"id": "n6", "type": "act_ticket", "label": "Open Helpdesk Ticket", "x": 960, "y": 210, "cfg": {"subject": "WAN Gateway Unreachable", "priority": "urgent", "description": "Auto-reboot failed to restore WAN connectivity."}},
        ],
        "edges": [
            {"from": "n1", "to": "n2", "branch": "ok"},
            {"from": "n2", "to": "n3", "branch": "ok"},
            {"from": "n3", "to": "n4", "branch": "ok"},
            {"from": "n4", "to": "n5", "branch": "ok"},
            {"from": "n4", "to": "n6", "branch": "fail"},
        ],
    },
    {
        "id": "tpl_spot_price",
        "name": "Spot-Price Spike → Time Gate → Shed Load",
        "description": "Trigger when electricity spot price exceeds threshold, check daytime window, and run SSH/Webhook power-saving action.",
        "nodes": [
            {"id": "n1", "type": "trigger_spot_price", "label": "Spot Price Spike", "x": 30, "y": 120, "cfg": {"centsKwh": 25}},
            {"id": "n2", "type": "logic_time_window", "label": "Daytime Window", "x": 270, "y": 120, "cfg": {"startHHMM": "07:00", "endHHMM": "22:00"}},
            {"id": "n3", "type": "act_http_webhook", "label": "HA Power-Save Hook", "x": 520, "y": 120, "cfg": {"url": "http://homeassistant.local:8123/api/webhook/noc_save", "method": "POST", "body": "{\"mode\":\"eco\"}"}},
            {"id": "n4", "type": "notify_alert", "label": "Spot Spike Alert", "x": 770, "y": 120, "cfg": {"message": "Electricity spot price spike — eco mode enabled."}},
        ],
        "edges": [
            {"from": "n1", "to": "n2", "branch": "ok"},
            {"from": "n2", "to": "n3", "branch": "ok"},
            {"from": "n3", "to": "n4", "branch": "ok"},
        ],
    },
    {
        "id": "tpl_ups_postmortem",
        "name": "UPS Low Battery → Shutdown → Post-Mortem",
        "description": "Gracefully alert, run Proxmox/NAS shutdown script, and auto-generate an Incident Post-Mortem.",
        "nodes": [
            {"id": "n1", "type": "trigger_ups_battery", "label": "UPS Battery < 20%", "x": 30, "y": 120, "cfg": {"thresholdPct": 20}},
            {"id": "n2", "type": "notify_audio", "label": "Critical Voice Alert", "x": 270, "y": 120, "cfg": {"kind": "critical", "message": "UPS battery critical. Initiating graceful shutdown."}},
            {"id": "n3", "type": "act_bash_ssh", "label": "Shutdown Non-Critical", "x": 520, "y": 120, "cfg": {"host": "192.168.0.10", "user": "root", "port": 22, "script": "echo 'Graceful shutdown triggered'"}},
            {"id": "n4", "type": "act_postmortem", "label": "Generate Post-Mortem", "x": 770, "y": 120, "cfg": {"title": "UPS Battery Power Event", "durationMin": 20}},
        ],
        "edges": [
            {"from": "n1", "to": "n2", "branch": "ok"},
            {"from": "n2", "to": "n3", "branch": "ok"},
            {"from": "n3", "to": "n4", "branch": "ok"},
        ],
    },
    {
        "id": "tpl_presence_wol",
        "name": "Presence Arrived → Wake Workstation",
        "description": "When a tracked phone arrives on the LAN, wake a desktop workstation via WoL and notify.",
        "nodes": [
            {"id": "n1", "type": "trigger_presence", "label": "Member Arrived Home", "x": 30, "y": 120, "cfg": {"target": "Phone", "event": "arrived"}},
            {"id": "n2", "type": "logic_time_window", "label": "Active Hours", "x": 270, "y": 120, "cfg": {"startHHMM": "07:00", "endHHMM": "23:00"}},
            {"id": "n3", "type": "act_wol", "label": "Wake Workstation", "x": 520, "y": 120, "cfg": {"mac": "AA:BB:CC:DD:EE:FF"}},
            {"id": "n4", "type": "notify_alert", "label": "Welcome Alert", "x": 770, "y": 120, "cfg": {"message": "Workstation WoL packet sent on arrival."}},
        ],
        "edges": [
            {"from": "n1", "to": "n2", "branch": "ok"},
            {"from": "n2", "to": "n3", "branch": "ok"},
            {"from": "n3", "to": "n4", "branch": "ok"},
        ],
    },
    {
        "id": "tpl_nightly_cmdb",
        "name": "Nightly Schedule → IT Glue & CMDB Sync",
        "description": "Scheduled nightly sync of topology, racks, and VLANs to IT Glue and NetBox/Snipe-IT.",
        "nodes": [
            {"id": "n1", "type": "trigger_cron", "label": "Nightly 03:00", "x": 30, "y": 120, "cfg": {"cron": "0 3 * * *"}},
            {"id": "n2", "type": "act_itglue_sync", "label": "Sync IT Glue Docs", "x": 280, "y": 60, "cfg": {}},
            {"id": "n3", "type": "act_cmdb_sync", "label": "Sync NetBox/Snipe-IT", "x": 280, "y": 190, "cfg": {}},
            {"id": "n4", "type": "notify_alert", "label": "Sync Complete", "x": 560, "y": 120, "cfg": {"message": "Nightly MSP & CMDB documentation sync finished."}},
        ],
        "edges": [
            {"from": "n1", "to": "n2", "branch": "ok"},
            {"from": "n1", "to": "n3", "branch": "ok"},
            {"from": "n2", "to": "n4", "branch": "ok"},
            {"from": "n3", "to": "n4", "branch": "ok"},
        ],
    },
    {
        "id": "tpl_itglue_zendesk",
        "name": "IT Glue Pull → Filter/Map → Push Zendesk/Jira Ticket",
        "description": "Cross-integration MSP pipeline: pull IT Glue assets/expiries, filter & map fields into {{item.*}}, and push a Zendesk/Jira ticket.",
        "nodes": [
            {"id": "n1", "type": "trigger_cron", "label": "Daily 08:00", "x": 30, "y": 120, "cfg": {"cron": "0 8 * * *"}},
            {"id": "n2", "type": "pull_itglue", "label": "Pull IT Glue Assets", "x": 260, "y": 120, "cfg": {"resource": "configurations", "filter": "expiring<14d"}},
            {"id": "n3", "type": "logic_map_fields", "label": "Filter & Map Fields", "x": 500, "y": 120, "cfg": {"condition": "count>0", "mapSubject": "IT Glue Alert: {{item.name}}", "mapBody": "IP {{item.ip}} requires review ({{prev.output}})"}},
            {"id": "n4", "type": "act_ticket", "label": "Push Zendesk / Jira Ticket", "x": 760, "y": 120, "cfg": {"subject": "{{item.subject}}", "priority": "high", "description": "{{item.body}}"}},
        ],
        "edges": [
            {"from": "n1", "to": "n2", "branch": "ok"},
            {"from": "n2", "to": "n3", "branch": "ok"},
            {"from": "n3", "to": "n4", "branch": "ok"},
        ],
    },
    {
        "id": "tpl_honeypot_quarantine",
        "name": "Honeypot Alert → Circuit-Breaker → Approval → Quarantine",
        "description": "Guard against flapping, request Admin approval, then quarantine rogue host and open a P1 ticket.",
        "nodes": [
            {"id": "n1", "type": "trigger_webhook", "label": "Honeypot / ARP Alert", "x": 30, "y": 120, "cfg": {"target": "192.168.0.99"}},
            {"id": "n2", "type": "logic_circuit_breaker", "label": "Flap Guard (3/hr)", "x": 260, "y": 120, "cfg": {"maxPerHour": 3, "cooldownSec": 300}},
            {"id": "n3", "type": "logic_approval", "label": "Admin Approval Gate", "x": 500, "y": 120, "cfg": {"prompt": "Quarantine suspicious host {{node.ip}}?"}},
            {"id": "n4", "type": "act_quarantine", "label": "Quarantine Host", "x": 750, "y": 60, "cfg": {"target": "{{node.ip}}", "reason": "Honeypot tripwire"}},
            {"id": "n5", "type": "act_ticket", "label": "Open P1 Security Ticket", "x": 750, "y": 190, "cfg": {"subject": "Security: {{node.ip}} quarantined", "priority": "urgent", "description": "{{prev.output}}"}},
        ],
        "edges": [
            {"from": "n1", "to": "n2", "branch": "ok"},
            {"from": "n2", "to": "n3", "branch": "ok"},
            {"from": "n3", "to": "n4", "branch": "ok"},
            {"from": "n4", "to": "n5", "branch": "ok"},
        ],
    },
]


def list_flow_templates() -> list[dict[str, Any]]:
    return json.loads(json.dumps(FLOW_TEMPLATES))


def _flow_history_path(data_dir: Path) -> Path:
    return Path(data_dir) / "v41_flow_history.json"


def list_flow_history(data_dir: Path) -> list[dict[str, Any]]:
    p = _flow_history_path(data_dir)
    if not p.is_file():
        return []
    try:
        arr = json.loads(p.read_text(encoding="utf-8"))
        return arr if isinstance(arr, list) else []
    except Exception:
        return []


def _record_flow_history(data_dir: Path, entry: dict[str, Any]) -> None:
    arr = list_flow_history(data_dir)
    arr.insert(0, entry)
    try:
        _flow_history_path(data_dir).write_text(json.dumps(arr[:40], indent=2), encoding="utf-8")
    except OSError:
        pass


def list_flows(saved: dict[str, Any]) -> list[dict[str, Any]]:
    arr = (saved or {}).get("v41Flows")
    if isinstance(arr, list):
        return list(arr)
    return [json.loads(json.dumps(DEFAULT_STARTER_FLOW))]


def save_flow(saved: dict[str, Any], body: dict[str, Any]) -> dict[str, Any]:
    fid = str(body.get("id") or ("flow_" + secrets.token_hex(5))).strip()
    name = str(body.get("name") or "Untitled Flow").strip()[:80]
    nodes = body.get("nodes") if isinstance(body.get("nodes"), list) else []
    edges = body.get("edges") if isinstance(body.get("edges"), list) else []
    flow = {
        "id": fid,
        "name": name,
        "enabled": bool(body.get("enabled", True)),
        "nodes": nodes[:60],
        "edges": edges[:120],
        "updatedAt": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
    }
    arr = [f for f in list_flows(saved) if str(f.get("id")) != fid]
    arr.insert(0, flow)
    saved["v41Flows"] = arr[:25]
    return flow


def delete_flow(saved: dict[str, Any], flow_id: str) -> list[dict[str, Any]]:
    arr = [f for f in list_flows(saved) if str(f.get("id")) != str(flow_id)]
    saved["v41Flows"] = arr
    return list(arr)


def _eval_flow_condition(ctx: dict[str, Any], field: str, op: str, expected: Any) -> tuple[bool, str]:
    """Evaluate a single IF/AND/OR condition against flow ctx (stdout, exit_code, JSON keys, metrics)."""
    import re as _re
    aliases = {
        "stdout": "prev.output",
        "output": "prev.output",
        "stderr": "prev.stderr",
        "exit_code": "prev.exit_code",
        "exitCode": "prev.exit_code",
    }
    key = aliases.get(str(field or "").strip(), str(field or "").strip())
    actual = ctx.get(key)
    if actual is None and key and isinstance(ctx.get("prev.output"), str):
        raw_out = ctx["prev.output"].strip()
        if raw_out.startswith("{"):
            try:
                jobj = json.loads(raw_out)
                cur = jobj
                for part in key.split("."):
                    if isinstance(cur, dict) and part in cur:
                        cur = cur[part]
                    else:
                        cur = None
                        break
                actual = cur
            except Exception:
                pass
    act_str = "" if actual is None else str(actual)
    exp_str = "" if expected is None else str(expected)
    op_n = str(op or "==").strip().lower()

    def _to_num(v: str) -> float | None:
        try:
            return float(v.strip())
        except Exception:
            return None

    matched = False
    if op_n in ("==", "eq", "equals"):
        matched = act_str.strip().lower() == exp_str.strip().lower()
    elif op_n in ("!=", "ne", "not_equals"):
        matched = act_str.strip().lower() != exp_str.strip().lower()
    elif op_n == "contains":
        matched = exp_str.lower() in act_str.lower()
    elif op_n == "not_contains":
        matched = exp_str.lower() not in act_str.lower()
    elif op_n == "regex":
        try:
            matched = bool(_re.search(exp_str, act_str, _re.I))
        except Exception:
            matched = False
    elif op_n in (">", "<", ">=", "<="):
        an, en = _to_num(act_str), _to_num(exp_str)
        if an is not None and en is not None:
            matched = (an > en) if op_n == ">" else ((an < en) if op_n == "<" else ((an >= en) if op_n == ">=" else (an <= en)))
    return matched, f"{key} ({act_str[:48]!r}) {op_n} {exp_str[:48]!r} => {'TRUE' if matched else 'FALSE'}"


def _tcp_or_ping_check(host: str, port: int = 80, timeout: float = 1.5) -> bool:
    if not host:
        return False
    try:
        with socket.create_connection((host, max(1, min(65535, int(port or 80)))), timeout=timeout):
            return True
    except OSError:
        return False


def execute_flow(
    saved: dict[str, Any],
    topology: dict[str, Any],
    data_dir: Path,
    flow_id: str,
    dry_run: bool = True,
    initial_ctx: dict[str, Any] | None = None,
    start_after: str = "",
) -> dict[str, Any]:
    """Run a flow. initial_ctx carries what fired it (trigger device, webhook payload, ...);
    start_after resumes after a node (an Approval Gate that an admin approved)."""
    flows = list_flows(saved)
    flow = next((f for f in flows if str(f.get("id")) == str(flow_id)), None)
    if not flow:
        raise ValueError("Flow not found")

    node_map = {str(n.get("id")): n for n in (flow.get("nodes") or []) if n.get("id")}
    edges = flow.get("edges") or []
    incoming = {str(e.get("to")) for e in edges}
    roots = [nid for nid, n in node_map.items() if str(n.get("type", "")).startswith("trigger_")]
    if not roots:
        roots = [nid for nid in node_map if nid not in incoming]

    trace: list[dict[str, Any]] = []
    visited: set[str] = set()
    queue = list(roots[:5])
    if start_after:
        if start_after not in node_map:
            raise ValueError("Resume point is no longer in this flow")
        visited.add(start_after)
        queue = [str(e.get("to")) for e in edges if str(e.get("from")) == start_after and str(e.get("branch") or "ok") in ("ok", "any", "next")]
    t_start = time.monotonic()
    ctx: dict[str, str] = {
        "node.ip": "",
        "node.label": "",
        "prev.output": "",
        "item.name": "Device",
        "item.ip": "",
        "item.subject": "LAN NOC Integration Alert",
        "item.body": "",
        "spot.cents": "",
    }
    for k, v in (initial_ctx or {}).items():
        ctx[str(k)] = "" if v is None else str(v)

    def _rv(val: Any) -> str:
        s = str(val or "")
        for k, v in ctx.items():
            s = s.replace("{{" + k + "}}", str(v))
        return s

    while queue and len(trace) < 40:
        nid = queue.pop(0)
        if nid in visited or nid not in node_map:
            continue
        visited.add(nid)
        node = node_map[nid]
        ntype = str(node.get("type") or "")
        cfg = node.get("cfg") if isinstance(node.get("cfg"), dict) else {}
        ts = time.strftime("%H:%M:%S")
        branch = "ok"
        detail = ""
        extra: dict[str, Any] = {}

        if ntype.startswith("trigger_"):
            tgt = str(cfg.get("target") or "").strip()
            if tgt and not ctx.get("node.ip"):
                ctx["node.ip"] = tgt
            if tgt and not ctx.get("node.label"):
                ctx["node.label"] = tgt
            if ntype == "trigger_latency":
                detail = f"High latency trigger armed ({tgt or 'target'} > {cfg.get('ms') or 150}ms)"
            elif ntype == "trigger_ssl_expiry":
                detail = f"SSL / Cipher expiry trigger armed (< {cfg.get('daysLeft') or 14} days left)"
            elif ntype == "trigger_rmm_endpoint":
                svc = str(cfg.get("serviceName") or "").strip()
                detail = f"RMM Endpoint alert trigger armed ({cfg.get('condition') or 'service_down'}{': ' + svc if svc else ''} on {cfg.get('agentId') or 'any agent'})"
            elif ntype == "trigger_win_event":
                eid = str(cfg.get("eventId") or "").strip()
                logn = str(cfg.get("logName") or "System").strip()
                lvl = str(cfg.get("level") or "").strip()
                aid = str(cfg.get("agentId") or "").strip()
                contains = str(cfg.get("contains") or "").strip()
                if dry_run:
                    detail = f"Windows Event Viewer trigger armed ({logn} EventID={eid or '*'}{', ' + lvl if lvl else ''})"
                else:
                    try:
                        from lanmap_rmm_agent import query_agent_events
                        ev_res = query_agent_events(data_dir, agent_id=aid, log_name=logn, level=lvl, event_id=eid, q=contains, limit=5)
                        hits = ev_res.get("events") or []
                        if hits:
                            h0 = hits[0]
                            ctx["node.label"] = h0.get("hostname") or aid
                            ctx["prev.output"] = f"[{h0.get('log')}] Event {h0.get('event_id')} ({h0.get('source')}): {h0.get('message')}"
                            detail = f"Matched {len(hits)} event(s): {h0.get('hostname')} EventID {h0.get('event_id')} ({h0.get('source')})"
                        else:
                            branch = "fail"
                            detail = f"No matching Windows events ({logn} EventID={eid or '*'})"
                    except Exception as exc:
                        branch = "fail"
                        detail = f"Event query error: {exc}"
            elif ntype == "trigger_snmp_trap" and not ctx.get("trap.oid"):
                detail = (f"SNMP trap trigger armed (OID {cfg.get('oidPrefix') or 'any'}, from {cfg.get('source') or 'any device'}, "
                          f"severity ≥ {cfg.get('minSeverity') or 'info'}); it starts when the trap receiver gets a matching trap")
            elif ctx.get("trigger.reason"):
                detail = f"Fired: {ctx['trigger.reason']}"
            else:
                detail = f"Started manually ({tgt or cfg.get('cron') or cfg.get('centsKwh') or cfg.get('thresholdPct') or 'event'})"
        elif ntype in ("pull_itglue", "pull_cmdb"):
            # These blocks never called IT Glue / NetBox / JSM: they used to report "Pulled N items" while copying the
            # first device of the map. Until a real pull exists, say so instead of passing made-up data on.
            what = "IT Glue" if ntype == "pull_itglue" else "CMDB / JSM"
            branch = "fail"
            detail = (f"{what} pull is not available yet: nothing was read. Use the {what} Sync block to push the inventory, "
                      "or an HTTP Webhook block to call its API.")
        elif ntype == "pull_rmm":
            # LAN NOC's own RMM agents: offline endpoints and stopped services (Syncro / Datto are not read here).
            try:
                from lanmap_rmm_agent import list_rmm_agents
                agents = list_rmm_agents(data_dir).get("agents") or []
                problems = []
                for ag in agents:
                    if not ag.get("online"):
                        problems.append(f"{ag.get('hostname')}: offline")
                    for sv in ((ag.get("telemetry") or {}).get("services") or []):
                        if isinstance(sv, dict) and str(sv.get("status") or "").lower() in ("stopped", "failed"):
                            problems.append(f"{ag.get('hostname')}: {sv.get('name')} {sv.get('status')}")
                ctx["prev.output"] = "\n".join(problems[:20])
                if problems:
                    ctx["item.name"] = problems[0].split(":")[0]
                branch = "ok" if problems else "fail"
                detail = f"{len(problems)} RMM alert(s) across {len(agents)} agent(s)" + (f": {problems[0]}" if problems else "")
            except Exception as exc:
                branch = "fail"
                detail = f"RMM read error: {exc}"
        elif ntype == "pull_tickets":
            try:
                from lanmap_v48_features import list_tickets
                open_tks = [x for x in list_tickets(data_dir) if x.get("status") == "open"]
                detail = f"Queried ticketing queue: {len(open_tks)} open ticket(s)"
            except Exception as exc:
                branch = "fail"
                detail = f"Ticket pull error: {exc}"
        elif ntype == "logic_map_fields":
            ctx["item.subject"] = _rv(cfg.get("mapSubject") or "Integration Alert: {{item.name}}")
            ctx["item.body"] = _rv(cfg.get("mapBody") or "Host {{item.name}} ({{item.ip}}) — {{prev.output}}")
            detail = f"Mapped fields → subject='{ctx['item.subject'][:60]}'"
        elif ntype == "logic_circuit_breaker":
            mx = max(1, int(cfg.get("maxPerHour") or 3))
            cd = max(10, int(cfg.get("cooldownSec") or 300))
            if dry_run:
                detail = f"Circuit-breaker OK (limit {mx}/hr, cooldown {cd}s) [dry-run]"
            else:
                try:
                    from lanmap_v50_features import check_circuit_breaker, record_circuit_run
                    ok_cb, msg_cb = check_circuit_breaker(flow_id, max_per_hour=mx, cooldown_sec=cd)
                    branch = "ok" if ok_cb else "fail"
                    detail = msg_cb
                    if ok_cb:
                        record_circuit_run(flow_id)
                except Exception as exc:
                    branch = "fail"
                    detail = str(exc)
        elif ntype == "logic_approval":
            pr = _rv(cfg.get("prompt") or "Approve automated recovery action?")
            if dry_run:
                detail = f"Approval Gate simulated OK: '{pr}'"
            else:
                try:
                    from lanmap_v50_features import create_approval_request
                    apr = create_approval_request(data_dir, flow_id, str(flow.get("name") or flow_id), nid, pr, ctx=ctx)
                    branch = "fail"  # pauses downstream until admin approves in UI
                    detail = f"Paused: waiting for an admin to approve ({apr.get('id')}): {pr}. Approving runs the rest of the flow."
                except Exception as exc:
                    branch = "fail"
                    detail = f"Approval error: {exc}"
        elif ntype == "act_quarantine":
            tgt = _rv(cfg.get("target") or ctx.get("node.ip") or "")
            rsn = _rv(cfg.get("reason") or "Automated Flow quarantine")
            if dry_run:
                detail = f"Dry-run quarantine host '{tgt or 'target'}' ({rsn})"
            else:
                try:
                    from lanmap_v50_features import quarantine_host
                    quarantine_host(saved, data_dir, ip=tgt if "." in tgt else "", mac=tgt if ":" in tgt else "", reason=rsn)
                    detail = f"Quarantined {tgt} ({rsn})"
                except Exception as exc:
                    branch = "fail"
                    detail = f"Quarantine error: {exc}"
        elif ntype == "act_jsm_assets_sync":
            if dry_run:
                detail = "Dry-run Atlassian JSM Assets (Insight) CMDB Sync"
            else:
                try:
                    from lanmap_v50_features import sync_jsm_assets
                    r = sync_jsm_assets(saved, topology, dry_run=False)
                    branch = "ok" if r.get("ok") else "fail"
                    detail = str(r.get("summary") or "JSM Assets synced")
                except Exception as exc:
                    branch = "fail"
                    detail = f"JSM Assets error: {exc}"
        elif ntype == "act_ai_analyze":
            mode = str(cfg.get("mode") or "triage")
            instr = _rv(cfg.get("instruction") or "Classify severity and summarize")
            inp = _rv(cfg.get("input") or ctx.get("prev.output") or ctx.get("item.body") or "")
            if dry_run:
                ctx["ai.summary"] = f"[Dry-Run AI {mode}] {inp[:120]}"
                ctx["ai.severity"] = "warn"
                detail = f"Dry-run Local AI ({mode}): {instr[:80]}"
            else:
                try:
                    from lanmap_v51_features import ai_triage_for_flow
                    r = ai_triage_for_flow(saved, inp, mode=mode, instruction=instr)
                    branch = str(r.get("branch") or "ok")
                    ctx["ai.summary"] = str(r.get("summary") or "")
                    ctx["ai.severity"] = str(r.get("severity") or "warn")
                    detail = f"AI ({r.get('source')}, {ctx['ai.severity']}): {ctx['ai.summary'][:160]}"
                except Exception as exc:
                    branch = "fail"
                    detail = f"AI error: {exc}"
        elif ntype == "act_plugin_block":
            pid = str(cfg.get("pluginId") or "").strip()
            bid = str(cfg.get("blockId") or "").strip()
            inp = _rv(cfg.get("input") or ctx.get("prev.output") or "")
            if not pid:
                branch = "fail"
                detail = "Plugin ID is required"
            elif dry_run:
                ctx["plugin.output"] = f"[Dry-Run Plugin {pid}/{bid or 'default'}]"
                detail = f"Dry-run Plugin Block: {pid} ({bid or 'poll'})"
            else:
                try:
                    from lanmap_v53_phase12 import run_plugin_action
                    r = run_plugin_action(data_dir, pid, action="flow_block" if bid else "poll", params={"blockId": bid, "input": inp}, topology=topology)
                    branch = "ok" if r.get("ok") else "fail"
                    out_txt = json.dumps(r.get("result"), ensure_ascii=False) if r.get("ok") else str(r.get("error") or "Plugin failed")
                    ctx["plugin.output"] = out_txt[:400]
                    detail = f"Plugin {pid}: {out_txt[:180]}"
                except Exception as exc:
                    branch = "fail"
                    detail = f"Plugin error: {exc}"
        elif ntype == "act_subflow":
            sub_id = str(cfg.get("flowId") or "").strip()
            if not sub_id or sub_id == flow_id:
                branch = "fail"
                detail = "Invalid sub-flow ID (cannot call self)"
            elif dry_run:
                detail = f"Dry-run Sub-Flow '{sub_id}'"
            else:
                try:
                    sr = execute_flow(saved, topology, data_dir, sub_id, dry_run=dry_run)
                    detail = f"Sub-Flow '{sub_id}' completed ({len(sr.get('trace') or [])} steps)"
                except Exception as exc:
                    branch = "fail"
                    detail = f"Sub-Flow error: {exc}"
        elif ntype == "logic_if":
            fld = str(cfg.get("field") or "prev.output")
            op = str(cfg.get("op") or "contains")
            val = cfg.get("value", "")
            neg = bool(cfg.get("negate", False))
            ok_c, desc_c = _eval_flow_condition(ctx, fld, op, val)
            if neg:
                ok_c = not ok_c
            branch = "ok" if ok_c else "fail"
            detail = f"IF {'NOT ' if neg else ''}{desc_c} → {'IF (ok)' if ok_c else 'ELSE (fail)'}"
        elif ntype == "logic_and_or":
            mode = str(cfg.get("mode") or "AND").strip().upper()
            if mode not in ("AND", "OR"):
                mode = "AND"
            neg = bool(cfg.get("negate", False))
            rules = cfg.get("rules") if isinstance(cfg.get("rules"), list) else []
            if not rules:
                branch = "ok" if not neg else "fail"
                detail = f"{mode} gate (no rules configured)"
            else:
                evals = [_eval_flow_condition(ctx, r.get("field", "prev.output"), r.get("op", "=="), r.get("value", "")) for r in rules[:6] if isinstance(r, dict)]
                res_b = all(x[0] for x in evals) if mode == "AND" else any(x[0] for x in evals)
                if neg:
                    res_b = not res_b
                branch = "ok" if res_b else "fail"
                summary = f" {mode} ".join(x[1] for x in evals)
                detail = f"{'NOT ' if neg else ''}({summary}) → {'TRUE (ok)' if res_b else 'FALSE (fail)'}"
        elif ntype == "logic_maint":
            # Only windows that are running now count (it used to treat every window ever created as active).
            tgt = str(cfg.get("target") or ctx.get("node.ip") or ctx.get("node.label") or "").lower()
            now_l = time.strftime("%Y-%m-%dT%H:%M")
            def _active(w: dict[str, Any]) -> bool:
                st = str(w.get("start") or "")[:16].replace(" ", "T")
                en = str(w.get("end") or "")[:16].replace(" ", "T")
                return (not st or st <= now_l) and (not en or now_l <= en)
            wins = [w for w in ((saved or {}).get("v40Maintenance") or []) if isinstance(w, dict) and _active(w)]
            hit = next((w for w in wins if not str(w.get("target") or "").strip() or (tgt and tgt in str(w.get("target") or "").lower())), None)
            branch = "fail" if hit else "ok"
            detail = (f"Skipped: maintenance window '{hit.get('name') or hit.get('target') or 'all'}' is running" if hit
                      else f"No maintenance window running{' for ' + tgt if tgt else ''}")
        elif ntype == "logic_time_window":
            now_hm = time.strftime("%H:%M")
            s_hm = str(cfg.get("startHHMM") or "07:00")[:5]
            e_hm = str(cfg.get("endHHMM") or "22:00")[:5]
            inside = (s_hm <= now_hm <= e_hm) if s_hm <= e_hm else (now_hm >= s_hm or now_hm <= e_hm)
            branch = "ok" if inside else "fail"
            detail = f"Current {now_hm} is {'inside' if inside else 'outside'} window {s_hm}–{e_hm}"
        elif ntype == "logic_delay":
            sec = min(30, max(1, int(cfg.get("delaySec") or 5)))
            if not dry_run:
                time.sleep(sec)
            detail = f"Waited {sec}s" + (" (simulated)" if dry_run else "")
        elif ntype == "logic_ping":
            host = str(cfg.get("host") or cfg.get("target") or "").strip()
            port = int(cfg.get("port") or 80)
            if dry_run:
                branch = "ok"
                detail = f"Dry-run reachability check for {host}:{port} → Online"
            else:
                up = _tcp_or_ping_check(host, port)
                branch = "ok" if up else "fail"
                detail = f"{host}:{port} is {'Online ✓' if up else 'Unreachable ✕'}"
        elif ntype == "logic_http_check":
            url = str(cfg.get("url") or "").strip()
            exp = int(cfg.get("expectStatus") or 200)
            if dry_run:
                detail = f"Dry-run HTTP check {url or 'http://localhost'} (expect {exp}) → OK"
            else:
                try:
                    import urllib.request as _ur
                    req = _ur.Request(url, method="GET")
                    with _ur.urlopen(req, timeout=6) as resp:
                        branch = "ok" if resp.status == exp else "fail"
                        detail = f"HTTP {resp.status} (expected {exp})"
                except Exception as exc:
                    branch = "fail"
                    detail = f"HTTP check failed: {exc}"
        elif ntype == "act_http_webhook":
            url = str(cfg.get("url") or "").strip()
            method = str(cfg.get("method") or "POST").upper()
            body_txt = str(cfg.get("body") or "{}")
            if dry_run:
                detail = f"Dry-run HTTP {method} → {url or '(no URL)'}"
            else:
                try:
                    import urllib.request as _ur
                    data = body_txt.encode("utf-8") if method in ("POST", "PUT", "PATCH") else None
                    req = _ur.Request(url, data=data, method=method)
                    if data is not None:
                        req.add_header("Content-Type", "application/json")
                    with _ur.urlopen(req, timeout=8) as resp:
                        detail = f"HTTP {method} {url} → {resp.status}"
                except Exception as exc:
                    branch = "fail"
                    detail = f"Webhook error: {exc}"
        elif ntype == "act_ticket":
            subj = _rv(cfg.get("subject") or node.get("label") or "LAN NOC Flow Incident")
            desc = _rv(cfg.get("description") or ctx.get("prev.output") or "")
            prio = str(cfg.get("priority") or "high")
            node_ip = _rv(cfg.get("target") or ctx.get("node.ip") or "")
            if dry_run:
                detail = f"Dry-run create helpdesk ticket: '{subj}' ({prio})"
            else:
                notes = []
                try:
                    from lanmap_v57_features import create_ticket as _create_lite_ticket
                    lr = _create_lite_ticket(data_dir, {
                        "subject": subj,
                        "description": desc,
                        "priority": prio,
                        "node_ip": node_ip,
                        "source": "flow",
                    })
                    if lr.get("ok") and lr.get("ticket"):
                        notes.append(f"Internal #{lr['ticket'].get('id')}")
                except Exception:
                    pass
                try:
                    from lanmap_v48_features import create_ticket
                    r = create_ticket(saved, data_dir, subj, desc, node_ip=node_ip, priority=prio, source="flow")
                    tk = r.get("ticket") or {}
                    notes.append(f"PSA {tk.get('id')} ({tk.get('note') or 'created'})")
                except Exception as exc:
                    if not notes:
                        branch = "fail"
                        detail = f"Ticket error: {exc}"
                if not detail:
                    detail = "Ticket created: " + " · ".join(notes) if notes else f"Ticket '{subj}' logged"
        elif ntype == "act_email":
            to_addr = _rv(cfg.get("to") or "").strip()
            subj = _rv(cfg.get("subject") or node.get("label") or "LAN NOC Flow Alert")
            body = _rv(cfg.get("body") or cfg.get("message") or ctx.get("prev.output") or "")
            rep_cfg = dict((saved.get("reports") or {})) if isinstance(saved, dict) else {}
            provider = str(rep_cfg.get("provider") or "").strip().lower()
            if not to_addr:
                to_addr = str(rep_cfg.get("to") or "").strip()
            if dry_run:
                prov_label = provider or "unconfigured"
                detail = f"Dry-run email via {prov_label} to '{to_addr or '(default recipient)'}': '{subj}'"
            else:
                # Never send direct MX mail from LAN NOC: require configured Google Workspace, M365, or external SMTP relay
                has_relay = (
                    (provider in ("smtp", "smtps") and bool(str(rep_cfg.get("smtpHost") or "").strip()))
                    or (provider == "gmail" and bool(str(rep_cfg.get("refreshToken") or rep_cfg.get("accessToken") or "").strip()))
                    or (provider in ("m365", "microsoft", "graph") and bool(str(rep_cfg.get("refreshToken") or rep_cfg.get("accessToken") or "").strip()))
                )
                if not has_relay:
                    branch = "fail"
                    detail = "Email relay not configured: configure Google Workspace (Gmail), Microsoft 365, or External SMTP in Settings → Scheduled Reports (direct sending is disabled)."
                else:
                    try:
                        from report_mailer import send_report_email
                        mail_cfg = dict(rep_cfg)
                        if to_addr:
                            mail_cfg["to"] = to_addr
                        res = send_report_email(mail_cfg, subj, body or subj, [])
                        if res.get("ok"):
                            detail = f"Email sent via {res.get('provider')} to {', '.join(res.get('recipients') or [])}"
                        else:
                            branch = "fail"
                            detail = f"Email failed: {res.get('error') or 'unknown error'}"
                    except Exception as exc:
                        branch = "fail"
                        detail = f"Email error: {exc}"
        elif ntype == "act_postmortem":
            title = str(cfg.get("title") or "Automated Incident Post-Mortem")
            if dry_run:
                detail = f"Dry-run generate Post-Mortem: '{title}'"
            else:
                try:
                    from lanmap_v49_features import generate_postmortem
                    r = generate_postmortem(saved, topology, data_dir, {"title": title, "nodeId": str(cfg.get("target") or ""), "durationMin": int(cfg.get("durationMin") or 15)})
                    detail = f"Generated Post-Mortem {(r.get('postmortem') or {}).get('id')}"
                except Exception as exc:
                    branch = "fail"
                    detail = f"Post-Mortem error: {exc}"
        elif ntype == "act_itglue_sync":
            if dry_run:
                detail = "Dry-run IT Glue MSP Documentation Sync"
            else:
                try:
                    from lanmap_v48_features import sync_itglue
                    r = sync_itglue(saved, topology, data_dir, dry_run=False)
                    branch = "ok" if r.get("ok") else "fail"
                    detail = f"IT Glue synced {r.get('syncedCount')}/{r.get('deviceCount')} devices"
                except Exception as exc:
                    branch = "fail"
                    detail = f"IT Glue sync error: {exc}"
        elif ntype == "act_cmdb_sync":
            if dry_run:
                detail = "Dry-run NetBox / Snipe-IT CMDB Sync"
            else:
                try:
                    from lanmap_v49_features import sync_cmdb
                    r = sync_cmdb(saved, topology, data_dir, dry_run=False)
                    branch = "ok" if r.get("ok") else "fail"
                    detail = str(r.get("summary") or "CMDB synced")
                except Exception as exc:
                    branch = "fail"
                    detail = f"CMDB sync error: {exc}"
        elif ntype == "notify_audio":
            kind = str(cfg.get("kind") or "alert")
            msg = str(cfg.get("message") or node.get("label") or "LAN NOC Alert")
            extra["audioEvent"] = {"kind": kind, "message": msg}
            detail = f"Audio {kind}: {msg}" + (" [dry-run]" if dry_run else "")
        elif ntype == "act_bash_ssh" or ntype == "act_powershell":
            mode = "bash_ssh" if ntype == "act_bash_ssh" else str(cfg.get("psMode") or "powershell_ssh")
            host = str(cfg.get("host") or "").strip()
            if dry_run:
                detail = f"Dry-run {mode} on {host or 'localhost'} ({len(str(cfg.get('script') or ''))} chars)"
            else:
                try:
                    res = run_remote_script(
                        data_dir,
                        host=host,
                        script=str(cfg.get("script") or ""),
                        mode=mode,
                        user=str(cfg.get("user") or "root"),
                        port=int(cfg.get("port") or 22),
                        key_id=str(cfg.get("keyId") or ""),
                    )
                    branch = "ok" if res.get("ok") else "fail"
                    out_snip = (res.get("stdout") or res.get("stderr") or "").strip().splitlines()
                    detail = f"Exit {res.get('exitCode')} ({res.get('durationMs')}ms): {(out_snip[0] if out_snip else 'done')[:120]}"
                except Exception as exc:
                    branch = "fail"
                    detail = f"Script error: {exc}"
        elif ntype == "act_ansible":
            pb = str(cfg.get("playbook") or "").strip()
            if dry_run:
                detail = f"Dry-run Ansible playbook '{pb or 'ping-all.yml'}'"
            else:
                try:
                    from lanmap_ansible import run_playbook_async
                    r = run_playbook_async(data_dir, topology, pb or "ping-all.yml", limit_target=str(cfg.get("limit") or ""))
                    branch = "ok" if r.get("ok") else "fail"
                    detail = f"Started playbook {pb}" if r.get("ok") else str(r.get("error") or "Failed")
                except Exception as exc:
                    branch = "fail"
                    detail = f"Ansible error: {exc}"
        elif ntype == "trigger_rmm_endpoint":
            aid = str(cfg.get("agentId") or "").strip()
            metric = str(cfg.get("condition") or "service_down").strip()
            svc = str(cfg.get("serviceName") or "").strip()
            detail = f"Endpoint alert trigger ({metric}{': ' + svc if svc else ''}) on {aid or 'any RMM agent'}"
        elif ntype == "logic_rmm_wait":
            aid = str(cfg.get("agentId") or "").strip()
            svc = str(cfg.get("serviceName") or "").strip()
            tsec = int(cfg.get("timeoutSec") or 60)
            if dry_run:
                detail = f"Dry-run wait up to {tsec}s for '{svc or 'service'}' on {aid or 'agent'} to recover"
            else:
                try:
                    from lanmap_rmm_agent import list_rmm_agents
                    agents = list_rmm_agents(data_dir).get("agents") or []
                    ag = next((a for a in agents if a.get("agent_id") == aid or a.get("hostname") == aid), None)
                    if not ag:
                        branch = "fail"
                        detail = f"RMM agent '{aid}' not found"
                    else:
                        bad_svcs = [s for s in (ag.get("telemetry", {}).get("services") or []) if str(s.get("name") or "").lower() == svc.lower() and str(s.get("status") or "").lower() != "running"]
                        if bad_svcs:
                            branch = "fail"
                            detail = f"Service '{svc}' still unhealthy on {ag.get('hostname')}"
                        else:
                            branch = "ok"
                            detail = f"Service '{svc or 'endpoint'}' healthy on {ag.get('hostname')}"
                except Exception as exc:
                    branch = "fail"
                    detail = f"RMM check error: {exc}"
        elif ntype == "act_rmm_script":
            aid = str(cfg.get("agentId") or "").strip()
            shell = str(cfg.get("shell") or "bash").strip()
            script = str(cfg.get("script") or "").strip()
            if dry_run:
                detail = f"Dry-run signed RMM {shell} script on {aid or 'agent'} ({len(script)} chars)"
            else:
                try:
                    from lanmap_rmm_agent import dispatch_signed_command
                    r = dispatch_signed_command(data_dir, aid, script, shell=shell, script_name="Flow Remediation", actor="flow")
                    branch = "ok" if r.get("ok") else "fail"
                    detail = f"Queued signed command {r.get('command', {}).get('cmd_id')}" if r.get("ok") else str(r.get("error") or "Failed")
                except Exception as exc:
                    branch = "fail"
                    detail = f"RMM script error: {exc}"
        elif ntype == "act_semaphore":
            tid = str(cfg.get("templateId") or "").strip()
            if dry_run:
                detail = f"Dry-run Semaphore/AWX Template #{tid or '?'}"
            else:
                try:
                    from lanmap_ansible import trigger_bridge_template
                    r = trigger_bridge_template(saved, tid)
                    detail = f"Triggered {r.get('provider')} template #{tid}"
                except Exception as exc:
                    branch = "fail"
                    detail = f"Semaphore error: {exc}"
        elif ntype == "act_wol":
            mac = str(cfg.get("mac") or "").strip()
            if dry_run:
                detail = f"Dry-run WoL Magic Packet → {mac or 'AA:BB:CC:DD:EE:FF'}"
            else:
                try:
                    send_wol_magic_packet(mac)
                    detail = f"Sent WoL Magic Packet to {mac}"
                except Exception as exc:
                    branch = "fail"
                    detail = f"WoL error: {exc}"
        elif ntype == "act_plug":
            # These three used to report success in a live run without doing anything.
            tgt = _rv(cfg.get("target") or cfg.get("plug") or "").strip()
            off = max(2, min(30, int(cfg.get("offSec") or 10)))
            if dry_run:
                detail = f"Dry-run power-cycle smart plug '{tgt or 'plug'}' ({off}s off)"
            else:
                try:
                    from lanmap_v33_features import power_cycle_plug
                    r = power_cycle_plug(saved, {"kind": str(cfg.get("kind") or "shelly"), "target": tgt, "delaySec": off})
                    branch = "ok" if r.get("ok") else "fail"
                    detail = f"Power-cycled {tgt} ({off}s)" if r.get("ok") else f"Smart plug failed: {r.get('error') or 'unknown error'}"
                except Exception as exc:
                    branch = "fail"
                    detail = f"Smart plug error: {exc}"
        elif ntype == "act_docker":
            cont = _rv(cfg.get("container") or "").strip()
            act = str(cfg.get("action") or "restart").strip().lower()
            if dry_run:
                detail = f"Dry-run Docker {act} '{cont or 'container'}'"
            elif not cont:
                branch = "fail"
                detail = "Docker block has no container name or ID"
            else:
                try:
                    from lanmap_v37_features import run_docker_quick_action
                    r = run_docker_quick_action(cont, act, host=_rv(cfg.get("host") or ""), port=int(cfg.get("port") or 2375))
                    branch = "ok" if r.get("ok") else "fail"
                    detail = f"Docker {act} {cont}: {'done' if r.get('ok') else r.get('error') or 'failed'}"
                except Exception as exc:
                    branch = "fail"
                    detail = f"Docker error: {exc}"
        elif ntype == "act_proxmox":
            vmid = _rv(cfg.get("vmid") or "").strip()
            act = str(cfg.get("action") or "reboot").strip().lower()
            if dry_run:
                detail = f"Dry-run Proxmox {act} VM/CT {vmid or '?'}"
            elif not vmid or not str(cfg.get("node") or "").strip():
                branch = "fail"
                detail = "Proxmox block needs the node name and VM/CT ID"
            else:
                try:
                    from lanmap_v37_features import run_proxmox_quick_action
                    r = run_proxmox_quick_action(saved, str(cfg.get("node")), str(cfg.get("vmtype") or "qemu"), vmid, act)
                    branch = "ok" if r.get("ok") else "fail"
                    detail = f"Proxmox {act} {vmid}: {'done' if r.get('ok') else r.get('error') or 'failed'}"
                except Exception as exc:
                    branch = "fail"
                    detail = f"Proxmox error: {exc}"
        elif ntype == "notify_alert":
            msg = _rv(cfg.get("message") or node.get("label") or "LAN NOC flow alert")
            title = _rv(cfg.get("title") or str(flow.get("name") or "LAN NOC Flow"))
            if dry_run:
                detail = f"Dry-run routed alert: '{msg[:80]}'"
            else:
                try:
                    from lanmap_v38_features import send_routed_alert
                    r = send_routed_alert(saved, title, msg, severity=str(cfg.get("severity") or "warning"))
                    branch = "ok" if r.get("ok") else "fail"
                    detail = f"Alert sent: {msg[:80]}" if r.get("ok") else f"Alert not sent: {r.get('error') or r.get('reason') or 'alert routing not configured'}"
                except Exception as exc:
                    branch = "fail"
                    detail = f"Alert error: {exc}"
        else:
            branch = "fail"
            detail = f"Unknown block type '{ntype}': nothing was done"

        ctx["prev.output"] = detail
        step_rec = {
            "ts": ts,
            "nodeId": nid,
            "label": str(node.get("label") or ntype),
            "type": ntype,
            "branch": branch,
            "detail": detail,
        }
        if extra:
            step_rec.update(extra)
        trace.append(step_rec)

        for e in edges:
            if str(e.get("from")) == nid:
                eb = str(e.get("branch") or "ok")
                if eb in (branch, "any", "next"):
                    queue.append(str(e.get("to")))

    dur_ms = int((time.monotonic() - t_start) * 1000)
    has_fail = any(x.get("branch") == "fail" for x in trace)
    _record_flow_history(data_dir, {
        "ts": time.strftime("%Y-%m-%d %H:%M:%S"),
        "flowId": flow_id,
        "flowName": str(flow.get("name") or flow_id),
        "dryRun": dry_run,
        "steps": len(trace),
        "status": "warn" if has_fail else "ok",
        "durationMs": dur_ms,
    })

    return {"ok": True, "flowId": flow_id, "dryRun": dry_run, "durationMs": dur_ms, "trace": trace}


# ── 4. Wake-on-LAN (WoL) & Dependency Boot Orchestrator ──────────────────────

def send_wol_magic_packet(mac: str, broadcast: str = "255.255.255.255", port: int = 9) -> dict[str, Any]:
    clean = re.sub(r"[^0-9a-fA-F]", "", str(mac or ""))
    if len(clean) != 12:
        raise ValueError("Valid MAC address (12 hex digits) is required")
    mac_bytes = bytes.fromhex(clean)
    packet = b"\xff" * 6 + mac_bytes * 16
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
    try:
        sock.sendto(packet, (broadcast or "255.255.255.255", int(port or 9)))
    finally:
        sock.close()
    fmt = ":".join(clean[i:i + 2].upper() for i in range(0, 12, 2))
    return {"ok": True, "mac": fmt, "broadcast": broadcast, "port": int(port or 9)}


def list_boot_sequences(saved: dict[str, Any]) -> list[dict[str, Any]]:
    arr = (saved or {}).get("v41BootSeq")
    return list(arr) if isinstance(arr, list) else []


def save_boot_sequence(saved: dict[str, Any], body: dict[str, Any]) -> dict[str, Any]:
    name = str(body.get("name") or "").strip()[:64]
    steps = body.get("steps") if isinstance(body.get("steps"), list) else []
    if not name or not steps:
        raise ValueError("Sequence name and at least one step are required")
    seq = {
        "id": str(body.get("id") or ("boot_" + secrets.token_hex(5))),
        "name": name,
        "steps": steps[:15],
    }
    arr = [s for s in list_boot_sequences(saved) if str(s.get("id")) != seq["id"]]
    arr.insert(0, seq)
    saved["v41BootSeq"] = arr[:20]
    return seq


def delete_boot_sequence(saved: dict[str, Any], seq_id: str) -> list[dict[str, Any]]:
    arr = [s for s in list_boot_sequences(saved) if str(s.get("id")) != str(seq_id)]
    saved["v41BootSeq"] = arr
    return arr


def run_boot_sequence(saved: dict[str, Any], seq_id: str) -> dict[str, Any]:
    seq = next((s for s in list_boot_sequences(saved) if str(s.get("id")) == str(seq_id)), None)
    if not seq:
        raise ValueError("Boot sequence not found")
    log = []
    for st in seq.get("steps") or []:
        lbl = str(st.get("label") or st.get("mac") or "Host")
        mac = str(st.get("mac") or "").strip()
        wait_ip = str(st.get("waitIp") or "").strip()
        wait_port = int(st.get("waitPort") or 22)
        if mac:
            send_wol_magic_packet(mac)
            log.append({"label": lbl, "action": "wol", "status": "sent", "detail": f"WoL → {mac}"})
        if wait_ip:
            # Wait until the host answers before the next step (it used to check once, 1.5 s after the packet).
            # Port 22 is the UI default; Windows hosts usually answer on 3389/445 instead.
            ports = [wait_port] + [p for p in (3389, 445, 443, 80) if p != wait_port]
            limit = max(10, min(300, int(st.get("waitSec") or 120)))
            t0 = time.monotonic()
            up_port = 0
            while time.monotonic() - t0 < limit and not up_port:
                up_port = next((p for p in ports if _tcp_or_ping_check(wait_ip, p, timeout=1.0)), 0)
                if not up_port:
                    time.sleep(3)
            secs = int(time.monotonic() - t0)
            if not up_port:
                log.append({"label": lbl, "action": "check", "status": "timeout", "detail": f"{wait_ip} did not come up within {limit}s"})
                return {"ok": False, "sequence": seq["name"], "log": log, "error": f"{lbl}: {wait_ip} did not come up within {limit}s, sequence stopped"}
            log.append({"label": lbl, "action": "check", "status": "ok", "detail": f"{wait_ip}:{up_port} up after {secs}s"})
    return {"ok": True, "sequence": seq["name"], "log": log}


# ── 5. 3-2-1 Backup Health Auditor ───────────────────────────────────────────

def build_backup_audit(saved: dict[str, Any], data_dir: Path) -> dict[str, Any]:
    d = Path(data_dir)
    now = time.time()
    checks: list[dict[str, Any]] = []

    def _file_check(title: str, path: Path, tier: str, max_age_h: float = 168.0) -> None:
        if path.is_file():
            age_h = round((now - path.stat().st_mtime) / 3600.0, 1)
            ok = age_h <= max_age_h
            checks.append({"name": title, "tier": tier, "status": "ok" if ok else "warn", "detail": f"Updated {age_h}h ago ({path.stat().st_size} B)"})
        else:
            checks.append({"name": title, "tier": tier, "status": "missing", "detail": "Not found"})

    _file_check("Local Topology Store", d / "topology.json", "Copy 1 (Local)")
    _file_check("Local Settings Store", d / "settings.json", "Copy 1 (Local)")

    git_dir = d / "git-backup" / ".git"
    if git_dir.is_dir():
        checks.append({"name": "Git Config & Topology History", "tier": "Copy 2 (Versioned)", "status": "ok", "detail": "Active local Git repo"})
    else:
        checks.append({"name": "Git Config & Topology History", "tier": "Copy 2 (Versioned)", "status": "warn", "detail": "Not initialized yet"})

    gd = (saved or {}).get("gdrive") if isinstance((saved or {}).get("gdrive"), dict) else {}
    if gd.get("enabled") or gd.get("folderId"):
        checks.append({"name": "Google Drive Off-Site Sync", "tier": "Copy 3 (Off-Site)", "status": "ok", "detail": "Configured"})
    else:
        checks.append({"name": "Google Drive Off-Site Sync", "tier": "Copy 3 (Off-Site)", "status": "warn", "detail": "Off-site cloud backup not enabled"})

    tn = (saved or {}).get("truenas") if isinstance((saved or {}).get("truenas"), dict) else {}
    if tn.get("host"):
        checks.append({"name": "TrueNAS / ZFS Snapshots", "tier": "Copy 2 (NAS)", "status": "ok", "detail": f"Linked ({tn.get('host')})"})

    ok_cnt = sum(1 for c in checks if c["status"] == "ok")
    score = int(round((ok_cnt / max(1, len(checks))) * 100))
    grade = "A+" if score >= 95 else ("A" if score >= 80 else ("B" if score >= 60 else "C"))
    return {"ok": True, "score": score, "grade": grade, "checks": checks}


# ── 6. Rack Power Cost (€/month) & Thermal (BTU/hr) Calculator ───────────────

def build_power_cost_summary(
    saved: dict[str, Any],
    topology: dict[str, Any],
    eur_per_kwh: float | None = None,
    cabinets: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    cfg = (saved or {}).get("v41PowerCfg") or {}
    if not isinstance(cfg, dict):
        cfg = {}
    rate = float(eur_per_kwh if eur_per_kwh is not None else ((saved or {}).get("v41PowerRateEur") or 0.15))
    rate = max(0.01, min(5.0, rate))
    include_rack = bool(cfg.get("includeRack", True))
    extra_devices = cfg.get("extraDevices") if isinstance(cfg.get("extraDevices"), list) else []

    nodes = (topology or {}).get("nodes") or []
    node_map = {str(n.get("id") or ""): n for n in nodes}
    racks = cabinets if isinstance(cabinets, list) else (((saved or {}).get("v24Rack") or {}).get("cabinets") or [])

    total_w = 0.0
    top_consumers: list[dict[str, Any]] = []
    rack_slot_count = 0

    if include_rack:
        for cab in racks:
            for sl in (cab.get("slots") or []):
                w = float(sl.get("watts") or 0.0)
                if w <= 0:
                    continue
                rack_slot_count += 1
                nid = str(sl.get("nodeId") or "")
                lbl = str(sl.get("label") or (node_map.get(nid) or {}).get("label") or nid or "Rack Device")
                total_w += w
                top_consumers.append({"label": lbl, "watts": round(w, 1), "source": "rack"})

    for ex in extra_devices:
        if not isinstance(ex, dict):
            continue
        w = float(ex.get("watts") or 0.0)
        lbl = str(ex.get("label") or "").strip()
        if lbl and w > 0:
            total_w += w
            top_consumers.append({"label": lbl, "watts": round(w, 1), "source": "extra"})

    top_consumers.sort(key=lambda x: x["watts"], reverse=True)
    kwh_month = round((total_w / 1000.0) * 24.0 * 30.4, 1)
    eur_month = round(kwh_month * rate, 2)
    eur_year = round(eur_month * 12.0, 2)
    btu_hr = round(total_w * 3.412, 0)
    return {
        "ok": True,
        "rateEurKwh": rate,
        "includeRack": include_rack,
        "extraDevices": extra_devices,
        "rackDeviceCount": rack_slot_count,
        "totalWatts": round(total_w, 1),
        "kwhMonth": kwh_month,
        "eurMonth": eur_month,
        "eurYear": eur_year,
        "btuHr": btu_hr,
        "topConsumers": top_consumers[:6],
    }


# ── 7. Saved Remote Console Scripts Library ──────────────────────────────────

def list_saved_scripts(saved: dict[str, Any]) -> list[dict[str, Any]]:
    arr = (saved or {}).get("v41SavedScripts")
    return list(arr) if isinstance(arr, list) else []


def save_console_script(saved: dict[str, Any], body: dict[str, Any]) -> dict[str, Any]:
    name = str(body.get("name") or "").strip()[:64]
    script = str(body.get("script") or "").strip()[:8000]
    if not name or not script:
        raise ValueError("Script name and content are required")
    item = {
        "id": str(body.get("id") or ("scr_" + secrets.token_hex(5))),
        "name": name,
        "mode": str(body.get("mode") or "bash_ssh").strip(),
        "script": script,
        "host": str(body.get("host") or "").strip()[:120],
        "user": str(body.get("user") or "").strip()[:64],
        "port": int(body.get("port") or 22),
        "keyId": str(body.get("keyId") or "").strip()[:64],
    }
    arr = [s for s in list_saved_scripts(saved) if str(s.get("id")) != item["id"]]
    arr.insert(0, item)
    saved["v41SavedScripts"] = arr[:40]
    return item


def delete_console_script(saved: dict[str, Any], script_id: str) -> list[dict[str, Any]]:
    arr = [s for s in list_saved_scripts(saved) if str(s.get("id")) != str(script_id)]
    saved["v41SavedScripts"] = arr
    return arr
