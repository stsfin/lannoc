#!/usr/bin/env python3
"""
Topology snapshot backup & restore manager for Z9 Control Center.
"""

from __future__ import annotations

import datetime
import json
import math
import os
import re
import tempfile
import threading
from pathlib import Path
from typing import Any

from lannoc_common import KeyedError, replace_file

BACKUP_NAME_RE = re.compile(r"^topology-v\d+-[0-9T-]+\.json$")
BACKUP_VER_RE = re.compile(r"^topology-v(\d+)-")
BACKUP_DAY_RE = re.compile(r"^topology-v\d+-(\d{4})(\d{2})(\d{2})T")


class BackupValidationError(KeyedError):
    """A name that is no backup of the map, or a file that holds none."""

    def __init__(self, text: str, key: str = "bakErrName") -> None:
        super().__init__(key, text)


def _now_iso() -> str:
    return datetime.datetime.now().astimezone().isoformat(timespec="seconds")


def _atomic_write_json(target: Path, data: Any, *, mode: int | None = None) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp_name = ""
    with tempfile.NamedTemporaryFile(
        mode="w",
        encoding="utf-8",
        dir=str(target.parent),
        prefix=f".{target.name}.",
        suffix=".tmp",
        delete=False,
    ) as tmp:
        tmp_name = tmp.name
        json.dump(data, tmp, indent=2, ensure_ascii=False)
        tmp.write("\n")
    try:
        if mode is not None and os.name == "posix":
            os.chmod(tmp_name, mode)
        replace_file(tmp_name, target)
        if mode is not None and os.name == "posix":
            os.chmod(target, mode)
    except Exception:
        if tmp_name and os.path.exists(tmp_name):
            try:
                os.unlink(tmp_name)
            except OSError:
                pass
        raise


def map_version(topo: Any) -> int:
    try:
        return max(0, int(topo["meta"]["version"]))
    except (KeyError, TypeError, ValueError):
        return 0


def checked_map(topo: Any) -> dict[str, Any]:
    """A map that came in a file, once it is sure that the page can draw it."""
    if isinstance(topo, dict) and isinstance(topo.setdefault("meta", {}), dict):
        nodes, links = topo.get("nodes"), topo.setdefault("links", [])
        if all(isinstance(x, list) and all(isinstance(y, dict) for y in x) for x in (nodes, links)) and all(n.get("id") for n in nodes):
            for i, n in enumerate(nodes):  # a device without a place would break the drawing: into a grid
                if not all(type(n.get(k)) in (int, float) and math.isfinite(n[k]) for k in ("x", "y")):
                    n["x"], n["y"] = 80 + i % 8 * 200, 80 + i // 8 * 120
            return topo
    raise KeyedError("bundleErrMap", "The map in this file is damaged or incomplete. Nothing was changed.")


class BackupManager:
    """Thread-safe topology snapshot backup & restore manager."""

    def __init__(self, backups_dir: Path, max_keep: int = 10, daily_keep: int = 14) -> None:
        self.backups_dir = backups_dir
        self.max_keep = max(1, int(max_keep))
        self.daily_keep = max(0, int(daily_keep))
        self._lock = threading.Lock()

    @staticmethod
    def _backup_day(item: dict[str, Any]) -> str:
        m = BACKUP_DAY_RE.match(str(item.get("name") or ""))
        if m:
            return f"{m.group(1)}-{m.group(2)}-{m.group(3)}"
        saved = str(item.get("savedAt") or "")
        return saved[:10] if len(saved) >= 10 else ""

    def path_of(self, name: str) -> Path:
        """Where the backup of this name is; raises for anything that is not the name of one."""
        if not isinstance(name, str) or not BACKUP_NAME_RE.match(name):
            raise BackupValidationError("Invalid backup filename")
        base_resolved = self.backups_dir.resolve()
        candidate = self.backups_dir / name
        if candidate.is_symlink():
            raise BackupValidationError("Backup path cannot be a symlink")
        if candidate.resolve().parent != base_resolved:
            raise BackupValidationError("Invalid backup path")
        return candidate

    def _read_backup_summary(self, path: Path) -> dict[str, Any] | None:
        if not BACKUP_NAME_RE.match(path.name) or not path.is_file() or path.is_symlink():
            return None
        try:
            st = path.stat()
            raw = json.loads(path.read_text(encoding="utf-8-sig"))
            if not isinstance(raw, dict):
                return None
            meta = raw.get("meta") if isinstance(raw.get("meta"), dict) else {}
            nodes = raw.get("nodes") if isinstance(raw.get("nodes"), list) else []
            links = raw.get("links") if isinstance(raw.get("links"), list) else []
            ver_match = BACKUP_VER_RE.match(path.name)
            fallback_ver = int(ver_match.group(1)) if ver_match else 1
            version = int(meta.get("version") or fallback_ver)
            saved_at = datetime.datetime.fromtimestamp(st.st_mtime).astimezone().isoformat(timespec="seconds")
            return {
                "name": path.name,
                "version": version,
                "savedAt": saved_at,
                "sizeBytes": st.st_size,
                "nodeCount": len(nodes),
                "linkCount": len(links),
                "_mtimeNs": st.st_mtime_ns,
            }
        except Exception:
            return None

    def _list_backups_locked(self) -> list[dict[str, Any]]:
        if not self.backups_dir.exists():
            return []
        entries: list[dict[str, Any]] = []
        for entry in self.backups_dir.iterdir():
            summary = self._read_backup_summary(entry)
            if summary is not None:
                entries.append(summary)
        entries.sort(key=lambda item: (item["_mtimeNs"], item["name"]), reverse=True)
        for item in entries:
            item.pop("_mtimeNs", None)
        return entries

    def _create_backup_locked(self, topo: dict[str, Any], label: str = "auto") -> dict[str, Any]:
        del label  # Filename must strictly conform to ^topology-v\d+-[0-9T-]+\.json$
        self.backups_dir.mkdir(parents=True, exist_ok=True)
        meta = topo.get("meta") if isinstance(topo.get("meta"), dict) else {}
        try:
            version = max(0, int(meta.get("version") or 1))
        except (TypeError, ValueError):
            version = 1

        stamp = datetime.datetime.now().astimezone().strftime("%Y%m%dT%H%M%S")
        name = f"topology-v{version}-{stamp}.json"
        dest = self.backups_dir / name
        suffix = 1
        while dest.exists():
            name = f"topology-v{version}-{stamp}-{suffix}.json"
            dest = self.backups_dir / name
            suffix += 1

        _atomic_write_json(dest, topo)

        # Keep the newest max_keep saves plus 1 newest backup per earlier calendar day (up to daily_keep days)
        all_items = self._list_backups_locked()
        keep_names: set[str] = set()
        seen_days: set[str] = set()
        daily_kept = 0
        for idx, item in enumerate(all_items):
            day = self._backup_day(item)
            if idx < self.max_keep:
                keep_names.add(item["name"])
                if day:
                    seen_days.add(day)
            elif daily_kept < self.daily_keep and day and day not in seen_days:
                keep_names.add(item["name"])
                seen_days.add(day)
                daily_kept += 1

        for stale in all_items:
            if stale["name"] in keep_names:
                continue
            stale_path = self.backups_dir / stale["name"]
            try:
                if stale_path.is_file() and not stale_path.is_symlink():
                    stale_path.unlink()
            except OSError:
                pass

        summary = self._read_backup_summary(dest)
        if summary is None:
            nodes = topo.get("nodes") if isinstance(topo.get("nodes"), list) else []
            links = topo.get("links") if isinstance(topo.get("links"), list) else []
            return {
                "name": name,
                "version": version,
                "savedAt": _now_iso(),
                "sizeBytes": dest.stat().st_size if dest.exists() else 0,
                "nodeCount": len(nodes),
                "linkCount": len(links),
            }
        summary.pop("_mtimeNs", None)
        return summary

    def list_backups(self) -> list[dict[str, Any]]:
        with self._lock:
            return self._list_backups_locked()

    def create_backup(self, topo: dict[str, Any], label: str = "auto") -> dict[str, Any]:
        with self._lock:
            return self._create_backup_locked(topo, label=label)

    def restore_backup(self, name: str, current_topo: dict[str, Any]) -> dict[str, Any]:
        with self._lock:
            target = self.path_of(name)
            if not target.exists() or not target.is_file():
                raise FileNotFoundError(f"Backup not found: {name}")

            try:
                restored = json.loads(target.read_text(encoding="utf-8-sig"))
            except ValueError as exc:
                raise BackupValidationError(f"Corrupt backup JSON: {exc}", "bakErrBroken") from exc

            if (
                not isinstance(restored, dict)
                or not isinstance(restored.get("nodes"), list)
                or not isinstance(restored.get("links"), list)
            ):
                raise BackupValidationError("Backup file does not contain valid topology nodes and links", "bakErrBroken")

            if (
                isinstance(current_topo, dict)
                and isinstance(current_topo.get("nodes"), list)
                and isinstance(current_topo.get("links"), list)
            ):
                self._create_backup_locked(current_topo, label="pre-restore")

            cur_meta = current_topo.get("meta") if isinstance(current_topo.get("meta"), dict) else {}
            res_meta = restored.setdefault("meta", {})
            if not isinstance(res_meta, dict):
                res_meta = {}
                restored["meta"] = res_meta

            try:
                cur_ver = int(cur_meta.get("version") or 1)
            except (TypeError, ValueError):
                cur_ver = 1
            try:
                res_ver = int(res_meta.get("version") or 1)
            except (TypeError, ValueError):
                res_ver = 1

            res_meta["version"] = max(cur_ver, res_ver) + 1
            return restored
