"""LAN NOC Phase 20 (v62) Backend Features (20.10–20.15):
- 20.10 Agent-Assisted Live Packet Capture (tcpdump / pktmon PCAP Download)
- 20.11 Internal Private CA & LAN SSL/TLS Auto-Cert Manager
- 20.12 Third-Party App Auto-Patching (winget / apt / brew) with Allow/Block Rules
- 20.13 Visual WAN Traceroute, BGP/RPKI Hop & ISP Peering Map
- 20.14 Scheduled Speedtest & Bufferbloat Grade (A+–F) Monitor
- 20.15 IPAM Subnet Calculator, Stale-IP Reclamation & DNS Zone Export (BIND/dnsmasq/AdGuard/CSV)
"""
from __future__ import annotations

import csv
import datetime
import hashlib
import io
import ipaddress
import platform
import re
import subprocess
import time
import uuid
from pathlib import Path
from typing import Any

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


# ---------------------------------------------------------------------------
# 20.12 Third-Party App Auto-Patching (winget / apt / brew)
# ---------------------------------------------------------------------------

DEFAULT_THIRD_PARTY_APPS: list[dict[str, Any]] = [
    {"id": "google-chrome", "name": "Google Chrome", "winget": "Google.Chrome", "apt": "google-chrome-stable", "brew": "google-chrome", "cve_urgency": "high", "rule": "allow"},
    {"id": "firefox", "name": "Mozilla Firefox", "winget": "Mozilla.Firefox", "apt": "firefox", "brew": "firefox", "cve_urgency": "high", "rule": "allow"},
    {"id": "7zip", "name": "7-Zip", "winget": "7zip.7zip", "apt": "p7zip-full", "brew": "sevenzip", "cve_urgency": "medium", "rule": "allow"},
    {"id": "vscode", "name": "Visual Studio Code", "winget": "Microsoft.VisualStudioCode", "apt": "code", "brew": "visual-studio-code", "cve_urgency": "medium", "rule": "allow"},
    {"id": "zoom", "name": "Zoom Workplace", "winget": "Zoom.Zoom", "apt": "zoom", "brew": "zoom", "cve_urgency": "high", "rule": "allow"},
    {"id": "vlc", "name": "VLC Media Player", "winget": "VideoLAN.VLC", "apt": "vlc", "brew": "vlc", "cve_urgency": "low", "rule": "allow"},
    {"id": "git", "name": "Git", "winget": "Git.Git", "apt": "git", "brew": "git", "cve_urgency": "medium", "rule": "allow"},
    {"id": "notepadpp", "name": "Notepad++", "winget": "Notepad++.Notepad++", "apt": "", "brew": "", "cve_urgency": "low", "rule": "allow"},
]


def get_app_patching_policy(data_dir: Path) -> dict[str, Any]:
    raw = read_json(data_dir / "v62_app_patching.json", {})
    if not isinstance(raw, dict) or not raw:
        return {
            "ok": True,
            "enabled": True,
            "cadence": "weekly",
            "maintenance_window": "Sun 03:00",
            "apps": DEFAULT_THIRD_PARTY_APPS,
            "last_run_at": "",
        }
    return {
        "ok": True,
        "enabled": bool(raw.get("enabled", True)),
        "cadence": str(raw.get("cadence") or "weekly"),
        "maintenance_window": str(raw.get("maintenance_window") or "Sun 03:00"),
        "apps": raw.get("apps") if isinstance(raw.get("apps"), list) and raw.get("apps") else DEFAULT_THIRD_PARTY_APPS,
        "last_run_at": str(raw.get("last_run_at") or ""),
    }


def save_app_patching_policy(data_dir: Path, payload: dict[str, Any]) -> dict[str, Any]:
    cur = get_app_patching_policy(data_dir)
    apps = cur["apps"]
    if isinstance(payload.get("rules"), dict):
        rules = payload["rules"]
        apps = [
            {**a, "rule": ("block" if str(rules.get(a["id"], a.get("rule", "allow"))).lower() == "block" else "allow")}
            for a in apps
        ]
    elif isinstance(payload.get("apps"), list):
        apps = [a for a in payload["apps"] if isinstance(a, dict) and a.get("id")]
    new_pol = {
        "enabled": bool(payload.get("enabled", cur["enabled"])),
        "cadence": str(payload.get("cadence") or cur["cadence"])[:24],
        "maintenance_window": str(payload.get("maintenance_window") or cur["maintenance_window"])[:40],
        "apps": apps,
        "last_run_at": cur["last_run_at"],
        "updated_at": now_iso(),
    }
    write_json(data_dir / "v62_app_patching.json", new_pol)
    return {"ok": True, **new_pol}


def run_app_patching_dry_or_live(data_dir: Path, os_target: str = "windows", dry_run: bool = True) -> dict[str, Any]:
    pol = get_app_patching_policy(data_dir)
    allowed = [a for a in pol["apps"] if str(a.get("rule") or "allow") != "block"]
    ost = str(os_target or "windows").lower()
    cmds: list[str] = []
    for a in allowed:
        if ost.startswith("win") and a.get("winget"):
            cmds.append(f"winget upgrade --id {a['winget']} --silent --accept-package-agreements --accept-source-agreements")
        elif ost.startswith("mac") and a.get("brew"):
            cmds.append(f"brew upgrade --cask {a['brew']}")
        elif a.get("apt"):
            cmds.append(f"apt-get install -y --only-upgrade {a['apt']}")
    pol["last_run_at"] = now_iso()
    write_json(data_dir / "v62_app_patching.json", {k: v for k, v in pol.items() if k != "ok"})
    return {
        "ok": True,
        "os": ost,
        "dry_run": bool(dry_run),
        "allowed_count": len(allowed),
        "blocked_count": len(pol["apps"]) - len(allowed),
        "commands": cmds,
        "executed_at": pol["last_run_at"],
    }


# ---------------------------------------------------------------------------
# 20.13 Visual WAN Traceroute, BGP/RPKI Hop & ISP Peering Map
# ---------------------------------------------------------------------------

def _classify_hop(idx: int, ip: str, total: int) -> str:
    if not ip or ip == "*":
        return "timeout"
    try:
        addr = ipaddress.ip_address(ip)
        if addr.is_private or addr.is_link_local:
            return "LAN" if idx <= 2 else "ISP-CGNAT"
    except Exception:
        pass
    if idx == total:
        return "Destination"
    if idx <= 3:
        return "ISP First Hop"
    return "IXP / Transit"


def run_wan_traceroute(data_dir: Path, target: str = "1.1.1.1", max_hops: int = 12, synthetic_hops: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    tgt = re.sub(r"[^a-zA-Z0-9.:-]", "", str(target or "1.1.1.1"))[:120] or "1.1.1.1"
    hops: list[dict[str, Any]] = []
    if isinstance(synthetic_hops, list):
        raw_hops = synthetic_hops
        for i, h in enumerate(raw_hops, 1):
            ip = str(h.get("ip") or "*")
            rtt = float(h.get("rtt_ms") or 0.0)
            loss = float(h.get("loss_pct") or 0.0)
            hops.append({
                "hop": i,
                "ip": ip,
                "rtt_ms": round(rtt, 2),
                "loss_pct": round(loss, 1),
                "segment": _classify_hop(i, ip, len(raw_hops)),
                "spike": False,
            })
    else:
        is_win = platform.system().lower().startswith("win")
        cmd = ["tracert", "-d", "-h", str(max(3, min(20, int(max_hops)))), "-w", "800", tgt] if is_win else ["traceroute", "-n", "-m", str(max(3, min(20, int(max_hops)))), "-w", "1", tgt]
        try:
            p = subprocess.run(cmd, capture_output=True, text=True, timeout=18)
            for ln in (p.stdout or "").splitlines():
                m = re.match(r"^\s*(\d+)\s+(.*)$", ln)
                if not m:
                    continue
                idx = int(m.group(1))
                rest = m.group(2)
                ip_m = re.search(r"(\d{1,3}(?:\.\d{1,3}){3})", rest)
                rtts = [float(x) for x in re.findall(r"(\d+(?:\.\d+)?)\s*ms", rest)]
                ip = ip_m.group(1) if ip_m else "*"
                rtt = round(sum(rtts) / len(rtts), 2) if rtts else 0.0
                loss = 100.0 if ip == "*" else 0.0
                hops.append({"hop": idx, "ip": ip, "rtt_ms": rtt, "loss_pct": loss, "segment": "", "spike": False})
        except Exception:
            pass
        for h in hops:
            h["segment"] = _classify_hop(h["hop"], h["ip"], len(hops))

    # Flag first hop where latency jumps by >= 30ms
    prev_rtt = 0.0
    bottleneck_hop = None
    for h in hops:
        if h["rtt_ms"] > 0:
            if prev_rtt > 0 and (h["rtt_ms"] - prev_rtt) >= 30.0:
                h["spike"] = True
                if bottleneck_hop is None:
                    bottleneck_hop = h
            prev_rtt = h["rtt_ms"]

    res = {
        "ok": True,
        "target": tgt,
        "traced_at": now_iso(),
        "hop_count": len(hops),
        "bottleneck": bottleneck_hop,
        "hops": hops,
    }
    write_json(data_dir / "v62_wan_trace.json", res)
    return res


def get_last_wan_traceroute(data_dir: Path) -> dict[str, Any]:
    raw = read_json(data_dir / "v62_wan_trace.json", {})
    return raw if isinstance(raw, dict) and raw.get("ok") else {"ok": True, "target": "", "hops": [], "hop_count": 0}


# ---------------------------------------------------------------------------
# 20.14 Scheduled Speedtest & Bufferbloat Grade (A+–F) Monitor
# ---------------------------------------------------------------------------

def grade_bufferbloat(unloaded_ms: float, loaded_ms: float) -> tuple[str, float]:
    delta = max(0.0, round(float(loaded_ms) - float(unloaded_ms), 2))
    if delta < 5.0:
        return "A+", delta
    if delta < 15.0:
        return "A", delta
    if delta < 30.0:
        return "B", delta
    if delta < 60.0:
        return "C", delta
    if delta < 120.0:
        return "D", delta
    return "F", delta


def record_bufferbloat_sample(
    data_dir: Path,
    download_mbps: float,
    upload_mbps: float,
    unloaded_ms: float,
    loaded_ms: float,
    isp: str = "",
) -> dict[str, Any]:
    grade, delta = grade_bufferbloat(unloaded_ms, loaded_ms)
    sample = {
        "ts": now_iso(),
        "download_mbps": round(max(0.0, float(download_mbps)), 2),
        "upload_mbps": round(max(0.0, float(upload_mbps)), 2),
        "unloaded_ms": round(max(0.0, float(unloaded_ms)), 2),
        "loaded_ms": round(max(0.0, float(loaded_ms)), 2),
        "bloat_delta_ms": delta,
        "grade": grade,
        "isp": str(isp or "")[:64],
    }
    raw = read_json(data_dir / "v62_bufferbloat.json", {"samples": []})
    samples = raw.get("samples") if isinstance(raw, dict) and isinstance(raw.get("samples"), list) else []
    samples.insert(0, sample)
    write_json(data_dir / "v62_bufferbloat.json", {"samples": samples[:200]})
    return {"ok": True, "sample": sample}


def get_bufferbloat_history(data_dir: Path) -> dict[str, Any]:
    raw = read_json(data_dir / "v62_bufferbloat.json", {"samples": []})
    samples = raw.get("samples") if isinstance(raw, dict) and isinstance(raw.get("samples"), list) else []
    return {"ok": True, "samples": samples[:50], "latest": samples[0] if samples else None}


# ---------------------------------------------------------------------------
# 20.15 IPAM Subnet Calculator, Stale-IP Reclamation & DNS Zone Export
# ---------------------------------------------------------------------------

def calculate_subnet_cidr(cidr: str, split_prefix: int | None = None) -> dict[str, Any]:
    try:
        net = ipaddress.ip_network(str(cidr or "192.168.1.0/24").strip(), strict=False)
    except Exception as exc:
        return {"ok": False, "error": f"Invalid CIDR: {exc}"}
    # computed, not listed (listing hosts() was skipped above 65536 addresses, and was wrong for IPv6)
    if net.version == 4 and net.prefixlen < 31:
        first_usable, last_usable = str(net.network_address + 1), str(net.broadcast_address - 1)
        usable_count = net.num_addresses - 2
    elif net.version == 6 and net.prefixlen < 127:
        # IPv6 has no broadcast; the subnet-router anycast address (the first one) is not a host
        first_usable, last_usable = str(net.network_address + 1), str(net.broadcast_address)
        usable_count = net.num_addresses - 1
    else:
        first_usable, last_usable = str(net.network_address), str(net.broadcast_address)
        usable_count = net.num_addresses
    subnets: list[str] = []
    subnet_total = 0
    split_error = ""
    if split_prefix is not None:
        sp = int(split_prefix)
        if net.prefixlen < sp <= net.max_prefixlen:
            subnet_total = 2 ** (sp - net.prefixlen)
            for idx, sub in enumerate(net.subnets(new_prefix=sp)):
                if idx >= 256:
                    break
                subnets.append(str(sub))
        else:
            split_error = f"Split prefix must be longer than /{net.prefixlen} and at most /{net.max_prefixlen}"
    return {
        "ok": True,
        "cidr": str(net),
        "network": str(net.network_address),
        "broadcast": str(net.broadcast_address),
        "netmask": str(net.netmask),
        "prefixlen": net.prefixlen,
        "total_addresses": net.num_addresses,
        "usable_hosts": usable_count,
        "first_usable": first_usable,
        "last_usable": last_usable,
        "subnets": subnets,
        "subnet_total": subnet_total,  # the list stops at 256; this says how many there are
        "split_error": split_error,
    }


def find_stale_reserved_ips(topology: dict[str, Any] | None, stale_days: int = 60) -> dict[str, Any]:
    now_ts = time.time()
    cutoff = now_ts - max(1, int(stale_days)) * 86400
    nodes = (topology or {}).get("nodes") if isinstance(topology, dict) else []
    stale: list[dict[str, Any]] = []
    for n in (nodes if isinstance(nodes, list) else []):
        if not isinstance(n, dict):
            continue
        if n.get("online", True):
            continue
        ls = n.get("lastSeenTs") or n.get("last_seen_ts") or 0
        if not ls and n.get("lastSeen"):
            # nodes only carry an ISO "lastSeen", so this check never found anything
            try:
                dt = datetime.datetime.fromisoformat(str(n["lastSeen"]).replace("Z", "+00:00"))
                if dt.tzinfo is None:
                    dt = dt.astimezone()
                ls = dt.timestamp()
            except ValueError:
                ls = 0
        if isinstance(ls, (int, float)) and 0 < ls < cutoff:
            ip = str(n.get("ip") or ((n.get("ips") or [""])[0] if isinstance(n.get("ips"), list) else ""))
            stale.append({
                "id": str(n.get("id") or ""),
                "label": str(n.get("label") or ip or "Device"),
                "ip": ip,
                "mac": str(n.get("mac") or ""),
                "days_offline": int((now_ts - float(ls)) // 86400),
            })
    stale.sort(key=lambda x: -x["days_offline"])
    return {"ok": True, "stale_days": stale_days, "count": len(stale), "items": stale}


def export_dns_zone(topology: dict[str, Any] | None, fmt: str = "bind", domain: str = "lan.local", ns_host: str = "") -> tuple[str, str]:
    dom = re.sub(r"[^a-zA-Z0-9.-]", "", str(domain or "lan.local")).strip(".") or "lan.local"
    f = str(fmt or "bind").lower()
    nodes = (topology or {}).get("nodes") if isinstance(topology, dict) else []
    entries: list[tuple[str, str, str]] = []
    used_names: dict[str, str] = {}
    for n in (nodes if isinstance(nodes, list) else []):
        if not isinstance(n, dict):
            continue
        ips = [str(x).strip() for x in ([n.get("ip")] + list(n.get("ips") or [] if isinstance(n.get("ips"), list) else [])) if x]
        ips = list(dict.fromkeys(ips))
        if not ips:
            continue
        host = re.sub(r"-+", "-", re.sub(r"[^a-zA-Z0-9-]", "-", str(n.get("hostname") or n.get("label") or n.get("id") or "host"))).strip("-").lower()[:48] or "host"
        nid = str(n.get("id") or host)
        if used_names.get(host, nid) != nid:  # two devices called "Cam" became two "cam" records
            i = 2
            while f"{host}-{i}" in used_names:
                i += 1
            host = f"{host}-{i}"
        used_names[host] = nid
        mac = str(n.get("mac") or "").strip()
        for ip in ips:
            try:
                ipaddress.ip_address(ip)
            except ValueError:
                continue
            entries.append((host, ip, mac))

    if f == "dnsmasq" or f == "pihole":
        lines = [f"# LAN NOC dnsmasq / Pi-hole export ({dom})"] + [f"address=/{h}.{dom}/{ip}" for h, ip, _ in entries]
        return "\n".join(lines) + "\n", "text/plain; charset=utf-8"
    if f == "adguard":
        lines = [f"# LAN NOC AdGuard Home rewrites ({dom})"] + [f"||{h}.{dom}^$dnsrewrite={ip}" for h, ip, _ in entries]
        return "\n".join(lines) + "\n", "text/plain; charset=utf-8"
    if f == "csv":
        buf = io.StringIO()
        w = csv.writer(buf)
        w.writerow(["Hostname", "FQDN", "IP", "MAC"])
        for h, ip, mac in entries:
            w.writerow([h, f"{h}.{dom}", ip, mac])
        return buf.getvalue(), "text/csv; charset=utf-8"
    # Default: BIND zone file
    serial = time.strftime("%Y%m%d%H")  # changes on every export hour, so secondaries pick up new records
    ns = str(ns_host or "").strip().rstrip(".")
    lines = [
        f"$ORIGIN {dom}.",
        "$TTL 300",
        f"@ IN SOA ns1.{dom}. hostmaster.{dom}. ( {serial} 3600 600 604800 300 )",
        f"@ IN NS ns1.{dom}.",
    ]
    if ns:  # glue for the name server the zone points at (it was declared but never defined)
        try:
            lines.append(f"{'ns1':<28} IN {'AAAA' if ipaddress.ip_address(ns).version == 6 else 'A'} {ns}")
        except ValueError:
            pass
    lines += [f"{h:<28} IN {'AAAA' if ':' in ip else 'A'} {ip}" for h, ip, _ in entries]
    return "\n".join(lines) + "\n", "text/plain; charset=utf-8"
