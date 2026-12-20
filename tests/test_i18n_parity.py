"""Unified 31-language i18n parity validator (zero external dependencies, runs on Windows & Linux)."""
from __future__ import annotations

import _paths  # noqa: F401
import pathlib
import re
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
_KEY_RE = re.compile(r'^\s*(?:"([A-Za-z0-9_.-]+)"|([A-Za-z_][A-Za-z0-9_]*))\s*:', re.MULTILINE)


def _extract_brace_at(text: str, open_idx: int) -> str:
    i = open_idx
    depth = 0
    in_str = ""
    esc = False
    start = i + 1
    while i < len(text):
        ch = text[i]
        if in_str:
            if esc:
                esc = False
            elif ch == "\\":
                esc = True
            elif ch == in_str:
                in_str = ""
        else:
            if ch in ('"', "'", "`"):
                in_str = ch
            elif ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
                if depth == 0:
                    return text[start:i]
        i += 1
    return ""


def _extract_section_keys(text: str, section: str) -> set[str]:
    keys: set[str] = set()
    for pat in (rf"\b{section}\s*:\s*\{{", rf"Object\.assign\([^,\n]*\.{section}(?:\)\s*\|\|\s*\{{\}})?\s*,\s*\{{"):
        for m in re.finditer(pat, text):
            for a, b in _KEY_RE.findall(_extract_brace_at(text, m.end() - 1)):
                keys.add(a or b)
    return keys


class I18nParityTests(unittest.TestCase):
    def test_all_31_packs_have_zero_missing_ui_and_id_keys(self) -> None:
        packs = sorted((ROOT / "lang").glob("lannoc-i18n-*.js"))
        self.assertEqual(len(packs), 31, f"Expected 31 language packs, found {len(packs)}")
        en_txt = (ROOT / "lang" / "lannoc-i18n-en.js").read_text(encoding="utf-8")
        en_ui = _extract_section_keys(en_txt, "ui")
        en_ids = _extract_section_keys(en_txt, "ids")
        self.assertGreater(len(en_ui), 1500)
        for p in packs:
            if p.name == "lannoc-i18n-en.js":
                continue
            txt = p.read_text(encoding="utf-8")
            miss_ui = en_ui - _extract_section_keys(txt, "ui")
            miss_ids = en_ids - _extract_section_keys(txt, "ids")
            self.assertFalse(miss_ui, f"{p.name} missing ui keys: {sorted(miss_ui)[:10]}")
            self.assertFalse(miss_ids, f"{p.name} missing ids keys: {sorted(miss_ids)[:10]}")


if __name__ == "__main__":
    unittest.main()
