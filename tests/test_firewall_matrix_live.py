"""Synthetic tests for reading live firewall rules (OPNsense, pfSense, UniFi, MikroTik) into the Firewall Matrix and comparing with notes."""
from __future__ import annotations

import _paths  # noqa: F401
import json
import unittest
from unittest import mock

import z9_firewall_matrix as fwm
from live_server import LiveServerCase


class FirewallMatrixLiveTests(LiveServerCase):
    def setUp(self) -> None:
        super().setUp()
        (self.d / "v45_fw_matrix.json").unlink(missing_ok=True)
        (self.d / "v45_fw_matrix_live.json").unlink(missing_ok=True)

    def test_parsers_for_all_four_platforms_and_comparison(self):
        # 1. OPNsense
        opn = fwm._read_opnsense_rules(
            {"host": "192.0.2.1", "user": "k", "password": "s", "name": "OPN-Core"},
            fetch_fn=lambda url, **kw: {
                "rows": [
                    {"uuid": "1", "enabled": "1", "action": "block", "source_net": "vlan20", "destination_net": "vlan10", "protocol": "any", "description": "Block IoT to LAN"},
                    {"uuid": "2", "enabled": "0", "action": "pass", "source_net": "vlan30", "destination_net": "vlan10", "description": "Disabled rule"},
                ]
            },
        )
        self.assertEqual(len(opn), 1)
        self.assertEqual((opn[0]["srcVlan"], opn[0]["dstVlan"], opn[0]["action"]), ("VLAN 20", "VLAN 10", "block"))

        # 2. pfSense
        pfs = fwm._read_pfsense_rules(
            {"host": "192.0.2.2", "password": "tok", "name": "pfSense-Edge"},
            fetch_fn=lambda url, **kw: {
                "data": [
                    {"id": 10, "disabled": False, "type": "pass", "interface": "lan", "source": {"network": "vlan10"}, "destination": {"network": "vlan20", "port": "443"}, "protocol": "tcp", "descr": "Admin HTTPS to IoT"},
                ]
            },
        )
        self.assertEqual(len(pfs), 1)
        self.assertEqual((pfs[0]["srcVlan"], pfs[0]["dstVlan"], pfs[0]["action"], pfs[0]["ports"]), ("VLAN 10", "VLAN 20", "limited", "TCP 443"))

        # 3. UniFi
        uni = fwm._parse_unifi_rules(
            [{"_id": "n1", "name": "Guest", "vlan": "30"}, {"_id": "n2", "name": "Corp", "vlan": "10"}],
            [{"_id": "r1", "enabled": True, "action": "accept", "src_networkconf_id": "n1", "dst_networkconf_id": "n2", "name": "Accidental Guest to Corp"}],
            "UDM-Pro",
        )
        self.assertEqual(len(uni), 1)
        self.assertEqual((uni[0]["srcVlan"], uni[0]["dstVlan"], uni[0]["action"]), ("VLAN 30", "VLAN 10", "allow"))

        # 4. MikroTik RouterOS (REST)
        ros = fwm._read_routeros_rules(
            {"host": "192.0.2.4", "user": "admin", "password": "pw", "name": "RB5009", "mode": "rest"},
            fetch_fn=lambda url, **kw: [
                {".id": "*1", "chain": "forward", "action": "drop", "in-interface": "vlan40", "out-interface": "vlan10", "comment": "Isolate Cameras"},
                {".id": "*2", "chain": "input", "action": "accept", "in-interface": "vlan10"},  # input chain ignored
            ],
        )
        self.assertEqual(len(ros), 1)
        self.assertEqual((ros[0]["srcVlan"], ros[0]["dstVlan"], ros[0]["action"]), ("VLAN 40", "VLAN 10", "block"))

        # Compare notes vs live
        manual = [
            {"srcVlan": "VLAN 20", "dstVlan": "VLAN 10", "action": "block"},   # match
            {"srcVlan": "VLAN 30", "dstVlan": "VLAN 10", "action": "block"},   # mismatch (UniFi says allow!)
            {"srcVlan": "VLAN 50", "dstVlan": "VLAN 10", "action": "limited"}, # missing on firewall
        ]
        comp = fwm.compare_fw_matrix(manual, opn + pfs + uni + ros)
        self.assertEqual(comp["summary"]["matches"], 1)
        self.assertEqual(comp["summary"]["mismatches"], 1)
        self.assertEqual(comp["mismatches"][0]["liveAction"], "allow")
        self.assertEqual(comp["summary"]["missingLive"], 1)
        self.assertEqual(comp["summary"]["undocumentedLive"], 2)  # pfSense + MikroTik rules

    def test_sync_route_with_no_devices_and_with_mocked_opnsense(self):
        # Save a manual note via HTTP
        st, raw, _ = self.raw("POST", "/api/v45/fw-matrix", {"srcVlan": "VLAN 20", "dstVlan": "VLAN 10", "action": "block"})
        self.assertEqual(st, 200, raw)

        # With no firewalls configured, sync returns 400 with error_key
        st, raw, _ = self.raw("POST", "/api/v45/fw-matrix/sync", {})
        self.assertEqual(st, 400, raw)
        self.assertEqual(json.loads(raw).get("error_key"), "fwMatrixNoDevices")

        # Sync with a configured OPNsense device in settings
        settings = {
            "routerFirewall": {
                "enabled": True,
                "platform": "opnsense",
                "host": "192.0.2.10",
                "port": 443,
                "https": True,
                "username": "key",
                "secret": "sec",
            }
        }
        with mock.patch.object(fwm, "_req_settings", return_value=settings), mock.patch.object(
            fwm,
            "_http_json",
            return_value={"rows": [{"uuid": "u1", "enabled": "1", "action": "pass", "source_net": "vlan20", "destination_net": "vlan10"}]},
        ):
            st, raw, _ = self.raw("POST", "/api/v45/fw-matrix/sync", {})
        self.assertEqual(st, 200, raw)
        res = json.loads(raw)
        self.assertTrue(res["ok"])
        self.assertEqual(res["comparison"]["summary"]["mismatches"], 1)
        self.assertEqual(res["liveSources"][0]["type"], "opnsense")

        # Subsequent GET returns persisted liveRules + comparison
        st, raw, _ = self.raw("GET", "/api/v45/fw-matrix")
        self.assertEqual(st, 200, raw)
        res2 = json.loads(raw)
        self.assertEqual(len(res2["liveRules"]), 1)
        self.assertEqual(res2["comparison"]["summary"]["mismatches"], 1)

        # A firewall that does not answer keeps the rules of the last read: no answer does not mean no rules
        with mock.patch.object(fwm, "_req_settings", return_value=settings), mock.patch.object(fwm, "_http_json", side_effect=OSError("no answer")):
            self.raw("POST", "/api/v45/fw-matrix/sync", {})
        res3 = json.loads(self.raw("GET", "/api/v45/fw-matrix")[1])
        self.assertEqual((res3["liveRules"], res3["liveSources"][0]["ok"]), (res2["liveRules"], False))


if __name__ == "__main__":
    unittest.main()
