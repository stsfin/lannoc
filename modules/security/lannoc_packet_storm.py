"""Broadcast and multicast storms, worked out from switch counters that are sent in, and the approval to shut the port."""
from __future__ import annotations

import secrets
import threading
import time
from pathlib import Path
from typing import Any

from lannoc_common import KeyedError, now_iso as _now_iso, number_between, read_json as _read_json, write_json as _write_json
from lannoc_rmm_endpoint_tools import _audit

_LOCK = threading.Lock()


_STORM_PREV: dict[str, dict[str, Any]] = {}
SAME_STORM_SEC = 600.0  # counters over the limit again within this time belong to the same storm


def _storm_path(data_dir: Path) -> Path:
    return data_dir / "packet_storm_events.json"


def evaluate_packet_storm(
    data_dir: Path,
    device_id: str,
    interface: str,
    bcast_pkts: int,
    mcast_pkts: int,
    err_pkts: int = 0,
    threshold_pps: float = 1000.0,
    ts_now: float | None = None,
) -> dict[str, Any]:
    now = float(ts_now if ts_now is not None else time.time())
    key = f"{device_id}::{interface}"
    with _LOCK:
        prev = _STORM_PREV.pop(key, None)
        if len(_STORM_PREV) >= 5000:  # the counters longest without news
            _STORM_PREV.pop(next(iter(_STORM_PREV)))
        _STORM_PREV[key] = {"ts": now, "bcast": bcast_pkts, "mcast": mcast_pkts, "err": err_pkts}
    bcast_pps = 0.0
    mcast_pps = 0.0
    err_pps = 0.0
    storm = False
    if prev and now > prev["ts"]:
        dt = now - prev["ts"]
        bcast_pps = max(0.0, (bcast_pkts - prev["bcast"]) / dt)
        mcast_pps = max(0.0, (mcast_pkts - prev["mcast"]) / dt)
        err_pps = max(0.0, (err_pkts - prev["err"]) / dt)
        storm = (bcast_pps + mcast_pps) >= float(threshold_pps)
    res = {
        "ok": True,
        "device_id": device_id,
        "interface": interface,
        "bcast_pps": round(bcast_pps, 1),
        "mcast_pps": round(mcast_pps, 1),
        "err_pps": round(err_pps, 1),
        "threshold_pps": float(threshold_pps),
        "storm_detected": storm,
        "isolation_approval_id": "",
    }
    if storm:
        rates = {"bcast_pps": res["bcast_pps"], "mcast_pps": res["mcast_pps"], "last_seen": now}
        with _LOCK:
            rows = _read_json(_storm_path(data_dir), [])
            if not isinstance(rows, list):
                rows = []
            ev = next((r for r in reversed(rows) if isinstance(r, dict) and r.get("device_id") == device_id and r.get("interface") == interface), None)
            same = ev is not None and 0 <= now - float(ev.get("last_seen") or 0) <= SAME_STORM_SEC
            if ev is not None and same:
                ev.update(rates)
            else:
                ev = {"id": "storm_" + secrets.token_hex(4), "ts": _now_iso(), "device_id": device_id, "interface": interface, **rates,
                      "isolation_status": "awaiting_approval"}
                rows.append(ev)
            _write_json(_storm_path(data_dir), rows[-100:])
        res["isolation_approval_id"] = ev["id"]
        if not same:
            _audit(data_dir, "packet_storm_detected", actor="system", detail=f"{device_id} {interface} bcast={res['bcast_pps']}pps mcast={res['mcast_pps']}pps")
    return res


def approve_storm_port_isolation(data_dir: Path, storm_id: str, actor: str = "admin") -> dict[str, Any]:
    with _LOCK:
        rows = _read_json(_storm_path(data_dir), [])
        ev = next((r for r in (rows if isinstance(rows, list) else []) if isinstance(r, dict) and r.get("id") == storm_id), None)
        if not ev:
            return {"ok": False, "error": f"Storm event '{storm_id}' not found", "error_key": "v60ErrStorm"}
        ev["isolation_status"] = "approved_isolated"
        ev["approved_by"] = actor
        ev["approved_at"] = _now_iso()
        _write_json(_storm_path(data_dir), rows)
    _audit(data_dir, "packet_storm_isolation_approved", actor=actor, detail=f"{ev['device_id']} {ev['interface']}")
    return {"ok": True, "event": ev}


def list_packet_storm_events(data_dir: Path) -> dict[str, Any]:
    rows = _read_json(_storm_path(data_dir), [])
    return {"ok": True, "events": list(reversed((rows if isinstance(rows, list) else [])[-50:]))}


def _route_events(req: Any) -> None:
    req.send(200, list_packet_storm_events(req.data_dir))


def _route_evaluate(req: Any) -> None:
    body = req.body()
    device, port = (str(body.get(k) or "").strip()[:120] for k in ("device_id", "interface"))
    if not (device and port):
        raise KeyedError("v60ErrStormPort", "Name the switch (device_id) and its port (interface).")
    counted = [int(number_between(k, body.get(k, 0), 0, 2**64)) for k in ("bcast_pkts", "mcast_pkts", "err_pkts")]
    req.send_result(evaluate_packet_storm(req.data_dir, device, port, *counted,
                                          threshold_pps=number_between("threshold_pps", body.get("threshold_pps", 1000), 1, 1e9)))


def _route_approve(req: Any) -> None:
    req.send_result(approve_storm_port_isolation(req.data_dir, str(req.body().get("storm_id") or ""), actor=req.actor()))


ROUTES = [
    ("GET", "/api/v60/packet-storm/events",   _route_events, "audit"),
    ("POST", "/api/v60/packet-storm/evaluate", _route_evaluate, "audit"),
    ("POST", "/api/v60/packet-storm/approve",  _route_approve, "audit"),
]
