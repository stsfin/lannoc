"""
Z9 Control Center — Zero-Dependency MySQL / MariaDB Wire-Protocol Client (v10) for Business Mode.
Drop-in compatible with PGWireClient's context-manager + .query(sql) interface.
Supports mysql_native_password & caching_sha2_password + optional TLS.
"""
from __future__ import annotations

import hashlib
import json
import re
import socket
import ssl
import struct
from typing import Any
from urllib.parse import parse_qs, unquote, urlparse

from z9_common import KeyedError
from pg_client import translate_outside_literals

_JSON_COLS = {"permissions", "data", "prefs", "details"}
_BOOL_COLS = {"is_active"}

_CLIENT_LONG_PASSWORD = 0x00000001
_CLIENT_FOUND_ROWS = 0x00000002
_CLIENT_LONG_FLAG = 0x00000004
_CLIENT_CONNECT_WITH_DB = 0x00000008
_CLIENT_PROTOCOL_41 = 0x00000200
_CLIENT_SSL = 0x00000800
_CLIENT_TRANSACTIONS = 0x00002000
_CLIENT_SECURE_CONNECTION = 0x00008000
_CLIENT_MULTI_STATEMENTS = 0x00010000
_CLIENT_MULTI_RESULTS = 0x00020000
_CLIENT_PLUGIN_AUTH = 0x00080000
_MAX_PACKET = 0xFFFFFF


def _no_tls() -> KeyedError:
    return KeyedError("dbNoTls", "This sign-in needs an encrypted connection (TLS) to the database, but it is not available.")


def _read_lenenc_int(buf: bytes, pos: int) -> tuple[int, int]:
    first = buf[pos]
    if first < 0xFB:
        return first, pos + 1
    if first == 0xFC:
        return struct.unpack_from("<H", buf, pos + 1)[0], pos + 3
    if first == 0xFD:
        b = buf[pos + 1:pos + 4] + b"\x00"
        return struct.unpack("<I", b)[0], pos + 4
    if first == 0xFE:
        return struct.unpack_from("<Q", buf, pos + 1)[0], pos + 9
    return 0, pos + 1


def _scramble_native(password: str, salt: bytes) -> bytes:
    if not password:
        return b""
    p = password.encode("utf-8")
    h1 = hashlib.sha1(p).digest()
    h2 = hashlib.sha1(h1).digest()
    h3 = hashlib.sha1(salt[:20] + h2).digest()
    return bytes(a ^ b for a, b in zip(h1, h3))


def _scramble_sha256(password: str, salt: bytes) -> bytes:
    if not password:
        return b""
    p = password.encode("utf-8")
    h1 = hashlib.sha256(p).digest()
    h2 = hashlib.sha256(h1).digest()
    h3 = hashlib.sha256(h2 + salt[:20]).digest()
    return bytes(a ^ b for a, b in zip(h1, h3))


def _translate_pg_to_mysql(sql: str) -> tuple[str, str]:
    """Translate business_mode.py PG SQL idioms to MySQL/MariaDB SQL. Returns (sql, the column that RETURNING asked for)."""
    returning = ""

    def change(s: str) -> str:
        nonlocal returning
        m = re.search(r"\s*\bRETURNING\s+(id|version)\b", s, flags=re.I)
        if m:
            returning = m[1].lower()
            s = s[:m.start()] + s[m.end():]
        return _to_mysql(s)
    if sql.lstrip().startswith("SELECT version() AS ver"):
        return "SELECT VERSION() AS ver, DATABASE() AS db, CURRENT_USER() AS usr", ""
    out = translate_outside_literals(sql, change)
    return out, returning


def _to_mysql(s: str) -> str:
    # The texts are \x01number\x01 here: see translate_outside_literals()

    # DDL
    s = re.sub(r"\bBIGSERIAL\s+PRIMARY\s+KEY\b", "BIGINT AUTO_INCREMENT PRIMARY KEY", s, flags=re.I)
    s = re.sub(r"\bSERIAL\s+PRIMARY\s+KEY\b", "INT AUTO_INCREMENT PRIMARY KEY", s, flags=re.I)
    s = re.sub(r"\bTEXT\s+UNIQUE\s+NOT\s+NULL\b", "VARCHAR(191) UNIQUE NOT NULL", s, flags=re.I)
    s = re.sub(r"\btoken_hash\s+TEXT\s+PRIMARY\s+KEY\b", "token_hash VARCHAR(128) PRIMARY KEY", s, flags=re.I)
    s = re.sub(r"::jsonb\b", "", s, flags=re.I)
    s = re.sub(r"\bJSONB\s+NOT\s+NULL\s+DEFAULT\s+\x01\d+\x01", "LONGTEXT NOT NULL", s, flags=re.I)
    s = re.sub(r"\bJSONB\b", "LONGTEXT", s, flags=re.I)
    s = re.sub(r"\bTIMESTAMPTZ\s+NOT\s+NULL\s+DEFAULT\s+NOW\(\)", "DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP", s, flags=re.I)
    s = re.sub(r"\bTIMESTAMPTZ\b", "DATETIME", s, flags=re.I)
    s = re.sub(r"\bTEXT\s+NOT\s+NULL\s+DEFAULT\s+(\x01\d+\x01)", r"VARCHAR(255) NOT NULL DEFAULT \1", s, flags=re.I)

    # Expressions
    s = re.sub(r"NOW\(\)\s*\+\s*INTERVAL\s*'(\d+)\s+hours?'", r"DATE_ADD(NOW(), INTERVAL \1 HOUR)", s, flags=re.I)

    # Upserts / ON CONFLICT
    if re.search(r"\bON\s+CONFLICT\b.*\bDO\s+NOTHING\b", s, flags=re.I | re.S):
        s = re.sub(r"\bINSERT\s+INTO\b", "INSERT IGNORE INTO", s, count=1, flags=re.I)
        s = re.sub(r"\bON\s+CONFLICT\b.*?\bDO\s+NOTHING\b", "", s, flags=re.I | re.S)
    elif re.search(r"\bON\s+CONFLICT\s*\([^)]+\)\s*DO\s+UPDATE\s+SET\b", s, flags=re.I):
        s = re.sub(r"\bON\s+CONFLICT\s*\([^)]+\)\s*DO\s+UPDATE\s+SET\b", "ON DUPLICATE KEY UPDATE", s, flags=re.I)
        s = re.sub(r"\bEXCLUDED\.([a-zA-Z0-9_]+)", r"VALUES(\1)", s, flags=re.I)

    return s


def _split_stmts(sql: str) -> list[str]:
    stmts, buf, in_sq, i, n = [], [], False, 0, len(sql)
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
            p = "".join(buf).strip()
            if p:
                stmts.append(p)
            buf = []
        else:
            buf.append(ch)
        i += 1
    tail = "".join(buf).strip()
    if tail:
        stmts.append(tail)
    return stmts


class MySQLWireClient:
    """Zero-dependency MySQL/MariaDB v10 wire-protocol client."""

    def __init__(self, dsn: str, timeout: float = 10.0) -> None:
        u = urlparse(dsn)
        if u.scheme.lower() not in ("mysql", "mariadb"):
            raise ValueError("MySQL DSN must start with mysql:// or mariadb://")
        self.host = u.hostname or "127.0.0.1"
        self.port = int(u.port or 3306)
        self.user = unquote(u.username or "root")
        self.password = unquote(u.password or "")
        self.database = (u.path or "/lanmap").lstrip("/") or "lanmap"
        qs = parse_qs(u.query or "")
        self.sslmode = (qs.get("sslmode") or ["prefer"])[0].lower()
        self.timeout = timeout
        self._sock: socket.socket | None = None
        self._matched = 0

    def _recv_exact(self, n: int) -> bytes:
        assert self._sock is not None
        chunks: list[bytes] = []
        rem = n
        while rem > 0:
            part = self._sock.recv(rem)
            if not part:
                raise ConnectionError("MySQL server closed connection unexpectedly")
            chunks.append(part)
            rem -= len(part)
        return b"".join(chunks)

    def _read_packet(self) -> tuple[int, bytes]:
        hdr = self._recv_exact(4)
        length = hdr[0] | (hdr[1] << 8) | (hdr[2] << 16)
        seq = hdr[3]
        payload = self._recv_exact(length) if length else b""
        if length == _MAX_PACKET:  # a large map comes in several pieces
            seq, more = self._read_packet()
            payload += more
        return seq, payload

    def _write_packet(self, seq: int, payload: bytes) -> None:
        assert self._sock is not None
        for at in range(0, len(payload) + 1, _MAX_PACKET):
            part = payload[at:at + _MAX_PACKET]
            self._sock.sendall(len(part).to_bytes(3, "little") + bytes([seq & 0xFF]) + part)
            seq += 1

    def connect(self) -> None:
        s = socket.create_connection((self.host, self.port), timeout=self.timeout)
        s.settimeout(self.timeout)
        self._sock = s
        seq, pkt = self._read_packet()
        if not pkt or pkt[0] == 0xFF:
            raise RuntimeError(f"MySQL handshake error: {pkt[3:].decode('utf-8', 'replace')}")
        pos = pkt.index(b"\x00", 1) + 1
        pos += 4  # thread_id
        salt1 = pkt[pos:pos + 8]
        pos += 9  # salt1 + filler
        cap_lo = struct.unpack_from("<H", pkt, pos)[0]
        pos += 2
        pos += 3  # charset + status
        cap_hi = struct.unpack_from("<H", pkt, pos)[0]
        server_caps = cap_lo | (cap_hi << 16)
        pos += 2
        auth_len = pkt[pos] if (server_caps & _CLIENT_PLUGIN_AUTH) else 0
        pos += 11  # auth_len + 10 reserved
        salt2 = pkt[pos:pos + max(13, auth_len - 8)]
        salt = (salt1 + salt2)[:20]
        pos += max(13, auth_len - 8)
        plugin = pkt[pos:].split(b"\x00", 1)[0].decode("ascii", "ignore") if pos < len(pkt) else "mysql_native_password"

        caps = (
            _CLIENT_LONG_PASSWORD | _CLIENT_FOUND_ROWS | _CLIENT_LONG_FLAG | _CLIENT_CONNECT_WITH_DB
            | _CLIENT_PROTOCOL_41 | _CLIENT_TRANSACTIONS | _CLIENT_SECURE_CONNECTION
            | _CLIENT_MULTI_RESULTS | _CLIENT_PLUGIN_AUTH
        )
        must = self.sslmode in ("require", "verify-ca", "verify-full")
        if must and not server_caps & _CLIENT_SSL:
            raise _no_tls()
        # MySQL 8 takes the password of an account it has not seen since its start only over an encrypted connection.
        encrypted = must or (self.sslmode != "disable" and plugin == "caching_sha2_password" and bool(server_caps & _CLIENT_SSL))
        if encrypted:
            caps |= _CLIENT_SSL
            ssl_req = struct.pack("<IIB", caps, 16777216, 45) + b"\x00" * 23
            self._write_packet(seq + 1, ssl_req)
            seq += 1
            ctx = ssl.create_default_context()
            ctx.minimum_version = ssl.TLSVersion.TLSv1_2
            if self.sslmode not in ("verify-ca", "verify-full"):
                ctx.check_hostname = False
                ctx.verify_mode = ssl.CERT_NONE
            self._sock = ctx.wrap_socket(self._sock, server_hostname=self.host)

        auth_resp = _scramble_sha256(self.password, salt) if plugin == "caching_sha2_password" else _scramble_native(self.password, salt)
        body = (
            struct.pack("<IIB", caps, 16777216, 45)
            + b"\x00" * 23
            + self.user.encode("utf-8") + b"\x00"
            + bytes([len(auth_resp)]) + auth_resp
            + self.database.encode("utf-8") + b"\x00"
            + plugin.encode("ascii") + b"\x00"
        )
        self._write_packet(seq + 1, body)
        seq, resp = self._read_packet()
        if resp and resp[0] == 0xFE:
            # Auth switch request
            sw_plugin = resp[1:].split(b"\x00", 1)[0].decode("ascii", "ignore")
            sw_salt = resp[1 + len(sw_plugin) + 1:][:20]
            sw_resp = _scramble_sha256(self.password, sw_salt) if sw_plugin == "caching_sha2_password" else _scramble_native(self.password, sw_salt)
            self._write_packet(seq + 1, sw_resp)
            seq, resp = self._read_packet()
        if resp[:2] == b"\x01\x04":  # the server wants the password itself
            if not encrypted:
                raise _no_tls()
            self._write_packet(seq + 1, self.password.encode("utf-8") + b"\x00")
            seq, resp = self._read_packet()
        elif resp[:2] == b"\x01\x03":
            # caching_sha2_password fast auth success -> read final OK packet
            seq, resp = self._read_packet()
        if not resp or resp[0] == 0xFF:
            msg = resp[9:].decode("utf-8", "replace") if resp and len(resp) > 9 else "Authentication failed"
            raise RuntimeError(f"MySQL auth error: {msg}")
        # sql_lit() doubles only the quotes. Without this a backslash in a text would end it early, so a failure must stop here.
        self._exec_single("SET SESSION sql_mode = CONCAT(@@sql_mode, ',NO_BACKSLASH_ESCAPES')")

    def close(self) -> None:
        if self._sock is not None:
            try:
                self._write_packet(0, b"\x01")
            except Exception:
                pass
            try:
                self._sock.close()
            except Exception:
                pass
            self._sock = None

    def __enter__(self) -> "MySQLWireClient":
        self.connect()
        return self

    def __exit__(self, *args: Any) -> None:
        self.close()

    def _exec_single(self, stmt: str) -> list[dict[str, Any]]:
        self._write_packet(0, b"\x03" + stmt.encode("utf-8"))
        _, first = self._read_packet()
        if not first:
            return []
        if first[0] == 0xFF:
            msg = first[9:].decode("utf-8", "replace") if len(first) > 9 else "MySQL query error"
            raise RuntimeError(f"MySQL error: {msg}")
        if first[0] == 0x00:
            self._matched = _read_lenenc_int(first, 1)[0]
            return []  # OK packet

        col_count, _ = _read_lenenc_int(first, 0)
        cols: list[str] = []
        for _ in range(col_count):
            _, col_pkt = self._read_packet()
            p = 0
            for idx in range(6):
                ln, p = _read_lenenc_int(col_pkt, p)
                val = col_pkt[p:p + ln]
                p += ln
                if idx == 4:
                    cols.append(val.decode("utf-8", "replace"))
        # EOF after column definitions
        _, eof1 = self._read_packet()
        if eof1 and eof1[0] == 0xFF:
            raise RuntimeError(eof1[9:].decode("utf-8", "replace"))

        rows: list[dict[str, Any]] = []
        while True:
            _, rp = self._read_packet()
            if not rp or (rp[0] == 0xFE and len(rp) < 9):
                break
            if rp[0] == 0xFF:
                raise RuntimeError(rp[9:].decode("utf-8", "replace"))
            p = 0
            rec: dict[str, Any] = {}
            for col in cols:
                if rp[p] == 0xFB:
                    rec[col] = None
                    p += 1
                else:
                    ln, p = _read_lenenc_int(rp, p)
                    raw = rp[p:p + ln].decode("utf-8", "replace")
                    p += ln
                    if col in _JSON_COLS:
                        try:
                            rec[col] = json.loads(raw)
                        except Exception:
                            rec[col] = raw
                    elif col in _BOOL_COLS:
                        rec[col] = raw in ("1", "true", "True")
                    else:
                        rec[col] = raw
            rows.append(rec)
        return rows

    def query(self, sql: str) -> list[dict[str, Any]]:
        if self._sock is None:
            self.connect()
        translated, returning = _translate_pg_to_mysql(sql)
        last: list[dict[str, Any]] = []
        for stmt in _split_stmts(translated):
            last = self._exec_single(stmt)
        if returning == "id":
            last = self._exec_single("SELECT LAST_INSERT_ID() AS id")
        elif returning:  # an UPDATE: the caller asks whether it met the row
            last = [{returning: None}] if self._matched else []
        return last
