"""Z9 Companion of a technician: the map read-only and within the limits of the account, and the device behind a printed label."""
import unittest
from unittest import mock

import _paths  # noqa: F401
import z9_android_companion as ac
import z9_companion_scan as scan
from msp_fleet_case import FleetCase
from z9_account_limits import own_map_device

API = "/api/v64/android-companion/"
NODES = [
    {"id": "gw-1", "label": "Synthetic router", "category": "router", "ips": ["192.0.2.1"], "mac": "02:00:00:00:00:01", "vendor": "Synthetic Networks", "model": "SR-4000",
     "customerId": "syn-a", "site": "North", "building": "Main", "floor": "2", "room": "Closet", "rack": "R1", "notes": "Key at the desk", "online": True,
     "asset": {"serial": "SYN-1", "warrantyEnd": "2099-01-01", "cost": 900}},
    {"id": "srv", "label": "A-SRV", "ips": ["192.0.2.10"], "site": "north"},
    {"id": "south", "label": "South switch", "ips": ["192.0.2.11"], "customerId": "syn-a", "site": "South"},
    {"id": "pc", "label": "B-PC", "ips": ["192.0.2.20"], "mac": "02:00:00:00:00:20", "customerId": "syn-b", "notes": "Secret of Beta"},
    {"id": "nobody", "label": "Not sorted", "ips": ["192.0.2.30"]},
]
LINKS = [{"from": "gw-1", "to": "srv", "srcPort": 3, "dstPort": "eth0", "label": "Cat6"}, {"from": "pc", "to": "gw-1", "srcPort": 1, "dstPort": 7}, "broken"]


class TechnicianMapTests(FleetCase):
    def setUp(self) -> None:
        super().setUp()
        import business_mode as bm
        bm.forget_local_accounts()
        self.use_emergency_session()
        self.bm, self.groups = bm, {g["name"]: g["id"] for g in bm.list_users_and_groups({})["groups"]}
        bm.upsert_user({}, {"username": "syn-boss", "password": "Synthetic-pass-1", "groupIds": [self.groups["Administrators"]]})
        self.save_map({"nodes": NODES, "links": LINKS})
        patch = mock.patch.object(scan, "_read_arp_table", return_value=[{"ip": "192.0.2.20", "mac": "02:00:00:00:00:20"}, {"ip": "192.0.2.40", "mac": "02:00:00:00:00:40"}])
        patch.start()
        self.addCleanup(patch.stop)
        self.addCleanup(lambda: [ac.revoke_device(self.d, d["id"]) for d in ac.list_devices(self.d)])

    def phone(self, limits=None, group="Viewers", admin=False) -> str:
        name = "syn-boss" if admin else "syn-tech"
        if not admin:
            self.account(limits, group)
        code = ac.start_pairing(self.d, self.sm.load_settings() if hasattr(self.sm, "load_settings") else {}, actor=name, base_url=self.base, sign_in_only=not admin)["code"]
        return ac.complete_pairing(self.d, {}, code, "Phone")["token"]

    def account(self, limits=None, group="Viewers") -> None:
        self.bm.upsert_user({}, {"username": "syn-tech", "password": "Synthetic-pass-1", "groupIds": [self.groups[group]] if group else [], "limits": limits or {}})

    def ask(self, token: str, path: str, body: dict) -> tuple[int, dict]:
        return self.call("POST", API + path, body, token=False, headers={"Authorization": f"Bearer {token}"})

    def compare(self, token: str) -> dict:
        ips = ["192.0.2.1", "192.0.2.10", "192.0.2.11", "192.0.2.20", "192.0.2.30", "192.0.2.40"]
        st, res = self.ask(token, "scan", {"ownIp": "127.0.0.1", "hosts": [{"ip": ip} for ip in ips]})
        self.assertEqual(st, 200, res)
        return res

    def known(self, token: str) -> set[str]:
        return {d["name"] for d in self.compare(token)["devices"] if d["known"]}

    def test_a_technician_reads_the_map_and_adds_nothing(self) -> None:
        tok = self.phone()
        res = self.compare(tok)
        self.assertEqual((res["mayAdd"], res["limited"], len(self.known(tok))), (False, False, 5))
        self.assertEqual({k: res["devices"][0][k] for k in ("name", "maker", "mac", "model", "room", "notes")},
                         {"name": "Synthetic router", "maker": "Synthetic Networks", "mac": "02:00:00:00:00:01", "model": "SR-4000", "room": "Closet", "notes": "Key at the desk"})
        self.assertEqual(self.ask(tok, "scan/add", {"ownIp": "127.0.0.1", "hosts": [{"ip": "192.0.2.40"}]})[0], 403)
        self.assertEqual(self.ask(tok, "speedtest", {})[0] in (403, 404), True)
        self.assertEqual(len(self.sm.load_topology()["nodes"]), 5)
        self.assertTrue(self.compare(self.phone(admin=True))["mayAdd"])

    def test_the_limits_of_the_account_count_at_once(self) -> None:
        tok = self.phone({"customers": [{"id": "syn-a", "sites": []}]})
        res = self.compare(tok)
        self.assertTrue(res["limited"])
        self.assertEqual(self.known(tok), {"Synthetic router", "A-SRV", "South switch"}, "A-SRV has only a site, which only Alpha has")
        self.assertEqual(res["devices"][3:], [{"ip": ip, "known": False} for ip in ("192.0.2.20", "192.0.2.30", "192.0.2.40")], "nothing gives away that it is on the map")
        self.account({"customers": [{"id": "syn-a", "sites": ["North"]}]})
        self.assertEqual(self.known(tok), {"Synthetic router", "A-SRV"})
        self.account(group=None)
        self.assertEqual(self.ask(tok, "scan", {"hosts": []})[0], 403, "an account without the right to see the map")
        self.assertEqual(self.ask(tok, "device", {"id": "gw-1"})[0], 403)

    def test_the_device_of_a_label(self) -> None:
        st, res = self.ask(self.phone(admin=True), "device", {"id": "gw-1"})
        d = res["device"]
        self.assertEqual((st, d["name"], d["ips"], d["macs"], d["customer"], d["site"], d["rack"], d["serial"], d["warrantyEnd"], d["online"]),
                         (200, "Synthetic router", ["192.0.2.1"], ["02:00:00:00:00:01"], "Synthetic Alpha", "North", "R1", "SYN-1", "2099-01-01", True))
        self.assertEqual(d["links"], [{"name": "A-SRV", "port": "3", "otherPort": "eth0", "label": "Cat6"}, {"name": "B-PC", "port": "7", "otherPort": "1", "label": ""}])
        self.assertNotIn("900", str(d), "what it has cost is nobody's business")
        self.assertIsNone(d["endpoint"])
        self.assertEqual(self.ask(self.phone(admin=True), "device", {"id": "srv"})[1]["device"]["endpoint"], {"name": "A-SRV", "os": "Windows Server 2025", "online": True})

    def test_a_label_of_somebody_else(self) -> None:
        tok = self.phone({"customers": [{"id": "syn-a", "sites": []}]})
        st, res = self.ask(tok, "device", {"id": "gw-1"})
        self.assertEqual((st, [ln["name"] for ln in res["device"]["links"]]), (200, ["A-SRV"]), "a cable to a device of Beta is not told")
        other, missing = self.ask(tok, "device", {"id": "pc"}), self.ask(tok, "device", {"id": "no-such"})
        self.assertEqual((other, other[0]), (missing, 404))
        self.assertEqual(self.ask("z9m_wrong", "device", {"id": "gw-1"})[0], 401)

    def test_the_endpoint_needs_the_right_role(self) -> None:
        self.bm.upsert_group({}, {"name": "Syn field", "permissions": ["map:read"]})
        self.groups = {g["name"]: g["id"] for g in self.bm.list_users_and_groups({})["groups"]}
        tok = self.phone(group="Syn field")
        self.assertIsNone(self.ask(tok, "device", {"id": "srv"})[1]["device"]["endpoint"], "no RMM role")
        self.rmm.save_user_group(self.d, {"id": "ugrp_syn_view", "name": "Synthetic viewers", "customer_ids": ["syn-b"], "permissions": {"rmm_view": True}, "signin_groups": ["Syn field"]})
        self.assertIsNone(self.ask(tok, "device", {"id": "srv"})[1]["device"]["endpoint"], "a role for another customer")
        self.assertEqual(self.ask(tok, "device", {"id": "pc"})[1]["device"]["endpoint"]["name"], "B-PC")

    def test_the_label_of_an_endpoint_that_is_only_in_rmm(self) -> None:
        def change(**values: object) -> None:
            with self.rmm._STATE_LOCK:
                st = self.rmm._load_state(self.d)
                st["agents"]["a-lap"].update(values)
                self.rmm._save_state(self.d, st)
        change(customer_name="Synthetic Alpha", site="North", manufacturer="Synthetic", model="Book 5", location={"building": "Main", "room": "Desk 4"},
               warranty={"warranty_end": "2099-02-02"}, token_hash="synthetic-secret")
        admin = self.phone(admin=True)
        st, res = self.ask(admin, "device", {"id": "rmm:a-lap"})
        d = res["device"]
        self.assertEqual((st, d["name"], d["ips"], d["maker"], d["model"], d["customer"], d["site"], d["building"], d["room"], d["serial"], d["warrantyEnd"], d["online"]),
                         (200, "A-LAP", ["192.0.2.9"], "Synthetic", "Book 5", "Synthetic Alpha", "North", "Main", "Desk 4", "SN-a-lap", "2099-02-02", False))
        self.assertEqual(d["endpoint"], {"name": "A-LAP", "os": "Ubuntu 24.04", "online": False})
        self.assertNotIn("synthetic-secret", str(res))
        self.assertEqual(set(d), set(self.ask(admin, "device", {"id": "gw-1"})[1]["device"]), "the app reads the same fields")
        missing = self.ask(admin, "device", {"id": "no-such"})
        for gone in ("rmm:b-old", "rmm:no-such", "rmm:"):
            self.assertEqual(self.ask(admin, "device", {"id": gone}), missing, gone)
        beta = self.phone({"customers": [{"id": "syn-b", "sites": []}]})
        self.assertEqual(self.ask(beta, "device", {"id": "rmm:a-lap"}), missing, "an endpoint of another customer")
        self.assertEqual(self.ask(beta, "device", {"id": "rmm:b-pc"})[0], 200)
        change(linked_topology_node_id="gw-1")
        self.assertEqual(self.ask(admin, "device", {"id": "rmm:a-lap"})[1]["device"]["id"], "gw-1", "it has come on the map since")

    def test_the_label_of_an_endpoint_needs_an_rmm_role(self) -> None:
        self.bm.upsert_group({}, {"name": "Syn field", "permissions": ["map:read"]})
        self.groups = {g["name"]: g["id"] for g in self.bm.list_users_and_groups({})["groups"]}
        self.assertEqual(self.ask(self.phone(group="Syn field"), "device", {"id": "rmm:a-lap"})[0], 404)


class OwnDeviceTests(unittest.TestCase):
    def test_a_site_that_two_customers_have(self) -> None:
        customers = [{"id": "a", "sites": ["Office"]}, {"id": "b", "sites": ["office", "Yard"]}]
        only_b = {"customers": [{"id": "b", "sites": []}]}
        self.assertFalse(own_map_device({"site": "Office"}, only_b, customers), "nobody can tell whose it is")
        self.assertTrue(own_map_device({"site": "yard "}, only_b, customers))
        self.assertFalse(own_map_device({"site": "Yard", "customerId": "a"}, only_b, customers))
        self.assertFalse(own_map_device({}, only_b, customers))
        self.assertTrue(own_map_device({}, {"readOnly": True}, customers))


if __name__ == "__main__":
    unittest.main()
