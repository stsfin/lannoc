"""A role that is limited to some customers can't change, take over or delete the portal of another one."""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

import _paths  # noqa: F401
import z9_customer_portal as cp


class CustomerPortalScopeTests(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.d = Path(tmp.name)
        self.assertTrue(cp.save_customer_portal(self.d, {"slug": "beta-portal", "customer_id": "beta", "password": "synthetic-pw-1"})["ok"])

    def _slugs(self) -> dict[str, str]:
        return {p["slug"]: p["customer_id"] for p in cp.list_customer_portals(self.d)["portals"]}

    def test_another_customers_portal_stays(self) -> None:
        for slug in ("beta-portal", "Beta_Portal", " beta portal "):
            for res in (cp.delete_customer_portal(self.d, slug, ["acme"]),
                        cp.save_customer_portal(self.d, {"slug": slug, "customer_id": "acme", "password": "synthetic-pw-2"}, ["acme"]),
                        cp.save_customer_portal(self.d, {"slug": slug, "enabled": False}, ["acme"])):
                self.assertEqual((res["ok"], res["error_key"]), (False, "commonErrScope"), slug)
        self.assertEqual(self._slugs(), {"beta-portal": "beta"})

    def test_own_portal_can_be_changed_and_deleted(self) -> None:
        self.assertTrue(cp.save_customer_portal(self.d, {"slug": "acme", "customer_id": "acme", "password": "synthetic-pw-3"}, ["acme"])["ok"])
        self.assertEqual(cp.save_customer_portal(self.d, {"slug": "acme", "customer_id": "beta", "password": "synthetic-pw-4"}, ["acme"])["error_key"], "commonErrScope")
        self.assertTrue(cp.delete_customer_portal(self.d, "Acme", ["acme"])["ok"])
        self.assertEqual(self._slugs(), {"beta-portal": "beta"})

    def test_refusals_can_be_translated(self) -> None:
        for body, key in (({}, "errFillFields"), ({"slug": "x"}, "errFillFields"), ({"slug": "x", "customer_id": "c"}, "cpErrPw"),
                          ({"slug": "x", "customer_id": "c", "password": "short"}, "cpErrPw"), ({"slug": "beta-portal", "customer_id": "c"}, "cpErrOtherCust")):
            self.assertEqual(cp.save_customer_portal(self.d, body)["error_key"], key, body)
        self.assertEqual(cp.delete_customer_portal(self.d, "gone")["error_key"], "commonErrGone")


if __name__ == "__main__":
    unittest.main()
