"""Knowledge Base: categories, the internal and the public repository, drafts, pictures, customer portal isolation, and ticket links."""
from __future__ import annotations

import _paths  # noqa: F401
import base64
import json
import re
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

    def test_categories_repositories_and_filters(self) -> None:
        a = self.save_kb(title="VPN Setup", category="Network", repo="public", customer_id="syn-a", tags="vpn, ios")
        b = self.save_kb(title="Switch Reset", category="Hardware", repo="internal")
        c = self.save_kb(title="Draft SOP", category="Network", repo="public", draft=True)
        self.assertEqual((a["category"], a["repo"], a["draft"]), ("Network", "public", False))
        self.assertEqual((b["category"], b["repo"], b["draft"]), ("Hardware", "internal", False))
        self.assertEqual((c["category"], c["repo"], c["draft"]), ("Network", "public", True))

        st, full = self.call("GET", V)
        self.assertEqual(st, 200)
        self.assertEqual(full["categories"], ["Hardware", "Network"])
        self.assertEqual(len(self.call("GET", V + "?category=network")[1]["articles"]), 2)
        self.assertEqual([x["id"] for x in self.call("GET", V + "?repo=public")[1]["articles"]], [c["id"], a["id"]])
        self.assertEqual([x["id"] for x in self.call("GET", V + "?repo=internal")[1]["articles"]], [b["id"]])
        self.assertEqual(len(self.call("GET", V + "?q=hardware")[1]["articles"]), 1)

        # Partial edit preserves category and repository
        updated = self.save_kb(id=a["id"], title="VPN Setup v2")
        self.assertEqual((updated["category"], updated["repo"]), ("Network", "public"))

    def test_moving_between_the_repositories(self) -> None:
        import z9_runbook_wiki as wiki
        read = lambda: [x["title"] for x in wiki.list_customer_kb(self.d, "syn-a")]
        a = self.save_kb(title="Guide", secret_snippet="syn-pass", customer_id="syn-a")
        self.assertEqual((a["repo"], read()), ("internal", []))  # internal unless somebody says otherwise
        for repo, seen in (("public", ["Guide"]), ("internal", []), ("PUBLIC ", []), ("public", ["Guide"])):
            moved = self.save_kb(id=a["id"], title="Guide", body_md="Step 1", repo=repo)
            self.assertEqual((moved["has_secret_snippet"], moved["customer_id"], read()), (True, "syn-a", seen))
        self.assertEqual(wiki.reveal_runbook_secret(self.d, a["id"])["secret_snippet"], "syn-pass")
        self.save_kb(id=a["id"], title="Guide", draft=True)
        self.assertEqual(read(), [])
        self.assertEqual(wiki.list_customer_kb(self.d, "syn-b"), [])

    def test_the_text_is_formatted_and_harmless(self) -> None:
        from z9_article_format import to_html
        for text, want in (
            ("# Title\n\n1. Open **Wi-Fi**\n2. Choose *Guest*\n\n- a", '<h3>Title</h3><ol><li>Open <b>Wi-Fi</b></li><li>Choose <i>Guest</i></li></ol><ul><li>a</li></ul>'),
            ("1. a\n- b\n2. c", '<ol><li>a</li></ol><ul><li>b</li></ul><ol start="2"><li>c</li></ol>'),
            ("one\ntwo\n\n> said", "<p>one<br>two</p><blockquote>said</blockquote>"),
            ("```sh\n<b> **x**\n```", "<pre>&lt;b&gt; **x**</pre>"),
            ("`**x**` 2 * 3 * 4 snake_case_name", "<p><code>**x**</code> 2 * 3 * 4 snake_case_name</p>"),
            ("[z9](https://z9.example/a?b=1&c=2)", '<p><a href="https://z9.example/a?b=1&amp;c=2" target="_blank" rel="noopener noreferrer">z9</a></p>'),
            ("<script>alert(1)</script>", "<p>&lt;script&gt;alert(1)&lt;/script&gt;</p>"),
            ("[x](javascript:alert(1))", "<p>[x](javascript:alert(1))</p>"),
            ('**<img src=x onerror="a">**', "<p><b>&lt;img src=x onerror=&quot;a&quot;&gt;</b></p>"),
            ("1. a\n   - b\n     more\n   - c\n2. d", "<ol><li>a<ul><li>b<br>more</li><li>c</li></ul></li><li>d</li></ol>"),
            ("| A | B |\n|---|:-:|\n| **1** | x\\|y |\n| 2 |\n\nend", "<table><thead><tr><th>A</th><th>B</th></tr></thead><tbody><tr><td><b>1</b></td><td>x|y</td></tr><tr><td>2</td><td></td></tr></tbody></table><p>end</p>"),
            ("__a__ _b_ ~~c~~ \\\\server\\_x", "<p><b>a</b> <i>b</i> <s>c</s> \\\\server\\_x</p>"),
            ("- [ ] a\n- [x] b", "<ul><li>☐ a</li><li>☑ b</li></ul>"),
            ("\x000\x00 `a`", "<p>0 <code>a</code></p>"),
        ):
            self.assertEqual(to_html(text), want, text)
        import time
        begin = time.monotonic()
        for bad in ("**a ", "__a ", "_a ", "~~a ", "| ", "|-\n", "- a\n  ", "  - a\n", "[", "*a ", "`", "https://", "> ", "# "):
            to_html(bad * (100_000 // len(bad)))
        self.assertLess(time.monotonic() - begin, 20)

    def test_a_markdown_file_becomes_formatted_text(self) -> None:
        md = "---\ntitle: x\ntags:\n  - y\n---\n# Guide\n\nFirst line\ngoes on.  \nNew \\*line\\*<br>here\n\n![Plan](https://z9.example/p.png \"t\")\n\n- a\n  goes on\n\n  more <b>\n"
        st, res = self.call("POST", V + "/markdown", {"text": md})
        self.assertEqual((st, res["html"]), (200, '<h3>Guide</h3><p>First line goes on.<br>New *line*<br>here</p><p><a href="https://z9.example/p.png" target="_blank" '
                                             'rel="noopener noreferrer">Plan</a></p><ul><li>a goes on<br>more &lt;b&gt;</li></ul>'))
        self.assertEqual(self.call("POST", V + "/markdown", {"text": "a" * 100_001})[0], 400)
        saved = self.save_kb(body_html=res["html"])  # nothing of it gets lost when it is saved
        self.assertIn("<h3>Guide</h3><p>First line goes on.<br>New *line*<br>here</p>", saved["body_html"])

    def test_the_text_of_the_editor_with_pictures(self) -> None:
        import z9_runbook_wiki as wiki
        one = lambda: self.call("GET", V)[1]["articles"][0]
        files = lambda: sorted(p.name for p in (self.d / "wiki_images").glob("*"))
        a = self.save_kb(body_html=f'<h3 onclick="x()">Reset</h3><ol><li>Hold <b>Mode</b></li></ol><script>x()</script><img src="data:image/png;base64,{TINY_PNG_B64}" alt="Lamp" onerror="x()">'
                                   '<img src="https://evil.example/x.png"><img data-pic="kbi_00000000000f" alt="not its own"><a href="javascript:x()">y</a>', repo="public", customer_id="syn-a")
        pic = a["images"][0]["id"]
        self.assertEqual(one()["body_html"], f'<h3>Reset</h3><ol><li>Hold <b>Mode</b></li></ol><img src="/api/v60/wiki/image/{a["id"]}/{pic}" data-pic="{pic}" alt="Lamp">y')
        self.assertEqual((one()["images"][0]["in_text"], files()), (True, [f"{pic}.png"]))
        self.assertEqual(one()["body_md"], "Reset\n1. Hold Mode\n[Lamp][not its own]y")  # the search and the AI read this
        self.assertEqual(len(self.call("GET", V + "?q=hold+mode")[1]["articles"]), 1)
        self.assertEqual(self.upload_img(a["id"])[0], 200)  # one below the text
        self.assertEqual(self.call("POST", V + "/save", {"id": a["id"], "title": "Renamed"})[0], 200)  # the text stays
        self.assertEqual([im["in_text"] for im in one()["images"]], [True, False])
        # the customer gets the picture from the portal, with the session of the page
        st, res = self.call("POST", "/api/v60/portals/save", {"slug": "syn-kb", "customer_id": "syn-a", "brand_name": "Synthetic", "password": "portal-password-1", "enabled": True})
        self.assertEqual(st, 200, res)
        st, raw, _ = self.raw("GET", "/portal/syn-kb", headers={"X-Portal-Password": "portal-password-1"})
        page = raw.decode("utf-8")
        found = re.search(rf'<img src="(/portal/syn-kb/kb-image/{a["id"]}/{pic}[^"]*)" loading="lazy" data-pic="{pic}"', page)
        self.assertTrue(found, page[-1500:])
        self.assertEqual(page.count(pic), 2)  # not below the text too
        self.assertEqual(self.raw("GET", found[1])[:2], (200, TINY_PNG))
        # taken out of the text, its file goes too; the one below the text stays
        self.save_kb(id=a["id"], body_html="<div>Short</div>")
        self.assertEqual((len(files()), one()["images"][0]["in_text"], one()["body_html"]), (1, False, "<div>Short</div>"))
        # refused as a whole: too many pictures, or something else than a picture
        img = f'<img src="data:image/png;base64,{TINY_PNG_B64}">'
        for bad in (img * 8, '<img src="data:image/png;base64,AAAA">'):
            self.assertEqual(self.call("POST", V + "/save", {"id": a["id"], "title": "x", "body_html": bad})[0], 400)
        self.assertEqual((len(files()), one()["title"]), (1, "Synthetic KB"))
        # Markdown from a program takes the place of the formatted text
        self.save_kb(id=a["id"], body_md="**b**")
        self.assertEqual(one()["body_html"], "<p><b>b</b></p>")
        long = self.save_kb(title="Long", body_html="<div>word</div>" * 12_000)
        self.assertEqual(wiki.list_runbook_wiki(self.d)["articles"][0]["body_html"].count("word"), 12_000, long["id"])

    def test_a_limited_role_sees_only_its_categories(self) -> None:
        self.save_kb(title="Theirs", category="Secret project", customer_id="syn-b")
        self.save_kb(title="Mine", category="Printers", customer_id="syn-a")
        st, raw, _ = self.raw("GET", V, headers={"X-Z9-Rmm-Group": TECH_A})
        self.assertEqual((st, json.loads(raw)["categories"]), (200, ["Printers"]))

    def test_articles_from_before_the_repositories(self) -> None:
        import z9_runbook_wiki as wiki
        (self.d / "runbook_wiki.json").write_text(json.dumps([{"id": f"kb_{v}", "title": v or "old", **({"visibility": v} if v else {})} for v in ("customer", "internal", "draft", "")]), "utf-8")
        self.assertEqual({x["title"]: (x["repo"], x["draft"]) for x in self.call("GET", V)[1]["articles"]},
                         {"customer": ("public", False), "internal": ("internal", False), "draft": ("internal", True), "old": ("internal", False)})
        self.assertEqual([x["title"] for x in wiki.list_customer_kb(self.d, "syn-a")], ["customer"])
        self.save_kb(id="kb_draft", title="draft", repo="public")  # still a draft
        self.assertEqual([x["title"] for x in wiki.list_customer_kb(self.d, "syn-a")], ["customer"])

    def test_pictures_upload_serve_delete_and_validation(self) -> None:
        art = self.save_kb(title="Printer Guide", category="Printers", repo="internal", customer_id="syn-a")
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
            title="Acme Wi-Fi Guide", category="Wi-Fi", repo="public",
            customer_id="syn-a", body_md="Connect to Acme-Guest.", secret_snippet="TOP-SECRET-PASS-A",
        )
        shared = self.save_kb(title="General VPN FAQ", category="VPN", repo="public", customer_id="", body_md="Install **VPN** client.")
        b_pub = self.save_kb(title="Beta Only Guide", category="Wi-Fi", repo="public", customer_id="syn-b", body_md="Beta secret guide.")
        internal = self.save_kb(title="Internal Router Reset", repo="internal", customer_id="syn-a", body_md="Tech only.")
        draft = self.save_kb(title="Unfinished Draft", repo="public", draft=True, customer_id="syn-a", body_md="Draft text.")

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
        self.assertIn("Install <b>VPN</b> client.", html_txt)
        self.assertNotIn("Beta Only Guide", html_txt)
        self.assertNotIn("Internal Router Reset", html_txt)
        self.assertNotIn("Unfinished Draft", html_txt)
        self.assertNotIn("TOP-SECRET-PASS-A", html_txt)
        self.assertIn(f"/portal/acme-kb/kb-image/{a_pub['id']}/{img_a}", html_txt)

        # A browser signs in with the form only if the page lets it say where the form comes from
        for path, policy in (("/portal/acme-kb", "same-origin"), ("/status/none", "same-origin"), ("/", "no-referrer")):
            self.assertEqual(self.raw("GET", path)[2].get("Referrer-Policy"), policy, path)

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
        art = self.save_kb(title="Fix Printer Spooler", category="Printers", repo="public", customer_id="syn-a")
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
