"""The styles of the page: one file per area in modules/<area>/z9-*.css (docs/MODULE-LAYOUT.md)."""
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PAGE = (ROOT / "network-map.html").read_text(encoding="utf-8")
STYLES = {p.relative_to(ROOT).as_posix(): p.read_text(encoding="utf-8") for p in (ROOT / "modules").glob("*/*.css")}


class PageStyles(unittest.TestCase):
    def test_the_page_loads_every_file_once(self):
        linked = re.findall(r'<link rel="stylesheet" href="([^"]+)"', PAGE)
        self.assertEqual(sorted(linked), sorted(set(STYLES) - {"modules/core/z9-rtl.css"}))  # z9-i18n.js loads it for Arabic and Urdu
        self.assertNotIn("<style", PAGE)

    def test_themes_come_first_and_print_last(self):
        linked = re.findall(r'<link rel="stylesheet" href="modules/\w+/([^"]+)"', PAGE)
        self.assertEqual((linked[0], linked[1], linked[-1]), ("z9-themes.css", "z9-base.css", "z9-print.css"))

    def test_every_theme_has_every_colour(self):
        themes = re.findall(r'\[data-theme="(\w+)"\]\s*\{([^}]*)\}', STYLES["modules/core/z9-themes.css"])
        names = {name: set(re.findall(r"(--[\w-]+)\s*:", body)) for name, body in themes}
        self.assertEqual(len(names), 8)
        for name, colours in names.items():
            self.assertEqual(colours, names["charcoal"], name)

    def test_no_file_is_too_long_and_the_brackets_match(self):
        for path, text in STYLES.items():
            self.assertLessEqual(text.count("\n"), 600, path)
            bare = re.sub(r"/\*.*?\*/", "", text, flags=re.S)
            self.assertEqual(bare.count("{"), bare.count("}"), path)

    def test_text_uses_the_colours_of_the_theme(self):
        """A colour picked for the dark themes can't be read in Light, Slate and Paper."""
        dark = re.compile(r"(?<![\w-])color:\s*#(34d399|22c55e|4ade80|fbbf24|f59e0b|f87171|ef4444|38bdf8)\b", re.I)
        # always dark, or a page of its own without the themes
        own = re.compile(r"z9-(mobile-|flyby|term|remote-desktop|room-view|warroom|wallboard|status-page\.)")
        files = {**STYLES, **{p.relative_to(ROOT).as_posix(): p.read_text(encoding="utf-8") for p in (ROOT / "modules").glob("*/z9-*.js")}}
        found = [f"{path}: {m[0]}" for path, text in files.items() if not own.search(path) for m in dark.finditer(text)
                 if "background: #" not in text[text.rfind("{", 0, m.start()):m.start()]]  # or a button with a dark back of its own
        self.assertEqual(found, [])

    def test_every_package_takes_the_styles_along(self):
        self.assertIn("COPY modules/", (ROOT / "Dockerfile").read_text(encoding="utf-8"))
        self.assertRegex((ROOT / "packaging/windows/build.ps1").read_text(encoding="utf-8"), r'Extension -in "\.js", "\.css"')
        self.assertEqual(list(ROOT.glob("*.css")), [], "the Linux packages and the Docker image take no style sheet from here")


if __name__ == "__main__":
    unittest.main()
