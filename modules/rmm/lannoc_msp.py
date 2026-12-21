"""Z9 Control Center MSP: branding, PSA ticketing integrations, IT Glue, remote probe hub, plugin SDK, incident war room, Ticketing Lite, config backup, customer status pages, root-cause correlator, HA failover, feature visibility, scheduled reports, omni-search, MSP dashboard, billing, green energy scheduler, air-gap updates.
"""
from __future__ import annotations

import base64
import csv
import datetime
import hashlib
import hmac
import html as _html
import importlib.util
import io
import json
import os
import re
import secrets
import sys
import threading
import time
import traceback
import urllib.error
import urllib.request
import uuid

from datetime import datetime as _dt, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
import lannoc_config_backup as _cfgstore


# ============================================================================
# LAN NOC v4.8 — Phase 7 Enterprise Ticketing, White-Label Branding & MSP Documentation Bridges:
#   1. Company White-Label Branding (custom logo PNG/SVG/WebP/JPG/ICO + brand title/subtitle overwrite)
#   2. Ticketing System API Integrations (Zendesk, Jira Service Management, Zoho Desk, Zammad)
#   3. IT Glue MSP Documentation Integration (two-way/scheduled sync + Device Inspector deep links)
# ============================================================================


def _resolve_secret(val: str) -> str:
    s = str(val or "").strip()
    if not s:
        return ""
    from lannoc_automation import resolve_secret
    return resolve_secret(s)


def _mask(val: str) -> str:
    s = str(val or "")
    if not s:
        return ""
    if s.startswith("${"):
        return s
    return "••••••••" + s[-4:] if len(s) > 6 else "••••••"


# ── 1. Company White-Label Branding ──────────────────────────────────────────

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


# ── 2. Ticketing System API Integrations (Zendesk, Jira, Zoho Desk, Zammad) ──

TICKETING_PROVIDERS = ("zendesk", "jira", "zoho", "zammad")


def _tickets_path(data_dir: Path) -> Path:
    return Path(data_dir) / "v48_tickets.json"


def _load_tickets(data_dir: Path) -> list[dict[str, Any]]:
    p = _tickets_path(data_dir)
    if not p.is_file():
        return []
    try:
        arr = json.loads(p.read_text(encoding="utf-8"))
        return arr if isinstance(arr, list) else []
    except Exception:
        return []


def _save_tickets(data_dir: Path, items: list[dict[str, Any]]) -> None:
    _tickets_path(data_dir).write_text(json.dumps(items[:300], indent=2), encoding="utf-8")


def get_ticketing_config(saved: dict[str, Any]) -> dict[str, Any]:
    raw = (saved or {}).get("v48Ticketing")
    cfg = raw if isinstance(raw, dict) else {}
    return {
        "enabled": bool(cfg.get("enabled", False)),
        "provider": str(cfg.get("provider") or "zendesk"),
        "baseUrl": str(cfg.get("baseUrl") or ""),
        "email": str(cfg.get("email") or ""),
        "apiTokenMasked": _mask(str(cfg.get("apiToken") or "")),
        "hasToken": bool(cfg.get("apiToken")),
        "projectKey": str(cfg.get("projectKey") or ""),
        "issueType": str(cfg.get("issueType") or "Incident"),
        "defaultPriority": str(cfg.get("defaultPriority") or "high"),
        "autoCreateOnOutage": bool(cfg.get("autoCreateOnOutage", True)),
        "autoResolveOnRecovery": bool(cfg.get("autoResolveOnRecovery", True)),
        "deduplicateOpen": bool(cfg.get("deduplicateOpen", True)),
    }


def save_ticketing_config(saved: dict[str, Any], body: dict[str, Any]) -> dict[str, Any]:
    cur = (saved or {}).get("v48Ticketing")
    cfg = dict(cur) if isinstance(cur, dict) else {}
    prov = str(body.get("provider") or cfg.get("provider") or "zendesk").strip().lower()
    if prov not in TICKETING_PROVIDERS:
        prov = "zendesk"
    cfg["enabled"] = bool(body.get("enabled", cfg.get("enabled", False)))
    cfg["provider"] = prov
    cfg["baseUrl"] = str(body.get("baseUrl") if "baseUrl" in body else cfg.get("baseUrl", "")).strip().rstrip("/")
    cfg["email"] = str(body.get("email") if "email" in body else cfg.get("email", "")).strip()
    new_tok = str(body.get("apiToken") or "").strip()
    if new_tok and not new_tok.startswith("••"):
        cfg["apiToken"] = new_tok
    cfg["projectKey"] = str(body.get("projectKey") if "projectKey" in body else cfg.get("projectKey", "")).strip()
    cfg["issueType"] = str(body.get("issueType") if "issueType" in body else cfg.get("issueType", "Incident")).strip() or "Incident"
    cfg["defaultPriority"] = str(body.get("defaultPriority") if "defaultPriority" in body else cfg.get("defaultPriority", "high")).strip() or "high"
    cfg["autoCreateOnOutage"] = bool(body.get("autoCreateOnOutage", cfg.get("autoCreateOnOutage", True)))
    cfg["autoResolveOnRecovery"] = bool(body.get("autoResolveOnRecovery", cfg.get("autoResolveOnRecovery", True)))
    cfg["deduplicateOpen"] = bool(body.get("deduplicateOpen", cfg.get("deduplicateOpen", True)))
    saved["v48Ticketing"] = cfg
    return get_ticketing_config(saved)


def _http_json(url: str, method: str = "GET", headers: dict[str, str] | None = None, payload: dict[str, Any] | None = None, timeout: int = 10) -> tuple[int, Any]:
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    req = urllib.request.Request(url, data=data, method=method)
    req.add_header("Accept", "application/json")
    if data is not None:
        req.add_header("Content-Type", "application/json")
    for k, v in (headers or {}).items():
        req.add_header(k, v)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            txt = resp.read().decode("utf-8", errors="replace")
            try:
                return resp.status, json.loads(txt) if txt else {}
            except Exception:
                return resp.status, {"raw": txt[:400]}
    except urllib.error.HTTPError as e:
        body = ""
        try:
            body = e.read().decode("utf-8", errors="replace")[:400]
        except Exception:
            pass
        raise RuntimeError(f"HTTP {e.code}: {body or e.reason}") from e
    except Exception as e:
        raise RuntimeError(str(e)) from e


def _ticketing_auth_headers(cfg: dict[str, Any]) -> dict[str, str]:
    prov = str(cfg.get("provider") or "zendesk").lower()
    email = str(cfg.get("email") or "").strip()
    token = _resolve_secret(str(cfg.get("apiToken") or ""))
    if prov == "zendesk":
        b64 = base64.b64encode(f"{email}/token:{token}".encode("utf-8")).decode("ascii")
        return {"Authorization": f"Basic {b64}"}
    if prov == "jira":
        b64 = base64.b64encode(f"{email}:{token}".encode("utf-8")).decode("ascii")
        return {"Authorization": f"Basic {b64}"}
    if prov == "zoho":
        hdr = {"Authorization": f"Zoho-oauthtoken {token}"}
        if cfg.get("projectKey"):
            hdr["orgId"] = str(cfg.get("projectKey"))
        return hdr
    # zammad
    return {"Authorization": f"Token token={token}"}


def test_ticketing_connection(saved: dict[str, Any]) -> dict[str, Any]:
    cfg = (saved or {}).get("v48Ticketing") or {}
    base = str(cfg.get("baseUrl") or "").rstrip("/")
    prov = str(cfg.get("provider") or "zendesk").lower()
    if not base:
        raise ValueError("Ticketing Base URL is required")
    hdrs = _ticketing_auth_headers(cfg)
    if prov == "zendesk":
        url = f"{base}/api/v2/users/me.json"
    elif prov == "jira":
        url = f"{base}/rest/api/3/myself"
    elif prov == "zoho":
        url = f"{base}/api/v1/departments"
    else:
        url = f"{base}/api/v1/users/me"
    status, data = _http_json(url, "GET", hdrs)
    who = ""
    if isinstance(data, dict):
        who = str(
            (data.get("user") or {}).get("email")
            or data.get("displayName")
            or data.get("email")
            or data.get("login")
            or "Connected"
        )
    return {"ok": True, "provider": prov, "status": status, "identity": who}


def list_psa_tickets(data_dir: Path) -> list[dict[str, Any]]:
    return _load_tickets(data_dir)


def create_psa_ticket(
    saved: dict[str, Any],
    data_dir: Path,
    subject: str,
    description: str,
    node_id: str = "",
    node_ip: str = "",
    priority: str = "",
    source: str = "manual",
) -> dict[str, Any]:
    cfg = (saved or {}).get("v48Ticketing") or {}
    tickets = _load_tickets(data_dir)
    subj = str(subject or "LAN NOC Alert").strip()[:160]
    desc = str(description or "").strip()[:4000]
    prio = str(priority or cfg.get("defaultPriority") or "high").strip().lower()
    prov = str(cfg.get("provider") or "zendesk").lower()

    # Deduplicate open ticket for same node + subject
    if cfg.get("deduplicateOpen", True) and (node_id or node_ip):
        for tk in tickets:
            if tk.get("status") == "open" and (
                (node_id and tk.get("nodeId") == node_id) or (node_ip and tk.get("nodeIp") == node_ip)
            ) and tk.get("subject") == subj:
                tk["hitCount"] = int(tk.get("hitCount") or 1) + 1
                tk["updatedAt"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
                _save_tickets(data_dir, tickets)
                return {"ok": True, "deduplicated": True, "ticket": tk}

    remote_id = ""
    remote_url = ""
    remote_note = "Logged locally (ticketing integration disabled)"

    if cfg.get("enabled") and cfg.get("baseUrl") and cfg.get("apiToken"):
        base = str(cfg.get("baseUrl")).rstrip("/")
        hdrs = _ticketing_auth_headers(cfg)
        try:
            if prov == "zendesk":
                _, res = _http_json(
                    f"{base}/api/v2/tickets.json",
                    "POST",
                    hdrs,
                    {"ticket": {"subject": subj, "comment": {"body": desc}, "priority": prio, "tags": ["lan-noc", source]}},
                )
                tid = str((res.get("ticket") or {}).get("id") or "")
                remote_id = tid
                remote_url = f"{base}/agent/tickets/{tid}" if tid else ""
            elif prov == "jira":
                _, res = _http_json(
                    f"{base}/rest/api/3/issue",
                    "POST",
                    hdrs,
                    {
                        "fields": {
                            "project": {"key": str(cfg.get("projectKey") or "NOC")},
                            "summary": subj,
                            "description": {
                                "type": "doc",
                                "version": 1,
                                "content": [{"type": "paragraph", "content": [{"type": "text", "text": desc or subj}]}],
                            },
                            "issuetype": {"name": str(cfg.get("issueType") or "Incident")},
                        }
                    },
                )
                key = str(res.get("key") or res.get("id") or "")
                remote_id = key
                remote_url = f"{base}/browse/{key}" if key else ""
            elif prov == "zoho":
                _, res = _http_json(
                    f"{base}/api/v1/tickets",
                    "POST",
                    hdrs,
                    {
                        "subject": subj,
                        "description": desc,
                        "departmentId": str(cfg.get("projectKey") or ""),
                        "priority": prio.capitalize(),
                    },
                )
                tid = str(res.get("id") or res.get("ticketNumber") or "")
                remote_id = tid
                remote_url = str(res.get("webUrl") or "")
            else:  # zammad
                _, res = _http_json(
                    f"{base}/api/v1/tickets",
                    "POST",
                    hdrs,
                    {
                        "title": subj,
                        "group": str(cfg.get("projectKey") or "Users"),
                        "customer": str(cfg.get("email") or "noc@local"),
                        "article": {"subject": subj, "body": desc or subj, "type": "note", "internal": False},
                    },
                )
                tid = str(res.get("id") or "")
                remote_id = tid
                remote_url = f"{base}/#ticket/zoom/{tid}" if tid else ""
            remote_note = f"Created in {prov} (#{remote_id})"
        except Exception as exc:
            remote_note = f"Remote API error ({prov}): {exc}"

    now_iso = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    tk = {
        "id": "tk_" + secrets.token_hex(4),
        "provider": prov,
        "remoteId": remote_id,
        "remoteUrl": remote_url,
        "subject": subj,
        "description": desc,
        "nodeId": str(node_id or ""),
        "nodeIp": str(node_ip or ""),
        "priority": prio,
        "source": source,
        "status": "open",
        "hitCount": 1,
        "note": remote_note,
        "createdAt": now_iso,
        "updatedAt": now_iso,
    }
    tickets.insert(0, tk)
    _save_tickets(data_dir, tickets)
    return {"ok": True, "deduplicated": False, "ticket": tk}


def resolve_ticket(saved: dict[str, Any], data_dir: Path, ticket_id: str, resolution_note: str = "Resolved by LAN NOC") -> dict[str, Any]:
    cfg = (saved or {}).get("v48Ticketing") or {}
    tickets = _load_tickets(data_dir)
    target = next((x for x in tickets if x.get("id") == ticket_id), None)
    if not target:
        raise ValueError("Ticket not found")
    target["status"] = "resolved"
    target["resolvedAt"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    target["resolutionNote"] = str(resolution_note or "Resolved")

    if cfg.get("enabled") and target.get("remoteId") and cfg.get("baseUrl") and cfg.get("apiToken"):
        base = str(cfg.get("baseUrl")).rstrip("/")
        prov = str(target.get("provider") or cfg.get("provider") or "zendesk").lower()
        hdrs = _ticketing_auth_headers(cfg)
        rid = str(target.get("remoteId"))
        try:
            if prov == "zendesk":
                _http_json(f"{base}/api/v2/tickets/{rid}.json", "PUT", hdrs, {"ticket": {"status": "solved", "comment": {"body": target["resolutionNote"]}}})
            elif prov == "zammad":
                _http_json(f"{base}/api/v1/tickets/{rid}", "PUT", hdrs, {"state": "closed"})
            elif prov == "zoho":
                _http_json(f"{base}/api/v1/tickets/{rid}", "PATCH", hdrs, {"status": "Closed"})
        except Exception as exc:
            target["note"] = f"Resolved locally; remote update failed: {exc}"

    _save_tickets(data_dir, tickets)
    return {"ok": True, "ticket": target}


# ── 3. IT Glue MSP Documentation Integration ─────────────────────────────────

ITGLUE_REGIONS: dict[str, tuple[str, str]] = {
    "us": ("https://api.itglue.com", "https://app.itglue.com"),
    "eu": ("https://api.eu.itglue.com", "https://app.eu.itglue.com"),
    "au": ("https://api.au.itglue.com", "https://app.au.itglue.com"),
}


def _itglue_links_path(data_dir: Path) -> Path:
    return Path(data_dir) / "v48_itglue_links.json"


def get_itglue_config(saved: dict[str, Any], data_dir: Path) -> dict[str, Any]:
    raw = (saved or {}).get("v48ItGlue")
    cfg = raw if isinstance(raw, dict) else {}
    links = get_itglue_links(data_dir)
    return {
        "enabled": bool(cfg.get("enabled", False)),
        "region": str(cfg.get("region") or "eu"),
        "apiKeyMasked": _mask(str(cfg.get("apiKey") or "")),
        "hasKey": bool(cfg.get("apiKey")),
        "organizationId": str(cfg.get("organizationId") or ""),
        "organizationName": str(cfg.get("organizationName") or ""),
        "syncIntervalMin": int(cfg.get("syncIntervalMin") or 60),
        "syncDevices": bool(cfg.get("syncDevices", True)),
        "syncVlans": bool(cfg.get("syncVlans", True)),
        "syncSsl": bool(cfg.get("syncSsl", True)),
        "syncTopologySvg": bool(cfg.get("syncTopologySvg", True)),
        "lastSyncAt": str(cfg.get("lastSyncAt") or ""),
        "lastSyncSummary": str(cfg.get("lastSyncSummary") or ""),
        "linkedCount": len(links),
    }


def save_itglue_config(saved: dict[str, Any], data_dir: Path, body: dict[str, Any]) -> dict[str, Any]:
    cur = (saved or {}).get("v48ItGlue")
    cfg = dict(cur) if isinstance(cur, dict) else {}
    reg = str(body.get("region") or cfg.get("region") or "eu").strip().lower()
    if reg not in ITGLUE_REGIONS:
        reg = "eu"
    cfg["enabled"] = bool(body.get("enabled", cfg.get("enabled", False)))
    cfg["region"] = reg
    new_key = str(body.get("apiKey") or "").strip()
    if new_key and not new_key.startswith("••"):
        cfg["apiKey"] = new_key
    cfg["organizationId"] = str(body.get("organizationId") if "organizationId" in body else cfg.get("organizationId", "")).strip()
    cfg["organizationName"] = str(body.get("organizationName") if "organizationName" in body else cfg.get("organizationName", "")).strip()
    cfg["syncIntervalMin"] = max(5, min(1440, int(body.get("syncIntervalMin") or cfg.get("syncIntervalMin") or 60)))
    for k in ("syncDevices", "syncVlans", "syncSsl", "syncTopologySvg"):
        if k in body:
            cfg[k] = bool(body.get(k))
    saved["v48ItGlue"] = cfg
    return get_itglue_config(saved, data_dir)


def get_itglue_links(data_dir: Path) -> dict[str, dict[str, Any]]:
    p = _itglue_links_path(data_dir)
    if not p.is_file():
        return {}
    try:
        j = json.loads(p.read_text(encoding="utf-8"))
        return j if isinstance(j, dict) else {}
    except Exception:
        return {}


def test_itglue_connection(saved: dict[str, Any]) -> dict[str, Any]:
    cfg = (saved or {}).get("v48ItGlue") or {}
    key = _resolve_secret(str(cfg.get("apiKey") or ""))
    if not key:
        raise ValueError("IT Glue API key is required")
    api_base, _ = ITGLUE_REGIONS.get(str(cfg.get("region") or "eu"), ITGLUE_REGIONS["eu"])
    org_id = str(cfg.get("organizationId") or "").strip()
    url = f"{api_base}/organizations/{org_id}" if org_id else f"{api_base}/organizations?page[size]=10"
    hdrs = {"x-api-key": key, "Content-Type": "application/vnd.api+json"}
    status, data = _http_json(url, "GET", hdrs)
    orgs = []
    raw_data = data.get("data") if isinstance(data, dict) else None
    if isinstance(raw_data, list):
        for o in raw_data[:10]:
            orgs.append({"id": str(o.get("id") or ""), "name": str((o.get("attributes") or {}).get("name") or "")})
    elif isinstance(raw_data, dict):
        orgs.append({"id": str(raw_data.get("id") or ""), "name": str((raw_data.get("attributes") or {}).get("name") or "")})
    return {"ok": True, "status": status, "organizations": orgs}


def sync_itglue(saved: dict[str, Any], topology: dict[str, Any], data_dir: Path, dry_run: bool = False) -> dict[str, Any]:
    cfg = (saved or {}).get("v48ItGlue") or {}
    nodes = (topology or {}).get("nodes") or []
    reg = str(cfg.get("region") or "eu")
    api_base, app_base = ITGLUE_REGIONS.get(reg, ITGLUE_REGIONS["eu"])
    org_id = str(cfg.get("organizationId") or "").strip()
    key = _resolve_secret(str(cfg.get("apiKey") or ""))

    assets = (saved or {}).get("v40Assets") or {}
    ssl_targets = (saved or {}).get("v42SslTargets") or []
    vlans = sorted({str(n.get("vlan")) for n in nodes if n.get("vlan")})

    synced = 0
    errors: list[str] = []
    links = get_itglue_links(data_dir)
    preview: list[dict[str, Any]] = []

    for n in nodes:
        nid = str(n.get("id") or "")
        label = str(n.get("label") or nid or "Device")
        ip = str(n.get("ip") or "")
        mac = str(n.get("mac") or "")
        asset = assets.get(nid) if isinstance(assets, dict) else {}
        serial = str((asset or {}).get("serial") or n.get("serial") or "")
        item = {
            "nodeId": nid,
            "name": label,
            "ip": ip,
            "mac": mac,
            "serial": serial,
            "vendor": str(n.get("vendor") or ""),
            "vlan": str(n.get("vlan") or ""),
        }
        preview.append(item)

        if not dry_run and key and org_id and cfg.get("syncDevices", True):
            hdrs = {"x-api-key": key, "Content-Type": "application/vnd.api+json"}
            payload = {
                "data": {
                    "type": "configurations",
                    "attributes": {
                        "name": label,
                        "primary-ip": ip or None,
                        "mac-address": mac or None,
                        "serial-number": serial or None,
                        "notes": f"Synced from LAN NOC (Node ID: {nid}, VLAN: {n.get('vlan') or '-'})",
                    },
                }
            }
            try:
                existing_id = str((links.get(nid) or {}).get("itglueId") or "")
                if existing_id:
                    _, res = _http_json(f"{api_base}/organizations/{org_id}/relationships/configurations/{existing_id}", "PATCH", hdrs, payload)
                else:
                    _, res = _http_json(f"{api_base}/organizations/{org_id}/relationships/configurations", "POST", hdrs, payload)
                cid = str((res.get("data") or {}).get("id") or existing_id)
                if cid:
                    links[nid] = {
                        "itglueId": cid,
                        "name": label,
                        "url": f"{app_base}/{org_id}/configurations/{cid}",
                        "syncedAt": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                    }
                    synced += 1
            except Exception as exc:
                errors.append(f"{label}: {exc}")

    if not dry_run:
        _itglue_links_path(data_dir).write_text(json.dumps(links, indent=2), encoding="utf-8")
        if isinstance(saved.get("v48ItGlue"), dict):
            saved["v48ItGlue"]["lastSyncAt"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
            saved["v48ItGlue"]["lastSyncSummary"] = f"{synced}/{len(nodes)} devices · {len(vlans)} VLANs · {len(ssl_targets)} SSL targets"

    return {
        "ok": len(errors) == 0,
        "dryRun": dry_run,
        "deviceCount": len(nodes),
        "syncedCount": synced,
        "vlanCount": len(vlans),
        "sslCount": len(ssl_targets),
        "errors": errors[:15],
        "preview": preview[:30],
        "links": links,
    }


# ============================================================================
# LAN NOC Phase 13 — Zero-Trust Outbound Remote Network Probe Hub (Probe-Only, No RMM).
#   Supports:
#     - Short-lived enrollment tokens (`lnen_*`, 15 min TTL, single-use)
#     - Per-probe bearer tokens (`lncp_*`, stored SHA-256 hashed on disk) with instant revocation
#     - Outbound-only HTTPS/HTTP host discovery reports from CGNAT / branch sites
#     - Matching remote hosts against topology + 1-click Import Unmatched Devices onto the map
# ============================================================================

PROBE_STORE_FILE = "v52_remote_probes.json"


def _norm_mac(val: Any) -> str:
    s = re.sub(r"[^0-9A-Fa-f]", "", str(val or ""))
    if len(s) != 12:
        return ""
    return ":".join(s.upper()[i:i + 2] for i in range(0, 12, 2))


def _hash_token(raw: str) -> str:
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _load_store(data_dir: Path) -> dict[str, Any]:
    p = data_dir / PROBE_STORE_FILE
    if p.exists():
        try:
            d = json.loads(p.read_text(encoding="utf-8"))
            if isinstance(d, dict):
                d.setdefault("probes", [])
                d.setdefault("enrollTokens", [])
                return d
        except Exception:
            pass
    return {"probes": [], "enrollTokens": []}


def _save_store(data_dir: Path, store: dict[str, Any]) -> None:
    p = data_dir / PROBE_STORE_FILE
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(store, indent=2), encoding="utf-8")


def _prune_enroll_tokens(store: dict[str, Any], now_ts: float) -> None:
    store["enrollTokens"] = [
        t for t in (store.get("enrollTokens") or [])
        if isinstance(t, dict) and not t.get("used") and float(t.get("expiresAt") or 0) > now_ts
    ][-20:]


def create_enrollment_token(
    data_dir: Path,
    *,
    site_name: str = "",
    subnet: str = "",
    ttl_sec: int = 900,
) -> dict[str, Any]:
    store = _load_store(data_dir)
    now_ts = time.time()
    _prune_enroll_tokens(store, now_ts)
    ttl = max(60, min(86400, int(ttl_sec or 900)))
    raw = "lnen_" + secrets.token_hex(16)
    rec = {
        "id": "etok_" + secrets.token_hex(4),
        "tokenHash": _hash_token(raw),
        "tokenPrefix": raw[:12],
        "siteName": str(site_name or "").strip()[:64],
        "subnet": str(subnet or "").strip()[:32],
        "createdAt": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(now_ts)),
        "expiresAt": now_ts + ttl,
        "ttlSec": ttl,
        "used": False,
    }
    store["enrollTokens"].append(rec)
    _save_store(data_dir, store)
    return {
        "ok": True,
        "enrollToken": raw,
        "siteName": rec["siteName"],
        "subnet": rec["subnet"],
        "expiresInSec": ttl,
    }


def register_probe(data_dir: Path, body: dict[str, Any], source_ip: str = "") -> dict[str, Any]:
    raw_enroll = str(body.get("enrollToken") or "").strip()
    if not raw_enroll:
        raise ValueError("enrollToken is required")
    store = _load_store(data_dir)
    now_ts = time.time()
    ehash = _hash_token(raw_enroll)
    matched_tok = None
    for t in (store.get("enrollTokens") or []):
        if isinstance(t, dict) and not t.get("used") and float(t.get("expiresAt") or 0) > now_ts:
            if hmac.compare_digest(str(t.get("tokenHash") or ""), ehash):
                matched_tok = t
                break
    if not matched_tok:
        raise PermissionError("Invalid or expired enrollment token")

    matched_tok["used"] = True
    _prune_enroll_tokens(store, now_ts)

    probe_id = "probe_" + secrets.token_hex(4)
    raw_probe_tok = "lncp_" + secrets.token_hex(24)
    site_name = str(body.get("siteName") or matched_tok.get("siteName") or "").strip()[:64]
    subnet = str(body.get("subnet") or matched_tok.get("subnet") or "").strip()[:32]
    name = str(body.get("name") or body.get("hostname") or probe_id).strip()[:64]
    now_iso = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(now_ts))

    probe_rec = {
        "id": probe_id,
        "name": name,
        "hostname": str(body.get("hostname") or name).strip()[:64],
        "siteName": site_name,
        "subnet": subnet,
        "os": str(body.get("os") or "").strip()[:64],
        "agentVersion": str(body.get("agentVersion") or "1.0.0-probe").strip()[:32],
        "tokenHash": _hash_token(raw_probe_tok),
        "tokenPrefix": raw_probe_tok[:12],
        "enrolledAt": now_iso,
        "lastSeen": now_iso,
        "lastSeenTs": now_ts,
        "sourceIp": source_ip,
        "revoked": False,
        "hostCount": 0,
        "onlineCount": 0,
        "matchedCount": 0,
        "unmatchedHosts": [],
        "scanDurationMs": 0,
    }
    store["probes"].append(probe_rec)
    _save_store(data_dir, store)
    return {
        "ok": True,
        "probeId": probe_id,
        "token": raw_probe_tok,
        "siteName": site_name,
        "subnet": subnet,
    }


def authenticate_probe(data_dir: Path, bearer_token: str) -> dict[str, Any] | None:
    tok = str(bearer_token or "").strip()
    if not tok:
        return None
    thash = _hash_token(tok)
    store = _load_store(data_dir)
    for p in (store.get("probes") or []):
        if isinstance(p, dict) and not p.get("revoked"):
            if hmac.compare_digest(str(p.get("tokenHash") or ""), thash):
                return p
    return None


def _infer_host_category(hostname: str, open_ports: list[int]) -> str:
    h = str(hostname or "").lower()
    ps = set(int(x) for x in (open_ports or []) if str(x).isdigit())
    if any(k in h for k in ("router", "gw", "gateway", "fw", "opnsense", "pfsense", "usg", "mikrotik")):
        return "router"
    if any(k in h for k in ("switch", "sw-", "sw0", "gs19", "crs")):
        return "switch"
    if any(k in h for k in ("ap-", "wap", "unifi", "wax", "nwa", "mesh")):
        return "ap"
    if 9100 in ps or any(k in h for k in ("printer", "prusa", "epson", "hp-")):
        return "iot"
    if 3389 in ps or any(k in h for k in ("desktop", "laptop", "pc-", "win-")):
        return "pc"
    if any(p in ps for p in (22, 445, 8006, 8080, 8443)) or any(k in h for k in ("nas", "srv", "server", "proxmox", "truenas", "pi")):
        return "server"
    return "unknown"


def ingest_probe_report(
    data_dir: Path,
    topo: dict[str, Any],
    probe_id: str,
    body: dict[str, Any],
    now_iso: str,
    source_ip: str = "",
) -> dict[str, Any]:
    store = _load_store(data_dir)
    probe = next((p for p in (store.get("probes") or []) if isinstance(p, dict) and p.get("id") == probe_id), None)
    if not probe or probe.get("revoked"):
        raise PermissionError("Probe not found or revoked")

    hosts = [h for h in (body.get("hosts") or []) if isinstance(h, dict)][:512]
    nodes = topo.setdefault("nodes", [])
    by_mac: dict[str, dict[str, Any]] = {}
    by_ip: dict[str, dict[str, Any]] = {}
    for n in nodes:
        if not isinstance(n, dict):
            continue
        for m in [n.get("mac"), *(n.get("macs") or [])]:
            nm = _norm_mac(m)
            if nm:
                by_mac[nm] = n
        for ip in (n.get("ips") or []):
            by_ip[str(ip).strip()] = n

    matched = 0
    unmatched_hosts: list[dict[str, Any]] = []
    online_count = 0
    # A site set in LAN NOC (probe page) wins over the one the probe was installed with.
    if probe.get("siteSet"):
        site_name = str(probe.get("siteName") or "").strip()[:64]
    else:
        site_name = str(body.get("siteName") or probe.get("siteName") or "").strip()[:64]
    subnet = str(body.get("subnet") or probe.get("subnet") or "").strip()[:32]

    for h in hosts:
        ip = str(h.get("ip") or "").strip()
        mac = _norm_mac(h.get("mac"))
        if not ip and not mac:
            continue
        is_up = bool(h.get("online", True))
        if is_up:
            online_count += 1
        target = (by_mac.get(mac) if mac else None) or (by_ip.get(ip) if ip else None)
        if target is not None:
            matched += 1
            target["online"] = is_up
            if is_up:
                target["lastSeen"] = now_iso
            if h.get("pingMs") is not None:
                target["pingMs"] = h["pingMs"]
            if mac and not target.get("mac"):
                target["mac"] = mac
            target["remoteProbe"] = {
                "probeId": probe_id,
                "probeName": probe.get("name") or probe_id,
                "siteName": site_name,
                "subnet": subnet,
                "syncedAt": now_iso,
            }
        else:
            unmatched_hosts.append({
                "ip": ip,
                "mac": mac,
                "hostname": str(h.get("hostname") or "").strip()[:64],
                "online": is_up,
                "pingMs": h.get("pingMs"),
                "openPorts": [int(x) for x in (h.get("openPorts") or []) if str(x).isdigit()][:16],
            })

    now_ts = time.time()
    probe["lastSeen"] = now_iso
    probe["lastSeenTs"] = now_ts
    probe["sourceIp"] = source_ip or probe.get("sourceIp") or ""
    if subnet:
        probe["subnet"] = subnet
    if site_name:
        probe["siteName"] = site_name
    if body.get("agentVersion"):
        probe["agentVersion"] = str(body["agentVersion"])[:32]
    probe["scanDurationMs"] = int(body.get("scanDurationMs") or 0)
    probe["hostCount"] = len(hosts)
    probe["onlineCount"] = online_count
    probe["matchedCount"] = matched
    probe["unmatchedHosts"] = unmatched_hosts[:256]
    _save_store(data_dir, store)

    return {
        "ok": True,
        "probeId": probe_id,
        "hostCount": len(hosts),
        "onlineCount": online_count,
        "matched": matched,
        "unmatched": len(unmatched_hosts),
    }


def import_probe_hosts(data_dir: Path, topo: dict[str, Any], probe_id: str, now_iso: str) -> dict[str, Any]:
    store = _load_store(data_dir)
    probe = next((p for p in (store.get("probes") or []) if isinstance(p, dict) and p.get("id") == probe_id), None)
    if not probe:
        raise ValueError("Probe not found")

    nodes = topo.setdefault("nodes", [])
    links = topo.setdefault("links", [])
    existing_ids = {str(n.get("id") or "") for n in nodes if isinstance(n, dict)}
    by_mac: dict[str, dict[str, Any]] = {}
    by_ip: dict[str, dict[str, Any]] = {}
    primary_gw: str | None = None
    for n in nodes:
        if not isinstance(n, dict):
            continue
        nid = str(n.get("id") or "")
        if primary_gw is None and str(n.get("category") or "").lower() == "router":
            primary_gw = nid
        for m in [n.get("mac"), *(n.get("macs") or [])]:
            nm = _norm_mac(m)
            if nm:
                by_mac[nm] = n
        for ip in (n.get("ips") or []):
            by_ip[str(ip).strip()] = n

    site_name = str(probe.get("siteName") or "")
    site_sfx = f" ({site_name})" if site_name else ""
    subnet = str(probe.get("subnet") or "")
    # Ensure a site hub node for this remote probe so imported hosts group cleanly instead of cluttering main router
    hub_id = f"rprobe-{probe_id}"
    if hub_id not in existing_ids and (probe.get("unmatchedHosts") or []):
        existing_ids.add(hub_id)
        nodes.append({
            "id": hub_id,
            "label": f"{probe.get('name') or 'Remote Probe'}{site_sfx}",
            "category": "router",
            "site": site_name,
            "ips": [],
            "vendor": "LAN NOC Remote Probe",
            "online": True,
            "lastSeen": now_iso,
            "discoveredAt": now_iso,
            "source": "remote-probe",
            "notes": f"Remote Network Probe · {subnet}" if subnet else "Remote Network Probe",
            "x": 220,
            "y": 980,
            "remoteProbe": {"probeId": probe_id, "probeName": probe.get("name"), "siteName": site_name, "subnet": subnet, "isHub": True},
        })
        if primary_gw and primary_gw != hub_id:
            links.append({
                "id": f"rprobe-link-{primary_gw}-{hub_id}",
                "from": primary_gw,
                "to": hub_id,
                "type": "s2s-vpn",
                "label": f"Remote Probe{site_sfx}",
                "confirmed": False,
                "source": "remote-probe",
            })

    imported = 0
    matched = 0
    for h in list(probe.get("unmatchedHosts") or []):
        ip = str(h.get("ip") or "").strip()
        mac = _norm_mac(h.get("mac"))
        if (mac and mac in by_mac) or (ip and ip in by_ip):
            matched += 1
            continue
        hname = str(h.get("hostname") or "").strip()
        slug = re.sub(r"[^a-z0-9]+", "-", (hname or ip or mac or "host").lower()).strip("-")[:24] or "host"
        new_id = f"rp-{probe_id[-4:]}-{slug}"
        c = 1
        while new_id in existing_ids:
            c += 1
            new_id = f"rp-{probe_id[-4:]}-{slug}-{c}"
        existing_ids.add(new_id)
        cat = _infer_host_category(hname, h.get("openPorts") or [])
        new_node: dict[str, Any] = {
            "id": new_id,
            "label": hname or ip or mac or "Remote Device",
            "category": cat,
            "site": site_name,
            "ips": [ip] if ip else [],
            "mac": mac,
            "macs": [mac] if mac else [],
            "ports": h.get("openPorts") or [],
            "online": bool(h.get("online", True)),
            "pingMs": h.get("pingMs"),
            "lastSeen": now_iso if h.get("online", True) else None,
            "discoveredAt": now_iso,
            "source": "remote-probe",
            "notes": f"Discovered by Remote Probe '{probe.get('name')}'{site_sfx}",
            "x": 240 + (imported % 6) * 190,
            "y": 1120 + (imported // 6) * 115,
            "remoteProbe": {"probeId": probe_id, "probeName": probe.get("name"), "siteName": site_name, "subnet": subnet, "syncedAt": now_iso},
        }
        nodes.append(new_node)
        if mac:
            by_mac[mac] = new_node
        if ip:
            by_ip[ip] = new_node
        links.append({
            "id": f"rprobe-{hub_id}-{new_id}",
            "from": hub_id,
            "to": new_id,
            "type": "lan",
            "label": site_name,
            "confirmed": False,
            "source": "remote-probe",
        })
        imported += 1

    probe["unmatchedHosts"] = []
    probe["matchedCount"] = int(probe.get("matchedCount") or 0) + imported + matched
    _save_store(data_dir, store)
    return {"ok": True, "probeId": probe_id, "imported": imported, "matched": matched}


def list_probes(data_dir: Path) -> dict[str, Any]:
    store = _load_store(data_dir)
    now_ts = time.time()
    _prune_enroll_tokens(store, now_ts)
    probes_out = []
    for p in (store.get("probes") or []):
        if not isinstance(p, dict):
            continue
        last_ts = float(p.get("lastSeenTs") or 0)
        unmatched = p.get("unmatchedHosts") or []
        probes_out.append({
            "id": p.get("id"),
            "name": p.get("name"),
            "hostname": p.get("hostname"),
            "siteName": p.get("siteName"),
            "subnet": p.get("subnet"),
            "os": p.get("os"),
            "agentVersion": p.get("agentVersion"),
            "tokenPrefix": p.get("tokenPrefix"),
            "enrolledAt": p.get("enrolledAt"),
            "lastSeen": p.get("lastSeen"),
            "sourceIp": p.get("sourceIp"),
            "revoked": bool(p.get("revoked")),
            "online": (not p.get("revoked")) and (now_ts - last_ts) < 300,
            "hostCount": int(p.get("hostCount") or 0),
            "onlineCount": int(p.get("onlineCount") or 0),
            "matchedCount": int(p.get("matchedCount") or 0),
            "unmatchedCount": len(unmatched),
            "unmatchedSample": unmatched[:5],
            "scanDurationMs": int(p.get("scanDurationMs") or 0),
            "notes": str(p.get("notes") or ""),
            "customerId": str(p.get("customerId") or ""),
        })
    active_tokens = [
        {
            "id": t.get("id"),
            "tokenPrefix": t.get("tokenPrefix"),
            "siteName": t.get("siteName"),
            "subnet": t.get("subnet"),
            "expiresInSec": max(0, int(float(t.get("expiresAt") or 0) - now_ts)),
        }
        for t in (store.get("enrollTokens") or [])
    ]
    return {"ok": True, "probes": probes_out, "activeEnrollTokens": active_tokens}


def update_probe(data_dir: Path, probe_id: str, body: dict[str, Any]) -> dict[str, Any]:
    """Set a probe's site and notes from the probe page. The site then stays, whatever the probe reports."""
    pid = str(probe_id or "").strip()
    if not pid:
        raise ValueError("probeId is required")
    store = _load_store(data_dir)
    for p in (store.get("probes") or []):
        if isinstance(p, dict) and p.get("id") == pid:
            if "siteName" in body:
                p["siteName"] = str(body.get("siteName") or "").strip()[:64]
                p["siteSet"] = True
            if "notes" in body:
                p["notes"] = str(body.get("notes") or "")[:4000]
            if "customerId" in body:
                p["customerId"] = str(body.get("customerId") or "").strip()[:64]
            _save_store(data_dir, store)
            return {"ok": True, "probeId": pid, "siteName": p.get("siteName") or "", "notes": p.get("notes") or "",
                    "customerId": p.get("customerId") or ""}
    raise ValueError("Probe not found")


def revoke_probe(data_dir: Path, probe_id: str, delete: bool = False) -> dict[str, Any]:
    pid = str(probe_id or "").strip()
    if not pid:
        raise ValueError("probeId is required")
    store = _load_store(data_dir)
    if delete:
        before = len(store.get("probes") or [])
        store["probes"] = [p for p in (store.get("probes") or []) if not (isinstance(p, dict) and p.get("id") == pid)]
        _save_store(data_dir, store)
        return {"ok": True, "deleted": before - len(store["probes"])}
    found = False
    for p in (store.get("probes") or []):
        if isinstance(p, dict) and p.get("id") == pid:
            p["revoked"] = True
            found = True
            break
    if not found:
        raise ValueError("Probe not found")
    _save_store(data_dir, store)
    return {"ok": True, "probeId": pid, "revoked": True}


# ── LAN NOC "NetBrain" — Edge NPU Device Fingerprinter & Cluster Anomaly Radar ─

def get_netbrain_config(saved: dict[str, Any]) -> dict[str, Any]:
    nb = saved.get("v52NetBrain") if isinstance(saved.get("v52NetBrain"), dict) else {}
    return {
        # On unless switched off in Settings > Local AI & Copilot (the Audit card was always shown before).
        "enabled": bool(nb.get("enabled", True)),
        "sidecarUrl": str(nb.get("sidecarUrl") or "").strip(),
        "minConfidence": max(30, min(99, int(nb.get("minConfidence") or 60))),
    }


def save_netbrain_config(saved: dict[str, Any], body: dict[str, Any]) -> dict[str, Any]:
    cur = get_netbrain_config(saved)
    if "enabled" in body:
        cur["enabled"] = bool(body.get("enabled"))
    if "sidecarUrl" in body:
        cur["sidecarUrl"] = str(body.get("sidecarUrl") or "").strip().rstrip("/")
    if "minConfidence" in body:
        cur["minConfidence"] = max(30, min(99, int(body.get("minConfidence") or 60)))
    saved["v52NetBrain"] = cur
    return {"ok": True, "config": cur}


def _classify_device_local(node: dict[str, Any]) -> dict[str, Any] | None:
    """Lightweight INT8-compatible feature classifier for unknown / randomized-MAC devices."""
    cat = str(node.get("category") or "unknown").lower()
    mac_info = node.get("macInfo") if isinstance(node.get("macInfo"), dict) else {}
    is_rand = bool(mac_info.get("isRand"))
    if cat not in ("unknown", "") and not is_rand:
        return None

    ports: set[int] = set()
    for p in (node.get("ports") or []):
        if isinstance(p, int):
            ports.add(p)
        elif isinstance(p, dict) and str(p.get("port") or "").isdigit():
            ports.add(int(p["port"]))
        elif str(p).isdigit():
            ports.add(int(p))

    blob = f"{node.get('label') or ''} {node.get('vendor') or ''} {mac_info.get('company') or ''}".lower()
    scores: dict[str, tuple[int, list[str]]] = {}

    def _vote(c: str, pts: int, reason: str) -> None:
        cur_p, cur_r = scores.get(c, (0, []))
        scores[c] = (cur_p + pts, cur_r + [reason])

    if ports & {8006, 9090, 32400, 8096, 8123, 5432, 3306, 2049}:
        _vote("server", 72, f"Server ports {sorted(ports & {8006, 9090, 32400, 8096, 8123, 5432, 3306, 2049})}")
    if 22 in ports and (80 in ports or 443 in ports or 445 in ports):
        _vote("server", 45, "SSH + Web/SMB")
    if 3389 in ports or 5900 in ports:
        _vote("pc", 70, "RDP/VNC remote desktop port")
    if 9100 in ports or 631 in ports:
        _vote("iot", 82, "Printer IPP/RAW port (631/9100)")
    if 554 in ports or 8554 in ports:
        _vote("iot", 78, "RTSP camera stream port")
    if 8008 in ports or 8009 in ports or 8443 in ports and "google" in blob:
        _vote("media", 75, "Chromecast / media port")
    if any(k in blob for k in ("apple", "iphone", "ipad", "pixel", "samsung", "oneplus", "xiaomi")) or (is_rand and not ports):
        _vote("pc", 68 if is_rand else 74, "Randomized MAC / mobile client signature" if is_rand else "Mobile/workstation OUI")
    if any(k in blob for k in ("espressif", "tuya", "shelly", "tasmota", "sonoff", "philips", "hue", "ikea", "prusa")):
        _vote("iot", 85, "IoT / smart-device OUI/hostname")
    if any(k in blob for k in ("raspberry", "orange pi", "rockchip", "armbian", "proxmox", "truenas", "synology", "qnap")):
        _vote("server", 84, "Server / SBC / NAS signature")
    if any(k in blob for k in ("roku", "lg ", "sony", "sonos", "shield", "appletv", "playstation", "xbox", "nintendo")):
        _vote("media", 82, "Media / gaming device signature")
    if any(k in blob for k in ("ubiquiti", "unifi", "zyxel", "mikrotik", "aruba", "cisco", "tp-link", "netgear")):
        _vote("switch" if "switch" in blob or "gs" in blob else "ap", 76, "Network gear OUI")

    if not scores:
        return None
    best_cat, (best_pts, reasons) = max(scores.items(), key=lambda kv: kv[1][0])
    if best_cat == cat:
        return None
    conf = min(97, max(45, best_pts))
    return {
        "nodeId": str(node.get("id") or ""),
        "label": str(node.get("label") or node.get("id") or ""),
        "ip": (node.get("ips") or [""])[0],
        "currentCategory": cat,
        "suggestedCategory": best_cat,
        "confidence": conf,
        "reasons": reasons[:3],
        "randomizedMac": is_rand,
    }


def run_netbrain_analysis(saved: dict[str, Any], topology: dict[str, Any]) -> dict[str, Any]:
    cfg = get_netbrain_config(saved)
    if not cfg["enabled"]:
        return {"ok": True, "disabled": True, "engine": "off", "analyzedNodes": 0, "suggestions": [], "anomalies": []}
    nodes = [n for n in ((topology or {}).get("nodes") or []) if isinstance(n, dict)]
    engine = "local-heuristic"
    suggestions: list[dict[str, Any]] = []
    anomalies: list[dict[str, Any]] = []

    # 1. Try external Edge NPU sidecar (3 TOPS RKNN/ONNX INT8) if configured
    if cfg.get("sidecarUrl"):
        try:
            import urllib.request
            payload = json.dumps({
                "nodes": [
                    {
                        "id": n.get("id"),
                        "label": n.get("label"),
                        "category": n.get("category"),
                        "ips": n.get("ips") or [],
                        "vendor": n.get("vendor") or "",
                        "ports": n.get("ports") or [],
                        "pingMs": n.get("pingMs"),
                        "online": n.get("online"),
                        "critical": bool(n.get("critical")),
                        "isRand": bool((n.get("macInfo") or {}).get("isRand")),
                    }
                    for n in nodes[:256]
                ]
            }).encode("utf-8")
            req = urllib.request.Request(
                f"{cfg['sidecarUrl']}/analyze",
                data=payload,
                headers={"Content-Type": "application/json", "Accept": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=8) as resp:
                ext = json.loads(resp.read().decode("utf-8", errors="replace"))
            if isinstance(ext, dict) and ext.get("ok"):
                suggestions = list(ext.get("suggestions") or [])
                anomalies = list(ext.get("anomalies") or [])
                engine = str(ext.get("engine") or "edge-npu-sidecar")
                return {
                    "ok": True,
                    "engine": engine,
                    "analyzedNodes": len(nodes),
                    "suggestions": [s for s in suggestions if int(s.get("confidence") or 0) >= cfg["minConfidence"]][:30],
                    "anomalies": anomalies[:30],
                    "generatedAt": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                }
        except Exception:
            engine = "local-fallback (sidecar unreachable)"

    # 2. Tier-2 Fallback: Ollama / Local AI when no Edge NPU sidecar responded
    ai_cfg = saved.get("ai") if isinstance(saved.get("ai"), dict) else {}
    if ai_cfg.get("enabled") and str(ai_cfg.get("baseUrl") or "").strip():
        candidates = [
            n for n in nodes
            if (str(n.get("category") or "unknown").lower() in ("unknown", "") or bool((n.get("macInfo") or {}).get("isRand")))
        ][:12]
        if candidates:
            try:
                import urllib.request
                base = str(ai_cfg.get("baseUrl")).rstrip("/")
                model = str(ai_cfg.get("model") or "llama3.2").strip()
                prompt_items = [
                    {
                        "nodeId": n.get("id"),
                        "label": n.get("label"),
                        "ip": (n.get("ips") or [""])[0],
                        "vendor": n.get("vendor") or "",
                        "ports": n.get("ports") or [],
                        "isRand": bool((n.get("macInfo") or {}).get("isRand")),
                    }
                    for n in candidates
                ]
                sys_p = (
                    "You are LAN NOC NetBrain. Classify unknown/randomized-MAC devices into one of: "
                    "router, switch, ap, server, pc, iot, media. Return strict JSON: "
                    '{"suggestions":[{"nodeId":"...","suggestedCategory":"...","confidence":80,"reasons":["..."]}]}'
                )
                body = json.dumps({
                    "model": model,
                    "stream": False,
                    "format": "json",
                    "messages": [
                        {"role": "system", "content": sys_p},
                        {"role": "user", "content": json.dumps(prompt_items)},
                    ],
                }).encode("utf-8")
                hdrs = {"Content-Type": "application/json"}
                if ai_cfg.get("apiKey"):
                    hdrs["Authorization"] = f"Bearer {ai_cfg['apiKey']}"
                ep = f"{base}/api/chat" if not base.endswith("/v1") else f"{base}/chat/completions"
                req = urllib.request.Request(ep, data=body, headers=hdrs, method="POST")
                with urllib.request.urlopen(req, timeout=12) as resp:
                    ai_raw = json.loads(resp.read().decode("utf-8", errors="replace"))
                content = (
                    ((ai_raw.get("message") or {}).get("content"))
                    or (((ai_raw.get("choices") or [{}])[0].get("message") or {}).get("content"))
                    or ""
                )
                parsed_ai = json.loads(content) if content.strip().startswith("{") else {}
                ai_sugs = parsed_ai.get("suggestions") if isinstance(parsed_ai, dict) else []
                valid_cats = {"router", "switch", "ap", "server", "pc", "iot", "media"}
                if isinstance(ai_sugs, list) and ai_sugs:
                    by_id = {str(n.get("id")): n for n in candidates}
                    for s in ai_sugs:
                        if not isinstance(s, dict):
                            continue
                        nid = str(s.get("nodeId") or "")
                        sc = str(s.get("suggestedCategory") or "").lower()
                        if nid in by_id and sc in valid_cats:
                            n = by_id[nid]
                            suggestions.append({
                                "nodeId": nid,
                                "label": str(n.get("label") or nid),
                                "ip": (n.get("ips") or [""])[0],
                                "currentCategory": str(n.get("category") or "unknown"),
                                "suggestedCategory": sc,
                                "confidence": max(50, min(98, int(s.get("confidence") or 78))),
                                "reasons": [str(r) for r in (s.get("reasons") or ["Ollama AI inference"])[:3]],
                                "randomizedMac": bool((n.get("macInfo") or {}).get("isRand")),
                            })
                    if suggestions:
                        engine = f"ollama-ai ({model})"
            except Exception:
                pass

    # 3. Tier-3 Fallback: Local CPU Fingerprinter (fills any remaining nodes)
    seen_ids = {s.get("nodeId") for s in suggestions}
    for n in nodes:
        if str(n.get("id") or "") in seen_ids:
            continue
        sug = _classify_device_local(n)
        if sug and sug["confidence"] >= cfg["minConfidence"]:
            suggestions.append(sug)
    suggestions.sort(key=lambda x: -int(x.get("confidence") or 0))

    # 3. Cluster & Thermal/Latency Anomaly Radar (statistical Z-score + hard thresholds)
    latencies = [float(n["pingMs"]) for n in nodes if isinstance(n.get("pingMs"), (int, float)) and float(n["pingMs"]) > 0]
    mean_lat = (sum(latencies) / len(latencies)) if latencies else 0.0
    std_lat = (sum((x - mean_lat) ** 2 for x in latencies) / len(latencies)) ** 0.5 if len(latencies) > 2 else 0.0

    for n in nodes:
        nid = str(n.get("id") or "")
        lbl = str(n.get("label") or nid)
        # Critical node offline
        if n.get("critical") and n.get("online") is False:
            anomalies.append({"nodeId": nid, "label": lbl, "kind": "availability", "severity": "crit", "metric": "offline", "detail": "Critical device is offline"})
        # Latency spike (Z-score > 2.5 and > 40ms, or > 150ms absolute)
        pm = n.get("pingMs")
        if isinstance(pm, (int, float)) and ((std_lat > 1.0 and pm > mean_lat + 2.5 * std_lat and pm > 40) or pm > 150):
            anomalies.append({"nodeId": nid, "label": lbl, "kind": "latency", "severity": "crit" if pm > 150 else "warn", "metric": f"{round(float(pm), 1)} ms", "detail": f"Abnormal RTT spike (LAN avg {round(mean_lat, 1)} ms)"})
        # Thermal / CPU telemetry from RouterOS, SwOS, iLO, Aruba Central
        ros = n.get("routeros") if isinstance(n.get("routeros"), dict) else {}
        if isinstance(ros.get("cpuLoad"), (int, float)) and ros["cpuLoad"] >= 85:
            anomalies.append({"nodeId": nid, "label": lbl, "kind": "cpu", "severity": "crit" if ros["cpuLoad"] >= 95 else "warn", "metric": f"{ros['cpuLoad']}% CPU", "detail": "High RouterOS CPU utilization"})
        swos = n.get("swos") if isinstance(n.get("swos"), dict) else {}
        if isinstance(swos.get("tempC"), (int, float)) and swos["tempC"] >= 65:
            anomalies.append({"nodeId": nid, "label": lbl, "kind": "thermal", "severity": "crit" if swos["tempC"] >= 75 else "warn", "metric": f"{swos['tempC']}°C", "detail": "Elevated switch temperature"})
        ilo = n.get("ilo") if isinstance(n.get("ilo"), dict) else {}
        if isinstance(ilo.get("maxTempC"), (int, float)) and ilo["maxTempC"] >= 75:
            anomalies.append({"nodeId": nid, "label": lbl, "kind": "thermal", "severity": "crit" if ilo["maxTempC"] >= 85 else "warn", "metric": f"{ilo['maxTempC']}°C", "detail": "High server thermal reading (iLO)"})

    return {
        "ok": True,
        "engine": engine,
        "analyzedNodes": len(nodes),
        "suggestions": suggestions[:30],
        "anomalies": anomalies[:30],
        "generatedAt": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
    }


def apply_netbrain_suggestion(topology: dict[str, Any], node_id: str, category: str) -> dict[str, Any]:
    nid = str(node_id or "").strip()
    cat = str(category or "").strip().lower()
    valid_cats = {"wan", "modem", "router", "ap", "switch", "unmanaged_switch", "poe_injector", "patch_panel", "server", "cluster", "pc", "smarthome", "google", "iot", "media", "unknown"}
    if not nid or cat not in valid_cats:
        raise ValueError("Valid nodeId and category are required")
    for n in (topology.get("nodes") or []):
        if isinstance(n, dict) and str(n.get("id") or "") == nid:
            n["category"] = cat
            return {"ok": True, "nodeId": nid, "category": cat}
    raise ValueError("Node not found")


# ============================================================================
# LAN NOC v5.3 — Phase 12: Hot-Loadable Plugin SDK (/data/plugins/) & Live Incident War Room
#   100% Pure Python stdlib (zero external dependencies):
#   1. LAN NOC Plugin SDK (/data/plugins/):
#      - Hot-loads drop-in Python plugins from <DATA_DIR>/plugins/*.py or <DATA_DIR>/plugins/<id>/plugin.py
#      - Isolated module loading with safe error capture (broken plugins never crash LAN NOC)
#      - Supports custom vendor pollers, Visual Flow Builder blocks, and Stats cards
#      - 1-click sample plugin scaffolding, enable/disable persistence, and live hot-reload
#   2. Live Incident War Room (Multi-User Business Mode):
#      - Incident ownership (open / claim / transfer / resolve) & active engineer presence
#      - Live War Room notes pinned directly onto affected map nodes
#      - Exclusive TTL-backed Device Action Locks to prevent two admins from rebooting the same switch simultaneously
# ============================================================================


def _now_iso() -> str:
    return datetime.datetime.now(datetime.timezone.utc).isoformat().replace("+00:00", "Z")


def _read_json(path: Path, default: Any) -> Any:
    try:
        if path.exists():
            return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        pass
    return default


def _write_json(path: Path, obj: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(obj, indent=2, ensure_ascii=False), encoding="utf-8")
    tmp.replace(path)


# ══════════════════════════════════════════════════════════════════════════════
# 1. LAN NOC Plugin SDK (/data/plugins/)
# ══════════════════════════════════════════════════════════════════════════════

_plugin_lock = threading.Lock()
_loaded_plugins: Dict[str, Dict[str, Any]] = {}
_plugin_modules: Dict[str, Any] = {}


def _plugins_dir(data_dir: Path) -> Path:
    d = data_dir / "plugins"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _plugins_state_file(data_dir: Path) -> Path:
    return data_dir / "v53_plugins_state.json"


def _discover_plugin_files(pdir: Path) -> List[Tuple[str, Path]]:
    found: List[Tuple[str, Path]] = []
    if not pdir.exists():
        return found
    for item in sorted(pdir.iterdir()):
        if item.name.startswith(("_", ".")):
            continue
        if item.is_file() and item.suffix == ".py":
            found.append((item.stem, item))
        elif item.is_dir() and (item / "plugin.py").is_file():
            found.append((item.name, item / "plugin.py"))
    return found


def reload_plugins(data_dir: Path, topology: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """Hot-reload all drop-in plugins from <DATA_DIR>/plugins/."""
    pdir = _plugins_dir(data_dir)
    state = _read_json(_plugins_state_file(data_dir), {"disabled": []})
    disabled = set(state.get("disabled") or [])
    new_meta: Dict[str, Dict[str, Any]] = {}
    new_mods: Dict[str, Any] = {}

    for pid, ppath in _discover_plugin_files(pdir):
        entry: Dict[str, Any] = {
            "id": pid,
            "file": str(ppath.name if ppath.parent == pdir else f"{pid}/{ppath.name}"),
            "name": pid,
            "version": "1.0.0",
            "author": "Community",
            "description": "",
            "capabilities": [],
            "enabled": pid not in disabled,
            "loaded": False,
            "error": "",
            "flowBlocks": [],
            "loadedAt": _now_iso(),
        }
        if not entry["enabled"]:
            new_meta[pid] = entry
            continue
        try:
            mod_name = f"lannoc_plugin_{re.sub(r'[^a-zA-Z0-9_]', '_', pid)}_{int(time.time() * 1000)}"
            spec = importlib.util.spec_from_file_location(mod_name, str(ppath))
            if spec is None or spec.loader is None:
                raise RuntimeError("Could not create module spec")
            mod = importlib.util.module_from_spec(spec)
            sys.modules[mod_name] = mod
            spec.loader.exec_module(mod)
            meta = getattr(mod, "PLUGIN_META", {}) or {}
            if isinstance(meta, dict):
                entry["name"] = str(meta.get("name") or pid)[:80]
                entry["version"] = str(meta.get("version") or "1.0.0")[:24]
                entry["author"] = str(meta.get("author") or "Community")[:60]
                entry["description"] = str(meta.get("description") or "")[:240]
            caps = []
            if callable(getattr(mod, "poll", None)):
                caps.append("poller")
            if callable(getattr(mod, "get_stats_card", None)):
                caps.append("stats_card")
            if callable(getattr(mod, "get_flow_blocks", None)):
                caps.append("flow_block")
                try:
                    blocks = mod.get_flow_blocks() or []
                    if isinstance(blocks, list):
                        entry["flowBlocks"] = blocks[:20]
                except Exception:
                    pass
            entry["capabilities"] = caps
            entry["loaded"] = True
            new_mods[pid] = mod
        except Exception as exc:
            entry["error"] = f"{type(exc).__name__}: {exc}"
            entry["traceback"] = traceback.format_exc()[-600:]
        new_meta[pid] = entry

    with _plugin_lock:
        _loaded_plugins.clear()
        _loaded_plugins.update(new_meta)
        _plugin_modules.clear()
        _plugin_modules.update(new_mods)

    return list_plugins(data_dir, topology=topology)


def list_plugins(data_dir: Path, topology: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    pdir = _plugins_dir(data_dir)
    with _plugin_lock:
        if not _loaded_plugins and _discover_plugin_files(pdir):
            need_load = True
        else:
            need_load = False
    if need_load:
        return reload_plugins(data_dir, topology=topology)

    ctx = {"data_dir": str(data_dir), "topology": topology or {}, "ts": _now_iso()}
    stats_cards: List[Dict[str, Any]] = []
    flow_blocks: List[Dict[str, Any]] = []
    with _plugin_lock:
        plugins = list(_loaded_plugins.values())
        mods = dict(_plugin_modules)

    for p in plugins:
        if not p.get("enabled") or not p.get("loaded"):
            continue
        mod = mods.get(p["id"])
        for blk in (p.get("flowBlocks") or []):
            flow_blocks.append({**blk, "pluginId": p["id"], "pluginName": p["name"]})
        if mod and callable(getattr(mod, "get_stats_card", None)):
            try:
                card = mod.get_stats_card(ctx)
                if isinstance(card, dict):
                    stats_cards.append({
                        "pluginId": p["id"],
                        "title": str(card.get("title") or p["name"]),
                        "value": str(card.get("value") or ""),
                        "subtitle": str(card.get("subtitle") or ""),
                        "status": str(card.get("status") or "ok"),
                        "rows": card.get("rows") if isinstance(card.get("rows"), list) else [],
                    })
            except Exception as exc:
                stats_cards.append({
                    "pluginId": p["id"],
                    "title": p["name"],
                    "value": "ERR",
                    "subtitle": str(exc)[:140],
                    "status": "error",
                    "rows": [],
                })

    return {
        "ok": True,
        "pluginsDir": str(pdir),
        "plugins": plugins,
        "statsCards": stats_cards,
        "flowBlocks": flow_blocks,
    }


def toggle_plugin(data_dir: Path, plugin_id: str, enabled: bool, topology: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    pid = str(plugin_id or "").strip()
    state = _read_json(_plugins_state_file(data_dir), {"disabled": []})
    disabled = set(state.get("disabled") or [])
    if enabled:
        disabled.discard(pid)
    else:
        disabled.add(pid)
    state["disabled"] = sorted(disabled)
    _write_json(_plugins_state_file(data_dir), state)
    return reload_plugins(data_dir, topology=topology)


def run_plugin_action(
    data_dir: Path,
    plugin_id: str,
    action: str = "poll",
    params: Optional[Dict[str, Any]] = None,
    topology: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    pid = str(plugin_id or "").strip()
    with _plugin_lock:
        mod = _plugin_modules.get(pid)
    if not mod:
        reload_plugins(data_dir, topology=topology)
        with _plugin_lock:
            mod = _plugin_modules.get(pid)
    if not mod:
        return {"ok": False, "error": f"Plugin '{pid}' is not loaded or is disabled."}
    ctx = {"data_dir": str(data_dir), "topology": topology or {}, "ts": _now_iso()}
    try:
        if action == "poll" and callable(getattr(mod, "poll", None)):
            res = mod.poll(ctx)
            return {"ok": True, "pluginId": pid, "action": "poll", "result": res}
        if action == "flow_block" and callable(getattr(mod, "run_flow_block", None)):
            res = mod.run_flow_block(str((params or {}).get("blockId") or ""), params or {}, ctx)
            return {"ok": True, "pluginId": pid, "action": "flow_block", "result": res}
        return {"ok": False, "error": f"Plugin '{pid}' does not implement '{action}'."}
    except Exception as exc:
        return {"ok": False, "error": f"{type(exc).__name__}: {exc}"}


_SAMPLE_PLUGIN_SRC = '''"""Sample LAN NOC Drop-In Plugin — Custom Poller, Flow Block & Stats Card"""

PLUGIN_META = {
    "id": "sample_ping_health",
    "name": "Sample Latency & Inventory Plugin",
    "version": "1.0.0",
    "author": "LAN NOC SDK",
    "description": "Demonstrates a custom poller, Visual Flow Builder block, and Stats card in /data/plugins/.",
}


def poll(ctx):
    nodes = (ctx.get("topology") or {}).get("nodes") or []
    online = sum(1 for n in nodes if n.get("online") is not False)
    return {"checkedAt": ctx.get("ts"), "totalNodes": len(nodes), "onlineNodes": online}


def get_stats_card(ctx):
    nodes = (ctx.get("topology") or {}).get("nodes") or []
    online = sum(1 for n in nodes if n.get("online") is not False)
    return {
        "title": "Sample SDK Plugin",
        "value": f"{online}/{len(nodes)} Online",
        "subtitle": "Hot-loaded from /data/plugins/sample_ping_health.py",
        "status": "ok" if online == len(nodes) else "warn",
        "rows": [
            {"label": "SDK Version", "value": "5.3"},
            {"label": "Tracked Nodes", "value": str(len(nodes))},
        ],
    }


def get_flow_blocks():
    return [
        {
            "id": "sample_log_summary",
            "label": "Plugin: Log Topology Summary",
            "category": "action",
            "description": "Returns online/total device counts for downstream Flow nodes.",
        }
    ]


def run_flow_block(block_id, params, ctx):
    return poll(ctx)
'''


def scaffold_sample_plugin(data_dir: Path, topology: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    pdir = _plugins_dir(data_dir)
    target = pdir / "sample_ping_health.py"
    target.write_text(_SAMPLE_PLUGIN_SRC, encoding="utf-8")
    res = reload_plugins(data_dir, topology=topology)
    res["created"] = str(target)
    return res


# ══════════════════════════════════════════════════════════════════════════════
# 2. Live Incident War Room (Multi-User Business Mode)
# ══════════════════════════════════════════════════════════════════════════════

_wr_lock = threading.Lock()


def _warroom_file(data_dir: Path) -> Path:
    return data_dir / "v53_war_room.json"


def _default_warroom() -> Dict[str, Any]:
    return {
        "active": False,
        "incident": None,
        "notes": [],       # [{id, nodeId, nodeLabel, author, text, ts}]
        "locks": {},       # nodeId -> {nodeId, nodeLabel, owner, action, acquiredAt, expiresAt}
        "engineers": {},   # name -> {name, role, lastSeen}
        "history": [],     # resolved incidents
    }


def _prune_expired_locks(state: Dict[str, Any]) -> None:
    now_ts = time.time()
    locks = state.get("locks") or {}
    expired = [nid for nid, lk in locks.items() if float(lk.get("expiresEpoch") or 0) <= now_ts]
    for nid in expired:
        locks.pop(nid, None)
    state["locks"] = locks


def get_warroom_state(data_dir: Path) -> Dict[str, Any]:
    with _wr_lock:
        state = _read_json(_warroom_file(data_dir), _default_warroom())
        if not isinstance(state, dict):
            state = _default_warroom()
        for k, v in _default_warroom().items():
            state.setdefault(k, v)
        _prune_expired_locks(state)
        now_ts = time.time()
        locks_list = []
        for nid, lk in (state.get("locks") or {}).items():
            rem = max(0, int(float(lk.get("expiresEpoch") or 0) - now_ts))
            locks_list.append({**lk, "remainingSec": rem})
        return {
            "ok": True,
            "active": bool(state.get("active")),
            "incident": state.get("incident"),
            "notes": list(state.get("notes") or [])[:50],
            "locks": locks_list,
            "engineers": list((state.get("engineers") or {}).values())[:20],
            "history": list(state.get("history") or [])[:15],
        }


def open_or_update_warroom(data_dir: Path, body: Dict[str, Any], actor: str = "Admin") -> Dict[str, Any]:
    action = str(body.get("action") or "open").strip().lower()
    who = str(body.get("owner") or body.get("actor") or actor or "Admin").strip()[:60]
    now = _now_iso()
    with _wr_lock:
        state = _read_json(_warroom_file(data_dir), _default_warroom())
        _prune_expired_locks(state)
        if action == "resolve":
            inc = state.get("incident")
            if inc:
                inc["resolvedAt"] = now
                inc["resolvedBy"] = who
                hist = list(state.get("history") or [])
                hist.insert(0, inc)
                state["history"] = hist[:20]
            state["active"] = False
            state["incident"] = None
            state["locks"] = {}
        elif action == "claim":
            if state.get("incident"):
                state["incident"]["owner"] = who
                state["incident"]["updatedAt"] = now
        elif action == "presence":
            eng = dict(state.get("engineers") or {})
            eng[who] = {"name": who, "role": str(body.get("role") or "Engineer")[:40], "lastSeen": now}
            state["engineers"] = eng
        else:
            # Open new War Room incident
            state["active"] = True
            state["incident"] = {
                "id": f"WR-{int(time.time())}",
                "title": str(body.get("title") or "Active Network Outage").strip()[:120],
                "severity": str(body.get("severity") or "critical").strip().lower(),
                "owner": who,
                "startedAt": now,
                "updatedAt": now,
                "affectedNodeIds": list(body.get("affectedNodeIds") or [])[:30],
            }
            eng = dict(state.get("engineers") or {})
            eng[who] = {"name": who, "role": "Incident Commander", "lastSeen": now}
            state["engineers"] = eng
        _write_json(_warroom_file(data_dir), state)
    return get_warroom_state(data_dir)


def pin_warroom_note(data_dir: Path, body: Dict[str, Any], actor: str = "Admin") -> Dict[str, Any]:
    node_id = str(body.get("nodeId") or "").strip()
    node_label = str(body.get("nodeLabel") or node_id or "General").strip()[:80]
    text = str(body.get("text") or "").strip()[:300]
    author = str(body.get("author") or actor or "Admin").strip()[:60]
    if not text:
        return {"ok": False, "error": "Note text is required."}
    with _wr_lock:
        state = _read_json(_warroom_file(data_dir), _default_warroom())
        notes = list(state.get("notes") or [])
        notes.insert(0, {
            "id": f"wrn-{int(time.time() * 1000)}",
            "nodeId": node_id,
            "nodeLabel": node_label,
            "author": author,
            "text": text,
            "ts": _now_iso(),
        })
        state["notes"] = notes[:60]
        _write_json(_warroom_file(data_dir), state)
    return get_warroom_state(data_dir)


def delete_warroom_note(data_dir: Path, note_id: str) -> Dict[str, Any]:
    with _wr_lock:
        state = _read_json(_warroom_file(data_dir), _default_warroom())
        state["notes"] = [n for n in (state.get("notes") or []) if n.get("id") != note_id]
        _write_json(_warroom_file(data_dir), state)
    return get_warroom_state(data_dir)


def acquire_device_lock(data_dir: Path, body: Dict[str, Any], actor: str = "Admin") -> Dict[str, Any]:
    """Acquire an exclusive TTL lock on a switch/router to prevent simultaneous reboots."""
    node_id = str(body.get("nodeId") or "").strip()
    node_label = str(body.get("nodeLabel") or node_id).strip()[:80]
    owner = str(body.get("owner") or actor or "Admin").strip()[:60]
    action = str(body.get("action") or "Maintenance / Reboot").strip()[:80]
    ttl = max(30, min(1800, int(body.get("ttlSec") or 300)))
    if not node_id:
        return {"ok": False, "error": "nodeId is required."}

    with _wr_lock:
        state = _read_json(_warroom_file(data_dir), _default_warroom())
        _prune_expired_locks(state)
        locks = dict(state.get("locks") or {})
        existing = locks.get(node_id)
        if existing and existing.get("owner") != owner:
            rem = max(1, int(float(existing.get("expiresEpoch") or 0) - time.time()))
            return {
                "ok": False,
                "conflict": True,
                "error": f"Device '{node_label}' is locked by {existing.get('owner')} ({existing.get('action')}, {rem}s remaining). Wait or coordinate before rebooting.",
                "lock": existing,
            }
        locks[node_id] = {
            "nodeId": node_id,
            "nodeLabel": node_label,
            "owner": owner,
            "action": action,
            "acquiredAt": _now_iso(),
            "expiresEpoch": time.time() + ttl,
        }
        state["locks"] = locks
        _write_json(_warroom_file(data_dir), state)
    res = get_warroom_state(data_dir)
    res["locked"] = True
    return res


def release_device_lock(data_dir: Path, node_id: str, actor: str = "Admin", force: bool = False) -> Dict[str, Any]:
    nid = str(node_id or "").strip()
    with _wr_lock:
        state = _read_json(_warroom_file(data_dir), _default_warroom())
        _prune_expired_locks(state)
        locks = dict(state.get("locks") or {})
        existing = locks.get(nid)
        if existing and not force and existing.get("owner") != actor and actor != "Admin":
            return {"ok": False, "error": f"Lock held by {existing.get('owner')}; pass force=true to override."}
        locks.pop(nid, None)
        state["locks"] = locks
        _write_json(_warroom_file(data_dir), state)
    return get_warroom_state(data_dir)


def check_device_lock_conflict(data_dir: Path, node_id: str, actor: str = "Admin") -> Optional[str]:
    """Return an error string if another engineer currently holds an active lock on `node_id`."""
    if not node_id:
        return None
    with _wr_lock:
        state = _read_json(_warroom_file(data_dir), _default_warroom())
        _prune_expired_locks(state)
        lk = (state.get("locks") or {}).get(str(node_id))
        if lk and lk.get("owner") and lk.get("owner") != actor:
            rem = max(1, int(float(lk.get("expiresEpoch") or 0) - time.time()))
            return f"War Room lock conflict: '{lk.get('nodeLabel') or node_id}' is currently locked by {lk.get('owner')} ({lk.get('action')}, {rem}s left)."
    return None


# ══════════════════════════════════════════════════════════════════════════════
# 3. Zero-Trust Remote Edge Ring on the Map (WireGuard / Tailscale / WARP / ZeroTier)
# ══════════════════════════════════════════════════════════════════════════════

def _remote_edge_file(data_dir: Path) -> Path:
    return data_dir / "v53_remote_edge.json"


def get_remote_edge_peers(data_dir: Path, saved: Optional[Dict[str, Any]] = None, topology: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    raw = _read_json(_remote_edge_file(data_dir), {"enabled": False, "peers": []})
    if not isinstance(raw, dict):
        raw = {"enabled": False, "peers": []}
    re_enabled = bool(raw.get("enabled", False))
    peers: List[Dict[str, Any]] = list(raw.get("peers") or [])
    seen = {str(p.get("tunnelIp") or p.get("name") or "").lower() for p in peers}

    # Check if Tailscale/Headscale/NetBird or Cloudflare integration is enabled in Settings
    s = saved if isinstance(saved, dict) else {}
    vpn_cfg = s.get("vpnMesh") if isinstance(s.get("vpnMesh"), dict) else {}
    cf_cfg = s.get("cloudflare") if isinstance(s.get("cloudflare"), dict) else {}
    vpn_enabled = bool(vpn_cfg.get("enabled") and (vpn_cfg.get("apiToken") or vpn_cfg.get("baseUrl")))
    cf_enabled = bool(cf_cfg.get("enabled") and cf_cfg.get("apiToken"))

    # Auto-discover WireGuard / Tailscale / WARP / ZeroTier peers from topology nodes if present
    for n in ((topology or {}).get("nodes") or []):
        if not isinstance(n, dict):
            continue
        txt = f"{n.get('label', '')} {n.get('vendor', '')} {n.get('notes', '')} {n.get('category', '')}".lower()
        prov = ""
        if "wireguard" in txt or "wg0" in txt:
            prov = "wireguard"
        elif "tailscale" in txt:
            prov = "tailscale"
        elif "cloudflare" in txt and ("warp" in txt or "tunnel" in txt):
            prov = "warp"
        elif "zerotier" in txt:
            prov = "zerotier"
        if not prov:
            continue
        tip = str((n.get("ips") or [n.get("ip") or ""])[0] or "")
        key = (tip or str(n.get("label") or "")).lower()
        if key and key not in seen:
            seen.add(key)
            peers.append({
                "id": f"auto-{n.get('id')}",
                "name": str(n.get("label") or n.get("id") or "Remote Peer")[:64],
                "provider": prov,
                "tunnelIp": tip,
                "endpoint": str((n.get("metrics") or {}).get("endpoint") or ""),
                "handshakeSec": int((n.get("metrics") or {}).get("handshakeSec") or 45),
                "latencyMs": float((n.get("metrics") or {}).get("latencyMs") or n.get("latencyMs") or 18.0),
                "online": n.get("online") is not False,
                "auto": True,
            })

    online_cnt = sum(1 for p in peers if p.get("online", True))
    active = bool(re_enabled or vpn_enabled or cf_enabled or len(peers) > 0)
    return {
        "ok": True,
        "enabled": re_enabled,
        "active": active,
        "integrations": {"vpnMesh": vpn_enabled, "cloudflare": cf_enabled},
        "peers": peers[:50],
        "onlineCount": online_cnt,
        "totalCount": len(peers),
    }


def save_remote_edge_peer(data_dir: Path, body: Dict[str, Any]) -> Dict[str, Any]:
    raw = _read_json(_remote_edge_file(data_dir), {"enabled": False, "peers": []})
    if not isinstance(raw, dict):
        raw = {"enabled": False, "peers": []}
    if "enabled" in body and not body.get("name"):
        raw["enabled"] = bool(body.get("enabled"))
        _write_json(_remote_edge_file(data_dir), raw)
        return get_remote_edge_peers(data_dir)
    peers = list(raw.get("peers") or [])
    pid = str(body.get("id") or f"re-{int(time.time() * 1000)}").strip()
    prov = str(body.get("provider") or "wireguard").strip().lower()
    if prov not in ("wireguard", "tailscale", "warp", "zerotier"):
        prov = "wireguard"
    item = {
        "id": pid,
        "name": str(body.get("name") or "Remote Client").strip()[:64],
        "provider": prov,
        "tunnelIp": str(body.get("tunnelIp") or "").strip()[:64],
        "endpoint": str(body.get("endpoint") or "").strip()[:120],
        "handshakeSec": max(0, int(body.get("handshakeSec") or 30)),
        "latencyMs": max(0.0, float(body.get("latencyMs") or 22.0)),
        "online": bool(body.get("online", True)),
        "auto": False,
        "updatedAt": _now_iso(),
    }
    peers = [p for p in peers if p.get("id") != pid]
    peers.append(item)
    raw["peers"] = peers[:50]
    raw["enabled"] = True
    _write_json(_remote_edge_file(data_dir), raw)
    return get_remote_edge_peers(data_dir)


def delete_remote_edge_peer(data_dir: Path, peer_id: str) -> Dict[str, Any]:
    raw = _read_json(_remote_edge_file(data_dir), {"peers": []})
    raw["peers"] = [p for p in (raw.get("peers") or []) if p.get("id") != peer_id]
    _write_json(_remote_edge_file(data_dir), raw)
    return get_remote_edge_peers(data_dir)


# ============================================================================
# LAN NOC Phase 17 Backend Features (v5.4+):
#   - 17.1 Built-In Ticketing Lite & Two-Way PSA Webhooks (Zammad/Jira/Freshdesk/HaloPSA/ServiceNow)
#   - 17.2 Network Switch/Router Config Backup & Drift Detection
#   - 17.3 Per-Customer Public / Password-Protected Status Pages
#   - 17.4 Local AI Root-Cause Correlator (Ollama / Local NPU + Zero-Dep Deterministic Fallback)
#   - 17.6 Active-Passive High Availability (HA) Failover Config & Health Probe
#   - 17.7 Global Top-Bar Feature Visibility Config (Map & Settings locked ON)
#   - 17.8 Unified Scheduled Reports Center (6 MSP/RMM Reports + HTML/CSV/Print-PDF)
# ============================================================================

_STATE_LOCK = threading.RLock()

_TICKET_STATUSES = ("open", "in_progress", "pending", "resolved", "closed")
_TICKET_PRIORITIES = ("low", "medium", "high", "critical")
_PSA_PROVIDERS = ("none", "zammad", "jira", "freshdesk", "halopsa", "servicenow", "generic")
_SLA_HOURS = {"critical": 4, "high": 8, "medium": 24, "low": 72}
_TOGGLEABLE_TABS = ("table", "rack", "ipam", "zigbee", "services", "campus", "stats", "audit", "rmm", "tools")
_REPORT_TYPES = (
    "patch_summary",
    "disk_smart_health",
    "security_encryption",
    "software_eol",
    "customer_exec_summary",
    "rmm_audit_activity",
    "terminal_usage",
)
# Everything a schedule can e-mail: the RMM reports above plus the network reports and exports.
NETWORK_REPORTS = ("network_executive", "network_full", "network_inventory", "network_changes", "exec_report", "assets_csv", "compliance_pack")
SCHEDULABLE_REPORTS = _REPORT_TYPES + NETWORK_REPORTS
_EMAIL_RE = re.compile(r"^[^@\s,;<>]+@[^@\s,;<>]+\.[^@\s,;<>]+$")


def report_period_key(frequency: str, when: _dt) -> str:
    """Daily: the date; weekly: the ISO week (from Monday); monthly: the month. One run per period."""
    if frequency == "daily":
        return when.strftime("%Y-%m-%d")
    if frequency == "monthly":
        return when.strftime("%Y-%m")
    y, w, _ = when.isocalendar()
    return f"{y}-W{w:02d}"


def due_report_schedules(data_dir: Path | str, now: _dt | None = None) -> list[dict[str, Any]]:
    now = now or _dt.now(timezone.utc)
    out = []
    with _STATE_LOCK:
        st = _load_state(data_dir)
        for sc in st.get("report_schedules") or []:
            if not sc.get("enabled", True) or now.hour < int(sc.get("run_hour") or 0):
                continue
            if report_period_key(sc.get("frequency") or "weekly", now) == sc.get("last_period"):
                continue
            last_try = float(sc.get("last_attempt_ts") or 0)
            if last_try and now.timestamp() - last_try < 3600:
                continue  # failed recently: retry once an hour
            out.append(dict(sc))
    return out


def get_report_schedule(data_dir: Path | str, sched_id: str) -> dict[str, Any] | None:
    with _STATE_LOCK:
        st = _load_state(data_dir)
        sc = next((x for x in (st.get("report_schedules") or []) if x.get("id") == sched_id), None)
        return dict(sc) if sc else None


def mark_report_schedule_run(data_dir: Path | str, sched_id: str, ok: bool, error: str = "", manual: bool = False, now: _dt | None = None) -> None:
    now = now or _dt.now(timezone.utc)
    with _STATE_LOCK:
        st = _load_state(data_dir)
        for sc in st.get("report_schedules") or []:
            if sc.get("id") != sched_id:
                continue
            sc["last_run"] = now.isoformat(timespec="seconds")
            sc["last_status"] = "sent" if ok else "failed"
            sc["last_error"] = str(error or "")[:300]
            if ok:
                sc.pop("last_attempt_ts", None)
                if not manual:
                    sc["last_period"] = report_period_key(sc.get("frequency") or "weekly", now)
            elif not manual:
                sc["last_attempt_ts"] = now.timestamp()
            st.setdefault("report_history", []).append({
                "id": f"rh_{secrets.token_hex(4)}", "schedule_id": sched_id, "title": sc.get("name"), "report_type": ",".join(sc.get("report_types") or []),
                "customer_id": sc.get("customer_id") or "", "generated_at": now.isoformat(timespec="seconds"),
                "summary": {"status": sc["last_status"], "error": sc["last_error"], "manual": manual},
            })
            st["report_history"] = st["report_history"][-50:]
            break
        _save_state(data_dir, st)


def _now_iso_utc() -> str:
    return _dt.now(timezone.utc).isoformat()


def _state_path(data_dir: Path | str) -> Path:
    p = Path(data_dir)
    p.mkdir(parents=True, exist_ok=True)
    return p / "v57_enterprise.json"


def _default_state() -> dict[str, Any]:
    return {
        "tickets": [],
        "psa_config": {
            "enabled": False,
            "provider": "none",
            "webhook_url": "",
            "api_token": "",
            "inbound_secret": secrets.token_hex(16),
            "auto_push_on_create": True,
            "auto_push_on_update": True,
        },
        "config_backups": {},  # device_id -> {"device_label", "vendor", "snapshots": [...], "baseline_id": str}
        "status_pages": {},    # slug -> {slug, customer_id, title, subtitle, enabled, password_hash, show_maintenance, show_wan, custom_notice, updated_at}
        "ha_config": {
            "enabled": False,
            "primary_url": "",
            "standby_urls": [],
            "failover_threshold": 3,
            "health_check_sec": 30,
            "last_check": None,
            "standby_status": {},
        },
        "ui_visibility": {
            # Single-user global visibility map; 'map' and 'settings' are ALWAYS forced True
            "hidden_tabs": [],
        },
        "report_schedules": [],  # [{id, name, report_types, frequency, run_hour, customer_id, channels, enabled, last_run, last_status}]
        "report_history": [],    # [{id, report_type, title, customer_id, generated_at, summary}]
    }


def _load_state(data_dir: Path | str) -> dict[str, Any]:
    p = _state_path(data_dir)
    base = _default_state()
    if not p.exists():
        return base
    try:
        raw = json.loads(p.read_text(encoding="utf-8"))
        if isinstance(raw, dict):
            for k, v in base.items():
                if k not in raw:
                    raw[k] = v
            return raw
    except Exception:
        pass
    return base


def _save_state(data_dir: Path | str, st: dict[str, Any]) -> None:
    p = _state_path(data_dir)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(st, indent=2, ensure_ascii=False), encoding="utf-8")
    tmp.replace(p)


def _hash_secret(val: str) -> str:
    salt = secrets.token_hex(8)
    dk = hashlib.pbkdf2_hmac("sha256", val.encode("utf-8"), salt.encode("utf-8"), 100_000).hex()
    return f"pbkdf2${salt}${dk}"


def _verify_secret(val: str, stored: str) -> bool:
    if not stored:
        return True
    parts = stored.split("$")
    if len(parts) != 3 or parts[0] != "pbkdf2":
        return False
    _, salt, expected = parts
    dk = hashlib.pbkdf2_hmac("sha256", val.encode("utf-8"), salt.encode("utf-8"), 100_000).hex()
    return hmac.compare_digest(dk, expected)


# ===========================================================================
# 17.1 Built-In Ticketing Lite & Two-Way PSA Webhooks
# ===========================================================================

def _push_psa_webhook(psa: dict[str, Any], event: str, ticket: dict[str, Any]) -> dict[str, Any]:
    url = str(psa.get("webhook_url") or "").strip()
    if not psa.get("enabled") or not url or not url.startswith(("http://", "https://")):
        return {"pushed": False, "reason": "disabled"}
    payload = {
        "source": "lan-noc",
        "provider": psa.get("provider") or "generic",
        "event": event,
        "ticket": ticket,
        "timestamp": _now_iso_utc(),
    }
    headers = {"Content-Type": "application/json", "User-Agent": "LAN-NOC-PSA-Sync/1.0"}
    tok = str(psa.get("api_token") or "").strip()
    if tok:
        headers["Authorization"] = f"Bearer {tok}"
    req = urllib.request.Request(url, data=json.dumps(payload).encode("utf-8"), headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=6) as resp:
            return {"pushed": True, "status": resp.status}
    except Exception as exc:
        return {"pushed": False, "error": str(exc)[:200]}


def list_tickets(data_dir: Path | str, status: str = "", customer_id: str = "") -> dict[str, Any]:
    with _STATE_LOCK:
        st = _load_state(data_dir)
        items = list(st.get("tickets") or [])
        if status and status != "all":
            items = [t for t in items if t.get("status") == status]
        if customer_id and customer_id != "all":
            items = [t for t in items if t.get("customer_id") == customer_id]
        # Compute live SLA breach flag
        now_dt = _dt.now(timezone.utc)
        for t in items:
            due = str(t.get("sla_due_at") or "")
            breached = False
            if due and t.get("status") not in ("resolved", "closed"):
                try:
                    breached = now_dt > _dt.fromisoformat(due.replace("Z", "+00:00"))
                except Exception:
                    pass
            t["sla_breached"] = breached
        items.sort(key=lambda x: str(x.get("updated_at") or ""), reverse=True)
        psa = dict(st.get("psa_config") or {})
        psa_safe = {k: v for k, v in psa.items() if k != "api_token"}
        psa_safe["has_api_token"] = bool(psa.get("api_token"))
        return {"ok": True, "tickets": items, "psa_config": psa_safe}


def create_ticket(data_dir: Path | str, body: dict[str, Any], actor: str = "admin") -> dict[str, Any]:
    title = str(body.get("title") or body.get("subject") or "").strip()[:180]
    if not title:
        return {"ok": False, "error": "Ticket title is required"}
    prio = str(body.get("priority") or "medium").strip().lower()
    if prio not in _TICKET_PRIORITIES:
        prio = "medium"
    now_dt = _dt.now(timezone.utc)
    sla_due = (now_dt + timedelta(hours=_SLA_HOURS[prio])).isoformat()
    tkt = {
        "id": f"TKT-{secrets.token_hex(3).upper()}",
        "title": title,
        "description": str(body.get("description") or "").strip()[:4000],
        "status": "open",
        "priority": prio,
        "assignee": str(body.get("assignee") or "").strip()[:80],
        "customer_id": str(body.get("customer_id") or "").strip()[:64],
        "customer_name": str(body.get("customer_name") or "").strip()[:120],
        "site": str(body.get("site") or "").strip()[:80],
        "agent_id": str(body.get("agent_id") or "").strip()[:64],
        "hostname": str(body.get("hostname") or "").strip()[:120],
        "source": str(body.get("source") or "manual").strip()[:48],
        "external_id": str(body.get("external_id") or "").strip()[:96],
        "sla_due_at": sla_due,
        "sla_breached": False,
        "notes": [],
        "created_by": actor,
        "created_at": now_dt.isoformat(),
        "updated_at": now_dt.isoformat(),
    }
    with _STATE_LOCK:
        st = _load_state(data_dir)
        st.setdefault("tickets", []).append(tkt)
        st["tickets"] = st["tickets"][-500:]
        psa = dict(st.get("psa_config") or {})
        _save_state(data_dir, st)
    psa_res = _push_psa_webhook(psa, "ticket.created", tkt) if psa.get("auto_push_on_create") else {"pushed": False}
    return {"ok": True, "ticket": tkt, "psa_sync": psa_res}


def update_ticket(data_dir: Path | str, body: dict[str, Any], actor: str = "admin") -> dict[str, Any]:
    tid = str(body.get("id") or "").strip()
    if not tid:
        return {"ok": False, "error": "Ticket id is required"}
    with _STATE_LOCK:
        st = _load_state(data_dir)
        target = next((t for t in st.get("tickets", []) if t.get("id") == tid), None)
        if not target:
            return {"ok": False, "error": "Ticket not found"}
        if "status" in body:
            ns = str(body["status"]).strip().lower()
            if ns in _TICKET_STATUSES:
                target["status"] = ns
        if "priority" in body:
            np = str(body["priority"]).strip().lower()
            if np in _TICKET_PRIORITIES:
                target["priority"] = np
        if "assignee" in body:
            target["assignee"] = str(body["assignee"] or "").strip()[:80]
        if "title" in body and str(body["title"]).strip():
            target["title"] = str(body["title"]).strip()[:180]
        if "external_id" in body:
            target["external_id"] = str(body["external_id"] or "").strip()[:96]
        note_txt = str(body.get("note") or "").strip()[:2000]
        if note_txt:
            target.setdefault("notes", []).append({
                "id": f"note_{secrets.token_hex(4)}",
                "author": actor,
                "text": note_txt,
                "at": _now_iso_utc(),
            })
        target["updated_at"] = _now_iso_utc()
        psa = dict(st.get("psa_config") or {})
        _save_state(data_dir, st)
    psa_res = _push_psa_webhook(psa, "ticket.updated", target) if psa.get("auto_push_on_update") else {"pushed": False}
    return {"ok": True, "ticket": target, "psa_sync": psa_res}


def delete_ticket(data_dir: Path | str, ticket_id: str) -> dict[str, Any]:
    tid = str(ticket_id or "").strip()
    with _STATE_LOCK:
        st = _load_state(data_dir)
        before = len(st.get("tickets", []))
        st["tickets"] = [t for t in st.get("tickets", []) if t.get("id") != tid]
        if len(st["tickets"]) == before:
            return {"ok": False, "error": "Ticket not found"}
        _save_state(data_dir, st)
    return {"ok": True, "deleted": tid}


def save_psa_config(data_dir: Path | str, body: dict[str, Any]) -> dict[str, Any]:
    provider = str(body.get("provider") or "none").strip().lower()
    if provider not in _PSA_PROVIDERS:
        return {"ok": False, "error": f"Unsupported PSA provider '{provider}'"}
    with _STATE_LOCK:
        st = _load_state(data_dir)
        cur = st.setdefault("psa_config", _default_state()["psa_config"])
        cur["enabled"] = bool(body.get("enabled", False))
        cur["provider"] = provider
        cur["webhook_url"] = str(body.get("webhook_url") or "").strip()[:400]
        if body.get("api_token"):
            cur["api_token"] = str(body["api_token"]).strip()[:256]
        if body.get("rotate_inbound_secret"):
            cur["inbound_secret"] = secrets.token_hex(16)
        cur["auto_push_on_create"] = bool(body.get("auto_push_on_create", True))
        cur["auto_push_on_update"] = bool(body.get("auto_push_on_update", True))
        _save_state(data_dir, st)
        safe = {k: v for k, v in cur.items() if k != "api_token"}
        safe["has_api_token"] = bool(cur.get("api_token"))
    return {"ok": True, "psa_config": safe}


def handle_psa_inbound_webhook(data_dir: Path | str, secret_hdr: str, body: dict[str, Any]) -> dict[str, Any]:
    with _STATE_LOCK:
        st = _load_state(data_dir)
        expected = str((st.get("psa_config") or {}).get("inbound_secret") or "")
    if not expected or not hmac.compare_digest(str(secret_hdr or "").strip(), expected):
        return {"ok": False, "error": "Invalid PSA webhook secret", "_status": 401}
    tid = str(body.get("ticket_id") or body.get("id") or "").strip()
    ext_id = str(body.get("external_id") or "").strip()
    if not tid and ext_id:
        with _STATE_LOCK:
            st = _load_state(data_dir)
            m = next((t for t in st.get("tickets", []) if t.get("external_id") == ext_id), None)
            if m:
                tid = m["id"]
    if tid:
        return update_ticket(data_dir, {
            "id": tid,
            "status": body.get("status"),
            "priority": body.get("priority"),
            "assignee": body.get("assignee"),
            "note": body.get("note") or body.get("comment") or "",
            "external_id": ext_id,
        }, actor=f"psa:{body.get('provider') or 'webhook'}")
    # Otherwise create new ticket from inbound PSA event
    return create_ticket(data_dir, {
        "title": body.get("title") or body.get("subject") or "Inbound PSA Ticket",
        "description": body.get("description") or "",
        "priority": body.get("priority") or "medium",
        "external_id": ext_id,
        "source": f"psa:{body.get('provider') or 'webhook'}",
    }, actor="psa:webhook")


# ===========================================================================
# 17.2 Network Switch/Router Config Backup & Drift Detection
# ===========================================================================

# Config snapshots live in the shared config backup store (lannoc_config_backup), together with
# the NOC backups pulled from devices and the snapshots pasted on the Infra tab.

def _migrate_msp_config_backups(data_dir: Path) -> None:
    """One-time move of the MSP state file's config_backups into the shared store.

    The old entries stay in the state file, flagged as moved, and are never read again."""
    with _STATE_LOCK:
        st = _load_state(data_dir)
        baks = st.get("config_backups") or {}
        if not baks or st.get("config_backups_moved"):
            return
        moved = 0
        for dev_id, entry in baks.items():
            if not isinstance(entry, dict):
                continue
            new_baseline = ""
            for snap in entry.get("snapshots") or []:
                if not isinstance(snap, dict) or not str(snap.get("config_text") or "").strip():
                    continue
                res = _cfgstore.save_snapshot(
                    data_dir, dev_id, str(snap["config_text"]), ts=snap.get("captured_at"),
                    actor=str(snap.get("actor") or ""), note=str(snap.get("note") or ""), legacy_id=str(snap.get("id") or ""))
                if res.get("ok"):
                    moved += 1
                    if snap.get("id") and snap.get("id") == entry.get("baseline_id"):
                        new_baseline = res["file"]
            _cfgstore.update_device(data_dir, dev_id, label=entry.get("device_label"), vendor=entry.get("vendor"),
                                    ip=entry.get("ip"), baseline=new_baseline)
        st["config_backups_moved"] = True
        _save_state(data_dir, st)
    print(f"[config-backup] moved {moved} snapshot(s) from the MSP state file", flush=True)


_cfgstore.register_migration(_migrate_msp_config_backups)


def _baseline_of(dev: dict[str, Any], snaps_oldest_first: list[dict[str, Any]]) -> dict[str, Any] | None:
    """The accepted baseline, else the oldest snapshot (as before)."""
    if not snaps_oldest_first:
        return None
    return next((s for s in snaps_oldest_first if s["id"] == dev["baseline"]), snaps_oldest_first[0])


def _snap_out(s: dict[str, Any]) -> dict[str, Any]:
    return {"id": s["id"], "sha256": s.get("sha256", ""), "lines": s.get("lines", 0), "bytes": s["bytes"],
            "captured_at": s["ts"], "actor": s["actor"], "note": s["note"]}


def list_config_backups(data_dir: Path | str) -> dict[str, Any]:
    data_dir = Path(data_dir)
    out = []
    for dev in _cfgstore.list_devices(data_dir):
        snaps = list(reversed(_cfgstore.list_snapshots(data_dir, dev["deviceId"], with_hash=True)))
        latest = snaps[-1] if snaps else None
        baseline = _baseline_of(dev, snaps)
        out.append({
            "device_id": dev["deviceId"],
            "device_label": dev["label"],
            "vendor": dev["vendor"],
            "ip": dev["ip"],
            "baseline_id": baseline["id"] if baseline else "",
            "snapshot_count": len(snaps),
            "drifted": bool(latest and baseline and latest["sha256"] != baseline["sha256"]),
            "latest_at": latest["ts"] if latest else None,
            "latest_sha256": latest["sha256"] if latest else "",
            "snapshots": [_snap_out(s) for s in snaps[-15:]],
        })
    out.sort(key=lambda x: (not x["drifted"], x["device_label"].lower()))
    return {"ok": True, "devices": out}


def save_config_snapshot(data_dir: Path | str, body: dict[str, Any], actor: str = "admin") -> dict[str, Any]:
    data_dir = Path(data_dir)
    dev_id = str(body.get("device_id") or "").strip()[:80]
    cfg = str(body.get("config_text") or "")
    if not dev_id or not cfg.strip():
        return {"ok": False, "error": "device_id and config_text are required"}
    if not _cfgstore.device_dir_name(dev_id):
        return {"ok": False, "error": "device_id must contain letters or digits"}
    # Normalize line endings and cap size at 512 KB
    cfg = cfg.replace("\r\n", "\n")[:524288]
    before = list(reversed(_cfgstore.list_snapshots(data_dir, dev_id, with_hash=True)))
    base = _baseline_of(_cfgstore.get_device(data_dir, dev_id), before)
    res = _cfgstore.save_snapshot(data_dir, dev_id, cfg, actor=actor, note=str(body.get("note") or "").strip()[:200])
    if not res.get("ok"):
        return res
    _cfgstore.update_device(
        data_dir, dev_id,
        label=str(body.get("device_label") or "")[:120], vendor=str(body.get("vendor") or "")[:48],
        ip=str(body.get("ip") or "")[:64], baseline="" if before else res["file"])
    drifted = False
    diff_summary = ""
    if base and base["sha256"] != res["sha256"]:
        drifted = True
        diff_lines = _cfgstore.unified_diff(
            _cfgstore.read_snapshot(data_dir, dev_id, base["id"]) or "", cfg,
            f"baseline ({base['id']})", f"current ({res['file']})")
        diff_summary = "\n".join(diff_lines[:120])
    snap = {"id": res["file"], "sha256": res["sha256"], "lines": res["lines"], "bytes": res["bytes"],
            "captured_at": res["ts"], "actor": actor, "note": str(body.get("note") or "").strip()[:200]}
    return {"ok": True, "snapshot": snap, "drifted": drifted, "diff": diff_summary}


def get_config_diff(data_dir: Path | str, device_id: str, from_id: str = "", to_id: str = "") -> dict[str, Any]:
    data_dir = Path(data_dir)
    snaps = list(reversed(_cfgstore.list_snapshots(data_dir, device_id, with_hash=True)))
    if not snaps:
        return {"ok": False, "error": "No config snapshots found for device"}
    dev = _cfgstore.get_device(data_dir, device_id)
    want_from = _cfgstore.find_snapshot(data_dir, device_id, from_id) if from_id else ""
    want_to = _cfgstore.find_snapshot(data_dir, device_id, to_id) if to_id else ""
    s_from = next((s for s in snaps if s["id"] == want_from), None) or _baseline_of(dev, snaps)
    s_to = next((s for s in snaps if s["id"] == want_to), snaps[-1])
    diff_lines = _cfgstore.unified_diff(
        _cfgstore.read_snapshot(data_dir, device_id, s_from["id"]) or "",
        _cfgstore.read_snapshot(data_dir, device_id, s_to["id"]) or "",
        f"{s_from['id']} ({s_from['ts'][:19]})",
        f"{s_to['id']} ({s_to['ts'][:19]})",
    )
    added = sum(1 for ln in diff_lines if ln.startswith("+") and not ln.startswith("+++"))
    removed = sum(1 for ln in diff_lines if ln.startswith("-") and not ln.startswith("---"))
    return {
        "ok": True,
        "device_id": dev["deviceId"],
        "device_label": dev["label"],
        "from_id": s_from["id"],
        "to_id": s_to["id"],
        "drifted": s_from["sha256"] != s_to["sha256"],
        "added_lines": added,
        "removed_lines": removed,
        "diff": "\n".join(diff_lines[:400]),
    }


def accept_config_baseline(data_dir: Path | str, device_id: str, snapshot_id: str = "") -> dict[str, Any]:
    data_dir = Path(data_dir)
    snaps = _cfgstore.list_snapshots(data_dir, device_id)  # newest first
    if not snaps:
        return {"ok": False, "error": "Device not found"}
    target = _cfgstore.find_snapshot(data_dir, device_id, snapshot_id) or snaps[0]["id"]
    _cfgstore.update_device(data_dir, device_id, baseline=target)
    return {"ok": True, "device_id": device_id, "baseline_id": target}


# ===========================================================================
# 17.3 Per-Customer Public / Password-Protected Status Pages
# ===========================================================================

_SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9-]{1,48}$")


def list_status_pages(data_dir: Path | str) -> dict[str, Any]:
    with _STATE_LOCK:
        st = _load_state(data_dir)
        out = []
        for slug, sp in (st.get("status_pages") or {}).items():
            safe = {k: v for k, v in sp.items() if k != "password_hash"}
            safe["password_protected"] = bool(sp.get("password_hash"))
            out.append(safe)
        out.sort(key=lambda x: str(x.get("title") or x.get("slug")).lower())
        return {"ok": True, "pages": out}


def save_status_page(data_dir: Path | str, body: dict[str, Any]) -> dict[str, Any]:
    raw_slug = str(body.get("slug") or "").strip().lower()
    raw_slug = re.sub(r"[^a-z0-9-]+", "-", raw_slug).strip("-")
    if not _SLUG_RE.fullmatch(raw_slug):
        return {"ok": False, "error": "Slug must be 2-49 lowercase letters, digits, or hyphens"}
    with _STATE_LOCK:
        st = _load_state(data_dir)
        pages = st.setdefault("status_pages", {})
        cur = pages.get(raw_slug) or {}
        pw_hash = cur.get("password_hash") or ""
        if body.get("clear_password"):
            pw_hash = ""
        elif body.get("password"):
            pw_hash = _hash_secret(str(body["password"]))
        sp = {
            "slug": raw_slug,
            "customer_id": str(body.get("customer_id") or cur.get("customer_id") or "").strip()[:64],
            "site": str(body.get("site") if "site" in body else cur.get("site") or "").strip()[:80],
            "title": str(body.get("title") or cur.get("title") or raw_slug.title()).strip()[:120],
            "subtitle": str(body.get("subtitle") or cur.get("subtitle") or "Live Infrastructure & Service Status").strip()[:200],
            "enabled": bool(body.get("enabled", True)),
            "password_hash": pw_hash,
            "show_wan": bool(body.get("show_wan", True)),
            "show_maintenance": bool(body.get("show_maintenance", True)),
            "custom_notice": str(body.get("custom_notice") or "").strip()[:500],
            "updated_at": _now_iso_utc(),
        }
        pages[raw_slug] = sp
        _save_state(data_dir, st)
        safe = {k: v for k, v in sp.items() if k != "password_hash"}
        safe["password_protected"] = bool(pw_hash)
    return {"ok": True, "page": safe}


def delete_status_page(data_dir: Path | str, slug: str) -> dict[str, Any]:
    with _STATE_LOCK:
        st = _load_state(data_dir)
        if slug not in (st.get("status_pages") or {}):
            return {"ok": False, "error": "Status page not found"}
        del st["status_pages"][slug]
        _save_state(data_dir, st)
    return {"ok": True, "deleted": slug}


def build_status_page_payload(
    data_dir: Path | str,
    slug: str,
    password: str = "",
    rmm_agents: list[dict[str, Any]] | None = None,
    maint_windows: list[dict[str, Any]] | None = None,
    topology: dict[str, Any] | None = None,
) -> dict[str, Any]:
    with _STATE_LOCK:
        st = _load_state(data_dir)
        sp = (st.get("status_pages") or {}).get(slug)
        if not sp or not sp.get("enabled"):
            return {"ok": False, "error": "Status page not found", "_status": 404}
        if sp.get("password_hash") and not _verify_secret(password, sp["password_hash"]):
            return {"ok": False, "password_required": True, "title": sp.get("title"), "error": "Password required", "_status": 401}
        cust_id = sp.get("customer_id") or ""
        site_filter = sp.get("site") or ""
        open_tickets = [
            {"id": t["id"], "title": t["title"], "priority": t["priority"], "status": t["status"], "updated_at": t["updated_at"]}
            for t in (st.get("tickets") or [])
            if t.get("status") in ("open", "in_progress")
            and (not cust_id or t.get("customer_id") == cust_id)
            and (not site_filter or str(t.get("site") or "").lower() == site_filter.lower())
        ][:10]

    agents = [
        a for a in (rmm_agents or [])
        if not a.get("revoked")
        and (not cust_id or a.get("customer_id") == cust_id)
        and (not site_filter or str(a.get("site") or "").lower() == site_filter.lower())
    ]
    online_ag = sum(1 for a in agents if a.get("online"))
    nodes = (topology or {}).get("nodes") or []
    crit_nodes = [
        n for n in nodes
        if n.get("critical")
        and (not cust_id or str(n.get("customer_id") or n.get("customer") or "") == cust_id)
        and (not site_filter or str(n.get("site") or n.get("building") or "").lower() == site_filter.lower())
    ]
    online_crit = sum(1 for n in crit_nodes if n.get("online", True))
    mw = [
        w for w in (maint_windows or [])
        if (not cust_id or w.get("customer_id") == cust_id)
        and (not site_filter or not w.get("site") or str(w.get("site") or "").lower() == site_filter.lower())
    ]

    overall = "operational"
    if any(not n.get("online", True) for n in crit_nodes) or (agents and online_ag < len(agents)):
        overall = "degraded"
    if (crit_nodes and online_crit == 0) or (agents and online_ag == 0):
        overall = "outage"

    return {
        "ok": True,
        "slug": slug,
        "customer_id": cust_id,
        "site": site_filter,
        "title": sp.get("title"),
        "subtitle": sp.get("subtitle"),
        "custom_notice": sp.get("custom_notice") or "",
        "overall_status": overall,
        "generated_at": _now_iso_utc(),
        "summary": {
            "agents_online": online_ag,
            "agents_total": len(agents),
            "critical_services_online": online_crit,
            "critical_services_total": len(crit_nodes),
            "active_incidents": len(open_tickets),
        },
        "components": [
            {"name": a.get("hostname") or a.get("agent_id"), "site": a.get("site") or "", "role": a.get("device_role") or "workstation", "status": "operational" if a.get("online") else "outage"}
            for a in agents[:60]
        ],
        "incidents": open_tickets,
        "maintenance_windows": mw[:10] if sp.get("show_maintenance") else [],
    }


def render_status_page_html(payload: dict[str, Any], brand_name: str = "LAN NOC") -> str:
    if payload.get("password_required"):
        title = _html.escape(str(payload.get("title") or brand_name))
        return f"""<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>{title}</title>
<style>body{{margin:0;background:#0b1220;color:#e2e8f0;font-family:system-ui,sans-serif;display:flex;min-height:100vh;align-items:center;justify-content:center}}
.card{{background:#111c32;border:1px solid #1e293b;border-radius:12px;padding:28px;max-width:360px;width:90%}}
input{{width:100%;box-sizing:border-box;padding:10px;border-radius:8px;border:1px solid #334155;background:#0f172a;color:#fff;margin:10px 0}}
button{{width:100%;padding:10px;border-radius:8px;border:0;background:#0284c7;color:#fff;font-weight:600;cursor:pointer}}</style></head>
<body><form class="card" method="GET"><h2 style="margin:0 0 6px">{title}</h2><p style="color:#94a3b8;font-size:13px;margin:0 0 12px">This status page is password-protected.</p>
<input type="password" name="pw" placeholder="Enter status page password" required autofocus><button type="submit">Unlock Status Page</button></form></body></html>"""

    st_map = {"operational": ("#10b981", "All Systems Operational"), "degraded": ("#f59e0b", "Partial Degradation"), "outage": ("#ef4444", "Service Outage")}
    col, st_lbl = st_map.get(payload.get("overall_status") or "operational", ("#10b981", "Operational"))
    title = _html.escape(str(payload.get("title") or brand_name))
    sub = _html.escape(str(payload.get("subtitle") or ""))
    notice = _html.escape(str(payload.get("custom_notice") or ""))
    comps_html = "".join(
        f"<div class='row'><span>{_html.escape(c['name'])} <small style='color:#64748b'>{_html.escape(c.get('site',''))}</small></span>"
        f"<span style='color:{'#10b981' if c['status']=='operational' else '#ef4444'};font-weight:600'>{c['status'].upper()}</span></div>"
        for c in (payload.get("components") or [])
    ) or "<div class='row' style='color:#64748b'>No monitored endpoints assigned yet.</div>"
    inc_html = "".join(
        f"<div class='row'><span><b>{_html.escape(i['id'])}</b> {_html.escape(i['title'])}</span><span style='color:#f59e0b'>{_html.escape(i['status'].upper())}</span></div>"
        for i in (payload.get("incidents") or [])
    ) or "<div class='row' style='color:#64748b'>No active incidents.</div>"
    mw_html = "".join(
        f"<div class='row'><span>{_html.escape(w.get('name','Maintenance'))}</span><span style='color:#38bdf8'>{_html.escape(str(w.get('start_iso',''))[:16])}</span></div>"
        for w in (payload.get("maintenance_windows") or [])
    ) or "<div class='row' style='color:#64748b'>No upcoming maintenance windows.</div>"

    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>{title}</title>
<style>body{{margin:0;background:#0b1220;color:#e2e8f0;font-family:system-ui,sans-serif;padding:28px 16px}}
.wrap{{max-width:780px;margin:0 auto}}.banner{{background:{col}22;border:1px solid {col};border-radius:10px;padding:16px 20px;margin:18px 0;font-weight:700;color:{col}}}
.box{{background:#111c32;border:1px solid #1e293b;border-radius:10px;padding:16px;margin-bottom:16px}}
.row{{display:flex;justify-content:space-between;padding:8px 0;border-bottom:1px solid #1e293b;font-size:14px}}.row:last-child{{border-bottom:0}}</style></head>
<body><div class="wrap"><h1 style="margin:0">{title}</h1><div style="color:#94a3b8;font-size:14px;margin-top:4px">{sub}</div>
<div class="banner">{st_lbl}</div>{f'<div class="box" style="border-color:#38bdf8">{notice}</div>' if notice else ''}
<div class="box"><h3 style="margin:0 0 10px">Monitored Endpoints</h3>{comps_html}</div>
<div class="box"><h3 style="margin:0 0 10px">Active Incidents</h3>{inc_html}</div>
<div class="box"><h3 style="margin:0 0 10px">Scheduled Maintenance</h3>{mw_html}</div>
<div style="color:#64748b;font-size:12px;text-align:center">Powered by {_html.escape(brand_name)} · Updated {_html.escape(str(payload.get('generated_at',''))[:19])} UTC</div></div></body></html>"""


# ===========================================================================
# 17.4 Local AI Root-Cause Correlator (Ollama / Local NPU + Heuristic Fallback)
# ===========================================================================

def correlate_root_cause(
    data_dir: Path | str,
    topology: dict[str, Any] | None = None,
    rmm_agents: list[dict[str, Any]] | None = None,
    ollama_url: str = "",
    ollama_model: str = "",
) -> dict[str, Any]:
    nodes = (topology or {}).get("nodes") or []
    offline_nodes = [n for n in nodes if n.get("online") is False]
    agents = [a for a in (rmm_agents or []) if not a.get("revoked")]
    offline_agents = [a for a in agents if not a.get("online")]
    alert_spikes = []
    for a in agents:
        for al in (a.get("alerts") or []):
            alert_spikes.append({"hostname": a.get("hostname"), "severity": al.get("severity"), "message": al.get("message") or al.get("title")})
    with _STATE_LOCK:
        st = _load_state(data_dir)
        drifted_devs = []
        for dev_id, entry in (st.get("config_backups") or {}).items():
            snaps = entry.get("snapshots") or []
            if len(snaps) >= 2:
                base = next((s for s in snaps if s["id"] == entry.get("baseline_id")), snaps[0])
                if base["sha256"] != snaps[-1]["sha256"]:
                    drifted_devs.append({"device_id": dev_id, "label": entry.get("device_label") or dev_id})

    # Build deterministic local correlation first (zero cloud leak, instant)
    signals = []
    probable_cause = "No active multi-device outage detected; fleet appears healthy."
    confidence = 0.85
    remediation_script = "# Fleet healthy — run routine verification\nhostname && uptime"

    if drifted_devs and (offline_nodes or offline_agents):
        probable_cause = (
            f"Configuration drift on {drifted_devs[0]['label']} coincides with "
            f"{len(offline_nodes)} offline network node(s) and {len(offline_agents)} offline RMM agent(s). "
            "A recent VLAN, ACL, or routing change likely severed upstream connectivity."
        )
        confidence = 0.91
        remediation_script = f"# Inspect recent config diff on {drifted_devs[0]['label']} and verify gateway reachability\nping -c 4 1.1.1.1"
    elif len(offline_nodes) >= 2 or len(offline_agents) >= 2:
        sites = sorted({str(n.get("site") or n.get("building") or "Primary") for n in offline_nodes} | {str(a.get("site") or "Primary") for a in offline_agents})
        probable_cause = (
            f"Simultaneous outage across {len(offline_nodes) + len(offline_agents)} endpoints in {', '.join(sites[:3])}. "
            "Pattern indicates an upstream switch, firewall, or ISP/WAN link failure rather than isolated endpoint crashes."
        )
        confidence = 0.88
        remediation_script = "# Check upstream gateway & DNS resolution from an online peer\nip route; ping -c 3 $(ip route | awk '/default/{print $3; exit}')"
    elif alert_spikes:
        top = alert_spikes[0]
        probable_cause = (
            f"Elevated log/event alert activity ({len(alert_spikes)} active alert(s)), led by "
            f"{top.get('hostname')}: {top.get('message')}. Check recent patches or auth brute-force attempts."
        )
        confidence = 0.82
        remediation_script = "# Inspect recent critical system logs\njournalctl -p err -n 40 --no-pager 2>/dev/null || wevtutil qe System /c:20 /rd:true /f:text"

    if offline_nodes:
        signals.append(f"{len(offline_nodes)} offline topology node(s)")
    if offline_agents:
        signals.append(f"{len(offline_agents)} offline RMM agent(s)")
    if alert_spikes:
        signals.append(f"{len(alert_spikes)} active RMM/log alert(s)")
    if drifted_devs:
        signals.append(f"{len(drifted_devs)} switch/router config drift(s)")

    engine = "local_heuristic"
    # Optional local Ollama refinement (never sends data to cloud)
    if ollama_url and ollama_url.startswith(("http://127.0.0.1", "http://localhost", "http://192.168.", "http://10.", "http://172.")):
        try:
            prompt = (
                "You are a local NOC root-cause correlator. Given these signals: "
                f"{json.dumps({'signals': signals, 'offline_nodes': [n.get('label') for n in offline_nodes[:8]], 'offline_agents': [a.get('hostname') for a in offline_agents[:8]], 'alerts': alert_spikes[:6], 'drifted': drifted_devs[:4]})}. "
                "Reply with a concise 2-sentence root cause summary."
            )
            req = urllib.request.Request(
                ollama_url.rstrip("/") + "/api/generate",
                data=json.dumps({"model": ollama_model or "llama3.2", "prompt": prompt, "stream": False}).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=8) as resp:
                oj = json.loads(resp.read().decode("utf-8"))
                if oj.get("response"):
                    probable_cause = str(oj["response"]).strip()[:1200]
                    engine = f"ollama:{ollama_model or 'llama3.2'}"
        except Exception:
            pass

    return {
        "ok": True,
        "engine": engine,
        "generated_at": _now_iso_utc(),
        "confidence": confidence,
        "signals": signals,
        "impacted_count": len(offline_nodes) + len(offline_agents),
        "drifted_devices": drifted_devs,
        "summary": probable_cause,
        "suggested_script": remediation_script,
    }


# ===========================================================================
# 17.6 Active-Passive High Availability (HA) Failover
# ===========================================================================

def get_ha_config(data_dir: Path | str) -> dict[str, Any]:
    with _STATE_LOCK:
        st = _load_state(data_dir)
        return {"ok": True, "ha": dict(st.get("ha_config") or _default_state()["ha_config"])}


def save_ha_config(data_dir: Path | str, body: dict[str, Any]) -> dict[str, Any]:
    standbys = []
    raw_sb = body.get("standby_urls")
    if isinstance(raw_sb, str):
        raw_sb = [x.strip() for x in re.split(r"[\r\n,]+", raw_sb) if x.strip()]
    if isinstance(raw_sb, list):
        for u in raw_sb[:6]:
            s = str(u).strip().rstrip("/")
            if s.startswith(("http://", "https://")):
                standbys.append(s)
    primary = str(body.get("primary_url") or "").strip().rstrip("/")
    if primary and not primary.startswith(("http://", "https://")):
        return {"ok": False, "error": "primary_url must start with http:// or https://"}
    with _STATE_LOCK:
        st = _load_state(data_dir)
        ha = st.setdefault("ha_config", _default_state()["ha_config"])
        ha["enabled"] = bool(body.get("enabled", False))
        ha["primary_url"] = primary
        ha["standby_urls"] = standbys
        ha["failover_threshold"] = max(1, min(10, int(body.get("failover_threshold") or 3)))
        ha["health_check_sec"] = max(10, min(300, int(body.get("health_check_sec") or 30)))
        _save_state(data_dir, st)
        return {"ok": True, "ha": dict(ha)}


def probe_ha_peers(data_dir: Path | str) -> dict[str, Any]:
    with _STATE_LOCK:
        st = _load_state(data_dir)
        ha = dict(st.get("ha_config") or _default_state()["ha_config"])
    urls = ([ha["primary_url"]] if ha.get("primary_url") else []) + list(ha.get("standby_urls") or [])
    results = {}
    for u in urls:
        t0 = time.monotonic()
        try:
            req = urllib.request.Request(u + "/api/health", method="GET")
            with urllib.request.urlopen(req, timeout=4) as resp:
                results[u] = {"online": resp.status == 200, "status": resp.status, "latency_ms": round((time.monotonic() - t0) * 1000, 1)}
        except Exception as exc:
            results[u] = {"online": False, "error": str(exc)[:120], "latency_ms": round((time.monotonic() - t0) * 1000, 1)}
    with _STATE_LOCK:
        st = _load_state(data_dir)
        st["ha_config"]["last_check"] = _now_iso_utc()
        st["ha_config"]["standby_status"] = results
        _save_state(data_dir, st)
    return {"ok": True, "checked_at": _now_iso_utc(), "peers": results}


# ===========================================================================
# 17.7 Global Top-Bar Feature Visibility (Single-User; Map & Settings locked ON)
# ===========================================================================

def get_ui_visibility(data_dir: Path | str) -> dict[str, Any]:
    with _STATE_LOCK:
        st = _load_state(data_dir)
        vis = dict(st.get("ui_visibility") or {"hidden_tabs": []})
    # Enforce hard invariant: 'map' and 'settings' can NEVER be hidden
    hidden = [t for t in (vis.get("hidden_tabs") or []) if t in _TOGGLEABLE_TABS]
    return {"ok": True, "hidden_tabs": hidden, "toggleable_tabs": list(_TOGGLEABLE_TABS), "locked_tabs": ["map", "settings"]}


def save_ui_visibility(data_dir: Path | str, body: dict[str, Any]) -> dict[str, Any]:
    raw = body.get("hidden_tabs")
    if not isinstance(raw, list):
        return {"ok": False, "error": "hidden_tabs must be a list"}
    # Strip 'map', 'settings', or any unknown tab id so single-user mode can never lock itself out
    hidden = sorted({str(t).strip().lower() for t in raw if str(t).strip().lower() in _TOGGLEABLE_TABS})
    with _STATE_LOCK:
        st = _load_state(data_dir)
        st["ui_visibility"] = {"hidden_tabs": hidden}
        _save_state(data_dir, st)
    return {"ok": True, "hidden_tabs": hidden, "locked_tabs": ["map", "settings"]}


# ===========================================================================
# 17.8 Unified Scheduled Reports Center (6 MSP/RMM Reports)
# ===========================================================================

def list_report_schedules(data_dir: Path | str) -> dict[str, Any]:
    with _STATE_LOCK:
        st = _load_state(data_dir)
        return {
            "ok": True,
            "schedules": list(st.get("report_schedules") or []),
            "history": list(st.get("report_history") or [])[-30:],
            "available_types": list(SCHEDULABLE_REPORTS),
        }


def save_report_schedule(data_dir: Path | str, body: dict[str, Any]) -> dict[str, Any]:
    name = str(body.get("name") or "").strip()[:120]
    if not name:
        return {"ok": False, "error": "Schedule name is required"}
    rtypes = [r for r in (body.get("report_types") or ["patch_summary"]) if r in SCHEDULABLE_REPORTS][:12]
    if not rtypes:
        rtypes = ["patch_summary"]
    freq = str(body.get("frequency") or "weekly").strip().lower()
    if freq not in ("daily", "weekly", "monthly"):
        freq = "weekly"
    rid = str(body.get("id") or f"rpt_{secrets.token_hex(5)}")
    sched = {
        "id": rid,
        "name": name,
        "report_types": rtypes,
        "frequency": freq,
        "run_hour": max(0, min(23, int(body.get("run_hour") if body.get("run_hour") is not None else 7))),
        "customer_id": str(body.get("customer_id") or "").strip()[:64],
        "recipients": [r for r in (str(x).strip() for x in (body.get("recipients") if isinstance(body.get("recipients"), list) else str(body.get("recipients") or "").replace(";", ",").split(","))) if _EMAIL_RE.match(r)][:10],
        "channels": ["email"],
        "enabled": bool(body.get("enabled", True)),
        "updated_at": _now_iso_utc(),
    }
    with _STATE_LOCK:
        st = _load_state(data_dir)
        arr = st.setdefault("report_schedules", [])
        idx = next((i for i, x in enumerate(arr) if x.get("id") == rid), None)
        if idx is not None:
            for k in ("last_run", "last_status", "last_error", "last_period", "last_attempt_ts"):
                if arr[idx].get(k) is not None:
                    sched[k] = arr[idx][k]
            arr[idx] = sched
        else:
            # The first e-mail goes out in the next period; "Send now" sends one straight away.
            sched["last_period"] = report_period_key(freq, _dt.now(timezone.utc))
            arr.append(sched)
        _save_state(data_dir, st)
    return {"ok": True, "schedule": sched}


def delete_report_schedule(data_dir: Path | str, sched_id: str) -> dict[str, Any]:
    with _STATE_LOCK:
        st = _load_state(data_dir)
        before = len(st.get("report_schedules", []))
        st["report_schedules"] = [s for s in st.get("report_schedules", []) if s.get("id") != sched_id]
        if len(st["report_schedules"]) == before:
            return {"ok": False, "error": "Report schedule not found"}
        _save_state(data_dir, st)
    return {"ok": True, "deleted": sched_id}


# Support end dates (vendor standard support; Debian: end of LTS). Checked against today's date, so the report
# stays right without code changes until a new release line appears.
_OS_SUPPORT_END = {
    ("windows", "7"): "2020-01-14", ("windows", "8"): "2016-01-12", ("windows", "8.1"): "2023-01-10",
    ("windows", "10"): "2025-10-14",
    ("server", "2008"): "2020-01-14", ("server", "2012"): "2023-10-10", ("server", "2016"): "2027-01-12",
    ("server", "2019"): "2029-01-09", ("server", "2022"): "2031-10-14",
    ("ubuntu", "16.04"): "2021-04-30", ("ubuntu", "18.04"): "2023-05-31", ("ubuntu", "20.04"): "2025-05-29",
    ("ubuntu", "22.04"): "2027-06-01", ("ubuntu", "24.04"): "2029-05-31",
    ("debian", "9"): "2022-06-30", ("debian", "10"): "2024-06-30", ("debian", "11"): "2026-08-31", ("debian", "12"): "2028-06-30",
    ("centos", "7"): "2024-06-30", ("centos", "8"): "2021-12-31",
}


def os_support_end(os_version: str) -> tuple[str, str]:
    """(product line, support end date) for an agent's os_version, or ("", "") when unknown."""
    v = str(os_version or "").lower()
    m = re.search(r"windows server (\d{4})", v)
    if m:
        return f"Windows Server {m.group(1)}", _OS_SUPPORT_END.get(("server", m.group(1)), "")
    m = re.search(r"windows (11|10|8\.1|8|7)\b", v)
    if m:
        ver = m.group(1)
        # Some agents report Windows 11 as "Windows 10" (registry ProductName); build 22000+ is Windows 11.
        b = re.search(r"\b(2[2-9]\d{3})\b", v)
        if ver == "10" and b:
            ver = "11"
        return f"Windows {ver}", _OS_SUPPORT_END.get(("windows", ver), "")
    m = re.search(r"ubuntu (\d\d\.\d\d)", v)
    if m:
        return f"Ubuntu {m.group(1)}", _OS_SUPPORT_END.get(("ubuntu", m.group(1)), "")
    m = re.search(r"debian\D*(\d+)", v)
    if m:
        return f"Debian {m.group(1)}", _OS_SUPPORT_END.get(("debian", m.group(1)), "")
    m = re.search(r"centos\D*(\d)", v)
    if m:
        return f"CentOS {m.group(1)}", _OS_SUPPORT_END.get(("centos", m.group(1)), "")
    return "", ""


def _encryption_state(a: dict[str, Any]) -> str:
    """protected / not_protected / unknown, from the inventory scan, else the heartbeat's BitLocker flag."""
    st = str((((a.get("inventory") or {}).get("encryption") or {}).get("status")) or "").strip().lower()
    if st in ("protected", "encrypted", "on", "active", "1"):
        return "protected"
    if st in ("unprotected", "unencrypted", "off", "0", "not_protected"):
        return "not_protected"
    bl = (a.get("telemetry") or {}).get("bitlocker_active")
    if bl is True:
        return "protected"
    if bl is False:
        return "not_protected"
    return "unknown"


def _in_scope(agent: dict[str, Any], customer_id: str, allowed_customers: Any) -> bool:
    cid = str(agent.get("customer_id") or "")
    if allowed_customers is not None and cid not in allowed_customers:
        return False
    return not customer_id or customer_id == "all" or cid == customer_id


def generate_report(
    data_dir: Path | str,
    report_type: str,
    customer_id: str = "",
    rmm_agents: list[dict[str, Any]] | None = None,
    rmm_audit: list[dict[str, Any]] | None = None,
    brand_name: str = "LAN NOC",
    terminal_sessions: list[dict[str, Any]] | None = None,
    allowed_customers: Any = None,
) -> dict[str, Any]:
    """allowed_customers: None = every customer; otherwise the customer IDs this user's role may see."""
    if report_type not in _REPORT_TYPES:
        return {"ok": False, "error": f"Unknown report_type '{report_type}'"}
    agents = [a for a in (rmm_agents or []) if not a.get("revoked") and _in_scope(a, customer_id, allowed_customers)]
    scoped = bool(customer_id and customer_id != "all") or allowed_customers is not None
    agent_ids = {a.get("agent_id") for a in agents}
    now_dt = _dt.now(timezone.utc)
    now_iso = _now_iso_utc()
    rows: list[dict[str, Any]] = []
    summary: dict[str, Any] = {"endpoints": len(agents)}
    title = report_type.replace("_", " ").title()

    if report_type == "patch_summary":
        title = "Patch Summary Report (Missing, Needed & Critical)"
        crit_total = needed_total = blocked_total = uptodate = not_scanned = reboot_cnt = 0
        for a in agents:
            tel = a.get("telemetry") or {}
            pend = int(tel.get("pending_updates") or 0)
            sec = int(tel.get("security_updates") or 0)
            blk = len(a.get("blocked_updates") or [])
            scanned = bool(tel.get("updates_scanned_at"))
            if not scanned:
                not_scanned += 1
                status = "Not scanned"
            else:
                crit_total += sec
                needed_total += max(0, pend - sec)
                blocked_total += blk
                status = "Up-to-Date" if pend == 0 else ("Critical" if sec > 0 else "Needed")
                if pend == 0:
                    uptodate += 1
            rows.append({
                "hostname": a.get("hostname"), "customer": a.get("customer_name") or "", "site": a.get("site") or "",
                "os": a.get("os") or "", "critical": sec if scanned else "", "needed": max(0, pend - sec) if scanned else "",
                "blocked": blk,
                "reboot_pending": {True: "Yes", False: "No"}.get(tel.get("reboot_pending"), "Unknown"),
                "last_scan": str(tel.get("updates_scanned_at") or "")[:16].replace("T", " "), "status": status,
            })
            reboot_cnt += 1 if tel.get("reboot_pending") is True else 0
        summary.update({"critical": crit_total, "needed": needed_total, "blocked": blocked_total, "up_to_date": uptodate, "not_scanned": not_scanned, "reboot_pending": reboot_cnt})

    elif report_type == "disk_smart_health":
        title = "Disk Space, S.M.A.R.T. & Hardware Health Report"
        warn_disks = smart_warn = stale = no_smart = 0
        for a in agents:
            tel = a.get("telemetry") or {}
            hw = (a.get("inventory") or {}).get("hardware_health") or {}
            disks = tel.get("disks") or []
            max_pct = max([float(d.get("used_pct") or 0) for d in disks] or [0.0])
            if max_pct >= 80:
                warn_disks += 1
            hw_disks = hw.get("disks") or []
            bad_smart = [d for d in hw_disks if str(d.get("health") or "OK").upper() not in ("OK", "HEALTHY", "PASSED")]
            if bad_smart:
                smart_warn += 1
                smart = "WARN"
            elif hw_disks:
                smart = "OK"
            else:
                no_smart += 1
                smart = "No data"  # no hardware scan yet, or a platform that reports no disk health
            if not a.get("online"):
                stale += 1
            rows.append({
                "hostname": a.get("hostname"), "online": bool(a.get("online")), "max_disk_pct": round(max_pct, 1) if disks else "",
                "smart_status": smart, "battery_pct": hw.get("battery_pct") if hw.get("battery_pct") is not None else "",
            })
        summary.update({"disks_over_80pct": warn_disks, "smart_warnings": smart_warn, "smart_no_data": no_smart, "offline_endpoints": stale})

    elif report_type == "security_encryption":
        title = "Security & Encryption Posture Report"
        counts = {"protected": 0, "not_protected": 0, "unknown": 0}
        no_escrow = alerts_tot = 0
        for a in agents:
            state = _encryption_state(a)
            counts[state] += 1
            if state == "protected" and not a.get("has_escrow_key"):
                no_escrow += 1
            al_cnt = len(a.get("alerts") or [])
            alerts_tot += al_cnt
            rows.append({
                "hostname": a.get("hostname"), "encryption": state.replace("_", " "), "escrow_key": bool(a.get("has_escrow_key")),
                "active_alerts": al_cnt, "agent_version": a.get("agent_version") or "",
            })
        summary.update({"encrypted": counts["protected"], "not_encrypted": counts["not_protected"], "encryption_unknown": counts["unknown"],
                        "encrypted_without_escrow_key": no_escrow, "active_alerts": alerts_tot})

    elif report_type == "software_eol":
        title = "Software Inventory & OS End-of-Life Report"
        eol = soon = unknown = 0
        for a in agents:
            osv = str(a.get("os_version") or a.get("os") or "")
            product, end = os_support_end(osv)
            if not product:
                status = "Unknown"
                unknown += 1
            elif not end:
                status = "Supported"
            else:
                days = (_dt.fromisoformat(end).replace(tzinfo=timezone.utc) - now_dt).days
                if days < 0:
                    status = "End of life"
                    eol += 1
                elif days <= 183:
                    status = f"Ends in {days} days"
                    soon += 1
                else:
                    status = "Supported"
            sw = (a.get("inventory") or {}).get("software") or []
            rows.append({
                "hostname": a.get("hostname"), "os_version": osv, "os_line": product, "support_ends": end,
                "status": status, "software_count": len(sw) if sw else "",
            })
        summary.update({"end_of_life": eol, "ending_within_6_months": soon, "os_unknown": unknown})

    elif report_type == "customer_exec_summary":
        title = f"{brand_name} — MSP Executive Summary"
        n = len(agents)
        online_cnt = sum(1 for a in agents if a.get("online"))
        scanned = [a for a in agents if (a.get("telemetry") or {}).get("updates_scanned_at")]
        patched_cnt = sum(1 for a in scanned if int((a.get("telemetry") or {}).get("pending_updates") or 0) == 0)
        enc_known = [a for a in agents if _encryption_state(a) != "unknown"]
        enc_cnt = sum(1 for a in enc_known if _encryption_state(a) == "protected")
        since = (now_dt - timedelta(days=30)).isoformat()
        with _STATE_LOCK:
            st = _load_state(data_dir)
            resolved_tkts = sum(
                1 for t in (st.get("tickets") or [])
                if t.get("status") in ("resolved", "closed") and str(t.get("updated_at") or "") >= since
                and (not scoped or t.get("customer_id") in ({customer_id} if customer_id and customer_id != "all" else set(allowed_customers or [])))
            )
        pct = lambda a, b: round(a / b * 100, 1) if b else "n/a"
        summary.update({
            "online_now_pct": pct(online_cnt, n),
            "patch_compliance_pct": pct(patched_cnt, len(scanned)),
            "not_scanned_for_updates": n - len(scanned),
            "encryption_pct": pct(enc_cnt, len(enc_known)),
            "encryption_unknown": n - len(enc_known),
            "tickets_resolved_30_days": resolved_tkts,
        })
        rows = [{"metric": k.replace("_", " ").title(), "value": v} for k, v in summary.items()]

    elif report_type == "rmm_audit_activity":
        title = "RMM Audit & Remote Access Activity Report"
        aud = list(rmm_audit or [])  # newest first
        if scoped:
            aud = [e for e in aud if e.get("agent_id") in agent_ids]
        act = lambda e: str(e.get("action") or "")
        summary.update({
            "remote_desktop_events": sum(1 for e in aud if act(e).startswith("rd_") or "_rd_" in act(e)),
            "script_events": sum(1 for e in aud if "command" in act(e) or "dispatch" in act(e) or "script" in act(e)),
            "escrow_key_reveals": sum(1 for e in aud if "escrow" in act(e) and ("reveal" in act(e) or "view" in act(e))),
            "total_events": len(aud),
        })
        summary.pop("endpoints", None)
        rows = [
            {"at": str(e.get("ts") or e.get("at") or "")[:19].replace("T", " "), "action": act(e), "actor": e.get("actor") or e.get("operator") or "",
             "hostname": e.get("hostname") or e.get("agent_id") or ""}
            for e in aud[:100]
        ]

    elif report_type == "terminal_usage":
        title = "Web Terminal Usage Report (last 30 days)"
        sess = [r for r in (terminal_sessions or []) if not scoped or r.get("agent_id") in agent_ids]
        rows = [{k: v for k, v in r.items() if k != "agent_id"} for r in sess]
        summary.pop("endpoints", None)  # enrolled-endpoint count says nothing about terminal use
        minutes = sum(float(r.get("minutes") or 0) for r in rows)
        summary.update({
            "sessions": len(rows),
            "users": len({r.get("user") for r in rows if r.get("user")}),
            "endpoints_accessed": len({r.get("endpoint") for r in rows if r.get("endpoint")}),
            "hours_total": round(minutes / 60, 1),
            "commands_typed": sum(int(r.get("commands") or 0) for r in rows),
            "with_ai_summary": sum(1 for r in rows if r.get("ai_summary")),
        })

    # Build CSV & Print-ready HTML
    csv_buf = io.StringIO()
    if rows:
        writer = csv.DictWriter(csv_buf, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)
    csv_text = csv_buf.getvalue()

    th = "".join(f"<th>{_html.escape(str(k).replace('_',' ').title())}</th>" for k in (rows[0].keys() if rows else ["Info"]))
    trs = "".join(
        "<tr>" + "".join(f"<td>{_html.escape(str(v))}</td>" for v in r.values()) + "</tr>"
        for r in rows
    ) or "<tr><td>No records matched the selected filter.</td></tr>"
    cards = "".join(
        f"<div class='kpi'><div class='kv'>{_html.escape(str(v))}</div><div class='kl'>{_html.escape(str(k).replace('_',' ').title())}</div></div>"
        for k, v in summary.items()
    )
    html_doc = f"""<!doctype html><html lang="en"><head><meta charset="utf-8"><title>{_html.escape(title)}</title>
<style>body{{font-family:system-ui,sans-serif;background:#0b1220;color:#e2e8f0;padding:24px}}
.kpis{{display:flex;flex-wrap:wrap;gap:12px;margin:16px 0}}.kpi{{background:#111c32;border:1px solid #1e293b;border-radius:8px;padding:12px 18px;min-width:130px}}
.kv{{font-size:22px;font-weight:700;color:#38bdf8}}.kl{{font-size:12px;color:#94a3b8}}
table{{width:100%;border-collapse:collapse;background:#111c32;border-radius:8px;overflow:hidden}}
th,td{{padding:9px 12px;border-bottom:1px solid #1e293b;text-align:left;font-size:13px}}th{{background:#0f172a;color:#94a3b8}}
@media print{{body{{background:#fff;color:#000}}.kpi,table,th{{background:#fff;color:#000;border-color:#ccc}}}}</style></head>
<body><h1>{_html.escape(title)}</h1><div style="color:#94a3b8;font-size:13px">{_html.escape(brand_name)} · Generated {now_iso[:19]} UTC</div>
<div class="kpis">{cards}</div><table><thead><tr>{th}</tr></thead><tbody>{trs}</tbody></table></body></html>"""

    rec = {"id": f"rh_{secrets.token_hex(4)}", "report_type": report_type, "title": title, "customer_id": customer_id, "generated_at": now_iso, "summary": summary}
    with _STATE_LOCK:
        st = _load_state(data_dir)
        st.setdefault("report_history", []).append(rec)
        st["report_history"] = st["report_history"][-50:]
        _save_state(data_dir, st)

    return {"ok": True, "report": rec, "summary": summary, "rows": rows, "csv": csv_text, "html": html_doc}


# ============================================================================
# LAN NOC Phase 20 (v61) Backend Features:
#   - 20.3 Unified Front-Page Omni-Search ("Search Everything Everywhere All at Once")
#   - 20.4 Configurable MSP Command Dashboard (Alternative First Page)
#   - 20.5 Integration-Sensitive Flow Builder Node Palette Status API
#   - 20.6 Multi-Tenant MSP Billing & Asset Seat Summary + CSV Export
#   - 20.7 Green Energy Power Scheduler (Off-Hours Shutdown + Morning WoL + kWh/Cost Savings)
#   - 20.8 Air-Gapped / Offline Bundle Updater & USB Audit-Pull Sync (SHA-256 Verified)
# ============================================================================

from lannoc_common import read_json as load_json_file, write_json as save_json_file


def _now_iso_plain() -> str:
    return datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")


def _safe_list_agents(data_dir: Path) -> list[dict[str, Any]]:
    raw = load_json_file(data_dir / "rmm_agents.json", {})
    if isinstance(raw, dict):
        if isinstance(raw.get("agents"), list):
            return [a for a in raw["agents"] if isinstance(a, dict)]
        if isinstance(raw.get("agents"), dict):
            return [v for v in raw["agents"].values() if isinstance(v, dict)]
        # Some builds store agents keyed directly by agent_id
        vals = [v for v in raw.values() if isinstance(v, dict) and (v.get("agent_id") or v.get("hostname"))]
        if vals:
            return vals
    if isinstance(raw, list):
        return [a for a in raw if isinstance(a, dict)]
    return []


def _safe_list_customers(data_dir: Path) -> list[dict[str, Any]]:
    # Customers are stored inside rmm_agents.json["customers"] (fallback to legacy rmm_customers.json)
    out: list[dict[str, Any]] = []
    seen: set[str] = set()
    for fname in ("rmm_agents.json", "rmm_customers.json"):
        raw = load_json_file(data_dir / fname, {})
        items = raw.get("customers") if isinstance(raw, dict) else raw
        if isinstance(items, list):
            for c in items:
                if isinstance(c, dict):
                    cid = str(c.get("id") or c.get("name") or "")
                    if cid and cid not in seen:
                        seen.add(cid)
                        out.append(c)
    return out


def _safe_list_tickets(data_dir: Path) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for fname in ("tickets.json", "change_requests.json", "v60_portal_tickets.json"):
        raw = load_json_file(data_dir / fname, [])
        items = raw.get("tickets") if isinstance(raw, dict) else raw
        if isinstance(items, list):
            for it in items:
                if isinstance(it, dict):
                    out.append(it)
    return out


def _safe_list_wiki(data_dir: Path) -> list[dict[str, Any]]:
    raw = load_json_file(data_dir / "v60_runbook_wiki.json", {})
    items = raw.get("articles") if isinstance(raw, dict) else raw
    return [a for a in items if isinstance(a, dict)] if isinstance(items, list) else []


def _safe_list_mdm(data_dir: Path) -> list[dict[str, Any]]:
    raw = load_json_file(data_dir / "v60_mdm_devices.json", {})
    items = raw.get("devices") if isinstance(raw, dict) else raw
    return [d for d in items if isinstance(d, dict)] if isinstance(items, list) else []


def _safe_list_warranties(data_dir: Path) -> list[dict[str, Any]]:
    raw = load_json_file(data_dir / "v60_hardware_warranties.json", {})
    items = raw.get("warranties") if isinstance(raw, dict) else raw
    if isinstance(items, dict):
        return [v for v in items.values() if isinstance(v, dict)]
    return [w for w in items if isinstance(w, dict)] if isinstance(items, list) else []


def _safe_list_flows(data_dir: Path) -> list[dict[str, Any]]:
    raw = load_json_file(data_dir / "automation_flows.json", {})
    items = raw.get("flows") if isinstance(raw, dict) else raw
    return [f for f in items if isinstance(f, dict)] if isinstance(items, list) else []


def _safe_list_alerts(data_dir: Path) -> list[dict[str, Any]]:
    for fname in ("alerts_history.json", "alert_log.json", "events.json"):
        raw = load_json_file(data_dir / fname, [])
        items = raw.get("alerts") or raw.get("events") if isinstance(raw, dict) else raw
        if isinstance(items, list) and items:
            return [a for a in items if isinstance(a, dict)]
    return []


# ---------------------------------------------------------------------------
# 20.3 Unified Front-Page Omni-Search ("Search Everything Everywhere All at Once")
# ---------------------------------------------------------------------------

# Settings cards are searched in the browser (lannoc-shell.js searchSettingsCards), where every card is known.
# Only cards outside Settings are listed here.
SETTINGS_SEARCH_CATALOG: list[dict[str, str]] = [
    {"id": "v59-dnsbl-audit-card", "cat": "audit", "action": "open_audit_card", "title": "DNSBL, Custom Domain Audit & MXToolbox Results", "keywords": "dnsbl mxtoolbox blacklist spf dmarc mx mailhost audit"},
]


def omni_search(
    data_dir: Path,
    topology: dict[str, Any] | None,
    query: str,
    limit_per_group: int = 8,
) -> dict[str, Any]:
    """Search simultaneously across devices, RMM agents, MDM, tickets, wiki, flows, alerts, customers, and settings."""
    q_raw = (query or "").strip()
    q = q_raw.lower()
    tokens = [tok for tok in q.split() if tok]

    def _matches(*fields: Any) -> bool:
        if not tokens:
            return True
        hay = " ".join(str(f or "") for f in fields).lower()
        return all(tok in hay for tok in tokens)

    groups: dict[str, list[dict[str, Any]]] = {
        "devices": [],
        "rmm_agents": [],
        "mdm_devices": [],
        "tickets": [],
        "wiki": [],
        "flows": [],
        "alerts": [],
        "customers": [],
        "settings": [],
    }

    # 1. Topology Devices
    nodes = (topology or {}).get("nodes") if isinstance(topology, dict) else []
    if isinstance(nodes, list):
        for n in nodes:
            if not isinstance(n, dict):
                continue
            ips = n.get("ips") if isinstance(n.get("ips"), list) else []
            ip_str = str(n.get("ip") or (ips[0] if ips else ""))
            if _matches(n.get("id"), n.get("label"), n.get("hostname"), ip_str, " ".join(str(x) for x in ips),
                        n.get("mac"), n.get("vendor"), n.get("type"), n.get("vlan"), n.get("zone"), n.get("notes")):
                groups["devices"].append({
                    "id": str(n.get("id") or ""),
                    "title": str(n.get("label") or n.get("hostname") or ip_str or n.get("id") or "Device"),
                    "subtitle": " · ".join(x for x in [ip_str, str(n.get("vendor") or ""), str(n.get("type") or "")] if x),
                    "status": "online" if n.get("online", True) else "offline",
                    "action": "focus_device",
                })
                if len(groups["devices"]) >= limit_per_group:
                    break

    # 2. RMM Endpoints
    _now_ts = time.time()
    for ag in _safe_list_agents(data_dir):
        if _matches(ag.get("agent_id"), ag.get("id"), ag.get("hostname"), ag.get("ip"), ag.get("os"), ag.get("site"),
                    ag.get("customer_id"), ag.get("device_role"), ag.get("serial"), ag.get("version"),
                    " ".join(ag.get("tags") or [])):
            _ls = ag.get("last_seen") or ag.get("last_seen_ts") or 0
            _is_on = bool(ag.get("online")) or (isinstance(_ls, (int, float)) and _ls > 0 and (_now_ts - float(_ls)) < 180)
            groups["rmm_agents"].append({
                "id": str(ag.get("agent_id") or ag.get("id") or ""),
                "title": str(ag.get("hostname") or ag.get("agent_id") or ag.get("id") or "Agent"),
                "subtitle": " · ".join(x for x in [str(ag.get("ip") or ""), str(ag.get("os") or ""), str(ag.get("site") or "")] if x),
                "status": "online" if _is_on else "offline",
                "action": "open_rmm_agent",
            })
            if len(groups["rmm_agents"]) >= limit_per_group:
                break

    # 3. MDM Devices (Intune / Workspace ONE)
    for m in _safe_list_mdm(data_dir):
        if _matches(m.get("id"), m.get("name"), m.get("serial"), m.get("os"), m.get("user"), m.get("source"), m.get("compliance")):
            groups["mdm_devices"].append({
                "id": str(m.get("id") or m.get("serial") or ""),
                "title": str(m.get("name") or m.get("serial") or "MDM Device"),
                "subtitle": " · ".join(x for x in [str(m.get("source") or "MDM"), str(m.get("os") or ""), str(m.get("compliance") or "")] if x),
                "status": str(m.get("compliance") or "unknown").lower(),
                "action": "open_rmm",
            })
            if len(groups["mdm_devices"]) >= limit_per_group:
                break

    # 4. Tickets & Change-Requests
    for tk in _safe_list_tickets(data_dir):
        if _matches(tk.get("id"), tk.get("title"), tk.get("subject"), tk.get("description"),
                    tk.get("device"), tk.get("customer"), tk.get("status"), tk.get("priority")):
            groups["tickets"].append({
                "id": str(tk.get("id") or ""),
                "title": str(tk.get("title") or tk.get("subject") or "Ticket"),
                "subtitle": " · ".join(x for x in [str(tk.get("status") or "open"), str(tk.get("priority") or ""), str(tk.get("device") or tk.get("customer") or "")] if x),
                "status": str(tk.get("status") or "open").lower(),
                "action": "open_tickets",
            })
            if len(groups["tickets"]) >= limit_per_group:
                break

    # 5. Runbook Wiki
    for wk in _safe_list_wiki(data_dir):
        if _matches(wk.get("id"), wk.get("title"), wk.get("category"), wk.get("content"), wk.get("scope"),
                    " ".join(wk.get("tags") or [])):
            groups["wiki"].append({
                "id": str(wk.get("id") or ""),
                "title": str(wk.get("title") or "Runbook"),
                "subtitle": " · ".join(x for x in [str(wk.get("category") or "SOP"), str(wk.get("scope") or "")] if x),
                "status": "wiki",
                "action": "open_wiki",
            })
            if len(groups["wiki"]) >= limit_per_group:
                break

    # 6. Automation Flows
    for fl in _safe_list_flows(data_dir):
        if _matches(fl.get("id"), fl.get("name"), fl.get("description"), fl.get("trigger")):
            groups["flows"].append({
                "id": str(fl.get("id") or ""),
                "title": str(fl.get("name") or "Flow"),
                "subtitle": str(fl.get("description") or ("Enabled" if fl.get("enabled", True) else "Disabled")),
                "status": "online" if fl.get("enabled", True) else "offline",
                "action": "open_flows",
            })
            if len(groups["flows"]) >= limit_per_group:
                break

    # 7. Alerts
    for al in _safe_list_alerts(data_dir)[:100]:
        if _matches(al.get("title"), al.get("message"), al.get("device"), al.get("severity"), al.get("category")):
            groups["alerts"].append({
                "id": str(al.get("id") or ""),
                "title": str(al.get("title") or al.get("message") or "Alert")[:100],
                "subtitle": " · ".join(x for x in [str(al.get("severity") or "info"), str(al.get("device") or ""), str(al.get("ts") or al.get("timestamp") or "")] if x),
                "status": str(al.get("severity") or "info").lower(),
                "action": "open_audit",
            })
            if len(groups["alerts"]) >= limit_per_group:
                break

    # 8. Customers / Sites
    for cu in _safe_list_customers(data_dir):
        if _matches(cu.get("id"), cu.get("name"), cu.get("site"), cu.get("contact"), cu.get("notes")):
            groups["customers"].append({
                "id": str(cu.get("id") or ""),
                "title": str(cu.get("name") or cu.get("id") or "Customer"),
                "subtitle": str(cu.get("site") or cu.get("contact") or "MSP Tenant"),
                "status": "tenant",
                "action": "open_customer",
            })
            if len(groups["customers"]) >= limit_per_group:
                break

    # 9. Settings & Audit Feature Cards
    for sc in SETTINGS_SEARCH_CATALOG:
        if _matches(sc["title"], sc["keywords"], sc["cat"], sc["id"]):
            act = sc.get("action") or "open_settings_card"
            groups["settings"].append({
                "id": sc["id"],
                "title": sc["title"],
                "subtitle": "Audit Tab" if act == "open_audit_card" else f"Settings → {sc['cat'].upper()}",
                "cat": sc["cat"],
                "status": "audit" if act == "open_audit_card" else "settings",
                "action": act,
            })
            if len(groups["settings"]) >= limit_per_group:
                break

    total = sum(len(v) for v in groups.values())
    return {
        "ok": True,
        "query": q_raw,
        "total": total,
        "groups": groups,
    }


# ---------------------------------------------------------------------------
# 20.4 Configurable MSP Command Dashboard (Alternative First Page)
# ---------------------------------------------------------------------------

def get_home_view_config(data_dir: Path) -> dict[str, Any]:
    cfg = load_json_file(data_dir / "home_view_config.json", {})
    if not isinstance(cfg, dict):
        cfg = {}
    default_view = str(cfg.get("default_home_view") or "map").lower()
    if default_view not in ("map", "msp"):
        default_view = "map"
    return {
        "default_home_view": default_view,
        "group_overrides": cfg.get("group_overrides") if isinstance(cfg.get("group_overrides"), dict) else {},
        "updated_at": str(cfg.get("updated_at") or ""),
    }


def save_home_view_config(data_dir: Path, payload: dict[str, Any]) -> dict[str, Any]:
    cur = get_home_view_config(data_dir)
    dv = str(payload.get("default_home_view") or cur["default_home_view"]).lower()
    if dv not in ("map", "msp"):
        dv = "map"
    overrides = payload.get("group_overrides")
    if not isinstance(overrides, dict):
        overrides = cur["group_overrides"]
    cleaned_overrides = {str(k): ("msp" if str(v).lower() == "msp" else "map") for k, v in overrides.items()}
    new_cfg = {
        "default_home_view": dv,
        "group_overrides": cleaned_overrides,
        "updated_at": _now_iso_plain(),
    }
    save_json_file(data_dir / "home_view_config.json", new_cfg)
    return {"ok": True, **new_cfg}


def _is_stale_7d(agent: dict[str, Any], now_ts: float) -> bool:
    ls = agent.get("last_seen_ts") or agent.get("last_seen_epoch")
    if isinstance(ls, (int, float)) and ls > 0:
        return (now_ts - float(ls)) > 7 * 86400
    iso = str(agent.get("last_seen") or "")
    if iso:
        try:
            dt = datetime.datetime.fromisoformat(iso.replace("Z", "+00:00"))
            return (now_ts - dt.timestamp()) > 7 * 86400
        except Exception:
            pass
    return False


def get_msp_dashboard_summary(data_dir: Path, topology: dict[str, Any] | None = None) -> dict[str, Any]:
    """Compute fleet-wide MSP Command Dashboard KPIs and per-customer health cards."""
    now_ts = time.time()
    agents = _safe_list_agents(data_dir)
    customers = _safe_list_customers(data_dir)
    tickets = _safe_list_tickets(data_dir)
    warranties = _safe_list_warranties(data_dir)
    alerts = _safe_list_alerts(data_dir)
    mdm_devices = _safe_list_mdm(data_dir)
    nodes = (topology or {}).get("nodes") if isinstance(topology, dict) else []
    if not isinstance(nodes, list):
        nodes = []

    total_agents = len(agents)
    online_agents = 0
    offline_agents = 0
    stale_agents = 0
    agents_needing_updates = 0
    critical_patches_total = 0
    av_ok = 0
    enc_ok = 0

    cust_map: dict[str, dict[str, Any]] = {}
    for c in customers:
        cid = str(c.get("id") or c.get("name") or "default")
        cust_map[cid] = {
            "customer_id": cid,
            "name": str(c.get("name") or cid),
            "site": str(c.get("site") or ""),
            "agents": 0,
            "online": 0,
            "needing_updates": 0,
            "unencrypted": 0,
            "open_tickets": 0,
        }

    for ag in agents:
        is_on = bool(ag.get("online"))
        if is_on:
            online_agents += 1
        else:
            offline_agents += 1
            if _is_stale_7d(ag, now_ts):
                stale_agents += 1

        tel = ag.get("telemetry") if isinstance(ag.get("telemetry"), dict) else {}
        pend = int(ag.get("pending_updates") or tel.get("pending_updates") or 0)
        crit = int(ag.get("critical_updates") or tel.get("critical_updates") or 0)
        if pend > 0 or crit > 0:
            agents_needing_updates += 1
            critical_patches_total += crit

        av_status = str(ag.get("av_status") or tel.get("av_status") or "").lower()
        if av_status in ("ok", "active", "protected", "enabled", "healthy") or ag.get("av_enabled") is True:
            av_ok += 1

        enc = ag.get("bitlocker_enabled") or ag.get("filevault_enabled") or tel.get("disk_encrypted")
        if enc is True or str(enc).lower() in ("on", "enabled", "encrypted", "active"):
            enc_ok += 1

        cid = str(ag.get("customer_id") or ag.get("site") or "default")
        if cid not in cust_map:
            cust_map[cid] = {
                "customer_id": cid,
                "name": "Default / Internal" if cid == "default" else cid,
                "site": str(ag.get("site") or ""),
                "agents": 0,
                "online": 0,
                "needing_updates": 0,
                "unencrypted": 0,
                "open_tickets": 0,
            }
        cm = cust_map[cid]
        cm["agents"] += 1
        if is_on:
            cm["online"] += 1
        if pend > 0 or crit > 0:
            cm["needing_updates"] += 1
        if not (enc is True or str(enc).lower() in ("on", "enabled", "encrypted", "active")):
            cm["unencrypted"] += 1

    open_tickets = 0
    sla_breaches = 0
    for tk in tickets:
        st = str(tk.get("status") or "open").lower()
        if st not in ("closed", "resolved", "completed", "done"):
            open_tickets += 1
            if tk.get("sla_breached") or str(tk.get("priority") or "").lower() == "critical":
                sla_breaches += 1
            cid = str(tk.get("customer_id") or tk.get("customer") or "default")
            if cid in cust_map:
                cust_map[cid]["open_tickets"] += 1

    expiring_warranties_90d = 0
    today = datetime.date.today()
    for w in warranties:
        exp = str(w.get("expires_at") or w.get("warranty_end") or "")[:10]
        if len(exp) == 10:
            try:
                d = datetime.date.fromisoformat(exp)
                if (d - today).days <= 90:
                    expiring_warranties_90d += 1
            except Exception:
                pass

    active_critical_alerts = sum(
        1 for a in alerts
        if str(a.get("severity") or "").lower() in ("critical", "error", "high") and not a.get("acked")
    )

    patch_compliance_pct = round(((total_agents - agents_needing_updates) / total_agents) * 100, 1) if total_agents else 100.0
    not_updated_pct = round((agents_needing_updates / total_agents) * 100, 1) if total_agents else 0.0
    av_protected_pct = round((av_ok / total_agents) * 100, 1) if total_agents else 100.0
    encryption_compliant_pct = round((enc_ok / total_agents) * 100, 1) if total_agents else 100.0

    customer_cards: list[dict[str, Any]] = []
    for cm in cust_map.values():
        ag_n = cm["agents"]
        p_pct = round(((ag_n - cm["needing_updates"]) / ag_n) * 100, 1) if ag_n else 100.0
        on_pct = round((cm["online"] / ag_n) * 100, 1) if ag_n else 100.0
        score = max(0, min(100, round(0.5 * on_pct + 0.35 * p_pct + 0.15 * (100 if cm["open_tickets"] == 0 else max(0, 100 - cm["open_tickets"] * 15)))))
        customer_cards.append({
            **cm,
            "patch_compliance_pct": p_pct,
            "online_pct": on_pct,
            "health_score": score,
            "status": "healthy" if score >= 85 else ("warning" if score >= 60 else "critical"),
        })
    customer_cards.sort(key=lambda x: (x["health_score"], -x["agents"]))

    return {
        "ok": True,
        "generated_at": _now_iso_plain(),
        "home_view_config": get_home_view_config(data_dir),
        "fleet": {
            "total_agents": total_agents,
            "online_agents": online_agents,
            "offline_agents": offline_agents,
            "stale_agents_7d": stale_agents,
            "topology_devices": len(nodes),
            "mdm_devices": len(mdm_devices),
        },
        "patching": {
            "patch_compliance_pct": patch_compliance_pct,
            "not_updated_pct": not_updated_pct,
            "agents_needing_updates": agents_needing_updates,
            "agents_up_to_date": max(0, total_agents - agents_needing_updates),
            "critical_patches_total": critical_patches_total,
        },
        "security": {
            "av_protected_pct": av_protected_pct,
            "encryption_compliant_pct": encryption_compliant_pct,
            "active_critical_alerts": active_critical_alerts,
        },
        "operations": {
            "open_tickets": open_tickets,
            "sla_breaches": sla_breaches,
            "expiring_warranties_90d": expiring_warranties_90d,
        },
        "customers": customer_cards,
    }


# ---------------------------------------------------------------------------
# 20.5 Integration-Sensitive Flow Builder Node Palette Status
# ---------------------------------------------------------------------------

def get_integrations_status(data_dir: Path, topology: dict[str, Any] | None = None) -> dict[str, Any]:
    """Return configured/enabled booleans for every Flow Builder integration block."""
    def _has_cfg(fname: str, key: str = "") -> bool:
        d = load_json_file(data_dir / fname, {})
        if not isinstance(d, dict) or not d:
            return False
        if key:
            return bool(d.get(key))
        return bool(d.get("enabled") or d.get("url") or d.get("host") or d.get("api_key") or d.get("token"))

    agents = _safe_list_agents(data_dir)
    nodes = (topology or {}).get("nodes") if isinstance(topology, dict) else []
    has_smart_plug = any(
        isinstance(n, dict) and (
            str(n.get("type") or "").lower() in ("smart_plug", "plug", "pdu", "ups")
            or bool(n.get("smart_plug") or n.get("tasmota_ip") or n.get("shelly_ip"))
        )
        for n in (nodes if isinstance(nodes, list) else [])
    ) or _has_cfg("homeassistant_config.json", "url")

    smtp_cfg = load_json_file(data_dir / "email_relay_config.json", {})
    has_email = isinstance(smtp_cfg, dict) and bool(smtp_cfg.get("host") or smtp_cfg.get("smtp_host") or smtp_cfg.get("provider"))

    psa_cfg = load_json_file(data_dir / "psa_config.json", {})
    if not isinstance(psa_cfg, dict):
        psa_cfg = {}

    integrations = {
        "core": True,
        "proxmox": _has_cfg("proxmox_config.json"),
        "smart_plugs": bool(has_smart_plug),
        "ansible": _has_cfg("ansible_config.json") or _has_cfg("semaphore_config.json"),
        "semaphore": _has_cfg("semaphore_config.json"),
        "rmm": len(agents) > 0 or _has_cfg("rmm_update_policy.json"),
        "email_relay": has_email,
        "checkmk": _has_cfg("checkmk_config.json"),
        "itglue": bool(psa_cfg.get("itglue_api_key")) or _has_cfg("itglue_config.json"),
        "netbox": bool(psa_cfg.get("netbox_url")) or _has_cfg("netbox_config.json"),
        "snipeit": bool(psa_cfg.get("snipeit_url")) or _has_cfg("snipeit_config.json"),
        "jsm": bool(psa_cfg.get("jsm_url") or psa_cfg.get("jira_url")) or _has_cfg("jsm_config.json"),
        "ai_triage": _has_cfg("ai_config.json") or _has_cfg("ollama_config.json") or bool(os.environ.get("OLLAMA_HOST")),
        "unifi": _has_cfg("unifi_config.json"),
        "homeassistant": _has_cfg("homeassistant_config.json"),
        "tickets": True,
    }
    settings_hints = {
        "proxmox": {"cat": "integrations", "label": "Settings → Integrations (Proxmox)"},
        "smart_plugs": {"cat": "integrations", "label": "Settings → Integrations (Smart Plugs / HA)"},
        "ansible": {"cat": "integrations", "label": "Settings → Integrations (Ansible / Semaphore)"},
        "semaphore": {"cat": "integrations", "label": "Settings → Integrations (Semaphore)"},
        "rmm": {"cat": "rmm", "label": "Settings → MSP & RMM"},
        "email_relay": {"cat": "alerts", "label": "Settings → Alerts & Notifications (Email Relay)"},
        "checkmk": {"cat": "integrations", "label": "Settings → Integrations (Checkmk)"},
        "itglue": {"cat": "integrations", "label": "Settings → Integrations (IT Glue)"},
        "netbox": {"cat": "integrations", "label": "Settings → Integrations (NetBox)"},
        "snipeit": {"cat": "integrations", "label": "Settings → Integrations (Snipe-IT)"},
        "jsm": {"cat": "integrations", "label": "Settings → Integrations (JSM Assets)"},
        "ai_triage": {"cat": "integrations", "label": "Settings → Integrations (Local Ollama AI)"},
    }
    return {"ok": True, "integrations": integrations, "settings_hints": settings_hints}


# ---------------------------------------------------------------------------
# 20.6 Multi-Tenant MSP Billing & Asset Seat Summary
# ---------------------------------------------------------------------------

DEFAULT_BILLING_RATES: dict[str, float] = {
    "server": 25.0,
    "workstation": 8.0,
    "network_gear": 12.0,
    "backup_seat": 10.0,
    "mdm_device": 4.0,
}


def get_msp_billing_rates(data_dir: Path) -> dict[str, Any]:
    raw = load_json_file(data_dir / "v61_billing_rates.json", {})
    if not isinstance(raw, dict):
        raw = {}
    rates = {k: float(raw.get(k, v)) for k, v in DEFAULT_BILLING_RATES.items()}
    return {
        "currency": str(raw.get("currency") or "EUR"),
        "rates": rates,
    }


def save_msp_billing_rates(data_dir: Path, payload: dict[str, Any]) -> dict[str, Any]:
    cur = get_msp_billing_rates(data_dir)
    rates = dict(cur["rates"])
    in_rates = payload.get("rates") if isinstance(payload.get("rates"), dict) else payload
    for k in DEFAULT_BILLING_RATES:
        if k in in_rates:
            try:
                rates[k] = max(0.0, round(float(in_rates[k]), 2))
            except Exception:
                pass
    currency = str(payload.get("currency") or cur["currency"]).upper()[:6]
    saved = {"currency": currency, **rates, "updated_at": _now_iso_plain()}
    save_json_file(data_dir / "v61_billing_rates.json", saved)
    return {"ok": True, "currency": currency, "rates": rates}


def get_msp_billing_summary(data_dir: Path, topology: dict[str, Any] | None = None, month: str = "") -> dict[str, Any]:
    """Auto-count billable Servers, Workstations, Network Gear, Backup & MDM seats per Customer."""
    billing_month = (month or datetime.date.today().strftime("%Y-%m"))[:7]
    rate_cfg = get_msp_billing_rates(data_dir)
    rates = rate_cfg["rates"]
    currency = rate_cfg["currency"]

    agents = _safe_list_agents(data_dir)
    customers = _safe_list_customers(data_dir)
    mdm_devices = _safe_list_mdm(data_dir)
    nodes = (topology or {}).get("nodes") if isinstance(topology, dict) else []
    if not isinstance(nodes, list):
        nodes = []

    rows: dict[str, dict[str, Any]] = {}

    def _ensure(cid: str, name: str = "") -> dict[str, Any]:
        key = cid or "default"
        if key not in rows:
            rows[key] = {
                "customer_id": key,
                "customer_name": name or ("Default / Internal" if key == "default" else key),
                "servers": 0,
                "workstations": 0,
                "network_gear": 0,
                "backup_seats": 0,
                "mdm_devices": 0,
            }
        return rows[key]

    for c in customers:
        _ensure(str(c.get("id") or c.get("name") or "default"), str(c.get("name") or ""))

    for ag in agents:
        cid = str(ag.get("customer_id") or ag.get("site") or "default")
        r = _ensure(cid)
        role = str(ag.get("device_role") or "").lower()
        os_str = str(ag.get("os") or "").lower()
        if role == "server" or "server" in os_str or "linux" in os_str:
            r["servers"] += 1
        else:
            r["workstations"] += 1
        if ag.get("backup_enabled") or ag.get("has_backup"):
            r["backup_seats"] += 1

    net_types = {"router", "switch", "firewall", "ap", "access_point", "gateway", "modem", "core_switch"}
    for n in nodes:
        if not isinstance(n, dict):
            continue
        ntype = str(n.get("type") or "").lower()
        if ntype in net_types:
            cid = str(n.get("customer_id") or n.get("site") or "default")
            _ensure(cid)["network_gear"] += 1

    for m in mdm_devices:
        cid = str(m.get("customer_id") or m.get("tenant") or "default")
        _ensure(cid)["mdm_devices"] += 1

    summary_rows: list[dict[str, Any]] = []
    grand_total = 0.0
    total_seats = 0
    for r in rows.values():
        seats = r["servers"] + r["workstations"] + r["network_gear"] + r["backup_seats"] + r["mdm_devices"]
        amount = round(
            r["servers"] * rates["server"]
            + r["workstations"] * rates["workstation"]
            + r["network_gear"] * rates["network_gear"]
            + r["backup_seats"] * rates["backup_seat"]
            + r["mdm_devices"] * rates["mdm_device"],
            2,
        )
        grand_total = round(grand_total + amount, 2)
        total_seats += seats
        summary_rows.append({**r, "total_seats": seats, "monthly_total": amount})

    summary_rows.sort(key=lambda x: (-x["monthly_total"], x["customer_name"]))
    return {
        "ok": True,
        "month": billing_month,
        "currency": currency,
        "rates": rates,
        "total_seats": total_seats,
        "grand_total": grand_total,
        "customers": summary_rows,
    }


def export_msp_billing_csv(data_dir: Path, topology: dict[str, Any] | None = None, month: str = "") -> str:
    data = get_msp_billing_summary(data_dir, topology, month)
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["Month", "Customer ID", "Customer Name", "Servers", "Workstations", "Network Gear", "Backup Seats", "MDM Devices", "Total Seats", f"Monthly Total ({data['currency']})"])
    def _csv_safe(v: Any) -> str:
        s = str(v if v is not None else "")
        return ("'" + s) if s and s[0] in ("=", "+", "-", "@", "\t", "\r") else s

    for r in data["customers"]:
        w.writerow([
            _csv_safe(data["month"]), _csv_safe(r["customer_id"]), _csv_safe(r["customer_name"]),
            r["servers"], r["workstations"], r["network_gear"], r["backup_seats"], r["mdm_devices"],
            r["total_seats"], f"{r['monthly_total']:.2f}",
        ])
    return buf.getvalue()


# ---------------------------------------------------------------------------
# 20.7 Green Energy Power Scheduler (Off-Hours Shutdown + Morning WoL)
# ---------------------------------------------------------------------------

def _calc_schedule_savings(sched: dict[str, Any]) -> dict[str, float]:
    targets = sched.get("targets") if isinstance(sched.get("targets"), list) else []
    n_dev = max(1, len(targets))
    watts = max(1.0, float(sched.get("watts_per_device") or 65.0))
    kwh_rate = max(0.01, float(sched.get("kwh_rate") or 0.18))
    days = sched.get("days") if isinstance(sched.get("days"), list) else ["mon", "tue", "wed", "thu", "fri"]
    days_per_week = max(1, min(7, len(days)))

    def _to_min(hhmm: str, default_min: int) -> int:
        try:
            parts = str(hhmm).split(":")
            return int(parts[0]) * 60 + int(parts[1])
        except Exception:
            return default_min

    off_m = _to_min(str(sched.get("shutdown_time") or "20:00"), 20 * 60)
    on_m = _to_min(str(sched.get("wake_time") or "07:00"), 7 * 60)
    off_hours = ((on_m - off_m) % (24 * 60)) / 60.0
    if off_hours <= 0:
        off_hours = 11.0

    monthly_kwh = round((n_dev * watts / 1000.0) * off_hours * (days_per_week * 4.33), 2)
    monthly_cost = round(monthly_kwh * kwh_rate, 2)
    annual_kwh = round(monthly_kwh * 12.0, 1)
    annual_cost = round(monthly_cost * 12.0, 2)
    annual_co2_kg = round(annual_kwh * 0.23, 1)
    return {
        "off_hours_per_day": round(off_hours, 1),
        "monthly_kwh_saved": monthly_kwh,
        "monthly_cost_saved": monthly_cost,
        "annual_kwh_saved": annual_kwh,
        "annual_cost_saved": annual_cost,
        "annual_co2_kg_saved": annual_co2_kg,
    }


def list_green_energy_schedules(data_dir: Path) -> dict[str, Any]:
    raw = load_json_file(data_dir / "v61_green_energy.json", {})
    items = raw.get("schedules") if isinstance(raw, dict) else []
    if not isinstance(items, list):
        items = []
    enriched = []
    tot_mkwh = 0.0
    tot_mcost = 0.0
    tot_co2 = 0.0
    currency = "EUR"
    for s in items:
        if not isinstance(s, dict):
            continue
        est = _calc_schedule_savings(s)
        if s.get("enabled", True):
            tot_mkwh += est["monthly_kwh_saved"]
            tot_mcost += est["monthly_cost_saved"]
            tot_co2 += est["annual_co2_kg_saved"]
        currency = str(s.get("currency") or currency)
        enriched.append({**s, "savings": est})
    return {
        "ok": True,
        "schedules": enriched,
        "totals": {
            "currency": currency,
            "monthly_kwh_saved": round(tot_mkwh, 2),
            "monthly_cost_saved": round(tot_mcost, 2),
            "annual_cost_saved": round(tot_mcost * 12.0, 2),
            "annual_co2_kg_saved": round(tot_co2, 1),
        },
    }


def save_green_energy_schedule(data_dir: Path, payload: dict[str, Any]) -> dict[str, Any]:
    cur = load_json_file(data_dir / "v61_green_energy.json", {"schedules": []})
    schedules = cur.get("schedules") if isinstance(cur, dict) and isinstance(cur.get("schedules"), list) else []
    sid = str(payload.get("id") or "").strip() or f"grn_{uuid.uuid4().hex[:10]}"
    targets = payload.get("targets")
    if isinstance(targets, str):
        targets = [x.strip() for x in targets.split(",") if x.strip()]
    if not isinstance(targets, list):
        targets = []
    days = payload.get("days")
    if not isinstance(days, list) or not days:
        days = ["mon", "tue", "wed", "thu", "fri"]
    rec = {
        "id": sid,
        "name": str(payload.get("name") or "Off-Hours Power Saver").strip()[:100],
        "targets": [str(t) for t in targets[:200]],
        "shutdown_time": str(payload.get("shutdown_time") or "20:00")[:5],
        "wake_time": str(payload.get("wake_time") or "07:00")[:5],
        "days": [str(d).lower()[:3] for d in days[:7]],
        "watts_per_device": max(1.0, float(payload.get("watts_per_device") or 65.0)),
        "kwh_rate": max(0.01, float(payload.get("kwh_rate") or 0.18)),
        "currency": str(payload.get("currency") or "EUR").upper()[:6],
        "enabled": bool(payload.get("enabled", True)),
        "updated_at": _now_iso_plain(),
    }
    schedules = [s for s in schedules if isinstance(s, dict) and s.get("id") != sid]
    schedules.append(rec)
    save_json_file(data_dir / "v61_green_energy.json", {"schedules": schedules})
    return {"ok": True, "schedule": {**rec, "savings": _calc_schedule_savings(rec)}}


def delete_green_energy_schedule(data_dir: Path, schedule_id: str) -> dict[str, Any]:
    cur = load_json_file(data_dir / "v61_green_energy.json", {"schedules": []})
    schedules = cur.get("schedules") if isinstance(cur, dict) and isinstance(cur.get("schedules"), list) else []
    before = len(schedules)
    schedules = [s for s in schedules if isinstance(s, dict) and s.get("id") != schedule_id]
    save_json_file(data_dir / "v61_green_energy.json", {"schedules": schedules})
    return {"ok": True, "deleted": len(schedules) < before}


def run_green_energy_schedule(data_dir: Path, schedule_id: str, action: str = "wake", dry_run: bool = True) -> dict[str, Any]:
    cur = list_green_energy_schedules(data_dir)
    sched = next((s for s in cur["schedules"] if s.get("id") == schedule_id), None)
    if not sched:
        return {"ok": False, "error": "Schedule not found"}
    act = "shutdown" if str(action).lower() == "shutdown" else "wake"
    targets = sched.get("targets") or []
    results = [
        {"target": t, "action": act, "status": "simulated" if dry_run else "queued"}
        for t in targets
    ]
    return {
        "ok": True,
        "schedule_id": schedule_id,
        "action": act,
        "dry_run": bool(dry_run),
        "target_count": len(results),
        "results": results,
        "executed_at": _now_iso_plain(),
    }


# ---------------------------------------------------------------------------
# 20.8 Air-Gapped / Offline Bundle Updater & USB Audit-Pull Sync
# ---------------------------------------------------------------------------

def _canonical_sha256(obj: Any) -> str:
    raw = json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def export_airgap_audit_bundle(
    data_dir: Path,
    topology: dict[str, Any] | None = None,
    site_tag: str = "airgap-site",
    app_version: str = "5.7.0",
) -> dict[str, Any]:
    """Build a SHA-256 verifiable USB Audit-Pull bundle (audit log, compliance, topology, tickets)."""
    audit_lines: list[dict[str, Any]] = []
    audit_path = data_dir / "rmm_audit.jsonl"
    if audit_path.exists():
        try:
            lines = audit_path.read_text(encoding="utf-8", errors="replace").splitlines()[-500:]
            for ln in lines:
                ln = ln.strip()
                if not ln:
                    continue
                try:
                    audit_lines.append(json.loads(ln))
                except Exception:
                    audit_lines.append({"raw": ln})
        except Exception:
            pass

    msp = get_msp_dashboard_summary(data_dir, topology)
    nodes = (topology or {}).get("nodes") if isinstance(topology, dict) else []
    slim_nodes = [
        {
            "id": n.get("id"),
            "label": n.get("label"),
            "ip": n.get("ip"),
            "mac": n.get("mac"),
            "type": n.get("type"),
            "vendor": n.get("vendor"),
            "online": n.get("online", True),
        }
        for n in (nodes if isinstance(nodes, list) else [])[:500]
        if isinstance(n, dict)
    ]

    payload = {
        "site_tag": str(site_tag or "airgap-site").strip()[:64],
        "exported_at": _now_iso_plain(),
        "app_version": app_version,
        "fleet_summary": msp["fleet"],
        "patching_summary": msp["patching"],
        "security_summary": msp["security"],
        "operations_summary": msp["operations"],
        "topology_nodes": slim_nodes,
        "audit_log_entries": audit_lines,
        "open_tickets": _safe_list_tickets(data_dir)[:200],
    }
    digest = _canonical_sha256(payload)
    return {
        "ok": True,
        "format": "lannoc-airgap-audit-v1",
        "sha256": digest,
        "payload": payload,
    }


def import_airgap_audit_bundle(data_dir: Path, bundle: dict[str, Any]) -> dict[str, Any]:
    """Verify SHA-256 manifest of an imported USB Audit-Pull bundle and store it as a remote site."""
    if not isinstance(bundle, dict) or bundle.get("format") != "lannoc-airgap-audit-v1":
        return {"ok": False, "error": "Invalid bundle format (expected lannoc-airgap-audit-v1)"}
    payload = bundle.get("payload")
    expected_sha = str(bundle.get("sha256") or "").strip().lower()
    if not isinstance(payload, dict) or len(expected_sha) != 64:
        return {"ok": False, "error": "Missing payload or SHA-256 manifest"}
    actual_sha = _canonical_sha256(payload)
    if actual_sha != expected_sha:
        return {"ok": False, "error": "SHA-256 integrity check failed — bundle may be corrupted or tampered"}

    site_tag = str(payload.get("site_tag") or "airgap-site").strip()[:64]
    safe_slug = "".join(ch if ch.isalnum() or ch in "-_" else "_" for ch in site_tag.lower()).strip("_") or "airgap_site"
    sites_dir = data_dir / "airgap_sites"
    sites_dir.mkdir(parents=True, exist_ok=True)
    record = {
        "site_id": safe_slug,
        "site_tag": site_tag,
        "imported_at": _now_iso_plain(),
        "exported_at": str(payload.get("exported_at") or ""),
        "app_version": str(payload.get("app_version") or ""),
        "sha256": actual_sha,
        "verified": True,
        "fleet_summary": payload.get("fleet_summary") or {},
        "patching_summary": payload.get("patching_summary") or {},
        "security_summary": payload.get("security_summary") or {},
        "operations_summary": payload.get("operations_summary") or {},
        "node_count": len(payload.get("topology_nodes") or []),
        "audit_entry_count": len(payload.get("audit_log_entries") or []),
        "ticket_count": len(payload.get("open_tickets") or []),
    }
    save_json_file(sites_dir / f"{safe_slug}.json", {"meta": record, "payload": payload})
    return {"ok": True, "site": record}


def list_imported_airgap_sites(data_dir: Path) -> dict[str, Any]:
    sites_dir = data_dir / "airgap_sites"
    sites: list[dict[str, Any]] = []
    if sites_dir.exists():
        for p in sorted(sites_dir.glob("*.json")):
            d = load_json_file(p, {})
            if isinstance(d, dict) and isinstance(d.get("meta"), dict):
                sites.append(d["meta"])
    sites.sort(key=lambda x: str(x.get("imported_at") or ""), reverse=True)
    return {"ok": True, "sites": sites, "count": len(sites)}
