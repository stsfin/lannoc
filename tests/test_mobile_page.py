"""Live-HTTP tests for the /mobile phone page and its split modules (Batch 17)."""
from __future__ import annotations

import re
import unittest

from live_server import LiveServerCase


class MobilePageTests(LiveServerCase):
    EXPECTED_MODULES = (
        "/modules/core/lannoc-mobile-app.js",
        "/modules/core/lannoc-mobile-auth.js",
        "/modules/core/lannoc-mobile-overview.js",
        "/modules/core/lannoc-mobile-devices.js",
        "/modules/core/lannoc-mobile-subnet-calc.js",
        "/modules/core/lannoc-mobile-fleet.js",
        "/modules/core/lannoc-mobile-tickets.js",
    )

    def test_mobile_page_serves_cache_busted_scripts_and_all_load(self) -> None:
        st, raw, hdrs = self.raw("GET", "/mobile", token=False)
        self.assertEqual(st, 200)
        self.assertIn("text/html", hdrs.get("Content-Type", ""))
        html = raw.decode("utf-8")
        for path in self.EXPECTED_MODULES:
            m = re.search(rf'src="{re.escape(path)}\?v=([^"]+)"', html)
            self.assertIsNotNone(m, f"Expected cache-busted script tag for {path}")
            jst, jraw, jhdrs = self.raw("GET", path, token=False)
            self.assertEqual(jst, 200, path)
            self.assertIn("javascript", jhdrs.get("Content-Type", ""))
            self.assertGreater(len(jraw), 200)


if __name__ == "__main__":
    unittest.main()
