"""Z9 Control Center Telemetry: NetFlow/sFlow/IPFIX collector, switch port control, rack environment sensors, ISP evidence pack, power bus planner, cloud backups, multi-WAN, replay clips, demo topology, packet capture, private CA, app patching, WAN traceroute, bufferbloat, IPAM calculator.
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


# ============================================================================
# LAN NOC v5.2 — Phase 11: Deep Telemetry, Active Switch Control, Physical Rack Ops & Cloud Backups
#   100% Pure Python stdlib (zero external dependencies):
#   1. Zero-Dep NetFlow v5 / sFlow / IPFIX Traffic Collector (:2055 / :6343) + Who-Talks-To-Whom Matrix
#   2. Active Switch Port Control (1-Click PoE Bounce, Access VLAN Swap & Port Label) -> ITIL Change Log
#   3. Rack Environmental & Leak Sensor Wall (Temp / Humidity / Water-Leak / Door + HA / Shelly pull)
#   4. ISP Outage & SLA Dispute Evidence Pack (WAN ping-loss, hop #1/#2, DOCSIS SNR / ONT dBm, HTML/PDF & CSV)
#   5. Dual-PSU & UPS A/B Power Bus Redundancy Planner & Failure Simulator
#   6. Automated Settings & Snapshot Backup to TrueNAS (WebDAV / SFTP / API) & Google Drive (OAuth2 v3)
# ============================================================================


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


# ══════════════════════════════════════════════════════════════════════════════
# 3. Rack Environmental & Leak Sensor Wall (Temp / Humidity / Water-Leak / Door)
# ══════════════════════════════════════════════════════════════════════════════

def _rack_env_file(data_dir: Path) -> Path:
    return data_dir / "v52_rack_env.json"


def _evaluate_sensor_status(s: Dict[str, Any]) -> str:
    stype = str(s.get("type") or "temp").lower()
    val = s.get("value")
    # Home Assistant reports binary sensors as "on"/"off": any non-empty string used to count as wet / open.
    if stype == "leak":
        return "critical" if val is True or str(val).strip().lower() in ("wet", "leak", "on", "true", "1", "detected") else "ok"
    if stype == "door":
        return "warn" if val is True or str(val).strip().lower() in ("open", "on", "true", "1") else "ok"
    try:
        num = float(val)
        hi = float(s.get("maxThreshold") or (38.0 if stype == "temp" else 75.0))
        lo = float(s.get("minThreshold") or (10.0 if stype == "temp" else 20.0))
        if num >= hi:
            return "critical"
        if num >= hi * 0.9 or num <= lo:
            return "warn"
    except Exception:
        return "unknown"
    return "ok"


def get_rack_env_sensors(data_dir: Path) -> Dict[str, Any]:
    raw = _read_json(_rack_env_file(data_dir), {})
    sensors = raw.get("sensors") if isinstance(raw, dict) else []
    if not isinstance(sensors, list):
        sensors = []
    alerts = 0
    enriched = []
    for s in sensors:
        st = _evaluate_sensor_status(s)
        if st in ("critical", "warn"):
            alerts += 1
        enriched.append({**s, "status": st})
    return {"ok": True, "sensors": enriched, "alertCount": alerts, "lastPoll": (raw or {}).get("lastPoll", "")}


def save_rack_env_sensor(data_dir: Path, body: Dict[str, Any]) -> Dict[str, Any]:
    raw = _read_json(_rack_env_file(data_dir), {"sensors": [], "lastPoll": ""})
    sensors = list(raw.get("sensors") or [])
    sid = str(body.get("id") or f"env-{int(time.time() * 1000)}").strip()
    item = {
        "id": sid,
        "name": str(body.get("name") or "Rack Sensor").strip()[:80],
        "rack": str(body.get("rack") or "Main Rack").strip()[:64],
        "type": str(body.get("type") or "temp").strip().lower(),  # temp | humidity | leak | door
        "source": str(body.get("source") or "manual").strip().lower(),  # manual | ha | shelly | snmp | mqtt
        "entityId": str(body.get("entityId") or "").strip()[:140],
        "value": body.get("value", 24.5 if str(body.get("type") or "temp").lower() == "temp" else 42),
        "unit": str(body.get("unit") or ("°C" if str(body.get("type") or "temp").lower() == "temp" else ("%" if str(body.get("type") or "").lower() == "humidity" else ""))).strip()[:8],
        "maxThreshold": body.get("maxThreshold", 38 if str(body.get("type") or "temp").lower() == "temp" else 75),
        "minThreshold": body.get("minThreshold", 10 if str(body.get("type") or "temp").lower() == "temp" else 20),
        "updatedAt": _now_iso(),
    }
    sensors = [x for x in sensors if x.get("id") != sid]
    sensors.append(item)
    raw["sensors"] = sensors[:60]
    _write_json(_rack_env_file(data_dir), raw)
    return get_rack_env_sensors(data_dir)


def delete_rack_env_sensor(data_dir: Path, sensor_id: str) -> Dict[str, Any]:
    raw = _read_json(_rack_env_file(data_dir), {"sensors": [], "lastPoll": ""})
    raw["sensors"] = [x for x in (raw.get("sensors") or []) if x.get("id") != sensor_id]
    _write_json(_rack_env_file(data_dir), raw)
    return get_rack_env_sensors(data_dir)


def poll_rack_env_sensors(data_dir: Path, saved: Dict[str, Any]) -> Dict[str, Any]:
    """Pull live environmental readings from Home Assistant (if configured) or Shelly HTTP sensors."""
    raw = _read_json(_rack_env_file(data_dir), {"sensors": [], "lastPoll": ""})
    sensors = list(raw.get("sensors") or [])
    from lannoc_core_features import ha_url_and_token
    ha_url, ha_tok = ha_url_and_token(saved or {})
    pulled = 0

    if ha_url and ha_tok:
        try:
            req = urllib.request.Request(
                f"{ha_url}/api/states",
                headers={"Authorization": f"Bearer {ha_tok}", "Content-Type": "application/json"},
            )
            import ssl as _ssl
            with urllib.request.urlopen(req, timeout=6, context=_ssl._create_unverified_context()) as resp:
                states = json.loads(resp.read().decode("utf-8", "ignore"))
            by_eid = {str(x.get("entity_id") or ""): x for x in (states if isinstance(states, list) else [])}
            for s in sensors:
                eid = str(s.get("entityId") or "").strip()
                if s.get("source") == "ha" and eid in by_eid:
                    st_val = by_eid[eid].get("state")
                    if st_val not in (None, "unknown", "unavailable"):
                        s["value"] = st_val
                        s["updatedAt"] = _now_iso()
                        pulled += 1
        except Exception:
            pass

    for s in sensors:
        if s.get("source") == "shelly" and str(s.get("entityId") or "").startswith(("http://", "https://")):
            try:
                with urllib.request.urlopen(str(s["entityId"]), timeout=4) as resp:
                    jd = json.loads(resp.read().decode("utf-8", "ignore"))
                if s.get("type") == "temp" and "tmp" in jd:
                    s["value"] = jd["tmp"].get("tC", s["value"])
                    pulled += 1
                elif s.get("type") == "humidity" and "hum" in jd:
                    s["value"] = jd["hum"].get("value", s["value"])
                    pulled += 1
                s["updatedAt"] = _now_iso()
            except Exception:
                pass

    # SNMP: entityId "snmp://community@host[:port]/1.3.6.1...[?div=10]" or "host 1.3.6.1..." (community public).
    # Offered in the form but never polled before.
    for s in sensors:
        if s.get("source") != "snmp":
            continue
        try:
            import urllib.parse as _up
            from snmp_client import snmp_get
            spec = str(s.get("entityId") or "").strip()
            if spec.startswith("snmp://"):
                u = _up.urlparse(spec)
                host, port, comm = u.hostname or "", u.port or 161, _up.unquote(u.username or "public")
                oid = u.path.strip("/")
                div = float((_up.parse_qs(u.query).get("div") or ["1"])[0] or 1)
            else:
                host, oid = (spec.split(None, 1) + [""])[:2]
                port, comm, div = 161, "public", 1.0
            got = snmp_get(host, [oid.strip()], community=comm, port=port, timeout=2.5)
            val = next(iter(got.values()), None)
            if val is not None:
                s["value"] = round(float(val) / (div or 1), 2) if str(val).lstrip("-").replace(".", "", 1).isdigit() else val
                s["updatedAt"] = _now_iso()
                pulled += 1
        except Exception:
            pass

    raw["sensors"] = sensors
    raw["lastPoll"] = _now_iso()
    _write_json(_rack_env_file(data_dir), raw)
    res = get_rack_env_sensors(data_dir)
    res["pulled"] = pulled
    return res


# ══════════════════════════════════════════════════════════════════════════════
# 4. ISP Outage & SLA Dispute Evidence Pack
# ══════════════════════════════════════════════════════════════════════════════

def _isp_sla_file(data_dir: Path) -> Path:
    return data_dir / "v52_isp_sla.json"


_DEFAULT_ISP_SLA = {
    "ispName": "Primary Fiber / Cable ISP",
    "circuitId": "",
    "contractDownMbps": 1000,
    "contractUpMbps": 500,
    "slaTargetPct": 99.9,
    "opticalDbm": "",
    "docsisSnrDb": "",
    "wanGateway": "1.1.1.1",
    "probes": [],
}


def get_isp_sla_config(data_dir: Path) -> Dict[str, Any]:
    raw = _read_json(_isp_sla_file(data_dir), {})
    cfg = dict(_DEFAULT_ISP_SLA)
    if isinstance(raw, dict):
        cfg.update(raw)
    probes = list(cfg.get("probes") or [])
    ok_cnt = sum(1 for p in probes if p.get("ok"))
    uptime_pct = round((ok_cnt / len(probes)) * 100.0, 3) if probes else 100.0
    avg_ms = round(sum(float(p.get("latencyMs") or 0) for p in probes if p.get("ok")) / max(1, ok_cnt), 1) if ok_cnt else 0.0
    return {
        "ok": True,
        "config": cfg,
        "summary": {
            "sampleCount": len(probes),
            "uptimePct": uptime_pct,
            "slaMet": uptime_pct >= float(cfg.get("slaTargetPct") or 99.9),
            "avgLatencyMs": avg_ms,
            "outageSamples": len(probes) - ok_cnt,
        },
    }


def save_isp_sla_config(data_dir: Path, body: Dict[str, Any]) -> Dict[str, Any]:
    cur = get_isp_sla_config(data_dir)["config"]
    for k in ("ispName", "circuitId", "contractDownMbps", "contractUpMbps", "slaTargetPct", "opticalDbm", "docsisSnrDb", "wanGateway"):
        if k in body:
            cur[k] = body[k]
    _write_json(_isp_sla_file(data_dir), cur)
    return get_isp_sla_config(data_dir)


def capture_isp_evidence_probe(data_dir: Path) -> Dict[str, Any]:
    cur = get_isp_sla_config(data_dir)["config"]
    target = re.sub(r"[^A-Za-z0-9.:-]", "", str(cur.get("wanGateway") or "1.1.1.1")) or "1.1.1.1"
    t0 = time.monotonic()
    ok = False
    loss_pct = 100.0
    lat_ms = 0.0
    try:
        is_win = platform.system().lower() == "windows"
        cmd = ["ping", "-n", "2", "-w", "1200", target] if is_win else ["ping", "-c", "2", "-W", "2", target]
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=6)
        out = (proc.stdout or "") + "\n" + (proc.stderr or "")
        ok = proc.returncode == 0
        m_loss = re.search(r"(\d+)%\s*(?:loss|packet loss)", out, re.I)
        if m_loss:
            loss_pct = float(m_loss.group(1))
        elif ok:
            loss_pct = 0.0
        m_avg = re.search(r"Average\s*=\s*(\d+(?:\.\d+)?)ms", out, re.I) or re.search(r"=\s*[\d.]+/([\d.]+)/", out)
        lat_ms = float(m_avg.group(1)) if m_avg else round((time.monotonic() - t0) * 1000.0 / 2.0, 1)
    except Exception:
        ok = False
    probe = {
        "ts": _now_iso(),
        "target": target,
        "ok": ok,
        "lossPct": loss_pct,
        "latencyMs": round(lat_ms, 1),
        "opticalDbm": str(cur.get("opticalDbm") or ""),
        "docsisSnrDb": str(cur.get("docsisSnrDb") or ""),
    }
    probes = list(cur.get("probes") or [])
    probes.insert(0, probe)
    cur["probes"] = probes[:200]
    _write_json(_isp_sla_file(data_dir), cur)
    res = get_isp_sla_config(data_dir)
    res["probe"] = probe
    return res


def build_isp_evidence_pack_html(data_dir: Path, saved: Optional[Dict[str, Any]] = None) -> str:
    data = get_isp_sla_config(data_dir)
    cfg = data["config"]
    summ = data["summary"]
    brand = "LAN NOC"
    try:
        from lannoc_msp import get_branding_config
        br = get_branding_config(saved or {}, data_dir)
        if br.get("enabled") and br.get("brandName"):
            brand = str(br["brandName"])
    except Exception:
        pass
    rows = "".join(
        f"<tr><td>{html_lib.escape(str(p.get('ts',''))[:19].replace('T',' '))}</td>"
        f"<td>{html_lib.escape(str(p.get('target','')))}</td>"
        f"<td style='color:{'#16a34a' if p.get('ok') else '#dc2626'};font-weight:700'>{'OK' if p.get('ok') else 'OUTAGE'}</td>"
        f"<td>{p.get('lossPct', 0)}%</td><td>{p.get('latencyMs', 0)} ms</td></tr>"
        for p in (cfg.get("probes") or [])[:50]
    ) or "<tr><td colspan='5'>No probe samples captured yet.</td></tr>"
    return f"""<!doctype html><html><head><meta charset="utf-8"><title>ISP SLA Evidence Pack — {html_lib.escape(str(cfg.get('ispName','ISP')))}</title>
<style>body{{font-family:system-ui,Segoe UI,sans-serif;max-width:920px;margin:28px auto;color:#0f172a;padding:0 16px}}
.hdr{{display:flex;justify-content:space-between;align-items:center;border-bottom:2px solid #0284c7;padding-bottom:12px;margin-bottom:18px}}
.grid{{display:grid;grid-template-columns:repeat(4,1fr);gap:10px;margin-bottom:18px}}
.box{{border:1px solid #cbd5e1;border-radius:10px;padding:10px;background:#f8fafc}}
table{{width:100%;border-collapse:collapse;font-size:13px}}th,td{{border:1px solid #e2e8f0;padding:7px 9px;text-align:left}}th{{background:#f1f5f9}}
@media print{{.no-print{{display:none}}}}</style></head><body>
<div class="hdr"><div><h1 style="margin:0;font-size:22px">ISP Outage &amp; SLA Dispute Evidence Pack</h1>
<div style="color:#475569;font-size:13px">{html_lib.escape(str(cfg.get('ispName')))} · Circuit: {html_lib.escape(str(cfg.get('circuitId') or 'N/A'))} · Generated {_now_iso()[:16]} by {html_lib.escape(brand)}</div></div>
<button class="no-print" onclick="window.print()" style="padding:8px 14px;border-radius:8px;background:#0284c7;color:#fff;border:none;font-weight:700;cursor:pointer">🖨️ Print / Save PDF</button></div>
<div class="grid">
  <div class="box"><div style="font-size:11px;color:#64748b">Observed Uptime</div><div style="font-size:22px;font-weight:800">{summ['uptimePct']}%</div><div style="font-size:11px">SLA Target: {cfg.get('slaTargetPct')}%</div></div>
  <div class="box"><div style="font-size:11px;color:#64748b">Contracted Speed</div><div style="font-size:20px;font-weight:800">{cfg.get('contractDownMbps')}/{cfg.get('contractUpMbps')} Mbps</div><div style="font-size:11px">Down / Up</div></div>
  <div class="box"><div style="font-size:11px;color:#64748b">Avg WAN Latency</div><div style="font-size:22px;font-weight:800">{summ['avgLatencyMs']} ms</div><div style="font-size:11px">Outage samples: {summ['outageSamples']}</div></div>
  <div class="box"><div style="font-size:11px;color:#64748b">Optical / DOCSIS</div><div style="font-size:16px;font-weight:800">{html_lib.escape(str(cfg.get('opticalDbm') or '—'))} dBm</div><div style="font-size:11px">SNR: {html_lib.escape(str(cfg.get('docsisSnrDb') or '—'))} dB</div></div>
</div>
<h3>Timestamped WAN Probe &amp; Outage Log</h3>
<table><thead><tr><th>Timestamp (UTC)</th><th>Target</th><th>Status</th><th>Packet Loss</th><th>Latency</th></tr></thead><tbody>{rows}</tbody></table>
</body></html>"""


def build_isp_evidence_pack_csv(data_dir: Path) -> bytes:
    cfg = get_isp_sla_config(data_dir)["config"]
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["timestamp_utc", "isp", "circuit_id", "target", "status", "loss_pct", "latency_ms", "optical_dbm", "docsis_snr_db"])
    for p in (cfg.get("probes") or []):
        w.writerow([
            p.get("ts", ""), cfg.get("ispName", ""), cfg.get("circuitId", ""),
            p.get("target", ""), "OK" if p.get("ok") else "OUTAGE",
            p.get("lossPct", 0), p.get("latencyMs", 0),
            p.get("opticalDbm", ""), p.get("docsisSnrDb", ""),
        ])
    return buf.getvalue().encode("utf-8")


# ══════════════════════════════════════════════════════════════════════════════
# 5. Dual-PSU & UPS A/B Power Bus Redundancy Planner
# ══════════════════════════════════════════════════════════════════════════════

def analyze_rack_redundancy(data_dir: Path, simulate_failure: str = "none") -> Dict[str, Any]:
    raw = _read_json(data_dir / "v24_racks.json", {})
    cabinets = raw.get("cabinets") if isinstance(raw, dict) else (raw if isinstance(raw, list) else [])
    fail = str(simulate_failure or "none").strip().lower()  # none | pdu-a | pdu-b
    results = []
    total_spofs = 0
    total_protected = 0
    total_down = 0

    for cab in (cabinets or []):
        slots = cab.get("slots") or []
        bus_a_w = 0.0
        bus_b_w = 0.0
        fail_bus_a_w = 0.0
        fail_bus_b_w = 0.0
        spofs = []
        protected = []
        down_devs = []

        for s in slots:
            w = float(s.get("watts") or 0)
            dual = bool(s.get("dualPsu", False))
            psu_a = str(s.get("psuA") or "pdu-a").lower()
            psu_b = str(s.get("psuB") or ("pdu-b" if dual else "none")).lower()
            if dual and psu_a != psu_b and psu_b in ("pdu-a", "pdu-b"):
                bus_a_w += w / 2.0
                bus_b_w += w / 2.0
                protected.append({"id": s.get("id"), "label": s.get("label"), "watts": w, "feeds": [psu_a, psu_b]})
                if fail == "pdu-a":
                    fail_bus_b_w += w
                elif fail == "pdu-b":
                    fail_bus_a_w += w
                else:
                    fail_bus_a_w += w / 2.0
                    fail_bus_b_w += w / 2.0
            else:
                if psu_a == "pdu-b":
                    bus_b_w += w
                    if fail != "pdu-b":
                        fail_bus_b_w += w
                else:
                    bus_a_w += w
                    if fail != "pdu-a":
                        fail_bus_a_w += w
                spof_item = {"id": s.get("id"), "label": s.get("label"), "watts": w, "feed": psu_a}
                spofs.append(spof_item)
                if fail in ("pdu-a", "pdu-b") and psu_a == fail:
                    down_devs.append(spof_item)

        total_spofs += len(spofs)
        total_protected += len(protected)
        total_down += len(down_devs)
        results.append({
            "cabinetId": cab.get("id"),
            "cabinetName": cab.get("name") or "Rack",
            "busAWatts": round(bus_a_w, 1),
            "busBWatts": round(bus_b_w, 1),
            "simBusAWatts": round(fail_bus_a_w, 1),
            "simBusBWatts": round(fail_bus_b_w, 1),
            "protectedCount": len(protected),
            "spofCount": len(spofs),
            "downCount": len(down_devs),
            "spofs": spofs,
            "downDevices": down_devs,
        })

    return {
        "ok": True,
        "simulateFailure": fail,
        "totalProtected": total_protected,
        "totalSpofs": total_spofs,
        "totalDown": total_down,
        "cabinets": results,
    }


# ══════════════════════════════════════════════════════════════════════════════
# 6. Automated Settings & Snapshot Backup to TrueNAS & Google Drive
# ══════════════════════════════════════════════════════════════════════════════

def _cloud_backup_file(data_dir: Path) -> Path:
    return data_dir / "v52_cloud_backup.json"


_DEFAULT_CLOUD_BACKUP = {
    "scheduleEnabled": False,
    "scheduleTime": "03:00",
    "retentionCount": 14,
    "truenasEnabled": False,
    "truenasMode": "webdav",  # webdav | sftp | api
    "truenasUrl": "",
    "truenasHost": "",
    "truenasPort": 22,
    "truenasUser": "",
    "truenasPass": "",
    "truenasApiKey": "",
    "truenasPath": "/lannoc-backups",
    "gdriveEnabled": False,
    "gdriveFolderId": "",
    "gdriveAccessToken": "",
    "gdriveClientId": "",
    "gdriveClientSecret": "",
    "gdriveRefreshToken": "",
    "lastTruenasStatus": "",
    "lastTruenasAt": "",
    "lastGdriveStatus": "",
    "lastGdriveAt": "",
    "history": [],
}


def get_cloud_backup_config(data_dir: Path) -> Dict[str, Any]:
    raw = _read_json(_cloud_backup_file(data_dir), {})
    cfg = dict(_DEFAULT_CLOUD_BACKUP)
    if isinstance(raw, dict):
        cfg.update(raw)
    return {"ok": True, "config": cfg}


def save_cloud_backup_config(data_dir: Path, body: Dict[str, Any]) -> Dict[str, Any]:
    cur = get_cloud_backup_config(data_dir)["config"]
    for k in (
        "scheduleEnabled", "scheduleTime", "retentionCount",
        "truenasEnabled", "truenasMode", "truenasUrl", "truenasHost", "truenasPort",
        "truenasUser", "truenasPass", "truenasApiKey", "truenasPath",
        "gdriveEnabled", "gdriveFolderId", "gdriveAccessToken",
        "gdriveClientId", "gdriveClientSecret", "gdriveRefreshToken",
    ):
        if k in body:
            cur[k] = body[k]
    cur["scheduleEnabled"] = bool(cur.get("scheduleEnabled", False))
    cur["truenasEnabled"] = bool(cur.get("truenasEnabled", False))
    cur["gdriveEnabled"] = bool(cur.get("gdriveEnabled", False))
    try:
        cur["retentionCount"] = max(1, min(90, int(cur.get("retentionCount") or 14)))
    except Exception:
        cur["retentionCount"] = 14
    _write_json(_cloud_backup_file(data_dir), cur)
    return get_cloud_backup_config(data_dir)


def build_backup_bundle_zip(data_dir: Path) -> Tuple[str, bytes]:
    ts = datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%d-%H%M%S")
    fname = f"lannoc-backup-{ts}.zip"
    buf = io.BytesIO()
    included: List[str] = []
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for p in sorted(data_dir.glob("*.json")):
            try:
                zf.write(p, arcname=p.name)
                included.append(p.name)
            except Exception:
                pass
        brand_dir = data_dir / "v48_branding"
        if brand_dir.exists():
            for bp in brand_dir.iterdir():
                if bp.is_file():
                    try:
                        zf.write(bp, arcname=f"v48_branding/{bp.name}")
                        included.append(f"v48_branding/{bp.name}")
                    except Exception:
                        pass
        manifest = {"createdAt": _now_iso(), "files": included, "version": "5.2"}
        zf.writestr("manifest.json", json.dumps(manifest, indent=2))
    return fname, buf.getvalue()


def _record_backup_run(data_dir: Path, target: str, ok: bool, msg: str, fname: str, size_bytes: int) -> None:
    cur = get_cloud_backup_config(data_dir)["config"]
    now = _now_iso()
    status_line = ("OK: " if ok else "ERR: ") + msg[:180]
    if target == "truenas":
        cur["lastTruenasStatus"] = status_line
        cur["lastTruenasAt"] = now
    elif target == "gdrive":
        cur["lastGdriveStatus"] = status_line
        cur["lastGdriveAt"] = now
    hist = list(cur.get("history") or [])
    hist.insert(0, {"ts": now, "target": target, "ok": ok, "file": fname, "bytes": size_bytes, "message": msg[:180]})
    cur["history"] = hist[:25]
    _write_json(_cloud_backup_file(data_dir), cur)


def run_truenas_backup(data_dir: Path) -> Dict[str, Any]:
    cfg = get_cloud_backup_config(data_dir)["config"]
    mode = str(cfg.get("truenasMode") or "webdav").strip().lower()
    fname, payload = build_backup_bundle_zip(data_dir)
    rpath = str(cfg.get("truenasPath") or "/lannoc-backups").strip().rstrip("/")

    try:
        if mode == "webdav":
            base = str(cfg.get("truenasUrl") or "").strip().rstrip("/")
            if not base:
                return {"ok": False, "error": "TrueNAS WebDAV URL is required (e.g. https://truenas.lan:8081/backups)."}
            put_url = f"{base}/{fname}"
            headers = {"Content-Type": "application/zip", "User-Agent": "LAN-NOC-Backup/5.2"}
            user = str(cfg.get("truenasUser") or "").strip()
            pw = str(cfg.get("truenasPass") or "")
            if user:
                tok = base64.b64encode(f"{user}:{pw}".encode("utf-8")).decode("ascii")
                headers["Authorization"] = f"Basic {tok}"
            req = urllib.request.Request(put_url, data=payload, headers=headers, method="PUT")
            with urllib.request.urlopen(req, timeout=20) as resp:
                msg = f"TrueNAS WebDAV uploaded {fname} ({len(payload)} B, HTTP {resp.status})"
        elif mode == "sftp":
            host = str(cfg.get("truenasHost") or "").strip()
            port = int(cfg.get("truenasPort") or 22)
            user = str(cfg.get("truenasUser") or "root").strip()
            pw = str(cfg.get("truenasPass") or "")
            if not host:
                return {"ok": False, "error": "TrueNAS SFTP host is required."}
            try:
                import paramiko  # type: ignore
                tr = paramiko.Transport((host, port))
                tr.connect(username=user, password=pw)
                sftp = paramiko.SFTPClient.from_transport(tr)
                try:
                    with sftp.file(f"{rpath}/{fname}", "wb") as rf:
                        rf.write(payload)
                finally:
                    sftp.close()
                    tr.close()
                msg = f"TrueNAS SFTP uploaded {fname} ({len(payload)} B) to {host}:{rpath}"
            except ImportError:
                scp_bin = shutil.which("scp")
                if not scp_bin:
                    return {"ok": False, "error": "SFTP requires paramiko or OpenSSH scp (or switch TrueNAS mode to WebDAV)."}
                with tempfile.NamedTemporaryFile(prefix="lannoc_tn_", suffix=".zip", delete=False) as tf:
                    tf.write(payload)
                    tmp_path = tf.name
                try:
                    dest = f"{user}@{host}:{rpath}/{fname}"
                    proc = subprocess.run([scp_bin, "-P", str(port), "-o", "BatchMode=yes", tmp_path, dest], capture_output=True, text=True, timeout=20)
                    if proc.returncode != 0:
                        raise RuntimeError((proc.stderr or proc.stdout or "scp failed").strip()[:160])
                    msg = f"TrueNAS SCP uploaded {fname} to {host}:{rpath}"
                finally:
                    try:
                        os.unlink(tmp_path)
                    except OSError:
                        pass
        else:
            # TrueNAS API / S3 HTTP endpoint
            base = str(cfg.get("truenasUrl") or "").strip().rstrip("/")
            if not base:
                return {"ok": False, "error": "TrueNAS URL is required."}
            headers = {"Content-Type": "application/zip"}
            if cfg.get("truenasApiKey"):
                headers["Authorization"] = f"Bearer {cfg['truenasApiKey']}"
            req = urllib.request.Request(f"{base}/{fname}", data=payload, headers=headers, method="PUT")
            with urllib.request.urlopen(req, timeout=20) as resp:
                msg = f"TrueNAS uploaded {fname} (HTTP {resp.status})"
        _record_backup_run(data_dir, "truenas", True, msg, fname, len(payload))
        return {"ok": True, "message": msg, "file": fname, "bytes": len(payload)}
    except Exception as exc:
        err = str(exc)[:200]
        _record_backup_run(data_dir, "truenas", False, err, fname, len(payload))
        return {"ok": False, "error": err}


def _refresh_gdrive_token(cfg: Dict[str, Any]) -> str:
    access = str(cfg.get("gdriveAccessToken") or "").strip()
    cid = str(cfg.get("gdriveClientId") or "").strip()
    csec = str(cfg.get("gdriveClientSecret") or "").strip()
    rtok = str(cfg.get("gdriveRefreshToken") or "").strip()
    if cid and csec and rtok:
        form = urllib.parse.urlencode({
            "client_id": cid, "client_secret": csec, "refresh_token": rtok, "grant_type": "refresh_token"
        }).encode("utf-8")
        req = urllib.request.Request(
            "https://oauth2.googleapis.com/token",
            data=form,
            headers={"Content-Type": "application/x-www-form-urlencoded"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=12) as resp:
            jd = json.loads(resp.read().decode("utf-8", "ignore"))
            if jd.get("access_token"):
                return str(jd["access_token"])
    return access


def run_gdrive_backup(data_dir: Path) -> Dict[str, Any]:
    cfg = get_cloud_backup_config(data_dir)["config"]
    fname, payload = build_backup_bundle_zip(data_dir)
    try:
        token = _refresh_gdrive_token(cfg)
        if not token:
            return {"ok": False, "error": "Google Drive OAuth2 Access Token or Refresh Token + Client ID/Secret is required."}
        meta: Dict[str, Any] = {"name": fname, "mimeType": "application/zip"}
        fid = str(cfg.get("gdriveFolderId") or "").strip()
        if fid:
            meta["parents"] = [fid]
        boundary = f"lannoc_gd_{int(time.time() * 1000)}"
        body = (
            f"--{boundary}\r\nContent-Type: application/json; charset=UTF-8\r\n\r\n"
            f"{json.dumps(meta)}\r\n"
            f"--{boundary}\r\nContent-Type: application/zip\r\n\r\n"
        ).encode("utf-8") + payload + f"\r\n--{boundary}--\r\n".encode("utf-8")
        req = urllib.request.Request(
            "https://www.googleapis.com/upload/drive/v3/files?uploadType=multipart",
            data=body,
            headers={
                "Authorization": f"Bearer {token}",
                "Content-Type": f"multipart/related; boundary={boundary}",
            },
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=25) as resp:
            jd = json.loads(resp.read().decode("utf-8", "ignore"))
            file_id = jd.get("id") or "uploaded"
            msg = f"Google Drive uploaded {fname} ({len(payload)} B, id={file_id})"
        _record_backup_run(data_dir, "gdrive", True, msg, fname, len(payload))
        return {"ok": True, "message": msg, "file": fname, "bytes": len(payload)}
    except Exception as exc:
        err = str(exc)[:200]
        _record_backup_run(data_dir, "gdrive", False, err, fname, len(payload))
        return {"ok": False, "error": err}


_cloud_sched_started = False


def start_cloud_backup_scheduler(data_dir: Path) -> None:
    global _cloud_sched_started
    if _cloud_sched_started:
        return
    _cloud_sched_started = True

    def _loop() -> None:
        last_day = ""
        while True:
            time.sleep(30)
            try:
                now = datetime.datetime.now()
                day_key = now.strftime("%Y-%m-%d")
                if day_key == last_day:
                    continue
                cfg = get_cloud_backup_config(data_dir)["config"]
                if not cfg.get("scheduleEnabled"):
                    continue
                hhmm = str(cfg.get("scheduleTime") or "03:00").strip()
                if now.strftime("%H:%M") != hhmm:
                    continue
                last_day = day_key
                if cfg.get("truenasEnabled"):
                    run_truenas_backup(data_dir)
                if cfg.get("gdriveEnabled"):
                    run_gdrive_backup(data_dir)
            except Exception:
                pass

    threading.Thread(target=_loop, name="lannoc-cloud-backup-sched", daemon=True).start()


# ============================================================================
# LAN NOC v4.7 / Phase 14.1 Backend Features:
#   1. Dual / Multi-ISP Redundant WAN Manager (config, independent TCP/ICMP probes, failover state, per-carrier SLA)
#   2. Automatic Animated SVG Replay Clip Generator (zero-ffmpeg lightweight incident synopsis attachment)
#   3. Enterprise Multi-Site / Multi-Floor / Dual-WAN Demo Topology Builder
# ============================================================================


DEFAULT_MULTI_WAN: Dict[str, Any] = {
    "enabled": False,
    "failoverAlert": True,
    "attachReplayClip": False,
    "replayClipHours": 6,
    "isps": [],
    "history": [],
    "lastProbeTs": "",
    "activePrimaryId": "",
    "failoverActive": False,
}


def _now_iso_wan() -> str:
    return datetime.datetime.now().astimezone().isoformat(timespec="seconds")


def get_multi_wan_config(settings: Dict[str, Any]) -> Dict[str, Any]:
    raw = settings.get("multiWan") if isinstance(settings.get("multiWan"), dict) else {}
    out = dict(DEFAULT_MULTI_WAN)
    out.update(raw)
    isps = out.get("isps")
    out["isps"] = [x for x in isps if isinstance(x, dict)] if isinstance(isps, list) else []
    hist = out.get("history")
    out["history"] = [x for x in hist if isinstance(x, dict)][-200:] if isinstance(hist, list) else []
    return out


def save_multi_wan_config(settings: Dict[str, Any], payload: Dict[str, Any]) -> Dict[str, Any]:
    cur = get_multi_wan_config(settings)
    if "enabled" in payload:
        cur["enabled"] = bool(payload.get("enabled"))
    if "failoverAlert" in payload:
        cur["failoverAlert"] = bool(payload.get("failoverAlert"))
    if "attachReplayClip" in payload:
        cur["attachReplayClip"] = bool(payload.get("attachReplayClip"))
    if "replayClipHours" in payload:
        try:
            cur["replayClipHours"] = max(1, min(24, int(payload.get("replayClipHours") or 6)))
        except Exception:
            cur["replayClipHours"] = 6
    if isinstance(payload.get("isps"), list):
        cleaned: List[Dict[str, Any]] = []
        for idx, item in enumerate(payload["isps"][:12]):
            if not isinstance(item, dict):
                continue
            isp_id = str(item.get("id") or f"isp-{idx + 1}").strip()[:40]
            name = str(item.get("name") or f"ISP {idx + 1}").strip()[:80]
            carrier = str(item.get("carrier") or "").strip()[:80]
            role = str(item.get("role") or ("primary" if idx == 0 else "backup")).strip().lower()
            if role not in ("primary", "backup", "active-active", "lte-5g"):
                role = "primary" if idx == 0 else "backup"
            probe_host = str(item.get("probeHost") or "1.1.1.1").strip()[:120]
            try:
                probe_port = max(1, min(65535, int(item.get("probePort") or 443)))
            except Exception:
                probe_port = 443
            site = str(item.get("site") or "").strip()[:80]
            bandwidth = str(item.get("bandwidth") or "").strip()[:40]
            prev = next((x for x in cur["isps"] if x.get("id") == isp_id), {})
            cleaned.append({
                "id": isp_id,
                "name": name,
                "carrier": carrier,
                "role": role,
                "probeHost": probe_host,
                "probePort": probe_port,
                "site": site,
                "bandwidth": bandwidth,
                "online": prev.get("online"),
                "latencyMs": prev.get("latencyMs"),
                "jitterMs": prev.get("jitterMs"),
                "lossPct": prev.get("lossPct", 0.0),
                "slaPct": prev.get("slaPct", 100.0),
                "checks": int(prev.get("checks") or 0),
                "okChecks": int(prev.get("okChecks") or 0),
                "lastCheck": prev.get("lastCheck", ""),
            })
        cur["isps"] = cleaned
    settings["multiWan"] = cur
    return cur


def _tcp_probe_once(host: str, port: int, timeout: float = 1.8) -> Optional[float]:
    t0 = time.perf_counter()
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return round((time.perf_counter() - t0) * 1000.0, 2)
    except Exception:
        return None


def probe_multi_wan(cfg: Dict[str, Any], probe_fn=None) -> Dict[str, Any]:
    """Probe every configured ISP uplink independently (3 samples for jitter/loss) and evaluate failover."""
    fn = probe_fn or _tcp_probe_once
    isps = cfg.get("isps") if isinstance(cfg.get("isps"), list) else []
    now = _now_iso_wan()
    results: List[Dict[str, Any]] = []
    primary_down = False
    backup_up = False
    active_id = ""

    for isp in isps:
        if not isinstance(isp, dict):
            continue
        host = str(isp.get("probeHost") or "").strip()
        port = int(isp.get("probePort") or 443)
        samples: List[float] = []
        attempts = 3
        if host:
            for _ in range(attempts):
                ms = fn(host, port, 1.5)
                if ms is not None:
                    samples.append(float(ms))
        ok = len(samples) > 0
        avg_ms = round(sum(samples) / len(samples), 1) if samples else None
        jitter_ms = round(max(samples) - min(samples), 1) if len(samples) >= 2 else (0.0 if samples else None)
        loss_pct = round(((attempts - len(samples)) / attempts) * 100.0, 1)

        checks = int(isp.get("checks") or 0) + 1
        ok_checks = int(isp.get("okChecks") or 0) + (1 if ok else 0)
        sla_pct = round((ok_checks / max(1, checks)) * 100.0, 2)

        updated = dict(isp)
        updated.update({
            "online": ok,
            "latencyMs": avg_ms,
            "jitterMs": jitter_ms,
            "lossPct": loss_pct,
            "checks": checks,
            "okChecks": ok_checks,
            "slaPct": sla_pct,
            "lastCheck": now,
        })
        results.append(updated)

        role = str(updated.get("role") or "primary").lower()
        if role == "primary":
            if ok and not active_id:
                active_id = updated["id"]
            elif not ok:
                primary_down = True
        else:
            if ok:
                backup_up = True
                if not active_id:
                    active_id = updated["id"]

    failover_active = bool(primary_down and backup_up)
    cfg["isps"] = results
    cfg["lastProbeTs"] = now
    cfg["activePrimaryId"] = active_id
    cfg["failoverActive"] = failover_active

    hist = list(cfg.get("history") or [])
    hist.append({
        "ts": now,
        "failover": failover_active,
        "upCount": sum(1 for x in results if x.get("online")),
        "total": len(results),
        "latencies": {x["id"]: x.get("latencyMs") for x in results},
    })
    cfg["history"] = hist[-200:]
    return {
        "ok": True,
        "lastProbeTs": now,
        "failoverActive": failover_active,
        "activePrimaryId": active_id,
        "isps": results,
    }


def generate_replay_clip_svg(topology: Dict[str, Any], events: List[Dict[str, Any]], hours: int = 6) -> Dict[str, Any]:
    """Generate a lightweight, zero-dependency animated SVG incident timeline clip for email/webhook reports."""
    hours = max(1, min(24, int(hours or 6)))
    nodes = [n for n in (topology.get("nodes") or []) if isinstance(n, dict)]
    links = [l for l in (topology.get("links") or []) if isinstance(l, dict)]
    now_ts = time.time()
    cutoff = now_ts - hours * 3600

    recent_events: List[Dict[str, Any]] = []
    for ev in (events or []):
        if not isinstance(ev, dict):
            continue
        ts_raw = str(ev.get("ts") or "")
        try:
            ts_val = datetime.datetime.fromisoformat(ts_raw.replace("Z", "+00:00")).timestamp()
        except Exception:
            ts_val = now_ts
        if ts_val >= cutoff:
            recent_events.append({
                "ts": ts_raw,
                "nodeId": str(ev.get("nodeId") or ""),
                "label": str(ev.get("label") or ev.get("nodeId") or "Network"),
                "kind": str(ev.get("kind") or "event"),
                "detail": str(ev.get("detail") or ""),
            })
    recent_events = recent_events[-12:]

    W, H = 840, 420
    # Normalize node positions to fit [40..800] x [64..320]
    xs = [float(n.get("x") or 0) for n in nodes] or [0.0]
    ys = [float(n.get("y") or 0) for n in nodes] or [0.0]
    min_x, max_x = min(xs), max(xs)
    min_y, max_y = min(ys), max(ys)
    span_x = max(1.0, max_x - min_x)
    span_y = max(1.0, max_y - min_y)

    pos: Dict[str, Tuple[float, float]] = {}
    for idx, n in enumerate(nodes[:60]):
        nid = str(n.get("id") or f"n{idx}")
        nx = 56.0 + ((float(n.get("x") or 0) - min_x) / span_x) * (W - 112.0)
        ny = 72.0 + ((float(n.get("y") or 0) - min_y) / span_y) * 220.0
        pos[nid] = (round(nx, 1), round(ny, 1))

    offline_ids = {ev["nodeId"] for ev in recent_events if ev["kind"] in ("offline", "critical_offline", "wan_down")}

    svg_lines: List[str] = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}">',
        '<rect width="100%" height="100%" fill="#0b101b" rx="12"/>',
        '<rect x="0" y="0" width="100%" height="44" fill="#111827"/>',
        f'<text x="16" y="27" fill="#38bdf8" font-family="system-ui,sans-serif" font-size="14" font-weight="700">LAN NOC — Incident Replay Clip ({hours}h)</text>',
        f'<text x="{W - 16}" y="27" text-anchor="end" fill="#94a3b8" font-family="monospace" font-size="12">{html.escape(_now_iso_wan())}</text>',
    ]

    for lk in links[:120]:
        a = pos.get(str(lk.get("source") or lk.get("from") or ""))
        b = pos.get(str(lk.get("target") or lk.get("to") or ""))
        if a and b:
            svg_lines.append(f'<line x1="{a[0]}" y1="{a[1]}" x2="{b[0]}" y2="{b[1]}" stroke="#334155" stroke-width="1.5" opacity="0.8"/>')

    for n in nodes[:60]:
        nid = str(n.get("id") or "")
        p = pos.get(nid)
        if not p:
            continue
        is_down = (n.get("online") is False) or (nid in offline_ids)
        col = "#ef4444" if is_down else "#22c55e"
        lbl = html.escape(str(n.get("label") or nid)[:18])
        pulse = '<animate attributeName="r" values="7;11;7" dur="1.6s" repeatCount="indefinite"/>' if is_down else ""
        svg_lines.append(f'<circle cx="{p[0]}" cy="{p[1]}" r="7" fill="{col}" stroke="#0f172a" stroke-width="2">{pulse}</circle>')
        svg_lines.append(f'<text x="{p[0]}" y="{p[1] + 19}" text-anchor="middle" fill="#e2e8f0" font-family="system-ui,sans-serif" font-size="10">{lbl}</text>')

    # Bottom event ticker panel
    svg_lines.append(f'<rect x="14" y="{H - 96}" width="{W - 28}" height="82" rx="8" fill="#111827" stroke="#243049"/>')
    if recent_events:
        for i, ev in enumerate(recent_events[-3:]):
            ey = H - 74 + i * 22
            bad = ev["kind"] in ("offline", "critical_offline", "wan_down", "service_down")
            ec = "#f87171" if bad else "#34d399"
            txt = html.escape(f"[{ev['kind'].upper()}] {ev['label']} — {ev['detail'] or ev['ts']}"[:92])
            svg_lines.append(f'<text x="26" y="{ey}" fill="{ec}" font-family="monospace" font-size="11">{txt}</text>')
    else:
        svg_lines.append(f'<text x="26" y="{H - 52}" fill="#94a3b8" font-family="system-ui,sans-serif" font-size="12">No outage or recovery events recorded in the last {hours}h window.</text>')

    # Animated progress bar along bottom edge
    svg_lines.append(f'<rect x="0" y="{H - 5}" width="0" height="5" fill="#38bdf8"><animate attributeName="width" from="0" to="{W}" dur="6s" repeatCount="indefinite"/></rect>')
    svg_lines.append("</svg>")

    svg_str = "\n".join(svg_lines)
    return {
        "ok": True,
        "format": "image/svg+xml",
        "filename": f"lannoc-incident-replay-{hours}h.svg",
        "eventCount": len(recent_events),
        "nodeCount": len(nodes),
        "svg": svg_str,
    }


def _make_demo_floorplan_svg(
    title: str,
    rooms: list[tuple[str, int, int, int, int, str]],
    doors: list[tuple[int, int, int, str]] | None = None,
    extras: str = "",
) -> str:
    """Generate a rich architectural CAD blueprint SVG encoded as base64 data URL (passes isSafeFloorplanUrl)."""
    import base64
    from xml.sax.saxutils import escape as _x

    # Subtle 40px CAD grid lines
    grid_lines = []
    for gx in range(40, 1100, 40):
        grid_lines.append(f"<line x1='{gx}' y1='80' x2='{gx}' y2='640' stroke='#38bdf8' stroke-width='0.5' stroke-opacity='0.10'/>")
    for gy in range(80, 660, 40):
        grid_lines.append(f"<line x1='30' y1='{gy}' x2='1070' y2='{gy}' stroke='#38bdf8' stroke-width='0.5' stroke-opacity='0.10'/>")

    room_els = []
    for rname, rx, ry, rw, rh, kind in rooms:
        fill = "#0f1e36" if kind in ("mdf", "idf", "vault") else ("#0d182b" if kind == "core" else "#0c1526")
        stroke = "#22d3ee" if kind in ("mdf", "idf", "vault") else "#38bdf8"
        room_els.append(
            f"<rect x='{rx}' y='{ry}' width='{rw}' height='{rh}' fill='{fill}' fill-opacity='0.75' stroke='{stroke}' stroke-width='2.2' stroke-opacity='0.68'/>"
            f"<text x='{rx + 14}' y='{ry + 24}' fill='#e2e8f0' font-family='sans-serif' font-size='13' font-weight='700' opacity='0.88'>{_x(rname)}</text>"
            f"<text x='{rx + 14}' y='{ry + 40}' fill='#64748b' font-family='monospace' font-size='10'>{rw // 20}m × {rh // 20}m</text>"
        )
        # Architectural interior details per room type
        if kind in ("mdf", "vault"):
            # Server rack footprints
            rack_y = ry + 64
            for i in range(max(2, min(5, (rw - 60) // 64))):
                rkx = rx + 26 + i * 64
                room_els.append(
                    f"<rect x='{rkx}' y='{rack_y}' width='46' height='74' rx='3' fill='#1e293b' stroke='#38bdf8' stroke-width='1.2' stroke-opacity='0.7'/>"
                    f"<line x1='{rkx + 6}' y1='{rack_y + 18}' x2='{rkx + 40}' y2='{rack_y + 18}' stroke='#38bdf8' stroke-width='1' stroke-opacity='0.4'/>"
                    f"<line x1='{rkx + 6}' y1='{rack_y + 36}' x2='{rkx + 40}' y2='{rack_y + 36}' stroke='#38bdf8' stroke-width='1' stroke-opacity='0.4'/>"
                    f"<line x1='{rkx + 6}' y1='{rack_y + 54}' x2='{rkx + 40}' y2='{rack_y + 54}' stroke='#38bdf8' stroke-width='1' stroke-opacity='0.4'/>"
                    f"<text x='{rkx + 23}' y='{rack_y + 69}' text-anchor='middle' fill='#7dd3fc' font-family='monospace' font-size='8'>R{i+1}</text>"
                )
        elif kind == "idf":
            # Compact IDF wall rack + fiber riser symbol
            room_els.append(
                f"<rect x='{rx + 16}' y='{ry + 54}' width='52' height='44' rx='3' fill='#1e293b' stroke='#22d3ee' stroke-width='1.3'/>"
                f"<text x='{rx + 42}' y='{ry + 80}' text-anchor='middle' fill='#67e8f9' font-family='monospace' font-size='9'>IDF</text>"
                f"<circle cx='{rx + rw - 28}' cy='{ry + 76}' r='12' fill='none' stroke='#f59e0b' stroke-width='1.5' stroke-dasharray='3,2'/>"
                f"<text x='{rx + rw - 28}' y='{ry + 80}' text-anchor='middle' fill='#fbbf24' font-family='monospace' font-size='8'>FR</text>"
            )
        elif kind == "core":
            # Elevator & Stairwell hatch
            room_els.append(
                f"<rect x='{rx + 16}' y='{ry + 54}' width='{max(40, rw - 32)}' height='60' fill='none' stroke='#64748b' stroke-width='1.2'/>"
                f"<line x1='{rx + 16}' y1='{ry + 54}' x2='{rx + rw - 16}' y2='{ry + 114}' stroke='#64748b' stroke-width='1' stroke-opacity='0.5'/>"
                f"<line x1='{rx + rw - 16}' y1='{ry + 54}' x2='{rx + 16}' y2='{ry + 114}' stroke='#64748b' stroke-width='1' stroke-opacity='0.5'/>"
            )
            for sy in range(ry + 132, ry + rh - 24, 14):
                room_els.append(f"<line x1='{rx + 18}' y1='{sy}' x2='{rx + rw - 18}' y2='{sy}' stroke='#64748b' stroke-width='1' stroke-opacity='0.45'/>")
        elif kind == "boardroom":
            # Conference table + chairs
            tx, ty = rx + rw // 2 - 110, ry + rh // 2 - 42
            room_els.append(
                f"<rect x='{tx}' y='{ty}' width='220' height='84' rx='26' fill='#162238' stroke='#38bdf8' stroke-width='1.5' stroke-opacity='0.6'/>"
                f"<text x='{tx + 110}' y='{ty + 46}' text-anchor='middle' fill='#94a3b8' font-family='sans-serif' font-size='11'>Conference Table</text>"
            )
        elif kind in ("office", "lab"):
            # Desk / bench bays
            cols = max(1, min(3, (rw - 60) // 120))
            rows = max(1, min(3, (rh - 110) // 95))
            for r_i in range(rows):
                for c_i in range(cols):
                    dx = rx + 34 + c_i * 124
                    dy = ry + 72 + r_i * 96
                    room_els.append(
                        f"<rect x='{dx}' y='{dy}' width='94' height='44' rx='4' fill='#132038' stroke='#38bdf8' stroke-width='1' stroke-opacity='0.38'/>"
                        f"<line x1='{dx}' y1='{dy + 22}' x2='{dx + 94}' y2='{dy + 22}' stroke='#38bdf8' stroke-width='0.7' stroke-opacity='0.28'/>"
                    )
        elif kind == "lobby":
            # Reception desk arc
            room_els.append(
                f"<path d='M {rx + 80} {ry + rh - 110} Q {rx + rw // 2} {ry + rh - 155} {rx + rw - 80} {ry + rh - 110}' fill='none' stroke='#38bdf8' stroke-width='3' stroke-opacity='0.55'/>"
                f"<text x='{rx + rw // 2}' y='{ry + rh - 92}' text-anchor='middle' fill='#94a3b8' font-family='sans-serif' font-size='11'>Reception Counter</text>"
            )

    door_els = []
    for dx, dy, dr, orient in (doors or []):
        if orient == "right":
            door_els.append(f"<path d='M {dx} {dy} L {dx + dr} {dy} A {dr} {dr} 0 0 1 {dx} {dy + dr}' fill='none' stroke='#38bdf8' stroke-width='1.3' stroke-dasharray='3,2' stroke-opacity='0.7'/>")
        elif orient == "down":
            door_els.append(f"<path d='M {dx} {dy} L {dx} {dy + dr} A {dr} {dr} 0 0 0 {dx + dr} {dy}' fill='none' stroke='#38bdf8' stroke-width='1.3' stroke-dasharray='3,2' stroke-opacity='0.7'/>")
        else:
            door_els.append(f"<path d='M {dx} {dy} L {dx - dr} {dy} A {dr} {dr} 0 0 0 {dx} {dy + dr}' fill='none' stroke='#38bdf8' stroke-width='1.3' stroke-dasharray='3,2' stroke-opacity='0.7'/>")

    svg = (
        "<svg xmlns='http://www.w3.org/2000/svg' width='1100' height='680' viewBox='0 0 1100 680'>"
        "<rect width='1100' height='680' fill='#09111f'/>"
        + "".join(grid_lines)
        # Double-line exterior architectural shell
        + "<rect x='22' y='22' width='1056' height='636' rx='8' fill='none' stroke='#38bdf8' stroke-width='3.5' stroke-opacity='0.78'/>"
        + "<rect x='28' y='28' width='1044' height='624' rx='6' fill='none' stroke='#38bdf8' stroke-width='1' stroke-opacity='0.35'/>"
        # Header title block & scale bar
        + "<rect x='28' y='28' width='1044' height='46' fill='#0f1c33' fill-opacity='0.85'/>"
        + "<line x1='28' y1='74' x2='1072' y2='74' stroke='#38bdf8' stroke-width='1.2' stroke-opacity='0.5'/>"
        + f"<text x='46' y='57' fill='#38bdf8' font-family='sans-serif' font-size='17' font-weight='700'>{_x(title)}</text>"
        + "<text x='910' y='54' fill='#94a3b8' font-family='monospace' font-size='11'>SCALE 1:200 · N ↑</text>"
        + "<line x1='760' y1='55' x2='860' y2='55' stroke='#38bdf8' stroke-width='2' stroke-opacity='0.7'/>"
        + "<line x1='760' y1='49' x2='760' y2='61' stroke='#38bdf8' stroke-width='1.5'/>"
        + "<line x1='810' y1='51' x2='810' y2='59' stroke='#38bdf8' stroke-width='1.2'/>"
        + "<line x1='860' y1='49' x2='860' y2='61' stroke='#38bdf8' stroke-width='1.5'/>"
        + "<text x='810' y='46' text-anchor='middle' fill='#7dd3fc' font-family='monospace' font-size='9'>5m</text>"
        + "".join(room_els)
        + "".join(door_els)
        + extras
        + "</svg>"
    )
    b64 = base64.b64encode(svg.encode("utf-8")).decode("ascii")
    return f"data:image/svg+xml;base64,{b64}"


def build_enterprise_demo_topology() -> Dict[str, Any]:
    """Build a rich Enterprise Multi-Site, Multi-Floor, Dual-WAN demo topology with per-floor blueprints."""
    now = _now_iso_wan()
    nodes = [
        # Floor B1 — Basement Power, UPS & Backup Vault (HQ Tower)
        {"id": "ent-b1-sw", "label": "HQ-B1-VAULT-SW01", "category": "switch", "icon": "switch", "ip": "10.10.5.2", "site": "HQ Campus", "building": "HQ Tower", "floor": "B1", "room": "B1 Power & Vault", "vlan": "10", "critical": True, "confirmed": True, "online": True, "latencyMs": 0.5, "vendor": "Aruba 6200F 24G", "portCount": 24, "x": 230, "y": 250},
        {"id": "ent-b1-ups", "label": "APC-Symmetra-UPS-01", "category": "ups", "icon": "ups", "ip": "10.10.5.10", "site": "HQ Campus", "building": "HQ Tower", "floor": "B1", "room": "B1 Power & Vault", "vlan": "10", "critical": True, "confirmed": True, "online": True, "latencyMs": 0.8, "vendor": "APC Symmetra LX", "x": 230, "y": 460},
        {"id": "ent-b1-ap", "label": "AP-B1-Vault", "category": "ap", "icon": "wifi", "ip": "10.10.5.20", "site": "HQ Campus", "building": "HQ Tower", "floor": "B1", "room": "B1 Power & Vault", "vlan": "20", "confirmed": True, "online": True, "latencyMs": 1.2, "vendor": "Zyxel WBE660S", "x": 820, "y": 250},
        # Dual-WAN ISPs at HQ Campus (1F)
        {"id": "ent-wan-1", "label": "ISP-1 Primary Fiber (10G)", "category": "router", "icon": "globe", "ip": "203.0.113.1", "site": "HQ Campus", "building": "HQ Tower", "floor": "1F", "room": "WAN Demarc", "vlan": "99", "critical": True, "confirmed": True, "online": True, "latencyMs": 3.2, "vendor": "Telia Carrier Fiber", "x": 150, "y": 173},
        {"id": "ent-wan-2", "label": "ISP-2 Backup 5G/Fiber (1G)", "category": "router", "icon": "globe", "ip": "198.51.100.1", "site": "HQ Campus", "building": "HQ Tower", "floor": "1F", "room": "WAN Demarc", "vlan": "99", "critical": True, "confirmed": True, "online": True, "latencyMs": 14.8, "vendor": "Elisa Business 5G", "x": 340, "y": 173},
        # HQ Core Firewall, Core Switch, Servers & Lobby AP (Floor 1F MDF)
        {"id": "ent-fw-hq", "label": "HQ-FW-01 (HA Firewall)", "category": "router", "icon": "firewall", "ip": "10.10.0.1", "mac": "00:1B:21:AA:01:01", "site": "HQ Campus", "building": "HQ Tower", "floor": "1F", "room": "MDF Server Room", "vlan": "10", "critical": True, "confirmed": True, "online": True, "latencyMs": 0.6, "vendor": "OPNsense / Fortinet HA", "x": 340, "y": 340},
        {"id": "ent-core-1", "label": "HQ-CORE-SW01 (40G L3)", "category": "switch", "icon": "switch", "ip": "10.10.0.2", "mac": "00:1B:21:AA:01:02", "site": "HQ Campus", "building": "HQ Tower", "floor": "1F", "room": "MDF Server Room", "vlan": "10", "critical": True, "confirmed": True, "online": True, "latencyMs": 0.4, "vendor": "Aruba CX 8325", "portCount": 24, "x": 340, "y": 480},
        {"id": "ent-srv-pve1", "label": "PVE-Cluster-01", "category": "server", "icon": "proxmox", "ip": "10.10.10.11", "site": "HQ Campus", "building": "HQ Tower", "floor": "1F", "room": "MDF Server Room", "vlan": "10", "critical": True, "confirmed": True, "online": True, "latencyMs": 0.7, "vendor": "HPE ProLiant DL380", "x": 150, "y": 340},
        {"id": "ent-srv-nas", "label": "TrueNAS-Enterprise-SAN", "category": "server", "icon": "nas", "ip": "10.10.10.20", "site": "HQ Campus", "building": "HQ Tower", "floor": "1F", "room": "MDF Server Room", "vlan": "10", "critical": True, "confirmed": True, "online": True, "latencyMs": 0.8, "vendor": "TrueNAS SCALE", "x": 150, "y": 480},
        {"id": "ent-ap-1f", "label": "AP-1F-Lobby (Wi-Fi 7)", "category": "ap", "icon": "wifi", "ip": "10.10.10.30", "site": "HQ Campus", "building": "HQ Tower", "floor": "1F", "room": "1F Reception Lobby", "vlan": "20", "confirmed": True, "online": True, "latencyMs": 1.1, "vendor": "Zyxel WBE660S", "x": 830, "y": 350},
        # Floor 2F Access Switch + 2 APs + Workstations
        {"id": "ent-sw-2f", "label": "HQ-IDF-2F-SW01 (PoE+)", "category": "switch", "icon": "switch", "ip": "10.10.20.2", "site": "HQ Campus", "building": "HQ Tower", "floor": "2F", "room": "2F Engineering", "vlan": "20", "critical": True, "confirmed": True, "online": True, "latencyMs": 0.9, "vendor": "Aruba 6200F 48G", "portCount": 48, "x": 547, "y": 480},
        {"id": "ent-ap-2f", "label": "AP-2F-East (Wi-Fi 7)", "category": "ap", "icon": "wifi", "ip": "10.10.20.10", "site": "HQ Campus", "building": "HQ Tower", "floor": "2F", "room": "2F Engineering", "vlan": "20", "confirmed": True, "online": True, "latencyMs": 1.3, "vendor": "Zyxel WBE660S", "x": 160, "y": 250},
        {"id": "ent-ap-2f-w", "label": "AP-2F-West (Wi-Fi 7)", "category": "ap", "icon": "wifi", "ip": "10.10.20.11", "site": "HQ Campus", "building": "HQ Tower", "floor": "2F", "room": "2F Lab & QA", "vlan": "20", "confirmed": True, "online": True, "latencyMs": 1.4, "vendor": "Zyxel WBE660S", "x": 840, "y": 250},
        {"id": "ent-ws-2f-1", "label": "ENG-WS-01 (Workstation)", "category": "pc", "icon": "pc", "ip": "10.10.20.101", "site": "HQ Campus", "building": "HQ Tower", "floor": "2F", "room": "2F Engineering", "vlan": "20", "confirmed": True, "online": True, "latencyMs": 1.1, "vendor": "Dell Precision", "x": 300, "y": 460},
        {"id": "ent-ws-2f-2", "label": "ENG-LAPTOP-02", "category": "pc", "icon": "laptop", "ip": "10.10.20.102", "site": "HQ Campus", "building": "HQ Tower", "floor": "2F", "room": "2F Lab & QA", "vlan": "20", "confirmed": True, "online": True, "latencyMs": 2.4, "vendor": "Lenovo ThinkPad", "x": 840, "y": 460},
        # Floor 3F Executive Switch + AP + Conference TV (1 offline device for alert dot demo)
        {"id": "ent-sw-3f", "label": "HQ-IDF-3F-SW01 (PoE+)", "category": "switch", "icon": "switch", "ip": "10.10.30.2", "site": "HQ Campus", "building": "HQ Tower", "floor": "3F", "room": "3F Executive", "vlan": "30", "critical": True, "confirmed": True, "online": True, "latencyMs": 1.0, "vendor": "Aruba 6200F 24G", "portCount": 24, "x": 532, "y": 480},
        {"id": "ent-ap-3f", "label": "AP-3F-Boardroom", "category": "ap", "icon": "wifi", "ip": "10.10.30.10", "site": "HQ Campus", "building": "HQ Tower", "floor": "3F", "room": "3F Boardroom", "vlan": "30", "confirmed": True, "online": True, "latencyMs": 1.5, "vendor": "Zyxel WBE660S", "x": 835, "y": 250},
        {"id": "ent-tv-3f", "label": "Boardroom-Display-4K", "category": "media", "icon": "tv", "ip": "10.10.30.55", "site": "HQ Campus", "building": "HQ Tower", "floor": "3F", "room": "3F Boardroom", "vlan": "30", "confirmed": True, "online": False, "vendor": "Samsung Signage", "x": 835, "y": 460},
        # Branch Office Site — Tampere Branch (1F & 2F)
        {"id": "ent-br-fw", "label": "BRANCH-GW-01 (SD-WAN)", "category": "router", "icon": "router", "ip": "10.20.0.1", "site": "Branch Office", "building": "Tampere Branch", "floor": "1F", "room": "Branch Closet", "vlan": "10", "critical": True, "confirmed": True, "online": True, "latencyMs": 8.4, "vendor": "MikroTik CCR2004", "x": 215, "y": 170},
        {"id": "ent-br-sw", "label": "BRANCH-SW-1F (24P)", "category": "switch", "icon": "switch", "ip": "10.20.0.2", "site": "Branch Office", "building": "Tampere Branch", "floor": "1F", "room": "Branch Closet", "vlan": "10", "confirmed": True, "online": True, "latencyMs": 8.9, "vendor": "MikroTik CRS326", "portCount": 24, "x": 215, "y": 290},
        {"id": "ent-br-ap1", "label": "AP-BRANCH-1F-Reception", "category": "ap", "icon": "wifi", "ip": "10.20.0.10", "site": "Branch Office", "building": "Tampere Branch", "floor": "1F", "room": "1F Reception", "vlan": "20", "confirmed": True, "online": True, "latencyMs": 9.1, "vendor": "Ubiquiti U7 Pro", "x": 795, "y": 250},
        {"id": "ent-br-pc", "label": "BRANCH-POS-01", "category": "pc", "icon": "pc", "ip": "10.20.0.50", "site": "Branch Office", "building": "Tampere Branch", "floor": "1F", "room": "1F Reception", "vlan": "20", "confirmed": True, "online": True, "latencyMs": 9.3, "vendor": "HP EliteDesk", "x": 795, "y": 460},
        {"id": "ent-br-sw2", "label": "BRANCH-SW-2F (PoE+)", "category": "switch", "icon": "switch", "ip": "10.20.2.2", "site": "Branch Office", "building": "Tampere Branch", "floor": "2F", "room": "2F Open Office", "vlan": "20", "confirmed": True, "online": True, "latencyMs": 9.5, "vendor": "MikroTik CRS328", "portCount": 24, "x": 550, "y": 480},
        {"id": "ent-br-ap2", "label": "AP-BRANCH-2F-Office", "category": "ap", "icon": "wifi", "ip": "10.20.2.10", "site": "Branch Office", "building": "Tampere Branch", "floor": "2F", "room": "2F Open Office", "vlan": "20", "confirmed": True, "online": True, "latencyMs": 9.8, "vendor": "Ubiquiti U7 Pro", "x": 260, "y": 300},
    ]
    # the map reads ips / pingMs / portCapacity (ip / latencyMs / portCount left the demo without IPs,
    # quick links, diagnostics or port counts)
    for n in nodes:
        if n.get("ip") and not n.get("ips"):
            n["ips"] = [n.pop("ip")]
        if "latencyMs" in n and "pingMs" not in n:
            n["pingMs"] = n.pop("latencyMs")
        if n.get("portCount") and not n.get("portCapacity"):
            n["portCapacity"] = n.pop("portCount")
    links = [
        {"id": "ent-l-1", "from": "ent-wan-1", "to": "ent-fw-hq", "type": "wan", "speed": "10G", "confirmed": True},
        {"id": "ent-l-2", "from": "ent-wan-2", "to": "ent-fw-hq", "type": "wan", "speed": "1G", "confirmed": True},
        {"id": "ent-l-3", "from": "ent-fw-hq", "to": "ent-core-1", "type": "10gbe", "speed": "10G", "confirmed": True},
        {"id": "ent-l-4", "from": "ent-core-1", "to": "ent-b1-sw", "type": "optical", "speed": "10G", "confirmed": True},
        {"id": "ent-l-5", "from": "ent-b1-sw", "to": "ent-b1-ups", "type": "ethernet", "speed": "1G", "confirmed": True},
        {"id": "ent-l-6", "from": "ent-b1-sw", "to": "ent-b1-ap", "type": "poe", "speed": "2.5G", "confirmed": True},
        {"id": "ent-l-7", "from": "ent-core-1", "to": "ent-srv-pve1", "type": "10gbe", "speed": "10G", "confirmed": True},
        {"id": "ent-l-8", "from": "ent-core-1", "to": "ent-srv-nas", "type": "10gbe", "speed": "10G", "confirmed": True},
        {"id": "ent-l-9", "from": "ent-core-1", "to": "ent-ap-1f", "type": "poe", "speed": "2.5G", "confirmed": True},
        {"id": "ent-l-10", "from": "ent-core-1", "to": "ent-sw-2f", "type": "optical", "speed": "10G", "confirmed": True},
        {"id": "ent-l-11", "from": "ent-sw-2f", "to": "ent-ap-2f", "type": "poe", "speed": "2.5G", "confirmed": True},
        {"id": "ent-l-12", "from": "ent-sw-2f", "to": "ent-ap-2f-w", "type": "poe", "speed": "2.5G", "confirmed": True},
        {"id": "ent-l-13", "from": "ent-sw-2f", "to": "ent-ws-2f-1", "type": "ethernet", "speed": "1G", "confirmed": True},
        {"id": "ent-l-14", "from": "ent-sw-2f", "to": "ent-ws-2f-2", "type": "wifi", "speed": "1G", "confirmed": True},
        {"id": "ent-l-15", "from": "ent-core-1", "to": "ent-sw-3f", "type": "optical", "speed": "10G", "confirmed": True},
        {"id": "ent-l-16", "from": "ent-sw-3f", "to": "ent-ap-3f", "type": "poe", "speed": "2.5G", "confirmed": True},
        {"id": "ent-l-17", "from": "ent-sw-3f", "to": "ent-tv-3f", "type": "ethernet", "speed": "1G", "confirmed": True},
        {"id": "ent-l-18", "from": "ent-fw-hq", "to": "ent-br-fw", "type": "vpn", "speed": "1G", "confirmed": True},
        {"id": "ent-l-19", "from": "ent-br-fw", "to": "ent-br-sw", "type": "optical", "speed": "10G", "confirmed": True},
        {"id": "ent-l-20", "from": "ent-br-sw", "to": "ent-br-ap1", "type": "poe", "speed": "2.5G", "confirmed": True},
        {"id": "ent-l-21", "from": "ent-br-sw", "to": "ent-br-pc", "type": "ethernet", "speed": "1G", "confirmed": True},
        {"id": "ent-l-22", "from": "ent-br-sw", "to": "ent-br-sw2", "type": "optical", "speed": "10G", "confirmed": True},
        {"id": "ent-l-23", "from": "ent-br-sw2", "to": "ent-br-ap2", "type": "poe", "speed": "2.5G", "confirmed": True},
    ]
    floorplans = {
        "HQ Tower · B1": {
            "url": _make_demo_floorplan_svg(
                "HQ Tower — B1 Basement, UPS & Cold Backup Vault",
                [
                    ("Power & UPS Room", 50, 96, 360, 520, "vault"),
                    ("Service Core & Riser", 425, 96, 150, 260, "core"),
                    ("Fiber Riser Shaft", 425, 370, 150, 246, "idf"),
                    ("Cold Backup Vault", 590, 96, 460, 520, "mdf"),
                ],
                doors=[(410, 200, 32, "right"), (590, 200, 32, "left")],
            ),
            "width": 1100, "height": 680, "x": 0, "y": 0, "scale": 1.0, "opacity": 0.45, "visible": True,
        },
        "HQ Tower · 1F": {
            "url": _make_demo_floorplan_svg(
                "HQ Tower — 1F WAN Demarc, MDF Server Room & Main Lobby",
                [
                    ("WAN Demarc & Carrier Cage", 50, 96, 390, 155, "idf"),
                    ("MDF Server Room", 50, 266, 390, 350, "mdf"),
                    ("Elevator & Stair Core", 455, 96, 145, 250, "core"),
                    ("Security & Badge Desk", 455, 362, 145, 254, "office"),
                    ("Main Reception Lobby", 615, 96, 435, 520, "lobby"),
                ],
                doors=[(440, 310, 34, "right"), (615, 310, 34, "left")],
            ),
            "width": 1100, "height": 680, "x": 0, "y": 0, "scale": 1.0, "opacity": 0.45, "visible": True,
        },
        "HQ Tower · 2F": {
            "url": _make_demo_floorplan_svg(
                "HQ Tower — 2F Engineering East & QA Hardware Lab West",
                [
                    ("Engineering Wing East", 50, 96, 410, 520, "office"),
                    ("Elevator & Stair Core", 475, 96, 145, 250, "core"),
                    ("2F IDF Closet", 475, 362, 145, 254, "idf"),
                    ("QA Hardware Lab West", 635, 96, 415, 520, "lab"),
                ],
                doors=[(460, 210, 32, "right"), (635, 210, 32, "left")],
            ),
            "width": 1100, "height": 680, "x": 0, "y": 0, "scale": 1.0, "opacity": 0.45, "visible": True,
        },
        "HQ Tower · 3F": {
            "url": _make_demo_floorplan_svg(
                "HQ Tower — 3F Executive Suites & Main Boardroom",
                [
                    ("Executive Suites", 50, 96, 395, 520, "office"),
                    ("Elevator Lobby", 460, 96, 145, 250, "core"),
                    ("3F IDF & AV Rack", 460, 362, 145, 254, "idf"),
                    ("Main Boardroom", 620, 96, 430, 520, "boardroom"),
                ],
                doors=[(445, 210, 32, "right"), (620, 210, 32, "left")],
            ),
            "width": 1100, "height": 680, "x": 0, "y": 0, "scale": 1.0, "opacity": 0.45, "visible": True,
        },
        "Tampere Branch · 1F": {
            "url": _make_demo_floorplan_svg(
                "Tampere Branch — 1F Network Closet, Reception & POS",
                [
                    ("Branch MDF / Firewall Closet", 50, 96, 330, 260, "mdf"),
                    ("Back-Office Storage", 50, 372, 330, 244, "office"),
                    ("Stairwell Core", 395, 96, 130, 260, "core"),
                    ("Customer Reception & POS", 540, 96, 510, 520, "lobby"),
                ],
                doors=[(380, 180, 30, "right"), (540, 240, 32, "left")],
            ),
            "width": 1100, "height": 680, "x": 0, "y": 0, "scale": 1.0, "opacity": 0.45, "visible": True,
        },
        "Tampere Branch · 2F": {
            "url": _make_demo_floorplan_svg(
                "Tampere Branch — 2F Open Office & Collaboration Wing",
                [
                    ("Open Office Wing A", 50, 96, 420, 520, "office"),
                    ("Stairwell Core", 485, 96, 130, 250, "core"),
                    ("2F IDF Closet", 485, 362, 130, 254, "idf"),
                    ("Meeting & Collaboration Wing B", 630, 96, 420, 520, "boardroom"),
                ],
                doors=[(470, 210, 32, "right"), (630, 210, 32, "left")],
            ),
            "width": 1100, "height": 680, "x": 0, "y": 0, "scale": 1.0, "opacity": 0.45, "visible": True,
        },
    }
    multi_wan_demo = {
        "enabled": True,
        "failoverAlert": True,
        "attachReplayClip": True,
        "replayClipHours": 6,
        "isps": [
            {"id": "isp-1", "name": "HQ Primary Fiber", "carrier": "Telia Carrier", "role": "primary", "probeHost": "1.1.1.1", "probePort": 443, "site": "HQ Campus", "bandwidth": "10 Gbps", "online": True, "latencyMs": 3.2, "jitterMs": 0.4, "lossPct": 0.0, "slaPct": 99.99, "checks": 120, "okChecks": 120, "lastCheck": now},
            {"id": "isp-2", "name": "HQ Backup 5G/Fiber", "carrier": "Elisa Business", "role": "backup", "probeHost": "8.8.8.8", "probePort": 443, "site": "HQ Campus", "bandwidth": "1 Gbps", "online": True, "latencyMs": 14.8, "jitterMs": 1.9, "lossPct": 0.0, "slaPct": 99.92, "checks": 120, "okChecks": 120, "lastCheck": now},
        ],
        "lastProbeTs": now,
        "activePrimaryId": "isp-1",
        "failoverActive": False,
    }
    # Enrich enterprise demo nodes with Phase 16-20 showcase metadata (FinOps, Rack Thermal/Power, WireGuard/Tailscale, Warranty)
    for idx, nd in enumerate(nodes):
        if isinstance(nd, dict):
            m = nd.setdefault("meta", {})
            ntype = str(nd.get("type") or nd.get("category") or nd.get("icon") or "").lower()
            if "server" in ntype or "nas" in ntype:
                m.setdefault("power_watts", 260 if "server" in ntype else 120)
                m.setdefault("inlet_temp_c", 23.5 + (idx % 4))
                m.setdefault("exhaust_temp_c", 33.0 + (idx % 5))
                m.setdefault("serial_number", f"DL9X{100 + idx}A")
                m.setdefault("tailscale_ip", f"100.64.10.{10 + idx}")
            elif "switch" in ntype or "router" in ntype or "firewall" in ntype:
                m.setdefault("power_watts", 75)
                m.setdefault("inlet_temp_c", 25.0)
                m.setdefault("exhaust_temp_c", 34.5)
    nodes.append({
        "id": "demo-idle-vm-1",
        "label": "Legacy-BI-VM (Idle)",
        "type": "vm",
        "category": "server",
        "icon": "server",
        "ip": "10.10.10.88",
        "ips": ["10.10.10.88"],
        "vlan": 10,
        "status": "online",
        "online": True,
        "confirmed": True,
        "x": 820,
        "y": 460,
        "site": "HQ Campus",
        "building": "HQ Tower",
        "floor": "B1",
        "room": "MDF Server Room",
        "meta": {"proxmox_vmid": 412, "cpu_avg_14d": 0.6, "vcpus": 4, "ram_gb": 16, "disk_gb": 200, "cloud_provider": "Proxmox"},
    })
    # The VM runs on the Proxmox host; without this link it floats unconnected on the map.
    links.append({"id": "ent-l-vm-1", "from": "ent-srv-pve1", "to": "demo-idle-vm-1", "type": "virtual", "label": "VM 412", "confirmed": True})

    return {
        "meta": {
            "title": "Enterprise Multi-Site Demo",
            "updatedAt": now,
            "version": 1,
            "demoProfile": "enterprise",
            # Shows the "Demo Mode · Switch to Real Network" pill, as the home demo does.
            "demo": True,
            # Subnets for IPAM and the shared site list (/api/v76/sites).
            "networks": [
                {"id": "ent-net-hq-core", "name": "HQ Core / Firewall", "cidr": "10.10.0.0/24", "site": "HQ Campus", "vlan": "10", "gateway": "10.10.0.1"},
                {"id": "ent-net-hq-b1", "name": "HQ B1 Vault", "cidr": "10.10.5.0/24", "site": "HQ Campus", "vlan": "10", "gateway": "10.10.5.1"},
                {"id": "ent-net-hq-srv", "name": "HQ Servers / 1F", "cidr": "10.10.10.0/24", "site": "HQ Campus", "vlan": "10", "gateway": "10.10.10.1"},
                {"id": "ent-net-hq-2f", "name": "HQ 2F Users", "cidr": "10.10.20.0/24", "site": "HQ Campus", "vlan": "20", "gateway": "10.10.20.1"},
                {"id": "ent-net-hq-3f", "name": "HQ 3F Executive", "cidr": "10.10.30.0/24", "site": "HQ Campus", "vlan": "30", "gateway": "10.10.30.1"},
                {"id": "ent-net-br-1f", "name": "Branch 1F", "cidr": "10.20.0.0/24", "site": "Branch Office", "vlan": "10", "gateway": "10.20.0.1"},
                {"id": "ent-net-br-2f", "name": "Branch 2F", "cidr": "10.20.2.0/24", "site": "Branch Office", "vlan": "20", "gateway": "10.20.2.1"},
            ],
            # Every floor uses the same blueprint coordinate space, so open on one floor
            # instead of stacking all six floors on top of each other.
            "defaultFloor": "HQ Tower · 1F",
            "floorplan": floorplans["HQ Tower · 1F"],
            "floorplans": floorplans,
            "walls": [
                {"x1": 380, "y1": 96, "x2": 380, "y2": 356, "kind": "concrete"},
                {"x1": 540, "y1": 96, "x2": 540, "y2": 616, "kind": "drywall"},
            ],
        },
        "nodes": nodes,
        "links": links,
        "multiWan": multi_wan_demo,
    }


# ============================================================================
# LAN NOC Phase 20 (v62) Backend Features (20.10–20.15):
#   - 20.10 Agent-Assisted Live Packet Capture (tcpdump / pktmon PCAP Download)
#   - 20.11 Internal Private CA & LAN SSL/TLS Auto-Cert Manager
#   - 20.12 Third-Party App Auto-Patching (winget / apt / brew) with Allow/Block Rules
#   - 20.13 Visual WAN Traceroute, BGP/RPKI Hop & ISP Peering Map
#   - 20.14 Scheduled Speedtest & Bufferbloat Grade (A+–F) Monitor
#   - 20.15 IPAM Subnet Calculator, Stale-IP Reclamation & DNS Zone Export (BIND/dnsmasq/AdGuard/CSV)
# ============================================================================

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
        "last_run_result": raw.get("last_run_result") if isinstance(raw.get("last_run_result"), dict) else {},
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
        "cadence": "daily" if str(payload.get("cadence") or cur["cadence"]) == "daily" else "weekly",
        "maintenance_window": str(payload.get("maintenance_window") or cur["maintenance_window"])[:40],
        "apps": apps,
        "last_run_at": cur["last_run_at"],
        "last_run_result": cur.get("last_run_result") or {},
        "updated_at": now_iso(),
    }
    write_json(data_dir / "v62_app_patching.json", new_pol)
    return {"ok": True, **new_pol}


def run_app_patching_dry_or_live(data_dir: Path, os_target: str = "windows", dry_run: bool = True, actor: str = "admin") -> dict[str, Any]:
    """Dry run: the script each OS would get. Live: send it to every online endpoint with remote execution."""
    from lannoc_rmm_agent import build_app_patch_script, dispatch_app_patching
    pol = get_app_patching_policy(data_dir)
    allowed = [a for a in pol["apps"] if str(a.get("rule") or "allow") != "block"]
    base = {"ok": True, "dry_run": bool(dry_run), "allowed_count": len(allowed), "blocked_count": len(pol["apps"]) - len(allowed)}
    if dry_run:
        scripts = {}
        for kind in ("windows", "macos", "linux"):
            built = build_app_patch_script(kind, allowed)
            scripts[kind] = built[1] if built else ""
        ost = str(os_target or "windows").lower()
        key = "windows" if ost.startswith("win") else ("macos" if ost.startswith("mac") else "linux")
        return {**base, "os": key, "scripts": scripts, "commands": [ln for ln in scripts[key].splitlines() if ln.strip()]}
    res = dispatch_app_patching(data_dir, allowed, actor=actor)
    pol["last_run_at"] = now_iso()
    pol["last_run_result"] = {"sent": res.get("sent", 0), "skipped": res.get("skipped", 0)}
    write_json(data_dir / "v62_app_patching.json", {k: v for k, v in pol.items() if k != "ok"})
    return {**base, **res, "executed_at": pol["last_run_at"]}


_DOW = {"mon": 0, "tue": 1, "wed": 2, "thu": 3, "fri": 4, "sat": 5, "sun": 6}


def _app_patch_last_window(window: str, cadence: str, now: datetime.datetime) -> datetime.datetime | None:
    """The most recent start of the maintenance window ("Sun 03:00" weekly, "03:00" daily), server local time."""
    m = re.match(r"^\s*(?:([A-Za-z]{3})[a-z]*\s+)?(\d{1,2}):(\d{2})\s*$", window or "")
    if not m:
        return None
    hh, mm = min(23, int(m.group(2))), min(59, int(m.group(3)))
    cand = now.replace(hour=hh, minute=mm, second=0, microsecond=0)
    if cadence == "daily" or not m.group(1):
        return cand if cand <= now else cand - datetime.timedelta(days=1)
    dow = _DOW.get(m.group(1).lower()[:3])
    if dow is None:
        return None
    cand -= datetime.timedelta(days=(cand.weekday() - dow) % 7)
    return cand if cand <= now else cand - datetime.timedelta(days=7)


def evaluate_due_app_patching(data_dir: Path) -> dict[str, Any] | None:
    """Called from the scheduler loop: run once per maintenance window while the policy is enabled."""
    raw = read_json(data_dir / "v62_app_patching.json", {})
    if not isinstance(raw, dict) or not raw or not raw.get("enabled"):
        return None  # never configured, or switched off
    pol = get_app_patching_policy(data_dir)
    now = datetime.datetime.now()
    start = _app_patch_last_window(pol["maintenance_window"], pol["cadence"], now)
    if not start or now - start > datetime.timedelta(hours=2):
        return None  # only inside the first two hours of the window
    try:
        last = datetime.datetime.fromisoformat(str(pol.get("last_run_at") or "").replace("Z", "+00:00"))
        if last.tzinfo:
            last = last.astimezone().replace(tzinfo=None)
        if last >= start:
            return None
    except ValueError:
        pass
    return run_app_patching_dry_or_live(data_dir, dry_run=False, actor="app-patching schedule")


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
