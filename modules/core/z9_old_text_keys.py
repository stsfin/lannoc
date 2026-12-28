"""Z9 Control Center: the names that texts had before v5.41 (docs/RENAME-PLAN.md, batch 5).

A text used to be named after the version it came with (`v87ZoneText`), now after its feature (`dnsCtlZoneText`).
Data that was saved before still holds the old names: texts people replaced, alerts, tickets, the results of schedules.
Exported language files and other Z9 servers of an older version send them too.
"""
from __future__ import annotations

import re
from typing import Any

# "old new", one text a line.
_LIST = """
"""

NEW_KEYS: dict[str, str] = dict(line.split() for line in _LIST.strip().splitlines())
_SAVED_KEY_RE = re.compile(rb'(_key": ")((?:v|p)\d+[A-Z]\w*)(?=")')


def new_key(key: Any) -> str:
    """The name of a text today. A name that is not old comes back as it is, with or without "ui." in front."""
    name = str(key or "")
    bare = name.removeprefix("ui.")
    return name[:len(name) - len(bare)] + NEW_KEYS.get(bare, bare)


def new_keys_in(body: bytes) -> bytes:
    """A JSON answer in which every field such as "title_key" names its text as the page knows it today."""
    return _SAVED_KEY_RE.sub(lambda m: m[1] + NEW_KEYS.get(m[2].decode(), m[2].decode()).encode(), body)


def with_new_keys(texts: dict[str, Any]) -> dict[str, Any]:
    """{key: text} under the names of today. A text that is there under both names keeps the newer one."""
    return {**{new_key(k): v for k, v in texts.items() if new_key(k) != str(k)}, **{k: v for k, v in texts.items() if new_key(k) == str(k)}}
