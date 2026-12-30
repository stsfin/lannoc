"""Which of the 41 languages a browser gets, and that every list of them is the same."""
import json
import re
import unittest
from pathlib import Path

import _paths  # noqa: F401
from z9_page_text import html_lang, lang_from_tag, load_ui_pack, pick_lang

ROOT = Path(__file__).resolve().parents[1]
PACKS = {p.stem.removeprefix("z9-i18n-") for p in (ROOT / "lang").glob("z9-i18n-*.js")}


def read(path: str) -> str:
    return (ROOT / path).read_text(encoding="utf-8")


class LanguageTests(unittest.TestCase):
    def test_the_language_of_a_browser(self) -> None:
        for tag, code in {"pt-BR": "pt-br", "pt": "pt", "pt-PT": "pt", "zh": "zh-cn", "zh-Hans-HK": "zh-cn", "zh-SG": "zh-cn", "zh-TW": "zh-tw", "zh-Hant": "zh-tw", "zh_HK": "zh-tw",
                          "tl": "fil", "fil-PH": "fil", "in": "id", "no": "nb", "nn-NO": "nb", "de-AT": "de", "ar-EG": "ar", "sr-Latn-RS": "sr", "he": "", "": "", "../x": ""}.items():
            self.assertEqual(lang_from_tag(tag), code, tag)
        self.assertEqual(pick_lang("he-IL,zh-HK;q=0.9,en;q=0.8"), "zh-tw")
        self.assertEqual(pick_lang(""), "en")

    def test_right_to_left(self) -> None:
        self.assertEqual([html_lang(c) for c in ("ur", "ar", "fi")], ['lang="ur" dir="rtl"', 'lang="ar" dir="rtl"', 'lang="fi"'])

    def test_the_lists_are_the_same(self) -> None:
        self.assertEqual(len(PACKS), 41)
        js = read("modules/core/z9-i18n.js")
        self.assertEqual(set(json.loads(re.search(r"AVAILABLE_LANGS = (\[.*?\])", js, re.S)[1].replace(",]", "]"))), PACKS)
        self.assertEqual(set(re.findall(r"\| `([a-z-]+)` \|", read("docs/manual/languages.md"))), PACKS)
        app = {t.lower() for t in re.findall(r'android:name="([^"]+)"', read("android-app/app/src/main/res/xml/locales_config.xml"))}
        self.assertEqual({lang_from_tag(t) for t in app}, PACKS)
        self.assertEqual(len(app), 41)

    def test_every_pack_is_read_by_the_server(self) -> None:
        en = load_ui_pack("en")
        for code in PACKS:
            self.assertGreater(len(load_ui_pack(code)), len(en) * 0.95, code)


if __name__ == "__main__":
    unittest.main()
