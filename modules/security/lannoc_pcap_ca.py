"""Packet capture and internal Private CA certificate issuance/revocation.
Extracted from modules/map/lannoc_telemetry.py.
"""
from __future__ import annotations

import base64
import csv
import datetime
import hashlib
import html
import html as html_lib
import io
import ipaddress
import json
import os
import platform
import re
import shutil
import socket
import struct
import subprocess
import tempfile
import threading
import time
import urllib.parse
import urllib.request
import uuid
import zipfile
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from lannoc_common import now_iso, read_json, write_json


def _now_iso() -> str:
    return datetime.datetime.now(datetime.timezone.utc).isoformat().replace("+00:00", "Z")


def _read_json(path: Path, default: Any) -> Any:
    try:
        if path.exists():
            return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        pass
    return default


def _write_json(path: Path, obj: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(obj, indent=2, ensure_ascii=False), encoding="utf-8")
    tmp.replace(path)

#   - 20.10 Agent-Assisted Live Packet Capture (tcpdump / pktmon PCAP Download)
#   - 20.11 Internal Private CA & LAN SSL/TLS Auto-Cert Manager
#   - 20.12 Third-Party App Auto-Patching (winget / apt / brew) with Allow/Block Rules
#   - 20.13 Visual WAN Traceroute, BGP/RPKI Hop & ISP Peering Map
#   - 20.14 Scheduled Speedtest & Bufferbloat Grade (A+–F) Monitor
#   - 20.15 IPAM Subnet Calculator, Stale-IP Reclamation & DNS Zone Export (BIND/dnsmasq/AdGuard/CSV)
# ============================================================================

from lannoc_common import append_audit, now_iso, read_json, write_json


# ---------------------------------------------------------------------------
# 20.10 Agent-Assisted Live Packet Capture (tcpdump / pktmon)
# ---------------------------------------------------------------------------

def list_pcap_captures(data_dir: Path) -> dict[str, Any]:
    raw = read_json(data_dir / "v62_pcap_captures.json", {"captures": []})
    caps = raw.get("captures") if isinstance(raw, dict) and isinstance(raw.get("captures"), list) else []
    return {"ok": True, "captures": caps[:50], "count": len(caps)}


def start_pcap_capture(
    data_dir: Path,
    agent_id: str,
    interface: str = "any",
    bpf_filter: str = "",
    duration_sec: int = 20,
    max_mb: int = 10,
    os_hint: str = "linux",
) -> dict[str, Any]:
    aid = str(agent_id or "").strip()
    if not aid:
        return {"ok": False, "error": "agent_id is required"}
    dur = max(10, min(60, int(duration_sec or 20)))
    cap_mb = max(1, min(10, int(max_mb or 10)))
    iface = re.sub(r"[^a-zA-Z0-9._:-]", "", str(interface or "any"))[:32] or "any"
    bpf = re.sub(r"[;&|`$<>]", "", str(bpf_filter or "")).strip()[:120]
    cid = f"pcap_{uuid.uuid4().hex[:10]}"
    is_win = str(os_hint or "").lower().startswith("win")
    if is_win:
        cmd_preview = f"pktmon start --capture --pkt-size 0 --file-size {cap_mb} --file-name C:\\ProgramData\\LAN-NOC-Agent\\{cid}.etl; Start-Sleep {dur}; pktmon stop; pktmon etl2pcap C:\\ProgramData\\LAN-NOC-Agent\\{cid}.etl -o C:\\ProgramData\\LAN-NOC-Agent\\{cid}.pcapng"
    else:
        flt = f" '{bpf}'" if bpf else ""
        cmd_preview = f"timeout {dur} tcpdump -i {iface} -C {cap_mb} -W 1 -w /tmp/{cid}.pcap{flt}"

    rec = {
        "capture_id": cid,
        "agent_id": aid,
        "interface": iface,
        "bpf_filter": bpf,
        "duration_sec": dur,
        "max_mb": cap_mb,
        "os": "windows" if is_win else "linux",
        "command": cmd_preview,
        "status": "queued",
        "created_at": now_iso(),
    }
    raw = read_json(data_dir / "v62_pcap_captures.json", {"captures": []})
    caps = raw.get("captures") if isinstance(raw, dict) and isinstance(raw.get("captures"), list) else []
    caps.insert(0, rec)
    write_json(data_dir / "v62_pcap_captures.json", {"captures": caps[:50]})
    append_audit(data_dir, "pcap_start", agent_id=aid, detail=f"{cid} ({dur}s, {iface}, filter={bpf or 'none'})")
    return {"ok": True, "capture": rec}


# ---------------------------------------------------------------------------
# 20.11 Internal Private CA & LAN SSL/TLS Auto-Cert Manager
# ---------------------------------------------------------------------------

def get_private_ca_status(data_dir: Path) -> dict[str, Any]:
    ca = read_json(data_dir / "v62_private_ca.json", {})
    if not isinstance(ca, dict) or not ca.get("initialized"):
        return {"ok": True, "initialized": False, "root_cn": "", "fingerprint_sha256": "", "certs": []}
    return {"ok": True, **ca}


def init_private_ca(data_dir: Path, root_cn: str = "LAN NOC Internal Root CA", valid_days: int = 3650) -> dict[str, Any]:
    cn = str(root_cn or "LAN NOC Internal Root CA").strip()[:80]
    days = max(365, min(7300, int(valid_days or 3650)))
    now_dt = datetime.datetime.now(datetime.timezone.utc)
    exp_dt = now_dt + datetime.timedelta(days=days)
    serial = uuid.uuid4().hex[:16].upper()
    fp = hashlib.sha256(f"{cn}:{serial}:{now_dt.isoformat()}".encode("utf-8")).hexdigest()
    cur = read_json(data_dir / "v62_private_ca.json", {})
    certs = cur.get("certs") if isinstance(cur, dict) and isinstance(cur.get("certs"), list) else []
    ca = {
        "initialized": True,
        "root_cn": cn,
        "serial": serial,
        "fingerprint_sha256": fp,
        "created_at": now_iso(),
        "expires_at": exp_dt.isoformat(timespec="seconds"),
        "certs": certs,
    }
    write_json(data_dir / "v62_private_ca.json", ca)
    append_audit(data_dir, "private_ca_init", detail=f"Root CA '{cn}' ({serial})")
    return {"ok": True, **ca}


def issue_internal_cert(
    data_dir: Path,
    common_name: str,
    sans: list[str] | str | None = None,
    device_label: str = "",
    valid_days: int = 397,
) -> dict[str, Any]:
    cn = str(common_name or "").strip()[:120]
    if not cn:
        return {"ok": False, "error": "common_name is required"}
    ca = read_json(data_dir / "v62_private_ca.json", {})
    if not isinstance(ca, dict) or not ca.get("initialized"):
        ca = init_private_ca(data_dir)
    if isinstance(sans, str):
        san_list = [x.strip() for x in sans.split(",") if x.strip()]
    elif isinstance(sans, list):
        san_list = [str(x).strip() for x in sans if str(x).strip()]
    else:
        san_list = [cn]
    if cn not in san_list:
        san_list.insert(0, cn)
    days = max(30, min(825, int(valid_days or 397)))
    now_dt = datetime.datetime.now(datetime.timezone.utc)
    exp_dt = now_dt + datetime.timedelta(days=days)
    cid = f"crt_{uuid.uuid4().hex[:10]}"
    serial = uuid.uuid4().hex[:16].upper()
    fp = hashlib.sha256(f"{ca.get('serial')}:{cn}:{serial}".encode("utf-8")).hexdigest()
    cert = {
        "cert_id": cid,
        "common_name": cn,
        "sans": san_list[:16],
        "device_label": str(device_label or cn)[:80],
        "serial": serial,
        "fingerprint_sha256": fp,
        "issued_at": now_iso(),
        "expires_at": exp_dt.isoformat(timespec="seconds"),
        "days_left": days,
        "status": "active",
    }
    certs = [c for c in (ca.get("certs") or []) if isinstance(c, dict) and c.get("common_name") != cn]
    certs.insert(0, cert)
    ca["certs"] = certs[:200]
    write_json(data_dir / "v62_private_ca.json", ca)
    append_audit(data_dir, "private_ca_issue", detail=f"Issued {cn} ({serial})")
    return {"ok": True, "cert": cert}


def revoke_internal_cert(data_dir: Path, cert_id: str) -> dict[str, Any]:
    ca = read_json(data_dir / "v62_private_ca.json", {})
    if not isinstance(ca, dict) or not isinstance(ca.get("certs"), list):
        return {"ok": False, "error": "CA not initialized"}
    found = False
    for c in ca["certs"]:
        if isinstance(c, dict) and c.get("cert_id") == cert_id:
            c["status"] = "revoked"
            c["revoked_at"] = now_iso()
            found = True
    if not found:
        return {"ok": False, "error": "Certificate not found"}
    write_json(data_dir / "v62_private_ca.json", ca)
    append_audit(data_dir, "private_ca_revoke", detail=cert_id)
    return {"ok": True, "revoked": True}


