"""The routes the UI is built on, on a real server: loading and saving the map (with and without Business Mode), who is online
and the live event stream, settings, integration tests, ping, metrics, guest links, and the update check and self-update
(GitHub and the update itself are always faked)."""
from __future__ import annotations

import io
import json
import sys
import time
import types
import unittest
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from unittest import mock

from live_server import REAL_URLOPEN, LiveServerCase


class MapAndSettingsRouteTests(LiveServerCase):
    def setUp(self) -> None:
        self.save_map({"meta": {"version": 1}, "links": [], "nodes": [{"id": "pc", "label": "Office PC", "category": "pc", "ips": ["192.0.2.5"], "mac": "02:00:00:00:00:0A", "online": True}]})

    def patch(self, target, name, value) -> None:
        p = mock.patch.object(target, name, value)
        p.start()
        self.addCleanup(p.stop)

    def patch_everywhere(self, name, value) -> None:
        for mod in list(sys.modules.values()):
            if getattr(mod, "__name__", "").startswith(("lannoc_", "serve_map")) and callable(getattr(mod, name, None)):
                self.patch(mod, name, value)

    def settings(self, **values) -> None:
        """Changes settings for this test only."""
        before = {k: self.sm._read_settings_file().get(k) for k in values}
        self.sm._update_settings_under_lock(lambda cur: cur.update(values))
        self.addCleanup(self.sm._update_settings_under_lock, lambda cur: [cur.pop(k, None) if v is None else cur.update({k: v}) for k, v in before.items()])

    # --- the map --------------------------------------------------------------------------------------------------
    def test_reading_the_map(self) -> None:
        self.assertEqual(self.call("GET", "/api/topology")[1]["nodes"][0]["label"], "Office PC")
        self.assertEqual(self.call("GET", "/topology.json")[1]["nodes"][0]["label"], "Office PC")
        st, raw, _ = self.raw("GET", "/topology-data.js")
        self.assertTrue(st == 200 and raw.startswith(b"window.TOPOLOGY_DATA = {") and b"Office PC" in raw)
        st, raw, hdr = self.raw("GET", "/metrics")
        self.assertTrue(st == 200 and b"lanmap_nodes_total 1" in raw and "version=0.0.4" in hdr["Content-Type"])
        for path in ("/api/topology", "/topology.json", "/metrics"):
            self.assertEqual(self.raw("GET", path, token=False)[0], 401, path)
        self.assertNotIn(b"Office PC", self.raw("GET", "/topology-data.js", token=False)[1])

    def test_saving_the_map(self) -> None:
        old = self.sm._last_new_macs
        self.addCleanup(setattr, self.sm, "_last_new_macs", old)
        self.sm._last_new_macs = [{"mac": "02:00:00:00:00:0A"}, {"mac": "02:00:00:00:00:0B"}]
        topo = self.call("GET", "/api/topology")[1]
        topo["nodes"][0]["label"] = "Renamed"
        had = len(self.sm._backups.list_backups())
        st, res = self.call("POST", "/api/save-topology", topo)
        self.assertEqual((st, res["version"], bool(res["savedAt"]), self.sm.load_topology()["nodes"][0]["label"]), (200, 2, True, "Renamed"))
        self.assertEqual((len(self.sm._backups.list_backups()) - had, self.sm._last_new_macs), (1, [{"mac": "02:00:00:00:00:0B"}]))
        self.assertEqual(self.raw("POST", "/api/save-topology", topo, token=False)[0], 401)

    def test_a_broken_map_is_refused(self) -> None:
        for bad in ({"nodes": []}, {"nodes": {}, "links": []}, [], {"nodes": ["junk"], "links": []}, {"nodes": [], "links": ["junk"]}, {"nodes": [], "links": [], "meta": "junk"}):
            self.assertEqual(self.raw("POST", "/api/save-topology", bad)[0], 400, bad)
            self.assertEqual(self.sm.load_topology()["nodes"][0]["label"], "Office PC", bad)

    def test_the_map_version_never_goes_back(self) -> None:
        mine = self.call("GET", "/api/topology")[1]  # version 1; meanwhile scans take the server to 7
        self.save_map({**mine, "meta": {"version": 7}})
        self.assertEqual(self.call("POST", "/api/save-topology", mine)[1]["version"], 8)

    def test_a_failed_backup_does_not_fail_the_save(self) -> None:
        topo = self.call("GET", "/api/topology")[1]
        topo["nodes"][0]["label"] = "Saved"

        def full(*a, **k):
            raise OSError("disk full")
        with mock.patch.object(self.sm._backups, "create_backup", full):
            self.assertEqual(self.call("POST", "/api/save-topology", topo)[0], 200)
        self.assertEqual(self.sm.load_topology()["nodes"][0]["label"], "Saved")

    # --- Business Mode: the map is also in the database -------------------------------------------------------------
    def business(self) -> None:
        import business_mode as bm
        name = f"bm-{time.time_ns()}.db"
        cfg = {"enabled": True, "dsn": "sqlite://" + str(self.d / name).replace("\\", "/")}
        with bm.open_db_client(cfg["dsn"]) as db:
            bm.ensure_schema(db)
        self.settings(businessMode=cfg)

    def test_saving_twice_in_business_mode(self) -> None:
        self.business()
        self.assertEqual(self.call("POST", "/api/save-topology", self.call("GET", "/api/topology")[1])[0], 200)
        mine, theirs = (self.call("GET", "/api/topology")[1] for _ in range(2))  # two browsers load the map
        self.assertEqual(mine["meta"]["pgVersion"], 1)
        for i in range(2):  # what the browser does: it takes over what the answer says, and saves again
            st, res = self.call("POST", "/api/save-topology", mine)
            self.assertEqual(st, 200, (i, res))
            mine["meta"].update({k: res[k] for k in ("version", "pgVersion") if k in res})
        self.assertEqual(mine["meta"]["pgVersion"], 3)
        st, res = self.call("POST", "/api/save-topology", theirs)  # the other one saves its older copy
        self.assertEqual((st, res.get("conflict")), (409, True), res)

    # --- presence and live events ---------------------------------------------------------------------------------
    def test_presence(self) -> None:
        st, res = self.call("GET", "/api/v35/presence?clientId=syn1&tab=rack")
        self.assertTrue(st == 200 and res["count"] >= 1 and "rack" in [u["tab"] for u in res["users"]] and "lastUpdate" in res)
        self.assertEqual(self.raw("GET", "/api/v35/presence", token=False)[0], 401)

    def test_event_stream_ends_and_names_the_current_version(self) -> None:
        real = time.sleep
        for mod in [self.sm, *[m for n, m in list(sys.modules.items()) if n.startswith("lannoc_") and hasattr(m, "_route_events_stream")]]:
            self.patch(mod, "time", types.SimpleNamespace(**{**{k: getattr(time, k) for k in dir(time) if not k.startswith("_")}, "sleep": lambda s: real(0.01)}))
        self.patch(self.sm, "_bm_last_update_event", {"pgVersion": 5, "updatedBy": "syn", "ts": 1.0})
        req = urllib.request.Request(self.base + "/api/v35/events", headers={"X-LanMap-Token": self.token})
        with REAL_URLOPEN(req, timeout=4) as r:
            self.assertEqual(r.headers["Content-Type"], "text/event-stream")
            try:
                text = r.read().decode("utf-8")  # to the end: the browser reconnects only when the stream ends
            except TimeoutError:
                self.fail("the stream sent its events and then stayed open without a sign of life")
        self.assertIn("event: ping", text)
        self.assertIn('"pgVersion": 5', text)  # a save made between two connections is not missed
        self.assertEqual(self.raw("GET", "/api/v35/events", token=False)[0], 401)

    # --- settings -------------------------------------------------------------------------------------------------
    def test_settings(self) -> None:
        self.settings(dnsBlockerSecret="syn-secret-1", speedtestTracker={"token": "syn-secret-2"}, dnsGuard={"url": "http://192.0.2.52", "token": "syn-secret-3"},
                      googleDrive={"clientSecret": "syn-secret-4", "refreshToken": "syn-secret-5"})
        st, raw, _ = self.raw("GET", "/api/settings")
        self.assertTrue(st == 200 and b"syn-secret" not in raw)
        self.assertEqual(json.loads(raw)["speedtestTracker"]["host"], "")  # never typed in: nothing is made up
        self.assertEqual(self.raw("GET", "/api/settings", token=False)[0], 401)
        st, res = self.call("POST", "/api/settings", {"uiPreferences": {"syn": 1}})
        self.assertEqual((st, self.sm._read_settings_file()["uiPreferences"].get("syn")), (200, 1), res)
        self.assertEqual(self.raw("POST", "/api/settings", b"{broken")[0], 400)
        self.assertEqual(self.raw("POST", "/api/settings", [1])[0], 400)
        self.assertEqual(self.raw("POST", "/api/settings", {}, token=False)[0], 401)

    def test_speedtest_tracker_needs_an_address(self) -> None:
        import lannoc_ops
        asked = []
        self.patch(lannoc_ops, "fetch_speedtest_tracker", lambda host, **k: asked.append(host) or {"ok": True})
        self.settings(speedtestTracker={})
        self.assertEqual((self.call("POST", "/api/speedtest-tracker/test", {})[1]["ok"], asked), (False, []))
        self.assertEqual((self.call("POST", "/api/speedtest-tracker/test", {"host": "192.0.2.9"})[1]["ok"], asked), (True, ["192.0.2.9"]))

    def test_integration_test(self) -> None:
        seen = []
        self.patch_everywhere("test_integration_connection", lambda *a, **k: seen.append((a, k)) or {"ok": True})
        self.assertEqual(self.call("POST", "/api/integrations/test", {"kind": "nope"})[0], 400)
        self.assertEqual(self.call("POST", "/api/integrations/test", {"kind": "prusa", "host": "192.0.2.7", "apiKey": "k"}), (200, {"ok": True}))
        self.call("POST", "/api/integrations/test", {"kind": "windows", "host": "192.0.2.8, 192.0.2.9", "user": "u", "apiKey": "p", "port": 2222})
        self.assertEqual(seen, [(("prusa", "192.0.2.7", "k"), {}), (("windows", "192.0.2.8", "p"), {"port": 2222, "user": "u"})])
        self.assertEqual(self.raw("POST", "/api/integrations/test", {}, token=False)[0], 401)

    def test_ping_latency_scan_and_guest(self) -> None:
        st, res = self.call("GET", "/api/ping", token=False)
        self.assertEqual((st, res["service"], res["version"], "save-topology" in res["capabilities"]), (200, "lanmap", self.sm.APP_VERSION, True))
        self.patch(self.sm._wan_latency, "get_status", lambda refresh=False: {"ok": True, "refresh": refresh})
        self.assertEqual(self.call("GET", "/api/wan-latency?refresh=1"), (200, {"ok": True, "refresh": True}))
        self.patch(self.sm, "run_quick_scan", lambda *a, **k: {"ok": True, "online": 3})
        self.assertEqual(self.call("POST", "/api/quick-scan", {}), (200, {"ok": True, "online": 3}))
        self.assertEqual(self.raw("POST", "/api/quick-scan", {}, token=False)[0], 401)
        import lannoc_saved_views as sv
        tok = sv.create_guest_token(self.d, "Synthetic")["token"]
        self.assertEqual([self.call("GET", "/api/noc/guest/check?guest=" + g, token=False)[1]["readOnly"] for g in (tok, "wrong", "")], [True, False, False])

    # --- updates --------------------------------------------------------------------------------------------------
    def release(self) -> None:
        import lannoc_self_update as su
        base = "https://github.com/stsfin/lannoc/releases/download/v99.0.0/"
        rel = {"tag_name": "v99.0.0", "name": "Synthetic", "html_url": base, "body": "notes", "assets": [
            {"name": n, "browser_download_url": base + n} for n in ("lannoc-agent-windows-x86_64.exe", "LAN-NOC-Setup-99.0.0.exe", "LAN-NOC-Setup-SHA256SUMS.txt")]}

        class Answer(io.BytesIO):
            status = 200
        self.patch(urllib.request, "urlopen", lambda *a, **k: Answer(json.dumps(rel).encode("utf-8")))
        self.patch(su, "_RELEASE_CACHE", {"ts": 0.0, "data": None})

    def test_update_check_offers_the_server_installer(self) -> None:
        self.release()
        old = self.call("GET", "/api/v25/update-check?force=1")[1]
        new = self.call("GET", "/api/v39/update/check?force=1")[1]
        self.assertEqual((old["updateAvailable"], old["latestVersion"], new["updateAvailable"], new["latestVersion"]), (True, "99.0.0", True, "99.0.0"))
        self.assertTrue(new["windowsAssetUrl"].endswith("/LAN-NOC-Setup-99.0.0.exe"))
        self.assertTrue(old["windowsInstallerUrl"].endswith("/LAN-NOC-Setup-99.0.0.exe"), old["windowsInstallerUrl"])

    def test_update_webhook_is_for_administrators(self) -> None:
        self.settings(selfUpdate={})
        hook = "https://portainer.example/api/webhooks/syn-secret-id"
        res = self.call("POST", "/api/v39/update/config", {"autoCheck": False, "webhookUrl": hook, "webhookToken": "syn-tok"})[1]
        self.assertEqual(res["config"], {"autoCheck": False, "webhookUrl": hook, "webhookToken": "", "hasToken": True})
        self.assertEqual(self.call("GET", "/api/v39/update/config")[1]["config"]["webhookUrl"], hook)
        self.assertEqual(self.call("POST", "/api/v39/update/config", {"webhookUrl": "file:///etc"})[0], 400)
        self.settings(businessMode={"enabled": True})
        self.patch(self.sm, "bm_get_session_user", lambda s, tok: {"username": "syn", "permissions": ["map:read"], "groups": []} if tok == "bm-user" else None)
        st, raw, _ = self.raw("GET", "/api/v39/update/config", token=False, headers={"X-LanMap-Token": "bm-user"})
        self.assertEqual((st, b"syn-secret-id" in raw, json.loads(raw)["config"]["autoCheck"]), (200, False, False), raw)

    def test_update_makes_a_backup_first(self) -> None:
        ran, had = [], len(self.sm._backups.list_backups())
        self.patch_everywhere("perform_self_update", lambda saved, app_dir, version, backup_fn=None: (backup_fn(), ran.append(version), {"ok": True, "restarting": True})[-1])
        self.assertEqual(self.raw("POST", "/api/v39/update/apply", {}, token=False)[0], 401)
        self.assertEqual(ran, [])
        self.assertEqual(self.call("POST", "/api/v39/update/apply", {}), (200, {"ok": True, "restarting": True}))
        self.assertEqual((ran, len(self.sm._backups.list_backups()) - had), ([self.sm.APP_VERSION], 1))

    def test_one_update_at_a_time_and_none_without_its_backup(self) -> None:
        import lannoc_self_update as su
        called = []

        class Answer(io.BytesIO):
            status = 200
        self.patch(su, "detect_runtime_mode", lambda app_dir: "docker")
        self.patch(urllib.request, "urlopen", lambda req, **k: called.append(req.full_url) or time.sleep(0.1) or Answer(b""))
        if hasattr(su, "_LAST_UPDATE"):
            self.patch(su, "_LAST_UPDATE", {"ts": 0.0, "result": None})
        hook = "https://portainer.example/hook"
        self.settings(selfUpdate={"webhookUrl": hook})

        def full(*a, **k):
            raise OSError("disk full")
        with mock.patch.object(self.sm._backups, "create_backup", full):
            st, res = self.call("POST", "/api/v39/update/apply", {})
        self.assertEqual((st, res.get("error_key"), called), (400, "v39UpdBackupFailed", []))
        with ThreadPoolExecutor(2) as pool:
            got = list(pool.map(lambda _: self.call("POST", "/api/v39/update/apply", {}), range(2)))
        self.assertEqual((called, [g[1]["ok"] for g in got]), ([hook], [True, True]))


if __name__ == "__main__":
    unittest.main()
