"""5.22.1: WebRTC for Remote Desktop is off unless an admin turns it on."""
import _paths  # noqa: F401
import tempfile
import unittest
from pathlib import Path

import lannoc_rmm_agent as ra


class RdWebrtcSettingTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.dd = Path(self._tmp.name)
        self.sid = "rd_test_webrtc_setting"
        with ra._RD_LOCK:
            ra._RD_SESSIONS[self.sid] = {"agent_id": "ag1", "status": "active", "stop": False}

    def tearDown(self):
        with ra._RD_LOCK:
            ra._RD_SESSIONS.pop(self.sid, None)
        self._tmp.cleanup()

    def test_off_by_default_refuses_signaling(self):
        self.assertFalse(ra.get_rd_webrtc_config(self.dd)["enabled"])
        res = ra.rd_rtc_poll(self.dd, self.sid, "operator")
        self.assertFalse(res["ok"])
        self.assertTrue(res.get("disabled"))
        self.assertNotIn("ice_servers", res)
        res = ra.rd_rtc_signal(self.dd, self.sid, "operator", {"kind": "offer", "sdp": "v=0"})
        self.assertFalse(res["ok"])
        with ra._RD_LOCK:
            self.assertNotIn("rtc_offer", ra._RD_SESSIONS[self.sid])

    def test_enabled_allows_signaling(self):
        self.assertTrue(ra.set_rd_webrtc_config(self.dd, {"enabled": True})["enabled"])
        res = ra.rd_rtc_signal(self.dd, self.sid, "operator", {"kind": "offer", "sdp": "v=0"})
        self.assertTrue(res["ok"])
        poll = ra.rd_rtc_poll(self.dd, self.sid, "agent", agent_id="ag1")
        self.assertTrue(poll["ok"])
        self.assertEqual(poll["offer"]["sdp"], "v=0")
        ra.set_rd_webrtc_config(self.dd, {"enabled": False})
        self.assertFalse(ra.rd_rtc_poll(self.dd, self.sid, "operator")["ok"])


if __name__ == "__main__":
    unittest.main()
