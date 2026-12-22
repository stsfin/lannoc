"""A small HTTP server on 127.0.0.1 that stands in for an outside service and remembers what it was asked."""
from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, Callable


class Recorder:
    """answer(method, path, body) returns (status, JSON answer)."""

    def __init__(self, answer: Callable[[str, str, Any], tuple[int, Any]] = lambda m, p, b: (200, {})) -> None:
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
                status, out = answer(self.command, self.path, body)
                data = json.dumps(out).encode("utf-8")
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            do_GET = do_POST = do_PUT = do_PATCH = _do

            def log_message(self, *a: Any) -> None:
                pass

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_address[1]}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def close(self) -> None:
        self.server.shutdown()
        self.server.server_close()
