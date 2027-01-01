"""Tests for local-only break-glass emergency sign-in."""
from __future__ import annotations

import importlib.util
import json
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from live_server import LiveServerCase
import z9_break_glass as bg

ROOT = Path(__file__).resolve().parents[1]


class BreakGlassSignInTests(LiveServerCase):
    def test_issue_redeem_once_and_reject_reuse_or_expired(self) -> None:
        waiting = lambda: self.call("GET", "/api/auth/status", token=False)[1]["emergencyCode"]
        self.assertFalse(waiting())
        issued = bg.issue_break_glass_token(self.d, ttl_minutes=10)
        tok = issued["token"]
        self.assertTrue(waiting(), "the sign-in windows offer the field now")
        self.assertTrue(tok.startswith("bg_"))

        # Raw token must NEVER be stored on disk (only its SHA-256 hash)
        raw_disk = (self.d / ".break_glass.json").read_text(encoding="utf-8")
        self.assertNotIn(tok, raw_disk)

        # Wrong token returns 401 and does not consume valid token
        st_bad, _ = self.call("POST", "/api/auth/break-glass", {"token": "bg_wrong"})
        self.assertEqual(st_bad, 401)
        self.assertTrue((self.d / ".break_glass.json").is_file())

        told: list = []
        services = self.sm.ROUTER._services
        real = services["notify_alert"]
        services["notify_alert"] = lambda *a: told.append(a)
        self.addCleanup(services.__setitem__, "notify_alert", real)

        # Valid token returns 200 with a working admin session token and deletes .break_glass.json
        st_ok, res = self.call("POST", "/api/auth/break-glass", {"token": tok})
        self.assertEqual(st_ok, 200, res)
        self.assertTrue(res.get("breakGlass"))
        self.assertFalse(waiting())
        self.assertTrue(res.get("token"))
        self.assertFalse((self.d / ".break_glass.json").exists())

        self.assertIn("break_glass_used", [a[0] for a in told], "somebody hears about it")

        # A forgotten password can be replaced with this session
        new = {"username": "admin", "password": "Synthetic-new-1"}
        self.assertEqual(self.call("POST", "/api/v34/business/users", new, token=False, headers={"X-Z9-Token": res["token"]})[0], 200)
        self.assertEqual(self.call("POST", "/api/v34/business/login", new, token=False)[0], 200)

        # Reusing the same token must fail
        st_again, _ = self.call("POST", "/api/auth/break-glass", {"token": tok})
        self.assertEqual((st_again, _["error_key"]), (401, "bgErr"))

        # Expired token must fail
        issued2 = bg.issue_break_glass_token(self.d, ttl_minutes=5)
        rec = json.loads((self.d / ".break_glass.json").read_text(encoding="utf-8"))
        rec["expires_at"] = time.time() - 10
        (self.d / ".break_glass.json").write_text(json.dumps(rec), encoding="utf-8")
        self.assertFalse(waiting())
        st_exp, _ = self.call("POST", "/api/auth/break-glass", {"token": issued2["token"]})
        self.assertEqual(st_exp, 401)


class WindowsProgramTests(unittest.TestCase):
    def test_an_older_installation_keeps_its_data_folder(self) -> None:
        spec = importlib.util.spec_from_file_location("z9_win_folder", ROOT / "packaging" / "windows" / "z9_win.py")
        win = importlib.util.module_from_spec(spec)
        with mock.patch.object(sys, "path", [str(ROOT / "packaging" / "windows"), *sys.path]):
            spec.loader.exec_module(win)
        with tempfile.TemporaryDirectory() as tmp, mock.patch.dict(os.environ, {"LOCALAPPDATA": tmp}):
            self.assertEqual(win._default_data_dir().name, "Z9 Control Center")
            (Path(tmp) / "LAN NOC").mkdir()
            self.assertEqual(win._default_data_dir().name, "LAN NOC")

    def test_the_store_app_keeps_its_data_where_windows_does_not_delete_it(self) -> None:
        spec = importlib.util.spec_from_file_location("z9_win_store", ROOT / "packaging" / "windows" / "z9_win.py")
        win = importlib.util.module_from_spec(spec)
        with mock.patch.object(sys, "path", [str(ROOT / "packaging" / "windows"), *sys.path]):
            spec.loader.exec_module(win)
        self.assertFalse(win._from_store())
        with tempfile.TemporaryDirectory() as tmp:
            home, local = Path(tmp) / "home", Path(tmp) / "local"
            old = local / "Z9 Control Center"
            home.mkdir()
            old.mkdir(parents=True)
            (old / "topology.json").write_text("{}", encoding="utf-8")
            (home / "Z9 Control Center.copying").mkdir()
            with mock.patch.dict(os.environ, {"LOCALAPPDATA": str(local), "USERPROFILE": str(home)}):
                here = win._store_data_dir()
                self.assertEqual((here, [p.name for p in home.iterdir()]), (home / "Z9 Control Center", ["Z9 Control Center"]))
                (here / "topology.json").write_text('{"new": 1}', encoding="utf-8")
                self.assertEqual(win._store_data_dir(), here)
                self.assertEqual((here / "topology.json").read_text(encoding="utf-8"), '{"new": 1}', "copied only once")
                self.assertEqual((old / "topology.json").read_text(encoding="utf-8"), "{}")
                here.rename(home / "away")
                with mock.patch.object(win, "_from_store", return_value=True), mock.patch.object(win, "_ping", return_value=True), \
                        mock.patch.object(win.webbrowser, "open") as browser, mock.patch.object(sys, "argv", ["Z9.exe"]):
                    win.main()  # the ordinary program is running
                browser.assert_called_once()
                self.assertFalse(here.exists())
                with mock.patch.object(win.shutil, "copytree", side_effect=OSError("synthetic")), mock.patch.object(win, "_show") as show, self.assertRaises(OSError):
                    win._store_data_dir()
                self.assertFalse(here.exists())
                show.assert_called_once()

    def test_the_code_is_shown_and_not_logged(self) -> None:
        spec = importlib.util.spec_from_file_location("z9_win", ROOT / "packaging" / "windows" / "z9_win.py")
        win = importlib.util.module_from_spec(spec)
        with mock.patch.object(sys, "path", [str(ROOT / "packaging" / "windows"), *sys.path]):
            spec.loader.exec_module(win)
        with tempfile.TemporaryDirectory() as tmp, mock.patch.dict(os.environ, {"DATA_DIR": tmp}), mock.patch.object(sys, "path", list(sys.path)), \
                mock.patch.object(sys, "argv", ["Z9.exe", "--break-glass", "--ttl", "7"]), mock.patch.object(sys, "stdout", None), \
                mock.patch.object(sys, "stderr", None), mock.patch.object(win, "_show") as show, \
                mock.patch.object(win, "_ping", return_value=True), mock.patch.object(win.webbrowser, "open") as browser:
            try:
                win.main()
            finally:
                if sys.stdout:
                    sys.stdout.close()
            text = show.call_args.args[0]
            code = next(line for line in text.splitlines() if line.startswith("bg_"))
            self.assertIn("7 minutes", text)
            self.assertTrue(browser.call_args.args[0].endswith("/#break-glass"))
            for f in Path(tmp).rglob("*"):
                if f.is_file():
                    self.assertNotIn(code, f.read_text(encoding="utf-8", errors="replace"), f.name)
            self.assertTrue(bg.redeem_break_glass_token(Path(tmp), code))


if __name__ == "__main__":
    unittest.main()
