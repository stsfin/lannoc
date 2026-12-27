"""Tests for power actions, SSDP, storage health, service checks, config backups, post-mortems, self-healing, internet lines and custom fields."""
from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import sys
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
for sub in ("core", "map", "automation", "security", "rmm", "integrations", "iot"):
    sys.path.insert(0, str(ROOT / "modules" / sub))

import lannoc_config_backup
import lannoc_custom_fields
import lannoc_digest
import lannoc_multi_wan
import lannoc_postmortems
import lannoc_power_actions
import lannoc_prometheus_metrics
import lannoc_self_healing
import lannoc_services
import lannoc_ssdp_discovery
from lannoc_common import KeyedError


class PowerDiscoveryAndBackupTests(unittest.TestCase):
    def test_windows_power_action_accepts_hostname_and_rejects_shell_chars(self):
        with mock.patch.object(lannoc_power_actions, "run_with_password") as run_mock:
            lannoc_power_actions.remote_power_action("windows", "win-srv01.lan.local", "reboot", user="admin", secret="pw")
            run_mock.assert_called_once()
            self.assertEqual(run_mock.call_args[0][0], "win-srv01.lan.local")
        with self.assertRaises(ValueError):
            lannoc_power_actions.remote_power_action("windows", "bad;host", "reboot", user="admin", secret="pw")

    def test_ssdp_linux_enumerates_interfaces_when_gethostbyname_is_loopback(self):
        fake_ip_out = "2: eth0    inet 192.168.50.2/24 brd 192.168.50.255 scope global eth0\n3: eth1    inet 198.51.100.5/24 scope global eth1\n"
        with mock.patch.object(lannoc_ssdp_discovery.os, "name", "posix"), \
             mock.patch.object(lannoc_ssdp_discovery.socket, "gethostbyname_ex", return_value=("box", [], ["127.0.1.1"])), \
             mock.patch.object(lannoc_ssdp_discovery.subprocess, "check_output", return_value=fake_ip_out):
            ips = lannoc_ssdp_discovery._local_ipv4_addresses()
        self.assertEqual(ips, {"192.168.50.2", "198.51.100.5"})

    def test_prometheus_and_digest_agree_on_pool_health(self):
        topo = {
            "nodes": [
                {
                    "id": "nas1",
                    "label": "NAS-1",
                    "online": True,
                    "metrics": {
                        "pools": [
                            {"name": "tank", "status": "HEALTHY", "healthy": True, "freeBytes": 1000},
                            {"name": "empty", "status": "", "freeBytes": 500},
                            {"name": "bad", "status": "DEGRADED", "healthy": False, "freeBytes": 100},
                        ]
                    },
                }
            ]
        }
        prom = lannoc_prometheus_metrics.format_prometheus_metrics(topo)
        self.assertIn('pool="tank"} 1', prom)
        self.assertIn('pool="empty"} 1', prom)
        self.assertIn('pool="bad"} 0', prom)
        dig = lannoc_digest.digest_facts(topo)
        self.assertEqual(len(dig["pools"]), 1)
        self.assertIn("bad", dig["pools"][0])

    def test_services_probe_skips_remote_site_agent_nodes(self):
        import time
        topo = {
            "nodes": [
                {"id": "remote1", "label": "RemoteBox", "online": True, "ips": ["192.168.50.99"], "ports": [80], "agentSeen": time.time()},
            ]
        }
        with mock.patch.object(lannoc_services, "_tcp_port_open") as tcp_mock, \
             mock.patch.object(lannoc_services, "_probe_service") as probe_mock:
            lannoc_services.probe_topology_services(topo, deep=True)
            lannoc_services.probe_topology_services(topo, deep=False)
            tcp_mock.assert_not_called()
            probe_mock.assert_not_called()

    def test_config_backup_dedup_and_truncation_flag(self):
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            r1 = lannoc_config_backup.save_snapshot(d, "sw1", "line1\nline2\n", ts="2026-01-01T00:00:00Z", dedup=True)
            r2 = lannoc_config_backup.save_snapshot(d, "sw1", "line1\nline2\n", ts="2026-01-01T00:00:00Z", dedup=True)
            self.assertTrue(r1["ok"] and r2["ok"] and r2.get("duplicate"))
            self.assertEqual(len(lannoc_config_backup.list_snapshots(d, "sw1")), 1)
            # Single big snapshot > 120 lines reports truncated=True
            big = "\n".join(f"cfg line {i}" for i in range(150))
            lannoc_config_backup.save_snapshot(d, "sw2", big)
            res = lannoc_config_backup.list_and_diff_configs(d, "sw2")
            self.assertTrue(res["truncated"])
            self.assertEqual(res["totalLines"], 150)

    def test_postmortem_neutral_fallback_and_neighbor_status(self):
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            topo = {
                "nodes": [
                    {"id": "sw1", "label": "CoreSW", "ips": ["192.168.50.2"], "online": False},
                    {"id": "srv1", "label": "AppSrv", "ips": ["192.168.50.10"], "online": True},
                ],
                "links": [{"from": "sw1", "to": "srv1"}],
            }
            # Without device: must not blame "WAN / Core Gateway"
            r_no_dev = lannoc_postmortems.generate_postmortem({}, topo, d, {"title": "Test"})
            self.assertNotIn("WAN / Core Gateway", r_no_dev["postmortem"]["markdown"])
            # With device: neighbor shows its actual online status
            r_dev = lannoc_postmortems.generate_postmortem({}, topo, d, {"title": "Test", "nodeId": "sw1"})
            self.assertIn("AppSrv (192.168.50.10, online)", r_dev["postmortem"]["markdown"])

    def test_self_healing_rejects_unmapped_target(self):
        topo = {"nodes": [{"id": "n1", "label": "Router", "ips": ["192.168.50.1"]}]}
        self.assertTrue(lannoc_self_healing._target_on_map(topo, "192.168.50.1"))
        self.assertTrue(lannoc_self_healing._target_on_map(topo, "Router"))
        self.assertFalse(lannoc_self_healing._target_on_map(topo, "ghost-device"))

    def test_multi_wan_rejects_interface_name_on_windows(self):
        with mock.patch.object(lannoc_multi_wan.os, "name", "nt"):
            with self.assertRaises(KeyedError) as ctx:
                lannoc_multi_wan.save_multi_wan_config({}, {"isps": [{"name": "Fiber", "probeHost": "1.1.1.1", "sourceBind": "eth0"}]})
            self.assertEqual(ctx.exception.key, "mwErrWinBindIp")
            # IP address is accepted on Windows
            cfg = lannoc_multi_wan.save_multi_wan_config({}, {"isps": [{"name": "Fiber", "probeHost": "1.1.1.1", "sourceBind": "192.168.50.5"}]})
            self.assertEqual(cfg["isps"][0]["sourceBind"], "192.168.50.5")

    def test_custom_field_delete_removes_def_and_values(self):
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            lannoc_custom_fields.save_custom_field_def(d, {"key": "rack_tag", "label": "Rack Tag", "scope": "asset", "field_type": "text"})
            lannoc_custom_fields.set_custom_field_values(d, "asset", "ag1", {"rack_tag": "R1-U4"})
            res = lannoc_custom_fields.delete_custom_field_def(d, "asset", "rack_tag")
            self.assertTrue(res["ok"] and res["deleted"])
            vals = lannoc_custom_fields.get_custom_field_values(d, "asset", "ag1")
            self.assertEqual(vals["defs"], [])
            self.assertNotIn("rack_tag", vals["values"])


if __name__ == "__main__":
    unittest.main()
