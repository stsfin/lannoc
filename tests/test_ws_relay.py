#!/usr/bin/env python3
"""Synthetic unit & loopback tests for Phase 25.2 RFC 6455 WebSocket relay (`z9_ws.py`)."""

from __future__ import annotations

import _paths  # noqa: F401
import json
import socket
import struct
import threading
import unittest

import z9_ws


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
            z9_ws.compute_accept_key("dGhlIHNhbXBsZSBub25jZQ=="),
            "s3pPLMBiTxaQ9kYGzzhZRbK+xOo=",
        )

    def test_is_ws_upgrade_detection(self):
        self.assertTrue(z9_ws.is_ws_upgrade({"Upgrade": "websocket", "Sec-WebSocket-Key": "abc123=="}))
        self.assertTrue(z9_ws.is_ws_upgrade({"Upgrade": "WebSocket", "Sec-WebSocket-Key": "xyz=="}))
        self.assertFalse(z9_ws.is_ws_upgrade({"Upgrade": "h2c", "Sec-WebSocket-Key": "abc=="}))
        self.assertFalse(z9_ws.is_ws_upgrade({"Upgrade": "websocket"}))
        self.assertFalse(z9_ws.is_ws_upgrade({}))

    def test_loopback_masked_text_ping_large_and_close(self):
        srv_sock, cli_sock = socket.socketpair()
        try:
            ws = z9_ws.WebSocketConn(srv_sock)
            cli_sock.settimeout(5.0)

            # 1. Small masked JSON frame (e.g. RD mouse click)
            ev = {"type": "click", "x": 420, "y": 310, "btn": 0}
            cli_sock.sendall(_mask_client_frame(z9_ws.OP_TEXT, json.dumps(ev).encode("utf-8")))
            op, data = ws.recv_message(timeout=3.0)
            self.assertEqual(op, z9_ws.OP_TEXT)
            self.assertEqual(json.loads(data.decode("utf-8")), ev)

            # 2. Ping from client -> automatic Pong from server, followed by 16-bit length text frame
            cli_sock.sendall(_mask_client_frame(z9_ws.OP_PING, b"hb"))
            med_payload = ("A" * 2048).encode("utf-8")
            cli_sock.sendall(_mask_client_frame(z9_ws.OP_TEXT, med_payload))
            op2, data2 = ws.recv_message(timeout=3.0)
            self.assertEqual(op2, z9_ws.OP_TEXT)
            self.assertEqual(data2, med_payload)
            pong_op, pong_data = _read_server_frame(cli_sock)
            self.assertEqual(pong_op, z9_ws.OP_PONG)
            self.assertEqual(pong_data, b"hb")

            # 3. Large (>64 KiB) server-to-client JSON frame (e.g. RD JPEG frame)
            big_frame = {"ok": True, "frame_seq": 7, "frame_b64": "B" * 70000}
            t = threading.Thread(target=ws.send_json, args=(big_frame,))
            t.start()
            s_op, s_data = _read_server_frame(cli_sock)
            t.join(timeout=3.0)
            self.assertEqual(s_op, z9_ws.OP_TEXT)
            parsed = json.loads(s_data.decode("utf-8"))
            self.assertEqual(parsed["frame_seq"], 7)
            self.assertEqual(len(parsed["frame_b64"]), 70000)

            # 4. Client close frame -> WebSocketClosed
            cli_sock.sendall(_mask_client_frame(z9_ws.OP_CLOSE, struct.pack("!H", 1000)))
            with self.assertRaises(z9_ws.WebSocketClosed):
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

    def _device(self, answer, pieces: bool = False) -> str:
        """A made-up device: answers each JSON-RPC call with an event first, then with answer(method, params)."""
        srv = socket.create_server(("127.0.0.1", 0))
        self.addCleanup(srv.close)
        self.asked: list[str] = []

        def run() -> None:
            while True:
                try:
                    sock, _ = srv.accept()
                except OSError:
                    return
                head = b""
                while b"\r\n\r\n" not in head:
                    head += sock.recv(4096)
                self.asked.append(head.decode())
                key = head.split(b"Sec-WebSocket-Key: ")[1].split(b"\r\n")[0].decode()
                sock.sendall(f"HTTP/1.1 101 Switching Protocols\r\nSec-WebSocket-Accept: {z9_ws.compute_accept_key(key)}\r\n\r\n".encode())
                ws = z9_ws.WebSocketConn(sock)
                try:
                    while got := ws.recv_message(5):
                        req = json.loads(got[1])
                        ws.send_json({"jsonrpc": "2.0", "method": "event", "params": ["net", {}]})
                        reply = json.dumps({"jsonrpc": "2.0", "id": req["id"], **answer(req["method"], req["params"])}).encode()
                        half = len(reply) // 2 if pieces else len(reply)
                        first = bytearray(z9_ws.encode_server_frame(z9_ws.OP_TEXT, reply[:half]))
                        first[0] &= 0xFF if half == len(reply) else 0x7F
                        sock.sendall(bytes(first) + (z9_ws.encode_server_frame(z9_ws.OP_CONT, reply[half:]) if half < len(reply) else b""))
                except z9_ws.WebSocketClosed:
                    pass
        threading.Thread(target=run, daemon=True).start()
        return f"http://127.0.0.1:{srv.getsockname()[1]}"

    def test_the_client_side(self) -> None:
        base = self._device(lambda method, params: {"result": [method, params]}, pieces=True)
        ws = z9_ws.connect_ws(base, "/x", "ubus-json", 3)
        long = "ä" * 40_000
        self.assertEqual(ws.ask(7, "echo", [long], 3)["result"], ["echo", [long]])
        ws.close()
        self.assertIn("GET /x HTTP/1.1", self.asked[0])
        self.assertIn("Sec-WebSocket-Protocol: ubus-json\r\n", self.asked[0])

    def test_a_device_without_websocket(self) -> None:
        srv = socket.create_server(("127.0.0.1", 0))
        self.addCleanup(srv.close)

        def run() -> None:
            sock, _ = srv.accept()
            sock.recv(4096)
            sock.sendall(b"HTTP/1.1 404 Not Found\r\nContent-Length: 0\r\n\r\n")
            sock.close()
        threading.Thread(target=run, daemon=True).start()
        with self.assertRaises(z9_ws.KeyedError) as e:
            z9_ws.connect_ws(f"http://127.0.0.1:{srv.getsockname()[1]}", timeout=3)
        self.assertIn("404", str(e.exception))

    def test_truenas_over_it(self) -> None:
        import z9_truenas_client as client
        import z9_truenas_rmm as rmm

        def answer(method, params):
            if method == "auth.login_with_api_key":
                return {"result": params == ["syn-key"]}
            return {"error": {"message": "no such method"}} if method == "app.query" else {"result": [method, params]}
        base = self._device(answer)
        self.assertEqual(client._truenas_ws_call(base, "syn-key", "disk.query", []), ["disk.query", []])
        with self.assertRaisesRegex(RuntimeError, "rejected"):
            client._truenas_ws_call(base, "wrong", "disk.query")
        with self.assertRaisesRegex(RuntimeError, "no such method"):
            client._truenas_ws_call(base, "syn-key", "app.query")
        self.assertEqual(rmm._ws_batch_query(base, "syn-key", [("app.query", []), ("pool.query", [1])]), {"pool.query": ["pool.query", [1]]})


if __name__ == "__main__":
    unittest.main()
