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

from lannoc_common import first_node_ip, now_iso as _now_iso, read_json as _read_json, write_json as _write_json

# ---------------------------------------------------------------------------
# 1. WireGuard & Tailscale VPN Overlay
# ---------------------------------------------------------------------------
# One VPN peer lookup for every card: modules/integrations/lannoc_vpn_peers.py
from lannoc_vpn_peers import (  # noqa: E402,F401  (re-exported for lannoc_core_features)
    discover_tailscale_peers,
    discover_wireguard_peers,
    get_vpn_overlay,
    parse_wg_dump as _parse_wg_dump,
)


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
    """Old interface to the one NetFlow collector in modules/map/lannoc_netflow.py (kept for old imports)."""

    def status(self) -> dict[str, Any]:
        return self.get_top_talkers({}, window_sec=300)["collector"]

    def start(self, port: int = 2055) -> dict[str, Any]:
        import lannoc_netflow
        res = lannoc_netflow.start(netflow_port=int(port))
        return {"ok": True, "running": True, "port": res["netflowPort"]} if res["ok"] else {"ok": False, "error": res["error"]}

    def stop(self) -> None:
        import lannoc_netflow
        lannoc_netflow.stop()

    def get_top_talkers(self, topo: dict[str, Any], window_sec: int = 300) -> dict[str, Any]:
        import lannoc_netflow
        return lannoc_netflow.per_ip_view(topo, window_sec=window_sec)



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
                "ip": first_node_ip(n),
                "ports": sorted(ports),
            }
    return out


def save_port_baseline(data_dir: Path, topology: dict[str, Any]) -> dict[str, Any]:
    snap = {
        "savedAt": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "devices": _extract_node_ports(topology),
    }
    with _port_lock:
        _write_json(_port_baseline_file(data_dir), snap)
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
    on_map = {str(n.get("id") or "") for n in topology.get("nodes") or [] if isinstance(n, dict)}
    for nid in [*current, *(k for k in base_devs if k not in current)]:  # the latter: every port closed, or no longer on the map
        cur = current.get(nid) or {**base_devs[nid], "ports": []}
        cur_set = set(cur["ports"])
        prev_set = set((base_devs.get(nid) or {}).get("ports") or [])
        added = sorted(cur_set - prev_set)
        removed = sorted(prev_set - cur_set)
        if added or removed:
            changes.append({
                "nodeId": nid,
                "label": cur.get("label") or nid,
                "ip": cur.get("ip") or "",
                "state": "new" if nid not in base_devs else "" if nid in on_map else "gone",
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


# ── Routes (/api/v29/port-baseline: open-port baseline and diff) ──

def _route_port_baseline_get(req: Any) -> None:
    req.send(200, compute_port_diff(req.data_dir, req.topology()))


def _route_port_baseline_post(req: Any) -> None:
    req.send(200, {"ok": True, "baseline": save_port_baseline(req.data_dir, req.topology())})



# ── Routes (/api/v25/isp-sla: ISP plan SLA from the uptime history) ──

def _route_isp_sla_get(req: Any) -> None:
    req.send(200, compute_isp_sla(req.settings(), req.service("history_payload")))


def _route_isp_sla_config(req: Any) -> None:
    body = req.body(allow_empty=True)

    def mutate(saved: dict) -> dict:
        saved["ispSla"] = {
            "ispName": str(body.get("ispName") or "ISP").strip()[:80],
            "planDownMbps": max(1.0, float(body.get("planDownMbps") or 1000)),
            "planUpMbps": max(1.0, float(body.get("planUpMbps") or 100)),
            "slaTargetPct": min(100.0, max(50.0, float(body.get("slaTargetPct") or 99.5))),
        }
        return saved
    saved = req.update_settings(mutate)
    req.send(200, compute_isp_sla(saved, req.service("history_payload")))


def _route_vlan_audit(req: Any) -> None:
    topo = req.topology()
    req.send(200, compute_vlan_and_nat_audit(topo, (topo.get("meta") or {}).get("router")))


ROUTES = [
    ("GET",  "/api/v29/port-baseline",  _route_port_baseline_get,   None),
    ("POST", "/api/v29/port-baseline",  _route_port_baseline_post,  None),
    ("GET",  "/api/v25/isp-sla",         _route_isp_sla_get,         None),
    ("POST", "/api/v25/isp-sla/config",  _route_isp_sla_config,      None),
    ("GET", "/api/v25/vlan-audit", _route_vlan_audit, None),
]
