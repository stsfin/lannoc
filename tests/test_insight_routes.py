"""What Z9 works out from the map and its history, on a real server: history, health score, VLAN audit, VPN list, sites, public
IP and blocklists, what-if simulation, compliance pack, replay clip, the public status page, and the small stores next to them
(device runbook, view profiles, DNS blocker, VPN overlay, enterprise demo). Every outside lookup is faked."""
from __future__ import annotations

import _paths  # noqa: F401
import io
import json
import socket
import threading
import time
import unittest
import zipfile
from unittest import mock

import z9_net_intel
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
            if getattr(mod, "__name__", "").startswith(("z9_", "serve_map")) and callable(getattr(mod, name, None)):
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

    def test_device_history_tells_one_outage_once_and_in_order(self) -> None:
        from z9_device_history import get_device_history, record_topology_changes
        import datetime
        base = {"id": "h1", "ips": ["192.0.2.7"], "ports": [{"port": 80}]}
        record_topology_changes(self.d, {"nodes": [{**base, "online": True}]}, {"nodes": [{**base, "online": False, "ports": [{"port": 80}, {"port": 22}]}]})
        now = datetime.datetime.now(datetime.timezone.utc)
        utc = lambda s: (now - datetime.timedelta(seconds=s)).strftime("%Y-%m-%dT%H:%M:%SZ")  # noqa: E731
        rows = get_device_history(self.d, "h1", {"events": [{"nodeId": "h1", "kind": "offline", "ts": utc(1), "detail": "Device went offline"},
                                                            {"nodeId": "h1", "kind": "roam", "ts": utc(-60), "label": "H1", "detail": "AP 2"}]})["entries"]
        self.assertEqual([(r["field"], r["to"]) for r in rows], [("roam", "AP 2"), ("status", "offline"), ("ports", "+22")])

    def test_scores_and_audit(self) -> None:
        st, res = self.call("GET", "/api/v26/health-score")
        self.assertEqual((st, res["breakdown"]["availability"]["total"]), (200, 3))
        self.assertTrue(0 < res["score"] <= 100)
        self.assertEqual(self.call("GET", "/api/v25/vlan-audit")[0], 200)

    def test_health_score_only_counts_what_is_known(self) -> None:
        from z9_health_score import compute_health_score
        score = lambda *on: compute_health_score({"nodes": [{"id": str(i), "online": o} for i, o in enumerate(on)]})  # noqa: E731
        self.assertEqual((score()["score"], score()["grade"], score(None)["score"]), (None, "", None))
        self.assertEqual((score(True)["score"], score(False, False)["breakdown"]["availability"]["score"], score(False, False)["grade"]), (100, 0.0, "D"))
        self.assertEqual(score(True, None)["breakdown"]["availability"]["unknown"], 1)

    def test_vlan_audit_looks_at_services_and_inner_ports(self) -> None:
        from z9_vlan_audit import compute_vlan_and_nat_audit
        res = compute_vlan_and_nat_audit({"nodes": [{"id": "a", "ip": "192.0.2.9", "ports": 5, "services": [{"name": "Share", "port": 445}]}]}, {"portForwards": [
            {"name": "Desk", "extPort": "50000", "intPort": "3389"}, {"name": "Range", "extPort": "3300:3400"}, {"name": "Web", "extPort": "443"}, {"name": "Moved", "extPort": "3389", "intPort": "443"}]})
        self.assertEqual((res["vlans"][0]["name"], res["highRiskCount"]), ("192.0.2.0/24", 3))
        self.assertEqual({e["device"]: e["risk"] for e in res["exposures"]}, {"a": "high", "Desk": "high", "Range": "high", "Web": "medium", "Moved": "medium"})

    def test_an_outage_the_router_reports_counts_once(self) -> None:
        from z9_isp_uptime import compute_isp_sla
        now = time.time()
        ts = lambda ago: time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(now - ago))  # noqa: E731
        ev = [{"kind": "wan_up", "nodeId": "wan", "ts": ts(100)}, {"kind": "wan_down", "nodeId": "wan", "ts": ts(500)}, {"kind": "offline", "nodeId": "w", "ts": ts(480)},
              {"kind": "wan_up", "nodeId": "wan", "ts": ts(8000)}, {"kind": "wan_down", "nodeId": "wan", "ts": ts(9000)}]
        res = compute_isp_sla({}, {"events": ev}, {"nodes": [{"id": "w", "label": "Internet", "category": "wan"}]}, self.d)
        self.assertEqual([(o["ts"], o["until"]) for o in res["outages"]], [(ts(480), ""), (ts(9000), ts(8000))])

    def test_vpn_inventory(self) -> None:
        self.patch_everywhere("fetch_vpn_peers", lambda: {"ok": True, "peers": [{"name": "Laptop", "ip": "192.0.2.5", "online": False, "type": "WireGuard"}, "junk"]})
        items = self.call("GET", "/api/vpn-inventory")[1]["items"]
        self.assertEqual([(i["name"], i["mac"], i["online"], i["source"]) for i in items],
                         [("Laptop", "02:00:00:00:00:0A", False, "vpn-peers"), ("Gateway ↔ Far end", "", True, "topology")])

    def test_vpn_list_names_the_kind_and_both_ends(self) -> None:
        self.patch_everywhere("fetch_vpn_peers", lambda: {"ok": True, "peers": [{"name": "Phone", "ip": "192.0.2.77", "kind": "tailscale"}]})
        self.save_map({"meta": {"version": 1}, "nodes": [{"id": "a", "category": "router", "label": "A", "online": False}, {"id": "b", "label": "B", "online": True, "macs": ["02:00:00:00:00:0B"]}],
                       "links": [{"from": "a", "to": "b", "type": "s2s-vpn"}]})
        items = self.call("GET", "/api/vpn-inventory")[1]["items"]
        self.assertEqual([(i["type"], i["connectedTo"], i["online"], i["mac"]) for i in items], [("Tailscale", "", True, ""), ("Site-to-Site VPN", "A", False, "02:00:00:00:00:0B")])

    def test_sites_of_an_odd_map(self) -> None:
        from z9_sites import known_sites
        self.assertEqual(known_sites(self.d, {"nodes": [], "meta": {"sites": "Cabin", "networks": 5}}, "admin"), [])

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
        import z9_public_ip as pip
        v6 = ["2001:db8::1"]

        def http(url, *a, **k):
            if "api6" in url:
                if not v6[0]:
                    raise OSError("no IPv6 just now")
                return 200, json.dumps({"ip": v6[0]})
            return 200, json.dumps({"ip": "192.0.2.200", "org": "AS64500 Synthetic", "country": "FI"})
        self.patch(pip, "_http_req", http)
        self.patch(pip.socket, "gethostbyaddr", lambda ip: ("syn.example", [], []))
        res = self.call("GET", "/api/v33/public-ip")[1]
        self.assertEqual((res["ipv4"], res["asn"], res["changed"], len(res["history"])), ("192.0.2.200", "AS64500", False, 1))
        v6[0] = ""  # one lookup fails: the address has not changed
        res = self.call("GET", "/api/v33/public-ip")[1]
        self.assertEqual((res["changed"], len(res["history"])), (False, 1))
        v6[0] = "2001:db8::2"
        self.assertEqual(self.call("GET", "/api/v33/public-ip")[1]["changed"], True)

    def test_blocklists(self) -> None:
        self.patch(z9_net_intel, "_http_get_text", lambda url, **k: json.dumps({"ip": "192.0.2.200", "success": True}))
        self.patch(socket, "gethostbyaddr", lambda ip: ("syn.example", [], []))
        self.patch(socket, "gethostbyname", lambda q: "127.0.0.2")
        res = self.call("GET", "/api/v44/net-intel?fresh=1")[1]
        self.assertTrue(res["ipv4"] == "192.0.2.200" and res["listedCount"] == len(res["dnsbl"]) > 0)

    def test_an_answer_that_is_no_address_is_not_shown_as_one(self) -> None:
        self.patch(z9_net_intel, "_http_get_text", lambda url, **k: json.dumps({"ip": "2001:db8::5"}) if "ipwho" in url else "192.0.2.201" if "api.ipify" in url else "<html>:Sign in")
        self.patch(socket, "gethostbyaddr", lambda ip: ("syn.example", [], []))
        self.patch(socket, "gethostbyname", lambda q: "127.0.0.2")
        res = self.call("GET", "/api/v44/net-intel?fresh=1")[1]
        self.assertEqual((res["ipv4"], res["ipv6"], len(res["dnsbl"])), ("192.0.2.201", "2001:db8::5", 3))

    def test_dns_blocker(self) -> None:
        import z9_dns_blockers
        seen = []
        self.patch(z9_dns_blockers, "_fetch_pihole", lambda url, secret: seen.append((url, secret)) or {"ok": True, "provider": "pihole", "totalQueries": 7})
        self.patch(z9_dns_blockers, "_fetch_adguard", lambda url, user, secret: seen.append((url, user, secret)) or {"ok": True, "provider": "adguard", "totalQueries": 8})
        self.sm._update_settings_under_lock(lambda cur: cur.update({"dnsGuard": {"enabled": True, "type": "adguard", "url": "http://192.0.2.52", "token": "u:syn-pw"}}))
        self.addCleanup(self.sm._update_settings_under_lock, lambda cur: [cur.pop(k, None) for k in ("dnsGuard", "dnsBlockerProvider", "dnsBlockerUrl", "dnsBlockerUser", "dnsBlockerSecret")])
        self.assertEqual(self.call("POST", "/api/v28/dns-blocker/config", {"provider": "bind"})[0], 400)
        def elsewhere() -> None:  # a saved password goes only to the address it was saved for
            n = len(seen)
            st, res = self.call("POST", "/api/v28/dns-blocker/config", {"provider": "adguard", "url": "http://192.0.2.53", "user": "u"})
            self.assertEqual((st, res.get("error_key"), len(seen)), (400, "errSecretNewAddress", n), res)
        elsewhere()
        st, res = self.call("POST", "/api/v28/dns-blocker/config", {"provider": "adguard", "url": "http://192.0.2.52"})
        self.assertEqual((st, res["stats"]["totalQueries"], seen[-1]), (200, 8, ("http://192.0.2.52", "u", "syn-pw")))  # login carried over
        elsewhere()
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

    def test_what_if_follows_the_way_to_the_internet(self) -> None:
        import z9_failover_simulation as cc
        topo = {"nodes": [{"id": "wan", "category": "wan"}, {"id": "gw", "category": "router"}, {"id": "s1"}, {"id": "s2"}, {"id": "pc", "ip": "192.0.2.5"}, "junk"],
                "links": [{"from": a, "to": b} for a, b in (("wan", "gw"), ("gw", "s1"), ("gw", "s2"), ("s1", "pc"), ("s2", "pc"))]}
        flows = [{"id": k, "name": k, "nodes": [{"type": kind, "cfg": {"target": tgt}}]} for k, kind, tgt in
                 (("hit", "trigger_offline", "192.0.2.5"), ("part", "trigger_offline", "192.0.2.50"), ("hook", "trigger_webhook", "pc"))]
        self.patch(cc.v41, "list_flows", lambda saved: flows)
        run = lambda *cut: cc.simulate_chaos_failover({}, topo, list(cut))  # noqa: E731
        res = run("wan")
        self.assertEqual(([x["id"] for x in res["isolated"]], [f["id"] for f in res["triggeredFlows"]]), (["gw", "pc", "s1", "s2"], ["hit"]))
        self.assertEqual((run("wan", "gw")["isolatedCount"], [x["id"] for x in run("s1")["failoverSurvived"]], run("s1")["isolatedCount"]), (3, ["pc"], 0))
        self.assertEqual(cc.simulate_chaos_failover({}, topo, "wan", 5)["cutNodes"], ["wan"])

    def test_compliance_pack_is_for_administrators(self) -> None:
        self.patch_everywhere("scan_ssl_watchtower", lambda saved, *a, **k: {"results": []})
        st, raw, hdr = self.raw("GET", "/api/v44/compliance-pack")
        self.assertTrue(st == 200 and zipfile.ZipFile(io.BytesIO(raw)).namelist())
        self.assertIn("no-store", str(hdr))
        saved = self.sm._read_settings_file().get("businessMode")
        self.sm._update_settings_under_lock(lambda cur: cur.update({"businessMode": {"enabled": True}}))
        self.addCleanup(self.sm._update_settings_under_lock, lambda cur: cur.update({"businessMode": saved or {}}))
        self.patch(self.sm, "bm_get_session_user", lambda s, tok: {"username": "syn", "permissions": ["map:read"], "groups": []} if tok == "bm-user" else None)
        self.assertEqual(self.raw("GET", "/api/v44/compliance-pack", token=False, headers={"X-Z9-Token": "bm-user"})[0], 403)

    def test_replay_clip_shows_the_latest_events(self) -> None:
        had = self.call("GET", "/api/v55/replay-clip?hours=6")[1]["eventCount"]
        for i in range(14):
            self.sm._history.add_event("offline", "pc", f"Outage {i}", "")
        res = self.call("GET", "/api/v55/replay-clip?hours=6")[1]
        self.assertEqual((res["eventCount"], res["nodeCount"]), (had + 14, 3))
        self.assertIn("Outage 13", res["svg"])  # the newest
        self.assertNotIn("No outage", res["svg"])
        self.assertNotIn("LAN NOC", res["svg"])
        self.assertEqual(self.call("GET", "/api/v55/replay-clip?hours=x")[0], 200)

    def test_replay_clip_plays_what_happened(self) -> None:
        from z9_replay_clip import generate_replay_clip_svg
        ago = lambda h: time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() - h * 3600))  # noqa: E731
        nodes = [{"id": f"n{i}", "label": f"N{i}", "x": "odd" if i == 1 else i, "y": 0} for i in range(80)]
        nodes[79]["online"] = True
        res = generate_replay_clip_svg({"nodes": nodes, "links": []}, [
            {"kind": "online", "nodeId": "n79", "label": "N79", "ts": ago(1)}, {"kind": "roam", "nodeId": "n79", "ts": ago(2)},
            {"kind": "offline", "nodeId": "n79", "label": "N79", "ts": ago(3)}, {"kind": "offline", "nodeId": "n2", "ts": "yesterday"}], 4)
        self.assertEqual(res["eventCount"], 2)
        dot = next(line for line in res["svg"].splitlines() if 'attributeName="fill"' in line)  # the 80th device is drawn, and is green now
        self.assertTrue('fill="#22c55e"' in dot and 'values="#22c55e;#ef4444;#22c55e"' in dot, dot)
        self.assertEqual([round(float(x), 2) for x in dot.split('keyTimes="')[1].split('"')[0].split(";")], [0, 0.25, 0.75])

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
        had = self.sm.load_topology()["meta"]["version"]
        res = self.call("POST", "/api/v25/runbook", {"nodeId": "pc", "layer1": {"patchPort": "13"}})[1]
        self.assertEqual((res["node"]["layer1"]["cableColor"], res["node"]["layer1"]["patchPort"], res["version"]), ("blue", "13", had + 1))
        self.assertEqual(self.call("POST", "/api/v25/runbook", {"nodeId": "none"})[0], 404)
        self.assertEqual(self.call("POST", "/api/v25/runbook", {})[0], 400)

    def test_profiles(self) -> None:
        before = self.call("GET", "/api/v29/profiles")[1]["profiles"]
        self.assertTrue(before)
        res = self.call("POST", "/api/v29/profiles", {"profiles": [{"id": "Kids!", "name": "Kids", "tabs": ["map", "nope"], "defaultTab": "nope"}]})[1]
        self.assertEqual(res["profiles"], [{"id": "kids", "name": "Kids", "tabs": ["map"], "readOnly": True, "defaultTab": "map"}])
        self.assertEqual(self.call("GET", "/api/v29/profiles")[1]["profiles"], res["profiles"])
        res = self.call("POST", "/api/v29/profiles", {"profiles": [{"id": "a", "tabs": ["audit", "tools"]}, {"id": "a", "tabs": ["flows"]}]})[1]["profiles"]
        self.assertEqual([(p["id"], p["tabs"]) for p in res], [("a", ["audit", "tools"]), ("a-2", ["flows"])])
        self.assertEqual(self.call("POST", "/api/v29/profiles", {"profiles": [{"id": f"p{i}"} for i in range(21)]})[1]["error_key"], "honeypotErrFull")
        self.assertEqual(self.call("POST", "/api/v29/profiles", {})[0], 400)
        self.call("POST", "/api/v29/profiles", {"profiles": []})
        self.assertEqual(self.call("GET", "/api/v29/profiles")[1]["profiles"], [])  # the last one can go too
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

    def test_enterprise_demo_leaves_the_own_lines_alone_and_takes_its_own_along(self) -> None:
        saved = self.sm._read_settings_file().get("multiWan")
        self.addCleanup(self.sm._update_settings_under_lock, lambda cur: cur.update({"multiWan": saved}) if saved else cur.pop("multiWan", None))
        lines = lambda: [x["name"] for x in (self.sm._read_settings_file().get("multiWan") or {}).get("isps") or []]  # noqa: E731
        for own in ([], [{"id": "isp-1", "name": "My line", "carrier": "Mine"}]):
            self.sm._update_settings_under_lock(lambda cur, own=own: cur.update({"multiWan": {"isps": own}}))
            had = self.sm.load_topology()["meta"]["version"]
            self.assertEqual(self.call("POST", "/api/v55/demo/enterprise", {})[0], 200)
            self.assertGreater(self.sm.load_topology()["meta"]["version"], had)
            self.assertEqual(lines(), ["My line"] if own else ["HQ Primary Fiber", "HQ Backup 5G/Fiber"])
            backup = self.sm._backups.list_backups()[0]["name"]
            self.assertEqual(self.call("POST", "/api/backups/restore", {"name": backup})[0], 200)
            self.assertEqual(lines(), ["My line"] if own else [])


if __name__ == "__main__":
    unittest.main()
