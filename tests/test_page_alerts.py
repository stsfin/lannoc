"""Page alerts: the list the mobile page and the browser alerts read (critical device offline, gateway address taken, flows)."""
import _paths  # noqa: F401
import unittest
from unittest import mock

import z9_page_alerts as auto
from live_server import LiveServerCase

ROUTER = {"id": "router-1", "label": "Synthetic router", "category": "router", "mac": "02:00:00:00:00:01", "ips": ["192.0.2.1"]}
NAS = {"id": "nas", "label": "Synthetic NAS", "category": "nas", "critical": True, "online": True, "mac": "02:00:00:00:00:02", "ips": ["192.0.2.5"]}
LAMP = {"id": "lamp", "label": "Synthetic lamp", "category": "iot", "online": True, "mac": "02:00:00:00:00:03", "ips": ["192.0.2.6"]}


class PageAlertTests(LiveServerCase):
    def setUp(self) -> None:
        self.addCleanup(self.sm._update_settings_under_lock, lambda cur: cur.pop("v43Push", None))
        self.sm._last_new_macs = []  # a device seen by an earlier test is not new

    def inbox(self) -> list:
        return self.call("GET", "/api/v43/push/config")[1]["inbox"]

    def scan(self, answers: dict) -> None:
        """A real scan of a made-up network: {address: MAC}."""
        with mock.patch.multiple(self.sm, read_linux_arp=lambda net: dict(answers), run_os_discovery_tools=lambda net: {}, get_local_host_entries=lambda net: {},
                                 ping_one=lambda ip: (ip, 1 if ip in answers else None), check_internet_connectivity=lambda: (True, 1)):
            self.sm.run_quick_scan(skip_mac_lookup=True, subnet_override="192.0.2.0/29")

    def test_scan_tells_about_critical_devices_and_a_taken_gateway_address(self) -> None:
        self.save_map({"meta": {"version": 1}, "links": [], "nodes": [dict(ROUTER), dict(NAS), dict(LAMP)]})
        self.scan({"192.0.2.1": "02:00:00:00:00:99"})
        got = {(e["titleKey"], e["params"]["name"]) for e in self.inbox()}
        self.assertEqual(got, {("pageAlertOffline", "Synthetic NAS"), ("pageAlertMac", "Synthetic router")})
        self.assertIn("02:00:00:00:00:99", next(e for e in self.inbox() if e["titleKey"] == "pageAlertMac")["title"])
        self.scan({"192.0.2.1": "02:00:00:00:00:99"})
        self.assertEqual(len(self.inbox()), 2)  # told once

    def test_switched_off_kinds_are_not_told(self) -> None:
        self.assertEqual(self.call("POST", "/api/v43/push/config", {"notifyCriticalOffline": False, "notifyRogueArp": False})[0], 200)
        self.sm._page_alert("critical_offline", "Synthetic NAS")
        self.sm._page_alert("rogue_arp", "Synthetic router", ip="192.0.2.1", mac="02:00:00:00:00:99")
        self.assertEqual(self.inbox(), [])

    def test_the_page_learns_which_alerts_web_push_brings_too(self) -> None:
        pushed = lambda: self.call("GET", "/api/v43/push/config")[1]["alsoPushed"]
        with mock.patch("z9_alert_followup.is_mobile_push_configured", return_value=False):
            self.assertEqual(pushed(), [])
        with mock.patch("z9_alert_followup.is_mobile_push_configured", return_value=True):
            self.assertEqual(pushed(), ["pageAlertOffline"])  # a flow and a taken address are told by the page only

    def test_only_important_devices_with_a_known_mac(self) -> None:
        topo = {"nodes": [ROUTER, NAS, LAMP, {"id": "r2", "category": "router", "ips": ["192.0.2.9"]}]}
        got = [bool(auto.important_device_at(topo, [ip])) for ip in ("192.0.2.1", "192.0.2.5", "192.0.2.6", "192.0.2.9", "192.0.2.7")]
        self.assertEqual(got, [True, True, False, False, False])


if __name__ == "__main__":
    unittest.main()
