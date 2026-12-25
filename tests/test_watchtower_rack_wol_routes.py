"""The /api/v42 routes (ARP guard, path trace, discovery inbox, runbooks, runbook incidents), the
/api/v24 rack and Wake-on-LAN routes and the port map of the containers, against synthetic data in both
directions. The ARP table, TLS checks and WoL sending are stubbed: nothing leaves the machine."""
import _paths  # noqa: F401
import datetime
import platform
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import lannoc_arp_guard
import lannoc_certificate_watch as certs
import lannoc_common
import lannoc_containers
import lannoc_device_runbook
import lannoc_discovery_inbox
import lannoc_path_trace
import lannoc_racks
import lannoc_wake_schedules as wake
import lannoc_router

V42 = (lannoc_arp_guard, lannoc_path_trace, lannoc_discovery_inbox, lannoc_device_runbook)
TOPO = {
    "meta": {"subnet": "10.99.0.0/24"},
    "nodes": [
        {"id": "gw", "label": "Synthetic gateway", "ip": "10.99.0.1", "mac": "02-00-00-00-00-01"},
        {"id": "sw", "label": "Synthetic switch", "ip": "10.99.0.2", "mac": "02:00:00:00:00:02"},
        {"id": "nas", "label": "Synthetic NAS", "ip": "10.99.0.5", "mac": "02:00:00:00:00:05"},
        {"id": "pc", "label": "Synthetic PC", "ip": "10.99.0.6", "mac": "02:00:00:00:00:06 / 02:00:00:00:00:07"},
    ],
    "links": [{"from": "gw", "to": "sw"}, {"from": "sw", "to": "nas"}],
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
        for mod in V42:
            self.router.add(mod)
        self.router.add(lannoc_racks)
        self.router.add(wake)
        self.arp = mock.Mock(side_effect=lambda: list(ARP))
        tls = mock.Mock(side_effect=lambda host, port: {"host": host, "port": port, "ok": True, "daysLeft": 42})
        for mod, name, fake in ((lannoc_arp_guard, "_read_arp_table", self.arp), (lannoc_discovery_inbox, "_read_arp_table", self.arp),
                                (certs, "_inspect_tls", tls)):
            p = mock.patch.object(mod, name, fake)
            p.start()
            self.addCleanup(p.stop)

    def call(self, method, path, body=None):
        http = FakeHttp(body)
        self.assertTrue(self.router.dispatch(http, method, path, {}), path)
        return http.sent[-1]

    def test_route_counts(self):
        self.assertEqual(len({(m, p) for mod in V42 for m, p, *_ in mod.ROUTES if p.startswith("/api/v42/")}), 9)
        self.assertEqual(len({(m, p) for m, p, *_ in lannoc_racks.ROUTES + wake.ROUTES}), 5)

    def test_certificates_of_the_compliance_pack(self):
        self.assertEqual(certs.list_ssl_watch_targets({}), [], "no outside site is contacted when none is tracked")
        saved = {"trackedDomainsCerts": [{"type": "ssl", "target": "synthetic.test", "port": 8443}, {"type": "domain", "target": "plain.test"}],
                 "v42SslTargets": ["old.test"]}
        self.assertEqual(certs.list_ssl_watch_targets(saved), ["synthetic.test:8443", "old.test"])
        self.assertEqual([(r["host"], r["port"]) for r in certs.scan_ssl_watchtower(saved)["results"]], [("synthetic.test", 8443), ("old.test", 443)])

    def test_arp_guard_and_baseline(self):
        st, res = self.call("GET", "/api/v42/arp-guard")
        self.assertEqual([a["type"] for a in res["alerts"]], ["ARP_FLIP"])
        st, res = self.call("POST", "/api/v42/arp-guard/approve", {})
        self.assertEqual((st, res["baselineCount"]), (200, 5))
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

        st, res = self.call("POST", "/api/v42/inbox/ignore", {"reset": True})
        self.assertEqual(res["ignoredCount"], 0)
        st, res = self.call("GET", "/api/v42/inbox")
        self.assertEqual([i["ip"] for i in res["items"]], ["10.99.0.77"], "back after the reset")

    def test_newest_ignored_device_stays_ignored(self):
        saved = {"v42IgnoredDiscovery": [f"{i:04d}" for i in range(500)]}
        lannoc_discovery_inbox.ignore_discovery_item(saved, "zz")
        self.assertEqual((len(saved["v42IgnoredDiscovery"]), saved["v42IgnoredDiscovery"][-1]), (500, "ZZ"))

    def test_device_with_two_macs(self):
        self.arp.side_effect = lambda: [{"ip": "10.99.0.6", "mac": "02:00:00:00:00:07"}]
        self.assertEqual(self.call("GET", "/api/v42/arp-guard")[1]["alerts"], [])
        self.assertEqual(self.call("GET", "/api/v42/inbox")[1]["items"], [])
        self.call("POST", "/api/v42/arp-guard/approve", {})
        self.assertEqual(self.saved["v42ArpBaseline"]["10.99.0.6"], "02:00:00:00:00:06 / 02:00:00:00:00:07")
        self.assertEqual(self.call("GET", "/api/v42/arp-guard")[1]["alerts"], [])

    def test_path_trace(self):
        st, res = self.call("POST", "/api/v42/path-trace", {"fromId": "gw", "toId": "nas"})
        self.assertEqual([h["id"] for h in res["hops"]], ["gw", "sw", "nas"])
        st, res = self.call("POST", "/api/v42/path-trace", {"fromId": "gw", "toId": "pc"})
        self.assertFalse(res["reachable"])
        st, res = self.call("POST", "/api/v42/path-trace", {"fromId": "gw", "toId": "nope"})
        self.assertEqual((st, res["error_key"]), (400, "v43ErrRiserNodes"))

    def test_path_trace_to_the_outside(self):
        win = "Tracing route\r\n\r\n  1    <1 ms    <1 ms    <1 ms  10.99.0.1 \r\n  2     *        *        *     Request timed out.\r\n  3    12 ms    11 ms    12 ms  192.0.2.9 \r\n"
        lin = "traceroute to 192.0.2.9 (192.0.2.9), 10 hops max\n 1  10.99.0.1  0.412 ms  0.3 ms\n 2  * * *\n 3  192.0.2.9  12.1 ms\n 4  * * *\n"
        for system, text in (("Windows", win), ("Linux", lin)):
            with mock.patch.object(platform, "system", return_value=system), \
                 mock.patch.object(subprocess, "run", return_value=subprocess.CompletedProcess([], 0, text, "")):
                st, res = self.call("POST", "/api/v42/path-trace", {"externalHost": "192.0.2.9"})
            self.assertEqual([(h["hop"], h["ip"]) for h in res["hops"]], [(1, "10.99.0.1"), (2, "*"), (3, "192.0.2.9")], system)
        with mock.patch.object(subprocess, "run", side_effect=FileNotFoundError()):
            st, res = self.call("POST", "/api/v42/path-trace", {"externalHost": "192.0.2.9"})
        self.assertEqual((st, res["error_key"]), (400, "v43SecErrCli"))
        st, res = self.call("POST", "/api/v42/path-trace", {"externalHost": " "})
        self.assertEqual((st, res["error_key"]), (400, "v47PtHint"))

    def test_port_map_of_the_containers(self):
        rows = lannoc_containers.build_port_map([
            {"name": "web", "host": "10.99.0.5:2375", "ports": ["8080->80/tcp", "8080->80/tcp", "443/tcp"]},
            {"name": "api", "host": "10.99.0.5:2375", "ports": ["8080->8000/tcp", "53->53/udp"]},
            {"name": "other", "host": "10.99.0.8", "ports": ["8080->80/tcp"]}])
        self.assertEqual([(r["host"], r["port"], r["proto"], r["names"]) for r in rows], [
            ("10.99.0.5", 53, "udp", ["api"]), ("10.99.0.5", 8080, "tcp", ["web", "api"]), ("10.99.0.8", 8080, "tcp", ["other"])])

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

    def test_rack_file_and_numbers(self):
        st, res = self.call("POST", "/api/v24/racks", {"cabinets": [{"kwhPrice": 31, "slots": [{"label": "a", "startU": 1, "watts": float("inf")}]}]})
        self.assertEqual((res["cabinets"][0]["kwhPrice"], res["cabinets"][0]["slots"][0]["watts"]), (31, 0), "31 yen for a kWh; infinite watts would break the file")
        self.assertEqual([p.name for p in self.d.iterdir()], ["rack_cabinets.json"], "no temporary file is left")

    def test_wol_config_and_wake_group(self):
        cfg = {"groups": [{"id": "g1", "name": "Synthetic lab", "macs": ["02-00-00-00-00-aa"], "nodeIds": ["nas", "pc", "missing"]}], "schedules": []}
        st, res = self.call("POST", "/api/v24/wol-automation", cfg)
        self.assertEqual(res["groups"][0]["macs"], ["02:00:00:00:00:AA"])
        st, res = self.call("GET", "/api/v24/wol-automation")
        self.assertEqual(res["groups"][0]["nodeIds"], ["nas", "pc", "missing"])
        st, res = self.call("POST", "/api/v24/wol-automation/wake-group", {"groupId": "g1"})
        self.assertEqual((st, res["sent"], res["failed"]), (200, 4, []))
        self.assertEqual([m[-2:] for m, _ in self.wol_sent], ["AA", "05", "06", "07"], "both addresses of a device with two")
        self.assertEqual({s for _, s in self.wol_sent}, {"10.99.0.0/24"}, "the map's subnet")
        st, res = self.call("POST", "/api/v24/wol-automation/wake-group", {"groupId": "nope"})
        self.assertEqual((st, res["error"]), (404, "Power group not found"))

    def test_wol_refuses_what_cannot_work(self):
        group = lambda *macs: {"groups": [{"id": "g1", "name": "Old", "macs": list(macs)}], "schedules": []}
        sched = lambda **k: {"groups": [], "schedules": [{"id": "s", "mac": "02:00:00:00:00:01", "timeHHMM": "07:30", **k}]}
        for body, key in ((group("nonsense"), "errMac"), (sched(mac="nonsense"), "errMac"), (sched(timeHHMM="25:00"), "errTime"), (sched(timeHHMM=""), "errTime")):
            st, res = self.call("POST", "/api/v24/wol-automation", body)
            self.assertEqual((st, res.get("error_key")), (400, key), body)
        self.assertEqual(list(self.d.iterdir()), [], "nothing was saved")
        # An address saved by an older version stays, so that the rest can be saved. Waking only that is an error.
        lannoc_common.write_json(wake._wol_file(self.d), group("bad"))
        self.assertEqual(self.call("POST", "/api/v24/wol-automation", group("bad"))[0], 200)
        st, res = self.call("POST", "/api/v24/wol-automation/wake-group", {"groupId": "g1"})
        self.assertEqual((st, res["error_key"]), (400, "wolNoneSent"))

    def test_wol_schedules(self):
        t = datetime.datetime(2026, 12, 21, 7, 30, 20).astimezone()  # a Monday
        sent = []

        def send(mac, subnet):
            if mac == "bad":
                raise ValueError("Invalid MAC address")
            sent.append(mac)

        def run(now, *schedules):
            if schedules:
                lannoc_common.write_json(wake._wol_file(self.d), {"groups": [{"id": "g", "macs": [], "nodeIds": ["pc"]}, "junk"], "schedules": list(schedules)})
            sent.clear()
            return wake.evaluate_due_wol_schedules(self.d, TOPO, send, "10.99.0.0/24", now)
        late, day = datetime.timedelta(minutes=4), datetime.timedelta(days=1)
        base = {"id": "s", "name": "n", "mac": "02:00:00:00:00:01", "timeHHMM": "07:30", "days": [0], "enabled": True}
        self.assertEqual([f["sent"] for f in run(t + late, base)], [1], "the scheduler came by late")
        self.assertEqual(run(t + late), [], "once a day")
        self.assertEqual(run(t + day), [], "not on Tuesday")
        self.assertEqual(run(t + datetime.timedelta(minutes=30), base), [], "too late to be wanted")
        self.assertEqual(run(t - late, base), [], "too early")
        self.assertEqual(run(t, {**base, "enabled": False}), [])
        midnight = t.replace(hour=0, minute=1)
        self.assertEqual(len(run(midnight, {**base, "timeHHMM": "23:58", "days": [6]})), 1, "Sunday's schedule just after midnight")
        self.assertEqual(run(midnight), [], "and only once")
        fired = run(t, "junk", {**base, "id": "x", "days": ["mon"]}, {**base, "id": "y", "timeHHMM": None}, {**base, "id": "z", "mac": "bad"}, {**base, "groupId": "g"})
        self.assertEqual([(f["id"], f["sent"], f["failed"]) for f in fired], [("z", 0, ["bad"]), ("s", 3, [])], "a broken entry does not stop the others")
        self.assertEqual([m[-2:] for m in sent], ["01", "06", "07"])
        self.assertEqual(wake.load_wol_config(self.d)["schedules"][-1]["lastSent"], 3)

    def test_new_schedule_waits_for_its_time(self):
        now = datetime.datetime.now().astimezone()
        past = (now - datetime.timedelta(minutes=5)).strftime("%H:%M")
        body = {"groups": [], "schedules": [{"id": "s", "mac": "02:00:00:00:00:01", "timeHHMM": past, "days": [], "enabled": True}]}
        self.assertEqual(self.call("POST", "/api/v24/wol-automation", body)[0], 200)
        self.assertEqual(wake.evaluate_due_wol_schedules(self.d, TOPO, lambda m, s: [], "", now), [], "saved five minutes after its time")
        self.assertEqual(len(wake.evaluate_due_wol_schedules(self.d, TOPO, lambda m, s: [], "", now + datetime.timedelta(days=1))), 1)


class ArpTableTests(unittest.TestCase):
    """What the systems print, with made-up addresses."""
    WINDOWS = """
Interface: 192.0.2.9 --- 0x5
  Internet Address      Physical Address      Type
  192.0.2.1             02-00-00-00-00-01     dynamic
  192.0.2.255           ff-ff-ff-ff-ff-ff     static
  224.0.0.22            01-00-5e-00-00-16     static
"""
    IP_NEIGH = """192.0.2.1 dev eth0 lladdr 02:00:00:00:00:01 REACHABLE
192.0.2.7 dev eth0  FAILED
"""
    ARP_LINUX = """gw (192.0.2.1) at 02:00:00:00:00:01 [ether] on eth0
? (192.0.2.7) at <incomplete> on eth0
"""
    ARP_MACOS = """? (192.0.2.1) at 2:0:0:0:0:1 on en0 ifscope [ethernet]
? (224.0.0.251) at 1:0:5e:0:0:fb on en0 ifscope permanent [ethernet]
"""
    PROC = """IP address       HW type     Flags       HW address            Mask     Device
192.0.2.1        0x1         0x2         02:00:00:00:00:01     *        eth0
192.0.2.7        0x1         0x0         00:00:00:00:00:00     *        eth0
"""

    def test_every_format(self):
        for name in ("WINDOWS", "IP_NEIGH", "ARP_LINUX", "ARP_MACOS", "PROC"):
            self.assertEqual(lannoc_arp_guard._parse_arp(getattr(self, name)), [{"ip": "192.0.2.1", "mac": "02:00:00:00:00:01"}], name)

    def test_linux_without_the_arp_command(self):
        def run(cmd, **_):
            if cmd[0] != "ip":
                raise FileNotFoundError(cmd[0])
            return subprocess.CompletedProcess(cmd, 0, self.IP_NEIGH, "")
        with mock.patch.object(platform, "system", return_value="Linux"), mock.patch.object(subprocess, "run", side_effect=run):
            self.assertEqual(len(lannoc_arp_guard._read_arp_table()), 1)

    def test_nothing_readable_is_not_a_clean_result(self):
        with mock.patch.object(subprocess, "run", side_effect=FileNotFoundError()), mock.patch.object(Path, "read_text", side_effect=FileNotFoundError()):
            self.assertEqual(lannoc_arp_guard.check_arp_dhcp_guard({}, TOPO)["liveArpCount"], 0)

    def test_node_macs(self):
        self.assertEqual(lannoc_common.node_macs({"mac": "02-00-00-00-00-0a / 0200.0000.000b", "macs": ["02:00:00:00:00:0A", None, "x"]}),
                         ["02:00:00:00:00:0A", "02:00:00:00:00:0B"])
        self.assertEqual([lannoc_common.clean_mac(x) for x in ("ff:ff:ff:ff:ff:ff", "00:00:00:00:00:00", "", None, "0123456789")], [""] * 5)


if __name__ == "__main__":
    unittest.main()
