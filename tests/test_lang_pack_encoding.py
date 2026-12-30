"""No language pack is saved double-encoded (UTF-8 read as Windows-1252 and saved again), as the Italian pack was from
v5.15.0 to v5.24.0: "Ã¨" for "è", "â€º" for "›", "ðŸ“¡" for an icon."""
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
# Lead bytes of a double-encoded character. "Ã" followed by a letter is real Portuguese (NÃO, ANFITRIÃO), so only
# "Ã" + a character that cannot follow it in a real word counts.
MOJIBAKE = re.compile("â€|ðŸ|Â[°±²³´µ·º»¼½¾\u00a0]|Ã[\u0080-\u00bf¨©¶§¹²³]|â[†–—˜™š›œžŸ][\u0080-\u00ff]?")


class LangPackEncodingTests(unittest.TestCase):
    def test_no_pack_is_double_encoded(self):
        packs = sorted((ROOT / "lang").glob("z9-i18n-*.js"))
        self.assertEqual(len(packs), 41)
        for f in packs:
            bad = [(n, line.strip()[:80]) for n, line in enumerate(f.read_text(encoding="utf-8").split("\n"), 1) if MOJIBAKE.search(line)]
            self.assertEqual(bad[:5], [], f.name)

    def test_only_the_cyrillic_packs_use_cyrillic(self):
        """The Serbian pack is in Latin letters; new texts were added to it in Cyrillic up to v5.26.2."""
        for f in sorted((ROOT / "lang").glob("z9-i18n-*.js")):
            if f.stem.removeprefix("z9-i18n-") in ("bg", "uk"):
                continue
            bad = [(n, line.strip()[:80]) for n, line in enumerate(f.read_text(encoding="utf-8").split("\n"), 1) if re.search("[\u0400-\u04ff]", line)]
            self.assertEqual(bad[:5], [], f.name)


if __name__ == "__main__":
    unittest.main()
