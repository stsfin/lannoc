"""What devices say about themselves on the network: read safely, and only added where nothing is."""
import http.server
import ipaddress
import socket
import struct
import threading
import unittest
from unittest import mock

import _paths  # noqa: F401
import z9_device_announcements as heard
import z9_mdns

DESCRIPTION = """<?xml version="1.0"?><root><device><deviceType>urn:schemas-upnp-org:device:{kind}:1</deviceType>
<friendlyName>127.0.0.1 - Syn &amp; Room</friendlyName><manufacturer>Syn Audio</manufacturer><modelName>Syn One</modelName>
<deviceList><device><friendlyName>Inside</friendlyName></device></deviceList></device></root>"""


def name(*labels):
    return b"".join(bytes([len(x.encode())]) + x.encode() for x in labels) + b"\0"


def record(owner, rtype, content):
    return owner + struct.pack(">HHIH", rtype, 1, 120, len(content)) + content


def packet(*recs):
    return struct.pack(">HHHHHH", 0, 0x8400, 0, len(recs), 0, 0) + b"".join(recs)


def txt(**pairs):
    return b"".join(bytes([len(f"{k}={v}".encode())]) + f"{k}={v}".encode() for k, v in pairs.items())


class BonjourTests(unittest.TestCase):
    def _browse(self, *answers, services=("_airplay._tcp.local",)):
        """A device on this computer that answers whatever is asked."""
        dev = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.addCleanup(dev.close)
        dev.bind(("127.0.0.1", 0))
        dev.settimeout(3)
        asked = []

        def answer():
            for a in answers:
                try:
                    q, who = dev.recvfrom(2000)
                except OSError:
                    return
                asked.append(q)
                dev.sendto(a, who)

        threading.Thread(target=answer, daemon=True).start()
        with mock.patch.object(z9_mdns, "GROUP", dev.getsockname()):
            return z9_mdns.browse(list(services), 0.6), asked

    def test_name_and_details_in_one_answer(self):
        inst = name("Syn TV. Upstairs", "_airplay", "_tcp", "local")
        found, _ = self._browse(packet(record(name("_airplay", "_tcp", "local"), 12, inst), record(inst, 16, txt(model="SYN55", manufacturer="Syn"))))
        self.assertEqual(found, [{"ip": "127.0.0.1", "service": "_airplay._tcp.local", "name": "Syn TV. Upstairs", "txt": {"model": "SYN55", "manufacturer": "Syn"}}])

    def test_the_details_are_asked_for_when_they_are_missing(self):
        inst = name("Syn TV", "_airplay", "_tcp", "local")
        found, asked = self._browse(packet(record(name("_airplay", "_tcp", "local"), 12, inst)), packet(record(inst, 16, txt(model="SYN55"))))
        self.assertEqual(found[0]["txt"], {"model": "SYN55"})
        self.assertIn(inst, asked[1])

    def test_somebody_who_answers_for_another_device(self):
        """A router that passes Bonjour on, or an Apple TV that speaks for a sleeping Mac."""
        inst, host = name("Syn Mac", "_smb", "_tcp", "local"), name("syn-mac", "local")
        found, _ = self._browse(packet(record(name("_smb", "_tcp", "local"), 12, inst), record(inst, 33, b"\0\0\0\0\x01\xbd" + host), record(host, 1, bytes([192, 0, 2, 9])),
                                       record(inst, 16, txt(a="b"))), services=("_smb._tcp.local",))
        self.assertEqual(found[0]["ip"], "192.0.2.9")

    def test_other_services_and_broken_packets(self):
        self.assertEqual(self._browse(packet(record(name("_evil", "_tcp", "local"), 12, name("x", "_evil", "_tcp", "local"))))[0], [])
        self.assertEqual(self._browse(b"\xff" * 40)[0], [])
        self.assertEqual(z9_mdns._txt(b"\x05ab=c"), {"ab": "c"})


class DescriptionTests(unittest.TestCase):
    def setUp(self):
        test = self
        self.kind, self.status, self.asked = "ZonePlayer", 200, []

        class Device(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                test.asked.append(self.path)
                self.send_response(test.status)
                if test.status == 302:
                    self.send_header("Location", "/elsewhere")
                self.end_headers()
                self.wfile.write(DESCRIPTION.format(kind=test.kind).encode())

            def log_message(self, *a):
                pass

        srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Device)
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.shutdown)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.url = f"http://127.0.0.1:{srv.server_address[1]}/d.xml"

    def test_read_from_the_device(self):
        self.assertEqual(heard._of_upnp("127.0.0.1", [self.url]), {"name": "Syn & Room", "maker": "Syn Audio", "model": "Syn One", "category": "media"})

    def test_a_media_program_does_not_name_the_computer(self):
        self.kind = "MediaServer"
        self.assertEqual(heard._of_upnp("127.0.0.1", [self.url]), {})

    def test_the_server_is_not_sent_anywhere(self):
        """A device could name any address, and have the server open it."""
        self.assertEqual(heard._of_upnp("192.0.2.5", [self.url, "file:///etc/passwd", "http://192.0.2.5@127.0.0.1/", "http://[bad/", "http://192.0.2.5:99999/"]), {})
        self.assertEqual(self.asked, [])
        self.status = 302
        self.assertEqual(heard._of_upnp("127.0.0.1", [self.url]), {})
        self.assertEqual(self.asked, ["/d.xml"])


class MeaningTests(unittest.TestCase):
    def test_what_each_service_says(self):
        for service, txts, want in (
            ("_googlecast._tcp.local", {"fn": "Kitchen", "md": "Google Nest Mini"}, ("Kitchen", "Google", "Google Nest Mini", "google")),
            ("_googlecast._tcp.local", {"fn": "Sofa", "md": "BRAVIA 4K"}, ("Sofa", "", "BRAVIA 4K", "media")),
            ("_airplay._tcp.local", {"model": "AppleTV14,1"}, ("Syn", "Apple", "AppleTV14,1", "media")),
            ("_airplay._tcp.local", {"model": "Mac14,2"}, ("Syn", "Apple", "Mac14,2", "pc")),
            ("_ipp._tcp.local", {"ty": "Syn Laser 5", "usb_mfg": "Syn"}, ("Syn", "Syn", "Syn Laser 5", "iot")),
            ("_hap._tcp.local", {"md": "SynPlug"}, ("Syn", "", "SynPlug", "iot")),
            ("_smb._tcp.local", {}, ("Syn", "", "", "")),
        ):
            self.assertEqual(tuple(heard._of_bonjour(service, "Syn", txts)[k] for k in ("name", "maker", "model", "category")), want)
        self.assertEqual(heard._clean("a\x00b\u202e c\n" + "x" * 99), ("a b c " + "x" * 99)[:64])

    def test_nothing_is_sent_for_a_network_the_server_is_not_in(self):
        with mock.patch.object(heard, "discover_ssdp_services", side_effect=AssertionError), mock.patch.object(z9_mdns, "browse", side_effect=AssertionError):
            self.assertEqual(heard.hear(ipaddress.IPv4Network("192.0.2.0/24"), {"198.51.100.4"}), {})

    def test_the_answers_of_one_device_are_joined(self):
        net = ipaddress.IPv4Network("192.0.2.0/24")
        bonjour = [{"ip": "192.0.2.7", "service": "_smb._tcp.local", "name": "SYN-NAS", "txt": {}}, {"ip": "192.0.2.7", "service": "_googlecast._tcp.local", "name": "x", "txt": {"fn": "Living room", "md": ""}},
                   {"ip": "198.51.100.9", "service": "_smb._tcp.local", "name": "elsewhere", "txt": {}}, {"ip": "192.0.2.1", "service": "_smb._tcp.local", "name": "this server", "txt": {}}]
        with mock.patch.object(heard, "discover_ssdp_services", return_value=[{"ip": "192.0.2.7", "locations": ["u"]}]), mock.patch.object(z9_mdns, "browse", return_value=bonjour), \
                mock.patch.object(heard, "_of_upnp", return_value={"name": "n", "maker": "Syn", "model": "TV 1", "category": "media"}):
            self.assertEqual(heard.hear(net, {"192.0.2.1"}), {"192.0.2.7": {"name": "Living room", "maker": "Syn", "model": "TV 1", "category": "media"}})

    def test_only_what_is_empty_is_filled_in(self):
        said = {"192.0.2.7": {"name": "Living room", "maker": "Syn", "model": "TV 1", "category": "media"}}
        new = [{"ips": ["192.0.2.7"], "hostname": "", "vendor": "Unknown Vendor"}, {"ips": ["192.0.2.8"], "hostname": "", "vendor": ""}]
        nodes = [{"ips": ["192.0.2.7"], "label": "Mine", "vendor": "My text", "model": ""}, {"ips": ["192.0.2.7"], "vendor": "", "model": "Own"},
                 {"ips": ["192.0.2.7"], "vendor": "", "source": "remote-probe"}, {"ips": []}]
        asked = []
        heard.fill_in(said, nodes, new, lambda ip: asked.append(ip) or {"name": "Cast", "maker": "Google", "model": "Google Home", "category": "google"})
        self.assertEqual(asked, ["192.0.2.8"], "only those that said nothing")
        self.assertEqual(new[0], {"ips": ["192.0.2.7"], "hostname": "Living room", "vendor": "Syn TV 1", "model": "TV 1", "category": "media"})
        self.assertEqual((new[1]["hostname"], new[1]["vendor"]), ("Cast", "Google Home"))
        self.assertEqual(nodes[0], {"ips": ["192.0.2.7"], "label": "Mine", "vendor": "My text", "model": "TV 1"})
        self.assertEqual((nodes[1]["vendor"], nodes[1]["model"], nodes[2]["vendor"]), ("Syn TV 1", "Own", ""))


if __name__ == "__main__":
    unittest.main()
