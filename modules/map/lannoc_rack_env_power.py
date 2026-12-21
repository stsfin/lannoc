"""Rack environmental/leak sensors and dual-PSU/UPS power redundancy planner.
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


# ── HTTP Router table (modules/core/lannoc_router.py) ────────────────────────
def route_v52_rack_env_get(req: Any) -> None:
    req.send(200, get_rack_env_sensors(req.data_dir))


def route_v52_rack_env_save(req: Any) -> None:
    req.send(200, save_rack_env_sensor(req.data_dir, req.body()))


def route_v52_rack_env_delete(req: Any) -> None:
    req.send(200, delete_rack_env_sensor(req.data_dir, str(req.body().get("id") or "")))


def route_v52_rack_env_poll(req: Any) -> None:
    req.send(200, poll_rack_env_sensors(req.data_dir, req.settings()))


def route_v52_rack_redundancy(req: Any) -> None:
    sim = req.query("simulate", "none").strip().lower()
    req.send(200, analyze_rack_redundancy(req.data_dir, simulate_failure=sim))


ROUTES = [
    ("GET", "/api/v52/rack-env", route_v52_rack_env_get, "rack_ipam"),
    ("POST", "/api/v52/rack-env", route_v52_rack_env_save, "rack_ipam"),
    ("POST", "/api/v52/rack-env/delete", route_v52_rack_env_delete, "rack_ipam"),
    ("POST", "/api/v52/rack-env/poll", route_v52_rack_env_poll, "rack_ipam"),
    ("GET", "/api/v52/rack-redundancy", route_v52_rack_redundancy, "rack_ipam"),
]
