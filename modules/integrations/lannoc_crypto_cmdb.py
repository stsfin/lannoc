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
import warnings
import zipfile
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any, Dict, List, Optional

from lannoc_common import first_node_ip, node_ips, number_between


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


def _tls_handshake(host: str, port: int, timeout: float, old_only: bool = False) -> tuple[str, str, int]:
    """Version, cipher and key bits that the server agrees to. Python refuses TLS 1.0 and 1.1 by itself, and then a server
    that speaks nothing newer looks as if it were not there: allow everything, because this only looks."""
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", DeprecationWarning)
        ctx.minimum_version = ssl.TLSVersion.TLSv1
        if old_only:
            ctx.maximum_version = ssl.TLSVersion.TLSv1_1
    ctx.set_ciphers("ALL:COMPLEMENTOFALL:@SECLEVEL=0" if old_only else "DEFAULT:ALL:@SECLEVEL=0")
    with socket.create_connection((host, port), timeout=timeout) as sock:
        with ctx.wrap_socket(sock, server_hostname=host) as ssock:
            cipher = ssock.cipher() or ("", "", 0)
            return str(ssock.version() or ""), str(cipher[0] or ""), int(cipher[2] or 0)


def _weak_cipher(name: str) -> bool:
    # OpenSSL names a CBC cipher without saying so (AES128-SHA): what is left after the authenticated ones is CBC
    return bool(name) and (bool(WEAK_CIPHER_RE.search(name)) or not re.search(r"GCM|CCM|CHACHA20", name, re.I))


def _probe_tls_host(host: str, port: int = 443, timeout: float = 3.0) -> dict[str, Any]:
    try:
        ver, cipher_name, bits = _tls_handshake(host, port, timeout)
    except Exception as exc:
        return {"host": f"{host}:{port}", "proto": "TLS", "version": "", "cipher": "", "issues": [str(exc)[:80]], "grade": "-", "ok": False, "unreachable": True}
    issues: list[str] = []
    old = ver if ver in ("SSLv3", "TLSv1", "TLSv1.1") else ""
    if not old:  # the best both sides know is fine; does the server still take the old ones too?
        try:
            old = _tls_handshake(host, port, timeout, old_only=True)[0]
        except Exception:
            pass
    if old:
        issues.append(f"Deprecated protocol {old}")
    if _weak_cipher(cipher_name):
        issues.append(f"Weak cipher {cipher_name}")
    return {
        "host": f"{host}:{port}",
        "proto": "TLS",
        "version": ver,
        "cipher": cipher_name,
        "bits": bits,
        "issues": issues,
        "grade": "A" if not issues else ("C" if len(issues) == 1 else "F"),
        "ok": not issues,
    }


def _read_ssh_kexinit(sock: socket.socket) -> tuple[str, bytes]:
    """The server's version line, and its first packet: the lists of methods it accepts."""
    buf = b""
    banner = ""
    while not banner:  # a server may send other lines before its version
        while b"\n" not in buf:
            chunk = sock.recv(4096)
            if not chunk or len(buf) > 65536:
                raise OSError("No SSH version line")
            buf += chunk
        line, buf = buf.split(b"\n", 1)
        if line.startswith(b"SSH-"):
            banner = line.decode("utf-8", errors="replace").strip()[:80]
    try:
        sock.sendall(b"SSH-2.0-Z9_Audit\r\n")
        while len(buf) < 4 or len(buf) < 4 + int.from_bytes(buf[:4], "big"):
            chunk = sock.recv(8192)
            if not chunk or int.from_bytes(buf[:4].ljust(4, b"\0"), "big") > 65536:
                break
            buf += chunk
    except OSError:
        pass
    return banner, buf


def _probe_ssh_host(host: str, port: int = 22, timeout: float = 2.5) -> dict[str, Any]:
    try:
        with socket.create_connection((host, port), timeout=timeout) as sock:
            sock.settimeout(timeout)
            banner, packet = _read_ssh_kexinit(sock)
    except Exception as exc:
        return {"host": f"{host}:{port}", "proto": "SSH", "version": "", "cipher": "", "issues": [str(exc)[:80]], "grade": "-", "ok": False, "unreachable": True}
    issues: list[str] = []
    if banner.startswith("SSH-1.") and not banner.startswith("SSH-1.99"):
        issues.append("Legacy SSH-1 protocol")
    m_ver = re.search(r"OpenSSH_(\d+)\.(\d+)", banner)
    if m_ver and int(m_ver.group(1)) < 8:
        issues.append(f"Outdated OpenSSH {m_ver.group(1)}.{m_ver.group(2)}")
    weak_algs: list[str] = []
    read = len(packet) > 26 and packet[5] == 20  # 20 = SSH_MSG_KEXINIT
    if read:
        weak_algs = sorted(set(WEAK_SSH_RE.findall(packet[22:].decode("ascii", errors="ignore"))))[:6]
        if weak_algs:
            issues.append("Weak SSH algos: " + ", ".join(weak_algs))
    return {
        "host": f"{host}:{port}",
        "proto": "SSH",
        "version": banner,
        "cipher": ", ".join(weak_algs) if weak_algs else "Modern KEX" if read else "",
        "issues": issues,
        "grade": "A" if not issues else ("B" if len(issues) == 1 else "D"),
        "ok": not issues,
    }


def run_crypto_audit(saved: dict[str, Any], topology: dict[str, Any], custom_targets: list[str] | None = None) -> dict[str, Any]:
    from lannoc_watchtower_arp import list_ssl_watch_targets
    tls_hosts: list[tuple[str, int]] = []
    ssh_hosts: list[tuple[str, int]] = []
    seen_tls: set[str] = set()
    seen_ssh: set[str] = set()

    for raw in list(custom_targets or []) + list_ssl_watch_targets(saved):
        s = str((raw.get("host") or raw.get("target")) if isinstance(raw, dict) else raw or "").strip()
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
    with ThreadPoolExecutor(max_workers=8) as pool:
        jobs = [pool.submit(_probe_tls_host, h, p) for h, p in tls_hosts[:12]] + [pool.submit(_probe_ssh_host, h, p) for h, p in ssh_hosts[:12]]
        for r in (j.result() for j in jobs):
            if not r.get("unreachable") or (custom_targets and r.get("proto") == "TLS"):
                findings.append(r)

    checked = sum(1 for f in findings if not f.get("unreachable"))
    weak_cnt = sum(1 for f in findings if f.get("issues") and not f.get("unreachable"))
    overall = "" if not checked else "A+" if weak_cnt == 0 else ("B" if weak_cnt <= 2 else ("C" if weak_cnt <= 5 else "D"))
    return {
        "ok": True,
        "grade": overall,
        "checkedCount": checked,
        "weakCount": weak_cnt,
        "findings": findings,
        "scannedAt": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
    }


# ── 5. NetBox / Snipe-IT comparison ───────────────────────────────────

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


def _cmdb_devices(prov: str, base: str, tok: str, site: str) -> list[dict[str, str]]:
    """Name, address and serial number of every device in NetBox or asset in Snipe-IT."""
    out: list[dict[str, str]] = []
    while len(out) < 10_000:
        if prov == "netbox":
            where = f"&site={urllib.parse.quote(site)}" if site and site != "default" else ""
            _, res = _cmdb_req(f"{base}/api/dcim/devices/?limit=250&offset={len(out)}{where}", prov, tok)
            rows = [{"name": str(r.get("name") or ""), "ip": str((r.get("primary_ip") or {}).get("address") or "").split("/")[0],
                     "serial": str(r.get("serial") or "")} for r in res.get("results") or []]
            total = int(res.get("count") or 0)
        else:
            _, res = _cmdb_req(f"{base}/api/v1/hardware?limit=250&offset={len(out)}", prov, tok)
            if str(res.get("status") or "") == "error":  # Snipe-IT reports a refusal with status 200
                raise ValueError(f"Snipe-IT: {res.get('messages') or 'error'}")
            rows = [{"name": str(r.get("name") or ""), "ip": "", "serial": str(r.get("serial") or "")} for r in res.get("rows") or []]
            total = int(res.get("total") or 0)
        out.extend(rows)
        if not rows or len(out) >= total:
            break
    return out


def compare_cmdb(saved: dict[str, Any], topology: dict[str, Any]) -> dict[str, Any]:
    """Which devices on the map NetBox or Snipe-IT knows, by name, address or serial number. Nothing is written there or here."""
    cfg = (saved or {}).get("v49Cmdb") or {}
    prov = str(cfg.get("provider") or "netbox")
    base = str(cfg.get("baseUrl") or "").rstrip("/")
    tok = _resolve_secret_cfg(str(cfg.get("apiToken") or ""))
    if not base or not tok:
        raise ValueError("CMDB Base URL and API Token are required")
    remote = _cmdb_devices(prov, base, tok, str(cfg.get("siteSlug") or ""))

    def marks(name: str, ips: list[str], serial: str) -> set[tuple[str, str]]:
        n = name.strip().lower()
        return {("name", x) for x in (n, n.split(".")[0]) if x} | {("ip", i) for i in ips if i} | ({("serial", serial.strip().lower())} if serial.strip() else set())

    there = [(r, marks(r["name"], [r["ip"]], r["serial"])) for r in remote]
    known = set().union(*(m for _, m in there)) if there else set()
    here_all: set[tuple[str, str]] = set()
    only_map: list[str] = []
    nodes = [n for n in ((topology or {}).get("nodes") or []) if isinstance(n, dict)]
    for n in nodes:
        asset = n.get("asset") if isinstance(n.get("asset"), dict) else {}
        label = str(n.get("label") or n.get("id") or "")
        m = marks(label, node_ips(n), str(asset.get("serial") or ""))
        here_all |= m
        if not m & known:
            only_map.append(label)
    only_there = [r["name"] or r["serial"] or r["ip"] for r, m in there if not m & here_all]
    both = len(nodes) - len(only_map)
    return {"ok": True, "provider": prov, "mapCount": len(nodes), "remoteCount": len(remote), "matchCount": both,
            "onlyOnMap": only_map[:200], "onlyOnMapCount": len(only_map), "onlyThere": only_there[:200], "onlyThereCount": len(only_there),
            "summary": f"{prov}: {both} in both · {len(only_map)} only on the map · {len(only_there)} only in {prov}"}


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


def audio_events(events: list[dict[str, Any]], topology: dict[str, Any]) -> list[dict[str, Any]]:
    """The newest outages and recoveries worth a sound: the internet connection, devices marked critical, and services."""
    loud = {str(n.get("id")) for n in ((topology or {}).get("nodes") or [])
            if isinstance(n, dict) and (n.get("critical") is True or str(n.get("category") or "").lower() == "wan")}
    out = []
    for e in events:  # newest first
        kind = str(e.get("kind") or "")
        if kind == "service_down" or (kind in ("offline", "online") and str(e.get("nodeId") or "") in loud):
            out.append({"ts": str(e.get("ts") or ""), "nodeId": str(e.get("nodeId") or ""), "label": str(e.get("label") or ""), "kind": kind,
                        "detail": str(e.get("detail") or "") if kind == "service_down" else ""})
            if len(out) >= 20:
                break
    return out


def save_audio_config(saved: dict[str, Any], body: dict[str, Any]) -> dict[str, Any]:
    cur = (saved or {}).get("v49Audio")
    cfg = dict(cur) if isinstance(cur, dict) else {}
    for k in ("enabled", "chimesEnabled", "ttsEnabled", "wallboardOnly"):
        if k in body:
            cfg[k] = bool(body.get(k))
    if "volume" in body:
        cfg["volume"] = number_between("volume", body.get("volume"), 0, 1)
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
    req.body(allow_empty=True)
    res = compare_cmdb(req.settings(), req.topology())

    def _note(latest: dict[str, Any]) -> None:
        if isinstance(latest.get("v49Cmdb"), dict):
            latest["v49Cmdb"].update({"lastSyncAt": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "lastSyncSummary": res["summary"]})
    req.update_settings(_note)
    req.send(200, res)


def route_v49_audio_get(req: Any) -> None:
    req.send(200, get_audio_config(req.settings()))


def route_v49_audio_events(req: Any) -> None:
    from lannoc_automation import recent_flow_sounds
    events = audio_events(req.service("history").get_payload().get("events") or [], req.topology())
    req.send(200, {"ok": True, "events": [*recent_flow_sounds(), *events]})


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
    ("GET", "/api/v49/audio/events", route_v49_audio_events, None),
    ("POST", "/api/v49/audio/config", route_v49_audio_save, None),
]
