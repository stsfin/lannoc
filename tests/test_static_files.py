"""How scripts, styles, icons and pages are sent: compressed, and kept by the browser until they change."""
from live_server import LiveServerCase
import gzip
import http.client
import os
import re
import tempfile
import unittest
from pathlib import Path

import z9_static_files as sf

GZ = {"Accept-Encoding": "gzip, deflate, br"}
SCRIPT = "/modules/core/z9-core.js"


class StaticFileTests(LiveServerCase):
    def versioned(self, page: str = "/", file: str = SCRIPT) -> str:
        html = self.raw("GET", page, token=False)[1].decode("utf-8")
        m = re.search(rf'"/?({re.escape(file[1:])}\?v=[0-9a-f]+)"', html)
        self.assertIsNotNone(m, f"{page} asks for {file} without a fingerprint")
        return "/" + m[1]

    def test_a_named_version_is_compressed_and_kept(self) -> None:
        for page, file in (("/", SCRIPT), ("/", "/modules/core/z9-print.css"), ("/mobile", "/modules/core/z9-mobile-app.js"),
                           ("/setup.html", "/lang/z9-i18n-en.js")):
            st, raw, hdr = self.raw("GET", self.versioned(page, file), token=False, headers=GZ)
            self.assertEqual((st, hdr["Cache-Control"], hdr["Content-Encoding"], hdr["Vary"]), (200, sf.KEEP, "gzip", "Accept-Encoding"), file)
            self.assertEqual(int(hdr["Content-Length"]), len(raw))
            self.assertEqual(gzip.decompress(raw), (self.sm.APP_DIR / file[1:]).read_bytes())

    def test_a_browser_that_takes_no_compression_gets_the_plain_file(self) -> None:
        for headers in ({}, {"Accept-Encoding": "identity"}, {"Accept-Encoding": "gzip;q=0, br"}):
            _, raw, hdr = self.raw("GET", SCRIPT, token=False, headers=headers)
            self.assertIsNone(hdr["Content-Encoding"])
            self.assertEqual(raw, (self.sm.APP_DIR / SCRIPT[1:]).read_bytes())

    def test_without_the_right_version_the_browser_asks_each_time(self) -> None:
        for address in (SCRIPT, SCRIPT + "?v=5.38.0-abc1234", "/lang/z9-i18n-fi.js", "/svg/z9-logo.svg"):
            st, _, hdr = self.raw("GET", address, token=False)
            self.assertEqual((st, hdr["Cache-Control"]), (200, "no-cache"), address)
            st2, raw2, hdr2 = self.raw("GET", address, token=False, headers={"If-None-Match": hdr["ETag"]})
            self.assertEqual((st2, raw2, hdr2["ETag"], hdr2["Content-Length"]), (304, b"", hdr["ETag"], None))
            self.assertEqual(self.raw("GET", address, token=False, headers={"If-None-Match": '"other"'})[0], 200)

    def test_an_answer_without_a_body_leaves_the_connection_usable(self) -> None:
        con = http.client.HTTPConnection("127.0.0.1", self.server.server_address[1], timeout=10)
        self.addCleanup(con.close)
        con.request("GET", SCRIPT)
        r = con.getresponse()
        mark = r.headers["ETag"]
        r.read()
        for want in (304, 304, 200):
            con.request("GET", SCRIPT, headers={"If-None-Match": mark} if want == 304 else {})
            r = con.getresponse()
            self.assertEqual((r.status, len(r.read()) > 0), (want, want == 200))

    def test_the_page_the_map_and_the_api_are_never_kept(self) -> None:
        for address in ("/", "/setup.html", "/topology-data.js", "/topology.json", "/sw.js", "/manifest.json", "/api/ping", "/modules/demo/demo-topology.json"):
            st, _, hdr = self.raw("GET", address, headers=GZ)
            self.assertEqual((st, hdr["Cache-Control"]), (200, "no-store"), address)
        self.assertEqual(self.raw("GET", "/mobile")[2]["Cache-Control"], "no-cache")

    def test_the_page_is_compressed_too(self) -> None:
        plain = self.raw("GET", "/")[1]
        _, raw, hdr = self.raw("GET", "/", headers=GZ)
        self.assertEqual((hdr["Content-Encoding"], gzip.decompress(raw)), ("gzip", plain))

    def test_every_script_and_style_of_the_page_has_a_fingerprint(self) -> None:
        html = self.raw("GET", "/", token=False)[1].decode("utf-8")
        found = re.findall(r'(?:src|href)="((?:lang|modules)/[^"]+)"', html)
        self.assertGreater(len(found), 400)
        # The other language is chosen in the browser, so the server can't name its version.
        self.assertEqual([a for a in found if not re.search(r"\?v=[0-9a-f]{12}$", a)], ["lang/z9-i18n-' + l + '.js"])


class FingerprintTests(unittest.TestCase):
    def test_a_changed_file_gets_a_new_address_and_an_unchanged_one_keeps_it(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "modules/core").mkdir(parents=True)
            js = root / "modules/core/z9-one.js"
            page = b'<script src="modules/core/z9-one.js"></script><script src="modules/core/z9-gone.js"></script>'
            js.write_text("one", encoding="utf-8")
            first = sf.with_fingerprints(page, root)
            self.assertIn(b'z9-gone.js"', first)
            os.utime(js, (1, 1))
            self.assertEqual(sf.with_fingerprints(page, root), first)
            js.write_text("two", encoding="utf-8")
            os.utime(js, (2, 2))
            self.assertNotEqual(sf.with_fingerprints(page, root), first)
            self.assertEqual(sf.asset_reply(js, "", None, None)[1], b"two")

    def test_what_counts_as_a_file_of_the_page(self) -> None:
        for rel, want in (("lang/z9-i18n-fi.js", True), ("svg/z9-logo.svg", True), ("modules/map/z9-map.css", True),
                          ("modules/demo/demo-topology.json", False), ("topology-data.js", False), ("sw.js", False), ("settings.json", False)):
            self.assertEqual(sf.is_asset(rel), want, rel)


if __name__ == "__main__":
    unittest.main()
