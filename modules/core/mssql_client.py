"""
Z9 Control Center — Microsoft SQL Server (MSSQL) Client for Business Mode.
Drop-in compatible with PGWireClient's context-manager + .query(sql) interface.

Backend priority (zero external pip installs required on Windows):
  1. Optional `pyodbc` or `pymssql` if installed in Python
  2. Windows' own `.NET System.Data.SqlClient`, through a PowerShell that stays open between queries
"""
from __future__ import annotations

import atexit
import base64
import json
import os
import re
import shutil
import subprocess
import sys
import threading
from typing import Any
from urllib.parse import parse_qs, unquote, urlparse

from pg_client import translate_outside_literals

_JSON_COLS = {"permissions", "data", "prefs", "details"}
_BOOL_COLS = {"is_active"}


def _translate_pg_to_mssql(sql: str) -> str:
    if sql.lstrip().startswith("SELECT version() AS ver"):
        return "SELECT @@VERSION AS ver, DB_NAME() AS db, ORIGINAL_LOGIN() AS usr"
    return translate_outside_literals(sql, _to_mssql, prefix="N")  # without N the server drops letters its code page lacks


def _to_mssql(s: str) -> str:
    # DDL & dialect translation on SQL structure only
    s = re.sub(r"CREATE\s+TABLE\s+IF\s+NOT\s+EXISTS\s+([a-zA-Z0-9_]+)\s*\(", r"IF OBJECT_ID(N'\1', N'U') IS NULL CREATE TABLE \1 (", s, flags=re.I)
    s = re.sub(r"\bBIGSERIAL\s+PRIMARY\s+KEY\b", "BIGINT IDENTITY(1,1) PRIMARY KEY", s, flags=re.I)
    s = re.sub(r"\bSERIAL\s+PRIMARY\s+KEY\b", "INT IDENTITY(1,1) PRIMARY KEY", s, flags=re.I)
    s = re.sub(r"\bTEXT\s+UNIQUE\s+NOT\s+NULL\b", "NVARCHAR(191) UNIQUE NOT NULL", s, flags=re.I)
    s = re.sub(r"\btoken_hash\s+TEXT\s+PRIMARY\s+KEY\b", "token_hash NVARCHAR(128) PRIMARY KEY", s, flags=re.I)
    s = re.sub(r"::jsonb\b", "", s, flags=re.I)
    s = re.sub(r"\bJSONB\b", "NVARCHAR(MAX)", s, flags=re.I)
    s = re.sub(r"\bTIMESTAMPTZ\b", "DATETIME2", s, flags=re.I)
    s = re.sub(r"\bBOOLEAN\b", "BIT", s, flags=re.I)
    s = re.sub(r"\bTRUE\b", "1", s)
    s = re.sub(r"\bFALSE\b", "0", s)
    s = re.sub(r"\bTEXT\b", "NVARCHAR(MAX)", s, flags=re.I)
    # Restore literals first for INTERVAL matching, or translate INTERVAL on placeholder
    s = re.sub(r"\bNOW\(\)", "SYSUTCDATETIME()", s, flags=re.I)
    lim_m = re.search(r"\bLIMIT\s+(\d+)\b", s, flags=re.I)
    if lim_m:
        lim_n = lim_m.group(1)
        s = re.sub(r"\bLIMIT\s+\d+\b", "", s, flags=re.I)
        s = re.sub(r"^\s*SELECT\s+(?!TOP\b)", f"SELECT TOP {lim_n} ", s, count=1, flags=re.I)
    if re.search(r"\bRETURNING\s+id\b", s, flags=re.I):
        s = re.sub(r"\s*\bRETURNING\s+id\b", "", s, flags=re.I)
        s = re.sub(r"\bVALUES\b", "OUTPUT INSERTED.id VALUES", s, count=1)
    s = re.sub(r"\bWHERE\b([^;]*?)\s*\bRETURNING\s+version\b", r"OUTPUT INSERTED.version WHERE\1", s, flags=re.I)
    s, skip = re.subn(r"\s*\bON\s+CONFLICT\b[^;]*?\bDO\s+NOTHING\b", "", s, flags=re.I)
    if skip:  # 2601 and 2627: the row is already there
        s = f"BEGIN TRY {s} END TRY BEGIN CATCH IF ERROR_NUMBER() NOT IN (2601, 2627) THROW; END CATCH"
    return re.sub(r"SYSUTCDATETIME\(\)\s*\+\s*INTERVAL\s*'(\d+)\s+hours?'", r"DATEADD(hour, \1, SYSUTCDATETIME())", s, flags=re.I)


# One line in is a question (base64 of JSON), one line out is its answer. SqlClient keeps the sign-in open between the questions.
_WORKER_PS = r"""
$ErrorActionPreference = 'Stop'
$utf8 = [System.Text.Encoding]::UTF8
while ($null -ne ($line = [Console]::In.ReadLine())) {
  $conn = $null
  try {
    $ask = $utf8.GetString([Convert]::FromBase64String($line)) -split "`0", 2
    $conn = New-Object System.Data.SqlClient.SqlConnection($ask[0])
    $conn.Open()
    $cmd = $conn.CreateCommand()
    $cmd.CommandText = $ask[1]
    $cmd.CommandTimeout = 15
    $ds = New-Object System.Data.DataSet
    [void](New-Object System.Data.SqlClient.SqlDataAdapter($cmd)).Fill($ds)
    $rows = New-Object System.Collections.ArrayList
    if ($ds.Tables.Count -gt 0) {
      $t = $ds.Tables[$ds.Tables.Count - 1]
      foreach ($r in $t.Rows) {
        $obj = @{}
        foreach ($c in $t.Columns) {
          $val = $r[$c.ColumnName]
          if ($val -is [System.DBNull]) { $val = $null }
          elseif ($val -is [System.DateTime]) { $val = $val.ToString('o') }
          $obj[$c.ColumnName] = $val
        }
        [void]$rows.Add($obj)
      }
    }
    $answer = 'K' + [Convert]::ToBase64String($utf8.GetBytes((ConvertTo-Json -InputObject $rows -Depth 6 -Compress)))
  } catch {
    $why = $_.Exception
    while ($why.InnerException -and $why -isnot [System.Data.SqlClient.SqlException]) { $why = $why.InnerException }
    $answer = 'E' + [Convert]::ToBase64String($utf8.GetBytes($why.Message))
  } finally { if ($conn) { $conn.Dispose() } }
  [Console]::Out.WriteLine($answer)
  [Console]::Out.Flush()
}
"""
_KEEP_IDLE = 2
_idle: list[subprocess.Popen[str]] = []
_idle_lock = threading.Lock()


def _start_worker() -> subprocess.Popen[str]:
    ps_bin = shutil.which("powershell.exe") or shutil.which("pwsh")
    if not ps_bin:
        raise RuntimeError("PowerShell not found for .NET SqlClient")
    script = base64.b64encode(_WORKER_PS.encode("utf-16-le")).decode("ascii")
    return subprocess.Popen([ps_bin, "-NoProfile", "-NonInteractive", "-EncodedCommand", script], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                            stderr=subprocess.DEVNULL, text=True, encoding="ascii", errors="replace", creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))


def _ask_worker(conn_str: str, tsql: str, timeout: float) -> str:
    """The answer as JSON. The helper ends by itself with Z9, because its input closes then."""
    with _idle_lock:
        while _idle and _idle[-1].poll() is not None:
            _idle.pop()
        worker = _idle.pop() if _idle else None
    worker = worker or _start_worker()
    late = threading.Timer(timeout, worker.kill)
    late.start()
    line = ""
    try:
        worker.stdin.write(base64.b64encode(f"{conn_str}\0{tsql}".encode("utf-8")).decode("ascii") + "\n")
        worker.stdin.flush()
        line = worker.stdout.readline().strip()
    except OSError:
        pass
    finally:
        late.cancel()
        with _idle_lock:
            keep = line[:1] in ("K", "E") and len(_idle) < _KEEP_IDLE
            if keep:
                _idle.append(worker)
        if not keep:
            _end_worker(worker)
    if line[:1] not in ("K", "E"):
        raise RuntimeError("SQL Server did not answer in time")
    text = base64.b64decode(line[1:]).decode("utf-8")
    if line[0] == "E":
        raise RuntimeError(text.strip()[:220])
    return text


def _end_worker(worker: subprocess.Popen[str]) -> None:
    worker.kill()
    for pipe in (worker.stdin, worker.stdout):
        try:
            pipe.close()
        except OSError:
            pass
    worker.wait()


@atexit.register
def close_workers() -> None:
    with _idle_lock:
        workers, _idle[:] = _idle[:], []
    for worker in workers:
        _end_worker(worker)


class MSSQLWireClient:
    """Microsoft SQL Server client using pyodbc/pymssql or Windows .NET System.Data.SqlClient."""

    def __init__(self, dsn: str, timeout: float = 10.0) -> None:
        u = urlparse(dsn)
        if u.scheme.lower() not in ("mssql", "sqlserver"):
            raise ValueError("MSSQL DSN must start with mssql:// or sqlserver://")
        self.host = u.hostname or "127.0.0.1"
        self.port = int(u.port or 1433)
        self.user = unquote(u.username or "sa")
        self.password = unquote(u.password or "")
        self.database = (u.path or "/lanmap").lstrip("/") or "lanmap"
        qs = parse_qs(u.query or "")
        self.trust_cert = (qs.get("trustServerCertificate") or ["true"])[0].lower() in ("1", "true", "yes")
        self.timeout = int(timeout)
        self._py_conn: Any = None

    def _conn_str(self, odbc: bool = False) -> str:
        def _esc(val: str) -> str:
            v = str(val or "")
            if odbc:  # ODBC puts odd characters in braces, .NET in quotation marks
                return "{" + v.replace("}", "}}") + "}" if any(c in v for c in ";{}'\"=") or v != v.strip() else v
            return '"' + v.replace('"', '""') + '"'
        return (
            f"Server={_esc(f'{self.host},{self.port}')};Database={_esc(self.database)};"
            f"User Id={_esc(self.user)};Password={_esc(self.password)};"
            f"Encrypt=True;TrustServerCertificate={'True' if self.trust_cert else 'False'};"
            f"Connection Timeout={self.timeout};"
        )

    def connect(self) -> None:
        try:
            import pymssql  # type: ignore
            self._py_conn = ("pymssql", pymssql.connect(server=self.host, port=self.port, user=self.user, password=self.password, database=self.database, login_timeout=self.timeout, autocommit=True))
            return
        except ImportError:
            pass
        try:
            import pyodbc  # type: ignore
            self._py_conn = ("pyodbc", pyodbc.connect(f"DRIVER={{ODBC Driver 18 for SQL Server}};{self._conn_str(odbc=True)}", autocommit=True))
            return
        except ImportError:
            pass
        if sys.platform != "win32" and not shutil.which("pwsh"):
            raise RuntimeError("MSSQL on Linux/Docker requires pymssql or pyodbc (or run Z9 Control Center on Windows where .NET SqlClient is built in).")

    def close(self) -> None:
        if self._py_conn:
            try:
                self._py_conn[1].close()
            except Exception:
                pass
            self._py_conn = None

    def __enter__(self) -> "MSSQLWireClient":
        self.connect()
        return self

    def __exit__(self, *args: Any) -> None:
        self.close()

    def _normalize_row(self, rec: dict[str, Any]) -> dict[str, Any]:
        out: dict[str, Any] = {}
        for k, v in rec.items():
            if k in _JSON_COLS and isinstance(v, str):
                try:
                    v = json.loads(v)
                except Exception:
                    pass
            elif k in _BOOL_COLS and isinstance(v, (int, str)):
                v = str(v).lower() in ("1", "true")
            out[k] = v
        return out

    def query(self, sql: str) -> list[dict[str, Any]]:
        tsql = _translate_pg_to_mssql(sql)
        if self._py_conn:
            _, conn = self._py_conn
            cur = conn.cursor()
            cur.execute(tsql)
            if not cur.description:
                return []
            cols = [d[0] for d in cur.description]
            return [self._normalize_row(dict(zip(cols, r))) for r in cur.fetchall()]

        data = json.loads(_ask_worker(self._conn_str(), tsql, self.timeout + 20))
        return [self._normalize_row(r) for r in (data if isinstance(data, list) else [data]) if isinstance(r, dict)]
