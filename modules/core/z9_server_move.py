"""Moving Z9 to another server with one encrypted file: the whole data folder, as the Windows installer copies it on the same computer.

The new server takes the file at its first start, in place of a first account. It puts the files aside, starts again, and moves
them in before anything reads the folder: a part of a folder would leave the agents with a server whose signature they refuse.
"""
from __future__ import annotations

import io
import json
import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import threading
import zipfile
import zlib
from pathlib import Path, PurePosixPath
from typing import Any

from business_mode import LOCAL_FILE, administrators_in, local_accounts_file
from z9_backup_offsite import decrypt_backup_bytes, encrypt_backup_bytes
from z9_common import KeyedError, append_audit

MAX_FILE = 90 * 1024 * 1024
_MAX_UNPACKED = 1024 * 1024 * 1024
_WAITING = "move-in"
_MAIN = ("topology.json", "settings.json")  # can be outside the data folder
# Sessions, one-time codes, and what belongs to the Store app or to the old computer.
_NOT_MOVED = {"auth_sessions.json", "setup-token.txt", ".break_glass.json", "store-app.json"}
_NOT_MOVED_FOLDERS = {"backups", "updates", _WAITING, _WAITING + ".new", ".git", "__pycache__"}
_LEFTOVERS = (".log", ".tmp", "-wal", "-shm", "-journal")


def _files(data_dir: Path, main: tuple[Path, Path]) -> dict[str, Path]:
    found: dict[str, Path] = {}
    for at, folders, names in os.walk(data_dir):
        here = Path(at)
        if here == data_dir:
            folders[:] = [f for f in folders if f not in _NOT_MOVED_FOLDERS]
        for name in names:
            path = here / name
            rel = path.relative_to(data_dir).as_posix()
            if rel not in _NOT_MOVED and not name.endswith(_LEFTOVERS) and not path.is_symlink():
                found[rel] = path
    found.update({name: path for name, path in zip(_MAIN, main) if path.is_file()})
    return found


def _database(path: Path) -> bytes:
    """A database as a whole, with what is still in the log next to it."""
    with tempfile.TemporaryDirectory(prefix="z9_move_") as tmp:
        src, dst = sqlite3.connect(path, timeout=10), sqlite3.connect(Path(tmp) / "copy.db")
        try:
            src.backup(dst)
            dst.execute("PRAGMA journal_mode=DELETE")
        finally:
            src.close()
            dst.close()
        return (Path(tmp) / "copy.db").read_bytes()


def pack(data_dir: Path, main: tuple[Path, Path], passphrase: str) -> bytes:
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as zf:
        for name, path in sorted(_files(Path(data_dir), main).items()):
            try:
                data = local_accounts_file(data_dir) if name == LOCAL_FILE else _database(path) if path.suffix == ".db" else path.read_bytes()
            except FileNotFoundError:  # deleted since the list was made
                continue
            except (OSError, sqlite3.Error):
                raise KeyedError("offsiteErrFile", f"{name} on the server cannot be read, so no backup was made.", {"file": name}) from None
            zf.writestr(name, data)
            if out.tell() > MAX_FILE:
                mb = MAX_FILE // 1048576
                raise KeyedError("storeMoveErrBig", f"The move file would be larger than {mb} MB. Copy the data folder by hand, as the manual describes.", {"mb": mb})
    return encrypt_backup_bytes(out.getvalue(), passphrase)


def _safe(name: str) -> bool:
    parts = PurePosixPath(name).parts
    return bool(parts) and not name.startswith("/") and not any(c in name for c in "\\:\0") and ".." not in parts \
        and parts[0] not in _NOT_MOVED_FOLDERS and name not in _NOT_MOVED


def _count(data: Any, field: str) -> int:
    some = data.get(field) if isinstance(data, dict) else None
    return len(some) if isinstance(some, (list, dict)) else 0


def put_aside(data_dir: Path, blob: bytes, passphrase: str) -> dict[str, int]:
    """Checks the file and unpacks it next to the data. take_in() does the rest at the next start. Returns what is in it."""
    try:
        plain = decrypt_backup_bytes(blob, passphrase)
    except ValueError:
        raise KeyedError("offsiteErrOpen", "The passphrase is wrong, or the file is damaged.") from None
    bad = KeyedError("standbyErrHaFile", "This is no copy from a Z9 server.")
    new, ready = Path(data_dir) / (_WAITING + ".new"), Path(data_dir) / _WAITING
    shutil.rmtree(new, ignore_errors=True)
    try:
        try:
            with zipfile.ZipFile(io.BytesIO(plain)) as zf:
                items = [i for i in zf.infolist() if not i.is_dir()]
                if sum(i.file_size for i in items) > _MAX_UNPACKED or not all(_safe(i.filename) for i in items):
                    raise bad
                for i in items:
                    target = new / i.filename
                    target.parent.mkdir(parents=True, exist_ok=True)
                    with os.fdopen(os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_BINARY", 0), 0o600), "wb") as fh:
                        fh.write(zf.read(i))
            topo = json.loads((new / "topology.json").read_text(encoding="utf-8-sig"))
            saved = json.loads((new / "settings.json").read_text(encoding="utf-8-sig")) if (new / "settings.json").is_file() else {}
            agents = json.loads((new / "rmm_agents.json").read_text(encoding="utf-8-sig")) if (new / "rmm_agents.json").is_file() else {}
        except (zipfile.BadZipFile, zlib.error, ValueError, FileNotFoundError, FileExistsError):
            raise bad from None
        if not isinstance(topo, dict) or not isinstance(topo.get("nodes"), list) or not isinstance(saved, dict):
            raise bad
        accounts, admins = administrators_in(saved, new / LOCAL_FILE)
        if not admins:
            raise KeyedError("storeMoveErrNoAccounts", "This file contains no Z9 accounts. Export a move file from Z9 Control Center.")
        shutil.rmtree(ready, ignore_errors=True)
        os.replace(new, ready)
    finally:
        shutil.rmtree(new, ignore_errors=True)
    return {"devices": _count(topo, "nodes"), "endpoints": _count(agents, "agents"), "accounts": accounts}


def take_in(data_dir: Path, main: tuple[Path, Path], app_dir: Path) -> bool:
    """At the start, before anything reads the data: the files that were put aside take their places. Stopped halfway, it goes on next time."""
    ready = Path(data_dir) / _WAITING
    if not ready.is_dir():
        return False
    places = dict(zip(_MAIN, main))
    for path in sorted(p for p in ready.rglob("*") if p.is_file()):
        name = path.relative_to(ready).as_posix()
        target = places.get(name) or Path(data_dir) / name
        if name not in places and Path(data_dir).resolve() == Path(app_dir).resolve() and path.suffix in (".py", ".js", ".html", ".css"):
            continue  # the data is beside the program here: a data file never replaces a part of it
        target.parent.mkdir(parents=True, exist_ok=True)
        for more in ("-wal", "-shm", "-journal"):  # of the database that goes: they would be written into the new one
            target.with_name(target.name + more).unlink(missing_ok=True)
        shutil.move(path, target)
    (Path(data_dir) / "setup-token.txt").unlink(missing_ok=True)
    shutil.rmtree(ready, ignore_errors=True)
    append_audit(Path(data_dir), "first_setup_move_restored", actor="first-setup", detail="move file")
    return True


def _again() -> None:
    sys.stdout.flush()
    frozen = bool(getattr(sys, "frozen", False))
    if os.environ.get("Z9_WINDOWS_SERVICE"):
        os._exit(1)  # Windows starts a service again that ended like this, see z9_win_service.py
    args = [sys.executable, *(sys.argv[1:] if frozen else sys.argv)]
    if os.name == "nt":
        subprocess.Popen(args)  # os.execv breaks paths with a space here
        os._exit(0)
    os.execv(sys.executable, args)


def start_again() -> None:
    threading.Timer(1.5, _again).start()  # after the answer
