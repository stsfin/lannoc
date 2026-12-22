"""JSM Assets comparison, against a made-up Atlassian server on 127.0.0.1."""
import _paths  # noqa: F401
import base64
import unittest
import urllib.parse

import lannoc_jsm_assets as jsm
from http_recorder import Recorder


def obj(label, *values):
    return {"label": label, "attributes": [{"objectAttributeValues": [{"value": v}]} for v in values]}


THERE = [obj("core-sw.example", "192.0.2.1"), obj("Printer", "SN-77"), *[obj(f"Old {i}") for i in range(103)]]
TOPO = {"nodes": [{"id": "1", "label": "Renamed switch", "ip": "192.0.2.1"}, {"id": "2", "label": "x", "asset": {"serial": "sn-77"}}, {"id": "3", "label": "Only here"}]}


def answer(method, path, body):
    if path.endswith("objectschema/list"):
        return 200, {"values": [{"id": "4", "name": "IT"}]}
    at = int(urllib.parse.parse_qs(urllib.parse.urlsplit(path).query)["startAt"][0])
    return 200, {"values": THERE[at:at + 100], "total": len(THERE)}


class JsmAssetsTests(unittest.TestCase):
    def saved(self, rec):
        s = {}
        jsm.save_jsm_assets_config(s, {"enabled": True, "baseUrl": rec.url + "/", "workspaceId": "ws 1", "schemaId": "4", "email": "a@example.com", "apiToken": "synthetic"})
        return s

    def test_what_is_sent_and_what_is_found(self):
        rec = Recorder(answer)
        self.addCleanup(rec.close)
        s = self.saved(rec)
        self.assertEqual(jsm.test_jsm_assets_connection(s)["schemas"], [{"id": "4", "name": "IT"}])
        r = jsm.compare_jsm_assets(s, TOPO)
        self.assertEqual((r["matchCount"], r["onlyOnMap"], r["remoteCount"], r["onlyThereCount"]), (2, ["Only here"], 105, 103))
        method, path, body, hdr = rec.calls[1]
        self.assertEqual((method, body), ("POST", {"qlQuery": "objectSchemaId = 4"}))
        self.assertTrue(path.startswith("/jsm/assets/workspace/ws%201/v1/object/aql"))
        self.assertEqual(hdr["Authorization"], "Basic " + base64.b64encode(b"a@example.com:synthetic").decode())
        self.assertEqual(len(rec.calls), 3, "two pages of objects")

    def test_refusals_and_settings(self):
        with self.assertRaises(ValueError):
            jsm.compare_jsm_assets({}, TOPO)
        with self.assertRaises(ValueError):
            jsm.save_jsm_assets_config({}, {"schemaId": "1 OR 1=1"})
        rec = Recorder(lambda *a: (401, {}))
        self.addCleanup(rec.close)
        s = self.saved(rec)
        with self.assertRaisesRegex(ValueError, "401"):
            jsm.compare_jsm_assets(s, TOPO)
        shown = jsm.get_jsm_assets_config(s)
        self.assertNotIn("synthetic", str(shown))
        jsm.save_jsm_assets_config(s, {"apiToken": shown["apiTokenMasked"]})
        self.assertEqual(s["v50JsmAssets"]["apiToken"], "synthetic", "the mask is not saved over the token")
        self.assertEqual(jsm.get_jsm_assets_config(s, admin=False)["email"], "")


if __name__ == "__main__":
    unittest.main()
