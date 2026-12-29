"""The remote network probe: what its reports do on the map, and the probe script itself. Made-up sites and documentation addresses."""
import _paths  # noqa: F401
import json
import pathlib
import sys
import tempfile
import time
import unittest
from unittest import mock

import z9_probe_hub as p
import z9_site_agents as sa
from z9_common import KeyedError
from live_server import LiveServerCase

NOW = "2026-12-22T10:00:00+02:00"
MAC = "02:00:00:00:00:{:02X}".format


class IngestTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="z9_probe_")
        self.addCleanup(tmp.cleanup)
        self.d = pathlib.Path(tmp.name)
        self.topo = {"nodes": [{"id": "nas", "label": "Home NAS", "ips": ["192.0.2.10"], "mac": MAC(10), "online": True}], "links": []}

    def enrolled(self, name="syn", subnet="", **body):
        tok = p.create_enrollment_token(self.d, site_name=name, subnet=subnet)["enrollToken"]
        return p.register_probe(self.d, {"enrollToken": tok, "name": name, **body})["probeId"]

    def report(self, pid, *hosts, **body):
        return p.ingest_probe_report(self.d, self.topo, pid, {"hosts": list(hosts), **body}, NOW)

    def listed(self, pid):
        return next(x for x in p.list_probes(self.d)["probes"] if x["id"] == pid)

    def imported(self, pid):
        p.import_probe_hosts(self.d, self.topo, pid, NOW)
        return [n for n in self.topo["nodes"] if (n.get("remoteProbe") or {}).get("probeId") == pid and n["id"] != f"rprobe-{pid}"]

    def test_same_address_at_two_sites_is_two_devices(self):
        a, b = self.enrolled("a"), self.enrolled("b")
        self.report(a, {"ip": "192.0.2.10", "mac": MAC(1), "online": False})
        nas = self.topo["nodes"][0]
        self.assertEqual((nas["online"], "remoteProbe" in nas, self.listed(a)["unmatchedCount"]), (True, False, 1))
        self.report(a, {"ip": "198.51.100.5", "mac": MAC(1)})
        self.report(b, {"ip": "198.51.100.5", "mac": MAC(2)})
        self.assertEqual((len(self.imported(a)), len(self.imported(b))), (1, 1))
        for _ in range(3):
            self.report(b, {"ip": "198.51.100.5", "online": False})  # no MAC: still the one of its own site
        self.assertEqual((self.imported(a)[0]["online"], self.imported(b)[0]["online"]), (True, False))

    def test_a_device_of_this_network_is_never_set_offline_by_a_probe(self):
        pid = self.enrolled()
        res = self.report(pid, {"ip": "192.0.2.10", "mac": MAC(10), "online": False})
        self.assertEqual((res["matched"], self.topo["nodes"][0]["online"], res["changed"]), (1, True, []))

    def test_the_scan_leaves_probe_devices_alone_while_the_probe_reports(self):
        pid = self.enrolled()
        self.report(pid, {"ip": "198.51.100.5", "mac": MAC(5)}, intervalSec=600)
        dev = self.imported(pid)[0]
        hub = next(n for n in self.topo["nodes"] if n["id"] == f"rprobe-{pid}")
        self.assertTrue(sa.seen_by_agent(dev) and sa.seen_by_agent(hub))
        for n, ago, seen in ((dev, 1200, True), (hub, 1200, True), (dev, 1900, False)):
            n["agentSeen"] = time.time() - ago
            self.assertEqual(sa.seen_by_agent(n), seen, "three missed reports")
        self.report(pid, {"ip": "198.51.100.5", "mac": MAC(5)}, intervalSec=600)
        self.assertTrue(sa.seen_by_agent(dev) and sa.seen_by_agent(hub))
        for up in (False, False, True, False, False):  # never three in a row
            self.assertEqual(self.report(pid, {"ip": "198.51.100.5", "mac": MAC(5), "online": up}, intervalSec=600)["changed"], [])
        res = self.report(pid, {"ip": "198.51.100.5", "mac": MAC(5), "online": False})
        self.assertEqual(([n["id"] for n in res["changed"]], dev["online"], sa.seen_by_agent(dev)), ([dev["id"]], False, False))

    def test_a_new_address_follows_the_mac(self):
        pid = self.enrolled()
        self.report(pid, {"ip": "198.51.100.5", "mac": MAC(5)})
        dev = self.imported(pid)[0]
        self.report(pid, {"ip": "198.51.100.77", "mac": MAC(5)})
        self.assertEqual((dev["ips"], self.listed(pid)["unmatchedCount"]), (["198.51.100.77"], 0))

    def test_a_write_that_breaks_off_keeps_the_probes(self):
        pid = self.enrolled()
        with mock.patch("z9_common.replace_file", side_effect=OSError("disk full")), self.assertRaises(OSError):
            p.create_enrollment_token(self.d)
        self.assertTrue(self.listed(pid))

    def test_two_sites_do_not_lie_on_top_of_each_other(self):
        for i in (1, 2):
            pid = self.enrolled(f"p{i}")
            self.report(pid, *({"ip": f"198.51.100.{i * 20 + n}", "mac": MAC(i * 20 + n)} for n in range(8)))
            self.imported(pid)
            self.report(pid, {"ip": f"198.51.100.{i * 20 + 9}", "mac": MAC(i * 20 + 9)})
            self.imported(pid)
        places = [(n["x"], n["y"]) for n in self.topo["nodes"] if "x" in n]
        self.assertEqual((len(places), len(set(places))), (20, 20))

    def test_values_of_a_report_are_checked(self):
        pid = self.enrolled()
        self.report(pid, "text", {"ip": "<b>"}, {"ip": "198.51.100.9", "mac": MAC(9), "pingMs": "<img src=x>", "openPorts": ["22", "x", 80], "hostname": "h" * 99}, scanDurationMs="abc", intervalSec="often")
        [h] = self.listed(pid)["unmatchedSample"]
        self.assertEqual((h["pingMs"], h["openPorts"], len(h["hostname"])), (None, [22, 80], 64))
        self.assertEqual(p.ingest_probe_report(self.d, self.topo, pid, {"hosts": 5}, NOW)["matched"], 0)

    def test_network_entered_on_the_page_and_revoke(self):
        pid = self.enrolled(subnet="203.0.113.0/24", customer_id="")
        self.assertEqual(self.listed(pid)["subnet"], "203.0.113.0/24")
        self.report(pid, {"ip": "198.51.100.7"})
        p.revoke_probe(self.d, pid)
        with self.assertRaises(KeyedError):
            p.import_probe_hosts(self.d, self.topo, pid, NOW)
        with self.assertRaises(PermissionError):
            self.report(pid)


class ReportOverHttpTests(LiveServerCase):
    def test_history_and_alert_for_a_critical_device_behind_a_probe(self):
        st, tok = self.call("POST", "/api/v52/probe/enroll-token", {"siteName": "Cabin"})
        st, reg = self.call("POST", "/api/v52/probe/register", {"enrollToken": tok["enrollToken"], "hostname": "syn-probe"}, token=False)
        self.assertEqual((st, tok["id"][:1] != ""), (200, True))
        self.assertEqual(self.call("GET", "/api/v52/probe/list")[1]["activeEnrollTokens"], [], "used: the page hides the command")

        def report(up):
            body = json.dumps({"hosts": [{"ip": "198.51.100.5", "mac": MAC(5), "hostname": "syn-nvr", "online": up}], "intervalSec": 60}).encode()
            return self.raw("POST", "/api/v52/probe/report", body, token=False, headers={"Authorization": f"Bearer {reg['token']}"})
        self.assertEqual(report(True)[0], 200)
        self.assertEqual(self.call("POST", "/api/v52/probe/import", {"probeId": reg["probeId"]})[1]["imported"], 1)
        topo = self.sm.load_topology()
        dev = next(n for n in topo["nodes"] if n["label"] == "syn-nvr")
        dev["critical"] = True
        self.save_map(topo)
        with mock.patch.object(self.sm._alerts, "notify") as notify, mock.patch.object(self.sm, "_page_alert") as page:
            for up in (True, False, False, False, True):
                self.assertEqual(report(up)[0], 200)
        self.assertEqual([c.args[0] for c in notify.call_args_list], ["critical_offline"])
        self.assertEqual(page.call_count, 1)
        kinds = [e.get("kind") or e.get("type") for e in self.sm._history.get_payload()["events"] if dev["id"] in e.values()]
        self.assertEqual(sorted(kinds), ["offline", "online"])


class ScriptTests(unittest.TestCase):
    def setUp(self):
        src = (pathlib.Path(__file__).resolve().parents[1] / "modules" / "rmm" / "z9-probe.py").read_text(encoding="utf-8")
        self.a = {"__name__": "agent"}
        exec(compile(src, "agent", "exec"), self.a)

    def run_agent(self, state, *args):
        with tempfile.TemporaryDirectory() as td:
            st = pathlib.Path(td) / "s.json"
            if state:
                st.write_text(json.dumps(state), encoding="utf-8")
            sent = []

            def post(url, payload, **kw):
                sent.append((url.rsplit("/", 1)[-1], kw.get("token", ""), payload))
                return {"ok": True, "token": "lncp_new", "probeId": "n", "subnet": "203.0.113.0/24"}
            self.a["_post_json"] = post
            self.a["scan_subnet"] = lambda *a, **k: []
            with mock.patch.object(sys, "argv", ["x", "--state", str(st), "--once", *args]), mock.patch("builtins.print"):
                self.a["main"]()
            return sent, json.loads(st.read_text(encoding="utf-8"))

    def test_a_new_enrollment_token_replaces_a_revoked_one(self):
        sent, saved = self.run_agent({"server": "http://127.0.0.1:1", "token": "lncp_revoked"}, "--enroll", "lnen_new")
        self.assertEqual([s[:2] for s in sent], [("register", ""), ("report", "lncp_new")])
        self.assertEqual((sent[0][2]["subnet"], sent[1][2]["subnet"], sent[1][2]["intervalSec"]), ("", "203.0.113.0/24", 60))
        again, _ = self.run_agent(saved, "--enroll", "lnen_new")  # the same command after a restart
        self.assertEqual([s[:2] for s in again], [("report", "lncp_new")])

    def test_a_device_that_drops_pings_is_online_and_the_probe_lists_itself(self):
        def run(cmd, **kw):
            out = f"198.51.100.5 dev eth0 lladdr {MAC(5)} REACHABLE\n198.51.100.6 dev eth0 lladdr {MAC(6)} STALE\n" if "neigh" in cmd or "neighbor" in cmd else ""
            return mock.Mock(returncode=0, stdout=out, stderr="")
        with mock.patch.object(self.a["platform"], "system", return_value="Linux"), mock.patch.object(self.a["subprocess"], "run", side_effect=run):
            self.a.update({"_ping_one": lambda ip: (False, None), "_probe_ports": lambda ip, *a, **k: [],
                           "_own_host": lambda: {"ip": "198.51.100.2", "mac": MAC(2), "hostname": "me", "online": True, "pingMs": 0.0, "openPorts": []}})
            hosts = {h["ip"]: h["online"] for h in self.a["scan_subnet"]("198.51.100.0/28")}
        self.assertEqual(hosts, {"198.51.100.5": True, "198.51.100.6": False, "198.51.100.2": True})


if __name__ == "__main__":
    unittest.main()
