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
import ipaddress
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

from lannoc_common import KeyedError, NumberError, clean_mac as _norm_mac, node_ips, node_macs, number_between, read_json, to_float, url_without_secrets, write_json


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
PROBE_ONLINE_SEC = 300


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
    d = read_json(data_dir / PROBE_STORE_FILE, {})
    if not isinstance(d, dict):
        d = {}
    d.setdefault("probes", [])
    d.setdefault("enrollTokens", [])
    return d


def _save_store(data_dir: Path, store: dict[str, Any]) -> None:
    write_json(data_dir / PROBE_STORE_FILE, store)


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
        "id": rec["id"],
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


def _clean_host(raw: Any) -> dict[str, Any] | None:
    """One device of a report with every value checked: what a probe sends ends up on the map."""
    if not isinstance(raw, dict):
        return None
    try:
        ip = str(ipaddress.ip_address(str(raw.get("ip") or "").strip()))
    except ValueError:
        ip = ""
    mac = _norm_mac(raw.get("mac"))
    if not ip and not mac:
        return None
    ping = to_float(raw.get("pingMs"))
    ports = raw.get("openPorts") if isinstance(raw.get("openPorts"), list) else []
    return {
        "ip": ip,
        "mac": mac,
        "hostname": str(raw.get("hostname") or "").strip()[:64],
        "online": bool(raw.get("online", True)),
        "pingMs": ping if ping is not None and ping >= 0 else None,
        "openPorts": [int(x) for x in ports if re.fullmatch(r"[0-9]{1,5}", str(x))][:16],
    }


class _MapIndex:
    """Finds the map device a probe means. Two sites may use the same private addresses, so an address alone is not enough."""

    def __init__(self, nodes: list[Any]) -> None:
        self.by_mac: dict[str, dict[str, Any]] = {}
        self.by_ip: dict[str, list[dict[str, Any]]] = {}
        for n in nodes:
            if isinstance(n, dict):
                self.add(n)

    def add(self, node: dict[str, Any]) -> None:
        for m in node_macs(node):
            self.by_mac.setdefault(m, node)
        for ip in node_ips(node):
            self.by_ip.setdefault(ip, []).append(node)

    def find(self, host: dict[str, Any], probe_id: str) -> dict[str, Any] | None:
        if host["mac"] in self.by_mac:
            return self.by_mac[host["mac"]]
        other = None
        for n in self.by_ip.get(host["ip"], []):
            if host["mac"] and node_macs(n):
                continue  # another MAC address: another device
            if _probe_of(n) == probe_id:
                return n
            if n.get("source") != "remote-probe":  # a device of another probe's site is not this one
                other = other or n
        return other


def _probe_of(node: dict[str, Any]) -> str:
    rp = node.get("remoteProbe")
    return str(rp.get("probeId") or "") if isinstance(rp, dict) else ""


def _seconds_between(value: Any) -> int:
    """How often a probe reports; 60 when it does not say."""
    num = to_float(value)
    return int(max(15, min(86400, num))) if num is not None else 60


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

    now_ts = time.time()
    every = _seconds_between(body.get("intervalSec"))
    raw_hosts = body.get("hosts") if isinstance(body.get("hosts"), list) else []
    hosts = [h for h in map(_clean_host, raw_hosts[:512]) if h]
    nodes = topo.setdefault("nodes", [])
    index = _MapIndex(nodes)

    matched = 0
    unmatched_hosts: list[dict[str, Any]] = []
    changed: list[dict[str, Any]] = []  # devices that went online or offline
    online_count = 0
    # A site set in Z9 (probe page) wins over the one the probe was installed with.
    if probe.get("siteSet"):
        site_name = str(probe.get("siteName") or "").strip()[:64]
    else:
        site_name = str(body.get("siteName") or probe.get("siteName") or "").strip()[:64]
    subnet = str(body.get("subnet") or probe.get("subnet") or "").strip()[:32]

    def _seen(node: dict[str, Any], up: bool) -> None:
        # agentSeen: this server cannot reach the device itself, so its own scan must not mark it offline.
        before = node.get("online")
        node["agentSeen"], node["agentEvery"] = (now_ts if up else 0), every
        node["online"] = up
        if up:
            node["lastSeen"] = now_iso
        if isinstance(before, bool) and before != up:
            changed.append(node)

    for h in hosts:
        up = h["online"]
        online_count += 1 if up else 0
        target = index.find(h, probe_id)
        if target is None:
            unmatched_hosts.append(h)
            continue
        matched += 1
        theirs = target.get("source") == "remote-probe"
        if up or theirs or _probe_of(target):
            _seen(target, up)
        if h["pingMs"] is not None:
            target["pingMs"] = h["pingMs"]
        if h["mac"] and not node_macs(target):
            target["mac"], target["macs"] = h["mac"], [h["mac"]]
        if theirs and h["ip"] and h["ip"] not in node_ips(target):
            target["ips"] = [h["ip"]]  # a new address from its router
        target["remoteProbe"] = {
            "probeId": probe_id,
            "probeName": probe.get("name") or probe_id,
            "siteName": site_name,
            "subnet": subnet,
            "syncedAt": now_iso,
        }
    hub = next((n for n in nodes if isinstance(n, dict) and n.get("id") == f"rprobe-{probe_id}"), None)
    if hub is not None:
        _seen(hub, True)

    probe["lastSeen"] = now_iso
    probe["lastSeenTs"] = now_ts
    probe["intervalSec"] = every
    probe["sourceIp"] = source_ip or probe.get("sourceIp") or ""
    if subnet:
        probe["subnet"] = subnet
    if site_name:
        probe["siteName"] = site_name
    if body.get("agentVersion"):
        probe["agentVersion"] = str(body["agentVersion"])[:32]
    probe["scanDurationMs"] = int(max(0, to_float(body.get("scanDurationMs")) or 0))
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
        "changed": changed,
        "hub": hub is not None,
    }


@_alone
def import_probe_hosts(data_dir: Path, topo: dict[str, Any], probe_id: str, now_iso: str) -> dict[str, Any]:
    store = _load_store(data_dir)
    probe = next((p for p in (store.get("probes") or []) if isinstance(p, dict) and p.get("id") == probe_id), None)
    if not probe:
        raise ValueError("Probe not found")
    if probe.get("revoked"):
        raise KeyedError("prbErrRevoked", "This probe has been revoked, so its devices cannot be added.")

    nodes = topo.setdefault("nodes", [])
    links = topo.setdefault("links", [])
    existing_ids = {str(n.get("id") or "") for n in nodes if isinstance(n, dict)}
    index = _MapIndex(nodes)
    primary_gw = next((str(n.get("id") or "") for n in nodes if isinstance(n, dict) and str(n.get("category") or "").lower() == "router"
                       and n.get("source") != "remote-probe"), None)
    alive = {"agentSeen": float(probe.get("lastSeenTs") or 0), "agentEvery": _seconds_between(probe.get("intervalSec"))}
    customer = {"customerId": str(probe["customerId"])} if probe.get("customerId") else {}

    site_name = str(probe.get("siteName") or "")
    site_sfx = f" ({site_name})" if site_name else ""
    subnet = str(probe.get("subnet") or "")
    # Ensure a site hub node for this remote probe so imported hosts group cleanly instead of cluttering main router
    hub_id = f"rprobe-{probe_id}"
    if hub_id not in existing_ids and (probe.get("unmatchedHosts") or []):
        existing_ids.add(hub_id)
        # Below everything on the map, or a second site would lie on top of the first one.
        lowest = max((y for y in (to_float(n.get("y")) for n in nodes if isinstance(n, dict)) if y is not None), default=0.0)
        nodes.append({
            **customer, **alive,
            "id": hub_id,
            "label": f"{probe.get('name') or 'Remote Probe'}{site_sfx}",
            "category": "router",
            "site": site_name,
            "ips": [],
            "vendor": "Z9 Remote Probe",
            "online": True,
            "lastSeen": now_iso,
            "discoveredAt": now_iso,
            "source": "remote-probe",
            "notes": f"Remote Network Probe · {subnet}" if subnet else "Remote Network Probe",
            "x": 220,
            "y": int(max(980, lowest + 160)),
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

    hub = next((n for n in nodes if isinstance(n, dict) and n.get("id") == hub_id), {})
    hub_x, hub_y = to_float(hub.get("x")) or 0.0, to_float(hub.get("y")) or 0.0
    placed = sum(1 for n in nodes if isinstance(n, dict) and n.get("source") == "remote-probe" and _probe_of(n) == probe_id) - 1

    imported = 0
    matched = 0
    for h in filter(None, map(_clean_host, probe.get("unmatchedHosts") or [])):
        ip, mac = h["ip"], h["mac"]
        if index.find(h, probe_id) is not None:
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
        slot = max(0, placed) + imported
        new_node: dict[str, Any] = {
            **customer, **(alive if h["online"] else {"agentSeen": 0}),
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
            "x": int(hub_x + 20 + (slot % 6) * 190),
            "y": int(hub_y + 140 + (slot // 6) * 115),
            "remoteProbe": {"probeId": probe_id, "probeName": probe.get("name"), "siteName": site_name, "subnet": subnet, "syncedAt": now_iso},
        }
        nodes.append(new_node)
        index.add(new_node)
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
            "online": (not p.get("revoked")) and (now_ts - last_ts) < max(PROBE_ONLINE_SEC, 3 * _seconds_between(p.get("intervalSec"))),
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
        "minConfidence": int(max(30, min(99, to_float(nb.get("minConfidence")) or 60))),
    }


def save_netbrain_config(saved: dict[str, Any], body: dict[str, Any]) -> dict[str, Any]:
    cur = get_netbrain_config(saved)
    if "enabled" in body:
        cur["enabled"] = bool(body.get("enabled"))
    if "sidecarUrl" in body:
        cur["sidecarUrl"] = str(body.get("sidecarUrl") or "").strip().rstrip("/")
    if "minConfidence" in body:
        conf = to_float(body.get("minConfidence"))
        if conf is None:
            raise NumberError("minConfidence", 30, 99)
        cur["minConfidence"] = int(max(30, min(99, conf)))
    saved["v52NetBrain"] = cur
    return {"ok": True, "config": cur}


CATEGORIES = ("wan", "modem", "router", "ap", "switch", "unmanaged_switch", "poe_injector", "patch_panel", "server", "ups", "cluster", "pc",
              "smarthome", "google", "iot", "media", "unknown")


def _note(key: str, text: str, **params: Any) -> dict[str, Any]:
    """A reason or a finding the page shows in the user's language."""
    return {"key": key, "text": text, "params": params}


def _is_rand(node: dict[str, Any]) -> bool:
    return bool(isinstance(node.get("macInfo"), dict) and node["macInfo"].get("isRand"))


def _is_unknown(node: dict[str, Any]) -> bool:
    """Only a device nobody has given a type gets a suggestion: one the user chose stays."""
    return str(node.get("category") or "unknown").lower() == "unknown"


def _open_ports(node: dict[str, Any]) -> set[int]:
    raw = node.get("ports") if isinstance(node.get("ports"), list) else []
    return {int(p) for p in (str(x.get("port") if isinstance(x, dict) else x) for x in raw) if re.fullmatch(r"[0-9]{1,5}", p)}


# Open ports, and words in the name or maker, that tell what a device is: (type, points, ports or words)
_PORT_RULES = (
    ("server", 72, {8006, 9090, 32400, 8096, 8123, 5432, 3306, 2049}),
    ("pc", 70, {3389, 5900}),
    ("iot", 82, {9100, 631}),
    ("iot", 78, {554, 8554}),
    ("media", 75, {8008, 8009}),
)
_WORD_RULES = (
    ("pc", 74, ("apple", "iphone", "ipad", "pixel", "samsung", "oneplus", "xiaomi")),
    ("iot", 85, ("espressif", "tuya", "shelly", "tasmota", "sonoff", "philips", "hue", "ikea", "prusa")),
    ("server", 84, ("raspberry", "orange pi", "rockchip", "armbian", "proxmox", "truenas", "synology", "qnap")),
    ("media", 82, ("roku", "lg", "sony", "sonos", "shield", "appletv", "playstation", "xbox", "nintendo")),
    ("network", 76, ("ubiquiti", "unifi", "zyxel", "mikrotik", "aruba", "cisco", "tp-link", "netgear")),
)


def _classify_device_local(node: dict[str, Any]) -> tuple[str, int, list[dict[str, Any]]] | None:
    """The type the built-in rules give an unknown device: (type, confidence, reasons)."""
    ports = _open_ports(node)
    info = node.get("macInfo") if isinstance(node.get("macInfo"), dict) else {}
    blob = f"{node.get('label') or ''} {node.get('vendor') or ''} {info.get('company') or ''}".lower()
    scores: dict[str, tuple[int, list[dict[str, Any]]]] = {}

    def _vote(c: str, pts: int, reason: dict[str, Any]) -> None:
        cur_p, cur_r = scores.get(c, (0, []))
        scores[c] = (cur_p + pts, cur_r + [reason])

    def _ports(found: set[int]) -> dict[str, Any]:
        shown = ", ".join(map(str, sorted(found)))
        return _note("nbWhyPorts", f"Open ports: {shown}", ports=shown)

    for cat, pts, wanted in _PORT_RULES:
        if ports & wanted:
            _vote(cat, pts, _ports(ports & wanted))
    if 22 in ports and ports & {80, 443, 445}:
        _vote("server", 45, _ports(ports & {22, 80, 443, 445}))
    for cat, pts, words in _WORD_RULES:
        word = next((w for w in words if re.search(rf"(?<![a-z0-9]){re.escape(w)}(?![a-z])" if len(w) < 4 else rf"(?<![a-z0-9]){re.escape(w)}", blob)), "")
        if word:
            if cat == "network":
                cat = "switch" if re.search(r"switch|(?<![a-z0-9])(gs|crs|css|xgs)\d", blob) else "ap"
            _vote(cat, pts, _note("nbWhyName", f"Name or maker: {word}", word=word))
    if _is_rand(node) and not ports:
        _vote("pc", 68, _note("nbWhyRandom", "Random MAC address, as phones and laptops use"))
    if not scores:
        return None
    cat, (pts, reasons) = max(scores.items(), key=lambda kv: kv[1][0])
    return cat, min(97, pts), reasons


def _suggestions(items: Any, by_id: dict[str, dict[str, Any]], least: int) -> list[dict[str, Any]]:
    """The answers of a sidecar or an AI that can be used: a device of this map without a type, a known type, and as sure as asked."""
    out: dict[str, dict[str, Any]] = {}
    for s in items if isinstance(items, list) else []:
        if not isinstance(s, dict):
            continue
        nid, cat, conf = str(s.get("nodeId") or ""), str(s.get("suggestedCategory") or "").strip().lower(), to_float(s.get("confidence"))
        if nid not in by_id or nid in out or cat not in CATEGORIES or cat == "unknown" or conf is None or conf < least:
            continue
        reasons = s.get("reasons") if isinstance(s.get("reasons"), list) else []
        out[nid] = _suggestion(by_id[nid], cat, int(min(100, conf)), [r if isinstance(r, dict) else _note("", str(r)[:160]) for r in reasons])
    return list(out.values())


def _suggestion(node: dict[str, Any], cat: str, conf: int, reasons: list[dict[str, Any]]) -> dict[str, Any]:
    return {
        "nodeId": str(node.get("id") or ""),
        "label": str(node.get("label") or node.get("id") or ""),
        "ip": next(iter(node_ips(node)), ""),
        "currentCategory": "unknown",
        "suggestedCategory": cat,
        "confidence": conf,
        "reasons": reasons[:3],
        "randomizedMac": _is_rand(node),
    }


def _post(url: str, payload: dict[str, Any], headers: dict[str, str], timeout: float) -> Any:
    req = urllib.request.Request(url, data=json.dumps(payload).encode("utf-8"),
                                 headers={"Content-Type": "application/json", "Accept": "application/json", **headers}, method="POST")
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8", errors="replace"))


def _ask_sidecar(url: str, nodes: list[dict[str, Any]]) -> dict[str, Any]:
    ext = _post(f"{url}/analyze", {"nodes": [{
        "id": n.get("id"), "label": n.get("label"), "category": n.get("category"), "ips": node_ips(n), "vendor": n.get("vendor") or "",
        "ports": sorted(_open_ports(n)), "pingMs": n.get("pingMs") if n.get("online") is not False else None, "online": n.get("online"),
        "critical": bool(n.get("critical")), "isRand": _is_rand(n),
    } for n in nodes[:256]]}, {}, 8)
    if not isinstance(ext, dict) or not ext.get("ok"):
        raise ValueError("no usable answer")
    return ext


def _ask_ai(ai_cfg: dict[str, Any], nodes: list[dict[str, Any]]) -> Any:
    base = str(ai_cfg.get("baseUrl")).rstrip("/")
    sys_p = (
        "You are Z9 NetBrain. Classify unknown/randomized-MAC devices into one of: "
        "router, switch, ap, server, pc, iot, media. Return strict JSON: "
        '{"suggestions":[{"nodeId":"...","suggestedCategory":"...","confidence":80,"reasons":["..."]}]}'
    )
    ai_raw = _post(f"{base}/api/chat" if not base.endswith("/v1") else f"{base}/chat/completions", {
        "model": str(ai_cfg.get("model") or "llama3.2").strip(),
        "stream": False,
        "format": "json",
        "messages": [
            {"role": "system", "content": sys_p},
            {"role": "user", "content": json.dumps([{
                "nodeId": n.get("id"), "label": n.get("label"), "ip": next(iter(node_ips(n)), ""), "vendor": n.get("vendor") or "",
                "ports": sorted(_open_ports(n)), "isRand": _is_rand(n)} for n in nodes])},
        ],
    }, {"Authorization": f"Bearer {ai_cfg['apiKey']}"} if ai_cfg.get("apiKey") else {}, 12)
    content = (ai_raw.get("message") or {}).get("content") or ((ai_raw.get("choices") or [{}])[0].get("message") or {}).get("content") or ""
    return json.loads(content).get("suggestions")


def _anomalies(nodes: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Critical devices that are offline, slow answers, busy processors and heat."""
    out: list[dict[str, Any]] = []
    pings = {id(n): float(n["pingMs"]) for n in nodes  # an offline device keeps the time of its last answer
             if n.get("online") is not False and isinstance(n.get("pingMs"), (int, float)) and n["pingMs"] > 0}
    mean = sum(pings.values()) / len(pings) if pings else 0.0
    std = (sum((x - mean) ** 2 for x in pings.values()) / len(pings)) ** 0.5 if len(pings) > 2 else 0.0

    def add(n: dict[str, Any], kind: str, crit: bool, metric: str, note: dict[str, Any]) -> None:
        out.append({"nodeId": str(n.get("id") or ""), "label": str(n.get("label") or n.get("id") or ""), "kind": kind,
                    "severity": "crit" if crit else "warn", "metric": metric, "detail": note["text"], "note": note})

    for n in nodes:
        if n.get("critical") and n.get("online") is False:
            add(n, "availability", True, "", _note("nbOffline", "Critical device is offline"))
        ms = pings.get(id(n))
        if ms is not None and ((std > 1.0 and ms > mean + 2.5 * std and ms > 40) or ms > 150):
            add(n, "latency", ms > 150, f"{round(ms, 1)} ms", _note("nbSlow", f"Answers slowly (average {round(mean, 1)} ms)", ms=round(mean, 1)))
        for field, value, limit, crit, unit, note in (
            ("routeros", "cpuLoad", 85, 95, "%", _note("nbCpu", "Processor load is high")),
            ("swos", "tempC", 65, 75, "°C", _note("nbHeat", "Temperature is high")),
            ("ilo", "maxTempC", 75, 85, "°C", _note("nbHeat", "Temperature is high")),
        ):
            num = n[field].get(value) if isinstance(n.get(field), dict) else None
            if isinstance(num, (int, float)) and num >= limit:
                add(n, "cpu" if unit == "%" else "thermal", num >= crit, f"{num}{unit}", note)
    return out


def run_netbrain_analysis(saved: dict[str, Any], topology: dict[str, Any]) -> dict[str, Any]:
    """Types for devices without one, from the sidecar or else the local AI, the rest from the built-in rules; and what looks wrong."""
    cfg = get_netbrain_config(saved)
    if not cfg["enabled"]:
        return {"ok": True, "disabled": True, "engine": "off", "analyzedNodes": 0, "suggestions": [], "anomalies": []}
    nodes = [n for n in ((topology or {}).get("nodes") or []) if isinstance(n, dict)]
    unknown = {str(n.get("id") or ""): n for n in nodes if n.get("id") and _is_unknown(n)}
    engine = _note("nbEngineRules", "Built-in rules")
    suggestions: list[dict[str, Any]] = []
    anomalies = _anomalies(nodes)
    ai_cfg = saved.get("ai") if isinstance(saved.get("ai"), dict) else {}

    if cfg["sidecarUrl"]:
        try:
            ext = _ask_sidecar(cfg["sidecarUrl"], nodes)
            suggestions = _suggestions(ext.get("suggestions"), unknown, cfg["minConfidence"])
            seen = {(a["nodeId"], a["kind"]) for a in anomalies}
            for a in ext.get("anomalies") if isinstance(ext.get("anomalies"), list) else []:
                if isinstance(a, dict) and (str(a.get("nodeId") or ""), a.get("kind")) not in seen:
                    anomalies.append({"nodeId": str(a.get("nodeId") or ""), "label": str(a.get("label") or ""), "kind": str(a.get("kind") or ""),
                                      "severity": "crit" if a.get("severity") == "crit" else "warn", "metric": str(a.get("metric") or ""),
                                      "detail": str(a.get("detail") or ""), "note": _note("", str(a.get("detail") or ""))})
            engine = _note("", str(ext.get("engine") or "sidecar")[:60])
        except Exception:
            engine = _note("nbEngineSilent", "Built-in rules ({name} does not answer)", name=url_without_secrets(cfg["sidecarUrl"]))
    elif ai_cfg.get("enabled") and str(ai_cfg.get("baseUrl") or "").strip() and unknown:
        model = str(ai_cfg.get("model") or "llama3.2").strip()
        try:
            suggestions = _suggestions(_ask_ai(ai_cfg, list(unknown.values())[:12]), unknown, cfg["minConfidence"])
            engine = _note("nbEngineAi", f"Local AI: {model}", model=model)
        except Exception:
            engine = _note("nbEngineSilent", "Built-in rules ({name} does not answer)", name=model)

    done = {s["nodeId"] for s in suggestions}
    for nid, n in unknown.items():
        found = _classify_device_local(n) if nid not in done else None
        if found and found[1] >= cfg["minConfidence"]:
            suggestions.append(_suggestion(n, *found))
    suggestions.sort(key=lambda x: -x["confidence"])
    return {
        "ok": True,
        "engine": engine["text"].replace("{name}", str(engine["params"].get("name", ""))),
        "engineNote": engine,
        "analyzedNodes": len(nodes),
        "suggestions": suggestions[:30],
        "anomalies": anomalies[:30],
        "generatedAt": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
    }


def apply_netbrain_suggestion(topology: dict[str, Any], node_id: str, category: str) -> dict[str, Any]:
    nid = str(node_id or "").strip()
    cat = str(category or "").strip().lower()
    if not nid or cat not in CATEGORIES:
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
        ttl_sec=int(number_between("ttlSec", body.get("ttlSec") or 900, 1, 86400)),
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
            changed = res.pop("changed")
            if res["matched"] or res.pop("hub", False):
                meta = topo.setdefault("meta", {})
                meta["version"] = int(meta.get("version") or 1) + 1
                req.service("save_topology")(topo)
        for node in changed:
            req.service("device_status_changed")(node, now_iso)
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
