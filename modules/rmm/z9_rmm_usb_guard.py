"""USB guard: block and allow USB storage on an endpoint, and the server / workstation role it depends on."""
from __future__ import annotations

import base64
import secrets
import time
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from z9_common import KeyedError
from z9_rmm_endpoint_tools import (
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
# What "disable all" turned off: the devices behind a hub only show up once the hub is on again
_WIN_WAKE = ("; foreach ($i in 1..3) { $off = @(Get-PnpDevice -Class USB -PresentOnly -Status ERROR -ErrorAction SilentlyContinue | "
             "Where-Object { $_.Problem -like '*DISABLED' }); if (-not $off) { break }; "
             "$off | Enable-PnpDevice -Confirm:$false -ErrorAction Continue; Start-Sleep -Seconds 3 }")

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
# "Disable all" at every start: the kernel forgets it. The checks come first, so that no server loses its disk or its network.
_LX_OFF_SH, _LX_OFF_UNIT = "/usr/local/lib/z9-usb-off.sh", "/etc/systemd/system/z9-usb-off.service"
_LX_TURN_OFF = (
    _LX_IN_USE
    + "for n in /sys/class/net/*; do case \"$(readlink -f \"$n\")\" in */usb[0-9]*) [ \"$(cat \"$n/operstate\" 2>/dev/null)\" = up ] && { "
    "echo \"The network connection ${n##*/} runs over USB.\" >&2; exit 1; };; esac; done\n"
    f": > {_LX_ALL_OFF}\n"
    "for d in /sys/bus/usb/devices/usb*; do { echo 0 > \"$d/authorized_default\"; } 2>/dev/null; done\n"
    # what is plugged in already: names such as 1-2 and 1-2.4, not the ports of the computer (usb1) or parts of a device (1-2:1.0)
    "for d in /sys/bus/usb/devices/[0-9]*-*; do case \"${d##*/}\" in *:*) ;; *) { echo 0 > \"$d/authorized\"; } 2>/dev/null;; esac; done\ntrue\n"
)
_LX_WAKE = (
    f"if [ -f {_LX_OFF_UNIT} ]; then systemctl disable z9-usb-off.service 2>/dev/null; rm -f {_LX_OFF_UNIT} {_LX_OFF_SH}; systemctl daemon-reload; fi\n"
    "for d in /sys/bus/usb/devices/usb*; do { echo 1 > \"$d/authorized_default\"; } 2>/dev/null; done\n"
    # A device refused meanwhile stays refused otherwise. One behind a hub only shows up once the hub works.
    f"if [ -f {_LX_ALL_OFF} ]; then for i in 1 2 3; do for d in /sys/bus/usb/devices/*/authorized; do "
    "[ \"$(cat \"$d\" 2>/dev/null)\" = 0 ] && { echo 1 > \"$d\"; } 2>/dev/null; done; sleep 2; done; "
    f"rm -f {_LX_ALL_OFF}; fi\n"
)

# --- macOS: the agent answers macOS when a drive is to be mounted (agent-rust/src/usb/mac_block.rs). This file tells it what holds.
# Off until it has been tried on a real Mac; the agent has the same switch (MAC_BLOCK in agent-rust/src/usb/mod.rs).
MAC_BLOCK = False
_MAC_FILE = "/Library/Application Support/LAN-NOC/usb-block"
_MAC_DRIVES = ("drives() { diskutil list external physical | awk '/^\\/dev\\//{print $1}' | while read -r d; do "
               "diskutil info \"$d\" | grep -Eq '^ *Protocol: *USB' && echo \"$d\"; done; }\n")
_MAC_CHECK = "if diskutil info / | grep -Eq '^ *Protocol: *USB'; then echo 'This Mac starts from a USB drive.' >&2; exit 1; fi\n"


def _mac_script(action: str) -> str:
    if action == "disable_removable":
        return (_MAC_CHECK + _MAC_DRIVES + f"OLD=\"$(cat '{_MAC_FILE}' 2>/dev/null)\"\nprintf 'block\\n' > '{_MAC_FILE}' || exit 1\n"
                "for d in $(drives); do diskutil unmountDisk \"$d\" >/dev/null || { "
                f"if [ -n \"$OLD\" ]; then printf '%s\\n' \"$OLD\" > '{_MAC_FILE}'; else rm -f '{_MAC_FILE}'; fi; "
                "echo \"The USB drive $d is in use. Eject it first.\" >&2; exit 1; }; done")
    allow = f"rm -f '{_MAC_FILE}'" if action == "enable_removable" else f"{_MAC_CHECK}printf 'until %s\\n' $(( $(date +%s) + {GRANT_SEC} )) > '{_MAC_FILE}'"
    return _MAC_DRIVES + allow + " || exit 1\nfor d in $(drives); do diskutil mountDisk \"$d\" >/dev/null; done; true"


def _usb_script(action: str, os_k: str) -> tuple[str, str]:
    """(shell, script)"""
    if os_k == "windows":
        on, off = _WIN_START.format(3), _WIN_START.format(4)
        if action == "disable_removable":
            return "powershell", _WIN_STOP + _WIN_TASK_OFF + off + _WIN_WAKE
        if action == "enable_removable":
            return "powershell", _WIN_STOP + _WIN_TASK_OFF + on + _WIN_WAKE
        if action == "grant_temp_30m":
            code = base64.b64encode(off.encode("utf-16-le")).decode("ascii")
            return "powershell", (
                _WIN_STOP
                # A full date: a time of day alone means today, so a grant after 23:30 never ended.
                + f"$a=New-ScheduledTaskAction -Execute 'powershell.exe' -Argument '-NoProfile -EncodedCommand {code}'; "
                "$t=New-ScheduledTaskTrigger -Once -At (Get-Date).AddMinutes(30); "
                "$o=New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries; "
                "Register-ScheduledTask -TaskName 'LanNocUsbRelock' -Action $a -Trigger $t -Settings $o -User 'SYSTEM' -RunLevel Highest -Force | Out-Null; " + on + _WIN_WAKE)
        return "powershell", "Get-PnpDevice -Class USB -Status OK | Disable-PnpDevice -Confirm:$false"
    if os_k == "macos":
        return "bash", _mac_script(action)
    if action == "disable_removable":
        return "bash", (_LX_CHECK + _LX_IN_USE + f"rm -f {_LX_GRANT}\n" + _LX_BLOCK + _LX_UNLOAD + "\n" + _LX_WAKE
                        + "if [ -d /sys/module/usb_storage ]; then echo 'New USB drives are blocked after a restart: the driver is still in use.' >&2; exit 1; fi")
    if action == "enable_removable":
        return "bash", (f"rm -f {_LX_GRANT}; rm -f {_LX_CONF} || exit 1\n" + _LX_LOAD + _LX_WAKE + "true")
    if action == "grant_temp_30m":
        return "bash", (_LX_CHECK + _LX_BLOCK + f"id=$(date +%s)-$$; echo \"$id\" > {_LX_GRANT} || exit 1\n" + _LX_LOAD + _LX_WAKE
                        + "[ -d /sys/module/usb_storage ] || { echo 'The USB storage driver could not be loaded.' >&2; exit 1; }\n"
                        # a drive that is still in use then: try again until it is free, unless something newer was decided
                        f"( sleep {GRANT_SEC}; while [ \"$(cat {_LX_GRANT} 2>/dev/null)\" = \"$id\" ]; do {_LX_UNLOAD}; "
                        f"[ -d /sys/module/usb_storage ] || rm -f {_LX_GRANT}; sleep 20; done ) >/dev/null 2>&1 &")
    return "bash", (
        "command -v systemctl >/dev/null 2>&1 || { echo 'This system has no systemd, so the ports would be on again after a restart.' >&2; exit 1; }\n"
        f"mkdir -p {_LX_OFF_SH.rsplit('/', 1)[0]}\ncat > {_LX_OFF_SH} <<'Z9_OFF'\n{_LX_TURN_OFF}Z9_OFF\n"
        f"sh {_LX_OFF_SH} || {{ rm -f {_LX_OFF_SH}; exit 1; }}\n"
        f"cat > {_LX_OFF_UNIT} <<'Z9_UNIT'\n[Unit]\nDescription=Z9: all USB ports off\nAfter=local-fs.target network-online.target\nWants=network-online.target\n\n"
        f"[Service]\nType=oneshot\nExecStart=/bin/sh {_LX_OFF_SH}\n\n[Install]\nWantedBy=multi-user.target\nZ9_UNIT\n"
        "systemctl daemon-reload && systemctl enable z9-usb-off.service")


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
            raise KeyedError("commonErrAgentNotFound", "Unknown or revoked agent")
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
        "log": {"on": ag.get("usb_log") is True, "can": "usb-log" in (ag.get("features") or [])},
        "devices": _plugged_in(data_dir).get(agent_id) or [],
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
    if os_k == "macos" and not MAC_BLOCK:
        return {"ok": False, "error_key": "epErrUsbMac", "error": "The USB guard does not work on macOS yet."}
    if os_k == "macos" and act == "disable_all_usb_server":
        return {"ok": False, "error_key": "epErrUsbMacAll", "error": "macOS cannot turn its USB ports off. You can only block USB drives."}
    if os_k == "macos" and "usb-guard" not in (ag.get("features") or []):
        return dict(_OLD_AGENT)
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


# --- the log ---------------------------------------------------------------------------------------------------------

_OLD_AGENT = {"ok": False, "error_key": "updCacheErrOld", "error": "The agent of this endpoint is too old for this. Update it first."}


def _plugged_in(data_dir: Path) -> dict[str, Any]:
    """What each endpoint reported last: {agent id: devices}"""
    d = _read_json(data_dir / "rmm_usb_devices.json", {})
    return d if isinstance(d, dict) else {}


def set_usb_log(data_dir: Path, agent_id: str, on: bool, actor: str) -> dict[str, Any]:
    with _agents_lock():
        store = _load_agents(data_dir)
        ag = (store.get("agents") or {}).get(agent_id)
        if not isinstance(ag, dict):
            raise KeyedError("commonErrAgentNotFound", "Unknown or revoked agent")
        if on and "usb-log" not in (ag.get("features") or []):
            return dict(_OLD_AGENT)
        ag["usb_log"] = on
        _save_agents(data_dir, store)
    if not on:
        with _LOCK:
            _write_json(data_dir / "rmm_usb_devices.json", {k: v for k, v in _plugged_in(data_dir).items() if k != agent_id})
    _audit(data_dir, "rmm_usb_log", actor=actor, agent_id=agent_id, detail=f"on={on}")
    return {"ok": True, "on": on}


def store_usb_report(data_dir: Path, ag: dict[str, Any], body: dict[str, Any]) -> dict[str, Any]:
    """The whole list of an endpoint. What came and went since its last list goes to the log, the first list does not."""
    if ag.get("usb_log") is not True:  # turned off meanwhile
        return {"ok": True}
    aid = str(ag["agent_id"])
    raw = body.get("devices") if isinstance(body.get("devices"), list) else []
    now = [{**{k: str(d.get(k) or "")[:160] for k in ("vid", "pid", "serial", "product")}, "storage": d.get("storage") is True} for d in raw[:100] if isinstance(d, dict)]
    with _LOCK:
        all_of_them = _plugged_in(data_dir)
        before = all_of_them.get(aid)
        _write_json(data_dir / "rmm_usb_devices.json", {**all_of_them, aid: now})

    def count(devices: list[dict[str, Any]]) -> Counter:
        return Counter((d["vid"], d["pid"], d["serial"], d["product"]) for d in devices)
    news = [("blocked", ("", "", "", str(name)[:160])) for name in (body.get("refused") if isinstance(body.get("refused"), list) else [])[:50]]
    if isinstance(before, list):
        news += [("detached", d) for d in (count(before) - count(now)).elements()] + [("attached", d) for d in (count(now) - count(before)).elements()]
    for action, (vid, pid, serial, product) in news:
        record_usb_event(data_dir, aid, {"action": action, "vid": vid, "pid": pid, "serial": serial, "product": product})
    return {"ok": True}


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


def _route_log(req: Any) -> None:
    body = req.body()
    aid = str(body.get("agent_id") or "")
    if allowed(req, "rmm_agent_admin", [aid]):
        req.send_result(set_usb_log(req.data_dir, aid, body.get("on") is True, req.actor()))


def _route_event(req: Any) -> None:
    body = req.body()
    aid = str(body.get("agent_id") or "")
    if allowed(req, "rmm_agent_admin", [aid]):
        req.send_result(record_usb_event(req.data_dir, aid, body))


ROUTES = [
    ("POST", "/api/v59/agent/role", _route_role, "rmm"),
    ("GET", "/api/v59/usb/policy", _route_policy, "rmm"),
    ("POST", "/api/v59/usb/policy", _route_apply, "rmm"),
    ("POST", "/api/v59/usb/log", _route_log, "rmm"),
    ("POST", "/api/v59/usb/event",  _route_event, "rmm"),
]
