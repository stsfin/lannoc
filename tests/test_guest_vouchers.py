"""Guest vouchers, against a synthetic UniFi console that keeps its vouchers and answers like a real one."""
from __future__ import annotations

import _paths  # noqa: F401
import unittest
from typing import Any

import z9_guest_vouchers as gv
from live_server import LiveServerCase
from test_network_client_answers import DeviceCase
from z9_unifi import API_KEY_USER, UnifiConsole

BASE = "/proxy/network/api/s/default/"


class SyntheticConsole:
    """What the console keeps. deaf: it takes the command, but its portal makes no vouchers."""

    def __init__(self, deaf: bool = False) -> None:
        self.deaf, self.clock = deaf, 1800000000
        self.rows = [{"_id": "old", "code": "1111122222", "duration": 60, "quota": 1, "used": 1, "create_time": 1700000000},
                     {"_id": "twin", "code": "3333344444", "duration": 480, "quota": 1, "used": 0, "note": "Mia Example", "create_time": self.clock}]
        self.wlans = [{"_id": "a", "name": "Syn-Main", "security": "wpapsk", "x_passphrase": "main-pass-1"},
                      {"_id": "b", "name": "Syn-Guest", "security": "open", "is_guest": True, "enabled": True},
                      {"_id": "c", "name": "Syn-Old", "security": "open", "is_guest": True, "enabled": False}]

    def answer(self, m: str, p: str, b: Any) -> tuple[int, Any]:
        if p == BASE + "rest/wlanconf" and m == "GET":
            return 200, {"data": self.wlans}
        if p == BASE + "stat/voucher" and m == "POST":
            return 200, {"data": [v for v in self.rows if b.get("create_time") in (None, v["create_time"])]}
        if p == BASE + "cmd/hotspot" and m == "POST" and b["cmd"] == "create-voucher":
            assert set(b) <= {"cmd", "expire", "n", "quota", "note"} and b["n"] == 1, b
            if not self.deaf:
                self.rows.append({"_id": f"n{len(self.rows)}", "code": f"{5555500000 + len(self.rows)}", "duration": b["expire"], "quota": b["quota"], "used": 0,
                                  "create_time": self.clock, **({"note": b["note"]} if b.get("note") else {})})
            return 200, {"data": [{"create_time": self.clock}]}
        if p == BASE + "cmd/hotspot" and m == "POST" and b["cmd"] == "delete-voucher":
            self.rows = [v for v in self.rows if v["_id"] != b["_id"]]
            return 200, {"data": []}
        return 404, {}


class ConsoleTests(DeviceCase):
    def console(self, syn: SyntheticConsole) -> UnifiConsole:
        host, port = self.device(syn.answer).url.split("//")[1].split(":")
        return UnifiConsole(host, int(port), False, False, API_KEY_USER, "syn-key")

    def test_a_new_voucher_is_the_new_one(self) -> None:
        syn = SyntheticConsole()
        made = gv.make(self.console(syn), 480, 1, "Mia Example")  # another with the same note and second is there already
        self.assertEqual((made["id"], made["code"], made["minutes"], made["quota"], made["note"]), ("n2", "55555-00002", 480, 1, "Mia Example"))

    def test_a_portal_without_vouchers(self) -> None:
        self.refused("guestVchErrMade", gv.make, self.console(SyntheticConsole(deaf=True)), 60, 0, "")

    def test_only_guest_networks_that_are_on(self) -> None:
        syn = SyntheticConsole()
        self.assertEqual(gv._networks(self.console(syn)), [{"name": "Syn-Guest", "qr": "WIFI:T:nopass;S:Syn-Guest;P:;;"}])
        syn.wlans[1].update(security="wpapsk")  # with a password that the console does not show: no QR code that fails
        self.assertEqual(gv._networks(self.console(syn))[0]["qr"], "")
        syn.wlans[1].update(x_passphrase="guest-pass")
        self.assertEqual(gv._networks(self.console(syn))[0]["qr"], "WIFI:T:WPA;S:Syn-Guest;P:guest-pass;;")


class RouteTests(DeviceCase, LiveServerCase):
    def test_from_the_settings_to_the_voucher(self) -> None:
        syn = SyntheticConsole()
        rec = self.device(syn.answer)
        self.assertEqual(self.call("GET", "/api/guest-vouchers")[1]["consoles"], [])
        st, r = self.call("POST", "/api/network-devices/save", {"name": "Synthetic console", "type": "unifi", "host": rec.url, "user": "", "password": "syn-key", "enabled": True})
        self.assertEqual(st, 200, r)
        cid = self.call("GET", "/api/guest-vouchers")[1]["consoles"][0]["id"]
        st, r = self.call("POST", "/api/guest-vouchers/make", {"console": cid, "minutes": 1440, "devices": 2, "note": "  Sam \n Sample "})
        self.assertEqual((st, r["voucher"]["note"], r["voucher"]["minutes"], r["voucher"]["quota"]), (200, "Sam Sample", 1440, 2), r)
        st, r = self.call("GET", f"/api/guest-vouchers?console={cid}")
        self.assertEqual(sorted(v["id"] for v in r["vouchers"]), ["n2", "twin"])  # the used one is not shown
        self.assertEqual(r["networks"][0]["name"], "Syn-Guest")
        self.assertEqual(self.call("POST", "/api/guest-vouchers/delete", {"console": cid, "id": "n2"})[0], 200)
        self.assertEqual([v["_id"] for v in syn.rows], ["old", "twin"])
        for bad in ({"minutes": 0}, {"minutes": 9999999}, {"devices": -1}, {"console": "gone"}):
            self.assertEqual(self.call("POST", "/api/guest-vouchers/make", {"console": cid, "minutes": 60, "devices": 1, **bad})[0], 400, bad)
        self.assertEqual(len(syn.rows), 2)

    def test_who_is_not_signed_in(self) -> None:
        for method, path in (("GET", ""), ("POST", "/make"), ("POST", "/delete")):
            self.assertIn(self.call(method, "/api/guest-vouchers" + path, {} if method == "POST" else None, token=False)[0], (401, 403), path)


if __name__ == "__main__":
    unittest.main()
