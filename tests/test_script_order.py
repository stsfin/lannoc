"""A script that takes an object of another one while it loads (const X = window.Z9Something) needs that one to be loaded before it.
Otherwise X stays undefined for good, and nothing says so until somebody presses a button."""
from __future__ import annotations

import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TAKES = re.compile(r"window\.(Z9\w+)\b(?!\s*(?:=[^=]|\?\.|&&|\|\|))")


def _statements(text: str) -> list[str]:
    """The const and let statements that run while the file loads: two spaces deep, inside the function around the file."""
    return [m[0] for m in re.finditer(r"(?ms)^(?:  )?(?:const|let) [^;]*?;", text) if "=>" not in m[0] and "function" not in m[0]]


def too_early(page: str) -> list[str]:
    html = (ROOT / page).read_text(encoding="utf-8")
    # Those with data-feature are loaded later, when a part of the page is opened.
    scripts = [m[2] for m in re.finditer(r'<script([^>]*?)\bsrc="([^"?]+)[^"]*"([^>]*)>', html) if "data-feature" not in m[1] + m[3] and (ROOT / m[2]).is_file()]
    texts = [(s, (ROOT / s).read_text(encoding="utf-8")) for s in scripts]
    made: dict[str, int] = {}
    for i, (_, text) in enumerate(texts):
        for m in re.finditer(r"window\.(Z9\w+)\s*=[^=]", text):
            made.setdefault(m[1], i)
    return [f"{s} takes {name} before {texts[made[name]][0]} makes it"
            for i, (s, text) in enumerate(texts) for st in _statements(text) for name in TAKES.findall(st) if made.get(name, -1) > i]


class ScriptOrderTests(unittest.TestCase):
    def test_nothing_is_taken_before_it_is_there(self) -> None:
        for page in ("network-map.html", "mobile.html", "setup.html"):
            with self.subTest(page):
                self.assertEqual(too_early(page), [])


if __name__ == "__main__":
    unittest.main()
