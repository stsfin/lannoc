"""Blocklist audit, DHCP / ARP guard, SNMP trap listener and VLAN / unused port audit (/api/v59/*), against made-up DNS
answers and a made-up map. The trap listener gets real packets, sent from this computer to itself."""
from __future__ import annotations

import json
import socket
import time
import unittest
from unittest import mock

from live_server import LiveServerCase

V = "/api/v59/"


def free_udp_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def ber(tag: int, body: bytes) -> bytes:
    return bytes([tag, len(body)]) + body


def trap_packet(oid_tail: int = 3) -> bytes:
    """An SNMPv2c trap: sysUpTime and snmpTrapOID 1.3.6.1.6.3.1.1.5.<oid_tail>."""
    up = ber(0x30, ber(0x06, bytes([0x2B, 6, 1, 2, 1, 1, 3, 0])) + ber(0x43, b"\x01"))
    oid = ber(0x30, ber(0x06, bytes([0x2B, 6, 1, 6, 3, 1, 1, 4, 1, 0])) + ber(0x06, bytes([0x2B, 6, 1, 6, 3, 1, 1, 5, oid_tail])))
    pdu = ber(0xA7, ber(0x02, b"\x01") + ber(0x02, b"\x00") + ber(0x02, b"\x00") + ber(0x30, up + oid))
    return ber(0x30, ber(0x02, b"\x01") + ber(0x04, b"synthetic") + pdu)


class NetSensorTests(LiveServerCase):
    def setUp(self) -> None:
        for f in self.d.glob("*.json"):
            if f.name.startswith(("dnsbl_", "dhcp_arp", "snmp_traps", "switch_port")):
                f.unlink()

    # --- blocklists ---------------------------------------------------------------------------------------------

    def run_audit(self, answers: dict[str, object], path: str = V + "dnsbl-audit/run") -> dict:
        """answers: blocklist zone -> address or exception; every other blocklist says "not listed"."""
        def lookup(name: str) -> str:
            for zone, ans in answers.items():
                if name.endswith(zone):
                    if isinstance(ans, Exception):
                        raise ans
                    return str(ans)
            raise socket.gaierror(socket.EAI_NONAME, "synthetic: no such name")
        with mock.patch.object(socket, "gethostbyname", lookup):
            st, res = self.call("POST", path, {"public_ip": "192.0.2.10", "asn_info": "AS64500"})
        self.assertEqual(st, 200, res)
        return res

    def test_listed_and_clean(self) -> None:
        r = self.run_audit({"zen.spamhaus.org": "127.0.0.2"})["results"][0]
        self.assertEqual((r["listed"], r["listed_zones"]), (True, ["zen.spamhaus.org"]))
        r = self.run_audit({})["results"][0]
        self.assertEqual((r["listed"], r["unchecked_zones"]), (False, []))
        self.assertEqual(r["dnsbl_checked"], 3)
        last = self.call("GET", V + "dnsbl-audit")[1]
        self.assertEqual((last["wan_ip"], last["total_listed"]), ("192.0.2.10", 0))

    def test_a_refused_or_failed_lookup_is_neither_listed_nor_clean(self) -> None:
        res = self.run_audit({"zen.spamhaus.org": "127.255.255.254", "bl.spamcop.net": socket.gaierror(socket.EAI_AGAIN, "synthetic: timed out")})
        r = res["results"][0]
        self.assertEqual((res["total_listed"], r["listed"], r["dnsbl_checked"]), (0, False, 1))
        self.assertEqual(r["unchecked_zones"], ["zen.spamhaus.org", "bl.spamcop.net"])

    def test_the_closed_sorbs_list_is_not_asked(self) -> None:
        import lannoc_chaos_compliance
        import lannoc_rmm_features
        self.assertNotIn("sorbs", json.dumps([lannoc_rmm_features.DNSBL_ZONES, lannoc_chaos_compliance.DNSBL_ZONES]))

    def test_the_api_key_is_never_sent_back(self) -> None:
        st, res = self.call("POST", V + "dnsbl-audit/config", {"domains": "mail.example.com, bad/name", "mxtoolbox_api_key": "synthetic-key"})
        self.assertEqual((st, res["config"]["domains"], res["config"]["mxtoolbox_configured"]), (200, ["mail.example.com"], True))
        self.call("POST", V + "dnsbl-audit/config", {"mxtoolbox_api_key": "__KEEP__"})
        st, res = self.call("GET", V + "dnsbl-audit")
        self.assertTrue(res["config"]["mxtoolbox_configured"])
        self.assertNotIn("synthetic-key", json.dumps(res))

    # --- DHCP / ARP guard ---------------------------------------------------------------------------------------

    def gateway(self, **fields: object) -> dict:
        self.save_map({"nodes": [{"id": "gw", "label": "Gateway", "category": "router", "ips": ["192.0.2.1"], **fields}], "links": []})
        st, res = self.call("GET", V + "dhcp-arp")
        self.assertEqual(st, 200, res)
        return res

    def test_a_changed_gateway_address_is_reported_until_it_is_accepted(self) -> None:
        self.assertEqual(self.gateway(mac="02:00:00:00:00:01")["alerts"], [])
        self.assertEqual(self.gateway(mac="02-00-00-00-00-01")["alerts"], [], "the same address written differently")
        a = self.gateway(macs=["02:00:00:00:00:02"])["alerts"]
        self.assertEqual([(x["type"], x["detail_key"]) for x in a], [("arp_spoof_gateway", "netGwMacChanged")])
        self.assertEqual(a[0]["detail_params"], {"ip": "192.0.2.1", "old": "02:00:00:00:00:01", "new": "02:00:00:00:00:02"})
        # a replaced router
        self.call("POST", V + "dhcp-arp/config", {"accept_gateway_macs": {"192.0.2.1": "02:00:00:00:00:02"}})
        self.assertEqual(self.gateway(macs=["02:00:00:00:00:02"])["alerts"], [])
        self.assertEqual(len(self.gateway(mac="02:00:00:00:00:01")["alerts"]), 1)

    def test_pools_and_rogue_servers(self) -> None:
        self.call("POST", V + "dhcp-arp/config", {"pools": [{"name": "Syn", "cidr": "192.0.2.0/24", "pool_size": 1}],
                                                  "authorized_dhcp_servers": ["192.0.2.1"]})
        self.gateway(mac="02:00:00:00:00:01")
        st, res = self.call("POST", V + "dhcp-arp/evaluate", {"observed_dhcp_servers": ["192.0.2.66", "192.0.2.1"]})
        self.assertEqual((st, [x["type"] for x in res["alerts"]]), (200, ["dhcp_exhaustion", "rogue_dhcp"]))
        self.assertEqual([x["detail_key"] for x in res["alerts"]], ["netDhcpPoolFull", "netDhcpRogue"])

    # --- SNMP traps ---------------------------------------------------------------------------------------------

    def wait_traps(self, n: int) -> dict:
        for _ in range(50):
            res = self.call("GET", V + "traps")[1]
            if res["count"] >= n:
                return res
            time.sleep(0.1)
        return res

    def send(self, port: int, data: bytes) -> None:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.sendto(data, ("127.0.0.1", port))

    def control(self, action: str, port: int = 0) -> tuple[int, dict]:
        return self.call("POST", V + "traps/control", {"action": action, "port": port})

    def test_the_listener_receives_restarts_and_changes_port(self) -> None:
        a, b = free_udp_port(), free_udp_port()
        try:
            self.assertEqual(self.control("start", a), (200, {"ok": True, "running": True, "port": a}))
            self.send(a, trap_packet())
            res = self.wait_traps(1)
            self.assertEqual((res["count"], res["traps"][0]["oid"], res["traps"][0]["source_ip"]), (1, "1.3.6.1.6.3.1.1.5.3", "127.0.0.1"))
            # Stopped and started again at once: the old listener must not end the new one.
            self.control("stop")
            self.control("start", a)
            time.sleep(1.5)
            self.assertTrue(self.call("GET", V + "traps")[1]["running"])
            self.send(a, trap_packet())
            self.assertEqual(self.wait_traps(2)["count"], 2)
            # Another port while it runs.
            self.assertEqual(self.control("start", b)[1]["port"], b)
            self.send(b, trap_packet())
            self.assertEqual(self.wait_traps(3)["count"], 3)
        finally:
            self.control("stop")

    def test_one_bad_packet_does_not_end_the_listener(self) -> None:
        import nokia_sros_mib
        port = free_udp_port()
        try:
            self.control("start", port)
            real, calls = nokia_sros_mib.decode_snmp_trap, []

            def decode(raw: bytes):
                calls.append(1)
                if len(calls) == 1:
                    raise ValueError("synthetic")
                return real(raw)
            with mock.patch.object(nokia_sros_mib, "decode_snmp_trap", decode):
                self.send(port, trap_packet())
                self.send(port, trap_packet())
                self.assertEqual(self.wait_traps(1)["count"], 1)
            self.assertTrue(self.call("GET", V + "traps")[1]["running"])
        finally:
            self.control("stop")

    def test_a_port_that_is_taken_is_not_remembered(self) -> None:
        import lannoc_rmm_features as f
        with mock.patch.object(socket.socket, "bind", side_effect=OSError("synthetic: in use")):
            res = f.start_snmp_trap_listener(self.d, 1162)
        self.assertEqual((res["ok"], res["error_key"]), (False, "netTrapBind"))
        self.assertFalse(f.autostart_snmp_trap_listener(self.d)["running"])

    def test_a_test_trap_names_no_made_up_device(self) -> None:
        st, res = self.call("POST", V + "traps/test", {})
        self.assertEqual((st, res["trap"]["source_ip"]), (200, "127.0.0.1"))

    # --- VLAN and unused ports ----------------------------------------------------------------------------------

    def test_a_port_counts_as_unused_only_after_the_days(self) -> None:
        def port_map(up: bool) -> None:
            self.save_map({"nodes": [{"id": "sw", "label": "Syn switch", "category": "switch", "vlan": "10",
                                      "ports": [{"port": 1, "name": "p1", "up": up}]}, {"id": "pc", "label": "PC", "vlan": "20"}],
                           "links": [{"id": "l", "from": "sw", "to": "pc"}]})
        audit = lambda: self.call("GET", V + "vlan-audit?stale_days=30")[1]
        now = time.time()
        port_map(False)
        res = audit()
        self.assertEqual((res["unused_count"], res["down_count"], res["mismatch_count"]), (0, 1, 1), "down since today at the earliest")
        with mock.patch.object(time, "time", lambda: now + 31 * 86400):
            import lannoc_rmm_features as f
            topo = self.sm.load_topology()
            res = f.run_vlan_and_unused_port_audit(topo, 30, data_dir=self.d)
        self.assertEqual((res["unused_count"], res["down_count"]), (1, 0))
        port_map(True)
        audit()
        port_map(False)
        self.assertEqual(audit()["down_count"], 1)

    def test_a_number_that_is_no_number(self) -> None:
        st, res = self.call("GET", V + "vlan-audit?stale_days=abc")
        self.assertEqual((st, res["stale_days"]), (200, 30))


if __name__ == "__main__":
    unittest.main()
