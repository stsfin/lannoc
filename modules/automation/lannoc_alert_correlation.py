"""Outage root-cause correlation, downstream/flapping alert suppression, and unacknowledged escalation.

A device is cut off when no path from the router reaches it without passing an offline device.
When suppression is active:
- Alerts for devices cut off behind an offline device are held back and listed in the alert of that device. Only a device
  marked critical raises an alert, so nothing is held back behind one that is not.
- Flapping devices emit at most one alert per flapping window.
- Unacknowledged root-cause alerts escalate after ``escalation_min`` minutes.
- Every held-back alert is persisted and returned in ``suppressed`` so nothing is hidden silently.
"""
from __future__ import annotations

import threading
import time
from collections import deque
from pathlib import Path
from typing import Any, Callable

from lannoc_common import NumberError, now_iso, number_between, read_json, to_float, write_json
from lannoc_msp_fleet_data import map_nodes, node_kind

_LIMITS = {
    "flapping_threshold": (4, 2, 100),
    "flapping_window_min": (15, 1, 1440),
    "escalation_min": (30, 1, 1440),
}
_STATE_LOCK = threading.Lock()


def _corr_path(data_dir: Path) -> Path:
    return data_dir / "alert_correlation.json"


def _state_path(data_dir: Path) -> Path:
    return data_dir / "alert_correlation_state.json"


def _load_state(data_dir: Path) -> dict[str, Any]:
    raw = read_json(_state_path(data_dir), {})
    if not isinstance(raw, dict):
        raw = {}
    return {
        "suppressed": [x for x in (raw.get("suppressed") or []) if isinstance(x, dict)][-100:],
        "flap_sent": dict(raw.get("flap_sent") or {}) if isinstance(raw.get("flap_sent"), dict) else {},
        "pending": dict(raw.get("pending") or {}) if isinstance(raw.get("pending"), dict) else {},
    }


def _save_state(data_dir: Path, st: dict[str, Any]) -> None:
    write_json(_state_path(data_dir), st)


def get_alert_correlation_config(data_dir: Path) -> dict[str, Any]:
    raw = read_json(_corr_path(data_dir), {})
    raw_d = raw if isinstance(raw, dict) else {}
    cfg: dict[str, Any] = {}
    for key, (default, low, high) in _LIMITS.items():
        num = to_float(raw_d.get(key))
        cfg[key] = int(num) if num is not None and low <= num <= high else default
    cfg["suppress_downstream"] = bool(raw_d.get("suppress_downstream", True))
    cfg["suppress_flapping"] = bool(raw_d.get("suppress_flapping", True))
    return {"ok": True, "config": cfg}


def save_alert_correlation_config(data_dir: Path, payload: dict[str, Any]) -> dict[str, Any]:
    cfg = get_alert_correlation_config(data_dir)["config"]
    try:
        for key, (_default, low, high) in _LIMITS.items():
            if key in payload:
                cfg[key] = int(number_between(key, payload[key], low, high))
    except NumberError as exc:
        return exc.refusal()
    if "suppress_downstream" in payload:
        cfg["suppress_downstream"] = bool(payload["suppress_downstream"])
    if "suppress_flapping" in payload:
        cfg["suppress_flapping"] = bool(payload["suppress_flapping"])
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


def correlate_offline_alert(
    data_dir: Path,
    topology: dict[str, Any] | None,
    node_id: str,
    label: str,
    detail: str,
    now_epoch: float | None = None,
) -> dict[str, Any]:
    """Decide whether to send, enrich, or suppress an offline alert, recording every held-back alert."""
    now_ts = float(now_epoch) if now_epoch is not None else time.time()
    cfg = get_alert_correlation_config(data_dir)["config"]
    nodes = {str(n.get("id")): n for n in map_nodes(topology) if n.get("id")}
    down = {nid for nid, n in nodes.items() if n.get("online") is False and not n.get("mobileDevice")}
    if node_id:
        down.add(node_id)
    cause = _causes(topology, down)
    counted = _transitions(data_dir, cfg["flapping_window_min"])

    with _STATE_LOCK:
        st = _load_state(data_dir)
        # 1. Downstream suppression: cut off behind an offline root cause
        if cfg["suppress_downstream"] and node_id in cause and (nodes.get(cause[node_id]) or {}).get("critical") is True:
            root_id = cause[node_id]
            root_lbl = str((nodes.get(root_id) or {}).get("label") or root_id)
            entry = {
                "ts": now_iso(),
                "node_id": node_id,
                "label": label,
                "reason": "downstream_of",
                "root_node_id": root_id,
                "root_label": root_lbl,
                "detail": detail,
            }
            st["suppressed"] = (st["suppressed"] + [entry])[-100:]
            _save_state(data_dir, st)
            return {"send": False, "suppressed": True, "reason": "downstream_of", "root_node_id": root_id, "root_label": root_lbl}

        # 2. Flapping deduplication: send at most one alert per flapping window
        trans = int(counted.get(node_id, 0))
        if cfg["suppress_flapping"] and trans >= cfg["flapping_threshold"]:
            last_flap = float(st["flap_sent"].get(node_id) or 0)
            if last_flap and (now_ts - last_flap) < cfg["flapping_window_min"] * 60:
                entry = {
                    "ts": now_iso(),
                    "node_id": node_id,
                    "label": label,
                    "reason": "flapping",
                    "transitions": trans,
                    "detail": detail,
                }
                st["suppressed"] = (st["suppressed"] + [entry])[-100:]
                _save_state(data_dir, st)
                return {"send": False, "suppressed": True, "reason": "flapping", "transitions": trans}
            window = cfg["flapping_window_min"] * 60
            st["flap_sent"] = {**{k: v for k, v in st["flap_sent"].items() if now_ts - float(v or 0) < window}, node_id: now_ts}
            detail = f"{detail} (flapping: {trans} changes in {cfg['flapping_window_min']} min)"

        # 3. Root-cause enrichment: name downstream devices cut off behind this node
        downstream_labels = [
            str((nodes.get(nid) or {}).get("label") or nid)
            for nid, root in sorted(cause.items())
            if root == node_id
        ]
        if downstream_labels:
            shown = ", ".join(downstream_labels[:12])
            extra = f" +{len(downstream_labels) - 12} more" if len(downstream_labels) > 12 else ""
            detail = f"{detail} — also cut off behind it: {shown}{extra}"

        # 4. Track for unacknowledged escalation
        st["pending"][node_id] = {
            "node_id": node_id,
            "label": label,
            "detail": detail,
            "opened_at": now_iso(),
            "opened_epoch": now_ts,
            "acked": False,
            "escalated_at": "",
        }
        _save_state(data_dir, st)
    return {"send": True, "suppressed": False, "detail": detail, "downstream": downstream_labels}


def acknowledge_alert(data_dir: Path, node_id: str) -> dict[str, Any]:
    """Acknowledge a pending outage alert so it does not escalate."""
    nid = str(node_id or "").strip()
    with _STATE_LOCK:
        st = _load_state(data_dir)
        item = st["pending"].get(nid)
        if not item:
            return {"ok": False, "error_key": "v63ErrGone", "error": "No pending alert for this device"}
        item["acked"] = True
        item["acked_at"] = now_iso()
        _save_state(data_dir, st)
    return {"ok": True, "node_id": nid, "acked_at": item["acked_at"]}


def check_due_escalations(
    data_dir: Path,
    notify_fn: Callable[[str, str, str, str], Any],
    topology: dict[str, Any] | None,
    now_epoch: float | None = None,
) -> list[dict[str, Any]]:
    """A second alert for a device that is still offline after escalation_min and that nobody has confirmed. What is back
    online or gone from the map leaves the list. notify_fn returns False when nothing was sent: it is tried again later."""
    now_ts = float(now_epoch) if now_epoch is not None else time.time()
    if not _load_state(data_dir)["pending"]:
        return []
    cfg = get_alert_correlation_config(data_dir)["config"]
    down = {str(n.get("id")) for n in map_nodes(topology) if n.get("online") is False}
    with _STATE_LOCK:
        st = _load_state(data_dir)
        left = {nid: item for nid, item in st["pending"].items() if nid in down}
        if len(left) != len(st["pending"]):
            st["pending"] = left
            _save_state(data_dir, st)
    escalated: list[dict[str, Any]] = []
    for nid, item in left.items():
        opened = float(item.get("opened_epoch") or 0)
        if item.get("acked") or item.get("escalated_at") or not opened or now_ts - opened < cfg["escalation_min"] * 60:
            continue
        msg = f"Escalation (unacknowledged {cfg['escalation_min']}+ min): {item.get('detail') or item.get('label')}"
        if notify_fn(nid, str(item.get("label") or nid), msg, now_iso()) is False:
            continue
        with _STATE_LOCK:
            st = _load_state(data_dir)
            if nid in st["pending"]:
                st["pending"][nid]["escalated_at"] = now_iso()
                _save_state(data_dir, st)
                escalated.append(dict(st["pending"][nid]))
    return escalated


def evaluate_alert_correlation(data_dir: Path, topology: dict[str, Any] | None = None, alerts: list[Any] | None = None) -> dict[str, Any]:
    """alerts: [{node_id, transitions}] to look at instead of what is offline on the map now."""
    cfg = get_alert_correlation_config(data_dir)["config"]
    nodes = {str(n.get("id")): n for n in map_nodes(topology) if n.get("id")}
    counted = _transitions(data_dir, cfg["flapping_window_min"])
    if alerts is None:
        down = {nid for nid, n in nodes.items() if n.get("online") is False and not n.get("mobileDevice")}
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
    with _STATE_LOCK:
        st = _load_state(data_dir)
    pending = [v for v in st["pending"].values() if not v.get("acked")]
    return {
        "ok": True,
        "offline_count": len(down),
        "root_alert_count": len(roots),
        "grouped_count": len(cause),
        "root_alerts": roots,
        "groups": list(groups.values()),
        "flapping": flapping,
        "suppressed": list(reversed(st["suppressed"][-25:])),
        "pending_escalations": pending,
        "config": cfg,
    }


def _route_config_get(req: Any) -> None:
    req.send(200, get_alert_correlation_config(req.data_dir))


def _route_config_save(req: Any) -> None:
    req.send_result(save_alert_correlation_config(req.data_dir, req.body()))


def _route_evaluate(req: Any) -> None:
    req.send(200, evaluate_alert_correlation(req.data_dir, req.topology()))


def _route_evaluate_given(req: Any) -> None:
    alerts = req.body().get("alerts")
    req.send(200, evaluate_alert_correlation(req.data_dir, req.topology(), alerts=alerts if isinstance(alerts, list) else None))


def _route_ack(req: Any) -> None:
    req.send_result(acknowledge_alert(req.data_dir, str(req.body().get("node_id") or "")))


ROUTES = [
    ("GET",  "/api/v63/alert-correlation/config",   _route_config_get,     None),
    ("POST", "/api/v63/alert-correlation/config",   _route_config_save,    None),
    ("GET",  "/api/v63/alert-correlation/evaluate", _route_evaluate,       None),
    ("POST", "/api/v63/alert-correlation/evaluate", _route_evaluate_given, None),
    ("POST", "/api/v63/alert-correlation/ack",      _route_ack,            None),
]
