"""Removing an endpoint: revoke it, delete it, or have the agent uninstall itself first."""
from __future__ import annotations

from pathlib import Path
from typing import Any

import z9_rmm_event_log as _event_log
import z9_endpoint_snapshots as _snapshots
import z9_probe_hub as _probe_hub
from z9_rmm_command_queue import dispatch_signed_command
from z9_rmm_store import _append_audit, _load_state, _now_iso, _save_state, _STATE_LOCK, os_kind


# Linux (systemd, OpenWrt procd, cron @reboot / Python agent) and macOS (launchd). Files are removed first and
# the service is stopped last: stopping it kills this script with it. No nohup: it fails under launchd.
# Keep in step with spawn_signed_self_uninstall in agent-rust/src/main.rs. [.] keeps pkill from finding and stopping the script itself.
_LINUX_UNINSTALL_SCRIPT = r"""( trap '' HUP; sleep 2
  [ -x /usr/local/bin/lannoc-agent ] && /usr/local/bin/lannoc-agent leave-mirror 2>/dev/null
  if [ "$(uname -s)" = Darwin ]; then
    tccutil reset Accessibility com.stsfin.lannoc-agent 2>/dev/null || true
    tccutil reset ScreenCapture com.stsfin.lannoc-agent 2>/dev/null || true
    rm -f /usr/local/bin/lannoc-agent /usr/local/bin/lannoc-agent.py /Library/LaunchDaemons/io.lannoc.rmm-agent.plist
    [ -e "/Library/Application Support/LAN-NOC/apple-cache-is-ours" ] && AssetCacheManagerUtil flushCache 2>/dev/null && AssetCacheManagerUtil deactivate 2>/dev/null
    rm -rf "/Library/Application Support/LAN-NOC" /Library/Caches/z9-update-cache
    launchctl bootout system/io.lannoc.rmm-agent 2>/dev/null || true
  else
    systemctl disable lannoc-agent.service lannoc-rmm.service 2>/dev/null || true
    [ -x /etc/init.d/lannoc-rmm ] && /etc/init.d/lannoc-rmm disable 2>/dev/null
    crontab -l 2>/dev/null | grep -q lannoc-agent.py && (crontab -l 2>/dev/null | grep -v lannoc-agent.py | crontab - 2>/dev/null)
    rm -f /etc/systemd/system/lannoc-agent.service /etc/systemd/system/lannoc-rmm.service /etc/init.d/lannoc-rmm
    rm -f /usr/local/bin/lannoc-agent /usr/local/bin/lannoc-agent.py /usr/bin/lannoc-agent.py
    rm -f /etc/apt/apt.conf.d/90z9-update-cache /usr/local/lib/z9-update-cache
    rm -rf /etc/lannoc-agent /etc/lannoc-rmm /var/lib/lannoc-agent /var/cache/z9-update-cache
    systemctl daemon-reload 2>/dev/null || true
    pkill -f 'lannoc-agent[.]py run' 2>/dev/null
    systemctl stop lannoc-agent.service lannoc-rmm.service 2>/dev/null || true
  fi
) </dev/null >/dev/null 2>&1 &
echo 'LAN NOC agent uninstall scheduled.'"""

_WINDOWS_UNINSTALL_SCRIPT = (
    "$u = 'C:\\Program Files\\LAN-NOC-Agent\\Uninstall-LanNocAgent.ps1'\n"
    "if (Test-Path $u) {\n"
    "  Start-Process powershell.exe -WindowStyle Hidden -ArgumentList \"-NoProfile -ExecutionPolicy Bypass -File `\"$u`\" -ForceSigned\"\n"
    "} else {\n"
    "  Start-Process powershell.exe -WindowStyle Hidden -ArgumentList \"-NoProfile -Command Start-Sleep 2; Stop-Service LANNOCAgent -Force -EA SilentlyContinue; sc.exe delete LANNOCAgent; Unregister-ScheduledTask -TaskName LANNOCAgent -Confirm:`$false -EA SilentlyContinue; Remove-Item 'C:\\Program Files\\LAN-NOC-Agent','C:\\ProgramData\\LAN-NOC-Agent' -Recurse -Force -EA SilentlyContinue; Remove-Item 'HKLM:\\SOFTWARE\\LAN-NOC\\Agent','HKLM:\\SOFTWARE\\Microsoft\\Windows\\CurrentVersion\\Uninstall\\LANNOCAgent' -Recurse -Force -EA SilentlyContinue\"\n"
    "}\n"
    "Write-Output 'LAN NOC Windows agent uninstall scheduled.'"
)


def revoke_rmm_agent(
    data_dir: Path,
    agent_id: str,
    delete: bool = False,
    uninstall: bool = False,
    force_delete: bool = False,
    actor: str = "admin",
) -> dict[str, Any]:
    queue_uninstall_os = ""
    with _STATE_LOCK:
        st = _load_state(data_dir)
        ag = st.get("agents", {}).get(agent_id)
        if not ag:
            return {"ok": False, "error_key": "commonErrAgentNotFound", "error": "Agent not found"}
        hostname = ag.get("hostname", "")
        if delete and uninstall and not force_delete and not ag.get("revoked"):
            if ag.get("pending_uninstall"):
                # Asked for before: removed now, the agent would never get the order and stay on the computer.
                return {"ok": True, "agent_id": agent_id, "deleted": False, "pending_uninstall": True}
            ag["pending_uninstall"] = True
            ag["uninstall_requested_at"] = _now_iso()
            if ag.get("capabilities", {}).get("remote_exec"):
                queue_uninstall_os = str(ag.get("os") or "linux").lower()
            _save_state(data_dir, st)
            _append_audit(data_dir, {
            "actor": actor,
                "action": "agent_uninstall_queued",
                "agent_id": agent_id,
                "hostname": hostname,
            })
        elif delete:
            st["agents"].pop(agent_id, None)
            _event_log.forget(data_dir, agent_id)
            _snapshots.forget_endpoint(data_dir, agent_id)
            _probe_hub.forget_agent_probe(data_dir, agent_id)
            try:
                from z9_hardware_warranty import forget_agent_warranty
                forget_agent_warranty(data_dir, agent_id)
            except Exception:
                pass
            _save_state(data_dir, st)
            _append_audit(data_dir, {
            "actor": actor,
                "action": "agent_deleted",
                "agent_id": agent_id,
                "hostname": hostname,
            })
            return {"ok": True, "agent_id": agent_id, "deleted": True, "pending_uninstall": False}
        else:
            ag["revoked"] = True
            ag["revoked_at"] = _now_iso()
            _save_state(data_dir, st)
            _probe_hub.forget_agent_probe(data_dir, agent_id)
            _append_audit(data_dir, {
            "actor": actor,
                "action": "agent_revoked",
                "agent_id": agent_id,
                "hostname": hostname,
            })
            return {"ok": True, "agent_id": agent_id, "deleted": False, "pending_uninstall": False}

    if queue_uninstall_os:
        is_win = os_kind(queue_uninstall_os) == "windows"
        dispatch_signed_command(
            data_dir,
            agent_id,
            _WINDOWS_UNINSTALL_SCRIPT if is_win else _LINUX_UNINSTALL_SCRIPT,
            shell="powershell" if is_win else "bash",
            script_name="Uninstall LAN NOC Agent",
            timeout_sec=30,
            actor=actor,
            inject_sdk=False,
            wait_sec=0,
        )
    return {"ok": True, "agent_id": agent_id, "deleted": False, "pending_uninstall": True}


UNINSTALL_QUIET_SEC = 150  # agents check in every 30 seconds


def _drop_uninstalled(data_dir: Path, st: dict[str, Any], now: float) -> bool:
    """Removes endpoints that got their uninstall order and have not checked in since (call under _STATE_LOCK and save)."""
    gone = [aid for aid, ag in (st.get("agents") or {}).items()
            if ag.get("uninstall_delivered_at") and now - float(ag.get("last_seen_ts") or 0) > UNINSTALL_QUIET_SEC]
    for aid in gone:
        ag = st["agents"].pop(aid)
        _event_log.forget(data_dir, aid)
        _snapshots.forget_endpoint(data_dir, aid)
        _probe_hub.forget_agent_probe(data_dir, aid)
        _append_audit(data_dir, {"action": "agent_uninstalled", "agent_id": aid, "hostname": ag.get("hostname", "")})
    return bool(gone)
