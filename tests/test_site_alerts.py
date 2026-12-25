"""The remote site agent and the Alert Routing channel."""
from __future__ import annotations

import _paths  # noqa: F401
import time
import unittest
from unittest import mock

import lannoc_alert_routing
import lannoc_site_agents
from http_recorder import Recorder

LOCAL, OTHER = "02:00:00:00:00:01", "02:00:00:00:00:02"


class SiteAgentTests(unittest.TestCase):
    def test_values_from_the_request_stay_text(self) -> None:
        for bad in ('x"\nimport os\nHACKED = 1\n#', '"""\nHACKED = 1\n"""', "a\\", "{HACKED}", 'x" + str(1/0) + "'):
            ns: dict = {"__name__": "agent"}
            exec(compile(lannoc_site_agents.generate_agent_script("https://z9.test/" + bad, bad), "agent", "exec"), ns)
            self.assertNotIn("HACKED", ns)
            self.assertEqual((ns["SITE"], ns["SERVER"]), (bad, "https://z9.test/" + bad))

    def test_certificate_is_checked_unless_turned_off(self) -> None:
        text = lannoc_site_agents.generate_agent_script("https://z9.test", "Cabin")
        self.assertIn("if INSECURE:\n        ctx.check_hostname = False", text)

    def test_the_agent_reports_itself_and_its_neighbours(self) -> None:
        ns: dict = {"__name__": "agent"}
        exec(compile(lannoc_site_agents.generate_agent_script("https://z9.test", "Cabin"), "agent", "exec"), ns)
        out = {"neigh": f"192.168.1.10 dev eth0 lladdr {OTHER.lower()} REACHABLE\n192.168.1.11 dev eth0 FAILED\n",
               "route": "192.0.2.1 via 192.168.1.1 dev eth0 src 192.168.1.5 uid 0\n    cache\n"}
        with mock.patch.object(ns["subprocess"], "check_output", side_effect=lambda cmd, **k: out[cmd[1]]), \
                mock.patch("builtins.open", mock.mock_open(read_data=LOCAL + "\n")) as opened:
            hosts = ns["own_host"]() + ns["read_arp"]()
        self.assertEqual([(h["ip"], h["mac"]) for h in hosts], [("192.168.1.5", LOCAL), ("192.168.1.10", OTHER)])
        self.assertEqual(opened.call_args[0][0], "/sys/class/net/eth0/address")
        with mock.patch.object(ns["subprocess"], "check_output", side_effect=OSError("no ip command")):
            self.assertEqual(ns["own_host"](), [])

    def test_same_address_at_another_site_is_another_device(self) -> None:
        topo = {"nodes": [{"id": "nas", "label": "NAS", "ip": "192.168.1.10", "mac": LOCAL, "online": False}]}
        body = {"site": "Cabin", "hosts": [{"ip": "192.168.1.10", "mac": OTHER}]}
        res = lannoc_site_agents.ingest_agent_report(body, topo)
        nas, far = topo["nodes"]
        self.assertEqual((res["added"], nas["online"], far["online"], lannoc_site_agents.seen_by_agent(far), lannoc_site_agents.seen_by_agent(nas)), (1, False, True, True, False))
        self.assertEqual((lannoc_site_agents.ingest_agent_report(body, topo)["added"], len(topo["nodes"])), (0, 2))
        # by MAC it is the same device, whatever its address
        lannoc_site_agents.ingest_agent_report({"site": "Cabin", "hosts": [{"ip": "192.168.1.99", "mac": LOCAL.lower()}]}, topo)
        self.assertEqual((len(topo["nodes"]), nas["online"]), (2, True))

    def test_large_site_and_devices_that_went_away(self) -> None:
        topo: dict = {"nodes": []}
        hosts = [{"ip": f"10.9.{i // 200}.{i % 200 + 1}", "mac": f"02:00:00:00:{i // 256:02x}:{i % 256:02x}"} for i in range(300)]
        self.assertEqual(lannoc_site_agents.ingest_agent_report({"site": "Big", "hosts": hosts}, topo)["added"], 300)
        self.assertEqual(lannoc_site_agents.ingest_agent_report({"site": "Other", "hosts": []}, topo)["offline"], 0)
        self.assertEqual(lannoc_site_agents.ingest_agent_report({"site": "Big", "hosts": hosts[:299]}, topo)["offline"], 1)
        self.assertEqual([n["ip"] for n in topo["nodes"] if not n["online"]], [hosts[299]["ip"]])
        topo["nodes"][0]["agentSeen"] = time.time() - 400
        self.assertFalse(lannoc_site_agents.seen_by_agent(topo["nodes"][0]))


class AlertRoutingTests(unittest.TestCase):
    def test_address_is_hidden_and_kept(self) -> None:
        saved: dict = {}
        url = "https://hooks.example.test/services/T000/B000/secretpart"
        pub = lannoc_alert_routing.save_alert_routing_config(saved, {"enabled": True, "url": url, "token": "tok"})
        self.assertNotIn("secretpart", str(pub))
        lannoc_alert_routing.save_alert_routing_config(saved, {"enabled": True, "url": pub["url"], "preset": "teams"})
        kept = lannoc_alert_routing.get_alert_routing_config(saved, mask_secret=False)
        self.assertEqual((kept["url"], kept["preset"], kept["token"]), (url, "teams", "tok"))
        self.assertEqual(lannoc_alert_routing.save_alert_routing_config(saved, {"url": ""})["url"], "")

    def test_ntfy_title_with_other_letters(self) -> None:
        rec = Recorder()
        self.addCleanup(rec.close)
        saved = {"v38Alerts": {}}
        lannoc_alert_routing.save_alert_routing_config(saved, {"enabled": True, "preset": "ntfy", "url": rec.url + "/topic"})
        self.assertTrue(lannoc_alert_routing.send_routed_alert(saved, "Yhteys → poikki\r\nX-Evil: 1", "Hälytys")["ok"])
        _, path, body, headers = rec.calls[0]
        self.assertEqual((path, body, "X-Evil" in headers), ("/topic", "Hälytys", False))
        from email.header import decode_header
        raw, enc = decode_header(headers["Title"])[0]
        self.assertEqual(raw.decode(enc), "Yhteys → poikki X-Evil: 1")


if __name__ == "__main__":
    unittest.main()
