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

PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 20


def topo(label: str = "Synthetic") -> dict:
    return {"meta": {"version": 3}, "links": [], "nodes": [{"id": "n1", "label": label, "category": "pc", "ips": ["192.0.2.5"]}]}


class Base(LiveServerCase):
    def setUp(self) -> None:
        self.sm.save_topology(topo())
        for f in (self.d / "backups").glob("*.json"):
            f.unlink()

    def labels(self) -> list[str]:
        return [n["label"] for n in self.sm.load_topology()["nodes"]]

    def backed_up(self) -> list[str]:
        return [json.loads(f.read_text(encoding="utf-8"))["nodes"][0]["label"] for f in sorted((self.d / "backups").glob("*.json"))]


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
        out = self.call("GET", "/api/v26/bundle/export?secrets=1")[1]
        self.assertEqual((out["includesSecrets"], out["settings"]["routeros"]["devices"][0]["password"]), (True, "syn-ros"))

    def test_only_an_administrator_can_export(self) -> None:
        self.viewer("map:read")
        for path in ("/api/v26/bundle/export", "/api/v26/bundle/export?secrets=1"):
            st, raw, _ = self.raw("GET", path, token=False, headers={"X-LanMap-Token": "viewer"})
            self.assertEqual((st, b"syn-" in raw, b"192.0.2.9" in raw), (403, False, False), path)
        self.viewer("map:read", "settings:write")
        self.assertEqual(self.raw("GET", "/api/v26/bundle/export?secrets=1", token=False, headers={"X-LanMap-Token": "viewer"})[0], 200)
        self.assertEqual(self.call("GET", "/api/v26/bundle/export?secrets=1", token=False)[0], 401)

    def test_a_bundle_without_secrets_keeps_the_saved_ones(self) -> None:
        bundle = self.call("GET", "/api/v26/bundle/export")[1]
        bundle["topology"] = topo("Imported")
        bundle["settings"]["routeros"]["devices"][0]["host"] = "192.0.2.10"
        bundle["settings"]["routeros"]["devices"].append({"id": "r2", "host": "192.0.2.11", "password": ""})
        bundle["racks"] = {"racks": []}
        st, res = self.call("POST", "/api/v26/bundle/import", bundle)
        self.assertEqual((st, res["restoredTopology"], res["restoredSettings"], self.labels(), self.backed_up()), (200, True, True, ["Imported"], ["Synthetic"]))
        now = self.sm._read_settings_file()
        self.assertEqual([(d["host"], d["password"]) for d in now["routeros"]["devices"]], [("192.0.2.10", "syn-ros"), ("192.0.2.11", "")])
        self.assertEqual((now["networkDevices"][0]["password"], now["dnsBlockerSecret"], now["snmp"]["community"], now["googleDrive"]["clientSecret"], now["security"]["pinHash"]),
                         ("syn-omada", "syn-dns", "syn-community", "syn-drive", self.pin_hash))
        self.assertEqual(self.call("GET", "/api/auth/status")[0], 200)  # still signed in with the same PIN
        self.assertEqual(self.call("POST", "/api/v26/bundle/import", {"format": "x"})[0], 400)
        self.assertEqual(self.call("POST", "/api/v26/bundle/import", bundle, token=False)[0], 401)

    def test_map_bundle_zip_out_and_in(self) -> None:
        name = self.call("POST", "/api/images", {"dataUrl": "data:image/png;base64," + base64.b64encode(PNG).decode()})[1]["filename"]
        st, raw, hdr = self.raw("GET", "/api/export-bundle")
        self.assertEqual((st, hdr["Content-Type"], hdr["Content-Disposition"]), (200, "application/zip", 'attachment; filename="lanmap-bundle-v3.zip"'))
        with zipfile.ZipFile(io.BytesIO(raw)) as zf:
            self.assertEqual(json.loads(zf.read("topology.json"))["nodes"][0]["label"], "Synthetic")
            self.assertEqual(zf.read("images/" + name), PNG)
        self.call("POST", "/api/images/delete", {"filename": name})
        self.sm.save_topology(topo("Changed"))
        st, res, _ = self.raw("POST", "/api/import-bundle", raw, headers={"Content-Type": "application/zip"})
        self.assertEqual((st, json.loads(res)["restoredImages"], self.labels(), self.backed_up()), (200, 1, ["Synthetic"], ["Changed"]))
        self.assertEqual(self.raw("GET", "/api/images/" + name)[1], PNG)
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as zf:
            zf.writestr("other.txt", "x")
        for bad in (b"not a zip", buf.getvalue()):
            self.assertEqual(self.raw("POST", "/api/import-bundle", bad, headers={"Content-Type": "application/zip"})[0], 400)
        self.assertEqual(self.raw("GET", "/api/export-bundle", token=False)[0], 401)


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
        self.sm.save_topology(changed)
        self.assertEqual([n["id"] for n in self.call("POST", "/api/baseline", {})[1]["addedNodes"]], ["n2"])


class SetupWizardTests(Base):
    def test_status_needs_no_sign_in(self) -> None:
        st, res = self.call("GET", "/api/onboarding/status", token=False)
        self.assertEqual((st, res["ok"], "/" in res["detectedSubnet"], res["hasDemo"]), (200, True, True, True))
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
        self.assertEqual(self.call("POST", "/api/onboarding/complete", {"action": "demo"})[1], {"ok": True, "action": "demo"})
        self.assertGreater(len(self.labels()), 5)

    def test_scan_places_what_it_finds(self) -> None:
        asked, later = [], []

        def scan(skip_mac_lookup=False, subnet_override=None):
            asked.append((skip_mac_lookup, subnet_override))
            return {"ok": True, "newMacs": [{"mac": "02:00:00:00:00:21", "ips": ["192.0.2.21"], "hostname": "Syn PC"}, {"mac": "02:00:00:00:00:22", "ips": ["192.0.2.22"], "hostname": "Syn PC"},
                                            {"mac": "02:00:00:00:00:23", "ips": ["192.0.2.21"]}]}
        with mock.patch.object(self.sm, "run_quick_scan", scan), mock.patch.object(self.sm, "_background_enrich_after_onboarding", lambda: later.append(1)):
            st, res = self.call("POST", "/api/onboarding/complete", {"action": "scan", "subnet": "192.0.2.0/24", "roomName": "Lab"})
            time.sleep(0.2)
        self.assertEqual((st, res["scan"]["newMacs"], asked, later), (200, [], [(True, "192.0.2.0/24")], [1]))
        now = self.sm.load_topology()
        placed = {n["id"]: n for n in now["nodes"] if n["id"].startswith("dev-")}
        self.assertEqual(sorted(placed), ["dev-syn-pc", "dev-syn-pc-2"])
        self.assertEqual((placed["dev-syn-pc"]["room"], placed["dev-syn-pc"]["macs"]), ("Lab", ["02:00:00:00:00:21"]))
        self.assertEqual(len([x for x in now["links"] if x["to"].startswith("dev-")]), 2)


class FactoryResetTests(Base):
    def test_reset_clears_settings_and_map_but_keeps_a_backup(self) -> None:
        self.sm._update_settings_under_lock(lambda cur: cur.update({"uiPreferences": {"lang": "fi"}}))
        self.sm._last_new_macs = [{"mac": "02:00:00:00:00:99"}]
        self.assertEqual(self.call("POST", "/api/onboarding/reset", {}), (200, {"ok": True, "needsOnboarding": True}))
        self.assertEqual((self.sm._read_settings_file().get("uiPreferences"), self.sm._last_new_macs, "Synthetic" in self.labels()), (None, [], False))
        self.assertEqual(self.backed_up(), ["Synthetic"])


if __name__ == "__main__":
    unittest.main()
