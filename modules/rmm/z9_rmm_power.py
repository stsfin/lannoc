"""Restarting an endpoint, Safe Mode, waking a device through an endpoint (Wake-on-LAN), and blinking the lights of one."""
from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from z9_rmm_command_queue import dispatch_signed_command, RESTART_WAIT_SEC
from z9_rmm_store import _append_audit, _load_state, _STATE_LOCK, os_kind


def build_reboot_script(os_name: str, operator: str, delay_sec: int = 60) -> tuple[str, str]:
    """(shell, script) that schedules a restart after `delay_sec`, so the agent can still report back."""
    delay = max(10, min(int(delay_sec or 60), 3600))
    who = "".join(ch for ch in str(operator or "admin") if ch.isalnum() or ch in " ._-@")[:40] or "admin"
    if os_kind(os_name) == "windows":
        return "powershell", (
            f"shutdown.exe /r /t {delay} /d p:4:1 /c \"LAN NOC: restart requested by {who}\"\n"
            "if ($LASTEXITCODE -ne 0) { Write-Output \"shutdown.exe failed with $LASTEXITCODE\"; exit $LASTEXITCODE }\n"
            f"Write-Output 'Restart scheduled in {delay} seconds.'\n"
        )
    minutes = max(1, (delay + 59) // 60)
    return "sh", (
        f"if command -v shutdown >/dev/null 2>&1 && shutdown -r +{minutes} 'LAN NOC: restart requested by {who}' >/dev/null 2>&1; then\n"
        f"  echo 'Restart scheduled in {minutes} minute(s).'\n"
        "else\n"
        f"  (sleep {delay}; reboot || /sbin/reboot) >/dev/null 2>&1 &\n"
        f"  echo 'Restart scheduled in {delay} seconds (reboot).'\n"
        "fi\n"
    )


def queue_agent_safe_mode(
    data_dir: Path,
    agent_id: str,
    action: str,
    delay_sec: int = 15,
    actor: str = "admin",
) -> dict[str, Any]:
    """Register LANNOCAgent for Windows Safe Mode with Networking, or reboot into/out of Safe Mode."""
    act = str(action or "").strip().lower()
    if act not in ("register", "enter", "exit"):
        return {"ok": False, "error": "action must be register, enter, or exit"}
    delay = max(5, min(300, int(delay_sec or 15)))
    with _STATE_LOCK:
        st = _load_state(data_dir)
        ag = st["agents"].get(agent_id)
        if not ag or ag.get("revoked"):
            return {"ok": False, "error_key": "commonErrAgentNotFound", "error": "Unknown or revoked agent"}
        if os_kind(ag.get("os")) != "windows":
            return {"ok": False, "error_key": "rmmOpsErrWinOnly", "error": "This works only on Windows endpoints."}
        if not bool(ag.get("capabilities", {}).get("remote_exec")):
            return {"ok": False, "error_key": "commonErrRemoteExecDisabled", "error": "Endpoint is in Read-Only Telemetry mode — enable Remote Exec first"}
    reg_cmd = (
        'reg.exe add "HKLM\\SYSTEM\\CurrentControlSet\\Control\\SafeBoot\\Network\\LANNOCAgent" '
        '/ve /t REG_SZ /d "Service" /f'
    )
    if act == "register":
        script = f"{reg_cmd}; Write-Output '[LAN NOC] LANNOCAgent registered for Windows Safe Mode with Networking.'"
        name = "Enable Safe Mode with Networking Support"
    elif act == "enter":
        script = (
            f"{reg_cmd}; "
            "bcdedit /set '{current}' safeboot network; "
            "if ($LASTEXITCODE -ne 0) { Write-Error 'bcdedit failed — aborting reboot'; exit 1 }; "
            f"shutdown /r /t {delay} /c 'LAN NOC: Rebooting into Safe Mode with Networking for maintenance'; "
            f"Write-Output '[LAN NOC] Safe Mode with Networking enabled — rebooting in {delay}s.'"
        )
        name = "Reboot into Safe Mode (Networking)"
    else:
        script = (
            "bcdedit /deletevalue '{current}' safeboot; "
            # It also fails when Safe Mode is not set, and then a plain restart is all it takes.
            "if ($LASTEXITCODE -ne 0 -and (bcdedit /enum '{current}' | Out-String) -match '(?m)^safeboot') { Write-Error 'bcdedit failed — aborting reboot'; exit 1 }; "
            f"shutdown /r /t {delay} /c 'LAN NOC: Returning to Normal Boot mode'; "
            f"Write-Output '[LAN NOC] Safe Mode cleared — rebooting into Normal mode in {delay}s.'"
        )
        name = "Exit Safe Mode (Normal Boot)"
    res = dispatch_signed_command(
        data_dir,
        agent_id,
        script,
        shell="powershell",
        script_name=name,
        timeout_sec=60,
        actor=actor,
        inject_sdk=False,
        effect={"kind": "safe_mode", "value": "network" if act == "enter" else ""} if act != "register" else None,
        wait_sec=RESTART_WAIT_SEC if act != "register" else None,
    )
    if res.get("ok"):
        res["action"] = act
        res["delay_sec"] = delay
        _append_audit(data_dir, {"action": f"rmm_safe_mode_{act}", "agent_id": agent_id, "actor": actor, "delay_sec": delay})
    return res


def queue_agent_reboot(
    data_dir: Path,
    agent_id: str,
    actor: str = "admin",
    delay_sec: int = 60,
    allow_defer: bool = False,
    max_snooze: int = 3,
) -> dict[str, Any]:
    with _STATE_LOCK:
        st = _load_state(data_dir)
        ag = st.get("agents", {}).get(agent_id)
        if not ag or ag.get("revoked"):
            return {"ok": False, "error_key": "commonErrAgentNotFound", "error": "Unknown or revoked agent"}
        os_name = str(ag.get("os") or "")
    if allow_defer and os_kind(os_name) == "windows":
        ms = max(1, min(5, int(max_snooze or 3)))
        shell = "powershell"
        script = (
            "$rp = 'HKLM:\\SOFTWARE\\LAN-NOC\\Agent'\n"
            "if (-not (Test-Path $rp)) { New-Item -Path $rp -Force | Out-Null }\n"
            "Set-ItemProperty -Path $rp -Name PendingReboot -Type DWord -Value 1\n"
            "Set-ItemProperty -Path $rp -Name RebootAfterEpoch -Type QWord -Value ([DateTimeOffset]::UtcNow.ToUnixTimeSeconds())\n"
            "Set-ItemProperty -Path $rp -Name RebootSnoozeCount -Type DWord -Value 0\n"
            f"Set-ItemProperty -Path $rp -Name RebootMaxSnooze -Type DWord -Value {ms}\n"
            f"Write-Output 'Workstation reboot deferral prompt armed (max {ms} snoozes).'\n"
        )
    else:
        shell, script = build_reboot_script(os_name, actor, delay_sec)
    res = dispatch_signed_command(
        data_dir, agent_id, script, shell=shell, script_name="Restart computer (deferrable)" if allow_defer else "Restart computer", timeout_sec=60, actor=actor, inject_sdk=False,
        wait_sec=RESTART_WAIT_SEC,
    )
    if res.get("ok"):
        _append_audit(data_dir, {"action": "rmm_reboot_queued", "agent_id": agent_id, "actor": actor, "delay_sec": delay_sec, "allow_defer": bool(allow_defer)})
    return res


_MAC_RE = re.compile(r"^[0-9A-Fa-f]{2}(?:[:-][0-9A-Fa-f]{2}){5}$")


def relay_wol_via_agent(data_dir: Path, relay_agent_id: str, target_mac: str, actor: str = "admin") -> dict[str, Any]:
    mac = str(target_mac or "").strip()
    if not _MAC_RE.fullmatch(mac):
        return {"ok": False, "error_key": "rmmPowerErrMac", "error": "Invalid MAC address (expected AA:BB:CC:DD:EE:FF)"}
    mac_hex = re.sub(r"[:-]", "", mac).upper()
    with _STATE_LOCK:
        st = _load_state(data_dir)
        ag = st.get("agents", {}).get(relay_agent_id)
        if not ag or ag.get("revoked"):
            return {"ok": False, "error_key": "commonErrAgentNotFound", "error": "Unknown or revoked relay agent"}
        kind = os_kind(ag.get("os"))
    if kind == "windows":
        scr = (
            f"$mac = [byte[]]@(0..5 | ForEach-Object {{ [Convert]::ToByte('{mac_hex}'.Substring($_*2,2),16) }})\n"
            "$pkt = ([byte[]](,0xFF * 6)) + ($mac * 16)\n"
            "$u = New-Object System.Net.Sockets.UdpClient; $u.EnableBroadcast = $true; $u.Send($pkt, $pkt.Length, '255.255.255.255', 9) | Out-Null; $u.Close()\n"
            f"Write-Output 'Sent WoL Magic Packet to {mac}'\n"
        )
        return dispatch_signed_command(data_dir, relay_agent_id, scr, shell="powershell", script_name=f"[WoL Relay] {mac}", timeout_sec=30, actor=actor, inject_sdk=False)
    if kind == "macos":  # a stock Mac has perl, but no working python3
        scr = (f"perl -MSocket -e 'socket(S,PF_INET,SOCK_DGRAM,17) or die $!; setsockopt(S,SOL_SOCKET,SO_BROADCAST,1) or die $!; "
               f"send(S,(\"\\xff\" x 6).(pack(\"H12\",\"{mac_hex}\") x 16),0,sockaddr_in(9,INADDR_BROADCAST)) or die $!; print \"Sent WoL Magic Packet to {mac}\\n\"'")
        return dispatch_signed_command(data_dir, relay_agent_id, scr, shell="bash", script_name=f"[WoL Relay] {mac}", timeout_sec=30, actor=actor, inject_sdk=False)
    scr = f"python3 -c \"import socket; m=bytes.fromhex('{mac_hex}'); s=socket.socket(socket.AF_INET,socket.SOCK_DGRAM); s.setsockopt(socket.SOL_SOCKET,socket.SO_BROADCAST,1); s.sendto(b'\\xff'*6+m*16,('255.255.255.255',9)); print('Sent WoL Magic Packet to {mac}')\""
    return dispatch_signed_command(data_dir, relay_agent_id, scr, shell="bash", script_name=f"[WoL Relay] {mac}", timeout_sec=30, actor=actor, inject_sdk=False)


def identify_rmm_host(data_dir: Path, agent_id: str, duration_sec: int = 30, actor: str = "admin") -> dict[str, Any]:
    """Blink Raspberry Pi / SBC chassis LEDs (/sys/class/leds) and/or flash primary NIC LED via ethtool -p."""
    dur = max(5, min(120, int(duration_sec or 30)))
    with _STATE_LOCK:
        st = _load_state(data_dir)
        ag = (st.get("agents") or {}).get(agent_id)
        if not ag or ag.get("revoked"):
            return {"ok": False, "error": "Unknown or revoked agent", "error_key": "commonErrAgentNotFound"}
        if os_kind(str(ag.get("os") or "")) != "linux":
            return {"ok": False, "error": "Identify Host (LED blink) works only on Linux endpoints, such as a Raspberry Pi.",
                    "error_key": "rmmErrIdentifyLinuxOnly"}
        if not (ag.get("capabilities") or {}).get("remote_exec"):
            return {"ok": False, "error": "Remote execution must be enabled on this endpoint", "error_key": "commonErrRemoteExecDisabled"}
    script = (
        f"DUR={dur}\n"
        "BLINKED=''\n"
        "for led in /sys/class/leds/ACT /sys/class/leds/led0 /sys/class/leds/PWR /sys/class/leds/status; do\n"
        "  if [ -w \"$led/trigger\" ]; then\n"
        "    ORIG=$(sed -n 's/.*\\[\\([^]]*\\)\\].*/\\1/p' \"$led/trigger\" 2>/dev/null)\n"
        "    if echo timer > \"$led/trigger\" 2>/dev/null; then\n"
        "      [ -w \"$led/delay_on\" ] && echo 150 > \"$led/delay_on\" 2>/dev/null\n"
        "      [ -w \"$led/delay_off\" ] && echo 150 > \"$led/delay_off\" 2>/dev/null\n"
        "      BLINKED=\"$BLINKED $(basename \"$led\")\"\n"
        "      ( sleep \"$DUR\"; echo \"${ORIG:-none}\" > \"$led/trigger\" 2>/dev/null ) &\n"
        "    fi\n"
        "  fi\n"
        "done\n"
        "NIC=$(ip route get 1.1.1.1 2>/dev/null | awk '{for(i=1;i<=NF;i++) if($i==\"dev\"){print $(i+1); exit}}')\n"
        "if [ -n \"$NIC\" ] && command -v ethtool >/dev/null 2>&1; then\n"
        "  ethtool -p \"$NIC\" \"$DUR\" >/dev/null 2>&1 &\n"
        # Many drivers cannot blink the port light: ethtool then ends at once.
        "  sleep 1; kill -0 $! 2>/dev/null && BLINKED=\"$BLINKED nic:$NIC\"\n"
        "fi\n"
        "if [ -z \"$BLINKED\" ]; then echo 'No controllable chassis LED or ethtool NIC found on this host.'; exit 1; fi\n"
        "echo \"Identifying host for ${DUR}s via:$BLINKED\"\n"
        "wait\n"
    )
    res = dispatch_signed_command(
        data_dir,
        agent_id,
        script,
        shell="bash",
        script_name=f"Identify Host ({dur}s LED blink)",
        timeout_sec=dur + 30,
        actor=actor,
        inject_sdk=False,
    )
    if res.get("ok"):
        _append_audit(data_dir, {"action": "rmm_identify_host", "agent_id": agent_id, "duration_sec": dur, "actor": actor})
    return res
