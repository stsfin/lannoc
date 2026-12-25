"""TrueNAS SCALE apps list (Stats card), from a synthetic app.query answer."""
import _paths  # noqa: F401
import unittest
from unittest import mock

import lannoc_truenas_apps
import lannoc_truenas_client

APP_QUERY = [
    {"name": "nextcloud", "state": "RUNNING", "human_version": "31.0.4_2.1.12",
     "portals": {"Web UI": "http://192.168.50.50:30027/"},
     "active_workloads": {"used_ports": [
         {"container_port": 80, "protocol": "tcp", "host_ports": [{"host_port": 30027, "host_ip": "0.0.0.0"},
                                                                  {"host_port": 30027, "host_ip": "::"}]},
         {"container_port": 443, "protocol": "tcp", "host_ports": [{"host_port": 30028, "host_ip": "0.0.0.0"}]}]}},
    {"name": "jellyfin", "state": "STOPPED", "version": "10.10.7"},
]


class TrueNasAppsTests(unittest.TestCase):
    def test_apps_and_ports_from_app_query(self):
        with mock.patch.object(lannoc_truenas_client, "_truenas_ws_call", return_value=APP_QUERY, create=True):
            res = lannoc_truenas_apps.fetch_truenas_apps("192.168.50.50", "synthetic-key")
        self.assertTrue(res["ok"])
        self.assertEqual((res["total"], res["running"]), (2, 1))
        nc = res["apps"][0]
        # IPv4 and IPv6 bindings of one port give one entry
        self.assertEqual(nc["ports"], ["30027->80/tcp", "30028->443/tcp"])
        self.assertEqual(nc["portals"], ["http://192.168.50.50:30027/"])
        self.assertEqual(nc["version"], "31.0.4_2.1.12")
        self.assertEqual((res["apps"][1]["running"], res["apps"][1]["ports"]), (False, []))


if __name__ == "__main__":
    unittest.main()
