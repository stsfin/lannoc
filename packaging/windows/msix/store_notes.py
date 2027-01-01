"""The text "What's new in this version" of the Microsoft Store, made from release-notes/<tag>.md.

    store_notes.py <tag>                     prints the text
    store_notes.py <tag> draft.json new.json  puts it into every language of a draft that `msstore submission get` gave

The Store takes plain text of 1,500 characters. The GitHub release has the whole story, so the text ends with its address.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path
from typing import Any

MOST = 1500
_NOTES = Path(__file__).resolve().parents[3] / "release-notes"
_LEFT_OUT = ("before you update", "do you need", "how it was tested")  # about other downloads, or only for who reads all of it


def _plain(line: str) -> str:
    line = re.sub(r"(?<=[.!?])\s*\[[^\]]+\]\([^)]+\)\.?", "", line)  # a sentence that is only a link
    line = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", line)
    line = re.sub(r"\*\*(.+?)\*\*", r"\1", line)
    return re.sub(r"(?<!\w)\*(.+?)\*(?!\w)|`([^`]+)`", lambda m: m[1] or m[2], line).strip()


def store_text(notes: str, tag: str) -> str:
    end = f"All changes: https://github.com/stsfin/lannoc/releases/tag/{tag}"
    title, _, body = notes.partition("\n")
    parts = re.split(r"(?m)^## +(.+)$", body)
    lines = [title.removeprefix("Title:").strip() or f"Z9 Control Center {tag}", _plain(parts[0])]
    for head, text in zip(parts[1::2], parts[2::2]):
        rows = [_plain(x) for x in text.splitlines() if x.startswith("- ")]
        if rows and not head.lower().startswith(_LEFT_OUT):
            lines += ["", head.strip(), *rows]
    res = ""
    for line in lines:
        if len(res) + len(line) + len(end) + 3 > MOST:
            break
        res += line + "\n"
    rows = res.rstrip().split("\n")
    if len(rows) > 2 and rows[-2] == "":  # a headline whose first line did not fit
        rows = rows[:-2]
    return "\n".join(rows) + "\n\n" + end


def _key(row: dict[str, Any], name: str) -> str:
    return next((k for k in row if k.lower() == name.lower()), name)


def put_in(draft: dict[str, Any], text: str) -> list[str]:
    """Changes the draft. Gives the languages that have the text now."""
    listings = draft.get(_key(draft, "Listings")) or {}
    for listing in listings.values():
        base = listing.setdefault(_key(listing, "BaseListing"), {})
        base[_key(base, "ReleaseNotes")] = text
    return list(listings)


def main(args: list[str]) -> int:
    tag, path = args[0], _NOTES / f"{args[0]}.md"
    text = store_text(path.read_text("utf-8") if path.is_file() else "", tag)
    if len(args) == 1:
        print(text)
        return 0
    draft = json.loads(Path(args[1]).read_text("utf-8-sig"))
    done = put_in(draft, text)
    if not done:
        print("The draft has no listing.", file=sys.stderr)
        return 1
    Path(args[2]).write_text(json.dumps(draft), "utf-8")
    print(f"What's new in {', '.join(done)}:\n{text}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
