"""Updates of third-party apps on the endpoints: which apps, when, and the run itself."""
from __future__ import annotations

import datetime
import re
import threading
import time
from pathlib import Path
from typing import Any

from lannoc_common import now_iso, read_json, write_json
from lannoc_rmm_command_queue import dispatch_signed_command
from lannoc_rmm_endpoint_tools import confirmed_actor, scoped_agent_ids
from lannoc_rmm_package_tools import _SAFE_INSTALL_PKG_RE, brew_as_owner_sh, WINGET_RESOLVE_PS
from lannoc_rmm_store import _append_audit, _load_state, _save_state, _STATE_LOCK, ONLINE_GRACE_SEC, os_kind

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


def get_app_patching_policy(data_dir: Path) -> dict[str, Any]:
    """The schedule is off until someone saves it switched on."""
    raw = read_json(data_dir / "v62_app_patching.json", {})
    raw = raw if isinstance(raw, dict) else {}
    built_in = {a["id"]: a for a in DEFAULT_THIRD_PARTY_APPS}
    apps = raw.get("apps") if isinstance(raw.get("apps"), list) and raw.get("apps") else DEFAULT_THIRD_PARTY_APPS
    return {
        "ok": True,
        "enabled": bool(raw.get("enabled", False)),
        "cadence": str(raw.get("cadence") or "weekly"),
        "maintenance_window": str(raw.get("maintenance_window") or "Sun 03:00"),
        # Older versions stored a fixed "cve_urgency" with each app, which no vulnerability data was behind.
        "apps": [{k: v for k, v in {**built_in.get(a.get("id"), {}), **a}.items() if k != "cve_urgency"} for a in apps if isinstance(a, dict)],
        "last_run_at": str(raw.get("last_run_at") or ""),
        "last_run_result": raw.get("last_run_result") if isinstance(raw.get("last_run_result"), dict) else {},
    }


def _with_rules(apps: list[dict[str, Any]], rules: Any) -> list[dict[str, Any]]:
    rules = rules if isinstance(rules, dict) else {}
    return [{**a, "rule": "block" if str(rules.get(a["id"], a.get("rule", "allow"))).lower() == "block" else "allow"} for a in apps]


def _save(data_dir: Path, pol: dict[str, Any]) -> None:
    write_json(data_dir / "v62_app_patching.json", {k: v for k, v in pol.items() if k != "ok"})


def save_app_patching_policy(data_dir: Path, payload: dict[str, Any]) -> dict[str, Any]:
    """What the payload leaves out stays as it is."""
    with _LOCK:
        cur = get_app_patching_policy(data_dir)
        apps = cur["apps"]
        if isinstance(payload.get("rules"), dict):
            apps = _with_rules(apps, payload["rules"])
        elif isinstance(payload.get("apps"), list):
            apps = [a for a in payload["apps"] if isinstance(a, dict) and a.get("id")]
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


_WINGET_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9.+_-]{0,99}$")


def build_app_patch_script(kind: str, apps: list[dict[str, Any]]) -> tuple[str, str] | None:
    """Update the given third-party apps where they are installed (winget/choco, brew, apt/dnf/pacman/zypper/apk/flatpak/snap); None if none apply."""
    if kind == "windows":
        wg_ids = [str(a.get("winget") or "") for a in apps if _WINGET_ID_RE.fullmatch(str(a.get("winget") or ""))]
        ch_ids = [str(a.get("choco") or "") for a in apps if _SAFE_INSTALL_PKG_RE.fullmatch(str(a.get("choco") or ""))]
        if not wg_ids and not ch_ids:
            return None
        lines = [
            WINGET_RESOLVE_PS,
            "$ch = (Get-Command choco -ErrorAction SilentlyContinue).Source",
            "if (-not $wg -and -not $ch) { [Console]::Error.WriteLine('Neither winget nor choco is installed on this endpoint'); exit 1 }",
            "$up = 0; $fail = 0",
        ]
        if wg_ids:
            lst = ",".join("'" + i + "'" for i in wg_ids)
            lines.append(
                "if ($wg) {\n"
                f"  foreach ($id in @({lst})) {{\n"
                "    $out = & $wg upgrade --id $id --exact --silent --accept-package-agreements --accept-source-agreements --disable-interactivity 2>&1 | Out-String\n"
                # -1978335189: no update available; -1978335212: not installed. Neither is a failure.
                "    if ($LASTEXITCODE -eq 0) { $up++; Write-Output \"winget updated: $id\" } elseif ($LASTEXITCODE -in -1978335189, -1978335212) { } else { $fail++; Write-Output \"winget failed: $id ($LASTEXITCODE)\" }\n"
                "  }\n"
                "}"
            )
        if ch_ids:
            clst = ",".join("'" + i + "'" for i in ch_ids)
            lines.append(
                "if ($ch) {\n"
                "  $cInst = @(& $ch list --id-only 2>$null | ForEach-Object { $_.Trim().ToLowerInvariant() })\n"
                f"  foreach ($cid in @({clst})) {{\n"
                "    if ($cInst -contains $cid.ToLowerInvariant()) {\n"
                "      $cout = & $ch upgrade $cid -y --no-progress 2>&1 | Out-String\n"
                "      if ($LASTEXITCODE -eq 0) { $up++; Write-Output \"choco updated: $cid\" } else { $fail++; Write-Output \"choco failed: $cid ($LASTEXITCODE)\" }\n"
                "    }\n"
                "  }\n"
                "}"
            )
        lines.append("Write-Output \"$up app(s) updated, $fail failed.\"")
        lines.append("if ($fail) { exit 1 }")
        return "powershell", "\n".join(lines) + "\n"
    if kind == "macos":
        names = [str(a.get("brew") or "") for a in apps if _SAFE_INSTALL_PKG_RE.fullmatch(str(a.get("brew") or ""))]
        if not names:
            return None
        # brew upgrade fails as a whole on a name that is not installed: only pass the installed ones.
        return "bash", "INST=\"$(\n" + brew_as_owner_sh("list --versions 2>/dev/null || true") + "\n)\" || exit 1\n" + (
            "INST=\"$(printf '%s\\n' \"$INST\" | awk '{print $1}')\"\n"
            "HAVE=\"\"; for n in " + " ".join(names) + "; do printf '%s\\n' \"$INST\" | grep -qx \"$n\" && HAVE=\"$HAVE $n\"; done\n"
            "if [ -z \"$HAVE\" ]; then echo 'None of the apps are installed with Homebrew.'; exit 0; fi\n"
        ) + brew_as_owner_sh("upgrade $HAVE") + "\nRC=$?; [ $RC -eq 0 ] || { echo \"Homebrew could not update everything:$HAVE\" >&2; exit $RC; }\necho \"Updated where needed:$HAVE\""
    if kind == "linux":
        apt_pk = [str(a.get("apt") or "") for a in apps if _SAFE_INSTALL_PKG_RE.fullmatch(str(a.get("apt") or ""))]
        dnf_pk = [str(a.get("dnf") or "") for a in apps if _SAFE_INSTALL_PKG_RE.fullmatch(str(a.get("dnf") or ""))]
        pac_pk = [str(a.get("pacman") or "") for a in apps if _SAFE_INSTALL_PKG_RE.fullmatch(str(a.get("pacman") or ""))]
        zyp_pk = [str(a.get("zypper") or "") for a in apps if _SAFE_INSTALL_PKG_RE.fullmatch(str(a.get("zypper") or ""))]
        apk_pk = [str(a.get("apk") or "") for a in apps if _SAFE_INSTALL_PKG_RE.fullmatch(str(a.get("apk") or ""))]
        flp_pk = [str(a.get("flatpak") or "") for a in apps if _SAFE_INSTALL_PKG_RE.fullmatch(str(a.get("flatpak") or ""))]
        snp_pk = [str(a.get("snap") or "") for a in apps if _SAFE_INSTALL_PKG_RE.fullmatch(str(a.get("snap") or ""))]
        if not any((apt_pk, dnf_pk, pac_pk, zyp_pk, apk_pk, flp_pk, snp_pk)):
            return None
        # Only what is installed is named: apt and dnf update nothing at all when they do not know one of the names.
        def update(tool: str, names: list[str], installed: str, run: str, first: str = "") -> str:
            return (f"if command -v {tool} >/dev/null 2>&1; then\n  RAN=1; HAVE=\"\"\n"
                    f"  for p in {' '.join(names)}; do {installed} && HAVE=\"$HAVE $p\"; done\n"
                    f"  if [ -n \"$HAVE\" ]; then ALL=\"$ALL$HAVE\"; {first}{run} || FAIL=1; fi\nfi")
        sh = ['RAN=0; FAIL=0; ALL=""']
        rpm = 'rpm -q "$p" >/dev/null 2>&1'
        if apt_pk:
            sh.append(update("apt-get", apt_pk, "dpkg-query -W -f='${Status}' \"$p\" 2>/dev/null | grep -q 'ok installed'",
                             "apt-get install -y -qq --only-upgrade $HAVE", "export DEBIAN_FRONTEND=noninteractive; apt-get update -qq; "))
        if dnf_pk:
            sh.append(update("dnf", dnf_pk, rpm, "dnf upgrade -y -q $HAVE"))
            sh.append("if ! command -v dnf >/dev/null 2>&1; then\n" + update("yum", dnf_pk, rpm, "yum update -y -q $HAVE") + "\nfi")
        if pac_pk:
            sh.append(update("pacman", pac_pk, 'pacman -Qq "$p" >/dev/null 2>&1', "pacman -Sy --noconfirm --needed $HAVE"))
        if zyp_pk:  # 100 and up are remarks, such as "restart needed"
            sh.append(update("zypper", zyp_pk, rpm, "{ zypper --non-interactive update $HAVE || [ $? -ge 100 ]; }"))
        if apk_pk:
            sh.append(update("apk", apk_pk, 'apk info -e "$p" >/dev/null 2>&1', "apk upgrade --no-cache $HAVE"))
        if flp_pk:
            sh.append(update("flatpak", flp_pk, 'flatpak info "$p" >/dev/null 2>&1', "flatpak update -y --noninteractive $HAVE"))
        if snp_pk:
            sh.append(update("snap", snp_pk, 'snap list "$p" >/dev/null 2>&1', "snap refresh $HAVE"))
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
    """Send the third-party app update script to every online endpoint that allows remote execution (of agent_ids, when given)."""
    with _STATE_LOCK:
        agents = [dict(a) for a in _load_state(data_dir).get("agents", {}).values()]
    sent, skipped = [], 0
    for ag in agents:
        if agent_ids is not None and str(ag.get("agent_id")) not in agent_ids:
            continue
        # A queued command would run whenever the endpoint comes back, also outside the maintenance window.
        online = time.time() - float(ag.get("last_seen_ts") or 0) <= ONLINE_GRACE_SEC
        if ag.get("revoked") or not online or not (ag.get("capabilities") or {}).get("remote_exec") or ag.get("app_patch_skip"):
            skipped += 1
            continue
        built = build_app_patch_script(os_kind(ag.get("os")), apps)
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
                                 agent_ids: set[str] | None = None, rules: Any = None) -> dict[str, Any]:
    """Dry run: the script each OS would get. Live: send it to every online endpoint with remote execution (of agent_ids, when given).
    rules: which apps this one run may update, where it differs from what is saved."""
    pol = get_app_patching_policy(data_dir)
    pol["apps"] = _with_rules(pol["apps"], rules)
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
        req.send_result(run_app_patching_dry_or_live(req.data_dir, os_target=str(body.get("os") or "windows"), rules=body.get("rules")))
    elif who := confirmed_actor(req, body):
        req.send_result(run_app_patching_dry_or_live(req.data_dir, dry_run=False, actor=who, agent_ids=scoped_agent_ids(req), rules=body.get("rules")))


ROUTES = [
    ("GET",  "/api/v62/app-patching/policy", _route_policy, "rmm"),
    ("POST", "/api/v62/app-patching/policy", _route_policy_save, "rmm"),
    ("POST", "/api/v62/app-patching/run",    _route_run, "rmm"),
]
