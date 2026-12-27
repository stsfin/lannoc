"""Tests for the IPv6 card, the phone page and the drives of an endpoint."""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

import sys
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
for sub in ("core", "map", "automation", "security", "rmm", "integrations", "iot"):
    sys.path.insert(0, str(ROOT / "modules" / sub))

import lannoc_ipv6_view


class Ipv6MobilePageAndDrivesTests(unittest.TestCase):
    def test_ipv6_prefix_change_can_be_dismissed(self):
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            topo = d / "topology.json"
            topo.write_text('{"nodes": []}', encoding="utf-8")
            lannoc_ipv6_view.save_ipv6_config(d, topo, {"ispPrefix": "2001:db8:1::/56"})
            res = lannoc_ipv6_view.save_ipv6_config(d, topo, {"ispPrefix": "2001:db8:2::/56"})
            self.assertTrue(res["prefixRotated"])
            res2 = lannoc_ipv6_view.save_ipv6_config(d, topo, {"dismissPrefixChange": True})
            self.assertFalse(res2["prefixRotated"])
            self.assertEqual(res2["ispPrefix"], "2001:db8:2::/56")

    def test_mobile_html_does_not_use_document_write(self):
        html = (ROOT / "mobile.html").read_text(encoding="utf-8")
        self.assertNotIn("document.write", html)
        self.assertIn("createElement(\"script\")", html)

    def test_rmm_endpoint_overview_handles_missing_disk_percentage(self):
        js = (ROOT / "modules" / "rmm" / "lannoc-rmm-endpoint-overview.js").read_text(encoding="utf-8")
        self.assertIn("hasPct", js)
        self.assertIn('"—"', js)


if __name__ == "__main__":
    unittest.main()
