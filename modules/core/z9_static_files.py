"""Scripts, styles and icons of the page: compressed, and kept by the browser until they change.

The page names each file with a fingerprint of its content (?v=...). A file asked for by its fingerprint may be kept
for a year: when it changes, the page asks for another address. Everything else is asked for again each time, and
answered with "not changed" (304) when the browser has it.
"""
from __future__ import annotations

import gzip
import hashlib
import re
from pathlib import Path

KEEP = "public, max-age=31536000, immutable"
ASK = "no-cache"
_ASSET = re.compile(r"(?:lang|svg|modules/[a-z]+)/[\w.-]+\.(?:js|css|svg)")
_TAG = re.compile(rb'(<(?:script\s+src|link\s+rel="stylesheet"\s+href)="/?)((?:lang|modules/[a-z]+)/z9-[\w.-]+\.(?:js|css))(?=")')

# path -> ((time, size), fingerprint, compressed). A changed file replaces its entry, so this holds each file once.
_files: dict[str, tuple[tuple[int, int], str, bytes]] = {}


def is_asset(rel: str) -> bool:
    """Files that are the same for everybody. The map, the demo data and the pages are not."""
    return bool(_ASSET.fullmatch(rel))


def _known(path: Path) -> tuple[str, bytes]:
    st = path.stat()
    stamp = (st.st_mtime_ns, st.st_size)
    got = _files.get(str(path))
    if got is None or got[0] != stamp:
        raw = path.read_bytes()
        got = (stamp, hashlib.sha256(raw).hexdigest()[:12], gzip.compress(raw, 6, mtime=0))
        _files[str(path)] = got
    return got[1], got[2]


def takes_gzip(accept_encoding: str | None) -> bool:
    for part in str(accept_encoding or "").lower().split(","):
        name, _, params = part.partition(";")
        if name.strip() == "gzip":
            return not re.fullmatch(r"\s*q=0(?:\.0*)?\s*", params)
    return False


def with_fingerprints(html: bytes, root: Path) -> bytes:
    """The page with ?v=<fingerprint> on every script and stylesheet of Z9 that exists."""
    def name(m: re.Match[bytes]) -> bytes:
        path = root / m[2].decode("ascii")
        return m[0] + (b"?v=" + _known(path)[0].encode("ascii") if path.is_file() else b"")
    return _TAG.sub(name, html)


def page_reply(html: bytes, accept_encoding: str | None) -> tuple[bytes, dict[str, str]]:
    """(body, headers) of a page: compressed when the browser takes it."""
    if not takes_gzip(accept_encoding):
        return html, {"Vary": "Accept-Encoding"}
    return gzip.compress(html, 6, mtime=0), {"Vary": "Accept-Encoding", "Content-Encoding": "gzip"}


def asset_reply(path: Path, version: str, accept_encoding: str | None, if_none_match: str | None) -> tuple[int, bytes, str, dict[str, str]]:
    """(status, body, Cache-Control, headers) of a script, style or icon."""
    mark, packed = _known(path)
    headers = {"ETag": f'W/"{mark}"', "Vary": "Accept-Encoding"}
    # Another fingerprint is asked for by a page from before an update: it gets the file of today, but doesn't keep it.
    cache = KEEP if version == mark else ASK
    if mark in re.findall(r'"([^"]*)"', str(if_none_match or "")):
        return 304, b"", cache, headers
    if takes_gzip(accept_encoding):
        return 200, packed, cache, {**headers, "Content-Encoding": "gzip"}
    return 200, path.read_bytes(), cache, headers
