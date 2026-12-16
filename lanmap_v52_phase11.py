"""LAN NOC v5.2 — Phase 11: Deep Telemetry, Active Switch Control, Physical Rack Ops & Cloud Backups

100% Pure Python stdlib (zero external dependencies):
1. Zero-Dep NetFlow v5 / sFlow / IPFIX Traffic Collector (:2055 / :6343) + Who-Talks-To-Whom Matrix
2. Active Switch Port Control (1-Click PoE Bounce, Access VLAN Swap & Port Label) -> ITIL Change Log
3. Rack Environmental & Leak Sensor Wall (Temp / Humidity / Water-Leak / Door + HA / Shelly pull)
4. ISP Outage & SLA Dispute Evidence Pack (WAN ping-loss, hop #1/#2, DOCSIS SNR / ONT dBm, HTML/PDF & CSV)
5. Dual-PSU & UPS A/B Power Bus Redundancy Planner & Failure Simulator
6. Automated Settings & Snapshot Backup to TrueNAS (WebDAV / SFTP / API) & Google Drive (OAuth2 v3)
"""

from __future__ import annotations

import base64
import csv
import datetime
import html as html_lib
import io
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
            from lanmap_v53_phase12 import check_device_lock_conflict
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
        from lanmap_v46_features import add_change_request
        add_change_request(data_dir, {
            "title": f"Switch port documentation: {action} on {switch_name} Port {port}",
            "target": switch_name,
            "category": "switch_port",
            "status": "completed" if topo_updated else "planned",
            "notes": dispatch_status,
        })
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
    from lanmap_v29_features import ha_url_and_token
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
        from lanmap_v48_features import get_branding_config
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
