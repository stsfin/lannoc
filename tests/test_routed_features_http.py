"""HTTP tests for features served through the router (Guest Wi-Fi, DNS Zones).

Covers what moving routes out of serve_map.py could break: answers and headers stay the same,
saved data reads back, and the login and admin gates still apply to every routed path.
Synthetic data only; nothing here reaches a real router, printer or FTP server.
"""
import _paths  # noqa: F401

import json
import os
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path


class RoutedFeaturesHttpTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._tmp = tempfile.TemporaryDirectory(prefix="z9_routed_http_")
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
        st, res, _ = cls._req("POST", "/api/auth/setup", {"setupToken": setup_tok, "newPin": "routed-test-pin-1"}, token=None)
        assert st == 200, res
        cls.token = res["token"]

    @classmethod
    def tearDownClass(cls) -> None:
        cls.server.shutdown()
        cls.server.server_close()
        cls.sm.SETTINGS_PATH = cls._old_settings
        cls.sm.DATA_DIR = cls._old_data_dir
        cls.sm.load_runtime_settings()
        cls._tmp.cleanup()

    @classmethod
    def _req(cls, method, path, body=None, token="default"):
        headers = {"Content-Type": "application/json"}
        tok = cls.token if token == "default" else token
        if tok:
            headers["X-LanMap-Token"] = tok
        data = json.dumps(body).encode() if body is not None else (b"{}" if method == "POST" else None)
        req = urllib.request.Request(cls.base + path, method=method, data=data, headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=10) as r:
                raw, st, hdrs = r.read(), r.status, r.headers
        except urllib.error.HTTPError as e:
            raw, st, hdrs = e.read(), e.code, e.headers
        ctype = hdrs.get("Content-Type", "")
        return st, (json.loads(raw or b"{}") if "json" in ctype else raw), hdrs

    # --- Guest Wi-Fi -----------------------------------------------------------------------------
    def test_guest_wifi_save_reads_back(self):
        st, res, _ = self._req("POST", "/api/v47/guest-wifi", {"ssid": "Lobby-Test", "password": "correct-horse-42", "routerType": "manual"})
        self.assertEqual(st, 200, res)
        st, res, _ = self._req("GET", "/api/v47/guest-wifi")
        self.assertEqual(st, 200)
        self.assertEqual(res["config"]["ssid"], "Lobby-Test")
        self.assertEqual(res["config"]["password"], "correct-horse-42")
        self.assertIn("Lobby-Test", res["config"]["qrPayload"])

    def test_guest_wifi_rotate_with_custom_password_and_history(self):
        self._req("POST", "/api/v47/guest-wifi", {"ssid": "Rotate-Test", "routerType": "manual", "notifyWebhook": "",
                                                  "autoPrintOnRotate": False, "autoFtpOnRotate": False})
        st, res, _ = self._req("POST", "/api/v47/guest-wifi/rotate", {"password": "rotated-pass-77"})
        self.assertEqual(st, 200, res)
        self.assertEqual(res["config"]["password"], "rotated-pass-77")
        st, res, _ = self._req("GET", "/api/v47/guest-wifi")
        self.assertEqual(res["config"]["password"], "rotated-pass-77")
        self.assertEqual(res["config"]["history"][0]["password"], "rotated-pass-77")
        # and a generated one when none is given
        st, res, _ = self._req("POST", "/api/v47/guest-wifi/rotate", {})
        self.assertEqual(st, 200, res)
        self.assertNotEqual(res["config"]["password"], "rotated-pass-77")

    def test_guest_wifi_posters_keep_their_headers(self):
        st, raw, hdrs = self._req("GET", "/api/v47/guest-wifi/poster?lang=fi")
        self.assertEqual(st, 200)
        self.assertEqual(hdrs["Content-Type"], "text/html; charset=utf-8")
        self.assertEqual(hdrs["Cache-Control"], "no-store")
        self.assertEqual(int(hdrs["Content-Length"]), len(raw))
        self.assertIn("Vieras-Wi-Fi", raw.decode("utf-8"))
        st, raw, hdrs = self._req("GET", "/api/v47/guest-wifi/poster.pdf")
        self.assertEqual(st, 200)
        self.assertEqual(hdrs["Content-Type"], "application/pdf")
        self.assertEqual(hdrs["Content-Disposition"], 'inline; filename="guest-wifi-poster.pdf"')
        self.assertTrue(raw.startswith(b"%PDF-"))

    # --- Gates still apply to every routed path ------------------------------------------------
    def test_routed_paths_still_require_login_and_admin(self):
        problems = []
        for r in self.sm.ROUTER.routes():
            if r.prefix:
                continue
            st, res, _ = self._req(r.method, r.path, {} if r.method == "POST" else None, token=None)
            if st not in (401, 403):
                problems.append(f"{r.method} {r.path} answered {st} without a token")
        self.assertEqual(problems, [])
        # the gate refuses for the right reason, not because the route broke
        st, res, _ = self._req("GET", "/api/v47/guest-wifi", token=None)
        self.assertEqual(st, 401)
        self.assertTrue(res.get("requireLogin"))
        st, res, _ = self._req("POST", "/api/v87/dns/zone/save", {"domain": "x.example.com"}, token="wrong-token")
        self.assertIn(st, (401, 403))


if __name__ == "__main__":
    unittest.main()
