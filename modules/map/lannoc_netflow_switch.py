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

# 1. NetFlow / sFlow: one collector for every card, in modules/map/lannoc_netflow.py. These names stay for old imports.
import lannoc_netflow as _nf  # noqa: E402

_record_flow = _nf.record_flow
_parse_netflow_v5 = _nf.parse_netflow_v5


def start_netflow_collector(netflow_port: int = 2055, sflow_port: int = 6343) -> Dict[str, Any]:
    _nf.start(netflow_port, sflow_port)
    return _nf.matrix_view()


def stop_netflow_collector() -> Dict[str, Any]:
    _nf.stop()
    return _nf.matrix_view()


def ingest_netflow_sample(body: Dict[str, Any], topology: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    return _nf.ingest_sample(body, topology=topology)


def get_netflow_matrix(topology: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    return _nf.matrix_view(topology)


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
def route_v52_switch_actions_list(req: Any) -> None:
    req.send(200, list_switch_port_actions(req.data_dir))


def route_v52_switch_action_exec(req: Any) -> None:
    body = req.body()
    saved = req.settings()
    req.send_result(execute_switch_port_action(
        req.data_dir, saved, req.topology(), body, save_topology_fn=req.service("save_topology"),
    ))


ROUTES = [
    ("GET", "/api/v52/switch/port-actions", route_v52_switch_actions_list, "ops_radars"),
    ("POST", "/api/v52/switch/port-action", route_v52_switch_action_exec, "ops_radars"),
]
