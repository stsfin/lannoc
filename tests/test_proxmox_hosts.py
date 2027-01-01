"""Proxmox VE nodes in the endpoint list (/api/proxmox-hosts*), against a synthetic cluster and a synthetic single host."""
from __future__ import annotations

import _paths  # noqa: F401
import json

from live_server import LiveServerCase
from synthetic_proxmox import SECRET, TOKEN, WEAK, SyntheticProxmox

CLUSTER = {"name": "Synthetic cluster", "host": "cluster.syn.invalid", "tokenId": TOKEN, "tokenSecret": SECRET, "customerId": "cust_a", "siteName": "HQ"}
SINGLE = {"host": "https://single.syn.invalid:8006/#v1", "tokenId": TOKEN, "tokenSecret": SECRET, "verifyTls": False, "customerId": "cust_b"}


class ProxmoxHostsTests(LiveServerCase):
    def setUp(self) -> None:
        import z9_proxmox_hosts
        self.mod = z9_proxmox_hosts
        z9_proxmox_hosts._CACHE.clear()
        (self.d / "proxmox_hosts.json").unlink(missing_ok=True)
        self.sm._update_settings_and_apply(lambda cur: cur.pop("proxmox", None))
        self.pve = SyntheticProxmox()
        self.pve.__enter__()
        self.addCleanup(self.pve.__exit__)

    def add(self, body: dict) -> str:
        st, res = self.call("POST", "/api/proxmox-hosts/save", body)
        self.assertEqual(st, 200, res)
        return res["id"]

    def rows(self, query: str = "", **kw: object) -> dict[str, dict]:
        st, res = self.call("GET", f"/api/proxmox-hosts{query}", **kw)
        self.assertEqual(st, 200, res)
        self.assertNotIn(SECRET, json.dumps(res))
        return {h["name"]: h for h in res["hosts"]}

    def detail(self, nid: str, query: str = "", **kw: object) -> tuple[int, dict]:
        return self.call("GET", f"/api/proxmox-hosts/detail?id={nid}{query}", **kw)

    def agents(self, *agents: dict) -> None:
        import z9_rmm_store as store
        with store._STATE_LOCK:
            st = store._load_state(self.d)
            st["agents"] = {a["agent_id"]: a for a in agents}
            store._save_state(self.d, st)

    def test_one_address_lists_every_node_of_its_cluster(self) -> None:
        cid = self.add(CLUSTER)
        rows = self.rows()
        self.assertEqual([(n, r["online"], r["host"]) for n, r in rows.items()], [("syn-pve1", True, "192.0.2.31"), ("syn-pve2", True, "192.0.2.32"), ("syn-pve3", False, "192.0.2.33")])
        one = rows["syn-pve1"]
        self.assertEqual((one["id"], one["cluster"], one["version"], one["formFactor"], one["cpuPct"], one["memPct"]), (f"{cid}:syn-pve1", "syn-cluster", "9.1.2", "HW", 21.0, 37.5))
        self.assertEqual((one["guestRunning"], one["guestTotal"]), (2, 3), "a template is no machine")
        self.assertEqual((one["customerId"], one["siteName"], one["alertCount"], rows["syn-pve3"]["alertCount"]), ("cust_a", "HQ", 4, 1), "the same alerts as on its page")
        self.assertEqual((one["updateCount"], rows["syn-pve3"]["updateCount"]), (1, None))
        asked = len(self.pve.asked)
        self.rows()
        self.assertEqual(len(self.pve.asked), asked, "answers are kept for a minute")
        self.rows("?refresh=1")
        self.assertGreater(len(self.pve.asked), asked)

    def test_several_hosts_and_a_cluster_that_is_added_twice(self) -> None:
        self.add(CLUSTER)
        self.add({**CLUSTER, "name": "The same again"})
        self.add(SINGLE)
        rows = self.rows()
        self.assertEqual(sorted(rows), ["pve", "syn-pve1", "syn-pve2", "syn-pve3"])
        self.assertEqual((rows["pve"]["formFactor"], rows["pve"]["connectionHost"], rows["pve"]["verifyTls"], rows["pve"]["guestTotal"]), ("VM", "single.syn.invalid", False, 14))

    def test_the_page_of_a_node(self) -> None:
        cid = self.add(CLUSTER)
        st, d = self.detail(f"{cid}:syn-pve1")
        self.assertEqual(st, 200, d)
        self.assertEqual((d["system"]["cpuModel"], d["system"]["loadavg"]), ("Synthetic CPU 16-Core", [0.52, 0.48, 0.4]))
        self.assertEqual([(g["name"], g["kind"], g["status"], g["cpuPct"]) for g in d["guests"]],
                         [("syn-web", "vm", "running", 5.0), ("syn-dns", "container", "running", 5.0), ("syn-old", "vm", "stopped", None), ("syn-template", "vm", "stopped", None)])
        self.assertEqual([(s["name"], s["usedPct"], s["active"]) for s in d["storages"]], [("local", 12.8, True), ("tank", 90.0, True), ("syn-nfs", None, False), ("unused", None, False)])
        self.assertEqual([(k["name"], k["model"], k["serial"], k["lifePct"]) for k in d["disks"]],
                         [("/dev/nvme0n1", "SynNVMe 1TB", "SYN-NV-1", 7), ("/dev/sda", "ATA SynDisk 8TB", "SYN-SD-1", None), ("/dev/sdb", "SynDisk 8TB", "", None)])
        self.assertEqual((d["updates"][0]["from"], d["updates"][0]["to"], d["tasks"][0]["status"]), ("9.1.2", "9.1.4", "job errors"))
        self.assertEqual([a["key"] for a in d["alerts"]], ["pveAlStorageFull", "pveAlStorageOff", "pveAlWorn", "pveAlDisk"])
        st, off = self.detail(f"{cid}:syn-pve3")
        self.assertEqual((st, off["online"], off["disks"], [a["key"] for a in off["alerts"]]), (200, False, None, ["pveAlNodeOffline"]))
        self.assertEqual(self.detail(f"{cid}:nothing")[0], 404)
        self.assertEqual(self.detail("")[0], 404)

    def test_a_token_without_the_right_role(self) -> None:
        cid = self.add({**CLUSTER, "tokenId": WEAK})
        rows = self.rows()
        self.assertEqual((rows["syn-pve1"]["online"], rows["syn-pve1"]["version"], rows["syn-pve1"]["formFactor"], rows["syn-pve1"]["host"]), (True, "", "", "cluster.syn.invalid"))
        d = self.detail(f"{cid}:syn-pve1")[1]
        self.assertEqual((d["system"], d["storages"], d["disks"], d["updates"], d["tasks"]), (None, None, None, None, None))
        self.assertEqual(len(d["guests"]), 4)

    def test_a_host_that_does_not_answer_keeps_its_rows(self) -> None:
        cid = self.add(CLUSTER)
        self.add({**SINGLE, "tokenSecret": "syn-wrong"})
        rows = self.rows()
        wrong = rows["single.syn.invalid"]  # never reached: one row that says why
        self.assertEqual((wrong["online"], wrong["node"]), (False, ""))
        self.assertTrue(wrong["error_key"])
        self.pve.down.add("cluster.syn.invalid")
        rows = self.rows("?refresh=1")
        self.assertEqual([rows[n]["online"] for n in ("syn-pve1", "syn-pve2", "syn-pve3")], [False] * 3)
        self.assertTrue(rows["syn-pve1"]["error"])
        self.assertEqual(self.detail(f"{cid}:syn-pve1")[1]["guests"], [])

    def test_customer_site_and_notes_of_a_node(self) -> None:
        cid = self.add(CLUSTER)
        nid = f"{cid}:syn-pve2"
        self.assertEqual(self.call("POST", "/api/proxmox-hosts/save-node", {"id": nid, "customerId": "cust_b", "siteName": "Branch", "notes": "Synthetic note"})[0], 200)
        rows = self.rows()
        self.assertEqual((rows["syn-pve2"]["customerId"], rows["syn-pve2"]["siteName"], rows["syn-pve2"]["notes"]), ("cust_b", "Branch", "Synthetic note"))
        self.assertEqual(rows["syn-pve1"]["customerId"], "cust_a")
        self.assertEqual(self.call("POST", "/api/proxmox-hosts/save-node", {"id": nid, "customerId": "", "siteName": ""})[0], 200)
        self.assertEqual((self.rows()["syn-pve2"]["customerId"], self.rows()["syn-pve2"]["notes"]), ("", "Synthetic note"))
        self.assertEqual(self.call("POST", "/api/proxmox-hosts/save-node", {"id": "nothing"})[0], 404)

    def test_the_secret_stays_with_its_host(self) -> None:
        cid = self.add(CLUSTER)
        saved = lambda: next(h for h in json.loads((self.d / "proxmox_hosts.json").read_text("utf-8"))["hosts"] if h["id"] == cid)  # noqa: E731
        self.assertEqual(self.call("POST", "/api/proxmox-hosts/save", {**CLUSTER, "id": cid, "name": "New name", "tokenSecret": ""})[0], 200)
        self.assertEqual((saved()["name"], saved()["tokenSecret"]), ("New name", SECRET))
        st, res = self.call("POST", "/api/proxmox-hosts/save", {**CLUSTER, "id": cid, "host": "elsewhere.syn.invalid", "tokenSecret": ""})
        self.assertEqual((st, res["error_key"]), (400, "pveErrSecret"))
        for change, key in (({"host": ""}, "pveErrHost"), ({"host": "a b"}, "pveErrHost"), ({"tokenId": "root"}, "pveErrToken"), ({"tokenSecret": ""}, "pveErrSecret")):
            st, res = self.call("POST", "/api/proxmox-hosts/save", {**CLUSTER, **change})
            self.assertEqual((st, res["error_key"]), (400, key))
        self.assertEqual(self.call("POST", "/api/proxmox-hosts/save", {**CLUSTER, "id": "pve_gone"})[0], 400)
        self.assertEqual(self.call("POST", "/api/proxmox-hosts/delete", {"id": cid})[0], 200)
        self.assertEqual(self.rows(), {})
        self.assertEqual(self.call("POST", "/api/proxmox-hosts/delete", {"id": cid})[0], 400)

    def test_the_host_of_the_settings_is_listed_too(self) -> None:
        self.assertEqual(self.call("POST", "/api/v37/proxmox/config", {k: SINGLE[k] for k in ("host", "tokenId", "tokenSecret")})[0], 200)
        row = self.rows()["pve"]
        self.assertEqual((row["id"], row["primary"]), ("pve_primary:pve", True))
        self.assertEqual(self.call("POST", "/api/proxmox-hosts/save-node", {"id": "pve_primary:pve", "notes": "Synthetic"})[0], 200)
        self.assertEqual(self.rows()["pve"]["notes"], "Synthetic")
        self.assertEqual(self.call("POST", "/api/proxmox-hosts/delete", {"id": "pve_primary"})[1]["error_key"], "epErrGone")

    def test_a_node_with_an_agent_is_known_as_that_endpoint(self) -> None:
        self.addCleanup(self.agents)
        self.agents({"agent_id": "ag_ip", "hostname": "other-name", "ip": "192.0.2.31", "os": "linux"}, {"agent_id": "ag_name", "hostname": "SYN-PVE2.syn.invalid", "ip": "198.51.100.9", "os": "linux"},
                    {"agent_id": "ag_win", "hostname": "syn-pve3", "ip": "198.51.100.8", "os": "windows"}, {"agent_id": "ag_old", "hostname": "pve", "ip": "192.0.2.40", "os": "linux", "revoked": True})
        self.add(CLUSTER)
        self.add(SINGLE)
        self.assertEqual({n: r["agentId"] for n, r in self.rows().items()}, {"syn-pve1": "ag_ip", "syn-pve2": "ag_name", "syn-pve3": "", "pve": ""})

    def test_a_role_for_some_customers(self) -> None:
        self.assertEqual(self.call("POST", "/api/v56/rmm-agent/user-groups/save", {"id": "ugrp_pve_a", "name": "Synthetic A", "customer_ids": ["cust_a"],
                                                                                   "permissions": {"rmm_view": True, "rmm_agent_admin": True, "settings_access": True}})[0], 200)
        as_a = {"headers": {"X-Z9-Rmm-Group": "ugrp_pve_a"}}
        a, b = self.add(CLUSTER), self.add(SINGLE)
        self.assertEqual(sorted(self.rows(**as_a)), ["syn-pve1", "syn-pve2", "syn-pve3"])
        self.assertEqual(self.detail(f"{b}:pve", **as_a)[0], 404)
        for path, body in (("save", {**SINGLE, "id": b}), ("save", {**SINGLE, "id": b, "customerId": "cust_a"}), ("save", {**CLUSTER, "customerId": ""}), ("delete", {"id": b}),
                           ("save-node", {"id": f"{b}:pve", "notes": "x"}), ("save-node", {"id": f"{a}:syn-pve1", "customerId": "cust_b"})):
            self.assertEqual(self.call("POST", f"/api/proxmox-hosts/{path}", body, **as_a)[0], 403, (path, body))
        self.assertEqual(self.call("POST", "/api/proxmox-hosts/save-node", {"id": f"{a}:syn-pve1", "notes": "mine"}, **as_a)[0], 200)
        self.assertEqual(self.call("GET", "/api/proxmox-hosts", token=False)[0], 401)
