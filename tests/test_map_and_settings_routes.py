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
            if getattr(mod, "__name__", "").startswith(("z9_", "serve_map")) and callable(getattr(mod, name, None)):
                self.patch(mod, name, value)

    def settings(self, **values) -> None:
        """Changes settings for this test only."""
        before = {k: self.sm._read_settings_file().get(k) for k in values}
        self.sm._update_settings_under_lock(lambda cur: cur.update(values))
        self.addCleanup(self.sm._update_settings_under_lock, lambda cur: [cur.pop(k, None) if v is None else cur.update({k: v}) for k, v in before.items()])

    def test_a_new_server_has_an_empty_map(self) -> None:
        with mock.patch.object(self.sm, "TOPOLOGY_PATH", self.sm.DATA_DIR / "no-such-folder" / "topology.json"), \
                mock.patch.object(self.sm, "ensure_topology_file"), mock.patch.object(self.sm, "pg_load_topology", return_value=None):
            topo = self.sm.load_topology()
        self.assertEqual((topo["nodes"], topo["links"]), ([], []))

    def test_the_mac_switch_of_the_outside_lookups_counts_at_once(self) -> None:
        self.addCleanup(self.call, "POST", "/api/external-lookups", {"lookups": {"macLookup": True}})
        for on in (False, True):
            self.assertEqual(self.call("POST", "/api/external-lookups", {"lookups": {"macLookup": on}})[1]["lookups"]["macLookup"], on)
            self.assertEqual(self.sm._get_raw_maclookup_settings()["enabled"], on)
            self.assertEqual(self.call("GET", "/api/settings")[1]["maclookup"]["enabled"], on)

    # --- the map --------------------------------------------------------------------------------------------------
    def test_reading_the_map(self) -> None:
        self.assertEqual(self.call("GET", "/api/topology")[1]["nodes"][0]["label"], "Office PC")
        self.assertEqual(self.call("GET", "/topology.json")[1]["nodes"][0]["label"], "Office PC")
        st, raw, hdr = self.raw("GET", "/topology-data.js")
        self.assertEqual(hdr.get("Cross-Origin-Resource-Policy"), "same-origin")  # not readable from another website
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
        self.use_emergency_session()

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
        import z9_live_presence as live
        self.patch(live, "time", types.SimpleNamespace(**{**{k: getattr(time, k) for k in dir(time) if not k.startswith("_")}, "sleep": lambda s: real(0.01)}))
        self.patch(live, "_LAST_SAVE", {"pgVersion": 5, "updatedBy": "syn", "ts": 1.0})
        req = urllib.request.Request(self.base + "/api/v35/events", headers={"X-Z9-Token": self.token})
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
        import z9_speedtest_tracker
        asked = []
        self.patch(z9_speedtest_tracker, "fetch_results", lambda base, token: asked.append(base) or {"ok": True})
        self.settings(speedtestTracker={})
        self.assertEqual((self.call("POST", "/api/speedtest-tracker/test", {})[1]["ok"], asked), (False, []))
        self.assertEqual((self.call("POST", "/api/speedtest-tracker/test", {"host": "192.0.2.9"})[1]["ok"], asked), (True, ["http://192.0.2.9"]))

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
        self.assertEqual((st, res["service"], res["version"], "save-topology" in res["capabilities"], "newMacCount" in res), (200, "lanmap", self.sm.APP_VERSION, True, False))
        self.patch(self.sm._wan_latency, "get_status", lambda refresh=False: {"ok": True, "refresh": refresh})
        self.assertEqual(self.call("GET", "/api/wan-latency?refresh=1"), (200, {"ok": True, "refresh": True}))
        self.patch(self.sm, "run_quick_scan", lambda *a, **k: {"ok": True, "online": 3})
        self.assertEqual(self.call("POST", "/api/quick-scan", {}), (200, {"ok": True, "online": 3}))
        self.assertEqual(self.raw("POST", "/api/quick-scan", {}, token=False)[0], 401)
        import z9_guest_links as sv
        tok = sv.create_guest_token(self.d, "Synthetic")["token"]
        self.assertEqual([self.call("GET", "/api/noc/guest/check?guest=" + g, token=False)[1]["readOnly"] for g in (tok, "wrong", "")], [True, False, False])

    # --- integrations, settings kept safe ---------------------------------------------------------------------------
    def test_more_windows_servers_and_the_switches_are_used(self) -> None:
        from z9_metrics_probes import plan_metrics_targets
        self.settings(integrations={})
        self.addCleanup(self.sm.load_runtime_settings)
        two = [{"host": "192.0.2.61", "port": 2222, "user": "u2", "pass": "syn-p2"}]
        self.call("POST", "/api/settings", {"integrations": {"windowsHost": "192.0.2.60", "windowsUser": "u1", "windowsPass": "syn-p1", "windowsServers": two, "truenasHost": "192.0.2.62", "truenasEnabled": False}})
        got = self.call("GET", "/api/settings")[1]["integrations"]
        self.assertEqual(got["windowsServers"], [{"host": "192.0.2.61", "port": 2222, "user": "u2", "hasPass": True}])
        self.assertIs(got["truenasEnabled"], False)
        self.call("POST", "/api/settings", {"integrations": {"windowsServers": [{**two[0], "pass": ""}]}})  # the page leaves a saved password out
        cfg = self.sm._get_raw_integrations_settings()
        topo = {"nodes": [{"id": "a", "ips": ["192.0.2.60"]}, {"id": "b", "ips": ["192.0.2.61"]}, {"id": "nas", "ips": ["192.0.2.62"]}]}
        jobs = {j["nodeId"]: (j["windowsUser"], j["windowsPass"], j["windowsPort"]) for j in plan_metrics_targets(topo, cfg)}
        self.assertEqual(jobs, {"a": ("u1", "syn-p1", 22), "b": ("u2", "syn-p2", 2222)})  # and not the TrueNAS that is off
        import z9_power_actions as pa
        sent = []
        self.patch(pa, "remote_power_action", lambda kind, host, action, **k: sent.append((host, k["user"], k["secret"], k["port"])) or {"ok": True})
        self.save_map({"meta": {"version": 1}, "links": [], **topo})
        self.call("POST", "/api/power-action", {"kind": "windows", "host": "192.0.2.61", "action": "reboot"})
        self.assertEqual(sent, [("192.0.2.61", "u2", "syn-p2", 2222)])

    def test_a_saved_key_is_only_tried_at_its_own_address(self) -> None:
        self.settings(integrations={})
        self.addCleanup(self.sm.load_runtime_settings)
        self.call("POST", "/api/settings", {"integrations": {"prusaHost": "192.0.2.7", "prusaApiKey": "syn-k", "windowsHost": "192.0.2.8", "windowsUser": "u", "windowsPass": "syn-w"}})
        seen = []
        self.patch_everywhere("test_integration_connection", lambda kind, host, key="", **k: seen.append((host, key)) or {"ok": True})
        for kind, own in (("prusa", "192.0.2.7"), ("windows", "192.0.2.8")):
            self.assertEqual(self.call("POST", "/api/integrations/test", {"kind": kind, "host": "192.0.2.99"})[1].get("error_key"), "errSecretNewAddress")
            self.assertTrue(self.call("POST", "/api/integrations/test", {"kind": kind, "host": own})[1]["ok"])
        self.assertEqual(seen, [("192.0.2.7", "syn-k"), ("192.0.2.8", "syn-w")])

    def test_a_switch_saved_by_an_older_version_does_not_count(self) -> None:
        self.settings(integrations={"truenasHost": "192.0.2.62", "truenasEnabled": False})  # that page showed it as on
        self.addCleanup(self.sm.load_runtime_settings)
        self.sm.load_runtime_settings()
        self.assertIs(self.call("GET", "/api/settings")[1]["integrations"]["truenasEnabled"], True)

    def test_a_damaged_settings_file_is_kept(self) -> None:
        path = self.sm.SETTINGS_PATH
        before = path.read_bytes() if path.exists() else b"{}"
        self.addCleanup(self.sm.load_runtime_settings)
        self.addCleanup(path.write_bytes, before)
        path.write_bytes(b'{"security": {"pinHash": "syn"}, "snmp": {"comm')
        self.sm._update_settings_under_lock(lambda cur: cur.update(syn=1))
        kept = list(path.parent.glob("settings.damaged-*.json"))
        self.assertEqual([k.read_bytes()[:12] for k in kept], [b'{"security":'])
        for k in kept:
            k.unlink()

        def locked(*a, **k):
            raise PermissionError("in use")
        good = b'{"syn": 5}'
        path.write_bytes(good)
        with mock.patch.object(self.sm, "read_text_file", locked), self.assertRaises(ValueError) as refused:
            self.sm._update_settings_under_lock(lambda cur: cur.update(syn=2))
        self.assertEqual((path.read_bytes(), refused.exception.refusal()["error_key"]), (good, "setErrUnreadable"))

    def test_an_old_swos_password_survives_a_save(self) -> None:
        self.settings(swos={"enabled": True, "host": "192.0.2.30", "user": "admin", "password": "syn-sw"})
        self.addCleanup(self.sm.load_runtime_settings)
        self.sm.load_runtime_settings()
        shown = self.call("GET", "/api/settings")[1]["swos"]["switches"]
        self.assertIs(shown[0]["hasPassword"], True)
        self.call("POST", "/api/settings", {"swos": {"switches": shown}})
        self.assertEqual(self.sm._read_settings_file()["swos"]["switches"][0]["password"], "syn-sw")

    def test_dns_guard_keeps_what_was_not_sent(self) -> None:
        self.settings(dnsGuard={"enabled": True, "url": "http://192.0.2.52", "token": "t"})
        self.call("POST", "/api/settings", {"dnsGuard": {"enabled": False}})
        self.assertEqual(self.sm._read_settings_file()["dnsGuard"]["url"], "http://192.0.2.52")

    def test_settings_for_users_who_may_not_change_them(self) -> None:
        self.use_emergency_session()
        self.settings(businessMode={"enabled": True}, dnsGuard={"url": "http://syn-dns.example"}, uiPreferences={"theme": "syn-theme"},
                      googleDrive={"clientId": "syn-client"}, routeros={"enabled": True, "devices": [{"host": "192.0.2.31", "user": "syn-ros"}]})
        self.sm.load_runtime_settings()
        self.addCleanup(self.sm.load_runtime_settings)
        self.patch(self.sm, "bm_get_session_user", lambda s, tok: {"username": "syn", "permissions": ["map:read"], "groups": []} if tok == "bm-user" else None)
        st, raw, _ = self.raw("GET", "/api/settings", token=False, headers={"X-Z9-Token": "bm-user"})
        self.assertEqual((st, [x for x in (b"syn-dns", b"syn-client", b"syn-ros", b"192.0.2.31", b"settings.json") if x in raw]), (200, []))
        res = json.loads(raw)
        self.assertEqual((res["uiPreferences"]["theme"], res["routeros"]["enabled"], res["platform"]), ("syn-theme", True, sys.platform))
        self.assertIn("syn-ros", json.dumps(self.call("GET", "/api/settings")[1]))

    # --- the internet measurement and the scan ----------------------------------------------------------------------
    def test_latency_names_no_made_up_gateway(self) -> None:
        import z9_wan_latency as wl
        asked = []
        ok = {"avgMs": 4.0, "jitterMs": 1.0, "lossPct": 0.0}
        self.patch(wl, "run_ping_burst", lambda ip, **k: asked.append(ip) or ok)
        self.patch(wl.WanLatencyMonitor, "_measure_dns", staticmethod(lambda host: 3.0))
        self.save_map({"meta": {"version": 1}, "links": [], "nodes": []})
        mon = wl.WanLatencyMonitor(lambda: True, self.sm._get_gateway_ip)
        s = mon.sample_now()
        self.assertEqual((s["gwIp"], s["gwMs"], s["gwLossPct"], s["wanMs"], asked), ("", None, None, 4.0, ["1.1.1.1"]))
        self.assertEqual(mon.snapshot()["internetMs"], 4.0)
        later = time.monotonic() + 3600
        with mock.patch.object(wl.time, "monotonic", lambda: later):
            self.assertEqual(mon.snapshot(), {})  # an hour old: not "now" for Prometheus or a report

        def no_ping(ip, **k):
            raise RuntimeError("ping is not installed")
        self.patch(wl, "run_ping_burst", no_ping)
        self.assertIsNone(mon.sample_now()["wanLossPct"])  # not measured is not 100 % lost

    def scan(self, *live):
        sm = self.sm
        for name, val in {"get_local_host_entries": lambda n: {}, "check_internet_connectivity": lambda: (True, 5), "read_linux_arp": lambda n: {}, "run_os_discovery_tools": lambda n: {},
                          "ping_one": lambda ip: (asked.append(ip), (ip, 2 if ip in live else None))[1], "probe_topology_services": lambda t: {}}.items():
            self.patch(sm, name, val)
        asked: list[str] = []
        return self.call("POST", "/api/quick-scan", {}), asked

    def test_a_scan_without_a_network_on_the_map(self) -> None:
        for net in ("", "junk"):
            self.save_map({"meta": {"version": 1, "subnet": net}, "links": [], "nodes": []})
            self.patch(self.sm, "SUBNET_OVERRIDE", "")
            self.patch(self.sm, "detect_local_networks", lambda *a: [("198.51.100.0/24", "198.51.100.1")])
            (st, res), asked = self.scan()
            self.assertEqual((st, "198.51.100.1" in asked), (200, True), res)
        self.patch(self.sm, "detect_local_networks", lambda *a: [])
        (st, res), asked = self.scan()
        self.assertEqual((st, res.get("error_key"), asked), (400, "scanErrNoNet", []))

    def test_a_device_that_went_away_has_no_ping(self) -> None:
        self.save_map({"meta": {"version": 1, "subnet": "192.0.2.0/24"}, "links": [], "nodes": [{"id": "pc", "label": "PC", "ips": ["192.0.2.5"], "online": True, "pingMs": 7}]})
        (st, res), _ = self.scan()
        self.assertEqual((st, res["topology"]["nodes"][0]["online"], res["topology"]["nodes"][0]["pingMs"]), (200, False, None))

    def test_a_device_without_an_id_is_refused(self) -> None:
        st, res = self.call("POST", "/api/save-topology", {"meta": {}, "links": [], "nodes": [{"label": "no id"}]})
        self.assertEqual((st, res.get("error_key")), (400, "mapErrInvalid"))  # every scan would fail on it

    # --- updates --------------------------------------------------------------------------------------------------
    def release(self, *files: str) -> None:
        import z9_self_update as su
        base = "https://github.com/stsfin/lannoc/releases/download/v99.0.0/"
        rel = {"tag_name": "v99.0.0", "name": "Synthetic", "html_url": base, "body": "notes", "assets": [
            {"name": n, "browser_download_url": base + n} for n in files or ("lannoc-agent-windows-x86_64.exe", "LAN-NOC-Setup-99.0.0.exe", "LAN-NOC-Setup-SHA256SUMS.txt",
                                                                                         "Z9-Setup-99.0.0.exe", "Z9-Setup-SHA256SUMS.txt")]}

        class Answer(io.BytesIO):
            status = 200
        self.patch(urllib.request, "urlopen", lambda *a, **k: Answer(json.dumps(rel).encode("utf-8")))
        self.patch(su, "_RELEASE_CACHE", {"ts": 0.0, "data": None})

    def test_update_check_offers_the_server_installer(self) -> None:
        self.release()
        old = self.call("GET", "/api/v25/update-check?force=1")[1]
        new = self.call("GET", "/api/v39/update/check?force=1")[1]
        self.assertEqual((old["updateAvailable"], old["latestVersion"], new["updateAvailable"], new["latestVersion"]), (True, "99.0.0", True, "99.0.0"))
        self.assertTrue(new["windowsAssetUrl"].endswith("/Z9-Setup-99.0.0.exe"))
        self.assertTrue(old["windowsInstallerUrl"].endswith("/Z9-Setup-99.0.0.exe"), old["windowsInstallerUrl"])

    def test_the_installer_is_found_under_both_names_and_checked(self) -> None:
        import hashlib
        import pathlib
        import z9_self_update as su
        new, old = ("Z9-Setup-99.0.0.exe", "Z9-Setup-SHA256SUMS.txt"), ("LAN-NOC-Setup-99.0.0.exe", "LAN-NOC-Setup-SHA256SUMS.txt")
        program = b"MZ" + b"synthetic " * 12_000
        good = hashlib.sha256(program).hexdigest()
        for files, name, digest in ((new + old, new[0], good), (old + new, new[0], good), (old, old[0], good),
                                    ((new[0],) + old, old[0], good), (new[:1], "", good), (new, "", "0" * 64)):
            self.release(*files)
            answer, asked, started = urllib.request.urlopen, [], []

            def ask(req, *a, **k):
                url = str(getattr(req, "full_url", req))
                asked.append(url.rsplit("/", 1)[-1])
                if url.endswith(".exe"):
                    return io.BytesIO(program)
                return io.BytesIO(f"{digest}  {asked[-1].split('-SHA')[0]}-99.0.0.exe\n".encode()) if url.endswith(".txt") else answer(req, *a, **k)
            self.patch(urllib.request, "urlopen", ask)
            self.patch(su, "detect_runtime_mode", lambda d: "windows_exe")
            self.patch(su.subprocess, "Popen", lambda args, **k: started.append(args))
            self.patch(pathlib.Path, "write_bytes", lambda p, data: self.assertEqual(data, program))  # nothing that looks like a program on the disk
            self.patch(su.tempfile, "mkdtemp", lambda **k: "synthetic")
            with self.subTest(files=files, digest=digest[:4]):
                if name:
                    self.assertTrue(su._run_self_update({}, pathlib.Path("."), "6.0.0")["sha256Verified"])
                    self.assertIn(name, asked)
                else:
                    with self.assertRaises(RuntimeError):
                        su._run_self_update({}, pathlib.Path("."), "6.0.0")
                self.assertEqual(len(started), 1 if name else 0)

    def test_the_store_updates_its_own_copy(self) -> None:
        import pathlib
        import z9_self_update as su
        self.release("Z9-Setup-99.0.0.exe", "Z9-Setup-SHA256SUMS.txt")
        with mock.patch.object(su.sys, "frozen", True, create=True), mock.patch.object(su.platform, "system", return_value="Windows"):
            for store, mode in (("1", "windows_store"), ("", "windows_exe")):
                with mock.patch.dict(su.os.environ, {"Z9_STORE_APP": store}):
                    r = su.check_latest_release("6.0.0", pathlib.Path("."), {}, force=True)
                    self.assertEqual((r["runtimeMode"], r["canOneClick"], bool(r["windowsAssetUrl"]), bool(r["storeUrl"])), (mode, not store, not store, bool(store)))
            with mock.patch.dict(su.os.environ, {"Z9_STORE_APP": "1"}), mock.patch.object(su.subprocess, "Popen", side_effect=AssertionError("started")), \
                    self.assertRaises(su.KeyedError) as refused:
                su._run_self_update({}, pathlib.Path("."), "6.0.0")
            self.assertEqual(refused.exception.refusal()["error_key"], "updModeStore")

    def test_the_restart_command_names_the_deployment(self) -> None:
        import z9_self_update as su
        for env, name in ((None, "lannoc"), ("demo-z9", "demo-z9")):
            with mock.patch.dict(su.os.environ, {"Z9_DEPLOYMENT": env} if env else {}):
                self.assertEqual(su._restart_command("kubernetes"), f"kubectl rollout restart deployment/{name}")

    def test_turned_off_only_a_button_asks_github(self) -> None:
        self.release()
        asked, answer = [], urllib.request.urlopen
        def ask(req, *a, **k):
            url = str(getattr(req, "full_url", req))
            if url.endswith("/releases/latest"):  # the server may ask others in the background at the same time
                asked.append(url)
            return answer(req, *a, **k)
        self.patch(urllib.request, "urlopen", ask)
        self.settings(selfUpdate={"autoCheck": False})
        for path in ("/api/v25/update-check", "/api/v39/update/check"):
            res = self.call("GET", path)[1]
            self.assertEqual((res["checkOff"], res["updateAvailable"], asked), (True, False, []), path)
            self.assertTrue(self.call("GET", path + "?force=1")[1]["updateAvailable"])
            self.assertEqual(len(asked), 1, asked)
            asked.clear()

    def test_update_webhook_is_for_administrators(self) -> None:
        self.settings(selfUpdate={})
        hook = "https://portainer.example/api/webhooks/syn-secret-id"
        res = self.call("POST", "/api/v39/update/config", {"autoCheck": False, "webhookUrl": hook, "webhookToken": "syn-tok"})[1]
        self.assertEqual(res["config"], {"autoCheck": False, "webhookUrl": hook, "webhookToken": "", "hasToken": True})
        self.assertEqual(self.call("GET", "/api/v39/update/config")[1]["config"]["webhookUrl"], hook)
        self.assertEqual(self.call("POST", "/api/v39/update/config", {"webhookUrl": "file:///etc"})[0], 400)
        self.settings(businessMode={"enabled": True})
        self.patch(self.sm, "bm_get_session_user", lambda s, tok: {"username": "syn", "permissions": ["map:read"], "groups": []} if tok == "bm-user" else None)
        st, raw, _ = self.raw("GET", "/api/v39/update/config", token=False, headers={"X-Z9-Token": "bm-user"})
        self.assertEqual((st, b"syn-secret-id" in raw, json.loads(raw)["config"]["autoCheck"]), (200, False, False), raw)

    def test_update_makes_a_backup_first(self) -> None:
        ran, had = [], len(self.sm._backups.list_backups())
        self.patch_everywhere("perform_self_update", lambda saved, app_dir, version, backup_fn=None, **k: (backup_fn(), ran.append(version), {"ok": True, "restarting": True})[-1])
        self.assertEqual(self.raw("POST", "/api/v39/update/apply", {}, token=False)[0], 401)
        self.assertEqual(ran, [])
        self.assertEqual(self.call("POST", "/api/v39/update/apply", {}), (200, {"ok": True, "restarting": True}))
        self.assertEqual((ran, len(self.sm._backups.list_backups()) - had), ([self.sm.APP_VERSION], 1))

    def test_the_update_token_stays_with_its_address(self) -> None:
        import http.server
        import threading
        import z9_self_update as su
        self.settings(selfUpdate={"webhookUrl": "https://a.example/hook", "webhookToken": "syn-tok"})
        st, res = self.call("POST", "/api/v39/update/config", {"webhookUrl": "https://b.example/hook"})
        self.assertEqual((st, res.get("error_key")), (400, "errSecretNewAddress"))
        self.assertEqual(self.call("POST", "/api/v39/update/config", {"webhookUrl": ""})[1]["config"]["hasToken"], False)
        got = []

        class H(http.server.BaseHTTPRequestHandler):
            def do_POST(self):
                got.append((self.path, self.headers.get("Authorization")))
                self.send_response(302 if self.path == "/hook" else 200)
                self.send_header("Location", "/elsewhere")
                self.end_headers()
            do_GET = do_POST

            def log_message(self, *a):
                pass
        srv = http.server.HTTPServer(("127.0.0.1", 0), H)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.shutdown)
        self.patch(urllib.request, "urlopen", REAL_URLOPEN)
        self.patch(su, "detect_runtime_mode", lambda d: "docker")
        with self.assertRaises(Exception):
            su._run_self_update({"selfUpdate": {"webhookUrl": f"http://127.0.0.1:{srv.server_port}/hook", "webhookToken": "syn-tok"}}, self.d, "1.0.0")
        self.assertEqual(got, [("/hook", "Bearer syn-tok")])

    def test_git_update_with_a_moved_tag(self) -> None:
        import shutil
        import subprocess
        import tempfile
        import z9_self_update as su
        if not shutil.which("git"):
            self.skipTest("git is not installed")
        d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d, True)

        def git(*a):
            subprocess.run(["git", "-c", "user.name=syn", "-c", "user.email=syn@example.com", *a], check=True, capture_output=True, cwd=d)
        git("init", "-q", "-b", "main", "a")
        for i in (1, 2):
            git("-C", "a", "commit", "-q", "--allow-empty", "-m", str(i))
            git("-C", "a", "tag", "-f", "v1")
            if i == 1:
                git("clone", "-q", "a", "b")
        self.patch(su, "detect_runtime_mode", lambda x: "git")
        self.patch(su, "threading", types.SimpleNamespace(Thread=lambda **k: types.SimpleNamespace(start=lambda: None)))  # no restart
        from pathlib import Path
        self.assertTrue(su._run_self_update({}, Path(d) / "b", "1.0.0")["restarting"])

    def test_one_update_at_a_time_and_none_without_its_backup(self) -> None:
        import z9_self_update as su
        called = []

        class Answer(io.BytesIO):
            status = 200
        self.patch(su, "detect_runtime_mode", lambda app_dir: "docker")
        self.patch(su, "open_url", lambda req, *a, **k: called.append(req.full_url) or time.sleep(0.1) or Answer(b""))
        if hasattr(su, "_LAST_UPDATE"):
            self.patch(su, "_LAST_UPDATE", {"ts": 0.0, "result": None})
        hook = "https://portainer.example/hook"
        self.settings(selfUpdate={"webhookUrl": hook})

        def full(*a, **k):
            raise OSError("disk full")
        with mock.patch.object(self.sm._backups, "create_backup", full):
            st, res = self.call("POST", "/api/v39/update/apply", {})
        self.assertEqual((st, res.get("error_key"), called), (400, "selfUpdBackupFailed", []))
        with ThreadPoolExecutor(2) as pool:
            got = list(pool.map(lambda _: self.call("POST", "/api/v39/update/apply", {}), range(2)))
        self.assertEqual((called, [g[1]["ok"] for g in got]), ([hook], [True, True]))


if __name__ == "__main__":
    unittest.main()
