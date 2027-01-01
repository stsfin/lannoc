"""The scripts that install the agent on Linux, Windows and macOS, with the check of what they download."""
from __future__ import annotations

import hashlib
import re
from pathlib import Path


# The Python edition of the agent (z9-rmm-agent.py) for Linux devices without a native build.
# serve_map points this at APP_DIR; the default covers running from a checkout.
PY_AGENT_PATH = Path(__file__).resolve().parent / "z9-rmm-agent.py"
PY_AGENT_URL_PATH = "/api/v56/rmm-agent/python-agent.py"


def python_agent_info() -> dict[str, str]:
    """SHA-256 and version of the Python agent this server hands out ({} if the file is missing)."""
    try:
        raw = PY_AGENT_PATH.read_bytes()
    except OSError:
        return {}
    m = re.search(rb'^AGENT_VERSION = "([^"]+)"', raw, re.M)
    return {"sha256": hashlib.sha256(raw).hexdigest(), "version": m.group(1).decode() if m else ""}


def generate_linux_python_installer_sh(
    server_url: str,
    enroll_token: str,
    cert_sha256: str = "",
    allow_remote_exec: bool = False,
) -> str:
    """One-liner installer for the Python agent: any Linux with Python 3.6+ (MIPS/PowerPC/RISC-V,
    old distros, routers). POSIX sh so it also runs under busybox ash. Uses systemd when present,
    else OpenWrt procd, else a cron @reboot entry."""
    srv = (server_url or "http://127.0.0.1:8765").rstrip("/")
    info = python_agent_info()
    sha = info.get("sha256", "")
    pin_flag = f" --pin-sha256 '{cert_sha256}'" if cert_sha256 else ""
    exec_flag = " --allow-remote-exec" if allow_remote_exec else ""
    # The download is checked against the SHA-256 below, so a self-signed server is fine to fetch from.
    insecure_curl = " -k" if srv.startswith("https://") and cert_sha256 else ""
    insecure_wget = " --no-check-certificate" if srv.startswith("https://") and cert_sha256 else ""
    return f"""#!/bin/sh
# Z9 Control Center RMM Agent (Python edition) - 1-line installer for Linux devices without a native agent build
set -eu
[ "$(id -u)" = "0" ] || {{ echo "Run as root (sudo)."; exit 1; }}
PY="$(command -v python3 || true)"
[ -n "$PY" ] || {{ echo "python3 is required (apt install python3 / opkg install python3 / apk add python3)."; exit 1; }}
"$PY" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 6) else 1)' || {{ echo "Python 3.6 or newer is required."; exit 1; }}

BIN_DIR=/usr/local/bin
[ -d "$BIN_DIR" ] || mkdir -p "$BIN_DIR" 2>/dev/null || BIN_DIR=/usr/bin
AGENT="$BIN_DIR/lannoc-agent.py"
CFG_DIR=/etc/lannoc-rmm
TMP="$(mktemp)"
URL='{srv}{PY_AGENT_URL_PATH}'
echo "[Z9] Downloading the Python agent from $URL"
if command -v curl >/dev/null 2>&1; then curl -fsSL{insecure_curl} "$URL" -o "$TMP"
elif command -v wget >/dev/null 2>&1; then wget -q{insecure_wget} -O "$TMP" "$URL"
else "$PY" -c 'import sys,urllib.request,ssl; c=ssl._create_unverified_context() if sys.argv[3]=="1" else None; open(sys.argv[2],"wb").write(urllib.request.urlopen(sys.argv[1],context=c).read())' "$URL" "$TMP" "{'1' if insecure_curl else '0'}"
fi
GOT="$("$PY" -c 'import hashlib,sys; print(hashlib.sha256(open(sys.argv[1],"rb").read()).hexdigest())' "$TMP")"
if [ "$GOT" != "{sha}" ]; then echo "[Z9] Download check failed (SHA-256 mismatch)."; rm -f "$TMP"; exit 1; fi

# Enroll first: when that fails (an expired token, no connection), the agent that runs now stays as it is.
mkdir -p "$CFG_DIR"; chmod 700 "$CFG_DIR"
"$PY" "$TMP" enroll --server '{srv}' --token '{enroll_token}' --config "$CFG_DIR/config.json"{pin_flag}{exec_flag} || {{ rm -f "$TMP"; exit 1; }}

# Stop an existing agent of either kind so the device does not run two.
if command -v systemctl >/dev/null 2>&1; then
  systemctl disable --now lannoc-agent.service lannoc-rmm.service 2>/dev/null || true
fi
[ -x /etc/init.d/lannoc-rmm ] && /etc/init.d/lannoc-rmm stop 2>/dev/null || true
pkill -f "lannoc-agent[.]py run" 2>/dev/null || true

mv -f "$TMP" "$AGENT"; chmod 755 "$AGENT"
RUN="$PY $AGENT run --config $CFG_DIR/config.json"

if command -v systemctl >/dev/null 2>&1 && [ -d /run/systemd/system ]; then
  cat > /etc/systemd/system/lannoc-rmm.service <<UNIT
[Unit]
Description=Z9 Control Center RMM Agent (Python edition)
After=network-online.target
Wants=network-online.target

[Service]
ExecStart=$RUN
Restart=always
RestartSec=10

[Install]
WantedBy=multi-user.target
UNIT
  systemctl daemon-reload
  systemctl enable --now lannoc-rmm.service
  echo "[Z9] Python agent enrolled and running (systemd: lannoc-rmm.service)."
elif [ -f /etc/rc.common ] && command -v procd >/dev/null 2>&1 || [ -x /sbin/procd ]; then
  cat > /etc/init.d/lannoc-rmm <<INIT
#!/bin/sh /etc/rc.common
START=99
USE_PROCD=1
start_service() {{
  procd_open_instance
  procd_set_param command $RUN
  procd_set_param respawn
  procd_close_instance
}}
INIT
  chmod 755 /etc/init.d/lannoc-rmm
  /etc/init.d/lannoc-rmm enable
  /etc/init.d/lannoc-rmm start
  echo "[Z9] Python agent enrolled and running (procd: /etc/init.d/lannoc-rmm)."
else
  nohup $RUN >/dev/null 2>&1 &
  if (crontab -l 2>/dev/null | grep -v lannoc-agent.py; echo "@reboot $RUN >/dev/null 2>&1") | crontab - 2>/dev/null; then
    echo "[Z9] Python agent enrolled and running (started now and from cron @reboot)."
  else
    echo "[Z9] Python agent enrolled and running, but it will not start after a reboot: there is no systemd, procd or cron here."
    echo "[Z9] Have your system start this at boot: $RUN"
  fi
fi
"""


def _failover_flag(urls: list[str] | None) -> str:
    """The enroll option with the standby servers, or nothing. The callers pass checked addresses only."""
    from z9_standby_servers import SERVER_URL_RE
    csv_urls = ",".join(u.strip().rstrip("/") for u in urls or [] if SERVER_URL_RE.fullmatch(str(u).strip()))
    return f" --failover-urls '{csv_urls}'" if csv_urls else ""


_AGENT_RELEASE_BASE = "https://github.com/stsfin/lannoc/releases/latest/download"
_AGENT_SUMS_URL = f"{_AGENT_RELEASE_BASE}/lannoc-agent-SHA256SUMS.txt"
_AGENT_Z9_SUMS_URL = f"{_AGENT_RELEASE_BASE}/z9-agent-SHA256SUMS.txt"


def _download_agent_sh(file: str) -> str:
    """Download z9-agent-$SUFFIX when present in the release, falling back to lannoc-agent-$SUFFIX."""
    return f"""BIN="z9-agent-$SUFFIX"
echo "[Z9] Downloading $BIN from GitHub Releases..."
if ! curl -fsSL "{_AGENT_RELEASE_BASE}/$BIN" -o "{file}" 2>/dev/null; then
  BIN="lannoc-agent-$SUFFIX"
  echo "[Z9] Falling back to $BIN..."
  curl -fsSL "{_AGENT_RELEASE_BASE}/$BIN" -o "{file}"
fi"""


def _download_agent_ps(folder: str) -> str:
    """The same for Windows, with the check: downloads the program for $WinArch to $NewExe. The list goes to `folder` for a moment."""
    return r"""$BinName = "z9-agent-windows-$WinArch.exe"
Write-Host "[Z9] Downloading $BinName..."
try {
    Invoke-WebRequest -UseBasicParsing -Uri "@BASE@/$BinName" -OutFile $NewExe
} catch {
    $BinName = "lannoc-agent-windows-$WinArch.exe"
    Write-Host "[Z9] Falling back to $BinName..."
    Invoke-WebRequest -UseBasicParsing -Uri "@BASE@/$BinName" -OutFile $NewExe
}
$SumsFile = Join-Path @FOLDER@ 'lannoc-agent-sums.txt'
$SumsLoaded = $false
if ($BinName -like 'z9-agent-*') {
    try {
        Invoke-WebRequest -UseBasicParsing -Uri '@Z9SUMS@' -OutFile $SumsFile
        $SumsLoaded = $true
    } catch {}
}
if (-not $SumsLoaded) {
    Invoke-WebRequest -UseBasicParsing -Uri '@SUMS@' -OutFile $SumsFile
}
$SumLine = @(Get-Content -Path $SumsFile) -match ('^[0-9a-fA-F]{64}\s+\*?' + [regex]::Escape($BinName) + '$') | Select-Object -First 1
Remove-Item -Path $SumsFile -Force -ErrorAction SilentlyContinue
if (-not $SumLine -or (Get-FileHash -Path $NewExe -Algorithm SHA256).Hash -ne $SumLine.Substring(0, 64)) {
    Remove-Item -Path $NewExe -Force -ErrorAction SilentlyContinue
    throw 'Download check failed (SHA-256 mismatch). Nothing was installed. Run the command again.'
}""".replace("@BASE@", _AGENT_RELEASE_BASE).replace("@Z9SUMS@", _AGENT_Z9_SUMS_URL).replace("@SUMS@", _AGENT_SUMS_URL).replace("@FOLDER@", folder)


def _check_download_sh(file: str, sha_cmd: str) -> str:
    """Shell lines that stop the installer when $BIN, downloaded to `file`, is not the file its release lists."""
    return f"""SUMS=""
if [ "${{BIN#z9-agent-}}" != "$BIN" ]; then
  SUMS="$(curl -fsSL "{_AGENT_Z9_SUMS_URL}" 2>/dev/null || true)"
fi
if [ -z "$SUMS" ]; then
  SUMS="$(curl -fsSL "{_AGENT_SUMS_URL}")"
fi
WANT="$(printf '%s\\n' "$SUMS" | awk -v f="$BIN" '{{ sub(/^[*]/, "", $2); if ($2 == f) print $1 }}')"
GOT="$({sha_cmd} "{file}" | awk '{{ print $1 }}')"
if [ -z "$WANT" ] || [ "$GOT" != "$WANT" ]; then echo "[Z9] Download check failed (SHA-256 mismatch). Nothing was installed. Run the command again."; exit 1; fi"""


def generate_linux_installer_sh(
    server_url: str,
    enroll_token: str,
    cert_sha256: str = "",
    allow_remote_exec: bool = False,
    failover_urls: list[str] | None = None,
) -> str:
    srv = (server_url or "http://127.0.0.1:8765").rstrip("/")
    pin_flag = f" --pin-sha256 '{cert_sha256}'" if cert_sha256 else ""
    exec_flag = " --allow-remote-exec" if allow_remote_exec else ""
    systemd_hardening = (
        "PrivateTmp=yes"
        if allow_remote_exec
        # The agent replaces its own program when it updates, and saves the server's key in its config. The rest is what
        # the update cache sets in the package managers; "-" skips those that this computer does not have.
        else "NoNewPrivileges=yes\nProtectSystem=full\nReadWritePaths=/usr/local/bin /etc/lannoc-agent\n"
             "ReadWritePaths=-/etc/apt -/etc/dnf -/etc/yum.repos.d -/etc/zypp -/etc/pacman.d -/usr/local/lib -/usr/lib/zypp\nPrivateTmp=yes"
    )
    return f"""#!/usr/bin/env bash
set -euo pipefail
# Z9 Control Center Native Rust RMM Agent — 1-Line Linux systemd Installer
# Before anything else: an enrollment uses up the token.
[ "$(id -u)" = 0 ] || {{ echo "[Z9] Run as root (sudo)."; exit 1; }}
command -v systemctl >/dev/null 2>&1 || {{ echo "[Z9] This installer needs systemd, which is not here. Use the one for the Python agent."; exit 1; }}
ARCH="$(uname -m)"
case "$ARCH" in
  x86_64|amd64) SUFFIX="linux-x86_64" ;;
  aarch64|arm64) SUFFIX="linux-aarch64" ;;
  armv6l|armv7l|armv8l|armhf|arm) SUFFIX="linux-armv6" ;;  # 32-bit Raspberry Pi OS (Zero/1/2/3/4)
  *) echo "Unsupported architecture: $ARCH"; exit 1 ;;
esac

# Next to its final place, then moved there: a program that is running cannot be written to. An agent that runs now
# stays as it is until the download and the enrollment have worked.
mkdir -p /usr/local/bin
NEW="$(mktemp /usr/local/bin/.lannoc-agent.XXXXXX)"
trap 'rm -f "$NEW"' EXIT
{_download_agent_sh("$NEW")}
{_check_download_sh("$NEW", "sha256sum")}
chmod 0755 "$NEW"

mkdir -p /etc/lannoc-agent
chmod 0700 /etc/lannoc-agent
"$NEW" enroll --server '{srv}' --token '{enroll_token}' --config /etc/lannoc-agent/config.json{pin_flag}{exec_flag}{_failover_flag(failover_urls)}
chmod 0600 /etc/lannoc-agent/config.json
mv -f "$NEW" /usr/local/bin/lannoc-agent

# Replace the legacy Python agent if it is installed, so the device does not run two agents.
if systemctl list-unit-files lannoc-rmm.service >/dev/null 2>&1; then
  systemctl disable --now lannoc-rmm.service 2>/dev/null || true
  rm -f /etc/systemd/system/lannoc-rmm.service /usr/local/bin/lannoc-agent.py
fi

cat >/etc/systemd/system/lannoc-agent.service <<'UNIT'
[Unit]
Description=Z9 Control Center RMM Agent
After=network-online.target
Wants=network-online.target

[Service]
Type=simple
ExecStart=/usr/local/bin/lannoc-agent run --config /etc/lannoc-agent/config.json
Restart=always
RestartSec=10
{systemd_hardening.rstrip()}

[Install]
WantedBy=multi-user.target
UNIT

systemctl daemon-reload
systemctl enable lannoc-agent.service
systemctl restart lannoc-agent.service  # also an agent that was running: it has a new program and a new config
echo "[Z9] Agent enrolled and running via systemd."
"""


# How the uninstaller on a PC finds the hash of the PIN. The agent puts the same lines into the uninstaller of an older
# installation (agent-rust/src/windows/tray.rs). The data folder is closed to users, the registry key is not.
_UNINSTALL_PIN_LOOKUP = r"""if (-not ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) { Start-Process powershell.exe -Verb RunAs -ArgumentList "-NoProfile -ExecutionPolicy Bypass -File `"$PSCommandPath`""; exit }
$expectedHash = "$(Get-Content -LiteralPath 'C:\ProgramData\LAN-NOC-Agent\uninstall-pin.txt' -Raw -EA SilentlyContinue)".Trim()
if (-not $expectedHash) { $expectedHash = (Get-ItemProperty -Path $RegPath -Name 'UninstallPinHash' -EA SilentlyContinue).UninstallPinHash }"""


def generate_windows_installer_ps1(
    server_url: str,
    enroll_token: str,
    cert_sha256: str = "",
    allow_remote_exec: bool = False,
    virtual_display: bool = False,
    failover_urls: list[str] | None = None,
) -> str:
    srv = (server_url or "http://127.0.0.1:8765").rstrip("/")
    pin_arg = f' --pin-sha256 "{cert_sha256}"' if cert_sha256 else ""
    vdd_block = ""
    if virtual_display:
        from z9_virtual_display import virtual_display_install_block

        vdd_block = (
            "\n# Option: virtual screen for computers without a monitor (Virtual Display Driver)\n"
            "Write-Host '[Z9] Installing the virtual display (option)...'\n"
            + virtual_display_install_block().replace("Write-Output", "Write-Host")
        )
    exec_arg = " --allow-remote-exec" if allow_remote_exec else ""
    return f"""# Z9 Control Center Native Rust RMM Agent — Windows Service / GPO / Intune Silent Installer
$ErrorActionPreference = 'Stop'
# Installing a service needs administrator rights (GPO, Intune and RMM runs are SYSTEM, which passes).
# Stop with a clear message instead of failing later on a confusing download or access error.
# `throw`, not `exit`: the script usually runs through `irm ... | iex`, where exit would close the window.
if (-not ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {{
    Write-Host '[Z9] This installer needs an administrator PowerShell.' -ForegroundColor Red
    Write-Host '[Z9] Right-click PowerShell (or Windows Terminal), choose "Run as administrator", and run the command again.' -ForegroundColor Yellow
    throw 'Z9 Control Center agent not installed: PowerShell is not running as administrator.'
}}
$InstallDir = 'C:\\Program Files\\LAN-NOC-Agent'
$DataDir    = 'C:\\ProgramData\\LAN-NOC-Agent'
New-Item -ItemType Directory -Force -Path $InstallDir, $DataDir | Out-Null
# config.json holds the agent token: only SYSTEM and Administrators may read it (SIDs: group names are localized).
& icacls.exe $DataDir /inheritance:r /grant:r '*S-1-5-18:(OI)(CI)F' '*S-1-5-32-544:(OI)(CI)F' | Out-Null

$ProgressPreference = 'SilentlyContinue'
try {{ [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12 -bor 3072 }} catch {{}}
$WinArch = if ($env:PROCESSOR_ARCHITECTURE -eq 'ARM64' -or $env:PROCESSOR_ARCHITEW6432 -eq 'ARM64') {{ 'aarch64' }} else {{ 'x86_64' }}
$ExePath = Join-Path $InstallDir 'lannoc-agent.exe'
$NewExe = Join-Path $InstallDir 'lannoc-agent-new.exe'
$CfgPath = Join-Path $DataDir 'config.json'
# Download and enroll first: when that fails (an expired token, no connection), the agent that runs now stays as it is.
{_download_agent_ps("$InstallDir")}
& $NewExe enroll --server '{srv}' --token '{enroll_token}' --config $CfgPath{pin_arg}{exec_arg}{_failover_flag(failover_urls)}
# A native command's exit code does not trip $ErrorActionPreference: check it, or an expired token would
# still install and start a service without a config.
if ($LASTEXITCODE -ne 0 -or -not (Test-Path $CfgPath)) {{
    $code = $LASTEXITCODE
    Remove-Item -Path $NewExe -Force -ErrorAction SilentlyContinue
    throw "Enrollment failed (exit $code). Check that the token is valid and not expired."
}}

# Stop any existing native or legacy PowerShell agent process/task/service before replacing binary
Stop-ScheduledTask -TaskName 'LANNOCAgent' -ErrorAction SilentlyContinue
Stop-Service -Name 'LANNOCAgent' -Force -ErrorAction SilentlyContinue
Get-CimInstance Win32_Process -ErrorAction SilentlyContinue | Where-Object {{ $_.CommandLine -like '*lannoc-rmm-agent.ps1*' }} | ForEach-Object {{ Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }}
Get-Process -Name 'lannoc-agent' -ErrorAction SilentlyContinue | Stop-Process -Force -ErrorAction SilentlyContinue
Remove-Item -Path (Join-Path $InstallDir 'lannoc-rmm-agent.ps1') -Force -ErrorAction SilentlyContinue
foreach ($try in 1..10) {{  # Windows frees the file of a stopped program a moment later
    Start-Sleep -Milliseconds 600
    try {{ Move-Item -Path $NewExe -Destination $ExePath -Force; break }} catch {{ if ($try -eq 10) {{ throw }} }}
}}
$IconFile = Join-Path $InstallDir 'lannoc-agent.ico'
try {{ Invoke-WebRequest -UseBasicParsing -Uri '{srv}/lannoc-agent.ico' -OutFile $IconFile -TimeoutSec 10 }} catch {{}}

# Lock down config.json ACL to SYSTEM and Administrators only
icacls $CfgPath /inheritance:r /grant:r '*S-1-5-18:(F)' '*S-1-5-32-544:(F)' | Out-Null

# Write Windows System Tray & Icon settings to Registry (HKLM:\\SOFTWARE\\LAN-NOC\\Agent)
$RegPath = 'HKLM:\\SOFTWARE\\LAN-NOC\\Agent'
New-Item -Path $RegPath -Force | Out-Null
Set-ItemProperty -Path $RegPath -Name 'ShowTrayIcon' -Value 1 -Type DWord
Set-ItemProperty -Path $RegPath -Name 'IconPath' -Value (Join-Path $InstallDir 'lannoc-agent.ico') -Type String
Set-ItemProperty -Path $RegPath -Name 'ServerUrl' -Value '{srv}' -Type String

# Install PIN-aware Windows Uninstaller (the agent gets the PIN from the server when it first reports; -ForceSigned is the removal from Z9)
$UninstPath = Join-Path $InstallDir 'Uninstall-LanNocAgent.ps1'
@'
param([switch]$ForceSigned)
$ErrorActionPreference = 'SilentlyContinue'
$RegPath = 'HKLM:\\SOFTWARE\\LAN-NOC\\Agent'
{_UNINSTALL_PIN_LOOKUP}
if (-not $ForceSigned -and $expectedHash -and $expectedHash.Length -eq 64) {{
    $entered = ''
    try {{
        Add-Type -AssemblyName Microsoft.VisualBasic -EA Stop
        $entered = [Microsoft.VisualBasic.Interaction]::InputBox('Enter the Z9 Control Center Agent Uninstall PIN to remove this agent:', 'Z9 Control Center Agent Uninstall PIN', '')
    }} catch {{
        $sec = Read-Host 'Enter Z9 Control Center Agent Uninstall PIN' -AsSecureString
        $entered = [Runtime.InteropServices.Marshal]::PtrToStringAuto([Runtime.InteropServices.Marshal]::SecureStringToBSTR($sec))
    }}
    if (-not $entered) {{ Write-Error 'Uninstall cancelled: PIN required.'; exit 2 }}
    $sha = [System.Security.Cryptography.SHA256]::Create()
    $actualHash = ([BitConverter]::ToString($sha.ComputeHash([Text.Encoding]::UTF8.GetBytes($entered.Trim()))) -replace '-','').ToLower()
    if ($actualHash -ne $expectedHash.ToLower()) {{
        Write-Error 'Invalid Uninstall PIN. Removal blocked.'
        exit 3
    }}
}}
Start-Sleep -Seconds 1
Stop-ScheduledTask -TaskName 'LANNOCAgent' -EA SilentlyContinue
Stop-Service -Name 'LANNOCAgent' -Force -EA SilentlyContinue
Get-CimInstance Win32_Process -EA SilentlyContinue | Where-Object {{ $_.CommandLine -like '*lannoc-rmm-agent.ps1*' }} | ForEach-Object {{ Stop-Process -Id $_.ProcessId -Force -EA SilentlyContinue }}
Get-Process -Name 'lannoc-agent' -EA SilentlyContinue | Stop-Process -Force -EA SilentlyContinue
sc.exe delete LANNOCAgent | Out-Null
Unregister-ScheduledTask -TaskName 'LANNOCAgent' -Confirm:$false -EA SilentlyContinue
Remove-ItemProperty -Path 'HKLM:\\SOFTWARE\\Microsoft\\Windows\\CurrentVersion\\Run' -Name 'LANNOCAgentTray' -EA SilentlyContinue
$DoKey = 'HKLM:\\SOFTWARE\\Policies\\Microsoft\\Windows\\DeliveryOptimization'
$cacheHost = (Get-ItemProperty -Path $RegPath -Name 'UpdateCacheHost' -EA SilentlyContinue).UpdateCacheHost
if ($cacheHost -and (Get-ItemProperty -Path $DoKey -Name 'DOCacheHost' -EA SilentlyContinue).DOCacheHost -eq $cacheHost) {{ Remove-ItemProperty -Path $DoKey -Name 'DOCacheHost' -EA SilentlyContinue }}
netsh.exe advfirewall firewall delete rule name='Z9 update cache' | Out-Null
netsh.exe advfirewall firewall delete rule name='Z9 decoy ports' | Out-Null
Remove-Item -Path 'HKLM:\\SOFTWARE\\LAN-NOC\\Agent','HKLM:\\SOFTWARE\\Microsoft\\Windows\\CurrentVersion\\Uninstall\\LANNOCAgent','HKLM:\\SYSTEM\\CurrentControlSet\\Control\\SafeBoot\\Network\\LANNOCAgent' -Recurse -Force -EA SilentlyContinue
Start-Process cmd.exe -WindowStyle Hidden -ArgumentList '/c ping 127.0.0.1 -n 3 >nul & rmdir /s /q "C:\\Program Files\\LAN-NOC-Agent" & rmdir /s /q "C:\\ProgramData\\LAN-NOC-Agent"'
Write-Host '[Z9] Agent uninstalled.'
'@ | Set-Content -Path $UninstPath -Encoding UTF8

# Register in Windows Add/Remove Programs
$ArpPath = 'HKLM:\\SOFTWARE\\Microsoft\\Windows\\CurrentVersion\\Uninstall\\LANNOCAgent'
New-Item -Path $ArpPath -Force | Out-Null
Set-ItemProperty -Path $ArpPath -Name 'DisplayName' -Value 'Z9 Control Center RMM Agent' -Type String
Set-ItemProperty -Path $ArpPath -Name 'Publisher' -Value 'Z9 Control Center' -Type String
Set-ItemProperty -Path $ArpPath -Name 'DisplayIcon' -Value (Join-Path $InstallDir 'lannoc-agent.ico') -Type String
Set-ItemProperty -Path $ArpPath -Name 'UninstallString' -Value "powershell.exe -NoProfile -ExecutionPolicy Bypass -File `"$UninstPath`"" -Type String
Set-ItemProperty -Path $ArpPath -Name 'NoModify' -Value 1 -Type DWord
Set-ItemProperty -Path $ArpPath -Name 'NoRepair' -Value 1 -Type DWord

# Run the agent as the LANNOCAgent Windows service (LocalSystem, automatic start, restart on failure).
# Agents up to 5.10.6 used a SYSTEM scheduled task: remove it.
Unregister-ScheduledTask -TaskName 'LANNOCAgent' -Confirm:$false -ErrorAction SilentlyContinue
$BinPath = "`"$ExePath`" run --config `"$CfgPath`""
$SvcKey = 'HKLM:\\SYSTEM\\CurrentControlSet\\Services\\LANNOCAgent'
if (Get-Service -Name 'LANNOCAgent' -ErrorAction SilentlyContinue) {{
    # Set the path in the registry: sc.exe config mangles the quotes when called from PowerShell 5.1
    Set-ItemProperty -Path $SvcKey -Name 'ImagePath' -Value $BinPath -Type ExpandString
    Set-ItemProperty -Path $SvcKey -Name 'ObjectName' -Value 'LocalSystem' -Type String
    Set-Service -Name 'LANNOCAgent' -StartupType Automatic -DisplayName 'Z9 Control Center RMM Agent'
}} else {{
    New-Service -Name 'LANNOCAgent' -BinaryPathName $BinPath -DisplayName 'Z9 Control Center RMM Agent' -StartupType Automatic -Description 'Z9 Control Center RMM agent: outbound-only telemetry, signed scripts, updates and remote desktop.' | Out-Null
}}
sc.exe failure LANNOCAgent reset= 86400 actions= restart/5000/restart/10000/restart/30000 | Out-Null
sc.exe failureflag LANNOCAgent 1 | Out-Null
# Register LANNOCAgent under SafeBoot\\Network so the service starts in Safe Mode with Networking for server maintenance
reg.exe add "HKLM\\SYSTEM\\CurrentControlSet\\Control\\SafeBoot\\Network\\LANNOCAgent" /ve /t REG_SZ /d "Service" /f | Out-Null
Start-Service -Name 'LANNOCAgent'

# Register & launch Windows System Tray status icon in interactive user sessions (reads HKLM:\\SOFTWARE\\LAN-NOC\\Agent)
$RunKey = 'HKLM:\\SOFTWARE\\Microsoft\\Windows\\CurrentVersion\\Run'
Set-ItemProperty -Path $RunKey -Name 'LANNOCAgentTray' -Value "conhost.exe --headless `"$ExePath`" tray" -Type String -ErrorAction SilentlyContinue
if ([System.Diagnostics.Process]::GetCurrentProcess().SessionId -gt 0) {{
    try {{ Start-Process -FilePath 'conhost.exe' -ArgumentList "--headless `"$ExePath`" tray" -WorkingDirectory $InstallDir -WindowStyle Hidden }} catch {{}}
}}
{vdd_block}
Start-Sleep -Seconds 2
$svc = Get-Service -Name 'LANNOCAgent' -ErrorAction SilentlyContinue
if ($svc -and $svc.Status -eq 'Running') {{
    Write-Host '[Z9] Windows RMM Agent enrolled and running as the Z9 Control Center RMM Agent service.'
}} else {{
    Write-Host "[Z9] Agent enrolled, but the Z9 Control Center RMM Agent service (LANNOCAgent) is $($svc.Status). Check: Get-Service LANNOCAgent"
}}
"""


_MACOS_PYTHON_SH = r"""
# python3 is needed on the Mac for the Web Terminal and the file manager (short-lived relays).
Z9_PYTHON="${Z9_PYTHON:-${LANNOC_PYTHON:-}}"   # clt | brew | skip; empty = ask the technician (or clt without a terminal)
py_ok() {
  if xcode-select -p >/dev/null 2>&1 && /usr/bin/python3 -c 'import pty' >/dev/null 2>&1; then return 0; fi
  for c in /opt/homebrew/bin/python3 /usr/local/bin/python3 /Library/Frameworks/Python.framework/Versions/Current/bin/python3; do
    [ -x "$c" ] && "$c" -c 'import pty' >/dev/null 2>&1 && return 0
  done
  return 1
}
BREW=""
for b in /opt/homebrew/bin/brew /usr/local/bin/brew; do [ -x "$b" ] && BREW="$b" && break; done
install_clt() {
  echo "    Installing Apple Command Line Tools (includes python3; a few minutes)..."
  touch /tmp/.com.apple.dt.CommandLineTools.installondemand.in-progress
  LABEL="$(softwareupdate -l 2>/dev/null | grep -E '^[[:space:]]*\* (Label: )?Command Line Tools' | sed -E 's/^[[:space:]]*\* (Label: )?//' | sort -V | tail -n 1 || true)"
  if [ -n "$LABEL" ]; then sudo softwareupdate -i "$LABEL" --verbose || true; fi
  rm -f /tmp/.com.apple.dt.CommandLineTools.installondemand.in-progress
}
install_brew_python() {
  OWNER="$(stat -f %Su "$(dirname "$(dirname "$BREW")")" 2>/dev/null || echo "${SUDO_USER:-}")"
  echo "    Installing Python with Homebrew (as $OWNER)..."
  sudo -u "$OWNER" "$BREW" install python || true
}
echo "[2/4] Checking python3 (needed for the Web Terminal and the file manager)..."
if py_ok; then
  echo "    python3 found."
else
  CHOICE="$Z9_PYTHON"
  if [ -z "$CHOICE" ] && (: </dev/tty >/dev/tty) 2>/dev/null; then   # a real terminal, not MDM / Jamf
    {
      echo "    python3 is not installed. Z9 Control Center's Web Terminal and file manager need it on this Mac."
      echo "      1) Install Apple Command Line Tools (recommended)"
      [ -n "$BREW" ] && echo "      2) Install Python with Homebrew ($BREW)"
      echo "      3) Skip (the Web Terminal and file manager will not work until python3 is installed)"
      printf "    Choose [1]: "
    } >/dev/tty
    read -r ANS </dev/tty || ANS=""
    case "$ANS" in 2) CHOICE=brew ;; 3) CHOICE=skip ;; *) CHOICE=clt ;; esac
  fi
  [ -z "$CHOICE" ] && CHOICE=clt
  [ "$CHOICE" = brew ] && [ -z "$BREW" ] && CHOICE=clt
  case "$CHOICE" in
    brew) install_brew_python ;;
    skip) echo "    Skipped. Install later with: xcode-select --install" ;;
    *) install_clt ;;
  esac
  if [ "$CHOICE" != skip ]; then
    if py_ok; then echo "    python3 installed."; else echo "    WARNING: python3 is still missing. Install it with: xcode-select --install (the agent works without it, except the Web Terminal and file manager)."; fi
  fi
fi
"""


def generate_macos_installer_sh(
    server_url: str,
    enroll_token: str,
    cert_sha256: str = "",
    allow_remote_exec: bool = False,
    failover_urls: list[str] | None = None,
) -> str:
    """Phase 17.5: 1-Line macOS launchd Installer for Apple Silicon (arm64) & Intel (x86_64)."""
    srv = (server_url or "http://127.0.0.1:8765").rstrip("/")
    pin_flag = f" --pin-sha256 '{cert_sha256}'" if cert_sha256 else ""
    exec_flag = " --allow-remote-exec" if allow_remote_exec else ""
    ha_flag = _failover_flag(failover_urls)
    return f"""#!/usr/bin/env bash
set -euo pipefail
# Z9 Control Center Native Rust RMM Agent — 1-Line macOS launchd Installer (Apple Silicon + Intel)
ARCH="$(uname -m)"
case "$ARCH" in
  arm64|aarch64) SUFFIX="macos-aarch64" ;;
  x86_64)        SUFFIX="macos-x86_64" ;;
  *) echo "Unsupported macOS architecture: $ARCH"; exit 1 ;;
esac

INSTALL_DIR="/usr/local/bin"
CONFIG_DIR="/Library/Application Support/LAN-NOC"
APP_BUNDLE="$CONFIG_DIR/LAN NOC Agent.app"
APP_BIN="$APP_BUNDLE/Contents/MacOS/lannoc-agent"
PLIST="/Library/LaunchDaemons/io.lannoc.rmm-agent.plist"

sudo mkdir -p "$INSTALL_DIR" "$CONFIG_DIR" "$APP_BUNDLE/Contents/MacOS" "$APP_BUNDLE/Contents/Resources"
echo "[1/4] Downloading Z9 RMM Agent & packaging LAN NOC Agent.app..."
# A folder of its own: root installs what is in it, so no other user may be able to put a file there.
DL="$(mktemp -d /tmp/lannoc.XXXXXX)"
trap 'rm -rf "$DL"' EXIT
{_download_agent_sh("$DL/lannoc-agent")}
{_check_download_sh("$DL/lannoc-agent", "shasum -a 256")}
sudo install -m 0755 "$DL/lannoc-agent" "$APP_BIN"
sudo ln -sf "$APP_BIN" "$INSTALL_DIR/lannoc-agent"

# Build LAN NOC .icns icon for macOS System Settings (Privacy & Security) & dialogs
if curl -fsSL "{srv}/lannoc-icon.png" -o "$DL/icon.png" 2>/dev/null || curl -fsSL "https://raw.githubusercontent.com/stsfin/lannoc/main/lannoc-icon.png" -o "$DL/icon.png" 2>/dev/null; then
  ICONSET="$DL/lannoc.iconset"
  mkdir -p "$ICONSET"
  for sz in 16 32 64 128 256 512; do
    sips -z $sz $sz "$DL/icon.png" --out "$ICONSET/icon_${{sz}}x${{sz}}.png" >/dev/null 2>&1 || true
  done
  iconutil -c icns "$ICONSET" -o "$DL/lannoc.icns" >/dev/null 2>&1 && sudo install -m 0644 "$DL/lannoc.icns" "$APP_BUNDLE/Contents/Resources/lannoc.icns" || true
fi

sudo tee "$APP_BUNDLE/Contents/Info.plist" >/dev/null <<'INFOEOF'
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>CFBundleDevelopmentRegion</key><string>en</string>
  <key>CFBundleDisplayName</key><string>LAN NOC Agent</string>
  <key>CFBundleExecutable</key><string>lannoc-agent</string>
  <key>CFBundleIconFile</key><string>lannoc</string>
  <key>CFBundleIdentifier</key><string>com.stsfin.lannoc-agent</string>
  <key>CFBundleInfoDictionaryVersion</key><string>6.0</string>
  <key>CFBundleName</key><string>LAN NOC Agent</string>
  <key>CFBundlePackageType</key><string>APPL</string>
  <key>CFBundleShortVersionString</key><string>5.17</string>
  <key>LSBackgroundOnly</key><false/>
  <key>LSUIElement</key><true/>
</dict>
</plist>
INFOEOF

sudo codesign --force --deep --sign - --identifier com.stsfin.lannoc-agent "$APP_BUNDLE" >/dev/null 2>&1 || true
# What somebody allowed an earlier copy does not count for this one, though macOS still shows it as on. Let it ask again.
for what in ScreenCapture Accessibility; do sudo tccutil reset "$what" com.stsfin.lannoc-agent >/dev/null 2>&1 || true; done
/System/Library/Frameworks/CoreServices.framework/Frameworks/LaunchServices.framework/Support/lsregister -f "$APP_BUNDLE" >/dev/null 2>&1 || true
{_MACOS_PYTHON_SH}
echo "[3/4] Enrolling endpoint with Z9 Control Center ({srv})..."
sudo "$APP_BIN" enroll \\
  --server '{srv}' \\
  --token '{enroll_token}' \\
  --config "$CONFIG_DIR/agent.json"{pin_flag}{exec_flag}{ha_flag}
sudo chmod 0600 "$CONFIG_DIR/agent.json"  # it holds the agent's token

echo "[4/4] Installing & starting launchd daemon..."
sudo tee "$PLIST" >/dev/null <<'EOF'
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key><string>io.lannoc.rmm-agent</string>
  <key>ProgramArguments</key>
  <array>
    <string>/Library/Application Support/LAN-NOC/LAN NOC Agent.app/Contents/MacOS/lannoc-agent</string>
    <string>run</string>
    <string>--config</string>
    <string>/Library/Application Support/LAN-NOC/agent.json</string>
  </array>
  <key>RunAtLoad</key><true/>
  <key>KeepAlive</key><true/>
  <key>StandardOutPath</key><string>/var/log/lannoc-agent.log</string>
  <key>StandardErrorPath</key><string>/var/log/lannoc-agent.err.log</string>
</dict>
</plist>
EOF
sudo chown root:wheel "$PLIST"
sudo chmod 0644 "$PLIST"
sudo launchctl bootout system "$PLIST" 2>/dev/null || true
# An agent that was running takes a moment to end, and until then launchd refuses the new one.
for try in 1 2 3 4 5 6 7 8 9; do
  sudo launchctl bootstrap system "$PLIST" 2>/dev/null && break
  sleep 1
done
sudo launchctl print system/io.lannoc.rmm-agent >/dev/null 2>&1 || sudo launchctl bootstrap system "$PLIST"
echo "Z9 Control Center macOS RMM Agent installed and running!"
"""
