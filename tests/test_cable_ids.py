"""IDs of cables: the one that is printed on a label stays with its cable, and the code of the label opens it."""
import _paths  # noqa: F401
import tempfile
import unittest
from pathlib import Path

import z9_cable_book
from z9_cables import cable_id, cable_link, has_cable, keep_cable_ids
from z9_port_matrix import build_port_matrix

NODES = [{"id": "sw", "label": "Switch", "category": "switch"}, {"id": "nas", "label": "NAS", "category": "nas"},
         {"id": "pc", "label": "PC", "category": "client"}, {"id": "ap", "label": "AP", "category": "ap"}]


def topo(*links):
    return {"nodes": [dict(n) for n in NODES], "links": [dict(k) for k in links]}


class CableIds(unittest.TestCase):
    def test_what_is_a_cable(self):
        by_id = {n["id"]: n for n in NODES}

        def cable(**link):
            return has_cable({"from": "ap", "to": "pc", **link}, by_id)
        self.assertTrue(cable())
        for kind in ("vm", "vpn", "zigbee", "matter", "bluetooth", "wifi", "mesh"):
            self.assertFalse(cable(type=kind), kind)
        self.assertFalse(cable(label="VM 3"))
        self.assertTrue(cable(type="mesh", srcPort="1"))
        self.assertTrue(cable(type="wifi", to="sw"))

    def test_the_id_does_not_depend_on_the_direction(self):
        there = {"from": "sw", "to": "nas", "srcPort": "4", "dstPort": "1"}
        back = {"from": "nas", "to": "sw", "srcPort": "1", "dstPort": "4"}
        self.assertEqual(cable_id(there), cable_id(back))
        self.assertRegex(cable_id(there), r"^CBL-[0-9A-F]{6}$")
        self.assertEqual(cable_id({**there, "cableId": " SW123 "}), "SW123")

    def test_a_cable_plugged_in_elsewhere_keeps_its_id(self):
        before = topo({"id": "l1", "from": "sw", "to": "nas", "srcPort": "4"})
        printed = cable_id(before["links"][0])
        after = topo({"id": "l1", "from": "sw", "to": "pc", "srcPort": "9"})
        keep_cable_ids(before, after)
        self.assertEqual(cable_id(after["links"][0]), printed)
        # The page that made the change does not know of the ID yet and saves again.
        again = topo({"id": "l1", "from": "sw", "to": "pc", "srcPort": "9"})
        keep_cable_ids(after, again)
        self.assertEqual(cable_id(again["links"][0]), printed)

    def test_a_new_cable_in_the_old_place_gets_another_id(self):
        before = topo({"id": "l1", "from": "sw", "to": "nas", "srcPort": "4"})
        after = topo({"id": "l1", "from": "sw", "to": "pc", "srcPort": "9"}, {"id": "l2", "from": "sw", "to": "nas", "srcPort": "4"})
        keep_cable_ids(before, after)
        self.assertEqual(cable_id(after["links"][0]), cable_id(before["links"][0]))
        self.assertNotEqual(cable_id(after["links"][1]), cable_id(after["links"][0]))

    def test_an_unchanged_map_is_saved_unchanged(self):
        before = topo({"id": "l1", "from": "sw", "to": "nas"})
        after = topo({"id": "l1", "from": "sw", "to": "nas"})
        keep_cable_ids(before, after)
        self.assertEqual(after, before)
        keep_cable_ids(None, after)
        self.assertEqual(after, before)

    def test_an_emptied_field_brings_back_the_automatic_id(self):
        before = topo({"id": "l1", "from": "sw", "to": "nas", "cableId": "SW123"})
        after = topo({"id": "l1", "from": "sw", "to": "nas", "cableId": ""})
        keep_cable_ids(before, after)
        self.assertTrue(cable_id(after["links"][0]).startswith("CBL-"))

    def test_the_link_opens_the_cable_and_the_far_device(self):
        self.assertEqual(cable_link("l 1", "nas"), "/?node=nas&cable=l%201")
        self.assertEqual(cable_link("cb-1"), "/?cable=cb-1")
        row = build_port_matrix(topo({"id": "l1", "from": "sw", "to": "nas", "cableId": "SW123"}))["rows"][0]
        self.assertEqual((row["cableId"], row["linkId"], row["open"]), ("SW123", "l1", "/?node=nas&cable=l1"))

    def test_the_cable_book_has_ids_and_codes_on_its_labels(self):
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            named = z9_cable_book.save_cable_entry(d, {"wallJack": "LR-01", "cableId": "SW<123>"})["entry"]
            z9_cable_book.save_cable_entry(d, {"wallJack": "LR-02", "id": "cb-0a1b2c3d"})
            entries = {e["wallJack"]: e for e in z9_cable_book.list_cable_book(d, d / "topology.json")["entries"]}
            self.assertEqual((entries["LR-01"]["cableId"], entries["LR-01"]["open"]), ("SW<123>", f"/?cable={named['id']}"))
            self.assertEqual(entries["LR-02"]["cableId"], "CB-0A1B2C3D")
            sheet = z9_cable_book.build_cable_book_labels_html(d, base_url="http://z9.test")
            self.assertIn("SW&lt;123&gt;", sheet)
            self.assertNotIn("SW<123>", sheet)
            self.assertIn("CB-0A1B2C3D", sheet)
            self.assertEqual(sheet.count("<svg"), 2)


if __name__ == "__main__":
    unittest.main()
