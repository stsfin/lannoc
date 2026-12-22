"""The /api/v52 probe and NetBrain routes (lannoc_probe_netbrain), the /api/v24 container routes (lannoc_containers) and
the /api/v24 mesh ping, iperf3 and expiry calendar routes (lannoc_network_tools), through the router, against synthetic data
in both directions. Pings, container APIs and iperf3 are stubbed: nothing leaves the machine."""
import _paths  # noqa: F401
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

import lannoc_containers as containers
import lannoc_network_tools as nettools
import lannoc_probe_netbrain as probes
import lannoc_router


class FakeHttp:
    def __init__(self, body=None):
        self.sent = []
        self.raw = []
        self._body = body
        self.headers = {}

    def _send_json(self, status, payload):
        self.sent.append((int(status), payload))

    def _send_bytes(self, status, content_type, data, headers=None):
        self.raw.append((int(status), content_type, data, headers or {}))

    def _read_json_body(self, allow_empty=True):
        if self._body is None and not allow_empty:
            raise ValueError("Empty request body")
        return self._body


class ProbeContainerNetToolsRouteTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="z9_v52_v24_")
        self.addCleanup(tmp.cleanup)
        self.d = Path(tmp.name)
        self.app = self.d / "app"
        (self.app / "modules" / "rmm").mkdir(parents=True)
        self.saved = {}
        self.writes = 0
        self.topo = {"meta": {"version": 3}, "nodes": [
            {"id": "wan", "label": "Synthetic WAN", "category": "wan", "ip": "10.98.0.254"},
            {"id": "gw", "label": "Synthetic router", "category": "router", "ip": "10.98.0.1"},
            {"id": "dev", "label": "Mystery box", "category": "unknown", "ip": "10.98.0.9"},
        ], "links": []}
        self.saved_topos = []
        self.scan_lock = threading.Lock()
        self.locked_during_save = []

        def update(mut):
            cur = dict(self.saved)
            res = mut(cur)
            self.saved = cur
            self.writes += 1
            return res

        def save_topology(topo):
            self.locked_during_save.append(self.scan_lock.locked())
            self.saved_topos.append(topo)
        self.pinged = []

        def ping_one(ip):
            self.pinged.append(ip)
            return ip, 2
        self.router = lannoc_router.Router(data_dir=lambda: self.d, module_enabled=lambda d, key: True, services={
            "read_settings": lambda: dict(self.saved), "update_settings": update, "load_topology": lambda: self.topo,
            "save_topology": lambda: save_topology, "scan_lock": lambda: self.scan_lock, "app_dir": lambda: self.app,
            "local_ai": lambda: {}, "raw_integrations": lambda: {"truenasHost": "10.98.0.20", "truenasApiKey": "synthetic-key"},
            "ping_one": lambda: ping_one, "is_wan_node": lambda: (lambda n: n.get("category") == "wan"),
        })
        for mod in (probes, containers, nettools):
            self.router.add(mod)

    def call(self, method, path, body=None):
        http = FakeHttp(body)
        self.assertTrue(self.router.dispatch(http, method, path, {}), path)
        return (http.raw[-1] if http.raw else http.sent[-1])

    def test_route_counts(self):
        self.assertEqual([len(probes.ROUTES), len(containers.ROUTES), len([r for r in nettools.ROUTES if r[1].startswith("/api/v24/")])], [12, 3, 3])

    def _registered_probe(self):
        st, res = self.call("POST", "/api/v52/probe/enroll-token", {"siteName": "Synthetic branch", "subnet": "10.97.0.0/24", "ttlSec": 5})
        self.assertEqual((st, res["expiresInSec"]), (200, 60), "TTL is at least a minute")
        st, res = self.call("GET", "/api/v52/probe/list")
        self.assertEqual(res["activeEnrollTokens"][0]["siteName"], "Synthetic branch")
        with self.assertRaises(PermissionError):
            probes.register_probe(self.d, {"enrollToken": "lnen_wrong"})
        tok = probes.create_enrollment_token(self.d, site_name="Synthetic branch")["enrollToken"]
        reg = probes.register_probe(self.d, {"enrollToken": tok, "hostname": "probe-1"}, source_ip="127.0.0.1")
        return reg["probeId"]

    def test_probe_lifecycle(self):
        pid = self._registered_probe()
        st, res = self.call("GET", "/api/v52/probe/list")
        self.assertEqual([p["id"] for p in res["probes"]], [pid])
        st, res = self.call("POST", "/api/v52/probe/update", {"probeId": pid, "siteName": "Renamed site", "notes": "synthetic"})
        self.assertEqual((st, res["siteName"]), (200, "Renamed site"))
        st, res = self.call("POST", "/api/v52/probe/update", {"probeId": "nope"})
        self.assertEqual((st, res["error"]), (400, "Probe not found"))
        st, res = self.call("POST", "/api/v52/probe/import", {"probeId": pid})
        self.assertEqual((st, res["version"]), (200, 4))
        self.assertEqual(self.locked_during_save, [True], "the map is saved while the scan lock is held")
        st, res = self.call("POST", "/api/v52/probe/import", {"probeId": "nope"})
        self.assertEqual(st, 400)
        self.assertEqual(len(self.saved_topos), 1, "nothing saved when the import fails")
        st, res = self.call("POST", "/api/v52/probe/revoke", {"probeId": pid})
        self.assertTrue(res["revoked"])
        st, res = self.call("GET", "/api/v52/probe/list")
        self.assertTrue(res["probes"][0]["revoked"])
        st, res = self.call("POST", "/api/v52/probe/revoke", {"probeId": pid, "delete": True})
        self.assertEqual(res["deleted"], 1)

    def test_probe_script_download(self):
        st, res = self.call("GET", "/api/v52/probe/script")
        self.assertEqual((st, res["error"]), (404, "lannoc-agent.py not found"))
        (self.app / "modules" / "rmm" / "lannoc-agent.py").write_bytes(b"print('synthetic agent')\n")
        st, ctype, data, headers = self.call("GET", "/api/v52/probe/script")
        self.assertEqual((st, ctype, data), (200, "text/x-python; charset=utf-8", b"print('synthetic agent')\n"))
        self.assertEqual(headers["Content-Disposition"], 'attachment; filename="lannoc-agent.py"')

    def test_netbrain(self):
        st, res = self.call("GET", "/api/v52/netbrain/config")
        self.assertTrue(res["config"]["enabled"])
        st, res = self.call("POST", "/api/v52/netbrain/config", {"minConfidence": 5, "sidecarUrl": "http://127.0.0.1:1/"})
        self.assertEqual((res["config"]["minConfidence"], res["config"]["sidecarUrl"]), (30, "http://127.0.0.1:1"))
        st, res = self.call("GET", "/api/v52/netbrain/config")
        self.assertEqual(res["config"]["minConfidence"], 30)
        st, res = self.call("GET", "/api/v52/netbrain/analyze")
        self.assertEqual((st, res["config"]["minConfidence"]), (200, 30))
        st, res = self.call("POST", "/api/v52/netbrain/apply", {"nodeId": "dev", "category": "iot"})
        self.assertEqual((st, res["category"], res["version"]), (200, "iot", 4))
        self.assertEqual(self.topo["nodes"][2]["category"], "iot")
        self.assertEqual(self.locked_during_save, [True])
        st, res = self.call("POST", "/api/v52/netbrain/apply", {"nodeId": "dev", "category": "toaster"})
        self.assertEqual(st, 400)
        self.assertEqual(len(self.saved_topos), 1)

    def test_containers(self):
        with mock.patch.object(containers, "fetch_docker_containers", return_value={"ok": True, "containers": []}) as dk, \
             mock.patch.object(containers, "fetch_k8s_pods", return_value={"ok": True, "pods": []}) as k8s, \
             mock.patch.object(containers, "fetch_truenas_apps", return_value={"ok": True, "apps": []}) as tn:
            st, res = self.call("POST", "/api/v24/containers/config", {"dockerUrl": " tcp://127.0.0.1:2375 ", "k8sEnabled": False, "k8sToken": "synthetic-token"})
            self.assertEqual((st, res), (200, {"ok": True}))
            self.assertEqual(self.saved["containers"]["k8sToken"], "synthetic-token")
            st, res = self.call("POST", "/api/v24/containers/config", {"dockerUrl": "tcp://127.0.0.1:2375", "k8sEnabled": False})
            self.assertEqual(self.saved["containers"]["k8sToken"], "synthetic-token", "an empty token keeps the saved one")
            st, res = self.call("GET", "/api/v24/containers")
        self.assertEqual(dk.call_args.args, ("tcp://127.0.0.1:2375",))
        k8s.assert_not_called()
        self.assertEqual(tn.call_args.args, ("10.98.0.20", "synthetic-key"))
        self.assertEqual((res["kubernetes"]["disabled"], res["config"]["hasK8sToken"], res["config"]["truenasConfigured"]), (True, True, True))
        self.assertNotIn("synthetic-token", str(res))

    def test_mesh_ping_iperf3_and_expiry(self):
        st, res = self.call("POST", "/api/v24/perf/mesh-ping", {"samples": 1})
        self.assertEqual(st, 200)
        self.assertNotIn("10.98.0.254", self.pinged, "the WAN node is left out")
        self.assertIn("10.98.0.9", self.pinged)
        self.pinged.clear()
        st, res = self.call("POST", "/api/v24/perf/mesh-ping", {"targets": [{"id": "x", "label": "x", "ip": "10.98.0.50"}], "samples": 1})
        self.assertEqual(set(self.pinged), {"10.98.0.50"})
        st, res = self.call("POST", "/api/v24/perf/iperf3", {"target": "-oops"})
        self.assertEqual((st, res["error"]), (200, "Invalid target IP or hostname"))
        st, res = self.call("GET", "/api/v24/expiry-calendar")
        self.assertEqual((st, res["ok"]), (200, True))
        self.assertIsInstance(res["events"], list)


if __name__ == "__main__":
    unittest.main()
