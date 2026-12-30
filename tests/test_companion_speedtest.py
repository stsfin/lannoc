"""The speed test that a paired phone asks this server for (nothing is measured for real)."""
import _paths  # noqa: F401
import unittest
from unittest import mock

import z9_android_companion as ac
import z9_wan_speedtest as wan
from live_server import LiveServerCase

PATH = "/api/v64/android-companion/speedtest"
LINE = {"ok": True, "down_mbps": 512.4, "up_mbps": 98.1, "idle_ms": 7.5, "loaded_ms": 20.0, "bloat_ms": 12.5}


class CompanionSpeedtestTests(LiveServerCase):
    def tearDown(self) -> None:
        for d in ac.list_devices(self.d):
            ac.revoke_device(self.d, d["id"])

    def ask(self, token="", line=LINE, **kw):
        token = token or ac.complete_pairing(self.d, {}, ac.start_pairing(self.d, {}, actor="admin", base_url=self.base, **kw)["code"], "Phone")["token"]
        with mock.patch.object(wan, "measure_line", return_value=line) as measured:
            st, res = self.call("POST", PATH, {}, token=False, headers={"Authorization": f"Bearer {token}"})
        return st, res, measured.call_count

    def test_the_server_measures_and_keeps_the_result(self) -> None:
        st, res, _ = self.ask()
        self.assertEqual((st, res), (200, {"ok": True, "source": "z9", "downMbps": 512.4, "upMbps": 98.1, "latencyMs": 7.5}))
        newest = wan.get_status(self.d)["history"][0]
        self.assertEqual((newest["down_mbps"], newest["source"]), (512.4, "companion"))

    def test_the_phone_is_told_why_it_failed(self) -> None:
        st, res, _ = self.ask(line={"ok": False, "error": "offline"})
        self.assertEqual((st, res["ok"], res["error"]), (200, False, "offline"))
        with wan._ONE_TEST:
            st, res, count = self.ask()
        self.assertEqual((st, res["error_key"], count), (200, "speedErrBusy", 0))

    def test_who_may_not(self) -> None:
        st, _, count = self.ask(token="z9m_wrong")
        self.assertEqual((st, count), (401, 0))
        with mock.patch.object(ac, "_still_allowed", return_value=True):
            st, _, count = self.ask(sign_in_only=True)
        self.assertEqual((st, count), (403, 0))


if __name__ == "__main__":
    unittest.main()
