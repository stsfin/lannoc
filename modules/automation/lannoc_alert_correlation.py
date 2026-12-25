"""Which offline device is the cause, which devices behind it are only cut off, and which keep going up and down.

It only shows this: alerts are sent as before, nothing is muted or passed on to somebody else (docs/ROADMAP.md).
A device is cut off when no way from the router reaches it without passing a device that is offline. The direction in which
somebody drew a line on the map says nothing. Ups and downs are counted in the outage log (lannoc_device_uptime.py).
"""
from __future__ import annotations

import time
from collections import deque
from pathlib import Path
from typing import Any

from lannoc_common import NumberError, now_iso, number_between, read_json, to_float, write_json
from lannoc_msp_fleet_data import map_nodes, node_kind

_LIMITS = {"flapping_threshold": (4, 2, 100), "flapping_window_min": (15, 1, 1440)}  # default, lowest, highest


def _corr_path(data_dir: Path) -> Path:
    return data_dir / "alert_correlation.json"


def get_alert_correlation_config(data_dir: Path) -> dict[str, Any]:
    raw = read_json(_corr_path(data_dir), {})
    cfg = {}
    for key, (default, low, high) in _LIMITS.items():
        num = to_float(raw.get(key)) if isinstance(raw, dict) else None
        cfg[key] = int(num) if num is not None and low <= num <= high else default
    return {"ok": True, "config": cfg}


def save_alert_correlation_config(data_dir: Path, payload: dict[str, Any]) -> dict[str, Any]:
    cfg = get_alert_correlation_config(data_dir)["config"]
    try:
        for key, (_default, low, high) in _LIMITS.items():
            if key in payload:
                cfg[key] = int(number_between(key, payload[key], low, high))
    except NumberError as exc:
        return exc.refusal()
    write_json(_corr_path(data_dir), {**cfg, "updated_at": now_iso()})
    return {"ok": True, "config": cfg}


def _transitions(data_dir: Path, window_min: int) -> dict[str, int]:
    """How often each device went up or down within the window."""
    raw = read_json(data_dir / "node_state_events.json", {})
    since, out = time.time() - window_min * 60, {}
    for ev in (raw.get("events") if isinstance(raw, dict) else None) or []:
        if isinstance(ev, dict) and (to_float(ev.get("ts")) or 0) >= since:
            nid = str(ev.get("nodeId") or "")
            out[nid] = out.get(nid, 0) + 1
    return out


def _starts(nodes: dict[str, dict[str, Any]], near: dict[str, set[str]], has_parent: set[str]) -> list[str]:
    """Where the network begins: the router at the internet line, not one that sits behind it. An internet outage cuts off nothing inside."""
    kinds = {nid: node_kind(n) for nid, n in nodes.items()}
    routers = [nid for nid, kind in kinds.items() if kind in ("router", "firewall", "gateway")]
    at_the_line = [nid for nid in routers if any(kinds[x] in ("wan", "modem") for x in near[nid])]
    group = at_the_line or routers or [nid for nid, kind in kinds.items() if kind == "modem"] or [nid for nid in nodes if nid not in has_parent]
    return [nid for nid in group if nodes[nid].get("online") is not False] or group


def _causes(topology: dict[str, Any] | None, down: set[str]) -> dict[str, str]:
    """For each device that is down and cut off: the offline device it sits behind."""
    nodes = {str(n.get("id")): n for n in map_nodes(topology) if n.get("id")}
    near: dict[str, set[str]] = {nid: set() for nid in nodes}
    has_parent = set()
    links = [(lk.get("from") or lk.get("source"), lk.get("to") or lk.get("target")) for lk in (topology or {}).get("links") or [] if isinstance(lk, dict)]
    for a, b in ((str(x), str(y)) for x, y in links):
        if a in near and b in near and a != b:
            near[a].add(b)
            near[b].add(a)
            has_parent.add(b)
    starts = _starts(nodes, near, has_parent)
    reached, first = set(), [s for s in starts if s in down]  # first: offline, but the way to it works
    todo = deque(s for s in starts if s not in down)
    reached.update(todo)
    while todo:
        for nid in sorted(near[todo.popleft()] - reached):
            reached.add(nid)
            (first if nid in down else todo).append(nid)
    cause = {nid: nid for nid in first}
    todo = deque(first)
    while todo:
        cur = todo.popleft()
        for nid in sorted(near[cur]):
            if nid not in cause and nid not in reached:
                cause[nid] = cause[cur]
                todo.append(nid)
    return {nid: root for nid, root in cause.items() if nid in down and root != nid}


def evaluate_alert_correlation(data_dir: Path, topology: dict[str, Any] | None = None, alerts: list[Any] | None = None) -> dict[str, Any]:
    """alerts: [{node_id, transitions}] to look at instead of what is offline on the map now."""
    cfg = get_alert_correlation_config(data_dir)["config"]
    nodes = {str(n.get("id")): n for n in map_nodes(topology) if n.get("id")}
    counted = _transitions(data_dir, cfg["flapping_window_min"])
    if alerts is None:
        down = {nid for nid, n in nodes.items() if n.get("online") is False}
    else:
        given = [a for a in alerts if isinstance(a, dict) and str(a.get("node_id") or "").strip()]
        down = {str(a["node_id"]) for a in given}
        counted = {str(a["node_id"]): int(to_float(a["transitions"]) or 0) for a in given if "transitions" in a} | {
            nid: n for nid, n in counted.items() if nid in down and not any("transitions" in a and str(a["node_id"]) == nid for a in given)}

    def row(nid: str) -> dict[str, Any]:
        return {"node_id": nid, "label": str((nodes.get(nid) or {}).get("label") or nid)}
    cause = _causes(topology, down)
    groups: dict[str, dict[str, Any]] = {}
    for nid in sorted(cause):
        root = cause[nid]
        groups.setdefault(root, {"root_node_id": root, "root_label": row(root)["label"], "downstream": []})["downstream"].append(row(nid))
    flapping = [{**row(nid), "transitions": n} for nid, n in sorted(counted.items(), key=lambda x: -x[1]) if n >= cfg["flapping_threshold"] and (nid in nodes or nid in down)]
    roots = [row(nid) for nid in sorted(down) if nid not in cause]
    return {"ok": True, "offline_count": len(down), "root_alert_count": len(roots), "grouped_count": len(cause), "root_alerts": roots,
            "groups": list(groups.values()), "flapping": flapping, "config": cfg}


def _route_config_get(req: Any) -> None:
    req.send(200, get_alert_correlation_config(req.data_dir))


def _route_config_save(req: Any) -> None:
    req.send_result(save_alert_correlation_config(req.data_dir, req.body()))


def _route_evaluate(req: Any) -> None:
    req.send(200, evaluate_alert_correlation(req.data_dir, req.topology()))


def _route_evaluate_given(req: Any) -> None:
    alerts = req.body().get("alerts")
    req.send(200, evaluate_alert_correlation(req.data_dir, req.topology(), alerts=alerts if isinstance(alerts, list) else None))


ROUTES = [
    ("GET",  "/api/v63/alert-correlation/config",   _route_config_get,     None),
    ("POST", "/api/v63/alert-correlation/config",   _route_config_save,    None),
    ("GET",  "/api/v63/alert-correlation/evaluate", _route_evaluate,       None),
    ("POST", "/api/v63/alert-correlation/evaluate", _route_evaluate_given, None),
]
