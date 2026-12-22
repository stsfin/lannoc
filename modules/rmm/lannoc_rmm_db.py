"""Z9 Control Center — SQLite WAL Mode Sidecar for Hot RMM State (Heartbeats & Command History).

Offloads high-churn telemetry/heartbeat history and command execution logs into an indexed
SQLite WAL database (`data/rmm_hot.db`) while remaining 100% compatible with `rmm_agents.json`.
"""
from __future__ import annotations

import sqlite3
import threading
import time
from pathlib import Path
from typing import Any

_DB_LOCK = threading.Lock()
_INITED_PATHS: set[str] = set()


def _db_path(data_dir: Path) -> Path:
    return data_dir / "rmm_hot.db"


def _connect(data_dir: Path) -> sqlite3.Connection:
    p = _db_path(data_dir)
    p.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(p), timeout=10.0, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    key = str(p.resolve())
    if key not in _INITED_PATHS:
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA synchronous=NORMAL")
        conn.execute("PRAGMA busy_timeout=5000")
        conn.executescript("""
            CREATE TABLE IF NOT EXISTS rmm_heartbeats (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                agent_id TEXT NOT NULL,
                ts REAL NOT NULL,
                cpu_pct REAL,
                mem_pct REAL,
                disk_max_pct REAL,
                pending_updates INTEGER DEFAULT 0
            );
            CREATE INDEX IF NOT EXISTS idx_rmm_hb_agent_ts ON rmm_heartbeats(agent_id, ts DESC);

            CREATE TABLE IF NOT EXISTS rmm_command_log (
                cmd_id TEXT PRIMARY KEY,
                agent_id TEXT NOT NULL,
                script_name TEXT,
                status TEXT,
                exit_code INTEGER,
                duration_ms INTEGER DEFAULT 0,
                updated_ts REAL NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_rmm_cmd_agent_ts ON rmm_command_log(agent_id, updated_ts DESC);
        """)
        conn.commit()
        _INITED_PATHS.add(key)
    return conn


def record_heartbeat(
    data_dir: Path,
    agent_id: str,
    cpu_pct: Any = None,
    mem_pct: Any = None,
    disks: list[dict[str, Any]] | None = None,
    pending_updates: int = 0,
    ts: float | None = None,
) -> None:
    now = float(ts if ts is not None else time.time())
    dmax = None
    for dk in (disks or []):
        if isinstance(dk, dict):
            v = dk.get("used_pct") if dk.get("used_pct") is not None else dk.get("pct")
            if v is not None:
                try:
                    vf = float(v)
                    dmax = vf if dmax is None else max(dmax, vf)
                except (TypeError, ValueError):
                    pass
    with _DB_LOCK:
        conn = _connect(data_dir)
        try:
            conn.execute(
                "INSERT INTO rmm_heartbeats (agent_id, ts, cpu_pct, mem_pct, disk_max_pct, pending_updates) VALUES (?, ?, ?, ?, ?, ?)",
                (
                    str(agent_id),
                    now,
                    float(cpu_pct) if cpu_pct is not None else None,
                    float(mem_pct) if mem_pct is not None else None,
                    dmax,
                    int(pending_updates or 0),
                ),
            )
            # Prune heartbeats older than 14 days periodically
            if int(now) % 60 == 0:
                conn.execute("DELETE FROM rmm_heartbeats WHERE ts < ?", (now - 14 * 86400.0,))
            conn.commit()
        finally:
            conn.close()


def record_command_log(
    data_dir: Path,
    cmd_id: str,
    agent_id: str,
    script_name: str,
    status: str,
    exit_code: int | None = None,
    duration_ms: int = 0,
) -> None:
    with _DB_LOCK:
        conn = _connect(data_dir)
        try:
            conn.execute(
                """
                INSERT INTO rmm_command_log (cmd_id, agent_id, script_name, status, exit_code, duration_ms, updated_ts)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(cmd_id) DO UPDATE SET
                    status=excluded.status,
                    exit_code=excluded.exit_code,
                    duration_ms=excluded.duration_ms,
                    updated_ts=excluded.updated_ts
                """,
                (str(cmd_id), str(agent_id), str(script_name or "")[:160], str(status or ""), exit_code, int(duration_ms or 0), time.time()),
            )
            conn.commit()
        finally:
            conn.close()


def get_agent_heartbeat_history(data_dir: Path, agent_id: str, limit: int = 120) -> list[dict[str, Any]]:
    lim = max(1, min(1000, int(limit or 120)))
    with _DB_LOCK:
        conn = _connect(data_dir)
        try:
            rows = conn.execute(
                "SELECT ts, cpu_pct, mem_pct, disk_max_pct, pending_updates FROM rmm_heartbeats WHERE agent_id = ? ORDER BY ts DESC LIMIT ?",
                (str(agent_id), lim),
            ).fetchall()
            return [dict(r) for r in reversed(rows)]
        finally:
            conn.close()


def average_cpu(data_dir: Path, since_ts: float) -> dict[str, dict[str, float]]:
    """Per endpoint: the average CPU load of its check-ins since then, and how many hours those check-ins span."""
    with _DB_LOCK:
        conn = _connect(data_dir)
        try:
            rows = conn.execute(
                "SELECT agent_id, AVG(cpu_pct) AS cpu, MIN(ts) AS first, MAX(ts) AS last FROM rmm_heartbeats "
                "WHERE ts >= ? AND cpu_pct IS NOT NULL GROUP BY agent_id", (float(since_ts),)).fetchall()
        finally:
            conn.close()
    return {r["agent_id"]: {"cpu_pct": round(r["cpu"], 1), "hours": round((r["last"] - r["first"]) / 3600, 1)} for r in rows}


def get_db_stats(data_dir: Path) -> dict[str, Any]:
    with _DB_LOCK:
        conn = _connect(data_dir)
        try:
            hb_cnt = conn.execute("SELECT COUNT(*) FROM rmm_heartbeats").fetchone()[0]
            cmd_cnt = conn.execute("SELECT COUNT(*) FROM rmm_command_log").fetchone()[0]
            mode = conn.execute("PRAGMA journal_mode").fetchone()[0]
        finally:
            conn.close()
    p = _db_path(data_dir)
    return {
        "ok": True,
        "journal_mode": str(mode),
        "heartbeats": int(hb_cnt),
        "commands": int(cmd_cnt),
        "size_bytes": p.stat().st_size if p.is_file() else 0,
    }
