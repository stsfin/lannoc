"""What a technician types for a live session stays text: it cannot run on the endpoint, and cannot take away the question
to its user. The endpoints and technicians are made up. On Windows the command lines are made by a real PowerShell."""
import _paths  # noqa: F401
import base64
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import lannoc_guest_wifi_delivery as delivery
import lannoc_rmm_agent as rmm
import lannoc_rmm_remote_desktop as rd
import lannoc_rmm_session_routes as routes

NASTY = ("$(Write-Host RAN; 6*7)", "ends with a backslash\\", "it\u201d; Write-Host RAN; $q=\u201d", "it\u2019s; Write-Host RAN; \u2019",
         'a" --session-id other', "`$(Write-Host RAN)`", "two\nlines", "-- not an option")


def windows_arguments(line: str) -> list[str]:
    import ctypes
    from ctypes import wintypes
    split = ctypes.windll.shell32.CommandLineToArgvW
    split.argtypes, split.restype = [wintypes.LPCWSTR, ctypes.POINTER(ctypes.c_int)], ctypes.POINTER(wintypes.LPWSTR)
    n = ctypes.c_int()
    found = split(line, ctypes.byref(n))
    return [found[i] for i in range(n.value)]


class StartScriptTests(unittest.TestCase):
    def test_the_typed_text_is_set_once_and_the_question_comes_before_it(self):
        for text in NASTY:
            for line in rd._build_windows_rd_relay_script("rd_syn", text, text, True, True).splitlines():
                if line.startswith(("$spawnArgs", "$argsStr")):
                    self.assertNotIn("Write-Host", line)
                    self.assertLess(line.index("--require-consent"), line.index("--operator"))
                if line.startswith(("$op = ", "$rsn = ")):
                    self.assertNotIn("\\", line)
                    self.assertNotIn('"', line)

    @unittest.skipUnless(sys.platform == "win32" and shutil.which("powershell"), "needs PowerShell on Windows")
    def test_a_real_powershell_makes_the_same_command_line_whatever_was_typed(self):
        script = "$cfg = @{server='https://syn.invalid'; agent_token='tok'; pin_sha256='ab'}\n"
        for text in NASTY:
            lines = rd._build_windows_rd_relay_script("rd_syn", text, text, True, True).splitlines()
            script += "\n".join(x for x in lines if x.startswith(("$op = ", "$rsn = ", "$spawnArgs", "$argsStr"))) + "\n"
            script += "foreach ($x in $spawnArgs, $argsStr) { Write-Host ('LINE:' + [Convert]::ToBase64String([Text.Encoding]::Unicode.GetBytes($x))) }\n"
        out = subprocess.run(["powershell", "-NoProfile", "-EncodedCommand", base64.b64encode(script.encode("utf-16-le")).decode()],
                             capture_output=True, text=True, timeout=60).stdout.split()
        self.assertEqual([x for x in out if not x.startswith("LINE:")], [], "something that was typed ran")
        self.assertEqual(len(out), 2 * len(NASTY))
        for i, row in enumerate(out):
            args = windows_arguments("x.exe " + base64.b64decode(row[5:]).decode("utf-16-le"))[1:]
            want = {"--server": "https://syn.invalid", "--token": "tok", "--session-id": "rd_syn"}
            self.assertEqual({k: args[args.index(k) + 1] for k in want}, want)
            self.assertIn("--require-consent", args)
            self.assertEqual(len(args), 12 if i % 2 == 0 else 14, args)
            reason = args[args.index("--reason") + 1]
            self.assertEqual(reason, args[args.index("--operator") + 1])
            self.assertIn({0: "$(Write-Host RAN; 6*7)", 1: "ends with a backslash", 2: "it\u201d; Write", 3: "it\u2019s; Write", 4: "--session-id other",
                           5: "`$(Write-Host RAN)`", 6: "two lines", 7: "not an option"}[i // 2], reason)
            self.assertFalse(reason.startswith("-"), "the agent would take it for an option")

    def test_a_log_rule_and_the_printer_name_stay_text_too(self):
        q = "\u2019"
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            tok = rmm.create_enrollment_token(d, label="syn", allow_remote_exec=True)["token"]
            aid = rmm.register_rmm_agent(d, {"enroll_token": tok, "hostname": "SYN-WIN", "os": "windows", "arch": "x86_64", "allow_remote_exec": True})["agent_id"]
            rule = rmm.save_log_alert_rule(d, {"name": f"Ann{q}s rule", "source_type": "custom_file", "log_path": f"C:\\Ann{q}s\\a.log", "pattern": f"can{q}t"})["rule"]
            script = rmm.run_custom_log_scan_on_agent(d, aid, rule["id"])["command"]["script"]
        for text in (f"'C:\\Ann{q}{q}s\\a.log'", f"'can{q}{q}t'", f"'[Log Rule] Ann{q}{q}s rule'"):
            self.assertIn(text, script)
        with mock.patch.object(delivery.platform, "system", return_value="Windows"), \
                mock.patch.object(delivery, "get_guest_wifi_config", return_value={"config": {"printMode": "windows", "printTarget": f"Ann{q}s printer"}}), \
                mock.patch.object(delivery, "build_guest_wifi_poster_pdf", return_value=b"syn"), \
                mock.patch.object(delivery.subprocess, "run", return_value=mock.Mock(returncode=0)) as run:
            self.assertTrue(delivery.print_guest_wifi_poster(Path("syn"))["ok"])
        self.assertIn(f"-ArgumentList 'Ann{q}{q}s printer'", run.call_args[0][0][-1])


class WhoTests(unittest.TestCase):
    def test_one_users_consent_does_not_open_another_users_windows_session(self):
        for consent, ok in ((True, False), (False, True)):
            session = {"status": "active", "stop": False, "inputs": [], "require_consent": consent}
            with mock.patch.dict(rd._RD_SESSIONS, {"rd_syn": session}):
                res = rd.rd_operator_input("rd_syn", {"type": "session", "wts_session_id": 3})
            self.assertEqual((res["ok"], len(session["inputs"])), (ok, int(ok)), res)

    def test_the_chat_and_the_log_name_the_signed_in_technician(self):
        req = mock.Mock(data_dir=Path("syn"))
        req.actor.return_value, req.group.return_value = "ann", "ugrp_admins"
        req.body.return_value = {"session_id": "rd_syn", "text": "hello", "author": "Somebody else", "agent_id": "a", "require_consent": True}
        with mock.patch.object(routes, "_rd_ok", return_value=True), mock.patch.object(routes._rmm, "rd_send_chat") as send, \
                mock.patch.object(routes._rmm, "set_agent_rd_consent") as consent:
            routes._route_rd_chat_send(req)
            routes._route_rd_consent(req)
        self.assertEqual(send.call_args[0][3], "ann")
        self.assertEqual(consent.call_args[1]["actor"], "ann")


if __name__ == "__main__":
    unittest.main()
