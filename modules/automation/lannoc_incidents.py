"""Slack & Pushover alert channels, NOC maintenance windows, and node incident/uptime timeline."""
from __future__ import annotations

import datetime
import ipaddress
import json
import secrets
import time
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

from lannoc_common import now_iso as _now_iso, read_json as _read_json, write_json as _write_json


def send_slack_alert(webhook_url: str, title: str, text: str) -> tuple[bool, str]:
    url = str(webhook_url or "").strip()
    if not url.startswith(("https://", "http://")):
        return False, "Slack webhook URL must start with http:// or https://"
    payload = {"text": f"*{title}*\n{text}"}
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json", "User-Agent": "LAN-NOC/2.2"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=8) as resp:
            return (200 <= resp.status < 300), f"HTTP {resp.status}"
    except Exception as exc:
        return False, str(exc)


def send_pushover_alert(app_token: str, user_key: str, title: str, message: str, priority: int = 0) -> tuple[bool, str]:
    tok = str(app_token or "").strip()
    usr = str(user_key or "").strip()
    if not tok or not usr:
        return False, "Pushover app token and user key are required"
    form = urllib.parse.urlencode({
        "token": tok,
        "user": usr,
        "title": title[:250],
        "message": message[:1024],
        "priority": str(int(priority)),
    }).encode("utf-8")
    req = urllib.request.Request(
        "https://api.pushover.net/1/messages.json",
        data=form,
        headers={"Content-Type": "application/x-www-form-urlencoded", "User-Agent": "LAN-NOC/2.2"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=8) as resp:
            return (200 <= resp.status < 300), f"HTTP {resp.status}"
    except Exception as exc:
        return False, str(exc)


# Maintenance windows live in one store, modules/rmm/lannoc_maintenance.py (maintenance_windows.json); the
# NOC card and the RMM calendar both edit it. These names stay for older callers.
import lannoc_maintenance as _mw  # noqa: E402


def _with_noc_view(w: dict[str, Any]) -> dict[str, Any]:
    """A window plus the old NOC fields (target / mode / start / end) for anything that still reads them."""
    rec = dict(w)
    rec["target"] = str(w.get("scope_id") or "all") if w.get("scope_type") == "device" else str(w.get("scope_type") or "all")
    rec["mode"] = "once" if w.get("recurrence") == "once" else str(w.get("recurrence") or "once")
    if rec["mode"] == "once":
        rec["start"], rec["end"] = str(w.get("start_iso") or ""), str(w.get("end_iso") or "")
    else:
        h, m = (int(x) for x in str(w.get("start_time") or "02:00").split(":")[:2])
        e = (h * 60 + m + int(w.get("duration_min") or 60)) % 1440
        rec["start"], rec["end"] = f"{h:02d}:{m:02d}", f"{e // 60:02d}:{e % 60:02d}"
    return rec


def get_maintenance_windows(data_dir: Path) -> list[dict[str, Any]]:
    return [_with_noc_view(w) for w in _mw.list_windows(data_dir)["windows"]]


def save_maintenance_windows(data_dir: Path, windows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The old NOC API: the posted list is the whole set of windows the NOC card made. Windows the RMM
    calendar made are left alone; NOC windows missing from the list are deleted."""
    with _mw._LOCK:
        current = _mw._load(data_dir)
        posted: list[dict[str, Any]] = []
        for w in windows or []:
            if not isinstance(w, dict):
                continue
            if "recurrence" not in w:
                old_id = str(w.get("id") or "")
                w = _mw._from_noc_row(w)
                if old_id.startswith("mw_"):
                    w["id"] = old_id
            posted.append(w)
        keep_ids = {str(w.get("id")) for w in posted}
        kept = [x for x in current if x.get("converted_from") != "noc" or str(x.get("id")) in keep_ids]
        by_id = {str(x.get("id")): i for i, x in enumerate(kept)}
        for w in posted:
            i = by_id.get(str(w.get("id")))
            if i is None:
                kept.append(w)
            else:
                kept[i] = w
        _mw._save(data_dir, kept)
    return get_maintenance_windows(data_dir)


def is_in_maintenance(data_dir: Path, ip: str = "", node_id: str = "", label: str = "", room: str = "") -> bool:
    return _mw.is_device_in_maintenance(data_dir, ip=ip, node_id=node_id, label=label, room=room)


def _node_state_path(data_dir: Path) -> Path:
    path = data_dir / "node_state_events.json"
    if not path.exists():
        legacy = _read_json(data_dir / "incidents.json", None)
        if isinstance(legacy, dict) and isinstance(legacy.get("events"), list):
            _write_json(path, legacy)
    return path


def _read_node_states(data_dir: Path) -> dict[str, Any]:
    data = _read_json(_node_state_path(data_dir), None)
    if not isinstance(data, dict):
        data = {}
    if not isinstance(data.get("states"), dict):
        data["states"] = {}
    if not isinstance(data.get("events"), list):
        data["events"] = []
    return data


def record_incident_transition(data_dir: Path, node_id: str, name: str, ip: str, new_status: str) -> None:
    path = _node_state_path(data_dir)
    data = _read_node_states(data_dir)
    states = data.setdefault("states", {})
    events = data.setdefault("events", [])
    prev = states.get(node_id)
    norm_status = "up" if str(new_status).lower() in ("up", "online", "true") else "down"
    if prev == norm_status:
        return
    states[node_id] = norm_status
    events.append({
        "id": secrets.token_hex(5),
        "nodeId": node_id,
        "name": name,
        "ip": ip,
        "status": norm_status,
        "ts": int(time.time()),
        "iso": _now_iso(),
    })
    if len(events) > 1000:
        data["events"] = events[-1000:]
    _write_json(path, data)


def get_incidents_and_uptime(data_dir: Path, days: int = 30) -> dict[str, Any]:
    data = _read_node_states(data_dir)
    events: list[dict[str, Any]] = data["events"]
    now = int(time.time())
    cutoff_7 = now - 7 * 86400
    cutoff_30 = now - days * 86400

    by_node: dict[str, list[dict[str, Any]]] = {}
    for ev in events:
        by_node.setdefault(ev.get("nodeId", ""), []).append(ev)

    uptime_map: dict[str, dict[str, Any]] = {}
    for nid, evs in by_node.items():
        evs_sorted = sorted(evs, key=lambda x: x.get("ts", 0))
        down_7 = 0
        down_30 = 0
        down_start = None
        last_name = evs_sorted[-1].get("name", nid)
        last_ip = evs_sorted[-1].get("ip", "")
        for ev in evs_sorted:
            ts = int(ev.get("ts", 0))
            if ev.get("status") == "down":
                if down_start is None:
                    down_start = ts
            elif ev.get("status") == "up" and down_start is not None:
                down_30 += max(0, min(now, ts) - max(cutoff_30, down_start))
                down_7 += max(0, min(now, ts) - max(cutoff_7, down_start))
                down_start = None
        if down_start is not None:
            down_30 += max(0, now - max(cutoff_30, down_start))
            down_7 += max(0, now - max(cutoff_7, down_start))
        uptime_map[nid] = {
            "nodeId": nid,
            "name": last_name,
            "ip": last_ip,
            "status": data.get("states", {}).get(nid, "up"),
            "uptime7d": round(max(0.0, 100.0 - (down_7 / (7 * 86400)) * 100.0), 2),
            "uptime30d": round(max(0.0, 100.0 - (down_30 / (days * 86400)) * 100.0), 2),
        }

    topo = _read_json(data_dir / "topology.json", {})
    topo_nodes = (topo.get("nodes") or []) if isinstance(topo, dict) else []
    hist_raw = _read_json(data_dir / "history.json", [])
    hist_snaps = hist_raw if isinstance(hist_raw, list) else (hist_raw.get("snapshots") if isinstance(hist_raw, dict) else [])
    if isinstance(hist_snaps, list) and hist_snaps:
        snap_counts: dict[str, list[int]] = {}
        for snap in hist_snaps[-200:]:
            if not isinstance(snap, dict):
                continue
            for sn in (snap.get("nodes") or []):
                if not isinstance(sn, dict):
                    continue
                snid = str(sn.get("id") or "")
                if not snid:
                    continue
                c = snap_counts.setdefault(snid, [0, 0])
                c[1] += 1
                if bool(sn.get("online")) or str(sn.get("status") or "").lower() == "online":
                    c[0] += 1
    else:
        snap_counts = {}

    for n in topo_nodes:
        if not isinstance(n, dict):
            continue
        nid = str(n.get("id") or "")
        if not nid or nid in uptime_map:
            continue
        ip_s = str(n.get("ip") or "").strip()
        if not ip_s and isinstance(n.get("ips"), list) and n["ips"]:
            ip_s = str(n["ips"][0] or "").strip()
        alive = bool(n.get("online")) or str(n.get("status") or "").lower() == "online"
        if nid in snap_counts and snap_counts[nid][1] > 0:
            pct = round((snap_counts[nid][0] / snap_counts[nid][1]) * 100.0, 2)
        else:
            pct = 100.0 if alive else 0.0
        uptime_map[nid] = {
            "nodeId": nid,
            "name": str(n.get("label") or nid),
            "ip": ip_s,
            "status": "up" if alive else "down",
            "uptime7d": pct,
            "uptime30d": pct,
        }

    return {
        "ok": True,
        "events": list(reversed(events[-150:])),
        "uptime": list(uptime_map.values()),
    }


# ── HTTP routes (served through modules/core/lannoc_router.py) ──────────────

def route_maint_get(req: Any) -> None:
    req.send(200, {"ok": True, "windows": get_maintenance_windows(req.data_dir)})


def route_maint_save(req: Any) -> None:
    body = req.body(allow_empty=True)
    req.send(200, {"ok": True, "windows": save_maintenance_windows(req.data_dir, body.get("windows") or [])})


def route_incidents_get(req: Any) -> None:
    try:
        days = max(1, min(90, int(req.query("days", "30") or 30)))
    except Exception:
        days = 30
    req.send(200, get_incidents_and_uptime(req.data_dir, days=days))


ROUTES = [
    ("GET", "/api/noc/maintenance", route_maint_get, None),
    ("POST", "/api/noc/maintenance", route_maint_save, None),
    ("GET", "/api/noc/incidents", route_incidents_get, None),
]
