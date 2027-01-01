"""The sidebar: which deployment profiles show it, that it loads only when it is used, and that every tab has its place and icon in it."""
from __future__ import annotations

import _paths  # noqa: F401
import json
import re
import tempfile
import unittest
from pathlib import Path

import z9_modules as mods
from live_server import LiveServerCase

ROOT = Path(__file__).resolve().parent.parent
PAGE = (ROOT / "network-map.html").read_text(encoding="utf-8")
SIDEBAR = (ROOT / "modules/core/z9-sidebar.js").read_text(encoding="utf-8")


class TestSidebarByProfile(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.d = Path(tmp.name)

    def shown(self, body: dict) -> bool:
        return mods.save_modules_config(self.d, body)["sidebar"]

    def test_a_server_without_a_choice_keeps_the_top_bar(self) -> None:
        cfg = mods.get_modules_config(self.d)
        self.assertEqual((cfg["profile"], cfg["sidebar"]), ("enterprise_msp", False))

    def test_each_profile(self) -> None:
        for profile, want in (("smb_it", True), ("home_lite", False), ("enterprise_msp", True)):
            with self.subTest(profile):
                self.assertIs(self.shown({"profile": profile}), want)

    def test_single_switches_keep_the_menu_of_the_profile(self) -> None:
        for profile, want in (("enterprise_msp", True), ("home_lite", False)):
            with self.subTest(profile):
                self.shown({"profile": profile})
                for on in (False, True, False):
                    self.assertIs(self.shown({"profile": "custom", "modules": {"flows": on}}), want)
                self.assertEqual(mods.get_modules_config(self.d)["profile"], "custom")

    def test_a_file_from_before_the_sidebar(self) -> None:
        path = mods._store_path(self.d)
        for profile, want in (("enterprise_msp", True), ("smb_it", True), ("home_lite", False), ("custom", False)):
            with self.subTest(profile):
                path.write_text(json.dumps({"profile": profile, "modules": {}}), encoding="utf-8")
                self.assertIs(mods.get_modules_config(self.d)["sidebar"], want)
                self.assertIs(self.shown({"modules": {"flows": False}}), want)


class TestSidebarOverHttp(LiveServerCase):
    def test_the_page_is_told(self) -> None:
        self.addCleanup(self.call, "POST", "/api/v56/modules/save", {"profile": "enterprise_msp"})
        for profile, want in (("home_lite", False), ("smb_it", True)):
            self.assertEqual(self.call("POST", "/api/v56/modules/save", {"profile": profile})[0], 200)
            self.assertIs(self.call("GET", "/api/v56/modules")[1]["sidebar"], want)


class TestSidebarInThePage(unittest.TestCase):
    def test_it_loads_only_when_it_is_used(self) -> None:
        files = re.findall(r'<(?:script|link)[^>]*(?:z9-sidebar|z9-ticket-page|z9-kb-page)[^>]*>', PAGE)
        self.assertEqual(len(files), 6, files)
        for tag in files:
            self.assertIn('data-feature="sidebar"', tag)
            self.assertIn("disabled" if tag.startswith("<link") else 'type="text/plain"', tag)

    def test_every_tab_has_a_heading_and_an_icon(self) -> None:
        tabs = set(re.findall(r'id="tab-([\w-]+)"', PAGE))
        self.assertGreater(len(tabs), 8)
        groups = SIDEBAR.split("const GROUPS = [")[1].split("\n  ];")[0]
        placed = [x for ids in re.findall(r"\), \[([^\]]*)\]\]", groups) for x in re.findall(r'"([\w-]+)"', ids)]
        self.assertEqual(len(placed), len(set(placed)), "a tab under two headings")
        self.assertEqual(tabs - set(placed), set())
        icons = dict(re.findall(r'([\w-]+): "(\w+)"', SIDEBAR.split("const ICONS = {")[1].split("};")[0]))
        self.assertEqual(set(placed) - set(icons), set())
        drawn = (ROOT / "modules/core/z9-icons.js").read_text(encoding="utf-8")
        for name in icons.values():
            self.assertRegex(drawn, rf'(?m)^\s*"?{name}"?\s*:', f"no icon {name}")


if __name__ == "__main__":
    unittest.main()
