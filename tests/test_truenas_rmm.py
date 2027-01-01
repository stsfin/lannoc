"""Synthetic tests for TrueNAS SCALE hosts in the RMM list (/api/v65/truenas-hosts*)."""
from __future__ import annotations

import _paths  # noqa: F401
import json
import unittest
from unittest import mock

from live_server import LiveServerCase

SYNTHETIC_WS_RESPONSE = {
    "system.info": {
        "hostname": "nas-hq.syn.invalid",
        "version": "TrueNAS-SCALE-25.04.1",
        "uptime_seconds": 93600,
        "cores": 8,
        "physmem": 34359738368,
        "loadavg": [0.42, 0.35, 0.28],
        "system_product": "Synthetic NAS",
        "system_serial": "SYN-NAS-001",
    },
    "pool.query": [
        {
            "id": 1, "name": "tank", "status": "ONLINE", "healthy": True,
            "size": 8000000000000, "allocated": 3200000000000, "free": 4800000000000,
            "scan": {"state": "FINISHED", "errors": 0},
        },
        {
            "id": 2, "name": "backup", "status": "DEGRADED", "healthy": False,
            "size": 4000000000000, "allocated": 3600000000000, "free": 400000000000,
            "scan": {"state": "FINISHED", "errors": 2},
        },
    ],
    "boot.get_state": {
        "name": "boot-pool", "status": "ONLINE", "healthy": True,
        "size": 100000000000, "allocated": 12000000000, "free": 88000000000, "scan": None,
    },
    "app.query": [
        {
            "name": "plex", "state": "RUNNING", "human_version": "1.40.0", "upgrade_available": True,
            "portals": {"Web UI": "http://192.0.2.20:32400"},
            "active_workloads": {"used_ports": [{"container_port": 32400, "protocol": "tcp", "host_ports": [{"host_port": 32400}]}]},
        },
        {"name": "syncthing", "state": "STOPPED", "human_version": "1.27.0", "upgrade_available": False},
    ],
    "disk.query": [
        {"name": "sda", "model": "SynDisk 8TB", "serial": "SD001", "size": 8000000000000, "type": "HDD", "pool": "tank", "temperature": 34},
        {"name": "nvme0n1", "model": "SynNVMe 1TB", "serial": "NV001", "size": 1000000000000, "type": "SSD", "pool": "backup", "temperature": 41},
    ],
    "alert.list": [
        {"level": "CRITICAL", "klass": "VolumeStatus", "formatted": "Pool backup state is DEGRADED", "dismissed": False},
        {"level": "INFO", "klass": "OldAlert", "formatted": "Already dismissed", "dismissed": True},
    ],
    "zfs.snapshot.query": [
        {"name": "tank/data@auto-2026-12-27", "dataset": "tank/data"},
        {"name": "tank/data@auto-2026-12-28", "dataset": "tank/data"},
    ],
    "replication.query": [
        {"id": 1, "name": "Offsite Sync", "direction": "PUSH", "enabled": True, "state": {"state": "FINISHED", "last_snapshot": "tank/data@auto-2026-12-28"}},
    ],
}


class TruenasRmmTests(LiveServerCase):
    def setUp(self) -> None:
        super().setUp()
        import z9_truenas_rmm as tn
        tn._CACHE.clear()
        (self.d / "truenas_hosts.json").unlink(missing_ok=True)

    def test_multi_host_crud_redaction_telemetry_and_offline_fallback(self) -> None:
        import z9_truenas_rmm as tn

        # 1. Add a TrueNAS host
        st, raw, _ = self.raw("POST", "/api/v65/truenas-hosts/save", {
            "name": "Lab TrueNAS",
            "host": "192.0.2.20",
            "apiKey": "1-synthetic-secret-key",
            "customerId": "cust_a",
            "siteName": "HQ Rack",
            "notes": "Top of rack 1",
        })
        self.assertEqual(st, 200, raw)
        saved = json.loads(raw)
        hid = saved["host"]["id"]
        self.assertNotIn("apiKey", saved["host"])
        self.assertTrue(saved["hasApiKey"])

        # 2. List and detail against synthetic WebSocket batch payload
        with mock.patch.object(tn, "_ws_batch_query", return_value=SYNTHETIC_WS_RESPONSE):
            st_l, raw_l, _ = self.raw("GET", "/api/v65/truenas-hosts?refresh=1")
            self.assertEqual(st_l, 200, raw_l)
            listed = json.loads(raw_l)
            self.assertEqual(listed["count"], 1)
            row = listed["hosts"][0]
            self.assertEqual((row["id"], row["online"], row["poolCount"], row["degradedPools"]), (hid, True, 2, 1))
            self.assertEqual(row["formFactor"], "HW")
            self.assertEqual(row["hostname"], SYNTHETIC_WS_RESPONSE["system.info"]["hostname"])
            self.assertEqual((row["appRunning"], row["appTotal"], row["diskCount"], row["alertCount"]), (1, 2, 2, 1))
            self.assertNotIn("1-synthetic-secret-key", raw_l.decode("utf-8"))

            st_d, raw_d, _ = self.raw("GET", f"/api/v65/truenas-hosts/detail?id={hid}")
            self.assertEqual(st_d, 200, raw_d)
            det = json.loads(raw_d)
            self.assertEqual(det["system"]["version"], "TrueNAS-SCALE-25.04.1")
            self.assertEqual(det["system"]["loadavg"], [0.42, 0.35, 0.28])
            self.assertEqual(len(det["pools"]), 2)
            self.assertEqual((det["bootPool"]["name"], det["bootPool"]["usedPct"], det["bootPool"]["healthy"]), ("boot-pool", 12.0, True))
            for odd in (None, [], "x", {}):  # an older TrueNAS, or a key that may not read it
                raw_odd = {**SYNTHETIC_WS_RESPONSE, "boot.get_state": odd}
                with mock.patch.object(tn, "_ws_batch_query", return_value=raw_odd):
                    st_o, body, _ = self.raw("GET", f"/api/v65/truenas-hosts/detail?id={hid}&refresh=1")
                self.assertEqual((st_o, json.loads(body)["bootPool"], len(json.loads(body)["pools"])), (200, None, 2))
            self.assertEqual(len(det["apps"]), 2)
            self.assertEqual(len(det["disks"]), 2)
            self.assertEqual(len(det["alerts"]), 1, "Dismissed alerts must be excluded")
            self.assertEqual(det["snapshots"]["total"], 2)
            self.assertEqual(len(det["replications"]), 1)

        # 3. Partial update preserves API key with __KEEP__
        st_u, raw_u, _ = self.raw("POST", "/api/v65/truenas-hosts/save", {
            "id": hid,
            "name": "Lab TrueNAS Updated",
            "host": "https://192.0.2.20",
            "apiKey": "__KEEP__",
            "siteName": "DC-2",
            "notes": "Updated note",
        })
        self.assertEqual(st_u, 200, raw_u)
        stored = json.loads((self.d / "truenas_hosts.json").read_text(encoding="utf-8"))
        self.assertEqual(stored["hosts"][0]["apiKey"], "1-synthetic-secret-key")
        self.assertEqual(stored["hosts"][0]["siteName"], "DC-2")

        # 4. Offline host fails gracefully without throwing
        with mock.patch.object(tn, "_ws_batch_query", side_effect=OSError("connection refused")), \
             mock.patch.object(tn, "_rest_batch_query", side_effect=OSError("connection refused")):
            st_off, raw_off, _ = self.raw("GET", f"/api/v65/truenas-hosts/detail?id={hid}&refresh=1")
            self.assertEqual(st_off, 200, raw_off)
            off = json.loads(raw_off)
            self.assertFalse(off["online"])
            self.assertIn("connection refused", off["error"])

        # 5. Primary host cannot be deleted via RMM endpoint; extra host deletes cleanly
        self.assertEqual(self.raw("POST", "/api/v65/truenas-hosts/delete", {"id": "tn_primary"})[0], 400)
        self.assertEqual(self.raw("POST", "/api/v65/truenas-hosts/delete", {"id": hid})[0], 200)
        self.assertEqual(json.loads(self.raw("GET", "/api/v65/truenas-hosts")[1])["count"], 0)

    def test_a_virtual_truenas_is_told_from_a_real_one(self):
        import z9_truenas_rmm as tn
        for maker, product, want in (("QEMU", "Standard PC (Q35 + ICH9, 2009)", "VM"), ("VMware, Inc.", "VMware Virtual Platform", "VM"), ("Microsoft Corporation", "Virtual Machine", "VM"),
                                     ("Supermicro", "Super Server", "HW"), (None, "Synthetic NAS", "HW"), (None, None, ""), ("", "", "")):
            self.assertEqual(tn._form_factor({"system_manufacturer": maker, "system_product": product}), want, product)

    def test_virtual_machines_and_containers_of_every_version(self):
        import z9_truenas_rmm as tn
        gib = 1024 ** 3
        vm = {"id": 1, "name": "syn-win", "vcpus": 2, "cores": 2, "threads": 1, "memory": 4096, "status": {"state": "STOPPED", "pid": None},
              "devices": [{"attributes": {"dtype": "DISPLAY", "password": "synthetic-secret"}}]}
        virt = [{"id": "web", "name": "web", "type": "CONTAINER", "status": "RUNNING", "cpu": "2", "memory": 2 * gib, "vnc_password": "synthetic-secret",
                 "aliases": [{"type": "INET", "address": "192.0.2.41"}, {"type": "INET6", "address": "fe80::1"}]},
                {"id": "old-vm", "name": "old-vm", "type": "VM", "status": "ERROR", "cpu": "0-3", "memory": None, "aliases": None}]
        box = {"id": 3, "name": "box", "memory": 512, "cpuset": None, "status": {"state": "RUNNING"}}
        got = tn._guests({"vm.query": [vm, None], "virt.instance.query": virt})
        self.assertEqual([(g["name"], g["kind"], g["state"], g["cores"], g["memoryBytes"], g["ips"]) for g in got],
                         [("web", "container", "RUNNING", 2, 2 * gib, ["192.0.2.41"]), ("old-vm", "vm", "ERROR", None, None, []), ("syn-win", "vm", "STOPPED", 4, 4 * gib, [])])
        self.assertNotIn("synthetic-secret", json.dumps(got))
        self.assertEqual([(g["name"], g["kind"], g["memoryBytes"]) for g in tn._guests({"container.query": [box]})], [("box", "container", 512 * 1024 ** 2)])
        self.assertEqual(tn._guests({"vm.query": []}), [])
        self.assertIsNone(tn._guests({"vm.query": None}), "no answer is not the same as none")
        self.assertEqual(tn._guests({"vm.query": [{}]})[0]["state"], "UNKNOWN")

    def test_cpu_memory_and_cache_from_the_reports(self):
        import z9_truenas_rmm as tn
        gib = 1024 ** 3
        cpu = {"name": "cpu", "legend": ["time", "cpu", "cpu0", "cpu1"], "data": [[100, 90, 90, 90], [160, 37.26, 50, 24], [130, 10, 10, 10]]}
        temp = {"name": "cputemp", "legend": ["time", "cpu0", "cpu1", "cpu"], "data": [[160, 44, 46, 0]]}
        for unit in (1, 1024 ** 2):  # bytes, and the MiB of other versions
            raw = {"reporting.get_data": [cpu, temp, {"name": "memory", "legend": ["time", "available"], "data": [[160, 8 * gib / unit]]},
                                          {"name": "arcsize", "legend": ["time", "size"], "data": [[160, 16 * gib / unit]]}]}
            self.assertEqual(tn._usage(raw, 32 * gib), {"cpuPct": 37.3, "cpuTempC": 45, "memUsedBytes": 24 * gib, "memPct": 75.0, "arcBytes": 16 * gib})
        self.assertEqual(tn._usage({"reporting.netdata_get_data": [cpu]}, 32 * gib)["cpuPct"], 37.3)
        nothing = {"cpuPct": None, "cpuTempC": None, "memUsedBytes": None, "memPct": None, "arcBytes": None}
        for odd in (None, {}, [None], [{"name": "cpu", "legend": None, "data": None}], [{"name": "cpu", "legend": ["time", "cpu"], "data": [[1, None], [None, 2], "x"]}]):
            self.assertEqual(tn._usage({"reporting.get_data": odd}, 32 * gib), nothing, odd)

    def test_snapshots_under_the_new_and_the_old_name(self):
        import z9_truenas_rmm as tn
        host = {"id": "syn", "name": "Syn", "host": "https://192.0.2.20", "customerId": "", "siteName": "", "notes": ""}
        snaps = [{"name": "z/old@a", "dataset": "z/old", "createtxg": "9"}, {"name": "a/new@b", "dataset": "a/new", "createtxg": "120"}]
        for method in ("pool.snapshot.query", "zfs.snapshot.query"):
            got = tn._normalize_detail(host, {method: snaps})["snapshots"]
            self.assertEqual((got["total"], got["latest"], got["more"]), (2, "a/new@b", False))
        self.assertIsNone(tn._normalize_detail(host, {})["snapshots"]["total"], "no answer is not the same as none")
        self.assertEqual(tn._normalize_detail(host, {"pool.snapshot.query": []})["snapshots"]["total"], 0)

    def test_every_disk_shows_its_pool(self):
        import z9_truenas_rmm as tn
        disk = lambda name: {"type": "DISK", "disk": name, "children": []}
        raw = {
            "pool.query": [
                {"name": "tank", "topology": {"data": [{"type": "RAIDZ1", "disk": None, "children": [disk("sda"), disk("sdb"), {"type": "REPLACING", "children": [disk("sdc")]}]}],
                                              "cache": [disk("nvme0n1")], "spare": [disk("sdd")], "log": []}},
                {"name": "scratch", "topology": {"data": [disk("sde")]}},
                {"name": "locked", "topology": None}, None],
            "boot.get_disks": ["sdf"],
            "disk.query": [{"name": n, "pool": p} for n, p in (("sda", None), ("sdb", None), ("sdc", None), ("nvme0n1", None), ("sdd", None),
                                                               ("sde", None), ("sdf", None), ("sdg", None), ("sdh", "told"))],
        }
        host = {"id": "syn", "name": "Syn", "host": "https://192.0.2.20", "customerId": "", "siteName": "", "notes": ""}
        disks = {d["name"]: d["pool"] for d in tn._normalize_detail(host, raw)["disks"]}
        self.assertEqual(disks, {"sda": "tank", "sdb": "tank", "sdc": "tank", "nvme0n1": "tank", "sdd": "tank", "sde": "scratch", "sdf": "boot-pool", "sdg": "", "sdh": "told"})
        for odd in (None, {}, "no", [None, {"name": "x", "topology": {"data": "no"}}]):
            self.assertEqual(tn._pool_of_disks({"pool.query": odd, "boot.get_disks": odd if isinstance(odd, str) else None}), {})

    def test_alerts_written_in_html_become_lines_of_text(self):
        from z9_truenas_rmm import _alert_text
        self.assertEqual(
            _alert_text("Pool tank state is DEGRADED: One or more devices has experienced an error.<br>The following devices are not "
                        "healthy:<ul><li>Disk MODEL-1 SERIAL-1 is DEGRADED</li><li>Disk MODEL-2 is &lt;FAULTED&gt;</li></ul>"),
            "Pool tank state is DEGRADED: One or more devices has experienced an error.\nThe following devices are not healthy:\n"
            "• Disk MODEL-1 SERIAL-1 is DEGRADED\n• Disk MODEL-2 is <FAULTED>")
        self.assertEqual(_alert_text("Updates are available for 2 applications: a, b"), "Updates are available for 2 applications: a, b")
        self.assertEqual(_alert_text("Usage 5 < 10 and 12 > 10"), "Usage 5 < 10 and 12 > 10")
        self.assertEqual(_alert_text(""), "")

    def test_validation_and_customer_scope(self) -> None:
        import z9_rmm_agent as rmm
        import z9_truenas_rmm as tn

        self.assertEqual(self.raw("POST", "/api/v65/truenas-hosts/save", {"name": "Bad"})[0], 400)
        self.assertEqual(self.raw("POST", "/api/v65/truenas-hosts/save", {"host": "192.0.2.30"})[0], 400)

        rmm.save_user_group(self.d, {"id": "ugrp_tn_a", "name": "Tech A", "customer_ids": ["cust_a"], "permissions": {"rmm_view": True, "rmm_agent_admin": True}})
        hid_b = json.loads(self.raw("POST", "/api/v65/truenas-hosts/save", {
            "name": "Cust B NAS", "host": "192.0.2.31", "apiKey": "1-key-b", "customerId": "cust_b",
        })[1])["host"]["id"]

        with mock.patch.object(tn, "_ws_batch_query", return_value=SYNTHETIC_WS_RESPONSE):
            st_l, raw_l, _ = self.raw("GET", "/api/v65/truenas-hosts", headers={"X-Z9-Rmm-Group": "ugrp_tn_a"})
            self.assertEqual(st_l, 200)
            self.assertEqual(json.loads(raw_l)["count"], 0)
            st_d, _, _ = self.raw("GET", f"/api/v65/truenas-hosts/detail?id={hid_b}", headers={"X-Z9-Rmm-Group": "ugrp_tn_a"})
            self.assertEqual(st_d, 403)

    def test_a_role_limited_to_customers_leaves_the_others_alone(self) -> None:
        import z9_rmm_agent as rmm
        import z9_truenas_rmm as tn
        rmm.save_user_group(self.d, {"id": "ugrp_syn_a", "name": "A", "customer_ids": ["cust-a"], "permissions": {"rmm_view": True, "rmm_agent_admin": True}})
        hid = tn.save_truenas_host(self.d, {"name": "B nas", "host": "https://192.0.2.10", "apiKey": "synthetic", "customerId": "cust-b"})["host"]["id"]
        as_a = {"X-Z9-Rmm-Group": "ugrp_syn_a"}
        moved = {"id": hid, "host": "https://192.0.2.99", "apiKey": "__KEEP__", "customerId": "cust-a"}
        with mock.patch.object(tn, "fetch_truenas_host_detail", side_effect=AssertionError("asked")):
            for method, path, body in (("POST", "save", moved), ("POST", "delete", {"id": hid})):
                self.assertEqual(self.call(method, f"/api/v65/truenas-hosts/{path}", body, headers=as_a)[0], 403, path)
        self.assertEqual([(h["host"], h["customerId"]) for h in tn._load_store(self.d)["hosts"] if h["id"] == hid], [("https://192.0.2.10", "cust-b")])

    def test_a_saved_key_does_not_go_to_another_address(self) -> None:
        import z9_truenas_rmm as tn
        hid = tn.save_truenas_host(self.d, {"name": "nas", "host": "https://192.0.2.10", "apiKey": "synthetic"})["host"]["id"]
        self.assertTrue(tn.save_truenas_host(self.d, {"id": hid, "name": "renamed", "host": "https://192.0.2.10", "apiKey": "__KEEP__"})["ok"])
        self.assertEqual(tn.save_truenas_host(self.d, {"id": hid, "host": "https://192.0.2.99", "apiKey": "__KEEP__"})["error_key"], "tnErrKey")


if __name__ == "__main__":
    unittest.main()
