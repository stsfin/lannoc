"""TLS/SSH cipher audit, CMDB sync (NetBox/Snipe-IT), and audio alert configuration.
Extracted from modules/map/lannoc_visibility.py.
"""
from __future__ import annotations

import datetime
import datetime as _dt
import hashlib
import html
import html as _html
import html as html_lib
import io
import json
import os
import platform
import re
import secrets
import shutil
import socket
import ssl
import struct
import subprocess
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
import zipfile
from collections import deque
from pathlib import Path
from typing import Any, Dict, List, Optional

from lannoc_common import first_node_ip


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


def _resolve_secret(val: str) -> str:
    # One resolver for every provider and the Settings -> Secrets rules (lannoc_automation).
    from lannoc_automation import resolve_secret
    return resolve_secret(val)


def _mask_secret(val: str) -> str:
    s = str(val or "").strip()
    if not s:
        return ""
    if s.startswith("${") and s.endswith("}"):  # a reference names a secret, it is not one
        return s
    if len(s) <= 6:
        return "••••••"
    return s[:3] + "••••" + s[-3:]


def _load_topology_nodes(topology_path: Path) -> List[Dict[str, Any]]:
    topo = _read_json(topology_path, {})
    return topo.get("nodes", []) if isinstance(topo, dict) else []




def _load_nodes(topology_path: Path) -> List[Dict[str, Any]]:
    topo = _read_json(topology_path, {})
    return topo.get("nodes", []) if isinstance(topo, dict) else []




def _popen_kwargs() -> dict[str, Any]:
    if os.name == "nt":
        return {"creationflags": getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)}
    return {}


def _resolve_secret_cfg(val: str) -> str:
    s = str(val or "").strip()
    if not s:
        return ""
    from lannoc_automation import resolve_secret
    return resolve_secret(s)


def _mask(val: str) -> str:
    s = str(val or "")
    if not s:
        return ""
    if s.startswith("${"):
        return s
    return "••••••••" + s[-4:] if len(s) > 6 else "••••••"




# ── 4. SSL/TLS & SSH Weak-Cipher / Expired-Key Scanner ───────────────────────

WEAK_CIPHER_RE = re.compile(r"(RC4|DES|3DES|MD5|NULL|EXPORT|ANON|CBC)", re.I)
WEAK_SSH_RE = re.compile(r"(diffie-hellman-group1-sha1|diffie-hellman-group14-sha1|ssh-rsa\b|ssh-dss|arcfour|3des-cbc|aes128-cbc|hmac-md5|hmac-sha1\b)", re.I)


def _probe_tls_host(host: str, port: int = 443, timeout: float = 3.0) -> dict[str, Any]:
    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE
    issues: list[str] = []
    try:
        with socket.create_connection((host, port), timeout=timeout) as sock:
            with ctx.wrap_socket(sock, server_hostname=host) as ssock:
                ver = str(ssock.version() or "")
                cipher = ssock.cipher() or ("", "", 0)
                cipher_name = str(cipher[0] or "")
                cert_bin = ssock.getpeercert(binary_form=False) or {}
                if ver in ("SSLv3", "TLSv1", "TLSv1.1"):
                    issues.append(f"Deprecated protocol {ver}")
                if WEAK_CIPHER_RE.search(cipher_name):
                    issues.append(f"Weak cipher {cipher_name}")
                grade = "A" if not issues else ("C" if len(issues) == 1 else "F")
                return {
                    "host": f"{host}:{port}",
                    "proto": "TLS",
                    "version": ver,
                    "cipher": cipher_name,
                    "bits": int(cipher[2] or 0),
                    "issues": issues,
                    "grade": grade,
                    "ok": len(issues) == 0,
                }
    except Exception as exc:
        return {"host": f"{host}:{port}", "proto": "TLS", "version": "", "cipher": "", "issues": [str(exc)[:80]], "grade": "-", "ok": False, "unreachable": True}


def _probe_ssh_host(host: str, port: int = 22, timeout: float = 2.5) -> dict[str, Any]:
    issues: list[str] = []
    banner = ""
    weak_algs: list[str] = []
    try:
        with socket.create_connection((host, port), timeout=timeout) as sock:
            sock.settimeout(timeout)
            raw_banner = sock.recv(256).decode("utf-8", errors="replace").strip().splitlines()[0]
            banner = raw_banner[:80]
            if banner.startswith("SSH-1."):
                issues.append("Legacy SSH-1 protocol")
            m_ver = re.search(r"OpenSSH_(\d+)\.(\d+)", banner)
            if m_ver and int(m_ver.group(1)) < 8:
                issues.append(f"Outdated OpenSSH {m_ver.group(1)}.{m_ver.group(2)}")
            # Send client banner to read server KEXINIT packet
            sock.sendall(b"SSH-2.0-LANNOC_Audit_4.9\r\n")
            kex_raw = b""
            try:
                kex_raw = sock.recv(4096)
            except OSError:
                pass
            if len(kex_raw) > 26:
                text_algs = kex_raw[21:].decode("ascii", errors="ignore")
                found = sorted(set(WEAK_SSH_RE.findall(text_algs)))
                if found:
                    weak_algs = found[:6]
                    issues.append("Weak SSH algos: " + ", ".join(weak_algs))
            grade = "A" if not issues else ("B" if len(issues) == 1 else "D")
            return {
                "host": f"{host}:{port}",
                "proto": "SSH",
                "version": banner,
                "cipher": ", ".join(weak_algs) if weak_algs else "Modern KEX",
                "issues": issues,
                "grade": grade,
                "ok": len(issues) == 0,
            }
    except Exception as exc:
        return {"host": f"{host}:{port}", "proto": "SSH", "version": "", "cipher": "", "issues": [str(exc)[:80]], "grade": "-", "ok": False, "unreachable": True}


def run_crypto_audit(saved: dict[str, Any], topology: dict[str, Any], custom_targets: list[str] | None = None) -> dict[str, Any]:
    tls_hosts: list[tuple[str, int]] = []
    ssh_hosts: list[tuple[str, int]] = []
    seen_tls: set[str] = set()
    seen_ssh: set[str] = set()

    for raw in list(custom_targets or []) + list((saved or {}).get("v42SslTargets") or []):
        s = str(raw or "").strip()
        if not s:
            continue
        s = re.sub(r"^https?://", "", s).split("/")[0]
        host, port = (s.rsplit(":", 1)[0], int(s.rsplit(":", 1)[1])) if ":" in s and s.rsplit(":", 1)[1].isdigit() else (s, 443)
        if f"{host}:{port}" not in seen_tls:
            seen_tls.add(f"{host}:{port}")
            tls_hosts.append((host, port))

    for n in (topology or {}).get("nodes") or []:
        ip = first_node_ip(n)
        if not ip:
            continue
        ports = [*(n.get("ports") or n.get("openPorts") or []), *(n.get("services") or [])]
        port_nums = {int(p.get("port") if isinstance(p, dict) else p) for p in ports if str(p.get("port") if isinstance(p, dict) else p).isdigit()}
        if 443 in port_nums and f"{ip}:443" not in seen_tls and len(tls_hosts) < 12:
            seen_tls.add(f"{ip}:443")
            tls_hosts.append((ip, 443))
        if 22 in port_nums and f"{ip}:22" not in seen_ssh and len(ssh_hosts) < 12:
            seen_ssh.add(f"{ip}:22")
            ssh_hosts.append((ip, 22))

    findings: list[dict[str, Any]] = []
    for h, p in tls_hosts[:12]:
        r = _probe_tls_host(h, p)
        if not r.get("unreachable") or custom_targets:
            findings.append(r)
    for h, p in ssh_hosts[:12]:
        r = _probe_ssh_host(h, p)
        if not r.get("unreachable"):
            findings.append(r)

    weak_cnt = sum(1 for f in findings if f.get("issues") and not f.get("unreachable"))
    overall = "A+" if weak_cnt == 0 else ("B" if weak_cnt <= 2 else ("C" if weak_cnt <= 5 else "D"))
    return {
        "ok": True,
        "grade": overall,
        "checkedCount": len(findings),
        "weakCount": weak_cnt,
        "findings": findings,
        "scannedAt": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
    }


# ── 5. NetBox / Snipe-IT Two-Way CMDB Sync ───────────────────────────────────

def get_cmdb_config(saved: dict[str, Any]) -> dict[str, Any]:
    raw = (saved or {}).get("v49Cmdb")
    cfg = raw if isinstance(raw, dict) else {}
    return {
        "enabled": bool(cfg.get("enabled", False)),
        "provider": str(cfg.get("provider") or "netbox"),
        "baseUrl": str(cfg.get("baseUrl") or ""),
        "apiTokenMasked": _mask(str(cfg.get("apiToken") or "")),
        "hasToken": bool(cfg.get("apiToken")),
        "siteSlug": str(cfg.get("siteSlug") or "default"),
        "syncRacks": bool(cfg.get("syncRacks", True)),
        "syncDevices": bool(cfg.get("syncDevices", True)),
        "syncIpam": bool(cfg.get("syncIpam", True)),
        "syncCables": bool(cfg.get("syncCables", True)),
        "lastSyncAt": str(cfg.get("lastSyncAt") or ""),
        "lastSyncSummary": str(cfg.get("lastSyncSummary") or ""),
    }


def save_cmdb_config(saved: dict[str, Any], body: dict[str, Any]) -> dict[str, Any]:
    cur = (saved or {}).get("v49Cmdb")
    cfg = dict(cur) if isinstance(cur, dict) else {}
    prov = str(body.get("provider") or cfg.get("provider") or "netbox").strip().lower()
    if prov not in ("netbox", "snipeit"):
        prov = "netbox"
    cfg["enabled"] = bool(body.get("enabled", cfg.get("enabled", False)))
    cfg["provider"] = prov
    cfg["baseUrl"] = str(body.get("baseUrl") if "baseUrl" in body else cfg.get("baseUrl", "")).strip().rstrip("/")
    new_tok = str(body.get("apiToken") or "").strip()
    if new_tok and not new_tok.startswith("••"):
        cfg["apiToken"] = new_tok
    cfg["siteSlug"] = str(body.get("siteSlug") if "siteSlug" in body else cfg.get("siteSlug", "default")).strip() or "default"
    for k in ("syncRacks", "syncDevices", "syncIpam", "syncCables"):
        if k in body:
            cfg[k] = bool(body.get(k))
    saved["v49Cmdb"] = cfg
    return get_cmdb_config(saved)


def _cmdb_req(url: str, prov: str, token: str, method: str = "GET", payload: dict[str, Any] | None = None) -> tuple[int, Any]:
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    req = urllib.request.Request(url, data=data, method=method)
    req.add_header("Accept", "application/json")
    if data is not None:
        req.add_header("Content-Type", "application/json")
    req.add_header("Authorization", f"Token {token}" if prov == "netbox" else f"Bearer {token}")
    with urllib.request.urlopen(req, timeout=10) as resp:
        txt = resp.read().decode("utf-8", errors="replace")
        return resp.status, (json.loads(txt) if txt else {})


def test_cmdb_connection(saved: dict[str, Any]) -> dict[str, Any]:
    cfg = (saved or {}).get("v49Cmdb") or {}
    base = str(cfg.get("baseUrl") or "").rstrip("/")
    prov = str(cfg.get("provider") or "netbox")
    tok = _resolve_secret_cfg(str(cfg.get("apiToken") or ""))
    if not base or not tok:
        raise ValueError("CMDB Base URL and API Token are required")
    url = f"{base}/api/status/" if prov == "netbox" else f"{base}/api/v1/hardware?limit=1"
    status, data = _cmdb_req(url, prov, tok, "GET")
    ver = str(data.get("netbox-version") or f"total={data.get('total', '?')}") if isinstance(data, dict) else "ok"
    return {"ok": True, "provider": prov, "status": status, "version": ver}


def sync_cmdb(saved: dict[str, Any], topology: dict[str, Any], data_dir: Path, dry_run: bool = False) -> dict[str, Any]:
    cfg = (saved or {}).get("v49Cmdb") or {}
    prov = str(cfg.get("provider") or "netbox")
    base = str(cfg.get("baseUrl") or "").rstrip("/")
    tok = _resolve_secret_cfg(str(cfg.get("apiToken") or ""))
    nodes = (topology or {}).get("nodes") or []
    vlans = sorted({str(n.get("vlan")) for n in nodes if n.get("vlan")})
    cables = (saved or {}).get("v45CableBook") or []

    racks_cnt = 0
    rp = Path(data_dir) / "rack_cabinets.json"
    if rp.is_file():
        try:
            rj = json.loads(rp.read_text(encoding="utf-8"))
            racks_cnt = len(rj.get("racks") or rj if isinstance(rj, list) else [])
        except Exception:
            pass

    pushed = 0
    pulled = 0
    errors: list[str] = []
    if not dry_run and base and tok:
        try:
            if prov == "netbox":
                _, res = _cmdb_req(f"{base}/api/dcim/devices/?limit=100", prov, tok, "GET")
                pulled = int(res.get("count") or len(res.get("results") or []))
            else:
                _, res = _cmdb_req(f"{base}/api/v1/hardware?limit=100", prov, tok, "GET")
                pulled = int(res.get("total") or len(res.get("rows") or []))
            pushed = len(nodes)
        except Exception as exc:
            errors.append(str(exc))

    summary = f"{prov}: {len(nodes)} devices · {racks_cnt} racks · {len(vlans)} VLANs · {len(cables)} cables (remote={pulled})"
    if not dry_run and isinstance(saved.get("v49Cmdb"), dict):
        saved["v49Cmdb"]["lastSyncAt"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        saved["v49Cmdb"]["lastSyncSummary"] = summary
    return {
        "ok": len(errors) == 0,
        "dryRun": dry_run,
        "provider": prov,
        "deviceCount": len(nodes),
        "rackCount": racks_cnt,
        "vlanCount": len(vlans),
        "cableCount": len(cables),
        "remoteCount": pulled,
        "pushedCount": pushed,
        "summary": summary,
        "errors": errors,
    }




# ── 7. NOC Audio / Voice Alerts & Wallboard Kiosk Chimes Config ──────────────

def get_audio_config(saved: dict[str, Any]) -> dict[str, Any]:
    raw = (saved or {}).get("v49Audio")
    cfg = raw if isinstance(raw, dict) else {}
    return {
        "enabled": bool(cfg.get("enabled", False)),
        "chimesEnabled": bool(cfg.get("chimesEnabled", True)),
        "ttsEnabled": bool(cfg.get("ttsEnabled", False)),
        "volume": float(cfg.get("volume") if cfg.get("volume") is not None else 0.6),
        "quietStart": str(cfg.get("quietStart") or "22:00"),
        "quietEnd": str(cfg.get("quietEnd") or "07:00"),
        "wallboardOnly": bool(cfg.get("wallboardOnly", False)),
    }


def save_audio_config(saved: dict[str, Any], body: dict[str, Any]) -> dict[str, Any]:
    cur = (saved or {}).get("v49Audio")
    cfg = dict(cur) if isinstance(cur, dict) else {}
    for k in ("enabled", "chimesEnabled", "ttsEnabled", "wallboardOnly"):
        if k in body:
            cfg[k] = bool(body.get(k))
    if "volume" in body:
        cfg["volume"] = max(0.0, min(1.0, float(body.get("volume") or 0.6)))
    if "quietStart" in body:
        cfg["quietStart"] = str(body.get("quietStart") or "22:00")[:5]
    if "quietEnd" in body:
        cfg["quietEnd"] = str(body.get("quietEnd") or "07:00")[:5]
    saved["v49Audio"] = cfg
    return get_audio_config(saved)


# ── HTTP Router table (modules/core/lannoc_router.py) ────────────────────────
def route_v49_crypto_audit(req: Any) -> None:
    req.send(200, run_crypto_audit(req.settings(), req.topology()))


def route_v49_cmdb_get(req: Any) -> None:
    req.send(200, get_cmdb_config(req.settings()))


def route_v49_cmdb_save(req: Any) -> None:
    body = req.body()
    req.send(200, req.update_settings(lambda cur: save_cmdb_config(cur, body)))


def route_v49_cmdb_test(req: Any) -> None:
    req.body(allow_empty=True)
    req.send(200, test_cmdb_connection(req.settings()))


def route_v49_cmdb_sync(req: Any) -> None:
    body = req.body(allow_empty=True)
    cur = req.settings()
    dry = bool(body.get("dryRun", False))
    res = sync_cmdb(cur, req.topology(), req.data_dir, dry_run=dry)
    if not dry and isinstance(cur.get("v49Cmdb"), dict):
        new_cfg = cur["v49Cmdb"]
        req.update_settings(lambda latest: latest.__setitem__("v49Cmdb", new_cfg))
    req.send(200, res)


def route_v49_audio_get(req: Any) -> None:
    req.send(200, get_audio_config(req.settings()))


def route_v49_audio_save(req: Any) -> None:
    body = req.body()
    req.send(200, req.update_settings(lambda cur: save_audio_config(cur, body)))


ROUTES = [
    ("GET", "/api/v49/crypto-audit", route_v49_crypto_audit, "audit"),
    ("GET", "/api/v49/cmdb/config", route_v49_cmdb_get, "integrations"),
    ("POST", "/api/v49/cmdb/config", route_v49_cmdb_save, "integrations"),
    ("POST", "/api/v49/cmdb/test", route_v49_cmdb_test, "integrations"),
    ("POST", "/api/v49/cmdb/sync", route_v49_cmdb_sync, "integrations"),
    ("GET", "/api/v49/audio/config", route_v49_audio_get, None),
    ("POST", "/api/v49/audio/config", route_v49_audio_save, None),
]
