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
import json
import re
import threading
from pathlib import Path
from typing import Any, Callable

from z9_common import KeyedError, no_permission, read_json, write_json
from z9_compliance_log import append_compliance_audit
from z9_enterprise_store import _STATE_LOCK, _load_state, _save_state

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


def _retention_path(data_dir: Path) -> Path:
    return _base(data_dir) / "retention.json"


def get_retention_limit(data_dir: Path) -> int:
    """Per-device snapshot retention cap (0 = unlimited, 1..500 = keep newest N per device)."""
    raw = read_json(_retention_path(data_dir), {}, dict)
    try:
        n = int(raw.get("maxSnapshots") or 0)
    except (TypeError, ValueError):
        return 0
    return max(0, min(500, n))


def _plan_prune(d: Path, max_snapshots: int) -> list[Path]:
    """Return the exact .cfg files in device dir `d` that would be deleted for `max_snapshots` (keeping baseline)."""
    if max_snapshots <= 0 or not d.is_dir():
        return []
    meta = _read_meta(d)
    baseline = str(meta.get("baseline") or "")
    files = sorted(
        (p for p in d.glob("*.cfg") if _FILE_RE.match(p.name)),
        key=lambda p: p.name,
        reverse=True,
    )
    if len(files) <= max_snapshots:
        return []
    keep_names = {p.name for p in files[:max_snapshots]}
    if baseline and any(p.name == baseline for p in files) and baseline not in keep_names:
        # Preserve the accepted baseline by dropping the oldest non-baseline in keep_names
        if len(keep_names) >= max_snapshots and max_snapshots > 1:
            oldest_kept = files[max_snapshots - 1].name
            keep_names.discard(oldest_kept)
        keep_names.add(baseline)
    return [p for p in files if p.name not in keep_names]


def _count_excess_snapshots(data_dir: Path, max_snapshots: int) -> tuple[int, int]:
    """Count (snapshots_to_delete, affected_devices) without deleting anything."""
    if max_snapshots <= 0:
        return 0, 0
    total = 0
    devs = 0
    for dev in list_devices(data_dir):
        d = _device_dir(data_dir, dev["deviceId"])
        if not d:
            continue
        to_del = _plan_prune(d, max_snapshots)
        if to_del:
            total += len(to_del)
            devs += 1
    return total, devs


def set_retention_limit(data_dir: Path, max_snapshots: int, *, confirm_prune: bool = False) -> dict[str, Any]:
    try:
        n = int(max_snapshots)
    except (TypeError, ValueError):
        return {"ok": False, "error": "maxSnapshots must be an integer (0 to 500)", "_status": 400}
    if n < 0 or n > 500:
        return {"ok": False, "error": "maxSnapshots must be between 0 (unlimited) and 500", "_status": 400}
    with _LOCK:
        would_delete, affected_devices = _count_excess_snapshots(data_dir, n)
        if would_delete > 0 and not confirm_prune:
            return {
                "ok": False,
                "needsConfirm": True,
                "wouldDelete": would_delete,
                "affectedDevices": affected_devices,
                "error": f"Setting this limit will delete {would_delete} older snapshot(s) across {affected_devices} device(s). Confirm to proceed.",
                "_status": 409,
            }
        _base(data_dir).mkdir(parents=True, exist_ok=True)
        write_json(_retention_path(data_dir), {"maxSnapshots": n})
        pruned = 0
        if n > 0:
            for dev in list_devices(data_dir):
                pruned += _prune_device_snapshots(data_dir, dev["deviceId"], n)
    return {"ok": True, "maxSnapshots": n, "pruned": pruned}


def _prune_device_snapshots(data_dir: Path, device_id: str, max_snapshots: int) -> int:
    if max_snapshots <= 0:
        return 0
    d = _device_dir(data_dir, device_id)
    if not d or not d.is_dir():
        return 0
    removed = 0
    with _LOCK:
        to_del = _plan_prune(d, max_snapshots)
        if not to_del:
            return 0
        meta = _read_meta(d)
        snaps_meta = meta.get("snapshots") if isinstance(meta.get("snapshots"), dict) else {}
        for p in to_del:
            try:
                p.unlink()
                snaps_meta.pop(p.name, None)
                removed += 1
            except OSError:
                pass
        if removed:
            meta["snapshots"] = snaps_meta
            _write_meta(d, meta)
    return removed


def delete_snapshot(data_dir: Path, device_id: str, snap_id: str) -> dict[str, Any]:
    """Delete one saved snapshot for a device."""
    _ensure_migrated(data_dir)
    d = _device_dir(data_dir, device_id)
    name = Path(str(snap_id or "")).name
    if not d or not _FILE_RE.match(name):
        return {"ok": False, "error": "Snapshot not found", "_status": 404}
    with _LOCK:
        p = (d / name).resolve()
        if not p.is_relative_to(d) or not p.is_file():
            return {"ok": False, "error": "Snapshot not found", "_status": 404}
        try:
            p.unlink()
        except OSError as exc:
            return {"ok": False, "error": str(exc), "_status": 500}
        meta = _read_meta(d)
        snaps_meta = meta.get("snapshots") if isinstance(meta.get("snapshots"), dict) else {}
        snaps_meta.pop(name, None)
        meta["snapshots"] = snaps_meta
        if str(meta.get("baseline") or "") == name:
            meta["baseline"] = ""
        _write_meta(d, meta)
        remaining = sum(1 for x in d.glob("*.cfg") if _FILE_RE.match(x.name))
    return {"ok": True, "deviceId": str(device_id), "deleted": name, "remaining": remaining}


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
    dedup: bool = False,
) -> dict[str, Any]:
    """Stores one snapshot. Returns {ok, dir, file, ts, bytes, sha256, lines}."""
    _ensure_migrated(data_dir)
    d = _device_dir(data_dir, device_id)
    if not d:
        return {"ok": False, "error": "Invalid device ID"}
    dt = _parse_ts(ts)
    stem = dt.strftime("%Y%m%d-%H%M%S")
    data = str(content).encode("utf-8")
    digest = hashlib.sha256(data).hexdigest()
    ts_iso = dt.strftime("%Y-%m-%dT%H:%M:%SZ")
    with _LOCK:
        d.mkdir(mode=0o700, parents=True, exist_ok=True)
        meta = _read_meta(d)
        if dedup:
            for existing_name, existing_info in (meta.get("snapshots") or {}).items():
                ep = d / existing_name
                if existing_info.get("ts") == ts_iso and ep.is_file() and hashlib.sha256(ep.read_bytes()).hexdigest() == digest:
                    return {
                        "ok": True, "dir": d.name, "file": existing_name, "ts": ts_iso,
                        "bytes": len(data), "sha256": digest, "lines": len(str(content).splitlines()), "duplicate": True,
                    }
        name, n = f"{stem}.cfg", 1
        while (d / name).exists():  # same second: _02, _03 ... sorts after the first
            n += 1
            name = f"{stem}_{n:02d}.cfg"
        (d / name).touch(mode=0o600)  # it can hold passwords: only for the account that Z9 runs as
        (d / name).write_bytes(data)
        meta.setdefault("deviceId", str(device_id))
        info = {"ts": ts_iso}
        if actor:
            info["actor"] = str(actor)[:80]
        if note:
            info["note"] = str(note)[:200]
        if legacy_id:
            info["legacyId"] = str(legacy_id)[:40]
        meta.setdefault("snapshots", {})[name] = info
        _write_meta(d, meta)
        limit = get_retention_limit(data_dir)
        if limit > 0:
            _prune_device_snapshots(data_dir, device_id, limit)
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


# ── the API for baselines and drift (/api/v57/config-backup*) ─────────────────

def _migrate_msp_config_backups(data_dir: Path) -> None:
    """One-time move of the MSP state file's config_backups into the shared store.

    The old entries stay in the state file, flagged as moved, and are never read again."""
    with _STATE_LOCK:
        st = _load_state(data_dir)
        baks = st.get("config_backups") or {}
        if not baks or st.get("config_backups_moved"):
            return
        moved = 0
        for dev_id, entry in baks.items():
            if not isinstance(entry, dict):
                continue
            new_baseline = ""
            for snap in entry.get("snapshots") or []:
                if not isinstance(snap, dict) or not str(snap.get("config_text") or "").strip():
                    continue
                res = save_snapshot(
                    data_dir, dev_id, str(snap["config_text"]), ts=snap.get("captured_at"),
                    actor=str(snap.get("actor") or ""), note=str(snap.get("note") or ""), legacy_id=str(snap.get("id") or ""), dedup=True)
                if res.get("ok"):
                    if not res.get("duplicate"):
                        moved += 1
                    if snap.get("id") and snap.get("id") == entry.get("baseline_id"):
                        new_baseline = res["file"]
            update_device(data_dir, dev_id, label=entry.get("device_label"), vendor=entry.get("vendor"),
                                    ip=entry.get("ip"), baseline=new_baseline)
        st["config_backups_moved"] = True
        _save_state(data_dir, st)
    print(f"[config-backup] moved {moved} snapshot(s) from the MSP state file", flush=True)


register_migration(_migrate_msp_config_backups)


def _baseline_of(dev: dict[str, Any], snaps_oldest_first: list[dict[str, Any]]) -> dict[str, Any] | None:
    """The accepted baseline, else the oldest snapshot (as before)."""
    if not snaps_oldest_first:
        return None
    return next((s for s in snaps_oldest_first if s["id"] == dev["baseline"]), snaps_oldest_first[0])


def _snap_out(s: dict[str, Any]) -> dict[str, Any]:
    return {"id": s["id"], "sha256": s.get("sha256", ""), "lines": s.get("lines", 0), "bytes": s["bytes"],
            "captured_at": s["ts"], "actor": s["actor"], "note": s["note"]}


def list_config_backups(data_dir: Path | str) -> dict[str, Any]:
    data_dir = Path(data_dir)
    out = []
    for dev in list_devices(data_dir):
        snaps = list(reversed(list_snapshots(data_dir, dev["deviceId"], with_hash=True)))
        latest = snaps[-1] if snaps else None
        baseline = _baseline_of(dev, snaps)
        out.append({
            "device_id": dev["deviceId"],
            "device_label": dev["label"],
            "vendor": dev["vendor"],
            "ip": dev["ip"],
            "baseline_id": baseline["id"] if baseline else "",
            "snapshot_count": len(snaps),
            "drifted": bool(latest and baseline and latest["sha256"] != baseline["sha256"]),
            "latest_at": latest["ts"] if latest else None,
            "latest_sha256": latest["sha256"] if latest else "",
            "snapshots": [_snap_out(s) for s in snaps[-15:]],
        })
    out.sort(key=lambda x: (not x["drifted"], x["device_label"].lower()))
    return {"ok": True, "devices": out}


def save_config_snapshot(data_dir: Path | str, body: dict[str, Any], actor: str = "admin") -> dict[str, Any]:
    data_dir = Path(data_dir)
    dev_id = str(body.get("device_id") or "").strip()[:80]
    cfg = str(body.get("config_text") or "")
    if not dev_id or not cfg.strip():
        return {"ok": False, "error": "device_id and config_text are required"}
    if not device_dir_name(dev_id):
        return {"ok": False, "error": "device_id must contain letters or digits"}
    # Normalize line endings and cap size at 512 KB
    cfg = cfg.replace("\r\n", "\n")[:524288]
    before = list(reversed(list_snapshots(data_dir, dev_id, with_hash=True)))
    base = _baseline_of(get_device(data_dir, dev_id), before)
    res = save_snapshot(data_dir, dev_id, cfg, actor=actor, note=str(body.get("note") or "").strip()[:200])
    if not res.get("ok"):
        return res
    update_device(
        data_dir, dev_id,
        label=str(body.get("device_label") or "")[:120], vendor=str(body.get("vendor") or "")[:48],
        ip=str(body.get("ip") or "")[:64], baseline="" if before else res["file"])
    drifted = False
    diff_summary = ""
    if base and base["sha256"] != res["sha256"]:
        drifted = True
        diff_lines = unified_diff(
            read_snapshot(data_dir, dev_id, base["id"]) or "", cfg,
            f"baseline ({base['id']})", f"current ({res['file']})")
        diff_summary = "\n".join(diff_lines[:120])
    snap = {"id": res["file"], "sha256": res["sha256"], "lines": res["lines"], "bytes": res["bytes"],
            "captured_at": res["ts"], "actor": actor, "note": str(body.get("note") or "").strip()[:200]}
    return {"ok": True, "snapshot": snap, "drifted": drifted, "diff": diff_summary}


def get_config_diff(data_dir: Path | str, device_id: str, from_id: str = "", to_id: str = "") -> dict[str, Any]:
    data_dir = Path(data_dir)
    snaps = list(reversed(list_snapshots(data_dir, device_id, with_hash=True)))
    if not snaps:
        return {"ok": False, "error": "No config snapshots found for device"}
    dev = get_device(data_dir, device_id)
    want_from = find_snapshot(data_dir, device_id, from_id) if from_id else ""
    want_to = find_snapshot(data_dir, device_id, to_id) if to_id else ""
    s_from = next((s for s in snaps if s["id"] == want_from), None) or _baseline_of(dev, snaps)
    s_to = next((s for s in snaps if s["id"] == want_to), snaps[-1])
    diff_lines = unified_diff(
        read_snapshot(data_dir, device_id, s_from["id"]) or "",
        read_snapshot(data_dir, device_id, s_to["id"]) or "",
        f"{s_from['id']} ({s_from['ts'][:19]})",
        f"{s_to['id']} ({s_to['ts'][:19]})",
    )
    added = sum(1 for ln in diff_lines if ln.startswith("+") and not ln.startswith("+++"))
    removed = sum(1 for ln in diff_lines if ln.startswith("-") and not ln.startswith("---"))
    return {
        "ok": True,
        "device_id": dev["deviceId"],
        "device_label": dev["label"],
        "from_id": s_from["id"],
        "to_id": s_to["id"],
        "drifted": s_from["sha256"] != s_to["sha256"],
        "added_lines": added,
        "removed_lines": removed,
        "diff": "\n".join(diff_lines[:400]),
        "truncated": len(diff_lines) > 400,
        "totalLines": len(diff_lines),
    }


def accept_config_baseline(data_dir: Path | str, device_id: str, snapshot_id: str = "") -> dict[str, Any]:
    data_dir = Path(data_dir)
    snaps = list_snapshots(data_dir, device_id)  # newest first
    if not snaps:
        return {"ok": False, "error": "Device not found"}
    target = find_snapshot(data_dir, device_id, snapshot_id) or snaps[0]["id"]
    update_device(data_dir, device_id, baseline=target)
    return {"ok": True, "device_id": device_id, "baseline_id": target}


# ── the lists and comparisons of the NOC card and the Infra tab ───────────────

def _migrate_config_backups_json(data_dir: Path) -> None:
    """One-time move of config_backups.json (pasted snapshots) into the shared config backup store.

    The file is kept as config_backups.json.migrated, never deleted."""
    src = data_dir / "config_backups.json"
    if not src.is_file():
        return
    try:
        raw = json.loads(src.read_text(encoding="utf-8"))
    except Exception as exc:
        print(f"[config-backup] config_backups.json not moved, unreadable: {exc}", flush=True)
        return
    moved = 0
    if isinstance(raw, dict):
        for did, snaps in raw.items():
            if not isinstance(snaps, list):
                continue
            for snap in reversed(snaps):  # stored newest first; save oldest first
                if not isinstance(snap, dict):
                    continue
                text = str(snap.get("config") or snap.get("content") or "")
                if text.strip():
                    res = save_snapshot(data_dir, str(did), text, ts=str(snap.get("ts") or "") or None, dedup=True)
                    moved += 1 if res.get("ok") and not res.get("duplicate") else 0
    src.replace(data_dir / "config_backups.json.migrated")
    print(f"[config-backup] moved {moved} snapshot(s) from config_backups.json", flush=True)


register_migration(_migrate_config_backups_json)


def list_and_diff_configs(data_dir: Path, device_id: str = "", idx_a: int = 1, idx_b: int = 0) -> dict[str, Any]:
    devices = [{"id": d["deviceId"], "count": d["count"]} for d in list_devices(data_dir)]
    if not device_id and devices:
        device_id = devices[0]["id"]
    snaps = list_snapshots(data_dir, device_id) if device_id else []  # newest first, like before
    diff_lines: list[str] = []
    total_lines = 0
    truncated = False
    eff_a = min(max(0, idx_a), len(snaps) - 1) if snaps else 0
    eff_b = min(max(0, idx_b), len(snaps) - 1) if snaps else 0
    if len(snaps) >= 2:
        a = snaps[eff_a]
        b = snaps[eff_b]
        all_lines = unified_diff(
            read_snapshot(data_dir, device_id, a["id"]) or "",
            read_snapshot(data_dir, device_id, b["id"]) or "",
            a["ts"] or f"snap-{eff_a}",
            b["ts"] or f"snap-{eff_b}",
        )
        total_lines = len(all_lines)
        truncated = total_lines > 400
        diff_lines = all_lines[:400]
    elif len(snaps) == 1:
        text = read_snapshot(data_dir, device_id, snaps[0]["id"]) or ""
        all_lines = [f"  {ln}" for ln in text.splitlines()]
        total_lines = len(all_lines)
        truncated = total_lines > 120
        diff_lines = all_lines[:120]
    return {
        "ok": True,
        "devices": devices,
        "deviceId": device_id,
        "idxA": eff_a,
        "idxB": eff_b,
        "maxSnapshots": get_retention_limit(data_dir),
        "snapshots": [{"idx": i, "id": s["id"], "ts": s["ts"] or f"#{i}", "size": s["bytes"]} for i, s in enumerate(snaps[:50])],
        "diff": diff_lines,
        "truncated": truncated,
        "totalLines": total_lines,
    }


def save_manual_config_snapshot(data_dir: Path, device_id: str, content: str) -> dict[str, Any]:
    did = str(device_id or "").strip()
    if not did or not content.strip():
        raise ValueError("Device name/ID and config text are required")
    if not device_dir_name(did):
        raise ValueError("Device name must contain letters or digits")
    res = save_snapshot(data_dir, did, content)
    if not res.get("ok"):
        raise ValueError(res.get("error") or "Snapshot not saved")
    return {"ok": True, "deviceId": did, "count": len(list_snapshots(data_dir, did))}


def list_backup_files(data_dir: Path, node_id: str) -> dict[str, Any]:
    nid = device_dir_name(node_id)
    if not nid:
        return {"ok": True, "nodeId": "", "files": []}
    files = [s["id"] for s in list_snapshots(data_dir, nid)]
    return {"ok": True, "nodeId": nid, "files": files[:50]}


def diff_config_backups(data_dir: Path, node_id: str, file_a: str, file_b: str) -> dict[str, Any]:
    nid = device_dir_name(node_id)
    if not nid:
        return KeyedError("cfgErrNoFile", "That configuration backup is no longer there.").refusal()
    name_a = Path(str(file_a or "")).name
    name_b = Path(str(file_b or "")).name
    if not (name_a.endswith(".cfg") and name_b.endswith(".cfg")):
        return KeyedError("cfgErrNoFile", "That configuration backup is no longer there.").refusal()
    txt_a = read_snapshot(data_dir, nid, name_a)
    txt_b = read_snapshot(data_dir, nid, name_b)
    if txt_a is None or txt_b is None:
        return KeyedError("cfgErrNoFile", "That configuration backup is no longer there.").refusal()
    diff = unified_diff(txt_a, txt_b, name_a, name_b)
    return {"ok": True, "diff": "\n".join(diff) if diff else "(No differences)", "same": not diff}


# ── HTTP routes (served by z9_router) ───────────────────────────────────
# The three APIs keep their old paths and answers. z9_config_capture and z9_config_schedules import this
# store, so they are imported inside the handlers. Admin-only POSTs stay in serve_map's gate lists.

def _may_read(req: Any) -> bool:
    """Configurations hold password hashes, SNMP names and VPN keys: only administrators read them."""
    if req.is_admin():
        return True
    req.send(403, no_permission("settings:write"))
    return False


def route_noc_list(req: Any) -> None:
    req.send(200, list_backup_files(req.data_dir, req.query("nodeId")))


def route_noc_backup_or_diff(req: Any) -> None:
    from z9_config_capture import backup_device_config
    body = req.body(allow_empty=True)
    nid = str(body.get("nodeId") or "")
    if str(body.get("action") or "backup").strip().lower() == "diff":
        res = diff_config_backups(req.data_dir, nid, str(body.get("fileA") or ""), str(body.get("fileB") or ""))
    else:
        res = backup_device_config(
            req.data_dir, nid, str(body.get("ip") or ""), str(body.get("kind") or "routeros"),
            str(body.get("username") or ""), str(body.get("password") or ""), int(body.get("port") or 22))
    req.send(200, res)


def route_schedules_get(req: Any) -> None:
    import z9_config_schedules
    if _may_read(req):
        req.send(200, {"ok": True, "schedules": z9_config_schedules.get_config_schedules(req.data_dir)})


def route_schedules_save_or_run(req: Any) -> None:
    """{action: save, schedule} | {action: delete, id} | {action: run[, id]} | {schedules: the whole list}"""
    import z9_config_schedules as core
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
    req.send(200, list_and_diff_configs(
        req.data_dir, device_id=req.query("device").strip(),
        idx_a=_safe_int(req.query("a", "1"), 1), idx_b=_safe_int(req.query("b", "0"), 0)))


def route_panel_snapshot(req: Any) -> None:
    body = req.body()
    req.send(200, save_manual_config_snapshot(req.data_dir, str(body.get("deviceId") or ""), str(body.get("config") or "")))


def route_panel_snapshot_delete(req: Any) -> None:
    body = req.body(allow_empty=False)
    res = delete_snapshot(req.data_dir, str(body.get("deviceId") or ""), str(body.get("snapshotId") or ""))
    if res.get("ok"):
        append_compliance_audit(req.data_dir, req.actor(), "config_snapshot.delete", str(body.get("deviceId") or ""),
                                details={"snapshot": str(body.get("snapshotId") or "")})
    status = int(res.pop("_status", 200 if res.get("ok") else 400))
    req.send(status, res)


def route_panel_retention(req: Any) -> None:
    body = req.body(allow_empty=False)
    res = set_retention_limit(req.data_dir, body.get("maxSnapshots"), confirm_prune=bool(body.get("confirmPrune")))
    status = int(res.pop("_status", 200 if res.get("ok") else 400))
    req.send(status, res)


def route_msp_list(req: Any) -> None:
    req.send(200, list_config_backups(req.data_dir))


def route_msp_diff(req: Any) -> None:
    if not _may_read(req):
        return
    res = get_config_diff(req.data_dir, req.query("device_id").strip(),
                          from_id=req.query("from_id").strip(), to_id=req.query("to_id").strip())
    req.send_result(res, fail_status=404)


def route_msp_save(req: Any) -> None:
    req.send_result(save_config_snapshot(req.data_dir, req.body()))


def route_msp_accept_baseline(req: Any) -> None:
    body = req.body()
    req.send_result(accept_config_baseline(req.data_dir, str(body.get("device_id") or ""), str(body.get("snapshot_id") or "")))


# Always on: no module switch covers config backups (ops_radars only renames a tab label).
ROUTES = [
    ("GET", "/api/noc/config-backups", route_noc_list, None),
    ("POST", "/api/noc/config-backups", route_noc_backup_or_diff, None),
    ("GET", "/api/noc/config-schedules", route_schedules_get, None),
    ("POST", "/api/noc/config-schedules", route_schedules_save_or_run, None),
    ("GET", "/api/v39/config-diff", route_panel_diff, None),
    ("POST", "/api/v39/config-snapshot", route_panel_snapshot, None),
    ("POST", "/api/v39/config-snapshot/delete", route_panel_snapshot_delete, None),
    ("POST", "/api/v39/config-retention", route_panel_retention, None),
    ("GET", "/api/v57/config-backup", route_msp_list, None),
    ("GET", "/api/v57/config-backup/diff", route_msp_diff, None),
    ("POST", "/api/v57/config-backup/save", route_msp_save, None),
    ("POST", "/api/v57/config-backup/accept-baseline", route_msp_accept_baseline, None),
]
