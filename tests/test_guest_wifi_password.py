"""The guest Wi-Fi password on the router itself, against made-up routers that keep their networks and can refuse a change:
only a router that shows the new password counts as done, and after a refusal the card and the posters keep the old one."""
from __future__ import annotations

import _paths  # noqa: F401
import json
import re
import tempfile
import unittest
import urllib.parse
import zlib
from pathlib import Path
from typing import Any
from unittest import mock

import asus_client
import lannoc_guest_password as gp
import lannoc_guest_wifi as guest
import lannoc_guest_wifi_posters as posters
import lannoc_guest_wifi_settings as settings
import nebula_client
import routeros_client as ros
import ssh_password
from lannoc_common import KeyedError
from live_server import LiveServerCase
from test_network_client_answers import DeviceCase

OLD, NEW = "Old-Pass-111", "New-Pass-222"


class RouterCase(DeviceCase):
    def setUp(self) -> None:
        for name, value in (("_READ_BACK_TRIES", 2), ("_READ_BACK_PAUSE", 0.0)):
            p = mock.patch.object(gp, name, value)
            p.start()
            self.addCleanup(p.stop)
        asus_client._refused.clear()

    def change(self, brand: str, rec: Any, ssid: str = "Syn-Guest", settings: dict[str, Any] | None = None, **cfg: Any) -> dict[str, Any]:
        base = {"routerType": brand, "ssid": ssid, "routerUrl": rec.url if rec else "", "routerUser": "syn", "routerPass": "syn-pw"}
        return gp.change_password({**base, **cfg}, NEW, settings or {})

    def refuses(self, key: str, *a: Any, **kw: Any) -> KeyedError:
        return self.refused(key, self.change, *a, **kw)


class OpenWrtTests(RouterCase):
    def router(self, deny: str = "", forget: bool = False) -> Any:
        self.wifi = {"main": {".type": "wifi-iface", "ssid": "Syn-Main", "key": "main-pass-1"}, "g2": {".type": "wifi-iface", "ssid": "Syn-Guest", "key": OLD},
                     "g5": {".type": "wifi-iface", "ssid": "Syn-Guest", "key": OLD}, "radio0": {".type": "wifi-device"}}
        self.asked: list[str] = []

        def answer(m: str, p: str, b: Any) -> tuple[int, Any]:
            sid, obj, method, args = b["params"]
            self.asked.append(f"{obj}.{method}")
            if method == "login":
                return 200, {"result": [0, {"ubus_rpc_session": "s1"}] if args["password"] == "syn-pw" else [6]}
            if sid != "s1" or f"{obj}.{method}" == deny:
                return 200, {"result": [6]}
            if method == "get":
                return 200, {"result": [0, {"values": self.wifi}]}
            if method == "set" and not forget:
                self.wifi[args["section"]].update(args["values"])
            return 200, {"result": [0]}
        return self.device(answer)

    def test_both_bands_change_and_the_main_network_does_not(self) -> None:
        self.assertEqual(self.change("openwrt", self.router()), {"vendor": "OpenWrt", "networks": 2, "checked": True})
        self.assertEqual([self.wifi[k]["key"] for k in ("main", "g2", "g5")], ["main-pass-1", NEW, NEW])
        self.assertIn("network.reload", self.asked)

    def test_what_the_router_refuses_is_no_success(self) -> None:
        self.refuses("vndErrLogin", "openwrt", self.router(), routerPass="wrong")
        for deny in ("uci.set", "uci.commit", "network.reload"):
            self.refuses("errDeviceSaid", "openwrt", self.router(deny))
        self.refuses("guestErrNotKept", "openwrt", self.router(forget=True))
        exc = self.refuses("guestErrNoSsid", "openwrt", self.router(), ssid="Typo")
        self.assertEqual(exc.params["found"], "Syn-Main, Syn-Guest")

    def test_the_address_may_be_typed_in_any_usual_way(self) -> None:
        rec = self.router()
        self.assertTrue(self.change("openwrt", rec, routerUrl=rec.url + "/ubus")["checked"])
        for url, want in (("192.0.2.1", (443, True)), ("http://192.0.2.1", (80, False)), ("https://192.0.2.1:8443/x", (8443, True))):
            at = gp._login("openwrt", {"routerUrl": url}, {})
            self.assertEqual((at.host, at.port, at.https), ("192.0.2.1", *want), url)
        for url in ("http://", "http://192.0.2.1:abc"):
            with self.assertRaises(KeyedError):
                gp._login("openwrt", {"routerUrl": url}, {})


class AsusTests(RouterCase):
    def router(self, nvram: dict[str, str], keeps: bool = True, status: int = 200) -> Any:
        self.nvram, self.applied = nvram, []

        def answer(m: str, p: str, b: Any) -> tuple[Any, ...]:
            form = dict(urllib.parse.parse_qsl(b or "", keep_blank_values=True))
            if p == "/login.cgi":
                return 200, {"asus_token": "tok"}
            if p == "/appGet.cgi":
                return 200, {k: self.nvram.get(k, "").replace("<", "&#60").replace(">", "&#62") for k in re.findall(r"nvram_get\((\w[\w.]*)\)", form["hook"])}
            self.applied.append(form)
            if keeps:
                self.nvram.update({k: v for k, v in form.items() if k not in ("action_mode", "rc_service")})
            return status, {"modify": "1", "run_service": form["rc_service"]}
        return self.device(answer)

    def test_guest_networks_of_both_bands(self) -> None:
        rec = self.router({"wl0_ssid": "Syn-Main", "wl0_wpa_psk": "main-pass-1", "wl0.1_ssid": "Syn-Guest", "wl0.1_wpa_psk": OLD, "wl1.1_ssid": "Syn-Guest", "wl1.1_wpa_psk": OLD,
                           "wl0.2_ssid": "Other", "wl0.2_wpa_psk": "other-pass"})
        self.assertEqual(self.change("asuswrt", rec), {"vendor": "ASUS", "networks": 2, "checked": True})
        self.assertEqual(self.applied, [{"action_mode": "apply", "wl0.1_wpa_psk": NEW, "wl1.1_wpa_psk": NEW, "rc_service": "restart_wireless"}])
        self.refuses("guestErrNoSsid", "asuswrt", rec, ssid="Syn-Main")  # only guest networks

    def test_newer_firmware_keeps_them_in_profiles(self) -> None:
        rec = self.router({"apg1_ssid": "Syn-Main", "apg1_security": "<3>psk2>aes>main-pass-1>0", "apg3_ssid": "Syn-Guest", "apg3_security": f"<3>psk2>aes>{OLD}>0<16>sae>aes>{OLD}>0",
                           "sdn_rl": "<0>DEFAULT>1>0>0>0>0<4>Guest>1>4>4>3>0", "wl0.2_ssid": "Syn-Guest", "wl0.2_wpa_psk": OLD})
        self.assertTrue(self.change("asuswrt", rec)["checked"])
        self.assertEqual(self.applied, [{"action_mode": "apply", "apg3_security": f"<3>psk2>aes>{NEW}>0<16>sae>aes>{NEW}>0", "rc_service": "restart_wireless;restart_sdn 4"}])

    def test_slots_never_used_are_no_networks(self) -> None:  # as a real router of firmware 3.0.0.6 has them
        rows = "".join(f"<{band}>{auth}>aes>{{}}>1" for band, auth in ((3, "psk2"), (13, "psk2"), (16, "sae"), (96, "sae")))
        rec = self.router({"apg1_ssid": "Syn-Guest", "apg1_security": rows.format(*[OLD] * 4), "wl0.1_ssid": "Syn-Guest", "wl0.1_wpa_psk": OLD, "wl0.2_ssid": "SYN_2G_Guest2",
                           "sdn_rl": "<0>DEFAULT>1>0>0>0>0>0>0>0>0>0>0>0>0>0>0>0>0>WEB>0>0>0<1>Guest>0>1>1>1>0>0>0>0>0>0>0>0>0>0>0>0>0>WEB>0>0>0"})
        self.assertEqual(self.refuses("guestErrNoSsid", "asuswrt", rec, ssid="SYN_2G_Guest2").params["found"], "Syn-Guest")
        self.assertTrue(self.change("asuswrt", rec)["checked"])
        self.assertEqual(self.applied, [{"action_mode": "apply", "apg1_security": rows.format(*[NEW] * 4), "rc_service": "restart_wireless;restart_sdn 1"}])

    def test_a_router_that_does_not_keep_it(self) -> None:
        nv = {"wl0.1_ssid": "Syn-Guest", "wl0.1_wpa_psk": OLD}
        self.refuses("guestErrNotKept", "asuswrt", self.router(dict(nv), keeps=False))
        self.refuses("errServiceAnswer", "asuswrt", self.router(dict(nv), status=500))


class UnifiTests(RouterCase):
    def router(self, mode: str = "") -> Any:
        self.wlans = [{"_id": "a", "name": "Syn-Main", "x_passphrase": "main-pass-1"}, {"_id": "b", "name": "Syn-Guest", "x_passphrase": OLD}]

        def answer(m: str, p: str, b: Any) -> tuple[Any, ...]:
            hdr = rec.calls[-1][3]
            if p == "/api/auth/login":
                return 200, {}, {"Set-Cookie": "TOKEN=t; Path=/", "X-CSRF-Token": "csrf-1"}
            if hdr.get("X-Api-Key") != "syn-pw" and "TOKEN=t" not in str(hdr.get("Cookie")):
                return 401, {}
            if m == "PUT":
                if mode == "readonly":
                    return 403, {}
                if hdr.get("X-Api-Key") is None and hdr.get("X-Csrf-Token") != "csrf-1":
                    return 403, {}
                next(w for w in self.wlans if p.endswith("/" + w["_id"])).update(b)
            shown = [{k: v for k, v in w.items() if k != "x_passphrase" or mode != "hides"} for w in self.wlans]
            return 200, {"data": shown}
        rec = self.device(answer)
        return rec

    def test_with_an_api_key_and_with_a_local_admin(self) -> None:
        for user in ("", "syn"):
            rec = self.router()
            self.assertTrue(self.change("unifi", rec, routerUser=user)["checked"])
            self.assertEqual([w["x_passphrase"] for w in self.wlans], ["main-pass-1", NEW])
            self.assertEqual([(m, p, b) for m, p, b, _ in rec.calls if m == "PUT"], [("PUT", "/proxy/network/api/s/default/rest/wlanconf/b", {"x_passphrase": NEW})])

    def test_an_account_that_may_only_read(self) -> None:
        self.refuses("unifiErrKey", "unifi", self.router("readonly"), routerUser="")
        self.assertEqual(self.wlans[1]["x_passphrase"], OLD)

    def test_a_console_that_does_not_show_passwords(self) -> None:
        self.assertEqual(self.change("unifi", self.router("hides"), routerUser="")["checked"], False)

    def test_the_saved_device_is_used_when_no_address_is_typed(self) -> None:
        rec = self.router()
        saved = {"networkDevices": [{"id": "1", "type": "unifi", "enabled": True, "host": "127.0.0.1", "port": rec.port, "https": False, "user": "syn", "password": "syn-pw"}]}
        self.assertTrue(self.change("unifi", None, settings=saved, routerPass="")["checked"])
        self.refuses("guestErrNoRouter", "unifi", None)


class OmadaTests(RouterCase):
    def test_the_whole_network_goes_back_with_the_new_password(self) -> None:
        ssid = {"id": "s2", "name": "Syn-Guest", "guestNetEnable": True, "pskSetting": {"securityKey": OLD, "versionPsk": 2}}

        def answer(m: str, p: str, b: Any) -> tuple[int, Any]:
            path = p.split("?")[0]
            if path == "/api/info":
                return 200, {"errorCode": 0, "result": {"omadacId": "cid"}}
            if path == "/cid/api/v2/login":
                return 200, {"errorCode": 0, "result": {"token": "tok"}}
            if rec.calls[-1][3].get("Csrf-Token") != "tok":
                return 200, {"errorCode": -1200, "msg": "no session"}
            if m == "PATCH":
                ssid.update(b)
                return 200, {"errorCode": 0}
            rows = {"/cid/api/v2/sites": [{"id": "site"}], "/cid/api/v2/sites/site/setting/wlans": [{"id": "w1"}], "/cid/api/v2/sites/site/setting/wlans/w1/ssids": [ssid]}[path]
            return 200, {"errorCode": 0, "result": {"totalRows": len(rows), "data": rows}}
        rec = self.device(answer)
        self.assertTrue(self.change("omada", rec)["checked"])
        self.assertEqual(ssid, {"id": "s2", "name": "Syn-Guest", "guestNetEnable": True, "pskSetting": {"securityKey": NEW, "versionPsk": 2}})


class MikroTikTests(RouterCase):
    def router(self, menus: dict[str, list[dict[str, str]]]) -> Any:
        def answer(m: str, p: str, b: Any) -> tuple[int, Any]:
            path = urllib.parse.unquote(p).removeprefix("/rest")
            if m == "PATCH":
                menu, rid = path.rsplit("/", 1)
                row = next(r for r in menus[menu] if r[".id"] == rid)
                row.update(b)
                return 200, row
            return (200, menus[path]) if path in menus else (400, {"error": 400, "message": "no such command"})
        return self.device(answer)

    def test_each_place_the_password_can_stand(self) -> None:
        inline = {"/interface/wifi": [{".id": "*1", "configuration.ssid": "Syn-Guest", "security.passphrase": OLD}]}
        profile = {"/interface/wifi": [{".id": "*1", "configuration": "c"}], "/interface/wifi/configuration": [{".id": "*2", "name": "c", "ssid": "Syn-Guest", "security": "p"}],
                   "/interface/wifi/security": [{".id": "*3", "name": "p", "passphrase": OLD}]}
        old = {"/interface/wireless": [{".id": "*1", "ssid": "Syn-Guest", "security-profile": "g"}, {".id": "*2", "ssid": "Syn-Main", "security-profile": "default"}],
               "/interface/wireless/security-profiles": [{".id": "*8", "name": "default", "wpa2-pre-shared-key": "main-pass-1"}, {".id": "*9", "name": "g", "wpa2-pre-shared-key": OLD}]}
        for menus, menu, idx, field in ((inline, "/interface/wifi", 0, "security.passphrase"), (profile, "/interface/wifi/security", 0, "passphrase"),
                                        (old, "/interface/wireless/security-profiles", 1, "wpa2-pre-shared-key")):
            self.assertTrue(self.change("mikrotik", self.router(menus))["checked"])
            self.assertEqual(menus[menu][idx][field], NEW)
        self.assertEqual(old["/interface/wireless/security-profiles"][0]["wpa2-pre-shared-key"], "main-pass-1")

    def test_a_password_the_main_network_uses_too_stays(self) -> None:
        menus = {"/interface/wireless": [{".id": "*1", "ssid": "Syn-Guest", "security-profile": "d"}, {".id": "*2", "ssid": "Syn-Main", "security-profile": "d"}],
                 "/interface/wireless/security-profiles": [{".id": "*8", "name": "d", "wpa2-pre-shared-key": OLD}]}
        self.assertEqual(self.refuses("guestErrShared", "mikrotik", self.router(menus)).params, {"ssid": "Syn-Guest", "other": "Syn-Main"})
        self.assertEqual(menus["/interface/wireless/security-profiles"][0]["wpa2-pre-shared-key"], OLD)

    def test_the_api_of_port_8728(self) -> None:
        said: list[list[str]] = []
        row = {".id": "*1", "configuration.ssid": "Syn-Guest", "security.passphrase": OLD}

        def reply(_sock: Any) -> tuple[list[dict[str, str]], dict[str, str]]:
            words = said[-1]
            if words[0] == "/interface/wifi/set":
                row["security.passphrase"] = words[2].split("=", 2)[2]
            return ([dict(row)] if words[0] == "/interface/wifi/print" else []), {}
        with mock.patch.object(gp.socket, "create_connection", mock.MagicMock()), mock.patch.object(ros, "_login"), \
                mock.patch.object(ros, "_send_sentence", lambda s, w: said.append(w)), mock.patch.object(ros, "_read_reply", reply):
            self.assertTrue(self.change("mikrotik", None, routerUrl="192.0.2.1:8728")["checked"])
        self.assertIn(["/interface/wifi/set", "=.id=*1", f"=security.passphrase={NEW}"], said)


class FritzTests(RouterCase):
    def test_the_guest_network_changes(self) -> None:
        nets = {1: ["Syn-Main", "main-pass-1"], 2: ["Syn-Main", "main-pass-1"], 3: ["Syn-Guest", OLD]}

        def answer(m: str, p: str, b: Any) -> tuple[Any, ...]:
            n = int(p[-1])
            if n not in nets:
                return 404, "nothing"
            if "SetSecurityKeys" in b:
                nets[n][1] = re.search("<NewKeyPassphrase>(.*?)<", b)[1]
                self.assertRegex(b, "<NewWEPKey3></NewWEPKey3><NewPreSharedKey>[0-9A-F]{64}</NewPreSharedKey>")
            self.assertIn(f"WLANConfiguration:{n}", b)
            return 200, f"<s:Body><NewSSID>{nets[n][0]}</NewSSID></s:Body>" if "GetInfo" in b else f"<s:Body><NewKeyPassphrase>{nets[n][1]}</NewKeyPassphrase></s:Body>"
        self.assertTrue(self.change("fritzbox", self.device(answer))["checked"])
        self.assertEqual([n[1] for n in nets.values()], ["main-pass-1", "main-pass-1", NEW])


class ZyxelTests(RouterCase):
    def test_nebula_gets_the_other_fields_back_as_they_were(self) -> None:
        wlans = [{"name": "Syn-Main", "enabled": True, "wpaKey": "main-pass-1"}, {"name": "Syn-Guest", "enabled": True, "guestNetwork": True, "tags": ["lobby"], "wpaKey": OLD}]

        def answer(m: str, p: str, b: Any) -> tuple[int, Any]:
            if p == "/organizations/org/sites":
                return 200, [{"id": "s1"}]
            self.assertEqual(p, "/s1/ap/wlan-settings")
            if m == "PATCH":
                self.assertEqual(b, [{"id": 2, "wpaKey": NEW, "name": "Syn-Guest", "enabled": True, "guestNetwork": True, "tags": ["lobby"]}])
                wlans[1]["wpaKey"] = b[0]["wpaKey"]
            return 200, wlans
        rec = self.device(answer)
        with mock.patch.object(nebula_client, "DEFAULT_NEBULA_BASE", rec.url):
            self.assertTrue(self.change("zyxel", None, settings={"nebula": {"apiKey": "k", "orgId": "org", "baseUrl": rec.url}})["checked"])
        self.refuses("nebulaKeyRequired", "zyxel", None, settings={"nebula": {"apiKey": ""}})

    def test_an_access_point_by_its_command_line(self) -> None:
        keys, typed = {"SEC1": "main-pass-1", "SEC2": OLD}, []

        def run(host: str, port: int, user: str, pw: str, command: str, timeout: float, stdin: str = "") -> str:
            typed.append(stdin)
            if "configure terminal" in stdin:
                name = re.search(r"wlan-security-profile (\S+)", stdin)[1]
                keys[name] = re.search(r"wpa-psk (\S+)", stdin)[1]
                return "Router(config)# "
            if "ssid" in stdin:
                return "ssid profile: a\nHide_ssid: no\nSSID: Syn-Main\nSecurity: SEC1\nssid profile: b\nSSID: Syn-Guest\nSecurity: SEC2\n"
            return "".join(f"security profile: {n}\nmode: wpa2\nwpa-psk: {k}\n" for n, k in keys.items())
        with mock.patch.object(gp, "run_with_password", run):
            self.assertEqual(self.change("zyxel_ap", None, routerUrl="192.0.2.9"), {"vendor": "Zyxel (SSH)", "networks": 1, "checked": True})
        self.assertEqual(keys, {"SEC1": "main-pass-1", "SEC2": NEW})
        self.assertIn(f"configure terminal\nwlan-security-profile SEC2\nwpa-psk {NEW}\nexit\nwrite\nexit\nexit\n", typed)

    def test_ssh_gets_the_typed_lines(self) -> None:
        with mock.patch.object(ssh_password.shutil, "which", lambda n: n), mock.patch.object(ssh_password.subprocess, "run") as run:
            run.return_value = mock.Mock(returncode=0, stdout="ok")
            self.assertEqual(ssh_password.run_with_password("192.0.2.9", 22, "a", "b", "", 5, stdin="x\n"), "ok")
        self.assertEqual(run.call_args[0][0][-1], "192.0.2.9")
        self.assertEqual(run.call_args[1]["input"], "x\n")


class CardTests(RouterCase):
    def setUp(self) -> None:
        super().setUp()
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        self.d = Path(tmp.name)
        self.hook = self.device(lambda m, p, b: (200, {}))
        settings.save_guest_wifi_config(self.d, {"ssid": "Syn-Guest", "password": OLD, "routerType": "unifi", "notifyWebhook": self.hook.url, "autoPrintOnRotate": True})

    def test_a_refusal_changes_nothing_and_says_why(self) -> None:
        with mock.patch.object(guest, "change_password", side_effect=KeyedError("vndErrLogin", "refused")), mock.patch.object(guest, "print_guest_wifi_poster") as printed:
            self.refused("vndErrLogin", guest.rotate_guest_wifi, self.d, {})
        cfg = settings.get_guest_wifi_config(self.d)["config"]
        self.assertEqual((cfg["password"], cfg["history"], cfg["lastFailure"]["error_key"]), (OLD, [], "vndErrLogin"))
        self.assertEqual((self.hook.calls, printed.called), ([], False))
        self.assertNotIn("lastFailure", settings.shown_guest_wifi({"ok": True, "config": cfg}, False)["config"])

    def test_a_change_is_saved_sent_and_printed(self) -> None:
        done = {"vendor": "UniFi", "networks": 1, "checked": True}
        with mock.patch.object(guest, "change_password", return_value=done) as change, mock.patch.object(guest, "print_guest_wifi_poster", return_value={"ok": True}) as printed:
            res = guest.rotate_guest_wifi(self.d, {"password": NEW}, {"x": 1})
        self.assertEqual((res["config"]["password"], res["router"], res["config"]["lastFailure"]), (NEW, done, None))
        self.assertEqual((change.call_args[0][1:], len(self.hook.calls), printed.called), ((NEW, {"x": 1}), 1, True))

    def test_a_password_no_router_takes_is_refused_first(self) -> None:
        with mock.patch.object(guest, "change_password") as change:
            for pw in ("short", "x" * 64, "sälasana-1"):
                self.refused("guestErrPassword", guest.rotate_guest_wifi, self.d, {"password": pw})
        self.assertFalse(change.called)

    def test_the_picture_tells_small_and_capital_letters_apart(self) -> None:
        self.assertEqual([c for c in map(chr, range(32, 127)) if c not in posters._FONT_5X7], [])
        shapes = ["".join(v) for v in posters._FONT_5X7.values()]
        self.assertEqual(len(shapes), len(set(shapes)))
        self.assertTrue(all(len(v) == 7 and all(len(r) == 5 for r in v) for v in posters._FONT_5X7.values()))

        def picture(pw: str) -> bytes:
            settings.save_guest_wifi_config(self.d, {"password": pw})
            with mock.patch.object(posters, "encode_qr_matrix", return_value=[[True] * 21] * 21):  # the QR code differs anyway
                return posters.build_guest_wifi_qr_png(self.d)
        self.assertNotEqual(picture("abcdefgh"), picture("ABCDEFGH"))

    def test_a_long_password_fits_in_the_picture(self) -> None:
        buf = bytearray(720 * 40 * 3)
        posters._draw_text_centered(buf, 720, 40, "W" * 63, 4, 4, (255, 255, 255), room=520)
        used = {(i // 3) % 720 for i, v in enumerate(buf) if v}
        self.assertTrue(100 <= min(used) and max(used) <= 620 and max(used) - min(used) > 350, (min(used), max(used)))

    def test_the_printed_sheets(self) -> None:
        settings.save_guest_wifi_config(self.d, {"ssid": "Syn-Vierasverkkö"})
        ps = posters.build_guest_wifi_poster_ps(self.d).decode("latin-1")
        self.assertIn("exch sub 3 -1 roll moveto show", ps)  # x and y in the order moveto takes them
        self.assertIn("ISOLatin1Encoding", ps)
        self.assertEqual(posters.build_guest_wifi_poster_pdf(self.d).count(b"/Encoding /WinAnsiEncoding"), 3)


class RouteTests(LiveServerCase):
    def test_the_page_gets_the_reason(self) -> None:
        st, res = self.call("POST", "/api/v47/guest-wifi", {"ssid": "Syn-Guest", "password": OLD, "routerType": "unifi", "routerUrl": ""})
        self.assertEqual((st, len(res["brands"])), (200, 8), res)
        st, res = self.call("POST", "/api/v47/guest-wifi/rotate", {})
        self.assertEqual((st, res.get("error_key")), (400, "guestErrNoRouter"), res)
        st, res = self.call("GET", "/api/v47/guest-wifi")
        self.assertEqual((res["config"]["password"], res["config"]["lastFailure"]["error_key"]), (OLD, "guestErrNoRouter"))
        st, res = self.call("POST", "/api/v47/guest-wifi", {"routerType": "nonsense"})
        self.assertEqual(res["config"]["routerType"], "manual")


if __name__ == "__main__":
    unittest.main()