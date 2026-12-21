"""The /api/v42 routes (lannoc_watchtower_arp: SSL watchtower, ARP guard, Docker map, path trace, discovery inbox,
runbooks, runbook incidents) and the /api/v24 rack and Wake-on-LAN routes (lannoc_rack_wol), through the router,
against synthetic data in both directions. The ARP table, TLS checks and WoL sending are stubbed: nothing leaves the machine."""
import _paths  # noqa: F401
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import lannoc_rack_wol as rack_wol
import lannoc_router
import lannoc_watchtower_arp as wt

TOPO = {
    "meta": {"subnet": "10.99.0.0/24"},
    "nodes": [
        {"id": "gw", "label": "Synthetic gateway", "ip": "10.99.0.1", "mac": "02-00-00-00-00-01"},
        {"id": "sw", "label": "Synthetic switch", "ip": "10.99.0.2", "mac": "02:00:00:00:00:02"},
        {"id": "nas", "label": "Synthetic NAS", "ip": "10.99.0.5", "mac": "02:00:00:00:00:05"},
        {"id": "c1", "label": "web", "category": "docker", "ports": ["8080"]},
        {"id": "c2", "label": "api", "category": "docker", "ports": ["8080", "9000"]},
    ],
    "edges": [{"from": "gw", "to": "sw"}, {"from": "sw", "to": "nas"}],
}
ARP = [
    {"ip": "10.99.0.1", "mac": "02:00:00:00:00:01"},
    {"ip": "10.99.0.2", "mac": "02:00:00:00:00:99"},   # flipped MAC
    {"ip": "10.99.0.77", "mac": "02:00:00:00:00:77"},  # unknown device
]


class FakeHttp:
    def __init__(self, body=None):
        self.sent = []
        self._body = body
        self.headers = {}

    def _send_json(self, status, payload):
        self.sent.append((int(status), payload))

    def _read_json_body(self, allow_empty=True):
        if self._body is None and not allow_empty:
            raise ValueError("Empty request body")
        return self._body


class WatchtowerRackWolRouteTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="z9_v42_v24_")
        self.addCleanup(tmp.cleanup)
        self.d = Path(tmp.name)
        self.saved = {}
        self.writes = 0
        self.wol_sent = []

        def update(mut):
            cur = dict(self.saved)
            res = mut(cur)
            self.saved = cur
            self.writes += 1
            return res

        def fake_send_wol(mac, subnet):
            if mac == "bad":
                raise ValueError("Invalid MAC address")
            self.wol_sent.append((mac, subnet))
            return ["10.99.0.255:9"]
        self.router = lannoc_router.Router(data_dir=lambda: self.d, module_enabled=lambda d, key: True, services={
            "read_settings": lambda: dict(self.saved), "update_settings": update,
            "load_topology": lambda: TOPO, "send_wol": lambda: fake_send_wol, "wol_subnet_override": lambda: "",
        })
        self.router.add(wt)
        self.router.add(rack_wol)
        for target, fake in (("_read_arp_table", lambda: list(ARP)),
                             ("_inspect_tls", lambda host, port: {"host": host, "port": port, "ok": True, "daysLeft": 42})):
            p = mock.patch.object(wt, target, side_effect=fake)
            p.start()
            self.addCleanup(p.stop)

    def call(self, method, path, body=None):
        http = FakeHttp(body)
        self.assertTrue(self.router.dispatch(http, method, path, {}), path)
        return http.sent[-1]

    def test_route_counts(self):
        self.assertEqual(len({(m, p) for m, p, *_ in wt.ROUTES}), 12)
        self.assertEqual(len({(m, p) for m, p, *_ in rack_wol.ROUTES}), 5)

    def test_ssl_targets_round_trip(self):
        st, res = self.call("POST", "/api/v42/ssl/targets", {"targets": ["https://synthetic.test:8443/x", " ", "plain.test"]})
        self.assertEqual(st, 200)
        self.assertEqual(self.saved["v42SslTargets"], ["https://synthetic.test:8443/x", "plain.test"])
        self.assertEqual([(r["host"], r["port"]) for r in res["results"]], [("synthetic.test", 8443), ("plain.test", 443)])
        st, res = self.call("GET", "/api/v42/ssl")
        self.assertEqual(res["targets"], ["https://synthetic.test:8443/x", "plain.test"])
        st, _ = self.call("POST", "/api/v42/ssl/targets", None)
        self.assertEqual((st, self.writes), (400, 1))

    def test_arp_guard_and_baseline(self):
        st, res = self.call("GET", "/api/v42/arp-guard")
        self.assertEqual([a["type"] for a in res["alerts"]], ["ARP_FLIP"])
        st, res = self.call("POST", "/api/v42/arp-guard/approve", {})
        self.assertEqual((st, res["baselineCount"]), (200, 4))
        self.assertEqual(self.saved["v42ArpBaseline"]["10.99.0.2"], "02:00:00:00:00:99")
        st, res = self.call("GET", "/api/v42/arp-guard")
        self.assertEqual(res["alerts"], [], "the approved baseline takes the flipped MAC")

    def test_inbox_and_ignore(self):
        st, res = self.call("GET", "/api/v42/inbox")
        self.assertEqual([i["ip"] for i in res["items"]], ["10.99.0.77"])
        st, res = self.call("POST", "/api/v42/inbox/ignore", {"key": "02:00:00:00:00:77"})
        self.assertEqual(res["ignoredCount"], 1)
        st, res = self.call("GET", "/api/v42/inbox")
        self.assertEqual(res["items"], [])

    def test_docker_map_and_path_trace(self):
        st, res = self.call("GET", "/api/v42/docker-map")
        self.assertEqual(res["collisions"], [{"port": "8080", "containers": ["web", "api"]}])
        st, res = self.call("POST", "/api/v42/path-trace", {"fromId": "gw", "toId": "nas"})
        self.assertEqual([h["id"] for h in res["hops"]], ["gw", "sw", "nas"])
        st, res = self.call("POST", "/api/v42/path-trace", {"fromId": "gw", "toId": "nope"})
        self.assertEqual((st, res["ok"]), (400, False))

    def test_runbooks_and_incidents(self):
        st, res = self.call("POST", "/api/v42/runbooks/save", {"nodeId": "nas", "markdown": "# Synthetic runbook"})
        self.assertEqual(res["runbooks"], {"nas": "# Synthetic runbook"})
        st, res = self.call("POST", "/api/v42/runbooks/save", {"nodeId": "", "markdown": "x"})
        self.assertEqual(st, 400)
        st, res = self.call("POST", "/api/v42/incidents/add", {"title": "Synthetic outage", "node": "nas", "severity": "high"})
        iid = res["incident"]["id"]
        self.assertTrue((self.d / "incidents.json").is_file(), "goes into the incident log")
        st, res = self.call("GET", "/api/v42/runbooks")
        self.assertEqual((res["runbooks"]["nas"], [i["id"] for i in res["incidents"]]), ("# Synthetic runbook", [iid]))
        st, res = self.call("POST", "/api/v42/incidents/resolve", {"id": iid})
        self.assertEqual((st, res["ok"]), (200, True))
        self.assertTrue(next(i for i in res["incidents"] if i["id"] == iid)["resolved"])
        st, res = self.call("POST", "/api/v42/incidents/resolve", {"id": iid})
        self.assertFalse(next(i for i in res["incidents"] if i["id"] == iid)["resolved"], "the button flips it back")

    def test_racks_round_trip(self):
        st, res = self.call("GET", "/api/v24/racks")
        self.assertTrue(res["cabinets"], "default cabinet before anything is saved")
        st, res = self.call("POST", "/api/v24/racks", {"cabinets": [{"name": "Synthetic rack", "totalU": 99, "slots": [{"label": "NAS", "startU": 3, "heightU": 2}]}]})
        self.assertEqual((res["cabinets"][0]["name"], res["cabinets"][0]["totalU"]), ("Synthetic rack", 48))
        st, res = self.call("GET", "/api/v24/racks")
        self.assertEqual(res["cabinets"][0]["slots"][0]["label"], "NAS")

    def test_wol_config_and_wake_group(self):
        cfg = {"groups": [{"id": "g1", "name": "Synthetic lab", "macs": ["02:00:00:00:00:aa", "bad"], "nodeIds": ["nas", "missing"]}], "schedules": []}
        st, res = self.call("POST", "/api/v24/wol-automation", cfg)
        self.assertEqual(res["groups"][0]["id"], "g1")
        st, res = self.call("GET", "/api/v24/wol-automation")
        self.assertEqual(res["groups"], cfg["groups"])
        st, res = self.call("POST", "/api/v24/wol-automation/wake-group", {"groupId": "g1"})
        self.assertEqual(st, 200)
        self.assertEqual(res["macs"], ["02:00:00:00:00:aa", "bad", "02:00:00:00:00:05"])
        self.assertEqual(res["sent"], 2, "a MAC that fails is skipped, the rest are sent")
        self.assertEqual({s for _, s in self.wol_sent}, {"10.99.0.0/24"}, "the map's subnet")
        st, res = self.call("POST", "/api/v24/wol-automation/wake-group", {"groupId": "nope"})
        self.assertEqual((st, res["error"]), (404, "Power group not found"))


if __name__ == "__main__":
    unittest.main()
