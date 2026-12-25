"""The runbook wiki (/api/v60/wiki) with made-up articles."""
from __future__ import annotations

import json
import unittest

from live_server import LiveServerCase

V = "/api/v60/wiki"
TECH_A = "ugrp_syn_wiki_a"


class RunbookWikiTests(LiveServerCase):
    def setUp(self) -> None:
        import lannoc_rmm_agent as rmm
        (self.d / "runbook_wiki.json").unlink(missing_ok=True)
        rmm.save_user_group(self.d, {"id": TECH_A, "name": "Synthetic A", "customer_ids": ["syn-a"], "permissions": {"rmm_view": True}})

    def save(self, **f: object) -> dict:
        st, res = self.call("POST", V + "/save", {"title": "Synthetic runbook", "body_md": "Step 1", **f})
        self.assertEqual(st, 200, res)
        return res["article"]

    def test_save_find_and_delete(self) -> None:
        a = self.save(tags="backup, nas", customer_id="syn-a", device_id="nas")
        self.save(title="Other")
        self.assertEqual(a["tags"], ["backup", "nas"])
        for qs, n in (("", 2), ("?q=STEP", 2), ("?q=nas", 1), ("?customer_id=syn-a", 1), ("?device_id=nas", 1), ("?q=missing", 0)):
            self.assertEqual(len(self.call("GET", V + qs)[1]["articles"]), n, qs)
        self.assertEqual(self.call("POST", V + "/delete", {"id": a["id"]})[0], 200)
        self.assertEqual([x["title"] for x in self.call("GET", V)[1]["articles"]], ["Other"])
        st, res = self.call("POST", V + "/save", {"title": ""})
        self.assertEqual((st, bool(res.get("error_key"))), (400, True))

    def test_the_secret_is_masked_and_survives_an_edit(self) -> None:
        a = self.save(secret_snippet="syn-secret", customer_id="syn-a", tags="x")
        self.assertNotIn("syn-secret", json.dumps([a, self.call("GET", V)[1]]))
        disk_raw = (self.d / "runbook_wiki.json").read_text(encoding="utf-8")
        self.assertNotIn("syn-secret", disk_raw)
        self.assertIn("enc:v1:", disk_raw)
        b = self.save(id=a["id"], body_md="Step 2")
        self.assertEqual((b["has_secret_snippet"], b["customer_id"], b["tags"], b["body_md"]), (True, "syn-a", ["x"], "Step 2"))
        # Reveal requires Step-Up token
        st_no, res_no = self.call("POST", V + "/reveal", {"id": a["id"]})
        self.assertEqual((st_no, res_no.get("step_up_required")), (403, True), res_no)
        st_tok, tok_res = self.call("POST", "/api/v56/rmm-agent/step-up", {"pin": "live-test-pin-1"})
        self.assertEqual(st_tok, 200, tok_res)
        st_ok, rev = self.call("POST", V + "/reveal", {"id": a["id"], "step_up_token": tok_res["step_up_token"]})
        self.assertEqual((st_ok, rev.get("secret_snippet")), (200, "syn-secret"), rev)
        # Another customer's runbook secret cannot be revealed by a scoped role
        theirs = self.save(title="Other Cust", customer_id="syn-b", secret_snippet="other-secret")
        self.assertEqual(self.as_tech("/reveal", {"id": theirs["id"], "step_up_token": tok_res["step_up_token"]}), 403)
        self.assertFalse(self.save(id=a["id"], secret_snippet="")["has_secret_snippet"])

    def test_it_names_who_wrote_it(self) -> None:
        self.assertEqual(self.save()["updated_by"], "Admin PIN")

    def test_a_role_does_not_read_another_customers_runbooks(self) -> None:
        for c in ("syn-a", "syn-b", ""):
            self.save(title=f"For {c or 'everyone'}", customer_id=c)
        raw = self.raw("GET", V, headers={"X-LanMap-Rmm-Group": TECH_A})[1]
        self.assertEqual({a["title"] for a in json.loads(raw)["articles"]}, {"For syn-a", "For everyone"})

    def as_tech(self, path: str, body: dict) -> int:
        return self.raw("POST", V + path, body, headers={"X-LanMap-Rmm-Group": TECH_A})[0]

    def test_a_role_does_not_change_another_customers_runbooks(self) -> None:
        mine, theirs, shared = (self.save(title="T", customer_id=c)["id"] for c in ("syn-a", "syn-b", ""))
        for aid, want in ((theirs, 403), (shared, 403), (mine, 200)):
            self.assertEqual(self.as_tech("/save", {"id": aid, "title": "Changed"}), want)
            self.assertEqual(self.as_tech("/delete", {"id": aid}), want)
        self.assertEqual(self.as_tech("/save", {"title": "New", "customer_id": "syn-b"}), 403)
        self.assertEqual([a["title"] for a in self.call("GET", V)[1]["articles"]], ["T", "T"])

    def test_what_is_gone_is_said(self) -> None:
        for path, body in (("/delete", {"id": "kb_missing"}), ("/save", {"id": "kb_missing", "title": "T"})):
            st, res = self.call("POST", V + path, body)
            self.assertEqual((st, res.get("error_key")), (400, "epErrGone"), res)

    def test_an_edit_keeps_the_place_in_the_list(self) -> None:
        a = self.save(title="First")
        self.save(title="Second")
        self.save(id=a["id"], title="First again")
        self.assertEqual([x["title"] for x in self.call("GET", V)[1]["articles"]], ["Second", "First again"])


if __name__ == "__main__":
    unittest.main()
