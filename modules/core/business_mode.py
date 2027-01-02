"""
Z9 Control Center — Business Mode (PostgreSQL Multi-User, Security Groups,
Persistent Sessions, Conflict-Safe Topology Versioning & Audit Log)
"""
from __future__ import annotations

import hashlib
import hmac
import json
import os
import re
import secrets
import sqlite3
import sys
import tempfile
import threading
import time
import unicodedata
from pathlib import Path
from typing import Any, Callable

from z9_account_limits import clean_limits, limited_permissions, read_limits, write_limits
from z9_register_rights import RIGHTS
from z9_windows_network import public_network
from z9_common import KeyedError, caller_address
from pg_client import PGWireClient, sql_lit
from sqlite_client import SQLiteWireClient
from mysql_client import MySQLWireClient
from mssql_client import MSSQLWireClient


def detect_db_engine(dsn: str) -> str:
    low = str(dsn or "").strip().lower()
    if low.startswith("sqlite://"):
        return "sqlite"
    if low.startswith(("mysql://", "mariadb://")):
        return "mysql"
    if low.startswith(("mssql://", "sqlserver://")):
        return "mssql"
    return "postgresql"


def is_sqlite_dsn(dsn: str) -> bool:
    return detect_db_engine(dsn) == "sqlite"


def open_db_client(dsn: str):
    eng = detect_db_engine(dsn)
    if eng == "sqlite":
        return SQLiteWireClient(dsn)
    if eng == "mysql":
        return MySQLWireClient(dsn)
    if eng == "mssql":
        return MSSQLWireClient(dsn)
    return PGWireClient(dsn)

ALL_PERMISSIONS = (
    "map:read",
    "map:write",
    "devices:power",
    "ansible:run",
    "settings:write",
    "users:manage",
    "audit:read",
    "passwords:use",
    *RIGHTS,
)

DEFAULT_GROUPS = [
    ("Administrators", list(ALL_PERMISSIONS), "Full administrative access"),
    ("Network Engineers", ["map:read", "map:write", "devices:power", "ansible:run", "audit:read"], "Edit topology, run diagnostics & Ansible"),
    ("Operators", ["map:read", "devices:power", "audit:read"], "View maps & trigger power/WoL actions"),
    ("Viewers", ["map:read"], "Read-only access across maps & stats"),
    ("CMDB & ITAM", list(RIGHTS), "Only the CMDB and IT asset management, read and write"),
    ("ITAM", ["itam:read", "itam:write"], "Only IT asset management, for example for finance"),
    ("Passwords only", ["passwords:use"], "Uses the passwords of teams without changing them, and has own ones; sees nothing else of Z9"),
]


def _hash_password(password: str, salt_hex: str | None = None) -> str:
    salt = bytes.fromhex(salt_hex) if salt_hex else os.urandom(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, 200_000)
    return f"pbkdf2$200000${salt.hex()}${dk.hex()}"


def _verify_password(password: str, stored: str) -> bool:
    try:
        scheme, iters_s, salt_hex, dk_hex = stored.split("$", 3)
        if scheme != "pbkdf2":
            return False
        dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), bytes.fromhex(salt_hex), int(iters_s))
        return hmac.compare_digest(dk.hex(), dk_hex)
    except Exception:
        return False


def detect_tls_mode(dsn: str) -> str:
    """Return the TLS mode encoded in a database DSN: 'prefer', 'require', 'verify-full', 'disable', or '' for SQLite."""
    eng = detect_db_engine(dsn)
    if eng == "sqlite":
        return ""
    _, _, query = str(dsn or "").partition("?")
    params: dict[str, str] = {}
    for pair in query.split("&"):
        if "=" in pair:
            k, v = pair.split("=", 1)
            params[k.strip().lower()] = v.strip().lower()
    if eng == "mssql":
        return "require" if (params.get("trustservercertificate") or "true") in ("1", "true", "yes") else "verify-full"  # as mssql_client reads it
    mode = params.get("sslmode", "prefer")
    if mode in ("verify-full", "verify-ca"):
        return "verify-full"
    if mode in ("require", "disable"):
        return mode
    return "prefer"


def apply_tls_mode(dsn: str, tls_mode: str) -> str:
    """Apply a chosen TLS mode ('prefer', 'require', 'verify-full', 'disable') to a database DSN."""
    raw = str(dsn or "").strip()
    if not raw:
        return raw
    eng = detect_db_engine(raw)
    if eng == "sqlite":
        return raw
    mode = str(tls_mode or "").strip().lower()
    base, sep, query = raw.partition("?")
    kept: list[str] = []
    if sep:
        drop_key = "trustservercertificate" if eng == "mssql" else "sslmode"
        for pair in query.split("&"):
            if not pair:
                continue
            k = pair.split("=", 1)[0].strip().lower()
            if k != drop_key:
                kept.append(pair)
    if eng == "mssql":
        kept.append("trustServerCertificate=false" if mode == "verify-full" else "trustServerCertificate=true")
    else:
        safe = mode if mode in ("prefer", "require", "verify-full", "disable") else "prefer"
        kept.append(f"sslmode={safe}")
    return f"{base}?{'&'.join(kept)}"


def get_business_public_config(saved: dict[str, Any]) -> dict[str, Any]:
    bm = (saved or {}).get("businessMode") or {}
    dsn = str(bm.get("dsn") or "")
    # The password can hold an @, and can also stand after the ?
    masked = re.sub(r"(://[^:/@]*:)(.+)(@)", r"\1••••••\3", dsn.partition("?")[0])
    if "?" in dsn:
        masked += "?" + re.sub(r"(?i)((?:^|&)[^=&]*(?:pass|pwd)[^=&]*=)[^&]*", r"\1••••••", dsn.partition("?")[2])
    return {
        "enabled": bool(bm.get("enabled", False)),
        "hasDsn": bool(dsn),
        "dsnMasked": masked,
        "engine": detect_db_engine(dsn),
        "tlsMode": detect_tls_mode(dsn),
        "sessionTtlHours": int(bm.get("sessionTtlHours") or 24),
        "accounts": accounts_on(saved),
        "onlyHere": bool(os.environ.get("Z9_ONLY_HERE")),  # the Windows program of one user: no other computer can reach it
        "storeApp": bool(os.environ.get("Z9_STORE_APP")),
        "publicNetwork": public_network(),  # the Windows service or the open Store app, and the firewall keeps the others away
    }


def save_business_config(saved: dict[str, Any], body: dict[str, Any]) -> dict[str, Any]:
    bm = dict((saved or {}).get("businessMode") or {})
    if "enabled" in body:
        bm["enabled"] = bool(body.get("enabled"))
    if body.get("dsn"):
        bm["dsn"] = str(body.get("dsn")).strip()
    if body.get("tlsMode") and bm.get("dsn"):
        bm["dsn"] = apply_tls_mode(bm["dsn"], str(body.get("tlsMode")))
    if "sessionTtlHours" in body:
        try:
            bm["sessionTtlHours"] = max(1, min(720, int(body.get("sessionTtlHours") or 24)))
        except Exception:
            bm["sessionTtlHours"] = 24
    saved["businessMode"] = bm
    return get_business_public_config(saved)


def _get_dsn(saved: dict[str, Any], override_dsn: str = "") -> str:
    dsn = (override_dsn or "").strip() or str(((saved or {}).get("businessMode") or {}).get("dsn") or "").strip()
    if not dsn:
        raise KeyedError("bmErrNoDb", "Enter the address of the database first.")
    return dsn


# Without Business Mode the accounts are in this file of the data folder. serve_map says which folder that is.
LOCAL_FILE = "accounts.db"
local_dir: Callable[[], Path] | None = None
_LOCAL_LOCK = threading.Lock()
_local_ready: set[str] = set()


def _business_dsn(saved: dict[str, Any]) -> str:
    """The database of Business Mode while it is on, or ""."""
    bm = (saved or {}).get("businessMode") or {}
    return str(bm.get("dsn") or "").strip() if bm.get("enabled") else ""


def _local_path() -> Path | None:
    return local_dir() / LOCAL_FILE if local_dir else None


def _accounts_dsn(saved: dict[str, Any]) -> str:
    """The one place where the accounts are: the database of Business Mode, or the file in the data folder."""
    path = _local_path()
    return _business_dsn(saved) or ("sqlite:///" + path.resolve().as_posix() if path else _get_dsn(saved))


def _open_accounts(saved: dict[str, Any]) -> Any:
    dsn, path = _accounts_dsn(saved), _local_path()
    if path and not _business_dsn(saved):
        with _LOCAL_LOCK:
            if dsn not in _local_ready or not path.is_file():
                with open_db_client(dsn) as db:
                    ensure_schema(db, first_admin=False)
                try:
                    os.chmod(path, 0o600)  # password hashes
                except OSError:
                    pass
                _local_ready.add(dsn)
    return open_db_client(dsn)


def accounts_on(saved: dict[str, Any]) -> bool:
    """Whether somebody can sign in with an account of their own."""
    if _business_dsn(saved):
        return True
    path = _local_path()
    if not path or not path.is_file():
        return False
    try:
        with _open_accounts(saved) as db:
            return any(u["is_active"] for u in db.query("SELECT is_active FROM lanmap_users;"))
    except sqlite3.Error as exc:  # the sign-in page must open all the same, for the emergency code
        print(f"[accounts] {path.name} cannot be read: {exc}", file=sys.stderr, flush=True)
        return True


def has_administrator(saved: dict[str, Any]) -> bool:
    """Whether somebody can sign in with an account and manage this server. Accounts that cannot be read count as yes: a database
    that is down must not open the first setup again."""
    if _business_dsn(saved):
        return True
    path = _local_path()
    if not path or not path.is_file():
        return False
    try:
        with _open_accounts(saved) as db:
            return bool(_administrators(db))
    except sqlite3.Error as exc:
        print(f"[accounts] {path.name} cannot be read: {exc}", file=sys.stderr, flush=True)
        return True


def database_down(saved: dict[str, Any]) -> bool:
    """Whether Business Mode is on and its database does not let Z9 in. Asked where somebody waits, so for a few seconds only."""
    dsn = _business_dsn(saved)
    if not dsn:
        return False
    try:
        db = open_db_client(dsn)
        db.timeout = 4
        with db:
            db.query("SELECT 1 AS one;")
        return False
    except Exception as exc:  # each kind of database has its own errors
        print(f"[accounts] The database of Business Mode does not answer: {exc}", file=sys.stderr, flush=True)
        return True


def add_first_administrator(saved: dict[str, Any], username: str, password: str) -> dict[str, Any]:
    """The account of the first setup. Returns its row, for open_session()."""
    with _open_accounts(saved) as pg:
        rows = pg.query("SELECT id, permissions FROM lanmap_security_groups WHERE name = 'Administrators';")
        groups = [int(g["id"]) for g in rows]
        for g in rows:  # up to 6.0.0 the group could lose a permission that the first account needs
            have = set(map(str, g.get("permissions") or []))
            if not ADMIN_PERMISSIONS <= have:
                pg.query(f"UPDATE lanmap_security_groups SET permissions = {sql_lit(sorted(have | ADMIN_PERMISSIONS))} WHERE id = {int(g['id'])};")
    uid = upsert_user(saved, {"username": username, "password": password, "isActive": True, "groupIds": groups}, actor="first setup")["id"]
    return {"id": uid, "username": username}


ADMIN_PERMISSIONS = {"users:manage", "settings:write"}


def _administrators(pg: PGWireClient, changed: dict[int, list[str]] | None = None) -> set[int]:
    """The accounts that are on and may manage both users and settings. One with limits may not. changed: {group id: the permissions
    it is about to get}, to see who would be left."""
    limited = {int(r["id"]) for r in pg.query("SELECT id, access_limits FROM lanmap_users;") if r["access_limits"]} if _has_limits(pg) else set()
    perms: dict[int, set[str]] = {}
    for r in pg.query("SELECT u.id, u.is_active, g.id AS group_id, g.permissions FROM lanmap_users u "
                      "JOIN lanmap_user_groups ug ON ug.user_id = u.id JOIN lanmap_security_groups g ON g.id = ug.group_id;"):
        if r["is_active"] and int(r["id"]) not in limited:
            perms.setdefault(int(r["id"]), set()).update(map(str, (changed or {}).get(int(r["group_id"]), r.get("permissions") or [])))
    return {uid for uid, have in perms.items() if ADMIN_PERMISSIONS <= have}


def administrators_in(saved: dict[str, Any], path: Path) -> tuple[int, int]:
    """How many accounts and administrators a data folder has that is not in use here; path: its accounts file."""
    if _business_dsn(saved):  # they stay in the database, which the new server uses too
        return 0, 1
    if not path.is_file():
        return 0, 0
    try:
        with open_db_client("sqlite:///" + path.resolve().as_posix()) as db:
            return len(db.query("SELECT id FROM lanmap_users;")), len(_administrators(db))
    except (sqlite3.Error, RuntimeError, ValueError):
        return 0, 0


def _keep_an_administrator(pg: PGWireClient, gid: int, perms: list[str]) -> None:
    """Refuses a change of a group that leaves nobody who can manage this server: the first setup would come up again."""
    if _administrators(pg) and not _administrators(pg, {gid: perms}):
        raise ValueError("Nobody would be left who may manage users and settings. Nothing was changed.")


def check_ready(dsn: str) -> None:
    """Business Mode asks everyone to sign in, so it is only turned on when someone can. Raises otherwise."""
    with open_db_client(dsn) as pg:
        try:
            ready = bool(_administrators(pg))
        except Exception:  # no tables
            ready = False
    if not ready:
        raise KeyedError("bmErrNotReady", "This database has no Z9 tables or administrator yet. Create them with the button below, "
                                          "then turn Business Mode on.")


def test_pg_connection(dsn: str) -> dict[str, Any]:
    with open_db_client(dsn) as pg:
        rows = pg.query("SELECT version() AS ver, current_database() AS db, current_user AS usr;")
        r0 = rows[0] if rows else {}
        eng = detect_db_engine(dsn)
        return {
            "ok": True,
            "engine": eng,
            "version": str(r0.get("ver") or eng.upper()),
            "database": str(r0.get("db") or ""),
            "user": str(r0.get("usr") or ""),
        }


# The first admin used to get the password "admin". Now it gets a random one, shown once by the migration;
# an admin account that still has "admin" from an older version cannot sign in with it.
DEFAULT_ADMIN_PW_REFUSED = ("The admin account still has the default password, which is no longer accepted. "
                            "Another administrator must set a new password for admin in Settings → Users & Security Groups. If there is none, "
                            "sign in with an emergency code from the server.")
ADMIN_PW_NOT_ALLOWED = 'Choose a different password: "admin" is not allowed for the admin account.'


def _ensure_columns(pg: PGWireClient) -> None:
    """Older databases lack the ID of the sign-in service, the email address, or the limits of an account."""
    for column in ("oidc_sub", "email", "access_limits"):
        look = f"SELECT {column} FROM lanmap_users LIMIT 1;"
        try:
            pg.query(look)
            continue
        except Exception:
            pass
        try:
            pg.query(f"ALTER TABLE lanmap_users ADD COLUMN {column} TEXT NOT NULL DEFAULT '';")
        except Exception:
            pg.query(look)  # another request may have added it just now; if not, this says what is wrong


def _has_limits(pg: PGWireClient) -> bool:
    """Whether the database knows limits: check_ready() looks at one that an older version may have made."""
    try:
        pg.query("SELECT access_limits FROM lanmap_users LIMIT 1;")
        return True
    except Exception:
        return False


def ensure_schema(pg: PGWireClient, first_admin: bool = True) -> str | None:
    """Creates the tables and groups. Returns the first admin's random password when it creates that account."""
    pg.query("""
    CREATE TABLE IF NOT EXISTS lanmap_security_groups (
      id SERIAL PRIMARY KEY,
      name TEXT UNIQUE NOT NULL,
      permissions JSONB NOT NULL DEFAULT '[]'::jsonb,
      description TEXT NOT NULL DEFAULT ''
    );
    CREATE TABLE IF NOT EXISTS lanmap_users (
      id SERIAL PRIMARY KEY,
      username TEXT UNIQUE NOT NULL,
      display_name TEXT NOT NULL DEFAULT '',
      password_hash TEXT NOT NULL,
      is_active BOOLEAN NOT NULL DEFAULT TRUE,
      oidc_sub TEXT NOT NULL DEFAULT '',
      email TEXT NOT NULL DEFAULT '',
      access_limits TEXT NOT NULL DEFAULT '',
      created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
    );
    CREATE TABLE IF NOT EXISTS lanmap_user_groups (
      user_id INTEGER NOT NULL REFERENCES lanmap_users(id) ON DELETE CASCADE,
      group_id INTEGER NOT NULL REFERENCES lanmap_security_groups(id) ON DELETE CASCADE,
      PRIMARY KEY (user_id, group_id)
    );
    CREATE TABLE IF NOT EXISTS lanmap_sessions (
      token_hash TEXT PRIMARY KEY,
      user_id INTEGER NOT NULL REFERENCES lanmap_users(id) ON DELETE CASCADE,
      ip_addr TEXT NOT NULL DEFAULT '',
      user_agent TEXT NOT NULL DEFAULT '',
      created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
      expires_at TIMESTAMPTZ NOT NULL
    );
    CREATE TABLE IF NOT EXISTS lanmap_topology_state (
      id INTEGER PRIMARY KEY DEFAULT 1,
      version INTEGER NOT NULL DEFAULT 1,
      data JSONB NOT NULL,
      updated_by TEXT NOT NULL DEFAULT 'system',
      updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
    );
    CREATE TABLE IF NOT EXISTS lanmap_topology_revisions (
      version INTEGER PRIMARY KEY,
      data JSONB NOT NULL,
      updated_by TEXT NOT NULL DEFAULT 'system',
      created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
    );
    CREATE TABLE IF NOT EXISTS lanmap_user_prefs (
      user_id INTEGER PRIMARY KEY REFERENCES lanmap_users(id) ON DELETE CASCADE,
      prefs JSONB NOT NULL DEFAULT '{}'::jsonb,
      updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
    );
    CREATE TABLE IF NOT EXISTS lanmap_audit_log (
      id BIGSERIAL PRIMARY KEY,
      ts TIMESTAMPTZ NOT NULL DEFAULT NOW(),
      user_id INTEGER,
      username TEXT NOT NULL DEFAULT 'system',
      action TEXT NOT NULL,
      target TEXT NOT NULL DEFAULT '',
      details JSONB NOT NULL DEFAULT '{}'::jsonb
    );
    """)

    for gname, perms, desc in DEFAULT_GROUPS:
        pg.query(
            f"INSERT INTO lanmap_security_groups (name, permissions, description) "
            f"VALUES ({sql_lit(gname)}, {sql_lit(perms)}, {sql_lit(desc)}) "
            f"ON CONFLICT (name) DO NOTHING;"
        )
    _ensure_columns(pg)

    if first_admin and not int(pg.query("SELECT COUNT(*) AS c FROM lanmap_users;")[0]["c"]):
        return _make_admin(pg)
    return None


def _make_admin(pg: PGWireClient) -> str:
    """The account "admin" with a random password, which this returns."""
    first_pw = secrets.token_urlsafe(12)
    uid = int(pg.query(
        f"INSERT INTO lanmap_users (username, display_name, password_hash, oidc_sub) "
        f"VALUES ('admin', 'Administrator', {sql_lit(_hash_password(first_pw))}, 'local') RETURNING id;"
    )[0]["id"])
    for g in pg.query("SELECT id FROM lanmap_security_groups WHERE name = 'Administrators';"):
        pg.query(f"INSERT INTO lanmap_user_groups (user_id, group_id) VALUES ({uid}, {int(g['id'])}) ON CONFLICT DO NOTHING;")
    return first_pw


def _copy_accounts(src: PGWireClient, dst: PGWireClient) -> list[str]:
    """Adds the accounts with their groups and preferences to dst. An account that is there already stays as it is; returns the
    names of those that have another password there."""
    _ensure_columns(src)
    _ensure_columns(dst)
    there = {account_key(u["username"]): u["password_hash"] for u in dst.query("SELECT username, password_hash FROM lanmap_users;")}
    names = {int(g["id"]): str(g["name"]) for g in src.query("SELECT id, name FROM lanmap_security_groups;")}
    for g in src.query("SELECT name, permissions, description FROM lanmap_security_groups;"):
        dst.query(f"INSERT INTO lanmap_security_groups (name, permissions, description) VALUES ({sql_lit(g['name'])}, "
                  f"{sql_lit(list(g.get('permissions') or []))}, {sql_lit(g['description'])}) ON CONFLICT (name) DO NOTHING;")
    ids = {str(g["name"]): int(g["id"]) for g in dst.query("SELECT id, name FROM lanmap_security_groups;")}
    member = src.query("SELECT user_id, group_id FROM lanmap_user_groups;")
    prefs = {int(r["user_id"]): r["prefs"] for r in src.query("SELECT user_id, prefs FROM lanmap_user_prefs;")}
    other = []
    for u in src.query("SELECT id, username, display_name, password_hash, is_active, oidc_sub, email, access_limits FROM lanmap_users ORDER BY id;"):
        have = there.get(account_key(u["username"]))
        if have is not None:
            other += [str(u["username"])] if have != u["password_hash"] else []
            continue
        uid = int(dst.query("INSERT INTO lanmap_users (username, display_name, password_hash, is_active, oidc_sub, email, access_limits) VALUES (" + ", ".join(
            sql_lit(v) for v in (u["username"], u["display_name"], u["password_hash"], bool(u["is_active"]), u["oidc_sub"], u["email"], u["access_limits"])) + ") RETURNING id;")[0]["id"])
        for gid in {ids[names[int(m["group_id"])]] for m in member if int(m["user_id"]) == int(u["id"])}:
            dst.query(f"INSERT INTO lanmap_user_groups (user_id, group_id) VALUES ({uid}, {gid}) ON CONFLICT DO NOTHING;")
        if isinstance(prefs.get(int(u["id"])), dict):
            dst.query(f"INSERT INTO lanmap_user_prefs (user_id, prefs) VALUES ({uid}, {sql_lit(prefs[int(u['id'])])});")
    return other


def _drop_local_accounts(db: PGWireClient) -> None:
    for table in ("sessions", "user_groups", "user_prefs", "users"):
        db.query(f"DELETE FROM lanmap_{table};")


def move_accounts_in(dsn: str) -> list[str]:
    """Before Business Mode goes on: the accounts of the data folder go into its database. Returns as _copy_accounts."""
    path = _local_path()
    if not path or not path.is_file():
        return []
    with _open_accounts({}) as local, open_db_client(dsn) as pg:
        return _copy_accounts(local, pg)


def forget_local_accounts() -> None:
    """After Business Mode went on: an old password must not work again when it is turned off one day."""
    path = _local_path()
    if path and path.is_file():
        with _open_accounts({}) as local:
            _drop_local_accounts(local)


def move_accounts_out(dsn: str) -> None:
    """Before Business Mode goes off: its accounts go into the data folder, in place of any that are still there."""
    if not local_dir:
        return
    with open_db_client(dsn) as pg, _open_accounts({}) as local:
        local.query("BEGIN IMMEDIATE;")  # closed without COMMIT, everything stays as it was
        _drop_local_accounts(local)
        local.query("DELETE FROM lanmap_security_groups;")
        _copy_accounts(pg, local)
        local.query("COMMIT;")


def migrate_json_to_pg(saved: dict[str, Any], topo: dict[str, Any], override_dsn: str = "") -> dict[str, Any]:
    dsn = _get_dsn(saved, override_dsn)
    with open_db_client(dsn) as pg:
        ensure_schema(pg, first_admin=False)
        move_accounts_in(dsn)
        taken = any(account_key(u["username"]) == "admin" for u in pg.query("SELECT username FROM lanmap_users;"))
        first_pw = None if taken or _administrators(pg) else _make_admin(pg)
        cur = pg.query("SELECT version FROM lanmap_topology_state WHERE id = 1;")
        if cur:
            ver = int(cur[0]["version"]) + 1
            pg.query(
                f"UPDATE lanmap_topology_state SET version = {ver}, data = {sql_lit(topo)}, "
                f"updated_by = 'migration', updated_at = NOW() WHERE id = 1;"
            )
        else:
            ver = 1
            pg.query(
                f"INSERT INTO lanmap_topology_state (id, version, data, updated_by) "
                f"VALUES (1, 1, {sql_lit(topo)}, 'migration');"
            )
        pg.query(
            f"INSERT INTO lanmap_topology_revisions (version, data, updated_by) "
            f"VALUES ({ver}, {sql_lit(topo)}, 'migration') ON CONFLICT (version) DO NOTHING;"
        )
        log_audit(pg, None, "migration", "migrate_json_to_pg", "topology", {"version": ver})
    res: dict[str, Any] = {"ok": True, "version": ver}
    if first_pw:  # only when this migration created the admin account; never stored in clear
        res.update({"defaultUser": "admin", "defaultPassword": first_pw})
    return res


def log_audit(pg: PGWireClient, user_id: int | None, username: str, action: str, target: str = "", details: dict[str, Any] | None = None) -> None:
    pg.query(
        f"INSERT INTO lanmap_audit_log (user_id, username, action, target, details) "
        f"VALUES ({sql_lit(user_id)}, {sql_lit(username)}, {sql_lit(action)}, {sql_lit(target)}, {sql_lit(details or {})});"
    )


def pg_load_topology(saved: dict[str, Any]) -> tuple[dict[str, Any], int] | None:
    bm = (saved or {}).get("businessMode") or {}
    if not bm.get("enabled") or not bm.get("dsn"):
        return None
    with open_db_client(bm["dsn"]) as pg:
        rows = pg.query("SELECT version, data FROM lanmap_topology_state WHERE id = 1;")
        if not rows:
            return None
        data = rows[0]["data"]
        ver = int(rows[0]["version"])
        if isinstance(data, dict):
            meta = data.setdefault("meta", {})
            if isinstance(meta, dict):
                meta["pgVersion"] = ver
            return data, ver
    return None


class MapConflict(RuntimeError):
    """The map in the database is newer than the one to save."""

    def refusal(self) -> dict[str, Any]:
        return {"ok": False, "conflict": True, "error_key": "bmErrConflict",
                "error": "Someone else saved the map at the same time. Load the page again and repeat the change."}


_KEEP_REVISIONS = 200


def _add_revision(pg: PGWireClient, version: int, topo: dict[str, Any], username: str) -> None:
    pg.query(
        f"INSERT INTO lanmap_topology_revisions (version, data, updated_by) "
        f"VALUES ({version}, {sql_lit(topo)}, {sql_lit(username)}) ON CONFLICT (version) DO NOTHING;"
    )
    if version > _KEEP_REVISIONS:  # each one is a whole map
        pg.query(f"DELETE FROM lanmap_topology_revisions WHERE version <= {version - _KEEP_REVISIONS};")


def pg_store_server_map(saved: dict[str, Any], topo: dict[str, Any]) -> tuple[int, bool] | None:
    """Keeps a map that the server itself changed (scans, device syncs, restores). None: it is not kept in a database.

    A map loaded from the database is written over the same version, so open editors can still save. A map without a
    version from the database (a backup, an import) becomes a new one. Returns (version, is it a new one)."""
    bm = (saved or {}).get("businessMode") or {}
    if not bm.get("enabled") or not bm.get("dsn"):
        return None
    loaded = (topo.get("meta") or {}).get("pgVersion")
    with open_db_client(bm["dsn"]) as pg:
        try:
            rows = pg.query("SELECT version FROM lanmap_topology_state WHERE id = 1;")
        except Exception:
            return None  # no tables yet: load_topology() reads the file too
        cur = int(rows[0]["version"]) if rows else 0
        if not loaded:
            new = cur + 1
            if rows:
                done = pg.query(f"UPDATE lanmap_topology_state SET version = {new}, data = {sql_lit(topo)}, updated_by = 'system', "
                                f"updated_at = NOW() WHERE id = 1 AND version = {cur} RETURNING version;")
                if not done:
                    raise MapConflict("CONFLICT: the map was saved at the same time")
            else:
                pg.query(f"INSERT INTO lanmap_topology_state (id, version, data, updated_by) VALUES (1, {new}, {sql_lit(topo)}, 'system');")
            _add_revision(pg, new, topo, "system")
            log_audit(pg, None, "system", "topology.replace", "topology", {"version": new, "nodes": len(topo.get("nodes") or [])})
            return new, True
        done = pg.query(f"UPDATE lanmap_topology_state SET data = {sql_lit(topo)}, updated_at = NOW() "
                        f"WHERE id = 1 AND version = {int(loaded)} RETURNING version;")
        if not done:
            raise MapConflict(f"CONFLICT: the map has version {cur}, this change was made to version {loaded}")
        return cur, False


def pg_save_topology(saved: dict[str, Any], topo: dict[str, Any], *, expected_version: int | None = None, username: str = "system", user_id: int | None = None) -> int | None:
    bm = (saved or {}).get("businessMode") or {}
    if not bm.get("enabled") or not bm.get("dsn"):
        return None
    with open_db_client(bm["dsn"]) as pg:
        rows = pg.query("SELECT version FROM lanmap_topology_state WHERE id = 1;")
        if not rows:
            new_ver = 1
            pg.query(f"INSERT INTO lanmap_topology_state (id, version, data, updated_by) VALUES (1, 1, {sql_lit(topo)}, {sql_lit(username)});")
        else:
            cur_ver = int(rows[0]["version"])
            if expected_version is not None and int(expected_version) != cur_ver:
                raise MapConflict(f"CONFLICT: Topology was updated by another user (your version={expected_version}, server version={cur_ver})")
            new_ver = cur_ver + 1
            upd = pg.query(
                f"UPDATE lanmap_topology_state SET version = {new_ver}, data = {sql_lit(topo)}, "
                f"updated_by = {sql_lit(username)}, updated_at = NOW() WHERE id = 1 AND version = {cur_ver} RETURNING version;"
            )
            if not upd:
                raise MapConflict(f"CONFLICT: Concurrent topology update detected (expected version={cur_ver})")
        _add_revision(pg, new_ver, topo, username)
        log_audit(pg, user_id, username, "topology.save", "topology", {"version": new_ver, "nodes": len(topo.get("nodes") or [])})
        return new_ver


def local_accounts_file(data_dir: Path) -> bytes:
    """accounts.db for a backup, without the sessions: worthless in a restore, dangerous in other hands. b"" without accounts."""
    path = Path(data_dir) / LOCAL_FILE
    if not path.is_file():
        return b""
    fd, name = tempfile.mkstemp(prefix="z9_accounts_")  # only its owner can read it
    os.close(fd)
    try:
        src, dst = sqlite3.connect(path, timeout=10), sqlite3.connect(name)
        try:
            src.backup(dst)  # with what is still in the log next to the file
            dst.execute("DELETE FROM lanmap_sessions")
            dst.commit()
            dst.execute("PRAGMA journal_mode=DELETE")
            dst.execute("VACUUM")
        finally:
            src.close()
            dst.close()
        return Path(name).read_bytes()
    finally:
        os.unlink(name)


COPIED = ("username", "display_name", "password_hash", "is_active", "oidc_sub", "email")


def export_local_accounts(saved: dict[str, Any]) -> dict[str, Any] | None:
    """The accounts for a standby server. None when they are in the database of Business Mode, or when nobody could manage
    the standby with them."""
    path = _local_path()
    if _business_dsn(saved) or not path or not path.is_file():
        return None
    with _open_accounts(saved) as db:
        _ensure_columns(db)
        if not _administrators(db):
            return None
        groups = db.query("SELECT id, name, permissions, description FROM lanmap_security_groups ORDER BY id;")
        names = {int(g["id"]): g["name"] for g in groups}
        member = db.query("SELECT user_id, group_id FROM lanmap_user_groups;")
        users = [{**{k: u[k] for k in (*COPIED, "access_limits")}, "groups": [names[int(m["group_id"])] for m in member if int(m["user_id"]) == int(u["id"])]}
                 for u in db.query(f"SELECT id, {', '.join(COPIED)}, access_limits FROM lanmap_users ORDER BY id;")]
    return {"users": users, "groups": [{k: g[k] for k in ("name", "permissions", "description")} for g in groups],
            "twoFactor": (saved.get("businessMode") or {}).get("totpUsers") or {}}


def load_local_accounts(saved: dict[str, Any], copy: dict[str, Any]) -> bool:
    """On the standby: the accounts become those of the main server. Who is signed in here stays so, unless the password
    changed or the account is off or gone. False: this server keeps its accounts in a database."""
    if _business_dsn(saved) or not local_dir:
        return False
    with _open_accounts(saved) as db:
        _ensure_columns(db)
        db.query("BEGIN IMMEDIATE;")  # closed without COMMIT, everything stays as it was
        db.query("DELETE FROM lanmap_user_groups;")
        db.query("DELETE FROM lanmap_security_groups;")
        for g in copy["groups"]:
            db.query("INSERT INTO lanmap_security_groups (name, permissions, description) VALUES "
                     f"({sql_lit(str(g['name']))}, {sql_lit([str(p) for p in g['permissions']])}, {sql_lit(str(g['description']))});")
        ids = {g["name"]: int(g["id"]) for g in db.query("SELECT id, name FROM lanmap_security_groups;")}
        here = {u["username"]: u for u in db.query("SELECT id, username, password_hash FROM lanmap_users;")}
        for name in set(here) - {str(u["username"]) for u in copy["users"]}:
            for table, col in (("sessions", "user_id"), ("user_prefs", "user_id"), ("users", "id")):
                db.query(f"DELETE FROM lanmap_{table} WHERE {col} = {int(here[name]['id'])};")
        for u in copy["users"]:
            row = {**{k: str(u[k]) for k in COPIED}, "is_active": bool(u["is_active"]),
                   "access_limits": str(u.get("access_limits") or "")}  # a main server from before the limits has none
            old = here.get(row["username"])
            if old:
                uid = int(old["id"])
                db.query("UPDATE lanmap_users SET " + ", ".join(f"{k} = {sql_lit(v)}" for k, v in row.items()) + f" WHERE id = {uid};")
                if old["password_hash"] != row["password_hash"] or not row["is_active"]:
                    db.query(f"DELETE FROM lanmap_sessions WHERE user_id = {uid};")
            else:
                uid = int(db.query(f"INSERT INTO lanmap_users ({', '.join(row)}) VALUES ({', '.join(map(sql_lit, row.values()))}) RETURNING id;")[0]["id"])
            for g in u["groups"]:
                db.query(f"INSERT INTO lanmap_user_groups (user_id, group_id) VALUES ({uid}, {ids[g]});")
        if not _administrators(db):
            raise KeyedError("standbyErrHaFile", "This is no copy from a Z9 server.")
        db.query("COMMIT;")
    return True


class SignInError(ValueError):
    """A refused sign-in, with the key of its translation."""

    def __init__(self, text: str, error_key: str) -> None:
        super().__init__(text)
        self.error_key = error_key

    def refusal(self) -> dict[str, Any]:
        return {"ok": False, "error_key": self.error_key, "error": str(self)}


def account_key(username: str) -> str:
    """One key for all spellings of a name that a database may take for the same (case, accents, spaces)."""
    plain = unicodedata.normalize("NFKD", str(username or "").strip().casefold())
    return "".join(c for c in plain if not unicodedata.combining(c))[:64]


def _find_account(pg: PGWireClient, typed: str) -> list[dict[str, Any]]:
    """The account with this username and then the one with this email address: single sign-on can have made a username of it."""
    name = str(typed or "").strip()
    look = "SELECT id, username, display_name, password_hash, is_active FROM lanmap_users WHERE "
    rows = pg.query(look + f"username = {sql_lit(name)};")
    if "@" in name:
        _ensure_columns(pg)
        rows += [u for u in pg.query(look + f"email = {sql_lit(name.lower())};") if u["id"] not in {r["id"] for r in rows}]
    return rows


def _checked_email(value: Any) -> str:
    text = str(value or "").strip().lower()
    if text and not (len(text) <= 200 and re.fullmatch(r"[^\s@<>\"',;]+@[^\s@<>\"',;]+", text)):
        raise KeyedError("bmErrEmailBad", "This is not an email address.")
    return text


def account_name(saved: dict[str, Any], username: str) -> str:
    """The name as the database has it, or "" when there is no such account. An email address counts too."""
    with _open_accounts(saved) as pg:
        rows = _find_account(pg, username)
    return str(rows[0]["username"]) if rows else ""


_NOBODY = _hash_password(secrets.token_urlsafe(16))  # checked for a name that does not exist, so both take as long


def login_user(saved: dict[str, Any], username: str, password: str, *, ip_addr: str = "", user_agent: str = "",
               second_factor: Callable[[str], None] | None = None) -> dict[str, Any]:
    """second_factor gets the account name after the password was right, and raises to refuse; only then is there a session."""
    u = (username or "").strip()
    p = password or ""
    if not u or not p:
        raise SignInError("Enter your username and password.", "signInErrEmpty")
    with _open_accounts(saved) as pg:
        rows = _find_account(pg, u)
        usr = next((r for r in rows if _verify_password(p, r["password_hash"])), None)
        if usr is None:
            if not rows:
                _verify_password(p, _NOBODY)
            log_audit(pg, None, u[:100], "auth.login_failed", ip_addr, {})
            raise SignInError("Wrong username or password.", "signInErrWrong")
        if usr["username"] == "admin" and p == "admin":
            log_audit(pg, int(usr["id"]), u, "auth.login_refused_default_password", ip_addr, {})
            raise SignInError(DEFAULT_ADMIN_PW_REFUSED, "helpErrDefaultPwRefused")
        if not usr["is_active"]:
            raise SignInError("This account is disabled.", "signInErrDisabled")
        if second_factor:
            try:
                second_factor(str(usr["username"]))
            except ValueError:
                log_audit(pg, int(usr["id"]), usr["username"], "auth.login_refused_2fa", ip_addr, {})
                raise
    return open_session(saved, usr, "auth.login", ip_addr=ip_addr, user_agent=user_agent)


def open_session(saved: dict[str, Any], usr: dict[str, Any], action: str, *, ip_addr: str = "", user_agent: str = "") -> dict[str, Any]:
    """A session for an account that has proved who it is; action says in the audit log how."""
    ttl_h = int(((saved or {}).get("businessMode") or {}).get("sessionTtlHours") or 24)
    with _open_accounts(saved) as pg:
        pg.query("DELETE FROM lanmap_sessions WHERE expires_at <= NOW();")
        tok = "lmb_" + secrets.token_urlsafe(32)
        tok_h = hashlib.sha256(tok.encode("utf-8")).hexdigest()
        pg.query(
            f"INSERT INTO lanmap_sessions (token_hash, user_id, ip_addr, user_agent, expires_at) "
            f"VALUES ({sql_lit(tok_h)}, {int(usr['id'])}, {sql_lit(ip_addr[:64])}, {sql_lit(user_agent[:180])}, NOW() + INTERVAL '{ttl_h} hours');"
        )
        log_audit(pg, int(usr["id"]), usr["username"], action, ip_addr, {})
    return {"ok": True, "token": tok, "user": get_session_user(saved, tok)}


_limits_known: set[str] = set()  # the databases that have the column


def get_session_user(saved: dict[str, Any], token: str | None) -> dict[str, Any] | None:
    path = _local_path()
    if not token or not str(token).startswith("lmb_") or not (_business_dsn(saved) or (path and path.is_file())):
        return None
    tok_h = hashlib.sha256(str(token).encode("utf-8")).hexdigest()
    try:
        with _open_accounts(saved) as pg:
            if _accounts_dsn(saved) not in _limits_known:  # sessions from before an update go on
                _ensure_columns(pg)
                _limits_known.add(_accounts_dsn(saved))
            rows = pg.query(
                f"SELECT u.id, u.username, u.display_name, u.is_active, u.access_limits "
                f"FROM lanmap_sessions s JOIN lanmap_users u ON u.id = s.user_id "
                f"WHERE s.token_hash = {sql_lit(tok_h)} AND s.expires_at > NOW();"
            )
            if not rows or not rows[0]["is_active"]:
                return None
            u = rows[0]
            g_rows = pg.query(
                f"SELECT g.id, g.name, g.permissions "
                f"FROM lanmap_user_groups ug JOIN lanmap_security_groups g ON g.id = ug.group_id "
                f"WHERE ug.user_id = {int(u['id'])};"
            )
            perms: set[str] = set()
            groups: list[str] = []
            for gr in g_rows:
                groups.append(gr["name"])
                for pm in (gr.get("permissions") or []):
                    perms.add(str(pm))
            limits = read_limits(u["access_limits"])
            return {
                "id": int(u["id"]),
                "username": u["username"],
                "displayName": u["display_name"] or u["username"],
                "groups": groups,
                "permissions": sorted(limited_permissions(perms, limits)),
                "limits": limits,
            }
    except Exception:
        return None


def logout_session(saved: dict[str, Any], token: str | None) -> None:
    if not token or not str(token).startswith("lmb_") or not accounts_on(saved):
        return
    tok_h = hashlib.sha256(str(token).encode("utf-8")).hexdigest()
    with _open_accounts(saved) as pg:
        pg.query(f"DELETE FROM lanmap_sessions WHERE token_hash = {sql_lit(tok_h)};")


def list_users_and_groups(saved: dict[str, Any]) -> dict[str, Any]:
    with _open_accounts(saved) as pg:
        _ensure_columns(pg)
        users = pg.query("SELECT id, username, display_name, email, is_active, created_at, access_limits FROM lanmap_users ORDER BY id;")
        groups = pg.query("SELECT id, name, permissions, description FROM lanmap_security_groups ORDER BY id;")
        ug = pg.query("SELECT user_id, group_id FROM lanmap_user_groups;")
        by_u: dict[int, list[int]] = {}
        codes = (saved.get("businessMode") or {}).get("totpUsers") or {}
        for r in ug:
            by_u.setdefault(int(r["user_id"]), []).append(int(r["group_id"]))
        for u in users:
            u["groupIds"] = by_u.get(int(u["id"]), [])
            u["limits"] = read_limits(u.pop("access_limits"))
            u["created_at"] = str(u.get("created_at") or "")
            u["twoFactor"] = bool((codes.get(str(u["username"]).strip().lower()) or {}).get("enabled"))
        admin = pg.query("SELECT password_hash FROM lanmap_users WHERE username = 'admin';")
        old_default = bool(admin) and _verify_password("admin", str(admin[0].get("password_hash") or ""))
        return {"ok": True, "users": users, "groups": groups, "allPermissions": list(ALL_PERMISSIONS),
                "adminHasDefaultPassword": old_default}


def account_rights(saved: dict[str, Any], username: str) -> dict[str, Any] | None:
    """What this account may do, its limits and groups, None when it is gone or switched off. For what it was given in an earlier session."""
    with _open_accounts(saved) as pg:
        _ensure_columns(pg)
        user = next((u for u in pg.query("SELECT id, is_active, access_limits FROM lanmap_users WHERE username = " + sql_lit(username) + ";") if u["is_active"]), None)
        if not user:
            return None
        mine = {int(r["group_id"]) for r in pg.query(f"SELECT group_id FROM lanmap_user_groups WHERE user_id = {int(user['id'])};")}
        groups = [g for g in pg.query("SELECT id, name, permissions FROM lanmap_security_groups;") if int(g["id"]) in mine]
        limits = read_limits(user["access_limits"])
        return {"id": int(user["id"]), "groups": [str(g["name"]) for g in groups], "limits": limits,
                "permissions": limited_permissions({str(p) for g in groups for p in g.get("permissions") or []}, limits)}


def account_may(saved: dict[str, Any], username: str, permission: str) -> bool:
    rights = account_rights(saved, username)
    return rights is not None and permission in rights["permissions"]


def account_active(saved: dict[str, Any], username: str) -> bool:
    with _open_accounts(saved) as pg:
        return any(u["is_active"] for u in pg.query(f"SELECT is_active FROM lanmap_users WHERE username = {sql_lit(username)};"))


def _gone() -> KeyedError:
    return KeyedError("bmErrNoUser", "This account or group no longer exists. Load the page again.")


def upsert_user(saved: dict[str, Any], body: dict[str, Any], actor: str = "admin", keep_token: str = "") -> dict[str, Any]:
    """Adds an account, or changes the one with this name; what the body leaves out stays as it was. A new password or an
    account turned off ends the sessions of that account, except keep_token (the caller's own)."""
    uname = str(body.get("username") or "").strip()
    dname = str(body.get("displayName") or "").strip()
    pw = str(body.get("password") or "")
    email = _checked_email(body.get("email"))
    group_ids = sorted({int(g) for g in (body.get("groupIds") or [])})
    limits = clean_limits(body.get("limits"))
    if not uname:
        raise KeyedError("bmErrNeedName", "Enter a username.")
    if uname == "admin" and pw == "admin":
        raise KeyedError("helpErrAdminPwNotAllowed", ADMIN_PW_NOT_ALLOWED)
    with _open_accounts(saved) as pg:
        _ensure_columns(pg)
        users = pg.query("SELECT id, username, email, is_active FROM lanmap_users;")
        old = next((u for u in users if u["username"] == uname), None)
        others = [u for u in users if u is not old]
        if email and any(account_key(email) in (account_key(u["username"]), account_key(u["email"])) for u in others):
            raise KeyedError("bmErrEmailTaken", "Another account already uses this email address.")
        active = bool(body.get("isActive", old["is_active"] if old else True))
        perms = {int(g["id"]): set(map(str, g.get("permissions") or [])) for g in pg.query("SELECT id, permissions FROM lanmap_security_groups;")}
        if not set(group_ids) <= set(perms):
            raise _gone()
        if old:
            uid = int(old["id"])
            admins = _administrators(pg)
            have = set().union(*(perms[g] for g in group_ids)) if group_ids else set()
            stays = active and not limits and ("groupIds" not in body or {"users:manage", "settings:write"} <= have)
            if admins == {uid} and not stays:
                raise KeyedError("bmErrLastAdmin", "Nobody could manage users and settings after this. "
                                                   "Make someone else an administrator first.")
            sets = [f"is_active = {sql_lit(active)}"]
            if dname:
                sets.append(f"display_name = {sql_lit(dname)}")
            if "email" in body:
                sets.append(f"email = {sql_lit(email)}")
            if "limits" in body:
                sets.append(f"access_limits = {sql_lit(write_limits(limits))}")
            if pw:
                sets.append(f"password_hash = {sql_lit(_hash_password(pw))}")
            pg.query(f"UPDATE lanmap_users SET {', '.join(sets)} WHERE id = {uid};")
            if pw or not active:
                keep = hashlib.sha256(str(keep_token or "").encode("utf-8")).hexdigest()
                pg.query(f"DELETE FROM lanmap_sessions WHERE user_id = {uid} AND token_hash <> {sql_lit(keep)};")
        else:
            twin = next((u["username"] for u in users if account_key(uname) in (account_key(u["username"]), account_key(u["email"]))), None)
            if twin:  # some databases, and the limit on wrong passwords, take the two for one account
                raise KeyedError("bmErrNameTaken", f"There is already an account with almost the same name: {twin}.", {"name": twin})
            if not pw:
                raise KeyedError("bmErrNeedPw", "A new account needs a password.")
            rows = pg.query(
                f"INSERT INTO lanmap_users (username, display_name, password_hash, is_active, oidc_sub, email, access_limits) "
                f"VALUES ({sql_lit(uname)}, {sql_lit(dname or uname)}, {sql_lit(_hash_password(pw))}, {sql_lit(active)}, 'local', {sql_lit(email)}, {sql_lit(write_limits(limits))}) RETURNING id;"
            )
            uid = int(rows[0]["id"])
        if "groupIds" in body:
            pg.query(f"DELETE FROM lanmap_user_groups WHERE user_id = {uid};")
            for gid in group_ids:
                pg.query(f"INSERT INTO lanmap_user_groups (user_id, group_id) VALUES ({uid}, {gid}) ON CONFLICT DO NOTHING;")
        log_audit(pg, None, actor, "user.upsert", uname, {"active": active, "groups": group_ids, **({"limits": limits} if "limits" in body else {})})
        return {"ok": True, "id": uid}


def delete_user(saved: dict[str, Any], uid: int, actor: str = "admin") -> str:
    """Gives the name of the account that is gone."""
    with _open_accounts(saved) as pg:
        rows = pg.query(f"SELECT username FROM lanmap_users WHERE id = {int(uid)};")
        if not rows:
            raise _gone()
        name = str(rows[0]["username"])
        if name == "admin":
            raise KeyedError("bmErrAdminDelete", "The built-in admin account cannot be deleted. You can turn it off instead.")
        if _administrators(pg) == {int(uid)}:
            raise KeyedError("bmErrLastAdmin", "Nobody could manage users and settings after this. "
                                               "Make someone else an administrator first.")
        for table in ("lanmap_sessions", "lanmap_user_groups", "lanmap_user_prefs"):  # MySQL ignores ON DELETE CASCADE written this way
            pg.query(f"DELETE FROM {table} WHERE user_id = {int(uid)};")
        pg.query(f"DELETE FROM lanmap_users WHERE id = {int(uid)};")
        log_audit(pg, None, actor, "user.delete", name, {"id": int(uid)})
        return name


def _oidc_id(oidc_sub: str) -> str:
    """issuer|sub as it is stored. MySQL keeps 255 characters, and two long IDs must not become the same one."""
    sub = str(oidc_sub or "").strip()
    return sub if len(sub) <= 255 else "sha256:" + hashlib.sha256(sub.encode("utf-8")).hexdigest()


def _oidc_binding(pg: PGWireClient, row: dict[str, Any]) -> str:
    """The provider's ID of an account, "local", or "" for one that has signed in through single sign-on before the ID was
    stored. The audit log tells the last two apart in a database made before that."""
    have = str(row.get("oidc_sub") or "").strip()
    if have:
        return have
    seen = pg.query(f"SELECT id FROM lanmap_audit_log WHERE user_id = {int(row['id'])} AND username = {sql_lit(str(row['username']))} "
                    "AND action = 'auth.oidc_login' LIMIT 1;")
    return "" if seen else "local"


def oidc_user_is(saved: dict[str, Any], username: str, oidc_name: str, oidc_sub: str) -> bool:
    """Whether the person who just signed in at the provider is the one behind this account."""
    with _open_accounts(saved) as pg:
        _ensure_columns(pg)
        rows = pg.query(f"SELECT id, username, oidc_sub FROM lanmap_users WHERE username = {sql_lit(username)};")
        if not rows:
            return False
        have = _oidc_binding(pg, rows[0])
    return have == _oidc_id(oidc_sub) if have else account_key(username) == account_key(oidc_name)


def login_or_provision_oidc_user(
    saved: dict[str, Any],
    username: str,
    display_name: str,
    group_name: str,
    *,
    oidc_sub: str = "",
    ip_addr: str = "",
    user_agent: str = "",
    may_be_new: bool = True,
    provider_groups: set[str] | None = None,
) -> str:
    """provider_groups: the names of the person's groups at the sign-in service. One that is also the name of a security group here which gives
    only the CMDB or ITAM puts them in it, and then not in Viewers, where somebody without a group comes."""
    # It would get this user's group, and the real administrator would lose theirs.
    if account_key(username) == "admin" and group_name != "Administrators":
        raise SignInError("The built-in admin account is not open to this single sign-on user.", "signInErrSsoAdmin")
    ttl_h = int(((saved or {}).get("businessMode") or {}).get("sessionTtlHours") or 24)
    sub_val = _oidc_id(oidc_sub)
    with _open_accounts(saved) as pg:
        ensure_schema(pg)
        # Compared here: some databases take upper and lower case for the same, and an ID differs by it.
        users = pg.query("SELECT id, username, is_active, oidc_sub FROM lanmap_users ORDER BY id;")
        rows = ([u for u in users if sub_val and str(u.get("oidc_sub") or "") == sub_val]
                or [u for u in users if u["username"] == username]
                or [u for u in users if account_key(u["username"]) == account_key(username)])
        if rows:
            if not rows[0].get("is_active", True):
                raise SignInError("This account is disabled.", "signInErrDisabled")
            existing_sub = _oidc_binding(pg, rows[0])
            if existing_sub == "local":
                raise SignInError("This username belongs to a local account and cannot be used with single sign-on.", "signInErrSsoSubMismatch")
            if existing_sub and existing_sub != sub_val:
                raise SignInError("This account is already linked to a different single sign-on identity.", "signInErrSsoSubMismatch")
            uid = int(rows[0]["id"])
            if group_name != "Administrators" and _administrators(pg) == {uid}:
                raise SignInError("You are the last administrator here, but the sign-in service puts you in a smaller group. "
                                  "Nothing was changed.", "signInErrSsoLastAdmin")
            if not existing_sub and sub_val:
                pg.query(f"UPDATE lanmap_users SET display_name = {sql_lit(display_name)}, oidc_sub = {sql_lit(sub_val)} WHERE id = {uid};")
            else:
                pg.query(f"UPDATE lanmap_users SET display_name = {sql_lit(display_name)} WHERE id = {uid};")
        elif not may_be_new:
            raise SignInError("New people cannot sign in with Google yet. An administrator has to enter the allowed domain in the single "
                              "sign-on settings first.", "signInErrSsoGoogle")
        else:
            pw_hash = _hash_password(secrets.token_urlsafe(32))
            ins = pg.query(
                f"INSERT INTO lanmap_users (username, display_name, password_hash, is_active, oidc_sub) "
                f"VALUES ({sql_lit(username)}, {sql_lit(display_name)}, {sql_lit(pw_hash)}, TRUE, {sql_lit(sub_val)}) RETURNING id;"
            )
            uid = int(ins[0]["id"])
        g_rows = pg.query(f"SELECT id FROM lanmap_security_groups WHERE name = {sql_lit(group_name)};")
        named = [g for g in pg.query("SELECT id, name, permissions FROM lanmap_security_groups;")
                 if g["name"] in (provider_groups or ()) and g.get("permissions") and set(map(str, g["permissions"])) <= set(RIGHTS)]
        if named and group_name == "Viewers" and "Viewers" not in (provider_groups or ()):
            g_rows = []
        if g_rows or named:
            pg.query(f"DELETE FROM lanmap_user_groups WHERE user_id = {uid};")
            for g in [*g_rows, *named]:
                pg.query(f"INSERT INTO lanmap_user_groups (user_id, group_id) VALUES ({uid}, {int(g['id'])}) ON CONFLICT DO NOTHING;")
        tok = "lmb_" + secrets.token_urlsafe(32)
        tok_h = hashlib.sha256(tok.encode("utf-8")).hexdigest()
        pg.query(
            f"INSERT INTO lanmap_sessions (token_hash, user_id, ip_addr, user_agent, expires_at) "
            f"VALUES ({sql_lit(tok_h)}, {uid}, {sql_lit(ip_addr[:64])}, {sql_lit(user_agent[:180])}, NOW() + INTERVAL '{ttl_h} hours');"
        )
        log_audit(pg, uid, username, "auth.oidc_login", ip_addr, {"group": group_name})
        return tok


def upsert_group(saved: dict[str, Any], body: dict[str, Any], actor: str = "admin") -> dict[str, Any]:
    name = str(body.get("name") or "").strip()
    perms = [str(p) for p in (body.get("permissions") or []) if p in ALL_PERMISSIONS]
    desc = str(body.get("description") or "").strip()
    if not name:
        raise ValueError("Security group name is required")
    if name == "Administrators" and not ADMIN_PERMISSIONS <= set(perms):
        raise ValueError("The group Administrators must keep the permissions users:manage and settings:write.")
    with _open_accounts(saved) as pg:
        rows = pg.query(f"SELECT id FROM lanmap_security_groups WHERE name = {sql_lit(name)};")
        if rows:
            _keep_an_administrator(pg, int(rows[0]["id"]), perms)
            pg.query(f"UPDATE lanmap_security_groups SET permissions = {sql_lit(perms)}, description = {sql_lit(desc)} WHERE id = {int(rows[0]['id'])};")
        else:
            rows = pg.query(f"INSERT INTO lanmap_security_groups (name, permissions, description) "
                            f"VALUES ({sql_lit(name)}, {sql_lit(perms)}, {sql_lit(desc)}) RETURNING id;")
        log_audit(pg, None, actor, "group.upsert", name, {"permissions": perms})
        return {"ok": True, "id": int(rows[0]["id"])}


def delete_group(saved: dict[str, Any], group_id: int, actor: str = "admin") -> dict[str, Any]:
    gid = int(group_id)
    with _open_accounts(saved) as pg:
        rows = pg.query(f"SELECT id, name FROM lanmap_security_groups WHERE id = {gid};")
        if not rows:
            raise ValueError("Security group not found")
        gname = str(rows[0].get("name") or "")
        if gname == "Administrators":
            raise ValueError("Cannot delete the built-in Administrators group")
        _keep_an_administrator(pg, gid, [])
        pg.query(f"DELETE FROM lanmap_user_groups WHERE group_id = {gid};")
        pg.query(f"DELETE FROM lanmap_security_groups WHERE id = {gid};")
        log_audit(pg, None, actor, "group.delete", gname, {"id": gid})
        return {"ok": True}


def list_sessions_and_audit(saved: dict[str, Any]) -> dict[str, Any]:
    with _open_accounts(saved) as pg:
        sessions = pg.query(
            "SELECT LEFT(s.token_hash, 12) AS token_prefix, u.username, s.ip_addr, s.user_agent, s.created_at, s.expires_at "
            "FROM lanmap_sessions s JOIN lanmap_users u ON u.id = s.user_id "
            "WHERE s.expires_at > NOW() ORDER BY s.created_at DESC LIMIT 50;"
        )
        audit = pg.query(
            "SELECT id, ts, username, action, target, details FROM lanmap_audit_log ORDER BY id DESC LIMIT 60;"
        )
        for s in sessions:
            s["created_at"] = str(s.get("created_at") or "")
            s["expires_at"] = str(s.get("expires_at") or "")
        for a in audit:
            a["ts"] = str(a.get("ts") or "")
        return {"ok": True, "sessions": sessions, "audit": audit}


def revoke_session_prefix(saved: dict[str, Any], prefix: str, actor: str = "admin") -> None:
    pfx = str(prefix or "").strip()
    if not pfx:
        return
    with _open_accounts(saved) as pg:
        pg.query(f"DELETE FROM lanmap_sessions WHERE LEFT(token_hash, 12) = {sql_lit(pfx)};")
        log_audit(pg, None, actor, "session.revoke", pfx, {})


def get_user_prefs(saved: dict[str, Any], user_id: int) -> dict[str, Any]:
    with _open_accounts(saved) as pg:
        rows = pg.query(f"SELECT prefs FROM lanmap_user_prefs WHERE user_id = {int(user_id)};")
        return rows[0]["prefs"] if rows and isinstance(rows[0].get("prefs"), dict) else {}


def save_user_prefs(saved: dict[str, Any], user_id: int, prefs: dict[str, Any]) -> None:
    with _open_accounts(saved) as pg:
        if detect_db_engine(_accounts_dsn(saved)) != "postgresql":
            cur = pg.query(f"SELECT prefs FROM lanmap_user_prefs WHERE user_id = {int(user_id)};")
            merged = dict(cur[0]["prefs"]) if cur and isinstance(cur[0].get("prefs"), dict) else {}
            merged.update(prefs or {})
            if cur:
                pg.query(f"UPDATE lanmap_user_prefs SET prefs = {sql_lit(merged)}, updated_at = NOW() WHERE user_id = {int(user_id)};")
            else:
                pg.query(f"INSERT INTO lanmap_user_prefs (user_id, prefs, updated_at) VALUES ({int(user_id)}, {sql_lit(merged)}, NOW());")
        else:
            pg.query(
                f"INSERT INTO lanmap_user_prefs (user_id, prefs, updated_at) VALUES ({int(user_id)}, {sql_lit(prefs)}, NOW()) "
                f"ON CONFLICT (user_id) DO UPDATE SET prefs = lanmap_user_prefs.prefs || EXCLUDED.prefs, updated_at = NOW();"
            )


# ── Per-user display preferences ─────────────────────────────────────────────

USER_PREF_LANGS = frozenset("en fi sv de fr it pl et lv lt nb da nl el bg hu sk sl ga mt uk sq is sr es pt hi th ko ja cs ro hr tr pt-br id fil zh-cn zh-tw ar ur".split())
_TZ_RE = re.compile(r"^(UTC|[A-Za-z_]+(/[A-Za-z0-9_+\-]+){1,2})$")


def clean_user_prefs(body: dict[str, Any]) -> tuple[dict[str, Any], list[str]]:
    """Per-user display preferences (language, date style, clock, time zone): known keys are checked, other
    keys (map view, panels) pass through as before. Returns (prefs to save, names of invalid keys)."""
    out: dict[str, Any] = {}
    bad: list[str] = []
    checks = {
        "lang": lambda v: v in USER_PREF_LANGS,
        "dateFormat": lambda v: v in ("dmy", "mdy", "ymd"),
        "timeFormat": lambda v: v in ("12h", "24h"),
        "timeZone": lambda v: v == "" or (len(v) <= 64 and bool(_TZ_RE.match(v))),
    }
    for k, v in (body or {}).items():
        if k in checks:
            v = str(v if v is not None else "").strip()
            if not checks[k](v):
                bad.append(k)
                continue
        out[str(k)[:64]] = v
    return out, bad


# ── HTTP routes (served through modules/core/z9_router.py) ──────────────
# Login and logout stay in serve_map.py with the other auth routes (they need the client address and
# are exempt from the login gate). serve_map's Business Mode permission gate runs before these.

def _actor(req: Any, saved: dict[str, Any]) -> str:
    return str((get_session_user(saved, req.headers.get("X-Z9-Token")) or {}).get("username", "admin"))


def _allowed(req: Any, permission: str) -> bool:
    """An administrator, or a signed-in user with this permission. For the GETs: the gate in serve_map only checks POSTs."""
    usr = get_session_user(req.settings(), req.headers.get("X-Z9-Token")) or {}
    return req.is_admin() or permission in (usr.get("permissions") or [])


def _refuse(req: Any) -> None:
    req.send(403, {"ok": False, "error_key": "bmErrNoRights", "error": "Your account may not see this."})


def _route_config_get(req: Any) -> None:
    cfg = get_business_public_config(req.settings())
    if not req.is_admin():
        cfg["dsnMasked"] = ""  # the server's address and user name
    req.send(200, {"ok": True, "config": cfg})


def _route_me(req: Any) -> None:
    saved = req.settings()
    usr = get_session_user(saved, req.headers.get("X-Z9-Token"))
    prefs: dict[str, Any] = {}
    if usr:
        try:
            prefs = get_user_prefs(saved, usr["id"])  # language, date style, clock, time zone
        except Exception:
            prefs = {}
    req.send(200, {"ok": True, "enabled": bool((saved.get("businessMode") or {}).get("enabled", False)), "user": usr, "prefs": prefs})


def _route_users_get(req: Any) -> None:
    if not _allowed(req, "users:manage"):
        _refuse(req)
        return
    try:
        req.send(200, list_users_and_groups(req.settings()))
    except Exception as exc:  # these GETs always answered 400 on errors, not 500
        req.send(400, exc.refusal() if isinstance(exc, KeyedError) else {"ok": False, "error": str(exc)})


def _route_sessions_get(req: Any) -> None:
    manage, audit = _allowed(req, "users:manage"), _allowed(req, "audit:read")
    if not (manage or audit):
        _refuse(req)
        return
    try:
        res = list_sessions_and_audit(req.settings())
        req.send(200, {**res, "sessions": res["sessions"] if manage else [], "audit": res["audit"] if audit else []})
    except Exception as exc:
        req.send(400, exc.refusal() if isinstance(exc, KeyedError) else {"ok": False, "error": str(exc)})


def _route_prefs_get(req: Any) -> None:
    try:
        saved = req.settings()
        usr = get_session_user(saved, req.headers.get("X-Z9-Token"))
        req.send(200, {"ok": True, "prefs": get_user_prefs(saved, usr["id"]) if usr else {}})
    except Exception as exc:
        req.send(400, {"ok": False, "error": str(exc)})


def _route_config_post(req: Any) -> None:
    body = req.body(allow_empty=False)
    old = req.settings().get("businessMode") or {}
    dsn = str(body.get("dsn") or old.get("dsn") or "").strip()
    if dsn and body.get("tlsMode"):
        dsn = apply_tls_mode(dsn, str(body.get("tlsMode")))
    if body.get("enabled", old.get("enabled")) and (not old.get("enabled") or dsn != old.get("dsn")):
        check_ready(_get_dsn({}, dsn))
    was, goes_on = _business_dsn({"businessMode": old}), bool(body.get("enabled", old.get("enabled")))
    more: dict[str, Any] = {}
    import z9_data_store
    try:
        z9_data_store.copy_records(req.data_dir, was, dsn if goes_on else "")
    except KeyedError:  # often the reason for the change
        if not was:
            raise
        more["dataLeft"] = True
    if goes_on and not was:
        more["otherPassword"] = move_accounts_in(dsn)
    elif was and not goes_on:
        try:
            move_accounts_out(was)
        except Exception as exc:  # often the reason to turn it off
            req.service("log")(f"The accounts could not be copied from the database of Business Mode: {exc}")
            more["accountsLeft"] = True
    req.update_settings(lambda cur: save_business_config(cur, body))
    if goes_on and not was:
        forget_local_accounts()
    req.send(200, {"ok": True, **more, "config": get_business_public_config(req.settings())})


def _picked_dsn(req: Any, body: dict[str, Any]) -> str:
    """The database of a request: the typed address or the saved one, with the picked encryption."""
    dsn = _get_dsn(req.settings(), str(body.get("dsn") or ""))
    return apply_tls_mode(dsn, str(body.get("tlsMode"))) if body.get("tlsMode") else dsn


def _route_test(req: Any) -> None:
    req.send(200, test_pg_connection(_picked_dsn(req, req.body(allow_empty=True))))


def _route_migrate(req: Any) -> None:
    body = req.body(allow_empty=True)
    cur = req.settings()
    req.send(200, migrate_json_to_pg(cur, req.topology(), override_dsn=_picked_dsn(req, body)))


def _route_users_post(req: Any) -> None:
    body = req.body(allow_empty=False)
    cur = req.settings()
    actor = _actor(req, cur)
    done = upsert_user(cur, body, actor=actor, keep_token=str(req.headers.get("X-Z9-Token") or ""))
    if body.get("isActive") is not None and not body["isActive"]:
        disconnect_devices(req, str(body.get("username") or ""), actor)
    req.send(200, done)


def disconnect_devices(req: Any, name: str, actor: str) -> None:
    """The phones and the browsers with alerts of an account that is switched off or gone. They do not come back with it."""
    from z9_android_companion import revoke_devices_of
    from z9_webpush import forget_browsers_of
    revoke_devices_of(req.data_dir, name, actor=actor)
    forget_browsers_of(req.data_dir, name)


def forget_belongings(req: Any, name: str, actor: str) -> None:
    """What is kept elsewhere for an account that is gone: a new one with the same name must not get it."""
    disconnect_devices(req, name, actor)
    from z9_my_account import forget_profile
    forget_profile(req.data_dir, name)
    from z9_account_pin import forget_account
    forget_account(req.data_dir, name)
    from z9_passwords_vaults import forget_account as forget_passwords
    forget_passwords(req.data_dir, name)


def forget_all_accounts(req: Any) -> None:
    """For the factory reset. Accounts in a database of Business Mode stay there, and this server forgets the database."""
    path = _local_path()
    if not path or not path.is_file():
        return
    with _open_accounts({}) as local:
        names = [str(u["username"]) for u in local.query("SELECT username FROM lanmap_users;")]
        _drop_local_accounts(local)
    for name in names:
        forget_belongings(req, name, "factory reset")


def _keep_team_passwords(req: Any, saved: dict[str, Any], uid: int) -> None:
    """Refuses when nobody else manages a folder of passwords: nobody could give others the key of it any more, an administrator neither."""
    from z9_passwords_vaults import only_manager_of
    name = next((str(u["username"]) for u in list_users_and_groups(saved)["users"] if int(u["id"]) == uid), "")
    alone = only_manager_of(req.data_dir, name) if name else []
    if alone:
        raise KeyedError("pwErrOnlyManager", f"Nobody but {name} manages these password folders: {', '.join(alone)}. Without this account they cannot be shared any more, and what only it "
                         "can open is lost. Let it share them with somebody first.", {"name": name, "folders": ", ".join(alone)})


def _route_users_delete(req: Any) -> None:
    body = req.body(allow_empty=False)
    cur = req.settings()
    if not body.get("withFolders"):
        _keep_team_passwords(req, cur, int(body.get("id") or 0))
    name = delete_user(cur, int(body.get("id") or 0), actor=_actor(req, cur)).strip().lower()
    if name in ((cur.get("businessMode") or {}).get("totpUsers") or {}):  # or a new account with this name would need its code
        from z9_totp import disable_user_totp
        req.update_settings(lambda now: disable_user_totp(now, name))
    forget_belongings(req, name, _actor(req, cur))
    req.send(200, {"ok": True})


def _route_groups_post(req: Any) -> None:
    body = req.body(allow_empty=False)
    cur = req.settings()
    req.send(200, upsert_group(cur, body, actor=_actor(req, cur)))


def _route_groups_delete(req: Any) -> None:
    body = req.body(allow_empty=False)
    cur = req.settings()
    req.send(200, delete_group(cur, int(body.get("id") or 0), actor=_actor(req, cur)))


def _route_sessions_revoke(req: Any) -> None:
    body = req.body(allow_empty=False)
    cur = req.settings()
    revoke_session_prefix(cur, str(body.get("tokenPrefix") or ""), actor=_actor(req, cur))
    from z9_account_pin import forget_session
    forget_session(req.data_dir, str(body.get("tokenPrefix") or "").strip())
    req.send(200, {"ok": True})


def _route_prefs_post(req: Any) -> None:
    body = req.body(allow_empty=False)
    cur = req.settings()
    usr = get_session_user(cur, req.headers.get("X-Z9-Token"))
    if not usr:
        req.send(401, {"ok": False, "locked": True, "error_key": "authLoginRequired", "error": "Business Mode login required"})
        return
    clean, bad = clean_user_prefs(body)
    if bad:
        req.send(400, {"ok": False, "error": "Invalid value for: " + ", ".join(bad)})
        return
    save_user_prefs(cur, usr["id"], clean)
    req.send(200, {"ok": True, "prefs": clean})


def _route_login(req: Any) -> None:
    from z9_android_companion import consume_sign_in_approval, create_sign_in_approval
    from z9_totp import LoginCodeError, check_login_code, is_user_totp_enabled
    throttle = req.service("sign_in")["throttle"]
    pending_approval: list[dict[str, Any] | None] = [None]
    try:
        body = req.body()
        uname = str(body.get("username") or "")
        code = str(body.get("totpCode") or "").strip()
        approval_id = str(body.get("approvalId") or "").strip()
        approval_secret = str(body.get("approvalSecret") or "").strip()
        cur = req.settings()
        if not accounts_on(cur):
            raise SignInError("Wrong username or password.", "signInErrWrong")
        # Per account, so a colleague behind the same proxy can still sign in. Its email address gives no second row of tries.
        key = f"login:{req.http._client_key()}:{account_key(account_name(cur, uname) or uname)}"
        wait = throttle.begin(key)
        if wait:
            req.send(429, {"ok": False, "error_key": "authTooManyAttempts", "error_params": {"s": wait},
                           "error": f"Too many attempts. Try again in {wait} s.", "retryAfterSec": wait})
            return
        ip_addr = req.http.client_address[0] if req.http.client_address else ""
        user_agent = str(req.headers.get("User-Agent") or "")

        def _check_2fa(name: str) -> None:
            if not is_user_totp_enabled(cur, name):
                return
            if approval_id:
                if consume_sign_in_approval(approval_id, approval_secret, name):
                    return
                raise LoginCodeError("Sign-in approval expired or was not confirmed.", "signInErrApprovalInvalid")
            if code:
                check_login_code(cur, name, code)
                return
            ch = create_sign_in_approval(req.data_dir, cur, name, ip_addr=caller_address(req.headers, ip_addr), user_agent=user_agent)
            if ch:
                pending_approval[0] = ch
                raise LoginCodeError(
                    f"Approve this sign-in on your phone ({ch['number']}) or enter your 6-digit 2FA code.",
                    "signInErrPhoneOrCode",
                )
            check_login_code(cur, name, "")

        res = login_user(
            cur, uname, str(body.get("password") or ""),
            ip_addr=ip_addr,
            user_agent=user_agent,
            second_factor=_check_2fa,
        )
        throttle.success(key)
        from z9_account_pin import remember
        remember(req, cur, res["token"])
        req.send(200, res)
    except ValueError as exc:
        extra: dict[str, Any] = {}
        if isinstance(exc, LoginCodeError):
            extra["requiresTotp"] = True
        if pending_approval[0]:
            extra["signInApproval"] = pending_approval[0]
        req.send(401, {"ok": False, **extra, "error": str(exc),
                       **({"error_key": exc.error_key} if isinstance(exc, SignInError) else {})})
    except Exception as exc:  # may name the database server
        req.service("log")(f"Business Mode login error: {exc}")
        if database_down(req.settings()):
            req.send(503, {"ok": False, "error_key": "signInErrDatabase",
                           "error": "The database with the accounts does not answer. Make an emergency code on the server to open the settings of the database."})
            return
        req.send(500, {"ok": False, "error_key": "signInErrServer",
                       "error": "Sign-in failed because of a server problem. See the server log."})


def _route_login_approval_status(req: Any) -> None:
    from z9_android_companion import get_sign_in_approval_status
    body = req.body(allow_empty=False)
    res = get_sign_in_approval_status(str(body.get("id") or ""), str(body.get("secret") or ""))
    status = int(res.pop("_status", 200 if res.get("ok") else 404))
    req.send(status, res)


def _route_logout(req: Any) -> None:
    from z9_account_pin import forget_browser
    forget_browser(req)
    logout_session(req.settings(), req.headers.get("X-Z9-Token"))
    req.send(200, {"ok": True})


ROUTES = [
    ("POST", "/api/v34/business/login",                 _route_login,                 None),
    ("POST", "/api/v34/business/login/approval-status", _route_login_approval_status, None),
    ("POST", "/api/v34/business/logout",                _route_logout,                None),
    ("GET",  "/api/v34/business/config",          _route_config_get,     None),
    ("GET",  "/api/v34/business/me",              _route_me,             None),
    ("GET",  "/api/v34/business/users",           _route_users_get,      None),
    ("GET",  "/api/v34/business/sessions",        _route_sessions_get,   None),
    ("GET",  "/api/v34/business/prefs",           _route_prefs_get,      None),
    ("POST", "/api/v34/business/config",          _route_config_post,    None),
    ("POST", "/api/v34/business/test",            _route_test,           None),
    ("POST", "/api/v34/business/migrate",         _route_migrate,        None),
    ("POST", "/api/v34/business/users",           _route_users_post,     None),
    ("POST", "/api/v34/business/users/delete",    _route_users_delete,   None),
    ("POST", "/api/v34/business/groups",          _route_groups_post,    None),
    ("POST", "/api/v34/business/groups/delete",   _route_groups_delete,  None),
    ("POST", "/api/v34/business/sessions/revoke", _route_sessions_revoke, None),
    ("POST", "/api/v34/business/prefs",           _route_prefs_post,     None, "signed_in"),
]
