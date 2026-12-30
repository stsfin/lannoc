"""Support with a PIN, with a synthetic program: off by default, one PIN for one session, the consent question, limits, and what the program is given."""
import _paths  # noqa: F401
import hashlib
import io
import json
import shutil
import threading
import time
import unittest
import zipfile
from unittest import mock

import z9_rmm_agent as rmm
import z9_rmm_remote_desktop as desktop
import z9_rmm_scope_gate as gate
import z9_sos as sos
from live_server import LiveServerCase
from test_live_sessions import LiveSessionCase

PROGRAM = b"MZ synthetic program"


def app_zip():
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as z:
        info = zipfile.ZipInfo("Z9 Support.app/Contents/MacOS/z9-support")
        info.external_attr = 0o100755 << 16
        z.writestr(info, b"synthetic program")
    return out.getvalue()


def clear():
    for book in (sos._OPEN, sos._CALLS, sos._WRONG):
        book.clear()
    sos._FETCH.update(busy=False, error="", tried=0.0)


def note_of(raw):
    assert raw.endswith(sos.MAGIC)
    n = int.from_bytes(raw[-16:-8], "little")
    return raw[:-16 - n], json.loads(raw[-16 - n:-16])


class PinTests(LiveSessionCase):
    def setUp(self):
        super().setUp()
        clear()
        self.addCleanup(clear)

    def ask(self, waiting=True, system="windows"):
        r = sos.new_request("192.0.2.7", "https://z9.example.com", "", "fi", system)
        if waiting:
            self.assertEqual(sos.wait(r["key"], "SYN-PC <b>", sec=0)["state"], "waiting")
        return r

    def claim(self, pin):
        res = sos.claim(self.d, pin, "syn-tech", "synthetic", "ugrp_admins")
        if res.get("ok"):
            self.addCleanup(rmm._RD_SESSIONS.pop, res["session"]["session_id"], None)
        return res

    def test_a_pin_starts_one_session_that_asks_the_user(self):
        r = self.ask()
        pin = r["pin"]
        got = {}
        t = threading.Thread(target=lambda: got.update(sos.wait(r["key"], "SYN-PC", sec=5)))
        t.start()
        time.sleep(0.1)
        res = self.claim(f"{pin[:3]} {pin[3:]}")
        self.assertTrue(res["ok"], res)
        t.join(5)
        sid = res["session"]["session_id"]
        self.assertEqual((got["state"], got["session_id"], got["operator"]), ("start", sid, "syn-tech"))
        self.assertEqual(got["ui"]["lang"], "fi")
        rec = desktop._RD_SESSIONS[sid]
        self.assertTrue(rec["require_consent"])
        self.assertEqual((rec["agent_id"], rec["hostname"]), (f"sos_{r['id']}", "SYN-PC"))
        self.assertEqual(self.claim(pin)["error_key"], "sosErrPin", "the PIN is used up")
        self.assertEqual(sos.wait(r["key"], "", sec=0)["state"], "over", "the token is handed out once")

    def test_the_program_has_to_run_there(self):
        r = self.ask(waiting=False)
        self.assertEqual(self.claim(r["pin"])["error_key"], "sosErrPin")
        self.assertEqual(self.claim("")["error_key"], "sosErrPin", "a used PIN is empty")

    def test_the_name_of_the_computer_is_cleaned(self):
        self.assertEqual(self.ask()["host"], "SYN-PC b")

    def test_guessing_is_slowed(self):
        r = self.ask()
        wrong = "000000" if r["pin"] != "000000" else "000001"
        for _ in range(sos.MAX_WRONG_PINS):
            self.assertEqual(self.claim(wrong)["error_key"], "sosErrPin")
        self.assertEqual(self.claim(r["pin"])["error_key"], "sosErrBusy")

    def test_one_address_gets_only_some_pins(self):
        for _ in range(sos.MAX_PER_CALLER):
            self.assertTrue(self.ask(waiting=False))
        self.assertIsNone(sos.new_request("192.0.2.7", "https://z9.example.com", "", "en"))
        self.assertTrue(sos.new_request("192.0.2.8", "https://z9.example.com", "", "en"))

    def test_an_old_pin_is_refused(self):
        r = self.ask()
        r["created"] -= sos.VALID_SEC + 1
        self.assertEqual(self.claim(r["pin"])["error_key"], "sosErrPin")
        self.assertEqual(sos.wait(r["key"], "", sec=0)["state"], "over")

    def test_the_user_can_end_it(self):
        r = self.ask()
        sid = self.claim(r["pin"])["session"]["session_id"]
        sos.stop(self.d, r["key"])
        self.assertTrue(desktop._rd_over(desktop._RD_SESSIONS[sid]))
        self.assertEqual(sos._state(r), "over")

    def look(self, pin):
        return sos.look(self.d, pin, "syn-tech", "ugrp_admins")

    def test_the_technician_sees_that_a_mac_needs_help(self):
        r = self.ask(waiting=False, system="macos")
        self.assertEqual(self.look(r["pin"]), {"ok": True, "os": "macos", "ready": False})
        self.assertEqual(self.claim(r["pin"])["error_key"], "sosErrPin", "no session before the program runs")
        sos.wait(r["key"], "SYN-MAC", sec=0)
        self.assertTrue(self.look(r["pin"])["ready"])
        self.assertEqual(self.claim(r["pin"])["session"]["os"], "macos")
        self.assertEqual(self.look(r["pin"])["error_key"], "sosErrPin", "the PIN is used up")

    def test_looking_is_no_way_to_guess(self):
        r = self.ask(waiting=False)
        self.assertEqual(self.look(r["pin"])["error_key"], "sosErrPin", "on Windows only once it runs")
        for _ in range(sos.MAX_WRONG_PINS):
            self.look("")
        self.assertEqual(self.look(r["pin"])["error_key"], "sosErrBusy")
        with mock.patch.object(rmm, "rmm_group_customer_scope", return_value=["syn-customer"]):
            self.assertEqual(self.look(r["pin"])["error_key"], "sosErrScope")

    def test_a_mac_that_reopens_the_app_goes_on(self):
        r = self.ask(system="macos")
        sid = self.claim(r["pin"])["session"]["session_id"]
        first = sos.wait(r["key"], "", sec=0)
        again = sos.wait(r["key"], "", sec=0)
        self.assertEqual((first["state"], again["state"], again["agreed"]), ("start", "start", False), "not asked yet")
        desktop._RD_SESSIONS[sid]["status"] = "active"
        self.assertEqual((sos.wait(r["key"], "", sec=0)["agreed"], again["token"]), (True, first["token"]))
        sos.stop(self.d, r["key"])
        self.assertEqual(sos.wait(r["key"], "", sec=0)["state"], "over")

    def test_a_role_with_some_customers_has_no_way_in(self):
        r = self.ask()
        with mock.patch.object(rmm, "rmm_group_customer_scope", return_value=["syn-customer"]):
            self.assertEqual(self.claim(r["pin"])["error_key"], "sosErrScope")
        sid = self.claim(r["pin"])["session"]["session_id"]
        req = mock.Mock(data_dir=self.d, group=lambda *a: "ugrp_admins")
        with mock.patch.object(rmm, "rmm_group_customer_scope", return_value=["syn-customer"]):
            self.assertEqual(gate.session_refusal(req, desktop._RD_SESSIONS[sid], "rmm_remote_desktop")["error_key"], "sosErrScope")


class ProgramTests(LiveSessionCase):
    def setUp(self):
        super().setUp()
        clear()
        self.addCleanup(clear)
        sos.write_json(self.d / "sos.json", {"enabled": True})

    def policy(self, version, sha=hashlib.sha256(PROGRAM).hexdigest(), mac=hashlib.sha256(PROGRAM).hexdigest(), **more):
        pol = {"target_version": version, "binaries": {"windows-x86_64": {"url": "https://example.com/agent.exe", "sha256": sha},
                                                       "macos-support": {"url": "https://example.com/mac.zip", "sha256": mac}}, **more}
        return mock.patch.object(rmm, "get_update_policy", return_value={"ok": True, "policy": pol})

    def fetch(self):
        answer = mock.MagicMock()
        answer.__enter__.return_value.read.return_value = PROGRAM
        with mock.patch.object(sos.urllib.request, "urlopen", return_value=answer) as opened:
            sos.fetch_programs(self.d)
        # Background jobs of a test server in the same process ask for other addresses.
        asked = [c.args[0] if isinstance(c.args[0], str) else c.args[0].full_url for c in opened.call_args_list]
        return sum(url.startswith("https://example.com/") for url in asked)

    def test_the_program_is_checked_and_kept(self):
        with self.policy("6.0.0"):
            self.assertEqual([self.fetch(), self.fetch()], [2, 0], "both, and only once")
            self.assertEqual([sos.program_state(self.d, s)["state"] for s in sos.PROGRAMS], ["ready", "ready"])

    def test_the_program_for_macs_can_come_later(self):
        with mock.patch.object(rmm, "fetch_github_agent_release") as asked:
            with self.policy("6.0.0", mac=""):
                self.assertEqual(self.fetch(), 1)
                self.assertEqual([sos.program_state(self.d, s)["state"] for s in sos.PROGRAMS], ["ready", "missing"])
            self.assertEqual(asked.call_count, 1, "looks for it")
            with self.policy("6.0.0", mac="", enabled=False):
                self.fetch()
            self.assertEqual(asked.call_count, 1, "a version that somebody chose stays")
            with self.policy("6.0.0"):
                self.fetch()
            self.assertEqual(asked.call_count, 1)

    def test_a_wrong_checksum_is_refused(self):
        with self.policy("6.0.0", "0" * 64):
            with self.assertRaises(ValueError):
                self.fetch()
            self.assertEqual(sos._kept(self.d), {})

    def test_an_old_agent_is_not_offered(self):
        with self.policy("5.42.0", mac=""):
            self.assertEqual(self.fetch(), 0)
            self.assertEqual(sos.program_state(self.d)["state"], "old")


class PageTests(LiveServerCase):
    def setUp(self):
        clear()
        self.addCleanup(clear)
        p = mock.patch.object(sos, "tick")
        p.start()
        self.addCleanup(p.stop)

    def switch(self, on):
        step = {"Host": "localhost", "X-Z9-StepUp-Token": rmm.issue_step_up_token(self.d)["step_up_token"]}
        self.assertEqual(self.raw("POST", "/api/v56/rmm-agent/sos/config", {"enabled": on}, headers=step)[0], 200)

    def test_from_the_page_to_the_program(self):
        origin = {"origin": self.base}
        self.assertEqual(self.raw("GET", "/sos", token=False)[0], 404, "off by default")
        self.assertEqual(self.call("POST", "/api/sos/start", origin, token=False)[0], 404)
        self.switch(True)
        st, page, _ = self.raw("GET", "/sos", token=False)
        self.assertEqual(st, 200)
        self.assertIn(b"/api/sos/start", page)
        self.assertEqual(self.call("POST", "/api/sos/start", origin, token=False)[0], 503, "no program yet")
        (self.d / "sos").mkdir()
        sos._file(self.d).write_bytes(PROGRAM)
        sos.write_json(self.d / "sos" / "agent.json", {"version": "6.0.0", "sha256": "x"})
        self.assertEqual(self.call("POST", "/api/sos/start", {"origin": "https://evil.example.com"}, token=False)[0], 503)
        st, r = self.call("POST", "/api/sos/start", origin, token=False)
        self.assertEqual(st, 200, r)
        self.assertRegex(r["pin"], r"^\d{6}$")
        st, raw, _ = self.raw("GET", f"/api/sos/program?key={r['key']}", token=False)
        program, note = note_of(raw)
        self.assertEqual((st, program), (200, PROGRAM))
        self.assertEqual((note["server"], note["key"], note["pin_sha256"]), (self.base, r["key"], ""))
        self.assertNotIn(r["pin"], json.dumps(note))
        self.assertEqual(self.raw("GET", "/api/sos/program?key=other", token=False)[0], 404)
        self.assertEqual(self.call("POST", "/api/sos/status", {"key": r["key"]}, token=False)[1]["state"], "waiting")
        self.assertEqual(self.call("POST", "/api/sos/stop", {"key": r["key"]}, token=False)[0], 200)
        self.assertEqual(self.call("POST", "/api/sos/wait", {"key": r["key"]}, token=False)[1]["state"], "over")
        self.switch(False)
        self.assertEqual(self.raw("GET", f"/api/sos/program?key={r['key']}", token=False)[0], 404)

    def test_a_mac_gets_an_app_with_the_note_in_it(self):
        self.switch(True)
        self.addCleanup(shutil.rmtree, self.d / "sos")
        self.addCleanup(self.switch, False)
        start = {"origin": self.base, "system": "macos"}
        (self.d / "sos").mkdir()
        sos._file(self.d).write_bytes(PROGRAM)
        sos.write_json(self.d / "sos" / "agent.json", {"version": "6.0.0", "sha256": "x"})
        self.assertEqual(self.call("POST", "/api/sos/start", start, token=False)[0], 503, "only the program for Windows is there")
        sos._file(self.d, "macos").write_bytes(app_zip())
        sos.write_json(self.d / "sos" / "support-mac.json", {"version": "6.0.0", "sha256": "x"})
        r = self.call("POST", "/api/sos/start", start, token=False)[1]
        st, raw, _ = self.raw("GET", f"/api/sos/program?key={r['key']}", token=False)
        with zipfile.ZipFile(io.BytesIO(raw)) as z:
            program = z.infolist()[0]
            self.assertEqual((st, z.testzip(), program.external_attr >> 16), (200, None, 0o100755), "still a program")
            note = json.loads(z.read(sos.MAC_NOTE))
        self.assertEqual((note["server"], note["key"]), (self.base, r["key"]))

    def test_the_technician_has_to_sign_in_and_confirm(self):
        self.switch(True)
        self.assertEqual(self.call("POST", "/api/v56/rmm-agent/sos/look", {"pin": "123456"}, token=False)[0], 401)
        self.assertEqual(self.call("POST", "/api/v56/rmm-agent/sos/look", {"pin": "123456"})[1]["error_key"], "sosErrPin")
        self.assertEqual(self.call("POST", "/api/v56/rmm-agent/sos/start", {"pin": "123456"}, token=False)[0], 401)
        self.assertEqual(self.call("POST", "/api/v56/rmm-agent/sos/start", {"pin": "123456"})[0], 403)
        self.assertEqual(self.call("GET", "/api/v56/rmm-agent/sos/config", token=False)[0], 401)


if __name__ == "__main__":
    unittest.main()
