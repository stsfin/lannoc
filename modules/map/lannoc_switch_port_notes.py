"""Switch port control & notes (/api/v52/switch/port-action*): VLAN, label, PoE on/off, and PoE bounce.

When the switch is configured under Settings → Hardware, what lannoc_switch_control.WRITES lists for its make is sent to the
switch, after a fresh confirmation, before updating the topology map and Change Log. For unmanaged/unconfigured switches, VLAN and label can
still be documented on the map, while PoE actions refuse cleanly until the switch is connected.
"""
from __future__ import annotations

import time
from pathlib import Path
from typing import Any, Callable, Dict, Optional

from lannoc_common import first_node_ip, now_iso, read_json, write_json


def _port_actions_file(data_dir: Path) -> Path:
    return data_dir / "v52_switch_port_actions.json"


def list_switch_port_actions(data_dir: Path) -> Dict[str, Any]:
    items = read_json(_port_actions_file(data_dir), [])
    if not isinstance(items, list):
        items = []
    return {"ok": True, "actions": items[:40]}


def _fail(key: str, text: str) -> Dict[str, Any]:
    return {"ok": False, "error": text, "error_key": key}


def _update_switch_port_record(node: Dict[str, Any], port: str, **fields: Any) -> None:
    ports = node.get("switchPorts")
    if not isinstance(ports, list):
        return
    for p in ports:
        if isinstance(p, dict) and str(p.get("port") or "") == str(port):
            p.update(fields)
            return


def switch_capabilities(saved: Dict[str, Any], topology: Dict[str, Any]) -> Dict[str, Any]:
    """Return which topology switches have live management credentials configured."""
    from lannoc_switch_control import find_managed_switch_credentials
    managed: Dict[str, str] = {}
    for n in ((topology or {}).get("nodes") or []):
        if not isinstance(n, dict) or not n.get("id"):
            continue
        creds = find_managed_switch_credentials(saved, n)
        if creds and creds.get("vendor"):
            managed[str(n["id"])] = str(creds["vendor"])
    return {"ok": True, "managed": managed}


def execute_switch_port_action(
    data_dir: Path,
    saved: Dict[str, Any],
    topology: Dict[str, Any],
    body: Dict[str, Any],
    save_topology_fn: Optional[Any] = None,
    opener: Optional[Callable[..., Any]] = None,
    bounce_sec: float = 2.0,
) -> Dict[str, Any]:
    from lannoc_switch_control import apply_switch_port_change
    action = str(body.get("action") or "").strip().lower()
    port = str(body.get("port") or "1").strip()[:12]
    vlan = str(body.get("vlan") or "").strip()
    label = str(body.get("label") or "").strip()[:80]
    poe_enabled = bool(body.get("poeEnabled", True))
    if action not in ("poe_bounce", "set_poe", "set_vlan", "set_label"):
        return {"ok": False, "error": "Unsupported action (use poe_bounce, set_poe, set_vlan, or set_label)"}
    if action == "set_vlan" and not (vlan.isdigit() and 1 <= int(vlan) <= 4094):
        return _fail("spErrVlan", "Enter a VLAN number from 1 to 4094.")
    switch_id = str(body.get("switchId") or "").strip()
    node = next((n for n in (topology or {}).get("nodes") or [] if switch_id and str(n.get("id")) == switch_id), None)
    if node is None:
        return _fail("spErrSwitch", "This switch is not on the map.")

    name = str(node.get("label") or switch_id)
    live = apply_switch_port_change(
        saved, node, port, action,
        vlan=vlan, label=label, poe_enabled=poe_enabled,
        bounce_sec=bounce_sec, opener=opener,
    )
    applied_on_switch = bool(live.get("ok"))
    vendor = str(live.get("vendor") or "")

    # If the switch IS managed and rejected the change, fail loudly without lying or mutating map state
    if not applied_on_switch and not live.get("unmanaged"):
        return {"ok": False, "error": str(live.get("error") or "Switch rejected port change"), "vendor": vendor}

    # PoE actions require a real managed switch — never fake a PoE bounce/toggle on an unmanaged switch
    if action in ("poe_bounce", "set_poe") and not applied_on_switch:
        return {
            "ok": False,
            "error_key": "ui.fpConnectSwitchTip",
            "error": "Connect this switch in Settings → Hardware to control PoE",
        }

    if action == "set_vlan":
        ports = dict(node.get("portVlans") or {})
        prev = ports.get(port) if isinstance(ports.get(port), dict) else {}
        ports[port] = {**prev, "mode": str(prev.get("mode") or "access"), "vlan": vlan}
        node["portVlans"] = ports
        _update_switch_port_record(node, port, vlan=vlan)
        text = (
            f"VLAN {vlan} applied on {name} ({vendor}) port {port} and saved to the map."
            if applied_on_switch
            else f"VLAN {vlan} noted for {name} port {port} on the map only (switch not connected in Settings)."
        )
        mkey = "spVlanDone"
    elif action == "set_label":
        node["portLabels"] = {**(node.get("portLabels") or {}), port: label}
        _update_switch_port_record(node, port, label=label)
        text = (
            f"Label '{label}' applied on {name} ({vendor}) port {port} and saved to the map."
            if applied_on_switch
            else f"Label noted for {name} port {port} on the map only (switch not connected in Settings)."
        )
        mkey = "spLabelDone"
    elif action == "set_poe":
        _update_switch_port_record(node, port, poeEnabled=poe_enabled)
        state_word = "enabled" if poe_enabled else "disabled"
        text = f"PoE {state_word} on {name} ({vendor}) port {port}."
        mkey = "spPoeDone"
    else:  # poe_bounce
        text = f"PoE power-cycled (bounced) on {name} ({vendor}) port {port}."
        mkey = "spPoeBounceDone"

    if callable(save_topology_fn):
        try:
            save_topology_fn(topology)
        except Exception as exc:
            return {**_fail("spErrSave", f"The map could not be saved: {exc}"), "error_params": {"why": str(exc)[:160]}}

    entry = {
        "id": f"spa-{int(time.time() * 1000)}",
        "ts": now_iso(),
        "switchId": switch_id,
        "switchName": name,
        "switchIp": first_node_ip(node),
        "port": port,
        "action": action,
        "vlan": vlan,
        "label": label,
        "poeEnabled": poe_enabled if action == "set_poe" else None,
        "appliedOnSwitch": applied_on_switch,
        "vendor": vendor,
        "status": text,
        "topologyUpdated": True,
    }
    hist = read_json(_port_actions_file(data_dir), [])
    write_json(_port_actions_file(data_dir), [entry, *(hist if isinstance(hist, list) else [])][:60])
    from lannoc_change_log import add_change_request
    add_change_request(data_dir, {
        "title": f"Switch port: {action} on {name} Port {port}",
        "device": name,
        "category": "Switch port",
        "status": "Completed",
        "note": text,
    }, topology)
    return {
        "ok": True,
        "appliedOnSwitch": applied_on_switch,
        "vendor": vendor,
        "entry": entry,
        "message": text,
        "message_key": mkey,
        "message_params": {"vlan": vlan, "device": name, "port": port, "vendor": vendor},
    }


def route_v52_switch_actions_list(req: Any) -> None:
    req.send(200, list_switch_port_actions(req.data_dir))


def route_v52_switch_capabilities(req: Any) -> None:
    req.send(200, switch_capabilities(req.settings(), req.topology()))


def route_v52_switch_action_exec(req: Any) -> None:
    from lannoc_switch_control import WRITES, find_managed_switch_credentials
    body = req.body()
    saved = req.settings()
    node = next((n for n in req.topology().get("nodes") or [] if str(n.get("id")) == str(body.get("switchId") or "")), None)
    vendor = str((find_managed_switch_credentials(saved, node) or {}).get("vendor") or "") if node else ""
    if str(body.get("action") or "").strip().lower() in WRITES.get(vendor, ()):  # it can cut off whatever hangs on that port
        if not req.require_step_up(body, "Confirm with the Admin PIN, a passkey or single sign-on, and try again.", "v87StepUpNeeded")[0]:
            return
    req.send_result(execute_switch_port_action(
        req.data_dir, saved, req.topology(), body, save_topology_fn=req.service("save_topology"),
    ))


# HTTP routes (modules/core/lannoc_router.py)
ROUTES = [
    ("GET",  "/api/v52/switch/port-actions", route_v52_switch_actions_list, "ops_radars"),
    ("GET",  "/api/v52/switch/capabilities", route_v52_switch_capabilities, "ops_radars"),
    ("POST", "/api/v52/switch/port-action",  route_v52_switch_action_exec,  "ops_radars"),
]
