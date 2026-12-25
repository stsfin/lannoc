"""The customer portal (/api/v60/portals, /api/v60/portal/<slug>): two made-up customers with their endpoints and tickets."""
from __future__ import annotations

import json
import unittest
from unittest import mock

from live_server import LiveServerCase

V = "/api/v60/"


class CustomerPortalTests(LiveServerCase):
    def setUp(self) -> None:
        import lannoc_rmm_agent as rmm
        for f in ("customer_portals.json", "v57_enterprise.json"):
            (self.d / f).unlink(missing_ok=True)
        with rmm._STATE_LOCK:
            st = rmm._load_state(self.d)
            st["agents"] = {
                "syn-a1": {"agent_id": "syn-a1", "hostname": "SYN-A1", "os": "Windows 11", "customer_id": "syn-a", "last_seen": rmm._now_iso(),
                           "last_seen_ts": __import__("time").time(), "telemetry": {"pending_updates": 4, "bitlocker_active": False, "antivirus_active": True}},
                "syn-a2": {"agent_id": "syn-a2", "hostname": "SYN-A2", "os": "Debian 12", "customer_id": "syn-a", "telemetry": {"pending_updates": 0}},
                "syn-b1": {"agent_id": "syn-b1", "hostname": "SYN-B1", "os": "Debian 12", "customer_id": "syn-b"},
            }
            rmm._save_state(self.d, st)

    def save(self, **fields: object) -> tuple[int, dict]:
        return self.call("POST", V + "portals/save", {"slug": "syn-a", "customer_id": "syn-a", "brand_name": "Synthetic A", "password": "syn-pass-1", **fields})

    def portal(self, password: str = "syn-pass-1", slug: str = "syn-a") -> tuple[int, dict]:
        st, raw, _ = self.raw("GET", V + "portal/" + slug, headers={"X-Portal-Password": password})
        return st, json.loads(raw)

    def test_the_password_hash_is_never_sent(self) -> None:
        st, res = self.save()
        self.assertEqual((st, res["portal"]["has_password"]), (200, True))
        rows = self.call("GET", V + "portals")[1]["portals"]
        self.assertEqual([r["slug"] for r in rows], ["syn-a"])
        self.assertNotIn("pbkdf2", json.dumps([res, rows]))

    def test_the_portal_needs_its_password(self) -> None:
        self.save()
        self.assertEqual(self.portal("wrong")[0], 403)
        self.assertEqual(self.portal("")[1].get("auth_required"), True)
        self.assertEqual(self.portal()[0], 200)
        self.assertEqual(self.call("GET", V + "portal/syn-a?password=syn-pass-1")[0], 200)
        self.assertEqual(self.call("GET", V + "portal/syn-missing")[0], 403)

    def test_only_its_own_customer(self) -> None:
        self.save()
        self.call("POST", "/api/v57/tickets/create", {"title": "Synthetic B ticket", "customer_id": "syn-b"})
        res = self.portal()[1]
        self.assertEqual({a["hostname"] for a in res["assets"]}, {"SYN-A1", "SYN-A2"})
        self.assertNotIn("Synthetic B", json.dumps(res))

    def test_a_portal_without_a_customer_shows_nobody(self) -> None:
        st, res = self.save(customer_id="", slug="syn-all")
        self.assertEqual(st, 400, res)
        (self.d / "customer_portals.json").write_text(json.dumps([{"slug": "syn-old", "customer_id": "", "brand_name": "Old", "brand_color": "", "enabled": True,
                                                                   "allow_ticket_submit": True, "password_hash": ""}]), encoding="utf-8")
        self.assertNotIn("SYN-", json.dumps(self.portal("", "syn-old")[1]))

    def test_the_numbers_come_from_the_last_check_in(self) -> None:
        self.save()
        res = self.portal()[1]
        a = {x["hostname"]: x for x in res["assets"]}
        self.assertEqual((a["SYN-A1"]["online"], a["SYN-A1"]["pending_updates"], a["SYN-A1"]["bitlocker_active"], a["SYN-A1"]["av_active"]), (True, 4, False, True))
        self.assertEqual((a["SYN-A2"]["online"], res["summary"]["online_count"], res["summary"]["patch_compliance_pct"]), (False, 1, 50.0))

    def test_a_ticket_is_stored_and_shown(self) -> None:
        self.save()
        path = V + "portal/syn-a/ticket"
        self.assertEqual(self.call("POST", path, {"subject": "Printer", "password": "wrong"})[0], 400)
        self.assertEqual(self.call("POST", path, {"subject": "", "password": "syn-pass-1"})[0], 400)
        st, res = self.call("POST", path, {"subject": "Printer", "description": "Synthetic", "password": "syn-pass-1"})
        self.assertEqual(st, 200, res)
        stored = self.call("GET", "/api/v57/tickets?status=all")[1]["tickets"]
        self.assertEqual([(t["title"], t["customer_id"]) for t in stored], [("[Synthetic A] Printer", "syn-a")])
        self.assertEqual([t["title"] for t in self.portal()[1]["tickets"]], ["[Synthetic A] Printer"])

    def test_a_ticket_that_was_not_stored_is_not_reported_as_sent(self) -> None:
        self.save()
        import lannoc_msp_ops
        with mock.patch.object(lannoc_msp_ops, "create_ticket", side_effect=OSError("synthetic: disk full")):
            st, res = self.call("POST", V + "portal/syn-a/ticket", {"subject": "Printer", "password": "syn-pass-1"})
        self.assertEqual((st, res["ok"]), (400, False), res)

    def test_a_partial_save_keeps_the_rest(self) -> None:
        self.save(brand_color="#112233", enabled=False, allow_ticket_submit=False)
        res = self.call("POST", V + "portals/save", {"slug": "syn-a", "brand_name": "Renamed"})[1]["portal"]
        self.assertEqual((res["brand_name"], res["brand_color"], res["enabled"], res["allow_ticket_submit"], res["has_password"]), ("Renamed", "#112233", False, False, True))

    def test_guessing_the_password_is_stopped(self) -> None:
        self.save(slug="syn-guess")
        codes = [self.portal(f"guess-{i}", "syn-guess")[0] for i in range(12)]
        self.assertEqual(codes[-1], 429)
        self.assertEqual(self.portal(slug="syn-guess")[0], 429)

    def test_a_customer_gets_in_without_a_z9_account(self) -> None:
        self.save()
        st, raw, _ = self.raw("GET", V + "portal/syn-a", token=False, headers={"X-Portal-Password": "syn-pass-1"})
        self.assertEqual((st, "SYN-A1" in raw.decode()), (200, True), raw[:200])
        self.assertEqual(self.call("GET", V + "portal/syn-a", token=False)[0], 403)
        st, res = self.call("POST", V + "portal/syn-a/ticket", {"subject": "Printer", "password": "syn-pass-1"}, token=False)
        self.assertEqual(st, 200, res)
        self.assertIn(self.call("GET", V + "portals", token=False)[0], (401, 403), "the list of portals stays inside")

    def test_no_portal_without_a_password(self) -> None:
        self.assertEqual(self.save(slug="syn-open", password="")[0], 400)
        self.assertEqual(self.save(slug="syn-short", password="123")[0], 400)
        (self.d / "customer_portals.json").write_text(json.dumps([{"slug": "syn-old", "customer_id": "syn-a", "brand_name": "Old", "brand_color": "", "enabled": True,
                                                                   "allow_ticket_submit": True, "password_hash": ""}]), encoding="utf-8")
        self.assertNotIn("SYN-", json.dumps(self.portal("", "syn-old")[1]))

    def test_a_portal_does_not_change_hands_with_its_old_password(self) -> None:
        self.save()
        self.assertEqual(self.call("POST", V + "portals/save", {"slug": "syn-a", "customer_id": "syn-b"})[0], 400)
        self.assertNotIn("SYN-B1", json.dumps(self.portal()[1]))
        self.assertEqual(self.save(customer_id="syn-b", password="syn-pass-2")[0], 200)

    def test_text_is_not_a_yes(self) -> None:
        self.assertEqual(self.save(enabled="false")[1]["portal"]["enabled"], False)

    def test_a_limited_role_sees_its_own_portals(self) -> None:
        import lannoc_rmm_agent as rmm
        rmm.save_user_group(self.d, {"id": "ugrp_syn_portal_a", "name": "Synthetic A", "customer_ids": ["syn-a"], "permissions": {"rmm_view": True}})
        self.save()
        self.save(slug="syn-b", customer_id="syn-b", brand_name="Synthetic B")
        raw = self.raw("GET", V + "portals", headers={"X-LanMap-Rmm-Group": "ugrp_syn_portal_a"})[1]
        self.assertEqual([p["slug"] for p in json.loads(raw)["portals"]], ["syn-a"])


if __name__ == "__main__":
    unittest.main()
