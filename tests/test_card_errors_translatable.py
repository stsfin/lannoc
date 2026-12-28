"""Refusals and connection errors that the cards show carry a key, so that the page can show them in the user's language."""
import unittest

import _paths  # noqa: F401
from live_server import LiveServerCase


class CardErrorsTest(LiveServerCase):
    def test_empty_forms(self):
        for path in ("/api/v45/cable-book", "/api/v45/watchdogs", "/api/v45/shutdown-seqs", "/api/v45/fw-matrix",
                     "/api/v45/proxy-routes", "/api/v45/proxy-routes/import"):
            with self.subTest(path):
                self.assertEqual(self.call("POST", path, {})[1].get("error_key"), "errFillFields")
        # a name alone is not enough for a sequence
        self.assertEqual(self.call("POST", "/api/v45/shutdown-seqs", {"name": "Night"})[1].get("error_key"), "errFillFields")

    def test_device_that_does_not_answer(self):
        self.call("POST", "/api/v38/fw/config", {"enabled": True, "platform": "openwrt", "host": "127.0.0.1", "port": 9, "https": False})
        fw = self.call("GET", "/api/v38/fw/status")[1]
        self.assertEqual((fw["ok"], fw["enabled"], fw["error_key"]), (False, True, "commonWrFailed"))
        status, res = self.call("POST", "/api/v38/fw/test", {"platform": "vyos", "host": "127.0.0.1", "port": 9})[:2]
        self.assertEqual((status, res["error_key"], res["error_params"]["vendor"]), (502, "commonWrFailed", "vyos"))
        self.call("POST", "/api/v39/status-page/config", {"kumaEnabled": True, "kumaUrl": "http://127.0.0.1:9", "kumaSlug": "home"})
        kuma = self.call("GET", "/api/v39/uptime-kuma")[1]
        self.assertEqual((kuma["ok"], kuma["error_params"]["vendor"]), (False, "Uptime Kuma"))

    def test_route_without_https(self):
        self.call("POST", "/api/v45/proxy-routes", {"hostname": "ha.example", "targetIp": "192.0.2.5", "tls": False})
        self.assertIs(self.call("GET", "/api/v45/proxy-routes")[1]["routes"][0]["tls"], False)


if __name__ == "__main__":
    unittest.main()