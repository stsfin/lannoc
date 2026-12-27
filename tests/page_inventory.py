"""What the page is made of, for tests/test_page_inventory.py and for moving its code between files
(docs/MODULE-SPLIT-PLAN.md, step 5).

The page is network-map.html with every script and stylesheet of its own. Counted are:
  - id:      element IDs, so every card, window, button and field;
  - api:     addresses of the server;
  - window:  names put on `window`, which is how the files reach each other;
  - setting: what is saved in the browser;
  - event:   the page's own events.

After adding or removing something on purpose:
    py -3 tests/page_inventory.py --update

While moving code, compare with the commit before the move. Nothing may be lost, and every line and function
that is new or gone is listed:
    py -3 tests/page_inventory.py --against HEAD
"""
from __future__ import annotations

import re
import subprocess
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SNAPSHOT = Path(__file__).resolve().parent / "page_inventory.txt"
PAGE_FILE = re.compile(r"(network-map\.html|lannoc-extras\.css|modules/\w+/lannoc-[\w-]+\.(js|css))")
ENGLISH = "lang/lannoc-i18n-en.js"

KINDS = {
    "id": [r'\bid="([^"\s]+)"', r"\bid='([^'\s]+)'", r'\.id\s*=\s*["`]([^"`\s]+)["`]',
           r'ensure\w*Card\(\s*"([^"]+)"'],
    "api": [r'["`](/api/[^"`?\s]*)'],
    "window": [r"\bwindow\.(\w+)\s*(?:\|\|)?=(?!=)"],
    "setting": [r'["`]((?:lanmap|lannoc|z9)_[\w:.-]+)["`]'],
    "event": [r'new CustomEvent\(\s*"([^"]+)"'],
}


def page_files(ref: str = "") -> dict[str, str]:
    """Path -> text of the page's files, as they are now or in a commit."""
    if not ref:
        found = [ROOT / "network-map.html", ROOT / "lannoc-extras.css"] + sorted((ROOT / "modules").glob("*/lannoc-*"))
        names = [p.relative_to(ROOT).as_posix() for p in found]
        return {n: (ROOT / n).read_text(encoding="utf-8") for n in names if PAGE_FILE.fullmatch(n)}

    def git(*args: str) -> str:
        return subprocess.run(["git", "-C", str(ROOT), *args], capture_output=True, check=True).stdout.decode("utf-8")
    names = [n for n in git("ls-tree", "-r", "--name-only", ref).splitlines() if PAGE_FILE.fullmatch(n)]
    return {n: git("show", f"{ref}:{n}").replace("\r\n", "\n") for n in names}


def inventory(files: dict[str, str]) -> Counter:
    """"kind name" -> how many times the page has it."""
    out: Counter = Counter()
    for text in files.values():
        for kind, patterns in KINDS.items():
            for pattern in patterns:
                out.update(f"{kind} {m}" for m in re.findall(pattern, text))
    return out


def translation_keys(files: dict[str, str], english: str) -> Counter:
    """The translation keys that the page names, and how many times."""
    known = set(re.findall(r'^\s*"?([\w.-]+)"?\s*:', english, re.M))
    out: Counter = Counter()
    for text in files.values():
        out.update(f"key {k}" for k in re.findall(r'["`\']([\w.-]+)["`\']', text) if k.removeprefix("ui.") in known)
    return out


def dead_calls(files: dict[str, str]) -> set[str]:
    """What a file calls on `window` that no other file has: "LanMapX", or "LanMapX.name"."""
    owners: dict[str, set[str]] = {}
    for path, text in files.items():
        for a, b in re.findall(r"\bwindow\.(\w+)\s*(?:\|\|)?=(?!=)|Object\.assign\(window\.(\w+)", text):
            owners.setdefault(a or b, set()).add(path)
    # One object, filled by several files: `window.LanMapX.name = ...`
    added = {f"{a}.{b}" for text in files.values() for a, b in re.findall(r"^\s*window\.(\w+)\.(\w+) = ", text, re.M)}
    out = set()
    for text in files.values():
        for name, member in set(re.findall(r"\bwindow\.(_*(?:lanmap|lannoc)\w*)(?:(?:\?\.|\.)(\w+))?", text, re.I)):
            if name not in owners:
                out.add(name)
            elif member and not name.startswith("_") and f"{name}.{member}" not in added:
                call = re.compile(rf"window\.{name}\s*(?:\?\.|\.)\w+")
                if not any(re.search(rf"\b{member}\b\s*(?:[,:(}}=]|$)", call.sub("", files[p]), re.M) for p in owners[name]):
                    out.add(f"{name}.{member}")
    return out


FUNCTION = re.compile(r"^(\s*)(?:async )?function\*? (\w+)|^(\s*)(?:const|let|var) (\w+) = (?:async )?(?:\([^;]*\)|\w+) => \{\s*$")


def functions(text: str) -> list[tuple[str, str]]:
    """Name and text of every function that is indented as the page's code is: it ends at the first line that
    closes with the indentation it began with. The text has no indentation of its own."""
    lines = text.split("\n")
    out = []
    for i, line in enumerate(lines):
        m = FUNCTION.match(line)
        if not m:
            continue
        pad, name = (m[1], m[2]) if m[2] else (m[3], m[4])
        end = i
        if not re.search(r"\}[;,]?\s*$", line) or line.count("{") > line.count("}"):
            end = next((j for j in range(i + 1, len(lines)) if re.match(re.escape(pad) + r"\}", lines[j])), i)
        out.append((name, "\n".join(ln[len(pad):] if ln.startswith(pad) else ln for ln in lines[i:end + 1])))
    return out


def compare(ref: str) -> tuple[list[str], list[str], list[str]]:
    """What the page lost since a commit, what is new in it, and which functions are not the same."""
    old, new = page_files(ref), page_files()
    english = (ROOT / ENGLISH).read_text(encoding="utf-8")
    was = inventory(old) + translation_keys(old, english)
    now = inventory(new) + translation_keys(new, english)
    fn_was = Counter(f for text in old.values() for f in functions(text))
    fn_now = Counter(f for text in new.values() for f in functions(text))
    ln_was = Counter(ln.strip() for text in old.values() for ln in text.split("\n") if ln.strip())
    ln_now = Counter(ln.strip() for text in new.values() for ln in text.split("\n") if ln.strip())

    def listed(diff: Counter) -> list[str]:
        return [f"{name}{f' ({n}x)' if n > 1 else ''}" for name, n in sorted(diff.items())]
    lost = listed(was - now) + [f"line {ln}" for ln in listed(ln_was - ln_now)]
    added = listed(now - was) + [f"line {ln}" for ln in listed(ln_now - ln_was)]
    gone, came = Counter(n for n, _ in (fn_was - fn_now).elements()), Counter(n for n, _ in (fn_now - fn_was).elements())
    changed = [f"{n}: {'changed' if n in gone and n in came else 'gone' if n in gone else 'new'}" for n in sorted(set(gone) | set(came))]
    return lost, added, changed


def read_snapshot() -> set[str]:
    return {ln for ln in SNAPSHOT.read_text(encoding="utf-8").splitlines() if ln and not ln.startswith("#")}


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    if "--against" in sys.argv:
        ref = sys.argv[sys.argv.index("--against") + 1]
        for title, rows in zip(("LOST", "NEW", "FUNCTIONS THAT DIFFER"), compare(ref)):
            print(f"== {title}: {len(rows)}")
            print("\n".join(f"  {r[:200]}" for r in rows))
        return
    names = sorted(inventory(page_files()))
    if "--update" in sys.argv:
        SNAPSHOT.write_text("# What the page has. Regenerate: py -3 tests/page_inventory.py --update\n"
                            + "\n".join(names) + "\n", encoding="utf-8", newline="\n")
        print(f"wrote {len(names)} names to {SNAPSHOT.name}")
    else:
        print("\n".join(names))


if __name__ == "__main__":
    main()
