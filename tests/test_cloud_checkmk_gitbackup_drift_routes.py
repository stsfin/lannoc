"""Batch 18 routes through the router, against synthetic data in both directions: Checkmk, Azure, fiber ONT, AWS /
Cloudflare, Git backup, incidents, config drift, multi-WAN and ISP SLA. Every outside call is stubbed."""
import _paths  # noqa: F401
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

import azure_client
import checkmk_client
import fiber_ont_client
import lannoc_port_baseline
import lannoc_vlan_audit
import lannoc_isp_uptime
import lannoc_cloud_accounts
import lannoc_config_drift
import lannoc_git_backup
import lannoc_incident_log
import lannoc_isp_evidence
import lannoc_multi_wan
import lannoc_public_ip
import lannoc_router
from lannoc_backup import BackupManager

MODS = (checkmk_client, azure_client, fiber_ont_client, lannoc_cloud_accounts, lannoc_public_ip, lannoc_git_backup, lannoc_incident_log,
        lannoc_config_drift, lannoc_isp_evidence, lannoc_multi_wan, lannoc_isp_uptime, lannoc_vlan_audit, lannoc_port_baseline)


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


class Batch18RouteTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="z9_b18_")
        self.addCleanup(tmp.cleanup)
        self.d = Path(tmp.name)
        self.saved = {}
        self.writes = 0
        self.topo = {"meta": {"subnet": "10.96.0.0/24"}, "networks": [{"cidr": "10.97.0.0/24"}],
                     "nodes": [{"id": "gw", "label": "Synthetic router", "ip": "10.96.0.1", "category": "router"}], "links": []}
        self.saved_topos = []
        self.history = {"samples": [], "events": []}

        def update(mut):
            cur = dict(self.saved)
            res = mut(cur)
            self.saved = cur
            self.writes += 1
            return res
        # The real backup class: a stand-in with a made-up method once hid that no backup was ever made.
        self.backups = BackupManager(self.d / "backups")
        self.router = lannoc_router.Router(data_dir=lambda: self.d, module_enabled=lambda d, key: True, services={
            "read_settings": lambda: dict(self.saved), "update_settings": update, "load_topology": lambda: self.topo,
            "save_topology": lambda: self.saved_topos.append, "history_payload": lambda: self.history, "backups": lambda: self.backups,
            "scan_lock": threading.Lock, "forget_new_macs_on_map": lambda: lambda topo: None,
        })
        for mod in MODS:
            self.router.add(mod)

    def call(self, method, path, body=None, qs=None):
        http = FakeHttp(body)
        self.assertTrue(self.router.dispatch(http, method, path, qs or {}), path)
        return http.sent[-1]

    def test_route_counts(self):
        prefixes = ("/api/v59/checkmk", "/api/v31/azure", "/api/v32/fiber", "/api/v33/cloud", "/api/v36/git-backup",
                    "/api/v28/incidents", "/api/v44/config-drift", "/api/v55/multi-wan", "/api/v25/isp-sla")
        found = {(r[0], r[1]) for mod in MODS for r in mod.ROUTES if r[1].startswith(prefixes)}
        self.assertEqual(len(found), 34)

    def test_checkmk(self):
        st, res = self.call("POST", "/api/v59/checkmk/config", {"enabled": True, "url": "http://127.0.0.1:1/", "site": "syn", "username": "auto", "secret": "SYN-CMK"})
        self.assertEqual((st, res["config"]["has_secret"], "secret" in res["config"]), (200, True, False))
        self.assertEqual(self.saved["checkmk"]["secret"], "SYN-CMK")
        self.call("POST", "/api/v59/checkmk/config", {"enabled": True, "url": "http://127.0.0.1:1/", "site": "syn", "username": "auto"})
        self.assertEqual(self.saved["checkmk"]["secret"], "SYN-CMK", "an empty secret keeps the saved one")
        with mock.patch.object(checkmk_client, "fetch_checkmk_summary", return_value={"ok": True, "problems": []}) as f:
            st, res = self.call("GET", "/api/v59/checkmk/status")
        self.assertEqual(f.call_args.args[0]["secret"], "SYN-CMK")
        self.assertNotIn("SYN-CMK", str(res))
        with mock.patch.object(checkmk_client, "test_checkmk_connection", return_value={"ok": True}) as t:
            st, res = self.call("POST", "/api/v59/checkmk/test", {"url": "http://127.0.0.1:2", "site": ""})
            self.assertEqual((st, res["error_key"], t.called), (400, "errSecretNewAddress", False), "the saved secret goes nowhere else")
            st, res = self.call("POST", "/api/v59/checkmk/test", {"url": "http://127.0.0.1:2", "site": "", "secret": "SYN-NEW"})
        self.assertEqual((st, t.call_args.args[0]["url"], t.call_args.args[0]["secret"]), (200, "http://127.0.0.1:2", "SYN-NEW"))
        with mock.patch.object(checkmk_client, "acknowledge_checkmk_problem", return_value={"ok": True}) as ack:
            st, _ = self.call("POST", "/api/v59/checkmk/acknowledge", {"host_name": "gw", "service": "CPU"})
        self.assertEqual((st, ack.call_args.args[1], ack.call_args.kwargs["comment"]), (200, "gw", ""))
        with mock.patch.object(checkmk_client, "schedule_checkmk_downtime", return_value={"ok": True}) as dt:
            self.call("POST", "/api/v59/checkmk/downtime", {"host_name": "gw", "duration_min": "30"})
        self.assertEqual(dt.call_args.kwargs["duration_min"], 30)
        st, res = self.call("POST", "/api/v59/checkmk/downtime", None)
        self.assertEqual(st, 400)

    def test_azure_and_cloud(self):
        st, res = self.call("POST", "/api/v31/azure/config", {"enabled": True, "tenantId": "t1", "clientId": "c1", "clientSecret": "SYN-AZ"})
        self.assertTrue(res["config"]["hasSecret"])
        self.assertNotIn("SYN-AZ", str(res))
        st, res = self.call("GET", "/api/v31/azure/config")
        self.assertEqual(res["config"]["tenantId"], "t1")
        with mock.patch.object(azure_client, "fetch_azure_overview", return_value={"vnets": []}) as ov:
            st, res = self.call("GET", "/api/v31/azure")
        self.assertEqual((res, ov.call_args.kwargs["local_cidrs"]), ({"ok": True, "vnets": []}, ["10.96.0.0/24", "10.97.0.0/24"]))
        with mock.patch.object(azure_client, "fetch_azure_overview", side_effect=azure_client.KeyedError("azureErrNoSub", "synthetic")):
            st, res = self.call("GET", "/api/v31/azure", qs={"fresh": ["1"]})
        self.assertEqual((st, res["ok"], res["error_key"]), (200, False, "azureErrNoSub"))
        with mock.patch.object(azure_client, "test_azure_connection", return_value={"ok": True}) as t:
            self.call("POST", "/api/v31/azure/test", {"subscriptionId": "s9"})
        self.assertEqual((t.call_args.args[0]["clientSecret"], t.call_args.args[0]["subscriptionId"]), ("SYN-AZ", "s9"))
        st, res = self.call("POST", "/api/v33/cloud/config", {"cloudflare": {"enabled": True, "apiToken": "SYN-CF"}})
        self.assertTrue(res["config"]["cloudflare"]["hasToken"])
        with mock.patch.object(lannoc_cloud_accounts, "fetch_aws_overview", return_value={"ok": True}) as aws, \
                mock.patch.object(lannoc_cloud_accounts, "fetch_cloudflare_overview", return_value={"ok": True}) as cf:
            st, res = self.call("GET", "/api/v33/cloud")
        self.assertEqual(aws.call_args.kwargs["local_cidrs"], ["10.96.0.0/24", "10.97.0.0/24"])
        self.assertEqual(cf.call_args.args[0]["apiToken"], "SYN-CF")
        st, res = self.call("GET", "/api/v33/cloud/config")
        self.assertNotIn("SYN-CF", str(res))

    def test_fiber(self):
        self.call("POST", "/api/v32/fiber/config", {"enabled": True, "host": "127.0.0.1", "password": "SYN-ONT"})
        st, res = self.call("GET", "/api/v32/fiber/config")
        self.assertEqual((res["config"]["host"], res["config"]["hasPassword"]), ("127.0.0.1", True))
        with mock.patch.object(fiber_ont_client, "probe_fiber_ont", return_value={"ok": False}) as probe:
            st, res = self.call("POST", "/api/v32/fiber/test", {"host": "127.0.0.2"})
            self.assertEqual((res["error_key"], probe.called), ("errSecretNewAddress", False))
            self.call("POST", "/api/v32/fiber/test", {"https": True, "password": "SYN-ONT"})
        self.assertEqual((probe.call_args.args[0]["password"], probe.call_args.args[0]["https"]), ("SYN-ONT", True))
        with mock.patch.object(fiber_ont_client, "fetch_fiber_overview", return_value={"ok": True, "rxDbm": -18.2}):
            st, res = self.call("GET", "/api/v32/fiber")
        self.assertEqual(res["rxDbm"], -18.2)

    def test_git_backup(self):
        st, res = self.call("POST", "/api/v36/git-backup/config", {"enabled": True, "token": "SYN-GIT", "branch": "main"})
        self.assertTrue(res["config"]["hasToken"])
        st, res = self.call("GET", "/api/v36/git-backup/config")
        self.assertNotIn("SYN-GIT", str(res))

        def fake_push(cur, topo, data_dir, reason=""):
            cur["gitBackup"]["lastStatus"] = "ok"
            return {"ok": True, "sha": "abc123"}
        with mock.patch.object(lannoc_git_backup, "push_git_backup", side_effect=fake_push) as push:
            st, res = self.call("POST", "/api/v36/git-backup/push", {})
        self.assertEqual((res["sha"], push.call_args.kwargs["reason"], self.saved["gitBackup"]["lastStatus"]), ("abc123", "Manual backup", "ok"))
        with mock.patch.object(lannoc_git_backup, "test_git_backup", return_value={"ok": True}) as t:
            self.call("POST", "/api/v36/git-backup/test", {"branch": "dev"})
        self.assertEqual(t.call_args.args[1], {"branch": "dev"})
        with mock.patch.object(lannoc_git_backup, "diff_git_backup_commit", return_value={"ok": True, "added": 1}) as diff:
            self.call("POST", "/api/v36/git-backup/diff", {"sha": " abc123 "})
        self.assertEqual(diff.call_args.args[2], "abc123")
        old = {"nodes": [{"id": "old"}], "links": []}
        with mock.patch.object(lannoc_git_backup, "fetch_git_topology_at_sha", return_value=old):
            st, res = self.call("POST", "/api/v36/git-backup/restore", {"sha": "abcdef1234"})
        self.assertEqual((res, self.saved_topos), ({"ok": True, "sha": "abcdef1234", "nodes": 1}, [old]))
        self.assertEqual(len(list((self.d / "backups").iterdir())), 1, "the map of before is on disk")
        self.assertEqual(old["meta"]["version"], 2, "newer than the map that it replaces")
        with mock.patch.object(lannoc_git_backup, "fetch_git_topology_at_sha", return_value=old), \
                mock.patch.object(self.backups, "create_backup", side_effect=OSError("disk full")):
            st, res = self.call("POST", "/api/v36/git-backup/restore", {"sha": "abcdef1234"})
        self.assertEqual((res["ok"], len(self.saved_topos)), (False, 1), "no backup, no restore")

    def test_incidents(self):
        st, res = self.call("POST", "/api/v28/incidents", {"title": "Synthetic outage", "severity": "high"})
        inc = res["incident"]
        st, res = self.call("GET", "/api/v28/incidents")
        self.assertIn(inc["id"], [i["id"] for i in res["incidents"]])
        st, res = self.call("POST", "/api/v28/incidents/close-resolved")
        self.assertIn("closed", res)
        st, res = self.call("POST", "/api/v28/incidents/delete", {"id": inc["id"]})
        self.assertTrue(res["deleted"])
        st, res = self.call("POST", "/api/v28/incidents", None)
        self.assertEqual(st, 400)

    def test_config_drift_writes_settings(self):
        with mock.patch.object(lannoc_config_drift, "run_config_drift_check", side_effect=lambda cur, topo, d: cur.setdefault("drift", "checked") and {"ok": True, "drifted": 0}):
            st, res = self.call("POST", "/api/v44/config-drift/check")
        self.assertEqual((res, self.saved.get("drift")), ({"ok": True, "drifted": 0}, "checked"))
        with mock.patch.object(lannoc_config_drift, "approve_config_baseline", side_effect=RuntimeError("synthetic")):
            st, res = self.call("POST", "/api/v44/config-drift/approve")
        self.assertEqual(st, 400)
        st, res = self.call("GET", "/api/v44/config-drift")
        self.assertEqual(st, 200)

    def test_multi_wan(self):
        st, res = self.call("POST", "/api/v55/multi-wan/config", {"enabled": True})
        self.assertTrue(res["config"]["enabled"])

        def probe(cfg):
            cfg["lastProbeTs"] = "2027-01-01T00:00:00Z"
            return {"ok": True, "probed": 0}
        self.saved["other"] = "kept"
        with mock.patch.object(lannoc_multi_wan, "probe_multi_wan", side_effect=probe):
            st, res = self.call("POST", "/api/v55/multi-wan/probe")
        self.assertEqual((res["probed"], self.saved["multiWan"]["lastProbeTs"], self.saved["other"]), (0, "2027-01-01T00:00:00Z", "kept"))
        st, res = self.call("GET", "/api/v55/multi-wan")
        self.assertEqual(res["config"]["lastProbeTs"], "2027-01-01T00:00:00Z")

    def test_isp_sla(self):
        st, res = self.call("POST", "/api/v25/isp-sla/config", {"ispName": "Synthetic ISP", "planDownMbps": "500", "slaTargetPct": 99.9})
        self.assertEqual(self.saved["ispSla"], {"ispName": "Synthetic ISP", "planDownMbps": 500.0, "planUpMbps": None, "slaTargetPct": 99.9})
        st, res2 = self.call("GET", "/api/v25/isp-sla")
        self.assertEqual((st, {**res, "generatedAt": ""}), (200, {**res2, "generatedAt": ""}))
        st, res = self.call("POST", "/api/v25/isp-sla/config", {"planDownMbps": "fast"})
        self.assertEqual(st, 400)
        self.assertEqual(self.saved["ispSla"]["ispName"], "Synthetic ISP", "a bad value writes nothing")


if __name__ == "__main__":
    unittest.main()
