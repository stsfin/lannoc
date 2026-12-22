"""USB guard: block and allow USB storage on an endpoint, and the server / workstation role it depends on."""
from __future__ import annotations

import secrets
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from lannoc_rmm_endpoint_tools import (
    _LOCK, _agent_os_kind, _agents_lock, _audit, _load_agents, _now_iso, _queue_agent_cmd,
    _read_json, _save_agents, _write_json, allowed, confirmed_actor,
)


def set_agent_device_role(
    data_dir: Path,
    agent_id: str,
    role: str,
    locked: bool = True,
    actor: str = "admin",
) -> dict[str, Any]:
    aid = str(agent_id or "").strip()
    r_norm = str(role or "").strip().lower()
    if r_norm not in ("server", "workstation", "auto"):
        return {"ok": False, "error": "role must be 'server', 'workstation', or 'auto'"}
    with _agents_lock():
        store = _load_agents(data_dir)
        ag = (store.get("agents") or {}).get(aid)
        if not isinstance(ag, dict):
            return {"ok": False, "error": f"Agent '{aid}' not found"}
        if r_norm == "auto":
            ag["role_locked"] = False
            os_s = str(ag.get("os") or "").lower()
            ag["device_role"] = "server" if any(k in os_s for k in ("server", "ubuntu", "debian", "rhel", "rocky", "alma", "centos", "proxmox")) else "workstation"
        else:
            ag["device_role"] = r_norm
            ag["role_locked"] = bool(locked)
        _save_agents(data_dir, store)
    _audit(data_dir, "rmm_set_role", actor=actor, agent_id=aid, detail=f"role={ag['device_role']} locked={ag.get('role_locked')}")
    return {"ok": True, "agent_id": aid, "device_role": ag["device_role"], "role_locked": bool(ag.get("role_locked"))}


def get_usb_policy(data_dir: Path, agent_id: str) -> dict[str, Any]:
    store = _load_agents(data_dir)
    ag = (store.get("agents") or {}).get(agent_id)
    if not isinstance(ag, dict):
        return {"ok": False, "error": f"Agent '{agent_id}' not found"}
    pol = ag.get("usb_policy") if isinstance(ag.get("usb_policy"), dict) else {}
    mode = pol.get("mode") or "allow"
    if mode == "temp_30m_grant" and str(pol.get("temp_grant_expires_at") or "") <= _now_iso():
        mode = "removable_blocked"  # the endpoint blocks again by itself when the 30 minutes are over
    events = _read_json(data_dir / "rmm_usb_events.json", [])
    if not isinstance(events, list):
        events = []
    ag_evs = [e for e in events if isinstance(e, dict) and e.get("agent_id") == agent_id]
    return {
        "ok": True,
        "agent_id": agent_id,
        "device_role": str(ag.get("device_role") or "workstation"),
        "role_locked": bool(ag.get("role_locked")),
        "policy": {
            "mode": mode,
            "temp_grant_expires_at": pol.get("temp_grant_expires_at") or "",
            "updated_at": pol.get("updated_at") or "",
            "updated_by": pol.get("updated_by") or "",
        },
        "events": list(reversed(ag_evs[-50:])),
    }


def apply_usb_policy(
    data_dir: Path,
    agent_id: str,
    action: str,
    confirm_hid_lockout: bool = False,
    actor: str = "admin",
) -> dict[str, Any]:
    act = str(action or "").strip().lower()
    if act not in ("disable_removable", "grant_temp_30m", "enable_removable", "disable_all_usb_server"):
        return {"ok": False, "error": "Invalid USB policy action"}
    store = _load_agents(data_dir)
    ag = (store.get("agents") or {}).get(agent_id)
    if not isinstance(ag, dict):
        return {"ok": False, "error": f"Agent '{agent_id}' not found"}
    role = str(ag.get("device_role") or "workstation").lower()
    if act == "disable_all_usb_server":
        if role != "server":
            return {"ok": False, "error": "Full USB Port Disable is strictly blocked on workstations to prevent HID keyboard/mouse lockout. Assign Server role first if this is a headless server."}
        if not confirm_hid_lockout:
            return {"ok": False, "error": "Explicit HID lockout confirmation (confirm_hid_lockout=true) is required before disabling all USB ports on a server."}

    os_k = _agent_os_kind(ag)
    if os_k == "macos":  # it got the Linux commands, which do nothing there, and was shown as blocked
        return {"ok": False, "error_key": "epErrUsbMac", "error": "The USB guard does not work on macOS yet."}
    expires_iso = ""
    if os_k == "windows":
        shell = "powershell"
        if act == "disable_removable":
            script = "Set-ItemProperty -Path 'HKLM:\\SYSTEM\\CurrentControlSet\\Services\\USBSTOR' -Name 'Start' -Value 4"
        elif act == "enable_removable":
            script = ("Set-ItemProperty -Path 'HKLM:\\SYSTEM\\CurrentControlSet\\Services\\USBSTOR' -Name 'Start' -Value 3"
                      # and what "disable all" turned off: the devices behind a hub only show up once the hub is on again
                      "; foreach ($i in 1..3) { Get-PnpDevice -Class USB -PresentOnly -Status ERROR -ErrorAction SilentlyContinue | "
                      "Where-Object { $_.Problem -like '*DISABLED' } | Enable-PnpDevice -Confirm:$false; Start-Sleep -Seconds 3 }")
        elif act == "grant_temp_30m":
            expires_iso = datetime.fromtimestamp(time.time() + 1800, tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
            script = (
                "Set-ItemProperty -Path 'HKLM:\\SYSTEM\\CurrentControlSet\\Services\\USBSTOR' -Name 'Start' -Value 3; "
                # A full date: a time of day alone means today, so a grant after 23:30 never ended.
                "$a=New-ScheduledTaskAction -Execute 'powershell.exe' -Argument \"-NoProfile -Command Set-ItemProperty -Path 'HKLM:\\SYSTEM\\CurrentControlSet\\Services\\USBSTOR' -Name 'Start' -Value 4\"; "
                "$t=New-ScheduledTaskTrigger -Once -At (Get-Date).AddMinutes(30); "
                "$o=New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries; "
                "Register-ScheduledTask -TaskName 'LanNocUsbRelock' -Action $a -Trigger $t -Settings $o -User 'SYSTEM' -RunLevel Highest -Force | Out-Null"
            )
        else:
            script = "Get-PnpDevice -Class USB -Status OK | Disable-PnpDevice -Confirm:$false"
    else:
        shell = "bash"
        if act == "disable_removable":
            script = "printf 'blacklist usb-storage\\nblacklist uas\\n' > /etc/modprobe.d/lannoc-usb-block.conf && (modprobe -r usb-storage uas 2>/dev/null || true)"
        elif act == "enable_removable":
            script = "rm -f /etc/modprobe.d/lannoc-usb-block.conf && (modprobe usb-storage 2>/dev/null || true); for d in /sys/bus/usb/devices/usb*; do echo 1 > \"$d/authorized_default\" 2>/dev/null || true; done"
        elif act == "grant_temp_30m":
            expires_iso = datetime.fromtimestamp(time.time() + 1800, tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
            script = (
                "rm -f /etc/modprobe.d/lannoc-usb-block.conf && (modprobe usb-storage 2>/dev/null || true); "
                "(sleep 1800 && printf 'blacklist usb-storage\\nblacklist uas\\n' > /etc/modprobe.d/lannoc-usb-block.conf && (modprobe -r usb-storage uas 2>/dev/null || true)) >/dev/null 2>&1 &"
            )
        else:
            script = "for d in /sys/bus/usb/devices/usb*; do echo 0 > \"$d/authorized_default\" 2>/dev/null || true; done"

    mode_map = {
        "disable_removable": "removable_blocked",
        "grant_temp_30m": "temp_30m_grant",
        "enable_removable": "allow",
        "disable_all_usb_server": "all_usb_disabled_server",
    }
    res = _queue_agent_cmd(data_dir, agent_id, f"USB Policy: {act}", shell, script, actor=actor)
    if not res.get("ok"):
        return res  # nothing was sent: what is shown stays as it was
    policy = {"mode": mode_map[act], "temp_grant_expires_at": expires_iso, "updated_at": _now_iso(), "updated_by": actor}
    with _agents_lock():
        store = _load_agents(data_dir)
        if agent_id in (store.get("agents") or {}):
            store["agents"][agent_id]["usb_policy"] = policy
            _save_agents(data_dir, store)
    _audit(data_dir, f"rmm_usb_{act}", actor=actor, agent_id=agent_id, detail=f"mode={mode_map[act]} expires={expires_iso}")
    return {**res, "policy": policy}


def record_usb_event(data_dir: Path, agent_id: str, event: dict[str, Any]) -> dict[str, Any]:
    ev = {
        "id": "usb_" + secrets.token_hex(4),
        "agent_id": str(agent_id or ""),
        "vid": str(event.get("vid") or ""),
        "pid": str(event.get("pid") or ""),
        "serial": str(event.get("serial") or ""),
        "product": str(event.get("product") or "USB Device"),
        "user": str(event.get("user") or ""),
        "action": str(event.get("action") or "attached"),
        "ts": _now_iso(),
    }
    with _LOCK:
        rows = _read_json(data_dir / "rmm_usb_events.json", [])
        if not isinstance(rows, list):
            rows = []
        rows.append(ev)
        _write_json(data_dir / "rmm_usb_events.json", rows[-500:])
    return {"ok": True, "event": ev}


# --- routes --------------------------------------------------------------------------------------------------------

def _route_role(req: Any) -> None:
    body = req.body()
    aid = str(body.get("agent_id") or "")
    if allowed(req, "rmm_agent_admin", [aid]):
        req.send_result(set_agent_device_role(req.data_dir, aid, str(body.get("role") or "auto"), locked=bool(body.get("locked", True)), actor=req.actor()))


def _route_policy(req: Any) -> None:
    aid = req.query("agent_id").strip()
    if allowed(req, "rmm_view", [aid]):
        req.send_result(get_usb_policy(req.data_dir, aid))


def _route_apply(req: Any) -> None:
    body = req.body()
    aid = str(body.get("agent_id") or "")
    if allowed(req, "rmm_agent_admin", [aid]) and (who := confirmed_actor(req, body)):
        req.send_result(apply_usb_policy(req.data_dir, aid, str(body.get("action") or ""),
                                         confirm_hid_lockout=bool(body.get("confirm_hid_lockout")), actor=who))


def _route_event(req: Any) -> None:
    body = req.body()
    aid = str(body.get("agent_id") or "")
    if allowed(req, "rmm_agent_admin", [aid]):
        req.send_result(record_usb_event(req.data_dir, aid, body))


ROUTES = [
    ("POST", "/api/v59/agent/role", _route_role, "rmm"),
    ("GET", "/api/v59/usb/policy", _route_policy, "rmm"),
    ("POST", "/api/v59/usb/policy", _route_apply, "rmm"),
    ("POST", "/api/v59/usb/event",  _route_event, "rmm"),
]
