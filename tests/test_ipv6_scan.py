"""IPv6 in a scan, with the output of Linux, macOS and Windows (made-up devices)."""
import unittest
from unittest import mock

import _paths  # noqa: F401
import z9_ipv6_scan as v6

NOW = "2026-12-28T12:00:00+02:00"
LINUX = """2001:db8:1::10 dev eth0 lladdr 02:00:00:00:00:0a REACHABLE
fe80::1 dev eth0 lladdr 02:00:00:00:00:01 router STALE
2001:db8:1::99 dev eth0  FAILED
2001:db8:1::98 dev eth0 INCOMPLETE
"""
MACOS = """Neighbor                        Linklayer Address  Netif Expire    St Flgs Prbs
2001:db8:1::10                  2:0:0:0:0:a          en0 23h59m58s S
fe80::1%en0                     2:0:0:0:0:1          en0 5s        R  R
2001:db8:1::99                  (incomplete)         en0 expired   N
"""
WINDOWS = """Rajapinta 12: Ethernet

Internet-osoite                               Fyysinen osoite    Tyyppi
--------------------------------------------  -----------------  -----------
2001:db8:1::10                                02-00-00-00-00-0a  Vanhentunut
2001:db8:1::99                                00-00-00-00-00-00  Tavoittamaton
ff02::1                                       33-33-00-00-00-01  Pysyva
"""


class NeighbourTests(unittest.TestCase):
    def test_every_system_gives_the_same_list(self):
        for name, text in (("linux", LINUX), ("macos", MACOS), ("windows, in Finnish", WINDOWS)):
            with self.subTest(name):
                self.assertEqual(v6.parse_neighbours(text), {"2001:db8:1::10": "02:00:00:00:00:0A"})

    def test_own_addresses(self):
        linux = ("1: lo    inet6 ::1/128 scope host\n2: eth0    inet6 2001:db8:1::2/64 scope global\n2: eth0    inet6 fe80::2/64 scope link\n"
                 "7: veth1@if6    inet6 fd00::7/64 scope global\n")
        with mock.patch.object(v6, "_run", return_value=linux):
            self.assertEqual(v6.own_addresses("linux"), [("2001:db8:1::2", "eth0"), ("fd00::7", "veth1")])
        macos = "lo0: flags=8049<UP>\n\tinet6 ::1 prefixlen 128\nen0: flags=8863<UP>\n\tinet6 fe80::2%en0 prefixlen 64\n\tinet6 2001:db8:1::2 prefixlen 64 autoconf\n"
        with mock.patch.object(v6, "_run", return_value=macos):
            self.assertEqual(v6.own_addresses("darwin"), [("2001:db8:1::2", "en0")])

    def test_windows_calls_everybody_too(self):
        # in Finnish, the first adapter has no IPv6 of its own network, and the gateway is no address of this computer
        text = ("Windowsin IP-asetukset\r\n\r\n\r\nEthernet-sovitin Ethernet:\r\n\r\n   IPv6-osoite. . . . : 2001:db8:1::2\r\n"
                "   Linkkikohtainen IPv6-osoite . . . . : fe80::2%7\r\n   IPv4-osoite . . . . : 192.0.2.2\r\n   Oletusyhdyskäytävä . . . : fe80::1%7\r\n"
                "                                 192.0.2.1\r\n\r\nEthernet-sovitin vEthernet:\r\n\r\n   Linkkikohtainen IPv6-osoite . . . . : fe80::3%18\r\n")
        with mock.patch.object(v6, "_run", return_value=text) as run:
            self.assertEqual(v6.own_addresses("win32"), [("2001:db8:1::2", "7")])
            v6.call_everybody("win32")
        self.assertEqual(run.call_args.args[0], ["ping", "-6", "-n", "2", "-w", "1000", "-S", "2001:db8:1::2", "ff02::1%7"])

    def test_the_switch(self):
        self.assertTrue(v6.is_on({"uiPreferences": {"ipv6Enabled": True}}))
        for off in ({}, {"uiPreferences": None}, {"uiPreferences": {"ipv6Enabled": False}}):
            self.assertFalse(v6.is_on(off))
        topo = {"nodes": [{"id": "a", "ipv6": ["2001:db8::1"], "ipv6Found": ["2001:db8::2"], "ipv6SeenAt": NOW}]}
        v6.forget(topo)
        self.assertEqual(topo["nodes"], [{"id": "a", "ipv6": ["2001:db8::1"]}])


class ScanTests(unittest.TestCase):
    def scan(self, nodes, table, answers, new=None):
        with mock.patch.object(v6, "call_everybody"), mock.patch.object(v6, "neighbours", return_value=table), \
                mock.patch.object(v6, "icmp_ms", side_effect=lambda ip, _t: answers.get(ip)):
            return v6.sync_on_scan({"nodes": nodes}, NOW, [] if new is None else new, lambda mac: ("Example Oy", None))

    def test_a_new_address_is_found_by_the_mac(self):
        a = {"id": "a", "mac": "02:00:00:00:00:0A", "ips": ["192.0.2.10"], "pingMs": 7}
        self.assertEqual(self.scan([a], {"2001:db8:1::10": "02:00:00:00:00:0A"}, {"2001:db8:1::10": 2.4}), {"a"})
        self.assertEqual((a["ipv6Found"], a["ips"], a["pingMs"], a["lastSeen"]), (["2001:db8:1::10"], ["192.0.2.10"], 7, NOW))
        self.assertNotIn("ipv6", a, "the field for typing is the user's")

    def test_a_typed_address_is_pinged_and_not_listed_twice(self):
        a = {"id": "a", "ipv6": ["2001:DB8:1:0::10"]}
        self.assertEqual(self.scan([a], {}, {"2001:db8:1::10": 2.6}), {"a"})
        self.assertEqual((a.get("ipv6Found"), a["pingMs"], a["ipv6SeenAt"]), (None, 3, NOW))

    def test_a_stale_entry_is_no_proof(self):
        a = {"id": "a", "mac": "02:00:00:00:00:0A", "ipv6Found": ["2001:db8:1::10"]}
        self.assertEqual(self.scan([a], {"2001:db8:1::10": "02:00:00:00:00:0A"}, {}), set())
        self.assertEqual(a["ipv6Found"], ["2001:db8:1::10"])
        self.assertNotIn("ipv6SeenAt", a)

    def test_old_addresses_go_away(self):
        a = {"id": "a", "mac": "02:00:00:00:00:0A", "ipv6Found": ["2001:db8:1::10"]}
        self.scan([a], {"2001:db8:1::11": "02:00:00:00:00:0A"}, {"2001:db8:1::11": 1.0})
        self.assertEqual(a["ipv6Found"], ["2001:db8:1::11"])

    def test_a_device_without_ipv4_is_reported_as_new(self):
        a = {"id": "a", "mac": "02:00:00:00:00:0A"}
        table = {"2001:db8:1::10": "02:00:00:00:00:0A", "2001:db8:1::20": "00:00:5E:00:53:20", "2001:db8:1::21": "00:00:5E:00:53:20",
                 "2001:db8:1::30": "00:00:5E:00:53:30", "2001:db8:1::40": "00:00:5E:00:53:40"}
        new = [{"mac": "00:00:5E:00:53:30", "ips": ["192.0.2.30"]}]
        self.scan([a], table, {"2001:db8:1::10": 1.0, "2001:db8:1::20": 5.0, "2001:db8:1::30": 2.0}, new)
        self.assertEqual(new, [{"mac": "00:00:5E:00:53:30", "ips": ["192.0.2.30"], "ipv6": ["2001:db8:1::30"]},
                               {"mac": "00:00:5E:00:53:20", "ips": [], "vendor": "Example Oy", "randomized": False, "hostname": "", "pingMs": 5,
                                "seenAt": NOW, "ipv6": ["2001:db8:1::20"]}], "one that didn't answer is not reported")

    def test_a_device_of_the_map_without_a_mac_is_not_new(self):
        new = []
        self.scan([{"id": "a", "ipv6": ["2001:db8:1::20"]}], {"2001:db8:1::20": "00:00:5E:00:53:20"}, {"2001:db8:1::20": 5.0}, new)
        self.assertEqual(new, [])


if __name__ == "__main__":
    unittest.main()
