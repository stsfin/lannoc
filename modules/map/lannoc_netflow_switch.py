"""Switch port notes (/api/v52/switch/port-action*): the VLAN and the label of a port on the map.

Only the map changes, and the change goes to the change log. No switch is contacted: bouncing PoE answers that it is
not supported.
"""
from __future__ import annotations

import time
from pathlib import Path
from typing import Any, Dict, Optional

from lannoc_common import first_node_ip, now_iso, read_json, write_json

# 1. NetFlow / sFlow: one collector for every card, in modules/map/lannoc_netflow.py. These names stay for old imports.
import lannoc_netflow as _nf  # noqa: E402

_record_flow = _nf.record_flow
_parse_netflow_v5 = _nf.parse_netflow_v5


def start_netflow_collector(netflow_port: int = 2055, sflow_port: int = 6343) -> Dict[str, Any]:
    _nf.start(netflow_port, sflow_port)
    return _nf.matrix_view()


def stop_netflow_collector() -> Dict[str, Any]:
    _nf.stop()
    return _nf.matrix_view()


def ingest_netflow_sample(body: Dict[str, Any], topology: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    return _nf.ingest_sample(body, topology=topology)


def get_netflow_matrix(topology: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    return _nf.matrix_view(topology)


# ══════════════════════════════════════════════════════════════════════════════
# 2. Active Switch Port Control (PoE Bounce, VLAN Swap, Port Label -> ITIL Log)
# ══════════════════════════════════════════════════════════════════════════════

def _port_actions_file(data_dir: Path) -> Path:
    return data_dir / "v52_switch_port_actions.json"


def list_switch_port_actions(data_dir: Path) -> Dict[str, Any]:
    items = read_json(_port_actions_file(data_dir), [])
    if not isinstance(items, list):
        items = []
    return {"ok": True, "actions": items[:40]}


def _fail(key: str, text: str) -> Dict[str, Any]:
    return {"ok": False, "error": text, "error_key": key}


def execute_switch_port_action(
    data_dir: Path,
    saved: Dict[str, Any],
    topology: Dict[str, Any],
    body: Dict[str, Any],
    save_topology_fn: Optional[Any] = None,
) -> Dict[str, Any]:
    action = str(body.get("action") or "").strip().lower()
    port = str(body.get("port") or "1").strip()[:12]
    vlan = str(body.get("vlan") or "").strip()
    label = str(body.get("label") or "").strip()[:80]
    if action not in ("poe_bounce", "set_vlan", "set_label"):
        return {"ok": False, "error": "Unsupported action (use poe_bounce, set_vlan, or set_label)"}
    if action == "poe_bounce":
        # This used to answer "PoE power-cycle dispatched" and log a completed change without contacting the switch.
        return {"ok": False, "error": "PoE power-cycling is not supported for switches yet: nothing was sent. "
                "Use the switch's own interface, or a Smart Plug Cycle for devices on a smart plug."}
    if action == "set_vlan" and not (vlan.isdigit() and 1 <= int(vlan) <= 4094):
        return _fail("spErrVlan", "Enter a VLAN number from 1 to 4094.")
    switch_id = str(body.get("switchId") or "").strip()
    node = next((n for n in (topology or {}).get("nodes") or [] if switch_id and str(n.get("id")) == switch_id), None)
    if node is None:
        return _fail("spErrSwitch", "This switch is not on the map.")

    name = str(node.get("label") or switch_id)
    if action == "set_vlan":
        ports = dict(node.get("portVlans") or {})
        prev = ports.get(port) if isinstance(ports.get(port), dict) else {}
        # keep a trunk a trunk: only its native / untagged VLAN is documented here
        ports[port] = {**prev, "mode": str(prev.get("mode") or "access"), "vlan": vlan}
        node["portVlans"] = ports
        text = f"VLAN {vlan} noted for {name} port {port} and added to the change log. The switch itself was not changed."
    else:
        node["portLabels"] = {**(node.get("portLabels") or {}), port: label}
        text = f"Label noted for {name} port {port} and added to the change log. The switch itself was not changed."
    if callable(save_topology_fn):
        try:
            save_topology_fn(topology)
        except Exception as exc:
            return {**_fail("spErrSave", f"The map could not be saved: {exc}"), "error_params": {"why": str(exc)[:160]}}

    entry = {
        "id": f"spa-{int(time.time() * 1000)}", "ts": now_iso(), "switchId": switch_id, "switchName": name,
        "switchIp": first_node_ip(node), "port": port, "action": action, "vlan": vlan, "label": label,
        "status": text, "topologyUpdated": True,
    }
    hist = read_json(_port_actions_file(data_dir), [])
    write_json(_port_actions_file(data_dir), [entry, *(hist if isinstance(hist, list) else [])][:60])
    from lannoc_visibility import add_change_request
    add_change_request(data_dir, {"title": f"Switch port documentation: {action} on {name} Port {port}", "device": name,
                                  "category": "Switch port", "status": "Completed", "note": text}, topology)
    return {"ok": True, "entry": entry, "message": text, "message_key": "spVlanDone" if action == "set_vlan" else "spLabelDone",
            "message_params": {"vlan": vlan, "device": name, "port": port}}


# ── HTTP Router table (modules/core/lannoc_router.py) ────────────────────────
def route_v52_switch_actions_list(req: Any) -> None:
    req.send(200, list_switch_port_actions(req.data_dir))


def route_v52_switch_action_exec(req: Any) -> None:
    body = req.body()
    saved = req.settings()
    req.send_result(execute_switch_port_action(
        req.data_dir, saved, req.topology(), body, save_topology_fn=req.service("save_topology"),
    ))


ROUTES = [
    ("GET", "/api/v52/switch/port-actions", route_v52_switch_actions_list, "ops_radars"),
    ("POST", "/api/v52/switch/port-action", route_v52_switch_action_exec, "ops_radars"),
]
