#!/usr/bin/env python3
"""Synthetic unit & loopback tests for Phase 25.2 RFC 6455 WebSocket relay (`lannoc_ws.py`)."""

from __future__ import annotations

import _paths  # noqa: F401
import json
import socket
import struct
import threading
import unittest

import lannoc_ws


def _mask_client_frame(opcode: int, payload: bytes, mask_key: bytes = b"\x37\xfa\x21\x3d") -> bytes:
    """Encode a masked RFC 6455 client-to-server frame."""
    first = 0x80 | (opcode & 0x0F)
    n = len(payload)
    if n < 126:
        hdr = struct.pack("!BB", first, 0x80 | n)
    elif n <= 0xFFFF:
        hdr = struct.pack("!BBH", first, 0x80 | 126, n)
    else:
        hdr = struct.pack("!BBQ", first, 0x80 | 127, n)
    masked = bytes(payload[i] ^ mask_key[i & 3] for i in range(n))
    return hdr + mask_key + masked


def _read_server_frame(sock: socket.socket) -> tuple[int, bytes]:
    """Decode one unmasked server-to-client RFC 6455 frame."""
    def _exact(n: int) -> bytes:
        buf = bytearray()
        while len(buf) < n:
            ch = sock.recv(n - len(buf))
            assert ch, "unexpected EOF"
            buf.extend(ch)
        return bytes(buf)

    b0, b1 = _exact(2)
    opcode = b0 & 0x0F
    assert (b1 & 0x80) == 0, "server frames must not be masked"
    length = b1 & 0x7F
    if length == 126:
        length = struct.unpack("!H", _exact(2))[0]
    elif length == 127:
        length = struct.unpack("!Q", _exact(8))[0]
    return opcode, _exact(length)


class TestWebSocketRelay(unittest.TestCase):
    def test_rfc6455_accept_key_vector(self):
        # Official RFC 6455 Section 1.3 test vector
        self.assertEqual(
            lannoc_ws.compute_accept_key("dGhlIHNhbXBsZSBub25jZQ=="),
            "s3pPLMBiTxaQ9kYGzzhZRbK+xOo=",
        )

    def test_is_ws_upgrade_detection(self):
        self.assertTrue(lannoc_ws.is_ws_upgrade({"Upgrade": "websocket", "Sec-WebSocket-Key": "abc123=="}))
        self.assertTrue(lannoc_ws.is_ws_upgrade({"Upgrade": "WebSocket", "Sec-WebSocket-Key": "xyz=="}))
        self.assertFalse(lannoc_ws.is_ws_upgrade({"Upgrade": "h2c", "Sec-WebSocket-Key": "abc=="}))
        self.assertFalse(lannoc_ws.is_ws_upgrade({"Upgrade": "websocket"}))
        self.assertFalse(lannoc_ws.is_ws_upgrade({}))

    def test_loopback_masked_text_ping_large_and_close(self):
        srv_sock, cli_sock = socket.socketpair()
        try:
            ws = lannoc_ws.WebSocketConn(srv_sock)
            cli_sock.settimeout(5.0)

            # 1. Small masked JSON frame (e.g. RD mouse click)
            ev = {"type": "click", "x": 420, "y": 310, "btn": 0}
            cli_sock.sendall(_mask_client_frame(lannoc_ws.OP_TEXT, json.dumps(ev).encode("utf-8")))
            op, data = ws.recv_message(timeout=3.0)
            self.assertEqual(op, lannoc_ws.OP_TEXT)
            self.assertEqual(json.loads(data.decode("utf-8")), ev)

            # 2. Ping from client -> automatic Pong from server, followed by 16-bit length text frame
            cli_sock.sendall(_mask_client_frame(lannoc_ws.OP_PING, b"hb"))
            med_payload = ("A" * 2048).encode("utf-8")
            cli_sock.sendall(_mask_client_frame(lannoc_ws.OP_TEXT, med_payload))
            op2, data2 = ws.recv_message(timeout=3.0)
            self.assertEqual(op2, lannoc_ws.OP_TEXT)
            self.assertEqual(data2, med_payload)
            pong_op, pong_data = _read_server_frame(cli_sock)
            self.assertEqual(pong_op, lannoc_ws.OP_PONG)
            self.assertEqual(pong_data, b"hb")

            # 3. Large (>64 KiB) server-to-client JSON frame (e.g. RD JPEG frame)
            big_frame = {"ok": True, "frame_seq": 7, "frame_b64": "B" * 70000}
            t = threading.Thread(target=ws.send_json, args=(big_frame,))
            t.start()
            s_op, s_data = _read_server_frame(cli_sock)
            t.join(timeout=3.0)
            self.assertEqual(s_op, lannoc_ws.OP_TEXT)
            parsed = json.loads(s_data.decode("utf-8"))
            self.assertEqual(parsed["frame_seq"], 7)
            self.assertEqual(len(parsed["frame_b64"]), 70000)

            # 4. Client close frame -> WebSocketClosed
            cli_sock.sendall(_mask_client_frame(lannoc_ws.OP_CLOSE, struct.pack("!H", 1000)))
            with self.assertRaises(lannoc_ws.WebSocketClosed):
                ws.recv_message(timeout=3.0)
            self.assertTrue(ws.closed)
        finally:
            try:
                cli_sock.close()
            except Exception:
                pass
            try:
                srv_sock.close()
            except Exception:
                pass


if __name__ == "__main__":
    unittest.main()
