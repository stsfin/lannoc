"""Updates of third-party apps on the endpoints: which apps, when, and the run itself."""
from __future__ import annotations

import datetime
import re
import threading
import time
from pathlib import Path
from typing import Any

from z9_common import now_iso, read_json, write_json
from z9_rmm_asset_groups import asset_group_ids_of
from z9_rmm_command_queue import dispatch_signed_command
from z9_rmm_endpoint_tools import confirmed_actor, scoped_agent_ids
from z9_rmm_package_tools import _SAFE_INSTALL_PKG_RE, brew_as_owner_sh, WINGET_RESOLVE_PS
from z9_rmm_store import _append_audit, _load_state, _load_state_ro, _save_state, _STATE_LOCK, ONLINE_GRACE_SEC, os_kind

DEFAULT_THIRD_PARTY_APPS: list[dict[str, Any]] = [
    {"id": "google-chrome", "name": "Google Chrome", "winget": "Google.Chrome", "apt": "google-chrome-stable", "dnf": "google-chrome-stable", "zypper": "google-chrome-stable", "brew": "google-chrome", "rule": "allow"},
    {"id": "firefox", "name": "Mozilla Firefox", "winget": "Mozilla.Firefox", "apt": "firefox", "dnf": "firefox", "zypper": "MozillaFirefox", "brew": "firefox", "rule": "allow"},
    {"id": "7zip", "name": "7-Zip", "winget": "7zip.7zip", "apt": "p7zip-full", "dnf": "p7zip", "brew": "sevenzip", "rule": "allow"},
    {"id": "vscode", "name": "Visual Studio Code", "winget": "Microsoft.VisualStudioCode", "apt": "code", "dnf": "code", "zypper": "code", "brew": "visual-studio-code", "rule": "allow"},
    {"id": "zoom", "name": "Zoom Workplace", "winget": "Zoom.Zoom", "apt": "zoom", "dnf": "zoom", "zypper": "zoom", "brew": "zoom", "rule": "allow"},
    {"id": "vlc", "name": "VLC Media Player", "winget": "VideoLAN.VLC", "apt": "vlc", "dnf": "vlc", "zypper": "vlc", "brew": "vlc", "rule": "allow"},
    {"id": "git", "name": "Git", "winget": "Git.Git", "apt": "git", "dnf": "git", "zypper": "git", "brew": "git", "rule": "allow"},
    {"id": "notepadpp", "name": "Notepad++", "winget": "Notepad++.Notepad++", "apt": "", "brew": "", "rule": "allow"},
]


_LOCK = threading.RLock()  # v62_app_patching.json: the scheduler writes it too
_WINGET_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9.+_-]{0,99}$")
_APP_ID_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,47}$")
_VALID_OSES = ("windows", "linux", "macos")
_VALID_ROLES = ("workstation", "server")
_PKG_FIELDS = ("winget", "choco", "apt", "dnf", "zypper", "brew", "pacman", "apk", "flatpak", "snap")


def _normalize_targets(raw: Any) -> dict[str, list[str]]:
    t = raw if isinstance(raw, dict) else {}
    oses = [o for o in dict.fromkeys(str(x or "").strip().lower() for x in (t.get("oses") or [])) if o in _VALID_OSES]
    roles = [r for r in dict.fromkeys(str(x or "").strip().lower() for x in (t.get("roles") or [])) if r in _VALID_ROLES]
    gids = [g for g in dict.fromkeys(str(x or "").strip()[:64] for x in (t.get("group_ids") or [])) if g]
    return {"oses": oses, "roles": roles, "group_ids": gids}


def _slugify_app_id(name: str, used: set[str]) -> str:
    base = re.sub(r"[^a-z0-9]+", "-", str(name or "").strip().lower()).strip("-")[:40] or "custom-app"
    cand = base
    n = 2
    while cand in used:
        cand = f"{base[:36]}-{n}"
        n += 1
    return cand


def _normalize_app(raw: dict[str, Any], built_in: dict[str, dict[str, Any]], used_ids: set[str], strict: bool = False) -> tuple[dict[str, Any] | None, str | None]:
    aid_in = str(raw.get("id") or "").strip().lower()
    bi = built_in.get(aid_in)
    merged = {**(bi or {}), **raw}
    name = str(merged.get("name") or "").strip()[:80]
    if not name:
        return None, "Application name is required."
    if bi:
        aid = bi["id"]
    elif aid_in and _APP_ID_RE.fullmatch(aid_in) and aid_in not in used_ids:
        aid = aid_in
    else:
        aid = _slugify_app_id(name, used_ids)

    pkgs: dict[str, str] = {}
    for pf in _PKG_FIELDS:
        val = str(merged.get(pf) or "").strip()
        if not val:
            if pf in ("winget", "apt", "dnf", "zypper", "brew"):
                pkgs[pf] = ""
            continue
        rx = _WINGET_ID_RE if pf == "winget" else _SAFE_INSTALL_PKG_RE
        if not rx.fullmatch(val):
            if strict:
                return None, f"Invalid {pf} package ID for {name}: {val}"
            continue
        pkgs[pf] = val

    if strict and not bi and not any(pkgs.values()):
        return None, f"Provide at least one package ID (winget, apt, dnf, zypper, or brew) for {name}."

    action = "install" if str(merged.get("action") or "update").strip().lower() == "install" else "update"
    rule = "block" if str(merged.get("rule") or "allow").strip().lower() == "block" else "allow"
    out: dict[str, Any] = {
        "id": aid,
        "name": name,
        "custom": not bool(bi),
        "rule": rule,
        "action": action,
        "targets": _normalize_targets(merged.get("targets")),
        **pkgs,
    }
    return out, None


def get_app_patching_policy(data_dir: Path) -> dict[str, Any]:
    """The schedule is off until someone saves it switched on."""
    raw = read_json(data_dir / "v62_app_patching.json", {})
    raw = raw if isinstance(raw, dict) else {}
    built_in = {a["id"]: a for a in DEFAULT_THIRD_PARTY_APPS}
    raw_apps = raw.get("apps") if isinstance(raw.get("apps"), list) and raw.get("apps") else DEFAULT_THIRD_PARTY_APPS
    used: set[str] = set()
    apps: list[dict[str, Any]] = []
    for a in raw_apps:
        if not isinstance(a, dict):
            continue
        norm, _ = _normalize_app(a, built_in, used, strict=False)
        if norm:
            used.add(norm["id"])
            apps.append(norm)
    with _STATE_LOCK:
        st = _load_state_ro(data_dir)
        avail_groups = [
            {"id": str(g.get("id") or ""), "name": str(g.get("name") or "")}
            for g in (st.get("asset_groups") or [])
            if isinstance(g, dict) and g.get("id")
        ]
    return {
        "ok": True,
        "enabled": bool(raw.get("enabled", False)),
        "cadence": str(raw.get("cadence") or "weekly"),
        "maintenance_window": str(raw.get("maintenance_window") or "Sun 03:00"),
        "apps": apps,
        "available_groups": avail_groups,
        "last_run_at": str(raw.get("last_run_at") or ""),
        "last_run_result": raw.get("last_run_result") if isinstance(raw.get("last_run_result"), dict) else {},
    }


def _with_rules(apps: list[dict[str, Any]], rules: Any) -> list[dict[str, Any]]:
    rules = rules if isinstance(rules, dict) else {}
    return [{**a, "rule": "block" if str(rules.get(a["id"], a.get("rule", "allow"))).lower() == "block" else "allow"} for a in apps]


def _save(data_dir: Path, pol: dict[str, Any]) -> None:
    write_json(data_dir / "v62_app_patching.json", {k: v for k, v in pol.items() if k not in ("ok", "available_groups")})


def save_app_patching_policy(data_dir: Path, payload: dict[str, Any]) -> dict[str, Any]:
    """What the payload leaves out stays as it is."""
    built_in = {a["id"]: a for a in DEFAULT_THIRD_PARTY_APPS}
    with _LOCK:
        cur = get_app_patching_policy(data_dir)
        apps = cur["apps"]
        if isinstance(payload.get("apps"), list):
            used: set[str] = set()
            next_apps: list[dict[str, Any]] = []
            for raw_app in payload["apps"]:
                if not isinstance(raw_app, dict):
                    continue
                norm, err = _normalize_app(raw_app, built_in, used, strict=True)
                if err:
                    return {"ok": False, "error_key": "apErrPkg", "error": err}
                if norm:
                    used.add(norm["id"])
                    next_apps.append(norm)
            if len(next_apps) > 100:
                return {"ok": False, "error_key": "apErrPkg", "error": "At most 100 applications are supported."}
            apps = next_apps
        if isinstance(payload.get("rules"), dict):
            apps = _with_rules(apps, payload["rules"])
        window = str(payload.get("maintenance_window") or cur["maintenance_window"]).strip()[:40]
        cadence = "daily" if str(payload.get("cadence") or cur["cadence"]) == "daily" else "weekly"
        # Without a day, a weekly schedule would run every day.
        if _app_patch_last_window(window, cadence, datetime.datetime.now()) is None or (cadence == "weekly" and window[:1].isdigit()):
            return {"ok": False, "error_key": "apErrWindow", "error": "Give the maintenance window as a day and a time, such as Sun 03:00."}
        on = payload.get("enabled")
        pol = {**cur, "enabled": on if isinstance(on, bool) else cur["enabled"], "maintenance_window": window, "apps": apps,
               "cadence": cadence, "updated_at": now_iso()}
        _save(data_dir, pol)
    return pol


def app_matches_agent(app: dict[str, Any], agent: dict[str, Any], state: dict[str, Any]) -> bool:
    """True when the app is allowed and its OS, role, and asset-group targets match this endpoint."""
    if str(app.get("rule") or "allow").lower() == "block":
        return False
    targets = _normalize_targets(app.get("targets"))
    kind = os_kind(agent.get("os"))
    if targets["oses"] and kind not in targets["oses"]:
        return False
    role = str(agent.get("device_role") or agent.get("role") or "workstation").strip().lower()
    if targets["roles"] and role not in targets["roles"]:
        return False
    if targets["group_ids"]:
        aid = str(agent.get("agent_id") or "")
        in_groups = set(asset_group_ids_of(state, aid))
        direct_gid = str(agent.get("group_id") or "").strip()
        if direct_gid:
            in_groups.add(direct_gid)
        if not in_groups.intersection(targets["group_ids"]):
            return False
    return True


def build_app_patch_script(kind: str, apps: list[dict[str, Any]]) -> tuple[str, str] | None:
    """Update (or install & update when action=='install') the given third-party apps; None if none apply."""
    scoped = [
        a for a in apps
        if not _normalize_targets(a.get("targets"))["oses"] or kind in _normalize_targets(a.get("targets"))["oses"]
    ]
    if not scoped:
        return None
    upd_apps = [a for a in scoped if str(a.get("action") or "update").lower() != "install"]
    ins_apps = [a for a in scoped if str(a.get("action") or "update").lower() == "install"]

    if kind == "windows":
        wg_upd = [str(a.get("winget") or "") for a in upd_apps if _WINGET_ID_RE.fullmatch(str(a.get("winget") or ""))]
        wg_ins = [str(a.get("winget") or "") for a in ins_apps if _WINGET_ID_RE.fullmatch(str(a.get("winget") or ""))]
        ch_upd = [str(a.get("choco") or "") for a in upd_apps if _SAFE_INSTALL_PKG_RE.fullmatch(str(a.get("choco") or ""))]
        ch_ins = [str(a.get("choco") or "") for a in ins_apps if _SAFE_INSTALL_PKG_RE.fullmatch(str(a.get("choco") or ""))]
        if not any((wg_upd, wg_ins, ch_upd, ch_ins)):
            return None
        lines = [
            WINGET_RESOLVE_PS,
            "$ch = (Get-Command choco -ErrorAction SilentlyContinue).Source",
            "if (-not $wg -and -not $ch) { [Console]::Error.WriteLine('Neither winget nor choco is installed on this endpoint'); exit 1 }",
            "$up = 0; $fail = 0",
        ]
        if wg_upd:
            lst = ",".join("'" + i + "'" for i in wg_upd)
            lines.append(
                "if ($wg) {\n"
                f"  foreach ($id in @({lst})) {{\n"
                "    $out = & $wg upgrade --id $id --exact --silent --accept-package-agreements --accept-source-agreements --disable-interactivity 2>&1 | Out-String\n"
                # -1978335189: no update available; -1978335212: not installed. Neither is a failure.
                "    if ($LASTEXITCODE -eq 0) { $up++; Write-Output \"winget updated: $id\" } elseif ($LASTEXITCODE -in -1978335189, -1978335212) { } else { $fail++; Write-Output \"winget failed: $id ($LASTEXITCODE)\" }\n"
                "  }\n"
                "}"
            )
        if wg_ins:
            lst = ",".join("'" + i + "'" for i in wg_ins)
            lines.append(
                "if ($wg) {\n"
                f"  foreach ($id in @({lst})) {{\n"
                "    $out = & $wg upgrade --id $id --exact --silent --accept-package-agreements --accept-source-agreements --disable-interactivity 2>&1 | Out-String\n"
                "    if ($LASTEXITCODE -eq 0) { $up++; Write-Output \"winget updated: $id\" } elseif ($LASTEXITCODE -eq -1978335189) { } elseif ($LASTEXITCODE -eq -1978335212) {\n"
                "      $iout = & $wg install --id $id --exact --silent --accept-package-agreements --accept-source-agreements --disable-interactivity 2>&1 | Out-String\n"
                "      if ($LASTEXITCODE -eq 0) { $up++; Write-Output \"winget installed: $id\" } else { $fail++; Write-Output \"winget install failed: $id ($LASTEXITCODE)\" }\n"
                "    } else { $fail++; Write-Output \"winget failed: $id ($LASTEXITCODE)\" }\n"
                "  }\n"
                "}"
            )
        if ch_upd or ch_ins:
            lines.append("if ($ch) {\n  $cInst = @(& $ch list --id-only 2>$null | ForEach-Object { $_.Trim().ToLowerInvariant() })")
            if ch_upd:
                clst = ",".join("'" + i + "'" for i in ch_upd)
                lines.append(
                    f"  foreach ($cid in @({clst})) {{\n"
                    "    if ($cInst -contains $cid.ToLowerInvariant()) {\n"
                    "      $cout = & $ch upgrade $cid -y --no-progress 2>&1 | Out-String\n"
                    "      if ($LASTEXITCODE -eq 0) { $up++; Write-Output \"choco updated: $cid\" } else { $fail++; Write-Output \"choco failed: $cid ($LASTEXITCODE)\" }\n"
                    "    }\n"
                    "  }"
                )
            if ch_ins:
                clst = ",".join("'" + i + "'" for i in ch_ins)
                lines.append(
                    f"  foreach ($cid in @({clst})) {{\n"
                    "    $verb = if ($cInst -contains $cid.ToLowerInvariant()) { 'upgrade' } else { 'install' }\n"
                    "    $cout = & $ch $verb $cid -y --no-progress 2>&1 | Out-String\n"
                    "    if ($LASTEXITCODE -eq 0) { $up++; Write-Output \"choco ${verb}d: $cid\" } else { $fail++; Write-Output \"choco $verb failed: $cid ($LASTEXITCODE)\" }\n"
                    "  }"
                )
            lines.append("}")
        lines.append("Write-Output \"$up app(s) updated, $fail failed.\"")
        lines.append("if ($fail) { exit 1 }")
        return "powershell", "\n".join(lines) + "\n"
    if kind == "macos":
        upd_names = [str(a.get("brew") or "") for a in upd_apps if _SAFE_INSTALL_PKG_RE.fullmatch(str(a.get("brew") or ""))]
        ins_names = [str(a.get("brew") or "") for a in ins_apps if _SAFE_INSTALL_PKG_RE.fullmatch(str(a.get("brew") or ""))]
        if not upd_names and not ins_names:
            return None
        lines = [
            "INST=\"$(\n" + brew_as_owner_sh("list --versions 2>/dev/null || true") + "\n)\" || exit 1",
            "INST=\"$(printf '%s\\n' \"$INST\" | awk '{print $1}')\"",
            "HAVE=\"\"; MISS=\"\"; FAIL=0",
        ]
        if upd_names:
            lines.append("for n in " + " ".join(upd_names) + "; do printf '%s\\n' \"$INST\" | grep -qx \"$n\" && HAVE=\"$HAVE $n\"; done")
        if ins_names:
            lines.append("for n in " + " ".join(ins_names) + "; do if printf '%s\\n' \"$INST\" | grep -qx \"$n\"; then HAVE=\"$HAVE $n\"; else MISS=\"$MISS $n\"; fi; done")
        lines.append("if [ -z \"$HAVE\" ] && [ -z \"$MISS\" ]; then echo 'None of the apps are installed with Homebrew.'; exit 0; fi")
        lines.append("if [ -n \"$HAVE\" ]; then " + brew_as_owner_sh("upgrade $HAVE") + " || FAIL=1; fi")
        lines.append("if [ -n \"$MISS\" ]; then " + brew_as_owner_sh("install $MISS") + " || FAIL=1; fi")
        lines.append("if [ \"$FAIL\" -ne 0 ]; then echo \"Homebrew could not finish:$HAVE$MISS\" >&2; exit 1; fi")
        lines.append("echo \"Completed:$HAVE$MISS\"")
        return "bash", "\n".join(lines) + "\n"
    if kind == "linux":
        def _pk(src: list[dict[str, Any]], key: str) -> list[str]:
            return [str(a.get(key) or "") for a in src if _SAFE_INSTALL_PKG_RE.fullmatch(str(a.get(key) or ""))]

        apt_u, apt_i = _pk(upd_apps, "apt"), _pk(ins_apps, "apt")
        dnf_u, dnf_i = _pk(upd_apps, "dnf"), _pk(ins_apps, "dnf")
        pac_u, pac_i = _pk(upd_apps, "pacman"), _pk(ins_apps, "pacman")
        zyp_u, zyp_i = _pk(upd_apps, "zypper"), _pk(ins_apps, "zypper")
        apk_u, apk_i = _pk(upd_apps, "apk"), _pk(ins_apps, "apk")
        flp_u, flp_i = _pk(upd_apps, "flatpak"), _pk(ins_apps, "flatpak")
        snp_u, snp_i = _pk(upd_apps, "snap"), _pk(ins_apps, "snap")
        if not any((apt_u, apt_i, dnf_u, dnf_i, pac_u, pac_i, zyp_u, zyp_i, apk_u, apk_i, flp_u, flp_i, snp_u, snp_i)):
            return None

        def update(tool: str, names: list[str], installed: str, run: str, first: str = "") -> str:
            return (f"if command -v {tool} >/dev/null 2>&1; then\n  RAN=1; HAVE=\"\"\n"
                    f"  for p in {' '.join(names)}; do {installed} && HAVE=\"$HAVE $p\"; done\n"
                    f"  if [ -n \"$HAVE\" ]; then ALL=\"$ALL$HAVE\"; {first}{run} || FAIL=1; fi\nfi")

        def install(tool: str, names: list[str], run: str, first: str = "") -> str:
            ns = " ".join(names)
            return (f"if command -v {tool} >/dev/null 2>&1; then\n  RAN=1; ALL=\"$ALL {ns}\"\n"
                    f"  {first}{run} || FAIL=1\nfi")

        sh = ['RAN=0; FAIL=0; ALL=""']
        rpm = 'rpm -q "$p" >/dev/null 2>&1'
        if apt_u:
            sh.append(update("apt-get", apt_u, "dpkg-query -W -f='${Status}' \"$p\" 2>/dev/null | grep -q 'ok installed'",
                             "apt-get install -y -qq --only-upgrade $HAVE", "export DEBIAN_FRONTEND=noninteractive; apt-get update -qq; "))
        if apt_i:
            sh.append(install("apt-get", apt_i, f"apt-get install -y -qq {' '.join(apt_i)}",
                              "export DEBIAN_FRONTEND=noninteractive; apt-get update -qq; "))
        if dnf_u:
            sh.append(update("dnf", dnf_u, rpm, "dnf upgrade -y -q $HAVE"))
            sh.append("if ! command -v dnf >/dev/null 2>&1; then\n" + update("yum", dnf_u, rpm, "yum update -y -q $HAVE") + "\nfi")
        if dnf_i:
            sh.append(install("dnf", dnf_i, f"dnf install -y -q {' '.join(dnf_i)}"))
            sh.append("if ! command -v dnf >/dev/null 2>&1; then\n" + install("yum", dnf_i, f"yum install -y -q {' '.join(dnf_i)}") + "\nfi")
        if pac_u:
            sh.append(update("pacman", pac_u, 'pacman -Qq "$p" >/dev/null 2>&1', "pacman -Sy --noconfirm --needed $HAVE"))
        if pac_i:
            sh.append(install("pacman", pac_i, f"pacman -Sy --noconfirm --needed {' '.join(pac_i)}"))
        if zyp_u:
            sh.append(update("zypper", zyp_u, rpm, "{ zypper --non-interactive update $HAVE || [ $? -ge 100 ]; }"))
        if zyp_i:
            sh.append(install("zypper", zyp_i, f"{{ zypper --non-interactive install {' '.join(zyp_i)} || [ $? -ge 100 ]; }}"))
        if apk_u:
            sh.append(update("apk", apk_u, 'apk info -e "$p" >/dev/null 2>&1', "apk upgrade --no-cache $HAVE"))
        if apk_i:
            sh.append(install("apk", apk_i, f"apk add --no-cache {' '.join(apk_i)}"))
        if flp_u:
            sh.append(update("flatpak", flp_u, 'flatpak info "$p" >/dev/null 2>&1', "flatpak update -y --noninteractive $HAVE"))
        if flp_i:
            sh.append(install("flatpak", flp_i, f"flatpak install -y --noninteractive {' '.join(flp_i)}"))
        if snp_u:
            sh.append(update("snap", snp_u, 'snap list "$p" >/dev/null 2>&1', "snap refresh $HAVE"))
        if snp_i:
            sh.append(install("snap", snp_i, f"for p in {' '.join(snp_i)}; do snap list \"$p\" >/dev/null 2>&1 && snap refresh \"$p\" || snap install \"$p\"; done"))
        sh.append('if [ "$RAN" -eq 0 ]; then echo "No package manager here that these apps are known for: nothing to do."; exit 0; fi')
        sh.append('if [ "$FAIL" -ne 0 ]; then echo "Not everything could be updated:$ALL" >&2; exit 1; fi')
        sh.append('if [ -n "$ALL" ]; then echo "Updated where needed:$ALL"; else echo "None of the apps are installed."; fi')
        return "bash", "\n".join(sh) + "\n"
    return None


def set_agent_app_patch_skip(data_dir: Path, agent_id: str, skip: bool, actor: str = "admin") -> dict[str, Any]:
    """Leave one endpoint out of third-party app auto-updates (e.g. a server with pinned versions)."""
    with _STATE_LOCK:
        st = _load_state(data_dir)
        ag = st.get("agents", {}).get(agent_id)
        if not ag:
            return {"ok": False, "error": "Unknown agent"}
        ag["app_patch_skip"] = bool(skip)
        _save_state(data_dir, st)
    _append_audit(data_dir, {"action": "app_patch_skip_set", "agent_id": agent_id, "skip": bool(skip), "actor": actor})
    return {"ok": True, "app_patch_skip": bool(skip)}


def dispatch_app_patching(data_dir: Path, apps: list[dict[str, Any]], actor: str = "app-patching", agent_ids: set[str] | None = None) -> dict[str, Any]:
    """Send the third-party app update/install script to every matching online endpoint that allows remote execution."""
    with _STATE_LOCK:
        st = _load_state_ro(data_dir)
        agents = [dict(a) for a in (st.get("agents") or {}).values()]
    sent, skipped = [], 0
    for ag in agents:
        if agent_ids is not None and str(ag.get("agent_id")) not in agent_ids:
            continue
        # A queued command would run whenever the endpoint comes back, also outside the maintenance window.
        online = time.time() - float(ag.get("last_seen_ts") or 0) <= ONLINE_GRACE_SEC
        if ag.get("revoked") or not online or not (ag.get("capabilities") or {}).get("remote_exec") or ag.get("app_patch_skip"):
            skipped += 1
            continue
        matched_apps = [a for a in apps if app_matches_agent(a, ag, st)]
        if not matched_apps:
            skipped += 1
            continue
        built = build_app_patch_script(os_kind(ag.get("os")), matched_apps)
        if not built:
            skipped += 1
            continue
        shell, script = built
        r = dispatch_signed_command(data_dir, str(ag.get("agent_id")), script, shell=shell, script_name="[App patching] Update third-party apps",
                                    timeout_sec=3600, actor=actor, inject_sdk=False)
        if r.get("ok"):
            sent.append(str(ag.get("hostname") or ag.get("agent_id")))
        else:
            skipped += 1
    return {"ok": True, "sent": len(sent), "skipped": skipped, "endpoints": sent[:50]}


def run_app_patching_dry_or_live(data_dir: Path, os_target: str = "windows", dry_run: bool = True, actor: str = "admin",
                                 agent_ids: set[str] | None = None, rules: Any = None, apps: Any = None) -> dict[str, Any]:
    """Dry run: the script each OS would get. Live: send it to every matching online endpoint with remote execution.
    rules / apps: override what is saved for this single run or preview."""
    pol = get_app_patching_policy(data_dir)
    cur_apps = pol["apps"]
    if isinstance(apps, list):
        built_in = {a["id"]: a for a in DEFAULT_THIRD_PARTY_APPS}
        used: set[str] = set()
        parsed: list[dict[str, Any]] = []
        for raw_app in apps:
            if not isinstance(raw_app, dict):
                continue
            norm, err = _normalize_app(raw_app, built_in, used, strict=True)
            if err:
                return {"ok": False, "error_key": "apErrPkg", "error": err}
            if norm:
                used.add(norm["id"])
                parsed.append(norm)
        cur_apps = parsed
    pol["apps"] = _with_rules(cur_apps, rules)
    allowed_apps = [a for a in pol["apps"] if str(a.get("rule") or "allow") != "block"]
    base = {"ok": True, "dry_run": bool(dry_run), "allowed_count": len(allowed_apps), "blocked_count": len(pol["apps"]) - len(allowed_apps)}
    if dry_run:
        scripts = {}
        for kind in ("windows", "macos", "linux"):
            built = build_app_patch_script(kind, allowed_apps)
            scripts[kind] = built[1] if built else ""
        ost = str(os_target or "windows").lower()
        key = "windows" if ost.startswith("win") else ("macos" if ost.startswith("mac") else "linux")
        return {**base, "os": key, "scripts": scripts, "commands": [ln for ln in scripts[key].splitlines() if ln.strip()]}
    res = dispatch_app_patching(data_dir, allowed_apps, actor=actor, agent_ids=agent_ids)
    executed_at = now_iso()
    if agent_ids is None:  # a run for some customers is not the run of the schedule
        with _LOCK:
            _save(data_dir, {**get_app_patching_policy(data_dir), "last_run_at": executed_at, "last_run_result": {"sent": res.get("sent", 0), "skipped": res.get("skipped", 0)}})
    return {**base, **res, "executed_at": executed_at}


_DOW = {"mon": 0, "tue": 1, "wed": 2, "thu": 3, "fri": 4, "sat": 5, "sun": 6}


def _app_patch_last_window(window: str, cadence: str, now: datetime.datetime) -> datetime.datetime | None:
    """The most recent start of the maintenance window ("Sun 03:00" weekly, "03:00" daily), server local time."""
    m = re.match(r"^\s*(?:([A-Za-z]{3})[a-z]*\s+)?(\d{1,2}):(\d{2})\s*$", window or "")
    if not m:
        return None
    hh, mm = int(m.group(2)), int(m.group(3))
    if hh > 23 or mm > 59 or (m.group(1) and m.group(1).lower()[:3] not in _DOW):
        return None
    cand = now.replace(hour=hh, minute=mm, second=0, microsecond=0)
    if cadence == "daily" or not m.group(1):
        return cand if cand <= now else cand - datetime.timedelta(days=1)
    dow = _DOW.get(m.group(1).lower()[:3])
    if dow is None:
        return None
    cand -= datetime.timedelta(days=(cand.weekday() - dow) % 7)
    return cand if cand <= now else cand - datetime.timedelta(days=7)


def evaluate_due_app_patching(data_dir: Path) -> dict[str, Any] | None:
    """Called from the scheduler loop: run once per maintenance window while the policy is enabled."""
    raw = read_json(data_dir / "v62_app_patching.json", {})
    if not isinstance(raw, dict) or not raw or not raw.get("enabled"):
        return None  # never configured, or switched off
    pol = get_app_patching_policy(data_dir)
    now = datetime.datetime.now()
    start = _app_patch_last_window(pol["maintenance_window"], pol["cadence"], now)
    if not start or now - start > datetime.timedelta(hours=2):
        return None  # only inside the first two hours of the window
    try:
        last = datetime.datetime.fromisoformat(str(pol.get("last_run_at") or "").replace("Z", "+00:00"))
        if last.tzinfo:
            last = last.astimezone().replace(tzinfo=None)
        if last >= start:
            return None
    except ValueError:
        pass
    return run_app_patching_dry_or_live(data_dir, dry_run=False, actor="app-patching schedule")


# --- routes --------------------------------------------------------------------------------------------------------

def _route_policy(req: Any) -> None:
    req.send(200, get_app_patching_policy(req.data_dir))


def _route_policy_save(req: Any) -> None:
    body = req.body()
    if scoped_agent_ids(req) is not None:
        req.send(403, {"ok": False, "error_key": "apErrScope", "error": "This schedule is for the endpoints of all customers. Your role is limited to some of them."})
        return
    req.send_result(save_app_patching_policy(req.data_dir, body))


def _route_run(req: Any) -> None:
    body = req.body(allow_empty=True)
    if body.get("dry_run", True) is not False:
        req.send_result(run_app_patching_dry_or_live(req.data_dir, os_target=str(body.get("os") or "windows"), rules=body.get("rules"), apps=body.get("apps")))
    elif who := confirmed_actor(req, body):
        req.send_result(run_app_patching_dry_or_live(req.data_dir, dry_run=False, actor=who, agent_ids=scoped_agent_ids(req), rules=body.get("rules"), apps=body.get("apps")))


ROUTES = [
    ("GET",  "/api/v62/app-patching/policy", _route_policy, "rmm"),
    ("POST", "/api/v62/app-patching/policy", _route_policy_save, "rmm"),
    ("POST", "/api/v62/app-patching/run",    _route_run, "rmm"),
]
