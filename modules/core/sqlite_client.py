"""
Z9 Control Center — Zero-Dependency Bundled SQLite Backend for Business Mode
Drop-in compatible with PGWireClient's context-manager + .query(sql) interface.

Uses SQLite WAL mode + 10s busy_timeout for safe single-host multi-user / Windows RDS access.
External PostgreSQL is still strongly recommended for production & multi-host deployments.
"""
from __future__ import annotations

import json
import os
import re
import sqlite3
from pathlib import Path
from typing import Any

from pg_client import translate_outside_literals

_JSON_COLS = {"permissions", "data", "prefs", "details"}
_BOOL_COLS = {"is_active"}


def resolve_sqlite_path(dsn: str) -> Path:
    raw = str(dsn or "").strip()
    if raw.lower().startswith("sqlite:///"):
        p_str = raw[len("sqlite:///"):]
    elif raw.lower().startswith("sqlite://"):
        p_str = raw[len("sqlite://"):]
    else:
        p_str = raw
    p_str = p_str.strip() or "business.db"
    base = Path(os.environ.get("DATA_DIR") or os.environ.get("APP_DIR") or ".").resolve()
    p = Path(p_str)
    if not p.is_absolute():
        p = (base / p).resolve()
        if not p.is_relative_to(base):
            raise ValueError("Relative SQLite path must stay within DATA_DIR")
    else:
        p = p.resolve()
    p.parent.mkdir(parents=True, exist_ok=True)
    return p


def _to_sqlite(s: str) -> str:
    # DDL translations
    s = re.sub(r"\bBIGSERIAL\s+PRIMARY\s+KEY\b", "INTEGER PRIMARY KEY AUTOINCREMENT", s, flags=re.I)
    s = re.sub(r"\bSERIAL\s+PRIMARY\s+KEY\b", "INTEGER PRIMARY KEY AUTOINCREMENT", s, flags=re.I)
    s = re.sub(r"::jsonb\b", "", s, flags=re.I)
    s = re.sub(r"\bJSONB\b", "TEXT", s, flags=re.I)
    s = re.sub(r"\bTIMESTAMPTZ\b", "TEXT", s, flags=re.I)
    s = re.sub(r"\bDEFAULT\s+NOW\(\)", "DEFAULT (datetime('now'))", s, flags=re.I)
    # Expressions
    s = re.sub(
        r"NOW\(\)\s*\+\s*INTERVAL\s*'(\d+)\s+hours?'",
        r"datetime('now', '+\1 hours')",
        s,
        flags=re.I,
    )
    s = re.sub(r"\bNOW\(\)", "datetime('now')", s, flags=re.I)
    s = re.sub(r"\bLEFT\s*\(\s*([^,]+?)\s*,\s*(\d+)\s*\)", r"substr(\1, 1, \2)", s, flags=re.I)
    return s


def _translate_pg_to_sqlite(sql: str) -> str:
    return translate_outside_literals(sql, _to_sqlite)


def _split_sql_statements(sql: str) -> list[str]:
    stmts: list[str] = []
    buf: list[str] = []
    in_sq = False
    i = 0
    n = len(sql)
    while i < n:
        ch = sql[i]
        if ch == "'":
            buf.append(ch)
            if in_sq and i + 1 < n and sql[i + 1] == "'":
                buf.append("'")
                i += 2
                continue
            in_sq = not in_sq
        elif ch == ";" and not in_sq:
            part = "".join(buf).strip()
            if part:
                stmts.append(part)
            buf = []
        else:
            buf.append(ch)
        i += 1
    tail = "".join(buf).strip()
    if tail:
        stmts.append(tail)
    return stmts


class SQLiteWireClient:
    """Drop-in replacement for PGWireClient backed by stdlib sqlite3 (WAL mode)."""

    def __init__(self, dsn: str, timeout: float = 10.0) -> None:
        self.dsn = dsn
        self.db_path = resolve_sqlite_path(dsn)
        self.timeout = timeout
        self._conn: sqlite3.Connection | None = None

    def connect(self) -> None:
        conn = sqlite3.connect(str(self.db_path), timeout=self.timeout, isolation_level=None)
        conn.row_factory = sqlite3.Row
        try:
            conn.execute("PRAGMA journal_mode=WAL;")
            conn.execute("PRAGMA synchronous=NORMAL;")
            conn.execute("PRAGMA foreign_keys=ON;")
            conn.execute(f"PRAGMA busy_timeout={int(self.timeout * 1000)};")
        except sqlite3.Error:
            conn.close()  # or Windows lets nobody replace a damaged file
            raise
        self._conn = conn

    def close(self) -> None:
        if self._conn is not None:
            try:
                self._conn.close()
            except Exception:
                pass
            self._conn = None

    def __enter__(self) -> "SQLiteWireClient":
        self.connect()
        return self

    def __exit__(self, *args: Any) -> None:
        self.close()

    def query(self, sql: str) -> list[dict[str, Any]]:
        if self._conn is None:
            self.connect()
        assert self._conn is not None

        # Handle PG version probe cleanly
        if sql.lstrip().startswith("SELECT version() AS ver"):
            return [{
                "ver": f"SQLite {sqlite3.sqlite_version} (Bundled WAL)",
                "db": str(self.db_path),
                "usr": "local",
            }]

        translated = _translate_pg_to_sqlite(sql)
        last_rows: list[dict[str, Any]] = []
        cur = self._conn.cursor()
        try:
            for stmt in _split_sql_statements(translated):
                cur.execute(stmt)
                if cur.description:
                    cols = [d[0] for d in cur.description]
                    out: list[dict[str, Any]] = []
                    for row in cur.fetchall():
                        rec: dict[str, Any] = {}
                        for idx, col in enumerate(cols):
                            val = row[idx]
                            if col in _JSON_COLS and isinstance(val, str):
                                try:
                                    val = json.loads(val)
                                except Exception:
                                    pass
                            elif col in _BOOL_COLS and isinstance(val, int):
                                val = bool(val)
                            rec[col] = val
                        out.append(rec)
                    last_rows = out
        finally:
            cur.close()
        return last_rows
