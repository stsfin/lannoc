"""Neighbour discovery, ping, change feed and tunnels."""
from __future__ import annotations

import _paths  # noqa: F401
import datetime
import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import lannoc_change_feed
import lannoc_neighbour_links
import lannoc_ping_matrix
import lannoc_routing_tunnels


class LldpTests(unittest.TestCase):
    TOPO = {"nodes": [{"id": "s1", "label": "Core", "category": "switch", "ip": "192.0.2.1"}, {"id": "s2", "label": "Edge", "category": "switch", "ip": "192.0.2.2", "mac": "02:00:00:00:00:02"},
                      {"id": "s3", "label": "Silent", "category": "switch", "ip": "192.0.2.3"}], "links": []}

    def test_links_from_neighbour_tables(self) -> None:
        def ask(host, **kw):
            self.assertEqual(kw["community"], "syn")
            return {"192.0.2.1": [{"remoteName": "", "remoteMac": "02:00:00:00:00:02", "localPort": "Gi1/0/3", "remotePort": "24", "protocol": "LLDP"}, {"remoteName": "stranger"}],
                    "192.0.2.2": [{"remoteName": "core.example.test", "localPort": "24", "remotePort": "3", "protocol": "CDP"}]}[host]
        with mock.patch.object(lannoc_neighbour_links, "poll_lldp_cdp_neighbors", side_effect=ask):
            r = lannoc_neighbour_links.discover_lldp_cdp_links(self.TOPO, {"community": "syn"})
        self.assertEqual([(x["srcId"], x["dstId"], x["protocol"]) for x in r["links"]], [("s1", "s2", "LLDP")], "both ends report one cable")
        self.assertEqual(r["probedSwitches"], 3)
        topo = {**self.TOPO, "links": []}
        self.assertEqual(lannoc_neighbour_links.apply_discovered_links(topo, [*r["links"], {"srcId": "s1", "dstId": "nobody"}, "x"])["added"], 1)
        link, = topo["links"]
        self.assertEqual((link["srcPort"], link["dstPort"], bool(link["id"])), (3, 24, True), link)


class PingTests(unittest.TestCase):
    def ping(self, out: str) -> object:
        with mock.patch.object(lannoc_ping_matrix.subprocess, "run", return_value=subprocess.CompletedProcess([], 0, out, "")), \
                mock.patch.object(lannoc_ping_matrix.platform, "system", return_value="Windows"), \
                mock.patch.object(lannoc_ping_matrix.socket, "create_connection", side_effect=OSError("closed")):
            return lannoc_ping_matrix._probe_target("192.0.2.1")

    def test_windows_in_other_languages(self) -> None:
        self.assertEqual(self.ping("Vastaus: 192.0.2.1: tavuja=32 aika=7 ms TTL=64"), 7.0)
        self.assertEqual(self.ping("Reply from 192.0.2.1: bytes=32 time<1ms TTL=64"), 1.0)
        self.assertIsNone(self.ping("Reply from 192.0.2.254: Destination host unreachable."))


class FeedAndTunnelTests(unittest.TestCase):
    def test_old_events_are_left_out(self) -> None:
        now = datetime.datetime.now(datetime.timezone.utc)
        ev = [{"ts": now.strftime("%Y-%m-%dT%H:%M:%SZ"), "kind": "offline", "label": "new"},
              {"ts": (now - datetime.timedelta(days=10)).isoformat(), "kind": "offline", "label": "last week"},
              {"ts": "2020-01-01T00:00:00Z", "kind": "offline", "label": "old"}]
        with tempfile.TemporaryDirectory(prefix="z9_feed_") as t:
            Path(t, "history.json").write_text(json.dumps({"events": ev}), encoding="utf-8")
            feed = lannoc_change_feed.build_network_change_feed(Path(t))["events"]
            week = lannoc_change_feed.build_network_change_feed(Path(t), days=7)["events"]
        self.assertEqual(([e["label"] for e in feed], [e["label"] for e in week]), (["new", "last week"], ["new"]))
        self.assertRegex(feed[0]["ts"], r"^\d{4}-\d\d-\d\d \d\d:\d\d$")

    def test_a_tunnel_is_up_only_when_both_ends_are(self) -> None:
        topo = {"nodes": [{"id": "a", "label": "HQ", "online": True}, {"id": "b", "label": "Branch", "online": False}], "links": [{"from": "a", "to": "b", "type": "vpn"}]}
        fw = {"routerFirewall": {"enabled": True, "platform": "opnsense", "host": "192.0.2.1"}}
        t, = lannoc_routing_tunnels.build_routing_tunnels_overview(fw, topo)["tunnels"]
        self.assertEqual((t["name"], t["state"]), ("HQ ↔ Branch", "down"))
        topo["nodes"][1]["online"] = True
        self.assertEqual(lannoc_routing_tunnels.build_routing_tunnels_overview({}, topo)["tunnels"][0]["state"], "up")


if __name__ == "__main__":
    unittest.main()
