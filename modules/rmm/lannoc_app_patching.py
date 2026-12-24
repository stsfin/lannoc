"""Updates of third-party apps on the endpoints: which apps, when, and the run itself."""
from __future__ import annotations

import datetime
import re
import threading
from pathlib import Path
from typing import Any

from lannoc_common import now_iso, read_json, write_json
from lannoc_rmm_endpoint_tools import confirmed_actor, scoped_agent_ids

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


def run_app_patching_dry_or_live(data_dir: Path, os_target: str = "windows", dry_run: bool = True, actor: str = "admin",
                                 agent_ids: set[str] | None = None, rules: Any = None) -> dict[str, Any]:
    """Dry run: the script each OS would get. Live: send it to every online endpoint with remote execution (of agent_ids, when given).
    rules: which apps this one run may update, where it differs from what is saved."""
    from lannoc_rmm_agent import build_app_patch_script, dispatch_app_patching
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
