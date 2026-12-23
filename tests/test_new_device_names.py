"""The scan asks for the names of unknown devices all at once: one that has no name takes seconds to say so."""
import threading
import time
import unittest
from unittest import mock

import _paths  # noqa: F401
import serve_map


class NewDeviceNameTests(unittest.TestCase):
    def setUp(self):
        serve_map._name_answers.clear()
        self.addCleanup(serve_map._name_answers.clear)

    def test_asked_together_and_once(self):
        asked = []

        def slow(ip):
            asked.append(ip)
            time.sleep(0.2)
            return "syn-nas" if ip == "192.0.2.7" else ""

        items = [{"ips": [f"192.0.2.{i}"], "hostname": ""} for i in range(1, 41)] + [{"ips": ["192.0.2.90"], "hostname": "from-router"}, {"ips": []}]
        with mock.patch.object(serve_map, "resolve_hostname", slow):
            t = time.monotonic()
            serve_map.name_new_devices(items)
            self.assertLess(time.monotonic() - t, 3, "one by one this takes 8 s")
            again = [{"ips": ["192.0.2.7"], "hostname": ""}, {"ips": ["192.0.2.8"], "hostname": ""}]
            serve_map.name_new_devices(again)
        self.assertEqual([i["hostname"] for i in items if i.get("hostname")], ["syn-nas", "from-router"])
        self.assertEqual([i["hostname"] for i in again], ["syn-nas", ""])
        self.assertEqual(len(asked), 40, "neither the named one nor anybody twice")

    def test_a_late_answer_comes_with_the_next_scan(self):
        go = threading.Event()
        self.addCleanup(go.set)
        with mock.patch.object(serve_map, "resolve_hostname", lambda ip: go.wait(5) and "late"):
            item = {"ips": ["192.0.2.9"], "hostname": ""}
            serve_map.name_new_devices([item], 0.05)
            self.assertEqual(item["hostname"], "", "the scan does not wait for it")
            go.set()
            serve_map.name_new_devices([item], 5)
        self.assertEqual(item["hostname"], "late")


if __name__ == "__main__":
    unittest.main()
