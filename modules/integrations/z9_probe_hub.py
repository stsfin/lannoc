"""Probes at other sites (/api/v52/probe/*): they report their hosts over an outgoing connection, so the site opens no port.

A probe is enrolled with a token that works once and for a short time (lnen_*). It then gets its own token (lncp_*),
of which only the SHA-256 hash is kept, and which can be revoked at once. A server agent that scans its network
(z9_rmm_probe_mode.py) has a probe here too, without a token: it signs in as an agent.
"""
from __future__ import annotations

import datetime
import functools
import hashlib
import hmac
import ipaddress
import re
import secrets
import threading
import time
from pathlib import Path
from typing import Any, Callable

from z9_common import clean_mac as _norm_mac, KeyedError, node_ips, node_macs, number_between, read_json, to_float, write_json

PROBE_STORE_FILE = "v52_remote_probes.json"
PROBE_ONLINE_SEC = 300


MAX_REPORT_HOSTS = 1024
MISSED_REPORTS = 3  # so many reports in a row without an answer make a device offline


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


def _agent_probe_id(agent_id: Any) -> str:
    return f"probe_{agent_id}"  # always the same, so a scan that is turned on again finds its devices on the map


@_alone
def agent_probe(data_dir: Path, ag: dict[str, Any]) -> str:
    """The id of the probe of a server agent, made at its first report. Its customer and site are those of the endpoint."""
    store = _load_store(data_dir)
    pid = _agent_probe_id(ag.get("agent_id"))
    probe = next((p for p in store["probes"] if isinstance(p, dict) and p.get("id") == pid), None)
    if probe is None:
        probe = {"id": pid, "agentId": str(ag.get("agent_id")), "enrolledAt": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
        store["probes"].append(probe)
    host = str(ag.get("hostname") or pid)[:64]
    probe.update({"name": host, "hostname": host, "os": str(ag.get("os") or "")[:64], "siteSet": True,
                  "siteName": str(ag.get("site") or "").strip()[:64], "customerId": str(ag.get("customer_id") or "")[:64]})
    _save_store(data_dir, store)
    return pid


@_alone
def forget_agent_probe(data_dir: Path, agent_id: str) -> None:
    """The scan of this endpoint is off or the endpoint is gone. What was found stays on the map."""
    store = _load_store(data_dir)
    left = [p for p in store["probes"] if not (isinstance(p, dict) and p.get("id") == _agent_probe_id(agent_id))]
    if len(left) != len(store["probes"]):
        store["probes"] = left
        _save_store(data_dir, store)


def authenticate_probe(data_dir: Path, bearer_token: str) -> dict[str, Any] | None:
    tok = str(bearer_token or "").strip()
    if not tok:
        return None
    thash = _hash_token(tok)
    store = _load_store(data_dir)
    for p in (store.get("probes") or []):
        if isinstance(p, dict) and p.get("tokenHash") and not p.get("revoked"):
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
    hosts = [h for h in map(_clean_host, raw_hosts[:MAX_REPORT_HOSTS]) if h]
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
    subnet = str(body.get("subnet") or probe.get("subnet") or "").strip()[:120]  # a server can be on several networks

    def _seen(node: dict[str, Any], up: bool) -> None:
        missed = 0 if up else int(to_float(node.get("agentMissed")) or 0) + 1
        node["agentMissed"] = missed
        if 0 < missed < MISSED_REPORTS and node.get("online"):
            return  # one lost ping, or a phone that sleeps for a minute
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
    probe["fault"] = str(body.get("fault") or "")[:40]
    probe["hostCount"] = len(hosts)
    probe["onlineCount"] = online_count
    probe["matchedCount"] = matched
    probe["unmatchedHosts"] = unmatched_hosts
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
            "agentId": str(p.get("agentId") or ""),
            "fault": str(p.get("fault") or ""),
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


def _bump_and_save(req: Any, topo: dict[str, Any]) -> int:
    meta = topo.setdefault("meta", {})
    meta["version"] = int(meta.get("version") or 1) + 1
    req.service("save_topology")(topo)
    return meta["version"]


def _route_probe_list(req: Any) -> None:
    from z9_rmm_roles import in_scope, rmm_group_customer_scope, user_limits
    res = list_probes(req.data_dir)
    if user_limits(req.group()).get("customers"):  # an account that is limited to some customers or sites
        scope = rmm_group_customer_scope(req.data_dir, req.group())
        res["probes"] = [p for p in res.get("probes") or [] if in_scope(scope, p.get("customerId"), p.get("siteName"))]
    req.send(200, res)


def _route_probe_script(req: Any) -> None:
    sp = Path(req.service("app_dir")) / "modules" / "rmm" / "z9-probe.py"
    if not sp.exists():
        req.send(404, {"ok": False, "error": "z9-probe.py not found"})
        return
    req.send_bytes(200, "text/x-python; charset=utf-8", sp.read_bytes(),
                   {"Content-Disposition": 'attachment; filename="z9-probe.py"'})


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
    pid = str(body.get("probeId") or "")
    if any(p.get("id") == pid and p.get("agentId") for p in _load_store(req.data_dir)["probes"]):
        raise KeyedError("nscOwnSwitch", "This is the scan of a server. It is turned on and off on the RMM page.")
    req.send(200, revoke_probe(req.data_dir, pid, delete=bool(body.get("delete"))))


def _peer(req: Any) -> str:
    return str((req.http.client_address or ("",))[0])


def _route_probe_register(req: Any) -> None:
    """A new probe: no sign-in, but a one-time enrollment token; answers with the probe's own token."""
    try:
        req.send(200, register_probe(req.data_dir, req.body(allow_empty=True), source_ip=_peer(req)))
    except PermissionError as exc:
        req.send(401, {"ok": False, "error": str(exc)})


def take_report(req: Any, probe_id: str, body: dict[str, Any]) -> dict[str, Any]:
    """Puts the report of a probe on the map, saves the map if it changed, and tells who came or went."""
    now_iso = datetime.datetime.now().astimezone().isoformat(timespec="seconds")
    with req.service("scan_lock"):
        topo = req.topology()
        res = ingest_probe_report(req.data_dir, topo, probe_id, body, now_iso, source_ip=_peer(req))
        changed = res.pop("changed")
        hub_seen = res.pop("hub")
        if res["matched"] or hub_seen:
            _bump_and_save(req, topo)
    for node in changed:
        req.service("device_status_changed")(node, now_iso)
    return res


def _route_probe_report(req: Any) -> None:
    """What a probe has found, with the probe's own token."""
    auth = str(req.headers.get("Authorization") or "").strip()
    probe = authenticate_probe(req.data_dir, auth[7:].strip() if auth.lower().startswith("bearer ") else str(req.headers.get("X-Probe-Token") or "").strip())
    if not probe:
        req.send(401, {"ok": False, "error": "Invalid or revoked probe token"})
        return
    try:
        res = take_report(req, str(probe["id"]), req.body(allow_empty=True))
    except PermissionError as exc:
        req.send(401, {"ok": False, "error": str(exc)})
        return
    agent = Path(req.service("app_dir")) / "modules" / "rmm" / "z9-probe.py"
    if agent.is_file():
        res["latestAgentSha256"] = hashlib.sha256(agent.read_bytes()).hexdigest()  # the probe updates itself when it differs
    try:
        from z9_honeypot_sensors import get_sensor_decoys
        res["decoy_ports"] = get_sensor_decoys(req.data_dir, str(probe["id"]))
    except Exception:
        res["decoy_ports"] = []
    req.send(200, res)


# HTTP routes (modules/core/z9_router.py)
ROUTES = [
    ("GET",  "/api/v52/probe/list",          _route_probe_list,            None),
    ("GET",  "/api/v52/probe/script",        _route_probe_script,          None),
    ("POST", "/api/v52/probe/enroll-token",  _route_probe_enroll_token,    None),
    ("POST", "/api/v52/probe/import",        _route_probe_import,          None),
    ("POST", "/api/v52/probe/update",        _route_probe_update,          None),
    ("POST", "/api/v52/probe/revoke",        _route_probe_revoke,          None),
    ("POST", "/api/v52/probe/register", _route_probe_register, None),
    ("POST", "/api/v52/probe/report", _route_probe_report, None),
]
