"""Scheduled updates by rules: what is left out, and whether the endpoint is woken first and restarts or shuts down after."""
from __future__ import annotations

import re
import sys
from pathlib import Path
from typing import Any

from z9_rmm_command_queue import dispatch_signed_command, UPDATE_INSTALL_TIMEOUT_SEC
from z9_rmm_power import _MAC_RE, relay_wol_via_agent
from z9_rmm_store import _load_state, _STATE_LOCK, is_agent_online, os_kind
from z9_rmm_updates import _apt_hold_sh, _LINUX_SCAN_UPDATES_SCRIPT, _MACOS_SCAN_UPDATES_SCRIPT, _SAFE_MAC_UPDATE_RE, _SAFE_PKG_RE, _update_all_sh, _WINDOWS_SCAN_UPDATES_SCRIPT


def _normalize_patch_policy(raw: Any) -> dict[str, Any]:
    p = raw if isinstance(raw, dict) else {}

    def _clean_list(val: Any) -> list[str]:
        if isinstance(val, str):
            items = [x.strip() for x in re.split(r"[,\r\n]+", val) if x.strip()]
        elif isinstance(val, list):
            items = [str(x or "").strip() for x in val if str(x or "").strip()]
        else:
            items = []
        return sorted({x[:128] for x in items if _SAFE_PKG_RE.fullmatch(x[:128])})[:100]

    lmode = str(p.get("linux_mode") or "all").strip().lower()
    if lmode not in ("all", "security_only"):
        lmode = "all"
    return {
        "win_exclude_service_packs": bool(p.get("win_exclude_service_packs", True)),
        "win_exclude_feature_updates": bool(p.get("win_exclude_feature_updates", True)),
        "win_exclude_drivers": bool(p.get("win_exclude_drivers", True)),
        "win_exclude_firmware": bool(p.get("win_exclude_firmware", True)),
        "win_exclude_previews": bool(p.get("win_exclude_previews", True)),
        "win_exclude_kbs": _clean_list(p.get("win_exclude_kbs")),
        "win_auto_reboot": bool(p.get("win_auto_reboot", False)),
        "win_reboot_defer": bool(p.get("win_reboot_defer", False)),
        "win_max_snooze": max(1, min(5, int(p.get("win_max_snooze") or 3))),
        "linux_mode": lmode,
        "linux_exclude_packages": _clean_list(p.get("linux_exclude_packages")),
        "linux_exclude_kernel": bool(p.get("linux_exclude_kernel", False)),
        "linux_auto_reboot": bool(p.get("linux_auto_reboot", False)),
        "rolling": bool(p.get("rolling", False)),
        "rolling_wait_sec": max(60, min(1800, int(p.get("rolling_wait_sec") or 300))),
        "wake_before_patch": bool(p.get("wake_before_patch", False)),
        "shutdown_after_patch": str(p.get("shutdown_after_patch") or "").strip().lower()
        if str(p.get("shutdown_after_patch") or "").strip().lower() in ("", "shutdown", "sleep") else "",
    }


def _after_patch_lines(after: str, kind: str) -> str:
    """The lines that shut the endpoint down or let it sleep once the updates went well. Sleep starts a moment later
    in the background, so the result reaches the server first, and not at all when a restart is on its way."""
    if kind == "windows":
        act = {"shutdown": "shutdown.exe /s /t 60 /c 'LAN NOC post-patch shutdown'",
               "sleep": "if (-not ($autoReboot -and $ir.RebootRequired)) { Start-Process powershell.exe -WindowStyle Hidden "
                        "-ArgumentList '-NoProfile -Command \"Start-Sleep -Seconds 30; rundll32.exe powrprof.dll,SetSuspendState 0,1,0\"' }"}.get(after)
        return f"\nif ($rc -eq 0) {{ {act} }}" if act else ""
    if kind == "macos":
        act = {"shutdown": "shutdown -h +1 || true", "sleep": "(sleep 30; pmset sleepnow) >/dev/null 2>&1 &"}.get(after)
        return f"\nif [ $rc = 0 ]; then {act}\nfi" if act else ""
    # On Linux the script has ended before, when something failed.
    return {"shutdown": "\nshutdown -h +1 'LAN NOC post-patch shutdown' || true\n",
            "sleep": "\nif [ -z \"$RESTARTS\" ]; then (sleep 30; systemctl suspend || pm-suspend) >/dev/null 2>&1 &\nfi\n"}.get(after, "")


def _build_scheduled_patch_script(os_name: str, policy: dict[str, Any], agent_blocked: list[str]) -> tuple[str, str]:
    """Generate an OS-specific signed patch script enforcing Windows/Linux exclusion policies."""
    from z9_rmm_package_tools import brew_as_owner_sh
    pol = _normalize_patch_policy(policy)
    kind, after = os_kind(os_name), pol["shutdown_after_patch"]
    if after == "shutdown":  # it also finishes the updates that wait for a restart
        pol["win_auto_reboot"] = pol["linux_auto_reboot"] = False
    safe_agent_blk = [b for b in (agent_blocked or []) if _SAFE_PKG_RE.fullmatch(str(b or ""))]

    if kind == "macos":
        # Apple updates (blocked labels skipped) and Homebrew upgrades; restart only with auto-reboot on.
        blk = [b for b in (agent_blocked or []) if _SAFE_MAC_UPDATE_RE.fullmatch(str(b or ""))]
        blk_case = "|".join("'" + b.replace("'", "'\\''") + "'" for b in blk) or "'__none__'"
        restart = "--restart" if pol["linux_auto_reboot"] else ""
        script = (
            "rc=0\n"
            "LABELS=\"$(softwareupdate -l 2>&1 | sed -nE 's/^[[:space:]]*\\* Label: (.*)$/\\1/p')\"\n"
            "while IFS= read -r L; do\n"
            "  [ -n \"$L\" ] || continue\n"
            f"  case \"$L\" in {blk_case}) echo \"Skipped (blocked): $L\"; continue ;; esac\n"
            f"  softwareupdate -i \"$L\" --agree-to-license {restart} || rc=1\n"
            "done <<EOF_SU_L\n$LABELS\nEOF_SU_L\n"
            "if [ -x /opt/homebrew/bin/brew ] || [ -x /usr/local/bin/brew ]; then\n"
            + brew_as_owner_sh("upgrade") + " || rc=1\n"
            "fi\n"
            + _MACOS_SCAN_UPDATES_SCRIPT
            + _after_patch_lines(after, kind)
            + "\nexit $rc\n"
        )
        return ("bash", script)

    if kind == "windows":
        all_kbs = sorted(set(pol["win_exclude_kbs"]) | set(safe_agent_blk))
        kb_lit = ",".join(f"'{k}'" for k in all_kbs)
        ex_sp = "$true" if pol["win_exclude_service_packs"] else "$false"
        ex_feat = "$true" if pol["win_exclude_feature_updates"] else "$false"
        ex_drv = "$true" if pol["win_exclude_drivers"] else "$false"
        ex_fw = "$true" if pol["win_exclude_firmware"] else "$false"
        ex_prev = "$true" if pol["win_exclude_previews"] else "$false"
        auto_rb = "$true" if pol["win_auto_reboot"] else "$false"
        script = (
            "$ErrorActionPreference = 'Continue'\n"
            f"$exSP = {ex_sp}; $exFeat = {ex_feat}; $exDrv = {ex_drv}; $exFW = {ex_fw}; $exPrev = {ex_prev}; $autoReboot = {auto_rb}\n"
            f"$blockedKBs = @({kb_lit})\n"
            "$sess = New-Object -ComObject Microsoft.Update.Session\n"
            "$searcher = $sess.CreateUpdateSearcher()\n"
            "$res = $searcher.Search('IsInstalled=0 and IsHidden=0')\n"
            "$toInstall = New-Object -ComObject Microsoft.Update.UpdateColl\n"
            "$skipped = 0; $rc = 0\n"
            "foreach ($u in $res.Updates) {\n"
            "  $title = [string]$u.Title\n"
            "  $cats = @(); foreach ($c in $u.Categories) { $cats += [string]$c.Name }\n"
            "  $catStr = ($cats -join ' ')\n"
            "  $kb = if ($u.KBArticleIDs.Count -gt 0) { 'KB' + $u.KBArticleIDs.Item(0) } else { $u.Identity.UpdateID }\n"
            "  $skip = $false\n"
            "  if ($blockedKBs -contains $kb -or $blockedKBs -contains $u.Identity.UpdateID) { $skip = $true }\n"
            "  if ($exDrv -and ($u.Type -eq 2 -or $catStr -match 'Driver')) { $skip = $true }\n"
            "  if ($exSP -and ($catStr -match 'Service Pack' -or $title -match 'Service Pack')) { $skip = $true }\n"
            "  if ($exFeat -and ($catStr -match 'Upgrades' -or $title -match 'Feature update')) { $skip = $true }\n"
            "  if ($exFW -and ($catStr -match 'Firmware' -or $title -match 'Firmware|BIOS|UEFI')) { $skip = $true }\n"
            "  if ($exPrev -and ($title -match 'Preview|Insider' -or $u.BrowseOnly)) { $skip = $true }\n"
            "  if ($skip) { $skipped++; continue }\n"
            "  if (-not $u.EulaAccepted) { $u.AcceptEula() }\n"
            "  $toInstall.Add($u) | Out-Null\n"
            "}\n"
            "if ($toInstall.Count -gt 0) {\n"
            "  $dl = $sess.CreateUpdateDownloader(); $dl.Updates = $toInstall; $dl.Download() | Out-Null\n"
            "  $inst = $sess.CreateUpdateInstaller(); $inst.Updates = $toInstall; $ir = $inst.Install()\n"
            "  Write-Output \"Scheduled Windows Patch: Installed=$($toInstall.Count) Skipped=$skipped ResultCode=$($ir.ResultCode) RebootRequired=$($ir.RebootRequired)\"\n"
            "  if ($ir.ResultCode -ge 3) { $rc = 1 }\n"
            "  if ($autoReboot -and $ir.RebootRequired) { shutdown /r /t 60 /c 'LAN NOC Scheduled Patch Reboot' }\n"
            "} else { Write-Output \"Scheduled Windows Patch: 0 updates to install (Skipped=$skipped).\" }\n"
            + _WINDOWS_SCAN_UPDATES_SCRIPT
            + _after_patch_lines(after, kind)
            + "\nexit $rc\n"
        )
        return ("powershell", script)

    # Linux (APT: Debian/Ubuntu/RPi OS, RPM: RHEL/Rocky/Alma/Fedora/CentOS via dnf/yum, APK: Alpine, Zypper: openSUSE/SLES)
    excl_pkgs = set(pol["linux_exclude_packages"]) | set(safe_agent_blk)
    if pol["linux_exclude_kernel"]:
        excl_pkgs.update({"linux-image-*", "linux-headers-*", "kernel", "kernel-core", "kernel-modules",  # Debian, Red Hat
                          "linux", "linux-zen", "linux-hardened", "linux-lts", "linux-virt", "linux-rpi*", "kernel-default*"})  # Arch, Alpine, openSUSE
    safe_excl = sorted(excl_pkgs)
    apt_excl_exact = [p for p in safe_excl if "*" not in p]
    dnf_excl_flags = " ".join(f"--exclude='{p}'" for p in safe_excl)
    sec_only = pol["linux_mode"] == "security_only"
    rb_cmd = (
        "if [ -f /var/run/reboot-required ] || (command -v needs-restarting >/dev/null 2>&1 && ! needs-restarting -r >/dev/null 2>&1); then\n"
        "  echo '[LAN NOC] Reboot required — scheduling reboot in 1 minute...'\n"
        "  RESTARTS=1; shutdown -r +1 'LAN NOC Scheduled Patch Reboot' || reboot\n"
        "fi\n"
    ) if pol["linux_auto_reboot"] else ""

    apt_hold_line = _apt_hold_sh(apt_excl_exact, kernel=bool(pol["linux_exclude_kernel"]))

    _dpkg_opts = "-o Dpkg::Options::='--force-confdef' -o Dpkg::Options::='--force-confold'"
    if sec_only:
        apt_run = (
            "  DEBIAN_FRONTEND=noninteractive apt-get update -qq\n"
            "  SEC_PKGS=$(apt list --upgradable 2>/dev/null | awk -F/ '/security/{print $1}' | tr '\\n' ' ')\n"
            f"  if [ -n \"$SEC_PKGS\" ]; then DEBIAN_FRONTEND=noninteractive apt-get install -y --only-upgrade {_dpkg_opts} $SEC_PKGS || DEBIAN_FRONTEND=noninteractive apt-get install -y {_dpkg_opts} $SEC_PKGS; else echo 'No security updates pending.'; fi\n"
        )
        dnf_run = f"  dnf upgrade -y --security {dnf_excl_flags}\n"
        yum_run = f"  yum update -y --security {dnf_excl_flags}\n"
    else:
        apt_run = f"  DEBIAN_FRONTEND=noninteractive apt-get update -qq && DEBIAN_FRONTEND=noninteractive apt-get dist-upgrade -y {_dpkg_opts}\n"
        dnf_run = f"  dnf upgrade -y {dnf_excl_flags}\n"
        yum_run = f"  yum update -y {dnf_excl_flags}\n"

    others = _update_all_sh(safe_excl, sec_only)
    script = (
        "set -e\n"
        "if command -v apt-get >/dev/null 2>&1; then\n"
        f"{apt_hold_line}{apt_run}"
        "elif command -v dnf >/dev/null 2>&1; then\n"
        f"{dnf_run}"
        "elif command -v yum >/dev/null 2>&1; then\n"
        f"{yum_run}"
        "elif command -v apk >/dev/null 2>&1; then\n"
        f"  {others['apk']}\n"
        "elif command -v zypper >/dev/null 2>&1; then\n"
        f"  {others['zypper']}\n"
        "elif command -v pacman >/dev/null 2>&1; then\n"
        f"  {others['pacman']}\n"
        "else\n"
        "  echo 'No usable package managers found — patch management not available.' >&2; exit 1\n"
        "fi\n"
        f"if command -v flatpak >/dev/null 2>&1; then {others['flatpak']}; fi\n"
        f"if command -v snap >/dev/null 2>&1; then {others['snap']}; fi\n"
        + _LINUX_SCAN_UPDATES_SCRIPT
        + "\n"
        + rb_cmd
        + _after_patch_lines(after, kind)
    )
    return ("bash", script)


def dispatch_patch_policy_to_target(
    data_dir: Path,
    target_type: str,
    target_id: str,
    patch_policy: dict[str, Any],
    script_name: str = "[Scheduled Patch]",
    actor: str = "scheduler",
    once_key: str = "",
    wait_sec: int | None = None,
) -> dict[str, Any]:
    from z9_rmm_asset_groups import _target_gone, resolve_group_agent_ids
    from z9_rmm_rolling_runs import start_rolling_run
    with _STATE_LOCK:
        st = _load_state(data_dir)
        if target_type == "group":
            grp = next((g for g in (st.get("asset_groups") or []) if g.get("id") == target_id), None)
            if not grp:
                return {**_target_gone(), "count": 0, "skipped": []}
            aids = resolve_group_agent_ids(st, grp)
        else:
            aids = [target_id]
        if target_type != "group" and target_id not in (st.get("agents") or {}):
            return {**_target_gone(), "count": 0, "skipped": []}
        agent_meta = {
            aid: {
                "os": (st.get("agents") or {}).get(aid, {}).get("os", "linux"),
                "blocked": list((st.get("agents") or {}).get(aid, {}).get("blocked_updates") or []),
            }
            for aid in aids
        }

    woke: list[str] = []
    # Phase 22.8: Wake offline targets via WoL before patching when enabled
    if patch_policy.get("wake_before_patch"):
        with _STATE_LOCK:
            st_w = _load_state(data_dir)
            all_ags = st_w.get("agents") or {}
            online_relays = [a for a in all_ags.values() if isinstance(a, dict) and is_agent_online(a) and (a.get("capabilities") or {}).get("remote_exec")]
            offline_macs = []
            for aid in aids:
                ag_w = all_ags.get(aid) or {}
                mac_w = str(ag_w.get("mac") or "").strip()
                if not is_agent_online(ag_w) and _MAC_RE.match(mac_w):
                    offline_macs.append((aid, mac_w, str(ag_w.get("customer_id") or "")))
        for aid, mac_w, cid_w in offline_macs:
            try:
                # Try local UDP WoL broadcast first
                import socket as _sock
                mb = bytes.fromhex(re.sub(r"[:-]", "", mac_w))
                pkt = b"\xff" * 6 + mb * 16
                with _sock.socket(_sock.AF_INET, _sock.SOCK_DGRAM) as s:
                    s.setsockopt(_sock.SOL_SOCKET, _sock.SO_BROADCAST, 1)
                    s.sendto(pkt, ("255.255.255.255", 9))
                woke.append(aid)
            except Exception:
                pass
            # Another customer's endpoint is in another network, and would see the address in its history.
            relay = next((r for r in online_relays if str(r.get("customer_id") or "") == cid_w), None) or next((r for r in online_relays if not r.get("customer_id")), None)
            if relay:
                try:
                    relay_wol_via_agent(data_dir, str(relay.get("agent_id")), mac_w, actor=actor)
                    if aid not in woke:
                        woke.append(aid)
                except Exception:
                    pass
    if patch_policy.get("rolling") and len(aids) > 1:
        rr = start_rolling_run(
            data_dir,
            "patch",
            aids,
            patch_policy=patch_policy,
            script_name=script_name,
            label=f"Rolling Patch: {script_name}",
            wait_timeout_sec=int(patch_policy.get("rolling_wait_sec") or 300),
            actor=actor,
            once_key=once_key,
        )
        steps = [s["agent_id"] for s in (rr.get("run") or {}).get("steps") or []] if rr.get("ok") else []
        return {
            "ok": bool(rr.get("ok")),
            "dispatched": steps[:1],
            "skipped": (rr.get("skipped") or []) if steps else [{"agent_id": a, "reason": str(rr.get("error") or "skipped")} for a in aids],
            "count": len(steps),
            "woke": woke,
            "rolling_run": rr.get("run"),
            "error": rr.get("error", ""),
        }

    def _policy_for_agent(aid: str, base_pol: dict[str, Any]) -> dict[str, Any]:
        pol = _normalize_patch_policy(base_pol)
        if not (pol["win_auto_reboot"] or pol["linux_auto_reboot"] or pol["shutdown_after_patch"]):
            return pol
        try:
            from z9_warroom import automation_lock
            from z9_common import active_map_file, read_json as _rj
            topo = _rj(active_map_file(data_dir), {})
            ag = (st.get("agents") or {}).get(aid) or {}
            ids = [aid, ag.get("hostname"), ag.get("ip")]
            if automation_lock(Path(data_dir), topo if isinstance(topo, dict) else {}, f"scheduled_patch:{script_name}", ids):
                pol["win_auto_reboot"] = False
                pol["linux_auto_reboot"] = False
                pol["shutdown_after_patch"] = ""
        except Exception as exc:  # it is not known whether somebody works on it: install, but leave the restart for later
            print(f"[patch policy] the device lock could not be checked, no restart: {exc}", file=sys.stderr, flush=True)
            pol["win_auto_reboot"] = pol["linux_auto_reboot"] = False
            pol["shutdown_after_patch"] = ""
        return pol

    dispatched: list[str] = []
    skipped: list[dict[str, str]] = []
    for aid in aids:
        meta = agent_meta.get(aid) or {"os": "linux", "blocked": []}
        eff_pol = _policy_for_agent(aid, patch_policy)
        sh, scr = _build_scheduled_patch_script(meta["os"], eff_pol, meta["blocked"])
        r = dispatch_signed_command(
            data_dir,
            aid,
            scr,
            shell=sh,
            script_name=script_name,
            timeout_sec=UPDATE_INSTALL_TIMEOUT_SEC,
            actor=actor,
            inject_sdk=True,
            once_key=once_key,
            wait_sec=wait_sec,
        )
        if r.get("ok"):
            dispatched.append(aid)
        else:
            skipped.append({"agent_id": aid, "reason": str(r.get("error") or "skipped")})
    return {"ok": len(dispatched) > 0 or len(aids) == 0, "dispatched": dispatched, "skipped": skipped, "woke": woke, "count": len(dispatched)}
