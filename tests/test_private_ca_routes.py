"""The private CA of Settings > Security (/api/v62/ca/*). The certificates are used for real TLS connections in memory, as a
device and a browser would: accepted with the CA's root installed, refused without it."""
from __future__ import annotations

import json
import os
import ssl
import tempfile
import unittest

from live_server import LiveServerCase

CA = "/api/v62/ca/"


def handshake(chain: str, key: str, root: str, name: str) -> None:
    """A TLS handshake in memory between a device with this certificate and a browser that trusts only root."""
    with tempfile.TemporaryDirectory() as td:
        cert_file, key_file = os.path.join(td, "c.pem"), os.path.join(td, "k.pem")
        for path, text in ((cert_file, chain), (key_file, key)):
            with open(path, "w", encoding="ascii") as fh:
                fh.write(text)
        srv = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        srv.load_cert_chain(cert_file, key_file)
    cli = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    cli.verify_flags |= ssl.VERIFY_X509_STRICT
    cli.load_verify_locations(cadata=root)
    a, b = ssl.MemoryBIO(), ssl.MemoryBIO()
    s, c = srv.wrap_bio(a, b, server_side=True), cli.wrap_bio(b, a, server_hostname=name)
    done = set()
    for _ in range(10):
        for side in (c, s):
            try:
                side.do_handshake()
                done.add(side)
            except ssl.SSLWantReadError:
                pass
        if len(done) == 2:
            return
    raise AssertionError("no handshake")


class PrivateCaTests(LiveServerCase):
    def setUp(self) -> None:
        import shutil
        import lannoc_rmm_agent as rmm
        (self.d / "v62_private_ca.json").unlink(missing_ok=True)
        shutil.rmtree(self.d / "private_ca", ignore_errors=True)
        self.step = rmm.issue_step_up_token(self.d)["step_up_token"]

    def go(self, path: str, body: dict, step: bool = True) -> tuple[int, dict]:
        st, raw, _ = self.raw("POST", CA + path, body, headers={"X-LanMap-StepUp-Token": self.step} if step else {})
        return st, json.loads(raw)

    def start(self) -> dict:
        st, res = self.go("init", {"root_cn": "Synthetic Root"})
        self.assertEqual(st, 200, res)
        return res

    def test_a_browser_that_trusts_the_root_accepts_an_issued_certificate(self) -> None:
        self.start()
        st, res = self.go("issue", {"common_name": "nas.syn.test", "sans": "192.0.2.7, *.apps.syn.test"})
        self.assertEqual(st, 200, res)
        root = self.call("GET", CA + "status")[1]["root_pem"]
        for name in ("nas.syn.test", "192.0.2.7", "x.apps.syn.test"):
            handshake(res["cert_pem"], res["key_pem"], root, name)
        with self.assertRaises(ssl.SSLCertVerificationError):
            handshake(res["cert_pem"], res["key_pem"], root, "other.syn.test")

    def test_another_root_is_not_trusted(self) -> None:
        import lannoc_p256_certs
        self.start()
        res = self.go("issue", {"common_name": "nas.syn.test"})[1]
        with self.assertRaises(ssl.SSLCertVerificationError):
            handshake(res["cert_pem"], res["key_pem"], lannoc_p256_certs.generate_self_signed_p256_cert(["nas.syn.test"])[0], "nas.syn.test")

    def test_private_keys_are_not_kept_in_the_list_or_shown_again(self) -> None:
        self.start()
        self.go("issue", {"common_name": "nas.syn.test"})
        self.assertNotIn("PRIVATE KEY", json.dumps(self.call("GET", CA + "status")[1]))
        self.assertNotIn("PRIVATE KEY", (self.d / "v62_private_ca.json").read_text(encoding="utf-8"))

    def test_serial_and_fingerprint_are_those_of_the_certificate(self) -> None:
        import hashlib
        self.start()
        res = self.go("issue", {"common_name": "nas.syn.test"})[1]
        self.assertEqual(res["cert"]["fingerprint_sha256"], hashlib.sha256(ssl.PEM_cert_to_DER_cert(res["cert_pem"][:res["cert_pem"].index("-----END") + 25])).hexdigest())

    def test_a_second_setup_does_not_replace_the_root(self) -> None:
        first = self.start()["fingerprint_sha256"]
        self.assertEqual(self.go("init", {"root_cn": "Another"})[1].get("error_key"), "caErrExists")
        self.assertEqual(self.call("GET", CA + "status")[1]["fingerprint_sha256"], first)

    def test_no_certificate_without_a_ca_and_none_for_a_bad_name(self) -> None:
        self.assertEqual(self.go("issue", {"common_name": "nas.syn.test"})[1].get("error_key"), "caErrNoCa")
        self.start()
        for bad in ("", "two words", "a_b!.test", "nas.syn.test\nx"):
            self.assertEqual(self.go("issue", {"common_name": bad})[1].get("error_key"), "caErrName", bad)
        self.assertEqual(self.go("issue", {"common_name": "nas.syn.test", "sans": "ok.test, not ok"})[1].get("error_key"), "caErrName")

    def test_making_certificates_needs_a_confirmation(self) -> None:
        for path, body in (("init", {}), ("issue", {"common_name": "nas.syn.test"}), ("revoke", {"cert_id": "x"})):
            st, res = self.go(path, body, step=False)
            self.assertEqual((st, res.get("step_up_required")), (403, True), path)

    def test_revoking_marks_it_and_an_unknown_one_is_an_error(self) -> None:
        self.start()
        cid = self.go("issue", {"common_name": "nas.syn.test"})[1]["cert"]["cert_id"]
        self.assertEqual(self.go("revoke", {"cert_id": cid})[0], 200)
        self.assertEqual(self.call("GET", CA + "status")[1]["certs"][0]["status"], "revoked")
        self.assertEqual(self.go("revoke", {"cert_id": "nope"})[0], 400)

    def change(self, fn) -> None:
        p = self.d / "v62_private_ca.json"
        ca = json.loads(p.read_text(encoding="utf-8"))
        fn(ca)
        p.write_text(json.dumps(ca), encoding="utf-8")

    def test_an_expired_root_can_be_replaced(self) -> None:
        first = self.start()["fingerprint_sha256"]
        self.change(lambda ca: ca.update(expires_at="2020-01-01T00:00:00+00:00"))
        self.assertTrue(self.call("GET", CA + "status")[1]["expired"])
        self.assertEqual(self.go("issue", {"common_name": "nas.syn.test"})[1].get("error_key"), "caErrExpired")
        self.assertNotEqual(self.start()["fingerprint_sha256"], first)
        self.assertEqual(self.go("issue", {"common_name": "nas.syn.test"})[0], 200)

    def test_a_certificate_in_use_never_drops_off_the_list(self) -> None:
        self.start()
        self.go("issue", {"common_name": "first.syn.test"})
        self.change(lambda ca: ca.update(certs=[{**ca["certs"][0], "cert_id": f"c{i}"} for i in range(200)]))
        self.assertEqual(self.go("issue", {"common_name": "nas.syn.test"})[1].get("error_key"), "v63ErrFull")
        self.go("revoke", {"cert_id": "c5"})
        self.assertEqual(self.go("issue", {"common_name": "nas.syn.test"})[0], 200)
        ids = [c["cert_id"] for c in self.call("GET", CA + "status")[1]["certs"]]
        self.assertEqual((len(ids), "c5" in ids, "c199" in ids), (200, False, True))

    def test_names_are_not_left_out_silently(self) -> None:
        self.start()
        self.assertEqual(self.go("issue", {"common_name": "a.test", "sans": ",".join(f"n{i}.test" for i in range(40))})[0], 400)

    def test_a_ca_of_an_older_version_counts_as_not_set_up(self) -> None:
        """It was only a list: no key and no certificate was ever made."""
        (self.d / "v62_private_ca.json").write_text(json.dumps({"initialized": True, "root_cn": "Old", "serial": "AB", "certs": [{"cert_id": "crt_1", "common_name": "x", "status": "active"}]}), encoding="utf-8")
        st = self.call("GET", CA + "status")[1]
        self.assertEqual((st["initialized"], st["certs"]), (False, []))
        self.start()


if __name__ == "__main__":
    unittest.main()
