"""Which offline device is the cause, and which devices behind it are only cut off."""
from __future__ import annotations

from pathlib import Path
from typing import Any

from lannoc_common import now_iso as utc_now_iso, read_json as load_json_file, write_json as atomic_write_json
from lannoc_idle_resources import _read_data_json


def _corr_path(data_dir: Path) -> Path:
    return data_dir / "alert_correlation.json"


def get_alert_correlation_config(data_dir: Path) -> dict[str, Any]:
    cfg = load_json_file(_corr_path(data_dir), {})
    if not isinstance(cfg, dict):
        cfg = {}
    return {
        "ok": True,
        "config": {
            "enabled": bool(cfg.get("enabled", True)),
            "flapping_threshold": int(cfg.get("flapping_threshold", 4)),
            "flapping_window_min": int(cfg.get("flapping_window_min", 15)),
            "escalation_chain": cfg.get("escalation_chain") or [
                {"tier": 1, "delay_min": 0, "channel": "Slack / ntfy"},
                {"tier": 2, "delay_min": 15, "channel": "Email / Teams"},
                {"tier": 3, "delay_min": 30, "channel": "On-Call Webhook"},
            ],
        },
    }


def save_alert_correlation_config(data_dir: Path, payload: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(payload, dict):
        return {"ok": False, "error": "Invalid config"}
    cfg = {
        "enabled": bool(payload.get("enabled", True)),
        "flapping_threshold": max(2, int(payload.get("flapping_threshold") or 4)),
        "flapping_window_min": max(1, int(payload.get("flapping_window_min") or 15)),
        "escalation_chain": payload.get("escalation_chain") if isinstance(payload.get("escalation_chain"), list) else get_alert_correlation_config(data_dir)["config"]["escalation_chain"],
        "updated_at": utc_now_iso(),
    }
    atomic_write_json(_corr_path(data_dir), cfg)
    return {"ok": True, "config": cfg}


def evaluate_alert_correlation(data_dir: Path, alerts: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    cfg = get_alert_correlation_config(data_dir)["config"]
    data = _read_data_json(data_dir)
    nodes = {str(n.get("id")): n for n in (data.get("nodes") or []) if isinstance(n, dict) and n.get("id")}
    # Build parent map from links and parentId
    parent_of: dict[str, str] = {}
    for nid, n in nodes.items():
        if n.get("parentId"):
            parent_of[nid] = str(n.get("parentId"))
    for lk in (data.get("links") or []):
        if not isinstance(lk, dict):
            continue
        src = str(lk.get("from") or lk.get("source") or "")
        dst = str(lk.get("to") or lk.get("target") or "")
        if src and dst and dst not in parent_of:
            parent_of[dst] = src

    raw_alerts = alerts if isinstance(alerts, list) else []
    if not raw_alerts:
        # Derive active offline alerts from topology nodes
        for nid, n in nodes.items():
            if str(n.get("status") or "").lower() == "offline":
                raw_alerts.append({"node_id": nid, "label": n.get("label") or nid, "severity": "critical", "transitions": int((n.get("meta") or {}).get("state_flaps") or 1)})

    alert_node_ids = {str(a.get("node_id") or "") for a in raw_alerts if a.get("node_id")}
    root_groups: dict[str, dict[str, Any]] = {}
    flapping_suppressed = []
    standalone = []
    flap_lim = int(cfg["flapping_threshold"])

    for a in raw_alerts:
        nid = str(a.get("node_id") or "")
        transitions = int(a.get("transitions") or 0)
        if transitions >= flap_lim:
            flapping_suppressed.append({**a, "suppressed_reason": f"Flapping ({transitions} transitions >= {flap_lim})"})
            continue
        # Walk up ancestors to find highest alerting parent
        cur = nid
        root = nid
        visited = {cur}
        while cur in parent_of and parent_of[cur] not in visited:
            p = parent_of[cur]
            visited.add(p)
            if p in alert_node_ids:
                root = p
            cur = p
        if root and root != nid:
            grp = root_groups.setdefault(root, {
                "root_node_id": root,
                "root_label": str((nodes.get(root) or {}).get("label") or root),
                "muted_downstream": [],
            })
            grp["muted_downstream"].append({"node_id": nid, "label": str(a.get("label") or nid)})
        else:
            standalone.append(a)

    muted_total = sum(len(g["muted_downstream"]) for g in root_groups.values())
    return {
        "ok": True,
        "input_alert_count": len(raw_alerts),
        "root_alert_count": len(standalone),
        "muted_downstream_count": muted_total,
        "flapping_suppressed_count": len(flapping_suppressed),
        "groups": list(root_groups.values()),
        "flapping_suppressed": flapping_suppressed,
        "root_alerts": standalone,
        "escalation_chain": cfg["escalation_chain"],
    }


def _route_config_get(req: Any) -> None:
    req.send(200, get_alert_correlation_config(req.data_dir))


def _route_config_save(req: Any) -> None:
    req.send_result(save_alert_correlation_config(req.data_dir, req.body()))


def _route_evaluate(req: Any) -> None:
    req.send(200, evaluate_alert_correlation(req.data_dir))


def _route_evaluate_given(req: Any) -> None:
    body = req.body()
    req.send(200, evaluate_alert_correlation(req.data_dir, alerts=body.get("alerts") if isinstance(body.get("alerts"), list) else None))


ROUTES = [
    ("GET",  "/api/v63/alert-correlation/config",   _route_config_get,     None),
    ("POST", "/api/v63/alert-correlation/config",   _route_config_save,    None),
    ("GET",  "/api/v63/alert-correlation/evaluate", _route_evaluate,       None),
    ("POST", "/api/v63/alert-correlation/evaluate", _route_evaluate_given, None),
]
