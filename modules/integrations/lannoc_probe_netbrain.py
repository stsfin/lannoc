"""Zero-trust remote network probe hub and NetBrain edge fingerprinter / anomaly radar.
Extracted from modules/rmm/lannoc_msp.py.
"""
from __future__ import annotations

import base64
import csv
import datetime
import functools
import hashlib
import hmac
import html as _html
import importlib.util
import io
import json
import os
import re
import secrets
import sys
import threading
import time
import traceback
import urllib.error
import urllib.request
import uuid
from datetime import datetime as _dt, timedelta, timezone
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

def _resolve_secret(val: str) -> str:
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



# ============================================================================
# LAN NOC Phase 13 — Zero-Trust Outbound Remote Network Probe Hub (Probe-Only, No RMM).
#   Supports:
#     - Short-lived enrollment tokens (`lnen_*`, 15 min TTL, single-use)
#     - Per-probe bearer tokens (`lncp_*`, stored SHA-256 hashed on disk) with instant revocation
#     - Outbound-only HTTPS/HTTP host discovery reports from CGNAT / branch sites
#     - Matching remote hosts against topology + 1-click Import Unmatched Devices onto the map
# ============================================================================

PROBE_STORE_FILE = "v52_remote_probes.json"


def _norm_mac(val: Any) -> str:
    s = re.sub(r"[^0-9A-Fa-f]", "", str(val or ""))
    if len(s) != 12:
        return ""
    return ":".join(s.upper()[i:i + 2] for i in range(0, 12, 2))


def _hash_token(raw: str) -> str:
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


# Around every read-change-save of the probe store: two at once would undo each other, or both use a one-time token.
_STORE_LOCK = threading.RLock()


def _alone(fn: Callable[..., Any]) -> Callable[..., Any]:
    @functools.wraps(fn)
    def run(*args: Any, **kwargs: Any) -> Any:
        with _STORE_LOCK:
            return fn(*args, **kwargs)
    return run


def _load_store(data_dir: Path) -> dict[str, Any]:
    p = data_dir / PROBE_STORE_FILE
    if p.exists():
        try:
            d = json.loads(p.read_text(encoding="utf-8"))
            if isinstance(d, dict):
                d.setdefault("probes", [])
                d.setdefault("enrollTokens", [])
                return d
        except Exception:
            pass
    return {"probes": [], "enrollTokens": []}


def _save_store(data_dir: Path, store: dict[str, Any]) -> None:
    p = data_dir / PROBE_STORE_FILE
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(store, indent=2), encoding="utf-8")


def _prune_enroll_tokens(store: dict[str, Any], now_ts: float) -> None:
    store["enrollTokens"] = [
        t for t in (store.get("enrollTokens") or [])
        if isinstance(t, dict) and not t.get("used") and float(t.get("expiresAt") or 0) > now_ts
    ][-20:]


@_alone
def create_enrollment_token(
    data_dir: Path,
    *,
    site_name: str = "",
    subnet: str = "",
    ttl_sec: int = 900,
) -> dict[str, Any]:
    store = _load_store(data_dir)
    now_ts = time.time()
    _prune_enroll_tokens(store, now_ts)
    ttl = max(60, min(86400, int(ttl_sec or 900)))
    raw = "lnen_" + secrets.token_hex(16)
    rec = {
        "id": "etok_" + secrets.token_hex(4),
        "tokenHash": _hash_token(raw),
        "tokenPrefix": raw[:12],
        "siteName": str(site_name or "").strip()[:64],
        "subnet": str(subnet or "").strip()[:32],
        "createdAt": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(now_ts)),
        "expiresAt": now_ts + ttl,
        "ttlSec": ttl,
        "used": False,
    }
    store["enrollTokens"].append(rec)
    _save_store(data_dir, store)
    return {
        "ok": True,
        "enrollToken": raw,
        "siteName": rec["siteName"],
        "subnet": rec["subnet"],
        "expiresInSec": ttl,
    }


@_alone
def register_probe(data_dir: Path, body: dict[str, Any], source_ip: str = "") -> dict[str, Any]:
    raw_enroll = str(body.get("enrollToken") or "").strip()
    if not raw_enroll:
        raise ValueError("enrollToken is required")
    store = _load_store(data_dir)
    now_ts = time.time()
    ehash = _hash_token(raw_enroll)
    matched_tok = None
    for t in (store.get("enrollTokens") or []):
        if isinstance(t, dict) and not t.get("used") and float(t.get("expiresAt") or 0) > now_ts:
            if hmac.compare_digest(str(t.get("tokenHash") or ""), ehash):
                matched_tok = t
                break
    if not matched_tok:
        raise PermissionError("Invalid or expired enrollment token")

    matched_tok["used"] = True
    _prune_enroll_tokens(store, now_ts)

    probe_id = "probe_" + secrets.token_hex(4)
    raw_probe_tok = "lncp_" + secrets.token_hex(24)
    site_name = str(body.get("siteName") or matched_tok.get("siteName") or "").strip()[:64]
    subnet = str(body.get("subnet") or matched_tok.get("subnet") or "").strip()[:32]
    name = str(body.get("name") or body.get("hostname") or probe_id).strip()[:64]
    now_iso = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(now_ts))

    probe_rec = {
        "id": probe_id,
        "name": name,
        "hostname": str(body.get("hostname") or name).strip()[:64],
        "siteName": site_name,
        "subnet": subnet,
        "os": str(body.get("os") or "").strip()[:64],
        "agentVersion": str(body.get("agentVersion") or "1.0.0-probe").strip()[:32],
        "tokenHash": _hash_token(raw_probe_tok),
        "tokenPrefix": raw_probe_tok[:12],
        "enrolledAt": now_iso,
        "lastSeen": now_iso,
        "lastSeenTs": now_ts,
        "sourceIp": source_ip,
        "revoked": False,
        "hostCount": 0,
        "onlineCount": 0,
        "matchedCount": 0,
        "unmatchedHosts": [],
        "scanDurationMs": 0,
    }
    store["probes"].append(probe_rec)
    _save_store(data_dir, store)
    return {
        "ok": True,
        "probeId": probe_id,
        "token": raw_probe_tok,
        "siteName": site_name,
        "subnet": subnet,
    }


def authenticate_probe(data_dir: Path, bearer_token: str) -> dict[str, Any] | None:
    tok = str(bearer_token or "").strip()
    if not tok:
        return None
    thash = _hash_token(tok)
    store = _load_store(data_dir)
    for p in (store.get("probes") or []):
        if isinstance(p, dict) and not p.get("revoked"):
            if hmac.compare_digest(str(p.get("tokenHash") or ""), thash):
                return p
    return None


def _infer_host_category(hostname: str, open_ports: list[int]) -> str:
    h = str(hostname or "").lower()
    ps = set(int(x) for x in (open_ports or []) if str(x).isdigit())
    if any(k in h for k in ("router", "gw", "gateway", "fw", "opnsense", "pfsense", "usg", "mikrotik")):
        return "router"
    if any(k in h for k in ("switch", "sw-", "sw0", "gs19", "crs")):
        return "switch"
    if any(k in h for k in ("ap-", "wap", "unifi", "wax", "nwa", "mesh")):
        return "ap"
    if 9100 in ps or any(k in h for k in ("printer", "prusa", "epson", "hp-")):
        return "iot"
    if 3389 in ps or any(k in h for k in ("desktop", "laptop", "pc-", "win-")):
        return "pc"
    if any(p in ps for p in (22, 445, 8006, 8080, 8443)) or any(k in h for k in ("nas", "srv", "server", "proxmox", "truenas", "pi")):
        return "server"
    return "unknown"


@_alone
def ingest_probe_report(
    data_dir: Path,
    topo: dict[str, Any],
    probe_id: str,
    body: dict[str, Any],
    now_iso: str,
    source_ip: str = "",
) -> dict[str, Any]:
    store = _load_store(data_dir)
    probe = next((p for p in (store.get("probes") or []) if isinstance(p, dict) and p.get("id") == probe_id), None)
    if not probe or probe.get("revoked"):
        raise PermissionError("Probe not found or revoked")

    hosts = [h for h in (body.get("hosts") or []) if isinstance(h, dict)][:512]
    nodes = topo.setdefault("nodes", [])
    by_mac: dict[str, dict[str, Any]] = {}
    by_ip: dict[str, dict[str, Any]] = {}
    for n in nodes:
        if not isinstance(n, dict):
            continue
        for m in [n.get("mac"), *(n.get("macs") or [])]:
            nm = _norm_mac(m)
            if nm:
                by_mac[nm] = n
        for ip in (n.get("ips") or []):
            by_ip[str(ip).strip()] = n

    matched = 0
    unmatched_hosts: list[dict[str, Any]] = []
    online_count = 0
    # A site set in LAN NOC (probe page) wins over the one the probe was installed with.
    if probe.get("siteSet"):
        site_name = str(probe.get("siteName") or "").strip()[:64]
    else:
        site_name = str(body.get("siteName") or probe.get("siteName") or "").strip()[:64]
    subnet = str(body.get("subnet") or probe.get("subnet") or "").strip()[:32]

    for h in hosts:
        ip = str(h.get("ip") or "").strip()
        mac = _norm_mac(h.get("mac"))
        if not ip and not mac:
            continue
        is_up = bool(h.get("online", True))
        if is_up:
            online_count += 1
        target = (by_mac.get(mac) if mac else None) or (by_ip.get(ip) if ip else None)
        if target is not None:
            matched += 1
            target["online"] = is_up
            if is_up:
                target["lastSeen"] = now_iso
            if h.get("pingMs") is not None:
                target["pingMs"] = h["pingMs"]
            if mac and not target.get("mac"):
                target["mac"] = mac
            target["remoteProbe"] = {
                "probeId": probe_id,
                "probeName": probe.get("name") or probe_id,
                "siteName": site_name,
                "subnet": subnet,
                "syncedAt": now_iso,
            }
        else:
            unmatched_hosts.append({
                "ip": ip,
                "mac": mac,
                "hostname": str(h.get("hostname") or "").strip()[:64],
                "online": is_up,
                "pingMs": h.get("pingMs"),
                "openPorts": [int(x) for x in (h.get("openPorts") or []) if str(x).isdigit()][:16],
            })

    now_ts = time.time()
    probe["lastSeen"] = now_iso
    probe["lastSeenTs"] = now_ts
    probe["sourceIp"] = source_ip or probe.get("sourceIp") or ""
    if subnet:
        probe["subnet"] = subnet
    if site_name:
        probe["siteName"] = site_name
    if body.get("agentVersion"):
        probe["agentVersion"] = str(body["agentVersion"])[:32]
    probe["scanDurationMs"] = int(body.get("scanDurationMs") or 0)
    probe["hostCount"] = len(hosts)
    probe["onlineCount"] = online_count
    probe["matchedCount"] = matched
    probe["unmatchedHosts"] = unmatched_hosts[:256]
    _save_store(data_dir, store)

    return {
        "ok": True,
        "probeId": probe_id,
        "hostCount": len(hosts),
        "onlineCount": online_count,
        "matched": matched,
        "unmatched": len(unmatched_hosts),
    }


@_alone
def import_probe_hosts(data_dir: Path, topo: dict[str, Any], probe_id: str, now_iso: str) -> dict[str, Any]:
    store = _load_store(data_dir)
    probe = next((p for p in (store.get("probes") or []) if isinstance(p, dict) and p.get("id") == probe_id), None)
    if not probe:
        raise ValueError("Probe not found")

    nodes = topo.setdefault("nodes", [])
    links = topo.setdefault("links", [])
    existing_ids = {str(n.get("id") or "") for n in nodes if isinstance(n, dict)}
    by_mac: dict[str, dict[str, Any]] = {}
    by_ip: dict[str, dict[str, Any]] = {}
    primary_gw: str | None = None
    for n in nodes:
        if not isinstance(n, dict):
            continue
        nid = str(n.get("id") or "")
        if primary_gw is None and str(n.get("category") or "").lower() == "router":
            primary_gw = nid
        for m in [n.get("mac"), *(n.get("macs") or [])]:
            nm = _norm_mac(m)
            if nm:
                by_mac[nm] = n
        for ip in (n.get("ips") or []):
            by_ip[str(ip).strip()] = n

    site_name = str(probe.get("siteName") or "")
    site_sfx = f" ({site_name})" if site_name else ""
    subnet = str(probe.get("subnet") or "")
    # Ensure a site hub node for this remote probe so imported hosts group cleanly instead of cluttering main router
    hub_id = f"rprobe-{probe_id}"
    if hub_id not in existing_ids and (probe.get("unmatchedHosts") or []):
        existing_ids.add(hub_id)
        nodes.append({
            "id": hub_id,
            "label": f"{probe.get('name') or 'Remote Probe'}{site_sfx}",
            "category": "router",
            "site": site_name,
            "ips": [],
            "vendor": "LAN NOC Remote Probe",
            "online": True,
            "lastSeen": now_iso,
            "discoveredAt": now_iso,
            "source": "remote-probe",
            "notes": f"Remote Network Probe · {subnet}" if subnet else "Remote Network Probe",
            "x": 220,
            "y": 980,
            "remoteProbe": {"probeId": probe_id, "probeName": probe.get("name"), "siteName": site_name, "subnet": subnet, "isHub": True},
        })
        if primary_gw and primary_gw != hub_id:
            links.append({
                "id": f"rprobe-link-{primary_gw}-{hub_id}",
                "from": primary_gw,
                "to": hub_id,
                "type": "s2s-vpn",
                "label": f"Remote Probe{site_sfx}",
                "confirmed": False,
                "source": "remote-probe",
            })

    imported = 0
    matched = 0
    for h in list(probe.get("unmatchedHosts") or []):
        ip = str(h.get("ip") or "").strip()
        mac = _norm_mac(h.get("mac"))
        if (mac and mac in by_mac) or (ip and ip in by_ip):
            matched += 1
            continue
        hname = str(h.get("hostname") or "").strip()
        slug = re.sub(r"[^a-z0-9]+", "-", (hname or ip or mac or "host").lower()).strip("-")[:24] or "host"
        new_id = f"rp-{probe_id[-4:]}-{slug}"
        c = 1
        while new_id in existing_ids:
            c += 1
            new_id = f"rp-{probe_id[-4:]}-{slug}-{c}"
        existing_ids.add(new_id)
        cat = _infer_host_category(hname, h.get("openPorts") or [])
        new_node: dict[str, Any] = {
            "id": new_id,
            "label": hname or ip or mac or "Remote Device",
            "category": cat,
            "site": site_name,
            "ips": [ip] if ip else [],
            "mac": mac,
            "macs": [mac] if mac else [],
            "ports": h.get("openPorts") or [],
            "online": bool(h.get("online", True)),
            "pingMs": h.get("pingMs"),
            "lastSeen": now_iso if h.get("online", True) else None,
            "discoveredAt": now_iso,
            "source": "remote-probe",
            "notes": f"Discovered by Remote Probe '{probe.get('name')}'{site_sfx}",
            "x": 240 + (imported % 6) * 190,
            "y": 1120 + (imported // 6) * 115,
            "remoteProbe": {"probeId": probe_id, "probeName": probe.get("name"), "siteName": site_name, "subnet": subnet, "syncedAt": now_iso},
        }
        nodes.append(new_node)
        if mac:
            by_mac[mac] = new_node
        if ip:
            by_ip[ip] = new_node
        links.append({
            "id": f"rprobe-{hub_id}-{new_id}",
            "from": hub_id,
            "to": new_id,
            "type": "lan",
            "label": site_name,
            "confirmed": False,
            "source": "remote-probe",
        })
        imported += 1

    probe["unmatchedHosts"] = []
    probe["matchedCount"] = int(probe.get("matchedCount") or 0) + imported + matched
    _save_store(data_dir, store)
    return {"ok": True, "probeId": probe_id, "imported": imported, "matched": matched}


def list_probes(data_dir: Path) -> dict[str, Any]:
    store = _load_store(data_dir)
    now_ts = time.time()
    _prune_enroll_tokens(store, now_ts)
    probes_out = []
    for p in (store.get("probes") or []):
        if not isinstance(p, dict):
            continue
        last_ts = float(p.get("lastSeenTs") or 0)
        unmatched = p.get("unmatchedHosts") or []
        probes_out.append({
            "id": p.get("id"),
            "name": p.get("name"),
            "hostname": p.get("hostname"),
            "siteName": p.get("siteName"),
            "subnet": p.get("subnet"),
            "os": p.get("os"),
            "agentVersion": p.get("agentVersion"),
            "tokenPrefix": p.get("tokenPrefix"),
            "enrolledAt": p.get("enrolledAt"),
            "lastSeen": p.get("lastSeen"),
            "sourceIp": p.get("sourceIp"),
            "revoked": bool(p.get("revoked")),
            "online": (not p.get("revoked")) and (now_ts - last_ts) < 300,
            "hostCount": int(p.get("hostCount") or 0),
            "onlineCount": int(p.get("onlineCount") or 0),
            "matchedCount": int(p.get("matchedCount") or 0),
            "unmatchedCount": len(unmatched),
            "unmatchedSample": unmatched[:5],
            "scanDurationMs": int(p.get("scanDurationMs") or 0),
            "notes": str(p.get("notes") or ""),
            "customerId": str(p.get("customerId") or ""),
        })
    active_tokens = [
        {
            "id": t.get("id"),
            "tokenPrefix": t.get("tokenPrefix"),
            "siteName": t.get("siteName"),
            "subnet": t.get("subnet"),
            "expiresInSec": max(0, int(float(t.get("expiresAt") or 0) - now_ts)),
        }
        for t in (store.get("enrollTokens") or [])
    ]
    return {"ok": True, "probes": probes_out, "activeEnrollTokens": active_tokens}


@_alone
def update_probe(data_dir: Path, probe_id: str, body: dict[str, Any]) -> dict[str, Any]:
    """Set a probe's site and notes from the probe page. The site then stays, whatever the probe reports."""
    pid = str(probe_id or "").strip()
    if not pid:
        raise ValueError("probeId is required")
    store = _load_store(data_dir)
    for p in (store.get("probes") or []):
        if isinstance(p, dict) and p.get("id") == pid:
            if "siteName" in body:
                p["siteName"] = str(body.get("siteName") or "").strip()[:64]
                p["siteSet"] = True
            if "notes" in body:
                p["notes"] = str(body.get("notes") or "")[:4000]
            if "customerId" in body:
                p["customerId"] = str(body.get("customerId") or "").strip()[:64]
            _save_store(data_dir, store)
            return {"ok": True, "probeId": pid, "siteName": p.get("siteName") or "", "notes": p.get("notes") or "",
                    "customerId": p.get("customerId") or ""}
    raise ValueError("Probe not found")


@_alone
def revoke_probe(data_dir: Path, probe_id: str, delete: bool = False) -> dict[str, Any]:
    pid = str(probe_id or "").strip()
    if not pid:
        raise ValueError("probeId is required")
    store = _load_store(data_dir)
    if delete:
        before = len(store.get("probes") or [])
        store["probes"] = [p for p in (store.get("probes") or []) if not (isinstance(p, dict) and p.get("id") == pid)]
        _save_store(data_dir, store)
        return {"ok": True, "deleted": before - len(store["probes"])}
    found = False
    for p in (store.get("probes") or []):
        if isinstance(p, dict) and p.get("id") == pid:
            p["revoked"] = True
            found = True
            break
    if not found:
        raise ValueError("Probe not found")
    _save_store(data_dir, store)
    return {"ok": True, "probeId": pid, "revoked": True}


# ── LAN NOC "NetBrain" — Edge NPU Device Fingerprinter & Cluster Anomaly Radar ─

def get_netbrain_config(saved: dict[str, Any]) -> dict[str, Any]:
    nb = saved.get("v52NetBrain") if isinstance(saved.get("v52NetBrain"), dict) else {}
    return {
        # On unless switched off in Settings > Local AI & Copilot (the Audit card was always shown before).
        "enabled": bool(nb.get("enabled", True)),
        "sidecarUrl": str(nb.get("sidecarUrl") or "").strip(),
        "minConfidence": max(30, min(99, int(nb.get("minConfidence") or 60))),
    }


def save_netbrain_config(saved: dict[str, Any], body: dict[str, Any]) -> dict[str, Any]:
    cur = get_netbrain_config(saved)
    if "enabled" in body:
        cur["enabled"] = bool(body.get("enabled"))
    if "sidecarUrl" in body:
        cur["sidecarUrl"] = str(body.get("sidecarUrl") or "").strip().rstrip("/")
    if "minConfidence" in body:
        cur["minConfidence"] = max(30, min(99, int(body.get("minConfidence") or 60)))
    saved["v52NetBrain"] = cur
    return {"ok": True, "config": cur}


def _classify_device_local(node: dict[str, Any]) -> dict[str, Any] | None:
    """Lightweight INT8-compatible feature classifier for unknown / randomized-MAC devices."""
    cat = str(node.get("category") or "unknown").lower()
    mac_info = node.get("macInfo") if isinstance(node.get("macInfo"), dict) else {}
    is_rand = bool(mac_info.get("isRand"))
    if cat not in ("unknown", "") and not is_rand:
        return None

    ports: set[int] = set()
    for p in (node.get("ports") or []):
        if isinstance(p, int):
            ports.add(p)
        elif isinstance(p, dict) and str(p.get("port") or "").isdigit():
            ports.add(int(p["port"]))
        elif str(p).isdigit():
            ports.add(int(p))

    blob = f"{node.get('label') or ''} {node.get('vendor') or ''} {mac_info.get('company') or ''}".lower()
    scores: dict[str, tuple[int, list[str]]] = {}

    def _vote(c: str, pts: int, reason: str) -> None:
        cur_p, cur_r = scores.get(c, (0, []))
        scores[c] = (cur_p + pts, cur_r + [reason])

    if ports & {8006, 9090, 32400, 8096, 8123, 5432, 3306, 2049}:
        _vote("server", 72, f"Server ports {sorted(ports & {8006, 9090, 32400, 8096, 8123, 5432, 3306, 2049})}")
    if 22 in ports and (80 in ports or 443 in ports or 445 in ports):
        _vote("server", 45, "SSH + Web/SMB")
    if 3389 in ports or 5900 in ports:
        _vote("pc", 70, "RDP/VNC remote desktop port")
    if 9100 in ports or 631 in ports:
        _vote("iot", 82, "Printer IPP/RAW port (631/9100)")
    if 554 in ports or 8554 in ports:
        _vote("iot", 78, "RTSP camera stream port")
    if 8008 in ports or 8009 in ports or 8443 in ports and "google" in blob:
        _vote("media", 75, "Chromecast / media port")
    if any(k in blob for k in ("apple", "iphone", "ipad", "pixel", "samsung", "oneplus", "xiaomi")) or (is_rand and not ports):
        _vote("pc", 68 if is_rand else 74, "Randomized MAC / mobile client signature" if is_rand else "Mobile/workstation OUI")
    if any(k in blob for k in ("espressif", "tuya", "shelly", "tasmota", "sonoff", "philips", "hue", "ikea", "prusa")):
        _vote("iot", 85, "IoT / smart-device OUI/hostname")
    if any(k in blob for k in ("raspberry", "orange pi", "rockchip", "armbian", "proxmox", "truenas", "synology", "qnap")):
        _vote("server", 84, "Server / SBC / NAS signature")
    if any(k in blob for k in ("roku", "lg ", "sony", "sonos", "shield", "appletv", "playstation", "xbox", "nintendo")):
        _vote("media", 82, "Media / gaming device signature")
    if any(k in blob for k in ("ubiquiti", "unifi", "zyxel", "mikrotik", "aruba", "cisco", "tp-link", "netgear")):
        _vote("switch" if "switch" in blob or "gs" in blob else "ap", 76, "Network gear OUI")

    if not scores:
        return None
    best_cat, (best_pts, reasons) = max(scores.items(), key=lambda kv: kv[1][0])
    if best_cat == cat:
        return None
    conf = min(97, max(45, best_pts))
    return {
        "nodeId": str(node.get("id") or ""),
        "label": str(node.get("label") or node.get("id") or ""),
        "ip": (node.get("ips") or [""])[0],
        "currentCategory": cat,
        "suggestedCategory": best_cat,
        "confidence": conf,
        "reasons": reasons[:3],
        "randomizedMac": is_rand,
    }


def run_netbrain_analysis(saved: dict[str, Any], topology: dict[str, Any]) -> dict[str, Any]:
    cfg = get_netbrain_config(saved)
    if not cfg["enabled"]:
        return {"ok": True, "disabled": True, "engine": "off", "analyzedNodes": 0, "suggestions": [], "anomalies": []}
    nodes = [n for n in ((topology or {}).get("nodes") or []) if isinstance(n, dict)]
    engine = "local-heuristic"
    suggestions: list[dict[str, Any]] = []
    anomalies: list[dict[str, Any]] = []

    # 1. Try external Edge NPU sidecar (3 TOPS RKNN/ONNX INT8) if configured
    if cfg.get("sidecarUrl"):
        try:
            import urllib.request
            payload = json.dumps({
                "nodes": [
                    {
                        "id": n.get("id"),
                        "label": n.get("label"),
                        "category": n.get("category"),
                        "ips": n.get("ips") or [],
                        "vendor": n.get("vendor") or "",
                        "ports": n.get("ports") or [],
                        "pingMs": n.get("pingMs"),
                        "online": n.get("online"),
                        "critical": bool(n.get("critical")),
                        "isRand": bool((n.get("macInfo") or {}).get("isRand")),
                    }
                    for n in nodes[:256]
                ]
            }).encode("utf-8")
            req = urllib.request.Request(
                f"{cfg['sidecarUrl']}/analyze",
                data=payload,
                headers={"Content-Type": "application/json", "Accept": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=8) as resp:
                ext = json.loads(resp.read().decode("utf-8", errors="replace"))
            if isinstance(ext, dict) and ext.get("ok"):
                suggestions = list(ext.get("suggestions") or [])
                anomalies = list(ext.get("anomalies") or [])
                engine = str(ext.get("engine") or "edge-npu-sidecar")
                return {
                    "ok": True,
                    "engine": engine,
                    "analyzedNodes": len(nodes),
                    "suggestions": [s for s in suggestions if int(s.get("confidence") or 0) >= cfg["minConfidence"]][:30],
                    "anomalies": anomalies[:30],
                    "generatedAt": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                }
        except Exception:
            engine = "local-fallback (sidecar unreachable)"

    # 2. Tier-2 Fallback: Ollama / Local AI when no Edge NPU sidecar responded
    ai_cfg = saved.get("ai") if isinstance(saved.get("ai"), dict) else {}
    if ai_cfg.get("enabled") and str(ai_cfg.get("baseUrl") or "").strip():
        candidates = [
            n for n in nodes
            if (str(n.get("category") or "unknown").lower() in ("unknown", "") or bool((n.get("macInfo") or {}).get("isRand")))
        ][:12]
        if candidates:
            try:
                import urllib.request
                base = str(ai_cfg.get("baseUrl")).rstrip("/")
                model = str(ai_cfg.get("model") or "llama3.2").strip()
                prompt_items = [
                    {
                        "nodeId": n.get("id"),
                        "label": n.get("label"),
                        "ip": (n.get("ips") or [""])[0],
                        "vendor": n.get("vendor") or "",
                        "ports": n.get("ports") or [],
                        "isRand": bool((n.get("macInfo") or {}).get("isRand")),
                    }
                    for n in candidates
                ]
                sys_p = (
                    "You are LAN NOC NetBrain. Classify unknown/randomized-MAC devices into one of: "
                    "router, switch, ap, server, pc, iot, media. Return strict JSON: "
                    '{"suggestions":[{"nodeId":"...","suggestedCategory":"...","confidence":80,"reasons":["..."]}]}'
                )
                body = json.dumps({
                    "model": model,
                    "stream": False,
                    "format": "json",
                    "messages": [
                        {"role": "system", "content": sys_p},
                        {"role": "user", "content": json.dumps(prompt_items)},
                    ],
                }).encode("utf-8")
                hdrs = {"Content-Type": "application/json"}
                if ai_cfg.get("apiKey"):
                    hdrs["Authorization"] = f"Bearer {ai_cfg['apiKey']}"
                ep = f"{base}/api/chat" if not base.endswith("/v1") else f"{base}/chat/completions"
                req = urllib.request.Request(ep, data=body, headers=hdrs, method="POST")
                with urllib.request.urlopen(req, timeout=12) as resp:
                    ai_raw = json.loads(resp.read().decode("utf-8", errors="replace"))
                content = (
                    ((ai_raw.get("message") or {}).get("content"))
                    or (((ai_raw.get("choices") or [{}])[0].get("message") or {}).get("content"))
                    or ""
                )
                parsed_ai = json.loads(content) if content.strip().startswith("{") else {}
                ai_sugs = parsed_ai.get("suggestions") if isinstance(parsed_ai, dict) else []
                valid_cats = {"router", "switch", "ap", "server", "pc", "iot", "media"}
                if isinstance(ai_sugs, list) and ai_sugs:
                    by_id = {str(n.get("id")): n for n in candidates}
                    for s in ai_sugs:
                        if not isinstance(s, dict):
                            continue
                        nid = str(s.get("nodeId") or "")
                        sc = str(s.get("suggestedCategory") or "").lower()
                        if nid in by_id and sc in valid_cats:
                            n = by_id[nid]
                            suggestions.append({
                                "nodeId": nid,
                                "label": str(n.get("label") or nid),
                                "ip": (n.get("ips") or [""])[0],
                                "currentCategory": str(n.get("category") or "unknown"),
                                "suggestedCategory": sc,
                                "confidence": max(50, min(98, int(s.get("confidence") or 78))),
                                "reasons": [str(r) for r in (s.get("reasons") or ["Ollama AI inference"])[:3]],
                                "randomizedMac": bool((n.get("macInfo") or {}).get("isRand")),
                            })
                    if suggestions:
                        engine = f"ollama-ai ({model})"
            except Exception:
                pass

    # 3. Tier-3 Fallback: Local CPU Fingerprinter (fills any remaining nodes)
    seen_ids = {s.get("nodeId") for s in suggestions}
    for n in nodes:
        if str(n.get("id") or "") in seen_ids:
            continue
        sug = _classify_device_local(n)
        if sug and sug["confidence"] >= cfg["minConfidence"]:
            suggestions.append(sug)
    suggestions.sort(key=lambda x: -int(x.get("confidence") or 0))

    # 3. Cluster & Thermal/Latency Anomaly Radar (statistical Z-score + hard thresholds)
    latencies = [float(n["pingMs"]) for n in nodes if isinstance(n.get("pingMs"), (int, float)) and float(n["pingMs"]) > 0]
    mean_lat = (sum(latencies) / len(latencies)) if latencies else 0.0
    std_lat = (sum((x - mean_lat) ** 2 for x in latencies) / len(latencies)) ** 0.5 if len(latencies) > 2 else 0.0

    for n in nodes:
        nid = str(n.get("id") or "")
        lbl = str(n.get("label") or nid)
        # Critical node offline
        if n.get("critical") and n.get("online") is False:
            anomalies.append({"nodeId": nid, "label": lbl, "kind": "availability", "severity": "crit", "metric": "offline", "detail": "Critical device is offline"})
        # Latency spike (Z-score > 2.5 and > 40ms, or > 150ms absolute)
        pm = n.get("pingMs")
        if isinstance(pm, (int, float)) and ((std_lat > 1.0 and pm > mean_lat + 2.5 * std_lat and pm > 40) or pm > 150):
            anomalies.append({"nodeId": nid, "label": lbl, "kind": "latency", "severity": "crit" if pm > 150 else "warn", "metric": f"{round(float(pm), 1)} ms", "detail": f"Abnormal RTT spike (LAN avg {round(mean_lat, 1)} ms)"})
        # Thermal / CPU telemetry from RouterOS, SwOS, iLO, Aruba Central
        ros = n.get("routeros") if isinstance(n.get("routeros"), dict) else {}
        if isinstance(ros.get("cpuLoad"), (int, float)) and ros["cpuLoad"] >= 85:
            anomalies.append({"nodeId": nid, "label": lbl, "kind": "cpu", "severity": "crit" if ros["cpuLoad"] >= 95 else "warn", "metric": f"{ros['cpuLoad']}% CPU", "detail": "High RouterOS CPU utilization"})
        swos = n.get("swos") if isinstance(n.get("swos"), dict) else {}
        if isinstance(swos.get("tempC"), (int, float)) and swos["tempC"] >= 65:
            anomalies.append({"nodeId": nid, "label": lbl, "kind": "thermal", "severity": "crit" if swos["tempC"] >= 75 else "warn", "metric": f"{swos['tempC']}°C", "detail": "Elevated switch temperature"})
        ilo = n.get("ilo") if isinstance(n.get("ilo"), dict) else {}
        if isinstance(ilo.get("maxTempC"), (int, float)) and ilo["maxTempC"] >= 75:
            anomalies.append({"nodeId": nid, "label": lbl, "kind": "thermal", "severity": "crit" if ilo["maxTempC"] >= 85 else "warn", "metric": f"{ilo['maxTempC']}°C", "detail": "High server thermal reading (iLO)"})

    return {
        "ok": True,
        "engine": engine,
        "analyzedNodes": len(nodes),
        "suggestions": suggestions[:30],
        "anomalies": anomalies[:30],
        "generatedAt": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
    }


def apply_netbrain_suggestion(topology: dict[str, Any], node_id: str, category: str) -> dict[str, Any]:
    nid = str(node_id or "").strip()
    cat = str(category or "").strip().lower()
    valid_cats = {"wan", "modem", "router", "ap", "switch", "unmanaged_switch", "poe_injector", "patch_panel", "server", "cluster", "pc", "smarthome", "google", "iot", "media", "unknown"}
    if not nid or cat not in valid_cats:
        raise ValueError("Valid nodeId and category are required")
    for n in (topology.get("nodes") or []):
        if isinstance(n, dict) and str(n.get("id") or "") == nid:
            n["category"] = cat
            return {"ok": True, "nodeId": nid, "category": cat}
    raise ValueError("Node not found")


# ── Routes (/api/v52: remote probes and NetBrain) ──
# Probe register and report stay in serve_map.py: they sign in with the probe's own token and need the client address.

def _bump_and_save(req: Any, topo: dict[str, Any]) -> int:
    meta = topo.setdefault("meta", {})
    meta["version"] = int(meta.get("version") or 1) + 1
    req.service("save_topology")(topo)
    return meta["version"]


def _route_probe_list(req: Any) -> None:
    req.send(200, list_probes(req.data_dir))


def _route_probe_script(req: Any) -> None:
    sp = Path(req.service("app_dir")) / "modules" / "rmm" / "lannoc-agent.py"
    if not sp.exists():
        req.send(404, {"ok": False, "error": "lannoc-agent.py not found"})
        return
    req.send_bytes(200, "text/x-python; charset=utf-8", sp.read_bytes(),
                   {"Content-Disposition": 'attachment; filename="lannoc-agent.py"'})


def _route_probe_enroll_token(req: Any) -> None:
    body = req.body(allow_empty=True)
    req.send(200, create_enrollment_token(
        req.data_dir,
        site_name=str(body.get("siteName") or ""),
        subnet=str(body.get("subnet") or ""),
        ttl_sec=int(body.get("ttlSec") or 900),
    ))


def _route_probe_import(req: Any) -> None:
    body = req.body(allow_empty=True)
    pid = str(body.get("probeId") or "").strip()
    now_iso = datetime.datetime.now().astimezone().isoformat(timespec="seconds")
    with req.service("scan_lock"):
        topo = req.topology()
        res = import_probe_hosts(req.data_dir, topo, pid, now_iso)
        version = _bump_and_save(req, topo)
    req.send(200, {**res, "version": version, "topology": topo})


def _route_probe_update(req: Any) -> None:
    body = req.body(allow_empty=True)
    req.send(200, update_probe(req.data_dir, str(body.get("probeId") or ""), body))


def _route_probe_revoke(req: Any) -> None:
    body = req.body(allow_empty=True)
    req.send(200, revoke_probe(req.data_dir, str(body.get("probeId") or ""), delete=bool(body.get("delete"))))


def _route_netbrain_config_get(req: Any) -> None:
    req.send(200, {"ok": True, "config": get_netbrain_config(req.settings())})


def _route_netbrain_config_post(req: Any) -> None:
    body = req.body(allow_empty=True)
    req.send(200, req.update_settings(lambda cur: save_netbrain_config(cur, body)))


def _route_netbrain_analyze(req: Any) -> None:
    saved = req.settings()
    req.send(200, {**run_netbrain_analysis({**saved, "ai": req.service("local_ai")}, req.topology()), "config": get_netbrain_config(saved)})


def _route_netbrain_apply(req: Any) -> None:
    body = req.body(allow_empty=True)
    with req.service("scan_lock"):
        topo = req.topology()
        res = apply_netbrain_suggestion(topo, str(body.get("nodeId") or ""), str(body.get("category") or ""))
        version = _bump_and_save(req, topo)
    req.send(200, {**res, "version": version, "topology": topo})


def _peer(req: Any) -> str:
    return str((req.http.client_address or ("",))[0])


def _route_probe_register(req: Any) -> None:
    """A new probe: no sign-in, but a one-time enrollment token; answers with the probe's own token."""
    try:
        req.send(200, register_probe(req.data_dir, req.body(allow_empty=True), source_ip=_peer(req)))
    except PermissionError as exc:
        req.send(401, {"ok": False, "error": str(exc)})


def _route_probe_report(req: Any) -> None:
    """What a probe has found, with the probe's own token."""
    auth = str(req.headers.get("Authorization") or "").strip()
    probe = authenticate_probe(req.data_dir, auth[7:].strip() if auth.lower().startswith("bearer ") else str(req.headers.get("X-Probe-Token") or "").strip())
    if not probe:
        req.send(401, {"ok": False, "error": "Invalid or revoked probe token"})
        return
    body = req.body(allow_empty=True)
    now_iso = datetime.datetime.now().astimezone().isoformat(timespec="seconds")
    try:
        with req.service("scan_lock"):
            topo = req.topology()
            res = ingest_probe_report(req.data_dir, topo, str(probe["id"]), body, now_iso, source_ip=_peer(req))
            if res.get("matched", 0) > 0:
                meta = topo.setdefault("meta", {})
                meta["version"] = int(meta.get("version") or 1) + 1
                req.service("save_topology")(topo)
    except PermissionError as exc:
        req.send(401, {"ok": False, "error": str(exc)})
        return
    agent = Path(req.service("app_dir")) / "modules" / "rmm" / "lannoc-agent.py"
    if agent.is_file():
        res["latestAgentSha256"] = hashlib.sha256(agent.read_bytes()).hexdigest()  # the probe updates itself when it differs
    req.send(200, res)


ROUTES = [
    ("GET",  "/api/v52/probe/list",          _route_probe_list,            None),
    ("GET",  "/api/v52/probe/script",        _route_probe_script,          None),
    ("GET",  "/api/v52/netbrain/config",     _route_netbrain_config_get,   None),
    ("GET",  "/api/v52/netbrain/analyze",    _route_netbrain_analyze,      None),
    ("POST", "/api/v52/probe/enroll-token",  _route_probe_enroll_token,    None),
    ("POST", "/api/v52/probe/import",        _route_probe_import,          None),
    ("POST", "/api/v52/probe/update",        _route_probe_update,          None),
    ("POST", "/api/v52/probe/revoke",        _route_probe_revoke,          None),
    ("POST", "/api/v52/netbrain/config",     _route_netbrain_config_post,  None),
    ("POST", "/api/v52/netbrain/apply",      _route_netbrain_apply,        None),
    ("POST", "/api/v52/probe/register", _route_probe_register, None),
    ("POST", "/api/v52/probe/report", _route_probe_report, None),
]
