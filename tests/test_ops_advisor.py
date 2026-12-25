"""Advisor, subnet planner, power simulation, split DNS and self-healing."""
from __future__ import annotations

import _paths  # noqa: F401
import time
import unittest
from unittest import mock

import lannoc_health_advisor
import lannoc_power_outage
import lannoc_split_dns
from live_server import LiveServerCase


class AdvisorTests(unittest.TestCase):
    def test_login_and_unchecked_devices(self) -> None:
        def titles(saved, topo):
            return " | ".join(f["title"] for f in lannoc_health_advisor.build_health_advisor(saved, topo)["findings"])
        self.assertNotIn("Login", titles({"businessMode": {"enabled": True}}, {"nodes": []}))
        self.assertIn("Login", titles({"businessMode": {"enabled": True}, "security": {"requireLogin": False}}, {"nodes": []}))
        self.assertNotIn("offline", titles({}, {"nodes": [{"id": "a", "label": "A", "critical": True}]}).lower())
        self.assertIn("offline", titles({}, {"nodes": [{"id": "a", "label": "A", "critical": True, "online": False}]}).lower())

    def test_power(self) -> None:
        topo = {"nodes": [{"id": "nas", "label": "NAS", "category": "nas", "ups": "u"}, {"id": "tv", "label": "TV"}]}
        r = lannoc_power_outage.simulate_power_outage(topo, [{"slots": [{"nodeId": "nas", "watts": 100}]}], battery_wh="600")
        by = {x["id"]: x for x in r["protected"] + r["unprotected"]}
        self.assertEqual((by["nas"]["watts"], by["nas"]["estimated"], by["tv"]["estimated"], r["batteryWh"]), (100, False, True, 600))
        with self.assertRaises(ValueError):
            lannoc_power_outage.simulate_power_outage(topo, [], battery_wh="nan")

    def test_split_dns(self) -> None:
        def check(local, public):
            def ask(name, resolver, *a, **k):
                if isinstance(public, Exception):
                    raise public
                return public
            infos = [(2, 1, 6, "", (ip, 0)) for ip in local]
            with mock.patch.object(lannoc_split_dns.socket, "getaddrinfo", return_value=infos), mock.patch.object(lannoc_split_dns, "_udp_dns_a_query", side_effect=ask):
                r = lannoc_split_dns.run_split_dns_check("host.example.test")
            return r["splitDns"], r["sinkholed"]
        self.assertEqual(check(["192.168.1.5"], []), (True, False), "a name only the local DNS knows")
        self.assertEqual(check(["192.168.1.5"], ["8.8.4.4"]), (True, False))
        self.assertEqual(check(["1.0.0.1"], ["8.8.4.4"]), (False, False), "large sites answer everyone differently")
        self.assertEqual(check(["192.168.1.5"], OSError("no answer")), (False, False), "nothing to compare with")
        self.assertEqual(check(["0.0.0.0"], ["8.8.4.4"]), (False, True))


class OpsRouteTests(LiveServerCase):
    def test_huge_subnet_is_quick(self) -> None:
        t0 = time.monotonic()
        st, r = self.call("POST", "/api/v40/cidr/plan", {"supernet": "10.0.0.0/8", "newPrefix": 8})
        self.assertLess(time.monotonic() - t0, 2)
        s = r["subnets"][0]
        self.assertEqual((st, s["usable"], s["gateway"], s["dhcpRange"].split()[-1]), (200, 16777214, "10.0.0.1", "10.255.255.254"), s)
        small = self.call("POST", "/api/v40/cidr/plan", {"supernet": "192.0.2.0/29", "newPrefix": 30})[1]["subnets"]
        self.assertEqual([x["usable"] for x in small], [2, 2])

    def test_self_heal_says_when_it_failed(self) -> None:
        self.save_map({"nodes": [{"id": "cam", "label": "Cam", "ip": "192.0.2.9"}], "links": [], "meta": {}})
        rules = self.call("POST", "/api/v40/self-heal", {"target": "Cam", "offlineMin": 2, "action": "docker_restart", "actionTarget": "web"})[1]["rules"]
        with mock.patch("lannoc_docker_actions.run_docker_quick_action", return_value={"ok": False, "error": "no such container"}), \
                mock.patch("lannoc_docker_actions.run_docker_quick_action", return_value={"ok": False, "error": "no such container"}, create=True):
            st, r = self.call("POST", "/api/v40/self-heal/run", {"id": rules[-1]["id"]})
        self.assertEqual((st, r["ok"], r["message"]), (200, False, "Docker container 'web' was not restarted: no such container"))
        self.assertTrue(next(x for x in r["rules"] if x["id"] == rules[-1]["id"])["lastRun"])

    def test_audio_events_and_masked_routing(self) -> None:
        self.save_map({"nodes": [{"id": "nas", "label": "NAS", "critical": True}], "links": [], "meta": {}})
        self.sm._history.add_event("offline", "nas", "NAS")
        import lannoc_flow_engine
        lannoc_flow_engine._FLOW_SOUNDS.clear()  # kept for the whole process, so other tests may have left some
        st, r = self.call("GET", "/api/v49/audio/events")
        self.assertEqual((st, r["events"][0]["label"], r["events"][0]["kind"]), (200, "NAS", "offline"))
        self.assertEqual(self.call("GET", "/api/v49/audio/events", token=False)[0], 401)
        self.call("POST", "/api/v38/alerts/routing", {"enabled": False, "url": "https://hooks.example.test/a/b/secretpart"})
        self.assertNotIn(b"secretpart", self.raw("GET", "/api/v38/alerts/routing")[1])


if __name__ == "__main__":
    unittest.main()
