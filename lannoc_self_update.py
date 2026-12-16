#!/usr/bin/env python3
"""
LAN NOC v3.9.0 — Zero-Dependency Self-Update Manager
Supports:
  - Native Git checkout (git fetch + git pull --ff-only + os.execv restart)
  - Windows Standalone Installer (downloads LAN-NOC-Setup-*.exe & runs /SILENT)
  - Docker / Kubernetes (Watchtower/Portainer webhook trigger or copyable CLI command)
Pure Python 3.12 stdlib only.
"""
from __future__ import annotations

import json
import os
import pathlib
import platform
import re
import ssl
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
from typing import Any, Callable


_CACHE_LOCK = threading.Lock()
_RELEASE_CACHE: dict[str, Any] = {"ts": 0.0, "data": None}
_CACHE_TTL_SEC = 4 * 3600  # 4 hours


def _parse_ver(v: str) -> tuple[int, int, int]:
    m = re.search(r"(\d+)\.(\d+)\.(\d+)", str(v or ""))
    if not m:
        return (0, 0, 0)
    return (int(m.group(1)), int(m.group(2)), int(m.group(3)))


def detect_runtime_mode(app_dir: pathlib.Path) -> str:
    if getattr(sys, "frozen", False) and platform.system().lower().startswith("win"):
        return "windows_exe"
    if os.environ.get("KUBERNETES_SERVICE_HOST"):
        return "kubernetes"
    if pathlib.Path("/.dockerenv").exists():
        return "docker"
    if (app_dir / ".git").exists():
        return "git"
    return "manual"


def get_update_config(saved: dict[str, Any], mask_secret: bool = True) -> dict[str, Any]:
    u = (saved or {}).get("selfUpdate") if isinstance((saved or {}).get("selfUpdate"), dict) else {}
    tok = str(u.get("webhookToken") or "")
    return {
        "autoCheck": bool(u.get("autoCheck", True)),
        "webhookUrl": str(u.get("webhookUrl") or ""),
        "webhookToken": "" if mask_secret else tok,
        "hasToken": bool(tok),
    }


def save_update_config(saved: dict[str, Any], body: dict[str, Any]) -> dict[str, Any]:
    cur = get_update_config(saved, mask_secret=False)
    if "autoCheck" in body:
        cur["autoCheck"] = bool(body["autoCheck"])
    if "webhookUrl" in body and isinstance(body["webhookUrl"], str):
        cur["webhookUrl"] = body["webhookUrl"].strip()
    tok = str(body.get("webhookToken") or "").strip()
    if tok:
        cur["webhookToken"] = tok
    saved["selfUpdate"] = {
        "autoCheck": cur["autoCheck"],
        "webhookUrl": cur["webhookUrl"],
        "webhookToken": cur["webhookToken"],
    }
    return get_update_config(saved, mask_secret=True)


def check_latest_release(current_version: str, app_dir: pathlib.Path, saved: dict[str, Any], force: bool = False) -> dict[str, Any]:
    mode = detect_runtime_mode(app_dir)
    ucfg = get_update_config(saved, mask_secret=True)
    now = time.time()
    rel = None
    with _CACHE_LOCK:
        if not force and _RELEASE_CACHE["data"] and (now - _RELEASE_CACHE["ts"]) < _CACHE_TTL_SEC:
            rel = _RELEASE_CACHE["data"]

    if rel is None:
        req = urllib.request.Request(
            "https://api.github.com/repos/stsfin/lannoc/releases/latest",
            headers={"Accept": "application/vnd.github+json", "User-Agent": f"LAN-NOC/{current_version}"},
        )
        with urllib.request.urlopen(req, timeout=10, context=ssl.create_default_context()) as resp:
            rel = json.loads(resp.read().decode("utf-8", errors="replace"))
        with _CACHE_LOCK:
            _RELEASE_CACHE["data"] = rel
            _RELEASE_CACHE["ts"] = now

    tag = str(rel.get("tag_name") or "").strip()
    latest_ver = tag.lstrip("v")
    cur_t = _parse_ver(current_version)
    lat_t = _parse_ver(latest_ver)
    avail = lat_t > cur_t

    win_url = ""
    for a in rel.get("assets") or []:
        name = str(a.get("name") or "")
        if name.startswith("LAN-NOC-Setup-") and name.endswith(".exe"):
            win_url = str(a.get("browser_download_url") or "")
            break

    can_one_click = mode in ("git", "windows_exe") or (mode in ("docker", "kubernetes") and bool(ucfg.get("webhookUrl")))
    cli_hint = (
        "kubectl rollout restart deployment/lannoc"
        if mode == "kubernetes"
        else "docker compose pull && docker compose up -d"
        if mode == "docker"
        else "git pull --ff-only"
    )
    return {
        "ok": True,
        "currentVersion": current_version,
        "latestVersion": latest_ver or current_version,
        "tagName": tag,
        "updateAvailable": avail,
        "releaseUrl": str(rel.get("html_url") or "https://github.com/stsfin/lannoc/releases"),
        "releaseTitle": str(rel.get("name") or tag),
        "releaseNotes": str(rel.get("body") or "")[:2000],
        "windowsAssetUrl": win_url,
        "runtimeMode": mode,
        "canOneClick": can_one_click,
        "hasWebhook": bool(ucfg.get("webhookUrl")),
        "cliHint": cli_hint,
    }


def perform_self_update(
    saved: dict[str, Any],
    app_dir: pathlib.Path,
    current_version: str,
    backup_fn: Callable[[], None] | None = None,
) -> dict[str, Any]:
    mode = detect_runtime_mode(app_dir)
    ucfg = get_update_config(saved, mask_secret=False)

    # Always create a safety backup first
    if backup_fn:
        try:
            backup_fn()
        except Exception:
            pass

    if mode == "git":
        proc_f = subprocess.run(["git", "-C", str(app_dir), "fetch", "--tags"], capture_output=True, text=True, timeout=45)
        if proc_f.returncode != 0:
            raise RuntimeError(f"git fetch failed: {(proc_f.stderr or proc_f.stdout).strip()[:240]}")
        proc_p = subprocess.run(["git", "-C", str(app_dir), "pull", "--ff-only"], capture_output=True, text=True, timeout=60)
        if proc_p.returncode != 0:
            raise RuntimeError(f"git pull failed: {(proc_p.stderr or proc_p.stdout).strip()[:240]}")

        def _restart_later() -> None:
            time.sleep(1.5)
            try:
                os.execv(sys.executable, [sys.executable, *sys.argv])
            except Exception:
                os._exit(0)

        threading.Thread(target=_restart_later, daemon=True, name="lannoc-self-restart").start()
        return {
            "ok": True,
            "mode": "git",
            "restarting": True,
            "output": (proc_p.stdout or "Updated via git pull").strip()[:400],
        }

    if mode == "windows_exe":
        info = check_latest_release(current_version, app_dir, saved, force=True)
        url = info.get("windowsAssetUrl")
        if not url:
            raise RuntimeError("No Windows installer (.exe) found on latest GitHub Release")
        req = urllib.request.Request(url, headers={"User-Agent": f"LAN-NOC/{current_version}"})
        with urllib.request.urlopen(req, timeout=180, context=ssl.create_default_context()) as resp:
            data = resp.read()
        if len(data) < 100_000 or not data.startswith(b"MZ"):
            raise RuntimeError("Downloaded file is not a valid Windows installer executable")
        out_path = pathlib.Path(tempfile.gettempdir()) / f"LAN-NOC-Setup-{info['latestVersion']}.exe"
        out_path.write_bytes(data)
        subprocess.Popen([str(out_path), "/SILENT", "/CLOSEAPPLICATIONS", "/RESTARTAPPLICATIONS"])
        return {
            "ok": True,
            "mode": "windows_exe",
            "restarting": True,
            "installerPath": str(out_path),
            "version": info["latestVersion"],
        }

    if mode in ("docker", "kubernetes"):
        hook = str(ucfg.get("webhookUrl") or "").strip()
        if not hook:
            raise RuntimeError(
                "Configure a Watchtower / Portainer Update Webhook URL or run: "
                + ("kubectl rollout restart deployment/lannoc" if mode == "kubernetes" else "docker compose pull && docker compose up -d")
            )
        hdrs = {"User-Agent": f"LAN-NOC/{current_version}"}
        if ucfg.get("webhookToken"):
            hdrs["Authorization"] = f"Bearer {ucfg['webhookToken']}"
        req = urllib.request.Request(hook, data=b"{}", headers={**hdrs, "Content-Type": "application/json"}, method="POST")
        ctx = ssl.create_default_context() if hook.startswith("https://") else None
        with urllib.request.urlopen(req, timeout=20, context=ctx) as resp:
            return {"ok": True, "mode": "webhook", "restarting": True, "status": resp.status}

    raise RuntimeError("Automatic self-update is unavailable for this installation method; download the latest release from GitHub.")
