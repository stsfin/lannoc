"""White-label branding, PSA ticketing integrations (Zendesk/Jira/Zoho/Zammad), and IT Glue sync.
Extracted from modules/rmm/lannoc_msp.py.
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

from lannoc_common import first_node_ip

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
        ip = first_node_ip(n)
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


# ── HTTP Router table (modules/core/lannoc_router.py) ────────────────────────
def route_v48_branding_get(req: Any) -> None:
    req.send(200, get_branding_config(req.settings(), req.data_dir))


def route_v48_branding_logo(req: Any) -> None:
    slot = req.query("slot", "topbar").strip().lower()
    res = read_branding_logo(req.settings(), req.data_dir, slot=slot)
    if not res:
        req.send(404, {"ok": False, "error": "Logo not found"})
        return
    raw_bytes, mime = res
    req.send_bytes(200, mime, raw_bytes, {"Cache-Control": "no-cache"})


def route_v48_branding_save(req: Any) -> None:
    body = req.body()
    req.send(200, req.update_settings(lambda cur: save_branding_config(cur, req.data_dir, body)))


def route_v48_branding_reset(req: Any) -> None:
    req.body(allow_empty=True)
    req.send(200, req.update_settings(lambda cur: reset_branding_config(cur, req.data_dir)))


def route_v48_ticketing_get(req: Any) -> None:
    req.send(200, get_ticketing_config(req.settings()))


def route_v48_ticketing_tickets(req: Any) -> None:
    req.send(200, {"ok": True, "tickets": list_psa_tickets(req.data_dir)})


def route_v48_ticketing_save(req: Any) -> None:
    body = req.body()
    req.send(200, req.update_settings(lambda cur: save_ticketing_config(cur, body)))


def route_v48_ticketing_test(req: Any) -> None:
    req.body(allow_empty=True)
    req.send(200, test_ticketing_connection(req.settings()))


def route_v48_ticketing_create(req: Any) -> None:
    body = req.body()
    req.send(200, create_psa_ticket(
        req.settings(), req.data_dir,
        subject=str(body.get("subject") or "Z9 Control Center Alert"),
        description=str(body.get("description") or ""),
        node_id=str(body.get("nodeId") or ""),
        node_ip=str(body.get("nodeIp") or ""),
        priority=str(body.get("priority") or ""),
        source=str(body.get("source") or "manual"),
    ))


def route_v48_ticketing_resolve(req: Any) -> None:
    body = req.body()
    req.send(200, resolve_ticket(
        req.settings(), req.data_dir,
        str(body.get("id") or ""),
        str(body.get("note") or "Resolved by Z9 Control Center"),
    ))


def route_v48_itglue_get(req: Any) -> None:
    req.send(200, get_itglue_config(req.settings(), req.data_dir))


def route_v48_itglue_links(req: Any) -> None:
    req.send(200, {"ok": True, "links": get_itglue_links(req.data_dir)})


def route_v48_itglue_save(req: Any) -> None:
    body = req.body()
    req.send(200, req.update_settings(lambda cur: save_itglue_config(cur, req.data_dir, body)))


def route_v48_itglue_test(req: Any) -> None:
    req.body(allow_empty=True)
    req.send(200, test_itglue_connection(req.settings()))


def route_v48_itglue_sync(req: Any) -> None:
    body = req.body(allow_empty=True)
    cur = req.settings()
    dry = bool(body.get("dryRun", False))
    res = sync_itglue(cur, req.topology(), req.data_dir, dry_run=dry)
    if not dry and isinstance(cur.get("v48ItGlue"), dict):
        new_cfg = cur["v48ItGlue"]
        req.update_settings(lambda latest: latest.__setitem__("v48ItGlue", new_cfg))
    req.send(200, res)


ROUTES = [
    ("GET", "/api/v48/branding", route_v48_branding_get, None),
    ("GET", "/api/v48/branding/logo", route_v48_branding_logo, None),
    ("POST", "/api/v48/branding", route_v48_branding_save, None),
    ("POST", "/api/v48/branding/reset", route_v48_branding_reset, None),
    ("GET", "/api/v48/ticketing/config", route_v48_ticketing_get, "psa_billing"),
    ("GET", "/api/v48/ticketing/tickets", route_v48_ticketing_tickets, "psa_billing"),
    ("POST", "/api/v48/ticketing/config", route_v48_ticketing_save, "psa_billing"),
    ("POST", "/api/v48/ticketing/test", route_v48_ticketing_test, "psa_billing"),
    ("POST", "/api/v48/ticketing/create", route_v48_ticketing_create, "psa_billing"),
    ("POST", "/api/v48/ticketing/resolve", route_v48_ticketing_resolve, "psa_billing"),
    ("GET", "/api/v48/itglue/config", route_v48_itglue_get, "psa_billing"),
    ("GET", "/api/v48/itglue/links", route_v48_itglue_links, "psa_billing"),
    ("POST", "/api/v48/itglue/config", route_v48_itglue_save, "psa_billing"),
    ("POST", "/api/v48/itglue/test", route_v48_itglue_test, "psa_billing"),
    ("POST", "/api/v48/itglue/sync", route_v48_itglue_sync, "psa_billing"),
]


