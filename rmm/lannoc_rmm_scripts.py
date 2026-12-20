#!/usr/bin/env python3
"""LAN NOC Phase 24.4 — RMM Built-in Remediation Scripts & Relay Templates Submodule.

Extracted from lannoc_rmm_agent.py to separate static script libraries and relay builders
from core control-plane state logic. Re-exported by lannoc_rmm_agent.py for compatibility.
"""
from __future__ import annotations

import json
from typing import Any

BUILTIN_RMM_SCRIPTS: list[dict[str, Any]] = [
    {
        "id": "builtin_restart_spooler_win",
        "name": "Restart Windows Print Spooler",
        "os": "windows",
        "shell": "powershell",
        "category": "services",
        "description": "Clears stuck print jobs and restarts the Windows Spooler service.",
        "script": "Stop-Service -Name Spooler -Force; Remove-Item -Path 'C:\\Windows\\System32\\spool\\PRINTERS\\*' -Force -ErrorAction SilentlyContinue; Start-Service -Name Spooler; (Get-Service Spooler).Status",
        "builtin": True,
    },
    {
        "id": "builtin_restart_nginx_linux",
        "name": "Restart Nginx / Docker Service (Linux)",
        "os": "linux",
        "shell": "bash",
        "category": "services",
        "description": "Validates nginx config and reloads/restarts nginx via systemd.",
        "script": "nginx -t && systemctl reload-or-restart nginx && systemctl is-active nginx",
        "builtin": True,
    },
    {
        "id": "builtin_clear_temp_linux",
        "name": "Clean Journal & Apt Cache (Linux)",
        "os": "linux",
        "shell": "bash",
        "category": "disk",
        "description": "Vacuums systemd journal to 200MB and cleans package caches to reclaim disk space.",
        "script": "journalctl --vacuum-size=200M; (command -v apt-get >/dev/null && apt-get clean) || (command -v dnf >/dev/null && dnf clean all) || true; df -h /",
        "builtin": True,
    },
    {
        "id": "builtin_clear_temp_win",
        "name": "Clear Windows Temp & Check Disk",
        "os": "windows",
        "shell": "powershell",
        "category": "disk",
        "description": "Removes old files from C:\\Windows\\Temp (>7 days) and reports free disk space.",
        "script": "Get-ChildItem 'C:\\Windows\\Temp' -Recurse -Force -ErrorAction SilentlyContinue | Where-Object { $_.LastWriteTime -lt (Get-Date).AddDays(-7) } | Remove-Item -Recurse -Force -ErrorAction SilentlyContinue; Get-PSDrive C | Select-Object Used,Free",
        "builtin": True,
    },
    {
        "id": "builtin_flush_dns_win",
        "name": "Flush DNS Cache (Windows)",
        "os": "windows",
        "shell": "powershell",
        "category": "network",
        "description": "Flushes Windows DNS resolver cache and verifies gateway reachability.",
        "script": "Clear-DnsClientCache; ipconfig /flushdns; Test-NetConnection -ComputerName 1.1.1.1 -InformationLevel Quiet",
        "builtin": True,
    },
    {
        "id": "builtin_security_patches_linux",
        "name": "Install Pending Security Updates (Linux)",
        "os": "linux",
        "shell": "bash",
        "category": "patching",
        "description": "Applies unattended security updates via apt-get or dnf.",
        "script": "if command -v apt-get >/dev/null; then DEBIAN_FRONTEND=noninteractive apt-get update -qq && DEBIAN_FRONTEND=noninteractive apt-get dist-upgrade -y -o Dpkg::Options::='--force-confdef' -o Dpkg::Options::='--force-confold'; elif command -v dnf >/dev/null; then dnf upgrade --security -y; fi",
        "builtin": True,
    },
    {
        "id": "builtin_check_updates_win",
        "name": "Check Pending Windows Updates",
        "os": "windows",
        "shell": "powershell",
        "category": "patching",
        "description": "Queries Windows Update COM searcher for pending software/security patches.",
        "script": "$s=(New-Object -ComObject Microsoft.Update.Session).CreateUpdateSearcher(); $r=$s.Search('IsInstalled=0 and Type=''Software'''); $r.Updates | Select-Object Title,IsMandatory | Format-Table -AutoSize",
        "builtin": True,
    },
    {
        "id": "builtin_top_processes_linux",
        "name": "Top CPU & RAM Processes Snapshot",
        "os": "linux",
        "shell": "bash",
        "category": "diagnostics",
        "description": "Captures top 15 processes sorted by CPU usage and memory summary.",
        "script": "uptime; free -h; ps -eo pid,comm,%cpu,%mem --sort=-%cpu | head -n 16",
        "builtin": True,
    },
]


def _build_linux_rd_relay_script(session_id: str, operator: str, reason: str, require_consent: bool) -> str:
    """Phase 23.9 / 24.9: Lightweight Linux Desktop Remote Desktop relay (VP9 via ffmpeg or X11/Wayland JPEG + xdotool)."""
    sid = json.dumps(session_id)
    return (
        "python3 - <<'PYLRD' </dev/null >/tmp/lannoc-linux-rd.log 2>&1 &\n"
        "import base64, json, os, shutil, subprocess, time, urllib.request\n"
        f"SID = {sid}\n"
        "cfg_p = '/etc/lannoc-agent/config.json'\n"
        "cfg = json.load(open(cfg_p))\n"
        "srv = cfg['server'].rstrip('/'); tok = cfg['agent_token']\n"
        "url = srv + '/api/v56/rmm-agent/rd/agent-sync'\n"
        "env = dict(os.environ); env.setdefault('DISPLAY', ':0')\n"
        "def post(body):\n"
        "    req = urllib.request.Request(url, data=json.dumps(body).encode(), method='POST', headers={'Authorization': 'Bearer ' + tok, 'Content-Type': 'application/json'})\n"
        "    with urllib.request.urlopen(req, timeout=15) as r: return json.loads(r.read().decode())\n"
        "def grab():\n"
        "    tmp = '/tmp/lannoc-rd-frame.jpg'\n"
        "    if shutil.which('scrot'): subprocess.run(['scrot', '-o', '-q', '65', tmp], env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)\n"
        "    elif shutil.which('grim'): subprocess.run(['grim', '-t', 'jpeg', '-q', '65', tmp], env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)\n"
        "    elif shutil.which('import'): subprocess.run(['import', '-window', 'root', '-quality', '65', tmp], env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)\n"
        "    return open(tmp, 'rb').read() if os.path.isfile(tmp) else b''\n"
        "def grab_vp9():\n"
        "    if not shutil.which('ffmpeg'): return b''\n"
        "    p = subprocess.run(['ffmpeg', '-hide_banner', '-loglevel', 'error', '-f', 'x11grab', '-i', env.get('DISPLAY', ':0'), '-frames:v', '1', '-c:v', 'libvpx-vp9', '-deadline', 'realtime', '-cpu-used', '8', '-b:v', '1200k', '-f', 'ivf', 'pipe:1'], env=env, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)\n"
        "    return p.stdout[44:] if p.returncode == 0 and len(p.stdout) > 44 and p.stdout[:4] == b'DKIF' else b''\n"
        "pref_codec = 'tiles'\n"
        "def apply_in(ev):\n"
        "    if not shutil.which('xdotool'): return\n"
        "    k = ev.get('type', ''); x = str(int(ev.get('x', 0))); y = str(int(ev.get('y', 0)))\n"
        "    if k == 'click': subprocess.run(['xdotool', 'mousemove', x, y, 'click', '1'], env=env)\n"
        "    elif k == 'rclick': subprocess.run(['xdotool', 'mousemove', x, y, 'click', '3'], env=env)\n"
        "    elif k == 'dblclick': subprocess.run(['xdotool', 'mousemove', x, y, 'click', '--repeat', '2', '1'], env=env)\n"
        "    elif k == 'move': subprocess.run(['xdotool', 'mousemove', x, y], env=env)\n"
        "    elif k == 'text' and ev.get('text'): subprocess.run(['xdotool', 'type', '--delay', '5', str(ev['text'])], env=env)\n"
        "    elif k == 'key' and ev.get('key'): subprocess.run(['xdotool', 'key', str(ev['key'])], env=env)\n"
        "post({'session_id': SID, 'status': 'active', 'desktop': env.get('DISPLAY', ':0')})\n"
        "deadline = time.time() + 3600\n"
        "while time.time() < deadline:\n"
        "    vp9 = grab_vp9() if pref_codec in ('vp9', 'auto') else b''\n"
        "    if vp9:\n"
        "        body = {'session_id': SID, 'status': 'active', 'capture_ok': True, 'video_chunk_b64': base64.b64encode(vp9).decode('ascii'), 'video_codec': 'vp9', 'video_keyframe': True, 'width': 1920, 'height': 1080}\n"
        "    else:\n"
        "        jpg = grab()\n"
        "        body = {'session_id': SID, 'status': 'active', 'capture_ok': bool(jpg)}\n"
        "        if jpg: body['frame_b64'] = base64.b64encode(jpg).decode('ascii'); body['width'] = 1920; body['height'] = 1080\n"
        "        else: body['capture_error'] = 'Install scrot, grim, or ImageMagick (import) for Linux desktop capture'\n"
        "    try:\n"
        "        resp = post(body)\n"
        "        if resp.get('stop'): break\n"
        "        for ev in (resp.get('inputs') or []):\n"
        "            if ev.get('type') == 'codec': pref_codec = str(ev.get('codec') or 'tiles')\n"
        "            else: apply_in(ev)\n"
        "    except Exception: time.sleep(1)\n"
        "    time.sleep(0.35)\n"
        "PYLRD\n"
        "echo 'Linux desktop RD relay started.'\n"
    )
