"""
Z9 Control Center — Microsoft SQL Server (MSSQL) Client for Business Mode.
Drop-in compatible with PGWireClient's context-manager + .query(sql) interface.

Backend priority (zero external pip installs required on Windows):
  1. Optional `pyodbc` or `pymssql` if installed in Python
  2. Built-in Windows PowerShell `.NET System.Data.SqlClient` (works out of the box on Windows / RDS!)
"""
from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
from typing import Any
from urllib.parse import parse_qs, unquote, urlparse

_JSON_COLS = {"permissions", "data", "prefs", "details"}
_BOOL_COLS = {"is_active"}


def _translate_pg_to_mssql(sql: str) -> str:
    s = sql.strip()
    if "SELECT version() AS ver" in s:
        return "SELECT @@VERSION AS ver, DB_NAME() AS db, ORIGINAL_LOGIN() AS usr"

    # Protect single-quoted string literals so regex translations never corrupt data values
    lits: list[str] = []
    def _stash(m: re.Match[str]) -> str:
        lits.append(m.group(0))
        return f"__LANNOC_LIT_{len(lits) - 1}__"
    s = re.sub(r"'(?:''|[^'])*'", _stash, s)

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
    s = re.sub(r"\bRETURNING\s+id\b", "; SELECT SCOPE_IDENTITY() AS id", s, flags=re.I)
    s = re.sub(r"\bON\s+CONFLICT\b.*?\bDO\s+NOTHING\b", "", s, flags=re.I | re.S)

    for idx, val in enumerate(lits):
        s = s.replace(f"__LANNOC_LIT_{idx}__", val)
    s = re.sub(r"SYSUTCDATETIME\(\)\s*\+\s*INTERVAL\s*'(\d+)\s+hours?'", r"DATEADD(hour, \1, SYSUTCDATETIME())", s, flags=re.I)
    return s.strip()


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

    def _conn_str(self) -> str:
        def _esc(val: str) -> str:
            v = str(val or "")
            if any(c in v for c in (";", "{", "}", "'", '"')) or v != v.strip():
                return "{" + v.replace("}", "}}") + "}"
            return v
        return (
            f"Server={_esc(self.host)},{self.port};Database={_esc(self.database)};"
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
            self._py_conn = ("pyodbc", pyodbc.connect(f"DRIVER={{ODBC Driver 18 for SQL Server}};{self._conn_str()}", autocommit=True))
            return
        except ImportError:
            pass
        if sys.platform != "win32" and not shutil.which("pwsh"):
            raise RuntimeError("MSSQL on Linux/Docker requires pymssql or pyodbc (or run LAN NOC on Windows where .NET SqlClient is built in).")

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

        # Zero-dependency Windows .NET System.Data.SqlClient via PowerShell
        ps_bin = shutil.which("powershell.exe") or shutil.which("pwsh")
        if not ps_bin:
            raise RuntimeError("PowerShell not found for .NET SqlClient")
        script = r"""
$ErrorActionPreference = 'Stop'
$conn = New-Object System.Data.SqlClient.SqlConnection($env:LANNOC_MSSQL_CS)
$conn.Open()
try {
  $cmd = $conn.CreateCommand()
  $cmd.CommandText = $env:LANNOC_MSSQL_SQL
  $cmd.CommandTimeout = 15
  $da = New-Object System.Data.SqlClient.SqlDataAdapter($cmd)
  $ds = New-Object System.Data.DataSet
  [void]$da.Fill($ds)
  if ($ds.Tables.Count -gt 0) {
    $t = $ds.Tables[$ds.Tables.Count - 1]
    $rows = @()
    foreach ($r in $t.Rows) {
      $obj = @{}
      foreach ($c in $t.Columns) {
        $val = $r[$c.ColumnName]
        if ($val -is [System.DBNull]) { $val = $null }
        elseif ($val -is [System.DateTime]) { $val = $val.ToString('o') }
        $obj[$c.ColumnName] = $val
      }
      $rows += $obj
    }
    ConvertTo-Json -InputObject $rows -Depth 6 -Compress
  } else {
    '[]'
  }
} finally { $conn.Close() }
"""
        import os
        env = dict(os.environ)
        env["LANNOC_MSSQL_CS"] = self._conn_str()
        env["LANNOC_MSSQL_SQL"] = tsql
        cp = subprocess.run([ps_bin, "-NoProfile", "-NonInteractive", "-Command", script], env=env, capture_output=True, text=True, timeout=self.timeout + 10)
        if cp.returncode != 0:
            raise RuntimeError((cp.stderr or cp.stdout or "MSSQL error").strip()[:220])
        raw = (cp.stdout or "").strip() or "[]"
        data = json.loads(raw)
        if isinstance(data, dict):
            data = [data]
        return [self._normalize_row(r) for r in (data or []) if isinstance(r, dict)]
