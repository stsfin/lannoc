"""Router, modem and IoT vendor clients against made-up devices on 127.0.0.1, right and wrong password, and the timer that polls the
saved ones."""
import _paths  # noqa: F401
import io
import json
import socket
import tempfile
import threading
import unittest
import urllib.error
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest import mock

import z9_truenas_apps as truenas_apps
import z9_device_poll as poll
import z9_fortinet as fortinet
import z9_tplink as tplink
import z9_truenas_pools as truenas
import z9_vendor_clients as clients
import z9_vendor_http as vendor_http


class FakeDevice:
    """answer(path, headers, body) returns the text of the answer, or (code, headers, text)."""

    def __init__(self, answer):
        calls = self.calls = []

        class Handler(BaseHTTPRequestHandler):
            def _do(self):
                body = self.rfile.read(int(self.headers.get("Content-Length") or 0)).decode("utf-8")
                calls.append((self.path, dict(self.headers), body))
                said = answer(self.path, self.headers, body)
                code, more, text = said if isinstance(said, tuple) else (200, {}, said)
                data = text.encode("utf-8")
                self.send_response(code)
                for k, v in more.items():
                    self.send_header(k, v)
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)
            do_GET = do_POST = _do

            def log_message(self, *a):
                pass
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.port = self.server.server_address[1]
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def close(self):
        self.server.shutdown()
        self.server.server_close()


class ClientTests(unittest.TestCase):
    def ask(self, vendor, answer, **more):
        dev = FakeDevice(answer)
        self.addCleanup(dev.close)
        return clients.dispatch_vendor_probe({"vendor": vendor, "host": "127.0.0.1", "port": dev.port, "password": "syn", **more})

    def check(self, vendor, good, refused, other="<html>Welcome</html>"):
        self.assertTrue(self.ask(vendor, good)["ok"], vendor)
        self.assertEqual(self.ask(vendor, refused).get("error_key"), "vndErrLogin", vendor)
        self.assertFalse(self.ask(vendor, lambda *a: other)["ok"], vendor)

    def test_netgear(self):
        ok = "<x><ModelName>SYN1</ModelName><ResponseCode>000</ResponseCode></x>"
        self.check("netgear_soap", lambda *a: ok, lambda *a: "<x><ResponseCode>401</ResponseCode></x>")

    def test_linksys(self):
        self.check("linksys_jnap", lambda *a: '{"result": "OK", "output": {}}', lambda *a: '{"result": "_ErrorUnauthorized"}', other='{"result": "_ErrorUnknownAction"}')

    def test_zte(self):
        def device(result):
            return lambda path, h, b: f'{{"result": "{result}"}}' if "set_cmd" in path else '{"LD": "", "network_type": "LTE"}'
        self.check("zte_goform", device(0), device(3), other='{"network_type": "", "rssi": ""}')
        self.assertEqual(self.ask("zte_goform", lambda *a: '{"network_type": ""}', password="")["error_key"], "vndErrNoData")

    def test_huawei(self):
        def device(login):
            def answer(path, h, b):
                if "SesTokInfo" in path:
                    return "<response><SesInfo>s</SesInfo><TokInfo>t</TokInfo></response>"
                return login if "login" in path else "<response><DeviceName>SYN</DeviceName></response>"
            return answer
        self.check("huawei", device("<response>OK</response>"), device("<error><code>108006</code></error>"))
        self.assertTrue(self.ask("huawei", device("<error><code>108003</code></error>"))["ok"], "signed in already")

    def test_archer_only_says_that_it_answers(self):
        r = self.ask("tplink_c6u", lambda *a: "<html>secret page</html>")
        self.assertTrue(r["onlyReachable"])
        self.assertNotIn("secret page", str(r))

    def test_homekit_needs_accessories(self):
        self.assertTrue(self.ask("homekit_hap", lambda *a: '{"accessories": []}')["ok"])
        self.assertNotIn("raw", self.ask("homekit_hap", lambda *a: '{"hello": 1}'))

    def test_homekit_is_not_any_page_with_a_password(self):
        r = self.ask("homekit_hap", lambda *a: (401, {"WWW-Authenticate": "Basic"}, "sign in"))
        self.assertFalse(r["ok"])
        for code, head, text in ((470, {}, ""), (401, {"Content-Type": "application/hap+json"}, ""), (401, {}, '{"status": -70401}')):
            self.assertTrue(self.ask("homekit_hap", lambda *a, c=code, h=head, x=text: (c, h, x))["pairedRequired"], code)

    def test_huawei_that_wants_a_sign_in_is_not_ok(self):
        def answer(code):
            return lambda path, h, b: ("<response><SesInfo>s</SesInfo><TokInfo>t</TokInfo></response>" if "SesTokInfo" in path
                                       else f"<error><code>{code}</code><message></message></error>")
        self.assertEqual(self.ask("huawei", answer(100003), password="")["error_key"], "vndErrLogin")
        self.assertEqual(self.ask("huawei", answer(100002), password="")["error_key"], "vndErrNoData")

    def test_a_redirect_does_not_get_the_password(self):
        other = FakeDevice(lambda *a: '{"result": "OK", "output": {}}')
        self.addCleanup(other.close)
        for vendor in ("linksys_jnap", "zte_goform", "huawei", "netgear_soap"):
            r = self.ask(vendor, lambda *a: (302, {"Location": f"http://127.0.0.1:{other.port}/JNAP/"}, ""))
            self.assertEqual(r["error_key"], "errRedirected", vendor)
        self.assertEqual(other.calls, [])

    def test_fortigate(self):
        seen = []

        def opened(req, timeout, handlers=(), verify=False):
            seen.append((req.full_url, req.get_header("Authorization")))
            return io.BytesIO(json.dumps({"results": {"hostname": "syn"}, "serial": "SYN60F", "version": "v7.4.1"}).encode())
        with mock.patch.object(fortinet, "open_device", opened):
            r = clients.dispatch_vendor_probe({"vendor": "fortinet", "host": "192.0.2.7", "password": "syn"})
        self.assertEqual((r["serial"], r["version"], r["status"]["hostname"]), ("SYN60F", "v7.4.1", "syn"))
        self.assertEqual(seen[0], ("https://192.0.2.7/api/v2/monitor/system/status", "Bearer syn"))
        with mock.patch.object(fortinet, "open_device", side_effect=urllib.error.HTTPError("https://192.0.2.7/", 401, "no", {}, None)):
            self.assertEqual(clients.dispatch_vendor_probe({"vendor": "fortinet", "host": "192.0.2.7", "password": "syn"})["error_key"], "vndErrLogin")

    def test_tplink_cloud(self):
        def cloud(*answers):
            it = iter(answers)
            with mock.patch.object(tplink, "open_device", lambda *a, **k: io.BytesIO(json.dumps(next(it)).encode())):
                return clients.dispatch_vendor_probe({"vendor": "tplink_cloud", "username": "syn@example.com", "password": "syn"})
        self.assertEqual(cloud({"error_code": 0, "result": {"token": "t"}}, {"error_code": 0, "result": {"deviceList": [{"alias": "SYN"}]}})["deviceCount"], 1)
        self.assertEqual(cloud({"error_code": -20601, "msg": "x"})["error_key"], "vndErrLogin")

    def plug(self, answer):
        srv = socket.create_server(("127.0.0.1", 0))
        self.addCleanup(srv.close)

        def serve():
            c, _ = srv.accept()
            with c:
                got = tplink._read_exactly(c, 4)
                asked.append(tplink._tplink_xor_decrypt(tplink._read_exactly(c, int.from_bytes(got, "big"))))
                for b in tplink._tplink_xor_encrypt(json.dumps(answer)):
                    c.sendall(bytes([b]))
        asked = []
        threading.Thread(target=serve, daemon=True).start()
        r = clients.dispatch_vendor_probe({"vendor": "tplink_smarthome", "host": "127.0.0.1", "port": srv.getsockname()[1]})
        self.assertIn("get_sysinfo", asked[0])
        return r

    def test_tplink_plug_keeps_no_place_of_living(self):
        r = self.plug({"system": {"get_sysinfo": {"alias": "SYN", "latitude_i": 123456, "longitude": 65.4}}, "emeter": {"get_realtime": {"err_code": -1}}})
        self.assertEqual((r["ok"], r["alias"], r["emeter"]), (True, "SYN", None))
        self.assertNotRegex(json.dumps(r), "latitude|longitude")
        self.assertEqual(self.plug({"hello": 1})["error_key"], "vndErrNoData")

    def test_a_device_that_does_not_answer_gives_a_text_the_page_can_translate(self):
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))  # taken, but it does not listen: a free port could go to another test that runs now
            port = s.getsockname()[1]
            for vendor in ("linksys_jnap", "zte_goform", "huawei", "netgear_soap", "tplink_c6u", "tplink_smarthome"):
                self.assertEqual(clients.dispatch_vendor_probe({"vendor": vendor, "host": "127.0.0.1", "port": port})["error_key"], "commonWrFailed", vendor)

    def test_addresses_as_people_type_them(self):
        url = vendor_http.device_url
        for given, want in ((("192.0.2.1", 80), "http://192.0.2.1"), (("192.0.2.1", 8080), "http://192.0.2.1:8080"),
                            (("192.0.2.1:81", 80), "http://192.0.2.1:81"), (("https://192.0.2.1/", 80), "https://192.0.2.1"),
                            (("http://syn.lan/x", 5000), "http://syn.lan:5000"), (("2001:db8::1", 5000), "http://[2001:db8::1]:5000"),
                            (("192.0.2.1", 443, "https"), "https://192.0.2.1")):
            self.assertEqual(url(*given), want)
        for vendor in ("zte_goform", "huawei", "linksys_jnap"):
            self.assertEqual(clients.dispatch_vendor_probe({"vendor": vendor, "host": "file:///etc/hosts"})["error_key"], "hwErrHost", vendor)

    def test_host_and_port_are_checked(self):
        self.assertEqual(clients.dispatch_vendor_probe({"vendor": "huawei"})["error_key"], "hwErrHost")
        with self.assertRaises(ValueError):
            clients.dispatch_vendor_probe({"vendor": "huawei", "host": "127.0.0.1", "port": "x"})

    def test_truenas_key_never_goes_out_in_clear_on_its_own(self):
        dev = FakeDevice(lambda *a: "[]")
        self.addCleanup(dev.close)
        r = truenas.fetch_truenas_pools({"integrations": {"truenasHost": f"127.0.0.1:{dev.port}", "truenasApiKey": "syn-key"}})
        self.assertFalse(r["ok"])
        self.assertEqual(dev.calls, [], "https failed: no second try over http")
        r = truenas_apps.fetch_truenas_apps(f"127.0.0.1:{dev.port}", "syn-key")
        self.assertFalse(r["ok"])
        self.assertEqual(dev.calls, [], "the same for the apps")
        self.assertTrue(truenas_apps.fetch_truenas_apps(f"http://127.0.0.1:{dev.port}", "syn-key")["ok"], "typed with http://: as asked")


class PollTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="z9_vnd_")
        self.addCleanup(tmp.cleanup)
        self.d = Path(tmp.name)
        poll._last_poll = 0.0
        self.addCleanup(setattr, poll, "_last_poll", 0.0)

    def save(self, *rows):
        return poll.save_vendor_configs(self.d, list(rows))

    def secret(self):
        return poll.get_vendor_configs(self.d, include_secrets=True)[0].get("password")

    def test_password_stays_with_its_address(self):
        self.save({"id": "a", "vendor": "zte_goform", "host": "192.0.2.1", "password": "syn"})
        self.save({"id": "a", "vendor": "zte_goform", "host": "192.0.2.1", "password": ""})
        self.assertEqual(self.secret(), "syn")
        self.save({"id": "a", "vendor": "zte_goform", "host": "192.0.2.66", "password": ""})
        self.assertFalse(self.secret())

    def test_bad_port_is_refused(self):
        with self.assertRaises(ValueError):
            self.save({"id": "a", "vendor": "huawei", "host": "192.0.2.1", "port": "abc"})

    def test_timer_polls_saved_ones_and_proxmox_of_settings(self):
        self.save({"id": "a", "vendor": "zte_goform", "host": "192.0.2.1"}, {"id": "b", "vendor": "huawei", "host": "192.0.2.2"})
        saved = {"proxmox": {"host": "192.0.2.9", "tokenId": "syn@pve!z9", "tokenSecret": "syn"}}

        def probe(cfg):
            if cfg["id"] == "b":
                raise OSError("synthetic")
            return {"ok": True}
        with mock.patch.object(poll, "dispatch_vendor_probe", probe), \
                mock.patch.object(poll, "fetch_proxmox_resources", return_value={"ok": True, "guests": [], "nodes": []}):
            th = poll.poll_if_due(self.d, saved)
            self.assertIsNotNone(th)
            th.join(10)
            self.assertIsNone(poll.poll_if_due(self.d, saved), "not again before 15 minutes are over")
        items = {x["id"]: x["ok"] for x in poll.get_vendor_live_state(self.d)["items"]}
        self.assertEqual(items, {"a": True, "b": False, "settings-proxmox": True})
        self.assertNotIn("tokenSecret", (self.d / "vendor_live.json").read_text(encoding="utf-8"))

    def test_nothing_saved_nothing_polled(self):
        self.assertIsNone(poll.poll_if_due(self.d, {}))


if __name__ == "__main__":
    unittest.main()
