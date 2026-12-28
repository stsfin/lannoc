"""The start of the page stays small: see page_load.py."""
import _paths  # noqa: F401
import re
import unittest

import page_load as pl


class PageLoadTests(unittest.TestCase):
    def test_the_start_does_not_grow(self) -> None:
        names = pl.start_files()
        self.assertGreater(len(names), 20, "the tags of the page are not found any more")
        got = {"files": len(names), "KB, compressed": round(sum(s[1] for s in pl.sizes(names).values()) / 1024)}
        for what, limit in pl.LIMIT.items():
            self.assertLessEqual(got[what], limit, f"The start of the page has more {what} than agreed. See tests/page_load.py")

    def test_every_script_is_in_one_place(self) -> None:
        """In the start or with a feature that loads late, and only once. The rest belongs to another page."""
        tags = re.findall(r'<script src="([^"]+)"', (pl.ROOT / pl.PAGE).read_text(encoding="utf-8"))
        self.assertEqual(sorted(tags), sorted(set(tags)))
        page = pl.start_files() + sorted(set(sum(pl.late_files().values(), [])))
        self.assertEqual(sorted(page), sorted(set(page)))
        others = "".join(p.read_text(encoding="utf-8") for p in [pl.ROOT / "mobile.html", pl.ROOT / "setup.html", *(pl.ROOT / "modules").glob("*/*.py")])
        scripts = [p.relative_to(pl.ROOT).as_posix() for p in (pl.ROOT / "modules").glob("*/z9-*.js")]
        self.assertGreater(len(scripts), 400)
        self.assertEqual([s for s in scripts if s not in page and s not in others], [], "no page loads these scripts")
        self.assertEqual([s for s in page if not (pl.ROOT / s).is_file()], [])

    def test_every_late_feature_is_opened_by_something(self) -> None:
        late = pl.late_files()
        html = (pl.ROOT / pl.PAGE).read_text(encoding="utf-8")
        self.assertEqual(len(re.findall(r"<script[^>]+data-feature=", html)), len(set(sum(late.values(), []))), "a tag of a late script is written in another way")
        code = "".join((pl.ROOT / n).read_text(encoding="utf-8") for n in [*pl.start_files(), *set(sum(late.values(), []))])
        loader = (pl.ROOT / "modules/core/z9-feature-loader.js").read_text(encoding="utf-8")
        cards = (pl.ROOT / "modules/core/z9-settings-cards.js").read_text(encoding="utf-8")
        sections = re.findall(r'"(\w+)"', re.search(r"const SECTIONS = \[(.+?)\]", cards)[1])
        opened = set(re.findall(r'\bfeature: "(\w+)"', loader)) | set(pl.ASKS.findall(code)) | {f"set_{s}" for s in sections}
        self.assertEqual(opened, set(late))

    def test_late_styles_wait_for_a_feature_that_exists(self) -> None:
        styles = pl.late_styles()
        html = (pl.ROOT / pl.PAGE).read_text(encoding="utf-8")
        self.assertGreater(len(styles), 5)
        self.assertEqual(len(re.findall(r"<link[^>]+(?:disabled|data-feature)", html)), len(styles), "a tag of a late style is written in another way")
        self.assertEqual(set(sum(styles.values(), [])) - set(pl.late_files()), set())
        self.assertEqual(set(styles) & set(pl.start_files()), set())

    def test_no_script_needs_one_that_may_not_be_loaded(self) -> None:
        """What a late script makes is there after LanMapFeatures.load(). A script that uses it without is broken until somebody opens the feature."""
        self.assertEqual(pl.missing_names(), [])

    def test_a_late_script_does_not_wait_for_the_page(self) -> None:
        """The page is ready long before: a script that waits for that would never start."""
        for name in sum(pl.late_files().values(), []):
            text = (pl.ROOT / name).read_text(encoding="utf-8")
            if "DOMContentLoaded" in text or "lanmap:ready" in text:
                self.assertIn("document.readyState", text, name)

    def test_who_needs_whom(self) -> None:
        made, uses = pl.shared_names({
            "a.js": "window.LanMapOne = {}; window.two ||= 1;",
            "b.js": "const { x } = window.LanMapOne; if (window.two === 2) window?.two;",
            "c.js": "LanMapOne.run(); // window.two\n",
            "d.js": "// window.LanMapOne\n/* window.LanMapOne */\nwindow.two('/api/*');",
        })
        self.assertEqual(made, {"LanMapOne": {"a.js"}, "two": {"a.js"}})
        self.assertEqual(uses, {"a.js": set(), "b.js": {"LanMapOne", "two"}, "c.js": {"LanMapOne", "two"}, "d.js": {"two"}})


if __name__ == "__main__":
    unittest.main()
