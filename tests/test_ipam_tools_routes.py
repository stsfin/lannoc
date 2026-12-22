"""IPAM tools: subnet calculator, stale addresses, DNS export (/api/v62/ipam/*), with a made-up map."""
from __future__ import annotations

import datetime
import unittest

from live_server import LiveServerCase

I = "/api/v62/ipam/"


def ago(days: int) -> str:
    return (datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(days=days)).isoformat()


class IpamToolsTests(LiveServerCase):
    def setUp(self) -> None:
        self.save_map({"nodes": [
            {"id": "a", "label": "Synthetic NAS", "ip": "192.0.2.10", "mac": "02:00:00:00:00:01", "online": True},
            {"id": "b", "label": "Synthetic NAS", "ip": "192.0.2.11", "online": False, "lastSeen": ago(90)},
            {"id": "c", "label": "ns1", "ip": "192.0.2.12", "ips": ["2001:db8::12"], "online": False, "lastSeen": ago(5)},
            {"id": "d", "label": "=cmd()", "ip": "192.0.2.13", "mac": "=1+1", "online": True}], "links": []})

    def export(self, q: str) -> tuple[str, object]:
        st, raw, hdr = self.raw("GET", I + "export-dns?" + q)
        self.assertEqual(st, 200)
        return raw.decode("utf-8"), hdr

    def test_the_calculator(self) -> None:
        st, r = self.call("GET", I + "calc?cidr=192.0.2.77/24&split=26")
        self.assertEqual((st, r["cidr"], r["usable_hosts"], r["subnets"]), (200, "192.0.2.0/24", 254, [f"192.0.2.{n}/26" for n in (0, 64, 128, 192)]))
        self.assertEqual(self.call("GET", I + "calc?cidr=192.0.2.0/31")[1]["usable_hosts"], 2)
        self.assertEqual(self.call("GET", I + "calc?cidr=2001:db8::/64&split=66")[1]["subnet_total"], 4)

    def test_what_the_calculator_cannot_do_has_a_translated_text(self) -> None:
        st, r = self.call("GET", I + "calc?cidr=hello")
        self.assertEqual((st, r.get("error_key")), (400, "ipamErrCidr"))
        self.assertEqual(self.call("GET", I + "calc?cidr=192.0.2.0/24&split=20")[1].get("split_error_key"), "ipamErrSplit")

    def test_stale_addresses(self) -> None:
        self.assertEqual([x["id"] for x in self.call("GET", I + "stale?days=60")[1]["items"]], ["b"])
        self.assertEqual([x["id"] for x in self.call("GET", I + "stale?days=3")[1]["items"]], ["b", "c"])
        for odd in ("abc", "-4", ""):
            self.assertEqual(self.call("GET", I + f"stale?days={odd}")[0], 200, odd)

    def test_the_zone_has_one_name_per_device_and_leaves_ns1_to_the_name_server(self) -> None:
        z, _ = self.export("format=bind&domain=syn.test&ns=192.0.2.1")
        self.assertIn("$ORIGIN syn.test.", z)
        rows = [ln.split() for ln in z.splitlines() if " IN A" in ln]
        self.assertIn(["ns1", "IN", "A", "192.0.2.1"], rows)
        self.assertEqual(len([r for r in rows if r[0] == "ns1"]), 1, rows)
        self.assertEqual({r[0]: r[3] for r in rows if r[0].startswith("synthetic")}, {"synthetic-nas": "192.0.2.10", "synthetic-nas-2": "192.0.2.11"})
        self.assertIn("2001:db8::12", z)

    def test_a_zone_without_a_name_server_address_uses_a_device_of_the_map(self) -> None:
        """A zone whose name server has no address does not load."""
        z, _ = self.export("format=bind&domain=syn.test")
        self.assertRegex(z, r"(?m)^ns1 +IN A ")

    def test_the_other_formats(self) -> None:
        self.assertIn("address=/synthetic-nas.syn.test/192.0.2.10", self.export("format=pihole&domain=syn.test")[0])
        self.assertIn("||synthetic-nas.syn.test^$dnsrewrite=192.0.2.10", self.export("format=adguard&domain=syn.test")[0])
        text, hdr = self.export("format=csv&domain=syn.test")
        self.assertIn("synthetic-nas,synthetic-nas.syn.test,192.0.2.10,02:00:00:00:00:01", text)
        self.assertNotIn(",=", text)
        self.assertIn("attachment", hdr.get("Content-Disposition") or "")

    def test_the_exports_carry_the_product_name(self) -> None:
        for fmt in ("pihole", "adguard"):
            self.assertNotIn("LAN NOC", self.export("format=" + fmt)[0])


if __name__ == "__main__":
    unittest.main()
