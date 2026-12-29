"""Handlers that call load_topology() while they hold the settings lock must answer, not hang the server.

Before the lock was re-entrant, one POST to the public flow webhook (any secret) hung that request and
every later request that needed settings. Synthetic data only; the server binds to 127.0.0.1."""
import json
import os
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))


class SettingsLockTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._tmp = tempfile.TemporaryDirectory(prefix="lannoc_lock_", ignore_cleanup_errors=True)
        os.environ["DATA_DIR"] = cls._tmp.name
        import serve_map
        cls.sm = serve_map
        cls._old_data_dir = serve_map.DATA_DIR
        serve_map.DATA_DIR = Path(cls._tmp.name)
        cls._old_settings = serve_map.SETTINGS_PATH
        serve_map.SETTINGS_PATH = Path(cls._tmp.name) / "settings.json"
        cls.server = serve_map.create_http_server("127.0.0.1", 0)
        cls.base = f"http://127.0.0.1:{cls.server.server_address[1]}"
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()
        setup_tok = (Path(cls._tmp.name) / "setup-token.txt").read_text(encoding="utf-8").strip()
        status, body = cls._call("POST", "/api/auth/setup", {"setupToken": setup_tok, "username": "admin", "password": "lock-test-pin-1", "pin": "lock-test-pin-1"}, token="")
        cls.token = body["token"]

    @classmethod
    def tearDownClass(cls) -> None:
        cls.server.shutdown()
        cls.server.server_close()
        cls.sm.SETTINGS_PATH = cls._old_settings
        cls.sm.DATA_DIR = cls._old_data_dir
        cls.sm.load_runtime_settings()
        cls._tmp.cleanup()

    @classmethod
    def _call(cls, method, path, body=None, token=None, headers=None):
        h = {"Content-Type": "application/json", **(headers or {})}
        tok = cls.token if token is None else token
        if tok:
            h["X-Z9-Token"] = tok
        data = json.dumps(body).encode() if body is not None else (b"{}" if method == "POST" else None)
        req = urllib.request.Request(cls.base + path, data=data, method=method, headers=h)
        try:
            with urllib.request.urlopen(req, timeout=10) as r:
                return r.status, json.loads(r.read() or b"{}")
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read() or b"{}")

    def test_lock_is_reentrant(self):
        with self.sm._settings_lock:
            self.assertTrue(self.sm._settings_lock.acquire(timeout=1))
            self.sm._settings_lock.release()

    def test_flow_webhook_answers_and_server_keeps_working(self):
        st, r = self._call("POST", "/api/v41/flows", {"name": "Lock test flow", "nodes": [{"id": "t", "type": "trigger_webhook", "cfg": {}}], "edges": []})
        self.assertEqual(st, 200, r)
        fid = r["flow"]["id"]
        st, r = self._call("POST", "/api/v43/flow-webhooks/rotate", {"flowId": fid})
        secret = r["webhook"]["secret"]
        # wrong secret, no sign-in: refused, quickly
        st, r = self._call("POST", f"/api/v41/flows/webhook/{fid}", {"x": 1}, token="", headers={"X-Webhook-Secret": "wrong"})
        self.assertEqual(st, 401, r)
        # right secret: the flow runs
        st, r = self._call("POST", f"/api/v41/flows/webhook/{fid}", {"x": 1}, token="", headers={"X-Webhook-Secret": secret})
        self.assertEqual(st, 200, r)
        self.assertIn("trace", r)
        # and requests that need settings still answer
        st, r = self._call("GET", "/api/v43/push/config")
        self.assertEqual(st, 200, r)

    def test_other_handlers_that_load_the_topology_under_the_lock(self):
        for path in ("/api/v42/arp-guard/approve", "/api/v44/config-drift/check", "/api/v44/config-drift/approve",
                     "/api/v43/risers"):
            body = {"fromNodeId": "a", "toNodeId": "b"} if path.endswith("risers") else {}
            st, r = self._call("POST", path, body)
            self.assertIn(st, (200, 400), (path, r))


if __name__ == "__main__":
    unittest.main()
