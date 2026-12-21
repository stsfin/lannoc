"""VPN overlay (WireGuard/Tailscale), ISP SLA, VLAN/NAT audit, NetFlow v5 collector, and port baselines.
Extracted from modules/core/lannoc_core_features.py.
"""
from __future__ import annotations

import base64
import collections
import concurrent.futures
import datetime
import http.client
import json
import os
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
from pathlib import Path
from typing import Any, Callable

from lannoc_common import now_iso as _now_iso, read_json as _read_json, write_json as _write_json

# ---------------------------------------------------------------------------
# 1. WireGuard & Tailscale VPN Overlay
# ---------------------------------------------------------------------------
def _parse_wg_dump(raw: str) -> list[dict[str, Any]]:
    peers: list[dict[str, Any]] = []
    now = int(time.time())
    for line in raw.splitlines():
        parts = line.strip().split("\t")
        # `wg show all dump`: interface, pubkey, psk, endpoint, allowed-ips, latest-handshake, rx, tx, keepalive
        if len(parts) >= 9:
            iface, pub, _psk, endpoint, allowed_ips, hs_raw, rx_raw, tx_raw, keepalive = parts[:9]
            hs = int(hs_raw) if hs_raw.isdigit() else 0
            age = (now - hs) if hs > 0 else None
            peers.append({
                "kind": "wireguard",
                "interface": iface,
                "name": f"{iface}:{pub[:8]}",
                "publicKey": pub[:12] + "…",
                "endpoint": "" if endpoint == "(none)" else endpoint,
                "allowedIps": allowed_ips,
                "handshakeAgeSec": age,
                "online": age is not None and age < 210,
                "rxBytes": int(rx_raw) if rx_raw.isdigit() else 0,
                "txBytes": int(tx_raw) if tx_raw.isdigit() else 0,
                "keepalive": keepalive,
            })
    return peers


def discover_wireguard_peers() -> dict[str, Any]:
    """Discover local WireGuard peers via `wg show all dump` (if installed)."""
    try:
        proc = subprocess.run(
            ["wg", "show", "all", "dump"],
            capture_output=True,
            text=True,
            timeout=3,
            check=False,
        )
        if proc.returncode == 0 and proc.stdout.strip():
            peers = _parse_wg_dump(proc.stdout)
            return {
                "ok": True,
                "source": "wg-cli",
                "peers": peers,
                "online": sum(1 for p in peers if p["online"]),
                "total": len(peers),
            }
        return {"ok": False, "peers": [], "online": 0, "total": 0, "error": (proc.stderr or "No WireGuard interfaces").strip()}
    except FileNotFoundError:
        return {"ok": False, "peers": [], "online": 0, "total": 0, "error": "wg CLI not installed"}
    except Exception as exc:
        return {"ok": False, "peers": [], "online": 0, "total": 0, "error": str(exc)}


def discover_tailscale_peers(cfg: dict[str, Any] | None = None) -> dict[str, Any]:
    """Discover Tailscale tailnet peers via Tailscale Cloud API v2 or local `tailscale status --json`."""
    cfg = cfg or {}
    api_key = str(cfg.get("tailscaleApiKey") or "").strip()
    tailnet = str(cfg.get("tailscaleTailnet") or "-").strip() or "-"

    # Prefer Tailscale API v2 when configured
    if api_key:
        url = f"https://api.tailscale.com/api/v2/tailnet/{tailnet}/devices"
        req = urllib.request.Request(
            url,
            headers={
                "Authorization": f"Bearer {api_key}",
                "Accept": "application/json",
                "User-Agent": "LAN-NOC/2.5",
            },
        )
        try:
            with urllib.request.urlopen(req, timeout=6) as resp:
                data = json.loads(resp.read().decode("utf-8", errors="replace"))
            devices = data.get("devices") if isinstance(data, dict) else []
            peers: list[dict[str, Any]] = []
            now_dt = datetime.datetime.now(datetime.timezone.utc)
            for d in devices or []:
                last_seen = str(d.get("lastSeen") or "")
                online = False
                if last_seen:
                    try:
                        ls_dt = datetime.datetime.fromisoformat(last_seen.replace("Z", "+00:00"))
                        online = (now_dt - ls_dt).total_seconds() < 300
                    except Exception:
                        pass
                addrs = d.get("addresses") or []
                peers.append({
                    "kind": "tailscale",
                    "name": str(d.get("hostname") or d.get("name") or "tailscale-node"),
                    "ip": str(addrs[0]) if addrs else "",
                    "os": str(d.get("os") or ""),
                    "online": online,
                    "lastSeen": last_seen,
                    "rxBytes": 0,
                    "txBytes": 0,
                    "endpoint": str(d.get("clientVersion") or ""),
                })
            return {
                "ok": True,
                "source": "tailscale-api",
                "peers": peers,
                "online": sum(1 for p in peers if p["online"]),
                "total": len(peers),
            }
        except Exception as exc:
            return {"ok": False, "peers": [], "online": 0, "total": 0, "error": f"Tailscale API: {exc}"}

    # Fallback: local `tailscale status --json`
    try:
        proc = subprocess.run(
            ["tailscale", "status", "--json"],
            capture_output=True,
            text=True,
            timeout=4,
            check=False,
        )
        if proc.returncode == 0 and proc.stdout.strip():
            raw = json.loads(proc.stdout)
            peer_map = raw.get("Peer") or {}
            peers = []
            for _k, p in peer_map.items():
                if not isinstance(p, dict):
                    continue
                ips = p.get("TailscaleIPs") or []
                peers.append({
                    "kind": "tailscale",
                    "name": str(p.get("HostName") or p.get("DNSName") or "peer").rstrip("."),
                    "ip": str(ips[0]) if ips else "",
                    "os": str(p.get("OS") or ""),
                    "online": bool(p.get("Online")),
                    "lastSeen": str(p.get("LastSeen") or ""),
                    "rxBytes": int(p.get("RxBytes") or 0),
                    "txBytes": int(p.get("TxBytes") or 0),
                    "endpoint": str(p.get("CurAddr") or p.get("Relay") or ""),
                })
            return {
                "ok": True,
                "source": "tailscale-cli",
                "peers": peers,
                "online": sum(1 for p in peers if p["online"]),
                "total": len(peers),
            }
        return {"ok": False, "peers": [], "online": 0, "total": 0, "error": (proc.stderr or "Tailscale not running").strip()}
    except FileNotFoundError:
        return {"ok": False, "peers": [], "online": 0, "total": 0, "error": "tailscale CLI not installed"}
    except Exception as exc:
        return {"ok": False, "peers": [], "online": 0, "total": 0, "error": str(exc)}


def get_vpn_overlay(settings: dict[str, Any]) -> dict[str, Any]:
    vpn_cfg = settings.get("vpnOverlay") if isinstance(settings.get("vpnOverlay"), dict) else {}
    wg = discover_wireguard_peers()
    ts = discover_tailscale_peers(vpn_cfg)
    return {
        "ok": True,
        "wireguard": wg,
        "tailscale": ts,
        "totalPeers": (wg.get("total") or 0) + (ts.get("total") or 0),
        "onlinePeers": (wg.get("online") or 0) + (ts.get("online") or 0),
        "config": {
            "tailscaleTailnet": str(vpn_cfg.get("tailscaleTailnet") or ""),
            "hasTailscaleKey": bool(str(vpn_cfg.get("tailscaleApiKey") or "").strip()),
        },
    }


# ---------------------------------------------------------------------------
# 2. ISP SLA Scorecard & Outage Log
# ---------------------------------------------------------------------------
def compute_isp_sla(settings: dict[str, Any], history_payload: dict[str, Any]) -> dict[str, Any]:
    sla_cfg = settings.get("ispSla") if isinstance(settings.get("ispSla"), dict) else {}
    isp_name = str(sla_cfg.get("ispName") or "").strip() or "ISP"
    plan_down = float(sla_cfg.get("planDownMbps") or 1000.0)
    plan_up = float(sla_cfg.get("planUpMbps") or 100.0)
    target_pct = float(sla_cfg.get("slaTargetPct") or 99.5)

    events = history_payload.get("events") if isinstance(history_payload.get("events"), list) else []
    telemetry = history_payload.get("telemetry") if isinstance(history_payload.get("telemetry"), list) else []

    # Collect WAN outage events over the last 30 days
    cutoff = datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(days=30)
    outages: list[dict[str, Any]] = []
    for ev in events:
        if not isinstance(ev, dict):
            continue
        kind = str(ev.get("kind") or "").lower()
        msg = str(ev.get("message") or "")
        if kind in ("wan_down", "wan_offline") or "wan" in kind:
            ts_str = str(ev.get("ts") or ev.get("time") or "")
            outages.append({
                "ts": ts_str,
                "kind": kind,
                "message": msg,
            })

    # Estimate WAN uptime % from telemetry samples (or 100% if no failures recorded)
    total_samples = 0
    up_samples = 0
    down_speeds: list[float] = []
    up_speeds: list[float] = []
    latencies: list[float] = []

    for pt in telemetry:
        if not isinstance(pt, dict):
            continue
        total_samples += 1
        wan_ok = pt.get("wanOnline")
        if wan_ok is not False:
            up_samples += 1
        d_mbps = pt.get("speedDownMbps") or pt.get("ispDownMbps")
        u_mbps = pt.get("speedUpMbps") or pt.get("ispUpMbps")
        lat = pt.get("wanLatencyMs") or pt.get("latencyMs")
        try:
            if d_mbps is not None and float(d_mbps) > 0:
                down_speeds.append(float(d_mbps))
        except (TypeError, ValueError):
            pass
        try:
            if u_mbps is not None and float(u_mbps) > 0:
                up_speeds.append(float(u_mbps))
        except (TypeError, ValueError):
            pass
        try:
            if lat is not None and float(lat) > 0:
                latencies.append(float(lat))
        except (TypeError, ValueError):
            pass

    if total_samples > 0:
        uptime_pct = round((up_samples / total_samples) * 100.0, 3)
    elif outages:
        # Rough fallback if only outage events exist: assume ~5 min per outage over 30d (43200 min)
        uptime_pct = round(max(0.0, 100.0 - (len(outages) * 5.0 / 43200.0) * 100.0), 3)
    else:
        uptime_pct = 100.0

    avg_down = round(sum(down_speeds) / len(down_speeds), 1) if down_speeds else None
    avg_up = round(sum(up_speeds) / len(up_speeds), 1) if up_speeds else None
    avg_lat = round(sum(latencies) / len(latencies), 1) if latencies else None
    down_pct = round((avg_down / plan_down) * 100.0, 1) if (avg_down is not None and plan_down > 0) else None
    up_pct = round((avg_up / plan_up) * 100.0, 1) if (avg_up is not None and plan_up > 0) else None
    sla_met = uptime_pct >= target_pct

    return {
        "ok": True,
        "config": {
            "ispName": isp_name,
            "planDownMbps": plan_down,
            "planUpMbps": plan_up,
            "slaTargetPct": target_pct,
        },
        "uptimePct": uptime_pct,
        "slaMet": sla_met,
        "samples": total_samples,
        "outageCount": len(outages),
        "outages": outages[-25:],
        "avgDownMbps": avg_down,
        "avgUpMbps": avg_up,
        "avgLatencyMs": avg_lat,
        "downCompliancePct": down_pct,
        "upCompliancePct": up_pct,
        "generatedAt": datetime.datetime.now().astimezone().isoformat(timespec="seconds"),
    }


# ---------------------------------------------------------------------------
# 3. VLAN Segmentation & Exposed Ports / NAT Risk Audit
# ---------------------------------------------------------------------------
RISKY_PORTS: dict[int, tuple[str, str]] = {
    23: ("Telnet (cleartext)", "high"),
    445: ("SMB file sharing", "high"),
    3389: ("RDP remote desktop", "high"),
    2375: ("Unencrypted Docker API", "high"),
    5900: ("VNC remote desktop", "high"),
    21: ("FTP (cleartext)", "medium"),
    22: ("SSH remote shell", "medium"),
    3306: ("MySQL / MariaDB", "medium"),
    5432: ("PostgreSQL", "medium"),
    6379: ("Redis", "high"),
    27017: ("MongoDB", "high"),
    80: ("HTTP (unencrypted)", "low"),
    8080: ("HTTP Proxy / Admin", "low"),
}


def compute_vlan_and_nat_audit(topo: dict[str, Any], asus_telemetry: dict[str, Any] | None = None) -> dict[str, Any]:
    nodes = topo.get("nodes") if isinstance(topo.get("nodes"), list) else []
    vlan_groups: dict[str, list[dict[str, Any]]] = {}
    exposures: list[dict[str, Any]] = []

    for n in nodes:
        if not isinstance(n, dict):
            continue
        nid = str(n.get("id") or "")
        label = str(n.get("label") or nid)
        ips = [str(x).strip() for x in (n.get("ips") or []) if str(x).strip()]
        ip = ips[0] if ips else ""
        vlan = str(n.get("vlan") or "").strip()
        if not vlan:
            if ip and "." in ip:
                vlan = ".".join(ip.split(".")[:3]) + ".0/24"
            else:
                vlan = "Untagged"
        vlan_groups.setdefault(vlan, []).append({
            "id": nid,
            "label": label,
            "ip": ip,
            "category": str(n.get("category") or "unknown"),
            "online": n.get("online") is not False,
        })

        # Check open ports on each device for high/medium risk services
        for raw_p in (n.get("ports") or []):
            try:
                p = int(raw_p.get("port") if isinstance(raw_p, dict) else raw_p)
            except (TypeError, ValueError):
                continue
            if p in RISKY_PORTS:
                desc, risk = RISKY_PORTS[p]
                exposures.append({
                    "source": "lan-port",
                    "device": label,
                    "ip": ip,
                    "port": p,
                    "service": desc,
                    "risk": risk,
                })

    # Include router port-forwards if available in telemetry
    pf_list = []
    if isinstance(asus_telemetry, dict):
        pf_list = asus_telemetry.get("portForwards") or asus_telemetry.get("vts_rulelist") or []
    if isinstance(pf_list, list):
        for pf in pf_list:
            if not isinstance(pf, dict):
                continue
            # ASUS rules carry extPort as text ("443", "8000:8010"); take the first port of a range.
            ext_raw = str(pf.get("extPort") or pf.get("port") or "").strip()
            ext_digits = re.match(r"\d+", ext_raw)
            ext_p = int(ext_digits.group(0)) if ext_digits else 0
            int_ip = str(pf.get("intIp") or pf.get("ip") or pf.get("targetIp") or "")
            name = str(pf.get("name") or pf.get("desc") or f"NAT :{ext_p}")
            risk = RISKY_PORTS.get(ext_p, ("NAT Forward", "medium"))[1]
            exposures.append({
                "source": "nat-forward",
                "device": name,
                "ip": int_ip,
                "port": ext_p,
                "service": f"WAN NAT → :{ext_p}",
                "risk": "high" if risk == "high" else "medium",
            })

    risk_rank = {"high": 0, "medium": 1, "low": 2}
    exposures.sort(key=lambda x: (risk_rank.get(x["risk"], 3), x["port"]))

    vlans = [
        {
            "name": k,
            "count": len(v),
            "online": sum(1 for d in v if d["online"]),
            "devices": v[:50],
        }
        for k, v in sorted(vlan_groups.items(), key=lambda kv: (-len(kv[1]), kv[0]))
    ]
    return {
        "ok": True,
        "vlans": vlans,
        "exposures": exposures[:80],
        "highRiskCount": sum(1 for e in exposures if e["risk"] == "high"),
        "mediumRiskCount": sum(1 for e in exposures if e["risk"] == "medium"),
    }


# ---------------------------------------------------------------------------
# 4. Live Top Talkers (Zero-Dependency UDP NetFlow v5 Collector)
# ---------------------------------------------------------------------------
class NetFlowCollector:
    """Lightweight UDP NetFlow v5 receiver tracking per-IP bytes & flows over a rolling 5m window."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._sock: socket.socket | None = None
        self._thread: threading.Thread | None = None
        self._stop = threading.Event()
        self._port = 2055
        self._running = False
        self._error = ""
        # ip -> list of (ts, rx_bytes, tx_bytes, packets)
        self._samples: dict[str, list[tuple[float, int, int, int]]] = {}
        self._total_packets = 0

    def status(self) -> dict[str, Any]:
        with self._lock:
            return {
                "running": self._running,
                "port": self._port,
                "totalPackets": self._total_packets,
                "error": self._error,
            }

    def start(self, port: int = 2055) -> dict[str, Any]:
        with self._lock:
            if self._running and self._port == port:
                return {"ok": True, "running": True, "port": self._port}
        self.stop()
        try:
            sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            sock.settimeout(1.0)
            sock.bind(("0.0.0.0", int(port)))
        except Exception as exc:
            with self._lock:
                self._error = str(exc)
                self._running = False
            return {"ok": False, "error": str(exc)}

        with self._lock:
            self._sock = sock
            self._port = int(port)
            self._error = ""
            self._stop.clear()
            self._running = True
            self._thread = threading.Thread(target=self._loop, name="lanmap-netflow", daemon=True)
            self._thread.start()
        return {"ok": True, "running": True, "port": self._port}

    def stop(self) -> None:
        self._stop.set()
        with self._lock:
            sock = self._sock
            self._sock = None
            self._running = False
        if sock is not None:
            try:
                sock.close()
            except Exception:
                pass

    def _loop(self) -> None:
        while not self._stop.is_set():
            sock = self._sock
            if sock is None:
                break
            try:
                data, _addr = sock.recvfrom(65535)
            except socket.timeout:
                continue
            except OSError:
                break
            if len(data) < 24:
                continue
            version, count = struct.unpack("!HH", data[:4])
            if version != 5 or count <= 0:
                continue
            now = time.time()
            offset = 24
            parsed: list[tuple[str, str, int, int]] = []
            for _ in range(min(count, 60)):
                if offset + 48 > len(data):
                    break
                rec = data[offset:offset + 48]
                offset += 48
                src_ip = socket.inet_ntoa(rec[0:4])
                dst_ip = socket.inet_ntoa(rec[4:8])
                d_pkts, d_octets = struct.unpack("!II", rec[16:24])
                parsed.append((src_ip, dst_ip, d_pkts, d_octets))
            if parsed:
                with self._lock:
                    self._total_packets += 1
                    for src_ip, dst_ip, pkts, octets in parsed:
                        self._samples.setdefault(src_ip, []).append((now, 0, octets, pkts))
                        self._samples.setdefault(dst_ip, []).append((now, octets, 0, pkts))

    def get_top_talkers(self, topo: dict[str, Any], window_sec: int = 300) -> dict[str, Any]:
        now = time.time()
        cutoff = now - window_sec
        label_by_ip: dict[str, str] = {}
        for n in (topo.get("nodes") or []):
            if isinstance(n, dict):
                lbl = str(n.get("label") or n.get("id") or "")
                for ip in (n.get("ips") or []):
                    label_by_ip[str(ip).strip()] = lbl

        rows: list[dict[str, Any]] = []
        with self._lock:
            for ip in list(self._samples.keys()):
                pts = [p for p in self._samples[ip] if p[0] >= cutoff]
                if not pts:
                    del self._samples[ip]
                    continue
                self._samples[ip] = pts
                rx = sum(p[1] for p in pts)
                tx = sum(p[2] for p in pts)
                pkts = sum(p[3] for p in pts)
                rows.append({
                    "ip": ip,
                    "label": label_by_ip.get(ip, ip),
                    "rxBytes": rx,
                    "txBytes": tx,
                    "totalBytes": rx + tx,
                    "packets": pkts,
                    "kbps": round(((rx + tx) * 8.0) / max(1, window_sec) / 1000.0, 1),
                })

        rows.sort(key=lambda r: r["totalBytes"], reverse=True)
        return {
            "ok": True,
            "collector": self.status(),
            "windowSec": window_sec,
            "talkers": rows[:20],
        }



# ---------------------------------------------------------------------------

_port_lock = threading.Lock()


def _port_baseline_file(data_dir: Path) -> Path:
    return data_dir / "port_baseline.json"


def _extract_node_ports(topology: dict[str, Any]) -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    for n in (topology.get("nodes") or []):
        if not isinstance(n, dict):
            continue
        nid = str(n.get("id") or "")
        if not nid:
            continue
        ports: set[int] = set()
        for p in (n.get("ports") or []):
            try:
                pv = int(p.get("port") if isinstance(p, dict) else p)
                if 1 <= pv <= 65535:
                    ports.add(pv)
            except (TypeError, ValueError):
                pass
        for s in (n.get("services") or []):
            if isinstance(s, dict) and s.get("port"):
                try:
                    pv = int(s["port"])
                    if 1 <= pv <= 65535:
                        ports.add(pv)
                except (TypeError, ValueError):
                    pass
        if ports:
            out[nid] = {
                "label": str(n.get("label") or nid),
                "ip": str((n.get("ips") or [n.get("ip") or ""])[0] or ""),
                "ports": sorted(ports),
            }
    return out


def save_port_baseline(data_dir: Path, topology: dict[str, Any]) -> dict[str, Any]:
    snap = {
        "savedAt": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "devices": _extract_node_ports(topology),
    }
    with _port_lock:
        _port_baseline_file(data_dir).write_text(json.dumps(snap, indent=2), encoding="utf-8")
    return snap


def compute_port_diff(data_dir: Path, topology: dict[str, Any]) -> dict[str, Any]:
    current = _extract_node_ports(topology)
    with _port_lock:
        fp = _port_baseline_file(data_dir)
        baseline = None
        if fp.is_file():
            try:
                baseline = json.loads(fp.read_text(encoding="utf-8-sig"))
            except Exception:
                baseline = None

    if not isinstance(baseline, dict) or not isinstance(baseline.get("devices"), dict):
        return {
            "ok": True,
            "hasBaseline": False,
            "savedAt": "",
            "trackedDevices": len(current),
            "changes": [],
        }

    base_devs = baseline["devices"]
    changes: list[dict[str, Any]] = []
    for nid, cur in current.items():
        cur_set = set(cur["ports"])
        prev_set = set((base_devs.get(nid) or {}).get("ports") or [])
        added = sorted(cur_set - prev_set)
        removed = sorted(prev_set - cur_set)
        if added or removed:
            changes.append({
                "nodeId": nid,
                "label": cur["label"],
                "ip": cur["ip"],
                "addedPorts": added,
                "removedPorts": removed,
            })

    return {
        "ok": True,
        "hasBaseline": True,
        "savedAt": str(baseline.get("savedAt") or ""),
        "trackedDevices": len(current),
        "changes": changes,
    }


# ---------------------------------------------------------------------------
