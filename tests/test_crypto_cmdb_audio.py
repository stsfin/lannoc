"""The TLS/SSH audit against made-up servers, the NetBox/Snipe-IT comparison and the sound events."""
from __future__ import annotations

import _paths  # noqa: F401
import socket
import ssl
import tempfile
import threading
import unittest
import warnings
from pathlib import Path
from unittest import mock

import lannoc_audio_alerts
import lannoc_cmdb
import lannoc_crypto_audit
import lannoc_p256_certs
from http_recorder import Recorder


def kexinit(*lists: str) -> bytes:
    body = b"\x14" + bytes(16) + b"".join(len(x).to_bytes(4, "big") + x.encode() for x in lists)
    return (len(body) + 5).to_bytes(4, "big") + b"\x04" + body + bytes(4)


class CryptoAuditTests(unittest.TestCase):
    def serve(self, talk) -> int:
        srv = socket.create_server(("127.0.0.1", 0))
        self.addCleanup(srv.close)

        def loop() -> None:
            while True:
                try:
                    conn, _ = srv.accept()
                except OSError:
                    return
                with conn:
                    try:
                        talk(conn)
                    except OSError:
                        pass
        threading.Thread(target=loop, daemon=True).start()
        return srv.getsockname()[1]

    def ssh(self, *chunks: bytes) -> dict:
        def talk(conn: socket.socket) -> None:
            for c in chunks:
                conn.sendall(c)
            conn.recv(100)
        return lannoc_crypto_audit._probe_ssh_host("127.0.0.1", self.serve(talk))

    def test_weak_ssh_is_found_however_the_bytes_arrive(self) -> None:
        weak = kexinit("diffie-hellman-group1-sha1", "ssh-rsa", "3des-cbc")
        for chunks in ((b"SSH-2.0-OpenSSH_9.6\r\n" + weak,), (b"hello\r\nSSH-2.0-OpenSSH_9.6\r\n", weak[:9], weak[9:])):
            r = self.ssh(*chunks)
            self.assertEqual((r["ok"], r["version"]), (False, "SSH-2.0-OpenSSH_9.6"), r)
            self.assertIn("diffie-hellman-group1-sha1", r["cipher"])
        good = self.ssh(b"SSH-2.0-OpenSSH_9.6\r\n" + kexinit("curve25519-sha256", "ssh-ed25519", "chacha20-poly1305@openssh.com"))
        self.assertEqual((good["ok"], good["grade"]), (True, "A"), good)
        self.assertTrue(self.ssh(b"220 mail ready\r\n" * 5000).get("unreachable"))

    def tls(self, low, high, ciphers: str = "ALL:@SECLEVEL=0") -> dict:
        cert, key = lannoc_p256_certs.generate_self_signed_p256_cert(["localhost"], days=30)
        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        with tempfile.TemporaryDirectory(prefix="z9_tls_") as d:
            for name, data in (("c", cert), ("k", key)):
                Path(d, name).write_bytes(data if isinstance(data, bytes) else data.encode())
            ctx.load_cert_chain(Path(d, "c"), Path(d, "k"))
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", DeprecationWarning)
            ctx.minimum_version, ctx.maximum_version = low, high
        ctx.set_ciphers(ciphers)

        def talk(conn: socket.socket) -> None:
            with ctx.wrap_socket(conn, server_side=True) as s:
                s.recv(1)
        return lannoc_crypto_audit._probe_tls_host("127.0.0.1", self.serve(talk))

    def test_old_tls(self) -> None:
        v = ssl.TLSVersion
        only_old = self.tls(v.TLSv1, v.TLSv1_1)
        if only_old.get("unreachable"):
            self.skipTest(f"this OpenSSL cannot speak TLS 1.1: {only_old['issues']}")
        self.assertEqual((only_old["version"], only_old["ok"]), ("TLSv1.1", False), only_old)
        both = self.tls(v.TLSv1, v.TLSv1_3)
        self.assertEqual((both["version"], both["issues"]), ("TLSv1.3", ["Deprecated protocol TLSv1.1"]))

    def test_new_tls_and_cbc(self) -> None:
        v = ssl.TLSVersion
        self.assertEqual(self.tls(v.TLSv1_2, v.TLSv1_3)["grade"], "A")
        cbc = self.tls(v.TLSv1_2, v.TLSv1_2, "ECDHE-ECDSA-AES128-SHA:@SECLEVEL=0")
        self.assertEqual(cbc["issues"], ["Weak cipher ECDHE-ECDSA-AES128-SHA"])

    def test_no_grade_when_nothing_answered(self) -> None:
        with mock.patch.object(lannoc_crypto_audit, "_probe_tls_host", return_value={"unreachable": True, "proto": "TLS", "issues": ["x"]}):
            r = lannoc_crypto_audit.run_crypto_audit({}, {"nodes": [{"id": "a", "ip": "192.0.2.1", "ports": [443], "online": True}]})
        self.assertEqual((r["grade"], r["checkedCount"], r["weakCount"]), ("", 0, 0), r)


class CmdbTests(unittest.TestCase):
    TOPO = {"nodes": [{"id": "a", "label": "NAS", "ip": "192.0.2.5"}, {"id": "b", "label": "By serial", "asset": {"serial": "sn9"}}, {"id": "c", "label": "New one"}]}

    def compare(self, provider: str, answer) -> tuple[dict, Recorder]:
        rec = Recorder(answer)
        self.addCleanup(rec.close)
        return lannoc_cmdb.compare_cmdb({"v49Cmdb": {"provider": provider, "baseUrl": rec.url, "apiToken": "t"}}, self.TOPO), rec

    def test_netbox_in_pages(self) -> None:
        rows = [{"name": f"rack-{i}", "serial": ""} for i in range(250)] + [{"name": "nas.example.test"}, {"name": None, "serial": "SN9"}]

        def answer(m, p, b):
            off = int(p.split("offset=")[1].split("&")[0])
            return 200, {"count": len(rows), "results": rows[off:off + 250]}
        r, rec = self.compare("netbox", answer)
        self.assertEqual((r["remoteCount"], r["matchCount"], r["onlyOnMap"], r["onlyThereCount"]), (252, 2, ["New one"], 250))
        self.assertEqual({m for m, *_ in rec.calls}, {"GET"}, "nothing is written")

    def test_snipeit_and_its_refusal(self) -> None:
        r, _ = self.compare("snipeit", lambda m, p, b: (200, {"total": 1, "rows": [{"name": "nas", "serial": ""}]}))
        self.assertEqual((r["matchCount"], r["onlyThereCount"]), (1, 0))
        with self.assertRaisesRegex(ValueError, "Unauthorized"):
            self.compare("snipeit", lambda m, p, b: (200, {"status": "error", "messages": "Unauthorized"}))


class AudioTests(unittest.TestCase):
    def test_volume_zero_stays_zero(self) -> None:
        saved: dict = {}
        self.assertEqual(lannoc_audio_alerts.save_audio_config(saved, {"volume": 0})["volume"], 0)
        with self.assertRaises(ValueError):
            lannoc_audio_alerts.save_audio_config(saved, {"volume": "loud"})

    def test_which_events_sound(self) -> None:
        topo = {"nodes": [{"id": "nas", "critical": True}, {"id": "tv"}, {"id": "wan", "category": "wan"}]}
        ev = [{"kind": "offline", "nodeId": x, "label": x, "ts": "t"} for x in ("nas", "tv", "wan")]
        ev += [{"kind": "service_down", "nodeId": "tv", "label": "TV", "detail": "443"}, {"kind": "roam", "nodeId": "nas"}]
        self.assertEqual([(e["nodeId"], e["kind"]) for e in lannoc_audio_alerts.audio_events(ev, topo)],
                         [("nas", "offline"), ("wan", "offline"), ("tv", "service_down")])


if __name__ == "__main__":
    unittest.main()
