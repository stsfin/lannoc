#!/usr/bin/env python3
"""Pure-stdlib RFC 6455 WebSocket helper for Z9 Control Center: the server side, and a client for devices.

Zero third-party dependencies: upgrades an existing BaseHTTPRequestHandler
connection in place, sets TCP_NODELAY for low-latency Remote Desktop and Web
Terminal streaming, and provides thread-safe frame send/receive helpers.
"""

from __future__ import annotations

import base64
import hashlib
import json
import os
import socket
import struct
import threading
import time
import urllib.parse
from typing import Any

from z9_common import KeyedError, make_ssl_ctx

# RFC 6455 Section 1.3 WebSocket handshake GUID (exact)
WS_GUID = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"

OP_CONT = 0x0
OP_TEXT = 0x1
OP_BINARY = 0x2
OP_CLOSE = 0x8
OP_PING = 0x9
OP_PONG = 0xA

MAX_FRAME_BYTES = 8 * 1024 * 1024  # 8 MiB safety cap


def is_ws_upgrade(headers: Any) -> bool:
    """Return True if the HTTP request headers ask for a WebSocket upgrade."""
    try:
        upg = str(headers.get("Upgrade") or "").strip().lower()
        key = str(headers.get("Sec-WebSocket-Key") or "").strip()
        return upg == "websocket" and bool(key)
    except Exception:
        return False


def compute_accept_key(ws_key: str) -> str:
    """Compute the RFC 6455 Sec-WebSocket-Accept header value."""
    digest = hashlib.sha1((ws_key.strip() + WS_GUID).encode("ascii")).digest()
    return base64.b64encode(digest).decode("ascii")


def encode_server_frame(opcode: int, payload: bytes) -> bytes:
    """Encode an unmasked server-to-client RFC 6455 frame."""
    n = len(payload)
    first = 0x80 | (opcode & 0x0F)
    if n < 126:
        hdr = struct.pack("!BB", first, n)
    elif n <= 0xFFFF:
        hdr = struct.pack("!BBH", first, 126, n)
    else:
        hdr = struct.pack("!BBQ", first, 127, n)
    return hdr + payload


class WebSocketClosed(Exception):
    """Raised when the peer closes the WebSocket or the socket disconnects."""


class WebSocketConn:
    """Thread-safe RFC 6455 server WebSocket connection over a raw socket."""

    def __init__(self, sock: socket.socket) -> None:
        self.sock = sock
        self._send_lock = threading.Lock()
        self.closed = False
        try:
            self.sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        except Exception:
            pass

    def _recv_exact(self, n: int) -> bytes:
        buf = bytearray()
        while len(buf) < n:
            chunk = self.sock.recv(n - len(buf))
            if not chunk:
                raise WebSocketClosed("EOF")
            buf.extend(chunk)
        return bytes(buf)

    def send_frame(self, opcode: int, payload: bytes) -> bool:
        if self.closed:
            return False
        frame = encode_server_frame(opcode, payload)
        with self._send_lock:
            if self.closed:
                return False
            try:
                self.sock.sendall(frame)
                return True
            except Exception:
                self.closed = True
                return False

    def send_text(self, text: str) -> bool:
        return self.send_frame(OP_TEXT, text.encode("utf-8"))

    def send_json(self, obj: Any) -> bool:
        return self.send_text(json.dumps(obj, separators=(",", ":"), ensure_ascii=False))

    def send_bytes(self, data: bytes) -> bool:
        return self.send_frame(OP_BINARY, data)

    def send_ping(self, payload: bytes = b"") -> bool:
        return self.send_frame(OP_PING, payload[:125])

    def send_pong(self, payload: bytes = b"") -> bool:
        return self.send_frame(OP_PONG, payload[:125])

    def close(self, code: int = 1000) -> None:
        if not self.closed:
            try:
                self.send_frame(OP_CLOSE, struct.pack("!H", code))
            except Exception:
                pass
            self.closed = True
        try:
            self.sock.shutdown(socket.SHUT_RDWR)
        except Exception:
            pass
        try:
            self.sock.close()
        except Exception:
            pass

    def recv_message(self, timeout: float | None = 30.0) -> tuple[int, bytes] | None:
        """Read one complete RFC 6455 message (handles fragmentation, pings & masking).

        Returns `(opcode, payload)` for TEXT/BINARY messages, `None` on socket timeout,
        or raises `WebSocketClosed` on close/EOF/error.
        """
        if self.closed:
            raise WebSocketClosed("Already closed")
        self.sock.settimeout(timeout)
        frag_op: int | None = None
        frag_buf = bytearray()
        while True:
            try:
                hdr = self._recv_exact(2)
            except socket.timeout:
                if frag_op is None:
                    return None
                raise WebSocketClosed("Timeout mid-fragment")
            except WebSocketClosed:
                self.closed = True
                raise
            except OSError as exc:
                self.closed = True
                raise WebSocketClosed(str(exc))

            b0, b1 = hdr[0], hdr[1]
            fin = bool(b0 & 0x80)
            opcode = b0 & 0x0F
            masked = bool(b1 & 0x80)
            length = b1 & 0x7F
            if length == 126:
                length = struct.unpack("!H", self._recv_exact(2))[0]
            elif length == 127:
                length = struct.unpack("!Q", self._recv_exact(8))[0]
            if length > MAX_FRAME_BYTES:
                self.close(1009)
                raise WebSocketClosed("Frame too large")

            mask_key = self._recv_exact(4) if masked else b""
            payload = self._recv_exact(length) if length else b""
            if masked and payload:
                # Fast XOR unmasking
                m0, m1, m2, m3 = mask_key[0], mask_key[1], mask_key[2], mask_key[3]
                out = bytearray(payload)
                for i in range(len(out)):
                    m = (m0, m1, m2, m3)[i & 3]
                    out[i] ^= m
                payload = bytes(out)

            if opcode == OP_CLOSE:
                self.close(1000)
                raise WebSocketClosed("Peer closed")
            if opcode == OP_PING:
                self.send_pong(payload)
                continue
            if opcode == OP_PONG:
                continue

            if opcode == OP_CONT:
                if frag_op is None:
                    self.close(1002)
                    raise WebSocketClosed("Unexpected continuation")
                frag_buf.extend(payload)
                if len(frag_buf) > MAX_FRAME_BYTES:
                    self.close(1009)
                    raise WebSocketClosed("Message too large")
                if fin:
                    return (frag_op, bytes(frag_buf))
            elif opcode in (OP_TEXT, OP_BINARY):
                if fin:
                    return (opcode, payload)
                frag_op = opcode
                frag_buf = bytearray(payload)
            else:
                self.close(1003)
                raise WebSocketClosed(f"Unsupported opcode {opcode}")


def accept_ws(handler: Any) -> WebSocketConn | None:
    """Perform the HTTP 101 WebSocket handshake on a BaseHTTPRequestHandler."""
    ws_key = str(handler.headers.get("Sec-WebSocket-Key") or "").strip()
    if not ws_key:
        return None
    accept = compute_accept_key(ws_key)
    resp = (
        "HTTP/1.1 101 Switching Protocols\r\n"
        "Upgrade: websocket\r\n"
        "Connection: Upgrade\r\n"
        f"Sec-WebSocket-Accept: {accept}\r\n"
        "\r\n"
    ).encode("ascii")
    try:
        handler.connection.sendall(resp)
        # Tell BaseHTTPRequestHandler not to reuse this connection after do_GET returns
        handler.close_connection = True
        return WebSocketConn(handler.connection)
    except Exception:
        return None


class WebSocketClient(WebSocketConn):
    """The client side, for devices that answer JSON-RPC over a WebSocket."""

    def send_frame(self, opcode: int, payload: bytes) -> bool:
        if self.closed:
            return False
        frame = bytearray(encode_server_frame(opcode, payload))
        head = len(frame) - len(payload)
        frame[1] |= 0x80
        key = os.urandom(4)  # a client has to mask what it sends
        with self._send_lock:
            try:
                self.sock.sendall(bytes(frame[:head]) + key + bytes(b ^ key[i & 3] for i, b in enumerate(payload)))
                return True
            except OSError:
                self.closed = True
                return False

    def ask(self, req_id: int, method: str, params: Any, timeout: float = 6.0) -> dict[str, Any]:
        """One JSON-RPC call. Events that the device sends in between are passed over."""
        until = time.monotonic() + timeout
        if not self.send_json({"jsonrpc": "2.0", "id": req_id, "method": method, "params": params}):
            raise WebSocketClosed("Not connected")
        while (left := until - time.monotonic()) > 0:
            got = self.recv_message(left)
            if got is None:
                break
            try:
                reply = json.loads(got[1])
            except ValueError:
                continue
            if isinstance(reply, dict) and reply.get("id") == req_id and ("result" in reply or "error" in reply):
                return reply
        raise TimeoutError(f"No answer to {method} within {timeout:g} seconds")


def connect_ws(base_url: str, path: str = "/", protocol: str = "", timeout: float = 6.0) -> WebSocketClient:
    """Connects to http(s)://host:port. Devices have certificates of their own, so those are not checked."""
    parsed = urllib.parse.urlsplit(base_url)
    tls = parsed.scheme == "https"
    host, port = parsed.hostname or "", parsed.port or (443 if tls else 80)
    where = f"[{host}]" if ":" in host else host
    sock: socket.socket | None = None
    try:
        sock = socket.create_connection((host, port), timeout=timeout)
        if tls:
            sock = make_ssl_ctx(True).wrap_socket(sock, server_hostname=host)
        key = base64.b64encode(os.urandom(16)).decode("ascii")
        sock.sendall((f"GET {path} HTTP/1.1\r\nHost: {where}:{port}\r\nUpgrade: websocket\r\nConnection: Upgrade\r\nOrigin: {parsed.scheme}://{where}\r\n"
                      f"Sec-WebSocket-Key: {key}\r\nSec-WebSocket-Version: 13\r\n"
                      + (f"Sec-WebSocket-Protocol: {protocol}\r\n" if protocol else "") + "\r\n").encode("ascii"))
        head = b""
        while not head.endswith(b"\r\n\r\n"):  # byte by byte: a first message may follow at once
            byte = sock.recv(1)
            if not byte or len(head) > 16384:
                raise ConnectionError("no WebSocket answer")
            head += byte
        first, *lines = head.decode("latin-1").split("\r\n")
        said = {k.strip().lower(): v.strip() for k, _, v in (line.partition(":") for line in lines)}
        if first.split(" ")[1:2] != ["101"] or said.get("sec-websocket-accept") != compute_accept_key(key):
            raise ConnectionError(f"no WebSocket ({first[:80]})")
        return WebSocketClient(sock)
    except OSError as exc:
        if sock is not None:
            sock.close()
        raise KeyedError("commonWrFailed", f"{where} did not answer: {exc}", {"vendor": where, "detail": str(exc)}) from exc
