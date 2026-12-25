"""Z9 Control Center: what people write down about one device: its runbook and its cabling (/api/v25/runbook).

Both are kept on the device in the map. Sign-in and the admin check run in serve_map before the router.
"""
from __future__ import annotations

from typing import Any

from lannoc_backup import map_version
from pathlib import Path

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


def list_runbooks_and_incidents(saved: dict[str, Any], data_dir: Path | None = None) -> dict[str, Any]:
    """Runbooks from settings; incidents from the incident log (incidents.json) when data_dir is given.
    Without data_dir only a not-yet-moved settings["v42Incidents"] list can be shown."""
    rbs = (saved or {}).get("v42Runbooks")
    if data_dir is not None:
        from lannoc_incident_log import runbook_incidents
        incidents = runbook_incidents(Path(data_dir))
    else:
        incs = (saved or {}).get("v42Incidents")
        incidents = list(incs) if isinstance(incs, list) else []
    return {
        "ok": True,
        "runbooks": dict(rbs) if isinstance(rbs, dict) else {},
        "incidents": incidents,
    }


def save_device_runbook(saved: dict[str, Any], node_id: str, markdown: str) -> dict[str, Any]:
    nid = str(node_id or "").strip()
    if not nid:
        raise ValueError("Device ID is required")
    rbs = dict((saved or {}).get("v42Runbooks") or {})
    rbs[nid] = str(markdown or "")[:8000]
    if not rbs[nid].strip():
        del rbs[nid]
    saved["v42Runbooks"] = rbs
    return {"ok": True, "nodeId": nid, "runbooks": rbs}


def add_incident_entry(data_dir: Path, body: dict[str, Any]) -> dict[str, Any]:
    """Runbook card's add: the incident goes into the incident log (incidents.json)."""
    from lannoc_incident_log import add_runbook_incident
    return add_runbook_incident(Path(data_dir), body)


def resolve_incident_entry(data_dir: Path, inc_id: str) -> list[dict[str, Any]]:
    """Runbook card's resolve button: flips open <-> resolved in the incident log."""
    from lannoc_incident_log import toggle_runbook_incident
    return toggle_runbook_incident(Path(data_dir), inc_id)


def _route_runbooks(req: Any) -> None:
    req.send(200, list_runbooks_and_incidents(req.settings(), req.data_dir))


def _route_runbooks_save(req: Any) -> None:
    body = req.body(allow_empty=False)
    req.send(200, req.update_settings(lambda cur: save_device_runbook(cur, str(body.get("nodeId") or ""), str(body.get("markdown") or ""))))


def _route_incidents_add(req: Any) -> None:
    req.send(200, add_incident_entry(req.data_dir, req.body(allow_empty=False)))


def _route_incidents_resolve(req: Any) -> None:
    body = req.body(allow_empty=False)
    req.send(200, {"ok": True, "incidents": resolve_incident_entry(req.data_dir, str(body.get("id") or ""))})


ROUTES = [
    ("POST", "/api/v25/runbook", _route_save, None),
    ("GET",  "/api/v42/runbooks",           _route_runbooks,           None),
    ("POST", "/api/v42/runbooks/save",      _route_runbooks_save,      None),
    ("POST", "/api/v42/incidents/add",      _route_incidents_add,      None),
    ("POST", "/api/v42/incidents/resolve",  _route_incidents_resolve,  None),
]
