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

import lannoc_status_history
import lannoc_wan_speedtest
from lannoc_common import first_node_ip, node_ports, number_between, to_float, now_iso as _now_iso, read_json as _read_json, write_json as _write_json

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
def compute_isp_sla(settings: dict[str, Any], history_payload: dict[str, Any], topology: dict[str, Any], data_dir: Path) -> dict[str, Any]:
    """The internet connection over the last 30 days: how long the internet device on the map was up, its outages and the
    speed tests. What was not measured is None, never a guess."""
    cfg = settings.get("ispSla") if isinstance(settings.get("ispSla"), dict) else {}
    plan_down, plan_up = to_float(cfg.get("planDownMbps")), to_float(cfg.get("planUpMbps"))
    target = to_float(cfg.get("slaTargetPct")) or 99.5
    nodes = [n for n in topology.get("nodes") or [] if isinstance(n, dict) and n.get("id")]
    lines = {}
    for category in ("wan", "modem"):  # the internet itself; without it on the map, the modem
        lines = lines or {str(n["id"]): str(n.get("label") or n["id"]) for n in nodes if str(n.get("category") or "").lower() == category}

    seen = lannoc_status_history.device_history(data_dir, 30)
    uptimes = [seen[i]["uptime_pct"] for i in lines if (seen.get(i) or {}).get("uptime_pct") is not None]
    uptime = round(sum(uptimes) / len(uptimes), 2) if uptimes else None

    since = datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(days=30)

    def recent(ts: Any) -> bool:
        try:
            at = datetime.datetime.fromisoformat(str(ts).replace("Z", "+00:00"))
        except ValueError:
            return False
        return (at if at.tzinfo else at.astimezone()) >= since

    # A router that reports its own line writes wan_down and wan_up under "wan": that is the one line on the map.
    only_line = next(iter(lines)) if len(lines) == 1 else ""
    outages, ended = [], {}
    for ev in (history_payload or {}).get("events") or []:  # newest first
        nid = str(ev.get("nodeId") or "") if isinstance(ev, dict) else ""
        nid = only_line if nid == "wan" and nid not in lines else nid
        if nid not in lines or not recent(ev.get("ts")):
            continue
        by_router = str(ev.get("kind")).startswith("wan_")
        if ev.get("kind") in ("online", "wan_up"):
            ended[(nid, by_router)] = ev["ts"]
        elif ev.get("kind") in ("offline", "wan_down"):
            outages.append({"ts": ev["ts"], "until": ended.pop((nid, by_router), ""), "label": lines[nid], "byRouter": by_router})

    def started(o: dict[str, Any]) -> float:
        return datetime.datetime.fromisoformat(str(o["ts"]).replace("Z", "+00:00")).timestamp()

    # The scan usually sees the same outage: it counts once.
    outages = [o for o in outages if not (o["byRouter"] and any(not x["byRouter"] and abs(started(x) - started(o)) <= 900 for x in outages))]
    for o in outages:
        del o["byRouter"]

    tests = [r for r in lannoc_wan_speedtest.get_status(data_dir, settings)["history"] if not r.get("error") and recent(r.get("ts"))]

    def average(key: str) -> float | None:
        vals = [v for v in (to_float(r.get(key)) for r in tests) if v]
        return round(sum(vals) / len(vals), 1) if vals else None

    down, up = average("down_mbps"), average("up_mbps")
    return {
        "ok": True,
        "config": {"ispName": str(cfg.get("ispName") or ""), "planDownMbps": plan_down, "planUpMbps": plan_up, "slaTargetPct": target},
        "hasLine": bool(lines),
        "uptimePct": uptime,
        "slaMet": None if uptime is None else uptime >= target,
        "outageCount": len(outages),
        "outages": outages[:25],
        "speedTests": len(tests),
        "avgDownMbps": down,
        "avgUpMbps": up,
        "avgLatencyMs": average("idle_ms"),
        "downCompliancePct": round(down / plan_down * 100, 1) if down and plan_down else None,
        "upCompliancePct": round(up / plan_up * 100, 1) if up and plan_up else None,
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


def _port_spans(text: Any) -> list[tuple[int, int]]:
    """The ports of a forwarding rule: "443", "8000:8010", "5000-5010" or "80,443"."""
    spans = []
    for part in str(text or "").split(","):
        nums = [int(x) for x in re.findall(r"\d+", part)[:2]]
        if nums:
            spans.append((min(nums), max(nums)))
    return spans


def compute_vlan_and_nat_audit(topo: dict[str, Any], asus_telemetry: dict[str, Any] | None = None) -> dict[str, Any]:
    nodes = topo.get("nodes") if isinstance(topo.get("nodes"), list) else []
    vlan_groups: dict[str, list[dict[str, Any]]] = {}
    exposures: list[dict[str, Any]] = []

    for n in nodes:
        if not isinstance(n, dict):
            continue
        nid = str(n.get("id") or "")
        label = str(n.get("label") or nid)
        ip = first_node_ip(n)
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
        for p in node_ports(n):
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
            ext_raw = str(pf.get("extPort") or pf.get("port") or "").strip()
            ext_digits = re.match(r"\d+", ext_raw)
            ext_p = int(ext_digits.group(0)) if ext_digits else 0
            int_ip = str(pf.get("intIp") or pf.get("ip") or pf.get("targetIp") or "")
            name = str(pf.get("name") or pf.get("desc") or f"NAT :{ext_p}")
            # What the internet reaches is the port on the device, whatever number it has outside.
            opened = [RISKY_PORTS[p] for p in RISKY_PORTS if any(lo <= p <= hi for lo, hi in _port_spans(pf.get("intPort")) or _port_spans(ext_raw))]
            dangerous = next((what for what, risk in opened if risk == "high"), "")
            exposures.append({
                "source": "nat-forward",
                "device": name,
                "ip": int_ip,
                "port": ext_p,
                "service": f"WAN NAT → :{ext_p}" + (f" · {dangerous}" if dangerous else ""),
                "risk": "high" if dangerous else "medium",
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
        ports = node_ports(n)
        if ports:
            out[nid] = {
                "label": str(n.get("label") or nid),
                "ip": first_node_ip(n),
                "ports": ports,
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
    req.send(200, compute_isp_sla(req.settings(), req.service("history_payload"), req.topology(), req.data_dir))


def _route_isp_sla_config(req: Any) -> None:
    body = req.body(allow_empty=True)

    def plan(key: str) -> float | None:
        return number_between(key, body[key], 0.1, 1_000_000) if body.get(key) not in (None, "", 0) else None
    cfg = {"ispName": str(body.get("ispName") or "").strip()[:80], "planDownMbps": plan("planDownMbps"), "planUpMbps": plan("planUpMbps"),
           "slaTargetPct": number_between("slaTargetPct", body.get("slaTargetPct") or 99.5, 50, 100)}
    req.update_settings(lambda saved: saved.update(ispSla=cfg))
    _route_isp_sla_get(req)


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
