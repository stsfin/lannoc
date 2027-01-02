"""Types and items of one's own in the CMDB, owners, stages, specifications and dependencies, and the links with tickets and incidents."""
import _paths  # noqa: F401
import copy
import json
import tempfile
import unittest
from pathlib import Path

import z9_data_store
from live_server import LiveServerCase
from test_cmdb_items import MAP
from z9_cmdb_items import build_items, find_item
from z9_cmdb_page import what_depends
from z9_cmdb_store import details_of, read_store, save_details, save_item, set_need
from z9_runbook_wiki import save_runbook_wiki


class Store(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.d = Path(tmp.name)

    def items(self, agents=(), book=(), **more):
        return build_items(MAP, list(book), [], list(agents), [], read_store(self.d), **more)

    def test_what_was_written_about_an_endpoint_stays_when_it_comes_on_the_map(self):
        agent = {"agent_id": "a1", "hostname": "syn-nas"}
        save_details(self.d, find_item(self.items([agent]), "endpoint:a1"), {"owner": "Mia", "stage": "in_use"})
        app = {"key": f"item:{save_item(self.d, {'name': 'Shop', 'type': 'application'})[0]['id']}", "name": "Shop"}
        set_need(self.d, app, find_item(self.items([agent]), "endpoint:a1"), "runs_on")
        items = self.items([{**agent, "linked_topology_node_id": "nas"}])
        nas = find_item(items, "device:nas")
        self.assertEqual((nas["owner"], nas["stage"]), ("Mia", "in_use"))
        self.assertEqual(find_item(items, app["key"])["needs"], [{"key": "device:nas", "rel": "runs_on"}])
        self.assertEqual(find_item(items, app["key"])["faults"], [])
        save_details(self.d, nas, {"team": "Infrastructure"})
        store = read_store(self.d)
        self.assertEqual(sorted(store["details"]), ["device:nas", app["key"]])
        self.assertEqual(details_of(store, ["device:nas"])["owner"], "Mia")
        set_need(self.d, app, nas, "uses")
        self.assertEqual([n["rel"] for n in read_store(self.d)["details"][app["key"]]["needs"]], ["uses"], "one line, not two")

    def test_what_is_gone_is_a_fault_only_for_who_sees_everything(self):
        row = save_item(self.d, {"name": "Shop", "type": "application"})[0]
        key = f"item:{row['id']}"
        set_need(self.d, {"key": key}, {"key": "device:old", "name": "Old server"}, "runs_on")
        self.assertEqual([(f["kind"], f["name"]) for f in find_item(self.items(), key)["faults"]], [("gone", "Old server")])
        self.assertEqual(find_item(self.items(all_seen=False), key)["faults"], [])

    def test_a_circle_comes_to_an_end(self):
        one, two = ({"key": f"item:{save_item(self.d, {'name': n, 'type': 'service'})[0]['id']}", "name": n} for n in ("One", "Two"))
        set_need(self.d, one, two, "uses")
        set_need(self.d, two, one, "uses")
        items = self.items()
        self.assertEqual([x["name"] for x in what_depends(find_item(items, one["key"]), items, {}, MAP, [], {})], ["Two"])


class OverHttp(LiveServerCase):
    def setUp(self):
        self.save_map(copy.deepcopy(MAP))
        z9_data_store.replace(self.d, "cmdb_items.json", {})
        for name in ("device-history.json", "incidents.json", "ups_mappings.json", "rack_cabinets.json", "v57_enterprise.json"):
            (self.d / name).unlink(missing_ok=True)

    def post(self, path, body, want=200):
        st, r = self.call("POST", path, body)
        self.assertEqual(st, want, r)
        return r

    def get(self, ref):
        st, r = self.call("GET", f"/api/cmdb/item?ref={ref}")
        self.assertEqual(st, 200, r)
        return r

    def make(self, name, kind, **more):
        return self.post("/api/cmdb/item/save", {"name": name, "type": kind, **more})["key"]

    def need(self, key, other, rel="runs_on", want=200):
        return self.post("/api/cmdb/item/need", {"key": key, "other": other, "rel": rel}, want)

    def ticket(self, **more):
        return self.post("/api/v57/tickets/create", {"title": "Synthetic trouble", **more})["ticket"]

    def test_types_of_ones_own(self):
        made = self.post("/api/cmdb/type/save", {"name": " Vehicle ", "icon": "key", "fields": ["Plate", "Plate", "", "Next service"]})["type"]
        self.assertEqual((made["name"], made["icon"], made["fields"]), ("Vehicle", "key", ["Plate", "Next service"]))
        self.assertEqual(self.post("/api/cmdb/type/save", {"name": "vehicle"}, 400)["error_key"], "cmdbErrTypeTwice")
        key = self.make("Van 1", made["id"])
        listed = self.call("GET", "/api/cmdb/items")[1]
        self.assertEqual([(i["name"], i["kind"]) for i in listed["items"] if i["key"] == key], [("Van 1", made["id"])])
        self.assertEqual(listed["types"], [made])
        self.assertEqual(self.post("/api/cmdb/type/delete", {"id": made["id"]}, 400)["error_key"], "cmdbErrTypeUsed")
        self.post("/api/cmdb/item/save", {"id": key[5:], "name": "Van 1", "type": "service"})
        self.assertEqual(self.get(key)["item"]["kind"], "service", "the key stays")
        self.post("/api/cmdb/type/delete", {"id": made["id"]})
        self.assertEqual(self.post("/api/cmdb/item/save", {"name": "X", "type": made["id"]}, 400)["error_key"], "cmdbErrType")
        self.assertEqual(self.post("/api/cmdb/item/save", {"name": " ", "type": "os"}, 400)["error_key"], "commonErrName")

    def test_details_for_every_kind_of_item(self):
        save_runbook_wiki(self.d, {"title": "How the storage is set up", "body_md": "x"}, actor="admin")
        aid = next(a["id"] for a in json.loads((self.d / "runbook_wiki.json").read_text("utf-8")))
        facts = {"rows": [{"name": "RAM", "value": "32 GB"}, {"name": "", "value": ""}], "links": [{"article": aid}, {"url": "https://example.com/manual", "title": "Maker"}]}
        for key in ("device:nas", "cable:l2", self.make("Web shop", "application")):
            self.post("/api/cmdb/item/details", {"key": key, "stage": "in_use", "owner": "Mia", "technical": "Sam", "team": "Shop team", "specs": facts})
            self.post("/api/cmdb/item/details", {"key": key, "config": {"rows": [{"name": "Port", "value": "443"}]}, "notes": "a\nb"})
            r = self.get(key)
            self.assertEqual([r["item"][k] for k in ("stage", "owner", "technical", "team")], ["in_use", "Mia", "Sam", "Shop team"], key)
            self.assertEqual(r["details"]["specs"]["rows"], [{"name": "RAM", "value": "32 GB"}])
            self.assertEqual([x["title"] for x in r["details"]["specs"]["links"]], ["How the storage is set up", "Maker"])
            self.assertEqual((r["details"]["config"]["rows"], r["details"]["notes"]), ([{"name": "Port", "value": "443"}], "a\nb"))
            fields = [e["field"] for e in r["history"]]
            self.assertEqual(sorted(f for f in fields if f != "item_added"), ["config", "notes", "owner", "specs", "stage", "team", "technical"], key)
            self.assertEqual(self.post("/api/cmdb/item/details", {"key": key, "owner": "Mia"})["changed"], [], "nothing new, no line in the history")
        for url in ("javascript:alert(1)", "ftp://example.com", "https://exa mple.com"):
            self.assertEqual(self.post("/api/cmdb/item/details", {"key": "device:nas", "config": {"links": [{"url": url}]}}, 400)["error_key"], "cmdbErrUrl", url)
        self.post("/api/cmdb/item/details", {"key": "device:nas", "stage": "broken"}, 400)

    def test_dependencies_go_through_the_map_and_on(self):
        db, shop, saas = self.make("Shop data", "database"), self.make("Web shop", "service"), self.make("Card payments", "saas")
        self.need(db, "device:nas")
        self.need(shop, db, "uses")
        self.need(shop, saas, "uses")
        depends = lambda ref: [(x["name"], x["rel"], x["about"]) for x in self.get(ref)["depends"]]
        self.assertEqual(depends("device:nas"), [("Shop data", "needs", ""), ("Web shop", "needs", "Shop data")])
        self.assertEqual(depends("cable:l2"), [("NAS", "network", ""), ("Shop data", "needs", "NAS"), ("Web shop", "needs", "Shop data")])
        self.assertEqual(depends(saas), [("Web shop", "needs", "")])
        r = self.get(shop)["details"]
        self.assertEqual(sorted((x["rel"], x["name"]) for x in r["needs"]), [("uses", "Card payments"), ("uses", "Shop data")])
        self.assertEqual([(x["rel"], x["name"]) for x in self.get(db)["details"]["neededBy"]], [("uses", "Web shop")])
        self.assertEqual(self.need(shop, shop, "uses", 400)["error_key"], "cmdbErrSelf")
        self.need(shop, db, "")
        self.assertEqual(depends("device:nas"), [("Shop data", "needs", "")])
        self.assertEqual([e["field"] for e in self.get(shop)["history"]].count("need_removed"), 1)
        topo = copy.deepcopy(MAP)
        topo["nodes"] = [n for n in topo["nodes"] if n["id"] != "nas"]
        topo["links"] = [k for k in topo["links"] if "nas" not in (k["from"], k["to"])]
        self.save_map(topo)
        self.assertEqual([f["need"] for f in self.get(db)["item"]["faults"]], ["device:nas"])
        self.need(db, "device:nas", "")
        self.assertEqual(self.get(db)["item"]["faults"], [], "what is gone can be taken out")

    def test_deleting_and_ids(self):
        one, two = self.make("One", "cloud"), self.make("Two", "cloud")
        self.need(two, one, "uses")
        self.assertEqual(self.post("/api/cmdb/item/id", {"key": one, "id": "CLOUD-1"})["item"]["id"], "CLOUD-1")
        self.assertEqual(self.get("cloud-1")["item"]["key"], one)
        self.post("/api/cmdb/item/save", {"id": one[5:], "name": "One again", "type": "cloud"})
        self.assertEqual(self.get(one)["item"]["id"], "CLOUD-1")
        found = self.call("GET", "/api/v61/omni-search?q=cloud-1")[1]["groups"]["cmdb"]
        self.assertEqual([x["title"] for x in found], ["One again"])
        self.post("/api/cmdb/item/delete", {"key": "device:nas"}, 400)
        self.post("/api/cmdb/item/delete", {"key": one})
        self.assertEqual(self.get(two)["item"]["faults"], [])
        self.assertEqual(self.call("GET", f"/api/cmdb/item?ref={one}")[0], 404)
        for path in ("item/save", "item/delete", "item/details", "item/need", "type/save", "type/delete"):
            self.assertIn(self.raw("POST", f"/api/cmdb/{path}", {"key": two}, token=False)[0], (401, 403), path)

    def test_tickets_name_items(self):
        shop, other = self.make("Web shop", "service"), self.make("Other", "service")
        tk = self.ticket(items=[shop, shop])
        self.assertEqual(tk["items"], [{"key": shop, "name": "Web shop"}])
        self.post("/api/v57/tickets/items", {"id": tk["id"], "add": ["device:nas"]})
        got = self.post("/api/v57/tickets/items", {"id": tk["id"], "add": [other], "remove": [shop]})["items"]
        self.assertEqual([x["name"] for x in got], ["NAS", "Other"])
        r = self.get("device:nas")
        self.assertEqual([(t["id"], t["status"]) for t in r["tickets"]], [(tk["id"], "open")])
        self.assertIn(tk["id"], [e.get("ticket") for e in r["history"]])
        self.assertEqual(self.get(shop)["tickets"], [])
        into = self.ticket(items=[shop])
        self.post("/api/v57/tickets/merge", {"id": tk["id"], "into": into["id"]})
        self.assertEqual([t["id"] for t in self.get(other)["tickets"] if t["status"] == "open"], [into["id"]])
        self.assertEqual(self.post("/api/v57/tickets/items", {"id": into["id"], "add": ["item:none"]}, 400)["error_key"], "cmdbErrGone")
        smuggled = self.ticket(cmdb_items=[{"key": "x", "name": "<b>"}])
        self.assertEqual(smuggled["items"], [])

    def test_an_item_of_another_customer(self):
        ids = [self.post("/api/v56/rmm-agent/customers/save", {"name": n})["customer"]["id"] for n in ("Synthetic One", "Synthetic Two")]
        key = self.make("Their cloud", "cloud", customerId=ids[0])
        self.assertEqual(self.get(key)["item"]["customer"], "Synthetic One")
        self.assertEqual(self.ticket(customer_id=ids[0], items=[key])["items"][0]["key"], key)
        self.assertEqual(self.post("/api/v57/tickets/create", {"title": "x", "customer_id": ids[1], "items": [key]}, 400)["error_key"], "cmdbErrCustomer")
        import z9_cmdb_items as m
        seen = lambda scope: [i["name"] for i in m.items_for(self.d, MAP, scope) if i.get("ownItem")]
        self.assertEqual((seen(None), seen([ids[0]]), seen([ids[1]])), (["Their cloud"], ["Their cloud"], []))

    def test_incidents_name_items_and_tickets(self):
        shop = self.make("Web shop", "service")
        inc = self.post("/api/v28/incidents", {"title": "Storage down", "severity": "critical", "rootCause": "Disk", "affectedNodes": [{"id": "nas", "label": "NAS"}]})["incident"]
        self.post("/api/v28/incidents/link", {"id": inc["id"], "items": [shop]})
        made = self.post("/api/v28/incidents/ticket", {"id": inc["id"], "title": "Storage down"})["ticket"]
        self.assertEqual((made["priority"], made["description"], [x["name"] for x in made["items"]]), ("critical", "Disk", ["NAS", "Web shop"]))
        old = self.ticket()
        self.post("/api/v28/incidents/link", {"id": inc["id"], "ticket": old["id"]})
        r = self.call("GET", "/api/v28/incidents")[1]
        self.assertEqual(r["incidents"][0]["tickets"], [made["id"], old["id"]])
        self.assertEqual(sorted(r["tickets"]), sorted([made["id"], old["id"]]))
        listed = self.call("GET", "/api/v57/tickets")[1]["incidents"]
        self.assertEqual([x["title"] for x in listed[made["id"]]], ["Storage down"])
        for ref in (shop, "device:nas"):
            got = self.get(ref)
            self.assertEqual([x["title"] for x in got["incidents"]], ["Storage down"], ref)
            self.assertIn("incident", [e["field"] for e in got["history"]])
        self.post("/api/v28/incidents", {"id": inc["id"], "status": "resolved"})
        self.post("/api/v28/incidents/link", {"id": inc["id"], "removeItem": shop, "removeTicket": old["id"]})
        now = self.call("GET", "/api/v28/incidents")[1]["incidents"][0]
        self.assertEqual((now["status"], now["items"], now["tickets"]), ("resolved", [], [made["id"]]))
        self.assertEqual(self.post("/api/v28/incidents/link", {"id": inc["id"], "ticket": "TKT-NONE"}, 400)["error_key"], "tktErrGone")
        self.assertEqual(self.post("/api/v28/incidents/link", {"id": "none"}, 400)["error_key"], "incErrGone")

    def test_the_offsite_backup_has_them(self):
        from z9_backup_offsite import build_snapshot_archive, open_snapshot_archive
        self.make("Web shop", "service")
        files = open_snapshot_archive(build_snapshot_archive(self.d, MAP)[1], "")["files"]
        self.assertEqual([x["name"] for x in files["cmdb_items.json"]["items"]], ["Web shop"])


if __name__ == "__main__":
    unittest.main()
