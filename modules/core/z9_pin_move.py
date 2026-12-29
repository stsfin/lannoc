"""From the Admin PIN to accounts, for servers from before accounts (sign-in plan, batch 5).

- Nobody has an administrator account: the old PIN signs in no more. It works once, on the setup page, to make the first account. An
  emergency code from the server works there too, when the PIN is forgotten.
- There are administrators, with Business Mode or without: the PIN works until one of them signs in with an account, and is then deleted.
  A move that stopped after the account was made ends in the same way.

The data folder is backed up before anything changes. If that fails, nothing changes."""
from __future__ import annotations

import os
import sqlite3
import threading
import time
import zipfile
from pathlib import Path
from typing import Any

from business_mode import LOCAL_FILE, get_session_user, has_administrator, local_accounts_file
from z9_common import KeyedError, read_json, write_json

PIN_NAME = "Admin PIN"  # who did it, in the logs and on the phones of a server from before accounts

# Sessions, one-time codes and logs are worthless in a restore, some of them dangerous in other hands.
_NOT_SAVED = {"auth_sessions.json", "setup-token.txt", ".break_glass.json"}
_LOCK = threading.Lock()


def required(saved: dict[str, Any], pin_set: bool) -> bool:
    """Whether the PIN is good for nothing but the first account now."""
    return pin_set and not has_administrator(saved)


def _files(data_dir: Path, main: tuple[Path, Path]) -> dict[str, Path]:
    """What is saved, by its name in the ZIP: the files of the data folder and of the client networks, not maps' pictures and older backups."""
    found = [p for p in data_dir.iterdir() if p.is_file()] + sorted((data_dir / "workspaces").rglob("*.json"))
    out = {p.relative_to(data_dir).as_posix(): p for p in found}
    out.update({p.name: p for p in main if p.is_file()})  # can be outside the data folder
    return {n: p for n, p in out.items() if n not in _NOT_SAVED and not n.endswith((".log", ".tmp", "-wal", "-shm", "-journal"))}


def _database(path: Path, tmp: Path) -> bytes:
    """A database as a whole, with what is still in the log next to it."""
    src, dst = sqlite3.connect(path, timeout=10), sqlite3.connect(tmp)
    try:
        src.backup(dst)
        dst.execute("PRAGMA journal_mode=DELETE")
    finally:
        src.close()
        dst.close()
    try:
        return tmp.read_bytes()
    finally:
        tmp.unlink()


def back_up(data_dir: Path, main: tuple[Path, Path]) -> Path:
    folder = Path(data_dir) / "backups"
    target = folder / f"before-accounts-{time.strftime('%Y%m%d-%H%M%S')}.zip"
    part = target.with_suffix(".tmp")
    try:
        folder.mkdir(parents=True, exist_ok=True)
        with open(os.open(part, os.O_CREAT | os.O_TRUNC | os.O_RDWR | getattr(os, "O_BINARY", 0), 0o600), "w+b") as f:  # it holds passwords
            with zipfile.ZipFile(f, "w", zipfile.ZIP_DEFLATED) as zf:
                for name, path in _files(Path(data_dir), main).items():
                    if name == LOCAL_FILE:
                        zf.writestr(name, local_accounts_file(data_dir))
                    elif path.suffix == ".db":
                        zf.writestr(name, _database(path, target.with_suffix(".db-tmp")))
                    else:
                        zf.write(path, name)
        os.replace(part, target)
    except (OSError, sqlite3.Error, ValueError) as exc:
        part.unlink(missing_ok=True)
        raise KeyedError("pinMoveErrBackup", f"The data folder could not be backed up first, so nothing was changed: {exc}", {"reason": str(exc)}) from exc
    return target


def _without_pin(saved: dict[str, Any]) -> None:
    if isinstance(saved.get("security"), dict):
        saved["security"] = {k: v for k, v in saved["security"].items() if k != "pinHash"}


def _hand_over(data_dir: Path, name: str) -> None:
    """The phones, browsers and passkeys of the PIN belong to the account that ends it. The alerts go on, but only a phone or browser
    that the person pairs with the account can confirm something: anybody with the shared PIN could have paired the old ones."""
    import z9_android_companion as companion
    import z9_stepup_policy as passkeys
    import z9_webpush as browsers
    companion.hand_over(data_dir, PIN_NAME, name)
    browsers.hand_over(data_dir, PIN_NAME, name)
    passkeys.hand_over(data_dir, PIN_NAME, name)


def delete_pin(req: Any, name: str) -> None:
    """Also from the settings of the client networks that are not open, and with every session that the PIN has opened. name: the
    administrator who ends it."""
    _hand_over(req.data_dir, name)
    si = req.service("sign_in")
    main = req.service("primary_paths")
    with si["settings_lock"]:
        req.service("update_and_apply_settings")(_without_pin)
        for path in [Path(main[1]), *sorted((req.data_dir / "workspaces").glob("*/settings.json"))]:
            other = read_json(path, {}, dict)
            if (other.get("security") or {}).get("pinHash"):
                _without_pin(other)
                write_json(path, other)
    si["auth"].clear_tokens()


def after_sign_in(req: Any, saved: dict[str, Any], token: str) -> None:
    """After every full sign-in with an account. That sign-in stays good, whatever goes wrong here."""
    if not req.service("is_pin_enabled"):
        return
    try:
        usr = get_session_user(saved, token) or {}
        if not {"users:manage", "settings:write"} <= set(usr.get("permissions") or []):
            return
        with _LOCK:
            if not req.service("is_pin_enabled"):
                return  # somebody else signed in at the same moment
            backup = back_up(req.data_dir, req.service("primary_paths"))
            delete_pin(req, usr["username"])
        req.service("log")(f"The Admin PIN was deleted: {usr['username']} signed in with an account. The data folder before that is in {backup}")
    except Exception as exc:
        req.service("log")(f"The Admin PIN stays until the next sign-in of an administrator: {exc}")
