"""Rename files and names that still start with lannoc to z9 (docs/RENAME-PLAN.md).

Usage:
    py -3 scripts/rename_names.py python            show what the group would change
    py -3 scripts/rename_names.py python --write    rename the files and change their uses
    py -3 scripts/rename_names.py inside --write    names inside the page (no files)
    py -3 scripts/rename_names.py --list            write tests/old_names.txt again

Only whole names from a list are changed, never every "lannoc": addresses, services and folders of
installed servers and agents keep theirs. After a group is written, add it to DONE and write the list again.
"""
from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LIST_PATH = ROOT / "tests" / "old_names.txt"

# Groups that are renamed. A new name of the old kind fails tests/test_old_names.py from then on.
DONE: tuple[str, ...] = ("python", "page", "inside")

FILES = {
    "python": re.compile(r"(?:modules/\w+|packaging/windows)/lannoc_\w+\.py|tests/test_lannoc_\w+\.py"),
    "page": re.compile(r"(?:modules/\w+|lang)/lannoc-[\w-]+\.(?:js|css)"),
}
# Parts of names that stand for many files.
PATTERNS = {
    "python": [re.compile(r"(?<![\w-])lannoc(?=_\w*(?:\*|\{\w+\})\.py)"), re.compile(r"(?<=\")lannoc(?=_\", \"serve_map)")],
    "page": [
        re.compile(r"(?<![\w-])lannoc(?=-i18n-)"),
        re.compile(r"(?<![\w-])lannoc(?=-[\w-]*\*\.(?:js|css|\*))"),
        re.compile(r"(?<=\*/)lannoc(?=-\*[\"'])"),
        re.compile(r"(?<=[/?\"])lannoc(?=-(?:\[\^\"\?\]\+|\[\\w-\]\+|\(mobile-))"),  # patterns that look for the files
    ],
}
# Names inside the page: globals and classes (LanMapCore), events (lanmap:tab) and the ids and marks that only scripts use.
INSIDE = re.compile(r"(?<![\w-])(_{0,2})(?:LanMap|LanNoc)(?!(?:Agent|Win|WinPty|Pin|UsbRelock)(?![a-z]))(?=[A-Z]\w*)")
EVENTS = re.compile(r"(?<![\w/-])lanmap:(?=(?:accounts-changed|alert-history|audit-header|containers|containers-failed|currency-changed|history|langchange|"
                    r"login-required|map-loaded|msp-rendered|my-account|network-devices-changed|page-loaded|racks-saved|ready|signed-in|speedtest|tab)(?![\w-]))")
MARKS = re.compile(r"(?<![\w-])(?:__lanmap(?=(?:FetchWrapped|PendingUserPrefs|PhObs|PhT|PinMinLength|Topology|Tz)\b)|_lannoc(?=AutoLinkDismissed\b)|"
                   r"(?:lanmap|lannoc)(?=-(?:brand-slot|grid-cols-style|onboarding-style|term|term-css|ui-phase15-css|v24-css|dns-blockers-css|incident-log-css|map-hover-css|"
                   r"(?:gdrive|report)-oauth-(?:ok|fail))(?![\w-])))")

# What tells about the past keeps its words. Only links in it follow the files.
HISTORY = re.compile(r"CHANGELOG\.md|release-notes/.*|docs/[A-Z-]+-PLAN\.md")
SKIP = ("scripts/rename_names.py", "tests/test_old_names.py", "tests/old_names.txt", "docs/RENAME-PLAN.md")

OLD_NAME = re.compile(r"[\w-]*(?:lannoc|lanmap)[\w-]*|LAN[- ]NOC", re.I)
# Why a name is still there: the first line that fits counts.
REASONS: tuple[tuple[str, str], ...] = (
    ("Tables of the database: they stay", r"lanmap_(?:users|user_groups|user_prefs|security_groups|sessions|topology_state|topology_revisions|audit_log)"),
    ("Values for Prometheus, and variables for Ansible: sent under both names until July 2027 or later", r"lanmap_(?:nodes|wan|truenas|links|exporter)\w*|lanmap_(?:id|category|room|mac|vendor|online|vlan)?"),
    ("Sensors in Home Assistant: they stay, automations use them", r"(?:publish_)?lanmap_(?:online_nodes|offline_nodes|total_nodes|sensors)"),
    ("Sign-in headers and cookies: read next to the new ones", r"(?i:x-lanmap[\w-]*|lanmap_token|lanmap_session)"),
    ("Settings kept in the browser: moved to the new names", r"(?:lanmap|lannoc)[_-][\w-]*[_-]v\d+"),
    ("Variables for scripts and agents: read next to the new ones until July 2027 or later", r"_?LANNOC_\w*|_lannoc_\w+"),
    ("Settings of the server: read next to the new ones until July 2027 or later", r"LANMAP_\w*"),
    ("Backups: old files are found, and the folders people chose stay", r"lannoc-backup[\w-]*"),
    ("Agents and installed programs (batch 7)", r"(?i:[\w-]*lannoc-?(?:agent|rmm-agent|companion|probe|rd|tech-companion|virtual-display)[\w-]*|LAN[- ]NOC|LANNOC|LanNoc(?:Agent|Win|WinPty|Pin|UsbRelock)\w*)"),
    ("People's files and clusters, and what other programs read: they stay", r"lanmap|lanmap-[\w-]+|lanmapReport"),
)


# New ones of these may still appear until their batch.
STILL_GROWING: tuple[str, ...] = ()


def tracked() -> list[str]:
    out = subprocess.run(["git", "ls-files"], cwd=ROOT, capture_output=True, text=True, encoding="utf-8", check=True)
    return [f for f in out.stdout.splitlines() if (ROOT / f).is_file()]


def read(rel: str) -> str | None:
    try:
        return (ROOT / rel).read_bytes().decode("utf-8")
    except UnicodeDecodeError:
        return None


def new_name(name: str) -> str:
    return re.sub(r"lannoc(?=[_-])", "z9", name, count=1)


def files_of(group: str, files: list[str]) -> dict[str, str]:
    """Old path -> new path. Stops when a new name is taken, or two files would get the same one."""
    moves = {f: f.rsplit("/", 1)[0] + "/" + new_name(f.rsplit("/", 1)[1]) for f in files if FILES[group].fullmatch(f)}
    taken = sorted(set(moves.values()) & set(files))
    if taken or len(set(moves.values())) != len(moves):
        raise SystemExit(f"These names exist already: {', '.join(taken) or 'two files get the same name'}")
    return moves


# A module counts without its .py, but not as the start of a data file.
WHOLE_NAME = {
    "python": re.compile(r"(?<![\w-])lannoc_\w+(?![\w-]|\.(?:json|db|sqlite|log|txt|enc)\b)|(?<!\w)test_lannoc_\w+(?![\w-])"),
    "page": re.compile(r"(?<![\w-])lannoc-[\w-]+\.(?:js|css)(?![\w-])"),
}


def names_of(group: str, moves: dict[str, str]) -> set[str]:
    return {Path(f).stem if group == "python" else Path(f).name for f in moves}


def change(group: str, text: str, names: set[str], history: bool = False) -> str:
    def everywhere(part: str) -> str:
        part = WHOLE_NAME[group].sub(lambda m: new_name(m[0]) if m[0] in names else m[0], part)
        for pattern in PATTERNS[group]:
            part = pattern.sub("z9", part)
        return part

    if history:
        return re.sub(r"(?<=\]\()[^)\s]+(?=\))", lambda m: m[0] if "://" in m[0] else everywhere(m[0]), text)
    return everywhere(text)


def change_inside(text: str) -> str:
    text = INSIDE.sub(lambda m: m[1] + "Z9", text)
    text = EVENTS.sub("z9:", text)
    return MARKS.sub(lambda m: {"__lanmap": "__z9", "_lannoc": "_z9"}.get(m[0], "z9"), text)


def rename_inside(write: bool) -> None:
    """Stops when a new name is taken: by another name, or because LanMapX and LanNocX both exist."""
    texts = {f: text for f in tracked() if f not in SKIP and not HISTORY.fullmatch(f) and (text := read(f)) is not None}
    old = {m[0] for text in texts.values() for m in re.finditer(INSIDE.pattern + r"[A-Z]\w*", text)}
    new = [change_inside(name) for name in sorted(old)]
    words = {w for text in texts.values() for w in re.findall(r"\b_{0,2}Z9[A-Z]\w*", text)}
    taken = sorted((set(new) & words) | {n for n in new if new.count(n) > 1})
    if taken:
        raise SystemExit(f"These names exist already: {', '.join(taken)}")
    changed = {f: new_text for f, text in texts.items() if (new_text := change_inside(text)) != text}
    print(f"inside: {len(old)} names get a new one, {len(changed)} files use one.")
    if write:
        for rel, text in changed.items():
            (ROOT / rel).write_bytes(text.encode("utf-8"))


def rename(group: str, write: bool) -> None:
    files = tracked()
    moves = files_of(group, files)
    names = names_of(group, moves)
    changed: dict[str, str] = {}
    for rel in files:
        text = None if rel in SKIP else read(rel)
        if text is not None:
            new = change(group, text, names, history=bool(HISTORY.fullmatch(rel)))
            if new != text:
                changed[rel] = new
    print(f"{group}: {len(moves)} files get a new name, {len(changed)} files use one.")
    if not write:
        return
    for rel, new in changed.items():
        (ROOT / rel).write_bytes(new.encode("utf-8"))
    for old, new in moves.items():
        (ROOT / old).rename(ROOT / new)
    subprocess.run(["git", "add", "-A", "--", *sorted({f.split("/")[0] for f in (*changed, *moves)})], cwd=ROOT, check=True)
    print("Done. Look for names built from parts, add the group to DONE, run --list and read what is new in it, write the API reference again, then run the tests.")


def open_names(files: list[str]) -> set[str]:
    """Names that belong to a group that is not renamed yet: more of them may still appear."""
    names: set[str] = set()
    for group, pattern in FILES.items():
        if group not in DONE:
            for f in files:
                if pattern.fullmatch(f):
                    names.add(Path(f).stem)
    return names


def old_names() -> dict[str, str]:
    """Every old name that is left, with the first file it stands in."""
    files = tracked()
    skip = open_names(files)
    found: dict[str, str] = {}
    for rel in files:
        if rel in SKIP or HISTORY.fullmatch(rel):
            continue
        for name in OLD_NAME.findall(rel + "\n" + (read(rel) or "")):
            name = name.strip("-")
            if name not in skip:
                found.setdefault(name, rel)
    return found


def reason(name: str) -> str:
    return next((why for why, pattern in REASONS if re.fullmatch(pattern, name)), "Everything else")


def write_list() -> None:
    groups: dict[str, list[str]] = {}
    for name in old_names():
        groups.setdefault(reason(name), []).append(name)
    lines = ["# Names that still say lannoc or lanmap, and why. Written by scripts/rename_names.py --list"]
    for why in [w for w, _ in REASONS] + ["Everything else"]:
        if groups.get(why):
            lines += ["", f"# {why}", *sorted(groups[why])]
    LIST_PATH.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    print(", ".join(f"{why}: {len(n)}" for why, n in groups.items()))


def main(argv: list[str]) -> None:
    if argv == ["--list"]:
        write_list()
    elif argv in (["inside"], ["inside", "--write"]):
        rename_inside(write=argv[1:] == ["--write"])
    elif argv and argv[0] in FILES and argv[1:] in ([], ["--write"]):
        rename(argv[0], write=bool(argv[1:]))
    else:
        raise SystemExit(__doc__)


if __name__ == "__main__":
    main(sys.argv[1:])
