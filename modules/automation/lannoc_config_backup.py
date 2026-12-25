"""Device config backup store: one place for every saved running-config / export text.

Used by the NOC config backups (pulled from the device over REST or SSH, also on a schedule),
the config snapshot panel on the Infra tab (pasted by hand) and the MSP config backup API.

Layout under DATA_DIR:
    config_backups/<device dir>/<YYYYmmdd-HHMMSS>[_NN].cfg   one file per snapshot (name = snapshot id)
    config_backups/<device dir>/device.json                  label, vendor, ip, baseline, per-snapshot notes

Older stores (config_backups.json, the MSP state file) are moved in once by the modules that owned
them, through register_migration(); their files are kept, renamed or flagged, never deleted.
"""
from __future__ import annotations

import datetime
import difflib
import hashlib
import re
import threading
from pathlib import Path
from typing import Any, Callable

from lannoc_common import no_permission, read_json, write_json

_LOCK = threading.RLock()
_FILE_RE = re.compile(r"^[A-Za-z0-9_-]+\.cfg$")
# Lines that a device writes anew into every export: the time of the export or of the last change.
_NOT_CONFIG = re.compile(r"^\s*([#!;].*\d{1,2}:\d{2}|ntp clock-period\b|Current configuration\s*:)", re.I)
_MIGRATIONS: list[Callable[[Path], None]] = []
_MIGRATED_FNS: set[tuple[str, Callable[[Path], None]]] = set()


# ── naming ──────────────────────────────────────────────────────────────────

def device_dir_name(device_id: str) -> str:
    """The folder name for a device. The one rule every caller uses (letters, digits, _ and -)."""
    return re.sub(r"[^a-zA-Z0-9_-]", "_", str(device_id or "")).strip("_")


def _base(data_dir: Path) -> Path:
    return Path(data_dir) / "config_backups"


def _device_dir(data_dir: Path, device_id: str) -> Path | None:
    name = device_dir_name(device_id)
    if not name:
        return None
    with _LOCK:  # on Windows a path can resolve differently while another thread makes the folder
        base = _base(data_dir).resolve()
        d = (base / name).resolve()
    return d if d.is_relative_to(base) and d != base else None


def _file_ts(name: str) -> str:
    """ISO time from a snapshot file name (UTC), or '' if the name carries none."""
    m = re.match(r"^(\d{8})-(\d{6})", name)
    if not m:
        return ""
    try:
        dt = datetime.datetime.strptime(m.group(1) + m.group(2), "%Y%m%d%H%M%S")
        return dt.strftime("%Y-%m-%dT%H:%M:%SZ")
    except ValueError:
        return ""


def _parse_ts(ts: str | None) -> datetime.datetime:
    if ts:
        try:
            dt = datetime.datetime.fromisoformat(str(ts).replace("Z", "+00:00"))
            return dt.astimezone(datetime.timezone.utc) if dt.tzinfo else dt.replace(tzinfo=datetime.timezone.utc)
        except ValueError:
            pass
    return datetime.datetime.now(datetime.timezone.utc)


# ── migrations ──────────────────────────────────────────────────────────────

def register_migration(fn: Callable[[Path], None]) -> None:
    """Older stores register a one-time import here. Each runs once per data folder per process
    and must itself be safe to run again (it marks its source as moved)."""
    if fn not in _MIGRATIONS:
        _MIGRATIONS.append(fn)


def _ensure_migrated(data_dir: Path) -> None:
    key = str(Path(data_dir).resolve())
    pending = [fn for fn in _MIGRATIONS if (key, fn) not in _MIGRATED_FNS]
    if not pending:
        return
    with _LOCK:
        for fn in pending:
            if (key, fn) in _MIGRATED_FNS:
                continue
            _MIGRATED_FNS.add((key, fn))  # before running: the import itself writes through this store
            try:
                fn(Path(data_dir))
            except Exception as exc:
                print(f"[config-backup] migration {getattr(fn, '__name__', fn)} failed: {exc}", flush=True)



# ── device metadata ─────────────────────────────────────────────────────────

def _meta_path(d: Path) -> Path:
    return d / "device.json"


def _read_meta(d: Path) -> dict[str, Any]:
    return read_json(_meta_path(d), {}, dict)


def _write_meta(d: Path, meta: dict[str, Any]) -> None:
    write_json(_meta_path(d), meta)


def get_device(data_dir: Path, device_id: str) -> dict[str, Any]:
    """Device info: id as first saved, label, vendor, ip and baseline snapshot ('' if none set)."""
    _ensure_migrated(data_dir)
    d = _device_dir(data_dir, device_id)
    meta = _read_meta(d) if d else {}
    did = str(meta.get("deviceId") or device_id or "")
    return {
        "deviceId": did,
        "dir": d.name if d else "",
        "label": str(meta.get("label") or did),
        "vendor": str(meta.get("vendor") or "generic"),
        "ip": str(meta.get("ip") or ""),
        "baseline": str(meta.get("baseline") or ""),
    }


def update_device(data_dir: Path, device_id: str, **fields: Any) -> None:
    """Sets label / vendor / ip / baseline; empty values leave the old one."""
    _ensure_migrated(data_dir)
    d = _device_dir(data_dir, device_id)
    if not d:
        return
    with _LOCK:
        meta = _read_meta(d)
        meta.setdefault("deviceId", str(device_id))
        for k in ("label", "vendor", "ip", "baseline"):
            v = fields.get(k)
            if v:
                meta[k] = str(v)
        _write_meta(d, meta)


# ── snapshots ───────────────────────────────────────────────────────────────

def save_snapshot(
    data_dir: Path,
    device_id: str,
    content: str,
    *,
    ts: str | None = None,
    actor: str = "",
    note: str = "",
    legacy_id: str = "",
) -> dict[str, Any]:
    """Stores one snapshot. Returns {ok, dir, file, ts, bytes, sha256, lines}."""
    _ensure_migrated(data_dir)
    d = _device_dir(data_dir, device_id)
    if not d:
        return {"ok": False, "error": "Invalid device ID"}
    dt = _parse_ts(ts)
    stem = dt.strftime("%Y%m%d-%H%M%S")
    data = str(content).encode("utf-8")
    with _LOCK:
        d.mkdir(parents=True, exist_ok=True)
        name, n = f"{stem}.cfg", 1
        while (d / name).exists():  # same second: _02, _03 ... sorts after the first
            n += 1
            name = f"{stem}_{n:02d}.cfg"
        (d / name).write_bytes(data)
        meta = _read_meta(d)
        meta.setdefault("deviceId", str(device_id))
        info = {"ts": dt.strftime("%Y-%m-%dT%H:%M:%SZ")}
        if actor:
            info["actor"] = str(actor)[:80]
        if note:
            info["note"] = str(note)[:200]
        if legacy_id:
            info["legacyId"] = str(legacy_id)[:40]
        meta.setdefault("snapshots", {})[name] = info
        _write_meta(d, meta)
    return {
        "ok": True, "dir": d.name, "file": name, "ts": info["ts"],
        "bytes": len(data), "sha256": hashlib.sha256(data).hexdigest(), "lines": len(str(content).splitlines()),
    }


def list_snapshots(data_dir: Path, device_id: str, with_hash: bool = False) -> list[dict[str, Any]]:
    """Snapshots of one device, newest first: {id, ts, bytes, actor, note, legacyId[, sha256, lines]}."""
    _ensure_migrated(data_dir)
    d = _device_dir(data_dir, device_id)
    if not d or not d.is_dir():
        return []
    meta = (_read_meta(d).get("snapshots") or {})
    out = []
    for p in sorted(d.glob("*.cfg"), key=lambda p: p.name, reverse=True):
        if not _FILE_RE.match(p.name):
            continue
        info = meta.get(p.name) if isinstance(meta.get(p.name), dict) else {}
        row = {
            "id": p.name,
            "ts": str(info.get("ts") or _file_ts(p.name)),
            "bytes": p.stat().st_size,
            "actor": str(info.get("actor") or ""),
            "note": str(info.get("note") or ""),
            "legacyId": str(info.get("legacyId") or ""),
        }
        if with_hash:
            raw = p.read_bytes()
            row["sha256"] = hashlib.sha256(raw).hexdigest()
            row["lines"] = len(raw.decode("utf-8", errors="replace").splitlines())
        out.append(row)
    return out


def find_snapshot(data_dir: Path, device_id: str, snap_id: str) -> str:
    """Snapshot id for a file name or an id from the old MSP store; '' if none matches."""
    sid = str(snap_id or "").strip()
    if not sid:
        return ""
    for s in list_snapshots(data_dir, device_id):
        if sid in (s["id"], s["legacyId"]):
            return s["id"]
    return ""


def read_snapshot(data_dir: Path, device_id: str, snap_id: str) -> str | None:
    _ensure_migrated(data_dir)
    d = _device_dir(data_dir, device_id)
    name = Path(str(snap_id or "")).name
    if not d or not _FILE_RE.match(name):
        return None
    p = (d / name).resolve()
    if not p.is_relative_to(d) or not p.is_file():
        return None
    return p.read_text(encoding="utf-8", errors="replace")


def snapshot_hash(data_dir: Path, device_id: str, snap_id: str) -> str:
    txt = read_snapshot(data_dir, device_id, snap_id)
    return hashlib.sha256(txt.encode("utf-8")).hexdigest() if txt is not None else ""


def comparable_lines(text: str) -> list[str]:
    """The configuration without what differs in every export, to see whether something really changed."""
    return [ln.rstrip() for ln in text.splitlines() if not _NOT_CONFIG.match(ln)]


def list_devices(data_dir: Path) -> list[dict[str, Any]]:
    """Every device with at least one snapshot: get_device() fields plus count."""
    _ensure_migrated(data_dir)
    base = _base(data_dir)
    out = []
    if not base.is_dir():
        return out
    for d in sorted(base.iterdir(), key=lambda p: p.name.lower()):
        if not d.is_dir():
            continue
        count = sum(1 for p in d.glob("*.cfg") if _FILE_RE.match(p.name))
        if not count:
            continue
        meta = _read_meta(d)
        dev = get_device(data_dir, str(meta.get("deviceId") or d.name))
        dev["count"] = count
        out.append(dev)
    return out


def unified_diff(text_a: str, text_b: str, name_a: str, name_b: str) -> list[str]:
    return list(difflib.unified_diff(text_a.splitlines(), text_b.splitlines(), fromfile=name_a, tofile=name_b, lineterm=""))


def export_for_git(data_dir: Path, per_device: int = 20) -> dict[str, list[dict[str, str]]]:
    """{deviceId: [{ts, config}, ...newest first]}, the shape git backup pushes as switch-configs.json."""
    out: dict[str, list[dict[str, str]]] = {}
    for dev in list_devices(data_dir):
        rows = []
        for s in list_snapshots(data_dir, dev["deviceId"])[:per_device]:
            txt = read_snapshot(data_dir, dev["deviceId"], s["id"])
            if txt is not None:
                rows.append({"ts": s["ts"], "config": txt})
        if rows:
            out[dev["deviceId"]] = rows
    return out


# ── HTTP routes (served by lannoc_router) ───────────────────────────────────
# The three APIs keep their old paths and answers. The modules behind them import this store, so
# they are imported here inside each handler. Admin-only POSTs stay in serve_map's gate lists.

def _may_read(req: Any) -> bool:
    """Configurations hold password hashes, SNMP names and VPN keys: only administrators read them."""
    if req.is_admin():
        return True
    req.send(403, no_permission("settings:write"))
    return False


def route_noc_list(req: Any) -> None:
    import lannoc_noc_features
    req.send(200, lannoc_noc_features.list_config_backups(req.data_dir, req.query("nodeId")))


def route_noc_backup_or_diff(req: Any) -> None:
    import lannoc_noc_features
    body = req.body(allow_empty=True)
    nid = str(body.get("nodeId") or "")
    if str(body.get("action") or "backup").strip().lower() == "diff":
        res = lannoc_noc_features.diff_config_backups(req.data_dir, nid, str(body.get("fileA") or ""), str(body.get("fileB") or ""))
    else:
        res = lannoc_noc_features.backup_device_config(
            req.data_dir, nid, str(body.get("ip") or ""), str(body.get("kind") or "routeros"),
            str(body.get("username") or ""), str(body.get("password") or ""), int(body.get("port") or 22))
    req.send(200, res)


def route_schedules_get(req: Any) -> None:
    import lannoc_core_features
    if _may_read(req):
        req.send(200, {"ok": True, "schedules": lannoc_core_features.get_config_schedules(req.data_dir)})


def route_schedules_save_or_run(req: Any) -> None:
    """{action: save, schedule} | {action: delete, id} | {action: run[, id]} | {schedules: the whole list}"""
    import lannoc_core_features as core
    body = req.body(allow_empty=True)
    action, sid = str(body.get("action") or ""), str(body.get("id") or "")
    res: dict[str, Any] = {"ok": True}
    if action == "run":
        res = core.run_due_config_backups(req.data_dir, req.alert_callback(), only=sid)
    elif action == "save" and isinstance(body.get("schedule"), dict):
        core.save_config_schedule(req.data_dir, body["schedule"])
    elif action == "delete" and sid:
        core.delete_config_schedule(req.data_dir, sid)
    elif not action and isinstance(body.get("schedules"), list):
        core.save_config_schedules(req.data_dir, body["schedules"])
    else:
        req.send(400, {"ok": False, "error": "Send action save, delete or run, or the whole list as schedules."})
        return
    req.send(200, {**res, "schedules": core.get_config_schedules(req.data_dir)})


def _safe_int(raw: str, default: int) -> int:
    try:
        return int(raw) if raw != "" else default
    except (TypeError, ValueError):
        return default


def route_panel_diff(req: Any) -> None:
    if not _may_read(req):
        return
    import lannoc_ops_features
    req.send(200, lannoc_ops_features.list_and_diff_configs(
        req.data_dir, device_id=req.query("device").strip(),
        idx_a=_safe_int(req.query("a", "1"), 1), idx_b=_safe_int(req.query("b", "0"), 0)))


def route_panel_snapshot(req: Any) -> None:
    import lannoc_ops_features
    body = req.body()
    req.send(200, lannoc_ops_features.save_manual_config_snapshot(req.data_dir, str(body.get("deviceId") or ""), str(body.get("config") or "")))


def route_msp_list(req: Any) -> None:
    import lannoc_msp_ops
    req.send(200, lannoc_msp_ops.list_config_backups(req.data_dir))


def route_msp_diff(req: Any) -> None:
    if not _may_read(req):
        return
    import lannoc_msp_ops
    res = lannoc_msp_ops.get_config_diff(req.data_dir, req.query("device_id").strip(),
                                     from_id=req.query("from_id").strip(), to_id=req.query("to_id").strip())
    req.send_result(res, fail_status=404)


def route_msp_save(req: Any) -> None:
    import lannoc_msp_ops
    req.send_result(lannoc_msp_ops.save_config_snapshot(req.data_dir, req.body()))


def route_msp_accept_baseline(req: Any) -> None:
    import lannoc_msp_ops
    body = req.body()
    req.send_result(lannoc_msp_ops.accept_config_baseline(req.data_dir, str(body.get("device_id") or ""), str(body.get("snapshot_id") or "")))


# Always on: no module switch covers config backups (ops_radars only renames a tab label).
ROUTES = [
    ("GET", "/api/noc/config-backups", route_noc_list, None),
    ("POST", "/api/noc/config-backups", route_noc_backup_or_diff, None),
    ("GET", "/api/noc/config-schedules", route_schedules_get, None),
    ("POST", "/api/noc/config-schedules", route_schedules_save_or_run, None),
    ("GET", "/api/v39/config-diff", route_panel_diff, None),
    ("POST", "/api/v39/config-snapshot", route_panel_snapshot, None),
    ("GET", "/api/v57/config-backup", route_msp_list, None),
    ("GET", "/api/v57/config-backup/diff", route_msp_diff, None),
    ("POST", "/api/v57/config-backup/save", route_msp_save, None),
    ("POST", "/api/v57/config-backup/accept-baseline", route_msp_accept_baseline, None),
]
