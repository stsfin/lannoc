#!/usr/bin/env python3
"""Z9 Control Center — RMM Built-in Remediation Scripts & Relay Templates Submodule.

Extracted from lannoc_rmm_agent.py to separate static script libraries and relay builders
from core control-plane state logic. Re-exported by lannoc_rmm_agent.py for compatibility.
"""
from __future__ import annotations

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
