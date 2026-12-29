"""A small HTTP server on 127.0.0.1 that stands in for an outside service and remembers what it was asked."""
from __future__ import annotations

import _paths  # noqa: F401
import json
import ssl
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Callable

import z9_p256_certs


class Recorder:
    """answer(method, path, body) returns (status, JSON answer) or (status, answer, headers); an answer that is text is sent
    as it is. tls=True: over HTTPS with a certificate made for it."""

    def __init__(self, answer: Callable[[str, str, Any], tuple[Any, ...]] = lambda m, p, b: (200, {}), tls: bool = False) -> None:
        self.calls: list[tuple[str, str, Any, dict[str, str]]] = []
        rec = self

        class Handler(BaseHTTPRequestHandler):
            def _do(self) -> None:
                raw = self.rfile.read(int(self.headers.get("Content-Length") or 0))
                try:
                    body: Any = json.loads(raw) if raw else None
                except ValueError:
                    body = raw.decode("utf-8")
                rec.calls.append((self.command, self.path, body, dict(self.headers)))
                status, out, *more = answer(self.command, self.path, body)
                data = (out if isinstance(out, str) else json.dumps(out)).encode("utf-8")
                self.send_response(status)
                self.send_header("Content-Type", "text/plain" if isinstance(out, str) else "application/json")
                for k, v in (more[0] if more else {}).items():
                    self.send_header(k, v)
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            do_GET = do_POST = do_PUT = do_PATCH = do_DELETE = _do

            def log_message(self, *a: Any) -> None:
                pass

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        if tls:
            with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
                cert, key = z9_p256_certs.generate_self_signed_p256_cert(["localhost", "127.0.0.1"], days=2)
                Path(d, "c.pem").write_text(cert, encoding="utf-8")
                Path(d, "k.pem").write_text(key, encoding="utf-8")
                ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
                ctx.minimum_version = ssl.TLSVersion.TLSv1_2
                ctx.load_cert_chain(Path(d, "c.pem"), Path(d, "k.pem"))
            self.server.socket = ctx.wrap_socket(self.server.socket, server_side=True)
        self.port = self.server.server_address[1]
        self.url = f"{'https' if tls else 'http'}://127.0.0.1:{self.port}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def close(self) -> None:
        self.server.shutdown()
        self.server.server_close()
