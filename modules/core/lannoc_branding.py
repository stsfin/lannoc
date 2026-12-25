"""White-label branding (/api/v48/branding*): the product name, the colours and up to four logos."""
from __future__ import annotations

import base64
import re
import time
from pathlib import Path
from typing import Any

BRANDING_MIME_MAP: dict[str, tuple[str, str]] = {
    "image/png": (".png", "image/png"),
    "image/svg+xml": (".svg", "image/svg+xml"),
    "image/webp": (".webp", "image/webp"),
    "image/jpeg": (".jpg", "image/jpeg"),
    "image/jpg": (".jpg", "image/jpeg"),
    "image/x-icon": (".ico", "image/x-icon"),
    "image/vnd.microsoft.icon": (".ico", "image/x-icon"),
}

EXT_MIME_MAP: dict[str, str] = {
    ".png": "image/png",
    ".svg": "image/svg+xml",
    ".webp": "image/webp",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".ico": "image/x-icon",
}


def _branding_dir(data_dir: Path) -> Path:
    d = Path(data_dir) / "branding"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _sanitize_svg(raw_bytes: bytes) -> bytes:
    txt = raw_bytes.decode("utf-8", errors="replace")
    txt = re.sub(r"(?is)<(script|foreignObject|iframe|object|embed|applet)[^>]*>.*?</\1>", "", txt)
    txt = re.sub(r"(?is)<(script|foreignObject|iframe|object|embed|applet|use)[^>]*/?>", "", txt)
    txt = re.sub(r"(?i)[\s/]on[a-z]+\s*=\s*(\"[^\"]*\"|'[^']*'|[^\s>]+)", " ", txt)
    txt = re.sub(r"(?i)(javascript|vbscript|data)\s*:", "", txt)
    return txt.encode("utf-8")


BRANDING_SLOTS: dict[str, int] = {
    "topbar": 1 * 1024 * 1024,    # 1 MB max (compact header logo)
    "report": 3 * 1024 * 1024,    # 3 MB max (high-res PDF reports, QR posters, Wallboard)
    "favicon": 512 * 1024,        # 512 KB max (square browser tab icon)
}


def get_branding_config(saved: dict[str, Any], data_dir: Path) -> dict[str, Any]:
    raw = (saved or {}).get("v48Branding")
    cfg = raw if isinstance(raw, dict) else {}
    bdir = _branding_dir(data_dir)
    updated_at = str(cfg.get("updatedAt") or "1")

    def _slot_info(key: str, legacy_key: str = "") -> tuple[bool, str]:
        fname = str(cfg.get(key) or (cfg.get(legacy_key) if legacy_key else "") or "").strip()
        ok = bool(fname and (bdir / fname).is_file())
        return ok, fname

    has_top, _ = _slot_info("topbarLogoFile", "logoFile")
    has_rep, _ = _slot_info("reportLogoFile")
    has_fav, _ = _slot_info("faviconLogoFile")

    top_url = f"/api/v48/branding/logo?slot=topbar&v={updated_at}" if has_top else ""
    rep_url = f"/api/v48/branding/logo?slot=report&v={updated_at}" if has_rep else top_url
    fav_url = f"/api/v48/branding/logo?slot=favicon&v={updated_at}" if has_fav else top_url

    return {
        "enabled": bool(cfg.get("enabled", False)),
        "brandName": str(cfg.get("brandName") or "").strip(),
        "brandSubtitle": str(cfg.get("brandSubtitle") or "").strip(),
        "hideDefaultIcon": bool(cfg.get("hideDefaultIcon", True)),
        "applyToReports": bool(cfg.get("applyToReports", True)),
        "applyToPosters": bool(cfg.get("applyToPosters", True)),
        "applyToWallboard": bool(cfg.get("applyToWallboard", True)),
        "topbarMaxHeightPx": max(16, min(36, int(cfg.get("topbarMaxHeightPx") or 24))),
        "hasLogo": has_top,
        "hasTopbarLogo": has_top,
        "hasReportLogo": has_rep,
        "hasFaviconLogo": has_fav,
        "logoUrl": top_url,
        "topbarLogoUrl": top_url,
        "reportLogoUrl": rep_url,
        "faviconLogoUrl": fav_url,
        "updatedAt": updated_at,
    }


def _save_slot_logo(bdir: Path, slot: str, data_url: str) -> str:
    m = re.match(r"^data:([a-zA-Z0-9.+/-]+);base64,(.+)$", data_url, re.DOTALL)
    if not m:
        raise ValueError(f"Invalid {slot} image data URL (expected PNG, SVG, WebP, JPG, or ICO)")
    mime = m.group(1).lower()
    if mime not in BRANDING_MIME_MAP:
        raise ValueError(f"Unsupported {slot} MIME type: {mime}")
    ext, _ = BRANDING_MIME_MAP[mime]
    try:
        raw_bytes = base64.b64decode(m.group(2), validate=True)
    except Exception as exc:
        raise ValueError(f"Invalid base64 {slot} payload: {exc}") from exc
    max_bytes = BRANDING_SLOTS.get(slot, 1 * 1024 * 1024)
    if len(raw_bytes) > max_bytes:
        mb = round(max_bytes / (1024 * 1024), 2)
        raise ValueError(f"{slot} logo exceeds {mb} MB limit")
    if ext == ".svg":
        raw_bytes = _sanitize_svg(raw_bytes)
    prefix = f"company_{slot}"
    for old_f in bdir.glob(f"{prefix}.*"):
        try:
            old_f.unlink(missing_ok=True)
        except OSError:
            pass
    fname = f"{prefix}{ext}"
    (bdir / fname).write_bytes(raw_bytes)
    return fname


def save_branding_config(saved: dict[str, Any], data_dir: Path, body: dict[str, Any]) -> dict[str, Any]:
    cur = (saved or {}).get("v48Branding")
    cfg = dict(cur) if isinstance(cur, dict) else {}

    if "enabled" in body:
        cfg["enabled"] = bool(body.get("enabled"))
    if "brandName" in body:
        cfg["brandName"] = str(body.get("brandName") or "").strip()[:64]
    if "brandSubtitle" in body:
        cfg["brandSubtitle"] = str(body.get("brandSubtitle") or "").strip()[:120]
    if "hideDefaultIcon" in body:
        cfg["hideDefaultIcon"] = bool(body.get("hideDefaultIcon"))
    if "applyToReports" in body:
        cfg["applyToReports"] = bool(body.get("applyToReports"))
    if "applyToPosters" in body:
        cfg["applyToPosters"] = bool(body.get("applyToPosters"))
    if "applyToWallboard" in body:
        cfg["applyToWallboard"] = bool(body.get("applyToWallboard"))
    if "topbarMaxHeightPx" in body:
        cfg["topbarMaxHeightPx"] = max(16, min(36, int(body.get("topbarMaxHeightPx") or 24)))

    bdir = _branding_dir(data_dir)
    slot_field_map = [
        ("topbar", "topbarLogoFile", "topbarLogoDataUrl", "removeTopbarLogo"),
        ("report", "reportLogoFile", "reportLogoDataUrl", "removeReportLogo"),
        ("favicon", "faviconLogoFile", "faviconLogoDataUrl", "removeFaviconLogo"),
    ]
    # Backwards compat for legacy single-slot fields
    if body.get("removeLogo"):
        body = {**body, "removeTopbarLogo": True}
    if body.get("logoDataUrl") and not body.get("topbarLogoDataUrl"):
        body = {**body, "topbarLogoDataUrl": body.get("logoDataUrl")}

    for slot, cfg_key, data_key, rm_key in slot_field_map:
        if body.get(rm_key):
            old = str(cfg.get(cfg_key) or (cfg.get("logoFile") if slot == "topbar" else "") or "")
            if old:
                try:
                    (bdir / old).unlink(missing_ok=True)
                except OSError:
                    pass
            cfg[cfg_key] = ""
            if slot == "topbar":
                cfg["logoFile"] = ""
        durl = str(body.get(data_key) or "").strip()
        if durl:
            fname = _save_slot_logo(bdir, slot, durl)
            cfg[cfg_key] = fname
            if slot == "topbar":
                cfg["logoFile"] = fname
            if "enabled" not in body:
                cfg["enabled"] = True

    cfg["updatedAt"] = str(int(time.time()))
    saved["v48Branding"] = cfg
    return get_branding_config(saved, data_dir)


def reset_branding_config(saved: dict[str, Any], data_dir: Path) -> dict[str, Any]:
    bdir = _branding_dir(data_dir)
    for old_f in bdir.glob("company_*.*"):
        try:
            old_f.unlink(missing_ok=True)
        except OSError:
            pass
    saved["v48Branding"] = {
        "enabled": False,
        "brandName": "",
        "brandSubtitle": "",
        "hideDefaultIcon": True,
        "applyToReports": True,
        "applyToPosters": True,
        "applyToWallboard": True,
        "topbarMaxHeightPx": 24,
        "logoFile": "",
        "topbarLogoFile": "",
        "reportLogoFile": "",
        "faviconLogoFile": "",
        "updatedAt": str(int(time.time())),
    }
    return get_branding_config(saved, data_dir)


def read_branding_logo(saved: dict[str, Any], data_dir: Path, slot: str = "topbar") -> tuple[bytes, str] | None:
    cfg = (saved or {}).get("v48Branding")
    if not isinstance(cfg, dict):
        return None
    s = str(slot or "topbar").strip().lower()
    key_order = (
        ["reportLogoFile", "topbarLogoFile", "logoFile"] if s == "report"
        else (["faviconLogoFile", "topbarLogoFile", "logoFile"] if s == "favicon"
              else ["topbarLogoFile", "logoFile"])
    )
    bdir = _branding_dir(data_dir)
    for k in key_order:
        fname = str(cfg.get(k) or "").strip()
        if not fname or "/" in fname or "\\" in fname or ".." in fname:
            continue
        fp = bdir / fname
        if fp.is_file():
            mime = EXT_MIME_MAP.get(fp.suffix.lower(), "application/octet-stream")
            return fp.read_bytes(), mime
    return None


def route_v48_branding_get(req: Any) -> None:
    req.send(200, get_branding_config(req.settings(), req.data_dir))


def route_v48_branding_logo(req: Any) -> None:
    slot = req.query("slot", "topbar").strip().lower()
    res = read_branding_logo(req.settings(), req.data_dir, slot=slot)
    if not res:
        req.send(404, {"ok": False, "error": "Logo not found"})
        return
    raw_bytes, mime = res
    # An SVG opened on its own is a page: it may draw, and nothing else.
    req.send_bytes(200, mime, raw_bytes, {"Cache-Control": "no-cache", "Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'; img-src data:; sandbox"})


def route_v48_branding_save(req: Any) -> None:
    body = req.body()
    req.send(200, req.update_settings(lambda cur: save_branding_config(cur, req.data_dir, body)))


def route_v48_branding_reset(req: Any) -> None:
    req.body(allow_empty=True)
    req.send(200, req.update_settings(lambda cur: reset_branding_config(cur, req.data_dir)))


# HTTP routes (modules/core/lannoc_router.py)
ROUTES = [
    ("GET", "/api/v48/branding", route_v48_branding_get, None),
    ("GET", "/api/v48/branding/logo", route_v48_branding_logo, None),
    ("POST", "/api/v48/branding", route_v48_branding_save, None),
    ("POST", "/api/v48/branding/reset", route_v48_branding_reset, None),
]
