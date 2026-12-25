"""Slack & Pushover alert channels, NOC maintenance windows, and node incident/uptime timeline."""
from __future__ import annotations

import datetime
import ipaddress
import json
import secrets
import threading
import time
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

from lannoc_common import first_node_ip, now_iso as _now_iso, read_json as _read_json, write_json as _write_json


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


_STATES_LOCK = threading.Lock()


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


def _state_of(node: dict[str, Any]) -> str:
    """"up", "down", or "unknown" for a device that nothing checks, such as one without an address."""
    if isinstance(node.get("online"), bool):
        return "up" if node["online"] else "down"
    return {"online": "up", "offline": "down"}.get(str(node.get("status") or "").strip().lower(), "unknown")


def record_node_states(data_dir: Path, nodes: list[dict[str, Any]]) -> None:
    """Called after a scan: saves the devices whose state has changed since the last one."""
    with _STATES_LOCK:
        data = _read_node_states(data_dir)
        states, events = data["states"], data["events"]
        changed = False
        for n in nodes:
            nid, state = str(n.get("id") or ""), _state_of(n)
            prev = states.get(nid)
            if not nid or state == (prev or "unknown"):
                continue
            changed = True
            if state == "unknown" and not any(e.get("nodeId") == nid and e.get("status") == "up" for e in events):
                # Older versions counted a device that nothing checks as down.
                events[:] = [e for e in events if e.get("nodeId") != nid]
                del states[nid]
                continue
            states[nid] = state
            events.append({
                "id": secrets.token_hex(5),
                "nodeId": nid,
                "name": str(n.get("label") or nid),
                "ip": first_node_ip(n),
                "status": state,
                "ts": int(time.time()),
                "iso": _now_iso(),
            })
        if changed:
            data["events"] = events[-1000:]
            _write_json(_node_state_path(data_dir), data)


def _up_share(spans: list[tuple[int, int, str]], since: int) -> float | None:
    """How much of the time since then the device was up, in percent. Time without a record is left out; None when there is no record."""
    up = seen = 0
    for start, end, state in spans:
        sec = end - max(start, since)
        if sec > 0 and state != "unknown":
            seen += sec
            up += sec if state == "up" else 0
    return round(up / seen * 100.0, 2) if seen else None


def get_incidents_and_uptime(data_dir: Path, days: int = 30) -> dict[str, Any]:
    with _STATES_LOCK:
        data = _read_node_states(data_dir)
    events: list[dict[str, Any]] = sorted(data["events"], key=lambda e: e.get("ts", 0))
    now = int(time.time())
    by_node: dict[str, list[dict[str, Any]]] = {}
    for ev in events:
        by_node.setdefault(str(ev.get("nodeId") or ""), []).append(ev)

    topo = _read_json(data_dir / "topology.json", {})
    uptime = []
    for n in (topo.get("nodes") or []) if isinstance(topo, dict) else []:
        if not isinstance(n, dict) or not n.get("id"):
            continue
        nid = str(n["id"])
        spans = [(int(e.get("ts", 0)), str(e.get("status"))) for e in by_node.get(nid, [])]
        if not spans and nid in data["states"] and events:  # its last change is older than the list, which keeps the newest
            spans = [(int(events[0].get("ts", 0)), str(data["states"][nid]))]
        ends = [ts for ts, _ in spans[1:]] + [now]
        whole = [(ts, end, state) for (ts, state), end in zip(spans, ends)]
        uptime.append({
            "nodeId": nid,
            "name": str(n.get("label") or nid),
            "ip": first_node_ip(n),
            "status": _state_of(n),
            "uptime7d": _up_share(whole, now - 7 * 86400),
            "uptime30d": _up_share(whole, now - days * 86400),
        })
    uptime.sort(key=lambda u: u["uptime30d"] is None)  # devices without a record last
    return {
        "ok": True,
        "events": [e for e in reversed(events) if e.get("status") != "unknown"][:150],
        "uptime": uptime,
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
