"""Guest links that end, saved views of two people, and the certificate of a made-up Proxmox server."""
from __future__ import annotations

import json
import ssl
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest import mock

from live_server import LiveServerCase

import z9_guest_links
import z9_saved_views
import z9_p256_certs


class GuestLinkTests(LiveServerCase):
    def setUp(self) -> None:
        for name in ("guest_tokens.json", "saved_views.json"):
            (self.d / name).unlink(missing_ok=True)

    def make(self, **body: object) -> str:
        st, d = self.call("POST", "/api/noc/guest-tokens", {"action": "create", "label": "Syn TV", **body})[:2]
        self.assertEqual(st, 200, d)
        self.assertNotIn("tokenHash", d["entry"])
        return d["token"]

    def reads(self, tok: str) -> tuple:
        return (self.call("GET", "/api/noc/guest/check?guest=" + tok, token=False)[1]["readOnly"],
                self.call("GET", "/api/topology", token=False, headers={"X-Guest-Token": tok})[0])

    def rows(self) -> list[dict]:
        return self.call("GET", "/api/noc/guest-tokens")[1]["tokens"]

    def test_a_link_ends_and_shows_its_last_use(self) -> None:
        week, always = self.make(days=7), self.make()
        self.assertEqual([(r["usedTs"], r["ended"], bool(r["endsTs"])) for r in self.rows()], [(0, False, True), (0, False, False)])
        self.assertTrue(self.reads(week)[0])
        self.assertAlmostEqual(self.rows()[0]["usedTs"], time.time(), delta=60)
        self.assertEqual(self.rows()[1]["usedTs"], 0)
        real = time.time
        with mock.patch.object(z9_guest_links.time, "time", lambda: real() + 8 * 86400):
            self.assertEqual((z9_guest_links.is_valid_guest_token(self.d, week), z9_guest_links.is_valid_guest_token(self.d, always)), (False, True))
            self.assertEqual([z9_guest_links._shown(r)["ended"] for r in z9_guest_links.list_guest_tokens(self.d)], [True, False])  # the sign-in of the test would have ended too
        self.assertNotIn("tokenHash", json.dumps(self.rows()))
        self.assertEqual(self.call("POST", "/api/noc/guest-tokens", {"action": "create", "days": -1})[0], 400)

    def test_a_link_of_an_older_version_goes_on(self) -> None:
        tok = self.make()
        path = self.d / "guest_tokens.json"
        rows = json.loads(path.read_text("utf-8"))
        for r in rows:
            r.pop("endsTs"), r.pop("usedTs")
        path.write_text(json.dumps(rows), encoding="utf-8")
        self.assertTrue(self.reads(tok)[0])

    def test_two_people_save_views(self) -> None:
        path = "/api/noc/saved-views"
        for name in ("Syn-One", "Syn-Two"):  # the second page was opened before the first saved
            st, d = self.call("POST", path, {"action": "add", "view": {"name": name, "kioskSeconds": 20}})[:2]
            self.assertEqual(st, 200)
        self.assertEqual([v["name"] for v in d["views"]], ["Syn-One", "Syn-Two"])
        self.assertEqual(len({v["id"] for v in d["views"]}), 2)
        many = [threading.Thread(target=z9_saved_views.add_saved_view, args=(self.d, {"name": f"t{n}"})) for n in range(12)]
        [t.start() for t in many], [t.join() for t in many]
        self.assertEqual(len(z9_saved_views.get_saved_views(self.d)), 14)
        left = self.call("POST", path, {"action": "delete", "id": d["views"][0]["id"]})[1]["views"]
        self.assertEqual((len(left), left[0]["name"]), (13, "Syn-Two"))
        self.assertEqual(self.call("POST", path, {"action": "add", "view": {"kioskSeconds": "x"}})[0], 400)

    def test_the_refusals_have_a_key(self) -> None:
        for body, key in (({}, "hwErrHost"), ({"host": "pve.example"}, "pveErrNoToken")):
            self.assertEqual(self.call("POST", "/api/noc/proxmox", body)[1]["error_key"], key)
        self.assertEqual(self.call("POST", "/api/noc/config-backups", {"action": "diff", "nodeId": "x", "fileA": "a.cfg", "fileB": "b.cfg"})[1]["error_key"], "cfgErrNoFile")


class Pve(BaseHTTPRequestHandler):
    seen: list[str] = []
    code, body = 200, b'{"data": [{"type": "qemu", "vmid": 100, "name": "syn-vm", "node": "n1", "status": "running"}]}'

    def log_message(self, *_a: object) -> None:
        pass

    def do_GET(self) -> None:
        Pve.seen.append(self.headers.get("Authorization") or "")
        self.send_response(Pve.code)
        self.send_header("Content-Length", str(len(Pve.body)))
        self.end_headers()
        self.wfile.write(Pve.body)


class ProxmoxCertificateTests(LiveServerCase):
    def setUp(self) -> None:
        cert, key = z9_p256_certs.generate_self_signed_p256_cert(["127.0.0.1"], days=2)
        self.srv = ThreadingHTTPServer(("127.0.0.1", 0), Pve)
        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        ctx.minimum_version = ssl.TLSVersion.TLSv1_2
        for name, text in (("c.pem", cert), ("k.pem", key)):
            (self.d / name).write_text(text, encoding="ascii")
        ctx.load_cert_chain(self.d / "c.pem", self.d / "k.pem")
        self.srv.socket = ctx.wrap_socket(self.srv.socket, server_side=True)
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.addCleanup(self.srv.server_close)
        self.addCleanup(self.srv.shutdown)
        Pve.seen, Pve.code = [], 200

    def ask(self, **more: object) -> dict:
        return self.call("POST", "/api/noc/proxmox", {"host": "127.0.0.1", "port": self.srv.server_address[1], "tokenId": "syn@pve!t", "tokenSecret": "syn-secret", **more})[1]

    def test_the_token_goes_only_to_a_server_with_a_known_certificate(self) -> None:
        got = self.ask()
        self.assertEqual((got["error_key"], got["error_params"], Pve.seen), ("errCertRefused", {"host": "127.0.0.1"}, []))
        got = self.ask(verifySsl=False)
        self.assertEqual((got["guests"][0]["name"], len(Pve.seen)), ("syn-vm", 1))
        Pve.code = 401
        self.assertEqual(self.ask(verifySsl=False)["error_key"], "errServiceAnswer")

    def test_saved_ones_are_checked_too(self) -> None:
        cfg = {"vendor": "proxmox", "host": "127.0.0.1", "port": self.srv.server_address[1], "tokenId": "syn@pve!t", "tokenSecret": "syn-secret"}
        for more, key in (({}, "errCertRefused"), ({"verifyTls": False}, None)):
            self.call("POST", "/api/noc/vendor-configs", {"configs": [{**cfg, **more}]})
            self.assertEqual(self.call("POST", "/api/noc/vendor-poll", {})[1]["items"][0].get("error_key"), key)


if __name__ == "__main__":
    unittest.main()