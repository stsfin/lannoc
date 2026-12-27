"""Self-healing rules (/api/v40/self-heal*): when a device stays offline, restart its container or VM, switch its plug or send an alert."""
from __future__ import annotations

import calendar
import secrets
import time
from pathlib import Path
from typing import Any

from lannoc_automation_locks import rule_devices, rule_lock
from lannoc_common import node_ips
from lannoc_warroom import lock_refusal


def list_self_heal_rules(saved: dict[str, Any]) -> list[dict[str, Any]]:
    arr = (saved or {}).get("v40SelfHeal")
    return list(arr) if isinstance(arr, list) else []


def save_self_heal_rule(saved: dict[str, Any], body: dict[str, Any]) -> dict[str, Any]:
    target = str(body.get("target") or "").strip()
    action = str(body.get("action") or "alert").strip()
    if not target:
        raise ValueError("Monitored device / target is required")
    rule = {
        "id": str(body.get("id") or secrets.token_hex(6)),
        "enabled": bool(body.get("enabled", True)),
        "target": target,
        "offlineMin": max(1, int(body.get("offlineMin") or 2)),
        "action": action,
        "actionTarget": str(body.get("actionTarget") or "").strip(),
        "cooldownMin": max(5, int(body.get("cooldownMin") or 15)),
    }
    arr = [r for r in list_self_heal_rules(saved) if r.get("id") != rule["id"]]
    arr.insert(0, rule)
    saved["v40SelfHeal"] = arr[:30]
    return rule


_SELF_HEAL_OFFLINE_SINCE: dict[str, float] = {}


def due_self_heal_rules(saved: dict[str, Any], topology: dict[str, Any]) -> list[str]:
    """Rule ids whose device has been offline for offlineMin minutes and whose cooldown has passed.
    Called by the background loop; the rules used to run only from the Run button."""
    nodes = [n for n in ((topology or {}).get("nodes") or []) if isinstance(n, dict)]
    due: list[str] = []
    now = time.time()
    for r in list_self_heal_rules(saved):
        rid = str(r.get("id") or "")
        if not r.get("enabled", True) or not rid:
            continue
        tgt = str(r.get("target") or "").strip().lower()
        node = next((n for n in nodes if tgt in (*node_ips(n), str(n.get("id") or "").lower(), str(n.get("label") or "").lower())), None)
        if node and node.get("mobileDevice"):
            _SELF_HEAL_OFFLINE_SINCE.pop(rid, None)
            continue
        off = bool(node) and (node.get("online") is False or str(node.get("status") or "").lower() == "offline")
        if not off:
            _SELF_HEAL_OFFLINE_SINCE.pop(rid, None)
            continue
        since = _SELF_HEAL_OFFLINE_SINCE.setdefault(rid, now)
        if now - since < max(1, int(r.get("offlineMin") or 2)) * 60:
            continue
        last = str(r.get("lastRun") or "")
        try:
            last_ts = calendar.timegm(time.strptime(last, "%Y-%m-%dT%H:%M:%SZ")) if last else 0.0
        except ValueError:
            last_ts = 0.0
        if now - last_ts < max(5, int(r.get("cooldownMin") or 15)) * 60:
            continue
        due.append(rid)
    return due


def delete_self_heal_rule(saved: dict[str, Any], rule_id: str) -> list[dict[str, Any]]:
    arr = [r for r in list_self_heal_rules(saved) if str(r.get("id")) != str(rule_id)]
    saved["v40SelfHeal"] = arr
    return arr


def _outcome(res: dict[str, Any], done: str, failed: str) -> dict[str, Any]:
    if res.get("ok"):
        return {"ok": True, "message": done}
    why = res.get("error") or res.get("message") or ""
    return {"ok": False, "message": f"{failed}: {why}" if why else failed}


def execute_self_heal_rule(
    saved: dict[str, Any],
    topology: dict[str, Any],
    data_dir: Any,
    rule_id: str,
    check_lock: bool = True,
) -> dict[str, Any]:
    """Execute a Self-Healing Automation Rule (Ansible Playbook, Semaphore/AWX Template, etc.).
    A device that somebody locked is left alone: "skipped" is True, and lastRun stays, so that the rule runs once the
    lock is gone if the device is still offline."""
    from pathlib import Path
    rules = list_self_heal_rules(saved)
    rule = next((r for r in rules if str(r.get("id")) == str(rule_id)), None)
    if not rule:
        raise ValueError("Self-healing rule not found")
    lock = rule_lock(Path(data_dir), topology, rule) if check_lock else None
    if lock:
        return {"ok": False, "skipped": True, "first": lock["first"], "message": f"Skipped: {lock['error']}"}

    action = str(rule.get("action") or "alert").strip().lower()
    action_target = str(rule.get("actionTarget") or "").strip()
    target = str(rule.get("target") or "").strip()
    now_iso = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())

    result: dict[str, Any]
    if action == "ansible_playbook":
        if not action_target:
            raise ValueError("Playbook filename is required (e.g. ping-all.yml)")
        from lannoc_ansible import run_playbook_async
        res = run_playbook_async(Path(data_dir), topology, action_target, limit_target=target)
        if not res.get("ok"):
            raise RuntimeError(res.get("error") or "Failed to launch Ansible playbook")
        job = res.get("job") or {}
        result = {"ok": True, "action": action, "message": f"Ansible playbook {action_target} started (Job {job.get('id', '?')})", "job": job}
    elif action == "ansible_semaphore":
        if not action_target:
            raise ValueError("Semaphore / AWX Template ID is required")
        from lannoc_ansible_bridge import trigger_bridge_template
        res = trigger_bridge_template(saved, action_target)
        result = {"ok": True, "action": action, "message": f"Triggered {res.get('provider', 'Semaphore/AWX')} template #{action_target}", "bridge": res}
    elif action == "power_cycle":
        # These four used to answer "queued" without doing anything.
        from lannoc_smart_plugs import power_cycle_plug
        plug = action_target or target
        kind = "ha" if plug.startswith("switch.") else "shelly"
        res = power_cycle_plug(saved, {"kind": kind, "target": plug, "delaySec": 10})
        result = {"action": action, **_outcome(res, f"Power-cycled smart plug '{plug}'", f"Smart plug '{plug}' was not power-cycled"), "plug": res}
    elif action == "docker_restart":
        # "container" (local Docker socket) or "container@host[:port]" (Docker TCP API)
        cont, _, host = (action_target or "").partition("@")
        if not cont.strip():
            raise ValueError("Container name is required (container or container@docker-host:2375)")
        h, _, prt = host.partition(":")
        from lannoc_docker_actions import run_docker_quick_action
        res = run_docker_quick_action(cont.strip(), "restart", host=h.strip(), port=int(prt or 2375))
        result = {"action": action, **_outcome(res, f"Restarted Docker container '{cont.strip()}'", f"Docker container '{cont.strip()}' was not restarted"), "docker": res}
    elif action == "proxmox_reboot":
        # "node/vmid" or "node/qemu|lxc/vmid"
        parts = [p for p in (action_target or "").split("/") if p.strip()]
        if len(parts) not in (2, 3):
            raise ValueError("Proxmox target must be node/vmid or node/lxc/vmid (e.g. pve1/105)")
        node, vt, vmid = (parts[0], "qemu", parts[1]) if len(parts) == 2 else (parts[0], parts[1], parts[2])
        from lannoc_proxmox import run_proxmox_quick_action
        res = run_proxmox_quick_action(saved, node, vt, vmid, "reboot")
        result = {"action": action, **_outcome(res, f"Rebooted Proxmox {vt} {vmid} on {node}", f"Proxmox {vt} {vmid} on {node} was not rebooted"), "proxmox": res}
    else:
        from lannoc_alert_routing import send_routed_alert
        res = send_routed_alert(saved, "Self-healing rule", f"{target} has been offline for {rule.get('offlineMin')}+ minutes", severity="critical")
        sent = f"Routed alert not sent for '{target}': quiet hours" if res.get("suppressed") else f"Routed alert sent for '{target}'"
        result = {"action": "alert", **_outcome(res, sent, f"Routed alert not sent for '{target}'"), "alert": res}

    rule["lastRun"] = now_iso
    saved["v40SelfHeal"] = rules
    return result


def _route_self_heal_get(req: Any) -> None:
    req.send(200, {"ok": True, "rules": list_self_heal_rules(req.settings())})


def _target_on_map(topo: dict[str, Any], target: str) -> bool:
    want = str(target or "").strip().lower()
    if not want:
        return False
    from lannoc_common import node_ips
    for n in (topo.get("nodes") or []):
        if not isinstance(n, dict):
            continue
        if want in (str(n.get("id") or "").lower(), str(n.get("label") or "").lower(), *(ip.lower() for ip in node_ips(n))):
            return True
    return False


def _route_self_heal_post(req: Any) -> None:
    try:
        body = req.body(allow_empty=False)
        target = str(body.get("target") or "").strip()
        if not _target_on_map(req.topology(), target):
            from lannoc_common import KeyedError
            req.send(400, KeyedError("selfHealErrNoDevice", "Target device is not on the map.").refusal())
            return
        def _mut(cur: dict[str, Any]) -> tuple[Any, list[dict[str, Any]]]:
            rule = save_self_heal_rule(cur, body)
            return rule, list_self_heal_rules(cur)
        rule, rules = req.update_settings(_mut)
        req.send(200, {"ok": True, "rule": rule, "rules": rules})
    except Exception as exc:
        req.send(400, {"ok": False, "error": str(exc)})


def _route_self_heal_delete(req: Any) -> None:
    try:
        body = req.body(allow_empty=False)
        rules = req.update_settings(lambda cur: delete_self_heal_rule(cur, str(body.get("id") or "")))
        req.send(200, {"ok": True, "rules": rules})
    except Exception as exc:
        req.send(400, {"ok": False, "error": str(exc)})


def _route_self_heal_run(req: Any) -> None:
    try:
        body = req.body(allow_empty=False)
        rid = str(body.get("id") or "")
        rule = next((r for r in list_self_heal_rules(req.settings()) if str(r.get("id")) == rid), None)
        if rule and lock_refusal(req, body, *rule_devices(rule)):
            return
        # The action may take a minute; every other save would wait if it ran inside update_settings.
        res = execute_self_heal_rule(req.settings(), req.topology(), req.data_dir, rid, check_lock=False)

        def _stamp(cur: dict[str, Any]) -> list[dict[str, Any]]:
            for r in cur.get("v40SelfHeal") or []:
                if isinstance(r, dict) and str(r.get("id")) == rid:
                    r["lastRun"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
            return list_self_heal_rules(cur)
        req.send(200, {**res, "rules": req.update_settings(_stamp)})
    except Exception as exc:
        req.send(400, {"ok": False, "error": str(exc)})


# HTTP routes (modules/core/lannoc_router.py)
ROUTES = [
    ("GET",  "/api/v40/self-heal",          _route_self_heal_get,      None),
    ("POST", "/api/v40/self-heal",          _route_self_heal_post,     None),
    ("POST", "/api/v40/self-heal/delete",   _route_self_heal_delete,   None),
    ("POST", "/api/v40/self-heal/run",      _route_self_heal_run,      None),
]
