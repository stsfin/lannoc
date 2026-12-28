"""The first page of the manual lists every page once, and links between the pages lead somewhere."""
import re
import unittest
from collections import Counter
from pathlib import Path

MANUAL = Path(__file__).resolve().parents[1] / "docs" / "manual"


class ManualIndexTests(unittest.TestCase):
    def test_every_page_is_in_one_category(self):
        rows = Counter(re.findall(r"^\| \[[^\]]+\]\(([\w-]+)\.md\)", (MANUAL / "README.md").read_text(encoding="utf-8"), re.M))
        self.assertEqual(set(rows), {p.stem for p in MANUAL.glob("*.md")} - {"README"})
        self.assertEqual([p for p, n in rows.items() if n > 1], [])

    def test_links_between_pages_exist(self):
        gone = [f"{p.name}: {link}" for p in MANUAL.glob("*.md")
                for link in re.findall(r"\]\(([\w./-]+\.md)(?:#[\w-]+)?\)", p.read_text(encoding="utf-8")) if not (MANUAL / link).is_file()]
        self.assertEqual(gone, [])


if __name__ == "__main__":
    unittest.main()
