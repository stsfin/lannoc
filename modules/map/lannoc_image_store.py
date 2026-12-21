#!/usr/bin/env python3
"""
Local device/floorplan image storage inside DATA_DIR/images with strict magic-byte
and SVG sanitization checks.
Extracted from modules/automation/lannoc_ops.py (zero-dependency Python 3.12 stdlib).
"""

from __future__ import annotations

import base64
import binascii
import os
import re
import secrets
import tempfile
import threading
import urllib.parse
from pathlib import Path
from typing import Any

IMAGE_NAME_RE = re.compile(r"^[a-zA-Z0-9._-]+\.(?:jpg|jpeg|png|webp|svg)$")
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


class ImageValidationError(ValueError):
    """Raised when an image filename or payload fails validation."""


class ImageStore:
    """Thread-safe local device/floorplan image storage inside DATA_DIR/images."""

    MAX_IMAGE_BYTES = 2 * 1024 * 1024

    def __init__(self, images_dir: Path) -> None:
        self.images_dir = images_dir
        self._lock = threading.Lock()

    def _validate_filename(self, filename: str) -> Path:
        if not isinstance(filename, str) or not IMAGE_NAME_RE.match(filename) or ".." in filename:
            raise ImageValidationError("Invalid image filename")
        base_resolved = self.images_dir.resolve()
        candidate = self.images_dir / filename
        if candidate.is_symlink():
            raise ImageValidationError("Image path cannot be a symlink")
        if candidate.resolve().parent != base_resolved:
            raise ImageValidationError("Invalid image path")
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
            raise ImageValidationError("SVG payload does not contain an <svg> element")
        return cleaned

    def save_data_url(self, data_url: Any, prefix: Any = "device") -> dict[str, Any]:
        if not isinstance(data_url, str) or not data_url.strip():
            raise ImageValidationError("dataUrl is required")

        raw_url = data_url.strip()
        m = DATA_URL_RE.match(raw_url)
        if not m:
            raise ImageValidationError("Unsupported image dataUrl format")

        subtype = m.group(1).lower()
        is_base64 = bool(m.group(2))
        payload = m.group(3)

        if is_base64:
            compact = re.sub(r"\s+", "", payload)
            if len(compact) > 3_000_000:
                raise ImageValidationError("Image exceeds 2 MB limit")
            try:
                raw_bytes = base64.b64decode(compact, validate=True)
            except (binascii.Error, ValueError) as exc:
                raise ImageValidationError("Invalid base64 image data") from exc
        else:
            if subtype != "svg+xml":
                raise ImageValidationError("Non-SVG images must use base64 encoding")
            if len(payload) > 3_000_000:
                raise ImageValidationError("Image exceeds 2 MB limit")
            raw_bytes = urllib.parse.unquote_to_bytes(payload)

        if not raw_bytes or len(raw_bytes) > self.MAX_IMAGE_BYTES:
            raise ImageValidationError("Decoded image must be between 1 byte and 2 MB")

        if subtype in ("jpeg", "jpg"):
            if not raw_bytes.startswith(b"\xff\xd8\xff"):
                raise ImageValidationError("Invalid JPEG magic bytes")
            ext = "jpg"
        elif subtype == "png":
            if not raw_bytes.startswith(b"\x89PNG\r\n\x1a\n"):
                raise ImageValidationError("Invalid PNG magic bytes")
            ext = "png"
        elif subtype == "webp":
            if len(raw_bytes) < 12 or raw_bytes[:4] != b"RIFF" or raw_bytes[8:12] != b"WEBP":
                raise ImageValidationError("Invalid WebP magic bytes")
            ext = "webp"
        elif subtype == "svg+xml":
            try:
                svg_text = raw_bytes.decode("utf-8")
            except UnicodeDecodeError as exc:
                raise ImageValidationError("SVG image must be valid UTF-8") from exc
            sanitized = self._sanitize_svg(svg_text)
            raw_bytes = sanitized.encode("utf-8")
            if len(raw_bytes) > self.MAX_IMAGE_BYTES:
                raise ImageValidationError("Sanitized SVG exceeds 2 MB limit")
            ext = "svg"
        else:
            raise ImageValidationError("Unsupported image type")

        raw_prefix = str(prefix).lower() if prefix is not None else "device"
        clean_prefix = re.sub(r"[^a-z0-9_-]", "", raw_prefix)[:32] or "device"
        filename = f"{clean_prefix}-{secrets.token_hex(4)}.{ext}"

        with self._lock:
            self.images_dir.mkdir(parents=True, exist_ok=True)
            dest = self._validate_filename(filename)
            fd, tmp_name = tempfile.mkstemp(
                prefix=f".{clean_prefix}.",
                suffix=".tmp",
                dir=str(self.images_dir),
            )
            try:
                with os.fdopen(fd, "wb") as f:
                    f.write(raw_bytes)
                os.replace(tmp_name, dest)
            except Exception:
                if os.path.exists(tmp_name):
                    try:
                        os.unlink(tmp_name)
                    except OSError:
                        pass
                raise

        return {
            "ok": True,
            "filename": filename,
            "url": f"/api/images/{filename}",
            "sizeBytes": len(raw_bytes),
        }

    def read_image(self, filename: str) -> tuple[bytes, str]:
        target = self._validate_filename(filename)
        if not target.exists() or not target.is_file() or target.is_symlink():
            raise FileNotFoundError("Image not found")
        suffix = target.suffix.lower()
        content_type = IMAGE_MIME_TYPES.get(suffix)
        if not content_type:
            raise ImageValidationError("Unsupported image extension")
        return target.read_bytes(), content_type

    def delete_image(self, filename: Any) -> bool:
        if not isinstance(filename, str) or not filename.strip():
            raise ImageValidationError("filename is required")
        target = self._validate_filename(filename.strip())
        with self._lock:
            if target.exists() and target.is_file() and not target.is_symlink():
                target.unlink()
                return True
            return False
