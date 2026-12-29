"""What the phone page shows and offers (/api/v43/quick-actions)."""
from __future__ import annotations

from typing import Any

from z9_common import first_node_ip
from z9_flows import list_flows
from z9_page_alerts import shown_alerts


def get_quick_actions_snapshot(saved: dict[str, Any], topology: dict[str, Any], alerts: list[dict[str, Any]]) -> dict[str, Any]:
    nodes = topology.get("nodes") or []
    total = len(nodes)
    offline_nodes = [n for n in nodes if n.get("online") is False]
    critical_offline = [
        {"id": str(n.get("id")), "label": str(n.get("label") or n.get("id")), "ip": first_node_ip(n)}
        for n in offline_nodes if n.get("critical") is True
    ][:10]

    wol_targets = []
    for n in nodes:
        mac = str(n.get("mac") or "").strip()
        if not mac or len(mac) < 11:
            continue
        wol_targets.append({
            "id": str(n.get("id") or ""),
            "label": str(n.get("label") or n.get("id") or ""),
            "mac": mac,
            "ip": first_node_ip(n),
            "online": n.get("online") is not False,
            "critical": bool(n.get("critical")),
        })
    wol_targets.sort(key=lambda x: (not x["critical"], x["online"], x["label"].lower()))

    flows = [
        {"id": str(f.get("id")), "name": str(f.get("name") or f.get("id")), "enabled": bool(f.get("enabled", True))}
        for f in list_flows(saved)[:12]
    ]

    return {
        "summary": {
            "total": total,
            "online": max(0, total - len(offline_nodes)),
            "offline": len(offline_nodes),
            "criticalOffline": critical_offline,
        },
        "wolTargets": wol_targets[:12],
        "flows": flows,
        "push": {"inbox": alerts},
    }


def _route_quick_actions(req: Any) -> None:
    req.send(200, {"ok": True, **get_quick_actions_snapshot(req.settings(), req.topology(), shown_alerts(req.data_dir, req.settings(), req.actor()))})


# HTTP routes (modules/core/z9_router.py)
ROUTES = [
    ("GET",  "/api/v43/quick-actions",        _route_quick_actions,         None),
]
