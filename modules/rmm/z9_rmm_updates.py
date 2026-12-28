"""Updates of the operating system and its packages on an endpoint: looking for them, installing them and leaving out the blocked ones."""
from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from z9_rmm_command_queue import dispatch_signed_command, UPDATE_INSTALL_TIMEOUT_SEC
from z9_rmm_script_sdk import _MAC_CFG_SH
from z9_rmm_store import _append_audit, _load_state, _save_state, _STATE_LOCK, os_kind


_SAFE_PKG_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._+:~-]{0,127}$")


def _normalize_available_updates(raw_list: Any) -> list[dict[str, Any]]:
    if not isinstance(raw_list, list):
        return []
    seen: set[str] = set()
    out: list[dict[str, Any]] = []
    for item in raw_list[:250]:
        if not isinstance(item, dict):
            continue
        uid = str(item.get("id") or item.get("kb") or item.get("name") or "").strip()[:128]
        if not uid or uid in seen:
            continue
        seen.add(uid)
        sev = str(item.get("severity") or "recommended").strip().lower()[:24]
        if sev not in ("security", "critical", "important", "recommended", "optional", "moderate", "low"):
            sev = "recommended"
        out.append({
            "id": uid,
            "name": str(item.get("name") or uid).strip()[:200],
            "current_version": str(item.get("current_version") or "").strip()[:64],
            "available_version": str(item.get("available_version") or "").strip()[:64],
            "severity": sev,
            "source": str(item.get("source") or "os").strip().lower()[:32],
            "kb": str(item.get("kb") or "").strip()[:32],
        })
    return out


def set_agent_blocked_update(
    data_dir: Path,
    agent_id: str,
    update_id: str,
    blocked: bool = True,
    actor: str = "admin",
) -> dict[str, Any]:
    uid = str(update_id or "").strip()[:128]
    if not uid:
        return {"ok": False, "error": "update_id is required"}
    with _STATE_LOCK:
        st = _load_state(data_dir)
        ag = st.get("agents", {}).get(agent_id)
        if not ag:
            return {"ok": False, "error_key": "commonErrAgentNotFound", "error": "Agent not found"}
        cur = set(ag.get("blocked_updates") or [])
        if blocked:
            cur.add(uid)
        else:
            cur.discard(uid)
        ag["blocked_updates"] = sorted(cur)[:250]
        tel = ag.setdefault("telemetry", {})
        avail = tel.get("available_updates") or []
        if avail:
            tel["pending_updates"] = sum(1 for u in avail if u.get("id") not in cur)
            tel["security_updates"] = sum(
                1 for u in avail
                if u.get("id") not in cur and u.get("severity") in ("security", "critical")
            )
        _save_state(data_dir, st)
        _append_audit(data_dir, {
            "actor": actor,
            "action": "agent_update_blocked" if blocked else "agent_update_unblocked",
            "agent_id": agent_id,
            "hostname": ag.get("hostname", ""),
            "update_id": uid,
        })
        return {"ok": True, "agent_id": agent_id, "blocked_updates": ag["blocked_updates"]}


_LINUX_SCAN_UPDATES_SCRIPT = r"""python3 - <<'PYSCAN' | _lannoc_cb -
import json, re, shutil, subprocess, sys
updates = []
if shutil.which("apt"):
    subprocess.run(["apt-get", "update", "-qq"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=90)
    out = subprocess.check_output(["apt", "list", "--upgradable"], text=True, stderr=subprocess.DEVNULL, timeout=60)
    for line in out.splitlines():
        if "/" not in line or line.startswith("Listing"):
            continue
        m = re.match(r"^([^/\s]+)/(\S+)\s+(\S+)\s+\S+\s+\[upgradable from:\s*([^\]]+)\]", line)
        if m:
            pkg, repo, avail_v, cur_v = m.groups()
            sev = "security" if "security" in repo.lower() else "recommended"
            updates.append({"id": pkg, "name": pkg, "current_version": cur_v, "available_version": avail_v, "severity": sev, "source": "apt"})
elif shutil.which("dnf") or shutil.which("yum"):
    pm = "dnf" if shutil.which("dnf") else "yum"
    p = subprocess.run([pm, "-q", "check-update"], text=True, capture_output=True, timeout=90)
    for line in (p.stdout or "").splitlines():
        parts = line.split()
        if len(parts) >= 3 and "." in parts[0] and not parts[0].startswith(("Obsoleting", "Security")):
            pkg = parts[0].rsplit(".", 1)[0]
            updates.append({"id": pkg, "name": pkg, "current_version": "", "available_version": parts[1], "severity": "recommended", "source": pm})
elif shutil.which("apk"):
    subprocess.run(["apk", "update"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=60)
    out = subprocess.check_output(["apk", "list", "-u"], text=True, stderr=subprocess.DEVNULL, timeout=60)
    for line in out.splitlines():
        parts = line.split()
        if parts:
            pkg = re.sub(r"-[0-9].*$", "", parts[0])
            updates.append({"id": pkg, "name": parts[0], "current_version": "", "available_version": parts[0], "severity": "recommended", "source": "apk"})
elif shutil.which("zypper"):
    out = subprocess.check_output(["zypper", "--non-interactive", "list-updates"], text=True, stderr=subprocess.DEVNULL, timeout=90)
    for line in out.splitlines():
        cols = [c.strip() for c in line.split("|")]
        if len(cols) >= 5 and cols[0] == "v":
            updates.append({"id": cols[2], "name": cols[2], "current_version": cols[3], "available_version": cols[4], "severity": "recommended", "source": "zypper"})
elif shutil.which("pacman"):
    cmd = ["checkupdates"] if shutil.which("checkupdates") else ["pacman", "-Qu"]
    p = subprocess.run(cmd, text=True, capture_output=True, timeout=60)
    for line in (p.stdout or "").splitlines():
        parts = line.split()
        if len(parts) >= 4 and parts[2] == "->":
            updates.append({"id": parts[0], "name": parts[0], "current_version": parts[1], "available_version": parts[3], "severity": "recommended", "source": "pacman"})
if shutil.which("flatpak"):
    p = subprocess.run(["flatpak", "remote-ls", "--updates", "--columns=application,version"], text=True, capture_output=True, timeout=60)
    for line in (p.stdout or "").splitlines():
        cols = line.split("\t")
        if cols and cols[0].strip():
            app = cols[0].strip()
            updates.append({"id": "flatpak:" + app, "name": app, "current_version": "", "available_version": cols[1].strip() if len(cols) > 1 else "", "severity": "recommended", "source": "flatpak"})
if shutil.which("snap"):
    p = subprocess.run(["snap", "refresh", "--list"], text=True, capture_output=True, timeout=60)
    for line in (p.stdout or "").splitlines()[1:]:
        cols = line.split()
        if len(cols) >= 2:
            updates.append({"id": "snap:" + cols[0], "name": cols[0], "current_version": "", "available_version": cols[1], "severity": "recommended", "source": "snap"})
print(json.dumps({"action": "report_updates", "updates": updates[:250]}))
sys.stderr.write(f"Found {len(updates)} available update(s).\n")
PYSCAN
"""

# macOS: Apple updates via softwareupdate, Homebrew formulae/casks via brew (run as the Homebrew owner).
# No python3 needed: the agent config is read with plutil and the report is posted with curl.
_MACOS_SCAN_UPDATES_SCRIPT = _MAC_CFG_SH + r"""jesc() { printf '%s' "$1" | sed -e 's/\\/\\\\/g' -e 's/"/\\"/g' | tr -d '\000-\037'; }
ITEMS=""
add() { [ -n "$ITEMS" ] && ITEMS="$ITEMS,"; ITEMS="$ITEMS{\"id\":\"$(jesc "$1")\",\"name\":\"$(jesc "$2")\",\"current_version\":\"$(jesc "$3")\",\"available_version\":\"$(jesc "$4")\",\"severity\":\"$5\",\"source\":\"$6\"}"; }
SU="$(softwareupdate -l 2>&1)"
LABEL=""
while IFS= read -r line; do
  case "$line" in
    *"* Label: "*) LABEL="${line#*Label: }" ;;
    *"Title: "*)
      if [ -n "$LABEL" ]; then
        TITLE="$(printf '%s' "$line" | sed -E 's/^[[:space:]]*Title: ([^,]*).*/\1/')"
        VER="$(printf '%s' "$line" | sed -nE 's/.*Version: ([^,]*).*/\1/p')"
        case "$line" in *"Recommended: YES"*) SEV=recommended ;; *) SEV=optional ;; esac
        case "$TITLE" in *Security*|*XProtect*|*"Background Task"*) SEV=security ;; esac
        add "$LABEL" "$TITLE" "" "$VER" "$SEV" "softwareupdate"
        LABEL=""
      fi ;;
  esac
done <<EOF_SU
$SU
EOF_SU
BREW=""; for b in /opt/homebrew/bin/brew /usr/local/bin/brew; do [ -x "$b" ] && BREW="$b" && break; done
if [ -n "$BREW" ]; then
  OWNER="$(stat -f %Su "$(dirname "$BREW")" 2>/dev/null)"
  if [ "$(id -u)" = 0 ] && [ -n "$OWNER" ] && [ "$OWNER" != root ]; then RUN="sudo -u $OWNER -H"; else RUN=""; fi
  OUTDATED="$($RUN "$BREW" outdated --verbose 2>/dev/null)"
  while IFS= read -r line; do
    # "name (1.2.3) < 1.2.4"  or  "name (1.0, 1.1) != 2.0"
    PKG="${line%% *}"; CUR="$(printf '%s' "$line" | sed -nE 's/^[^ ]+ \(([^)]*)\).*/\1/p')"; NEW="${line##* }"
    [ -n "$PKG" ] && add "$PKG" "$PKG" "$CUR" "$NEW" "recommended" "brew"
  done <<EOF_BREW
$OUTDATED
EOF_BREW
fi
N="$(printf '%s' "$ITEMS" | grep -o '"id":' | wc -l | tr -d ' ')"
if [ -n "$SERVER" ] && [ -n "$TOKEN" ]; then
  printf '{"action":"report_updates","updates":[%s]}' "$ITEMS" | curl -fsS -m 20 $CURLPIN -X POST -H "Content-Type: application/json" -H "Authorization: Bearer $TOKEN" --data-binary @- "$SERVER/api/v56/rmm-agent/script-callback" >/dev/null || echo "Could not report updates to LAN NOC"
fi
echo "Found $N available update(s)."
"""

# softwareupdate labels contain spaces and brackets ("macOS Sonoma 14.6-23G80").
_SAFE_MAC_UPDATE_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9 ._+:~()@/-]{0,127}$")

_WINDOWS_SCAN_UPDATES_SCRIPT = r"""$updates = @()
try {
  $sess = New-Object -ComObject Microsoft.Update.Session
  $searcher = $sess.CreateUpdateSearcher()
  $searcher.Online = $true
  $job = $searcher.BeginSearch("IsInstalled=0 and Type='Software' and IsHidden=0", $null, $null)
  $sw = [System.Diagnostics.Stopwatch]::StartNew()
  while (-not $job.IsCompleted -and $sw.Elapsed.TotalSeconds -lt 75) { Start-Sleep -Milliseconds 500 }
  if ($job.IsCompleted) {
    $res = $searcher.EndSearch($job)
  } else {
    try { $job.RequestAbort() } catch {}
    Write-Output "Online WUA search >75s; falling back to local Windows Update cache."
    $searcher.Online = $false
    $res = $searcher.Search("IsInstalled=0 and Type='Software' and IsHidden=0")
  }
  foreach ($u in $res.Updates) {
    $kb = if ($u.KBArticleIDs.Count -gt 0) { "KB" + $u.KBArticleIDs.Item(0) } else { $u.Identity.UpdateID }
    $sev = if ($u.MsrcSeverity) { $u.MsrcSeverity.ToLower() } elseif ($u.Title -match 'Security|Defender') { 'security' } else { 'recommended' }
    $updates += @{ id = $kb; name = [string]$u.Title; current_version = ""; available_version = $kb; severity = $sev; source = "windows_update"; kb = $kb }
  }
} catch { Write-Output "WUA scan note: $($_.Exception.Message)" }
$wg = (Get-Command winget -ErrorAction SilentlyContinue).Source
if (-not $wg) { $wg = (Get-ChildItem 'C:\Program Files\WindowsApps\Microsoft.DesktopAppInstaller_*\winget.exe' -ErrorAction SilentlyContinue | Sort-Object FullName | Select-Object -Last 1).FullName }
if ($wg) {
  try {
    $psi = New-Object System.Diagnostics.ProcessStartInfo
    $psi.FileName = $wg
    $psi.Arguments = "upgrade --source winget --accept-source-agreements --disable-interactivity"
    $psi.RedirectStandardOutput = $true
    $psi.RedirectStandardError = $true
    $psi.UseShellExecute = $false
    $psi.CreateNoWindow = $true
    $proc = [System.Diagnostics.Process]::Start($psi)
    if ($proc.WaitForExit(20000)) {
      $wgOut = $proc.StandardOutput.ReadToEnd() -split "`r?`n"
      foreach ($ln in $wgOut) {
        if ($ln -match '^\S.+\s{2,}([A-Za-z0-9._-]+(?:\.[A-Za-z0-9._-]+)+)\s+(\S+)\s+(\S+)\s+winget\s*$') {
          $updates += @{ id = $Matches[1]; name = $Matches[1]; current_version = $Matches[2]; available_version = $Matches[3]; severity = "recommended"; source = "winget"; kb = "" }
        }
      }
    } else {
      try { $proc.Kill() } catch {}
      Write-Output "winget upgrade check timed out after 20s (skipped)."
    }
  } catch {}
}
Invoke-RmmCallback @{ action = "report_updates"; updates = $updates }
Write-Output ("Found " + $updates.Count + " available update(s).")
"""


def scan_agent_updates(data_dir: Path, agent_id: str, actor: str = "admin") -> dict[str, Any]:
    with _STATE_LOCK:
        st = _load_state(data_dir)
        ag = st.get("agents", {}).get(agent_id)
        if not ag or ag.get("revoked"):
            return {"ok": False, "error_key": "commonErrAgentNotFound", "error": "Unknown or revoked agent"}
        os_name = str(ag.get("os") or "linux").lower()
    sh, scr, to, inject = _update_scan_command(os_kind(os_name))
    return dispatch_signed_command(data_dir, agent_id, scr, shell=sh, script_name="Scan Available Updates",
                                   timeout_sec=to, actor=actor, inject_sdk=inject)


def _all_blocked() -> dict[str, Any]:
    return {"ok": False, "error_key": "epPatchErrAllBlocked", "error": "All of these updates are blocked on this endpoint."}


def install_agent_updates(
    data_dir: Path,
    agent_id: str,
    update_ids: list[str] | None = None,
    install_all_unblocked: bool = False,
    actor: str = "admin",
) -> dict[str, Any]:
    from z9_rmm_package_tools import brew_as_owner_sh, WINGET_RESOLVE_PS
    with _STATE_LOCK:
        st = _load_state(data_dir)
        ag = st.get("agents", {}).get(agent_id)
        if not ag or ag.get("revoked"):
            return {"ok": False, "error_key": "commonErrAgentNotFound", "error": "Unknown or revoked agent"}
        os_name = str(ag.get("os") or "linux").lower()
        blocked = set(ag.get("blocked_updates") or [])
        avail_map = {str(u.get("id") or ""): u for u in ((ag.get("telemetry") or {}).get("available_updates") or []) if isinstance(u, dict)}

    if install_all_unblocked:
        selected = [uid for uid in avail_map.keys() if uid not in blocked]
        if avail_map and not selected:
            return _all_blocked()
    else:
        raw_ids = [str(x or "").strip() for x in (update_ids or []) if str(x or "").strip()]
        selected = [uid for uid in raw_ids if uid not in blocked]
        if raw_ids and not selected:
            return _all_blocked()

    if not selected and not install_all_unblocked:
        return {"ok": False, "error": "Select at least one update to install."}

    is_mac = os_kind(os_name) == "macos"
    id_re = _SAFE_MAC_UPDATE_RE if is_mac else _SAFE_PKG_RE
    for uid in selected:
        if not id_re.fullmatch(uid):
            return {"ok": False, "error": f"Invalid update identifier '{uid}'"}
    for buid in list(blocked):
        if buid and not id_re.fullmatch(buid):
            blocked.discard(buid)

    if is_mac:
        if install_all_unblocked and not selected:
            return {"ok": False, "error_key": "epPatchErrScanFirst", "error": "Scan for updates first: there is no update list for this endpoint yet."}
        def _q(x: str) -> str:
            return "'" + x.replace("'", "'\\''") + "'"
        apple = [u for u in selected if avail_map.get(u, {}).get("source") != "brew"]
        brew = [u for u in selected if avail_map.get(u, {}).get("source") == "brew"]
        lines = ["rc=0"]
        for u in apple:
            # --agree-to-license for major upgrades; restart-required updates still need a reboot (the pill shows it).
            lines.append(f"softwareupdate -i {_q(u)} --agree-to-license || rc=1")
        if brew:
            lines.append(brew_as_owner_sh("upgrade " + " ".join(_q(b) for b in brew)) + " || rc=1")
        lines.append(_MACOS_SCAN_UPDATES_SCRIPT)
        lines.append("exit $rc")
        label = "Install All Unblocked Updates" if install_all_unblocked else f"Install {len(selected)} Update(s)"
        return dispatch_signed_command(
            data_dir, agent_id, "\n".join(lines), shell="bash", script_name=label,
            timeout_sec=UPDATE_INSTALL_TIMEOUT_SEC, actor=actor, inject_sdk=False,
        )

    if os_kind(os_name) == "windows":
        wu_ids = [uid for uid in selected if (avail_map.get(uid, {}).get("source") != "winget")]
        wg_ids = [uid for uid in selected if (avail_map.get(uid, {}).get("source") == "winget")]
        lines = ["$ErrorActionPreference = 'Continue'", "$rc = 0"]
        if wu_ids or (install_all_unblocked and not selected):
            if wu_ids:
                arr_lit = ",".join(f"'{u}'" for u in wu_ids)
                lines.append(f"$wanted = @({arr_lit})")
            else:
                lines.append("$wanted = @()")
            blk_lit = ",".join(f"'{b}'" for b in sorted(blocked))
            lines.append(f"$blocked = @({blk_lit})")
            lines.append(
                "$sess = New-Object -ComObject Microsoft.Update.Session\n"
                "$searcher = $sess.CreateUpdateSearcher()\n"
                # Same filter as the scan: software updates only, never drivers the user was not shown.
                "$res = $searcher.Search(\"IsInstalled=0 and Type='Software' and IsHidden=0\")\n"
                "$toInstall = New-Object -ComObject Microsoft.Update.UpdateColl\n"
                "foreach ($u in $res.Updates) {\n"
                "  $kb = if ($u.KBArticleIDs.Count -gt 0) { 'KB' + $u.KBArticleIDs.Item(0) } else { $u.Identity.UpdateID }\n"
                "  if ($blocked -contains $kb) { continue }\n"
                "  if ($wanted.Count -eq 0 -or $wanted -contains $kb -or $wanted -contains $u.Identity.UpdateID) {\n"
                "    if (-not $u.EulaAccepted) { $u.AcceptEula() }\n"
                "    $toInstall.Add($u) | Out-Null\n"
                "  }\n"
                "}\n"
                "if ($toInstall.Count -gt 0) {\n"
                "  $dl = $sess.CreateUpdateDownloader(); $dl.Updates = $toInstall; $dl.Download() | Out-Null\n"
                "  $inst = $sess.CreateUpdateInstaller(); $inst.Updates = $toInstall; $ir = $inst.Install()\n"
                "  Write-Output \"Windows Update Install ResultCode=$($ir.ResultCode) RebootRequired=$($ir.RebootRequired) Count=$($toInstall.Count)\"\n"
                # 2 = succeeded, 3 = succeeded with errors, 4 = failed, 5 = aborted.
                "  if ($ir.ResultCode -ge 3) { $rc = 1 }\n"
                "} else { Write-Output 'No matching Windows Updates to install.' }"
            )
        if wg_ids:
            lines.append(WINGET_RESOLVE_PS)
            lines.append("if (-not $wg) { Write-Output 'winget is not available on this host.'; $rc = 1 }")
        for wid in wg_ids:
            lines.append(f"if ($wg) {{ & $wg upgrade --id '{wid}' --exact --silent --accept-package-agreements --accept-source-agreements; if ($LASTEXITCODE -ne 0) {{ $rc = 1 }} }}")
        lines.append(_WINDOWS_SCAN_UPDATES_SCRIPT)
        # The rescan above refreshes the list; the job still fails when an install failed.
        lines.append("exit $rc")
        script = "\n".join(lines)
        label = "Install All Unblocked Updates" if install_all_unblocked else f"Install {len(selected)} Update(s)"
        return dispatch_signed_command(
            data_dir,
            agent_id,
            script,
            shell="powershell",
            script_name=label,
            timeout_sec=UPDATE_INSTALL_TIMEOUT_SEC,
            actor=actor,
            inject_sdk=True,
        )

    # Linux install script
    if isinstance(ag.get("package_managers"), list) and len(ag["package_managers"]) == 0:
        return {"ok": False, "error_key": "epPatchErrNoPkgMgr", "error": "No package manager was found on this endpoint, so updates cannot be installed."}
    flatpak_sel = [p[8:] for p in selected if p.startswith("flatpak:")]
    snap_sel = [p[5:] for p in selected if p.startswith("snap:")]
    sys_sel = [p for p in selected if not p.startswith(("flatpak:", "snap:"))]
    pkgs_str = " ".join(sys_sel)
    blocked_str = " ".join(sorted(blocked))
    _dpkg_opts = "-o Dpkg::Options::='--force-confdef' -o Dpkg::Options::='--force-confold'"
    if selected:
        parts_sh = ["set -e"]
        if sys_sel:
            parts_sh.append(
                "if command -v apt-get >/dev/null 2>&1; then\n"
                "  DEBIAN_FRONTEND=noninteractive apt-get update -qq\n"
                f"  DEBIAN_FRONTEND=noninteractive apt-get install -y --only-upgrade {_dpkg_opts} {pkgs_str} || DEBIAN_FRONTEND=noninteractive apt-get install -y {_dpkg_opts} {pkgs_str}\n"
                "elif command -v dnf >/dev/null 2>&1; then\n"
                f"  dnf upgrade -y {pkgs_str}\n"
                "elif command -v yum >/dev/null 2>&1; then\n"
                f"  yum update -y {pkgs_str}\n"
                "elif command -v apk >/dev/null 2>&1; then\n"
                f"  apk upgrade {pkgs_str}\n"
                "elif command -v zypper >/dev/null 2>&1; then\n"
                f"  zypper --non-interactive update {pkgs_str}\n"
                "elif command -v pacman >/dev/null 2>&1; then\n"
                f"  pacman -Sy --noconfirm {pkgs_str}\n"
                "else\n"
                "  echo 'No usable package managers found — patch management not available.' >&2; exit 1\n"
                "fi"
            )
        if flatpak_sel:
            parts_sh.append("if command -v flatpak >/dev/null 2>&1; then flatpak update -y " + " ".join(flatpak_sel) + "; fi")
        if snap_sel:
            parts_sh.append("if command -v snap >/dev/null 2>&1; then snap refresh " + " ".join(snap_sel) + "; fi")
        install_cmd = "\n".join(parts_sh) + "\n"
    else:
        excl_dnf = " ".join(f"--exclude={b}" for b in sorted(blocked))
        others = _update_all_sh(sorted(blocked))
        hold_apt = _apt_hold_sh(sorted(blocked), indent="")
        install_cmd = (
            "set -e\n"
            "if command -v apt-get >/dev/null 2>&1; then\n"
            f"  {hold_apt}"
            f"  DEBIAN_FRONTEND=noninteractive apt-get update -qq && DEBIAN_FRONTEND=noninteractive apt-get dist-upgrade -y {_dpkg_opts}\n"
            "elif command -v dnf >/dev/null 2>&1; then\n"
            f"  dnf upgrade -y {excl_dnf}\n"
            "elif command -v yum >/dev/null 2>&1; then\n"
            f"  yum update -y {excl_dnf}\n"
            "elif command -v zypper >/dev/null 2>&1; then\n"
            f"  {others['zypper']}\n"
            "elif command -v apk >/dev/null 2>&1; then\n"
            f"  {others['apk']}\n"
            "elif command -v pacman >/dev/null 2>&1; then\n"
            f"  {others['pacman']}\n"
            "elif command -v flatpak >/dev/null 2>&1 || command -v snap >/dev/null 2>&1; then\n"
            "  true\n"
            "else\n"
            "  echo 'No usable package managers found — patch management not available.' >&2; exit 1\n"
            "fi\n"
            f"if command -v flatpak >/dev/null 2>&1; then {others['flatpak']}; fi\n"
            f"if command -v snap >/dev/null 2>&1; then {others['snap']}; fi\n"
        )
    script = install_cmd + "\n" + _LINUX_SCAN_UPDATES_SCRIPT
    label = "Install All Unblocked Updates" if install_all_unblocked else f"Install {len(selected)} Update(s)"
    return dispatch_signed_command(
        data_dir,
        agent_id,
        script,
        shell="bash",
        script_name=label,
        timeout_sec=UPDATE_INSTALL_TIMEOUT_SEC,
        actor=actor,
        inject_sdk=True,
    )


def _apt_hold_sh(exact: list[str], kernel: bool = False, indent: str = "  ") -> str:
    """apt-mark hold the excluded packages and unhold the ones LAN NOC held earlier that are no longer
    excluded (holds used to stay forever). LAN NOC's own holds are remembered in /var/lib/lannoc-agent."""
    pkgs = " ".join(p for p in exact if p and "*" not in p and ":" not in p)
    lines = [
        "HF=/var/lib/lannoc-agent/apt-holds; mkdir -p /var/lib/lannoc-agent",
        f"NEW='{pkgs}'",
    ]
    if kernel:
        lines.append("NEW=\"$NEW $(dpkg -l 'linux-image-*' 'linux-headers-*' 2>/dev/null | awk '/^ii/{print $2}' | tr '\\n' ' ')\"")
    lines += [
        "for p in $(cat \"$HF\" 2>/dev/null); do case \" $NEW \" in *\" $p \"*) ;; *) apt-mark unhold \"$p\" >/dev/null 2>&1 || true ;; esac; done",
        # One by one: apt-mark holds none of them when it does not know one of the names.
        "for p in $NEW; do apt-mark hold \"$p\" >/dev/null 2>&1 || true; done",
        "printf '%s\\n' $NEW > \"$HF\"",
    ]
    return "".join(indent + ln + "\n" for ln in lines)


def _update_all_sh(blocked: list[str], security_only: bool = False) -> dict[str, str]:
    """Shell lines that update everything but the blocked packages, for the managers without an option for that on
    the command line. Ids are the ones of the update scan: flatpak apps and snaps carry their kind in front."""
    apps = {kind: [b[len(kind) + 1:] for b in blocked if b.startswith(kind + ":")] for kind in ("flatpak", "snap")}
    pkgs = [b for b in blocked if ":" not in b]
    skip = "|".join(pkgs)  # checked by _SAFE_PKG_RE, plus our own kernel patterns with a *
    zyp = "zypper --non-interactive patch --category security" if security_only else "zypper --non-interactive update"
    out = {
        "apk": "apk update && apk upgrade",
        "zypper": zyp,
        "pacman": "pacman -Syu --noconfirm" + (" --ignore '" + ",".join(pkgs) + "'" if pkgs else ""),
        "flatpak": "flatpak update -y || true",
        "snap": "snap refresh || true",
    }
    if pkgs:
        out["apk"] = ("apk update; K=''; for p in $(apk version -q -l '<'); do case \"$p\" in " + skip + ") ;; *) K=\"$K $p\" ;; esac; done; "
                      "if [ -n \"$K\" ]; then apk upgrade $K; fi")
        # Only locks that were not there before are taken off again.
        out["zypper"] = ("L=''; set -f; for p in " + " ".join(pkgs) + "; do zypper --non-interactive locks 2>/dev/null | grep -qF \" $p \" || L=\"$L $p\"; done; "
                         "for p in $L; do zypper --non-interactive addlock \"$p\" >/dev/null 2>&1 || true; done; Z=0; " + zyp + " || Z=$?; "
                         "for p in $L; do zypper --non-interactive removelock \"$p\" >/dev/null 2>&1 || true; done; set +f; [ \"$Z\" = 0 ] || exit \"$Z\"")
    if apps["flatpak"]:
        out["flatpak"] = ("for p in $(flatpak remote-ls --updates --columns=application 2>/dev/null); do case \"$p\" in "
                          + "|".join(apps["flatpak"]) + ") ;; *) flatpak update -y \"$p\" || true ;; esac; done")
    if apps["snap"]:
        out["snap"] = ("for p in $(snap refresh --list 2>/dev/null | awk 'NR>1{print $1}'); do case \"$p\" in "
                       + "|".join(apps["snap"]) + ") ;; *) snap refresh \"$p\" || true ;; esac; done")
    return out


def _update_scan_command(kind: str) -> tuple[str, str, int, bool]:
    """(shell, script, timeout_sec, inject_sdk) of the available-updates scan for this OS."""
    if kind == "macos":
        return "bash", _MACOS_SCAN_UPDATES_SCRIPT, 300, False
    if kind == "windows":
        return "powershell", _WINDOWS_SCAN_UPDATES_SCRIPT, 240, True
    return "bash", _LINUX_SCAN_UPDATES_SCRIPT, 180, True
