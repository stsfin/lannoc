"""The offsite backup section of the Topology Backups card is plain HTML that the language switch translates by its
English text (retranslateSettings in lannoc-i18n.js), so every text in it has to be a string of the packs."""
import _paths  # noqa: F401
import re
import unittest
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
# names of products and S3's own field names, the same in every language
SAME_EVERYWHERE = {"WebDAV / Nextcloud", "S3 / MinIO / R2 / Wasabi", "WebDAV URL", "S3 Endpoint URL", "Bucket", "Prefix"}


class SectionTexts(HTMLParser):
    def __init__(self):
        super().__init__()
        self.depth, self.texts = 0, set()

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if a.get("id") == "v78-offsite-backup-wrap":
            self.depth = 1
        elif self.depth and tag == "div":
            self.depth += 1
        if self.depth and re.match(r"[A-Z][a-z]+ [a-z]", a.get("placeholder") or ""):
            self.texts.add(a["placeholder"])

    def handle_endtag(self, tag):
        if self.depth and tag == "div":
            self.depth -= 1

    def handle_data(self, data):
        text = re.sub(r"^[^A-Za-z(]+", "", data.strip())
        if self.depth and text:
            self.texts.add(text)


class OffsiteBackupI18nTests(unittest.TestCase):
    def test_every_text_of_the_section_is_in_the_english_pack(self):
        p = SectionTexts()
        p.feed((ROOT / "network-map.html").read_text(encoding="utf-8"))
        self.assertGreater(len(p.texts), 15, p.texts)
        pack = (ROOT / "lang" / "lannoc-i18n-en.js").read_text(encoding="utf-8")
        values = set(re.findall(r':\s*"((?:[^"\\\\]|\\\\.)*)"', pack))
        self.assertEqual({t for t in p.texts if t not in values} - SAME_EVERYWHERE, set())


if __name__ == "__main__":
    unittest.main()
