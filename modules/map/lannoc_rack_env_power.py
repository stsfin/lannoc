"""Rack sensors: temperature, humidity, water leak and cabinet door (/api/v52/rack-env*).

Values come from Home Assistant, a Shelly device, SNMP, or are typed by hand. serve_map polls them every five minutes;
a sensor that crosses a limit, or finds water or an open door, sends an alert once, and another when it is fine again.
A sensor that cannot be read keeps its last value and says why it is old.
"""
from __future__ import annotations

import json
import ssl
import threading
import time
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any, Callable, Dict, Optional

from lannoc_common import KeyedError, now_iso, read_json, to_float, write_json

_LOCK = threading.RLock()
_LIMITS = {"temp": (10.0, 38.0), "humidity": (20.0, 75.0)}  # (low, high) when none is set
_UNITS = {"temp": "°C", "humidity": "%"}
_WET = ("wet", "leak", "on", "true", "1", "detected")
_OPEN = ("open", "on", "true", "1")
_DRY = ("dry", "off", "false", "0", "ok", "closed", "close", "clear")


def _rack_env_file(data_dir: Path) -> Path:
    return data_dir / "v52_rack_env.json"


def _load(data_dir: Path) -> Dict[str, Any]:
    raw = read_json(_rack_env_file(data_dir), {})
    raw = raw if isinstance(raw, dict) else {}
    return {"lastPoll": "", **raw, "sensors": [s for s in raw.get("sensors") or [] if isinstance(s, dict)]}


def _evaluate_sensor_status(s: Dict[str, Any]) -> str:
    """ok, warn, critical, or unknown when there is no usable reading."""
    stype, val = str(s.get("type") or "temp").lower(), s.get("value")
    if stype in ("leak", "door"):
        text = str(val).strip().lower()
        if text in (_WET if stype == "leak" else _OPEN):
            return "critical" if stype == "leak" else "warn"
        return "ok" if text in _DRY else "unknown"
    num = to_float(val)
    if num is None:
        return "unknown"
    low, high = _LIMITS.get(stype, (None, None))
    low = to_float(s.get("minThreshold")) if to_float(s.get("minThreshold")) is not None else low
    high = to_float(s.get("maxThreshold")) if to_float(s.get("maxThreshold")) is not None else high
    if high is not None and num >= high:
        return "critical"
    if (high is not None and high > 0 and num >= high * 0.9) or (low is not None and num <= low):
        return "warn"
    return "ok"


def _mask_entity_id(source: str, entity_id: str) -> str:
    if str(source or "").lower() == "snmp" and "://" in str(entity_id or "") and "@" in str(entity_id or ""):
        scheme, rest = str(entity_id).split("://", 1)
        if "@" in rest:  # the last one: a community may hold an @ itself
            return f"{scheme}://***@{rest.rsplit('@', 1)[1]}"
    return str(entity_id or "")


def get_rack_env_sensors(data_dir: Path) -> Dict[str, Any]:
    raw = _load(data_dir)
    rows = [{**s, "entityId": _mask_entity_id(s.get("source", ""), s.get("entityId", "")), "status": _evaluate_sensor_status(s)} for s in raw["sensors"]]
    return {"ok": True, "sensors": rows, "alertCount": sum(s["status"] in ("critical", "warn") for s in rows), "lastPoll": raw["lastPoll"]}


def save_rack_env_sensor(data_dir: Path, body: Dict[str, Any]) -> Dict[str, Any]:
    stype = str(body.get("type") or "temp").strip().lower()
    value = body.get("value")
    item = {
        "id": str(body.get("id") or f"env-{int(time.time() * 1000)}").strip(),
        "name": str(body.get("name") or "Rack Sensor").strip()[:80],
        "rack": str(body.get("rack") or "Main Rack").strip()[:64],
        "type": stype,  # temp | humidity | leak | door
        "source": str(body.get("source") or "manual").strip().lower(),  # manual | ha | shelly | snmp
        "entityId": str(body.get("entityId") or "").strip()[:140],
        "value": "" if value is None else value,
        "unit": str(body.get("unit") or _UNITS.get(stype, "")).strip()[:8],
        "minThreshold": to_float(body.get("minThreshold")),
        "maxThreshold": to_float(body.get("maxThreshold")),
        "updatedAt": now_iso() if value not in (None, "") else "",
    }
    with _LOCK:
        raw = _load(data_dir)
        prev = next((x for x in raw["sensors"] if x.get("id") == item["id"]), None)
        if prev is None and len(raw["sensors"]) >= 60:
            raise KeyedError("rackEnvFull", "At most 60 rack sensors can be saved.")
        if prev:
            if prev.get("alerted"):
                item["alerted"] = prev["alerted"]
            if prev.get("lastError"):
                item["lastError"] = prev["lastError"]
            if item["source"] == "snmp" and "://***@" in item["entityId"]:
                prev_ent = str(prev.get("entityId") or "")
                if _mask_entity_id("snmp", prev_ent) == item["entityId"]:
                    item["entityId"] = prev_ent
        raw["sensors"] = [x for x in raw["sensors"] if x.get("id") != item["id"]] + [item]
        write_json(_rack_env_file(data_dir), raw)
    return get_rack_env_sensors(data_dir)


def delete_rack_env_sensor(data_dir: Path, sensor_id: str) -> Dict[str, Any]:
    with _LOCK:
        raw = _load(data_dir)
        raw["sensors"] = [x for x in raw["sensors"] if x.get("id") != sensor_id]
        write_json(_rack_env_file(data_dir), raw)
    return get_rack_env_sensors(data_dir)


def _get_json(url: str, headers: Optional[Dict[str, str]] = None, timeout: float = 6, insecure: bool = False) -> Any:
    ctx = ssl._create_unverified_context() if insecure else None
    with urllib.request.urlopen(urllib.request.Request(url, headers=headers or {}), timeout=timeout, context=ctx) as resp:
        return json.loads(resp.read().decode("utf-8", "ignore"))


def shelly_reading(data: Any, stype: str) -> Any:
    """The value of a Shelly status answer: first generation (tmp, hum, flood) or Gen2 and later ("temperature:0"), or None."""
    if not isinstance(data, dict):
        return None

    def part(name: str) -> Dict[str, Any]:
        return next((v for k, v in data.items() if (k == name or k.startswith(f"{name}:")) and isinstance(v, dict)), {})
    if stype == "temp":
        got = part("temperature").get("tC")
        return got if got is not None else part("tmp").get("tC", part("tmp").get("value"))
    if stype == "humidity":
        got = part("humidity").get("rh")
        return got if got is not None else part("hum").get("value")
    if stype == "leak":
        wet = part("flood").get("alarm", data.get("flood"))
        return None if not isinstance(wet, bool) else ("on" if wet else "off")
    if stype == "door":
        door = part("sensor").get("state")
        return door if door in ("open", "close") else None
    return None


def _snmp_reading(spec: str) -> Any:
    """ "snmp://community@host[:port]/1.3.6.1...[?div=10]" or "host 1.3.6.1..." (community public)."""
    from snmp_client import snmp_get
    if spec.startswith("snmp://"):
        u = urllib.parse.urlparse(spec)
        host, port, comm, oid = u.hostname or "", u.port or 161, urllib.parse.unquote(u.username or "public"), u.path.strip("/")
        div = to_float((urllib.parse.parse_qs(u.query).get("div") or ["1"])[0]) or 1.0
    else:
        host, oid = (spec.split(None, 1) + ["", ""])[:2]
        port, comm, div = 161, "public", 1.0
    val = next(iter(snmp_get(host, [oid.strip()], community=comm, port=port, timeout=2.5).values()), None)
    num = to_float(val)
    return round(num / div, 2) if num is not None else val


def poll_rack_env_sensors(data_dir: Path, saved: Dict[str, Any], notify: Optional[Callable[..., Any]] = None) -> Dict[str, Any]:
    """Reads every sensor that has a source, stores what came and alerts when one crosses a limit or is fine again."""
    from lannoc_ha_power import ha_url_and_token
    todo = [s for s in _load(data_dir)["sensors"] if s.get("source") in ("ha", "shelly", "snmp")]
    ha_states: Dict[str, Any] = {}
    ha_error = ""
    if any(s["source"] == "ha" for s in todo):
        ha_url, ha_tok = ha_url_and_token(saved or {})
        try:
            if not ha_url or not ha_tok:
                raise RuntimeError("Home Assistant is not set up")
            rows = _get_json(f"{ha_url}/api/states", {"Authorization": f"Bearer {ha_tok}"}, insecure=True)
            ha_states = {str(x.get("entity_id") or ""): x.get("state") for x in rows if isinstance(x, dict)}
        except Exception as exc:
            ha_error = str(exc)[:160]
    got: Dict[str, tuple[Any, str]] = {}  # sensor id -> (value or None, why not)
    for s in todo:
        where = str(s.get("entityId") or "").strip()
        try:
            if s["source"] == "ha":
                val = ha_states.get(where)
                if val in (None, "unknown", "unavailable"):
                    raise RuntimeError(ha_error or f"{where or '?'}: {val or 'not found'}")
            elif s["source"] == "shelly":
                url = where if where.startswith(("http://", "https://")) else f"http://{where}/status"
                val = shelly_reading(_get_json(url, timeout=4), str(s.get("type")))
            else:
                val = _snmp_reading(where)
            got[s["id"]] = (val, "" if val is not None else "No reading in the answer")
        except Exception as exc:
            got[s["id"]] = (None, str(exc)[:160])

    alerts = []
    with _LOCK:
        raw = _load(data_dir)  # again: a sensor may have been added or removed meanwhile
        for s in raw["sensors"]:
            val, why = got.get(s.get("id"), (None, ""))
            if s.get("id") in got:
                s["lastError"] = why
                if val is not None:
                    s["value"], s["updatedAt"] = val, now_iso()
            status, before = _evaluate_sensor_status(s), str(s.get("alerted") or "ok")
            if status != "unknown" and status != before:
                s["alerted"] = status
                alerts.append((s, status))
        raw["lastPoll"] = now_iso()
        write_json(_rack_env_file(data_dir), raw)
    for s, status in alerts if notify else []:
        text = f"{s.get('name')} ({s.get('rack')}): {s.get('value')}{s.get('unit') or ''}"
        notify("rack_sensor_ok" if status == "ok" else f"rack_sensor_{status}", str(s["id"]), str(s.get("name")),
               f"{text}, back to normal" if status == "ok" else text, now_iso())
    return {**get_rack_env_sensors(data_dir), "pulled": sum(v is not None for v, _ in got.values())}


# ── HTTP routes (modules/core/lannoc_router.py) ──────────────────────────────
def route_v52_rack_env_get(req: Any) -> None:
    req.send(200, get_rack_env_sensors(req.data_dir))


def route_v52_rack_env_save(req: Any) -> None:
    req.send(200, save_rack_env_sensor(req.data_dir, req.body()))


def route_v52_rack_env_delete(req: Any) -> None:
    req.send(200, delete_rack_env_sensor(req.data_dir, str(req.body().get("id") or "")))


def route_v52_rack_env_poll(req: Any) -> None:
    req.send(200, poll_rack_env_sensors(req.data_dir, req.settings(), req.alert_callback()))


ROUTES = [
    ("GET", "/api/v52/rack-env", route_v52_rack_env_get, "rack_ipam"),
    ("POST", "/api/v52/rack-env", route_v52_rack_env_save, "rack_ipam"),
    ("POST", "/api/v52/rack-env/delete", route_v52_rack_env_delete, "rack_ipam"),
    ("POST", "/api/v52/rack-env/poll", route_v52_rack_env_poll, "rack_ipam"),
]
