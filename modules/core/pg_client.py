"""
Z9 Control Center — Zero-Dependency PostgreSQL v3 Wire-Protocol Client

Supports:
  - Cleartext, MD5, and SCRAM-SHA-256 authentication (RFC 5802 / PostgreSQL 10+)
  - Optional TLS (sslmode=require) via Python stdlib ssl
  - Parameterized-safe SQL escaping & JSONB helpers
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import re
import socket
import ssl
import struct
import urllib.parse
from typing import Any, Callable


def parse_pg_dsn(dsn: str) -> dict[str, Any]:
    raw = (dsn or "").strip()
    if not raw:
        raise ValueError("PostgreSQL connection URL is required")
    if not raw.startswith(("postgres://", "postgresql://")):
        raise ValueError("PostgreSQL URL must start with postgresql:// or postgres://")
    u = urllib.parse.urlparse(raw)
    qs = urllib.parse.parse_qs(u.query)
    return {
        "host": u.hostname or "localhost",
        "port": int(u.port or 5432),
        "user": urllib.parse.unquote(u.username or "postgres"),
        "password": urllib.parse.unquote(u.password or ""),
        "database": (u.path or "/postgres").lstrip("/") or "postgres",
        "sslmode": (qs.get("sslmode", ["prefer"])[0] or "prefer").lower(),
    }


def sql_lit(val: Any) -> str:
    if val is None:
        return "NULL"
    if isinstance(val, bool):
        return "TRUE" if val else "FALSE"
    if isinstance(val, (int, float)):
        import math
        if isinstance(val, float) and not math.isfinite(val):
            raise ValueError(f"Non-finite float not allowed in SQL literal: {val}")
        return str(val)
    if isinstance(val, (dict, list)):
        s = json.dumps(val, ensure_ascii=False).replace("\x00", "")
        return "'" + s.replace("'", "''") + "'::jsonb"
    s = str(val).replace("\x00", "")
    return "'" + s.replace("'", "''") + "'"


def translate_outside_literals(sql: str, change: Callable[[str], str], prefix: str = "") -> str:
    """Runs change() on the SQL without the texts in it, so that a device note such as "now()" is stored as it is.
    INTERVAL '8 hours' belongs to the SQL and stays in place. prefix goes before every text."""
    kept: list[str] = []

    def stash(m: re.Match[str]) -> str:
        if m[0][0] != "'":
            return m[0]
        kept.append(prefix + m[0])
        return f"\x01{len(kept) - 1}\x01"
    s = change(re.sub(r"\bINTERVAL\s*'\d+\s+hours?'|'(?:''|[^'])*'", stash, sql.strip(), flags=re.I))
    return re.sub("\x01(\\d+)\x01", lambda m: kept[int(m[1])], s).strip()


class PGWireClient:
    """Minimal pure-stdlib PostgreSQL v3 wire-protocol client."""

    def __init__(self, dsn: str, timeout: float = 8.0) -> None:
        self.cfg = parse_pg_dsn(dsn)
        self.timeout = timeout
        self.sock: socket.socket | ssl.SSLSocket | None = None

    def __enter__(self) -> "PGWireClient":
        self.connect()
        return self

    def __exit__(self, *args: Any) -> None:
        self.close()

    def close(self) -> None:
        if self.sock:
            try:
                self.sock.sendall(b"X\x00\x00\x00\x04")
            except Exception:
                pass
            try:
                self.sock.close()
            except Exception:
                pass
            self.sock = None

    def _recv_exact(self, n: int) -> bytes:
        buf = bytearray()
        while len(buf) < n:
            chunk = self.sock.recv(n - len(buf))
            if not chunk:
                raise ConnectionError("PostgreSQL connection closed unexpectedly")
            buf.extend(chunk)
        return bytes(buf)

    def _read_msg(self) -> tuple[str, bytes]:
        hdr = self._recv_exact(5)
        mtype = chr(hdr[0])
        length = struct.unpack("!I", hdr[1:5])[0]
        payload = self._recv_exact(length - 4) if length > 4 else b""
        return mtype, payload

    def _send_packet(self, mtype: str, payload: bytes) -> None:
        msg = mtype.encode("ascii") + struct.pack("!I", len(payload) + 4) + payload
        self.sock.sendall(msg)

    @staticmethod
    def _parse_error(payload: bytes) -> str:
        fields: dict[str, str] = {}
        i = 0
        while i < len(payload) and payload[i] != 0:
            code = chr(payload[i])
            end = payload.index(0, i + 1)
            fields[code] = payload[i + 1 : end].decode("utf-8", errors="replace")
            i = end + 1
        return fields.get("M") or fields.get("C") or "PostgreSQL error"

    def connect(self) -> None:
        raw_sock = socket.create_connection((self.cfg["host"], self.cfg["port"]), timeout=self.timeout)
        self.sock = raw_sock

        if self.cfg["sslmode"] in ("require", "verify-ca", "verify-full"):
            # Send SSLRequest (80877103)
            self.sock.sendall(struct.pack("!II", 8, 80877103))
            ans = self._recv_exact(1)
            if ans != b"S":
                raise ConnectionError("PostgreSQL server does not support SSL")
            ctx = ssl.create_default_context()
            ctx.minimum_version = ssl.TLSVersion.TLSv1_2
            if self.cfg["sslmode"] == "require":
                ctx.check_hostname = False
                ctx.verify_mode = ssl.CERT_NONE
            self.sock = ctx.wrap_socket(self.sock, server_hostname=self.cfg["host"])

        # StartupMessage
        params = (
            b"user\x00" + self.cfg["user"].encode("utf-8") + b"\x00"
            + b"database\x00" + self.cfg["database"].encode("utf-8") + b"\x00"
            + b"client_encoding\x00UTF8\x00\x00"
        )
        self.sock.sendall(struct.pack("!II", len(params) + 8, 196608) + params)

        while True:
            mtype, payload = self._read_msg()
            if mtype == "E":
                raise RuntimeError(self._parse_error(payload))
            if mtype == "R":
                auth_type = struct.unpack("!I", payload[:4])[0]
                if auth_type == 0:
                    continue
                if auth_type == 3:  # Cleartext
                    self._send_packet("p", self.cfg["password"].encode("utf-8") + b"\x00")
                elif auth_type == 5:  # MD5
                    salt = payload[4:8]
                    inner = hashlib.md5((self.cfg["password"] + self.cfg["user"]).encode("utf-8")).hexdigest().encode("ascii")
                    outer = "md5" + hashlib.md5(inner + salt).hexdigest()
                    self._send_packet("p", outer.encode("ascii") + b"\x00")
                elif auth_type == 10:  # SASL (SCRAM-SHA-256)
                    self._do_scram_sha256(payload[4:])
                else:
                    raise RuntimeError(f"Unsupported PostgreSQL auth method ({auth_type})")
            elif mtype == "Z":
                break

    def _do_scram_sha256(self, mech_bytes: bytes) -> None:
        mechs = [m.decode("ascii", errors="ignore") for m in mech_bytes.split(b"\x00") if m]
        if "SCRAM-SHA-256" not in mechs:
            raise RuntimeError(f"Unsupported SASL mechanisms: {mechs}")

        c_nonce = base64.b64encode(os.urandom(18)).decode("ascii")
        gs2 = "n,,"
        c_first_bare = f"n=,r={c_nonce}"
        c_first = gs2 + c_first_bare
        mech_name = b"SCRAM-SHA-256\x00"
        self._send_packet("p", mech_name + struct.pack("!i", len(c_first)) + c_first.encode("utf-8"))

        mtype, payload = self._read_msg()
        if mtype == "E":
            raise RuntimeError(self._parse_error(payload))
        if mtype != "R" or struct.unpack("!I", payload[:4])[0] != 11:
            raise RuntimeError("Unexpected SCRAM-SHA-256 server-first response")

        s_first = payload[4:].decode("utf-8")
        parts = dict(item.split("=", 1) for item in s_first.split(",") if "=" in item)
        s_nonce = parts["r"]
        if not s_nonce.startswith(c_nonce):
            raise RuntimeError("Invalid SCRAM-SHA-256 server nonce")
        salt = base64.b64decode(parts["s"])
        iters = int(parts["i"])

        salted_pw = hashlib.pbkdf2_hmac("sha256", self.cfg["password"].encode("utf-8"), salt, iters)
        client_key = hmac.new(salted_pw, b"Client Key", hashlib.sha256).digest()
        stored_key = hashlib.sha256(client_key).digest()
        c_final_no_proof = f"c={base64.b64encode(gs2.encode('ascii')).decode('ascii')},r={s_nonce}"
        auth_msg = f"{c_first_bare},{s_first},{c_final_no_proof}".encode("utf-8")
        client_sig = hmac.new(stored_key, auth_msg, hashlib.sha256).digest()
        proof = bytes(a ^ b for a, b in zip(client_key, client_sig))
        c_final = f"{c_final_no_proof},p={base64.b64encode(proof).decode('ascii')}"
        self._send_packet("p", c_final.encode("utf-8"))

        mtype, payload = self._read_msg()
        if mtype == "E":
            raise RuntimeError(self._parse_error(payload))
        if mtype != "R" or struct.unpack("!I", payload[:4])[0] != 12:
            raise RuntimeError("SCRAM-SHA-256 authentication rejected")

    def query(self, sql: str) -> list[dict[str, Any]]:
        self._send_packet("Q", sql.encode("utf-8") + b"\x00")
        cols: list[tuple[str, int]] = []
        rows: list[dict[str, Any]] = []
        err_msg: str | None = None

        while True:
            mtype, payload = self._read_msg()
            if mtype == "T":
                ncols = struct.unpack("!H", payload[:2])[0]
                pos = 2
                cols = []
                for _ in range(ncols):
                    end = payload.index(0, pos)
                    cname = payload[pos:end].decode("utf-8", errors="replace")
                    pos = end + 1
                    # table_oid(4), col_attr(2), type_oid(4), type_size(2), type_mod(4), fmt(2)
                    _, _, type_oid, _, _, _ = struct.unpack("!IhIhih", payload[pos : pos + 18])
                    pos += 18
                    cols.append((cname, type_oid))
            elif mtype == "D":
                ncols = struct.unpack("!H", payload[:2])[0]
                pos = 2
                row: dict[str, Any] = {}
                for idx in range(ncols):
                    flen = struct.unpack("!i", payload[pos : pos + 4])[0]
                    pos += 4
                    cname, oid = cols[idx]
                    if flen == -1:
                        row[cname] = None
                    else:
                        raw_val = payload[pos : pos + flen].decode("utf-8", errors="replace")
                        pos += flen
                        if oid == 16:  # bool
                            row[cname] = raw_val == "t"
                        elif oid in (20, 21, 23):  # int8/int2/int4
                            row[cname] = int(raw_val)
                        elif oid in (700, 701, 1700):  # float/numeric
                            row[cname] = float(raw_val)
                        elif oid in (114, 3802):  # json / jsonb
                            try:
                                row[cname] = json.loads(raw_val)
                            except Exception:
                                row[cname] = raw_val
                        else:
                            row[cname] = raw_val
                rows.append(row)
            elif mtype == "E":
                err_msg = self._parse_error(payload)
            elif mtype == "Z":
                if err_msg:
                    raise RuntimeError(err_msg)
                return rows
