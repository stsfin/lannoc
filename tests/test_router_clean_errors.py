"""Tests for clean API errors: no OS paths leaked, no double response, 500 on POST server faults."""
from __future__ import annotations

import _paths  # noqa: F401
import types
import unittest
import urllib.error
from pathlib import Path

import lannoc_router as lr
from lannoc_common import KeyedError


class _FakeHttp:
    def __init__(self) -> None:
        self.headers: dict[str, str] = {}
        self.sent: list[tuple[int, object]] = []

    def _send_json(self, status: int, payload: object) -> None:
        self.sent.append((int(status), payload))

    def _send_bytes(self, status: int, content_type: str, data: bytes, headers=None) -> None:
        self.sent.append((int(status), data))


class TestRouterCleanErrors(unittest.TestCase):
    def _make_router(self, routes: list) -> lr.Router:
        mod = types.SimpleNamespace(__name__="fake_feat", ROUTES=routes)
        r = lr.Router(lambda: Path("."), lambda _d, _m: True)
        r.add(mod)
        return r

    def test_oserror_hides_server_path_and_returns_500_on_post(self) -> None:
        def boom(req: lr.Request) -> None:
            raise FileNotFoundError("[Errno 2] No such file or directory: '/etc/z9/secret.key'")

        r = self._make_router([("POST", "/api/test/boom", boom, None)])
        http = _FakeHttp()
        r.dispatch(http, "POST", "/api/test/boom")
        self.assertEqual(len(http.sent), 1)
        status, payload = http.sent[0]
        self.assertEqual(status, 500)
        self.assertEqual(payload["error_key"], "errServerLog")
        self.assertNotIn("/etc/z9", str(payload))

    def test_other_errors_keep_their_words(self) -> None:
        """A device that doesn't answer is no fault of this server, and a web address is no path on it."""
        for exc, words in ((ConnectionRefusedError(111, "Connection refused"), "Connection refused"), (TimeoutError("timed out"), "timed out"),
                           (urllib.error.URLError("no route to host"), "no route to host"), (OSError(28, "No space left on device"), "No space left"),
                           (ValueError("https://nas.example/data/x did not answer"), "/data/x")):
            def boom(req: lr.Request, exc: Exception = exc) -> None:
                raise exc
            http = _FakeHttp()
            self._make_router([("POST", "/api/test/x", boom, None)]).dispatch(http, "POST", "/api/test/x")
            self.assertIn(words, str(http.sent[0][1]))
        for text in ("C:\\Users\\z9\\x.json is locked", "open('/var/lib/z9/x.json') failed"):
            self.assertEqual(lr.error_answer(ValueError(text), "t")["error_key"], "errServerLog")

    def test_no_second_answer_after_handler_already_sent(self) -> None:
        def half_sent(req: lr.Request) -> None:
            req.send(200, {"ok": True})
            raise RuntimeError("late crash after send")

        r = self._make_router([("POST", "/api/test/half", half_sent, None)])
        http = _FakeHttp()
        r.dispatch(http, "POST", "/api/test/half")
        self.assertEqual(len(http.sent), 1)
        self.assertEqual(http.sent[0], (200, {"ok": True}))

    def test_client_errors_still_return_400(self) -> None:
        def bad_input(req: lr.Request) -> None:
            raise KeyedError("testBad", "Bad value")

        def bad_num(req: lr.Request) -> None:
            int("not-a-number")

        r = self._make_router([
            ("POST", "/api/test/bad", bad_input, None),
            ("POST", "/api/test/num", bad_num, None),
        ])
        h1, h2 = _FakeHttp(), _FakeHttp()
        r.dispatch(h1, "POST", "/api/test/bad")
        r.dispatch(h2, "POST", "/api/test/num")
        self.assertEqual(h1.sent[0][0], 400)
        self.assertEqual(h2.sent[0][0], 400)
        self.assertEqual(h2.sent[0][1]["error_key"], "errNotANumber")


if __name__ == "__main__":
    unittest.main()
