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
        cls._tmp = tempfile.TemporaryDirectory(prefix="z9_routed_http_", ignore_cleanup_errors=True)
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
        st, res, _ = cls._req("POST", "/api/auth/setup", {"setupToken": setup_tok, "username": "admin", "password": "routed-test-pin-1", "pin": "routed-test-pin-1"}, token=None)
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
            headers["X-Z9-Token"] = tok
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

    # --- Config backups (one store behind three APIs) --------------------------------------------
    def test_config_backup_routes_write_and_read_back(self):
        cfg_a = "/system identity set name=http-sw\n"
        cfg_b = cfg_a + "/interface vlan add name=iot vlan-id=40\n"
        st, res, _ = self._req("POST", "/api/v39/config-snapshot", {"deviceId": "http-sw", "config": cfg_a})
        self.assertEqual((st, res["count"]), (200, 1), res)
        st, res, _ = self._req("POST", "/api/v57/config-backup/save", {"device_id": "http-sw", "config_text": cfg_b, "device_label": "HTTP SW"})
        self.assertEqual(st, 200, res)
        self.assertTrue(res["drifted"])
        second = res["snapshot"]["id"]
        # the panel, the NOC list and the MSP list all see both snapshots
        st, res, _ = self._req("GET", "/api/v39/config-diff?device=http-sw")
        self.assertIn("+/interface vlan add name=iot vlan-id=40", res["diff"])
        st, res, _ = self._req("GET", "/api/noc/config-backups?nodeId=http-sw")
        self.assertEqual(st, 200)
        self.assertEqual(len(res["files"]), 2)  # the NOC answer, not the MSP one
        self.assertEqual(res["files"][0], second)
        st, res, _ = self._req("GET", "/api/v57/config-backup")
        dev = next(d for d in res["devices"] if d["device_id"] == "http-sw")
        self.assertEqual((dev["device_label"], dev["snapshot_count"], dev["drifted"]), ("HTTP SW", 2, True))
        st, res, _ = self._req("POST", "/api/noc/config-backups", {"action": "diff", "nodeId": "http-sw", "fileA": dev["snapshots"][0]["id"], "fileB": second})
        self.assertIn("+/interface vlan add name=iot vlan-id=40", res["diff"])
        st, res, _ = self._req("POST", "/api/v57/config-backup/accept-baseline", {"device_id": "http-sw", "snapshot_id": second})
        self.assertEqual((st, res["baseline_id"]), (200, second))
        st, res, _ = self._req("GET", f"/api/v57/config-backup/diff?device_id=http-sw&to_id={second}")
        self.assertEqual(st, 200)
        self.assertFalse(res["drifted"])  # from = the accepted baseline

    def test_config_backup_routes_keep_their_error_answers(self):
        st, res, _ = self._req("POST", "/api/v39/config-snapshot", {"deviceId": "x", "config": "  "})
        self.assertEqual(st, 400)
        self.assertIn("required", res["error"])
        st, res, _ = self._req("POST", "/api/v57/config-backup/save", {"device_id": "", "config_text": "x"})
        self.assertEqual(st, 400)
        st, res, _ = self._req("GET", "/api/v57/config-backup/diff?device_id=no-such-device")
        self.assertEqual(st, 404)
        st, res, _ = self._req("POST", "/api/v57/config-backup/accept-baseline", {"device_id": "no-such-device"})
        self.assertEqual(st, 400)
        st, res, _ = self._req("POST", "/api/noc/config-backups", {"action": "diff", "nodeId": "http-sw", "fileA": "../x.cfg", "fileB": "y.cfg"})
        self.assertEqual(st, 200)
        self.assertFalse(res["ok"])
        st, res, _ = self._req("GET", "/api/v39/config-diff?a=notanumber")
        self.assertEqual(st, 200)  # non-numeric index falls back safely to default instead of 500
        self.assertTrue(res["ok"])

    def test_config_schedules_save_read_back_and_run(self):
        rows = [{"id": "sched-http", "nodeId": "sched-sw", "ip": "192.168.50.9", "kind": "routeros_rest",
                 "username": "admin", "password": "sched-secret-1", "enabled": False, "intervalHours": 24}]
        st, res, _ = self._req("POST", "/api/noc/config-schedules", {"schedules": rows})
        self.assertEqual(st, 200, res)
        st, res, _ = self._req("GET", "/api/noc/config-schedules")
        row = next(r for r in res["schedules"] if r.get("id") == "sched-http")
        self.assertEqual(row["password"], "")  # never sent back
        self.assertTrue(row.get("passwordMasked"))
        st, res, _ = self._req("POST", "/api/noc/config-schedules", {"action": "run"})
        self.assertEqual((st, res["ok"], res["ran"]), (200, True, 0))  # disabled: nothing runs, nothing is contacted

    # --- Module switches: only enforced ones close their routes -----------------------------------
    def test_profiles_do_not_close_cards_that_stay_visible(self):
        """These cards stay on screen in every profile, so no switch of home_lite or smb_it may close their routes."""
        import z9_modules
        visible_card_routes = ["/api/v45/cable-book", "/api/v45/shutdown-seqs", "/api/v49/postmortem/list", "/api/v53/warroom",
                               "/api/v53/warroom/plug-links", "/api/v60/stepup/policy", "/api/v48/ticketing/config"]
        try:
            for profile in ("home_lite", "smb_it"):
                z9_modules.save_modules_config(self.sm.DATA_DIR, {"profile": profile})
                for path in visible_card_routes:
                    st, res, _ = self._req("GET", path)
                    with self.subTest(profile=profile, path=path):
                        self.assertNotEqual(st, 403, res)
                if profile == "home_lite":  # dns_zones is off here, and the DNS card hides with it: closed
                    st, res, _ = self._req("GET", "/api/v87/dns/state")
                    self.assertEqual((st, res.get("error_key")), (403, "moduleDisabled"))
        finally:
            z9_modules.save_modules_config(self.sm.DATA_DIR, {"profile": "enterprise_msp"})
        st, _, _ = self._req("GET", "/api/v87/dns/state")
        self.assertEqual(st, 200)

    def test_only_listed_switches_are_enforced(self):
        enforced = {r.module for r in self.sm.ROUTER.routes() if self.sm.ROUTER.enforces(r.module)}
        self.assertLessEqual(enforced, set(self.sm.ENFORCED_MODULE_SWITCHES))
        self.assertEqual({r.module for r in self.sm.ROUTER.routes() if r.module} - enforced, set())  # no name that switches nothing

    # --- Gates still apply to every routed path ------------------------------------------------
    def test_routed_paths_still_require_login_and_admin(self):
        problems = []
        exempt_seen = []
        for r in self.sm.ROUTER.routes():
            if r.prefix:
                continue
            if r.path == "/topology-data.js":
                continue  # answers with an empty map: test_map_and_settings_routes
            if r.method == "GET" and r.path in self.sm.LOGIN_GATE_EXEMPT_GET_PATHS:
                exempt_seen.append(f"{r.method} {r.path}")
                continue
            st, res, _ = self._req(r.method, r.path, {} if r.method == "POST" else None, token=None)
            if st not in (401, 403):
                if r.method == "POST" and r.path in self.sm.LOGIN_GATE_EXEMPT_POST_PATHS:
                    exempt_seen.append(f"{r.method} {r.path}")
                else:
                    problems.append(f"{r.method} {r.path} answered {st} without a token")
        self.assertEqual(problems, [])
        # routed paths that answer without sign-in on purpose (the probe agent download, the customer portal view, which
        # checks its own portal token, the Remote Desktop agent's chat and signalling, which check the agent's Bearer
        # token, the RMM agent and Tech Companion installers, the support request from the endpoint's tray icon, and
        # the Google Drive and report mailbox sign-in callbacks, which need a one-time state this server handed out, and
        # the setup wizard's status, asked before anyone can sign in, and the enrollment of a probe, which needs a one-time token);
        # the answer to a waiting flow from a notification, which needs the one-time token of that notification;
        # the ping, and the check of a guest share link; and signing in itself, which checks a PIN, a password, a setup token
        # or the sign-in provider's answer (test_sign_in_routes); and the connection of the Android app, which checks the key
        # of its phone (test_android_companion); and support with a PIN, off by default, which checks the key of the request (test_sos);
        # a new one must be added here
        _R = "/api/v56/rmm-agent/"
        SIGN_IN = ["GET /api/auth/status", "GET /api/v35/oidc/config", "GET /api/v35/oidc/login", "GET /api/v35/oidc/callback",
                   "GET /api/v37/security/require-login", "POST /api/auth/lock", "POST /api/auth/setup", "POST /api/auth/setup-restore",
                   "POST /api/v34/business/login/approval-status", "POST /api/v34/business/login/pin", "POST /api/v34/business/login/phone", "POST /api/v34/business/logout"]
        self.assertEqual(sorted(exempt_seen), sorted(["GET /api/ping", "GET /api/v62/ca/crl.pem", "GET /api/v62/ca/crl.der", "GET /api/v64/android-companion/stream", "GET /api/noc/guest/check", "GET /api/v52/probe/script", "GET /api/v56/portal/view",
                                                      "GET /api/cloud-backup/oauth-callback", "GET /api/reports/oauth-callback", "GET /api/onboarding/status",
                                                      "POST /api/v52/probe/register", *SIGN_IN,
                                                      "GET " + _R + "rd/agent-chat", "GET " + _R + "rd/agent-ui", "GET " + _R + "rd/rtc/agent-signal",
                                                      "GET " + _R + "install.sh", "GET " + _R + "install.ps1",
                                                      "GET " + _R + "install-mac.sh", "GET " + _R + "install-py.sh",
                                                      "GET " + _R + "python-agent.py", "GET " + _R + "companion-install.ps1",
                                                      "GET " + _R + "companion-install.sh",
                                                      "POST /api/v62/webpush/action",
                                                      "GET /api/passwords/share/meta", "POST /api/passwords/share/claim", "GET /api/passwords/script/items",
                                                      "GET /sos", "GET /api/sos/program", *(f"POST /api/sos/{x}" for x in ("start", "status", "wait", "stop"))]))
        # the gate refuses for the right reason, not because the route broke
        st, res, _ = self._req("GET", "/api/v47/guest-wifi", token=None)
        self.assertEqual(st, 401)
        self.assertTrue(res.get("requireLogin"))
        st, res, _ = self._req("POST", "/api/v87/dns/zone/save", {"domain": "x.example.com"}, token="wrong-token")
        self.assertIn(st, (401, 403))


if __name__ == "__main__":
    unittest.main()
