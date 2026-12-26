"""When devices went up and down, and their uptime from that (/api/noc/incidents)."""
from __future__ import annotations

import secrets
import threading
import time
from pathlib import Path
from typing import Any

from lannoc_common import active_map_file, first_node_ip, now_iso as _now_iso, read_json as _read_json, write_json as _write_json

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

    topo = _read_json(active_map_file(data_dir), {})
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


def route_incidents_get(req: Any) -> None:
    try:
        days = max(1, min(90, int(req.query("days", "30") or 30)))
    except Exception:
        days = 30
    req.send(200, get_incidents_and_uptime(req.data_dir, days=days))


# HTTP routes (modules/core/lannoc_router.py)
ROUTES = [
    ("GET", "/api/noc/incidents", route_incidents_get, None),
]
