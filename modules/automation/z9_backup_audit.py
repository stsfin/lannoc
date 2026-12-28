"""3-2-1 backup check and the restore drill: read what the backup features themselves recorded, and open the files."""
from __future__ import annotations

import datetime as _dt
import json
import sqlite3
import urllib.parse
from pathlib import Path
from typing import Any

from z9_common import DAMAGED_MARK, now_iso

_WEEK_H = 192.0  # a week and a day


def _age_hours(stamp: Any) -> float | None:
    try:
        at = _dt.datetime.fromisoformat(str(stamp or "").replace("Z", "+00:00"))
    except ValueError:
        return None
    at = at if at.tzinfo else at.astimezone()
    return max(0.0, round((_dt.datetime.now(_dt.timezone.utc) - at).total_seconds() / 3600, 1))


def _row(name_key: str, name: str, tier_key: str, tier: str, status: str, detail_key: str, detail: str, **params: Any) -> dict[str, Any]:
    for k, v in params.items():
        detail = detail.replace("{" + k + "}", str(v))
    return {"nameKey": name_key, "name": name, "tierKey": tier_key, "tier": tier, "status": status,
            "detailKey": detail_key, "detail": detail, "detailParams": params}


def _last(hours: float | None, limit: float) -> tuple[Any, ...]:
    if hours is None:
        return "warn", "backupAuditNever", "Switched on, but nothing is saved yet"
    return ("ok", "backupAuditLast", "Last one {hours} h ago") if hours <= limit else ("warn", "backupAuditOld", "Too old: {hours} h ago")


def _read(path: Path) -> dict[str, Any] | None:
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
        return data if isinstance(data, dict) else None
    except (OSError, ValueError):
        return None


def _snapshots(data_dir: Path) -> list[Path]:
    d = data_dir / "backups"
    return sorted(d.glob("topology-v*.json"), key=lambda p: p.stat().st_mtime, reverse=True) if d.is_dir() else []


def _hours_setting(saved: dict[str, Any], key: str) -> float:
    try:
        return float(saved.get(key) or 0)
    except (TypeError, ValueError):
        return 0.0


def build_backup_audit(saved: dict[str, Any], data_dir: Path) -> dict[str, Any]:
    """Three copies, in two places, one of them off-site. Only a copy that was really made counts."""
    from z9_backup_offsite import load_offsite_config
    from z9_gdrive_backup import auto_backup_status, drive_settings
    from z9_git_backup import get_git_backup_config
    d, saved = Path(data_dir), saved or {}
    near, far = ("backupAuditCopy2n", "Copy 2 (NAS)"), ("backupAuditCopy3", "Copy 3 (Off-Site)")
    off = ("warn", "caNotSet", "Not set up")

    live = _read(d / "topology.json") is not None and _read(d / "settings.json") is not None
    rows = [_row("backupAuditLive", "Map and settings in use", "backupAuditCopy1", "Copy 1 (Local)", "ok" if live else "missing",
                 *(("backupAuditReadable", "Can be read") if live else ("backupAuditDamaged", "Missing or damaged")))]

    snaps = _snapshots(d)
    every = _hours_setting(saved, "autoBackupHours")
    age = _age_hours(_dt.datetime.fromtimestamp(snaps[0].stat().st_mtime).astimezone().isoformat()) if snaps else None
    rows.append(_row("backupAuditSnap", "Newest map snapshot", "backupAuditCopy2v", "Copy 2 (Versioned)",
                     *(_last(age, max(_WEEK_H, every * 2)) if snaps else ("warn", "backupAuditDrNoSnap", "No map snapshots yet")), hours=age))

    git = get_git_backup_config(saved)
    if not git.get("enabled"):
        st: tuple[Any, ...] = off
    elif git.get("lastStatus") == "error":
        st = ("warn", "backupAuditFailed", "The last try failed: {reason}")
    else:  # it pushes when something changed, so an old push is fine
        st = _last(_age_hours(git.get("lastPushAt")) if git.get("lastStatus") == "ok" else None, float("inf"))
    rows.append(_row("backupAuditGit", "Git Config & Topology History", *far, *st, hours=_age_hours(git.get("lastPushAt")), reason=str(git.get("lastError") or "")[:160]))

    every, last = _hours_setting(saved, "cloudAutoBackupHours"), auto_backup_status(d)
    drive = drive_settings(d, saved)
    if not drive.get("refreshToken") and not drive.get("accessToken"):
        st = off
    elif not every:
        st = ("warn", "backupAuditManual", "Set up, but not on a schedule")
    elif last and not last["ok"]:
        st = ("warn", "backupAuditFailed", "The last try failed: {reason}")
    else:
        st = _last(_age_hours(last["at"]) if last else None, every * 2)
    rows.append(_row("backupAuditGdrive", "Google Drive Off-Site Sync", *far, *st, hours=_age_hours((last or {}).get("at")), reason=str((last or {}).get("error") or "")[:160]))

    cfg = load_offsite_config(d)
    here = cfg.get("target_type") == "local_folder"  # a folder or a mounted NAS: another place, but not off-site
    if not cfg.get("enabled"):
        st = off
    elif cfg.get("last_sync_ok") is False:
        st = ("warn", "backupAuditFailed", "The last try failed: {reason}")
    else:
        st = _last(_age_hours(cfg.get("last_sync_at")), _WEEK_H)
    rows.append(_row("backupAuditOffsite", "Encrypted backup to another place", *(near if here else far), *st,
                     hours=_age_hours(cfg.get("last_sync_at")), reason=str(cfg.get("last_sync_error") or "")[:160]))

    good = [r["status"] == "ok" for r in rows]
    away = good[2] or good[3] or (good[4] and not here)
    rules = {"copies": sum(good) >= 3, "places": good[0] and any(good[2:]), "offsite": away}
    met = sum(rules.values())
    for kept in sorted(d.glob(f"*{DAMAGED_MARK}*")):  # Z9 could not read these data files and went on without their data
        rows.append(_row("", kept.name.split(DAMAGED_MARK)[0], "backupAuditCopy1", "Copy 1 (Local)", "missing",
                         "backupAuditKept", "Was damaged. The damaged file is kept as {file}", file=kept.name))
    return {"ok": True, "score": round(100 * met / 3), "grade": ("C", "C", "B", "A+")[met], "rules": rules, "checks": rows}


def run_dr_backup_drill(saved: dict[str, Any], data_dir: Path) -> dict[str, Any]:
    """Opens the files a restore needs. It changes nothing, and does not fetch the copies kept elsewhere."""
    d = Path(data_dir)
    checks: list[dict[str, Any]] = []

    def add(name: str, ok: bool, key: str, detail: str, name_key: str = "", **params: Any) -> None:
        r = _row(name_key, name, "", "", "", key, detail, **params)
        checks.append({"name": name, "nameKey": name_key, "ok": ok, "detail": r["detail"], "detailKey": key, "detailParams": params})

    def devices(name: str, path: Path, name_key: str = "") -> None:
        data = _read(path)
        if data is None or not isinstance(data.get("nodes"), list):
            add(name, False, "backupAuditDamaged", "Missing or damaged", name_key)
        else:
            add(name, True, "backupAuditDrSnap", "{file}, devices: {count}", name_key, file=path.name, count=len(data["nodes"]))

    devices("topology.json", d / "topology.json")
    ok = _read(d / "settings.json") is not None
    add("settings.json", ok, *(("backupAuditReadable", "Can be read") if ok else ("backupAuditDamaged", "Missing or damaged")))
    snaps = _snapshots(d)
    if snaps:
        devices("Newest map snapshot", snaps[0], "backupAuditSnap")
    else:
        add("Newest map snapshot", False, "backupAuditDrNoSnap", "No map snapshots yet", "backupAuditSnap")
    for db in sorted(d.glob("*.db")):
        try:  # read-only: the drill must not create or change anything
            conn = sqlite3.connect(f"file:{urllib.parse.quote(db.resolve().as_posix())}?mode=ro", uri=True, timeout=5)
            try:
                res = conn.execute("PRAGMA quick_check(1)").fetchone()
            finally:
                conn.close()
            ok = bool(res) and str(res[0]).lower() == "ok"
        except sqlite3.Error:
            ok = False
        add(db.name, ok, *(("backupAuditReadable", "Can be read") if ok else ("backupAuditDamaged", "Missing or damaged")))

    passed = sum(1 for c in checks if c["ok"])
    score = round(100 * passed / len(checks))
    return {"ok": passed == len(checks), "score": score, "grade": "A+" if score == 100 else ("B" if score >= 66 else "C"),
            "checkedAt": now_iso(), "checks": checks}


def _route_audit(req: Any) -> None:
    req.send(200, build_backup_audit(req.settings(), req.data_dir))


def _route_drill(req: Any) -> None:
    req.body(allow_empty=True)
    req.send(200, run_dr_backup_drill(req.settings(), req.data_dir))


ROUTES = [
    ("GET",  "/api/v41/backup-audit", _route_audit, None),
    ("POST", "/api/v50/dr-drill",     _route_drill, None),
]
