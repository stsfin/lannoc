"""IT asset management, with synthetic equipment: who has it, what it is worth, what stays of a device that is gone, stock and software licenses."""
import _paths  # noqa: F401
import copy
import datetime
import unittest
from unittest import mock

import z9_data_store
import z9_itam_assets as itam
import z9_itam_licenses as lic
from live_server import LiveServerCase
from test_cmdb_items import MAP
from z9_rmm_store import _load_state, _save_state


def days(n: int) -> str:
    return (datetime.date.today() + datetime.timedelta(days=n)).isoformat()


class ValueTests(unittest.TestCase):
    def test_an_equal_part_for_every_full_month(self):
        for now, want in (("2026-01-15", 3600), ("2026-02-14", 3600), ("2026-02-15", 3500), ("2027-01-15", 2400), ("2029-01-15", 0), ("2040-01-01", 0), ("2025-01-01", 3600)):
            self.assertEqual(itam.value_today(3600, "2026-01-15", 3, now), want, now)
        for price, bought, years in ((0, "2026-01-15", 3), (100, "", 3), (100, "2026", 3), (100, "2026-01-15", 0)):
            self.assertIsNone(itam.value_today(price, bought, years, "2027-01-01"))


class LicenseTests(unittest.TestCase):
    AGENTS = [{"agent_id": a, "hostname": a, "customer_id": c, "inventory": {"software": [{"name": n} for n in names]}} for a, c, names in (
        ("pc-1", "c1", ["SynCAD 2026 (x64)", "SynCAD Viewer"]), ("pc-2", "c1", ["SynCAD 2025"]), ("pc-3", "c2", ["syncad 2026 [beta]"]), ("pc-4", "c1", ["SynCAD Viewer"]))] + [{"agent_id": "pc-5"}]

    def test_where_the_program_was_found(self):
        def names(**x):
            return [f["name"] for f in lic.found_on(x, self.AGENTS)]
        self.assertEqual(names(programs=["SynCAD 20*"]), ["pc-1", "pc-2", "pc-3"])
        self.assertEqual(names(programs=["SynCAD 20*"], customerId="c1"), ["pc-1", "pc-2"])
        self.assertEqual(names(programs=["SynCAD 2026 [Beta]"]), ["pc-3"])  # brackets are no pattern
        self.assertEqual(names(programs=["SynCAD"]), [])  # the whole name
        self.assertEqual(names(programs=[]), [])

    def test_in_use_and_left(self):
        row = {"seats": 2, "until": "2027-01-31", "holders": [{}, {}, {}]}
        self.assertEqual(lic.state_of(row, 1, "2027-01-01"), {"used": 3, "over": 1, "daysLeft": 30})
        self.assertEqual(lic.state_of({"seats": 0}, 9, "2027-01-01"), {"used": 9, "over": 0, "daysLeft": None})


class OverHttp(LiveServerCase):
    def setUp(self):
        self.save_map(copy.deepcopy(MAP))
        for doc in z9_data_store.DOCUMENTS:
            z9_data_store.replace(self.d, doc, {})
        for name in ("device-history.json", "rack_cabinets.json"):
            (self.d / name).unlink(missing_ok=True)
        st = _load_state(self.d)
        st["agents"] = {}
        _save_state(self.d, st)

    def post(self, path, body, want=200):
        st, r = self.call("POST", f"/api/itam/{path}", body)
        self.assertEqual(st, want, r)
        return r

    def asset(self, key):
        rows = self.call("GET", "/api/itam/assets")[1]["assets"]
        return next((r for r in rows if r["key"] == key), None)

    def item(self, key):
        st, r = self.call("GET", f"/api/cmdb/item?ref={key}")
        self.assertEqual(st, 200, r)
        return r

    def new(self, name="Syn monitor", kind="monitor"):
        return self.call("POST", "/api/cmdb/item/save", {"name": name, "type": kind})[1]["key"]

    def test_from_the_shelf_to_a_person_and_back(self):
        key = self.new()
        self.post("purchase", {"key": key, "vendor": "Syntronic", "model": "S27", "serial": "SYN-0001", "price": 300, "purchaseDate": days(-400), "warrantyEnd": days(300), "years": 5})
        a = self.asset(key)
        self.assertEqual((a["price"], a["serial"], a["model"], a["yearsOfUse"], a["hardware"]), (300, "SYN-0001", "S27", 5, True))
        self.assertTrue(200 < a["value"] < 300, a["value"])
        self.post("hand-out", {"key": key}, 400)
        self.post("hand-out", {"key": key, "person": "Mia Example", "from": days(-20), "due": days(-30)}, 400)
        self.post("hand-out", {"key": key, "person": "Mia Example", "from": days(-20), "due": days(10)})
        a = self.asset(key)
        self.assertEqual((a["holder"]["person"], a["stage"], a["stageSince"]), ("Mia Example", "in_use", days(-20)))
        self.post("hand-out", {"key": key, "site": "Meeting room 2", "from": days(-5)})  # straight to the next one
        self.post("return", {"key": key, "at": days(-9)}, 400)
        self.post("return", {"key": key, "note": "cable is missing"})
        self.assertNotIn("holder", self.asset(key))
        self.post("return", {"key": key}, 400)
        d = self.item(key)
        self.assertEqual([(x["person"], x["site"], x["from"], x["to"]) for x in d["asset"]["loans"]], [("Mia Example", "", days(-20), days(-5)), ("", "Meeting room 2", days(-5), days(0))])
        self.assertEqual(sorted(h["field"] for h in d["history"] if h["field"] in ("handed_out", "returned")), ["handed_out", "handed_out", "returned"])
        self.assertEqual([s["stage"] for s in d["item"]["stages"]], ["in_use", "stock"])
        shelf = self.call("GET", "/api/itam/stock")[1]["shelf"]
        self.assertEqual([(s["model"], len(s["items"])) for s in shelf], [("Syntronic S27", 1)])
        self.post("dispose", {"key": key, "how": "eaten"}, 400)
        self.post("dispose", {"key": key, "how": "recycled", "note": "certificate 12"})
        a = self.asset(key)
        self.assertEqual((a["stage"], a["disposal"]["how"], a["value"]), ("disposed", "recycled", None))

    def test_what_is_paid_for_a_device_is_on_the_map(self):
        self.post("purchase", {"key": "device:nas", "price": 900, "supplier": "Syn Shop", "warrantyEnd": days(100)})
        node = next(n for n in self.call("GET", "/api/topology")[1]["nodes"] if n["id"] == "nas")
        self.assertEqual((node["asset"]["cost"], node["asset"]["warrantyEnd"]), (900, days(100)))
        row = next(r for r in self.call("GET", "/api/v40/assets")[1]["assets"] if r["id"] == "nas")
        self.assertEqual(row["cost"], 900)
        self.assertEqual(self.asset("device:nas")["supplier"], "Syn Shop")
        self.assertIn("nas", " ".join(e["target"].lower() for e in self.call("GET", "/api/v24/expiry-calendar")[1]["events"] if e["kind"] == "warranty"))
        self.post("purchase", {"key": "device:nas", "price": "much"}, 400)
        self.post("purchase", {"key": "device:nas", "purchaseDate": "soon"}, 400)

    def test_a_device_that_leaves_the_map_stays_an_asset(self):
        self.post("purchase", {"key": "device:nas", "price": 900, "supplier": "Syn Shop"})
        self.post("hand-out", {"key": "device:nas", "person": "Sam Sample"})
        less = {**MAP, "nodes": [n for n in MAP["nodes"] if n["id"] != "nas"], "links": []}
        import serve_map
        topo = serve_map.load_topology()
        topo["nodes"] = [n for n in topo["nodes"] if n["id"] != "nas"]
        topo["links"] = []
        serve_map.save_topology(topo)
        a = self.asset("device:nas")
        self.assertEqual((a["kept"], a["gone"], a["price"], a["holder"]["person"]), (True, days(0), 900, "Sam Sample"))
        d = self.item("device:nas")
        self.assertEqual([f["kind"] for f in d["item"]["faults"]], ["off_map"])
        self.assertIn("handed_out", [h["field"] for h in d["history"]])
        self.post("purchase", {"key": "device:nas", "price": 850})
        self.assertEqual(self.asset("device:nas")["price"], 850)
        self.post("dispose", {"key": "device:nas", "how": "sold"})
        d = self.item("device:nas")
        self.assertEqual((d["item"]["faults"], d["item"]["stage"]), ([], "disposed"))
        serve_map.save_topology({**copy.deepcopy(less), "nodes": copy.deepcopy(MAP["nodes"])})  # it is back
        self.assertNotIn("kept", self.asset("device:nas"))
        serve_map.save_topology(copy.deepcopy(less))
        self.assertEqual(self.call("POST", "/api/cmdb/item/delete", {"key": "device:nas"})[0], 200)
        self.assertIsNone(self.asset("device:nas"))

    def test_nothing_stays_of_a_device_that_nobody_wrote_about(self):
        import serve_map
        plain = next(n["id"] for n in MAP["nodes"] if not n.get("asset"))
        topo = serve_map.load_topology()
        topo["nodes"] = [n for n in topo["nodes"] if n["id"] != plain]
        topo["links"] = []
        serve_map.save_topology(topo)
        self.assertIsNone(self.asset(f"device:{plain}"))

    def agent(self, aid="syn-1", **more):
        st = _load_state(self.d)
        st["agents"][aid] = {"hostname": aid, "serial_number": f"SN-{aid}-77", "last_seen": "", **more}
        _save_state(self.d, st)

    def test_an_endpoint_that_leaves_rmm_stays_an_asset(self):
        self.agent(warranty={"warranty_end": "2028-05-01", "purchase_date": "2025-05-01"})
        self.assertEqual(self.asset("endpoint:syn-1")["warrantyEnd"], "2028-05-01")
        self.post("purchase", {"key": "endpoint:syn-1", "price": 1200, "warrantyEnd": "2029-05-01", "purchaseDate": "2025-05-01"})
        self.assertEqual(self.asset("endpoint:syn-1")["warrantyEnd"], "2029-05-01")
        doc = itam.read_itam(self.d)["assets"]["endpoint:syn-1"]
        self.assertNotIn("purchaseDate", doc, "what the maker said is not written down as typed")
        st = _load_state(self.d)
        st["agents"] = {}
        _save_state(self.d, st)
        a = self.asset("endpoint:syn-1")
        self.assertEqual((a["kept"], a["name"], a["price"], a["serial"]), (True, "syn-1", 1200, "SN-syn-1-77"))

    def test_the_register_takes_the_dates_of_the_maker(self):
        plain = next(n["id"] for n in MAP["nodes"] if not n.get("asset"))
        self.agent(linked_topology_node_id=plain, warranty={"warranty_end": "2028-05-01", "purchase_date": "2025-05-01"})
        row = next(r for r in self.call("GET", "/api/v40/assets")[1]["assets"] if r["id"] == plain)
        self.assertEqual((row["warrantyEnd"], row["purchaseDate"], sorted(row["looked"])), ("2028-05-01", "2025-05-01", ["purchaseDate", "serial", "warrantyEnd"]))
        st, r = self.call("POST", "/api/v40/assets/save", {"nodeId": plain, "cost": 50, "warrantyEnd": "2028-05-01", "purchaseDate": "2025-06-01"})
        self.assertEqual((st, r["asset"]["warrantyEnd"], r["asset"]["purchaseDate"]), (200, "", "2025-06-01"), "only what was changed is written down")

    def test_stock(self):
        sid = self.post("stock/save", {"name": "Patch cord 1 m", "place": "Shelf 2", "count": 10, "min": 5, "price": 2.5})["id"]
        self.assertEqual(self.post("stock/book", {"id": sid, "change": -7, "who": "Mia Example"})["count"], 3)
        self.post("stock/book", {"id": sid, "change": -4}, 400)
        self.post("stock/book", {"id": sid, "change": 0}, 400)
        self.post("stock/save", {"id": sid, "name": "Patch cord 1 m", "place": "Shelf 3", "count": 99, "min": 5})  # the number changes only by booking
        row = self.call("GET", "/api/itam/stock")[1]["stock"][0]
        self.assertEqual((row["count"], row["place"], [x["change"] for x in row["log"]]), (3, "Shelf 3", [10, -7]))
        self.post("stock/delete", {"id": sid})
        self.post("stock/delete", {"id": sid}, 400)

    def test_licenses(self):
        self.agent("pc-1", inventory={"software": [{"name": "SynCAD 2026"}]})
        self.agent("pc-2", inventory={"software": [{"name": "SynCAD 2026"}]})
        lid = self.post("licenses/save", {"name": "SynCAD", "seats": 1, "until": days(20), "price": 500, "period": "year", "programs": ["SynCAD*", " * "]})["id"]
        self.post("licenses/holder", {"id": lid, "person": "Mia Example"})
        self.post("licenses/holder", {"id": lid, "person": "mia example"}, 400)
        self.post("licenses/holder", {"id": lid, "key": "endpoint:pc-1"})
        r = self.call("GET", "/api/itam/licenses")[1]
        row = r["licenses"][0]
        self.assertEqual((row["used"], row["over"], row["foundCount"], row["daysLeft"], row["programs"], len(row["holders"])), (2, 1, 2, 20, ["SynCAD*"], 2))
        self.assertEqual(r["programs"], ["SynCAD 2026"])
        self.assertIn(("license", "SynCAD"), [(e["kind"], e["target"]) for e in self.call("GET", "/api/v24/expiry-calendar")[1]["events"]])
        said = []

        def notify(kind, *more):
            said.append(kind)
            return True
        lic.check_licenses(self.d, notify)
        lic.check_licenses(self.d, notify)
        self.assertEqual(said, ["license_ending", "license_over"], "once each")
        with mock.patch.object(lic, "today", lambda: days(15)):
            lic.check_licenses(self.d, notify)
        with mock.patch.object(lic, "today", lambda: days(21)):
            lic.check_licenses(self.d, lambda *a: False)  # alerts are off: it is said later
            lic.check_licenses(self.d, notify)
        self.assertEqual(said[2:], ["license_ending", "license_ending"])
        self.post("licenses/holder", {"id": lid, "off": row["holders"][0]["id"]})
        self.assertEqual(len(self.call("GET", "/api/itam/licenses")[1]["licenses"][0]["holders"]), 1)
        self.post("licenses/delete", {"id": lid})
        self.assertEqual(self.call("GET", "/api/itam/licenses")[1]["licenses"], [])

    def test_years_of_use_for_everything(self):
        self.post("options", {"years": 4})
        self.assertEqual(self.call("GET", "/api/itam/assets")[1]["years"], 4)
        self.post("options", {"years": 0}, 400)

    def test_who_is_not_signed_in(self):
        for path in ("assets", "stock", "licenses"):
            self.assertIn(self.call("GET", f"/api/itam/{path}", token=False)[0], (401, 403))
        for path in ("purchase", "hand-out", "return", "dispose", "options", "stock/save", "licenses/save"):
            self.assertIn(self.call("POST", f"/api/itam/{path}", {}, token=False)[0], (401, 403), path)


if __name__ == "__main__":
    unittest.main()
