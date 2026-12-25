"""Scheduled configuration backups: a thread of its own runs them, and tells when one fails or finds a change."""
from __future__ import annotations

import concurrent.futures
import lannoc_config_backup as _cfgstore
import secrets
import threading
import time
from pathlib import Path
from typing import Any, Callable

from lannoc_common import KeyedError, now_iso as _now_iso, number_between, read_json as _read_json, secret_for, SECRET_MASK, to_float, write_json as _write_json
from lannoc_config_capture import backup_device_config
from lannoc_common import validate_ipv4

_SCHEDULES_LOCK = threading.RLock()  # around every change of config_schedules.json, never around a backup
_RUNNING_BACKUPS: set[tuple[str, str]] = set()
_BACKUPS_AT_ONCE = 4
_SCHEDULE_CHECK_SEC = 60
_RETRY_AFTER_SEC = (900, 3600)  # when a device does not answer; then the next try is at its usual time
_SCHEDULE_KINDS = ("routeros_rest", "routeros", "ssh")


def _read_schedules(data_dir: Path) -> list[dict[str, Any]]:
    return [r for r in _read_json(data_dir / "config_schedules.json", [], list) if isinstance(r, dict)]


def _write_schedules(data_dir: Path, rows: list[dict[str, Any]]) -> None:
    _write_json(data_dir / "config_schedules.json", rows)


def _next_backup(r: dict[str, Any]) -> float:
    last, every = to_float(r.get("lastRunTs")) or 0, (to_float(r.get("intervalHours")) or 24) * 3600
    fails = int(to_float(r.get("failCount")) or 0)
    if 0 < fails <= len(_RETRY_AFTER_SEC) and r.get("retrySoon"):
        every = min(every, _RETRY_AFTER_SEC[fails - 1])
    return last + every


def get_config_schedules(data_dir: Path, include_secrets: bool = False) -> list[dict[str, Any]]:
    rows = _read_schedules(data_dir)
    if include_secrets:
        return rows
    out = []
    for r in rows:
        pw = str(r.get("password") or "")
        out.append({**r, "password": "", "hasPassword": bool(pw), "passwordMasked": (pw if pw.startswith("${") else SECRET_MASK) if pw else "",
                    "nextRunTs": int(_next_backup(r)) if r.get("enabled", True) else 0})
    return out


def _checked_schedule(r: dict[str, Any], prev: dict[str, Any]) -> dict[str, Any]:
    """The schedule to save. What r does not name stays as it is in prev."""
    new = {"kind": "routeros_rest", "username": "admin", "port": 22, "intervalHours": 24, "alertOnDrift": True, "enabled": True, **prev,
           **{k: r[k] for k in ("nodeId", "label", "ip", "kind", "username", "port", "intervalHours", "alertOnDrift", "enabled") if k in r}}
    ip = validate_ipv4(str(new.get("ip") or ""))
    if new["kind"] not in _SCHEDULE_KINDS:
        raise ValueError(f"kind must be one of {_SCHEDULE_KINDS}")
    typed = str(r.get("password") or "")
    if r.get("clearPassword") is True:
        typed = ""
    elif not typed:
        typed = secret_for("", prev.get("password"), f"ssh://{ip}", f"ssh://{prev.get('ip')}")
    return {**new, "ip": ip, "password": typed, "id": str(prev.get("id") or r.get("id") or secrets.token_hex(4)),
            "nodeId": str(new.get("nodeId") or ip), "label": str(new.get("label") or "")[:120], "username": str(new.get("username") or "admin"),
            "port": int(number_between("Port", new.get("port") or 22, 1, 65535)),
            "intervalHours": int(number_between("Hours", new["intervalHours"], 1, 720)),
            "alertOnDrift": bool(new["alertOnDrift"]), "enabled": bool(new["enabled"])}


def save_config_schedule(data_dir: Path, r: dict[str, Any]) -> dict[str, Any]:
    """Adds a schedule or changes the one with the same id. A device has one: another for it takes the place of the first."""
    with _SCHEDULES_LOCK:
        rows = _read_schedules(data_dir)
        prev = next((x for x in rows if r.get("id") and x.get("id") == r["id"]), None)
        device = _cfgstore.device_dir_name(str(r.get("nodeId") or r.get("ip") or (prev or {}).get("nodeId") or ""))
        same = [x for x in rows if x is prev or _cfgstore.device_dir_name(str(x.get("nodeId") or x.get("ip") or "")) == device]
        new = _checked_schedule(r, prev or (same[0] if same else {}))
        at = rows.index(same[0]) if same else len(rows)
        rows = [x for x in rows if not any(x is y for y in same)]
        rows.insert(at, new)
        _write_schedules(data_dir, rows)
        return new


def delete_config_schedule(data_dir: Path, schedule_id: str) -> None:
    with _SCHEDULES_LOCK:
        _write_schedules(data_dir, [x for x in _read_schedules(data_dir) if str(x.get("id")) != schedule_id])


def save_config_schedules(data_dir: Path, incoming: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The whole list at once, as scripts use it."""
    with _SCHEDULES_LOCK:
        existing = {str(x["id"]): x for x in _read_schedules(data_dir) if x.get("id")}
        _write_schedules(data_dir, [_checked_schedule(r, existing.get(str(r.get("id") or ""), {})) for r in incoming if isinstance(r, dict)])
    return get_config_schedules(data_dir)


def run_due_config_backups(data_dir: Path, alert_cb: Callable[..., Any] | None = None, only: str = "") -> dict[str, Any]:
    """Runs the backups whose time has come, a few at once, or the one named by only. Answers when they are done."""
    now, home = time.time(), str(Path(data_dir).resolve())
    with _SCHEDULES_LOCK:
        rows = _read_schedules(data_dir)
        due = [r for r in rows if (str(r.get("id")) == only if only else r.get("enabled", True) and _next_backup(r) <= now)]
        if only and not due:
            raise KeyedError("cfgErrGone", "This schedule is no longer there. Open the page again.")
        due = [r for r in due if (home, str(r.get("id"))) not in _RUNNING_BACKUPS]
        _RUNNING_BACKUPS.update((home, str(r.get("id"))) for r in due)
    done: list[str] = []
    if due:
        with concurrent.futures.ThreadPoolExecutor(max_workers=_BACKUPS_AT_ONCE, thread_name_prefix="config-backup") as pool:
            done = list(pool.map(lambda r: _run_schedule(data_dir, home, r, None if only else alert_cb, alert_cb), due))
    return {"ok": True, "ran": len(done) - done.count("failed"), "failed": done.count("failed"), "drifts": done.count("changed")}


def _run_schedule(data_dir: Path, home: str, r: dict[str, Any], alert_failed: Callable[..., Any] | None, alert_changed: Callable[..., Any] | None) -> str:
    """One backup. Only what it found out is written into the schedule, which may have been changed or removed meanwhile."""
    started, name = time.time(), str(r.get("label") or r.get("ip") or r.get("nodeId") or "")
    try:
        try:
            res = backup_device_config(data_dir, str(r.get("nodeId") or ""), str(r.get("ip") or ""), str(r.get("kind") or "routeros_rest"),
                                       str(r.get("username") or "admin"), str(r.get("password") or ""), int(to_float(r.get("port")) or 22))
        except Exception as exc:
            res = KeyedError("v60WrFailed", f"{name} did not answer: {exc}", {"vendor": name, "detail": str(exc)}).refusal()
        found: dict[str, Any] = {"lastRunTs": int(started)}
        changed = False
        if res.get("ok"):
            old = _cfgstore.read_snapshot(data_dir, res["nodeId"], str(r.get("lastFile") or ""))
            new = _cfgstore.read_snapshot(data_dir, res["nodeId"], res["file"]) or ""
            changed = old is not None and _cfgstore.comparable_lines(old) != _cfgstore.comparable_lines(new)
            found.update(lastOkTs=int(started), lastFile=res["file"], lastError=None, failCount=0, retrySoon=False, failAlerted=False)
            if changed:
                found["lastChangeTs"] = int(started)
        with _SCHEDULES_LOCK:
            rows = _read_schedules(data_dir)
            cur = next((x for x in rows if x.get("id") == r.get("id")), None)
            if cur is None:
                return "ok" if res.get("ok") else "failed"
            if not res.get("ok"):
                # Another try with a wrong password could lock the account, so only a device that did not answer is asked again soon.
                soon = res.get("error_key") == "v60WrFailed"
                fails = int(to_float(cur.get("failCount")) or 0) + 1
                tell = bool(alert_failed) and not cur.get("failAlerted") and (fails > 1 or not soon)
                found.update(lastError={k: res[k] for k in ("error", "error_key", "error_params") if k in res}, failCount=fails, retrySoon=soon,
                             failAlerted=bool(cur.get("failAlerted")) or tell)
            cur.update(found)
            cur.pop("lastHash", None)  # of versions up to 5.30: it counted the time of the export as a change
            _write_schedules(data_dir, rows)
        if not res.get("ok"):
            if tell and alert_failed:
                alert_failed("backup_failed", str(r.get("nodeId") or ""), name, f"The configuration backup of {name} failed: {res.get('error')}", _now_iso())
            return "failed"
        if changed and cur.get("alertOnDrift", True) and alert_changed:
            alert_changed("config_changed", str(r.get("nodeId") or ""), name, f"The configuration of {name} changed ({res['file']})", _now_iso())
        return "changed" if changed else "ok"
    finally:
        with _SCHEDULES_LOCK:
            _RUNNING_BACKUPS.discard((home, str(r.get("id"))))


_schedules_started = False


def start_config_backup_scheduler(data_dir: Path, stop: threading.Event, notify: Callable[..., Any] | None = None, log: Callable[[str], None] = print) -> None:
    global _schedules_started
    if _schedules_started:
        return
    _schedules_started = True

    def loop() -> None:
        while not stop.wait(_SCHEDULE_CHECK_SEC):
            try:
                run_due_config_backups(data_dir, notify)
            except Exception as exc:
                log(f"Scheduled configuration backups failed: {exc}")

    threading.Thread(target=loop, name="config-backup-scheduler", daemon=True).start()
