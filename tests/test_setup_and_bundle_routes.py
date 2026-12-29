"""The map in and out on a real server: migration bundle (JSON) and map bundle (ZIP), pictures, the golden baseline, the setup
wizard and the factory reset. The network scan of the wizard is synthetic."""
from __future__ import annotations

import base64
import io
import json
import time
import unittest
import zipfile
from unittest import mock

from live_server import LiveServerCase

from z9_baseline import alert_on_drift, diff_golden_baseline, report_diff, save_golden_baseline
from z9_common import KeyedError
import z9_racks
import z9_wake_schedules
from z9_settings_bundle import _strip_secrets, merge_bundle_settings

PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 20


def topo(label: str = "Synthetic") -> dict:
    return {"meta": {"version": 3}, "links": [], "nodes": [{"id": "n1", "label": label, "category": "pc", "ips": ["192.0.2.5"]}]}


class Base(LiveServerCase):
    def setUp(self) -> None:
        self.save_map(topo())
        for f in (self.d / "backups").glob("*.json"):
            f.unlink()

    def labels(self) -> list[str]:
        return [n["label"] for n in self.sm.load_topology()["nodes"]]

    def backed_up(self) -> list[str]:
        return [json.loads(f.read_text(encoding="utf-8"))["nodes"][0]["label"] for f in sorted((self.d / "backups").glob("*.json"))]


    def confirmed(self) -> dict[str, str]:
        return {"X-Z9-StepUp-Token": self.call("POST", "/api/v56/rmm-agent/step-up", {"pin": "live-test-pin-1"})[1]["step_up_token"]}

    def zipped(self, files: dict) -> tuple[int, dict]:
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as zf:
            for name, data in files.items():
                zf.writestr(name, data if isinstance(data, (bytes, str)) else json.dumps(data))
        st, raw, _ = self.raw("POST", "/api/import-bundle", buf.getvalue(), headers={"Content-Type": "application/zip"})
        return st, json.loads(raw)


class BundleTests(Base):
    SECRETS = {
        "security": {"pinHash": "syn-pin-hash", "apiKeyHash": "syn-api-hash", "requireLogin": True},
        "snmp": {"enabled": True, "community": "syn-community"},
        "routeros": {"enabled": False, "devices": [{"id": "r1", "host": "192.0.2.9", "user": "admin", "password": "syn-ros"}]},
        "networkDevices": [{"id": "x1", "type": "omada", "host": "192.0.2.8", "enabled": False, "password": "syn-omada"}],
        "dnsBlockerSecret": "syn-dns",
        "googleDrive": {"clientId": "id", "clientSecret": "syn-drive"},
    }

    def setUp(self) -> None:
        super().setUp()
        before = self.sm._read_settings_file()
        self.old_pin()

        def _put(cur):
            pin = (cur.get("security") or {}).get("pinHash")
            cur.update(json.loads(json.dumps(self.SECRETS)))
            cur["security"]["pinHash"] = pin  # the server keeps its real PIN; its hash is what must not leave
        self.sm._update_settings_under_lock(_put)
        self.pin_hash = self.sm._read_settings_file()["security"]["pinHash"]
        self.addCleanup(self.sm._update_settings_and_apply, lambda cur: (cur.clear(), cur.update(before)))

    def viewer(self, *permissions: str) -> None:
        """A signed-in Business Mode user with these permissions, as token "viewer"."""
        self.sm._update_settings_under_lock(lambda cur: cur.update({"businessMode": {"enabled": True}}))
        p = mock.patch.object(self.sm, "bm_get_session_user", lambda saved, tok: {"username": "viewer", "permissions": list(permissions)} if tok == "viewer" else None)
        p.start()
        self.addCleanup(p.stop)

    def test_export_leaves_the_secrets_out_unless_asked(self) -> None:
        st, raw, _ = self.raw("GET", "/api/v26/bundle/export")
        out = json.loads(raw)
        self.assertEqual((st, out["topology"]["nodes"][0]["label"], out["includesSecrets"], out["settings"]["routeros"]["devices"][0]["host"]), (200, "Synthetic", False, "192.0.2.9"))
        self.assertNotIn(b"syn-", raw)
        self.assertNotIn(self.pin_hash.encode(), raw)
        st, out = self.call("GET", "/api/v26/bundle/export?secrets=1")
        self.assertEqual((st, out["step_up_required"]), (403, True))
        out = self.call("GET", "/api/v26/bundle/export?secrets=1", headers=self.confirmed())[1]
        self.assertEqual((out["includesSecrets"], out["settings"]["routeros"]["devices"][0]["password"]), (True, "syn-ros"))

    def test_only_an_administrator_can_export(self) -> None:
        self.viewer("map:read")
        for path in ("/api/v26/bundle/export", "/api/v26/bundle/export?secrets=1"):
            st, raw, _ = self.raw("GET", path, token=False, headers={"X-Z9-Token": "viewer"})
            self.assertEqual((st, b"syn-" in raw, b"192.0.2.9" in raw), (403, False, False), path)
        self.viewer("map:read", "settings:write")
        def key(path: str) -> tuple:
            st, raw, _ = self.raw("GET", path, token=False, headers={"X-Z9-Token": "viewer"})
            return st, json.loads(raw).get("error_key")
        self.assertEqual(key("/api/v26/bundle/export"), (403, "standbyErrAdmin"))  # a role that sees no or some customers
        p = mock.patch("z9_bundle_routes.customer_scope", lambda req: None)
        p.start()
        self.addCleanup(p.stop)
        self.assertEqual(key("/api/v26/bundle/export")[0], 200)
        self.assertEqual(self.raw("GET", "/api/v26/bundle/export?secrets=1", token=False, headers={"X-Z9-Token": "viewer"})[0], 403)  # not confirmed
        self.assertEqual(self.call("GET", "/api/v26/bundle/export?secrets=1", token=False)[0], 401)

    def test_a_bundle_without_secrets_keeps_the_saved_ones(self) -> None:
        bundle = self.call("GET", "/api/v26/bundle/export")[1]
        bundle["topology"] = topo("Imported")
        bundle["settings"]["routeros"]["devices"][0]["host"] = "192.0.2.10"
        bundle["settings"]["routeros"]["devices"].append({"id": "r2", "host": "192.0.2.11", "password": ""})
        bundle["racks"] = {"racks": []}
        self.assertEqual((self.call("POST", "/api/v26/bundle/import", bundle)[0], self.labels()), (403, ["Synthetic"]))
        st, res = self.call("POST", "/api/v26/bundle/import", bundle, headers=self.confirmed())
        self.assertEqual((st, res["restoredTopology"], res["restoredSettings"], self.labels(), self.backed_up()), (200, True, True, ["Imported"], ["Synthetic"]))
        now = self.sm._read_settings_file()
        self.assertEqual([(d["host"], d["password"]) for d in now["routeros"]["devices"]], [("192.0.2.10", ""), ("192.0.2.11", "")])  # a new address never gets the saved password
        self.assertEqual((now["networkDevices"][0]["password"], now["dnsBlockerSecret"], now["snmp"]["community"], now["googleDrive"]["clientSecret"], now["security"]["pinHash"]),
                         ("syn-omada", "syn-dns", "syn-community", "syn-drive", self.pin_hash))
        self.assertEqual(self.call("GET", "/api/auth/status")[0], 200)  # still signed in with the same PIN
        self.assertEqual(self.call("POST", "/api/v26/bundle/import", {"format": "x"})[0], 400)
        self.assertEqual(self.call("POST", "/api/v26/bundle/import", bundle, token=False)[0], 401)

    def test_racks_and_wake_schedules_move_too(self) -> None:
        self.assertEqual([self.call("GET", "/api/v26/bundle/export")[1][k] for k in ("racks", "wolAutomation")], [None, None])
        z9_racks.save_rack_cabinets(self.d, [{"id": "r1", "name": "Synthetic rack", "slots": [{"label": "Switch", "startU": 3}]}])
        z9_wake_schedules.save_wol_config(self.d, {"groups": [{"id": "g1", "name": "Office", "macs": ["02:00:00:00:00:01"]}], "schedules": [{"id": "s1", "groupId": "g1", "timeHHMM": "07:30"}]})
        files = [z9_racks.rack_file(self.d), z9_wake_schedules.wol_file(self.d)]
        for f in files:
            self.addCleanup(f.unlink, missing_ok=True)
        saved, bundle = [f.read_bytes() for f in files], self.call("GET", "/api/v26/bundle/export")[1]
        for f in files:
            f.unlink()
        st, res = self.call("POST", "/api/v26/bundle/import", {"topology": bundle["topology"], "racks": bundle["racks"], "wolAutomation": bundle["wolAutomation"]})
        self.assertEqual((st, res["restored"], [f.read_bytes() for f in files]), (200, ["map", "racks", "wake schedules"], saved))
        self.assertEqual(self.call("POST", "/api/v26/bundle/import", {"topology": bundle["topology"], "racks": None, "wolAutomation": None})[1]["restored"], ["map"])
        self.assertEqual([f.read_bytes() for f in files], saved, "a bundle without them changes nothing")

    def test_the_admin_pin_of_this_server_stays(self) -> None:
        st, _ = self.call("POST", "/api/v26/bundle/import", {"settings": {"security": {"pinHash": "of-another-server", "requireLogin": True}}}, headers=self.confirmed())
        self.assertEqual((st, self.sm._read_settings_file()["security"]["pinHash"]), (200, self.pin_hash))

    def test_a_damaged_map_changes_nothing(self) -> None:
        for bad in ({"nodes": "x", "links": []}, {"nodes": [1]}, {"nodes": [{"label": "no id"}]}, {"meta": 5, "nodes": []}, []):
            st, res = self.call("POST", "/api/v26/bundle/import", {"topology": bad, "settings": {"snmp": {"community": "new"}}}, headers=self.confirmed())
            self.assertEqual((st, res["error_key"]), (400, "bundleErrMap"), bad)
            self.assertEqual(self.zipped({"topology.json": bad})[1]["error_key"], "bundleErrMap")
        self.assertEqual((self.labels(), self.backed_up(), self.sm._read_settings_file()["snmp"]["community"]), (["Synthetic"], [], "syn-community"))

    def test_no_backup_no_import(self) -> None:
        with mock.patch.object(type(self.sm._backups), "create_backup", side_effect=OSError("disk full")):
            st, res = self.call("POST", "/api/v26/bundle/import", {"topology": topo("Imported")})
        self.assertEqual((st, res["error_key"], self.labels()), (400, "bakErrFirst", ["Synthetic"]))

    def test_the_version_of_the_map_only_goes_up(self) -> None:
        old = {**topo("Old"), "meta": {"version": 1, "pgVersion": 7}}
        self.assertEqual(self.call("POST", "/api/v26/bundle/import", {"topology": old})[0], 200)
        now = self.sm.load_topology()
        self.assertEqual((now["meta"]["version"], now["meta"].get("pgVersion"), now["nodes"][0]["x"], now["nodes"][0]["y"]), (4, None, 80, 80))  # placed: the page could not draw it

    def test_map_bundle_zip_out_and_in(self) -> None:
        name = self.call("POST", "/api/images", {"dataUrl": "data:image/png;base64," + base64.b64encode(PNG).decode()})[1]["filename"]
        st, raw, hdr = self.raw("GET", "/api/export-bundle")
        self.assertEqual((st, hdr["Content-Type"], hdr["Content-Disposition"]), (200, "application/zip", 'attachment; filename="lanmap-bundle-v3.zip"'))
        with zipfile.ZipFile(io.BytesIO(raw)) as zf:
            self.assertEqual(json.loads(zf.read("topology.json"))["nodes"][0]["label"], "Synthetic")
            self.assertEqual(zf.read("images/" + name), PNG)
        self.call("POST", "/api/images/delete", {"filename": name})
        self.save_map(topo("Changed"))
        st, res, _ = self.raw("POST", "/api/import-bundle", raw, headers={"Content-Type": "application/zip"})
        self.assertEqual((st, json.loads(res)["restoredImages"], self.labels(), self.backed_up()), (200, 1, ["Synthetic"], ["Changed"]))
        self.assertEqual(self.raw("GET", "/api/images/" + name)[1], PNG)
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as zf:
            zf.writestr("other.txt", "x")
        for bad in (b"not a zip", buf.getvalue()):
            st, raw, _ = self.raw("POST", "/api/import-bundle", bad, headers={"Content-Type": "application/zip"})
            self.assertEqual((st, json.loads(raw)["error_key"]), (400, "bundleErrFile"))
        self.assertEqual(self.raw("GET", "/api/export-bundle", token=False)[0], 401)


    def test_zip_brings_history_and_macs_and_only_pictures(self) -> None:
        history = {"version": 1, "events": [{"ts": "2026-01-01T00:00:00Z", "type": "syn-event"}]}
        st, res = self.zipped({"topology.json": topo("Zipped"), "history.json": history, "mac-cache.json": {"020000": {"vendor": "Syn"}},
                               "images/ok-1.png": PNG, "images/evil.html": "<script>", "images/fake.png": "text", "images/a b.png": PNG, "images/../x.png": PNG})
        self.assertEqual((st, res["restoredImages"], res["skippedImages"], res["restoredHistory"], self.labels()), (200, 1, 4, True, ["Zipped"]), res)
        self.assertEqual(sorted(p.name for p in (self.d / "images").iterdir() if p.name in ("ok-1.png", "evil.html", "fake.png", "a b.png")), ["ok-1.png"])
        self.assertIn("syn-event", (self.d / "history.json").read_text(encoding="utf-8"))
        self.assertIn("Syn", (self.d / "mac-cache.json").read_text(encoding="utf-8"))


class SecretRuleTests(unittest.TestCase):
    def test_what_leaves(self) -> None:
        out = _strip_secrets({"tokens": ["syn-a"], "keys": {"x": "syn-b"}, "pin": "syn-c", "headers": {"Authorization": "syn-d"}, "hotkey": "k",
                              "url": "https://syn-user:syn-pass@h.example/p?token=syn-e&n=1", "shippingInfo": "s"})
        self.assertEqual(out, {"tokens": [], "keys": {"x": ""}, "pin": "", "headers": {"Authorization": ""}, "hotkey": "k",
                               "url": "https://h.example/p?token=&n=1", "shippingInfo": "s"})

    def merged(self, current: dict, imported: dict) -> dict:
        merge_bundle_settings(current, imported)
        return current

    def test_a_saved_secret_follows_only_its_own_address(self) -> None:
        now = {"truenasUrl": "https://a", "truenasApiKey": "k1", "dnsUrl": "https://d", "dnsSecret": "k2", "hub": {"host": "h1", "sub": {"token": "k3"}}}
        got = self.merged(json.loads(json.dumps(now)), {"truenasUrl": "https://evil", "truenasApiKey": "", "dnsUrl": "https://d", "dnsSecret": "", "hub": {"host": "h2", "sub": {"token": ""}}})
        self.assertEqual((got["truenasApiKey"], got["dnsSecret"], got["hub"]["sub"]["token"]), ("", "k2", ""))
        self.assertEqual(self.merged(json.loads(json.dumps(now)), _strip_secrets(now)), now)

    def test_an_address_with_a_sign_in_survives_its_own_bundle(self) -> None:
        now = {"cam": {"url": "rtsp://u:p@192.0.2.7/s", "password": "k"}}
        self.assertEqual(self.merged(json.loads(json.dumps(now)), _strip_secrets(now)), now)


class PictureAndBaselineTests(Base):
    def test_pictures(self) -> None:
        st, res = self.call("POST", "/api/images", {"dataUrl": "data:image/png;base64," + base64.b64encode(PNG).decode(), "prefix": "Rack 1"})
        self.assertEqual((st, res["filename"][:6]), (200, "rack1-"), res)
        st, raw, hdr = self.raw("GET", res["url"])
        self.assertEqual((st, raw, hdr["Content-Type"], "sandbox" in hdr["Content-Security-Policy"], hdr["X-Content-Type-Options"]), (200, PNG, "image/png", True, "nosniff"))
        svg = self.call("POST", "/api/images", {"dataUrl": "data:image/svg+xml,<svg onload='x()'><script>y()</script></svg>"})[1]["url"]
        self.assertNotIn(b"script", self.raw("GET", svg)[1])
        self.assertEqual(self.call("POST", "/api/images/delete", {"filename": res["filename"]}), (200, {"ok": True, "deleted": True}))
        self.assertEqual(self.raw("GET", res["url"])[0], 404)
        for body in ({"dataUrl": "data:text/html,x"}, {"dataUrl": "data:image/png;base64,AAAA"}, ["x"]):
            self.assertEqual(self.call("POST", "/api/images", body)[0], 400)
        self.assertEqual(self.call("POST", "/api/images/delete", {"filename": "../settings.json"})[0], 400)
        self.assertEqual(self.raw("GET", "/api/images/..%2Fsettings.json")[0], 400)
        self.assertEqual(self.call("POST", "/api/images", {}, token=False)[0], 401)

    def test_baseline(self) -> None:
        self.assertEqual(self.call("POST", "/api/baseline", {"action": "save"})[0], 200)
        changed = topo()
        changed["nodes"].append({"id": "n2", "label": "New", "category": "pc", "ips": []})
        self.save_map(changed)
        self.assertEqual([n["id"] for n in self.call("POST", "/api/baseline", {})[1]["addedNodes"]], ["n2"])

    def test_baseline_details_and_alert(self) -> None:
        path = self.d / "syn-baseline" / "baseline.json"
        path.parent.mkdir(exist_ok=True)
        self.addCleanup(path.unlink, missing_ok=True)
        a = {"id": "a", "label": "Router", "ips": ["192.0.2.1"], "mac": "02:00:00:00:00:01", "room": "Lab", "vlan": 10}
        b = {"id": "b", "label": "Switch", "ports": [80]}
        base = {"nodes": [a, b], "links": [{"from": "a", "to": "b"}]}
        self.assertEqual(diff_golden_baseline(path, base)["error_key"], "baselineNone")
        self.assertIsNone(report_diff(path.with_name("topology.json"), base))
        save_golden_baseline(path, base)
        told: list = []
        alert_on_drift(path.with_name("topology.json"), {"nodes": [a, b], "links": [{"from": "b", "to": "a"}]}, lambda *x: told.append(x), "now")
        self.assertEqual(told, [])  # the same cable, drawn from the other end
        new = {"nodes": [{**a, "room": "Hall", "vlan": 20}, b], "links": [{"from": "a", "to": "b", "type": "wifi"}]}
        diff = diff_golden_baseline(path, new)
        self.assertEqual(diff["changedNodes"][0]["details"], [{"what": "room", "from": "Lab", "to": "Hall"}, {"what": "vlan", "from": "10", "to": "20"}])
        self.assertEqual((diff["addedLinks"], diff["missingLinks"]), (["Router → Switch (wifi)"], ["Router → Switch (ethernet)"]))
        alert_on_drift(path.with_name("topology.json"), new, lambda *x: told.append(x), "now")
        self.assertEqual([x[3] for x in told], ["1 changed node(s), 1 missing link(s), 1 added link(s)"])
        path.write_text("{", encoding="utf-8")
        with self.assertRaises(KeyedError) as cm:
            diff_golden_baseline(path, new)
        self.assertEqual(cm.exception.key, "baselineErrBroken")
        self.assertIsNone(report_diff(path.with_name("topology.json"), new))


class SetupWizardTests(Base):
    def test_status_needs_no_sign_in(self) -> None:
        self.addCleanup(self.sm._update_settings_under_lock, lambda cur: cur.update({"onboardingComplete": True}))
        for done in (False, True):  # once set up, a stranger is not told the network
            self.sm._update_settings_under_lock(lambda cur, done=done: cur.update({"onboardingComplete": done}))
            st, res = self.call("GET", "/api/onboarding/status", token=False)
            self.assertEqual((st, res["ok"], "/" in res["detectedSubnet"], res["detectedSubnets"] == [], res["hasDemo"]), (200, True, not done, done, True))
        self.assertIn("/", self.call("GET", "/api/onboarding/status")[1]["detectedSubnet"])
        self.assertEqual(self.call("POST", "/api/onboarding/complete", {}, token=False)[0], 401)
        self.assertEqual(self.call("POST", "/api/onboarding/reset", {}, token=False)[0], 401)

    def test_blank_demo_and_bad_input(self) -> None:
        st, res = self.call("POST", "/api/onboarding/complete", {"action": "blank", "subnet": "192.0.2.7/24", "lang": "fi", "theme": "dark"})
        now = self.sm.load_topology()
        self.assertEqual((st, res["scan"], now["meta"]["subnet"], now["meta"]["version"]), (200, None, "192.0.2.0/24", 4), res)
        self.assertEqual(self.backed_up(), ["Synthetic"])  # the map it replaced
        prefs = self.sm._read_settings_file()["uiPreferences"]
        self.assertEqual((prefs["lang"], prefs["theme"]), ("fi", "charcoal"))
        self.assertIs(self.call("GET", "/api/onboarding/status")[1]["needsOnboarding"], False)
        self.assertEqual(self.call("POST", "/api/onboarding/complete", {"action": "blank", "subnet": "x"})[0], 400)
        self.assertEqual(self.call("POST", "/api/onboarding/complete", {"action": "dance"})[0], 400)
        self.sm._update_settings_under_lock(lambda cur: cur.pop("onboardingComplete", None))
        for body, key in (({"subnet": "192.0.2.0/31"}, "obInvalidSubnet"), ({"subnet": "2001:db8::/64"}, "obInvalidSubnet"), ({"gateway": "router"}, "obErrGateway"), ({"action": "dance"}, "obErrAction")):
            self.assertEqual(self.call("POST", "/api/onboarding/complete", {"action": "blank", **body})[1]["error_key"], key)
        self.assertNotIn("onboardingComplete", self.sm._read_settings_file())  # refused: the wizard comes back
        self.assertEqual(self.call("POST", "/api/onboarding/complete", {"action": "demo"})[1], {"ok": True, "action": "demo"})
        self.assertGreater(len(self.labels()), 5)

    def test_scan_places_what_it_finds(self) -> None:
        asked, later = [], []

        def scan(skip_mac_lookup=False, subnet_override=None):
            asked.append((skip_mac_lookup, subnet_override))
            return {"ok": True, "newMacs": [{"mac": "02:00:00:00:00:21", "ips": ["192.0.2.21"], "hostname": "Syn PC"}, {"mac": "02:00:00:00:00:22", "ips": ["192.0.2.22"], "hostname": "Syn PC"},
                                            {"mac": "02:00:00:00:00:23", "ips": ["192.0.2.21"]}]}
        with mock.patch.object(self.sm, "run_quick_scan", scan), mock.patch.object(self.sm, "_background_enrich_after_onboarding", lambda lookup: later.append(lookup)):
            st, res = self.call("POST", "/api/onboarding/complete", {"action": "scan", "subnet": "192.0.2.0/24", "roomName": "Lab"})
            time.sleep(0.2)
        self.assertEqual((st, res["scan"]["newMacs"], asked, later), (200, [], [(True, "192.0.2.0/24")], [False]))
        now = self.sm.load_topology()
        placed = {n["id"]: n for n in now["nodes"] if n["id"].startswith("dev-")}
        self.assertEqual(sorted(placed), ["dev-syn-pc", "dev-syn-pc-2"])
        self.assertEqual((placed["dev-syn-pc"]["room"], placed["dev-syn-pc"]["macs"]), ("Lab", ["02:00:00:00:00:21"]))
        self.assertEqual(len([x for x in now["links"] if x["to"].startswith("dev-")]), 2)


class FactoryResetTests(Base):
    def test_reset_clears_settings_and_map_but_keeps_a_backup(self) -> None:
        self.sm._update_settings_under_lock(lambda cur: cur.update({"uiPreferences": {"lang": "fi"}}))
        self.sm._last_new_macs = [{"mac": "02:00:00:00:00:99"}]
        (self.d / "baseline.json").write_text('{"nodes": [], "links": []}', encoding="utf-8")
        self.assertEqual(self.call("POST", "/api/onboarding/reset", {})[0], 403)  # not confirmed
        headers = self.confirmed()
        with mock.patch.object(type(self.sm._backups), "create_backup", side_effect=OSError("disk full")):
            self.assertEqual(self.call("POST", "/api/onboarding/reset", {}, headers=headers)[1]["error_key"], "bakErrFirst")
        self.assertEqual(self.sm._read_settings_file()["uiPreferences"], {"lang": "fi"})
        self.assertEqual(self.call("POST", "/api/onboarding/reset", {}, headers=self.confirmed()), (200, {"ok": True, "needsOnboarding": True}))
        self.assertEqual((self.sm._read_settings_file().get("uiPreferences"), self.sm._last_new_macs, "Synthetic" in self.labels()), (None, [], False))
        self.assertEqual(self.backed_up(), ["Synthetic"])
        self.assertEqual((self.sm.load_topology()["meta"]["version"], (self.d / "baseline.json").exists()), (4, False))


if __name__ == "__main__":
    unittest.main()
