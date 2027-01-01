"""Knowledge Base: categories, draft/technician/customer visibility, pictures, customer portal isolation, and ticket links."""
from __future__ import annotations

import _paths  # noqa: F401
import base64
import json
import shutil
import unittest

from live_server import LiveServerCase

V = "/api/v60/wiki"
TECH_A = "ugrp_syn_kb_a"
# Valid 1x1 transparent PNG
TINY_PNG = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNkYAAAAAYAAjCB0C8AAAAASUVORK5CYII="
)
TINY_PNG_B64 = base64.b64encode(TINY_PNG).decode("ascii")


class KnowledgeBaseTests(LiveServerCase):
    def setUp(self) -> None:
        import z9_rmm_agent as rmm
        (self.d / "runbook_wiki.json").unlink(missing_ok=True)
        (self.d / "customer_portals.json").unlink(missing_ok=True)
        (self.d / "portal_access.json").unlink(missing_ok=True)
        (self.d / "enterprise_state.json").unlink(missing_ok=True)
        shutil.rmtree(self.d / "wiki_images", ignore_errors=True)
        rmm.save_user_group(self.d, {"id": TECH_A, "name": "Synthetic KB A", "customer_ids": ["syn-a"], "permissions": {"rmm_view": True}})

    def save_kb(self, **f: object) -> dict:
        st, res = self.call("POST", V + "/save", {"title": "Synthetic KB", "body_md": "Step 1", **f})
        self.assertEqual(st, 200, res)
        return res["article"]

    def upload_img(self, aid: str, name: str = "diagram.png", b64: str = TINY_PNG_B64, headers: dict | None = None) -> tuple[int, dict]:
        if headers:
            st, raw, _ = self.raw("POST", V + "/image/upload", {"article_id": aid, "name": name, "data_b64": b64}, headers=headers)
            return st, json.loads(raw)
        return self.call("POST", V + "/image/upload", {"article_id": aid, "name": name, "data_b64": b64})

    def test_categories_visibility_and_filters(self) -> None:
        a = self.save_kb(title="VPN Setup", category="Network", visibility="customer", customer_id="syn-a", tags="vpn, ios")
        b = self.save_kb(title="Switch Reset", category="Hardware", visibility="internal")
        c = self.save_kb(title="Draft SOP", category="Network", visibility="draft")
        self.assertEqual((a["category"], a["visibility"]), ("Network", "customer"))
        self.assertEqual((b["category"], b["visibility"]), ("Hardware", "internal"))
        self.assertEqual((c["category"], c["visibility"]), ("Network", "draft"))

        st, full = self.call("GET", V)
        self.assertEqual(st, 200)
        self.assertEqual(full["categories"], ["Hardware", "Network"])
        self.assertEqual(len(self.call("GET", V + "?category=network")[1]["articles"]), 2)
        self.assertEqual([x["id"] for x in self.call("GET", V + "?visibility=customer")[1]["articles"]], [a["id"]])
        self.assertEqual([x["id"] for x in self.call("GET", V + "?visibility=draft")[1]["articles"]], [c["id"]])
        self.assertEqual(len(self.call("GET", V + "?q=hardware")[1]["articles"]), 1)

        # Partial edit preserves category and visibility
        updated = self.save_kb(id=a["id"], title="VPN Setup v2")
        self.assertEqual((updated["category"], updated["visibility"]), ("Network", "customer"))

    def test_pictures_upload_serve_delete_and_validation(self) -> None:
        art = self.save_kb(title="Printer Guide", category="Printers", visibility="internal", customer_id="syn-a")
        other = self.save_kb(title="Other Cust Guide", customer_id="syn-b")

        # Negative validation paths
        self.assertEqual(self.upload_img(art["id"], b64="")[0], 400)
        self.assertEqual(self.upload_img(art["id"], b64="not-valid-base64!!!")[0], 400)
        self.assertEqual(self.upload_img(art["id"], b64=base64.b64encode(b"plain text, not png").decode())[0], 400)
        # Cross-customer upload refused
        self.assertEqual(self.upload_img(other["id"], headers={"X-Z9-Rmm-Group": TECH_A})[0], 403)

        # Happy path upload (also supports data-URL prefix)
        st, up = self.upload_img(art["id"], name="tray.png", b64=f"data:image/png;base64,{TINY_PNG_B64}")
        self.assertEqual(st, 200, up)
        img = up["image"]
        self.assertEqual(img["mime"], "image/png")
        img_file = self.d / "wiki_images" / f"{img['id']}.png"
        self.assertTrue(img_file.is_file())

        # Serve image to authenticated admin and in-scope tech; refuse out-of-scope tech
        st_get, raw_get, hdrs = self.raw("GET", f"{V}/image/{art['id']}/{img['id']}")
        self.assertEqual(st_get, 200)
        self.assertEqual(raw_get, TINY_PNG)
        self.assertIn("image/png", hdrs.get("Content-Type", ""))

        st_up2, up2 = self.upload_img(other["id"])
        self.assertEqual(st_up2, 200)
        img2_id = up2["image"]["id"]
        st_forbid, _, _ = self.raw("GET", f"{V}/image/{other['id']}/{img2_id}", headers={"X-Z9-Rmm-Group": TECH_A})
        self.assertEqual(st_forbid, 403)

        # Delete image removes file from disk
        st_del, res_del = self.call("POST", V + "/image/delete", {"article_id": art["id"], "image_id": img["id"]})
        self.assertEqual((st_del, res_del["article"]["images"]), (200, []))
        self.assertFalse(img_file.exists())

        # Deleting article cleans up its attached image files
        img2_file = self.d / "wiki_images" / f"{img2_id}.png"
        self.assertTrue(img2_file.is_file())
        self.assertEqual(self.call("POST", V + "/delete", {"id": other["id"]})[0], 200)
        self.assertFalse(img2_file.exists())

    def test_customer_portal_isolation_and_secret_never_leaks(self) -> None:
        # Create portals for syn-a and syn-b
        st_p, _ = self.call("POST", "/api/v60/portals/save", {
            "slug": "acme-kb", "customer_id": "syn-a", "brand_name": "Acme Corp", "password": "portal-password-1", "enabled": True,
        })
        self.assertEqual(st_p, 200)
        st_tok, pt_res = self.call("POST", "/api/v56/portal/tokens/create", {"customer_id": "syn-a", "label": "Acme Contact"})
        self.assertEqual(st_tok, 200, pt_res)
        ptok = pt_res["token"]

        a_pub = self.save_kb(
            title="Acme Wi-Fi Guide", category="Wi-Fi", visibility="customer",
            customer_id="syn-a", body_md="Connect to Acme-Guest.", secret_snippet="TOP-SECRET-PASS-A",
        )
        shared = self.save_kb(title="General VPN FAQ", category="VPN", visibility="customer", customer_id="", body_md="Install VPN client.")
        b_pub = self.save_kb(title="Beta Only Guide", category="Wi-Fi", visibility="customer", customer_id="syn-b", body_md="Beta secret guide.")
        internal = self.save_kb(title="Internal Router Reset", visibility="internal", customer_id="syn-a", body_md="Tech only.")
        draft = self.save_kb(title="Unfinished Draft", visibility="draft", customer_id="syn-a", body_md="Draft text.")

        img_a = self.upload_img(a_pub["id"])[1]["image"]["id"]
        img_b = self.upload_img(b_pub["id"])[1]["image"]["id"]
        img_int = self.upload_img(internal["id"])[1]["image"]["id"]

        # 1. Portal JSON API (/api/v60/portal/acme-kb)
        st_j, raw_j, _ = self.raw("GET", "/api/v60/portal/acme-kb", headers={"X-Portal-Password": "portal-password-1"})
        self.assertEqual(st_j, 200)
        j = json.loads(raw_j)
        titles = {x["title"] for x in j.get("kb_articles", [])}
        self.assertEqual(titles, {"Acme Wi-Fi Guide", "General VPN FAQ"})
        # Secrets must NEVER appear in customer portal JSON
        self.assertNotIn("TOP-SECRET-PASS-A", raw_j.decode("utf-8"))
        for art in j["kb_articles"]:
            self.assertNotIn("secret_snippet", art)
            self.assertNotIn("has_secret_snippet", art)

        # 2. Portal HTML page (/portal/acme-kb)
        st_h, raw_h, _ = self.raw("GET", "/portal/acme-kb", headers={"X-Portal-Password": "portal-password-1"})
        self.assertEqual(st_h, 200)
        html_txt = raw_h.decode("utf-8")
        self.assertIn("Acme Wi-Fi Guide", html_txt)
        self.assertIn("General VPN FAQ", html_txt)
        self.assertNotIn("Beta Only Guide", html_txt)
        self.assertNotIn("Internal Router Reset", html_txt)
        self.assertNotIn("Unfinished Draft", html_txt)
        self.assertNotIn("TOP-SECRET-PASS-A", html_txt)
        self.assertIn(f"/portal/acme-kb/kb-image/{a_pub['id']}/{img_a}", html_txt)

        # 3. Portal token view (/api/v56/portal/view)
        st_v, raw_v, _ = self.raw("GET", "/api/v56/portal/view", headers={"Authorization": f"Bearer {ptok}"})
        self.assertEqual(st_v, 200)
        v = json.loads(raw_v)
        self.assertEqual({x["title"] for x in v.get("kb_articles", [])}, {"Acme Wi-Fi Guide", "General VPN FAQ"})
        self.assertNotIn("TOP-SECRET-PASS-A", raw_v.decode("utf-8"))

        # 4. Portal image access control (HTML route & API route)
        st_unauth, _, _ = self.raw("GET", f"/portal/acme-kb/kb-image/{a_pub['id']}/{img_a}")
        self.assertEqual(st_unauth, 401)
        st_ok, raw_ok, _ = self.raw("GET", f"/portal/acme-kb/kb-image/{a_pub['id']}/{img_a}", headers={"X-Portal-Password": "portal-password-1"})
        self.assertEqual((st_ok, raw_ok), (200, TINY_PNG))
        st_api_ok, raw_api_ok, _ = self.raw("GET", f"/api/v60/portal/acme-kb/kb-image/{a_pub['id']}/{img_a}", headers={"X-Portal-Password": "portal-password-1"})
        self.assertEqual((st_api_ok, raw_api_ok), (200, TINY_PNG))
        # Customer A cannot fetch Customer B's image or an internal article's image
        self.assertEqual(self.raw("GET", f"/portal/acme-kb/kb-image/{b_pub['id']}/{img_b}", headers={"X-Portal-Password": "portal-password-1"})[0], 404)
        self.assertEqual(self.raw("GET", f"/portal/acme-kb/kb-image/{internal['id']}/{img_int}", headers={"X-Portal-Password": "portal-password-1"})[0], 404)

    def test_ticket_kb_article_link_round_trip(self) -> None:
        art = self.save_kb(title="Fix Printer Spooler", category="Printers", visibility="customer", customer_id="syn-a")
        st_c, created = self.call("POST", "/api/v57/tickets/create", {"title": "Printer offline", "customer_id": "syn-a"})
        self.assertEqual(st_c, 200, created)
        tid = created["ticket"]["id"]

        # Link article to ticket
        st_u, upd = self.call("POST", "/api/v57/tickets/update", {"id": tid, "kb_article_id": art["id"], "status": "resolved"})
        self.assertEqual(st_u, 200, upd)
        self.assertEqual(upd["ticket"]["kb_article_id"], art["id"])

        # List tickets resolves live article title
        tkts = self.call("GET", "/api/v57/tickets")[1]["tickets"]
        t = next(x for x in tkts if x["id"] == tid)
        self.assertEqual((t["kb_article_id"], t["kb_article_title"]), (art["id"], "Fix Printer Spooler"))

        # Renaming the KB article updates the resolved title on the ticket
        self.save_kb(id=art["id"], title="Fix Windows Print Spooler")
        tkts2 = self.call("GET", "/api/v57/tickets")[1]["tickets"]
        t2 = next(x for x in tkts2 if x["id"] == tid)
        self.assertEqual(t2["kb_article_title"], "Fix Windows Print Spooler")

        # The title of another customer's article does not show
        other = self.call("POST", "/api/v60/wiki/save", {"title": "Synthetic secret plan", "customer_id": "cust_other"})[1]["article"]
        self.call("POST", "/api/v57/tickets/update", {"id": tid, "kb_article_id": other["id"]})
        t4 = next(x for x in self.call("GET", "/api/v57/tickets")[1]["tickets"] if x["id"] == tid)
        self.assertEqual(t4["kb_article_title"], "")

        # Unlinking clears kb_article_id and kb_article_title
        self.assertEqual(self.call("POST", "/api/v57/tickets/update", {"id": tid, "kb_article_id": ""})[0], 200)
        tkts3 = self.call("GET", "/api/v57/tickets")[1]["tickets"]
        t3 = next(x for x in tkts3 if x["id"] == tid)
        self.assertEqual((t3["kb_article_id"], t3["kb_article_title"]), ("", ""))


class BackupTests(unittest.TestCase):
    def test_the_offsite_backup_has_the_pictures_of_articles(self) -> None:
        import tempfile
        from pathlib import Path
        from z9_backup_offsite import build_snapshot_archive, open_snapshot_archive
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "wiki_images").mkdir()
            (Path(tmp) / "wiki_images" / "kbi_00000001.png").write_bytes(b"synthetic")
            bundle = open_snapshot_archive(build_snapshot_archive(Path(tmp), {"nodes": [], "links": []})[1], "")
        self.assertEqual(bundle["wiki_images"], {"kbi_00000001.png": "c3ludGhldGlj"})


if __name__ == "__main__":
    unittest.main()
