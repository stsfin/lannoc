"""Connections to addresses on the malware lists, with made-up lists and made-up flows."""
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import live_server
import lannoc_common
import lannoc_netflow
import lannoc_threat_radar as tr

ON = {"externalLookups": {"threatFeed": True}}
FEODO = "# Feodo\n9.9.9.77\n192.168.1.1\nnot-an-ip\n"
URLHAUS = "# URLhaus\nhttps://9.9.9.88:8443/bot\nhttp://dropper.example/x\nhttp://[broken\n"


def opener(req):
    return FEODO if "feodotracker" in req.full_url else URLHAUS


class RadarTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.d = Path(tmp.name)
        for p in (mock.patch.dict(lannoc_netflow._conversations, clear=True), mock.patch.dict(lannoc_netflow._ip_samples, clear=True),
                  mock.patch.object(tr, "_next_check", 0.0), mock.patch.object(tr, "_next_refresh", 0.0)):
            p.start()
            self.addCleanup(p.stop)

    def test_off_until_turned_on(self):
        with self.assertRaises(lannoc_common.KeyedError) as no:
            tr.refresh_threat_feeds(self.d, {}, opener=lambda r: self.fail("asked abuse.ch"))
        self.assertEqual(no.exception.key, "extLkDisabled")

    def test_only_addresses_on_the_internet(self):
        tr.refresh_threat_feeds(self.d, ON, opener=opener)
        self.assertEqual(tr._load(self.d)["lists"], {"Feodo Tracker": ["9.9.9.77"], "URLhaus": ["9.9.9.88"]})

    def test_a_list_that_fails_keeps_what_it_had(self):
        tr.refresh_threat_feeds(self.d, ON, opener=opener)

        def down(req):
            raise OSError("no route")
        res = tr.refresh_threat_feeds(self.d, ON, opener=down)
        self.assertEqual((res["address_count"], len(res["errors"])), (2, 2))

    def test_a_flow_to_a_listed_address_raises_an_alert(self):
        lannoc_netflow.record_flow("192.0.2.20", "9.9.9.77", 443, 6, 5000)
        lannoc_netflow.record_flow("9.9.9.88", "192.0.2.21", 50000, 6, 100)
        lannoc_netflow.record_flow("192.0.2.20", "1.1.1.1", 443, 6, 100)
        topo = {"nodes": [{"id": "pc", "label": "Finance PC", "ips": ["192.0.2.20"]}]}
        told = []
        with mock.patch.object(lannoc_netflow, "status", lambda: {"running": True}), \
                mock.patch.object(tr, "_fetch_text", lambda url, opener_=None: FEODO if "feodo" in url else URLHAUS):
            tr.maybe_check(self.d, {}, lambda: topo, lambda *a: told.append(a))
            self.assertEqual(told, [], "the switch is off")
            tr.maybe_check(self.d, ON, lambda: topo, lambda *a: told.append(a))
        self.assertEqual({(k, name) for k, _, name, _ in told}, {("known_bad_address", "Finance PC"), ("known_bad_address", "192.0.2.21")})
        self.assertEqual(tr.get_threat_radar_state(self.d)["hit_count"], 2)


class LiveTests(live_server.LiveServerCase):
    def test_routes(self):
        self.assertEqual(self.call("GET", "/api/security/threat-radar")[1]["hit_count"], 0)
        self.assertEqual(self.call("POST", "/api/security/threat-radar/scan", {})[0], 200)
        st, res = self.call("POST", "/api/security/threat-radar/refresh", {})
        self.assertEqual((st, res["error_key"]), (400, "extLkDisabled"))
        self.assertIn(self.call("GET", "/api/security/threat-radar", token=False)[0], (401, 403))


if __name__ == "__main__":
    unittest.main()
