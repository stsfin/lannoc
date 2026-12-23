"""Services that the device tools ask: MAC lookup, DNS blockers, domains and certificates, smart plugs and TrueNAS power. All of
them are made up, on 127.0.0.1."""
from __future__ import annotations

import _paths  # noqa: F401
import datetime
import json
import tempfile
import threading
import unittest
import urllib.error
from pathlib import Path
from unittest import mock

from http_recorder import Recorder

import cert_domain_tracker as tracker
import lannoc_cloud_hybrid as plugs
import lannoc_dns_ha_truenas as dns
import lannoc_mac_lookup as maclookup
import lannoc_ops as ops
from lannoc_common import KeyedError


class ServiceCase(unittest.TestCase):
    def web(self, *a, **k) -> Recorder:
        rec = Recorder(*a, **k)
        self.addCleanup(rec.close)
        return rec

    def key_of(self, fn, *a, **k) -> str:
        with self.assertRaises(KeyedError) as got:
            fn(*a, **k)
        return got.exception.key


class MacLookupTests(ServiceCase):
    REGISTRY = "IEEE Registration Authority"

    def client(self, known: dict[str, str], key: str = "") -> maclookup.MacLookupClient:
        """A lookup service that knows the makers of `known`, by the digits it is asked for."""
        def answer(method, path, body):
            digits = path.split("?")[0].rsplit("/", 1)[1]
            name = known.get(digits, "")
            return 200, {"success": True, "found": bool(name), "company": name, "macPrefix": digits}
        self.api = self.web(answer)
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        c = maclookup.MacLookupClient(Path(tmp.name, "mac-cache.json"), lambda: {"apiKey": key}, {})
        c.API_BASE, c.MIN_API_GAP_SEC = self.api.url + "/v2/macs/", 0
        p = mock.patch.object(c, "_fetch_from_macvendorlookup", return_value=None)
        p.start()
        self.addCleanup(p.stop)
        return c

    def asked(self) -> list[str]:
        return [c[1].split("?")[0].rsplit("/", 1)[1] for c in self.api.calls]

    def test_a_block_that_was_handed_on_is_asked_with_more_digits(self) -> None:
        c = self.client({"70B3D5": self.REGISTRY, "70B3D5A": self.REGISTRY, "70B3D5ABC": "Small Maker", "70B3D51": "Other Maker"})
        self.assertEqual(c.lookup("70:B3:D5:AB:C0:01")[0]["company"], "Small Maker")
        self.assertEqual(self.asked(), ["70B3D5", "70B3D5A", "70B3D5ABC"])
        self.assertEqual(c.lookup("70:B3:D5:AB:C0:02"), ({**c.lookup("70:B3:D5:AB:C0:01")[0], "mac": "70:B3:D5:AB:C0:02"}, True))  # the same small block
        self.assertEqual(c.lookup("70:B3:D5:10:00:01")[0]["company"], "Other Maker")

    def test_six_digits_do_for_the_rest(self) -> None:
        c = self.client({"001122": "Big Maker"})
        self.assertEqual((c.lookup("00:11:22:33:44:55")[0]["company"], self.asked()), ("Big Maker", ["001122"]))

    def test_an_unknown_maker_is_remembered(self) -> None:
        c = self.client({})
        self.assertFalse(c.lookup("00:11:22:33:44:55")[1])
        self.assertTrue(c.lookup("00:11:22:33:44:55")[1])
        self.assertEqual(len(self.api.calls), 1)

    def test_the_key_does_not_follow_a_redirect(self) -> None:
        elsewhere = self.web()
        c = self.client({}, key="syn-key")
        moved = self.web(lambda m, p, b: (302, {}, {"Location": elsewhere.url + p}))
        c.API_BASE = moved.url + "/"
        c.lookup("00:11:22:33:44:55")
        self.assertEqual((len(moved.calls), elsewhere.calls), (1, []))

    def test_the_map_is_free_during_the_lookups(self) -> None:
        c = self.client({"001122": "Big Maker"})
        lock, saved = threading.Lock(), {"nodes": [{"id": "a", "mac": "00:11:22:33:44:55"}, {"id": "b", "mac": "00:11:22:33:44:66"}]}
        real = c._lookup_internal

        def slow(mac, **k):
            self.assertFalse(lock.locked())
            saved["nodes"][1]["vendor"] = "Typed by hand"  # somebody saves the map meanwhile
            return real(mac, **k)
        with mock.patch.object(c, "_lookup_internal", slow):
            res, topo = maclookup.enrich_saved_map(c, lock, lambda: json.loads(json.dumps(saved)), saved.update)
        self.assertEqual((res["enriched"], [n["vendor"] for n in topo["nodes"]], topo["nodes"][1]["macInfo"]["company"]), (2, ["Big Maker", "Typed by hand"], "Big Maker"))


class DnsBlockerTests(ServiceCase):
    def pihole6(self, password: str = "syn pass", works: bool = True) -> Recorder:
        def answer(method, path, body):
            if path == "/api/auth":
                ok = method == "DELETE" or body["password"] == password
                return (204, "") if method == "DELETE" else (200 if ok else 401, {"session": {"valid": ok, "sid": "SID" if ok else None}})
            if not works:
                return 500, {}
            return 200, {"/api/stats/summary": {"queries": {"total": 200, "blocked": 50, "percent_blocked": 25.0}, "gravity": {"domains_being_blocked": 1234}},
                         "/api/dns/blocking": {"blocking": "disabled"},
                         "/api/stats/top_domains?blocked=true&count=10": {"domains": [{"domain": "ads.example", "count": 9}]},
                         "/api/stats/top_domains?count=10": {"domains": [{"domain": "www.example", "count": 40}]},
                         "/api/stats/top_clients?count=20": {"clients": [{"ip": "192.0.2.3", "name": "", "count": 7}]}}[path]
        return self.web(answer)

    def test_pihole_6(self) -> None:
        web = self.pihole6()
        res = dns._fetch_pihole(web.url + "/admin/", "syn pass")
        self.assertEqual((res["version"], res["totalQueries"], res["blockedPct"], res["domainsBlocked"], res["protectionEnabled"]), ("v6", 200, 25.0, 1234, False))
        self.assertEqual((res["topBlocked"], res["topClients"]), ([{"domain": "ads.example", "count": 9}], [{"ip": "192.0.2.3", "name": "192.0.2.3", "queries": 7}]))
        self.assertEqual([web.calls[0][:3], web.calls[-1][0]], [("POST", "/api/auth", {"password": "syn pass"}), "DELETE"])
        self.assertTrue(all("syn" not in c[1] for c in web.calls), "the password was in an address")
        self.assertTrue(all({k.lower(): v for k, v in c[3].items()}.get("x-ftl-sid") == "SID" for c in web.calls[1:]))

    def test_pihole_6_refuses_or_fails(self) -> None:
        web = self.pihole6()
        self.assertEqual((self.key_of(dns._fetch_pihole, web.url, "wrong"), len(web.calls)), ("vndErrLogin", 1))
        web = self.pihole6(works=False)
        self.assertEqual(self.key_of(dns._fetch_pihole, web.url, "syn pass"), "errServiceAnswer")
        self.assertEqual(web.calls[-1][0], "DELETE")  # it allows only a few sessions: none stays open

    def test_pihole_5(self) -> None:
        said = {"dns_queries_today": 100, "ads_blocked_today": 10, "ads_percentage_today": 10.0, "domains_being_blocked": 99, "status": "enabled",
                "top_ads": {"ads.example": 5}, "top_sources": {"tv|192.0.2.4": 8}}
        web = self.web(lambda m, p, b: (404, "no") if p.startswith("/api/") else (200, said if "auth=tok" in p else []))
        res = dns.fetch_dns_guard_stats({"type": "pihole", "url": web.url, "token": "tok"})
        self.assertEqual((res["version"], res["type"], res["blockedPct"], res["protectionEnabled"], res["topClients"]), ("v5", "pihole", 10.0, True, [{"ip": "192.0.2.4", "name": "tv", "queries": 8}]))
        self.assertEqual(self.key_of(dns._fetch_pihole, web.url, "wrong"), "errTokenRefused")

    def test_adguard(self) -> None:
        web = self.web(lambda m, p, b: (200, {"num_dns_queries": 10, "num_blocked_filtering": 4, "avg_processing_time": 0.012} if p.endswith("stats") else {"version": "v9", "protection_enabled": True}))
        res = dns.fetch_dns_guard_stats({"type": "adguard", "url": web.url, "token": "me:a:b"})
        self.assertEqual((res["blockedPct"], res["avgProcessingMs"], res["protectionEnabled"], web.calls[0][3]["Authorization"]), (40.0, 12.0, True, "Basic bWU6YTpi"))
        self.assertEqual(self.key_of(dns._fetch_adguard, self.web(lambda m, p, b: (200, {"hello": 1})).url, "", ""), "errNotThisService")
        self.assertEqual(self.key_of(dns._fetch_adguard, self.web(lambda m, p, b: (401, {})).url, "a", "b"), "vndErrLogin")


class TrackerTests(ServiceCase):
    def test_entries_are_tidied(self) -> None:
        tidy = tracker.tidy_item
        self.assertEqual(tidy({"type": "ssl", "target": "https://user@NAS.example:8443/login?x"}), {"type": "ssl", "target": "nas.example", "port": 8443, "warnDays": 14})
        self.assertEqual(tidy({"type": "ssl", "target": "[2001:db8::1]:444"})["port"], 444)
        self.assertEqual(tidy({"type": "domain", "target": "example.com", "warnDays": 999})["warnDays"], 180)
        self.assertIsNone(tidy({"target": "  "}))

    def test_whois_for_endings_without_rdap(self) -> None:
        asked = []

        def whois(server, question, timeout):
            asked.append((server, question))
            return "whois:        whois.syn.example\n" if server == "whois.iana.org" else "domain: x\nexpires:          2031-05-06\n"
        gone = urllib.error.HTTPError("u", 404, "no", {}, None)
        self.addCleanup(gone.close)
        with mock.patch.object(tracker.urllib.request, "urlopen", side_effect=gone), mock.patch.object(tracker, "_whois", whois):
            res = tracker.check_domain_rdap("m\u00f6bel.se")
            self.assertEqual((res["expiresAt"][:10], asked), ("2031-05-06", [("whois.iana.org", "se"), ("whois.syn.example", "xn--mbel-5qa.se")]))
            with mock.patch.object(tracker, "_whois", return_value="nothing"):
                self.assertEqual(self.key_of(tracker.check_domain_rdap, "example.se"), "domErrNoDate")
            self.assertEqual(self.key_of(tracker.check_domain_rdap, "no spaces.se"), "domErrName")

    def test_ways_to_write_the_date(self) -> None:
        for line in ("Registry Expiry Date: 2030-02-03T04:05:06Z", "expires............: 3.2.2030 00:00:00", "paid-till: 2030-02-03T21:00:00Z", "Expiration Time: 2030-02-03 01:00:00", "Expiry date:  03-Feb-2030"):
            found = tracker._WHOIS_EXPIRY.findall(line)
            self.assertEqual(str(tracker._parse_iso_dt(found[0]))[:10] if found else None, "2030-02-03", line)

    def test_a_failed_check_keeps_the_date(self) -> None:
        soon = (datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(days=5, hours=1)).isoformat()
        with mock.patch.object(tracker, "check_ssl_cert", side_effect=KeyedError("v60WrFailed", "syn down", {})):
            res = tracker.check_tracked_items([{"type": "ssl", "target": "a.example", "expiresAt": soon, "daysLeft": 60, "issuer": "Syn CA"}])
        it = res["items"][0]
        self.assertEqual((it["ok"], it["daysLeft"], it["issuer"], it["error_key"], len(res["expiring"])), (False, 5, "Syn CA", "v60WrFailed", 1))

    def test_the_background_check(self) -> None:
        now = datetime.datetime.now(datetime.timezone.utc)
        ago = lambda h: (now - datetime.timedelta(hours=h)).isoformat()  # noqa: E731
        cur = {"trackedDomainsCerts": [{"type": "ssl", "target": t, "checkedAt": ago(h), "ok": ok} for t, h, ok in
                                       (("old.example", 25, True), ("fresh.example", 5, True), ("failed.example", 2, False), ("failednow.example", 0.5, False))]}
        told, asked = [], []
        with mock.patch.object(tracker, "check_ssl_cert", lambda t, port: asked.append(t) or {"ok": True, "daysLeft": -2 if t.startswith("old") else 90}):
            self.assertEqual(tracker.check_due(cur, lambda fn: fn(cur), lambda *a: told.append(a[:4])), 2)
            self.assertEqual(tracker.check_due(cur, lambda fn: fn(cur), lambda *a: told.append(a)), 0)  # until tomorrow
        self.assertEqual((sorted(asked), told), (["failed.example", "old.example"], [("tls_expiring", "old.example", "old.example", "TLS certificate of old.example:443 expired 2d ago")]))
        self.assertEqual(len(cur["trackedDomainsCerts"]), 4)


class PlugTests(ServiceCase):
    def shelly(self, about) -> Recorder:
        return self.web(lambda m, p, b: about if p == "/shelly" else (200, {"was_on": True}))

    def cycle(self, web: Recorder, **body) -> dict:
        return plugs.power_cycle_plug({}, {"target": web.url[7:], "delaySec": 7, **body})

    def test_a_shelly_gets_one_command(self) -> None:
        for about, kind, cmd in (({"type": "SHPLG-S", "auth": False}, "shelly-gen1", "/relay/0?turn=off&timer=7"), ({"gen": 3, "app": "PlugSG3"}, "shelly-gen2", "/rpc/Switch.Set?id=0&on=false&toggle_after=7")):
            web = self.shelly((200, about))
            self.assertEqual((self.cycle(web)["kind"], [c[1] for c in web.calls]), (kind, ["/shelly", cmd]))

    def test_what_is_no_open_shelly(self) -> None:
        self.assertEqual(self.key_of(self.cycle, self.shelly((200, {"hello": 1}))), "errNotThisService")
        locked = self.web(lambda m, p, b: (200, {"gen": 2}) if p == "/shelly" else (401, {}))
        self.assertEqual(self.key_of(self.cycle, locked), "plugErrLocked")
        self.assertEqual(self.key_of(plugs.power_cycle_plug, {}, {"target": "192.0.2.1/relay/0?x="}), "hwErrHost")

    def test_home_assistant(self) -> None:
        fails = [500, 500]
        web = self.web(lambda m, p, b: (fails.pop(), {}) if p.endswith("turn_on") and fails else (200, []))
        saved = {"homeAssistant": {"host": web.url, "token": "syn"}}
        with mock.patch.object(plugs.time, "sleep") as sleep:
            self.assertTrue(plugs.power_cycle_plug(saved, {"kind": "ha", "target": "switch.modem", "delaySec": 9})["ok"])
            self.assertEqual(([c[1].rsplit("/", 1)[1] for c in web.calls], sleep.call_args_list[0][0]), (["turn_off", "turn_on", "turn_on", "turn_on"], (9,)))
            self.assertEqual((web.calls[0][2], web.calls[0][3]["Authorization"]), ({"entity_id": "switch.modem"}, "Bearer syn"))
            fails[:] = [500] * 4
            self.assertEqual(self.key_of(plugs.power_cycle_plug, saved, {"kind": "ha", "target": "switch.modem"}), "plugErrStaysOff")
        self.assertEqual(self.key_of(plugs.power_cycle_plug, saved, {"kind": "ha", "target": "lock.door"}), "plugErrEntity")
        self.assertEqual(self.key_of(plugs.power_cycle_plug, {}, {"kind": "ha", "target": "switch.modem"}), "errSetUpFirst")


class PowerTests(ServiceCase):
    def test_truenas(self) -> None:
        with mock.patch.object(ops, "_truenas_ws_call") as ws:
            self.assertEqual(ops.remote_power_action("truenas", "https://192.0.2.5", "reboot", secret="k"), {"ok": True, "kind": "truenas", "action": "reboot", "host": "https://192.0.2.5"})
            self.assertEqual(ws.call_args[0], ("https://192.0.2.5", "k", "system.reboot", ["Z9 Control Center"]))
            self.assertEqual(self.key_of(ops.remote_power_action, "truenas", "http://192.0.2.5", "reboot", secret="k"), "pwrErrTruenasHttp")
            self.assertEqual((self.key_of(ops.remote_power_action, "truenas", "192.0.2.5", "reboot"), ws.call_count), ("errSetUpFirst", 1))
            ws.side_effect = OSError("bad k3y k3y")
            with self.assertRaises(KeyedError) as got:
                ops.remote_power_action("truenas", "192.0.2.5", "shutdown", secret="k3y")
            self.assertNotIn("k3y", str(got.exception))

    def test_windows(self) -> None:
        with mock.patch.object(ops, "run_with_password", return_value="") as run:
            self.assertTrue(ops.remote_power_action("windows", "192.0.2.5", "shutdown", user="u", secret="p", port=2222)["ok"])
        self.assertEqual(run.call_args[0][:5], ("192.0.2.5", 2222, "u", "p", "shutdown /s /t 5"))


if __name__ == "__main__":
    unittest.main()
