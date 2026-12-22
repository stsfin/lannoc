"""What Z9 works out from the map and its history, on a real server: history, health score, VLAN audit, VPN list, sites, public
IP and blocklists, what-if simulation, compliance pack, replay clip, the public status page, and the small stores next to them
(device runbook, view profiles, DNS blocker, VPN overlay, enterprise demo). Every outside lookup is faked."""
from __future__ import annotations

import io
import json
import threading
import time
import unittest
import zipfile
from unittest import mock

from live_server import LiveServerCase


class InsightRouteTests(LiveServerCase):
    def setUp(self) -> None:
        self.save_map({"meta": {"version": 1, "sites": ["Cabin"]}, "nodes": [
            {"id": "gw", "label": "Gateway", "category": "router", "ips": ["192.0.2.1"], "online": True, "site": "HQ", "x": 0, "y": 0},
            {"id": "pc", "label": "Office PC", "category": "pc", "ips": ["192.0.2.5"], "mac": "02:00:00:00:00:0A", "online": True, "site": "HQ", "x": 90, "y": 90},
            {"id": "far", "label": "Far end", "category": "router", "ips": ["198.51.100.1"], "online": True, "site": "Branch"}],
            "links": [{"from": "gw", "to": "pc"}, {"from": "gw", "to": "far", "type": "s2s-vpn", "label": "Tunnel A"}]})

    def node(self, nid: str) -> dict:
        return next(n for n in self.sm.load_topology()["nodes"] if n["id"] == nid)

    def patch(self, target, name, value) -> None:
        p = mock.patch.object(target, name, value)
        p.start()
        self.addCleanup(p.stop)

    def patch_everywhere(self, name, value) -> None:
        """In every loaded module that holds the function under this name, so the test does not depend on where a route lives."""
        import sys
        for mod in list(sys.modules.values()):
            if getattr(mod, "__name__", "").startswith(("lannoc_", "serve_map")) and callable(getattr(mod, name, None)):
                self.patch(mod, name, value)

    # --- reading --------------------------------------------------------------------------------------------------
    def test_reads_need_sign_in(self) -> None:
        for path in ("history", "vpn-inventory", "new-devices", "v25/vlan-audit", "v26/health-score", "v26/device-history", "v28/dns-blocker",
                     "v29/profiles", "v29/ansible/inventory", "v33/public-ip", "v44/compliance-pack", "v44/net-intel", "v55/replay-clip", "v76/sites"):
            self.assertEqual(self.raw("GET", "/api/" + path, token=False)[0], 401, path)
        for path in ("v25/vpn/config", "v25/runbook", "v28/dns-blocker/config", "v29/profiles", "v44/chaos/simulate", "v55/demo/enterprise"):
            self.assertEqual(self.raw("POST", "/api/" + path, {}, token=False)[0], 401, path)

    def test_history_and_new_devices(self) -> None:
        self.sm._history.add_event("info", "pc", "Synthetic event", "with detail")
        self.assertIn("Synthetic event", [e["label"] for e in self.call("GET", "/api/history")[1]["events"]])
        old = self.sm._last_new_macs
        self.addCleanup(setattr, self.sm, "_last_new_macs", old)
        self.sm._last_new_macs = [{"mac": "02:00:00:00:00:99"}]
        self.assertEqual(self.call("GET", "/api/new-devices"), (200, {"ok": True, "newMacs": [{"mac": "02:00:00:00:00:99"}]}))

    def test_device_history_says_what_happened(self) -> None:
        self.sm._history.add_event("offline", "pc", "Office PC", "No answer to ping")
        rows = self.call("GET", "/api/v26/device-history?nodeId=pc")[1]["entries"]
        row = next(r for r in rows if r["field"] == "offline")
        self.assertIn("No answer to ping", row["to"])

    def test_scores_and_audit(self) -> None:
        st, res = self.call("GET", "/api/v26/health-score")
        self.assertEqual((st, res["breakdown"]["availability"]["total"]), (200, 3))
        self.assertTrue(0 < res["score"] <= 100)
        self.assertEqual(self.call("GET", "/api/v25/vlan-audit")[0], 200)

    def test_vpn_inventory(self) -> None:
        self.patch_everywhere("fetch_vpn_peers", lambda: {"ok": True, "peers": [{"name": "Laptop", "ip": "192.0.2.5", "online": False, "type": "WireGuard"}, "junk"]})
        items = self.call("GET", "/api/vpn-inventory")[1]["items"]
        self.assertEqual([(i["name"], i["mac"], i["online"], i["source"]) for i in items],
                         [("Laptop", "02:00:00:00:00:0A", False, "vpn-peers"), ("Gateway ↔ Far end", "", True, "topology")])

    def test_sites(self) -> None:
        res = self.call("GET", "/api/v76/sites")[1]["sites"]
        self.assertEqual([(s["name"], s["sources"]) for s in res], [("Branch", ["map"]), ("Cabin", ["created"]), ("HQ", ["map"])])

    def test_ansible_inventory(self) -> None:
        self.save_map({"meta": {"version": 1}, "links": [], "nodes": [
            {"id": str(i), "label": "pi", "category": "sbc", "ips": [ip]} for i, ip in enumerate(("192.0.2.5", "198.51.100.5", "203.0.113.5"))]})
        inv = self.call("GET", "/api/v29/ansible/inventory")[1]
        self.assertEqual(sorted(v["ansible_host"] for v in inv["_meta"]["hostvars"].values()), ["192.0.2.5", "198.51.100.5", "203.0.113.5"])
        st, raw, hdr = self.raw("GET", "/api/v29/ansible/inventory?format=ini")
        self.assertEqual((st, raw.count(b"ansible_host=203.0.113.5"), "inventory.ini" in str(hdr)), (200, 1, True))

    # --- outside lookups ------------------------------------------------------------------------------------------
    def test_public_ip(self) -> None:
        import lannoc_cloud_hybrid as ch
        v6 = ["2001:db8::1"]

        def http(url, *a, **k):
            if "api6" in url:
                if not v6[0]:
                    raise OSError("no IPv6 just now")
                return 200, json.dumps({"ip": v6[0]})
            return 200, json.dumps({"ip": "192.0.2.200", "org": "AS64500 Synthetic", "country": "FI"})
        self.patch(ch, "_http_req", http)
        self.patch(ch.socket, "gethostbyaddr", lambda ip: ("syn.example", [], []))
        res = self.call("GET", "/api/v33/public-ip")[1]
        self.assertEqual((res["ipv4"], res["asn"], res["changed"], len(res["history"])), ("192.0.2.200", "AS64500", False, 1))
        v6[0] = ""  # one lookup fails: the address has not changed
        res = self.call("GET", "/api/v33/public-ip")[1]
        self.assertEqual((res["changed"], len(res["history"])), (False, 1))
        v6[0] = "2001:db8::2"
        self.assertEqual(self.call("GET", "/api/v33/public-ip")[1]["changed"], True)

    def test_blocklists(self) -> None:
        import lannoc_chaos_compliance as cc
        self.patch(cc, "_http_get_text", lambda url, **k: json.dumps({"ip": "192.0.2.200", "success": True}))
        self.patch(cc.socket, "gethostbyaddr", lambda ip: ("syn.example", [], []))
        self.patch(cc.socket, "gethostbyname", lambda q: "127.0.0.2")
        res = self.call("GET", "/api/v44/net-intel")[1]
        self.assertTrue(res["ipv4"] == "192.0.2.200" and res["listedCount"] == len(res["dnsbl"]) > 0)

    def test_dns_blocker(self) -> None:
        import lannoc_dns_ha_truenas as dns
        seen = []
        self.patch(dns, "_fetch_pihole", lambda url, secret: seen.append((url, secret)) or {"ok": True, "provider": "pihole", "totalQueries": 7})
        self.patch(dns, "_fetch_adguard", lambda url, user, secret: seen.append((url, user, secret)) or {"ok": True, "provider": "adguard", "totalQueries": 8})
        self.sm._update_settings_under_lock(lambda cur: cur.update({"dnsGuard": {"enabled": True, "type": "adguard", "url": "http://192.0.2.52", "token": "u:syn-pw"}}))
        self.addCleanup(self.sm._update_settings_under_lock, lambda cur: [cur.pop(k, None) for k in ("dnsGuard", "dnsBlockerProvider", "dnsBlockerUrl", "dnsBlockerUser", "dnsBlockerSecret")])
        self.assertEqual(self.call("POST", "/api/v28/dns-blocker/config", {"provider": "bind"})[0], 400)
        st, res = self.call("POST", "/api/v28/dns-blocker/config", {"provider": "adguard", "url": "http://192.0.2.53"})
        self.assertEqual((st, res["stats"]["totalQueries"], seen[-1]), (200, 8, ("http://192.0.2.53", "u", "syn-pw")))  # login carried over
        self.assertEqual(self.call("GET", "/api/v28/dns-blocker?force=1")[1]["totalQueries"], 8)
        self.assertEqual(self.call("POST", "/api/v28/dns-blocker/config", {"provider": "none"})[1]["stats"]["configured"], False)
        n = len(seen)
        res = self.call("GET", "/api/v28/dns-blocker?force=1")[1]  # switched off stays off, also when the older card was in use
        self.assertEqual((res["configured"], len(seen)), (False, n))

    # --- simulation, reports, status page -------------------------------------------------------------------------
    def test_what_if_simulation(self) -> None:
        st, res = self.call("POST", "/api/v44/chaos/simulate", {"cutLinkKeys": ["gw->pc"], "cutNodeIds": []})
        self.assertTrue(st == 200 and "pc" in json.dumps(res), res)
        self.assertEqual(self.node("pc")["online"], True)

    def test_compliance_pack_is_for_administrators(self) -> None:
        self.patch_everywhere("scan_ssl_watchtower", lambda saved, *a, **k: {"results": []})
        st, raw, hdr = self.raw("GET", "/api/v44/compliance-pack")
        self.assertTrue(st == 200 and zipfile.ZipFile(io.BytesIO(raw)).namelist())
        self.assertIn("no-store", str(hdr))
        saved = self.sm._read_settings_file().get("businessMode")
        self.sm._update_settings_under_lock(lambda cur: cur.update({"businessMode": {"enabled": True}}))
        self.addCleanup(self.sm._update_settings_under_lock, lambda cur: cur.update({"businessMode": saved or {}}))
        self.patch(self.sm, "bm_get_session_user", lambda s, tok: {"username": "syn", "permissions": ["map:read"], "groups": []} if tok == "bm-user" else None)
        self.assertEqual(self.raw("GET", "/api/v44/compliance-pack", token=False, headers={"X-LanMap-Token": "bm-user"})[0], 403)

    def test_replay_clip_shows_the_latest_events(self) -> None:
        for i in range(14):
            self.sm._history.add_event("offline", "pc", f"Outage {i}", "")
        res = self.call("GET", "/api/v55/replay-clip?hours=6")[1]
        self.assertEqual((res["eventCount"], res["nodeCount"]), (12, 3))
        self.assertIn("Outage 13", res["svg"])  # the newest
        self.assertNotIn("No outage", res["svg"])
        self.assertNotIn("LAN NOC", res["svg"])
        self.assertEqual(self.call("GET", "/api/v55/replay-clip?hours=x")[0], 200)

    def test_public_status_page(self) -> None:
        self.assertEqual(self.raw("GET", "/api/v57/status-pages/none", token=False)[0], 404)
        st, res = self.call("POST", "/api/v57/status-pages/save", {"slug": "syn", "title": "Synthetic", "enabled": True, "password": "syn-pw"})
        self.assertEqual(st, 200, res)
        slug = (res.get("page") or res.get("status_page") or {}).get("slug") or "syn"
        self.assertEqual(self.raw("GET", f"/api/v57/status-pages/{slug}", token=False)[0], 401)
        st, raw, _ = self.raw("GET", f"/api/v57/status-pages/{slug}", token=False, headers={"X-Status-Password": "syn-pw"})
        self.assertEqual((st, json.loads(raw)["title"], b'"_status"' in raw), (200, "Synthetic", False))
        self.assertEqual(self.raw("GET", f"/api/v57/status-pages/{slug}?pw=syn-pw", token=False)[0], 200)

    # --- small stores ---------------------------------------------------------------------------------------------
    def test_runbook(self) -> None:
        st, res = self.call("POST", "/api/v25/runbook", {"nodeId": "pc", "runbook": "Restart it", "layer1": {"cableColor": "blue", "patchPort": "12"}})
        self.assertEqual((st, res["node"]["runbook"], self.node("pc")["layer1"]["patchPort"], self.node("pc")["runbook"]), (200, "Restart it", "12", "Restart it"))
        self.assertEqual(self.call("POST", "/api/v25/runbook", {"nodeId": "none"})[0], 404)
        self.assertEqual(self.call("POST", "/api/v25/runbook", {})[0], 400)

    def test_profiles(self) -> None:
        before = self.call("GET", "/api/v29/profiles")[1]["profiles"]
        self.assertTrue(before)
        res = self.call("POST", "/api/v29/profiles", {"profiles": [{"id": "Kids!", "name": "Kids", "tabs": ["map", "nope"], "defaultTab": "nope"}]})[1]
        self.assertEqual(res["profiles"], [{"id": "kids", "name": "Kids", "tabs": ["map"], "readOnly": True, "defaultTab": "map"}])
        self.assertEqual(self.call("GET", "/api/v29/profiles")[1]["profiles"], res["profiles"])
        self.call("POST", "/api/v29/profiles", {"profiles": before})

    def test_vpn_overlay(self) -> None:
        self.addCleanup(self.sm._update_settings_under_lock, lambda cur: [cur.pop(k, None) for k in ("vpnMesh", "vpnOverlay")])
        self.assertEqual(self.call("POST", "/api/v25/vpn/config", {"tailscaleTailnet": "syn.example", "tailscaleApiKey": "syn-key"}), (200, {"ok": True}))
        self.assertEqual((self.sm._read_settings_file()["vpnMesh"]["tailnet"], self.sm._read_settings_file()["vpnMesh"]["apiToken"]), ("syn.example", "syn-key"))

    def test_enterprise_demo_keeps_a_backup_and_waits_for_a_scan(self) -> None:
        saved = self.sm._read_settings_file().get("multiWan")
        self.addCleanup(self.sm._update_settings_under_lock, lambda cur: cur.update({"multiWan": saved}) if saved else cur.pop("multiWan", None))
        had, done = len(self.sm._backups.list_backups()), []
        self.sm._scan_lock.acquire()
        t = threading.Thread(target=lambda: done.append(self.call("POST", "/api/v55/demo/enterprise", {})))
        try:
            t.start()
            time.sleep(0.4)
            waited = not done and self.node("pc")["id"] == "pc"
        except StopIteration:
            waited = False
        finally:
            self.sm._scan_lock.release()
        t.join(10)
        self.assertEqual((done[0][0], done[0][1]["nodeCount"]), (200, len(self.sm.load_topology()["nodes"])))
        self.assertEqual((waited, len(self.sm._backups.list_backups()) - had), (True, 1), "(waited for the scan, backups made)")


if __name__ == "__main__":
    unittest.main()
