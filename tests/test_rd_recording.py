"""Recordings of Remote Desktop sessions, with synthetic pictures: what is written, that the user is told, that no way
around the server is left, playback in parts, and that old recordings go."""
import _paths  # noqa: F401
import os
import time
import unittest
from unittest import mock

import z9_rd_recording as rec
import z9_rmm_agent as rmm
import z9_rmm_remote_desktop as desktop
import z9_session_log as slog
from test_live_sessions import b64, LiveSessionCase


def wait_for(what, sec=5.0):
    end = time.time() + sec
    while time.time() < end:
        if what():
            return True
        time.sleep(0.01)
    return False


class RecordingTests(LiveSessionCase):
    def setUp(self):
        super().setUp()
        p = mock.patch.object(rec, "EVERY_SEC", 0.02)
        p.start()
        self.addCleanup(p.stop)
        self.assertTrue(rec.set_config(self.d, {"enabled": True}, "syn-admin")["ok"])

    def finish(self, sid):
        rmm.stop_rd_session(self.d, sid)
        self.assertTrue(wait_for(lambda: sid not in rec._RUNNING))

    def test_pictures_and_changed_tiles_are_kept(self):
        sid = self.rd()
        self.sync(sid, status="active", frame_b64=b64(b"one"), out_width=100, out_height=50, no_inputs=True)
        self.assertTrue(wait_for(lambda: rec.has_recording(self.d, sid)))
        self.sync(sid, status="active", tiles=[{"x": 0, "y": 0, "w": 8, "h": 8, "b64": b64(b"tile")}], no_inputs=True)
        time.sleep(0.1)
        self.finish(sid)
        part = rec.read_part(self.d, sid)
        self.assertEqual(part["frames"][0]["f"], b64(b"one"))
        self.assertEqual([x["b64"] for x in part["frames"][-1]["tiles"]], [b64(b"tile")])
        self.assertIsNone(part["next"])
        self.assertTrue(slog.get_entry(self.d, sid)["has_recording"])
        self.assertTrue(slog.list_entries(self.d)["entries"][0]["has_recording"])
        self.assertNotIn("recording_stopped", self.log(sid))
        if os.name == "posix":
            self.assertEqual(rec._file(self.d, sid).stat().st_mode & 0o077, 0)

    def test_off_means_no_recording(self):
        rec.set_config(self.d, {"enabled": False}, "syn-admin")
        sid = self.rd()
        self.sync(sid, status="active", frame_b64=b64(b"one"), no_inputs=True)
        time.sleep(0.1)
        self.assertFalse(rec.has_recording(self.d, sid))
        self.assertFalse(rmm.rd_operator_poll(sid)["recording"])
        self.assertEqual(rmm.rd_get_chat(sid)["messages"], [])

    def test_nothing_is_recorded_before_the_user_agrees(self):
        sid = self.rd(active=False)
        self.assertNotIn(sid, rec._RUNNING)

    def test_the_user_is_told(self):
        said = "This session is recorded."
        self.assertIn(said, desktop.resolve_rd_ui_strings("en", "syn", "syn", True)["consent_body"])
        self.assertNotIn(said, desktop.resolve_rd_ui_strings("en", "syn", "syn")["consent_body"])
        sid = self.rd()
        asked = rmm._RD_SESSIONS[sid]["require_consent"]
        self.assertEqual([m["text"] for m in rmm.rd_get_chat(sid)["messages"]], [] if asked else [said])

    def test_the_picture_cannot_go_past_the_server(self):
        rmm.set_rd_webrtc_config(self.d, {"enabled": True})
        sid = self.rd()
        self.assertTrue(rmm.rd_rtc_poll(self.d, sid, "operator")["disabled"])
        self.assertTrue(rmm.rd_rtc_signal(self.d, sid, "operator", {"kind": "offer", "sdp": "x"})["disabled"])
        self.assertTrue(rmm.rd_operator_input(sid, {"type": "codec", "codec": "h264"})["ok"])
        self.assertEqual([e["codec"] for e in rmm._RD_SESSIONS[sid]["inputs"] if e["type"] == "codec"], ["tiles"])

    def test_playback_in_parts(self):
        folder = self.d / "session_recordings"
        folder.mkdir()
        body, marks = b"", ""
        for t in range(0, 200, 10):
            if t % 30 == 0:
                marks += f"{t} {len(body)}\n"
            body += (b'{"t": %d, "f": "x"}\n' if t % 30 == 0 else b'{"t": %d, "tiles": []}\n') % t
        (folder / "syn.rdrec").write_bytes(body + b'{"t": 200, "f": "cut o')
        (folder / "syn.rdidx").write_text(marks + "end 205\n")
        seen, at = [], 0
        while at is not None:
            part = rec.read_part(self.d, "syn", at)
            self.assertIn("f", part["frames"][0])
            self.assertEqual(part["total"], 205)
            seen += [f["t"] for f in part["frames"]]
            at = part["next"]
        self.assertEqual(seen, list(range(0, 200, 10)))
        self.assertEqual(rec.read_part(self.d, "syn", 100)["frames"][0]["t"], 90)
        for bad in ("../syn", "none", ""):
            self.assertFalse(rec.read_part(self.d, bad)["ok"])

    def test_old_and_too_many_recordings_go(self):
        folder = self.d / "session_recordings"
        folder.mkdir()
        now = time.time()
        for name, days in (("old", 40), ("mid", 20), ("new", 1)):
            for end in (".rdrec", ".rdidx"):
                p = folder / (name + end)
                p.write_bytes(b"x" * 100)
                os.utime(p, (now - days * 86400,) * 2)
        (folder / "terminal.jsonl").write_text("{}")
        self.assertTrue(rec.prune(self.d, now))
        self.assertEqual({p.stem for p in folder.glob("*.rd*")}, {"mid", "new"})
        with mock.patch.object(rec, "get_config", return_value={"enabled": True, "keepDays": 30, "maxGb": 150 / 1024 ** 3}):
            self.assertTrue(rec.prune(self.d, now))
        self.assertEqual({p.name for p in folder.iterdir()}, {"new.rdrec", "new.rdidx", "terminal.jsonl"})
        # A disk that is full for another reason costs no recording.
        with mock.patch.object(rec.shutil, "disk_usage", return_value=mock.Mock(free=0)):
            self.assertFalse(rec.prune(self.d, now))
        self.assertTrue(rec.has_recording(self.d, "new"))

    def test_a_full_disk_stops_the_recording_and_not_the_session(self):
        with mock.patch.object(rec.shutil, "disk_usage", return_value=mock.Mock(free=0)):
            (self.d / "session_recordings").mkdir()
            sid = self.rd()
        self.assertEqual(self.log(sid)["recording_stopped"], "full")
        out = rmm.rd_operator_poll(sid)
        self.assertEqual((out["status"], out["recording"]), ("active", False))

    def test_only_sensible_numbers(self):
        for bad in ({"keepDays": 0.5}, {"keepDays": -1}, {"maxGb": 10001}, {"keepDays": "many"}):
            self.assertEqual(rec.set_config(self.d, {"enabled": True, **bad}, "syn")["error_key"], "rdRecErrNumbers", bad)
        self.assertEqual(rec.get_config(self.d), {"enabled": True, "keepDays": 30, "maxGb": 10})


if __name__ == "__main__":
    unittest.main()
