"""USB guard: block and allow USB storage on an endpoint, and the server / workstation role it depends on."""
from __future__ import annotations

import base64
import secrets
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from lannoc_common import KeyedError
from lannoc_rmm_endpoint_tools import (
    _LOCK, _agent_os_kind, _agents_lock, _audit, _load_agents, _now_iso, _queue_agent_cmd,
    _read_json, _save_agents, _write_json, allowed, confirmed_actor, endpoint,
)

GRANT_SEC = 1800
MODES = {
    "disable_removable": "removable_blocked",
    "grant_temp_30m": "temp_30m_grant",
    "enable_removable": "allow",
    "disable_all_usb_server": "all_usb_disabled_server",
}

# --- Windows: the two drivers of USB drives (USBSTOR, and UASPStor for the faster ones) do not start any more
_WIN_START = ("foreach ($s in 'USBSTOR','UASPStor') {{ $k=\"HKLM:\\SYSTEM\\CurrentControlSet\\Services\\$s\"; "
              "if (Test-Path $k) {{ Set-ItemProperty -Path $k -Name Start -Value {} }} }}")
_WIN_TASK_OFF = "Get-ScheduledTask -TaskName 'LanNocUsbRelock' -ErrorAction SilentlyContinue | Unregister-ScheduledTask -Confirm:$false; "
_WIN_STOP = "$ErrorActionPreference='Stop'; "

# --- Linux: the drivers are not loaded any more. The block stays on disk during the 30 minutes: a restart ends them.
_LX_CONF, _LX_GRANT = "/etc/modprobe.d/lannoc-usb-block.conf", "/run/lannoc-usb-grant"
# "Disable all" was used since the last start. Only then does "allow" wake devices, so that it leaves alone what another program refused.
_LX_ALL_OFF = "/run/lannoc-usb-all-off"
_LX_CHECK = (
    "if grep -qs '/usb-storage\\.ko' \"/lib/modules/$(uname -r)/modules.builtin\"; then "
    "echo 'USB storage is built into the kernel of this system, so it cannot be blocked this way.' >&2; exit 1; fi\n"
)
_LX_IN_USE = (
    "for d in /sys/block/*; do case \"$(readlink -f \"$d\")\" in */usb[0-9]*) "
    "if lsblk -nro MOUNTPOINT \"/dev/${d##*/}\" 2>/dev/null | grep -q .; then "
    "echo \"The USB drive ${d##*/} is in use. Unmount it first.\" >&2; exit 1; fi;; esac; done\n"
)
_LX_BLOCK = f"printf 'blacklist usb-storage\\nblacklist uas\\n' > {_LX_CONF} || exit 1\n"
_LX_UNLOAD = "modprobe -r uas 2>/dev/null; modprobe -r usb-storage 2>/dev/null"
_LX_LOAD = "modprobe usb-storage 2>/dev/null; modprobe uas 2>/dev/null\n"


def _usb_script(action: str, os_k: str) -> tuple[str, str]:
    """(shell, script)"""
    if os_k == "windows":
        on, off = _WIN_START.format(3), _WIN_START.format(4)
        if action == "disable_removable":
            return "powershell", _WIN_STOP + _WIN_TASK_OFF + off
        if action == "enable_removable":
            return "powershell", (
                _WIN_STOP + _WIN_TASK_OFF + on
                # and what "disable all" turned off: the devices behind a hub only show up once the hub is on again
                + "; foreach ($i in 1..3) { Get-PnpDevice -Class USB -PresentOnly -Status ERROR -ErrorAction SilentlyContinue | "
                "Where-Object { $_.Problem -like '*DISABLED' } | Enable-PnpDevice -Confirm:$false -ErrorAction Continue; Start-Sleep -Seconds 3 }")
        if action == "grant_temp_30m":
            code = base64.b64encode(off.encode("utf-16-le")).decode("ascii")
            return "powershell", (
                _WIN_STOP
                # A full date: a time of day alone means today, so a grant after 23:30 never ended.
                + f"$a=New-ScheduledTaskAction -Execute 'powershell.exe' -Argument '-NoProfile -EncodedCommand {code}'; "
                "$t=New-ScheduledTaskTrigger -Once -At (Get-Date).AddMinutes(30); "
                "$o=New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries; "
                "Register-ScheduledTask -TaskName 'LanNocUsbRelock' -Action $a -Trigger $t -Settings $o -User 'SYSTEM' -RunLevel Highest -Force | Out-Null; " + on)
        return "powershell", "Get-PnpDevice -Class USB -Status OK | Disable-PnpDevice -Confirm:$false"
    if action == "disable_removable":
        return "bash", (_LX_CHECK + _LX_IN_USE + f"rm -f {_LX_GRANT}\n" + _LX_BLOCK + _LX_UNLOAD + "\n"
                        "if [ -d /sys/module/usb_storage ]; then echo 'New USB drives are blocked after a restart: the driver is still in use.' >&2; exit 1; fi")
    if action == "enable_removable":
        return "bash", (f"rm -f {_LX_GRANT}; rm -f {_LX_CONF} || exit 1\n" + _LX_LOAD
                        + "for d in /sys/bus/usb/devices/usb*; do { echo 1 > \"$d/authorized_default\"; } 2>/dev/null; done\n"
                        # A device plugged in meanwhile stays refused otherwise. One behind a hub only shows up once the hub works.
                        + f"if [ -f {_LX_ALL_OFF} ]; then for i in 1 2 3; do for d in /sys/bus/usb/devices/*/authorized; do "
                        "[ \"$(cat \"$d\" 2>/dev/null)\" = 0 ] && { echo 1 > \"$d\"; } 2>/dev/null; done; sleep 2; done; "
                        f"rm -f {_LX_ALL_OFF}; fi; true")
    if action == "grant_temp_30m":
        return "bash", (_LX_CHECK + _LX_BLOCK + f"id=$(date +%s)-$$; echo \"$id\" > {_LX_GRANT} || exit 1\n" + _LX_LOAD
                        + "[ -d /sys/module/usb_storage ] || { echo 'The USB storage driver could not be loaded.' >&2; exit 1; }\n"
                        # a drive that is still in use then: try again until it is free, unless something newer was decided
                        f"( sleep {GRANT_SEC}; while [ \"$(cat {_LX_GRANT} 2>/dev/null)\" = \"$id\" ]; do {_LX_UNLOAD}; "
                        f"[ -d /sys/module/usb_storage ] || rm -f {_LX_GRANT}; sleep 20; done ) >/dev/null 2>&1 &")
    return "bash", f": > {_LX_ALL_OFF}; " + "for d in /sys/bus/usb/devices/usb*; do { echo 0 > \"$d/authorized_default\"; } 2>/dev/null || true; done"


def _looks_like_a_server(ag: dict[str, Any]) -> bool:
    """Agents send "windows" or "linux" as the system; which one it is stands in os_version."""
    form = str(ag.get("form_factor") or "").lower()
    if form in ("laptop", "desktop"):
        return False
    names = f"{ag.get('os') or ''} {ag.get('os_version') or ''}".lower()
    return form == "server" or any(k in names for k in ("server", "ubuntu", "debian", "rhel", "red hat", "rocky", "alma", "centos", "proxmox"))


def _until(seconds: int) -> str:
    return datetime.fromtimestamp(time.time() + seconds, tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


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
        raise KeyedError("errUnknownAction", "Choose a role: server, workstation or found automatically.")
    with _agents_lock():
        store = _load_agents(data_dir)
        ag = (store.get("agents") or {}).get(aid)
        if not isinstance(ag, dict):
            raise KeyedError("v84ErrAgentNotFound", "Unknown or revoked agent")
        if r_norm == "auto":
            ag["role_locked"] = False
            ag["device_role"] = "server" if _looks_like_a_server(ag) else "workstation"
        else:
            ag["device_role"] = r_norm
            ag["role_locked"] = bool(locked)
        _save_agents(data_dir, store)
    _audit(data_dir, "rmm_set_role", actor=actor, agent_id=aid, detail=f"role={ag['device_role']} locked={ag.get('role_locked')}")
    return {"ok": True, "agent_id": aid, "device_role": ag["device_role"], "role_locked": bool(ag.get("role_locked"))}


def get_usb_policy(data_dir: Path, agent_id: str) -> dict[str, Any]:
    ag = endpoint(data_dir, agent_id)
    waiting = [c for c in (_load_agents(data_dir).get("commands") or {}).values() if c.get("agent_id") == agent_id
               and (c.get("effect") or {}).get("kind") == "usb" and c.get("status") in ("queued", "dispatched", "running")]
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
        "pending": str(waiting[-1]["effect"].get("mode") or "") if waiting else "",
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
    if act not in MODES:
        raise KeyedError("errUnknownAction", "Unknown action.")
    ag = endpoint(data_dir, agent_id)
    if act == "disable_all_usb_server":
        if str(ag.get("device_role") or "workstation").lower() != "server":
            return {"ok": False, "error_key": "epErrUsbServerOnly",
                    "error": "All USB ports can be turned off only on a server: on a workstation the keyboard and mouse would stop working. Set the role to server first."}
        if not confirm_hid_lockout:
            return {"ok": False, "error_key": "epErrUsbConfirm", "error": "Tick the box first: USB keyboards and mice of this server stop working."}

    os_k = _agent_os_kind(ag)
    if os_k == "macos":  # it got the Linux commands, which do nothing there, and was shown as blocked
        return {"ok": False, "error_key": "epErrUsbMac", "error": "The USB guard does not work on macOS yet."}
    shell, script = _usb_script(act, os_k)
    # What is shown changes once the endpoint has done it: usb_policy_applied().
    res = _queue_agent_cmd(data_dir, agent_id, f"USB Policy: {act}", shell, script, actor=actor, effect={"kind": "usb", "mode": MODES[act]})
    if not res.get("ok"):
        return res
    _audit(data_dir, f"rmm_usb_{act}", actor=actor, agent_id=agent_id, detail=f"mode={MODES[act]}")
    return {**res, "policy": _policy(MODES[act], actor)}


def _policy(mode: str, actor: str) -> dict[str, Any]:
    return {"mode": mode, "temp_grant_expires_at": _until(GRANT_SEC) if mode == "temp_30m_grant" else "", "updated_at": _now_iso(), "updated_by": actor}


def usb_policy_applied(data_dir: Path, agent_id: str, mode: str, actor: str) -> None:
    """The endpoint has done it. The 30 minutes start now."""
    with _agents_lock():
        store = _load_agents(data_dir)
        if agent_id in (store.get("agents") or {}):
            store["agents"][agent_id]["usb_policy"] = _policy(mode, actor)
            _save_agents(data_dir, store)


def record_usb_event(data_dir: Path, agent_id: str, event: dict[str, Any]) -> dict[str, Any]:
    endpoint(data_dir, agent_id)
    ev = {
        "id": "usb_" + secrets.token_hex(4),
        "agent_id": str(agent_id or ""),
        "vid": str(event.get("vid") or "")[:160],
        "pid": str(event.get("pid") or "")[:160],
        "serial": str(event.get("serial") or "")[:160],
        "product": str(event.get("product") or "USB Device")[:160],
        "user": str(event.get("user") or "")[:160],
        "action": str(event.get("action") or "attached")[:160],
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
        req.send_result(set_agent_device_role(req.data_dir, aid, str(body.get("role") or "auto"), locked=body.get("locked", True) is not False, actor=req.actor()))


def _route_policy(req: Any) -> None:
    aid = req.query("agent_id").strip()
    if allowed(req, "rmm_view", [aid]):
        req.send_result(get_usb_policy(req.data_dir, aid))


def _route_apply(req: Any) -> None:
    body = req.body()
    aid = str(body.get("agent_id") or "")
    if allowed(req, "rmm_agent_admin", [aid]) and (who := confirmed_actor(req, body)):
        req.send_result(apply_usb_policy(req.data_dir, aid, str(body.get("action") or ""),
                                         confirm_hid_lockout=body.get("confirm_hid_lockout") is True, actor=who))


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
