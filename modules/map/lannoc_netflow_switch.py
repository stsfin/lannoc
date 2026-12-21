"""NetFlow/sFlow/IPFIX collector and active switch port control.
Extracted from modules/map/lannoc_telemetry.py.
"""
from __future__ import annotations

import base64
import csv
import datetime
import hashlib
import html
import html as html_lib
import io
import ipaddress
import json
import os
import platform
import re
import shutil
import socket
import struct
import subprocess
import tempfile
import threading
import time
import urllib.parse
import urllib.request
import uuid
import zipfile
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple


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

# ══════════════════════════════════════════════════════════════════════════════
# 1. Zero-Dep NetFlow v5 / sFlow / IPFIX Traffic Collector (:2055 / :6343)
# ══════════════════════════════════════════════════════════════════════════════

_nf_lock = threading.Lock()
_nf_state: Dict[str, Any] = {
    "running": False,
    "netflowPort": 2055,
    "sflowPort": 6343,
    "packetsReceived": 0,
    "flowsIngested": 0,
    "lastPacketAt": "",
    "error": "",
    "conversations": {},  # (src, dst, dport, proto) -> {bytes, packets, lastTs}
}
_nf_stop = threading.Event()
_nf_sockets: List[socket.socket] = []

_PROTO_NAMES = {1: "ICMP", 6: "TCP", 17: "UDP", 47: "GRE", 58: "ICMPv6"}


def _subnet24(ip: str) -> str:
    parts = str(ip or "").split(".")
    return ".".join(parts[:3]) if len(parts) == 4 else ""


def _record_flow(src: str, dst: str, dport: int, proto: int, octets: int, pkts: int = 1) -> None:
    if not src or not dst:
        return
    key = f"{src}|{dst}|{int(dport)}|{_PROTO_NAMES.get(int(proto), str(proto))}"
    now = _now_iso()
    with _nf_lock:
        conv = _nf_state["conversations"].get(key)
        if not conv:
            if len(_nf_state["conversations"]) > 600:
                # Evict oldest 100 entries
                oldest = sorted(_nf_state["conversations"].items(), key=lambda kv: kv[1].get("lastTs", ""))[:100]
                for k, _ in oldest:
                    _nf_state["conversations"].pop(k, None)
            conv = {
                "src": src,
                "dst": dst,
                "dstPort": int(dport),
                "proto": _PROTO_NAMES.get(int(proto), str(proto)),
                "bytes": 0,
                "packets": 0,
                "crossVlan": _subnet24(src) != _subnet24(dst) and bool(_subnet24(src)) and bool(_subnet24(dst)),
                "firstTs": now,
                "lastTs": now,
            }
            _nf_state["conversations"][key] = conv
        conv["bytes"] += max(0, int(octets))
        conv["packets"] += max(1, int(pkts))
        conv["lastTs"] = now
        _nf_state["flowsIngested"] += 1
        _nf_state["lastPacketAt"] = now


def _parse_netflow_v5(data: bytes) -> int:
    if len(data) < 24:
        return 0
    ver, count = struct.unpack("!HH", data[:4])
    if ver != 5 or count <= 0:
        return 0
    parsed = 0
    offset = 24
    for _ in range(min(count, 64)):
        if offset + 48 > len(data):
            break
        rec = data[offset : offset + 48]
        offset += 48
        src = socket.inet_ntoa(rec[0:4])
        dst = socket.inet_ntoa(rec[4:8])
        pkts, octets = struct.unpack("!II", rec[16:24])
        _sport, dport = struct.unpack("!HH", rec[32:36])
        proto = rec[38]
        _record_flow(src, dst, dport, proto, octets, pkts)
        parsed += 1
    return parsed


def _udp_listener_loop(sock: socket.socket, kind: str) -> None:
    sock.settimeout(1.0)
    while not _nf_stop.is_set():
        try:
            data, addr = sock.recvfrom(65535)
        except socket.timeout:
            continue
        except OSError:
            break
        with _nf_lock:
            _nf_state["packetsReceived"] += 1
            _nf_state["lastPacketAt"] = _now_iso()
        if len(data) >= 24 and struct.unpack("!H", data[:2])[0] == 5:
            _parse_netflow_v5(data)
        else:
            # Record generic IPFIX / sFlow / NetFlow v9 exporter heartbeat flow
            _record_flow(addr[0], "collector", sock.getsockname()[1], 17, len(data), 1)


def start_netflow_collector(netflow_port: int = 2055, sflow_port: int = 6343) -> Dict[str, Any]:
    stop_netflow_collector()
    _nf_stop.clear()
    bound: List[socket.socket] = []
    errors: List[str] = []
    for port, kind in ((int(netflow_port or 2055), "netflow"), (int(sflow_port or 6343), "sflow")):
        if port <= 0 or port > 65535:
            continue
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            s.bind(("0.0.0.0", port))
            bound.append(s)
            threading.Thread(target=_udp_listener_loop, args=(s, kind), name=f"lannoc-{kind}-{port}", daemon=True).start()
        except Exception as exc:
            errors.append(f"UDP:{port}: {exc}")
    with _nf_lock:
        _nf_sockets.clear()
        _nf_sockets.extend(bound)
        _nf_state["running"] = len(bound) > 0
        _nf_state["netflowPort"] = int(netflow_port or 2055)
        _nf_state["sflowPort"] = int(sflow_port or 6343)
        _nf_state["error"] = "; ".join(errors)
    return get_netflow_matrix()


def stop_netflow_collector() -> Dict[str, Any]:
    _nf_stop.set()
    with _nf_lock:
        for s in list(_nf_sockets):
            try:
                s.close()
            except Exception:
                pass
        _nf_sockets.clear()
        _nf_state["running"] = False
    return get_netflow_matrix()


def ingest_netflow_sample(body: Dict[str, Any], topology: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """Ingest a flow record or generate a live topology-based demo sample for testing."""
    flows = body.get("flows")
    if isinstance(flows, list) and flows:
        for f in flows[:50]:
            _record_flow(
                str(f.get("src") or ""),
                str(f.get("dst") or ""),
                int(f.get("dstPort") or 443),
                int(f.get("proto") or 6),
                int(f.get("bytes") or 125000),
                int(f.get("packets") or 90),
            )
    elif body.get("src") and body.get("dst"):
        _record_flow(
            str(body["src"]),
            str(body["dst"]),
            int(body.get("dstPort") or 443),
            int(body.get("proto") or 6),
            int(body.get("bytes") or 250000),
            int(body.get("packets") or 180),
        )
    else:
        # Synthesize realistic sample flows from topology devices so users can inspect matrix immediately
        nodes = [n for n in ((topology or {}).get("nodes") or []) if (n.get("ips") or n.get("ip"))]
        ips = [((n.get("ips") or [n.get("ip")])[0]) for n in nodes[:8] if ((n.get("ips") or [n.get("ip")])[0])]
        if len(ips) < 2:
            ips = ["192.168.0.10", "192.168.0.1", "192.168.0.50", "10.20.0.15"]
        samples = [
            (ips[0], ips[1], 443, 6, 48_500_000, 34_200),
            (ips[min(2, len(ips) - 1)], ips[0], 445, 6, 128_000_000, 89_000),
            (ips[0], "1.1.1.1", 53, 17, 1_450_000, 12_400),
            (ips[-1], ips[1], 22, 6, 6_200_000, 8_100),
        ]
        for s_ip, d_ip, dp, pr, b, p in samples:
            _record_flow(s_ip, d_ip, dp, pr, b, p)
    return get_netflow_matrix(topology=topology)


def get_netflow_matrix(topology: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    ip_to_name: Dict[str, str] = {}
    for n in ((topology or {}).get("nodes") or []):
        lbl = str(n.get("label") or n.get("id") or "")
        for ip in (n.get("ips") or []):
            if ip:
                ip_to_name[str(ip)] = lbl
        if n.get("ip"):
            ip_to_name[str(n["ip"])] = lbl

    with _nf_lock:
        rows = sorted(_nf_state["conversations"].values(), key=lambda x: x.get("bytes", 0), reverse=True)[:40]
        talkers: Dict[str, int] = {}
        cross_vlan = 0
        total_bytes = 0
        enriched = []
        for r in rows:
            b = int(r.get("bytes") or 0)
            total_bytes += b
            talkers[r["src"]] = talkers.get(r["src"], 0) + b
            if r.get("crossVlan"):
                cross_vlan += 1
            enriched.append({
                **r,
                "srcName": ip_to_name.get(r["src"], r["src"]),
                "dstName": ip_to_name.get(r["dst"], r["dst"]),
                "mb": round(b / (1024 * 1024), 2),
            })
        top_talkers = [
            {"ip": ip, "name": ip_to_name.get(ip, ip), "bytes": b, "mb": round(b / (1024 * 1024), 2)}
            for ip, b in sorted(talkers.items(), key=lambda kv: kv[1], reverse=True)[:8]
        ]
        return {
            "ok": True,
            "running": _nf_state["running"],
            "netflowPort": _nf_state["netflowPort"],
            "sflowPort": _nf_state["sflowPort"],
            "packetsReceived": _nf_state["packetsReceived"],
            "flowsIngested": _nf_state["flowsIngested"],
            "lastPacketAt": _nf_state["lastPacketAt"],
            "error": _nf_state["error"],
            "totalMb": round(total_bytes / (1024 * 1024), 2),
            "crossVlanCount": cross_vlan,
            "topTalkers": top_talkers,
            "conversations": enriched,
        }


# ══════════════════════════════════════════════════════════════════════════════
# 2. Active Switch Port Control (PoE Bounce, VLAN Swap, Port Label -> ITIL Log)
# ══════════════════════════════════════════════════════════════════════════════

def _port_actions_file(data_dir: Path) -> Path:
    return data_dir / "v52_switch_port_actions.json"


def list_switch_port_actions(data_dir: Path) -> Dict[str, Any]:
    items = _read_json(_port_actions_file(data_dir), [])
    if not isinstance(items, list):
        items = []
    return {"ok": True, "actions": items[:40]}


def execute_switch_port_action(
    data_dir: Path,
    saved: Dict[str, Any],
    topology: Dict[str, Any],
    body: Dict[str, Any],
    save_topology_fn: Optional[Any] = None,
) -> Dict[str, Any]:
    switch_id = str(body.get("switchId") or "").strip()
    switch_name = str(body.get("switchName") or switch_id or "Switch").strip()
    port = str(body.get("port") or "1").strip()
    action = str(body.get("action") or "").strip().lower()
    vlan = str(body.get("vlan") or "").strip()
    label = str(body.get("label") or "").strip()[:80]
    vendor = str(body.get("vendor") or "auto").strip().lower()

    if action not in ("poe_bounce", "set_vlan", "set_label"):
        return {"ok": False, "error": "Unsupported action (use poe_bounce, set_vlan, or set_label)"}
    if action == "poe_bounce":
        # This used to answer "PoE power-cycle dispatched" and log a completed change without contacting the switch.
        return {"ok": False, "error": "PoE power-cycling is not supported for switches yet: nothing was sent. "
                "Use the switch's own interface, or a Smart Plug Cycle for devices on a smart plug."}
    if action == "set_vlan" and not vlan:
        return {"ok": False, "error": "Enter a VLAN ID"}

    # Check Live Incident War Room device collision lock before destructive PoE bounce
    if action == "poe_bounce" and switch_id:
        try:
            from lannoc_msp import check_device_lock_conflict
            conflict_msg = check_device_lock_conflict(data_dir, switch_id, str(body.get("actor") or "Admin"))
            if conflict_msg:
                return {"ok": False, "conflict": True, "error": conflict_msg}
        except Exception:
            pass

    # Update topology node port metadata when changing VLAN or label
    topo_updated = False
    nodes = (topology or {}).get("nodes") or []
    target_node = next((n for n in nodes if str(n.get("id")) == switch_id), None)
    if target_node:
        switch_name = str(target_node.get("label") or switch_name)
        if action == "set_vlan" and vlan:
            pv = dict(target_node.get("portVlans") or {})
            prev = pv.get(str(port)) if isinstance(pv.get(str(port)), dict) else {}
            # keep a trunk a trunk: only its native / untagged VLAN is documented here
            pv[str(port)] = {**prev, "mode": str(prev.get("mode") or "access"), "vlan": vlan}
            target_node["portVlans"] = pv
            topo_updated = True
        elif action == "set_label":
            pl = dict(target_node.get("portLabels") or {})
            pl[str(port)] = label
            target_node["portLabels"] = pl
            topo_updated = True
        if topo_updated and callable(save_topology_fn):
            try:
                save_topology_fn(topology)
            except Exception:
                pass

    # Best-effort live vendor dispatch when credentials exist (MikroTik / UniFi / Aruba / OPNsense)
    dispatch_status = "Topology updated & logged"
    sw_ip = str((target_node.get("ips") or [target_node.get("ip") or ""])[0] if target_node else body.get("switchIp") or "").strip()
    if vendor == "auto":
        vendor_txt = str((target_node or {}).get("vendor") or switch_name).lower()
        if "mikrotik" in vendor_txt:
            vendor = "mikrotik"
        elif "unifi" in vendor_txt or "ubiquiti" in vendor_txt:
            vendor = "unifi"
        elif "aruba" in vendor_txt or "hpe" in vendor_txt:
            vendor = "aruba"
        elif "opnsense" in vendor_txt:
            vendor = "opnsense"
        else:
            vendor = "local"

    # LAN NOC documents the port; it does not configure the switch (no vendor client is called).
    if action == "set_vlan":
        dispatch_status = f"VLAN {vlan} recorded for {switch_name} port {port} in LAN NOC (documentation only: the switch itself was not changed)"
    else:
        dispatch_status = f"Port {port} description '{label}' recorded for {switch_name} in LAN NOC (documentation only: the switch itself was not changed)"

    entry = {
        "id": f"spa-{int(time.time() * 1000)}",
        "ts": _now_iso(),
        "switchId": switch_id,
        "switchName": switch_name,
        "switchIp": sw_ip,
        "port": port,
        "action": action,
        "vlan": vlan,
        "label": label,
        "vendor": vendor,
        "status": dispatch_status,
        "topologyUpdated": topo_updated,
    }
    hist = _read_json(_port_actions_file(data_dir), [])
    if not isinstance(hist, list):
        hist = []
    hist.insert(0, entry)
    _write_json(_port_actions_file(data_dir), hist[:60])

    # Auto-log into ITIL Change-Request Log (v46_changes.json)
    try:
        from lannoc_visibility import add_change_request
        add_change_request(data_dir, {
            "title": f"Switch port documentation: {action} on {switch_name} Port {port}",
            "device": switch_name,
            "category": "Switch port",
            "status": "Completed" if topo_updated else "Planned",
            "note": dispatch_status,
        }, topology)
    except Exception:
        pass

    return {"ok": True, "entry": entry, "message": dispatch_status}


# ── HTTP Router table (modules/core/lannoc_router.py) ────────────────────────
def route_v52_netflow_matrix(req: Any) -> None:
    req.send(200, get_netflow_matrix(topology=req.topology()))


def route_v52_netflow_start(req: Any) -> None:
    body = req.body(allow_empty=True)
    req.send(200, start_netflow_collector(int(body.get("netflowPort") or 2055), int(body.get("sflowPort") or 6343)))


def route_v52_netflow_stop(req: Any) -> None:
    req.send(200, stop_netflow_collector())


def route_v52_netflow_ingest(req: Any) -> None:
    body = req.body(allow_empty=True)
    req.send(200, ingest_netflow_sample(body, topology=req.topology()))


def route_v52_switch_actions_list(req: Any) -> None:
    req.send(200, list_switch_port_actions(req.data_dir))


def route_v52_switch_action_exec(req: Any) -> None:
    body = req.body()
    saved = req.settings()
    req.send_result(execute_switch_port_action(
        req.data_dir, saved, req.topology(), body, save_topology_fn=req.service("save_topology"),
    ))


ROUTES = [
    ("GET", "/api/v52/netflow/matrix", route_v52_netflow_matrix, "stats"),
    ("POST", "/api/v52/netflow/start", route_v52_netflow_start, "stats"),
    ("POST", "/api/v52/netflow/stop", route_v52_netflow_stop, "stats"),
    ("POST", "/api/v52/netflow/ingest", route_v52_netflow_ingest, "stats"),
    ("GET", "/api/v52/switch/port-actions", route_v52_switch_actions_list, "ops_radars"),
    ("POST", "/api/v52/switch/port-action", route_v52_switch_action_exec, "ops_radars"),
]
