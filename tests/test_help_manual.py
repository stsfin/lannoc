"""The "?" help links to the manual: every topic has a page, and the list of pages is that of the manual's index."""
from __future__ import annotations

import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MANUAL = ROOT / "docs" / "manual"


def read(rel: str) -> str:
    return (ROOT / rel).read_text(encoding="utf-8")


def topics() -> set[str]:
    """Every help topic of the page, as "map" or "set:security"."""
    code = read("modules/core/z9-help.js")
    general, settings = code.split("const HELP_TOPICS = {")[1].split("const SETTINGS_TOPICS = {")
    rows = lambda text: re.findall(r'(?m)^    (\w+): \["', text.split("\n  };")[0])
    out = set(rows(general)) | {f"set:{k}" for k in rows(settings)}
    for path in (ROOT / "modules").rglob("*.js"):
        out |= set(re.findall(r'\bregisterTopic\("(\w+)"', path.read_text(encoding="utf-8")))
    return out


class HelpManualTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        pages, used = read("modules/core/z9-help-manual.js").split("const FOR = {")
        cls.pages = dict(re.findall(r'(?m)^    "([\w-]+)": "(.+)",$', pages))
        cls.used = {topic: slugs.split() for topic, slugs in re.findall(r'(?m)^    "([\w:]+)": "([^"]+)",$', used)}

    def test_every_topic_has_a_page(self) -> None:
        found = topics()
        self.assertGreater(len(found), 70)
        self.assertEqual(sorted(found - set(self.used)), [], "Topics without a page of the manual: add them to FOR in modules/core/z9-help-manual.js")
        self.assertEqual(sorted(set(self.used) - found), [], "Pages for topics that do not exist")

    def test_the_pages_are_those_of_the_manual(self) -> None:
        index = {slug: title.replace("`", "") for title, slug in re.findall(r"(?m)^\| \[(.+?)\]\(([\w-]+)\.md\)", read("docs/manual/README.md"))}
        self.assertEqual(self.pages, index, "PAGES in modules/core/z9-help-manual.js is not the index of docs/manual/README.md")
        self.assertEqual(sorted(set(self.pages) - {p.stem for p in MANUAL.glob("*.md")}), [])
        self.assertEqual({s for slugs in self.used.values() for s in slugs} - set(self.pages), set())

    def test_every_topic_that_is_looked_for_exists(self) -> None:
        """What detectActiveContext() answers has a guide. A wrong name would show the one of the map."""
        body = read("modules/core/z9-help.js").split("function detectActiveContext()")[1].split("function getContextHelp")[0]
        named = set(re.findall(r'return "(\w+)"', body)) | set(re.findall(r'\? "(\w+)" : "\w+"', body)) | set(re.findall(r'\|\| "(\w+)"', body))
        for table in re.findall(r"return \{([^{}]+)\}\[", body):
            named |= set(re.findall(r': "(\w+)"', table))
        self.assertGreater(len(named), 50)
        self.assertEqual(sorted(named - topics()), [])


if __name__ == "__main__":
    unittest.main()
