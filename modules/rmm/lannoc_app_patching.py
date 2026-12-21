"""Third-party application patching policy and scheduler.
Extracted from modules/map/lannoc_telemetry.py.
"""
from __future__ import annotations

import base64
import csv
import datetime
import hashlib
import html
import html as html_lib
import io
import ipaddress
import json
import os
import platform
import re
import shutil
import socket
import struct
import subprocess
import tempfile
import threading
import time
import urllib.parse
import urllib.request
import uuid
import zipfile
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from lannoc_common import now_iso, read_json, write_json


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

# ---------------------------------------------------------------------------
# 20.12 Third-Party App Auto-Patching (winget / apt / brew)
# ---------------------------------------------------------------------------

DEFAULT_THIRD_PARTY_APPS: list[dict[str, Any]] = [
    {"id": "google-chrome", "name": "Google Chrome", "winget": "Google.Chrome", "apt": "google-chrome-stable", "brew": "google-chrome", "cve_urgency": "high", "rule": "allow"},
    {"id": "firefox", "name": "Mozilla Firefox", "winget": "Mozilla.Firefox", "apt": "firefox", "brew": "firefox", "cve_urgency": "high", "rule": "allow"},
    {"id": "7zip", "name": "7-Zip", "winget": "7zip.7zip", "apt": "p7zip-full", "brew": "sevenzip", "cve_urgency": "medium", "rule": "allow"},
    {"id": "vscode", "name": "Visual Studio Code", "winget": "Microsoft.VisualStudioCode", "apt": "code", "brew": "visual-studio-code", "cve_urgency": "medium", "rule": "allow"},
    {"id": "zoom", "name": "Zoom Workplace", "winget": "Zoom.Zoom", "apt": "zoom", "brew": "zoom", "cve_urgency": "high", "rule": "allow"},
    {"id": "vlc", "name": "VLC Media Player", "winget": "VideoLAN.VLC", "apt": "vlc", "brew": "vlc", "cve_urgency": "low", "rule": "allow"},
    {"id": "git", "name": "Git", "winget": "Git.Git", "apt": "git", "brew": "git", "cve_urgency": "medium", "rule": "allow"},
    {"id": "notepadpp", "name": "Notepad++", "winget": "Notepad++.Notepad++", "apt": "", "brew": "", "cve_urgency": "low", "rule": "allow"},
]


def get_app_patching_policy(data_dir: Path) -> dict[str, Any]:
    raw = read_json(data_dir / "v62_app_patching.json", {})
    if not isinstance(raw, dict) or not raw:
        return {
            "ok": True,
            "enabled": True,
            "cadence": "weekly",
            "maintenance_window": "Sun 03:00",
            "apps": DEFAULT_THIRD_PARTY_APPS,
            "last_run_at": "",
        }
    return {
        "ok": True,
        "enabled": bool(raw.get("enabled", True)),
        "cadence": str(raw.get("cadence") or "weekly"),
        "maintenance_window": str(raw.get("maintenance_window") or "Sun 03:00"),
        "apps": raw.get("apps") if isinstance(raw.get("apps"), list) and raw.get("apps") else DEFAULT_THIRD_PARTY_APPS,
        "last_run_at": str(raw.get("last_run_at") or ""),
        "last_run_result": raw.get("last_run_result") if isinstance(raw.get("last_run_result"), dict) else {},
    }


def save_app_patching_policy(data_dir: Path, payload: dict[str, Any]) -> dict[str, Any]:
    cur = get_app_patching_policy(data_dir)
    apps = cur["apps"]
    if isinstance(payload.get("rules"), dict):
        rules = payload["rules"]
        apps = [
            {**a, "rule": ("block" if str(rules.get(a["id"], a.get("rule", "allow"))).lower() == "block" else "allow")}
            for a in apps
        ]
    elif isinstance(payload.get("apps"), list):
        apps = [a for a in payload["apps"] if isinstance(a, dict) and a.get("id")]
    new_pol = {
        "enabled": bool(payload.get("enabled", cur["enabled"])),
        "cadence": "daily" if str(payload.get("cadence") or cur["cadence"]) == "daily" else "weekly",
        "maintenance_window": str(payload.get("maintenance_window") or cur["maintenance_window"])[:40],
        "apps": apps,
        "last_run_at": cur["last_run_at"],
        "last_run_result": cur.get("last_run_result") or {},
        "updated_at": now_iso(),
    }
    write_json(data_dir / "v62_app_patching.json", new_pol)
    return {"ok": True, **new_pol}


def run_app_patching_dry_or_live(data_dir: Path, os_target: str = "windows", dry_run: bool = True, actor: str = "admin") -> dict[str, Any]:
    """Dry run: the script each OS would get. Live: send it to every online endpoint with remote execution."""
    from lannoc_rmm_agent import build_app_patch_script, dispatch_app_patching
    pol = get_app_patching_policy(data_dir)
    allowed = [a for a in pol["apps"] if str(a.get("rule") or "allow") != "block"]
    base = {"ok": True, "dry_run": bool(dry_run), "allowed_count": len(allowed), "blocked_count": len(pol["apps"]) - len(allowed)}
    if dry_run:
        scripts = {}
        for kind in ("windows", "macos", "linux"):
            built = build_app_patch_script(kind, allowed)
            scripts[kind] = built[1] if built else ""
        ost = str(os_target or "windows").lower()
        key = "windows" if ost.startswith("win") else ("macos" if ost.startswith("mac") else "linux")
        return {**base, "os": key, "scripts": scripts, "commands": [ln for ln in scripts[key].splitlines() if ln.strip()]}
    res = dispatch_app_patching(data_dir, allowed, actor=actor)
    pol["last_run_at"] = now_iso()
    pol["last_run_result"] = {"sent": res.get("sent", 0), "skipped": res.get("skipped", 0)}
    write_json(data_dir / "v62_app_patching.json", {k: v for k, v in pol.items() if k != "ok"})
    return {**base, **res, "executed_at": pol["last_run_at"]}


_DOW = {"mon": 0, "tue": 1, "wed": 2, "thu": 3, "fri": 4, "sat": 5, "sun": 6}


def _app_patch_last_window(window: str, cadence: str, now: datetime.datetime) -> datetime.datetime | None:
    """The most recent start of the maintenance window ("Sun 03:00" weekly, "03:00" daily), server local time."""
    m = re.match(r"^\s*(?:([A-Za-z]{3})[a-z]*\s+)?(\d{1,2}):(\d{2})\s*$", window or "")
    if not m:
        return None
    hh, mm = min(23, int(m.group(2))), min(59, int(m.group(3)))
    cand = now.replace(hour=hh, minute=mm, second=0, microsecond=0)
    if cadence == "daily" or not m.group(1):
        return cand if cand <= now else cand - datetime.timedelta(days=1)
    dow = _DOW.get(m.group(1).lower()[:3])
    if dow is None:
        return None
    cand -= datetime.timedelta(days=(cand.weekday() - dow) % 7)
    return cand if cand <= now else cand - datetime.timedelta(days=7)


def evaluate_due_app_patching(data_dir: Path) -> dict[str, Any] | None:
    """Called from the scheduler loop: run once per maintenance window while the policy is enabled."""
    raw = read_json(data_dir / "v62_app_patching.json", {})
    if not isinstance(raw, dict) or not raw or not raw.get("enabled"):
        return None  # never configured, or switched off
    pol = get_app_patching_policy(data_dir)
    now = datetime.datetime.now()
    start = _app_patch_last_window(pol["maintenance_window"], pol["cadence"], now)
    if not start or now - start > datetime.timedelta(hours=2):
        return None  # only inside the first two hours of the window
    try:
        last = datetime.datetime.fromisoformat(str(pol.get("last_run_at") or "").replace("Z", "+00:00"))
        if last.tzinfo:
            last = last.astimezone().replace(tzinfo=None)
        if last >= start:
            return None
    except ValueError:
        pass
    return run_app_patching_dry_or_live(data_dir, dry_run=False, actor="app-patching schedule")

