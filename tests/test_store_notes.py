"""The text "What's new" of the Microsoft Store, from synthetic release notes and a synthetic draft."""
from __future__ import annotations

import contextlib
import importlib.util
import io
import json
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("store_notes", ROOT / "packaging" / "windows" / "msix" / "store_notes.py")
notes = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(notes)

SAMPLE = """Title: Z9 Control Center v9.9.9 — Synthetic

One **bold** line.

## Before You Update
- **Secret**: not for the Store.

## Tickets
- **By email**: press *Reply*. Works with [IMAP](https://x.example). [How to set it up](https://x.example/a).
Not a bullet.

## How It Was Tested
- Left out.
"""


class StoreNotesTests(unittest.TestCase):
    def test_plain_text(self) -> None:
        self.assertEqual(notes.store_text(SAMPLE, "v9.9.9"), "Z9 Control Center v9.9.9 — Synthetic\nOne bold line.\n\nTickets\n- By email: press Reply. Works with IMAP.\n\n"
                         "All changes: https://github.com/stsfin/lannoc/releases/tag/v9.9.9")
        self.assertTrue(notes.store_text("", "v9.9.9").startswith("Z9 Control Center v9.9.9\n"))

    def test_it_fits_and_ends_with_the_address(self) -> None:
        long = SAMPLE + "".join(f"\n## Part {i}\n" + f"- {'word ' * 30}\n" * 3 for i in range(9))
        for text in (notes.store_text(long, "v9.9.9"), *(notes.store_text(p.read_text("utf-8"), p.stem) for p in (ROOT / "release-notes").glob("v6.*.md"))):
            rows = text.split("\n")
            self.assertLessEqual(len(text), notes.MOST)
            self.assertTrue(rows[-1].startswith("All changes: https://"))
            self.assertFalse(rows[-3].startswith("Part "), "a headline with nothing below it")
            self.assertNotRegex(text, r"\*\*|\]\(")

    def test_every_language_of_a_draft(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            old, new = Path(tmp) / "old.json", Path(tmp) / "new.json"
            draft = {"Id": "1", "Pricing": {"PriceId": "Free"}, "Listings": {"en-us": {"BaseListing": {"Title": "Z9", "ReleaseNotes": "Initial"}}, "fi-fi": {"BaseListing": {"Title": "Z9"}}}}
            old.write_text(json.dumps(draft), "utf-8-sig")
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(notes.main(["v6.1.0", str(old), str(new)]), 0)
                got = json.loads(new.read_text("utf-8"))
                texts = {x["BaseListing"].pop("ReleaseNotes") for x in got["Listings"].values()}
                self.assertEqual((len(texts), "v6.1.0" in texts.pop()), (1, True))
                draft["Listings"]["en-us"]["BaseListing"].pop("ReleaseNotes")
                self.assertEqual(got, draft, "nothing else of the draft changes")
                old.write_text('{"Listings": {}}', "utf-8")
                self.assertEqual(notes.main(["v6.1.0", str(old), str(new)]), 1)


if __name__ == "__main__":
    unittest.main()
