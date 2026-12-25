"""Watchdogs, linked sites, cameras, disks, traffic, IPv6 and PoE against a made-up web server on 127.0.0.1."""
import _paths  # noqa: F401

import base64
import json
import tempfile
import threading
import unittest
from unittest import mock
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import lannoc_blame_meter
import lannoc_cameras
import lannoc_disk_health
import lannoc_ipv6_view
import lannoc_linked_sites
import lannoc_poe_planner
import lannoc_watchdogs as wd
from msp_fleet_case import FleetCase


class Fake(BaseHTTPRequestHandler):
    state: dict = {}

    def do_GET(self):  # noqa: N802
        st, ctype, body = 200, "application/json", b"{}"
        auth = self.headers.get("Authorization") or ""
        if self.path == "/health":
            st = self.state.get("health", 200)
        elif self.path == "/api/ping":
            body = b'{"version": "9.9"}'
        elif self.path == "/api/topology":
            st = 200 if auth == "Bearer syn-key" else 401
            body = json.dumps({"nodes": [{"id": "a", "online": True}, {"id": "b", "online": False}, {"id": "c"}]}).encode()
        elif self.path.startswith("/snap"):
            if auth != "Basic " + base64.b64encode(b"cam:syn-pass").decode():
                self.send_response(401)
                self.send_header("WWW-Authenticate", 'Basic realm="cam"')
                self.end_headers()
                return
            ctype, body = ("image/svg+xml", b"<svg/>") if "svg" in self.path else ("image/jpeg", b"JPEG")
        self.send_response(st)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *a):
        pass


class Case(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.srv = ThreadingHTTPServer(("127.0.0.1", 0), Fake)
        cls.url = f"http://127.0.0.1:{cls.srv.server_address[1]}"
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()
        cls.srv.server_close()

    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="z9_svc_", ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        self.d = Path(tmp.name)
        Fake.state.clear()


class WatchdogTests(Case):
    def open_tickets(self):
        from lannoc_psa_store import _load
        return [t for t in _load(self.d).get("dedup_tickets", {}).values() if t["status"] == "open"]

    def test_two_failures_open_a_ticket_and_recovery_closes_it(self):
        sent = []
        wd._notify = lambda *a: sent.append(a)
        self.addCleanup(setattr, wd, "_notify", None)
        wd.save_watchdog(self.d, {"name": "Syn-App", "url": self.url + "/health"})
        self.assertEqual(wd.run_watchdogs(self.d)["passing"], 1)
        Fake.state["health"] = 503
        wd.run_watchdogs(self.d)
        self.assertEqual((sent, self.open_tickets()), ([], []))
        wd.run_watchdogs(self.d)
        wd.run_watchdogs(self.d)
        self.assertEqual([a[0] for a in sent], ["service_down"])
        self.assertEqual(len(self.open_tickets()), 1)
        Fake.state["health"] = 200
        wd.run_watchdogs(self.d)
        self.assertEqual(self.open_tickets(), [])

    def test_what_is_saved_or_deleted_during_a_round_stays_so(self):
        gone = wd.save_watchdog(self.d, {"name": "Syn-Old", "url": self.url + "/health"})["watchdog"]["id"]
        real = wd._check

        def slow(w):
            wd.delete_watchdog(self.d, gone)
            wd.save_watchdog(self.d, {"name": "Syn-New", "url": self.url + "/health"})
            return real(w)
        wd._check = slow
        self.addCleanup(setattr, wd, "_check", real)
        self.assertEqual([w["name"] for w in wd.run_watchdogs(self.d)["watchdogs"]], ["Syn-New"])

    def test_secret_in_the_address_is_not_shown(self):
        res = wd.save_watchdog(self.d, {"name": "Syn-App", "url": self.url + "/health?key=syn-secret"})
        self.assertNotIn("syn-secret", str(res) + str(wd.list_watchdogs(self.d)))


class FederationTests(Case):
    def test_counts_only_with_the_key_and_says_so_without(self):
        lannoc_linked_sites.save_fed_site(self.d, {"name": "Syn-A", "url": self.url, "apiKey": "syn-key"})
        lannoc_linked_sites.save_fed_site(self.d, {"name": "Syn-B", "url": self.url})
        a, b = sorted(lannoc_linked_sites.poll_fed_sites(self.d)["sites"], key=lambda s: s["name"])
        self.assertEqual((a["online"], a["devicesTotal"], a["devicesOffline"], a["keyRefused"]), (True, 3, 1, False))
        self.assertEqual((b["online"], b["devicesTotal"], b["keyRefused"]), (True, None, True))
        self.assertNotIn("syn-key", str((a, b)))
        self.assertTrue(a["verifyTls"])

    def test_the_key_does_not_follow_to_another_address(self):
        lannoc_linked_sites.save_fed_site(self.d, {"id": "s1", "name": "Syn-A", "url": self.url, "apiKey": "syn-key"})
        lannoc_linked_sites.save_fed_site(self.d, {"id": "s1", "name": "Syn-A", "url": "http://127.0.0.1:9"})
        self.assertNotIn("syn-key", (self.d / lannoc_linked_sites._fed_file(self.d).name).read_text(encoding="utf-8"))


class CameraTests(Case):
    def test_snapshot_signs_in_shows_only_pictures_and_hides_the_password(self):
        base = self.url.replace("http://", "http://cam:syn-pass@")
        ids = [lannoc_cameras.save_camera(self.d, {"name": n, "snapshotUrl": base + p})["camera"]["id"] for n, p in (("Syn-Jpg", "/snap.jpg"), ("Syn-Svg", "/snap.svg"))]
        self.assertEqual(lannoc_cameras.fetch_camera_snapshot(self.d, ids[0]), (b"JPEG", "image/jpeg"))
        self.assertEqual(lannoc_cameras.fetch_camera_snapshot(self.d, ids[1]), (None, ""))
        topo = self.d / "topology.json"
        topo.write_text("{}", encoding="utf-8")
        self.assertNotIn("syn-pass", str(lannoc_cameras.list_cameras(self.d, topo)))

    def test_discovery_reads_the_address_list(self):
        topo = self.d / "topology.json"
        topo.write_text(json.dumps({"nodes": [{"id": "c", "label": "Syn-Cam", "vendor": "Reolink", "ips": ["10.9.0.60"], "services": [{"port": 554}]}]}), encoding="utf-8")
        lannoc_cameras.auto_discover_cameras(self.d, topo)
        self.assertEqual([c["ip"] for c in lannoc_cameras.list_cameras(self.d, topo)["cameras"]], ["10.9.0.60"])


class PlainDataTests(Case):
    def test_unknown_disk_values_stay_unknown_and_agent_disks_are_listed(self):
        lannoc_disk_health.save_smart_disk(self.d, {"host": "Syn-NAS"})
        agents = [{"agent_id": "a1", "hostname": "Syn-Srv", "inventory": {"hardware_health": {"disks": [
            {"model": "Syn SSD", "health": "Failed", "temp_c": 41, "wear_pct": 12, "power_on_hours": 900}, {"model": "Syn HDD", "health": "Unknown"}]}}}]
        bad, unknown, manual = lannoc_disk_health.list_smart_disks(self.d, agents)["disks"]
        self.assertEqual((bad["warning"], bad["tempC"], bad["source"]), (True, 41, "agent"))
        self.assertEqual((unknown["warning"], unknown["tempC"]), (False, None))
        self.assertEqual((manual["tempC"], manual["wearPct"], manual["powerOnHours"], manual["raidStatus"]), (None, None, None, ""))

    def test_traffic_comes_from_the_collector(self):
        view = {"collector": {"running": True}, "talkers": [{"ip": "10.9.0.3", "label": "Syn-Web", "totalBytes": 4000, "kbps": 2000.0}, {"ip": "10.9.0.4", "label": "x", "totalBytes": 0, "kbps": 0}]}
        with mock.patch.object(lannoc_blame_meter, "per_ip_view", lambda topo: view):
            res = lannoc_blame_meter.get_blame_meter({"nodes": [{"id": "web", "ips": ["10.9.0.3"]}]})
        self.assertEqual([(c["nodeId"], c["mbps"], c["sharePct"]) for c in res["consumers"]], [("web", 2.0, 100)])
        with mock.patch.object(lannoc_blame_meter, "per_ip_view", lambda topo: {}):
            self.assertEqual(lannoc_blame_meter.get_blame_meter({})["consumers"], [])

    def test_ipv6_list_gives_one_row_per_address(self):
        topo = self.d / "topology.json"
        topo.write_text(json.dumps({"nodes": [{"id": "n", "label": "Syn", "ipv6": ["fe80::1", "2001:db8::5"]}]}), encoding="utf-8")
        res = lannoc_ipv6_view.get_ipv6_visualizer(self.d, topo)
        self.assertEqual([(h["ipv6"], h["mode"]) for h in res["hosts"]], [("fe80::1", "Link-Local"), ("2001:db8::5", "SLAAC / DHCPv6")])
        self.assertEqual(res["hostCount"], 1)

    def test_poe_needs_a_budget_and_shows_no_temperature(self):
        self.assertEqual(lannoc_poe_planner.save_poe_switch(self.d, {"name": "Syn-Sw"}).get("error_key"), "v46PoeBudgetErr")
        lannoc_poe_planner.save_poe_switch(self.d, {"name": "Syn-Sw", "budgetWatts": "60"})
        self.assertNotIn("temp", str(lannoc_poe_planner.get_poe_planner(self.d)).lower())


class CardRouteTests(FleetCase):
    """The cards' lists over a real server."""

    def test_every_card_list_answers(self):
        for path in ("proxy-routes", "shutdown-seqs", "watchdogs", "cable-book", "ai/config", "fw-matrix"):
            st, res = self.call("GET", "/api/v45/" + path)
            self.assertEqual((st, res.get("ok")), (200, True), path)
        for path in ("canary", "cve-radar", "federation/sites", "cameras", "smart", "blame-meter", "ipv6", "changes", "ping-matrix", "poe-planner"):
            st, res = self.call("GET", "/api/v46/" + path)
            self.assertEqual((st, res.get("ok")), (200, True), path)

    def test_a_role_limited_to_a_customer_sees_only_its_disks(self):
        with self.rmm._STATE_LOCK:
            state = self.rmm._load_state(self.d)
            for aid in ("a-srv", "b-pc"):
                state["agents"][aid]["inventory"] = {"hardware_health": {"disks": [{"model": "Syn SSD", "health": "Healthy"}]}}
            self.rmm._save_state(self.d, state)
        self.assertEqual({d["host"] for d in self.call("GET", "/api/v46/smart")[1]["disks"]}, {"A-SRV", "B-PC"})
        self.assertEqual({d["host"] for d in self.as_tech("/api/v46/smart")["disks"]}, {"A-SRV"})


if __name__ == "__main__":
    unittest.main()
