"""Batch 16 routes through the router, against synthetic data in both directions: /api/v30 Ansible (lannoc_ansible) and
Syncro/Datto (rmm_client), /api/v37 GCP (gcp_client) and quick action (lannoc_docker_actions, lannoc_proxmox), /api/v39 LLDP (lannoc_neighbour_links),
tunnels, port matrix, status page and Uptime Kuma.
Outside calls (GCP, LLDP polling, Docker/Proxmox, Uptime Kuma, Ansible runs) are stubbed: nothing leaves the machine."""
import _paths  # noqa: F401
import tempfile
import threading
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import gcp_client
import lannoc_ansible
import lannoc_ansible_bridge
import lannoc_docker_actions
import lannoc_neighbour_links
import lannoc_port_matrix
import lannoc_proxmox
import lannoc_router
import lannoc_routing_tunnels
import lannoc_status_page
import lannoc_uptime_kuma
import rmm_client


class FakeHttp:
    def __init__(self, body=None):
        self.sent = []
        self._body = body
        self.headers = {}
        self.admin = True

    def _report_admin_ok(self):
        return self.admin

    def _send_json(self, status, payload):
        self.sent.append((int(status), payload))

    def _read_json_body(self, allow_empty=True):
        if self._body is None and not allow_empty:
            raise ValueError("Empty request body")
        return self._body


class Batch16RouteTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="z9_b16_")
        self.addCleanup(tmp.cleanup)
        self.d = Path(tmp.name)
        self.saved = {}
        self.writes = 0
        self.topo = {"nodes": [
            {"id": "sw", "label": "Synthetic switch", "ip": "10.96.0.2", "category": "switch"},
            {"id": "nas", "label": "Synthetic NAS", "ip": "10.96.0.5", "category": "nas"},
        ], "links": [{"from": "sw", "to": "nas", "srcPort": "1", "dstPort": "eth0"}]}
        self.saved_topos = []
        self.scan_lock = threading.Lock()
        self.locked = []

        def update(mut):
            cur = dict(self.saved)
            res = mut(cur)
            self.saved = cur
            self.writes += 1
            return res

        def save_topology(topo):
            self.locked.append(self.scan_lock.locked())
            self.saved_topos.append(topo)
        self.router = lannoc_router.Router(data_dir=lambda: self.d, module_enabled=lambda d, key: True, services={
            "read_settings": lambda: dict(self.saved), "update_settings": update, "load_topology": lambda: self.topo,
            "save_topology": lambda: save_topology, "scan_lock": lambda: self.scan_lock,
            "network_clients": lambda: {"snmp": {"client": SimpleNamespace(community="public", version="v2c", port=161, timeout_sec=1.0)}},
            "home_router": lambda: {"normalize_mac": lambda m: str(m or "").upper()},
        })
        for mod in (lannoc_ansible, lannoc_ansible_bridge, rmm_client, gcp_client, lannoc_neighbour_links, lannoc_routing_tunnels, lannoc_port_matrix,
                    lannoc_status_page, lannoc_uptime_kuma, lannoc_docker_actions, lannoc_proxmox):
            self.router.add(mod)

    def call(self, method, path, body=None, qs=None):
        http = FakeHttp(body)
        self.assertTrue(self.router.dispatch(http, method, path, qs or {}), path)
        return http.sent[-1]

    def test_route_counts(self):
        count = lambda mod, pre: len([r for r in mod.ROUTES if r[1].startswith(pre)])
        self.assertEqual([count(lannoc_ansible, "/api/v30/ansible"), count(lannoc_ansible_bridge, "/api/v30/ansible/bridge"), count(rmm_client, "/api/v30/rmm"), count(gcp_client, "/api/v37/gcp"),
                          count(lannoc_neighbour_links, "/api/v39/"), count(lannoc_routing_tunnels, "/api/v39/"), count(lannoc_port_matrix, "/api/v39/"),
                          count(lannoc_status_page, "/api/v39/"), count(lannoc_uptime_kuma, "/api/v39/"),
                          count(lannoc_docker_actions, "/api/v37/"), count(lannoc_proxmox, "/api/v37/")],
                         [6, 3, 3, 4, 2, 1, 1, 2, 1, 1, 2])

    def test_ansible_playbooks_jobs_and_node_vars(self):
        st, res = self.call("POST", "/api/v30/ansible/playbooks", {"name": "synthetic play!", "content": "- hosts: all\n"})
        self.assertEqual(res["name"], "synthetic_play_.yml")
        st, res = self.call("GET", "/api/v30/ansible/playbooks")
        self.assertIn("synthetic_play_.yml", str(res))
        st, res = self.call("POST", "/api/v30/ansible/playbooks", {"name": "", "content": "x"})
        self.assertEqual(st, 400)
        st, res = self.call("GET", "/api/v30/ansible/jobs", qs={"id": ["job-nope"]})
        self.assertEqual((st, res["error"]), (404, "Job not found"))
        st, res = self.call("GET", "/api/v30/ansible/jobs")
        self.assertEqual((st, res["ok"]), (200, True))
        with mock.patch.object(lannoc_ansible, "run_playbook_async", return_value={"ok": True, "jobId": "job-1"}) as run:
            self.call("POST", "/api/v30/ansible/run", {"playbook": "synthetic_play_.yml", "limit": "nas", "check": True})
        self.assertEqual(run.call_args.args[2:], ("synthetic_play_.yml", "nas", True))
        self.assertIs(run.call_args.args[1], self.topo)
        with mock.patch.object(lannoc_ansible, "run_adhoc_action", return_value={"ok": True}) as adhoc:
            self.call("POST", "/api/v30/ansible/adhoc", {"ip": "10.96.0.5"})
        self.assertEqual(adhoc.call_args.args, ("10.96.0.5", "ping", "", 22))

        st, res = self.call("POST", "/api/v30/ansible/node-vars", {"nodeId": "nas", "user": "ops", "port": 99999, "groups": "lab"})
        self.assertEqual((st, res["error_key"]), (400, "errNumberRange"))
        st, res = self.call("POST", "/api/v30/ansible/node-vars", {"nodeId": "nas", "user": "ops", "port": 2222, "groups": "lab"})
        self.assertEqual(res["ansible"], {"user": "ops", "port": 2222, "connection": "ssh", "groups": "lab"})
        self.assertEqual(self.topo["nodes"][1]["ansible"]["user"], "ops")
        self.assertEqual(self.locked, [True], "saved while the scan lock is held")
        for body, err in (({}, "nodeId is required"), ({"nodeId": "nope"}, "Device not found")):
            st, res = self.call("POST", "/api/v30/ansible/node-vars", body)
            self.assertEqual((st, res["error"]), (400, err))
        self.assertEqual(len(self.saved_topos), 1)

    def test_ansible_bridge(self):
        st, res = self.call("POST", "/api/v30/ansible/bridge/config", {"provider": "jenkins"})
        self.assertEqual((st, self.writes), (400, 0))
        with mock.patch.object(lannoc_ansible_bridge, "fetch_bridge_status", return_value={"ok": True, "configured": True}) as fb:
            st, res = self.call("POST", "/api/v30/ansible/bridge/config", {"provider": "awx", "url": "http://127.0.0.1:1", "token": "synthetic-token"})
            st, res = self.call("POST", "/api/v30/ansible/bridge/config", {"provider": "awx", "url": "http://127.0.0.1:1"})
            st, res = self.call("POST", "/api/v30/ansible/bridge/config", {"provider": "awx", "url": "http://127.0.0.2:1"})
            self.assertEqual((st, res["error_key"]), (400, "errSecretNewAddress"), "the token goes only to the server it was saved for")
        self.assertEqual(self.saved["ansibleBridge"]["token"], "synthetic-token", "an empty token keeps the saved one")
        self.assertEqual(fb.call_args.args[0]["ansibleBridge"]["provider"], "awx")
        st, res = self.call("POST", "/api/v30/ansible/bridge/config", {"provider": "none"})
        self.assertEqual(res["bridge"], {"ok": True, "configured": False, "provider": "none", "config": {"provider": "none", "url": "", "projectId": "1", "hasToken": False}})
        self.assertEqual(self.saved["ansibleBridge"]["token"], "")
        st, res = self.call("GET", "/api/v30/ansible/bridge")
        self.assertFalse(res["configured"])
        self.saved["ansibleBridge"] = {"provider": "semaphore", "url": "http://127.0.0.1:1", "projectId": "1", "token": "synthetic-token"}
        gone = lannoc_ansible_bridge.urllib.error.HTTPError("http://127.0.0.1:1/api/project/1/templates", 404, "Not Found", {}, None)
        with mock.patch.object(lannoc_ansible_bridge, "open_url", side_effect=gone):
            st, res = self.call("GET", "/api/v30/ansible/bridge")
        self.assertEqual((st, res["ok"], res["error_key"], res["error_params"]["status"]), (200, False, "errServiceAnswer", 404))
        with mock.patch.object(lannoc_ansible_bridge, "trigger_bridge_template", return_value={"ok": True}) as tr:
            self.call("POST", "/api/v30/ansible/bridge/trigger", {"templateId": 7})
        self.assertEqual(tr.call_args.args[1], 7)

    def test_rmm_config_keeps_secrets(self):
        with mock.patch.object(rmm_client, "fetch_syncro_msp", return_value={"ok": True}), \
             mock.patch.object(rmm_client, "fetch_datto_rmm", return_value={"ok": True}):
            self.call("POST", "/api/v30/rmm/config", {"syncro": {"url": "synthetic.syncromsp.test", "apiKey": "k1"},
                                                      "datto": {"url": "https://127.0.0.1:1", "apiKey": "k2", "apiSecret": "s2"}})
            st, res = self.call("POST", "/api/v30/rmm/config", {"syncro": {"url": "synthetic.syncromsp.test"}, "datto": {"url": ""}})
        self.assertEqual(self.saved["syncroMsp"]["apiKey"], "k1", "a URL with no new key keeps the old key")
        self.assertEqual(self.saved["dattoRmm"], {"url": "", "apiKey": "", "apiSecret": ""}, "clearing the URL clears the keys")
        with mock.patch.object(rmm_client, "fetch_syncro_msp", return_value={"configured": True}) as sy, \
             mock.patch.object(rmm_client, "fetch_datto_rmm", return_value={"configured": False}):
            self.assertTrue(self.call("GET", "/api/v30/rmm")[1]["syncro"]["ok"], "the answer from saving is still good")
            st, res = self.call("GET", "/api/v30/rmm", qs={"fresh": ["1"]})
        self.assertEqual(sy.call_args.args[0]["syncroMsp"]["apiKey"], "k1")
        self.assertEqual((st, res["syncro"]["configured"], res["datto"]["configured"]), (200, True, False))

    def test_gcp(self):
        st, res = self.call("POST", "/api/v37/gcp/config", {"enabled": True, "projectId": " synthetic-proj ", "authMode": "bogus", "clientSecret": "sec"})
        self.assertEqual((res["config"]["projectId"], res["config"]["authMode"], res["config"]["hasSecret"]), ("synthetic-proj", "oauth", True))
        self.assertNotIn("clientSecret", res["config"])
        self.assertEqual(self.saved["gcp"]["clientSecret"], "sec")
        st, res = self.call("GET", "/api/v37/gcp/config")
        self.assertEqual(res["config"]["projectId"], "synthetic-proj")
        with mock.patch.object(gcp_client, "fetch_gcp_overview", side_effect=RuntimeError("synthetic outage")):
            st, res = self.call("GET", "/api/v37/gcp/overview")
            self.assertEqual((st, res), (200, {"ok": False, "enabled": True, "configured": True, "error": "synthetic outage"}))
            st, res = self.call("POST", "/api/v37/gcp/test", {})
            self.assertEqual((st, res["error"]), (400, "synthetic outage"))
        with mock.patch.object(gcp_client, "fetch_gcp_overview", return_value={"ok": True}) as ov:
            self.call("POST", "/api/v37/gcp/test", {"projectId": "other"})
        self.assertEqual(ov.call_args.args[2], {"projectId": "other"})

    def test_quick_action(self):
        with mock.patch.object(lannoc_docker_actions, "run_docker_quick_action", return_value={"ok": True}) as dk:
            self.call("POST", "/api/v37/quick-action", {"target": "Docker", "action": "RESTART", "container": "web", "host": "127.0.0.1"})
        self.assertEqual(dk.call_args.args, ("web", "restart"))
        self.assertEqual(dk.call_args.kwargs, {"host": "127.0.0.1", "port": 2375})
        self.saved = {"proxmox": {"host": "127.0.0.1"}}
        with mock.patch.object(lannoc_docker_actions, "run_proxmox_quick_action", return_value={"ok": True}) as px:
            self.call("POST", "/api/v37/quick-action", {"target": "proxmox", "action": "start", "node": "pve", "vmid": 101})
        self.assertEqual(px.call_args.args, ({"proxmox": {"host": "127.0.0.1"}}, "pve", "qemu", 101, "start"))
        st, res = self.call("POST", "/api/v37/quick-action", {"target": "toaster"})
        self.assertEqual((st, res["error"]), (400, "target must be docker or proxmox"))

    def test_lldp_tunnels_and_port_matrix(self):
        with mock.patch.object(lannoc_neighbour_links, "discover_lldp_cdp_links", side_effect=RuntimeError("synthetic SNMP timeout")):
            st, res = self.call("GET", "/api/v39/lldp/discover")
        self.assertEqual((st, res["error"]), (400, "synthetic SNMP timeout"))
        st, res = self.call("POST", "/api/v39/lldp/apply", {"links": [{"srcId": "sw", "dstId": "nas"}]})
        self.assertEqual((res.get("added"), self.saved_topos), (0, []), "an existing link is not added or saved")
        self.topo["nodes"].append({"id": "ap", "label": "Synthetic AP", "ip": "10.96.0.7"})
        st, res = self.call("POST", "/api/v39/lldp/apply", {"links": [{"srcId": "sw", "dstId": "ap"}]})
        self.assertEqual((res["added"], len(self.saved_topos)), (1, 1))
        st, res = self.call("GET", "/api/v39/routing-tunnels")
        self.assertEqual(st, 200)
        st, res = self.call("GET", "/api/v39/port-matrix")
        self.assertTrue(res["rows"])
        self.assertNotIn("qr", res["rows"][0])
        st, res = self.call("GET", "/api/v39/port-matrix", qs={"qr": ["1"], "base": ["https://z9.test"]})
        self.assertIn("<svg", res["rows"][0]["qr"])

    def test_status_page_and_kuma(self):
        st, res = self.call("POST", "/api/v39/status-page/config", {"title": " Synthetic status ", "kumaEnabled": True, "maxDevices": 9999})
        self.assertEqual((res["config"]["title"], res["config"]["maxDevices"]), ("Synthetic status", 500))
        st, res = self.call("GET", "/api/v39/status-page/config")
        self.assertEqual(res["config"]["title"], "Synthetic status")
        st, res = self.call("GET", "/api/v39/uptime-kuma")
        self.assertEqual((st, res["configured"]), (200, False), "on but no URL: nothing is fetched")
        with mock.patch.object(lannoc_uptime_kuma, "fetch_uptime_kuma", side_effect=RuntimeError("synthetic")):
            st, res = self.call("GET", "/api/v39/uptime-kuma")
        self.assertEqual((st, res["ok"], res["enabled"], res["error_key"]), (200, False, True, "v60WrFailed"), res)


if __name__ == "__main__":
    unittest.main()
