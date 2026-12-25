"""Synthetic tests for DNS & C2 Threat-Feed Radar (Abuse.ch Feodo Tracker, URLhaus, MalwareBazaar)."""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

import live_server
import lannoc_threat_radar as tr


class TestThreatRadar(unittest.TestCase):
    def test_feed_parsing_and_endpoint_ioc_matching(self) -> None:
        feodo_sample = "# Feodo Tracker\n198.51.100.77\n203.0.113.55\nnot-an-ip\n"
        urlhaus_sample = "# URLhaus\nhttp://c2-dropper.example/payload.exe\nhttps://198.51.100.88:8443/bot\n"
        bazaar_sample = "# MalwareBazaar\n" + ("a" * 64) + "\nshort\n"

        def fake_opener(req, timeout: float = 12.0) -> str:
            u = req.full_url
            if "feodotracker" in u:
                return feodo_sample
            if "urlhaus" in u:
                return urlhaus_sample
            return bazaar_sample

        with tempfile.TemporaryDirectory() as td:
            dd = Path(td)
            ref = tr.refresh_threat_feeds(dd, opener=fake_opener)
            self.assertTrue(ref["ok"])
            self.assertEqual(ref["feodo_ip_count"], 3)
            self.assertEqual(ref["malware_domain_count"], 1)
            self.assertEqual(ref["malware_hash_count"], 1)

            agents = [
                {
                    "agent_id": "agt_infected",
                    "hostname": "PC-FINANCE-02",
                    "telemetry": {
                        "open_connections": [{"remote_ip": "198.51.100.77"}, {"remote_ip": "1.1.1.1"}],
                        "dns_queries": [{"domain": "c2-dropper.example"}, {"domain": "z9.fi"}],
                        "file_hashes": ["a" * 64],
                    },
                },
                {
                    "agent_id": "agt_clean",
                    "hostname": "PC-CLEAN",
                    "telemetry": {"open_connections": [{"remote_ip": "8.8.8.8"}], "dns_queries": [{"domain": "example.org"}]},
                },
            ]
            alerts = []
            scan = tr.scan_endpoints_against_iocs(dd, agents=agents, alert_fn=lambda k, m, h: alerts.append((k, len(h))))
            self.assertEqual(scan["hit_count"], 3)
            self.assertEqual({h["kind"] for h in scan["hits"]}, {"c2_connection", "malicious_dns", "malware_hash"})
            self.assertEqual({h["host"] for h in scan["hits"]}, {"PC-FINANCE-02"})
            self.assertEqual(alerts, [("threat_radar_hit", 3)])


class TestThreatRadarLive(live_server.LiveServerCase):
    def test_state_and_scan_routes(self) -> None:
        st, d = self.call("GET", "/api/security/threat-radar")
        self.assertEqual(st, 200)
        self.assertTrue(d["ok"])
        st2, d2 = self.call("POST", "/api/security/threat-radar/scan", {})
        self.assertEqual(st2, 200)
        self.assertTrue(d2["ok"])


if __name__ == "__main__":
    unittest.main()
