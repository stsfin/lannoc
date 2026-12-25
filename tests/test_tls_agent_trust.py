"""Agents installed with the self-signed certificate accept only its public key. They must stay connected when another certificate
takes its place, and nothing may make a new key without asking. A real HTTPS listener on 127.0.0.1, a made-up certificate authority."""
from __future__ import annotations

import _paths  # noqa: F401
import http.server
import socket
import ssl
import tempfile
import unittest
from pathlib import Path
from typing import Any
from unittest import mock

import lannoc_acme
import lannoc_p256_certs
import lannoc_tls as tls
from live_server import LiveServerCase

PUBLIC = "z9.example.com"


def issue(self: Any, domains: list[str], key: Any = None) -> tuple[str, str]:
    """What Let's Encrypt gives: a certificate for the key it was asked for."""
    return lannoc_p256_certs.generate_self_signed_p256_cert(domains, key=key)


class TrustCase(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            self.port = s.getsockname()[1]
        self.logged: list[str] = []
        self.tls = tls.TlsServerManager(Path(tmp.name), http.server.BaseHTTPRequestHandler, "127.0.0.1", 18080, self.logged.append)
        self.addCleanup(self.tls.stop_https)
        self.tls.save_config({**self.tls.load_config(), "https_port": self.port})
        for name, fake in (("local_lan_names_and_ips", lambda: ["localhost", "127.0.0.1", "192.0.2.10", "nas.local"]),):
            p = mock.patch.object(tls, name, fake)
            p.start()
            self.addCleanup(p.stop)
        p = mock.patch.object(lannoc_acme.AcmeV2Client, "issue_certificate", issue)
        p.start()
        self.addCleanup(p.stop)

    def served(self, name: str | None = None) -> str:
        """The public-key pin of the certificate that somebody who asks for that name gets; None: by IP address."""
        ctx = ssl.create_default_context()
        ctx.check_hostname, ctx.verify_mode = False, ssl.CERT_NONE
        with socket.create_connection(("127.0.0.1", self.port), timeout=5) as raw, ctx.wrap_socket(raw, server_hostname=name) as s:
            return lannoc_p256_certs.p256_spki_sha256_b64(ssl.DER_cert_to_PEM_cert(s.getpeercert(True) or b""))

    def installed(self) -> str:
        """Agents are installed with the self-signed certificate: the pin they keep."""
        self.assertTrue(self.tls.create_self_signed()["ok"])
        return self.served()


class LetsEncryptTests(TrustCase):
    def test_agents_stay_connected_and_come_back(self) -> None:
        pin = self.installed()
        self.assertTrue(self.tls.issue_letsencrypt(PUBLIC)["ok"])
        self.assertEqual({self.served(), self.served(PUBLIC), self.served("nas.local")}, {pin})
        self.assertTrue(self.tls.issue_letsencrypt()["ok"])  # the renewal
        self.assertEqual(self.served(), pin)
        self.assertTrue(self.tls.create_self_signed(sure=True)["ok"])
        self.assertEqual(self.served(), pin)

    def test_a_failed_try_leaves_the_address_alone(self) -> None:
        self.installed()
        self.tls.update_config({"domain": "old.example.com", "san_domains": "www.old.example.com", "redirect_http": True, "acme_email": "ops@example.com"})
        before = self.tls.load_config()
        with mock.patch.object(lannoc_acme.AcmeV2Client, "issue_certificate", side_effect=lannoc_acme.AcmeError("no answer on port 80")):
            res = self.tls.issue_letsencrypt("new.example.com", "www.new.example.com", "other@example.com", True)
        self.assertEqual((res["ok"], self.tls.should_redirect_http()), (False, (True, "old.example.com", self.port)))
        self.assertEqual(self.tls.load_config(), {**before, "last_acme_status": "error", "last_acme_error": "no answer on port 80"})
        self.assertTrue(self.tls.issue_letsencrypt("new.example.com", "www.new.example.com", "other@example.com", True)["ok"])
        cfg = self.tls.load_config()
        self.assertEqual((cfg["domain"], cfg["san_domains"], cfg["acme_email"], cfg["acme_staging"]), ("new.example.com", ["www.new.example.com"], "other@example.com", True))


class OrderTests(unittest.TestCase):
    def test_the_certificate_is_asked_for_with_the_key_of_the_agents(self) -> None:
        key = lannoc_p256_certs.generate_p256_key()
        asked: list[dict[str, Any]] = []

        def post(self: Any, url: str, payload: Any, use_jwk: bool = False) -> tuple[int, dict[str, str], bytes]:
            if url == "finalize":
                asked.append(payload)
            answer = {"order": '{"authorizations": [], "finalize": "finalize"}', "finalize": '{"certificate": "cert"}'}.get(url, "{}")
            return 200, {"location": "somewhere"}, answer.encode()
        with tempfile.TemporaryDirectory() as d, mock.patch.object(lannoc_acme.AcmeV2Client, "_jws_post", post), \
                mock.patch.object(lannoc_acme.AcmeV2Client, "_http", lambda *a, **k: (200, {}, b'{"newAccount": "account", "newOrder": "order"}')):
            client = lannoc_acme.AcmeV2Client(directory_url="http://127.0.0.1/", account_key_path=Path(d) / "account.pem", challenge_store=lannoc_acme.AcmeChallengeStore(), try_port80_helper=False)
            _, key_pem = client.issue_certificate([PUBLIC], key=key)
        self.assertEqual(lannoc_p256_certs.load_p256_private_key_from_pem(key_pem), key)
        csr = asked[0]["csr"]
        self.assertIn(key[1].to_bytes(32, "big") + key[2].to_bytes(32, "big"), tls.base64.urlsafe_b64decode(csr + "=" * (-len(csr) % 4)))


class ImportTests(TrustCase):
    def bring(self, *names: str, **kw: Any) -> dict[str, Any]:
        cert, key = lannoc_p256_certs.generate_self_signed_p256_cert(list(names))
        self.pin = lannoc_p256_certs.p256_spki_sha256_b64(cert)
        return self.tls.import_custom_certificate(cert, key, **kw)

    def test_each_name_gets_its_own_certificate(self) -> None:
        old = self.installed()
        self.assertTrue(self.bring(PUBLIC, "*.lab.example.com")["ok"])
        self.assertEqual([self.served(n) for n in (PUBLIC, "a.lab.example.com")], [self.pin] * 2)
        self.assertEqual([self.served(n) for n in (None, "nas.local", "a.b.lab.example.com")], [old] * 3)  # the agents

    def test_without_agents_of_before_there_is_one_certificate(self) -> None:
        self.assertTrue(self.bring(PUBLIC)["ok"])
        self.assertEqual({self.served(), self.served("nas.local")}, {self.pin})

    def test_it_asks_when_agents_use_a_name_of_the_new_one(self) -> None:
        old = self.installed()
        res = self.bring("nas.local")
        self.assertEqual((res["ok"], res["error_key"], res["error_params"]), (False, "tlsAgentsImport", {"names": "nas.local"}))
        self.assertEqual(self.served("nas.local"), old)
        res = self.bring(PUBLIC, "192.0.2.10")  # a certificate for an IP address: then all who come by IP address get it
        self.assertEqual(res["error_params"], {"names": "192.0.2.10"})
        self.assertTrue(self.bring(PUBLIC, "192.0.2.10", sure=True)["ok"])
        self.assertEqual((self.served(), self.served("nas.local")), (self.pin, old))

    def test_back_to_self_signed_asks_and_keeps_the_first_key(self) -> None:
        old = self.installed()
        self.bring(PUBLIC)
        self.assertEqual(self.tls.create_self_signed()["error_key"], "tlsAgentsSelf")
        self.assertEqual(self.served(PUBLIC), self.pin)
        self.assertTrue(self.tls.create_self_signed(sure=True)["ok"])
        self.assertEqual({self.served(), self.served(PUBLIC)}, {old})

    def test_removed_and_made_again(self) -> None:
        old = self.installed()
        self.tls.clear_certificate()
        self.assertEqual(self.installed(), old)


class SavedKeyTests(TrustCase):
    def test_an_unreadable_key_is_not_replaced_without_asking(self) -> None:
        old = self.installed()
        kept = self.tls.agent_key_path
        kept.write_text("damaged", encoding="utf-8")
        self.assertTrue(self.tls.create_self_signed()["ok"])  # key.pem still has it, and the copy is put right
        self.assertEqual(self.served(), old)
        self.tls.key_path.write_text("damaged", encoding="utf-8")
        self.assertTrue(self.tls.create_self_signed()["ok"])
        self.assertEqual(self.served(), old)
        for p in (kept, self.tls.key_path):
            p.write_text("damaged", encoding="utf-8")
        cert = self.tls.cert_path.read_bytes()
        res = self.tls.create_self_signed()
        self.assertEqual((res["ok"], res["error_key"], res["error_params"]), (False, "tlsKeyLost", {"file": "tls/agent_key.pem"}))
        self.assertEqual((self.tls.cert_path.read_bytes(), kept.read_text(encoding="utf-8")), (cert, "damaged"))
        self.assertTrue(self.tls.create_self_signed(sure=True)["ok"])
        self.assertNotEqual(self.served(), old)

    def test_a_certificate_of_an_older_version(self) -> None:
        old = self.installed()
        self.tls.agent_key_path.unlink()  # older versions kept the key only in key.pem
        self.assertTrue(self.tls.issue_letsencrypt(PUBLIC)["ok"])
        self.assertEqual(self.served(), old)

    def test_the_kept_key_stays_with_the_server(self) -> None:
        self.installed()
        self.assertNotIn("PRIVATE", str(self.tls.get_status()) + str(self.tls.pin_info()))
        if tls.os.name != "nt":
            self.assertEqual(self.tls.agent_key_path.stat().st_mode & 0o077, 0)


class RouteTests(LiveServerCase):
    def test_the_page_can_ask_and_go_on(self) -> None:
        cert, key = lannoc_p256_certs.generate_self_signed_p256_cert(["nas.example.com"])
        body = {"cert_pem": cert, "key_pem": key, "enable_https": False}
        st, res = self.call("POST", "/api/tls/self-signed", {"names": ["nas.example.com"], "enable_https": False})
        self.assertEqual(st, 200, res)
        st, res = self.call("POST", "/api/tls/import", body)
        self.assertEqual((st, res.get("error_key")), (400, "tlsAgentsImport"), res)
        self.assertEqual(self.call("POST", "/api/tls/import", {**body, "sure": True})[0], 200)
        st, res = self.call("POST", "/api/tls/self-signed", {"enable_https": False})
        self.assertEqual((st, res.get("error_key")), (400, "tlsAgentsSelf"), res)
        self.assertEqual(self.call("POST", "/api/tls/self-signed", {"enable_https": False, "sure": True})[0], 200)


if __name__ == "__main__":
    unittest.main()