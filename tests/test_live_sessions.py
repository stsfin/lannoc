"""Live sessions (Remote Desktop, web terminal, file manager) with a synthetic endpoint and technician: an ended session
stays ended, nobody's session runs on after its window was closed, nothing is typed before the remote user has agreed,
a slow browser gets a whole picture, and a copied file keeps its owner and rights."""
import _paths  # noqa: F401
import base64
import os
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

import z9_file_relay as fr
import z9_live_session_sweep as sweep
import z9_rmm_agent as rmm
import z9_rmm_session_routes as routes
import z9_rmm_web_terminal as terminal
import z9_session_log as slog


def b64(data: bytes) -> str:
    return base64.b64encode(data).decode()


class LiveSessionCase(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="z9_live_")
        self.addCleanup(tmp.cleanup)
        self.d = Path(tmp.name)
        self.win = self.agent("SYN-WIN", "windows")
        self.lin = self.agent("syn-lin", "linux")

    def agent(self, name, os_name, **caps):
        tok = rmm.create_enrollment_token(self.d, label="syn", allow_remote_exec=True, allow_unattended_rd=True)["token"]
        aid = rmm.register_rmm_agent(self.d, {"enroll_token": tok, "hostname": name, "os": os_name, "arch": "x86_64",
                                              "agent_version": "5.28.0", "allow_remote_exec": True})["agent_id"]
        rmm.ingest_agent_telemetry(self.d, aid, {"cpu_pct": 5})
        return aid

    def rd(self, active=True):
        res = rmm.start_rd_session(self.d, self.win, operator="syn-tech", reason="synthetic")
        self.assertTrue(res["ok"], res)
        sid = res["session"]["session_id"]
        self.addCleanup(rmm._RD_SESSIONS.pop, sid, None)
        if active:
            self.sync(sid, status="active", no_inputs=True)
        return sid

    def pty(self):
        sid = rmm.start_pty_session(self.d, self.lin, operator="syn-tech")["session_id"]
        self.addCleanup(rmm._PTY_SESSIONS.pop, sid, None)
        return sid

    def sync(self, sid, **body):
        return rmm.rd_agent_sync(self.d, self.win, {"session_id": sid, **body})

    def log(self, sid):
        return slog.get_entry(self.d, sid)["entry"]

    def queued(self, aid):
        return [c for c in rmm._load_state(self.d)["commands"].values() if c["agent_id"] == aid and c["status"] == "queued"]


class RemoteDesktopTests(LiveSessionCase):
    def test_a_late_frame_does_not_revive_an_ended_session(self):
        for end in ("stop", "denied", "no_answer", "locked"):
            sid = self.rd(active=end == "stop")
            if end == "stop":
                rmm.stop_rd_session(self.d, sid)
            else:
                self.sync(sid, status=end, no_inputs=True)
            res = self.sync(sid, status="active", frame_b64=b64(b"late"), no_inputs=True)
            self.assertTrue(res["stop"], end)
            polled = rmm.rd_operator_poll(sid)
            self.assertEqual(polled["status"], "ended" if end == "stop" else end)
            self.assertEqual(polled["frame_b64"], "")
            self.assertNotEqual(self.log(sid)["status"], "active")

    def test_nothing_is_typed_before_the_user_has_agreed(self):
        sid = self.rd(active=False)
        for ev in ({"type": "text", "text": "syn"}, {"type": "mousedown", "x": 5, "y": 5}, {"type": "key", "key": "Enter"},
                   {"type": "paste", "text": "syn"}, {"type": "cad"}):
            res = rmm.rd_operator_input(sid, ev)
            self.assertFalse(res["ok"], ev)
            self.assertEqual(res["error_key"], "liveErrWaiting")
        self.assertTrue(rmm.rd_operator_input(sid, {"type": "quality", "level": "low"})["ok"])  # a setting may wait
        self.assertEqual([i["type"] for i in self.sync(sid, status="active")["inputs"]], ["quality"])
        self.assertTrue(rmm.rd_operator_input(sid, {"type": "text", "text": "syn"})["ok"])

    def test_a_locked_session_takes_no_input(self):
        sid = self.rd(active=False)
        self.sync(sid, status="locked", no_inputs=True)
        self.assertEqual(rmm.rd_operator_input(sid, {"type": "text", "text": "x"})["error_key"], "liveErrNotActive")

    def test_a_slow_browser_gets_every_changed_part(self):
        sid = self.rd()
        self.sync(sid, frame_b64=b64(b"full-1"), no_inputs=True)
        first = rmm.rd_operator_poll(sid)
        self.assertEqual(first["frame_b64"], b64(b"full-1"))
        # three updates arrive while the browser is still drawing the first picture
        self.sync(sid, tiles=[{"x": 0, "y": 0, "w": 64, "h": 64, "b64": b64(b"a1")}], no_inputs=True)
        self.sync(sid, tiles=[{"x": 64, "y": 0, "w": 64, "h": 64, "b64": b64(b"b1")}], no_inputs=True)
        self.sync(sid, tiles=[{"x": 0, "y": 0, "w": 64, "h": 64, "b64": b64(b"a2")}], no_inputs=True)
        late = rmm.rd_operator_poll(sid, since_frame=first["frame_seq"])
        self.assertEqual(late["frame_b64"], "")
        self.assertEqual({(tl["x"], tl["b64"]) for tl in late["tiles"]}, {(0, b64(b"a2")), (64, b64(b"b1"))})
        # a browser that joins now has no picture to put the parts on: it gets the whole one first
        joined = rmm.rd_operator_poll(sid, since_frame=-1)
        self.assertEqual(joined["frame_b64"], b64(b"full-1"))
        self.assertEqual(len(joined["tiles"]), 2)
        self.assertEqual(rmm.rd_operator_poll(sid, since_frame=late["frame_seq"])["tiles"], [])
        self.sync(sid, frame_b64=b64(b"full-2"), no_inputs=True)
        self.assertEqual(rmm.rd_operator_poll(sid, since_frame=late["frame_seq"])["tiles"], [])

    def test_the_privacy_curtain_is_on_when_the_endpoint_says_so(self):
        sid = self.rd()
        rmm.rd_operator_input(sid, {"type": "privacy", "enabled": True})
        self.assertFalse(rmm.rd_operator_poll(sid)["privacy_curtain"])
        self.sync(sid, privacy_curtain=True, no_inputs=True)
        self.assertTrue(rmm.rd_operator_poll(sid)["privacy_curtain"])

    def test_linux_has_no_remote_desktop(self):
        res = rmm.start_rd_session(self.d, self.lin, operator="syn-tech")
        self.assertEqual((res["ok"], res["error_key"]), (False, "rdErrOs"))
        self.assertEqual(self.queued(self.lin), [])

    def test_a_consent_question_nobody_waits_for_is_not_asked(self):
        sid = self.rd(active=False)
        self.assertEqual(len(self.queued(self.win)), 1)
        rmm.stop_rd_session(self.d, sid)  # the endpoint was offline and the technician gave up
        self.assertEqual(self.queued(self.win), [])


class ClosedWindowTests(LiveSessionCase):
    def test_remote_desktop_ends_when_its_window_is_gone(self):
        sid = self.rd()
        rmm.rd_operator_poll(sid)
        sweep.sweep(self.d)
        self.assertEqual(rmm.rd_operator_poll(sid)["status"], "active")
        rmm._RD_SESSIONS[sid]["operator_seen_ts"] -= sweep.OPERATOR_GONE_SEC + 5
        sweep.sweep(self.d)
        self.assertTrue(self.sync(sid, no_inputs=True)["stop"])
        self.assertEqual(self.log(sid)["status"], "window_closed")
        self.assertIn("ended_ts", self.log(sid))

    def test_a_terminal_with_running_output_ends_when_its_window_is_gone(self):
        sid = self.pty()
        rmm.pty_agent_sync(self.d, self.lin, {"session_id": sid, "output": "top - 12:00"})
        rmm._PTY_SESSIONS[sid]["operator_seen_ts"] -= sweep.OPERATOR_GONE_SEC + 5
        rmm.pty_agent_sync(self.d, self.lin, {"session_id": sid, "output": "top - 12:05"})  # output alone kept it alive
        sweep.sweep(self.d)
        self.assertTrue(rmm.pty_agent_sync(self.d, self.lin, {"session_id": sid})["stop"])
        self.assertEqual(self.log(sid)["status"], "window_closed")

    def test_an_endpoint_that_never_answers(self):
        rd, pty = self.rd(active=False), self.pty()
        for s in (rmm._RD_SESSIONS[rd], rmm._PTY_SESSIONS[pty]):
            for k in ("created_ts", "started_ts"):
                if k in s:
                    s[k] -= max(sweep.CONSENT_SEC, sweep.CONNECT_SEC) + 5
        sweep.sweep(self.d)
        self.assertEqual(self.log(rd)["status"], "no_answer")
        self.assertEqual(self.log(pty)["status"], "not_connected")
        self.assertEqual(self.queued(self.win) + self.queued(self.lin), [])

    def test_an_endpoint_that_went_away(self):
        sid = self.rd()
        rmm._RD_SESSIONS[sid]["agent_seen_ts"] = time.time() - sweep.AGENT_GONE_SEC - 5
        sweep.sweep(self.d)
        self.assertEqual(self.log(sid)["status"], "connection_lost")

    def test_ended_sessions_leave_the_memory(self):
        rd, pty = self.rd(), self.pty()
        rmm.stop_rd_session(self.d, rd)
        rmm.stop_pty_session(self.d, pty)
        sweep.sweep(self.d)
        self.assertIn(rd, rmm._RD_SESSIONS)  # the window may still ask how it ended
        rmm._RD_SESSIONS[rd]["ended_ts"] -= sweep.FORGET_SEC + 5
        rmm._PTY_SESSIONS[pty]["ended_ts"] -= sweep.FORGET_SEC + 5
        sweep.sweep(self.d)
        self.assertNotIn(rd, rmm._RD_SESSIONS)
        self.assertNotIn(pty, rmm._PTY_SESSIONS)

    def test_a_terminal_that_could_not_be_sent_is_not_kept(self):
        with mock.patch.object(terminal, "dispatch_signed_command", return_value={"ok": False, "error": "syn", "error_key": "scriptLibErrTooLong"}):
            res = rmm.start_pty_session(self.d, self.lin, operator="syn-tech")
        self.assertEqual((res["ok"], res["error_key"]), (False, "scriptLibErrTooLong"))
        self.assertEqual([s for s in rmm._PTY_SESSIONS.values() if s["data_dir"] == str(self.d)], [])


class FileManagerTests(LiveSessionCase):
    def setUp(self):
        super().setUp()
        self.sid = fr.start_session(self.d, self.lin, "syn-tech", "ugrp_admins")["session_id"]
        self.addCleanup(fr._SESS.pop, self.sid, None)
        ns = {}
        src = fr._linux_relay(self.sid)
        exec(compile(src[:src.index("SID =")] + src[src.index("def entry("):src.index("results, last =")], "relay", "exec"), ns)
        self.relay = ns
        self.files = self.d / "files"
        self.files.mkdir()

    def test_a_write_the_user_saw_fail_is_not_done_later(self):
        res = fr.request(self.sid, "write", {"path": "/syn", "data_b64": "", "final": True}, timeout=0.05)
        self.assertEqual((res["ok"], res["error_key"], res["pending"]), (False, "liveErrWaiting", True))
        self.assertEqual(fr.agent_sync(self.lin, {"session_id": self.sid})["requests"], [])

    def test_a_write_says_whether_the_file_is_there(self):
        for final in (False, True):
            def endpoint():
                req = fr.agent_sync(self.lin, {"session_id": self.sid, "wait": 5})["requests"][0]
                fr.agent_sync(self.lin, {"session_id": self.sid, "results": [{"id": req["id"], "ok": True, **self.relay["handle"](req)}]})

            path = self.files / f"syn-{final}.txt"
            th = threading.Thread(target=endpoint)
            th.start()
            res = fr.request(self.sid, "write", {"path": str(path), "data_b64": b64(b"synthetic"), **({"final": True} if final else {})}, timeout=10)
            th.join()
            self.assertEqual((res["ok"], res["written"], res["complete"], path.exists()), (True, 9, final, final))
            self.assertEqual(".lannoc-part" in res.get("note", ""), not final)

    def test_a_late_answer_is_not_kept(self):
        got = {}

        def endpoint():
            got["req"] = fr.agent_sync(self.lin, {"session_id": self.sid, "wait": 2})["requests"][0]

        th = threading.Thread(target=endpoint)
        th.start()
        res = fr.request(self.sid, "roots", {}, timeout=0.5)
        th.join()
        self.assertEqual(res["error_key"], "fsErrNoAnswer")
        fr.agent_sync(self.lin, {"session_id": self.sid, "results": [{"id": got["req"]["id"], "ok": True, "entries": []}]})
        self.assertEqual(fr._SESS[self.sid]["results"], {})

    def test_a_long_folder_says_that_it_is_cut(self):
        for i in range(12):
            (self.files / f"f{i:02}").write_text("x")
        self.relay["MAX_ENTRIES"] = 10
        out = self.relay["handle"]({"op": "list", "path": str(self.files)})
        self.assertEqual((len(out["entries"]), out["total"]), (10, 12))

    def write(self, path, data, final=True, offset=0):
        return self.relay["handle"]({"op": "write", "path": str(path), "offset": offset, "data_b64": b64(data), "final": final})

    def test_a_cancelled_copy_leaves_no_part_file(self):
        self.write(self.files / "big.bin", b"half", final=False)
        self.assertEqual([p.name for p in self.files.iterdir()], ["big.bin.lannoc-part"])
        self.relay["drop_parts"]()
        self.assertEqual(list(self.files.iterdir()), [])

    @unittest.skipIf(os.name == "nt", "owners and links work differently on Windows; tried on a Raspberry Pi")
    def test_a_replaced_file_keeps_its_rights_and_its_link(self):
        real = self.files / "real.conf"
        real.write_text("old")
        real.chmod(0o640)
        link = self.files / "link.conf"
        link.symlink_to(real)
        self.write(link, b"new")
        self.assertTrue(link.is_symlink())
        self.assertEqual(real.read_text(), "new")
        self.assertEqual(real.stat().st_mode & 0o777, 0o640)

    def test_what_runs_as_root_writes_no_guessable_files(self):
        rmm.start_pty_session(self.d, self.lin, operator="syn-tech")
        scripts = [c["script"] for c in rmm._load_state(self.d)["commands"].values()]
        scripts.append(rmm._build_macos_rd_relay_script("rd_syn", "syn", "syn", True))
        self.assertGreaterEqual(len(scripts), 3)
        for scr in scripts:
            self.assertNotIn("/tmp/lannoc-pty.log", scr)
            self.assertNotIn("/tmp/lannoc-fs.log", scr)
            self.assertNotIn("/tmp/lannoc-rd.log", scr)

    def test_a_new_agent_reads_its_token_itself(self):
        st = rmm._load_state(self.d)
        st["agents"][self.lin]["features"] = ["fs-helper", "fs-own-config"]
        rmm._save_state(self.d, st)
        for c in st["commands"].values():
            c["status"] = "completed"
        sid = fr.start_session(self.d, self.lin, "syn-tech", "ugrp_admins")["session_id"]
        self.addCleanup(fr._SESS.pop, sid, None)
        scr = [c["script"] for c in rmm._load_state(self.d)["commands"].values() if sid in c["script"]][0]
        self.assertIn(f"fs-helper --session-id {sid}", scr)
        self.assertNotIn("--token", scr)


class OpenSocketTests(LiveSessionCase):
    def test_a_technician_who_loses_the_role_is_cut_off(self):
        sid, sent, roles = self.rd(), [], ["ugrp_admins", "ugrp_admins", rmm.RMM_UNAUTHENTICATED]

        class Socket:
            closed = False

            def recv_message(self, timeout):
                time.sleep(0.05)

            def send_json(self, msg):
                sent.append(msg)
                return True

            def close(self):
                self.closed = True

        req = mock.Mock(data_dir=self.d)
        req.query.return_value = ""
        req.group.side_effect = lambda role: roles.pop(0) if len(roles) > 1 else roles[0]
        with mock.patch("z9_ws.accept_ws", return_value=Socket()), mock.patch.object(routes, "RIGHTS_EVERY_SEC", 0):
            routes._ws_relay(req, sid, {"ok": True}, lambda last: {"ok": True, "picture": 1}, lambda msg: None, "syn",
                             rmm._RD_SESSIONS[sid], "rmm_remote_desktop")
        self.assertEqual([bool(m.get("refused")) for m in sent], [False, False, False, True])
        self.assertTrue(sent[-1]["error"])

    def test_a_helper_that_cannot_start_ends_the_session_with_its_reason(self):
        sid = self.rd(active=False)
        rmm.submit_command_result(self.d, self.win, {"cmd_id": rmm._RD_SESSIONS[sid]["launch_cmd_id"], "exit_code": 1, "stdout": "",
                                                     "stderr": "No active desktop user session found."})
        polled = rmm.rd_operator_poll(sid)
        self.assertEqual((polled["status"], polled["error"]), ("failed", "No active desktop user session found."))
        self.assertEqual(self.log(sid)["status"], "failed")


class RefusalTests(LiveSessionCase):
    def test_every_refusal_has_a_key(self):
        sid = self.rd()
        rmm.stop_rd_session(self.d, sid)
        old = self.agent("SYN-OLD", "windows")
        st = rmm._load_state(self.d)
        st["agents"][old]["agent_version"] = "5.1.0"
        st["agents"][self.lin]["capabilities"]["remote_exec"] = False
        rmm._save_state(self.d, st)
        refusals = {
            "rd gone": rmm.rd_operator_poll("rd_none"),
            "rd ended": rmm.rd_operator_input(sid, {"type": "text", "text": "x"}),
            "chat ended": rmm.rd_send_chat(self.d, sid, "tech", "t", "hi"),
            "chat gone": rmm.rd_get_chat("rd_none"),
            "rd old agent": rmm.start_rd_session(self.d, old),
            "pty old agent": rmm.start_pty_session(self.d, old),
            "pty read-only": rmm.start_pty_session(self.d, self.lin),
            "pty gone": rmm.pty_operator_poll("pty_none"),
            "pty input": rmm.pty_operator_input("pty_none", "x"),
            "consent": rmm.set_agent_rd_consent(self.d, self.win, False),
            "fs read-only": fr.start_session(self.d, self.lin, "t", "ugrp_admins"),
            "fs unknown": fr.start_session(self.d, "nope", "t", "ugrp_admins"),
            "fs no helper": fr.start_session(self.d, self.win, "t", "ugrp_admins"),
            "fs gone": fr.request("fs_none", "roots", {}),
        }
        for name, res in refusals.items():
            self.assertFalse(res["ok"], name)
            self.assertTrue(res.get("error_key"), f"{name}: {res}")


class RelaySyntaxTests(unittest.TestCase):
    def test_the_relays_are_valid_python(self):
        for src in (fr._linux_relay("fs_syn"), rmm._PTY_RELAY_PY.replace("__SID__", "pty_syn")):
            res = subprocess.run([sys.executable, "-c", "import ast,sys; ast.parse(sys.stdin.read())"], input=src.encode(), capture_output=True)
            self.assertEqual(res.returncode, 0, res.stderr)


if __name__ == "__main__":
    unittest.main()
