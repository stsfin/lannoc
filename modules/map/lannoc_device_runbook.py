"""Z9 Control Center: what people write down about one device: its runbook and its cabling (/api/v25/runbook).

Both are kept on the device in the map. Sign-in and the admin check run in serve_map before the router.
"""
from __future__ import annotations

from typing import Any

from lannoc_backup import map_version

_LAYER1 = {"cableType": 40, "cableColor": 30, "cableLength": 24, "wallJack": 40, "patchPort": 40}  # field: longest text


def _route_save(req: Any) -> None:
    body = req.body(allow_empty=True)
    nid = str(body.get("nodeId") or "").strip()
    if not nid:
        raise ValueError("nodeId is required")
    with req.service("scan_lock"):
        topo = req.topology()
        node = next((n for n in (topo.get("nodes") or []) if isinstance(n, dict) and n.get("id") == nid), None)
        if node:
            if "runbook" in body:
                node["runbook"] = str(body.get("runbook") or "")[:8000]
            if isinstance(body.get("layer1"), dict):
                kept = node.get("layer1") if isinstance(node.get("layer1"), dict) else {}
                node["layer1"] = {**kept, **{k: str(body["layer1"].get(k) or "")[:n] for k, n in _LAYER1.items() if k in body["layer1"]}}
            topo.setdefault("meta", {})["version"] = map_version(topo) + 1  # other browsers load the map when it goes up
            req.service("save_topology")(topo)
    if node:
        req.send(200, {"ok": True, "node": node, "version": map_version(topo)})
    else:
        req.send(404, {"ok": False, "error": f"Device not found: {nid}"})


ROUTES = [
    ("POST", "/api/v25/runbook", _route_save, None),
]
