"""What is installed on an endpoint, its disks and encryption: the scans, removing an app, and the recovery key."""
from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from z9_common import ps_literal
from z9_rmm_command_queue import dispatch_signed_command, wake_agent
from z9_rmm_roles import check_rmm_permission, rmm_permission_error
from z9_rmm_script_sdk import _MAC_CFG_SH, build_script_preamble
from z9_rmm_store import _append_audit, _load_state, _now_iso, _save_state, _STATE_LOCK, os_kind
from z9_rmm_updates import _update_scan_command


def _drop_uninstalling(st: dict[str, Any], cmd: dict[str, Any]) -> None:
    """An app uninstall that was cancelled or timed out is no longer "Uninstalling…" in the apps list."""
    ag = (st.get("agents") or {}).get(str(cmd.get("agent_id") or ""))
    pend = ((ag or {}).get("inventory") or {}).get("uninstalling")
    if isinstance(pend, dict):
        pend.pop(str(cmd.get("cmd_id") or ""), None)


_SW_UID_RE = re.compile(r"^(reg64|reg32|regu|dpkg|rpm|apk|pacman|flatpak|snap|brew|cask|app):[^\x00-\x1f]{1,300}$")
_SW_SOURCES = {"registry", "registry_user", "dpkg", "rpm", "apk", "pacman", "flatpak", "snap", "brew", "cask", "app"}
_SW_MAX = 1500


def _clean_software_list(raw: list[Any]) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for s in raw[:_SW_MAX]:
        if not isinstance(s, dict) or not s.get("name"):
            continue
        uid = str(s.get("uid") or "")[:320]
        src = str(s.get("source") or "")
        out.append({
            "name": str(s.get("name") or "")[:160],
            "version": str(s.get("version") or "")[:64],
            "publisher": str(s.get("publisher") or "")[:100],
            "installed": str(s.get("installed") or "")[:32],
            "source": src if src in _SW_SOURCES else "",
            **({"source_package": str(s["source_package"])[:160]} if s.get("source_package") else {}),
            "uid": uid if _SW_UID_RE.match(uid) else "",
            # The LAN NOC agent itself has its own uninstall (Agent Settings); removing it here would cut the endpoint off.
            # An app in the profile of one user (regu:) has no uninstaller that SYSTEM can start.
            "uninstallable": bool(s.get("uninstallable", True)) and bool(_SW_UID_RE.match(uid)) and not uid.startswith("regu:")
            and not re.search(r"(?i):LANNOCAgent$|lannoc-rmm-agent|lannoc-agent", uid) and not str(s.get("name") or "").startswith(("LAN NOC RMM Agent", "Z9 Control Center RMM Agent")),
        })
    return out


_WIN_INVENTORY_PS = r"""$sw = New-Object System.Collections.ArrayList
foreach ($r in @(@('64','HKLM:\Software\Microsoft\Windows\CurrentVersion\Uninstall'), @('32','HKLM:\Software\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall'))) {
  Get-ChildItem -LiteralPath $r[1] -EA SilentlyContinue | ForEach-Object {
    $p = Get-ItemProperty -LiteralPath $_.PSPath -EA SilentlyContinue
    # Same list as Settings > Apps: no hidden system components and no updates of other products.
    if (-not $p.DisplayName -or $p.SystemComponent -eq 1 -or $p.ParentKeyName -or $p.ReleaseType) { return }
    [void]$sw.Add(@{ name=[string]$p.DisplayName; version=[string]$p.DisplayVersion; publisher=[string]$p.Publisher; installed=[string]$p.InstallDate; source='registry'; uid=('reg' + $r[0] + ':' + $_.PSChildName); uninstallable=[bool]($p.UninstallString -or $p.QuietUninstallString) })
  }
}
# Phase 23.7: Also scan loaded per-user hives (HKU\*\Software\...\Uninstall) for VS Code User, Discord, Teams, Spotify, etc.
Get-ChildItem -LiteralPath 'Registry::HKEY_USERS' -EA SilentlyContinue | Where-Object { $_.PSChildName -match '^S-1-5-21-' -and $_.PSChildName -notlike '*_Classes' } | ForEach-Object {
  $sid = $_.PSChildName
  $uPath = "Registry::HKEY_USERS\$sid\Software\Microsoft\Windows\CurrentVersion\Uninstall"
  Get-ChildItem -LiteralPath $uPath -EA SilentlyContinue | ForEach-Object {
    $p = Get-ItemProperty -LiteralPath $_.PSPath -EA SilentlyContinue
    if (-not $p.DisplayName -or $p.SystemComponent -eq 1 -or $p.ParentKeyName -or $p.ReleaseType) { return }
    [void]$sw.Add(@{ name=[string]$p.DisplayName; version=[string]$p.DisplayVersion; publisher=[string]$p.Publisher; installed=[string]$p.InstallDate; source='registry_user'; uid=('regu:' + $sid + ':' + $_.PSChildName); uninstallable=[bool]($p.UninstallString -or $p.QuietUninstallString) })
  }
}
$sw = @($sw | Sort-Object { $_.name } | Select-Object -First 1500)
$enc = @{ status='unknown'; method='BitLocker'; recovery_key='' }
try {
  $bl = Get-BitLockerVolume -MountPoint 'C:' -EA Stop
  $enc.status = [string]$bl.ProtectionStatus
  $kp = $bl.KeyProtector | Where-Object { $_.KeyProtectorType -eq 'RecoveryPassword' } | Select-Object -First 1
  if ($kp) { $enc.recovery_key = [string]$kp.RecoveryPassword }
} catch {}
$disks = @()
try {
  Get-PhysicalDisk -EA Stop | ForEach-Object {
    $rc = $null
    try { $rc = $_ | Get-StorageReliabilityCounter -EA SilentlyContinue } catch {}
    $wear = if ($rc -and $null -ne $rc.Wear) { [int]$rc.Wear } else { $null }
    $temp = if ($rc -and $null -ne $rc.Temperature -and [int]$rc.Temperature -gt 0) { [int]$rc.Temperature } else { $null }
    $poh = if ($rc -and $null -ne $rc.PowerOnHours) { [int]$rc.PowerOnHours } else { $null }
    $rErr = if ($rc -and $null -ne $rc.ReadErrorsTotal) { [int]$rc.ReadErrorsTotal } else { $null }
    $wErr = if ($rc -and $null -ne $rc.WriteErrorsTotal) { [int]$rc.WriteErrorsTotal } else { $null }
    $szGb = if ($_.Size) { [math]::Round([double]$_.Size / 1GB, 1) } else { $null }
    $disks += @{
      model=[string]$_.FriendlyName; serial=([string]$_.SerialNumber).Trim();
      health=[string]$_.HealthStatus; media=[string]$_.MediaType; bus=[string]$_.BusType;
      size_gb=$szGb; wear_pct=$wear; temp_c=$temp; power_on_hours=$poh;
      read_errors=$rErr; write_errors=$wErr
    }
  }
} catch {}
$batPct = $null; $batH = ''
try { $b = Get-CimInstance Win32_Battery -EA Stop | Select-Object -First 1; if ($b) { $batPct = [int]$b.EstimatedChargeRemaining; $batH = [string]$b.Status } } catch {}
$osb = ''
try {
  $cv = Get-ItemProperty 'HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion' -EA Stop
  $cap = (Get-CimInstance Win32_OperatingSystem -EA SilentlyContinue).Caption
  if (-not $cap) { $cap = [string]$cv.ProductName }
  $osb = ('{0} {1} (build {2}.{3})' -f $cap, [string]$cv.DisplayVersion, [string]$cv.CurrentBuild, [string]$cv.UBR) -replace '\s+', ' '
} catch {}
$adm = $null
try {
  $gn = (New-Object Security.Principal.SecurityIdentifier 'S-1-5-32-544').Translate([Security.Principal.NTAccount]).Value.Split('\')[-1]
  $adm = @(([ADSI]"WinNT://$env:COMPUTERNAME/$gn,group").psbase.Invoke('Members') | ForEach-Object {
    $w = @(([string]([ADSI]$_).Path -replace '^WinNT://', '') -split '/')
    if ($w.Count -lt 2 -or $w[-2] -eq $env:COMPUTERNAME) { $w[-1] } else { $w[-2] + '\' + $w[-1] }
  } | Sort-Object -Unique)
} catch {}
Invoke-RmmCallback @{ action='report_inventory'; software=$sw; local_admins=$adm; encryption=$enc; os_build=$osb; hardware_health=@{ disks=$disks; battery_pct=$batPct; battery_health=$batH } }
Write-Output "Collected $($sw.Count) apps, encryption=$($enc.status), disks=$($disks.Count)."
"""

# Linux: the packages someone installed (apt-mark showmanual / apk world), not every library dependency.
_LINUX_INVENTORY_SH = r"""python3 - <<'PYINV' | _lannoc_cb -
import glob, json, os, shutil, subprocess, sys
def run(cmd):
    try: return subprocess.check_output(cmd, text=True, stderr=subprocess.DEVNULL)
    except Exception: return ""
sw = []
if shutil.which("dpkg-query"):
    manual = set(run(["apt-mark", "showmanual"]).split()) if shutil.which("apt-mark") else set()
    for ln in run(["dpkg-query", "-W", "-f=${Package}\t${Version}\t${db:Status-Abbrev}\t${Maintainer}\t${source:Package}\n"]).splitlines():
        p = ln.split("\t")
        if len(p) < 3 or not p[2].startswith("ii") or (manual and p[0] not in manual): continue
        sw.append({"name": p[0], "version": p[1], "publisher": (p[3] if len(p) > 3 else "").split("<")[0].strip(), "source": "dpkg", "uid": "dpkg:" + p[0], "source_package": p[4].strip() if len(p) > 4 else ""})
elif shutil.which("rpm"):
    user = set(run(["dnf", "repoquery", "--userinstalled", "--qf", "%{name}"]).split()) if shutil.which("dnf") else set()
    for ln in run(["rpm", "-qa", "--qf", "%{NAME}\t%{VERSION}-%{RELEASE}\t%{VENDOR}\t%{INSTALLTIME:date}\n"]).splitlines():
        p = ln.split("\t")
        if len(p) < 2 or (user and p[0] not in user) or p[0].startswith("gpg-pubkey"): continue
        sw.append({"name": p[0], "version": p[1], "publisher": p[2] if len(p) > 2 and p[2] != "(none)" else "", "installed": p[3] if len(p) > 3 else "", "source": "rpm", "uid": "rpm:" + p[0]})
elif shutil.which("apk"):
    world = set(open("/etc/apk/world").read().split()) if os.path.exists("/etc/apk/world") else set()
    for ln in run(["apk", "info", "-v"]).splitlines():
        m = ln.rsplit("-", 2)
        if len(m) == 3 and (not world or m[0] in world):
            sw.append({"name": m[0], "version": m[1] + "-" + m[2], "source": "apk", "uid": "apk:" + m[0]})
elif shutil.which("pacman"):
    for ln in run(["pacman", "-Qe"]).splitlines():
        p = ln.split()
        if len(p) >= 2:
            sw.append({"name": p[0], "version": p[1], "source": "pacman", "uid": "pacman:" + p[0]})
if shutil.which("flatpak"):
    for ln in run(["flatpak", "list", "--app", "--columns=application,version"]).splitlines():
        p = ln.split("\t")
        if p and p[0].strip():
            app = p[0].strip()
            sw.append({"name": app, "version": p[1].strip() if len(p) > 1 else "", "source": "flatpak", "uid": "flatpak:" + app})
if shutil.which("snap"):
    for ln in run(["snap", "list"]).splitlines()[1:]:
        p = ln.split()
        if len(p) >= 2:
            sw.append({"name": p[0], "version": p[1], "source": "snap", "uid": "snap:" + p[0]})
sw.sort(key=lambda x: x["name"].lower())
enc = {"status": "unencrypted", "method": "LUKS"}
if "crypto_LUKS" in run(["lsblk", "-o", "FSTYPE"]): enc["status"] = "encrypted"
bat_pct = None
for cap in glob.glob("/sys/class/power_supply/BAT*/capacity"):
    try: bat_pct = int(open(cap).read().strip()); break
    except Exception: pass
osb = ""
try:
    for ln in open("/etc/os-release"):
        if ln.startswith("PRETTY_NAME="): osb = ln.split("=", 1)[1].strip().strip(chr(34))
except Exception: pass
osb = (osb + " · kernel " + os.uname().release).strip(" ·")
disks = []
if shutil.which("smartctl"):
    try:
        sc = json.loads(run(["smartctl", "--scan-open", "-j"]) or "{}")
        for dev in (sc.get("devices") or [])[:12]:
            dname = dev.get("name") or ""
            if not dname: continue
            raw = run(["smartctl", "-j", "-H", "-A", "-i", dname])
            if not raw: continue
            info = json.loads(raw)
            passed = (info.get("smart_status") or {}).get("passed")
            health = "Healthy" if passed is True else ("Failed" if passed is False else "Unknown")
            nvme = info.get("nvme_smart_health_information_log") or {}
            wear = nvme.get("percentage_used")
            temp = (info.get("temperature") or {}).get("current") or nvme.get("temperature")
            poh = (info.get("power_on_time") or {}).get("hours") or nvme.get("power_on_hours")
            errs = nvme.get("media_errors")
            if wear is None:
                for a in ((info.get("ata_smart_attributes") or {}).get("table") or []):
                    aid = a.get("id")
                    if aid in (177, 231, 233) and isinstance(a.get("value"), int):
                        wear = max(0, min(100, 100 - int(a["value"])))
                    elif aid == 5 and isinstance((a.get("raw") or {}).get("value"), int):
                        errs = int(a["raw"]["value"])
            sz = (info.get("user_capacity") or {}).get("bytes")
            rot = info.get("rotation_rate")
            media = "HDD" if (isinstance(rot, int) and rot > 0) else ("SSD" if (rot == 0 or "nvme" in dname) else "")
            disks.append({
                "model": str(info.get("model_name") or dname)[:80],
                "serial": str(info.get("serial_number") or "")[:48],
                "health": health, "media": media,
                "bus": "NVMe" if "nvme" in dname else str((info.get("device") or {}).get("protocol") or "")[:16],
                "size_gb": round(float(sz) / (1024**3), 1) if sz else None,
                "wear_pct": wear, "temp_c": temp, "power_on_hours": poh, "read_errors": errs,
            })
    except Exception: pass
def admins():
    # root, and everyone a sudo rule names, with the members of the groups in those rules.
    import grp, pwd, re
    users = pwd.getpwall()
    found, groups, alias, text = set(u.pw_name for u in users if u.pw_uid == 0), set(), {}, ""
    for f in ["/etc/sudoers"] + sorted(x for x in glob.glob("/etc/sudoers.d/*") if "." not in os.path.basename(x) and not x.endswith("~")):
        try: text += open(f, errors="replace").read() + "\n"
        except OSError: pass
    if not text: groups = {"sudo", "wheel", "admin"}
    for ln in text.replace("\\\n", " ").splitlines():
        ln = re.sub(r"(^|\s)#(?!\d).*", "", ln).strip()
        m = re.match(r"User_Alias\s+(.*)", ln)
        if m:
            for part in m.group(1).split(":"):
                k, _, v = part.partition("=")
                alias[k.strip()] = [x.strip() for x in v.split(",")]
        elif "=" in ln and not re.match(r"(Defaults|\w+_Alias)\b", ln):
            who = re.match(r"((?:\\.|[^\s,\\])+(?:\s*,\s*(?:\\.|[^\s,\\])+)*)\s", ln)
            for w in (re.split(r"\s*,\s*", who.group(1)) if who else []):
                for x in alias.get(w, [w]):
                    x = re.sub(r"\\(.)", r"\1", x)
                    if x.startswith("%"): groups.add(x[1:])
                    elif x and not x.startswith("!"): found.add(x)
    for g in groups:
        try: e = grp.getgrnam(g)
        except KeyError:
            if text: found.add("%" + g)
            continue
        found.update(e.gr_mem)
        found.update(u.pw_name for u in users if u.pw_gid == e.gr_gid)
    return sorted(found)
try: adm = admins()
except Exception: adm = None
print(json.dumps({"action": "report_inventory", "local_admins": adm, "software": sw[:1500], "encryption": enc, "os_build": osb, "hardware_health": {"disks": disks, "battery_pct": bat_pct, "battery_health": "ok" if bat_pct is not None else ""}}))
sys.stderr.write("Collected %d packages, encryption=%s.\n" % (len(sw), enc["status"]))
PYINV
"""

# macOS without python: apps in /Applications (+ subfolders), Homebrew formulae and casks, FileVault, battery.
_MACOS_INVENTORY_SH = _MAC_CFG_SH + r"""jesc() { printf '%s' "$1" | sed -e 's/\\/\\\\/g' -e 's/"/\\"/g' | tr -d '\000-\037'; }
ITEMS=""; N=0
add() { [ -n "$ITEMS" ] && ITEMS="$ITEMS,"; ITEMS="$ITEMS{\"name\":\"$(jesc "$1")\",\"version\":\"$(jesc "$2")\",\"publisher\":\"$(jesc "$3")\",\"source\":\"$4\",\"uid\":\"$(jesc "$5")\"}"; N=$((N+1)); }
for app in /Applications/*.app /Applications/*/*.app; do
  [ -d "$app" ] || continue
  case "$app" in */Contents/*) continue ;; esac
  PL="$app/Contents/Info.plist"
  NAME="$(plutil -extract CFBundleName raw -o - "$PL" 2>/dev/null)"; [ -n "$NAME" ] || NAME="$(basename "$app" .app)"
  VER="$(plutil -extract CFBundleShortVersionString raw -o - "$PL" 2>/dev/null)"
  BID="$(plutil -extract CFBundleIdentifier raw -o - "$PL" 2>/dev/null)"
  PUB=""; case "$BID" in com.apple.*) PUB="Apple" ;; esac
  add "$NAME" "$VER" "$PUB" app "app:$app"
done
BREW=""; for b in /opt/homebrew/bin/brew /usr/local/bin/brew; do [ -x "$b" ] && BREW="$b" && break; done
if [ -n "$BREW" ]; then
  OWNER="$(stat -f %Su "$(dirname "$BREW")" 2>/dev/null)"
  if [ "$(id -u)" = 0 ] && [ -n "$OWNER" ] && [ "$OWNER" != root ]; then RUN="sudo -u $OWNER -H"; else RUN=""; fi
  L="$($RUN "$BREW" list --formula --installed-on-request --versions 2>/dev/null)" || L="$($RUN "$BREW" list --formula --versions 2>/dev/null)"
  while read -r P V _; do [ -n "$P" ] && add "$P" "$V" "Homebrew" brew "brew:$P"; done <<EOF_F
$L
EOF_F
  L="$($RUN "$BREW" list --cask --versions 2>/dev/null)"
  while read -r P V _; do [ -n "$P" ] && add "$P" "$V" "Homebrew cask" cask "cask:$P"; done <<EOF_C
$L
EOF_C
fi
FV="$(fdesetup status 2>/dev/null | head -n 1)"
case "$FV" in *"is On"*) ENC=encrypted ;; *"is Off"*) ENC=unencrypted ;; *) ENC=unknown ;; esac
BAT="$(pmset -g batt 2>/dev/null | grep -Eo '[0-9]+%' | head -n 1 | tr -d '%')"
[ -n "$BAT" ] || BAT=null
# yn <text> <pattern that means yes> <pattern that means no>: anything else is not known.
yn() { if printf '%s' "$1" | grep -Eq "$2"; then echo true; elif printf '%s' "$1" | grep -Eq "$3"; then echo false; else echo null; fi; }
SIP="$(yn "$(csrutil status 2>/dev/null | head -n 1)" 'status: enabled' 'status: disabled')"
GK="$(yn "$(spctl --status 2>&1)" 'assessments enabled' 'assessments disabled')"
FW="$(yn "$(/usr/libexec/ApplicationFirewall/socketfilterfw --getglobalstate 2>/dev/null)" 'State = [12]|is enabled' 'State = 0|is disabled')"
MDMS="$(profiles status -type enrollment 2>/dev/null)"
MDM="$(yn "$MDMS" 'MDM enrollment: Yes' 'MDM enrollment: No')"
MDMV="$(printf '%s\n' "$MDMS" | sed -n 's#^MDM server: *https*://\([^/:]*\).*#\1#p' | head -n 1 | tr -cd 'A-Za-z0-9.-')"
OSB="$(sw_vers -productName 2>/dev/null) $(sw_vers -productVersion 2>/dev/null) ($(sw_vers -buildVersion 2>/dev/null))"
OSB="$(printf '%s' "$OSB" | tr -cd 'A-Za-z0-9 .()_-')"
ADM=""; for u in $(dscl . -read /Groups/admin GroupMembership 2>/dev/null | sed 's/^GroupMembership://'); do ADM="${ADM:+$ADM,}\"$(jesc "$u")\""; done
if [ -n "$ADM" ]; then ADM="[$ADM]"; else ADM=null; fi
if [ -n "$SERVER" ] && [ -n "$TOKEN" ]; then
  printf '{"action":"report_inventory","local_admins":%s,"software":[%s],"encryption":{"status":"%s","method":"FileVault"},"os_build":"%s","hardware_health":{"disks":[],"battery_pct":%s,"battery_health":""},"posture":{"sip_enabled":%s,"gatekeeper_enabled":%s,"firewall_enabled":%s,"mdm_enrolled":%s,"mdm_vendor":"%s"}}' "$ADM" "$ITEMS" "$ENC" "$OSB" "$BAT" "$SIP" "$GK" "$FW" "$MDM" "$MDMV" \
    | curl -fsS -m 30 $CURLPIN -X POST -H "Content-Type: application/json" -H "Authorization: Bearer $TOKEN" --data-binary @- "$SERVER/api/v56/rmm-agent/script-callback" >/dev/null || { echo "Could not report the inventory to LAN NOC" >&2; exit 1; }
fi
echo "Collected $N apps, FileVault=$ENC, SIP=$SIP, Gatekeeper=$GK, firewall=$FW, MDM=$MDM."
"""

# The lines of _WIN_INVENTORY_PS that read the BitLocker recovery key.
_WIN_RECOVERY_KEY_PS = r"""  $kp = $bl.KeyProtector | Where-Object { $_.KeyProtectorType -eq 'RecoveryPassword' } | Select-Object -First 1
  if ($kp) { $enc.recovery_key = [string]$kp.RecoveryPassword }
"""


def _inventory_command(kind: str, escrow_recovery_key: bool = True) -> tuple[str, str, str, bool]:
    """(shell, script, name, inject_sdk) of the software / disk health / encryption inventory for this OS."""
    if kind == "windows":
        scr = _WIN_INVENTORY_PS
        if not escrow_recovery_key:
            scr = scr.replace(_WIN_RECOVERY_KEY_PS, "")
            if "RecoveryPassword" in scr:
                raise RuntimeError("_WIN_RECOVERY_KEY_PS no longer matches _WIN_INVENTORY_PS: the scan would collect the recovery key")
        return "powershell", scr, "Collect Software, S.M.A.R.T. & BitLocker", True
    if kind == "macos":
        return "bash", _MACOS_INVENTORY_SH, "Collect Apps & FileVault", False
    return "bash", _LINUX_INVENTORY_SH, "Collect Software, S.M.A.R.T. & LUKS", True


REPORT_KINDS = ("inventory", "updates")


def builtin_report_script(kind: str, what: str, escrow_recovery_key: bool = False) -> tuple[str, str, int, str]:
    """(shell, full script, timeout_sec, name) of a scan, SDK preamble included, ready to run as is.

    The agents ship these exact texts (agent-rust/scripts/, the Python agent's _BUILTIN_SCRIPTS) and run
    them when the server asks for a report, also in read-only mode: the server only names the scan, it
    never sends the code. Without remote exec the BitLocker recovery key is not collected."""
    if what == "inventory":
        sh, scr, name, inject = _inventory_command(kind, escrow_recovery_key)
        to = 180
    elif what == "updates":
        sh, scr, to, inject = _update_scan_command(kind)
        name = "Scan Available Updates"
    else:
        raise ValueError(what)
    return sh, (build_script_preamble(sh) + scr) if inject else scr, to, name


def builtin_script_files() -> dict[str, str]:
    """Agent-side copies of the built-in scans: file name -> content (see packaging/gen_agent_scripts.py)."""
    out = {}
    for kind, ext in (("windows", "ps1"), ("linux", "sh"), ("macos", "sh")):
        for what in REPORT_KINDS:
            out[f"{kind}-{what}.{ext}"] = builtin_report_script(kind, what)[1]
    return out


def request_agent_report(data_dir: Path, agent_id: str, what: list[str] | None = None, actor: str = "admin") -> dict[str, Any]:
    """Ask an agent to run its built-in inventory / update scans now (works in read-only mode)."""
    kinds = [w for w in (what or list(REPORT_KINDS)) if w in REPORT_KINDS]
    if not kinds:
        return {"ok": False, "error": "Nothing to report"}
    with _STATE_LOCK:
        st = _load_state(data_dir)
        ag = st.get("agents", {}).get(agent_id)
        if not ag or ag.get("revoked"):
            return {"ok": False, "error_key": "commonErrAgentNotFound", "error": "Unknown or revoked agent"}
        if "report-now" not in (ag.get("features") or []):
            return {"ok": False, "error_key": "rmmInvErrAgentOld", "error": "This agent is too old to report on request. Update the agent first."}
        ag["report_now"] = sorted(set(ag.get("report_now") or []) | set(kinds))
        ag["warranty_auto_checked"] = ""
        _save_state(data_dir, st)
        _append_audit(data_dir, {"action": "report_requested", "agent_id": agent_id, "hostname": ag.get("hostname", ""), "what": kinds, "actor": actor})
    wake_agent(agent_id)
    return {"ok": True, "requested": kinds}


def collect_agent_inventory_and_health(data_dir: Path, agent_id: str, actor: str = "admin", escrow_recovery_key: bool = True, script_name: str = "") -> dict[str, Any]:
    with _STATE_LOCK:
        st = _load_state(data_dir)
        ag = st.get("agents", {}).get(agent_id)
        if not ag or ag.get("revoked"):
            return {"ok": False, "error_key": "commonErrAgentNotFound", "error": "Unknown or revoked agent"}
        kind = os_kind(ag.get("os"))
    sh, scr, name, inject = _inventory_command(kind, escrow_recovery_key)
    return dispatch_signed_command(data_dir, agent_id, scr, shell=sh, script_name=script_name or name, timeout_sec=180, actor=actor, inject_sdk=inject)


def _sh_quote(v: str) -> str:
    return "'" + str(v).replace("'", "'\"'\"'") + "'"


def build_app_uninstall_script(kind: str, uid: str, name: str) -> tuple[str, str] | None:
    """(shell, script) that removes one installed app, built only from the uid the endpoint itself reported."""
    from z9_rmm_package_tools import _SAFE_INSTALL_PKG_RE, brew_as_owner_sh, WINGET_RESOLVE_PS
    if not _SW_UID_RE.match(uid or ""):
        return None
    src, _, ref = uid.partition(":")
    if kind == "windows" and src in ("reg64", "reg32"):
        base = "HKLM:\\Software\\Microsoft\\Windows\\CurrentVersion\\Uninstall\\" if src == "reg64" else "HKLM:\\Software\\WOW6432Node\\Microsoft\\Windows\\CurrentVersion\\Uninstall\\"
        if "\\" in ref:
            return None
        scr = (
            f"$k = {ps_literal(base + ref)}\n"
            "$p = Get-ItemProperty -LiteralPath $k -EA SilentlyContinue\n"
            "if (-not $p) { Write-Output 'Already removed.'; exit 0 }\n"
            "$u = [string]$p.UninstallString; $q = [string]$p.QuietUninstallString\n"
            "function Done([int]$c) { if ($c -eq 3010 -or $c -eq 1641) { Write-Output 'Removed; a restart finishes it.'; exit 0 }; if ($c -eq 0) { Write-Output 'Removed.' }; exit $c }\n"
            # Windows Installer: msiexec /x {product code}, silent.
            "if ($u -match '(?i)msiexec' -and $u -match '(\\{[0-9A-Fa-f-]{36}\\})') { $pr = Start-Process msiexec.exe -ArgumentList ('/x ' + $Matches[1] + ' /qn /norestart') -Wait -PassThru -WindowStyle Hidden; Done $pr.ExitCode }\n"
            "if ($q) { $pr = Start-Process cmd.exe -ArgumentList ('/c \"' + $q + '\"') -Wait -PassThru -WindowStyle Hidden; Done $pr.ExitCode }\n"
            # Inno Setup (unins000.exe) and NSIS (/S) uninstallers have well-known silent switches.
            "if ($u -match '(?i)unins\\d{3}\\.exe') { $pr = Start-Process cmd.exe -ArgumentList ('/c \"' + $u + ' /VERYSILENT /SUPPRESSMSGBOXES /NORESTART\"') -Wait -PassThru -WindowStyle Hidden; Done $pr.ExitCode }\n"
            "if ($p.NSIS -or $u -match '(?i)uninst(all)?\\.exe\"?$') { $pr = Start-Process cmd.exe -ArgumentList ('/c \"' + $u + ' /S\"') -Wait -PassThru -WindowStyle Hidden; Done $pr.ExitCode }\n"
            + WINGET_RESOLVE_PS + "\n"
            f"if ($wg) {{ & $wg uninstall --name {ps_literal(name)} --exact --silent --accept-source-agreements --disable-interactivity; if ($LASTEXITCODE -eq 0) {{ Write-Output 'Removed with winget.'; exit 0 }} }}\n"
            "[Console]::Error.WriteLine('NO_SILENT_UNINSTALL: this app has no silent uninstaller. Remove it over Remote Desktop.')\n"
            "exit 1\n"
        )
        return "powershell", scr
    if kind == "linux" and src in ("dpkg", "rpm", "apk", "pacman", "flatpak", "snap"):
        if not _SAFE_INSTALL_PKG_RE.match(ref):
            return None
        q = _sh_quote(ref)
        cmd = {
            "dpkg": f"DEBIAN_FRONTEND=noninteractive apt-get remove -y {q}",
            "rpm": f"if command -v dnf >/dev/null 2>&1; then dnf remove -y {q}; elif command -v zypper >/dev/null 2>&1; then zypper --non-interactive rm {q}; else yum remove -y {q}; fi",
            "apk": f"apk del {q}",
            "pacman": f"pacman -Rns --noconfirm {q}",
            "flatpak": f"flatpak uninstall -y {q}",
            "snap": f"snap remove {q}",
        }[src]
        return "bash", f"set -e\n{cmd}\necho Removed."
    if kind == "macos":
        if src in ("brew", "cask"):
            if not _SAFE_INSTALL_PKG_RE.match(ref):
                return None
            return "bash", brew_as_owner_sh(("uninstall --cask " if src == "cask" else "uninstall ") + _sh_quote(ref)) + "\necho Removed."
        if src == "app":
            # Only an app bundle directly in /Applications or one folder below it.
            if not re.fullmatch(r"/Applications/(?:[^/\x00-\x1f]+/)?[^/\x00-\x1f]+\.app", ref) or "/.." in ref:
                return None
            q = _sh_quote(ref)
            return "bash", (
                f"APP={q}\n"
                "[ -d \"$APP\" ] || { echo 'Already removed.'; exit 0; }\n"
                "BID=\"$(plutil -extract CFBundleIdentifier raw -o - \"$APP/Contents/Info.plist\" 2>/dev/null)\"\n"
                "case \"$BID\" in com.apple.*) echo 'NO_SILENT_UNINSTALL: apps that come with macOS cannot be removed.' >&2; exit 1 ;; esac\n"
                # The app itself says what its ID is, and this runs as root: anything but an ID would be a command.
                "case \"$BID\" in ''|*[!A-Za-z0-9._-]*) ;; *) osascript -e \"tell application id \\\"$BID\\\" to quit\" >/dev/null 2>&1 || true ;; esac\n"
                "rm -rf \"$APP\" && echo Removed."
            )
    return None


def uninstall_agent_app(data_dir: Path, agent_id: str, uid: str, actor: str = "admin", group_id: str = "ugrp_admins") -> dict[str, Any]:
    ok_p, err_p = check_rmm_permission(data_dir, group_id, "rmm_scripting")
    if not ok_p:
        return rmm_permission_error(err_p)
    with _STATE_LOCK:
        st = _load_state(data_dir)
        ag = st.get("agents", {}).get(agent_id)
        if not ag or ag.get("revoked"):
            return {"ok": False, "error_key": "commonErrAgentNotFound", "error": "Unknown or revoked agent"}
        if not (ag.get("capabilities") or {}).get("remote_exec"):
            return {"ok": False, "error_key": "commonErrRemoteExecDisabled", "error": "Agent is in read_only_telemetry mode. Enable Remote Exec opt-in for this agent first."}
        inv = ag.get("inventory") or {}
        app = next((x for x in (inv.get("software") or []) if x.get("uid") == uid), None)
        if not app:
            return {"ok": False, "error_key": "commonErrGone", "error": "This app is not in the endpoint's last inventory scan. Scan again first."}
        if not app.get("uninstallable") or not _clean_software_list([app])[0]["uninstallable"]:  # re-check: older scans predate newer rules
            return {"ok": False, "error_key": "rmmErrAppNotRemovable", "error": "This app has no uninstaller."}
        kind = os_kind(ag.get("os"))
        name = str(app.get("name") or uid)
    built = build_app_uninstall_script(kind, uid, name)
    if not built:
        return {"ok": False, "error_key": "rmmErrAppNotRemovable", "error": "This app cannot be removed from Z9 Control Center."}
    shell, script = built
    res = dispatch_signed_command(data_dir, agent_id, script, shell=shell, script_name=f"[Apps] Uninstall {name}"[:100],
                                  timeout_sec=900, actor=actor, inject_sdk=False)
    if not res.get("ok"):
        return res
    cmd_id = str(res.get("cmd_id") or (res.get("command") or {}).get("cmd_id") or "")
    with _STATE_LOCK:
        st = _load_state(data_dir)
        ag = st.get("agents", {}).get(agent_id)
        if ag is not None:
            inv = ag.setdefault("inventory", {})
            pend = inv.setdefault("uninstalling", {})
            pend[cmd_id] = {"uid": uid, "name": name, "at": _now_iso()}
            inv.setdefault("uninstall_errors", {}).pop(uid, None)
            _save_state(data_dir, st)
    _append_audit(data_dir, {"action": "app_uninstall_queued", "agent_id": agent_id, "app": name, "uid": uid, "actor": actor, "cmd_id": cmd_id})
    return {"ok": True, "cmd_id": cmd_id}


def _app_uninstall_finished(data_dir: Path, agent_id: str, cmd_id: str, exit_code: int, output: str) -> None:
    with _STATE_LOCK:
        st = _load_state(data_dir)
        ag = st.get("agents", {}).get(agent_id)
        inv = (ag or {}).get("inventory") or {}
        pend = inv.get("uninstalling") or {}
        job = pend.pop(cmd_id, None)
        if not job:
            return
        if exit_code == 0:
            inv["software"] = [x for x in (inv.get("software") or []) if x.get("uid") != job.get("uid")]
        else:
            msg = str(output or "").strip().splitlines()
            inv.setdefault("uninstall_errors", {})[job.get("uid")] = (msg[-1] if msg else f"exit code {exit_code}")[:300]
        _save_state(data_dir, st)


def reveal_escrow_recovery_key(data_dir: Path, agent_id: str, actor: str = "admin") -> dict[str, Any]:
    with _STATE_LOCK:
        st = _load_state(data_dir)
        ag = st.get("agents", {}).get(agent_id)
        if not ag:
            return {"ok": False, "error_key": "commonErrAgentNotFound", "error": "Agent not found"}
        raw_key = str(ag.get("escrow_recovery_key") or "")
        if not raw_key:
            return {"ok": False, "error_key": "rmmInvErrNoEscrow", "error": "No recovery key escrowed for this endpoint."}
        from z9_secret_box import decrypt_text
        key = decrypt_text(data_dir, raw_key, purpose="bitlocker-recovery-v1")
        if not key:
            return {"ok": False, "error_key": "rmmInvErrNoEscrow", "error": "No recovery key escrowed for this endpoint."}
    _append_audit(data_dir, {"action": "escrow_recovery_key_revealed", "agent_id": agent_id, "hostname": ag.get("hostname", ""), "actor": actor})
    return {"ok": True, "recovery_key": key}
