#!/usr/bin/env python3
"""
LAN NOC v3.8.0 — Remote Site Agent Receiver, Alert Routing + Quiet Hours
(Slack / Microsoft Teams / Ntfy / Gotify), IPAM Pro (Utilization, Next Free IP,
NetBox CSV Export/Import), Continuous Ping & Jitter Matrix, and Network Change Feed.
Zero external runtime dependencies (Python 3.12 stdlib only).
"""
from __future__ import annotations

import concurrent.futures
import csv
import datetime
import io
import ipaddress
import json
import pathlib
import platform
import re
import socket
import ssl
import subprocess
import threading
import time
import urllib.error
import urllib.request
from typing import Any


# ── 1. Remote Site Agent Receiver & Script Generator ─────────────────────────

_AGENTS_LOCK = threading.Lock()
_AGENTS_STATE: dict[str, dict[str, Any]] = {}


def generate_agent_script(server_url: str, site_name: str = "Branch-Office") -> str:
    srv = (server_url or "http://your-lannoc-host:8765").rstrip("/")
    site = site_name or "Branch-Office"
    return f'''#!/usr/bin/env python3
"""
LAN NOC Lightweight Remote Site Agent (Zero Dependencies — Python 3.8+)
Run on any remote Raspberry Pi, branch Linux box, or cloud VM behind NAT:
  LANNOC_URL="{srv}" LANNOC_API_KEY="lm_..." LANNOC_SITE="{site}" python3 lannoc-agent.py
"""
import json, os, platform, re, socket, ssl, subprocess, time, urllib.request

SERVER = os.environ.get("LANNOC_URL", "{srv}").rstrip("/")
API_KEY = os.environ.get("LANNOC_API_KEY", "")
SITE = os.environ.get("LANNOC_SITE", "{site}")
INTERVAL = max(15, int(os.environ.get("LANNOC_INTERVAL", "60")))

def read_arp():
    hosts = []
    try:
        out = subprocess.check_output(["ip", "neigh"], text=True, timeout=5)
        for ln in out.splitlines():
            m = re.match(r"^(\\d+\\.\\d+\\.\\d+\\.\\d+)\\s+dev\\s+\\S+\\s+lladdr\\s+([0-9a-f:]+)\\s+(\\S+)", ln, re.I)
            if m and m.group(3).upper() not in ("FAILED", "INCOMPLETE"):
                hosts.append({{"ip": m.group(1), "mac": m.group(2).upper(), "online": True}})
    except Exception:
        pass
    return hosts

def host_metrics():
    load1 = os.getloadavg()[0] if hasattr(os, "getloadavg") else 0.0
    return {{"hostname": socket.gethostname(), "os": platform.platform()[:60], "load1": round(load1, 2)}}

def push_once():
    payload = json.dumps({{
        "site": SITE,
        "agent": host_metrics(),
        "hosts": read_arp(),
        "ts": time.time(),
    }}).encode("utf-8")
    req = urllib.request.Request(
        f"{{SERVER}}/api/v38/agent/report",
        data=payload,
        headers={{"Content-Type": "application/json", "X-Api-Key": API_KEY}},
        method="POST",
    )
    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE
    with urllib.request.urlopen(req, timeout=15, context=ctx if SERVER.startswith("https://") else None) as r:
        print(f"[lannoc-agent] pushed site={{SITE}} -> HTTP {{r.status}}")

if __name__ == "__main__":
    if not API_KEY:
        print("Set LANNOC_API_KEY (create a Static API Key in LAN NOC Settings -> Security)")
    while True:
        try:
            push_once()
        except Exception as exc:
            print("[lannoc-agent] error:", exc)
        time.sleep(INTERVAL)
'''


def ingest_agent_report(body: dict[str, Any], topology: dict[str, Any], ip_addr: str = "") -> dict[str, Any]:
    site = str(body.get("site") or "Remote Site").strip()[:48]
    agent = body.get("agent") if isinstance(body.get("agent"), dict) else {}
    hosts = body.get("hosts") if isinstance(body.get("hosts"), list) else []
    now_iso = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    key = f"{site}:{agent.get('hostname') or ip_addr}"
    with _AGENTS_LOCK:
        _AGENTS_STATE[key] = {
            "site": site,
            "hostname": str(agent.get("hostname") or "agent"),
            "os": str(agent.get("os") or ""),
            "load1": agent.get("load1"),
            "sourceIp": ip_addr,
            "hostCount": len(hosts),
            "lastSeen": now_iso,
            "lastTs": time.time(),
        }
    nodes = topology.setdefault("nodes", [])
    by_mac = {str(n.get("mac") or "").upper(): n for n in nodes if n.get("mac")}
    by_ip = {str(n.get("ip") or ""): n for n in nodes if n.get("ip")}
    added = 0
    updated = 0
    for h in hosts[:120]:
        if not isinstance(h, dict):
            continue
        hip = str(h.get("ip") or "").strip()
        hmac_s = str(h.get("mac") or "").strip().upper()
        if not hip:
            continue
        existing = (by_mac.get(hmac_s) if hmac_s else None) or by_ip.get(hip)
        if existing:
            existing["online"] = bool(h.get("online", True))
            updated += 1
        else:
            nid = f"agent-{site.lower().replace(' ', '-')}-{hip.replace('.', '-')}"
            nodes.append({
                "id": nid,
                "label": str(h.get("hostname") or hip),
                "name": str(h.get("hostname") or hip),
                "ip": hip,
                "ips": [hip],
                "mac": hmac_s,
                "room": site,
                "category": "compute",
                "online": bool(h.get("online", True)),
                "notes": f"Discovered by remote site agent ({site})",
                "x": 160 + (len(nodes) % 8) * 140,
                "y": 140 + (len(nodes) // 8) * 90,
            })
            added += 1
    return {"ok": True, "site": site, "added": added, "updated": updated, "reported": len(hosts)}


def list_remote_agents() -> list[dict[str, Any]]:
    now = time.time()
    with _AGENTS_LOCK:
        out = []
        for a in _AGENTS_STATE.values():
            item = dict(a)
            item["online"] = (now - float(a.get("lastTs") or 0)) < 300
            out.append(item)
        return sorted(out, key=lambda x: x.get("lastSeen") or "", reverse=True)


# ── 2. Alert Routing, Quiet Hours & Native Presets (Slack/Teams/Ntfy/Gotify) ─

DEFAULT_ROUTING: dict[str, Any] = {
    "enabled": False,
    "preset": "slack",          # slack | teams | ntfy | gotify | discord | generic
    "url": "",
    "token": "",                # optional Bearer / Gotify X-Gotify-Key / Ntfy token
    "quietEnabled": False,
    "quietStart": "22:00",
    "quietEnd": "07:00",
    "bypassCritical": True,
    "events": {
        "outage": True,
        "unknownMac": True,
        "sslExpiry": True,
        "drift": True,
    },
}


def get_alert_routing_config(saved: dict[str, Any], mask_secret: bool = True) -> dict[str, Any]:
    raw = (saved or {}).get("alertRouting") if isinstance((saved or {}).get("alertRouting"), dict) else {}
    cfg = dict(DEFAULT_ROUTING)
    cfg.update(raw)
    ev = dict(DEFAULT_ROUTING["events"])
    if isinstance(raw.get("events"), dict):
        ev.update(raw["events"])
    cfg["events"] = ev
    cfg["hasToken"] = bool(cfg.get("token"))
    if mask_secret:
        cfg["token"] = ""
    return cfg


def save_alert_routing_config(saved: dict[str, Any], body: dict[str, Any]) -> dict[str, Any]:
    cur = get_alert_routing_config(saved, mask_secret=False)
    for k in ("preset", "url", "quietStart", "quietEnd"):
        if k in body and isinstance(body[k], str):
            cur[k] = body[k].strip()
    if cur["preset"] not in ("slack", "teams", "ntfy", "gotify", "discord", "generic"):
        cur["preset"] = "slack"
    for bk in ("enabled", "quietEnabled", "bypassCritical"):
        if bk in body:
            cur[bk] = bool(body[bk])
    if isinstance(body.get("events"), dict):
        for ek in ("outage", "unknownMac", "sslExpiry", "drift"):
            if ek in body["events"]:
                cur["events"][ek] = bool(body["events"][ek])
    tok = str(body.get("token") or "").strip()
    if tok:
        cur["token"] = tok
    saved["alertRouting"] = cur
    return get_alert_routing_config(saved, mask_secret=True)


def is_in_quiet_hours(cfg: dict[str, Any], now_dt: datetime.datetime | None = None) -> bool:
    if not cfg.get("quietEnabled"):
        return False
    now = now_dt or datetime.datetime.now()
    try:
        sh, sm = [int(x) for x in str(cfg.get("quietStart") or "22:00").split(":")]
        eh, em = [int(x) for x in str(cfg.get("quietEnd") or "07:00").split(":")]
    except Exception:
        return False
    cur_m = now.hour * 60 + now.minute
    s_m = sh * 60 + sm
    e_m = eh * 60 + em
    if s_m <= e_m:
        return s_m <= cur_m < e_m
    return cur_m >= s_m or cur_m < e_m


def send_routed_alert(saved: dict[str, Any], title: str, message: str, *, severity: str = "info", override: dict[str, Any] | None = None) -> dict[str, Any]:
    cfg = get_alert_routing_config(saved, mask_secret=False)
    if override:
        for k in ("preset", "url", "quietEnabled", "quietStart", "quietEnd", "bypassCritical"):
            if k in override and override[k] is not None:
                cfg[k] = override[k]
        if override.get("token"):
            cfg["token"] = str(override["token"]).strip()
    if not override and is_in_quiet_hours(cfg):
        if severity != "critical" or not cfg.get("bypassCritical", True):
            return {"ok": True, "suppressed": True, "reason": "quiet_hours"}

    url = str(cfg.get("url") or "").strip()
    if not url:
        raise ValueError("Webhook / Server URL is required")
    preset = cfg.get("preset") or "slack"
    tok = str(cfg.get("token") or "").strip()
    hdrs: dict[str, str] = {"User-Agent": "LAN-NOC-Alerts/3.8"}

    if preset == "slack":
        data = json.dumps({"text": f"*{title}*\n{message}"}).encode("utf-8")
        hdrs["Content-Type"] = "application/json"
    elif preset == "teams":
        data = json.dumps({
            "@type": "MessageCard",
            "@context": "https://schema.org/extensions",
            "summary": title,
            "themeColor": "EF4444" if severity == "critical" else "38BDF8",
            "title": title,
            "text": message,
        }).encode("utf-8")
        hdrs["Content-Type"] = "application/json"
    elif preset == "ntfy":
        data = message.encode("utf-8")
        hdrs["Title"] = title
        hdrs["Priority"] = "high" if severity == "critical" else "default"
        if tok:
            hdrs["Authorization"] = f"Bearer {tok}"
    elif preset == "gotify":
        data = json.dumps({"title": title, "message": message, "priority": 8 if severity == "critical" else 5}).encode("utf-8")
        hdrs["Content-Type"] = "application/json"
        if tok:
            hdrs["X-Gotify-Key"] = tok
    elif preset == "discord":
        data = json.dumps({"content": f"**{title}**\n{message}"}).encode("utf-8")
        hdrs["Content-Type"] = "application/json"
    else:
        data = json.dumps({"title": title, "message": message, "severity": severity}).encode("utf-8")
        hdrs["Content-Type"] = "application/json"
        if tok:
            hdrs["Authorization"] = f"Bearer {tok}"

    req = urllib.request.Request(url, data=data, headers=hdrs, method="POST")
    ctx = ssl.create_default_context() if url.startswith("https://") else None
    with urllib.request.urlopen(req, timeout=10, context=ctx) as resp:
        return {"ok": True, "preset": preset, "status": resp.status}


# ── 3. IPAM Pro (Utilization, Next Free IP, Conflicts & NetBox CSV) ──────────

def build_ipam_pro_summary(topology: dict[str, Any]) -> dict[str, Any]:
    nodes = (topology or {}).get("nodes") or []
    ip_to_nodes: dict[str, list[str]] = {}
    mac_to_ips: dict[str, set[str]] = {}
    subnets: dict[str, dict[str, Any]] = {}

    # Build accurate conflict & duplicate-MAC maps:
    # - IP Conflict: 2+ distinct devices currently claiming the SAME primary IP while online (or both static) with different MACs.
    # - Duplicate MAC: exact same single MAC appearing on 2+ distinct nodes (ignoring a single multi-IP host/router).
    ip_to_online_nodes: dict[str, list[tuple[str, str]]] = {}
    mac_to_nodes: dict[str, dict[str, str]] = {}
    for n in nodes:
        nid = str(n.get("id") or "")
        lbl = str(n.get("label") or n.get("name") or nid or "?")
        raw_mac = str(n.get("mac") or "").strip().upper()
        single_macs = [m.strip() for m in re.split(r"[/,\s]+", raw_mac) if re.match(r"^[0-9A-F]{2}(:[0-9A-F]{2}){5}$", m.strip())]
        ips = [str(x).strip() for x in (n.get("ips") or []) if x]
        primary_ip = str(n.get("ip") or (ips[0] if ips else "")).strip()
        if primary_ip and primary_ip not in ips:
            ips.insert(0, primary_ip)

        if primary_ip:
            try:
                ipaddress.IPv4Address(primary_ip)
                if n.get("online") or n.get("dhcpStatic"):
                    ip_to_online_nodes.setdefault(primary_ip, []).append((lbl, raw_mac))
            except Exception:
                pass
            for sm in single_macs:
                mac_to_nodes.setdefault(sm, {})[nid or lbl] = primary_ip

        for ip_s in ips:
            try:
                addr = ipaddress.IPv4Address(ip_s)
            except Exception:
                continue
            net = str(ipaddress.IPv4Network(f"{addr}/24", strict=False))
            s = subnets.setdefault(net, {"cidr": net, "used": set(), "online": 0, "static": 0})
            s["used"].add(int(addr.packed[3]))
            if n.get("online"):
                s["online"] += 1
            if n.get("dhcpStatic"):
                s["static"] += 1

    conflicts = []
    for ip, entries in ip_to_online_nodes.items():
        # Distinct labels and not obviously the same MAC
        uniq_devs = list(dict.fromkeys(lbl for lbl, _ in entries))
        uniq_macs = {m for _, m in entries if m}
        if len(uniq_devs) > 1 and (len(uniq_macs) != 1):
            conflicts.append({"ip": ip, "devices": uniq_devs})

    mac_flaps = [
        {"mac": m, "ips": sorted(set(node_ips.values()))}
        for m, node_ips in mac_to_nodes.items()
        if len(node_ips) > 1 and len(set(node_ips.values())) > 1
    ]

    subnet_list = []
    for cidr, info in sorted(subnets.items()):
        used_octets = info["used"]
        base_prefix = ".".join(cidr.split(".")[:3])
        next_free = None
        for host_i in range(2, 255):
            if host_i not in used_octets:
                next_free = f"{base_prefix}.{host_i}"
                break
        used_cnt = len(used_octets)
        subnet_list.append({
            "cidr": cidr,
            "used": used_cnt,
            "free": max(0, 254 - used_cnt),
            "pct": round((used_cnt / 254.0) * 100.0, 1),
            "online": info["online"],
            "static": info["static"],
            "nextFreeIp": next_free,
        })

    return {
        "ok": True,
        "subnets": subnet_list,
        "conflicts": conflicts[:20],
        "macFlaps": mac_flaps[:20],
    }


def export_netbox_csv(topology: dict[str, Any]) -> str:
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["address", "status", "dns_name", "description", "role", "tenant"])
    for n in (topology or {}).get("nodes") or []:
        ip_s = str(n.get("ip") or ((n.get("ips") or [""])[0])).strip()
        if not ip_s:
            continue
        try:
            ipaddress.IPv4Address(ip_s)
        except Exception:
            continue
        w.writerow([
            f"{ip_s}/24",
            "active" if n.get("online") else "reserved",
            str(n.get("label") or n.get("name") or ""),
            str(n.get("notes") or n.get("vendor") or ""),
            str(n.get("category") or "compute"),
            str(n.get("room") or ""),
        ])
    return buf.getvalue()


def import_netbox_csv(csv_text: str, topology: dict[str, Any]) -> dict[str, Any]:
    reader = csv.DictReader(io.StringIO(csv_text or ""))
    nodes = topology.setdefault("nodes", [])
    by_ip = {str(n.get("ip") or ""): n for n in nodes if n.get("ip")}
    added = 0
    updated = 0
    for row in reader:
        raw_addr = str(row.get("address") or row.get("ip") or row.get("IP") or "").strip()
        ip_s = raw_addr.split("/", 1)[0].strip()
        if not ip_s:
            continue
        try:
            ipaddress.IPv4Address(ip_s)
        except Exception:
            continue
        name = str(row.get("dns_name") or row.get("name") or row.get("Name") or ip_s).strip()
        desc = str(row.get("description") or row.get("notes") or "").strip()
        room = str(row.get("tenant") or row.get("room") or "Imported").strip()
        if ip_s in by_ip:
            if desc and not by_ip[ip_s].get("notes"):
                by_ip[ip_s]["notes"] = desc
            updated += 1
        else:
            nodes.append({
                "id": f"csv-{ip_s.replace('.', '-')}",
                "label": name,
                "name": name,
                "ip": ip_s,
                "ips": [ip_s],
                "room": room,
                "category": str(row.get("role") or "compute").strip() or "compute",
                "online": str(row.get("status") or "active").lower() == "active",
                "notes": desc,
                "x": 140 + (len(nodes) % 8) * 140,
                "y": 120 + (len(nodes) // 8) * 90,
            })
            by_ip[ip_s] = nodes[-1]
            added += 1
    return {"ok": True, "added": added, "updated": updated}


# ── 4. Continuous Ping & Jitter Matrix ───────────────────────────────────────

_PING_HISTORY: dict[str, list[float | None]] = {}


def _probe_target(ip_s: str, timeout: float = 1.5) -> float | None:
    is_win = platform.system().lower().startswith("win")
    cmd = ["ping", "-n", "1", "-w", str(int(timeout * 1000)), ip_s] if is_win else ["ping", "-c", "1", "-W", str(max(1, int(timeout))), ip_s]
    try:
        t0 = time.perf_counter()
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout + 1.0)
        if proc.returncode == 0:
            m = re.search(r"time[=<]\s*([\d.]+)\s*ms", proc.stdout, re.I)
            return round(float(m.group(1)), 1) if m else round((time.perf_counter() - t0) * 1000.0, 1)
    except Exception:
        pass
    # TCP fallback on 443/80/53
    for port in (443, 80, 53):
        try:
            t0 = time.perf_counter()
            with socket.create_connection((ip_s, port), timeout=timeout):
                return round((time.perf_counter() - t0) * 1000.0, 1)
        except Exception:
            continue
    return None


def run_ping_matrix(saved: dict[str, Any], topology: dict[str, Any]) -> dict[str, Any]:
    custom = ((saved or {}).get("pingMatrix") or {}).get("targets") or []
    targets: list[tuple[str, str]] = []
    seen: set[str] = set()
    for t_item in custom:
        if isinstance(t_item, dict) and t_item.get("ip"):
            ip_s = str(t_item["ip"]).strip()
            if ip_s not in seen:
                seen.add(ip_s)
                targets.append((str(t_item.get("label") or ip_s), ip_s))
    # Auto-seed from critical/router/switch nodes + 1.1.1.1 & 8.8.8.8
    for n in (topology or {}).get("nodes") or []:
        if len(targets) >= 10:
            break
        if n.get("critical") or n.get("category") in ("router", "modem", "switch"):
            ip_s = str(n.get("ip") or ((n.get("ips") or [""])[0])).strip()
            if ip_s and ip_s not in seen:
                seen.add(ip_s)
                targets.append((str(n.get("label") or n.get("name") or ip_s), ip_s))
    for lbl, ip_s in (("Cloudflare DNS", "1.1.1.1"), ("Google DNS", "8.8.8.8")):
        if ip_s not in seen and len(targets) < 12:
            seen.add(ip_s)
            targets.append((lbl, ip_s))

    rows = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=min(8, max(1, len(targets)))) as ex:
        futs = {ex.submit(_probe_target, ip_s): (lbl, ip_s) for lbl, ip_s in targets}
        for fut in concurrent.futures.as_completed(futs):
            lbl, ip_s = futs[fut]
            ms = fut.result()
            hist = _PING_HISTORY.setdefault(ip_s, [])
            hist.append(ms)
            if len(hist) > 12:
                del hist[:-12]
            ok_vals = [v for v in hist if v is not None]
            loss_pct = round(100.0 * (len(hist) - len(ok_vals)) / max(1, len(hist)), 1)
            avg_ms = round(sum(ok_vals) / len(ok_vals), 1) if ok_vals else None
            jitter = round(sum(abs(ok_vals[i] - ok_vals[i - 1]) for i in range(1, len(ok_vals))) / max(1, len(ok_vals) - 1), 1) if len(ok_vals) >= 2 else 0.0
            rows.append({
                "label": lbl,
                "ip": ip_s,
                "ms": ms,
                "avgMs": avg_ms,
                "jitterMs": jitter,
                "lossPct": loss_pct,
                "history": list(hist),
            })
    rows.sort(key=lambda r: (r["ms"] is None, r["label"].lower()))
    return {"ok": True, "targets": rows, "ts": datetime.datetime.now(datetime.timezone.utc).strftime("%H:%M:%S")}


# ── 5. Visual Network Change Feed ("What Changed?") ──────────────────────────

def build_network_change_feed(data_dir: pathlib.Path, days: int = 30, query: str = "") -> dict[str, Any]:
    cutoff = time.time() - max(1, int(days or 30)) * 86400
    q = str(query or "").strip().lower()
    events: list[dict[str, Any]] = []

    # 1. topology-changes.json / history.json
    for fname in ("topology-changes.json", "history.json"):
        p = data_dir / fname
        if not p.is_file():
            continue
        try:
            raw = json.loads(p.read_text(encoding="utf-8"))
        except Exception:
            continue
        items = raw if isinstance(raw, list) else (raw.get("events") or raw.get("changes") or [])
        for it in items:
            if not isinstance(it, dict):
                continue
            ts_val = it.get("ts") or it.get("timestamp") or ""
            ts_num = float(ts_val) if isinstance(ts_val, (int, float)) else 0.0
            if ts_num and ts_num < cutoff:
                continue
            msg = str(it.get("message") or it.get("summary") or it.get("detail") or it.get("event") or "").strip()
            kind = str(it.get("type") or it.get("kind") or it.get("action") or "change").strip()
            node_id = str(it.get("nodeId") or it.get("id") or "").strip()
            label = str(it.get("label") or it.get("device") or it.get("name") or "").strip()
            if not msg and not label:
                continue
            hay = f"{kind} {label} {msg}".lower()
            if q and q not in hay:
                continue
            ts_str = (
                datetime.datetime.fromtimestamp(ts_num, tz=datetime.timezone.utc).strftime("%Y-%m-%d %H:%M")
                if ts_num else str(ts_val)[:19]
            )
            events.append({
                "ts": ts_str,
                "kind": kind,
                "nodeId": node_id,
                "label": label,
                "message": msg or kind,
            })

    events.sort(key=lambda e: e.get("ts") or "", reverse=True)
    return {"ok": True, "total": len(events), "events": events[:200]}
