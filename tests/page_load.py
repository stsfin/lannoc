"""What the page loads at the start, and which script needs which other one (docs/MODULE-SPLIT-PLAN.md, step 6).

    py -3 tests/page_load.py                     how much the start weighs, by folder
    py -3 tests/page_load.py --needs             every script: what it needs, who needs it, what it does by itself
    py -3 tests/page_load.py --needs z9-rack     only the scripts with this in their name
    py -3 tests/page_load.py --folder rmm        what scripts outside a folder use from it
    py -3 tests/page_load.py --late              the scripts that wait until their feature is opened

test_page_load.py fails when the start grows past LIMIT. A script that only one tab or window needs should not load at
the start: see "Loading a script late" in docs/MODULE-LAYOUT.md. If the start really has to grow, raise LIMIT and say why in the commit.
"""
from __future__ import annotations

import gzip
import re
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PAGE = "network-map.html"
LIMIT = {"files": 182, "KB, compressed": 655}  # each batch of step 6 lowers it to what is left; +2 and +5: the user menu and the names with pictures are on every page; +1: hidden tabs give their connections back; +1: the English texts of MCP and the Proxmox hosts; +3: the category Email, four icons and the texts of ticket e-mails; +3: the English texts of formatted tickets, files, the company signature and the knowledge base; +1 and +1: the English texts of the CMDB, then of its own items, owners and dependencies; +1: four icons for types of devices, and the texts of the database advice; +1: the English texts of the label printers; +2: the English texts of IT asset management; +2 and +2: the English texts of the password manager, then of its rights, one-time codes, import and log; +1: the English texts of the CMDB blocks, and of tickets and articles on the page of an endpoint

# A script that opens a feature: Z9Features.load("x"), loadInto(box, "x", ...), loadPage("x", ...), open("x", ...)
ASKS = re.compile(r'(?:Z9Features\.(?:load(?:Into|Page)?|open)\((?:\w+, )?|\bopens\("[^"]+", |onFirstClick\([^\n]*, )"(\w+)"')
# Windows of the map, and the sidebar. The start only asks whether one is open, or tells it that something changed, with "?.": not loaded means no.
IF_THERE = {"Z9Flyby", "Z9Replay", "Z9WallboardMode", "Z9FloorplanCard", "Z9Sidebar"}

ALONE = {
    "waits for the page": r"DOMContentLoaded",
    "waits for the settings": r"\bonSettings\(",
    "repeats on a timer": r"\bsetInterval\(",
    "watches the page": r"new MutationObserver\(",
    "adds styles": r"createElement\([\"']style[\"']\)",
}


def start_files() -> list[str]:
    """Styles and scripts of the page in their order, in English. The map itself is data and not counted."""
    html = (ROOT / PAGE).read_text(encoding="utf-8")
    return re.findall(r'<(?:script src|link rel="stylesheet" href)="((?:lang|modules)/[^"\']+)"(?! (?:type="text/plain"|disabled))', html)


def late_files() -> dict[str, list[str]]:
    """Feature -> its scripts in their order. modules/core/z9-feature-loader.js loads them when the feature is opened."""
    out: dict[str, list[str]] = defaultdict(list)
    for name, features in re.findall(r'<script src="([^"]+)" type="text/plain" data-feature="([\w ]+)"></script>', (ROOT / PAGE).read_text(encoding="utf-8")):
        for feature in features.split():
            out[feature].append(name)
    return dict(out)


def late_styles() -> dict[str, list[str]]:
    """Style file -> the features it waits for."""
    return {name: features.split() for name, features in re.findall(r'<link rel="stylesheet" href="([^"]+)" disabled data-feature="([\w ]+)" />', (ROOT / PAGE).read_text(encoding="utf-8"))}


def sizes(names: list[str]) -> dict[str, tuple[int, int]]:
    """File -> (bytes, bytes compressed)"""
    out = {}
    for name in names:
        raw = (ROOT / name).read_bytes().replace(b"\r\n", b"\n")  # the same on every system
        out[name] = (len(raw), len(gzip.compress(raw, 6, mtime=0)))
    return out


def shared_names(texts: dict[str, str]) -> tuple[dict[str, set[str]], dict[str, set[str]]]:
    """(name on window -> the scripts that make it, script -> the names that others make and it uses)"""
    code = {n: re.sub(r"(?m)^[ \t]*(?://[^\n]*|/\*[\s\S]*?\*/)", "", t) for n, t in texts.items()}
    made: dict[str, set[str]] = defaultdict(set)
    for name, text in code.items():
        for shared in re.findall(r"\bwindow\.(\w+)\s*(?:\|\||\?\?)?=(?!=)", text):
            made[shared].add(name)
    word = re.compile(r"\bwindow\??\.(\w+)|\b(Z9\w+)")
    uses = {name: {s for s in (a or b for a, b in word.findall(text)) if s in made and name not in made[s]} for name, text in code.items()}
    return dict(made), uses


def missing_names() -> list[tuple[str, str]]:
    """(script, name) where a script uses what only a script makes that may not be loaded yet, and does not load it itself."""
    late = late_files()
    start = start_files()
    texts = {n: (ROOT / n).read_text(encoding="utf-8") for n in [*start, *dict.fromkeys(sum(late.values(), []))] if n.endswith(".js")}
    made, uses = shared_names(texts)
    asks = {n: set(ASKS.findall(text)) for n, text in texts.items()}
    # A feature that only another one opens has that one too: the terminal is opened from the page of an endpoint.
    openers = {f: {n for n in texts if f in asks[n]} for f in late}
    out = []
    for name, text in texts.items():
        for feature in [f for f in late if name in late[f]] or [""]:
            there = {*start, *late.get(feature, [])}
            for asked in asks[name]:
                there |= set(late[asked])
            if feature and not openers[feature] & set(start):
                there |= set.intersection(*[set().union(*(late[f] for f in late if o in late[f])) for o in openers[feature]] or [set()])
            out += [(name, shared) for shared in uses[name] if not made[shared] & there
                    and not (shared in IF_THERE and not re.search(rf"\b{shared}\b(?!\?\.)", text))]
    return sorted(set(out))


def _table() -> None:
    size = sizes([PAGE, *start_files()])
    groups: dict[str, list[tuple[int, int]]] = defaultdict(list)
    for name, s in size.items():
        kind = "the page" if name == PAGE else "styles" if name.endswith(".css") else "English texts" if name.startswith("lang/") else name.split("/")[1] + "/"
        groups[kind].append(s)
    groups["all"] = list(size.values())
    print(f"{'':16}{'files':>6}{'KB':>8}{'compressed':>12}")
    for kind, rows in sorted(groups.items(), key=lambda g: (g[0] == "all", -sum(r[1] for r in g[1]))):
        print(f"{kind:16}{len(rows):6}{sum(r[0] for r in rows) / 1024:8.0f}{sum(r[1] for r in rows) / 1024:12.0f}")


def main(args: list[str]) -> None:
    if not args:
        return _table()
    late = late_files()
    if args[0] == "--late":
        for feature, names in late.items():
            size = sizes(names)
            print(f"{feature}: {sum(s[0] for s in size.values()) / 1024:.0f} KB, {sum(s[1] for s in size.values()) / 1024:.0f} compressed\n    " + "\n    ".join(names))
        return
    texts = {n: (ROOT / n).read_text(encoding="utf-8") for n in [*start_files(), *dict.fromkeys(sum(late.values(), []))] if n.endswith(".js")}
    made, uses = shared_names(texts)
    if args[0] == "--folder":
        inside = f"modules/{args[1]}/"
        for shared, makers in sorted(made.items()):
            users = sorted(n for n, names in uses.items() if shared in names and not n.startswith(inside))
            if users and all(m.startswith(inside) for m in makers):
                print(f"{shared}  from {', '.join(sorted(m.split('/')[-1] for m in makers))}\n    used by {', '.join(u.split('/')[-1] for u in users)}")
        return
    for name, text in texts.items():
        if len(args) > 1 and args[1] not in name:
            continue
        print(name)
        needs: dict[str, list[str]] = defaultdict(list)
        for shared in uses[name]:
            needs[sorted(made[shared])[0]].append(shared)
        for other, names in sorted(needs.items()):
            print(f"    needs {other.split('/')[-1]}: {', '.join(sorted(names))}")
        mine = {s for s, makers in made.items() if name in makers}
        users = sorted(n.split("/")[-1] for n, names in uses.items() if mine & names)
        if users:
            print(f"    needed by {len(users)}: {', '.join(users[:12])}{' ...' if len(users) > 12 else ''}")
        alone = [what for what, pattern in ALONE.items() if re.search(pattern, text)]
        if alone:
            print(f"    by itself: {', '.join(alone)}")


if __name__ == "__main__":
    main(sys.argv[1:])
