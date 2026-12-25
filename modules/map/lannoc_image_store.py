#!/usr/bin/env python3
"""
Local device/floorplan image storage inside DATA_DIR/images with strict magic-byte
and SVG sanitization checks.
"""

from __future__ import annotations

import base64
import binascii
import json
import os
import re
import secrets
import tempfile
import threading
import time
import urllib.parse
from pathlib import Path
from typing import Any

from lannoc_common import KeyedError, read_json, write_json

IMAGE_NAME_RE = re.compile(r"^[a-zA-Z0-9._-]+\.(?:jpg|jpeg|png|webp|svg)$")
UNUSED_DAYS = 30
UNUSED_FILE = "unused.json"  # picture -> since when nothing uses it
IMAGE_REF_RE = re.compile(r"/api/images/([a-zA-Z0-9._%-]+\.(?:jpg|jpeg|png|webp|svg))", re.IGNORECASE)
DATA_URL_RE = re.compile(
    r"^data:image/(jpeg|jpg|png|webp|svg\+xml)(?:;charset=[^;,]+)?(;base64)?,(.*)$",
    re.IGNORECASE | re.DOTALL,
)

SVG_BLOCKED_TAG_PAIRS = re.compile(
    r"<\s*(script|foreignObject|iframe|object|embed)\b[^>]*>.*?<\s*/\s*\1\s*>",
    re.IGNORECASE | re.DOTALL,
)
SVG_BLOCKED_SELF_TAGS = re.compile(
    r"<\s*(?:script|foreignObject|iframe|object|embed)\b[^>]*?/?>",
    re.IGNORECASE | re.DOTALL,
)
SVG_DOCTYPE_RE = re.compile(r"<!(?:DOCTYPE|ENTITY)\b[^>]*>", re.IGNORECASE | re.DOTALL)
SVG_ON_ATTR_RE = re.compile(
    r"""\s+on[a-zA-Z0-9_-]+\s*=\s*(?:"[^"]*"|'[^']*'|[^\s>/]+)""",
    re.IGNORECASE | re.DOTALL,
)
SVG_DANGEROUS_URI_RE = re.compile(
    r"(?:javascript|vbscript)\s*:|data\s*:\s*text/html",
    re.IGNORECASE,
)

IMAGE_MIME_TYPES: dict[str, str] = {
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
    ".webp": "image/webp",
    ".svg": "image/svg+xml",
}


class ImageValidationError(KeyedError):
    """Raised when an image filename or payload fails validation."""


def _no_picture() -> ImageValidationError:
    return ImageValidationError("imgErrType", "This is no JPEG, PNG, WebP or SVG picture.")


def _too_large() -> ImageValidationError:
    return ImageValidationError("imgErrSize", "The picture is larger than 2 MB.")


def _bad_name() -> ImageValidationError:
    return ImageValidationError("imgErrName", "This is not the name of a picture.")


class ImageStore:
    """Thread-safe local device/floorplan image storage inside DATA_DIR/images."""

    MAX_IMAGE_BYTES = 2 * 1024 * 1024

    def __init__(self, images_dir: Path) -> None:
        self.images_dir = images_dir
        self._lock = threading.Lock()

    def _validate_filename(self, filename: str) -> Path:
        if not isinstance(filename, str) or not IMAGE_NAME_RE.match(filename) or ".." in filename:
            raise _bad_name()
        base_resolved = self.images_dir.resolve()
        candidate = self.images_dir / filename
        if candidate.is_symlink():
            raise _bad_name()
        if candidate.resolve().parent != base_resolved:
            raise _bad_name()
        return candidate

    @staticmethod
    def _sanitize_svg(svg_text: str) -> str:
        cleaned = svg_text.replace("\x00", "")
        cleaned = SVG_DOCTYPE_RE.sub("", cleaned)
        cleaned = SVG_BLOCKED_TAG_PAIRS.sub("", cleaned)
        cleaned = SVG_BLOCKED_SELF_TAGS.sub("", cleaned)
        cleaned = SVG_ON_ATTR_RE.sub("", cleaned)
        cleaned = SVG_DANGEROUS_URI_RE.sub("#blocked:", cleaned)
        if not re.search(r"<\s*svg\b", cleaned, re.IGNORECASE):
            raise _no_picture()
        return cleaned

    def _checked(self, ext: str, raw: bytes) -> bytes:
        """The picture as it may be stored, when its content is what its ending says."""
        if not raw:
            raise _no_picture()
        if len(raw) > self.MAX_IMAGE_BYTES:
            raise _too_large()
        if ext == "svg":
            try:
                raw = self._sanitize_svg(raw.decode("utf-8")).encode("utf-8")
            except UnicodeDecodeError as exc:
                raise _no_picture() from exc
        elif not {"jpg": raw.startswith(b"\xff\xd8\xff"), "png": raw.startswith(b"\x89PNG\r\n\x1a\n"),
                  "webp": raw[:4] == b"RIFF" and raw[8:12] == b"WEBP"}[ext]:
            raise _no_picture()
        return raw

    def put(self, filename: str, raw: bytes) -> None:
        """Stores a picture from a map bundle under its own name."""
        dest = self._validate_filename(filename)
        raw = self._checked(dest.suffix[1:].replace("jpeg", "jpg"), raw)
        with self._lock:
            self.images_dir.mkdir(parents=True, exist_ok=True)
            fd, tmp_name = tempfile.mkstemp(prefix=".image.", suffix=".tmp", dir=str(self.images_dir))
            try:
                with os.fdopen(fd, "wb") as f:
                    f.write(raw)
                os.replace(tmp_name, dest)
            except Exception:
                Path(tmp_name).unlink(missing_ok=True)
                raise

    def save_data_url(self, data_url: Any, prefix: Any = "device") -> dict[str, Any]:
        m = DATA_URL_RE.match(data_url.strip()) if isinstance(data_url, str) else None
        if not m:
            raise _no_picture()
        ext = {"jpeg": "jpg", "svg+xml": "svg"}.get(m.group(1).lower(), m.group(1).lower())
        payload = m.group(3)
        if len(payload) > 3_000_000:
            raise _too_large()
        if m.group(2):
            try:
                raw = base64.b64decode(re.sub(r"\s+", "", payload), validate=True)
            except (binascii.Error, ValueError) as exc:
                raise _no_picture() from exc
        elif ext == "svg":
            raw = urllib.parse.unquote_to_bytes(payload)
        else:
            raise _no_picture()
        raw = self._checked(ext, raw)
        clean_prefix = re.sub(r"[^a-z0-9_-]", "", str("device" if prefix is None else prefix).lower())[:32] or "device"
        filename = f"{clean_prefix}-{secrets.token_hex(4)}.{ext}"
        self.put(filename, raw)
        return {"ok": True, "filename": filename, "url": f"/api/images/{filename}", "sizeBytes": len(raw)}

    def read_image(self, filename: str) -> tuple[bytes, str]:
        target = self._validate_filename(filename)
        if not target.exists() or not target.is_file() or target.is_symlink():
            raise FileNotFoundError("Image not found")
        suffix = target.suffix.lower()
        content_type = IMAGE_MIME_TYPES.get(suffix)
        if not content_type:
            raise _bad_name()
        return target.read_bytes(), content_type

    def delete_image(self, filename: Any) -> bool:
        if not isinstance(filename, str) or not filename.strip():
            raise _bad_name()
        target = self._validate_filename(filename.strip())
        with self._lock:
            if target.exists() and target.is_file() and not target.is_symlink():
                target.unlink()
                return True
            return False

    @staticmethod
    def referenced_filenames(
        topo: Any = None,
        backups_dir: Path | None = None,
        settings: Any = None,
    ) -> set[str]:
        """Collect every /api/images/<name> filename referenced by the map, kept backups, or settings."""
        refs: set[str] = set()

        def _scan_text(text: str) -> None:
            for match in IMAGE_REF_RE.findall(text):
                name = urllib.parse.unquote(match)
                if IMAGE_NAME_RE.match(name) and ".." not in name:
                    refs.add(name)

        if topo is not None:
            _scan_text(json.dumps(topo, ensure_ascii=False))
        if settings is not None:
            _scan_text(json.dumps(settings, ensure_ascii=False))
        if backups_dir is not None and backups_dir.is_dir():
            for entry in backups_dir.iterdir():
                if not entry.is_file() or entry.is_symlink() or entry.suffix.lower() != ".json":
                    continue
                # A backup that cannot be opened stops the clean-up here: a picture that it uses must not go.
                _scan_text(entry.read_text(encoding="utf-8-sig", errors="replace"))
        return refs

    def prune_unused(self, topo: Any, backups_dir: Path | None, settings: Any = None) -> list[str]:
        """Deletes the pictures that the map, its backups and the settings have not used for UNUSED_DAYS. Undo, a page with unsaved
        changes and a map restored from the Git backup may still need one that was only just removed."""
        if not self.images_dir.is_dir():
            return []
        refs = self.referenced_filenames(topo=topo, backups_dir=backups_dir, settings=settings)
        now, removed = time.time(), []
        with self._lock:
            noted = self.images_dir / UNUSED_FILE
            before = read_json(noted, {}, dict)
            unused: dict[str, float] = {}
            for entry in list(self.images_dir.iterdir()):
                if entry.name in refs or not IMAGE_NAME_RE.match(entry.name) or entry.is_symlink() or not entry.is_file():
                    continue
                try:
                    # A picture that was stored again under the same name is a new one. A date in the future counts from now.
                    since = min(now, max(float(before.get(entry.name) or now), entry.stat().st_mtime))
                    if now - since < UNUSED_DAYS * 86400:
                        unused[entry.name] = since
                        continue
                    entry.unlink()
                    removed.append(entry.name)
                except (OSError, TypeError, ValueError):
                    unused[entry.name] = now
            if unused != before:
                write_json(noted, unused)
        return sorted(removed)


# ── HTTP Router table (modules/core/lannoc_router.py) ────────────────────────
# Sign-in and the admin check of the POST routes run in serve_map before the router.

def _route_get(req: Any) -> None:
    try:
        data, content_type = req.service("images").read_image(urllib.parse.unquote(req.path[len("/api/images/"):]))
        # Uploaded SVGs are only regex-sanitized (bypassable, e.g. "<svg/onload=...>"), and they
        # are served from the app's own origin. A sandboxing CSP stops any script in an image
        # from running even when the image URL is opened directly; <img> rendering is unaffected.
        req.http._send_bytes(200, content_type, data, {
            "Content-Security-Policy": "default-src 'none'; img-src data:; style-src 'unsafe-inline'; sandbox",
            "X-Content-Type-Options": "nosniff",
            "Cross-Origin-Resource-Policy": "same-origin",
        })
    except FileNotFoundError:
        req.send(404, KeyedError("imgErrGone", "This picture no longer exists.").refusal())


def _route_upload(req: Any) -> None:
    body = req.body()
    res = req.service("images").save_data_url(body.get("dataUrl"), prefix=body.get("prefix", "device"))
    req.service("log")(f"Uploaded image {res['filename']} ({res['sizeBytes']} bytes)")
    req.send(200, res)


def _route_delete(req: Any) -> None:
    req.send(200, {"ok": True, "deleted": req.service("images").delete_image(req.body().get("filename"))})


ROUTES = [
    ("GET", "/api/images/*", _route_get, None),
    ("POST", "/api/images", _route_upload, None),
    ("POST", "/api/images/delete", _route_delete, None),
]
