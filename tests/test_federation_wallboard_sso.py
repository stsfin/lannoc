"""The wallboard of the linked sites: what it shows, and that it is not for everybody."""
import json
import unittest

import live_server


class WallboardTests(live_server.LiveServerCase):
    def test_all_sites_on_one_page(self):
        for name, url in (("Helsinki DC", "https://hel.example.com"), ("Berlin <b>", "https://ber.example.com")):
            self.assertEqual(self.call("POST", "/api/v46/federation/sites", {"name": name, "url": url, "apiKey": "syn-shared-key"})[0], 200)
        st, wb = self.call("GET", "/api/v46/federation/wallboard")
        self.assertEqual((st, wb["site_count"]), (200, 3))
        st, page, _ = self.raw("GET", "/federation/wallboard")
        self.assertEqual(st, 200)
        self.assertIn(b"Helsinki DC", page)
        self.assertIn(b"href='https://hel.example.com", page)
        self.assertNotIn(b"Berlin <b>", page)
        self.assertNotIn(b"syn-shared-key", page + json.dumps(wb).encode())

    def test_the_pages_need_a_sign_in(self):
        for path in ("/federation/wallboard", "/board/any-board"):
            with self.subTest(path):
                st, page, _ = self.raw("GET", path, token=False)
                self.assertNotIn(b"class='card'", page)
                self.assertNotEqual(st, 404, "nobody learns which boards exist")


if __name__ == "__main__":
    unittest.main()
