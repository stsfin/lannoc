"""The rights for the CMDB and ITAM of the security groups: who may read and change them, and accounts that have nothing else in Z9.
On a real server, with synthetic people and equipment."""
from __future__ import annotations

import json
import unittest

import _paths  # noqa: F401
import business_mode as bm
from msp_fleet_case import FleetCase
from test_cmdb_items import MAP

PW = "Synthetic-pass-1"
CMDB_ITEMS, ASSETS = "/api/cmdb/items", "/api/itam/assets"
READS_CMDB, READS_ITAM = (CMDB_ITEMS, "/api/cmdb/item?ref=device:nas"), (ASSETS, "/api/itam/stock", "/api/itam/licenses", CMDB_ITEMS, "/api/cmdb/item?ref=device:nas")


class RegisterRightsTests(FleetCase):
    def setUp(self) -> None:
        super().setUp()
        self.sm._auth_throttle._state.clear()
        bm.forget_local_accounts()
        self.use_emergency_session()
        self.save_map(MAP)
        groups = {g["name"]: g["id"] for g in bm.list_users_and_groups({})["groups"]}
        bm.upsert_user({}, {"username": "syn-boss", "password": PW, "groupIds": [groups["Administrators"]]})

    def person(self, name: str, *perms: str, limits: dict | None = None, group: str = "") -> str:
        """Somebody in a group with these permissions; the token of the sign-in."""
        gid = {g["name"]: g["id"] for g in bm.list_users_and_groups({})["groups"]}[group] if group else bm.upsert_group({}, {"name": f"g-{name}", "permissions": list(perms)})["id"]
        bm.upsert_user({}, {"username": name, "password": PW, "groupIds": [gid], "limits": limits or {}})
        return bm.login_user({}, name, PW)["token"]

    def ask(self, tok: str, method: str, path: str, body: object = None) -> tuple[int, dict]:
        st, raw, _ = self.raw(method, path, body, token=False, headers={"X-Z9-Token": tok, "X-Z9-Rmm-Group": "ugrp_admins"} if tok else {})
        return st, json.loads(raw)

    def rights(self, tok: str) -> tuple:
        r = self.ask(tok, "GET", "/api/v57/ui-visibility")[1]["rights"]
        return r["cmdb"], r["itam"], r["only"]

    def test_a_technician_without_the_right_sees_neither(self) -> None:
        for group in ("Operators", "Network Engineers", "Viewers"):
            tok = self.person("syn-" + group[:3].lower(), group=group)
            self.assertEqual(self.rights(tok), ("", "", False), group)
            for path in {*READS_CMDB, *READS_ITAM}:
                st, res = self.ask(tok, "GET", path)
                self.assertEqual((st, res.get("error_key")), (403, "errNoPermission"), (group, path))
            self.assertEqual(self.ask(tok, "POST", "/api/cmdb/item/save", {"type": "application", "name": "Syn"})[0], 403)
            self.assertEqual(self.ask(tok, "POST", "/api/itam/purchase", {"key": "device:nas", "price": 1})[0], 403)
            self.assertEqual(self.ask(tok, "GET", "/api/topology")[0], 200, "the rest stays as it was")

    def test_reading_is_not_writing(self) -> None:
        tok = self.person("syn-read", "cmdb:read", "itam:read")
        self.assertEqual(self.rights(tok), ("read", "read", True))
        for path in {*READS_CMDB, *READS_ITAM}:
            self.assertEqual(self.ask(tok, "GET", path)[0], 200, path)
        for path in ("/api/cmdb/item/save", "/api/cmdb/item/id", "/api/cmdb/item/details", "/api/cmdb/item/need", "/api/cmdb/item/delete", "/api/cmdb/type/save", "/api/cmdb/type/delete",
                     "/api/itam/purchase", "/api/itam/hand-out", "/api/itam/return", "/api/itam/dispose", "/api/itam/options", "/api/itam/stock/save", "/api/itam/stock/book",
                     "/api/itam/stock/delete", "/api/itam/licenses/save", "/api/itam/licenses/holder", "/api/itam/licenses/delete"):
            self.assertEqual(self.ask(tok, "POST", path, {"key": "device:nas"})[0], 403, path)

    def test_finance_has_itam_and_nothing_else(self) -> None:
        tok = self.person("syn-finance", "itam:write")
        self.assertEqual(self.rights(tok), ("", "write", True))
        self.assertEqual(self.ask(tok, "POST", "/api/itam/purchase", {"key": "device:nas", "price": 900, "supplier": "Syn Supplies"})[0], 200)
        self.assertEqual(self.ask(tok, "POST", "/api/itam/hand-out", {"key": "device:nas", "person": "Syn Person"})[0], 200)
        self.assertEqual(self.ask(tok, "POST", "/api/itam/stock/save", {"name": "Patch cord"})[0], 200)
        self.assertEqual(self.ask(tok, "POST", "/api/itam/licenses/save", {"name": "Syn Office", "seats": 3})[0], 200)
        self.assertEqual(self.ask(tok, "POST", "/api/itam/options", {"years": 4})[0], 403, "that is a setting of the server")
        st, res = self.ask(tok, "GET", "/api/cmdb/item?ref=device:nas")
        self.assertEqual((st, res["asset"]["price"], res["asset"]["supplier"], res["asset"]["holder"]["person"]), (200, 900, "Syn Supplies", "Syn Person"))
        self.assertTrue({"purchase", "handed_out"} <= {e["field"] for e in res["history"]})
        self.assertFalse({"ips", "macs", "needs", "nodeId"} & set(res["item"]), "nothing of the network")
        self.assertFalse({"connections", "depends", "tickets", "incidents", "details"} & set(res))
        rows = self.ask(tok, "GET", CMDB_ITEMS)[1]["items"]
        self.assertFalse([r for r in rows if r["kind"] in ("cable", "application", "service")])
        self.assertFalse([r for r in rows if "ips" in r or "macs" in r])

    def test_itam_makes_equipment_but_no_applications(self) -> None:
        tok = self.person("syn-store", "itam:write")
        st, res = self.ask(tok, "POST", "/api/cmdb/item/save", {"type": "monitor", "name": "Syn Monitor"})
        self.assertEqual(st, 200, res)
        self.assertEqual(self.ask(tok, "POST", "/api/cmdb/item/save", {"type": "application", "name": "Syn App"})[1]["error_key"], "errNoPermission")
        st, app = self.call("POST", "/api/cmdb/item/save", {"type": "application", "name": "Syn App"})
        self.assertEqual(self.ask(tok, "POST", "/api/cmdb/item/delete", {"key": app["key"]})[1]["error_key"], "cmdbErrGone")
        self.assertEqual(self.ask(tok, "POST", "/api/cmdb/item/delete", {"key": res["key"]})[0], 200)

    def test_the_cmdb_without_itam_has_no_prices(self) -> None:
        self.assertEqual(self.call("POST", "/api/itam/purchase", {"key": "device:nas", "price": 900, "supplier": "Syn Supplies"})[0], 200)
        tok = self.person("syn-docs", "cmdb:write")
        self.assertEqual(self.ask(tok, "GET", ASSETS)[0], 403)
        st, res = self.ask(tok, "GET", "/api/cmdb/item?ref=device:nas")
        self.assertEqual((st, res["asset"]), (200, None))
        self.assertFalse({"price", "asset", "holder"} & set(res["item"]))
        self.assertNotIn("Syn Supplies", json.dumps(res))
        self.assertNotIn("purchase", {e["field"] for e in res["history"]})
        self.assertEqual(self.ask(tok, "POST", "/api/cmdb/item/details", {"key": "device:nas", "owner": "Syn Owner"})[0], 200)
        self.assertEqual(self.ask(tok, "POST", "/api/cmdb/item/id", {"key": "device:nas", "id": "SYN-7"})[0], 200)
        self.assertEqual(self.call("GET", "/api/cmdb/item?ref=SYN-7")[1]["item"]["owner"], "Syn Owner")

    def test_nothing_else_of_z9_answers(self) -> None:
        """Every address of the server, except those that need no sign-in, the two pages, and the own account."""
        import z9_register_rights as rr
        tok = self.person("syn-only", "cmdb:write", "itam:write")
        open_get, open_post = self.sm.LOGIN_GATE_EXEMPT_GET_PATHS, self.sm.LOGIN_GATE_EXEMPT_POST_PATHS
        asked = 0
        for r in self.sm.ROUTER.routes():
            if not r.path.startswith("/api/") or r.perm in rr.NEEDS:
                continue
            get = r.method == "GET"
            if r.path in (open_get if get else open_post) or r.path.startswith(self.sm.LOGIN_GATE_EXEMPT_GET_PREFIXES if get else self.sm.LOGIN_GATE_EXEMPT_POST_PREFIXES):
                continue
            if r.path in (rr._OPEN_GET if get else rr._OPEN_POST) or r.path.startswith(rr._OPEN_GET_PREFIXES if get else rr._OPEN_POST_PREFIXES):
                continue
            st, res = self.ask(tok, r.method, r.path + ("x" if r.prefix else ""), None if get else {})
            self.assertEqual((st, res.get("error_key")), (403, "errNoPermission"), (r.method, r.path))
            asked += 1
        self.assertGreater(asked, 400)
        for path in ("/topology.json", "/metrics", "/board/x", "/api/live/events", "/api/topology"):
            self.assertEqual(self.ask(tok, "GET", path)[0], 403, path)
        st, raw, _ = self.raw("GET", "/topology-data.js", token=False, headers={"X-Z9-Token": tok})
        self.assertEqual((st, raw), (200, b"window.TOPOLOGY_DATA = null;\n"))
        self.assertEqual(self.ask(tok, "GET", "/api/v90/account")[1]["username"], "syn-only")

    def test_two_such_groups_open_nothing_else(self) -> None:
        for name, perms in (("syn-finance", ("itam:write", "passwords:use")), ("syn-all", ("cmdb:read", "itam:read", "passwords:use")), ("syn-pw", ("passwords:use",))):
            tok = self.person(name, *perms)
            self.assertTrue(self.rights(tok)[2], name)
            for path in ("/api/topology", "/topology.json", "/api/helpdesk/tickets", "/api/rmm/agents", "/metrics"):
                self.assertEqual(self.ask(tok, "GET", path)[0], 403, (name, path))
            self.assertEqual(self.ask(tok, "GET", "/api/passwords/status")[0], 200, name)

    def test_more_rights_open_the_rest(self) -> None:
        self.assertEqual(self.rights(self.person("syn-map", "map:read", "itam:read")), ("", "read", False))
        self.person("syn-net", group="Network Engineers")
        bm.upsert_user({}, {"username": "syn-net", "password": PW, "groupIds": [{g["name"]: g["id"] for g in bm.list_users_and_groups({})["groups"]}[n] for n in ("Network Engineers", "ITAM")]})
        tok = bm.login_user({}, "syn-net", PW)["token"]
        self.assertEqual(self.rights(tok), ("", "write", False))
        self.assertEqual(self.ask(tok, "GET", "/api/topology")[0], 200)

    def test_administrators_have_all_four(self) -> None:
        self.assertEqual(self.rights(self.person("syn-admin", group="Administrators")), ("write", "write", False))
        self.assertEqual(self.rights(self.person("syn-settings", "settings:write")), ("write", "write", False))
        self.assertEqual(self.rights(self.person("syn-both", group="CMDB & ITAM")), ("write", "write", True))
        st, res = self.call("GET", "/api/v57/ui-visibility")
        self.assertEqual((res["rights"]["cmdb"], res["rights"]["only"]), ("write", False))

    def test_limits_hold(self) -> None:
        tok = self.person("syn-ro", "cmdb:write", "itam:write", limits={"readOnly": True})
        self.assertEqual(self.rights(tok), ("read", "read", True))
        self.assertEqual(self.ask(tok, "POST", "/api/itam/stock/save", {"name": "Syn"})[1]["error_key"], "accErrReadOnly")
        tok = self.person("syn-one", "cmdb:write", "itam:write", limits={"customers": [{"id": "syn-a", "sites": []}]})
        self.assertEqual(self.rights(tok), ("write", "write", True))
        self.assertEqual([c["id"] for c in self.ask(tok, "GET", "/api/v57/ui-visibility")[1]["rights"]["customers"]], ["syn-a"])
        self.assertEqual({i["name"] for i in self.ask(tok, "GET", CMDB_ITEMS)[1]["items"]}, {"A-SRV", "A-LAP"}, "no devices of the map, which belong to nobody here")
        topo = json.loads(json.dumps(MAP))
        for n in topo["nodes"]:
            if n["id"] in ("nas", "sw"):
                n["customerId"] = "syn-a" if n["id"] == "nas" else "syn-b"
        self.save_map(topo)
        self.assertEqual({i["name"] for i in self.ask(tok, "GET", CMDB_ITEMS)[1]["items"]}, {"A-SRV", "A-LAP", "NAS"})
        res = self.ask(tok, "GET", "/api/cmdb/item?ref=device:nas")[1]
        self.assertNotIn("Switch A", json.dumps([res["connections"], res["depends"], res["item"]]))
        self.assertEqual(self.ask(tok, "POST", "/api/itam/purchase", {"key": "device:sw", "price": 1})[0], 400)
        for cid, want in (("syn-a", 200), ("syn-b", 400), ("", 400)):
            self.assertEqual(self.ask(tok, "POST", "/api/cmdb/item/save", {"type": "monitor", "name": "Syn", "customerId": cid})[0], want, cid)
        self.assertEqual(self.ask(tok, "POST", "/api/cmdb/type/save", {"name": "Syn type"})[1]["error_key"], "commonErrScope")
        self.assertEqual(self.call("POST", "/api/cmdb/item/id", {"key": "device:sw", "id": "SYN-9"})[0], 200)
        mine = self.ask(tok, "GET", CMDB_ITEMS)[1]["items"][0]["key"]
        st, res = self.ask(tok, "POST", "/api/cmdb/item/id", {"key": mine, "id": "syn-9"})
        self.assertEqual((st, res["error_params"]["name"]), (400, "…"), "the ID is taken, but not by whom")

    def test_without_a_sign_in(self) -> None:
        """Also on a server that shows its map to everybody."""
        self.assertEqual(self.ask("", "GET", ASSETS)[0], 401)
        before = self.sm._is_require_login
        self.sm._is_require_login = lambda *a, **k: False
        try:
            self.assertEqual((self.ask("", "GET", "/api/topology")[0], self.ask("", "GET", ASSETS)[0], self.ask("", "POST", "/api/itam/stock/save", {"name": "Syn"})[0]), (200, 401, 401))
        finally:
            self.sm._is_require_login = before

    def test_the_search_and_tickets_keep_to_it(self) -> None:
        self.assertEqual(self.call("POST", "/api/cmdb/item/save", {"type": "application", "name": "Synthetic Payroll"})[0], 200)
        key = next(i["key"] for i in self.call("GET", CMDB_ITEMS)[1]["items"] if i["name"] == "Synthetic Payroll")
        tech = self.person("syn-lvl1", group="Operators")
        self.assertEqual(self.ask(tech, "GET", "/api/v61/omni-search?q=payroll")[1]["groups"]["cmdb"], [])
        st, res = self.ask(tech, "POST", "/api/v57/tickets/create", {"title": "Syn", "customer_id": "syn-a"})
        self.assertEqual(st, 200, res)
        self.assertEqual(self.ask(tech, "POST", "/api/v57/tickets/items", {"id": res["ticket"]["id"], "add": [key]})[1]["error_key"], "errNoPermission")
        tid = res["ticket"]["id"]
        self.assertEqual(self.call("POST", "/api/v57/tickets/items", {"id": tid, "add": [key]})[0], 200)
        inc = self.call("POST", "/api/v28/incidents", {"title": "Syn outage"})[1]["incident"]["id"]
        self.assertEqual(self.call("POST", "/api/v28/incidents/link", {"id": inc, "items": [key]})[0], 200)
        for path, rows in (("/api/v57/tickets", "tickets"), ("/api/v28/incidents", "incidents")):
            st, res = self.ask(tech, "GET", path)
            self.assertTrue(st == 200 and res[rows], path)
            self.assertNotIn("Synthetic Payroll", json.dumps(res), path)
            self.assertIn("Synthetic Payroll", json.dumps(self.call("GET", path)[1]), path)
        self.assertEqual(len(self.call("GET", "/api/v61/omni-search?q=payroll")[1]["groups"]["cmdb"]), 1)

    def test_single_sign_on_puts_finance_in_its_group(self) -> None:
        bm.upsert_group({}, {"name": "Finance", "permissions": ["itam:read", "itam:write"]})
        bm.upsert_group({}, {"name": "Syn bosses", "permissions": ["settings:write", "itam:read"]})
        def come(name: str, group: str, *theirs: str) -> dict:
            return bm.get_session_user({}, bm.login_or_provision_oidc_user({}, name, name, group, oidc_sub=f"https://idp.example.com|{name}", provider_groups=set(theirs)))
        self.assertEqual(come("syn-sso1", "Viewers", "Finance", "Staff")["groups"], ["Finance"])
        self.assertEqual(sorted(come("syn-sso2", "Operators", "Finance")["groups"]), ["Finance", "Operators"])
        self.assertEqual(come("syn-sso3", "Viewers", "Syn bosses")["groups"], ["Viewers"], "only groups for the CMDB and ITAM go by their name")
        self.assertEqual(come("syn-sso1", "Viewers", "Staff")["groups"], ["Viewers"], "and no longer, once the service says so")


if __name__ == "__main__":
    unittest.main()
