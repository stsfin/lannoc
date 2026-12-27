"""The start of the page stays small: see page_load.py."""
import _paths  # noqa: F401
import unittest

import page_load as pl


class PageLoadTests(unittest.TestCase):
    def test_the_start_does_not_grow(self) -> None:
        names = pl.start_files()
        self.assertGreater(len(names), 20, "the tags of the page are not found any more")
        got = {"files": len(names), "KB, compressed": round(sum(s[1] for s in pl.sizes(names).values()) / 1024)}
        for what, limit in pl.LIMIT.items():
            self.assertLessEqual(got[what], limit, f"The start of the page has more {what} than agreed. See tests/page_load.py")

    def test_no_file_is_loaded_twice(self) -> None:
        names = pl.start_files()
        self.assertEqual(sorted(names), sorted(set(names)))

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
