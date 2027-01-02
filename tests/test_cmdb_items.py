"""The CMDB: devices, endpoints, racks and cables as items, with their IDs, connections, what depends on them and their history."""
import _paths  # noqa: F401
import copy
import json
import tempfile
import unittest
from pathlib import Path

from live_server import LiveServerCase
from z9_cable_register import all_cables
from z9_cables import keep_cable_ids
from z9_cmdb_history import record_map_cables
from z9_cmdb_items import build_items, find_item, made_id
from z9_device_history import read_changes

MAP = {
    "meta": {"version": 1}, "zones": [],
    "nodes": [
        {"id": "net", "label": "Internet", "category": "wan"},
        {"id": "gw", "label": "Router", "category": "router", "ip": "192.168.50.1"},
        {"id": "sw", "label": "Switch A", "category": "switch", "ip": "192.168.50.2"},
        {"id": "nas", "label": "NAS", "category": "nas", "ip": "192.168.50.10", "asset": {"serial": "SYN-NAS-1"}},
        {"id": "pc", "label": "PC", "category": "client", "ip": "192.168.50.20", "layer1": {"wallJack": "W-20", "cableType": "Cat6"}},
        {"id": "ups", "label": "UPS", "category": "ups"},
        {"id": "cam", "label": "Camera", "category": "camera"},
    ],
    "links": [
        {"id": "l0", "from": "net", "to": "gw"},
        {"id": "l1", "from": "gw", "to": "sw", "srcPort": "1", "dstPort": "24"},
        {"id": "l2", "from": "sw", "to": "nas", "srcPort": "4", "dstPort": "1"},
        {"id": "l3", "from": "sw", "to": "pc", "srcPort": "7"},
        {"id": "l4", "from": "gw", "to": "cam", "type": "wifi"},
    ],
}


def rows(book=(), **changes):
    topo = copy.deepcopy(MAP)
    topo.update(changes)
    return all_cables(topo, [{"id": f"cb-{i}", "patchPanel": "PP-01", **e} for i, e in enumerate(book)])


class OneListOfCables(unittest.TestCase):
    def joined(self, *book):
        return {r["linkId"]: r["bookId"] for r in rows(book) if r["bookId"]}

    def test_an_entry_finds_its_cable_by_the_switch_port(self):
        for port in ("4", "P4", "Port 04"):
            self.assertEqual(self.joined({"switchName": "switch a", "switchPort": port, "wallJack": "W1"}), {"l2": "cb-0"}, port)
        self.assertEqual(self.joined({"switchName": "Switch A", "switchPort": "9"}), {"": "cb-0"})
        self.assertEqual(self.joined({"switchName": "Switch A", "switchPort": "4", "nodeId": "pc"}), {"": "cb-0"}, "another device is on that port")

    def test_by_the_same_id_or_by_choice(self):
        topo = copy.deepcopy(MAP)
        topo["links"][2]["cableId"] = "SW4"
        got = all_cables(topo, [{"id": "cb-1", "cableId": "sw4", "wallJack": "W1"}])
        self.assertEqual([(r["linkId"], r["cableId"], r["wallJack"]) for r in got if r["bookId"]], [("l2", "SW4", "W1")])
        self.assertEqual(self.joined({"linkId": "l3", "switchName": "Switch A", "switchPort": "4"}), {"l3": "cb-0"})
        self.assertEqual(self.joined({"linkId": "none", "switchName": "Switch A", "switchPort": "4"}), {"": "cb-0"})

    def test_two_entries_for_one_port_do_not_share_it(self):
        same = {"switchName": "Switch A", "switchPort": "4"}
        self.assertEqual(sorted(r["linkId"] for r in rows([same, same]) if r["bookId"]), ["", "l2"])

    def test_every_cable_is_there_once(self):
        got = rows([{"switchName": "Switch A", "switchPort": "4"}, {"wallJack": "W9", "switchName": "Nowhere"}])
        self.assertEqual(sorted(r["linkId"] for r in got), ["", "l0", "l1", "l2", "l3"])
        pc = next(r for r in got if r["linkId"] == "l3")
        self.assertEqual((pc["wallJack"], pc["cableType"]), ("W-20", "Cat6"), "what the panel of the device says")


class Items(unittest.TestCase):
    AGENT = {"agent_id": "a1", "hostname": "syn-pc", "serial_number": "SYN-PC-1", "online": True}

    def items(self, topo=MAP, book=(), racks=(), agents=(), warranties=()):
        return build_items(topo, list(book), list(racks), list(agents), list(warranties))

    def faults(self, items):
        return sorted((i["name"], f["kind"]) for i in items for f in i["faults"])

    def test_a_linked_endpoint_and_its_device_are_one_item(self):
        items = self.items(agents=[{**self.AGENT, "linked_topology_node_id": "pc"}], warranties=[{"device_id": "a1", "warranty_end": "2030-01-01"}])
        self.assertEqual([i for i in items if i["kind"] == "endpoint"], [])
        pc = find_item(items, "endpoint:a1")
        self.assertEqual((pc["key"], pc["serial"], pc["warrantyEnd"], pc["online"]), ("device:pc", "SYN-PC-1", "2030-01-01", True))
        self.assertIs(find_item(items, made_id("EP", "endpoint:a1")), pc, "a label from before they were linked")
        alone = find_item(self.items(agents=[self.AGENT]), "syn-pc-1")
        self.assertEqual((alone["key"], alone["name"]), ("endpoint:a1", "syn-pc"))

    def test_ids_last_and_open_the_item(self):
        made = find_item(self.items(), "device:nas")["id"]
        self.assertRegex(made, r"^DEV-[0-9A-F]{8}$")
        topo = copy.deepcopy(MAP)
        topo["nodes"][3].update(label="Another name", ip="192.168.50.99")
        self.assertEqual(find_item(self.items(topo), "device:nas")["id"], made)
        topo["nodes"][3]["asset"]["tag"] = "STORE-1"
        nas = find_item(self.items(topo), made)
        self.assertEqual((nas["id"], nas["ownId"]), ("STORE-1", True))
        self.assertIs(find_item(self.items(topo), "nothing"), None)
        self.assertIs(find_item(self.items(topo), ""), None)

    def test_double_ids_and_serial_numbers(self):
        topo = copy.deepcopy(MAP)
        for i in (2, 3):
            topo["nodes"][i]["asset"] = {"tag": "ab1" if i == 2 else "AB1", "serial": "SAME-1"}
        topo["nodes"][4]["asset"] = topo["nodes"][5]["asset"] = {"serial": "Default string"}
        self.assertEqual(self.faults(self.items(topo)), [("NAS", "double_id"), ("NAS", "double_serial"), ("Switch A", "double_id"), ("Switch A", "double_serial")])

    def test_what_is_gone_and_what_differs(self):
        racks = [{"id": "r1", "name": "Rack 1", "totalU": 12, "width": "19in", "slots": [{"nodeId": "old", "label": "Old switch", "startU": 1, "heightU": 1}]}]
        agents = [{**self.AGENT, "linked_topology_node_id": "old"}, {**self.AGENT, "agent_id": "a2", "serial_number": "SYN-OTHER", "linked_topology_node_id": "nas"}]
        self.assertEqual(self.faults(self.items(racks=racks, agents=agents)), [("NAS", "serial_differs"), ("Rack 1", "gone"), ("syn-pc", "gone")])


class History(unittest.TestCase):
    def test_cables_that_come_go_and_move(self):
        with tempfile.TemporaryDirectory() as tmp:
            d, now = Path(tmp), copy.deepcopy(MAP)
            now["links"][2]["srcPort"] = "5"
            now["links"][3]["to"] = "cam"
            del now["links"][1]
            now["nodes"][3]["label"] = "NAS two"
            keep_cable_ids(MAP, now)
            record_map_cables(d, MAP, now)
            self.assertEqual([(e["field"], e["from"], e["to"]) for e in read_changes(d, [], "nas")], [("cable_moved", "Switch A 4 ↔ NAS 1", "Switch A 5 ↔ NAS two 1")])
            self.assertEqual([e["field"] for e in read_changes(d, [], "pc")], ["cable_moved"], "where it was plugged in before")
            self.assertEqual([e["field"] for e in read_changes(d, ["cable:l1"])], ["cable_removed"])
            before = (d / "device-history.json").read_text(encoding="utf-8")
            record_map_cables(d, now, copy.deepcopy(now))
            self.assertEqual((d / "device-history.json").read_text(encoding="utf-8"), before)


class OverHttp(LiveServerCase):
    def setUp(self):
        self.save_map(copy.deepcopy(MAP))
        for name in ("v45_cable_book.json", "rack_cabinets.json", "ups_mappings.json", "device-history.json", "v46_changes.json"):
            (self.d / name).unlink(missing_ok=True)

    def get(self, ref):
        st, r = self.call("GET", f"/api/cmdb/item?ref={ref}")
        self.assertEqual(st, 200, r)
        return r

    def set_id(self, key, new):
        return self.call("POST", "/api/cmdb/item/id", {"key": key, "id": new})

    def test_the_list(self):
        st, r = self.call("GET", "/api/cmdb/items")
        kinds = sorted(i["kind"] for i in r["items"])
        self.assertEqual((st, kinds), (200, ["cable"] * 4 + ["device"] * 6), "the rack that is only the template is no item")
        self.assertEqual(self.call("GET", "/api/cmdb/item?ref=XX-1")[1]["error_key"], "cmdbErrGone")

    def test_connections_and_what_depends_on_it(self):
        self.assertEqual(self.call("POST", "/api/v24/racks", {"cabinets": [{"id": "r1", "name": "Rack 1", "totalU": 12, "slots": [
            {"id": "s1", "nodeId": "sw", "label": "Switch A", "startU": 3}, {"id": "s2", "nodeId": "nas", "label": "NAS", "startU": 5, "heightU": 2}]}]})[0], 200)
        (self.d / "ups_mappings.json").write_text(json.dumps({"ups": ["sw", "ups"]}), encoding="utf-8")
        depends = lambda ref: sorted((x["name"], x["rel"]) for x in self.get(ref)["depends"])
        sw = self.get("device:sw")
        self.assertEqual(sorted((x["rel"], x["name"], x["about"]) for x in sw["connections"]),
                         [("cable", "NAS", "4 → 1"), ("cable", "PC", "7"), ("cable", "Router", "24 → 1"), ("fed_by", "UPS", ""), ("rack", "Rack 1", "U3")])
        self.assertEqual(depends("device:sw"), [("NAS", "network"), ("PC", "network")])
        self.assertEqual(depends("device:ups"), [("NAS", "network"), ("PC", "network"), ("Switch A", "power")])
        self.assertEqual(depends("rack:r1"), [("PC", "network")])
        self.assertEqual(depends("cable:l2"), [("NAS", "network")])
        self.assertEqual(depends("device:pc"), [])
        topo = copy.deepcopy(MAP)
        topo["links"].append({"id": "l5", "from": "nas", "to": "sw", "srcPort": "2", "dstPort": "5"})
        self.save_map(topo)
        self.assertEqual(depends("cable:l2"), [], "there is a second cable")
        self.assertEqual([(x["name"], x["about"]) for x in self.get("rack:r1")["connections"]], [("NAS", "U5–6"), ("Switch A", "U3")])

    def test_ids_are_written_where_the_item_is_kept(self):
        self.call("POST", "/api/v24/racks", {"cabinets": [{"id": "r1", "name": "Rack 1", "slots": []}]})
        book = self.call("POST", "/api/v45/cable-book", {"wallJack": "W1", "switchName": "Switch A", "switchPort": "4"})[1]["entry"]["id"]
        alone = self.call("POST", "/api/v45/cable-book", {"wallJack": "W2"})[1]["entry"]["id"]
        for key, new in (("device:nas", "NAS-01"), ("rack:r1", "R-01"), ("cable:l2", "SW4"), (f"cable:{alone}", "W-002")):
            st, r = self.set_id(key, f"  {new} ")
            self.assertEqual((st, r["item"]["id"], r["item"]["ownId"]), (200, new, True), r)
            self.assertEqual(self.get(new.lower())["item"]["key"], key)
        self.assertEqual(self.get(book)["item"]["key"], "cable:l2", "an old label of the cable book")
        st, r = self.set_id("device:sw", "nas-01")
        self.assertEqual((st, r["error_key"], r["error_params"]["name"]), (400, "cmdbErrTaken", "NAS"))
        self.call("POST", "/api/v24/racks", {"cabinets": self.call("GET", "/api/v24/racks")[1]["cabinets"]})
        self.assertEqual(self.get("rack:r1")["item"]["id"], "R-01", "the rack page saves it along")
        for key in ("device:nas", "rack:r1", "cable:l2", f"cable:{alone}"):
            self.assertFalse(self.set_id(key, "")[1]["item"]["ownId"], key)
            self.assertEqual([e["field"] for e in self.get(key)["history"]].count("item_id"), 2, f"{key}: given and taken away, each once")

    def test_the_history_brings_the_parts_together(self):
        self.call("POST", "/api/v24/racks", {"cabinets": [{"id": "r1", "name": "Rack 1", "slots": []}]})
        self.call("POST", "/api/v24/racks", {"cabinets": [{"id": "r1", "name": "Rack 1", "slots": [{"nodeId": "nas", "label": "NAS", "startU": 5}]}]})
        self.call("POST", "/api/v46/changes", {"title": "New disks", "device": "nas"})
        topo = copy.deepcopy(MAP)
        topo["links"][2]["srcPort"] = "9"
        topo["nodes"][3]["asset"]["serial"] = "SYN-NAS-2"
        self.save_map(topo)
        self.assertEqual(sorted(e["field"] for e in self.get("device:nas")["history"]), ["cable_moved", "change", "mounted", "serial"])
        rack = self.get("rack:r1")["history"]
        self.assertEqual([(e["field"], e["name"], e["to"], e["by"]) for e in rack], [("mounted", "NAS", "U5", "admin")])

    def test_an_older_map_does_not_undo_it(self):
        old = self.call("GET", "/topology.json")[1]
        self.assertEqual(self.call("POST", "/api/v40/assets/save", {"nodeId": "pc", "serial": "SYN-7"})[0], 200)
        self.assertEqual(self.call("POST", "/api/save-topology", {**old, "expectedVersion": old["meta"]["version"]})[0], 409)
        self.assertEqual(self.set_id("device:pc", "PC-7")[0], 200)
        self.call("POST", "/api/v40/assets/save", {"nodeId": "pc", "serial": "SYN-8"})
        pc = self.get("device:pc")["item"]
        self.assertEqual((pc["id"], pc["serial"]), ("PC-7", "SYN-8"))

    def test_search_finds_items_by_their_id(self):
        self.set_id("device:nas", "NAS-01")
        groups = self.call("GET", "/api/v61/omni-search?q=nas-01")[1]["groups"]
        self.assertEqual([x["title"] for x in groups["devices"]], ["NAS"])
        cable = self.get("cable:l2")["item"]["id"]
        groups = self.call("GET", f"/api/v61/omni-search?q={cable}")[1]["groups"]
        self.assertEqual([(x["id"], x["action"]) for x in groups["cmdb"]], [("cable:l2", "open_item")])

    def test_only_an_administrator_changes_ids(self):
        self.assertIn(self.raw("POST", "/api/cmdb/item/id", {"key": "device:nas", "id": "X1"}, token=False)[0], (401, 403))


if __name__ == "__main__":
    unittest.main()
